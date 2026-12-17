# -*- coding: utf-8 -*-
# 新云帧享（js.trgfd.cn）· TVBox / OK影视(FongMi) Python 站源 · T4
# 接口：首页 GET /cache/channel/首页.json；分类 GET /cache/zhaopian/{频道}/{类型}/{地区}/{年份}/{排序}/{页码}.json
# （少儿多两段 全部/全部）；搜索 GET /vc/api/search/{词}/{页}.json；详情 GET /cache/videos/{id//1000}/{id}.json
# 播放 GET /vc/api/video/playurl（header vuk = md5(sid + '8' + VUK_KEY)，四组 t/y/isjiid 逐组试）
# 响应体 AES-256-GCM（Base64 → 前 12 字节 IV、末 16 字节 tag，数据段 = AES-CTR，计数 IV||2 起）
# 设备链：POST /vc/api/device/isnew 注册（必须 POST）→ 直链；10306 时补跑广告回调 / 换设备
# 修版对照原稿 _____2_ssl5.py：py2/py3 双兼容（原稿顶层 import urllib.parse 等致 Jython 加载即死）、
# 中文一律 u""、纯 Python AES 走 bytearray（原稿 bytes/list 下标在 py2 恒 TypeError，解密恒空）、
# os.urandom().hex() 与 Thread(daemon=True) 改兼容写法、homeContent 补 list、失败回 parse=1
import base64
import binascii
import hashlib
import json
import os
import re
import ssl
import threading
import time
import urllib

try:
    import urllib.request as _urlreq
    import urllib.parse as _urlparse
    import urllib.error as _urlerr
    from urllib.parse import quote as _quote
    _PY3 = True
except ImportError:
    import urllib2 as _urlreq
    import urlparse as _urlparse
    import urllib2 as _urlerr
    from urllib import quote as _quote
    _PY3 = False

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

try:
    from Crypto.Cipher import AES as _CryptoAES
except Exception:
    _CryptoAES = None

try:
    from cryptography.hazmat.primitives.ciphers import Cipher as _CfCipher
except Exception:
    _CfCipher = None

try:
    from html import unescape as _html_unescape
except Exception:
    try:
        from HTMLParser import HTMLParser as _HP
        _html_unescape = _HP().unescape
    except Exception:
        _html_unescape = None

try:
    _STR = basestring
    _UNI = unicode
except NameError:
    _STR = str
    _UNI = str


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8")
        except Exception:
            return s.decode("utf-8", "ignore")
    try:
        return _UNI(s)
    except Exception:
        return u""


def _hb(s):
    t = _txt(s)
    return t if _PY3 else t.encode("utf-8")


def _hexb(b):
    try:
        return _txt(binascii.hexlify(b))
    except Exception:
        return u""


def _spawn_thread(fn):
    try:
        t = threading.Thread(target=fn)
        try:
            t.setDaemon(True)
        except Exception:
            pass
        t.start()
        return True
    except Exception:
        return False


def _page_no(pg):
    try:
        s = _txt(pg if pg is not None else u"1").strip().split(".")[0]
        n = int(s) if s.isdigit() else 1
    except Exception:
        n = 1
    return n if n > 0 else 1


HOST = u"https://js.trgfd.cn"
BRAND = u"新云帧享"
PKG = u"com.baiyunvideo.app"
VER = u"3.4.0"
CHANNEL = u"fenxiang"
MODEL = u"Redmi Note 12"
VUK_KEY = u"uiju6talkolp98lll7VH7yuDxih7ujh"
VUK_MIDDLE = u"8"

DATA_KEYS = [
    u"JPT5fjptd0qi1TZZxu53cA7XI2TvQkol",
    u"qvn1u7FCfu8uao9oi80i8uVHVS8Dxih7",
    u"8uiju6talkolp98lll7VH7yuDxih7ujh",
]

UA = u"okhttp/4.12.0"
BASE_HEADERS = {u"User-Agent": UA, u"Accept": u"application/json, text/plain, */*"}
JSON_HEADERS = {
    u"User-Agent": UA,
    u"Accept": u"application/json, text/plain, */*",
    u"Content-Type": u"application/json; charset=utf-8",
}
PLAY_HEADERS = {u"User-Agent": UA, u"Referer": HOST + u"/"}

TIMEOUT = 9
PAGE_SIZE = 21

HOME_TTL = 90
LIST_TTL = 120
DETAIL_TTL = 300
PL_TTL = 1500

CLASSES = [(u"剧集", u"剧集"), (u"电影", u"电影"), (u"综艺", u"综艺"),
           (u"动漫", u"动漫"), (u"少儿", u"少儿"), (u"纪录片", u"纪录片")]

FILTER_RAW = {
    u"剧集": {
        u"cls": u"全部,爱情,古装,战争,喜剧,家庭,犯罪,武侠,冒险,动作,恐怖,悬疑,奇幻,剧情,历史,同性,短片,其他",
        u"region": u"全部,大陆,香港,台湾,日本,韩国,美国,泰国,其他",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015-2011,2010-2000,更早",
    },
    u"电影": {
        u"cls": u"全部,喜剧,动作,科幻,爱情,家庭,悬疑,奇幻,剧情,恐怖,犯罪,动画,惊悚,战争,同性,冒险,灾难,其他",
        u"region": u"全部,大陆,香港,台湾,美国,日本,韩国,印度,泰国,英国,法国,其他",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015-2011,2010-2000,90年代,80年代,更早",
    },
    u"综艺": {
        u"cls": u"全部,真人秀,音乐,脱口秀",
        u"region": u"全部,大陆,香港,台湾,日本,韩国,美国,其他",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,更早",
    },
    u"动漫": {
        u"cls": u"全部,爱情,武侠,喜剧,科幻,奇幻,家庭,热血,冒险,动作,剧情,同性,悬疑,惊悚,运动,历史,战争,动画",
        u"region": u"全部,大陆,日本,美国,其他",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,更早",
    },
    u"少儿": {
        u"cls": u"全部,看动画,玩玩具,听儿歌,看绘本,涨知识,学英语,识字拼音,好习惯,国学,做手工,冒险救援,生活日常,搞笑,动物,公主",
        u"region": u"全部,大陆,日本,美国,其他",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,10年代,00年代",
    },
    u"纪录片": {
        u"cls": u"全部,自然,美食,社会,人文,历史,军事,科技,财经,探险,罪案,竞技,旅游",
        u"region": u"全部,大陆,海外",
        u"year": u"全部,2026,2025,2024,2023,2022,2021,2020,更早",
    },
}

SORTS = [(u"最新", u"最新"), (u"最热", u"最热"), (u"评分", u"评分")]


def _options(text):
    return [{u"n": x, u"v": x} for x in _txt(text).split(u",") if x]


def _filters():
    out = {}
    for tid, _ in CLASSES:
        raw = FILTER_RAW.get(tid) or {}
        out[tid] = [
            {u"key": u"cls", u"name": u"类型", u"value": _options(raw.get(u"cls"))},
            {u"key": u"region", u"name": u"地区", u"value": _options(raw.get(u"region"))},
            {u"key": u"year", u"name": u"年份", u"value": _options(raw.get(u"year"))},
            {u"key": u"sort", u"name": u"排序", u"value": [{u"n": a, u"v": b} for a, b in SORTS]},
        ]
    return out


_FILTER = _filters()


def _sbox_gen():
    p = [0] * 256
    l = [0] * 256
    x = 1
    for i in range(255):
        p[i] = x
        l[x] = i
        x ^= (x << 1) ^ (0x11B if x & 0x80 else 0)
        x &= 0xFF
    box = [0] * 256
    for i in range(256):
        inv = p[(255 - l[i]) % 255] if i else 0

        def rot(v, n):
            return ((v << n) | (v >> (8 - n))) & 0xFF

        box[i] = (inv ^ rot(inv, 1) ^ rot(inv, 2) ^ rot(inv, 3) ^ rot(inv, 4) ^ 0x63) & 0xFF
    return box


_SBOX = _sbox_gen()


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF
        b >>= 1
    return r


def _expand_key(key):
    nk, nr = 8, 14
    key = bytearray(key)
    w = [0] * (16 * (nr + 1))
    for i in range(32):
        w[i] = key[i] & 0xFF
    rcon = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C, 0xD8, 0xAB, 0x4D]
    for i in range(nk, 4 * (nr + 1)):
        t = [w[(i - 1) * 4 + j] for j in range(4)]
        if i % nk == 0:
            t = [_SBOX[t[1]] ^ rcon[i // nk - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        elif i % nk == 4:
            t = [_SBOX[t[0]], _SBOX[t[1]], _SBOX[t[2]], _SBOX[t[3]]]
        for j in range(4):
            w[i * 4 + j] = w[(i - nk) * 4 + j] ^ t[j]
    return w


def _encrypt_block(w, block):
    s = [b for b in bytearray(block)]
    for i in range(16):
        s[i] ^= w[i]
    for rnd in range(1, 15):
        s = [_SBOX[x] for x in s]
        t = list(s)
        s[1], s[5], s[9], s[13] = t[5], t[9], t[13], t[1]
        s[2], s[6], s[10], s[14] = t[10], t[14], t[2], t[6]
        s[3], s[7], s[11], s[15] = t[15], t[3], t[7], t[11]
        if rnd != 14:
            for c in range(4):
                a0, a1, a2, a3 = s[c * 4:c * 4 + 4]
                s[c * 4] = _gmul(a0, 2) ^ _gmul(a1, 3) ^ a2 ^ a3
                s[c * 4 + 1] = a0 ^ _gmul(a1, 2) ^ _gmul(a2, 3) ^ a3
                s[c * 4 + 2] = a0 ^ a1 ^ _gmul(a2, 2) ^ _gmul(a3, 3)
                s[c * 4 + 3] = _gmul(a0, 3) ^ a1 ^ a2 ^ _gmul(a3, 2)
        base = rnd * 16
        for i in range(16):
            s[i] ^= w[base + i]
    return s


def _pure_ctr(key, iv12, data):
    w = _expand_key(key[:32])
    data = bytearray(data)
    out = bytearray(len(data))
    ctr = 2
    for off in range(0, len(data), 16):
        cb = bytearray(iv12[:12]) + bytearray(4)
        cb[12] = (ctr >> 24) & 0xFF
        cb[13] = (ctr >> 16) & 0xFF
        cb[14] = (ctr >> 8) & 0xFF
        cb[15] = ctr & 0xFF
        ctr = (ctr + 1) & 0xFFFFFFFF
        stream = _encrypt_block(w, cb)
        n = min(16, len(data) - off)
        for i in range(n):
            out[off + i] = data[off + i] ^ stream[i]
    return bytes(out)


def _gcm_open(key_str, payload):
    iv = payload[:12]
    body = payload[12:]
    data = body[:-16] if len(body) > 16 else body
    key = key_str.encode("utf-8")[:32]
    if _CryptoAES is not None:
        return _CryptoAES.new(key, _CryptoAES.MODE_CTR, nonce=iv, initial_value=2).encrypt(data)
    if _CfCipher is not None:
        from cryptography.hazmat.primitives.ciphers import algorithms, modes
        cipher = _CfCipher(algorithms.AES(key), modes.CTR(iv + b"\x00\x00\x00\x02"))
        enc = cipher.encryptor()
        return enc.update(data) + enc.finalize()
    return _pure_ctr(key, iv, data)


def _b64_bytes(text):
    s = re.sub(u"[^A-Za-z0-9+/]", u"", _txt(text))
    s += u"=" * ((4 - len(s) % 4) % 4)
    try:
        return base64.b64decode(s.encode("ascii"))
    except Exception:
        return b""


def decrypt_text(raw, keys=None):
    text = _txt(raw).strip()
    if not text:
        return u""
    if text[0] in u"[{":
        return text
    data = _b64_bytes(text)
    if len(data) < 40:
        return u""
    for key in (keys or DATA_KEYS):
        try:
            plain = _gcm_open(key, data).decode("utf-8", "ignore")
            head = plain.lstrip()[:1]
            if head in (u"[", u"{"):
                return plain
        except Exception:
            continue
    return u""


def _jparse(text):
    text = _txt(text).strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    end = max(text.rfind(u"]"), text.rfind(u"}"))
    if end > 0:
        try:
            return json.loads(text[:end + 1])
        except Exception:
            pass
    return None


try:
    _SSL_CTX = ssl.create_default_context()
    _SSL_CTX.check_hostname = False
    _SSL_CTX.verify_mode = ssl.CERT_NONE
except Exception:
    try:
        _SSL_CTX = ssl._create_unverified_context()
    except Exception:
        _SSL_CTX = None

try:
    if _SSL_CTX is not None:
        _OPENER = _urlreq.build_opener(
            _urlreq.ProxyHandler({}),
            _urlreq.HTTPSHandler(context=_SSL_CTX),
        )
    else:
        _OPENER = _urlreq.build_opener(_urlreq.ProxyHandler({}))
except Exception:
    _OPENER = _urlreq.build_opener(_urlreq.ProxyHandler({}))


def _http(url, headers=None, body=None, timeout=TIMEOUT):
    if body is None:
        data = None
    elif isinstance(body, _UNI):
        data = body.encode("utf-8")
    else:
        data = body
    u = _txt(url)
    if not _PY3:
        u = u.encode("utf-8")
    req = _urlreq.Request(u, data=data)
    hdr = dict(BASE_HEADERS)
    if data:
        hdr.update(JSON_HEADERS)
    if headers:
        hdr.update({_txt(k): _txt(v) for k, v in headers.items()})
    for k, v in hdr.items():
        try:
            req.add_header(_hb(k), _hb(v))
        except Exception:
            pass
    try:
        resp = _OPENER.open(req, timeout=timeout)
        try:
            return resp.getcode(), resp.read().decode("utf-8", "ignore")
        finally:
            resp.close()
    except _urlerr.HTTPError as err:
        try:
            return err.code, err.read().decode("utf-8", "ignore")
        except Exception:
            return err.code, ""
    except Exception:
        return 0, ""


def _probe(url):
    try:
        u = _txt(url)
        if not _PY3:
            u = u.encode("utf-8")
        req = _urlreq.Request(u)
        for k, v in PLAY_HEADERS.items():
            try:
                req.add_header(_hb(k), _hb(v))
            except Exception:
                pass
        resp = _OPENER.open(req, timeout=8)
        try:
            head = resp.read(2048)
        finally:
            resp.close()
        if b"#EXTM3U" in head:
            return True
        if len(head) >= 8 and head[4:8] == b"ftyp":
            return True
        return False
    except Exception:
        return False


def _enc(seg):
    t = _txt(seg)
    if _PY3:
        return _quote(t, safe="")
    return _quote(t.encode("utf-8"), safe="")


def cat_path(type_, cls, region, year, sort, page):
    segs = ([type_, cls, region, year, u"全部", u"全部", sort, page] if type_ == u"少儿"
            else [type_, cls, region, year, sort, page])
    return u"/cache/zhaopian/" + u"/".join(_enc(s) for s in segs) + u".json"


def home_path():
    return u"/cache/channel/" + _enc(u"首页") + u".json"


def search_path(kw, page):
    return u"/vc/api/search/" + _enc(kw) + u"/%d.json" % page


def detail_path(vid):
    return u"/cache/videos/%d/%s.json?version=%s&baoming=%s&channel=%s" % (
        int(vid) // 1000, vid, _enc(VER), _enc(PKG), CHANNEL)


def _md5(text):
    return hashlib.md5(_txt(text).encode("utf-8")).hexdigest()


DEV = {u"inited": False, u"unlocked": False, u"b": u"", u"uid": 0, u"dc": u"", u"ndev": u"", u"t": 0.0}
DEV_LOCK = threading.RLock()


def device_code(seed=u""):
    raw = u"%s|%s|%s|%s" % ((_txt(seed) or u"install"), PKG, _txt(time.time()), _hexb(os.urandom(8)))
    return _md5(raw)[:16]


def dev_base():
    return {
        u"baoming": PKG, u"packageName": PKG, u"version": VER, u"channel": CHANNEL,
        u"uid": DEV["uid"], u"deviceCode": DEV["dc"], u"newDeviceCode": DEV["ndev"],
        u"b": DEV["b"], u"androidId": DEV["dc"], u"modelName": MODEL,
    }


def register(force=False):
    with DEV_LOCK:
        if not force and DEV["b"] and time.time() - DEV["t"] < 3600:
            return True
        if not DEV["dc"]:
            DEV["dc"] = device_code()
        body = json.dumps({
            u"packageName": PKG, u"baoming": PKG, u"version": VER, u"channel": CHANNEL,
            u"uid": 0, u"modelName": MODEL, u"isOld000": 0,
            u"deviceCode": DEV["dc"], u"newDeviceCode": u"",
        }, ensure_ascii=False, separators=(",", ":"))
    code, text = _http(HOST + u"/vc/api/device/isnew", body=body, timeout=TIMEOUT)
    obj = _jparse(decrypt_text(text))
    data = (obj or {}).get("data") or {}
    if not data.get("b"):
        return False
    with DEV_LOCK:
        DEV["b"] = _txt(data.get("b"))
        DEV["uid"] = data.get("uid") or 0
        DEV["ndev"] = _txt(data.get("newDeviceCode") or u"")
        DEV["t"] = time.time()
        DEV["inited"] = True
    return True


def unlock_ad():
    if not DEV["b"]:
        return False
    if DEV["unlocked"] and time.time() - DEV["t"] < 3600:
        return True
    try:
        _http(HOST + u"/vc/api/getadjson", body=json.dumps(dev_base(), separators=(",", ":")),
              timeout=TIMEOUT)
        for act in (u"show", u"clicked", u"closed"):
            body = dev_base()
            body[u"dongzhuo"] = act
            _http(HOST + u"/vc/api/addadian", body=json.dumps(body, separators=(",", ":")),
                  timeout=TIMEOUT)
        for s in (0, 1):
            body = {u"uid": DEV["uid"], u"androidId": DEV["dc"], u"newDeviceCode": DEV["ndev"],
                    u"b": DEV["b"], u"leixing": 1, u"baoming": PKG, u"channel": CHANNEL,
                    u"version": VER, u"shiji": s}
            _http(HOST + u"/vc/api/tongjiguanggao", body=json.dumps(body, separators=(",", ":")),
                  timeout=TIMEOUT)
        DEV["unlocked"] = True
        return True
    except Exception:
        return False


def ensure_device(unlock=True, force=False):
    with DEV_LOCK:
        if not force and DEV["inited"] and DEV["b"] and time.time() - DEV["t"] < 3600:
            ok = True
        else:
            ok = register(force=force)
        if ok and unlock and not DEV["unlocked"]:
            _spawn_thread(unlock_ad)
        return ok


def fix_url(url):
    s = _txt(url).strip()
    if not s:
        return u""
    if s.startswith(u"http://"):
        return u"https://" + s[7:]
    if s.startswith(u"https://"):
        return s
    if s.startswith(u"/"):
        return HOST + s
    return s


def clean_text(value):
    text = re.sub(u"<[^>]+>", u"", _txt(value))
    if _html_unescape is not None:
        try:
            text = _html_unescape(text)
        except Exception:
            pass
    text = text.replace(u"&nbsp;", u" ")
    return u" ".join(text.split()).strip()


def parse_item(item, def_type=u""):
    if not isinstance(item, dict):
        return None
    vid = _txt(item.get("videoId") or item.get("id") or u"").strip()
    name = clean_text(item.get("videoName") or item.get("name") or u"")
    if not vid or not name:
        return None
    return {
        u"vod_id": vid,
        u"vod_name": name,
        u"vod_pic": fix_url(item.get("fengmiantu") or item.get("dahengtu") or u""),
        u"vod_remarks": clean_text(item.get("newchapter") or item.get("serialDesc") or item.get("remarks") or u""),
        u"type_name": clean_text(item.get("typeName") or item.get("class") or def_type),
        u"vod_year": _txt(item.get("year") or u""),
        u"vod_area": _txt(item.get("region") or u""),
        u"vod_actor": _txt(item.get("actor") or item.get("yanyuan") or u""),
        u"vod_score": _txt(item.get("score") or u""),
        u"_blurb": clean_text(item.get("shortBlurb") or item.get("blurb") or u""),
    }


def parse_list(arr, def_type=u""):
    out, seen = [], set()
    if not isinstance(arr, list):
        return out
    for item in arr:
        vod = parse_item(item, def_type)
        if not vod or vod["vod_id"] in seen:
            continue
        seen.add(vod["vod_id"])
        out.append(vod)
    return out


def build_vod(detail, vid, fb=None):
    fb = fb or {}
    name = clean_text(detail.get("videoName") or detail.get("name") or fb.get("vod_name") or (u"影片" + vid))
    play = detail.get("playUrlList") if isinstance(detail.get("playUrlList"), list) else []
    eps, total = [], 0
    for i, ep in enumerate(play):
        ep = ep if isinstance(ep, dict) else {}
        nm = clean_text(ep.get("name") or u"").replace(u"$", u" ").replace(u"#", u" ")
        if not nm:
            nm = _txt(i + 1)
        if nm.isdigit():
            nm = u"第%s集" % nm
        eps.append(u"%s$%s|%d|%s" % (nm, vid, i, u"" if ep.get("ji") is None else _txt(ep.get("ji"))))
        total += 1
    year = _txt(detail.get("year") or fb.get("vod_year") or u"")
    area = _txt(detail.get("region") or fb.get("vod_area") or u"")
    typ = clean_text(detail.get("class") or detail.get("subTypeName") or detail.get("typeName") or fb.get("type_name") or u"")
    actor = clean_text(detail.get("actor") or fb.get("vod_actor") or u"")
    remarks = clean_text(detail.get("remarks") or detail.get("serialDesc") or fb.get("vod_remarks") or u"")
    blurb = clean_text(detail.get("blurb") or detail.get("shortBlurb") or fb.get("_blurb") or u"")
    content = blurb + (u"\n" + clean_text(detail.get("duo")) if detail.get("duo") else u"")
    vod = {
        u"vod_id": _txt(vid),
        u"vod_name": name,
        u"vod_pic": fix_url(detail.get("fengmiantu") or detail.get("dahengtu") or fb.get("vod_pic") or u""),
        u"type_name": typ,
        u"vod_year": year,
        u"vod_area": area,
        u"vod_lang": u"",
        u"vod_actor": actor,
        u"vod_director": u"",
        u"vod_score": _txt(detail.get("score") or fb.get("vod_score") or u""),
        u"vod_content": content,
        u"vod_remarks": remarks or (u"%d 集" % total if total else u"暂无集数"),
        u"vod_play_from": BRAND,
        u"vod_play_url": u"#".join(eps),
    }
    return vod, play, total


def pick_urls(obj):
    if (obj or {}).get("code") not in (0, None):
        return []
    data = (obj or {}).get("data") or (obj or {}).get("result") or {}
    out = []

    def push(value):
        s = _txt(value).strip()
        if not re.match(u"^https?://[A-Za-z0-9]", s, re.I):
            return
        if u"v.trgfd.cn/66.m3u8" in s.lower():
            return
        if s not in out:
            out.append(s)

    arr = data.get("urlarr")
    if isinstance(arr, list):
        for u in arr:
            push(u)
    elif isinstance(arr, _STR):
        for u in re.split(u"[,\\s]+", arr):
            push(u)
    for key in (u"url", u"m3u8", u"playUrl"):
        push(data.get(key))
    return [u for u in out if u.lower().startswith(u"https://")] + \
           [u for u in out if not u.lower().startswith(u"https://")]


_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _cget(key, ttl):
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if not item:
            return None
        if time.time() - item[0] > ttl:
            _CACHE.pop(key, None)
            return None
        return item[1]


def _cset(key, value, keep=False):
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
        if not keep and len(_CACHE) > 400:
            for k in sorted(_CACHE, key=lambda x: _CACHE[x][0])[:len(_CACHE) // 2]:
                _CACHE.pop(k, None)
    return value


class Spider(BaseSpider):
    def getName(self):
        return BRAND

    def isVideoFormat(self, url):
        return bool(re.search(u"\\.(m3u8|mp4)(\\?|$)", _txt(url), re.I))

    def manualVideoCheck(self):
        return 0

    def getDependence(self):
        return []

    def init(self, extend=""):
        self.extend = _txt(extend)

    def _play_once(self, vid, idx, ji, vuk):
        combos = [(0, 0, 1), (2, 0, 1), (0, 1, 1), (0, 0, 0)]
        msg, ad_block = u"", False
        for t, y, isjiid in combos:
            qs = (u"/vc/api/video/playurl?sid=%s&ji=%s&jiIndex=%d&t=%d&y=%d&isjiid=%d"
                  u"&androidId=%s&modelName=%s&newDeviceCode=%s&b=%s&version=%s"
                  u"&baoming=%s&channel=%s") % (
                vid, _enc(ji if ji != u"" else idx), idx, t, y, isjiid,
                _enc(DEV["dc"]), _enc(MODEL), _enc(DEV["ndev"]), _enc(DEV["b"]),
                _enc(VER), _enc(PKG), CHANNEL)
            code, text = _http(HOST + qs, headers={u"vuk": vuk}, timeout=TIMEOUT)
            obj = _jparse(decrypt_text(text))
            if not obj:
                continue
            urls = pick_urls(obj)
            if urls:
                return urls, u"", False
            data = obj.get("data") or {}
            hint = _txt(obj.get("msg") or data.get("tishi") or u"").strip()
            if int(obj.get("code") or 0) == 10306 or u"广告" in hint:
                return [], hint or u"站点要求观看广告（10306）", True
            if hint and hint not in (u"success", u"ok", u"获取成功"):
                msg = msg or hint
        return [], msg, ad_block

    def play_url(self, vid, idx, ji):
        key = u"pl:%s|%s|%s" % (vid, idx, ji)
        hit = _cget(key, PL_TTL)
        if hit:
            return hit, u""
        vuk = _md5(_txt(vid) + VUK_MIDDLE + VUK_KEY)
        msg = u""
        for attempt in (0, 1):
            if attempt:
                with DEV_LOCK:
                    DEV["dc"] = device_code(u"rotate")
                    DEV["b"] = u""
                    DEV["uid"] = 0
                    DEV["ndev"] = u""
                    DEV["inited"] = False
                    DEV["unlocked"] = False
            if not ensure_device(True):
                msg = msg or u"设备注册失败，无法取直链"
                continue
            urls, why, ad_block = self._play_once(vid, idx, ji, vuk)
            if urls:
                _cset(key, urls[0], True)
                if len(urls) > 1:
                    _cset(key + u":alt", urls[1:4], True)
                return urls[0], u""
            msg = why or msg
            if ad_block and attempt == 0:
                unlock_ad()
                urls, why2, still_block = self._play_once(vid, idx, ji, vuk)
                if urls:
                    _cset(key, urls[0], True)
                    if len(urls) > 1:
                        _cset(key + u":alt", urls[1:4], True)
                    return urls[0], u""
                msg = why2 or msg
            if u"片源" in msg:
                break
        return u"", msg or u"直链获取失败"

    def _warm_first(self, vid, idx, ji):
        def run():
            try:
                self.play_url(vid, idx, ji)
            except Exception:
                pass
        _spawn_thread(run)

    def _home_list(self):
        code, text = _http(HOST + home_path(), timeout=TIMEOUT)
        blocks = _jparse(decrypt_text(text))
        out, seen = [], set()
        if isinstance(blocks, list):
            for b in blocks:
                b = b if isinstance(b, dict) else {}
                title = _txt(b.get("title") or b.get("mokuaiming") or u"")
                def_type = u""
                for tid, _ in CLASSES:
                    if tid in title:
                        def_type = tid
                data = b.get("data") if isinstance(b.get("data"), list) else []
                for vod in parse_list(data[:6] if title == u"轮播图" else data, def_type):
                    if vod["vod_id"] in seen:
                        continue
                    seen.add(vod["vod_id"])
                    out.append(vod)
        return out[:60]

    def homeContent(self, filter):
        result = {u"class": [{u"type_id": tid, u"type_name": name} for tid, name in CLASSES]}
        if filter:
            result[u"filters"] = _FILTER
        try:
            result[u"list"] = self._home_list()
        except Exception:
            result[u"list"] = []
        return result

    def homeVideoContent(self):
        hit = _cget("home", HOME_TTL)
        if hit:
            return hit
        try:
            out = self._home_list()
        except Exception:
            out = []
        result = {u"list": out}
        if result["list"]:
            _cset("home", result)
        ensure_device(True)
        return result

    def categoryContent(self, tid, pg, filter, extend):
        page = _page_no(pg)
        type_ = _txt(tid).strip()
        if type_ not in [c[0] for c in CLASSES]:
            type_ = u"剧集"
        ext = extend if isinstance(extend, dict) else {}
        cls = _txt(ext.get("cls") or u"全部").strip() or u"全部"
        region = _txt(ext.get("region") or u"全部").strip() or u"全部"
        year = _txt(ext.get("year") or u"全部").strip() or u"全部"
        sort = _txt(ext.get("sort") or u"最新").strip()
        if sort not in (u"最热", u"评分"):
            sort = u"最新"
        key = u"list:%s|%s|%s|%s|%s:%d" % (type_, cls, region, year, sort, page)
        hit = _cget(key, LIST_TTL)
        if hit:
            return hit
        code, text = _http(HOST + cat_path(type_, cls, region, year, sort, page), timeout=TIMEOUT)
        arr = _jparse(decrypt_text(text))
        lst = parse_list(arr, type_)
        empty = not isinstance(arr, list) or not arr
        full = len(lst) >= PAGE_SIZE
        pagecount = page if empty else (page + 1 if full else page)
        result = {u"page": page, u"pagecount": pagecount, u"limit": PAGE_SIZE,
                  u"total": 0 if empty else page * PAGE_SIZE, u"list": lst}
        if lst:
            _cset(key, result)
        return result

    def searchContent(self, key, quick=False, pg="1"):
        kw = _txt(key).strip()
        page = _page_no(pg)
        if not kw:
            return {u"page": 1, u"pagecount": 1, u"limit": 0, u"total": 0, u"list": []}
        ckey = u"search:%s:%d" % (kw, page)
        hit = _cget(ckey, 90)
        if hit:
            return hit
        code, text = _http(HOST + search_path(kw, page), timeout=TIMEOUT)
        arr = _jparse(decrypt_text(text))
        lst = parse_list(arr)
        full = len(lst) >= 50
        result = {u"page": page, u"pagecount": page + 1 if full else page, u"limit": 50,
                  u"total": 0 if not lst else page * 50, u"list": lst}
        if lst:
            _cset(ckey, result)
        return result

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = re.sub(u"\\D", u"", _txt(raw))
        if not vid:
            return {u"list": []}
        key = u"detail:" + vid
        hit = _cget(key, DETAIL_TTL)
        if hit:
            return {u"list": [hit[0]]}
        code, text = _http(HOST + detail_path(vid), timeout=TIMEOUT)
        detail = _jparse(decrypt_text(text))
        if not isinstance(detail, dict) or not (detail.get("videoName") or detail.get("name")):
            return {u"list": []}
        vod, play, _total = build_vod(detail, vid)
        _cset(key, (vod, play), True)
        ensure_device(True)
        if play:
            first = play[0] if isinstance(play[0], dict) else {}
            self._warm_first(vid, 0, u"" if first.get("ji") is None else _txt(first.get("ji")))
        return {u"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        raw = _txt(id).strip()
        m = re.match(u"^(\\d+)\\|(\\d+)\\|(\\d*)$", raw)
        if m:
            vid, idx, ji = m.group(1), int(m.group(2)), m.group(3)
            url, msg = self.play_url(vid, idx, ji)
            cands = []
            if url:
                cands.append(url)
            alt = _cget(u"pl:%s|%s|%s:alt" % (vid, idx, ji), PL_TTL)
            if isinstance(alt, list):
                for u in alt:
                    if u and u not in cands:
                        cands.append(u)
            for u in cands:
                if _probe(u):
                    nxt = u"" if ji == u"" else _txt(int(ji) + 1)
                    self._warm_first(vid, idx + 1, nxt)
                    return {u"parse": 0, u"url": u, u"header": dict(PLAY_HEADERS)}
            return {u"parse": 1, u"url": HOST + u"/", u"header": dict(PLAY_HEADERS),
                    u"msg": msg or u"直链获取失败"}
        if re.match(u"^https?://", raw, re.I):
            if _probe(raw):
                return {u"parse": 0, u"url": raw, u"header": dict(PLAY_HEADERS)}
            return {u"parse": 1, u"url": raw, u"header": dict(PLAY_HEADERS)}
        return {u"parse": 1, u"url": HOST + u"/", u"header": dict(PLAY_HEADERS),
                u"msg": u"无效播放标识"}

    def localProxy(self, param, *args, **kwargs):
        return [404, u"text/plain", b"not found", {}]
