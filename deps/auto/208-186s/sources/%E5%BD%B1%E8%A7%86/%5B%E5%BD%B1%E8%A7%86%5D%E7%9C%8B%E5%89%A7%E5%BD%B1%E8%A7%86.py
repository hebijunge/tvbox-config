# -*- coding: utf-8 -*-
# 看看剧 kkju.app  OK影视 py 源 v1
# 站点: Vue SPA + 自研 API(签名校验), APK 为 Flutter(维护版)
# API: https://www.kkju.app/api/app/
#   分类 categories | 列表 videos/recommend?categoryId=&limit=&page= | 首页 videos/recent?limit=
#   搜索 videos/search?keyword=&limit=&page= | 详情 videos/{id} (playGroups: 线路+parseApi+playUrls)
#   播放: 线路 playUrl.url http直链 直接播; 否则 parseApi + url (如 NBY 返回 getM3u8 中转)
# 签名: X-Signature = HMAC-SHA256(hex(HMAC-SHA256(SALT, device_id)), method\npath\nraw_qs\nts\nnonce\nweb[\nbody_hash])
# 自愈层: 域名自愈(API域 候选 app.kkju.app/app.kankanju.app/app.ppgtv.com/www.kkju.app) + 播放自愈(线路轮换/黑名单/兜底)

import re
import json
import time
import gzip
import ssl
import uuid
import hmac
import threading
import hashlib
import tempfile
import os
import urllib.request
import urllib.parse
import http.cookiejar

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def __init__(self): pass
        def fetch(self, url, headers=None, timeout=15): return ''
        def post(self, url, data=None, headers=None, timeout=15): return ''
        def class_names(self): return []
        def proxy(self, url): return url
        def isVideoFormat(self, url): return False

SITE_NAME = "看看剧"
_DEFAULT_HOST = "https://www.kkju.app"
_API_DOMAINS = ["https://www.kkju.app", "https://app.kkju.app",
                "https://app.kankanju.app", "https://app.ppgtv.com"]
_UA = ("Mozilla/5.0 (Linux; Android 12; Redmi K50) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
_SALT = b"cms_device_salt_v1_2024cms_app_sign_key_v1_2024_secure"

_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE
_cj = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(_cj),
    urllib.request.HTTPSHandler(context=_ctx))
_DEVICE = "web-" + str(uuid.uuid4())


# ---------- 签名请求 ----------
def _signed_headers(method, path, raw_qs, ts, nonce, body_hash=""):
    sign_key_hex = hmac.new(_SALT, _DEVICE.encode(), hashlib.sha256).hexdigest()
    parts = [method.upper(), path, raw_qs, ts, nonce, "web"]
    if body_hash:
        parts.append(body_hash)
    canon = "\n".join(parts)
    sig = hmac.new(sign_key_hex.encode(), canon.encode(), hashlib.sha256).hexdigest()
    h = {"User-Agent": _UA, "Accept": "application/json, text/plain, */*",
         "Accept-Language": "zh-CN,zh;q=0.9", "Referer": "https://www.kkju.app/",
         "X-Device-ID": _DEVICE, "X-Platform": "web", "X-Timestamp": ts,
         "X-Nonce": nonce, "X-Signature": sig, "X-App-Version": "web"}
    if body_hash:
        h["Content-Type"] = "application/json"
        h["X-Body-Hash"] = body_hash
    return h


def _api(method, path, params=None, data=None, host=None):
    """带签名调 API; host 用于域名自愈轮换"""
    base = host or _host()
    raw_qs = ""
    enc_qs = ""
    if params:
        items = [(k, str(v)) for k, v in sorted(params.items()) if v is not None]
        raw_qs = "&".join("%s=%s" % (k, v) for k, v in items)
        enc_qs = "&".join("%s=%s" % (k, urllib.parse.quote(v, safe="")) for k, v in items)
    body = None
    body_hash = ""
    if data is not None:
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        body_hash = hashlib.sha256(body).hexdigest()
    ts = str(int(time.time()))
    nonce = str(uuid.uuid4())
    h = _signed_headers(method, path, raw_qs, ts, nonce, body_hash)
    url = base + path + ("?" + enc_qs if enc_qs else "")
    try:
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        r = _opener.open(req, timeout=20)
        d = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            d = gzip.decompress(d)
        return json.loads(d.decode("utf-8", "replace"))
    except Exception:
        raise


