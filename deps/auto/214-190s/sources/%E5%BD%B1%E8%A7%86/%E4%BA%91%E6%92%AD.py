# -*- coding: utf-8 -*-
"""云播TV (yunbo.net) 单文件 Python Spider，Python 3.8+，仅需标准库。

使用：在支持 Python Spider 的客户端导入本文件；仅有订阅入口的客户端
请在其现有配置里按加载器要求引用本文件。直接在电脑运行不会打开播放器。
可选 init 扩展：{"host":"https://www.yunbo.net","timeout":15,"sniff_only":false}

播放：读取原站 player 对象，只有媒体头识别成功才返回 parse=0；失败时
返回原站选集页 parse=1，依赖客户端网页嗅探。官网线路同样交给网页嗅探。
范围：读取页面内现有站内线路；不聚合动态三方搜索、网盘及登录资源。
验证记录见本次交付说明；结构通过不代表电视/手机宿主已加载或实际解码。
"""
import base64
import json
import re
import time
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener

try:
    from base.spider import Spider as _Base
except ImportError:
    _Base = object

HOST = "https://www.yunbo.net"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CLASSES = [{"type_id": k, "type_name": v} for k, v in
           (("1", "电影"), ("2", "剧集"), ("3", "综艺"), ("4", "动漫"), ("23", "短剧"))]
PLAY_PATH = re.compile(r"/play/(\d+)-(\d+)-(\d+)\.html")


def _int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _config(value):
    if isinstance(value, dict):
        return value
    try:
        result = json.loads(value or "{}")
        return result if isinstance(result, dict) else {}
    except (ValueError, TypeError):
        return {}


def _safe(text):
    return re.sub(r"[#$]", " ", str(text or "")).strip()


def _url(text):
    # Python urllib 不接受URL里的中文；保留已有百分号编码及查询分隔符。
    return quote(text, safe=":/?=&%+@,;!~*'()-._")


class _Node:
    def __init__(self, tag="", attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self, exclude=()):
        return re.sub(r"\s+", " ", " ".join(
            c.text(exclude) if isinstance(c, _Node) else c
            for c in self.children if not isinstance(c, _Node) or
            not (set(c.attrs.get("class", "").split()) & set(exclude)))).strip()

    def find(self, cls="", tag="", attr="", value=None):
        result = []
        for node in self.children:
            if not isinstance(node, _Node):
                continue
            if ((not cls or cls in node.attrs.get("class", "").split()) and
                    (not tag or tag == node.tag) and
                    (not attr or attr in node.attrs and
                     (value is None or node.attrs[attr] == value))):
                result.append(node)
            result.extend(node.find(cls, tag, attr, value))
        return result


class _DOM(HTMLParser):
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root, self.stack = _Node(), []
        self.stack.append(self.root)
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


