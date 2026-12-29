import base64
import hashlib
import json
import math
import random
import re
import time
from urllib.parse import quote, urlparse

import requests

from base.spider import Spider

HOSTS = ["https://www.kankanji.pro", "https://www.kankanji.vip"]
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
SHIELD_CHARS = "PXhw7UT1B0a9kQDKZsjIASmOezxYG4CHo5Jyfg2b8FLpEvRr3WtVnlqMidu6cN"

CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
]

SORT_OPTIONS = [
    {"v": "time", "n": "时间排序"},
    {"v": "hits", "n": "人气排序"},
    {"v": "score", "n": "评分排序"},
]

AREA_OPTIONS = [
    {"v": "", "n": "全部"},
    {"v": "中国大陆", "n": "中国大陆"},
    {"v": "中国香港", "n": "中国香港"},
    {"v": "中国台湾", "n": "中国台湾"},
    {"v": "美国", "n": "美国"},
    {"v": "日本", "n": "日本"},
    {"v": "韩国", "n": "韩国"},
    {"v": "英国", "n": "英国"},
    {"v": "法国", "n": "法国"},
    {"v": "德国", "n": "德国"},
    {"v": "泰国", "n": "泰国"},
    {"v": "印度", "n": "印度"},
    {"v": "意大利", "n": "意大利"},
    {"v": "西班牙", "n": "西班牙"},
    {"v": "加拿大", "n": "加拿大"},
    {"v": "澳大利亚", "n": "澳大利亚"},
    {"v": "俄罗斯", "n": "俄罗斯"},
]

LANG_OPTIONS = [
    {"v": "", "n": "全部"},
    {"v": "英语", "n": "英语"},
    {"v": "粤语", "n": "粤语"},
    {"v": "韩语", "n": "韩语"},
    {"v": "日语", "n": "日语"},
    {"v": "法语", "n": "法语"},
    {"v": "德语", "n": "德语"},
]

GENRE_OPTIONS = [
    {"v": "", "n": "全部"},
    {"v": "喜剧", "n": "喜剧"},
    {"v": "爱情", "n": "爱情"},
    {"v": "恐怖", "n": "恐怖"},
    {"v": "动作", "n": "动作"},
    {"v": "科幻", "n": "科幻"},
    {"v": "剧情", "n": "剧情"},
    {"v": "战争", "n": "战争"},
    {"v": "警匪", "n": "警匪"},
    {"v": "犯罪", "n": "犯罪"},
    {"v": "动画", "n": "动画"},
    {"v": "奇幻", "n": "奇幻"},
    {"v": "武侠", "n": "武侠"},
    {"v": "冒险", "n": "冒险"},
    {"v": "枪战", "n": "枪战"},
    {"v": "悬疑", "n": "悬疑"},
    {"v": "惊悚", "n": "惊悚"},
    {"v": "经典", "n": "经典"},
    {"v": "青春", "n": "青春"},
    {"v": "文艺", "n": "文艺"},
    {"v": "微电影", "n": "微电影"},
    {"v": "古装", "n": "古装"},
    {"v": "历史", "n": "历史"},
    {"v": "运动", "n": "运动"},
    {"v": "农村", "n": "农村"},
    {"v": "儿童", "n": "儿童"},
]

YEAR_OPTIONS = [{"v": "", "n": "全部"}] + [{"v": str(y), "n": str(y)} for y in range(2026, 2009, -1)]

LETTER_OPTIONS = [{"v": "", "n": "全部"}] + [{"v": c, "n": c} for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]


