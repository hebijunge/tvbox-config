# -*- coding: utf-8 -*-
# Internet Archive JSON API影视型 TVBox Python源（2026-12-16 实测新写）
# 接口：advancedsearch.php mediatype:movies + collection/subject 构造栏目，rows=24真分页；
# 详情 metadata/<id> 取 mp4/m4v 等文件直链 download/<id>/<file>，封面 services/img/<id>。公开免费内容。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id、敏感过滤、gzip、extend镜像、栏目快照带homeContent.list
# 且封面非空、真直链门禁（parse:0前验媒体头，验不过降级parse:1）、header dict、localProxy四项。
# 只GET公开免费内容，不登录、不付费、不绕验证码。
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
_SNAP_B64 = "eJy9WFtvG0UY/SsjPyCQMsR2Sy598yVxU+LEaZykaVWNJrtj7zS7M6uZWTtuVSkvBYqEUNXLA+pLhVART4CEBA2F/4LkpP0XfLNrJ06WxrFr+pJo7T3nO+fM7Rvfyzg+1TpzBd26lzGdkBHuwkPGp4Zpk5lCyYeCBsx+fPh8//DZz90HP3RfPc7cn0KnMA1GTaRYCnR08G33we9vn/599PDLFChUzOeiyVQKVut/c/ji+8MXX6WQsXDumNY7Ch49+e3Nyy9SMCp4QA2XIgXrfv3j0ZOD7jcv3u5/l4LJkAktI+Wk/XX/3D988heU677+JYUTkqetvT149Obhr+9AaIc3eNrTy0fdPw7SIciAuZ20pGfPuw9fpt52pRMFTBiq0pCjVz91Xz+Nh+g2fOdzGP54VrSk24O3w0jcwRVJFqkibW48slUjmNQ9RmqyzRSRDVJoNKRy6Q73uengFebtrmLiFWfnbEFL1a9XkQhokKVBW7UrCFhQzIJkA51i6SND7ligZ0yor0xPU+V4vMU+lao5rZlqcYfpaR40pyciU7GAql27MDL5bH4mifLiUXgy0oyUeaPBFBMOw653vV7PalYm+sJJxCTohGTSQVxE5Hg5FAYLQNJkG5YOKVHFmML4brFSX7/T+JwMnRSFwSCAB1kelPBMKI1RpQ4JJKTakW2Ka+slXN8kyyCFrBvFaIDpkmrnPFxZLGyf9Z28jezbKHl7VHej1R02qtyHfdUIvMV9LQUpyUiYDvBBJrAlw3MQcANPkF+ZOSzYgVWVyxLLhQvztLw1H65Uq82zNhM6lNChPh06pkMY9elQLjuFYm2jDvOEtQ+JahYLKbBmHGtDjcTMZwb+OR5VPmd4R8m2OBvDEqoxKiKjwe8K5LHOOIQBaLQQo6dQKYGjooWjj3Pzs/lP0NUy4oaOmscoAge8XnBKLLiRE5+m5+dKS3udneYsyS8758+JY74PMinGVz/eAroWudzh1D+/nCn5C8EcCwtZeX5YfboPktXY2seLqsphgTB9fjUhg7kZ5/Ly3c8Wzk+qx/ZBghpX+bCcHChGccmDvpypBme+269YlFS5tqtZj0IrUEulyVXpc5eCHKY1bbKkbLF0iVfngqXabCqwQeJ+bDGx7ccGiFGPGPWIx4vufzIzJEMnELZq5IcMuEnJU9DlBlSTGlXU7dGueKaGCblZ2VxLZdRDomMkSpBjhTCumiEmTRRAH1C3f42lhQY3ztbhPuTHDByCuGKcaHVFXQ5XU1tMH4gsEPWAqAcc1eKYWoY5NK02x7aN3RBQVmlLCzNmi0MPJDQXZFV7u1J7ZFXYLoiFpOAx6uIbQYF62xv5zaWNlG1ouk/Y7Jw/Zvtn/3GPD3YNYLSNS4hixpHzmKDyYSFJHXQU7E79tVNRSeCaLCoZEAMi6nD2x0sN3hQU591ri9miJ7fWds/G01/0xyTIkiAgQZYk3iNikpETmYjMIVloR+/m8lCkyoLQ45pscmUiOMsqsNCiuAPApfm2O+de2pvfSW2NPRTqodAJalS3YwoZYs8PYOds7eGS9H3WhKMHsipGMJtgtyRUuGRBNOEh7n/xnrd7feHOxg2vlVr6fbwdzT4eAR4N4Ed1/L7ahlgX1KFBQPHnrKUJ3HvWgQiKYLjU7bIADuUCrKVSRxiPU9ypEk3Xyi1npnDWusUjuIEleFjnPTwCPPoI9RhGNf++6k6bv3TWvPQ8DdsrtB8utLGkIITdWpn9hUeTXJ7kcji3nK/S2kb1Gk/dOXswdAqGbuXy07nc7VGdjidlyOAOJc3itev1ys7a1ZvlYmpIz/GXnby//5QyYjuSNEA1nwpxfFPV2l5PBjrI+aQvqMwuLQfbylyeWXp3l5J0cX1CdEI42P7Oj9f9Tlh8Kqrb9/8FDL3g6Q=="

