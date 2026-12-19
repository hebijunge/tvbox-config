# -*- coding: utf-8 -*-
"""剧踪影院（juzong01.me）TVBox / 影视仓单文件 Python 源。

范围：电影、剧集、综艺、动漫及站内类型分类；列表、详情、搜索、选集和播放页出口齐全。
播放页由站点 player_data 生成短期加密票据，未把票据冒充媒体直链；若页面内出现真实
m3u8/mp4 则返回 parse=0，否则返回原站播放页 parse=1 交给宿主网页嗅探。
直接导入 PY 的客户端只需本文件；订阅入口按客户端现有 Python Spider 加载方式引用。
"""
import html
import json
import re
import sys
import time
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener

try:
    from base.spider import Spider as _Base
except ImportError:
    try:
        sys.path.append("..")
        from base.spider import Spider as _Base
    except ImportError:
        _Base = object

NAME = "剧踪影院"
HOST = "https://www.juzong01.me"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
PAGE_SIZE = 42
CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "6", "type_name": "动作片"},
    {"type_id": "7", "type_name": "喜剧片"},
    {"type_id": "8", "type_name": "爱情片"},
    {"type_id": "9", "type_name": "科幻片"},
    {"type_id": "10", "type_name": "恐怖片"},
    {"type_id": "11", "type_name": "剧情片"},
    {"type_id": "12", "type_name": "战争片"},
    {"type_id": "13", "type_name": "国产剧"},
    {"type_id": "14", "type_name": "港台剧"},
    {"type_id": "15", "type_name": "日韩剧"},
    {"type_id": "16", "type_name": "欧美剧"},
    {"type_id": "20", "type_name": "海外剧"},
]
CLASS_IDS = {x["type_id"] for x in CLASSES}
DETAIL_RE = re.compile(r"/voddetail/(\d+)/?", re.I)
PLAY_RE = re.compile(r"/vodplay/(\d+)-(\d+)-(\d+)/?", re.I)
CARD_RE = re.compile(
    r'<a[^>]+class=["\'][^"\']*stui-vodlist__thumb[^"\']*["\'][^>]*'
    r'href=["\']([^"\']+)["\'][^>]*title=["\']([^"\']*)["\']'
    r'[^>]*data-original=["\']([^"\']*)["\'][^>]*>(.*?)</a>', re.I | re.S)
PAGER_RE = re.compile(
    r'<span[^>]+class=["\'][^"\']*num[^"\']*["\'][^>]*>\s*(\d+)\s*/\s*(\d+)\s*</span>',
    re.I | re.S)


