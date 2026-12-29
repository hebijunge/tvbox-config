#!/usr/bin/python
import hashlib
import json
import time
from email.utils import parsedate_to_datetime
from html import unescape

import requests
from base.spider import Spider

SIGN_KEY = "cb808529bae6b6be45ecfab29a4889bc"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
DEVICE_ID = "8b1f4f2e-3c1a-4b9a-9a1e-2f7c1d5e6a7b"
PAGE_SIZE = 30
LINE_NAMES = ("蓝光", "高清", "标清")
HOME_KEYS = ("homeNewMoviePageData", "newestTvPageData", "newestVarietyPageData", "newestCartoonPageData", "newestShortTvPageData", "homeBroadcastPageData", "homeManagerPageData", "homeTrailerPageData")
FILTER_FIELDS = (("type", "类型", "typeList"), ("v_class", "剧情", "plotList"), ("area", "地区", "districtList"), ("year", "年份", "yearList"), ("lang", "语言", "languageList"))


class Spider(Spider):
    def getName(self):
        return "金牌影院"

    def init(self, extend=""):
        self.host = "https://m.vv3nwjk.com"
        self._ts_offset = 0
        self._filters_cache = None
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    h = str(cfg.get("host") or cfg.get("url") or "").strip()
                    if h:
                        self.host = h if "://" in h else "https://" + h
                elif "://" in s:
                    self.host = s.strip()
            except Exception:
                pass
        self.host = self.host.rstrip("/")
        self.headers = {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": self.host + "/",
            "Origin": self.host,
            "client-type": "3",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def _sign(self, params, t):
        p = {str(k): str(v) for k, v in (params or {}).items() if v is not None and str(v) != ""}
        q = "&".join("%s=%s" % (k, p[k]) for k in sorted(p))
        raw = (q + "&" if q else "") + "key=" + SIGN_KEY + "&t=" + t
        md5_hex = hashlib.md5(raw.encode("utf-8")).hexdigest()
        return hashlib.sha1(md5_hex.encode("utf-8")).hexdigest()

    def _sync_time(self, resp):
        try:
            dt = parsedate_to_datetime(resp.headers.get("Date", ""))
            self._ts_offset = int(dt.timestamp() * 1000) - int(time.time() * 1000)
        except Exception:
            pass

    def _api(self, path, params=None):
        clean = {k: str(v) for k, v in (params or {}).items() if v is not None and str(v) != ""}
        for attempt in range(2):
            t = str(int(time.time() * 1000) + self._ts_offset)
            headers = {"t": t, "sign": self._sign(clean, t), "deviceId": DEVICE_ID, "authorization": ""}
            try:
                r = self.session.get(self.host + "/api/mw-movie" + path, params=clean, headers=headers, timeout=15, verify=False)
                d = r.json()
            except Exception:
                return None
            if not isinstance(d, dict):
                return None
            code = d.get("code")
            if code == 122008 and attempt == 0:
                self._sync_time(r)
                continue
            if code == 200:
                return d.get("data")
            return None
        return None

    def _fix(self, url):
        url = str(url or "").strip()
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.host + url
        return url

    def _int(self, v, default=0):
        try:
            return int(v)
        except Exception:
            return default

    def _ext(self, extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                d = json.loads(extend)
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
        return {}

    def _vod(self, v):
        if not isinstance(v, dict):
            return {}
        vid = v.get("vodId")
        if vid is None:
            vid = v.get("id")
        remarks = str(v.get("vodRemarks") or "").strip() or str(v.get("vodVersion") or "").strip()
        if not remarks:
            score = v.get("vodScore") or v.get("vodDoubanScore")
            remarks = str(score) if score not in (None, "") else ""
        year = str(v.get("vodYear") or "").strip()
        if not year:
            pd = str(v.get("vodPubdate") or "")
            year = pd[:4] if len(pd) >= 4 and pd[:4].isdigit() else ""
        return {
            "vod_id": str(vid if vid is not None else ""),
            "vod_name": unescape(str(v.get("vodName") or v.get("vod_name") or "")).strip(),
            "vod_pic": self._fix(v.get("vodPic") or v.get("vod_pic") or ""),
            "vod_remarks": unescape(remarks),
            "vod_year": year,
            "vod_area": unescape(str(v.get("vodArea") or "")).strip(),
            "vod_actor": unescape(str(v.get("vodActor") or "")).strip(),
            "vod_director": unescape(str(v.get("vodDirector") or "")).strip(),
            "vod_content": unescape(str(v.get("vodContent") or v.get("vodBlurb") or "")).strip(),
            "vod_class": unescape(str(v.get("vodClass") or "")).strip(),
            "type_name": str(v.get("typeName") or "").strip(),
            "vod_lang": str(v.get("vodLang") or "").strip(),
            "vod_score": str(v.get("vodScore") or v.get("vodDoubanScore") or ""),
            "vod_total": self._int(v.get("vodTotal"), 0),
        }

    def _filers(self):
        if self._filters_cache is None:
            d = self._api("/anonymous/v1/get/filer/list")
            self._filters_cache = d if isinstance(d, dict) else {}
        return self._filters_cache

    def _build_filters(self, tid):
        d = (self._filers() or {}).get(str(tid)) or {}
        out = [{"key": "sort", "name": "排序", "value": [
            {"n": "默认排序", "v": "1_1"},
            {"n": "人气优先", "v": "3_1"},
            {"n": "评分优先", "v": "4_1"},
            {"n": "最新收录", "v": "2_1"},
        ]}]
        for key, name, field in FILTER_FIELDS:
            opts = [{"n": "全部", "v": ""}]
            for it in d.get(field) or []:
                txt = str((it or {}).get("itemText") or "").strip()
                if not txt:
                    continue
                val = str(it.get("itemValue")) if key == "type" else txt
                opts.append({"n": txt, "v": val})
            if len(opts) > 1:
                out.append({"key": key, "name": name, "value": opts})
        return out

    def _home_list(self):
        d = self._api("/anonymous/v1/home/all/list", {"pageNum": "1"})
        items = []
        seen = set()
        if isinstance(d, dict):
            for key in HOME_KEYS:
                block = d.get(key) or {}
                if not isinstance(block, dict):
                    continue
                for v in block.get("list") or []:
                    it = self._vod(v)
                    vid = it.get("vod_id")
                    if vid and vid not in seen:
                        seen.add(vid)
                        items.append(it)
        if not items:
            d2 = self._api("/anonymous/video/list", {"type1": "1", "pageNum": "1", "pageSize": str(PAGE_SIZE), "sort": "1", "sortBy": "1"})
            for v in (d2 or {}).get("list") or []:
                it = self._vod(v)
                if it.get("vod_id") and it["vod_id"] not in seen:
                    seen.add(it["vod_id"])
                    items.append(it)
        return items

    def homeContent(self, filter):
        classes = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "电视剧"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "4", "type_name": "动漫"},
            {"type_id": "88", "type_name": "短剧"},
        ]
        filters = {}
        try:
            for c in classes:
                filters[c["type_id"]] = self._build_filters(c["type_id"])
        except Exception:
            pass
        return {"class": classes, "filters": filters, "list": self._home_list()}

    def homeVideoContent(self):
        return {"list": self._home_list()}

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._int(pg, 1)
        if pg < 1:
            pg = 1
        tid = str(tid or "").strip()
        if tid not in ("1", "2", "3", "4", "88"):
            return {"page": pg, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        ex = self._ext(extend)
        params = {"type1": tid, "pageNum": str(pg), "pageSize": str(PAGE_SIZE)}
        for key, _, _ in FILTER_FIELDS:
            val = str(ex.get(key) or "").strip()
            if val:
                params[key] = val
        sort = str(ex.get("sort") or "1_1").strip()
        parts = sort.split("_", 1)
        s = parts[0].strip() if parts else "1"
        sb = parts[1].strip() if len(parts) > 1 else "1"
        params["sort"] = s if s.isdigit() else "1"
        params["sortBy"] = sb if sb.isdigit() else "1"
        d = self._api("/anonymous/video/list", params)
        if not isinstance(d, dict):
            d = {}
        items = []
        seen = set()
        for v in d.get("list") or []:
            it = self._vod(v)
            vid = it.get("vod_id")
            if vid and vid not in seen:
                seen.add(vid)
                items.append(it)
        total = self._int(d.get("totalCount"), 0)
        pages = self._int(d.get("totalPage"), 0)
        if pages < 1:
            pages = 1 if items else 0
        limit = self._int(d.get("pageSize"), PAGE_SIZE) or PAGE_SIZE
        return {"page": pg, "pagecount": pages, "limit": limit, "total": total, "list": items}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        if vid.startswith("vod:"):
            vid = vid[4:]
        if not vid:
            return {"list": []}
        d = self._api("/anonymous/video/detail", {"id": vid})
        if not isinstance(d, dict) or not d:
            return {"list": []}
        out = self._vod(d)
        out["vod_id"] = str(d.get("vodId") or vid)
        out["vod_pubdate"] = str(d.get("vodPubdate") or "")
        out["vod_duration"] = str(d.get("vodDuration") or "")
        eps = [e for e in (d.get("episodeList") or []) if isinstance(e, dict) and e.get("nid") not in (None, "")]
        eps.sort(key=lambda e: self._int(e.get("sort"), 0))
        parts = []
        for i, e in enumerate(eps):
            nid = str(e.get("nid")).strip()
            nm = unescape(str(e.get("name") or "")).strip() or str(i + 1)
            nm = nm.replace("$", " ").replace("#", " ").strip() or str(i + 1)
            parts.append(nm + "$" + out["vod_id"] + ":" + nid)
        if parts:
            seq = "#".join(parts)
            out["vod_play_from"] = "$$$".join(LINE_NAMES)
            out["vod_play_url"] = "$$$".join([seq] * len(LINE_NAMES))
        else:
            out["vod_play_from"] = ""
            out["vod_play_url"] = ""
        return {"list": [out]}

    def searchContent(self, key, quick, pg="1"):
        pg = self._int(pg, 1)
        if pg < 1:
            pg = 1
        kw = str(key or "").strip()
        if not kw:
            return {"page": pg, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        d = self._api("/anonymous/video/searchByWord", {"keyword": kw, "pageNum": str(pg), "pageSize": str(PAGE_SIZE)})
        res = d.get("result") if isinstance(d, dict) else {}
        if not isinstance(res, dict):
            res = {}
        items = []
        seen = set()
        for v in res.get("list") or []:
            it = self._vod(v)
            vid = it.get("vod_id")
            if vid and vid not in seen:
                seen.add(vid)
                items.append(it)
        total = self._int(res.get("totalCount"), 0)
        pages = self._int(res.get("totalPage"), 0)
        if pages < 1:
            pages = 1 if items else 0
        limit = self._int(res.get("pageSize"), PAGE_SIZE) or PAGE_SIZE
        return {"page": pg, "pagecount": pages, "limit": limit, "total": total, "list": items}

    def _probe_media(self, url):
        if not url:
            return ""
        try:
            r = self.session.get(url, headers={"User-Agent": UA, "Range": "bytes=0-1023"}, timeout=8, verify=False, stream=True)
            try:
                data = next(r.iter_content(1024), b"") or b""
                ctype = str(r.headers.get("Content-Type") or "").lower()
                if r.status_code in (200, 206) and (b"#EXTM3U" in data or "mpegurl" in ctype or "video/" in ctype):
                    return url
            finally:
                r.close()
        except Exception:
            pass
        return ""

    def playerContent(self, flag, id, vipFlags):
        hdr = {"User-Agent": UA, "Referer": self.host + "/"}
        rid = str(id or "").strip()
        if rid.lower().startswith(("http://", "https://")):
            ok = self._probe_media(rid)
            return {"parse": 0 if ok else 1, "url": ok or rid, "header": hdr}
        vid, nid = "", ""
        if ":" in rid:
            vid, nid = rid.split(":", 1)
        if not vid.strip() or not nid.strip():
            return {"parse": 1, "url": "", "header": hdr}
        d = self._api("/anonymous/v2/video/episode/url", {"id": vid.strip(), "nid": nid.strip(), "clientType": "3"})
        arr = []
        if isinstance(d, dict):
            arr = [x for x in (d.get("list") or []) if isinstance(x, dict) and x.get("url")]
        if not arr:
            return {"parse": 1, "url": "", "header": hdr}
        want = str(flag or "").strip()
        arr = sorted(arr, key=lambda x: -self._int(x.get("resolution"), 0))
        if want:
            arr = sorted(arr, key=lambda x: 0 if str(x.get("resolutionName") or "") == want else 1)
        chosen = ""
        for x in arr:
            u = self._fix(x.get("url"))
            if not u:
                continue
            if not chosen:
                chosen = u
            if self._probe_media(u):
                chosen = u
                break
        return {"parse": 0, "url": chosen, "header": hdr}
