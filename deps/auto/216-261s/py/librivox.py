# -*- coding: utf-8 -*-
# LibriVox 听书型 TVBox Python源（2026-12-16 实测新写）
# 接口：librivox.org/api/feed/audiobooks/?format=json，limit/offset分页，extended=1取sections listen_url mp3直链；
# 实测搜索：title=^前缀、author=子串（genre参数站方500不用），栏目用精选作者构造；封面由url_zip_file的archive id拼services/img。公版有声书。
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
_SNAP_B64 = "eJydl81u4zYQx1+F8KUtEMSSLH/xUvhjk2xQY4PGu0VRLAhKoi2uZdIgKSfGIqeih75DDy1aFAvspbei1+ZVui36Fh3KlpOasVD1aFH/P38ezgxHbxtxRrVuYPTV24bZrBjhCfxoZNQwbRonaPtQ0CWzjz988+7vr9/9+d23H3785Y/ffm7cnaB/yWhuUqkwzbVhwlFfUsHQYLt2RJnweMGEdqSjlKqMaTTerR+R65QumF4xqphjcf1o7djucpO5woEyaa7QSAoq0Lh45Yje3FDu/u0JVQs0LZaO6FbS3fVZMqcKDbIMNr2Sx5HzJXXDNcjYLRWJYmhcrB8R3/AscXd+oWPY+Yti7YhwzZRwhZe5PaJXxdoRYaSkMK5yaB/fv2/cvYaVjEPmFQm5lslOHnatxv7eZ4TMhUFyhibWEY0UqGT50orH9p3UmJXGzSZVccrX7FSqeVMzteYx002+nDdja0KW1oHEhQPxur5PMh4pvpa3pZ9iSzhEWyYNP+j99f579PuvKOzjsIX99va/PrC2g0PWz5gxTGlLO72RaKh4wnRd1mxrQqJCDZxev4qz3d1h9rHXx4HnULYOKYcZowt0IXPN6rJFVkpSKyVxVoXVKbEgdC0P+32HKzzkumJinnOBnmuohaQu2mqrJrxQk6WupAseghbilu/AtQ/hpinX6BpOxB7uFVU04fXDZ8CEaDAhq51DFWRQQvZwu4OD0IHsHEJes1gxg86pSrZtuQ6cLsRkXogruR5lXA8Hbl04NTy9YcJs0JfQkzUazCC9a0eucNhYA2r1xOt7YRVk39tBBm1bvV7PoewfUg6SNWySK1YU8EUeLzIWMaU26IyL2uFMQU9mIKyiDMtQ+h4OA+x1Dyk7TpVcQAyKfjgGE8F07f6SWgMiZyQ5MHhcH2XxYgDzA4fKKY8XyUZrtqnLIrcyEuUmg0OtSrqwjJSP/aeyruNUw+T+J9iXCfTxc5GwW0Qz2AOVTz+p3Zd3cDRPuHyCsEw4pwN3nHoY8zWHEWkklyypHbOkEJO4EFfeYP0yZAEOWk+FrHcI9lJEDCZCgaaKxguNoBtf0hWtnfz5zoeYwoe8sSaErmnlTdZ74LUNz+Ht+s5wQOFGh33hZNF5KreTbK3B4MGAzK1BFeC+WG043Y7SdW7as/sfohzmbgTXxjMtV/IEvZLZKfLrYs5o4UOYNSFe5eDS2ici9BQft5ye0nV6ykSaFErjXErN7JlfKVn/clsWJmRuTcjKOlTWc2vfYsKnLreu02JeihhOeSqXH2k0ohH/H0kJBsRIGA1iq69szO3yrHvY6+BWy+Fz2s1UweiLBpHMDbpkOtenMMmgC4YommxM+mntK8/6EWr9yBvrV1nrZe3Abec9Mat2nVI/kxIG8NR+aRkOnzyqdiOabR1Isnf4T4Q+Dts4cLPSuY8/p4JmCRpSIZhaUgHnPpSbVMras6EqnEhUOsFwvTWqrKPyEuzaGTGEcn999w/BMjXn"

