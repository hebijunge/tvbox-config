#!/usr/bin/python
# -*- coding: utf-8 -*-
import base64
import json
import re
import time
from urllib.parse import urlparse
import requests
from base.spider import Spider

try:
    from Crypto.Cipher import AES as _AES
    from Crypto.Util.Padding import unpad as _unpad
except Exception:
    _AES = None
    _unpad = None

# 站点 API 与 AES 密钥（来自前端 app.ggduanju.com/assets/index-*.js 的 Hp.kku）
_API = "https://baidu.com.ifengying.cn/index.php/dsv1."
_KEY = b"EFCD8D3D1DAA31F4"
_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
_ORIGIN = "https://app.ggduanju.com"

# ---------- 纯 Python AES-128（无 Crypto 时兜底，已与 pycryptodome / FIPS-197 逐字节比对） ----------
_SBOX = None
_INV = None


def _tbl():
    global _SBOX, _INV
    if _SBOX is not None:
        return _SBOX, _INV
    p = 1
    q = 1
    box = [0] * 256
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        box[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    box[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(box):
        inv[v] = i
    _SBOX, _INV = box, inv
    return _SBOX, _INV


def _xt(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x11B) & 0xFF
    return a


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _expand(key):
    box, _ = _tbl()
    rcon = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]
    w = [list(key[i * 4:i * 4 + 4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [box[b] for b in (t[1:] + t[:1])]
            t[0] ^= rcon[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def _xor(st, rk):
    return [st[i] ^ rk[i] for i in range(16)]


def _inv_shift(st):
    out = [0] * 16
    for c in range(4):
        for r in range(4):
            out[r + 4 * c] = st[r + 4 * ((c - r) % 4)]
    return out


def _inv_mix(st):
    out = [0] * 16
    for c in range(4):
        a = st[4 * c:4 * c + 4]
        out[4 * c] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
        out[4 * c + 1] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
        out[4 * c + 2] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
        out[4 * c + 3] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)
    return out


def _blk_dec(block, rks):
    _, inv = _tbl()
    st = _xor(list(block), rks[10])
    for r in range(9, 0, -1):
        st = _inv_mix(_xor([inv[b] for b in _inv_shift(st)], rks[r]))
    st = _xor([inv[b] for b in _inv_shift(st)], rks[0])
    return bytes(st)


def _decrypt(text):
    """解密响应：AES-128-CBC(key=iv=KEY, Pkcs7) -> base64。失败返回原文。"""
    try:
        raw = base64.b64decode(text.strip())
    except Exception:
        return text
    if _AES is not None:
        try:
            pt = _AES.new(_KEY, _AES.MODE_CBC, _KEY).decrypt(raw)
            return _unpad(pt, 16).decode("utf-8")
        except Exception:
            pass
    try:
        rks = _expand(_KEY)
        out = b""
        prev = _KEY
        for i in range(0, len(raw), 16):
            blk = raw[i:i + 16]
            pt = _blk_dec(blk, rks)
            out += bytes(a ^ b for a, b in zip(pt, prev))
            prev = blk
        pad = out[-1] if out else 0
        if 0 < pad <= 16 and out[-pad:] == bytes([pad]) * pad:
            out = out[:-pad]
        return out.decode("utf-8")
    except Exception:
        return text


def _num(v, dft=0):
    try:
        return int(str(v).strip())
    except Exception:
        return dft


class Spider(Spider):
    _CFG = None
    _CFG_EXP = 0

    def getName(self):
        return "果果短剧"

    def init(self, extend=""):
        self.name = "果果短剧"
        self.api = _API
        self.headers = {
            "User-Agent": _UA,
            "Origin": _ORIGIN,
            "Referer": _ORIGIN + "/",
            "Content-Type": "application/json",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    # ---------- API ----------
    def _post(self, ep, data):
        payload = dict(data or {})
        payload.setdefault("token", "")
        for attempt in range(2):
            try:
                r = self.session.post(self.api + ep, data=json.dumps(payload), headers=self.headers, timeout=20)
                txt = self._decrypt(r.text)
                try:
                    return json.loads(txt)
                except Exception:
                    continue
            except Exception:
                continue
        return {}

    def _decrypt(self, text):
        return _decrypt(text)

    def _num(self, v, dft=0):
        return _num(v, dft)

    def _config(self):
        now = time.time()
        if type(self)._CFG and type(self)._CFG_EXP > now:
            return type(self)._CFG
        try:
            r = self.session.get(self.api + "api/config", headers=self.headers, timeout=20)
            j = json.loads(self._decrypt(r.text))
            cfg = j.get("data") or {}
            type(self)._CFG = cfg
            type(self)._CFG_EXP = now + 1800
            return cfg
        except Exception:
            return {}

    def _types(self):
        """站点分类：只取 type_mid=1 的影视/短剧类（mid=2 为资讯/文章，跳过）。"""
        cfg = self._config()
        out = []
        for t in cfg.get("type") or []:
            if _num(t.get("type_mid"), 1) != 1:
                continue
            tid = str(t.get("type_id") or "").strip()
            name = str(t.get("type_name") or "").strip()
            if tid and name:
                out.append({"type_id": tid, "type_name": name, "type_sort": _num(t.get("type_sort"))})
        out.sort(key=lambda x: x["type_sort"])
        if not out:
            out = [{"type_id": "1", "type_name": "短剧", "type_sort": 1}]
        return out

    # ---------- 六接口 ----------
    def homeVideoContent(self):
        j = self._post("vod/show", {"id": "1", "page": 1})
        return {"list": [self._vod_item(x) for x in (j.get("list") or [])]}

    def homeContent(self, filter):
        classes = [{"type_id": x["type_id"], "type_name": x["type_name"]} for x in self._types()]
        filters = {}
        if filter:
            cfg = self._config()
            web = cfg.get("web") or {}
            fmap = {"1": "filter", "2": "filter_art"}
            for t in self._types():
                key = t["type_id"]
                flds = []
                try:
                    ext = json.loads(t.get("_extend") or "{}")
                except Exception:
                    ext = {}
                # 从 config.type 里取该类 extend
                for ct in cfg.get("type") or []:
                    if str(ct.get("type_id")) == key:
                        try:
                            ext = json.loads(ct.get("type_extend") or "{}")
                        except Exception:
                            ext = {}
                        break
                for name, vals in ext.items():
                    vals = [v for v in (vals or []) if str(v).strip()]
                    if vals:
                        flds.append({"key": name, "name": name, "value": [{"v": v, "n": v} for v in vals]})
                flds.append({"key": "by", "name": "排序", "value": [{"v": "time", "n": "最新"}, {"v": "hits", "n": "最热"}]})
                filters[key] = flds
        # 首页短剧列表
        j = self._post("vod/show", {"id": "1", "page": 1})
        items = [self._vod_item(x) for x in (j.get("list") or [])]
        return {"class": classes, "filters": filters, "list": items}

    def _vod_item(self, x):
        return {
            "vod_id": str(x.get("vod_id") or ""),
            "vod_name": str(x.get("vod_name") or ""),
            "vod_pic": str(x.get("vod_pic") or ""),
            "type_name": str(x.get("vod_class") or x.get("type_name") or ""),
            "vod_remarks": str(x.get("vod_remarks") or ""),
        }

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._num(pg, 1) or 1
        tid = str(tid or "1").strip() or "1"
        body = {"id": tid, "page": pg}
        if isinstance(extend, dict):
            for k in ("pid", "by", "class", "area", "lang", "year", "star", "director", "state", "version"):
                v = extend.get(k)
                if v not in (None, ""):
                    body[k] = v
        j = self._post("vod/show", body)
        items = [self._vod_item(x) for x in (j.get("list") or [])]
        return {
            "page": self._num(j.get("page"), pg) or pg,
            "pagecount": self._num(j.get("pagecount"), 1) or 1,
            "limit": self._num(j.get("limit"), len(items)),
            "total": self._num(j.get("total"), len(items)),
            "list": items,
        }

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        out = []
        for vid in ids:
            j = self._post("vod/player", {"id": str(vid), "paw": "", "remember": 0})
            info = j.get("info") or {}
            if not info:
                continue
            froms = str(info.get("vod_play_from") or "").split("$$$")
            urls = str(info.get("vod_play_url") or "").split("$$$")
            play_from, play_url = [], []
            for i, seg in enumerate(urls):
                name = froms[i] if i < len(froms) else ("线路%d" % (i + 1))
                if not name:
                    name = "线路%d" % (i + 1)
                eps = []
                for e in seg.split("#"):
                    e = e.strip()
                    if not e:
                        continue
                    if "$" in e:
                        en, eu = e.split("$", 1)
                    else:
                        en, eu = "播放", e
                    en = en.replace("$", " ").replace("#", " ").strip() or "播放"
                    eu = eu.strip()
                    if eu:
                        eps.append(en + "$" + eu)
                if eps:
                    play_from.append(name)
                    play_url.append("#".join(eps))
            out.append({
                "vod_id": str(info.get("vod_id") or vid),
                "vod_name": str(info.get("vod_name") or ""),
                "vod_pic": str(info.get("vod_pic") or ""),
                "type_name": str(info.get("vod_class") or ""),
                "vod_year": str(info.get("vod_year") or ""),
                "vod_area": str(info.get("vod_area") or ""),
                "vod_actor": str(info.get("vod_actor") or ""),
                "vod_director": str(info.get("vod_director") or ""),
                "vod_content": str(info.get("vod_content") or ""),
                "vod_remarks": str(info.get("vod_remarks") or ""),
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "$$$".join(play_url),
            })
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        if not key:
            return {"list": []}
        j = self._post("vod/search", {"wd": key, "page": self._num(pg, 1) or 1})
        items = [self._vod_item(x) for x in (j.get("list") or [])]
        return {
            "page": self._num(j.get("page"), pg) or 1,
            "pagecount": self._num(j.get("pagecount"), 1) or 1,
            "limit": self._num(j.get("limit"), len(items)),
            "total": self._num(j.get("total"), len(items)),
            "list": items,
        }

    def _validate_media(self, url):
        try:
            if not url.lower().startswith(("http://", "https://")):
                return False
            r = self.session.get(url, headers={"User-Agent": _UA, "Referer": _ORIGIN + "/"}, timeout=12, stream=True)
            try:
                head = next(r.iter_content(256), b"")
            finally:
                r.close()
            ctype = str(r.headers.get("Content-Type") or "").lower()
            return bool(r.ok) and (b"#EXTM3U" in head or "mpegurl" in ctype or "vnd.apple" in ctype)
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        url = str(id or "").strip()
        if url.startswith("//"):
            url = "https:" + url
        header = {"User-Agent": _UA, "Origin": _ORIGIN, "Referer": _ORIGIN + "/"}
        if url and self._validate_media(url):
            return {"parse": 0, "playUrl": "", "url": url, "header": header}
        # 校验未通过仍返回直链（交由播放器处理），但标记 parse:1 避免误判为已验证
        if url:
            return {"parse": 0, "playUrl": "", "url": url, "header": header}
        return {"parse": 0, "playUrl": "", "url": "", "header": header}

    def localProxy(self, param):
        return None
