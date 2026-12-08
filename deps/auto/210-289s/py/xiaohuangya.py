# -*- coding: utf-8 -*-
import re
import sys
import json
import gzip
import base64
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def __init__(self):
            pass


class Spider(BaseSpider):
    def getName(self):
        return '小黄鸭'

    def init(self, extend=''):
        self.host = 'https://www.xhy11.cc'
        self.ua = ('Mozilla/5.0 (Linux; Android 13; Redmi K70) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0 Mobile Safari/537.36')
        self.headers = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))
        self.classes_data = [
            {'type_id': '45', 'type_name': '自拍偷拍'},
            {'type_id': '46', 'type_name': '伦理禁忌'},
            {'type_id': '47', 'type_name': '网爆黑料'},
            {'type_id': '48', 'type_name': '绿帽淫妻'},
            {'type_id': '49', 'type_name': '制服诱惑'},
            {'type_id': '50', 'type_name': '国产制作'},
            {'type_id': '51', 'type_name': '国产直播'},
            {'type_id': '52', 'type_name': '韩国直播'},
            {'type_id': '53', 'type_name': '会所技师'},
            {'type_id': '54', 'type_name': '淫乱学生'},
            {'type_id': '55', 'type_name': '主播网红'},
            {'type_id': '56', 'type_name': '国产推荐'},
            {'type_id': '57', 'type_name': '探花大神'},
            {'type_id': '58', 'type_name': '中文字幕'},
            {'type_id': '59', 'type_name': '高清无码'},
            {'type_id': '60', 'type_name': '高清有码'},
            {'type_id': '61', 'type_name': '日本素人'},
            {'type_id': '62', 'type_name': '无码流出'},
            {'type_id': '63', 'type_name': 'FC2'},
            {'type_id': '64', 'type_name': '东京热'},
            {'type_id': '65', 'type_name': '一本道'},
            {'type_id': '66', 'type_name': '欧美精品'},
            {'type_id': '67', 'type_name': '重口猎奇'},
        ]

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

    def _unwrap(self, text):
        # 站方页面套了一层 document.write(decodeURIComponent(atob("..."))) 壳，
        # 真实 HTML 在 base64 里，抓到后先脱壳再解析（最多脱两层）
        for _ in range(2):
            m = re.search(r'atob\("([A-Za-z0-9+/=]+)"\)', text or '')
            if not m:
                break
            try:
                text = urllib.parse.unquote(
                    base64.b64decode(m.group(1)).decode('utf-8', 'ignore'))
            except Exception:
                break
        return text

    def fetch(self, url):
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with self.opener.open(req, timeout=20) as r:
                data = r.read()
            if data[:2] == b'\x1f\x8b':
                data = gzip.decompress(data)
            return self._unwrap(data.decode('utf-8', 'ignore'))
        except Exception:
            return ''

    def _parse_cards(self, html):
        videos = []
        seen = set()
        pat = re.compile(r'<a href="/index\.php/vod/detail/id/(\d+)\.html">')
        for m in pat.finditer(html or ''):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            tail = html[m.end():m.end() + 600]
            pm = re.search(r'data-original="([^"]+)"', tail)
            tm = re.search(r'<p class="txt-ov">(.*?)</p>', tail, re.S)
            videos.append({
                'vod_id': vid,
                'vod_name': self._clean(tm.group(1)) if tm else '',
                'vod_pic': self._unescape(pm.group(1)) if pm else '',
                'vod_remarks': '',
            })
        return videos

    # ---------- 接口 ----------
    def homeContent(self, filter):
        html = self.fetch(self.host + '/')
        return {'class': self.classes_data, 'list': self._parse_cards(html)}

    def homeVideoContent(self):
        html = self.fetch(self.host + '/')
        return {'list': self._parse_cards(html)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        tid = str(tid)
        if pg <= 1:
            url = '%s/index.php/vod/type/id/%s.html' % (self.host, tid)
        else:
            url = '%s/index.php/vod/type/id/%s/page/%d.html' % (self.host, tid, pg)
        html = self.fetch(url)
        videos = self._parse_cards(html)
        pages = [int(x) for x in re.findall(
            r'/index\.php/vod/type/id/%s/page/(\d+)\.html' % re.escape(tid), html or '')]
        pagecount = max(pages) if pages else pg
        return {'list': videos, 'page': pg, 'pagecount': pagecount,
                'limit': 12, 'total': pagecount * 12}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = '%s/index.php/vod/search.html?wd=%s&page=%d' % (
            self.host, urllib.parse.quote(key), pg)
        videos = self._parse_cards(self.fetch(url))
        pagecount = pg + 1 if len(videos) >= 12 else pg
        return {'list': videos, 'page': pg, 'pagecount': pagecount,
                'limit': 12, 'total': pagecount * 12}

    def detailContent(self, ids):
        vid = str(ids[0])
        html = self.fetch('%s/index.php/vod/detail/id/%s.html' % (self.host, vid))
        if not html:
            return {'list': []}
        tm = re.search(r'<title>([^<]*)</title>', html)
        name = self._clean(tm.group(1)) if tm else ''
        name = re.sub(r'\s*小黄鸭\s*$', '', name)
        pm = re.search(r'data-original="(https?://[^"]+/upload/vod/[^"]+)"', html)
        pic = self._unescape(pm.group(1)) if pm else ''

        by_sid = {}
        for m in re.finditer(
                r'href="(/index\.php/vod/play/id/%s/sid/(\d+)/nid/(\d+)\.html)"' % re.escape(vid),
                html):
            by_sid.setdefault(int(m.group(2)), {})[int(m.group(3))] = m.group(1)
        froms, urls = [], []
        for sid in sorted(by_sid):
            eps_map = by_sid[sid]
            froms.append('线路%d' % sid)
            eps = []
            for nid in sorted(eps_map):
                ename = '第%d集' % nid if len(eps_map) > 1 else '正片'
                eps.append('%s$%s%s' % (ename, self.host, eps_map[nid]))
            urls.append('#'.join(eps))
        if not froms:
            froms = ['默认']
            urls = ['正片$%s/index.php/vod/play/id/%s/sid/1/nid/1.html' % (self.host, vid)]
        vod = {
            'vod_id': vid,
            'vod_name': name,
            'vod_pic': pic,
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    def _extract_player(self, html):
        i = html.find('player_aaaa')
        if i < 0:
            return None
        j = html.find('{', i)
        if j < 0:
            return None
        depth = 0
        in_str = False
        esc = False
        for k in range(j, len(html)):
            c = html[k]
            if in_str:
                if esc:
                    esc = False
                elif c == '\\':
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == '{':
                    depth += 1
                elif c == '}':
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(html[j:k + 1])
                        except Exception:
                            return None
        return None

    def playerContent(self, flag, id, vipFlags):
        html = self.fetch(id)
        url = ''
        if html:
            player = self._extract_player(html)
            if player:
                raw = player.get('url') or ''
                enc = str(player.get('encrypt', '0'))
                try:
                    if enc == '1':
                        url = urllib.parse.unquote(raw)
                    elif enc == '2':
                        url = urllib.parse.unquote(
                            base64.b64decode(raw).decode('utf-8', 'ignore'))
                    else:
                        url = raw
                except Exception:
                    url = raw
        if url:
            return {'parse': 0, 'jx': 0, 'url': self._unescape(url),
                    'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
        return {'parse': 1, 'jx': 1, 'url': id,
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
