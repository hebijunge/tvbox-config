# coding=utf-8
# UU黄站，TG 模板写法（原文件 UU.py 的 FongMi / net.req 写法已改掉）
# 主站：https://www.uuhz1.buzz，可在 extend 里传 host 换站
# 分类：/index.php/vod/type/id/<分类>/page/<页>.html，每页 20 条
# 详情：/index.php/vod/detail/id/<ID>.html
# 播放页：/index.php/vod/play/id/<ID>/sid/1/nid/1.html，里面 player_aaaa={"url": "...m3u8"}
# 搜索：/index.php/vod/search/page/<页>/wd/<URL编码>.html
import re, html, json, urllib.parse, requests
from base.spider import Spider

DEFAULT_HOST = "https://www.uuhz1.buzz"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
PAGE_SIZE = 20
PLAY_FROM = "蝴蝶专线"

CATEGORIES = [
    {"type_id": "6", "type_name": "国产大制作"}, {"type_id": "7", "type_name": "偷拍自拍"},
    {"type_id": "8", "type_name": "网曝黑料"}, {"type_id": "9", "type_name": "热门大瓜"},
    {"type_id": "10", "type_name": "探花精选"}, {"type_id": "11", "type_name": "自拍偷拍"},
    {"type_id": "12", "type_name": "家庭乱伦"}, {"type_id": "13", "type_name": "日韩精品"},
    {"type_id": "14", "type_name": "日韩无码"}, {"type_id": "15", "type_name": "中文字幕"},
    {"type_id": "16", "type_name": "强奸乱伦"}, {"type_id": "20", "type_name": "国产传媒"},
    {"type_id": "21", "type_name": "制服诱惑"}, {"type_id": "22", "type_name": "女优明星"},
    {"type_id": "23", "type_name": "巨乳尤物"}, {"type_id": "24", "type_name": "教师学生"},
    {"type_id": "25", "type_name": "欧美精品"}, {"type_id": "26", "type_name": "国产主播"},
    {"type_id": "27", "type_name": "AI换脸"}, {"type_id": "28", "type_name": "乱伦毁三观"},
    {"type_id": "29", "type_name": "探花约炮"}, {"type_id": "30", "type_name": "反差母狗"},
    {"type_id": "31", "type_name": "成人动漫"}, {"type_id": "32", "type_name": "百合女同"},
    {"type_id": "42", "type_name": "探花嫖妓"}, {"type_id": "43", "type_name": "国产人妻"},
    {"type_id": "44", "type_name": "AI短剧"}, {"type_id": "45", "type_name": "国产SM"},
    {"type_id": "46", "type_name": "国产丝袜"}, {"type_id": "47", "type_name": "国产乱伦"},
    {"type_id": "48", "type_name": "真实偷拍"}, {"type_id": "49", "type_name": "国产精品"},
]