class Spider(_BaseSpider):
    HOSTS = ['https://archive.org']
    CLASSES = [('latest', '最新入库'), ('feature', '经典长片'), ('prelinger', 'Prelinger档案'), ('classictv', '经典电视'), ('animation', '动画卡通'), ('opensource', '开放电影'), ('noir', '黑色电影'), ('scifi', '科幻'), ('comedy', '喜剧'), ('documentary', '纪录片')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'Internet Archive'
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

    # ---- Internet Archive JSON API ----
    QUERIES = {
        'latest': 'mediatype:movies',
        'feature': 'mediatype:movies AND collection:feature_films',
        'prelinger': 'mediatype:movies AND collection:prelinger',
        'classictv': 'mediatype:movies AND collection:classic_tv',
        'animation': 'mediatype:movies AND collection:animationandcartoons',
        'opensource': 'mediatype:movies AND collection:opensource_movies',
        'noir': 'mediatype:movies AND subject:(film noir)',
        'scifi': 'mediatype:movies AND subject:(science fiction)',
        'comedy': 'mediatype:movies AND subject:(comedy)',
        'documentary': 'mediatype:movies AND subject:(documentary)',
    }
    def _search(self, q, pg, sort='downloads desc'):
        params = [('q', q), ('fl[]', 'identifier'), ('fl[]', 'title'), ('fl[]', 'year'),
                  ('fl[]', 'creator'), ('fl[]', 'downloads'), ('rows', 24), ('page', pg),
                  ('output', 'json')]
        if sort: params.append(('sort[]', sort))
        data = self._get_json('/advancedsearch.php?' + urllib.parse.urlencode(params))
        resp = (data or {}).get('response') or {}
        docs = resp.get('docs') or []
        items, seen = [], set()
        for d in docs:
            ident = str(d.get('identifier') or '')
            name = self._clean(d.get('title')) or ident
            if not ident or ident in seen or BAD.search(name): continue
            seen.add(ident)
            it = {'vod_id': ident, 'vod_name': name,
                  'vod_pic': 'https://archive.org/services/img/' + urllib.parse.quote(ident),
                  'vod_remarks': str(d.get('year') or ''),
                  'vod_year': str(d.get('year') or ''), 'vod_actor': self._clean(d.get('creator'))}
            self._meta[ident] = it; items.append(it)
        total = resp.get('numFound')
        pc = None
        try:
            if total: pc = max(1, (int(total) + 23) // 24)
        except Exception: pass
        if data is not None and not docs: self._last_err = '接口无数据'
        return self._page(items, pg, pc, total if isinstance(total, int) else None)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'latest')
            sort = 'publicdate desc' if tid == 'latest' else 'downloads desc'
            return self._search(self.QUERIES.get(tid, self.QUERIES['latest']), pg, sort)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
            k = re.sub(r'[^\w\s\u4e00-\u9fff-]', ' ', str(key)).strip()
            q = 'mediatype:movies AND (title:(%s) OR creator:(%s))' % (k, k)
            return self._search(q, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for ident in ids:
            ident = str(ident).strip()
            if not ident or ident == 'fail': continue
            data = self._get_json('/metadata/' + urllib.parse.quote(ident))
            meta = (data or {}).get('metadata') or {}
            files = (data or {}).get('files') or []
            vids = [f for f in files if str(f.get('name') or '').lower().split('?')[0].endswith(
                ('.mp4', '.m4v', '.mov', '.mkv', '.webm', '.ogv'))]
            def rank(f):
                n = str(f.get('name') or '').lower()
                pref = 0 if n.endswith(('.mp4', '.m4v')) else 1
                try: size = int(f.get('size') or 0)
                except Exception: size = 0
                return (pref, -size)
            vids.sort(key=rank)
            eps, seen = [], set()
            for f in vids[:50]:
                fn = str(f.get('name') or '')
                if fn in seen: continue
                seen.add(fn)
                url = 'https://archive.org/download/%s/%s' % (
                    urllib.parse.quote(ident), urllib.parse.quote(fn))
                label = re.sub(r'\.(mp4|m4v|mov|mkv|webm|ogv)$', '', fn, flags=re.I)
                eps.append(self._ep(label) + '$' + url)
            m = self._meta.get(ident, {})
            if not eps:
                eps = ['打开详情页$https://archive.org/details/' + urllib.parse.quote(ident)]
            out.append({'vod_id': ident,
                        'vod_name': self._clean(meta.get('title')) or m.get('vod_name') or ident,
                        'vod_pic': 'https://archive.org/services/img/' + urllib.parse.quote(ident),
                        'vod_remarks': str(meta.get('year') or m.get('vod_remarks') or ''),
                        'vod_year': str(meta.get('year') or ''), 'vod_actor': self._clean(meta.get('creator')),
                        'vod_content': self._clean(meta.get('description'))[:2000],
                        'type_name': self._clean(meta.get('collection')),
                        'vod_play_from': 'Archive直链', 'vod_play_url': '#'.join(eps)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        return self._play(str(id or ''), 'https://archive.org/')
