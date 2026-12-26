# -*- coding: utf-8 -*-
# [影视]西瓜影视 kanmovie.com.cn 聚合 TVBox Python源（2026-12-18 自行实测新写，批次7）
# 首页 kanmovie /api/home、详情 /api/detail-snapshot（多线含m3u8直链优先）、分类/搜索走极速采集API直连。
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
_SNAP_B64 = "eNrNmFlPHNkVx78K4imRBrj7Mm9RlIeRoiSKkqeRFd3VbszSYrEHjzyyxwaDIdhksI0NHmS8MTHIMLZjaLx8ma7q5mm+Qk6x2GNXF9C0HUWIbqiqc7vrV+f8z//cb9tdjxkcbP+y7etv24dGyuEfJQ//tPeYoTA41P5F2+7BPtMbssNfJ6/X64/HTqQLF+pvZ9L55+nNtfbzX7R9ENvbf6YUCkNrsy/gr1yQHzC95qAgeEsmHufiXF9hUDL/ulp53Cjo9EBh0PbiT40iusvFLG49bBQxPFgcsfK49ma6UdDQqeKgZ2uNIkxfqbcR7KvL6asnJ3bfckFnzEApDI0U4956VZ+otJ8/ARf0lCAPdtLjTL/fpzF4bsSUS52uv/c7oRjNFsrO7q9T/89otVJJ5n9M7z6sVsb2T5dLLjt7amioPPhlV1ep92Rnd2lwuNRrToZsrS7XfyYMdOmIguQUq6i1x8RoEi2OzBrKkbTSdnaXT+4vORB6zcDpLH/baysrgvN0YTF3W/CE4LHu3dRe4EgwA9k5gjDfP2YGgsmOZTkw//rdUTfUv3PpLsb3FM6ePds5OGz7z43sgMBYc3RMFN/0dH7TMzRcLpm+X4FwXCOrArcsYsNjUFQzIZggASuJFfnEIAg9JojeIUDQG77DnCOlPyaQjj9PNl4nq9drdy7Xpp4UEMjWIDv3Plzu6Te+C67pgu8kMCK6A3dhg0zQImLMBMJIymioCQZzxwUWwXWeDbbcAEZ6dSkZHa9NjOdgbC9dTmau1iauNCAhOjDuQOJjHlnVNsODUMzzGfFiLXl7qTb7slkSiGACJLxFETHqcfDRIOo0US5EIZSKnhgUC7IiXb2/d68fUEhuLoCsFFBoOR+U1Ozj+09ePkk2xiEZkrfX0u9nm84HgiVQUMh4jgSjzCmvlEdaCycp00J6E5Euygeox3RjNF8ZF6+nF24eEUMmxc1hgKeTS4PVR+nc0+rGv5MHj6uvV35T+/nBb4/BggMLzr0yLBp4wYxZp4RlFNTSCIwNYaZYJ9j2/Fi+MB7dTjeeZs3mCCyqG6vAYjekOSLyMCKw7nGJeIGcplJF4+GDmGLERh8lRyEaqzX5vyMiFeJ54ZwBHsk/b9QrzaomB4lUHUJ1SauZ49ZwZqkM0bmAnQ3SCkWzhnpAauzRFMfoI7hl3RCYkQY4ktWfdvtIenGyNr5Om84O6B6QHUQrC7wpeAossTXBMwo4ItgL5SLHB/TVRtlxCI3WVVRigT+msX1hMak8Sh4+q01PNo+BZBIKIqF1xExhq6QkJGofPTUuRgH1GZstks+EIXNZp4ZHzL7fxNBSscjh+Nd6cm+ufuFisjxXHx8tdJyZ0+wu9Y2U+k5m9vO912KMOyld9Bjk04covffIYxa09UozdbxCASXbvj1WxATpxtqxG3XkBOEC5Xrs+FyysFy/dyt58LwNvmMyP5+s3j+GiOgO3kWRMVApWePFTKJIhKdCcK28kYYi91k0hLRYNQzl+sv21uXtKzPpxmyyUKluTqZz0+ncYjaOXls7JhmmufdBMk0CA3OuqPXwwygxymmF8ecg8/6+WtGTnLr+6c8dv//j3//Q9re/fvWXY+qJo9gZIp0xmnGtDXKUcG0UhrHI+0iLafD/oZ78enbljSa29Puf00vL1Y2btRtTTU6uInqvsTYeCaiLECErQFc5FRhSQ1hUZM0LZxSwHOml0Ya2FOu8Lb1xFACuu7PnnDOl7j09FYjiXHtJxtaSiRnotNurs+nCUzDsydpY/dHF2tZidePCLhx4cNXKVLGulOFzyjtpjhsPdigb7ICXdcxLzgLl0YM/iV448CtB4cBxKBzsdjaf6leewdfAuDiB9rZAjmLrbz1MF1YO5Xd62JTcqbA/9VNBST6HFu5WN++mt+8ko6sFdN4ts9+H8k5WZUUVhBeAgUVqKbFKW4S5J9GCuxcgckUptUMH0CDV0NDu7nJ9uqr6EAqMvSifUj9OwtCbefuNrWR6uTUsULdgUSxVMliA4jEPXoNtwVJITI0/EMv+GJnPGDD519YKlTcHBy5ON980D4flG/byenXzeu32m2R8DF5bgxMMAxnCGEEtEUEFEs4aa63gYPtt4fSzC4ciQpEkrCk4WGv5SeBAOUmZo5PefFqb2KxPryejk+n0UnpvHJL6l1d30hcXobyzrYSlH2pLMy1SI9rD7EI5Zth4Bw3McEccFjAvxWjEoZXWuIu92+s9QrHVJ9ebLzZMMaK5XZbffVWtAKIpqLdkaqs2u9gaHCWM4JYJGiwBLliaSGSg1jhBYYQSx6u3g+1x0Wh9RHv8ISWpOMttTVYrlXRtFp7P9v0W+TinA1hixoONQSAHPpBoxJgxxGBj1aF8ULar2ez8ID8xoHwfgw57yEx1RECZqGDoV1qpCL9GBEoNU9DRlIZcsp8jgTD5pHykzFVZurIEsg11X9v6Ibn2ssUao1w6GMYxfJKAw0KBs5Yo28ISlJEj9DSEiPrcM+iJ8/8FkMpC+A=="

