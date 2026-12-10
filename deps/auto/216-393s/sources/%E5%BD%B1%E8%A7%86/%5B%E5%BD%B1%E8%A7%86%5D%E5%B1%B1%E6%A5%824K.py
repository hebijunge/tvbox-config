# -*- coding: utf-8 -*-
"""
================================================================================
 小山影视源 · CatVod / Box  Python Spider
================================================================================
 后端   : http://43.248.128.122:578
 账号   : sukeke / sukeke.1
 依赖   : requests (无则退回 urllib)

 本次修复（所有线路，尤其 1080 高清线路）：
  · 解析结果相对路径 → 自动补全为绝对地址（多 base 尝试）
  · 嵌套 JSON 字符串 / base64 结果 → 递归解析出真实 url
  · 占位 host（****）→ 用 data.url 真实 host 替换
  · m3u8 缺 query（sign/token）→ 从 data.url 补齐
  · Referer / UA 从票据透传，避免分片 403
  · 可选 localProxy：重写 m3u8 内相对分片
================================================================================
"""
import json
import time
import uuid
import base64
import hashlib
import hmac
import re
import urllib.parse
import urllib.request
import os
import random

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def init(self, extend=""): pass
        def getName(self): return ""
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False
        def destroy(self): pass
        def localProxy(self, param): return None


KNOWN_TYPES = [
    (1, "电影"), (2, "连续剧"), (3, "综艺"), (4, "动漫"),
    (20, "短剧"), (21, "少儿"), (22, "漫剧"), (23, "纪录片"),
]

_INIT_FILLER = {
    "sign": "s", "signature": "s", "app_id": "1", "app_key": "1",
    "app_version": "1.0", "version": "1", "platform": "android",
    "device": "android", "version_code": 1, "uid": "1",
    "source_id": "1", "site_id": "1", "type": "1",
}

_VID_EXT_RE = re.compile(r'\.(m3u8|mp4|flv|ts|mkv|m4v|mov)(\?|#|$)', re.I)
_PAGE_HINT = (".html", ".htm", ".php", ".asp", ".aspx", "/play/", "/embed/")


