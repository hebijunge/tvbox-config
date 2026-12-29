#!/usr/bin/python
import json
import re
import time
import requests
from base.spider import Spider

_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

_HOSTS = [
    "https://www.yxxq60.cc",
    "https://www.yxxq38.cc",
    "https://www.yxxq50.cc",
    "https://www.yxxq63.cc",
    "https://www.yxxq30.cc",
    "https://www.yxxq65.cc",
    "https://www.yxxq64.cc",
    "https://www.yxxq59.cc",
]

_CLASS = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "20", "type_name": "纪录片"},
    {"type_id": "36", "type_name": "短剧"},
    {"type_id": "38", "type_name": "体育"},
]


class Spider(Spider):
    _ACTIVE = ""
    _ACTIVE_EXP = 0
    _HOME = {}

    def getName(self):
        return "映像星球"

    def init(self, extend=""):
        self.name = "映像星球"
        self.hosts = list(_HOSTS)
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    h = str(cfg.get("host") or "").strip().rstrip("/")
                    if h.startswith("http"):
                        self.hosts = [h] + [x for x in self.hosts if x != h]
                elif s.startswith("http"):
                    h = s.rstrip("/")
                    self.hosts = [h] + [x for x in self.hosts if x != h]
            except Exception:
                pass
        self.host = self.hosts[0]
        self.headers = {"User-Agent": _UA, "Referer": self.host + "/"}
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.session.headers.update({"Cookie": "qd_route_verified=1"})

    def _hosts(self):
        a = type(self)._ACTIVE
        if a and type(self)._ACTIVE_EXP > time.time():
            return [a] + [h for h in self.hosts if h != a]
        return list(self.hosts)

    def _mark(self, h):
        type(self)._ACTIVE = h
        type(self)._ACTIVE_EXP = time.time() + 1800

    def _get(self, path, params=None):
        for h in self._hosts():
            try:
                hdr = {"User-Agent": _UA, "Referer": h + "/", "Origin": h}
                r = self.session.get(h + path, params=params or None, headers=hdr, timeout=15)
                if not r.ok:
                    continue
                t = r.text or ""
                if "route-transfer" in t and "访问线路" in t:
                    continue
                if not t:
                    continue
                self._mark(h)
                return r
            except Exception:
                continue
        return None

    def _getj(self, path, params=None):
        for h in self._hosts():
            try:
                r = self.session.get(h + path, params=params or None, headers={"User-Agent": _UA, "Referer": h + "/"}, timeout=15)
                if not r.ok or not r.text:
                    continue
                j = r.json()
                if isinstance(j, dict):
                    self._mark(h)
                    return j
            except Exception:
                continue
        return {}

    def _postj(self, path, payload):
        for h in self._hosts():
            try:
                hdr = {"User-Agent": _UA, "Origin": h, "Referer": h + "/", "Content-Type": "application/json"}
                r = self.session.post(h + path, data=json.dumps(payload, ensure_ascii=False), headers=hdr, timeout=15)
                if not r.ok or not r.text:
                    continue
                j = r.json()
                if not isinstance(j, dict):
                    continue
                if self._num(j.get("code")) == 20003:
                    continue
                self._mark(h)
                return j
            except Exception:
                continue
        return {}

    def _num(self, v, dft=0):
        try:
            return int(str(v).strip())
        except Exception:
            return dft

    def _pg(self, pg):
        n = self._num(pg, 1)
        return n if n > 0 else 1

    def _unescape(self, s):
        return str(s or "").replace("&amp;", "&").replace("&quot;", '"').replace("&apos;", "'").replace("&#39;", "'").replace("&#42;", " ")

    def _parse_items(self, html):
        out = []
        seen = set()
        if not html:
            return out
        for m in re.finditer(r'<a href="/v/([0-9]+)-[^"]*\.html"([^>]*)>', html):
            attrs = m.group(2) or ""
            if "module-poster-item" not in attrs:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            tm = re.search(r'title="([^"]*)"', attrs)
            name = self._unescape(tm.group(1)) if tm else ""
            end = html.find("</a>", m.end())
            block = html[m.end():end if end > 0 else m.end() + 3000]
            nm = re.search(r'class="module-item-note">([^<]*)', block)
            note = self._unescape(nm.group(1)).strip() if nm else ""
            dm = re.search(r'class="module-item-douban">([^<]*)', block)
            douban = self._unescape(dm.group(1)).strip() if dm else ""
            im = re.search(r'<img[^>]+src="([^"]+)"', block)
            pic = self._unescape(im.group(1)).strip() if im else ""
            if not name:
                t2 = re.search(r'class="module-poster-item-title">([^<]*)', block)
                name = self._unescape(t2.group(1)).strip() if t2 else ""
            remark = note or douban
            if not remark:
                remark = douban
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": remark})
        return out

    def _sitem(self, x):
        remark = str(x.get("vod_remarks") or "").strip()
        if not remark:
            score = str(x.get("vod_score") or "").strip()
            if score and score.replace(".", "", 1).strip("0"):
                remark = score
        return {
            "vod_id": str(x.get("vod_id") or ""),
            "vod_name": str(x.get("vod_name") or ""),
            "vod_pic": str(x.get("vod_pic") or ""),
            "vod_remarks": remark,
        }

    def _home(self):
        cache = type(self)._HOME
        if cache.get("exp", 0) > time.time() and cache.get("items"):
            return cache["items"]
        r = self._get("/")
        items = self._parse_items(r.text if r is not None else "")
        if items:
            type(self)._HOME = {"exp": time.time() + 600, "items": items}
        return items

    def homeContent(self, filter):
        return {"class": [dict(x) for x in _CLASS], "filters": {}, "list": self._home()}

    def homeVideoContent(self):
        return {"list": self._home()}

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._pg(pg)
        tid = str(tid).strip() if tid is not None else ""
        if not tid.isdigit():
            tid = "1"
        r = self._get("/t/" + tid + "/", {"page": pg})
        items = self._parse_items(r.text if r is not None else "")
        pagecount = pg + 1 if items else pg
        return {"page": pg, "pagecount": pagecount, "limit": len(items), "total": 0, "list": items}

    def searchContent(self, key, quick, pg="1"):
        pg = self._pg(pg)
        k = str(key or "").strip()
        if not k:
            return {"page": pg, "pagecount": pg, "limit": 0, "total": 0, "list": []}
        j = self._getj("/api/v2/page/search", {"wd": k, "page": pg})
        data = j.get("data") if isinstance(j.get("data"), dict) else {}
        pl = data.get("payload") if isinstance(data.get("payload"), dict) else {}
        items = [x for x in (pl.get("items") or []) if isinstance(x, dict)]
        more = bool(pl.get("has_more"))
        pagecount = pg + 1 if more else pg
        total = self._num(pl.get("total")) or len(items)
        return {"page": pg, "pagecount": pagecount, "limit": len(items), "total": total, "list": [self._sitem(x) for x in items]}

    def _lines(self, d, vid):
        lines = d.get("playlist") if isinstance(d.get("playlist"), list) else []
        froms = []
        urls = []
        used = set()
        for ln in lines:
            if not isinstance(ln, dict):
                continue
            ut = str(ln.get("line_type") or "").strip()
            if ut == "share":
                continue
            eps = [e for e in (ln.get("episodes") or []) if isinstance(e, dict) and e.get("url_id")]
            if not eps:
                continue
            lid = str(ln.get("line_id") or "").strip()
            if not lid:
                continue
            label = str(ln.get("play_from") or ln.get("line_name") or ln.get("source_label") or "").strip()
            if not label:
                label = "线路" + lid
            label = label.replace("$", " ").replace("#", " ")
            if label in used:
                k = 2
                while ("%s %d" % (label, k)) in used:
                    k += 1
                label = "%s %d" % (label, k)
            used.add(label)
            svod = str(ln.get("source_vod_id") or vid)
            parts = []
            for i, e in enumerate(eps):
                nm = str(e.get("episode_name") or "").strip()
                if not nm:
                    nm = "第%s集" % (e.get("episode_no") or (i + 1))
                nm = nm.replace("$", " ").replace("#", " ")
                parts.append("%s$%s|%s|%s|%s" % (nm, vid, lid, e.get("url_id"), svod))
            froms.append(label)
            urls.append("#".join(parts))
        return froms, urls

    def detailContent(self, ids):
        vid = ""
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        elif ids is not None:
            vid = str(ids)
        vid = vid.strip()
        if not vid or not vid.isdigit():
            return {"list": []}
        j = self._getj("/api/v2/page/detail", {"id": vid, "ads": 1})
        d = j.get("data") if isinstance(j.get("data"), dict) else {}
        v = d.get("vod") if isinstance(d.get("vod"), dict) else {}
        if not v:
            return {"list": []}
        froms, urls = self._lines(d, vid)
        if not froms or len(froms) != len(urls):
            froms, urls = [], []
        remark = str(v.get("vod_remarks") or "").strip()
        vod = {
            "vod_id": str(v.get("vod_id") or vid),
            "vod_name": str(v.get("vod_name") or ""),
            "vod_pic": str(v.get("vod_pic") or ""),
            "vod_year": str(v.get("vod_year") or ""),
            "vod_area": str(v.get("vod_area") or ""),
            "vod_lang": str(v.get("vod_lang") or ""),
            "vod_actor": str(v.get("vod_actor") or ""),
            "vod_director": str(v.get("vod_director") or ""),
            "vod_content": str(v.get("vod_content") or v.get("vod_blurb") or v.get("vod_plot") or ""),
            "type_name": str(d.get("type_name") or ""),
            "vod_remarks": remark,
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        score = str(v.get("vod_score") or "").strip()
        if score and score.replace(".", "", 1).strip("0"):
            vod["vod_score"] = score
        return {"list": [vod]}

    def _validate_media(self, url):
        try:
            if not url.lower().startswith(("http://", "https://")):
                return False
            hdr = {"User-Agent": _UA, "Referer": self.host + "/"}
            for _ in range(2):
                try:
                    r = self.session.get(url, headers=hdr, timeout=12, stream=True)
                    try:
                        head = next(r.iter_content(256), b"")
                    finally:
                        r.close()
                    ct = str(r.headers.get("Content-Type") or "").lower()
                    if r.ok and (b"#EXTM3U" in head or "mpegurl" in ct):
                        return True
                except Exception:
                    continue
            return False
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        url = ""
        if raw.lower().startswith(("http://", "https://")):
            url = raw
        else:
            parts = raw.split("|")
            if len(parts) >= 3:
                vid, lid, uid = parts[0].strip(), parts[1].strip(), parts[2].strip()
                svod = parts[3].strip() if len(parts) > 3 and parts[3].strip() else vid
                for _ in range(2):
                    body = {"vod_id": self._num(vid), "line_id": self._num(lid), "url_id": self._num(uid), "source_vod_id": self._num(svod)}
                    t = self._postj("/api/v2/vods/" + vid + "/play/ticket", body)
                    td = t.get("data") if isinstance(t.get("data"), dict) else {}
                    tok = td.get("token")
                    if not tok:
                        continue
                    z = self._postj("/api/v2/play/resolve", {"token": tok})
                    zd = z.get("data") if isinstance(z.get("data"), dict) else {}
                    url = str(zd.get("play_url") or "")
                    if url:
                        break
        header = json.dumps(self.headers)
        if url:
            self._validate_media(url)
            return {"parse": 0, "url": url, "header": header}
        return {"parse": 1, "url": "", "header": header}
