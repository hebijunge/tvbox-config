# -*- coding: utf-8 -*-
# Podcast 播客 (iTunes Search API + RSS) TVBox Python 源（2026-12-16 实测新写，练手）
# 类型：播客型（iTunes 公开搜索 API + 节目 RSS）。只 GET 公开免费内容。
# 结构（实测）：搜索 https://itunes.apple.com/search?media=podcast&term=<词>&limit=50&country=CN
#   （含 collectionId/collectionName/artistName/artworkUrl100/feedUrl/primaryGenreName，中文词可搜）；
#   详情 https://itunes.apple.com/lookup?id=<collectionId>&country=CN 取 feedUrl；
#   RSS 解析 <item> 的 title/itunes:duration/enclosure url（mp3 直链，实测 TED Tech 318 集）；
#   iTunes 搜索无真分页：一次取 50 本地切 20/页，不伪造服务端分页。栏目用热门词/分类词构造+快照。
#   播放 parse:0 前 _probe_media Range 实测音频头（真直链门禁），验不过降级 parse:1。
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒/总时限 12 秒、失败条目带原因、失败不缓存、
#   vod_id 只存站内 collectionId、敏感过滤、gzip、extend 可注入镜像 host、栏目快照带 homeContent.list
#   封面非空、parse:1 兜底、完整接口默认值、header dict、localProxy 四项。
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
BAD = re.compile(r'萝莉|幼女|未成年|loli|preteen|underage|schoolgirl', re.I)
_SNAP_B64 = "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"


