import base64
import hashlib
import hmac
import json
import math
import re
import time
from urllib.parse import quote, unquote, urlencode

import requests

from base.spider import Spider

RELEASE = "https://4kvm.site/"
FALLBACK_HOSTS = [
    "https://www.4kvms.net",
    "https://www.4kvms.com",
    "https://www.4kvm.tv",
    "https://www.4kvm.me",
]
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
XOR_KEY = b"nbmovie2024secretkey"

CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "3", "type_name": "动漫"},
    {"type_id": "4", "type_name": "综艺"},
]

SORT_OPTIONS = [
    {"v": "update_time|desc", "n": "最新上映"},
    {"v": "hits|desc", "n": "最受欢迎"},
    {"v": "score|desc", "n": "评分最高"},
]

TYPE_OPTIONS = [
    {"v": "1", "n": "剧情"}, {"v": "2", "n": "悬疑"}, {"v": "3", "n": "恐怖"},
    {"v": "4", "n": "惊悚"}, {"v": "5", "n": "喜剧"}, {"v": "6", "n": "爱情"},
    {"v": "9", "n": "犯罪"}, {"v": "10", "n": "动作"}, {"v": "11", "n": "动画"},
    {"v": "12", "n": "奇幻"}, {"v": "13", "n": "音乐"}, {"v": "14", "n": "科幻"},
    {"v": "15", "n": "历史"}, {"v": "16", "n": "战争"}, {"v": "18", "n": "冒险"},
    {"v": "19", "n": "家庭"}, {"v": "20", "n": "纪录"}, {"v": "26", "n": "真人秀"},
    {"v": "27", "n": "古装"}, {"v": "28", "n": "传记"}, {"v": "30", "n": "运动"},
    {"v": "31", "n": "武侠"}, {"v": "32", "n": "歌舞"}, {"v": "33", "n": "纪录片"},
    {"v": "34", "n": "灾难"}, {"v": "35", "n": "短片"},
]

YEAR_OPTIONS = [
    {"v": "1", "n": "2026"}, {"v": "3", "n": "2025"}, {"v": "4", "n": "2024"},
    {"v": "13", "n": "2022"}, {"v": "2", "n": "2021"}, {"v": "6", "n": "2020"},
    {"v": "8", "n": "2019"}, {"v": "9", "n": "2018"}, {"v": "12", "n": "2017"},
    {"v": "11", "n": "2016"},
]

AREA_OPTIONS = [
    {"v": "52", "n": "中国大陆"}, {"v": "7", "n": "中国"}, {"v": "14", "n": "中国香港"},
    {"v": "21", "n": "中国台湾"}, {"v": "11", "n": "日本"}, {"v": "12", "n": "韩国"},
    {"v": "5", "n": "美国"}, {"v": "30", "n": "英国"}, {"v": "6", "n": "法国"},
    {"v": "33", "n": "泰国"},
]


