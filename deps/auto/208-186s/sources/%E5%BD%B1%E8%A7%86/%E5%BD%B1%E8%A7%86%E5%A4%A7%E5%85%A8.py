#!/usr/bin/python
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin, urlparse, urlunparse

import requests
from base.spider import Spider

UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
SRC_NAMES = {
    "ffzy": "稳定路线",
    "subo": "非凡资源",
    "hongniu": "红牛资源",
    "taiyi": "弹幕解析",
    "ziying": "自营超清",
}
SRC_ORDER = ("ffzy", "subo", "hongniu", "taiyi", "ziying")
DIRECT_SRCS = ("ffzy", "subo", "hongniu")
LINE_LABELS = {
    "qq": "腾讯",
    "youku": "优酷",
    "qiyi": "爱奇艺",
    "mgtv": "芒果",
    "bilibili": "哔哩",
    "xigua": "稳定路线",
    "xiguam3u8": "稳定路线",
    "feifan": "非凡资源",
    "ffm3u8": "非凡资源",
    "hnyun": "红牛资源",
    "hnm3u8": "红牛资源",
}
GROUPS = (
    ("movie", "电影", (("动作片", "6"), ("喜剧片", "7"), ("爱情片", "8"), ("科幻片", "9"), ("恐怖片", "10"), ("剧情片", "11"), ("战争片", "12"), ("记录片", "20"), ("动画片", "37"), ("伦理片", "34"))),
    ("tv", "剧集", (("国产剧", "13"), ("香港剧", "14"), ("韩国剧", "15"), ("欧美剧", "16"), ("台湾剧", "21"), ("日本剧", "22"), ("海外剧", "23"), ("泰国剧", "24"))),
    ("variety", "综艺", (("大陆综艺", "25"), ("港台综艺", "26"), ("日韩综艺", "27"), ("欧美综艺", "28"))),
    ("anime", "动漫", (("国产动漫", "29"), ("日韩动漫", "30"), ("欧美动漫", "31"), ("港台动漫", "32"), ("海外动漫", "33"))),
    ("short", "短剧", (("短剧", "36"), ("女恋总裁", "38"), ("都市脑洞", "39"), ("闪婚离婚", "40"), ("现代言情", "41"), ("反转爽文", "42"), ("古装仙侠", "43"), ("重生民国", "44"), ("穿越年代", "45"))),
    ("sport", "体育", (("足球", "47"),)),
)
VER_RE = re.compile(r"^(?:电影版|剧场版|动画版|真人版|电视剧?版|tv版|特别版|完整版|未删减版?|加长版|导演剪辑版|国语版|粤语版|中字版|高清版|正片|全集)$", re.I)


