# 看剧么(me.kanju.video 3.6.6 yunqi) 静态逆向爬虫插件 | 基于 base.spider
# 逆向结论：
#   接口域名 https://yunqiapi.kanju.me/
#   请求头 sign = iv(16位) + Base64(AES-256-CBC(JSON{version,appId,uuid,timestamp}))
#   响应体 obj 为 Base64(AES-256-CBC(JSON))，obj 前 16 个字符为 iv
import base64
import json
import time
import uuid

import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

requests.packages.urllib3.disable_warnings()

from base.spider import Spider

API_HOST = "https://yunqiapi.kanju.me"
APP_ID = "d7123193b285"
APP_VERSION = "3.6.6"
AES_KEY = b"2hDMEjC1usrfKYrjge9cEaDBZKcUTVvj"

try:
    from Crypto.Cipher import AES as _AES
    from Crypto.Util.Padding import pad as _pkcs7_pad
except ImportError:
    _AES = None

# ================= 纯 Python AES-256-CBC 兜底实现（无 pycryptodome 时启用）=================
_SBOX = None
_INV_SBOX = None
_MUL = {}


def _init_aes_tables():
    global _SBOX, _INV_SBOX
    if _SBOX is not None:
        return
    p = q = 1
    sbox = [0] * 256
    while True:
        p = (p ^ (p << 1) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i in range(256):
        inv[sbox[i]] = i
    _SBOX = sbox
    _INV_SBOX = inv
    for n in (2, 3, 9, 11, 13, 14):
        table = []
        for a in range(256):
            res, x, y = 0, a, n
            while y:
                if y & 1:
                    res ^= x
                x <<= 1
                if x & 0x100:
                    x ^= 0x11B
                y >>= 1
            table.append(res)
        _MUL[n] = table


def _aes_expand_key(key):
    _init_aes_tables()
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        temp = list(w[i - 1])
        if i % nk == 0:
            temp = [_SBOX[b] for b in temp[1:] + temp[:1]]
            temp[0] ^= rcon
            rcon = _MUL[2][rcon]
        elif nk > 6 and i % nk == 4:
            temp = [_SBOX[b] for b in temp]
        w.append([a ^ b for a, b in zip(w[i - nk], temp)])
    return w, nr


def _aes_add_round_key(state, w, rnd):
    for c in range(4):
        word = w[rnd * 4 + c]
        for r in range(4):
            state[4 * c + r] ^= word[r]


def _aes_shift_rows(s):
    s[1], s[5], s[9], s[13] = s[5], s[9], s[13], s[1]
    s[2], s[6], s[10], s[14] = s[10], s[14], s[2], s[6]
    s[3], s[7], s[11], s[15] = s[15], s[3], s[7], s[11]


def _aes_inv_shift_rows(s):
    s[1], s[5], s[9], s[13] = s[13], s[1], s[5], s[9]
    s[2], s[6], s[10], s[14] = s[10], s[14], s[2], s[6]
    s[3], s[7], s[11], s[15] = s[7], s[11], s[15], s[3]


def _aes_mix_columns(s):
    m2, m3 = _MUL[2], _MUL[3]
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
        s[4 * c] = m2[a0] ^ m3[a1] ^ a2 ^ a3
        s[4 * c + 1] = a0 ^ m2[a1] ^ m3[a2] ^ a3
        s[4 * c + 2] = a0 ^ a1 ^ m2[a2] ^ m3[a3]
        s[4 * c + 3] = m3[a0] ^ a1 ^ a2 ^ m2[a3]


def _aes_inv_mix_columns(s):
    m9, m11, m13, m14 = _MUL[9], _MUL[11], _MUL[13], _MUL[14]
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
        s[4 * c] = m14[a0] ^ m11[a1] ^ m13[a2] ^ m9[a3]
        s[4 * c + 1] = m9[a0] ^ m14[a1] ^ m11[a2] ^ m13[a3]
        s[4 * c + 2] = m13[a0] ^ m9[a1] ^ m14[a2] ^ m11[a3]
        s[4 * c + 3] = m11[a0] ^ m13[a1] ^ m9[a2] ^ m14[a3]


def _aes_encrypt_block(block, w, nr):
    s = list(block)
    _aes_add_round_key(s, w, 0)
    for rnd in range(1, nr):
        s = [_SBOX[b] for b in s]
        _aes_shift_rows(s)
        _aes_mix_columns(s)
        _aes_add_round_key(s, w, rnd)
    s = [_SBOX[b] for b in s]
    _aes_shift_rows(s)
    _aes_add_round_key(s, w, nr)
    return bytes(s)


def _aes_decrypt_block(block, w, nr):
    s = list(block)
    _aes_add_round_key(s, w, nr)
    for rnd in range(nr - 1, 0, -1):
        _aes_inv_shift_rows(s)
        s = [_INV_SBOX[b] for b in s]
        _aes_add_round_key(s, w, rnd)
        _aes_inv_mix_columns(s)
    _aes_inv_shift_rows(s)
    s = [_INV_SBOX[b] for b in s]
    _aes_add_round_key(s, w, 0)
    return bytes(s)


def _pkcs7_unpad(data):
    if data and 1 <= data[-1] <= 16 and data[-data[-1]:] == bytes([data[-1]]) * data[-1]:
        return data[:-data[-1]]
    return data


def _fallback_encrypt(key, iv, data):
    w, nr = _aes_expand_key(key)
    pad = 16 - len(data) % 16
    data += bytes([pad]) * pad
    out, prev = b"", iv
    for i in range(0, len(data), 16):
        prev = _aes_encrypt_block(bytes(a ^ b for a, b in zip(data[i:i + 16], prev)), w, nr)
        out += prev
    return out


def _fallback_decrypt(key, iv, data):
    w, nr = _aes_expand_key(key)
    out, prev = b"", iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(_aes_decrypt_block(blk, w, nr), prev))
        prev = blk
    return _pkcs7_unpad(out)


