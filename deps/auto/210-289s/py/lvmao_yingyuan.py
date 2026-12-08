# -*- coding: utf-8 -*-
# Lvmao影院 https://www.0x6vgg.vip/ (2026-10-10)
# 前后端分离站：
#  分类：/category/{tid}/，实测只有 5 个有效（1=大陆 2=日韩 3=欧美 4=动画 5=三级），6+ 跳首页
#  翻页：/category/{tid}/page/{pg}/
#  列表：卡片 <a href="/vd/{id}/">，封面 data-src（懒加载）
#  详情：/vd/{id}/，#player-wrap 的 data-m3u8 属性（data-mp4 备用）
#  播放：m3u8 直链
#  搜索：/search/{kw}/（单页）
#  首页推荐：/json/recommend/rmd_{1-200}.json

import re
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    def init(self, extend=""):
        self.site_url = "https://www.0x6vgg.vip"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": self.site_url + "/",
        }
        try:
            if extend:
                import json
                ex = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(ex, dict) and ex.get("host"):
                    self.site_url = ex["host"].rstrip("/")
                    self.headers["Referer"] = self.site_url + "/"
        except Exception:
            pass

    def getName(self):
        return "Lvmao影院"

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return u.endswith(".m3u8") or ".m3u8?" in u or u.endswith(".mp4")

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _fetch(self, url, timeout=10):
        for _ in range(2):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")
            except Exception:
                time.sleep(0.5)
        return ""

    def _parse_cards(self, html):
        result = []
        seen = set()
        # 属性可能无引号，不能强制要求引号
        for m in re.finditer(r'<a[^>]*href=["\']?(/vd/(\d+)/?)["\']?[^>]*class=["\']?[^"\']*card[^"\']*["\']?', html):
            href, vid = m.group(1), m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            block = html[m.start():m.start() + 2000]
            pic = re.search(r'data-src=["\']?([^"\'\s>]+)', block)
            if not pic:
                pic = re.search(r'<img[^>]*src=["\']?([^"\'\s>]+)', block)
            title = re.search(r'class=["\']?card-title["\']?[^>]*>([^<]+)<', block)
            if not title:
                title = re.search(r'alt=["\']?([^"\'<>]+)', block)
            result.append({
                "vod_id": href,
                "vod_name": title.group(1).strip() if title else "",
                "vod_pic": pic.group(1) if pic else "",
                "vod_remarks": "",
            })
        return result

    def homeContent(self, filter):
        return {"class": [
            {"type_id": "1", "type_name": "大陆"},
            {"type_id": "2", "type_name": "日韩"},
            {"type_id": "3", "type_name": "欧美"},
            {"type_id": "4", "type_name": "动画"},
            {"type_id": "5", "type_name": "三级"},
        ], "filters": {}}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        if pg <= 1:
            url = "%s/category/%s/" % (self.site_url, tid)
        else:
            url = "%s/category/%s/page/%d/" % (self.site_url, tid, pg)
        html = self._fetch(url)
        cards = self._parse_cards(html)
        pgcount = pg + 1 if len(cards) >= 20 else pg
        return {"list": cards, "page": pg, "pagecount": pgcount, "limit": 20, "total": 0}

    def detailContent(self, ids):
        href = ids[0]
        url = href if href.startswith("http") else self.site_url + href
        html = self._fetch(url)
        title = re.search(r"<title>([^<]+)</title>", html)
        # 优先 data-m3u8（属性可能无引号）
        m3u8 = re.search(r'data-m3u8=["\']?([^"\'\s>]+)', html)
        mp4 = re.search(r'data-mp4=["\']?([^"\'\s>]+)', html)
        play_url = ""
        if m3u8:
            play_url = m3u8.group(1)
        elif mp4:
            play_url = mp4.group(1)
        pic = re.search(r'data-src=["\']?([^"\'\s>]+)', html)
        name = title.group(1).split(" - ")[0].strip() if title else ""
        return {"list": [{
            "vod_id": href,
            "vod_name": name,
            "vod_pic": pic.group(1) if pic else "",
            "vod_play_from": "在线播放",
            "vod_play_url": "正片$" + play_url if play_url else "",
        }]}

    def playerContent(self, flag, id, vipFlags):
        url = id.strip()
        header = {"User-Agent": self.headers["User-Agent"], "Referer": self.site_url + "/"}
        return {"parse": 0, "url": url, "header": header}

    def searchContent(self, key, quick, pg="1"):
        url = "%s/search/%s/" % (self.site_url, urllib.parse.quote(key))
        html = self._fetch(url)
        cards = self._parse_cards(html)
        return {"list": cards, "page": 1, "pagecount": 1, "limit": 20, "total": len(cards)}

    def localProxy(self, params):
        return [200, "text/plain; charset=utf-8", b""]


if __name__ == "__main__":
    sp = Spider()
    sp.init()
    hc = sp.homeContent(None)
    print("分类: %d" % len(hc["class"]))
    assert len(hc["class"]) == 5
    c = sp.categoryContent("1", 1, None, None)
    print("列表: %d 条" % len(c["list"]))
    assert len(c["list"]) > 0, "列表空"
    print("首条:", c["list"][0]["vod_name"][:30])
    d = sp.detailContent([c["list"][0]["vod_id"]])
    v = d["list"][0]
    print("详情:", v["vod_name"][:30])
    assert v["vod_play_url"], "无播放地址"
    print("播放:", v["vod_play_url"].split("$", 1)[1][:70])
    print("ALL PASS")
