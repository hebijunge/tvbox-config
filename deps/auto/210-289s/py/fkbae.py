# -*- coding: utf-8 -*-
# fkbae - https://fkbae.to/
# WordPress 短视频站，沉浸连刷格式
# 列表: /wp-json/wp/v2/posts?per_page=20&page=N（title.rendered / featured_media）
# 封面: content.rendered 内 ARVE ld+json thumbnailUrl（零额外请求），兜底 /wp-json/wp/v2/media/{id}.source_url
# 分类: /wp-json/wp/v2/categories?per_page=30（29个）→ posts?categories={id}
# 播放: content.rendered iframe → /snstrhls.php?fileid={x} → <source src="https://stream.fkbae.to/hls/{x}.m3u8?token=...&expires=..."（token现抓现用不缓存）
# 连刷: feed_stream 分类，点进拼 150 集选集，feed_fetch@@ 懒加载

import re
import ssl
import time
import json
import random
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    from spider import Spider as BaseSpider


class Spider(BaseSpider):
    def getName(self):
        return "fkbae"

    def init(self, extend=""):
        self.host = "https://fkbae.to"
        self.ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept": "application/json, text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        self._cats = None

    def _get(self, url, timeout=12):
        import http.client
        best = ""
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                try:
                    with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as resp:
                        t = resp.read().decode("utf-8", errors="ignore")
                except http.client.IncompleteRead as e:
                    # 截断的 chunked 体：从异常链里捞已读的 partial
                    data = e.partial or b""
                    c = getattr(e, "__cause__", None)
                    while c is not None:
                        data = getattr(c, "partial", b"") or data
                        c = getattr(c, "__cause__", None)
                    t = data.decode("utf-8", errors="ignore")
                if len(t) > len(best):
                    best = t
                if len(t) > 100:
                    return t
            except Exception:
                pass
            time.sleep(0.5 * (attempt + 1))
        # 取 4 次里最长的那次（截断的 JSON 由 _json_any 抢救）
        if best:
            return best
        # TVBox 自带 fetch 兜底
        try:
            r = self.fetch(url, headers=self.headers)
            t = r.text or ""
            if len(t) > 100:
                return t
        except Exception:
            pass
        return ""

    def _abs(self, u):
        if not u:
            return ""
        u = u.replace("\\/", "/").replace("&amp;", "&")
        if u.startswith("http"):
            return u
        return self.host.rstrip("/") + "/" + u.lstrip("/")

    def _clean(self, s):
        s = re.sub(r"<[^>]+>", "", s or "")
        s = s.replace("&amp;", "&").replace("&nbsp;", " ").replace("&#39;", "'")
        return re.sub(r"\s+", " ", s).strip()

    def _json_any(self, t):
        # 截断容错：完整 JSON 直接解析；尾部被截断时逐对象抠出完整的
        try:
            return json.loads(t)
        except Exception:
            pass
        objs, depth, start = [], 0, -1
        instr, esc = False, False
        for i, ch in enumerate(t):
            if instr:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    instr = False
                continue
            if ch == '"':
                instr = True
            elif ch == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == "}":
                if depth > 0:
                    depth -= 1
                    if depth == 0 and start >= 0:
                        try:
                            objs.append(json.loads(t[start:i + 1]))
                        except Exception:
                            pass
                        start = -1
        return objs

    def _api(self, path):
        t = self._get(self.host + path, timeout=12)
        if not t:
            return []
        return self._json_any(t)

    def _cover_of(self, post, media_map=None):
        # 1) content.rendered 内 ARVE ld+json 的 thumbnailUrl（零额外请求）
        try:
            c = post.get("content", {}).get("rendered", "")
            m = re.search(r'["\x22\x27]thumbnailUrl["\x22\x27]\s*:\s*["\x22\x27](https?://[^"\x22\x27\s]+?)["\x22\x27]', c)
            if m:
                return self._abs(m.group(1))
        except Exception:
            pass
        # 2) 批量 media 表（_cards 一次拉好，无额外请求）
        fm = post.get("featured_media")
        if fm and media_map and str(fm) in media_map:
            return self._abs(media_map[str(fm)])
        # 3) 兜底：单个 media 接口（超时短，取不到就空着）
        if fm:
            t = self._get("%s/wp-json/wp/v2/media/%s?_fields=id,source_url" % (self.host, fm), timeout=6)
            if t:
                try:
                    d = self._json_any(t)
                    if isinstance(d, dict) and d.get("source_url"):
                        return self._abs(d["source_url"])
                except Exception:
                    pass
        return ""

    def _media_map(self, posts):
        # 批量拿封面：一次请求解决 N 张图，避免逐个调 media 接口
        ids = []
        for p in posts or []:
            fm = p.get("featured_media")
            if fm and str(fm) not in ids:
                ids.append(str(fm))
        if not ids:
            return {}
        t = self._get("%s/wp-json/wp/v2/media?include=%s&per_page=100&_fields=id,source_url" % (self.host, ",".join(ids[:100])), timeout=10)
        m = {}
        try:
            for d in self._json_any(t) or []:
                if isinstance(d, dict) and d.get("id") and d.get("source_url"):
                    m[str(d["id"])] = d["source_url"]
        except Exception:
            pass
        return m

    def _cards(self, posts):
        cards = []
        seen = set()
        media_map = self._media_map(posts)
        for p in posts or []:
            pid = str(p.get("id", ""))
            if not pid or pid in seen:
                continue
            seen.add(pid)
            title = self._clean((p.get("title") or {}).get("rendered", ""))
            cards.append({
                "vod_id": pid,
                "vod_name": (title[:60] if title else "fkbae video"),
                "vod_pic": self._cover_of(p, media_map),
                "vod_remarks": "",
            })
            if len(cards) >= 60:
                break
        return cards

    def _categories(self):
        if self._cats is not None:
            return self._cats
        cats = []
        for c in self._api("/wp-json/wp/v2/categories?per_page=30&_fields=id,name,count"):
            cid = c.get("id")
            name = self._clean(c.get("name", ""))
            if not cid or not name:
                continue
            if cid == 1 or name.lower() in ("uncategorized", "blog"):
                continue
            cats.append({"type_id": "cat:%s" % cid, "type_name": name})
        self._cats = cats
        return cats

    def homeContent(self, filter):
        classes = [{"type_id": "feed_stream", "type_name": "🔥沉浸连刷"}]
        classes.extend(self._categories())
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        posts = self._api("/wp-json/wp/v2/posts?per_page=20&page=1&_fields=id,title,featured_media")
        return {"list": self._cards(posts)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        if tid == "feed_stream":
            # 沉浸连刷：最新几页随机捞，打乱连刷
            pool = []
            for pgn in (1, 2, 3):
                pool.extend(self._cards(self._api("/wp-json/wp/v2/posts?per_page=20&page=%d&_fields=id,title,featured_media" % pgn)))
            random.shuffle(pool)
            items = [{
                "vod_id": "feed@@%s" % c["vod_id"],
                "vod_name": c["vod_name"],
                "vod_pic": c["vod_pic"],
                "vod_remarks": "连刷起播",
            } for c in pool[:40]]
            return {"list": items, "page": 1, "pagecount": 1, "limit": 40, "total": 40}
        if tid.startswith("cat:"):
            cid = tid.split(":", 1)[1]
            posts = self._api("/wp-json/wp/v2/posts?categories=%s&per_page=20&page=%d&_fields=id,title,featured_media" % (cid, pg))
            items = self._cards(posts)
            return {"list": items, "page": pg, "pagecount": 99, "limit": len(items), "total": 9999}
        return {"list": []}

    def _m3u8_of(self, post_id):
        # post 详情 → iframe snstrhls.php?fileid= → 页面内 <source src="...m3u8?token=...">
        t = self._get("%s/wp-json/wp/v2/posts/%s?_fields=id,content" % (self.host, post_id), timeout=12)
        if not t:
            return ""
        try:
            p = self._json_any(t)
            if isinstance(p, list):
                p = p[0] if p else {}
            content = (p.get("content") or {}).get("rendered", "")
        except Exception:
            return ""
        m = re.search(r'https?://fkbae\.to/snstrhls\.php\?fileid=([A-Za-z0-9]{6,20})', content)
        if not m:
            return ""
        page = self._get("https://fkbae.to/snstrhls.php?fileid=%s" % m.group(1), timeout=12)
        if not page:
            return ""
        sm = re.search(r'<source[^>]*src="(https?://stream\.fkbae\.to/hls/[^"\s]+\.m3u8[^"\s]*)"', page)
        if sm:
            return sm.group(1).replace("&amp;", "&")
        sm = re.search(r'https?://stream\.fkbae\.to/hls/[^"\s]+\.m3u8[^"\s]*', page)
        if sm:
            return sm.group(0).replace("&amp;", "&")
        return ""

    def detailContent(self, ids):
        raw = str(ids[0])
        # ---- 沉浸连刷：150 集选集 ----
        if raw.startswith("feed@@"):
            start_vid = raw.split("@@", 1)[1]
            stream = self._m3u8_of(start_vid)
            pool, seen = [], {start_vid}
            for pgn in range(1, 9):
                for c in self._cards(self._api("/wp-json/wp/v2/posts?per_page=20&page=%d&_fields=id,title,featured_media" % pgn)):
                    if c["vod_id"] not in seen:
                        seen.add(c["vod_id"])
                        pool.append(c["vod_id"])
                if len(pool) >= 150:
                    break
            random.shuffle(pool)
            first = stream if stream else "feed_fetch@@%s" % start_vid
            episodes = ["$%s" % first]
            for v in pool[:150]:
                episodes.append("$feed_fetch@@%s" % v)
            return {"list": [{
                "vod_id": raw,
                "vod_name": "🔥沉浸连刷",
                "vod_pic": "",
                "vod_play_from": "fkbae",
                "vod_play_url": "#".join(episodes),
            }]}
        # ---- 普通详情：标题直出，播放走 playerContent 懒加载 ----
        pid = raw
        title, pic = "fkbae video", ""
        d = self._api("/wp-json/wp/v2/posts/%s?_fields=id,title,featured_media,content" % pid)
        post = d if isinstance(d, dict) else (d[0] if d else {})
        if post:
            title = self._clean((post.get("title") or {}).get("rendered", ""))[:60] or title
            pic = self._cover_of(post)
        return {"list": [{
            "vod_id": pid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_play_from": "fkbae",
            "vod_play_url": "正片$feed_fetch@@%s" % pid,
        }]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id).strip()
        if "@@" in raw:
            pid = raw.split("@@", 1)[1]
        else:
            pid = raw
        url = self._m3u8_of(pid)
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": {"User-Agent": self.ua, "Referer": self.host + "/"},
        }

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        q = urllib.parse.quote(key)
        posts = self._api("/wp-json/wp/v2/posts?search=%s&per_page=20&page=%d&_fields=id,title,featured_media" % (q, pg))
        items = self._cards(posts)
        return {"list": items, "page": pg, "pagecount": 99, "limit": len(items), "total": 9999}
