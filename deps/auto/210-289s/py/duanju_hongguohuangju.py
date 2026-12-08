# -*- coding: utf-8 -*-
# 红果黄剧.py — huangju.net 短剧源
# API: https://api.huangju.net
# 列表 /dramas?page=&pageSize=&category= | 分类 /categories | 详情 /dramas/{slug}
# 播放 /play/{episodeId} -> {url: m3u8, expiresAt}（签名现取现用，不过夜缓存）

import urllib.request
import urllib.parse
import ssl
import json
import time
import http.client
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        def init(self, extend=""):
            pass
        def fetch(self, url, headers=None):
            class R:
                text = ""
            return R()

class Spider(BaseSpider):
    def init(self, extend=""):
        self.host = "https://huangju.net"
        self.api = "https://api.huangju.net"
        self.ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/", "Accept": "application/json"}
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

    def _get(self, url, timeout=15):
        best = ""
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                complete = False
                try:
                    with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as resp:
                        t = resp.read().decode("utf-8", errors="ignore")
                    complete = True
                except http.client.IncompleteRead as e:
                    data = e.partial or b""
                    t = data.decode("utf-8", errors="ignore")
                if len(t) > len(best):
                    best = t
                # 完整读取才直接返回；截断的继续重试
                if complete and len(t) > 100:
                    return t
            except Exception:
                pass
            time.sleep(0.5 * (attempt + 1))
        return best if len(best) > 100 else ""

    def _api(self, path):
        # 分类接口 60KB+ 偶发截断，JSON 解析失败就重试
        for _ in range(3):
            t = self._get(self.api + path)
            if not t:
                continue
            try:
                return json.loads(t)
            except Exception:
                time.sleep(0.5)
                continue
        return {}

    def homeContent(self, filter):
        d = self._api("/categories")
        cats = []
        if isinstance(d, list):
            for c in d:
                # 只留有剧的正常分类：数量>=5 且 slug 正常（过滤 SEO 垃圾分类）
                slug = c.get("slug", "")
                if c.get("dramaCount", 0) >= 5 and len(slug) < 30 and not slug.startswith("mo-gai"):
                    cats.append({"type_id": slug, "type_name": "%s" % c["name"],
                                 "_n": c["dramaCount"]})
        # 按数量排序，成人放最前
        cats.sort(key=lambda x: (0 if x["type_id"] == "adult" else 1, -x["_n"]))
        for c in cats:
            c.pop("_n", None)
        return {"class": [{"type_id": "episodes_rank", "type_name": "集数排名"}] + cats[:30],
                "filters": {}}

    def _items(self, d):
        items = []
        for it in d.get("items", []):
            # 注意：列表返回的 slug 字段是错的（与 id 对不上），必须用 yanyu-{id} 拼详情 slug
            did = it.get("id")
            slug = "yanyu-%s" % did if did else it.get("slug", "")
            items.append({
                "vod_id": slug,
                "vod_name": it.get("title", ""),
                "vod_pic": it.get("coverUrl", ""),
                "vod_remarks": "共%s集 | %.1f分" % (it.get("totalEpisodes", "?"), it.get("score") or 0),
            })
        return items

    def homeVideoContent(self):
        d = self._api("/dramas?page=1&pageSize=20")
        return {"list": self._items(d)}

    _rank_cache = None
    _rank_cache_at = 0.0

    def _ranked_items(self):
        now = time.time()
        if Spider._rank_cache is not None and now - Spider._rank_cache_at < 1800:
            return Spider._rank_cache
        first = self._api("/dramas?page=1&pageSize=60")
        total = int(first.get("total") or 0)
        total_pages = max(1, (total + 59) // 60)
        all_items = list(first.get("items") or [])

        def fetch_page(pg):
            sp = Spider()
            sp.init()
            d = sp._api("/dramas?page=%d&pageSize=60" % pg)
            return d.get("items") or []

        if total_pages > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as ex:
                for items in ex.map(fetch_page, range(2, total_pages + 1)):
                    all_items.extend(items)
        seen = set()
        uniq = []
        for it in all_items:
            if not isinstance(it, dict):
                continue
            did = it.get("id")
            if did in seen:
                continue
            seen.add(did)
            uniq.append(it)
        uniq.sort(key=lambda it: (-int(it.get("totalEpisodes") or 0),
                                  it.get("title") or ""))
        Spider._rank_cache = uniq
        Spider._rank_cache_at = now
        return uniq

    def categoryContent(self, tid, pg, filter, extend):
        if tid == "episodes_rank":
            page = int(pg)
            items = self._ranked_items()
            limit = 20
            total = len(items)
            pagecount = max(1, (total + limit - 1) // limit)
            start = (page - 1) * limit
            vod_list = []
            for i, it in enumerate(items[start:start + limit]):
                did = it.get("id")
                slug = "yanyu-%s" % did if did else it.get("slug", "")
                vod_list.append({
                    "vod_id": slug,
                    "vod_name": it.get("title", ""),
                    "vod_pic": it.get("coverUrl", ""),
                    "vod_remarks": "第%d名 · 共%s集 | %.1f分" % (
                        start + i + 1, it.get("totalEpisodes", "?"),
                        it.get("score") or 0),
                })
            return {"list": vod_list, "page": page, "pagecount": pagecount,
                    "limit": limit, "total": total}
        d = self._api("/dramas?category=%s&page=%s&pageSize=20" % (urllib.parse.quote(tid), pg))
        items = self._items(d)
        total = d.get("total", 0)
        pagecount = (total + 19) // 20 if total else 1
        return {"list": items, "page": int(pg), "pagecount": pagecount, "limit": 20, "total": total}

    def detailContent(self, ids):
        slug = str(ids[0])
        d = self._api("/dramas/%s" % urllib.parse.quote(slug))
        if not d or not d.get("title"):
            return {"list": []}
        eps = []
        for ep in d.get("episodes", []):
            # 播放地址签名现取现用：episode id 拼 play@@，playerContent 里实时调 /play/
            eps.append("%s$play@@%s" % (ep.get("title") or ("第%s集" % ep.get("epNo")), ep.get("id")))
        cat = d.get("category") or {}
        return {"list": [{
            "vod_id": slug,
            "vod_name": d.get("title", ""),
            "vod_pic": d.get("coverUrl", ""),
            "vod_content": (d.get("description") or "")[:200],
            "vod_remarks": "共%s集" % d.get("totalEpisodes", "?"),
            "type_name": cat.get("name", ""),
            "vod_play_from": "huangju",
            "vod_play_url": "#".join(eps),
        }]}

    def _play_url(self, epid):
        # 签名现取现用：每次播放都重新调 /play/ 拿新鲜地址
        # 关键：鉴权靠 CloudFront Signed Cookies，/play/ 响应里 Set-Cookie 下发，
        # 必须把 Cookie 接住传给 TVBox，否则 m3u8 报 MissingKey
        url, cookie = "", ""
        for _ in range(3):
            try:
                req = urllib.request.Request(self.api + "/play/%s" % epid, headers=self.headers)
                with urllib.request.urlopen(req, timeout=15, context=self.ctx) as resp:
                    # 收 Set-Cookie
                    cookies = []
                    for h, v in resp.getheaders():
                        if h.lower() == "set-cookie":
                            cookies.append(v.split(";", 1)[0].strip())
                    cookie = "; ".join(cookies)
                    t = resp.read().decode("utf-8", errors="ignore")
                try:
                    d = json.loads(t)
                    url = d.get("url", "") if isinstance(d, dict) else ""
                    if url:
                        break
                except Exception:
                    pass
            except Exception:
                time.sleep(0.5)
        return url, cookie

    def playerContent(self, flag, id, vipFlags):
        raw = str(id).strip()
        url, cookie = "", ""
        if raw.startswith("play@@"):
            url, cookie = self._play_url(raw.split("@@", 1)[1])
        elif raw.startswith("http"):
            url = raw
        header = {"User-Agent": self.ua, "Referer": self.host + "/"}
        if cookie:
            header["Cookie"] = cookie
        return {"parse": 0, "playUrl": "", "url": url, "header": header}

    def searchContent(self, key, quick, pg="1"):
        d = self._api("/dramas?q=%s&page=%s&pageSize=20" % (urllib.parse.quote(key), pg))
        items = self._items(d)
        total = d.get("total", 0)
        pagecount = (total + 19) // 20 if total else 1
        return {"list": items, "page": int(pg), "pagecount": pagecount, "limit": 20, "total": total}
