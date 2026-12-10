# coding: utf-8
# ============================================================================
# X短剧（xaidrama.com）TVBox / FongMi PY 源
# ----------------------------------------------------------------------------
# 站点：Next.js SSR 前台（https://xaidrama.com/theater）+ 独立 JSON API
#       （https://api.xaidrama.com/api/v1/app/*，Cloudflare 前置）
# 结论（2026-11 实测）：
#   1) 前台页面里没有播放地址，全部数据都在 API 里，直接打 API 最快；
#      /api/v1/app/dramas/discover?page=&size=&sort=heat|latest&genre=live|ai|anime
#      &tag_ids=<题材UUID>  → {items[{id,title,cover_url,description,slug,episode_count,
#      free_episode_count,tags[],heat,completion_status,...}],page,size,total}
#      size 上限 50（写 60/100 会被夹回 18）；status/completion_status 过滤参数无效，
#      只能靠 genre 与 tag_ids 收窄。
#   2) 分集：GET /api/v1/app/content/drama/{id}/chapters
#      → items[{id,name:"第 N 集",sort,duration_seconds,access_type:"free",
#              coin_price,public_playback_url:"/api/v1/app/media/public/dramas/{d}/episodes/{e}"}]
#      网页端 web_trial_episodes=9999，实测 2041 部全部 access_type=free、coin_price=0。
#   3) 播放：GET 上面那个 public_playback_url 会回 302，Location 形如
#      /api/v1/app/media/drama/{id}?ticket=<JWT>，跟随后拿到
#      Content-Type: application/vnd.apple.mpegurl 的 m3u8：
#        #EXT-X-KEY:METHOD=AES-128,URI="/api/v1/app/media/hls-key/{d}/{e}?ticket=…&kv=1",IV=0x…
#        分片为绝对地址 https://img.xaidrama.com/hls/{d}/{e}/fs_000.ts
#      JWT 里 exp 约 28 分钟，因此每次 playerContent 现取，不缓存长于 20 分钟。
#   4) 分片与 hls-key 裸请求即可（带不带 UA / Referer 都 206/200），m3u8 也是
#      application/vnd.apple.mpegurl → 直接 parse=0 交给播放器，不需要本机网关；
#      网关只作为兜底（某些壳不允许 302 或跨域取 key 时用 /m + /s）。
#   5) 封面 https://img.xaidrama.com/drama/cover/**.jpg 直连 200（ffd8ff）。
# ============================================================================
import base64
import json
import re
import time
import threading
from urllib.parse import quote, urljoin

import requests
from requests.adapters import HTTPAdapter

from base.spider import Spider


MAIN = "https://xaidrama.com"
API = "https://api.xaidrama.com"

ROUTES = {
    "home": "/api/v1/app/home",
    "discover": "/api/v1/app/dramas/discover",
    "filters": "/api/v1/app/dramas/filters",
    "detail": "/api/v1/app/content/drama/%s",
    "chapters": "/api/v1/app/content/drama/%s/chapters",
    "search": "/api/v1/app/search",
    "rank": "/api/v1/app/drama-rank",
    "topics": "/api/v1/app/topics",
    "public": "/api/v1/app/media/public/dramas/%s/episodes/%s",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

PAGE_SIZE = 30          # API 上限 50
TICKET_TTL = 1200.0     # ticket 实际 exp ≈ 28 分钟，这里留余量
LIST_TTL = 600.0

STATE = {"cats": [], "cats_ts": 0.0, "tags": {}, "tags_ts": 0.0}
LOCK = threading.RLock()

_CACHE = {}
_CACHE_LOCK = threading.RLock()
_CACHE_TTL = 600.0
_CACHE_MAX = 96


def _cache_get(key):
    with _CACHE_LOCK:
        it = _CACHE.get(key)
        if not it:
            return None
        ts, val = it
        if time.time() - ts > _CACHE_TTL:
            _CACHE.pop(key, None)
            return None
        return val


def _cache_put(key, val):
    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_MAX:
            for k in sorted(_CACHE, key=lambda x: _CACHE[x][0])[:8]:
                _CACHE.pop(k, None)
        _CACHE[key] = (time.time(), val)


def _b64(s):
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")


def _unb64(s):
    s = s + "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode("ascii")).decode("utf-8")


def _dig(d, *keys):
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _sess():
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": MAIN,
        "Referer": MAIN + "/",
        "X-Content-Lang": "zh",
    })
    ad = HTTPAdapter(pool_connections=16, pool_maxsize=32, max_retries=0)
    s.mount("https://", ad)
    s.mount("http://", ad)
    try:
        requests.packages.urllib3.disable_warnings()
    except Exception:
        pass
    return s


# ---------------------------------------------------------------- media probe
def _probe(url, magic=b"#EXTM3U", tries=2, tmo=(4, 10)):
    """只读头部验魔数：m3u8 看 #EXTM3U，分片看 0x47，图片看 ffd8/8950/5249。"""
    for _ in range(max(1, tries)):
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Range": "bytes=0-63"},
                             timeout=tmo, verify=False, stream=True)
            head = r.raw.read(64, decode_content=True) or b""
            r.close()
            if head and head[:len(magic)] == magic:
                return True
            if magic == b"#EXTM3U" and b"#EXT" in head:
                return True
            if magic == b"\x47" and head[:1] == b"\x47":
                return True
        except Exception:
            time.sleep(0.2)
    return False


def _img_ok(b):
    return b[:3] == b"\xff\xd8\xff" or b[:4] == b"\x89PNG" or b[:4] == b"RIFF" or b[:6] == b"GIF89a"


# ---------------------------------------------------------------- local gateway
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs


class _GwHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, extra=None, head_only=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head_only:
            try:
                self.wfile.write(body)
            except Exception:
                pass

    def do_HEAD(self):
        self.do_GET(head_only=True)

    def do_GET(self, head_only=False):
        try:
            sp = self.server.spider
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path in ("/m", "/m.m3u8"):
                body = sp._playlist(qs.get("id", [""])[0])
                return self._send(200, body, "application/vnd.apple.mpegurl",
                                  {"Cache-Control": "no-cache"}, head_only)
            if u.path == "/s":
                v = qs.get("u", [""])[0]
                if v and not v.startswith("http"):
                    try:
                        v = _unb64(v)
                    except Exception:
                        pass
                return sp._stream_seg(self, v, head_only)
            return self._send(404, b"nf", "text/plain")
        except Exception as e:
            try:
                self._send(502, str(e).encode("utf-8")[:200], "text/plain")
            except Exception:
                pass


class _GwSrv(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _boot_gw(sp):
    for port in range(12101, 12121):
        try:
            srv = _GwSrv(("127.0.0.1", port), _GwHandler)
            srv.spider = sp
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            return port
        except Exception:
            continue
    return 0


class Spider(Spider):

    def getName(self):
        return "X短剧"

    def init(self, extend=""):
        self.s = _sess()
        self.port = 0
        try:
            self.port = _boot_gw(self)
        except Exception:
            self.port = 0
        return self

    # ------------------------------------------------------------- http helpers
    def _api(self, path, params=None, tries=2, tmo=(5, 14)):
        url = API + path
        last = None
        for i in range(max(1, tries)):
            try:
                r = self.s.get(url, params=params, timeout=tmo, verify=False)
                if r.status_code >= 400:
                    last = "http%d" % r.status_code
                else:
                    d = r.json()
                    if isinstance(d, dict):
                        if d.get("code") in ("OK", "ok") or "data" in d:
                            return d.get("data") if "data" in d else d
                        last = "code:%s" % d.get("code")
                    else:
                        last = "notjson"
            except Exception as e:
                last = str(e)[:60]
            time.sleep(0.3 * (i + 1))
        return None

    # ------------------------------------------------------------------ helpers
    def _cats(self):
        with LOCK:
            if STATE["cats"] and time.time() - STATE["cats_ts"] < 6 * 3600:
                return STATE["cats"]
        base = [
            ("heat", "推荐"),
            ("latest", "最新"),
            ("ai", "AI漫剧"),
            ("live", "真人短剧"),
            ("aud:男频", "男频"),
            ("aud:女频", "女频"),
        ]
        cats = list(base)
        dims = None
        d = self._api(ROUTES["filters"])
        if isinstance(d, dict):
            dims = d.get("dimensions") or []
        tags = {}
        for dim in (dims or []):
            name = dim.get("dimension")
            for t in (dim.get("tags") or []):
                tags.setdefault(name or "x", []).append((str(t.get("id")), str(t.get("name"))))
        with LOCK:
            STATE["tags"] = tags
            STATE["tags_ts"] = time.time()
            for tid, tname in (tags.get("theme") or [])[:15]:
                cats.append(("t:" + tid, tname))
            STATE["cats"] = cats
            STATE["cats_ts"] = time.time()
        return cats

    def _filters(self):
        tags = None
        with LOCK:
            if STATE["tags"]:
                tags = STATE["tags"]
        if not tags:
            self._cats()
            with LOCK:
                tags = STATE["tags"]
        themes = [{"n": "全部", "v": ""}] + [{"n": n, "v": i} for i, n in (tags.get("theme") or [])]
        return [
            {"key": "tag", "name": "题材", "value": themes},
            {"key": "aud", "name": "受众", "value": [
                {"n": "全部", "v": ""}, {"n": "男频", "v": "男频"}, {"n": "女频", "v": "女频"}]},
            {"key": "sort", "name": "排序", "value": [
                {"n": "最热", "v": "heat"}, {"n": "最新", "v": "latest"}]},
        ]

    def _pic(self, u):
        u = (u or "").strip()
        if not u or u.startswith("data:"):
            return ""
        if u.startswith("//"):
            u = "https:" + u
        if u.startswith("/"):
            u = urljoin(MAIN + "/", u)
        return u

    def _cards(self, items):
        out = []
        seen = set()
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            did = str(it.get("id") or "")
            if not did or did in seen:
                continue
            seen.add(did)
            title = (it.get("title") or it.get("title_en") or did).strip()
            eps = it.get("episode_count") or it.get("chapter_count") or 0
            st = "完结" if it.get("completion_status") == "completed" else "连载"
            if it.get("genre") == "ai":
                st += " · AI"
            rem = "%s · 全%s集" % (st, eps) if eps else st
            out.append({
                "vod_id": did,
                "vod_name": title,
                "vod_pic": self._pic(it.get("cover_url") or it.get("cover")),
                "vod_remarks": rem,
                "vod_year": "",
            })
        return out

    # ------------------------------------------------------------ six interfaces
    def homeContent(self, filter=False):
        cats = self._cats()
        res = {"class": [{"type_id": t, "type_name": n} for t, n in cats]}
        if filter:
            res["filters"] = {t: self._filters() for t, _n in cats}
        return res

    def homeVideoContent(self):
        d = self._api(ROUTES["home"])
        items = []
        if isinstance(d, dict):
            for sec in (d.get("sections") or []):
                for it in (sec.get("items") or []):
                    items.append(it)
            for it in (d.get("banners") or []):
                items.append(it)
        if not items:
            dd = self._api(ROUTES["discover"], {"page": 1, "size": PAGE_SIZE, "sort": "heat"})
            items = (dd or {}).get("items") or []
        return {"list": self._cards(items)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        ext = extend or {}
        params = {"page": pg, "size": PAGE_SIZE, "sort": "heat"}
        tid = str(tid or "heat")
        if tid == "latest":
            params["sort"] = "latest"
        elif tid == "ai":
            params["genre"] = "ai"
        elif tid == "live":
            params["genre"] = "live"
        elif tid.startswith("t:"):
            params["tag_ids"] = tid[2:]
        elif tid.startswith("aud:"):
            aud = tid[4:]
        aud = tid[4:] if tid.startswith("aud:") else ""
        if aud:
            with LOCK:
                tags = STATE["tags"] or {}
            for tag_id, tag_name in (tags.get("audience") or []):
                if tag_name == aud:
                    params["tag_ids"] = tag_id
                    break
        if ext.get("sort") in ("heat", "latest"):
            params["sort"] = ext["sort"]
        if ext.get("tag"):
            params["tag_ids"] = ext["tag"]
        if ext.get("aud"):
            aud = ext["aud"]
            with LOCK:
                tags = STATE["tags"] or {}
            for tag_id, tag_name in (tags.get("audience") or []):
                if tag_name == aud:
                    params["tag_ids"] = tag_id
                    break
        d = self._api(ROUTES["discover"], params)
        items = (d or {}).get("items") or []
        total = (d or {}).get("total") or 0
        cards = self._cards(items)
        pc = max(1, int((total + PAGE_SIZE - 1) // PAGE_SIZE)) if total else max(1, pg)
        return {"list": cards, "page": pg, "pagecount": pc, "limit": PAGE_SIZE, "total": total}

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        if "|" in vid:
            vid = vid.split("|")[0]
        d = self._api(ROUTES["detail"] % vid) or {}
        ch = self._api(ROUTES["chapters"] % vid) or {}
        eps = (ch.get("items") if isinstance(ch, dict) else ch) or []
        title = (d.get("title") or d.get("title_en") or vid).strip()
        cover = self._pic(d.get("cover_url") or d.get("cover_wide_url"))
        tags = d.get("tags") or []
        tag_s = " / ".join([str(t.get("name")) for t in tags if isinstance(t, dict)])[:120]
        desc = (d.get("description") or d.get("seo_description") or "").strip()
        total = d.get("chapter_count") or len(eps)
        st = "完结" if d.get("completion_status") == "completed" else "连载"
        lines, urls = [], []
        for e in eps:
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id") or "")
            if not eid:
                continue
            name = str(e.get("name") or ("第%s集" % e.get("sort")))
            name = name.replace(" ", "")
            urls.append("%s$%s|%s" % (name, vid, eid))
        if urls:
            lines.append("X短剧")
        content = []
        if tag_s:
            content.append("题材：%s" % tag_s)
        content.append("%s · 共%s集 · 网页端全部免费（web_trial_episodes=9999）" % (st, total))
        if desc:
            content.append(desc[:900])
        return {"list": [{
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": cover,
            "vod_year": str(d.get("season_no") or ""),
            "vod_area": "国产",
            "vod_remarks": "%s · 全%s集" % (st, total),
            "vod_actor": "",
            "vod_director": "",
            "vod_content": "\n".join(content),
            "vod_play_from": "$$$".join(lines) if lines else "X短剧",
            "vod_play_url": "#".join(urls) if urls else "正片$%s|" % vid,
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        key = (key or "").strip()
        d = self._api(ROUTES["search"], {"q": key, "page": pg, "size": PAGE_SIZE}) or {}
        items = d.get("dramas") or d.get("fallback_dramas") or []
        total = d.get("total") or 0
        pc = max(1, int((total + PAGE_SIZE - 1) // PAGE_SIZE)) if total else pg
        return {"list": self._cards(items), "page": pg, "pagecount": pc,
                "limit": PAGE_SIZE, "total": total}

    # ------------------------------------------------------------------ playback
    def _resolve_play(self, vid, eid):
        """一次请求搞定：跟 302 拿最终 m3u8 地址，同时用 Range 验前 512B 是不是 #EXTM3U。
        返回 (url, ok)。url 带 ticket，可直接交播放器（分片绝对、key 根相对也落在 api 上）。"""
        key = "tk:%s:%s" % (vid, eid)
        hit = _cache_get(key)
        if hit:
            return hit, True
        pub = API + ROUTES["public"] % (quote(vid), quote(eid))
        url, ok = pub, False
        for i in range(2):
            try:
                r = self.s.get(pub, headers={"Range": "bytes=0-511"},
                               timeout=(5, 14), verify=False, stream=True)
                if r.status_code in (200, 206):
                    head = r.raw.read(512, decode_content=True) or b""
                    final = r.url or pub
                    r.close()
                    if b"#EXTM3U" in head:
                        return final, True
                    if final and final != pub:
                        url, ok = final, True
                        break
                else:
                    r.close()
            except Exception:
                pass
            time.sleep(0.3 * (i + 1))
        if ok:
            _cache_put(key, url)
        return url, ok

    def _ticket_url(self, vid, eid):
        return self._resolve_play(vid, eid)[0]

    def _playlist(self, tok):
        """网关 /m：把 m3u8 取回来，key 的 URI 补成绝对地址后原样给出。"""
        try:
            vid, eid = _unb64(tok).split("|", 1)
        except Exception:
            return b"#EXTM3U\n"
        url = self._ticket_url(vid, eid)
        txt = ""
        for _ in range(3):
            try:
                r = requests.get(url, headers={"User-Agent": UA, "Referer": MAIN + "/"},
                                 timeout=(5, 14), verify=False)
                if r.status_code == 200 and "#EXTM3U" in r.text:
                    txt = r.text
                    break
            except Exception:
                time.sleep(0.3)
        if not txt:
            return b"#EXTM3U\n"
        out = []
        for ln in txt.splitlines():
            if ln.startswith("#EXT-X-KEY") and 'URI="' in ln:
                ln = re.sub(r'URI="(/[^"]*)"', lambda m: 'URI="%s%s"' % (API, m.group(1)), ln)
            out.append(ln)
        return ("\n".join(out) + "\n").encode("utf-8")

    def _stream_seg(self, h, url, head_only=False):
        """网关 /s：兜底直通分片（转发 Range，先取全再回）。"""
        if not url:
            h.send_error(400, "no url")
            return
        rng = h.headers.get("Range") or ""
        lo, hi = 0, None
        m = re.match(r"bytes=(\d+)-(\d*)", rng or "")
        if m:
            lo = int(m.group(1))
            hi = int(m.group(2)) if m.group(2) else None
        hd = {"User-Agent": UA, "Accept-Encoding": "identity"}
        if rng:
            hd["Range"] = rng
        body, total = b"", None
        try:
            r = requests.get(url, headers=hd, timeout=(5, 20), verify=False, stream=True)
            if r.status_code in (200, 206):
                cr = r.headers.get("Content-Range") or ""
                if "/" in cr:
                    try:
                        total = int(cr.rsplit("/", 1)[1])
                    except Exception:
                        total = None
                need = (hi - lo + 1) if hi is not None else None
                for chunk in r.iter_content(65536):
                    body += chunk
                    if need and len(body) >= need:
                        break
                if total is None:
                    cl = r.headers.get("Content-Length")
                    total = (int(cl) if cl and cl.isdigit() else None)
            r.close()
        except Exception:
            pass
        if not body:
            h.send_error(502, "upstream")
            return
        if hi is not None:
            body = body[:hi - lo + 1]
        code = 206 if (rng and body) else 200
        extra = {}
        if code == 206:
            end = lo + len(body) - 1
            extra["Content-Range"] = "bytes %d-%d/%s" % (lo, end, total if total else "*")
        h._send(code, body, "video/mp2t", extra, head_only)

    def playerContent(self, flag, pid, vipFlags):
        pid = str(pid or "")
        vid, eid = (pid.split("|", 2) + ["", ""])[:2] if "|" in pid else (pid, "")
        if not eid:
            ch = self._api(ROUTES["chapters"] % vid) or {}
            eps = (ch.get("items") if isinstance(ch, dict) else ch) or []
            if eps and isinstance(eps[0], dict):
                eid = str(eps[0].get("id") or "")
        if not vid or not eid:
            return {"parse": 1, "playUrl": "", "url": MAIN + "/theater", "header": ""}
        url, ok = self._resolve_play(vid, eid)
        if ok:
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": MAIN + "/"}}
        if self.port:
            gw = "http://127.0.0.1:%d/m.m3u8?id=%s" % (self.port, _b64("%s|%s" % (vid, eid)))
            if _probe(gw, magic=b"#EXTM3U", tries=2, tmo=(5, 12)):
                return {"parse": 0, "playUrl": "", "url": gw, "header": ""}
        return {"parse": 1, "playUrl": "", "url": MAIN + "/theater", "header": ""}

    # ------------------------------------------------------------------- misc
    def isVideoFormat(self, url):
        u = (url or "").lower()
        return (".m3u8" in u) or (".mp4" in u) or ("/media/" in u and "ticket=" in u)

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return None

    def destroy(self):
        try:
            self.s.close()
        except Exception:
            pass
