# -*- coding: utf-8 -*-
# m3u订阅直播 TVBox Python 源 (2026-12-16 实测新写, 只用公开免费直播流)
# 公开 m3u/txt 订阅解析型: extend 注入订阅地址(JSON url 或纯 URL), 默认 iptv-org 中文频道; 支持 EXTINF 与 名称,地址/#genre# 两种格式。
# 骨架: 继承 base.spider 三级导入、移动 UA、单请求 5 秒/总 12 秒、失败条目带原因、失败不缓存、
#   敏感过滤、gzip、extend 注入、栏目快照带 homeContent.list 封面非空、流探活 parse:0/死链 parse:1、
#   header dict、localProxy 四项。vod_id 只存直链 sha1 前16位, 频道表成功缓存 600 秒, 本地切片分页不伪造。

import sys, re, json, time, gzip, zlib, hashlib, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'萝莉|幼女|未成年|少女|色情|成人|loli|preteen|underage|schoolgirl|porn|erotic|nude', re.I)

class Spider(_BaseSpider):
    HOSTS = ['https://iptv-org.github.io']
    CLASSES = [('all', '全部频道'), ('General', 'General'), ('Undefined', 'Undefined'), ('News', 'News'), ('Movies', 'Movies'), ('Religious', 'Religious')]
    SNAPSHOT = [{'vod_id': '500cdd1ad3f12e75', 'vod_name': 'ABN China (720p)', 'vod_pic': 'https://i.imgur.com/zagVLQH.png', 'vod_remarks': 'Religious', 'type_name': 'Religious', '_url': 'https://mediaserver.abnvideos.com/streams/abnchina.m3u8', '_group': 'Religious'}, {'vod_id': 'db55508586ee8a7a', 'vod_name': 'Ando TV (1080p)', 'vod_pic': 'https://i.imgur.com/EpTsFVu.png', 'vod_remarks': 'Religious', 'type_name': 'Religious', '_url': 'http://play.kankanlive.com/live/1711956137852982.m3u8', '_group': 'Religious'}, {'vod_id': '1956f0f45614eb72', 'vod_name': 'Angel TV Chinese (720p)', 'vod_pic': 'https://i.imgur.com/qKLEGU7.png', 'vod_remarks': 'Religious', 'type_name': 'Religious', '_url': 'https://janya-digimix.akamaized.net/vglive-sk-999451/chinese/ngrp:angelchinese_all/playlist.m3u8', '_group': 'Religious'}]
    FALLBACK_PIC = 'https://iptv-org.github.io/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        for s in self.SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return 'm3u订阅直播'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http') and urllib.parse.urlparse(h).netloc]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _ua(self):
        return getattr(self, 'UA_OVERRIDE', UA)
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + str(why)[:80],
                'vod_pic': self.FALLBACK_PIC, 'vod_remarks': '下拉刷新重试'}
    def _public(self, it):
        return {k: v for k, v in dict(it).items() if not k.startswith('_')}
    def _remember(self, items):
        for it in items:
            if it.get('vod_id') and it['vod_id'] != 'fail':
                old = self._meta.get(str(it['vod_id']), {})
                merged = dict(old); merged.update(it)
                self._meta[str(it['vod_id'])] = merged
        return [self._public(i) for i in items]
    def _get_bytes(self, path, deadline=None, max_bytes=4000000):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts] * 2  # 单请求5秒, 总时限内重试一轮
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': self._ua(), 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                    'Referer': self.host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(max_bytes + 1)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                    if not path.startswith('http'):
                        self.host = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                                 urllib.parse.urlparse(url).netloc)
                    return raw, r.geturl(), ctype
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
                if getattr(e, 'code', None) == 429:
                    break  # 限流不重试, 避免加重封禁
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _get_json(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return json.loads(raw.decode('utf-8', 'ignore'))
    def _get_text(self, path, deadline=None, max_bytes=4000000):
        raw, _, _ = self._get_bytes(path, deadline, max_bytes)
        return raw.decode('utf-8', 'ignore')
    def _probe(self, url, deadline=None):
        """真直链门禁: Range 读头部验魔数/Content-Type, 验不过不给 parse:0。"""
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua(), 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                    return True, ctype  # 流媒体先认 Content-Type, 不等读满头部
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'):
                return True, 'application/x-mpegURL'
            if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
                return True, ctype if ctype.startswith('audio/') else 'audio/mpeg'
            if head.startswith(b'OggS'): return True, 'audio/ogg'
            if head.startswith(b'fLaC'): return True, 'audio/flac'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\xff\xd8\xff'): return True, 'image/jpeg'
            if head.startswith(b'\x89PNG'): return True, 'image/png'
            if head.startswith((b'GIF87a', b'GIF89a')): return True, 'image/gif'
            if head.startswith(b'RIFF') and head[8:12] == b'WEBP': return True, 'image/webp'
            if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                return True, ctype
            return False, ctype
        except Exception:
            return False, ''
    def _page(self, items, pg, pagecount=999, total=9999):
        items = [i for i in items if i]
        if not items and pg > 1:
            return {'list': [], 'page': pg, 'pagecount': pg - 1, 'limit': 0, 'total': 0}
        return {'list': items or [self._fail(getattr(self, '_last_err', '暂无内容'))],
                'page': pg, 'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': total if items else 0}
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        if self._home_cache:
            return {'list': self._home_cache}
        try:
            items, _, _ = self._fetch_list(self.CLASSES[0][0], 1, time.time() + 12)
            items = self._remember(items)
            if items and items[0].get('vod_id') != 'fail':
                self._home_cache = items  # 只缓存成功
                return {'list': items}
        except Exception:
            pass  # 失败不缓存, 用快照兜底, 下次重试
        return {'list': [self._public(s) for s in self.SNAPSHOT]}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_list(str(tid or self.CLASSES[0][0]), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_search(str(key or '').strip(), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        try:
            vod = self._fetch_detail(vid, time.time() + 12)
            return {'list': [self._public(vod)]}
        except Exception as e:
            meta = self._meta.get(vid, {})
            if meta.get('_url') or meta.get('vod_name'):
                vod = self._detail_from_meta(vid, meta)
                if vod: return {'list': [self._public(vod)]}
            return {'list': [dict(self._fail(str(e)), vod_id=vid or 'fail',
                                  vod_play_from='提示', vod_play_url='重试$fail')]}
    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._play(str(flag or ''), str(id or ''), time.time() + 12)
        except Exception:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                    'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mp3', '.aac', '.ogg', '.flac',
                           '.jpg', '.jpeg', '.png', '.webp', '.gif', '.txt')) \
            or u.startswith(('pics://', 'novel://'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    _M3U_PATH = '/iptv/languages/zho.m3u'
    def _channels(self, deadline):
        cache = getattr(self, '_chan_cache', None)
        if cache and time.time() - cache[0] < 600:
            return cache[1]
        text = self._get_text(self._M3U_PATH, deadline, max_bytes=6000000)
        if '#EXTM3U' not in text[:200]:
            raise IOError('m3u 内容异常')
        channels, seen = [], set()
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if not line.startswith('#EXTINF'):
                continue
            name = self._clean(line.rsplit(',', 1)[-1]) if ',' in line else ''
            logo = (re.search(r'tvg-logo="([^"]*)"', line) or [None, ''])[1]
            group = (re.search(r'group-title="([^"]*)"', line) or [None, 'Undefined'])[1] or 'Undefined'
            url = ''
            for j in range(i + 1, min(i + 4, len(lines))):
                cand = lines[j].strip()
                if cand and not cand.startswith('#'):
                    url = cand; break
            if not name or not url.startswith('http') or BAD.search(name):
                continue
            vid = hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]
            if vid in seen:
                continue
            seen.add(vid)
            channels.append({'vod_id': vid, 'vod_name': name,
                             'vod_pic': logo if logo.startswith('http') else self.FALLBACK_PIC,
                             'vod_remarks': group, 'type_name': group,
                             '_url': url, '_group': group})
        if not channels:
            raise IOError('m3u 无可用频道')
        self._chan_cache = (time.time(), channels)  # 只缓存成功
        self._remember(channels)
        return channels
    _DEFAULT_SUB = 'https://iptv-org.github.io/iptv/languages/zho.m3u'
    def init(self, extend=''):
        self._sub_url = self._DEFAULT_SUB
        try:
            if isinstance(extend, dict):
                extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    url = cfg.get('url') or cfg.get('sub') or cfg.get('host') or ''
                    if str(url).startswith('http'):
                        self._sub_url = str(url)
                elif ext.startswith('http'):
                    self._sub_url = ext
        except Exception:
            pass
    def _channels(self, deadline):
        cache = getattr(self, '_chan_cache', None)
        if cache and time.time() - cache[0] < 600 and cache[2] == self._sub_url:
            return cache[1]
        text = self._get_text(self._sub_url, deadline, max_bytes=8000000)
        channels, seen = [], set()
        def add(name, url, group):
            name = self._clean(name); group = self._clean(group) or '订阅'
            if not name or not url.startswith('http') or BAD.search(name):
                return
            vid = hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]
            if vid in seen:
                return
            seen.add(vid)
            channels.append({'vod_id': vid, 'vod_name': name, 'vod_pic': self.FALLBACK_PIC,
                             'vod_remarks': group, 'type_name': group,
                             '_url': url, '_group': group})
        if '#EXTINF' in text:
            lines = text.splitlines()
            for i, line in enumerate(lines):
                if not line.startswith('#EXTINF'):
                    continue
                name = line.rsplit(',', 1)[-1] if ',' in line else ''
                logo = (re.search(r'tvg-logo="([^"]*)"', line) or [None, ''])[1]
                group = (re.search(r'group-title="([^"]*)"', line) or [None, '订阅'])[1]
                url = ''
                for j in range(i + 1, min(i + 4, len(lines))):
                    cand = lines[j].strip()
                    if cand and not cand.startswith('#'):
                        url = cand; break
                before = len(channels)
                add(name, url, group)
                if len(channels) > before and logo.startswith('http'):
                    channels[-1]['vod_pic'] = logo
        else:
            group = '订阅'
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.endswith('#genre#'):
                    group = line.split(',')[0]
                    continue
                if ',' in line:
                    name, url = line.split(',', 1)
                    add(name, url.strip(), group)
        if not channels:
            raise IOError('订阅无可用频道, 检查 extend 地址')
        self._chan_cache = (time.time(), channels, self._sub_url)
        self._remember(channels)
        return channels
    def _slice(self, items, pg):
        total = len(items)
        pagecount = max(1, (total + 29) // 30)
        return items[(pg - 1) * 30: pg * 30], pagecount, total
    def _fetch_list(self, tid, pg, deadline):
        channels = self._channels(deadline)
        if tid and tid != 'all':
            channels = [c for c in channels if c['_group'].lower() == tid.lower()]
            if not channels:
                raise IOError('分组 %s 暂无频道' % tid)
        return self._slice(channels, pg)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        k = key.lower()
        hits = [c for c in self._channels(deadline) if k in c['vod_name'].lower()]
        if not hits: raise IOError('未找到频道: ' + key)
        return self._slice(hits, pg)
    def _detail_from_meta(self, vid, meta):
        if not meta.get('_url'): return None
        vod = dict(meta)
        vod.update({'vod_content': '直播频道 · 分组 %s · %s' % (meta.get('_group', ''), meta['_url']),
                    'vod_play_from': '直播', 'vod_play_url': '直播$' + vid})
        return vod
    def _fetch_detail(self, vid, deadline):
        meta = self._meta.get(vid, {})
        if not meta.get('_url'):
            for c in self._channels(deadline):
                if c['vod_id'] == vid:
                    meta = c; break
        vod = self._detail_from_meta(vid, meta)
        if not vod: raise IOError('频道不存在或已下线')
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('http'):
            url = pid
        else:
            meta = self._meta.get(pid, {})
            url = meta.get('_url', '')
            if not url:
                url = self._fetch_detail(pid, deadline).get('_url', '')
        if not url:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/', 'header': header}
        ok, fmt = self._probe(url, deadline)
        if ok:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt or 'application/x-mpegURL'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header}

    def _fetch_list(self, tid, pg, deadline):
        channels = self._channels(deadline)
        if tid and tid != 'all':
            hits = [c for c in channels if c['_group'].lower() == tid.lower()]
            if hits:
                channels = hits
        return self._slice(channels, pg)
