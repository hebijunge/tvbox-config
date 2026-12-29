#!/usr/bin/python
import json
import re
import time
import requests
from base.spider import Spider

_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

_HOSTS = [
    "https://www.mtyy7.com",
    "https://www.mtyy7.cc",
    "https://www.mtyy9.cc",
    "https://mtyy1.cc",
]

_CLASS = [
    {"type_id": "26", "type_name": "短剧"},
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "3", "type_name": "综艺"},
]


class Spider(Spider):
    _ACTIVE = ""
    _ACTIVE_EXP = 0
    _HOME = {}

    def getName(self):
        return "麦田影院"

    def init(self, extend=""):
        self.name = "麦田影院"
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
        for blk in html.split('public-list-box')[1:]:
            m = re.search(r'href="/voddetail/([0-9]+)\.html"', blk)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            tm = re.search(r'title="([^"]*)"', blk)
            name = self._unescape(tm.group(1)) if tm else ""
            im = re.search(r'data-src="([^"]+)"', blk)
            pic = str(im.group(1)) if im else ""
            prb = re.search(r'public-list-prb[^>]*>([^<]*)', blk)
            prt = re.search(r'public-prt[^>]*>([^<]*)', blk)
            sub = re.search(r'public-list-subtitle[^>]*>([^<]*)', blk)
            rmk = " ".join([x for x in (self._unescape(prb.group(1)) if prb else "", self._unescape(prt.group(1)) if prt else "") if x])
            seen.add(vid)
            item = {"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": rmk}
            if sub is not None:
                item["vod_sub"] = self._unescape(sub.group(1))
            out.append(item)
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

    def homeContent(self, filter):
        return {"class": [dict(x) for x in _CLASS], "filters": {}, "list": self._home()}

    def homeVideoContent(self):
        return {"list": self._home()}

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._pg(pg)
        tid = str(tid).strip() if tid is not None else ""
        if not tid.isdigit():
            tid = "1"
        pc = self._pg(1)
        if pg > 1:
            return {"page": pg, "pagecount": pc, "limit": 0, "total": 0, "list": []}
        r = self._get("/vodtype/%s.html" % tid)
        items = self._parse_list(r.text if r is not None else "")
        return {"page": 1, "pagecount": pc, "limit": len(items), "total": len(items), "list": items}

    def searchContent(self, key, quick, pg="1"):
        pg = self._pg(pg)
        return {"page": pg, "pagecount": pg, "limit": 0, "total": 0, "list": []}

    def _lines(self, html, vid):
        labels = []
        i = html.find("anthology-tab")
        if i >= 0:
            j = html.find("anthology-list", i)
            seg = html[i:j if j > 0 else i + 4000]
            for m in re.finditer(r'&nbsp;([^<]+)', seg):
                labels.append(self._unescape(m.group(1)))
        froms = []
        urls = []
        boxes = html.split('anthology-list-box')[1:]
        idx = 0
        for blk in boxes:
            sid = re.search(r'/vodplay/%s-([0-9]+)-[0-9]+\.html' % vid, blk)
            if not sid:
                continue
            lid = sid.group(1)
            eps = []
            seen = set()
            for em in re.finditer(r'<a[^>]*href="/vodplay/%s-[0-9]+-([0-9]+)\.html"[^>]*>([^<]*)</a>' % vid, blk):
                en = self._unescape(em.group(2))
                key = em.group(1)
                if key in seen:
                    continue
                seen.add(key)
                if not en:
                    en = key
                eps.append((key, en))
            nm = labels[idx] if idx < len(labels) and labels[idx] else ("线路" + lid)
            idx += 1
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
        r = self._get("/voddetail/%s.html" % vid)
        html = r.text if r is not None else ""
        if not html:
            return {"list": []}
        nm = re.search(r'this-desc-title[^>]*>([^<]*)', html)
        name = self._unescape(nm.group(1)) if nm else ""
        if not name:
            tm = re.search(r"<title>([^<]*)", html)
            name = (tm.group(1) if tm else "").split("在线")[0].strip()
        pic = ""
        pm = re.search(r"this-pic-bj[^>]*background-image:\s*url\([\"']([^\"']+)[\"']\)", html)
        if pm:
            pic = pm.group(1)
        sm = re.search(r'this-desc-score[^>]*>\s*(?:<i[^>]*>\s*</i>)?\s*([0-9]+\.[0-9]+)', html)
        score = sm.group(1) if sm else ""
        ym = re.search(r'<i[^>]*>年份</i>\s*([0-9]{4})', html)
        year = ym.group(1) if ym else ""
        if not year:
            ym = re.search(r'年份[：:]\s*([0-9]{4})', html)
            year = ym.group(1) if ym else ""
        tm2 = re.search(r'focus-item-label-original[^>]*>([^<]*)', html)
        tname = self._unescape(tm2.group(1)) if tm2 else ""
        am = re.search(r'地区[：:]\s*</em>\s*([^<]+)', html)
        area = self._unescape(am.group(1)) if am else ""
        cm = re.search(r'类型[：:]\s*</em>((?:<a[^>]*>[^<]*</a>\s*&nbsp;?)+)', html)
        cts = re.findall(r'>([^<]+)</a>', cm.group(1)) if cm else []
        klass = " ".join([self._unescape(x) for x in cts if self._unescape(x)])
        act = ""
        dm = re.search(r'>导演[:：]</strong>(.*?)</div>', html, re.S)
        if dm:
            act = ""
            d2 = re.search(r'>([^<]+)</a>', dm.group(1))
            if d2:
                act = self._unescape(d2.group(1))
        am2 = re.search(r'>演员[:：]</strong>(.*?)</div>', html, re.S)
        actors = ""
        if am2:
            actors = " ".join(self._unescape(x) for x in re.findall(r'>([^<]+)</a>', am2.group(1)))
        cm2 = re.search(r'id="height_limit"[^>]*>(.*?)</div>', html, re.S)
        content = ""
        if cm2:
            content = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cm2.group(1))).strip()
            content = re.sub(r"^\s*(?:描述|简介)[：:]\s*", "", content)
        if not content:
            dsm = re.search(r'name="description"[^>]+content="([^"]*)"', html)
            content = self._unescape(dsm.group(1)) if dsm else name
        froms, urls = self._lines(html, vid)
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_actor": actors[:200],
            "vod_director": act[:80],
            "vod_content": content[:2000],
            "type_name": tname,
            "vod_remarks": " ".join([x for x in (tname, year) if x]),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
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

    def _resolve_url(self, url):
        if url.lower().startswith(("http://", "https://")):
            return url
        try:
            base = self._host()
            r1 = self.session.get(base + "/static/player/art.php", params={"get_signed_url": "1", "url": url}, headers={"User-Agent": _UA, "Referer": base + "/"}, timeout=15)
            if not r1.ok or not r1.text:
                return ""
            su = ""
            try:
                j1 = r1.json()
                su = str(j1.get("signed_url") or "")
            except Exception:
                m = re.search(r'"signed_url"\s*:\s*"([^"]+)"', r1.text)
                su = m.group(1) if m else ""
            if not su:
                return ""
            su = su.replace("\\/", "/")
            r2 = self.session.get(base + "/static/player/art.php" + su, headers={"User-Agent": _UA, "Referer": base + "/"}, timeout=15)
            if not r2.ok or not r2.text:
                return ""
            try:
                j2 = r2.json()
                return str(j2.get("jmurl") or "")
            except Exception:
                m = re.search(r'"jmurl"\s*:\s*"([^"]+)"', r2.text)
                return (m.group(1).replace("\\/", "/") if m else "")
        except Exception:
            return ""

    def _host(self):
        h = type(self)._ACTIVE
        if h and type(self)._ACTIVE_EXP > time.time():
            return h
        return self.host

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        url = ""
        if raw.lower().startswith(("http://", "https://")):
            url = raw
        else:
            parts = raw.split("|")
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
                vid, sid, ep = parts
                r = self._get("/vodplay/%s-%s-%s.html" % (vid, sid, ep))
                html = r.text if r is not None else ""
                pm = re.search(r"var player_data=(\{.*?\});?</script>", html, re.S)
                if pm:
                    try:
                        pd = json.loads(pm.group(1))
                    except Exception:
                        pd = {}
                    u0 = str(pd.get("url") or "").strip()
                    if u0:
                        url = self._resolve_url(u0)
        header = json.dumps(self.headers)
        if url:
            self._validate_media(url)
            return {"parse": 0, "url": url, "header": header}
        return {"parse": 1, "url": "", "header": header}
