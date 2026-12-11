# -*- coding: utf-8 -*-
# TG交流群 https://t.me/hshsjk9

import re
import json
import base64
import urllib.parse
import urllib.request


class Spider:
    HOST = "https://xingseba7.mom"
    CATS = [("151", "日韩无码"), ("152", "国产主播"), ("155", "成人动漫"), ("160", "制服诱惑"), ("162", "AV明星"), ("167", "自慰系列"), ("168", "教师学生"), ("181", "SM调教"), ("153", "日韩精品"), ("156", "自拍偷拍"), ("166", "口交视频"), ("179", "国产传媒"), ("184", "学生空姐"), ("186", "偷情少妇"), ("154", "欧美劲爆"), ("157", "伦理影片"), ("158", "中文字幕"), ("159", "人妻系列"), ("163", "SM重味"), ("164", "巨乳尤物"), ("165", "颜射系列"), ("169", "群P换妻"), ("175", "反差母狗"), ("180", "野战车震"), ("170", "AI换脸"), ("172", "吃瓜黑料"), ("173", "酒店探花"), ("174", "直播裸聊"), ("177", "熟女少妇"), ("185", "撸管必看")]

    def __init__(self):
        self.host = self.HOST
        self.header = {"User-Agent": "Mozilla/5.0 (Linux; Android 13; SM-S9080) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"}
        try:
            import requests
            self.s = requests.Session()
            self.s.headers.update(self.header)
        except Exception:
            self.s = None
        self.session = self.s
        self.sess = self.s

    def getName(self):
        return "杏色吧"

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(url) and (".m3u8" in url or ".mp4" in url)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def action(self, action):
        return ""

    def getProxyUrl(self):
        return "http://127.0.0.1:9978/proxy?do=py"

    def localProxy(self, param):
        try:
            url = (param or {}).get("url", "")
            if not url:
                return [404, "text/plain", b""]
            req = urllib.request.Request(url, headers=dict(self.header))
            with urllib.request.urlopen(req, timeout=20) as r:
                return [200, r.headers.get_content_type() or "application/octet-stream", r.read()]
        except Exception:
            return [404, "text/plain", b""]

    def init(self, extend=""):
        pass

    def _u(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.host + url
        return url

    def _get(self, url, timeout=25):
        if self.s is not None:
            try:
                r = self.s.get(url, headers=self.header, timeout=timeout)
                if r.encoding is None or r.encoding.lower() in ("iso-8859-1", "ascii"):
                    r.encoding = "utf-8"
                return r.text or ""
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=dict(self.header))
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            return ""

    def _items(self, html):
        out = []
        seen = set()
        for block in re.split(r'<article class="gclm-card">', html or "")[1:]:
            try:
                m = re.search(r'class="gclm-card-link" href="/index\.php/vod/detail/id/(\d+)\.html"', block)
                if not m:
                    continue
                vid = m.group(1)
                if vid in seen:
                    continue
                seen.add(vid)
                pic = ""
                pm = re.search(r'<img[^>]+src="([^"]+)"', block)
                if pm:
                    pic = self._u(pm.group(1))
                name = ""
                nm = re.search(r"<h2>([\s\S]*?)</h2>", block)
                if nm:
                    name = re.sub(r"<[^>]+>", "", nm.group(1)).strip()
                if not name:
                    am = re.search(r'<img[^>]+alt="([^"]*)"', block)
                    if am:
                        name = am.group(1).strip()
                out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
            except Exception:
                continue
        return out

    def _pagecount(self, html, pg, got):
        nums = [int(x) for x in re.findall(r"[?&]page=(\d+)", html or "")]
        if nums:
            return max(nums)
        return pg + 1 if got >= 12 else pg

    def homeContent(self, filter=False):
        classes = [{"type_id": tid, "type_name": name} for tid, name in self.CATS]
        html = self._get(self.host + "/index.php/")
        return {"class": classes, "filters": {}, "list": self._items(html)[:36]}

    def homeVideoContent(self):
        html = self._get(self.host + "/index.php/")
        return {"list": self._items(html)[:36]}

    def categoryContent(self, tid, pg, filter=False, extend={}):
        pg = int(pg)
        url = self.host + "/index.php/vod/type/id/%s.html" % tid
        if pg > 1:
            url += "?page=%d" % pg
        html = self._get(url)
        items = self._items(html)
        pc = self._pagecount(html, pg, len(items))
        return {"list": items, "page": pg, "pagecount": pc, "limit": 12, "total": pc * 12}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg)
        url = self.host + "/index.php/vod/search.html?wd=" + urllib.parse.quote(str(key))
        if pg > 1:
            url += "&page=%d" % pg
        html = self._get(url)
        items = self._items(html)
        pc = pg + 1 if len(items) >= 12 else pg
        return {"list": items, "page": pg, "pagecount": pc, "limit": 12, "total": pc * 12}

    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        html = self._get(self.host + "/index.php/vod/detail/id/%s.html" % vid)
        name = ""
        pic = ""
        content = ""
        froms = []
        urls = []
        if html:
            tm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html)
            if tm:
                name = re.sub(r"<[^>]+>", "", tm.group(1)).strip()
            for pm in re.finditer(r'<img[^>]+src="([^"]+)"', html):
                u = pm.group(1)
                if "/imgcache/" in u:
                    pic = self._u(u)
                    break
            if not pic:
                for pm in re.finditer(r'<img[^>]+src="([^"]+)"', html):
                    u = pm.group(1)
                    if ".svg" not in u and "site-brand" not in u:
                        pic = self._u(u)
                        break
            cm = re.search(r'<p class="gclm-description">([\s\S]*?)</p>', html)
            if cm:
                content = re.sub(r"<[^>]+>", "", cm.group(1)).strip()
            for block in re.split(r'<div class="gclm-playline">', html)[1:]:
                hm = re.search(r"<h3>([^<]+)</h3>", block)
                lname = hm.group(1).strip() if hm else "线路"
                eps = []
                seen = set()
                for em in re.finditer(r'href="(/index\.php/vod/play/id/%s/sid/\d+/nid/\d+\.html)"[^>]*>([\s\S]*?)</a>' % re.escape(vid), block):
                    if em.group(1) in seen:
                        continue
                    seen.add(em.group(1))
                    label = re.sub(r"<[^>]+>", "", em.group(2)).replace("▶", "").strip() or "播放"
                    eps.append("%s$%s" % (label, self._u(em.group(1))))
                if eps:
                    froms.append(lname)
                    urls.append("#".join(eps))
        if not urls:
            froms = ["高速线路"]
            urls = ["开始播放$" + self.host + "/index.php/vod/play/id/%s/sid/1/nid/1.html" % vid]
        return {"list": [{"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_actor": "", "vod_director": "", "vod_content": content or name, "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)}]}

    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids or "")
        out = {"parse": 0, "playUrl": "", "url": "", "header": dict(self.header)}
        if not url:
            return out
        if self.isVideoFormat(url):
            out["url"] = url
            return out
        html = self._get(url)
        if html and "player_aaaa" in html:
            try:
                seg = html[html.index("player_aaaa"):]
                seg = seg[seg.index("=") + 1:].strip()
                j, _ = json.JSONDecoder().raw_decode(seg)
                u = str(j.get("url") or "")
                enc = j.get("encrypt")
                if enc == 1:
                    u = urllib.parse.unquote(u)
                elif enc == 2:
                    try:
                        u = urllib.parse.unquote(base64.b64decode(u).decode("utf-8", "ignore"))
                    except Exception:
                        pass
                if u:
                    out["url"] = self._u(u)
                    out["header"]["Referer"] = self.host + "/"
            except Exception:
                pass
        return out
