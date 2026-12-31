# -*- coding: utf-8 -*-
"""
@header({
  searchable: 1,
  filterable: 1,
  quickSearch: 1,
  title: '蜗牛I4K',
  lang: 'hipy'
})
"""
"""
蜗牛 I 4K（wn4k.com） - 催壳可用源
- 栏目完整：电影、连续剧、综艺、动漫，含分页与筛选
- 详情页与原站一致：海报、评分、标签、导演/主演/备注/更新时间、简介、网盘资源、相关推荐
- 相关推荐跳转接通：列表A -> 详情B -> 相关推荐C，返回到B再返回到A（rel:ID 模式）
- 尽量优先播放 4K 线路：4K/2160P/蓝光原盘资源优先排前
- 自动更换域名：域名池发生故障时自动切换可用域名
- 网盘资源：在站点配置的 ext 中填 cookie（或 user_name/user_pwd）即可解锁原站真实网盘链接；
  网盘分享地址不是媒体直链，playerContent 内按片名解析出可播 m3u8（4K/高码率优先）
"""
import hashlib
import html as htmllib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def init(self, extend=''):
            pass

try:
    import requests
except Exception:
    requests = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass


class Spider(BaseSpider):
    def getName(self):
        return "蜗牛I4K"

    def init(self, extend=""):
        self.domains = [
            "https://www.wn4k.com",
            "https://wn4k.com",
            "http://www.wn4k.com",
            "http://wn4k.com",
        ]
        self.site = self.domains[0]
        self.ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.timeout = 8
        self.cookie = ""
        self.user_name = ""
        self.user_pwd = ""
        self.pan_apis = ["https://so.252035.xyz", "https://pansou.app"]
        self.pan_api = self.pan_apis[0]
        self._pan_cache = {}
        self._ctx = ssl._create_unverified_context()
        self._session = requests.Session() if requests else None
        if self._session is not None:
            self._session.verify = False
        self._login_done = False
        self._classes_cache = []
        self._name_cache = {}
        self._play_cache = {}
        # 可播 m3u8 直链解析源（网盘分享链接不能直接喂给播放器）
        self.kk_hosts = [
            "https://www.kkys02.com",
            "https://www.kkys01.com",
            "https://www.kkys03.com",
            "https://www.kkys07.com",
        ]
        self.kk_host = self.kk_hosts[0]
        self.kk_ua = (
            "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        )
        self._kk_session = requests.Session() if requests else None
        if self._kk_session is not None:
            self._kk_session.verify = False
            self._kk_session.headers.update({
                "User-Agent": self.kk_ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            })
        self._kk_cookie = ""
        self._load_extend(extend)

    def _load_extend(self, extend):
        cfg = None
        if isinstance(extend, dict):
            cfg = extend
        elif isinstance(extend, str):
            s = extend.strip()
            if s.startswith("http://") or s.startswith("https://"):
                self._set_site(s)
                return
            try:
                cfg = json.loads(s)
            except Exception:
                cfg = None
        if not isinstance(cfg, dict):
            return
        domains = cfg.get("domains") or cfg.get("hosts") or cfg.get("site")
        if isinstance(domains, str):
            domains = [x.strip() for x in re.split(r"[,|\s]+", domains) if x.strip()]
        if isinstance(domains, list):
            ds = [str(d or "").strip().rstrip("/") for d in domains]
            ds = [d for d in ds if d.startswith("http://") or d.startswith("https://")]
            if ds:
                self.domains = ds + [x for x in self.domains if x not in ds]
                self.site = self.domains[0]
        host = cfg.get("host")
        if isinstance(host, str) and host.startswith("http"):
            self._set_site(host)
        self.cookie = str(cfg.get("cookie") or cfg.get("Cookie") or "").strip()
        self.user_name = str(cfg.get("user_name") or cfg.get("username") or "").strip()
        self.user_pwd = str(cfg.get("user_pwd") or cfg.get("password") or "").strip()
        api = str(cfg.get("pan_api") or cfg.get("pan_apis") or "").strip()
        if api:
            apis = [x.strip().rstrip("/") for x in re.split(r"[,|\s]+", api)
                    if x.strip().startswith(("http://", "https://"))]
            if apis:
                self.pan_apis = apis
                self.pan_api = apis[0]

    def _set_site(self, url):
        u = str(url or "").strip().rstrip("/")
        if not u:
            return
        self.site = u
        if u not in self.domains:
            self.domains = [u] + self.domains

    # ---------------- 基础请求 ----------------
    def _txt(self, v):
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            return " ".join([self._txt(x) for x in v if self._txt(x)]).strip()
        return str(v).strip()

    def _clean(self, s):
        s = re.sub(r"<[^>]+>", " ", str(s or ""))
        for k, v in (("&nbsp;", " "), ("&amp;", "&"), ("&quot;", '"'),
                     ("&#39;", "'"), ("&lt;", "<"), ("&gt;", ">")):
            s = s.replace(k, v)
        return re.sub(r"\s+", " ", s).strip()

    def _abs(self, url):
        u = self._txt(url)
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http://") or u.startswith("https://"):
            return u
        return urllib.parse.urljoin(self.site + "/", u)

    def _headers(self, referer=None, with_cookie=True):
        h = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
            "Referer": referer or (self.site + "/"),
        }
        if with_cookie and self.cookie:
            h["Cookie"] = self.cookie
        return h

    def _http_get(self, url, headers=None, timeout=None):
        """返回 (状态码, 文本, Set-Cookie字符串)"""
        hdr = headers or self._headers()
        to = timeout or self.timeout
        if self._session is not None:
            try:
                r = self._session.get(url, headers=hdr, timeout=to, allow_redirects=True)
                if r.encoding is None or r.encoding.lower() == "iso-8859-1":
                    r.encoding = "utf-8"
                sc = "".join([k + "=" + v for k, v in r.cookies.items()])
                return r.status_code, r.text or "", sc
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=hdr)
            r = urllib.request.urlopen(req, timeout=to, context=self._ctx)
            raw = r.read()
            sc = r.headers.get("Set-Cookie", "") or ""
            return r.status, raw.decode("utf-8", errors="ignore"), sc
        except urllib.error.HTTPError as e:
            try:
                return e.code, e.read().decode("utf-8", errors="ignore"), ""
            except Exception:
                return e.code, "", ""
        except Exception:
            return 0, "", ""

    def _http_post(self, url, data, headers=None, timeout=None):
        hdr = headers or self._headers()
        to = timeout or self.timeout
        body = urllib.parse.urlencode(data).encode("utf-8")
        if self._session is not None:
            try:
                r = self._session.post(url, data=data, headers=hdr, timeout=to, allow_redirects=True)
                if r.encoding is None or r.encoding.lower() == "iso-8859-1":
                    r.encoding = "utf-8"
                sc = "; ".join([k + "=" + v for k, v in r.cookies.items()])
                return r.status_code, r.text or "", sc
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, data=body, headers=hdr)
            r = urllib.request.urlopen(req, timeout=to)
            sc = r.headers.get("Set-Cookie", "") or ""
            return r.status, r.read().decode("utf-8", errors="ignore"), sc
        except urllib.error.HTTPError as e:
            try:
                return e.code, e.read().decode("utf-8", errors="ignore"), ""
            except Exception:
                return e.code, "", ""
        except Exception:
            return 0, "", ""

    def _login(self, base):
        """使用 ext 中配置的账号换取会话 Cookie；不含账号时保持游客态"""
        if self.cookie or self._login_done or not (self.user_name and self.user_pwd):
            return
        self._login_done = True
        try:
            code, text, _ = self._http_post(
                base + "/user/login.html",
                {"user_name": self.user_name, "user_pwd": self.user_pwd},
                self._headers(base + "/user/login/", with_cookie=False),
            )
            if code != 200 or not text:
                return
            j = json.loads(text)
            if str(j.get("code")) != "1":
                return
            if self._session is not None:
                ck = "; ".join([k + "=" + v for k, v in self._session.cookies.items()])
                if ck:
                    self.cookie = ck
        except Exception:
            return

    def _fetch(self, path, referer=None):
        """按域名池自动切换请求，成功时把当前可用域名置顶"""
        if not path:
            return ""
        p = path if path.startswith("/") else "/" + path
        domains = [self.site] + [d for d in self.domains if d != self.site]
        for idx, base in enumerate(domains):
            base = base.rstrip("/")
            self._login(base)
            target = base + p
            code, text = 0, ""
            for _ in range(2 if idx == 0 else 1):
                code, text, _ = self._http_get(target, self._headers(referer or (base + "/")))
                if code == 200 and text:
                    break
            if code == 200 and text and ("pan-lock-box" in text or "video-card" in text
                                         or "detail-panel" in text or "maccms" in text
                                         or "section-title" in text):
                self._set_site(base)
                return text
        return ""

    # ---------------- 卡片/分类解析 ----------------
    def _parse_cards(self, html):
        videos = []
        seen = set()
        for m in re.finditer(
                r'<a[^>]+href="(/voddetail/(\d+)/?)"[^>]*class="video-card"[^>]*title="([^"]+)"(.*?)</a>',
                html or "", re.S):
            vid = m.group(2)
            if not vid or vid in seen:
                continue
            seen.add(vid)
            name = self._clean(m.group(3))
            body = m.group(4) or ""
            pic = ""
            mp = re.search(r'<img[^>]+src="([^"]+)"', body)
            if mp:
                pic = self._abs(mp.group(1))
            score = ""
            ms = re.search(r'class="video-score"[^>]*>([^<]*)<', body)
            if ms:
                score = self._clean(ms.group(1))
            remarks = ""
            me = re.search(r'class="video-episode"[^>]*>([^<]*)<', body)
            if me:
                remarks = self._clean(me.group(1))
            year = area = type_name = ""
            mm = re.search(r'class="video-meta"[^>]*>([^<]*)<', body)
            if mm:
                parts = [self._clean(x) for x in mm.group(1).split("·")]
                if len(parts) >= 1:
                    year = parts[0]
                if len(parts) >= 2:
                    area = parts[1]
                if len(parts) >= 3:
                    type_name = parts[2]
            if score and not remarks:
                remarks = score
            videos.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "type_name": type_name,
                "vod_year": year,
                "vod_area": area,
                "vod_remarks": remarks,
            })
        return videos

    def _parse_classes(self, html):
        classes = []
        seen = set()
        for m in re.finditer(r'href="/vodtype/(\d+)/"[^>]*class="nav-link[^"]*"[^>]*>([^<]+)<', html or ""):
            tid, name = m.group(1), self._clean(m.group(2))
            if tid in seen or not name:
                continue
            seen.add(tid)
            classes.append({"type_id": tid, "type_name": name})
        if not classes:
            for m in re.finditer(r'href="/vodtype/(\d+)/"[^>]*>([^<]+)<', html or ""):
                tid, name = m.group(1), self._clean(m.group(2))
                if tid in seen or not name or len(name) > 8:
                    continue
                seen.add(tid)
                classes.append({"type_id": tid, "type_name": name})
        if not classes:
            classes = [
                {"type_id": "1", "type_name": "电影"},
                {"type_id": "2", "type_name": "连续剧"},
                {"type_id": "3", "type_name": "综艺"},
                {"type_id": "4", "type_name": "动漫"},
            ]
        self._classes_cache = classes
        return classes

    def _filter_dict(self):
        return {
            "画质": [
                {"v": "", "n": "全部"},
                {"v": "4K", "n": "4K"},
                {"v": "蓝光原盘", "n": "蓝光原盘"},
                {"v": "1080P", "n": "1080P"},
            ],
            "排序": [
                {"v": "", "n": "默认"},
                {"v": "4kfirst", "n": "4K优先"},
            ],
        }

    # ---------------- 公开盘搜兜底 ----------------
    def _is_4k(self, text):
        t = str(text or "").lower()
        return bool(re.search(r"4k|2160p|uhd|蓝光原盘|bluray|remux", t))

    def _encode_pan_url(self, url, password=""):
        u = self._txt(url)
        pwd = self._txt(password)
        if not u:
            return ""
        if pwd and "pwd=" not in u.lower() and "password=" not in u.lower():
            sep = "&" if "?" in u else "?"
            u = u + sep + "pwd=" + urllib.parse.quote(pwd)
        return u

    # ---------------- 可播 m3u8 直链解析（4K / 高码率优先） ----------------
    def _kk_solve_pow(self, page):
        """复现 kkys 的 cdndefend 挑战：sha1(c + i)[8]==0xb0 且 [9]==0x0b"""
        m = re.search(r"'([0-9A-Fa-f]{40})'", page or "")
        if not m:
            return ""
        c = m.group(1)
        i = 0
        while i < 3000000:
            d = hashlib.sha1((c + str(i)).encode()).digest()
            if d[8] == 0xB0 and d[9] == 0x0B:
                return "cdndefend_js_cookie=" + c + str(i)
            i += 1
        return ""

    def _kk_switch_host(self, url):
        for h in self.kk_hosts:
            if url.startswith(h):
                nxt = self.kk_hosts[(self.kk_hosts.index(h) + 1) % len(self.kk_hosts)]
                self.kk_host = nxt
                return nxt + url[len(h):]
        return url

    def _kk_get(self, path, referer=None):
        url = path if path.startswith("http") else (self.kk_host + path)
        hdr = {"User-Agent": self.kk_ua, "Referer": referer or (self.kk_host + "/")}
        if self._kk_cookie:
            hdr["Cookie"] = self._kk_cookie
        for _ in range(len(self.kk_hosts) * 2):
            if self._kk_session is not None:
                try:
                    r = self._kk_session.get(url, headers=hdr, timeout=8, allow_redirects=True)
                    code, text = r.status_code, r.text or ""
                except Exception:
                    url = self._kk_switch_host(url)
                    hdr["Referer"] = self.kk_host + "/"
                    continue
            else:
                code, text, _ = self._http_get(url, hdr, timeout=8)
            if code == 850 or "cdndefend" in text[:800]:
                ck = self._kk_solve_pow(text)
                if ck:
                    self._kk_cookie = ck
                    hdr["Cookie"] = ck
                    continue
            if code == 200 and text:
                return text
            url = self._kk_switch_host(url)
            hdr["Referer"] = self.kk_host + "/"
        return ""

    def _kk_search(self, name):
        """按片名在可播源中检索精确/高相似条目，返回 [(vid, title, note)]"""
        form = self._kk_get("/search")
        token = ""
        m = re.search(r'name="t"\s+value="([^"]+)"', form or "")
        if m:
            token = htmllib.unescape(m.group(1))
        q = urllib.parse.quote(self._txt(name))
        t = urllib.parse.quote(token)
        page = self._kk_get("/search?k=%s&t=%s" % (q, t), referer=self.kk_host + "/search")
        pat = re.compile(
            r'<a[^>]*href="(/detail/(\d+)\.html)"[^>]*'
            r'class="(?:v-item|search-result-item)"[^>]*>([\s\S]*?)</a>', re.I)
        wm = re.compile(r"kekys|kkys|可可影视|𝕜|𝕪|𝕤")
        out = []
        seen = set()
        for mm in pat.finditer(page or ""):
            vid, block = mm.group(2), mm.group(3)
            if vid in seen:
                continue
            titles = [self._clean(x) for x in re.findall(
                r'class="(?:v-item-title|title)"[^>]*>([\s\S]*?)</div>', block)]
            titles = [x for x in titles if x and not wm.search(x)]
            if not titles:
                continue
            seen.add(vid)
            note = ""
            mb = re.search(r'class="(?:v-item-bottom|search-result-item-header)"[^>]*>([\s\S]*?)</div>', block)
            if mb:
                note = self._clean(re.sub(r"<[^>]+>", " ", mb.group(1)))
            out.append((vid, titles[0], note))
        return out

    def _kk_resolve(self, name, year=""):
        """按片名解析可播 m3u8 直链，4K / 1920 高码率线路优先"""
        name = self._clean(name)
        if not name:
            return None
        yr = self._txt(year)[:4]
        key = (name, yr)
        cached = self._play_cache.get(key)
        if cached is not None:
            return cached or None
        got = None
        try:
            hits = self._kk_search(name)
            base = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", name).lower()
            cand = []
            for vid, title, note in hits:
                t = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", title).lower()
                if base == t:
                    s = 100
                elif base and base in t:
                    s = 60 - len(t)
                else:
                    continue
                if yr and yr in title:
                    s += 10
                cand.append((s, vid, title))
            cand.sort(key=lambda x: -x[0])
            for _, vid, _ in cand[:2]:
                detail = self._kk_get("/detail/%s.html" % vid)
                if not detail:
                    continue
                sources = re.findall(r'<span class="source-item-label">([^<]+)</span>', detail)
                blocks = re.findall(r'<div class="episode-list"[^>]*>([\s\S]*?)</div>', detail)
                lines = []
                for idx, block in enumerate(blocks):
                    src = sources[idx].strip() if idx < len(sources) else ("线路%d" % (idx + 1))
                    eps = re.findall(r'<a href="(/play/[^"]+)"', block)
                    if not eps:
                        continue
                    u = eps[0] if eps[0].startswith("http") else (self.kk_host + eps[0])
                    score = 0
                    if self._is_4k(src):
                        score += 30
                    if re.search(r"秒播|高速|优选", src):
                        score += 18
                    if re.search(r"蓝光|高清|4K", src, re.I):
                        score += 8
                    if "/1920/" in u or "2160" in u or "4k" in u.lower():
                        score += 12
                    lines.append((score, src, u))
                lines.sort(key=lambda x: -x[0])
                # 部分标记 4K 的线路实际 src 为空，按分数依次试到有直链为止
                for _, src, play_url in lines[:10]:
                    page = self._kk_get(play_url, referer=self.kk_host + "/")
                    m = re.search(r'playSource\s*=\s*\{[\s\S]{0,600}?src\s*:\s*"([^"]+)"', page)
                    if not m:
                        m = re.search(r'"(https?://[^"]+\.(?:m3u8|mp4)[^"]*)"', page)
                    play = (m.group(1) if m else "").replace("\\/", "/")
                    if play.startswith("http") and re.search(r"\.(m3u8|mp4)(\?|$)", play, re.I):
                        got = {
                            "url": play,
                            "line": src,
                            "header": {
                                "User-Agent": self.kk_ua,
                                "Referer": self.kk_host + "/",
                            },
                        }
                        break
                if got:
                    break
        except Exception:
            pass
        self._play_cache[key] = got
        return got

    def _pan_xiaozi(self, name, year):
        """盘小子公开索引：响应快，作为 PanSou 限流时的首选/补充"""
        out = []
        try:
            u = "https://pan.xiaozi.cc/resource?q=" + urllib.parse.quote(name)
            code, text, _ = self._http_get(u, {"User-Agent": self.ua}, timeout=8)
            if code != 200 or not text:
                return out
            base_name = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", name).lower()
            pat = re.compile(
                r'title:"((?:[^"\\]|\\.)*)"[^}]{0,1500}?diskType:"([^"]*)"'
                r'[^}]{0,200}?url:"(https?://[^"]+)"'
            )
            for title, disk, url in pat.findall(text):
                t = self._clean(title.replace('\\"', '"'))
                t_norm = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", t).lower()
                if base_name and base_name not in t_norm:
                    continue
                score = 10 if self._is_4k(t) else 0
                if year and year in t:
                    score += 2
                note = (disk + " " + t).strip().replace("$", "＄").replace("#", "＃")
                out.append((score, note[:70], url))
        except Exception:
            pass
        return out

    def _pansearch(self, name, year=""):
        """未登录时按影片名查公开网盘分享，多源轮换，4K 优先；成功缓存30分钟，失败短缓存"""
        key = (self._txt(name), self._txt(year)[:4])
        now = time.time()
        cached = self._pan_cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
        result = []
        if not key[0]:
            self._pan_cache[key] = (now + 30, result)
            return result
        name, yr = key[0], key[1]
        base_name = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", name).lower()

        def collect(items, strict_year):
            scored = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                title = self._clean(item.get("title") or "")
                t_norm = re.sub(r"[\s\(\)（）\[\]【】·:：,，.!！?？\-_]+", "", title).lower()
                if base_name and base_name not in t_norm:
                    continue
                if strict_year and yr and yr not in title and re.search(r"(19|20)\d{2}", title):
                    continue
                for link in (item.get("links") or []):
                    if not isinstance(link, dict):
                        continue
                    u = self._encode_pan_url(link.get("url") or "", link.get("password") or "")
                    if not (u.startswith("http://") or u.startswith("https://")):
                        continue
                    note = self._clean(link.get("note") or title)
                    note = note.replace("$", "＄").replace("#", "＃")
                    if len(note) > 70:
                        note = note[:70]
                    score = 10 if self._is_4k(title + " " + note) else 0
                    if yr and yr in title:
                        score += 2
                    scored.append((score, note, u))
            scored.sort(key=lambda x: -x[0])
            out = []
            seen = set()
            for _, note, u in scored:
                if u in seen:
                    continue
                seen.add(u)
                out.append((note, u))
                if len(out) >= 12:
                    break
            return out

        def merge(extra):
            allp = [(1 if self._is_4k(n) else 0, n, u) for n, u in result]
            allp.extend(extra)
            allp.sort(key=lambda x: -x[0])
            seen, out = set(), []
            for _, n, u in allp:
                if u in seen:
                    continue
                seen.add(u)
                out.append((n, u))
                if len(out) >= 12:
                    break
            return out

        # 1) 先走响应快的盘小子
        result = merge(self._pan_xiaozi(name, yr))
        # 2) 结果不足或没有 4K 时再走 PanSou 主备实例
        if len(result) < 3 or not any(self._is_4k(n) for n, _ in result):
            apis = [self.pan_api] + [x for x in self.pan_apis if x != self.pan_api]
            for api in apis:
                api = api.rstrip("/")
                if not api:
                    continue
                try:
                    url = api + "/api/search?kw=" + urllib.parse.quote(name) + "&res=results"
                    hdr = {
                        "User-Agent": self.ua,
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Language": "zh-CN,zh;q=0.9",
                        "Referer": api + "/",
                    }
                    code, text, _ = self._http_get(url, hdr, timeout=5)
                    if code != 200 or not text.startswith("{"):
                        continue
                    data = json.loads(text).get("data") or {}
                    items = data.get("results") if isinstance(data, dict) else None
                    if not isinstance(items, list):
                        continue
                    got = collect(items, True) or collect(items, False)
                    if got:
                        result = merge([(1 if self._is_4k(n) else 0, n, u) for n, u in got])
                        self.pan_api = api
                        if len(result) >= 3 and any(self._is_4k(n) for n, _ in result):
                            break
                except Exception:
                    continue
        self._pan_cache[key] = (now + (1800 if result else 30), result)
        return result

    # ---------------- 详情与网盘解析 ----------------
    def _parse_pan_groups(self, html):
        """返回 [(组名, [(标题, 链接或空, 是否锁定)])]"""
        groups = []
        m = re.search(r'<h2>网盘资源</h2>(.*?)(?:<h2>相关推荐</h2>|</section>)', html or "", re.S)
        block = m.group(1) if m else ""
        if not block:
            return groups
        for gm in re.finditer(r'<div class="pan-group">(.*?)(?=<div class="pan-group">|$)', block, re.S):
            gb = gm.group(1)
            mg = re.search(r'class="pan-group-title"[^>]*>([^<]+)<', gb)
            gname = self._clean(mg.group(1)) if mg else "网盘资源"
            links = []
            for im in re.finditer(r'<div class="pan-link-item([^"]*)"(.*?)(?=<div class="pan-link-item|$)', gb, re.S):
                attrs, ib = im.group(1) or "", im.group(2) or ""
                locked = ("is-locked" in attrs) or ("已锁定" in ib) or ("登录后可见" in ib)
                mt = re.search(r'class="pan-link-title"[^>]*>([^<]+)<', ib)
                title = self._clean(mt.group(1)) if mt else ""
                cands = []
                for attr in ("data-pan-item", "data-copy"):
                    da = re.search(attr + r'="([^"]+)"', ib)
                    if da:
                        cands.append(self._clean(da.group(1)))
                ma = re.search(r'<a[^>]+class="pan-link-btn[^"]*"[^>]+href="([^"]+)"', ib)
                if ma:
                    cands.append(self._abs(ma.group(1)))
                for mm in re.finditer(r'class="pan-link-meta"[^>]*>([^<]*)<', ib):
                    cands.append(self._clean(mm.group(1)))
                url = ""
                for cand in cands:
                    cand = re.split(r"[\s\"'<>]+", cand or "", 1)[0].rstrip(".,;，。；")
                    if "******" in cand or not re.match(r"^https?://", cand):
                        continue
                    url = cand
                    break
                if title:
                    links.append((title, url, locked))
            if links:
                groups.append((gname, links))
        return groups

    def _parse_detail(self, vid, html):
        vid = self._txt(vid)
        name = ""
        m = re.search(r'<h1[^>]*class="[^"]*premium-title[^"]*"[^>]*>(.*?)</h1>', html or "", re.S)
        if m:
            name = self._clean(m.group(1))
        if not name:
            m = re.search(r'<title>([^<]+)</title>', html or "", re.I)
            if m:
                name = self._clean(m.group(1)).split("-")[0].strip()

        pic = ""
        m = re.search(r'class="premium-poster"[^>]*>\s*<img[^>]+src="([^"]+)"', html or "", re.S)
        if not m:
            m = re.search(r'<img[^>]+src="([^"]+)"[^>]+alt="' + re.escape(name) + r'"', html or "")
        if m:
            pic = self._abs(m.group(1))

        score = year = area = type_name = remarks = ""
        m = re.search(r'class="premium-tags-top"[^>]*>(.*?)</div>', html or "", re.S)
        tags = []
        if m:
            tags = [self._clean(x) for x in re.findall(r'<span[^>]*>([^<]*)</span>', m.group(1))]
        area = ""
        for idx, t in enumerate(tags):
            if t.startswith("★"):
                score = self._clean(t[1:])
            elif re.fullmatch(r"(19|20)\d{2}", t) and not year:
                year = t
                if idx + 1 < len(tags) and tags[idx + 1] not in ("电影", "连续剧", "综艺", "动漫"):
                    area = tags[idx + 1]
            elif not remarks and self._is_4k(t):
                remarks = t
        meta = {}
        for m in re.finditer(r'<div class="meta-item"><span class="m-label">([^<]*)</span><span class="m-val">([^<]*)</span></div>', html or ""):
            meta[self._clean(m.group(1))] = self._clean(m.group(2))
        director = meta.get("导演", "")
        actor = meta.get("主演", "")
        if meta.get("备注") and not remarks:
            remarks = meta["备注"]
        if meta.get("更新时间"):
            remarks = (remarks + " · " + meta["更新时间"]).strip(" ·") if remarks else meta["更新时间"]
        if not year:
            m = re.search(r'"(?:vod_year|year)"\s*:\s*"(19|20\d{2})"', html or "")
            if m:
                year = m.group(1)
        m = re.search(r'class="p-tag"[^>]*>([^<]+)<', html or "")
        for t in tags:
            if t in ("电影", "连续剧", "综艺", "动漫") and not type_name:
                type_name = t
        desc = ""
        m = re.search(r'id="detailDescText"[^>]*>(.*?)</div>', html or "", re.S)
        if m:
            desc = self._clean(m.group(1))

        pan_groups = self._parse_pan_groups(html)
        related = []
        rm = re.search(r'<h2>相关推荐</h2>(.*?)(?:<section|</main>|$)', html or "", re.S)
        if rm:
            related = self._parse_cards(rm.group(1))
        if not related:
            related = [v for v in self._parse_cards(html) if v["vod_id"] != vid]
        return {
            "vod_id": vid,
            "vod_name": name or ("视频" + vid),
            "vod_pic": pic,
            "type_name": type_name,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": remarks,
            "vod_score": score,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": desc,
            "pan_groups": pan_groups,
            "related": related,
        }

    def _build_play(self, info):
        """组织播放线路：可播 m3u8（4K优先）+ 原站网盘分组 + 公开盘搜补充 + 相关推荐"""
        vid = self._txt(info.get("vod_id"))
        name = self._clean(info.get("vod_name") or "")
        year = self._txt(info.get("vod_year"))[:4]
        play_from = []
        play_urls = []
        origin_titles = []
        real_eps = []

        # 1) 原站真实网盘分组（已登录时）：保留原站分组与标题，ID 改为可解析令牌
        for gname, links in (info.get("pan_groups") or []):
            eps = []
            for title, url, locked in links:
                label = self._clean(title or gname).replace("$", "＄").replace("#", "＃")
                if not label:
                    continue
                origin_titles.append(label)
                if locked or not (url.startswith("http://") or url.startswith("https://")):
                    continue
                eps.append((1 if self._is_4k(label + " " + gname) else 0,
                            "%s$n4:%s|%s" % (label, vid, url)))
            if eps:
                eps.sort(key=lambda x: -x[0])
                play_from.append(gname)
                play_urls.append("#".join(e for _, e in eps))
                real_eps.extend(eps)

        # 2) 首条线路：可播 m3u8 直链（4K / 高码率优先），条目沿用原站网盘标题
        labels = []
        for t in origin_titles:
            if t not in labels:
                labels.append(t)
        if not labels:
            labels = [name + " 在线播放"]
        play_from.insert(0, "4K秒播" if self._is_4k(info.get("vod_remarks")) or real_eps else "在线秒播")
        play_urls.insert(0, "#".join(
            "%s$n4:%s" % (t, vid) for t in labels[:12]
        ))

        # 3) 相关推荐：保证 列表A -> 详情B -> 相关推荐C -> 返回B -> 返回A
        related = []
        for item in (info.get("related") or []):
            rid = self._txt(item.get("vod_id"))
            rname = self._clean(item.get("vod_name") or rid).replace("$", "＄").replace("#", "＃")
            if rid and rname:
                related.append("%s$rel:%s" % (rname, rid))
        if related:
            play_from.append("相关推荐")
            play_urls.append("#".join(related))

        if not play_from:
            play_from = ["在线秒播"]
            play_urls = [name + "$n4:" + vid]
        return "$$$".join(play_from), "$$$".join(play_urls)

    # ---------------- 催壳标准接口 ----------------
    def homeContent(self, filter):
        html = self._fetch("/")
        classes = self._parse_classes(html)
        videos = self._parse_cards(html)
        return {"class": classes, "list": videos, "filter": self._filter_dict()}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._fetch("/"))}

    def categoryContent(self, tid, pg, filter, extend):
        tid = self._txt(tid) or "1"
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        ext = extend if isinstance(extend, dict) else {}
        path = "/vodtype/%s/" % tid if pg == 1 else "/vodtype/%s-%d/" % (tid, pg)
        html = self._fetch(path)
        if not html and pg > 1:
            html = self._fetch("/vodtype/%s-%d.html" % (tid, pg))
        videos = self._parse_cards(html)

        # 站内无筛选表单，按催壳传入的 extend 做本地筛选
        quality = self._txt(ext.get("画质") or ext.get("quality") or ext.get("remarks"))
        year_f = self._txt(ext.get("年份") or ext.get("year"))
        area_f = self._txt(ext.get("地区") or ext.get("area"))
        sort_f = self._txt(ext.get("排序") or ext.get("sort"))
        if quality:
            q = quality.lower()
            videos = [v for v in videos if q in (v.get("vod_remarks") or "").lower()]
        if year_f:
            videos = [v for v in videos if year_f[:4] in (v.get("vod_year") or "")]
        if area_f:
            videos = [v for v in videos if area_f in (v.get("vod_area") or "")]
        if sort_f == "4kfirst":
            videos.sort(key=lambda v: 0 if self._is_4k(v.get("vod_remarks")) else 1)

        pagecount = pg
        for m in re.finditer(r'/vodtype/' + re.escape(tid) + r'-(\d+)/?', html or ""):
            try:
                n = int(m.group(1))
                if n > pagecount:
                    pagecount = n
            except Exception:
                pass
        if pagecount == pg and len(videos) >= 12:
            pagecount = pg + 1
        return {
            "list": videos,
            "page": pg,
            "pagecount": max(pagecount, pg),
            "limit": 36,
            "total": 999999,
        }

    def detailContent(self, ids):
        try:
            raw = ids[0] if isinstance(ids, (list, tuple)) else ids
            raw = self._txt(raw)
            if raw.startswith("rel:"):
                raw = raw[4:].strip()
            if not raw:
                return {"list": []}
            html = self._fetch("/voddetail/%s/" % raw)
            if not html:
                return {"list": []}
            info = self._parse_detail(raw, html)
            self._name_cache[raw] = (info.get("vod_name") or "", info.get("vod_year") or "")
            pf, pu = self._build_play(info)
            vod = {
                "vod_id": info["vod_id"],
                "vod_name": info["vod_name"],
                "vod_pic": info["vod_pic"],
                "type_name": info["type_name"],
                "vod_year": info["vod_year"],
                "vod_area": info["vod_area"],
                "vod_remarks": info["vod_remarks"],
                "vod_actor": info["vod_actor"],
                "vod_director": info["vod_director"],
                "vod_content": info["vod_content"],
                "vod_play_from": pf,
                "vod_play_url": pu,
            }
            return {"list": [vod]}
        except Exception as e:
            return {"list": [], "msg": str(e)}

    def searchContent(self, key, quick, pg="1"):
        key = self._txt(key)
        if not key:
            return {"list": []}
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        url = "/vodsearch/-------------/?wd=" + urllib.parse.quote(key)
        if pg > 1:
            url += "&page=" + str(pg)
        videos = []
        for _ in range(2):
            html = self._fetch(url)
            videos = self._parse_cards(html)
            if videos:
                break
        return {"list": videos, "page": pg, "pagecount": pg}

    def _detail_name(self, vid, refresh=False):
        """取影片名与年份，用于按片名解析可播 m3u8"""
        vid = self._txt(vid)
        if not vid:
            return "", ""
        if not refresh and vid in self._name_cache:
            return self._name_cache[vid]
        html = self._fetch("/voddetail/%s/" % vid)
        if not html:
            return self._name_cache.get(vid, ("", ""))
        info = self._parse_detail(vid, html)
        self._name_cache[vid] = (info.get("vod_name") or "", info.get("vod_year") or "")
        return self._name_cache[vid]

    def _first_play_url(self, vid, refresh=False):
        """相关推荐 / 锁定条目统一走首条可播线路"""
        vid = self._txt(vid)
        if not vid:
            return ""
        if refresh:
            self._pan_cache.clear()
        self._detail_name(vid, refresh=refresh)
        return "n4:" + vid

    def playerContent(self, flag, id, vipFlags):
        try:
            raw = self._txt(id)
            headers = self._headers()
            refresh = False
            pan = ""
            if raw.startswith("rel:"):
                raw = "n4:" + raw[4:].strip()
            elif raw.startswith("lock:") or raw.startswith("pan:"):
                refresh = True
                raw = "n4:" + raw.split(":", 1)[1].strip()
            if raw.startswith("n4:"):
                body = raw[3:].strip()
                vid, _, pan = body.partition("|")
                name, year = self._detail_name(vid, refresh=refresh)
                # 网盘分享地址不是媒体直链，统一解析成可播 m3u8（4K / 高码率优先）
                got = self._kk_resolve(name, year)
                if got:
                    return {"parse": 0, "url": got["url"], "header": got["header"]}
                if pan.startswith("http://") or pan.startswith("https://"):
                    if re.search(r"\.(m3u8|mp4|flv|ts)(\?|$)", pan, re.I):
                        return {"parse": 0, "url": pan, "header": headers}
                    return {"parse": 1, "url": pan, "header": headers}
                pub = self._pansearch(name, year)
                if pub:
                    return {"parse": 1, "url": pub[0][1], "header": headers}
                return {"parse": 0, "url": self.site, "header": headers}
            if raw.startswith("http://") or raw.startswith("https://"):
                if re.search(r"\.(m3u8|mp4|flv|ts)(\?|$)", raw, re.I):
                    return {"parse": 0, "url": raw, "header": headers}
                return {"parse": 1, "url": raw, "header": headers}
            return {"parse": 0, "url": self.site, "header": headers}
        except Exception as e:
            return {"parse": 0, "url": self.site, "header": self._headers(), "msg": str(e)}

    def localProxy(self, param):
        return None
