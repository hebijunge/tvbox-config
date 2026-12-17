# -*- coding: utf-8 -*-
"""
XNXX新源 xnxx2.py (在线源写法, 2026-12-17 recon侦查+实测)
实测: www.xnxx.com SSR; 首页分类JS加载不可用, /best /hits 不稳定;
 栏目走 /search/<tag> 分页 /search/<tag>/<pg-1> (第1页无后缀,36条/页);
 搜索 /search/<词>[/<pg-1>]; 卡片 div#video_<eid>.thumb-block, 封面 img data-src
 (thumb*-cdn77/gcore.xnxx-cdn.com 真图), 标题 .thumb-under a[title], 元数据 .metadata;
 详情 /video-<eid>/_ 内 html5player.setVideoHLS('...hls.m3u8') + setVideoUrlHigh(mp4),
 签名时效播放时现取。未成年/偷拍/乱伦分类与标题过滤; 首页快照秒开+后台刷新; 手机规格5s/12s。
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

HOST = "https://www.xnxx.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|incest|stepmom|stepdad|stepsis|stepbro|"
                 r"daughter|sister|brother|babysitter|hidden|spy cam|voyeur|rape|forced|"
                 r"sleeping|passed out|萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('1080p', '最新高清'), ('japanese', '日本'), ('chinese', '国产'), ('korean', '韩国'), ('asian', '亚洲'), ('amateur', '素人'), ('milf', '熟女'), ('anal', 'Anal'), ('blowjob', 'Blowjob'), ('big-tits', 'Big Tits'), ('pov', 'POV'), ('lesbian', 'Lesbian'), ('threesome', 'Threesome'), ('creampie', 'Creampie'), ('cumshot', 'Cumshot'), ('squirt', 'Squirt'), ('hardcore', 'Hardcore'), ('homemade', 'Homemade'), ('wife', 'Wife'), ('massage', 'Massage'), ('office', 'Office'), ('public', 'Public'), ('outdoor', 'Outdoor'), ('cosplay', 'Cosplay'), ('lingerie', 'Lingerie'), ('stockings', 'Stockings'), ('feet', 'Feet'), ('fetish', 'Fetish'), ('bdsm', 'BDSM'), ('ebony', 'Ebony'), ('latina', 'Latina'), ('indian', 'Indian'), ('arab', 'Arab'), ('russian', 'Russian'), ('french', 'French'), ('german', 'German'), ('italian', 'Italian'), ('brazilian', 'Brazilian'), ('mature', 'Mature'), ('compilation', 'Compilation'), ('vr', 'VR')]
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
    def getName(self): return "XNXX新源"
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
                if 'id="video_' not in text and "/video-" not in path:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<div id="video_([a-z0-9]+)"[^>]*class="thumb-block.*?(?=<div id="video_|</div>\s*<div class="pagination)', page, re.S):
            b = m.group(0)
            vid = "/video-" + m.group(1) + "/_"
            if vid in seen: continue
            seen.add(vid)
            t = re.search(r'thumb-under"><p><a href="[^"]+" title="([^"]*)"', b)
            img = re.search(r'data-src="([^"]+)"', b)
            name = html.unescape(t.group(1)).strip() if t else vid
            if BAD.search(name): continue
            meta = re.search(r'class="metadata">(.*?)</p>', b, re.S)
            rem = re.sub(r"<[^>]+>", " ", meta.group(1)) if meta else ""
            rem = re.sub(r"\s+", " ", html.unescape(rem)).strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": img.group(1) if img else "",
                        "vod_remarks": rem})
        return out

    def _classes(self):
        return [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS]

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
            try: self._get("/search/japanese")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/search/japanese", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _search_path(self, key, pg):
        p = "/search/" + urllib.parse.quote(key)
        return p if pg <= 1 else p + "/" + str(pg - 1)

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        key = str(tid)[4:] if str(tid).startswith("cat:") else "1080p"
        try:
            lst = self._cards(self._get(self._search_path(key, pg), time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _play_urls(self, page):
        hls = re.search(r"setVideoHLS\('([^']+)'", page)
        mp4 = re.search(r"setVideoUrlHigh\('([^']+)'", page)
        return (html.unescape(hls.group(1)) if hls else "",
                html.unescape(mp4.group(1)) if mp4 else "")

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(vid, time.time() + 12)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            tit = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(tit.group(1)).strip() if tit else vid
            hls, mp4 = self._play_urls(page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": "HLS" if hls else "",
                   "vod_play_from": "XNXX",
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
                              "vod_play_from": "XNXX", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            lst = self._cards(self._get(self._search_path(key, pg), time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._get(id, time.time() + 12)
            hls, mp4 = self._play_urls(page)
            url = hls or mp4
            if not url: raise IOError("无播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
