# -*- coding: utf-8 -*-
# 撸鸡宝典 https://lujibaodian4.138009.xyz/文明和谐/
# 采集 API: api.22999999.xyz/caijiapi.php?ac=list, 直接返回 m3u8
# 实测 2026-10-11: 43 分类, 每页 20 条, vod_play_url 自带 HD$m3u8
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

import json
import urllib.parse
import urllib.request


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__() if hasattr(super(Spider, self), "__init__") else None
        self.api = "https://api.22999999.xyz/caijiapi.php"
        self.headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13; Redmi K70) AppleWebKit/537.36"}

    def init(self, extend=""):
        pass

    def homeContent(self, filter):
        cats = [
            ("国产厂牌", "1"), ("SM调教", "2"), ("强奸迷奸", "3"),
            ("主播网红", "7"), ("自拍偷拍", "8"), ("素人特摄", "9"),
            ("无码高清", "10"), ("经典有码", "11"), ("性感网红", "12"),
            ("学生萝莉", "14"), ("国产精选", "17"), ("中文字幕", "20"),
            ("口交自慰", "21"), ("AI换脸", "25"), ("mini传媒", "73"),
            ("日韩精品", "80"), ("国产主播", "81"), ("强奸乱伦", "82"),
            ("人妻系列", "83"), ("巨乳尤物", "85"), ("自慰系列", "86"),
            ("群P换妻", "88"), ("制服诱惑", "90"), ("日韩无码", "91"),
            ("口交视频", "92"), ("成人动漫", "94"), ("颜值正义", "95"),
            ("颜射系列", "96"), ("吃瓜黑料", "97"), ("SM重味", "98"),
            ("直播裸聊", "99"), ("酒店探花", "100"), ("国产传媒", "101"),
            ("欧美劲爆", "102"), ("反差母狗", "103"), ("熟女少妇", "105"),
            ("伦理影片", "107"), ("撸管必看", "108"), ("学生空姐", "109"),
            ("野战车震", "111"), ("家庭乱伦", "112"), ("偷情少妇", "113"),
            ("百合女同", "114"),
        ]
        return {"class": [{"type_id": c[1], "type_name": c[0]} for c in cats]}

    def _api(self, t="", pg=1, wd=""):
        url = "%s?ac=list&t=%s&pg=%d&wd=%s" % (self.api, t, pg, urllib.parse.quote(wd))
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return {}

    def _to_vod(self, v):
        return {"vod_id": str(v.get("vod_id", "")),
                "vod_name": v.get("vod_name", ""),
                "vod_pic": v.get("vod_pic", ""),
                "vod_remarks": v.get("vod_remarks") or v.get("vod_duration") or ""}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        d = self._api(t=tid, pg=pg)
        vods = [self._to_vod(v) for v in d.get("list", [])]
        return {"list": vods, "page": pg, "pagecount": int(d.get("pagecount", pg)),
                "limit": 20, "total": int(d.get("total", 0))}

    def detailContent(self, ids):
        vid = ids[0]
        d = self._api(pg=1, wd="")
        # 用 ac=detail 取详情 (按文档)
        try:
            url = "%s?ac=detail&ids=%s" % (self.api, vid)
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=10) as r:
                dd = json.loads(r.read().decode("utf-8"))
            lst = dd.get("list", [])
            if lst:
                v = lst[0]
                play = v.get("vod_play_url", "")
                vod = self._to_vod(v)
                vod["vod_play_from"] = "撸鸡宝典"
                vod["vod_play_url"] = play
                return {"list": [vod]}
        except Exception:
            pass
        return {"list": [{"vod_id": vid, "vod_name": "视频" + vid, "vod_pic": "",
                          "vod_play_from": "撸鸡宝典", "vod_play_url": ""}]}

    def playerContent(self, flag, id, vipFlags):
        parts = id.split("$")
        play_url = parts[-1] if len(parts) > 1 else id
        if not play_url.startswith("http"):
            # 只有 vod_id, 取详情
            d = self.detailContent([parts[0]])
            purl = d["list"][0].get("vod_play_url", "")
            pp = purl.split("$")
            play_url = pp[-1] if len(pp) > 1 else purl
        if not play_url.startswith("http"):
            return {"parse": 1, "playUrl": "", "url": id, "header": {}}
        return {"parse": 0, "playUrl": "", "url": play_url, "header": self.headers}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        d = self._api(pg=pg, wd=key)
        vods = [self._to_vod(v) for v in d.get("list", [])]
        return {"list": vods, "page": pg, "pagecount": int(d.get("pagecount", pg))}

    def homeVideoContent(self):
        d = self._api(pg=1)
        return {"list": [self._to_vod(v) for v in d.get("list", [])[:20]]}

    def isVideoFormat(self, url):
        return url.startswith("http")

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [200, "text/plain", b""]


if __name__ == "__main__":
    ok = True
    def check(name, cond):
        global ok
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            ok = False
    sp = Spider()
    check("home", len(sp.homeContent(None)["class"]) == 43)
    c = sp.categoryContent("1", 1, None, None)
    check("category", len(c["list"]) > 0 and c["pagecount"] > 1)
    vid = c["list"][0]["vod_id"]
    d = sp.detailContent([vid])
    check("detail", ".m3u8" in d["list"][0].get("vod_play_url", ""))
    p = sp.playerContent("x", d["list"][0]["vod_play_url"], None)
    check("player", p["url"].startswith("http"))
    s = sp.searchContent("国产", False, "1")
    check("search", len(s["list"]) > 0)
    print("ALL PASS" if ok else "SOME FAIL")
