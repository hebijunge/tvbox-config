# -*- coding: utf-8 -*-
import re
import sys
import gzip
import html as html_mod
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


class Spider(BaseSpider):
    def getName(self):
        return 'PunishBang'

    def init(self, extend=''):
        self.host = 'https://www.punishbang.com'
        self.ua = ('Mozilla/5.0 (Linux; Android 13; Redmi K70) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0 Mobile Safari/537.36')
        self.headers = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        self.classes_cache = None

    # ---------- 基础工具 ----------
    def _unescape(self, s):
        if not s:
            return ''
        return html_mod.unescape(s).replace('\xa0', ' ')

    def _clean(self, s):
        s = self._unescape(s or '')
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def fetch(self, url):
        data = b''
        try:
            req = urllib.request.Request(url, headers=self.headers)
            r = urllib.request.urlopen(req, timeout=25)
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

    def _parse_cards(self, html):
        videos = []
        seen = set()
        pat = re.compile(
            r'<a href="https://www\.punishbang\.com/videos?/(\d+)/([^"/]+)/" '
            r'class="card js-link">')
        pos = list(pat.finditer(html or ''))
        for idx, m in enumerate(pos):
            vid, slug = m.group(1), m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            end = pos[idx + 1].start() if idx + 1 < len(pos) else m.start() + 2200
            seg = html[m.start():min(end, m.start() + 2200)]
            im = re.search(r'data-src="(https://cdn1\.punishbang\.com/[^"]+?\.jpg)"', seg)
            tm = re.search(r'card__title" title="([^"]+)"', seg)
            if not tm:
                tm = re.search(r'card__title"[^>]*>([^<]+)', seg)
            dm = re.search(r'<span class="flag">([0-9:]+)</span>', seg)
            videos.append({
                'vod_id': '%s/%s' % (vid, slug),
                'vod_name': self._clean(tm.group(1)) if tm else '',
                'vod_pic': im.group(1) if im else '',
                'vod_remarks': dm.group(1) if dm else '',
            })
        return videos

    def _result(self, html, pg):
        videos = self._parse_cards(html)
        pagecount = pg + 1 if len(videos) >= 40 else pg
        return {'list': videos, 'page': pg, 'pagecount': pagecount,
                'limit': 40, 'total': pagecount * 40}

    def _block_url(self, base, block_id, pg, sort='post_date'):
        q = urllib.parse.urlencode({
            'mode': 'async', 'function': 'get_block', 'block_id': block_id,
            'sort_by': sort, 'from': pg})
        return '%s?%s' % (base, q)

    # ---------- 接口 ----------
    def _classes(self):
        if self.classes_cache is not None:
            return self.classes_cache
        classes = []
        seen = set()
        html = self.fetch(self.host + '/categories/')
        for m in re.finditer(
                r'<a href="https://www\.punishbang\.com/categories/([a-z0-9-]+)/" '
                r'class="card card--primary" title="([^"]+)"', html or ''):
            slug, name = m.group(1), self._clean(m.group(2))
            if slug in seen or not name:
                continue
            seen.add(slug)
            classes.append({'type_id': slug, 'type_name': name})
        self.classes_cache = classes
        return classes

    def homeContent(self, filter):
        html = self.fetch(self.host + '/')
        try:
            classes = self._classes()
        except Exception:
            classes = []
        return {'class': classes, 'list': self._parse_cards(html)}

    def homeVideoContent(self):
        html = self.fetch(self.host + '/')
        return {'list': self._parse_cards(html)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        base = '%s/categories/%s/' % (self.host, tid)
        url = base if pg == 1 else self._block_url(
            base, 'list_videos_common_videos_list', pg)
        return self._result(self.fetch(url), pg)

    def searchContent(self, key, quick, pg='1'):
        # 站方搜索块的 ajax 翻页结果是乱序混排的（与第一页大量重叠、
        # 页与页之间也重叠），没有可信的第二页；只给第一页 40 条，
        # 不伪造分页。
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg > 1:
            return {'list': [], 'page': pg, 'pagecount': 1,
                    'limit': 40, 'total': 40}
        url = '%s/search/%s/' % (self.host, urllib.parse.quote(key))
        videos = self._parse_cards(self.fetch(url))
        return {'list': videos, 'page': 1, 'pagecount': 1,
                'limit': 40, 'total': len(videos)}

    def _video_url(self, html):
        # 播放器配置里的 video_url（get_file 直链 mp4，现抓现用）
        m = re.search(r"video_url:\s*'(https://[^']+?\.mp4/[^']*)'", html or '')
        return self._unescape(m.group(1)) if m else ''

    def detailContent(self, ids):
        path = str(ids[0]).strip('/')
        page_url = '%s/video/%s/' % (self.host, path)
        html = self.fetch(page_url)
        name, pic = '', ''
        if html:
            tm = re.search(r'og:title" content="([^"]+)"', html)
            if not tm:
                tm = re.search(r'<title>([^<]+)</title>', html)
            name = self._clean(tm.group(1)) if tm else ''
            name = re.sub(r'\s*[-|]\s*PunishBang.*$', '', name).strip()
            pm = re.search(r'og:image" content="([^"]+)"', html)
            pic = pm.group(1) if pm else ''
        vod = {
            'vod_id': path,
            'vod_name': name,
            'vod_pic': pic,
            'vod_play_from': 'MP4',
            'vod_play_url': '默认$%s' % page_url,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        page_url = id
        html = self.fetch(page_url)
        url = self._video_url(html) if html else ''
        if url:
            return {'parse': 0, 'jx': 0, 'url': url,
                    'header': {'User-Agent': self.ua, 'Referer': page_url}}
        return {'parse': 1, 'jx': 1, 'url': page_url,
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