class _Node:
    def __init__(self, tag="", attrs=()):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []

    def text(self):
        return re.sub(r"\s+", " ", " ".join(
            x.text() if isinstance(x, _Node) else str(x) for x in self.children)).strip()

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
        self.timeout = min(30, max(5, _int(cfg.get("timeout"), 15)))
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
            request = Request(url, headers=self.header)
            with self.opener.open(request, timeout=self.timeout) as response:
                text = response.read(4 * 1024 * 1024).decode("utf-8-sig", "replace")
            if (not text or "请输入验证码" in text or "访问过于频繁" in text or
                    "人机验证" in text or "剧踪防火墙" in text):
                self._last_error = "原站返回访问限制页"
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
        out, seen = [], set()
        for match in CARD_RE.finditer(text or ""):
            href, name, pic, body = match.groups()
            ident = DETAIL_RE.search(href)
            if not ident or ident.group(1) in seen:
                continue
            vod_id = ident.group(1)
            name = _safe(name)
            if not name:
                continue
            seen.add(vod_id)
            remark = _safe(re.search(r'class=["\'][^"\']*pic-text[^"\']*["\'][^>]*>(.*?)</span>', body, re.I | re.S).group(1)
                           if re.search(r'class=["\'][^"\']*pic-text[^"\']*["\'][^>]*>(.*?)</span>', body, re.I | re.S) else "")
            out.append({"vod_id": vod_id, "vod_name": name, "vod_pic": _abs(self.host, pic),
                        "vod_remarks": remark})
        return out

    def _paged(self, text, page, search=False):
        items = self._cards(text)
        match = PAGER_RE.search(text or "")
        pagecount = _int(match.group(2), 1) if match else 1
        current = _int(match.group(1), page) if match else page
        if current < 1:
            current = page
        return {"page": current, "pagecount": max(1, pagecount),
                "limit": PAGE_SIZE if not search else max(1, len(items)), "total": 0, "list": items}

    def homeContent(self, filter=False):
        return {"class": [dict(x) for x in CLASSES], "filters": {},
                "list": self.homeVideoContent().get("list", [])}

    def homeVideoContent(self):
        return {"list": self._cards(self._get("/", 90))[:48]}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        page = max(1, _int(pg, 1))
        tid = str(tid or "")
        if tid not in CLASS_IDS:
            return {"page": page, "pagecount": 1, "limit": PAGE_SIZE, "total": 0, "list": []}
        path = "/vodshow/%s-----------/" % tid if page == 1 else "/vodshow/%s--------%d---/" % (tid, page)
        return self._paged(self._get(path, 60), page)

    def searchContent(self, key, quick=False, pg="1"):
        page = max(1, _int(pg, 1))
        key = str(key or "").strip()
        if not key:
            return {"page": page, "pagecount": 1, "limit": 1, "total": 0, "list": []}
        path = "/vodsearch/-------------/?wd=" + quote(key, safe="")
        if page > 1:
            path += "&page=%d" % page
        return self._paged(self._get(path, 0), page, True)

    def _detail_base(self, root, vid):
        title = _safe(_first(root.find("title", "h1")).text())
        if not title:
            return None
        image = ""
        for node in root.find(tag="img"):
            image = node.attrs.get("data-original") or node.attrs.get("src") or ""
            if image and not image.startswith("/statics/"):
                break
        data_texts = [_safe(node.text()) for node in root.find("data", "p")]
        actor = director = area = year = type_name = remarks = ""
        for text in data_texts:
            if "类型：" in text:
                rest = text.split("类型：", 1)[1]
                type_name = _safe(rest.split("地区：", 1)[0])
                if "地区：" in rest:
                    area = _safe(rest.split("地区：", 1)[1].split("年份：", 1)[0])
                if "年份：" in rest:
                    year = _safe(rest.split("年份：", 1)[1])
            elif text.startswith("主演："):
                actor = _safe(text.split("主演：", 1)[1])
            elif text.startswith("导演："):
                director = _safe(text.split("导演：", 1)[1])
            elif text.startswith("更新："):
                remarks = _safe(text.split("更新：", 1)[1])
        content = _first(root.find("detail-content")).text() or _first(root.find("detail-sketch")).text()
        return {"vod_id": str(vid), "vod_name": title, "vod_pic": _abs(self.host, image),
                "vod_remarks": remarks, "vod_actor": actor, "vod_director": director,
                "vod_area": area, "vod_year": year, "type_name": type_name,
                "vod_content": _safe(content)}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        raw = str(raw or "")
        match = DETAIL_RE.search(raw)
        vid = match.group(1) if match else (raw if raw.isdigit() else "")
        if not vid:
            return {"list": []}
        text = self._get("/voddetail/%s/" % vid, 90)
        if not text:
            return {"list": []}
        root = _DOM(text).root
        vod = self._detail_base(root, vid)
        if not vod:
            return {"list": []}
        from_names, play_groups = [], []
        for box in root.find("playlist"):
            head = _first(box.find("stui-pannel__head"))
            route = _safe(_first(head.find("title", "h3")).text()) or "默认线路"
            links = []
            playlist = _first(box.find("stui-content__playlist"))
            seen = set()
            for anchor in playlist.find(tag="a"):
                p = PLAY_RE.search(anchor.attrs.get("href", ""))
                if not p or p.group(1) != vid:
                    continue
                token = "%s|%s|%s" % p.groups()
                if token in seen:
                    continue
                seen.add(token)
                label = _safe(anchor.text()) or ("第%s集" % p.group(3))
                links.append(label + "$" + token)
            if links:
                from_names.append(route)
                play_groups.append("#".join(links))
        if not play_groups:
            return {"list": []}
        vod["vod_play_from"] = "$$$".join(from_names)
        vod["vod_play_url"] = "$$$".join(play_groups)
        return {"list": [vod]}

    def _play_url(self, value):
        value = str(value or "")
        match = PLAY_RE.search(value)
        if match:
            return urljoin(self.host + "/", "/vodplay/%s-%s-%s/" % match.groups())
        parts = value.split("|")
        if len(parts) == 3 and all(x.isdigit() for x in parts):
            return urljoin(self.host + "/", "/vodplay/%s-%s-%s/" % tuple(parts))
        if value.startswith(("http://", "https://")):
            return value
        return ""

    def _media_from_page(self, text):
        match = re.search(r"player_data\s*=\s*(\{.*?\})\s*</script>", text or "", re.I | re.S)
        if not match:
            return ""
        try:
            obj = json.loads(match.group(1).replace("\\/", "/"))
        except (TypeError, ValueError):
            return ""
        url = str(obj.get("url") or "")
        if re.match(r"^https?://", url) and re.search(r"\.(?:m3u8|mp4)(?:\?|$)", url, re.I):
            return url
        return ""

    def playerContent(self, flag, id, vipFlags=None):
        url = self._play_url(id)
        if not url:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "header": {"User-Agent": UA}}
        page = self._get(url, 0)
        media = self._media_from_page(page)
        if media:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": media,
                    "header": {"User-Agent": UA, "Referer": url}}
        return {"parse": 1, "jx": 0, "playUrl": "", "url": url,
                "header": {"User-Agent": UA, "Referer": self.host + "/"}}

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(?:m3u8|mp4|m4v)(?:\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def liveContent(self):
        return {}

    def action(self, action):
        return ""
