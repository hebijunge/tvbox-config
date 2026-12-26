# -*- coding: utf-8 -*-
# WordPress News (wordpress.org/news WP REST) TVBox Python 源（2026-12-16 实测新写，练手）
# 类型：WordPress 型（WP REST 公开接口）。只 GET 公开免费内容。
# 结构（实测）：文章 /news/wp-json/wp/v2/posts?per_page=20&page=<页>&_embed=wp:featuredmedia
#   （响应头 X-WP-Total/X-WP-TotalPages 给真分页；_fields 必须带 _links 否则 _embedded 特色图会丢）；
#   分类 /news/wp-json/wp/v2/categories?per_page=100（22 类，栏目快照取实测表）；
#   分类文章 posts?categories=<id>；搜索 posts?search=<词>；详情 posts/<id>?_embed=wp:featuredmedia。
#   特色图覆盖率实测约 6/20：封面链 特色图→正文首图→WordPress 官方 logotype（s.w.org 实测 200），保证非空。
#   阅读走 pics:// 图集线（正文图片）+ parse:1 原文页线，不伪造视频直链。
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒/总时限 12 秒、失败条目带原因、失败不缓存、
#   vod_id 只存站内文章 id、敏感过滤、gzip、extend 可注入镜像 host/base、栏目快照带 homeContent.list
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
DEFAULT_PIC = 'https://s.w.org/style/images/about/WordPress-logotype-wmark.png'
_SNAP_B64 = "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"
_FIELDS = ('id,date,link,title,excerpt,categories,content,_embedded,_links')


