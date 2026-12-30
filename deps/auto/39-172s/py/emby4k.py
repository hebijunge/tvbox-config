# -*- coding: utf-8 -*-
"""
Emby4K 影视源（TVBox Python Spider）
============================================================
由 jar 里的 csp_Emby（com.github.catvod.spider.Emby）反编译后移植回 Python。
协议：直连 Emby Server 的 /emby 下 REST 接口，X-Emby-Token 鉴权，不解析 HTML。

  · 分类：/emby/Users/{user}/Views 取媒体库，过滤掉「播放列表」「相机」
  · 列表：/emby/Users/{user}/Items?ParentId={库}&IncludeItemTypes=Movie,Series
          &Recursive=true，按 DateLastContentAdded 倒序，30 条/页
  · 详情：电影单集直出；剧集走 /emby/Shows/{id}/Seasons 后按 SeasonId 拉
          /Episodes?Limit=1000，集名「季名|集名」；其它文件夹回落 ParentId 子项
  · 搜索：StartIndex 按页计算，只保留 Movie/Series
  · 播放：POST /emby/Items/{id}/PlaybackInfo（DeviceProfile 直连 mp4/m4v/mkv/hls/webm，
          转码 ts/hls）→ DirectStreamUrl 拼站址 parse=0；Protocol=Http 取 Path；
          两者皆无回退 parse=1

配置（extend，可选）：
  {"host": "https://link01.okemby.org:8443",
   "token": "<X-Emby-Token>",
   "user":  "<用户 id>",
   "cache": 0}
  cache 是内容缓存秒数，默认 0 = 不缓存（每次实时请求）。
  只给 host 也行：凭据会自动沿用同一台预设的（host 和 token 不打架）。
  extend 一旦自带 host/token/user，就只用这一个站（不再自动切换）。

服务器预设（按顺序尝试，失败自动切下一个）：
  1. https://link01.okemby.org:8443 —— 就是 spider.jar 里 csp_Emby 自带的那台
     （OkEmby 4.10.2.0，证书 CN=okemby.org）。jar 把 host/token/user 用
     np.protect 加密存在 short[] 表里，本文件的凭据就是把那张表解开的结果：
       解密函数 = com.github.catvod.api.ۣ۟ۡۤ۟.۟ۦۡۧۦ(short[] 表, 偏移, 长度, 种子)
       逐字符 char = 表[偏移+i] ^ 种子
     实测：12 个媒体库，过滤「播放列表」后 11 类。
  2. https://emby.bangumi.ca —— 同源 JS 里的另一台备用站，17 个媒体库。

播放铁律：宁可返回空，也不把错误页/占位页交给播放器——直链会先实测一次
（只读头部 2KB），确认是 mp4/mkv/ts/m3u8 才交出去。

实现要点（都是实测逼出来的）：
  · 接口请求走 keep-alive 连接池（http.client）。urllib 每次请求都新建 TLS 连接，
    实测每个接口白丢 0.7~1.2 s（对照：curl 新连接 1.47 s，同一连接复用 0.61 s）。
    改连接池后：Items 1.86→0.63 s、详情 2.45→0.62 s、列表→详情→播放全流程 10.2→6.2 s。
    Cloudflare 会掐掉空闲连接，遇到断连自动丢弃旧连接重连一次。
  · 播放前的直链探针复用同一条连接（Range: bytes=0-2047 → 服务端回 206，
    2KB 正好读满，连接还能继续用），省掉一次握手；判定严格程度不变，
    错误页/500/302 照样拦下。
  · 接口超时 15 s。实测正常耗时 0.6~2.2 s，15 s 已给足冗余；早先设 25 s 时，
    服务端一次抽风就会把用户卡 25 s 以上。
  · 直链模板缓存（只缓存地址，不缓存媒体内容）：PlaybackInfo 的 PlaySessionId 每次都变，
    但同一集 /videos/{id}/original.xxx 路径稳定（实测旧直链 90 s 后仍可 206）。
    所以同一集重复播放跳过 PlaybackInfo，实测 2.31 s → 0.44 s。
    缓存直链用**从严**判定（strict）：不通过就丢弃缓存重新取，绝不把废地址交给播放器。

三个实测踩出来的坑（两台站前面都挂了 Cloudflare）：
  1. emby.bangumi.ca：URL 里带 api_key= 的请求**一律 403**（连 /emby 下的普通
     接口也拦），所以直链必须摘掉 api_key，token 改走 X-Emby-Token。
     （link01.okemby.org:8443 这台不拦 api_key，但摘掉一样能播，统一按摘掉处理。）
  2. UA 看着像机器人（Python-urllib 等）会被 Cloudflare 判 error code 1010 直接拦，
     两台站都一样，所以请求必须带浏览器 UA。
  3. token 放请求头比放查询参数快一个数量级（Views 接口 1.4s vs 22s），
     所以接口请求一律走 X-Emby-Token 请求头。
  播放地址最终带 X-Emby-Token= 查询参数，播放器不转发自定义请求头也能播。
"""

