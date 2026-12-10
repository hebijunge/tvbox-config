# -*- coding: utf-8 -*-
"""多多影视2（323433ssdfd.top 等 4 域名轮换）Python 爬虫（FongMi / CatVod / TVBox，type=3）。

同名不同源：壳内已有第 17 批交付的「多多影视」（ᵀ⁴多多影视.py，md5 8e7d92eb，
单 host dduotv01.top，452 行原稿）；本文件是同一站的另一份原稿（679 行、4 hosts、
web-sign/X-Client 反爬、base64url 集值封装），故用区分名「多多影视2」，不覆盖旧版。

站点形态（原稿头注释，2026-10-16 侦察；2026-11-11 检修实测 4 域名同内容）：
Vue3 SPA + 自建 JSON API，接口前缀固定 `/api.php/web`；分类 GET /filter/vod、
搜索 GET /search/index、详情 GET /vod/get_detail（data[0] 即 maccms 形态的
vod_play_from/vod_play_url；vodplayer 与 data 同级）、解码 POST /decode/url
（application/x-protobuf + SHA256 时间戳签名，换直链）。
反爬三条（均实测）：① 接口前缀 /api.php/web 必须带，缺前缀时服务端返回 SPA
首页 HTML 且 HTTP 200；② 请求头必须带 web-sign 与 X-Client 静态值；③ 解码签名
sign = SHA256("finger=..&id=..&nonce=..&sk=..&time=..&v=1").upper()，服务端同时
校验签名与时间戳新鲜度，解码只能在 playerContent 现算。

检修（2026-11-11）：站活着，4 个 HOSTS 首页接口全部 200 且返回完全一致的 JSON
（md5 相同）；分类 p1/p2 各 24 卡零重叠；详情 86421（4 线）与 363 仙逆（6 线、
166 集）均 200；搜索 200。修 Jython 2.7 加载即死：顶层 requests 兜底导入、
os.urandom(16).hex()、protobuf 按字节下标取 int、str(中文 unicode)、
_parse_ext 内 from urllib.parse import parse_qs 均在 Jython 下崩；manualVideoCheck
返回 False 改 int 0；homeVideoContent 补 pg 参数；homeContent 恒带 list。
播放链：解出的地址先轻量探活（取前 2KB，认 #EXTM3U / ftyp / 视频 Content-Type），
探通才 parse=0；逐条换线直至探通，全灭回 parse=1 + 播放页（2026-11-09 第 17 批
同站交付版的教训：PAN1 视频失效、NBY 链接失效、qsvip 403、CO4K
PLATFORM_NOT_ALLOWED 这类死链不验真假直接交壳子必转圈）。
真 Jython 夹具实抓两处：① FILTER_SPEC 中文键须 u"" 前缀，否则 Jython 下
json 解出的 unicode 分类名查不到 spec、顶层 filters 全空；② playerContent
删裸 token 回退——壳子只传打包集值，乱串当 token 解会把别线路的地址错当成本集。
"""
import base64
import binascii
import hashlib
import json
import os
import re
import time

try:
    import urllib.request as _urlreq
    from urllib.parse import quote as _quote, urlencode as _urlencode
    from urllib.parse import parse_qs as _parse_qs
except Exception:
    import urllib2 as _urlreq
    from urllib import quote as _quote, urlencode as _urlencode
    from urlparse import parse_qs as _parse_qs
try:
    from http.client import IncompleteRead
except Exception:
    try:
        from httplib import IncompleteRead
    except Exception:
        IncompleteRead = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    # 纯 urllib 兜底桩：Jython 下无 requests，绝不能 import requests；
    # 壳子正常提供 base.spider，本分支只在离线/单机调试时生效。
    class _UrllibResp(object):
        def __init__(self, body, status=200, ctype=u""):
            self.content = body
            self.text = _txt(body)
            self.status_code = status
            self.headers = {"Content-Type": ctype}

    class BaseSpider(object):
        def fetch(self, url, params=None, cookies=None, headers=None, timeout=8,
                  verify=True, stream=False, allow_redirects=True):
            if params:
                qs = _urlencode([(k, _utf8(v)) for k, v in params.items()])
                url = url + ("&" if "?" in url else "?") + qs
            return self._open(url, None, headers, timeout)

        def post(self, url, params=None, data=None, json=None, cookies=None,
                 headers=None, timeout=8, verify=True, stream=False,
                 allow_redirects=True):
            if params:
                qs = _urlencode([(k, _utf8(v)) for k, v in params.items()])
                url = url + ("&" if "?" in url else "?") + qs
            body = data
            if body is None and json is not None:
                body = _utf8(json.dumps(json, ensure_ascii=False))
            return self._open(url, body, headers, timeout)

        def _open(self, url, data, headers, timeout):
            opener = _urlreq.build_opener(_urlreq.ProxyHandler({}))
            req = _urlreq.Request(_utf8(url), data=data,
                                  headers={_utf8(k): _utf8(v) for k, v in (headers or {}).items()})
            try:
                resp = opener.open(req, timeout=timeout)
            except Exception:
                return _UrllibResp(b"", 0)
            try:
                try:
                    enc = _txt(resp.headers.get("Content-Encoding") or "")
                except Exception:
                    enc = u""
                try:
                    ct = _txt(resp.headers.get("Content-Type") or "")
                except Exception:
                    ct = u""
                try:
                    st = int(getattr(resp, "status", 200) or 200)
                except Exception:
                    st = 200
                try:
                    raw = resp.read()
                except Exception as e:
                    if IncompleteRead is not None and isinstance(e, IncompleteRead):
                        raw = e.partial or b""
                    else:
                        return _UrllibResp(b"", 0)
                if (enc or u"").lower().find(u"gzip") >= 0 and raw:
                    try:
                        import zlib
                        d = zlib.decompressobj(31)
                        raw = d.decompress(raw) or raw
                    except Exception:
                        pass
                return _UrllibResp(raw, st, ct)
            finally:
                try:
                    resp.close()
                except Exception:
                    pass

        def log(self, *args):
            pass

        def cleanText(self, src):
            return src


