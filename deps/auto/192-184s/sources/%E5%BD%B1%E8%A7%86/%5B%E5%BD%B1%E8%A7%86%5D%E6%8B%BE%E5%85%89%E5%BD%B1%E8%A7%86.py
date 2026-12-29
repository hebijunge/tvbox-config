import base64
import html
import json
import random
import re
import threading
import time
from urllib.parse import quote

import requests

from base.spider import Spider

SITE = "https://tv.time1080.xyz"
API = SITE + "/api/proxy.php"
HOT_API = SITE + "/api/quark_hot.php"
JX = "https://jx.lxyy.club"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"

CLASSES = [
    {"type_id": "hot_movie", "type_name": "电影热榜"},
    {"type_id": "hot_tv", "type_name": "电视剧热榜"},
    {"type_id": "hot_anime", "type_name": "动漫热榜"},
    {"type_id": "hot_variety", "type_name": "综艺热榜"},
    {"type_id": "hot_short", "type_name": "短剧热榜"},
]
HOT_MAP = {
    "hot_movie": "movie",
    "hot_tv": "tv",
    "hot_anime": "anime",
    "hot_variety": "variety",
    "hot_short": "short",
}
LINE_NAMES = {
    "qiyi": "爱奇艺",
    "iqiyi": "爱奇艺",
    "qq": "腾讯",
    "youku": "优酷",
    "mgtv": "芒果",
    "bilibili": "B站",
}
FALLBACK_ROUTES = ["5574ef209f3fff55", "f35b4726661b7cfa", "521f02885e3fa948", "b12333abbdc7a45b"]


class Spider(Spider):
    _lock = threading.Lock()
    _hot_cache = {}
    _search_cache = {}
    _resolve_cache = {}
    _last_search = 0.0

    def getName(self):
        return "拾光影视"

    def init(self, extend=""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
        self.headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        try:
            requests.packages.urllib3.disable_warnings()
        except Exception:
            pass

    def _encode(self, obj):
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")

    def _decode(self, token):
        s = str(token or "")
        pad = "=" * (-len(s) % 4)
        return json.loads(base64.urlsafe_b64decode(s + pad).decode("utf-8"))

    def _get_json(self, url, referer=None, timeout=15):
        hd = {"Referer": referer or (SITE + "/")}
        for attempt in range(2):
            try:
                r = self.session.get(url, headers=hd, timeout=timeout)
                if r.status_code == 200:
                    data = r.json()
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
            if attempt == 0:
                time.sleep(0.4)
        return {}

    def _hot(self, cat, page):
        key = (cat, page)
        now = time.time()
        with self._lock:
            hit = self._hot_cache.get(key)
            if hit and now - hit[0] < 120:
                return hit[1]
        data = self._get_json(HOT_API + "?category=" + quote(cat) + "&page=" + str(page), timeout=15)
        items = data.get("items")
        if not isinstance(items, list):
            items = []
        res = (items, bool(data.get("has_more")))
        if items:
            with self._lock:
                if len(self._hot_cache) > 120:
                    self._hot_cache.clear()
                self._hot_cache[key] = (now, res)
        return res

    def _throttle(self):
        with self._lock:
            now = time.time()
            wait = 1.2 - (now - Spider._last_search)
            if wait < 0:
                wait = 0.0
            Spider._last_search = now + wait
        if wait > 0:
            time.sleep(wait)

    def _search_raw(self, kw, page):
        key = (kw, page)
        now = time.time()
        with self._lock:
            hit = self._search_cache.get(key)
            if hit and now - hit[0] < 300:
                return hit[1]
        self._throttle()
        url = API + "?action=search&wd=" + quote(kw) + "&page=" + str(page)
        data = self._get_json(url, referer=SITE + "/search.php", timeout=20)
        if not data.get("success"):
            data = {}
        if data.get("results"):
            with self._lock:
                if len(self._search_cache) > 200:
                    self._search_cache.clear()
                self._search_cache[key] = (now, data)
        return data

    def _hot_vod(self, it):
        if not isinstance(it, dict):
            return None
        name = str(it.get("name") or "").strip()
        if not name:
            return None
        pic = str(it.get("pic") or "").strip()
        if not pic:
            pp = str(it.get("poster_proxy") or "").strip()
            if pp:
                pic = pp if pp.startswith("http") else SITE + "/" + pp.lstrip("/")
        year = str(it.get("year") or "").strip()
        content = re.sub(r"<[^>]+>", "", str(it.get("content") or "")).strip()
        token = self._encode({"n": name, "p": pic, "y": year, "c": content})
        return {
            "vod_id": "h." + token,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": (year + " · 热搜榜") if year else "热搜榜",
            "vod_year": year,
            "vod_content": content,
        }

    def _search_vod(self, it):
        if not isinstance(it, dict):
            return None
        name = str(it.get("name") or "").strip()
        vid = str(it.get("id") or "").strip()
        if not name or not vid:
            return None
        year = str(it.get("year") or "").strip()
        sn = str(it.get("source_name") or "").strip()
        remarks = str(it.get("remarks") or "").strip()
        tag = " · ".join(x for x in (year, sn) if x) or remarks
        return {
            "vod_id": "s." + self._encode({"s": str(it.get("source") or ""), "i": vid}),
            "vod_name": name,
            "vod_pic": str(it.get("pic") or "").strip(),
            "vod_remarks": tag,
            "vod_year": year,
            "vod_content": re.sub(r"<[^>]+>", "", str(it.get("content") or "")).strip(),
        }

    def homeContent(self, filter):
        items, _ = self._hot("movie", 1)
        lst = []
        seen = set()
        for it in items:
            v = self._hot_vod(it)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                lst.append(v)
        return {"class": CLASSES, "filters": {}, "list": lst[:30]}

    def homeVideoContent(self):
        return {"list": self.homeContent(True).get("list", [])}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "")
        cat = HOT_MAP.get(tid, "movie")
        page = int(pg) if str(pg).isdigit() else 1
        items, has_more = self._hot(cat, page)
        lst = []
        seen = set()
        for it in items:
            v = self._hot_vod(it)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                lst.append(v)
        pagecount = page + 1 if has_more else page
        total = (page - 1) * 40 + len(lst) + (40 if has_more else 0)
        return {"page": page, "pagecount": pagecount, "limit": 40, "total": total, "list": lst}

    def searchContent(self, key, quick, pg=1):
        kw = str(key or "").strip()
        page = int(pg) if str(pg).isdigit() else 1
        if not kw:
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        data = self._search_raw(kw, page)
        results = data.get("results")
        if not isinstance(results, list):
            results = []
        lst = []
        seen = set()
        for it in results:
            v = self._search_vod(it)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                lst.append(v)
        pagecount = page if not lst else page + 1
        return {"page": page, "pagecount": pagecount, "limit": len(lst), "total": len(lst), "list": lst}

    def _fetch_detail(self, src, vid):
        if not vid:
            return None
        url = API + "?action=detail&source=" + quote(src) + "&id=" + quote(vid)
        data = self._get_json(url, referer=SITE + "/play.php", timeout=20)
        det = data.get("details")
        if isinstance(det, list) and det and isinstance(det[0], dict):
            return det[0]
        return None

    def _is_direct(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", url or "", re.I))

    def _ep_token(self, url):
        kind = "m3u8" if self._is_direct(url) else "page"
        return "e." + self._encode({"u": url, "k": kind})

    def _clean_name(self, name):
        s = re.sub(r"[#$]", " ", str(name or ""))
        s = re.sub(r"\s+", " ", s).strip()
        return s or "正片"

    def _line_name(self, raw, used):
        key = str(raw or "").strip()
        low = key.lower()
        name = ""
        if low in LINE_NAMES:
            name = LINE_NAMES[low]
        if not name:
            for k, v in LINE_NAMES.items():
                if k in low:
                    name = v
                    break
        if not name:
            name = key or "线路"
        base = name
        idx = 2
        while name in used:
            name = "%s%d" % (base, idx)
            idx += 1
        used.add(name)
        return name

    def _build_vod(self, vod_id, d):
        used = set()
        lines = []
        urls = []
        groups = d.get("episodes")
        if isinstance(groups, list):
            for g in groups:
                if not isinstance(g, dict):
                    continue
                eps = g.get("episodes")
                if not isinstance(eps, list):
                    continue
                items = []
                for e in eps:
                    if not isinstance(e, dict):
                        continue
                    u = str(e.get("url") or "").strip()
                    if not u:
                        continue
                    items.append(self._clean_name(e.get("name")) + "$" + self._ep_token(u))
                if items:
                    lines.append(self._line_name(g.get("group"), used))
                    urls.append("#".join(items))
        if not lines:
            pu = str(d.get("play_url") or "").strip()
            if pu:
                for chunk in pu.split("$$$"):
                    items = []
                    for seg in chunk.split("#"):
                        seg = seg.strip()
                        if "$" not in seg:
                            continue
                        nm, u = seg.split("$", 1)
                        u = u.strip()
                        if not u:
                            continue
                        items.append(self._clean_name(nm or ("第%d集" % (len(items) + 1))) + "$" + self._ep_token(u))
                    if items:
                        lines.append(self._line_name("", used))
                        urls.append("#".join(items))
        return {
            "vod_id": vod_id,
            "vod_name": str(d.get("name") or "").strip(),
            "vod_pic": str(d.get("pic") or "").strip(),
            "vod_year": str(d.get("year") or "").strip(),
            "vod_area": str(d.get("area") or "").strip(),
            "vod_lang": str(d.get("lang") or "").strip(),
            "vod_director": str(d.get("director") or "").strip(),
            "vod_actor": str(d.get("actor") or "").strip(),
            "vod_content": str(d.get("content") or "").strip() + ("" if lines else "\n\n暂无可用播放资源"),
            "vod_remarks": str(d.get("remarks") or "").strip(),
            "vod_play_from": "$$$".join(lines),
            "vod_play_url": "$$$".join(urls),
        }

    def _detail_from_hot(self, token):
        try:
            info = self._decode(token)
        except Exception:
            return {"list": []}
        name = str(info.get("n") or "").strip()
        if not name:
            return {"list": []}
        data = self._search_raw(name, 1)
        results = data.get("results")
        if not isinstance(results, list):
            results = []
        best = None
        for it in results:
            if isinstance(it, dict) and str(it.get("name") or "").strip() == name:
                best = it
                break
        if best is None and results and isinstance(results[0], dict):
            best = results[0]
        if best is None:
            return {"list": []}
        d = self._fetch_detail(str(best.get("source") or ""), str(best.get("id") or ""))
        if not d:
            return {"list": []}
        v = self._build_vod("h." + token, d)
        if not v.get("vod_pic"):
            v["vod_pic"] = str(info.get("p") or "")
        if not v.get("vod_content"):
            v["vod_content"] = str(info.get("c") or "")
        if not v.get("vod_year"):
            v["vod_year"] = str(info.get("y") or "")
        return {"list": [v]}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, list) and ids else str(ids or "")
        raw = str(raw or "")
        if raw.startswith("h."):
            return self._detail_from_hot(raw[2:])
        if raw.startswith("s."):
            try:
                obj = self._decode(raw[2:])
            except Exception:
                return {"list": []}
            d = self._fetch_detail(str(obj.get("s") or ""), str(obj.get("i") or ""))
            if not d:
                return {"list": []}
            return {"list": [self._build_vod(raw, d)]}
        return {"list": []}

    def _resolve(self, page_url):
        if not page_url.startswith("http"):
            return ""
        idx = JX + "/index.php?url=" + quote(page_url, safe="")
        ses = requests.Session()
        ses.headers.update({"User-Agent": UA})
        h = ""
        try:
            r = ses.get(idx, headers={"Referer": SITE + "/"}, timeout=15)
            if r.status_code == 200:
                h = r.text or ""
        except Exception:
            h = ""
        if not h:
            return ""
        def attr(k):
            m = re.search(k + r'="([^"]*)"', h)
            return m.group(1) if m else ""
        pp = attr("data-player-page")
        code = attr("data-code")
        dv = attr("data-video") or page_url
        if not pp or not code:
            return ""
        routes = []
        m = re.search(r'data-initial-routes="([^"]+)"', h)
        if m:
            try:
                arr = json.loads(html.unescape(m.group(1)))
                for x in arr:
                    if isinstance(x, dict) and x.get("type") == "json" and x.get("id"):
                        routes.append(str(x["id"]))
            except Exception:
                routes = []
        if not routes:
            routes = list(FALLBACK_ROUTES)
        routes = routes[:3]
        browser = "".join(random.choice("0123456789abcdef") for _ in range(32))
        result = {"url": ""}
        lock = threading.Lock()
        done = threading.Event()
        def worker(route_id):
            body = json.dumps({
                "url": dv,
                "code": code,
                "browser": browser,
                "player_page": pp,
                "interface": route_id,
                "excluded": [],
                "caller": SITE + "/play.php",
            })
            try:
                rp = ses.post(
                    JX + "/public.php",
                    data=body.encode("utf-8"),
                    headers={
                        "Referer": idx,
                        "Origin": JX,
                        "Content-Type": "application/json",
                    },
                    timeout=22,
                )
                if rp.status_code != 200:
                    return
                j = rp.json()
                u = j.get("url") if isinstance(j, dict) and j.get("success") else ""
                if isinstance(u, str) and re.match(r"^https?://", u):
                    with lock:
                        if not result["url"]:
                            result["url"] = u
                            done.set()
            except Exception:
                return
        for rid in routes:
            threading.Thread(target=worker, args=(rid,), daemon=True).start()
        done.wait(24)
        return result["url"]

    def _resolve_cached(self, url):
        now = time.time()
        with self._lock:
            hit = self._resolve_cache.get(url)
            if hit and hit[1] and now - hit[0] < 1800:
                return hit[1]
        out = self._resolve(url)
        if out:
            with self._lock:
                if len(self._resolve_cache) > 100:
                    self._resolve_cache.clear()
                self._resolve_cache[url] = (now, out)
        return out

    def _probe_media(self, url):
        try:
            r = self.session.get(url, headers={"Referer": SITE + "/"}, timeout=12, stream=True)
            try:
                if r.status_code in (403, 429, 503):
                    return None
                if r.status_code != 200:
                    return False
                ct = (r.headers.get("Content-Type") or "").lower()
                head = b""
                for chunk in r.iter_content(64):
                    head = chunk or b""
                    break
                if "mpegurl" in ct or head.lstrip().startswith(b"#EXTM3U"):
                    return True
                if "video" in ct or head[4:8] == b"ftyp":
                    return True
                return None
            finally:
                r.close()
        except Exception:
            return None

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        url = ""
        kind = ""
        if raw.startswith("e."):
            try:
                obj = self._decode(raw[2:])
                url = str(obj.get("u") or "")
                kind = str(obj.get("k") or "")
            except Exception:
                url = ""
                kind = ""
        elif raw.startswith("http"):
            url = raw
            kind = "m3u8" if self._is_direct(url) else "page"
        if not url:
            return {"parse": 0, "url": "", "header": {}}
        header = {"User-Agent": UA, "Referer": SITE + "/"}
        if kind == "m3u8" or self._is_direct(url):
            self._probe_media(url)
            return {"parse": 0, "url": url, "header": header}
        resolved = self._resolve_cached(url)
        if resolved and self._probe_media(resolved) is not False:
            return {"parse": 0, "url": resolved, "header": header}
        return {"parse": 1, "url": url, "header": header}
