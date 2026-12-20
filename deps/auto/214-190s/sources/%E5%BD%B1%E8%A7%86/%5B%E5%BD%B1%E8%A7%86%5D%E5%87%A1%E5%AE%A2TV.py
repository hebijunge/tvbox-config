#!/usr/bin/python
import base64
import hashlib
import json
import time
from urllib.parse import urlparse
import requests
from base.spider import Spider

try:
    from Crypto.Cipher import AES as _AES
except Exception:
    _AES = None

_SBOX = None
_INV = None

_DEFAULT_CLASS = [
    {"type_id": "6", "type_name": "电影"},
    {"type_id": "5", "type_name": "电视剧"},
    {"type_id": "7", "type_name": "动漫"},
    {"type_id": "4", "type_name": "综艺"},
    {"type_id": "9", "type_name": "短剧"},
    {"type_id": "8", "type_name": "纪录片"},
    {"type_id": "11", "type_name": "电影解说"},
]

_ORDER = [("new", "最新"), ("last_update", "最近更新"), ("hot", "最热")]

_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"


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


def _shift(st):
    out = [0] * 16
    for c in range(4):
        for r in range(4):
            out[r + 4 * c] = st[r + 4 * ((c + r) % 4)]
    return out


def _mix(st):
    out = [0] * 16
    for c in range(4):
        a = st[4 * c:4 * c + 4]
        out[4 * c] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
        out[4 * c + 1] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
        out[4 * c + 2] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
        out[4 * c + 3] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)
    return out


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


def _blk_enc(block, rks):
    box, _ = _tbl()
    st = _xor(list(block), rks[0])
    for r in range(1, 10):
        st = _xor(_mix(_shift([box[b] for b in st])), rks[r])
    st = _shift([box[b] for b in st])
    return bytes(_xor(st, rks[10]))


def _blk_dec(block, rks):
    _, inv = _tbl()
    st = _xor(list(block), rks[10])
    for r in range(9, 0, -1):
        st = _inv_mix(_xor([inv[b] for b in _inv_shift(st)], rks[r]))
    st = _xor([inv[b] for b in _inv_shift(st)], rks[0])
    return bytes(st)


def _pure_enc(data, key):
    rks = _expand(key)
    pad = 16 - len(data) % 16
    raw = data + bytes([pad]) * pad
    return b"".join(_blk_enc(raw[i:i + 16], rks) for i in range(0, len(raw), 16))


def _pure_dec(data, key):
    rks = _expand(key)
    raw = b"".join(_blk_dec(data[i:i + 16], rks) for i in range(0, len(data), 16))
    pad = raw[-1] if raw else 0
    if 0 < pad <= 16 and raw[-pad:] == bytes([pad]) * pad:
        raw = raw[:-pad]
    return raw


def _ecb_encrypt(data, key):
    if _AES is not None:
        pad = 16 - len(data) % 16
        return _AES.new(key, _AES.MODE_ECB).encrypt(data + bytes([pad]) * pad)
    return _pure_enc(data, key)


def _ecb_decrypt(data, key):
    if _AES is not None:
        raw = _AES.new(key, _AES.MODE_ECB).decrypt(data)
        pad = raw[-1] if raw else 0
        if 0 < pad <= 16 and raw[-pad:] == bytes([pad]) * pad:
            raw = raw[:-pad]
        return raw
    return _pure_dec(data, key)


