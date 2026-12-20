# -*- coding: utf-8 -*-
"""片库（4k01.pianku.online）TVBox / 影视仓单文件 Python 源。

站点为苹果 CMS 模板：分类 /vodtype/<id>.html（第 2 页起 /vodtype/<id>-<page>.html），
详情 /voddetail/<id>.html，播放页 /vodplay/<id>-<sid>-<nid>.html，
搜索 /vodsearch/-------------.html?wd=<关键词>（翻页加 &page=N）。
播放页 player_aaaa 的 url 可能是自有 HLS，也可能是腾讯、优酷、奇异、B站等平台页；
只有实测确认的 m3u8/mp4 媒体地址才返回 parse=0，其余交给宿主网页嗅探。
"""
import html
import json
import re
import sys
import time
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import HTTPCookieProcessor, Request, build_opener

try:
    from base.spider import Spider as _Base
except ImportError:
    try:
        sys.path.append("..")
        from base.spider import Spider as _Base
    except ImportError:
        _Base = object

NAME = "片库"
HOST = "https://4k01.pianku.online"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
PAGE_SIZE = 30
CLASSES = [
    {"type_id": "20", "type_name": "电影"},
    {"type_id": "37", "type_name": "剧集"},
    {"type_id": "43", "type_name": "动漫"},
    {"type_id": "45", "type_name": "综艺"},
    {"type_id": "47", "type_name": "B站"},
    {"type_id": "21", "type_name": "动作片"},
    {"type_id": "22", "type_name": "喜剧片"},
    {"type_id": "23", "type_name": "爱情片"},
    {"type_id": "24", "type_name": "科幻片"},
    {"type_id": "25", "type_name": "恐怖片"},
    {"type_id": "26", "type_name": "剧情片"},
    {"type_id": "27", "type_name": "战争片"},
    {"type_id": "28", "type_name": "惊悚片"},
    {"type_id": "29", "type_name": "犯罪片"},
    {"type_id": "30", "type_name": "冒险篇"},
    {"type_id": "31", "type_name": "动画片"},
    {"type_id": "32", "type_name": "悬疑片"},
    {"type_id": "33", "type_name": "武侠片"},
    {"type_id": "34", "type_name": "奇幻片"},
    {"type_id": "35", "type_name": "纪录片"},
    {"type_id": "36", "type_name": "其他片"},
    {"type_id": "38", "type_name": "国产剧"},
    {"type_id": "39", "type_name": "港台剧"},
    {"type_id": "40", "type_name": "欧美剧"},
    {"type_id": "41", "type_name": "日韩剧"},
    {"type_id": "42", "type_name": "其他剧"},
    {"type_id": "44", "type_name": "动漫"},
    {"type_id": "46", "type_name": "综艺"},
    {"type_id": "48", "type_name": "番剧（B站）"},
    {"type_id": "49", "type_name": "国创（B站）"},
    {"type_id": "50", "type_name": "电影（B站）"},
    {"type_id": "51", "type_name": "电视剧（B站）"},
]
CLASS_IDS = {x["type_id"] for x in CLASSES}
DETAIL_RE = re.compile(r"/voddetail/(\d+)\.html", re.I)
PLAY_RE = re.compile(r"/vodplay/(\d+)-(\d+)-(\d+)\.html", re.I)
PLATFORM_RE = re.compile(
    r"腾讯|优酷|奇异|爱奇艺|B站|bilibili|芒果|搜狐|PPTV|咪咕|抖音|乐视|AcFun",
    re.I)
MEDIA_RE = re.compile(r"\.(?:m3u8|mp4|m4v)(?:\?|$)", re.I)
PAGE_CURRENT_RE = re.compile(
    r'<span[^>]+class="[^"]*page_current[^"]*"[^>]*>\s*(\d+)\s*<', re.I)
PAGE_TAIL_RE = re.compile(
    r'<a[^>]+href="([^"]+)"[^>]*title="尾页"', re.I)
PAGE_TAIL_RE2 = re.compile(
    r'<a[^>]+title="尾页"[^>]*href="([^"]+)"', re.I)
