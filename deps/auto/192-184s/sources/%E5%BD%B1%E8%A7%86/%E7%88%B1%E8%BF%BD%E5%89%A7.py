# -*- coding: utf-8 -*-
"""爱追剧 aizj.pro：单文件 Python Spider，支持 requests 或标准库网络请求。"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import threading
import time
from contextlib import nullcontext
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urljoin, urlparse
from urllib.request import Request, build_opener, HTTPCookieProcessor, ProxyHandler
from http.cookiejar import CookieJar

try:
    import requests
except ImportError:
    requests = None
try:
    from base.spider import Spider as _Base
except ImportError:
    _Base = object

NAME = "爱追剧"
DEFAULT_HOST = "https://www.aizj.pro"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
CLASSES = [{"type_id": str(i), "type_name": n} for i, n in
           enumerate(("电影", "连续剧", "综艺", "动漫"), 1)]
PAGE_SIZE = 48
SEARCH_PAGE_SIZE = 36
SEARCH_INTERVAL = 3.2  # 原站系统提示要求两次搜索至少间隔3秒。


def _int(value, default=1):
    try:
        return int(str(value))
    except (ValueError, TypeError):
        return default


def _ext(value):
    if isinstance(value, dict):
        return value
    try:
        obj = json.loads(value or "{}")
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}


def _safe_name(text):
    return re.sub(r"[#$]", " ", str(text or "")).strip()


class _Node:
    def __init__(self, tag="", attrs=None):
        self.tag, self.attrs, self.children = tag, dict(attrs or []), []

    def text(self):
        return re.sub(r"\s+", " ", " ".join(
            c.text() if isinstance(c, _Node) else c for c in self.children)).strip()

    def raw(self):
        return "".join(c.raw() if isinstance(c, _Node) else c for c in self.children)

    def find(self, cls="", tag="", attr="", value=None):
        out = []
        for c in self.children:
            if not isinstance(c, _Node):
                continue
            if ((not cls or cls in c.attrs.get("class", "").split()) and
                    (not tag or c.tag == tag) and
                    (not attr or (attr in c.attrs and
                                  (value is None or c.attrs[attr] == value)))):
                out.append(c)
            out.extend(c.find(cls, tag, attr, value))
        return out


class _DOM(HTMLParser):
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = _Node()
        self.stack = [self.root]
        self.feed(text or "")

    def handle_starttag(self, tag, attrs):
        n = _Node(tag, attrs)
        self.stack[-1].children.append(n)
        if tag not in self.VOID:
            self.stack.append(n)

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


class _Response:
    def __init__(self, response, limit=None):
        self.status_code = response.status
        self.headers = dict(response.headers)
        self.url = response.url
        self.content = response.read(limit)
        self.text = self.content.decode("utf-8-sig", "replace")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ValueError("HTTP %s" % self.status_code)


class _Session:
    """无 requests 的单文件加载器使用此标准库请求适配。"""
    def __init__(self, headers, proxy=""):
        handlers = [HTTPCookieProcessor(CookieJar())]
        if proxy:
            handlers.append(ProxyHandler({"http": proxy, "https": proxy}))
        self.opener, self.headers = build_opener(*handlers), headers

    def _request(self, method, url, headers=None, timeout=15, **kw):
        hdr = dict(self.headers)
        hdr.update(headers or {})
        data = None
        if "json" in kw:
            data = json.dumps(kw["json"], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            hdr["Content-Type"] = "application/json"
        if isinstance(timeout, (tuple, list)):
            timeout = max(timeout)
        with self.opener.open(Request(url, data=data, headers=hdr, method=method), timeout=timeout) as r:
            return _Response(r, 8192 if kw.get("stream") else None)

    def get(self, url, **kw):
        return self._request("GET", url, **kw)

    def post(self, url, **kw):
        return self._request("POST", url, **kw)

    def close(self):
        pass


# IVDY-Cipher v1：按原站公开播放器协议封装请求并校验响应，不执行远程脚本。
def _b64d(text):
    text = str(text or "").strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64e(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _sha(data):
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).digest()


def _mac(key, text):
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _arx(data, key, decrypt=False):
    if not data or not key:
        return b""
    state, j = list(range(256)), 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) & 255
        state[i], state[j] = state[j], state[i]
    a = b = 0
    for _ in range(256):
        a = (a + 1) & 255
        b = (b + state[a]) & 255
        state[a], state[b] = state[b], state[a]
    prev, out = key[0] ^ 0xa5, bytearray()
    for idx, byte in enumerate(data):
        a = (a + 1) & 255
        b = (b + state[a]) & 255
        state[a], state[b] = state[b], state[a]
        ks = state[(state[a] + state[b]) & 255]
        mix = prev ^ ((idx * 131) & 255)
        if decrypt:
            rot = ((byte >> 3) | (byte << 5)) & 255
            out.append(((rot - mix) & 255) ^ ks)
            prev = byte
        else:
            rot = ((byte ^ ks) + mix) & 255
            prev = ((rot << 3) | (rot >> 5)) & 255
            out.append(prev)
    return bytes(out)


def secure_parse(session, host, page_url, box_attrs, player_obj, parse_api="/danmu/parse.html"):
    ptk, pk = box_attrs.get("data-ptk", ""), box_attrs.get("data-pk", "")
    if not ptk or not pk:
        return ""
    token = json.loads(_b64d(ptk).decode("utf-8"))
    nonce = token.get("n")
    if not nonce:
        return ""
    mask = _sha(str(nonce) + "|" + urlparse(host).hostname.lower() + "|IVDY_9X7K_2026")
    masked = _b64d(pk)
    if len(masked) != len(mask):
        return ""
    key_hex = bytes(a ^ b for a, b in zip(masked, mask)).hex()
    rn, ts = os.urandom(12).hex(), int(time.time())
    prefix = "%s|%s|%s|" % (key_hex, rn, ts)
    k_req, k_res = _sha(prefix + "req"), _sha(prefix + "res")
    payload = {"url": player_obj.get("url", ""), "from": player_obj.get("from", ""),
               "vid": _int(box_attrs.get("data-vod-id", player_obj.get("id")), 0),
               "sid": _int(box_attrs.get("data-sid", player_obj.get("sid")), 1),
               "nid": _int(box_attrs.get("data-nid", player_obj.get("nid")), 1),
               "ut": box_attrs.get("data-ut", "")}
    plain = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    d = _b64e(_arx(plain, k_req))
    body = {"v": 1, "t": ptk, "n": rn, "ts": ts, "d": d,
            "m": _mac(k_req, "%s|%s|%s" % (rn, ts, d))}
    api = urljoin(host, parse_api)
    if urlparse(api).netloc != urlparse(host).netloc:
        return ""
    response = session.post(api, json=body, timeout=15,
                            headers={"Referer": page_url, "Origin": host,
                                     "X-Requested-With": "XMLHttpRequest"})
    response.raise_for_status()
    obj = response.json()
    if not isinstance(obj, dict):
        return ""
    if obj.get("v") == 1 and obj.get("d") and obj.get("n") and obj.get("m"):
        final = _sha(k_res + ("|" + str(obj["n"])).encode("utf-8"))
        expected = _mac(final, "%s|%s|%s" % (rn, obj["n"], obj["d"]))
        if not hmac.compare_digest(expected, str(obj["m"]).lower()):
            return ""
        obj = json.loads(_arx(_b64d(obj["d"]), final, True).decode("utf-8"))
    url = str(obj.get("url") or "")
    return url if obj.get("code") == 1 and re.match(r"^https?://", url) else ""


class Spider(_Base):
    _SEARCH_LOCK = threading.RLock()
    _SEARCH_AT = 0.0

    def getName(self):
        return NAME

    def init(self, extend=""):
        cfg = _ext(extend)
        if isinstance(extend, str) and extend.startswith(("https://", "http://")):
            cfg = {"host": extend}
        host = str(cfg.get("host") or DEFAULT_HOST).rstrip("/")
        self.host = host if re.fullmatch(r"https?://[^/?#]+", host) else DEFAULT_HOST
        self.header = {"User-Agent": UA, "Referer": self.host + "/"}
        self.timeout = min(30, max(3, _int(cfg.get("timeout"), 15)))
        self._cache, self.last_error = {}, ""
        self.sniff_only = bool(cfg.get("sniff_only", False))
        self.prefer_direct = bool(cfg.get("prefer_direct", True))
        if requests:
            self.session = requests.Session()
            self.session.headers.update(self.header)
            if cfg.get("proxy"):
                self.session.proxies.update({"http": cfg["proxy"], "https": cfg["proxy"]})
        else:
            self.session = _Session(self.header, cfg.get("proxy", ""))

    def _ensure(self):
        if not getattr(self, "session", None):
            self.init("")

    def _get(self, path, ttl=0):
        self._ensure()
        url = urljoin(self.host + "/", path)
        hit = self._cache.get(url)
        if ttl and hit and hit[0] > time.time():
            return hit[1]
        try:
            search = urlparse(url).path.startswith("/search/")
            with type(self)._SEARCH_LOCK if search else nullcontext():
                if search:
                    delay = SEARCH_INTERVAL - (time.monotonic() - type(self)._SEARCH_AT)
                    if delay > 0:
                        time.sleep(delay)
                try:
                    r = self.session.get(url, timeout=self.timeout)
                    r.raise_for_status()
                    text = r.content.decode("utf-8-sig", "replace")
                finally:
                    if search:
                        type(self)._SEARCH_AT = time.monotonic()
            if "ivdy-page-status" in text:
                root = _DOM(text).root
                self.last_error = _first(root.find("ivdy-status-msg")).text() or "原站返回系统提示页"
                return ""
            self.last_error = ""
            if ttl and text:
                if len(self._cache) > 40:
                    self._cache.clear()
                self._cache[url] = (time.time() + ttl, text)
            return text
        except Exception as e:
            self.last_error = "请求失败：" + type(e).__name__
            return ""

    def _cards(self, root):
        out, seen = [], set()
        for card in root.find("ivdy-vod-card"):
            a = _first(card.find("ivdy-vod-poster", "a"))
            m = re.search(r"/detail/(\d+)\.html", a.attrs.get("href", ""))
            if not m or m.group(1) in seen:
                continue
            vid = m.group(1)
            name = a.attrs.get("title") or _first(card.find("ivdy-vod-name")).text()
            if not name:
                continue
            seen.add(vid)
            pic = a.attrs.get("data-original") or a.attrs.get("data-bg") or ""
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": urljoin(self.host + "/", pic) if pic else "",
                        "vod_remarks": _first(card.find("ivdy-vod-rem")).text().strip("()（）")})
        return out

    def _filters(self, root):
        definitions = {1: ("area", "地区"), 2: ("by", "排序"), 3: ("class", "类型"),
                       4: ("lang", "语言"), 11: ("year", "年份")}
        groups = {}
        for a in root.find(tag="a"):
            if not ({"ivdy-filter-pill", "ivdy-sort-link"} & set(a.attrs.get("class", "").split())):
                continue
            path = unquote(urlparse(a.attrs.get("href", "")).path)
            if not path.startswith("/show/") or not path.endswith(".html"):
                continue
            parts = path[6:-5].split("-")
            if len(parts) != 12:
                continue
            for idx, (key, name) in definitions.items():
                if not parts[idx]:
                    continue
                group = groups.setdefault(key, {"key": key, "name": name,
                                                 "value": [{"n": "全部", "v": ""}]})
                item = {"n": a.text(), "v": parts[idx]}
                if not any(v["v"] == item["v"] for v in group["value"]):
                    group["value"].append(item)
        return [groups[k] for k in ("class", "area", "year", "lang", "by") if k in groups]

    def homeContent(self, filter=False):
        self._ensure()
        filters = {}
        if filter:
            for c in CLASSES:
                root = _DOM(self._get("/show/%s-----------.html" % c["type_id"], 300)).root
                filters[c["type_id"]] = self._filters(root)
        return {"class": [dict(c) for c in CLASSES], "filters": filters,
                "list": self.homeVideoContent()["list"]}

    def homeVideoContent(self):
        self._ensure()
        return {"list": self._cards(_DOM(self._get("/", 90)).root)[:48]}

    def _paged(self, text, page, search=False):
        root = _DOM(text).root
        if search:
            root_list = _first(root.find("js-ivdy-search-grid"))
        else:
            root_list = _first(root.find("ivdy-vod-grid-6"))
        items = self._cards(root_list)
        total_node = _first(root.find("ivdy-sort-total"))
        total_match = re.search(r"共有\s*(\d+)\s*个", total_node.text())
        if search:
            total_match = re.search(r"共\s*(\d+)\s*个", " ".join(n.text() for n in root.find(tag="h1")))
        total = int(total_match.group(1)) if total_match else len(items)
        jumps = root.find("ivdy-page-jump")
        pages = max([_int(n.attrs.get("data-total"), 1) for n in jumps] + [1])
        # 页面明确给出的分页数字优先，缺失时仅使用真实总量计算。
        nums = [_int(n.text(), 0) for n in root.find("ivdy-page-btn") if n.text().isdigit()]
        pages = max([pages] + nums)
        limit = SEARCH_PAGE_SIZE if search else PAGE_SIZE
        if pages == 1 and total > limit and limit:
            pages = (total + limit - 1) // limit
        return {"page": page, "pagecount": pages, "limit": limit or PAGE_SIZE,
                "total": total, "list": items}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        self._ensure()
        page, cfg, tid = max(1, _int(pg)), _ext(extend), str(tid)
        if tid not in {c["type_id"] for c in CLASSES}:
            return {"page": page, "pagecount": 1, "limit": PAGE_SIZE, "total": 0, "list": []}
        parts = [tid] + [""] * 11
        for idx, key in ((1, "area"), (2, "by"), (3, "class"), (4, "lang"), (11, "year")):
            parts[idx] = quote(str(cfg.get(key) or ""), safe="")
        parts[8] = str(page) if page > 1 else ""
        return self._paged(self._get("/show/" + "-".join(parts) + ".html", 60), page)

    def searchContent(self, key, quick=False, pg="1"):
        self._ensure()
        page, key = max(1, _int(pg)), str(key or "").strip()
        if not key:
            return {"page": page, "pagecount": 1, "limit": 10, "total": 0, "list": []}
        # 搜索路由的第一个字段是关键词，前方不能额外加 '-'。
        parts = [quote(key, safe="").replace("-", "%2D")] + [""] * 13
        parts[10] = str(page) if page > 1 else ""
        return self._paged(self._get("/search/" + "-".join(parts) + ".html", 45), page, True)

    def detailContent(self, ids):
        self._ensure()
        value = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        m = re.fullmatch(r"\d+", str(value or "")) or re.search(r"/(?:detail|play)/(\d+)", str(value or ""))
        if not m:
            return {"list": []}
        vid = m.group(0) if str(value).isdigit() else m.group(1)
        root = _DOM(self._get("/detail/%s.html" % vid, 90)).root
        title = _first(root.find("ivdy-detail-title")).text()
        if not title:
            return {"list": []}
        pic = _first(root.find("ivdy-detail-poster")).attrs.get("data-original", "")
        data = {"vod_id": vid, "vod_name": title, "vod_pic": urljoin(self.host, pic) if pic else "",
                "vod_remarks": "", "vod_content": re.sub(r"^简介[：:]\s*", "", _first(root.find("ivdy-play-desc")).text()),
                "vod_actor": "", "vod_director": "", "vod_year": "", "vod_area": "", "vod_lang": "",
                "type_name": "/".join(n.text() for n in root.find("ivdy-detail-tag"))}
        for n in root.find("ivdy-detail-meta-line"):
            label = _first(n.find(tag="em")).text()
            if label.startswith(("主演", "导演")):
                data["vod_actor" if label.startswith("主演") else "vod_director"] = "/".join(a.text() for a in n.find(tag="a"))
        for n in root.find("ivdy-stat-col"):
            label, val = _first(n.find("ivdy-stat-lbl")).text(), _first(n.find("ivdy-stat-val")).text()
            if label == "语言":
                data["vod_lang"] = val
            elif label == "状态":
                data["vod_remarks"] = val
            elif label == "上映时间":
                y = re.search(r"\d{4}", val)
                data["vod_year"] = y.group(0) if y else ""
        playlist = _first(root.find(attr="id", value="playlist"))
        labels = [n.text() for n in playlist.find("js-ivdy-source-tab")]
        froms, urls = [], []
        for idx, panel in enumerate(playlist.find("js-ivdy-ep-panel")):
            episodes, seen, sid = [], set(), ""
            for a in panel.find(tag="a"):
                path = urlparse(a.attrs.get("href", "")).path
                match = re.fullmatch(r"/play/(\d+)-(\d+)-(\d+)\.html", path)
                if not match or match.group(1) != vid or path in seen:
                    continue
                seen.add(path)
                sid = match.group(2)
                name = a.attrs.get("title") or _first(a.find("ivdy-ep-txt")).text() or match.group(3)
                episodes.append(_safe_name(name) + "$" + path)
            if not episodes:
                continue
            label = _safe_name(labels[idx] if idx < len(labels) else "线路" + sid)
            if label in froms:
                label += "-" + sid
            froms.append(label)
            urls.append("#".join(episodes))
        data["vod_play_from"], data["vod_play_url"] = "$$$".join(froms), "$$$".join(urls)
        return {"list": [data]}

    def _verified_media(self, url, header):
        if not re.match(r"^https?://", url or ""):
            return False
        try:
            r = self.session.get(url, headers=header, timeout=min(self.timeout, 10), stream=True)
            try:
                if r.status_code not in (200, 206):
                    return False
                chunk = next(r.iter_content(2048), b"") if hasattr(r, "iter_content") else r.content[:2048]
                mime = next((v for k, v in r.headers.items() if k.lower() == "content-type"), "").lower()
                return (chunk.lstrip(b"\xef\xbb\xbf\r\n ").startswith(b"#EXTM3U") or
                        chunk[4:8] in (b"ftyp", b"moov") or chunk.startswith(b"FLV") or
                        (mime.startswith("video/") and not chunk.lstrip().startswith(b"<")))
            finally:
                if hasattr(r, "close"):
                    r.close()
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure()
        self.last_error = ""
        path = urlparse(str(id or "")).path
        if not re.fullmatch(r"/play/\d+-\d+-\d+\.html", path):
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "header": dict(self.header)}
        page_url = self.host + path
        header = dict(self.header, Referer=page_url)
        fallback = {"parse": 1, "jx": 0, "playUrl": "", "url": page_url, "header": header}
        if self.sniff_only:
            return fallback
        text = self._get(path)
        m = re.search(r"\bplayer_aaaa\s*=\s*", text)
        if not m:
            return fallback
        try:
            player, _ = json.JSONDecoder().raw_decode(text[m.end():].lstrip())
            raw = str(player.get("url") or "")
            enc = _int(player.get("encrypt"), 0)
            if enc == 2:
                raw = base64.b64decode(raw).decode("utf-8")
            if enc in (1, 2):
                raw = unquote(raw)
            player["url"] = raw
            if self.prefer_direct and self._verified_media(raw, header):
                return {"parse": 0, "jx": 0, "playUrl": "", "url": raw, "header": header}
            # JP 需要原站浏览器插件；交回网页嗅探，不冒充可直连媒体。
            if str(player.get("from", "")).lower() == "jpys":
                return fallback
            root = _DOM(text).root
            box = _first(root.find(attr="id", value="ivdy-play-box")).attrs
            cfg_match = re.search(r'"parseApi"\s*:\s*"([^"<>]+)"', text)
            api = json.loads('"' + cfg_match.group(1) + '"') if cfg_match else "/danmu/parse.html"
            direct = secure_parse(self.session, self.host, page_url, box, player, api)
            if direct and self._verified_media(direct, header):
                result = {"parse": 0, "jx": 0, "playUrl": "", "url": direct, "header": header}
                if ".m3u8" in direct.lower():
                    result["format"] = "application/x-mpegURL"
                return result
            self.last_error = "原站媒体地址当前不可达或未识别，已回退网页嗅探" if direct else "原站解析未返回媒体地址，已回退网页嗅探"
        except Exception as e:
            self.last_error = "播放解析失败：" + type(e).__name__
        return fallback

    def getDependence(self):
        return []

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(?:m3u8|mp4|flv|webm)(?:[?#]|$)", str(url or ""), re.I))

    def localProxy(self, param=None):
        return [404, "text/plain; charset=utf-8", b"Not Found", {}]

    def proxy(self, param=None):
        return self.localProxy(param)

    def liveContent(self, *args):
        return {}

    def action(self, action):
        return ""

    def destroy(self):
        if getattr(self, "session", None):
            self.session.close()
            self.session = None
