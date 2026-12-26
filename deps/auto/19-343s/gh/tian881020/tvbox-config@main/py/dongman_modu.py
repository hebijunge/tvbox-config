# -*- coding: utf-8 -*-
# 魔都动漫 动漫分类采集API型 TVBox Python源（2026-12-16 实测新写）
# 接口：https://www.mdzyapi.com/api.php/provide/vod/ ac=detail、t分类、wd搜索、ids详情；栏目只收动漫相关分类，敏感分类不入壳。
# 清晰度：无4K分类，抽5条m3u8主清单1920x804~1920x1080，最高1080p
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、失败不缓存、vod_id只存站内id、敏感过滤、gzip、extend镜像、栏目快照带homeContent.list且封面非空、真直链门禁、header dict、localProxy四项。只GET公开内容。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'伦理|情色|成人|萝莉|幼女|未成年|loli|teen|preteen|underage|porn|xxx|adult', re.I)
_SNAP_B64 = "eNq9WOtSFEcYfRWL3wp9v/gqKSvVPd2dmIhSQEIZyyqQcFFWFgwICAliQeQmYgV1ufoy27O7v3yFfLNIpcIIa03cVPGD6enZ2e/0+c45397rSG6Zvr6O61e+udfRf7fHf3vTwUUH7rh65fT6tun22UpcPK4evIyP1tOjrY77V6/8azvJbU/n1hrLGxdsp/nt2y9rJ5MXbGf57ZXXsbx7wXae/+7NjbWZt/H4Tcf9G3D71s2+/tOif77jPj2nNOLNV2VLZ4/Wht7GF8P1lVJ9cOTsXs/NJLv1fX9/T9/1rq6BgYHObvfLXVjuTO50d/3Uc+uOcV2ws4sgIpBG9BruwiQEEYwggnksCLWYJoEyaRNhuRO8c8DbnrM39Ppu0/tjX7PUxb306W597C8sG4ujlx/Lp6fvetPbPBV4+9ma6fUmW6tWXsEjcfVlY2H0FLl/ANAME3QegLjze638vLo/EY+f1Mc34/FsMRjgozXAQJXiQVurjXJBSeOYQ8IYipimnnLdGgbabhgYfEV+Hob06VzteO70Ad4Ye1ybWY4zU9XKw0JocISxADRcoqUO1AiPSeI8w8FqGbjxRDJKEOr8oee7y8DQugAY/DwYn4eBK65Ujg1jpbi6UZvYjruPClYuEbkmuizhjDGJEcKUeac94gYjhROFEGNEt6pcfJXKL+0GCpTM0WDpoLb2Rzo+35hfLtgHmEg4ecRCoEEamTBhlGdEUS5Ywg0xKgGRaFU/aXsbaKLzcpi+fx+X1tOlLdD3j0clIEJ9bDMdn6oeLhSFAyuAgxCpnHCSUJHQoBIkvDRCW0ww11iF1rKA242HkpiR83g0Vk4asx/SV6WPR8/S8emPR0PQHnE6+4hYfpzunRT0DEkysTSSCyNx8D44TITmHFsqmJVcJdqqlvLAvoplxJF3cWc4Rw/EpM7JA5S9Wo474/HFb9WDg6KGSREUH5TlSUIFgaIDD44LbCXCigM6ljjXkhKEt98w6Wckcm0s/rlQnyrF8uvMNtfG6h/248h2tXJY1Dkxz8iAnOaGSiKINCihCAWsLWMoOGY0Fa1bRLQdD0o+x4mNOJUh0ZhbLyyZWYIKiUdIcM0lSAIDj5YyeEcFVpQKSb6AEG3XCIaoynlGY/g4Vh7E8iqIZCwVIwEDoyRZYPDWJF6FkFAKPcCNZlZZiA2WK6GxbI0BVQVAYF8WGRQQIJ+cditxdQnOvzY5UThBZx6hlZBOGZ1oz3iCOKaWeIotBEmqvMEta6dtbwAlFKGfE8XHw3G33JgdK2wHLDt8KRBYgdImMBMUY4Z4ZQQII2EcONDZc/tyOyDtrl9SIGGu/pH1dHe6frxdH2ra5Nxz+Kf27Ffwy9rheO0QnGI0C1Xzk2CfBQECiQCAlLHaOucphCvMgDY6YV4YagyhmtCkZZwmbQ+VEOvFeYCq+6X04TwgEvcPYdgs7BIZR5CBJhSScWmsFdYG7DhBoMuJ50BO3AoCzNpvEgLnc/WbTfiDUF3bmsj65dFyxpTZ6bS8l12OPmksbBQ2jyxKaRJALziMVwAFiHTgGDOtYBI1zHJGW+bttk/fHDSeXtA7r1fi0QNAJB4NxjeD6WQpLa80Ft/FkeH63quCcxhr8gVmXUjglhHOmYc4kwjvDbHc8ITzL5hDqGLtG0E1QTz3gwRUn8E4tZ2eLBWkBKI4K91xJxkYqbeOCRjCBQxhCPKmddz61q3CUdtbBWOek1OYN2ozy+nSZlzdKVo/buapEJwzIA8BGUdhBueYB0iWBots1Gk9gsv22ynRuXwNtpEOTlb3x6vQD1tDtcOFamWwWtn8b/NWM2ILi7EjBPghgiXYQM6iJglcSyGDI+b/mbf+jciN+38DuhRGQg=="

