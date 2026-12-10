# -*- coding: utf-8 -*-
# 雪糕TV (www.xgitv.com)  TVBox/影视仓/OK影视 爬虫
# 检修底本：__TV_3_xzol.py（421 行，site https://www.xgitv.com）
# 检修要点：
#   - 原稿顶层 import requests + 方法内 import urllib.request / import html，
#     Jython 2.7 下加载即死或取流恒空；改纯 urllib + 逐名守卫双路导入。
#   - 原稿无 getName、class Spider 裸类、manualVideoCheck 返回 False；
#     改继承 BaseSpider，补 getName(u"雪糕TV")、manualVideoCheck()=0。
#   - 播放根因：player_aaaa 的 m3u8 逐线探活——量子线(lzm3u8)404、
#     非凡线(ffm3u8)/索尼线(snm3u8)在沙箱 403、无尽线(wjwsym3u8)200；
#     playerContent 先探请求线，死链自动换线逐条探活，全灭回 parse=1+播放页。
#   - 选集标记改极短 "vid-sid-nid"（约 17 字节/集），4 线 16 集不超 2048B；
#     超 1900B 按线分段同名重复。
#   - 封面走 images.weserv.nl 中转（webp 加 output=jpg 解 WebP 门控）。
#   - 分类只留 type_id/type_name，不挂 filters；筛选放顶层 filters（keyed-by-type_id）。
#   - 不带域名池，静态单入口 https://www.xgitv.com。
#   - 正常卡图（未加 _BIG）。

import re
import json

try:
    from urllib.parse import quote as _py_quote
    from urllib.parse import unquote as _py_unquote
    from urllib.parse import urljoin as _py_urljoin
    from urllib.parse import urlparse as _py_urlparse
except Exception:
    from urllib import quote as _py_quote
    from urllib import unquote as _py_unquote
    from urlparse import urljoin as _py_urljoin
    from urlparse import urlparse as _py_urlparse

try:
    from urllib.parse import parse_qsl as _py_parse_qsl
except Exception:
    try:
        from urlparse import parse_qsl as _py_parse_qsl
    except Exception:
        _py_parse_qsl = None

try:
    import urllib.request as _urlreq
    from urllib.error import HTTPError as _HTTPError
    from urllib.error import URLError as _URLError
except Exception:
    import urllib2 as _urlreq
    from urllib2 import HTTPError as _HTTPError
    from urllib2 import URLError as _URLError

try:
    from http.client import IncompleteRead as _IncompleteRead
except Exception:
    try:
        from httplib import IncompleteRead as _IncompleteRead
    except Exception:
        _IncompleteRead = None

try:
    import zlib as _zlib
except Exception:
    _zlib = None

try:
    import threading as _threading
except Exception:
    _threading = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

try:
    _STR = basestring
except Exception:
    _STR = str

try:
    _UNICODE = unicode
except Exception:
    _UNICODE = str

try:
    _BYTES = bytes
except Exception:
    _BYTES = str

UA = "Mozilla/5.0 (Linux; Android 13; SM-S9080) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
SITE = "https://www.xgitv.com"


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNICODE):
        return s
    if isinstance(s, _BYTES):
        try:
            return s.decode("utf-8")
        except Exception:
            try:
                return s.decode("utf-8", "ignore")
            except Exception:
                return u""
    try:
        return _UNICODE(s)
    except Exception:
        return u""


def _to_bytes(s):
    if isinstance(s, _BYTES):
        return s
    if isinstance(s, _UNICODE):
        return s.encode("utf-8")
    return _to_bytes(_txt(s))


def _q(s):
    try:
        return _py_quote(_to_bytes(_txt(s)), safe="")
    except Exception:
        return ""


def _unq(s):
    s = _txt(s)
    try:
        raw = _py_unquote(s)
    except Exception:
        return s
    if isinstance(raw, _UNICODE):
        try:
            return raw.encode("latin-1").decode("utf-8")
        except Exception:
            return raw
    try:
        return raw.decode("utf-8")
    except Exception:
        return _txt(raw)


def _log(msg):
    try:
        import sys
        sys.stdout.write("[xgitv] " + _txt(msg) + "\n")
    except Exception:
        pass


