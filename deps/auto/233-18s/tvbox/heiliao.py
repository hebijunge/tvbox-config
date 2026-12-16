# -*- coding: utf-8 -*-
"""
黑料网 —— TVBox 蜘蛛（Python · 代理/直连自适应版）
由 WeBox 源 com.heiliao.webox（heiliao.com）移植，接口与原 JS 源一一对应：
分类/首页列表、搜索、详情选集、多线路播放；封面走原站 og 分享图直链
（/og/{文章id}/{封面路径的md5前8位}，原站对外提供的未加密原图）。

【网络层】代理与直连双通道自适应：
  依次尝试 requests(跟随环境代理) → requests(强制直连) → urllib(跟随环境代理) → urllib(强制直连)，
  任一通道 HTTP 200 即返回。所以：配置了代理的环境走代理、没配代理的环境走直连，都能正常加载；
  某条通道被 TLS 指纹拦截或代理失效时自动落到下一条。
仅依赖标准库（requests 可选）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html import unescape as _unescape

try:
    import requests as _requests
except Exception:
    _requests = None

# ================= 代理 / 直连 双通道自适应网络层 =================
# 通道 A（PROXY）：trust_env=True，遵循 HTTP_PROXY/HTTPS_PROXY 等环境代理
# 通道 B（DIRECT）：trust_env=False + 清空代理，强制直连
# urllib 同理：默认 opener 跟随代理；ProxyHandler({}) 强制直连
def _build_sessions():
    auto, direct = None, None
    if _requests is not None:
        try:
            auto = _requests.Session()          # trust_env 默认 True -> 跟随代理
        except Exception:
            auto = None
        try:
            direct = _requests.Session()
            direct.trust_env = False            # 忽略环境代理
            direct.proxies.clear()
        except Exception:
            direct = None
    return auto, direct

_SESSION_AUTO, _SESSION_DIRECT = _build_sessions()
_OPENER_AUTO = urllib.request.build_opener()                              # 跟随代理
_OPENER_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 强制直连

# 站点域名池：heiliao.com 在不少网络环境被 DNS 污染/失效，
# 这里内置站点官方给出的可用线路，运行时探测首个能拿到影片列表的域名作为主站。
_SITE_CANDIDATES = [
    # 当前实测可用的官方线路（放在前面，避免每次先卡在失效域名上）
    "https://z5ine.cbkkfckl.cc",
    "https://0du3k.qqvmkhud.cc",
    "https://d16nzzf8yas5n5.cloudfront.net",
    "https://www.heiliao88.com",
    "https://heiliao.com",   # 老域名兜底（部分网络环境仍可用）
]
SITE = "https://heiliao.com"   # 运行时由 _ensure_site() 更新为实际可用线路
_SITE_READY = False

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def _ensure_site():
    """探测域名池，把 SITE 指向第一个能返回影片列表的线路（全局只做一次）。"""
    global SITE, _SITE_READY
    if _SITE_READY:
        return SITE
    for candidate in _SITE_CANDIDATES:
        try:
            text, _u, status = _fetch(candidate + "/", timeout=10)
            if status == 200 and "slf-video-list-1" in text and "/archives/" in text:
                SITE = candidate
                _SITE_READY = True
                return SITE
        except Exception:
            pass
    _SITE_READY = True   # 全部失败也停止重试，避免每次请求都探测
    return SITE

CLASSES = [
    ("home", "首页"),
    ("hlcg", "最新黑料"),
    ("jrrs", "今日热瓜"),
    ("jqrm", "热门黑料"),
    ("lsdg", "经典黑料"),
    ("whhl", "网红黑料"),
    ("mxcw", "明星丑闻"),
    ("sjb", "体育"),
    ("shxw", "社会新闻"),
    ("qqqw", "全球奇闻"),
]

# 首页/分类里的非影片功能入口（投稿、求瓜、FAQ、招募等），它们是 /archives/ 链接会被当成影片抓进来，需过滤掉。
# 标题来自 _clean() 后已是明文中文，这里同时列出明文和 \uXXXX 形式以兼容两种来源。
_JUNK_TITLES = ("我要投稿", "我要求瓜", "常见问题", "原创招募")


def _is_junk_title(title):
    if not title:
        return True
    for bad in _JUNK_TITLES:
        if bad in title:
            return True
    # 兼容 HTML 里是 \uXXXX 转义、_clean 未解码的情况
    try:
        decoded = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), title)
        for bad in _JUNK_TITLES:
            if bad in decoded:
                return True
    except Exception:
        pass
    return False

# 站点公开封面的 AES-CBC 参数（与原站网页渲染所用一致）
_COVER_KEY = bytes.fromhex("66356439363564663735333336323730")
_COVER_IV = bytes.fromhex("39376236303339346162633266626531")


# ================= AES-128-CBC 解密（纯 Python 兜底） =================

_SBOX = (
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16)
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36)


def _gmul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xff
        if hi:
            a ^= 0x1b
        b >>= 1
    return p


def _expand_key(key):
    w = list(key)
    for i in range(4, 44):
        t = w[4 * (i - 1):4 * i]
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 4 - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        w.extend(w[4 * (i - 4) + j] ^ t[j] for j in range(4))
    return w


def _decrypt_block(w, block):
    s = [block[i] ^ w[160 + i] for i in range(16)]
    for rnd in range(9, 0, -1):
        old = s[:]
        for r in range(4):
            for c in range(4):
                s[r + 4 * c] = old[r + 4 * ((c - r) % 4)]
        s = [_INV_SBOX[b] for b in s]
        s = [s[i] ^ w[16 * rnd + i] for i in range(16)]
        out = [0] * 16
        for c in range(4):
            a = s[4 * c:4 * c + 4]
            out[4 * c + 0] = _gmul(a[0], 14) ^ _gmul(a[1], 11) ^ _gmul(a[2], 13) ^ _gmul(a[3], 9)
            out[4 * c + 1] = _gmul(a[0], 9) ^ _gmul(a[1], 14) ^ _gmul(a[2], 11) ^ _gmul(a[3], 13)
            out[4 * c + 2] = _gmul(a[0], 13) ^ _gmul(a[1], 9) ^ _gmul(a[2], 14) ^ _gmul(a[3], 11)
            out[4 * c + 3] = _gmul(a[0], 11) ^ _gmul(a[1], 13) ^ _gmul(a[2], 9) ^ _gmul(a[3], 14)
        s = out
    old = s[:]
    for r in range(4):
        for c in range(4):
            s[r + 4 * c] = old[r + 4 * ((c - r) % 4)]
    s = [_INV_SBOX[b] for b in s]
    s = [s[i] ^ w[i] for i in range(16)]
    return bytes(s)


def _aes_cbc_decrypt(key, iv, data):
    try:
        from Crypto.Cipher import AES
        n = len(data) // 16 * 16
        return AES.new(key, AES.MODE_CBC, iv).decrypt(data[:n])
    except Exception:
        pass
    w = _expand_key(key)
    out = bytearray()
    prev = iv
    for off in range(0, len(data) - 15, 16):
        blk = data[off:off + 16]
        dec = _decrypt_block(w, blk)
        out.extend(dec[i] ^ prev[i] for i in range(16))
        prev = blk
    return bytes(out)


def _img_mime(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


# ================= HTTP =================

def _fetch(url, headers=None, timeout=15):
    """返回 (text, final_url, status)；失败返回 ("", url, 0)。

    多通道自适应：依次尝试
      1) requests 跟随环境代理
      2) requests 强制直连
      3) urllib 跟随环境代理
      4) urllib 强制直连
    任一通道拿到 HTTP 200 即返回；被代理拦截/TLS 指纹拒绝时自动落到下一条。"""
    h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*"}
    if headers:
        h.update(headers)
    last_status = 0
    # 1) requests 跟随代理
    if _SESSION_AUTO is not None:
        try:
            r = _SESSION_AUTO.get(url, headers=h, timeout=timeout)
            if r.status_code == 200:
                return r.text or "", r.url or url, r.status_code
            last_status = r.status_code
        except Exception:
            pass
    # 2) requests 强制直连
    if _SESSION_DIRECT is not None:
        try:
            r = _SESSION_DIRECT.get(url, headers=h, timeout=timeout)
            if r.status_code == 200:
                return r.text or "", r.url or url, r.status_code
            last_status = r.status_code
        except Exception:
            pass
    # 3/4) urllib 跟随代理 -> 强制直连
    for opener in (_OPENER_AUTO, _OPENER_DIRECT):
        try:
            req = urllib.request.Request(url, headers=h)
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, "replace"), resp.geturl(), resp.status
        except urllib.error.HTTPError as e:
            last_status = e.code
            try:
                return e.read().decode("utf-8", "replace"), url, e.code
            except Exception:
                pass
        except Exception:
            pass
    return "", url, last_status


def _fetch_bytes(url, headers=None, timeout=20):
    """返回 bytes；失败返回 b""。同样走多通道自适应。"""
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    if _SESSION_AUTO is not None:
        try:
            r = _SESSION_AUTO.get(url, headers=h, timeout=timeout)
            if r.status_code == 200 and r.content:
                return r.content
        except Exception:
            pass
    if _SESSION_DIRECT is not None:
        try:
            r = _SESSION_DIRECT.get(url, headers=h, timeout=timeout)
            if r.status_code == 200 and r.content:
                return r.content
        except Exception:
            pass
    for opener in (_OPENER_AUTO, _OPENER_DIRECT):
        try:
            req = urllib.request.Request(url, headers=h)
            with opener.open(req, timeout=timeout) as resp:
                return resp.read()
        except Exception:
            pass
    return b""


# ================= HTML 工具 =================

def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", _unescape(s)).strip()


def _attr(tag, name):
    m = re.search(name + r'\s*=\s*"([^"]*)"', tag) or re.search(name + r"\s*=\s*'([^']*)'", tag)
    return _unescape(m.group(1)).strip() if m else ""


def _iter_open_tags(page, needle):
    """从包含 needle 的位置回溯到 '<'，引号感知地取到 '>'，产出完整开标签。"""
    i = 0
    while True:
        j = page.find(needle, i)
        if j < 0:
            return
        start = page.rfind("<", 0, j)
        if start < 0:
            return
        k = start
        q = None
        while k < len(page):
            ch = page[k]
            if q:
                if ch == q:
                    q = None
            elif ch in "\"'":
                q = ch
            elif ch == ">":
                break
            k += 1
        yield page[start:k + 1]
        i = k + 1


def _iter_anchors(page):
    """产出 (开标签, 内层HTML)。"""
    for m in re.finditer(r"<a\b", page):
        start = m.start()
        k = start
        q = None
        while k < len(page):
            ch = page[k]
            if q:
                if ch == q:
                    q = None
            elif ch in "\"'":
                q = ch
            elif ch == ">":
                break
            k += 1
        end = page.find("</a>", k)
        if end < 0:
            continue
        yield page[start:k + 1], page[k + 1:end]


def _abs(url, base=None):
    if not url:
        return ""
    url = url.strip()
    if not url or any(c in url for c in " \t\r\n\\"):
        return ""
    if base is None:
        base = SITE + "/"
    full = urllib.parse.urljoin(base, url)
    return full if full.startswith("https://") else ""


def _og_pic(aid, cover_url):
    """原站 og 分享图直链：/og/{文章id}/{封面路径 md5 前 8 位}，未加密原图。"""
    if not aid or not cover_url:
        return ""
    path = urllib.parse.urlsplit(cover_url).path
    if not path:
        return ""
    return "%s/og/%s/%s" % (SITE, aid, hashlib.md5(path.encode("utf-8")).hexdigest()[:8])


def _page_path(root, page):
    return root if page <= 1 else "%spage/%d/" % (root, page)


# ================= 蜘蛛 =================

class Spider:
    def __init__(self):
        self._players_cache = {}  # article_id -> {video_id: config dict}

    # ---- 基础 ----

    def getName(self):
        return "黑料网"

    def getDependence(self):
        return []

    def init(self, extend=""):
        return None

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        u = (url or "").split("?")[0].lower()
        return u.endswith((".m3u8", ".mp4", ".flv", ".ts"))

    def action(self, action):
        return {}

    # ---- 列表解析 ----

    def _cards(self, page_html, region_start, title_cls):
        pos = page_html.find(region_start)
        region = page_html[pos:pos + 300000] if pos >= 0 else page_html
        items, seen = [], set()
        for tag, inner in _iter_anchors(region):
            href = _abs(_attr(tag, "href"))
            m = re.match(r"^https?://[^/]+/archives/([1-9]\d*)/?$", href.split("?")[0].split("#")[0])
            if not m:
                continue
            aid = m.group(1)
            if aid in seen:
                continue
            tm = re.search(r'class="[^"]*' + title_cls + r'[^"]*"[^>]*>(.*?)</', inner, re.S)
            title = _clean(tm.group(1)) if tm else ""
            imgm = re.search(r"<img\b[^>]*>", inner)
            img_tag = imgm.group(0) if imgm else ""
            if not title and img_tag:
                title = _clean(_attr(img_tag, "alt"))
            if not title or _is_junk_title(title):
                continue
            cover = _abs(_attr(img_tag, "z-image-loader-url")) or \
                _abs(_attr(img_tag, "x-image-loader-url")) or _abs(_attr(img_tag, "src"))
            items.append({
                "vod_id": aid,
                "vod_name": title[:240],
                "vod_pic": _og_pic(aid, cover),
                "vod_remarks": "",
            })
            seen.add(aid)
        return items

    def _list_result(self, items, page, has_next):
        return {
            "page": page,
            "pagecount": 9999 if has_next else page,
            "limit": len(items),
            "total": 9999 if has_next else len(items),
            "list": items,
        }

    def _has_next(self, page_html, root, page):
        expected = SITE + _page_path(root, page + 1)
        for tag in _iter_open_tags(page_html, 'rel="next"'):
            if _abs(_attr(tag, "href")) == expected:
                return True
        for tag, _inner in _iter_anchors(page_html):
            if "next" in _attr(tag, "class").split() and _abs(_attr(tag, "href")) == expected:
                return True
        return False

    # ---- 接口 ----

    def homeContent(self, filter=False):
        return {"class": [{"type_id": tid, "type_name": name} for tid, name in CLASSES],
                "filters": {}}

    def homeVideoContent(self):
        _ensure_site()
        text, _url, status = _fetch(SITE + "/")
        if status != 200:
            return {"list": []}
        return {"list": self._cards(text, "slf-video-list-1", "title")}

    def categoryContent(self, tid, pg="1", filter=True, extend=""):
        tid = str(tid or "home")
        if tid not in dict(CLASSES):
            return {"list": []}
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        _ensure_site()
        root = "/" if tid == "home" else "/%s/" % tid
        text, _url, status = _fetch(SITE + _page_path(root, page))
        if status != 200:
            return self._list_result([], page, False)
        items = self._cards(text, "slf-video-list-1", "title")
        return self._list_result(items, page, self._has_next(text, root, page))

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        if not key or key in (".", ".."):
            return {"list": []}
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        _ensure_site()
        root = "/search/%s/" % urllib.parse.quote(key, safe="")
        text, _url, status = _fetch(SITE + _page_path(root, page))
        if status != 200 or "searchResultInput" not in text:
            return self._list_result([], page, False)
        items = self._cards(text, "search-ssr", "result-title")
        return self._list_result(items, page, self._has_next(text, root, page))

    # ---- 详情 ----

    def _article(self, aid):
        _ensure_site()
        text, final_url, status = _fetch("%s/archives/%s/" % (SITE, aid))
        if status != 200:
            return None
        tm = re.search(r'<h1[^>]*class="[^"]*detail-title[^"]*"[^>]*>(.*?)</h1>', text, re.S)
        title = _clean(tm.group(1)) if tm else ""
        if not title:
            return None
        players = []
        for tag in _iter_open_tags(text, "dplayer"):
            if "dplayer" not in _attr(tag, "class"):
                continue
            vid = _attr(tag, "data-video_id")
            cfg_raw = _attr(tag, "config")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", vid or "") or not cfg_raw:
                continue
            try:
                cfg = json.loads(cfg_raw)
            except Exception:
                continue
            video = cfg.get("video") if isinstance(cfg, dict) else None
            if not isinstance(video, dict):
                continue
            m = re.search(r"_(\d{1,8})$", vid)
            if m:
                name = "视频 %d" % int(m.group(1))
            else:
                name = _clean(_attr(tag, "data-video_title"))[:240] or "视频"
            players.append({"id": vid, "name": name, "video": video})
        self._players_cache[aid] = {p["id"]: p["video"] for p in players}
        return {"title": title, "players": players, "html": text, "url": final_url}

    @staticmethod
    def _episode_lines(video):
        """按原 JS 规则返回 [(线路名, 播放地址), ...]，主线路在前。"""
        variants = video.get("urls") if isinstance(video.get("urls"), list) else []
        primary = None
        for v in variants:
            if isinstance(v, dict) and v.get("url") == video.get("url"):
                primary = v
                break
        if primary is None:
            primary = {"name": "默认线路", "url": video.get("url")}
        lines, seen_names, seen_urls = [], set(), set()
        for v in [primary] + [x for x in variants if isinstance(x, dict)]:
            name = _clean(str(v.get("name") or ""))[:240]
            url = _abs(str(v.get("url") or ""))
            if not name or not url or name in seen_names or url in seen_urls:
                continue
            path = url.split("?")[0].split("#")[0]
            if not (path.lower().endswith((".m3u8", ".mp4")) or video.get("type") == "hls"):
                continue
            lines.append((name, url))
            seen_names.add(name)
            seen_urls.add(url)
        return lines

    def detailContent(self, ids, flags=None):
        if isinstance(ids, (list, tuple)):
            aid = str(ids[0]) if ids else ""
        else:
            aid = str(ids or "")
        aid = aid.strip()
        if not re.fullmatch(r"[1-9]\d{0,19}", aid):
            return {"list": []}
        art = self._article(aid)
        if not art:
            return {"list": []}
        players = art["players"]

        # 线路并集（按首次出现顺序）
        line_names = []
        for p in players:
            for name, _u in self._episode_lines(p["video"]):
                if name not in line_names:
                    line_names.append(name)

        vod = {
            "vod_id": aid,
            "vod_name": art["title"][:240],
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
            "vod_play_from": "",
            "vod_play_url": "",
        }
        # 封面：优先 ld+json 中 Article 的 og 图，其次首个播放器的 pic
        poster = ""
        og_prefix = "%s/og/%s/" % (SITE, aid)
        for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                             art["html"], re.S):
            try:
                data = json.loads(m.group(1))
            except Exception:
                continue
            entries = data.get("@graph") if isinstance(data, dict) else None
            if not isinstance(entries, list):
                entries = [data]
            for e in entries:
                if not isinstance(e, dict) or e.get("@type") != "Article":
                    continue
                imgs = e.get("image")
                if not isinstance(imgs, list):
                    imgs = [imgs]
                for im in imgs:
                    cand = im.get("url") if isinstance(im, dict) else im
                    cand = _abs(str(cand or ""), art["url"])
                    if cand.startswith(og_prefix):
                        poster = cand
                        break
                if poster:
                    break
            if poster:
                break
        if not poster and players:
            poster = _abs(str(players[0]["video"].get("pic") or ""), art["url"])
        # ld+json 拿到的已是 og 直链；播放器 pic 是加密 CDN 地址，转成 og 直链
        vod["vod_pic"] = poster if poster.startswith(og_prefix) else _og_pic(aid, poster)

        dm = re.search(r'<meta[^>]*property="og:description"[^>]*>', art["html"])
        if dm:
            vod["vod_content"] = _clean(_attr(dm.group(0), "content"))[:2000]
        pm = re.search(r'<meta[^>]*property="article:published_time"[^>]*>', art["html"])
        if pm:
            d = _attr(pm.group(0), "content")
            if re.match(r"^\d{4}-\d{2}-\d{2}", d):
                vod["vod_remarks"] = d[:10]

        if players and line_names:
            play_url_groups = []
            for _line in line_names:
                eps = ["%s$%s:%s" % (p["name"], aid, p["id"]) for p in players]
                play_url_groups.append("#".join(eps))
            vod["vod_play_from"] = "$$$".join(line_names)
            vod["vod_play_url"] = "$$$".join(play_url_groups)
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        token = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        token = str(token or "")
        _ensure_site()
        aid, _, vid = token.partition(":")
        header = {"User-Agent": UA, "Referer": "%s/archives/%s/" % (SITE, aid), "Origin": SITE}
        empty = {"parse": 0, "url": "", "header": json.dumps(header)}
        if not re.fullmatch(r"[1-9]\d{0,19}", aid or "") or not vid:
            return empty
        video = self._players_cache.get(aid, {}).get(vid)
        if video is None:
            art = self._article(aid)
            if not art:
                return empty
            video = self._players_cache.get(aid, {}).get(vid)
            if video is None:
                return empty
        lines = self._episode_lines(video)
        if not lines:
            return empty
        url = dict(lines).get(flag) or lines[0][1]
        return {"parse": 0, "url": url, "header": json.dumps(header)}

    # ---- 封面解密代理 ----

    def localProxy(self, param):
        _ensure_site()
        u = param.get("url", "") if isinstance(param, dict) else ""
        if not u:
            return [403, "text/plain", b"", None]
        raw = _fetch_bytes(u, headers={"Referer": SITE + "/"})
        if not raw:
            return [404, "text/plain", b"", None]
        mime = _img_mime(raw)
        if mime:
            return [200, mime, raw, None]
        dec = _aes_cbc_decrypt(_COVER_KEY, _COVER_IV, raw)
        mime = _img_mime(dec)
        if mime:
            return [200, mime, dec, None]
        return [200, "application/octet-stream", raw, None]


# ============ 模块级双入口（drpy site 模式 / 旧内核兼容） ============

_SINGLETON = None


def _get_singleton():
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = Spider()
    return _SINGLETON


def homeContent(filter=False):
    return _get_singleton().homeContent(filter)


def homeVideoContent():
    return _get_singleton().homeVideoContent()


def categoryContent(tid, pg="1", filter=True, extend=""):
    return _get_singleton().categoryContent(tid, pg, filter, extend)


def detailContent(ids, flags=None):
    return _get_singleton().detailContent(ids, flags)


def searchContent(key, quick=False, pg="1"):
    return _get_singleton().searchContent(key, quick, pg)


def playerContent(flag, ids, vipFlags=None):
    return _get_singleton().playerContent(flag, ids, vipFlags)


def localProxy(param):
    return _get_singleton().localProxy(param)


if __name__ == "__main__":
    sp = Spider()
    print(json.dumps(sp.homeContent(), ensure_ascii=False)[:300])
    r = sp.categoryContent("home", "1")
    print("home list:", len(r["list"]))
    if r["list"]:
        d = sp.detailContent([r["list"][0]["vod_id"]])
        print(json.dumps(d, ensure_ascii=False)[:600])
        vod = d["list"][0]
        first_ep = vod["vod_play_url"].split("$$$")[0].split("#")[0].split("$", 1)[1]
        first_line = vod["vod_play_from"].split("$$$")[0]
        print("play:", json.dumps(sp.playerContent(first_line, first_ep), ensure_ascii=False)[:400])
