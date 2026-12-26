# -*- coding: utf-8 -*-
# [影视]非凡资源 api.ffzyapi.com MacCMS采集API TVBox Python源（2026-12-18 自行实测新写，批次7）
# 接口 /api.php/provide/vod/ ac=detail/t/wd/ids；伦理片类(34)不入栏目。
# 骨架：单文件 class Spider(base.spider) 五接口+契约方法、三重import fallback+urllib fallback、
# 首页base64+zlib快照秒开+后台刷新、Redmi Turbo 3移动UA、单请求5s/总12s、
# 失败显示「加载失败:原因」不空白不缓存失败。只用免费公开接口，不登录不付费不破解会员。
import sys, re, json, time, gzip, zlib, base64, threading
import html as _html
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
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage|伦理片|情色|擦边', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    NAME = '非凡资源'
    HOSTS = ['https://api.ffzyapi.com']
    CLASSES = [('0', '[影视]最新'), ('6', '[影视]动作片'), ('7', '[影视]喜剧片'), ('8', '[影视]爱情片'), ('9', '[影视]科幻片'), ('10', '[影视]恐怖片'), ('11', '[影视]剧情片'), ('12', '[影视]战争片'), ('13', '[影视]国产剧'), ('14', '[影视]香港剧'), ('15', '[影视]韩国剧'), ('16', '[影视]欧美剧'), ('20', '[影视]纪录片'), ('21', '[影视]台湾剧'), ('22', '[影视]日本剧'), ('23', '[影视]海外剧'), ('24', '[影视]泰国剧'), ('25', '[影视]大陆综艺'), ('26', '[影视]港台综艺'), ('27', '[影视]日韩综艺'), ('28', '[影视]欧美综艺'), ('29', '[动漫]国产动漫'), ('30', '[动漫]日韩动漫'), ('31', '[动漫]欧美动漫'), ('32', '[动漫]港台动漫'), ('33', '[动漫]海外动漫'), ('36', '[短剧]短剧')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._meta = {}; self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)): extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext) if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception: pass
    # ---- 通用 ----
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def _begin(self):
        self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _unwrap(self, text):
        t = (text or '').strip()
        if t.startswith('"') and t.endswith('"'):
            try:
                u = json.loads(t)
                if isinstance(u, str): return u
            except Exception: pass
        return text
    def _http(self, url, referer=None, headers=None):
        """GET文本：base.fetch -> requests -> urllib 三级fallback，单请求<=5s。"""
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        errs = []
        # 1) 宿主 base.fetch
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch):
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    return self._unwrap(text)
                errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 2) requests（若环境有）
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
                if r.status_code < 400 and r.text:
                    return self._unwrap(r.text)
                errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 3) urllib fallback
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    return self._unwrap(raw.decode('utf-8', 'ignore'))
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _json(self, url, referer=None, headers=None):
        text = self._http(url, referer, headers)
        if not text: return None
        try:
            data = json.loads(text)
            return data if isinstance(data, (dict, list)) else None
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=None):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return (base or self.host) + url
        return url
    def homeContent(self, filter=None):
        try:
            threading.Thread(target=lambda: type(self)().homeVideoContent(), daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        self._begin()
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': [self._fail()]}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0): return True
                if head[:4] in (b'OggS', b'\x1aE\xdf\xa3') or head[4:8] == b'ftyp': return True
                return any(k in ct for k in ('video', 'audio', 'mpegurl', 'octet-stream'))
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip()
        path = url.lower().split('?')[0]
        if url.startswith('http'):
            if self._probe_media(url, header):
                if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
                elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer, 'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # ---- MacCMS采集API ----
    def _item(self, v):
        name = self._clean(v.get('vod_name'))
        if not name or BAD.search(name) or BAD.search(str(v.get('type_name') or '')): return None
        it = {'vod_id': str(v.get('vod_id')), 'vod_name': name,
              'vod_pic': self._abs(v.get('vod_pic')), 'vod_remarks': self._clean(v.get('vod_remarks')),
              'type_name': self._clean(v.get('type_name')), 'vod_year': str(v.get('vod_year') or ''),
              'vod_area': self._clean(v.get('vod_area')), 'vod_actor': self._clean(v.get('vod_actor')),
              'vod_director': self._clean(v.get('vod_director'))}
        self._meta[it['vod_id']] = it
        return it
    def _list(self, params, pg):
        qs = urllib.parse.urlencode(params)
        data = None
        for host in self.hosts:
            data = self._json(host + '/api.php/provide/vod/?' + qs, host + '/')
            if data and data.get('list'):
                self.host = host; break
        if not data or not data.get('list'):
            if data is not None: self._last_err = '接口无数据'
            return self._page([], pg)
        items = [self._item(v) for v in data['list']]
        try: pc = int(data.get('pagecount') or 0) or None
        except Exception: pc = None
        try: total = int(data.get('total') or 0) or None
        except Exception: total = None
        return self._page(items, pg, pc, total)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or '0')
            params = {'ac': 'detail', 'pg': pg}
            if tid not in ('0', 'latest'): params['t'] = tid
            return self._list(params, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            return self._list({'ac': 'detail', 'wd': str(key), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            data = self._json(self.host + '/api.php/provide/vod/?ac=detail&ids=' + urllib.parse.quote(vid), self.host + '/')
            v = (data or {}).get('list') or []
            if not v:
                meta = self._meta.get(vid, {})
                out.append(dict(meta, vod_id=vid, vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid))
                continue
            v = v[0]
            froms = str(v.get('vod_play_from') or '播放').split('$$$')
            urls = str(v.get('vod_play_url') or '').split('$$$')
            lines, groups = [], []
            for i, grp in enumerate(urls):
                eps = []
                for ep in grp.split('#'):
                    if '$' in ep:
                        en, eu = ep.split('$', 1)
                        if eu.strip(): eps.append(self._ep(en) + '$' + eu.strip())
                if eps:
                    raw = froms[i] if i < len(froms) else '线路%d' % (i + 1)
                    lines.append('直链' if 'm3u8' in raw else raw); groups.append('#'.join(eps))
            if lines:
                pairs = sorted(zip(lines, groups), key=lambda p: '.m3u8' not in p[1])
                lines = [p[0] for p in pairs]; groups = [p[1] for p in pairs]
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            it = self._item(v) or {'vod_id': vid, 'vod_name': self._clean(v.get('vod_name')), 'vod_pic': self._abs(v.get('vod_pic'))}
            it.update({'vod_content': self._clean(v.get('vod_content') or v.get('vod_blurb')),
                       'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        url = str(id or '')
        if not url.startswith('http'):
            d = self.detailContent([url]).get('list') or []
            if d:
                for grp in str(d[0].get('vod_play_url') or '').split('$$$'):
                    for ep in grp.split('#'):
                        if '$http' in ep:
                            url = ep.split('$', 1)[1]
                            if '.m3u8' in url: break
                    if '.m3u8' in url: break
        return self._play(url, self.host + '/')