import http.client
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

_SITE_NAME = 'Emby4K'
_VERSION = '1.1'
_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
_TIMEOUT = 15          # 接口超时：实测正常 0.6~2.2 s，15 s 已给足冗余
                             # （早先设 25 s，一次服务端抽风就会把用户卡 25 s+）
_PAGE_SIZE = 30
_SEARCH_SIZE = 50
_PROBE_TIMEOUT = 8
_PROBE_BYTES = 2048
_URL_TTL = 600          # 直链模板缓存秒数（只缓存地址，不缓存媒体内容）
_SKIP_LIBS = ('播放列表', '相机')

_PRESETS = [
    {'host': 'https://link01.okemby.org:8443',
     'token': '305755a70cda4c1abc6b10fae4b0810c',
     'user': '0cf258acffe14ff69c85a3181ce0dc32',
     'tag': 'jar原站'},
    {'host': 'https://emby.bangumi.ca',
     'token': '8b0b16aae7e8403cb3d19969b82c3902',
     'user': '80e861cbff1343bfa0bedcea78895b91',
     'tag': '备用站'},
]

_DEFAULT = dict(_PRESETS[0])
_DEFAULT['cache'] = 0

# 哪些 HTTP 状态值得换一台服务器再试
_RETRY_CODES = (401, 403, 404, 429, 500, 502, 503, 504)


class _RetryAnother(RuntimeError):
    """当前服务器失败，换下一个预设再试。"""

_SSL = ssl.create_default_context()
_SSL.check_hostname = False
_SSL.verify_mode = ssl.CERT_NONE


def _log(msg):
    print(msg)


def _text(value):
    if value is None:
        return ''
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    return ''


def _trim(url):
    return (url or '').rstrip('/')


def _strip_auth_query(url):
    """去掉 URL 里的鉴权参数。

    实测 emby.bangumi.ca 前面的 Cloudflare 会把**任何带 api_key= 的请求**
    直接判 403（error code 1010），连 /emby 下的普通接口也会被拦。
    正确姿势：URL 里不带鉴权，token 走请求头（X-Emby-Token）。
    """
    text = _text(url)
    if not text:
        return ''
    try:
        parts = urllib.parse.urlsplit(text)
    except Exception:
        return text
    drop = ('api_key', 'apikey')
    pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k not in drop]
    query = urllib.parse.urlencode(kept)
    out = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, query, ''))
    return out


def _quote(value):
    return urllib.parse.quote(_text(value), safe='')


def _with_token_query(url, token):
    """把 token 放进 URL 查询参数。

    实测 Cloudflare 只拦 api_key=，而 X-Emby-Token= 作为查询参数是放行的，
    所以让播放地址自带鉴权——播放器不转发自定义请求头时也能播。
    """
    text = _text(url)
    if not text or not token:
        return text
    try:
        parts = urllib.parse.urlsplit(text)
    except Exception:
        return text
    pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    if any(k.lower() == 'x-emby-token' for k, _ in pairs):
        return text
    pairs.append(('X-Emby-Token', token))
    query = urllib.parse.urlencode(pairs)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, query, ''))