class Spider(BaseSpider):
    CONFIG = {
        "base": "http://43.248.128.122:578",
        "username": "sukeke",
        "password": "sukeke.1",
        "device_id": "de94cd65-a825-4972-adf9-7dbece13e9f1",
        "timeout": 30,
        "user_agent": "Mozilla/5.0 (Linux; Android 12) okhttp/3.12.1",
        "page_size": 20,
        "auto_fallback": 1,
        "parse_mode": "auto",
        # m3u8 走本地代理重写分片（客户端支持 localProxy 时开 1）
        "use_local_proxy": 0,
        # 代理端口，TVBox 系默认 9978
        "local_proxy_port": 9978,
    }

    def __init__(self):
        super().__init__()
        self.cfg = dict(self.CONFIG)
        self.base = self.CONFIG["base"].rstrip("/")
        self.device_id = ""
        self.jwt = ""
        self.session_id = ""
        self.sign_key = ""
        self._types = []
        self._http = None
        self._lines = []
        self._tkmap = {}

    # ================================================================ 基础
    def getName(self):
        return "小山"

    def init(self, extend=""):
        self.cfg = dict(self.CONFIG)
        if isinstance(extend, dict):
            self.cfg.update(extend)
        elif isinstance(extend, str) and extend.strip():
            try:
                self.cfg.update(json.loads(extend))
            except Exception:
                for kv in str(extend).split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        self.cfg[k.strip()] = v.strip()

        self.base = str(self.cfg["base"]).rstrip("/")
        self.device_id = str(self.cfg.get("device_id") or "").strip()
        if not self.device_id:
            self.device_id = uuid.uuid4().hex.upper()
            self._save_device_id(self.device_id)

        self._http = requests.Session() if requests else None
        if self._http:
            self._http.headers.update({"User-Agent": self.cfg.get("user_agent", "okhttp/3.12.1")})

        try:
            self._ensure_session()
        except Exception:
            pass

    def _save_device_id(self, did):
        for p in ("/sdcard/.xiaoshan_did", "/storage/emulated/0/.xiaoshan_did"):
            try:
                with open(p, "w") as f:
                    f.write(did)
                return
            except Exception:
                continue

    def isVideoFormat(self, url):
        return self._looks_like_video(url)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            if self._http:
                self._http.close()
        except Exception:
            pass

    # ================================================================ HTTP
    def _headers(self, extra=None):
        h = {"User-Agent": self.cfg.get("user_agent", "okhttp/3.12.1")}
        if self.jwt:
            h["Authorization"] = "Bearer " + self.jwt
        if self.session_id:
            h["X-Session-Id"] = self.session_id
        if extra:
            h.update(extra)
        return h

    def _get(self, path, params=None, headers=None, timeout=None):
        url = path if path.startswith("http") else self.base + path
        t = timeout or self.cfg.get("timeout", 20)
        try:
            if self._http:
                r = self._http.get(url, headers=self._headers(headers), params=params, timeout=t)
            else:
                q = ("?" + urllib.parse.urlencode(params)) if params else ""
                req = urllib.request.Request(url + q, headers=self._headers(headers))
                r = urllib.request.urlopen(req, timeout=t)
                return json.loads(r.read().decode("utf-8", "replace"))
            return r.json()
        except Exception as e:
            return {"code": 0, "msg": "请求失败: %s" % e}

    def _post(self, path, payload, headers=None, timeout=None):
        url = path if path.startswith("http") else self.base + path
        t = timeout or self.cfg.get("timeout", 20)
        hh = self._headers(headers)
        hh["Content-Type"] = "application/json"
        try:
            if self._http:
                r = self._http.post(url, json=payload, headers=hh, timeout=t)
            else:
                data = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(url, data=data, headers=hh)
                r = urllib.request.urlopen(req, timeout=t)
                return json.loads(r.read().decode("utf-8", "replace"))
            return r.json()
        except Exception as e:
            return {"code": 0, "msg": "请求失败: %s" % e}

    def _get_text(self, url, headers=None, timeout=None, retry=2):
        t = timeout or self.cfg.get("timeout", 30)
        hh = self._headers(headers)
        hh.setdefault("Referer", "https://www.google.com/")
        last = ""
        for i in range(max(1, retry)):
            try:
                if self._http:
                    r = self._http.get(url, headers=hh, timeout=t)
                    final = getattr(r, "url", "") or url
                    if self._looks_like_video(final) and final != url:
                        return r.status_code, final
                    try:
                        return r.status_code, r.text
                    except Exception:
                        return r.status_code, final
                req = urllib.request.Request(url, headers=hh)
                resp = urllib.request.urlopen(req, timeout=t)
                final = resp.geturl()
                if self._looks_like_video(final) and final != url:
                    return resp.getcode(), final
                return resp.getcode(), resp.read().decode("utf-8", "replace")
            except Exception as e:
                last = str(e)
                if i < retry - 1:
                    time.sleep(1.2)
        return 0, last

    # ================================================================ 会话
    def _login(self):
        r = self._post("/api/v1/user/login", {
            "Username": self.cfg.get("username"),
            "Password": self.cfg.get("password"),
            "device_id": self.device_id,
        })
        if r.get("code") == 1 and isinstance(r.get("data"), dict):
            t = r["data"].get("token")
            if t:
                self.jwt = t
                return True
        return False

    def _handshake(self):
        ch = self._get("/api/v1/security/challenge")
        if ch.get("code") != 1 or not isinstance(ch.get("data"), dict):
            return False
        challenge = ch["data"].get("challenge")
        cid = ch["data"].get("challenge_id")
        if not challenge or not cid:
            return False
        payload = {
            "challenge": challenge, "challenge_id": cid,
            "device_id": self.device_id, "token": self.jwt,
            "client_token": "", "timestamp": int(time.time()),
            "nonce": uuid.uuid4().hex,
            "username": self.cfg.get("username"),
            "password": self.cfg.get("password"),
        }
        payload.update(_INIT_FILLER)
        r = self._post("/api/v1/security/init", payload)
        if r.get("code") == 1 and isinstance(r.get("data"), dict):
            self.session_id = r["data"].get("session_id") or ""
            self.sign_key = r["data"].get("sign_key") or ""
            return bool(self.session_id)
        return False

    def _ensure_session(self):
        if not self.jwt and not self._login():
            return False
        if not self.session_id and not self._handshake():
            return False
        return True

    def _sign_headers(self, path, body=""):
        if not self.sign_key:
            return {}
        try:
            key = bytes.fromhex(self.sign_key)
        except Exception:
            return {}
        ts = str(int(time.time() * 1000))
        nonce = uuid.uuid4().hex
        msg = (ts + nonce + path + (body or "")).encode("utf-8")
        sg = hmac.new(key, msg, hashlib.sha256).hexdigest()
        return {"X-Timestamp": ts, "X-Nonce": nonce, "X-Sign": sg,
                "X-Device-Sign": sg, "X-Device-Id": self.device_id}

    # ================================================================ 分类
    def homeContent(self, filter):
        self._ensure_session()
        if not self._types:
            self._types = list(KNOWN_TYPES)
        return {"class": [{"type_id": str(t), "type_name": n} for t, n in self._types],
                "filters": {}}

    def homeVideoContent(self):
        try:
            return self.categoryContent(self._types[0][0] if self._types else "1", 1, False, {})
        except Exception:
            return {"list": []}

    # ================================================================ 列表
    def _search(self, wd, page=1, type_id=None):
        params = {"wd": wd, "page": page}
        if type_id:
            params["type"] = type_id
        delays = [0, 2.5, 5, 9, 15]
        r = {"code": 0}
        for i, d in enumerate(delays):
            if d:
                time.sleep(d)
            r = self._get("/api/v1/search", params=params)
            if r.get("code") == 1:
                break
            msg = str(r.get("msg") or "")
            if "频繁" not in msg and "rate" not in msg.lower():
                break
        if r.get("code") != 1:
            return [], 1, 0
        data = r.get("data") or {}
        return (data.get("hits") or [],
                int(data.get("total_pages") or 1),
                int(data.get("total") or 0))

    @staticmethod
    def _item(it):
        return {
            "vod_id": str(it.get("vod_id") or ""),
            "vod_name": str(it.get("vod_name") or ""),
            "vod_pic": str(it.get("vod_pic") or ""),
            "vod_remarks": str(it.get("vod_remarks") or ""),
            "vod_year": str(it.get("vod_year") or ""),
            "vod_area": str(it.get("vod_area") or ""),
            "vod_class": str(it.get("vod_class") or ""),
            "vod_actor": str(it.get("vod_actor") or ""),
            "vod_director": str(it.get("vod_director") or ""),
            "vod_content": str(it.get("vod_blurb") or it.get("vod_content") or ""),
        }

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_session()
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        hits, pages, total = self._search("*", pg, str(tid))
        return {"list": [self._item(it) for it in hits], "page": pg,
                "pagecount": pages, "limit": self.cfg.get("page_size", 20),
                "total": total}

    def searchContent(self, key, quick, pg="1"):
        self._ensure_session()
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        hits, pages, total = self._search(str(key), pg)
        return {"list": [self._item(it) for it in hits], "page": pg,
                "pagecount": pages, "total": total}

    # ================================================================ 详情
    def detailContent(self, ids):
        self._ensure_session()
        if not ids:
            return {"list": []}
        vid = str(ids[0]).split(",")[0]
        path = "/api/v1/video/detail"
        r = self._get(path, headers=self._sign_headers(path), params={"id": vid})
        if r.get("code") != 1 or not isinstance(r.get("data"), dict):
            return {"list": []}
        vi = r["data"].get("vod_info") or {}

        play_from, play_url, self._lines = [], [], []
        self._tkmap = {}

        for idx, line in enumerate(vi.get("vod_url_with_player") or []):
            name = str(line.get("name") or "").strip()
            code = str(line.get("code") or "").strip()
            label = name or code or ("线路%d" % (idx + 1))
            eps, tks = [], []
            for ep_i, seg in enumerate(str(line.get("url") or "").split("#")):
                if not seg:
                    continue
                if "$" in seg:
                    ep_name, tk = seg.split("$", 1)
                else:
                    ep_name, tk = seg, ""
                ep_name = ep_name.strip() or ("第%d集" % (ep_i + 1))
                eps.append(ep_name + "$" + str(idx) + "|" + code + "|" + tk)
                tks.append(tk)
                self._tkmap[tk] = {"name": label, "code": code, "ep": ep_i,
                                   "ep_name": ep_name, "line_idx": idx}
            if not eps:
                continue
            self._lines.append({"index": idx, "name": label, "code": code, "tks": tks})
            play_from.append(label)
            play_url.append("#".join(eps))

        if not play_url and vi.get("vod_play_url"):
            play_from = [vi.get("vod_play_from") or "线路"]
            play_url = [vi.get("vod_play_url")]

        return {"list": [{
            "vod_id": vid,
            "vod_name": str(vi.get("vod_name") or ""),
            "vod_pic": str(vi.get("vod_pic") or ""),
            "vod_actor": str(vi.get("vod_actor") or ""),
            "vod_director": str(vi.get("vod_director") or ""),
            "vod_year": str(vi.get("vod_year") or ""),
            "vod_area": str(vi.get("vod_area") or ""),
            "vod_lang": str(vi.get("vod_lang") or ""),
            "vod_class": str(vi.get("vod_class") or ""),
            "vod_state": str(vi.get("vod_state") or ""),
            "vod_total": str(vi.get("vod_total") or ""),
            "vod_serial": str(vi.get("vod_serial") or ""),
            "vod_remarks": str(vi.get("vod_remarks") or ""),
            "vod_content": str(vi.get("vod_content") or vi.get("vod_blurb") or ""),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }]}

    # ================================================================ 播放
    def _decode_ticket(self, ticket):
        try:
            seg = str(ticket).split(".")[0]
            seg += "=" * (-len(seg) % 4)
            try:
                raw = base64.urlsafe_b64decode(seg)
            except Exception:
                raw = base64.b64decode(seg)
            return json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            return None

    def _ticket(self, tk):
        if not tk:
            return None
        r = self._post("/api/v1/vod/ticket", {"token": tk},
                       headers=self._sign_headers("/api/v1/vod/ticket"))
        if r.get("code") == 1 and isinstance(r.get("data"), dict):
            return r["data"].get("ticket")
        return None

    @staticmethod
    def _try_json(text):
        try:
            t = (text or "").strip()
            if t.startswith("{") or t.startswith("["):
                return json.loads(t)
        except Exception:
            return None
        return None

    def _looks_like_video(self, url):
        u = (url or "").strip().lower()
        if not u.startswith(("http://", "https://")):
            return False
        if any(k in u for k in (".m3u8", ".mp4", ".flv", ".ts", ".mkv",
                                ".m4v", ".mov", "cmecloud", "apdcdn",
                                "/hls/", "playlist", "manifest")):
            return True
        if any(k in u for k in _PAGE_HINT):
            return False
        return True

    # ---------------------------------------------------------------- 新增：相对地址补全
    def _abs_url(self, u, base_urls):
        """把相对地址补全为绝对地址；base_urls 为候选 base（按优先级）"""
        if not u:
            return u
        u = str(u).strip().strip('"').strip("'")
        if u.startswith(("http://", "https://")):
            return u
        if u.startswith("//"):
            return "https:" + u
        for base in base_urls:
            if not base or not base.startswith(("http://", "https://")):
                continue
            try:
                p = urllib.parse.urlparse(base)
                if not p.scheme or not p.netloc:
                    continue
                origin = "%s://%s" % (p.scheme, p.netloc)
                if u.startswith("/"):
                    return origin + u
                base_dir = (p.path or "/").rsplit("/", 1)[0] + "/"
                return origin + base_dir + u
            except Exception:
                continue
        return u

    # ---------------------------------------------------------------- 新增：占位 host 修复
    def _fix_placeholder_host(self, u, du):
        """处理 https://****/x.m3u8 这类占位 host，用 data.url 的真实 host 替换"""
        if not u or "*" not in u:
            return u
        try:
            pu = urllib.parse.urlparse(u)
            if "*" not in pu.netloc:
                return u
            if du and du.startswith(("http://", "https://")):
                pd = urllib.parse.urlparse(du)
                if pd.netloc and "*" not in pd.netloc:
                    return u.replace(pu.netloc, pd.netloc, 1)
        except Exception:
            pass
        return u

    # ---------------------------------------------------------------- 新增：query 补齐
    def _merge_query(self, u, du):
        """解析结果缺 query（sign/token）时，从 data.url 补齐"""
        if not u or "?" in u or not du:
            return u
        if not du.startswith(("http://", "https://")) or "?" not in du:
            return u
        # 只对视频地址补，且 host 相同才补（避免把无关 token 带错）
        try:
            pu = urllib.parse.urlparse(u)
            pd = urllib.parse.urlparse(du)
            if pu.netloc != pd.netloc:
                return u
            if not _VID_EXT_RE.search(pu.path or ""):
                return u
            return u + "?" + pd.query
        except Exception:
            return u

    # ---------------------------------------------------------------- 增强：递归提取 url
    def _extract_url(self, obj, depth=0):
        if depth > 8:
            return None
        # 字符串：可能是裸 url、JSON 字符串、base64
        if isinstance(obj, str):
            t = obj.strip()
            if not t:
                return None
            if t.startswith(("http://", "https://", "//")):
                return t
            # 嵌套 JSON 字符串
            if (t.startswith("{") and t.endswith("}")) or \
               (t.startswith("[") and t.endswith("]")):
                try:
                    return self._extract_url(json.loads(t), depth + 1)
                except Exception:
                    pass
            # 明显是视频相对路径（/1.m3u8、1.m3u8、./x.mp4）
            if _VID_EXT_RE.search(t) and not t.startswith(("/api", "/v1")):
                return t
            # base64 包裹
            if len(t) >= 16 and re.match(r'^[A-Za-z0-9+/=_-]+$', t):
                for fn in (base64.urlsafe_b64decode, base64.b64decode):
                    try:
                        s = fn(t + "=" * (-len(t) % 4)).decode("utf-8", "replace")
                        if s.startswith(("http://", "https://")):
                            return s
                    except Exception:
                        continue
            return None
        if isinstance(obj, dict):
            for key in ("url", "play_url", "m3u8", "video_url", "playUrl",
                        "playAddr", "video", "src", "link", "hls", "mp4", "path"):
                if obj.get(key):
                    r = self._extract_url(obj[key], depth + 1)
                    if r:
                        return r
            for key in ("data", "result", "play", "info", "content"):
                if obj.get(key):
                    r = self._extract_url(obj[key], depth + 1)
                    if r:
                        return r
        if isinstance(obj, list):
            for it in obj:
                r = self._extract_url(it, depth + 1)
                if r:
                    return r
        return None

    def _build_rel_url(self, api, du):
        if not api.startswith("/"):
            api = "/" + api
        quoted = urllib.parse.quote(du, safe="")
        if "url=" in api or api.endswith(("=", "&")):
            return self.base + api + quoted
        if "?" in api:
            return self.base + api + "&url=" + quoted
        return self.base + api + "?url=" + quoted

    def _finalize_url(self, u, base_urls, du, hdr):
        """补全 + 修占位 + 补 query"""
        u = self._abs_url(u, base_urls)
        u = self._fix_placeholder_host(u, du)
        u = self._merge_query(u, du)
        return u

    def _resolve(self, tk):
        """play_ticket -> (url, err, need_parse, header)"""
        ticket = self._ticket(tk)
        if not ticket:
            return None, "换票失败", 0, {}
        pl = self._decode_ticket(ticket)
        if not pl:
            return None, "票据解析失败", 0, {}

        d = pl.get("data") if isinstance(pl.get("data"), dict) else pl
        d = d or {}
        api = str(d.get("parse_api") or "")
        api = api.replace("\\u0026", "&").replace("\\u00026", "&").strip()
        du = str(d.get("url") or "").strip()

        hdr = {}
        for k in ("referer", "Referer"):
            if d.get(k):
                hdr["Referer"] = str(d[k]); break
        for k in ("user_agent", "User-Agent", "ua"):
            if d.get(k):
                hdr["User-Agent"] = str(d[k]); break
        hdr.setdefault("Referer", "https://www.google.com/")

        if not du:
            return None, "无播放地址", 0, hdr

        # 候选 base：data.url > 解析接口 > 服务端
        base_urls = [self.base]
        if du.startswith(("http://", "https://")):
            base_urls.insert(0, du)

        # ① 无 parse_api 但 url 本身即裸流
        if not api:
            if self._looks_like_video(du):
                return du, "", 0, hdr
            return None, "无解析配置", 0, hdr

        # ② 相对路径
        if not api.lower().startswith(("http://", "https://")):
            full = self._build_rel_url(api, du)
            base_urls.insert(0, full)
            sign_path = api.split("?")[0]
            code, text = self._get_text(full, headers=self._sign_headers(sign_path))
            j = self._try_json(text)
            if isinstance(j, dict):
                raw = self._extract_url(j)
                if raw:
                    u = self._finalize_url(raw, base_urls, du, hdr)
                    return u, "", (0 if self._looks_like_video(u) else 1), hdr
                return None, str(j.get("msg") or j.get("system") or "解析失败"), 0, hdr
            s = (text or "").strip()
            if code == 200 and s.startswith(("http://", "https://")):
                u = self._finalize_url(s, base_urls, du, hdr)
                return u, "", (0 if self._looks_like_video(u) else 1), hdr
            # 纯文本相对 m3u8 兜底
            if code == 200 and _VID_EXT_RE.search(s):
                u = self._finalize_url(s, base_urls, du, hdr)
                return u, "", (0 if self._looks_like_video(u) else 1), hdr
            return None, "解析失败(%s)" % code, 0, hdr

        # ③ 外部解析接口
        if "{md5}" in api:
            target = api.replace("{md5}", du)
        elif "url=" in api:
            target = api + urllib.parse.quote(du, safe="")
        else:
            target = api + urllib.parse.quote(du, safe="")
        base_urls.insert(0, target)

        code, text = self._get_text(target)
        j = self._try_json(text)
        if isinstance(j, dict):
            raw = self._extract_url(j)
            if raw:
                u = self._finalize_url(raw, base_urls, du, hdr)
                return u, "", (0 if self._looks_like_video(u) else 1), hdr
            return None, str(j.get("msg") or "外部解析失败"), 0, hdr
        s = (text or "").strip()
        if code == 200 and s.startswith(("http://", "https://")):
            u = self._finalize_url(s, base_urls, du, hdr)
            return u, "", (0 if self._looks_like_video(u) else 1), hdr
        if code == 200 and _VID_EXT_RE.search(s):
            u = self._finalize_url(s, base_urls, du, hdr)
            return u, "", (0 if self._looks_like_video(u) else 1), hdr
        return None, "外部解析失败(%s)" % code, 0, hdr

    def _decide_parse(self, url, hint):
        mode = str(self.cfg.get("parse_mode") or "auto").lower()
        if mode == "direct":
            return 0
        if mode == "web":
            return 1
        return hint

    def _parse_id(self, id):
        cur_idx, code, tk = -1, "", id
        parts = str(id).split("|")
        if len(parts) >= 3:
            try:
                cur_idx = int(parts[0]); code = parts[1]; tk = "|".join(parts[2:])
            except Exception:
                cur_idx = -1; code = parts[0]; tk = "|".join(parts[1:])
        elif len(parts) == 2:
            code, tk = parts
        return cur_idx, code, tk

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_session()
        if not id:
            return {"parse": 0, "url": "", "header": {}}

        cur_idx, code, tk = self._parse_id(id)
        url, err, need_parse, hdr = self._resolve(tk)

        if not url and self.cfg.get("auto_fallback", 1):
            meta = self._tkmap.get(tk) or {}
            ep_idx = meta.get("ep", 0)
            ep_name = meta.get("ep_name", "")
            tried = set([tk])
            for ln in self._lines:
                if cur_idx >= 0:
                    if ln.get("index") == cur_idx:
                        continue
                else:
                    if ln.get("code") == code:
                        continue
                tks = ln.get("tks") or []
                candidates = []
                if ep_name:
                    for t in tks:
                        m = self._tkmap.get(t) or {}
                        if m.get("ep_name") == ep_name and t not in tried:
                            candidates.append(t)
                if not candidates and 0 <= ep_idx < len(tks) and tks[ep_idx] not in tried:
                    candidates.append(tks[ep_idx])
                for t in candidates:
                    tried.add(t)
                    u2, _e2, np2, h2 = self._resolve(t)
                    if u2:
                        url, err, need_parse, hdr = u2, "", np2, h2
                        break
                if url:
                    break

        if url:
            if "User-Agent" not in hdr:
                hdr["User-Agent"] = self.cfg.get("user_agent", "okhttp/3.12.1")
            # 可选：m3u8 走本地代理重写分片
            if self.cfg.get("use_local_proxy") and ".m3u8" in url.lower():
                port = self.cfg.get("local_proxy_port", 9978)
                q = urllib.parse.urlencode({
                    "url": url,
                    "referer": hdr.get("Referer", ""),
                    "ua": hdr.get("User-Agent", ""),
                })
                url = "http://127.0.0.1:%d/proxy?do=py&%s" % (port, q)
            return {"parse": self._decide_parse(url, need_parse),
                    "url": url, "header": hdr}
        return {"parse": 0, "url": "", "header": {}, "msg": err or "播放失败"}

    # ================================================================ 本地代理：m3u8 重写
    def localProxy(self, param):
        try:
            q = urllib.parse.parse_qs(param or "")
            target = urllib.parse.unquote((q.get("url") or [""])[0])
            if not target:
                return [404, "text/plain", b"", {"Content-Type": "text/plain"}]
            ref = (q.get("referer") or ["https://www.google.com/"])[0]
            ua = (q.get("ua") or [self.cfg.get("user_agent", "okhttp/3.12.1")])[0]
            code, text = self._get_text(target, headers={"Referer": ref, "User-Agent": ua})
            if code != 200:
                return [code or 502, "text/plain", (text or "").encode("utf-8", "replace"), {}]
            low = (text or "")[:64].lstrip()
            if ".m3u8" in target.lower() or low.startswith("#EXTM3U"):
                body = self._rewrite_m3u8(text, target)
                return [200, "application/vnd.apple.mpegurl",
                        body.encode("utf-8"),
                        {"Content-Type": "application/vnd.apple.mpegurl",
                         "Access-Control-Allow-Origin": "*"}]
            return [200, "text/plain", (text or "").encode("utf-8", "replace"),
                    {"Content-Type": "text/plain; charset=utf-8"}]
        except Exception as e:
            return [500, "text/plain", str(e).encode("utf-8", "replace"), {}]

    def _rewrite_m3u8(self, text, base_url):
        try:
            p = urllib.parse.urlparse(base_url)
            origin = "%s://%s" % (p.scheme, p.netloc)
            base_dir = (p.path or "/").rsplit("/", 1)[0] + "/"
        except Exception:
            origin, base_dir = "", ""
        out = []
        for line in (text or "").splitlines():
            s = line.strip()
            if not s:
                out.append(line); continue
            if s.startswith("#"):
                if 'URI="' in s:
                    def _rep(m):
                        uri = m.group(1)
                        if uri.startswith(("http://", "https://")):
                            return m.group(0)
                        if uri.startswith("/"):
                            return 'URI="%s%s"' % (origin, uri)
                        return 'URI="%s%s"' % (base_dir, uri)
                    s = re.sub(r'URI="([^"]+)"', _rep, s)
                out.append(s); continue
            if s.startswith(("http://", "https://")):
                out.append(s)
            elif s.startswith("/"):
                out.append(origin + s)
            else:
                out.append(base_dir + s)
        return "\n".join(out)


