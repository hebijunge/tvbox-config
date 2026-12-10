# -*- coding: utf-8 -*-
# TVBox / 影视仓 Python 源脚本
# 站点: 一起影视 (www.yiqiys.com)
# 模板: 苹果CMS V10 (stui)，播放直链从 player_data 中提取
# 契约: T4 (BaseSpider 三级兜底、六接口驼峰、纯 dict 返回)
# 封面: webp 走 Photon 转 jpeg，其余直链；vod.dyttimage.com 沙箱 403(出口 IP 被拦)，
#       盒端家庭 IP 待定，直链优先，空白再走自起图源服务
# 播放: player_data.url 直链 parse=0，轻量探活确认后才交壳子；取不到回 parse=1+播放页

import re
import json
import time
import threading

try:
    from urllib.request import urlopen as _urlopen
    from urllib.request import Request as _Request
    from urllib.error import HTTPError as _HTTPError
    from urllib.parse import quote as _quote
    from urllib.parse import unquote as _unquote
    from urllib.parse import parse_qs as _parse_qs
    from http.client import IncompleteRead as _IncompleteRead
except Exception:
    from urllib2 import urlopen as _urlopen
    from urllib2 import Request as _Request
    from urllib2 import HTTPError as _HTTPError
    from urllib import quote as _quote
    from urllib import unquote as _unquote
    from urlparse import parse_qs as _parse_qs
    from httplib import IncompleteRead as _IncompleteRead

try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def __init__(self):
                pass

            def getName(self):
                return u""

            def init(self, extend=""):
                pass

            def isVideoFormat(self, url):
                return False

            def manualVideoCheck(self):
                return 0

            def homeContent(self, filter):
                return {"class": [], "filters": {}, "list": []}

            def homeVideoContent(self):
                return {"list": []}

            def categoryContent(self, tid, pg, filter, extend):
                return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

            def detailContent(self, ids):
                return {"list": []}

            def searchContent(self, key, quick=False, pg="1"):
                return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

            def playerContent(self, flag, id, vipFlags=None):
                return {"parse": 1, "url": id}

            def localProxy(self, param):
                return [404, "text/plain", None, ""]

try:
    _UNI = unicode
    _STR = basestring
except NameError:
    _UNI = str
    _STR = str

SITE = u"https://www.yiqiys.com"
UA = u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# 分类: 导航 4 主类 + 20 子类，平铺；OK影视目标不挂 filters
CATS = [
    (u"电影", u"1"), (u"电视剧", u"2"), (u"综艺", u"3"), (u"动漫", u"4"),
    (u"动作片", u"5"), (u"喜剧片", u"6"), (u"爱情片", u"7"), (u"科幻片", u"8"),
    (u"恐怖片", u"9"), (u"剧情片", u"10"), (u"战争片", u"11"),
    (u"国产剧", u"12"), (u"港台剧", u"13"), (u"欧美剧", u"14"), (u"日韩剧", u"15"),
    (u"海外剧", u"16"), (u"现代剧", u"22"), (u"反转剧", u"23"), (u"古装剧", u"24"),
    (u"民国剧", u"25"), (u"恋爱剧", u"26"), (u"穿越剧", u"27"), (u"总裁剧", u"28"),
    (u"悬疑剧", u"29"), (u"AI漫剧", u"30"),
]
PER_PAGE = 24


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8")
        except Exception:
            return s.decode("utf-8", "ignore")
    try:
        return _UNI(s)
    except Exception:
        return u""


def _q(s):
    return _quote(_txt(s).encode("utf-8"), safe="")


