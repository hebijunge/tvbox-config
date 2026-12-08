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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Spider(BaseSpider):
    def getName(self):
        return 'Webpussi'

    def init(self, extend=''):
        self.host = 'https://www.webpussi.com'
        self.ua = ('Mozilla/5.0 (Linux; Android 13; Redmi K70) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0 Mobile Safari/537.36')
        self.headers = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        # get_file 的 token 与会话 cookie 绑定，全程共用一个 cookie 罐
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))
        self.opener_nf = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj), _NoRedirect)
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
            r = self.opener.open(req, timeout=25)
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
            r'<a href="https://www\.webpussi\.com/videos/(\d+)/([^"/]+)/" '
            r'title="([^"]*)"')
        pos = list(pat.finditer(html or ''))
        for idx, m in enumerate(pos):
            vid, slug, title = m.group(1), m.group(2), m.group(3)
            if vid in seen:
                continue
            seen.add(vid)
            end = pos[idx + 1].start() if idx + 1 < len(pos) else m.start() + 1600
            seg = html[m.start():min(end, m.start() + 1600)]
            im = re.search(r'data-original="([^"]+?\.jpg)"', seg)
            dm = re.search(r'class="duration"[^>]*>([0-9:]+)', seg)
            videos.append({
                'vod_id': '%s/%s' % (vid, slug),
                'vod_name': self._clean(title),
                'vod_pic': im.group(1) if im else '',
                'vod_remarks': dm.group(1) if dm else '',
            })
        return videos

    def _result(self, html, pg, limit):
        videos = self._parse_cards(html)
        pagecount = pg + 1 if len(videos) >= limit else pg
        return {'list': videos, 'page': pg, 'pagecount': pagecount,
                'limit': limit, 'total': pagecount * limit}

    def _block_url(self, base, params):
        return '%s?mode=async&function=get_block&%s' % (
            base, urllib.parse.urlencode(params))

    # ---------- 接口 ----------
    def _classes(self):
        if self.classes_cache is not None:
            return self.classes_cache
        classes = []
        seen = set()
        html = self.fetch(self.host + '/categories/')
        for m in re.finditer(
                r'<a class="item" href="https://www\.webpussi\.com/categories/'
                r'([a-z0-9-]+)/" title="([^"]+)"', html or ''):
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
        if pg == 1:
            html = self.fetch(base)
        else:
            html = self.fetch(self._block_url(base, {
                'block_id': 'list_videos_common_videos_list',
                'sort_by': 'post_date', 'from': pg}))
        return self._result(html, pg, 24)

    def searchContent(self, key, quick, pg='1'):
        # 搜索块默认的相关性排序翻页会乱序重叠；带 sort_by=post_date
        # 才稳定。所有页都走 ajax 块保证同一套排序。
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        base = '%s/search/%s/' % (self.host, urllib.parse.quote(key))
        html = self.fetch(self._block_url(base, {
            'block_id': 'list_videos_videos_list_search_result',
            'q': key, 'category_ids': '', 'sort_by': 'post_date',
            'from_videos': pg, 'from_albums': pg}))
        return self._result(html, pg, 10)

    def _flash_url(self, html):
        m = re.search(r"video_url:\s*'(https://[^']+?\.mp4/[^']*)'", html or '')
        return self._unescape(m.group(1)) if m else ''

    def detailContent(self, ids):
        path = str(ids[0]).strip('/')
        page_url = '%s/videos/%s/' % (self.host, path)
        html = self.fetch(page_url)
        name, pic = '', ''
        if html:
            tm = re.search(r'og:title" content="([^"]+)"', html)
            if not tm:
                tm = re.search(r'<title>([^<]+)</title>', html)
            name = self._clean(tm.group(1)) if tm else ''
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
        # 与取页同一会话：先取页拿新 token 的 video_url，再同罐请求
        # get_file 取它 302 的 remote_control 签名地址（不跟随下载）
        html = self.fetch(page_url)
        vu = self._flash_url(html) if html else ''
        if vu:
            try:
                req = urllib.request.Request(
                    vu, headers={'User-Agent': self.ua, 'Referer': page_url})
                r = self.opener_nf.open(req, timeout=20)
                r.close()
            except urllib.error.HTTPError as e:
                loc = e.headers.get('Location') or ''
                if 'remote_control' in loc:
                    return {'parse': 0, 'jx': 0, 'url': loc,
                            'header': {'User-Agent': self.ua,
                                       'Referer': page_url}}
            except Exception:
                pass
        return {'parse': 1, 'jx': 1, 'url': page_url,
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}