def _html_unescape(s):
    s = _txt(s or u"")
    if not s:
        return u""
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(s)
    except Exception:
        pass
    try:
        import html as _h
        return _txt(_h.unescape(s))
    except Exception:
        pass
    s = s.replace(u"&amp;", u"&").replace(u"&lt;", u"<").replace(u"&gt;", u">")
    s = s.replace(u"&quot;", u'"').replace(u"&#39;", u"'").replace(u"&nbsp;", u" ")
    def _num(m):
        try:
            n = int(m.group(1))
            if n < 0x110000:
                return unichr(n)
        except Exception:
            pass
        return m.group(0)
    try:
        s = re.sub(u"&#(\\d+);", _num, s)
    except Exception:
        pass
    return s


def _gunzip(data):
    if not data:
        return data
    if _zlib is None:
        return data
    if data[:2] != b"\x1f\x8b":
        return data
    try:
        d = _zlib.decompressobj(31)
        out = d.decompress(data)
        try:
            out += d.flush()
        except Exception:
            pass
        return out
    except Exception:
        return data


def _spawn_thread(fn):
    if _threading is None:
        return None
    try:
        t = _threading.Thread(target=fn)
        t.setDaemon(True)
        t.start()
        return t
    except Exception:
        return None


def _build_opener():
    try:
        import urllib.request as _rq
    except Exception:
        import urllib2 as _rq
    try:
        from urllib.request import ProxyHandler as _PH
    except Exception:
        try:
            from urllib2 import ProxyHandler as _PH
        except Exception:
            _PH = None
    handlers = []
    if _PH is not None:
        try:
            handlers.append(_PH({}))
        except Exception:
            pass
    try:
        return _rq.build_opener(*handlers)
    except Exception:
        return _rq.build_opener()


def _urlopen_raw(url, headers, timeout=6, method=None, data=None):
    box = {}

    def _run():
        try:
            opener = _build_opener()
            req = _urlreq.Request(url, headers=headers)
            if method:
                try:
                    req.get_method = lambda: method
                except Exception:
                    pass
            resp = opener.open(req, data=data, timeout=timeout)
            try:
                body = resp.read()
            except Exception as e:
                if _IncompleteRead is not None and isinstance(e, _IncompleteRead):
                    body = e.partial or b""
                else:
                    partial = getattr(e, "partial", None)
                    if partial is None:
                        cause = getattr(e, "__cause__", None)
                        if cause is not None:
                            partial = getattr(cause, "partial", None)
                    body = partial or b""
            try:
                code = resp.getcode()
            except Exception:
                code = 200
            try:
                ctype = resp.headers.get("Content-Type", "")
            except Exception:
                ctype = ""
            try:
                resp.close()
            except Exception:
                pass
            box["r"] = (code, _gunzip(body), ctype)
        except _HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b""
            try:
                ctype = e.headers.get("Content-Type", "") if e.headers else ""
            except Exception:
                ctype = ""
            box["r"] = (e.code, _gunzip(body), ctype)
        except Exception as e:
            if _IncompleteRead is not None and isinstance(e, _IncompleteRead):
                box["r"] = (0, _gunzip(e.partial or b""), "")
            else:
                box["r"] = (0, b"", "")

    t = _spawn_thread(_run)
    if t is None:
        _run()
    else:
        t.join(8)
    r = box.get("r")
    if r is None:
        return (0, b"", "")
    return r