# ---------- 状态持久化 ----------
def _state_path():
    for base in (os.environ.get("EXTERNAL_STORAGE"), os.environ.get("HOME")):
        if base and os.path.isdir(base):
            try:
                p = os.path.join(base, "kkju_selfheal.json")
                open(p, "a").close()
                return p
            except Exception:
                pass
    try:
        return os.path.join(tempfile.gettempdir(), "kkju_selfheal.json")
    except Exception:
        return "/tmp/kkju_selfheal.json"


_STATE = None
_STATE_LOCK = threading.Lock()


def _load_state():
    global _STATE
    if _STATE is None:
        try:
            p = _state_path()
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    _STATE = json.load(f)
            else:
                _STATE = {}
        except Exception:
            _STATE = {}
        _STATE.setdefault("current_host", _DEFAULT_HOST)
        _STATE.setdefault("candidates", list(_API_DOMAINS))
        _STATE.setdefault("redirects", [])
        _STATE.setdefault("api_ok", 0)
        _STATE.setdefault("api_fail", 0)
        _STATE.setdefault("last_ok", "")
        _STATE.setdefault("last_play_fail", None)
    return _STATE


def _save_state():
    try:
        p = _state_path()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(_load_state(), f, ensure_ascii=False)
    except Exception:
        pass


def _host():
    return _load_state().get("current_host") or _DEFAULT_HOST


_FAILS = []
_FAILS_LOCK = threading.Lock()


def _mark_fail():
    now = time.time()
    with _FAILS_LOCK:
        _FAILS.append(now)
        _FAILS[:] = [t for t in _FAILS if now - t < 60]
        n = len(_FAILS)
    if n >= 3:
        with _FAILS_LOCK:
            _FAILS[:] = []
        _heal_site_maybe()


def _probe_host(host):
    """API 域探测: 签名调 settings, code==200 即真 API 域"""
    try:
        j = _api("GET", "/api/app/settings", host=host)
        return j.get("code") == 200
    except Exception:
        return False


def _heal_site_maybe():
    st = _load_state()
    cur = st.get("current_host")
    for cand in list(st.get("candidates", [])):
        if cand == cur:
            continue
        if _probe_host(cand):
            st["current_host"] = cand
            st["redirects"] = (st.get("redirects") or [])
            st["redirects"].append("%s -> %s @%.0f" % (cur or "?", cand, time.time()))
            st["redirects"] = st["redirects"][-20:]
            _save_state()
            return True
    return False


# ---------- 播放自愈 ----------
_BAD_HOSTS = ("www.baidu.com", "baidu.com", "example.com", "localhost",
              "127.0.0.1", "0.0.0.0")


def _is_bad_direct(u):
    if not u or not (u.startswith("http://") or u.startswith("https://")):
        return True
    try:
        netloc = urllib.parse.urlsplit(u).netloc
        if any(b in netloc for b in _BAD_HOSTS):
            return True
        path = urllib.parse.urlsplit(u).path
        if "/404" in path or "/error" in path:
            return True
    except Exception:
        return True
    return False


def _resolve_url(pu):
    """线路条目 -> 可播直链: http 直链直接用; 引用串走 parseApi"""
    url = pu.get("url") or ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    parse_api = pu.get("parseApi") or ""
    if parse_api and url:
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                parse_api + url, headers={"User-Agent": _UA}), timeout=20, context=_ctx)
            d = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                d = gzip.decompress(d)
            j = json.loads(d.decode("utf-8", "replace"))
            u = j.get("url") or ""
            if j.get("code") == 200 and u.startswith("http"):
                return u
        except Exception:
            pass
    return ""


