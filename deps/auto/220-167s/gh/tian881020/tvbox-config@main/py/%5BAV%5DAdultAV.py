# AdultAV FongMi 爬虫 v1.1.0（Rocky，2026-12-04）
import base64
import gzip
import json
import re
import zlib
from urllib.parse import quote, unquote

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        pass


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
TIMEOUT_MS = 8000
DEFAULT_HOST = "https://www.adultporna-av107.com"
SITE_NAME = "AdultAV"
PAGE_SIZE = 50
CARD_RATIO = 0.56
BRAND = "影视"
VOD_ACTOR = "TG群: @channel"
VOD_DIRECTOR = "影视"
LINE_NAME = "默认线路"
WASH_HOST = base64.b64decode("Y2xlYW4uNTU2ODk5OS5jYy5jZA==").decode("ascii")
MSG_NOT_FOUND = "未找到该影片"
MSG_NETWORK = "网络请求失败，请稍后重试"
MSG_BAD_PLAY = "播放地址无效"

CLASSES = [
    ("每日最新", "/topic/"),
    ("国产视频", "/t/163/"),
    ("网曝黑料", "/t/232/"),
    ("主播大秀", "/t/236/"),
    ("AV解说", "/t/233/"),
    ("国产自拍", "/t/48/"),
    ("抖阴视频", "/t/231/"),
    ("空姐模特", "/t/67/"),
    ("91制片厂", "/t/131/"),
    ("糖心VLOG", "/t/128/"),
]

VIDEO_SUFFIXES = [
    ".m3u8",
    ".mp4",
    ".flv",
    ".mkv",
    ".avi",
    ".ts",
    ".mpd",
]

RETRY_CODES = [
    451,
    403,
    429,
]

CARD_RE = re.compile(r"""<a\s+href=["']/voddetail/(\d+)/?["']\s+title=["']([^"']*)["']\s+class=["']img-box[^"']*["'][^>]*>([\s\S]*?)</a>""", re.I)
IMG_RE = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.I)
SMALL_RE = re.compile(r"""<small[^>]*>([\s\S]*?)</small>""", re.I)
H1_RE = re.compile(r"""<h1[^>]*>([\s\S]*?)</h1>""", re.I)
DETAIL_PIC_RE = re.compile(r"""detail-image-wrapper[^>]*>\s*<img[^>]+src=["']([^"']+)["']""", re.I)
CRUMB_RE = re.compile(r"""当前位置[\s\S]{0,600}?<a\s+href=["']/t/\d+/["'][^>]*>([^<]+)</a>""", re.I)
PLAYER_JSON_RE = re.compile(r"""player_aaaa\s*=\s*(\{[\s\S]*?\})\s*<""", re.I)
PLAYER_JSON_RE2 = re.compile(r"""player_aaaa\s*=\s*(\{[\s\S]*?\})""", re.I)
PLAYER_URL_RE = re.compile(r"""["']url["']\s*:\s*["']([^"']+)["']""")
MEDIA_SCAN_RE = re.compile(r"""https?://[^\s"'<>]+\.(?:m3u8|mp4)(?:\?[^\s"'<>]*)?""", re.I)
MEDIA_FULL_RE = re.compile(r"""\.(?:m3u8|mp4|flv|mkv|mov)(?:\?|$)""", re.I)
M3U8_RE = re.compile(r"""\.m3u8(?:\?|$)""", re.I)
NUM_ENTITY_RE = re.compile(r"""&#(\d+);""")


def _unescape_html(s):
    s = str(s or "")
    s = s.replace("&amp;", "&")
    s = s.replace("&lt;", "<")
    s = s.replace("&gt;", ">")
    s = s.replace("&quot;", '"')
    s = s.replace("&#39;", "'")
    s = s.replace("&#039;", "'")
    s = s.replace("&nbsp;", " ")

    def _num(m):
        try:
            return chr(int(m.group(1)))
        except Exception:
            return m.group(0)

    return NUM_ENTITY_RE.sub(_num, s)


def _clean_text(s):
    s = re.sub(r"<[^>]+>", " ", str(s or ""))
    s = _unescape_html(s)
    return re.sub(r"\s+", " ", s).strip()


def _origin_of(u):
    m = re.match(r"^(https?://[^/]+)", str(u or ""), re.I)
    return m.group(1) if m else ""