# ------------------------------------------------------------------ 常量

# 站点轮换域名（同一套 API，2026-11-11 实测四个域名返回完全一致）；默认用第一个
HOSTS = (
    "https://323433ssdfd.top",
    "https://duoduosdf12223234334.top",
    "https://xds2435u23422342342u.top",
    "https://dduotv01.top",
)
HOST = HOSTS[0]
API_PATH = "/api.php/web"

UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")

# 站点客户端内置的静态协议常量（取自其前端 bundle）；均可经站点 ext 覆盖以便换版
WEB_SIGN = "ddtvf65f3a83d6d9ad6f"
CLIENT_TAG = "8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a"
FINGERPRINT = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
SIGN_SALT = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"
CLIENT_PKG = "com.web.player"

# 分类兜底快照（正常以 /index/home 的 categories 为准）
CATEGORIES = [(u"1", u"电影"), (u"2", u"剧集"), (u"3", u"动漫"), (u"4", u"综艺")]
TID2NAME = dict(CATEGORIES)

PAGE_LIMIT = 24      # /filter/vod 默认每页条数（站点不传 limit）
SEARCH_LIMIT = 15    # /search/index 每页条数（站点客户端传 15）
FETCH_TIMEOUT = 8    # 秒（单次取流上限；_api/_decode 另有总墙钟预算）
FETCH_ATTEMPTS = 4   # 按域名轮询的总尝试次数（覆盖全部备用域名）

# 站点 axios 拦截器把 456/457/458 一律视为「站点维护/风控」状态，需重试
BLOCK_STATUS = (456, 457, 458)

# 站点 LineRestrictionError 的判定集（index.js `St()`）：命中即线路硬拒，重试无意义
HARD_REJECT = ("PLATFORM_NOT_ALLOWED", "LOGIN_REQUIRED", "VIP_REQUIRED")

# 封面 weserv 中转白名单（2026-11-11 按图床域名逐个实测，200 才进）：
# p2.music.126.net、puui.qpic.cn、img.dytt-tupian.com、i0.hdslb.com、
# 43.226.53.49:6688 均 200；cos.hxx2023.cc、img.zuoyebang.cc、*.hitv.com 回 400，
# 不在白名单里，走直链。output=jpg 顺带把 webp/png 转 jpg（壳端 WebP 门控）。
WESERV_OK = ("p2.music.126.net", "puui.qpic.cn", "img.dytt-tupian.com",
             "i0.hdslb.com", "43.226.53.49:6688")


def _years(floor, tail):
    """站点 TypePage 的 T(r, s)：当前年份倒序排到 floor，再接尾部区间串。"""
    top = time.localtime().tm_year
    return [str(y) for y in range(top, floor - 1, -1)] + list(tail)


