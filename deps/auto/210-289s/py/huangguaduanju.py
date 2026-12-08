# coding=utf-8
import re, html, time, requests
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from base.spider import Spider

HOST = "https://hgdju.com"
CATS = [
    ("newest", "最新更新"),
    ("ai-duanju", "AI短剧"),
    ("ai-manju", "AI漫剧"),
    ("chigua", "吃瓜"),
]
RANK_CATS = ["ai-duanju", "ai-manju", "chigua"]


class Spider(Spider):
    def getName(self):
        return "黄瓜短剧"

    def init(self, extend=""):
        self.ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        self.session = requests.Session()
        self.headers = {"User-Agent": self.ua, "Referer": HOST + "/", "Accept-Language": "zh-CN,zh;q=0.9"}
        self._rank_cache = None
        self._rank_time = 0

    def _get(self, url, timeout=15):
        try:
            r = self.session.get(url, headers=self.headers, timeout=timeout)
            r.encoding = "utf-8"
            return r.text
        except Exception:
            return ""

    def _api(self, path, timeout=15):
        try:
            r = self.session.get(HOST + path, headers=self.headers, timeout=timeout)
            return r.json().get("data") or {}
        except Exception:
            return {}

    def _parse_cards(self, page_html):
        # 只取第一个激活网格（最新更新），没有则取全部卡片
        m = (re.search(r'hg-card-grid is-active(.*?)hg-channel-pager', page_html, re.S)
             or re.search(r'hg-search-results(.*?)</section>', page_html, re.S)
             or re.search(r'hg-card-grid">(.*?)hg-channel-pager', page_html, re.S))
        seg = m.group(1) if m else page_html
        items, seen = [], set()
        for card in re.split(r'hg-drama-card__cover', seg)[1:]:
            mid = re.search(r'href="/video/(\d+)/"', card)
            if not mid or mid.group(1) in seen:
                continue
            seen.add(mid.group(1))
            pic = re.search(r'data-src="([^"]+)"', card)
            alt = re.search(r'alt="([^"]+)"', card)
            title = re.search(r'hg-drama-card__title"><a[^>]*>([^<]+)', card)
            ep = re.search(r'data-ep-base="([^"]+)"', card)
            name = html.unescape((title.group(1) if title else (alt.group(1) if alt else "")).strip())
            if not name:
                continue
            pic_url = html.unescape(pic.group(1)) if pic else ""
            if pic_url.startswith("/"):
                pic_url = HOST + pic_url
            items.append({
                "vod_id": mid.group(1),
                "vod_name": name,
                "vod_pic": pic_url,
                "vod_remarks": ep.group(1) if ep else "",
            })
        return items

    def homeContent(self, filter):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CATS]
        classes.append({"type_id": "rank", "type_name": "集数排名"})
        return {"class": classes, "list": self._parse_cards(self._get(HOST + "/newest/"))}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._get(HOST + "/newest/"))}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        if tid == "rank":
            items = self._ranking()
            per = 60
            return {"list": items[(pg - 1) * per: pg * per], "page": pg,
                    "pagecount": max(1, (len(items) + per - 1) // per),
                    "limit": per, "total": len(items)}
        url = "%s/%s/" % (HOST, tid) if pg <= 1 else "%s/%s/%d/" % (HOST, tid, pg)
        page_html = self._get(url)
        pages = re.search(r'data-pages="(\d+)"', page_html)
        return {"list": self._parse_cards(page_html), "page": pg,
                "pagecount": int(pages.group(1)) if pages else pg,
                "limit": 30, "total": 0}

    def _ranking(self):
        if self._rank_cache and time.time() - self._rank_time < 1800:
            return self._rank_cache
        urls = []
        for cat in RANK_CATS:
            first = self._get("%s/%s/" % (HOST, cat))
            pages = re.search(r'data-pages="(\d+)"', first)
            total = int(pages.group(1)) if pages else 1
            urls.append((cat, 1, first))
            for p in range(2, total + 1):
                urls.append((cat, p, None))

        def fetch(entry):
            cat, p, cached = entry
            return cached if cached is not None else self._get("%s/%s/%d/" % (HOST, cat, p), timeout=20)

        best = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            for page_html in ex.map(fetch, urls):
                for it in self._parse_cards(page_html):
                    m = re.search(r'(\d+)\s*集', it["vod_remarks"])
                    ep = int(m.group(1)) if m else 0
                    old = best.get(it["vod_id"])
                    if old is None or ep > old[0]:
                        best[it["vod_id"]] = (ep, it)
        ranked = sorted(best.values(), key=lambda x: -x[0])
        items = []
        for i, (ep, it) in enumerate(ranked, 1):
            it = dict(it)
            it["vod_remarks"] = "第%d名 · %s" % (i, it["vod_remarks"] or "更新至%d集" % ep)
            items.append(it)
        self._rank_cache, self._rank_time = items, time.time()
        return items

    def detailContent(self, ids):
        vid = str(ids[0])
        data = self._api("/api/videos/%s" % vid)
        if not data:
            return {"list": []}
        eps = data.get("episodes") or []
        play = "#".join("%s$%s|%s" % (e.get("title") or ("第%d集" % e.get("ep_num", 1)), vid, e.get("ep_num", 1)) for e in eps)
        if not play:
            play = "第1集$%s|1" % vid
        cover = data.get("cover") or ""
        if cover.startswith("/"):
            cover = HOST + cover
        return {"list": [{
            "vod_id": vid,
            "vod_name": data.get("title") or "",
            "vod_pic": cover,
            "vod_remarks": "更新至%d集" % len(eps) if eps else "",
            "vod_content": data.get("description") or "",
            "vod_year": (data.get("created_at") or "")[:4],
            "vod_actor": " ".join(data.get("tags") or []),
            "vod_play_from": "黄瓜短剧",
            "vod_play_url": play,
        }]}

    def searchContent(self, key, quick, pg="1"):
        page_html = self._get("%s/search/video/%s/" % (HOST, quote(key)))
        return {"list": self._parse_cards(page_html), "page": 1, "pagecount": 1, "limit": 30, "total": 0}

    def playerContent(self, flag, id, vipFlags):
        vid, _, ep = str(id).partition("|")
        data = self._api("/api/videos/%s/play?ep=%s" % (vid, ep or "1"))
        url = data.get("video_url") or ""
        if url:
            return {"parse": 0, "url": url, "header": {"User-Agent": self.ua, "Referer": HOST + "/"}}
        return {"parse": 1, "url": "%s/video/%s/" % (HOST, vid),
                "header": {"User-Agent": self.ua, "Referer": HOST + "/"}}