class Spider(_BaseSpider):
    HOSTS = ['https://librivox.org']
    CLASSES = [('latest', '全部有声书'), ('author:austen', 'Jane Austen'), ('author:dickens', 'Charles Dickens'), ('author:shakespeare', 'Shakespeare'), ('author:doyle', 'Arthur Conan Doyle'), ('author:twain', 'Mark Twain'), ('author:poe', 'Edgar Allan Poe'), ('author:dumas', 'Alexandre Dumas'), ('author:wilde', 'Oscar Wilde'), ('author:verne', 'Jules Verne'), ('author:bronte', 'Brontë')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'LibriVox听书'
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

    # ---- LibriVox 听书 API ----
    def _cover(self, b):
        m = re.search(r'archive\.org/(?:compress|download)/([^/]+)/', str(b.get('url_zip_file') or ''))
        if m: return 'https://archive.org/services/img/' + urllib.parse.quote(m.group(1))
        return 'https://archive.org/services/img/librivoxaudio'
    def _item(self, b):
        name = self._clean(b.get('title'))
        if not name or BAD.search(name): return None
        authors = ', '.join(self._clean((a.get('first_name') or '') + ' ' + (a.get('last_name') or ''))
                            for a in (b.get('authors') or []))
        it = {'vod_id': str(b.get('id')), 'vod_name': name, 'vod_pic': self._cover(b),
              'vod_remarks': '%s章 · %s' % (b.get('num_sections') or '?', b.get('totaltime') or ''),
              'vod_actor': authors, 'vod_year': str(b.get('copyright_year') or ''),
              'vod_content': self._clean(b.get('description'))[:2000]}
        self._meta[it['vod_id']] = it
        return it
    def _books(self, params, pg):
        params = dict(params, format='json', limit=24, offset=(pg - 1) * 24)
        data = self._get_json('/api/feed/audiobooks/?' + urllib.parse.urlencode(params))
        books = (data or {}).get('books') or []
        if data is not None and not books: self._last_err = '接口无数据'
        return self._page([self._item(b) for b in books], pg)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'latest')
            if tid.startswith('author:'):
                return self._books({'author': tid[7:]}, pg)
            return self._books({}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        # 实测：title 只支持 ^前缀匹配，author 为子串匹配；先 title 后 author
        try:
            pg = max(1, int(pg or 1)); k = str(key).strip()
            r = self._books({'title': '^' + k}, pg)
            if r['list'] and r['list'][0].get('vod_id') != 'fail': return r
            return self._books({'author': k}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            data = self._get_json('/api/feed/audiobooks/?' + urllib.parse.urlencode(
                {'format': 'json', 'id': vid, 'extended': 1}))
            books = (data or {}).get('books') or []
            if not books:
                m = self._meta.get(vid, {})
                out.append(dict(m, vod_id=vid,
                                vod_name=m.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='听书', vod_play_url='重试$' + vid))
                continue
            b = books[0]
            eps = []
            for s in b.get('sections') or []:
                u = str(s.get('listen_url') or '')
                if u.startswith('http'):
                    eps.append(self._ep(s.get('title') or ('第%s章' % s.get('section_number'))) + '$' + u)
            it = self._item(b) or {'vod_id': vid, 'vod_name': self._clean(b.get('title')), 'vod_pic': self._cover(b)}
            genres = ', '.join(g.get('name') or '' for g in (b.get('genres') or []))
            it.update({'type_name': genres, 'vod_play_from': 'LibriVox MP3',
                       'vod_play_url': '#'.join(eps) if eps else '打开原页$' + str(b.get('url_librivox') or '')})
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            d = self.detailContent([url]).get('list') or []
            if d:
                ep = str(d[0].get('vod_play_url') or '').split('#')[0]
                if '$http' in ep: url = ep.split('$', 1)[1]
        return self._play(url, 'https://librivox.org/', 'audio/mpeg')