def format_remarks(meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (BRAND, clean_meta)
    return BRAND


def clean_ep_name(name):
    s = str(name or "")
    s = s.replace("$", "")
    s = s.replace("#", "")
    s = s.strip()
    return s if s else "正片"


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.host = DEFAULT_HOST
        self.siteUrl = DEFAULT_HOST
        self.options = {}
        self._page_cache = {}

    def init(self, extend=""):
        self.host = DEFAULT_HOST
        custom = ""
        if isinstance(extend, dict):
            custom = str(extend.get("host") or "").strip()
        elif extend:
            text = str(extend).strip()
            if text.startswith("{"):
                try:
                    data = json.loads(text)
                    if isinstance(data, dict):
                        custom = str(data.get("host") or "").strip()
                except Exception:
                    custom = ""
            elif text.startswith("http"):
                custom = text
        if custom.startswith("http"):
            self.host = custom.rstrip("/")
        self.siteUrl = self.host
        return None

    def destroy(self):
        self.options = {}
        self._page_cache = {}
        return None

    def isVideoFormat(self, url):
        low = str(url or "").lower()
        for suffix in VIDEO_SUFFIXES:
            if suffix in low:
                return True
        return False

    def manualVideoCheck(self):
        return False

    def _decode_body(self, resp):
        raw = resp.get("content") or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8", errors="ignore")
        headers_out = resp.get("headers") or {}
        enc = ""
        if isinstance(headers_out, dict):
            for key in headers_out:
                if str(key).lower() == "content-encoding":
                    value = headers_out[key]
                    if isinstance(value, list):
                        enc = ", ".join(str(v) for v in value)
                    else:
                        enc = str(value)
                    break
        enc = enc.lower()
        if raw[:2] == b"\x1f\x8b" or "gzip" in enc:
            try:
                raw = gzip.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, 31)
                except Exception:
                    pass
        elif "deflate" in enc:
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    pass
        try:
            return raw.decode("utf-8")
        except Exception:
            return raw.decode("latin1", errors="ignore")

    def _header_value(self, resp, name):
        headers_out = resp.get("headers") or {}
        if not isinstance(headers_out, dict):
            return ""
        for key in headers_out:
            if str(key).lower() == name.lower():
                value = headers_out[key]
                if isinstance(value, list):
                    return str(value[0]) if value else ""
                return str(value)
        return ""

    def _fetch(self, target, referer=""):
        full = str(target or "")
        if full.startswith("//"):
            full = "https:" + full
        elif full.startswith("/"):
            full = self.host + full
        headers = {
            "User-Agent": UA,
            "Referer": referer or (self.host + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        current = full
        for _hop in range(4):
            resp = None
            last_err = ""
            for attempt in range(2):
                try:
                    resp = self.net.req(
                        current,
                        {
                            "headers": headers,
                            "timeout": TIMEOUT_MS,
                            "buffer": 3,
                            "redirect": 0,
                        },
                    )
                except Exception as e:
                    last_err = str(e)
                    resp = None
                    if attempt == 0:
                        continue
                    break
                if not isinstance(resp, dict):
                    last_err = "net.req 回传格式异常"
                    resp = None
                    if attempt == 0:
                        continue
                    break
                err_text = resp.get("error") or ""
                if err_text:
                    last_err = str(err_text)
                    resp = None
                    if attempt == 0:
                        continue
                    break
                code_try = resp.get("code") or 0
                if code_try in RETRY_CODES and attempt == 0:
                    last_err = "HTTP %s" % code_try
                    resp = None
                    continue
                break
            if resp is None:
                return {
                    "code": 0,
                    "text": "",
                    "host": _origin_of(current) or self.host,
                    "err": last_err,
                    "kind": "network",
                }
            code = resp.get("code") or 0
            if code in (301, 302, 303, 307, 308):
                location = self._header_value(resp, "Location")
                if location:
                    if location.startswith("//"):
                        current = "https:" + location
                    elif location.startswith("/"):
                        current = (_origin_of(current) or self.host) + location
                    elif location.startswith("http"):
                        current = location
                    else:
                        current = (_origin_of(current) or self.host) + "/" + location
                    continue
            text = self._decode_body(resp)
            final_host = _origin_of(current) or self.host
            err = ""
            kind = ""
            if code != 200:
                err = "HTTP %s" % code
                kind = "http"
            return {
                "code": code,
                "text": text,
                "host": final_host,
                "err": err,
                "kind": kind,
            }
        return {
            "code": 0,
            "text": "",
            "host": _origin_of(current) or self.host,
            "err": "重定向过多",
            "kind": "network",
        }

    def _fetch_cached(self, target, referer=""):
        key = str(target)
        cached = self._page_cache.get(key)
        if cached is not None:
            return cached
        res = self._fetch(target, referer)
        if res["code"] == 200 and res["text"]:
            self._page_cache[key] = res
        return res

    def _abs_url(self, u, host):
        u = str(u or "").strip().replace("\\/", "/")
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http"):
            return u
        base = host or self.host
        if u.startswith("/"):
            return base + u
        return base + "/" + u

    def _is_media(self, u):
        return bool(MEDIA_FULL_RE.search(str(u or "")))

    def _first_media(self, html):
        m = MEDIA_SCAN_RE.search(str(html or "").replace("\\/", "/"))
        return m.group(0) if m else ""

    def _parse_list(self, html, host):
        items = []
        seen = set()
        for m in CARD_RE.finditer(str(html or "")):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            block = m.group(3)
            im = IMG_RE.search(block)
            sm = SMALL_RE.search(block)
            poster = self._abs_url(im.group(1), host) if im else ""
            title = _clean_text(m.group(2)) or vid
            meta = _clean_text(sm.group(1)) if sm else ""
            items.append(self._card(vid, title, poster, meta))
        return items

    def _card(self, vid, title, poster, meta):
        vod_id = vid
        if poster:
            vod_id = "%s@@%s" % (vid, quote(poster, safe=""))
        return {
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": poster,
            "vod_remarks": format_remarks(meta if meta else "高清"),
            "style": {
                "type": "rect",
                "ratio": CARD_RATIO,
            },
        }

    def _page_form(self, items, page):
        count = len(items)
        if count == 0:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        if count >= PAGE_SIZE:
            return {
                "list": items,
                "page": page,
                "pagecount": page + 1,
                "limit": PAGE_SIZE,
                "total": page * PAGE_SIZE + 1,
            }
        return {
            "list": items,
            "page": page,
            "pagecount": page,
            "limit": PAGE_SIZE,
            "total": (page - 1) * PAGE_SIZE + count,
        }

    def _to_page(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        return page if page >= 1 else 1

    def homeContent(self, filter):
        classes = []
        for name, tid in CLASSES:
            classes.append(
                {
                    "type_id": tid,
                    "type_name": name,
                }
            )
        return {
            "class": classes,
        }

    def homeVideoContent(self):
        res = self._fetch("/zzzz")
        items = self._parse_list(res["text"], res["host"])
        if not items:
            res = self._fetch("/topic/")
            items = self._parse_list(res["text"], res["host"])
        return {
            "list": items,
        }

    def _norm_tid(self, s):
        t = str(s or "")
        for _ in range(3):
            try:
                d = unquote(t)
            except Exception:
                break
            if d == t:
                break
            t = d
        return t

    def categoryContent(self, tid, pg, filter, extend):
        page = self._to_page(pg)
        t = self._norm_tid(tid or "/topic/")
        if not t.startswith("/"):
            t = "/t/" + t.strip("/") + "/"
        if t == "/topic/" and page > 1:
            return self._page_form([], page)
        path = t
        if page > 1:
            path = path.rstrip("/") + "/page/" + str(page) + "/"
        res = self._fetch(path)
        return self._page_form(self._parse_list(res["text"], res["host"]), page)

    def searchContent(self, key, quick, pg="1"):
        page = self._to_page(pg)
        kw = str(key or "").strip()
        if not kw:
            return self._page_form([], page)
        if page > 1:
            path = "/s/page/" + str(page) + "/?wd=" + quote(kw, safe="")
        else:
            path = "/s/?wd=" + quote(kw, safe="")
        res = self._fetch(path)
        return self._page_form(self._parse_list(res["text"], res["host"]), page)

    def _related_cards(self, html, self_vid):
        idx = str(html or "").find("info-xg-box")
        if idx < 0:
            return []
        start = str(html).rfind("<div", 0, idx)
        if start < 0:
            return []
        depth = 0
        seg = str(html)[start:]
        end = len(seg)
        for m in re.finditer(r"<div\b|</div>", seg):
            if m.group(0) == "</div>":
                depth -= 1
                if depth == 0:
                    end = m.end()
                    break
            else:
                depth += 1
        cards = self._parse_list(seg[:end], self.host)
        out = []
        for c in cards:
            cid = str(c.get("vod_id") or "").split("@@")[0]
            if cid and cid != self_vid:
                out.append(c)
        return out

    def _brand_block(self):
        return [
            "影视官方交流群：@channel",
            "当前主站：" + self.host,
            "━" * 28,
            "━" * 7,
        ]

    def _detail(self, video_id):
        raw = str(video_id or "")
        parts = raw.split("@@")
        vid = parts[0].strip().strip("/").split("/")[-1]
        ref_poster = unquote(parts[1]) if len(parts) > 1 else ""
        if not vid or not vid.isdigit():
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        res = self._fetch_cached("/voddetail/" + vid + "/")
        if res["kind"] == "network":
            self.net.sleep(800)
            res = self._fetch_cached("/voddetail/" + vid + "/")
        if res["kind"] == "network":
            return {
                "list": [],
                "msg": MSG_NETWORK,
            }
        if res["code"] == 404:
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        if res["code"] != 200:
            return {
                "list": [],
                "msg": MSG_NETWORK,
            }
        h = res["text"] or ""
        host = res["host"]
        if "404错误页面" in h:
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        name = ""
        hm = H1_RE.search(h)
        if hm:
            name = re.sub(r"-cd\d+$", "", _clean_text(hm.group(1)), flags=re.I)
        poster = ""
        pm = DETAIL_PIC_RE.search(h)
        if pm:
            poster = self._abs_url(pm.group(1), host)
        if not poster:
            poster = ref_poster
        if not name and not poster:
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        if not name:
            name = vid
        cat_name = ""
        cm = CRUMB_RE.search(h)
        if cm:
            cat_name = _clean_text(cm.group(1))
        ep_re = re.compile(
            r"""class=["']vod-episode-link[^"']*["'][^>]*href=["'](/v/"""
            + re.escape(vid)
            + r"""-(\d+)-(\d+)/?)["']""",
            re.I,
        )
        by_line = {}
        order = []
        for m in ep_re.finditer(h):
            sid = m.group(2)
            nid = m.group(3)
            if sid not in by_line:
                by_line[sid] = []
                order.append(sid)
            exists = False
            for e in by_line[sid]:
                if e[0] == nid:
                    exists = True
                    break
            if not exists:
                by_line[sid].append((nid, m.group(1)))
        if not order:
            by_line["1"] = [("1", "/v/" + vid + "/")]
            order = ["1"]
        play_from = []
        play_url = []
        for pos, sid in enumerate(order):
            eps = sorted(by_line[sid], key=lambda e: int(e[0]))
            multi = len(eps) > 1
            ep_strs = []
            for nid, path in eps:
                ep_name = ("第" + nid + "集") if multi else "正片"
                env = json.dumps(
                    {
                        "pageUrl": self._abs_url(path, host),
                    }
                )
                ep_strs.append("%s$%s" % (clean_ep_name(ep_name), env))
            if pos == 0:
                play_from.append(LINE_NAME)
            else:
                play_from.append(LINE_NAME + " " + sid)
            play_url.append("#".join(ep_strs))
        related = self._related_cards(h, vid)
        if related:
            rel_eps = []
            for c in related:
                rid = str(c.get("vod_id") or "").split("@@")[0]
                rname = clean_ep_name(str(c.get("vod_name") or rid))
                rel_eps.append("%s$rel:%s" % (rname, rid))
            play_from.append("相关推荐")
            play_url.append("#".join(rel_eps))
        content_lines = self._brand_block()
        content_lines.append("标题：" + name)
        content_lines.append("分类：" + cat_name)
        content_lines.append("片源：" + (play_from[0] if play_from else ""))
        content_lines.append("编号：" + vid)
        if related:
            titles = []
            for c in related[:6]:
                titles.append(str(c.get("vod_name") or ""))
            content_lines.append("相关推荐：" + "、".join(titles))
        vod = {
            "vod_id": raw,
            "vod_name": name,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_actor": VOD_ACTOR,
            "vod_director": VOD_DIRECTOR,
            "vod_remarks": format_remarks("超清正片"),
            "vod_content": "\n".join(content_lines),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {
            "list": [
                vod,
            ],
        }

    def detailContent(self, ids):
        if not ids:
            return {
                "list": [],
            }
        responses = self.net.map(
            list(ids),
            lambda video_id, index: self._detail(video_id),
            4,
        )
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg") or MSG_NOT_FOUND,
                }
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        result = dict(responses[0])
        result["list"] = merged
        return result

    def _play_headers(self, referer):
        return {
            "User-Agent": UA,
            "Referer": referer or (self.host + "/"),
        }

    def _clean_wrap(self, u, r):
        ref = r or ""
        if not ref:
            o = _origin_of(u)
            ref = (o + "/") if o else ""
        w = "https://" + WASH_HOST + "/clean?u=" + quote(u, safe="")
        if ref:
            w += "&r=" + quote(ref, safe="")
        return w

    def _direct_result(self, url, referer):
        result = {
            "parse": 0,
            "url": url,
            "header": self._play_headers(referer),
        }
        low = str(url or "").lower()
        has_suffix = False
        for suffix in VIDEO_SUFFIXES:
            if suffix in low:
                has_suffix = True
                break
        if not has_suffix:
            result["format"] = "hls"
        return result

    def _probe_wash(self, washed, referer):
        try:
            resp = self.net.req(
                washed,
                {
                    "headers": self._play_headers(referer),
                    "timeout": TIMEOUT_MS,
                },
            )
        except Exception:
            return False
        if not isinstance(resp, dict) or resp.get("error"):
            return False
        if (resp.get("code") or 0) != 200:
            return False
        content = resp.get("content") or ""
        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="ignore")
        return str(content).lstrip().startswith("#EXTM3U")

    def _resolve_stream(self, url, referer):
        direct = str(url or "")
        if M3U8_RE.search(direct):
            washed = self._clean_wrap(direct, referer)
            if self._probe_wash(washed, referer):
                return self._direct_result(washed, referer)
        return self._direct_result(direct, referer)

    def _resolve_page(self, page_url):
        if self._is_media(page_url):
            return self._resolve_stream(page_url, page_url)
        res = self._fetch(page_url, referer=page_url)
        if res["kind"] == "network":
            return {
                "parse": 0,
                "msg": MSG_NETWORK,
            }
        h = res["text"] or ""
        host = res["host"]
        play = ""
        m = PLAYER_JSON_RE.search(h) or PLAYER_JSON_RE2.search(h)
        if m:
            raw = m.group(1)
            try:
                data = json.loads(raw.replace("\\/", "/"))
                play = str(data.get("url") or "")
            except Exception:
                mm = PLAYER_URL_RE.search(raw)
                play = mm.group(1).replace("\\/", "/") if mm else ""
        if not play:
            play = self._first_media(h)
        if play and self._is_media(play):
            return self._resolve_stream(self._abs_url(play, host), page_url)
        return {
            "parse": 1,
            "url": page_url,
            "header": self._play_headers(page_url),
        }

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        pid = str(id or "")
        if pid.startswith("rel:"):
            rid = pid[4:].strip()
            detail = self._detail(rid)
            lst = detail.get("list") or []
            if not lst:
                return {
                    "parse": 0,
                    "msg": detail.get("msg") or MSG_NOT_FOUND,
                }
            vod = lst[0]
            urls = str(vod.get("vod_play_url") or "").split("$$$")
            first_eps = urls[0].split("#")[0] if urls and urls[0] else ""
            first_val = first_eps.split("$", 1)[1] if "$" in first_eps else ""
            if not first_val or first_val.startswith("rel:"):
                page = "%s/voddetail/%s/" % (self.host, rid)
                return {
                    "parse": 1,
                    "url": page,
                    "header": self._play_headers(page),
                }
            pid = first_val
        page_url = ""
        if pid.startswith("{"):
            try:
                data = json.loads(pid)
                page_url = str(data.get("pageUrl") or "")
            except Exception:
                page_url = ""
        elif pid.startswith("http"):
            page_url = pid
        if not page_url:
            return {
                "parse": 0,
                "msg": MSG_BAD_PLAY,
            }
        return self._resolve_page(page_url)

    def liveContent(self, url=""):
        return ""

    def action(self, action):
        return {
            "msg": "ok",
        }

    def proxy(self, params):
        return [
            404,
            "text/plain",
            b"Proxy not configured",
        ]

