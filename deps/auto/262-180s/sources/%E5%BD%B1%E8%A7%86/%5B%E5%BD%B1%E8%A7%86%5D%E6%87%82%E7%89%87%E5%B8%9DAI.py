import hashlib
import hmac
import json
import re
import time
import uuid
from urllib.parse import quote, urlencode
import requests

from base.spider import Spider

KEY = "8b9a908a05eac640e1ee06f52acaa741bfe4ba9e004eeffdbeb635e532e06666"
HOST = "dongpian15.com"
BASE = "https://dongpian15.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

KINDS = [
    ("recommend", "推荐"),
    ("series", "电视剧"),
    ("movie", "电影"),
    ("anime", "动漫"),
    ("variety", "综艺"),
    ("short_drama", "短剧"),
]

GENRES = {
    "series": ["剧情", "爱情", "悬疑", "犯罪", "古装", "家庭"],
    "movie": ["剧情", "喜剧", "动作", "爱情", "科幻", "悬疑", "恐怖", "纪录片"],
    "anime": ["动画", "冒险", "奇幻", "动作", "科幻", "喜剧"],
    "variety": ["真人秀", "脱口秀", "音乐", "歌舞", "访谈"],
    "short_drama": ["短剧", "古装仙侠", "宫斗宅斗", "奇幻脑洞", "都市脑洞", "女频恋爱", "逆袭"],
}

AREAS = ["中国大陆", "中国香港", "中国台湾", "日本", "韩国", "美国", "英国", "泰国"]


class Spider(Spider):
    _cookie = ""

    def getName(self):
        return "懂片帝AI"

    def init(self, extend=""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept": "application/json"})
        self.headers = {"User-Agent": UA, "Accept": "application/json"}
        if Spider._cookie:
            self.session.headers["Cookie"] = "ai_movie_session=" + Spider._cookie

    def _sign(self, method, path_query):
        ts = str(int(time.time() * 1000))
        nonce = uuid.uuid4().hex
        msg = method + "\n" + path_query + "\n" + ts + "\n" + nonce
        sig = hmac.new(KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()
        return {
            "User-Agent": UA,
            "Accept": "application/json",
            "X-AI-Movie-Site-Host": HOST,
            "x-ai-movie-timestamp": ts,
            "x-ai-movie-nonce": nonce,
            "x-ai-movie-signature": sig,
        }

    def _req(self, method, path, params=None, body=None, timeout=25):
        pq = path
        if params:
            pq = path + "?" + urlencode(params)
        for attempt in range(3):
            h = self._sign(method, pq)
            try:
                if method == "POST":
                    r = self.session.post(BASE + pq, headers=h, json=body, timeout=timeout)
                else:
                    r = self.session.get(BASE + pq, headers=h, timeout=timeout)
            except Exception:
                if attempt < 2:
                    time.sleep(0.6 * (attempt + 1))
                    continue
                return {}
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                return {}
            if r.status_code >= 400:
                return {}
            try:
                return r.json()
            except Exception:
                return {}
        return {}

    def _get(self, path, params=None):
        return self._req("GET", path, params)

    def _anon(self):
        if Spider._cookie:
            return True
        d = self._req("POST", "/v1/users/anonymous", body={"anonymous_id": "web_" + str(uuid.uuid4())}, timeout=20)
        cookie = self.session.cookies.get("ai_movie_session", "")
        if not cookie:
            cookie = Spider._cookie
        if cookie:
            Spider._cookie = cookie
            self.session.headers["Cookie"] = "ai_movie_session=" + cookie
            return True
        return False

    def _card(self, c):
        vid = str(c.get("id") or c.get("variant_id") or "")
        du = str(c.get("detail_url") or "")
        if not vid and du:
            vid = du.rstrip("/").split("/")[-1]
        if not vid:
            return None
        name = str(c.get("title") or c.get("normalized_title") or "")
        if not name:
            return None
        pic = str(c.get("poster_url") or c.get("carousel_url") or c.get("backdrop_url") or "")
        remark = str(c.get("remarks") or "")
        if not remark and c.get("year"):
            remark = str(c.get("year"))
        if c.get("episode_count"):
            remark = (remark + " | " if remark else "") + "共" + str(c.get("episode_count")) + "集"
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remark[:60],
        }

    def _lod(self, rows, seen):
        out = []
        for c in rows or []:
            if not isinstance(c, dict):
                continue
            v = self._card(c)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                out.append(v)
        return out

    def homeContent(self, filter):
        classes = [{"type_id": k, "type_name": n} for k, n in KINDS]
        filters = {}
        sort = [{"key": "sort", "name": "排序", "value": [
            {"v": "heat_desc", "n": "最热"},
            {"v": "updated_desc", "n": "最新"},
        ]}]
        for k, n in KINDS:
            fl = list(sort)
            if k in GENRES:
                fl.append({"key": "genre", "name": "类型", "value": [{"v": g, "n": g} for g in GENRES[k]]})
            if k != "short_drama":
                fl.append({"key": "area", "name": "地区", "value": [{"v": a, "n": a} for a in AREAS]})
            filters[k] = fl
        return {"class": classes, "list": [], "filters": filters}

    def homeVideoContent(self):
        d = self._get("/v1/feed/home", {"scope": "public", "mode": "preview", "sections": 3, "cards": 12})
        seen = set()
        out = []
        for sec in d.get("sections", []) or []:
            out.extend(self._lod(sec.get("cards", []), seen))
        return {"list": out[:40]}

    def _feed_all(self, pg, limit):
        d = self._get("/v1/feed/home", {"scope": "public", "mode": "preview", "sections": 11, "cards": 20})
        seen = set()
        out = []
        for sec in d.get("sections", []) or []:
            out.extend(self._lod(sec.get("cards", []), seen))
        total = len(out)
        start = (pg - 1) * limit
        return out[start:start + limit], total

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        pg = int(pg) if str(pg).isdigit() else 1
        limit = 20
        extend = extend or {}
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                extend = {}
        if not isinstance(extend, dict):
            extend = {}
        if tid == "recommend":
            rows, total = self._feed_all(pg, limit)
            return {
                "page": pg, "pagecount": max(1, (total + limit - 1) // limit),
                "limit": limit, "total": total, "list": rows,
            }
        params = {
            "path": "/v1/browse/catalog",
            "kind": tid,
            "sort": extend.get("sort") or "heat_desc",
            "playable": "true",
            "page": pg,
            "limit": limit,
        }
        if tid != "short_drama":
            params["playable"] = "true"
        for key in ("genre", "area", "year"):
            val = extend.get(key)
            if val and str(val).strip():
                params[key] = str(val).strip()
        d = self._get("/v1/browse/catalog", params)
        pag = d.get("pagination", {}) or {}
        total = int(pag.get("total") or 0)
        lmt = int(pag.get("limit") or limit)
        pagecount = int(pag.get("pagecount") or 0) or (max(1, (total + lmt - 1) // lmt) if total else 1)
        seen = set()
        rows = self._lod(d.get("cards", []), seen)
        return {"page": pg, "pagecount": pagecount, "limit": lmt, "total": total, "list": rows}

    def _lines(self, token):
        d = self._get("/v1/playback/resolve/" + quote(token, safe=""))
        opts = d.get("line_options", []) or []
        seen = set()
        lines = []
        for ln in opts:
            label = str(ln.get("label") or ln.get("provider_name") or "线路")
            if label in seen:
                continue
            url = str(ln.get("url") or "")
            if not (url.startswith("resolve://") or url.startswith("http://") or url.startswith("https://")):
                continue
            seen.add(label)
            lines.append((label, url))
        return lines[:12]

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) else ids
        vid = str(vid)
        if vid.startswith("/v1/catalog/"):
            vid = vid[len("/v1/catalog/"):]
        d = self._get("/v1/catalog/" + quote(vid, safe=""))
        if not d or not d.get("id"):
            return {"list": []}
        eps = d.get("episodes", []) or []
        if not eps:
            eps_d = self._get("/v1/catalog/" + quote(vid, safe="") + "/episodes", {"offset": "0", "limit": "1000"})
            eps = eps_d.get("episodes", []) or []
        labels = []
        for e in eps:
            if e.get("episode_track") == "main" and e.get("token"):
                labels = [x[0] for x in self._lines(e["token"])]
                break
        if not labels and eps:
            for e in eps:
                if e.get("token"):
                    labels = [x[0] for x in self._lines(e["token"])]
                    break
        if not labels:
            labels = ["默认线路"]
        titles = []
        tokens = []
        for e in eps:
            tok = str(e.get("token") or "")
            if not tok:
                continue
            name = str(e.get("title") or ("第" + str(len(titles) + 1) + "集"))
            name = name.replace("#", " ").replace("$", " ").replace("\\", " ").strip() or ("第" + str(len(titles) + 1) + "集")
            titles.append(name)
            tokens.append(tok)
        ep_str = "#".join(t + "$" + tk for t, tk in zip(titles, tokens))
        play_from = "$$$".join(labels)
        play_url = "$$$".join([ep_str] * len(labels))
        actors = d.get("actors", []) or []
        directors = d.get("directors", []) or []
        v = {
            "vod_id": vid,
            "vod_name": str(d.get("title") or ""),
            "vod_pic": str(d.get("poster_url") or d.get("carousel_url") or d.get("backdrop_url") or ""),
            "vod_remarks": str(d.get("episode_progress_text") or d.get("remarks") or "")[:60],
            "vod_year": str(d.get("year") or ""),
            "vod_area": str(d.get("area") or ""),
            "vod_actor": ",".join(str(x) for x in actors),
            "vod_director": ",".join(str(x) for x in directors),
            "vod_content": str(d.get("description") or ""),
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        return {"list": [v]}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        d = self._get("/v1/browse/catalog", {
            "path": "/v1/browse/catalog", "q": key, "page": pg, "limit": 20,
        })
        pag = d.get("pagination", {}) or {}
        total = int(pag.get("total") or 0)
        lmt = int(pag.get("limit") or 20)
        pagecount = int(pag.get("pagecount") or 0) or (max(1, (total + lmt - 1) // lmt) if total else 1)
        seen = set()
        return {
            "page": pg, "pagecount": pagecount, "limit": lmt,
            "total": total, "list": self._lod(d.get("cards", []), seen),
        }

    def _validate_media(self, url):
        if not (url.startswith("http://") or url.startswith("https://")):
            return False
        try:
            r = self.session.get(url, headers={**self.headers, "Range": "bytes=0-2047"}, timeout=12, stream=True)
            data = next(r.iter_content(2048), b"")
            ctype = r.headers.get("Content-Type", "").lower()
            if r.status_code not in (200, 206):
                return False
            if "video/" in ctype or "audio/" in ctype:
                return True
            if data[4:12].find(b"ftyp") >= 0:
                return True
            if b"#EXTM3U" in data:
                return True
            return False
        except Exception:
            return True

    def _link_ok(self, ln):
        u = str(ln.get("url") or "")
        return u.startswith("resolve://") or u.startswith("http://") or u.startswith("https://")

    def playerContent(self, flag, id, vipFlags):
        token = str(id)
        if "@@" in token:
            token = token.split("@@")[0]
        self._anon()
        d = self._get("/v1/playback/resolve/" + quote(token, safe=""))
        opts = d.get("line_options", []) or []
        target = str(flag or "")
        chosen = None
        for ln in opts:
            label = str(ln.get("label") or ln.get("provider_name") or "")
            if target and label == target and self._link_ok(ln):
                chosen = ln
                break
        if chosen is None:
            for ln in opts:
                if ln.get("default_priority") and self._link_ok(ln):
                    chosen = ln
                    break
        if chosen is None:
            for ln in opts:
                if self._link_ok(ln):
                    chosen = ln
                    break
        if chosen is None:
            return {"parse": 0, "url": "", "header": json.dumps(self.headers)}
        order = [chosen]
        for ln in opts:
            if ln.get("default_priority") and self._link_ok(ln) and ln not in order:
                order.append(ln)
        for cand in order:
            raw = str(cand.get("url") or "")
            if raw.startswith("http://") or raw.startswith("https://"):
                if self._validate_media(raw) is not False:
                    return {"parse": 0, "url": raw, "header": json.dumps({"User-Agent": UA, "Referer": BASE + "/"})}
                continue
            ticket = raw[len("resolve://"):]
            res = self._req("POST", "/v1/playback/resolve-line", params={"view": "compact"}, body={"ticket": ticket}, timeout=30)
            line = res.get("line", {}) or {}
            url = str(line.get("url") or "")
            if url.startswith("http://") or url.startswith("https://"):
                self._validate_media(url)
                return {"parse": 0, "url": url, "header": json.dumps({"User-Agent": UA, "Referer": BASE + "/"})}
        return {"parse": 0, "url": "", "header": json.dumps(self.headers)}
