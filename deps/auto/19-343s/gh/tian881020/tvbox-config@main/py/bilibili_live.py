# -*- coding: utf-8 -*-
"""[直播]哔哩直播 TVBox/Py影视 单文件源 (type=3), 原创实现。
站点形态 (2026-12-18 自己 recon 实测): B站直播公开API: room/v3/area/getRoomList(parent_area_id/area_id/page/sort_type=online) 分区房间; xlive index/getList 推荐; xlive/web-room/v2 getRoomPlayInfo 取流(hls优先)。
规矩: 首页快照(base64+zlib)秒开+后台刷新; Redmi Turbo 3 移动UA;
单请求5s/单接口总时限12s; 失败显示「加载失败: 原因」不空白不缓存失败,
成功缓存5分钟; urllib优先, requests仅兜底。extend可传 {"host": "..."} 换域名。
"""
import base64
import gzip
import html as _html
import io
import json
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        try:
            from base import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                def log(self, *args):
                    pass
try:
    import requests as _requests
except Exception:
    _requests = None

HOST = 'https://live.bilibili.com'
NAME = '[直播]哔哩直播'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5
TOTAL_LIMIT = 12
CACHE_TTL = 300
PAGE_SIZE = 30
CLASSES = [('0', '全部'), ('2', '网游'), ('3', '手游'), ('6', '单机游戏'), ('1', '娱乐'), ('5', '电台'), ('9', '虚拟主播'), ('10', '生活'), ('11', '知识'), ('13', '赛事'), ('14', '聊天室'), ('15', '互动玩法'), ('16', '购物')]
SNAP_B64 = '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'
_BAD = ('未成年', '偷拍', '乱伦', '幼女', '萝莉')


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _safe(s):
    return str(s or '').replace('$', '＄').replace('#', '＃').strip()


def _ok_title(s):
    return not any(b in str(s or '') for b in _BAD)


def _snapshot():
    try:
        d = json.loads(zlib.decompress(
            base64.b64decode(SNAP_B64)).decode('utf-8'))
        if isinstance(d, dict) and d.get('list'):
            return d
    except Exception:
        pass
    return {'class': [{'type_id': t, 'type_name': n} for t, n in CLASSES],
            'filters': {}, 'list': []}


class Spider(BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self._cache = {}
        self._lock = threading.Lock()
        self._home_list = None
        self._refreshing = False

    def init(self, extend=''):
        ext = self._as_dict(extend)
        h = str(ext.get('host') or '').strip()
        if h:
            if not h.startswith('http'):
                h = 'https://' + h
            self.host = h.rstrip('/')
        return True

    def getName(self):
        return NAME

    def getDependence(self):
        return []

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|webm|ts|mp3|m4a)(\?|#|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    def action(self, action):
        return ''

    @staticmethod
    def _as_dict(v):
        if isinstance(v, dict):
            return v
        if isinstance(v, str) and v.strip().startswith('{'):
            try:
                d = json.loads(v)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    @staticmethod
    def _page(pg):
        try:
            return max(int(str(pg)), 1)
        except Exception:
            return 1

    @staticmethod
    def _deadline():
        return time.time() + TOTAL_LIMIT

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'error', 'vod_name': '加载失败: %s' % reason,
                'vod_pic': '', 'vod_remarks': '点返回重试'}

    def _headers(self, referer=None, extra=None):
        h = {'User-Agent': UA, 'Referer': referer or (self.host + '/'),
             'Accept': 'text/html,application/json,*/*',
             'Accept-Language': 'zh-CN,zh;q=0.9',
             'Accept-Encoding': 'gzip'}
        if extra:
            h.update(extra)
        return h

    def _req_once(self, method, url, body, headers, timeout):
        req = urllib.request.Request(url, data=body, headers=headers,
                                     method=method)
        try:
            rsp = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return e.code, '', e.headers
        except ssl.SSLError:
            ctx = ssl._create_unverified_context()
            rsp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raw = rsp.read()
        if (rsp.headers.get('Content-Encoding') or '').lower() == 'gzip':
            try:
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            except Exception:
                pass
        return rsp.getcode(), raw.decode('utf-8', 'replace'), rsp.headers

    def _req(self, method, url, deadline, data=None, json_body=None,
             headers=None, referer=None, min_len=2):
        """成功返回text; 失败抛RuntimeError(原因); 失败不缓存。"""
        body = None
        hdrs = self._headers(referer, headers)
        if json_body is not None:
            body = json.dumps(json_body).encode('utf-8')
            hdrs['Content-Type'] = 'application/json'
        elif data is not None:
            body = urllib.parse.urlencode(data).encode('utf-8')
            hdrs['Content-Type'] = 'application/x-www-form-urlencoded'
        key = method + ' ' + url + ' ' + (body.decode('utf-8', 'ignore')
                                          if body else '')
        with self._lock:
            hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        last = '未知错误'
        while True:
            remain = deadline - time.time()
            if remain <= 0.3:
                raise RuntimeError(last)
            try:
                status, text, _h = self._req_once(
                    method, url, body, hdrs, min(REQ_TIMEOUT, remain))
                if status == 200 and len(text) >= min_len:
                    with self._lock:
                        self._cache[key] = (time.time(), text)
                    return text
                last = 'HTTP %s' % status if status else '空响应'
                if status in (403, 404):
                    raise RuntimeError(last + '(站点拦截或不存在)')
            except RuntimeError:
                raise
            except Exception as e:
                if _requests is not None and deadline - time.time() > 1:
                    try:
                        r = _requests.request(
                            method, url, data=body, headers=hdrs,
                            timeout=min(REQ_TIMEOUT,
                                        deadline - time.time()),
                            verify=False)
                        r.encoding = 'utf-8'
                        if r.status_code == 200 and len(r.text) >= min_len:
                            with self._lock:
                                self._cache[key] = (time.time(), r.text)
                            return r.text
                        last = 'HTTP %s' % r.status_code
                    except Exception:
                        pass
                name = type(e).__name__
                last = '超时' if ('Timeout' in name or 'timed out' in str(e)
                                  ) else '连接失败(%s)' % name
            if deadline - time.time() <= 0.3:
                raise RuntimeError(last)
            time.sleep(0.3)

    def _get(self, url, deadline, **kw):
        return self._req('GET', url, deadline, **kw)

    def _json(self, method, url, deadline, **kw):
        text = self._req(method, url, deadline, **kw)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError('接口返回非JSON')

    def _abs(self, u):
        u = _html.unescape(str(u or '')).strip()
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    # ---- 首页: 快照秒开 + 后台刷新 ----
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                cards = self._home_fetch(self._deadline())
                if cards:
                    with self._lock:
                        self._home_list = cards[:48]
            except Exception:
                pass
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def homeContent(self, filter=None):
        self._refresh_home_bg()
        snap = _snapshot()
        with self._lock:
            lst = self._home_list or [dict(x) for x in snap.get('list') or []]
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n in CLASSES],
                'filters': snap.get('filters') or {},
                'list': lst}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or \
                [dict(x) for x in _snapshot().get('list') or []]
        return {'list': lst}

    def _list_result(self, cards, page, pagecount=None):
        if pagecount is None:
            pagecount = page + 1 if len(cards) >= PAGE_SIZE else page
        return {'list': cards, 'page': page, 'pagecount': pagecount,
                'limit': PAGE_SIZE, 'total': pagecount * PAGE_SIZE}

    def _fail_result(self, reason, page=1):
        return {'list': [self._fail_item(reason)], 'page': page,
                'pagecount': page, 'limit': PAGE_SIZE, 'total': PAGE_SIZE}

    def _detail_fail(self, vid, reason):
        return {'list': [{'vod_id': str(vid or 'error'),
                          'vod_name': '加载失败: %s' % reason,
                          'vod_pic': '', 'vod_play_from': '提示',
                          'vod_play_url': '加载失败: %s$error' % reason}]}


    API = 'https://api.live.bilibili.com'

    def _room_card(self, r):
        title = _clean(r.get('title'))
        if not title or not _ok_title(title):
            return None
        online = r.get('online') or 0
        try:
            online = int(online)
            remark = ('%.1f万人在看' % (online / 10000.0)
                      if online >= 10000 else '%d人在看' % online)
        except Exception:
            remark = ''
        return {'vod_id': str(r.get('roomid') or r.get('room_id') or ''),
                'vod_name': title,
                'vod_pic': self._abs(r.get('user_cover') or r.get('cover')
                                     or ''),
                'vod_remarks': ' · '.join(
                    x for x in [_clean(r.get('uname')), remark] if x)}

    def _rooms(self, parent_id, page, deadline):
        url = (self.API + '/room/v3/area/getRoomList?parent_area_id=%s'
               '&area_id=0&page=%d&page_size=30&platform=web'
               '&sort_type=online' % (parent_id, page))
        d = self._json('GET', url, deadline,
                       referer='https://live.bilibili.com/')
        if d.get('code') != 0:
            raise RuntimeError('直播接口code=%s' % d.get('code'))
        data = d.get('data') or {}
        cards = [c for c in (self._room_card(r)
                             for r in data.get('list') or []) if c]
        count = data.get('count') or 0
        pagecount = max(page, (int(count) + 29) // 30) if count else page
        return cards, pagecount

    def _home_fetch(self, deadline):
        cards, _pc = self._rooms('0', 1, deadline)
        return cards

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        try:
            cards, pagecount = self._rooms(str(tid or '0'), page,
                                           self._deadline())
            if not cards:
                raise RuntimeError('该分区暂无直播' if page == 1
                                   else '已到最后一页')
            return self._list_result(cards, page, pagecount)
        except Exception as e:
            return self._fail_result(str(e), page)

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return self._fail_result('关键词为空', page)
        try:
            # 公开搜索接口有风控, 退而在热门房间里按标题/主播名匹配
            deadline = self._deadline()
            found = []
            for parent_id, p in (('0', 1), ('0', 2), ('2', 1),
                                 ('3', 1), ('1', 1)):
                if deadline - time.time() < 2:
                    break
                cards, _pc = self._rooms(parent_id, p, deadline)
                found += [c for c in cards
                          if wd in c['vod_name'] or wd in c['vod_remarks']]
            if not found:
                raise RuntimeError('热门直播中未搜到「%s」(搜索接口有风控)'
                                   % wd)
            return self._list_result(found, page, page)
        except Exception as e:
            return self._fail_result(str(e), page)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        room = re.sub(r'\D', '', str(ids or ''))
        if not room or str(ids).strip() == 'error':
            return self._detail_fail(ids, '无效房间号')
        return {'list': [{'vod_id': room, 'vod_name': '直播间' + room,
                          'vod_pic': '', 'vod_remarks': '正在直播',
                          'vod_play_from': '哔哩直播',
                          'vod_play_url': '直播$' + room}]}

    def playerContent(self, flag, id, vipFlags=None):
        room = re.sub(r'\D', '', str(id or ''))
        if not room:
            return {'parse': 1, 'url': '', 'header': {}}
        url = (self.API + '/xlive/web-room/v2/index/getRoomPlayInfo'
               '?room_id=%s&protocol=0,1&format=0,1,2&codec=0,1'
               '&qn=10000&platform=web&ptype=8' % room)
        try:
            d = self._json('GET', url, self._deadline(),
                           referer='https://live.bilibili.com/' + room)
            playurl = (((d.get('data') or {}).get('playurl_info') or {})
                       .get('playurl') or {})
            best = ''
            for stream in playurl.get('stream') or []:
                for fmt in stream.get('format') or []:
                    for codec in fmt.get('codec') or []:
                        base = codec.get('base_url') or ''
                        for info in codec.get('url_info') or []:
                            full = (info.get('host') or '') + base + \
                                (info.get('extra') or '')
                            if '.m3u8' in base:
                                best = full
                                break
                            if not best:
                                best = full
                        if '.m3u8' in best:
                            break
                    if '.m3u8' in best:
                        break
                if '.m3u8' in best:
                    break
            if best:
                return {'parse': 0, 'url': best,
                        'header': {'User-Agent': UA,
                                   'Referer': 'https://live.bilibili.com/'}}
        except Exception:
            pass
        return {'parse': 1,
                'url': 'https://live.bilibili.com/' + room, 'header': {}}

