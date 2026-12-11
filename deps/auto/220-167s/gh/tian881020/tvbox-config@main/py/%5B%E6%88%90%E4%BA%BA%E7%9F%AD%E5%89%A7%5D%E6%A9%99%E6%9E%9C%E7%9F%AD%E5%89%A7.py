# 橙果短剧 FongMi 爬虫 v1.1.0（Rocky，2026-12-02）
import base64
import gzip
import json
import re
import zlib
from urllib.parse import quote, urlsplit

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

TIMEOUT_MS = 8000
PAGE_SIZE = 30
COUNT_COPY_RE = re.compile(r"共\s*\d+\s*(?:集|首|部|个|条|话|片段)")


def format_remarks(brand, meta):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = "橙果短剧"
        self.siteUrl = "https://chengguodj.com"
        self.brandName = "影视"
        self.brandActor = "TG群: @channel"
        self.brandDirector = "影视"
        self.lineName = "橙果专线"
        self.posterRatio = 0.56
        self.pageSize = PAGE_SIZE
        self.ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6.1 Mobile/15E148 Safari/604.1"
        self.playUa = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        self.placeholder = "https://dummyimage.com/600x800/1e293b/ffffff.png&text=NO_COVER"
        self.options = {}
        self.home_cache = None
        self.meta_cache = {}
        self.classes = [
            {"type_id": "yuanchuang", "type_name": "原创短剧"},
            {"type_id": "mogai", "type_name": "魔改短剧"},
            {"type_id": "manju", "type_name": "漫剧"},
            {"type_id": "zhenren", "type_name": "真人短剧"},
            {"type_id": "aiduanju", "type_name": "AI短剧"},
            {"type_id": "browse", "type_name": "片库索引"}
        ]

    def init(self, extend=""):
        options = {}
        if isinstance(extend, dict):
            options = extend
        elif isinstance(extend, str):
            text = extend.strip()
            if text.startswith("http"):
                options = {"host": text}
            elif text:
                try:
                    parsed = json.loads(text)
                except Exception:
                    parsed = {}
                options = parsed if isinstance(parsed, dict) else {}
        self.options = options
        host = str(options.get("host") or "").strip().rstrip("/")
        if host.startswith("http"):
            self.siteUrl = host
        self.home_cache = None
        self.meta_cache = {}
        return None

    def _decode(self, raw, headers):
        if isinstance(raw, str):
            return raw
        data = bytes(raw or b"")
        encoding = ""
        if isinstance(headers, dict):
            for key, value in headers.items():
                if str(key).lower() == "content-encoding":
                    encoding = str(value or "").lower()
                    break
        if data[:2] == b"\x1f\x8b" or "gzip" in encoding:
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        elif "deflate" in encoding:
            try:
                data = zlib.decompress(data)
            except Exception:
                try:
                    data = zlib.decompress(data, -zlib.MAX_WBITS)
                except Exception:
                    pass
        return data.decode("utf-8", "ignore")

    def _fetch(self, url):
        urls = [url]
        if url.startswith("https://"):
            urls.append("http://" + url[8:])
        headers = {
            "User-Agent": self.ua,
            "Referer": self.siteUrl + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
        }
        for target in urls:
            for _ in range(2):
                try:
                    resp = self.net.req(target, {
                        "headers": headers,
                        "timeout": TIMEOUT_MS,
                        "buffer": 3
                    })
                except Exception:
                    resp = None
                if isinstance(resp, dict) and not resp.get("error"):
                    code = int(resp.get("code") or 0)
                    if 200 <= code < 400:
                        text = self._decode(resp.get("content"), resp.get("headers"))
                        if text.strip():
                            return text
        return ""

    def _clean(self, text):
        if not text:
            return ""
        value = str(text)
        value = re.sub(r"<[^>]+>", " ", value)
        value = value.replace("&nbsp;", " ")
        value = value.replace("&amp;", "&")
        value = value.replace("&quot;", '"')
        value = value.replace("&#39;", "'")
        value = value.replace("&lt;", "<")
        value = value.replace("&gt;", ">")
        return re.sub(r"\s+", " ", value).strip()

    def _count_copy(self, text):
        value = str(text or "")
        return "解析汇聚" in value or bool(COUNT_COPY_RE.search(value))

    def _banned(self, text):
        value = str(text or "")
        return "导演" in value or self._count_copy(value)

    def _clean_desc(self, raw):
        if not raw:
            return ""
        text = str(raw)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        kept = []
        for line in text.splitlines():
            clean_line = self._clean(line)
            if not clean_line:
                continue
            if self._banned(clean_line):
                continue
            kept.append(clean_line)
        joined = re.sub(r"\s+", " ", " ".join(kept)).strip()
        if not joined or self._banned(joined):
            return ""
        if joined in ("暂无剧情简介", "暂无简介", "无简介", "暂无"):
            return ""
        return joined

    def _summary_field(self, value):
        field = self._clean(value)
        field = field.replace("导演", "导·演")
        return field

    def _structured_body(self, parts):
        cleaned = []
        for part in parts:
            field = self._summary_field(part)
            if not field:
                continue
            if self._count_copy(field):
                continue
            cleaned.append(field)
        while cleaned:
            line = " · ".join(cleaned)
            if not self._banned(line):
                return line
            cleaned.pop()
        return ""

    def _brand_block(self):
        rule = ""
        for _ in range(28):
            rule += "━"
        return [
            "影视交流群: @channel",
            "当前主站: %s" % self.siteUrl,
            rule
        ]

    def _summary(self, desc, parts):
        lines = self._brand_block()
        body = self._clean_desc(desc)
        if not body:
            body = self._structured_body(parts)
        if body:
            lines.append(body)
        return "\n".join(lines)

    def _pic(self, raw_url):
        if not raw_url:
            return self.placeholder
        url = str(raw_url).replace("\\u002F", "/").replace("\\/", "/").strip().strip("'\"")
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = self.siteUrl + url
        elif not url.startswith("http"):
            url = self.siteUrl + "/" + url
        try:
            encoded = base64.b64encode(url.encode("utf-8")).decode("utf-8")
            encoded = encoded.replace("+", "-").replace("/", "_").rstrip("=")
            return self.siteUrl + "/_img/" + encoded
        except Exception:
            return url

    def _nuxt_arr(self, html):
        if not html:
            return None
        match = re.search(r'<script[^>]+id=["\']__NUXT_DATA__["\'][^>]*>([\s\S]*?)</script>', html, re.I)
        if not match:
            return None
        try:
            arr = json.loads(match.group(1).strip())
        except Exception:
            return None
        return arr if isinstance(arr, list) else None

    def _idx(self, arr, value):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and int(value) < len(arr):
            return arr[int(value)]
        return value

    def _page_meta(self, arr):
        if not arr:
            return 0, 0
        for item in arr:
            if not isinstance(item, dict) or "total_pages" not in item:
                continue
            total = self._idx(arr, item.get("total"))
            pages = self._idx(arr, item.get("total_pages"))
            try:
                total = int(total)
            except Exception:
                total = 0
            try:
                pages = int(pages)
            except Exception:
                pages = 0
            return total, pages
        for item in arr:
            if not isinstance(item, dict) or "totals" not in item:
                continue
            totals = self._idx(arr, item.get("totals"))
            if not isinstance(totals, dict):
                continue
            total = self._idx(arr, totals.get("dramas"))
            try:
                total = int(total)
            except Exception:
                total = 0
            pages = 0
            if total > 0:
                pages = -(-total // self.pageSize)
            return total, pages
        return 0, 0

    def _parse_list(self, html):
        items = []
        arr = self._nuxt_arr(html)
        if not arr:
            return items
        seen = set()
        for item in arr:
            if not isinstance(item, dict):
                continue
            if "title" not in item or ("slug" not in item and "detail_route" not in item):
                continue
            title = self._idx(arr, item.get("title"))
            if not title or not isinstance(title, str):
                continue
            drama_path = self._idx(arr, item.get("detail_route"))
            if not drama_path:
                slug = self._idx(arr, item.get("slug"))
                if slug:
                    drama_path = "/drama/" + str(slug)
            if not drama_path or not isinstance(drama_path, str) or drama_path in seen:
                continue
            cover_obj = self._idx(arr, item.get("cover"))
            final_pic = ""
            if isinstance(cover_obj, dict):
                raw_url = self._idx(arr, cover_obj.get("url"))
                if raw_url and isinstance(raw_url, str):
                    final_pic = self._pic(raw_url)
            eps_val = item.get("total_episode_count")
            if eps_val is None:
                eps_val = item.get("published_episode_count")
            if eps_val is None:
                eps_val = item.get("latest_episode_number")
            eps_num = ""
            eps_is_ref = (
                isinstance(eps_val, (int, float))
                and not isinstance(eps_val, bool)
                and int(eps_val) < len(arr)
                and not isinstance(arr[int(eps_val)], (dict, list))
            )
            if eps_is_ref:
                eps_num = str(arr[int(eps_val)])
            elif eps_val is not None:
                eps_num = str(eps_val)
            meta = eps_num + "集" if eps_num else ""
            seen.add(drama_path)
            card = {
                "vod_id": drama_path,
                "vod_name": self._clean(title),
                "vod_pic": final_pic or self.placeholder,
                "vod_remarks": format_remarks(self.brandName, meta),
                "style": {"type": "rect", "ratio": self.posterRatio}
            }
            items.append(card)
            existing = self.meta_cache.get(drama_path)
            if not existing or existing.get("pic") == self.placeholder or card["vod_pic"] != self.placeholder:
                self.meta_cache[drama_path] = {
                    "title": card["vod_name"],
                    "pic": card["vod_pic"]
                }
        return items

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        return page if page >= 1 else 1

    def _page_result(self, items, page, pagecount, total):
        if not items:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": self.pageSize,
                "total": 0
            }
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": self.pageSize,
            "total": total
        }

    def homeContent(self, filter):
        return {"class": [dict(item) for item in self.classes]}

    def homeVideoContent(self):
        if self.home_cache is not None:
            return {"list": self.home_cache}
        html = self._fetch(self.siteUrl + "/yuanchuang")
        self.home_cache = self._parse_list(html)
        return {"list": self.home_cache}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        cid = str(tid or "yuanchuang").strip("/")
        if page <= 1:
            url = self.siteUrl + "/" + cid
        else:
            url = self.siteUrl + "/" + cid + "/page-" + str(page)
        html = self._fetch(url)
        items = self._parse_list(html)
        total, pages = self._page_meta(self._nuxt_arr(html))
        if pages > 0:
            pagecount = pages if pages >= page else page
            return self._page_result(items, page, pagecount, total)
        pagecount = page + 1 if len(items) >= self.pageSize else page
        return self._page_result(items, page, pagecount, 0)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        keyword = str(key or "").strip()
        if not keyword:
            return self._page_result([], page, 1, 0)
        url = self.siteUrl + "/search/" + quote(keyword, safe="")
        if page > 1:
            url += "/page-" + str(page)
        html = self._fetch(url)
        items = self._parse_list(html)
        total, pages = self._page_meta(self._nuxt_arr(html))
        if pages > 0:
            pagecount = pages if pages >= page else page
            return self._page_result(items, page, pagecount, total)
        pagecount = page + 1 if len(items) >= self.pageSize else page
        return self._page_result(items, page, pagecount, 0)

    def _detail(self, video_id):
        drama_path = str(video_id or "").strip()
        if not drama_path:
            raise ValueError("empty video id")
        if drama_path.startswith("http"):
            detail_url = drama_path
        else:
            detail_url = self.siteUrl + "/" + drama_path.lstrip("/")
        html = self._fetch(detail_url)
        if not html:
            raise RuntimeError("detail fetch failed")
        title = ""
        match = re.search(r"<title>([^<]+)</title>", html, re.I)
        if match:
            title = match.group(1).split("-")[0].replace("在线观看", "").strip()
        pic = ""
        wm = re.search(r'["\'](https?://[^"\']*wlwvch\.cn[^"\']+)["\']', html, re.I)
        if wm:
            pic = self._pic(wm.group(1))
        if not pic:
            cached = self.meta_cache.get(drama_path) or {}
            pic = cached.get("pic") or ""
        desc = ""
        dm = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if dm:
            desc = dm.group(1)
        slug = drama_path.strip("/").split("/")[-1]
        arr = self._nuxt_arr(html)
        episodes = []
        category_name = ""
        related_names = []
        if arr:
            for item in arr:
                if not isinstance(item, dict):
                    continue
                if "total_episode_count" in item and not episodes:
                    tot = self._idx(arr, item.get("total_episode_count"))
                    if isinstance(tot, (int, float)) and not isinstance(tot, bool) and tot > 0:
                        for i in range(1, int(tot) + 1):
                            value = json.dumps({"playPath": "/play/" + slug + "/" + str(i)}, ensure_ascii=False)
                            episodes.append("第" + str(i) + "集$" + value)
                    channel = self._idx(arr, item.get("channel"))
                    if isinstance(channel, dict):
                        channel_name = self._idx(arr, channel.get("name"))
                        if isinstance(channel_name, str) and channel_name:
                            category_name = channel_name
                if "related" in item and not related_names:
                    related = self._idx(arr, item.get("related"))
                    if isinstance(related, list):
                        for entry in related:
                            rel = self._idx(arr, entry)
                            if not isinstance(rel, dict):
                                continue
                            rel_slug = self._idx(arr, rel.get("slug"))
                            rel_title = self._idx(arr, rel.get("title"))
                            if not rel_title or not isinstance(rel_title, str):
                                continue
                            if rel_slug and str(rel_slug) == slug:
                                continue
                            clean_title = self._clean(rel_title)
                            if clean_title and clean_title not in related_names:
                                related_names.append(clean_title)
                            if len(related_names) >= 6:
                                break
        if not episodes:
            links = []
            seen_links = set()
            for lm in re.finditer(r'href=["\'](/play/[^"\']+)["\']', html, re.I):
                play_link = lm.group(1).strip()
                if play_link not in seen_links:
                    seen_links.add(play_link)
                    links.append(play_link)
            for link in links:
                tail = link.split("/")[-1]
                name = ("第" + tail + "集") if re.match(r"^\d+$", tail) else tail
                value = json.dumps({"playPath": link}, ensure_ascii=False)
                episodes.append(name + "$" + value)
        if not episodes and title:
            raise ValueError("橙果详情页无选集，接口异常")
        if not title and not episodes:
            raise ValueError("未找到该视频")
        if not title:
            cached = self.meta_cache.get(drama_path) or {}
            title = str(cached.get("title") or "短剧详情")
        parts = ["标题：%s" % title]
        if category_name:
            parts.append("分类：%s" % category_name)
        parts.append("片源：%s" % self.lineName)
        parts.append("编号：%s" % slug)
        if related_names:
            parts.append("相关推荐：%s" % "、".join(related_names[:6]))
        poster = pic or self.placeholder
        vod = {
            "vod_id": drama_path,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_actor": self.brandActor,
            "vod_director": self.brandDirector,
            "vod_remarks": format_remarks(self.brandName, str(len(episodes)) + "集"),
            "vod_content": self._summary(desc, parts),
            "vod_play_from": self.lineName,
            "vod_play_url": "#".join(episodes),
            "style": {"type": "rect", "ratio": self.posterRatio}
        }
        if category_name:
            vod["type_name"] = category_name
            vod["vod_tag"] = category_name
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

    def _format_for(self, url):
        path = urlsplit(str(url or "")).path.lower()
        if path.endswith((".m3u8", ".mp4", ".flv", ".ts")):
            return ""
        return "hls"

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        play_path = ""
        try:
            data = json.loads(id)
            if isinstance(data, dict):
                play_path = str(data.get("playPath") or "")
        except Exception:
            play_path = str(id or "")
        if play_path and not play_path.startswith("/") and not play_path.startswith("http"):
            play_path = "/" + play_path
        play_url = play_path if play_path.startswith("http") else (self.siteUrl + play_path)
        html = self._fetch(play_url)
        video_url = ""
        arr = self._nuxt_arr(html)
        if arr:
            for item in arr:
                if isinstance(item, str) and ".m3u8" in item and item.startswith("http"):
                    video_url = item
                    break
        if not video_url:
            mm = re.search(r'["\'](https?://[^"\'\s<>\\]+\.m3u8[^"\'\s<>\\]*)["\']', html, re.I)
            if mm:
                video_url = mm.group(1).replace("\\u002F", "/").replace("\\/", "/")
        headers = {
            "User-Agent": self.playUa,
            "Referer": self.siteUrl + "/"
        }
        if video_url.startswith("http"):
            result = {
                "parse": 0,
                "playUrl": "",
                "url": video_url,
                "header": headers
            }
            media_format = self._format_for(video_url)
            if media_format:
                result["format"] = media_format
            return result
        return {
            "parse": 1,
            "playUrl": "",
            "url": play_url,
            "header": headers
        }

    def isVideoFormat(self, url):
        path = urlsplit(str(url or "")).path.lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".ts", ".mkv", ".mpd"))

    def manualVideoCheck(self):
        return False

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]

    def destroy(self):
        self.options = {}
        self.home_cache = None
        self.meta_cache = {}
        return None

