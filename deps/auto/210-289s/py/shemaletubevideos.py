# -*- coding: utf-8 -*-
import re
import sys
import gzip
import html as html_mod
import http.cookiejar
import urllib.request
import urllib.parse
import urllib.error

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def __init__(self):
            pass


# 站点结构（2026-10-23 实测，www.shemaletubevideos.com，老式 tube 脚本）：
# - 分类：/categories/ 页 h3 块给 47 个分类名与 slug；
#   列表 /videos/shemale/{slug}-recent.html、翻页 -recent-{n}.html
# - 搜索：GET /search/video/{词}（第 1 页）、/search/video/{词}/{n}/（翻页）
# - 卡片：div.th 块；标题链接在首页是 /click/video/{码}/{slug}、在分类/搜索页
#   是 /video/{slug}-{码}.html，两种都归一到后者作 vod_id（?x= 追踪参数剥掉）；
#   封面 img src（cdnimages 直链）、时长在 p.lenght（站方拼写如此）
# - 播放：视频页 video#myPlayer 的 source[data-res] 多档 mp4 直链
#   （1080p/hd/default/mobile，cdnmedia 普通 GET 验 ftyp），按档位作集数
FALLBACK_CATS = [
    ('ladyboy', 'Ladyboy'), ('bigcock', 'Bigcock'), ('asian', 'Asian'),
    ('shemalewithfemale', 'Shemale With Female'), ('cumshot', 'Cumshot'),
    ('shemalewithshemale', 'Shemale With Shemale'), ('teen', 'Teen'),
    ('blowjob', 'Blowjob'), ('anal', 'Anal'), ('solo', 'Solo'),
]