class Spider(BaseSpider):
    def __init__(self):
        self.site = SITE
        self.name = u"雪糕TV"
        self.header = {
            "User-Agent": UA,
            "Referer": self.site + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        self._extend = {}
        self._home = None
        self._cats = [(u"dianying", u"电影"), (u"dianshiju", u"剧集"), (u"zongyi", u"综艺"), (u"dongman", u"动漫")]
        self._subs = {
            u"dianying": [(u"zilei1", u"动作片"), (u"zilei2", u"喜剧片"), (u"zilei3", u"爱情片"), (u"zilei4", u"科幻片"), (u"zilei5", u"恐怖片"), (u"zilei6", u"剧情片"), (u"zilei7", u"战争片"), (u"jilupian", u"纪录片"), (u"qita", u"其他")],
            u"dianshiju": [(u"zilei8", u"国产剧"), (u"zilei9", u"港台剧"), (u"zilei10", u"日韩剧"), (u"zilei11", u"欧美剧"), (u"haiwaiju", u"海外剧")],
            u"zongyi": [],
            u"dongman": [],
        }

    def getName(self):
        return u"雪糕TV"

    def getDependence(self):
        return []

    def manualVideoCheck(self):
        return 0

    def isVideoFormat(self, url):
        if not url:
            return False
        u = _txt(url).lower()
        return u.endswith((u".m3u8", u".mp4", u".flv", u".mkv", u".ts", u".avi")) or u"m3u8" in u

    def destroy(self):
        pass

    def action(self, action):
        return {}

    def init(self, extend=""):
        self._extend = {}
        if isinstance(extend, dict):
            self._extend = extend
        elif isinstance(extend, _STR) and _txt(extend).strip():
            try:
                e = json.loads(_txt(extend))
                if isinstance(e, dict):
                    self._extend = e
            except Exception:
                pass

    def _fetch_headers(self, referer=None):
        h = dict(self.header)
        h["Accept-Encoding"] = "identity"
        if referer:
            h["Referer"] = referer
        return h

    def _get(self, url, referer=None):
        if not url:
            return u""
        code, body, ctype = _urlopen_raw(url, self._fetch_headers(referer))
        if code != 200 or not body:
            return u""
        try:
            return body.decode("utf-8", "ignore")
        except Exception:
            return u""

    def _head(self, url, referer=None):
        if not url:
            return (0, b"", "")
        return _urlopen_raw(url, self._fetch_headers(referer), method="HEAD")

    def _probe_m3u8(self, url, referer=None):
        if not url:
            return False
        try:
            opener = _build_opener()
            req = _urlreq.Request(url, headers=self._fetch_headers(referer))
            try:
                req.add_header("Range", "bytes=0-4095")
            except Exception:
                pass
            box = {}

            def _run():
                try:
                    resp = opener.open(req, timeout=6)
                    try:
                        body = resp.read()
                    except Exception as e:
                        if _IncompleteRead is not None and isinstance(e, _IncompleteRead):
                            body = e.partial or b""
                        else:
                            body = getattr(e, "partial", None) or b""
                    try:
                        code = resp.getcode()
                    except Exception:
                        code = 200
                    try:
                        ctype = resp.headers.get("Content-Type", "")
                    except Exception:
                        ctype = ""
                    try:
                        resp.close()
                    except Exception:
                        pass
                    box["r"] = (code, _gunzip(body), ctype)
                except _HTTPError as e:
                    try:
                        body = e.read()
                    except Exception:
                        body = b""
                    box["r"] = (e.code, _gunzip(body), "")
                except Exception:
                    box["r"] = (0, b"", "")

            t = _spawn_thread(_run)
            if t is None:
                _run()
            else:
                t.join(8)
            r = box.get("r")
            if r is None:
                return False
            code, body, ctype = r
            if code not in (200, 206):
                return False
            if not body:
                return "mpegurl" in _txt(ctype).lower()
            try:
                head = body.decode("utf-8", "ignore")
            except Exception:
                head = ""
            return "#EXTM3U" in head or "mpegurl" in _txt(ctype).lower()
        except Exception:
            return False

    def _u(self, u):
        u = _txt(u or u"").strip()
        if not u:
            return u
        if u.startswith(u"//"):
            return u"https:" + u
        if u.startswith(u"http"):
            return u
        if u.startswith(u"/"):
            return self.site + u
        return self.site + u"/" + u.lstrip(u"/")

    def _pic(self, u):
        u = _txt(u or u"").strip()
        if not u:
            return u""
        full = self._u(u)
        try:
            host = _py_urlparse(full).netloc.lower()
        except Exception:
            host = u""
        if host == "www.xgitv.com":
            path = full[len("https://www.xgitv.com"):]
            if path.lower().endswith(".webp"):
                return "https://images.weserv.nl/?url=www.xgitv.com" + _q(path) + "&output=jpg"
            return "https://images.weserv.nl/?url=www.xgitv.com" + _q(path)
        return full

    def _clean(self, s):
        if not s:
            return u""
        s = _txt(s)
        s = re.sub(u"<[^>]+>", u"", s)
        return _html_unescape(s).strip()

    def _tags(self, s):
        s = self._clean(s)
        out = []
        for name in s.replace(u"，", u"/").split(u"/"):
            name = name.strip().strip(u" /")
            if name:
                out.append(u'[a=cr:{"name":"%s"}/]%s[/a]' % (name, name))
        return u" ".join(out)

    def _json_obj(self, html, key):
        html = _txt(html or u"")
        i = html.find(key)
        if i < 0:
            return None
        j = html.find(u"{", i)
        if j < 0:
            return None
        depth = 0
        instr = False
        esc = False
        k = j
        while k < len(html):
            c = html[k]
            if instr:
                if esc:
                    esc = False
                elif c == u"\\":
                    esc = True
                elif c == u'"':
                    instr = False
            else:
                if c == u'"':
                    instr = True
                elif c == u"{":
                    depth += 1
                elif c == u"}":
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(html[j:k + 1])
                        except Exception:
                            return None
            k += 1
        return None

    def _items(self, html):
        out = []
        seen = set()
        for bm in re.finditer(u'<li[^>]*class="[^"]*hl-list-item[^"]*"[^>]*>([\\s\\S]*?)</li>', _txt(html or u"")):
            block = bm.group(1)
            hm = re.search(u'href="(/voddetail/\\d+\\.html[^"]*)"', block)
            if not hm:
                continue
            vid = self._u(hm.group(1))
            if vid in seen:
                continue
            tm = re.search(u'title="([^"]+)"', block)
            if not tm:
                continue
            im = re.search(u'data-original="([^"]+)"', block) or re.search(u'<img[^>]+src="([^"]+)"', block)
            rm = re.search(u'remarks">([^<]+)</span>', block)
            seen.add(vid)
            out.append({
                "vod_id": vid,
                "vod_name": self._clean(tm.group(1)),
                "vod_pic": self._pic(im.group(1)) if im else u"",
                "vod_remarks": self._clean(rm.group(1)) if rm else u"",
            })
        return out

    def _banner_items(self, html):
        out = []
        seen = set()
        for bm in re.finditer(u'<a[^>]*class="[^"]*hl-br-thumb[^"]*"[^>]*href="(/voddetail/\\d+\\.html[^"]*)"[^>]*title="([^"]+)"[^>]*data-original="([^"]+)"', _txt(html or u"")):
            vid = self._u(bm.group(1))
            if vid in seen:
                continue
            seen.add(vid)
            out.append({
                "vod_id": vid,
                "vod_name": self._clean(bm.group(2)),
                "vod_pic": self._pic(bm.group(3)),
                "vod_remarks": u"",
            })
        return out

    def _pagecount(self, html):
        m = re.search(u'hl-page-total">\\s*\\d+\\s*&nbsp;/&nbsp;\\s*(\\d+)\\s*页', _txt(html or u""))
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass
        return 1

    def _resolve(self, tid, extend):
        tid = _txt(tid or u"").strip()
        m = re.search(u"/vodshow/([a-z0-9]+)", tid)
        if m:
            tid = m.group(1)
        if tid not in self._subs:
            return u"dianying"
        sub = u""
        e = extend
        if isinstance(e, _STR) and _txt(e).strip():
            try:
                e = json.loads(_txt(e))
            except Exception:
                e = {}
        if isinstance(e, dict):
            sub = _txt(e.get("sub", u"") or u"")
        if sub:
            for s, _n in self._subs.get(tid, []):
                if s == sub:
                    return sub
        return tid

    def _filters(self):
        filters = {}
        for slug, name in self._cats:
            vals = [{u"n": u"全部", u"v": u""}]
            for s, n in self._subs.get(slug, []):
                vals.append({u"n": n, u"v": s})
            filters[slug] = [{u"key": u"sub", u"name": u"分类", u"value": vals}]
        return filters

    def _home_list(self, html):
        items = self._items(html)
        seen = set()
        for i in items:
            seen.add(i["vod_id"])
        for b in self._banner_items(html):
            if b["vod_id"] not in seen:
                seen.add(b["vod_id"])
                items.append(b)
        return items

    def homeContent(self, filter=None):
        cats = [{u"type_id": s, u"type_name": n} for s, n in self._cats]
        try:
            if self._home is None:
                self._home = self._get(self.site)
            html = self._home or u""
            if not html:
                return {u"class": cats, u"filters": self._filters(), u"list": []}
            return {u"class": cats, u"filters": self._filters(), u"list": self._home_list(html)}
        except Exception:
            return {u"class": cats, u"list": []}

    def homeVideoContent(self, pg="1"):
        try:
            if self._home is None:
                self._home = self._get(self.site)
            html = self._home or u""
            return {u"list": self._home_list(html) if html else []}
        except Exception:
            return {u"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        slug = self._resolve(tid, extend if extend is not None else self._extend)
        url = self.site + u"/vodshow/" + slug + u"--------" + _txt(pg) + u"---.html"
        try:
            html = self._get(url)
        except Exception:
            html = u""
        if not html:
            return {u"list": [], u"page": pg, u"pagecount": pg, u"limit": 36, u"total": pg * 36}
        items = self._items(html)
        pc = self._pagecount(html)
        if pc < pg:
            pc = pg
        return {u"list": items, u"page": pg, u"pagecount": pc, u"limit": 36, u"total": pc * 36}

    def _split_lines(self, name, eps):
        segs = []
        cur = []
        cur_len = 0
        for ep in eps:
            add = len(ep) + (1 if cur else 0)
            if cur and cur_len + add > 1900:
                segs.append((name, u"#".join(cur)))
                cur = []
                cur_len = 0
            cur.append(ep)
            cur_len += add
        if cur:
            segs.append((name, u"#".join(cur)))
        return segs

    def detailContent(self, ids):
        vid = ids
        if isinstance(ids, (list, tuple)):
            vid = ids[0] if ids else u""
        vid = _txt(vid or u"").strip()
        if not vid:
            return {u"list": []}
        if vid.startswith(u"http"):
            url = vid
        elif vid.startswith(u"/"):
            url = self._u(vid)
        elif vid.isdigit():
            url = self.site + u"/voddetail/" + vid + u".html"
        else:
            m = re.search(u"(\\d+)", vid)
            if not m:
                return {u"list": []}
            url = self.site + u"/voddetail/" + m.group(1) + u".html"
        try:
            html = self._get(url)
        except Exception:
            html = u""
        if not html or u"hl-dc-title" not in html:
            return {u"list": []}
        tm = re.search(u'<h2[^>]*class="[^"]*hl-dc-title[^"]*"[^>]*>(.*?)</h2>', html, re.S)
        title = self._clean(tm.group(1)) if tm else u""
        if not title:
            tm2 = re.search(u"<title[^>]*>(.*?)</title>", html, re.S)
            if tm2:
                t2 = self._clean(tm2.group(1))
                m2 = re.search(u"《([^》]+)》", t2)
                title = m2.group(1) if m2 else t2.split(u"_")[0].split(u"在")[0]
        pm = re.search(u'<div[^>]*class="[^"]*hl-dc-pic[^"]*"[^>]*>[\\s\\S]*?data-original="([^"]+)"', html)
        pic = self._pic(pm.group(1)) if pm else u""
        actor = u""
        am = re.search(u'<em[^>]*>主演：</em>(.*?)</li>', html, re.S)
        if am:
            actor = self._tags(am.group(1))
        director = u""
        dm2 = re.search(u'<em[^>]*>导演：</em>(.*?)</li>', html, re.S)
        if dm2:
            director = self._tags(dm2.group(1))
        remarks = u""
        sm = re.search(u'<em[^>]*>状态：</em>(.*?)</li>', html, re.S)
        if sm:
            remarks = self._clean(sm.group(1))
        area = u""
        am2 = re.search(u'<em[^>]*>地区：</em>(.*?)</li>', html, re.S)
        if am2:
            area = self._clean(am2.group(1))
        year = u""
        ym = re.search(u'<em[^>]*>年份：</em>(.*?)</li>', html, re.S)
        if ym:
            year = self._clean(ym.group(1))
        vclass = u""
        cm2 = re.search(u'<em[^>]*>类型：</em>(.*?)</li>', html, re.S)
        if cm2:
            vclass = self._tags(cm2.group(1))
        desc = u""
        cm = re.search(u'<span[^>]*class="[^"]*hl-content-text[^"]*"[^>]*>(.*?)</span>', html, re.S)
        if cm:
            desc = self._clean(cm.group(1))
        tabs = re.findall(u'hl-tabs-btn[^>]*alt="([^"]+)"', html)
        boxes = re.findall(u'<ul[^>]*class="[^"]*hl-plays-list[^"]*"[^>]*>(.*?)</ul>', html, re.S)
        play_from = []
        play_url = []
        for idx, box in enumerate(boxes):
            name = tabs[idx] if idx < len(tabs) else u"线路%d" % (idx + 1)
            eps = []
            seen = set()
            for em in re.finditer(u'href="(/vodplay/(\\d+)-(\\d+)-(\\d+)\\.html)"[^>]*>([^<]*)</a>', box, re.S):
                href = em.group(1)
                if href in seen:
                    continue
                seen.add(href)
                ename = self._clean(em.group(5))
                if not ename:
                    ename = u"第%d集" % (len(eps) + 1)
                eps.append(u"%s$%s-%s-%s" % (ename, em.group(2), em.group(3), em.group(4)))
            if eps:
                for nm, seg in self._split_lines(name, eps):
                    play_from.append(nm)
                    play_url.append(seg)
        vod = {
            u"vod_id": url,
            u"vod_name": title,
            u"vod_pic": pic,
            u"vod_actor": actor,
            u"vod_director": director,
            u"vod_remarks": remarks,
            u"vod_content": desc,
            u"vod_play_from": u"$$$".join(play_from),
            u"vod_play_url": u"$$$".join(play_url),
        }
        if area:
            vod[u"vod_area"] = area
        if year:
            vod[u"vod_year"] = year
        if vclass:
            vod[u"vod_class"] = vclass
        return {u"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        key = _txt(key or u"").strip()
        if not key:
            return {u"list": [], u"page": pg, u"pagecount": pg, u"limit": 12, u"total": pg * 12}
        k = _q(key)
        if pg <= 1:
            url = self.site + u"/vodsearch/-------------.html?wd=" + k
        else:
            url = self.site + u"/vodsearch/" + k + u"----------" + _txt(pg) + u"---.html"
        try:
            html = self._get(url)
        except Exception:
            html = u""
        if not html:
            return {u"list": [], u"page": pg, u"pagecount": pg, u"limit": 12, u"total": pg * 12}
        items = self._items(html)
        pc = self._pagecount(html)
        if pc < pg:
            pc = pg
        return {u"list": items, u"page": pg, u"pagecount": pc, u"limit": 12, u"total": pc * 12}

    def _norm_play(self, ids):
        s = _txt(ids or u"").strip()
        if not s:
            return (u"", u"")
        m = re.search(u"(\\d+)-(\\d+)-(\\d+)", s)
        if m and (u"/vodplay/" in s or re.match(u"^\\d+-\\d+-\\d+$", s)):
            vid, sid, nid = m.group(1), m.group(2), m.group(3)
            return (vid, self.site + u"/vodplay/" + vid + u"-" + sid + u"-" + nid + u".html")
        if s.startswith(u"http") and u"/vodplay/" in s:
            mm = re.search(u"/vodplay/(\\d+)-(\\d+)-(\\d+)\\.html", s)
            if mm:
                return (mm.group(1), s.split(u"?")[0])
            return (u"", s)
        if s.startswith(u"/vodplay/"):
            return self._norm_play(self._u(s))
        if s.isdigit():
            return (s, u"")
        return (u"", u"")

    def _extract_m3u8(self, html, play_url):
        if not html:
            return u""
        d = self._json_obj(html, u"player_aaaa")
        found = u""
        if d and d.get("url"):
            found = _txt(d.get("url"))
        if not found:
            i = html.find(u"player_aaaa")
            if i >= 0:
                m = re.search(u'"url"\\s*:\\s*"([^"]+)"', html[i:i + 3000])
                if m:
                    found = m.group(1)
        if not found:
            m = re.search(u"(https?://[^\\s\"'<>]+\\.m3u8[^\\s\"'<>]*)", html)
            if m:
                found = m.group(1)
        if not found:
            return u""
        found = found.strip()
        for _i in range(2):
            dec = _unq(found)
            if dec == found:
                break
            found = dec
        if found.startswith(u"//"):
            found = u"https:" + found
        elif not found.startswith(u"http"):
            found = self._u(found)
        return found

    def _play_line(self, vid, sid, nid):
        play_url = self.site + u"/vodplay/" + vid + u"-" + _txt(sid) + u"-" + _txt(nid) + u".html"
        try:
            html = self._get(play_url, referer=self.site + u"/")
        except Exception:
            html = u""
        if not html:
            return (u"", play_url)
        if u"<iframe" in html and u"player_aaaa" not in html:
            im = re.search(u'<iframe[^>]+src="([^"]+)"', html)
            if im:
                try:
                    html2 = self._get(self._u(im.group(1)), referer=play_url)
                except Exception:
                    html2 = u""
                if html2:
                    html = html2
        m3u8 = self._extract_m3u8(html, play_url)
        if not m3u8:
            return (u"", play_url)
        if self._probe_m3u8(m3u8, referer=play_url):
            return (m3u8, play_url)
        return (u"", play_url)

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else u""
        vid, play_url = self._norm_play(ids)
        if not play_url:
            return {u"parse": 1, u"url": self.site + u"/", u"header": dict(self.header)}
        m = re.search(u"/vodplay/(\\d+)-(\\d+)-(\\d+)\\.html", play_url)
        if m:
            vid, cur_sid, nid = m.group(1), m.group(2), m.group(3)
            m3u8, _u = self._play_line(vid, cur_sid, nid)
            if m3u8:
                return {u"parse": 0, u"url": m3u8, u"header": dict(self.header)}
            for alt in (u"1", u"2", u"3", u"4"):
                if alt == cur_sid:
                    continue
                m3u8, _u = self._play_line(vid, alt, nid)
                if m3u8:
                    return {u"parse": 0, u"url": m3u8, u"header": dict(self.header)}
            return {u"parse": 1, u"url": play_url, u"header": dict(self.header)}
        try:
            html = self._get(play_url, referer=self.site + u"/")
        except Exception:
            html = u""
        m3u8 = self._extract_m3u8(html, play_url)
        if m3u8 and self._probe_m3u8(m3u8, referer=play_url):
            return {u"parse": 0, u"url": m3u8, u"header": dict(self.header)}
        return {u"parse": 1, u"url": play_url, u"header": dict(self.header)}

    def _parse_proxy_param(self, param):
        if isinstance(param, dict):
            return _txt(param.get("do", u"") or u""), _txt(param.get("url", u"") or u"")
        s = _txt(param or u"").strip()
        if not s:
            return u"", u""
        if s.startswith(u"{"):
            try:
                d = json.loads(s)
                if isinstance(d, dict):
                    return _txt(d.get("do", u"") or u""), _txt(d.get("url", u"") or u"")
            except Exception:
                pass
        do = u""
        url = u""
        if _py_parse_qsl is not None:
            try:
                for k, v in _py_parse_qsl(_to_bytes(s) if isinstance(s, _UNICODE) else s, keep_blank_values=True):
                    kk = _txt(k)
                    if kk == u"do":
                        do = _txt(v)
                    elif kk == u"url":
                        url = _txt(v)
            except Exception:
                pass
        if not url:
            m = re.search(u"url=([^&]+)", s)
            if m:
                url = _unq(m.group(1))
        if not do:
            m = re.search(u"(?:^|&)do=([^&]+)", s)
            if m:
                do = _unq(m.group(1))
        return do, url

    def localProxy(self, param):
        do, url = self._parse_proxy_param(param)
        if not url:
            return [404, "text/plain", b"", None]
        url = _unq(url)
        if not url.startswith(u"http"):
            return [404, "text/plain", b"", None]
        code, body, ctype = _urlopen_raw(url, self._fetch_headers(self.site + u"/"))
        if do == u"m3u8":
            if code != 200 or not body:
                return [404, "text/plain", b"", None]
            try:
                text = body.decode("utf-8", "ignore")
            except Exception:
                return [404, "text/plain", b"", None]
            if "#EXTM3U" not in text:
                return [200, "application/vnd.apple.mpegurl", body, None]
            out = []
            for line in text.splitlines():
                s = line.strip()
                if not s:
                    out.append(line)
                    continue
                if s.startswith(u"#"):
                    out.append(line)
                    continue
                if s.startswith(u"http"):
                    out.append(line)
                    continue
                try:
                    absu = _py_urljoin(url, s)
                except Exception:
                    absu = s
                out.append(absu)
            return [200, "application/vnd.apple.mpegurl", _to_bytes(u"\n".join(out)), None]
        if code != 200 or not body:
            return [404, "text/plain", b"", None]
        if do == u"ts":
            return [200, "video/MP2T", body, None]
        if do == u"img":
            return [200, ctype or "image/jpeg", body, None]
        return [200, ctype or "application/octet-stream", body, None]
