"""腾讯视频 CatVodSpider Python 源（含解析）。

移植自「腾讯视频 · share」页：
- 目录：pbaccess 的 MVLPage（带 page_context 的翻页）与 MbSearch（搜索）
- 详情：node.video.qq.com float_vinfo2，取不到时回退 getPage 卡片
- 剧集：union.video.qq.com 的 idlist 批量接口（JSONP）
- 解析：与爱奇艺源同一套线路，内置 parsesId=5/6/7，baidu.con 密文本地 AES 解包
接口按 CatVodSpider/docs/development.md：init / homeContent / categoryContent /
searchContent / detailContent / playerContent / proxy。
"""

import base64
import json
import re
import threading
import time
from urllib.parse import quote

try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本机无宿主时仍可导入，便于直接用 python 调试
    class BaseSpider:
        pass


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REFERER = "https://v.qq.com/"

CATALOGUE_API = (
    "https://pbaccess.video.qq.com/trpc.multi_vector_layout.mvl_controller."
    "MVLPageHTTPService/getMVLPage?&vversion_platform=2"
)
PAGE_API = (
    "https://pbaccess.video.qq.com/trpc.vector_layout.page_view.PageService/getPage"
    "?video_appid=3000010&vversion_name=8.5.96&vversion_platform=2"
)
SEARCH_API = "https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vplatform=2"
DETAIL_API = "https://node.video.qq.com/x/api/float_vinfo2?cid="
EPS_API = (
    "https://union.video.qq.com/fcgi-bin/data?otype=json&tid=1804&appid=20001238"
    "&appkey=6c03bbe9658448a4&union_platform=1&idlist="
)

# 内置解析：与爱奇艺源同一套线路
PARSE_API = "http://fys.lyyytv.cn/api/index"
PARSE_APPID = "10001"
PARSE_IDS = (5, 6, 7)
PARSE_ROUNDS = 2
PARSE_BACKOFF = 0.3
PARSE_PREFIX = "https://baidu.con/"
PARSE_TTL = 120.0

CHANNELS = (
    ("movie", "电影"),
    ("tv", "电视剧"),
    ("variety", "综艺"),
    ("cartoon", "动漫"),
    ("child", "少儿"),
    ("doco", "纪录片"),
    ("mini_series", "短剧"),
)
CHANNEL_IDS = {
    "movie": "100173",
    "tv": "100113",
    "variety": "100109",
    "cartoon": "100119",
    "child": "100150",
    "doco": "100105",
    "mini_series": "120188",
}
CHANNEL_NAME = {cid: name for cid, name in CHANNELS}
TYPE_CHANNEL = {1: "movie", 2: "tv", 3: "cartoon", 4: "doco", 10: "variety", 106: "child"}

TOKEN_PREFIX = "tx-v1:"
VALID_ID = re.compile(r"^[a-zA-Z0-9]{8,32}$")
ALBUM_ID = re.compile(r"^[a-zA-Z0-9]{15}$")
MEDIA_RE = re.compile(r"\.(?:mp4|m3u8?|flv|avi|mkv|ts|mov|wmv|webm|m4v|mpd)(?:[?#]|$)", re.I)
_SEPARATOR = re.compile(r"[#$]")


# ---------------------------------------------------------------------------
# 网络：宿主 self.net 优先，本机退回 urllib
# ---------------------------------------------------------------------------
_NET = None


def _bind_net(net):
    global _NET
    _NET = net


def _millis(seconds):
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return None
    return int(value * 1000) if value > 0 else None


def _request(url, body=None, headers=None, timeout=20):
    """body 不为 None 时按 JSON POST 发；返回原始文本。"""
    head = {"User-Agent": UA, "Referer": REFERER}
    if headers:
        head.update(headers)
    payload = None
    if body is not None:
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        head.setdefault("Content-Type", "application/json")
        head.setdefault("Origin", "https://v.qq.com")
    if _NET is not None:
        options = {
            "method": "POST" if payload is not None else "GET",
            "headers": head,
            "timeout": _millis(timeout),
            "callTimeout": _millis(timeout),
        }
        if payload is not None:
            options["body"] = payload
        response = _NET.req(url, options)
        if isinstance(response, dict) and response.get("error") is not None:
            raise RuntimeError(str(response.get("error")))
        content = response.get("content") if isinstance(response, dict) else ""
        if isinstance(content, (list, tuple)):
            content = bytes(content).decode("utf-8", errors="replace")
        return content or ""
    import urllib.request

    request = urllib.request.Request(
        url,
        data=payload.encode("utf-8") if payload is not None else None,
        headers=head,
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def _loose_json(text):
    """官方接口有 JSONP（QZOutputJson=…）与 `var xx=` 两种外壳，统一剥掉再解析。"""
    value = (text or "").lstrip("\ufeff").strip()
    if not value:
        raise RuntimeError("接口返回空正文")
    value = re.sub(r"^(?:var\s+)?[\w.$]+\s*=\s*", "", value)
    if value.endswith(";"):
        value = value[:-1]
    match = re.match(r"^[A-Za-z_$][\w.$]*\s*\(", value)
    if match:
        value = value[value.index("(") + 1 : value.rindex(")")]
    try:
        return json.loads(value)
    except ValueError as exc:
        raise RuntimeError("接口响应不是 JSON") from exc


def _api_json(url, body=None, headers=None, timeout=20):
    return _loose_json(_request(url, body, headers, timeout))


def _text(value):
    return re.sub(r"<[^>]*>", "", str(value or "")).replace("&amp;", "&").replace("&nbsp;", " ").strip()


def _full(value):
    url = str(value or "").strip()
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http:"):
        return url.replace("http:", "https:", 1)
    return url if url.startswith("https://") else ""


def _pic(value, size="480_270"):
    url = _full(value)
    if not url:
        return ""
    if size and url.lower().endswith(".jpg"):
        return url[:-4] + "_" + size + ".jpg"
    return url


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _label(params, key):
    """poster 的 latest_mark_label 里带着“更新至N集/评分/VIP”等文字。"""
    raw = params.get("latest_mark_label")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = {}
    if not isinstance(raw, dict):
        return ""
    entry = raw.get(key)
    if isinstance(entry, dict):
        info = entry.get("info")
        if isinstance(info, dict):
            return _text(info.get("text"))
    return ""


# ---------------------------------------------------------------------------
# AES-128-CBC 解密（只用于解析接口的 baidu.con 密文）
# ---------------------------------------------------------------------------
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
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
)
_INV_SBOX = [0] * 256
for _index, _value in enumerate(_SBOX):
    _INV_SBOX[_value] = _index
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _mul(a: int, b: int) -> int:
    result = 0
    for _ in range(8):
        if b & 1:
            result ^= a
        high = a & 0x80
        a = (a << 1) & 0xFF
        if high:
            a ^= 0x1B
        b >>= 1
    return result & 0xFF