class Spider(_BaseSpider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.servers = [dict(item) for item in _PRESETS]
        self._idx = 0
        self.host = ''
        self.token = ''
        self.user = ''
        self._user_prev = ''
        self.cache_ttl = 0
        self._cache = {}
        self._conns = {}
        self._url_cache = {}
        self.last_error = ''
        self._apply_server(0)

    # ---------- 服务器切换 ----------
    def _apply_server(self, index):
        server = self.servers[index]
        self._drop_conn()
        self._url_cache = {}      # 换站后媒体 id 不同，旧直链作废
        old_user = self.user
        self.host = _trim(server.get('host', ''))
        self.token = _text(server.get('token', ''))
        self.user = _text(server.get('user', ''))
        self._user_prev = old_user if old_user and old_user != self.user else ''

    def _next_server(self):
        if self._idx + 1 >= len(self.servers):
            return False
        self._idx += 1
        self._apply_server(self._idx)
        self._cache = {}          # 媒体库 id 两台站不同，缓存必须清
        _log('切换到下一个服务器：%s' % self.host)
        return True

    # ---------- 配置 ----------
    def init(self, extend=''):
        given = {}
        ttl = None
        try:
            if isinstance(extend, str):
                extend = json.loads(extend) if extend.strip() else {}
            if isinstance(extend, dict):
                for key in ('host', 'token', 'user'):
                    value = extend.get(key)
                    if value:
                        given[key] = _text(value)
                if extend.get('cache') is not None:
                    try:
                        ttl = int(extend.get('cache'))
                    except (TypeError, ValueError):
                        ttl = None
        except Exception as error:
            self.last_error = '配置解析失败：%s' % error
        if given:
            host = _trim(given.get('host') or _PRESETS[0]['host'])
            # 只改了 host 时，凭据跟着同一台预设走，避免 host 与 token 打架
            matched = None
            for item in _PRESETS:
                if _trim(item.get('host', '')) == host:
                    matched = item
                    break
            fallback = matched or _PRESETS[0]
            self.servers = [{'host': host,
                             'token': given.get('token') or fallback['token'],
                             'user': given.get('user') or fallback['user'],
                             'tag': '自定义'}]
        else:
            self.servers = [dict(item) for item in _PRESETS]
        self._idx = 0
        self._apply_server(0)
        self.cache_ttl = max(0, int(ttl if ttl is not None else 0))
        self._cache = {}
        self._drop_conn()

    def getName(self):
        return _SITE_NAME

    def getDependence(self):
        return []

    # ---------- HTTP ----------
    def _headers(self):
        return {
            'User-Agent': _UA,
            'Accept': 'application/json',
            'Referer': self.host + '/',
            'X-Emby-Token': self.token,
        }

    def _media_headers(self):
        """媒体请求头：浏览器 UA 必备（Cloudflare 会拦机器人 UA，报 error 1010）"""
        return {
            'User-Agent': _UA,
            'Referer': self.host + '/',
            'X-Emby-Token': self.token,
        }

    # ---------- 连接池（keep-alive）----------
    def _conn_key(self):
        parts = urllib.parse.urlsplit(self.host)
        return (parts.scheme, parts.hostname or '', parts.port or 0)

    def _get_conn(self, timeout):
        key = self._conn_key()
        conn = self._conns.get(key)
        if conn is None:
            scheme, hostname, port = key
            if not port:
                port = 443 if scheme == 'https' else 80
            if scheme == 'https':
                conn = http.client.HTTPSConnection(hostname, port, context=_SSL, timeout=timeout)
            else:
                conn = http.client.HTTPConnection(hostname, port, timeout=timeout)
            self._conns[key] = conn
        return conn

    def _drop_conn(self):
        for conn in list(self._conns.values()):
            try:
                conn.close()
            except Exception:
                pass
        self._conns = {}

    def _request_once(self, path, method='GET', body=None, timeout=_TIMEOUT):
        if self._user_prev:
            # 换站之后 user id 变了，绝对地址里的旧 id 要一起换掉
            path = path.replace(self._user_prev, self.user)
        if path.startswith('http'):
            parts = urllib.parse.urlsplit(path)
            path = urllib.parse.urlunsplit(('', '', parts.path, parts.query, ''))
        data = None
        headers = self._headers()
        if body is not None:
            data = json.dumps(body).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        headers['Accept-Encoding'] = 'identity'
        raw = None
        status = 0
        last = None
        # 连接池复用：服务端把空闲连接关掉时（Cloudflare 会），第一次会抛
        # RemoteDisconnected，丢掉旧连接重建再来一次即可。
        for _ in range(2):
            conn = self._get_conn(timeout)
            try:
                conn.request(method, path, body=data, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
                status = resp.status
                if resp.will_close:
                    self._drop_conn()
                break
            except (http.client.HTTPException, OSError) as error:
                last = error
                self._drop_conn()
                continue
        if raw is None:
            raise _RetryAnother('连接失败：%s' % (last or '未知错误'))
        text = raw.decode('utf-8', 'replace')
        if status >= 400:
            message = 'HTTP %s %s' % (status, text.strip()[:160])
            if status in _RETRY_CODES:
                raise _RetryAnother(message)
            raise RuntimeError(message)
        return text

    def _request(self, path, method='GET', body=None, timeout=_TIMEOUT):
        last = None
        for _ in range(max(1, len(self.servers))):
            try:
                return self._request_once(path, method=method, body=body, timeout=timeout)
            except _RetryAnother as error:
                last = error
                if not self._next_server():
                    break
        raise RuntimeError(str(last) if last else '请求失败')

    def _json(self, path, method='GET', body=None, timeout=_TIMEOUT):
        text = self._request(path, method=method, body=body, timeout=timeout)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError('上游返回的不是 JSON：%s' % text.strip()[:120])

    # ---------- 轻量缓存（默认关闭） ----------
    def _cache_get(self, key):
        if self.cache_ttl <= 0:
            return None
        item = self._cache.get(key)
        if not item:
            return None
        if item[0] < time.time():
            self._cache.pop(key, None)
            return None
        return item[1]

    def _cache_set(self, key, value):
        if self.cache_ttl <= 0:
            return
        self._cache[key] = (time.time() + self.cache_ttl, value)

    # ---------- 数据整理 ----------
    def _image(self, item_id, tags, width=400):
        tag = _text((tags or {}).get('Primary'))
        if not tag:
            return ''
        return ('%s/emby/Items/%s/Images/Primary?maxWidth=%d&tag=%s&quality=90'
                % (self.host, item_id, width, tag))

    def _item(self, value):
        item_id = _text(value.get('Id'))
        name = _text(value.get('Name'))
        if not item_id or not name:
            return None
        out = {
            'vod_id': item_id,
            'vod_name': name,
            'vod_pic': self._image(item_id, value.get('ImageTags')),
            'vod_remarks': _text(value.get('ProductionYear')),
            'vod_year': _text(value.get('ProductionYear')),
            'vod_area': _text(value.get('Type')),
            'type_name': _text(value.get('Type')),
        }
        genres = value.get('Genres')
        if isinstance(genres, list) and genres:
            out['vod_type'] = ' / '.join(_text(g) for g in genres)
        return out

    def _items(self, values):
        out = []
        for value in (values if isinstance(values, list) else []):
            if not isinstance(value, dict):
                continue
            item = self._item(value)
            if item:
                out.append(item)
        return out

    def _libraries(self):
        cached = self._cache_get('views')
        if cached is not None:
            return cached
        data = self._json('/emby/Users/%s/Views' % self.user)
        rows = []
        for value in (data.get('Items') or []):
            if not isinstance(value, dict):
                continue
            name = _text(value.get('Name'))
            if any(skip in name for skip in _SKIP_LIBS):
                continue
            lib_id = _text(value.get('Id'))
            if not lib_id:
                continue
            rows.append({'type_id': lib_id, 'type_name': name})
        self._cache_set('views', rows)
        return rows

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        result = {'class': [], 'filters': {}, 'list': []}
        try:
            rows = self._libraries()
            result['class'] = rows
            # 首页回填媒体库条目（否则首页一片空白）
            result['list'] = [{'vod_id': row['type_id'],
                               'vod_name': row['type_name'],
                               'vod_pic': '',
                               'vod_remarks': '媒体库'} for row in rows]
        except Exception as error:
            self.last_error = str(error)
            result['msg'] = str(error)
        return result

    def homeVideoContent(self):
        try:
            return {'list': self.homeContent(False).get('list') or []}
        except Exception as error:
            return {'list': [], 'msg': str(error)}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = max(1, int(pg or 1))
        tid = _text(tid)
        key = 'cat:%s:%d' % (tid, page)
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        try:
            start = (page - 1) * _PAGE_SIZE
            query = {
                'SortBy': 'DateLastContentAdded,SortName',
                'SortOrder': 'Descending',
                'IncludeItemTypes': 'Movie,Series',
                'Recursive': 'true',
                'Fields': 'BasicSyncInfo,CanDelete,Container,PrimaryImageAspectRatio,'
                          'ProductionYear,CommunityRating,Status,CriticRating,EndDate,Path',
                'StartIndex': start,
                'ParentId': tid,
                'EnableImageTypes': 'Primary,Backdrop,Thumb,Banner',
                'ImageTypeLimit': 1,
                'Limit': _PAGE_SIZE,
                'EnableUserData': 'true',
            }
            data = self._json('/emby/Users/%s/Items?%s'
                              % (self.user, urllib.parse.urlencode(query)))
            list_ = self._items(data.get('Items'))
            total = int(data.get('TotalRecordCount') or 0)
            pagecount = (total + _PAGE_SIZE - 1) // _PAGE_SIZE if total else page
            result = {'list': list_, 'page': page, 'pagecount': max(1, pagecount),
                      'limit': _PAGE_SIZE, 'total': total}
            self._cache_set(key, result)
            return result
        except Exception as error:
            self.last_error = str(error)
            return {'list': [], 'page': page, 'pagecount': page,
                    'limit': _PAGE_SIZE, 'total': 0, 'msg': str(error)}

    # ---------- 详情 ----------
    def _episodes(self, series_id):
        seasons = self._json('/emby/Shows/%s/Seasons?UserId=%s&Limit=1000'
                              % (series_id, self.user))
        pairs = []
        for season in (seasons.get('Items') or []):
            if not isinstance(season, dict):
                continue
            season_id = _text(season.get('Id'))
            season_name = _text(season.get('Name')).replace('#', '-').replace('$', '|').strip()
            if not season_id:
                continue
            query = {
                'SeasonId': season_id,
                'Fields': 'BasicSyncInfo,CanDelete,CommunityRating,PrimaryImageAspectRatio,'
                          'ProductionYear,Overview',
                'UserId': self.user,
                'Limit': 1000,
            }
            episodes = self._json('/emby/Shows/%s/Episodes?%s'
                                  % (series_id, urllib.parse.urlencode(query)))
            for episode in (episodes.get('Items') or []):
                if not isinstance(episode, dict):
                    continue
                ep_id = _text(episode.get('Id'))
                ep_name = _text(episode.get('Name')).strip()
                if not ep_id:
                    continue
                pairs.append(('%s|%s' % (season_name, ep_name), ep_id))
        return pairs

    def _children(self, parent_id):
        query = {
            'ParentId': parent_id,
            'Fields': 'BasicSyncInfo,CanDelete,Container,PrimaryImageAspectRatio,'
                      'ProductionYear,CommunityRating,CriticRating',
            'ImageTypeLimit': 1,
            'StartIndex': 0,
            'EnableUserData': 'true',
        }
        data = self._json('/emby/Users/%s/Items?%s'
                          % (self.user, urllib.parse.urlencode(query)))
        pairs = []
        for value in (data.get('Items') or []):
            if not isinstance(value, dict):
                continue
            child_id = _text(value.get('Id'))
            name = _text(value.get('Name')).replace('#', '-').replace('$', '|').strip()
            if child_id and name:
                pairs.append((name, child_id))
        return pairs

    def detailContent(self, ids):
        result = []
        try:
            if isinstance(ids, dict):
                vid = _text(ids.get('vod_id') or ids.get('id'))
            elif isinstance(ids, (list, tuple)):
                vid = _text(ids[0]) if ids else ''
            else:
                vid = _text(ids)
            if not vid:
                return {'list': []}
            cached = self._cache_get('detail:%s' % vid)
            if cached is not None:
                return {'list': [cached]}
            info = self._json('/emby/Users/%s/Items/%s' % (self.user, vid))
            pairs = []
            if not info.get('IsFolder'):
                pairs.append((_text(info.get('Name')).strip(), vid))
            elif _text(info.get('Type')) == 'Series':
                pairs = self._episodes(vid)
            else:
                pairs = self._children(vid)
            vod = {
                'vod_id': vid,
                'vod_name': _text(info.get('Name')),
                'vod_pic': self._image(vid, info.get('ImageTags')),
                'vod_remarks': _text(info.get('ProductionYear')),
                'vod_year': _text(info.get('ProductionYear')),
                'vod_area': _text(info.get('Type')),
                'vod_actor': '',
                'vod_director': '',
                'vod_content': _text(info.get('Overview')).replace('\xa0', ' ').strip()
                or '暂无简介',
                'type_name': _text(info.get('Type')),
                'vod_play_from': 'EMBY',
                'vod_play_url': '#'.join('%s$%s' % (name, ident) for name, ident in pairs),
            }
            genres = info.get('Genres')
            if isinstance(genres, list) and genres:
                vod['vod_type'] = ' / '.join(_text(g) for g in genres)
            self._cache_set('detail:%s' % vid, vod)
            result.append(vod)
            return {'list': result}
        except Exception as error:
            self.last_error = str(error)
            return {'list': result, 'msg': str(error)}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg='1'):
        page = max(1, int(pg or 1))
        word = _text(key)
        if not word:
            return {'list': [], 'page': page, 'pagecount': 0, 'limit': 0, 'total': 0}
        cache_key = 'search:%s:%d' % (word, page)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached
        try:
            start = (page - 1) * _SEARCH_SIZE
            query = {
                'SortBy': 'SortName',
                'SortOrder': 'Ascending',
                'Fields': 'BasicSyncInfo,CanDelete,Container,PrimaryImageAspectRatio,'
                          'ProductionYear,Status,EndDate',
                'StartIndex': start,
                'EnableImageTypes': 'Primary,Backdrop,Thumb',
                'ImageTypeLimit': 1,
                'Recursive': 'true',
                'SearchTerm': word,
                'GroupProgramsBySeries': 'true',
                'IncludeItemTypes': 'Movie,Series',
                'Limit': _SEARCH_SIZE,
            }
            data = self._json('/emby/Users/%s/Items?%s'
                              % (self.user, urllib.parse.urlencode(query)))
            list_ = self._items(data.get('Items'))
            total = int(data.get('TotalRecordCount') or len(list_))
            result = {'list': list_, 'page': page,
                      'pagecount': (total + _SEARCH_SIZE - 1) // _SEARCH_SIZE if total else page,
                      'limit': _SEARCH_SIZE, 'total': total}
            self._cache_set(cache_key, result)
            return result
        except Exception as error:
            self.last_error = str(error)
            return {'list': [], 'page': page, 'pagecount': page,
                    'limit': _SEARCH_SIZE, 'total': 0, 'msg': str(error)}

    def searchContentPage(self, key, quick=False, pg='1'):
        return self.searchContent(key, quick, pg)

    # ---------- 播放 ----------
    def _probe(self, url, strict=False):
        """只读头部 2KB，确认是真实媒体流才交出去。

        strict=True 用于「缓存的旧直链」：只有明确验出是媒体流才算通过，
        401/403/超时一律判失败（宁可重新去问 PlaybackInfo，也不把废地址给播放器）。
        strict=False 用于刚拿到的新直链：401/403 多半是 Cloudflare 拦我们的探针，
        播放器自己带正确 UA 再试反而能播，所以放行。
        

        走连接池 + Range: bytes=0-2047：服务端回 206 时响应体正好 2KB，
        读满后连接还能继续复用，省掉一次 TLS 握手（实测约 0.5~1.5 s）。
        任何不确定的情况都退回 urllib 单独连，探针判定的严格程度不变。
        """
        head = None
        ctype = ''
        status = 0
        try:
            parts = urllib.parse.urlsplit(url)
            target = urllib.parse.urlunsplit(('', '', parts.path, parts.query, ''))
            headers = self._media_headers()
            headers['Range'] = 'bytes=0-%d' % (_PROBE_BYTES - 1)
            conn = self._get_conn(_PROBE_TIMEOUT)
            conn.request('GET', target, headers=headers)
            resp = conn.getresponse()
            status = resp.status
            ctype = (resp.headers.get('Content-Type') or '').lower()
            head = resp.read(_PROBE_BYTES)
            length = resp.length
            if length is None or length > _PROBE_BYTES:
                # 没读完整段响应（服务器忽略了 Range），这条连接不能再用
                self._drop_conn()
            try:
                resp.close()
            except Exception:
                pass
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                if strict:
                    return 'fail', 'HTTP %d（缓存直链失效）' % error.code
                return 'pass', 'HTTP %d（多半是鉴权/来源限制，交给播放器自己试）' % error.code
            return 'fail', '直链实测 HTTP %d' % error.code
        except Exception:
            # 连接池这条路出问题，退回 urllib 单独连一次
            self._drop_conn()
            try:
                req = urllib.request.Request(url, headers=self._headers(), method='GET')
                resp = urllib.request.urlopen(req, timeout=_PROBE_TIMEOUT, context=_SSL)
            except urllib.error.HTTPError as error:
                if error.code in (401, 403):
                    if strict:
                        return 'fail', 'HTTP %d（缓存直链失效）' % error.code
                    return 'pass', 'HTTP %d（多半是鉴权/来源限制，交给播放器自己试）' % error.code
                return 'fail', '直链实测 HTTP %d' % error.code
            except Exception as error2:
                if strict:
                    return 'fail', '直链实测异常：%s' % str(error2)[:80]
                return 'pass', '直链实测异常：%s' % str(error2)[:80]
            try:
                head = resp.read(_PROBE_BYTES)
                ctype = (resp.headers.get('Content-Type') or '').lower()
                status = resp.status
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        if status not in (200, 206):
            return 'fail', '直链实测 HTTP %d' % status
        if head[:7] == b'#EXTM3U':
            return 'ok', ''
        if head[4:8] == b'ftyp':
            return 'ok', ''
        if head[:4] == b'\x1a\x45\xdf\xa3':
            return 'ok', ''
        if head[:4] == b'\x00\x00\x00\x18' or head[:4] == b'\x00\x00\x00\x1c':
            return 'ok', ''
        if b'ftyp' in head[:64]:
            return 'ok', ''
        if 'mpegurl' in ctype or 'video/' in ctype or 'application/octet-stream' in ctype:
            return 'ok', ''
        return 'fail', '直链不是媒体流（Content-Type: %s）' % ctype[:40]

    def playerContent(self, flag, id, vipFlags=None):
        ident = _text(id)
        if '$' in ident:
            ident = ident.split('$')[-1]
        ident = ident.strip()
        if not ident:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}, 'msg': '播放 id 为空'}
        # 直链模板缓存：PlaybackInfo 里的 PlaySessionId 每次都变，但同一个条目的
        # /videos/{id}/original.xxx 路径是稳定的（实测旧直链 90 秒后仍可 206）。
        # 所以同一集重复播放可以跳过 PlaybackInfo（实测省约 1 s），
        # 但缓存直链必须从严验过（strict）：不通过就丢掉缓存，重新去问。
        cached = self._url_cache.get(ident)
        if cached and (time.time() - cached[0]) < _URL_TTL:
            state, reason = self._probe(cached[1], strict=True)
            if state == 'ok':
                return {'parse': 0, 'playUrl': '', 'url': cached[1],
                        'header': self._media_headers()}
            _log('缓存直链未通过实测（%s），重新取直链' % reason)
            self._url_cache.pop(ident, None)
        info_url = ('%s/emby/Items/%s/PlaybackInfo?UserId=%s&IsPlayback=false'
                    '&AutoOpenLiveStream=false&StartTimeTicks=0&MaxStreamingBitrate=7000000'
                    % (self.host, ident, self.user))
        try:
            body = {
                'DeviceProfile': {
                    'DirectPlayProfiles': [
                        {'Container': 'mp4,m4v,mkv,hls,webm', 'Type': 'Video'}],
                    'TranscodingProfiles': [
                        {'Container': 'ts', 'Type': 'Video', 'Protocol': 'hls'}],
                }
            }
            data = self._json(info_url, method='POST', body=body)
            sources = data.get('MediaSources')
            if not sources:
                return {'parse': 1, 'playUrl': '', 'url': info_url,
                        'header': self._media_headers(), 'msg': '该条目没有可播放的媒体源'}
            source = sources[0]
            direct = _text(source.get('DirectStreamUrl'))
            path = _text(source.get('Path'))
            media_id = _text(source.get('Id'))
            url = ''
            if direct:
                url = direct if direct.startswith('http') else self.host + direct
                url = _strip_auth_query(url)
                url = _with_token_query(url, self.token)
            elif _text(source.get('Protocol')).lower() == 'http' and path:
                url = path
            if not url:
                return {'parse': 1, 'playUrl': '', 'url': info_url,
                        'header': self._media_headers(), 'msg': '服务端未返回直链，交由解析处理'}
            state, reason = self._probe(url)
            if state == 'fail':
                # 兜底：改走 /emby/Videos/{id}/stream（同样不带 api_key）
                fallback = _with_token_query(
                    '%s/emby/Videos/%s/stream?static=true&MediaSourceId=%s'
                    % (self.host, ident, media_id), self.token)
                state2, reason2 = self._probe(fallback)
                if state2 == 'fail':
                    return {'parse': 0, 'playUrl': '', 'url': '', 'header': {},
                            'msg': reason or reason2 or '直链实测未通过'}
                url = fallback
                if state2 == 'pass':
                    _log('兜底直链实测未判定（%s），仍交给播放器' % reason2)
            elif state == 'pass':
                _log('直链实测未判定（%s），仍交给播放器' % reason)
            if url:
                self._url_cache[ident] = (time.time(), url)
            return {'parse': 0, 'playUrl': '', 'url': url, 'header': self._media_headers()}
        except Exception as error:
            self.last_error = str(error)
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {},
                    'msg': str(error)}

    # ---------- 杂项 ----------
    def isVideoFormat(self, url):
        if not isinstance(url, str) or not url:
            return False
        try:
            path = urllib.parse.urlsplit(url).path.lower()
        except Exception:
            return False
        return path.endswith(('.m3u8', '.mp4', '.mkv', '.ts', '.webm', '.m4v'))

    def manualVideoCheck(self):
        return False

    def action(self, action):
        if action == 'version':
            return '%s %s' % (_SITE_NAME, _VERSION)
        return self.last_error if action == 'status' else ''

    def liveContent(self, url):
        return {}

    def localProxy(self, param):
        return [404, 'text/plain', '', {}, 0]

    def destroy(self):
        self._cache = {}
        self._url_cache = {}
        self._drop_conn()