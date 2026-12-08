# -*- coding: utf-8 -*-
import re
import sys
import json
import gzip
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
        return 'YouJizz'

    def init(self, extend=''):
        self.host = 'https://www.youjizz.com'
        self.ua = ('Mozilla/5.0 (Linux; Android 13; Redmi K70) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0 Mobile Safari/537.36')
        self.headers = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        self.classes_cache = None

    # ---------- 基础工具 ----------
    def _unescape(self, s):
        if not s:
            return ''
        s = (s.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
             .replace('&quot;', '"').replace('&#039;', "'").replace('&apos;', "'")
             .replace('&nbsp;', ' '))
        return re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), s)

    def _clean(self, s):
        s = self._unescape(s or '')
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def fetch(self, url):
        # 注意：这站 /categories/ 索引页是「软 404」——状态码 404 但 body
        # 是完整的分类页。所以拿到 HTTPError 也要读 body，有内容就用。
        data = b''
        try:
            req = urllib.request.Request(url, headers=self.headers)
            r = urllib.request.urlopen(req, timeout=20)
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
        # 卡片以 video-thumb 分块：块内含详情链接、封面、标题、时长
        for seg in re.split(r'<div class="video-thumb"', html or '')[1:]:
            seg = seg[:2400]
            hm = re.search(r'class="frame video" href="(/videos/[^"]+?\.html)"', seg)
            if not hm:
                continue
            path = hm.group(1)
            vid = path[len('/videos/'):-len('.html')]
            if vid in seen:
                continue
            seen.add(vid)
            pm = re.search(r'data-original="([^"]+)"', seg)
            pic = self._unescape(pm.group(1)) if pm else ''
            if pic.startswith('//'):
                pic = 'https:' + pic
            tm = re.search(r'class="agego-content-title">([^<]+)</a>', seg)
            if not tm:
                tm = re.search(r'class="video-title">\s*<a[^>]*>([^<]+)</a>', seg)
            dm = re.search(r'class="time">(?:<[^>]+>\s*)*&nbsp;?\s*([0-9:]+)', seg)
            if not dm:
                dm = re.search(r'([0-9]+:[0-9]{2}(?::[0-9]{2})?)\s*</span>', seg)
            videos.append({
                'vod_id': vid,
                'vod_name': self._clean(tm.group(1)) if tm else '',
                'vod_pic': pic,
                'vod_remarks': dm.group(1) if dm else '',
            })
        return videos

    def _pagecount(self, videos, pg):
        return pg + 1 if len(videos) >= 24 else pg

    # ---------- 接口 ----------
    def _classes(self):
        if self.classes_cache is not None:
            return self.classes_cache
        classes = []
        seen = set()
        html = self.fetch(self.host + '/categories/')
        for m in re.finditer(r'href="/categories/([a-z0-9-]+)-1\.html"[^>]*>([^<]*)</a>', html or ''):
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
        url = '%s/categories/%s-%d.html' % (self.host, tid, pg)
        videos = self._parse_cards(self.fetch(url))
        return {'list': videos, 'page': pg, 'pagecount': self._pagecount(videos, pg),
                'limit': 24, 'total': self._pagecount(videos, pg) * 24}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = '%s/search/%s-%d.html' % (self.host, urllib.parse.quote(key), pg)
        videos = self._parse_cards(self.fetch(url))
        return {'list': videos, 'page': pg, 'pagecount': self._pagecount(videos, pg),
                'limit': 24, 'total': self._pagecount(videos, pg) * 24}

    def _encodings(self, html):
        # 播放页内嵌 var dataEncodings = [ {quality, filename, name}, ... ]，
        # filename 是带签名（约 48 小时）的直链，分 mp4 与 master.m3u8 两组
        i = (html or '').find('var dataEncodings = ')
        if i < 0:
            return []
        j = html.find('[', i)
        if j < 0:
            return []
        depth = 0
        end = None
        for k in range(j, len(html)):
            if html[k] == '[':
                depth += 1
            elif html[k] == ']':
                depth -= 1
                if depth == 0:
                    end = k + 1
                    break
        if not end:
            return []
        try:
            items = json.loads(html[j:end])
        except Exception:
            return []
        out = []
        for it in items:
            fn = it.get('filename', '')
            if not fn:
                continue
            if fn.startswith('//'):
                fn = 'https:' + fn
            out.append({'q': it.get('name') or (str(it.get('quality', '')) + 'p'),
                        'url': fn,
                        'type': 'hls' if 'm3u8' in fn else 'mp4'})
        return out

    def detailContent(self, ids):
        vid = str(ids[0])
        page_url = '%s/videos/%s.html' % (self.host, vid)
        html = self.fetch(page_url)
        name, pic = '', ''
        if html:
            tm = re.search(r'og:title" content="([^"]+)"', html)
            if not tm:
                tm = re.search(r'<title>([^<]+)</title>', html)
            name = self._clean(tm.group(1)) if tm else ''
            pm = re.search(r'og:image" content="([^"]+)"', html)
            pic = self._unescape(pm.group(1)) if pm else ''
        encs = self._encodings(html) if html else []
        order = ['720p', '1080p', '480p', '360p', '240p']
        froms, urls = [], []
        for typ, label in (('mp4', 'MP4'), ('hls', 'HLS')):
            group = [e for e in encs if e['type'] == typ]
            group.sort(key=lambda e: order.index(e['q']) if e['q'] in order else 99)
            if group:
                froms.append(label)
                urls.append('#'.join(
                    '%s$%s@q=%s@t=%s' % (e['q'], page_url, e['q'], typ) for e in group))
        if not froms:
            froms, urls = ['播放'], [page_url]
        vod = {
            'vod_id': vid,
            'vod_name': name,
            'vod_pic': pic,
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        page_url = id
        want_q, want_t = '', 'mp4'
        if '@q=' in id:
            parts = id.split('@')
            page_url = parts[0]
            for p in parts[1:]:
                if p.startswith('q='):
                    want_q = p[2:]
                elif p.startswith('t='):
                    want_t = p[2:]
        html = self.fetch(page_url)
        encs = self._encodings(html) if html else []
        url = ''
        for e in encs:
            if e['type'] == want_t and e['q'] == want_q:
                url = e['url']
                break
        if not url:
            mp4s = [e for e in encs if e['type'] == 'mp4']
            if mp4s:
                url = mp4s[0]['url']
            elif encs:
                url = encs[0]['url']
        if url:
            return {'parse': 0, 'jx': 0, 'url': url,
                    'header': {'User-Agent': self.ua, 'Referer': page_url}}
        return {'parse': 1, 'jx': 1, 'url': page_url,
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
