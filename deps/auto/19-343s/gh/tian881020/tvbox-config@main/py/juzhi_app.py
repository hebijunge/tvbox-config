# -*- coding: utf-8 -*-
"""橘汁APP TVBox 源 (2026-12-18 自写实测)
proto/v5 接口: 动态RSA密钥 + AES参数加密 + protobuf 解析; 线路经 videoUsableUrl 取直链。
规格: 单文件 Spider 五接口+契约方法; 首页快照(base64+zlib)秒开+后台刷新;
Redmi Turbo 3 移动UA; 单请求5s/总时限12s; 失败显示原因不空白; 成功才缓存。
"""
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import zlib
import random
import uuid
# 纯Python AES(FIPS-197), S盒代数生成, 无第三方依赖
import os


def _aes_gf_mul(a, b):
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


def _aes_sbox_val(x):
    inv = 0
    if x:
        inv, base, exp = 1, x, 254
        while exp:
            if exp & 1:
                inv = _aes_gf_mul(inv, base)
            base = _aes_gf_mul(base, base)
            exp >>= 1
    s = inv
    for i in range(1, 5):
        s ^= ((inv << i) | (inv >> (8 - i))) & 0xff
    return (s ^ 0x63) & 0xff


_AES_SBOX = [_aes_sbox_val(i) for i in range(256)]
_AES_INV_SBOX = [0] * 256
for _i, _v in enumerate(_AES_SBOX):
    _AES_INV_SBOX[_v] = _i
_AES_RCON = [1]
for _i in range(13):
    _AES_RCON.append(_aes_gf_mul(_AES_RCON[-1], 2))


def _aes_expand(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[i * 4:(i + 1) * 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [_AES_SBOX[t[1]] ^ _AES_RCON[i // nk - 1],
                 _AES_SBOX[t[2]], _AES_SBOX[t[3]], _AES_SBOX[t[0]]]
        elif nk > 6 and i % nk == 4:
            t = [_AES_SBOX[c] for c in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _aes_add(s, w, r):
    for c in range(4):
        for row in range(4):
            s[c * 4 + row] ^= w[r * 4 + c][row]


def _aes_shift(s, inv=False):
    t = list(s)
    for row in range(4):
        for c in range(4):
            src = (c - row) % 4 if inv else (c + row) % 4
            s[c * 4 + row] = t[src * 4 + row]


def _aes_mix(s, inv=False):
    coef = (14, 11, 13, 9) if inv else (2, 3, 1, 1)
    for c in range(4):
        a = s[c * 4:c * 4 + 4]
        for row in range(4):
            s[c * 4 + row] = (
                _aes_gf_mul(a[row], coef[0]) ^ _aes_gf_mul(a[(row + 1) % 4], coef[1]) ^
                _aes_gf_mul(a[(row + 2) % 4], coef[2]) ^ _aes_gf_mul(a[(row + 3) % 4], coef[3]))


def _aes_encrypt_block(block, key):
    w, nr = _aes_expand(key)
    s = list(block)
    _aes_add(s, w, 0)
    for r in range(1, nr):
        s = [_AES_SBOX[b] for b in s]
        _aes_shift(s)
        _aes_mix(s)
        _aes_add(s, w, r)
    s = [_AES_SBOX[b] for b in s]
    _aes_shift(s)
    _aes_add(s, w, nr)
    return bytes(s)


def _aes_decrypt_block(block, key):
    w, nr = _aes_expand(key)
    s = list(block)
    _aes_add(s, w, nr)
    for r in range(nr - 1, 0, -1):
        _aes_shift(s, inv=True)
        s = [_AES_INV_SBOX[b] for b in s]
        _aes_add(s, w, r)
        _aes_mix(s, inv=True)
    _aes_shift(s, inv=True)
    s = [_AES_INV_SBOX[b] for b in s]
    _aes_add(s, w, 0)
    return bytes(s)


def _aes_pad(data):
    n = 16 - len(data) % 16
    return data + bytes([n]) * n


def _aes_unpad(data):
    n = data[-1] if data else 0
    return data[:-n] if 1 <= n <= 16 else data


def _aes_ecb_encrypt(data, key):
    data = _aes_pad(data)
    return b"".join(_aes_encrypt_block(data[i:i + 16], key)
                    for i in range(0, len(data), 16))


def _aes_ecb_decrypt(data, key):
    return _aes_unpad(b"".join(_aes_decrypt_block(data[i:i + 16], key)
                               for i in range(0, len(data), 16)))


def _aes_cbc_encrypt(data, key, iv):
    data = _aes_pad(data)
    out, prev = b"", iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        prev = _aes_encrypt_block(blk, key)
        out += prev
    return out

try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        try:
            from base import Spider as _Base
        except Exception:
            class _Base(object):
                pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3 Build/UKQ1.230804.001) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36")
SNAP_B64 = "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"
CATS = [('20', '[影视]电影'), ('21', '[影视]剧集'), ('22', '[影视]综艺'), ('23', '[动漫]动漫'), ('24', '[短剧]短剧'), ('25', '[直播]直播'), ('26', '[短剧]漫剧')]
FILTERS = {'20': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}], '21': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}], '22': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}], '23': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}], '24': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}], '26': [{'key': 'class', 'name': '类型', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '动作', 'v': '动作'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '战争', 'v': '战争'}, {'n': '动画', 'v': '动画'}]}, {'key': 'area', 'name': '地区', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '大陆', 'v': '大陆'}, {'n': '香港', 'v': '香港'}, {'n': '台湾', 'v': '台湾'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}]}, {'key': 'year', 'name': '年份', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '2026', 'v': '2026'}, {'n': '2025', 'v': '2025'}, {'n': '2024', 'v': '2024'}, {'n': '2023', 'v': '2023'}]}, {'key': 'sort', 'name': '排序', 'init': '最新', 'value': [{'n': '最新', 'v': '最新'}, {'n': '最热', 'v': '最热'}]}]}
_BAN = ("未成年", "偷拍", "乱伦", "幼齿", "儿童色情", "恋童")


