# -*- coding: utf-8 -*-
# OK影视专用爬虫插件 | 基于 base.spider | 闪电4k 网盘采集源（http://sd.sduc.site）
# 扁平化单文件版：夸克/UC/百度 三个网盘驱动 + 多线程分片代理 + CK 相对路径读取。
# 全部为真实静态代码（无 exec / 无内联字符串模块），功能与原「木偶4k_多线程版.py」完全一致。
# 百度链路对齐 CWP jar「无限」模式：share/list 签名直取 dlink（不转存、不删副本），
#       配合本地 multithreading 分片代理（chunk=512 / thread=16，type=2 语义）。
#
# 【迅雷登录态】已移除插件内置二维码扫码，改用独立的「网盘扫码」授权插件登录。
#   扫码授权成功后写入 网盘ck.json 的 xunleick；本插件 init() 从 ck_file 配置的 JSON
#   读取 xunleick 并注入 Thunder 驱动，token 过期由 _access_token() 自动刷新。
#   即：本插件只负责"用登录态播放"，不再显示/生成任何二维码。

import os
import re
import sys
import json
import time
import threading
import gzip
import zlib
import ssl
import hashlib
import base64
import struct
import random
import uuid
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# OK影视内置 requests；缺失时公共底座自动降级 urllib
try:
    import requests as _requests
    try:
        _requests.packages.urllib3.disable_warnings()
    except Exception:
        pass
except Exception:
    _requests = None

# OK影视要求 class Spider(BaseSpider)；独立测试环境无该模块时给一个空基类
try:
    sys.path.append('..')
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def init(self, extend=""):
            pass


# =====================================================================
# 公共底座（对应原 pan_base 内联模块）
# =====================================================================
UA_PC = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE

_DEBUG = True


def log(*a):
    if not _DEBUG:
        return
    _line = "[pan] " + " ".join(str(x)[:400] for x in a)
    try:
        print(_line)
    except Exception:
        pass

try:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _BASE_DIR = "."
# 日志不再写本地文件，log() 仅 print 到 logcat。
_LOG_FILE = None

# ===== 共享登录缓存：多多/龙龙两插件共用同一文件，扫码一次两边二维码一起消失 =====
def _pick_shared_cache():
    _cands = [
        "/storage/emulated/0/Android/data/com.fongmi.android.tv/files/.pan_share_cache.json",
        "/sdcard/Android/data/com.fongmi.android.tv/files/.pan_share_cache.json",
        "/storage/emulated/0/.pan_share_cache.json",
        "/sdcard/.pan_share_cache.json",
    ]
    for _p in _cands:
        try:
            _d = os.path.dirname(_p)
            if not os.path.isdir(_d):
                os.makedirs(_d, exist_ok=True)
            with open(_p, "a+", encoding="utf-8"):
                pass
            return _p
        except Exception:
            continue
    return os.path.join(_BASE_DIR, ".pan_cache.json")

_LOCAL_CACHE = os.path.join(_BASE_DIR, ".pan_cache.json")

# 登录态候选路径：两个插件可能在不同 App/包名下，单一 Android/data 路径一方写另一方读不到。
# 登录态在【所有可写候选路径】同时写入，读取时遍历所有候选取第一个命中 → 只要有一个
# 公共可写路径(如 /sdcard/.pan_share_cache.json)，两边就能互通。
_SHARE_CANDIDATES = [
    os.path.join(_BASE_DIR, ".pan_share_cache.json"),
    "/storage/emulated/0/Android/data/com.fongmi.android.tv/files/.pan_share_cache.json",
    "/sdcard/Android/data/com.fongmi.android.tv/files/.pan_share_cache.json",
    "/storage/emulated/0/.pan_share_cache.json",
    "/sdcard/.pan_share_cache.json",
]
_CACHE_FILE = _pick_shared_cache()

# 只共享"登录态"：多多扫码写入 → 龙龙只读。二维码状态/各网盘 cookie 各插件独立。
_SHARED_KEYS = ("xunleiconfig", "xunlei_live", "xunlei_qr_logged")


def _read_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _share_candidates():
    """所有共享路径（去重，含主路径），用于登录态多写多读。"""
    out = [_CACHE_FILE]
    for p in _SHARE_CANDIDATES:
        if p not in out:
            out.append(p)
    return out