# ---------- Spider ----------
class Spider(_BaseSpider):
    def __init__(self):
        self.host = _host()

    def init(self, extend=""):
        if extend:
            try:
                ex = json.loads(extend)
                if ex.get("host"):
                    st = _load_state()
                    st["current_host"] = ex["host"]
                    if ex["host"] not in st["candidates"]:
                        st["candidates"].append(ex["host"])
                    _save_state()
            except Exception:
                pass
        return {}

    def getName(self):
        return SITE_NAME

    def localProxy(self, param):
        return None

    def destroy(self):
        return {}

    # 首页
    def homeContent(self, filter=False):
        try:
            j = _api("GET", "/api/app/categories")
            cats = j.get("data") or []
            if not cats:
                _mark_fail()
                return {"class": [{"type_id": "diag", "type_name": "ERR:分类无数据"}], "filters": {}}
            cls = [{"type_id": str(c.get("id")), "type_name": c.get("name")}
                   for c in cats if c.get("status") != 0]
            # 首页推荐内容 (recent 列表)
            try:
                jr = _api("GET", "/api/app/videos/recent", {"limit": 20})
                rd = jr.get("data") or {}
                lst = rd.get("list") if isinstance(rd, dict) else (rd or [])
                return {"class": cls, "filters": {}, "list": [self._card(it) for it in lst]}
            except Exception:
                return {"class": cls, "filters": {}}
        except Exception as e:
            _mark_fail()
            return {"class": [{"type_id": "diag", "type_name": "ERR:%s" % type(e).__name__}], "filters": {}}

    # 分类
    def categoryContent(self, tid, pg, filter, extend):
        try:
            if tid == "diag":
                return self._diag_cards()
            try:
                pg = int(pg)
            except Exception:
                pg = 1
            pg = max(1, pg)
            # 分类全量列表接口 (推荐位 recommend 只有几条, 用 categories/{id}/videos 分页)
            j = _api("GET", "/api/app/categories/%s/videos" % tid,
                     {"page": pg, "page_size": 28})
            d = j.get("data")
            items = []
            total = 0
            if isinstance(d, dict):
                items = d.get("list") or []
                total = d.get("total") or len(items)
            elif isinstance(d, list):
                items = d
                total = len(d)
            if not items:
                _mark_fail()
                return {"list": [{"vod_id": "err-net", "vod_name": "分类无数据",
                                  "vod_pic": "", "vod_remarks": "限流或失效", "vod_year": "", "vod_des": ""}],
                        "page": pg, "pagecount": 1, "limit": 24, "total": 0}
            return {"list": [self._card(it) for it in items],
                    "page": pg, "pagecount": 999, "limit": 24, "total": total}
        except Exception as e:
            _mark_fail()
            return {"list": [{"vod_id": "err-net", "vod_name": "分类异常",
                              "vod_pic": "", "vod_remarks": type(e).__name__, "vod_year": "", "vod_des": ""}],
                    "page": pg if isinstance(pg, int) else 1, "pagecount": 1, "limit": 24, "total": 0}

    @staticmethod
    def _card(it):
        return {"vod_id": str(it.get("id", "")), "vod_name": it.get("name") or "",
                "vod_pic": it.get("pic") or "",
                "vod_remarks": it.get("remarks") or ("%s集" % it.get("total") if it.get("total") else ""),
                "vod_year": str(it.get("year") or ""),
                "vod_des": (it.get("content") or "")[:120]}

    # 搜索
    def searchContent(self, key, quick, pg="1"):
        try:
            j = _api("GET", "/api/app/videos/search",
                     {"keyword": str(key), "limit": 48, "page": 1})
            d = j.get("data") or {}
            items = d.get("list") if isinstance(d, dict) else (d if isinstance(d, list) else [])
            if not items:
                return {"list": [{"vod_id": "err-search:无结果",
                                  "vod_name": "搜异:无结果", "vod_pic": "",
                                  "vod_remarks": "换个关键词", "vod_year": "", "vod_des": ""}],
                        "page": 1, "pagecount": 1, "limit": 24, "total": 0}
            return {"list": [self._card(it) for it in items],
                    "page": 1, "pagecount": 1, "limit": 24, "total": len(items)}
        except Exception as e:
            return {"list": [{"vod_id": "err-search:%s" % type(e).__name__,
                              "vod_name": "搜异:异常", "vod_pic": "",
                              "vod_remarks": "网络或限流", "vod_year": "", "vod_des": ""}],
                    "page": 1, "pagecount": 1, "limit": 24, "total": 0}

    # 详情
    def detailContent(self, ids):
        try:
            if isinstance(ids, list):
                ids = ids[0] if ids else ""
            vid = re.sub(r"\D", "", str(ids)) or ""
            if not vid:
                return {"list": [{"vod_id": "0", "vod_name": "无ID", "vod_pic": "",
                                  "vod_content": "缺id", "vod_play_from": "源1",
                                  "vod_play_url": "立即播放$"}]}
            j = _api("GET", "/api/app/videos/%s" % vid)
            d = j.get("data") or {}
            if not d:
                _mark_fail()
                return {"list": [{"vod_id": vid, "vod_name": "详情失败",
                                  "vod_pic": "", "vod_content": "请求失败或限流",
                                  "vod_play_from": "源1", "vod_play_url": "立即播放$"}]}
            groups = d.get("playGroups") or []
            froms = []
            urls = []
            for g in groups:
                code = g.get("code") or ""
                name = g.get("name") or code or "播放源"
                pu = g.get("playUrls") or []
                if not pu:
                    continue
                eps = []
                for it in pu:
                    ep_name = it.get("name") or ("第%s集" % (len(eps) + 1))
                    u = it.get("url") or ""
                    if not u:
                        continue
                    # 直链: url 即 m3u8; 引用: 播放时经 parseApi 解析
                    if u.startswith("http://") or u.startswith("https://"):
                        u = "%s|%s" % (u, code)  # 附加线路 code 供播放选择
                    else:
                        u = "%s|%s|%s" % (u, code, g.get("parseApi") or "")
                    eps.append("%s$%s" % (ep_name, u))
                if not eps:
                    continue
                urls.append("#".join(eps))
                froms.append(name)
            if not urls:
                urls = ["立即播放$"]
                froms = ["播放源1"]
            vod = {"vod_id": vid, "vod_name": d.get("name") or ("片%s" % vid),
                   "vod_pic": d.get("pic") or "",
                   "vod_content": d.get("content") or "",
                   "vod_director": d.get("director") or "",
                   "vod_actor": d.get("actor") or "",
                   "vod_type": d.get("categoryName") or "",
                   "vod_area": d.get("area") or "",
                   "vod_lang": d.get("lang") or "",
                   "vod_year": str(d.get("year") or ""),
                   "vod_remarks": d.get("remarks") or "",
                   "vod_play_from": "$$$".join(froms),
                   "vod_play_url": "$$$".join(urls)}
            return {"list": [vod]}
        except Exception as e:
            _mark_fail()
            return {"list": [{"vod_id": re.sub(r"\D", "", str(ids[0] if isinstance(ids, list) else ids)) or "0",
                              "vod_name": "详情异常", "vod_pic": "", "vod_content": type(e).__name__,
                              "vod_play_from": "源1", "vod_play_url": "立即播放$"}]}

    # 播放
    def playerContent(self, flag, id, vipFlags):
        st = _load_state()
        # url 格式: <raw>|<code>|<parseApi?>(直链无第三段); raw 可能本身含 | (NBY-xxx|sign)
        parts = id.rsplit("|", 2)
        raw = parts[0]
        code = parts[1] if len(parts) > 1 else ""
        parse_api = parts[2] if len(parts) > 2 else ""
        for attempt in range(3):
            try:
                if raw.startswith("http://") or raw.startswith("https://"):
                    u = raw
                else:
                    u = ""
                    if parse_api and raw:
                        try:
                            r = urllib.request.urlopen(urllib.request.Request(
                                parse_api + raw, headers={"User-Agent": _UA}), timeout=20, context=_ctx)
                            d = r.read()
                            if r.headers.get("Content-Encoding") == "gzip":
                                d = gzip.decompress(d)
                            j = json.loads(d.decode("utf-8", "replace"))
                            u = j.get("url") or ""
                            if j.get("code") != 200 or not u.startswith("http"):
                                u = ""
                        except Exception:
                            u = ""
                if _is_bad_direct(u):
                    raise RuntimeError("假链")
                st["api_ok"] = st.get("api_ok", 0) + 1
                st["last_ok"] = u[:80]
                _save_state()
                return {"parse": 0, "playUrl": "", "url": u}
            except Exception as e:
                st["api_fail"] = st.get("api_fail", 0) + 1
                if attempt < 2:
                    time.sleep(0.6)
                    continue
                st["last_play_fail"] = "%s|%s|%s" % (code, raw[:40], time.strftime("%m-%d %H:%M"))
                _save_state()
                _mark_fail()
                return {"parse": 0, "playUrl": "", "url": ""}

    # 诊断卡
    def _diag_cards(self):
        cards = []
        try:
            j = _api("GET", "/api/app/categories")
            cards.append(("1 分类API", "分类数=%d" % len(j.get("data") or [])))
        except Exception as e:
            cards.append(("1 分类API", "异常=%s" % type(e).__name__))
        try:
            j = _api("GET", "/api/app/videos/recent", {"limit": 10})
            d = j.get("data") or {}
            lst = d.get("list") if isinstance(d, dict) else (d or [])
            cards.append(("2 首页", "条目=%d" % len(lst)))
        except Exception as e:
            cards.append(("2 首页", "异常=%s" % type(e).__name__))
        try:
            j = _api("GET", "/api/app/videos/search", {"keyword": "公主", "limit": 5})
            d = j.get("data") or {}
            lst = d.get("list") if isinstance(d, dict) else (d or [])
            cards.append(("3 搜索", "条目=%d" % len(lst)))
        except Exception as e:
            cards.append(("3 搜索", "异常=%s" % type(e).__name__))
        try:
            j = _api("GET", "/api/app/videos/777")
            d = j.get("data") or {}
            cards.append(("4 详情", "名=%s 线路=%d" % (d.get("name"), len(d.get("playGroups") or []))))
        except Exception as e:
            cards.append(("4 详情", "异常=%s" % type(e).__name__))
        try:
            j = _api("GET", "/api/app/videos/777")
            d = j.get("data") or {}
            u = ""
            for g in (d.get("playGroups") or []):
                pu = (g.get("playUrls") or [])
                if pu:
                    u = _resolve_url(pu[0])
                    if u:
                        break
            cards.append(("5 播放", "url=%s" % (u[:60] if u else "解析失败")))
        except Exception as e:
            cards.append(("5 播放", "异常=%s" % type(e).__name__))
        st = _load_state()
        cards.append(("6 自愈状态",
                      "域名=%s 候选=%d 迁移=%s api成功%d/失败%d 最近播放失败=%s" % (
                          st.get("current_host"), len(st.get("candidates", [])),
                          st.get("redirects", ["无"])[-1] if st.get("redirects") else "无",
                          st.get("api_ok", 0), st.get("api_fail", 0),
                          st.get("last_play_fail") or "无")))
        return {"list": [{"vod_id": "err-%s" % k, "vod_name": k,
                          "vod_pic": "", "vod_remarks": v, "vod_year": "", "vod_des": ""}
                         for k, v in cards],
                "page": 1, "pagecount": 1, "limit": 24, "total": len(cards)}