class Spider(Spider):
    _host = ""
    _hosts = []
    _home_cache = None

    def getName(self):
        return "看看记"

    def init(self, extend=""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
        self.headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        try:
            requests.packages.urllib3.disable_warnings()
        except Exception:
            pass
        if not Spider._host:
            self._resolve_host()

    def _clean(self, s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
        return re.sub(r"\s+", " ", s).strip()

    def _is_shield(self, html):
        h = html or ""
        return "robot.php" in h and ("人机验证" in h or "encrypt(window.location.href)" in h)

    def _shield_enc(self, s):
        out = []
        for ch in s:
            i = SHIELD_CHARS.find(ch)
            code = SHIELD_CHARS[(i + 3) % 62] if i >= 0 else ch
            out.append(SHIELD_CHARS[random.randrange(62)] + code + SHIELD_CHARS[random.randrange(62)])
        return base64.b64encode("".join(out).encode("latin-1")).decode("ascii")

    def _solve_shield(self, host, page_url, html):
        m = re.search(r'token\s*=\s*encrypt\("([^"]+)"\)', html or "")
        if not m:
            return False
        try:
            body = "value=" + self._shield_enc(page_url) + "&token=" + self._shield_enc(m.group(1))
            self.session.post(
                host + "/robot.php",
                data=body.encode("latin-1"),
                headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded", "Referer": page_url},
                timeout=(8, 15),
                verify=False,
            )
            return True
        except Exception:
            return False

    def _raw_get(self, url, host, referer=""):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        try:
            r = self.session.get(url, headers=headers, timeout=(8, 20), verify=False)
        except Exception:
            return None
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = "utf-8"
        text = r.text or ""
        if self._is_shield(text):
            if self._solve_shield(host, url, text):
                time.sleep(0.3)
                try:
                    r = self.session.get(url, headers=headers, timeout=(8, 20), verify=False)
                except Exception:
                    return None
                if not r.encoding or r.encoding.lower() == "iso-8859-1":
                    r.encoding = "utf-8"
                if self._is_shield(r.text or ""):
                    return None
        return r

    def _all_hosts(self):
        hosts = [x for x in [Spider._host] + list(Spider._hosts) if x]
        return list(dict.fromkeys(hosts))

    def _resolve_host(self):
        for host in HOSTS:
            try:
                r = self._raw_get(host + "/", host)
                if r is None:
                    continue
                t = r.text or ""
                if r.status_code == 200 and ("看看记" in t or "module-poster-item" in t or "module-card-item" in t):
                    Spider._host = host
                    Spider._hosts = [host] + [x for x in HOSTS if x != host]
                    return
            except Exception:
                continue
        Spider._host = HOSTS[0]
        Spider._hosts = list(HOSTS)

    def _fetch(self, path, referer=""):
        if path.startswith("http://") or path.startswith("https://"):
            u = urlparse(path)
            return self._raw_get(path, u.scheme + "://" + u.netloc, referer)
        if not Spider._host:
            self._resolve_host()
        for host in self._all_hosts():
            r = self._raw_get(host + path, host, referer)
            if r is not None and r.status_code == 200 and len(r.text or "") > 200:
                return r
        return None

    def _poster_cards(self, html, limit=0):
        seen = set()
        out = []
        for m in re.finditer(r'<a href="/video/(\d+)\.html"[^>]*class="module-poster-item[^"]*"[^>]*>(.*?)</a>', html or "", re.S):
            vid = m.group(1)
            block = m.group(2)
            if len(block) > 6000 or vid in seen:
                continue
            name = ""
            t = re.search(r'module-poster-item-title[^>]*>(.*?)</div>', block, re.S)
            if t:
                name = self._clean(t.group(1))
            if not name:
                t = re.search(r'<img[^>]+alt="([^"]*)"', block)
                if t:
                    name = self._clean(t.group(1))
            if not name:
                continue
            pic = ""
            p = re.search(r'data-original="([^"]+)"', block)
            if p:
                pic = p.group(1).replace("&amp;", "&")
            note = ""
            n = re.search(r'module-item-note[^>]*>(.*?)</div>', block, re.S)
            if n:
                note = self._clean(n.group(1))[:40]
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": note})
            if limit and len(out) >= limit:
                break
        return out

    def _search_cards(self, html):
        out = []
        seen = set()
        src = html or ""
        marks = [m.start() for m in re.finditer(r'<div class="module-card-item module-item">', src)]
        for idx, pos in enumerate(marks):
            end = marks[idx + 1] if idx + 1 < len(marks) else len(src)
            block = src[pos:end][:8000]
            h = re.search(r'href="/video/(\d+)\.html"', block)
            if not h:
                continue
            vid = h.group(1)
            if vid in seen:
                continue
            name = ""
            t = re.search(r'module-card-item-title[^>]*>(.*?)</div>', block, re.S)
            if t:
                name = self._clean(t.group(1))
            if not name:
                t = re.search(r'<strong>(.*?)</strong>', block, re.S)
                if t:
                    name = self._clean(t.group(1))
            if not name:
                continue
            pic = ""
            p = re.search(r'data-original="([^"]+)"', block)
            if p:
                pic = p.group(1).replace("&amp;", "&")
            note = ""
            n = re.search(r'module-item-note[^>]*>(.*?)</div>', block, re.S)
            if n:
                note = self._clean(n.group(1))[:40]
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": note})
        return out

    def _home_rows(self):
        if Spider._home_cache is None:
            r = self._fetch("/")
            html = r.text if r is not None else ""
            rows = self._poster_cards(html)
            if not rows:
                rows = self._search_cards(html)
            uniq = []
            seen = set()
            for x in rows:
                if x["vod_id"] in seen:
                    continue
                seen.add(x["vod_id"])
                uniq.append(x)
            Spider._home_cache = uniq
        return Spider._home_cache

    def _filters(self):
        base = [
            {"key": "sort", "name": "排序", "value": SORT_OPTIONS},
            {"key": "genre", "name": "类型", "value": GENRE_OPTIONS},
            {"key": "area", "name": "地区", "value": AREA_OPTIONS},
            {"key": "lang", "name": "语言", "value": LANG_OPTIONS},
            {"key": "year", "name": "年份", "value": YEAR_OPTIONS},
            {"key": "letter", "name": "字母", "value": LETTER_OPTIONS},
        ]
        return {c["type_id"]: base for c in CLASSES}

    def homeContent(self, filter):
        return {"class": CLASSES, "list": self._home_rows()[:36], "filters": self._filters()}

    def homeVideoContent(self):
        return {"list": self._home_rows()[:40]}

    def _extend_dict(self, extend):
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                return {}
        return extend if isinstance(extend, dict) else {}

    def _show_pages(self, html, tid):
        pages = []
        for href in re.findall(r'href="(/show/[^"]+\.html)"[^>]*class="page-link', html or ""):
            core = href.rsplit("/", 1)[-1]
            if core.endswith(".html"):
                core = core[:-5]
            parts = core.split("-")
            if len(parts) > 8 and parts[8].isdigit():
                pages.append(int(parts[8]))
        return max(pages) if pages else 0

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        if tid not in ("1", "2", "3", "4"):
            tid = "1"
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        ext = self._extend_dict(extend)
        slots = [""] * 12
        slots[0] = tid
        slots[1] = str(ext.get("area") or "").strip()
        slots[2] = str(ext.get("sort") or "").strip()
        slots[3] = str(ext.get("genre") or "").strip()
        slots[4] = str(ext.get("lang") or "").strip()
        slots[5] = str(ext.get("letter") or "").strip()
        slots[8] = str(pg)
        slots[11] = str(ext.get("year") or "").strip()
        path = "/show/" + "-".join(slots) + ".html"
        r = self._fetch(path)
        html = r.text if r is not None else ""
        rows = self._poster_cards(html)
        last = self._show_pages(html, tid)
        pagecount = last if last else 1
        limit = len(rows) or 20
        total = pagecount * limit if pagecount > 1 else len(rows)
        return {
            "page": pg,
            "pagecount": max(1, pagecount),
            "limit": limit,
            "total": total,
            "list": rows,
        }

    def searchContent(self, key, quick, pg):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        kw = quote(str(key or ""), safe="")
        path = "/search/" + kw + "----------" + str(pg) + "---.html"
        r = self._fetch(path)
        html = r.text if r is not None else ""
        rows = self._search_cards(html)
        total = len(rows)
        m = re.search(r"mac_total'\)\.html\('(\d+)'\)", html)
        if m:
            total = int(m.group(1))
        pages = []
        for href in re.findall(r'href="(/search/[^"]+\.html)"[^>]*class="page-link', html):
            pm = re.search(r"-{10}(\d+)-{3}\.html$", href)
            if pm:
                pages.append(int(pm.group(1)))
        if pages:
            pagecount = max(pages)
        elif total > 0:
            pagecount = max(1, int(math.ceil(total / 16.0)))
        else:
            pagecount = max(1, 1 if rows else 1)
        return {
            "page": pg,
            "pagecount": max(1, pagecount),
            "limit": len(rows) or 16,
            "total": total,
            "list": rows,
        }

    def _info_items(self, html):
        out = {}
        i = (html or "").find('class="module-info-items"')
        if i < 0:
            return out
        block = html[i:i + 24000]
        parts = re.split(r'<div class="module-info-item(?:\s+[^"]*)?">', block)[1:]
        for part in parts:
            tm = re.search(r'module-info-item-title[^>]*>(.*?)</span>', part, re.S)
            if not tm:
                continue
            label = self._clean(tm.group(1)).rstrip("：:").strip()
            text = self._clean(part)
            if text.startswith(label):
                text = text[len(label):].lstrip("：: ").strip()
            text = text.rstrip("/").strip()
            if label and label not in out:
                out[label] = text[:400]
        return out

    def detailContent(self, ids):
        vid = str(ids[0]).strip() if isinstance(ids, list) and ids else str(ids or "").strip()
        if not vid or not re.fullmatch(r"\d+", vid):
            return {"list": []}
        r = self._fetch("/video/" + vid + ".html")
        if r is None or not r.text:
            return {"list": []}
        html = r.text
        name = ""
        m = re.search(r'<div class="module-info-heading">\s*<h1[^>]*>(.*?)</h1>', html, re.S)
        if m:
            name = self._clean(m.group(1))
        if not name:
            m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
            if m:
                name = self._clean(m.group(1))
        if not name:
            name = vid
        pic = ""
        m = re.search(r'<div class="module-info-poster">.*?<img[^>]+data-original="([^"]+)"', html, re.S)
        if m:
            pic = m.group(1).replace("&amp;", "&")
        desc = ""
        m = re.search(r'<div class="module-info-introduction-content">(.*?)</div>', html, re.S)
        if m:
            desc = self._clean(m.group(1))
        year = ""
        area = ""
        classes = []
        m = re.search(r'<div class="module-info-tag">(.*?)<div class="module-mobile-play">', html, re.S)
        if m:
            tags = [self._clean(x) for x in re.findall(r"<a[^>]*>(.*?)</a>", m.group(1), re.S)]
            tags = [x for x in tags if x]
            if tags and re.fullmatch(r"(19|20)\d{2}", tags[0]):
                year = tags[0]
                tags = tags[1:]
            if tags:
                area = tags[0]
                tags = tags[1:]
            classes = tags
        items = self._info_items(html)
        director = items.get("导演", "")
        actor = items.get("主演", "")
        tabs = re.findall(r'<div class="module-tab-item[^"]*"[^>]*data-dropdown-value="([^"]+)"[^>]*>(.*?)</div>', html, re.S)
        line_names = []
        for val, inner in tabs:
            nm = re.search(r"<span[^>]*>(.*?)</span>", inner, re.S)
            label = self._clean(nm.group(1)) if nm else ""
            line_names.append(label or val)
        groups = {}
        for m in re.finditer(r'<a[^>]*href="/play/' + vid + r'-(\d+)-(\d+)\.html"[^>]*>(.*?)</a>', html, re.S):
            sid = int(m.group(1))
            eid = int(m.group(2))
            inner = m.group(3)
            nm = re.search(r"<span[^>]*>(.*?)</span>", inner, re.S)
            ep = self._clean(nm.group(1)) if nm else "第%d集" % eid
            if not ep:
                ep = "第%d集" % eid
            groups.setdefault(sid, {})[eid] = ep
        if not groups:
            return {"list": []}
        sids = sorted(groups.keys())
        play_from = []
        play_url = []
        for sid in sids:
            if 1 <= sid <= len(line_names):
                label = line_names[sid - 1]
            else:
                label = "线路%d" % sid
            eps = ["%s$%s-%d-%d" % (groups[sid][eid], vid, sid, eid) for eid in sorted(groups[sid].keys())]
            play_from.append(label)
            play_url.append("#".join(eps))
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_class": ",".join(classes),
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": desc,
            "vod_remarks": "",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def _decode2(self, s):
        raw = base64.b64decode(s).decode("latin-1")
        out = []
        for i in range(1, len(raw), 3):
            ch = raw[i]
            idx = SHIELD_CHARS.find(ch)
            out.append(SHIELD_CHARS[(idx + 59) % 62] if idx >= 0 else ch)
        return "".join(out)

    def _decode1(self, s):
        raw = base64.b64decode(s)
        key = hashlib.md5(b"test").hexdigest().encode("ascii")
        x = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
        t = base64.b64decode(x).decode("latin-1")
        parts = t.split("/")
        arr_a = json.loads(base64.b64decode(parts[0]).decode("utf-8"))
        arr_b = json.loads(base64.b64decode(parts[1]).decode("utf-8"))
        body = base64.b64decode("/".join(parts[2:])).decode("latin-1")
        out = []
        for ch in body:
            if ch.isalpha() and ch in arr_b:
                out.append(arr_a[arr_b.index(ch)])
            else:
                out.append(ch)
        return "".join(out)

    def _validate_media(self, url, referer):
        try:
            r = self.session.get(
                url,
                headers={"User-Agent": UA, "Referer": referer},
                timeout=(8, 15),
                verify=False,
                stream=True,
            )
            head = r.raw.read(512, decode_content=True) or b""
            status = r.status_code
            r.close()
            if status not in (200, 206):
                return ""
            text = head[:256].decode("utf-8", "ignore")
            if "#EXTM3U" in text:
                return "application/x-mpegURL"
            if b"ftyp" in head[:64]:
                return "video/mp4"
        except Exception:
            pass
        return ""

    def playerContent(self, flag, id, vipFlags):
        rawid = str(id or "").strip()
        if not re.fullmatch(r"\d+-\d+-\d+", rawid):
            return {"parse": 0, "url": "", "header": {}}
        r = self._fetch("/play/" + rawid + ".html")
        if r is None or not r.text:
            return {"parse": 0, "url": "", "header": {}}
        html = r.text
        m = re.search(r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if not m:
            return {"parse": 0, "url": "", "header": {}}
        try:
            pdata = json.loads(m.group(1))
        except Exception:
            return {"parse": 0, "url": "", "header": {}}
        purl = str(pdata.get("url") or "")
        if not purl:
            return {"parse": 0, "url": "", "header": {}}
        host = Spider._host or HOSTS[0]
        ref = host + "/kkjplay/index.php?vid=" + quote(purl, safe="")
        try:
            rr = self.session.post(
                host + "/kkjplay/api.php",
                data={"vid": purl},
                headers={"User-Agent": UA, "Referer": ref, "X-Requested-With": "XMLHttpRequest"},
                timeout=(8, 25),
                verify=False,
            )
            obj = rr.json()
        except Exception:
            return {"parse": 0, "url": "", "header": {}}
        if int(obj.get("code") or 0) != 200:
            return {"parse": 0, "url": "", "header": {}}
        d = obj.get("data") or {}
        enc = str(d.get("url") or "")
        if not enc:
            return {"parse": 0, "url": "", "header": {}}
        try:
            if str(d.get("urlmode") or "2") == "1":
                media = self._decode1(enc)
            else:
                media = self._decode2(enc)
        except Exception:
            return {"parse": 0, "url": "", "header": {}}
        if not media.startswith("http"):
            return {"parse": 0, "url": "", "header": {}}
        mime = self._validate_media(media, host + "/")
        if not mime:
            mime = "video/mp4" if str(d.get("type") or "") == "mp4" else "application/x-mpegURL"
        return {
            "parse": 0,
            "url": media,
            "header": {"User-Agent": UA, "Referer": host + "/"},
            "contentType": mime,
        }
