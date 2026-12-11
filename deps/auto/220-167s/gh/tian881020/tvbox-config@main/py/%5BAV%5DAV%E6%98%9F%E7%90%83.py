# AV星球 FongMi 爬虫 v1.1.0（Rocky，2026-12-04）
import gzip
import json
import re
import zlib
from urllib.parse import quote

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        pass


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
TIMEOUT_MS = 8000
DEFAULT_HOST = "https://xqxq27.cc"
CLEAN_WORKER = "https://clean.5568999.cc.cd/clean"
SITE_NAME = "AV星球"
BRAND = "影视"
ACTOR = "TG群: @channel"
DIRECTOR = "影视"
LINE_NAME = "默认线路"
RELATED_LINE = "相关推荐"
HOT_LINE = "热门推荐"
PAGE_SIZE = 32
PIC_RATIO = 1.78
MSG_NOT_FOUND = "未找到该影片"
MSG_NETWORK = "网络请求失败，请稍后重试"
MSG_BAD_PLAY = "播放地址无效"

CLASSES = [
    ("66", "学生萝莉"),
    ("44", "日本av"),
    ("62", "口交自慰"),
    ("63", "群交多P"),
    ("67", "强奸迷奸"),
    ("68", "丝袜制服"),
    ("46", "国产AV"),
    ("45", "乱伦系列"),
    ("65", "素人特摄"),
    ("47", "探花约炮"),
    ("61", "日韩精选"),
    ("64", "VR专区"),
    ("48", "主播大秀"),
    ("70", "反差母狗"),
    ("50", "国产传媒"),
    ("49", "网曝吃瓜"),
    ("71", "异域风情"),
    ("53", "中文字幕"),
    ("51", "偷拍偷窥"),
    ("55", "色情动漫"),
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

CARD_RE = re.compile(r'<a class="poster[^"]*" href="(/index\.php/vod/play/id/(\d+)\.html)" data-url="([^"]+)">\s*<img[^>]+data-src="([^"]+)"[^>]*alt="([^"]*)"')
CARD_RE2 = re.compile(r'href="(/index\.php/vod/play/id/(\d+)\.html)"[^>]*data-url="([^"]+)"[\s\S]*?data-src="([^"]+)"[^>]*alt="([^"]*)"')
DURATION_RE = re.compile(r'<span class="text-sm">([^<]+)</span>')
H1_RE = re.compile(r"<h1[^>]*>([^<]+)</h1>")
OG_IMAGE_RE = re.compile(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"')
LET_POSTER_RE = re.compile(r"let poster = '([^']+)'")
CONST_SOURCE_RE = re.compile(r"const source = '([^']+)'")
M3U8_RE = re.compile(r"(https?://[^\s\"']+\.m3u8[^\s\"']*)")
MEDIA_EXT_RE = re.compile(r"\.(m3u8|mp4|flv|ts)(\?|$)", re.I)
M3U8_WASH_RE = re.compile(r"\.m3u8(\?|$)", re.I)
REL_ANCHOR_RE = re.compile(r'<a class="poster[^"]*" href="/index\.php/vod/play/id/(\d+)\.html" data-url="[^"]*">\s*<img[^>]+?(?:data-src|src)="[^"]+"[^>]*alt="([^"]*)"')
HOT_ANCHOR_RE = re.compile(r'<a class="w-1/2 flex-shrink-0 mr-1" href="/index\.php/vod/play/id/(\d+)\.html">[\s\S]*?<img[^>]+?alt="([^"]*)"')
NUM_ENTITY_RE = re.compile(r"&#(\d+);")
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def format_remarks(meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (BRAND, clean_meta)
    return BRAND


def _num_entity(m):
    try:
        return chr(int(m.group(1), 10))
    except Exception:
        return m.group(0)


def unescape_html(s):
    s = str(s or "")
    s = s.replace("&amp;", "&")
    s = s.replace("&lt;", "<")
    s = s.replace("&gt;", ">")
    s = s.replace("&quot;", '"')
    s = re.sub(r"&#0?39;", "'", s)
    s = s.replace("&nbsp;", " ")
    s = NUM_ENTITY_RE.sub(_num_entity, s)
    return s


def strip_tags(s):
    return TAG_RE.sub("", str(s or ""))


def clean_text_value(s):
    return WS_RE.sub(" ", unescape_html(strip_tags(str(s or "")))).strip()


def clean_ep_name(name):
    s = str(name or "")
    s = s.replace("$", "")
    s = s.replace("#", "")
    s = s.strip()
    return s if s else "正片"


def _empty_result():
    return {
        "code": 0,
        "text": "",
        "err": "",
        "kind": "network",
    }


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
        ext = extend
        if isinstance(ext, str) and ext.strip():
            try:
                parsed = json.loads(ext)
                if isinstance(parsed, dict):
                    ext = parsed
            except Exception:
                pass
        if isinstance(ext, dict):
            custom = str(ext.get("host") or "").strip()
        elif isinstance(ext, str):
            custom = ext.strip()
        if custom.startswith("http"):
            self.host = custom.rstrip("/")
        self.siteUrl = self.host
        return None

    def destroy(self):
        self.options = {}
        self._page_cache = {}
        return None

    def _fetch_cached(self, target, referer=""):
        key = str(target)
        cached = self._page_cache.get(key)
        if cached is not None:
            return cached
        res = self._fetch(target, referer)
        if res["code"] == 200 and res["text"]:
            self._page_cache[key] = res
        return res

    def isVideoFormat(self, url):
        low = str(url or "").lower()
        for suffix in VIDEO_SUFFIXES:
            if suffix in low:
                return True
        return False

    def manualVideoCheck(self):
        return False

    def _abs_url(self, u):
        u = str(u or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        if u.startswith("http"):
            return u
        return self.host + "/" + u

    def _fetch(self, target, referer=""):
        if not target:
            return _empty_result()
        url = str(target)
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = self.host + url
        elif not url.startswith("http"):
            url = self.host + "/" + url
        headers = {
            "User-Agent": UA,
            "Referer": referer or (self.host + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        last_err = ""
        for attempt in range(2):
            try:
                resp = self.net.req(
                    url,
                    {
                        "headers": headers,
                        "timeout": TIMEOUT_MS,
                        "buffer": 3,
                    },
                )
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                result = _empty_result()
                result["err"] = last_err
                return result
            if not isinstance(resp, dict):
                last_err = "net.req 回传格式异常"
                if attempt == 0:
                    continue
                result = _empty_result()
                result["err"] = last_err
                return result
            err_text = resp.get("error") or ""
            if err_text:
                last_err = str(err_text)
                if attempt == 0:
                    continue
                result = _empty_result()
                result["err"] = last_err
                return result
            code = resp.get("code") or 0
            if code in RETRY_CODES and attempt == 0:
                last_err = "HTTP %s" % code
                continue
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
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("latin1", errors="ignore")
            err = ""
            kind = ""
            if code != 200:
                err = "HTTP %s" % code
                kind = "http"
            return {
                "code": code,
                "text": text,
                "err": err,
                "kind": kind,
            }
        result = _empty_result()
        result["err"] = last_err
        return result

    def _collect_cards(self, h, pattern):
        items = []
        seen = set()
        for m in pattern.finditer(h or ""):
            href = m.group(1)
            vid = m.group(2)
            pic = m.group(4)
            title = m.group(5)
            if vid in seen:
                continue
            seen.add(vid)
            duration = ""
            block_m = re.search(re.escape(href) + r'"[^>]*>[\s\S]*?</a>', h)
            if block_m:
                dm = DURATION_RE.search(block_m.group(0))
                if dm:
                    duration = dm.group(1).strip()
            name = clean_text_value(title) or ("视频 " + vid)
            items.append(
                {
                    "vod_id": vid,
                    "vod_name": name,
                    "vod_pic": self._abs_url(pic),
                    "vod_remarks": format_remarks(duration if duration else "高清"),
                    "style": {
                        "type": "rect",
                        "ratio": PIC_RATIO,
                    },
                }
            )
        return items

    def _parse_cards(self, h):
        items = self._collect_cards(h, CARD_RE)
        if not items:
            items = self._collect_cards(h, CARD_RE2)
        return items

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
        if page < 1:
            page = 1
        return page

    def homeContent(self, filter):
        classes = []
        for cid, cname in CLASSES:
            classes.append(
                {
                    "type_id": cid,
                    "type_name": cname,
                }
            )
        return {
            "class": classes,
        }

    def homeVideoContent(self):
        res = self._fetch("/index.php/vod/type/id/66.html")
        return {
            "list": self._parse_cards(res["text"]),
        }

    def categoryContent(self, tid, pg, filter, extend):
        page = self._to_page(pg)
        tid = str(tid or "66").strip() or "66"
        if page > 1:
            url = self.host + "/index.php/vod/type.html?id=" + tid + "&page=" + str(page)
        else:
            url = self.host + "/index.php/vod/type/id/" + tid + ".html"
        res = self._fetch(url)
        return self._page_form(self._parse_cards(res["text"]), page)

    def searchContent(self, key, quick, pg="1"):
        page = self._to_page(pg)
        keyword = str(key or "").strip()
        if not keyword:
            return self._page_form([], page)
        url = "/index.php/vod/search.html?wd=" + quote(keyword, safe="") + "&page=" + str(page)
        res = self._fetch(url)
        return self._page_form(self._parse_cards(res["text"]), page)

    def _extract_play_url(self, h, vid):
        play_url = ""
        src_m = CONST_SOURCE_RE.search(h or "")
        if src_m:
            play_url = src_m.group(1)
        if not play_url:
            dm = re.search(r'href="/index\.php/vod/play/id/' + re.escape(str(vid)) + r'\.html"[^>]*data-url="([^"]+)"', h or "")
            if dm:
                du = dm.group(1)
                play_url = "$".join(du.split("$")[1:]) if "$" in du else du
        if not play_url:
            mm = M3U8_RE.search(h or "")
            if mm:
                play_url = mm.group(1)
        return self._abs_url(play_url) if play_url else ""

    def _parse_related(self, h, self_vid):
        items = []
        seen = set()
        for m in REL_ANCHOR_RE.finditer(h or ""):
            vid = m.group(1)
            if vid == str(self_vid) or vid in seen:
                continue
            seen.add(vid)
            title = clean_text_value(m.group(2)) or ("视频 " + vid)
            items.append((vid, title))
        return items

    def _parse_hot(self, h, self_vid):
        items = []
        seen = set()
        for m in HOT_ANCHOR_RE.finditer(h or ""):
            vid = m.group(1)
            if vid == str(self_vid) or vid in seen:
                continue
            seen.add(vid)
            title = clean_text_value(m.group(2)) or ("视频 " + vid)
            items.append((vid, title))
        return items

    def _brand_block(self):
        lines = [
            "影视官方交流群：@channel",
            "当前主站：" + self.host,
            "━" * 28,
            "━" * 7,
        ]
        return "\n".join(lines)

    def _summary(self, title, vid, related_titles):
        parts = [self._brand_block()]
        parts.append("标题：" + title)
        parts.append("分类：")
        parts.append("片源：" + LINE_NAME)
        parts.append("编号：" + str(vid))
        if related_titles:
            parts.append("相关推荐：" + "、".join(related_titles[:6]))
        return "\n".join(parts)

    def _detail(self, video_id):
        raw = str(video_id or "")
        vid = raw.strip()
        if not vid:
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        play_page = self.host + "/index.php/vod/play/id/" + vid + ".html"
        res = self._fetch_cached(play_page)
        if res["kind"] == "network":
            self.net.sleep(800)
            res = self._fetch_cached(play_page)
        if res["kind"] == "network":
            return {
                "list": [],
                "msg": MSG_NETWORK,
            }
        h = res["text"]
        if res["code"] != 200:
            if res["code"] == 404 or "System Error" in h:
                return {
                    "list": [],
                    "msg": MSG_NOT_FOUND,
                }
            return {
                "list": [],
                "msg": MSG_NETWORK,
            }
        if not h:
            return {
                "list": [],
                "msg": MSG_NETWORK,
            }
        title = ""
        h1 = H1_RE.search(h)
        if h1:
            title = clean_text_value(h1.group(1))
        pic = ""
        og = OG_IMAGE_RE.search(h)
        if og:
            pic = og.group(1)
        if not pic:
            lp = LET_POSTER_RE.search(h)
            if lp:
                pic = lp.group(1)
        poster = self._abs_url(pic) if pic else ""
        play_url = self._extract_play_url(h, vid)
        if not title and not play_url and not poster:
            return {
                "list": [],
                "msg": MSG_NOT_FOUND,
            }
        if not title:
            title = vid
        if play_url:
            ep_ref = {
                "playUrl": play_url,
            }
        else:
            ep_ref = {
                "pageUrl": play_page,
            }
        related = self._parse_related(h, vid)
        hot = self._parse_hot(h, vid)
        from_names = [LINE_NAME]
        url_groups = ["正片$" + json.dumps(ep_ref, ensure_ascii=False)]
        if related:
            from_names.append(RELATED_LINE)
            eps = []
            for rvid, rtitle in related:
                eps.append(clean_ep_name(rtitle) + "$rel:" + rvid)
            url_groups.append("#".join(eps))
        if hot:
            from_names.append(HOT_LINE)
            eps = []
            for hvid, htitle in hot:
                eps.append(clean_ep_name(htitle) + "$rel:" + hvid)
            url_groups.append("#".join(eps))
        related_titles = []
        for _rvid, rtitle in related:
            related_titles.append(rtitle)
        vod = {
            "vod_id": raw,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_actor": ACTOR,
            "vod_director": DIRECTOR,
            "vod_remarks": format_remarks("超清正片"),
            "vod_content": self._summary(title, vid, related_titles),
            "vod_play_from": "$$$".join(from_names),
            "vod_play_url": "$$$".join(url_groups),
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

    def _wash_url(self, url):
        if not M3U8_WASH_RE.search(url or ""):
            return url
        return CLEAN_WORKER + "?u=" + quote(url, safe="") + "&r=" + quote(self.host + "/", safe="")

    def _play_headers(self):
        return {
            "User-Agent": UA,
            "Referer": self.host + "/",
        }

    def _direct_result(self, url):
        result = {
            "parse": 0,
            "url": url,
            "header": self._play_headers(),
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

    def _probe_wash(self, washed):
        try:
            resp = self.net.req(
                washed,
                {
                    "headers": self._play_headers(),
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

    def _resolve_stream(self, play_url):
        direct = str(play_url or "")
        if M3U8_WASH_RE.search(direct):
            washed = self._wash_url(direct)
            if self._probe_wash(washed):
                return self._direct_result(washed)
        return self._direct_result(direct)

    def _resolve_page(self, page_url):
        if MEDIA_EXT_RE.search(page_url or ""):
            return self._resolve_stream(page_url)
        res = self._fetch(page_url)
        if res["kind"] == "network":
            return {
                "parse": 0,
                "msg": MSG_NETWORK,
            }
        h = res["text"]
        src_m = CONST_SOURCE_RE.search(h or "")
        if src_m:
            return self._resolve_stream(src_m.group(1))
        return {
            "parse": 1,
            "url": page_url,
            "header": self._play_headers(),
        }

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        pid = str(id or "")
        if pid.startswith("rel:"):
            rid = pid[4:].strip()
            if not rid:
                return {
                    "parse": 0,
                    "msg": MSG_BAD_PLAY,
                }
            page_url = self.host + "/index.php/vod/play/id/" + rid + ".html"
            res = self._fetch(page_url)
            if res["kind"] == "network":
                return {
                    "parse": 0,
                    "msg": MSG_NETWORK,
                }
            play_url = self._extract_play_url(res["text"], rid) if res["text"] else ""
            if play_url:
                return self._resolve_stream(play_url)
            return {
                "parse": 1,
                "url": page_url,
                "header": self._play_headers(),
            }
        ref = {}
        try:
            parsed = json.loads(pid)
            if isinstance(parsed, dict):
                ref = parsed
        except Exception:
            ref = {}
        play_url = str(ref.get("playUrl") or "")
        if play_url:
            return self._resolve_stream(play_url)
        page_url = str(ref.get("pageUrl") or "")
        if page_url:
            return self._resolve_page(page_url)
        return {
            "parse": 0,
            "msg": MSG_BAD_PLAY,
        }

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