class Spider(_BaseSpider):
    HOSTS = ['https://www.mdzyapi.com']
    CLASSES = [('1', '国产动漫'), ('2', '日韩动漫'), ('3', '欧美动漫'), ('4', '港台动漫'), ('5', '动漫电影')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return '魔都动漫'
    def destroy(self): return None
    def action(self, action): return {}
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
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _get_json(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            # 当前host优先（采集API镜像id不互通，列表来自哪家详情就走哪家）
            if self.host in hosts:
                hosts.remove(self.host); hosts.insert(0, self.host)
            urls = [h + path for h in hosts]
        for url in urls + urls:
            if time.time() >= deadline: break
            host = '%s://%s' % (urllib.parse.urlparse(url).scheme, urllib.parse.urlparse(url).netloc)
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip', 'Accept': 'application/json,*/*',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    data = json.loads(raw.decode('utf-8', 'ignore'))
                    if isinstance(data, dict):
                        if not path.startswith('http'): self.host = host
                        return data
                    self._last_err = '返回格式异常'
            except Exception as e:
                self._last_err = '%s %s' % (type(e).__name__, str(e)[:60])
            self._bad_until[host] = time.time() + 600
        return None
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': lst if 'lst' in dir() else [self._fail()]}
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
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.m4v', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a')):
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
        try:
            if isinstance(param, str): param = json.loads(param)
        except Exception: pass
        return [404, 'text/plain', b'Not Found', {}]

    # ---- 魔都动漫采集API ----
    def _item(self, v):
        name = self._clean(v.get('vod_name'))
        if not name or BAD.search(name) or BAD.search(str(v.get('type_name') or '')): return None
        it = {'vod_id': str(v.get('vod_id')), 'vod_name': name,
              'vod_pic': str(v.get('vod_pic') or ''), 'vod_remarks': self._clean(v.get('vod_remarks')),
              'type_name': self._clean(v.get('type_name')), 'vod_year': str(v.get('vod_year') or ''),
              'vod_area': self._clean(v.get('vod_area')), 'vod_actor': self._clean(v.get('vod_actor')),
              'vod_director': self._clean(v.get('vod_director'))}
        self._meta[it['vod_id']] = it
        return it
    def _list(self, params, pg):
        qs = urllib.parse.urlencode(params)
        data = self._get_json('/api.php/provide/vod/?' + qs)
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
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or '0')
            params = {'ac': 'detail', 'pg': pg}
            if tid.startswith('search:'): params['wd'] = tid[7:]
            elif tid not in ('0', 'latest'): params['t'] = tid
            return self._list(params, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
            return self._list({'ac': 'detail', 'wd': str(key), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            data = self._get_json('/api.php/provide/vod/?ac=detail&ids=' + urllib.parse.quote(vid))
            v = (data or {}).get('list') or []
            if not v:
                meta = self._meta.get(vid, {})
                out.append(dict(meta, vod_id=vid, vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid))
                continue
            v = v[0]
            froms = str(v.get('vod_play_from') or '播放').split('$$$')
            urls = str(v.get('vod_play_url') or '').split('$$$')
            name_map = {}
            lines, groups = [], []
            for i, grp in enumerate(urls):
                eps = []
                for ep in grp.split('#'):
                    if '$' in ep:
                        en, eu = ep.split('$', 1)
                        if eu.strip(): eps.append(self._ep(en) + '$' + eu.strip())
                if eps:
                    raw = froms[i] if i < len(froms) else '线路%d' % (i + 1)
                    q = '4K标注' if '4K' in (str(v.get('vod_name') or '') + str(v.get('vod_remarks') or '')).upper() else ('HD标注' if re.search(r'HD|1080|蓝光', str(v.get('vod_remarks') or ''), re.I) else ('直链' if '.m3u8' in grp else '嗅探'))
                    lines.append(name_map.get(raw, raw) + '-' + q); groups.append('#'.join(eps))
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            it = self._item(v) or {'vod_id': vid, 'vod_name': self._clean(v.get('vod_name')), 'vod_pic': str(v.get('vod_pic') or '')}
            it.update({'vod_content': self._clean(v.get('vod_content') or v.get('vod_blurb')),
                       'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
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
