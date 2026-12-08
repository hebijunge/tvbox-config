# -*- coding: utf-8 -*-
# 911视频 Spider
# 2026-10-07-v3
# MacCMS URL重写版：/vodtype/{id}/ 分类，/vodtype/{id}-{pg}/ 翻页（尾页链接取总页数）
# /voddetail/{id}/ 详情，/vodplay/{id}-1-1/ 播放页 var player_aaaa 直链无加密
# 搜索 /vodsearch/{kw}-------------.html，翻页 /vodsearch/{kw}----------{pg}---/
# 标题为 HTML 实体，转义+去emoji后入库；封面明文直链
# v3: ext 配置驱动（host/key 可配，换域名不用改代码）；_m3u8_cache 兜底；
#     卡片块级解析；pagecount 取尾页；分集解析兼容多集；playerContent 内容校验重试
import re
import time
import ssl
import json
import html as html_mod
import urllib.request
import urllib.parse

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


DEFAULT_HOST = "https://ltq-idqu-h83.ooxingquonline.com"

# type_id -> type_name（按站内导航顺序）
CATS = [
    ("45", "視頻一区"), ("46", "視頻二区"), ("47", "視頻三区"),
    ("49", "国产情色"), ("50", "日本无码"), ("51", "日本有码"),
    ("52", "中文字幕"), ("53", "欧美极品"), ("54", "动漫精品"),
    ("55", "强奸乱伦"), ("56", "变态另类"), ("57", "自拍偷拍"),
    ("58", "cosplay"), ("59", "女优明星"), ("61", "熟女人妻"),
    ("62", "三级伦理"), ("63", "制服诱惑"), ("64", "主播诱惑"),
    ("65", "国产主播"), ("66", "探花约炮"), ("67", "网曝吃瓜"),
    ("68", "AV解说"), ("69", "荡妇美乳"), ("70", "同性世界"),
    ("71", "网红黑料"), ("72", "传媒剧情"), ("73", "少女萝莉"),
]


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.site_url = DEFAULT_HOST
        self.site_key = ""
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 12) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0.0.0 Mobile Safari/537.36",
        }
        self.ssl_ctx = ssl.create_default_context()
        self.ssl_ctx.check_hostname = False
        self.ssl_ctx.verify_mode = ssl.CERT_NONE
        self._m3u8_cache = {}

    def getName(self):
        return "911视频"

    def init(self, extend=""):
        # ext 配置驱动：{"host": "https://xxx", "key": "..."}
        # 换域名/多站复用不用改代码
        try:
            cfg = json.loads(extend) if extend and extend.strip() else {}
            host = str(cfg.get("host", "")).strip().rstrip("/")
            if host:
                self.site_url = host
            self.site_key = str(cfg.get("key", ""))
        except Exception:
            pass

    def isVideoFormat(self, url):
        return ".m3u8" in url

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def action(self, action):
        return None

    def liveContent(self):
        return {}

    def localProxy(self, params):
        return [200, "text/plain", ""]

    # ---------- 网络 ----------
    def _fetch(self, url, timeout=10, retries=2):
        # 快速重试、快速失败防ANR
        from http.client import IncompleteRead
        last_err = None
        for _ in range(retries + 1):
            try:
                req = urllib.request.Request(url, headers=self.headers,
                                             method="GET")
                with urllib.request.urlopen(req, context=self.ssl_ctx,
                                            timeout=timeout) as resp:
                    try:
                        raw = resp.read()
                    except IncompleteRead as e:
                        if len(e.partial) < 1024:
                            raise
                        raw = e.partial
                enc = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(enc, errors="ignore")
            except Exception as e:
                last_err = e
                time.sleep(0.5)
        raise last_err

    def _abs(self, url):
        if not url:
            return ""
        return urllib.parse.urljoin(f"{self.site_url}/", url)

    # ---------- 工具 ----------
    @staticmethod
    def _clean_text(src):
        # 去 emoji + HTML 实体转义
        if not src:
            return ""
        text = html_mod.unescape(src)
        return re.sub(
            "[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF"
            "\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF"
            "\u2600-\u27BF\u2B00-\u2BFF]", "", text).strip()

    # ---------- 解析 ----------
    def _parse_vod_list(self, html_data):
        # 先切 <li> 块再精细解析，避免图文按索引错位
        cards = []
        seen = set()
        for m in re.finditer(r"<li>(.*?)</li>", html_data, re.S):
            block = m.group(1)
            if 'class="thumbnail"' not in block:
                continue
            m2 = re.search(r'href="(/voddetail/(\d+)/)"', block)
            if not m2:
                continue
            vid = m2.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            m3 = re.search(r'<img\s+src="([^"]+)"[^>]*alt="([^"]*)"', block)
            pic = m3.group(1).strip() if m3 else ""
            title = self._clean_text(m3.group(2)) if m3 else ""
            if not title:
                title = vid
            m4 = re.search(r'<div\s+class="video-info">.*?<p>(.*?)</p>',
                           block, re.S)
            remarks = ""
            if m4:
                remarks = self._clean_text(
                    re.sub(r"<[^>]+>", "", m4.group(1)))
            cards.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })
        return cards

    def _page_count(self, html_data, pg, cards, link_pat):
        # 优先从尾页链接提取总页数，防无限翻页
        try:
            pages = [int(x) for x in re.findall(link_pat, html_data)]
            if pages:
                return max(pages)
        except Exception:
            pass
        if not cards:
            return pg
        return pg + 1

    def _player_aaaa(self, html_data):
        """转义感知的花括号配平提取 var player_aaaa"""
        m = re.search(r"var\s+player_aaaa\s*=\s*", html_data)
        if not m:
            return {}
        seg = html_data[m.end():m.end() + 8000]
        start = seg.find("{")
        if start < 0:
            return {}
        depth, i, in_str, esc = 0, start, None, False
        while i < len(seg):
            c = seg[i]
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif in_str:
                if c == in_str:
                    in_str = None
            elif c in ("'", '"'):
                in_str = c
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        try:
            return json.loads(seg[start:i + 1])
        except Exception:
            return {}

    # ---------- 接口 ----------
    def homeContent(self, filter):
        return {
            "class": [{"type_id": tid, "type_name": name}
                      for tid, name in CATS],
            "filters": {},
        }

    def homeVideoContent(self):
        try:
            html_data = self._fetch(f"{self.site_url}/vodtype/67/")
            cards = self._parse_vod_list(html_data)
        except Exception:
            cards = []
        return {"list": cards[:20]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        tid = str(tid)
        if pg <= 1:
            url = f"{self.site_url}/vodtype/{tid}/"
        else:
            url = f"{self.site_url}/vodtype/{tid}-{pg}/"
        try:
            html_data = self._fetch(url)
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 0, "total": 0}
        cards = self._parse_vod_list(html_data)
        pagecount = self._page_count(
            html_data, pg, cards, rf"/vodtype/{tid}-(\d+)/")
        return {"list": cards, "page": pg, "pagecount": pagecount,
                "limit": len(cards), "total": 0}

    def detailContent(self, ids):
        vid = str(ids[0]).strip()
        try:
            html_data = self._fetch(f"{self.site_url}/voddetail/{vid}/")
        except Exception:
            html_data = ""
        m = re.search(r"<title>([^<]*)</title>", html_data)
        title = self._clean_text(m.group(1)) if m else vid
        title = re.sub(r"[_-]911视频.*$", "", title).strip() or vid
        m = re.search(r'<img[^>]+src="(https?://[^"]+)"', html_data)
        pic = m.group(1) if m else ""
        # 分集解析（本站目前单集，兼容多集连载）
        plays, seen_href = [], set()
        for pm in re.finditer(
                rf'href="(/vodplay/{vid}-\d+-\d+/)"[^>]*>(.*?)</a>',
                html_data, re.S):
            href = pm.group(1)
            if href in seen_href:
                continue
            seen_href.add(href)
            txt = self._clean_text(re.sub(r"<[^>]+>", "", pm.group(2)))
            plays.append((href, txt))
        if not plays:
            plays = [(f"/vodplay/{vid}-1-1/", "")]
        if len(plays) == 1:
            play_url = f"正片${plays[0][0]}"
        else:
            parts = []
            for i, (href, txt) in enumerate(plays, 1):
                name = txt if txt and len(txt) < 20 else f"第{i}集"
                parts.append(f"{name}${href}")
            play_url = "#".join(parts)
        return {"list": [{
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_play_from": "在线播放",
            "vod_play_url": play_url,
        }]}

    def playerContent(self, flag, id, vipFlags):
        # vid 兜底：id 可能是 vid，也可能是 /vodplay/ 路径
        raw_id = str(id).strip()
        vid = raw_id
        m = re.search(r"/vodplay/(\d+)-", raw_id)
        if m:
            vid = m.group(1)
        play_path = raw_id
        url = self._abs(play_path) if play_path.startswith("/") \
            else play_path
        try:
            # 内容校验重试：防止站点返回截断页（200但无player_aaaa）
            html_data = ""
            for _ in range(3):
                html_data = self._fetch(url)
                if "player_aaaa" in html_data:
                    break
                time.sleep(0.5)
            info = self._player_aaaa(html_data)
            play_url = str(info.get("url", "")).strip()
            if play_url and (".m3u8" in play_url or ".mp4" in play_url):
                # 本站实测 encrypt=0，直接交付并缓存
                url = play_url
                self._m3u8_cache[vid] = url
            elif vid in self._m3u8_cache:
                # 兜底：抓取失败时用缓存直链，避免空 URL 播不了
                url = self._m3u8_cache[vid]
        except Exception:
            if vid in self._m3u8_cache:
                url = self._m3u8_cache[vid]
        return {"parse": 0, "url": url,
                "header": {"User-Agent": self.headers["User-Agent"],
                           "Referer": f"{self.site_url}/"}}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        kw = urllib.parse.quote(key)
        if pg <= 1:
            url = f"{self.site_url}/vodsearch/{kw}-------------.html"
        else:
            url = f"{self.site_url}/vodsearch/{kw}----------{pg}---/"
        try:
            html_data = self._fetch(url)
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 0, "total": 0}
        cards = self._parse_vod_list(html_data)
        pagecount = self._page_count(
            html_data, pg, cards, r"vodsearch/.*?----------(\d+)---/")
        return {"list": cards, "page": pg, "pagecount": pagecount,
                "limit": len(cards), "total": 0}