class Spider(_BaseSpider):
    NAME = '西瓜影视'
    HOSTS = ['https://www.kanmovie.com.cn']
    CLASSES = [('latest', '[影视]最近更新'), ('movie', '[影视]电影'), ('drama', '[影视]电视剧'), ('cn', '[影视]国产剧'), ('kr', '[影视]韩剧'), ('jp', '[影视]日剧'), ('us', '[影视]欧美剧'), ('th', '[影视]泰剧'), ('anime', '[动漫]动漫'), ('variety', '[影视]综艺')]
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

    # ---- 西瓜影视：kanmovie首页/snapshot + 极速采集分类搜索 ----
    JSZY = 'https://jszyapi.com'
    CAT_T = {'movie': '10', 'drama': '3', 'anime': '25', 'variety': '32',
             'cn': '20', 'kr': '5', 'jp': '6', 'us': '3', 'th': '7'}
    def _item(self, v):
        name = self._clean(v.get('name') or v.get('vod_name'))
        if not name or BAD.search(name): return None
        vid = str(v.get('apiId') or ('jszyapi.com~' + str(v.get('vod_id'))))
        it = {'vod_id': vid, 'vod_name': name, 'vod_pic': self._abs(v.get('pic') or v.get('vod_pic')),
              'vod_remarks': self._clean(v.get('remarks') or v.get('vod_remarks')),
              'type_name': self._clean(v.get('typeName') or v.get('vod_class')),
              'vod_year': str(v.get('year') or v.get('vod_year') or ''),
              'vod_area': self._clean(v.get('area') or v.get('vod_area')),
              'vod_actor': self._clean(v.get('actor') or v.get('vod_actor'))}
        self._meta[vid] = it
        return it
    def _home_list(self):
        data = self._json(self.host + '/api/home', self.host + '/')
        return [self._item(v) for v in (data or {}).get('videos') or []]
    def _jszy(self, params, pg):
        qs = urllib.parse.urlencode(params)
        data = self._json(self.JSZY + '/api.php/provide/vod?' + qs, self.JSZY + '/')
        if not data or not data.get('list'):
            if data is not None: self._last_err = '接口无数据'
            return self._page([], pg)
        items = [self._item(v) for v in data['list']]
        try: pc = int(data.get('pagecount') or 0) or None
        except Exception: pc = None
        return self._page(items, pg, pc)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'latest')
            if tid == 'latest':
                items = [i for i in self._home_list() if i]
                if pg > 1:
                    return self._jszy({'ac': 'detail', 'pg': pg}, pg)
                return self._page(items[:60], pg, 999)
            return self._jszy({'ac': 'detail', 't': self.CAT_T.get(tid, '10'), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            return self._jszy({'ac': 'detail', 'wd': str(key), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            data = self._json(self.host + '/api/detail-snapshot?id=' + urllib.parse.quote(vid, safe='~'),
                              self.host + '/')
            v = (data or {}).get('video') if isinstance(data, dict) else None
            if not v and meta.get('vod_name'):
                # snapshot 404时按片名补线（取含m3u8的候选）
                d3 = self._json(self.host + '/api/detail-lines?name=' +
                                urllib.parse.quote(meta['vod_name']), self.host + '/')
                best = None
                for cand in (d3 or {}).get('items') or []:
                    if self._clean(cand.get('name')) != meta['vod_name']: continue
                    if '.m3u8' in str(cand.get('playUrl') or ''):
                        best = cand; break
                    best = best or cand
                if best:
                    v = {'name': best.get('name'), 'pic': best.get('pic'),
                         'remarks': best.get('remarks'), 'content': best.get('content'),
                         'playFrom': best.get('playFrom'), 'playUrl': best.get('playUrl'),
                         'actor': best.get('actor'), 'area': best.get('area'),
                         'year': best.get('year'), 'typeName': best.get('typeName')}
            if not v and vid.startswith('jszyapi.com~'):
                num = vid.split('~')[-1]
                d2 = self._json(self.JSZY + '/api.php/provide/vod?ac=detail&ids=' + urllib.parse.quote(num),
                                self.JSZY + '/')
                lst = (d2 or {}).get('list') or []
                if lst:
                    v = {'name': lst[0].get('vod_name'), 'pic': lst[0].get('vod_pic'),
                         'remarks': lst[0].get('vod_remarks'), 'content': lst[0].get('vod_content'),
                         'playFrom': lst[0].get('vod_play_from'), 'playUrl': lst[0].get('vod_play_url'),
                         'actor': lst[0].get('vod_actor'), 'area': lst[0].get('vod_area'),
                         'year': lst[0].get('vod_year'), 'typeName': lst[0].get('type_name')}
            if not v:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid))
                continue
            froms = str(v.get('playFrom') or '播放').split('$$$')
            urls = str(v.get('playUrl') or '').split('$$$')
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
            if not lines:
                nm = self._clean(v.get('name')) or meta.get('vod_name', '')
                if nm:
                    d3 = self._json(self.host + '/api/detail-lines?name=' + urllib.parse.quote(nm),
                                    self.host + '/')
                    for cand in (d3 or {}).get('items') or []:
                        if self._clean(cand.get('name')) != nm: continue
                        cu = str(cand.get('playUrl') or '').split('$$$')
                        for grp in cu:
                            if '.m3u8' not in grp: continue
                            eps = []
                            for ep in grp.split('#'):
                                if '$' in ep:
                                    en, eu = ep.split('$', 1)
                                    if eu.strip(): eps.append(self._ep(en) + '$' + eu.strip())
                            if eps:
                                lines.append('直链'); groups.append('#'.join(eps)); break
                        if lines: break
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            out.append({'vod_id': vid, 'vod_name': self._clean(v.get('name')) or meta.get('vod_name', vid),
                        'vod_pic': self._abs(v.get('pic')) or meta.get('vod_pic', ''),
                        'vod_remarks': self._clean(v.get('remarks')),
                        'type_name': self._clean(v.get('typeName')),
                        'vod_year': str(v.get('year') or ''), 'vod_area': self._clean(v.get('area')),
                        'vod_actor': self._clean(v.get('actor')),
                        'vod_content': self._clean(v.get('content')),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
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