def _unescape(s):
    s = _txt(s)
    if not s:
        return s
    table = {u"&amp;": u"&", u"&lt;": u"<", u"&gt;": u">",
             u"&quot;": u'"', u"&#39;": u"'", u"&apos;": u"'",
             u"&nbsp;": u" "}
    for k, v in table.items():
        s = s.replace(k, v)

    def _num(m):
        try:
            code = m.group(1)
            if code[:1] in (u"x", u"X"):
                n = int(code[1:], 16)
            else:
                n = int(code)
            if 0 < n < 0x110000:
                try:
                    return unichr(n)
                except Exception:
                    return chr(n)
        except Exception:
            pass
        return m.group(0)
    s = re.sub(u"&#(x[0-9a-fA-F]+|[0-9]+);", _num, s)
    return s


def _strip_tag(s):
    s = _txt(s)
    if not s:
        return u""
    s = _unescape(s)
    s = re.sub(u"<[^>]+>", u"", s)
    s = re.sub(u"\\s+", u" ", s)
    return s.strip()


def _abs_url(u, base):
    u = _txt(u).strip()
    if not u:
        return u""
    if u.startswith(u"//"):
        return u"https:" + u
    if u.startswith(u"http"):
        return u
    if u.startswith(u"/"):
        return base + u
    return base + u"/" + u


def _img_kind(data):
    if not data or len(data) < 4:
        return ""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _http(url, headers=None, budget=12):
    """墙钟预算内取流；返回 (status, bytes)，超时/异常返回 (None, b"")。
    IncompleteRead 时用 partial 兜底；不发 Accept-Encoding，不走 gzip。"""
    box = {}

    def _run():
        try:
            req = _Request(_txt(url), headers=headers or {})
            resp = _urlopen(req, timeout=budget)
            try:
                box["code"] = resp.getcode()
            except Exception:
                box["code"] = 200
            box["raw"] = resp.read()
        except _HTTPError as e:
            try:
                box["raw"] = e.read()
            except Exception:
                box["raw"] = b""
            box["code"] = e.code
        except _IncompleteRead as e:
            box["code"] = 200
            try:
                box["raw"] = e.partial or b""
            except Exception:
                box["raw"] = b""
        except Exception:
            box["code"] = None
            box["raw"] = b""

    th = threading.Thread(target=_run)
    try:
        th.setDaemon(True)
    except Exception:
        pass
    th.start()
    th.join(budget)
    try:
        alive = th.is_alive()
    except Exception:
        try:
            alive = th.isAlive()
        except Exception:
            alive = False
    if alive:
        return None, b""
    return box.get("code"), box.get("raw") or b""


def _http_text(url, headers=None, budget=12):
    code, raw = _http(url, headers=headers, budget=budget)
    if code is None:
        return None, u""
    txt = _txt(raw)
    if txt.startswith(u"\ufeff"):
        txt = txt[1:]
    return code, txt


def _proxy_base(spider):
    """取壳子代理地址：Java 桥 -> getProxyUrl 直接调 -> 9978 回退；归一化 /proxy。"""
    cached = getattr(spider, "_proxy_base_cached", None)
    if cached:
        return cached
    base = u""
    try:
        from com.github.catvod import Proxy as _CatProxy
        base = _txt(_CatProxy.getUrl(True))
    except BaseException:
        base = u""
    if not base:
        try:
            base = _txt(spider.getProxyUrl(True))
        except BaseException:
            base = u""
    if not base:
        base = u"http://127.0.0.1:9978/proxy"
    base = base.rstrip(u"/")
    if u"/proxy?" in base:
        base = base.split(u"/proxy?")[0] + u"/proxy"
    if not base.endswith(u"/proxy"):
        base = base + u"/proxy"
    try:
        spider._proxy_base_cached = base
    except Exception:
        pass
    return base


def _tag(name):
    name = _txt(name).strip()
    if not name:
        return u""
    return u'[a=cr:{"name":"%s"/}]%s[/a]' % (name, name)


