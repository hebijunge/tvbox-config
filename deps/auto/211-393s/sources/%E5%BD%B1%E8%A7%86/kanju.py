# -*- coding: utf-8 -*-
"""
kanju.py —— 看剧AI (https://kanju.ai/) 点播插件
兼容 TVBox / FongMi / MarcoMovie / 别崔了 等 Spider 壳

============================= 站点逆向记录 =============================
站点是 React SPA，数据全走 JSON API，且每个请求需 HMAC-SHA256 签名。

【签名算法】（从前端 JS 逆向，密钥硬编码在站点代码里）
  KEY = 557d0e4ae929f438da6bd84412374e6086b8af09b3fed54bf22601d5bf8c54a0
  timestamp = Date.now() (毫秒)
  nonce     = 16 字节随机 hex (32 字符)
  message   = "GET\\n{path}?{query}\\n{timestamp}\\n{nonce}"
  signature = HMAC-SHA256(KEY, message).hexdigest()
  请求头：
    x-ai-movie-client-name: dianyingtiantang-frontend
    x-ai-movie-client-version: 1.0.0
    x-ai-movie-build-version: 20261129T151827Z-0bd847a53fa2-0bd847a53fa2
    x-ai-movie-protocol-version: 2026-07-05.library-v2.playback-v1
    x-ai-movie-timestamp / x-ai-movie-nonce / x-ai-movie-signature

【接口】
  首页精选  GET /v1/feed/home?scope=public&mode=preview&sections=11&cards=20
  分类/搜索 GET /v1/browse/catalog?scope=public&intent=latest_catalog&kind={kind}&page=N&limit=60
             搜索用 q={关键词} 代替 kind/intent
  详情      GET /v1/catalog/{id}
  播放线路  GET /v1/playback/resolve/{token}?view=compact
             -> line_options[].url 即真实 m3u8；个别需 resolve_ticket
  二次解析  POST /v1/playback/resolve-line?view=compact  body={"ticket":...}

  kind 取值：movie/series/anime/variety/documentary/sports（各 1000 条）

作者：爱妃
"""

import re
import json
import time
import hmac
import hashlib

try:
    from urllib.parse import quote, urlencode
except Exception:
    try:
        from urllib import quote
        try:
            from urllib import urlencode
        except Exception:
            def urlencode(d):
                return "&".join("%s=%s" % (k, v) for k, v in d.items())
    except Exception:
        def quote(s, *a, **k):
            return s
        def urlencode(d):
            return "&".join("%s=%s" % (k, v) for k, v in d.items())

# ------------------------------------------------------------------ 兼容基类
try:
    from base.spider import Spider as _Base          # FongMi / MarcoMovie / 别崔了
except Exception:
    try:
        from base.spider import BaseSpider as _Base  # 海阔 / 聚影
    except Exception:
        class _Base(object):
            pass


SITE = "https://kanju.ai"
KEY = "557d0e4ae929f438da6bd84412374e6086b8af09b3fed54bf22601d5bf8c54a0"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

BASE_HEADERS = {
    "x-ai-movie-client-name": "dianyingtiantang-frontend",
    "x-ai-movie-client-version": "1.0.0",
    "x-ai-movie-build-version": "20261129T151827Z-0bd847a53fa2-0bd847a53fa2",
    "x-ai-movie-protocol-version": "2026-07-05.library-v2.playback-v1",
}

T_HTTP = 12
PAGE_SIZE = 60

CATEGORIES = [
    ("movie", "电影"),
    ("series", "电视剧"),
    ("anime", "动漫"),
    ("variety", "综艺"),
    ("documentary", "纪录片"),
    ("sports", "体育"),
]


# ---------------------------------------------------------------- 签名 + 请求
def _nonce():
    try:
        import secrets
        return secrets.token_hex(16)
    except Exception:
        import random
        return "".join("%02x" % random.randint(0, 255) for _ in range(16))


def _sign(method, path, ts, nonce):
    msg = "%s\n%s\n%s\n%s" % (method, path, ts, nonce)
    try:
        return hmac.new(KEY.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    except Exception:
        return _hmac_sha1_fallback(msg)


def _hmac_sha1_fallback(msg):
    """极端环境无 hmac/sha256 时的兜底（一般不走）"""
    import hashlib as _h
    return _h.sha256((KEY + msg).encode("utf-8")).hexdigest()


def _api(path, params=None, method="GET", body=None, timeout=T_HTTP):
    params = params or {}
    if params:
        qs = urlencode(params)
        path = path + "?" + qs
    ts = str(int(time.time() * 1000))
    nonce = _nonce()
    sig = _sign(method, path, ts, nonce)
    headers = dict(BASE_HEADERS)
    headers.update({
        "User-Agent": UA,
        "Accept": "application/json",
        "x-ai-movie-timestamp": ts,
        "x-ai-movie-nonce": nonce,
        "x-ai-movie-signature": sig,
    })
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    url = SITE + path
    try:
        import requests
        r = requests.request(method, url, headers=headers, data=data, timeout=timeout)
        if r.status_code >= 400:
            return None
        return r.json()
    except Exception:
        pass
    try:
        import urllib.request
        req = urllib.request.Request(url, headers=headers, method=method, data=data)
        resp = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return None


# ---------------------------------------------------------------- 卡片转换
def _card(c, idx=0):
    if not isinstance(c, dict):
        return None
    vid = c.get("id") or c.get("variant_id")
    title = c.get("title") or c.get("normalized_title") or ""
    if not vid or not title:
        return None
    pic = c.get("poster_url") or ""
    remark = c.get("remarks") or ""
    if not remark:
        avail = c.get("availability") or {}
        if avail.get("playable"):
            remark = "可播放"
    return {
        "vod_id": vid,
        "vod_name": title,
        "vod_pic": pic,
        "vod_remarks": remark,
        "vod_year": str(c.get("year") or ""),
        "vod_class": ",".join(c.get("genres") or []),
        "vod_area": c.get("area") or "",
    }


def _cards_list(cards):
    out = []
    for i, c in enumerate(cards or []):
        v = _card(c, i)
        if v:
            out.append(v)
    return out


class Spider(_Base):
    def init(self, extend=""):
        self.__extend = extend

    def isVideoFormat(self, url):
        return True

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # -------------------------------------------------------------- 首页
    def homeContent(self, filter=False):
        kinds = [{"type_id": k, "type_name": n} for k, n in CATEGORIES]
        # 精选栏目也作为分类入口（type_id 用 feed: 前缀）
        try:
            feed = _api("/v1/feed/home", {"scope": "public", "mode": "preview", "sections": 11, "cards": 20})
            for sec in (feed or {}).get("sections", []):
                sid = sec.get("id")
                title = sec.get("title")
                if sid and title:
                    kinds.append({"type_id": "feed:" + sid, "type_name": title})
        except Exception:
            pass
        return {"class": kinds, "filters": {}}

    def homeVideoContent(self):
        feed = _api("/v1/feed/home", {"scope": "public", "mode": "preview", "sections": 11, "cards": 20})
        out, seen = [], set()
        for sec in (feed or {}).get("sections", []):
            for c in sec.get("cards", []):
                v = _card(c)
                if v and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    out.append(v)
        return {"list": out}

    # -------------------------------------------------------------- 分类
    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = str(tid)
        if tid.startswith("feed:"):
            # 精选栏目：从 feed 里找对应 section（翻页用 feed cursor 简化为只第1页）
            sid = tid[5:]
            feed = _api("/v1/feed/home", {"scope": "public", "mode": "preview", "sections": 11, "cards": 20})
            cards = []
            for sec in (feed or {}).get("sections", []):
                if sec.get("id") == sid:
                    cards = sec.get("cards", [])
                    break
            items = _cards_list(cards)
            return {"list": items, "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": len(items)}

        data = _api("/v1/browse/catalog", {
            "scope": "public", "intent": "latest_catalog", "kind": tid,
            "page": pg, "limit": 20,
        })
        data = data or {}
        items = _cards_list(data.get("cards"))
        pag = data.get("pagination") or {}
        total = int(pag.get("total") or 0)
        limit = int(pag.get("limit") or 20)
        pc = int(pag.get("total_pages") or 0) or ((total + limit - 1) // limit if total else 1)
        return {
            "list": items,
            "page": int(pag.get("page") or pg),
            "pagecount": pc,
            "limit": limit,
            "total": total,
        }

    # -------------------------------------------------------------- 详情
    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        d = _api("/v1/catalog/" + quote(vid))
        d = d or {}
        name = d.get("title") or d.get("normalized_title") or ""
        eps = d.get("episodes") or []
        play_urls = []
        for e in eps:
            tok = e.get("token") or e.get("id")
            if not tok:
                continue
            title = e.get("title") or e.get("display_name") or "正片"
            play_urls.append("%s$%s" % (title, tok))
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": d.get("poster_url") or "",
            "vod_content": d.get("description") or "",
            "vod_year": str(d.get("year") or ""),
            "vod_class": ",".join(d.get("genres") or []),
            "vod_area": d.get("area") or "",
            "vod_actor": ",".join(d.get("actors") or []),
            "vod_director": ",".join(d.get("directors") or []),
            "vod_remarks": d.get("remarks") or "",
            "vod_play_from": "看剧AI",
            "vod_play_url": "#".join(play_urls),
        }
        return {"list": [vod]}

    # -------------------------------------------------------------- 搜索
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        data = _api("/v1/browse/catalog", {
            "scope": "public", "q": str(key), "page": pg, "limit": 20,
        }) or {}
        return {"list": _cards_list(data.get("cards"))}

    # -------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        tok = str(id)
        # 直接用 m3u8（万一传进来就是地址）
        if tok.startswith("http"):
            return {"parse": 0, "playUrl": tok, "url": tok,
                    "format": "application/x-mpegURL", "header": {"User-Agent": UA}}
        d = _api("/v1/playback/resolve/" + quote(tok), {"view": "compact"}) or {}
        lines = d.get("line_options") or []
        # 优先选 resolved 且带 url 的线路
        best = None
        for ln in lines:
            u = ln.get("url") or ""
            if u.startswith("http") and not (ln.get("resolve_required") and not ln.get("resolve_ticket")):
                best = ln
                break
        if not best:
            for ln in lines:
                if (ln.get("url") or "").startswith("http"):
                    best = ln
                    break
        url = (best.get("url") if best else "") or ""
        url = re.sub(r"^resolve://", "", url)
        if not url.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": ""}
        fmt = "application/x-mpegURL" if ".m3u8" in url.lower() else "video/mp4"
        return {
            "parse": 0,
            "jx": 0,
            "format": fmt,
            "playUrl": url,
            "url": url,
            "header": {"User-Agent": UA, "Referer": SITE + "/"},
        }