class Spider(Spider):
    def getName(self):
        return "影视大全"

    def init(self, extend=""):
        self.host = "https://yingshidaquan.top"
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
            "Referer": self.host + "/search.php",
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

    def _api(self, params, ttl, timeout, force=False):
        key = json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
        now = time.time()
        hit = self._cache.get(key)
        if not force and hit and now - hit[0] < ttl:
            return hit[1]
        try:
            r = self.session.get(self.host + "/api_proxy.php", params=params or {}, headers=self.headers, timeout=timeout, verify=False)
            d = r.json()
            if isinstance(d, (dict, list)) and not (isinstance(d, dict) and d.get("error")):
                if len(self._cache) > 300:
                    self._cache.clear()
                self._cache[key] = (now, d)
                return d
        except Exception:
            pass
        return hit[1] if (hit and not force) else {}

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

    def _page(self, items, pg, pc, total):
        if pc < 1:
            pc = 1
        return {"page": pg, "pagecount": pc, "limit": len(items) or 20, "total": total, "list": items}

    def _pic(self, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            u = "https:" + u
        if "doubanio.com" in u:
            if u.startswith("http://"):
                u = "https://" + u[7:]
            return self.host + "/tw_img.php?url=" + quote(u, safe="")
        if u.startswith("http://"):
            u = "https://" + u[7:]
        return self._fix(u)

    def _clean(self, t):
        s = html.unescape(str(t or ""))
        s = re.sub(r"<[^>]+>", " ", s)
        s = s.replace("\xa0", " ").replace("\u3000", " ")
        s = re.sub(r"[ \t\r\f\v]+", " ", s)
        s = re.sub(r"\n\s*\n+", "\n", s)
        return s.strip().strip('"').strip()

    def _items(self, rows, source_key=""):
        out = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            vid = str(row.get("vod_id") or "").strip()
            name = str(row.get("vod_name") or "").strip()
            if not vid or not name:
                continue
            sk = str(row.get("_source_key") or source_key or "").strip()
            if not sk:
                continue
            remarks = str(row.get("vod_remarks") or "").strip()
            srcname = str(row.get("_source") or SRC_NAMES.get(sk, sk)).strip()
            if srcname:
                remarks = (remarks + " · " + srcname) if remarks else srcname
            out.append({
                "vod_id": "src:%s:%s" % (sk, vid),
                "vod_name": name,
                "vod_pic": self._pic(row.get("vod_pic")),
                "vod_remarks": remarks,
                "vod_year": str(row.get("vod_year") or "").strip(),
            })
        return out

    def homeContent(self, filter):
        classes = [{"type_id": "latest", "type_name": "最新"}]
        filters = {}
        for gid, gname, leaves in GROUPS:
            classes.append({"type_id": gid, "type_name": gname})
            filters[gid] = [
                {"key": "type", "name": "类型", "value": [{"n": n, "v": v} for n, v in leaves]},
            ]
        return {"class": classes, "list": [], "filters": filters}

    def homeVideoContent(self):
        d = self._api({"do": "list", "page": "1"}, 180, 30)
        rows = d.get("list") if isinstance(d, dict) else []
        if not rows:
            time.sleep(0.5)
            d = self._api({"do": "list", "page": "1"}, 180, 30, True)
            rows = d.get("list") if isinstance(d, dict) else []
        return {"list": self._items(rows, "ffzy")}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        ext = self._extend(extend)
        api_tid = ""
        if tid not in ("", "latest"):
            group = None
            for gid, gname, leaves in GROUPS:
                if gid == tid:
                    group = leaves
                    break
            if group is None:
                return self._page([], pg, 1, 0)
            want = str(ext.get("type") or ext.get("tid") or "").strip()
            valid = set(v for n, v in group)
            api_tid = want if want in valid else group[0][1]
        params = {"do": "list", "page": str(pg)}
        if api_tid:
            params["tid"] = api_tid
        d = self._api(params, 180, 30)
        rows = d.get("list") if isinstance(d, dict) else []
        if not rows and pg == 1:
            time.sleep(0.5)
            d = self._api(params, 180, 30, True)
            rows = d.get("list") if isinstance(d, dict) else []
        items = self._items(rows, "ffzy")
        pc = int(d.get("pagecount") or 0) if isinstance(d, dict) else 0
        total = int(d.get("total") or 0) if isinstance(d, dict) else 0
        return self._page(items, pg, pc, total)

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

    def _ntext(self, t):
        t = html.unescape(str(t or "")).lower()
        return re.sub(r"[\s\u3000·•・:：\-—/|（(）)【】\[\]《》\"'“”‘’,，.。!！?？]+", "", t)

    def _match(self, name, cyear, ctype1, title, year, type1):
        a, b = self._ntext(name), self._ntext(title)
        if not a or not b:
            return False
        if type1 not in (None, "", 0) and ctype1 not in (None, "", 0) and str(type1) != str(ctype1):
            return False
        if cyear and year:
            try:
                if abs(int(str(cyear)[:4]) - int(str(year)[:4])) > 1:
                    return False
            except Exception:
                pass
        if a == b:
            return True
        if a.startswith(b):
            suf = a[len(b):]
            return bool(re.match(r"^(?:19|20)\d{2}$", suf) or VER_RE.match(suf))
        if b.startswith(a):
            suf = b[len(a):]
            return bool(re.match(r"^(?:19|20)\d{2}$", suf) or VER_RE.match(suf))
        return False

    def _split_lines(self, froms, urls, src):
        base = SRC_NAMES.get(src, src or "线路")
        direct, page = [], []
        pairs = list(zip(str(froms or "").split("$$$"), str(urls or "").split("$$$")))
        for code, raw in pairs:
            eps = []
            for part in str(raw or "").split("#"):
                part = part.strip()
                if not part:
                    continue
                if "$" in part:
                    nm, link = part.split("$", 1)
                else:
                    nm, link = str(len(eps) + 1), part
                link = self._fix(link.strip())
                if not link:
                    continue
                nm = nm.strip().replace("$", " ").replace("#", " ") or str(len(eps) + 1)
                eps.append("%s$%s" % (nm, link))
            if not eps:
                continue
            first = eps[0].split("$", 1)[1]
            code = str(code or "").strip()
            label = LINE_LABELS.get(code, code)
            target = direct if self._is_media(first) else page
            target.append((label, eps))
        out_d, out_p = [], []
        multi_d = len(direct) > 1
        for label, eps in direct:
            nm = (base + "·" + label) if (multi_d and label and label != base) else base
            out_d.append((nm, "#".join(eps)))
        multi_p = len(page) > 1
        for label, eps in page:
            nm = (base + "·" + label) if (multi_p and label) else base
            out_p.append((nm, "#".join(eps)))
        return out_d, out_p

    def _detail(self, src, sid):
        d = self._api({"do": "detail", "id": str(sid), "source": str(src)}, 600, 15)
        if not isinstance(d, dict) or not d.get("vod_id"):
            return None
        name = str(d.get("vod_name") or "").strip()
        if not name or name.lower() == "404 not found":
            return None
        return d

    def _find(self, src, wd):
        d = self._api({"do": "find", "source": str(src), "wd": str(wd)}, 600, 12)
        if isinstance(d, dict) and d.get("ok") and isinstance(d.get("detail"), dict) and d["detail"].get("vod_id"):
            det = d["detail"]
            nm = str(det.get("vod_name") or "").strip()
            if nm and nm.lower() != "404 not found":
                return det
        return None

    def _detail_src(self, vid):
        parts = vid.split(":", 2)
        if len(parts) < 3:
            return None
        src, sid = parts[1], parts[2]
        d = self._detail(src, sid)
        if not d:
            return None
        direct, page = self._split_lines(d.get("vod_play_from"), d.get("vod_play_url"), src)
        title = str(d.get("vod_name") or "").strip()
        year = str(d.get("vod_year") or "").strip()
        type1 = d.get("type_id_1")
        others = [s for s in DIRECT_SRCS if s != src]
        if title and others:
            try:
                with ThreadPoolExecutor(max_workers=len(others)) as ex:
                    results = list(ex.map(lambda s: self._find(s, title), others))
            except Exception:
                results = []
            for s, cand in zip(others, results):
                if not cand:
                    continue
                if not self._match(cand.get("vod_name"), cand.get("vod_year"), cand.get("type_id_1"), title, year, type1):
                    continue
                cd, cp = self._split_lines(cand.get("vod_play_from"), cand.get("vod_play_url"), s)
                direct.extend(cd)
        lines = direct or page
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": self._pic(d.get("vod_pic")),
            "vod_year": year,
            "vod_area": str(d.get("vod_area") or "").strip(),
            "vod_lang": str(d.get("vod_lang") or "").strip(),
            "vod_remarks": str(d.get("vod_remarks") or "").strip(),
            "vod_actor": str(d.get("vod_actor") or "").strip(),
            "vod_director": str(d.get("vod_director") or "").strip(),
            "vod_content": self._clean(d.get("vod_content") or d.get("vod_blurb") or ""),
            "vod_play_from": "$$$".join(n for n, _ in lines),
            "vod_play_url": "$$$".join(u for _, u in lines),
        }

    def detailContent(self, ids):
        ids = ids if isinstance(ids, list) else [ids]
        out = []
        for raw in ids:
            vid = str(raw or "").strip()
            item = None
            if vid.startswith("src:"):
                try:
                    item = self._detail_src(vid)
                except Exception:
                    item = None
            if item:
                out.append(item)
        return {"list": out}

    def _search_src(self, src, wd, pg):
        params = {"do": "search", "wd": wd, "page": str(pg), "source": src}
        d = self._api(params, 180, 25)
        if not isinstance(d, dict) or "sources" not in d:
            d = self._api(params, 180, 25, True)
        if not isinstance(d, dict):
            return [], 0, 0
        rows = [r for r in (d.get("list") or []) if isinstance(r, dict) and r.get("vod_id") and r.get("vod_name") and str(r.get("_source_key")) == src]
        return rows, int(d.get("total") or 0), int(d.get("pagecount") or 0)

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not key:
            return self._page([], pg, 1, 0)
        srcs = list(SRC_ORDER)
        try:
            with ThreadPoolExecutor(max_workers=len(srcs)) as ex:
                first = list(ex.map(lambda s: self._search_src(s, key, 1), srcs))
        except Exception:
            first = [([], 0, 0) for _ in srcs]
        total = sum(x[1] for x in first)
        pc = max([x[2] for x in first] or [0])
        if total <= 0:
            return self._page([], pg, 1, 0)
        rows = []
        if pg == 1:
            for rs, t, p in first:
                rows.extend(rs)
        else:
            more = [s for s, (rs, t, p) in zip(srcs, first) if p >= pg]
            if more:
                try:
                    with ThreadPoolExecutor(max_workers=len(more)) as ex:
                        extra = list(ex.map(lambda s: self._search_src(s, key, pg), more))
                except Exception:
                    extra = [([], 0, 0) for _ in more]
                for rs, t, p in extra:
                    rows.extend(rs)
        seen = set()
        clean = []
        for r in rows:
            k = (str(r.get("_source_key")), str(r.get("vod_id")))
            if k in seen:
                continue
            seen.add(k)
            clean.append(r)
        order = dict((k, i) for i, k in enumerate(SRC_ORDER))
        clean.sort(key=lambda r: order.get(str(r.get("_source_key")), 99))
        items = self._items(clean)
        return self._page(items, pg, pc, total)

    def playerContent(self, flag, id, vipFlags):
        url = self._fix(id)
        if not url:
            return {"parse": 1, "url": "", "header": json.dumps(self.headers)}
        if self._is_media(url):
            probe = self._probe_media(url)
            return {"parse": 0, "url": probe or url, "header": json.dumps(self.headers)}
        return {"parse": 1, "url": url, "header": json.dumps(self.headers)}