PAGE_NUM_RE = re.compile(r"-(\d+)(?:-*)\.html$")
CF_TITLE_RE = re.compile(
    r"<title>\s*just a moment|__cf_chl|cf-browser-verification|"
    r"checking your browser|verify you are human", re.I)


class _Node:
    def __init__(self, tag="", attrs=()):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []

    def text(self, exclude=()):
        excl = set(exclude or ())
        parts = []
        for child in self.children:
            if isinstance(child, _Node):
                if excl and set(child.attrs.get("class", "").split()) & excl:
                    continue
                parts.append(child.text(excl))
            else:
                parts.append(str(child))
        return re.sub(r"\s+", " ", " ".join(parts)).strip()

    def find(self, cls="", tag="", attr="", value=None):
        out = []
        for child in self.children:
            if not isinstance(child, _Node):
                continue
            classes = child.attrs.get("class", "").split()
            if ((not cls or cls in classes) and (not tag or child.tag == tag) and
                    (not attr or (attr in child.attrs and
                                  (value is None or child.attrs[attr] == value)))):
                out.append(child)
            out.extend(child.find(cls, tag, attr, value))
        return out

    def find_contains(self, token, tag=""):
        out = []
        for child in self.children:
            if not isinstance(child, _Node):
                continue
            if token.lower() in child.attrs.get("class", "").lower() and (not tag or child.tag == tag):
                out.append(child)
            out.extend(child.find_contains(token, tag))
        return out


class _DOM(HTMLParser):
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = _Node()
        self.stack = [self.root]
        self.feed(text or "")

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def _first(nodes):
    return nodes[0] if nodes else _Node()


