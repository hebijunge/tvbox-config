# -*- coding: utf-8 -*-
# Digitalbook.io 听书型 TVBox Python源（2026-12-17 实测新写，打法：Next数据还原）
# 站点：digitalbook.io，免费公版有声书（LibriVox/Gutenberg 目录聚合），整章 mp3 直链。
# 结构实测：Next App Router，数据在 self.__next_f.push([1,"..."]) RSC flight 分片里；
#   还原法=抠分片字符串→JSON反转义拼接→按 {"id":..,"guid":"<32hex>"} 特征定位书对象
#   →括号平衡提取完整JSON（列表含 title/author/image/sample/genres/length，
#   详情含 description/chapters[{title,url,duration,narrators}]/suggested相关推荐）。
#   栏目 /audiobooks/popular|trending|featured 与 /audiobooks/genre/<slug>，
#   一页约60本、站方忽略page参数，本地切20/本分页不伪造；
#   搜索页SSR无结果，走站方公开搜索接口 /api/search/books?format=audiobook&field=keywords&query=（GET）。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id(guid)、敏感过滤、gzip、extend镜像、
# 栏目快照带homeContent.list且封面非空、真直链门禁（parse:0前验媒体头，验不过降parse:1）、
# header dict、localProxy四项。只GET公开免费内容，不登录、不付费、不绕验证码。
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
BAD = re.compile(r'伦理|情色|成人|萝莉|幼女|未成年|loli|preteen|underage|porn|xxx', re.I)
LOGO = 'https://www.digitalbook.io/favicon-96x96.png'
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://www.digitalbook.io']
    CLASSES = [('popular', '热门'), ('trending', '趋势'), ('featured', '精选'),
               ('genre:mystery', '悬疑'), ('genre:fantasy', '奇幻'), ('genre:sci-fi', '科幻'),
               ('genre:horror', '恐怖'), ('genre:romance', '言情'), ('genre:history', '历史'),
               ('genre:childrens', '儿童'), ('genre:classics', '经典'), ('genre:poetry', '诗歌'),
               ('genre:biography', '传记'), ('genre:fiction', '小说'),
               ('genre:young-adult', '青少年')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'Digitalbook听书'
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
                'vod_pic': LOGO, 'vod_remarks': '下拉刷新重试'}
    def _get_text(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            if self.host in hosts:
                hosts.remove(self.host); hosts.insert(0, self.host)
            urls = [h + path for h in hosts]
        for url in urls + urls:
            if time.time() >= deadline: break
            host = '%s://%s' % (urllib.parse.urlparse(url).scheme, urllib.parse.urlparse(url).netloc)
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept': 'text/html,application/json,*/*',
                    'Accept-Language': 'en-US,en;q=0.9,zh-CN;q=0.8', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(6 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if len(text) > 2000 and ('__next_f' in text or '"guid"' in text):
                        if not path.startswith('http'): self.host = host
                        return text
                    self._last_err = '页面无数据(疑似挑战页)'
            except Exception as e:
                self._last_err = '%s %s' % (type(e).__name__, str(e)[:60])
            self._bad_until[host] = time.time() + 600
        return None
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            if pg > 1:
                return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 0, 'total': 0}
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else pg,
                'limit': len(items), 'total': total if total is not None else len(items)}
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
    def _play(self, url, referer, fmt='audio/mpeg'):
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

    # ---- Next RSC 数据还原 ----
    def _flight_text(self, page):
        parts = []
        for m in re.finditer(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', page or '', re.S):
            try:
                parts.append(json.loads('"' + m.group(1) + '"'))
            except Exception:
                continue
        return '\n'.join(parts)
    def _balanced_obj(self, text, start):
        depth, in_str, esc = 0, False, False
        for i in range(start, min(len(text), start + 400000)):
            c = text[i]
            if in_str:
                if esc: esc = False
                elif c == '\\': esc = True
                elif c == '"': in_str = False
            elif c == '"':
                in_str = True
            elif c in '{[':
                depth += 1
            elif c in '}]':
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        return ''
    def _books_from_page(self, page):
        flight = self._flight_text(page)
        books, seen = [], set()
        for m in re.finditer(r'\{"id":\d+,"guid":"([0-9a-f]{32})"', flight):
            guid = m.group(1)
            if guid in seen: continue
            raw = self._balanced_obj(flight, m.start())
            if not raw: continue
            try:
                b = json.loads(raw)
            except Exception:
                continue
            if not isinstance(b, dict) or not b.get('title'): continue
            seen.add(guid)
            books.append(b)
        return books
    def _item(self, b):
        name = self._clean(b.get('title'))
        if not name or BAD.search(name) or b.get('explicit'): return None
        if b.get('isAudiobook') is False: return None
        author = self._clean(b.get('author')) or ', '.join(b.get('authors') or [])
        hours = ''
        try:
            if b.get('length'): hours = '%.1f小时' % (int(b['length']) / 3600.0)
        except Exception: pass
        genres = [self._clean(g) for g in (b.get('genres') or [])]
        it = {'vod_id': str(b.get('guid')), 'vod_name': name,
              'vod_pic': str(b.get('image') or '') or LOGO,
              'vod_remarks': ' · '.join(x for x in [author, hours,
                                  ('评分%s' % b['rating']) if b.get('rating') else ''] if x),
              'vod_actor': author,
              'type_name': genres[0] if genres else '',
              'vod_content': self._clean(b.get('description'))[:2000]}
        self._meta[it['vod_id']] = it
        return it
    def _slice_page(self, books, pg):
        items = [self._item(b) for b in books]
        items = [i for i in items if i]
        if not items:
            self._last_err = '列表解析为空'
            return self._page([], pg)
        pagecount = (len(items) + 19) // 20
        return self._page(items[(pg - 1) * 20:pg * 20], pg,
                          pagecount=pagecount, total=len(items))
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'popular')
            if tid.startswith('genre:'):
                path = '/audiobooks/genre/' + urllib.parse.quote(tid[6:])
            elif tid in ('popular', 'trending', 'featured'):
                path = '/audiobooks/' + tid
            else:
                path = '/audiobooks/popular'
            text = self._get_text(path)
            if text is None: return self._page([], pg)
            return self._slice_page(self._books_from_page(text), pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1)); k = str(key or '').strip()
            if not k or BAD.search(k): return self._page([], 1)
            text = self._get_text('/api/search/books?' + urllib.parse.urlencode(
                {'format': 'audiobook', 'field': 'keywords', 'query': k}))
            books = []
            if text:
                try:
                    data = json.loads(text)
                    if isinstance(data, list): books = data
                except Exception:
                    books = self._books_from_page(text)
            if not books: self._last_err = '无搜索结果'
            return self._slice_page(books, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            text = self._get_text('/audiobook/' + urllib.parse.quote(vid) + '/x')
            meta = self._meta.get(vid, {})
            books = self._books_from_page(text) if text else []
            book = None
            for b in books:
                if str(b.get('guid')) == vid and b.get('chapters'):
                    book = b; break
            if book is None:
                for b in books:
                    if str(b.get('guid')) == vid:
                        book = b; break
            if book is None:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_pic=meta.get('vod_pic') or LOGO,
                                vod_play_from='Digitalbook MP3', vod_play_url='重试$' + vid))
                continue
            it = self._item(book) or dict(meta, vod_id=vid)
            eps, narrators = [], []
            for ch in book.get('chapters') or []:
                u = str(ch.get('url') or '')
                if u.startswith('http') and '.mp3' in u.lower():
                    eps.append(self._ep(ch.get('title') or '章节') + '$' + u)
                for n in ch.get('narrators') or []:
                    if n and n not in narrators: narrators.append(n)
            if narrators:
                it['vod_director'] = it.get('vod_actor', '')
                it['vod_actor'] = ', '.join(narrators[:3])
            if eps:
                it['vod_remarks'] = '%d章 · %s' % (len(eps), it.get('vod_remarks', ''))
            play_from, play_url = 'Digitalbook MP3', '#'.join(eps)
            if not eps:
                sample = str(book.get('sample') or '')
                play_url = ('试听$' + sample) if sample.startswith('http') \
                    else '打开原页$' + self.host + '/audiobook/' + vid + '/x'
            related = []
            for b in books:
                if str(b.get('guid')) != vid and b.get('title') and not b.get('explicit'):
                    related.append(self._ep(b['title']) + '$' + str(b['guid']))
                if len(related) >= 12: break
            if related:
                play_from += '$$$相关推荐'
                play_url += '$$$' + '#'.join(related)
            it.update({'vod_play_from': play_from, 'vod_play_url': play_url})
            self._meta[vid] = it
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            d = self.detailContent([url]).get('list') or []
            if d:
                ep = str(d[0].get('vod_play_url') or '').split('$$$')[0].split('#')[0]
                if '$http' in ep: url = ep.split('$', 1)[1]
        return self._play(url, self.host + '/', 'audio/mpeg')
