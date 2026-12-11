# 黄果短剧 FongMi 爬虫 v1.1.0（Rocky，2026-12-02）
import re
import json
import gzip
import zlib
import urllib.parse
from urllib.parse import urlsplit

from base.spider import Spider as BaseSpider

TIMEOUT_MS = 8000
PAGE_SIZE = 50
COUNT_RE = re.compile(r"共\s*\d+\s*(?:集|首|部|个|条|话|片段)|解析汇聚")


def format_remarks(brand="影视", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = "黄果短剧"
        self.siteUrl = "https://huangguo-parser.yishengheqiu7679.workers.dev"
        self.siteHost = "https://huangguoai.io"
        self.hgKey = "88f1f4f88de7eaf666233b1f4779dbab"
        self.brandName = "影视"
        self.brandActor = "TG群: @channel"
        self.brandDirector = "影视"
        self.lineName = "默认线路"
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
        self.options = {}
        self.classesCache = None
        self.homeCache = None
        self.metaCache = {}
        self.sortFilter = [
            {
                "key": "sort",
                "name": "排序",
                "init": "latest",
                "value": [
                    {"n": "最新更新", "v": "latest"},
                    {"n": "当前热播", "v": "hot"},
                    {"n": "独家原创", "v": "original"},
                    {"n": "随机推荐", "v": "random"}
                ]
            }
        ]
        self.baseClasses = [
            ("ai-duanju", "AI短剧"),
            ("ai-manju", "AI漫剧"),
            ("rank:hot", "热播榜"),
            ("rank:recommend", "推荐榜"),
            ("rank:potential", "潜力榜"),
            ("chigua", "吃瓜·全部"),
            ("chigua:remen", "吃瓜·热门"),
            ("chigua:yuanchuang", "吃瓜·AI原创")
        ]

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            text = str(extend).strip()
            if text.startswith("http"):
                self.options = {"host": text}
            else:
                try:
                    parsed = json.loads(text)
                    self.options = parsed if isinstance(parsed, dict) else {}
                except Exception:
                    self.options = {}
        host = str(self.options.get("host") or "").strip()
        if host.startswith("http"):
            self.siteUrl = host.rstrip("/")
        self.classesCache = None
        self.homeCache = None
        self.metaCache = {}
        return None

    def isVideoFormat(self, url):
        path = urlsplit(str(url or "")).path.lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".ts", ".mkv", ".mpd"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}
        self.classesCache = None
        self.homeCache = None
        self.metaCache = {}
        return None

    def _headers(self):
        return {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "application/json",
            "X-HG-Key": self.hgKey
        }

    def _decode_body(self, resp):
        raw = resp.get("content") or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8", "ignore")
        resp_headers = resp.get("headers") or {}
        enc = ""
        if isinstance(resp_headers, dict):
            enc = resp_headers.get("Content-Encoding") or resp_headers.get("content-encoding") or ""
            if isinstance(enc, list):
                enc = enc[0] if enc else ""
        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    pass
        return raw.decode("utf-8", errors="replace")

    def _fetch(self, url, method="GET", body=None):
        for attempt in range(3):
            options = {"headers": self._headers(), "timeout": TIMEOUT_MS, "buffer": 3}
            if method == "POST":
                options["method"] = "POST"
                options["postType"] = "json"
                options["data"] = body or {}
            try:
                resp = self.net.req(url, options)
            except Exception:
                resp = None
            if resp is not None and not resp.get("error"):
                if int(resp.get("code") or 0) != 200:
                    return ""
                text = self._decode_body(resp)
                if text.strip():
                    return text
            if attempt < 2:
                try:
                    self.net.sleep(500)
                except Exception:
                    pass
        return ""

    def _api(self, path, method="GET", body=None):
        text = self._fetch(self.siteUrl + path, method=method, body=body)
        if not text:
            return {}
        try:
            data = json.loads(text)
        except Exception:
            return {}
        if not isinstance(data, dict) or data.get("error"):
            return {}
        return data

    def _clean(self, s):
        if s is None:
            return ""
        out = re.sub(r"<[^>]+>", "", str(s))
        out = out.replace("&amp;", "&").replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
        return re.sub(r"\s+", " ", out).strip()

    def _pic(self, u):
        u = str(u or "")
        if not u:
            return ""
        if re.match(r"^https?://", u, re.I):
            return self.siteUrl + "/media?url=" + urllib.parse.quote(u, safe="")
        if u.startswith("/"):
            return self.siteUrl + u
        return self.siteUrl + "/" + u

    def _tags(self, x, key):
        out = []
        val = x.get(key)
        if isinstance(val, list):
            for t in val:
                if isinstance(t, str) and t:
                    out.append(t)
        return out

    def _vod_card(self, x, cat_name):
        if not isinstance(x, dict):
            return None
        vid = str(x.get("vod_id") or x.get("id") or "")
        title = self._clean(x.get("vod_name") or x.get("title") or "")
        if not vid or not title:
            return None
        poster = self._pic(x.get("vod_pic") or x.get("cover") or "")
        self.metaCache[vid] = {"pic": poster, "cat": cat_name or ""}
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": poster,
            "vod_remarks": format_remarks(self.brandName, self._clean(x.get("vod_remarks") or "")),
            "style": {"type": "rect", "ratio": 0.75}
        }

    def _site_card(self, x):
        if not isinstance(x, dict):
            return None
        vid = str(x.get("id") or "")
        title = self._clean(x.get("title") or "")
        if not vid or not title:
            return None
        poster = self._pic(x.get("cover") or "")
        try:
            eps = int(x.get("episode_count") or 0)
        except Exception:
            eps = 0
        remarks = ""
        if eps > 0:
            remarks = ("全" + str(eps) + "集") if x.get("is_finished") else ("更新至" + str(eps) + "集")
        if x.get("score"):
            remarks = (remarks + " · " + str(x.get("score")) + "分") if remarks else (str(x.get("score")) + "分")
        self.metaCache[vid] = {"pic": poster, "cat": ""}
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": poster,
            "vod_remarks": format_remarks(self.brandName, remarks),
            "style": {"type": "rect", "ratio": 0.75}
        }

    def _post_card(self, x):
        if not isinstance(x, dict):
            return None
        pid = str(x.get("id") or "")
        title = self._clean(x.get("title") or "")
        if not pid or not title:
            return None
        poster = self._pic(x.get("cover") or "")
        created = self._clean(x.get("created_at") or "")
        self.metaCache["archives_" + pid] = {"pic": poster, "created": created}
        return {
            "vod_id": "archives_" + pid,
            "vod_name": title,
            "vod_pic": poster,
            "vod_remarks": format_remarks(self.brandName, created if created else "吃瓜"),
            "style": {"type": "rect", "ratio": 2.03}
        }

    def _topic_short(self, title):
        t = str(title or "")
        for suf in ("AI成人短剧专辑", "AI短剧专辑", "AI成人漫剧专辑", "AI漫剧专辑", "专辑", "专题"):
            if t.endswith(suf):
                t = t[: -len(suf)]
                break
        t = t.replace("AI", "").replace("成人", "")
        t = re.sub(r"短剧|漫剧", "", t)
        if not t:
            t = str(title or "").replace("AI", "")
        return t[:10]

    def _classes(self):
        if self.classesCache is not None:
            return self.classesCache
        classes = [{"type_id": cid, "type_name": name} for cid, name in self.baseClasses]
        filters = {"ai-duanju": self.sortFilter, "ai-manju": self.sortFilter}
        data = self._api("/api/topics")
        topics = data.get("list") if isinstance(data.get("list"), list) else []
        for it in topics:
            if not isinstance(it, dict) or not it.get("vod_id"):
                continue
            vid = str(it["vod_id"])
            if not vid.startswith("topic_"):
                continue
            slug = vid[6:]
            if not slug:
                continue
            tid = "topic:" + slug
            classes.append({"type_id": tid, "type_name": "专题·" + self._topic_short(it.get("vod_name") or "")})
        self.classesCache = (classes, filters)
        return self.classesCache

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        return page if page >= 1 else 1

    def _empty(self, page):
        return {"list": [], "page": page, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}

    def _exact_result(self, items, page, pagecount, total):
        if not items:
            return self._empty(page)
        try:
            pc = int(pagecount or 0)
        except Exception:
            pc = 0
        try:
            tt = int(total or 0)
        except Exception:
            tt = 0
        if pc < page:
            pc = page
        return {"list": items, "page": page, "pagecount": pc, "limit": PAGE_SIZE, "total": tt}

    def homeContent(self, filter=False):
        classes, filters = self._classes()
        result = {"class": classes}
        if filter:
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        if self.homeCache is not None:
            return {"list": self.homeCache}
        cards = []
        data = self._api("/api/all")
        secs = data.get("sections") if isinstance(data.get("sections"), dict) else {}
        rec = secs.get("recommend") if isinstance(secs.get("recommend"), dict) else {}
        if isinstance(rec.get("list"), list):
            cards = rec["list"]
        if not cards:
            f = self._api("/api/category/ai-duanju?page=1&size=" + str(PAGE_SIZE) + "&sort=latest")
            if isinstance(f.get("list"), list):
                cards = f["list"]
        items = []
        seen = set()
        for raw in cards:
            card = self._vod_card(raw, "")
            if card and card["vod_id"] not in seen:
                seen.add(card["vod_id"])
                items.append(card)
        self.homeCache = items
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        cid = str(tid or "")
        items = []
        pagecount = 1
        total = 0
        if cid in ("ai-duanju", "ai-manju"):
            sort = "latest"
            if isinstance(extend, dict):
                raw = str(extend.get("sort") or "")
                if raw in ("latest", "hot", "original", "random"):
                    sort = raw
            cat_name = "AI短剧" if cid == "ai-duanju" else "AI漫剧"
            d = self._api("/api/category/" + cid + "?page=" + str(page) + "&size=" + str(PAGE_SIZE) + "&sort=" + sort)
            for raw in d.get("list") or []:
                card = self._vod_card(raw, cat_name)
                if card:
                    items.append(card)
            pagecount = d.get("pagecount")
            total = d.get("total")
        elif cid.startswith("rank:"):
            kind = cid[5:]
            if kind in ("hot", "recommend", "potential") and page <= 1:
                r = self._api("/api/ranks/" + kind + "?page=1&size=" + str(PAGE_SIZE))
                for raw in r.get("list") or []:
                    card = self._vod_card(raw, "")
                    if card:
                        items.append(card)
                pagecount = 1
                total = r.get("total")
        elif cid.startswith("topic:"):
            slug = cid[6:]
            if slug and page <= 1:
                t = self._api("/api/topics?slug=" + urllib.parse.quote(slug, safe="") + "&page=1&size=" + str(PAGE_SIZE))
                for raw in t.get("list") or []:
                    card = self._vod_card(raw, "")
                    if card:
                        items.append(card)
                pagecount = 1
                total = t.get("total")
        elif cid.startswith("chigua"):
            cate = "all"
            if cid == "chigua:remen":
                cate = "remen"
            elif cid == "chigua:yuanchuang":
                cate = "yuanchuang"
            elif cid != "chigua":
                cate = ""
            if cate:
                p = self._api("/api/site/posts?cate=" + cate + "&page=" + str(page) + "&size=" + str(PAGE_SIZE))
                pdata = p.get("data") if isinstance(p.get("data"), dict) else {}
                for raw in pdata.get("items") or []:
                    card = self._post_card(raw)
                    if card:
                        items.append(card)
                pagination = pdata.get("pagination") if isinstance(pdata.get("pagination"), dict) else {}
                pagecount = pagination.get("pages")
                total = pagination.get("total")
        return self._exact_result(items, page, pagecount, total)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        keyword = self._clean(key or "")
        if not keyword:
            return self._empty(page)
        items = []
        pagecount = 1
        total = 0
        s = self._api("/api/site/search?q=" + urllib.parse.quote(keyword, safe="") + "&page=" + str(page) + "&size=" + str(PAGE_SIZE))
        sdata = s.get("data") if isinstance(s.get("data"), dict) else {}
        for raw in sdata.get("items") or []:
            card = self._site_card(raw)
            if card:
                items.append(card)
        pagination = sdata.get("pagination") if isinstance(sdata.get("pagination"), dict) else {}
        pagecount = pagination.get("pages")
        total = pagination.get("total")
        if not items and page == 1:
            w = self._api("/api/search/" + urllib.parse.quote(keyword, safe="") + "?page=1&size=" + str(PAGE_SIZE))
            for raw in w.get("list") or []:
                card = self._vod_card(raw, "")
                if card:
                    items.append(card)
            pagecount = w.get("pagecount")
            total = w.get("total")
        return self._exact_result(items, page, pagecount, total)

    def _brand_block(self):
        rule = ""
        for _ in range(28):
            rule += "━"
        return [
            "影视交流群: @channel",
            "当前主站: %s" % self.siteUrl,
            rule
        ]

    def _summary_field(self, value):
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        return text.replace("导演", "导·演")

    def _clean_intro(self, raw):
        lines = []
        for line in str(raw or "").splitlines():
            t = re.sub(r"\s+", " ", line).strip()
            if not t:
                continue
            if "导演" in t:
                continue
            if COUNT_RE.search(t):
                continue
            lines.append(t)
        body = re.sub(r"\s+", " ", " ".join(lines)).strip()
        if not body:
            return ""
        if "导演" in body or COUNT_RE.search(body):
            return ""
        return body

    def _structured_body(self, parts):
        clean = []
        for p in parts:
            t = self._summary_field(p)
            if t:
                clean.append(t)
        body = " · ".join(clean)
        while body and ("导演" in body or COUNT_RE.search(body)):
            segs = body.split(" · ")
            kept = [s for s in segs if "导演" not in s and not COUNT_RE.search(s)]
            if len(kept) == len(segs):
                break
            body = " · ".join(kept)
        if "导演" in body or COUNT_RE.search(body):
            return ""
        return body

    def _content(self, intro_raw, parts):
        lines = self._brand_block()
        body = self._clean_intro(intro_raw)
        if not body:
            body = self._structured_body(parts)
        if body:
            lines.append(body)
        return "\n".join(lines)

    def _post_videos(self, pid):
        d = self._api("/api/site/posts/" + urllib.parse.quote(str(pid), safe="") + "/playback", method="POST", body={})
        data = d.get("data") if isinstance(d.get("data"), dict) else {}
        out = []
        vids = data.get("videos") if isinstance(data.get("videos"), list) else []
        for i, v in enumerate(vids):
            if not isinstance(v, dict) or not v.get("url"):
                continue
            try:
                idx = int(v.get("index")) if v.get("index") is not None else i
            except Exception:
                idx = i
            out.append({"index": idx, "url": str(v["url"])})
        return out

    def _post_detail(self, pid):
        d = self._api("/api/site/posts/" + urllib.parse.quote(str(pid), safe=""))
        data = d.get("data")
        if isinstance(data, dict):
            return data, ""
        return None, str(d.get("msg") or "")

    def _detail_post(self, item_id):
        pid = item_id[9:]
        data = self._api("/api/detail/" + urllib.parse.quote(item_id, safe=""))
        lst = data.get("list") if isinstance(data.get("list"), list) else []
        x = lst[0] if lst else None
        if not isinstance(x, dict):
            raise RuntimeError("黄果短剧吃瓜详情接口异常")
        title = self._clean(x.get("vod_name") or "")
        if not title:
            raise RuntimeError("黄果短剧吃瓜详情无标题，接口异常")
        meta = self.metaCache.get(item_id) or {}
        poster = self._pic(x.get("vod_pic") or "") or meta.get("pic") or ""
        episodes = []
        vids = self._post_videos(pid)
        for i, v in enumerate(vids):
            val = json.dumps({"pid": pid, "idx": v["index"]}, ensure_ascii=False)
            episodes.append("视频" + str(i + 1) + "$" + val)
        if not episodes:
            pd, pd_msg = self._post_detail(pid)
            if pd is None and "不存在" in pd_msg:
                raise ValueError("未找到该视频")
            if pd:
                own = str(pd.get("video_url") or "")
                if re.match(r"^https?:", own, re.I):
                    val = json.dumps({"pid": pid, "idx": 0, "via": "video_url"}, ensure_ascii=False)
                    episodes.append("第1集$" + val)
                else:
                    m = re.search(r"/video/(\d+)/", str(pd.get("content") or ""))
                    if m:
                        val = json.dumps({"vid": m.group(1), "ep": "1", "via": "bridge"}, ensure_ascii=False)
                        episodes.append("第1集$" + val)
        if not episodes:
            raise RuntimeError("黄果短剧吃瓜帖无可播视频，接口异常")
        created = meta.get("created") or ""
        status_text = created or self._clean(x.get("vod_remarks") or "") or "吃瓜"
        parts = [
            "标题：%s" % title,
            "分类：吃瓜",
            "片源：%s" % self.lineName,
            "编号：%s" % item_id
        ]
        vod = {
            "vod_id": item_id,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_remarks": format_remarks(self.brandName, status_text),
            "vod_actor": self.brandActor,
            "vod_director": self.brandDirector,
            "vod_content": self._content("", parts),
            "vod_play_from": self.lineName,
            "vod_play_url": "#".join(episodes),
            "style": {"type": "rect", "ratio": 2.03}
        }
        return {"list": [vod]}

    def _detail(self, video_id):
        item_id = str(video_id or "")
        if not item_id:
            raise ValueError("未找到该视频")
        if item_id.startswith("archives_"):
            return self._detail_post(item_id)
        data = self._api("/api/detail/" + urllib.parse.quote(item_id, safe=""))
        lst = data.get("list") if isinstance(data.get("list"), list) else []
        x = lst[0] if lst else None
        if not isinstance(x, dict):
            raise RuntimeError("黄果短剧详情接口异常")
        title = self._clean(x.get("vod_name") or "")
        if not title:
            raise RuntimeError("黄果短剧详情无标题，接口异常")
        meta = self.metaCache.get(item_id) or {}
        poster = self._pic(x.get("vod_pic") or "") or meta.get("pic") or ""
        if title == item_id and not poster:
            raise ValueError("未找到该视频")
        remarks = self._clean(x.get("vod_remarks") or "")
        desc = x.get("vod_desc") or x.get("description") or ""
        cat_name = meta.get("cat") or ""
        genres = self._tags(x, "vod_tags")
        episodes = []
        eps = x.get("episodes") if isinstance(x.get("episodes"), list) else []
        for i, ep in enumerate(eps):
            if not isinstance(ep, dict):
                continue
            num = str(ep.get("ep") or (i + 1))
            name = self._clean(ep.get("title") or ("第" + num + "集"))
            name = name.replace("$", "").replace("#", "").strip() or ("第" + num + "集")
            val = json.dumps({"vid": item_id, "ep": num}, ensure_ascii=False)
            episodes.append(name + "$" + val)
        if not episodes:
            raise RuntimeError("黄果短剧详情无选集，接口异常")
        parts = ["标题：%s" % title]
        if cat_name:
            parts.append("分类：%s" % cat_name)
        parts.append("片源：%s" % self.lineName)
        parts.append("编号：%s" % item_id)
        vod = {
            "vod_id": item_id,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_remarks": format_remarks(self.brandName, remarks),
            "vod_actor": self.brandActor,
            "vod_director": self.brandDirector,
            "vod_content": self._content(desc, parts),
            "vod_play_from": self.lineName,
            "vod_play_url": "#".join(episodes),
            "style": {"type": "rect", "ratio": 0.75}
        }
        if genres:
            vod["vod_class"] = ",".join(genres)
        if x.get("vod_year"):
            vod["vod_year"] = str(x["vod_year"])
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as e:
            return {"list": [], "msg": str(e)}
        merged = []
        for response in responses:
            merged.extend(response.get("list", []))
        result = dict(responses[0])
        result["list"] = merged
        return result

    def _resolve_post(self, pid, idx):
        vids = self._post_videos(pid)
        picked = None
        for v in vids:
            if v["index"] == idx:
                picked = v
                break
        if picked is None and vids:
            picked = vids[idx] if 0 <= idx < len(vids) else vids[0]
        if picked and picked.get("url"):
            return picked["url"]
        pd, pd_msg = self._post_detail(pid)
        if pd:
            own = str(pd.get("video_url") or "")
            if re.match(r"^https?:", own, re.I):
                return own
            m = re.search(r"/video/(\d+)/", str(pd.get("content") or ""))
            if m:
                d = self._api("/api/play?url=" + urllib.parse.quote(m.group(1), safe="") + "&ep=1")
                if d.get("url"):
                    return str(d["url"])
        return ""

    def _play_result(self, url, headers):
        path = urlsplit(str(url or "")).path.lower()
        result = {"parse": 0, "url": url, "header": headers}
        if not path.endswith((".m3u8", ".mp4", ".flv", ".ts")):
            result["format"] = "hls"
        return result

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        vid = ""
        ep = ""
        pid = ""
        idx = 0
        try:
            data = json.loads(id)
            if isinstance(data, dict):
                vid = str(data.get("vid") or "")
                ep = str(data.get("ep") or "")
                pid = str(data.get("pid") or "")
                try:
                    idx = int(data.get("idx") or 0)
                except Exception:
                    idx = 0
        except Exception:
            pass
        headers = {"User-Agent": self._ua, "Referer": self.siteHost + "/"}
        url = ""
        if vid and ep:
            d = self._api("/api/play?url=" + urllib.parse.quote(vid, safe="") + "&ep=" + urllib.parse.quote(ep, safe=""))
            url = str(d.get("url") or "")
        elif pid:
            url = self._resolve_post(pid, idx)
        if url.startswith("http"):
            return self._play_result(url, headers)
        return {"parse": 1, "playUrl": "", "url": "", "header": headers, "msg": "播放地址解析失败"}

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]

