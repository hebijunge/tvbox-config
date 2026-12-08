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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Spider(BaseSpider):
    def getName(self):
        return 'DrTuber'

    def init(self, extend=''):
        self.host = 'https://m.drtuber.com'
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
            r'<a href="/video/(\d+)/([^"]+)" title="([^"]*)"[^>]*data-video_id="\d+">')
        pos = list(pat.finditer(html or ''))
        for idx, m in enumerate(pos):
            vid, slug, title = m.group(1), m.group(2), m.group(3)
            if vid in seen:
                continue
            seen.add(vid)
            end = pos[idx + 1].start() if idx + 1 < len(pos) else m.start() + 1200
            seg = html[m.start():min(end, m.start() + 1200)]
            im = re.search(
                r'data-src="(https://g\d\.drtst\.com/media/videos/tmb/[^"]+?\.jpg)"', seg)
            if not im:
                im = re.search(
                    r'<img class="b-lazy" src="(https://g\d\.drtst\.com/media/videos/tmb/[^"]+?\.jpg)"',
                    seg)
            dm = re.search(r'<em>(\d{1,3}:\d{2})</em>', seg)
            videos.append({
                'vod_id': '%s/%s' % (vid, slug),
                'vod_name': self._clean(title),
                'vod_pic': im.group(1) if im else '',
                'vod_remarks': dm.group(1) if dm else '',
            })
        return videos

    def _result(self, html, pg, has_next):
        return {'list': self._parse_cards(html), 'page': pg,
                'pagecount': pg + 1 if has_next else pg,
                'limit': 81, 'total': (pg + 1 if has_next else pg) * 81}

    # ---------- 接口 ----------
    def _classes(self):
        if self.classes_cache is not None:
            return self.classes_cache
        classes = []
        seen = set()
        html = self.fetch(self.host + '/categories')
        for m in re.finditer(r'href="/categories/([a-z0-9-]+)">([^<]+)</a>',
                             html or ''):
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
        url = '%s/categories/%s/' % (self.host, tid) if pg == 1 else \
            '%s/categories/%s/%d' % (self.host, tid, pg)
        html = self.fetch(url)
        return self._result(html, pg, 'rel="next"' in (html or ''))

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        q = urllib.parse.quote(key)
        url = '%s/search/videos/%s/' % (self.host, q) if pg == 1 else \
            '%s/search/videos/%s/%d' % (self.host, q, pg)
        html = self.fetch(url)
        has_next = ('/search/videos/%s/%d"' % (q, pg + 1)) in (html or '')
        return self._result(html, pg, has_next)

    def detailContent(self, ids):
        path = str(ids[0]).strip('/')
        page_url = '%s/video/%s' % (self.host, path)
        vid = path.split('/')[0]
        html = self.fetch(page_url)
        name, pic = '', ''
        if html:
            tm = re.search(r'<title>([^<]+)</title>', html)
            name = self._clean(tm.group(1)) if tm else ''
            name = re.sub(r'\s+at DrTuber$', '', name).strip()
            pm = re.search(r'<video[^>]+poster="([^"]+)"', html)
            pic = pm.group(1) if pm else ''
        vod = {
            'vod_id': path,
            'vod_name': name,
            'vod_pic': pic,
            'vod_play_from': 'MP4',
            'vod_play_url': '默认$%s' % vid,
        }
        return {'list': [vod]}

    def _resolve_download(self, vid):
        # 站内下载路由每次 302 到一张新签名的 gcdn 直链，只取跳转目标不跟随下载
        url = '%s/video/download/save/%s' % (self.host, vid)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            req = urllib.request.Request(url, headers=self.headers)
            r = opener.open(req, timeout=20)
            r.close()
            return ''
        except urllib.error.HTTPError as e:
            loc = e.headers.get('Location') or ''
            return loc if 'gcdn.drtuber.com' in loc else ''
        except Exception:
            return ''

    def playerContent(self, flag, id, vipFlags):
        url = self._resolve_download(str(id).strip())
        if url:
            return {'parse': 0, 'jx': 0, 'url': url,
                    'header': {'User-Agent': self.ua,
                               'Referer': self.host + '/'}}
        return {'parse': 1, 'jx': 1,
                'url': '%s/video/%s' % (self.host, id),
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
