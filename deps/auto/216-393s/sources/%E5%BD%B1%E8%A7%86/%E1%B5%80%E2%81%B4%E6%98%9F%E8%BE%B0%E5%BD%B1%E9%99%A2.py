# -*- coding: utf-8 -*-
"""星辰影院 —— TVBox/影视仓 T4 源（MacCMS/stui 站）。
纯标准库实现，CPython3 与 Jython 2.7 双端可编译运行；播放线路按「面板内配对」解析。"""
import re
import json
import gzip
import sys

try:
    from urllib.request import Request, urlopen
    from urllib.parse import quote, urljoin
except ImportError:
    from urllib2 import Request, urlopen
    from urllib import quote
    from urlparse import urljoin

try:
    from io import BytesIO
except ImportError:
    from StringIO import StringIO as BytesIO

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


class BaseSpider(_BaseSpider):
    pass


XURL = "http://www.dgpengcheng.com"
UA = ("Mozilla/5.0 (Linux; Android 13; M2102J2SC Build/TKQ1.221114.001; wv) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
      "Chrome/144.0.7559.31 Mobile Safari/537.36")
TIP = u"视频里的广告都是骗子不要相信！"
PY2 = sys.version_info[0] == 2

CATS = [("1", u"电影"), ("2", u"电视剧"), ("3", u"综艺"),
        ("4", u"动漫"), ("28", u"纪录片")]

SKIP_LINES = (u"猜您喜欢", u"猜你喜欢", u"同类型", u"相关推荐", u"热门推荐")
SKIP_EPS = (u"1080P",)

MEDIA_FORMAT = [
    (".m3u8", "application/x-mpegURL"),
    (".mp4", "video/mp4"),
    (".flv", "video/x-flv"),
    (".mkv", "video/x-matroska"),
    (".ts", "video/mp2t"),
]


def _attr(tag, name):
    m = re.search(r'%s\s*=\s*"([^"]*)"' % name, tag)
    if m:
        return m.group(1)
    m = re.search(r"%s\s*=\s*'([^']*)'" % name, tag)
    return m.group(1) if m else ""


def _strip(text):
    text = re.sub(r'<[^>]+>', '', text or '')
    text = text.replace('&nbsp;', ' ').replace('&amp;', '&')
    text = text.replace('&lt;', '<').replace('&gt;', '>')
    text = text.replace('&quot;', '"').replace('&#39;', "'")
    return re.sub(r'\s+', ' ', text).strip()


def _enc(value):
    """Jython/py2 下 urllib2 只接受字节串；py3 必须保持 str。"""
    if PY2 and isinstance(value, type(u'')):
        return value.encode('utf-8')
    return value


def _s(value):
    """盒端传入的可能是 unicode / Java String / int，统一成文本。"""
    if value is None:
        return u""
    if isinstance(value, type(u'')):
        return value
    if isinstance(value, bytes):
        return value.decode('utf-8', 'ignore')
    try:
        return u"%s" % (value,)
    except Exception:
        return u""


def _clean_name(name):
    """线路名与集名不能带分隔符，否则壳端拆线路会错位。"""
    name = re.sub(r'\$\$\$|\$|#', ' ', _s(name))
    return re.sub(r'\s+', ' ', name).strip()


def _abs_url(url):
    url = _s(url).strip()
    if not url:
        return ""
    if url.startswith('//'):
        return 'http:' + url
    if url.startswith('http://') or url.startswith('https://'):
        return url
    if url.startswith('/'):
        return XURL + url
    return XURL + '/' + url


def _quote(value, safe=''):
    """py2 下 quote 只吃字节串，py3 只吃 str。"""
    return quote(_enc(_s(value)), safe=safe)


def _media_format(url):
    path = _s(url).lower().split('?')[0].split('#')[0]
    for ext, fmt in MEDIA_FORMAT:
        if path.endswith(ext):
            return fmt
    return ""


