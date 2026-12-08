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


# 站点结构（2026-10-23 实测，slavestube.com，Phoenix LiveView 自研站）：
# - www 子域 301 到裸域，host 用裸域
# - 列表页服务端渲染：/newest、/most-viewed、/trending-now、
#   /top-rated、/longest 等主线 + /tag-{slug} 标签页（27 个），
#   每页约 42 条；分页靠 LiveView 滚动加载，服务端无分页参数
#   （?page= 恒返第 1 页），故 pagecount=1
# - 卡片：div[data-ctr-id="video:{n}"]，封面 /media/thumb/{slug}.jpg
#   （img alt 即标题），时长在 tabular-nums 的 div 里
# - 搜索：GET /search?q={词} 服务端渲染出卡片
# - 播放：视频页 /watch-{slug} 的 VideoJS source 是
#   /media/vp/{slug}/auto —— 无后缀 HLS 主清单，普通 GET 实测
#   #EXTM3U（sd/hd 两档 variant），player 现拼现探
FEEDS = [('newest', '最新'), ('most-viewed', '最多观看'),
         ('trending-now', '趋势'), ('top-rated', '最高分'),
         ('longest', '最长')]
FALLBACK_TAGS = [
    'bdsm', 'big-ass', 'big-tits', 'bondage', 'cbt', 'cfnm', 'cuckold',
    'domination', 'femdom', 'foot-fetish', 'lesbian', 'lezdom', 'milf',
    'slave', 'strapon',
]