class Spider(Spider):
    _host = ""
    _hosts = []
    _meta_cache = {}
    _home_cache = None

    def getName(self):
        return "4k影视"

    def init(self, extend=""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
        self.headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        try:
            requests.packages.urllib3.disable_warnings()
        except Exception:
            pass
        if not Spider._host:
            self._resolve_hosts()

    def _clean(self, s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
        return re.sub(r"\s+", " ", s).strip()

    def _resolve_hosts(self):
        candidates = []
        try:
            r = self.session.get(RELEASE, headers=self.headers, timeout=15, verify=False)
            if r.status_code == 200:
                for u in re.findall(r'data-url=["\']([^"\']+)', r.text):
                    u = u.strip().rstrip("/")
                    if u.startswith("http") and u not in candidates:
                        candidates.append(u)
        except Exception:
            pass
        for u in FALLBACK_HOSTS:
            if u not in candidates:
                candidates.append(u)
        for host in candidates:
            try:
                r = self.session.get(host + "/filter?classify=1&page=1", headers=self.headers, timeout=18, verify=False)
                text = r.text or ""
                if r.status_code == 200 and len(text) > 50000 and "movie-card" in text and "4k影视" in text:
                    Spider._host = host
                    Spider._hosts = [host] + [x for x in candidates if x != host]
                    return
            except Exception:
                continue
        Spider._host = FALLBACK_HOSTS[0]
        Spider._hosts = list(FALLBACK_HOSTS)

    def _all_hosts(self):
        return list(dict.fromkeys([Spider._host] + Spider._hosts))

    def _fetch(self, path, referer=""):
        if path.startswith("http://") or path.startswith("https://"):
            targets = [path]
        else:
            p = path if path.startswith("/") else "/" + path
            targets = [h + p for h in self._all_hosts()]
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        for target in targets:
            try:
                r = self.session.get(target, headers=headers, timeout=20, verify=False)
                text = r.text or ""
                if r.status_code == 200 and text.count("data-url=") >= 5 and "movie-card" not in text:
                    continue
                r.encoding = r.apparent_encoding or "utf-8"
                return r
            except Exception:
                continue
        return None

    def _card(self, block, href):
        secret = unquote(href.rsplit("/", 1)[-1]).strip()
        if not secret:
            return None
        img = re.search(r'<img[^>]+?(?:data-src|src)="([^"]+)"[^>]*?alt="([^"]*)"', block, re.S)
        if img:
            pic = img.group(1).replace("&amp;", "&")
            name = self._clean(img.group(2))
        else:
            pic = ""
            name = ""
        if not name:
            h = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
            name = self._clean(h.group(1)) if h else ""
        if not name:
            return None
        badge = re.search(r'<span class="absolute[^"]*"[^>]*>(.*?)</span>', block, re.S)
        remark = self._clean(badge.group(1))[:60] if badge else ""
        return {
            "vod_id": secret,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remark,
        }

    def _cards(self, html, limit=0):
        seen = set()
        out = []
        for m in re.finditer(r'<a href="(/play/[^"]+)"[^>]*>(.*?)</a>', html or "", re.S):
            block = m.group(2)
            if len(block) > 30000:
                continue
            v = self._card(block, m.group(1))
            if not v or v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            out.append(v)
            if limit and len(out) >= limit:
                break
        return out

    def _home_rows(self):
        if Spider._home_cache is None:
            r = self._fetch("/")
            Spider._home_cache = self._cards(r.text, 60) if r is not None else []
        return Spider._home_cache

    def homeContent(self, filter):
        filters = {}
        base_filters = [
            {"key": "sort", "name": "排序", "value": SORT_OPTIONS},
            {"key": "types", "name": "类型", "value": TYPE_OPTIONS},
            {"key": "years", "name": "年份", "value": YEAR_OPTIONS},
            {"key": "areas", "name": "地区", "value": AREA_OPTIONS},
        ]
        for c in CLASSES:
            filters[c["type_id"]] = base_filters
        return {"class": CLASSES, "list": self._home_rows()[:36], "filters": filters}

    def homeVideoContent(self):
        return {"list": self._home_rows()[:40]}

    def _extend_dict(self, extend):
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                return {}
        return extend if isinstance(extend, dict) else {}

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        if tid not in ("1", "2", "3", "4"):
            tid = "1"
        pg = int(pg) if str(pg).isdigit() else 1
        ext = self._extend_dict(extend)
        params = {"classify": tid, "page": pg}
        sort = str(ext.get("sort") or "")
        if sort and "|" in sort:
            field, order = sort.split("|", 1)
            if field in ("update_time", "hits", "score"):
                params["sort_by"] = field
                params["order"] = order if order in ("asc", "desc") else "desc"
        for key in ("types", "years", "areas", "tags"):
            val = str(ext.get(key) or "").strip()
            if val.isdigit():
                params[key] = val
        r = self._fetch("/filter?" + urlencode(params))
        html = r.text if r is not None else ""
        rows = self._cards(html)
        info = re.search(r"第\s*(\d+)\s*页\s*/\s*共\s*(\d+)\s*页，共\s*(\d+)\s*个结果", html)
        if info:
            pagecount = int(info.group(2))
            total = int(info.group(3))
        else:
            total = len(rows)
            pagecount = max(1, int(math.ceil(total / 30.0))) if total else 1
        return {
            "page": pg,
            "pagecount": max(1, pagecount),
            "limit": len(rows) or 30,
            "total": total,
            "list": rows,
        }

    def searchContent(self, key, quick, pg):
        return self._search(key, pg)

    def _search(self, key, pg=1):
        pg = int(pg) if str(pg).isdigit() else 1
        r = self._fetch("/search?" + urlencode({"q": key, "page": pg}))
        html = r.text if r is not None else ""
        rows = self._cards(html)
        m = re.search(r"找到\s*<span[^>]*>(\d+)</span>\s*个结果", html)
        if not m:
            m = re.search(r"找到\s*(\d+)\s*个结果", html)
        total = int(m.group(1)) if m else len(rows)
        pages = [int(x) for x in re.findall(r'href="\?page=(\d+)"', html)]
        pagecount = max(pages) if pages else (max(1, int(math.ceil(total / 30.0))) if total else 1)
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": len(rows) or 20,
            "total": total,
            "list": rows,
        }

    def _encode_pid(self, dataid, secret, name, line):
        raw = json.dumps([str(dataid), str(secret), str(name), str(line)], ensure_ascii=False, separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode("utf-8")).decode().rstrip("=")

    def _decode_pid(self, pid):
        raw = str(pid)
        pad = "=" * (-len(raw) % 4)
        arr = json.loads(base64.urlsafe_b64decode((raw + pad).encode("utf-8")))
        return arr[0], arr[1], arr[2], arr[3]

    def _store_meta(self, secret, html):
        st = re.search(r'<meta id="nb-st" content="(\d+)"', html or "")
        ul = re.search(r"userlink:'([^']*)'", html or "")
        Spider._meta_cache[str(secret)] = {
            "st": int(st.group(1)) if st else int(time.time() * 1000),
            "fetched": int(time.time() * 1000),
            "userlink": ul.group(1) if ul else "0",
            "referer": (Spider._host or "") + "/play/" + quote(str(secret), safe="") ,
        }

    def _meta(self, secret):
        key = str(secret)
        if key in Spider._meta_cache:
            return Spider._meta_cache[key]
        r = self._fetch("/play/" + quote(key, safe=""))
        if r is None:
            return {}
        self._store_meta(key, r.text)
        return Spider._meta_cache.get(key, {})

    def detailContent(self, ids):
        secret = str(ids[0]) if isinstance(ids, list) and ids else str(ids or "")
        r = self._fetch("/play/" + quote(secret, safe=""))
        if r is None or not r.text:
            return {"list": []}
        html = r.text
        self._store_meta(secret, html)
        title = re.search(r'<h1 class="text-xl font-bold text-white">([^<]+)</h1>', html)
        og_title = re.search(r'<meta property="og:title" content="([^"]*)"', html)
        name = self._clean(title.group(1)) if title else (self._clean(og_title.group(1)) if og_title else secret)
        og_pic = re.search(r'<meta property="og:image" content="([^"]*)"', html)
        pic = og_pic.group(1).replace("&amp;", "&") if og_pic else ""
        desc = re.search(r'<meta name="description" content="([^"]*)"', html)
        keywords = re.search(r'<meta name="keywords" content="([^"]*)"', html)
        kws = self._clean(keywords.group(1)).replace(",", ",") if keywords else ""
        year = ""
        y = re.search(r"<span[^>]*>(19\d{2}|20\d{2})</span>", html)
        if y:
            year = y.group(1)
        eps = re.findall(r'data-line="(\d+)"\s+data-episode="(\d+)"\s+dataid="(\d+)"', html)
        lines = re.findall(r"lineName:\s*'([^']+)'", html)
        grouped = {}
        order = []
        for line, ep, dataid in eps:
            line = str(int(line)) if line.isdigit() else str(line)
            if line not in grouped:
                grouped[line] = []
                order.append(line)
            label = lines[int(line) - 1] if line.isdigit() and 0 < int(line) <= len(lines) else "线路" + line
            ep_name = "正片" if len(eps) == 1 else "第" + str(int(ep)) + "集"
            grouped[line].append((label, ep_name + "$" + self._encode_pid(dataid, secret, ep_name, line)))
        if not grouped:
            grouped["1"] = [("默认线路", "正片$" + self._encode_pid("", secret, "正片", "1"))]
            order = ["1"]
        play_from = []
        play_url = []
        for line in order:
            items = grouped[line]
            play_from.append(items[0][0])
            play_url.append("#".join(x[1] for x in items))
        vod = {
            "vod_id": secret,
            "vod_name": name,
            "vod_pic": pic,
            "vod_class": kws,
            "vod_year": year,
            "vod_content": self._clean(desc.group(1)) if desc else "",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def _signed_path(self, dataid, secret, quality, userlink, ts):
        ts = str(int(ts))
        sig = hmac.new(secret.encode("utf-8"), (str(dataid) + ":" + ts + ":" + secret).encode("utf-8"), hashlib.sha256).hexdigest()[:32]
        if not userlink or str(userlink)[0] == "0":
            k = "0"
        else:
            buf = str(userlink).encode("utf-8")
            enc = bytes(c ^ XOR_KEY[i % len(XOR_KEY)] for i, c in enumerate(buf))
            k = base64.b64encode(enc).decode("ascii")
        return "/video/play?" + urlencode({
            "p": dataid, "v": secret, "q": quality, "s": sig, "t": ts, "k": k,
        })

    def _verify_media(self, url, referer):
        try:
            r = self.session.get(url, headers={"User-Agent": UA, "Referer": referer}, timeout=15, verify=False, stream=True)
            head = r.raw.read(512, decode_content=True) or b""
            status = r.status_code
            r.close()
            if status != 200:
                return False, ""
            text = head[:256].decode("utf-8", "ignore")
            if "#EXTM3U" in text:
                return True, "application/x-mpegURL"
            if b"ftyp" in head[:32]:
                return True, "video/mp4"
            return False, ""
        except Exception:
            return False, ""

    def playerContent(self, flag, id, vipFlags):
        try:
            dataid, secret, _, _line = self._decode_pid(id)
        except Exception:
            return {"parse": 0, "url": "", "header": {}}
        meta = self._meta(secret)
        if not meta:
            return {"parse": 0, "url": "", "header": {}}
        now = int(time.time() * 1000)
        ts = int(meta["st"]) + max(0, now - int(meta["fetched"]))
        referer = meta.get("referer") or ((Spider._host or "") + "/play/" + quote(secret, safe=""))
        for quality in ("1080", "720", "480", "1"):
            path = self._signed_path(dataid, secret, quality, meta.get("userlink", "0"), ts)
            r = self._fetch(path, referer=referer)
            if r is None:
                continue
            try:
                data = r.json()
            except Exception:
                continue
            if int(data.get("code") or 0) != 200 or not isinstance(data.get("data"), dict):
                continue
            items = data["data"].get("quality_urls") or []
            ranked = []
            for item in items:
                if not isinstance(item, dict) or item.get("locked") or item.get("isvip"):
                    continue
                url = str(item.get("url") or "")
                if not url.startswith(("http://", "https://")):
                    continue
                score = 0
                label = str(item.get("title", "")) + str(item.get("description", ""))
                if "1080" in label:
                    score += 4
                if "720" in label:
                    score += 3
                if "480" in label:
                    score += 2
                score += int(item.get("bitrate") or 0) // 100000
                ranked.append((score, url))
            for _, url in sorted(ranked, key=lambda x: x[0], reverse=True):
                ok, mime = self._verify_media(url, referer)
                if not ok:
                    continue
                return {
                    "parse": 0,
                    "url": url,
                    "header": {"User-Agent": UA, "Referer": referer},
                    "contentType": mime,
                }
        return {"parse": 0, "url": "", "header": {}}
