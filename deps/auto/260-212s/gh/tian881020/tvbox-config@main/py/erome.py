# -*- coding: utf-8 -*-
"""
Erome TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
选站记录: Fapster(fapster.xxx) 首页/分类全是 FapHouse 外跳(302 fhgte.com),
 落地页只有 trailer 预览 mp4, 无完整直链, 放弃; Erome 完整链实测通过。
实测: www.erome.com 服务端渲染; 热门 /explore?page=N, 最新 /explore/new?page=N,
 搜索 /search?q=词&page=N; 卡片 div.album, 相册 /a/<id>, 封面 s*.erome.com thumbs;
 详情 /a/<id> 内多个 <video poster><source src="https://v*.erome.com/..._720p.mp4">
 直链(720p, Range 206 实测), 一相册多视频=多集, 播放时现取(站方注明 URL 会变)。
 只收带视频的相册(纯图相册过滤); 未成年/偷拍/乱伦标题过滤(含西语 joven 等);
 首页快照秒开+后台刷新; 手机规格移动UA/单请求5s/总时限12s/失败显示原因。
"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://www.erome.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|joven|jovencit|ni\u00f1a|nina|menor|"
                 r"incest|stepmom|stepdad|stepsis|stepbro|stepdaughter|stepson|daughter|sister|brother|"
                 r"babysitter|hidden cam|spy cam|voyeur|rape|forced|sleeping|passed out|drunk|"
                 r"\u841d\u8389|\u5c11\u5973|\u5b66\u751f|\u4e71\u4f26|\u5077\u62cd|\u672a\u6210\u5e74", re.I)
# 分类: 热门/最新走 explore, 其余走站内搜索词(实测 /search?q= 可用)
CATS = [("hot", "\u70ed\u95e8"), ("new", "\u6700\u65b0"),
        ("q:asian", "Asian"), ("q:japanese", "Japanese"), ("q:korean", "Korean"),
        ("q:chinese", "Chinese"), ("q:indian", "Indian"), ("q:latina", "Latina"),
        ("q:ebony", "Ebony"), ("q:milf", "MILF"), ("q:amateur", "Amateur"),
        ("q:lesbian", "Lesbian"), ("q:bbw", "BBW"), ("q:anal", "Anal"),
        ("q:blowjob", "Blowjob"), ("q:creampie", "Creampie"), ("q:pov", "POV"),
        ("q:cosplay", "Cosplay"), ("q:massage", "Massage"), ("q:bdsm", "BDSM")]
SNAP_B64 = "eNqVl8tvG0UYwP+Vkc9R4n3blRBy3Dh+Ni/biUsrNN4d2xPv7mx2dv1IVakCqRdUIRCFIkC5UMQFCQ5I3PlPcijqifwJjB/T4pmdKjnsIZ+/+eb3PefLk5zrQ0pz98AnT3LJPEKfYo/9kRuRJLcFVpIQBmgh++fz395+92vu6RbYUA3RVFJ98+OzN9/+Lqle3IMUw1BSLy2lsvY5jGCIKJIO1PkP8pkxiVHGFY2VWNZ3RzjzivJaLp/AoZflRG0llvV9mOAQSvrNlVjWR30SziX1vaVU1g6wP5CUW7VmJSv6AUxQGsvxX8sz2BHtZznbXMvlE/2+XA67u6dZNCH0ZZSFMMOqT6bnpC9bXssz8sryHUQ4I7H8B/lMRCaS+uFBN8s6oZEP5SyV1/KMPLE2g0MZp7WWZ/js0UB2+P5JK/f0MRP7mCarvp0Qb32o6PR04yC/LLaF9N0pTE27yKURdpc9niQRvbezQ51tFJMAbbsk2Ck6eXuHm9lJRmnQpztD8xDWT86C7fNo+PHkI80pOmbBMvM2txijAMbjxRjJmW9/eA4MO79y6D1ax3HHqEXnItpErxTy+eqgOR7CLnETFaRVECm5RU7Z0U5GWqPlC5R6IYNSW1A6ti1S9mst3bGK/bsFUELjZjhavtKC0dmBJqAZZgaavUDTtoyGyDYqB5d1fb8sspXTBIFS5ebq1Yv334uv+KcMqC5S8ws4NSmMD4O4E4kBzWdQF1bUtkRdnLYPLxvWqUhdCj3WiOAYYd+fqxg1SyrNtTnO6E7K0QAH8SajpeVVSdclwkrHmj1oHhORMCBxjBMIAjTDLhtWwCUh8CGIYIzOIfAQoCkI2ExV9pUp0vOrOP3ZUbpf6YSxGGFNRW9mRBiR7uwiuCzerWaLhgjH7XA4E3Wanm2J6dcsVdEaWwUJzjgb1qbR4UyEa62CChISsxAPGAlgz6GHYhAlQFdB63kRmtvn0IVWML1AjYsNaLOQVw4BPaPTjnrjmVUvSTVb3mvW9hxHWa15CY9b4ngXemDOonZLwNMd1STVMxI+2y0NR3VDGgTs1gj+/QeK/1ezi/oMPQIiEoM0BCiIfESU4RXx+U0cv30AB9Wo0xajq6uia21pEv5ZWve9oV4T8Zu4r5xVUmC5EU5m+EYdlU1js1jzRtYc0FfFKpPNL8u+P3zvzbtJAL2UBRWx+PkApgnpp1TZV5qIyq1yVEwP2h5u18Qgmqog2hk1ULcmOpzqJRH1BM3mYJfNLUxHoEqSKR4g4KYB9VP10yqNAm6dI49TcrHvjmIR2VZF18yILmm10xil0nLCtn9K6Vg5Rk1pP+GWOF6I2SKQHO9vJt/O7CpnlXw5og/LvWMz9lIR7+bq6y9urr55vfpevVImXsLkFt9N+2g0Q9PKWIiiY9/+rWriI78TVeuqt4qmAaas60mYLNt+guKhMrCWVKrcPCcunTarLXyU3HqaWhmB1fwuHtq7psjcAyVw/+C4VTtW7lXSYsVtccCH+e7eMPYTcTNVAi6KQuBrGO2JRqv7It995OKAPfIYhASwFcuFPkYsrougsjWAEn+1HSQopotdgLKVwCN0OSbocltg/1syjZhNYnD908///vXl9bMXizJSPyDSBOZw3GHaq9AHZ8XNR9ksFpTDw9iypIw4ljnaI0fSxvMoR5mPZLnoLPyBAR5C+ii3vb196yeD2+bAXpSmWq0rjg5NV42OrBJq28h1xmlTShH0vDkYkDT0WCLAdIRiBEYI+AjSBKBZhNwEedfPfrm5+v4zFvzr5y9ZFlhHv1QOG2kW8ru5Q0eXF33SC7pCBmz1xpnh0Hkw107ZQyA6dJSiRb0oX+iC1LLcEsezq5VwNjT2xZY17rJSngZTs0fMTLw+8n10yV5DutkII+guGyEN1yUfQbYl31y9/lM5f6T9mN/LnanFNUyn5QdCrPUPVLu8gjarPaNqznfvuB9LcNwOh7NsrTFzDmdiZX9gP148io+f/ge/iUAF"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/explore",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "Erome"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/explore"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if "album" not in text:
                    raise IOError("\u9875\u9762\u65e0\u5185\u5bb9")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("\u8d85\u65f6")

    def _cards(self, page):
        out, seen = [], set()
        matches = list(re.finditer(r'album-link" href="https://www\.erome\.com/a/([A-Za-z0-9]+)"', page))
        for i, m in enumerate(matches):
            aid = m.group(1)
            if aid in seen: continue
            end = matches[i + 1].start() if i + 1 < len(matches) else m.start() + 2600
            seg = page[m.start():min(end, m.start() + 2600)]
            vids = re.search(r'album-videos.*?</svg>(\d+)', seg, re.S)
            if not vids or int(vids.group(1)) < 1: continue  # 纯图相册不收
            seen.add(aid)
            img = re.search(r'album-thumbnail[^>]*src="([^"]+)"', seg)
            t = re.search(r'album-title" href="[^"]+"[^>]*>(.*?)</a>', seg, re.S)
            name = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else aid
            if BAD.search(name): continue
            views = re.search(r'album-bottom-views.*?</svg>([^<]+)<', seg, re.S)
            remarks = "%s\u96c6" % vids.group(1)
            if views: remarks += " " + views.group(1).strip()
            out.append({"vod_id": aid, "vod_name": name or aid,
                        "vod_pic": img.group(1) if img else "",
                        "vod_remarks": remarks})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get("/explore?page=1")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/explore?page=1", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        if tid == "new": path = "/explore/new?page=%d" % pg
        elif str(tid).startswith("q:"):
            path = "/search?q=%s&page=%d" % (urllib.parse.quote(str(tid)[2:]), pg)
        else: path = "/explore?page=%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("\u65e0\u5185\u5bb9")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "\u52a0\u8f7d\u5931\u8d25: %s" % e,
                              "vod_pic": "", "vod_remarks": "\u91cd\u8bd5"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _album(self, aid):
        page = self._get("/a/" + urllib.parse.quote(str(aid)), time.time() + 12)
        title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
        name = html.unescape(title.group(1)).strip() if title else str(aid)
        pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
        eps = []
        for vm in re.finditer(r'<video[^>]*poster="([^"]*)"[^>]*>\s*<source src="([^"]+)"', page, re.S):
            eps.append((vm.group(2), vm.group(1)))
        if not eps:
            for sm in re.finditer(r'<source src="([^"]+\.mp4[^"]*)"', page):
                eps.append((sm.group(1), ""))
        durs = re.findall(r'class="duration"[^>]*>([^<]+)<', page)
        return name, (pic.group(1) if pic else ""), eps, durs

    def detailContent(self, ids):
        aid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            name, pic, eps, durs = self._album(aid)
            if BAD.search(name): raise IOError("\u5df2\u8fc7\u6ee4")
            if not eps: raise IOError("\u65e0\u89c6\u9891")
            play = "#".join(
                "%s$%s:%d" % (("\u7b2c%d\u96c6 %s" % (i + 1, durs[i].strip())) if i < len(durs)
                              else "\u7b2c%d\u96c6" % (i + 1), aid, i)
                for i in range(len(eps)))
            vod = {"vod_id": aid, "vod_name": name,
                   "vod_pic": pic or (eps[0][1] if eps else ""),
                   "vod_remarks": "%d\u96c6 720p" % len(eps),
                   "vod_play_from": "Erome",
                   "vod_play_url": play,
                   "vod_content": name}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": aid, "vod_name": "\u52a0\u8f7d\u5931\u8d25: %s" % e, "vod_pic": "",
                              "vod_play_from": "Erome", "vod_play_url": "\u91cd\u8bd5$" + str(aid) + ":0"}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search?q=%s&page=%d" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "\u641c\u7d22\u5931\u8d25: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        aid, _, idx = str(id).partition(":")
        try:
            name, pic, eps, durs = self._album(aid)
            i = int(idx or 0)
            if i >= len(eps): raise IOError("\u65e0\u6b64\u96c6")
            return {"parse": 0, "playUrl": "", "url": eps[i][0],
                    "header": {"User-Agent": UA, "Referer": self.host + "/a/" + aid}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + "/a/" + aid,
                    "header": {"User-Agent": UA}, "msg": "\u89e3\u6790\u5931\u8d25: %s" % e}
