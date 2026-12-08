# 9l制片厂 (https://knj-xzye-m8x.lewhh-8s902.cc/xsp/)
# 苹果CMS站: 首页/xsp/ 取分类, /vodtype/{id}/page/{pg}/ 列表(24/页),
# /voddetail/{id}/ 详情, /vodplay/{id}-1-1/ 取 player_aaaa.url 直链 m3u8.

import json
import re
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


_UNESCAPE_MAP = {
    "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"',
    "&#39;": "'", "&apos;": "'", "&nbsp;": " ",
}


def _unescape(s):
    if not s:
        return ""
    for k, v in _UNESCAPE_MAP.items():
        s = s.replace(k, v)
    s = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))), s)
    s = re.sub(r"&#x([0-9a-fA-F]+);", lambda m: chr(int(m.group(1), 16)), s)
    return s


_PAGE_SIZE = 24


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.site_url = "https://knj-xzye-m8x.lewhh-8s902.cc"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Redmi K70) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
            "Referer": self.site_url + "/xsp/",
        }
        self._last_req = 0.0

    def init(self, extend=""):
        if extend:
            try:
                cfg = json.loads(extend)
                if isinstance(cfg, dict) and cfg.get("host"):
                    self.site_url = cfg["host"].rstrip("/")
                    self.headers["Referer"] = self.site_url + "/xsp/"
            except Exception:
                pass

    # ---------- 网络 ----------
    def _fetch(self, url, timeout=12, must_contain=None):
        now = time.time()
        dt = now - self._last_req
        if dt < 0.5:
            time.sleep(0.5 - dt)
        last = {"success": False, "text": ""}
        for _ in range(3):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                resp = urllib.request.urlopen(req, timeout=timeout)
                raw = resp.read()
                text = None
                for cs in ("utf-8", "gbk", "gb2312"):
                    try:
                        text = raw.decode(cs)
                        break
                    except Exception:
                        continue
                if text is None:
                    text = raw.decode("utf-8", "ignore")
                self._last_req = time.time()
                if must_contain and must_contain not in text:
                    last = {"success": False, "text": text}
                    continue
                return {"success": True, "text": text}
            except Exception as e:
                last = {"success": False, "text": str(e)}
                time.sleep(0.5)
        return last

    # ---------- 首页 ----------
    def homeContent(self, filter):
        return {"class": [
            {"type_id": "45", "type_name": "視頻一区"},
            {"type_id": "51", "type_name": "精品日韩"},
            {"type_id": "49", "type_name": "国产精品"},
            {"type_id": "50", "type_name": "日韩无码"},
            {"type_id": "52", "type_name": "中文字幕"},
            {"type_id": "53", "type_name": "欧美极品"},
            {"type_id": "54", "type_name": "动漫精品"},
            {"type_id": "55", "type_name": "强奸乱伦"},
            {"type_id": "56", "type_name": "成人AI短剧"},
            {"type_id": "46", "type_name": "視頻二区"},
            {"type_id": "57", "type_name": "偷拍偷窥"},
            {"type_id": "61", "type_name": "性感人妻"},
            {"type_id": "64", "type_name": "主播秀色"},
            {"type_id": "63", "type_name": "制服诱惑"},
            {"type_id": "62", "type_name": "三级伦理"},
            {"type_id": "58", "type_name": "童颜巨乳"},
            {"type_id": "517", "type_name": "明星换脸"},
            {"type_id": "59", "type_name": "女优明星"},
            {"type_id": "47", "type_name": "視頻三区"},
            {"type_id": "66", "type_name": "极品媚黑"},
            {"type_id": "68", "type_name": "剧情解说"},
            {"type_id": "71", "type_name": "网曝黑料"},
            {"type_id": "73", "type_name": "萝莉少女"},
            {"type_id": "70", "type_name": "同性世界"},
            {"type_id": "69", "type_name": "制服诱惑2"},
            {"type_id": "67", "type_name": "网曝吃瓜"},
            {"type_id": "72", "type_name": "门事件"},
            {"type_id": "202", "type_name": "麻豆传媒"},
            {"type_id": "205", "type_name": "天美传媒"},
            {"type_id": "206", "type_name": "果冻传媒"},
            {"type_id": "207", "type_name": "91制片厂"},
            {"type_id": "208", "type_name": "蜜桃传媒"},
            {"type_id": "209", "type_name": "精东影业"},
            {"type_id": "210", "type_name": "皇家华人"},
            {"type_id": "223", "type_name": "星空传媒"},
        ], "filters": {}}

    def homeVideoContent(self):
        return {"list": self._parse_list(self.site_url + "/xsp/")}

    # ---------- 列表 ----------
    def _parse_list(self, url):
        r = self._fetch(url, must_contain="voddetail")
        if not r["success"]:
            return []
        html = r["text"]
        items = []
        # <a class="thumbnail" href="/voddetail/ID/"><img src="COVER" alt="TITLE"
        for m in re.finditer(
                r'<a[^>]*class="thumbnail"[^>]*href="(/voddetail/(\d+)/)"[^>]*>'
                r'\s*<img[^>]*src="([^"]+)"[^>]*alt="([^"]*)"',
                html):
            href, vid, cover, title = m.groups()
            title = _unescape(title).strip()
            if not title:
                continue
            if cover.startswith("//"):
                cover = "https:" + cover
            elif cover.startswith("/"):
                cover = self.site_url + cover
            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": cover,
                "vod_remarks": "",
            })
        return items

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        url = "%s/vodtype/%s/page/%d/" % (self.site_url, tid, pg)
        items = self._parse_list(url)
        # 有数字页码扫最大页, 无则按卡片数启发式
        r = self._fetch(url)
        pagecount = 0
        if r["success"]:
            pages = re.findall(r'/vodtype/%s/page/(\d+)/' % tid, r["text"])
            if pages:
                pagecount = max(map(int, pages))
        if pagecount == 0:
            pagecount = pg + 1 if len(items) >= _PAGE_SIZE else pg
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": 90,
                "total": 999999}

    # ---------- 详情 ----------
    def detailContent(self, array):
        vid = str(array[0])
        url = "%s/voddetail/%s/" % (self.site_url, vid)
        r = self._fetch(url, must_contain="vodplay")
        vod = {"vod_id": vid, "vod_name": "", "vod_pic": "",
               "vod_content": "", "vod_play_from": "9l",
               "vod_play_url": ""}
        if not r["success"]:
            return {"list": [vod]}
        html = r["text"]
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        if m:
            vod["vod_name"] = _unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        m = re.search(r'<img[^>]*class="[^"]*detail[^"]*"[^>]*src="([^"]+)"', html)
        if not m:
            m = re.search(r'href="/voddetail/%s/"[^>]*>.*?<img[^>]*src="([^"]+)"' % vid,
                          html, re.S)
        if m:
            pic = m.group(1)
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.site_url + pic
            vod["vod_pic"] = pic
        m = re.search(r'<div[^>]*class="[^"]*content[^"]*"[^>]*>(.*?)</div>',
                      html, re.S)
        if m:
            vod["vod_content"] = _unescape(
                re.sub(r"<[^>]+>", "", m.group(1))).strip()[:500]
        # 播放线路: /vodplay/ID-1-1/
        plays = re.findall(r'href="(/vodplay/%s-\d+-\d+/)"' % vid, html)
        if plays:
            vod["vod_play_url"] = "播放$" + plays[0]
        return {"list": [vod]}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        # id 是 /vodplay/xxx/ 路径
        path = id if id.startswith("/") else "/" + id
        url = self.site_url + path
        r = self._fetch(url, must_contain="player_aaaa")
        play_url = ""
        if r["success"]:
            m = re.search(r'var player_aaaa=(\{.*?\})</script>', r["text"], re.S)
            if m:
                try:
                    info = json.loads(m.group(1))
                    play_url = info.get("url", "")
                except Exception:
                    pass
            if not play_url:
                m = re.search(r'"url":"(https?:[^"]+?\.m3u8[^"]*)"', r["text"])
                if m:
                    play_url = m.group(1).replace("\\/", "/")
        return {"parse": 0, "playUrl": "", "url": play_url,
                "header": {"User-Agent": self.headers["User-Agent"],
                           "Referer": url}}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        url = "%s/vodsearch/%s/page/%d/" % (
            self.site_url, urllib.parse.quote(key), pg)
        items = self._parse_list(url)
        pagecount = pg + 1 if len(items) >= _PAGE_SIZE else pg
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": 90,
                "total": 999999}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [500, "text/plain", b""]
