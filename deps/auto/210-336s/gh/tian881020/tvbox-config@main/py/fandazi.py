# -*- coding: utf-8 -*-
# [影视]饭搭子影视 (fdzys.com) OK壳 py 源 — 电影/电视剧/动漫/综艺/体育/美剧/短剧
# 实测 2026-12-18: 首页/分类(label/list_new)/搜索(suggest接口)/详情多线路通;播放页player_aaaa给share页,Muse出口share被地域403,手机待验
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

HOST = "https://fdzys.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CATS = [('1', '[影视]电影'), ('2', '[影视]电视剧'), ('3', '[动漫]动漫'), ('4', '[影视]综艺'), ('5', '[影视]体育'), ('43', '[影视]美剧'), ('46', '[短剧]短剧')]
HOME_SNAP_B64 = "eJytlt1OG0cYhm8F+Thjz8zO7uzmtD3oBfSsqqrZ+bGX2l7X9gJLFAmiACEkECqSUKCFpPlRVJBQgxQwkINey+4aH3EL/dYRrRRjRGJOVqPZ0cw+837v++2dQjVotQu3x364U5gI1U+BgnGhFk4EutTUddSq6HoZVUWAVCDqqA2Pwq2x/tK6qOl8cdLpdNe2s99fd+8ddde2Ll43Apm/rbTbjdbtUimolYsqbrdRO2rAJkUZ1kpRoxoKVYLVJYqpQyjhiJQIpsYxns+xR43CwnY9TmyBqWUc37ZxcVL7jYtTmrommj+38pO++/ZiMtaimc/kmxbu3hobRBsPRIjiMEJ+hCoRgI1Hn2NlT39LV5aSw8fZ7suz2Y2RsSjVHsZS29JSFBMijWXbwtYO51w5gt0EVj2IUBxpNB0FqAJ0SiNfgIbhAF23c9rtvMm2ZtIny92N+9nir9ni0giMmOaMnuULabmYC+lhwzn1tSUtRhgVPvNdXBxvlC9FTA730r3n1wdVAtVCNJWrCI/P4dJXb7OTnXR/Jfm4M4SpEtbLcFvTcVATZd1HkuGEbpYc6TEuKGXcwtJmvgD1bKmZcaXAnuMMQcj2/uwuLlwfYDJENbDXeFDvl2EcIBnkcv3vuThCZcBrXOK47MFqcrybHM9lW4vJ4Uy2+wIk/GTD85MHvZf309WH8DXnJ4tfSm9j7jKfcukTz5LaaOMJTBxMPVDSY/KG6Pv2gysof7JeHakoGBBx5S/gTOd30vnN3vr2yP5TrucR5hiJIVmww6SSLvN8T2ntGMVuJFZ+CQRqw92iKTBhqwKQ9Tw1r5Jydj998ijde5Pur6ZHByPKhy3CjRKS2hb2JGfgPMtVxhXaCMLYsOL978jrk8a6HyuQNCEU8YADewvL6dxp2nnbe/dxuHKkONmKp+Ni2CwPEQ14IPldajHGtS8dYrhrOcaiknHMmT2sHjcPsmf7X9gQgEMj3cyNGEeXtLnT92cP7yWdR7ndTtZHoQJ9qFaKeRJjygzTBNgoJY70JReWe2NUFd0PEzRdgXDJU+bqWvz7fff1H8nRUnb4ord+MAohdg2zpeN5tu9CinAsuAeNwPiaWdDeh+ZInzA5XOptzl+fsqoDSBIEnBUYgd+mArCgzFN0oC43P/zzIV15lc2+Oz/Z6B2vZhvPs/XtdHt5FFqjHM19hg2TPvZdIgnBjivg58VQbJOr9fz+m+uTmgiwcteBsNU8WWp5p7AH+9/j5HjhbGbubHatu7ltj8KmFMFSSiMspQRnRhjXosRmAkrYtQT5KrYf7/4LUTKyPQ=="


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
        return "饭搭子影视"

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
    def _get(self, path, deadline=None, referer=None):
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


    # ---------- 卡片: label/list_new 片段 ----------
    def _cards(self, txt, limit=60):
        items, seen = [], set()
        for block in re.split(r"myui-vodbox-content", txt or "")[1:]:
            hm = re.search(r'href="https?://[^"/]+/((?:movie|tv|dongman|zongyi|tiyu|duanju|meiju)/[^"]+)"', block)
            if not hm:
                hm = re.search(r'href="/((?:movie|tv|dongman|zongyi|tiyu|duanju|meiju)/[^"]+)"', block)
            if not hm or hm.group(1) in seen:
                continue
            title_m = re.search(r'alt="([^"]+)"', block) or re.search(r'class="title">([^<]+)<', block)
            if not title_m:
                continue
            pic_m = re.search(r'data-src="([^"]+)"', block) or re.search(r'data-original="([^"]+)"', block)
            tag_m = re.search(r'class="tag text-overflow">([^<]*)<', block)
            year_m = re.search(r'class="right">\s*(20\d\d)\s*<', block)
            seen.add(hm.group(1))
            items.append({"vod_id": hm.group(1), "vod_name": _clean(title_m.group(1)),
                          "vod_pic": self._fix(pic_m.group(1)) if pic_m else "",
                          "vod_remarks": _clean(tag_m.group(1)) if tag_m else "",
                          "vod_year": year_m.group(1) if year_m else ""})
            if len(items) >= limit:
                break
        return items

    def homeVideoContent(self):
        def fetch():
            txt, _ = self._get("/label/list_new/type_id/1/page/1", deadline=time.time() + 12)
            return self._cards(txt, 24) if txt else []
        items = self._cached("home", 600, fetch)
        return {"list": items or [self._fail()]}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = self._pg(pg)
        tid = str(tid or "1").strip()
        if tid not in dict(CATS):
            tid = "1"
        def fetch():
            txt, _ = self._get("/label/list_new/type_id/%s/page/%d" % (tid, pg),
                               deadline=time.time() + 12)
            if not txt:
                return None
            items = self._cards(txt)
            return (items, pg + 1 if len(items) >= 12 else pg) if items else None
        got = self._cached(("cat", tid, pg), 300, fetch)
        if not got:
            return self._page([], pg, pg, "分类加载失败/超时")
        return self._page(got[0], pg, got[1])

    def searchContent(self, key, quick=False, pg="1"):
        pg = self._pg(pg)
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 1, "关键词为空")
        def fetch():
            txt, _ = self._get("/index.php/ajax/suggest?mid=1&wd=" + urllib.parse.quote(key),
                               deadline=time.time() + 12)
            if not txt:
                return None
            try:
                data = json.loads(txt)
            except Exception:
                return None
            items = []
            for x in data.get("list") or []:
                if x.get("en") and x.get("name"):
                    items.append({"vod_id": "search:" + str(x["en"]),
                                  "vod_name": _clean(x["name"]),
                                  "vod_pic": self._fix(x.get("pic") or ""),
                                  "vod_remarks": ""})
            return (items, 1) if items else None
        got = self._cached(("search", key), 300, fetch)
        if not got:
            return self._page([], pg, pg, "搜索无结果/超时")
        return self._page(got[0], pg, got[1])

    def _detail(self, vid):
        candidates = []
        if vid.startswith("search:"):
            slug = vid[7:]
            candidates = ["%s/%s" % (p, slug) for p in
                          ("movie", "tv", "dongman", "zongyi", "duanju", "meiju", "tiyu")]
        else:
            candidates = [vid.lstrip("/")]
        deadline = time.time() + 12
        txt, used = None, candidates[0]
        for cand in candidates:
            got = self._cached(("detail", cand), 600,
                               lambda c=cand: self._get("/" + c, deadline=deadline)[0])
            if got and ("playlist" in got or "player_aaaa" in got):
                txt, used = got, cand
                break
        if not txt:
            return None
        name_m = re.search(r"<h1[^>]*>(.*?)</h1>", txt, re.S)
        name = re.sub(r"\s+", " ", _clean(name_m.group(1))) if name_m else used
        name = re.sub(r"\s+(HD中字|正片|第\d+集)$", "", name).strip() or used
        pic_m = re.search(r'property="og:image" content="([^"]+)"', txt)
        desc_m = re.search(r'<meta name="description" content="([^"]*)"', txt)
        tabs = {}
        for num, label in re.findall(r'href="#playlist(\d+)"[^>]*>([^<]+)', txt):
            label = _clean(label)
            if label and not label.startswith("--"):
                tabs[num] = label
        froms, urls = [], []
        marks = [m for m in re.finditer(r'id="playlist(\d+)"', txt)]
        for i, m in enumerate(marks):
            if m.group(1) not in tabs:
                continue
            seg = txt[m.start():(marks[i + 1].start() if i + 1 < len(marks) else len(txt))]
            eps, seen = [], set()
            for em in re.finditer(r'href="((?:https?://[^"/]+)?/[^"]+)"[^>]*>\s*([^<]{1,30})<', seg):
                ep_path = urllib.parse.urlparse(html.unescape(em.group(1))).path
                if "?" in em.group(1):
                    ep_path += "?" + em.group(1).split("?", 1)[1]
                ep_name = _clean(em.group(2))
                if ep_path in seen or not ep_name:
                    continue
                if not ep_path.startswith("/" + used + "/"):
                    continue
                seen.add(ep_path)
                eps.append("%s$%s" % (ep_name.replace("$", " ").replace("#", " "), ep_path))
            if eps:
                froms.append(tabs[m.group(1)])
                urls.append("#".join(eps))
        if not froms:
            froms, urls = ["默认线路"], ["正片$/" + used]
        return {"vod_id": used, "vod_name": name,
                "vod_pic": self._fix(pic_m.group(1)) if pic_m else "",
                "vod_remarks": "", "vod_content": _clean(desc_m.group(1))[:2000] if desc_m else "",
                "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)}
