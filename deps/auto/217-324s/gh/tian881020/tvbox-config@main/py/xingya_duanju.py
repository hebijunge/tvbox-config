# -*- coding: utf-8 -*-
"""星芽短剧 TVBox 源 (2026-12-18 自写实测)
游客设备登录(AES-ECB)换 token + 剧场列表/详情/搜索; VIP剧只列免费解锁集。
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
CATS = [('1', '[短剧]剧场'), ('3', '[短剧]新剧'), ('2', '[短剧]热播剧'), ('7', '[短剧]星选好剧'), ('5', '[短剧]阳光剧场')]
FILTERS = {'1': [{'key': 'c2', 'name': '题材', 'init': '', 'value': [{'n': '全部', 'v': ''}, {'n': '都市', 'v': '4'}, {'n': '逆袭', 'v': '7'}, {'n': '古装', 'v': '5'}, {'n': '亲情', 'v': '41'}, {'n': '现代言情', 'v': '15'}, {'n': '重生', 'v': '6'}, {'n': '虐恋', 'v': '8'}, {'n': '玄幻', 'v': '35'}, {'n': '穿越', 'v': '17'}, {'n': '脑洞', 'v': '32'}, {'n': '甜宠', 'v': '33'}, {'n': '古代言情', 'v': '37'}, {'n': '战神', 'v': '24'}, {'n': '历史', 'v': '40'}, {'n': '赘婿', 'v': '26'}, {'n': '萌宝', 'v': '9'}, {'n': '神医', 'v': '25'}]}]}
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
    NAME = "星芽短剧"
    HOST = "https://app.whjzjx.cn"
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

    # 星芽短剧 App API: 游客设备登录换 token + 剧场列表/详情/搜索
    _LOGIN_URL = "https://u.shytkjgs.com/user/v3/account/login"
    _LOGIN_KEY = b"B@ecf920Od8A4df7"
    _token = ""

    def _login(self, deadline):
        fit = int(time.time() * 1000) - 86400000
        body = {"device": os.urandom(16).hex(), "package_name": "com.jz.xydj",
                "android_id": os.urandom(8).hex(), "install_first_open": True,
                "first_install_time": fit, "last_update_time": fit,
                "report_link_url": "", "authorization": "",
                "timestamp": int(time.time() * 1000)}
        cipher = base64.b64encode(_aes_ecb_encrypt(
            json.dumps(body, separators=(",", ":")).encode("utf-8"),
            self._LOGIN_KEY)).decode("utf-8")
        data = self._post_json(self._LOGIN_URL, data=cipher.encode("utf-8"),
                               deadline=deadline, headers={
                                   "platform": "1", "user_agent": UA,
                                   "Content-Type": "application/json; charset=utf-8"})
        token = (data.get("data") or {}).get("token") or ""
        if not token:
            raise IOError("游客登录失败")
        self._token = token
        return token

    def _api(self, path, deadline, body=None):
        last = None
        for attempt in range(2):
            token = self._token or self._login(deadline)
            headers = {"authorization": token, "platform": "1",
                       "version_name": "3.8.3.1"}
            try:
                if body is not None:
                    headers["Content-Type"] = "application/json"
                    data = self._post_json(self.host + path, headers=headers,
                                           json_body=body, deadline=deadline)
                else:
                    data = self._get_json(self.host + path, headers=headers,
                                          deadline=deadline, cache_ttl=120)
            except Exception as e:
                last = e
                if "401" in str(e) and attempt == 0:
                    self._token = ""
                    continue
                raise
            if data.get("code") == "ok":
                return data.get("data") or {}
            if attempt == 0:
                self._token = ""
                continue
            raise IOError("接口异常:%s" % (data.get("msg") or data.get("code")))
        raise last or IOError("请求失败")

    @staticmethod
    def _eps_text(row):
        total = int(row.get("total") or 0)
        cur = int(row.get("current_num") or 0)
        if total and cur >= total:
            return "全%s集" % total
        if cur:
            return "更新至%s集" % cur
        return "全%s集" % total if total else ""

    def _cards(self, data):
        items = []
        for entry in (data or {}).get("list") or []:
            row = entry.get("theater") if isinstance(entry, dict) else None
            row = row if isinstance(row, dict) else entry
            if not isinstance(row, dict) or row.get("id") is None:
                continue
            remarks = " · ".join(x for x in (row.get("theme"),
                                             self._eps_text(row)) if x)
            card = self._card(row["id"], row.get("title"),
                              row.get("cover_url"), remarks, 0.63)
            if card:
                items.append(card)
        return items

    def _list(self, cid, c2, page, deadline):
        path = "/v1/theater/home_page?theater_class_id=%s&page_num=%s&page_size=24" % (cid, page)
        if c2:
            path += "&class2_id=" + urllib.parse.quote(str(c2))
        return self._cards(self._api(path, deadline))

    def _refresh_list(self, deadline):
        return self._list("1", "", 1, deadline)

    def _category(self, tid, page, extend, deadline):
        items = self._list(tid or "1", extend.get("c2") or "", page, deadline)
        if not items:
            raise IOError("该分类暂无内容")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        data = self._api("/v3/search", deadline, body={"text": keyword})
        rows = ((data.get("theater") or {}).get("search_data")) or []
        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            card = self._card(row.get("id"), row.get("title"),
                              row.get("cover_url"), self._eps_text(row), 0.63)
            if card:
                items.append(card)
        if not items:
            raise IOError("未搜到《%s》" % keyword)
        return self._result(items, page, pagecount=page)

    def _detail_info(self, pid, deadline):
        return self._api("/v2/theater_parent/detail?theater_parent_id=" +
                         urllib.parse.quote(str(pid)), deadline)

    def _detail(self, vid, deadline):
        info = self._detail_info(vid, deadline)
        sons = [s for s in (info.get("theaters") or [])
                if isinstance(s, dict) and s.get("son_video_url")]
        sons.sort(key=lambda s: int(s.get("num") or 0))
        unlock = int(info.get("unlock_num") or 0)
        if info.get("is_vip_theater") or info.get("vip"):
            sons = sons[:unlock] if unlock else sons[:1]
        if not sons:
            raise IOError("暂无免费可播放集数")
        parts = ["第%s集$%s@@%s" % (s.get("num") or i + 1, vid, s.get("id"))
                 for i, s in enumerate(sons)]
        tags = info.get("desc_tags") or []
        return self._vod(vid, info.get("title") or vid, info.get("cover_url"),
                         " · ".join(str(t) for t in tags) or self._eps_text(info),
                         info.get("introduction") or "", "星芽短剧",
                         "#".join(parts), type_name="短剧")

    def _player(self, flag, pid, deadline):
        parent, _, son = pid.partition("@@")
        if not parent or not son:
            raise IOError("播放参数无效")
        info = self._detail_info(parent, deadline)
        for row in info.get("theaters") or []:
            if isinstance(row, dict) and str(row.get("id")) == son:
                url = str(row.get("son_video_url") or "")
                if url:
                    return self._play(url)
        raise IOError("该集暂不可播放")