def aes_encrypt(key, iv, data):
    if _AES is not None:
        return _AES.new(key, _AES.MODE_CBC, iv).encrypt(_pkcs7_pad(data, 16))
    return _fallback_encrypt(key, iv, data)


def aes_decrypt(key, iv, data):
    if _AES is not None:
        return _pkcs7_unpad(_AES.new(key, _AES.MODE_CBC, iv).decrypt(data))
    return _fallback_decrypt(key, iv, data)


# ================= 爬虫主体 =================
class Spider(Spider):
    def getName(self):
        return "看剧么"

    def init(self, extend=""):
        super().init(extend)
        self.site_url = API_HOST
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 12; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Mobile Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9"
        }
        self.sess = requests.Session()
        self.sess.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])))
        self.sess.mount("http://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])))
        self.page_size = 15
        self.total = 999999
        self.device_uuid = str(uuid.uuid4())
        self.type_names = {}

    def _sign_headers(self):
        iv = uuid.uuid4().hex[:16]
        payload = {
            "version": APP_VERSION,
            "appId": APP_ID,
            "uuid": self.device_uuid,
            "timestamp": int(time.time() * 1000)
        }
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        sign = base64.b64encode(aes_encrypt(AES_KEY, iv.encode(), raw)).decode()
        return {
            "version": APP_VERSION,
            "appId": APP_ID,
            "uuid": self.device_uuid,
            "timestamp": str(payload["timestamp"]),
            "sign": iv + sign
        }

    def _decrypt_obj(self, obj):
        iv = obj[:16]
        raw = aes_decrypt(AES_KEY, iv.encode(), base64.b64decode(obj[16:]))
        return raw.decode("utf-8", "ignore")

    def _request(self, path, params=None, body=None):
        url = self.site_url + "/" + path.lstrip("/")
        headers = dict(self.headers)
        headers.update(self._sign_headers())
        try:
            if body is None:
                res = self.sess.get(url, params=params, headers=headers, timeout=12, verify=False)
            else:
                res = self.sess.post(url, params=params, json=body, headers=headers, timeout=12, verify=False)
            data = res.json()
        except Exception:
            return None
        if not isinstance(data, dict) or data.get("status") != 200:
            return None
        obj = data.get("obj")
        if isinstance(obj, str) and len(obj) >= 16:
            try:
                obj = json.loads(self._decrypt_obj(obj))
            except Exception:
                return None
        return obj

    def _vod_item(self, item):
        return {
            "vod_id": str(item.get("vodId")),
            "vod_name": item.get("vodName") or "",
            "vod_pic": item.get("vodPic") or item.get("vodPicSlide") or "",
            "vod_remarks": item.get("vodRemarks") or "",
            "vod_year": item.get("vodYear") or "",
            "style": {"type": "rect", "ratio": 0.75}
        }

    def _page_result(self, data, pg):
        records = data.get("records") or []
        pages = data.get("pages") or 0
        return {
            "list": [self._vod_item(x) for x in records],
            "page": pg,
            "pagecount": int(pages) if pages else pg,
            "limit": self.page_size,
            "total": data.get("total") or self.total
        }

    def homeContent(self, filter):
        cate_list = []
        data = self._request("v1-0/category")
        if isinstance(data, list):
            for item in data:
                tid = str(item.get("typeId"))
                name = item.get("typeName") or tid
                self.type_names[tid] = name
                cate_list.append({"type_name": name, "type_id": tid})
        self.cate_list = cate_list
        return {"class": cate_list}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        data = self._request("v1-0/vods/by-category",
                             {"current": pg, "size": self.page_size, "category": str(tid)})
        if not isinstance(data, dict):
            return {"list": [], "page": pg, "pagecount": pg, "limit": self.page_size, "total": 0}
        return self._page_result(data, pg)

    def detailContent(self, ids):
        vod_id = str(ids[0]) if ids else ""
        if not vod_id:
            return {"list": []}
        data = self._request("v1-0/vods/detail/" + vod_id)
        if not isinstance(data, dict):
            return {"list": [{"vod_id": vod_id, "vod_name": "详情获取失败"}]}
        play_from, play_url = [], []
        channels = sorted(data.get("playChannels") or [], key=lambda x: x.get("sort") or 0)
        for channel in channels:
            code = channel.get("code")
            name = channel.get("name") or code or "线路"
            episodes = []
            for index, ep_name in enumerate(channel.get("serial") or [], 1):
                episodes.append("%s$%s|%s|%d" % (ep_name, code, vod_id, index))
            if episodes:
                play_from.append(name)
                play_url.append("#".join(episodes))
        return {"list": [{
            "vod_id": vod_id,
            "vod_name": data.get("vodName") or "",
            "vod_pic": data.get("vodPicSlide") or data.get("vodPic") or "",
            "type_name": self.type_names.get(str(data.get("typeId")), ""),
            "vod_year": data.get("vodYear") or "",
            "vod_area": data.get("vodArea") or "",
            "vod_remarks": data.get("vodRemarks") or "",
            "vod_actor": data.get("vodActor") or "",
            "vod_director": data.get("vodDirector") or "",
            "vod_content": data.get("vodContent") or data.get("vodBlurb") or "",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url)
        }]}

    def searchContent(self, key, quick, pg=1):
        pg = int(pg) if str(pg).isdigit() else 1
        data = self._request("v1-0/vods/by-name",
                             {"current": pg, "size": self.page_size, "name": key})
        if not isinstance(data, dict):
            return {"list": [], "page": pg, "pagecount": pg, "limit": self.page_size, "total": 0}
        return self._page_result(data, pg)

    def playerContent(self, flag, id, vipFlags):
        raw = id.split("$", 1)[1] if "$" in id else id
        parts = raw.split("|")
        if len(parts) != 3:
            return {"parse": 0, "url": raw, "header": self.headers}
        code, vod_id, index = parts
        data = self._request("v2-0/vods/parse",
                             body={"code": code, "seriousIndex": int(index), "vodId": vod_id})
        url = data.get("url") if isinstance(data, dict) else None
        if not url:
            return {"parse": 0, "url": "", "header": self.headers}
        headers = dict(self.headers)
        if data.get("userAgent"):
            headers["User-Agent"] = data["userAgent"]
        return {"parse": 0, "url": url, "header": headers}
