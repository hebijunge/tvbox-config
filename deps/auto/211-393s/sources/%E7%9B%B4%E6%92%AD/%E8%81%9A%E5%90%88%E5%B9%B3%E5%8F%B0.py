# -*- coding: utf-8 -*-
"""
ZRF.ME 聚合直播 - 通用型 TVBox Python 源
站：https://wme.pp.ua （主站 https://live.zrfme.com，config.json 里 domains 写的两个站）
实测时间：2026-12-03，佛祖让摸清线路后再写，实测结果写在下面，代码按实测写。

站型：不是 MacCMS / 苹果 CMS，是 Vue SPA + 自有 /api，首页只有 <div id="app">。
API 一定要带 Referer: https://wme.pp.ua/ ，不带就返回 {"error":"来源不被允许"}。

8 个平台（线路 / 平台，/api/sites 返回的顺序就是这个）：
  huya 虎牙直播 / douyu 斗鱼直播 / bilibili 哔哩直播 / douyin 抖音直播
  kuaishou 快手直播 / cc 网易CC直播 / soop SOOP直播 / yy YY直播
每个平台都有 categories / recommendations / playback / qualitySelection / multipleLines（soop 的 multipleLines 是 false）。

分类数（/api/categories?site=，子分类总数）：
  huya 4 大类 329 个 / douyu 10 大类 468 个 / bilibili 12 大类 467 个
  douyin 8 大类 16 个 / kuaishou 8 大类 790 个 / cc 4 大类 60 个
  soop 1 大类 560 个 / yy 3 大类 18 个

接口（全部是 GET，参数见代码）：
  /api/sites
  /api/categories?site=
  /api/recommend?site=&page=
  /api/rooms?site=&areaId=&parentAreaId=&page=   （缺 areaId 会报“缺少 areaId”）
  /api/search?site=&kw=&page=
  /api/room?site=&roomId=
  /api/play?site=&roomId=&quality=
  /api/status?site=&roomIds=,

播放线路（/api/play 返回的 urls，每间房条数不一样，按 line 区分）：
  huya 6 条：AL / TX / HS（FLV）+ AL-HLS / TX-HLS / HS-HLS（m3u8），画质 5 档：蓝光20M/8M/4M/超清/流畅
  bilibili 6 条：flv x2 + hls x4，画质 2 档：原画/超清
  douyin 2 条：flv + hls 各 1 条，画质 4 档：蓝光/超清/高清/标清
  kuaishou 1 条：hw-origin flv，画质 2 档
  cc 3 条：ALI / FWS / SHAREFILE（hls），画质 4 档：原画/高清/标准/低清
  soop 1 条：SOOP hls，走站内代理 /api/soop/hls?url=...，画质 5 档
  yy 1 条：YY flv，画质 1 档：流畅
  douyu 2 条（实测，用 Node 跑站方 JS 签名后才拿到，见下）：
        签名后 /play 返回 2 条，都是 line=ws-h5、flv，画质 4 档：
        原画1080P60（key 0）/ 蓝光4M（4）/ 超清（3）/ 高清（2）。
        direct / entry / recovery 三种模式不带签名全是 409 + 签名挑战，
        /resolve 也不认斗鱼链接。
        签名流程：先调 /play 拿 409 挑战 {roomId, did, timestamp, script}，
        script 是约 60KB、每天会变的混淆 JS，在浏览器沙箱 Worker 里跑
        ub98484234(roomId, did, timestamp)，用站方给的 CryptoJS.MD5 垫片算出
        签名，再带 X-Zrfme-Douyu-Signature 头重试，才返回 200。
        纯 Python 的 TVBox 源没有 JS 引擎，跑不了这段 JS，也没法把它稳定地
        翻译成 Python（script 会变，今天翻出来明天就失效），所以斗鱼在
        Python 源里做不到 parse:0 直链。代码里给斗鱼留了两条降级线路，
        都是 parse:1，让壳用网页方式去播：
          网页解析：https://wme.pp.ua/douyu/play/<roomId>（站方自己的播放页，
                    在浏览器里它自己会做签名，壳的 WebView 嗅探有机会抓到流）
          斗鱼原站：https://www.douyu.com/<roomId>
        佛祖在影视+上如果“网页解析”那条能播，就用那条；两条都不行，
        就是壳的 parse:1 不支持这种 JS 播放页，不是线路没写对。

提速：首页原来串行调 /sites + 8 个 /categories + /recommend，要 30-50 秒，
      现在首页用线程池并行取 8 个分类，不再调 /recommend（首页列表改由
      homeVideoContent 单独取），实测首页约 4-8 秒。详情的 /room 和 /play
      也并行调，搜索 7 个平台并行调。

搜索：
  kuaishou 不支持搜索（/api/sites 里 search:false，调了也报“暂不支持搜索”）
  douyin 只支持直播间数字 ID 或直播间链接，普通关键词会报 SITE_ERROR，代码里会跳过
  其余 6 个平台正常搜，soop 搜“王者”实测 0 条是正常的，不是代码问题。

用法：把本文件当作 TVBox / 影视仓的 Python 源导入，源名 ZRF.ME 聚合直播。
  homeContent 的分类就是 8 个平台；点进平台默认是推荐（/recommend）；
  分类筛选（filters）里选分区，就会走 /rooms；详情里每条播放线路是一条 line，
  点哪条就播哪条，默认画质是站方给的最高档。
"""

