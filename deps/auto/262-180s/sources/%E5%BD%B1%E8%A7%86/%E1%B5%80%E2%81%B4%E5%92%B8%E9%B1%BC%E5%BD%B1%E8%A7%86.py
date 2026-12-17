# -*- coding: utf-8 -*-
import re
import json
import ssl
import zlib
import threading

try:
    import http.cookiejar as _cookielib
except Exception:
    try:
        import cookielib as _cookielib
    except Exception:
        _cookielib = None

try:
    from urllib.parse import quote as _quote
    from urllib.parse import unquote as _unquote
    from urllib.parse import urlparse as _urlparse
    from urllib.parse import parse_qs as _parse_qs
    from urllib.request import build_opener as _build_opener
    from urllib.request import Request as _Request
    from urllib.request import HTTPCookieProcessor as _CookieProc
    from urllib.request import HTTPSHandler as _HTTPSHandler
    from urllib.error import HTTPError as _HTTPError
    from urllib.error import URLError as _URLError
except Exception:
    from urllib import quote as _quote
    from urllib import unquote as _unquote
    from urlparse import urlparse as _urlparse
    from urlparse import parse_qs as _parse_qs
    from urllib2 import build_opener as _build_opener
    from urllib2 import Request as _Request
    from urllib2 import HTTPCookieProcessor as _CookieProc
    from urllib2 import HTTPSHandler as _HTTPSHandler
    from urllib2 import HTTPError as _HTTPError
    from urllib2 import URLError as _URLError

try:
    import html as _html_mod
    _html_unescape = _html_mod.unescape
except Exception:
    try:
        from HTMLParser import HTMLParser as _HTMLParser
        _html_unescape = _HTMLParser().unescape
    except Exception:
        _html_unescape = None

try:
    from http.server import BaseHTTPRequestHandler as _ImgHandlerBase
    from http.server import HTTPServer as _ImgServer
except Exception:
    from BaseHTTPServer import BaseHTTPRequestHandler as _ImgHandlerBase
    from BaseHTTPServer import HTTPServer as _ImgServer

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getCache(self, key):
            return None

        def setCache(self, key, value):
            return "fail"

        def delCache(self, key):
            return "fail"


def _txt(s):
    if s is None:
        return u""
    try:
        if isinstance(s, unicode):
            return s
    except Exception:
        pass
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8", "ignore")
        except Exception:
            return u""
    try:
        return unicode(s)
    except Exception:
        pass
    return str(s)


def _q(s):
    t = _txt(s)
    try:
        return _quote(t, safe="")
    except Exception:
        pass
    try:
        return _quote(t.encode("utf-8"), safe="")
    except Exception:
        return u""


if _html_unescape is None:
    _ENT = {u"amp": u"&", u"lt": u"<", u"gt": u">", u"quot": u'"', u"apos": u"'", u"nbsp": u" "}

    def _html_unescape(s):
        t = _txt(s)

        def _rep(m):
            e = m.group(1)
            if e.startswith(u"#x") or e.startswith(u"#X"):
                try:
                    return unichr(int(e[2:], 16))
                except Exception:
                    return m.group(0)
            if e.startswith(u"#"):
                try:
                    return unichr(int(e[1:]))
                except Exception:
                    return m.group(0)
            return _ENT.get(e, m.group(0))
        try:
            return re.sub(u"&(#x[0-9a-fA-F]+|#[0-9]+|[a-zA-Z]+);", _rep, t)
        except Exception:
            return t


def _gunzip(raw):
    if not raw or len(raw) < 2 or raw[:2] != b"\x1f\x8b":
        return raw
    try:
        d = zlib.decompressobj(31)
        out = d.decompress(raw)
        try:
            out += d.flush()
        except Exception:
            pass
        return out if out else raw
    except Exception:
        return raw


_UA = u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
_SITE = u"https://www.jxw888.cn"


def _img_ct(data):
    if not data:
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


def _img_referer(url):
    if u"doubanio.com" in url or u"douban.com" in url:
        return u"https://movie.douban.com/"
    return _SITE + u"/"