# 筛选选项取自站点 TypePage bundle（`ie` 常量），非服务端下发；已逐值实测有结果。
# year 写成 (floor, tail) 元组，展开时现算，避免跨年失效。
FILTER_SPEC = {
    u"电影": {
        u"class": [u"动作", u"喜剧", u"爱情", u"科幻", u"恐怖", u"悬疑", u"犯罪", u"战争",
                  u"动画", u"冒险", u"历史", u"灾难", u"纪录", u"剧情"],
        u"area": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国", u"泰国", u"印度",
                 u"英国", u"法国", u"德国", u"加拿大", u"西班牙", u"意大利", u"澳大利亚"],
        u"year": (2016, [u"2015-2011", u"2010-2000", u"90年代", u"80年代", u"更早"]),
    },
    u"剧集": {
        u"class": [u"爱情", u"古装", u"武侠", u"历史", u"家庭", u"喜剧", u"悬疑", u"犯罪",
                  u"战争", u"奇幻", u"科幻", u"恐怖"],
        u"area": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国", u"泰国", u"英国"],
        u"year": (2021, [u"2020-2016", u"2015-2011", u"2010-2000", u"更早"]),
    },
    u"综艺": {
        u"class": [u"真人秀", u"音乐", u"脱口秀", u"歌舞", u"爱情"],
        u"area": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国"],
        u"year": (2011, [u"更早"]),
    },
    u"动漫": {
        u"class": [u"冒险", u"奇幻", u"科幻", u"武侠", u"悬疑"],
        u"area": [u"大陆", u"日本", u"欧美"],
        u"year": (2011, [u"更早"]),
    },
}

# 站点 `sort` 取值（TypePage 的 `de` 常量）
SORT_OPTIONS = [(u"默认", ""), (u"人气", "hits"), (u"最新", "time"),
                (u"评分", "score"), (u"年份", "year")]

MEDIA_RE = re.compile(r"\.(?:m3u8|mp4|flv|mkv|ts|m4a|mp3)(?:[?#]|$)", re.I)
PAGE_RE = re.compile(r"\.(?:html?|shtml)(?:[?#]|$)", re.I)
OFFICIAL_RE = re.compile(r"^https?://(?:www\.)?(?:mgtv\.com|v\.qq\.com|www\.iqiyi\.com|"
                         r"v\.youku\.com|www\.bilibili\.com|b23\.tv)/", re.I)
# 官方站线路排最后（需外置解析，盒端 urllib 播不了）
DELAYED_KEYS = {"CO4K": 1, "qq": 1, "qiyi": 1, "youku": 1, "mgtv": 1, "bilibili": 1}

try:
    _STR = basestring
    _TEXT = unicode
    _BYTES = str
except NameError:
    _STR = str
    _TEXT = str
    _BYTES = bytes


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _TEXT):
        return s
    if isinstance(s, _BYTES):
        return s.decode("utf-8", "ignore")
    if isinstance(s, bytearray):
        return bytes(s).decode("utf-8", "ignore")
    try:
        return _TEXT(s)
    except Exception:
        return u""


def _utf8(s):
    if s is None:
        return b""
    if isinstance(s, bytearray):
        return bytes(s)
    if isinstance(s, _BYTES):
        return s
    if isinstance(s, _TEXT):
        return s.encode("utf-8")
    return _utf8(_txt(s))


def _hexlify(b):
    return binascii.hexlify(_utf8(b)).decode("ascii")


def _q(s):
    return _quote(_utf8(_txt(s)), safe="")


def _tags(names):
    out = []
    for n in names:
        n = _txt(n).strip().replace(u'"', u"")
        if n:
            out.append(u'[a=cr:{"name":%s}/]%s[/a]' % (json.dumps(n, ensure_ascii=False), n))
    return u",".join(out)


def _clean(s):
    s = _txt(s)
    s = re.sub(r"(?i)<br\s*/?>", u"\n", s)
    s = re.sub(r"<[^>]+>", u"", s)
    s = (s.replace(u"&nbsp;", u" ").replace(u"&amp;", u"&").replace(u"&quot;", u'"')
          .replace(u"&#39;", u"'").replace(u"&lt;", u"<").replace(u"&gt;", u">"))
    return re.sub(r"[ \t]+", u" ", s).strip()


def _pic(url):
    """封面：白名单图床走 images.weserv.nl 中转（output=jpg），其余留直链。"""
    u = _txt(url or u"").strip().replace(u"&amp;", u"&")
    if not u:
        return u""
    if u.startswith(u"//"):
        u = u"https:" + u
    if not u.startswith(u"http"):
        return u""
    parts = u.split(u"/")
    host = parts[2].lower() if len(parts) >= 3 else u""
    ok = False
    for h in WESERV_OK:
        if host == h or host.endswith(u"." + h):
            ok = True
            break
    if not ok:
        return u
    try:
        return u"https://images.weserv.nl/?url=" + _q(u) + u"&output=jpg"
    except Exception:
        return u


# ------------------------------------------------------------------ protobuf 极简编解码