def _expand_key(key: bytes) -> list[list[int]]:
    words = [list(key[i * 4 : i * 4 + 4]) for i in range(4)]
    for index in range(4, 44):
        temp = list(words[index - 1])
        if index % 4 == 0:
            temp = [temp[1], temp[2], temp[3], temp[0]]
            temp = [_SBOX[byte] for byte in temp]
            temp[0] ^= _RCON[index // 4 - 1]
        words.append([words[index - 4][i] ^ temp[i] for i in range(4)])
    return words


def _add_key(state, words, round_index):
    for column in range(4):
        for row in range(4):
            state[4 * column + row] ^= words[round_index * 4 + column][row]


def _inv_shift(state):
    origin = list(state)
    for row in range(1, 4):
        for column in range(4):
            state[row + 4 * column] = origin[row + 4 * ((column - row) % 4)]


def _inv_mix(state):
    for column in range(4):
        a0, a1, a2, a3 = state[4 * column : 4 * column + 4]
        state[4 * column] = _mul(a0, 14) ^ _mul(a1, 11) ^ _mul(a2, 13) ^ _mul(a3, 9)
        state[4 * column + 1] = _mul(a0, 9) ^ _mul(a1, 14) ^ _mul(a2, 11) ^ _mul(a3, 13)
        state[4 * column + 2] = _mul(a0, 13) ^ _mul(a1, 9) ^ _mul(a2, 14) ^ _mul(a3, 11)
        state[4 * column + 3] = _mul(a0, 11) ^ _mul(a1, 13) ^ _mul(a2, 9) ^ _mul(a3, 14)


def _decrypt_block(block, words):
    state = list(block)
    _add_key(state, words, 10)
    for round_index in range(9, 0, -1):
        _inv_shift(state)
        for index in range(16):
            state[index] = _INV_SBOX[state[index]]
        _add_key(state, words, round_index)
        _inv_mix(state)
    _inv_shift(state)
    for index in range(16):
        state[index] = _INV_SBOX[state[index]]
    _add_key(state, words, 0)
    return state


def _pure_cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    words = _expand_key(key)
    out = bytearray()
    previous = list(iv)
    for offset in range(0, len(data), 16):
        block = list(data[offset : offset + 16])
        plain = _decrypt_block(block, words)
        out.extend(plain[index] ^ previous[index] for index in range(16))
        previous = block
    return bytes(out)


def _aes_cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    """优先原生实现，宿主没有加密库时退回纯 Python。"""
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return decryptor.update(data) + decryptor.finalize()
    except Exception:
        pass
    try:
        from Crypto.Cipher import AES

        return AES.new(key, AES.MODE_CBC, iv).decrypt(data)
    except Exception:
        pass
    return _pure_cbc_decrypt(key, iv, data)


def _unpad(data: bytes) -> bytes:
    if not data:
        return data
    last = data[-1]
    if 1 <= last <= 16 and last <= len(data) and data[-last:] == bytes([last]) * last:
        return data[:-last]
    return data


def _b64_bytes(value: str) -> bytes:
    text = re.sub(r"\s+", "", value or "")
    if not text:
        return b""
    text = text.replace("-", "+").replace("_", "/")
    if not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", text):
        return b""
    text += "=" * (-len(text) % 4)
    try:
        return base64.b64decode(text)
    except Exception:
        return b""


def _find_url(value, depth=0):
    if not isinstance(value, dict) or depth > 4:
        return ""
    for key in ("url", "playUrl", "link"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return _find_url(value.get("data"), depth + 1)


def _resolve_body(body: str) -> str:
    """接口正文 → 播放地址：JSON 取 url；baidu.con 密文本地解包；否则当明文。"""
    text = (body or "").lstrip("\ufeff").strip()
    if not text:
        return ""
    candidate = text
    if text.startswith("{"):
        try:
            found = _find_url(json.loads(text))
            if found:
                candidate = found
        except ValueError:
            pass
    if candidate.startswith(PARSE_PREFIX):
        rest = candidate[len(PARSE_PREFIX) :]
        if len(rest) <= 16:
            return ""
        key = bytes(ord(char) & 0xFF for char in rest[:16])
        cipher = _b64_bytes(rest[16:])
        if not cipher or len(cipher) % 16:
            return ""
        try:
            plain = _unpad(_aes_cbc_decrypt(key, key, cipher)).decode("utf-8", errors="replace").strip()
        except Exception:
            return ""
        return plain if plain.startswith("http") else ""
    return candidate if candidate.startswith("http") else ""


def _media_format(url: str) -> str:
    if re.search(r"\.m3u8(?:[?#]|$)|mpegurl", url, re.I):
        return "hls"
    if re.search(r"\.mpd(?:[?#]|$)", url, re.I):
        return "mpd"
    return "mp4"


# ---------------------------------------------------------------------------
# 播放 token：把剧集页地址与 vid 编进播放值
# ---------------------------------------------------------------------------
def _encode_token(url, vid, cid):
    payload = json.dumps({"u": url, "v": vid, "c": cid}, ensure_ascii=False, separators=(",", ":"))
    return TOKEN_PREFIX + base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_token(token):
    body = str(token or "")
    if body.startswith(TOKEN_PREFIX):
        body = body[len(TOKEN_PREFIX) :]
    body += "=" * (-len(body) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
    except Exception:
        return "", "", ""
    if not isinstance(payload, dict):
        return "", "", ""
    return str(payload.get("u") or ""), str(payload.get("v") or ""), str(payload.get("c") or "")



# 播放：腾讯自己的播放页，先借全网解析器拿 1080 的现成 m3u8，失败再退官方 getinfo
OX_API = "https://api.oxapi.cn/api/?key=cmVibpN3ufa3Q5Tpcd&url="
OX_PLACEHOLDER = ("傻得，是这个嘛", "yunsuwangzl", "不扣点")
_ox_cache = {}
_qq_cache = {}
_QQ_VID_RE = re.compile(r"/([a-zA-Z0-9]{8,20})\.html")


def _ox_resolve(page_url):
    """全网解析器：v.qq.com 播放页换 1080 m3u8。"""
    page_url = str(page_url or "").strip()
    if not page_url.startswith("http"):
        return ""
    cached = _ox_cache.get(page_url)
    if cached and cached[1] > time.time():
        return cached[0]
    # 解析器支持 &type=4k，能直接换到 3840 的 m3u8；拿不到再退回默认那档
    for suffix in ("&type=4k", ""):
        api = OX_API + quote(page_url, safe="") + suffix
        for attempt in range(2):
            try:
                body = _request(api, None, {"User-Agent": UA, "Referer": REFERER}, 20)
            except Exception:
                body = ""
            text = str(body or "")
            if "解析成功" in text[:300] and not any(x in text for x in OX_PLACEHOLDER):
                hit = re.search(r'"url"\s*:\s*"([^"]+)"', text)
                if hit:
                    url = hit.group(1).replace("\\/", "/")
                    if url.startswith("http"):
                        _ox_cache[page_url] = (url, time.time() + 300)
                        while len(_ox_cache) > 60:
                            _ox_cache.pop(next(iter(_ox_cache)), None)
                        return url
            if attempt == 0:
                time.sleep(0.5)
    _ox_cache[page_url] = ("", time.time() + 60)
    return ""


def _qq_direct(page_url):
    """官方 getinfo 免登录兜底（上限 720P），解析器挂了也不至于点开没反应。"""
    page_url = str(page_url or "").strip()
    cached = _qq_cache.get(page_url)
    if cached and cached[1] > time.time():
        return cached[0]
    hit = _QQ_VID_RE.search(page_url)
    if not hit:
        return ""
    vid = hit.group(1)
    for defn in ("fhd", "shd", "uhd"):
        api = ("https://vv.video.qq.com/getinfo?vids=%s&platform=11001&charge=0&otype=json"
               "&defn=%s&defnpayver=1&spwm=4&defaultfmt=auto&sdtfrom=v1010&referer=v.qq.com"
               % (vid, defn))
        try:
            raw = _request(api, None, {"User-Agent": UA, "Referer": "https://v.qq.com/"}, 12)
        except Exception:
            raw = ""
        raw = str(raw or "").strip()
        if "=" in raw[:20]:
            raw = raw[raw.find("=") + 1:].strip().rstrip(";")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        for item in ((payload.get("vl") or {}).get("vi") or []):
            if not isinstance(item, dict):
                continue
            base = ((item.get("ul") or {}).get("ui") or [{}])[0].get("url", "")
            name = str(item.get("fn") or "")
            key = str(item.get("fvkey") or "")
            if base and name and key:
                url = base + name + "?vkey=" + key
                _qq_cache[page_url] = (url, time.time() + 300)
                while len(_qq_cache) > 60:
                    _qq_cache.pop(next(iter(_qq_cache)), None)
                return url
    return ""


class Spider(BaseSpider):
    def __init__(self):
        self.parse_api = ""
        self.parse_api2 = ""
        self.parse_bid = ""
        self.parse_cache = {}
        self.filter_cache = {}
        self.filter_at = 0.0
        self.filter_lock = threading.Lock()
        self.catalog = {}

    # ---------------- 生命周期 ----------------
    def init(self, extend=""):
        # 绑定宿主网络；ext 可填自定义解析接口：
        # {"parse": "https://xxx/api?vid={vid}", "parse2": "...", "bid": "600"}
        try:
            _bind_net(getattr(self, "net", None))
        except Exception:
            pass
        if isinstance(extend, str) and extend.strip():
            try:
                options = json.loads(extend)
            except ValueError:
                options = None
            if isinstance(options, dict):
                self.parse_api = str(options.get("parse") or "").strip()
                self.parse_api2 = str(options.get("parse2") or "").strip()
                self.parse_bid = str(options.get("bid") or "").strip()
        return None

    def destroy(self):
        self.parse_cache.clear()
        self.catalog.clear()
        self.filter_cache.clear()

    def getName(self):
        return "腾讯视频"

    def isVideoFormat(self, url):
        return bool(MEDIA_RE.search(str(url or "")))

    def manualVideoCheck(self):
        return False

    # ---------------- 目录接口 ----------------
    @staticmethod
    def _filter_params(filters):
        pairs = []
        for key in sorted(filters or {}):
            value = filters[key]
            if value is None:
                continue
            value = str(value)
            if value in ("", "-1") or len(value) > 256:
                continue
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,39}", str(key)):
                continue
            pairs.append("%s=%s" % (quote(str(key), safe=""), quote(value, safe="")))
        return "&".join(pairs)

    def _parse_catalogue(self, payload, cid):
        data = payload.get("data") or {}
        if _int(payload.get("ret")) or not data:
            raise RuntimeError("官网目录暂不可用")
        cards = ((data.get("modules") or {}).get("normal") or {}).get("cards")
        if not isinstance(cards, list):
            raise RuntimeError("官网目录格式已变化")
        groups, items, seen = [], [], set()
        by_key = {}
        for card in cards:
            if not isinstance(card, dict) or card.get("type") != "searchlist_card":
                continue
            children = card.get("children_list") or {}
            for row in ((children.get("filter_card") or {}).get("cards") or []):
                if not isinstance(row, dict) or row.get("type") != "searchlist_filter_card":
                    continue
                params = row.get("params") or {}
                key = str(params.get("filter_key") or params.get("index_item_key") or "")
                value = str(params.get("option_value") if params.get("option_value") is not None else "")
                if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,39}", key) or not params.get("option_name") or len(value) > 256:
                    continue
                group = by_key.get(key)
                if group is None:
                    group = {
                        "key": key,
                        "name": _text(params.get("index_name")) or "筛选",
                        "options": [],
                        "level": _int(params.get("level")),
                    }
                    by_key[key] = group
                    groups.append(group)
                if any(option["value"] == value for option in group["options"]):
                    continue
                name = _text(params.get("option_name"))
                if str(params.get("is_default_val")) == "1" and value == "-1":
                    name = "全部"
                group["options"].append({"name": name, "value": value})
            for row in ((children.get("poster_card") or {}).get("cards") or []):
                if not isinstance(row, dict) or row.get("type") != "searchlist_poster_card":
                    continue
                params = row.get("params") or {}
                album = str(params.get("cid") or "")
                if not ALBUM_ID.fullmatch(album) or str(params.get("item_type") or "2") != "2":
                    continue
                if album in seen or not _text(params.get("title")):
                    continue
                seen.add(album)
                score = _label(params, "4")
                items.append(
                    {
                        "vod_id": album,
                        "vod_name": _text(params.get("title")),
                        "vod_pic": _pic(params.get("new_pic_vt") or params.get("new_pic_hz"), "390_520"),
                        "vod_year": _text(params.get("year")),
                        "vod_remarks": _label(params, "3"),
                        "vod_content": _text(params.get("second_title") or params.get("sub_title")),
                        "_score": score if re.fullmatch(r"\d{1,2}(?:\.\d)?", score or "") else "",
                        "_vip": 1 if "VIP" in _label(params, "2") else 0,
                    }
                )
        groups.sort(key=lambda group: group["level"])
        return {"items": items, "groups": groups, "context": data.get("page_context"),
                "end": not (str(data.get("has_next_page")).lower() in ("true", "1"))}

    def _catalogue_fetch(self, cid, filters, context):
        params = self._filter_params(filters)
        payload = {"page_params": {"channel_id": CHANNEL_IDS[cid], "filter_params": params,
                                   "page_id": "channel_list", "page_type": "operation"}}
        if context:
            payload["page_context"] = context
        return self._parse_catalogue(_api_json(CATALOGUE_API, payload, timeout=20), cid)

    def _catalogue_state(self, cid, filters, page):
        key = cid + "?" + self._filter_params(filters)
        state = self.catalog.get(key)
        if state is None or (page == 1 and time.time() - state["at"] > 180):
            state = {"at": time.time(), "pages": {}, "next": 1, "context": None, "end": False, "seen": set()}
            self.catalog[key] = state
        if len(self.catalog) > 16:
            for stale in list(self.catalog)[: len(self.catalog) - 16]:
                if stale != key:
                    self.catalog.pop(stale, None)
        if page in state["pages"]:
            return state["pages"][page]
        if state["end"] and page > state["next"]:
            return []
        if page < state["next"]:
            return state["pages"].get(page, [])
        while state["next"] <= page:
            target = state["next"]
            items, groups = [], []
            attempt, ended = 0, False
            while attempt < 3 and not items and not ended:
                attempt += 1
                result = self._catalogue_fetch(cid, filters, state["context"])
                groups = result["groups"] or groups
                fresh = [row for row in result["items"] if row["vod_id"] not in state["seen"]]
                items = fresh
                ended = result["end"] or result["context"] == state["context"]
                state["context"] = result["context"]
            state["end"] = ended
            if not items and not ended:
                raise RuntimeError("官网暂未返回新的影片")
            for row in items:
                state["seen"].add(row["vod_id"])
            state["pages"][target] = items
            state["next"] = target + 1
            if ended and target < page:
                return []
            if not items and target < page:
                return []
            if groups:
                state["groups"] = groups
        return state["pages"].get(page, [])

    def _filter_groups(self):
        with self.filter_lock:
            if self.filter_cache and time.time() - self.filter_at < 300:
                return self.filter_cache
        result = {}

        def work(cid):
            try:
                return cid, self._catalogue_fetch(cid, {}, None).get("groups") or []
            except Exception:
                return cid, []

        # 用线程池控制并发，单路失败不影响其它频道
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=4) as pool:
            for cid, groups in pool.map(work, [cid for cid, _n in CHANNELS]):
                result[cid] = groups
        with self.filter_lock:
            self.filter_cache = result
            self.filter_at = time.time()
        return result

    # ---------------- 首页与分类 ----------------
    def homeContent(self, filter):
        classes = [{"type_id": cid, "type_name": name} for cid, name in CHANNELS]
        filters = {}
        if filter:
            groups = self._filter_groups()
            for cid, _name in CHANNELS:
                rows = groups.get(cid) or []
                if not rows:
                    continue
                filters[cid] = [
                    {"key": row["key"], "name": row["name"],
                     "value": [{"n": option["name"], "v": option["value"]} for option in row["options"]]}
                    for row in rows
                ]
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        try:
            cs = (self.homeContent(False).get('class') or [])
            tid = ''
            for c in cs:
                if c.get('type_name') in ('电视剧', '电视'):
                    tid = c.get('type_id') or ''
                    break
            if not tid:
                tid = (cs[1].get('type_id') if len(cs) > 1
                       else (cs[0].get('type_id') if cs else ''))
            if not tid:
                return {'list': []}
            r = self.categoryContent(tid, '1', False, {})
            return {'list': (r.get('list') or [])[:30]}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        cid = str(tid or "").strip()
        if cid not in CHANNEL_IDS:
            cid = "movie"
        page = max(1, _int(str(pg or "").strip(), 1))
        ext = {}
        if isinstance(extend, dict):
            ext = dict(extend)
        elif isinstance(extend, str) and extend.strip():
            try:
                parsed = json.loads(extend)
            except ValueError:
                parsed = {}
            if isinstance(parsed, dict):
                ext = parsed
        if isinstance(filter, dict) and filter:
            for key, value in filter.items():
                if key not in ext and value not in (None, ""):
                    ext[key] = value
        items = self._catalogue_state(cid, ext, page)
        out = []
        for row in items:
            vod = {key: value for key, value in row.items() if not key.startswith("_")}
            remark = row.get("vod_remarks") or ""
            if row.get("_score"):
                remark = (row["_score"] + "分 " + remark).strip()
            if row.get("_vip") and "VIP" not in remark:
                remark = ("VIP " + remark).strip()
            vod["vod_remarks"] = remark
            out.append(vod)
        return {
            "page": page,
            "pagecount": page + 1 if out else page,
            "limit": len(out),
            "total": len(out),
            "list": out,
        }

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick=False, pg="1"):
        keyword = str(key or "").strip() or "热门"
        page = max(1, _int(str(pg or "").strip(), 1))
        body = {
            "version": "25042201", "clientType": 1, "filterValue": "", "uuid": "tx-tv-%d" % int(time.time()),
            "retry": 0, "query": keyword, "pagenum": page - 1, "isPrefetch": True, "pagesize": 30,
            "queryFrom": 0, "searchDatakey": "", "transInfo": "", "isneedQc": True, "preQid": "",
            "adClientInfo": "",
            "extraInfo": {"isNewMarkLabel": "1", "multi_terminal_pc": "1", "themeType": "1",
                          "sugRelatedIds": "{}", "appVersion": ""},
        }
        payload = {}
        # 这个搜索接口偶发空回包，重试一次基本就回来
        for attempt in range(2):
            body["uuid"] = "tx-tv-%d-%d" % (int(time.time()), attempt)
            try:
                payload = _api_json(SEARCH_API, body, {"Origin": "https://v.qq.com"}, 20)
            except Exception:
                payload = {}
            if ((payload.get("data") or {}).get("normalList") or {}).get("itemList"):
                break
            time.sleep(0.4)
        data = payload.get("data") or {}
        # normalList 是真正的搜索结果，areaBoxList 是推荐位，排在后面
        rows = []
        for row in ((data.get("normalList") or {}).get("itemList") or []):
            rows.append((row, 0))
        for box in (data.get("areaBoxList") or []):
            for row in (box.get("itemList") or []):
                rows.append((row, 1))
        items, seen = [], set()
        for entry, origin in rows:
            if not isinstance(entry, dict):
                continue
            info = entry.get("videoInfo")
            doc = entry.get("doc") or {}
            if not isinstance(info, dict):
                continue
            album = str(doc.get("id") or "")
            sites = [site for site in (info.get("playSites") or []) + (info.get("episodeSites") or []) if isinstance(site, dict)]
            qq_sites = [site for site in sites if site.get("enName") == "qq"]
            if not info.get("coverDoc") or not VALID_ID.fullmatch(album) or (sites and not qq_sites):
                continue
            if album in seen:
                continue
            seen.add(album)
            name = _text(info.get("title"))
            items.append(
                {
                    "vod_id": album,
                    "vod_name": name,
                    "vod_pic": _pic(info.get("imgUrl"), "390_520"),
                    "vod_year": str(info.get("year") or ""),
                    "vod_remarks": _text(info.get("episodeUpdated") or info.get("secondLine")),
                    "vod_content": _text(info.get("descrip") or info.get("subTitle")),
                    # 排序用：短视频/切片排在剧集之后，标题命中关键词的排前面
                    "_src": origin,
                    "_clip": 0 if _int(info.get("videoType")) in TYPE_CHANNEL else 1,
                    "_hit": 0 if keyword.replace(" ", "") in name.replace(" ", "") else 1,
                    "_exact": 0 if name.replace(" ", "") == keyword.replace(" ", "") else 1,
                }
            )
        if items:
            items.sort(key=lambda item: (item["_src"], item["_exact"], item["_hit"], item["_clip"]))
            items = [{key: value for key, value in item.items() if not key.startswith("_")} for item in items]
        return {
            "page": page,
            "pagecount": page + 1 if items else page,
            "limit": len(items),
            "total": len(items),
            "list": items,
        }

    # ---------------- 详情 ----------------
    def _page_detail(self, cid, context=None):
        payload = {
            "page_params": {"req_from": "web_vsite", "cid": cid, "vid": "",
                            "is_pc_new_detail_page": "0", "is_from_web_flyflow": "1",
                            "new_mark_label_enabled": "1"},
            "page_bypass_params": {"params": {"caller_id": "3000010", "platform_id": "2"},
                                   "scene": "desk_detail", "app_version": ""},
            "page_context": context or {},
        }
        cards = ((_api_json(PAGE_API, payload, timeout=20).get("data") or {}).get("CardList")) or []
        intro, episodes, tabs = {}, [], []
        for card in cards:
            if not isinstance(card, dict):
                continue
            children = card.get("children_list") or {}
            params = []
            for key in sorted(children, key=lambda item: _int(item)):
                for row in ((children[key] or {}).get("cards") or []):
                    if isinstance(row, dict) and row.get("params"):
                        params.append(row["params"])
            if card.get("type") == "pc_introduction" and params:
                intro = params[0]
            elif card.get("type") == "pc_web_episode_list":
                episodes.extend(params)
                try:
                    tabs = json.loads((card.get("params") or {}).get("tabs") or "[]")
                except ValueError:
                    tabs = []
        return intro, episodes, tabs

    def _episode_fields(self, vids):
        fields, pending = {}, [vid for vid in vids if vid]
        for start in range(0, len(pending), 30):
            batch = pending[start : start + 30]
            try:
                payload = _api_json(EPS_API + ",".join(batch), timeout=15)
            except Exception:
                continue
            for row in (payload.get("results") or []):
                info = row.get("fields") if isinstance(row, dict) else None
                if isinstance(info, dict) and VALID_ID.fullmatch(str(info.get("vid") or "")):
                    fields[info["vid"]] = info
        return fields

    def detailContent(self, ids):
        album = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        album = album.replace(TOKEN_PREFIX, "")
        if not VALID_ID.fullmatch(album):
            return {"list": []}
        detail, vids, clips, intro = {}, [], [], {}
        try:
            payload = _api_json(DETAIL_API + quote(album), timeout=20)
            core = payload.get("c") or {}
            if core.get("title"):
                detail = {
                    "name": _text(core.get("title")),
                    "year": str(core.get("year") or ""),
                    "channel": TYPE_CHANNEL.get(_int(core.get("type")), "movie"),
                    "pic": _full(core.get("pic")),
                    "content": _text(core.get("description")),
                    "focus": _text(payload.get("rec")),
                    "actors": [item for item in _flatten(payload.get("nam"))],
                    "vids": [vid for vid in (core.get("video_ids") or []) if VALID_ID.fullmatch(str(vid))],
                    "clips": [vid for vid in (core.get("clips_ids") or []) if VALID_ID.fullmatch(str(vid))],
                }
        except Exception:
            detail = {}
        if not detail:
            try:
                intro, episodes, tabs = self._page_detail(album)
                for tab in tabs or []:
                    context = tab.get("page_context") if isinstance(tab, dict) else None
                    if not context:
                        continue
                    if isinstance(context, str):
                        try:
                            context = json.loads(context)
                        except ValueError:
                            continue
                    try:
                        extra = self._page_detail(album, context)[1]
                        episodes.extend(extra)
                    except Exception:
                        continue
                seen = set()
                for row in episodes:
                    vid = str(row.get("vid") or "")
                    if not VALID_ID.fullmatch(vid) or vid in seen:
                        continue
                    seen.add(vid)
                    (clips if str(row.get("is_trailer")) == "1" else vids).append(vid)
                detail = {
                    "name": _text(intro.get("title") or intro.get("mod_title")),
                    "year": str(intro.get("cover_year") or ""),
                    "channel": "tv",
                    "pic": _full(intro.get("new_pic_vt")),
                    "content": _text(intro.get("cover_description")),
                    "focus": _text(intro.get("short_description")),
                    "actors": [],
                    "vids": vids,
                    "clips": clips,
                }
            except Exception:
                return {"list": []}
        main_vids = detail.get("vids") or []
        clip_vids = detail.get("clips") or []
        # 官方 clips_ids 混着上千条预告/切片，剧集表只放正片；正片为空才退回花絮
        if not main_vids:
            main_vids, clip_vids = clip_vids, []
        fields = self._episode_fields(main_vids)
        episodes = []
        for index, vid in enumerate(main_vids):
            info = fields.get(vid) or {}
            single = len(main_vids) == 1
            title = _text(info.get("title")) or ("正片" if single else "第 %d 集" % (index + 1))
            episodes.append({"vid": vid, "title": title, "sub": _text(info.get("desc"))})
        if not episodes:
            return {"list": []}
        play_url = "#".join(
            "%s$%s" % (_episode_title(item, index), _encode_token(_video_url(album, item["vid"]), item["vid"], album))
            for index, item in enumerate(episodes)
        )
        return {
            "list": [
                {
                    "vod_id": album,
                    "vod_name": detail.get("name") or "",
                    "vod_pic": _pic(detail.get("pic"), "579_772"),
                    "vod_year": detail.get("year") or "",
                    "vod_area": "",
                    "vod_actor": ",".join(detail.get("actors") or [])[:200],
                    "vod_director": "",
                    "vod_content": detail.get("content") or detail.get("focus") or "",
                    "vod_remarks": detail.get("focus") or "",
                    "vod_play_from": "腾讯视频",
                    "vod_play_url": play_url,
                }
            ]
        }

    # ---------------- 播放 ----------------
    def _custom_parse_url(self, template, url, vid):
        target = str(template)
        if "{url}" in target:
            target = target.replace("{url}", quote(url, safe=""))
        elif "{vid}" not in target:
            target += ("&" if "?" in target else "?") + "url=" + quote(url, safe="")
        if "{vid}" in target:
            target = target.replace("{vid}", quote(vid, safe=""))
        elif vid and "vid=" not in target:
            target += ("&" if "?" in target else "?") + "vid=" + quote(vid, safe="")
        bid = self.parse_bid or "600"
        if "{bid}" in target:
            target = target.replace("{bid}", quote(bid, safe=""))
        elif "bid=" not in target:
            target += ("&" if "?" in target else "?") + "bid=" + quote(bid, safe="")
        return target

    def _builtin_parse(self, url):
        cached = self.parse_cache.get(url)
        if cached and cached[1] > time.time():
            return cached[0]
        last_error = ""
        for round_index in range(PARSE_ROUNDS):
            if round_index:
                time.sleep(round_index * PARSE_BACKOFF)
            for parses_id in PARSE_IDS:
                api = "%s?parsesId=%d&appid=%s&videoUrl=%s" % (
                    PARSE_API, parses_id, PARSE_APPID, quote(url, safe=""),
                )
                try:
                    body = _request(api, None, None, 12)
                except Exception as exc:
                    last_error = str(exc)
                    continue
                if not body or "System Error" in body[:2000]:
                    continue
                result = _resolve_body(body)
                if result:
                    self.parse_cache[url] = (result, time.time() + PARSE_TTL)
                    while len(self.parse_cache) > 24:
                        self.parse_cache.pop(next(iter(self.parse_cache)), None)
                    return result
        raise RuntimeError("内置解析未取到播放地址" + ("（%s）" % last_error if last_error else ""))

    def playerContent(self, flag, id, vipFlags=None):
        url, vid, album = _decode_token(id)
        candidate = str(id or "").strip()
        if not url:
            if candidate.startswith(("http://", "https://", "//")):
                url = _full(candidate)
            elif VALID_ID.fullmatch(candidate):
                vid = candidate
                url = _video_url("", vid)
        if not url:
            return {"parse": 1, "jx": 0, "url": REFERER, "header": {"User-Agent": UA}}
        header = {"User-Agent": UA, "Referer": REFERER}
        for template in (self.parse_api, self.parse_api2):
            if not template:
                continue
            try:
                api = self._custom_parse_url(template, url, vid)
                text = _request(api, None, header, 15)
                found = _resolve_body(text)
                if not found:
                    match = re.search(r"https?://[^\s\"'<>\\]+\.(?:m3u8|mp4|flv)[^\s\"'<>\\]*", text)
                    found = match.group(0) if match else ""
                if found:
                    return {"parse": 0, "jx": 0, "url": found, "header": header, "format": _media_format(found)}
                if "#EXTM3U" in text:
                    return {"parse": 0, "jx": 0, "url": api, "header": header, "format": "hls"}
            except Exception:
                continue
        found = ""
        try:
            found = _ox_resolve(url)
        except Exception:
            found = ""
        if found:
            return {"parse": 0, "jx": 0, "url": found, "header": header,
                    "format": _media_format(found)}
        try:
            found = _qq_direct(url)
        except Exception:
            found = ""
        if found:
            return {"parse": 0, "jx": 0, "url": found, "header": header,
                    "format": _media_format(found)}
        try:
            found = self._builtin_parse(url)
        except Exception as exc:
            return {"parse": 0, "jx": 0, "url": url, "header": header, "msg": str(exc)}
        return {"parse": 0, "jx": 0, "url": found, "header": header, "format": _media_format(found)}

    # ---------------- 本机代理 ----------------
    def proxy(self, params):
        params = params or {}
        target = str(params.get("url") or params.get("u") or "").strip()
        if not target:
            return [404, "text/plain; charset=utf-8", b"missing url", {}]
        if not target.startswith(("http://", "https://")):
            return [403, "text/plain; charset=utf-8", b"bad url", {}]
        headers = {"User-Agent": UA, "Referer": REFERER}
        try:
            body = _request(target, None, headers, 20).encode("utf-8")
        except Exception as exc:
            return [502, "text/plain; charset=utf-8", str(exc).encode("utf-8"), {}]
        mime = "application/vnd.apple.mpegurl" if target.split("?")[0].endswith(".m3u8") else "text/plain; charset=utf-8"
        return [200, mime, body, headers]


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _flatten(value):
    out = []
    for item in value or []:
        if isinstance(item, (list, tuple)):
            out.extend(_flatten(item))
        elif isinstance(item, str) and item.strip():
            out.append(_text(item))
    return out