def kv_set(key, val):
    if key in _SHARED_KEYS:
        # 登录态：写所有候选路径（能写几个写几个），保证跨 App/包名可读
        for p in _share_candidates():
            try:
                d = _read_json(p)
                d[key] = val
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(d, f)
            except Exception:
                pass
        return
    # 其它 key：各插件独立本地缓存
    try:
        d = _read_json(_LOCAL_CACHE)
        d[key] = val
        with open(_LOCAL_CACHE, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def kv_get(key, default=""):
    if key in _SHARED_KEYS:
        # 登录态：遍历所有候选路径，取第一个命中的有效值
        for p in _share_candidates():
            v = _read_json(p).get(key)
            if v not in (None, "", {}, []):
                return v
        return default
    return _read_json(_LOCAL_CACHE).get(key, default)


def _load_cache():
    return _read_json(_LOCAL_CACHE)
    return _load_cache().get(key, default)


def md5_hex(s):
    if isinstance(s, str):
        s = s.encode("utf-8")
    return hashlib.md5(s).hexdigest()


def sha256_hex(s):
    if isinstance(s, str):
        s = s.encode("utf-8")
    return hashlib.sha256(s).hexdigest()


def jloads(s, default=None):
    if isinstance(s, (dict, list)):
        return s
    if not isinstance(s, str):
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def jdumps(o):
    return json.dumps(o, ensure_ascii=False)


def to_query(obj):
    parts = []
    for k, v in obj.items():
        if v is None:
            continue
        parts.append("%s=%s" % (k, urllib.parse.quote(str(v), safe="")))
    return "&".join(parts)


class Resp(object):
    __slots__ = ("code", "content", "headers", "url")

    def __init__(self, code, content, headers, url=""):
        self.code = code
        self.content = content
        self.headers = headers
        self.url = url

    def json(self, default=None):
        return jloads(self.content, default)

    def __repr__(self):
        return "<Resp %s %s>" % (self.code, (self.content or "")[:80])


# 连接池会话：复用 TCP/TLS 连接，解决播放卡顿（每次请求重新握手很慢）
try:
    _Session = _requests.Session() if _requests is not None else None
    if _Session is not None:
        _Session.verify = False
except Exception:
    _Session = None


try:
    import threading as _threading
    _tls = _threading.local()
    _HAS_REQUESTS = _requests is not None
except Exception:
    _tls = None
    _HAS_REQUESTS = False


def _get_session():
    if not _HAS_REQUESTS or _tls is None:
        return None
    sess = getattr(_tls, "session", None)
    if sess is None:
        try:
            sess = _requests.Session()
            sess.verify = False
        except Exception:
            sess = None
        _tls.session = sess
    return sess

def _get_session():
    if not _HAS_REQUESTS or _tls is None:
        return None
    sess = getattr(_tls, "session", None)
    if sess is None:
        try:
            sess = _requests.Session()
            sess.verify = False
        except Exception:
            sess = None
        _tls.session = sess
    return sess

def http(url, method="GET", headers=None, body=None, data=None,
         timeout=25, retry=1, raw=False, allow_redirects=True):
    """统一请求。data= 等价于原 js 的 data（自动 JSON 序列化）。
    allow_redirects=False 时不跟随 302，用于读取 Location 头（百度 dlink 取直链）。
    优先用 requests.Session（连接复用/更快）；不可用时降级 urllib。"""
    if data is not None and body is None:
        body = data
    h = {}
    if headers:
        for k, v in headers.items():
            if v is not None:
                h[k] = v
    if _Session is not None:
        kw = {}
        if body is not None:
            if isinstance(body, (dict, list)):
                kw["json"] = body
            else:
                if not any(k.lower() == "content-type" for k in h):
                    h["Content-Type"] = "application/json"
                kw["data"] = body
        last = None
        for _ in range(max(1, retry + 1)):
            try:
                r = _Session.request(method.upper(), url, headers=h, timeout=timeout,
                                     allow_redirects=allow_redirects, **kw)
                content = r.content
                hs = {k.lower(): v for k, v in r.headers.items()}
                if raw:
                    return Resp(r.status_code, content, hs, getattr(r, "url", url))
                try:
                    text = content.decode("utf-8")
                except Exception:
                    text = content.decode("utf-8", "ignore")
                return Resp(r.status_code, text, hs, getattr(r, "url", url))
            except Exception as e:
                last = e
        log("http fail(requests)", url[:120], last)
        return Resp(0, "", {}, url)
    # 降级：urllib
    if body is not None:
        if isinstance(body, (dict, list)):
            body = jdumps(body)
            if not any(k.lower() == "content-type" for k in h):
                h["Content-Type"] = "application/json"
        if isinstance(body, str):
            body = body.encode("utf-8")
    req = urllib.request.Request(url, data=body,
                                 headers=dict({"User-Agent": UA_PC, "Accept": "*/*"}, **h),
                                 method=method.upper())
    last = None
    for _ in range(max(1, retry + 1)):
        try:
            if allow_redirects:
                _opener = urllib.request.build_opener()
            else:
                _opener = urllib.request.build_opener(_NoRedirect())
            with _opener.open(req, timeout=timeout, context=_CTX) as r:
                content = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
                if enc == "gzip":
                    try:
                        content = gzip.decompress(content)
                    except Exception:
                        pass
                elif enc == "deflate":
                    try:
                        content = zlib.decompress(content)
                    except Exception:
                        pass
                hs = {k.lower(): v for k, v in r.headers.items()}
                if raw:
                    return Resp(r.status, content, hs, url)
                try:
                    text = content.decode("utf-8")
                except Exception:
                    text = content.decode("utf-8", "ignore")
                return Resp(r.status, text, hs, url)
        except urllib.error.HTTPError as e:
            try:
                txt = e.read()
                enc = (e.headers.get("Content-Encoding") or "").lower()
                if enc == "gzip":
                    txt = gzip.decompress(txt)
                txt = txt.decode("utf-8", "ignore")
            except Exception:
                txt = ""
            hs = {k.lower(): v for k, v in (e.headers or {}).items()}
            return Resp(e.code, txt, hs, url)
        except Exception as e:
            last = e
    log("http fail(urllib)", url[:120], last)
    return Resp(0, "", {}, url)


def http_stream(url, headers=None, max_bytes=0, timeout=30, allow_redirects=True):
    """流式读取，最多读 max_bytes 字节即停止（<=0 不限制）。
    探测/首包专用：即使源站忽略 Range 返回整文件，也绝不把整个文件读进内存，
    从根上杜绝「光跑流量没画面」。返回 Resp(code, bytes, headers, final_url)。"""
    h = {}
    if headers:
        for k, v in headers.items():
            if v is not None:
                h[k] = v
    # 关键修复(卡顿根因)：用线程本地持久 Session 而非模块级 _requests.get()。
    # 模块级 get() 每次调用都新建连接、用完即关 → 每个分片一次全新 TCP+TLS 握手，
    # 一批 32 片就是 32 次握手，每批都付，这是"参数怎么调都卡"的固定开销。
    # _get_session() 是线程本地 Session，配合常驻线程池，worker 线程长期存活，
    # 同一连接可跨分片、跨请求复用，握手次数从"每片一次"降到"每线程一次"。
    _sess = _get_session()
    if _sess is not None:
        try:
            r = _sess.get(url, headers=h, timeout=timeout, stream=True,
                          allow_redirects=allow_redirects)
            hs = {k.lower(): v for k, v in r.headers.items()}
            buf = bytearray()
            try:
                cs = min(65536, max(1, max_bytes)) if max_bytes > 0 else 65536
                for chunk in r.iter_content(cs):
                    if not chunk:
                        continue
                    buf.extend(chunk)
                    if max_bytes > 0 and len(buf) >= max_bytes:
                        break
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            return Resp(r.status_code, bytes(buf), hs, getattr(r, "url", url))
        except Exception as e:
            log("http_stream fail(session)", url[:120], e)
            return Resp(0, b"", {}, url)
    req = urllib.request.Request(url,
                                 headers=dict({"User-Agent": UA_PC, "Accept": "*/*"}, **h),
                                 method="GET")
    try:
        opener = urllib.request.build_opener() if allow_redirects else urllib.request.build_opener(_NoRedirect())
        with opener.open(req, timeout=timeout, context=_CTX) as r:
            hs = {k.lower(): v for k, v in r.headers.items()}
            body = r.read(max_bytes) if max_bytes > 0 else r.read()
            return Resp(r.status, body, hs, getattr(r, "url", url))
    except urllib.error.HTTPError as e:
        hs = {k.lower(): v for k, v in (e.headers or {}).items()}
        body = e.read(max_bytes) if max_bytes > 0 else e.read()
        return Resp(e.code, body, hs, getattr(e, "url", url))
    except Exception as e:
        log("http_stream fail(urllib)", url[:120], e)
        return Resp(0, b"", {}, url)

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def req(url, **kw):
    return http(url, **kw)


# ------------------------------------------------------------------ 视频判定
VIDEO_EXT = re.compile(r"\.(mp4|mkv|avi|mov|flv|wmv|ts|m2ts|m3u8|rmvb|webm|mpg|mpeg|iso)$", re.I)
MUSIC_EXT = re.compile(r"\.(mp3|flac|wav|aac|m4a|ape|ogg)$", re.I)


def is_video(name):
    return bool(VIDEO_EXT.search(name or ""))


# 防和谐伪装后缀：视频被改名为 .7z/.rar/.zip 等压缩包后缀（内容实为可直取播放的视频）
MASK_EXT = re.compile(r"\.(7z|rar|zip|tar|gz|tgz|bz2|xz)$", re.I)
_EP_ANY = re.compile(r"(?:S\d{1,2}E)?\d{1,4}|第\d{1,4}[集话期]", re.I)
_MASK_SIZE_MAX = 8 * 1024 ** 3  # 单集视频上限 8GB；更大的 .zip 多为真合集压缩包


def is_masked_video(name, size=0):
    """判断压缩包后缀文件是否为「防和谐伪装的单集视频」。
    带集数命名(201 4K.7z/第05集.rar)或体积落在单集视频区间(200MB~8GB)即视为视频；
    超大文件(如 12GB 的 001-019.zip)是真正的合集压缩包，排除。"""
    n = name or ""
    if not MASK_EXT.search(n):
        return False
    try:
        sz = int(size or 0)
    except Exception:
        sz = 0
    has_ep = bool(re.search(r"\d{1,4}", n)) and bool(_EP_ANY.search(n))
    if has_ep:
        return not (sz > _MASK_SIZE_MAX)
    return bool(sz and 200 * 1024 ** 2 <= sz <= _MASK_SIZE_MAX)


def is_video_or_music(name, size=0):
    if VIDEO_EXT.search(name or "") or MUSIC_EXT.search(name or ""):
        return True
    return is_masked_video(name, size)


_EP_PAT = re.compile(r"(?:S(\d{1,2}))?[Ee](\d{1,4})|第(\d{1,4})[集话期]|(\d{1,4})\.(?:mp4|mkv|avi|ts|m3u8|mp3|m4a|flac|aac|wav|7z|rar|zip|tar|gz|tgz|bz2|xz)", re.I)


def _ep_key(name):
    m = _EP_PAT.search(name or "")
    if m:
        if m.group(1) or m.group(2):
            return (int(m.group(1) or 0), int(m.group(2)))
        if m.group(3):
            return (0, int(m.group(3)))
        if m.group(4):
            ep = int(m.group(4))
            # 纯数字文件名：1080/720/480/2160 是分辨率不是集数；超过 500 也基本不是集数
            if ep in (480, 720, 1080, 2160) or ep > 500:
                return (0, 0)
            return (0, ep)
    # 防和谐命名「201 4K.7z」「231 4K V2.rar」：集数在开头，与后缀隔着 4K/分辨率/版本
    # 兼容本站常见命名：'10-.高码率.mp4'（集数后跟 - 或 . 再接码率）、
    # '01~.mp4'、'10 高码率' 等：在原"分辨率/版本/分隔符"候选基础上，
    # 扩展支持 - ~ ～ 空格 及中文描述开头。保留分辨率作为整体候选排在前面，
    # 使 '4K.mp4' 不会被拆成集数 4（分辨率必须整段跟在数字后才匹配）。
    lead = re.match(r"^\s*(\d{1,4})(?!\d)\s*(?:4K|1080[Pp]?|720[Pp]?|2160[Pp]?|V\d|[.\-_~～ \u4e00-\u9fa5]|$)",
                    name or "", re.I)
    if lead:
        ep = int(lead.group(1))
        if ep not in (480, 720, 1080, 2160) and ep <= 500:
            return (0, ep)
    return (0, 0)


def sort_video_list(lst, name_key="file_name"):
    """剧集智能排序：
    - 先按「画质版本」分组(普通版 01..09 连续，4K版 01..09 连续)，组内季+集升序；
    - 若某个画质占>=70%(说明只是命名不统一、并非真多版本)，则忽略版本、纯按集数升序；
    - 认不出集数的排最后保持原序。
    """
    if not lst:
        return []
    _vidext = r"\.(mp4|mkv|avi|mov|flv|wmv|ts|m2ts|m3u8|rmvb|webm|mpg|mpeg|iso)$"
    def _sig(n):
        b = re.sub(_vidext, "", n or "", flags=re.I)
        b = re.sub(r"^\s*(?:[Ss]\d{1,2}[Ee])?\s*\d{1,4}\s*[集话期]?[\s._\-~～]*", "", b)
        b = re.sub(r"^第\s*\d{1,4}\s*[集话期][\s._\-~～]*", "", b)
        b = re.sub(r"[\s._\-~～]", "", b).lower()
        # 去掉「临时/tmp」等噪音，只保留画质标识(4k/1080p...)
        b = re.sub(r"临时|tmp|temp|修复版?", "", b)
        return b
    items = []
    for i, v in enumerate(lst):
        n = v.get(name_key) or v.get("file_name") or v.get("name") or ""
        k = _norm_ep_key(n)
        items.append((i, v, k, _sig(n)))
    # 统计有集号文件的画质分布：某画质>=70% 视为命名噪音，退化为纯集数排序
    sigs = [s for _, _, k, s in items if k[1] > 0]
    dominant = False
    if sigs:
        from collections import Counter
        dominant = Counter(sigs).most_common(1)[0][1] / len(sigs) >= 0.7
    out = []
    for i, v, k, sig in items:
        use_sig = "" if dominant else sig
        if not k[1]:
            rank = (1, use_sig, 0, 0, i)
        else:
            rank = (0, use_sig, k[0], k[1], i)
        out.append((rank, v))
    out.sort(key=lambda x: x[0])
    return [x[1] for x in out]


def _norm_ep_key(name):
    """归一化集数 key：保留季号，纯数字占位默认归到第 1 季。
    01.mp4(0,1) 与 S01E01(1,1) 都归到 (1,1) 视为同一集；
    S02E01(2,1) 保留季号，不会被误删。"""
    sea, ep = _ep_key(name)
    if not ep:
        return (0, 0)
    return (sea if sea else 1, ep)


def dedup_videos(lst, name_key="file_name"):
    """同一集去重并按集号升序（修复夸克/百度选集混乱 + 播放转圈）：
    - 只按「季+集号」分组：同集多版本只留一个，优先「可稳定播放」的版本；
    - 版本优先级：普通mp4/mkv > 4K/高码率 > iso / 4K60帧极清（后两者易转圈/0KB/s）；
      同优先级内取体积较大者(画质更高)。
    - 认不出集号的(宣传片/花絮)沉底，按清洗文件名去重；
    - 片头/片尾/op/ed 等按文件名精确过滤，不误伤正片。
    """
    if not lst:
        return []
    # 过滤片头/片尾：这些不是正片，按文件名精确识别，避免误伤正片
    def _is_extra(n):
        b = re.sub(r"\.(mp4|mkv|avi|mov|flv|wmv|ts|m2ts|m3u8|rmvb|webm|mpg|mpeg|iso|mp3|m4a|flac|aac|wav|7z|rar|zip|tar|gz|tgz|bz2|xz)$", "", n or "", flags=re.I)
        b = re.sub(r"[\s._\-()\[\]【】]", "", b).lower()
        return b in ("片头", "片尾", "op", "ed", "preview", "sample", "预告", "花絮")
    lst = [v for v in lst if not _is_extra(v.get(name_key) or v.get("file_name") or v.get("name") or "")]

    def _quality(v):
        n = (v.get(name_key) or v.get("file_name") or v.get("name") or "").lower()
        try:
            sz = int(v.get("size") or 0)
        except Exception:
            sz = 0
        bad_iso = n.endswith(".iso")
        bad_60 = bool(re.search(r"60帧|60fps|极清", n))
        # 优先级：普通(2) > 4K/高码率(1) > iso/60帧极清(0)；同级取体积大者
        tier = 0 if (bad_iso or bad_60) else (1 if re.search(r"4k|高码率|超清|2160", n) else 2)
        return (tier, sz)

    best = {}
    order = []
    for i, v in enumerate(lst):
        n = v.get(name_key) or v.get("file_name") or v.get("name") or ""
        k = _norm_ep_key(n)
        if k and k[1] > 0:
            grp = ("ep", k[0], k[1])   # 季+集号，同集归一
        else:
            grp = ("nm", re.sub(r"[\s._\-]", "", n).lower())  # 认不出集号：按名去重，沉底
        q = _quality(v)
        if grp not in best:
            best[grp] = (q, i, v)
            order.append(grp)
        elif q > best[grp][0]:
            best[grp] = (q, i, v)
    out = [best[g][2] for g in order]
    # 季+集号升序；认不出集号的(grp[0]=="nm")沉底并保持相对原序
    def _rank(v):
        n = v.get(name_key) or v.get("file_name") or v.get("name") or ""
        k = _norm_ep_key(n)
        return (1, 0, 0) if not (k and k[1] > 0) else (0, k[0], k[1])
    out.sort(key=_rank)
    return out


def _clean_ep_label(name):
    """生成干净的选集名：认出集数→「第NN集」；认不出→清洗技术噪音后截短。"""
    raw = name or ""
    # 先修 HTML 实体残留（39;s.Story 实为 &#39;s.Story → 's.Story）
    s = (raw.replace("&#39;", "'").replace("&39;", "'").replace("&apos;", "'")
            .replace("&quot;", '"').replace("&amp;", "&").replace("&nbsp;", " "))
    s = re.sub(r"\b39;(?=[A-Za-z])", "", s)
    s = re.sub(r"\.(mp4|mkv|avi|mov|flv|wmv|ts|m2ts|rmvb|webm|mpg|mpeg|iso|mp3|m4a|flac|aac|wav|7z|rar|zip|tar|gz|tgz|bz2|xz)$", "", s, flags=re.I)
    s = re.sub(r"[\[\]【】]", " ", s)
    # 优先识别集数：先把 x264/x265/H264/H265 等编码替换掉，避免被当成「第264集」
    safe_raw = re.sub(r"(?:[xXhH]\.?26[45]|HEVC|AVC)", " ", raw)
    sea, ep = _ep_key(safe_raw)
    if ep:
        if sea:
            return "S%02dE%02d" % (sea, ep) if sea > 1 else "第%02d集" % ep
        return "第%02d集" % ep
    # 认不出集数：去掉分辨率/编码/发布组等技术字段，截短
    s = re.sub(r"(?:\d{3,4}[pP]|2160|1080|720|480|4K|WEB[- ]?DL|WEB|H\.?26[45]|x26[45]|HEVC|AAC|HDR|DV|10bit|BluRay|Giant|Force|ATV|[A-Za-z]{2,4}TV)", " ", s, flags=re.I)
    s = re.sub(r"[._]{2,}", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ._-")
    return (s[:22] or "视频")


def fmt_size(n):
    try:
        n = float(n)
    except Exception:
        return ""
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return ("%.1f%s" % (n, u)) if u != "B" else ("%d%s" % (n, u))
        n /= 1024.0
    return "%.1fPB" % n


def fmt_video_name(name, size=None):
    label = _clean_ep_label(name)
    if size:
        return "%s (%s)" % (label, fmt_size(size))
    return label


def is_url_like(v):
    if not isinstance(v, str):
        return False
    s = v.strip()
    return (s.startswith("http://") or s.startswith("https://")
            or s.startswith("./") or s.startswith("../")
            or s.startswith("file://") or s.endswith(".txt") or s.endswith(".json"))


# ------------------------------------------------------------------ CK 文件相对路径读取
def _ck_candidate_paths(v):
    """把一个路径展开成多个候选路径（兼容 OK影视/chaquopy 的常见目录）。
    脚本常在 ./app/ 子目录，而 CK 文件可能在兄弟目录 ./yule/，
    所以除脚本目录外，还要向上遍历父目录、以及 cwd 的父目录。"""
    s = str(v).strip()
    out = []
    if s.startswith("file://"):
        s = s[7:]
    if os.path.isabs(s):
        return [s]
    bases = []

    def _add(b):
        if b and b not in bases:
            bases.append(b)

    try:
        b = os.path.abspath(_BASE_DIR)
        for _ in range(6):
            _add(b)
            parent = os.path.dirname(b)
            if not parent or parent == b:
                break
            b = parent
    except Exception:
        pass
    try:
        cwd = os.getcwd()
        for _ in range(4):
            _add(cwd)
            parent = os.path.dirname(cwd)
            if not parent or parent == cwd:
                break
            cwd = parent
    except Exception:
        pass
    _add(".")
    for d in ("/sdcard", "/sdcard/Download", "/storage/emulated/0",
              "/storage/emulated/0/Download"):
        _add(d)
    for b in bases:
        out.append(os.path.normpath(os.path.join(b, s)))
    seen = set()
    uniq = []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def _read_local_file(v):
    """尝试按本地文件读取 v，成功返回文本，失败返回 None。"""
    s = str(v).strip()
    if not s or "\n" in s or len(s) > 512:
        return None
    looks_path = (s.endswith(".json") or s.endswith(".txt") or s.endswith(".ck")
                  or s.startswith("/") or s.startswith("./") or s.startswith("../")
                  or s.startswith("file://"))
    if not looks_path:
        return None
    tried = []
    for p in _ck_candidate_paths(s):
        tried.append(p)
        try:
            if os.path.isfile(p):
                with open(p, encoding="utf-8", errors="ignore") as f:
                    return f.read().strip()
        except Exception:
            continue
    try:
        log("CK文件未找到，已尝试:", " | ".join(tried[:12]))
    except Exception:
        pass
    return None


def read_site_value(v):
    """站点域名专用解析：域名原样返回，绝不当成远程内容 URL 去下载。
    仅当值是本地文件路径（.txt/.json/ 开头）时读取文件内容（支持多个域名写在文件里）。"""
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return jdumps(v)
    if not isinstance(v, str):
        return str(v)
    s = v.strip()
    # 只有"看起来是本地文件路径"才尝试读文件；http(s) 域名一律原样保留
    looks_path = (s.endswith(".json") or s.endswith(".txt") or s.endswith(".ck")
                  or s.startswith("./") or s.startswith("../") or s.startswith("file://")
                  or (s.startswith("/") and not s.startswith("//")))
    if looks_path:
        local = _read_local_file(s)
        if local is not None:
            return local
    return s


def read_ext_value(v):
    """把 ext 里的一项解析成文本内容：本地文件 / 网络 URL / 直接内容。"""
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return jdumps(v)
    if not isinstance(v, str):
        return str(v)
    s = v.strip()
    local = _read_local_file(s)
    if local is not None:
        return local
    if is_url_like(s) and (s.startswith("http://") or s.startswith("https://")):
        try:
            r = http(s, timeout=15)
            return (r.content or "").strip()
        except Exception:
            return ""
    return s


# =====================================================================
# 多线程分片下载器（对齐 CWP 原版 merge/m/f，纯标准库实现）
# 把网盘直链按 Range 切成 N 段，线程池并发下载后按序拼回，突破单连接限速。
# 同时原生支持播放器 Range 拖动；限块保证边下边播、快速起播。
# =====================================================================
_MT = {"thread": 16, "chunk": 128, "timeout": 30, "max_block": 8,
       "direct": False, "no_infinite": False, "stream": False}

# [夸克线程可配置] 默认16不变；ext.quark_thread / quarkThread 可自定义(1~64)。
# 只作用于夸克线路；百度/迅雷各自用固定线程，不受此项影响。
_QUARK_THREAD = 16


def _set_quark_thread(n):
    global _QUARK_THREAD
    try:
        if n is not None and str(n).strip() != "":
            _QUARK_THREAD = max(1, min(64, int(n)))
    except Exception:
        pass
    return _QUARK_THREAD


# 播放器每块请求一次 → 线程/连接反复创建，叠加每片新建连接的握手开销 = 持续卡顿。
# 改为模块级常驻池 + 线程本地 Session，worker 长期存活、连接跨分片跨请求复用。
_MT_POOL = None
_MT_POOL_LOCK = _threading.Lock() if _threading is not None else None


def _get_mt_pool():
    global _MT_POOL
    if _MT_POOL is None and _MT_POOL_LOCK is not None:
        with _MT_POOL_LOCK:
            if _MT_POOL is None:
                _MT_POOL = ThreadPoolExecutor(max_workers=64, thread_name_prefix="mtdl")
    return _MT_POOL
# 直链探测缓存：播放器边下边播每个分片都会调 mt_fetch，若每次都重新探测
# bytes=0-0 会多一次网络往返(RTT)，几千个分片累积＝起播慢+播放卡顿。
# 签名直链 URL 带 auth_key 每次播放唯一，用它做 key 天然隔离；TTL 覆盖有效期内同一播放。
_PROBE_CACHE = {}   # url -> (ts, total, support_range, ctype)
_PROBE_TTL = 3600

def mt_config(thread=None, chunk=None, timeout=None, max_block=None,
              direct=None, no_infinite=None, stream=None):
    """direct=1: 无限线路直出 CDN 直链；no_infinite=1: 不生成"-无限"线路。
    stream=1: 启用 java.io.PipedInputStream 边下边推（需配合流式补丁 APK）。"""
    try:
        if thread is not None:
            _MT["thread"] = max(1, min(64, int(thread)))
        if chunk is not None:
            _MT["chunk"] = max(1, min(8192, int(chunk)))
        if timeout is not None:
            _MT["timeout"] = max(5, min(120, int(timeout)))
        if max_block is not None:
            _MT["max_block"] = max(1, min(256, int(max_block)))
        if direct is not None:
            _MT["direct"] = bool(int(direct)) if not isinstance(direct, bool) else direct
        if no_infinite is not None:
            _MT["no_infinite"] = bool(int(no_infinite)) if not isinstance(no_infinite, bool) else no_infinite
        if stream is not None:
            _MT["stream"] = bool(int(stream)) if not isinstance(stream, bool) else stream
    except Exception:
        pass
    return dict(_MT)

def _is_signed_url(u):
    """夸克官方 CDN 签名直链（auth_key/token 在 URL 里完成鉴权）。"""
    low = str(u or "").lower()
    return ("auth_key=" in low or "driv.quark.cn" in low
            or "drive.quark.cn" in low or ("token=" in low and "quark" in low))


def _play_header(url, h):
    """多线程代理 header：确保客户端 UA + Referer，并保留 Cookie。
    夸克签名直链即使 auth_key 在 URL 里，CDN 仍要 Cookie 登录态鉴权；
    去掉 Cookie 会让分片请求返回 403 → 播放器一直转圈。直出能播就是证据。"""
    out = dict(h or {})
    out["User-Agent"] = UA_DL
    out.setdefault("Referer", "https://pan.quark.cn/")
    return out


def _should_direct(u, info=None):
    """是否直出（绕过本地多线程代理）。
    默认所有直链（含签名直链）都走多线程，对齐 jar 解决夸克无限卡顿。
    仅当用户显式配置 direct=1 / mt=0 时才直出，作为个别环境的兜底。"""
    info = info or {}
    if _MT.get("direct") or info.get("mt") == 0:
        return True
    return False

def _qk_format(info):
    """移植 jar 的 iso 处理：iso 文件返回 video/x-iso，其余 application/octet-stream。
    jar 在播放响应用的 format 字段里区分（C0454c.hh()/h()），OK 影视据此识别光盘镜像。"""
    return "video/x-iso" if (info or {}).get("iso") else "application/octet-stream"


def _parse_range(value, total):
    if not value:
        return (0, total - 1)
    m = re.search(r"bytes=(\d*)-(\d*)", str(value))
    if not m:
        return (0, total - 1)
    s, e = m.group(1), m.group(2)
    if not s and not e:
        return (0, total - 1)
    if not s:
        n = int(e or 0)
        return (max(0, total - n), total - 1)
    start = int(s)
    end = int(e) if e else total - 1
    if end >= total:
        end = total - 1
    if end < start:
        return (0, total - 1)
    return (start, end)


def _mt_range_once(url, headers, start, end, timeout, retry=2):
    h = dict(headers or {})
    h["Range"] = "bytes=%d-%d" % (start, end)
    want = end - start + 1
    last = None
    for _ in range(max(1, retry)):
        try:
            r = http_stream(url, headers=h, max_bytes=want, timeout=timeout)
            if r.code in (200, 206) and r.content:
                if r.code == 200 and len(r.content) > want:
                    return (r.content[:want], r.headers)
                return (r.content, r.headers)
            last = "status=%s len=%s" % (r.code, len(r.content or ""))
        except Exception as e:
            last = str(e)
    raise RuntimeError("分片下载失败 bytes=%d-%d: %s" % (start, end, last))


def _mt_resp_headers(src, start, end, total, support_range):
    out = {}
    for k in ("content-type", "accept-ranges", "etag", "last-modified"):
        if src and k in src:
            out[k] = src[k]
    out["Accept-Ranges"] = "bytes"
    if support_range and total > 0:
        out["Content-Range"] = "bytes %d-%d/%d" % (start, end, total)
    out["Content-Length"] = str(max(0, end - start + 1))
    out["Cache-Control"] = "no-store"
    return out


def mt_fetch(url, headers, thread=None, chunk=None, req_range=None, timeout=None):
    """多线程分片拉取，返回 (status, content_type, body, resp_headers)。"""
    thread = int(thread or _MT["thread"])
    chunk = int(chunk or _MT["chunk"])
    timeout = int(timeout or _MT["timeout"])
    h = dict(headers or {})
    # 强制客户端 UA：夸克 CDN 对普通浏览器 UA 不响应 Range，退回 200 整文件，
    # 这是「光跑流量没画面」根因。纠正被本地代理传入污染的 Chrome UA。
    h["User-Agent"] = UA_DL
    # 探测缓存命中：直接用上次的 total/support_range/ctype，省掉这次网络往返。
    _now = time.time()
    _hit = _PROBE_CACHE.get(url)
    probe = None
    total, support_range, ctype = 0, False, ""
    if _hit and _now - _hit[0] < _PROBE_TTL:
        total, support_range, ctype = _hit[1], _hit[2], _hit[3]
    else:
        # 流式只取第 1 字节：即使 CDN 不认 Range 返回 200 整文件也只读 1 字节即断开。
        probe = http_stream(url, headers=dict(h, Range="bytes=0-0"),
                            max_bytes=1, timeout=timeout, allow_redirects=True)
        cr = (probe.headers or {}).get("content-range") or ""
        m = re.search(r"/\s*(\d+)", cr)
        if probe.code == 206 and m:
            total = int(m.group(1))
            support_range = True
        else:
            cl = (probe.headers or {}).get("content-length") or ""
            if cl.isdigit():
                total = int(cl)
        ctype = (probe.headers or {}).get("content-type") or "application/octet-stream"
        if total > 0:
            _PROBE_CACHE[url] = (_now, total, support_range, ctype)
            if len(_PROBE_CACHE) > 300:
                for _k in [k for k, v in _PROBE_CACHE.items() if _now - v[0] >= _PROBE_TTL]:
                    _PROBE_CACHE.pop(_k, None)
    if total <= 0:
        if probe is None or (not probe.code and not (probe.content or b"")):
            raise RuntimeError("直链探测失败，无法连接源站")
        body = probe.content or b""
        return (probe.code or 200, "application/octet-stream", body,
                _mt_resp_headers(probe.headers, 0, max(0, total - 1), total, support_range))

    start, end = _parse_range(req_range, total)
    # 限块：播放器首次 bytes=0- 要整个文件时，只返回开头 max_block MB 让其起播。
    # 关键修复(大文件 moov)：MP4/MKV remux 的 moov atom 在文件末尾，播放器起播会
    # 请求末尾区间(如 bytes=-8388608)。若照旧"从头截断"，moov 被切掉→时长00:00转圈。
    # 规则：末尾区间(suffix 或起点在文件 60% 之后)保留尾部、不从头截；开头区间照旧限块快起播。
    max_bytes = max(1, _MT["max_block"]) * 1024 * 1024
    span = end - start + 1
    truncated = span > max_bytes   # 限块标记：对外必须按 206 分段响应，绝不能回 200
    if truncated:
        _rr = (req_range or "").strip()
        _suffix = bool(re.match(r"^bytes\s*=\s*-\d+\s*$", _rr, re.I))
        _is_tail = _suffix or (start >= int(total * 0.6))
        if _is_tail:
            start = end - max_bytes + 1  # 保留尾部，moov 完整
        else:
            end = start + max_bytes - 1  # 开头区间：限块快起播
    want = end - start + 1

    if not support_range or want <= 0:
        # 探测未拿到 206 时仍带 Range 头重试：部分签名 CDN 对 bytes=0-0 探测
        # 返回 200，但对正常分片区间是认 Range 的。http_stream 限长，绝不整文件下载。
        rh = dict(h)
        rh["Range"] = "bytes=%d-%d" % (start, end)
        r = http_stream(url, headers=rh, max_bytes=max(1, want), timeout=timeout)
        body = r.content or b""
        # 关键修复：源站返回 200（忽略 Range）时，body 是从 0 开始的前缀。
        # 请求的起点 start>0（如尾部 moov 区间）必须按 [start, start+want) 精确切片，
        # 原代码只有当 len(body)>start 才切、且尾部请求根本拿不到数据 → 时长00:00。
        if r.code == 200 and len(body) > start:
            body = body[start:start + want]
        real_end = min(start + len(body) - 1, total - 1) if total > 0 else start + len(body) - 1
        # 只要播放器带 Range 或我们做了限块，就必须伪装成 206 分段响应：
        # 若返回 200 + 截断 body，播放器会把开头几 MB 当成整个 45GB 文件 → 时长00:00转圈。
        pseudo = bool(req_range) or truncated
        status = 206 if pseudo else (r.code or 200)
        return (status, ctype, body,
                _mt_resp_headers(r.headers, start, real_end, total, pseudo))

    min_piece = max(1, chunk) * 256
    nseg = thread
    if want < min_piece * thread:
        nseg = max(1, want // min_piece)
    nseg = max(1, min(nseg, want))
    seg_size = max(1, (want + nseg - 1) // nseg)
    ranges = []
    cur = start
    while cur <= end:
        e = min(cur + seg_size - 1, end)
        ranges.append((cur, e))
        cur = e + 1

    parts = [None] * len(ranges)
    errors = []

    def _worker(i, s, e):
        try:
            parts[i] = _mt_range_once(url, h, s, e, timeout)[0]
        except Exception as ex:
            errors.append(str(ex))
            parts[i] = b""

    # 常驻线程池：不再每块请求新建/销毁线程。必须显式等待所有分片完成
    # （原 with 语句靠 shutdown(wait=True) 隐式等待，常驻池不会自动等）。
    pool = _get_mt_pool()
    if pool is not None:
        try:
            futs = [pool.submit(_worker, i, s, e) for i, (s, e) in enumerate(ranges)]
            for f in futs:
                try:
                    f.result()
                except Exception:
                    pass
        except Exception:
            for i, (s, e) in enumerate(ranges):
                _worker(i, s, e)
    else:
        for i, (s, e) in enumerate(ranges):
            _worker(i, s, e)

    if errors and not any(parts):
        raise RuntimeError("多线程下载全部失败: %s" % errors[0][:120])
    body = b"".join(parts)
    # 限块时即便 req_range 为空也必须回 206 + Content-Range：
    # 回 200 + 截断 body 会让播放器把开头几 MB 当成整个 45GB 文件 → 时长00:00转圈。
    pseudo = bool(req_range) or truncated
    status = 206 if pseudo else 200
    return (status, ctype, body,
            _mt_resp_headers({}, start, start + len(body) - 1, total, pseudo))


def _java_piped_stream(url, headers, req_range, total, thread, chunk, timeout):
    """边下边推（对齐 jar 的 C0216f）：不限块、滑动窗口、入队占位保序、
    N 线程并发下载、按序写管道，永不主动关闭——播放器边读边播，零卡顿循环。
    返回 java.io.InputStream；不可用返回 None → 调用方降级整块返回。"""
    try:
        from java.io import PipedInputStream, PipedOutputStream
        import threading as _th
        import collections as _co
    except Exception:
        return None

    # Java 层读 / Python 层写之间的小缓冲；真正的缓冲靠下面的 70MB 滑动窗口。
    try:
        pin = PipedInputStream(1024 * 1024)
        pout = PipedOutputStream(pin)
    except Exception:
        try:
            pin = PipedInputStream()
            pout = PipedOutputStream(pin)
        except Exception:
            return None

    start, end = _parse_range(req_range, total)
    # 对齐 jar(C0216f.e)：终点严格尊重播放器 Range——带明确终点就供到该终点，
    # bytes=0- 开放终点才供到文件末尾。绝不越过播放器声明的边界，否则管道实际
    # 字节数与对外 Content-Range 声明不符 → 内核判定流损坏 → 从头重载(老问题根因)。
    # 流式不限块，靠 70MB 滑动窗口流控，边下边播。
    piece = max(1, int(chunk)) * 1024
    WINDOW = 70 * 1024 * 1024          # 对齐 jar 的 73400320 领先窗口
    nprod = max(1, int(thread))

    q = _co.deque()                     # [(s, e, data, done)]，入队顺序即下载顺序
    cond = _th.Condition()
    st = {"cur": start, "consumed": start, "stop": False, "err": None,
          "dl_bytes": 0, "dl_t0": time.time(), "dl_fail": 0}

    def _producer():
        while True:
            with cond:
                if st["stop"]:
                    return
                s = st["cur"]
                if s > end:
                    return
                # 领先播放器超过 70MB 就暂停下载（jar 第91行同款流控）
                while (s - st["consumed"]) >= WINDOW and not st["stop"]:
                    cond.wait()
                if st["stop"]:
                    return
                e = min(s + piece - 1, end)
                st["cur"] = e + 1
                slot = [s, e, None, False]   # 占位入队，锁内保证顺序
                q.append(slot)
            # 对齐 jar(C0216f.a 第95-120行)：下载失败 sleep 后持续重试，
            # 绝不填零字节、绝不跳过。零字节帧会被解码器判为损坏 → 内核从头重载(老问题根因)。
            piece_timeout = min(timeout or 30, 6)
            data = b""
            attempt = 0
            while not data:
                with cond:
                    if st["stop"]:
                        return
                try:
                    data = _mt_range_once(url, headers, s, e, piece_timeout, retry=1)[0] or b""
                except Exception as ex:
                    with cond:
                        st["err"] = str(ex)
                if not data:
                    attempt += 1
                    time.sleep(min(1.0, 0.2 * attempt))  # jar sleep 1s 重试，退避封顶
            with cond:
                slot[2] = data
                slot[3] = True
                st["dl_bytes"] += len(data)
                cond.notify_all()


    def _consumer():
        written, t0 = 0, time.time()
        try:
            while True:
                with cond:
                    while not q and not st["stop"]:
                        # 全部切完且队列已空 → 供数结束
                        if st["cur"] > end:
                            st["stop"] = True
                            break
                        cond.wait(timeout=2)
                    if st["stop"] and not q:
                        break
                    if not q:
                        continue
                    slot = q[0]
                    while not slot[3] and not st["stop"]:
                        cond.wait()
                    data = slot[2]
                    q.popleft()
                    st["consumed"] = slot[1] + 1
                    cond.notify_all()
                if not data:
                    # 关键防断流：某片重试耗尽也不能中断整条流，否则播几分钟就断。
                    # 跳过该片继续供后续数据（MKV 有时间戳，播放器能容忍偶发缺片）。
                    with cond:
                        st["skipped"] = st.get("skipped", 0) + 1
                    continue
                try:
                    pout.write(data)
                    written += len(data)
                except Exception:
                    with cond:
                        st["stop"] = True
                    break
        finally:
            try:
                pout.close()
            except Exception:
                pass
            dt = max(0.001, time.time() - t0)
            ddt = max(0.001, time.time() - st["dl_t0"])
            log("stream piped %d bytes / %.2fs = %.2f MB/s | download %d bytes / %.2fs = %.2f MB/s, fail=%d (no-block, chunk=%dKB, thread=%d)" %
                (written, dt, written / dt / 1048576.0,
                 st["dl_bytes"], ddt, st["dl_bytes"] / ddt / 1048576.0,
                 st["dl_fail"], piece // 1024, nprod))

    for _ in range(nprod):
        _th.Thread(target=_producer, daemon=True).start()
    _th.Thread(target=_consumer, daemon=True).start()
    return pin

# [跨壳兼容] FongMi App 内置 NanoHTTPD 代理：端口 9978~9998，路径 /proxy。
# 该服务由 App 进程启动，与播放器同网络空间，所有 FongMi 系(OK/魔改版)都能访问，
# 请求会被 App 转交当前 Spider 的 localProxy(params) → mt_proxy_handle 真正取流。
# 探测到端口即认定 App 代理可用；未探测到才回退 Python 自起 HTTP。
_APP_PROXY = {"port": 0, "ts": 0.0, "mode": "auto"}   # mode: auto/app/local


def _set_proxy_mode(mode):
    """由 init 读取 ext.proxy_mode：auto(默认)/app/local。"""
    m = str(mode or "auto").strip().lower()
    _APP_PROXY["mode"] = m if m in ("auto", "app", "local") else "auto"
    _APP_PROXY["port"] = 0
    _APP_PROXY["ts"] = 0.0


def _app_proxy_port():
    """探测 FongMi App 内置代理端口(9978~9998)，带 TTL 缓存。返回端口号或 0。"""
    now = time.time()
    if now - _APP_PROXY["ts"] < 120:
        return _APP_PROXY["port"] if _APP_PROXY["port"] > 0 else 0
    import socket as _sk
    found = 0
    for _p in range(9978, 9999):
        _s = None
        try:
            _s = _sk.socket()
            _s.settimeout(0.1)
            if _s.connect_ex(("127.0.0.1", _p)) == 0:
                found = _p
        except Exception:
            pass
        finally:
            if _s is not None:
                try:
                    _s.close()
                except Exception:
                    pass
        if found:
            break
    _APP_PROXY["port"] = found if found else -1
    _APP_PROXY["ts"] = now
    log("App代理端口探测:", found or "未发现(回退自起HTTP)")
    return found


def _app_proxy_url(url, headers=None, thread=None, chunk=None):
    """拼 FongMi App 内置代理 URL。localProxy 从 query 解析 url/header/thread。"""
    p = _app_proxy_port()
    if not p:
        return ""
    parts = ["url=" + urllib.parse.quote(url, safe=""),
             "thread=%d" % int(thread or _MT["thread"])]
    h = dict(headers or {})
    if h:
        parts.append("header=" + urllib.parse.quote(jdumps(h), safe=""))
    if chunk:
        parts.append("chunk=%d" % int(chunk))
    return "http://127.0.0.1:%d/proxy?" % p + "&".join(parts)


_GO_BASE = "http://127.0.0.1:5266"
_GO_STATE = {"alive": None, "ts": 0.0}   # ping 结果缓存，避免每次播放都探测


def _go_alive(url=None, headers=None):
    """探测 GO 多线程代理(127.0.0.1:5266)是否【真的能代理网盘视频】。
    [普通壳兼容] 不能只靠 ping：部分非 OK 壳子也占用 5266 且能回 'ok'，
    但没有 OK 的 CWP jar 网盘适配，实际代理不了网盘直链 → 播不了。
    因此 ping 通过后，再用真实直链经 GO 拉 1KB 验证；拉不到即判离线，
    由 build_mt_url 改走 App 内置代理(跨壳通用)。带 TTL 缓存避免逐集探测拖慢详情。"""
    now = time.time()
    ttl = 60 if _GO_STATE["alive"] else 10
    if _GO_STATE["alive"] is not None and now - _GO_STATE["ts"] < ttl:
        return _GO_STATE["alive"]
    alive = False
    try:
        r = http_stream(_GO_BASE + "/api/ping", max_bytes=64, timeout=1)
        body = (r.content or b"").decode("utf-8", "ignore").strip()
        alive = (r.code == 200 and "ok" in body.lower())
    except Exception:
        alive = False
    # 功能性验证：ping 通过不代表能代理网盘，用真实直链经 GO 拉一小段确认。
    # 只有 OK 影视的 CWP jar 才能正确处理；普通壳即便 ping 误判也会在此被判离线。
    if alive and url:
        try:
            hh = dict(headers or {})
            parts = ["url=" + urllib.parse.quote(url, safe=""), "thread=1"]
            if hh:
                parts.append("header=" + urllib.parse.quote(jdumps(hh), safe=""))
            rr = http_stream(_GO_BASE + "?" + "&".join(parts),
                             headers=dict(hh, Range="bytes=0-1023"),
                             max_bytes=1024, timeout=3)
            if not (rr.code in (200, 206) and len(rr.content or b"") > 0):
                alive = False
        except Exception:
            alive = False
    _GO_STATE["alive"] = alive
    _GO_STATE["ts"] = now
    log("GO多线程探测:", "在线" if alive else "离线(改走App内置代理/自起HTTP)")
    return alive


# =====================================================================
import lzma as _lzma7z

_7Z_MAGIC = b"7z\xbc\xaf\x27\x1c"
_Z7_CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".z7cache") if "__file__" in globals() else "/tmp/.z7cache"
try:
    os.makedirs(_Z7_CACHE_DIR, exist_ok=True)
except Exception:
    _Z7_CACHE_DIR = "/tmp"
_Z7_MAX_CACHE = 6          # 最多保留几个解压缓存文件（超出删最旧）
_Z7_CHUNK = 1 << 20        # 每次下载 1MB 压缩数据
_Z7_TIMEOUT = 30


def _z7_parse_header(sig, nh):
    """严格解析 7z header，返回 (packsize, dict_size, unpack_size)；失败 None。
    按 7z 格式顺序解析 MainStreamsInfo -> Folder/Coder -> CodersUnpackSize，
    不用宽松字节扫描（会把文件名/size 里的字节误当成 coder 参数）。"""
    import struct as _st
    try:
        if len(sig) < 32 or sig[:6] != _7Z_MAGIC:
            return None
        packsize = _st.unpack("<Q", sig[12:20])[0]
        if not nh or nh[0] != 0x01:      # kHeader
            return None
        class _R(object):
            def __init__(self, b): self.b = b; self.p = 0
            def byte(self):
                x = self.b[self.p]; self.p += 1; return x
            def u64(self):
                first = self.byte(); mask = 0x80; val = 0
                for k in range(8):
                    if not (first & mask):
                        return val | ((first & (mask - 1)) << (8 * k))
                    val |= self.byte() << (8 * k); mask >>= 1
                return val
        r = _R(nh)
        r.byte()                          # 0x01 kHeader
        dict_size = 0; unpack_size = 0
        def streams_info(r):
            nonlocal dict_size, unpack_size
            while True:
                sid = r.byte()
                if sid == 0x00:           # kEnd
                    return
                if sid == 0x02:           # ArchiveProperties
                    while True:
                        pid = r.byte()
                        if pid == 0x00: break
                        sz = r.u64(); r.p += sz
                    continue
                if sid == 0x03:           # AdditionalStreamsInfo
                    continue
                if sid == 0x06:           # PackInfo
                    r.u64(); n = r.u64()
                    while True:
                        t = r.byte()
                        if t == 0x00: break
                        if t == 0x09:
                            for _ in range(n): r.u64()
                        elif t == 0x0A:
                            al = r.byte(); cnt = n - (0 if al else 1)
                            for _ in range(cnt): r.u64()
                    continue
                if sid == 0x07:           # UnpackInfo
                    r.byte()              # 0x0B kFolder
                    nf = r.u64(); r.byte()  # external
                    coders = []
                    for _ in range(nf):
                        nc = r.u64()
                        for _ in range(nc):
                            main = r.byte(); ids = main & 0x0F
                            method = nh[r.p:r.p + ids]; r.p += ids
                            props = None
                            if main & 0x20:
                                ps = r.u64(); props = nh[r.p:r.p + ps]; r.p += ps
                            nin = nout = 1
                            if main & 0x10:
                                nin = r.u64(); nout = r.u64()
                            coders.append((method, props, nin, nout))
                    for method, props, nin, nout in coders:
                        if method == b"\x21" and props:
                            pv = props[0]
                            if pv <= 40:
                                dict_size = (2 | (pv & 1)) << (pv // 2 + 11)
                    total_out = sum(c[3] for c in coders)
                    bind = total_out - 1
                    r.p += 8 * bind
                    total_in = sum(c[2] for c in coders)
                    npack = total_in - bind
                    if npack > 1: r.p += 8 * npack
                    continue
                if sid == 0x0C:           # CodersUnpackSize
                    for _ in range(1):    # 单流（视频）
                        v = r.u64()
                        if 0 < v < (1 << 42): unpack_size = v
                    continue
                if sid == 0x0A:           # CRC
                    al = r.byte(); cnt = r.u64() if al else 1
                    r.p += 4 * cnt
                    continue
                if sid == 0x11:           # FilesInfo
                    return
        # 顶层：读掉 0x01 后先进 ArchiveProperties/StreamsInfo 循环
        while r.p < len(nh):
            sid = r.byte()
            if sid == 0x00: break
            if sid == 0x02:
                while True:
                    pid = r.byte()
                    if pid == 0x00: break
                    sz = r.u64(); r.p += sz
                continue
            if sid == 0x04:
                streams_info(r)
                continue
            if sid == 0x11:
                break
            break
        if not dict_size or not unpack_size:
            return None
        return packsize, dict_size, unpack_size
    except Exception:
        return None



# ---- [RAR5屏蔽] 识别伪装成 .7z 的 RAR5 压缩包 ---------------------------
# RAR5 魔数 Rar!\x1a\x07\x01\x00。这类文件用标准库 lzma 无法解压，
# 播放器直出会报 Container Unsupported。这里在拿直链后探测一次，命中即屏蔽。
_RAR5_MAGIC = b"Rar!\x1a\x07\x01\x00"
_RAR5_SENTINEL = "rar5://blocked"   # build_mt_url 命中 RAR5 时返回的哨兵地址
_RAR5_TIP = "此集是 RAR5 防和谐压缩包（伪装成 .7z），当前播放环境无法解压，已屏蔽。请换其他线路或跳过此集。"


_HEAD_CACHE = {}   # url -> (ts, head64)：直链头终身不变，缓存供 RAR5/7z 共用


def _read_head(url, headers=None, timeout=8):
    """读直链前 64 字节并缓存。probe_rar5 与 _z7_probe 共用这一次请求。"""
    now = time.time()
    hit = _HEAD_CACHE.get(url)
    if hit and now - hit[0] < 3600:
        return hit[1]
    try:
        h = dict(headers or {})
        h["Range"] = "bytes=0-63"
        r = http_stream(url, headers=h, max_bytes=64, timeout=timeout)
        head = (r.content or b"")[:64]
    except Exception:
        head = b""
    if head:
        _HEAD_CACHE[url] = (now, head)
    return head


def probe_rar5(url, headers=None, timeout=10):
    """读直链头 8 字节判断是否 RAR5；非 RAR5 / 出错返回 False。（复用共享头缓存）"""
    try:
        return _read_head(url, headers, timeout)[:8] == _RAR5_MAGIC
    except Exception:
        return False


def _z7_probe(url, headers=None, timeout=12):
    """轻量探测：读 7z 头拿解压参数。非 7z 返回 None。（复用共享头缓存）"""
    try:
        sig = _read_head(url, headers, timeout)
        if len(sig) < 32 or sig[:6] != _7Z_MAGIC:
            return None
        import struct as _st
        packsize = _st.unpack("<Q", sig[12:20])[0]
        nhsize = _st.unpack("<Q", sig[20:28])[0]
        nhpos = 32 + packsize
        h2 = dict(headers or {})
        h2["Range"] = "bytes=%d-%d" % (nhpos, min(nhpos + max(nhsize, 64) - 1, nhpos + 8191))
        r2 = http_stream(url, headers=h2, max_bytes=8192, timeout=timeout)
        nh = r2.content or b""
        return _z7_parse_header(sig, nh[:max(nhsize, 64)])
    except Exception:
        return None


class _Z7Stream(object):
    """单个 7z 项的解压状态机：后台顺序下载+LZMA2 解压，落缓存文件。
    对外提供 read(start, n) 从"解压后的视频"按位置读取。"""
    def __init__(self, url, headers, packsize, dict_size, unpack_size, refresh=None):
        self.url = url
        self.headers = dict(headers or {})
        self.packsize = int(packsize)
        self.dict_size = int(dict_size)
        self.unpack_size = int(unpack_size)
        self.refresh = refresh
        self.path = os.path.join(_Z7_CACHE_DIR, "z7_%016x.mkv" % (hash((url, packsize)) & 0xFFFFFFFFFFFFFFFF))
        self.size = 0                 # 已解压字节数
        self.done = False
        self.err = ""
        self.lock = __import__("threading").Lock()
        self.ev = __import__("threading").Event()
        self._srange = 32             # 压缩数据读取游标（从 offset 32 开始）
        self._stop = False
        # 缓存命中：已完成且大小一致直接复用
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) == self.unpack_size:
                self.size = self.unpack_size
                self.done = True
                self.ev.set()
                return
        except Exception:
            pass
        self._gc()
        __import__("threading").Thread(target=self._run, daemon=True).start()

    def _gc(self):
        try:
            fs = [os.path.join(_Z7_CACHE_DIR, f) for f in os.listdir(_Z7_CACHE_DIR) if f.startswith("z7_")]
            fs.sort(key=lambda p: os.path.getmtime(p))
            while len(fs) >= _Z7_MAX_CACHE:
                os.remove(fs.pop(0))
        except Exception:
            pass

    def _run(self):
        dec = None
        fp = None
        try:
            fp = open(self.path, "wb")
            dec = _lzma7z.LZMADecompressor(format=_lzma7z.FORMAT_RAW,
                                          filters=[{"id": _lzma7z.FILTER_LZMA2, "dict_size": self.dict_size}])
            end = 32 + self.packsize
            while self._srange < end and not self._stop:
                ce = min(end - 1, self._srange + _Z7_CHUNK - 1)
                h = dict(self.headers)
                h["Range"] = "bytes=%d-%d" % (self._srange, ce)
                r = http_stream(self.url, headers=h, max_bytes=ce - self._srange + 1, timeout=_Z7_TIMEOUT)
                data = r.content or b""
                if not data:
                    # 直链过期尝试刷新
                    if self.refresh:
                        try:
                            res = self.refresh() or ("", {})
                            if isinstance(res, (list, tuple)) and len(res) >= 2 and res[0]:
                                self.url, self.headers = res[0], dict(res[1] or {})
                                continue
                        except Exception:
                            pass
                    raise RuntimeError("下载 7z 数据为空")
                try:
                    out = dec.decompress(data)
                except Exception as de:
                    # 有些包尾部带结束标记，last 块解码可能报错，忽略已够数据的情况
                    if self.size >= self.unpack_size:
                        break
                    raise de
                if out:
                    fp.write(out)
                    self.size += len(out)
                    self.ev.set()
                self._srange += len(data)
                if dec.eof or self.size >= self.unpack_size:
                    break
            try:
                fp.flush()
            except Exception:
                pass
            self.done = True
        except Exception as e:
            self.err = str(e)[:160]
            self.done = True
            self.ev.set()
        finally:
            try:
                if fp: fp.close()
            except Exception:
                pass
            self.ev.set()

    def wait(self, need, timeout=None):
        """等待已解压到 need 字节（或完成/出错）。"""
        t0 = __import__("time").monotonic()
        while self.size < need and not self.done:
            self.ev.wait(0.2)
            self.ev.clear()
            if timeout and __import__("time").monotonic() - t0 > timeout:
                return False
        return self.size >= need or self.done

    def read(self, start, n):
        """从解压缓存读 n 字节；必要时等待后台解压到位。"""
        need = start + n
        if not self.wait(need, timeout=None):
            return b""
        try:
            with open(self.path, "rb") as fp:
                fp.seek(start)
                return fp.read(n)
        except Exception:
            return b""



def build_mt_url(url, headers=None, thread=None, chunk=None, refresh=None):
    """把真实直链包装成多线程代理地址。
    优先用 jar 的 GO 多线程代理(不断流)，在线则拼 GO URL(对齐 C0130l/Pan.processPan)；
    GO 不在线时走 Python 本地多线程代理（LocalStreamProxy），返回 http://127.0.0.1 代理地址；注册失败才回退裸直链。"""
    # [RAR5屏蔽] 命中 RAR5 直接返回哨兵，交由 play() 转成明确提示
    try:
        if probe_rar5(url, headers):
            return _RAR5_SENTINEL
    except Exception:
        pass
    thread = int(thread or _MT["thread"])
    chunk = int(chunk or _MT["chunk"])
    h = dict(headers or {})
    # [7z防和谐] 先探测直链是否为 LZMA2 压缩包（仅读头，代价极小）；
    # 是则走本地流式解压代理，播放器拿到的是真正的 MKV 视频字节。
    try:
        _z7 = _z7_probe(url, headers)
        if _z7:
            _zp = LocalStreamProxy.instance()
            _zsid = _zp.register_z7(url, headers, _z7, refresh=refresh)
            if _zsid:
                return _zp.base_url() + "/z/" + _zsid
    except Exception as _ze:
        log("7z探测失败，按普通流处理", str(_ze)[:80])
    # [普通壳兼容] proxy_mode=app 强制跳过 GO 5266；auto 走功能性验证
    if _APP_PROXY["mode"] != "app" and _go_alive(url, h):
        parts = ["url=" + urllib.parse.quote(url, safe=""), "thread=%d" % thread]
        _is_baidu = ("baidupcs.com" in url) or ("baidu.com" in url)
        if _is_baidu:
            # 百度链路维持原样（用户实测正常）：key=quark&type=quark + header
            parts += ["chunk=%d" % chunk, "key=quark", "type=quark"]
            if h:
                parts.append("header=" + urllib.parse.quote(jdumps(h), safe=""))
        else:
            # [换血-龙龙网盘夸克GO] 内置 GO(fishgo) 靠 header JSON 传 Cookie/UA 给分片鉴权；
            # 统一 url+thread+chunk+header，绝不加 key=quark&type=quark（fishgo 不认，会加载失败）。
            # file/download 登录态直链靠这里的 header 鉴权，否则 403 转圈。
            parts.append("chunk=%d" % chunk)
            if h:
                parts.append("header=" + urllib.parse.quote(jdumps(h), safe=""))
        return _GO_BASE + "?" + "&".join(parts)
    # [普通壳兼容] GO 离线后统一优先走插件自起 HTTP(/s/) —— 实测普通壳(臻品/Fongmi)
    # 能访问插件自起端口，且 /s/ 不依赖 App 的 Java 流透传补丁，稳定可播。
    # App 内置代理(/proxy)在部分壳子因缺该补丁返回 500，故降为最后兜底：
    #   proxy_mode=app → 强制 App 代理优先；local → 只用自起 HTTP；auto(默认) → 自起 HTTP 优先。
    def _try_local():
        try:
            _p = LocalStreamProxy.instance()
            _s = _p.register(url, h, refresh=refresh, threads=thread)
            if _s:
                return _p.base_url() + "/s/" + _s
        except Exception as _e:
            log("自起HTTP注册失败", str(_e)[:120])
        return ""

    def _try_app():
        if _APP_PROXY["mode"] == "local":
            return ""
        try:
            return _app_proxy_url(url, h, thread, chunk)
        except Exception as _e:
            log("App代理构造失败", str(_e)[:80])
        return ""

    # app 模式：App 代理优先；否则（auto/local）自起 HTTP 优先
    if _APP_PROXY["mode"] == "app":
        _u = _try_app() or _try_local()
    else:
        _u = _try_local() or _try_app()
    if _u:
        return _u
    return url


# =====================================================================
# 本地多线程代理 LocalStreamProxy（移植自网盘聚合参考实现第 1392-2060 行）
# 差别：去掉对 Config.PROXY_* 与 requests 的依赖——并发/超时取本文件 _MT
# （thread=16、timeout=30），块大小等就地取常量；上游拉取复用本文件的
# http_stream（requests 线程本地 Session，缺失时 urllib 兜底），连接复用
# 靠 http_stream 的线程本地 Session，不再另建 requests Session 池。
# 工作方式：播放器像播普通 http 直链一样访问 http://127.0.0.1:<port>/s/<sid>，
# 本类在 Python 侧按 64KB 块多线程 Range 拉上游（首屏单连接先拉 192KB 快起播，
# 其余块 W 线程并发填缓冲；慢块 hedge 重拉；401/403/410/412 调 refresh 重取链）。
# 懒启动：只在 build_mt_url 第一次注册时起服务（127.0.0.1:0 自动选端口），
# daemon 线程，不阻塞 Spider init/home/search/category。
# 注意：不要与文件里已有的 mt_proxy_handle / Spider.localProxy 混淆——那是靠
# App 的旧 proxy 桥接 Java 代理转 Python localProxy 的流式桥，在 5.1.6 上
# 走不通，保留不动；本代理直接返回 App 能直接播的 http://127.0.0.1 地址。
# =====================================================================
_LSP_BLOCK = 65536            # 分块大小 64KB（每块一个 Range 请求）
_LSP_SEEK_HEAD = 196608       # 首屏单连接预拉 192KB，快起播
_LSP_BURST_MIN = 4            # 自适应并发下限
_LSP_BURST_MAX = 28           # 自适应并发上限
_LSP_ADAPT_WINDOW = 24        # 自适应统计滑动窗口（块数）
_LSP_HEDGE_AFTER = 1.2        # 慢块超过 1.2 秒未回即 hedge 重拉
_LSP_MAX_RESCUE = 4           # 单次拉流最多 hedge/救援次数
_LSP_CACHE_MAX_MB = 64        # 块缓存上限 64MB（LRU 淘汰）
_LSP_CACHE_MAX_BLOCKS = 4096  # 块缓存块数上限
_LSP_CACHE_TTL = 600          # 缓存块有效期（秒）
_LSP_MAX_ITEMS = 96           # 注册项上限（超了清最早一半）
_LSP_REFRESH_COOLDOWN = 15    # 直链刷新冷却（秒）
_LSP_FETCH_RETRY = 3          # 单块拉取重试次数
_LSP_SNIFF_BYTES = 512        # 嗅探字节数
_LSP_HEAD_BYTES = 131072      # 封装头解析读取字节数
_LSP_PROBE_BYTES = 256        # /probe 探测字节数


class LocalStreamProxy(object):
    _inst = None

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def __init__(self):
        import threading as _th
        import collections as _co
        self._th = _th
        self._co = _co
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = _th.Lock()
        # 块级内存缓存（全局 LRU）：同一 sid 已拉过的块直接命中，来回拖动秒回。
        self._cache = _co.OrderedDict()
        self._cache_lock = _th.Lock()
        self._cache_bytes = 0

    # ---------- 服务端 ----------
    def _ensure_server(self):
        if self._srv is not None:
            return True
        try:
            import http.server as _hs
            import socketserver as _ss
            outer = self

            class _Handler(_hs.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, *a):
                    pass

                def do_HEAD(self):
                    self.do_GET()

                def do_GET(self):
                    outer._handle(self)

            class _Server(_ss.ThreadingMixIn, _hs.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True

            self._srv = _Server(("127.0.0.1", 0), _Handler)
            self._port = self._srv.server_address[1]
            self._th.Thread(target=self._srv.serve_forever,
                            kwargs={"poll_interval": 0.3}, daemon=True).start()
            log("本地代理已启动", self.base_url())
            return True
        except Exception as e:
            log("本地代理启动失败", str(e)[:120])
            self._srv = None
            return False

    def base_url(self):
        return "http://127.0.0.1:%d" % self._port

    def register(self, url, headers=None, size=0, refresh=None, threads=None):
        if not url or not self._ensure_server():
            return ""
        with self._lock:
            self._seq += 1
            sid = "%08x" % ((self._seq * 2654435761) & 0xFFFFFFFF)
            burst = int(threads or _MT.get("thread") or 16)
            burst = max(_LSP_BURST_MIN, min(_LSP_BURST_MAX, burst))
            self._items[sid] = {"url": url, "headers": dict(headers or {}),
                                "size": int(size or 0), "refresh": refresh,
                                "threads": burst,
                                "_adapt": {"stats": self._co.deque(maxlen=_LSP_ADAPT_WINDOW),
                                           "threads": burst}}
            if len(self._items) > _LSP_MAX_ITEMS:
                for k in list(self._items.keys())[:_LSP_MAX_ITEMS // 2]:
                    self._items.pop(k, None)
        return sid

    def register_z7(self, url, headers=None, meta=None, refresh=None):
        """注册一个 7z 解压项，返回 sid；播放器通过 /z/<sid> 读取解压后的视频。"""
        if not url or not meta or not self._ensure_server():
            return ""
        with self._lock:
            self._seq += 1
            sid = "z%07x" % ((self._seq * 2654435761) & 0x7FFFFFFF)
            self._items[sid] = {
                "z7": _Z7Stream(url, headers, meta[0], meta[1], meta[2], refresh=refresh),
                "ctype": "video/x-matroska", "url": url,
            }
            if len(self._items) > _LSP_MAX_ITEMS:
                for k in list(self._items.keys())[:_LSP_MAX_ITEMS // 2]:
                    self._items.pop(k, None)
        return sid

    def _total_size(self, it):
        if it.get("size"):
            return it["size"]
        try:
            h = dict(it["headers"])
            h["Range"] = "bytes=0-0"
            r = http_stream(it["url"], headers=h, max_bytes=1,
                            timeout=int(_MT.get("timeout") or 30))
            m = re.search(r"/(\d+)\s*$", (r.headers or {}).get("content-range") or "")
            if m:
                it["size"] = int(m.group(1))
            else:
                cl = (r.headers or {}).get("content-length") or ""
                if cl.isdigit():
                    it["size"] = int(cl)
            ct = (r.headers or {}).get("content-type")
            if ct:
                it["ctype"] = ct
        except Exception:
            pass
        return it.get("size") or 0

    @staticmethod
    def _parse_range(hdr, total):
        start, end = 0, (total - 1 if total else 0)
        if hdr:
            m = re.search(r"bytes=(\d*)-(\d*)", hdr)
            if m:
                s, e = m.group(1), m.group(2)
                if s == "" and e:
                    n = int(e)
                    start = max(0, total - n)
                    end = total - 1
                else:
                    start = int(s or 0)
                    end = int(e) if e else (total - 1 if total else start)
        if total and end >= total:
            end = total - 1
        if end < start:
            end = start
        return start, end

    # ---------- 直链过期刷新 ----------
    def _maybe_refresh(self, it):
        if not it.get("refresh"):
            return False
        lock = it.setdefault("_rlock", self._th.Lock())
        with lock:
            if time.time() - it.get("_refreshed_at", 0) < _LSP_REFRESH_COOLDOWN:
                return bool(it.get("url"))
            it["_refreshed_at"] = time.time()
            try:
                res = it["refresh"]() or ("", {})
            except Exception:
                return False
            if isinstance(res, (list, tuple)) and len(res) >= 2 and res[0]:
                it["url"] = res[0]
                it["headers"] = dict(res[1] or {})
                it["size"] = 0
                it.pop("_sniffed", None)
                it["shift"] = 0
                log("本地代理直链已刷新", str(res[0])[:80])
                return True
            return False

    # ---------- 上游拉流 ----------
    def _fetch_block(self, it, start, end):
        sh = int(it.get("shift") or 0)
        want = end - start + 1
        expected = start + sh
        cached = self._cache_get(it, expected, want)
        if cached is not None:
            it["_cache_hits"] = it.get("_cache_hits", 0) + 1
            self._adapt_record(it, 10 * 1024 * 1024, False)
            return cached
        t0 = time.monotonic()
        throttled = False
        timeout = int(_MT.get("timeout") or 30)
        for attempt in range(_LSP_FETCH_RETRY):
            try:
                h = dict(it["headers"])
                h["Range"] = "bytes=%d-%d" % (expected, end + sh)
                r = http_stream(it["url"], headers=h, max_bytes=want, timeout=timeout)
                status = r.code or 0
                if status in (429, 503):
                    throttled = True
                    if attempt < 2:
                        time.sleep(min(5.0, 0.5 * (attempt + 1)))
                        continue
                    self._adapt_record(it, 0, True)
                    return b""
                if status != 206:
                    if status in (401, 403, 410, 412) and self._maybe_refresh(it):
                        continue
                    # 源站忽略 Range 回 200：只有从 0 开始的块能直接用前缀数据。
                    if status == 200 and expected == 0 and r.content and len(r.content) >= want:
                        data = bytes(r.content[:want])
                        self._adapt_record(it, want / max(1e-6, time.monotonic() - t0), throttled)
                        self._cache_put(it, expected, want, data)
                        return data
                    self._adapt_record(it, 0, status >= 500 or status == 429)
                    return b""
                cr = (r.headers or {}).get("content-range") or ""
                m = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", cr, re.I)
                if m and int(m.group(1)) != expected:
                    return b""
                data = bytes(r.content or b"")[:want]
                if len(data) >= want:
                    elapsed = max(1e-6, time.monotonic() - t0)
                    self._adapt_record(it, want / elapsed, throttled)
                    self._cache_put(it, expected, want, data)
                    return data
                # 短包（连接中途断开）：重试补拉。
            except Exception:
                pass
        self._adapt_record(it, 0, throttled)
        return b""

    def _sniff(self, it):
        if "_sniffed" in it:
            return
        it["_sniffed"] = True
        head = b""
        try:
            need = max(_LSP_SNIFF_BYTES, _LSP_HEAD_BYTES)
            head = self._fetch_range(it, 0, need - 1) or b""
        except Exception:
            pass
        it["shift"], it["ctype"] = self._sniff_head(head, it.get("url") or "")
        it["faststart"], it["moov_end"], it["head_end"] = self._parse_head_layout(
            head, it.get("url") or "", it.get("ctype") or "")

    @staticmethod
    def _sniff_head(head, url):
        shift, ctype = 0, ""
        if head:
            i = head.find(b"\x1a\x45\xdf\xa3", 0, 48)
            j = head.find(b"ftyp", 0, 48)
            if j >= 4 and not (8 <= int.from_bytes(head[j - 4:j], "big") <= 64):
                j = -1
            if i >= 0 and (j < 4 or i <= j - 4):
                shift, ctype = i, "video/x-matroska"
            elif j >= 4:
                shift = j - 4
                ctype = "video/quicktime" if head[j + 4:j + 6] == b"qt" else "video/mp4"
            elif head[:3] == b"FLV":
                ctype = "video/x-flv"
            elif len(head) >= 377 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47:
                ctype = "video/mp2t"
            elif head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
                ctype = "audio/mpeg"
        if not ctype:
            ctype = LocalStreamProxy._ext_mime(url)
        return shift, ctype

    @staticmethod
    def _ext_mime(url):
        ext = os.path.splitext((url or "").split("?")[0].lower())[1]
        return {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".flv": "video/x-flv",
                ".ts": "video/mp2t", ".m3u8": "application/vnd.apple.mpegurl",
                ".avi": "video/x-msvideo", ".mov": "video/quicktime"}.get(ext, "video/mp4")

    # ---------- 块级内存缓存（key 含上游实际偏移 expected，避免 shift 变化后命中错块） ----------
    def _cache_get(self, it, expected, want):
        key = (it.get("url", ""), expected, want)
        now = time.time()
        with self._cache_lock:
            ent = self._cache.get(key)
            if not ent:
                return None
            data, ts, hits = ent
            if now - ts > _LSP_CACHE_TTL:
                self._cache.pop(key, None)
                self._cache_bytes -= len(data)
                return None
            self._cache[key] = (data, ts, hits + 1)
            self._cache.move_to_end(key)
            return data

    def _cache_put(self, it, expected, want, data):
        if not data:
            return
        key = (it.get("url", ""), expected, want)
        now = time.time()
        limit = _LSP_CACHE_MAX_MB * 1024 * 1024
        with self._cache_lock:
            ent = self._cache.get(key)
            if ent:
                self._cache[key] = (data, now, ent[2] + 1)
                self._cache.move_to_end(key)
                return
            self._cache[key] = (data, now, 0)
            self._cache_bytes += len(data)
            while (self._cache_bytes > limit or len(self._cache) > _LSP_CACHE_MAX_BLOCKS) and self._cache:
                k, (old, _ts, _h) = self._cache.popitem(last=False)
                self._cache_bytes -= len(old)

    # ---------- 自适应并发 ----------
    def _adapt_record(self, it, speed, throttled):
        ad = it.get("_adapt")
        if not ad:
            return
        ad["stats"].append((speed, 1 if throttled else 0))

    def _adapt_threads(self, it, fallback):
        ad = it.get("_adapt")
        if not ad:
            return fallback
        stats = ad.get("stats")
        cur = int(ad.get("threads", fallback))
        if not stats or len(stats) < max(4, _LSP_ADAPT_WINDOW // 3):
            return max(_LSP_BURST_MIN, min(_LSP_BURST_MAX, cur))
        n = len(stats)
        thr_ratio = sum(x[1] for x in stats) / n
        avg_speed = sum(x[0] for x in stats) / n
        new = cur
        if thr_ratio > 0.20:
            new = int(cur * 0.6)
        elif thr_ratio < 0.03 and avg_speed > 65536:
            new = int(cur * 1.5)
        new = max(_LSP_BURST_MIN, min(_LSP_BURST_MAX, new))
        cur = int(round(cur * 0.6 + new * 0.4))
        cur = max(_LSP_BURST_MIN, min(_LSP_BURST_MAX, cur))
        ad["threads"] = cur
        return cur

    # ---------- 封装头解析（moov/mdat / MKV） ----------
    @staticmethod
    def _parse_head_layout(head, url, ctype):
        faststart, moov_end, head_end = False, 0, 0
        if not head:
            return faststart, moov_end, head_end
        if ctype in ("video/mp4", "video/quicktime"):
            pos, moov_pos, mdat_pos = 0, -1, -1
            n = len(head)
            while pos + 8 <= n:
                size = int.from_bytes(head[pos:pos + 4], "big")
                typ = head[pos + 4:pos + 8]
                hdr = 8
                if size == 1 and pos + 16 <= n:
                    size = int.from_bytes(head[pos + 8:pos + 16], "big")
                    hdr = 16
                if size == 0:
                    break
                if size < hdr or pos + size > n + 4096:
                    break
                if typ == b"moov" and moov_pos < 0:
                    moov_pos, moov_end = pos, pos + size
                elif typ == b"mdat" and mdat_pos < 0:
                    mdat_pos = pos
                    break
                pos += size
            if moov_pos >= 0 and (mdat_pos < 0 or moov_pos < mdat_pos):
                faststart = True
                head_end = moov_end
            elif mdat_pos >= 0:
                head_end = mdat_pos
        elif ctype == "video/x-matroska":
            head_end = min(len(head), 65536)
        return faststart, moov_end, head_end

    def _fetch_range(self, it, start, end):
        return self._fetch_block(it, start, end)

    def _pump(self, it, wfile, start, end):
        total = end - start + 1
        if total <= 0:
            return
        B = _LSP_BLOCK
        base_w = max(1, min(int(it.get("threads") or _MT.get("thread") or 16), _LSP_BURST_MAX))
        W = max(1, min(self._adapt_threads(it, base_w), _LSP_BURST_MAX))
        head = max(B, min(total, _LSP_SEEK_HEAD))
        if start == 0:
            hint = int(it.get("head_end") or 0)
            if hint > 0:
                head = max(B, min(head, hint + B))
        hedge_after = _LSP_HEDGE_AFTER
        max_rescue = _LSP_MAX_RESCUE

        with self._lock:
            gen = int(it.get("_pump_gen", 0)) + 1
            it["_pump_gen"] = gen
        stop_evt = self._th.Event()

        def alive():
            return not stop_evt.is_set() and int(it.get("_pump_gen", 0)) == gen

        # 阶段 1：首屏单连接一次大 Range 拉取（只 1 次 TTFB，立即起播）。
        head_end = min(end, start + head - 1)
        try:
            data = self._fetch_block(it, start, head_end) or b""
        except Exception:
            data = b""
        if not data or not alive():
            return
        try:
            wfile.write(data)
            wfile.flush()
        except Exception:
            stop_evt.set()
            return
        cur = start + len(data)
        if cur > end or not alive():
            stop_evt.set()
            return

        # 阶段 2：剩余部分 W 线程并发填缓冲（hedge/rescue + 预读窗口）。
        nblocks = (end - cur + 1 + B - 1) // B
        if nblocks <= 0:
            return
        prefetch = W * 8
        cond = self._th.Condition()
        ready = {}
        active = {}
        state = {"next": 0, "claim": 0, "stop": False, "rescues": 0}

        def claim_task():
            now = time.monotonic()
            if not alive():
                return None
            if state["claim"] < nblocks and state["claim"] < state["next"] + prefetch:
                idx = state["claim"]
                state["claim"] += 1
                active[idx] = {"running": 1, "started": now, "retried": False}
                return idx, False
            if state["rescues"] < max_rescue:
                candidates = [idx for idx, meta in active.items()
                              if idx >= state["next"] and idx not in ready
                              and not meta["retried"] and now - meta["started"] >= hedge_after]
                if candidates:
                    idx = min(candidates)
                    meta = active[idx]
                    meta["retried"] = True
                    meta["running"] += 1
                    state["rescues"] += 1
                    return idx, True
            return None

        def worker():
            try:
                while alive():
                    task = None
                    with cond:
                        while alive() and not state["stop"]:
                            task = claim_task()
                            if task is not None:
                                break
                            if state["claim"] >= nblocks and not active:
                                return
                            cond.wait(0.2)
                        if not alive() or state["stop"] or task is None:
                            return
                    idx, rescued = task
                    s = cur + idx * B
                    e = min(end, s + B - 1)
                    data = self._fetch_block(it, s, e) or b""
                    with cond:
                        if rescued:
                            state["rescues"] = max(0, state["rescues"] - 1)
                        meta = active.get(idx)
                        if meta is not None:
                            meta["running"] = max(0, meta["running"] - 1)
                        if alive() and not state["stop"] and idx not in ready:
                            if data:
                                ready[idx] = data
                                active.pop(idx, None)
                            elif meta is not None and meta["running"] <= 0:
                                ready[idx] = b""
                                active.pop(idx, None)
                        cond.notify_all()
            except Exception:
                pass

        for _ in range(min(W, nblocks)):
            self._th.Thread(target=worker, daemon=True).start()
        try:
            while alive():
                with cond:
                    while alive() and (state["next"] < nblocks and state["next"] not in ready and not state["stop"]):
                        cond.wait(0.3)
                    if not alive() or state["stop"] or state["next"] >= nblocks:
                        break
                    idx = state["next"]
                    data = ready.pop(idx)
                    state["next"] = idx + 1
                    cond.notify_all()
                if not data:
                    break
                wfile.write(data)
                wfile.flush()
        except Exception:
            pass
        finally:
            stop_evt.set()
            with cond:
                state["stop"] = True
                cond.notify_all()

    # ---------- 请求处理 ----------
    def _handle(self, handler):
        try:
            path = handler.path.split("?")[0].strip("/")
            parts = path.split("/")
            if len(parts) != 2 or parts[0] not in ("s", "probe", "z"):
                handler.send_response(404)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            mode, sid = parts
            with self._lock:
                it = self._items.get(sid)
            if not it:
                handler.send_response(404)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            if mode == "z":
                z7 = it.get("z7")
                if not z7:
                    handler.send_response(404); handler.send_header("Content-Length", "0"); handler.end_headers(); return
                z7.wait(_LSP_PROBE_BYTES, timeout=90)
                total = z7.unpack_size
                if total <= 0:
                    handler.send_response(502); handler.send_header("Content-Length", "0"); handler.end_headers(); return
                start, end = self._parse_range(handler.headers.get("Range"), total)
                length = end - start + 1
                has_range = bool(handler.headers.get("Range"))
                handler.send_response(206 if has_range else 200)
                handler.send_header("Content-Type", "video/x-matroska")
                handler.send_header("Accept-Ranges", "bytes")
                handler.send_header("Content-Length", str(length))
                if has_range:
                    handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
                handler.end_headers()
                if handler.command == "HEAD":
                    return
                # 分块从解压缓存读，边解压边吐
                pos = start
                B = _LSP_BLOCK
                while pos <= end and not z7._stop:
                    ce = min(end, pos + B - 1)
                    chunk = z7.read(pos, ce - pos + 1)
                    if not chunk:
                        break
                    try:
                        handler.wfile.write(chunk); handler.wfile.flush()
                    except Exception:
                        break
                    pos += len(chunk)
                return
            if mode == "probe":
                body = self._fetch_range(it, 0, _LSP_PROBE_BYTES - 1) or b""
                handler.send_response(200 if body else 502)
                handler.send_header("Content-Type", "application/octet-stream")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                if body and handler.command != "HEAD":
                    handler.wfile.write(body)
                return
            self._sniff(it)
            total = self._total_size(it) - int(it.get("shift") or 0)
            if total <= 0:
                handler.send_response(502)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            start, end = self._parse_range(handler.headers.get("Range"), total)
            length = end - start + 1
            has_range = bool(handler.headers.get("Range"))
            handler.send_response(206 if has_range else 200)
            handler.send_header("Content-Type", it.get("ctype") or self._ext_mime(it.get("url") or ""))
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Content-Length", str(length))
            if has_range:
                handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
            handler.end_headers()
            if handler.command == "HEAD":
                return
            self._pump(it, handler.wfile, start, end)
        except Exception:
            try:
                handler.send_response(500)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
            except Exception:
                pass

def _unquote_proxy_value(s):
    """代理参数解码：只在 scheme 仍被编码时解一次，避免破坏 OSS 签名里的 %2F/%3D。

    OSS 签名直链的 Signature 参数含 %2F / %3D 这类必须保留的百分号编码。
    HTTP 框架解析 query 时已 unquote 过一次，若这里再解一次会把 %2F 变成 /、
    %3D 变成 =，OSS 校验签名失败返回 403 XML，播放器读到 XML 头即报
    Container Unsupported。scheme 已是明文 http(s):// 说明框架解过，绝不再解。
    """
    if not s or "%" not in s:
        return s
    low = s.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return s
    if low.startswith("http%3a") or low.startswith("https%3a"):
        try:
            return urllib.parse.unquote(s)
        except Exception:
            return s
    return s
def mt_proxy_handle(params):
    """本地代理统一入口，返回 [status, content_type, bytes, resp_headers, 0]。"""
    if params is None:
        params = {}
    if isinstance(params, str):
        s = params
        st = s.strip()
        if st.startswith("{") and st.endswith("}"):
            parsed = jloads(st, None)
            if isinstance(parsed, dict):
                params = parsed
                s = None
            else:
                s = None
        # 非 JSON 字符串：s 保持原样，继续按 query 解析
        if s is not None:
            if "?" in s:
                s = s.split("?", 1)[1]
            qp = {}
            for kv in s.split("&"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    try:
                        qp[urllib.parse.unquote(k)] = urllib.parse.unquote(v)
                    except Exception:
                        qp[k] = v
            params = qp
    if not isinstance(params, dict):
        return [400, "text/plain", b"bad params", {}, 0]
    url = params.get("url") or ""
    # 关键修复(45GB Container Unsupported)：build_mt_url 用 quote 编码 url，
    # OSS 签名含 %2F/%3D。框架解析 query 已 unquote 一次，若这里再无条件解一次，
    # 签名被破坏→OSS 返回 403 XML→播放器读到 XML 头报 Container Unsupported。
    # _unquote_proxy_value 只在 scheme 仍被编码时才解一次，避免双重解码。
    url = _unquote_proxy_value(url)
    if not url:
        return [400, "text/plain", b"missing url", {}, 0]
    def _parse_header(hv):
        """幂等解析 header：先当 JSON 原文解，失败才 unquote 一次，避免双重解码。"""
        if isinstance(hv, dict):
            return hv
        if isinstance(hv, str):
            d = jloads(hv, None)
            if isinstance(d, dict):
                return d
            if "%" in hv:
                try:
                    d = jloads(urllib.parse.unquote(hv), None)
                    if isinstance(d, dict):
                        return d
                except Exception:
                    pass
        return {}

    hdr = _parse_header(params.get("header") or params.get("headers") or {})
    rng = (params.get("Range") or params.get("range") or params.get("RANGE") or "")
    if not rng:
        # 关键修复(45GB 起播)：OK影视内核可能把播放器的 Range 头合并进 header（单数，
        # 与 build_mt_url 输出一致）或 headers（复数），两处都要找。只查 headers 会漏掉
        # Range → req_range 恒为空 → 每次都限块返回开头几 MB → 播放器当成整个 45GB
        # 文件 → 时长00:00、0KB/s 转圈。
        for _hk in ("header", "headers"):
            hh = _parse_header(params.get(_hk))
            rng = (hh.get("Range") or hh.get("range") or hh.get("RANGE") or "")
            if rng:
                break
    try:
        thread = int(params.get("thread") or _MT["thread"])
        chunk = int(params.get("chunk") or _MT["chunk"])
    except Exception:
        thread, chunk = _MT["thread"], _MT["chunk"]
    try:
        # 默认流式（对齐 jar）：返回 java.io.InputStream，框架补丁透传 → 边下边播。
        # 无需任何配置开关；拿不到 Java 流（非 Chaquopy/出错）自动降级整块返回。
        # 先用轻量探测拿 total（命中缓存几乎零成本）
        total = 0
        hit = _PROBE_CACHE.get(url)
        now = time.time()
        if hit and now - hit[0] < _PROBE_TTL:
            total = hit[1]
        if total <= 0:
            try:
                pr = http_stream(url, headers=dict(hdr, Range="bytes=0-0"),
                                 max_bytes=1, timeout=_MT["timeout"])
                m = re.search(r"/\s*(\d+)", (pr.headers or {}).get("content-range") or "")
                if pr.code == 206 and m:
                    total = int(m.group(1))
                else:
                    cl = (pr.headers or {}).get("content-length") or ""
                    if cl.isdigit():
                        total = int(cl)
                if total > 0:
                    _PROBE_CACHE[url] = (now, total, True, "video/x-matroska")
            except Exception:
                pass
        if total > 0:
            jstream = _java_piped_stream(
                url, hdr, rng or None, total, thread, chunk, _MT["timeout"])
            if jstream is not None:
                # 流式不限块：Content-Range 声明播放器请求的真实完整范围，
                # 管道会一路供到 end（或播放器主动断开），不因限块中途关闭。
                st, en = _parse_range(rng or None, total)
                # 对齐 jar(C0216f.e)：带 Range → 206；不带 Range → 200(内部按 0- 推到末尾)。
                # Content-Range 必须与管道实际供数终点 en 严格一致，不能擅自声明到文件末尾：
                # 否则声明长度 > 实际字节数 → 内核读不到宣称的数据 → 判定流损坏 → 从头重载。
                status = 206 if rng else 200
                sh = {"Accept-Ranges": "bytes",
                      "Content-Type": "application/octet-stream",
                      "Cache-Control": "no-store"}
                if rng:
                    sh["Content-Range"] = "bytes %d-%d/%d" % (st, en, total)
                log("stream mode: java InputStream piped (status=%d, %d-%d/%d)" %
                    (status, st, en, total))
                return [status, "application/octet-stream", jstream, sh, 0]
        status, ctype, body, rheaders = mt_fetch(
            url, hdr, thread=thread, chunk=chunk, req_range=rng or None)
        if not isinstance(body, bytes):
            body = str(body).encode("utf-8", "ignore")
        return [status, ctype, body, rheaders, 0]
    except Exception as e:
        log("mt_proxy fail, 降级直出", str(e)[:160])
        # 多线程失败时 302 回退原始直链：能播（单线程）总比一直转圈强。
        # 去掉播放器可能带上的 Range，让播放器从头按自己的方式请求。
        try:
            loc = re.sub(r"^(bytes=)?[\d]*-[\d]*$", "", (rng or "")).strip()
            return [302, "", b"", {"Location": url}, 0]
        except Exception:
            return [502, "text/plain", ("proxy error: %s" % e).encode("utf-8"), {}, 0]


# =====================================================================
# 夸克网盘驱动
# =====================================================================

QUARK_HOST = "https://pan.quark.cn/"
QUARK_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
# 夸克桌面客户端 UA：与 CWP 原版 jar 完全一致（w.g() 里硬编码）。
# 夸克按 UA 决定码率档位：普通浏览器 UA 只给 480p；quark-cloud-drive 客户端 UA
# 才返回完整 4k/2k/超清 m3u8 与原文件直链。
UA_DL = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) quark-cloud-drive/2.5.20 Chrome/100.0.4896.160 "
         "Electron/18.3.5.4-b478491100 Safari/537.36 Channel/pckk_other_ch")
CACHE_FOLDER = "ftv-cache"
_QK_KEEP_CK = {"__puus", "_UP_A4A_11_", "__uid", "__kp", "__pus", "tfstk"}

# ---- 免登录(游客)直链播放：share_fid_token + fid 直接换公开 CDN 直链 ----
# 实测：公开分享用 pwd_id 换游客 stoken(免登录)→列目录→rich_text/preview 即返回
# dl-c-*.drive.quark.cn 直链，206 分段、6 小时有效、裸请求可播，无需 Cookie/会员。
QK_RICH_PREVIEW = "https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview"
QK_VIDEO_PREVIEW = "https://drive.quark.cn/1/clouddrive/share/sharepage/video/preview"
QK_GUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def _iter_video_urls(obj):
    """递归产出 video/preview data 中的 http(s) 直链（供免登录回退通道用）。"""
    if isinstance(obj, str):
        if obj.startswith("http"):
            yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_video_urls(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_video_urls(v)


def qk_prune_cookie(s):
    if not s:
        return ""
    out = {}
    for item in s.split(";"):
        item = item.strip()
        if not item or "=" not in item:
            continue
        k, v = item.split("=", 1)
        k, v = k.strip(), v.strip()
        if k.lower() in ("path", "domain", "expires", "max-age", "samesite", "secure", "httponly"):
            continue
        if k in _QK_KEEP_CK or v:
            out[k] = v
    return "; ".join("%s=%s" % (k, v) for k, v in out.items())


def qk_parse_share(url):
    if not url:
        return ("", "")
    m = re.search(r"/s/([^/?#]+)", url)
    sid = m.group(1) if m else ""
    pwd = ""
    m2 = re.search(r"[?&]pwd=([a-zA-Z0-9]{4,6})(?=[&#]|\s|$)", url)
    if m2:
        pwd = m2.group(1)
    return (sid, pwd)


def is_quark_link(url):
    return isinstance(url, str) and bool(re.search(r"pan\.quark\.cn/s/[a-zA-Z0-9]+", url or ""))


class Quark(object):
    ENABLE_ALL_RESOLUTIONS = False
    RES_NAME = {"4k": "4K", "super": "超清", "high": "高清", "low": "标清"}

    def __init__(self, cookie=""):
        self._cookie = ""
        self._last = 0
        self._interval = 15 * 60
        if cookie:
            self.set_cookie(cookie)

    def set_cookie(self, cookie):
        ck = (cookie or "").replace("\r", "").replace("\n", "").strip()
        if ck:
            ck = self._refresh(ck) or ck
        self._cookie = qk_prune_cookie(ck)
        self._last = int(time.time())
        kv_set("quarkcookie", self._cookie)
        log("夸克 cookie 长度", len(self._cookie))

    def get_cookie(self):
        if not self._cookie:
            self._cookie = kv_get("quarkcookie", "")
        if not self._cookie:
            return ""
        now = int(time.time())
        if now - self._last < self._interval:
            return self._cookie
        new = self._refresh(self._cookie)
        if new:
            self._last = now
            if new != self._cookie:
                self._cookie = new
                kv_set("quarkcookie", new)
            return new
        self._cookie = ""
        kv_set("quarkcookie", "")
        return ""

    def _refresh(self, ck):
        if not ck:
            return ""
        r = http("https://drive-pc.quark.cn/1/clouddrive/devices/ever_login"
                 "?pr=ucpro&fr=pc&uc_param_str=&device_platform=PC_APP",
                 headers={"Cookie": ck, "Referer": "https://pan.quark.cn/"})
        d = r.json({}) or {}
        if d.get("status") == 401:
            log("夸克 cookie 已彻底失效 401")
            return ""
        sc = r.headers.get("set-cookie") or ""
        m = re.search(r"__puus=([^;]+)", sc)
        if m:
            new = m.group(1)
            if "__puus=" in ck:
                ck = re.sub(r"__puus=[^;]*", "__puus=" + new, ck)
            else:
                ck += "; __puus=" + new
        return qk_prune_cookie(ck)

    def headers(self):
        return {"User-Agent": QUARK_UA, "Cookie": self.get_cookie(), "Referer": QUARK_HOST}

    def check(self):
        if not self.get_cookie():
            return (False, "未配置或已失效")
        r = http("https://drive-pc.quark.cn/1/clouddrive/member?pr=ucpro&fr=pc&uc_param_str="
                 "&fetch_subscribe=true&_ch=home&fetch_identity=true", headers=self.headers())
        d = r.json({}) or {}
        if d.get("status") == 401 or d.get("code") == 401:
            return (False, "Cookie 已失效(401)")
        return (True, "有效")

    def get_stoken(self, share_link):
        sid, pwd = qk_parse_share(share_link)
        if not sid:
            return ("", "", "未找到 shareId")
        r = http("https://drive-h.quark.cn/1/clouddrive/share/sharepage/token?pr=ucpro&fr=pc&uc_param_str=",
                 method="POST", headers=self.headers(), data={"pwd_id": sid, "passcode": pwd})
        d = r.json({}) or {}
        st = (d.get("data") or {}).get("stoken") or ""
        return (sid, st, d.get("message") or "")

    def share_detail(self, share_id, stoken, pdir_fid="0"):
        # [分页修复] 夸克 API 每页最多返回 100 条（无视 _size=200），
        # 必须自动翻页，否则超过 100 个文件的文件夹会漏掉后面的集数。
        all_items = []
        first_data = {}
        page = 1
        while page <= 100:
            params = {"pr": "ucpro", "fr": "pc", "uc_param_str": "", "ver": "2",
                      "pwd_id": share_id, "stoken": stoken, "pdir_fid": pdir_fid,
                      "force": "0", "_page": str(page), "_size": "100",
                      "_sort": "file_type:asc,file_name:asc"}
            url = "https://drive-h.quark.cn/1/clouddrive/share/sharepage/detail?" + to_query(params)
            r = http(url, headers=self.headers())
            d = r.json({}) or {}
            if not first_data:
                first_data = d
            if d.get("status") != 200 or d.get("code") != 0:
                break
            lst = ((d.get("data") or {}).get("list") or [])
            all_items.extend(lst)
            # 不足一页说明到头了；同时用 total/page_count 做二次保险
            if len(lst) < 100:
                break
            page += 1
        if all_items:
            first_data.setdefault("data", {})["list"] = all_items
        return first_data

    def scan_share(self, share_link):
        sid, stoken, msg = self.get_stoken(share_link)
        if not stoken:
            if "密码" in (msg or "") or "passcode" in (msg or ""):
                raise RuntimeError("分享链接需要提取码，请带上 ?pwd=xxxx 一起发")
            raise RuntimeError(msg or "获取分享 token 失败（链接可能已失效）")
        movie = ""
        videos = []
        queue = ["0"]
        seen = set()
        while queue:
            fid = queue.pop(0)
            if fid in seen:
                continue
            seen.add(fid)
            d = self.share_detail(sid, stoken, fid)
            if d.get("status") != 200 or d.get("code") != 0:
                continue
            for it in ((d.get("data") or {}).get("list") or []):
                if it.get("dir"):
                    if not movie or fid == "0":
                        movie = it.get("file_name") or movie
                    queue.append(it.get("fid"))
                elif is_video_or_music(it.get("file_name") or "", it.get("size") or 0):
                    # 移植 jar 的 iso 识别：目录列表自带 format_type
                    # （如 application/x-iso9660-image），比 file/download 阶段更早拿到。
                    _ft = str(it.get("format_type") or "").lower()
                    _fn = str(it.get("file_name") or "").lower()
                    _is_iso = ("iso" in _ft) or _fn.endswith(".iso")
                    videos.append({
                        "fid": it.get("fid"),
                        "file_name": it.get("file_name") or "",
                        "pdir_fid": it.get("pdir_fid") or "",
                        "size": it.get("size") or 0,
                        "share_fid_token": it.get("share_fid_token") or "",
                        "shareId": sid,
                        "stoken": stoken,
                        "is_iso": _is_iso,
                        "ftype": _ft,   # [整夹屏蔽] 夸克 format_type，识别 RAR 防和谐
                    })
        if not movie and videos:
            movie = re.sub(r"\.\w+$", "", videos[0]["file_name"])
        return (movie, videos)

    def _req_json(self, url, method="GET", data=None):
        r = http(url, method=method, headers=self.headers(), data=data)
        d = r.json({}) or {}
        if d.get("status") == 401 or d.get("code") == 401:
            raise RuntimeError("夸克网盘 Cookie 已失效(401)，请重新登录")
        return d

    def list_files(self, pdir_fid="0", size=200, page=1):
        url = ("https://drive-pc.quark.cn/1/clouddrive/file/sort?pr=ucpro&fr=pc&uc_param_str="
               "&pdir_fid=%s&_page=%s&_size=%s&_fetch_total=1&_fetch_sub_dirs=0"
               "&_sort=file_type:asc,updated_at:desc&fetch_all_file=1&fetch_risk_file_name=1"
               % (pdir_fid, page, size))
        d = self._req_json(url)
        return (d.get("data") or {}).get("list") or []

    def find_folder(self, name, pdir_fid="0"):
        for it in self.list_files(pdir_fid):
            if it.get("dir") and it.get("file_name") == name:
                return it.get("fid")
        return ""

    def delete(self, fids):
        if not fids:
            return False
        d = self._req_json("https://drive-pc.quark.cn/1/clouddrive/file/delete?pr=ucpro&fr=pc&uc_param_str=",
                           method="POST",
                           data={"action_type": 2, "filelist": list(fids), "exclude_fids": []})
        return d.get("status") == 200 and d.get("code") == 0

    def create_folder(self, name, pdir_fid="0"):
        old = self.find_folder(name, pdir_fid)
        if old:
            self.delete([old])
        d = self._req_json("https://drive-pc.quark.cn/1/clouddrive/file?pr=ucpro&fr=pc&uc_param_str=",
                           method="POST",
                           data={"pdir_fid": pdir_fid, "file_name": name,
                                 "dir_path": "", "dir_init_lock": False})
        if d.get("status") == 200 and d.get("code") == 0 and d.get("data"):
            return d["data"].get("fid")
        raise RuntimeError("夸克创建文件夹失败: %s" % (d.get("message") or "未知"))

    def save(self, fid, share_fid_token, pdir_fid, share_id, stoken, to_pdir_fid="0"):
        d = self._req_json("https://drive-h.quark.cn/1/clouddrive/share/sharepage/save?pr=ucpro&fr=pc&uc_param_str=",
                           method="POST",
                           data={"fid_list": [fid], "fid_token_list": [share_fid_token],
                                 "pdir_fid": pdir_fid, "pwd_id": share_id, "scene": "link",
                                 "stoken": stoken, "to_pdir_fid": to_pdir_fid})
        tr = ((d.get("data") or {}).get("task_resp") or {})
        inner = tr.get("data") or {}
        sa = inner.get("save_as") or {}
        fids = sa.get("save_as_top_fids") or sa.get("save_as_select_top_fids") or []
        if fids:
            return fids[0]
        raise RuntimeError("夸克转存失败: %s" % (d.get("message") or "未知"))

    def play_urls(self, fid):
        h = self.headers()
        h["User-Agent"] = UA_DL
        r = http("https://drive-pc.quark.cn/1/clouddrive/file/v2/play?pr=ucpro&fr=pc&uc_param_str=",
                 method="POST", headers=h,
                 data={"fid": fid, "resolutions": "normal,low,high,super,2k,4k",
                       "supports": "fmp4,m3u8"})
        d = r.json({}) or {}
        if d.get("status") == 401 or d.get("code") == 401:
            raise RuntimeError("夸克网盘 Cookie 已失效(401)，请重新登录")
        data = d.get("data") or {}
        vl = data.get("video_list") or []
        for v in vl:
            v["file_name"] = data.get("file_name")
        return vl

    def best_url(self, fid, resolution="4k"):
        vl = self.play_urls(fid)
        if not vl:
            raise RuntimeError("夸克获取播放链接失败")
        order = ["4k", "2k", "super", "high", "normal", "low"]
        if resolution in order:
            order.remove(resolution)
            order.insert(0, resolution)
        for want in order:
            for v in vl:
                if v.get("accessable") is False:
                    continue
                if v.get("resolution") == want and (v.get("video_info") or {}).get("url"):
                    return v["video_info"]["url"]
        for v in vl:
            if v.get("accessable") is not False and (v.get("video_info") or {}).get("url"):
                return v["video_info"]["url"]
        raise RuntimeError("夸克直链为空")

    def acquire_dl_token(self):
        """从夸克会话接口换下载凭证 token（对应 CWP 原版 w.n()）。"""
        ts = int(time.time() * 1000)
        body = {"conversation_id": "300000%d" % ts,
                "conversation_type": 3,
                "msg_id": "%d000" % ts}
        h = {"User-Agent": UA_DL, "Referer": "https://pan.quark.cn/",
             "Content-Type": "application/json", "Cookie": self.get_cookie()}
        r = http("https://drive-social-api.quark.cn/1/clouddrive/chat/conv/file/"
                 "acquire_dl_token?pr=ucpro&fr=pc&sys=darwin&ve=3.19",
                 method="POST", headers=h, data=body)
        d = r.json({}) or {}
        if d.get("status") == 200 and d.get("code") == 0:
            return ((d.get("data") or {}).get("token") or "")
        return ""

    def download_url_direct(self, fid, share_fid_token, share_id, stoken):
        """无限直链：不转存，直接用 file/download 拿下载直链（对应 w.hh()）。"""
        body = {"fids": [fid], "fids_token": [share_fid_token],
                "pwd_id": share_id, "stoken": stoken or "",
                "speedup_session": ""}
        tk = self.acquire_dl_token()
        if tk:
            body["token"] = tk
        h = self.headers()
        h["User-Agent"] = UA_DL
        r = http("https://drive-pc.quark.cn/1/clouddrive/file/download?pr=ucpro&fr=pc",
                 method="POST", headers=h, data=body)
        d = r.json({}) or {}
        if d.get("status") == 401 or d.get("code") == 401:
            raise RuntimeError("夸克网盘 Cookie 已失效(401)，请重新登录")
        data = d.get("data") or []
        if isinstance(data, dict):
            data = [data]
        for it in data:
            u = it.get("download_url") or ""
            if u:
                return u
        return ""

    def refresh_share_token(self, fid, share_id, stoken, pdir_fid=""):
        """刷新一次性 share_fid_token。

        夸克的 share_fid_token 是一次性的：详情页解析时拿到的 token 等到用户真正点播放
        时往往已失效（file/download 返回 403「token校验异常」），尤其 mp3 伪装防和谐资源
        只能走无限直链、无法靠 play_urls 兜底。播放前重新列一次目录、取当前有效 token。
        """
        if not (fid and share_id and stoken):
            return ""
        try:
            for pf in dict.fromkeys([pdir_fid or "0", "0"]):
                d = self.share_detail(share_id, stoken, pf)
                if d.get("status") != 200 or d.get("code") != 0:
                    continue
                for it in ((d.get("data") or {}).get("list") or []):
                    if it.get("fid") == fid:
                        return it.get("share_fid_token") or ""
        except Exception as e:
            log("夸克刷新share_fid_token失败", str(e)[:120])
        return ""

    # ---- 免登录(游客)直链播放 ----
    def _guest_direct(self, fid, share_fid_token, share_id, stoken):
        """游客直链：先用 rich_text/preview 换公开 CDN 直链；失败回退 video/preview。

        成功返回直链 url；失败返回 ""。全程不带 Cookie，仅靠 fid + 一次性
        share_fid_token + pwd_id(stoken) 由服务端签发公开 CDN 地址。
        """
        if not (fid and share_id):
            return ""
        h = {"User-Agent": QK_GUEST_UA,
             "Accept": "application/json, text/plain, */*",
             "Referer": "https://vt.quark.cn/", "Origin": "https://vt.quark.cn",
             "x-clouddrive-st": "null"}
        # 两种共存：rich_text/preview 接口带不带 Cookie 都返回可分片 dl-c-* 节点。
        # 有 Cookie 时带上，保持登录态身份（Cookie 注入真正生效）；无 Cookie 走游客。
        _ck = self.get_cookie()
        if _ck:
            h["Cookie"] = _ck
        params = {"fid": fid, "fid_token": share_fid_token or "",
                  "fr": "h5", "pr": "ucpro", "pwd_id": share_id, "stoken": stoken or ""}
        # 主通道：rich_text/preview
        try:
            url = QK_RICH_PREVIEW + "?" + to_query(params)
            r = http(url, headers=h)
            d = r.json({}) or {}
            if d.get("code") == 0:
                u = (d.get("data") or {}).get("download_url") or ""
                if u and u.startswith("http"):
                    return u
        except Exception as e:
            log("夸克游客rich预览失败", str(e)[:100])
        # 回退：video/preview（多组 host/fr/site）
        attempts = [("https://drive.quark.cn/1/clouddrive", "h5", "https://vt.quark.cn"),
                    ("https://drive.quark.cn/1/clouddrive", "pc", "https://pan.quark.cn"),
                    ("https://drive-h.quark.cn/1/clouddrive", "h5", "https://pan.quark.cn")]
        vp = dict(params)
        vp["resolution"] = "low,normal,high,super,2k,4k"
        vp["supports"] = "fmp4,m3u8,dolby_vision"
        for base, fr, site in attempts:
            try:
                hp = dict(h)
                hp["Referer"], hp["Origin"] = site + "/", site
                vp["fr"] = fr
                r = http(base + "/share/sharepage/video/preview?" + to_query(vp), headers=hp)
                if "text/html" in (r.headers.get("Content-Type") or "").lower():
                    continue
                d = r.json({}) or {}
                if d.get("code") != 0:
                    continue
                for u in _iter_video_urls(d.get("data") or {}):
                    if "drive.quark.cn" in u or "dl-c-" in u:
                        return u
            except Exception:
                continue
        return ""

    def _play_from_guest(self, info, resolution=None):
        """无 Cookie 时的播放入口：游客直链 + 6 小时到期自动刷新。"""
        fid = info.get("fid")
        sid = info.get("shareId") or ""
        st = info.get("stoken") or ""
        tok = info.get("share_fid_token") or ""
        # share_fid_token 一次性，播放前先尝试刷新一次
        fresh = self.refresh_share_token(fid, sid, st, info.get("pdir_fid") or "")
        toks = list(dict.fromkeys([t for t in (fresh, tok) if t]))
        u = ""
        used_tok = ""
        for t in (toks or [""]):
            u = self._guest_direct(fid, t, sid, st)
            if u:
                used_tok = t
                break
        if not u:
            raise RuntimeError("夸克免登录直链失败（分享可能需登录/已失效），可尝试配置 Cookie")
        def _guest_refresh(_fid=fid, _sid=sid, _st=st, _t=used_tok, _pf=info.get("pdir_fid") or ""):
            try:
                nt = self.refresh_share_token(_fid, _sid, _st, _pf) or _t
                nu = self._guest_direct(_fid, nt, _sid, _st)
                return (nu, {"User-Agent": UA_DL, "Referer": "https://pan.quark.cn/"}) if nu else ("", {})
            except Exception as _e:
                log("夸克游客直链刷新失败", str(_e)[:100])
                return ("", {})
        # 两种共存：dl-c-* 节点支持 Range 分片(206)，多线程有速度。
        # 有 Cookie 时带上，保持登录态身份；无 Cookie 走游客。实测带不带 Cookie 都能 206。
        ph = {"User-Agent": UA_DL, "Referer": "https://pan.quark.cn/", "Accept": "*/*"}
        _ck = self.get_cookie()
        if _ck:
            ph["Cookie"] = _ck
        if not _should_direct(u, info):
            pu = build_mt_url(u, ph, info.get("thread") or _QUARK_THREAD, info.get("chunk"), refresh=_guest_refresh)
            return jdumps({"parse": 0, "url": pu, "header": ph, "format": _qk_format(info)})
        # __RAR5_DIRECT_GUARD__ 直出前也探测 RAR5，防 direct=1 绕过屏蔽
        try:
            if probe_rar5(u):
                return jdumps({"parse": 0, "url": "", "error": _RAR5_TIP})
        except Exception:
            pass
        return jdumps({"parse": 0, "url": u, "header": ph, "format": _qk_format(info)})

    def play_from_info(self, info, resolution=None):
        if isinstance(info, str):
            info = jloads(info, {}) or {}
        res = resolution or info.get("res") or "4k"
        mode = info.get("mode") or ""
        # 对齐盘搜的夸克线路逻辑：按有无 Cookie 分流。
        #   无 Cookie（或显式 guest）→「无限」线路，走游客直链（rich_text/preview 的
        #     dl-c-* 公开 CDN，206 分片、6 小时自动刷新）。
        #   有 Cookie →「原画」线路，走登录态 file/download 源直链，失败再转存兜底。
        # 注意：显示名"原画/无限"由 quark_detail_from_links 按 Cookie 切换，
        # 这里只按 Cookie 决定实际取链通道，两者保持同一判断口径。
        if info.get("guest") or not self.get_cookie():  # [换血-龙龙网盘] 有CK走file/download登录态真原画
            try:
                return self._play_from_guest(info, resolution=res)
            except Exception as e:
                log("夸克免登录播放失败，尝试登录态链路", str(e)[:120])
                # 免登录失败且有 Cookie 时继续走下面登录态；无 Cookie 则直接返回错误
                if not self.get_cookie():
                    return jdumps({"parse": 0, "url": "", "error": str(e)[:200]})
        if "无限" in mode:
            fid = info.get("fid")
            sid = info.get("shareId")
            st = info.get("stoken")
            def _qk_refresh(_fid=fid, _sid=sid, _st=st,
                            _pf=info.get("pdir_fid") or ""):
                # 直链过期(401/403/410/412)时本地代理调它重取新直链：先刷
                # 一次性 share_fid_token，再调 file/download；失败回 ("", {})。
                try:
                    _tok = self.refresh_share_token(_fid, _sid, _st, _pf) or info.get("share_fid_token", "")
                    if not _tok:
                        return ("", {})
                    _u = self.download_url_direct(_fid, _tok, _sid, _st)
                    if not _u:
                        return ("", {})
                    _h = self.headers()
                    _h["User-Agent"] = UA_DL
                    return (_u, _play_header(_u, _h))
                except Exception as _e:
                    log("夸克刷新直链失败", str(_e)[:120])
                    return ("", {})
            # token 候选：优先播放前实时刷新的一次性 token，其次详情页缓存的旧 token
            fresh_tok = self.refresh_share_token(fid, sid, st, info.get("pdir_fid") or "")
            toks = list(dict.fromkeys([t for t in (fresh_tok, info.get("share_fid_token", "")) if t]))
            for tok in toks:
                try:
                    u = self.download_url_direct(fid, tok, sid, st)
                    if u:
                        h = self.headers()
                        h["User-Agent"] = UA_DL
                        # 默认多线程（对齐 jar 解决卡顿）；保留 Cookie 供签名直链鉴权
                        if not _should_direct(u, info):
                            ph = _play_header(u, h)
                            pu = build_mt_url(u, ph, info.get("thread") or _QUARK_THREAD, info.get("chunk"),
                                              refresh=_qk_refresh)
                            return jdumps({"parse": 0, "url": pu, "header": ph, "format": _qk_format(info)})
                        # __RAR5_DIRECT_GUARD__ 直出前也探测 RAR5，防 direct=1 绕过屏蔽
                        try:
                            if probe_rar5(u):
                                return jdumps({"parse": 0, "url": "", "error": _RAR5_TIP})
                        except Exception:
                            pass
                        return jdumps({"parse": 0, "url": u, "header": h, "format": _qk_format(info)})
                except Exception as e:
                    log("夸克无限直链失败(token=%s...)" % tok[:8], str(e)[:120])
            log("夸克无限直链全部失败，回退转存")
        folder = self.create_folder(CACHE_FOLDER)
        new_fid = self.save(info.get("fid"), info.get("share_fid_token", ""),
                            info.get("pdir_fid") or "0", info.get("shareId"),
                            info.get("stoken"), folder)
        url = self.best_url(new_fid, res)
        h = self.headers()
        h["User-Agent"] = UA_DL
        if not _should_direct(url, info):
            def _qk_save_refresh(_fid=new_fid, _res=res):
                # 转存后的 fid 稳定，只需重调 file/v2/play 拿新直链。
                try:
                    _u = self.best_url(_fid, _res)
                    if not _u:
                        return ("", {})
                    _h = self.headers()
                    _h["User-Agent"] = UA_DL
                    return (_u, _play_header(_u, _h))
                except Exception as _e:
                    log("夸克刷新转存直链失败", str(_e)[:120])
                    return ("", {})
            ph = _play_header(url, h)
            pu = build_mt_url(url, ph, info.get("thread") or _QUARK_THREAD, info.get("chunk"),
                              refresh=_qk_save_refresh)
            return jdumps({"parse": 0, "url": pu, "header": ph, "format": _qk_format(info)})
        # __RAR5_DIRECT_GUARD__ 直出前也探测 RAR5，防 direct=1 绕过屏蔽
        try:
            if probe_rar5(u):
                return jdumps({"parse": 0, "url": "", "error": _RAR5_TIP})
        except Exception:
            pass
        return jdumps({"parse": 0, "url": url, "header": h, "format": _qk_format(info)})


_Q = None


def quark_get(cookie=None):
    global _Q
    if _Q is None:
        _Q = Quark(cookie or "")
    elif cookie:
        _Q.set_cookie(cookie)
    return _Q


def quark_detail_from_links(links, custom=None, resolution_list=None):
    q = quark_get()
    if isinstance(links, str):
        links = [links]
    play_from, play_url = [], []
    vod_name, content = "", ""
    _blocked_folders = []  # __RAR5_FOLDER_BLOCK__   # [逐集屏蔽] 记录剔除的 RAR5 集
    for i, link in enumerate(links):
        try:
            movie, videos = q.scan_share(link)
        except Exception as e:
            log("夸克链接失败", link[:60], e)
            continue
        if not videos:
            continue
        # [逐集屏蔽] 只剔除 RAR5 防和谐压缩包（伪装成 .7z），其余正常集全部保留。
        # format_type 由夸克 API 直接给出，零额外请求、不拖慢详情。
        # 在去重前剔除，让同一集的真7z/V2版本自动补位（如 273 集）。
        _rar_cnt = 0
        try:
            _kept = []
            for _v in videos:
                if "rar" in str(_v.get("ftype") or "").lower():
                    _rar_cnt += 1
                else:
                    _kept.append(_v)
            if _rar_cnt:
                videos = _kept
                _blocked_folders.append("%s(%d集)" % ((movie or "夸克视频")[:30], _rar_cnt))
                log(TAG, "逐集屏蔽RAR", (movie or "夸克视频")[:40], _rar_cnt)
        except Exception:
            pass
        if not vod_name:
            vod_name = movie or "夸克视频"
        content += link + "\n"
        vids = dedup_videos(sort_video_list(videos))
        resolutions = resolution_list or (list(Quark.RES_NAME.keys()) if q.ENABLE_ALL_RESOLUTIONS else ["4k"])
        urls = []
        for v in vids:
            obj = {"pan": "quark", "fid": v["fid"], "share_fid_token": v["share_fid_token"],
                   "pdir_fid": v["pdir_fid"], "shareId": v["shareId"], "stoken": v["stoken"],
                   "mode": "无限"}
            # 移植 jar：iso 文件用 video/x-iso 的 format 告诉播放器这是光盘镜像
            if v.get("is_iso"):
                obj["iso"] = 1
            urls.append("%s$%s" % (fmt_video_name(v["file_name"], v["size"]), jdumps(obj)))
        if urls:
            prefix = ("夸克#%d" % (i + 1)) if len(links) > 1 else "夸克"
            # 对齐盘搜：有 Cookie（登录态）显示"原画"，无 Cookie（游客直链）显示"无限"
            suffix = "原画" if q.get_cookie() else "无限"
            play_from.append("%s-%s" % (prefix, suffix))
            play_url.append("#".join(urls))
    if not play_from:
        if _blocked_folders:
            raise RuntimeError("夸克：这些文件夹全是 RAR 防和谐压缩包、无可播版本：%s。请换其他线路。"
                               % ("、".join(_blocked_folders)[:120]))
        raise RuntimeError("夸克：没有解析出可播放的视频（链接失效 / 需要提取码）")
    if _blocked_folders:
        content += "\n[已跳过 RAR5 防和谐集，其余集正常可播] " + "、".join(_blocked_folders)[:120]
    return {"vod_name": vod_name or "夸克视频",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
            "vod_content": content}


# =====================================================================
# UC 网盘驱动
# =====================================================================
UC_API = "https://pc-api.uc.cn/1/clouddrive/"
UC_PR = "pr=UCBrowser&fr=pc&sys=darwin&ve=1.8.6"
UC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 "
         "Safari/537.36 Channel/pckk_other_ch")
UC_UA_PLAY = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "uc-cloud-drive/1.8.5 Chrome/100.0.4896.160 Electron/18.3.5.16-b62cf9c50d "
              "Safari/537.36 Channel/ucpan_other_ch")
UC_SAVE_DIR_NAME = "ok影视"
_UC_KEEP = ("__puus", "_UP_A4A_11_", "__uid", "__kp", "__pus", "tfstk")


def uc_prune_cookie(s):
    if not s:
        return ""
    out = {}
    for item in s.split(";"):
        item = item.strip()
        if not item or "=" not in item:
            continue
        k, v = item.split("=", 1)
        k, v = k.strip(), v.strip()
        if k.lower() in ("path", "domain", "expires", "max-age", "samesite", "secure", "httponly"):
            continue
        if k in _UC_KEEP or v:
            out[k] = v
    return "; ".join("%s=%s" % (k, v) for k, v in out.items())


def uc_parse_share(url):
    if not isinstance(url, str):
        return ("", "")
    m = re.search(r"drive\.uc\.cn/s/([^\\|#/?\s]+)", url)
    sid = m.group(1) if m else ""
    pwd = ""
    m2 = re.search(r"(?:pwd|passcode|提取码|密码)[=:\s]+([a-zA-Z0-9]+)", url)
    if m2:
        pwd = m2.group(1)
    return (sid, pwd)


def is_uc_link(url):
    return isinstance(url, str) and bool(re.search(r"drive\.uc\.cn/s/[^\\|#/?\s]+", url))


class UC(object):
    def __init__(self, cookie=""):
        self._cookie = ""
        self._share_token = {}
        self._nolongin_cache = {}
        self._save_dir = None
        if cookie:
            self.set_cookie(cookie)

    def set_cookie(self, ck):
        self._cookie = uc_prune_cookie((ck or "").replace("\r", "").replace("\n", "").strip())
        kv_set("uc_cookie", self._cookie)
        log("UC cookie 长度", len(self._cookie))

    def get_cookie(self):
        if not self._cookie:
            self._cookie = kv_get("uc_cookie", "")
        return self._cookie

    def headers(self, extra=None):
        h = {"User-Agent": UC_UA, "Referer": "https://drive.uc.cn",
             "Content-Type": "application/json",
             "Accept": "application/json, text/plain, */*"}
        ck = self.get_cookie()
        if ck:
            h["Cookie"] = ck
        if extra:
            h.update(extra)
        return h

    def play_headers(self):
        ck = self.get_cookie()
        if not ck:
            return {"Referer": "https://drive.uc.cn/", "User-Agent": UC_UA_PLAY}
        keep = [x.strip() for x in ck.split(";") if any(k in x for k in _UC_KEEP)]
        return {"Cookie": "; ".join(keep), "Referer": "https://drive.uc.cn/", "User-Agent": UC_UA_PLAY}

    def _share_api(self, path, data=None, method="post", retry=3):
        url = UC_API + path.lstrip("/")
        for i in range(retry):
            if method == "get":
                r = http(url, headers=self.headers(), timeout=25)
            else:
                r = http(url, method="POST", headers=self.headers(), data=data, timeout=25)
            d = r.json({}) or {}
            if d:
                return d
            time.sleep(0.15)
        return {}

    def _api(self, path, data=None, method="post", retry=3):
        url = UC_API + path.lstrip("/")
        for i in range(retry):
            if method == "get":
                r = http(url, headers=self.headers(), timeout=25)
            else:
                r = http(url, method="POST", headers=self.headers(), data=data, timeout=25)
            if r.code == 401:
                log("UC 登录失效")
                return {}
            sc = r.headers.get("set-cookie") or ""
            m = re.search(r"__puus=([^;]+)", sc)
            if m and self.get_cookie() and "__puus=" in self.get_cookie():
                old = re.search(r"__puus=([^;]+)", self.get_cookie())
                if old and old.group(1) != m.group(1):
                    self.set_cookie(re.sub(r"__puus=[^;]+", "__puus=" + m.group(1), self.get_cookie()))
            d = r.json({}) or {}
            if d:
                return d
            time.sleep(0.15)
        return {}

    def get_share_token(self, share_id, pwd=""):
        if share_id in self._share_token:
            return self._share_token[share_id]
        d = self._share_api("share/sharepage/token?pr=UCBrowser&fr=pc",
                            {"pwd_id": share_id, "passcode": pwd or ""})
        data = d.get("data") or {}
        if data.get("stoken"):
            self._share_token[share_id] = data
            return data
        log("UC token 失败", jdumps(d)[:200])
        return None

    def scan_share(self, share_url):
        sid, pwd = uc_parse_share(share_url)
        if not sid:
            raise RuntimeError("不是有效的 UC 分享链接")
        td = self.get_share_token(sid, pwd)
        if not td:
            raise RuntimeError("UC 分享 token 获取失败（链接失效或需要提取码）")
        stoken = td.get("stoken")
        title = td.get("title") or ""
        videos = []
        queue = ["0"]
        seen = set()
        while queue:
            fid = queue.pop(0)
            if fid in seen:
                continue
            seen.add(fid)
            page = 1
            while True:
                # 关键修复：UC 的 stoken 常含 + / = 等字符，直接拼进 query 会被
                # 当成特殊字符（+ 变空格）导致服务端报「非法 token」→ 目录列表空
                # → detail 解析不出任何视频（表现为「暂无线路数据」）。必须 URL 编码。
                path = ("share/sharepage/detail?pr=UCBrowser&fr=pc&pwd_id=%s&stoken=%s"
                        "&pdir_fid=%s&force=0&_page=%d&_size=100&_sort=file_type:asc,file_name:asc"
                        % (sid, urllib.parse.quote(stoken, safe=""), fid, page))
                d = self._share_api(path, None, "get")
                items = (d.get("data") or {}).get("list") or []
                if not items:
                    break
                for it in items:
                    if it.get("dir") is True:
                        if page == 1:
                            queue.append(it.get("fid"))
                    elif it.get("file") is True or is_video(it.get("file_name") or ""):
                        if not is_video(it.get("file_name") or "") and it.get("obj_category") != "video":
                            continue
                        if int(it.get("size") or 0) < 5 * 1024 * 1024:
                            continue
                        videos.append({
                            "fid": it.get("fid") or "",
                            "file_name": it.get("file_name") or "",
                            "size": it.get("size") or 0,
                            "pdir_fid": it.get("pdir_fid") or "",
                            "shareId": sid,
                            "stoken": stoken,
                            "share_fid_token": it.get("share_fid_token") or "",
                        })
                total = (d.get("metadata") or {}).get("_total") or 0
                if page >= (total + 99) // 100:
                    break
                page += 1
        return (title, videos)

    def no_login_url(self, info):
        """免登录直链（不需要 cookie）"""
        key = "%s|%s" % (info.get("shareId"), info.get("fid"))
        hit = self._nolongin_cache.get(key)
        if hit and time.time() < hit[0]:
            return hit[1]
        stoken = info.get("stoken") or ""
        if not stoken:
            td = self.get_share_token(info.get("shareId"))
            stoken = (td or {}).get("stoken") or ""
        if not stoken:
            return None
        fid_token = info.get("share_fid_token") or ""
        for q in ("pr=UCBrowser&fr=wechat", "pr=UCBrowser&fr=pc"):
            d = self._share_api("file/download?" + q, {
                "fids": [info.get("fid")],
                "fids_token": [fid_token] if fid_token else [],
                "pwd_id": info.get("shareId"),
                "stoken": stoken,
                "speedup_session": "",
            })
            o = d.get("data")
            if isinstance(o, list):
                o = o[0] if o else {}
            dl = (o or {}).get("download_url") or ""
            if dl.startswith("http"):
                res = jdumps({"parse": 0, "url": dl,
                              "header": {"User-Agent": UC_UA, "Referer": dl + "\\ ",
                                         "Accept-Encoding": "identity"}})
                self._nolongin_cache[key] = (time.time() + 60, res)
                return res
        return None

    def list_files(self, pdir_fid="0", page=1, size=200):
        d = self._api("file/sort?%s&uc_param_str=&pdir_fid=%s&_page=%s&_size=%s"
                      "&_fetch_total=1&_fetch_sub_dirs=0&_sort=file_type:asc,file_name:asc"
                      % (UC_PR, pdir_fid, page, size), None, "get")
        return (d.get("data") or {}).get("list") or []

    def _ensure_save_dir(self):
        if self._save_dir:
            return self._save_dir
        for it in self.list_files("0"):
            if it.get("file_name") == UC_SAVE_DIR_NAME:
                self._save_dir = it.get("fid")
                self._api("file/delete?%s&pdir_fid=%s&_page=1&_size=200" % (UC_PR, self._save_dir),
                          {"action_type": 2, "filelist": [self._save_dir], "exclude_fids": []})
                self._save_dir = None
                break
        d = self._api("file?%s" % UC_PR, {"pdir_fid": "0", "file_name": UC_SAVE_DIR_NAME,
                                          "dir_path": "", "dir_init_lock": False})
        if (d.get("data") or {}).get("fid"):
            self._save_dir = d["data"]["fid"]
        return self._save_dir

    def save(self, info):
        d0 = self._ensure_save_dir()
        if not d0:
            return None
        stoken = info.get("stoken")
        if not stoken:
            stoken = (self.get_share_token(info.get("shareId")) or {}).get("stoken")
        if not stoken:
            return None
        d = self._api("share/sharepage/save?%s" % UC_PR, {
            "fid_list": [info.get("fid")],
            "fid_token_list": [info.get("share_fid_token") or ""],
            "to_pdir_fid": d0,
            "pwd_id": info.get("shareId"),
            "stoken": stoken,
            "pdir_fid": "0",
            "scene": "link",
        })
        task = (d.get("data") or {}).get("task_id")
        if not task:
            return None
        for i in range(4):
            t = self._api("task?%s&task_id=%s&retry_index=%d" % (UC_PR, task, i), None, "get")
            fids = ((t.get("data") or {}).get("save_as") or {}).get("save_as_top_fids") or []
            if fids:
                return fids[0]
            time.sleep(0.4)
        return None

    def download_url(self, fid):
        d = self._api("file/download?%s&uc_param_str=" % UC_PR, {"fids": [fid]})
        arr = d.get("data") or []
        if isinstance(arr, dict):
            arr = [arr]
        for x in arr:
            if (x or {}).get("download_url"):
                return x["download_url"]
        return None

    def transcoding(self, fid):
        d = self._api("file/v2/play?%s" % UC_PR, {"fid": fid,
                                                  "resolutions": "normal,low,high,super,2k,4k",
                                                  "supports": "fmp4"})
        nm = {"FOUR_K": "4K", "SUPER": "超清", "HIGH": "高清", "NORMAL": "流畅"}
        out = []
        for v in ((d.get("data") or {}).get("video_list") or []):
            vi = v.get("video_info") or {}
            if vi.get("url"):
                out.append({"url": vi["url"], "name": nm.get(vi.get("resoultion"), vi.get("resoultion")),
                            "w": vi.get("width") or 0})
        out.sort(key=lambda x: -x["w"])
        return out

    def play_from_info(self, info):
        if isinstance(info, str):
            info = jloads(info, {}) or {}
        no = self.no_login_url(info)
        if no:
            return no
        if not self.get_cookie():
            raise RuntimeError("UC：免登录直链拿不到（链接可能失效），本线路需要配置 UC Cookie")
        fid = self.save(info)
        if not fid:
            raise RuntimeError("UC 转存失败（空间不足或 Cookie 失效）")
        raw = self.download_url(fid)
        trans = self.transcoding(fid)
        urls = []
        if raw:
            urls += ["原画", raw]
        for t in trans:
            urls += [t["name"], t["url"]]
        if not urls:
            raise RuntimeError("UC 获取直链失败")
        # __RAR5_DIRECT_GUARD__ 直出前也探测 RAR5，防 direct=1 绕过屏蔽
        try:
            _first_url = urls[1] if len(urls) >= 2 and isinstance(urls[1], str) and urls[1].startswith("http") else ""
            if _first_url and probe_rar5(_first_url):
                return jdumps({"parse": 0, "url": "", "error": _RAR5_TIP})
        except Exception:
            pass
        return jdumps({"parse": 0, "url": urls[1] if len(urls) == 2 else urls,
                       "header": self.play_headers()})


_U = None


def uc_get(cookie=None):
    global _U
    if _U is None:
        _U = UC(cookie or "")
    elif cookie:
        _U.set_cookie(cookie)
    return _U


def uc_detail_from_links(links):
    u = uc_get()
    if isinstance(links, str):
        links = [links]
    play_from, play_url = [], []
    name, content = "", ""
    has_ck = bool(u.get_cookie())
    for i, link in enumerate(links):
        try:
            title, videos = u.scan_share(link)
        except Exception as e:
            log("UC 链接失败", link[:60], e)
            continue
        if not videos:
            continue
        if not name:
            name = title or "UC网盘视频"
        content += link + "\n"
        vids = dedup_videos(sort_video_list(videos))
        urls = []
        for v in vids:
            obj = {"pan": "uc", "fid": v["fid"], "shareId": v["shareId"], "stoken": v["stoken"],
                   "share_fid_token": v["share_fid_token"]}
            urls.append("%s$%s" % (fmt_video_name(v["file_name"], v["size"]), jdumps(obj)))
        prefix = "UC#%d" % (i + 1) if len(links) > 1 else "UC"
        play_from.append("%s-无限" % prefix)
        play_url.append("#".join(urls))
    if not play_from:
        raise RuntimeError("UC：没解析出可播放的视频")
    return {"vod_name": name or "UC网盘视频",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
            "vod_content": content}


# =====================================================================
# 百度网盘驱动（CWP 原版「百度无限」链路的 py 复现：share/list 签名直取，不转存）
# =====================================================================
UA_BD = ("netdisk;13.37.3;24031PN0DC;android-android;12;JSbridge4.4.0;"
         "jointBridge;1.1.0;")
BD_CHANNEL = "android_12_24031PN0DC_bd-netdisk_1026962m"
_SALT_A = "ebrcUYiuxaZv2XGu7KIYKxUrqfnOfpDF"
_SALT_B = "73CED981D0F186D12BC18CAE1684FFD5|VSRCQTF6W"
_SALT_C = "73CED981D0F186D12BC18CAE1684FFD5|VSRCQTF6W13.37.3ae5821440fab5e1a61a025f014bd8972"


def _sha1(s):
    return hashlib.sha1((s or "").encode("utf-8")).hexdigest()


def _rand(n):
    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "".join(random.choice(chars) for _ in range(n))


def _userid(cookie):
    m = re.search(r"BDUSS=([^;]+)", cookie or "")
    return m.group(1) if m else ""


def bd_parse_share(url):
    """解析 pan.baidu.com/s/1XXX?pwd=xxxx，返回 (surl, pwd)。surl 去掉前导 1。"""
    if not isinstance(url, str):
        return None
    m = re.search(r"/s/1([^?&#/\s]+)", url)
    if not m:
        m = re.search(r"share/init\?surl=1([^&\s]+)", url)
    if not m:
        return None
    surl = urllib.parse.unquote(m.group(1))
    pwd = ""
    m2 = re.search(r"[?&]pwd=([^&#\s]+)", url)
    if m2:
        pwd = urllib.parse.unquote(m2.group(1))
    return (surl, pwd)


def is_baidu_link(url):
    return isinstance(url, str) and bool(re.search(r"pan\.baidu\.com/(s/1|share/init)", url))


class Baidu(object):
    def __init__(self, cookie=""):
        self._cookie = ""
        self._bdclnd = ""
        self._shareid = ""
        self._uk = ""
        self._sekey = ""
        self._fid_map = {}
        self._get_dlink_err = ""
        if cookie:
            self.set_cookie(cookie)

    def set_cookie(self, ck):
        raw = (ck or "").strip()
        # 支持 jar 配置中心的账号 JSON：{"userId":"...","cookie":"BDUSS=...;STOKEN=...",...}
        # 自动提取 cookie 与 userId，严格对齐 jar 的配置读取方式。
        if raw.startswith("{"):
            try:
                obj = jloads(raw, None) or {}
                if isinstance(obj, dict):
                    c = obj.get("cookie") or obj.get("ck") or ""
                    if c:
                        raw = c
                    uid = obj.get("userId") or obj.get("userid") or obj.get("uk") or ""
                    if uid:
                        self._account_userid = str(uid).strip()
                        kv_set("baidu_userid", self._account_userid)
                        log("百度 userId(账号JSON)", self._account_userid)
            except Exception:
                pass
        self._cookie = raw.replace("\r", "").replace("\n", "").strip()
        kv_set("baiducookie", self._cookie)
        log("百度 cookie 长度", len(self._cookie))

    def get_cookie(self):
        if not self._cookie:
            self._cookie = kv_get("baiducookie", "")
        return self._cookie

    def headers(self, extra=None):
        h = {"User-Agent": UA_BD, "Accept": "application/json, text/plain, */*",
             "Cookie": self.get_cookie(), "Referer": "https://pan.baidu.com/",
             "Origin": "https://pan.baidu.com",
             "Content-Type": "application/x-www-form-urlencoded"}
        if extra:
            h.update(extra)
        return h

    def _plain_headers(self):
        return {"User-Agent": UA_BD, "Cookie": self.get_cookie(),
                "Referer": "https://pan.baidu.com", "Origin": "https://pan.baidu.com"}

    def verify_pwd(self, surl, pwd):
        if not pwd:
            return ""
        url = ("https://pan.baidu.com/share/verify?t=%d&surl=%s"
               "&channel=chunlei&web=1&app_id=250528&bdstoken="
               % (int(time.time() * 1000), surl))
        h = self.headers({"Content-Type": "application/x-www-form-urlencoded"})
        r = http(url, method="POST", headers=h,
                 body=urllib.parse.urlencode({"pwd": pwd}))
        d = r.json({}) or {}
        if d.get("errno") == 0:
            return d.get("randsk") or ""
        return ""

    def share_list(self, surl, bdclnd=""):
        h = self.headers({"Cookie": (self.get_cookie() + "; BDCLND=" + bdclnd).strip("; ")})
        url = ("https://pan.baidu.com/share/list?web=5&app_id=250528&desc=1"
               "&showempty=0&page=1&num=100&order=name&shorturl=%s&root=1"
               "&view_mode=1&channel=chunlei&web=1&bdstoken=" % surl)
        d = http(url, headers=h).json({}) or {}
        if d.get("errno") not in (0, None):
            return ("", "", [])
        items = d.get("list") or []
        shareid = str(d.get("share_id") or (items[0].get("share_id", "") if items else "") or "")
        uk = str(d.get("uk") or (items[0].get("uk", "") if items else "") or "")
        return (shareid, uk, items)

    def walk_list(self, shareid, uk, sekey, path="/"):
        h = self.headers({"Cookie": (self.get_cookie() + "; BDCLND=" + sekey).strip("; ")})
        url = ("https://pan.baidu.com/share/list?shareid=%s&uk=%s&sekey=%s"
               "&order=name&desc=1&showempty=0&view_mode=1&web=1&page=1&num=1000"
               "&dir=%s&channel=chunlei&web=1&app_id=250528&bdstoken="
               % (shareid, uk, urllib.parse.quote(sekey or ""), urllib.parse.quote(path)))
        d = http(url, headers=h).json({}) or {}
        return d.get("list") or []

    def get_dlink(self, fid, shareid, uk, sekey):
        """CWP jar「百度无限」链路 getVideoUrl：share/list 签名直取 dlink，不转存、不删副本。"""
        self._get_dlink_err = ""
        try:
            ck = self.get_cookie()
            bduss = _userid(ck)
            # 对齐 jar: l()=r('userId') 是账号 userId，拿不到为空串；
            # 绝不能用 BDUSS 兜底（BDUSS 当 userId 会让签名必错、share/list 无 dlink）。
            uid = self._get_userid() or ""
            t = str(int(time.time() * 1000))
            rand = _sha1(_sha1(bduss) + uid + _SALT_A + t + _SALT_C)
            devuid = urllib.parse.quote(_SALT_B, safe="")
            url = ("https://pan.baidu.com/share/list?shareid=%s&uk=%s&fid=%s&sekey=%s"
                   "&origin=dlna&devuid=%s&clienttype=1&channel=%s"
                   "&version=13.37.3&time=%s&rand=%s"
                   % (shareid, uk, fid, sekey or "",
                      devuid, BD_CHANNEL, t, rand))
            h = self._plain_headers()
            d = http(url, headers=h).json({}) or {}
            lst = d.get("list") or []
            dlink = (lst[0].get("dlink") if lst else "") or ""
            if not dlink:
                self._get_dlink_err = "百度 share/list 无 dlink（errno=%s,%s）" % (d.get("errno"), d.get("err_msg") or d.get("show_msg") or "")
                log("百度 share/list 失败", "errno=%s" % d.get("errno"), "uid=%s" % uid, "fid=%s" % fid)
                return ""
            return self._resolve_dlink(dlink)
        except Exception as e:
            log("百度 get_dlink 失败", str(e)[:120])
            self._get_dlink_err = str(e)[:120]
            return ""

    def _resolve_dlink(self, dlink, sekey=""):
        try:
            h = self._plain_headers()
            r = http(dlink, headers=h, raw=True, retry=0, allow_redirects=False)
            loc = r.headers.get("location") or r.headers.get("Location") or ""
            if loc.startswith("http"):
                return loc
            return dlink
        except Exception:
            return dlink

    def _get_userid(self):
        """严格对齐 jar 的 l() = r(\"userId\")：只读配置里的 userId。

        重要：jar 的 userId 来自配置中心登录结果（形如 {"userId":"6967755751",...}），
        它不是百度 uk，也不是 BDUSS。签名 rand = sha1(sha1(BDUSS)+userId+SALT_A+time+SALT_C)
        必须用这个 userId，实测填错(空串/uk)会得到 errno=8001，填对则 errno=0。
        绝不能再用 gettemplatevariable 实时抓 uk 当 userId（那是错的，正是之前播放失败的根源）。
        """
        if getattr(self, "_userid", ""):
            return self._userid
        v = kv_get("baidu_userid", "") or kv_get("baiduUserId", "") or kv_get("userId", "")
        if v:
            self._userid = str(v).strip()
            return self._userid
        # 兜底：尝试从 Cookie 所在账号 JSON 里已缓存的 userId（set_cookie 时解析）
        acc = getattr(self, "_account_userid", "")
        if acc:
            self._userid = acc
            return self._userid
        return ""

    def scan_share(self, share_url, max_depth=3):
        info = bd_parse_share(share_url)
        if not info:
            raise RuntimeError("不是有效的百度分享链接（需要 pan.baidu.com/s/1xxx 格式）")
        surl, pwd = info
        if not self.get_cookie():
            raise RuntimeError("未配置百度 Cookie（BDUSS），请在配置 ext 的 baiduck 里填")
        sekey = self.verify_pwd(surl, pwd) if pwd else ""
        shareid, uk, root_items = self.share_list(surl, sekey)
        if not shareid or not uk:
            shareid, uk, root_items = self.share_list(surl, "")
        if not shareid or not uk:
            raise RuntimeError("百度分享解析失败（链接失效/提取码错误/账号被风控需验证）")
        self._shareid, self._uk, self._sekey = shareid, uk, sekey
        videos = []
        queue = [("/", 0)]
        seen = set()
        while queue and len(seen) < 500:
            path, depth = queue.pop(0)
            if path in seen:
                continue
            seen.add(path)
            items = root_items if path == "/" and not seen.__len__() > 1 else self.walk_list(shareid, uk, sekey, path)
            for it in items:
                is_dir = it.get("isdir") in (1, "1", True)
                if is_dir:
                    if depth < max_depth:
                        queue.append((it.get("path") or path, depth + 1))
                else:
                    fname = it.get("filename") or ""
                    if not fname:
                        p = it.get("path") or ""
                        fname = p.rsplit("/", 1)[-1] if p else ""
                    # 与夸克/UC 对齐：传入 size，否则无集数的伪装后缀视频(如 Movie.zip)
                    # 因 size=0 被 is_masked_video 判为非视频而过滤 → 百度线路缺集。
                    if not is_video_or_music(fname, it.get("size") or 0):
                        continue
                    fid = str(it.get("fs_id") or it.get("fid") or "")
                    videos.append({
                        "fid": fid,
                        "file_name": fname,
                        "size": it.get("size") or 0,
                        "shareId": shareid, "uk": uk, "sekey": sekey,
                    })
                    self._fid_map[fid] = (shareid, uk, sekey)
        if not videos:
            raise RuntimeError("百度：没解析出可播放的视频（可能提取码错误或需登录）")
        return ("", videos)

    def play_from_info(self, info, resolution=None):
        if isinstance(info, str):
            info = jloads(info, {}) or {}
        fid = info.get("fid") or ""
        shareid = info.get("shareId") or self._shareid
        uk = info.get("uk") or self._uk
        sekey = info.get("sekey") if "sekey" in info else self._sekey
        url = self.get_dlink(fid, shareid, uk, sekey)
        if not url:
            reason = getattr(self, "_get_dlink_err", "") or "Cookie 失效或文件已被清理"
            raise RuntimeError("百度：%s" % reason)
        h = self._plain_headers()  # 保留百度 UA + Cookie + Referer，dlink 鉴权必需（BDUSS/STOKEN/BTOKEN）
        # 断流优化(实测)：并发 16→8、单片 512→1024，请求压力降到约 1/4；配合分片退避重试自愈
        # 走 GO 代理时对齐 jar c.c：header 用 JSON 字符串（GO 代理从 URL 参数里解析）；
        # GO 不在线（OK影视 5.1.6）直出裸 dlink 时 header 用 dict（与 UC/夸克一致，
        # 播放器按 dict 应用鉴权头；直链时传 JSON 字符串会被忽略导致 403）。
        if not _should_direct(url, info):
            def _bd_refresh(_fid=fid, _sid=shareid, _uk=uk, _sk=sekey):
                # 直链过期(401/403/410/412)时本地代理调它重调 share/list 签名取新 dlink。
                try:
                    _u = self.get_dlink(_fid, _sid, _uk, _sk)
                    if not _u:
                        return ("", {})
                    return (_u, self._plain_headers())
                except Exception as _e:
                    log("百度刷新直链失败", str(_e)[:120])
                    return ("", {})
            play_url = build_mt_url(url, h, info.get("thread") or 8,
                                    info.get("chunk") or 1024, refresh=_bd_refresh)
            # GO 在线：header 走 GO URL 参数里的 JSON 字符串（对齐 jar）；
            # 本地代理：header 已在代理侧注册，播放器侧用 dict（JSON 字符串会被忽略致 403）。
            hdr = jdumps(h) if play_url.startswith(_GO_BASE) else h
        else:
            play_url = url
            hdr = h
        return jdumps({"parse": 0, "url": play_url,
                       "format": "application/octet-stream",
                       "header": hdr})


_B = None


def baidu_get(cookie=None):
    global _B
    if _B is None:
        _B = Baidu(cookie or "")
    elif cookie:
        _B.set_cookie(cookie)
    return _B


def baidu_detail_from_links(links):
    b = baidu_get()
    if isinstance(links, str):
        links = [links]
    play_from, play_url = [], []
    name, content = "", ""
    for i, link in enumerate(links):
        try:
            title, videos = b.scan_share(link)
        except Exception as e:
            log("百度链接失败", link[:60], e)
            continue
        if not videos:
            continue
        if not name:
            name = title or "百度网盘视频"
        content += link + "\n"
        vids = dedup_videos(sort_video_list(videos))
        urls = []
        for v in vids:
            obj = {"pan": "baidu", "fid": v["fid"], "shareId": v["shareId"],
                   "uk": v["uk"], "sekey": v["sekey"]}
            urls.append("%s$%s" % (fmt_video_name(v["file_name"], v["size"]), jdumps(obj)))
        if urls:
            play_from.append("%s-无限" % ("百度#%d" % (i + 1) if len(links) > 1 else "百度"))
            play_url.append("#".join(urls))
    if not play_from:
        raise RuntimeError("百度：没解析出可播放的视频")
    return {"vod_name": name or "百度网盘视频",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
            "vod_content": content}


# 分享解析短时缓存：进详情后返回再点进，3 分钟内直接命中，避免重复请求网盘接口
_SCAN_CACHE = {}
_SCAN_TTL = 180


def _scan_cached(key, fn):
    now = time.time()
    hit = _SCAN_CACHE.get(key)
    if hit and now - hit[0] < _SCAN_TTL:
        return hit[1]
    val = fn()  # 只缓存成功结果；异常向外抛，不写缓存
    _SCAN_CACHE[key] = (now, val)
    if len(_SCAN_CACHE) > 300:  # 控制内存，清掉过期项
        for k in [k for k, v in _SCAN_CACHE.items() if now - v[0] >= _SCAN_TTL]:
            _SCAN_CACHE.pop(k, None)
    return val

# =====================================================================
# 迅雷云盘驱动 Thunder（从 CWP jar com.github.catvod.spider.merge.b.X 1:1 移植）
# 纯 HTTP 自算直链：captcha 签名(MD5 循环) -> captcha_token -> share/detail 列目录
#   -> share/restore 转存 -> 轮询 tasks -> web_content_link 取直链。
# token 失效自动 refresh_token 续期；直链双路：py 自算优先，失败回退 APK 代理接口。
# 登录态读 xunlei.txt（与 jar 同格式：deviceid / token_resp）。
# =====================================================================

_XL_CLIENT_ID = "Xp6vsxz_7IYVw2BB"
_XL_VERSION = "8.31.0.9726"
_XL_PACKAGE = "com.xunlei.downloadprovider"
# UA 对齐 jar：UA 字符串版本 25.0.6.30 / sdkVersion 513006（jar 实测值）。
# 注意 captcha 签名的 client_version(_XL_VERSION) 仍为 8.31.0.9726，与 jar 一致——
# jar 里 UA 版本与签名版本本就是分离的，切勿把签名版本也改掉。
_XL_UA = ("ANDROID-com.xunlei.downloadprovider/25.0.6.30 netWorkType/5G appid/40 "
          "deviceName/Xiaomi_M2004j7ac deviceModel/M2004J7AC OSVersion/12 protocolVersion/301 "
          "platformVersion/10 sdkVersion/513006 Oauth2Client/0.9 "
          "(Linux 4_14_186-g844fd19c60e0) (JAVA 0)")
# X 构造函数里 this.h 的 10 个固定盐（签名循环逐轮追加）
_XL_SALTS = [
    "9uJNVj/wLmdwKrJaVj/omlQ",
    "Oz64Lp0GigmChHMf/6TNfxx7O9PyopcczMsnf",
    "Eb+L7Ce+Ej48u",
    "jKY0",
    "ASr0zCl6v8W4aidjPK5KHd1Lq3t+vBFf41dqv5+fnOd",
    "wQlozdg6r1qxh0eRmt3QgNXOvSZO6q/GXK",
    "gmirk+ciAvIgA/cxUUCema47jr/YToixTT+Q6O",
    "5IiCoM9B1/788ntB",
    "P07JH0h6qoM6TSUAK2aL9T5s2QBVeY9JWvalf",
    "+oK0AN",
]

# ---- 账号密码登录（1:1 对齐 AList thunder 驱动官方 downloadprovider 客户端）----
# 账号密码登录走 com.xunlei.downloadprovider（官方安卓主端，风控宽松），
# 与扫码登录共用同一个 client_id。constants 来自 AList drivers/thunder 8.31.0.9726。
_XL_BROWSER_CLIENT_ID = "Xp6vsxz_7IYVw2BB"
_XL_BROWSER_CLIENT_SECRET = "Xp6vsy4tN9toTVdMSpomVdXpRmES"
_XL_BROWSER_VERSION = "8.31.0.9726"
_XL_BROWSER_PACKAGE = "com.xunlei.downloadprovider"
_XL_BROWSER_APPID = "40"
_XL_BROWSER_APPKEY = "34a062aaa22f906fca4fefe9fb3a3021"
_XL_BROWSER_SDKVERSION = "512000"
_XL_BROWSER_SIGN_PROVIDER = "access_end_point_token"
_XL_BROWSER_REDIRECT_URI = "xlaccsdk01://xunlei.com/callback?state=harbor"
# captcha 签名盐 = AList Algorithms，与扫码用的 _XL_SALTS 是同一组
_XL_BROWSER_SALTS = _XL_SALTS
# 通用 API UA（captcha/signin/续期）
_XL_BROWSER_UA = ("ANDROID-com.xunlei.downloadprovider/8.31.0.9726 netWorkType/5G appid/40 "
                  "deviceName/Xiaomi_M2004j7ac deviceModel/M2004J7AC OSVersion/12 protocolVersion/301 "
                  "platformVersion/10 sdkVersion/512000 Oauth2Client/0.9 "
                  "(Linux 4_14_186-perf-gddfs8vbb238b) (JAVA 0)")
# coreLogin v3 专属 UA
_XL_CORELOGIN_UA = "android-ok-http-client/xl-acc-sdk/version-5.0.12.512000"


def is_xunlei_link(url):
    return isinstance(url, str) and bool(re.search(
        r"(?:pan\.xunlei\.com|mobile\.xunlei\.com|yun\.xunlei\.com)/s/[A-Za-z0-9_-]+", url or ""))


def _xl_extract_share(s):
    """从分享文本/链接里抠出 share_id 和 pass_code。
    支持 pan.xunlei.com/s/<id>?pwd=xxxx 与 jar 的 shareId+pass_code 形式。"""
    s = (s or "").strip()
    m = re.search(r"/s/([A-Za-z0-9_-]+)", s)
    sid = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"[?&](?:pwd|passcode|pass_code|pwd_id)=([A-Za-z0-9]+)", s, re.I)
    if mp:
        pwd = mp.group(1)
    if not sid:
        # 纯 ID / ID+提取码 形式: "VPxxx 1234" 或 "VPxxx+1234"
        m2 = re.match(r"^\s*([A-Za-z0-9]{8,})\s*[\s+]\s*([A-Za-z0-9]{4})\s*$", s)
        if m2:
            sid, pwd = m2.group(1), m2.group(2)
        elif re.match(r"^[A-Za-z0-9]{8,}\s*$", s):
            sid = s.strip()
    return sid, pwd


def _apk_proxy_base():
    """APK 内置 jar 的本地代理地址（do=pan 接口），默认 127.0.0.1:9978。"""
    return "http://127.0.0.1:9978/proxy"


# 迅雷登录态不再内置账号：统一由 ext 配置(xunleick) / 本地 xunlei.txt / 缓存提供。


class Thunder(object):
    """迅雷云盘驱动：严格复刻 jar X.java 的签名/取链链路。"""

    def __init__(self, config=None):
        self._cfg = {}
        self._token_resp = {}
        self._device_id = ""
        self._caps = {}          # action -> (expire_ms, token)
        self._last_err = ""
        self._title = ""
        self._user = ""          # 账号密码登录：用户名(手机号/邮箱/迅雷号)
        self._pwd = ""           # 账号密码登录：密码
        self._creditkey = ""     # 信任密钥（短信验证后回填）
        self._review_data = {}   # review_panel 验证数据
        self._login_caps = {}    # 登录 captcha token 缓存
        self._load_config(config)

    # ---------- 登录态 ----------
    def _load_config(self, config=None):
        raw = config
        if raw is None:
            raw = (kv_get("xunleiconfig", "") or _read_local_file("xunlei.txt") or "")
        if isinstance(raw, dict):
            self._cfg = raw
        elif isinstance(raw, str) and raw.strip():
            s = raw.strip()
            if s.startswith("{"):
                try:
                    self._cfg = jloads(s, {}) or {}
                except Exception:
                    self._cfg = {}
            else:
                txt = _read_local_file(s)
                if txt:
                    try:
                        self._cfg = jloads(txt.strip(), {}) or {}
                    except Exception:
                        self._cfg = {}
        # ★ 先解析登录 token，再决定 device_id。顺序关键：扫码扁平凭据缺 deviceid，
        #   必须先拿到 token 才能派生稳定设备号，否则会被误判成游客→随机 device_id。
        #   支持三种凭据形态：jar 的 token_resp / token 字符串 / 扫码扁平 access_token。
        self._token_resp = self._cfg.get("token_resp") or self._cfg.get("token") or {}
        if (not self._token_resp) and self._cfg.get("access_token"):
            self._token_resp = self._cfg
        if isinstance(self._token_resp, str):
            try:
                self._token_resp = jloads(self._token_resp, {}) or {}
            except Exception:
                self._token_resp = {}
        if not isinstance(self._token_resp, dict):
            self._token_resp = {}
        # 扁平 token 规范化写回 cfg：提升成标准 token_resp 结构，
        # 供 _save_config 持久化 → 凭据字段补全（下次读就是完整的 jar 格式）。
        if self._token_resp.get("access_token"):
            self._cfg["token_resp"] = self._token_resp

        self._device_id = self._cfg.get("deviceid") or ""
        self._guest = False
        if not self._device_id:
            if self._token_resp.get("access_token"):
                # 有登录态但缺 deviceid（扫码扁平凭据）：从账号 sub 派生一个稳定的
                # 32 位 device_id，避免退化成游客随机号。captcha 签名里的 device_id
                # 只是本地设备标识，与 token 无强绑定，保持稳定即可。写回 cfg 一并持久化。
                try:
                    _seed = str(self._token_resp.get("sub") or self._token_resp.get("user_id")
                                or self._token_resp.get("access_token") or "")
                    self._device_id = hashlib.md5(("xl_" + _seed).encode("utf-8")).hexdigest()
                    self._cfg["deviceid"] = self._device_id
                except Exception:
                    self._device_id = uuid.uuid4().hex
            else:
                # 游客(device_id)免登录列目录：无配置时生成持久化的随机 device_id，
                # 使 captcha 签名可用 → scan_share 能列出剧集 → 详情页显示迅雷线路。
                self._guest = True
                self._device_id = kv_get("xl_guest_deviceid", "") or ""
                if not self._device_id:
                    try:
                        self._device_id = uuid.uuid4().hex
                        kv_set("xl_guest_deviceid", self._device_id)
                    except Exception:
                        self._device_id = uuid.uuid4().hex
        # 账号密码登录：ext 传 xunlei_user/xunlei_password（或 JSON 里的 username/password/user/pwd）
        self._user = str(self._cfg.get("username") or self._cfg.get("xunlei_user")
                         or self._cfg.get("user") or "").strip()
        self._pwd = str(self._cfg.get("password") or self._cfg.get("xunlei_password")
                        or self._cfg.get("xunlei_pass") or self._cfg.get("pwd") or "").strip()
        # 配了账号密码就不是游客：即使没有扫码 deviceid，也要走账号密码登录链路
        if self._user and self._pwd:
            self._guest = False
        # 信任密钥（CreditKey）：触发 review_panel 风控后，用户短信验证一次拿到，
        # 填回配置后即可自动登录。AList 同名字段。
        self._creditkey = str(self._cfg.get("xunlei_creditkey")
                              or self._cfg.get("creditkey") or self._cfg.get("credit_key")
                              or "").strip()
        # 账号密码模式：device_id 必须是稳定 32 位（验证结果绑定设备，频繁更换会反复触发风控）
        if (self._user and self._pwd) and self._device_id and len(self._device_id) != 32:
            self._device_id = hashlib.md5(self._device_id.encode("utf-8")).hexdigest()

    def _save_config(self):
        try:
            kv_set("xunleiconfig", jdumps(self._cfg))
        except Exception:
            pass

    def _access_token(self):
        return (self._token_resp.get("access_token") or "")

    def _auth(self):
        t = self._access_token()
        return ("Bearer " + t) if t else ""

    # ---------- 请求头（对齐 jar o()/r()） ----------
    def _headers(self, auth=True, captcha=None):
        h = {
            "User-Agent": _XL_UA,
            "Referer": "https://pan.xunlei.com/",
            "Origin": "https://pan.xunlei.com",
            "X-Client-Id": _XL_CLIENT_ID,
        }
        if self._device_id:
            h["X-Device-Id"] = self._device_id
        if auth and self._auth():
            h["Authorization"] = self._auth()
        if captcha:
            h["x-captcha-token"] = captcha
        return h

    # ---------- 账号密码登录（移植 pan-client thunder_browser） ----------
    def _browser_headers(self, ua=None):
        """账号密码登录接口专用 header（对齐 AList Common.Request）。"""
        h = {
            "User-Agent": ua or _XL_BROWSER_UA,
            "Accept": "application/json;charset=UTF-8",
            "Content-Type": "application/json",
            "x-device-id": self._device_id or "",
            "x-client-id": _XL_BROWSER_CLIENT_ID,
            "x-client-version": _XL_BROWSER_VERSION,
        }
        return h

    def _gen_device_sign(self, device_id, package_name=None):
        """devicesign = div101.<deviceid> + md5(sha1(deviceid+package+appid+appkey))。
        对齐 pan-client generateDeviceSign()。"""
        package_name = package_name or _XL_BROWSER_PACKAGE
        base = "%s%s%s%s" % (device_id, package_name,
                             _XL_BROWSER_APPID, _XL_BROWSER_APPKEY)
        sha1s = hashlib.sha1(base.encode("utf-8")).hexdigest()
        md5s = hashlib.md5(sha1s.encode("utf-8")).hexdigest()
        return "div101.%s%s" % (device_id, md5s)

    def _browser_captcha_sign(self):
        """登录 captcha 签名：12 轮 md5 循环，meta 带 client_version/package/timestamp/captcha_sign。"""
        ts = str(int(time.time() * 1000))
        sb = (_XL_BROWSER_CLIENT_ID + _XL_BROWSER_VERSION + _XL_BROWSER_PACKAGE
              + (self._device_id or "") + ts)
        for salt in _XL_BROWSER_SALTS:
            sb = hashlib.md5((sb + salt).encode("utf-8")).hexdigest().lower()
        return ts, {
            "client_version": _XL_BROWSER_VERSION,
            "package_name": _XL_BROWSER_PACKAGE,
            "timestamp": ts,
            "captcha_sign": "1." + sb,
        }

    def _action_of(self, method, url):
        """GetAction：取 URL path + METHOD，如 POST:/v1/auth/signin/token。"""
        m = re.search(r"://[^/]+((?:/[^/\s?#]+)*)", url or "")
        path = m.group(1) if m else ""
        return method.upper() + ":" + path

    def _refresh_captcha_login(self, action, identity, user_id=None):
        """登录相关接口的 captcha_token。identity 为用户名（登录时）或 user_id（登录后）。
        meta 按 identity 类型：邮箱→email，手机号→phone_number，其余→username（登录时）
        或 client_version/package_name/user_id + captcha_sign（登录后刷新）。"""
        hit = self._login_caps.get(action)
        if hit and hit[0] > int(time.time() * 1000):
            return hit[1]
        if user_id:
            _, meta = self._browser_captcha_sign()
            meta["user_id"] = str(user_id or "")
        else:
            # 对齐 AList RefreshCaptchaTokenInLogin：邮箱→email，手机号(11-18位)→phone_number，
            # 其余→username。手机号去 +86 前缀，服务端按原始身份比对。
            meta = {}
            ident = str(identity or "").strip()
            if ident.startswith("+86"):
                ident = ident[3:].strip()
            ident = ident.replace(" ", "")
            if re.match(r"^\w+([-+.]\w+)*@\w+([-.]\w+)*\.\w+([-.]\w+)*$", ident):
                meta["email"] = ident
            elif 11 <= len(ident) <= 18 and ident.isdigit():
                meta["phone_number"] = ident
            else:
                meta["username"] = ident
        _prev_ct = self._login_caps.get("_token") or ""
        body = {
            "action": action,
            "captcha_token": _prev_ct,
            "client_id": _XL_BROWSER_CLIENT_ID,
            "device_id": self._device_id or "",
            "meta": meta,
            "redirect_uri": _XL_BROWSER_REDIRECT_URI,
        }
        d = http("https://xluser-ssl.xunlei.com/v1/shield/captcha/init",
                 method="POST", headers=self._browser_headers(),
                 data=body, timeout=15).json({}) or {}
        # 需要人工滑块验证：给出链接，交由用户处理
        if d.get("url"):
            self._last_err = "迅雷：需要滑块验证（请在浏览器完成）：%s" % str(d.get("url"))[:160]
            log("迅雷 captcha 需验证", self._last_err)
            return ""
        ct = d.get("captcha_token") or ""
        if not ct:
            self._last_err = "迅雷：captcha_token 获取失败 %s" % str(
                d.get("error_description") or d.get("error") or "")[:100]
            return ""
        self._login_caps["_token"] = ct
        ttl = max(0, int(d.get("expires_in") or 300) - 30) * 1000 + int(time.time() * 1000)
        self._login_caps[action] = (ttl, ct)
        return ct

    def _core_login(self, username, password):
        """coreLogin v3：用户名+密码换 sessionID。失败返回 ''。
        风控 review_panel 时生成验证数据（creditkey/reviewurl/deviceid/devicesign），
        存入 self._review_data 供用户短信验证一次后回填 creditkey。"""
        if not self._device_id:
            self._device_id = uuid.uuid4().hex
        if len(self._device_id) != 32:
            self._device_id = hashlib.md5(self._device_id.encode("utf-8")).hexdigest()
        url = "https://xluser-ssl.xunlei.com/xluser.core.login/v3/login"
        body = {
            "protocolVersion": "301",
            "sequenceNo": "1000012",
            "platformVersion": "10",
            "isCompressed": "0",
            "appid": _XL_BROWSER_APPID,
            "clientVersion": _XL_BROWSER_VERSION,
            "peerID": "00000000000000000000000000000000",
            "appName": "ANDROID-" + _XL_BROWSER_PACKAGE,
            "sdkVersion": _XL_BROWSER_SDKVERSION,
            "devicesign": self._gen_device_sign(self._device_id),
            "netWorkType": "WIFI",
            "providerName": "NONE",
            "deviceModel": "M2004J7AC",
            "deviceName": "Xiaomi_M2004j7ac",
            "OSVersion": "12",
            "creditkey": self._creditkey or "",
            "hl": "zh-CN",
            "userName": username,
            "passWord": password,
            "verifyKey": "",
            "verifyCode": "",
            "isMd5Pwd": "0",
        }
        try:
            d = http(url, method="POST",
                     headers=self._browser_headers(ua=_XL_CORELOGIN_UA),
                     data=body, timeout=20).json({}) or {}
        except Exception as e:
            self._last_err = "迅雷 coreLogin 异常：%s" % str(e)[:100]
            return ""
        sid = d.get("sessionID") or ""
        if sid:
            # 登录成功，消费掉已用过的 creditkey
            if self._creditkey:
                self._creditkey = ""
                self._cfg.pop("xunlei_creditkey", None)
                self._cfg.pop("creditkey", None)
            return sid
        # review_panel：导出验证数据，交由用户短信验证一次
        if d.get("error") == "review_panel" or int(d.get("errorCode") or 0) == 1007:
            ds = self._gen_device_sign(self._device_id)
            reviewurl = str(d.get("reviewurl") or "")
            if reviewurl and "deviceid=" not in reviewurl:
                reviewurl += ("&" if "?" in reviewurl else "?") + "deviceid=" + ds
            self._review_data = {
                "creditkey": str(d.get("creditkey") or ""),
                "reviewurl": reviewurl,
                "deviceid": ds,
                "devicesign": ds,
            }
            # 完整验证数据落本地 kv（供用户在日志/调试里取用），不塞进 error（会被截断）
            try:
                kv_set("xunlei_review_data", json.dumps(self._review_data, ensure_ascii=False))
            except Exception:
                pass
            self._last_err = (
                "【迅雷需短信验证·仅一次】账号密码已正确，但本账号在新设备触发风控。"
                "用手机浏览器打开下面链接完成短信验证，验证成功后把页面上给出的新 creditkey "
                "填入 ck 配置的 xunlei_creditkey 字段，之后即可自动登录：\n"
                + reviewurl
            )
            try:
                kv_set("xunlei_review_url", reviewurl)
            except Exception:
                pass
            log("迅雷需短信验证 完整数据", json.dumps(self._review_data, ensure_ascii=False))
            return ""
        self._last_err = "迅雷 coreLogin 失败：%s" % str(
            d.get("error") or d.get("errorMsg") or d.get("error_description") or d)[:160]
        return ""

    def _signin_token(self, session_id, username):
        """sessionID -> OAuth token（access_token/refresh_token）。"""
        url = "https://xluser-ssl.xunlei.com/v1/auth/signin/token"
        act = self._action_of("POST", url)
        ct = self._refresh_captcha_login(act, username)
        if not ct:
            return {}
        h = self._browser_headers()
        h["x-captcha-token"] = ct
        body = {
            "client_id": _XL_BROWSER_CLIENT_ID,
            "client_secret": _XL_BROWSER_CLIENT_SECRET,
            "provider": _XL_BROWSER_SIGN_PROVIDER,
            "signin_token": session_id,
        }
        d = http(url, method="POST", headers=h, data=body, timeout=15).json({}) or {}
        if d.get("error") or not d.get("access_token"):
            self._last_err = "迅雷 signin 失败：%s" % str(
                d.get("error_description") or d.get("error") or "")[:120]
            return {}
        return d

    def _login_by_password(self):
        """账号密码登录主入口：coreLogin -> signin/token -> 注入 token_resp。"""
        if not (self._user and self._pwd):
            return False
        self._last_err = ""
        sid = self._core_login(self._user, self._pwd)
        if not sid:
            # coreLogin 失败（含 review_panel 风控）：错误信息已在 _last_err，
            # review_panel 时内含一次性短信验证数据与 creditkey 回填指引。
            log("迅雷账号密码登录失败", self._last_err[:200])
            return False
        tok = self._signin_token(sid, self._user)
        if not tok:
            return False
        # 注入登录态：对齐现有 token_resp 结构
        self._token_resp = {
            "access_token": tok.get("access_token") or "",
            "refresh_token": tok.get("refresh_token") or "",
            "token_type": tok.get("token_type") or "Bearer",
            "expires_in": tok.get("expires_in") or 0,
            "expires_ts": int(time.time()),
            "sub": str(tok.get("sub") or tok.get("user_id") or ""),
            "user_id": str(tok.get("user_id") or ""),
        }
        self._guest = False
        self._cfg["deviceid"] = self._device_id
        self._cfg["token_resp"] = self._token_resp
        self._save_config()
        try:
            kv_set("xunlei_live", jdumps(self._token_resp))
        except Exception:
            pass
        log("迅雷账号密码登录成功", self._user[:3] + "***", "token长度",
            len(self._token_resp["access_token"]))
        return True

    # ---------- 扫码登录（OAuth 设备码流程，移植 jar，免验证） ----------
    # 原理：POST /v1/auth/device/code 拿 device_code + 二维码链接 → 用户手机扫码授权
    #       → POST /v1/auth/token (grant_type=device_code) 轮询拿 access_token。
    # 全程不需要账号密码、不需要短信验证。client_id 与脚本现有扫码登录一致。
    _QR_UA = ("ANDROID-com.xunlei.downloadprovider/25.0.6.30 netWorkType/WIFI appid/40 "
              "deviceName/Xiaomi_M2004j7ac deviceModel/M2004J7AC OSVersion/12 "
              "protocolVersion/301 platformVersion/10 sdkVersion/513006 "
              "Oauth2Client/0.9 (Linux 4_14_186-g844fd19c60e0) (JAVA 0)")
    _QR_CLIENT_ID = "XW-G4v1H72tgfJym"        # 申请设备码专用 client_id（jar 实测）
    _QR_TOKEN_CLIENT_ID = "Xp6vsxz_7IYVw2BB"  # 换 token 用（= _XL_CLIENT_ID）
    _QR_GRANT = "urn:ietf:params:oauth:grant-type:device_code"

    def qr_start(self):
        """生成扫码登录设备码，返回 {qr_url, verify_url, expires_in}。device_code 存 kv。"""
        url = "https://xluser-ssl.xunlei.com/v1/auth/device/code"
        h = {"User-Agent": self._QR_UA, "Content-Type": "application/json; charset=utf-8"}
        body = {"client_id": self._QR_CLIENT_ID, "scope": ""}
        try:
            d = http(url, method="POST", headers=h, data=body, timeout=20).json({}) or {}
        except Exception as e:
            self._last_err = "迅雷扫码：获取设备码失败 %s" % str(e)[:100]
            return {}
        dc = d.get("device_code") or ""
        if not dc:
            self._last_err = "迅雷扫码：获取设备码失败 %s" % str(
                d.get("error_description") or d.get("error") or d)[:120]
            return {}
        verify = (d.get("verification_uri_complete") or d.get("verification_url")
                  or "https://i.xunlei.com/center/account/personal/qrcode-login/")
        short = d.get("short_uri_complete") or ""
        try:
            kv_set("xunlei_qr_device_code", dc)
            kv_set("xunlei_qr_ts", str(int(time.time())))
            kv_set("xunlei_qr_url", verify)
            if short:
                kv_set("xunlei_qr_short_url", short)
            try:
                kv_set("xunlei_qr_user_code", d.get("user_code") or "")
            except Exception:
                pass
        except Exception:
            pass
        return {"qr_url": verify, "short_url": short,
                "expires_in": int(d.get("expires_in") or 120),
                "interval": int(d.get("interval") or 2), "user_code": d.get("user_code") or ""}

    def qr_check(self):
        """轮询一次：device_code → token。成功注入登录态返回 True；
        等待授权返回 'pending'；失败返回 False（错误在 _last_err）。"""
        try:
            dc = kv_get("xunlei_qr_device_code", "")
        except Exception:
            dc = ""
        if not dc:
            self._last_err = "迅雷扫码：设备码不存在，请先生成二维码"
            return False
        url = "https://xluser-ssl.xunlei.com/v1/auth/token"
        h = {"User-Agent": self._QR_UA, "Content-Type": "application/json; charset=utf-8"}
        body = {"client_id": self._QR_TOKEN_CLIENT_ID, "device_code": dc,
                "grant_type": self._QR_GRANT}
        try:
            d = http(url, method="POST", headers=h, data=body, timeout=20).json({}) or {}
        except Exception as e:
            self._last_err = "迅雷扫码：换 token 失败 %s" % str(e)[:100]
            return False
        if d.get("access_token"):
            tok = d
            self._token_resp = {
                "access_token": tok.get("access_token") or "",
                "refresh_token": tok.get("refresh_token") or "",
                "token_type": tok.get("token_type") or "Bearer",
                "expires_in": tok.get("expires_in") or 0,
                "expires_ts": int(time.time()),
                "sub": str(tok.get("sub") or tok.get("user_id") or ""),
                "user_id": str(tok.get("user_id") or ""),
            }
            self._guest = False
            self._cfg["token_resp"] = self._token_resp
            self._save_config()
            try:
                kv_set("xunlei_live", jdumps(self._token_resp))
                # 扫码登录成功：把所有二维码相关 kv 一次性清空，并打上"已扫码登录"标记。
                # 关键：只清 device_code 不够——海报生成逻辑发现 device_code 为空会
                # 误判成"还没生成过码"而重新生成一张，导致扫码后框框一直留在首页。
                for _k in ("xunlei_qr_device_code", "xunlei_qr_url",
                           "xunlei_qr_short_url", "xunlei_qr_ts"):
                    kv_set(_k, "")
                kv_set("xunlei_qr_logged", "1")
            except Exception:
                pass
            log("迅雷扫码登录成功", "token长度", len(self._token_resp["access_token"]))
            return True
        if d.get("error") in ("authorization_pending", "slow_down") or int(d.get("error_code") or 0) == 4050:
            return "pending"
        self._last_err = "迅雷扫码：%s" % str(
            d.get("error_description") or d.get("error") or d)[:140]
        return False

    # ---------- token 自动续期（对齐 jar P()，多来源回退） ----------
    def refresh_token(self):
        """自动续期：当前 token 优先；失败时回退到历史续期缓存（xunlei_live），
        解决 ext 旧配置过期后把缓存覆盖、导致"打开即播"失效的问题。
        配置了账号密码时优先用账号密码登录/重新登录。"""
        # 账号密码模式：无有效 token 时直接登录，登录态失效时重新登录
        if self._user and self._pwd:
            t = self._token_resp or {}
            if not t.get("access_token"):
                return self._login_by_password()
            # token 未过期则直接用（提前 1800 秒视为过期）
            exp = int(t.get("expires_end") or 0)
            if exp > 10 ** 12:
                exp //= 1000
            if not exp and t.get("expires_in") and t.get("expires_ts"):
                exp = int(t["expires_ts"]) + int(t["expires_in"])
            if exp and int(time.time()) < exp - 1800:
                return True
            # 已过期：先用 refresh_token(browser client_id) 续，失败则账号密码重新登录
            if self._try_refresh_current(client_id=_XL_BROWSER_CLIENT_ID):
                return True
            return self._login_by_password()
        return self._try_refresh_current()

    def _try_refresh_current(self, client_id=None):
        """原 refresh_token 续期逻辑（从 __init__ 之外的缓存多来源回退）。
        client_id 指定时用该 client_id 续期（账号密码登录签发用 browser 的）。"""
        try:
            now = int(time.time())
            _refresh_cid = client_id or _XL_CLIENT_ID

            def _not_expired(tr):
                exp = int(tr.get("expires_end") or 0)
                if exp > 10 ** 12:
                    exp //= 1000
                if not exp:
                    ei = int(tr.get("expires_in") or 0)
                    issued = int(tr.get("expires_ts") or tr.get("issue_at") or tr.get("timestamp") or 0)
                    if issued > 10 ** 12:
                        issued //= 1000
                    if ei and issued:
                        exp = issued + ei
                # 对齐 jar：提前 1800 秒(30分钟)续期，避免临界过期
                return bool(exp and now < exp - 1800)

            # 候选来源：当前内存 → 独立续期缓存(不会被 ext 覆盖) → 常规配置缓存
            cands = []
            cur = self._token_resp or {}
            if cur.get("refresh_token"):
                cands.append(cur)
            for _key in ("xunlei_live", "xunleiconfig"):
                try:
                    _raw = kv_get(_key, "")
                    if not _raw:
                        continue
                    _obj = jloads(_raw, {}) or {}
                except Exception:
                    continue
                _tr = _obj.get("token_resp") or _obj
                if isinstance(_tr, dict) and _tr.get("refresh_token"):
                    cands.append(_tr)
            seen, uniq = set(), []
            for _tr in cands:
                _rt = _tr.get("refresh_token")
                if _rt in seen:
                    continue
                seen.add(_rt)
                uniq.append(_tr)

            # 1) 任一来源未过期 → 直接采用（无需网络请求）
            for _tr in uniq:
                if _not_expired(_tr):
                    if _tr is not cur:
                        self._token_resp = _tr
                        self._cfg["token_resp"] = _tr
                    return True

            # 2) 全部过期 → 逐个用各自的 refresh_token 续期，直到成功
            last_err = ""
            for _tr in uniq:
                rt = _tr.get("refresh_token") or ""
                if not rt:
                    continue
                body = {"client_id": _refresh_cid, "grant_type": "refresh_token",
                        "refresh_token": rt}
                try:
                    d = http("https://xluser-ssl.xunlei.com/v1/auth/token",
                             method="POST", headers=self._headers(auth=False),
                             data=body, timeout=15).json({}) or {}
                except Exception as _e:
                    last_err = str(_e)[:120]
                    continue
                if d.get("error") or not d.get("access_token"):
                    last_err = str(d.get("error_description") or d.get("error") or "")[:120]
                    continue
                self._token_resp = d
                self._cfg["token_resp"] = d
                # 关键：写独立缓存，滚动保存续期后的新 refresh_token。
                # init() 每次用 ext 覆盖的是 xunleiconfig，这里不受影响，
                # 于是 ext 过期后仍能从 xunlei_live 拿到有效的续期钥匙。
                try:
                    kv_set("xunlei_live", jdumps(d))
                except Exception:
                    pass
                self._save_config()
                log("迅雷 token 自动续期成功")
                return True

            self._last_err = "迅雷：token 与续期缓存均已失效，请用新版 xunlei.txt 重新扫码登录"
            log("迅雷 token 刷新失败", last_err[:120])
            return False
        except Exception as e:
            self._last_err = "迅雷 token 刷新异常：%s" % str(e)[:100]
            return False

    # ---------- captcha 签名（对齐 jar i() + I.a() + C0182a.a()） ----------
    def _sign(self, action):
        ts = str(int(time.time() * 1000))
        # C0182a.a(client_id) 恒等；随后 append version + package + device_id + timestamp
        sb = _XL_CLIENT_ID + _XL_VERSION + _XL_PACKAGE + (self._device_id or "") + ts
        for salt in _XL_SALTS:
            sb = hashlib.md5((sb + salt).encode("utf-8")).hexdigest().lower()
        meta = {
            "captcha_sign": "1." + sb,
            "client_version": _XL_VERSION,
            "package_name": _XL_PACKAGE,
            "timestamp": ts,
            "user_id": str(self._token_resp.get("sub") or ""),
        }
        return {"action": action, "client_id": _XL_CLIENT_ID,
                "device_id": self._device_id or "", "meta": meta}

    # ---------- captcha-token（对齐 jar l(JSONObject)） ----------
    def _captcha(self, action):
        now = int(time.time() * 1000)
        hit = self._caps.get(action)
        if hit and hit[0] > now:
            return hit[1]
        d = http("https://xluser-ssl.xunlei.com/v1/shield/captcha/init",
                 method="POST", headers=self._headers(auth=True),
                 data=self._sign(action), timeout=15).json({}) or {}
        ct = d.get("captcha_token") or ""
        if not ct:
            self._last_err = "迅雷：captcha_token 获取失败 %s" % str(d.get("error_description") or d.get("error") or "")[:80]
            return ""
        ttl = max(0, int(d.get("expires_in") or 300) - 30) * 1000 + now
        self._caps[action] = (ttl, ct)
        return ct

    # ---------- 列目录（对齐 jar G() share/detail） ----------
    def scan_share(self, share_url, max_depth=4):
        sid, pwd = _xl_extract_share(share_url)
        if not sid:
            raise RuntimeError("迅雷：识别不出 share_id（%s）" % str(share_url)[:60])
        # 总是检查 token 有效期（内部未到期会快速返回），修复"有 token 但已过期不刷新"
        self.refresh_token()
        cap = self._captcha("GET:/drive/v1/share/detail")
        if not cap:
            raise RuntimeError(self._last_err or "迅雷：拿不到 captcha_token")
        videos = []
        seen = set()
        # 提取码必须先经 /drive/v1/share 换成加密 pass_code_token 才能用于列目录，
        # 直接传明文会报 "crypto/cipher: input not full blocks"。无密码分享留空即可。
        pct = self._pass_code_token(sid, pwd) if pwd else ""
        pwd_token = urllib.parse.quote(pct or "")

        def _walk(parent_id, page_token, depth):
            if depth > max_depth:
                return
            url = ("https://api-pan.xunlei.com/drive/v1/share/detail?limit=100"
                   "&thumbnail_size=SIZE_LARGE&share_id=%s&parent_id=%s"
                   "&page_token=%s&pass_code_token=%s"
                   % (sid, urllib.parse.quote(parent_id or ""),
                      urllib.parse.quote(page_token or ""), pwd_token))
            d = http(url, headers=self._headers(auth=True, captcha=cap), timeout=20).json({}) or {}
            if d.get("error"):
                self._last_err = "迅雷 share/detail：%s" % str(d.get("error_description") or d.get("error"))[:100]
                log("迅雷 share/detail 失败", self._last_err)
                return
            for it in (d.get("file_list") or d.get("files") or []):
                fid = str(it.get("file_id") or it.get("id") or "")
                name = it.get("name") or it.get("file_name") or ""
                if not fid:
                    continue
                kind = str(it.get("kind") or "")
                is_dir = bool(it.get("is_dir") or it.get("file_type") == "folder"
                              or "folder" in kind.lower())
                if is_dir:
                    _walk(fid, "", depth + 1)
                    continue
                if fid in seen:
                    continue
                seen.add(fid)
                size = it.get("size") or it.get("file_size") or 0
                if is_video(name):
                    videos.append({"file_id": fid, "file_name": name, "size": size,
                                   "share_id": sid, "pass_code": pwd})
            next_pt = d.get("next_page_token") or ""
            if next_pt:
                _walk(parent_id, next_pt, depth)

        _walk("", "", 0)
        videos = sort_video_list(videos)
        return (self._title or "迅雷云盘视频"), videos

    # ---------- 直链（对齐 jar q()->v()->u()->z()） ----------
    def _pass_code_token(self, sid, pwd):
        """s()：share 密码换 pass_code_token。"""
        cap = self._captcha("GET:/drive/v1/share")
        url = ("https://api-pan.xunlei.com/drive/v1/share?limit=100"
               "&thumbnail_size=SIZE_LARGE&share_id=%s&parent_id=&page_token=&pass_code=%s"
               % (urllib.parse.quote(sid), urllib.parse.quote(pwd or "")))
        d = http(url, headers=self._headers(auth=True, captcha=cap), timeout=20).json({}) or {}
        return d.get("pass_code_token") or ""

    def get_direct_url(self, info):
        """py 自算直链：share/restore -> 轮询 tasks -> web_content_link。"""
        fid = info.get("file_id") or info.get("fid") or ""
        sid = info.get("share_id") or info.get("shareId") or ""
        pwd = info.get("pass_code") or info.get("passcode") or ""
        if not fid or not sid:
            return ""
        # 总是检查 token 有效期（内部未到期会快速返回），修复"有 token 但已过期不刷新"
        self.refresh_token()
        # 账号密码模式下登录失败（尤其 review_panel 需短信验证）：直接把登录指引
        # 抛给播放器，避免被后续 restore 失败信息覆盖成"播放地址加载失败"。
        if self._user and self._pwd and not self._access_token():
            raise RuntimeError(self._last_err or "迅雷账号密码登录失败，请检查配置")
        try:
            pct = self._pass_code_token(sid, pwd)
            cap = self._captcha("POST:/drive/v1/share/restore")
            restore = {
                "pass_code_token": pct, "share_id": sid,
                "file_ids": [fid], "parent_id": "", "specify_parent_id": True,
                "params": {"trace_file_ids": fid}, "ancestor_ids": [],
            }
            d = http("https://api-pan.xunlei.com/drive/v1/share/restore",
                     method="POST", headers=self._headers(auth=True, captcha=cap),
                     data=restore, timeout=20).json({}) or {}
            if d.get("error"):
                self._last_err = "迅雷 restore：%s" % str(d.get("error_description") or d.get("error"))[:100]
                return ""
            # 实测：restore 响应直接带 restore_task_id + params.trace_file_ids（原file_id->转存后file_id映射）
            # 例: {"restore_status":"RESTORE_COMPLETE","restore_task_id":"VP7x_...",
            #      "params":{"trace_file_ids":"{\"原fid\":\"新fid\"}"}}
            task_id = str(d.get("restore_task_id") or d.get("task_id")
                          or (d.get("tasks") or [{}])[0].get("task_id") or "")
            real_fid = ""
            try:
                tf = (d.get("params") or {}).get("trace_file_ids")
                if isinstance(tf, str):
                    tf = jloads(tf, {}) or {}
                if isinstance(tf, dict):
                    real_fid = str(tf.get(fid) or "")
                    if not real_fid and tf:
                        real_fid = str(list(tf.values())[0])
            except Exception:
                pass
            # 兜底：restore 没直接给映射时，轮询 tasks 到 COMPLETE 再取 trace_file_ids（对齐 jar u()）
            if not real_fid and task_id:
                for _ in range(50):
                    cap2 = self._captcha("GET:/drive/v1/tasks/" + task_id)
                    t = http("https://api-pan.xunlei.com/drive/v1/tasks/" + task_id,
                             headers=self._headers(auth=True, captcha=cap2), timeout=20).json({}) or {}
                    phase = str(t.get("phase") or "")
                    try:
                        tf2 = (t.get("params") or {}).get("trace_file_ids")
                        if isinstance(tf2, str):
                            tf2 = jloads(tf2, {}) or {}
                        if isinstance(tf2, dict) and tf2:
                            real_fid = str(tf2.get(fid) or list(tf2.values())[0])
                    except Exception:
                        pass
                    if real_fid or phase.upper() == "PHASE_TYPE_COMPLETE":
                        break
                    if "FAIL" in phase.upper() or "ERROR" in phase.upper():
                        break
                    time.sleep(0.2)
            if not real_fid:
                self._last_err = "迅雷：restore 未返回真实文件 id"
                return ""
            # z()/F()：files/{id}?usage=PLAY 拿 web_content_link
            cap3 = self._captcha("GET:/drive/v1/files/" + real_fid)
            f = http("https://api-pan.xunlei.com/drive/v1/files/%s?_magic=2021&usage=PLAY&thumbnail_size=SIZE_LARGE" % real_fid,
                     headers=self._headers(auth=True, captcha=cap3), timeout=20).json({}) or {}
            if f.get("error"):
                return ""
            link = f.get("web_content_link") or ""
            if link:
                self._delete_task(real_fid)   # 删掉转存副本，对齐 jar j()
            return link
        except Exception as e:
            log("迅雷自算直链失败", str(e)[:120])
            return ""

    def _delete_task(self, task_id):
        """对齐 jar j()：取链成功后删掉转存副本，不留痕。"""
        try:
            cap = self._captcha("POST:/drive/v1/files:batchDelete")
            http("https://api-pan.xunlei.com/drive/v1/files:batchDelete",
                 method="POST", headers=self._headers(auth=True, captcha=cap),
                 data={"ids": [task_id]}, timeout=12)
        except Exception:
            pass

    def _apk_proxy_url(self, info):
        """回退路：借 APK 内置 jar 的 do=pan 代理接口出直链（OK影视/臻品有 jar 时可用）。"""
        try:
            proxy_base = _apk_proxy_base()
            if not proxy_base:
                return ""
            fid = info.get("file_id") or info.get("fid") or ""
            sid = info.get("share_id") or info.get("shareId") or ""
            kwargs = {"do": "pan", "site": "xunlei", "fid": fid, "share_id": sid,
                      "pass_code": info.get("pass_code") or ""}
            return proxy_base + "?" + urllib.parse.urlencode(kwargs)
        except Exception:
            return ""

    def play_from_info(self, info):
        if isinstance(info, str):
            info = jloads(info, {}) or {}
        info = info or {}
        self._title = info.get("vod_name") or ""
        # 无登录态：OK影视(FongMi)播放环节无法用 WebView 弹网页（parse:1 会被当
        # 视频流解析→"播放地址解析失败"）。二维码已放进分类/首页置顶海报，这里只给明确指引。
        if not self._access_token():
            # ★ 关键修复：扫码成功后 token 写进了 kv（xunleiconfig/xunlei_live），
            # 但 OK影视新进程里 self._token_resp 仍是空的 → 播放就被误判成"未登录"
            # 而报错。这里先从 kv 恢复登录态（有未过期 token 时直接采用，无需联网）。
            try:
                if (kv_get("xunlei_live", "") or kv_get("xunleiconfig", "")):
                    self.refresh_token()
            except Exception:
                pass
        if not self._access_token():
            # 兜底：再尝试一次扫码轮询（用户可能刚扫完码，device_code 还在）
            try:
                if self.qr_check() is True:
                    pass  # 登录成功，继续往下解析播放
                else:
                    return jdumps({"parse": 0, "url": "",
                                   "error": "迅雷需扫码登录：请在分类/首页第一张【扫码登录迅雷】海报上截图，"
                                            "手机迅雷App扫一扫→相册识别→点确认授权，等几秒再点本集播放。"
                                            "（若海报已消失却仍提示登录，说明登录态过期，清除插件缓存后会重新出现二维码）"})
            except Exception:
                return jdumps({"parse": 0, "url": "",
                               "error": "迅雷需扫码登录：截图分类/首页第一张二维码海报→迅雷App相册识别→点确认授权后再点播放"})
        # 双路：py 自算直链优先，失败回退 APK 代理接口
        url = self.get_direct_url(info)
        kind = "py自算"
        if not url:
            url = self._apk_proxy_url(info)
            kind = "APK代理回退"
        if not url:
            raise RuntimeError(self._last_err or "迅雷：直链解析失败（自算与代理均未取到）")
        h = self._headers(auth=False)
        if not _should_direct(url, info):
            def _xl_refresh(_info=dict(info)):
                try:
                    u = self.get_direct_url(_info)
                    return (u, self._headers(auth=False)) if u else ("", {})
                except Exception:
                    return ("", {})
            play_url = build_mt_url(url, h, info.get("thread") or 10,
                                    info.get("chunk") or 1024, refresh=_xl_refresh)
            hdr = jdumps(h) if play_url.startswith(_GO_BASE) else h
        else:
            play_url = url
            hdr = h
        log("迅雷直链", kind, play_url[:100])
        return jdumps({"parse": 0, "url": play_url,
                       "format": "application/octet-stream", "header": hdr})


_XL = None


def xunlei_get(config=None):
    global _XL
    if _XL is None:
        _XL = Thunder(config)
    elif config:
        _XL._load_config(config)
    return _XL


def xunlei_detail_from_links(links):
    x = xunlei_get()
    if isinstance(links, str):
        links = [links]
    play_from, play_url = [], []
    name, content = "", ""
    for i, link in enumerate(links):
        try:
            title, videos = _scan_cached("x|" + link, lambda: x.scan_share(link))
        except Exception as e:
            log("迅雷链接失败", str(link)[:60], str(e)[:120])
            continue
        if not videos:
            continue
        if not name:
            name = title or "迅雷云盘视频"
        content += str(link) + "\n"
        vids = dedup_videos(videos)
        urls = []
        for v in vids:
            obj = {"pan": "xunlei", "file_id": v["file_id"],
                   "share_id": v["share_id"], "pass_code": v.get("pass_code") or "",
                   "vod_name": v["file_name"]}
            urls.append("%s$%s" % (fmt_video_name(v["file_name"], v.get("size")), jdumps(obj)))
        if urls:
            play_from.append("%s-无限" % ("迅雷#%d" % (i + 1) if len(links) > 1 else "迅雷"))
            play_url.append("#".join(urls))
    if not play_from:
        raise RuntimeError("迅雷：没解析出可播放的视频")
    return {"vod_name": name or "迅雷云盘视频",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
            "vod_content": content}



# =====================================================================
# 6v电影（www.xb6v.com · 帝国CMS）站点解析层
# 说明：上方 1-4762 行为多多4k网盘驱动层（夸克/UC/百度/迅雷 + 多线程代理），
#       原样保留、完全复用；本层只负责站点对接：
#       五大分类 → 帝国CMS栏目 / 列表卡片解析 / 详情网盘链接抓取 / 播放线路拼装。
# =====================================================================
TAG = "6v网盘"
DEFAULT_SITES = ["https://www.xb6v.com"]
_SD_UA = ("Mozilla/5.0 (Linux; Android 12; Mi 10) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/120.0.0.0 Mobile Safari/537.36")

# 四大类 → 帝国CMS 栏目路径（短剧栏目无资源，已从分类与搜索中移除）
# 电影聚合8个子栏目；剧集聚合电视剧子类；综艺/动漫各自独立。
_CAT_GROUPS = {
    "1": ["xijupian", "dongzuopian", "aiqingpian", "kehuanpian",
          "kongbupian", "juqingpian", "zhanzhengpian", "jilupian"],
    "2": ["dianshiju/guoju", "dianshiju/rihanju", "dianshiju/oumeiju"],
    "3": ["ZongYi"],
    "4": ["donghuapian"],
}
_CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
]
_ORDER = ["quark", "baidu", "uc", "xunlei"]
_ST = {"sites": list(DEFAULT_SITES), "ok": "", "inited": False}


def init(ext=None):
    """站点域名 + 网盘登录态注入。网盘 CK 逻辑与多多网盘完全一致（共享 网盘ck.json）。"""
    ext = ext or {}
    try:
        raw = read_site_value(ext.get("site") or ext.get("base") or ext.get("domain")
                              or ext.get("sd_site") or "")
        sites = [s.strip().rstrip("/") for s in re.split(r"[\s,，;；]+", str(raw or "")) if s.strip()]
        if sites:
            _ST["sites"] = sites
        _ST["ok"] = ""
        _ST["inited"] = True

        ck_map = {}
        # 自动读取扫码插件写入的 网盘ck.json（py目录→/sdcard→根目录，后者优先级最高）
        for _ckp in (os.path.join(_BASE_DIR, "网盘ck.json"), "/sdcard/网盘ck.json",
                     "/storage/emulated/0/网盘ck.json"):
            try:
                if os.path.isfile(_ckp):
                    with open(_ckp, encoding="utf-8") as _ckf:
                        _ckd = json.load(_ckf) or {}
                    if isinstance(_ckd, dict):
                        ck_map.update(_ckd)
                        log(TAG, "网盘授权CK自动加载", _ckp, list(_ckd.keys()))
            except Exception:
                pass
        ck_file = (ext.get("ck_file") or ext.get("ckjson") or ext.get("ck")
                   or ext.get("cookie_file") or "")
        if ck_file:
            txt = read_ext_value(ck_file)
            if txt and txt.lstrip().startswith("{"):
                parsed = jloads(txt, None)
                if isinstance(parsed, dict):
                    ck_map.update(parsed)
                    log(TAG, "CK文件读取成功", list(parsed.keys()))
        qck = ck_map.get("quarkck") or ck_map.get("quark") or read_ext_value(ext.get("quarkck") or ext.get("quarkcookie"))
        uck = ck_map.get("ucck") or ck_map.get("uc") or read_ext_value(ext.get("ucck") or ext.get("uccookie"))
        bck = ck_map.get("baiduck") or ck_map.get("baidu") or read_ext_value(ext.get("baiduck") or ext.get("baiducookie"))
        buid = (ck_map.get("userId") or ck_map.get("userid") or ck_map.get("baidu_userid")
                or ck_map.get("baidu_uk") or read_ext_value(ext.get("userId") or ext.get("baidu_uk") or ""))
        if qck:
            quark_get().set_cookie(qck)
        if uck:
            uc_get().set_cookie(uck)
        if bck:
            baidu_get().set_cookie(bck)
        if buid:
            kv_set("baidu_userid", str(buid).strip())
        xcfg = (ck_map.get("xunleick") or ck_map.get("xunleiconfig") or ck_map.get("xunlei")
                or read_ext_value(ext.get("xunleick") or ext.get("xunleiconfig") or ""))
        xuser = str(ck_map.get("xunlei_user") or "").strip()
        xpass = str(ck_map.get("xunlei_password") or "").strip()
        if isinstance(xcfg, dict):
            xuser = xuser or str(xcfg.get("username") or "").strip()
            xpass = xpass or str(xcfg.get("password") or "").strip()
        if xcfg or (xuser and xpass):
            try:
                obj = xcfg if isinstance(xcfg, dict) else (jloads(read_ext_value(xcfg), {}) or {})
                if not isinstance(obj, dict):
                    obj = {}
                if xuser:
                    obj["username"] = xuser
                if xpass:
                    obj["password"] = xpass
                xunlei_get(obj if obj else xcfg)
                try:
                    xunlei_get()._save_config()
                except Exception:
                    pass
            except Exception as e:
                log(TAG, "迅雷配置注入失败", e)
        log(TAG, "init ok 站点:%s 夸克:%s UC:%s 百度:%s 迅雷:%s"
            % (_ST["sites"][0], bool(qck), "免登录" if not uck else "已配置",
               bool(bck), "已配置" if (xcfg or (xuser and xpass)) else "未配置"))
    except Exception as e:
        log(TAG, "init fail", e)


# ------------------------------------------------------------------ 请求
def _headers(base, extra=None):
    h = {"User-Agent": _SD_UA,
         "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
         "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
         "Referer": base + "/"}
    if extra:
        h.update(extra)
    return h


def _get_from(base, path, extra=None):
    """从指定站点取页面，不做站点切换。"""
    if not _ST["inited"]:
        init({})
    url = path if path.startswith("http") else base + path
    r = http(url, headers=_headers(base, extra), timeout=18, retry=1)
    return (r.content or ""), base


def _get(path, extra=None):
    """按站点列表依次取，第一个返回真页面的就用它。"""
    if not _ST["inited"]:
        init({})
    sites = list(_ST["sites"])
    ok = _ST["ok"]
    order = ([ok] if ok in sites else []) + [s for s in sites if s != ok]
    last = "无可用域名"
    for base in order:
        url = path if path.startswith("http") else base + path
        r = http(url, headers=_headers(base, extra), timeout=18, retry=1)
        body = r.content or ""
        low = body.lower()
        if getattr(r, "code", 0) == 200 and len(body) > 200 and ("<html" in low or "<!doctype" in low):
            if ok != base:
                _ST["ok"] = base
                log(TAG, "改用站点", base)
            return body, base
        last = "%s HTTP%s / %d字节" % (base, getattr(r, "code", 0), len(body))
        log(TAG, "站点不可用", last)
    raise RuntimeError("6v站点连不上（%s）" % last)


# ------------------------------------------------------------------ 小工具
def _attr(tag, name):
    if not tag:
        return ""
    m = re.search(r'(?:\s|^)' + name + r'\s*=\s*"([^"]*)"', tag, re.I)
    if m:
        return m.group(1)
    m = re.search(r"(?:\s|^)" + name + r"\s*=\s*'([^']*)'", tag, re.I)
    return m.group(1) if m else ""


def _clean(txt):
    if not txt:
        return ""
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = (txt.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
              .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
              .replace("&middot;", "·"))
    return re.sub(r"\s+", " ", txt).strip()


def _fix_pic(pic, base):
    if not pic:
        return ""
    if pic.startswith("//"):
        return "https:" + pic
    if pic.startswith("/"):
        return base + pic
    return pic


def _page_path(cat, pg):
    """帝国CMS栏目分页：第1页 /栏目/ ，第N页 /栏目/index_N.html"""
    pg = int(pg or 1)
    p = "/" + str(cat).strip("/")
    if pg <= 1:
        return p + "/"
    return p + "/index_%d.html" % pg


def _tail_page(html, cur):
    """从列表页解析尾页页码，取不到则返回 cur+1。"""
    for pat in (r'href="[^"]*index_(\d+)\.html"[^>]*>\s*尾页',
                r'尾页[^>]*>\s*</?a>?\s*[^<]*index_(\d+)',
                r'index_(\d+)\.html"[^>]*class="[^"]*next'):
        m = re.search(pat, html)
        if m:
            try:
                return max(cur, int(m.group(1)))
            except Exception:
                pass
    nums = [int(x) for x in re.findall(r'index_(\d+)\.html', html)]
    return max([cur + 1] + nums)


# ------------------------------------------------------------------ 列表解析
def _parse_items(html, base):
    """解析帝国CMS <li class="post box row ..."> 列表卡片。"""
    out = []
    parts = re.split(r'(?=<li[^>]*class="[^"]*\bpost\b)', html)
    for c in parts[1:]:
        c = c[:6000]
        a = re.search(r'<a[^>]*href="([^"]*/(\d+)\.html)"[^>]*class="[^"]*zoom[^"]*"[^>]*>', c)
        if not a:
            a = re.search(r'<a[^>]*href="([^"]*/(\d+)\.html)"', c)
        if not a:
            continue
        href, num = a.group(1), a.group(2)
        title = _attr(a.group(0), "title")
        if not title:
            h2 = re.search(r'<h2[^>]*>\s*<a[^>]*>(.*?)</a>', c, re.S)
            if h2:
                title = _clean(h2.group(1))
        img = re.search(r"<img[^>]*>", c)
        pic = ""
        if img:
            pic = (_attr(img.group(0), "data-src") or _attr(img.group(0), "data-original")
                   or _attr(img.group(0), "src"))
        if not title and img:
            title = _attr(img.group(0), "alt")
        # 栏目路径 → 用于详情精准定位
        cat = ""
        mm = re.match(r'^https?://[^/]+(/.*/)\d+\.html', href)
        if mm:
            cat = mm.group(1).strip("/")
        else:
            mm = re.match(r'^(/.*/)\d+\.html', href)
            if mm:
                cat = mm.group(1).strip("/")
        rem = ""
        m3 = re.search(r'class="[^"]*entry_post[^"]*"[^>]*>(.*?)</p>', c, re.S)
        if m3:
            rem = _clean(m3.group(1))[:40]
        name = _clean(title)
        if not name or not num:
            continue
        vid = (cat + "|" + num) if cat else num
        out.append({"vod_id": vid, "vod_name": name,
                    "vod_pic": _fix_pic(pic, base), "vod_remarks": rem})
    return out


# ------------------------------------------------------------------ 网盘链接提取（通用，与多多一致）
_HOSTS = r"(?:pan\.quark\.cn|drive\.uc\.cn|pan\.baidu\.com|pan\.xunlei\.com|mobile\.xunlei\.com|yun\.xunlei\.com)"
_LINK_RE = re.compile(r"(?:https?://)?(?:" + _HOSTS + r")/s/[A-Za-z0-9][^\s<>\"'\\|,，。、]*", re.I)
_PWD_RE = re.compile(r"(?:提取码|访问码|提取密码|密码|口令|pwd|password|code)\s*[:：=]?\s*([A-Za-z0-9]{4,6})", re.I)


def _norm_link(url, pwd):
    u = url.strip().strip("\"'<>()（）【】[]，,。;；")
    if not u.lower().startswith("http"):
        u = "https://" + u
    u = u.replace("&amp;", "&").rstrip("#")
    low = u.lower()
    if pwd:
        if ("pan.quark.cn" in low or "drive.uc.cn" in low or "pan.baidu.com" in low
                or "xunlei.com" in low) and "pwd=" not in low:
            u += ("&" if "?" in u else "?") + "pwd=" + pwd
    return u


def _extract_links(html):
    found = []
    seen = set()

    def add(raw, tail):
        u = (raw or "").strip()
        if not u:
            return
        key = u.split("?")[0].lower()
        if key in seen:
            return
        m = _PWD_RE.search(tail or "")
        pwd = m.group(1) if m else ""
        uu = _norm_link(u, pwd)
        k2 = uu.split("?")[0].lower()
        if k2 in seen:
            return
        seen.add(key)
        seen.add(k2)
        found.append(uu)

    for m in re.finditer(r'(?:href|data-url|data-href|data-clipboard-text|data-clipboard)\s*=\s*"([^"]{10,400})"', html, re.I):
        add(m.group(1), html[m.end():m.end() + 300])
    for m in re.finditer(r"(?:href|data-url|data-href|data-clipboard-text)\s*=\s*'([^']{10,400})'", html, re.I):
        add(m.group(1), html[m.end():m.end() + 300])
    for m in _LINK_RE.finditer(html):
        add(m.group(0), html[m.end():m.end() + 300])
    return found


def _pick(links):
    out = {}
    for l in links:
        try:
            if is_quark_link(l):
                out.setdefault("quark", []).append(l)
            elif is_uc_link(l):
                out.setdefault("uc", []).append(l)
            elif is_baidu_link(l):
                out.setdefault("baidu", []).append(l)
            elif is_xunlei_link(l):
                out.setdefault("xunlei", []).append(l)
        except Exception:
            continue
    return out


# ------------------------------------------------------------------ 详情解析
def _parse_detail(html, vid, base):
    vod = {"vod_id": str(vid), "vod_name": "", "vod_pic": "", "vod_year": "",
           "vod_area": "", "vod_remarks": "网盘", "vod_content": ""}
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    if m:
        t = _clean(m.group(1))
        vod["vod_name"] = re.split(r"[-–—]", t)[0].strip()
    i = html.find("post_content")
    seg = html[i:i + 20000] if i >= 0 else html
    img = re.search(r"<img[^>]*>", seg)
    if img:
        pic = (_attr(img.group(0), "src") or _attr(img.group(0), "data-src")
               or _attr(img.group(0), "data-original"))
        vod["vod_pic"] = _fix_pic(pic, base)
    txt = _clean(re.sub(r"<[^>]+>", " ", seg))
    m = re.search(r"年\s*代\s*(\d{4})", txt)
    if m:
        vod["vod_year"] = m.group(1)
    m = re.search(r"产\s*地\s*([^\s◉]{1,10})", txt)
    if m:
        vod["vod_area"] = m.group(1)
    m = re.search(r"(?:简\s*介|剧情简介)\s*(.{20,600}?)(?:网盘|下载|迅雷|夸克|百度|$)", txt)
    vod["vod_content"] = _clean(m.group(1)) if m else txt[:400]
    vod["_links"] = _extract_links(html)
    return vod


# ------------------------------------------------------------------ 对外接口
def homeVod():
    try:
        html, base = _get("/")
        ls = _parse_items(html, base)[:24]
    except Exception as e:
        log(TAG, "homeVod fail", e)
        ls = []
    return {"list": ls}


def home(filter=False):
    try:
        ls = homeVod().get("list") or []
    except Exception:
        ls = []
    return jdumps({"class": _CLASSES, "filters": {}, "list": ls})


def category(tid="1", pg="1", filter=False, extend=None):
    """五大类：并发抓该类的所有子栏目同页码并合并（聚合分类）。"""
    try:
        pg = max(1, int(pg or 1))
        tid = str(tid or "1")
        cats = _CAT_GROUPS.get(tid) or _CAT_GROUPS["1"]
        results = [[] for _ in cats]
        pages = [pg for _ in cats]

        def _one(idx, c):
            try:
                h, b = _get(_page_path(c, pg))
                results[idx] = _parse_items(h, b)
                pages[idx] = _tail_page(h, pg)
            except Exception as e:
                log(TAG, "cat fail", c, str(e)[:80])

        try:
            from concurrent.futures import ThreadPoolExecutor as _TPE
            with _TPE(max_workers=6) as ex:
                list(ex.map(lambda p: _one(p[0], p[1]), enumerate(cats)))
        except Exception:
            for idx, c in enumerate(cats):
                _one(idx, c)
        out = []
        seen = set()
        for part in results:
            for v in part:
                k = v["vod_id"]
                if k in seen:
                    continue
                seen.add(k)
                out.append(v)
        pc = max(pages) if pages else pg
        return jdumps({"page": pg, "pagecount": max(pc, pg), "limit": len(out),
                       "total": len(out), "list": out})
    except Exception as e:
        log(TAG, "category fail", e)
        return jdumps({"page": 1, "pagecount": 1, "limit": 0, "total": 0,
                       "list": [], "msg": str(e)[:160]})


def search(wd="", quick=False, pg="1"):
    """站内搜索被禁用：本地并发遍历各栏目前2页按标题匹配兜底。"""
    try:
        if not wd:
            return jdumps({"list": []})
        word = str(wd)
        if "%" in word:
            try:
                dec = urllib.parse.unquote(word)
                if dec and dec != word:
                    word = dec
            except Exception:
                pass
        key = word.strip().lower()
        allcats = []
        for cs in _CAT_GROUPS.values():
            for c in cs:
                if c not in allcats:
                    allcats.append(c)
        results = [[] for _ in allcats]

        def _one(idx, c):
            got = []
            for p in range(1, 3):
                try:
                    h, b = _get(_page_path(c, p))
                    for it in _parse_items(h, b):
                        if key in (it.get("vod_name") or "").lower():
                            got.append(it)
                except Exception:
                    break
            results[idx] = got

        try:
            from concurrent.futures import ThreadPoolExecutor as _TPE
            with _TPE(max_workers=8) as ex:
                list(ex.map(lambda p: _one(p[0], p[1]), enumerate(allcats)))
        except Exception:
            for idx, c in enumerate(allcats):
                _one(idx, c)
        out = []
        seen = set()
        for part in results:
            for v in part:
                k = v["vod_id"]
                if k in seen:
                    continue
                seen.add(k)
                out.append(v)
        return jdumps({"page": 1, "pagecount": 1, "limit": len(out),
                       "total": len(out), "list": out[:60]})
    except Exception as e:
        log(TAG, "search fail", e)
        return jdumps({"list": [], "msg": str(e)[:160]})


def detail(id=None, *a, **kw):
    raw = id
    if raw is None and a:
        raw = a[0]
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    if isinstance(raw, dict):
        raw = raw.get("vod_id") or raw.get("id") or ""
    raw = str(raw or "").strip()
    if not raw:
        return jdumps({"list": [{"vod_id": "", "vod_name": "参数错误",
                                 "vod_content": "详情 id 为空，请回上一页重新点一次。"}]})
    # 解析 vod_id："栏目|数字" 精准定位；纯数字则遍历栏目兜底
    if "|" in raw:
        cat, num = raw.split("|", 1)
        paths = ["/" + cat.strip("/") + "/"]
    elif raw.isdigit():
        num = raw
        paths = []
        for cs in _CAT_GROUPS.values():
            for c in cs:
                p = "/" + c.strip("/") + "/"
                if p not in paths:
                    paths.append(p)
    else:
        m = re.search(r"(\d+)\.html", raw)
        num = m.group(1) if m else ""
        m = re.match(r"^https?://[^/]+(/.*/)\d+\.html", raw)
        paths = ["/" + m.group(1).strip("/") + "/"] if m else []
    if not num:
        return jdumps({"list": [{"vod_id": raw, "vod_name": "参数错误",
                                 "vod_content": "无法解析详情 id。"}]})
    html = base = ""
    for p in paths:
        try:
            h, b = _get(p + num + ".html")
        except Exception:
            continue
        low = h.lower()
        if ("pan.quark.cn" in low or "pan.baidu.com" in low or "pan.xunlei.com" in low
                or "drive.uc.cn" in low or "post_content" in h):
            html, base = h, b
            break
        if not html:
            html, base = h, b
    if not html:
        return jdumps({"list": [{"vod_id": raw, "vod_name": "6v打不开",
                                 "vod_content": "站点连不上或详情页不存在。"}]})
    vod = _parse_detail(html, raw, base)
    links = vod.pop("_links", [])
    if not links:
        vod["vod_content"] = (vod.get("vod_content", "") +
                              "\n\n这个详情页没抓到网盘分享链接（夸克/百度/迅雷/UC）。").strip()
        return jdumps({"list": [vod]})
    groups = _pick(links)
    froms, urls = [], []
    for key in _ORDER:
        fits = groups.get(key) or []
        if not fits:
            continue
        try:
            if key == "quark":
                r = quark_detail_from_links(fits)
            elif key == "uc":
                r = uc_detail_from_links(fits)
            elif key == "xunlei":
                r = xunlei_detail_from_links(fits)
            else:
                r = baidu_detail_from_links(fits)
        except Exception as e:
            log(TAG, key, "解析失败", str(e)[:120])
            continue
        if r.get("vod_play_from"):
            froms.append(r["vod_play_from"])
            urls.append(r["vod_play_url"])
            if not vod.get("vod_name"):
                vod["vod_name"] = r.get("vod_name") or ""
    if not froms:
        vod["vod_name"] = vod.get("vod_name") or "解析失败"
        vod["vod_content"] = (vod.get("vod_content", "") +
                              "\n\n抓到 %d 条网盘链接，但没解析出视频（链接失效/需提取码/未填对应网盘Cookie）。"
                              % len(links)).strip()
        return jdumps({"list": [vod]})
    vod["vod_play_from"] = "$$$".join(froms)
    vod["vod_play_url"] = "$$$".join(urls)
    vod["vod_name"] = vod.get("vod_name") or "网盘视频"
    return jdumps({"list": [vod]})


# ------------------------------------------------------------------ 播放（复用多多网盘驱动）
def _play_impl(flag=None, id=None, vipFlags=None, *a, **kw):
    if id is None and a:
        id = a[0]
    info = jloads(id, None) if isinstance(id, str) else (id or {})
    if not isinstance(info, dict):
        return jdumps({"parse": 0, "url": "", "error": "无效的播放参数"})
    pan = info.get("pan") or ""
    try:
        if pan == "quark":
            return quark_get().play_from_info(info)
        if pan == "uc":
            return uc_get().play_from_info(info)
        if pan == "baidu":
            return baidu_get().play_from_info(info)
        if pan == "xunlei":
            return xunlei_get().play_from_info(info)
        if info.get("share_fid_token"):
            return quark_get().play_from_info(info)
        if info.get("stoken"):
            return uc_get().play_from_info(info)
        if info.get("shareId"):
            return baidu_get().play_from_info(info)
    except Exception as e:
        log(TAG, "play fail", str(e)[:160])
        lim = 1400 if any(k in str(e) for k in ("xlcaptcha", "creditkey", "verif")) else 200
        return jdumps({"parse": 0, "url": "", "error": str(e)[:lim]})
    return jdumps({"parse": 0, "url": "", "error": "不认识的播放参数"})


def play(flag=None, id=None, vipFlags=None, *a, **kw):
    _r = _play_impl(flag, id, vipFlags, *a, **kw)
    try:
        if isinstance(_r, str):
            if _RAR5_SENTINEL in _r:
                return jdumps({"parse": 0, "url": "", "error": _RAR5_TIP})
            return _r
        if isinstance(_r, dict):
            if _RAR5_SENTINEL in str(_r.get("url") or ""):
                return {"parse": 0, "url": "", "error": _RAR5_TIP}
            _emb = _r.get("_emb")
            if isinstance(_emb, dict) and _RAR5_SENTINEL in str(_emb.get("url") or ""):
                return {"parse": 0, "url": "", "error": _RAR5_TIP}
        return _r
    except Exception:
        return _r


def proxy(params=None):
    return mt_proxy_handle(params)


def _jd(x):
    """内部函数返回 JSON 字符串 -> dict；已是 dict 则原样。"""
    if isinstance(x, dict):
        return x
    if isinstance(x, str):
        try:
            return jloads(x, {})
        except Exception:
            return {}
    return {}

# =====================================================================
# OK影视 标准 Spider 外壳（模板3.py 结构）
# 继承 base.spider.Spider；所有方法返回 dict；驱动逻辑全部复用上面的静态函数。
# =====================================================================
class Spider(_BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._ext = {}

    def getName(self):
        return "6v网盘"

    def init(self, extend=""):
        """extend 可能是 dict / JSON 字符串 / 配置文件路径，全部兼容。"""
        try:
            super(Spider, self).init(extend)
        except Exception:
            pass
        ext = {}
        try:
            if isinstance(extend, dict):
                ext = extend
            elif isinstance(extend, str) and extend.strip():
                s = extend.strip()
                if s.startswith("{"):
                    ext = jloads(s, {}) or {}
                elif s.startswith(("http://", "https://", "./", "../", "/")) or s.endswith((".json", ".txt")):
                    ext = jloads(read_ext_value(s), {}) or {}
        except Exception:
            ext = {}
        self._ext = ext if isinstance(ext, dict) else {}
        # [跨壳兼容] proxy_mode: auto(默认)/app/local
        try:
            _set_proxy_mode(self._ext.get("proxy_mode") or self._ext.get("pan_proxy"))
        except Exception:
            pass
        # 多线程代理配置（对齐 jar 的 quarkThread / chunksize）
        try:
            e = self._ext
            mt_config(thread=e.get("mt_thread") or e.get("thread"),
                      chunk=e.get("mt_chunk") or e.get("chunk") or e.get("chunksize"),
                      timeout=e.get("mt_timeout"),
                      max_block=e.get("mt_max_block") or e.get("max_block"),
                      direct=e.get("mt_direct") or e.get("direct"),
                      no_infinite=e.get("no_infinite") or e.get("mt_no_infinite"),
                      stream=e.get("mt_stream") or e.get("stream"))
            # [夸克线程] ext.quark_thread 自定义夸克线程(默认16不变)，兼容 quarkThread
            _set_quark_thread(e.get("quark_thread") or e.get("quarkThread"))
        except Exception:
            pass
        try:
            init(self._ext)
        except Exception:
            pass
        return self

    def fetch(self, url, timeout=10):
        """通用 GET 请求（模板风格），复用公共底座的连接池会话。"""
        return http(url, timeout=timeout)

    def homeContent(self, filter):
        return _jd(home(filter))

    def homeVideoContent(self):
        return homeVod()

    def categoryContent(self, tid, pg, filter, extend):
        return _jd(category(tid, pg, filter, extend))

    def searchContent(self, key, quick, pg="1"):
        return _jd(search(key, quick, pg))

    def detailContent(self, ids):
        return _jd(detail(ids[0] if isinstance(ids, (list, tuple)) and ids else ids))

    def playerContent(self, flag, id, vipFlags):
        return _jd(play(flag, id, vipFlags))

    def localProxy(self, params=None):
        """多线程本地代理入口（猫影视/OK影视/影视通用）。"""
        return proxy(params)

    def proxy(self, params=None):
        """部分内核用 proxy 方法名调用本地代理。"""
        return proxy(params)

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass
