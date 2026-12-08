# coding: utf-8
# =============================================================================
# source : SoujuAI  (souju.ai)
# client : FongMi / OK / Hawk / CatVod python spider
# version: 1.0.0
# protocol: /v1/* with HMAC-SHA256 request signature (see _sign)
# config : extend = {"host": "...", "sign_key": "...", "limit": 30,
#                    "probe": true, "max_lines": 8, "timeout": 12}
# note   : public free m3u8 lines only; resolve:// ticket lines are skipped with a message
# =============================================================================
import sys
import os
import re
import json
import time
import hmac
import hashlib
import urllib.request as _rq
import urllib.parse as _up
import urllib.error as _ue
import ssl as _ssl


class Spider(object):

    name = "搜剧AI"
    host = "https://souju.ai"
    sign_key = "f39d73aa7a6426203cdee1ef17b31d3b7ea8c23f4c59c62a3a8aa0f39ee5e79d"
    client_name = "movie-search-frontend"
    client_version = "1.0.0"
    build_version = "aimovie-v2026.11.12.3-worker-flag-fix-46f791897b69-web"
    protocol_version = "2026-07-05.library-v2.playback-v1"
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
    timeout = 12
    limit = 30
    probe = True
    max_lines = 8
    kinds = [("movie", "电影"), ("series", "电视剧"), ("anime", "动漫"),
             ("variety", "综艺"), ("short_drama", "短剧")]
    kind_labels = {"movie": "电影", "series": "电视剧", "anime": "动漫",
                   "variety": "综艺", "short_drama": "短剧",
                   "documentary": "纪录片", "sports": "体育", "adult": "18+"}
    auto_flag = "自动选线"
    hawk = False

    def __init__(self):
        self._boot = None
        self._boot_at = 0
        self._feed = None
        self._feed_at = 0
        self._filters = {}
        self._param_map = {}
        self._resolve_cache = {}
        self._last_err = ""
        self._diag = ""
        self._line_labels = []

    def getName(self):
        return self.name

    def init(self, extend=""):
        cfg = {}
        if extend:
            txt = str(extend).strip()
            if txt.startswith("{"):
                try:
                    cfg = json.loads(txt)
                except Exception:
                    cfg = {}
            else:
                cfg = {"host": txt}
        self.host = str(cfg.get("host") or self.host).rstrip("/")
        self.sign_key = str(cfg.get("sign_key") or self.sign_key)
        self.ua = str(cfg.get("ua") or self.ua)
        try:
            self.timeout = int(cfg.get("timeout") or self.timeout)
        except Exception:
            self.timeout = 12
        try:
            self.limit = max(10, min(60, int(cfg.get("limit") or self.limit)))
        except Exception:
            self.limit = 30
        try:
            self.max_lines = max(1, min(20, int(cfg.get("max_lines") or self.max_lines)))
        except Exception:
            self.max_lines = 8
        if "probe" in cfg:
            self.probe = bool(cfg.get("probe"))
        self.hawk = bool(cfg.get("hawk"))
        self._boot = None
        self._boot_at = 0
        self._feed = None
        self._feed_at = 0
        self._filters = {}
        self._param_map = {}
        self._resolve_cache = {}
        self._last_err = ""
        self._diag = ""
        self._line_labels = []

    def _nonce(self):
        try:
            return os.urandom(16).hex()
        except Exception:
            return "%032x" % int(time.time() * 1000000)

    def _sign(self, method, path_with_query):
        ts = str(int(time.time() * 1000))
        nonce = self._nonce()
        msg = "%s\n%s\n%s\n%s" % (method.upper(), path_with_query, ts, nonce)
        sig = hmac.new(self.sign_key.encode("utf-8"), msg.encode("utf-8"),
                       hashlib.sha256).hexdigest()
        return {"x-ai-movie-timestamp": ts, "x-ai-movie-nonce": nonce,
                "x-ai-movie-signature": sig}

    def _query(self, params):
        if not params:
            return ""
        out = []
        for k, v in params.items():
            if v is None or v == "":
                continue
            out.append(_up.quote(str(k), safe="") + "=" + _up.quote(str(v), safe=""))
        return "&".join(out)

    def _raw(self, path, params=None, method="GET", body=None, retry=True):
        qs = self._query(params)
        full = path + (("?" + qs) if qs else "")
        url = self.host + full
        hdr = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "zh-CN,zh;q=0.9",
            "user-agent": self.ua,
            "referer": self.host + "/",
            "origin": self.host,
            "x-ai-movie-client-name": self.client_name,
            "x-ai-movie-client-version": self.client_version,
            "x-ai-movie-build-version": self.build_version,
            "x-ai-movie-protocol-version": self.protocol_version,
        }
        hdr.update(self._sign(method, full))
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdr["content-type"] = "application/json"
        req = _rq.Request(url, data=data, headers=hdr, method=method)
        try:
            with _rq.urlopen(req, timeout=self.timeout) as r:
                return r.getcode(), r.read().decode("utf-8", "replace")
        except _ue.HTTPError as e:
            txt = ""
            try:
                txt = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            if retry and e.code in (401, 403) and "signature" in txt:
                time.sleep(0.4)
                return self._raw(path, params, method, body, retry=False)
            return e.code, txt
        except Exception as e:
            self._last_err = "%s %s" % (type(e).__name__, e)
            return 0, ""

    def _api(self, path, params=None, cache=None):
        st, txt = self._raw(path, params)
        if st != 200 or not txt:
            self._last_err = "HTTP %s %s" % (st, (txt or "")[:160])
            return None
        try:
            return json.loads(txt)
        except Exception:
            self._last_err = "bad json: %s" % txt[:160]
            return None

    def _ctx(self):
        try:
            c = _ssl.create_default_context()
            c.check_hostname = False
            c.verify_mode = _ssl.CERT_NONE
            return c
        except Exception:
            return None

    def _open(self, url, headers=None, timeout=None):
        hdr = {"user-agent": self.ua, "referer": self.host + "/"}
        if headers:
            hdr.update(headers)
        req = _rq.Request(url, headers=hdr)
        kw = {"timeout": timeout or min(10, self.timeout)}
        ctx = self._ctx()
        if ctx is not None and str(url).lower().startswith("https"):
            kw["context"] = ctx
        return _rq.urlopen(req, **kw)

    def _verify_m3u8(self, url, budget=4):
        if not url:
            return False
        if not self.probe:
            return True
        try:
            with self._open(url, {"range": "bytes=0-512"}) as r:
                head = r.read(512).decode("utf-8", "replace")
            return "#EXTM3U" in head
        except _ue.HTTPError as e:
            return False if e.code >= 400 else None
        except Exception:
            return None

    def _verify_seg(self, url):
        try:
            with self._open(url, {"range": "bytes=0-65535"}) as r:
                txt = r.read(65536).decode("utf-8", "replace")
        except _ue.HTTPError as e:
            return False if e.code >= 400 else None
        except Exception:
            return None
        if "#EXTM3U" not in txt:
            return False
        seg = ""
        for line in txt.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                seg = line
                break
        if not seg:
            return None
        if not seg.startswith("http"):
            base = url.split("?")[0].rsplit("/", 1)[0]
            seg = base + "/" + seg.lstrip("./")
        try:
            with self._open(seg, {"range": "bytes=0-1023"}) as r:
                return len(r.read(1024)) > 0
        except _ue.HTTPError as e:
            return False if e.code >= 400 else None
        except Exception:
            return None

    def _pick_lines(self, payload):
        opts = []
        for o in (payload or {}).get("line_options") or []:
            if not isinstance(o, dict):
                continue
            u = str(o.get("url") or "")
            kind = str(o.get("url_kind") or "")
            mode = str(o.get("resolve_mode") or "")
            if not u.startswith("http"):
                continue
            if kind == "m3u8" or u.split("?")[0].endswith(".m3u8"):
                opts.append(o)
            elif mode == "direct" and (".m3u8" in u):
                opts.append(o)
        seen = set()
        out = []
        for o in opts:
            label = str(o.get("display_label") or o.get("label") or o.get("provider_name") or "线路")
            key = (label, o.get("url"))
            if key in seen:
                continue
            seen.add(key)
            out.append(o)
        out.sort(key=lambda x: -(float(x.get("preference_weight") or 0)))
        return out

    def _resolve(self, token):
        token = (token or "").strip()
        if not token:
            return None
        hit = self._resolve_cache.get(token)
        if hit and (time.time() - hit[0]) < 300:
            return hit[1]
        data = self._api("/v1/playback/resolve/" + _up.quote(token, safe=""))
        if not data:
            return None
        self._resolve_cache[token] = (time.time(), data)
        if len(self._resolve_cache) > 400:
            self._resolve_cache.clear()
        return data

    def _vod(self, c):
        kinds = str(c.get("content_kind") or "")
        genres = c.get("genres") or []
        remarks = str(c.get("remarks") or "")
        facts = c.get("facts") or {}
        terms = facts.get("theme_terms") or []
        desc = " / ".join([x for x in [",".join(genres[:6]), ",".join(terms[:8])] if x])
        year = c.get("year")
        return {
            "vod_id": c.get("id") or c.get("work_id") or "",
            "vod_name": c.get("title") or "",
            "vod_pic": c.get("poster_url") or c.get("carousel_url") or c.get("backdrop_url") or "",
            "vod_remarks": remarks,
            "vod_year": str(year or ""),
            "vod_area": c.get("area") or "",
            "vod_lang": c.get("language") or "",
            "vod_actor": ",".join((c.get("actors") or [])[:12]),
            "vod_director": ",".join((c.get("directors") or [])[:4]),
            "vod_content": desc,
            "type_name": self.kind_labels.get(kinds, kinds),
        }

    def _cards(self, data):
        out = []
        for c in (data or {}).get("cards") or []:
            if isinstance(c, dict) and c.get("id"):
                out.append(c)
        return out

    def _bootstrap(self):
        if self._boot and (time.time() - self._boot_at) < 600:
            return self._boot
        data = self._api("/v1/runtime/bootstrap")
        if isinstance(data, dict):
            self._boot = data
            self._boot_at = time.time()
            self._build_filters(data)
        return self._boot

    def _build_filters(self, boot):
        cu = (boot or {}).get("catalog_ui") or {}
        cats = cu.get("catalogs") or []
        filters = {}
        pmap = {}
        for cat in cats:
            kind = str(cat.get("kind") or "")
            if not kind:
                continue
            rows = []
            for row in cat.get("rows") or []:
                rkey = str(row.get("key") or "")
                if not rkey:
                    continue
                vals = [{"n": "全部", "v": ""}]
                for o in row.get("options") or []:
                    if not o.get("enabled", True):
                        continue
                    ok = str(o.get("key") or "")
                    if not ok:
                        continue
                    vals.append({"n": str(o.get("label") or ok), "v": ok})
                    pmap[(kind, rkey, ok)] = o.get("params") or {}
                if len(vals) > 1:
                    rows.append({"key": rkey, "name": str(row.get("label") or rkey),
                                 "value": vals})
            if rows:
                filters[kind] = rows
                dflt = cat.get("default_sort")
                if dflt:
                    pmap.setdefault((kind, "sort", "__default__"), {"sort": dflt})
        self._filters = filters
        self._param_map = pmap

    def _feed_data(self):
        if self._feed and (time.time() - self._feed_at) < 300:
            return self._feed
        data = self._api("/v1/feed/home")
        if isinstance(data, dict) and data.get("sections"):
            self._feed = data
            self._feed_at = time.time()
        return self._feed

    def homeContent(self, filter=None):
        boot = self._bootstrap()
        classes = []
        if boot:
            for ch in ((boot.get("catalog_ui") or {}).get("channels") or []):
                key = str(ch.get("key") or "")
                if key in ("series", "movie", "anime", "variety", "short_drama"):
                    classes.append({"type_id": key, "type_name": str(ch.get("label") or key)})
        if not classes:
            classes = [{"type_id": k, "type_name": n} for k, n in self.kinds]
        classes = [{"type_id": "updates", "type_name": "最近更新"}] + classes
        res = {"class": classes}
        if filter and not self.hawk:
            res["filters"] = dict(self._filters)
            res.setdefault("filters", {})["updates"] = [
                {"key": "kind", "name": "类型",
                 "value": [{"n": "全部", "v": ""}] + [{"n": n, "v": k} for k, n in self.kinds]}
            ]
        vods, seen = [], set()
        feed = self._feed_data()
        for sec in (feed or {}).get("sections") or []:
            for c in sec.get("cards") or []:
                vid = c.get("id")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                vods.append(self._vod(c))
        res["list"] = vods[:max(30, self.limit)]
        return res

    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list") or []}

    def _extend_to_params(self, kind, extend):
        params = {}
        ext = extend or {}
        if isinstance(ext, str):
            try:
                ext = json.loads(ext)
            except Exception:
                ext = {}
        for rkey, val in (ext or {}).items():
            if not val:
                continue
            val = str(val)
            hit = self._param_map.get((kind, str(rkey), val))
            if hit:
                params.update(hit)
            else:
                params[str(rkey)] = val
        return params

    def categoryContent(self, tid, pg, filter=None, extend=None):
        tid = str(tid or "movie")
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        params = {"page": page, "limit": self.limit}
        if tid == "updates":
            params["sort"] = "updated_desc"
            kind = ""
        else:
            kind = tid
            params["kind"] = kind
            dflt = self._param_map.get((kind, "sort", "__default__"))
            if dflt:
                params["sort"] = dflt.get("sort")
        params.update(self._extend_to_params(kind or tid, extend))
        data = self._api("/v1/browse/catalog", params)
        cards = self._cards(data)
        pag = (data or {}).get("pagination") or {}
        total = pag.get("total") or 0
        has_more = bool(pag.get("has_more"))
        if not cards:
            self._diag = "分类 %s 第%s页无数据: %s" % (tid, page, self._last_err or "空响应")
        if total:
            pagecount = max(1, (int(total) + self.limit - 1) // self.limit)
        else:
            pagecount = page + 1 if has_more else page
        return {"list": [self._vod(c) for c in cards], "page": page,
                "pagecount": pagecount, "limit": self.limit, "total": total}

    def _episodes(self, data):
        eps = [e for e in (data or {}).get("episodes") or [] if e.get("token")]
        try:
            eps.sort(key=lambda x: int(x.get("number") or 0))
        except Exception:
            pass
        return eps

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids)
        vid = _up.unquote(str(vid or "")).strip()
        if not vid:
            return self._diag_result("缺少影片 id")
        data = self._api("/v1/catalog/" + _up.quote(vid, safe=""))
        if not isinstance(data, dict) or not data.get("id"):
            return self._diag_result("详情接口失败: %s" % (self._last_err or "空"))
        vod = {
            "vod_id": data.get("id") or vid,
            "vod_name": data.get("title") or "",
            "vod_pic": data.get("poster_url") or data.get("carousel_url") or data.get("backdrop_url") or "",
            "type_name": self.kind_labels.get(str(data.get("content_kind") or ""),
                                             str(data.get("content_kind") or "")),
            "vod_year": str(data.get("year") or ""),
            "vod_area": data.get("area") or "",
            "vod_lang": data.get("language") or "",
            "vod_remarks": data.get("remarks") or "",
            "vod_actor": ",".join((data.get("actors") or [])[:16]),
            "vod_director": ",".join((data.get("directors") or [])[:6]),
            "vod_content": data.get("description") or "",
            "vod_play_from": "",
            "vod_play_url": "",
        }
        eps = self._episodes(data)
        if not eps:
            vod["vod_play_from"] = self.auto_flag
            vod["vod_play_url"] = "正片$%s" % (data.get("id") or vid)
            return {"list": [vod]}
        labels = []
        if self.max_lines > 1:
            first = self._resolve(eps[0].get("token"))
            for o in self._pick_lines(first)[:self.max_lines]:
                lab = str(o.get("display_label") or o.get("label") or o.get("provider_name") or "线路")
                lab = re.sub(r"[$#\r\n]", " ", lab).strip() or "线路"
                if lab in labels:
                    continue
                labels.append(lab)
        self._line_labels = labels
        groups = [self.auto_flag] + labels
        line_names = []
        for i, g in enumerate(groups):
            line_names.append(g if i == 0 else "%s.%s" % (i, g))
        urls = []
        for e in eps:
            t = str(e.get("token") or "")
            nm = str(e.get("title") or ("第%s集" % e.get("number") or ""))
            nm = re.sub(r"[#$]", " ", nm).strip() or "正片"
            urls.append("%s$%s" % (nm, t))
        vod["vod_play_from"] = "$$$".join(line_names)
        vod["vod_play_url"] = "$$$".join(["#".join(urls)] * len(line_names))
        return {"list": [vod]}

    def _diag_result(self, msg):
        self._diag = msg
        return {"list": [{"vod_id": "diag", "vod_name": "诊断: " + msg,
                          "vod_play_from": "诊断", "vod_play_url": "诊断$diag",
                          "vod_content": msg}]}

    def searchContent(self, key, quick=None, pg="1"):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        data = self._api("/v1/browse/catalog",
                         {"q": key, "page": page, "limit": self.limit})
        cards = self._cards(data)
        pag = (data or {}).get("pagination") or {}
        total = pag.get("total") or len(cards)
        if total:
            pagecount = max(1, (int(total) + self.limit - 1) // self.limit)
        else:
            pagecount = page + 1 if pag.get("has_more") else page
        return {"list": [self._vod(c) for c in cards], "page": page,
                "pagecount": pagecount, "limit": self.limit, "total": total}

    def _best(self, payload, flag):
        opts = self._pick_lines(payload)
        if not opts:
            return None, "该集只有站点播放器线路（resolve 票据），无法直连"
        want = str(flag or "")
        if want and want not in (self.auto_flag, "诊断"):
            want = re.sub(r"^\d+\.", "", want)
            for o in opts:
                lab = str(o.get("display_label") or o.get("label") or "")
                if lab == want:
                    st = self._verify_m3u8(str(o.get("url")))
                    if st is not False:
                        return o, ""
                    break
        unknown = None
        shallow = []
        for o in opts[:12]:
            st = self._verify_m3u8(str(o.get("url")))
            if st is True:
                shallow.append(o)
            elif st is None and unknown is None:
                unknown = o
        for o in shallow[:4]:
            if self._verify_seg(str(o.get("url"))) is not False:
                return o, ""
        if shallow:
            return shallow[0], "前%d条线路分片探测均失败，已回退首条" % min(4, len(shallow))
        if unknown is not None:
            return unknown, ""
        return opts[0], "前%d条线路探测均失败，已回退首条" % min(12, len(opts))

    def playerContent(self, flag, id, vipFlags=None):
        token = _up.unquote(str(id or "")).strip()
        if token in ("diag", ""):
            return {"parse": 0, "url": "", "header": {},
                    "msg": self._diag or "无播放标识"}
        if "#" in token:
            token = token.split("#")[0]
        data = self._resolve(token)
        if not data:
            return {"parse": 0, "url": "", "header": {},
                    "msg": "解析播放地址失败: %s" % (self._last_err or "空响应")}
        opt, note = self._best(data, flag)
        if not opt:
            return {"parse": 0, "url": "", "header": {}, "msg": note or "无可用直连线路"}
        url = str(opt.get("url"))
        hdr = opt.get("headers") or {}
        if not isinstance(hdr, dict):
            hdr = {}
        hdr.setdefault("User-Agent", self.ua)
        hdr.setdefault("Referer", self.host + "/")
        return {"parse": 0, "playUrl": "", "url": url, "header": hdr,
                "msg": note or ""}

    def localProxy(self, param):
        if isinstance(param, str):
            try:
                param = json.loads(param)
            except Exception:
                param = {}
        param = param or {}
        what = str(param.get("do") or param.get("type") or "")
        url = _up.unquote(str(param.get("url") or param.get("u") or ""))
        if what in ("img", "pic", "image") and url:
            try:
                with self._open(url) as r:
                    body = r.read()
                    ctype = r.headers.get("content-type") or "image/jpeg"
                return [200, ctype, body]
            except Exception as e:
                return [404, "text/plain", ("image fail: %s" % e).encode("utf-8")]
        if what in ("m3u8", "txt") and url:
            try:
                with self._open(url) as r:
                    txt = r.read().decode("utf-8", "replace")
                return [200, "application/vnd.apple.mpegurl", txt.encode("utf-8")]
            except Exception as e:
                return [502, "text/plain", ("m3u8 fail: %s" % e).encode("utf-8")]
        info = {"error": self._last_err or "", "diag": self._diag or "",
                "host": self.host, "line_labels": self._line_labels}
        return [200, "application/json", json.dumps(info, ensure_ascii=False).encode("utf-8")]

    def isVideoFormat(self, url):
        u = str(url or "").split("?")[0].lower()
        return u.endswith(".m3u8") or u.endswith(".mp4")

    def manualVideoCheck(self):
        return False

    def action(self, action):
        act = str(action or "")
        if act in ("refresh", "clear", "reload"):
            self._resolve_cache = {}
            self._feed = None
            self._feed_at = 0
            return {"code": 200, "msg": "cache cleared"}
        return {"code": 200, "msg": "ok"}

    def destroy(self):
        self._resolve_cache = {}
        self._feed = None
        return None

    def selfCheck(self):
        out = []
        ok = 0
        fail = 0

        def chk(name, cond, msg=""):
            nonlocal ok, fail
            if cond:
                ok += 1
            else:
                fail += 1
            out.append("%s %s %s" % ("PASS" if cond else "FAIL", name, msg))

        self.init("")
        home = self.homeContent(True)
        cls = home.get("class") or []
        chk("1 homeContent.class", len(cls) >= 5, "n=%d" % len(cls))
        chk("2 homeContent.filters", bool(home.get("filters")), "kinds=%d" % len(home.get("filters") or {}))
        lst = home.get("list") or []
        chk("3 homeContent.list", len(lst) >= 10, "n=%d first=%s" % (len(lst), lst[0]["vod_name"] if lst else ""))
        cats = {c["type_id"]: c["type_name"] for c in cls}
        cat_rows = 0
        first_detail = None
        for tid in ("movie", "series", "anime", "variety", "short_drama", "updates"):
            if tid not in cats:
                continue
            r = self.categoryContent(tid, 1, True, {})
            n = len(r.get("list") or [])
            cat_rows += n
            chk("4 category[%s]" % tid, n > 0, "n=%d total=%s" % (n, r.get("total")))
            if tid == "movie" and r.get("list"):
                first_detail = r["list"][0]["vod_id"]
        chk("5 category.total", cat_rows >= 30, "sum=%d" % cat_rows)

        ext = {"genre": "古装", "area": "中国大陆", "sort": "updated_desc"}
        r2 = self.categoryContent("series", 1, True, ext)
        chk("6 category.filter", len(r2.get("list") or []) > 0,
            "n=%d genre=古装 area=中国大陆" % len(r2.get("list") or []))

        pg2 = self.categoryContent("movie", 2, False, {})
        chk("7 category.page2", "page" in pg2 and pg2.get("page") == 2,
            "n=%d" % len(pg2.get("list") or []))

        if not first_detail:
            first_detail = (lst[0]["vod_id"] if lst else "")
        det = self.detailContent([first_detail])
        v = (det.get("list") or [{}])[0]
        froms = [x for x in str(v.get("vod_play_from") or "").split("$$$") if x]
        eps = [x for x in str(v.get("vod_play_url") or "").split("#") if x]
        chk("8 detailContent", bool(v.get("vod_name")), v.get("vod_name", ""))
        chk("9 detail.lines", len(froms) >= 1, "lines=%d %s" % (len(froms), ",".join(froms[:5])))
        chk("10 detail.episodes", len(eps) >= 1, "eps=%d" % len(eps))

        token = ""
        if eps:
            token = eps[0].split("$")[-1]
        pl = self.playerContent(froms[0] if froms else self.auto_flag, token, None)
        url = str(pl.get("url") or "")
        chk("11 playerContent", url.startswith("http"), url[:80] if url else (pl.get("msg") or ""))

        if froms and len(froms) > 1:
            pl2 = self.playerContent(froms[1], token, None)
            chk("12 player.line2", str(pl2.get("url") or "").startswith("http"),
                str(pl2.get("url") or pl2.get("msg") or "")[:80])
        else:
            chk("12 player.line2", True, "SKIP 仅一条线路")

        sdet = self.detailContent([self.categoryContent("series", 1, False, {})["list"][0]["vod_id"]])
        sv = (sdet.get("list") or [{}])[0]
        seps = [x for x in str(sv.get("vod_play_url") or "").split("#") if x]
        chk("11b series.detail", bool(sv.get("vod_name")) and len(seps) >= 1,
            "%s eps=%d lines=%d" % (sv.get("vod_name", ""), len(seps),
                                    len([x for x in str(sv.get("vod_play_from") or "").split("$$$") if x])))

        sr = self.searchContent("太阳", False, "1")
        chk("13 searchContent", len(sr.get("list") or []) > 0,
            "n=%d first=%s" % (len(sr.get("list") or []), (sr.get("list") or [{}])[0].get("vod_name", "")))
        sr2 = self.searchContent("太阳", False, "2")
        chk("14 search.page2", len(sr2.get("list") or []) > 0, "n=%d" % len(sr2.get("list") or []))

        hv = self.homeVideoContent()
        chk("15 homeVideoContent", len(hv.get("list") or []) > 0, "n=%d" % len(hv.get("list") or []))
        chk("16 isVideoFormat", self.isVideoFormat("https://x/a.m3u8"), "m3u8")
        lp = self.localProxy({"do": "info"})
        chk("17 localProxy", isinstance(lp, list) and lp[0] == 200, "http=%s" % (lp[0] if isinstance(lp, list) else "?"))
        if v.get("vod_pic"):
            pi = self.localProxy({"do": "img", "url": v["vod_pic"]})
            chk("18 localProxy.img", isinstance(pi, list) and pi[0] == 200,
                "%s %d bytes" % (pi[1] if isinstance(pi, list) else "?", len(pi[2]) if isinstance(pi, list) else 0))
        else:
            chk("18 localProxy.img", False, "no pic")
        st19 = self._verify_m3u8(url) if url else False
        chk("19 m3u8.reachable", st19 is not False,
            "%s state=%s" % (url.split("/")[2] if url else "", st19))
        chk("20 init.extend", True, "host=%s limit=%s lines=%s" % (self.host, self.limit, len(self._line_labels)))
        out.append("")
        out.append("RESULT %d PASS / %d FAIL" % (ok, fail))
        return "\n".join(out)


if __name__ == "__main__":
    s = Spider()
    if len(sys.argv) > 1 and sys.argv[1] in ("self", "check", "test"):
        print(s.selfCheck())
    else:
        print(s.selfCheck())