def _img_fetch(url):
    try:
        req = _Request(_txt(url), headers={"User-Agent": _txt(_UA), "Referer": _txt(_img_referer(url))})
        resp = _build_opener().open(req, timeout=8)
        try:
            data = resp.read()
        finally:
            try:
                resp.close()
            except Exception:
                pass
        if not data:
            return "", None
        mime = _img_ct(data)
        if not mime:
            return "", None
        return mime, data
    except Exception:
        return "", None


class _ImgHandler(_ImgHandlerBase):
    def log_message(self, *a):
        pass

    def _send(self, code, mime, data):
        try:
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if data:
                self.wfile.write(data)
        except Exception:
            pass

    def do_GET(self):
        try:
            q = _urlparse(self.path).query
            u = ""
            i = q.find("u=")
            if i >= 0:
                u = _unquote(q[i + 2:])
            if not u:
                self._send(404, "text/plain", b"")
                return
            mime, data = _img_fetch(u)
            if not mime or not data:
                self._send(404, "text/plain", b"")
                return
            self._send(200, mime, data)
        except Exception:
            try:
                self._send(404, "text/plain", b"")
            except Exception:
                pass


_IMG_STATE = {"port": 0, "server": None}


def _img_ensure():
    if _IMG_STATE.get("port"):
        return _IMG_STATE["port"]
    for port in range(18100, 18120):
        try:
            srv = _ImgServer(("127.0.0.1", port), _ImgHandler)
            t = threading.Thread(target=srv.serve_forever)
            try:
                t.setDaemon(True)
            except Exception:
                pass
            t.start()
            _IMG_STATE["port"] = port
            _IMG_STATE["server"] = srv
            return port
        except Exception:
            continue
    return 0