def _int(value, default=1):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _config(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().startswith(("http://", "https://")):
        return {"host": value.strip()}
    try:
        obj = json.loads(value or "{}")
        return obj if isinstance(obj, dict) else {}
    except (TypeError, ValueError):
        return {}


def _safe(value):
    value = html.unescape(str(value or ""))
    return re.sub(r"[#$\s]+", " ", value).strip()


def _abs(host, value):
    value = html.unescape(str(value or "").strip())
    if value.startswith("//"):
        return "https:" + value
    return urljoin(host + "/", value)


class Spider(_Base):
    _last_error = ""

    def getName(self):
        return NAME

    def getDependence(self):
        return []

    def init(self, extend=""):
        cfg = _config(extend)
        host = str(cfg.get("host") or HOST).rstrip("/")
        self.host = host if re.fullmatch(r"https?://[^/?#]+", host) else HOST
        self.header = {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        }
        self.timeout = min(30, max(5, _int(cfg.get("timeout"), 20)))
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self._cache = {}
        self._last_error = ""
        return self

    def _ensure(self):
        if not getattr(self, "opener", None):
            self.init("")

    def destroy(self):
        self.opener = None
        self._cache = {}

    def _get(self, path, ttl=60):
        self._ensure()
        url = path if str(path).startswith(("http://", "https://")) else urljoin(self.host + "/", str(path).lstrip("/"))
        hit = self._cache.get(url)
        if ttl and hit and hit[0] > time.time():
            return hit[1]
        try:
            with self.opener.open(Request(url, headers=self.header), timeout=self.timeout) as response:
                text = response.read(4 * 1024 * 1024).decode("utf-8-sig", "replace")
            if not text or CF_TITLE_RE.search(text):
                self._last_error = "站点返回 Cloudflare 人机验证页"
                return ""
            self._last_error = ""
            if ttl and text:
                if len(self._cache) > 24:
                    self._cache.clear()
                self._cache[url] = (time.time() + ttl, text)
            return text
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            self._last_error = str(exc)
            return ""

    def _cards(self, text):
        root = _DOM(text).root
        out, seen = [], set()
        for anchor in root.find(tag="a"):
            href = anchor.attrs.get("href", "")
            match = DETAIL_RE.search(href)
            if not match or match.group(1) in seen:
                continue
            vid = match.group(1)
            title = _safe(anchor.attrs.get("title", ""))
            if not title:
                title_node = _first(anchor.find_contains("title"))
                title = _safe(title_node.text())
            if not title:
                title = _safe(anchor.text())
            if not title:
                continue
            image = _first(anchor.find(tag="img"))
            pic = image.attrs.get("data-original") or image.attrs.get("data-src") or image.attrs.get("src", "")
            remark_node = _first(anchor.find_contains("remarks"))
            if not remark_node:
                remark_node = _first(anchor.find_contains("pic-text"))
            remark = _safe(remark_node.text())
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": title, "vod_pic": _abs(self.host, pic),
                        "vod_remarks": remark})
        return out

    def _paged(self, text, page):
        items = self._cards(text)
        current, pages = page, 1
        match = PAGE_CURRENT_RE.search(text or "")
        if match:
            current = _int(match.group(1), page)
        tail = PAGE_TAIL_RE.search(text or "") or PAGE_TAIL_RE2.search(text or "")
        if tail:
            num = PAGE_NUM_RE.search(tail.group(1))
            if num:
                pages = _int(num.group(1), 1)
        return {"page": max(1, current), "pagecount": max(1, pages),
                "limit": max(1, len(items) or PAGE_SIZE), "total": 0, "list": items}

    def homeContent(self, filter=False):
        return {"class": [dict(x) for x in CLASSES], "filters": {},
                "list": self.homeVideoContent().get("list", [])}

    def homeVideoContent(self):
        return {"list": self._cards(self._get("/", 300))[:48]}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        page = max(1, _int(pg, 1))
        tid = str(tid or "")
        if tid not in CLASS_IDS:
            return {"page": page, "pagecount": max(1, page), "limit": PAGE_SIZE, "total": 0, "list": []}
        path = "/vodtype/%s.html" % tid if page == 1 else "/vodtype/%s-%d.html" % (tid, page)
        return self._paged(self._get(path, 120), page)

    def searchContent(self, key, quick=False, pg="1"):
        page = max(1, _int(pg, 1))
        key = str(key or "").strip()
        if not key:
            return {"page": page, "pagecount": max(1, page), "limit": 1, "total": 0, "list": []}
        path = "/vodsearch/-------------.html?wd=%s" % quote(key, safe="")
        if page > 1:
            path += "&page=%d" % page
        return self._paged(self._get(path, 0), page)

    def _detail_base(self, root, vid):
        title_node = _first(root.find("detail-title", "h1"))
        if not title_node.tag:
            title_node = _first(root.find(tag="h1"))
        title = _safe(title_node.text(exclude=("detail-remarks",)))
        if not title:
            return None
        remarks_node = _first(root.find("detail-remarks"))
        remarks = _safe(remarks_node.text()) if remarks_node.tag else ""

        cover = ""
        poster = _first(root.find("detail-poster"))
        if poster.tag:
            image = _first(poster.find(tag="img"))
            cover = image.attrs.get("data-original") or image.attrs.get("data-src") or image.attrs.get("src", "")
        if not cover:
            for node in root.find(tag="img"):
                candidate = node.attrs.get("data-original") or node.attrs.get("data-src") or node.attrs.get("src", "")
                if candidate and "/statics/" not in candidate and "favicon" not in candidate:
                    cover = candidate
                    break

        cat_name = area = year = actor = director = ""
        for box in root.find("detail-meta"):
            for node in box.find(tag="span"):
                text = _safe(node.text())
                if text.startswith("分类"):
                    cat_name = _safe(re.sub(r"^分类\s*[：:]\s*", "", text))
                elif text.startswith("年份"):
                    year = _safe(re.sub(r"^年份\s*[：:]\s*", "", text))
                elif text.startswith("地区"):
                    area = _safe(re.sub(r"^地区\s*[：:]\s*", "", text))
                elif text.startswith("主演"):
                    actor = _safe(re.sub(r"^主演\s*[：:]\s*", "", text))
                elif text.startswith("导演"):
                    director = _safe(re.sub(r"^导演\s*[：:]\s*", "", text))
        desc_box = _first(root.find("detail-desc"))
        overview = ""
        if desc_box.tag:
            paragraph = _first(desc_box.find(tag="p"))
            overview = _safe(paragraph.text()) if paragraph.tag else _safe(desc_box.text())
        return {"vod_id": str(vid), "vod_name": title, "vod_pic": _abs(self.host, cover),
                "vod_remarks": remarks or year, "vod_actor": actor, "vod_director": director,
                "vod_area": area, "vod_year": year, "type_name": cat_name,
                "vod_content": overview}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        raw = str(raw or "")
        match = DETAIL_RE.search(raw)
        vid = match.group(1) if match else (raw if raw.isdigit() else "")
        if not vid:
            return {"list": []}
        text = self._get("/voddetail/%s.html" % vid, 0)
        if not text:
            return {"list": []}
        root = _DOM(text).root
        vod = self._detail_base(root, vid)
        if not vod:
            return {"list": []}

        tabs = {}
        for tab in root.find("source-tab-item"):
            target = str(tab.attrs.get("data-target", "")).replace("playlist-", "")
            if target.isdigit():
                tabs[target] = _safe(tab.text()) or ("线路" + target)
        from_names, groups = [], []
        for pane in root.find("source-pane"):
            sid = str(pane.attrs.get("id", "")).replace("playlist-", "")
            if not sid.isdigit():
                continue
            label = tabs.get(sid, "线路" + sid)
            links, seen = [], set()
            for anchor in pane.find(tag="a"):
                parsed = PLAY_RE.search(anchor.attrs.get("href", ""))
                if not parsed or parsed.group(1) != vid or parsed.group(2) != sid:
                    continue
                nid = parsed.group(3)
                if nid in seen:
                    continue
                seen.add(nid)
                name = _safe(anchor.attrs.get("title") or anchor.text()) or ("第%s集" % nid)
                links.append(name + "$" + "|".join(parsed.groups()))
            if links:
                from_names.append(label + ("（外部打开）" if PLATFORM_RE.search(label) else ""))
                groups.append("#".join(links))
        if not groups:
            return {"list": []}

        ordered = sorted(zip(from_names, groups), key=lambda x: bool(PLATFORM_RE.search(x[0])))
        vod["vod_play_from"] = "$$$".join(x[0] for x in ordered)
        vod["vod_play_url"] = "$$$".join(x[1] for x in ordered)
        return {"list": [vod]}

    def _play_url(self, value):
        value = str(value or "")
        match = PLAY_RE.search(value)
        if match:
            return urljoin(self.host + "/", "/vodplay/%s-%s-%s.html" % match.groups())
        parts = value.split("|")
        if len(parts) == 3 and all(x.isdigit() for x in parts):
            return urljoin(self.host + "/", "/vodplay/%s-%s-%s.html" % tuple(parts))
        if value.startswith(("http://", "https://")):
            return value
        return ""

    def _player_config(self, text):
        match = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>", text or "", re.I | re.S)
        if not match:
            return {}
        try:
            value = json.loads(match.group(1).replace("\\/", "/"))
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _validate_media(self, url, referer=""):
        try:
            headers = dict(self.header)
            if referer:
                headers["Referer"] = referer
            with self.opener.open(Request(url, headers=headers), timeout=min(12, self.timeout)) as response:
                head = response.read(512)
                ctype = str(response.headers.get("Content-Type") or "").lower()
            if b"#EXTM3U" in head:
                return True
            return "video/" in ctype or "audio/" in ctype or "mpegurl" in ctype
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags=None):
        page_url = self._play_url(id)
        if not page_url:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "header": {"User-Agent": UA}}
        cfg = self._player_config(self._get(page_url, 0))
        media = str(cfg.get("url") or "").replace("\\/", "/").strip()
        if re.match(r"^https?://", media) and MEDIA_RE.search(media):
            if self._validate_media(media, page_url):
                return {"parse": 0, "jx": 0, "playUrl": "", "url": media,
                        "header": {"User-Agent": UA, "Referer": page_url}}
            return {"parse": 1, "jx": 0, "playUrl": "", "url": page_url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        if re.match(r"^https?://", media):
            return {"parse": 1, "jx": 0, "playUrl": "", "url": media,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        return {"parse": 1, "jx": 0, "playUrl": "", "url": page_url,
                "header": {"User-Agent": UA, "Referer": self.host + "/"}}

    def isVideoFormat(self, url):
        return bool(MEDIA_RE.search(str(url or "")))

    def manualVideoCheck(self):
        return False

    def liveContent(self):
        return {}

    def action(self, action):
        return ""