# ---------- 沙盒测试 ----------
def main():
    s = Spider()
    print("== homeContent ==")
    h = s.homeContent()
    print("class:", [c["type_name"] for c in h.get("class", [])])
    print("== categoryContent(1 电视剧) ==")
    c = s.categoryContent("1", 1, False, {})
    lst = c.get("list", [])
    print("list=%d 首条=%s pic=%s remarks=%s" % (len(lst), lst[0]["vod_name"] if lst else "无",
                                                 (lst[0]["vod_pic"] or "")[:50] if lst else "",
                                                 lst[0]["vod_remarks"] if lst else ""))
    print("== searchContent(公主) ==")
    sc = s.searchContent("公主", 0)
    sl = sc.get("list", [])
    print("list=%d 首条=%s" % (len(sl), sl[0]["vod_name"] if sl else "无"))
    print("== detailContent(777) ==")
    d = s.detailContent(["777"])
    if d.get("list"):
        v = d["list"][0]
        print("name=%s 源=%d 线路=%s" % (v["vod_name"], len(v["vod_play_from"].split("$$$")), v["vod_play_from"]))
        print("导演=%s 演员=%s 地区=%s 年份=%s" % (v["vod_director"], v["vod_actor"][:20], v["vod_area"], v["vod_year"]))
    else:
        print("detail:", d)
    print("== playerContent(线路1 第1集) ==")
    if d.get("list"):
        v = d["list"][0]
        ep0 = v["vod_play_url"].split("$$$")[0].split("#")[0].split("$", 1)[1]
        p = s.playerContent("", ep0, [])
        print("parse=%s url=%s" % (p.get("parse"), (p.get("url") or "")[:70]))
    print("== 诊断卡 ==")
    diag = s.categoryContent("diag", 1, False, {})
    for it in diag.get("list", []):
        print(" ", it["vod_name"], "|", it["vod_remarks"])


if __name__ == "__main__":
    main()