class Spider(BaseSpider):
    siteName = u"一起影视"

    def __init__(self):
        super(Spider, self).__init__()
        self._proxy_base_cached = u""

    def getName(self):
        return self.siteName

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return 0

    # ---------------- 内部方法 ----------------

    def _headers(self):
        return {"User-Agent": UA, "Referer": SITE + u"/"}

    def _fetch(self, url, budget=12):
        return _http_text(url, headers=self._headers(), budget=budget)

    def _pic(self, pic):
        """封面：webp 走 Photon 转 jpeg；jpg/png 直链绝对化。"""
        pic = _abs_url(pic, SITE)
        if not pic:
            return u""
        low = pic.lower()
        if low.endswith(u".webp"):
            host = pic.split(u"://", 1)[1]
            return u"https://i0.wp.com/" + host
        return pic

    def _parse_cards(self, html):
        videos = []
        seen = set()
        if not html:
            return videos
        for m in re.finditer(
                u'<div class="stui-vodlist__box">(.*?)</div>\\s*</li>',
                html, re.S):
            block = m.group(1)
            hm = re.search(u'href="(/detail/(\\d+)\\.html)"', block)
            if not hm:
                continue
            vid = hm.group(2)
            if vid in seen:
                continue
            title = u""
            tm = re.search(u'title="([^"]+)"', block)
            if tm:
                title = _unescape(tm.group(1).strip())
            if not title:
                tm2 = re.search(u'<h4[^>]*>\\s*<a[^>]*>([^<]+)</a>', block)
                if tm2:
                    title = _unescape(tm2.group(1).strip())
            pic = u""
            pm = re.search(u'data-original="([^"]+)"', block)
            if pm:
                pic = self._pic(pm.group(1).strip())
            note = u""
            nm = re.search(u'<span class="pic-text[^"]*">([^<]*)</span>', block)
            if not nm:
                nm = re.search(u'<span class="score[^"]*">([^<]*)</span>', block)
            if nm:
                note = _unescape(nm.group(1).strip())
            if title:
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": note,
                })
        return videos

    def _page_total(self, html):
        if not html:
            return 0
        m = re.search(u'<li class="active num"><a>\\d+/(\\d+)</a></li>', html)
        if not m:
            return 0
        try:
            return int(m.group(1))
        except Exception:
            return 0

    def _home_list(self):
        code, html = self._fetch(SITE + u"/", budget=8)
        if code is None or not html:
            return []
        return self._parse_cards(html)[:24]

    def _split_eps(self, eps):
        """一线剧集按 <=1900B 分段，同名重复；返回分段串列表。"""
        out = []
        cur = []
        cur_len = 0
        for ep in eps:
            piece = ep
            plen = len(piece.encode("utf-8")) + (1 if cur else 0)
            if cur and cur_len + plen > 1900:
                out.append(u"#".join(cur))
                cur = [ep]
                cur_len = len(ep.encode("utf-8"))
            else:
                cur.append(ep)
                cur_len += plen
        if cur:
            out.append(u"#".join(cur))
        return out

    def _extract_player_url(self, html):
        """player_data JSON 取 url(encrypt 须为 0)；失败回落正则搜 m3u8/mp4。"""
        if not html:
            return u""
        idx = html.find(u"player_data")
        if idx >= 0:
            start = html.find(u"{", idx)
            if start >= 0:
                depth = 0
                i = start
                in_str = False
                esc = False
                while i < len(html):
                    ch = html[i]
                    if in_str:
                        if esc:
                            esc = False
                        elif ch == u"\\":
                            esc = True
                        elif ch == u'"':
                            in_str = False
                    else:
                        if ch == u'"':
                            in_str = True
                        elif ch == u"{":
                            depth += 1
                        elif ch == u"}":
                            depth -= 1
                            if depth == 0:
                                raw = html[start:i + 1]
                                try:
                                    data = json.loads(raw)
                                except Exception:
                                    data = None
                                if isinstance(data, dict):
                                    try:
                                        enc = int(data.get("encrypt") or 0)
                                    except Exception:
                                        enc = 0
                                    u = _txt(data.get("url") or u"")
                                    if u.startswith(u"http") and enc == 0:
                                        return u
                                break
                    i += 1
        m = re.search(u"https?://[^\\s\"'<>]+?\\.(?:m3u8|mp4)[^\\s\"'<>]*", html)
        if m:
            return _unescape(m.group(0))
        return u""

    def _probe_stream(self, url):
        """轻量探活：Range 取 1KB。返回 (ok, dead)；
        ok=可播(#EXTM3U/200/206)，dead=明确 404/403，其余(超时/异常)返回 (False, False)
        由调用方按乐观直链处理。"""
        headers = {"User-Agent": UA, "Referer": SITE + u"/",
                   "Range": "bytes=0-1023"}
        code, raw = _http(url, headers=headers, budget=5)
        if code is None:
            return False, False
        if code in (404, 403, 410):
            return False, True
        if code in (200, 206):
            if raw.startswith(b"#EXTM3U"):
                return True, False
            if raw[:4] == b"ftyp" or raw[:3] == b"\xff\xd8\xff":
                return True, False
            if len(raw) > 0:
                return True, False
        return False, False

    # ---------------- 六接口 ----------------

    def homeContent(self, filter):
        result = {"class": [], "filters": {}, "list": []}
        for name, tid in CATS:
            result["class"].append({"type_id": tid, "type_name": name})
        try:
            result["list"] = self._home_list()
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        try:
            return {"list": self._home_list()}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        page = 1
        try:
            page = int(pg) if pg else 1
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = _txt(tid) if tid else u"1"
        if page > 1:
            url = SITE + u"/show/%s--------%d---.html" % (tid, page)
        else:
            url = SITE + u"/show/%s-----------.html" % tid
        result = {"list": [], "page": page, "pagecount": page,
                  "limit": 0, "total": 0}
        try:
            code, html = self._fetch(url, budget=12)
            if code is not None and html:
                lst = self._parse_cards(html)
                result["list"] = lst
                total = self._page_total(html)
                if total > 0:
                    result["pagecount"] = total
                    result["total"] = total * PER_PAGE
                else:
                    result["pagecount"] = page + 1 if lst else page
                    result["total"] = len(lst)
                result["limit"] = len(lst)
        except Exception:
            pass
        return result

    def detailContent(self, ids):
        result = {"list": []}
        vid = ids[0] if ids else u""
        if not vid:
            return result
        try:
            code, html = self._fetch(SITE + u"/detail/%s.html" % _txt(vid),
                                     budget=12)
            if code is None or not html:
                return result
            title = u""
            m = re.search(u'<h1 class="title">(.*?)</h1>', html, re.S)
            if m:
                title = _strip_tag(m.group(1))
            pic = u""
            m = re.search(u'<img[^>]+data-original="([^"]+)"', html)
            if m:
                pic = self._pic(m.group(1).strip())

            def grab(label):
                mm = re.search(u'<span class="(?:left )?data2">' + label +
                               u'：</span>(.*?)</p>', html, re.S)
                return _strip_tag(mm.group(1)) if mm else u""

            state = grab(u"状态")
            year = grab(u"年份")
            type_name = grab(u"类型")
            area = grab(u"国家")
            director = grab(u"导演")
            actor = u""
            m = re.search(u'<span class="left data2">主演：</span>'
                          u'<span class="data5">(.*?)</span>', html, re.S)
            if m:
                actor = _strip_tag(m.group(1))
            desc = u""
            m = re.search(u'<span class="detail-content"[^>]*>(.*?)</span>',
                          html, re.S)
            if m:
                desc = _strip_tag(m.group(1))
            if not desc:
                m = re.search(u'<span class="detail-sketch">(.*?)</span>',
                              html, re.S)
                if m:
                    desc = _strip_tag(m.group(1))
            line_names = []
            for m in re.finditer(
                    u'<div class="stui-vodlist__head">.*?<h4>(.*?)</h4>',
                    html, re.S):
                name = _strip_tag(m.group(1))
                if name:
                    line_names.append(name)
            playlists = re.findall(
                u'<ul class="stui-content__playlist[^"]*">(.*?)</ul>',
                html, re.S)
            play_from = []
            play_url = []
            for i, pl in enumerate(playlists):
                eps = []
                for em in re.finditer(
                        u'<a[^>]+href="(/play/\\d+-\\d+-\\d+\\.html)"[^>]*>'
                        u'([^<]+)</a>', pl):
                    t = _unescape(em.group(2).strip())
                    if t:
                        eps.append(t + u"$" + em.group(1))
                if not eps:
                    continue
                line = line_names[i] if i < len(line_names) \
                    else u"线路%d" % (i + 1)
                for chunk in self._split_eps(eps):
                    play_from.append(line)
                    play_url.append(chunk)
            actors = [a for a in re.split(u"[\\s,，、]+", actor) if a]
            types = [t for t in re.split(u"[\\s,，、/]+", type_name) if t]
            content_parts = []
            for t in types:
                content_parts.append(_tag(t))
            for a in actors:
                content_parts.append(_tag(a))
            if desc:
                content_parts.append(desc)
            vod = {
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "type_name": type_name,
                "vod_year": year,
                "vod_area": area,
                "vod_remarks": state,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": u" ".join(content_parts),
                "vod_play_from": u"$$$".join(play_from),
                "vod_play_url": u"$$$".join(play_url),
            }
            result["list"].append(vod)
        except Exception:
            pass
        return result

    def playerContent(self, flag, id, vipFlags=None):
        page = id if _txt(id).startswith(u"http") else SITE + _txt(id)
        header = {"User-Agent": UA, "Referer": SITE + u"/"}
        try:
            code, html = self._fetch(page, budget=10)
            if code is not None and html:
                url = self._extract_player_url(html)
                if url:
                    ok, dead = self._probe_stream(url)
                    if dead:
                        return {"parse": 1, "url": page, "header": header}
                    return {"parse": 0, "url": url, "header": header}
        except Exception:
            pass
        return {"parse": 1, "url": page, "header": header}

    def searchContent(self, key, quick=False, pg="1"):
        page = 1
        try:
            page = int(pg) if pg else 1
        except Exception:
            page = 1
        if page < 1:
            page = 1
        key = _txt(key)
        result = {"list": [], "page": page, "pagecount": page,
                  "limit": 0, "total": 0}
        try:
            if page > 1:
                url = SITE + u"/search/%s----------%d---.html" % (_q(key), page)
            else:
                url = SITE + u"/search/-------------.html?wd=%s" % _q(key)
            code, html = self._fetch(url, budget=12)
            if code is not None and html and u"频繁操作" in html:
                time.sleep(3.5)
                code, html = self._fetch(url, budget=12)
            if code is not None and html:
                lst = self._parse_cards(html)
                result["list"] = lst
                total = self._page_total(html)
                if total > 0:
                    result["pagecount"] = total
                    result["total"] = total * PER_PAGE
                else:
                    result["pagecount"] = page + 1 if lst else page
                    result["total"] = len(lst)
                result["limit"] = len(lst)
        except Exception:
            pass
        return result

    def localProxy(self, param):
        try:
            if _parse_qs is None:
                return [404, "text/plain", None, ""]
            qs = _parse_qs(_txt(param))
            do = qs.get("do", [u""])[0]
            if do == "img":
                url = qs.get("url", [u""])[0]
                if not url:
                    return [404, "text/plain", None, ""]
                code, data = _http(url, headers={"User-Agent": UA,
                                                 "Referer": SITE + u"/"},
                                   budget=12)
                kind = _img_kind(data)
                if kind:
                    return [200, kind, data, ""]
                return [404, "text/plain", None, ""]
        except Exception:
            pass
        return [404, "text/plain", None, ""]