class Spider(Spider):
    def getName(self): return "UU黄站"
    def init(self, extend=""):
        self.session = requests.Session()
        self.cache = {}
        self.host = DEFAULT_HOST
        self.headers = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "zh-CN,zh;q=0.9", "Referer": DEFAULT_HOST + "/"}
        # extend 里可以传 host：{"host": "https://..."}，或直接传一个网址
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or extend.get("web_url") or "").strip()
        elif isinstance(extend, str) and extend.strip():
            try: host = str(json.loads(extend).get("host") or "").strip()
            except Exception: host = extend.strip() if extend.strip().startswith("http") else ""
        if host.startswith("http"): self.host = host.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        self.mheaders = {"User-Agent": UA, "Referer": self.host + "/", "Origin": self.host}
    def _get(self, url):
        url = self._fix(url)
        if url in self.cache: return self.cache[url]
        text = ""
        for attempt in range(2):
            try:
                r = self.session.get(url, headers=self.headers, timeout=8, verify=False, allow_redirects=True)
                r.encoding = "utf-8"
                text = r.text or ""
                if r.status_code in (403, 429, 451) and attempt == 0: continue
                break
            except Exception:
                text = ""
        if text: self.cache[url] = text
        return text
    def _fix(self, u):
        if not u: return ""
        if u.startswith("//"): return "https:" + u
        if u.startswith("/"): return self.host.rstrip("/") + u
        return u
    def _txt(self, s):
        return re.sub(r'\s+', " ", re.sub(r'<[^>]+>', "", html.unescape(s))).strip()
    def _videos(self, text):
        out, seen = [], set()
        for part in text.split('<div class="item')[1:]:
            m = re.search(r'/index\.php/vod/detail/id/(\d+)\.html', part)
            if not m: continue
            vid = m.group(1)
            if vid in seen: continue
            tm = re.search(r'title="([^"]*)"', part)
            if not tm: continue
            title = html.unescape(tm.group(1)).strip()
            if not title: continue
            pm = re.search(r'data-original="([^"]+)"', part)
            pic = self._fix(pm.group(1).strip()) if pm else ""
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": title, "vod_pic": pic, "vod_remarks": "蝴蝶影视", "style": {"type": "rect", "ratio": 1.78}})
        return out
    def _page(self, items, pg):
        if not items: return {"list": [], "page": pg, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}
        if len(items) >= PAGE_SIZE:
            return {"list": items, "page": pg, "pagecount": pg + 1, "limit": PAGE_SIZE, "total": pg * PAGE_SIZE + 100}
        return {"list": items, "page": pg, "pagecount": pg, "limit": PAGE_SIZE, "total": (pg - 1) * PAGE_SIZE + len(items)}
    def homeContent(self, filter):
        return {"class": list(CATEGORIES)}
    def homeVideoContent(self):
        return {"list": self._videos(self._get("/"))[:PAGE_SIZE]}
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        if pg < 1: pg = 1
        return self._page(self._videos(self._get("/index.php/vod/type/id/%s/page/%d.html" % (tid, pg))), pg)
    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        if pg < 1: pg = 1
        key = str(key or "").strip()
        if not key: return self._page([], pg)
        return self._page(self._videos(self._get("/index.php/vod/search/page/%d/wd/%s.html" % (pg, urllib.parse.quote(key, safe="")))), pg)
    def detailContent(self, ids):
        vid = str(ids[0]).strip().replace("vod@", "").rstrip("/").split("/")[-1]
        if not vid.isdigit(): return {"list": []}
        text = self._get("/index.php/vod/detail/id/%s.html" % vid)
        hm = re.search(r"<h1[^>]*>([^<]+)</h1>", text)
        title = html.unescape(hm.group(1)).strip() if hm else ""
        if not title: return {"list": []}
        pm = re.search(r'<div class="player">[\s\S]*?<img src="([^"]+)"', text)
        poster = self._fix(pm.group(1).strip()) if pm else ""
        dm = re.search(r'說明:\s*<em>([^<]+)</em>', text)
        intro = html.unescape(dm.group(1)).strip() if dm else ""
        cm = re.search(r'分類:\s*<a href="/index\.php/vod/type/id/(\d+)\.html">([^<]+)</a>', text)
        category = html.unescape(cm.group(2)).strip() if cm else ""
        if not re.search(r'/index\.php/vod/play/id/' + vid + r'/sid/1/nid/1\.html', text):
            return {"list": []}
        recs = [x for x in self._videos(text) if x["vod_id"] != vid]
        if not poster:
            for x in self._videos(text):
                if x["vod_id"] == vid: poster = x["vod_pic"]; break
        # 选集：正片 + 相关推荐（原文件的写法，点推荐就跳到那部片子）
        episodes = ["正片$vod@" + vid] + ["%s$vod@%s" % (x["vod_name"].replace("$", "").replace("#", ""), x["vod_id"]) for x in recs]
        lines = ["🦋 UU黄站官方交流群：@tvshare23", "导演：🦋 蝴蝶影视", "当前主站：" + self.host, "━" * 28]
        if intro: lines.append(intro)
        else:
            lines += ["标题：" + title, "分类：" + category, "片源：" + PLAY_FROM, "编号：" + vid, "相关推荐："] + ["%d. %s" % (i + 1, x["vod_name"]) for i, x in enumerate(recs[:6])]
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": poster, "vod_bg": poster, "vod_background": poster, "vod_banner": poster, "vod_actor": "🦋 TG群: @tvshare23", "vod_director": "🦋 蝴蝶影视", "vod_remarks": "蝴蝶影视", "vod_content": "\n".join(lines), "vod_play_from": PLAY_FROM, "vod_play_url": "#".join(episodes)}]}
    def playerContent(self, flag, id, vipFlags=None):
        vid = str(id or "").strip().replace("vod@", "")
        if not vid.isdigit(): return {"parse": 0, "msg": "播放地址无效"}
        if vid.startswith("http") and ".m3u8" in vid.lower():
            return {"parse": 0, "url": vid, "header": self.mheaders}
        text = self._get("/index.php/vod/play/id/%s/sid/1/nid/1.html" % vid)
        m = re.search(r'player_aaaa=\{[\s\S]*?"url":("(?:[^"\\]|\\.)*")', text)
        if not m: return {"parse": 0, "msg": "未找到播放地址"}
        try: url = json.loads(m.group(1)).strip()
        except Exception: return {"parse": 0, "msg": "未找到播放地址"}
        if not url or ".m3u8" not in url.lower(): return {"parse": 0, "msg": "未找到播放地址"}
        return {"parse": 0, "url": url, "header": self.mheaders}
