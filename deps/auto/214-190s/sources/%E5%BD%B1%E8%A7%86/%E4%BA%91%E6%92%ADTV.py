#!/usr/bin/python
import json
import re
import time
from html import unescape
from urllib.parse import quote, urljoin, urlparse, urlunparse

import requests
from base.spider import Spider

UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
LINE_NAMES = {
    "hnm3u8": "红牛",
    "bfzym3u8": "暴风",
    "lzm3u8": "量子",
    "yym3u8": "丫丫",
    "qiyi": "爱奇艺",
    "qq": "腾讯",
    "youku": "优酷",
    "mgtv": "芒果",
    "bilibili": "哔哩",
}
SKIP_TYPES = {"5", "20", "24", "56"}
YEARS = tuple(str(y) for y in range(2026, 2009, -1))


class Spider(Spider):
    def getName(self):
        return "云播TV"

    def init(self, extend=""):
        self.host = "https://www.yunbo.net"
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
        self.api = self.host + "/api.php/provide/vod/"
        self.headers = {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._cache = {}

    def _quote_url(self, url):
        try:
            u = urlparse(url)
            if not u.scheme or not u.netloc:
                return url
            path = quote(u.path, safe="/%:@!$&'()*+,;=-._~")
            query = quote(u.query, safe="=&%/:?+,;@!$'()*[]-._~")
            return urlunparse((u.scheme, u.netloc, path, u.params, query, u.fragment))
        except Exception:
            return url

    def _fix(self, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            u = "https:" + u
        if not re.match(r"^https?://", u, re.I):
            u = urljoin(self.host + "/", u)
        return self._quote_url(u)

    def _pic(self, url):
        u = self._fix(url)
        if u.startswith("http://"):
            u = "https://" + u[7:]
        if "yayazy" in (urlparse(u).netloc or ""):
            return self.host + "/douban_img.php?url=" + quote(u, safe="")
        return u

    def _json(self, params):
        key = json.dumps(params, sort_keys=True, ensure_ascii=False)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 120:
            return hit[1]
        try:
            r = self.session.get(self.api, params=params, headers=self.headers, timeout=15, verify=False)
            d = r.json()
            if isinstance(d, dict) and d.get("code") == 1:
                if len(self._cache) > 200:
                    self._cache.clear()
                self._cache[key] = (time.time(), d)
                return d
        except Exception:
            pass
        return hit[1] if hit else {}

    def _item(self, v):
        return {
            "vod_id": str(v.get("vod_id", "")),
            "vod_name": str(v.get("vod_name", "")),
            "vod_pic": self._pic(v.get("vod_pic", "")),
            "vod_remarks": str(v.get("vod_remarks") or ""),
            "vod_year": str(v.get("vod_year") or ""),
        }

    def _page(self, d, pg):
        items = [self._item(v) for v in (d.get("list") or []) if isinstance(v, dict)]
        pc = int(d.get("pagecount") or 0)
        if pc < 1:
            pc = 1
        limit = int(d.get("limit") or 0) or 20
        return {
            "page": pg,
            "pagecount": pc,
            "limit": limit,
            "total": int(d.get("total") or 0),
            "list": items,
        }

    def _is_media(self, url):
        u = urlparse(url or "")
        if u.scheme not in ("http", "https") or not u.netloc:
            return False
        if re.search(r"\.(?:m3u8|mp4|flv|mkv)(?:$|[?#])", u.path, re.I):
            return True
        return "m3u8" in (u.path + u.query).lower()

    def _probe_media(self, url):
        if not self._is_media(url):
            return ""
        try:
            r = self.session.get(
                url,
                headers={**self.headers, "Range": "bytes=0-2047"},
                timeout=8,
                verify=False,
                stream=True,
            )
            try:
                data = next(r.iter_content(2048), b"")
                ctype = (r.headers.get("Content-Type") or "").lower()
                if r.ok and (
                    b"#EXTM3U" in data
                    or "mpegurl" in ctype
                    or b"ftyp" in data[:32]
                    or "video/" in ctype
                    or b"FLV" in data[:16]
                ):
                    return r.url or url
            finally:
                r.close()
        except Exception:
            pass
        return ""

    def _extend(self, extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip():
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    def homeContent(self, filter):
        d = self._json({"ac": "list", "pg": 1})
        raw = d.get("class") or []
        skip = set(SKIP_TYPES)
        for c in raw:
            if isinstance(c, dict) and str(c.get("type_pid", "0")) in skip:
                skip.add(str(c.get("type_id", "")))
        classes = []
        for c in raw:
            if not isinstance(c, dict):
                continue
            tid = str(c.get("type_id", ""))
            if tid and tid not in skip:
                classes.append({"type_id": tid, "type_name": str(c.get("type_name", ""))})
        years = [{"n": y, "v": y} for y in YEARS]
        filters = {c["type_id"]: [{"key": "year", "name": "年份", "value": years}] for c in classes}
        return {"class": classes, "list": [], "filters": filters}

    def homeVideoContent(self):
        d = self._json({"ac": "detail", "pg": 1})
        return {"list": [self._item(v) for v in (d.get("list") or []) if isinstance(v, dict)]}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not tid:
            pc = 1
            return {"page": pg, "pagecount": pc, "limit": 20, "total": 0, "list": []}
        params = {"ac": "detail", "t": tid, "pg": pg}
        year = str(self._extend(extend).get("year") or "").strip()
        if year:
            params["year"] = year
        return self._page(self._json(params), pg)

    def _detail_item(self, v):
        raw_from = str(v.get("vod_play_from") or "")
        raw_url = str(v.get("vod_play_url") or "")
        fs = raw_from.split("$$$")
        us = raw_url.split("$$$")
        direct, official = [], []
        if len(fs) == len(us):
            for code, urls in zip(fs, us):
                code = code.strip()
                eps = []
                for seg in urls.split("#"):
                    seg = seg.strip()
                    if not seg:
                        continue
                    if "$" in seg:
                        name, link = seg.split("$", 1)
                    else:
                        name, link = "", seg
                    link = self._fix(link)
                    if not link:
                        continue
                    eps.append("%s$%s" % (name.strip() or str(len(eps) + 1), link))
                if not eps:
                    continue
                target = direct if self._is_media(eps[0].split("$", 1)[1]) else official
                target.append((code, eps))
        lines = direct if direct else official
        if not lines:
            return None
        names = [LINE_NAMES.get(code, code or "线路%d" % (i + 1)) for i, (code, _) in enumerate(lines)]
        urls = ["#".join(eps) for _, eps in lines]
        content = re.sub(r"<[^>]+>", "", unescape(str(v.get("vod_content") or v.get("vod_blurb") or ""))).strip()
        item = self._item(v)
        item.update({
            "vod_actor": unescape(str(v.get("vod_actor") or "")),
            "vod_director": unescape(str(v.get("vod_director") or "")),
            "vod_area": str(v.get("vod_area") or ""),
            "vod_lang": str(v.get("vod_lang") or ""),
            "vod_score": str(v.get("vod_score") or ""),
            "vod_content": content,
            "vod_play_from": "$$$".join(names),
            "vod_play_url": "$$$".join(urls),
        })
        return item

    def detailContent(self, ids):
        ids = ids if isinstance(ids, list) else [ids]
        out, seen = [], set()
        for vid in ids:
            vid = str(vid or "").strip()
            if not vid or vid in seen:
                continue
            seen.add(vid)
            d = self._json({"ac": "detail", "ids": vid})
            for v in d.get("list") or []:
                if not isinstance(v, dict):
                    continue
                item = self._detail_item(v)
                if item:
                    out.append(item)
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not key:
            pc = 1
            return {"page": pg, "pagecount": pc, "limit": 20, "total": 0, "list": []}
        return self._page(self._json({"ac": "detail", "wd": key, "pg": pg}), pg)

    def playerContent(self, flag, id, vipFlags):
        url = self._fix(id)
        if not url:
            return {"parse": 1, "url": "", "header": json.dumps(self.headers)}
        if self._is_media(url):
            probe = self._probe_media(url)
            return {"parse": 0, "url": probe or url, "header": json.dumps(self.headers)}
        return {"parse": 1, "url": url, "header": json.dumps(self.headers)}
