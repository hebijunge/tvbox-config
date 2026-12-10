#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
飞牛影视 TVBox 爬虫源（热门标签版）
站点: http://www.ntmsxy.com
"""

import sys
import re
import json
from urllib.parse import quote

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        pass

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


class Spider(BaseSpider):

    # ═══════════════════════════════════════════════════
    #  ★ 主分类：热门放到最后
    # ═══════════════════════════════════════════════════
    CLASSES = [
        {"type_id": "5",  "type_name": "短剧"},
        {"type_id": "1",  "type_name": "电影"},
        {"type_id": "2",  "type_name": "电视剧"},
        {"type_id": "3",  "type_name": "综艺"},
        {"type_id": "4",  "type_name": "动漫"},
        {"type_id": "99", "type_name": "热门"},   # ★ 移动到最后
    ]

    # 首页所有板块（顺序与源站一致）
    HOME_SECTIONS = ["最新更新", "电影", "电视剧", "综艺", "动漫", "短剧"]

    # ═══════════════════════════════════════════════════
    #  子分类
    # ═══════════════════════════════════════════════════
    SUB_CATS = {
        # ★ 热门标签的子分类（"热门"改为此分类下的一个选项更合理）
        "99": [
            {"n": "全部", "v": ""},
            {"n": "本周热门", "v": "hot"},
            {"n": "最新更新", "v": "sec_latest"},
            {"n": "电影", "v": "sec_movie"},
            {"n": "电视剧", "v": "sec_tv"},
            {"n": "综艺", "v": "sec_show"},
            {"n": "动漫", "v": "sec_cartoon"},
            {"n": "短剧", "v": "sec_short"},
        ],
        "1": [
            {"n": "全部", "v": ""},
            {"n": "动作片", "v": "6"}, {"n": "喜剧片", "v": "7"},
            {"n": "爱情片", "v": "8"}, {"n": "科幻片", "v": "9"},
            {"n": "恐怖片", "v": "10"}, {"n": "剧情片", "v": "11"},
            {"n": "战争片", "v": "12"}, {"n": "纪录片", "v": "13"},
            {"n": "悬疑片", "v": "14"}, {"n": "犯罪片", "v": "15"},
            {"n": "奇幻片", "v": "16"}, {"n": "动画片", "v": "31"},
            {"n": "预告片", "v": "32"},
        ],
        "2": [
            {"n": "全部", "v": ""},
            {"n": "国产剧", "v": "17"}, {"n": "港台剧", "v": "18"},
            {"n": "日韩剧", "v": "20"}, {"n": "欧美剧", "v": "21"},
            {"n": "海外剧", "v": "22"},
        ],
        "3": [
            {"n": "全部", "v": ""},
            {"n": "大陆综艺", "v": "23"}, {"n": "日韩综艺", "v": "24"},
            {"n": "欧美综艺", "v": "25"}, {"n": "港台综艺", "v": "26"},
        ],
        "4": [
            {"n": "全部", "v": ""},
            {"n": "国产动漫", "v": "27"}, {"n": "日韩动漫", "v": "28"},
            {"n": "欧美动漫", "v": "29"}, {"n": "其他动漫", "v": "30"},
        ],
    }

    # ═══════════════════════════════════════════════════
    #  筛选数据
    # ═══════════════════════════════════════════════════
    CLASS_TV_FILM = [
        {"n": "全部", "v": ""},
        {"n": "喜剧", "v": "喜剧"}, {"n": "爱情", "v": "爱情"},
        {"n": "恐怖", "v": "恐怖"}, {"n": "动作", "v": "动作"},
        {"n": "科幻", "v": "科幻"}, {"n": "剧情", "v": "剧情"},
        {"n": "战争", "v": "战争"}, {"n": "警匪", "v": "警匪"},
        {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"},
        {"n": "奇幻", "v": "奇幻"}, {"n": "武侠", "v": "武侠"},
        {"n": "冒险", "v": "冒险"}, {"n": "枪战", "v": "枪战"},
        {"n": "悬疑", "v": "悬疑"}, {"n": "惊悚", "v": "惊悚"},
        {"n": "经典", "v": "经典"}, {"n": "青春", "v": "青春"},
        {"n": "文艺", "v": "文艺"}, {"n": "古装", "v": "古装"},
        {"n": "历史", "v": "历史"}, {"n": "运动", "v": "运动"},
        {"n": "儿童", "v": "儿童"}, {"n": "网络电影", "v": "网络电影"},
    ]
    CLASS_ZONGYI = [
        {"n": "全部", "v": ""},
        {"n": "选秀", "v": "选秀"}, {"n": "情感", "v": "情感"},
        {"n": "访谈", "v": "访谈"}, {"n": "播报", "v": "播报"},
        {"n": "旅游", "v": "旅游"}, {"n": "音乐", "v": "音乐"},
        {"n": "美食", "v": "美食"}, {"n": "纪实", "v": "纪实"},
        {"n": "曲艺", "v": "曲艺"}, {"n": "生活", "v": "生活"},
        {"n": "游戏互动", "v": "游戏互动"},
        {"n": "财经", "v": "财经"}, {"n": "求职", "v": "求职"},
    ]
    CLASS_DONGMAN = [
        {"n": "全部", "v": ""},
        {"n": "情感", "v": "情感"}, {"n": "科幻", "v": "科幻"},
        {"n": "热血", "v": "热血"}, {"n": "推理", "v": "推理"},
        {"n": "搞笑", "v": "搞笑"}, {"n": "冒险", "v": "冒险"},
        {"n": "萝莉", "v": "萝莉"}, {"n": "校园", "v": "校园"},
        {"n": "动作", "v": "动作"}, {"n": "机战", "v": "机战"},
        {"n": "运动", "v": "运动"}, {"n": "战争", "v": "战争"},
        {"n": "少年", "v": "少年"}, {"n": "少女", "v": "少女"},
        {"n": "社会", "v": "社会"}, {"n": "原创", "v": "原创"},
        {"n": "亲子", "v": "亲子"}, {"n": "益智", "v": "益智"},
        {"n": "励志", "v": "励志"}, {"n": "其他", "v": "其他"},
    ]
    AREA_TV_FILM = [
        {"n": "全部", "v": ""},
        {"n": "大陆", "v": "大陆"}, {"n": "内地", "v": "内地"},
        {"n": "香港", "v": "香港"}, {"n": "台湾", "v": "台湾"},
        {"n": "美国", "v": "美国"}, {"n": "法国", "v": "法国"},
        {"n": "英国", "v": "英国"}, {"n": "日本", "v": "日本"},
        {"n": "韩国", "v": "韩国"}, {"n": "德国", "v": "德国"},
        {"n": "泰国", "v": "泰国"}, {"n": "印度", "v": "印度"},
        {"n": "意大利", "v": "意大利"}, {"n": "西班牙", "v": "西班牙"},
        {"n": "加拿大", "v": "加拿大"}, {"n": "其他", "v": "其他"},
    ]
    AREA_ZONGYI = [
        {"n": "全部", "v": ""},
        {"n": "内地", "v": "内地"}, {"n": "港台", "v": "港台"},
        {"n": "日韩", "v": "日韩"}, {"n": "欧美", "v": "欧美"},
    ]
    AREA_DONGMAN = [
        {"n": "全部", "v": ""},
        {"n": "国产", "v": "国产"}, {"n": "日本", "v": "日本"},
        {"n": "欧美", "v": "欧美"}, {"n": "其他", "v": "其他"},
    ]
    LANG_COMMON = [
        {"n": "全部", "v": ""},
        {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"},
        {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"},
        {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"},
        {"n": "法语", "v": "法语"}, {"n": "德语", "v": "德语"},
        {"n": "其它", "v": "其它"},
    ]
    YEAR_COMMON = [
        {"n": "全部", "v": ""},
        {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"},
        {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"},
        {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"},
        {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"},
        {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"},
        {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"},
        {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"},
        {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"},
        {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"},
        {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"},
        {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"},
        {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"},
        {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"},
        {"n": "2000", "v": "2000"}, {"n": "1999", "v": "1999"},
        {"n": "1998", "v": "1998"}, {"n": "1997", "v": "1997"},
        {"n": "1996", "v": "1996"}, {"n": "1995", "v": "1995"},
        {"n": "1994", "v": "1994"}, {"n": "1993", "v": "1993"},
        {"n": "1992", "v": "1992"}, {"n": "1991", "v": "1991"},
        {"n": "1990", "v": "1990"}, {"n": "1989", "v": "1989"},
        {"n": "1988", "v": "1988"}, {"n": "1987", "v": "1987"},
        {"n": "1986", "v": "1986"}, {"n": "1985", "v": "1985"},
        {"n": "1984", "v": "1984"}, {"n": "1983", "v": "1983"},
        {"n": "1982", "v": "1982"}, {"n": "1981", "v": "1981"},
        {"n": "1980", "v": "1980"},
        {"n": "更早", "v": "更早"},
    ]

    CATEGORY_FILTERS = {
        "99": ["sort"],
        "1":  ["sort", "class", "area", "lang", "year"],
        "2":  ["sort", "class", "area", "lang", "year"],
        "3":  ["sort", "class", "area", "lang", "year"],
        "4":  ["sort", "class", "area", "lang", "year"],
        "5":  ["year"],
    }

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.siteUrl = "http://www.ntmsxy.com"
        self.ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/129.0.0.0 Safari/537.36")
        self.session = requests.Session() if HAS_REQUESTS else None
        if self.session:
            self.session.headers.update({
                "User-Agent": self.ua,
                "Referer": self.siteUrl + "/",
                "Accept": ("text/html,application/xhtml+xml,application/xml;"
                           "q=0.9,image/webp,*/*;q=0.8"),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            })
        self._home_cache = None

    # ═══════════════════════════════════════════════════
    #  基础接口
    # ═══════════════════════════════════════════════════

    def getName(self):
        return "飞牛影视"

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        if not url:
            return False
        return any(e in url.lower()
                   for e in ('.m3u8', '.mp4', '.flv', '.mkv', '.ts', '.mpd'))

    def manualVideoCheck(self):
        return False

    def _get(self, url, params=None, referer=None):
        if not self.session:
            return None
        try:
            headers = {}
            if referer:
                headers["Referer"] = referer
            r = self.session.get(url, params=params, headers=headers,
                                 timeout=15, allow_redirects=True)
            r.encoding = "utf-8"
            return r.text if r.status_code == 200 else None
        except Exception as e:
            print(f"[HTTP] {url} -> {e}")
            return None

    def _get_home(self):
        if self._home_cache is None:
            self._home_cache = self._get(self.siteUrl + "/")
        return self._home_cache

    # ═══════════════════════════════════════════════════
    #  1. homeContent
    # ═══════════════════════════════════════════════════

    def homeContent(self, filter=False):
        result = {"class": self.CLASSES}
        if not filter:
            return result

        class_map = {
            "1": self.CLASS_TV_FILM, "2": self.CLASS_TV_FILM,
            "3": self.CLASS_ZONGYI, "4": self.CLASS_DONGMAN,
        }
        area_map = {
            "1": self.AREA_TV_FILM, "2": self.AREA_TV_FILM,
            "3": self.AREA_ZONGYI, "4": self.AREA_DONGMAN,
        }

        filters = {}
        for cls in self.CLASSES:
            tid = cls["type_id"]
            keys = self.CATEGORY_FILTERS.get(tid, [])
            groups = []
            for k in keys:
                if k == "sort":
                    sub = self.SUB_CATS.get(tid)
                    if sub:
                        groups.append({"key": "sort", "name": "分类",
                                       "value": sub})
                elif k == "class":
                    groups.append({"key": "class", "name": "类型",
                                   "value": class_map.get(tid, self.CLASS_TV_FILM)})
                elif k == "area":
                    groups.append({"key": "area", "name": "地区",
                                   "value": area_map.get(tid, self.AREA_TV_FILM)})
                elif k == "lang":
                    groups.append({"key": "lang", "name": "语言",
                                   "value": self.LANG_COMMON})
                elif k == "year":
                    groups.append({"key": "year", "name": "年代",
                                   "value": self.YEAR_COMMON})
            filters[tid] = groups
        result["filters"] = filters
        return result

    # ═══════════════════════════════════════════════════
    #  ★ 2. homeVideoContent —— TVBox 首页推荐流
    # ═══════════════════════════════════════════════════

    def homeVideoContent(self):
        """
        TVBox 首页调用，直接返回推荐流卡片。
        策略：
          1. 优先取"最新更新"板块（首页顶部）
          2. 与"本周热门"合并（侧栏）
          3. 再补"电影"、"电视剧"板块
        最多返回约 40 条，去重。
        """
        home = self._get_home()
        if not home:
            return {"list": []}

        videos = []
        seen = set()

        def _add(vs):
            for v in vs:
                if v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    videos.append(v)

        # 1) 最新更新
        _add(self._parse_owl_section(home, ["最新更新"]))
        # 2) 本周热门
        _add(self._parse_hot(home))
        # 3) 电影
        if len(videos) < 30:
            _add(self._parse_owl_section(home, ["电影"]))
        # 4) 电视剧
        if len(videos) < 30:
            _add(self._parse_owl_section(home, ["电视剧"]))

        return {"list": videos}

    # ═══════════════════════════════════════════════════
    #  3. categoryContent
    # ═══════════════════════════════════════════════════

    def _build_cat_url(self, tid, extend, pg):
        extend = extend or {}
        area = quote(extend.get("area", "") or "", safe='')
        cls  = quote(extend.get("class", "") or "", safe='')
        lang = quote(extend.get("lang", "") or "", safe='')
        year_raw = extend.get("year", "") or ""
        year = "" if year_raw == "更早" else year_raw

        pg_str = "" if int(pg or 1) <= 1 else str(pg)
        parts = [str(tid), area, "", cls, lang, "", "", "", pg_str, "", "", year]
        return f"{self.siteUrl}/ntmsxysw/" + "-".join(parts) + ".html"

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        extend = extend or {}

        # 热门分类（tid=99）走主页板块逻辑
        if tid == "99":
            return self._hot_content(pg, extend)

        sort_tid = extend.get("sort", "") or ""
        actual_tid = sort_tid if sort_tid else tid

        url = self._build_cat_url(actual_tid, extend, pg)
        html = self._get(url)
        if not html:
            return {"list": [], "page": pg, "pagecount": 1,
                    "limit": 20, "total": 0}

        videos = self._parse_list(html)
        pagecount = self._get_pagecount(html)

        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": pagecount * 20,
        }

    # ═══════════════════════════════════════════════════
    #  ★ 热门分类内容路由
    # ═══════════════════════════════════════════════════

    def _hot_content(self, pg, extend):
        """
        sort 值含义：
          ""            → 全部板块混合（默认=最新更新+本周热门）
          "hot"         → 本周热门
          "sec_latest"  → 最新更新
          "sec_movie"   → 电影
          "sec_tv"      → 电视剧
          "sec_show"    → 综艺
          "sec_cartoon" → 动漫
          "sec_short"   → 短剧
        """
        sort_key = extend.get("sort", "") or ""
        videos = []
        seen = set()

        def _add(vs):
            for v in vs:
                if v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    videos.append(v)

        if pg <= 1:
            home = self._get_home()
            if home:
                if sort_key == "hot":
                    _add(self._parse_hot(home))
                elif sort_key == "sec_latest":
                    _add(self._parse_owl_section(home, ["最新更新"]))
                elif sort_key == "sec_movie":
                    _add(self._parse_owl_section(home, ["电影"]))
                elif sort_key == "sec_tv":
                    _add(self._parse_owl_section(home, ["电视剧"]))
                elif sort_key == "sec_show":
                    _add(self._parse_owl_section(home, ["综艺"]))
                elif sort_key == "sec_cartoon":
                    _add(self._parse_owl_section(home, ["动漫"]))
                elif sort_key == "sec_short":
                    _add(self._parse_owl_section(home, ["短剧"]))
                else:
                    # 全部：最新更新 + 本周热门（保持与 homeVideoContent 一致）
                    _add(self._parse_owl_section(home, ["最新更新"]))
                    _add(self._parse_hot(home))
        else:
            # 分页：从电影页取
            url = f"{self.siteUrl}/ntmsxysw/1--------{pg}---.html"
            html = self._get(url)
            if html:
                _add(self._parse_list(html))

        return {
            "list": videos,
            "page": pg,
            "pagecount": max(pg, 9999) if len(videos) >= 20 else pg,
            "limit": 20,
            "total": max(len(videos), 9999 * 20),
        }

    # ═══════════════════════════════════════════════════
    #  首页板块解析
    # ═══════════════════════════════════════════════════

    def _parse_owl_section(self, html, section_titles):
        videos = []
        if not html:
            return videos

        for m in re.finditer(
            r'<section class="owl-section">(.*?)</section>', html, re.S):
            sect = m.group(1)
            title_m = re.search(r'<header>\s*<h2>([^<]+)</h2>', sect)
            if not title_m:
                title_m = re.search(r'<h2>([^<]+)</h2>', sect)
            if not title_m:
                continue
            title = title_m.group(1).strip()
            if title not in section_titles:
                continue

            for am in re.finditer(
                r'<article[^>]*id="post-(?:featured-)?\d+"[^>]*'
                r'class="item[^"]*"[^>]*>(.*?)</article>',
                sect, re.S
            ):
                v = self._parse_home_article(am.group(1))
                if v:
                    v["vod_remarks"] = f"[{title}] {v['vod_remarks']}".strip()
                    videos.append(v)
        return videos

    def _parse_home_article(self, block):
        id_m = re.search(r'href="/ntmsxydt/(\d+)\.html"', block)
        if not id_m:
            return None
        vod_id = id_m.group(1)

        name_m = re.search(r'<h3>\s*<a[^>]*>([^<]+)</a>', block)
        if name_m:
            vod_name = self._clean(name_m.group(1))
        else:
            alt_m = re.search(r'<img[^>]*alt="([^"]+)"', block)
            vod_name = self._clean(alt_m.group(1)) if alt_m else ""
        if not vod_name:
            return None

        pic_m = re.search(r'<img[^>]*src="([^"]+)"', block)
        vod_pic = self._fix_pic(pic_m.group(1)) if pic_m else ""

        rating_m = re.search(r'icon-star2"></span>\s*([\d.]+)', block)
        rating = rating_m.group(1) if rating_m else ""
        featu_m = re.search(r'<div class="featu">\s*([^<]*?)\s*</div>', block)
        featu = featu_m.group(1).strip() if featu_m else ""
        date_m = re.search(r'<span>(\d{2}-\d{2}-\d{2})</span>', block)
        date_str = date_m.group(1) if date_m else ""

        parts = []
        if featu:
            parts.append(featu)
        if rating:
            parts.append(f"⭐{rating}")
        if date_str:
            parts.append(date_str)
        return {
            "vod_id": vod_id,
            "vod_name": vod_name,
            "vod_pic": vod_pic,
            "vod_remarks": " ".join(parts),
        }

    def _parse_hot(self, html):
        videos = []
        if not html:
            return videos
        m = re.search(
            r'<h2 class="widget-title">本周热门</h2>\s*'
            r'<div class="dtw_content[^"]*">(.*?)</div>\s*</aside>',
            html, re.S)
        if not m:
            return videos
        block = m.group(1)
        for am in re.finditer(
            r'<article[^>]*class="w_item_b"[^>]*>(.*?)</article>',
            block, re.S
        ):
            item = am.group(1)
            id_m = re.search(r'href="/ntmsxydt/(\d+)\.html"', item)
            if not id_m:
                continue
            vod_id = id_m.group(1)

            name_m = re.search(r'<h3>([^<]+)</h3>', item)
            vod_name = self._clean(name_m.group(1)) if name_m else ""
            if not vod_name:
                continue

            pic_m = re.search(r'<img[^>]*src="([^"]+)"', item)
            vod_pic = self._fix_pic(pic_m.group(1)) if pic_m else ""

            rating_m = re.search(r'icon-star2"></i>\s*([\d.]+)', item)
            rating = rating_m.group(1) if rating_m else ""
            date_m = re.search(r'<span class="wdate">([^<]+)</span>', item)
            date_str = date_m.group(1) if date_m else ""

            parts = ["[本周热门]"]
            if rating:
                parts.append(f"⭐{rating}")
            if date_str:
                parts.append(date_str)
            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": " ".join(parts),
            })
        return videos

    # ═══════════════════════════════════════════════════
    #  4. detailContent
    # ═══════════════════════════════════════════════════

    def detailContent(self, ids):
        out = []
        for vid in (ids or []):
            if not vid:
                continue
            url = f"{self.siteUrl}/ntmsxydt/{vid}.html"
            html = self._get(url)
            if not html:
                continue
            item = self._parse_detail(html, vid)
            if item:
                out.append(item)
        return {"list": out}

    # ═══════════════════════════════════════════════════
    #  5. playerContent
    # ═══════════════════════════════════════════════════

    def playerContent(self, flag, id, vipFlags=None):
        if not id:
            return {"parse": 0, "url": "", "header": {}}

        if id.startswith("http"):
            play_url = id
        elif id.startswith("/"):
            play_url = self.siteUrl + id
        else:
            play_url = f"{self.siteUrl}/ntmsxypy/{id}"

        referer = f"{self.siteUrl}/ntmsxydt/"
        html = self._get(play_url, referer=referer)
        m3u8 = self._extract_m3u8(html) if html else None

        header = {"Referer": self.siteUrl + "/", "User-Agent": self.ua}
        if m3u8:
            return {"parse": 0, "url": m3u8, "header": header}
        return {"parse": 0, "url": id, "header": header}

    # ═══════════════════════════════════════════════════
    #  6. searchContent
    # ═══════════════════════════════════════════════════

    def _build_search_url(self, key, pg):
        kw = quote(key, safe='')
        pg = int(pg or 1)
        if pg < 1:
            pg = 1
        return f"{self.siteUrl}/ntmsxysc/{kw}----------{pg}---.html"

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        if not key:
            return {"list": [], "page": pg, "pagecount": 1}

        url = self._build_search_url(key, pg)
        referer = f"{self.siteUrl}/ntmsxysc/"
        html = self._get(url, referer=referer)
        if not html:
            return {"list": [], "page": pg, "pagecount": 1}

        videos = self._parse_search_result(html)
        pagecount = self._get_pagecount(html)

        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": pagecount * 20,
        }

    # ═══════════════════════════════════════════════════
    #  7. localProxy
    # ═══════════════════════════════════════════════════

    def localProxy(self, param):
        try:
            url = param.get("url", "")
            if not url:
                return [404, "text/plain", b""]
            r = self.session.get(url, headers={"Referer": self.siteUrl + "/"},
                                 timeout=20)
            return [200,
                    r.headers.get("Content-Type", "application/octet-stream"),
                    r.content]
        except Exception as e:
            return [500, "text/plain", str(e).encode()]

    # ═══════════════════════════════════════════════════
    #  解析：搜索/列表/详情/播放
    # ═══════════════════════════════════════════════════

    def _parse_search_result(self, html):
        videos = []
        if not html:
            return videos

        blocks = re.findall(
            r'<div class="result-item">(.*?)</div>\s*'
            r'(?=<div class="result-item">|</div>\s*<div class="pagination"|<div class="resppages")',
            html, re.S
        )
        if not blocks:
            blocks = re.findall(
                r'<div class="result-item">\s*<article>(.*?)</article>\s*</div>',
                html, re.S
            )

        for block in blocks:
            id_m = re.search(r'href="/ntmsxydt/(\d+)\.html"', block)
            if not id_m:
                continue
            vod_id = id_m.group(1)

            name_m = re.search(
                r'<div class="title">\s*<a[^>]*>([^<]+)</a>', block)
            if name_m:
                vod_name = self._clean(name_m.group(1))
            else:
                alt_m = re.search(r'<img[^>]*alt="([^"]+)"', block)
                vod_name = self._clean(alt_m.group(1)) if alt_m else ""
            if not vod_name:
                continue

            pic_m = re.search(r'<img[^>]*src="([^"]+)"', block)
            vod_pic = self._fix_pic(pic_m.group(1)) if pic_m else ""

            parts = []
            type_m = re.search(r'<span class="movies">([^<]+)</span>', block)
            if type_m:
                parts.append(type_m.group(1).strip())
            rating_m = re.search(r'<span class="rating">\s*评分\s*([\d.]+)',
                                 block)
            if rating_m:
                parts.append(f"⭐{rating_m.group(1)}")
            vod_remarks = " ".join(parts)

            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": vod_remarks,
            })

        seen = set()
        result = []
        for v in videos:
            if v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                result.append(v)
        return result

    def _parse_list(self, html):
        videos = []
        if not html:
            return videos

        blocks = re.findall(
            r'<article[^>]*id="post-\d+"[^>]*class="item[^"]*"[^>]*>'
            r'(.*?)</article>',
            html, re.S
        )
        for block in blocks:
            v = self._parse_home_article(block)
            if v:
                videos.append(v)

        seen = set()
        result = []
        for v in videos:
            if v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                result.append(v)
        return result

    def _get_pagecount(self, html):
        if not html:
            return 1
        m = re.search(r'Page\s+\d+\s+of\s+(\d+)', html)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
        return 2 if 'class="arrow_pag"' in html else 1

    # ═══════════════════════════════════════════════════
    #  详情页字段
    # ═══════════════════════════════════════════════════

    def _parse_detail(self, html, vid):
        name = pic = desc = year = ""
        area = actor = director = score = ""
        vod_class = ""
        duration = ""

        m = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
        if m:
            name = self._clean(m.group(1))

        m = re.search(r'<div class="poster">\s*<img[^>]*src="([^"]+)"', html)
        if m:
            pic = self._fix_pic(m.group(1))
        if not pic:
            m = re.search(r'<meta property="og:image" content="([^"]+)"', html)
            if m:
                pic = self._fix_pic(m.group(1))

        m = re.search(r'<div class="wp-content">(.*?)</div>', html, re.S)
        if m:
            desc = self._clean(m.group(1))
        else:
            m = re.search(r'<meta name="description" content="([^"]+)"', html)
            if m:
                d = m.group(1)
                dm = re.search(r'剧情简介[:：]\s*(.+)$', d)
                desc = self._clean(dm.group(1)) if dm else self._clean(d)

        for m in re.finditer(
                r'<div class="custom_fields">\s*'
                r'<b class="variante">([^<]+)</b>\s*'
                r'<span class="valor">(.*?)</span>\s*'
                r'</div>',
                html, re.S):
            key = self._clean(m.group(1))
            val = self._clean(m.group(2))

            if key == "片名":
                if val:
                    name = val
            elif key == "豆瓣评分":
                sm = re.search(r'<strong>\s*([\d.]+)\s*</strong>', m.group(2))
                score = sm.group(1) if sm else val
            elif key == "播出日期":
                ym = re.search(r'(\d{4})', val)
                if ym:
                    year = ym.group(1)
            elif key == "地区":
                area = val
            elif key == "主演":
                actor = val
            elif key == "导演":
                director = val
            elif key == "类型":
                vod_class = val
            elif key in ("片长", "时长"):
                duration = val

        if not vod_class:
            genres = re.findall(
                r'<div class="sgeneros">(.*?)</div>', html, re.S)
            if genres:
                types = re.findall(r'<a[^>]*>([^<]+)</a>', genres[0])
                vod_class = ",".join(
                    self._clean(t) for t in types if t.strip())

        if not duration:
            m = re.search(r'itemprop="duration"\s+content="PT(\d+)M?"', html)
            if m:
                duration = m.group(1) + "分钟"

        if not year:
            m = re.search(r'<title>(\d{4})[^<]*</title>', html)
            if m:
                year = m.group(1)

        play_froms = []
        play_urls = []

        for m in re.finditer(
                r'id="playlist_(\d+)"[^>]*>'
                r'.*?<h2>([^<]+?)-在线播放</h2>'
                r'.*?<div class="video_list[^"]*">(.*?)</div>',
                html, re.S):
            source_name = m.group(2).strip() or f"源{m.group(1)}"
            ep_block = m.group(3)

            eps = re.findall(
                r'<a[^>]*href="(/ntmsxypy/[^"]+)"[^>]*>([^<]+)</a>',
                ep_block)
            if not eps:
                continue

            ep_list = [f"{n.strip()}${h}" for h, n in eps]
            play_froms.append(source_name)
            play_urls.append("#".join(ep_list))

        if not play_froms:
            eps = re.findall(
                r'<a[^>]*href="(/ntmsxypy/[^"]+)"[^>]*>([^<]+)</a>',
                html)
            if eps:
                ep_list = [f"{n.strip()}${h}" for h, n in eps]
                play_froms = ["飞牛影视"]
                play_urls = ["#".join(ep_list)]

        result = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_content": desc,
            "vod_year": year,
            "vod_play_from": "$$$".join(play_froms),
            "vod_play_url": "$$$".join(play_urls),
        }
        if area:
            result["vod_area"] = area
        if actor:
            result["vod_actor"] = actor
        if director:
            result["vod_director"] = director
        if score:
            result["vod_score"] = score
        if vod_class:
            result["vod_class"] = vod_class
        if duration:
            result["vod_duration"] = duration

        return result

    def _extract_m3u8(self, html):
        if not html:
            return None

        m = re.search(r'(?:var\s+)?player_aaaa\s*=\s*(\{.*?\})\s*[;<]',
                      html, re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                u = d.get("url") or ""
                if u and u.startswith("http"):
                    return u
                if u and "\\/" in u:
                    return u.replace("\\/", "/")
            except Exception:
                pass

        m = re.search(r'''["']([^"']+\.m3u8[^"']*)["']''', html)
        if m:
            u = m.group(1).replace("\\/", "/")
            if u.startswith("//"):
                u = "https:" + u
            if u.startswith("http"):
                return u

        m = re.search(r'(https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*)', html)
        if m:
            return m.group(1).replace("\\/", "/")

        return None

    def _clean(self, s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        s = (s.replace("&nbsp;", " ")
              .replace("&amp;", "&")
              .replace("&quot;", '"')
              .replace("&#39;", "'")
              .replace("&lt;", "<")
              .replace("&gt;", ">"))
        return re.sub(r"\s+", " ", s).strip()

    def _fix_pic(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.siteUrl + url
        return url


# ═══════════════════════════════════════════════════════
#  自检
# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("飞牛影视 TVBox 爬虫源 自检（热门标签版）")
    print("=" * 60)

    s = Spider()

    print("\n=== 分类顺序（热门在最后）===")
    for i, c in enumerate(s.CLASSES, 1):
        print(f"  {i}. {c['type_id']:>3} → {c['type_name']}")

    if not HAS_REQUESTS:
        print("\n[!] 未安装 requests，跳过在线测试。")
        sys.exit(0)

    print("\n=== homeVideoContent() —— TVBox 首页推荐流 ===")
    hv = s.homeVideoContent()
    print(f"共 {len(hv['list'])} 条")
    for v in hv["list"][:5]:
        print(f"  {v['vod_id']:>8} | {v['vod_name'][:24]:<24} | "
              f"{v['vod_remarks']}")

    print("\n=== 热门 → 本周热门 ===")
    r = s.categoryContent("99", "1", True, {"sort": "hot"})
    print(f"共 {len(r['list'])} 条")
    for v in r["list"][:5]:
        print(f"  {v['vod_id']:>8} | {v['vod_name'][:24]:<24} | "
              f"{v['vod_remarks']}")

    print("\n" + "=" * 60)
    print("自检完成")
    print("=" * 60)