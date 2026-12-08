# -*- coding: utf-8 -*-
# FYPTT - https://fyptt.to/
# WordPress 短视频站 (竖屏 TikTok/Reels 风格)
# 分类: /{slug}/ (如 /tiktok-ass/)
# 卡片: div.fl-post-grid-post > a[href="{post_url}"] > img[src]
# 播放: 详情页 iframe /fypttstr.php?fileid={id} → <source src="mp4?token="> (parse=0)
# App 内用"短显"按钮可 TikTok 式刷视频

import re
import sys
import os
import ssl
sys.path.insert(0, os.path.dirname(__file__))

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    from spider import Spider as BaseSpider

class Spider(BaseSpider):
    def getName(self):
        return "FYPTT"

    def init(self, extend=""):
        self.host = "https://fyptt.to"
        self.ua = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        self.cats = [
            ("feed_stream", "🔥 沉浸连刷"),
            ("tiktok-porn", "TikTok"),
            ("tiktok-nudes", "Nudes"),
            ("tiktok-boobs", "Boobs"),
            ("tiktok-ass", "Ass"),
            ("tiktok-pussy", "Pussy"),
            ("tiktok-sex", "Sex"),
            ("tiktok-xxx", "XXX"),
            ("sexy-tiktok", "Sexy"),
            ("tiktok-thots", "Thots"),
            ("nsfw-tiktok", "NSFW"),
            ("instagram-porn", "Instagram"),
            ("tiktok-live", "Live"),
        ]

    def _get(self, url):
        try:
            r = self.fetch(url, headers=self.headers)
            txt = r.text or ""
            if len(txt) > 1000:
                return txt
        except Exception:
            pass
        try:
            import urllib.request
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=15, context=self.ctx) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception:
            return ""
        return ""

    def _cards(self, html):
        vods = []
        for m in re.finditer(
            r'<div class="fl-post-grid-post[^"]*">.*?'
            r'<a href="(https?://fyptt\.to/\d+/[^"]+/)"[^>]*>.*?'
            r'<img[^>]*src="([^"]+)"[^>]*>.*?'
            r'<h3[^>]*>.*?<a[^>]*>(.*?)</a>',
            html, re.S
        ):
            link, thumb, title = m.groups()
            title = re.sub(r'<[^>]+>', '', title).strip()
            # vod_id 用详情页地址
            vods.append({
                "vod_id": link,
                "vod_name": title,
                "vod_pic": thumb,
                "vod_remarks": "",
            })
        return vods

    def homeContent(self, filter):
        cats = [{"type_id": slug, "type_name": name} for slug, name in self.cats]
        html = self._get(self.host + "/tiktok-porn/")
        vods = self._cards(html)
        return {"class": cats, "list": vods}

    def homeVideoContent(self):
        return self.categoryContent("tiktok-porn", "1", False, {})

    def categoryContent(self, tid, pg, filter, extend):
        import random
        pg = int(pg)

        # ---- 沉浸连刷：从多个分类随机抓视频 ----
        if tid == "feed_stream":
            pool_slugs = [s for s, _ in self.cats if s != "feed_stream"]
            random.shuffle(pool_slugs)
            raw_cards = []
            for slug in pool_slugs[:4]:
                html = self._get(f"{self.host}/{slug}/")
                cards = self._cards(html)
                if cards:
                    raw_cards.extend(cards)
                if len(raw_cards) >= 40:
                    break
            random.shuffle(raw_cards)
            items = []
            for c in raw_cards[:40]:
                items.append({
                    "vod_id": "feed@@%s" % c["vod_id"],
                    "vod_name": c["vod_name"],
                    "vod_pic": c["vod_pic"],
                    "vod_remarks": "连刷起播",
                })
            return {"list": items, "page": 1, "pagecount": 1, "limit": 40, "total": 40}

        if pg == 1:
            url = f"{self.host}/{tid}/"
        else:
            url = f"{self.host}/{tid}/page/{pg}/"
        html = self._get(url)
        vods = self._cards(html)
        return {"list": vods, "page": pg, "pagecount": 50, "limit": 90, "total": 999999}

    def detailContent(self, ids):
        import random
        raw_id = ids[0]

        # ---- 连刷：把 100+ 视频拼成选集 ----
        if raw_id.startswith("feed@@"):
            start_url = raw_id.split("@@", 1)[1]
            # 抓一批视频做池子
            pool = []
            seen = set([start_url])
            pool_slugs = [s for s, _ in self.cats if s != "feed_stream"]
            random.shuffle(pool_slugs)
            for slug in pool_slugs:
                html = self._get(f"{self.host}/{slug}/")
                for c in self._cards(html):
                    if c["vod_id"] not in seen:
                        seen.add(c["vod_id"])
                        pool.append(c["vod_id"])
                if len(pool) >= 120:
                    break
            random.shuffle(pool)
            episodes = ["$feed_fetch@@%s" % start_url]
            for u in pool[:120]:
                episodes.append("$feed_fetch@@%s" % u)
            return {
                "list": [{
                    "vod_id": raw_id,
                    "vod_name": "🔥 沉浸连刷",
                    "vod_pic": "",
                    "vod_play_from": "FYPTT",
                    "vod_play_url": "#".join(episodes),
                }]
            }

        url = raw_id
        html = self._get(url)
        m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        title = re.sub(r'<[^>]+>', '', m.group(1)).strip() if m else ""
        m2 = re.search(r'<meta property="og:image" content="([^"]+)"', html)
        pic = m2.group(1) if m2 else ""
        return {
            "list": [{
                "vod_id": url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_play_from": "FYPTT",
                "vod_play_url": f"播放${url}",
            }]
        }

    def playerContent(self, flag, id, vipFlags):
        raw = id.strip()
        # 连刷懒加载：真正播到才解析
        if raw.startswith("feed_fetch@@"):
            raw = raw.split("@@", 1)[1]
        html = self._get(raw)
        # 找 iframe
        m = re.search(r'<iframe[^>]*src="([^"]*fypttstr\.php\?fileid=([^"&]+))', html)
        if m:
            iframe_url = m.group(1).replace("&#038;", "&")
            if iframe_url.startswith("/"):
                iframe_url = self.host + iframe_url
            ph = self._get(iframe_url)
            m2 = re.search(r'<source[^>]*src="([^"]+\.mp4[^"]*)"', ph)
            if m2:
                return {"parse": 0, "url": m2.group(1)}
        # 兜底：直接找 mp4
        m3 = re.search(r'(https?://[^"\']+\.mp4[^"\']*)', html)
        if m3:
            return {"parse": 0, "url": m3.group(1)}
        return {"parse": 1, "url": id}

    def searchContent(self, key, quick, pg="1"):
        return {"list": []}

    def isVideoFormat(self, url):
        return True

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]