class Spider(_BaseSpider):
    BASES = ['https://wordpress.org/news/wp-json/wp/v2']
    CLASSES = [('latest', '最新'), ('cat:14', 'Releases'),
               ('cat:5', 'Development'), ('cat:10', 'General'),
               ('cat:3', 'Community'), ('cat:15', 'Security'),
               ('cat:7', 'Events'), ('cat:420', 'Podcast'),
               ('cat:191', 'Month in WordPress'), ('cat:22', 'WordCamp'),
               ('cat:8', 'Features'), ('cat:12', 'Meta'),
               ('cat:25', 'Interviews'), ('cat:380', 'Design'),
               ('cat:18', 'Testing'), ('cat:6', 'Documentation'),
               ('cat:233', 'Updates'), ('cat:13', 'Newsletter'),
               ('cat:625', 'Education'), ('cat:16', 'Store'),
               ('cat:143', 'Awards'), ('cat:24', 'Docs project'),
               ('cat:547', 'Performance')]
    CAT_NAME = dict((t[4:], n) for t, n in CLASSES if t.startswith('cat:'))

    def __init__(self):
        self.bases = list(self.BASES)
        self.base = self.bases[0]
        self._bad_until = {}
        self._meta = {}

    def getDependence(self):
        return []

    def getName(self):
        return 'WordPress News'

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
                    if cfg.get('base'):
                        extra.append(str(cfg['base']))
                    if cfg.get('host'):
                        extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra.append(ext)
            norm = []
            for h in extra:
                if not h.startswith('http'):
                    continue
                if 'wp-json' in h:
                    norm.append(h.rstrip('/'))
                else:
                    p = urllib.parse.urlparse(h)
                    norm.append('%s://%s/news/wp-json/wp/v2'
                                % (p.scheme, p.netloc))
            if norm:
                self.bases = norm + [b for b in self.bases if b not in norm]
                self.base = self.bases[0]
        except Exception:
            pass

    def _clean(self, s):
        return re.sub(r'\s+', ' ',
                      _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()

    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why,
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}

    def _get(self, path, deadline=None):
        """返回 (json, headers, why)；失败不缓存。"""
        deadline = deadline or time.time() + 12
        bases = sorted(self.bases,
                       key=lambda b: self._bad_until.get(b, 0) > time.time())
        last = '网络超时'
        for base in bases + bases:
            if time.time() >= deadline:
                break
            try:
                req = urllib.request.Request(base + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept': 'application/json',
                    'Referer': 'https://wordpress.org/news/'})
                with urllib.request.urlopen(
                        req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(6 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc:
                        raw = gzip.decompress(raw)
                    elif 'deflate' in enc:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    data = json.loads(raw.decode('utf-8', 'ignore'))
                    self.base = base
                    return data, r.headers, ''
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
            self._bad_until[base] = time.time() + 600
        return None, {}, last

    def _page(self, items, pg, pagecount=1, why='网络超时'):
        items = [i for i in items if i]
        return {'list': items or [self._fail(why)], 'page': pg,
                'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': 9999 if items else 0}

    def _pic_of(self, p):
        fm = ((p.get('_embedded') or {}).get('wp:featuredmedia') or [])
        if fm and fm[0].get('source_url'):
            return _html.unescape(fm[0]['source_url'])
        content = ((p.get('content') or {}).get('rendered') or '')
        m = re.search(r'<img[^>]+src="([^"]+)"', content)
        if m:
            return _html.unescape(m.group(1))
        return DEFAULT_PIC

    def _items(self, posts):
        items, seen = [], set()
        for p in posts or []:
            try:
                pid = str(p.get('id') or '')
                title = self._clean((p.get('title') or {}).get('rendered'))
                if not pid or pid in seen or not title or BAD.search(title):
                    continue
                seen.add(pid)
                cats = [self.CAT_NAME.get(str(c), '') for c in
                        (p.get('categories') or [])]
                cats = [c for c in cats if c]
                date = str(p.get('date') or '')[:10]
                it = {'vod_id': pid, 'vod_name': title,
                      'vod_pic': self._pic_of(p),
                      'vod_remarks': ' · '.join(
                          x for x in [date] + cats[:2] if x),
                      'type_name': cats[0] if cats else '',
                      'vod_year': date[:4],
                      'vod_content': self._clean(
                          (p.get('excerpt') or {}).get('rendered'))[:500],
                      '_link': p.get('link') or ''}
                self._meta[pid] = it
                items.append(dict((k, v) for k, v in it.items()
                                  if not k.startswith('_')))
            except Exception:
                continue
        return items

    def _posts(self, query, pg):
        path = ('/posts?per_page=20&page=%d&_embed=wp:featuredmedia'
                '&_fields=%s%s' % (pg, _FIELDS, query))
        data, headers, why = self._get(path)
        if not isinstance(data, list):
            return self._page([], pg, 1, why or '接口无数据')
        try:
            pagecount = int(headers.get('X-WP-TotalPages') or 1)
        except Exception:
            pagecount = 1
        return self._page(self._items(data), pg, max(1, pagecount), why)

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
        lst = self.categoryContent('latest', 1).get('list', [])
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
        tid = str(tid or 'latest')
        if tid.startswith('cat:'):
            return self._posts('&categories=' +
                               urllib.parse.quote(tid[4:]), pg)
        return self._posts('', pg)

    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        return self._posts('&search=' +
                           urllib.parse.quote(str(key).strip()), pg)

    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            m = re.search(r'(\d+)', str(vid))
            if not m:
                continue
            pid = m.group(1)
            meta = self._meta.get(pid, {})
            data, _h, _why = self._get(
                '/posts/%s?_embed=wp:featuredmedia' % pid)
            if isinstance(data, dict) and data.get('id'):
                title = self._clean(
                    (data.get('title') or {}).get('rendered'))
                content_html = ((data.get('content') or {})
                                .get('rendered') or '')
                imgs = []
                for u in re.findall(r'<img[^>]+src="([^"]+)"', content_html):
                    u = _html.unescape(u)
                    if u.startswith('http') and u not in imgs:
                        imgs.append(u)
                link = data.get('link') or meta.get('_link', '')
                pic = self._pic_of(data)
                text = self._clean(content_html)[:3000]
                date = str(data.get('date') or '')[:10]
            else:
                # 详情拉取失败不缓存，用列表 meta 兜底不空白
                title = meta.get('vod_name', '')
                imgs, link = [], meta.get('_link', '')
                pic = meta.get('vod_pic', DEFAULT_PIC)
                text = meta.get('vod_content', '')
                date = ''
            lines, urls = [], []
            if imgs:
                lines.append('图集')
                urls.append('正文图集%dP$pics://%s'
                            % (len(imgs), '&&'.join(imgs[:50])))
            if link:
                lines.append('阅读原文')
                urls.append('打开原文$' + link)
            if not lines:
                lines, urls = ['阅读原文'], ['打开原文$https://wordpress.org/news/']
            out.append({'vod_id': pid, 'vod_name': title or pid,
                        'vod_pic': pic,
                        'vod_remarks': date or meta.get('vod_remarks', ''),
                        'type_name': meta.get('type_name', ''),
                        'vod_year': (date or meta.get('vod_year', ''))[:4],
                        'vod_area': '', 'vod_actor': '', 'vod_director': '',
                        'vod_content': text,
                        'vod_play_from': '$$$'.join(lines),
                        'vod_play_url': '$$$'.join(urls)})
        return {'list': out}

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        header = {'User-Agent': UA,
                  'Referer': 'https://wordpress.org/news/'}
        if url.startswith('pics://'):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header}
        if re.search(r'\.(?:jpe?g|png|webp)(?:\?|$)', url, re.I):
            fmt = 'image/png' if '.png' in url.lower() else 'image/jpeg'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt}
        if not url.startswith('http'):
            url = 'https://wordpress.org/news/'
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                'header': header}

    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.jpg', '.jpeg', '.png', '.webp'))

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