def _pb_varint(value):
    """无符号 varint 编码。"""
    out = bytearray()
    n = int(value) & 0xFFFFFFFFFFFFFFFF
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _pb_read_varint(raw, pos):
    """读一个 varint；越界/超长返回 (None, pos)。raw 须是 bytearray（下标恒出 int）。"""
    value, shift, size = 0, 0, len(raw)
    while pos < size and shift < 64:
        b = raw[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, pos
        shift += 7
    return None, pos


def _pb_parse(raw):
    """只取 varint(0) 与 length-delimited(2) 字段的响应解码器。"""
    if isinstance(raw, _TEXT):
        raw = raw.encode("utf-8", "replace")
    buf = bytearray(raw or b"")
    out = {}
    pos, size = 0, len(buf)
    while pos < size:
        key, pos = _pb_read_varint(buf, pos)
        if key is None:
            break
        num, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _pb_read_varint(buf, pos)
            if value is None:
                break
            out[num] = value
        elif wire == 2:
            length, pos = _pb_read_varint(buf, pos)
            if length is None or pos + length > size:
                break
            out[num] = bytes(buf[pos:pos + length]).decode("utf-8", "replace")
            pos += length
        elif wire == 5:
            pos += 4
        elif wire == 1:
            pos += 8
        else:
            break
    return out

class Spider(BaseSpider):

    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except TypeError:
            pass
        self.host = HOST
        self.web_sign = WEB_SIGN
        self.client_tag = CLIENT_TAG
        self.fingerprint = FINGERPRINT
        self.sign_salt = SIGN_SALT
        self.client_pkg = CLIENT_PKG
        self.ua = UA

    # ------------------------------------------------------------ 生命周期

    def init(self, extend=""):
        ext = self._parse_ext(extend)
        host = _txt(ext.get("host") or ext.get("url") or "").strip().rstrip("/")
        self.host = host if host.startswith("http") else HOST
        # 协议常量可经 ext 覆盖：站点换签名/换客户端标识时无需改码
        self.web_sign = _txt(ext.get("web_sign") or ext.get("webSign") or WEB_SIGN)
        self.client_tag = _txt(ext.get("client_tag") or ext.get("clientTag") or CLIENT_TAG)
        self.fingerprint = _txt(ext.get("fingerprint") or FINGERPRINT)
        self.sign_salt = _txt(ext.get("sign_salt") or ext.get("signSalt") or SIGN_SALT)
        self.client_pkg = _txt(ext.get("client_pkg") or ext.get("clientPkg") or CLIENT_PKG)
        self.ua = _txt(ext.get("ua") or ext.get("user_agent") or UA)

    def getName(self):
        return u"多多影视2"

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        return None

    def destroy(self):
        self.host = HOST

    # ------------------------------------------------------------ 首页

    def homeContent(self, filter):
        payload = self._api("/index/home")
        classes = self._classes(payload)
        result = {
            "class": classes,
            "filters": self._build_filters(classes),
            "list": self._home_cards(payload),
        }
        return result

    def homeVideoContent(self, pg=1):
        payload = self._api("/index/home")
        return {"list": self._home_cards(payload)}

    # ------------------------------------------------------------ 分类 / 搜索

    def categoryContent(self, tid, pg, filter, extend):
        page_no = self._to_page(pg)
        # 参数形态与站点 `cn()` 完全一致：type_name/type_id 同传，sort 缺省 hits，筛选项为空则不带
        params = {
            "type_name": self._type_name(tid),
            "type_id": _txt(tid if tid is not None else ""),
            "page": page_no,
            "sort": "hits",
        }
        for key in ("class", "area", "year", "sort"):
            value = (extend or {}).get(key) if isinstance(extend, dict) else None
            if value not in (None, ""):
                params[key] = value
        payload = self._api("/filter/vod", params)
        items = self._cards(payload.get("data"))
        return {
            "list": items,
            "page": page_no,
            "pagecount": self._pagecount(page_no, len(items), PAGE_LIMIT),
            "limit": PAGE_LIMIT,
        }

    def searchContent(self, key, quick, pg="1"):
        page_no = self._to_page(pg)
        payload = self._api("/search/index",
                            {"wd": _txt(key or "").strip(), "page": page_no,
                             "limit": SEARCH_LIMIT})
        items = self._cards(payload.get("data"))
        return {
            "list": items,
            "page": page_no,
            "pagecount": self._pagecount(page_no, len(items), SEARCH_LIMIT),
            "limit": SEARCH_LIMIT,
        }

    # ------------------------------------------------------------ 详情

    def detailContent(self, ids):
        vid = self._first_id(ids)
        if not vid:
            return {"list": []}
        payload = self._api("/vod/get_detail", {"vod_id": vid})
        rows = payload.get("data")
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            return {"list": []}
        raw = rows[0]
        vod = self._vod(raw, vid)
        actors = re.split(u"[,、]", _txt(raw.get("vod_actor") or u""))
        vod["vod_actor"] = _tags(actors)
        vod["vod_director"] = _tags(re.split(u"[,、]", _txt(raw.get("vod_director") or u"")))
        cls = raw.get("vod_class")
        cls_list = list(cls) if isinstance(cls, list) else re.split(u"[,、]", _txt(cls or u""))
        vod["type_name"] = _tags(cls_list)
        lines = self._lines(payload, raw, vid)
        names, urls, used = [], [], set()
        for name, seg in lines:
            if name in used:
                continue
            eps = [e for e in _txt(seg).split(u"#") if e.strip()]
            if not eps:
                continue
            used.add(name)
            # 播放串按线 ≤1900B 分段，同名重复（壳子约 2048B 截断；仙逆 166 集单线远超）
            chunks, cur, cur_len = [], [], 0
            for item in eps:
                blen = len(_utf8(item)) + (1 if cur else 0)
                if cur and cur_len + blen > 1900:
                    chunks.append(cur)
                    cur, cur_len = [item], len(_utf8(item))
                else:
                    cur.append(item)
                    cur_len += blen
            if cur:
                chunks.append(cur)
            for ch in chunks:
                names.append(name)
                urls.append(u"#".join(ch))
        vod["vod_play_from"] = "$$$".join(names)
        vod["vod_play_url"] = "$$$".join(urls)
        return {"list": [vod]}

    # ------------------------------------------------------------ 播放

    def playerContent(self, flag, id, vipFlags=None):
        frm, vid, ep_no, token = self._unpack(id)
        if not token:
            # 非本格式 id（乱串/空串）：壳子只传 detailContent 打包的集值，
            # 解不出 token 即无法定位线路与集序，直接回播放页，不猜、不解码
            return {"parse": 1, "url": self._play_page("", "", 0),
                    "header": self._play_headers()}
        url = self._decode(token, frm) if token else u""
        if url and self._verify_media(url):
            return {"parse": 0, "url": url, "header": self._play_headers()}
        # 解出的地址不通（死链/过期/硬拒）→ 换同集其它线路，直至探通
        if vid and ep_no:
            try:
                payload = self._api("/vod/get_detail", {"vod_id": vid})
                rows = payload.get("data")
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    lines = self._lines(payload, rows[0], vid)
                    tried = set()
                    for _name, seg in lines:
                        eps = [e for e in _txt(seg).split(u"#") if e.strip()]
                        if ep_no > len(eps):
                            continue
                        ep = eps[ep_no - 1]
                        if u"$" not in ep:
                            continue
                        packed = ep.rsplit(u"$", 1)[1]
                        f2, _v2, _e2, tok2 = self._unpack(packed)
                        if not tok2 or tok2 == token or tok2 in tried:
                            continue
                        tried.add(tok2)
                        u2 = self._decode(tok2, f2 or frm)
                        if u2 and self._verify_media(u2):
                            return {"parse": 0, "url": u2,
                                    "header": self._play_headers()}
            except Exception:
                pass
        # 解码失败（如 zijianm3u8 / CO4K 被厂商 APP 白名单拦截）→ 委托 App 打开站点播放页
        return {"parse": 1, "url": self._play_page(frm, vid, ep_no),
                "header": self._play_headers()}

    # ------------------------------------------------------------ 可选方法

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|m4v|flv|webm|ts)(\?|$)', _txt(url or ""), re.I))

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        return [404, "text/plain", b""]

    # ------------------------------------------------------------ 内部：请求

    def _hosts(self):
        """当前域名优先，其余备用域名依次跟上（同一套 API，用于域名轮换容灾）。"""
        return [self.host] + [h for h in HOSTS if h != self.host]

    def _api_headers(self, host=None):
        return {
            "User-Agent": self.ua,
            "web-sign": self.web_sign,
            "X-Client": self.client_tag,
            "Accept": "application/json, text/plain, */*",
            "Referer": (host or self.host) + "/",
        }

    def _resp_bytes(self, r):
        """响应对象/str/bytes/bytearray 统一归一成 (body, content_type, status)。"""
        if r is None:
            return b"", u"", 0
        if isinstance(r, bytearray):
            return bytes(r), u"", 200
        if isinstance(r, _BYTES):
            return r, u"", 200
        if isinstance(r, _TEXT):
            return _utf8(r), u"", 200
        c = getattr(r, "content", None)
        body = b""
        if isinstance(c, bytearray):
            body = bytes(c)
        elif isinstance(c, _BYTES):
            body = c
        elif isinstance(c, _TEXT):
            body = _utf8(c)
        else:
            t = getattr(r, "text", None)
            if isinstance(t, _TEXT):
                body = _utf8(t)
            elif isinstance(t, _BYTES):
                body = t
        ct = u""
        try:
            h = getattr(r, "headers", None)
            if h is not None:
                ct = _txt(h.get("Content-Type") or h.get("content-type") or u"")
        except Exception:
            pass
        try:
            st = int(getattr(r, "status_code", 200) or 200)
        except Exception:
            st = 200
        return body, ct, st

    def _api(self, path, params=None):
        """GET 接口；按域名轮询尝试，命中后固定域名。失败返回 {}（由调用方降级空页）。

        总墙钟预算 12 秒：单次取流超时 8 秒，域名间小睡 0.2 秒递增，避免首页挂起。
        """
        deadline = time.time() + 12
        for attempt in range(FETCH_ATTEMPTS):
            host = self._hosts()[attempt % len(HOSTS)]
            left = deadline - time.time()
            if left <= 0:
                break
            try:
                rsp = self.fetch(host + API_PATH + path, params=params,
                                 headers=self._api_headers(host),
                                 timeout=max(1, min(FETCH_TIMEOUT, int(left))))
                status = getattr(rsp, "status_code", 0)
                text = _txt(getattr(rsp, "text", "") or "").strip()
                # 路径未命中/被拦时服务端会回 SPA HTML（HTTP 200），必须校验是否为 JSON
                data = json.loads(text) if text.startswith("{") else None
                if (isinstance(data, dict) and status not in BLOCK_STATUS
                        and data.get("code") not in BLOCK_STATUS):
                    self.host = host
                    return data
            except Exception:
                pass
            time.sleep(0.2 * (attempt + 1))
        return {}

    def _decode(self, token, frm):
        """POST /decode/url（protobuf + SHA256 时间戳签名）换直链；失败返回 ""。

        判定与站点 `ln()` 对齐：`code != 1` 且 msg 命中 HARD_REJECT → 线路硬拒，立即放弃；
        其余（空响应 / 无 code / 其他 msg / 异常）一律按可重试处理 —— 实测同一线路存在偶发失败，
        一次性放弃会把可播线路误降级为 parse=1。
        """
        body = self._decode_body(token, frm)
        if not body:
            return ""
        deadline = time.time() + 16
        for attempt in range(FETCH_ATTEMPTS):
            host = self._hosts()[attempt % len(HOSTS)]
            left = deadline - time.time()
            if left <= 0:
                break
            headers = self._api_headers(host)
            headers["Content-Type"] = "application/x-protobuf"
            headers["Accept"] = "application/x-protobuf"
            try:
                rsp = self.post(host + API_PATH + "/decode/url", data=body,
                                headers=headers,
                                timeout=max(1, min(FETCH_TIMEOUT, int(left))))
                fields = _pb_parse(self._resp_bytes(rsp)[0])
                if fields.get(1) == 1 and fields.get(3):
                    self.host = host
                    return _txt(fields[3])
                if _txt(fields.get(2) or "") in HARD_REJECT:
                    return ""
            except Exception:
                pass
            time.sleep(0.2 * (attempt + 1))
        return ""

    def _decode_body(self, token, frm):
        """构造 /decode/url 的 protobuf 请求体：1=url 2=from 3=time 4=nonce 5=sign 6=pkg 7=platform。"""
        if not token:
            return b""
        now = int(time.time() * 1000)
        nonce = _hexlify(os.urandom(16))
        source = "finger=%s&id=%s&nonce=%s&sk=%s&time=%d&v=1" % (
            self.fingerprint, self.client_pkg, nonce, self.sign_salt, now)
        sign = hashlib.sha256(source.encode("utf-8")).hexdigest().upper()
        chunks = []
        for num, value in ((1, token), (2, frm or ""), (3, now), (4, nonce),
                           (5, sign), (6, self.client_pkg), (7, 1)):
            if isinstance(value, int):
                chunks.append(_pb_varint((num << 3) | 0) + _pb_varint(value))
            else:
                raw = _utf8(value)
                chunks.append(_pb_varint((num << 3) | 2) + _pb_varint(len(raw)) + raw)
        return b"".join(chunks)

    def _play_headers(self):
        """解码直链（shenhua7.vip 等）会被 Cloudflare 拦 Python 默认 UA，必须带浏览器 UA。"""
        return {"User-Agent": self.ua}

    def _play_page(self, frm, vid, ep_no):
        """站点播放页路由 `/play/:id`，线路与集序走 hash（parseHash 要求 nid > 0）。"""
        if not vid:
            return self.host + "/"
        page = "%s/play/%s" % (self.host, vid)
        if frm:
            page += "#sid=%s&nid=%d" % (frm, max(int(ep_no or 0), 1))
        return page

    @staticmethod
    def _is_media(url):
        if not re.match(r"^https?://", url or ""):
            return False
        if MEDIA_RE.search(url) or re.search(r"[?&]url=[^&]*\.m3u8", url, re.I):
            return True
        if PAGE_RE.search(url) or OFFICIAL_RE.match(url):
            return False
        return True

    def _verify_media(self, url, timeout=8):
        """轻量探活：只取前 2KB，认 #EXTM3U / ftyp / 视频 Content-Type；
        失效 JSON、失效页、403 页一律判死，不交给壳子。"""
        if not url or not re.match(r"^https?://", url):
            return False
        try:
            headers = {"User-Agent": self.ua}
            low = url.lower()
            if u".mp4" in low or u".m4v" in low:
                headers["Range"] = "bytes=0-2047"
            rsp = self.fetch(url, headers=headers, timeout=timeout)
            body, ct, _st = self._resp_bytes(rsp)
            body = body[:2048]
            if not body:
                return False
            if body[:6] == b"#EXTM3" or b"#EXTM3U" in body[:64]:
                return True
            if b"ftyp" in body[:16]:
                return True
            ct = (ct or u"").lower()
            if u"mpegurl" in ct or u"video/" in ct:
                return True
            return False
        except Exception:
            return False

    # ------------------------------------------------------------ 内部：解析

    def _classes(self, payload):
        classes = []
        data = payload.get("data")
        categories = data.get("categories") if isinstance(data, dict) else None
        for item in categories or []:
            if not isinstance(item, dict):
                continue
            tid, name = item.get("type_id"), item.get("type_name")
            if tid is None or not name:
                continue
            classes.append({"type_id": _txt(tid), "type_name": _txt(name)})
        if classes:
            return classes
        return [{"type_id": tid, "type_name": name} for tid, name in CATEGORIES]

    def _home_cards(self, payload):
        """首页推荐位：recommend 在前，各分类预览在后，按 vod_id 去重。"""
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        groups = [data.get("recommend")]
        for cat in data.get("categories") or []:
            if isinstance(cat, dict):
                groups.append(cat.get("videos"))
        out, seen = [], set()
        for group in groups:
            if not isinstance(group, list):
                continue
            for card in self._cards(group):
                if card["vod_id"] in seen:
                    continue
                seen.add(card["vod_id"])
                out.append(card)
        return out

    def _lines(self, payload, raw, vid):
        """线路列表 [(显示名, 集段)]；from 与 url 按段序位置配对（站点客户端同法）。"""
        froms = [x.strip() for x in _txt(raw.get("vod_play_from") or "").split("$$$")]
        segs = [x.strip() for x in _txt(raw.get("vod_play_url") or "").split("$$$")]
        shows = {}
        for item in payload.get("vodplayer") or []:
            if not isinstance(item, dict):
                continue
            key = _txt(item.get("from") or "").strip()
            show = _txt(item.get("show") or "").strip()
            if key and show:
                shows[key] = show
        out, used = [], set()
        for index, frm in enumerate(froms):
            if not frm or index >= len(segs) or not segs[index]:
                continue
            name = self._safe(shows.get(frm) or frm) or frm
            if name in used:
                name = frm   # 显示名撞车时退回线路键，保证 vod_play_from 段内唯一
            used.add(name)
            eps = self._episodes(segs[index], frm, vid)
            if eps:
                out.append((name, "#".join(eps)))
        return out

    def _episodes(self, segment, frm, vid):
        """把站点的 `集名$token#...` 重打包为 `集名$base64url(from\\nvod_id\\n集序\\ntoken)`。"""
        out = []
        for index, ep in enumerate(_txt(segment or "").split("#"), 1):
            if not ep or "$" not in ep:
                continue
            title, token = ep.rsplit("$", 1)
            token = token.strip()
            if not token:
                continue
            title = self._safe(title) or ("第%d集" % index)
            out.append("%s$%s" % (title, self._pack(frm, vid, index, token)))
        return out

    @staticmethod
    def _pack(frm, vid, ep_no, token):
        raw = "%s\n%s\n%d\n%s" % (frm, vid, ep_no, token)
        return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")

    @staticmethod
    def _unpack(blob):
        """还原 (from, vod_id, 集序, token)；非本格式返回 ('', '', 0, '')。"""
        text = _txt(blob or "").strip()
        if not text:
            return "", "", 0, ""
        text += "=" * (-len(text) % 4)
        try:
            raw = base64.urlsafe_b64decode(text.encode("ascii")).decode("utf-8", "replace")
        except Exception:
            return "", "", 0, ""
        parts = raw.split("\n", 3)
        if len(parts) != 4:
            return "", "", 0, ""
        frm, vid, ep_no, token = parts
        try:
            ep_no = int(ep_no)
        except (TypeError, ValueError):
            ep_no = 0
        return frm, vid, ep_no, token

    def _vod(self, raw, vid):
        area = raw.get("vod_area")
        if isinstance(area, list):
            area = u",".join(_txt(x) for x in area)
        return {
            "vod_id": vid,
            "vod_name": _clean(raw.get("vod_name")),
            "vod_pic": _pic(raw.get("vod_pic") or ""),
            "type_name": TID2NAME.get(_txt(raw.get("type_id") or ""), ""),
            "vod_year": _clean(raw.get("vod_year")),
            "vod_area": _clean(area),
            "vod_lang": _clean(raw.get("vod_lang")),
            "vod_remarks": _clean(raw.get("vod_remarks")),
            "vod_actor": _clean(raw.get("vod_actor")),
            "vod_director": _clean(raw.get("vod_director")),
            "vod_content": _clean(raw.get("vod_content")),
        }

    @classmethod
    def _cards(cls, items):
        out = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            vid, name = item.get("vod_id"), item.get("vod_name")
            if vid is None or not name:
                continue
            out.append({
                "vod_id": _txt(vid),
                "vod_name": _txt(name).strip(),
                "vod_pic": _pic(item.get("vod_pic") or ""),
                "vod_remarks": _txt(item.get("vod_remarks") or ""),
            })
        return out

    @classmethod
    def _build_filters(cls, classes):
        filters = {}
        for item in classes:
            spec = FILTER_SPEC.get(item.get("type_name"))
            if not spec:
                continue
            groups = []
            for key, label in (("class", u"类型"), ("area", u"地区"), ("year", u"年份")):
                values = spec.get(key)
                if key == "year" and values:
                    values = _years(values[0], values[1])
                if not values:
                    continue
                groups.append({"key": key, "name": label,
                               "value": [{"n": u"全部", "v": ""}] +
                                        [{"n": v, "v": v} for v in values]})
            groups.append({"key": "sort", "name": u"排序",
                           "value": [{"n": n, "v": v} for n, v in SORT_OPTIONS]})
            filters[_txt(item.get("type_id"))] = groups
        return filters

    # ------------------------------------------------------------ 内部：小工具

    @staticmethod
    def _type_name(tid):
        """分类 id → 站点 type_name；非数字 id 原样透传（兼容直接传中文分类名）。"""
        key = _txt(tid or "").strip()
        return TID2NAME.get(key, key)

    @staticmethod
    def _first_id(ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        elif isinstance(ids, dict):
            ids = ids.get("id") or ids.get("vod_id") or ""
        found = re.search(r'(\d+)', _txt(ids or ""))
        return found.group(1) if found else ""

    @staticmethod
    def _pagecount(page_no, got, limit):
        """确定值语义：满页（≥ 3/4 页大小，站点客户端同用留余量）续翻，否则回当前页停翻。

        站点 total/pageCount 写死为 24/1，不可用；宁可多请求一页，绝不提前截断。
        """
        return page_no + 1 if got >= max(1, int(limit * 3) // 4) else page_no

    @staticmethod
    def _to_page(pg):
        try:
            return max(int(_txt(pg)), 1)
        except (TypeError, ValueError):
            return 1

    @staticmethod
    def _parse_ext(extend):
        if isinstance(extend, dict):
            return dict(extend)
        if isinstance(extend, _STR) and extend.strip():
            try:
                data = json.loads(extend)
                if isinstance(data, dict):
                    return data
            except (ValueError, TypeError):
                pass
            try:
                return {k: v[0] for k, v in _parse_qs(extend).items()}
            except Exception:
                return {}
        return {}

    @staticmethod
    def _safe(value):
        """集名分隔符卫生：`$ #` → 全角（`$$$` 随之失效）。"""
        return _txt(value or "").replace("$", "\uff04").replace("#", "\uff03").strip()


if __name__ == '__main__':
    sp = Spider()
    sp.init("")
    home = sp.homeContent(True)
    print("class=%s filters=%s home_items=%d"
          % ([c["type_name"] for c in home["class"]], sorted(home["filters"]),
             len(home.get("list") or [])))
    tid = home["class"][0]["type_id"]
    cat = sp.categoryContent(tid, "1", False, {})
    print("category tid=%s items=%d pagecount=%s"
          % (tid, len(cat["list"]), cat["pagecount"]))
    found = sp.searchContent("仙逆", False, "1")
    print("search 仙逆 items=%d pagecount=%s" % (len(found["list"]), found["pagecount"]))
    if cat["list"]:
        vod = sp.detailContent([cat["list"][0]["vod_id"]])["list"][0]
        print("detail %s from=%s" % (vod["vod_name"], vod["vod_play_from"]))
        froms = vod["vod_play_from"].split("$$$")
        segs = vod["vod_play_url"].split("$$$")
        for flag, seg in zip(froms, segs):
            eps = [e for e in seg.split("#") if e]
            if not eps:
                continue
            play = sp.playerContent(flag, eps[0].rsplit("$", 1)[-1], [])
            print("  play %-10s parse=%s url=%s"
                  % (flag, play["parse"], _txt(play["url"])[:90]))
