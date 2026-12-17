# -*- coding: utf-8 -*-
"""
目标站: 六九影院 (https://www.easga.com)
模板: 苹果CMS (MyTheme风格)
功能: 分类浏览、详情解析、多线路播放列表、搜索、m3u8播放
筛选: 电影/电视剧/综艺/动漫/短剧 全部子类型 + 年份/地区
"""
import re
import json
import urllib.parse
from base.spider import Spider as BaseSpider
import requests
from bs4 import BeautifulSoup


class Spider(BaseSpider):

    def getName(self):
        return "六九影院"

    def init(self, extend=""):
        self.host = "https://www.easga.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; 22127RK46C Build/TKQ1.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/104.0.5112.97 Mobile Safari/537.36",
            "Referer": self.host + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

    def get(self, url):
        try:
            r = requests.get(url, headers=self.headers, timeout=15)
            r.raise_for_status()
            r.encoding = "utf-8"
            return r.text
        except Exception:
            return ""

    # ══════════════════════════════════════════════════════
    #  筛选构造（全部子类型映射）
    # ══════════════════════════════════════════════════════

    def _build_filters(self, tid):
        """根据大分类 tid 返回该分类的筛选项"""
        subtype_map = {
            "1": [  # 电影
                ("全部", ""),
                ("动作片", "5"), ("爱情片", "6"), ("科幻片", "7"),
                ("恐怖片", "8"), ("战争片", "9"), ("喜剧片", "10"),
                ("纪录片", "11"), ("剧情片", "12"),
                ("悬疑片", "28"), ("犯罪片", "29"),
            ],
            "2": [  # 电视剧
                ("全部", ""),
                ("国产剧", "13"), ("港剧", "14"), ("欧美剧", "15"),
                ("韩剧", "16"), ("台湾剧", "32"), ("日本剧", "33"),
                ("海外剧", "34"), ("泰剧", "42"), ("亚洲剧", "60"),
            ],
            "3": [  # 综艺
                ("全部", ""),
                ("国产综艺", "45"), ("日韩综艺", "46"),
                ("港台综艺", "47"), ("欧美综艺", "48"),
            ],
            "4": [  # 动漫 ⭐ 本次新增
                ("全部", ""),
                ("国产动漫", "49"), ("日韩动漫", "50"), ("欧美动漫", "51"),
                ("动漫电影", "52"), ("港台动漫", "53"), ("海外动漫", "54"),
            ],
            "30": [  # 短剧
                ("全部", ""),
                ("有声动漫", "61"), ("女频恋爱", "62"),
                ("反转爽剧", "63"), ("脑洞悬疑", "64"),
                ("年代穿越", "65"), ("古装仙侠", "66"),
                ("现代都市", "67"), ("爽文短剧", "69"),
            ],
            # 预告(55)：暂未获取子类型，仅年份/地区筛选
        }

        year = [("全部", "")] + [(str(y), str(y)) for y in range(2025, 2009, -1)] + [("更早", "更早")]
        area = [("全部", "")] + [
            (n, n) for n in [
                "大陆", "香港", "台湾", "美国", "日本", "韩国",
                "英国", "法国", "德国", "印度", "泰国", "其他",
            ]
        ]

        def _pack(items):
            return [{"n": n, "v": v} for n, v in items]

        result = []
        if tid in subtype_map and subtype_map[tid]:
            result.append({"key": "subtype", "name": "类型", "value": _pack(subtype_map[tid])})
        result.append({"key": "year", "name": "年份", "value": _pack(year)})
        result.append({"key": "area", "name": "地区", "value": _pack(area)})
        return result

    def _parse_extend(self, extend):
        """把 extend 解析成扁平 dict（兼容 dict / JSON 字符串）"""
        ext = {}
        if isinstance(extend, dict):
            ext = {str(k): str(v) for k, v in extend.items() if v not in (None, "")}
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                _d = json.loads(extend)
                if isinstance(_d, dict):
                    ext = {str(k): str(v) for k, v in _d.items() if v not in (None, "")}
            except Exception:
                pass
        return ext

    # ══════════════════════════════════════════════════════
    #  解析工具
    # ══════════════════════════════════════════════════════

    def parse_card(self, el):
        # 原来 ^='/stvvod/' 太严格，改为包含即可（兼容完整 URL / 带参）
        a = el.select_one("a[href*='/stvvod/']")
        if not a:
            return None
        href = str(a.get("href", ""))
        m = re.search(r"/stvvod/(\d+)\.html", href)
        if not m:
            return None
        vid = m.group(1)
        title = str(a.get("title", "") or a.get_text(strip=True))
        pic = ""
        img = el.select_one("img")
        if img:
            pic = str(img.get("data-src", "") or img.get("data-original", "")
                      or img.get("src", "") or "")
            if pic and pic.startswith("/"):
                pic = self.host + pic
        remark = ""
        txt = el.select_one(".module-item-text")
        if txt:
            remark = txt.get_text(strip=True)
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remark,
        }

    def _parse_videos(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        return [v for v in (self.parse_card(el) for el in soup.select(".module-item")) if v]

    def _parse_search_fallback(self, html):
        """宽泛解析搜索结果，兼容多种模板卡片结构"""
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        out, seen = [], set()
        selectors = [
            ".module-item",
            ".module-search-item",
            ".module-card-item",
            ".vodlist_item",
            ".public-list-box",
            ".stui-vodlist__box",
            ".thumb",
            ".v-item",
        ]
        for sel in selectors:
            for el in soup.select(sel):
                a = el.select_one("a[href*='/stvvod/']") or el.find("a", href=True)
                if not a:
                    continue
                href = str(a.get("href", ""))
                m = re.search(r"/stvvod/(\d+)\.html", href)
                if not m:
                    continue
                vid = m.group(1)
                if vid in seen:
                    continue
                seen.add(vid)
                title = str(a.get("title", "") or a.get_text(strip=True))
                if not title:
                    continue
                pic = ""
                img = el.find("img")
                if img:
                    pic = str(img.get("data-src", "") or img.get("data-original", "")
                              or img.get("src", "") or "")
                    if pic.startswith("/"):
                        pic = self.host + pic
                remark = ""
                for rsel in [".module-item-text", ".pic-text",
                             ".module-item-note", ".v-note"]:
                    r = el.select_one(rsel)
                    if r:
                        remark = r.get_text(strip=True)
                        break
                out.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark,
                })
            if out:
                break
        return out

    def _parse_pagecount(self, soup, pg):
        pagecount = int(pg)
        for a in soup.select("a[href*='/stvlist/']"):
            href = str(a.get("href", ""))
            m = re.search(r"/stvlist/\d+-(\d+)\.html", href)
            if m:
                try:
                    pagecount = max(pagecount, int(m.group(1)))
                except Exception:
                    pass
        return max(pagecount, 1)

    # ══════════════════════════════════════════════════════
    #  首页
    # ══════════════════════════════════════════════════════

    def homeContent(self, filter):
        classes = [
            {"type_name": "电影", "type_id": "1"},
            {"type_name": "电视剧", "type_id": "2"},
            {"type_name": "综艺", "type_id": "3"},
            {"type_name": "动漫", "type_id": "4"},
            {"type_name": "短剧", "type_id": "30"},
            {"type_name": "预告", "type_id": "55"},
        ]
        filters = {c["type_id"]: self._build_filters(c["type_id"]) for c in classes}
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        html = self.get(self.host)
        return {"list": self._parse_videos(html)}

    # ══════════════════════════════════════════════════════
    #  分类（支持筛选）
    # ══════════════════════════════════════════════════════

    def _build_list_url(self, tid, pg):
        if int(pg) == 1:
            return f"{self.host}/stvlist/{tid}.html"
        return f"{self.host}/stvlist/{tid}-{pg}.html"

    def _build_search_url(self, tid, pg, year, area):
        params = ["searchtype=5", f"tid={tid}"]
        if year:
            params.append(f"year={urllib.parse.quote(year)}")
        if area:
            params.append(f"area={urllib.parse.quote(area)}")
        if int(pg) > 1:
            params.append(f"page={pg}")
        return f"{self.host}/search.php?" + "&".join(params)

    def categoryContent(self, tid, pg, filter, extend):
        ext = self._parse_extend(extend)
        subtype = ext.get("subtype", "")
        real_tid = subtype if subtype else tid
        year = ext.get("year", "")
        area = ext.get("area", "")
        has_side_filter = bool(year or area)

        html = ""
        if has_side_filter:
            url = self._build_search_url(real_tid, pg, year, area)
            html = self.get(url)

        if not html:
            html = self.get(self._build_list_url(real_tid, pg))

        if not html:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 30, "total": 0}

        soup = BeautifulSoup(html, "html.parser")
        videos = self._parse_videos(html)

        # 回退：带筛选无结果 → 退回基础分类页
        if not videos and has_side_filter:
            html = self.get(self._build_list_url(real_tid, pg))
            if html:
                soup = BeautifulSoup(html, "html.parser")
                videos = self._parse_videos(html)

        return {
            "list": videos,
            "page": pg,
            "pagecount": self._parse_pagecount(soup, pg),
            "limit": 30,
            "total": 99999,
        }

    # ══════════════════════════════════════════════════════
    #  详情
    # ══════════════════════════════════════════════════════

    def detailContent(self, ids):
        vid = ids[0]
        html = self.get(f"{self.host}/stvvod/{vid}.html")
        if not html:
            return {"list": []}

        soup = BeautifulSoup(html, "html.parser")

        title = ""
        h1 = soup.select_one("h1")
        if h1:
            title = h1.get_text(strip=True)
        if not title:
            t = soup.find("title")
            if t:
                title = re.sub(r"\s*[-_|]\s*.{0,20}$", "", t.get_text(strip=True)).strip()
        title = title or f"视频{vid}"

        pic = ""
        for sel in ['.module-item-pic img', '.vodimg img', '.poster img']:
            img = soup.select_one(sel)
            if img:
                pic = str(img.get("data-src", "") or img.get("src", ""))
                if pic and "loading" not in pic:
                    break
        if not pic:
            og = soup.select_one('meta[property="og:image"]')
            if og:
                pic = str(og.get("content", ""))
        if pic and pic.startswith("/"):
            pic = self.host + pic

        desc = ""
        for sel in ['.video-text', '.vodinfo', '.summary', '.content']:
            d = soup.select_one(sel)
            if d:
                desc = d.get_text(strip=True)
                if len(desc) > 10:
                    break

        lines_map = {}
        all_play_a = soup.select("a[href*='/stvplayer/']")
        total_play = len(all_play_a)

        for a2 in all_play_a:
            href = str(a2.get("href", ""))
            ep_text = a2.get_text(strip=True)
            if not href or not ep_text:
                continue
            if ep_text in ["立即播放"] and total_play > 2:
                continue
            m = re.search(r"/stvplayer/\d+-(\d+)-\d+\.html", href)
            line_num = m.group(1) if m else "0"
            line_num = int(line_num) if line_num.isdigit() else 0
            ep_url = self.host + href if href.startswith("/") else href
            if line_num not in lines_map:
                lines_map[line_num] = {}
            if ep_text not in lines_map[line_num]:
                lines_map[line_num][ep_text] = ep_url

        line_names = {0: "秒播", 1: "量子", 2: "新浪", 3: "虎牙", 4: "闪电"}
        play_from_list = []
        play_url_list = []

        for line_num in sorted(lines_map.keys()):
            eps = lines_map[line_num]
            if not eps:
                continue

            def _ep_sort_key(item):
                text = item[0]
                m = re.search(r'第?0*(\d+)', text)
                if m:
                    return (0, int(m.group(1)))
                if text in ["全集", "正片", "立即播放"]:
                    return (2, 0)
                return (1, 0)

            sorted_eps = sorted(eps.items(), key=_ep_sort_key)
            ep_items = [f"{text}${url}" for text, url in sorted_eps]
            if ep_items:
                line_name = line_names.get(line_num, f"线路{line_num + 1}")
                play_from_list.append(line_name)
                play_url_list.append("#".join(ep_items))

        if not play_from_list:
            play_from_list.append("默认线路")
            play_url_list.append(f"播放${self.host}/stvplayer/{vid}-0-0.html")

        return {"list": [{
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_content": desc,
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list),
        }]}

    # ══════════════════════════════════════════════════════
    #  搜索
    # ══════════════════════════════════════════════════════

    def searchContent(self, key, quick, pg="1"):
        if not key:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 30, "total": 0}

        encoded = urllib.parse.quote(key)
        # 多个常见苹果CMS搜索入口，逐个尝试
        urls = [
            f"{self.host}/search.php?searchword={encoded}",
            f"{self.host}/index.php/vod/search.html?wd={encoded}",
            f"{self.host}/vodsearch/-------------.html?wd={encoded}",
            f"{self.host}/search.php?wd={encoded}",
            f"{self.host}/search.php?searchword={encoded}&searchtype=5",
        ]
        if int(pg) > 1:
            urls = [u + ("&" if "?" in u else "?") + f"page={pg}" for u in urls]

        html = ""
        for u in urls:
            h = self.get(u)
            if not h:
                continue
            # 命中"含影片列表"的页面优先（避免拿到首页/错误页）
            if "/stvvod/" in h or "module-item" in h or "module-search-item" in h:
                html = h
                break
            if not html:
                html = h

        if not html:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 30, "total": 0}

        # 先用通用解析
        videos = self._parse_videos(html)
        # 解析不到就用宽泛回退
        if not videos:
            videos = self._parse_search_fallback(html)

        # 解析分页
        soup = BeautifulSoup(html, "html.parser")
        pagecount = int(pg)
        for a in soup.find_all("a", href=True):
            href = str(a.get("href", ""))
            m = re.search(r"[?&]page=(\d+)", href)
            if m:
                try:
                    pagecount = max(pagecount, int(m.group(1)))
                except Exception:
                    pass

        return {
            "list": videos,
            "page": pg,
            "pagecount": max(pagecount, 1),
            "limit": 30,
            "total": 99999,
        }

    # ══════════════════════════════════════════════════════
    #  播放
    # ══════════════════════════════════════════════════════

    def playerContent(self, flag, id, vipFlags):
        try:
            url = id
            if not url.startswith("http"):
                url = self.host + url if url.startswith("/") else self.host + "/" + url
            html = self.get(url)
            if not html:
                return {"parse": 1, "url": url, "header": self.headers}

            soup = BeautifulSoup(html, "html.parser")

            iframe = soup.select_one("iframe")
            if iframe:
                src = str(iframe.get("src", ""))
                if src:
                    if src.startswith("//"):
                        src = "https:" + src
                    elif src.startswith("/"):
                        src = self.host + src
                    if ".m3u8" in src.lower():
                        return {"parse": 0, "playUrl": "", "url": src, "header": json.dumps(self.headers)}
                    iframe_html = self.get(src)
                    if iframe_html:
                        for p in [r"(https?://[^\s'\"<>]+\.m3u8[^\s'\"<>]*)",
                                  r"(https?://[^\s'\"<>]+\.mp4[^\s'\"<>]*)"]:
                            m = re.search(p, iframe_html, re.I)
                            if m:
                                return {"parse": 0, "playUrl": "", "url": m.group(1), "header": json.dumps(self.headers)}

            for script in soup.find_all("script"):
                txt = script.string or ""
                for p in [r"""(https?://[^\s'"<>]+\.m3u8[^\s'"<>]*)""",
                          r"""(https?://[^\s'"<>]+\.mp4[^\s'"<>]*)"""]:
                    m = re.search(p, txt, re.I)
                    if m:
                        return {"parse": 0, "playUrl": "", "url": m.group(1), "header": json.dumps(self.headers)}

            for pattern in [
                r"var\s+url\s*=\s*['\"]([^'\"]+)['\"]",
                r"var\s+src\s*=\s*['\"]([^'\"]+)['\"]",
                r"var\s+video\s*=\s*['\"]([^'\"]+)['\"]",
                r"url:\s*['\"]([^'\"]+)['\"]",
                r"src:\s*['\"]([^'\"]+)['\"]",
            ]:
                m = re.search(pattern, html, re.I)
                if m:
                    video_url = m.group(1)
                    if ".m3u8" in video_url.lower() or ".mp4" in video_url.lower():
                        return {"parse": 0, "playUrl": "", "url": video_url, "header": json.dumps(self.headers)}

            for m in re.finditer(r"['\"](https?://[^'\"<>]+\.m3u8[^'\"<>]*)['\"]", html, re.I):
                return {"parse": 0, "playUrl": "", "url": m.group(1), "header": json.dumps(self.headers)}

            return {"parse": 1, "url": url, "header": self.headers}
        except Exception:
            return {"parse": 0, "playUrl": "", "url": "", "header": json.dumps(self.headers)}

    # ══════════════════════════════════════════════════════
    #  框架预留
    # ══════════════════════════════════════════════════════

    def localProxy(self, param):
        return {"code": 404, "content": ""}

    def isVideoFormat(self, url):
        return ".m3u8" in url.lower() or ".mp4" in url.lower()

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass