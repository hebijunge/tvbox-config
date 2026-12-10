# -*- coding: utf-8 -*-
"""
人人视频 TVBox Spider（播放加速版 v4 / 屏蔽 4K 线路）
主 API: 122.228.193.211:18008（小苹果官方，逆向抓包）
备用源: api.rrmj.plus（人人视频官方）
网页兜底: mh.yichengwlkj.com / m.rrmj.plus / www.rrmj.plus

v4 关键点：
1) 屏蔽 4K 线路：详情页过滤画质/线路名含 4K、UHD 的集，整条 4K 线路不出现
2) _rr_api 画质从 FHD 起步，tria4k 恒为 0
3) _rr_web 跳过 -4k/-uhd 直链，只在非 4K 里按 -fhd/-hd/-sd/-ld 打分
4) playerContent 忽略 b64 里的 4K 画质提示
5) detailContent 带画质 q，播放透传，缓存 key 带画质
6) _rr_pick_sid 同时传 dramaId / seasonId
7) 4K CDN 直链即使命中也不主动选，避免误走 4K
"""

# ═══════════════════════════════════════════════════════════
#  一、站点配置
# ═══════════════════════════════════════════════════════════

SITE_NAME = "人人视频"

HOST = "122.228.193.211"
PORT = 18008
UA = "okhttp/3.12.1"

PUB1   = ("MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCduNEnfxGaLuQRk5ABzXHhPV43zi00sCHjLo8BYc+Wi6xX"
          "m2b4v0i28Sq4WlNCKhseft9fz8kO/qLr6/022o1RcuOU7e4GFL3U9WnNODwRBYSYWd+K8nqpI/tAUDmZEBGR"
          "Wqjrc7x6aMl3A+xpnWkLbPCLsuhbuuUE3tv09oeOpwIDAQAB")
NATIVE = b"ed5fdsgucxumegqa"
DATAIV = b"OC1A06E197EF10CF3F6058CA7A803B5E"
DATAKEY = b"S0VNDTJHOFHHCNMRAW5IV2TOS2PBPQ=="

RR_API = "api.rrmj.plus"
RR_SS  = b"ES513W0B1CsdUrR13Qk5EgDAKPeeKZY"
RR_DK  = b"3b744389882a4067"
RR_IV  = b"b1da7878016e4e2b"
RR_REF = "https://mh.yichengwlkj.com/"
RR_UA  = ("Mozilla/5.0 (Linux; Android 16; PJX110) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36")

RR_WEB_HOSTS = ("https://mh.yichengwlkj.com",
                "https://m.rrmj.plus",
                "https://www.rrmj.plus")

CATES = [
    ("剧集",   "2",   "c"),
    ("电影",   "1",   "c"),
    ("综艺",   "3",   "c"),
    ("动漫",   "4",   "c"),
    ("短剧",   "5",   "c"),
    ("4K专区", "117", "t"),
    ("奈飞专区", "115", "t"),
]
CATE_BY_ID = {t[1]: (t[0], t[2]) for t in CATES}

DEAD_LINES = ("youku",)
# 屏蔽的画质关键词（线路名 / 画质字段 / 直链后缀命中即过滤）
BLOCK_QUALITY = ("4K", "UHD")

AREA_C = [
    {"n": "全部", "v": ""}, {"n": "大陆", "v": "大陆"}, {"n": "香港", "v": "香港"},
    {"n": "台湾", "v": "台湾"}, {"n": "美国", "v": "美国"}, {"n": "韩国", "v": "韩国"},
    {"n": "日本", "v": "日本"}, {"n": "英国", "v": "英国"}, {"n": "泰国", "v": "泰国"},
]
ORDER_C = [{"n": "最新", "v": "最新"}, {"n": "最热", "v": "最热"}, {"n": "评分", "v": "评分"}]

FILTERS = {}
for _t in CATES:
    if _t[2] == "c":
        FILTERS[_t[1]] = [
            {"key": "area", "name": "地区", "value": AREA_C},
            {"key": "vodOrderBy", "name": "排序", "value": ORDER_C},
        ]
FILTERS["117"] = [{
    "key": "grp", "name": "分组",
    "value": [{"n": "全部", "v": ""}, {"n": "4K大片", "v": "4K大片"},
              {"n": "4K好剧", "v": "4K好剧"}],
}]
FILTERS["115"] = [
    {"key": "area", "name": "地区",
     "value": [{"n": "精选", "v": ""}, {"n": "美剧", "v": "美国"},
               {"n": "韩剧", "v": "韩国"}, {"n": "日剧", "v": "日本"},
               {"n": "英剧", "v": "英国"}]},
    {"key": "vodOrderBy", "name": "排序",
     "value": [{"n": "最新", "v": "最新"}, {"n": "最热", "v": "最热"}]},
]

# ═══════════════════════════════════════════════════════════

import base64
import hashlib
import hmac
import json
import random
import re
import string
import time
import urllib.parse
import urllib.request
import uuid
import http.client

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad

try:
    from base.spider import Spider as _Base
except Exception:
    class _Base:
        pass

_RSA = PKCS1_v1_5.new(RSA.import_key(base64.b64decode(PUB1)))
UDID = uuid.uuid4().hex.upper()


# ═══════════════════════════════════════════════════════════
#  二、工具函数
# ═══════════════════════════════════════════════════════════

def _rnd(n):
    return "".join(random.choices(string.ascii_letters + string.digits, k=n))


def _varint(n):
    b = b""
    while True:
        x = n & 0x7f
        n >>= 7
        if n:
            b += bytes([x | 0x80])
        else:
            return b + bytes([x])


def _f(num, wire, payload):
    t = _varint((num << 3) | wire)
    if wire == 2:
        return t + _varint(len(payload)) + payload
    return t + payload


def _pb(buf):
    out, i, n = [], 0, len(buf)
    while i < n:
        try:
            tag = 0
            sh = 0
            while True:
                b = buf[i]
                i += 1
                tag |= (b & 0x7f) << sh
                sh += 7
                if not b & 0x80:
                    break
            fn, wt = tag >> 3, tag & 7
            if wt == 0:
                v = 0
                sh = 0
                while True:
                    b = buf[i]
                    i += 1
                    v |= (b & 0x7f) << sh
                    sh += 7
                    if not b & 0x80:
                        break
                out.append((fn, wt, v))
            elif wt == 2:
                ln = 0
                sh = 0
                while True:
                    b = buf[i]
                    i += 1
                    ln |= (b & 0x7f) << sh
                    sh += 7
                    if not b & 0x80:
                        break
                out.append((fn, wt, buf[i:i + ln]))
                i += ln
            elif wt == 5:
                out.append((fn, wt, buf[i:i + 4]))
                i += 4
            elif wt == 1:
                out.append((fn, wt, buf[i:i + 8]))
                i += 8
            else:
                break
        except Exception:
            break
    return out


def _txt(b):
    try:
        return b.decode("utf-8", "replace")
    except Exception:
        return ""


def _flat(g):
    m = {}
    for fn, wt, v in _pb(g):
        if wt == 0:
            m[fn] = v
        elif wt == 2:
            m[fn] = _txt(v)
    return m


def _pics(s):
    return re.findall(r'https?://[^\x00-\x20"\']+', s or "")


def _clean_name(s):
    return str(s or "").replace("$", " ").replace("#", " ").strip()


def _card(m):
    vid = str(m.get(3, ""))
    if not vid or not m.get(5):
        return None
    p = _pics(m.get(2, ""))
    return {
        "vod_id": vid,
        "vod_name": m.get(5, ""),
        "vod_pic": p[0] if p else "",
        "vod_remarks": m.get(13, "") or m.get(26, ""),
    }


def _hit_block(s):
    su = str(s or "").upper()
    return any(k in su for k in BLOCK_QUALITY)


# ═══════════════════════════════════════════════════════════
#  三、Spider 主类
# ═══════════════════════════════════════════════════════════

