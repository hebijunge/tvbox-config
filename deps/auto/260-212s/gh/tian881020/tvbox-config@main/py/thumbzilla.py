# -*- coding: utf-8 -*-
"""
Thumbzilla新源 thumbzilla.py (在线源写法, 2026-12-17 recon侦查+实测)
实测: www.thumbzilla.com SSR; 首页 /?page=N (48条), 栏目 /category/<slug>/?page=N (31条/页),
 热门 /most_viewed/?page=N, 搜索 /search/?query=<词>&page=N (31条/页,翻页id不重叠);
 卡片 article[data-video-id] aria-label标题, img data-src封面(pix-cdn77.ypncdn.com真图),
 .video-duration时长; 详情 /watch/<id>/ 内 mediaDefinitions(hls/mp4两入口
 /media/hls/?s= /media/mp4/?s=, GET返回JSON清晰度列表, 取最高quality的master.m3u8,
 签名时效播放时现取; master->variant->ts分片206, mp4 Range206均实测通)。
未成年/偷拍/乱伦/强奸分类与标题过滤(不收stepfantasy/college栏目); 首页快照秒开+后台刷新; 手机规格5s/12s。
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
    class BaseSpider(object):
        pass

HOST = "https://www.thumbzilla.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|incest|step\s?-?\s?(mom|dad|sis|bro|mother|father|sister|brother)|"
                 r"step-?fantasy|daughter|sister|brother|babysitter|hidden|spy ?cam|voyeur|rape|forced|"
                 r"sleeping|passed out|萝莉|少女|学生|乱伦|偷拍|未成年|强奸", re.I)
# (tid, 栏目名) tid: home/most/cat:<slug>; slug均实测200有卡
CATS = [('home', '最新'), ('most', '热门'),
        ('cat:japanese', '日本'), ('cat:asian', '亚洲'), ('cat:amateur', '素人'),
        ('cat:milf', '熟女'), ('cat:lesbian', 'Lesbian'), ('cat:anal', 'Anal'),
        ('cat:bigtits', 'Big Tits'), ('cat:bigass', 'Big Ass'), ('cat:pov', 'POV'),
        ('cat:creampie', 'Creampie'), ('cat:hardcore', 'Hardcore'), ('cat:threesome', 'Threesome'),
        ('cat:orgy', 'Orgy'), ('cat:cosplay', 'Cosplay'), ('cat:bbw', 'BBW'),
        ('cat:ebony', 'Ebony'), ('cat:brazilian', 'Brazilian'), ('cat:french', 'French'),
        ('cat:feet', 'Feet'), ('cat:fingering', 'Fingering'), ('cat:fisting', 'Fisting'),
        ('cat:handjob', 'Handjob'), ('cat:bukkake', 'Bukkake'), ('cat:femaleorgasm', 'Female Orgasm'),
        ('cat:small-tits', 'Small Tits'), ('cat:bigdick', 'Big Dick'), ('cat:toys', 'Toys'),
        ('cat:webcam', 'Webcam'), ('cat:reality', 'Reality'), ('cat:party', 'Party'),
        ('cat:funny', 'Funny'), ('cat:parody', 'Parody'), ('cat:popular-with-women', 'Popular With Women'),
        ('cat:pussy-licking', 'Pussy Licking'), ('cat:cuckold', 'Cuckold')]
SNAP_B64 = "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"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "Thumbzilla"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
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
                if "/media/" not in url and (len(text) < 3000 or
                        ("data-video-id" not in text and "mediaDefinitions" not in text)):
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<article[^>]+data-video-id="(\d+)"[^>]*>(.*?)</article>', page, re.S):
            vid, b = "/watch/" + m.group(1) + "/", m.group(2)
            if vid in seen: continue
            seen.add(vid)
            t = re.search(r'video-title-text[^>]*>\s*<span>([^<]+)</span>', b)
            if not t:
                t = re.search(r'aria-label="([^"]+)"', m.group(0))
            name = html.unescape(t.group(1)).strip() if t else vid
            if BAD.search(name): continue
            img = re.search(r'<img[^>]+data-src="([^"]+)"', b)
            dur = re.search(r'video-duration[^>]*>\s*<span>\s*([\d:]+)\s*</span>', b)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": html.unescape(img.group(1)) if img else "",
                        "vod_remarks": dur.group(1) if dur else ""})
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
            try: self._get("/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _cat_path(self, tid, pg):
        tid = str(tid or "home")
        if tid == "most":
            base = "/most_viewed/"
        elif tid.startswith("cat:"):
            base = "/category/" + tid[4:] + "/"
        else:
            base = "/"
        return base if pg <= 1 else base + "?page=" + str(pg)

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        try:
            lst = self._cards(self._get(self._cat_path(tid, pg), time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _media_defs(self, page):
        m = re.search(r'"mediaDefinitions":(\[.*?\])\s*[,}]', page, re.S)
        if not m: return []
        try:
            return json.loads(m.group(1).replace("\\/", "/"))
        except Exception:
            return []

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(vid, time.time() + 12)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            tit = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(tit.group(1)).strip() if tit else vid
            if BAD.search(name): raise IOError("已过滤")
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": html.unescape(pic.group(1)) if pic else "",
                   "vod_remarks": "HLS" if self._media_defs(page) else "",
                   "vod_play_from": "Thumbzilla",
                   "vod_play_url": "播放$" + vid,
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "Thumbzilla", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            p = "/search/?query=" + urllib.parse.quote(key)
            if pg > 1: p += "&page=" + str(pg)
            lst = self._cards(self._get(p, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def _resolve(self, entry_url, deadline):
        """GET /media/hls|mp4/?s= 返回JSON清晰度列表, 取最高quality"""
        text = self._get(entry_url, deadline)
        lst = json.loads(text.replace("\\/", "/"))
        lst = [x for x in lst if x.get("videoUrl")]
        if not lst: raise IOError("无播放地址")
        def q(x):
            try: return int(x.get("quality") or 0)
            except Exception: return 0
        return max(lst, key=q)["videoUrl"]

    def playerContent(self, flag, id, vipFlags):
        try:
            deadline = time.time() + 12
            page = self._get(id, deadline)
            defs = self._media_defs(page)
            if not defs: raise IOError("无播放地址")
            defs.sort(key=lambda d: 0 if d.get("format") == "hls" else 1)
            url, last = "", None
            for d in defs:
                try:
                    url = self._resolve(d["videoUrl"], deadline)
                    break
                except Exception as e:
                    last = e
            if not url: raise last or IOError("无播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
