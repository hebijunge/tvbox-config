# -*- coding: utf-8 -*-
# ᵀ⁴ZAAAA@ZN版 - TVBox rule 转 T4（MacCMS）
import re
try:
    from urllib.request import Request, urlopen
    from urllib.parse import quote
except ImportError:
    from urllib2 import Request, urlopen
    from urllib import quote
try:
    from base.spider import BaseSpider as _BaseSpider
except ImportError:
    try:
        from base.spider import Spider as _BaseSpider
    except ImportError:
        try:
            from t4.base.spider import BaseSpider as _BaseSpider
        except ImportError:
            try:
                from t4.base.spider import Spider as _BaseSpider
            except ImportError:
                class _BaseSpider(object):
                    pass


_DIRECTOR_TIP = "视频里的广告都是骗子不要相信！"
_BIG = {"type": "rect", "ratio": 1.33}


class Spider(_BaseSpider):
    def init(self, extend=""):
        self.host = "https://zuotmp.zuoaa28.xyz"
        self.ua = "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        self.cats = [
            ('234', '国产视频'),
            ('236', '传媒视频'),
            ('238', '性感主播'),
            ('239', '伦理三级'),
            ('240', '中文字幕'),
            ('241', '无码专区'),
            ('242', 'VR专区'),
            ('244', '明星淫梦'),
            ('245', '日韩专区'),
            ('246', '精品动漫'),
            ('247', 'AV解说'),
            ('248', '欧美专区'),
            ('249', '网曝门事件'),
            ('252', '偷窥偷拍'),
            ('253', '强奸乱伦'),
            ('254', '明星换脸'),
            ('256', '侵犯专区'),
            ('257', '家庭伦伦'),
            ('258', 'SM专区'),
            ('259', '女同专区')
        ]

    def getName(self):
        return "ZAAAA"

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv)(\?|$)', str(url), re.I))

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        return []

    def _get(self, url, timeout=15):
        req = Request(url, headers={"User-Agent": self.ua, "Referer": self.host + "/"})
        data = urlopen(req, timeout=timeout).read()
        try:
            if data[:2] == b'\x1f\x8b':
                import gzip
                try:
                    from io import BytesIO
                except ImportError:
                    from StringIO import StringIO as BytesIO
                data = gzip.GzipFile(fileobj=BytesIO(data)).read()
        except Exception:
            pass
        return data.decode('utf-8', 'ignore')

    def _clean(self, s):
        return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', s or '')).strip()

    def _fix(self, u):
        if not u:
            return ''
        if u.startswith('http'):
            return u
        return self.host + (u if u.startswith('/') else '/' + u)

    def _parse_list(self, html):
        vods, seen = [], set()
        for m in re.finditer(r'play-sp([\s\S]*?)</a>', html or ''):
            b = m.group(1)
            hm = re.search(r'href="([^"]+)"', b)
            tm = re.search(r'title="([^"]+)"', b)
            pm = re.search(r'data-src="([^"]+)"', b)
            if not hm or not tm:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            vods.append({'vod_id': vid, 'vod_name': self._clean(tm.group(1)),
                         'vod_pic': self._fix(pm.group(1) if pm else ''),
                         'vod_remarks': '', 'style': dict(_BIG)})
        return vods

    def homeContent(self, filter):
        classes = [{'type_id': tid, 'type_name': name} for tid, name in self.cats]
        return {'class': classes, 'filters': {}, 'list': []}

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        url = self.host + '/zz/index.php/vod/type/id/' + str(tid) + '/page/' + str(pg) + '.html'
        try:
            vods = self._parse_list(self._get(url))
        except Exception:
            vods = []
        return {'list': vods, 'page': pg, 'pagecount': 9999 if vods else pg,
                'limit': len(vods), 'total': 9999 if vods else 0}

    def detailContent(self, ids):
        url = ids[0] if isinstance(ids, list) else ids
        if not url.startswith('http'):
            url = self._fix(url)
        try:
            html = self._get(url)
        except Exception:
            return {'list': []}
        mt = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        title = self._clean(mt.group(1)) if mt else ''
        pm = re.search(r'data-src="([^"]+)"', html)
        pic = self._fix(pm.group(1)) if pm else ''
        content = ''
        cm = re.search(r'简介[：:]([\s\S]*?)</div>', html)
        if cm:
            content = self._clean(cm.group(1))
        play_from, play_url = [], []
        for sm in re.finditer(r'<h3[^>]*>(.*?)</h3>([\s\S]*?)(?=<h3|$)', html):
            line = self._clean(sm.group(1))
            if re.search(r'网盘|云盘|下载', line):
                continue
            eps = []
            for h, n in re.findall(r'href="([^"]*?/play/[^"]*?)"[^>]*>(.*?)</a>', sm.group(2)):
                nm = self._clean(n) or '正片'
                eps.append(nm + '$' + self._fix(h))
            if eps:
                play_from.append(line or '线路')
                play_url.append('#'.join(eps))
        if not play_url:
            eps = []
            for h, n in re.findall(r'href="([^"]*?/play/[^"]*?)"[^>]*>(.*?)</a>', html):
                nm = self._clean(n) or '正片'
                item = nm + '$' + self._fix(h)
                if item not in eps:
                    eps.append(item)
            if eps:
                play_from, play_url = ['默认'], ['#'.join(eps)]
        vod = {'vod_id': url, 'vod_name': title, 'vod_pic': pic,
               'vod_director': _DIRECTOR_TIP, 'vod_content': _DIRECTOR_TIP + '\n\n' + content,
               'vod_play_from': '$$$'.join(play_from), 'vod_play_url': '$$$'.join(play_url)}
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg) if str(pg).isdigit() else 1
        url = self.host + '/zz/index.php/vod/search/page/' + str(pg) + '/wd/' + quote(key) + '.html'
        try:
            vods = self._parse_list(self._get(url))
        except Exception:
            vods = []
        return {'list': vods}

    def playerContent(self, flag, id, vipFlags=None):
        url = self._fix(id)
        if self.isVideoFormat(url):
            return {'parse': 0, 'url': url, 'header': {'User-Agent': self.ua}}
        try:
            html = self._get(url)
        except Exception:
            return {'parse': 1, 'url': url, 'header': {'User-Agent': self.ua}}
        m = re.search(r'"url"\s*:\s*"([^"]+)"', html)
        if m:
            u = m.group(1).replace('\\/', '/')
            if self.isVideoFormat(u):
                return {'parse': 0, 'url': self._fix(u), 'header': {'User-Agent': self.ua}}
        mm = re.search(r'(https?://[^"\'\s]+?\.(?:m3u8|mp4)[^"\'\s]*)', html)
        if mm:
            return {'parse': 0, 'url': mm.group(1), 'header': {'User-Agent': self.ua}}
        return {'parse': 1, 'url': url, 'header': {'User-Agent': self.ua}}