class Spider(Spider):
    _CACHE = {}

    def getName(self):
        return "凡客TV"

    def init(self, extend=""):
        self.name = "凡客TV"
        self.host = "https://fktv.me"
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    h = str(cfg.get("host") or "").strip()
                    if h.startswith("http"):
                        self.host = h.rstrip("/")
                elif s.startswith("http"):
                    self.host = s.rstrip("/")
            except Exception:
                pass
        self.ua = _UA
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._key = b"9ed1a661a6ab787a"
        site = urlparse(self.host).netloc or "fktv.me"
        self._site = site
        self._did = hashlib.md5(("fktv|" + site).encode("utf-8")).hexdigest()

    def _api(self, ep, data=None):
        try:
            env = {
                "deviceId": self._did,
                "token": "",
                "domain": self._site,
                "referer": self.host + "/",
                "user_agent": self.ua,
                "shareCode": "",
                "channel": "",
                "ip": "",
                "data": data or {},
            }
            raw = json.dumps(env, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            body = base64.b64encode(_ecb_encrypt(raw, self._key)).decode("ascii")
            hdr = {
                "version": "1.0",
                "deviceType": "pc",
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "shareCode": "",
                "channel": "",
                "ip": "",
                "Content-Type": "application/octet-stream",
                "Origin": self.host,
                "Referer": self.host + "/",
            }
            r = self.session.post(self.host + "/ysapi/" + ep.lstrip("/"), data=body, headers=hdr, timeout=15, proxies=self.session.proxies or None)
            return self._open(r.text)
        except Exception:
            return {}

    def _open(self, text):
        t = (text or "").strip()
        if not t:
            return {}
        if t[0] in "{[":
            try:
                return json.loads(t)
            except Exception:
                return {}
        try:
            raw = _ecb_decrypt(base64.b64decode(t), self._key)
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def _num(self, v, dft=0):
        try:
            return int(str(v).strip())
        except Exception:
            return dft

    def _pg(self, pg):
        n = self._num(pg, 1)
        return n if n > 0 else 1

    def _ext(self, extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    def _vod(self, v):
        pic = str(v.get("img_x_source") or v.get("img_x") or v.get("img_y_source") or "")
        remark = ""
        score = str(v.get("score") or "").strip()
        if score and score.replace(".", "", 1).strip("0"):
            remark = score
        if not remark:
            remark = str(v.get("release_at") or "").strip()
        return {
            "vod_id": str(v.get("id") or ""),
            "vod_name": str(v.get("name") or ""),
            "vod_pic": pic,
            "vod_remarks": remark,
        }

    def _meta(self):
        cache = type(self)._CACHE
        if cache.get("meta_exp", 0) > time.time() and cache.get("class"):
            return cache["class"], cache["filters"]
        d = self._api("movie/filter", {})
        groups = d.get("data") if isinstance(d.get("data"), list) else []
        cats, years, langs = [], [], []
        for g in groups:
            if not isinstance(g, list) or not g or not isinstance(g[0], dict):
                continue
            code = str(g[0].get("code") or "")
            vals = [x for x in g if isinstance(x, dict) and str(x.get("value") or "").strip()]
            if code == "cat_id":
                cats = vals
            elif code == "year":
                years = vals
            elif code == "language":
                langs = vals
        cls = [{"type_id": str(x.get("value")), "type_name": str(x.get("name") or "")} for x in cats] or list(_DEFAULT_CLASS)
        filters = {}
        if years or langs:
            yopt = [{"n": "全部", "v": ""}] + [{"n": str(x.get("name") or ""), "v": str(x.get("value"))} for x in years]
            lopt = [{"n": "全部", "v": ""}] + [{"n": str(x.get("name") or ""), "v": str(x.get("value"))} for x in langs]
            oopt = [{"n": n, "v": v} for v, n in _ORDER]
            for c in cls:
                filters[c["type_id"]] = [
                    {"key": "year", "name": "年份", "value": yopt},
                    {"key": "language", "name": "语言", "value": lopt},
                    {"key": "order", "name": "排序", "value": oopt},
                ]
        if cls:
            cache["class"] = cls
            cache["filters"] = filters
            cache["meta_exp"] = time.time() + 1800
        return cls, filters

    def _home(self):
        cache = type(self)._CACHE
        if cache.get("home_exp", 0) > time.time() and cache.get("home"):
            return cache["home"]
        d = self._api("movie/home", {})
        data = d.get("data") if isinstance(d.get("data"), dict) else {}
        raw = []
        if isinstance(data.get("new_items"), list):
            raw.extend(data["new_items"])
        for key in ("main_block", "other_block", "playlists"):
            for b in data.get(key) or []:
                if isinstance(b, dict) and isinstance(b.get("items"), list):
                    raw.extend(b["items"])
        out, seen = [], set()
        for v in raw:
            if not isinstance(v, dict):
                continue
            vid = str(v.get("id") or v.get("movie_id") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            out.append(self._vod(v))
            if len(out) >= 60:
                break
        if out:
            cache["home"] = out
            cache["home_exp"] = time.time() + 600
        return out

    def _list(self, d, pg):
        body = d.get("data") if isinstance(d.get("data"), dict) else {}
        items = body.get("data") if isinstance(body.get("data"), list) else []
        last = self._num(body.get("last_page"), 0)
        limit = self._num(body.get("page_size"), 20) or 20
        total = self._num(body.get("total"), 0)
        pagecount = last if last > 0 else 1
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": limit,
            "total": total,
            "list": [self._vod(v) for v in items if isinstance(v, dict)],
        }

    def homeContent(self, filter):
        cls, filters = self._meta()
        return {"class": cls, "filters": filters, "list": self._home()}

    def homeVideoContent(self):
        return {"list": self._home()}

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._pg(pg)
        ext = self._ext(extend)
        tid = str(tid).strip() if tid is not None else ""
        if not tid.isdigit():
            tid = "6"
        payload = {"keywords": "", "cat_id": tid, "page": pg, "page_size": 20}
        for k in ("year", "language", "order"):
            val = str(ext.get(k) or "").strip()
            if val:
                payload[k] = val
        return self._list(self._api("movie/search", payload), pg)

    def detailContent(self, ids):
        mid = ""
        if isinstance(ids, (list, tuple)):
            mid = str(ids[0]) if ids else ""
        elif ids is not None:
            mid = str(ids)
        mid = mid.strip()
        if not mid:
            return {"list": []}
        d = self._api("movie/detail", {"id": mid})
        v = d.get("data") if isinstance(d.get("data"), dict) else {}
        if not v:
            return {"list": []}
        links = [x for x in (v.get("links") or []) if isinstance(x, dict) and x.get("id")]
        if not links and v.get("link_id"):
            links = [{"id": v.get("link_id"), "name": "正片"}]
        pls = [x for x in (v.get("play_links") or []) if isinstance(x, dict) and x.get("m3u8_url")]
        pls.sort(key=lambda x: str(x.get("id") or ""))
        froms, urls = [], []
        for l in pls:
            line = str(l.get("id") or "")
            eps = []
            for i, lk in enumerate(links):
                nm = str(lk.get("name") or "").strip()
                if len(links) > 1 and nm.isdigit() and len(nm) <= 4:
                    nm = "第%s集" % nm
                if not nm:
                    nm = "第%d集" % (i + 1)
                nm = nm.replace("$", " ").replace("#", " ")
                eps.append("%s$%s|%s|%s" % (nm, mid, lk.get("id"), line))
            froms.append(str(l.get("name") or line))
            urls.append("#".join(eps))
        vod = {
            "vod_id": mid,
            "vod_name": str(v.get("name") or ""),
            "vod_pic": str(v.get("img_x_source") or v.get("img_x") or ""),
            "vod_year": str(v.get("release_at") or ""),
            "vod_area": str(v.get("area") or ""),
            "vod_actor": str(v.get("actor") or ""),
            "vod_director": str(v.get("director") or ""),
            "vod_content": str(v.get("description") or v.get("name") or ""),
            "type_name": str(v.get("categories") or ""),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        score = str(v.get("score") or "").strip()
        if score and score.replace(".", "", 1).strip("0"):
            vod["vod_score"] = score
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        pg = self._pg(pg)
        k = str(key or "").strip()
        if not k:
            return self._list({}, pg)
        return self._list(self._api("movie/search", {"keywords": k, "page": pg, "page_size": 20}), pg)

    def _validate_media(self, url):
        try:
            if not url.lower().startswith(("http://", "https://")):
                return False
            r = self.session.get(url, headers=self.headers, timeout=12, stream=True, proxies=self.session.proxies or None)
            try:
                head = next(r.iter_content(256), b"")
            finally:
                r.close()
            ctype = str(r.headers.get("Content-Type") or "").lower()
            return bool(r.ok) and (b"#EXTM3U" in head or "mpegurl" in ctype)
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        url = ""
        parts = raw.split("|")
        if len(parts) == 3:
            mid, lid, line = parts
            d = self._api("movie/detail", {"id": mid, "link_id": lid})
            v = d.get("data") if isinstance(d.get("data"), dict) else {}
            pls = [x for x in (v.get("play_links") or []) if isinstance(x, dict) and x.get("m3u8_url")]
            for x in pls:
                if str(x.get("id") or "") == line:
                    url = str(x.get("m3u8_url") or "")
                    break
            if not url and pls:
                url = str(pls[0].get("m3u8_url") or "")
        elif raw.lower().startswith(("http://", "https://")):
            url = raw
        if url.startswith("//"):
            url = "https:" + url
        if url and not url.lower().startswith(("http://", "https://")):
            url = self.host + "/" + url.lstrip("/")
        header = json.dumps(self.headers)
        if url and self._validate_media(url):
            return {"parse": 0, "url": url, "header": header}
        return {"parse": 1, "url": url, "header": header}