class Spider(_BaseSpider):
    HOSTS = ['https://itunes.apple.com']
    CLASSES = [('term:科技', '科技'), ('term:新闻', '新闻'),
               ('term:历史', '历史'), ('term:商业', '商业'),
               ('term:健康', '健康'), ('term:教育', '教育'),
               ('term:喜剧', '喜剧'), ('term:体育', '体育'),
               ('term:音乐', '音乐'), ('term:电影', '电影'),
               ('term:technology', 'Technology'),
               ('term:comedy', 'Comedy')]

    def __init__(self):
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
        self._bad_until = {}
        self._meta = {}
        self._cache = {}  # 只缓存成功结果，失败不缓存

    def getDependence(self):
        return []

    def getName(self):
        return '播客'

    def destroy(self):
        return None

    def action(self, action):
        return {}

    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'):
                        extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme,
                                   urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception:
            pass

    def _clean(self, s):
        s = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', str(s or ''), flags=re.S)
        return re.sub(r'\s+', ' ',
                      _html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()

    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why,
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}

    def _fetch(self, url, deadline, cap=4 * 1024 * 1024):
        req = urllib.request.Request(url, headers={
            'User-Agent': UA, 'Accept-Encoding': 'gzip',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept': 'application/json,application/rss+xml,text/xml,*/*'})
        with urllib.request.urlopen(
                req, timeout=min(5, max(1, deadline - time.time()))) as r:
            raw = r.read(cap)
            enc = (r.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in enc:
                raw = gzip.decompress(raw)
            elif 'deflate' in enc:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            return raw.decode('utf-8', 'ignore')

    def _get_json(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts,
                       key=lambda h: self._bad_until.get(h, 0) > time.time())
        last = '网络超时'
        for host in hosts + hosts:
            if time.time() >= deadline:
                break
            try:
                data = json.loads(self._fetch(host + path, deadline))
                if isinstance(data, dict) and 'results' in data:
                    self.host = host
                    return data, ''
                last = '接口无 results'
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
            self._bad_until[host] = time.time() + 600
        return None, last

    def _page(self, items, pg, pagecount=1, why='网络超时'):
        items = [i for i in items if i]
        return {'list': items or [self._fail(why)], 'page': pg,
                'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': 9999 if items else 0}

    def _items(self, results):
        items, seen = [], set()
        for v in results or []:
            try:
                cid = str(v.get('collectionId') or '')
                name = self._clean(v.get('collectionName') or
                                   v.get('trackName'))
                pic = str(v.get('artworkUrl100') or
                          v.get('artworkUrl60') or '')
                if not cid or cid in seen or not name or not pic:
                    continue
                if BAD.search(name):
                    continue
                seen.add(cid)
                pic = pic.replace('100x100bb', '600x600bb') \
                         .replace('60x60bb', '600x600bb')
                artist = self._clean(v.get('artistName'))
                genre = self._clean(v.get('primaryGenreName'))
                date = str(v.get('releaseDate') or '')[:10]
                it = {'vod_id': cid, 'vod_name': name, 'vod_pic': pic,
                      'vod_remarks': ' · '.join(
                          x for x in [genre, artist, date] if x),
                      'type_name': genre, 'vod_actor': artist,
                      'vod_year': date[:4],
                      '_feed': v.get('feedUrl') or ''}
                self._meta[cid] = it
                items.append(dict((k, val) for k, val in it.items()
                                  if not k.startswith('_')))
            except Exception:
                continue
        return items

    def _search(self, term, pg):
        cache_key = 'search:' + term
        items = self._cache.get(cache_key)
        why = ''
        if items is None:
            path = ('/search?media=podcast&limit=50&country=CN&term=' +
                    urllib.parse.quote(term))
            data, why = self._get_json(path)
            if not data:
                return self._page([], pg, 1, why)
            items = self._items(data.get('results'))
            if items:
                self._cache[cache_key] = items  # 只缓存成功
        pagecount = max(1, (len(items) + 19) // 20)
        return self._page(items[(pg - 1) * 20:pg * 20], pg, pagecount, why)

    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(
                base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {},
                        'list': snap['list']}
        except Exception:
            pass
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n in self.CLASSES],
                'filters': {},
                'list': self.homeVideoContent().get('list', [])}

    def homeVideoContent(self):
        lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
        if not lst or lst[0].get('vod_id') == 'fail':
            try:
                snap = json.loads(zlib.decompress(
                    base64.b64decode(_SNAP_B64)).decode())
                return {'list': snap.get('list', [])}
            except Exception:
                pass
        return {'list': lst}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        tid = str(tid or self.CLASSES[0][0])
        term = tid[5:] if tid.startswith('term:') else tid
        return self._search(term, pg)

    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        return self._search(str(key).strip(), pg)

    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            m = re.search(r'(\d+)', str(vid))
            if not m:
                continue
            cid = m.group(1)
            meta = dict(self._meta.get(cid, {}))
            feed = meta.get('_feed', '')
            if not feed:
                data, _why = self._get_json(
                    '/lookup?id=%s&country=CN' % cid,
                    deadline=time.time() + 8)
                if data and data.get('results'):
                    got = self._items(data['results'])
                    if got:
                        meta = dict(self._meta.get(cid, {}))
                        feed = meta.get('_feed', '')
            eps = []
            if feed:
                try:
                    xml = self._fetch(feed, time.time() + 10,
                                      cap=3 * 1024 * 1024)
                    for block in re.findall(r'<item>(.*?)</item>', xml,
                                            re.S)[:100]:
                        enc = re.search(
                            r'<enclosure[^>]+url="([^"]+)"', block)
                        if not enc:
                            continue
                        url = _html.unescape(enc.group(1))
                        if not url.startswith('http'):
                            continue
                        tm = re.search(r'<title>(.*?)</title>', block, re.S)
                        dm = re.search(r'<itunes:duration>([^<]+)'
                                       r'</itunes:duration>', block)
                        name = self._clean(tm.group(1) if tm else '') \
                            or '第%d集' % (len(eps) + 1)
                        if BAD.search(name):
                            continue
                        if dm:
                            name = '%s [%s]' % (name, dm.group(1).strip())
                        name = name.replace('$', '').replace('#', '')[:60]
                        eps.append('%s$%s' % (name, url))
                except Exception:
                    eps = []  # 失败不缓存，下次重试
            out.append({'vod_id': cid,
                        'vod_name': meta.get('vod_name') or cid,
                        'vod_pic': meta.get('vod_pic', ''),
                        'vod_remarks': ('%d集' % len(eps)) if eps else
                                       meta.get('vod_remarks', ''),
                        'type_name': meta.get('type_name', ''),
                        'vod_actor': meta.get('vod_actor', ''),
                        'vod_director': '',
                        'vod_year': meta.get('vod_year', ''),
                        'vod_area': '',
                        'vod_content': meta.get('vod_remarks', ''),
                        'vod_play_from': '播客音频',
                        'vod_play_url': '#'.join(eps) if eps
                                        else '加载失败$fail'})
        return {'list': out}

    def _probe_media(self, url):
        """真直链门禁：Range 实测音频头，验不过不给 parse:0。"""
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Range': 'bytes=0-1023',
                'Accept-Encoding': 'identity'})
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(1024)
                ctype = (r.headers.get('Content-Type') or '').lower()
                if 'audio' in ctype or 'mpeg' in ctype:
                    return True
                return head[:3] == b'ID3' or \
                    (len(head) > 1 and head[0] == 0xFF and
                     (head[1] & 0xE0) == 0xE0)
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        header = {'User-Agent': UA, 'Referer': 'https://podcasts.apple.com/'}
        if url.startswith('http') and self._probe_media(url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': 'audio/mpeg'}
        if not url.startswith('http'):
            url = 'https://podcasts.apple.com/'
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                'header': header}

    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp3', '.m4a', '.aac', '.mp4', '.m3u8'))

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