class Spider(BaseSpider):

    def getName(self):
        return u"星辰影院"

    def init(self, extend=""):
        return None

    def isVideoFormat(self, url):
        return bool(_media_format(url))

    def manualVideoCheck(self):
        return 0

    def action(self, action=""):
        return {}

    def destroy(self):
        return None

    def getDependence(self):
        return []

    def localProxy(self, param):
        return []

    def _get(self, url, referer=None, timeout=15):
        url = _enc(_abs_url(url))
        if not url:
            return ""
        headers = {"User-Agent": UA, "Referer": _enc(referer or XURL)}
        try:
            req = Request(url, headers=headers)
            resp = urlopen(req, timeout=timeout)
            data = resp.read()
            try:
                ctype = resp.info().get("Content-Type", "") or ""
            except Exception:
                ctype = ""
            if data[:2] == b'\x1f\x8b':
                data = gzip.GzipFile(fileobj=BytesIO(data)).read()
            elif 'gzip' in ctype.lower():
                try:
                    data = gzip.GzipFile(fileobj=BytesIO(data)).read()
                except Exception:
                    pass
            return data.decode('utf-8', 'ignore')
        except Exception:
            return ""

    def _parse_video_items(self, html):
        videos = []
        seen = set()
        for m in re.finditer(
                r'<a\b[^>]*class="[^"]*stui-vodlist__thumb[^"]*"[^>]*>(.*?)</a>',
                html, re.S | re.I):
            tag = m.group(0)
            inner = m.group(1)
            href = _attr(tag, 'href')
            if not href:
                continue
            vod_id = _abs_url(href)
            if vod_id in seen:
                continue
            seen.add(vod_id)
            title = _attr(tag, 'title')
            pic = _attr(tag, 'data-original')
            img_m = re.search(r'<img\b[^>]*>', inner, re.I)
            if img_m:
                img_tag = img_m.group(0)
                if not title:
                    title = _attr(img_tag, 'alt')
                if not pic:
                    pic = _attr(img_tag, 'data-original') or _attr(img_tag, 'src')
            if not title:
                title = _strip(inner)
            if not title:
                continue
            pic = _abs_url(pic)
            remark = ""
            rm = re.search(
                r'<span\b[^>]*class="[^"]*pic-text[^"]*"[^>]*>(.*?)</span>',
                inner, re.S | re.I)
            if rm:
                remark = _strip(rm.group(1))
            videos.append({"vod_id": vod_id, "vod_name": title,
                           "vod_pic": pic, "vod_remarks": remark})
        return videos

    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in CATS]
        lst = []
        try:
            lst = self._parse_video_items(self._get(XURL))
        except Exception:
            pass
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": self.homeContent().get("list", [])}

    def categoryContent(self, tid, pg, filter=False, extend=""):
        try:
            page = int(_s(pg) or 1)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        url = "%s/vtype/%s-%d.html" % (XURL, quote(_s(tid)), page)
        videos = self._parse_video_items(self._get(url))
        return {"list": videos, "page": page, "pagecount": 999,
                "limit": 90, "total": 9999}

    def detailContent(self, ids):
        did = u""
        if isinstance(ids, (list, tuple)):
            did = _s(ids[0]) if ids else u""
        else:
            try:
                did = _s(ids[0])  # 壳端可能传 Java ArrayList
            except Exception:
                did = _s(ids)
        did = _abs_url(did)
        info = {"vod_id": did}
        if not did:
            return {"list": [info]}
        html = self._get(did, referer=XURL, timeout=12)
        if not html:
            return {"list": [info]}

        tm = re.search(
            r'<div\b[^>]*class="[^"]*stui-content__thumb[^"]*"[^>]*>'
            r'.*?<img\b[^>]*>', html, re.S | re.I)
        if tm:
            pic = _attr(tm.group(0), 'data-original') or _attr(tm.group(0), 'src')
            pic = _abs_url(pic)
            if pic:
                info["vod_pic"] = pic

        hm = re.search(r'<h3\b[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h3>',
                       html, re.S | re.I)
        if hm:
            name = _strip(hm.group(1))
            if name:
                info["vod_name"] = name

        for pm in re.finditer(r'<p\b[^>]*class="[^"]*data[^"]*"[^>]*>(.*?)</p>',
                              html, re.S | re.I):
            text = _strip(pm.group(1))
            if u'主演' in text:
                info["vod_actor"] = re.split(u'主演[：:]', text)[-1].strip()
            elif u'类型' in text:
                info["type_name"] = re.split(u'类型[：:]', text)[-1].strip()
            elif u'导演' in text:
                info["vod_director"] = re.split(u'导演[：:]', text)[-1].strip()
            elif u'状态' in text:
                info["vod_remarks"] = re.split(u'状态[：:]', text)[-1].strip()
            elif u'年代' in text:
                info["vod_year"] = re.split(u'年代[：:]', text)[-1].strip()
            elif u'地区' in text:
                info["vod_area"] = re.split(u'地区[：:]', text)[-1].strip()

        cm = re.search(r'<div\b[^>]*class="[^"]*detail-content[^"]*"[^>]*>(.*?)</div>',
                       html, re.S | re.I)
        content = ""
        if cm:
            pm = re.search(r'<p\b[^>]*>(.*?)</p>', cm.group(1), re.S | re.I)
            content = _strip(pm.group(1) if pm else cm.group(1))
            content = re.sub(u'^简介[：:]\\s*', u'', content)
        info["vod_content"] = TIP + u"\n\n" + content
        if "vod_director" not in info:
            info["vod_director"] = TIP

        ktabs, klists = self._parse_play_lines(html)
        info["vod_play_from"] = "$$$".join(ktabs)
        info["vod_play_url"] = "$$$".join(klists)
        return {"list": [info]}

    def _parse_play_lines(self, html):
        """按 DOM 顺序把「线路标题」与「紧随其后的播放列表」配对，
        不再依赖两条选择器数组的下标一致，避免标题与列表错位导致线路空白。"""
        markers = []
        for m in re.finditer(
                r'<div\b[^>]*class="[^"]*stui-pannel__head[^"]*"[^>]*>(.*?)</div>',
                html, re.S | re.I):
            hm = re.search(r'<h3\b[^>]*>(.*?)</h3>', m.group(1), re.S | re.I)
            markers.append((m.start(), 0, _clean_name(_strip(hm.group(1))) if hm else u""))
        for m in re.finditer(
                r'<ul\b[^>]*class="[^"]*stui-content__playlist[^"]*"[^>]*>(.*?)</ul>',
                html, re.S | re.I):
            markers.append((m.start(), 1, m.group(1)))
        markers.sort(key=lambda x: x[0])

        ktabs, klists, seen_lines = [], [], set()
        current = u""
        for _pos, kind, payload in markers:
            if kind == 0:
                current = payload
                continue
            line_name = current
            current = u""
            if not line_name:
                line_name = u"线路%d" % (len(ktabs) + 1)
            if line_name in SKIP_LINES:
                continue
            klist, seen_eps = [], set()
            for em in re.finditer(r'<a\b[^>]*href=["\']([^"\']*)["\'][^>]*>(.*?)</a>',
                                  payload, re.S | re.I):
                ep_link = _abs_url(em.group(1))
                ep_name = _clean_name(_strip(em.group(2)))
                if not ep_link or not ep_name or ep_name in SKIP_EPS:
                    continue
                if ep_link in seen_eps:
                    continue
                seen_eps.add(ep_link)
                klist.append("%s$%s" % (ep_name, ep_link))
            if not klist:
                continue
            if line_name in seen_lines:
                continue
            seen_lines.add(line_name)
            ktabs.append(line_name)
            klists.append("#".join(klist))
        return ktabs, klists

    def _probe_media(self, url, timeout=3):
        """直链媒体门禁：1=确实是媒体流，0=明确是 HTML/JSON 报错页，-1=探测失败（网络原因，不否决）。"""
        if not url:
            return 0
        try:
            req = Request(_enc(url), headers={
                "User-Agent": UA, "Referer": _enc(XURL), "Range": "bytes=0-1023"})
            resp = urlopen(req, timeout=timeout)
            code = getattr(resp, 'getcode', lambda: 200)()
            code = 200 if code is None else code
            if code >= 400:
                return 0
            head = resp.read(256) or b''
            try:
                resp.close()
            except Exception:
                pass
            if head[:7] == b'#EXTM3U':
                return 1
            if head[:3] == b'ID3' or head[:1] == b'\x47' or head[4:8] == b'ftyp':
                return 1
            if not head:
                return -1
            first = head.lstrip()[:1]
            if first in (b'<', b'{'):
                return 0
            return 1
        except Exception:
            return -1

    def playerContent(self, flag, id, vipFlags=None):
        play_url = _abs_url(id)
        header = {"User-Agent": UA, "Referer": XURL}
        try:
            html = self._get(play_url, referer=XURL, timeout=12)
            video_url = ""
            m = re.search(r'var\s+player_\w+\s*=\s*(\{.*?\})\s*;?\s*(?:</script>|</body>)',
                          html, re.S)
            if not m:
                m = re.search(r'var\s+player_\w+\s*=\s*(\{[^;]+\})', html, re.S)
            if m:
                try:
                    js = re.sub(r',\s*}', '}', m.group(1).strip())
                    js = js.replace("'", '"')
                    video_url = json.loads(js).get('url', '') or ""
                    video_url = video_url.replace('\\/', '/')
                except Exception:
                    video_url = ""
            if not video_url:
                m2 = re.search(
                    r'["\']url["\']\s*:\s*["\']((?:https?:)?\\?/[^"\']+?)["\']', html)
                if m2:
                    video_url = m2.group(1).replace('\\/', '/')
                    if video_url.startswith('//'):
                        video_url = 'http:' + video_url
            video_url = _s(video_url).strip()
            fmt = _media_format(video_url)
            if video_url and fmt:
                if not video_url.startswith('http'):
                    video_url = _abs_url(video_url)
                if self._probe_media(video_url) != 0:
                    return {"parse": 0, "jx": 0, "playUrl": "", "url": video_url,
                            "header": header, "format": fmt}
            return {"parse": 1, "jx": 0, "playUrl": "", "url": video_url or play_url,
                    "header": header}
        except Exception:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": play_url,
                    "header": header}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            page = int(_s(pg) or 1)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        word = _s(key)
        videos = []
        total = 999999
        # 站内 /vodsearch/ 搜索页已被人机校验拦截（403），改用站内搜索建议接口
        raw = self._get("%s/index.php/ajax/suggest?mid=1&wd=%s&page=%d" % (
            XURL, _quote(word), page))
        data = {}
        if raw:
            try:
                data = json.loads(raw)
            except Exception:
                data = {}
        for item in (data.get('list') or []):
            vid = item.get('id')
            name = _s(item.get('name'))
            if not vid or not name:
                continue
            videos.append({"vod_id": "%s/varticle/%s.html" % (XURL, _s(vid)),
                           "vod_name": name,
                           "vod_pic": _s(item.get('pic')),
                           "vod_remarks": u""})
        if not videos:
            # 兜底：搜索页可访问时走页面解析
            url = "%s/vodsearch/%s----------%d---.html" % (XURL, _quote(word), page)
            videos = self._parse_video_items(self._get(url))
        return {"list": videos[:30], "page": page, "pagecount": 60,
                "limit": 30, "total": total}