def _proxy_base():
    url = ""
    try:
        from com.github.catvod import Proxy as _JProxy
        try:
            url = _JProxy.getUrl(True)
        except Exception:
            url = ""
    except:
        url = ""
    if not url:
        url = "http://127.0.0.1:9978/proxy"
    try:
        u = _txt(url).strip().rstrip("/")
        if "/proxy?" in u:
            u = u.split("/proxy?", 1)[0] + "/proxy"
        if not u.endswith("/proxy"):
            u = u + "/proxy"
        return u
    except Exception:
        return "http://127.0.0.1:9978/proxy"


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = "https://www.jxw888.cn"
        self.siteName = u"咸鱼影视"
        self._ua = _UA
        self.options = {}
        try:
            ctx = ssl.create_default_context()
            try:
                ctx.check_hostname = False
            except Exception:
                pass
            try:
                ctx.verify_mode = ssl.CERT_NONE
            except Exception:
                pass
            self.ctx = ctx
        except Exception:
            self.ctx = None
        handlers = []
        self.cj = None
        if _cookielib is not None:
            try:
                self.cj = _cookielib.CookieJar()
                handlers.append(_CookieProc(self.cj))
            except Exception:
                self.cj = None
        https_handler = None
        try:
            if self.ctx is not None:
                https_handler = _HTTPSHandler(context=self.ctx)
            else:
                https_handler = _HTTPSHandler()
        except Exception:
            try:
                https_handler = _HTTPSHandler()
            except Exception:
                https_handler = None
        if https_handler is not None:
            handlers.append(https_handler)
        try:
            self.opener = _build_opener(*handlers)
        except Exception:
            self.opener = _build_opener()
        self.sub_map = {
            "1": [
                ("6", u"动作片"), ("7", u"喜剧片"), ("8", u"爱情片"), ("9", u"科幻片"),
                ("10", u"恐怖片"), ("11", u"剧情片"), ("12", u"战争片"), ("20", u"记录片"),
                ("45", u"预告片"),
            ],
            "2": [
                ("13", u"国产剧"), ("14", u"香港剧"), ("15", u"韩国剧"), ("16", u"欧美剧"),
                ("21", u"台湾剧"), ("22", u"日本剧"), ("23", u"海外剧"), ("24", u"泰国剧"),
            ],
            "3": [
                ("25", u"大陆综艺"), ("26", u"港台综艺"), ("27", u"日韩综艺"), ("28", u"欧美综艺"),
            ],
            "4": [
                ("29", u"国产动漫"), ("30", u"日韩动漫"), ("31", u"欧美动漫"), ("32", u"港台动漫"),
                ("33", u"海外动漫"),
            ],
            "36": [
                ("37", u"足球"), ("38", u"篮球"), ("39", u"网球"), ("40", u"斯诺克"),
            ],
        }
        mains = [
            ("1", u"电影片"), ("2", u"连续剧"), ("3", u"综艺片"), ("4", u"动漫片"),
            ("35", u"电影解说"), ("36", u"体育"), ("46", u"短剧"),
        ]
        self.classes = [(u"latest", u"最新更新")]
        for tid, name in mains:
            self.classes.append((tid, name))
            for sid, sname in self.sub_map.get(tid, []):
                self.classes.append((sid, sname))
        self.card_style = {"type": "rect", "ratio": 0.67}

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return True

    def getName(self):
        return self.siteName

    def isVideoFormat(self, url):
        low = _txt(url).lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd"))

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        self.options = {}

    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {"code": 0, "text": u"", "err": "empty url", "final_url": ""}
        target_url = _txt(target_url)
        if target_url.startswith(u"//"):
            target_url = u"https:" + target_url
        elif target_url.startswith(u"/"):
            target_url = self.siteUrl + target_url
        headers = {
            "User-Agent": _txt(self._ua),
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "identity",
            "Connection": "close",
        }
        last_err = u""
        for attempt in range(3):
            try:
                req = _Request(target_url, headers=headers)
                resp = self.opener.open(req, timeout=8)
                try:
                    code = resp.getcode()
                    final_url = resp.geturl()
                    raw = resp.read()
                    try:
                        enc = resp.headers.get("Content-Encoding", "")
                    except Exception:
                        enc = ""
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if raw[:2] == b"\x1f\x8b" or enc == "gzip":
                    raw = _gunzip(raw)
                elif enc == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except Exception:
                        try:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        except Exception:
                            pass
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    try:
                        text = raw.decode("utf-8", "ignore")
                    except Exception:
                        text = _txt(raw)
                return {"code": code, "text": text, "err": "", "final_url": final_url}
            except _HTTPError as e:
                last_err = "HTTP %s" % e.code
                if e.code in (451, 403, 429) and attempt < 2:
                    continue
                err_raw = ""
                try:
                    err_raw = e.read().decode("utf-8", "ignore")
                except Exception:
                    pass
                return {"code": e.code, "text": err_raw, "err": _txt(str(e)), "final_url": target_url}
            except Exception as e:
                partial = getattr(e, "partial", None)
                if partial is None:
                    cause = getattr(e, "__cause__", None)
                    if cause is not None:
                        partial = getattr(cause, "partial", None)
                if partial:
                    try:
                        raw = _gunzip(partial)
                        text = raw.decode("utf-8", "ignore")
                        return {"code": 200, "text": text, "err": "partial", "final_url": target_url}
                    except Exception:
                        pass
                last_err = _txt(str(e))
                if attempt < 2:
                    continue
                return {"code": -1, "text": u"", "err": last_err, "final_url": target_url}
        return {"code": -1, "text": u"", "err": last_err, "final_url": target_url}

    def _home_list(self):
        box = []

        def _run():
            try:
                res = self._fetch(self.siteUrl + u"/")
                if res.get("code") == 200:
                    cards = self._parse_cards(res.get("text", u""))
                    seen = set()
                    out = []
                    for c in cards:
                        if c.get("vod_id") in seen:
                            continue
                        seen.add(c.get("vod_id"))
                        out.append(c)
                    box.append(out)
            except Exception:
                pass
        try:
            t = threading.Thread(target=_run)
            try:
                t.setDaemon(True)
            except Exception:
                pass
            t.start()
            t.join(8)
        except Exception:
            _run()
        return box[0] if box else []

    def _decode_pic(self, src):
        if not src:
            return ""
        src = _html_unescape(_txt(src).strip())
        if src.startswith(u"/pic.php?"):
            try:
                qs = _parse_qs(_urlparse(src).query)
                vals = qs.get("u") or []
                if vals:
                    return _txt(vals[0])
            except Exception:
                pass
            return ""
        if src.startswith(u"//"):
            return u"https:" + src
        if src.startswith(u"/"):
            return self.siteUrl + src
        return src

    def _img_url(self, src):
        if not src:
            return ""
        src = _txt(src)
        port = 0
        try:
            port = _img_ensure()
        except Exception:
            port = 0
        if port:
            return "http://127.0.0.1:%d/pic?u=%s" % (port, _q(src))
        try:
            host = _urlparse(src).netloc
        except Exception:
            host = ""
        if "wsyzy.org" in host:
            rest = src.split("://", 1)[1] if "://" in src else src
            return "https://images.weserv.nl/?url=" + _q(rest)
        return src

    def _parse_cards(self, page_html):
        cards = []
        page_html = page_html or u""
        pat = re.compile(u'<a class="card" href="/detail/(\\d+)\\.html">')
        ms = list(pat.finditer(page_html))
        for idx, m in enumerate(ms):
            vid = m.group(1)
            end = ms[idx + 1].start() if idx + 1 < len(ms) else len(page_html)
            chunk = page_html[m.end():end]
            im = re.search(u'<img[^>]+src="([^"]+)"', chunk)
            if not im:
                continue
            pic = self._img_url(self._decode_pic(im.group(1)))
            nm = re.search(u'<div class="nm">(.*?)</div>', chunk, re.S)
            rm = re.search(u'<div class="rm">(.*?)</div>', chunk, re.S)
            st = re.search(u'<b>([^<]*)</b>', chunk)
            name = _html_unescape(re.sub(u"<[^>]+>", u"", nm.group(1))).strip() if nm else u""
            rm_text = _html_unescape(re.sub(u"<[^>]+>", u"", rm.group(1))).strip() if rm else u""
            status = _html_unescape(st.group(1)).strip() if st else u""
            meta = rm_text
            if status:
                meta = (rm_text + u" · " + status) if rm_text else status
            cards.append({
                "vod_id": "vod/" + vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": meta,
                "style": dict(self.card_style),
            })
        return cards

    def _pagecount(self, page_html, tid, page, cards):
        try:
            m = re.search(u"共\\s*<span[^>]*>([\\d,]+)</span>\\s*页", page_html or u"")
            if m:
                n = int(m.group(1).replace(u",", u""))
                if n >= page:
                    return n
        except Exception:
            pass
        try:
            if tid == "latest":
                nums = [int(x) for x in re.findall(u"\\?pg=(\\d+)", page_html or u"")]
            else:
                nums = [int(x) for x in re.findall(u"/list/%s-(\\d+)\\.html" % re.escape(_txt(tid)), page_html or u"")]
            if nums:
                n = max(nums)
                if n >= page:
                    return n
        except Exception:
            pass
        if len(cards) >= 21:
            return page + 1
        return page if cards else 1

    def _extract_vod(self, page_html):
        if not page_html:
            return None
        i = page_html.find(u"const VOD = ")
        if i < 0:
            return None
        j = page_html.find(u"{", i)
        if j < 0:
            return None
        depth = 0
        k = j
        n = len(page_html)
        while k < n:
            c = page_html[k]
            if c == u"{":
                depth += 1
            elif c == u"}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(page_html[j:k + 1])
                    except Exception:
                        return None
            elif c == u'"':
                k += 1
                while k < n and page_html[k] != u'"':
                    if page_html[k] == u"\\":
                        k += 1
                    k += 1
            k += 1
        return None

    def _is_media_line(self, line):
        eps = line.get("eps") or []
        if not eps:
            return False
        u = _txt(eps[0].get("u") or "")
        if u"player.html" in u or u"tpvod.com" in u:
            return False
        return True

    def _primary_line_index(self, lines):
        best = 0
        best_n = -1
        for idx, line in enumerate(lines or []):
            cnt = len(line.get("eps") or [])
            if cnt > best_n:
                best_n = cnt
                best = idx
        return best

    def _clean_ep_name(self, name):
        name = _txt(name).strip()
        name = name.replace(u"$", u"").replace(u"#", u"").strip()
        return name if name else u"正片"

    def _line_episodes(self, vid, line_idx, line):
        eps = line.get("eps") or []
        out = []
        single = len(eps) <= 1
        for pos, ep in enumerate(eps):
            if single:
                ep_name = self._clean_ep_name(ep.get("t"))
            else:
                ep_name = u"第%d集" % (pos + 1)
            out.append("%s$play:%s:%d:%d" % (ep_name, vid, line_idx, pos + 1))
        return "#".join(out)

    def _vod_play_url(self, vid, vod):
        lines = vod.get("lines") or []
        if not lines:
            return [], []
        indexed = [(i, ln) for i, ln in enumerate(lines) if self._is_media_line(ln)]
        if not indexed:
            indexed = [(i, ln) for i, ln in enumerate(lines) if (ln.get("eps") or [])]
        if not indexed:
            return [], []
        media = [ln for _, ln in indexed]
        primary_pos = self._primary_line_index(media)
        order = [primary_pos] + [p for p in range(len(indexed)) if p != primary_pos]
        play_from = []
        play_url = []
        for pos, p in enumerate(order):
            oi, line = indexed[p]
            if pos == 0:
                play_from.append(u"咸鱼专线")
            else:
                play_from.append(u"线路%d" % (pos + 1))
            play_url.append(self._line_episodes(vid, oi, line))
        return play_from, play_url

    def _tag_list(self, text):
        out = []
        for part in re.split(u"[,，、/｜|]", _txt(text)):
            name = part.strip().replace(u'"', u"")
            if name:
                out.append(u"[a=cr:{\"name\":\"%s\"}/]%s[/a]" % (name, name))
        return out

    def _related_episodes(self, detail_html):
        rel = []
        if not detail_html:
            return rel
        pat = re.compile(u'<a class="relcard" href="/detail/(\\d+)\\.html"[^>]*>')
        ms = list(pat.finditer(detail_html))
        seen = set()
        for idx, m in enumerate(ms):
            rid = m.group(1)
            end = ms[idx + 1].start() if idx + 1 < len(ms) else len(detail_html)
            chunk = detail_html[m.end():end]
            tm = re.search(u'<div class="t">(.*?)</div>', chunk, re.S)
            if not tm:
                continue
            title = _html_unescape(re.sub(u"<[^>]+>", u"", tm.group(1))).strip()
            if not rid or rid in seen or not title:
                continue
            seen.add(rid)
            title = self._clean_ep_name(title)
            url = "%s/detail/%s-1-0.html" % (self.siteUrl, rid)
            rel.append("%s$%s@@@%s" % (title, url, title))
        return rel

    def homeContent(self, filter):
        result = {
            "class": [{"type_id": tid, "type_name": name} for tid, name in self.classes],
            "filters": {},
            "list": [],
        }
        try:
            result["list"] = self._home_list()
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = _txt(tid).strip()
        if tid == "latest":
            url = "%s/?pg=%d" % (self.siteUrl, page)
        elif page == 1:
            url = "%s/list/%s.html" % (self.siteUrl, tid)
        else:
            url = "%s/list/%s-%d.html" % (self.siteUrl, tid, page)
        res = self._fetch(url)
        text = res.get("text", u"") if res.get("code") == 200 else u""
        cards = self._parse_cards(text) if text else []
        pagecount = self._pagecount(text, tid, page, cards)
        total = (page - 1) * 21 + len(cards)
        return {"list": cards, "page": int(page), "pagecount": int(pagecount), "limit": 21, "total": int(total)}

    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = _txt(raw_id).replace(u"vod/", u"").strip()
        detail_url = "%s/detail/%s.html" % (self.siteUrl, vid)
        dres = self._fetch(detail_url)
        dhtml = dres.get("text", u"") if dres.get("code") == 200 else u""
        pres = self._fetch("%s/detail/%s-1-0.html" % (self.siteUrl, vid), referer=detail_url)
        if pres.get("code") != 200:
            pres = self._fetch("%s/detail/%s-1-0.html" % (self.siteUrl, vid), referer=detail_url)
        vod = self._extract_vod(pres.get("text", u"")) if pres.get("code") == 200 else None
        name = u""
        pic = u""
        remarks = u""
        desc = u""
        actor = u""
        director = u""
        type_name = u""
        year = u""
        area = u""
        cls = u""
        if vod:
            name = _txt(vod.get("name") or "")
            pic = _txt(vod.get("pic") or "")
            remarks = _txt(vod.get("remarks") or "")
            desc = _txt(vod.get("content") or "")
            actor = _txt(vod.get("actor") or "")
            director = _txt(vod.get("director") or "")
            type_name = _txt(vod.get("type_name") or "")
            year = _txt(vod.get("year") or "")
            area = _txt(vod.get("area") or "")
            cls = _txt(vod.get("class") or "")
        else:
            m = re.search(u"<h1[^>]*>(.*?)</h1>", dhtml, re.S)
            if m:
                name = _html_unescape(re.sub(u"<[^>]+>", u"", m.group(1))).strip()
            m = re.search(u'<img[^>]+src="([^"]+)"', dhtml)
            if m:
                pic = self._decode_pic(m.group(1))
            m = re.search(u'<meta name="description" content="([^"]*)"', dhtml)
            if m:
                full = _html_unescape(m.group(1))
                if u"剧情简介：" in full:
                    desc = full.split(u"剧情简介：", 1)[1].strip()
        if not pic:
            m = re.search(u'<img[^>]+src="([^"]+)"', dhtml)
            if m:
                pic = self._decode_pic(m.group(1))
        pic = self._img_url(pic)
        desc = _html_unescape(re.sub(u"<[^>]+>", u"", desc)).strip()
        actor_tags = self._tag_list(actor)
        vod_actor = u" ".join(actor_tags)
        tag_names = []
        for t in self._tag_list(type_name) + self._tag_list(cls):
            if t not in tag_names:
                tag_names.append(t)
        tag_text = u" ".join(tag_names)
        if desc:
            vod_content = desc
            if tag_text:
                vod_content = vod_content + u"\n" + tag_text
        else:
            parts = []
            if tag_text:
                parts.append(tag_text)
            parts.append(u"标题：%s" % name)
            if type_name:
                parts.append(u"分类：%s" % type_name)
            if year:
                parts.append(u"年份：%s" % year)
            if area:
                parts.append(u"地区：%s" % area)
            parts.append(u"编号：%s" % vid)
            vod_content = u"\n".join(parts)
        if vod:
            play_from, play_url = self._vod_play_url(vid, vod)
        else:
            play_from = []
            eps = []
            for m in re.finditer(u"/detail/%s-(\\d+)-0\\.html" % re.escape(vid), dhtml):
                ep_no = int(m.group(1))
                eps.append(u"第%d集$play:%s:0:%d" % (ep_no, vid, ep_no))
            seen_ep = set()
            uniq = []
            for e in eps:
                if e not in seen_ep:
                    seen_ep.add(e)
                    uniq.append(e)
            if uniq:
                play_from = [u"咸鱼专线"]
                play_url = ["#".join(uniq)]
            else:
                play_url = []
        related = self._related_episodes(dhtml)
        if related:
            play_from = play_from + [u"相关推荐"]
            play_url = play_url + ["#".join(related)]
        vod_item = {
            "vod_id": "vod/" + vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_actor": vod_actor,
            "vod_director": director,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": remarks,
            "vod_content": vod_content,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod_item]}

    def _resolve_play_page(self, play_url):
        res = self._fetch(play_url)
        if res.get("code") != 200:
            return ""
        vod = self._extract_vod(res.get("text", u""))
        if not vod:
            return ""
        lines = vod.get("lines") or []
        if not lines:
            return ""
        best = None
        best_n = -1
        for line in lines:
            eps = line.get("eps") or []
            if not eps or not self._is_media_line(line):
                continue
            if len(eps) > best_n:
                best_n = len(eps)
                best = eps
        if best is None:
            for line in lines:
                eps = line.get("eps") or []
                if eps:
                    best = eps
                    break
        if not best:
            return ""
        return _txt(best[0].get("u") or "")

    def _media_ok(self, url, referer=""):
        if not url:
            return False, ""
        url = _txt(url)
        headers = {
            "User-Agent": _txt(self._ua),
            "Referer": referer if referer else (self.siteUrl + u"/"),
            "Range": "bytes=0-511",
        }
        for attempt in range(2):
            try:
                req = _Request(url, headers=headers)
                resp = self.opener.open(req, timeout=8)
                try:
                    code = resp.getcode()
                    final_url = resp.geturl()
                    try:
                        ctype = resp.headers.get("Content-Type", "")
                    except Exception:
                        ctype = ""
                    data = resp.read(512)
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if code not in (200, 206):
                    return False, ""
                if data[:7] == b"#EXTM3U":
                    return True, final_url
                if len(data) >= 8 and data[4:8] == b"ftyp":
                    return True, final_url
                low = _txt(ctype).lower()
                if ("mpegurl" in low) or ("mp2t" in low) or low.startswith("video/"):
                    return True, final_url
                return False, ""
            except _HTTPError:
                return False, ""
            except Exception:
                if attempt == 0:
                    continue
                return False, ""
        return False, ""

    def playerContent(self, flag, id, vipFlags):
        raw = _txt(id).strip()
        url = ""
        play_page = ""
        referer = ""
        if u"@@@" in raw:
            play_url = raw.split(u"@@@", 1)[0].strip()
            play_page = play_url
            if play_url.endswith(u"-1-0.html"):
                referer = play_url[:-len(u"-1-0.html")] + u".html"
            url = self._resolve_play_page(play_url)
        elif raw.startswith(u"play:"):
            parts = raw.split(u":")
            if len(parts) == 4:
                vid = parts[1]
                try:
                    line_idx = int(parts[2])
                    ep_no = int(parts[3])
                except Exception:
                    line_idx = 0
                    ep_no = 1
                play_url = "%s/detail/%s-%d-%d.html" % (self.siteUrl, vid, ep_no, line_idx)
                play_page = play_url
                referer = "%s/detail/%s.html" % (self.siteUrl, vid)
                res = self._fetch(play_url, referer=referer)
                if res.get("code") == 200:
                    vod = self._extract_vod(res.get("text", u""))
                    if vod:
                        lines = vod.get("lines") or []
                        if 0 <= line_idx < len(lines):
                            eps = lines[line_idx].get("eps") or []
                            if 0 < ep_no <= len(eps):
                                url = _txt(eps[ep_no - 1].get("u") or "")
        elif raw.startswith(u"http"):
            if u"/detail/" in raw:
                play_page = raw
                url = self._resolve_play_page(raw)
            else:
                url = raw
        else:
            url = raw
        if url:
            ok, final = self._media_ok(url, referer=referer)
            if ok:
                return {
                    "parse": 0,
                    "jx": 0,
                    "url": final,
                    "header": {"User-Agent": _txt(self._ua), "Referer": referer if referer else (self.siteUrl + u"/")},
                }
        return {
            "parse": 1,
            "jx": 0,
            "url": play_page if play_page else url,
            "header": {"User-Agent": _txt(self._ua), "Referer": self.siteUrl + u"/"},
        }

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page != 1:
            return {"list": [], "page": int(page), "pagecount": 1, "limit": 21, "total": 0}
        url = "%s/?wd=%s" % (self.siteUrl, _q(key))
        res = self._fetch(url)
        cards = self._parse_cards(res.get("text", u"")) if res.get("code") == 200 else []
        return {"list": cards, "page": 1, "pagecount": 1, "limit": 21, "total": len(cards)}

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        try:
            do = ""
            url = ""
            if isinstance(params, dict):
                do = _txt(params.get("do") or params.get("type") or "")
                url = _txt(params.get("url") or "")
            else:
                raw = _txt(params)
                q = _urlparse(raw).query if u"?" in raw else raw
                if u"url=" in q:
                    head, url = q.split(u"url=", 1)
                    url = _unquote(url)
                    try:
                        d = _parse_qs(head)
                        do = _txt((d.get("do") or d.get("type") or [u""])[0])
                    except Exception:
                        do = ""
                else:
                    try:
                        d = _parse_qs(q)
                        do = _txt((d.get("do") or d.get("type") or [u""])[0])
                        url = _txt((d.get("url") or [u""])[0])
                    except Exception:
                        pass
            if do == "img" and url:
                mime, data = _img_fetch(url)
                if mime and data:
                    return [200, mime, data]
                return [404, "text/plain; charset=utf-8", "image not found"]
        except Exception:
            pass
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]
