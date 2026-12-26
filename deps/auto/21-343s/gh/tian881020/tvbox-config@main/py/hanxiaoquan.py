# -*- coding: utf-8 -*-
# [影视]韩小圈 (www.jennyhow.com) OK壳 py 源 — 最新韩剧/韩国电影/韩国综艺/韩国动漫
# 实测 2026-12-18: Muse出口间歇连通:分类页48条/详情选集通,搜索与播放页未验通(出口超时,parse=1兜底),待Avery手机验
import re, json, time, gzip, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://www.jennyhow.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CATS = [('1', '[影视]最新韩剧'), ('2', '[影视]韩国电影'), ('3', '[影视]韩国综艺'), ('4', '[影视]韩国动漫')]
HOME_SNAP_B64 = "eJy1V1tPG0cY/SvIz7F37pf8laqq9ubg1rcG0zZEkUypKS1NgD6QQHGalIJaajdN0iTglPJndmfxv+gMsH2IBibSEGsfVt6153xnznfON3crzcZcr3Jz5qO7lS86ySeNRN9Xgtmw/VUj7Hw+H7YDwiStzfZazcqNmbN32mErNW/ly6N8vIsAYuWTbiM2D2Z7ve7czSDo1poLXcQghKIWd1rBfLfZCZNAvxmYX0GIeBUGGAsSERLzpC5JFMUk4mkiIONSJPUQxrUv06hbrnA7bYW3P5szq5i/qEJUhaJy78bMVfCBFb7aGWZHQ7W1nQ/GlxXQiHHtzsLCnUbrVq3Tbjba6btFVCGsIlrWQyGXlEHCIKt92r3lg5phK+rT/qIanhTb30x3XkwPfsvXNvP1DT/4EF7A1x8uCQGS6B33hC/t8M81ox6+zgffeZLOStKZIZ0DhqRwoeYu1NAplav0/gHl4kLO7D1aLI2LpRUtl3zj+3zljysatTffm7d3qVk+gCFn9UiCNGEpBUgQCgEDMaYyJiDFqbNLXQWgSwSzv2KutY1i81k2WfZgHsgqkme3QCKpmQeMUCp9maeS2zUzeqF2fjKNuvVm+uj5FbIxmJsLDf2tjX8gTIsGDCAaCUbDGIgoFoDWgainiOEkSSK9Fb78U2IvI//zdT4Z54OXxcu3p88W1aMH2dG+zy5wfZ0XxgGHXGAsBQROv3Hqn9j1//WWaQGX/t/TKNH/HXFmlEQivayvfOyN+458fBgXpcMbKWnGmXZ4hL29Ukgr8Gl/OTu+rxZXs8nken1SOzxDnqg5sKMuRqNs8kN2eJCdPM3X3vgAR6XAITICl9qaiRROnTAH3dzuj8Uvf6kfH6v1HfXzXjE5Oa9DR6yn0stwhSZciSB6D5wtSl2Csbdo9nb3tL803X2gtv/2FAwuBYONYAgyTepCTVzGYp8ei9VRdthXD59ounWXqlcH6h9PewHyAj4w6UQQZIJDT/h6LrLDX3mulgZquKcz1XOi0Y5+MYsBbmYxQQGmBHBP5Dod7IH06++nr1Y9Th0I6PWDOGIhQmkq6mEiAQEAwnqaoITQWGKcIGeeOuEzO/F7j7Oj1WLtiafF0LIY441MdyiGTkd3SV1cMv1ufqvG+z7nPEg14wLEiZ64AJQJASwFdSwpFtKMvzKVMPJlnOlIs/rL4f1i2D/992i6NdCdmh17UQ+qiJxXBRDR1COhg+kaxH7JEftM7NcsFYSpEy92pdFVUvHMHlKqxvCrDZgz5HRxJ167NvK9Y7U+Vk93kWfygDJ5gEkeKMT7cfzxvf8A3h2vZQ=="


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
                        "Accept": "text/html,application/json,*/*",
                        "Accept-Language": "zh-CN,zh;q=0.9", "Connection": "close"}
        self._cache = {}

    def getName(self):
        return "韩小圈"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend and str(extend).strip().startswith("{"):
            try:
                ext = json.loads(str(extend))
            except Exception:
                ext = {}
        elif extend and str(extend).strip().startswith("http"):
            ext = {"host": str(extend).strip()}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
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

    def localProxy(self, param):
        return [400, "text/plain", "no proxy", {}]

    # 网络: 单请求5s, 总时限12s, 失败不缓存
    def _get_raw(self, path, deadline=None, referer=None):
        url = path if str(path).startswith("http") else self.host + path
        last = "网络超时"
        hdrs = dict(self.headers)
        if referer:
            hdrs["Referer"] = referer
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None, last
            try:
                if requests is not None:
                    r = requests.get(url, headers=hdrs, timeout=left, verify=False)
                    if r.status_code == 200 and len(r.text) > 100:
                        return r.text, ""
                    last = "HTTP %s" % r.status_code
                else:
                    req = urllib.request.Request(url, headers=hdrs)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                            raw = gzip.decompress(raw)
                        txt = raw.decode("utf-8", "ignore")
                        if len(txt) > 100:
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
        if val:
            if len(self._cache) > 200:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + str(why),
                "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    def _fix(self, u):
        u = html.unescape(str(u or "")).strip().strip("'\"").replace("\\/", "/")
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _page(self, items, pg, pagecount, why=""):
        return {"list": items or [self._fail(why or "无数据")], "page": pg,
                "pagecount": max(1, pagecount), "limit": 36,
                "total": max(1, pagecount) * max(1, len(items))}

    @staticmethod
    def _pg(pg):
        try:
            return max(1, int(pg or 1))
        except Exception:
            return 1

    def homeContent(self, filter=False):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CATS]
        try:
            lst = json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode()).get("list") or []
        except Exception:
            lst = []
        try:
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {"class": classes, "list": lst or [self._fail("首页快照为空")]}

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
        return {"list": out or [self._fail("详情为空")]}

    def _player_aaaa_url(self, txt):
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>', txt or "", re.S)
        if not m:
            m = re.search(r'"url"\s*:\s*"([^"]+)"', txt or "")
            return html.unescape(m.group(1)).replace("\\/", "/") if m else ""
        try:
            j = json.loads(m.group(1))
            u = str(j.get("url") or "")
            if str(j.get("encrypt")) == "1":
                u = urllib.parse.unquote(u)
            elif str(j.get("encrypt")) == "2":
                try:
                    u = base64.b64decode(u).decode("utf-8", "ignore")
                except Exception:
                    pass
            return u
        except Exception:
            return ""

    def _resolve_play(self, ep_path):
        """取播放页 player_aaaa.url; share页再挖m3u8; 挖不到交壳嗅探(parse=1)"""
        header = {"User-Agent": UA, "Referer": self.host + "/", "Accept": "*/*"}
        raw = str(ep_path or "").strip()
        if raw.startswith("http") and self.isVideoFormat(raw):
            return {"parse": 0, "url": raw, "header": header,
                    "format": "application/x-mpegURL"}
        play_url = raw if raw.startswith("http") else self.host + (raw if raw.startswith("/") else "/" + raw)
        header["Referer"] = play_url
        deadline = time.time() + 12
        txt, _ = self._get(play_url, deadline=deadline)
        url = self._player_aaaa_url(txt) if txt else ""
        if not url and txt:
            mm = re.search(r"https?://[^\s\"'\\]+\.m3u8[^\s\"'\\]*", txt)
            url = mm.group(0) if mm else ""
        url = self._fix(url)
        if url and self.isVideoFormat(url):
            return {"parse": 0, "url": url, "header": header,
                    "format": "application/x-mpegURL"}
        if url.startswith("http"):
            share, _ = self._get(url, deadline=deadline, referer=play_url)
            if share:
                mm = (re.search(r'var\s+main\s*=\s*"([^"]+\.m3u8[^"]*)"', share)
                      or re.search(r"https?://[^\s\"'\\]+\.m3u8[^\s\"'\\]*", share))
                if mm:
                    return {"parse": 0, "url": self._fix(mm.group(1) if mm.lastindex else mm.group(0)),
                            "header": header, "format": "application/x-mpegURL"}
            return {"parse": 1, "url": url, "header": header}
        return {"parse": 1, "url": play_url, "header": header}

    def playerContent(self, flag, id, vipFlags=None):
        return self._resolve_play(str(id or "").strip())


    def _get(self, path, deadline=None, referer=None):
        txt, why = self._get_raw(path, deadline=deadline, referer=referer)
        if txt and "idc_search_browser" in txt and len(txt) < 3000:
            m = re.search(r'document\.cookie="([^";]+)', txt)
            if m and "=" in m.group(1):
                self.headers["Cookie"] = m.group(1)
                sep = "&" if "?" in str(path) else "?"
                txt2, why2 = self._get_raw(str(path) + sep + "_idc_pass=abc123",
                                                      deadline=deadline, referer=referer)
                if txt2 and len(txt2) > 1000:
                    return txt2, ""
                return None, "站点浏览器验证未通过"
        return txt, why

    # ---------- 卡片: /hanxiaoquan/<id>.html ----------
    def _cards(self, txt, limit=60):
        items, seen = [], set()
        anchors = list(re.finditer(
            r'<a\b[^>]*href=["\']([^"\']*/hanxiaoquan/\d+\.html)["\'][^>]*class="module-item-pic"[^>]*>(.*?)</a>',
            txt or "", re.S | re.I))
        if not anchors:
            anchors = [m for m in re.finditer(
                r'<a\b[^>]*href=["\']([^"\']*/hanxiaoquan/\d+\.html)["\'][^>]*>(.*?)</a>',
                txt or "", re.S | re.I) if 'class="hot"' not in m.group(0)]
        for m in anchors:
            href, inner = m.group(1), m.group(2)
            path = urllib.parse.urlparse(self._fix(href)).path
            if path in seen:
                continue
            seg = (txt or "")[m.start():m.end() + 500]
            title_m = (re.search(r'title=["\']([^"\']+)["\']', m.group(0))
                       or re.search(r'alt=["\']([^"\']+)["\']', inner))
            name = _clean(title_m.group(1)) if title_m else _clean(inner)
            if not name or len(name) > 80:
                continue
            pic_m = re.search(r'(?:data-src|data-original)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            rem_m = re.search(r'module-item-text">([^<]+)<', seg)
            seen.add(path)
            items.append({"vod_id": path, "vod_name": name,
                          "vod_pic": self._fix(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": _clean(rem_m.group(1)) if rem_m else ""})
            if len(items) >= limit:
                break
        return items

    def homeVideoContent(self):
        def fetch():
            txt, _ = self._get("/hxq/1.html", deadline=time.time() + 12)
            return self._cards(txt, 24) if txt else []
        items = self._cached("home", 600, fetch)
        return {"list": items or [self._fail("站点连接失败,待手机网络验证")]}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = self._pg(pg)
        tid = str(tid or "1").strip()
        if tid not in dict(CATS):
            tid = "1"
        path = "/hxq/%s.html" % tid if pg == 1 else "/hxq/%s-%d.html" % (tid, pg)
        def fetch():
            txt, why = self._get(path, deadline=time.time() + 12)
            if not txt:
                return None
            items = self._cards(txt)
            if not items:
                return None
            nums = [int(x) for x in re.findall(r"/hxq/%s-(\d+)\.html" % tid, txt)]
            return items, max([pg] + nums) if nums else (pg + 1 if len(items) >= 20 else pg)
        got = self._cached(("cat", tid, pg), 300, fetch)
        if not got:
            return self._page([], pg, pg, "分类加载失败/站点连不上")
        return self._page(got[0], pg, got[1])

    def searchContent(self, key, quick=False, pg="1"):
        pg = self._pg(pg)
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 1, "关键词为空")
        path = "/search.php?searchword=%s&page=%d" % (urllib.parse.quote(key), pg)
        def fetch():
            txt, _ = self._get(path, deadline=time.time() + 12)
            if not txt:
                return None
            items = self._cards(txt)
            return (items, pg + 1 if len(items) >= 20 else pg) if items else None
        got = self._cached(("search", key, pg), 300, fetch)
        if not got:
            return self._page([], pg, pg, "搜索无结果/站点连不上")
        return self._page(got[0], pg, got[1])

    def _detail(self, vid):
        path = vid if vid.startswith("/") else "/hanxiaoquan/%s.html" % re.sub(r"\D", "", vid)
        def fetch():
            txt, _ = self._get(path, deadline=time.time() + 12)
            return txt
        txt = self._cached(("detail", path), 600, fetch)
        if not txt:
            return None
        name_m = re.search(r"<h1[^>]*>(.*?)</h1>", txt, re.S)
        name = _clean(name_m.group(1)) if name_m else path
        pic_m = (re.search(r'property="og:image" content="([^"]+)"', txt)
                 or re.search(r'(?:data-original|src)="([^"]+\.(?:jpg|png|webp)[^"]*)"', txt))
        desc_m = re.search(r'<meta name="description" content="([^"]*)"', txt)
        tabs = dict(re.findall(r'href="#(playlist\d*)"[^>]*>([^<]+)', txt))
        froms, urls = [], []
        marks = [m for m in re.finditer(r'id="(playlist\d*)"', txt)]
        for i, m in enumerate(marks):
            seg = txt[m.start():(marks[i + 1].start() if i + 1 < len(marks) else len(txt))]
            eps, seen = [], set()
            for em in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.S | re.I):
                href = html.unescape(em.group(1)).strip()
                if not href or href.startswith(("#", "javascript")):
                    continue
                ep_path = urllib.parse.urlparse(self._fix(href)).path
                if "?" in href:
                    ep_path += "?" + href.split("?", 1)[1]
                if ep_path in seen or ep_path == path:
                    continue
                seen.add(ep_path)
                ep_name = _clean(em.group(2)).replace("$", " ").replace("#", " ") or ("第%d集" % (len(eps) + 1))
                eps.append("%s$%s" % (ep_name[:30], ep_path))
            if eps:
                froms.append(_clean(tabs.get(m.group(1), "线路%d" % (len(froms) + 1))) or "线路")
                urls.append("#".join(eps))
        if not froms:
            froms, urls = ["默认线路"], ["正片$" + path]
        return {"vod_id": path, "vod_name": name,
                "vod_pic": self._fix(pic_m.group(1)) if pic_m else "",
                "vod_remarks": "", "vod_content": _clean(desc_m.group(1))[:2000] if desc_m else "",
                "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)}
