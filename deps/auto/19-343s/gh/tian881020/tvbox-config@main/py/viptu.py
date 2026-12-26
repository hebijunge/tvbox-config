# -*- coding: utf-8 -*-
# [影视]VIP兔 www.viptu.com: 站点公开配置 /api/web 给出现行MacCMS采集接口与栏目, ac=detail 列表/详情/搜索, vod_play_url 内 m3u8 直连 (2026-12-20 自行实测新写)
# 规格: 单文件 class Spider(base.spider) 三重import fallback、type=3五接口、
# 移动UA、单请求5s/总12s、静态栏目秒开、失败显示原因不空白、parse=0直连优先。
import sys, re, json, time, gzip, zlib, base64, hashlib, threading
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
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage', re.I)

class Spider(_BaseSpider):
    NAME = 'VIP兔'
    CLASSES = [('13', '剧集'), ('7', '喜剧'), ('6', '动作'), ('8', '爱情'), ('9', '科幻'), ('10', '恐怖'), ('11', '剧情'), ('12', '战争'), ('29', '动漫')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''): pass
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:40] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': 9999}
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _http(self, url, referer=None, headers=None, data=None):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
        if body is not None: hdrs.setdefault('Content-Type', 'application/x-www-form-urlencoded')
        errs = []
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch) and body is None:
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
                else:
                    errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.request('POST' if body is not None else 'GET', url,
                                headers=hdrs, data=body, timeout=self._timeout(), verify=False)
                if r.text and 'cdndefend' in r.text[:2000]:
                    errs.append('站点浏览器验证拦截(HTTP %s)' % r.status_code)
                elif r.status_code < 400 and r.text:
                    return r.text
                else:
                    errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12) and not any('验证拦截' in x for x in errs):
            try:
                req = urllib.request.Request(url, headers=hdrs, data=body)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = next((e for e in errs if '验证拦截' in e), errs[-1] if errs else '网络超时')
        return ''
    def _json(self, url, referer=None, headers=None, data=None):
        text = self._http(url, referer, headers, data)
        if not text: return None
        t = text.strip()
        m = re.match(r'^[A-Za-z_$][\w$]*\((.*)\)\s*;?$', t, re.S)
        if m: t = m.group(1)
        try:
            d = json.loads(t)
            if isinstance(d, str):
                try: d = json.loads(d)
                except Exception: return d
            return d
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=''):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return base + url
        return url
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': []}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst: return {'list': lst}
        except Exception: pass
        return {'list': [self._fail()]}
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.mp3', '.m4a', '.flv', '.mkv')):
            if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
            elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url or '.m4a' in url or '.mp3' in url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer,
                'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    SITE = 'https://www.viptu.com'
    # 站点公开配置不可用时的兜底主接口与栏目 (配置里现行值, 2026-12-20 实测)
    FALLBACK_API = 'https://caiji.xgzyapi.com/api.php/provide/vod/from/xiguam3u8/'
    FALLBACK_CLASSES = [('13', '剧集'), ('7', '喜剧'), ('6', '动作'), ('8', '爱情'),
                        ('9', '科幻'), ('10', '恐怖'), ('11', '剧情'), ('12', '战争'), ('29', '动漫')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0
        self._api = self.FALLBACK_API
        self._classes = list(self.FALLBACK_CLASSES)
        self._search_apis = [('主源', self.FALLBACK_API)]
        self._cfg_done = False
    def _load_cfg(self):
        """读站点公开配置 /api/web (enc_ 编码): 取现行主采集接口、栏目、m3u8搜索源。
        只用直连 m3u8 源, 不用配置里的第三方解析线路。"""
        if self._cfg_done: return
        self._cfg_done = True
        try:
            self._begin()
            data = self._json(self.SITE + '/api/web', self.SITE + '/')
            if not isinstance(data, str) or not data.startswith('enc_'): return
            raw = base64.b64decode(data.split('_')[1])
            plain = bytes((b - i % 5) % 256 for i, b in enumerate(raw))
            cfg = json.loads(urllib.parse.unquote(plain.decode('utf-8'))).get('data') or {}
            lines = [x.strip() for x in str(cfg.get('hot_db') or '').splitlines() if x.strip()]
            if len(lines) >= 2 and lines[0].startswith('http'):
                pairs = []
                for pair in lines[1].split('|'):
                    name, sep, tid = pair.partition(',')
                    if sep and tid.strip(): pairs.append((tid.strip(), name.strip()))
                if pairs:
                    self._api = lines[0]; self._classes = pairs
            apis = []
            for line in str(cfg.get('search_api') or '').splitlines():
                f = [x.strip() for x in line.split(',')]
                if len(f) >= 2 and f[1].startswith('http') and 'm3u8' in f[1].lower():
                    if (f[0], f[1]) not in apis: apis.append((f[0], f[1]))
            if apis:
                self._search_apis = apis[:3]
                if all(a[1] != self._api for a in self._search_apis):
                    self._search_apis = [('主源', self._api)] + self._search_apis[:2]
        except Exception:
            pass
    def homeContent(self, filter=None):
        # 静态栏目秒开; 配置在后台刷新, 下次打开生效
        try:
            threading.Thread(target=lambda: type(self)()._load_cfg(), daemon=True).start()
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self._classes],
                'filters': {}, 'list': []}
    def _vod_item(self, v, api):
        name = self._clean(v.get('vod_name'))
        if not name or BAD.search(name): return None
        vid = base64.urlsafe_b64encode(json.dumps(
            {'a': api, 'i': str(v.get('vod_id'))}).encode()).decode().rstrip('=')
        it = {'vod_id': 'vip_' + vid, 'vod_name': name,
              'vod_pic': self._abs(v.get('vod_pic')),
              'vod_remarks': self._clean(v.get('vod_remarks'))}
        self._meta[it['vod_id']] = it
        return it
    def _api_list(self, api, params):
        url = api + ('&' if '?' in api else '?') + urllib.parse.urlencode(params)
        d = self._json(url, self.SITE + '/')
        if isinstance(d, dict):
            return d.get('list') or [], d
        return [], {}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin(); self._load_cfg()
        try:
            pg = max(1, int(pg or 1))
            lst, d = self._api_list(self._api, {'ac': 'detail', 't': tid, 'pg': pg})
            items = [x for x in (self._vod_item(v, self._api) for v in lst) if x]
            if not items: self._last_err = self._last_err or '列表无数据'
            pc = int(d.get('pagecount') or 0) or None
            return self._page(items, pg, pc)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin(); self._load_cfg()
        try:
            pg = max(1, int(pg or 1)); items, seen = [], set()
            for _name, api in self._search_apis:
                if time.time() > self._deadline - 1: break
                lst, _d = self._api_list(api, {'ac': 'detail', 'wd': key, 'pg': pg})
                for v in lst:
                    it = self._vod_item(v, api)
                    if it and it['vod_name'] not in seen:
                        seen.add(it['vod_name']); items.append(it)
                if len(items) >= 30: break
            if not items: self._last_err = self._last_err or '搜索无结果'
            return self._page(items[:40], pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def _decode_vid(self, vid):
        if str(vid).startswith('vip_'):
            s = str(vid)[4:]; s += '=' * (-len(s) % 4)
            d = json.loads(base64.urlsafe_b64decode(s).decode())
            return d.get('a') or self._api, str(d.get('i'))
        return self._api, str(vid)
    def detailContent(self, ids):
        self._begin(); self._load_cfg()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            try:
                api, raw_id = self._decode_vid(vid)
            except Exception:
                api, raw_id = self._api, vid
            lst, _d = self._api_list(api, {'ac': 'detail', 'ids': raw_id})
            v = lst[0] if lst else {}
            if not v:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid)); continue
            froms = str(v.get('vod_play_from') or '播放').split('$$$')
            urls = str(v.get('vod_play_url') or '').split('$$$')
            lines, groups = [], []
            for i, grp in enumerate(urls):
                eps = []
                for ep in grp.split('#'):
                    if '$' not in ep: continue
                    en, eu = ep.split('$', 1)
                    if '.m3u8' in eu or '.mp4' in eu:
                        eps.append(self._ep(en) + '$' + eu.strip())
                if eps:
                    lines.append(self._ep(froms[i]) if i < len(froms) else '线路%d' % (i + 1))
                    groups.append('#'.join(eps))
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            out.append({'vod_id': vid, 'vod_name': self._clean(v.get('vod_name')) or meta.get('vod_name', vid),
                        'vod_pic': self._abs(v.get('vod_pic')) or meta.get('vod_pic', ''),
                        'vod_remarks': self._clean(v.get('vod_remarks')),
                        'vod_actor': self._clean(v.get('vod_actor')),
                        'vod_director': self._clean(v.get('vod_director')),
                        'vod_year': self._clean(v.get('vod_year')),
                        'vod_content': self._clean(v.get('vod_content') or v.get('vod_blurb')),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        url = str(id or '')
        if url.startswith('http'):
            return self._play(url, self.SITE + '/')
        d = self.detailContent([url]).get('list') or []
        if d:
            ep = str(d[0].get('vod_play_url') or '').split('$$$')[0].split('#')[0]
            if '$' in ep:
                return self._play(ep.split('$', 1)[1], self.SITE + '/')
        return self._play('', self.SITE + '/')