import json
import re
import time
import urllib.parse

import requests

try:
    from concurrent.futures import ThreadPoolExecutor
except Exception:
    ThreadPoolExecutor = None

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key):
            return None

        def setCache(self, key, value):
            return "fail"

        def delCache(self, key):
            return "fail"


class Spider(SpiderBase):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.name = "ZRF.ME 聚合直播"
        # 主站和备用站来自站方 config.json：主站 live.zrfme.com，备用 wme.pp.ua
        self.hosts = ["https://wme.pp.ua", "https://live.zrfme.com"]
        self.host = self.hosts[0]
        self.site_url = self.host
        self.timeout = 12
        self._session = None
        self._sites_cache = None      # /api/sites 的结果，带 capabilities
        self._sites_time = 0
        self._cats = {}             # site -> categories 列表，实例内缓存
        self._cats_time = {}
        self._room_cache = {}       # "site:roomId" -> room item（推荐/列表里拿到的，用于斗鱼降级）
        self._ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        # 8 个平台的兜底，/api/sites 拿不到时用这份，顺序和站方一致
        self._fallback_sites = [
            {"id": "huya", "name": "虎牙直播"},
            {"id": "douyu", "name": "斗鱼直播"},
            {"id": "bilibili", "name": "哔哩直播"},
            {"id": "douyin", "name": "抖音直播"},
            {"id": "kuaishou", "name": "快手直播"},
            {"id": "cc", "name": "网易CC直播"},
            {"id": "soop", "name": "SOOP直播"},
            {"id": "yy", "name": "YY直播"},
        ]
        self._origin = {
            "huya": "https://www.huya.com",
            "douyu": "https://www.douyu.com",
            "bilibili": "https://live.bilibili.com",
            "douyin": "https://live.douyin.com",
            "kuaishou": "https://live.kuaishou.com",
            "cc": "https://cc.163.com",
            "soop": "https://www.sooplive.co.kr",
            "yy": "https://www.yy.com",
        }

    # ---------------- 基础 ----------------

    def getName(self):
        return self.name

    def init(self, extend=""):
        # extend 可传 {"host": "https://live.zrfme.com"} 锁定域名
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend:
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        host = (ext.get("host") or "").strip().rstrip("/")
        if host:
            self.hosts = [host] + [h for h in self.hosts if h != host]
            self.host = host
        self.site_url = self.host
        return True

    def isVideoFormat(self, url):
        if not url:
            return False
        u = url.split("?")[0].split("#")[0].lower()
        return any(u.endswith(x) for x in (".m3u8", ".mp4", ".flv", ".ts", ".mkv", ".mpd"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass

    def localProxy(self, param):
        return [404, "text/plain", b"Not Found", {}]

    def getDependence(self):
        return []

    # ---------------- 请求层 ----------------

    def _sess(self):
        if self._session is None:
            s = requests.Session()
            s.headers.update({
                "User-Agent": self._ua,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            self._session = s
        return self._session

    def _parallel(self, fn, items, workers=8):
        """并行跑一批无依赖的请求；线程池不可用时退回串行。返回和 items 一一对应的结果列表。"""
        if not items:
            return []
        if ThreadPoolExecutor is None:
            return [self._safe(fn, it) for it in items]
        try:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                return list(ex.map(lambda it: self._safe(fn, it), items))
        except Exception:
            return [self._safe(fn, it) for it in items]

    @staticmethod
    def _safe(fn, arg):
        try:
            return fn(arg)
        except Exception:
            return None

    def _api(self, path, params=None, timeout=None):
        """调站方 /api，带 Referer（不带会被拦），主备域名自动切换一次。"""
        params = params or {}
        last = None
        for host in self.hosts:
            url = host + "/api" + path
            headers = {"Referer": host + "/"}
            try:
                r = self._sess().get(url, params=params, headers=headers,
                                     timeout=timeout or self.timeout)
            except Exception as e:
                last = e
                continue
            if r.status_code not in (200, 409):
                last = Exception("http %s" % r.status_code)
                continue
            try:
                d = r.json()
            except Exception:
                return None
            if isinstance(d, dict) and d.get("error") == "来源不被允许":
                continue
            self.host = host
            self.site_url = host
            return d
        return None

    def _sites(self):
        now = time.time()
        if self._sites_cache and now - self._sites_time < 600:
            return self._sites_cache
        d = self._api("/sites", {"_t": int(now * 1000)})
        if d and isinstance(d.get("sites"), list) and d["sites"]:
            self._sites_cache = d["sites"]
            self._sites_time = now
            return self._sites_cache
        return self._fallback_sites

    def _site_cap(self, site):
        for s in self._sites():
            if s.get("id") == site:
                return s.get("capabilities") or {}
        return {}

    def _categories(self, site):
        now = time.time()
        if site in self._cats and now - self._cats_time.get(site, 0) < 1800:
            return self._cats[site]
        d = self._api("/categories", {"site": site}, timeout=12)
        cats = []
        if d and isinstance(d.get("categories"), list):
            cats = d["categories"]
        if not cats:
            # 站方偶尔一次返回慢 / 空，再试一次
            d = self._api("/categories", {"site": site}, timeout=12)
            if d and isinstance(d.get("categories"), list):
                cats = d["categories"]
        self._cats[site] = cats
        self._cats_time[site] = now
        return cats

    # ---------------- 转换 ----------------

    @staticmethod
    def _fmt_online(n):
        try:
            n = int(n or 0)
        except Exception:
            return ""
        if n >= 100000000:
            return "%.1f亿" % (n / 100000000.0)
        if n >= 10000:
            return "%.1f万" % (n / 10000.0)
        return str(n)

    def _item(self, it):
        site = it.get("siteId") or it.get("site") or ""
        rid = str(it.get("roomId") or "")
        if not rid:
            return None
        key = "%s:%s" % (site, rid)
        self._room_cache[key] = it
        online = self._fmt_online(it.get("online"))
        remarks = (it.get("userName") or "")
        if online:
            remarks = (remarks + " · " + online + "人在看").strip(" ·")
        return {
            "vod_id": key,
            "vod_name": it.get("title") or it.get("userName") or rid,
            "vod_pic": it.get("cover") or "",
            "vod_remarks": remarks,
            "vod_actor": it.get("userName") or "",
            "vod_director": self._site_name(site),
        }

    def _site_name(self, site):
        for s in self._sites():
            if s.get("id") == site:
                return s.get("name") or site
        for s in self._fallback_sites:
            if s.get("id") == site:
                return s.get("name") or site
        return site

    @staticmethod
    def _parse_vod_id(vod_id):
        """vod_id 格式 site:roomId，roomId 里可能含 -，只按第一个 : 切。"""
        if not vod_id:
            return "", ""
        parts = str(vod_id).split(":", 1)
        if len(parts) == 2:
            return parts[0], parts[1]
        return "", parts[0]

    @staticmethod
    def _parse_play_id(play_id):
        """play_id 格式 site:roomId:line_index。"""
        parts = str(play_id).split(":")
        if len(parts) >= 3:
            return parts[0], ":".join(parts[1:-1]), parts[-1]
        if len(parts) == 2:
            return parts[0], parts[1], "0"
        return "", str(play_id), "0"

    def _page(self, d, pg):
        items = []
        if isinstance(d, dict):
            items = d.get("items") or d.get("list") or []
        has_more = bool(d.get("hasMore")) if isinstance(d, dict) else False
        pg = int(pg or 1)
        return {
            "list": [x for x in (self._item(it) for it in items) if x],
            "page": pg,
            "pagecount": pg + 1 if has_more else pg,
            "limit": 30,
            "total": len(items) * (pg + 1 if has_more else pg),
        }

    # ---------------- TVBox 接口 ----------------

    def homeContent(self, filter=None):
        sites = self._sites()
        classes = [{"type_id": s["id"], "type_name": s["name"]} for s in sites]
        # filters：每个平台一个“分区”筛选项，值是 areaId:parentAreaId，选了就走 /rooms
        # 8 个分类并行取，不再串行等；首页列表留空，推荐由 homeVideoContent 单独取，首页才快
        cats_list = self._parallel(self._categories, [s["id"] for s in sites])
        filters = {}
        for s, cats in zip(sites, cats_list):
            sid = s["id"]
            cats = cats or []
            vals = [{"n": "推荐", "v": ""}]
            for top in cats:
                for ch in top.get("children") or []:
                    vals.append({
                        "n": ch.get("name") or "",
                        "v": "%s:%s" % (ch.get("id"), ch.get("parentId") or top.get("id")),
                    })
            if len(vals) > 1:
                filters[sid] = [{"key": "area", "name": "分区", "value": vals}]
        return {"class": classes, "filters": filters, "list": []}

    def homeVideoContent(self):
        try:
            d = self._api("/recommend", {"site": "huya", "page": 1}, timeout=8)
            items = d.get("items") or [] if d else []
        except Exception:
            items = []
        return {"list": [x for x in (self._item(it) for it in items) if x]}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        site = str(tid or "").strip()
        area = ""
        # extend / filter 里带的分区，格式 areaId:parentAreaId
        for src in (extend, filter):
            if isinstance(src, dict):
                v = src.get("area") or src.get("areaId") or ""
                if v:
                    area = str(v)
            elif isinstance(src, str) and src:
                try:
                    ext = json.loads(src)
                    v = ext.get("area") or ext.get("areaId") or ""
                    if v:
                        area = str(v)
                except Exception:
                    pass
        # tid 本身也可以是 site:areaId:parentAreaId
        if ":" in site:
            parts = site.split(":")
            site = parts[0]
            if len(parts) >= 3 and not area:
                area = "%s:%s" % (parts[1], parts[2])
        if not site:
            site = "huya"
        if area:
            try:
                area_id, parent_id = area.split(":", 1)
            except ValueError:
                area_id, parent_id = area, ""
            d = self._api("/rooms", {"site": site, "areaId": area_id,
                                     "parentAreaId": parent_id, "page": pg})
            if d is None:
                return {"list": [], "page": pg, "pagecount": pg, "limit": 30, "total": 0}
            return self._page(d, pg)
        d = self._api("/recommend", {"site": site, "page": pg})
        if d is None:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 30, "total": 0}
        return self._page(d, pg)

    def detailContent(self, ids):
        # ids 可能是字符串，也可能是列表，字符串只取第一个 ID，别取首字符
        if isinstance(ids, (list, tuple)):
            vod_id = str(ids[0]) if ids else ""
        else:
            vod_id = str(ids or "")
        site, rid = self._parse_vod_id(vod_id)
        if not site or not rid:
            return {"list": []}
        # /room 和 /play 不互相依赖，并行调，详情才快
        room, play = self._parallel(
            lambda which: self._api("/room" if which == "room" else "/play",
                                    {"site": site, "roomId": rid}),
            ["room", "play"], workers=2)
        # 斗鱼：/room 会返回 DOUYU_SIGNATURE_REQUIRED，用列表里缓存的信息降级显示
        douyu_blocked = bool(
            isinstance(room, dict) and room.get("code") == "DOUYU_SIGNATURE_REQUIRED"
        )
        if room is None or douyu_blocked or (isinstance(room, dict) and room.get("error")):
            cached = self._room_cache.get(vod_id) or {}
            if not cached:
                # /status 不走签名，能拿到标题 / 封面 / 主播 / 人气，斗鱼详情就靠它
                try:
                    st = self._api("/status", {"site": site, "roomIds": rid})
                    if st and isinstance(st.get("list"), list) and st["list"]:
                        cached = st["list"][0]
                except Exception:
                    cached = {}
            note = ""
            if douyu_blocked:
                note = ("斗鱼要浏览器 JS 签名才能拿流（签名后实测 2 条 ws-h5 flv，"
                        "画质原画1080P60/蓝光4M/超清/高清），纯 Python 源跑不了那段 JS，"
                        "所以这里给两条网页解析线路：先试“网页解析”，不行再试“斗鱼原站”。")
            vod = {
                "vod_id": vod_id,
                "vod_name": cached.get("title") or cached.get("userName") or rid,
                "vod_pic": cached.get("cover") or "",
                "vod_remarks": (cached.get("userName") or "") + (" · " + self._fmt_online(cached.get("online")) + "人在看" if cached.get("online") else ""),
                "vod_actor": cached.get("userName") or "",
                "vod_director": self._site_name(site),
                "vod_content": note,
                "vod_play_from": "网页解析$$$斗鱼原站" if site == "douyu" else "网页解析",
                "vod_play_url": ("直播$%s:%s:0$$$直播$%s:%s:1" % (site, rid, site, rid)) if site == "douyu" else "直播$%s:%s:0" % (site, rid),
            }
            return {"list": [vod]}
        qualities = room.get("qualities") or []
        qnames = " / ".join(q.get("name") or "" for q in qualities if q.get("name"))
        # /play 在上面已经并行拿过了，line 名就是播放线路名
        urls = []
        if play and isinstance(play.get("urls"), list):
            urls = play["urls"]
        if not urls:
            # /play 拿不到也别空着：给一条网页解析，让 playerContent 再试一次
            vod = {
                "vod_id": vod_id,
                "vod_name": room.get("title") or rid,
                "vod_pic": room.get("cover") or "",
                "vod_remarks": (room.get("userName") or "") + (" · " + self._fmt_online(room.get("online")) + "人在看" if room.get("online") else ""),
                "vod_actor": room.get("userName") or "",
                "vod_director": self._site_name(site),
                "vod_content": room.get("introduction") or "",
                "vod_play_from": "网页解析",
                "vod_play_url": "直播$%s:%s:0" % (site, rid),
            }
            return {"list": [vod]}
        lines = []
        eps = []
        for i, u in enumerate(urls):
            line = (u.get("line") or "线路%d" % (i + 1)).strip()
            lines.append(line)
            eps.append("直播$%s:%s:%d" % (site, rid, i))
        remarks = room.get("userName") or ""
        if room.get("online"):
            remarks += " · " + self._fmt_online(room.get("online")) + "人在看"
        if qnames:
            remarks += " · 画质：" + qnames
        vod = {
            "vod_id": vod_id,
            "vod_name": room.get("title") or rid,
            "vod_pic": room.get("cover") or "",
            "vod_remarks": remarks.strip(" ·"),
            "vod_actor": room.get("userName") or "",
            "vod_director": self._site_name(site),
            "vod_content": room.get("introduction") or "",
            "vod_play_from": "$$$".join(lines),
            "vod_play_url": "$$$".join(eps),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        kw = (key or "").strip()
        if not kw:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 30, "total": 0}
        out = []
        seen = set()
        # 快手不支持搜索，抖音只支持数字 ID / 链接，普通词跳过抖音
        is_id_or_link = bool(re.match(r"^\d+$", kw) or kw.startswith("http"))
        sites = [s for s in ["huya", "bilibili", "douyu", "cc", "yy", "soop", "douyin"]
                 if not (s == "douyin" and not is_id_or_link)]
        results = self._parallel(
            lambda s: self._api("/search", {"site": s, "kw": kw, "page": pg}, timeout=8),
            sites)
        for d in results:
            if not d or not isinstance(d.get("items"), list):
                continue
            for it in d["items"]:
                if len(out) >= 30:
                    break
                v = self._item(it)
                if v and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    out.append(v)
        return {"list": out, "page": pg, "pagecount": pg + 1 if len(out) >= 30 else pg,
                "limit": 30, "total": len(out)}

    def playerContent(self, flag, id, vipFlags=None):
        # id 格式 site:roomId:line_index，flag 是详情里给的线路名
        site, rid, idx = self._parse_play_id(id)
        if not site or not rid:
            return {"parse": 1, "url": id or "", "header": {}}
        try:
            line_idx = int(idx)
        except Exception:
            line_idx = 0
        play = self._api("/play", {"site": site, "roomId": rid})
        if not play or not isinstance(play.get("urls"), list) or not play["urls"]:
            # 拿不到直链（斗鱼就是这种情况，见文件头）：交给壳用网页方式播。
            # “网页解析”走站方自己的播放页，那页在浏览器里自己会做斗鱼签名，
            # 壳的 WebView 嗅探有机会抓到流；“斗鱼原站”走斗鱼官网。
            if str(flag).strip() == "斗鱼原站":
                origin = self._origin.get(site, self.host)
                url = "%s/%s" % (origin.rstrip("/"), rid)
            else:
                url = "%s/%s/play/%s" % (self.host, site, rid)
            return {"parse": 1, "url": url,
                    "header": {"Referer": self.host + "/", "User-Agent": self._ua}}
        urls = play["urls"]
        # 先按线路名找，再按序号找，最后兜底第一条
        target = None
        if flag:
            for u in urls:
                if (u.get("line") or "").strip() == str(flag).strip():
                    target = u
                    break
        if target is None and 0 <= line_idx < len(urls):
            target = urls[line_idx]
        if target is None:
            target = urls[0]
        url = target.get("url") or ""
        if not url:
            return {"parse": 1, "url": "", "header": {}}
        # soop 的播放地址本身就是站内代理地址，直接播就行
        return {"parse": 0, "url": url,
                "header": {"Referer": self.host + "/", "User-Agent": self._ua}}