class Spider(BaseSpider):
    def getName(self):
        return 'SlavesTube'

    def init(self, extend=''):
        self.host = 'https://slavestube.com'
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

    def _probe_m3u8(self, url, timeout=12):
        try:
            req = urllib.request.Request(
                url, headers={'User-Agent': self.ua,
                              'Referer': self.host + '/'})
            r = self.opener.open(req, timeout=timeout)
            try:
                return r.read(1024).lstrip().startswith(b'#EXTM3U')
            finally:
                r.close()
        except Exception:
            return False

    # ---------- 列表解析 ----------
    def _parse_cards(self, html):
        cards, seen = [], set()
        if not html:
            return cards
        for m in re.finditer(r'data-ctr-id="video:\d+"', html):
            seg = html[m.start():m.start() + 2400]
            am = re.search(r'href="(/watch-[a-z0-9-]+)"', seg)
            if not am:
                continue
            path = am.group(1)
            if path in seen:
                continue
            seen.add(path)
            im = re.search(r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', seg)
            if not im:
                im = re.search(r'<img[^>]+alt="([^"]*)"[^>]*src="([^"]+)"', seg)
                pic, title = (im.group(2), im.group(1)) if im else ('', '')
            else:
                pic, title = im.group(1), im.group(2)
            title = self._clean(title)
            if not title:
                tm = re.search(r'line-clamp-2[^>]*>([^<]+)</a>', seg)
                title = self._clean(tm.group(1)) if tm else path
            dm = re.search(r'tabular-nums">(\d{1,2}:\d{2}(?::\d{2})?)</div>',
                           seg)
            if pic and pic.startswith('/'):
                pic = self.host + pic
            cards.append({
                'vod_id': self.host + path,
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': dm.group(1) if dm else '',
                'style': {'type': 'rect', 'ratio': 1.78},
            })
        return cards

    def _classes(self):
        if self.classes_cache:
            return self.classes_cache
        cats = [{'type_id': t, 'type_name': n} for t, n in FEEDS]
        seen = {t for t, _ in FEEDS}
        names = {}
        for page in ('/tags', '/', '/newest'):
            html = self._fetch(self.host + page)
            for m in re.finditer(
                    r'href="(/tag-[a-z0-9-]+)"[^>]*>(.*?)</a>',
                    html or '', re.S):
                slug = m.group(1)[1:]
                txt = self._clean(m.group(2))
                txt = re.sub(r'\s*\d+$', '', txt).strip()
                if txt and len(txt) <= 30:
                    names.setdefault(slug, txt)
                if slug not in seen:
                    seen.add(slug)
        for slug in sorted(seen - {t for t, _ in FEEDS}):
            name = names.get(slug) or slug[4:].replace('-', ' ').title()
            cats.append({'type_id': slug, 'type_name': name})
        if len(cats) == len(FEEDS):
            for slug in FALLBACK_TAGS:
                tid = 'tag-' + slug
                if tid not in seen:
                    cats.append({'type_id': tid,
                                 'type_name': slug.replace('-', ' ').title()})
        self.classes_cache = cats
        return cats

    # ---------- 接口 ----------
    def homeContent(self, filter):
        return {'class': self._classes(), 'filters': {}}

    def homeVideoContent(self):
        html = self._fetch(self.host + '/')
        cards = self._parse_cards(html)
        if not cards:
            cards = self._parse_cards(self._fetch(self.host + '/newest'))
        return {'list': cards}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        # 本站列表无服务端分页（LiveView 滚动加载），只给第 1 页
        if pg != 1:
            return {'list': [], 'page': pg, 'pagecount': 1,
                    'limit': 0, 'total': 0}
        html = self._fetch(self.host + '/' + tid.lstrip('/'))
        cards = self._parse_cards(html)
        return {'list': cards, 'page': 1, 'pagecount': 1,
                'limit': len(cards), 'total': len(cards)}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg != 1:
            return {'list': [], 'page': pg, 'pagecount': 1,
                    'limit': 0, 'total': 0}
        url = '%s/search?q=%s' % (
            self.host, urllib.parse.quote_plus(str(key).strip()))
        html = self._fetch(url)
        cards = self._parse_cards(html)
        return {'list': cards, 'page': 1, 'pagecount': 1,
                'limit': len(cards), 'total': len(cards)}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            page_url = str(ids[0]) if ids else ''
        else:
            page_url = str(ids)
        if not page_url:
            return {'list': []}
        html = self._fetch(page_url)
        tm = re.search(r'property="og:title" content="([^"]+)"', html or '')
        if not tm:
            tm = re.search(r'<title>([^<]+)</title>', html or '')
        title = self._clean(tm.group(1)) if tm else page_url
        title = re.sub(r'^Watch\s+', '', title)
        title = re.sub(r'\s+Now!\s*SlavesTube is here!$', '', title)
        pm = re.search(r'poster="([^"]+)"', html or '')
        if not pm:
            pm = re.search(r'property="og:image" content="([^"]+)"', html or '')
        pic = pm.group(1) if pm else ''
        if pic.startswith('/'):
            pic = self.host + pic
        vod = {
            'vod_id': page_url,
            'vod_name': title,
            'vod_pic': pic,
            'vod_play_from': 'HLS',
            'vod_play_url': '正片$%s' % page_url,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        url = str(id)
        header = {'User-Agent': self.ua, 'Referer': url}
        # 播放地址有两套：/media/vp/{slug}/auto（主清单）与
        # /media/video-play/{slug}/sd（分片清单），以视频页
        # <source> 实际写的为准，现抓现解
        html = self._fetch(url, referer=self.host + '/')
        sm = re.search(r'<source[^>]+src="([^"]+)"', html or '')
        if sm:
            src = html_mod.unescape(sm.group(1))
            if src.startswith('/'):
                src = self.host + src
            if self._probe_m3u8(src):
                return {'parse': 0, 'jx': 0, 'url': src,
                        'header': {'User-Agent': self.ua,
                                   'Referer': self.host + '/'}}
            return {'parse': 0, 'jx': 0, 'url': src,
                    'header': {'User-Agent': self.ua,
                               'Referer': self.host + '/'}}
        m = re.search(r'/watch-([a-z0-9-]+)$', url)
        if m:
            m3u8 = '%s/media/vp/%s/auto' % (self.host, m.group(1))
            if self._probe_m3u8(m3u8):
                return {'parse': 0, 'jx': 0, 'url': m3u8,
                        'header': {'User-Agent': self.ua,
                                   'Referer': self.host + '/'}}
        return {'parse': 1, 'jx': 1, 'url': url, 'header': header}

    def isVideoFormat(self, url):
        u = (url or '').lower()
        return '.m3u8' in u or '.mp4' in u or '/media/vp/' in u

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
