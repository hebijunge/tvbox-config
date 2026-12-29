#!/usr/bin/python
import hashlib
import json
import math
import re
import time
from html import unescape
from urllib.parse import quote, unquote, urlparse

import requests
from base.spider import Spider

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
DEFAULT_HOST = "https://www.dushe1.app"
DEFAULT_RES_HOST = "https://vres.jzxjlj.com"
PAGE_SIZE = 18
CLASSES = (
    ("1", "电影"),
    ("2", "连续剧"),
    ("3", "动漫"),
    ("4", "综艺纪录"),
    ("6", "短剧"),
)
FILTER_KEYS = {"类型": "class", "剧情": "class", "地区": "area", "语言": "lang", "年份": "year", "排序": "sort"}
FILTER_FIELD_INDEX = {"class": 1, "area": 2, "lang": 3, "year": 4, "sort": 5}


class Spider(Spider):
    def getName(self):
        return "毒舌电影"

    def init(self, extend=""):
        self.host = DEFAULT_HOST
        self.res_host = DEFAULT_RES_HOST
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    h = str(cfg.get("host") or cfg.get("url") or "").strip()
                    if h:
                        self.host = h if "://" in h else "https://" + h
                    rh = str(cfg.get("res_host") or cfg.get("res") or "").strip()
                    if rh:
                        self.res_host = rh if "://" in rh else "https://" + rh
                elif "://" in s:
                    self.host = s.strip()
            except Exception:
                pass
        self.host = self.host.rstrip("/")
        self.res_host = self.res_host.rstrip("/")
        self.headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._filters_cache = None
        self._defaults = {}
        self._home_cache = None
        self._home_ts = 0
        self._token = ""
        self._token_ts = 0

    def _is_challenge(self, text):
        return "cdndefend" in text[:4000] and "a0_0x2a54" in text

    def _solve_challenge(self, text):
        m = re.search(r"a0_0x2a54=\['([0-9A-Fa-f]{16,})'", text)
        if not m:
            return False
        hx = m.group(1)
        try:
            n1 = int(hx[0], 16)
        except Exception:
            return False
        t = re.search(r"\[n1\]\s*===?\s*0x([0-9a-fA-F]+)\s*&&\s*[A-Za-z0-9_$]+\[n1\+0x1\]\s*===?\s*0x([0-9a-fA-F]+)", text)
        b1, b2 = (int(t.group(1), 16), int(t.group(2), 16)) if t else (0xB0, 0x0B)
        i = 0
        while i < 5000000:
            d = hashlib.sha1((hx + str(i)).encode("utf-8")).digest()
            if len(d) > n1 + 1 and d[n1] == b1 and d[n1 + 1] == b2:
                break
            i += 1
        if i >= 5000000:
            return False
        host = urlparse(self.host).hostname or ""
        self.session.cookies.set("cdndefend_js_cookie", hx + str(i), domain=host)
        return True

    def _get(self, url, timeout=20):
        for _ in range(3):
            try:
                r = self.session.get(url, timeout=timeout, verify=False)
            except Exception:
                time.sleep(0.4)
                continue
            text = r.text or ""
            if self._is_challenge(text):
                if self._solve_challenge(text):
                    continue
                return ""
            if r.status_code == 200:
                return text
            if r.status_code in (301, 302, 303, 307, 308):
                return text
            time.sleep(0.3)
        return ""

    def _clean(self, s):
        s = re.sub(r"<[^>]+>", " ", str(s or ""))
        s = unescape(s)
        return re.sub(r"\s+", " ", s).strip()

    def _url(self, s):
        return str(s or "").replace("&amp;", "&").replace("&#38;", "&").replace("&#x26;", "&").strip()

    def _fix_pic(self, url):
        url = self._url(url)
        if not url or "logo_placeholder" in url:
            return ""
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("/"):
            return self.res_host + url
        if url.startswith("http://") or url.startswith("https://"):
            if "jzxjlj.com" in url and "/vod1/" in url:
                return self.res_host + url[url.index("/vod1/"):]
            return url
        return self.res_host + "/" + url.lstrip("/")

    def _pick_pic(self, block):
        block = block or ""
        for u in re.findall(r'data-original="([^"]+)"', block):
            p = self._fix_pic(u)
            if p:
                return p
        for u in re.findall(r'(?:data-src|src)="([^"]+)"', block):
            p = self._fix_pic(u)
            if p:
                return p
        return ""

    def _vitem(self, vid, block):
        name = ""
        mt = re.search(r'<div class="v-item-title">\s*(.*?)\s*</div>', block, re.S)
        if mt:
            name = self._clean(mt.group(1))
        if not name:
            mt = re.search(r'alt="([^"]+)"', block)
            if mt:
                name = self._clean(mt.group(1))
        remarks = ""
        mb = re.search(r'<div class="v-item-bottom">\s*<span>(.*?)</span>', block, re.S)
        if mb:
            remarks = self._clean(mb.group(1))
        if not remarks:
            ms = re.search(r'<div class="v-item-top-left">\s*<span>(.*?)</span>', block, re.S)
            if ms:
                remarks = self._clean(ms.group(1))
        return {"vod_id": str(vid), "vod_name": name, "vod_pic": self._pick_pic(block), "vod_remarks": remarks}

    def _parse_list(self, html):
        items = []
        seen = set()
        for vid, block in re.findall(r'<a[^>]+href="/detail/(\d+)\.html"[^>]*class="v-item"[^>]*>(.*?)</a>', html or "", re.S):
            if vid in seen:
                continue
            seen.add(vid)
            it = self._vitem(vid, block)
            if it["vod_name"] or it["vod_pic"]:
                items.append(it)
        return items

    def _filter_value(self, href, key):
        m = re.search(r"/show/([^/]+?)\.html", self._url(href))
        if not m:
            return None
        parts = m.group(1).split("-")
        idx = FILTER_FIELD_INDEX.get(key)
        if idx is None or len(parts) <= idx:
            return None
        return unquote(parts[idx]).strip()

    def _parse_filters(self, tid):
        html = self._get("%s/show/%s------.html" % (self.host, tid), timeout=20)
        out = []
        defaults = {}
        if not html:
            return out, defaults
        si = html.find('<div class="filter-box')
        ei = html.find('<div class="pagenation-box', si if si >= 0 else 0)
        seg = html[si:ei] if si >= 0 and ei > si else (html[si:si + 30000] if si >= 0 else html)
        for part in seg.split('<div class="filter-row">')[1:]:
            mt = re.search(r"<strong>(.*?)</strong>", part, re.S)
            if not mt:
                continue
            title = self._clean(mt.group(1)).rstrip(":：").strip()
            key = FILTER_KEYS.get(title)
            if not key:
                for k, v in FILTER_KEYS.items():
                    if k in title:
                        key = v
                        break
            if not key:
                continue
            opts = []
            seenv = set()
            for href, cls, label in re.findall(r'<a href="([^"]+)"\s+class="filter-item([^"]*)"[^>]*>(.*?)</a>', part, re.S):
                val = self._filter_value(href, key)
                if val is None or val in seenv:
                    continue
                text = self._clean(label)
                if val == "":
                    text = "全部"
                if not text:
                    text = val
                seenv.add(val)
                opts.append({"n": text, "v": val})
                if "active" in cls:
                    defaults[key] = val
            if len(opts) > 1:
                out.append({"key": key, "name": title or key, "value": opts})
        return out, defaults

    def _filters(self):
        if self._filters_cache is not None:
            return self._filters_cache
        filters = {}
        defaults = {}
        for tid, _ in CLASSES:
            try:
                fl, df = self._parse_filters(tid)
            except Exception:
                fl, df = [], {}
            filters[tid] = fl
            defaults[tid] = df
        self._filters_cache = filters
        self._defaults = defaults
        return filters

    def _home_items(self):
        now = time.time()
        if self._home_cache is not None and now - self._home_ts < 120:
            return self._home_cache
        html = self._get(self.host + "/", timeout=20)
        items = self._parse_list(html or "")
        self._home_cache = items
        self._home_ts = now
        return items

    def homeContent(self, filter):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CLASSES]
        filters = {}
        try:
            filters = self._filters()
        except Exception:
            filters = {}
        try:
            items = self._home_items()
        except Exception:
            items = []
        return {"class": classes, "filters": filters, "list": items}

    def homeVideoContent(self):
        try:
            return {"list": self._home_items()}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        empty = {"page": pg, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        if tid not in [c[0] for c in CLASSES]:
            return empty
        ex = {}
        if isinstance(extend, dict):
            ex = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                d = json.loads(extend)
                if isinstance(d, dict):
                    ex = d
            except Exception:
                ex = {}
        if self._filters_cache is None:
            try:
                self._filters()
            except Exception:
                pass
        df = (self._defaults or {}).get(tid, {})
        vals = {}
        for key in ("class", "area", "lang", "year", "sort"):
            v = str(ex.get(key) or "").strip()
            if not v:
                v = str(df.get(key) or "").strip()
            vals[key] = v
        if not vals["sort"]:
            vals["sort"] = "3"
        seg = "-".join([
            quote(tid, safe=""),
            quote(vals["class"], safe=""),
            quote(vals["area"], safe=""),
            quote(vals["lang"], safe=""),
            quote(vals["year"], safe=""),
            quote(vals["sort"], safe=""),
            str(pg),
        ])
        html = self._get("%s/show/%s.html" % (self.host, seg), timeout=20)
        items = self._parse_list(html) if html else []
        has_next = 'class="page-item-next"' in (html or "")
        if items:
            pagecount = pg + 1 if has_next else pg
            total = pg * PAGE_SIZE if has_next else (pg - 1) * PAGE_SIZE + len(items)
        else:
            pagecount = 0 if pg == 1 else pg
            total = 0
        return {"page": pg, "pagecount": pagecount, "limit": PAGE_SIZE, "total": total, "list": items}

    def _parse_detail(self, html, vid):
        title = ""
        mt = re.search(r'<div class="detail-title">(.*?)</div>', html, re.S)
        if mt:
            cands = [self._clean(s) for s in re.findall(r"<strong>(.*?)</strong>", mt.group(1), re.S)]
            cands = [x for x in cands if x]
            if cands:
                uniq = [x for x in cands if cands.count(x) == 1]
                title = (uniq or cands)[0]
        if not title:
            mt2 = re.search(r"<title>(.*?)</title>", html, re.S)
            if mt2:
                title = self._clean(mt2.group(1)).split("-高清")[0].strip()
        pic = ""
        mc = re.search(r'<div class="detail-pic">(.*?)</div>', html, re.S)
        if mc:
            pic = self._pick_pic(mc.group(1))
        year = ""
        area = ""
        cls_list = []
        mtag = re.search(r'<div class="detail-tags[^"]*">(.*?)</div>', html, re.S)
        if mtag:
            for href, txt in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', mtag.group(1), re.S):
                t = self._clean(txt)
                seg = re.search(r"/show/([^/]+?)\.html", self._url(href))
                if seg:
                    parts = seg.group(1).split("-")
                    if len(parts) >= 7:
                        y = unquote(parts[4]).strip() if parts[4] else ""
                        a = unquote(parts[2]).strip() if parts[2] else ""
                        c = unquote(parts[1]).strip() if parts[1] else ""
                        if y and not year:
                            year = y
                        if a and not area:
                            area = a
                        if c:
                            if c not in cls_list:
                                cls_list.append(c)
                            continue
                if re.match(r"^\d{4}$", t) and not year:
                    year = t
        rows = {}
        for side, main in re.findall(r'<div class="detail-info-row">\s*<div class="detail-info-row-side">(.*?)</div>\s*<div class="detail-info-row-main">(.*?)</div>', html, re.S):
            k = self._clean(side).rstrip(":：").strip()
            v = self._clean(main)
            if k and v and k not in rows:
                rows[k] = v
        content = ""
        md = re.search(r'<div class="detail-desc">(.*?)</div>', html, re.S)
        if md:
            t = unescape(md.group(1))
            t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
            t = re.sub(r"<[^>]+>", "", t)
            content = unescape(t).strip()
        sources = []
        si = html.find('class="source-list-box-main"')
        if si >= 0:
            ei = html.find('class="episode-list-box', si)
            seg = html[si:ei] if ei > si else html[si:si + 30000]
            sources = [self._clean(x) for x in re.findall(r'<span class="source-item-label">(.*?)</span>', seg, re.S)]
        blocks = re.findall(r'<div class="episode-list"[^>]*>(.*?)</div>', html, re.S)
        froms = []
        urls = []
        for idx in range(min(len(sources), len(blocks))):
            name = sources[idx].replace("$$$", " ").strip()
            if name.upper() == "4K":
                continue
            eps = []
            for href, label in re.findall(r'<a href="(/play/[^"]+)"[^>]*class="episode-item"[^>]*>(.*?)</a>', blocks[idx], re.S):
                mm = re.search(r"/play/(\d+)-(\d+)-(\d+)\.html", href)
                if not mm:
                    continue
                if mm.group(2) == "35":
                    continue
                ename = self._clean(label).replace("$", " ").replace("#", " ").strip()
                if not ename:
                    ename = str(len(eps) + 1)
                eps.append(ename + "$" + mm.group(1) + "-" + mm.group(2) + "-" + mm.group(3))
            if not eps:
                continue
            base = name or ("线路%d" % (idx + 1))
            uname = base
            k = 2
            while uname in froms:
                uname = "%s_%d" % (base, k)
                k += 1
            froms.append(uname)
            urls.append("#".join(eps))
        out = {
            "vod_id": str(vid),
            "vod_name": title,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_class": " ".join(cls_list),
            "vod_actor": rows.get("演员") or rows.get("主演") or "",
            "vod_director": rows.get("导演") or "",
            "vod_content": content,
            "vod_remarks": rows.get("备注") or rows.get("状态") or "",
            "vod_score": (rows.get("豆瓣") or rows.get("评分") or "").replace("分", "").strip(),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        return out

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        if vid.startswith("vod:"):
            vid = vid[4:]
        m = re.search(r"(\d+)", vid)
        vid = m.group(1) if m else ""
        if not vid:
            return {"list": []}
        html = self._get("%s/detail/%s.html" % (self.host, vid), timeout=20)
        if not html:
            return {"list": []}
        out = self._parse_detail(html, vid)
        if not out.get("vod_name") and not out.get("vod_pic"):
            return {"list": []}
        return {"list": [out]}

    def _search_token(self, force=False):
        now = time.time()
        if not force and self._token and now - self._token_ts < 600:
            return self._token
        html = self._get(self.host + "/", timeout=20)
        tok = ""
        if html:
            m = re.search(r'name="t"\s+value="([^"]+)"', html)
            if not m:
                m = re.search(r'value="([^"]+)"[^>]*name="t"', html)
            if m:
                tok = self._url(m.group(1))
        self._token = tok
        self._token_ts = now
        return tok

    def _parse_search(self, html):
        total = 0
        txt = re.sub(r"<[^>]+>", "", html or "")
        mt = re.search(r"找到\s*(\d+)\s*部", txt)
        if mt:
            try:
                total = int(mt.group(1))
            except Exception:
                total = 0
        items = []
        seen = set()
        for vid, block in re.findall(r'<a[^>]+href="/detail/(\d+)\.html"[^>]*class="search-result-item"[^>]*>(.*?)</a>', html or "", re.S):
            if vid in seen:
                continue
            seen.add(vid)
            name = ""
            m = re.search(r'<div class="title">(.*?)</div>', block, re.S)
            if m:
                name = self._clean(m.group(1))
            if not name:
                m = re.search(r'title="([^"]+)"', block)
                if m:
                    name = self._clean(m.group(1))
            if not name:
                continue
            remarks = ""
            mh = re.search(r'<div class="search-result-item-header">(.*?)</div>', block, re.S)
            if mh:
                remarks = self._clean(mh.group(1))
            items.append({"vod_id": vid, "vod_name": name, "vod_pic": self._pick_pic(block), "vod_remarks": remarks})
        return total, items

    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        empty = {"page": pg, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        if not kw:
            return empty
        token = self._search_token()
        html = ""
        total = 0
        items = []
        for attempt in range(2):
            if not token:
                break
            url = "%s/search?k=%s&t=%s" % (self.host, quote(kw, safe=""), quote(token, safe=""))
            if pg > 1:
                url += "&page=%d" % pg
            html = self._get(url, timeout=20)
            total, items = self._parse_search(html or "")
            if total > 0 or items:
                break
            if attempt == 0:
                token = self._search_token(force=True)
        if not total and not items:
            return empty
        pages = int(math.ceil(total / float(PAGE_SIZE))) if total > 0 else (pg + 1 if 'class="page-item-next"' in (html or "") else pg)
        if pages < 1:
            pages = 1
        if pg > pages:
            pages = pg
        if total <= 0:
            total = (pg - 1) * PAGE_SIZE + len(items)
        return {"page": pg, "pagecount": pages, "limit": PAGE_SIZE, "total": total, "list": items}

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
        m = re.search(r"(\d+)-(\d+)-(\d+)", rid)
        if not m:
            return {"parse": 1, "url": "", "header": hdr}
        path = "%s-%s-%s" % (m.group(1), m.group(2), m.group(3))
        html = self._get("%s/play/%s.html?x=%d" % (self.host, path, int(time.time() * 1000)), timeout=25)
        src = ""
        if html:
            ms = re.search(r'src\s*:\s*["\'](https?://[^"\']+)["\']', html)
            if ms:
                src = self._url(ms.group(1))
            else:
                ms = re.search(r'src\s*:\s*["\'](/[^"\']+)["\']', html)
                if ms:
                    src = self.host + ms.group(1)
        if not src:
            return {"parse": 1, "url": "", "header": hdr}
        ok = self._probe_media(src)
        return {"parse": 0, "url": ok or src, "header": hdr}