class Spider(BaseSpider):
    def getName(self):
        return 'ShemaleTubeVideos'

    def init(self, extend=''):
        self.host = 'https://www.shemaletubevideos.com'
        if extend:
            try:
                import json
                cfg = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(cfg, dict) and cfg.get('host'):
                    self.host = str(cfg['host']).rstrip('/')
            except Exception:
                pass
        self.ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/126.0.0.0 Safari/537.36')
        self.headers = {'User-Agent': self.ua,
                        'Accept-Language': 'en-US,en;q=0.9',
                        'Referer': self.host + '/'}
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))
        self.classes_cache = None

    # ---------- 基础工具 ----------
    def _clean(self, s):
        s = html_mod.unescape(s or '')
        s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def _fetch(self, url, referer='', timeout=30):
        headers = dict(self.headers)
        if referer:
            headers['Referer'] = referer
        data = b''
        try:
            req = urllib.request.Request(url, headers=headers)
            r = self.opener.open(req, timeout=timeout)
            try:
                data = r.read()
            finally:
                r.close()
        except urllib.error.HTTPError as e:
            try:
                data = e.read()
            except Exception:
                data = b''
        except Exception:
            return ''
        try:
            if data[:2] == b'\x1f\x8b':
                data = gzip.decompress(data)
            return data.decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _probe(self, url, referer='', timeout=12):
        headers = {'User-Agent': self.ua}
        if referer:
            headers['Referer'] = referer
        try:
            req = urllib.request.Request(url, headers=headers)
            r = self.opener.open(req, timeout=timeout)
            try:
                return r.read(1024)
            finally:
                r.close()
        except Exception:
            return b''

    # ---------- 列表解析 ----------
    def _canon(self, href):
        """两种卡片链接归一到 /video/{slug}-{码}.html。"""
        m = re.search(r'/click/video/([A-Za-z0-9]+)/([a-z0-9-]+)', href or '')
        if m:
            return '%s/video/%s-%s.html' % (self.host, m.group(2), m.group(1))
        m = re.search(r'(/video/[a-z0-9-]+-[A-Za-z0-9]+\.html)', href or '')
        if m:
            return self.host + m.group(1)
        return ''

    def _parse_cards(self, html):
        cards, seen = [], set()
        if not html:
            return cards
        for m in re.finditer(r'<div class="th">', html):
            seg = html[m.start():m.start() + 2600]
            am = re.search(r'<a href="([^"]+)" class="ha">', seg)
            if not am:
                continue
            vid = self._canon(am.group(1))
            if not vid or vid in seen:
                continue
            seen.add(vid)
            pm = re.search(r'<img src="([^"]+)" alt="([^"]*)"', seg)
            dm = re.search(r'<p class="lenght">([^<]*)</p>', seg)
            title = self._clean(pm.group(2)) if pm else ''
            if not title:
                tm = re.search(r'class="ha">([^<]*)</a>', seg)
                title = self._clean(tm.group(1)) if tm else ''
            if not title:
                continue
            cards.append({
                'vod_id': vid,
                'vod_name': title,
                'vod_pic': pm.group(1) if pm else '',
                'vod_remarks': self._clean(dm.group(1)) if dm else '',
                'style': {'type': 'rect', 'ratio': 1.78},
            })
        return cards

    def _pagecount(self, html, pg, cards, marker):
        # 站方分页器是滑动窗口（只给当前页 ±7）、没有末页链接，
        # 总页数不可信：满页（40 条）就报 pg+1 让壳继续翻，短页即末页
        if cards and len(cards) >= 40:
            return pg + 1
        return pg

    def _classes(self):
        if self.classes_cache:
            return self.classes_cache
        cats = [{'type_id': '__all', 'type_name': '全部视频'}]
        html = self._fetch(self.host + '/categories/')
        for m in re.finditer(
                r'<h3><a href="[^"]*/videos/shemale/([a-z0-9-]+)-(?:popular|recent)'
                r'\.html" class="ha">([^<]+)</a></h3>', html or ''):
            slug, name = m.group(1), self._clean(m.group(2))
            if slug and name and all(c['type_id'] != slug for c in cats):
                cats.append({'type_id': slug, 'type_name': name})
        if len(cats) < 10:
            cats = [{'type_id': s, 'type_name': n} for s, n in FALLBACK_CATS]
        self.classes_cache = cats
        return cats

    # ---------- 接口 ----------
    def homeContent(self, filter):
        return {'class': self._classes(), 'filters': {}}

    def homeVideoContent(self):
        # 站点首页的「今日视频」块时常整块空白（站方缓存问题），
        # 首页推荐改走稳定的全站热门列表
        html = self._fetch(self.host + '/videos/shemale/all-popular.html')
        return {'list': self._parse_cards(html)}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if tid == '__all':
            stem = '%s/videos/shemale/all-recent' % self.host
            marker = r'/videos/shemale/all-recent-(\d+)\.html'
        else:
            stem = '%s/videos/shemale/%s-recent' % (self.host, tid)
            marker = (r'/videos/shemale/%s-recent-(\d+)\.html'
                      % re.escape(tid))
        url = stem + ('.html' if pg == 1 else '-%d.html' % pg)
        html = self._fetch(url)
        cards = self._parse_cards(html)
        pagecount = self._pagecount(html, pg, cards, marker)
        return {'list': cards, 'page': pg, 'pagecount': pagecount,
                'limit': len(cards), 'total': pagecount * len(cards)}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        kw = urllib.parse.quote(str(key).strip())
        if pg == 1:
            url = '%s/search/video/%s' % (self.host, kw)
        else:
            url = '%s/search/video/%s/%d/' % (self.host, kw, pg)
        html = self._fetch(url)
        cards = self._parse_cards(html)
        pagecount = self._pagecount(
            html, pg, cards, r'/search/video/[^"/]+/(\d+)/')
        return {'list': cards, 'page': pg, 'pagecount': pagecount,
                'limit': len(cards), 'total': pagecount * len(cards)}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            page_url = str(ids[0]) if ids else ''
        else:
            page_url = str(ids)
        if not page_url:
            return {'list': []}
        html = self._fetch(page_url)
        tm = re.search(r'<h1><span>([^<]+)</span></h1>', html or '')
        pm = re.search(r'<video id="myPlayer"[^>]*poster="([^"]+)"', html or '')
        if not pm:
            pm = re.search(r'poster="([^"]+)"', html or '')
        eps = []
        vm = re.search(r'<video id="myPlayer".*?</video>', html or '', re.S)
        if vm:
            for sm in re.finditer(
                    r'<source data-res="([^"]+)"[^>]*src="([^"]+)"', vm.group(0)):
                eps.append('%s$%s' % (sm.group(1), sm.group(2)))
        if not eps:
            return {'list': []}
        vod = {
            'vod_id': page_url,
            'vod_name': self._clean(tm.group(1)) if tm else page_url,
            'vod_pic': pm.group(1) if pm else '',
            'vod_remarks': '',
            'vod_play_from': '正片',
            'vod_play_url': '#'.join(eps),
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        url = str(id)
        header = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        if '.mp4' in url:
            head = self._probe(url, referer=self.host + '/')
            if b'ftyp' in head[:16] or not head:
                return {'parse': 0, 'jx': 0, 'url': url, 'header': header}
            return {'parse': 0, 'jx': 0, 'url': url, 'header': header}
        return {'parse': 1, 'jx': 1, 'url': url, 'header': header}

    def isVideoFormat(self, url):
        u = (url or '').lower()
        return '.m3u8' in u or '.mp4' in u

    def localProxy(self, params):
        # 只返 3 段 [状态码, mime, bytes]
        try:
            if isinstance(params, dict) and params.get('type') == 'pic':
                url = params.get('url', '')
                if url:
                    req = urllib.request.Request(
                        url, headers={'User-Agent': self.ua,
                                      'Referer': self.host + '/'})
                    r = self.opener.open(req, timeout=15)
                    try:
                        raw = r.read()
                    finally:
                        r.close()
                    if raw[:3] == b'\xff\xd8\xff':
                        return [200, 'image/jpeg', raw]
                    if raw[:8] == b'\x89PNG\r\n\x1a\n':
                        return [200, 'image/png', raw]
                    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
                        return [200, 'image/webp', raw]
        except Exception:
            pass
        return [404, 'text/plain', b'']

    def destroy(self):
        pass