def _video_url(album, vid):
    if album and VALID_ID.fullmatch(album):
        return "https://v.qq.com/x/cover/%s/%s.html" % (album, vid)
    return "https://v.qq.com/x/page/%s.html" % vid


def _episode_title(item, index):
    title = _SEPARATOR.sub(" ", str(item.get("title") or "")).strip()
    if len(title) > 40:
        title = title[:40] + "…"
    order = "%02d" % (index + 1)
    return ("%s %s" % (order, title)).strip()

# ==================== 小蜜蜂线路桥（替换官方平台自有线路） ====================
import urllib.request as _xrq
import urllib.parse as _xup
import json as _xjs

_XMF_HOST = 'https://www.xmfyy.com'
_XMFUA = ('Mozilla/5.0 (Linux; Android 12; Pixel 5) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
_XMF_LINES = ['全网·蓝光4K【推荐】', '小酷·4K', '河豚·蓝光4K', '橘汁·自建4K', '花卷·夸克无限4K']
_XV = {}


def _xmf_get(u, ref=None):
    r = _xrq.Request(u, headers={
        'User-Agent': _XMFUA,
        'Referer': ref or (_XMF_HOST + '/'),
        'Accept-Encoding': 'identity'})
    return _xrq.urlopen(r, timeout=10).read().decode('utf-8', 'ignore')


def _xmf_vid(nm):
    if not nm:
        return ''
    if nm in _XV:
        return _XV[nm]
    vid = ''
    try:
        h = _xmf_get('%s/search?keyword=%s&sort=hits&page=1'
                     % (_XMF_HOST, _xup.quote(nm)))
        m = re.search(r'href="/detail/(\d+)\.html"', h)
        if m:
            vid = m.group(1)
    except Exception:
        vid = ''
    _XV[nm] = vid
    return vid


_YT_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/ytpro.py')
_YT_OBJ = {'o': None}
_YT_D = {}


def _yt_obj():
    if _YT_OBJ['o'] is not None:
        return _YT_OBJ['o'] or None
    _YT_OBJ['o'] = False
    try:
        src = _xmf_get(_YT_URL)
        ns = {'__name__': 'yt_emb'}
        exec(compile(src, 'yt_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _YT_OBJ['o'] = o
        return o
    except Exception:
        return None


def _yt_lines(name):
    if name in _YT_D:
        return _YT_D[name]
    yt = _yt_obj()
    if not yt or not name:
        return None
    try:
        r = yt.searchContent(name, False, '1') or {}
        cands = r.get('list') or []

        def _k(t):
            t = re.sub(r'[（(].*?[）)]', '', str(t or ''))
            t = re.sub(r'第[一二三四五六七八九十\d]+[季部篇]', '', t)
            return re.sub(r'[\s·\-—:：]', '', t).lower()

        key = _k(name)
        best = None
        for it in cands[:10]:
            if _k(it.get('vod_name')) == key:
                best = it
                break
        if best is None and key:
            for it in cands[:10]:
                a = _k(it.get('vod_name'))
                if a and (key in a or a in key):
                    best = it
                    break
        if best is None and cands:
            best = cands[0]
        if not best:
            return None
        d = (yt.detailContent([best.get('vod_id')]) or {}).get('list') or [{}]
        v = d[0]
        froms = (v.get('vod_play_from') or '').split('$$$')
        urls = (v.get('vod_play_url') or '').split('$$$')
        out = [(f, u) for f, u in zip(froms, urls)
               if f and u and '1080' not in str(f)]
        if out:
            _YT_D[name] = out
        return out or None
    except Exception:
        return None


def _yt_play(name, ep, li, want=''):
    lines = _yt_lines(name)
    if not lines:
        return None
    pick = None
    if want:
        for f, u in lines:
            if want in str(f):
                pick = (f, u)
                break
    if pick is None:
        try:
            pick = lines[(int(li) - 1) % len(lines)]
        except Exception:
            pick = lines[0]
    f, u = pick
    segs = [s for s in str(u).split('#') if s]
    if not segs:
        return None
    _epi = int(ep)
    if _epi < 1 or _epi > len(segs):
        return None
    k = _epi - 1
    seg = segs[k].split('$', 1)[-1]
    yt = _yt_obj()
    if not yt:
        return None
    try:
        r = yt.playerContent(f, seg, None) or {}
        if str(r.get('url') or '').startswith('http'):
            r.setdefault('parse', 0)
            r.setdefault('jx', 0)
            return r
    except Exception:
        pass
    return None


_MINO_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
             'gaijinxiang/wmz-five-src/main/src/mino_lib.py')
_MINO_OBJ = {'o': None}
_MINO_D = {}


def _mino_obj():
    if _MINO_OBJ['o'] is not None:
        return _MINO_OBJ['o'] or None
    _MINO_OBJ['o'] = False
    try:
        src = _xmf_get(_MINO_URL)
        ns = {'__name__': 'mino_emb'}
        exec(compile(src, 'mino_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _MINO_OBJ['o'] = o
        return o
    except Exception:
        return None


def _mino_lines(name):
    if name in _MINO_D:
        return _MINO_D[name]
    o = _mino_obj()
    if not o or not name:
        return None
    try:
        r = o.searchContent(name, False, '1') or {}
        best = None
        for it in (r.get('list') or [])[:6]:
            if str(it.get('vod_name') or '').strip() == name:
                best = it
                break
        if best is None and (r.get('list') or []):
            best = r['list'][0]
        if not best:
            return None
        d = (o.detailContent([best.get('vod_id')]) or {}).get('list') or [{}]
        v = d[0]
        froms = (v.get('vod_play_from') or '').split('$$$')
        urls = (v.get('vod_play_url') or '').split('$$$')
        out = [(f, u) for f, u in zip(froms, urls) if f and u]
        if out:
            _MINO_D[name] = out
        return out or None
    except Exception:
        return None


def _mino_play(name, ep, li, lname='', idx=None):
    lines = _mino_lines(name)
    if not lines:
        return None
    idx = (int(idx) if idx is not None else (int(li) - 3)) % len(lines)
    f, u = lines[idx]
    segs = [s for s in str(u).split('#') if s]
    if not segs:
        return None
    _epi = int(ep)
    if _epi < 1 or _epi > len(segs):
        return None
    k = _epi - 1
    seg = segs[k].split('$', 1)[-1]
    o = _mino_obj()
    try:
        r = o.playerContent(f, seg, None) or {}
        if str(r.get('url') or '').startswith('http'):
            r.setdefault('parse', 0)
            r.setdefault('jx', 0)
            return r
    except Exception:
        pass
    return None


_JZ_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/jz4k.py')
_JZ_OBJ = {'o': None}
_JZ_D = {}


def _jz_obj():
    if _JZ_OBJ['o'] is not None:
        return _JZ_OBJ['o'] or None
    _JZ_OBJ['o'] = False
    try:
        src = _xmf_get(_JZ_URL)
        ns = {'__name__': 'jz_emb'}
        exec(compile(src, 'jz_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _JZ_OBJ['o'] = o
        return o
    except Exception:
        return None


def _jz_lines(name):
    if name in _JZ_D:
        return _JZ_D[name]
    o = _jz_obj()
    if not o or not name:
        return None
    try:
        r = o.searchContent(name, False, '1') or {}
        cands, soft = [], []
        for it in (r.get('list') or [])[:10]:
            nm = str(it.get('vod_name') or '').strip()
            if nm == name:
                cands.append(it)
            elif nm.startswith(name) and len(nm) - len(name) <= 4:
                soft.append(it)
        for it in (cands + soft)[:6]:
            try:
                d = (o.detailContent([it.get('vod_id')]) or {}).get('list') or [{}]
                v = d[0]
            except Exception:
                continue
            froms = (v.get('vod_play_from') or '').split('$$$')
            urls = (v.get('vod_play_url') or '').split('$$$')
            out = [(f, u) for f, u in zip(froms, urls) if f and u]
            if not out:
                continue
            if any('4K' in f.upper() for f, _u in out):
                _JZ_D[name] = out
                return out
            if not soft and it in cands:
                continue
        # 一条 4K 都没有：退而取同名第一条，链上还有片帝兜底
        for it in (cands + soft)[:3]:
            try:
                d = (o.detailContent([it.get('vod_id')]) or {}).get('list') or [{}]
                v = d[0]
            except Exception:
                continue
            froms = (v.get('vod_play_from') or '').split('$$$')
            urls = (v.get('vod_play_url') or '').split('$$$')
            out = [(f, u) for f, u in zip(froms, urls) if f and u]
            if out:
                _JZ_D[name] = out
                return out
        return None
    except Exception:
        return None


_JZ_LIVE = {}


def _jz_ok(url):
    """橘子4K 播链探活：m3u8 要能读到 3840/2160p，mp4 要拉到 ftyp；否则换下一条，不转圈"""
    u = str(url or '')
    if not u.startswith('http'):
        return False
    if u in _JZ_LIVE:
        return _JZ_LIVE[u]
    ok = False
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'okhttp/3.12.0', 'Range': 'bytes=0-4095'})
        with urllib.request.urlopen(req, timeout=14) as r:
            head = r.read(4096) or b''
        if head.startswith(b'#EXTM3U'):
            txt = head.decode('utf-8', 'ignore')
            ok = bool(re.search(r'RESOLUTION=\d+x(2[1-9]\d\d|[3-9]\d\d\d)|3840x2160|2160p', txt, re.I))
        else:
            ok = head[4:8] == b'ftyp'
    except Exception:
        ok = False
    if len(_JZ_LIVE) > 200:
        _JZ_LIVE.clear()
    _JZ_LIVE[u] = ok
    return ok


def _jz_play(name, ep, pref='自建4K-4'):
    lines = _jz_lines(name)
    if not lines:
        return None
    order = []
    for want in (pref, '自建4K-4', '自建4K-3', '自建4K-2', '自建4K'):
        for f, u in lines:
            if f == want and (f, u) not in order:
                order.append((f, u))
    for f, u in lines:
        if '4K' in f.upper() and 'JD4K' not in f and (f, u) not in order:
            order.append((f, u))
    o = _jz_obj()
    for f, u in order:
        segs = [s for s in str(u).split('#') if s]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            r = o.playerContent(f, seg, None) or {}
            url = str(r.get('url') or '')
            if url.startswith('http') and len(url) > 25 and 'iqiyi.com' not in url \
                    and (f == '自建4K-4' or _jz_ok(url)):
                r.setdefault('parse', 0)
                r.setdefault('jx', 0)
                return r
        except Exception:
            continue
    return None



_PD_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/pd4k.py')
_PD_OBJ = {'o': None}
_PD_D = {}


def _pd_obj():
    if _PD_OBJ['o'] is not None:
        return _PD_OBJ['o'] or None
    _PD_OBJ['o'] = False
    try:
        src = _xmf_get(_PD_URL)
        ns = {'__name__': 'pd_emb'}
        exec(compile(src, 'pd_emb.py', 'exec'), ns)
        o = ns['Pd']()
        _PD_OBJ['o'] = o
        return o
    except Exception:
        return None


def _pd_lines(name):
    if name in _PD_D:
        return _PD_D[name]
    o = _pd_obj()
    if not o or not name:
        return None
    try:
        vid = o.search(name)
        if not vid:
            return None
        froms, urls = o.lines(vid)
        out = [(f, u) for f, u in zip(froms, urls) if f and u]
        if out:
            _PD_D[name] = out
        return out or None
    except Exception:
        return None


def _pd_play(name, ep):
    lines = _pd_lines(name)
    if not lines:
        return None
    order = []
    for want in ('4K官方', '官方'):
        for f, u in lines:
            if want in f and '专享' not in f and (f, u) not in order:
                order.append((f, u))
    for f, u in lines:
        if '4K' in f.upper() and '专享' not in f and (f, u) not in order:
            order.append((f, u))
    o = _pd_obj()
    for f, u in order:
        segs = [s for s in str(u).split('#') if s]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        eid = segs[k].split('$', 1)[-1]
        if '@@' not in eid:
            continue
        tok, lid = eid.split('@@', 1)
        try:
            url = o.play(tok, lid)
            if url.startswith('http') and len(url) > 25:
                return {'parse': 0, 'url': url, 'jx': 0,
                        'header': {'User-Agent': o.ua}}
        except Exception:
            continue
    return None


_HJ_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/quark_huajuan.py')
_HJ_OBJ = {'o': None}


def _hj_obj():
    if _HJ_OBJ['o'] is not None:
        return _HJ_OBJ['o'] or None
    _HJ_OBJ['o'] = False
    try:
        src = _xmf_get(_HJ_URL)
        ns = {'__name__': 'hj_emb'}
        exec(compile(src, 'hj_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _HJ_OBJ['o'] = o
        return o
    except Exception:
        return None


_HJ_D = {}
_HJ_TTL = 180


def _hj_detail(nm):
    """花卷详情按片名缓存：返回 (对象, 线路名列表, 各线路选集串)"""
    now = time.time()
    c = _HJ_D.get(nm)
    if c and now - c[0] < _HJ_TTL:
        return c[1], c[2], c[3]
    o = _hj_obj()
    if not o:
        return None, [], []
    cands = [nm]
    m = re.search(r'《([^》]{1,30})》', nm)
    if m:
        cands.append(m.group(1).strip())
    t = re.split(r'[，,。：:！!？?\s]+', nm)[0].strip()
    if t and t not in cands:
        cands.append(t)
    lst = []
    for cn in cands:
        try:
            r = o.searchContent(cn, False, '1')
        except Exception:
            r = None
        if isinstance(r, dict) and (r.get('list') or []):
            lst = r.get('list') or []
            break
    if not lst:
        _HJ_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    pick = None
    for it in lst[:6]:
        if re.sub(r'\s+', '', str(it.get('vod_name') or '')) == key:
            pick = it
            break
    if pick is None:
        pick = lst[0]
    try:
        d = o.detailContent([pick['vod_id']]) or {}
        v = (d.get('list') or [None])[0]
    except Exception:
        v = None
    if not v:
        _HJ_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_HJ_D) > 40:
        _HJ_D.clear()
    _HJ_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _hj_line_list(nm):
    """花卷：[(显示名, 线路下标, 集数)] 名称统一为 花卷·夸克无限4K"""
    o, frs, urs = _hj_detail(nm)
    out = []
    if not frs:
        return out
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if not n:
            continue
        tail = ('#%d' % (i + 1)) if multi else ''
        out.append(('花卷·夸克无限4K%s' % tail, i, n))
    return out
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if not n:
            continue
        base = re.sub(r'\s+', '', str(f)) or '夸克无限'
        tail = ''
        if multi and ('#' not in base and '第' not in base):
            tail = '#%d' % (i + 1)
        label = '花卷·%s%s' % (base, tail)
        out.append((label, i, n))
    return out


def _hj_play_idx(nm, ep, idx=None):
    o, frs, urs = _hj_detail(nm)
    if not frs:
        return None
    cand = []
    if idx is not None and 0 <= idx < len(frs):
        cand = [(frs[idx], urs[idx] if idx < len(urs) else '')]
    if not cand or not str(cand[0][1]):
        best = None
        for f, u in zip(frs, urs):
            n = len([x for x in str(u).split('#') if x])
            if n and (best is None or n > best[0]):
                best = (n, f, u)
        if not best:
            return None
        cand = [(best[1], best[2])]
    for f, u in cand:
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None


def _hj_play(nm, ep):
    """花卷·夸克无限（只走花卷自家源）"""
    return _hj_play_idx(nm, ep, None)



_SX_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/webshare_sx.py')
_SX_OBJ = {'o': None}
_SX_D = {}
_SX_DOWN = [0.0]


def _sx_obj():
    if _SX_OBJ['o'] is not None:
        return _SX_OBJ['o'] or None
    _SX_OBJ['o'] = False
    try:
        src = _xmf_get(_SX_URL)
        ns = {'__name__': 'sx_emb'}
        exec(compile(src, 'sx_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _SX_OBJ['o'] = o
        return o
    except Exception:
        return None


def _sx_det(nm):
    """双星详情（按片名缓存 180s）：(对象, 线路名, 选集串)"""
    now = time.time()
    c = _SX_D.get(nm)
    if c and now - c[0] < 180:
        return c[1], c[2], c[3]
    # 双星整站 503 时，10 分钟内直接跳过，避免每次详情页都干等十几秒
    if now - _SX_DOWN[0] < 600:
        return None, [], []
    o = _sx_obj()
    if not o:
        return None, [], []
    _t0 = now
    try:
        r = o.searchContent(nm, False, '1') or {}
    except Exception:
        return None, [], []
    lst = r.get('list') or []
    if not lst:
        if time.time() - _t0 > 6:
            _SX_DOWN[0] = time.time()
        _SX_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    it = None
    for x in lst[:6]:
        if re.sub(r'\s+', '', str(x.get('vod_name') or '')) == key:
            it = x
            break
    if it is None:
        it = lst[0]
    try:
        d = o.detailContent([it['vod_id']]) or {}
        v = (d.get('list') or [None])[0]
    except Exception:
        v = None
    if not v:
        _SX_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_SX_D) > 40:
        _SX_D.clear()
    _SX_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _sx_line_list(nm):
    """双星：[(显示名, 线路下标, 集数)] 名称统一为 双星·夸克4K"""
    o, frs, urs = _sx_det(nm)
    out = []
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if n:
            tail = ('#%d' % (i + 1)) if multi else ''
            out.append(('双星·夸克4K%s' % tail, i, n))
    return out


def _sx_play_idx(nm, ep, idx=None):
    o, frs, urs = _sx_det(nm)
    if not frs:
        return None
    cand = []
    if idx is not None and 0 <= idx < len(frs):
        cand = [(frs[idx], urs[idx] if idx < len(urs) else '')]
    if not cand:
        best = None
        for f, u in zip(frs, urs):
            n = len([x for x in str(u).split('#') if x])
            if n and (best is None or n > best[0]):
                best = (n, f, u)
        if not best:
            return None
        cand = [(best[1], best[2])]
    for f, u in cand:
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None


def _sx_play(nm, ep):
    return _sx_play_idx(nm, ep, None)


_MO_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/muou_pan.py')
_MO_OBJ = {'o': None}


def _mo_obj():
    if _MO_OBJ['o'] is not None:
        return _MO_OBJ['o'] or None
    _MO_OBJ['o'] = False
    try:
        src = _xmf_get(_MO_URL)
        ns = {'__name__': 'mo_emb'}
        exec(compile(src, 'mo_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _MO_OBJ['o'] = o
        return o
    except Exception:
        return None


_MO_D = {}
_MO_TTL = 180


def _mo_detail(nm):
    """木偶详情按片名缓存：返回 (对象, 线路名, 各线路选集串)"""
    now = time.time()
    c = _MO_D.get(nm)
    if c and now - c[0] < _MO_TTL:
        return c[1], c[2], c[3]
    o = _mo_obj()
    if not o:
        return None, [], []
    cands = [nm]
    m = re.search(r'《([^》]{1,30})》', nm)
    if m:
        cands.append(m.group(1).strip())
    t = re.split(r'[，,。：:！!？?\s]+', nm)[0].strip()
    if t and t not in cands:
        cands.append(t)
    lst = []
    for cn in cands:
        try:
            r = o.searchContent(cn, False, '1')
        except Exception:
            r = None
        if isinstance(r, dict) and (r.get('list') or []):
            lst = r.get('list') or []
            break
    if not lst:
        _MO_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    # 同名优先，其余按搜索序依次试；只要哪条真出了夸克/UC 链接就用它
    order = [it for it in lst[:6]
             if re.sub(r'\s+', '', str(it.get('vod_name') or '')) == key]
    order += [it for it in lst[:6] if it not in order]
    v = None
    for it in order:
        try:
            d = o.detailContent([it['vod_id']]) or {}
            cand = (d.get('list') or [None])[0]
        except Exception:
            cand = None
        if cand and '木偶·' in str(cand.get('vod_play_from') or ''):
            v = cand
            break
    if not v:
        _MO_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_MO_D) > 40:
        _MO_D.clear()
    _MO_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _mo_line_list(nm):
    """木偶两条线：[(显示名, 线路代码, 集数)]"""
    def _pick(frs, urs):
        out = []
        for f, u in zip(frs, urs):
            if '夸克' in str(f):
                code = 'm0'
            elif 'UC' in str(f):
                code = 'm1'
            else:
                continue
            n = len([x for x in str(u).split('#') if x])
            if n:
                out.append((str(f), code, n))
        return out
    o, frs, urs = _mo_detail(nm)
    out = _pick(frs, urs)
    if not out:
        # 详情页偶尔被站点限流拿到「提示」页，清缓存再抓一次
        try:
            _MO_D.pop(nm, None)
            o, frs, urs = _mo_detail(nm)
            out = _pick(frs, urs)
        except Exception:
            out = []
    return out


def _mo_play(nm, ep, code):
    o, frs, urs = _mo_detail(nm)
    if not frs:
        return None
    want = '夸克' if code == 'm0' else 'UC'
    for f, u in zip(frs, urs):
        if want not in str(f):
            continue
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None



# ---------------- 华谊影视（HyProto）：详情页第 3 条「华谊·蓝光4K」 ----------------
# 华谊是 app 专用 protobuf 接口（RSA 握手 + AES 签名），逻辑全在 src/hy4k.py，
# 这里按需拉下来挂进详情页；取不到就自动退回片帝，不空线。
_HY_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/hy4k.py?v=4')
_HY_OBJ = {'o': None}
_HY_D = {}
_HY_DOWN = [0.0]
_HY_NOISE = re.compile(r"[\u300a\u300b\u3008\u3009()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\u201c\u201d\u2018\u2019\s]")


def _hy_obj():
    if _HY_OBJ['o'] is not None:
        return _HY_OBJ['o'] or None
    _HY_OBJ['o'] = False
    try:
        src = _xmf_get(_HY_URL)
        ns = {'__name__': 'hy_emb'}
        exec(compile(src, 'hy_emb.py', 'exec'), ns)
        _HY_OBJ['o'] = ns['Hy']()
        return _HY_OBJ['o']
    except Exception:
        return None


def _hy_norm(text):
    return _HY_NOISE.sub('', str(text or '')).lower()


def _hy_vid(name):
    if not name:
        return ''
    if time.time() < _HY_DOWN[0]:
        return ''
    o = _hy_obj()
    if not o:
        return ''
    try:
        hits = o.search(name) or []
    except Exception:
        _HY_DOWN[0] = time.time() + 600   # 整站挂了就 10 分钟内别再试，详情页别卡住
        return ''
    target = _hy_norm(name)
    best, score0 = '', 0.0
    for vid, title in hits:
        other = _hy_norm(title)
        if not other:
            continue
        if other == target:
            return str(vid)
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.82 and hit > score0:
                best, score0 = str(vid), hit
    return best


def _hy_lines(name):
    """华谊搜索结果 -> (线路名, [(集名, path, src)])，优先 4K/蓝光那条。"""
    if name in _HY_D:
        return _HY_D[name] or None
    vid = _hy_vid(name)
    if not vid:
        return None
    o = _hy_obj()
    try:
        lines = o.lines(vid) or []
    except Exception:
        return None
    if not lines:
        return None
    try:
        seg = o.pick(lines)          # 华谊部分「蓝光4K」是自建 m3u8，先试流再定线
    except Exception:
        seg = None
    if not seg:
        _HY_D[name] = False
        return None
    eps = [e for e in seg[1] if e[1]]
    if not eps:
        return None
    _HY_D[name] = (seg[0], eps)
    while len(_HY_D) > 40:
        _HY_D.pop(next(iter(_HY_D)), None)
    return _HY_D[name]


def _hy_play(name, ep):
    got = _hy_lines(name)
    if not got:
        return None
    _, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    _, path, src = eps[k]
    o = _hy_obj()
    if not o or not path:
        return None
    try:
        url = o.play_ok(src, path)   # 直链 + 试流，拉不动就当这条线空
    except Exception:
        return None
    url = str(url or '')
    if not url.startswith('http') or '***' in url:
        return None
    return {'parse': 0, 'url': url, 'jx': 0,
            'header': {'User-Agent': 'okhttp/3.12.1'}}


# ---------------- 河豚4K（河豚4K2 protobuf 协议）：详情页第 3 条「河豚·蓝光4K」 ----------------
# 逻辑在 src/hetun4k.py，按需拉下来用；取不到片/取不到流就退片帝，不空线。
_HT_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/hetun4k.py')
_HT_OBJ = {'o': None}
_HT_D = {}
_HT_DOWN = [0.0]
_HT_NOISE = re.compile(r"[\u300a\u300b()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\s]")


def _ht_obj():
    if _HT_OBJ['o'] is not None:
        return _HT_OBJ['o'] or None
    _HT_OBJ['o'] = False
    try:
        src = _xmf_get(_HT_URL)
        ns = {'__name__': 'ht_emb'}
        exec(compile(src, 'ht_emb.py', 'exec'), ns)
        _HT_OBJ['o'] = ns['Hetun']()
        return _HT_OBJ['o']
    except Exception:
        return None


def _ht_norm(text):
    return _HT_NOISE.sub('', str(text or '')).lower()


def _ht_lines(name):
    """河豚搜索 -> 取「蓝光4K」这条线路的剧集 [(集名, token)]。"""
    if name in _HT_D:
        return _HT_D[name] or None
    if not name or time.time() < _HT_DOWN[0]:
        return None
    o = _ht_obj()
    if not o:
        return None
    try:
        hits = o.search(name) or []
    except Exception:
        _HT_DOWN[0] = time.time() + 600
        _HT_D[name] = False
        return None
    target = _ht_norm(name)
    vid, score0 = '', 0.0
    for v, title in hits:
        other = _ht_norm(title)
        if not other:
            continue
        if other == target:
            vid = str(v)
            break
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.82 and hit > score0:
                vid, score0 = str(v), hit
    if not vid:
        _HT_D[name] = False
        return None
    try:
        lines = o.lines(vid) or []
    except Exception:
        _HT_D[name] = False
        return None
    pick = [kv for kv in lines if '4K' in str(kv[0]).upper()]
    seq = ([kv for kv in pick if '蓝光4K' in str(kv[0])] + pick) if pick else []
    if not seq:
        _HT_D[name] = False
        return None
    flag, eps = seq[0]
    eps = [e for e in eps if e and e[1]]
    if not eps:
        _HT_D[name] = False
        return None
    _HT_D[name] = (flag, eps)
    while len(_HT_D) > 40:
        _HT_D.pop(next(iter(_HT_D)), None)
    return _HT_D[name]


def _ht_play(name, ep):
    got = _ht_lines(name)
    if not got:
        return None
    flag, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    o = _ht_obj()
    if not o:
        return None
    try:
        r = o.play(flag, eps[k][1])
    except Exception:
        return None
    if not r or not str(r.get('url') or '').startswith('http'):
        return None
    return r


# ---------------- 咖啡4K（咖啡/咕噜 4K 同源 GuluSpiderV2）：详情页第 4 条「咖啡·4K」 ----------------
_KF_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/co4k.py')
_KF_OBJ = {'o': None}
_KF_D = {}
_KF_NOISE = re.compile(r"[\u300a\u300b()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\s]")
_KF_LAB = ('咖啡4K超清', '咖啡4K', '玫瑰4K', '新咕噜4K', '咕噜4K-2', '咕噜4K', '鲸宝4K')


def _kf_obj():
    if _KF_OBJ['o'] is not None:
        return _KF_OBJ['o'] or None
    _KF_OBJ['o'] = False
    try:
        src = _xmf_get(_KF_URL)
        ns = {'__name__': 'kf_emb'}
        exec(compile(src, 'kf_emb.py', 'exec'), ns)
        cl = ns['GuluSpiderV2']()
        try:
            cl.init('')
        except Exception:
            pass
        _KF_OBJ['o'] = cl
        return cl
    except Exception:
        return None


def _kf_norm(t):
    return _KF_NOISE.sub('', str(t or '')).lower()


def _kf_lines(name):
    """咖啡4K：按片名取「咖啡4K超清/玫瑰4K」草的剧集 [(集名, 原始串)]"""
    if name in _KF_D:
        return _KF_D[name] or None
    cl = _kf_obj()
    if not cl or not name:
        return None
    try:
        res = cl.searchContent(name, False) or {}
    except Exception:
        _KF_D[name] = False
        return None
    target = _kf_norm(name)
    vid = ''
    best = 0.0
    for c in (res.get('list') or [])[:20]:
        other = _kf_norm(c.get('vod_name'))
        if not other or not c.get('vod_id'):
            continue
        if other == target:
            vid = str(c.get('vod_id'))
            break
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.86 and hit > best:
                vid, best = str(c.get('vod_id')), hit
    if not vid:
        _KF_D[name] = False
        return None
    try:
        d = cl.detailContent([vid]) or {}
    except Exception:
        _KF_D[name] = False
        return None
    v = (d.get('list') or [{}])[0]
    fv = str(v.get('vod_play_from') or '').split('$$$')
    uv = str(v.get('vod_play_url') or '').split('$$$')
    pick, other4k = [], []
    for i, lab in enumerate(fv):
        lab = lab.strip()
        if i >= len(uv) or not uv[i].strip():
            continue
        if any(k in lab for k in _KF_LAB):
            pick.append((lab, uv[i]))
        elif '4K' in lab.upper():
            other4k.append((lab, uv[i]))
    order = sorted(pick, key=lambda t: _KF_LAB.index(t[0]) if t[0] in _KF_LAB else 9)
    seq = order or other4k
    if not seq:
        _KF_D[name] = False
        return None
    flag, block = seq[0]
    eps = []
    for j, e in enumerate(str(block).split('#')):
        if '$' not in e:
            continue
        lb, raw = e.split('$', 1)
        raw = raw.strip()
        if raw:
            eps.append((lb or ('第%d集' % (j + 1)), raw))
    if not eps:
        _KF_D[name] = False
        return None
    _KF_D[name] = (flag, eps)
    while len(_KF_D) > 40:
        _KF_D.pop(next(iter(_KF_D)), None)
    return _KF_D[name]


_KF_LIVE = {}


def _kf_ok(url):
    """咖啡4K 后端会吐同一个已 404 的 mp4（全站同一文件），探测不过就退橘汁，别让用户转圈"""
    u = str(url or '')
    if not u.startswith('http'):
        return False
    if u in _KF_LIVE:
        return _KF_LIVE[u]
    ok = False
    try:
        req = urllib.request.Request(u, headers={
            'User-Agent': 'Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)',
            'Range': 'bytes=0-1023'})
        with urllib.request.urlopen(req, timeout=12) as r:
            head = r.read(1024)
            ok = bool(head) and (head[4:8] == b'ftyp' or head.startswith(b'#EXTM3U')) or str(getattr(r, 'status', 200)) == '200'
            ok = bool(head) and (head[4:8] == b'ftyp' or head.startswith(b'#EXTM3U'))
    except Exception:
        ok = False
    if len(_KF_LIVE) > 200:
        _KF_LIVE.clear()
    _KF_LIVE[u] = ok
    return ok


def _kf_play(name, ep):
    got = _kf_lines(name)
    if not got:
        return None
    flag, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    cl = _kf_obj()
    if not cl:
        return None
    try:
        r = cl.playerContent(flag, eps[k][1]) or {}
    except Exception:
        return None
    u = str(r.get('url') or '')
    if not u.startswith('http') or not _kf_ok(u):
        return None
    return {'url': u, 'headers': r.get('header') or {}, 'name': eps[k][0], 'flag': flag}


def _xmf_resolve(nm, ep, li):
    code = str(li or '')
    if code in ('m0', 'm1'):
        # 木偶：夸克 / UC 各一条；木偶是 H.265 4K，解不了就退花卷 H.264，别黑屏
        try:
            r = _mo_play(nm, ep, code)
            if r:
                return r
        except Exception:
            pass
        try:
            return _hj_play(nm, ep) or None
        except Exception:
            return None
    if code.startswith('h'):
        # 花卷内的第 N 条线：只走花卷自家源，不兜底
        try:
            return _hj_play_idx(nm, ep, int(code[1:]))
        except Exception:
            return None
    try:
        li = int(li)
    except Exception:
        li = 0
    # 每条线「自己的源优先，其余源兜底」，避免某站缺片就只剩空线
    chains = {
        0: ('mn0', 'pd', 'jz'),
        1: ('mn1', 'pd', 'jz'),
        2: ('ht', 'pd', 'jz', 'mn1'),
        3: ('jz', 'pd', 'mn1'),
        4: ('sx',),
    }
    for src in chains.get(li, ('pd', 'jz', 'hj', 'mn1')):
        try:
            if src == 'mn0':
                r = _mino_play(nm, ep, 0, idx=0)
            elif src == 'mn1':
                r = _mino_play(nm, ep, 1, idx=1)
            elif src == 'ht':
                r = _ht_play(nm, ep)
            elif src == 'hy':
                r = _hy_play(nm, ep)
            elif src == 'pd':
                r = _pd_play(nm, ep)
            elif src == 'jz':
                r = _jz_play(nm, ep)
            elif src == 'sx':
                r = _sx_play(nm, ep)
            else:
                r = _hj_play(nm, ep)
            if r and str(r.get('url') or '').startswith('http'):
                return r
        except Exception:
            continue
    return None



def _dedup_lines(froms, urls):
    """详情页线路去重：同名或同播放地址组的线路只保留第一条"""
    seen_n, seen_u, nf, nu = set(), set(), [], []
    for f, u in zip(froms, urls):
        f, u = (f or '').strip(), (u or '').strip()
        if not f or not u:
            continue
        if f in seen_n or u in seen_u:
            continue
        seen_n.add(f); seen_u.add(u); nf.append(f); nu.append(u)
    return nf, nu


def _xmf_patch_detail(self, ids):
    r = _XMF_ORIG_DETAIL(self, ids)
    try:
        it = (r.get('list') or [{}])[0]
        nm = str(it.get('vod_name') or '').replace('|', ' ')
        old = (it.get('vod_play_url') or '').split('$$$')[0]
        orig_from = ((it.get('vod_play_from') or '').split('$$$') or [''])[0]
        raw_segs = []
        for seg in [x for x in old.split('#') if x]:
            raw_segs.append(seg.split('$', 1)[-1] if '$' in seg else seg)
        eps = []
        for k, seg in enumerate([s for s in old.split('#') if s], 1):
            t = seg.split('$')[0] if '$' in seg else seg
            t = re.sub(r'\s+', ' ', t).strip()
            if not re.search(r'\d', t):
                t = '第%d集' % k
            eps.append(t)
        if nm and eps:
            parts = []
            _names = []
            for li in range(len(_XMF_LINES) - 1):
                _names.append(_XMF_LINES[li])
                parts.append('#'.join(
                    '%s$XMF|%s|%d|%d' % (t, nm, k + 1, li)
                    for k, t in enumerate(eps)))
            _sxx = []
            try:
                _sxx = _sx_line_list(nm)
            except Exception:
                _sxx = []
            _hjx = []
            try:
                _hjx = _hj_line_list(nm)
            except Exception:
                _hjx = []
            if _sxx:
                for label, idx, cnt in _sxx:
                    _names.append(label)
                    parts.append('#'.join(
                        '第%d集$XMF|%s|%d|4' % (k + 1, nm, k + 1)
                        for k in range(cnt)))
            else:
                _names.append('双星·夸克4K')
                parts.append('#'.join(
                    '第%d集$XMF|%s|%d|4' % (k + 1, nm, k + 1) for k in range(len(eps))))
            if _hjx:
                for label, idx, cnt in _hjx:
                    _names.append(label)
                    parts.append('#'.join(
                        '第%d集$XMF|%s|%d|h%d' % (k + 1, nm, k + 1, idx)
                        for k in range(cnt)))
            else:
                _names.append(_XMF_LINES[-1])
                parts.append('#'.join(
                    '%s$XMF|%s|%d|4' % (t, nm, k + 1)
                    for k, t in enumerate(eps)))
            _fl, _ul = _dedup_lines(_names, parts)
            it['vod_play_from'] = '$$$'.join(_fl)
            it['vod_play_url'] = '$$$'.join(_ul)
    except Exception:
        pass
    return r


def _xmf_patch_play(self, flag, id, vipFlags):
    try:
        if isinstance(id, str) and id.startswith('ORIG|'):
            parts = id.split('|', 2)
            of = parts[1] if len(parts) > 1 else ''
            oid = parts[2] if len(parts) > 2 else ''
            return _XMF_ORIG_PLAY(self, of, oid, vipFlags)
    except Exception:
        pass
    try:
        if isinstance(id, str) and id.startswith('XMF|'):
            _, nm, ep, li = id.split('|', 3)
            r = _xmf_resolve(nm, int(ep), li)
            if r:
                return r
    except Exception:
        pass
    return _XMF_ORIG_PLAY(self, flag, id, vipFlags)


_XMF_ORIG_DETAIL = Spider.detailContent
_XMF_ORIG_PLAY = Spider.playerContent
Spider.detailContent = _xmf_patch_detail
Spider.playerContent = _xmf_patch_play