if __name__ == "__main__":
    s = Spider()
    s.init("")
    print("name    :", s.getName())
    print("device  :", s.device_id)
    print("jwt     :", (s.jwt or "")[:36], "...")
    print("session :", s.session_id)

    h = s.homeContent(False)
    print("\n分类    :", [(c["type_id"], c["type_name"]) for c in h.get("class", [])])

    c = s.categoryContent("2", 1, False, {})
    print("连续剧  :", len(c.get("list", [])), "条 / 共", c.get("total"))

    s2 = s.searchContent("交锋", False)
    print("搜索交锋:", len(s2.get("list", [])), "条")

    vid = (s2.get("list") or c.get("list") or [{}])[0].get("vod_id")
    if vid:
        d = s.detailContent([vid])
        if d.get("list"):
            dd = d["list"][0]
            names = dd["vod_play_from"].split("$$$")
            eps = dd["vod_play_url"].split("$$$")
            print("\n详情    :", dd["vod_name"], "| 线路数:", len(names))
            for i, nm in enumerate(names):
                ep = eps[i].split("#")[0]
                p = s.playerContent(nm, ep)
                u = p.get("url") or ""
                print("  [%s] parse=%s → %s" % (
                    nm, p.get("parse"),
                    (u[:120] + "...") if len(u) > 120 else (u or p.get("msg", ""))))