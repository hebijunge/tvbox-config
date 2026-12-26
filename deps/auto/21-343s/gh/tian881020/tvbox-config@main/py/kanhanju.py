# -*- coding: utf-8 -*-
# [影视]看韩剧 (m.kan.cc) OK壳 py 源 — 韩剧/电视剧/综艺/电影/短剧, 游客免费, 多线路(秒播/量子/无尽/光速/优质/闪电)
# 实测2026-12-17: 首页/分类(tid)/翻页/搜索/详情/播放页通; 播放 var now=unescape(m3u8) 直链 parse=0。
# 注: 资源CDN(量子/无尽等)从 Muse 海外出口探活403(地域/IP拦截), 手机国内网络待验。
import re, json, time, gzip, zlib, base64, html
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://m.kan.cc"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
# tid 实测: 1韩剧 16电视剧 3综艺 2电影 15短剧 (search.html?searchtype=5&tid=)
CATS = [("1", "韩剧"), ("16", "电视剧"), ("3", "综艺"), ("2", "电影"), ("15", "短剧")]
YEARS = ["", "2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016", "2015"]
ORDERS = [("time", "时间"), ("hit", "人气"), ("commend", "评分")]
HOME_SNAP_B64 = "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"


def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0", " ").strip()


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept": "text/html,application/xhtml+xml,*/*",
                        "Accept-Language": "zh-CN,zh;q=0.9", "Connection": "close"}
        self.sess = None
        self._cache = {}

    def getName(self):
        return "看韩剧"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend and str(extend).strip().startswith("{"):
            try:
                ext = json.loads(str(extend))
            except Exception:
                ext = {}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        if requests is not None:
            try:
                self.sess = requests.Session()
                self.sess.headers.update(self.headers)
            except Exception:
                self.sess = None
        return True

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return ""

    # ---------- 网络: 单请求5s, 总时限12s(deadline), 失败不缓存 ----------
    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        last = "网络超时"
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None, last
            try:
                if requests is not None:
                    # 每请求新连接: Session复用在此站会挂死(2026-12-17实测首快后超时)
                    r = requests.get(url, headers=self.headers, timeout=left, verify=False)
                    if r.status_code == 200 and len(r.text) > 500:
                        return r.text, ""
                    last = "HTTP %s" % r.status_code
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                            raw = gzip.decompress(raw)
                        txt = raw.decode("utf-8", "ignore")
                        if len(txt) > 500:
                            return txt, ""
                        last = "页面过短"
            except Exception as e:
                last = "请求失败:%s" % type(e).__name__
            if not deadline or time.time() + 0.4 >= deadline:
                return None, last
            time.sleep(0.3)

    def _cached(self, key, ttl, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        if val:  # 失败不缓存
            if len(self._cache) > 200:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + str(why),
                "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    def _fix(self, u):
        u = str(u or "").strip().strip("'\"")
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    # ---------- 卡片解析(myui-vodlist__thumb, 首页/分类/搜索同构) ----------
    def _cards(self, page_html, limit=60):
        items, seen = [], set()
        for m in re.finditer(r"<a\b[^>]*myui-vodlist__thumb[^>]*>", page_html or ""):
            tag = m.group(0)
            href = re.search(r'href="/view/(\d+)\.html"', tag)
            title = re.search(r'title="([^"]*)"', tag)
            if not href or not title or href.group(1) in seen:
                continue
            pic = (re.search(r'data-original="([^"]*)"', tag)
                   or re.search(r"background:\s*url\(([^)]+)\)", tag))
            seg = page_html[m.end():m.end() + 900]
            rem = re.search(r'pic-text[^>]*>([^<]*)<', seg)
            actor = re.search(r'class="text[^"]*"[^>]*>([^<]{2,120})<', seg)
            seen.add(href.group(1))
            items.append({"vod_id": href.group(1), "vod_name": _clean(title.group(1)),
                          "vod_pic": self._fix(pic.group(1)) if pic else "",
                          "vod_remarks": _clean(rem.group(1)) if rem else "",
                          "vod_actor": _clean(actor.group(1)) if actor else ""})
            if len(items) >= limit:
                break
        return items

    def _pagecount(self, page_html, pg):
        nums = [int(x) for x in re.findall(r"[?&]page=(\d+)", page_html or "")]
        tail = re.search(r'page=(\d+)[^"]*"[^>]*>\s*尾页', page_html or "")
        if tail:
            return max(pg, int(tail.group(1)))
        return max([pg] + nums) if nums else pg

    def _page(self, items, pg, pagecount, why=""):
        return {"list": items or [self._fail(why or "无数据")], "page": pg,
                "pagecount": max(1, pagecount), "limit": 36,
                "total": max(1, pagecount) * max(1, len(items))}

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CATS]
        filters = {}
        for tid, _ in CATS:
            filters[tid] = [
                {"key": "order", "name": "排序",
                 "value": [{"n": n, "v": v} for v, n in ORDERS]},
                {"key": "year", "name": "年份",
                 "value": [{"n": y or "全部", "v": y} for y in YEARS]},
            ]
        try:
            lst = json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode()).get("list") or []
        except Exception:
            lst = []
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {"class": classes, "filters": filters, "list": lst}

    def homeVideoContent(self):
        def fetch():
            txt, _ = self._get("/", deadline=time.time() + 12)
            return self._cards(txt, 24) if txt else []
        items = self._cached("home", 600, fetch)
        return {"list": items or [self._fail()]}

    # ---------- 分类/翻页 ----------
    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "1").strip()
        if tid not in dict(CATS):
            tid = "1"
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        order = ext.get("order") if ext.get("order") in ("time", "hit", "commend") else "time"
        year = str(ext.get("year") or "")
        if year and not re.fullmatch(r"\d{4}", year):
            year = ""
        path = "/search.html?page=%d&searchtype=5&tid=%s&order=%s&year=%s" % (pg, tid, order, year)
        def fetch():
            txt, why = self._get(path, deadline=time.time() + 12)
            if not txt:
                return None
            items = self._cards(txt)
            return (items, self._pagecount(txt, pg)) if items else None
        got = self._cached(("cat", tid, pg, order, year), 300, fetch)
        if not got:
            return self._page([], pg, pg, "分类加载失败/超时")
        return self._page(got[0], pg, got[1])

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 1, "关键词为空")
        path = "/search.html?searchword=%s&page=%d" % (urllib.parse.quote(key), pg)
        def fetch():
            txt, why = self._get(path, deadline=time.time() + 12)
            if not txt:
                return None
            items = self._cards(txt)
            return (items, self._pagecount(txt, pg)) if items else None
        got = self._cached(("search", key, pg), 300, fetch)
        if not got:
            return self._page([], pg, pg, "搜索无结果/超时")
        return self._page(got[0], pg, got[1])

    # ---------- 详情 ----------
    def detailContent(self, array):
        ids = array if isinstance(array, (list, tuple)) else [array]
        out = []
        for raw in ids:
            one = str(raw).strip()
            if not one or one == "fail":
                continue
            try:
                v = self._detail(one)
            except Exception:
                v = None
            out.append(v or {"vod_id": one, "vod_name": "加载失败: 详情取不到",
                              "vod_pic": "", "vod_remarks": "返回重试"})
        return {"list": out}

    def _detail(self, vid):
        vid = re.sub(r"\D", "", vid)
        if not vid:
            return None
        def fetch():
            txt, _ = self._get("/view/%s.html" % vid, deadline=time.time() + 12)
            return txt
        txt = self._cached(("detail", vid), 600, fetch)
        if not txt:
            return None
        name_m = re.search(r"<h1[^>]*>(.*?)</h1>", txt, re.S)
        name = _clean(name_m.group(1)) if name_m else vid
        pic_m = (re.search(r'myui-content__thumb[^>]*data-original="([^"]+)"', txt)
                 or re.search(r'class="[^"]*thumb[^"]*"[^>]*style="background:\s*url\(([^)]+)\)', txt)
                 or re.search(r'<img[^>]+(?:data-original|src)="(https?://[^"]+\.(?:jpg|png)[^"]*)"', txt))
        def field(label):
            m = re.search(label + r"[:：]\s*(.*?)(?:<span class=\"text-muted|</p>|导演[:：]|主演[:：]|年份[:：]|更新[:：]|$)", txt, re.S)
            return _clean(m.group(1))[:120] if m else ""
        desc_m = re.search(r'<meta name="description" content="([^"]*)"', txt)
        # 线路: tab 名 + playlist 段内集链接
        tabs = dict(re.findall(r'href="#playlist(\d+)"[^>]*>([^<]+)', txt))
        froms, urls = [], []
        for m in re.finditer(r'id="playlist(\d+)"', txt):
            seg = txt[m.start():]
            nxt = seg.find('id="playlist', 10)
            if nxt > 0:
                seg = seg[:nxt]
            eps = []
            for em in re.finditer(r'href="/play/(\d+-\d+-\d+)\.html"[^>]*>([^<]+)<', seg):
                ep_name = _clean(em.group(2)).replace("$", " ").replace("#", " ") or em.group(1)
                eps.append((ep_name, em.group(1)))
            # 去重保序; 站内倒序(最新集在前)则翻正
            seen, uniq = set(), []
            for n, i in eps:
                if i not in seen:
                    seen.add(i)
                    uniq.append((n, i))
            nums = [int(re.search(r"\d+", n).group()) for n, _ in uniq if re.search(r"\d+", n)]
            if len(nums) > 1 and nums[0] > nums[-1]:
                uniq.reverse()
            if uniq:
                line = re.sub(r"\(\d+\)\s*$", "", _clean(tabs.get(m.group(1), "线路" + m.group(1)))).strip() or "线路"
                froms.append(line)
                urls.append("#".join("%s$%s" % (n, i) for n, i in uniq))
        out = {"vod_id": vid, "vod_name": name,
               "vod_pic": self._fix(pic_m.group(1)) if pic_m else "",
               "vod_year": field("年份"), "vod_director": field("导演"),
               "vod_actor": field("主演"), "vod_remarks": field("更新"),
               "vod_content": _clean(desc_m.group(1))[:2000] if desc_m else ""}
        if froms:
            out["vod_play_from"] = "$$$".join(froms)
            out["vod_play_url"] = "$$$".join(urls)
        return out

    # ---------- 播放: play页 var now=unescape(m3u8) 直链 parse=0 ----------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").strip()
        header = {"User-Agent": UA, "Referer": self.host + "/", "Accept": "*/*"}
        if raw.startswith("http") and self.isVideoFormat(raw):
            return {"parse": 0, "url": raw, "header": header, "format": "application/x-mpegURL"}
        m = re.fullmatch(r"(\d+)-(\d+)-(\d+)", raw)
        if not m:
            return {"parse": 0, "url": "", "header": {}}
        play_path = "/play/%s.html" % raw
        header["Referer"] = self.host + play_path
        txt, why = self._get(play_path, deadline=time.time() + 12)
        url = ""
        if txt:
            now = re.search(r'var now\s*=\s*unescape\("([^"]+)"\)', txt)
            if now:
                url = urllib.parse.unquote(now.group(1))
            if not url:
                pa = re.search(r'player_aaaa\s*=\s*\{.*?"url"\s*:\s*"([^"]+)"', txt, re.S)
                if pa:
                    url = pa.group(1).replace("\\/", "/")
                    if re.fullmatch(r"[0-9a-fA-F%]+", url):
                        url = urllib.parse.unquote(url)
            if not url:
                mm = re.search(r"https?://[^\s\"'\\]+\.m3u8[^\s\"'\\]*", txt)
                url = mm.group(0) if mm else ""
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http"):
            return {"parse": 0, "url": url, "header": header, "format": "application/x-mpegURL"}
        # 直链取不到才交壳嗅探, 不假装成功
        return {"parse": 1, "url": self.host + play_path, "header": header}

    def localProxy(self, param):
        return [400, "text/plain", "no proxy", {}]