def _clean(value):
    text = _html.unescape(str(value if value is not None else ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _banned(name):
    return any(w in str(name or "") for w in _BAN)


def _page_num(pg):
    try:
        return max(1, int(pg))
    except Exception:
        return 1


class Spider(_Base):
    NAME = "橘汁APP"
    HOST = "http://202.189.6.51:18004"
    PAGE_SIZE = 20

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = self.HOST
        self._cache = {}
        self._lock = threading.Lock()
        self._snap = None
        self._meta = {}

    # ---- 契约方法 ----
    def getName(self):
        return self.NAME

    def init(self, extend=""):
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "")
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("http"):
                host = text
            else:
                try:
                    obj = json.loads(text)
                    if isinstance(obj, dict):
                        host = str(obj.get("host") or "")
                except Exception:
                    host = ""
        if host.startswith("http"):
            self.host = host.rstrip("/")
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv|mpd|mp3|m4a|aac|ogg)(\?|#|$)",
                              str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def destroy(self):
        self._cache.clear()
        return None

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def localProxy(self, param):
        return [404, "text/plain; charset=utf-8", b"", {}]

    def proxy(self, params):
        return [404, "text/plain; charset=utf-8", b"", {}]

    # ---- 网络: 单请求5s, 总时限由 deadline 控制, urllib 兜底 ----
    def _request(self, method, url, headers=None, data=None, json_body=None,
                 params=None, deadline=None):
        last = None
        for attempt in range(2):
            try:
                return self._request_once(method, url, headers, data,
                                          json_body, params, deadline)
            except IOError:
                raise
            except Exception as e:
                last = e
                if deadline and deadline - time.time() < 2.0:
                    break
        raise IOError("网络请求失败:%s" % str(last)[:60])

    def _request_once(self, method, url, headers=None, data=None, json_body=None,
                      params=None, deadline=None):
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        remain = (deadline - time.time()) if deadline else 5.0
        if remain < 0.6:
            raise IOError("请求超时(总时限12s)")
        timeout = min(5.0, remain)
        hdrs = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if headers:
            hdrs.update(headers)
        if requests is not None:
            resp = requests.request(method, url, headers=hdrs, data=data,
                                    json=json_body, timeout=timeout)
            if resp.status_code < 200 or resp.status_code >= 300:
                raise IOError("HTTP %s" % resp.status_code)
            return resp.content
        body = data
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        if isinstance(body, str):
            body = body.encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            raise IOError("HTTP %s" % e.code)

    def _get_bytes(self, url, headers=None, deadline=None, cache_ttl=300):
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < cache_ttl:
            return hit[1]
        raw = self._request("GET", url, headers=headers, deadline=deadline)
        with self._lock:
            if len(self._cache) > 200:
                self._cache.clear()
            self._cache[url] = (time.time(), raw)
        return raw

    def _get_text(self, url, headers=None, deadline=None, cache_ttl=300):
        return self._get_bytes(url, headers, deadline, cache_ttl).decode("utf-8", "ignore")

    def _get_json(self, url, headers=None, deadline=None, cache_ttl=300):
        text = self._get_text(url, headers, deadline, cache_ttl)
        try:
            return json.loads(text)
        except Exception:
            raise IOError("接口返回非JSON")

    def _post_json(self, url, headers=None, data=None, json_body=None, deadline=None):
        raw = self._request("POST", url, headers=headers, data=data,
                            json_body=json_body, deadline=deadline)
        try:
            return json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            raise IOError("接口返回非JSON")

    # ---- 通用结果组装 ----
    def _card(self, vid, name, pic="", remarks="", ratio=None):
        name = _clean(name)
        if not vid or not name or _banned(name):
            return None
        item = {"vod_id": str(vid), "vod_name": name,
                "vod_pic": str(pic or ""), "vod_remarks": _clean(remarks)}
        if ratio:
            item["style"] = {"type": "rect", "ratio": ratio}
        return item

    @staticmethod
    def _dedupe(items):
        out, seen = [], set()
        for it in items or []:
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                out.append(it)
        return out

    def _result(self, items, page, pagecount=None, total=0):
        items = self._dedupe(items)
        if pagecount is None:
            pagecount = page + 1 if len(items) >= self.PAGE_SIZE else page
        return {"list": items, "page": page, "pagecount": max(page, pagecount),
                "limit": self.PAGE_SIZE, "total": total or len(items)}

    def _fail(self, exc, page=1):
        msg = _clean(str(exc))[:80] or "未知错误"
        item = {"vod_id": "fail", "vod_name": "加载失败:" + msg,
                "vod_pic": "", "vod_remarks": "请稍后重试"}
        return {"list": [item], "page": page, "pagecount": page,
                "limit": self.PAGE_SIZE, "total": 1}

    @staticmethod
    def _extend_dict(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                obj = json.loads(extend)
                return obj if isinstance(obj, dict) else {}
            except Exception:
                return {}
        return {}

    # ---- 首页快照秒开 + 后台刷新 ----
    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(
                    zlib.decompress(base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
            if not self._snap.get("class"):
                self._snap["class"] = [{"type_id": t, "type_name": n} for t, n in CATS]
            self._snap.setdefault("filters", FILTERS)
            self._snap.setdefault("list", [])
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                items = self._refresh_list(time.time() + 12)
                if items:
                    snap["list"] = items[:30]
            except Exception:
                pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or [], "filters": snap.get("filters") or {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        snap = self._snapshot()
        if snap.get("list"):
            return {"list": snap["list"]}
        try:
            return {"list": self._refresh_list(time.time() + 12)[:30]}
        except Exception as e:
            return {"list": self._fail(e)["list"]}

    # ---- 五接口外壳: 失败显示原因 ----
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = _page_num(pg)
        try:
            return self._category(str(tid or ""), page,
                                  self._extend_dict(extend), time.time() + 12)
        except Exception as e:
            return self._fail(e, page)

    def searchContent(self, key, quick=False, pg="1"):
        page = _page_num(pg)
        keyword = _clean(key)
        if not keyword:
            return self._fail("搜索词为空", page)
        try:
            return self._search(keyword, page, time.time() + 12)
        except Exception as e:
            return self._fail(e, page)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        if not vid or vid == "fail":
            return {"list": self._fail("条目无效")["list"]}
        try:
            return {"list": [self._detail(vid, time.time() + 12)]}
        except Exception as e:
            return {"list": self._fail(e)["list"]}

    def playerContent(self, flag, id, vipFlags=None):
        pid = id[0] if isinstance(id, (list, tuple)) and id else id
        try:
            result = self._player(str(flag or ""), str(pid or ""), time.time() + 12)
            if not result.get("url"):
                raise IOError(result.get("msg") or "未取得播放地址")
            result.setdefault("parse", 0)
            result.setdefault("jx", 0)
            if not isinstance(result.get("header"), dict):
                result["header"] = {}
            return result
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "", "header": {},
                    "msg": "加载失败:" + (_clean(str(e))[:80] or "未知错误")}

    def _play(self, url, referer=""):
        url = str(url or "")
        if url.startswith("http://"):
            url = "https://" + url[7:]
        header = {"User-Agent": UA}
        if referer:
            header["Referer"] = referer
        result = {"parse": 0, "jx": 0, "url": url, "header": header}
        if ".m3u8" in url.lower():
            result["format"] = "application/x-mpegURL"
        return result

    def _vod(self, vid, name, pic, remarks, content, play_from, play_url,
             actor="", director="", year="", area="", type_name=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": str(pic or ""),
                "vod_remarks": _clean(remarks), "vod_content": _clean(content),
                "vod_actor": _clean(actor), "vod_director": _clean(director),
                "vod_year": str(year or ""), "vod_area": _clean(area),
                "type_name": type_name, "vod_play_from": play_from,
                "vod_play_url": play_url}

    # 橘汁APP proto/v5 接口: 动态RSA密钥 + AES参数加密 + protobuf响应
    _HOSTS = ["http://202.189.6.51:18004", "http://103.36.167.27:18004"]
    _CONFIG_URL = "https://123-1349250429.cos.ap-shanghai.myqcloud.com/app.txt"
    _PUB_KEY = ("MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50pWFoBkgUqMpKOiW+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtYhTPPC9Hz16qY7rpD6m0d2vr09/UpWQ5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZSY/R8stwJoiitki3gwIDAQAB")
    _DATA_KEY = "OW1WBLFZCLJ0WTNJCDMYEGXWYVP3PT0="
    _DATA_IV = "OC1A06E197EF10CF3F6058CA7A803B5E"
    _COMMON_KEY = "ed5fdsgucxumegqa"
    _dyn = None
    _ready_host = ""

    @staticmethod
    def _der_ne(der):
        def read_len(data, pos):
            length = data[pos]
            pos += 1
            if length & 0x80:
                count = length & 0x7f
                length = int.from_bytes(data[pos:pos + count], "big")
                pos += count
            return length, pos

        def tlv(data, pos):
            pos += 1
            length, pos = read_len(data, pos)
            return data[pos:pos + length], pos + length
        seq, _ = tlv(der, 0)
        _, pos = tlv(seq, 0)
        bits, _ = tlv(seq, pos)
        rsa, _ = tlv(bits, 1)
        nb, pos = tlv(rsa, 0)
        eb, _ = tlv(rsa, pos)
        return int.from_bytes(nb, "big"), int.from_bytes(eb, "big")

    @staticmethod
    def _rsa_encrypt(text, n, e):
        msg = text.encode("utf-8")
        size = (n.bit_length() + 7) // 8
        pad = bytes(random.randint(1, 255) for _ in range(size - len(msg) - 3))
        block = b"\x00\x02" + pad + b"\x00" + msg
        return base64.b64encode(
            pow(int.from_bytes(block, "big"), e, n).to_bytes(size, "big")).decode()

    @staticmethod
    def _rand_str(length):
        chars = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        return "".join(random.choice(chars) for _ in range(length - 1)) + "="

    @staticmethod
    def _varint(value):
        out = bytearray()
        while value > 0x7f:
            out.append((value & 0x7f) | 0x80)
            value >>= 7
        out.append(value)
        return bytes(out)

    @classmethod
    def _pb_bytes(cls, field, value):
        if isinstance(value, str):
            value = value.encode("utf-8")
        return cls._varint((field << 3) | 2) + cls._varint(len(value)) + value

    @classmethod
    def _pb_int(cls, field, value):
        return cls._varint(field << 3) + cls._varint(int(value))

    @staticmethod
    def _pb_parse(data):
        fields, pos = {}, 0

        def read_varint(data, pos):
            value, shift = 0, 0
            while pos < len(data):
                byte = data[pos]
                pos += 1
                value |= (byte & 0x7f) << shift
                if not byte & 0x80:
                    return value, pos
                shift += 7
            raise IOError("protobuf截断")
        while pos < len(data):
            key, pos = read_varint(data, pos)
            field, wire = key >> 3, key & 7
            if wire == 0:
                value, pos = read_varint(data, pos)
            elif wire == 1:
                value, pos = data[pos:pos + 8], pos + 8
            elif wire == 2:
                size, pos = read_varint(data, pos)
                value, pos = data[pos:pos + size], pos + size
            elif wire == 5:
                value, pos = data[pos:pos + 4], pos + 4
            else:
                raise IOError("protobuf wire=%s" % wire)
            fields.setdefault(field, []).append(value)
        return fields

    @staticmethod
    def _first(fields, number, default=b""):
        values = fields.get(number)
        return values[0] if values else default

    @classmethod
    def _text(cls, value):
        return value.decode("utf-8", "ignore") if isinstance(value, bytes) else str(value or "")

    def _headers(self):
        n, e = self._dyn or self._der_ne(base64.b64decode(self._PUB_KEY))
        uid = uuid.uuid4().hex.upper()
        ts = int(time.time() * 1000)
        rnd = self._rand_str(16)
        device = {"country": "CN", "vName": "3.0.2.3", "cpuId": "MT6893Z%2FCZA",
                  "young": 0, "facturer": "Xiaomi", "pkg": "com.mxj.wylcjbxyx",
                  "uuid": uid, "resolution": "1080x2272",
                  "mac": "02%3A00%3A00%3A00%3A00%3A00", "abid": "397",
                  "model": "M2012K11AC", "plat": "android", "udid": uid,
                  "dpi": "440", "net": "1", "lang": "zh", "brand": "Xiaomi",
                  "density": "2.75", "appName": "橘汁", "cpu": "arm64-v8a",
                  "chid": "10000", "carrier": "%E8%81%94%E9%80%9A",
                  "_vOsCode": 30, "vOs": "11", "v": 1, "tenantId": "",
                  "vApp": "3023", "device": 0, "androidID": uid.lower()[:16],
                  "sig": self._rsa_encrypt(str(ts) + rnd + "3023", n, e),
                  "random_str": rnd, "timestamp": ts}
        sig23 = base64.b64encode(_aes_ecb_encrypt(
            (str(ts) + rnd).encode("utf-8"), self._DATA_IV.encode())).decode()
        device["sig2"], device["sig3"] = sig23[:8], sig23[8:]
        params = _aes_cbc_encrypt(
            json.dumps(device, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            self._COMMON_KEY.encode(), self._COMMON_KEY.encode()).hex()
        return {"User-Agent": "okhttp/3.12.1", "Accept": "application/x-protobuf",
                "Content-Type": "application/x-protobuf",
                "publicParams": json.dumps({"paramsData": params},
                                           separators=(",", ":"))}

    def _post(self, path, body, deadline):
        hosts = [self._ready_host] if self._ready_host else list(self._HOSTS)
        if self.host.startswith("http") and self.host not in hosts:
            hosts.insert(0, self.host)
        last = None
        for host in hosts:
            if time.time() > deadline - 0.8:
                break
            try:
                raw = self._request("POST", host + path, headers=self._headers(),
                                    data=body, deadline=deadline)
                self._ready_host = host
                return raw
            except Exception as e:
                last = e
                self._ready_host = ""
        raise IOError("橘汁接口不可达:%s" % last)

    def _secure(self, params):
        ts = int(time.time() * 1000)
        rnd8 = self._rand_str(8)
        query = "&".join("%s=%s" % (k, v) for k, v in params.items()
                         if v is not None and str(v) != "")
        encrypted = rnd8 + base64.b64encode(_aes_ecb_encrypt(
            (query + str(ts)).encode("utf-8"), self._DATA_KEY.encode())).decode()
        return b"".join([self._pb_bytes(1, encrypted[:20]),
                         self._pb_bytes(2, encrypted[20:]),
                         self._pb_bytes(3, self._rand_str(20)),
                         self._pb_int(4, ts), self._pb_bytes(5, rnd8)])

    def _ensure_key(self, deadline):
        if self._dyn:
            return
        ts = int(time.time() * 1000)
        rnd = self._rand_str(16)
        n, e = self._der_ne(base64.b64decode(self._PUB_KEY))
        sign = self._rsa_encrypt(str(ts) + rnd, n, e)
        body = b"".join([self._pb_int(1, ts), self._pb_bytes(2, sign),
                         self._pb_bytes(3, self._rand_str(16)),
                         self._pb_bytes(4, rnd),
                         self._pb_bytes(5, self._rand_str(16))])
        raw = self._post("/api/v5/find/app/zone", body, deadline)
        data = self._first(self._pb_parse(raw), 3)
        fields = self._pb_parse(data)
        key = "".join(self._text(self._first(fields, i)) for i in (2, 3, 4, 5))
        if key:
            self._dyn = self._der_ne(base64.b64decode(key))

    def _api(self, path, params, deadline):
        self._ensure_key(deadline)
        raw = self._post(path, self._secure(params), deadline)
        return self._pb_parse(self._first(self._pb_parse(raw), 3))

    def _cover(self, raw):
        if not raw:
            return ""
        fields = self._pb_parse(raw)
        return _html.unescape(self._text(self._first(fields, 2)) or
                              self._text(self._first(fields, 1)))

    def _drama_cards(self, fields):
        items = []
        for raw in fields.get(1, []):
            row = self._pb_parse(raw)
            card = self._card(self._first(row, 3, 0), self._text(self._first(row, 5)),
                              self._cover(self._first(row, 2, b"")),
                              self._text(self._first(row, 13)), 0.71)
            if card and card["vod_id"] != "0":
                items.append(card)
        return items

    def _list(self, tid, page, extend, deadline):
        fields = self._api("/api/proto/v5/drama/list", {
            "pagesize": "21", "typeId1": tid, "page": str(page),
            "vodOrderBy": extend.get("sort") or "最新",
            "vodArea": extend.get("area") or "", "vodLang": extend.get("lang") or "",
            "vodClass": extend.get("class") or "",
            "vodYear": extend.get("year") or ""}, deadline)
        return self._drama_cards(fields)

    def _refresh_list(self, deadline):
        return self._list("20", 1, {}, deadline)

    def _category(self, tid, page, extend, deadline):
        items = self._list(tid or "20", page, extend, deadline)
        if not items:
            raise IOError("该分类暂无内容")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        # proto 搜索返回 424, 改用 debug JSON 搜索接口
        self._ensure_key(deadline)
        host = self._ready_host or self._HOSTS[0]
        url = "%s/api/v3/debug/drama/search?searchKeys=%s&page=%s&pagesize=21" % (
            host, urllib.parse.quote(keyword), page)
        data = self._get_json(url, headers={"User-Agent": "okhttp/3.12.1",
                                            "Accept": "application/json"},
                              deadline=deadline, cache_ttl=120)
        rows = ((data.get("data") or {}).get("list")) or []
        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            cover = row.get("coverImage") or {}
            pic = _html.unescape(cover.get("thumbnailPath") or cover.get("path") or "")
            card = self._card(row.get("id"), row.get("name"), pic,
                              row.get("remark") or "", 0.71)
            if card:
                items.append(card)
        if not items:
            raise IOError("未搜到《%s》" % keyword)
        return self._result(items, page)

    def _detail(self, vid, deadline):
        fields = self._api("/api/proto/v5/drama/getDetail", {"id": vid}, deadline)
        name = self._text(self._first(fields, 9))
        sources = {}
        for raw in fields.get(29, []):
            video = self._pb_parse(raw)
            title = self._text(self._first(video, 2)) or "播放"
            path = self._text(self._first(video, 4))
            source = self._text(self._first(video, 10)) or "橘汁"
            if not path:
                continue
            if self.isVideoFormat(path):
                value = path
            else:
                value = base64.b64encode(json.dumps(
                    {"vodPlayFrom": self._text(self._first(video, 9)),
                     "playUrl": path}, ensure_ascii=False,
                    separators=(",", ":")).encode("utf-8")).decode()
            sources.setdefault(source, []).append(
                "%s$%s" % (title.replace("$", "_").replace("#", "_"), value))
        if not name or not sources:
            raise IOError("详情为空或暂无播放线路")
        return self._vod(vid, name, self._cover(self._first(fields, 2, b"")),
                         self._text(self._first(fields, 26)),
                         self._text(self._first(fields, 6)),
                         "$$$".join(sources.keys()),
                         "$$$".join("#".join(eps) for eps in sources.values()),
                         actor=self._text(self._first(fields, 25)),
                         year=self._first(fields, 18, ""),
                         area=self._text(self._first(fields, 1)))

    def _player(self, flag, pid, deadline):
        if self.isVideoFormat(pid):
            return self._play(pid)
        try:
            params = json.loads(base64.b64decode(pid).decode("utf-8"))
        except Exception:
            raise IOError("播放参数无效")
        fields = self._api("/api/proto/v5/videoUsableUrl", params, deadline)
        url = self._text(self._first(fields, 1))
        if not url.startswith("http"):
            raise IOError("该线路暂无法播放,请切换线路")
        headers = {}
        for raw in fields.get(6, []):
            entry = self._pb_parse(raw)
            key = self._text(self._first(entry, 1))
            if key:
                headers[key] = self._text(self._first(entry, 2))
        result = self._play(url)
        result["header"].update(headers)
        return result
