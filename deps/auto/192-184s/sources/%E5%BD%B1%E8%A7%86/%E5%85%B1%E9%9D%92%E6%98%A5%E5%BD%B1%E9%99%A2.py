#!/usr/bin/python
import json
import re
import time
import requests
from base.spider import Spider

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

_HOSTS = ["https://www.gqc.app", "https://gqc.app"]

_CLASS = [
    {"type_id": "dianying", "type_name": "电影"},
    {"type_id": "lianxuju", "type_name": "连续剧"},
    {"type_id": "zongyi", "type_name": "综艺"},
    {"type_id": "dongman", "type_name": "动漫"},
    {"type_id": "duanju", "type_name": "短剧"},
]


class Spider(Spider):
    _ACTIVE = ""
    _ACTIVE_EXP = 0
    _HOME = {}
    _FILTER = {}

    def getName(self):
        return "共青春影院"

    def init(self, extend=""):
        self.name = "共青春影院"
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

    def _hosts(self):
        a = type(self)._ACTIVE
        if a and type(self)._ACTIVE_EXP > time.time():
            return [a] + [h for h in self.hosts if h != a]
        return list(self.hosts)

    def _mark(self, h):
        type(self)._ACTIVE = h
        type(self)._ACTIVE_EXP = time.time() + 1800

    def _get(self, path):
        for h in self._hosts():
            try:
                r = self.session.get(h + path, headers={"User-Agent": _UA, "Referer": h + "/"}, timeout=15)
                if not r.ok or not r.text:
                    continue
                t = r.text
                if "Just a moment" in t[:500]:
                    continue
                self._mark(h)
                return r
            except Exception:
                continue
        return None

    def _num(self, v, dft=0):
        try:
            return int(str(v).strip())
        except Exception:
            return dft

    def _pg(self, pg):
        n = self._num(pg, 1)
        return n if n > 0 else 1

    def _unescape(self, s):
        return str(s or "").replace("&nbsp;", " ").replace("&amp;", "&").strip()

    def _parse_list(self, html):
        out = []
        seen = set()
        if not html:
            return out
        for blk in html.split('<li class="fed-list-item')[1:]:
            m = re.search(r'/neirong/([0-9]+)\.html', blk)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            im = re.search(r'data-original="([^"]+)"', blk)
            sm = re.search(r'class="fed-list-score[^>]*>([^<]*)', blk)
            rm = re.search(r'class="fed-list-remarks[^>]*>([^<]*)', blk)
            nm = re.search(r'class="fed-list-title[^>]*>([^<]*)', blk)
            name = self._unescape(nm.group(1)) if nm else ""
            if not name:
                tm = re.search(r'href="/neirong/[0-9]+\.html"[^>]*>([^<]+)</a>', blk)
                name = self._unescape(tm.group(1)) if tm else ""
            score = self._unescape(sm.group(1)) if sm else ""
            remark = self._unescape(rm.group(1)) if rm else ""
            rmk = " ".join([x for x in (remark, score) if x])
            seen.add(vid)
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": str(im.group(1)) if im else "",
                "vod_remarks": rmk,
            })
        return out

    def _home(self):
        cache = type(self)._HOME
        if cache.get("exp", 0) > time.time() and cache.get("items"):
            return cache["items"]
        r = self._get("/")
        items = self._parse_list(r.text if r is not None else "")
        if items:
            type(self)._HOME = {"exp": time.time() + 600, "items": items}
        return items

    def _filters(self):
        cache = type(self)._FILTER
        if cache.get("exp", 0) > time.time() and cache.get("f"):
            return cache["f"]
        r = self._get("/vodshow/dianying-----------.html")
        html = r.text if r is not None else ""
        areas = []
        years = []
        if "<dt>地区</dt>" in html:
            i = html.find("<dt>地区</dt>")
            j = html.find("<dt>", i + 5)
            seg = html[i:j if j > 0 else i + 12000]
            for m in re.finditer(r'<dd><a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', seg):
                href, nm = m.group(1), self._unescape(m.group(2))
                am = re.search(r'/vodshow/dianying-([^\-]*)----------\.html', href)
                areas.append({"n": nm, "v": am.group(1) if am else ""})
        if "<dt>年代</dt>" in html:
            i = html.find("<dt>年代</dt>")
            j = html.find("<dt>", i + 5)
            seg = html[i:j if j > 0 else i + 14000]
            for m in re.finditer(r'<dd><a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', seg):
                href, nm = m.group(1), self._unescape(m.group(2))
                ym = re.search(r'-([0-9]{4})\.html', href)
                years.append({"n": nm, "v": ym.group(1) if ym else ""})
        f = {}
        if areas or years:
            groups = []
            if areas:
                groups.append({"key": "area", "name": "地区", "value": areas})
            if years:
                groups.append({"key": "year", "name": "年代", "value": years})
            for c in _CLASS:
                f[c["type_id"]] = groups
        if f:
            type(self)._FILTER = {"exp": time.time() + 1800, "f": f}
        return f

    def homeContent(self, filter):
        return {"class": [dict(x) for x in _CLASS], "filters": self._filters(), "list": self._home()}

    def homeVideoContent(self):
        return {"list": self._home()}

    def _ext(self, extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._pg(pg)
        ext = self._ext(extend)
        tid = str(tid).strip() if tid is not None else ""
        if not tid or not re.search(r"^[a-z]+$", tid):
            tid = "dianying"
        area = str(ext.get("area") or "").strip()
        year = str(ext.get("year") or "").strip()
        if not re.search(r"^[0-9]{4}$", year):
            year = ""
        path = "/vodshow/%s-%s-------%s---%s.html" % (tid, area, pg, year)
        r = self._get(path)
        html = r.text if r is not None else ""
        items = self._parse_list(html)
        pc = 0
        tm = re.search(r'data-total="([0-9]+)"', html)
        if tm:
            pc = self._num(tm.group(1), 0)
        if pc <= 0:
            pc = pg + 1 if items else pg
        total = 0
        cm = re.search(r"fed-count'\)\.innerHTML='([0-9]+)'", html)
        if cm:
            total = self._num(cm.group(1), 0)
        return {"page": pg, "pagecount": pc, "limit": len(items), "total": total, "list": items}

    def searchContent(self, key, quick, pg="1"):
        pg = self._pg(pg)
        return {"page": pg, "pagecount": pg, "limit": 0, "total": 0, "list": []}

    def _lines(self, html, vid):
        tabs = []
        seen = set()
        for m in re.finditer(r'href="/bofang/%s-([0-9]+)-1\.html"[^>]*>\s*([^<]+?)\s*<span' % vid, html):
            lid = m.group(1)
            nm = self._unescape(m.group(2))
            if lid in seen:
                continue
            seen.add(lid)
            tabs.append((lid, nm or ("线路" + lid)))
        eps_map = {}
        for blk in html.split('<div class="fed-play-item')[1:]:
            bm = re.search(r'/bofang/%s-([0-9]+)-[0-9]+\.html' % vid, blk)
            if not bm:
                continue
            lid = bm.group(1)
            lst = eps_map.setdefault(lid, [])
            for em in re.finditer(r'<a[^>]+href="/bofang/%s-[0-9]+-([0-9]+)\.html"[^>]*>([^<]+)</a>' % vid, blk):
                en = self._unescape(em.group(2))
                if not en or en == "立即播放":
                    continue
                key = (lid, em.group(1))
                if any(x[0] == em.group(1) for x in lst):
                    continue
                lst.append((em.group(1), en))
        if not tabs:
            for lid in eps_map:
                tabs.append((lid, "线路" + lid))
        froms, urls = [], []
        for lid, nm in tabs:
            eps = eps_map.get(lid) or []
            if not eps:
                continue
            parts = []
            for ep, en in eps:
                parts.append("%s$%s|%s|%s" % (en.replace("$", " ").replace("#", " "), vid, lid, ep))
            froms.append(nm.replace("$", " ").replace("#", " "))
            urls.append("#".join(parts))
        return froms, urls

    def detailContent(self, ids):
        vid = ""
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        elif ids is not None:
            vid = str(ids)
        vid = vid.strip()
        if not vid.isdigit():
            return {"list": []}
        r = self._get("/neirong/%s.html" % vid)
        html = r.text if r is not None else ""
        if not html:
            return {"list": []}
        tm = re.search(r"<title>([^<]*)", html)
        title = tm.group(1) if tm else ""
        name = title.split("_")[0].strip() if "_" in title else title.strip()
        pic = ""
        im = re.search(r'property="og:image" content="([^"]*)"', html)
        if im:
            pic = im.group(1)
        sm = re.search(r'class="fed-list-score[^>]*>([^<]*)', html)
        rm = re.search(r'class="fed-list-remarks[^>]*>([^<]*)', html)
        score = self._unescape(sm.group(1)) if sm else ""
        remark = self._unescape(rm.group(1)) if rm else ""
        flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", html, re.S)))
        flat = flat.replace("&nbsp;", " ")
        def _fld(lab):
            m = re.search(lab + r"[：:]\s*(.*?)(?=\s*(?:导演|分类|地区|年份|更新|简介)[：:]|$)", flat)
            return self._unescape(m.group(1)) if m else ""
        actor = _fld("主演")[:200]
        direct = _fld("导演")[:80]
        cat = _fld("分类")[:40]
        area = _fld("地区")[:40]
        year = _fld("年份")[:10]
        ct = re.search(r"简介[：:]\s*(.*?)(?=\s*(?:立即播放|网盘搜索|用手机扫描|$))", flat)
        content = self._unescape(ct.group(1)) if ct else name
        froms, urls = self._lines(html, vid)
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_actor": actor.replace("  ", " ").strip(),
            "vod_director": direct,
            "vod_content": content[:2000],
            "type_name": cat,
            "vod_remarks": " ".join([x for x in (remark, score) if x]),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        if score and score.replace(".", "", 1).strip("0"):
            vod["vod_score"] = score
        return {"list": [vod]}

    def _urls(self, html):
        out = []
        for u in re.findall(r'data-play="([^"]+)"', html):
            u = str(u).strip()
            if not u:
                continue
            if u.startswith("//"):
                u = "https:" + u
            if u not in out:
                out.append(u)
        arr = re.search(r"__ecPlayUrls\s*=\s*(\[[^\]]*\])", html)
        if arr:
            try:
                lst = json.loads(arr.group(1))
                if isinstance(lst, list):
                    for x in lst:
                        x = str(x or "").strip()
                        if x and x not in out:
                            out.append(x)
            except Exception:
                pass
        return out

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
            if self._validate_media(raw) or ".m3u8" in raw:
                url = raw
        else:
            parts = raw.split("|")
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
                vid, lid, ep = parts
                r = self._get("/bofang/%s-%s-%s.html" % (vid, lid, ep))
                html = r.text if r is not None else ""
                cands = self._urls(html)
                for u in cands:
                    if ".m3u8" in u.lower():
                        url = u
                        break
                if not url and cands:
                    # 非 m3u8 线路（弹幕/解析站 HTML 页），交壳 WebView 嗅探
                    u0 = cands[0]
                    if u0.startswith("//"):
                        u0 = "https:" + u0
                    return {"parse": 1, "url": u0, "header": json.dumps(self.headers)}
        header = json.dumps(self.headers)
        if url:
            self._validate_media(url)
            return {"parse": 0, "url": url, "header": header}
        return {"parse": 1, "url": "", "header": header}
