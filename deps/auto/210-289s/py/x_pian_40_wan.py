# -*- coding: utf-8 -*-
# X片40万
# MacCMS 系(实测 2026-10-13):
#   分类: /index.php/vod/type/id/{tid}/page/{pg}.html
#   卡片: ul.thumbnail-group > li > a.thumbnail[href=/vod/detail/id/{vid}.html]
#         > img.loadi[data-original=真封面] + .video-info h5 a(标题)
#   详情: /index.php/vod/detail/id/{vid}.html
#         (<title>{片名}剧情介绍--{站名}</title>, 首个 data-original=主封面)
#   播放: /index.php/vod/play/id/{vid}/sid/{s}/nid/{n}.html
#         player_aaaa JSON(大括号计数截取), encrypt=0 明文 url
#   搜索: /index.php/vod/search/page/{pg}/wd/{kw}.html
import gzip
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


def _unescape(s):
    if not s:
        return ""
    for k, v in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")):
        s = s.replace(k, v)
    return s.strip()


_CATS = [
    ("29", "高清精品视频3区"), ("30", "高清精品视频1区"),
    ("49", "精品推荐"), ("50", "直播做爱"),
    ("51", "欧美精品"), ("54", "偷拍自拍"),
    ("55", "网曝流出"), ("56", "同性恋"),
    ("57", "国产探花"), ("58", "人妻熟女"),
    ("59", "SM调教"), ("60", "制服诱惑"),
    ("61", "麻豆诱惑"), ("62", "乱伦实录"),
    ("63", "换脸明星"), ("64", "主播做爱"),
    ("65", "传媒出品"), ("66", "探花约炮"),
    ("67", "自拍短视频"), ("68", "欧美精品"),
    ("69", "动漫"), ("70", "女同性恋"),
    ("71", "男同性恋"), ("73", "黑料网爆"),
    ("74", "高清做爱"), ("75", "调教SM"),
    ("76", "AI换脸"), ("77", "国产精品"),
    ("92", "高清精品视频2区"), ("94", "网曝黑料"),
    ("95", "国产视频"), ("96", "国产主播"),
    ("97", "国产传媒"), ("98", "女同性恋"),
    ("99", "网红头条"), ("100", "明星换脸"),
    ("101", "抖阴视频"), ("102", "激情动漫"),
    ("103", "SM调教"), ("104", "韩国主播"),
    ("105", "VR视角"), ("106", "人妖系列"),
    ("107", "中文字幕"), ("108", "日本有码"),
    ("109", "日本无码"), ("110", "欧美无码"),
    ("111", "女优明星"), ("112", "强奸乱伦"),
    ("113", "萝莉少女"), ("114", "伦理三级"),
    ("115", "制服诱惑"), ("116", "AV解说"),
]


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.site_url = "https://nugjyr.xp40w6601.top"
        self.path_prefix = "/40wxp"
        self._cj = CookieJar()
        self._ctx = ssl.create_default_context()
        self._ctx.check_hostname = False
        self._ctx.verify_mode = ssl.CERT_NONE
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Redmi K70) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
            # 必须带, 否则命中 CDN 缓存的坏变体(不带头的压缩乱码)
            "Accept-Encoding": "gzip",
        }

    def _base(self):
        return self.site_url.rstrip("/") + self.path_prefix

    def init(self, extend=""):
        if extend:
            try:
                cfg = json.loads(extend)
                if isinstance(cfg, dict):
                    if cfg.get("host"):
                        self.site_url = cfg["host"].rstrip("/")
                    if cfg.get("prefix"):
                        self.path_prefix = cfg["prefix"]
            except Exception:
                pass
        self.headers["Referer"] = self._base() + "/"

    def getName(self):
        return "X片40万"

    # ---------- 网络 ----------
    def _fetch(self, url, timeout=15):
        for _ in range(2):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                opener = urllib.request.build_opener(
                    urllib.request.HTTPCookieProcessor(self._cj),
                    urllib.request.HTTPSHandler(context=self._ctx))
                resp = opener.open(req, timeout=timeout)
                raw = resp.read()
                # 服务端有时 gzip 不带 Content-Encoding 头, 按魔数兜底
                if raw[:2] == b"\x1f\x8b":
                    try:
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                elif "gzip" in resp.headers.get("Content-Encoding", ""):
                    try:
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                try:
                    return raw.decode("utf-8")
                except Exception:
                    return raw.decode("gbk", "ignore")
            except Exception:
                time.sleep(0.5)
        return ""

    # ---------- 解析 ----------
    def _parse_list(self, html):
        out = []
        for part in html.split("<li>")[1:]:
            m = re.search(r'href="[^"]*?/vod/detail/id/(\d+)\.html"', part)
            if not m:
                continue
            vid = m.group(1)
            img = re.search(
                r'<img[^>]+data-original="([^"]+)"', part)
            if not img:
                img = re.search(r'<img[^>]+src="([^"]+)"', part)
            pic = img.group(1) if img else ""
            if "loading.svg" in pic:
                pic = ""
            elif pic.startswith("/"):
                pic = self.site_url.rstrip("/") + pic
            title = re.search(
                r"<h5>.*?<a[^>]*>(.*?)</a>", part, re.S)
            name = _unescape(re.sub(r"<[^>]+>", "", title.group(1))) if title else ""
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": pic, "vod_remarks": ""})
            if "</ul>" in part and "thumbnail-group" not in part:
                pass
        # 去重(缩略图与标题各带一个链接)
        seen, uniq = set(), []
        for v in out:
            if v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                uniq.append(v)
        return uniq

    def _pagecount(self, html, pg, pat):
        pages = re.findall(pat, html)
        if pages:
            return max(int(x) for x in pages)
        return pg

    def _player_aaaa(self, html):
        i = html.find("player_aaaa")
        if i < 0:
            return None
        j = html.find("{", i)
        if j < 0:
            return None
        depth = 0
        for k in range(j, min(j + 20000, len(html))):
            c = html[k]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(html[j:k + 1])
                    except Exception:
                        return None
        return None

    # ---------- TVBox 接口 ----------
    def homeContent(self, filter):
        return {"class": [{"type_id": t, "type_name": n} for t, n in _CATS],
                "filters": {}}

    def homeVideoContent(self):
        result = {"list": []}
        html = self._fetch(
            "%s/index.php/vod/type/id/49.html" % self._base())
        for v in self._parse_list(html)[:12]:
            result["list"].append(v)
        return result

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        url = "%s/index.php/vod/type/id/%s/page/%d.html" % (
            self._base(), str(tid), pg)
        html = self._fetch(url)
        items = self._parse_list(html)
        pc = self._pagecount(
            html, pg, r"/vod/type/id/%s/page/(\d+)\.html" % str(tid))
        return {"list": items, "page": pg, "pagecount": pc,
                "limit": 20, "total": pc * 20}

    def detailContent(self, ids):
        vid = re.sub(r"\D", "", str(ids[0]).split("$")[0].split("/")[-1])
        result = {"list": []}
        if not vid:
            return result
        html = self._fetch(
            "%s/index.php/vod/detail/id/%s.html" % (self._base(), vid))
        if not html:
            return result
        name = ""
        m = re.search(r"<title>(.*?)剧情介绍", html, re.S)
        if m:
            name = _unescape(m.group(1))
        pic = ""
        m = re.search(r'data-original="([^"]+)"', html)
        if m:
            pic = m.group(1)
            if pic.startswith("/"):
                pic = self.site_url.rstrip("/") + pic
        plays = sorted(set(re.findall(
            r'href="((?:/40wxp)?/index\.php/vod/play/id/%s/sid/(\d+)/nid/(\d+)\.html)"' % vid,
            html)))
        if not plays:
            return result
        eps = []
        for href, sid, nid in plays:
            purl = href if href.startswith("http") else self.site_url.rstrip("/") + href
            eps.append("第%s集$%s" % (nid, purl))
        play_url = "#".join(eps)
        if len(eps) == 1:
            ep_name = name.replace("$", "＄").replace("#", "﹟") if name else "正片"
            play_url = "%s$%s" % (ep_name, eps[0].split("$", 1)[1])
        result["list"].append({
            "vod_id": vid, "vod_name": name, "vod_pic": pic,
            "vod_play_from": "x40w",
            "vod_play_url": play_url,
        })
        return result

    def playerContent(self, flag, id, vipFlags):
        # App 传的是 $ 后的 url 段(标题已切掉); 兼容完整"标题$url"
        raw = str(id).split("$")[-1]
        if not raw.startswith("http"):
            raw = self.site_url.rstrip("/") + (
                raw if raw.startswith("/") else "/" + raw)
        play_url = ""
        html = self._fetch(raw)
        if html:
            info = self._player_aaaa(html)
            if info:
                url = str(info.get("url", ""))
                if info.get("encrypt", 0) == 0 and url.startswith("http"):
                    play_url = url
                elif url.startswith("http"):
                    play_url = url
        header = {"User-Agent": self.headers["User-Agent"],
                  "Referer": self._base() + "/"}
        if play_url:
            return {"parse": 0, "playUrl": "", "url": play_url,
                    "header": header}
        return {"parse": 1, "playUrl": "", "url": raw, "header": {}}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        result = {"list": [], "page": pg, "pagecount": pg,
                  "limit": 20, "total": 0}
        url = "%s/index.php/vod/search/page/%d/wd/%s.html" % (
            self._base(), pg, urllib.parse.quote(str(key)))
        html = self._fetch(url)
        result["list"] = self._parse_list(html)
        pc = self._pagecount(html, pg, r"/vod/search/page/(\d+)/wd/")
        result["pagecount"] = pc
        result["total"] = pc * 20
        return result

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def isVideoFormat(self, url):
        return ".m3u8" in str(url).lower()

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass


if __name__ == "__main__":
    passed, failed = 0, 0

    def check(name, cond):
        global passed, failed
        if cond:
            passed += 1
            print("PASS " + name)
        else:
            failed += 1
            print("FAIL " + name)

    sp = Spider()
    sp.init()
    hc = sp.homeContent({})
    check("homeContent 52 分类", len(hc["class"]) == 52)
    c1 = sp.categoryContent("30", "1", {}, {})
    check("categoryContent 列表非空", len(c1["list"]) > 0)
    check("categoryContent 封面率",
          sum(1 for v in c1["list"] if v["vod_pic"]) >= len(c1["list"]) * 0.8)
    check("categoryContent 标题率",
          sum(1 for v in c1["list"] if v["vod_name"]) >= len(c1["list"]) * 0.8)
    check("categoryContent 有真实 pagecount", c1["pagecount"] > 1)
    c2 = sp.categoryContent("30", "2", {}, {})
    ids1 = set(v["vod_id"] for v in c1["list"])
    ids2 = set(v["vod_id"] for v in c2["list"])
    check("翻页零重叠", len(ids1 & ids2) == 0 and len(ids2) > 0)
    vid = c1["list"][0]["vod_id"]
    d = sp.detailContent([vid])
    check("detailContent 非空", len(d["list"]) > 0)
    dd = d["list"][0] if d["list"] else {}
    check("detailContent 标题非空", bool(dd.get("vod_name")))
    check("detailContent 有播放地址", bool(dd.get("vod_play_url")))
    ep_id = dd.get("vod_play_url", "").split("#")[0].split("$", 1)[-1]
    p = sp.playerContent(dd.get("vod_play_from"), ep_id, [])
    check("playerContent parse==0", p.get("parse") == 0)
    check("playerContent header 是 dict", isinstance(p.get("header"), dict))
    check("playerContent url 是 m3u8", ".m3u8" in p.get("url", ""))
    s = sp.searchContent("保姆", True, "1")
    check("searchContent 有结果", len(s["list"]) > 0)
    print("----\n%d passed, %d failed" % (passed, failed))