class Spider(_Base):
    def getName(self):
        return SITE_NAME

    def init(self, extend=""):
        self._play_cache = {}         # (pf, pu) -> (ts, url)
        self._rr_sid_cache = {}       # (did, eno) -> (ts, sid)
        self._rr_url_cache = {}       # (did, eno, hint) / ("web", did, eno) -> (ts, url)
        self._conn = None
        self._rr_conn = None

    # ── 主 API 请求加密 ──
    def _pd(self, ts):
        r16 = base64.b64encode(_rnd(12).encode()).decode()
        sig = base64.b64encode(_RSA.encrypt((str(ts) + r16 + "1003").encode())).decode()
        b = base64.b64encode(AES.new(DATAIV, AES.MODE_ECB).encrypt(
            pad((str(ts) + r16).encode(), 16))).decode()
        J = {
            "country": "CN", "vName": "1.0.0.3", "cpuId": "", "young": 0,
            "facturer": "OnePlus", "pkg": "com.juechufsh.android.xpg1",
            "uuid": UDID, "resolution": "1080x2256",
            "mac": "02%3A00%3A00%3A00%3A00%3A00", "sig": sig, "abid": "2557",
            "model": "PJX110", "plat": "android", "udid": UDID, "dpi": "480",
            "net": "1", "lang": "zh", "random_str": r16, "brand": "OnePlus",
            "timestamp": ts, "density": "3.0",
            "appName": "%E5%B0%8F%E8%8B%B9%E6%9E%9C%E5%BD%B1%E8%A7%86",
            "cpu": "arm64-v8a", "chid": "10000",
            "carrier": "%E8%81%94%E9%80%9A",
            "sig2": b[:8], "v": 1, "sig3": b[8:], "tenantId": "xpg",
            "_vOsCode": "36", "vOs": "16", "vApp": "1003", "device": 0,
            "androidID": UDID[:16].lower(),
        }
        return AES.new(NATIVE, AES.MODE_CBC, NATIVE).encrypt(
            pad(json.dumps(J, separators=(",", ":")).encode(), 16)).hex()

    def _headers(self, ts):
        return {
            "User-Agent": UA, "Cache-Control": "no-cache",
            "Accept": "application/x-protobuf",
            "Content-Type": "application/x-protobuf",
            "Accept-Encoding": "identity",
            "Connection": "keep-alive",
            "publicParams": json.dumps(
                {"paramsData": self._pd(ts)}, separators=(",", ":")),
        }

    def _body(self, kvs, ts):
        f8 = _rnd(8)
        sb = "&".join("%s=%s" % (k, v) for k, v in kvs.items() if str(v))
        aes = f8 + base64.b64encode(AES.new(DATAKEY, AES.MODE_ECB).encrypt(
            pad((sb + str(ts)).encode(), 16))).decode()
        return (_f(1, 2, aes[:20].encode()) + _f(2, 2, aes[20:].encode()) +
                _f(3, 2, _rnd(20).encode()) + _f(4, 0, _varint(ts)) +
                _f(5, 2, f8.encode()))

    def _req(self, method, ep, body=None, timeout=8):
        for attempt in range(2):
            try:
                if self._conn is None:
                    self._conn = http.client.HTTPConnection(
                        HOST, PORT, timeout=timeout)
                ts = int(time.time() * 1000)
                self._conn.request(method, ep, body=body,
                                   headers=self._headers(ts))
                r = self._conn.getresponse()
                d = r.read()
                if r.status >= 400:
                    raise IOError("http %d" % r.status)
                return d
            except Exception:
                try:
                    if self._conn:
                        self._conn.close()
                except Exception:
                    pass
                self._conn = None
                if attempt == 1:
                    return b""
        return b""

    def _get(self, ep):
        return self._req("GET", ep)

    def _post(self, ep, kvs, timeout=8):
        return self._req("POST", ep, self._body(kvs, int(time.time() * 1000)),
                         timeout=timeout)

    def _data(self, raw):
        for fn, wt, v in _pb(raw):
            if fn == 3 and wt == 2:
                return v
        return b""

    def _url_in(self, data):
        if not data:
            return ""
        s = _txt(data).strip()
        if s.startswith("http"):
            s = s.split('"')[0].split("'")[0].split("\\")[0].strip()
            if s.startswith("http"):
                return s
        for fn, wt, v in _pb(data):
            if wt == 2:
                t = _txt(v).strip()
                if t.startswith("http"):
                    t = t.split('"')[0].split("'")[0].split("\\")[0].strip()
                    if t.startswith("http"):
                        return t
        m = re.search(rb'https?://[^\x00-\x20"\'\\]+', data)
        if m:
            u = m.group(0).decode("utf-8", "replace")
            return u.replace('\\/', '/')
        return ""

    @staticmethod
    def _cache_get(d, key, ttl):
        v = d.get(key)
        if v and (time.time() - v[0]) < ttl:
            return v[1]
        return None

    @staticmethod
    def _cache_put(d, key, val, limit=300):
        if len(d) >= limit:
            now = time.time()
            for k in list(d.keys()):
                if now - d[k][0] > 1800:
                    d.pop(k, None)
            if len(d) >= limit:
                d.clear()
        d[key] = (time.time(), val)

    def _vuu(self, pf, pu):
        key = (pf, pu)
        cached = self._cache_get(self._play_cache, key, 1800)
        if cached:
            return cached

        if pu and pu.startswith("http") and re.search(
                r"\.(m3u8|mp4|mkv|flv)(\?|$)", pu, re.I):
            self._cache_put(self._play_cache, key, pu)
            return pu

        raw = self._post("/api/proto/v5/videoUsableUrl", {
            "vodPlayFrom": pf,
            "playUrl": pu,
        })
        u = self._url_in(self._data(raw))
        if u.startswith("//"):
            u = "https:" + u
        if u:
            self._cache_put(self._play_cache, key, u)
        return u

    def _v5list(self, raw):
        vids = []
        seen = set()
        for fn, wt, g in _pb(self._data(raw)):
            if fn == 1 and wt == 2:
                c = _card(_flat(g))
                if c and c["vod_id"] not in seen:
                    seen.add(c["vod_id"])
                    vids.append(c)
        return vids

    def _v4list(self, raw, grp=""):
        vids = []
        seen = set()
        for fn, wt, g in _pb(self._data(raw)):
            if fn == 31 and wt == 2:
                gname = ""
                items = []
                for f2, w2, item in _pb(g):
                    if f2 == 1 and w2 == 2:
                        gname = _txt(item)
                    elif f2 == 5 and w2 == 2:
                        items.append(item)
                if grp and gname != grp:
                    continue
                for item in items:
                    c = _card(_flat(item))
                    if c and c["vod_id"] not in seen:
                        seen.add(c["vod_id"])
                        vids.append(c)
        return vids

    # ══════════════════════════════════════════════════════════
    #  TVBox 接口
    # ══════════════════════════════════════════════════════════

    def homeContent(self, filter):
        return {
            "class": [{"type_id": t[1], "type_name": t[0]} for t in CATES],
            "filters": FILTERS,
        }

    def homeVideoContent(self):
        return {"list": self._v4list(
            self._get("/api/proto/v4/tag/list/detail?pagesize=21&id=117&page=1"))}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        mode = CATE_BY_ID.get(str(tid), ("", "c"))[1]
        ex = extend or {}
        if isinstance(ex, str):
            ex = dict(urllib.parse.parse_qsl(ex))
        try:
            if mode == "t":
                if str(tid) == "117":
                    vids = self._v4list(self._get(
                        "/api/proto/v4/tag/list/detail?pagesize=21&id=%s&page=1" % tid),
                        ex.get("grp", ""))
                elif str(tid) == "115":
                    area = ex.get("area", "")
                    if area:
                        r = self._post("/api/proto/v5/drama/category", {
                            "pagesize": "21", "typeId1": "2", "page": str(page),
                            "vodArea": area, "vodOrderBy": ex.get("vodOrderBy", "最新"),
                        })
                        vids = self._v5list(r)
                    elif page == 1:
                        vids = self._v4list(self._get(
                            "/api/proto/v4/tag/list/detail?pagesize=21&id=%s&page=1" % tid))
                    else:
                        areas = ("美国", "韩国", "日本", "英国")
                        a = areas[(page - 2) % len(areas)]
                        p2 = (page - 2) // len(areas) + 1
                        r = self._post("/api/proto/v5/drama/category", {
                            "pagesize": "21", "typeId1": "2", "page": str(p2),
                            "vodArea": a, "vodOrderBy": "最新",
                        })
                        vids = self._v5list(r)
                else:
                    vids = self._v4list(self._get(
                        "/api/proto/v4/tag/list/detail?pagesize=21&id=%s&page=%d" % (tid, page)))
            else:
                kvs = {
                    "pagesize": "21", "typeId1": str(tid), "page": str(page),
                    "vodOrderBy": ex.get("vodOrderBy", "最新"),
                }
                area = ex.get("area", "")
                if area:
                    kvs["vodArea"] = area
                vids = self._v5list(self._post("/api/proto/v5/drama/category", kvs))
            pc = 1 if str(tid) == "117" else 9999
            return {
                "list": vids, "page": page, "pagecount": pc, "limit": 21,
                "total": len(vids) if pc == 1 else 999999,
            }
        except Exception:
            return {"list": [], "page": page, "pagecount": 0, "limit": 21, "total": 0}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        try:
            vids = self._v5list(self._post("/api/proto/v5/drama/search", {
                "searchKeys": key, "page": str(page), "pagesize": "21",
            }))
            return {"list": vids, "page": page, "pagecount": 9999,
                    "limit": 21, "total": 999999}
        except Exception:
            return {"list": [], "page": page, "pagecount": 0, "limit": 21, "total": 0}

    def detailContent(self, ids):
        """详情：屏蔽 4K/UHD 线路，每集 b64 带 f/u/d/n/q"""
        try:
            data = self._data(self._post("/api/proto/v5/drama/getDetail",
                                          {"id": ids[0]}))
            if not data:
                return {"list": []}
            head = {}
            eps = []
            pic = ""
            for fn, wt, v in _pb(data):
                if fn == 29 and wt == 2:
                    eps.append(_flat(v))
                elif wt == 2:
                    if fn == 2:
                        p = _pics(_txt(v))
                        pic = p[1] if len(p) > 1 else (p[0] if p else "")
                    elif fn in (5, 6, 9, 12, 15, 25, 26):
                        head[fn] = _txt(v)
                elif wt == 0 and fn == 18:
                    head[18] = str(v)
            line = {}
            order = []
            for e in eps:
                src = e.get(9) or "Ksvideo"
                if any(d in src for d in DEAD_LINES):
                    continue
                q = e.get(10) or ""
                # 屏蔽 4K/UHD：线路名、画质字段、播放源名任一命中即跳过
                if _hit_block(src) or _hit_block(q):
                    continue
                tok = e.get(4) or ""
                if not tok:
                    continue
                nm = _clean_name(("%s·%s" % (src, q)) if q else src) or "线路"
                if _hit_block(nm):
                    continue
                if nm not in line:
                    line[nm] = []
                    order.append(nm)
                ep_name = _clean_name(e.get(3) or (len(line[nm]) + 1)) \
                          or str(len(line[nm]) + 1)
                try:
                    digits = re.sub(r"\D", "", str(e.get(3) or ""))
                    eno = int(digits) if digits else (len(line[nm]) + 1)
                except Exception:
                    eno = len(line[nm]) + 1
                b64 = base64.urlsafe_b64encode(json.dumps(
                    {"f": src, "u": tok, "d": str(ids[0]),
                     "n": eno, "q": str(q)},
                    separators=(",", ":")).encode()).decode()
                line[nm].append("%s$%s" % (ep_name, b64))
            if not order or not line:
                return {"list": []}
            return {"list": [{
                "vod_id": ids[0],
                "vod_name": head.get(9, ""),
                "vod_pic": pic,
                "vod_year": head.get(18, ""),
                "vod_area": head.get(5, ""),
                "vod_remarks": head.get(26, ""),
                "vod_actor": head.get(25, ""),
                "vod_director": head.get(12, ""),
                "vod_content": head.get(6, ""),
                "vod_play_from": "$$$".join(order),
                "vod_play_url": "$$$".join("#".join(line[k]) for k in order),
            }]}
        except Exception:
            return {"list": []}

    # ── 备用源（人人视频）：连接复用 + 缓存 + 网页兜底 ──
    def _rr_call(self, path, params, timeout=8):
        try:
            ts = int(time.time() * 1000)
            dev = uuid.uuid4().hex
            qs = "&".join("%s=%s" % (k, params[k]) for k in sorted(params))
            s = "GET\naliId:%s\nct:web_applet\ncv:1.0.0\nt:%s\n%s?%s" % (
                dev, ts, path, qs)
            sg = base64.b64encode(hmac.new(
                RR_SS, s.encode(), hashlib.sha256).digest()).decode()
            headers = {
                "x-ca-sign": sg, "t": str(ts), "aliId": dev,
                "umid": dev, "deviceId": dev, "clientVersion": "1.0.0",
                "cv": "1.0.0", "clientType": "web_applet",
                "ct": "web_applet", "uet": "9", "User-Agent": RR_UA,
                "Origin": RR_REF[:-1], "Referer": RR_REF,
                "Accept-Encoding": "identity", "Connection": "keep-alive",
            }
            body = b""
            for attempt in range(2):
                try:
                    if self._rr_conn is None:
                        self._rr_conn = http.client.HTTPSConnection(
                            RR_API, timeout=timeout)
                    self._rr_conn.request("GET", path + "?" + qs, headers=headers)
                    resp = self._rr_conn.getresponse()
                    body = resp.read()
                    if resp.status >= 400:
                        raise IOError("http %d" % resp.status)
                    break
                except Exception:
                    try:
                        if self._rr_conn:
                            self._rr_conn.close()
                    except Exception:
                        pass
                    self._rr_conn = None
                    body = b""
                    if attempt == 1:
                        return {}
            try:
                return json.loads(unpad(
                    AES.new(RR_DK, AES.MODE_ECB).decrypt(
                        base64.b64decode(body)), 16).decode())
            except Exception:
                try:
                    return json.loads(body.decode("utf-8", "replace"))
                except Exception:
                    return {}
        except Exception:
            return {}

    def _rr_pick_sid(self, did, eno):
        cached = self._cache_get(self._rr_sid_cache, (did, eno), 1800)
        if cached:
            return cached
        pg = self._rr_call("/m-station/drama/page", {
            "hsdrOpen": 0, "isAgeLimit": 0,
            "dramaId": did, "seasonId": did,
            "pageNum": 1, "pageSize": 200,
        })
        data = pg.get("data") or {}
        eps = (data.get("episodeList") or data.get("list")
               or data.get("episodes") or [])
        sid = ""
        first = ""
        for e in eps:
            if not isinstance(e, dict):
                continue
            s = (e.get("sid") or e.get("episodeSid")
                 or e.get("episodeId") or "")
            if not s:
                continue
            if not first:
                first = s
            try:
                no = int(e.get("episodeNo") or e.get("no")
                         or e.get("episodeNum") or 0)
            except Exception:
                no = 0
            if no == eno:
                sid = s
                break
        sid = sid or first
        if sid:
            self._cache_put(self._rr_sid_cache, (did, eno), sid)
        return sid

    @staticmethod
    def _rr_decode(pd):
        if not isinstance(pd, dict):
            return ""
        dump = json.dumps(pd, ensure_ascii=False).replace("\\/", "/")
        for m in re.finditer(r'https?://[^"\s\\]+', dump):
            u = m.group(0)
            if _hit_block(u):
                continue
            if "auth_key=" in u or re.search(
                    r"\.(m3u8|mp4|mkv|flv)(\?|$)", u, re.I):
                return u
        m3 = pd.get("m3u8")
        enc = ""
        if isinstance(m3, dict):
            enc = m3.get("url") or m3.get("src") or ""
        elif isinstance(m3, str):
            enc = m3
        if not enc:
            for k in ("mp4", "video", "url", "playUrl", "playAddr"):
                v = pd.get(k)
                if isinstance(v, dict):
                    v = v.get("url") or v.get("src") or ""
                if isinstance(v, str) and len(v) > 16 and not v.startswith("http"):
                    enc = v
                    break
        if not enc or enc.startswith("http"):
            return ""
        ns = pd.get("newSign") or pd.get("sign") or ""
        if isinstance(m3, dict):
            ns = ns or m3.get("newSign") or m3.get("sign") or ""
        if not isinstance(ns, str) or len(ns) < 20:
            return ""
        try:
            raw = base64.b64decode(enc + "=" * (-len(enc) % 4))
        except Exception:
            return ""
        for key in (ns[4:20], ns[0:16], ns[-16:]):
            try:
                txt = unpad(AES.new(key.encode(), AES.MODE_CBC,
                                    RR_IV).decrypt(raw), 16).decode()
            except Exception:
                continue
            txt = txt.split("\x00")[0].strip()
            if txt.startswith("//"):
                txt = "https:" + txt
            if txt.startswith("http") and not _hit_block(txt):
                return txt
        return ""

    def _rr_api(self, did, sid, hint=""):
        """屏蔽 4K：画质从 FHD 起步，tria4k 恒为 0，4K hint 直接忽略"""
        hint = (hint or "").upper()
        if _hit_block(hint):
            hint = ""
        tiers = ["FHD", "HD", "SD", "LD"]
        if hint in tiers:
            tiers = [hint] + [t for t in tiers if t != hint]
        last = ""
        for q in tiers:
            hv_list = (0, 1) if q == "FHD" else (0,)
            for hv in hv_list:
                pl = self._rr_call("/m-station/drama/play", {
                    "hsdrOpen": 0, "dramaId": did, "episodeSid": sid,
                    "quality": q, "hevcOpen": hv, "tria4k": 0,
                })
                pd = (pl or {}).get("data") or {}
                u = self._rr_decode(pd)
                if not u or _hit_block(u):
                    continue
                if "auth_key=" in u or re.search(
                        r"\.(m3u8|mp4|mkv|flv)(\?|$)", u, re.I):
                    if q in ("FHD", "HD"):
                        return u
                    last = u
                else:
                    last = last or u
        return last

    @staticmethod
    def _rr_tier(url):
        """按 URL 后缀打分；4k/uhd 返回 -1，调用方直接跳过"""
        lu = (url or "").lower()
        if re.search(r"[-_/](4k|uhd)(\.|[-_?])", lu):
            return -1
        for t in ("fhd", "hd", "sd", "ld"):
            if re.search(r"[-_/]%s(\.|[-_?])" % t, lu):
                return {"fhd": 80, "hd": 50, "sd": 10, "ld": 5}[t]
        return 0

    def _rr_web(self, did, eno=1, hint=""):
        """网页兜底：跳过 4k/uhd 直链，在非 4K 里打分取最高"""
        key = ("web", did, eno)
        cached = self._cache_get(self._rr_url_cache, key, 900)
        if cached:
            return cached
        best = ""
        best_score = -1
        for base in RR_WEB_HOSTS:
            try:
                req = urllib.request.Request(
                    "%s/drama/%s?episodeNo=%d" % (base, did, eno),
                    headers={"User-Agent": RR_UA, "Referer": base + "/"})
                html = urllib.request.urlopen(req, timeout=8).read().decode(
                    "utf-8", "replace")
            except Exception:
                continue
            html = html.replace("&amp;", "&")
            urls = [m.group(1) for m in re.finditer(
                r'<video[^>]*?\bsrc="([^"]+)"', html)]
            if not urls:
                urls = [m.group(1) for m in re.finditer(
                    r'"(https?://[^"]*bwcgee\.cn[^"]*'
                    r'\.(?:mp4|m3u8)[^"]*)"', html)]
            for u in urls:
                if not u.startswith("http") or _hit_block(u):
                    continue
                s = self._rr_tier(u)
                if s < 0:
                    continue
                if s > best_score:
                    best_score = s
                    best = u
            if best:
                break
        if best:
            self._cache_put(self._rr_url_cache, key, best)
        return best

    def _rrsp(self, pu, did="", eno=0, hint=""):
        try:
            pu2 = urllib.parse.unquote(pu or "")
            m = re.search(r"/drama/(\d+)", pu2)
            if m:
                did = m.group(1)
            if not did:
                return ""
            if not eno:
                mm = re.search(r"episodeNo=(\d+)", pu2)
                eno = int(mm.group(1)) if mm else 1
            did = str(did)
            eno = int(eno)
            hint = (hint or "").upper()
            if _hit_block(hint):
                hint = ""

            ck = (did, eno, hint)
            cached = self._cache_get(self._rr_url_cache, ck, 600)
            if cached and not _hit_block(cached):
                return cached

            sid = self._rr_pick_sid(did, eno)
            if sid:
                u = self._rr_api(did, sid, hint)
                if u:
                    self._cache_put(self._rr_url_cache, ck, u)
                    return u

            u = self._rr_web(did, eno, hint)
            if u:
                self._cache_put(self._rr_url_cache, ck, u)
            return u
        except Exception:
            return ""

    # ── 播放 ──
    def playerContent(self, flag, id, vipFlags):
        hdr = {"User-Agent": UA}
        rr_hdr = {"User-Agent": RR_UA, "Referer": RR_REF,
                  "Origin": RR_REF[:-1]}
        try:
            sid = str(id).strip()
            sid2 = sid.replace('-', '+').replace('_', '/')
            try:
                j = json.loads(base64.b64decode(
                    sid2 + "=" * (-len(sid2) % 4)).decode())
            except Exception:
                j = {}

            pf = j.get("f", "")
            pu = j.get("u", "")
            did = str(j.get("d", "") or "")
            eno = j.get("n", 0) or 0
            q = str(j.get("q", "") or "")
            # 忽略 4K 画质提示
            if _hit_block(q):
                q = ""

            if (pf == "RRSP" or "yichengwlkj.com" in pu
                    or "bwcgee.cn" in pu or "/drama/" in pu or not pu):
                u = self._rrsp(pu, did, eno, q) or ""
                if not u and pu.startswith("http") and not _hit_block(pu):
                    u = pu
                if not u and sid.startswith("http"):
                    u = self._rrsp(sid, "", 0, q) or sid
                if u and _hit_block(u):
                    u = ""
                if u:
                    return {"parse": 0, "url": u, "header": rr_hdr}
                return {"parse": 0, "url": "", "header": hdr}

            url = self._vuu(pf, pu) or pu
            if url.startswith("//"):
                url = "https:" + url
            if not url.startswith("http"):
                return {"parse": 0, "url": "", "header": hdr}
            if _hit_block(url):
                return {"parse": 0, "url": "", "header": hdr}

            if "response-content-disposition" in url or ".mp4?" in url:
                return {"parse": 0, "url": url, "header": hdr}
            if re.search(r"\.(m3u8|mp4|mkv|flv|ts|m4s|avi|mov)(\?|$)", url, re.I):
                return {"parse": 0, "url": url, "header": hdr}
            if re.search(r"/m3u8/|/hls/|m3u8\?|/api/(banyun|gongyou)", url):
                sep = "&" if "?" in url else "?"
                return {"parse": 0, "url": url + sep + "ext=.m3u8",
                        "header": hdr}
            return {"parse": 1, "url": url, "header": hdr}
        except Exception:
            return {"parse": 0, "url": "", "header": hdr}

    def isVideoFormat(self, url):
        u = url or ""
        if re.search(r"\.(m3u8|mp4|mkv|flv|ts|m4s|avi|mov)(\?|$)", u, re.I):
            return True
        return bool(re.search(r"/m3u8/|/hls/|\.mp4|m3u8\?", u, re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [200, "text/plain", ""]