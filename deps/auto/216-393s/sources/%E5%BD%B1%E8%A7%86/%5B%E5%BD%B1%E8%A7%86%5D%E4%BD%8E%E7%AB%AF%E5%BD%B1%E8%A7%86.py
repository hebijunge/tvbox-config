# -*- coding: utf-8 -*-
import sys
import re
import json
import time
import threading
import requests
from urllib.parse import quote, urljoin
from requests.adapters import HTTPAdapter

sys.path.append('..')
from base.spider import Spider


# ═══════════════════════════════════════════════════════════
#  缓存工具（模块级，加锁保证线程安全）
# ═══════════════════════════════════════════════════════════

_CACHE_LOCK = threading.Lock()

def _cache_get(d, key, ttl):
    v = d.get(key)
    if v and (time.time() - v[0]) < ttl:
        return v[1]
    return None

def _cache_put(d, key, val, limit=300):
    with _CACHE_LOCK:
        if len(d) >= limit:
            now = time.time()
            for k in list(d.keys()):
                if now - d[k][0] > 1800:
                    d.pop(k, None)
            if len(d) >= limit:
                d.clear()
        d[key] = (time.time(), val)


class Spider(Spider):
    def init(self, extend=""):
        self.host = "https://www.ddys24.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 11; SAMSUNG SM-G973U) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/87.0.4280.141 Mobile Safari/537.36",
            "Referer": self.host + "/",
            "Origin": self.host,
            "Accept-Encoding": "identity",
            "Connection": "keep-alive",
        }
        if not hasattr(self, "_session"):
            self._session = requests.Session()
            adapter = HTTPAdapter(pool_connections=16, pool_maxsize=32, max_retries=0)
            self._session.mount("http://", adapter)
            self._session.mount("https://", adapter)
            self._session.headers.update(self.headers)
        if not hasattr(self, "_cache_list"):
            self._cache_list = {}
            self._cache_detail = {}
            self._cache_play = {}

    def getName(self):
        return "低端影视"

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|avi|mkv|mov|ts)(\?|$)', url or "", re.I))

    def manualVideoCheck(self):
        return False

    # ══════════════════════════════════════════════════════
    #  首页 / 分类
    # ══════════════════════════════════════════════════════

    def homeContent(self, filter):
        return {
            "class": [
                {"type_id": "1", "type_name": "电影"},
                {"type_id": "2", "type_name": "电视剧"},
                {"type_id": "3", "type_name": "综艺"},
                {"type_id": "4", "type_name": "动漫"},
                {"type_id": "42", "type_name": "豆瓣Top250"}
            ]
        }

    def homeVideoContent(self):
        return {"list": self._parse_list_cached(self.host + "/")}

    def categoryContent(self, tid, pg, filter, extend):
        url = (self.host + "/ddvodtype/" + str(tid) + ".html"
               if str(pg) == "1"
               else self.host + "/ddvodtype/" + str(tid) + "-" + str(pg) + ".html")
        items = self._parse_list_cached(url)
        if not items and str(pg) != "1":
            items = self._parse_list_cached(
                self.host + "/ddvodshow/" + str(tid) + "--------" + str(pg) + "---.html")
        return {"page": int(pg), "pagecount": 999, "limit": 24, "total": 999999, "list": items}

    def _parse_list_cached(self, url):
        cached = _cache_get(self._cache_list, url, 300)
        if cached is not None:
            return cached
        html = self.get(url)
        items = self.parseList(html)
        _cache_put(self._cache_list, url, items, limit=100)
        return items

    # ══════════════════════════════════════════════════════
    #  详情（解析 + 首集后台预取直链）
    # ══════════════════════════════════════════════════════

    def detailContent(self, ids):
        vid = ids[0]
        key = str(vid)
        cached = _cache_get(self._cache_detail, key, 600)
        if cached:
            return {"list": [cached]}

        url = vid if str(vid).startswith("http") else self.host + "/ddvoddetail/" + str(vid) + ".html"
        html = self.get(url)

        name = (self.clean(self.match(html, r'<h1[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h1>')
                          or self.match(html, r'<title>《?([^《》_]+?)》?')))
        pic = (self.fix(self.match(html, r'<img[^>]+data-original=["\']([^"\']+)')
                        or self.match(html, r'<a[^>]+class=["\'][^"\']*v-thumb[^"\']*["\'][^>]+data-original=["\']([^"\']+)')))
        remarks = self.clean(self.match(html, r'<span class=["\']pic-text[^"\']*["\'][^>]*>(.*?)</span>'))
        desc = self.clean(
            self.match(html, r'<span class=["\']detail-content["\'][^>]*>(.*?)</span>')
            or self.match(html, r'<span class=["\']detail-sketch["\'][^>]*>(.*?)</span>')
            or self.match(html, r'<meta name=["\']description["\'] content=["\']([^"\']+)'))
        actor = self.clean(self.match(html, r'主演：</span>([\s\S]*?)</p>'))
        director = self.clean(self.match(html, r'导演：</span>([\s\S]*?)</p>'))
        area = self.clean(self.match(html, r'地区：</span>([\s\S]*?)<span'))
        year = self.clean(self.match(html, r'年份：</span>([\s\S]*?)</p>'))

        play_from, play_url = [], []
        blocks = re.findall(r'<div class="stui-pannel-ddy1102-cbox b playlist mb">([\s\S]*?)</div>\s*</div>\s*</div>', html)
        if not blocks:
            blocks = re.findall(r'<ul class="stui-content_ddy1102-cplaylist clearfix">([\s\S]*?)</ul>', html)
        if not blocks:
            cand = re.findall(r'<ul[^>]*>([\s\S]*?)</ul>', html)
            blocks = [c for c in cand if '/ddvodplay/' in c]
        if not blocks:
            cand = re.findall(r'<div[^>]+class="[^"]*playlist[^"]*"[^>]*>([\s\S]*?)</div>', html)
            blocks = [c for c in cand if '/ddvodplay/' in c]

        seen_eps = set()
        for i, block in enumerate(blocks):
            eps = []
            for m in re.finditer(r'<a[^>]+href=["\']([^"\']*?/ddvodplay/[^"\']+)["\'][^>]*>([\s\S]*?)</a>', block):
                u = self.fix(m.group(1)); t = self.clean(m.group(2)) or "播放"
                if u and u not in seen_eps:
                    seen_eps.add(u); eps.append(t + "$" + u)
            if eps:
                line = (self.clean(self.match(block, r'<h3[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h3>')) or "线路" + str(i + 1))
                play_from.append(line); play_url.append("#".join(eps))

        if not play_url:
            eps = []
            for m in re.finditer(r'<a[^>]+href=["\']([^"\']*?/ddvodplay/' + str(vid) + r'-[^"\']+)["\'][^>]*>([\s\S]*?)</a>', html):
                u = self.fix(m.group(1)); t = self.clean(m.group(2)) or "播放"
                if u and u not in seen_eps:
                    seen_eps.add(u); eps.append(t + "$" + u)
            if eps:
                play_from.append("线路W"); play_url.append("#".join(eps))

        if not play_url:
            u = self.fix(self.match(html, r'href=["\']([^"\']*?/ddvodplay/' + str(vid) + r'-1-1\.html)["\']'))
            if u:
                play_from.append("线路W"); play_url.append("播放$" + u)

        item = {
            "vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": remarks,
            "vod_year": year, "vod_area": area, "vod_actor": actor, "vod_director": director,
            "vod_content": desc,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url)
        }
        _cache_put(self._cache_detail, key, item)

        # ★ 关键：后台预取首集直链，让用户点击播放时秒开
        if play_url:
            first_parts = play_url[0].split("#")
            if first_parts:
                first_page = first_parts[0].split("$", 1)[-1]
                if first_page and str(first_page).startswith("http"):
                    self._prefetch_play(first_page)

        return {"list": [item]}

    def _prefetch_play(self, play_page):
        """后台线程预解析首集直链，写入播放缓存"""
        def _work():
            try:
                if _cache_get(self._cache_play, play_page, 60):
                    return
                html = self.get(play_page, timeout=5)
                direct = self._extract_play_url(html, play_page)
                if direct:
                    hdr = {
                        "User-Agent": self.headers["User-Agent"],
                        "Referer": play_page,
                        "Origin": self.host,
                    }
                    _cache_put(self._cache_play, play_page,
                               {"parse": 0, "url": direct, "header": hdr}, limit=800)
            except Exception:
                pass
        try:
            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    # ══════════════════════════════════════════════════════
    #  搜索
    # ══════════════════════════════════════════════════════

    def searchContent(self, key, quick, pg="1"):
        k = quote(key)
        urls = [
            self.host + "/ddvodsearch/" + k + "-------------.html",
            self.host + "/ddvodsearch/-------------.html?wd=" + k,
            self.host + "/index.php/vod/search.html?wd=" + k,
            self.host + "/vodsearch/" + k + "-------------.html",
            self.host + "/index.php/vod/search/wd/" + k + ".html",
        ]
        html = ""
        for u in urls:
            html = self.get(u, timeout=6)
            if "ddvoddetail" in html or "voddetail" in html:
                break
        return {"list": self.parseList(html), "page": int(pg)}

    # ══════════════════════════════════════════════════════
    #  播放（缓存命中秒开 / 未命中同步兜底）
    # ══════════════════════════════════════════════════════

    def playerContent(self, flag, id, vipFlags):
        hdr = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": id if str(id).startswith("http") else self.host + "/",
            "Origin": self.host,
        }
        # 1) 缓存命中秒返回
        cached = _cache_get(self._cache_play, id, 3600)   # 1200→3600
        if cached:
            return cached
        # 2) 直链
        if self.isVideoFormat(str(id)):
            r = {"parse": 0, "url": id, "header": hdr}
            _cache_put(self._cache_play, id, r)
            return r
        # 3) 同步解析（超时 6→5）
        if str(id).startswith("http") and "play" in str(id):
            html = self.get(id, timeout=5)
            u = self._extract_play_url(html, id)
            if u:
                r = {"parse": 0, "url": u, "header": hdr}
                _cache_put(self._cache_play, id, r)
                return r
        # 4) 兜底嗅探
        return {"parse": 1, "url": id, "header": hdr}

    def _extract_play_url(self, html, base_url):
        if not html:
            return ""
        for pat in (r'player_aaaa\s*=\s*(\{[\s\S]*?\})\s*[;<]',
                    r'var\s+player_aaaa\s*=\s*(\{[\s\S]*?\})',
                    r'player_data\s*=\s*(\{[\s\S]*?\})\s*[;<]'):
            m = re.search(pat, html)
            if m:
                try:
                    j = json.loads(m.group(1).replace("'", '"'))
                    u = j.get("url", "") or ""
                    if u:
                        if u.startswith("//"): u = "https:" + u
                        elif not u.startswith("http"): u = urljoin(base_url, u)
                        if re.search(r'\.(m3u8|mp4|flv|mkv)(\?|$)', u, re.I):
                            return u
                except Exception:
                    pass
        m = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', html)
        if m:
            u = self.fix(m.group(1))
            if re.search(r'\.(m3u8|mp4)', u, re.I):
                return u
        for pat in (r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*',
                    r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*'):
            m = re.search(pat, html, re.I)
            if m:
                return m.group(0).replace('\\/', '/')
        m = re.search(r'"url"\s*:\s*"([^"]+?\.(?:m3u8|mp4)[^"]*)"', html, re.I)
        if m:
            u = m.group(1).replace('\\/', '/')
            if u.startswith('//'): u = 'https:' + u
            elif not u.startswith('http'): u = urljoin(base_url, u)
            return u
        return ""

    def localProxy(self, param):
        return [404, "text/plain", "", ""]

    def destroy(self):
        try:
            if hasattr(self, "_session"):
                self._session.close()
        except Exception:
            pass
        return "destroy"

    # ══════════════════════════════════════════════════════
    #  HTTP（Session 复用 + 去掉 chardet 加速）
    # ══════════════════════════════════════════════════════

    def get(self, url, timeout=8):
        try:
            r = self._session.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code >= 400:
                return ""
            ct = (r.headers.get("Content-Type") or "").lower()
            m = re.search(r'charset=([\w-]+)', ct)
            if m:
                r.encoding = m.group(1)
            else:
                r.encoding = "utf-8"
                if r.text.count("\ufffd") > 10:
                    r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            return ""

    # ══════════════════════════════════════════════════════
    #  HTML 工具（保持不变）
    # ══════════════════════════════════════════════════════

    def match(self, text, rule):
        m = re.search(rule, text or "", re.S)
        return m.group(1) if m else ""

    def clean(self, text):
        return (re.sub(r"\s+", " ", re.sub(r"<.*?>", "", text or ""))
                .replace("&nbsp;", " ").replace("&amp;", "&").strip())

    def fix(self, url):
        if not url: return ""
        if url.startswith("//"): return "https:" + url
        if url.startswith("/"): return self.host + url
        return url

    def parseList(self, html):
        # …保持原实现不变…
        res = []
        seen = set()
        for m in re.finditer(
                r'<a[^>]+class=["\'][^"\']*stui-vodlist_ddy1102-cthumb[^"\']*["\'][^>]+href=["\']([^"\']*?/ddvoddetail/(\d+)\.html)["\'][^>]*title=["\']([^"\']+)["\'][^>]*(?:data-original=["\']([^"\']+)["\'])?[\s\S]*?</a>',
                html or "", re.S):
            vid = m.group(2)
            if vid in seen: continue
            seen.add(vid)
            block = m.group(0)
            pic = (m.group(4)
                   or self.match(block, r'data-original=["\']([^"\']+)')
                   or self.match(block, r'src=["\']([^"\']+\.(?:jpg|jpeg|png|webp|gif)[^"\']*)'))
            remarks = self.clean(self.match(block, r'<span class=["\']pic-text[^"\']*["\'][^>]*>(.*?)</span>'))
            name = self.clean(m.group(3))
            if name:
                res.append({"vod_id": vid, "vod_name": name,
                            "vod_pic": self.fix(pic), "vod_remarks": remarks})
        if not res:
            for m in re.finditer(
                    r'href=["\']([^"\']*?/ddvoddetail/(\d+)\.html)["\'][^>]*title=["\']([^"\']+)["\'][\s\S]{0,500}?(?:data-original|src)=["\']([^"\']+)["\']',
                    html or "", re.S):
                vid = m.group(2)
                if vid in seen: continue
                seen.add(vid)
                res.append({"vod_id": vid, "vod_name": self.clean(m.group(3)),
                            "vod_pic": self.fix(m.group(4)), "vod_remarks": ""})
        if not res:
            for m in re.finditer(
                    r'href=["\']([^"\']*?/ddvoddetail/(\d+)\.html)["\'][^>]*>([\s\S]{0,120}?)</a>',
                    html or "", re.S):
                vid = m.group(2)
                if vid in seen: continue
                name = self.clean(m.group(3))
                if not name: continue
                seen.add(vid)
                res.append({"vod_id": vid, "vod_name": name, "vod_pic": "", "vod_remarks": ""})
        return res