class Spider(_Base):
    def getName(self):
        return "云播TV"

    def init(self, extend=""):
        cfg = _config(extend)
        if isinstance(extend, str) and extend.startswith(("https://", "http://")):
            cfg = {"host": extend}
        host = str(cfg.get("host") or HOST).rstrip("/")
        self.host = host if re.fullmatch(r"https?://[^/?#]+", host) else HOST
        self.header = {"User-Agent": UA, "Referer": self.host + "/"}
        self.timeout = min(30, max(3, _int(cfg.get("timeout"), 15)))
        self.sniff_only = cfg.get("sniff_only") in (True, 1, "true", "1")
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self._cache, self.last_error = {}, ""

    def _ensure(self):
        if not getattr(self, "opener", None):
            self.init()

    def _get(self, path, ttl=90):
        self._ensure()
        url = _url(urljoin(self.host + "/", path))
        hit = self._cache.get(url)
        if ttl and hit and hit[0] > time.time():
            return hit[1]
        try:
            with self.opener.open(Request(url, headers=self.header), timeout=self.timeout) as r:
                text = r.read().decode("utf-8-sig", "replace")
            if any(x in text for x in ("请输入验证码", "访问过于频繁", "搜索时间间隔")):
                self.last_error = "原站访问限制，需稍后重试或在客户端访问原站"
                return ""
            self.last_error = ""
            if ttl and text:
                if len(self._cache) >= 32:
                    self._cache.clear()
                self._cache[url] = (time.time() + ttl, text)
            return text
        except Exception as exc:
            self.last_error = "请求失败：" + str(exc)
            return ""

    def _cards(self, root, search=False):
        items, seen = [], set()
        for box in root.find("search-box" if search else "public-list-box"):
            a = _first(box.find("public-list-exp", "a"))
            match = re.fullmatch(r"/vod-(\d+)\.html", urlsplit(a.attrs.get("href", "")).path)
            if not match or match.group(1) in seen:
                continue
            image = _first(a.find(tag="img"))
            name = (a.attrs.get("title") or _first(box.find("thumb-txt")).text() or
                    re.sub(r"封面图$", "", image.attrs.get("alt", "")))
            if not name:
                continue
            seen.add(match.group(1))
            pic = image.attrs.get("data-src") or image.attrs.get("data-original") or image.attrs.get("src", "")
            if pic.startswith("data:"):
                pic = ""
            items.append({"vod_id": match.group(1), "vod_name": name,
                          "vod_pic": urljoin(self.host + "/", pic) if pic else "",
                          "vod_remarks": _first(box.find("public-list-prb")).text()})
        return items

    def homeContent(self, filter=False):
        self._ensure()
        # 不伪造各频道的筛选选项；分类列表支持调用方传入原站筛选字段。
        return {"class": [dict(c) for c in CLASSES], "filters": {},
                "list": self.homeVideoContent()["list"]}

    def homeVideoContent(self):
        self._ensure()
        return {"list": self._cards(_DOM(self._get("/")).root)[:48]}

    def _paged(self, text, page, search=False):
        root = _DOM(text).root
        items = self._cards(root, search)
        tip = _first(root.find("page-tip")).text()
        match = re.search(r"共\s*(\d+)\s*条数据.*?当前\s*(\d+)\s*/\s*(\d+)\s*页", tip)
        # 顶部小分页与底部分页存在不一致，优先使用带总条数的底部分页。
        if match:
            total, current, pages = map(int, match.groups())
            page = current
        else:
            total_match = re.search(r"\$\(['\"]\.mac-total['\"]\)\.html\(['\"](\d+)['\"]\)", text)
            total = int(total_match.group(1)) if total_match else len(items)
            pages = 1
            for a in root.find("page-link", "a"):
                if a.attrs.get("title") == "尾页":
                    tail = re.search(r"(?:-|[?&]page=)(\d+)(?:\.html|$)", a.attrs.get("href", ""))
                    if tail:
                        pages = max(pages, int(tail.group(1)))
        # 样本分类实际每页40条、搜索默认10条，不能用底部错误总页数推算页长。
        limit = 10 if search else 40
        if search and total > limit:
            pages = max(pages, (total + limit - 1) // limit)
        return {"page": page, "pagecount": max(1, pages), "limit": limit,
                "total": total, "list": items}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        self._ensure()
        page, tid, ext = max(1, _int(pg)), str(tid), _config(extend)
        if tid not in {c["type_id"] for c in CLASSES}:
            return {"page": page, "pagecount": 1, "limit": 36, "total": 0, "list": []}
        parts = [tid] + [quote(str(ext.get(k) or ""), safe="").replace("-", "%2D")
                         for k in ("area", "year", "class", "by")] + [str(page) if page > 1 else ""]
        return self._paged(self._get("/vodlist/" + "-".join(parts) + ".html", 60), page)

    def searchContent(self, key, quick=False, pg="1"):
        self._ensure()
        page, key = max(1, _int(pg)), str(key or "").strip()
        if not key:
            return {"page": page, "pagecount": 1, "limit": 10, "total": 0, "list": []}
        query = {"wd": key}
        if page > 1:
            query["page"] = str(page)
        return self._paged(self._get("/vodsearch.html?" + urlencode(query), 45), page, True)

    def detailContent(self, ids):
        self._ensure()
        value = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        value = str(value or "")
        match = re.fullmatch(r"\d+", value) or re.search(r"/vod-(\d+)\.html", value)
        if not match:
            return {"list": []}
        vid = value if value.isdigit() else match.group(1)
        root = _DOM(self._get("/vod-%s.html" % vid)).root
        name = _first(root.find("slide-info-title")).text()
        if not name:
            return {"list": []}
        image = _first(_first(root.find("detail-pic")).find(tag="img"))
        pic = image.attrs.get("data-src", "")
        vod = {"vod_id": vid, "vod_name": name, "vod_pic": urljoin(self.host, pic) if pic else "",
               "vod_remarks": "", "vod_actor": "", "vod_director": "", "vod_area": "",
               "vod_year": "", "vod_lang": "", "type_name": "",
               "vod_content": _first(root.find(attr="id", value="height_limit")).text()}
        fields = {"状态": "vod_remarks", "主演": "vod_actor", "导演": "vod_director",
                  "年份": "vod_year", "地区": "vod_area", "语言": "vod_lang", "类型": "type_name"}
        params = _first(root.find("gen-search-form"))
        for li in params.find(tag="li"):
            label = _first(li.find(tag="em")).text().rstrip("：:")
            if label in fields:
                anchors = [a.text() for a in li.find(tag="a") if a.text()]
                vod[fields[label]] = "/".join(anchors) if anchors else re.sub(r"^[^：:]+[：:]\s*", "", li.text())
        froms, groups = [], []
        for anthology in root.find("anthology"):
            tabs = _first(anthology.find("anthology-tab")).find("swiper-slide", "a")
            panels = _first(anthology.find("anthology-list")).find("anthology-list-box")
            for index, panel in enumerate(panels):
                episodes, seen, sid = [], set(), ""
                for a in panel.find(tag="a"):
                    path = urlsplit(a.attrs.get("href", "")).path
                    ep = PLAY_PATH.fullmatch(path)
                    if not ep or ep.group(1) != vid or path in seen:
                        continue
                    seen.add(path)
                    sid = ep.group(2)
                    episodes.append(_safe(a.text() or ep.group(3)) + "$" + path)
                if not episodes:
                    continue
                label = _safe(tabs[index].text(exclude=("badge", "fa"))) if index < len(tabs) else "线路" + sid
                label = label or "线路" + sid
                if label in froms:
                    label += "-" + sid
                froms.append(label)
                groups.append("#".join(episodes))
        vod["vod_play_from"], vod["vod_play_url"] = "$$$".join(froms), "$$$".join(groups)
        return {"list": [vod]}

    def _verified_media(self, url, header):
        if urlsplit(url).scheme not in ("http", "https"):
            return False
        try:
            with self.opener.open(Request(_url(url), headers=header), timeout=min(self.timeout, 10)) as r:
                chunk = r.read(2048)  # 单次至多2KiB；识别媒体即关闭，不下载影片。
                if chunk.lstrip(b"\xef\xbb\xbf\r\n ").startswith(b"#EXTM3U"):
                    return True
                return (chunk[4:8] == b"ftyp" or chunk.startswith(b"FLV") or
                        chunk.startswith(b"\x1a\x45\xdf\xa3"))
        except Exception as exc:
            self.last_error = "媒体头检查失败：" + str(exc)
            return False

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure()
        self.last_error = ""
        path = urlsplit(str(id or "")).path
        if not PLAY_PATH.fullmatch(path):
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "header": dict(self.header)}
        page_url = self.host + path
        header = dict(self.header, Referer=page_url)
        fallback = {"parse": 1, "jx": 0, "playUrl": "", "url": page_url, "header": header}
        if self.sniff_only:
            return fallback
        text = self._get(path, 0)
        match = re.search(r"\bplayer_\w+\s*=\s*", text)
        if not match:
            return fallback
        try:
            player = json.JSONDecoder().raw_decode(text[match.end():].lstrip())[0]
            raw, enc = str(player.get("url") or ""), _int(player.get("encrypt"), 0)
            if enc == 2:
                raw = base64.b64decode(raw).decode("utf-8")
            if enc in (1, 2):
                raw = unquote(raw)
            if self.isVideoFormat(raw) and self._verified_media(raw, header):
                result = {"parse": 0, "jx": 0, "playUrl": "", "url": _url(raw), "header": header}
                if ".m3u8" in raw.lower():
                    result["format"] = "application/x-mpegURL"
                return result
            self.last_error = self.last_error or "原站地址需网页解析，使用宿主嗅探"
        except Exception as exc:
            self.last_error = "播放对象解析失败：" + type(exc).__name__
        return fallback

    def getDependence(self):
        return []

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(?:m3u8|mp4|flv|webm|mkv)(?:[?#]|$)", str(url or ""), re.I))

    def localProxy(self, param=None):
        return [404, "text/plain; charset=utf-8", b"Not Found", {}]

    def proxy(self, param=None):
        return self.localProxy(param)

    def liveContent(self, *args):
        return {}

    def action(self, action):
        return ""

    def destroy(self):
        self._cache = {}
        self.opener = None
