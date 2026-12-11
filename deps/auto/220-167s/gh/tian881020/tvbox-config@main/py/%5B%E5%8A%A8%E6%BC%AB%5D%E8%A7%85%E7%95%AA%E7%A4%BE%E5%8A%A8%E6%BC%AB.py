# 觅番社动漫 FongMi 爬虫 v1.1.0（Rocky，2026-12-04）
import base64
import gzip
import json
import re
import urllib.parse
import zlib
from urllib.parse import quote

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

DEFAULT_HOST = "https://aniget.org"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
BRAND_ACTOR = "TG群: @channel"
BRAND_DIRECTOR = "影视"
BRAND = "影视"
LINE_NAME = "默认线路"
PAGE_SIZE = 14
TIMEOUT_MS = 8000
VIDEO_EXTS = (
    ".m3u8",
    ".mp4",
    ".flv",
    ".mkv",
    ".avi",
    ".ts",
    ".mpd",
    ".mov",
    ".webm"
)

CATEGORIES = [
    ("update", "最新更新"),
    ("hot", "热门"),
    ("category/2d", "2D动画"),
    ("category/3d", "3D动画"),
    ("category/donjin", "同人作品"),
    ("category/anime", "里番"),
    ("category/real", "真人AI"),
]

ANCHOR_RE = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>', re.I)
PIC_RE = re.compile(r'data-bg=["\']([^"\']+)["\']', re.I)
DURATION_RE = re.compile(r"(\d+:\d{2}(?::\d{2})?)")
TITLE_RE = re.compile(r'card-text-line">([^<]+)')
OG_TITLE_RE = re.compile(r'property="og:title" content="([^"]+)"')
DATA_POSTER_RE = re.compile(r'data-poster="([^"]+)"')
OG_IMAGE_RE = re.compile(r'property="og:image" content="([^"]+)"')
ENCODED_SRC_RE = re.compile(r'data-encoded-src="([^"]+)"')
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
TAG_STRIP_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def decode_entities(text):
    t = str(text or "")
    t = t.replace("&amp;", "&")
    t = t.replace("&lt;", "<")
    t = t.replace("&gt;", ">")
    t = t.replace("&quot;", '"')
    t = re.sub(r"&#0?39;", "'", t)
    t = t.replace("&nbsp;", " ")
    return t


def clean_text(text):
    return WS_RE.sub(" ", decode_entities(str(text or ""))).strip()


def strip_tags(html_text):
    return TAG_STRIP_RE.sub(" ", str(html_text or ""))


def format_remarks(meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = WS_RE.sub(" ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (BRAND, clean_meta)
    return BRAND


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.host = DEFAULT_HOST

    def init(self, extend=""):
        host = ""
        ext = extend
        if isinstance(ext, str) and ext.strip():
            text = ext.strip()
            if text.startswith("http"):
                host = text
            else:
                try:
                    data = json.loads(text)
                    if isinstance(data, dict):
                        host = str(data.get("host") or "")
                except Exception:
                    pass
        elif isinstance(ext, dict):
            host = str(ext.get("host") or "")
        if host.startswith("http"):
            self.host = host.rstrip("/")
        return None

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def _fetch(self, url, referer=None):
        if not url:
            return {"code": 0, "text": "", "err": ""}
        headers = {
            "User-Agent": UA,
            "Referer": referer if referer is not None else (self.host + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        last_err = ""
        for attempt in range(2):
            try:
                resp = self.net.req(url, {
                    "headers": headers,
                    "timeout": TIMEOUT_MS,
                    "buffer": 3
                })
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                return {"code": -1, "text": "", "err": last_err}
            if resp.get("error"):
                last_err = str(resp.get("error"))
                if attempt == 0:
                    continue
                return {"code": -1, "text": "", "err": last_err}
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            headers_out = resp.get("headers") or {}
            enc = ""
            if isinstance(headers_out, dict):
                enc = headers_out.get("Content-Encoding", "") or ""
                if not enc:
                    enc = headers_out.get("content-encoding", "") or ""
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
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("utf-8", errors="ignore")
            if not 200 <= code < 300:
                if code in (451, 403, 429) and attempt == 0:
                    continue
                return {"code": code, "text": text, "err": "HTTP %s" % code}
            return {"code": code, "text": text, "err": ""}
        return {"code": -1, "text": "", "err": last_err}

    def _parse_cards(self, html_text):
        items = []
        body = str(html_text or "")
        if not body:
            return items
        post_re = re.compile(r"^" + re.escape(self.host) + r"/\d+/$")
        seen = set()
        for m in ANCHOR_RE.finditer(body):
            url = decode_entities(m.group(1)).strip()
            if not post_re.match(url):
                continue
            if url in seen:
                continue
            inner = m.group(2) or ""
            if "card-text-line" not in inner:
                continue
            seen.add(url)
            pic = ""
            pm = PIC_RE.search(inner)
            if pm:
                pic = decode_entities(pm.group(1)).strip()
            duration = ""
            head_part = inner.split("card-body")[0]
            dm = DURATION_RE.search(head_part)
            if dm:
                duration = dm.group(1)
            title = ""
            tm = TITLE_RE.search(inner)
            if tm:
                title = clean_text(tm.group(1))
            if not title:
                title = url.rstrip("/").split("/")[-1]
            items.append({
                "vod_id": url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": format_remarks(duration),
                "style": {"type": "rect", "ratio": 0.75}
            })
        return items

    def _page_url(self, path_id, page):
        url = self.host + "/" + str(path_id).strip("/") + "/"
        if page > 1:
            url = url + "page/" + str(page) + "/"
        return url

    def _fetch_listing(self, path_id, page):
        url = self._page_url(path_id, page)
        res = self._fetch(url, self.host + "/")
        html_text = res.get("text", "") if 200 <= res.get("code", 0) < 300 else ""
        items = self._parse_cards(html_text)
        if not items and html_text and page == 1:
            res = self._fetch(url, self.host + "/")
            html_text = res.get("text", "") if 200 <= res.get("code", 0) < 300 else ""
            items = self._parse_cards(html_text)
        return items

    def homeContent(self, filter):
        classes = [{"type_id": cid, "type_name": cname} for cid, cname in CATEGORIES]
        return {"class": classes}

    def homeVideoContent(self):
        return {"list": self._fetch_listing("update", 1)}

    def _page_form(self, items, page):
        if items:
            return {
                "list": items,
                "page": page,
                "pagecount": page + 1,
                "limit": PAGE_SIZE,
                "total": 0
            }
        return {
            "list": [],
            "page": page,
            "pagecount": 1,
            "limit": PAGE_SIZE,
            "total": 0
        }

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        return page

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        cid = str(tid or "").strip()
        if not cid:
            cid = "update"
        items = self._fetch_listing(cid, page)
        return self._page_form(items, page)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        keyword = str(key or "")
        path_id = "search/" + quote(keyword, safe="")
        items = self._fetch_listing(path_id, page)
        return self._page_form(items, page)

    def _brand_block(self):
        lines = [
            "影视官方交流群：@channel",
            "当前主站：" + self.host,
            "━" * 28,
            "━" * 7
        ]
        return "\n".join(lines)

    def _summary(self, title, genres, source_name, aid, related_names):
        block = self._brand_block()
        clean_title = str(title or "").replace("导演", "")
        clean_genres = [str(g or "").replace("导演", "") for g in genres]
        clean_related = [str(n or "").replace("导演", "") for n in related_names]
        fallback = [
            "标题：" + clean_title,
            "分类：" + "、".join(clean_genres),
            "片源：" + source_name,
            "编号：" + aid
        ]
        if clean_related:
            fallback.append("相关推荐：" + " / ".join(clean_related[:6]))
        return block + "\n" + "\n".join(fallback)

    def _extract_detail_date(self, html_text):
        idx = html_text.find("wp-plyr-player")
        if idx == -1:
            return ""
        seg = html_text[idx:idx + 7000]
        text = clean_text(strip_tags(seg))
        dm = DATE_RE.search(text)
        if dm:
            return dm.group(1)
        return ""

    def _detail(self, video_id):
        raw = str(video_id or "")
        post_url = raw
        if post_url and not post_url.startswith("http"):
            post_url = self.host + "/" + post_url.lstrip("/")
        if not post_url:
            return {"list": [], "msg": "未找到该影片"}
        res = self._fetch(post_url, self.host + "/")
        code = res.get("code", 0)
        if code == -1:
            raise RuntimeError("详情页请求失败：%s" % (res.get("err") or "网络错误"))
        if code == 404:
            return {"list": [], "msg": "未找到该影片"}
        if not 200 <= code < 300:
            raise RuntimeError("详情页请求失败：HTTP %s" % code)
        html_text = res.get("text", "")
        if not html_text:
            raise RuntimeError("详情页返回为空")
        tm = OG_TITLE_RE.search(html_text)
        if not tm and not ENCODED_SRC_RE.search(html_text) and not DATA_POSTER_RE.search(html_text):
            return {"list": [], "msg": "未找到该影片"}
        title = post_url
        if tm:
            title = clean_text(tm.group(1))
        poster = ""
        pm = DATA_POSTER_RE.search(html_text)
        if pm:
            poster = decode_entities(pm.group(1)).strip()
        if not poster:
            om = OG_IMAGE_RE.search(html_text)
            if om:
                poster = decode_entities(om.group(1)).strip()
        genres = []
        seen_genre = set()
        tag_re = re.compile(
            r'<a[^>]+href=["\']' + re.escape(self.host) + r'/tag/[^"\']+["\'][^>]*>([^<]+)</a>',
            re.I
        )
        for gm in tag_re.finditer(html_text):
            tag_name = clean_text(gm.group(1))
            if tag_name and tag_name not in seen_genre:
                seen_genre.add(tag_name)
                genres.append(tag_name)
        date = self._extract_detail_date(html_text)
        episode_strs = []
        related_names = []
        first_name = title.replace("$", "_").replace("#", "_")
        episode_strs.append(first_name + "$" + json.dumps({"url": post_url}, ensure_ascii=False))
        related = self._parse_cards(html_text)
        for card in related:
            if card["vod_id"] == post_url:
                continue
            ep_name = card["vod_name"].replace("$", "_").replace("#", "_")
            episode_strs.append(ep_name + "$" + json.dumps({"url": card["vod_id"]}, ensure_ascii=False))
            related_names.append(card["vod_name"])
            if len(episode_strs) >= 15:
                break
        aid = post_url.rstrip("/").split("/")[-1]
        vod = {
            "vod_id": post_url,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_actor": BRAND_ACTOR,
            "vod_director": BRAND_DIRECTOR,
            "vod_remarks": format_remarks(date),
            "vod_content": self._summary(title, genres, LINE_NAME, aid, related_names),
            "vod_play_from": LINE_NAME,
            "vod_play_url": "#".join(episode_strs)
        }
        if date:
            vod["vod_year"] = date[:4]
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as e:
            return {"list": [], "msg": str(e)}
        for response in responses:
            if not response.get("list"):
                return {"list": [], "msg": response.get("msg") or "未找到该影片"}
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {"list": merged}

    def _decode_base64_text(self, encoded):
        cleaned = WS_RE.sub("", str(encoded or ""))
        if not cleaned:
            return ""
        try:
            raw = base64.b64decode(cleaned + "=" * (-len(cleaned) % 4))
            return raw.decode("utf-8")
        except Exception:
            return ""

    def playerContent(self, flag, pid, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        headers = {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Origin": self.host
        }
        post_url = ""
        data = None
        try:
            parsed = json.loads(pid)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            data = None
        if data is not None and data.get("url"):
            post_url = str(data.get("url") or "")
        elif isinstance(pid, str) and pid:
            post_url = pid
        if post_url and not post_url.startswith("http"):
            post_url = self.host + "/" + post_url.lstrip("/")
        if not post_url:
            return {"parse": 0, "msg": "缺少播放标识"}
        res = self._fetch(post_url, self.host + "/")
        html_text = res.get("text", "") if 200 <= res.get("code", 0) < 300 else ""
        mp4 = ""
        if html_text:
            sm = ENCODED_SRC_RE.search(html_text)
            if sm:
                decoded = self._decode_base64_text(sm.group(1))
                if decoded and decoded.startswith("http"):
                    mp4 = decoded.strip()
        if mp4:
            result = {"parse": 0, "url": mp4, "header": headers}
            path = urllib.parse.urlsplit(mp4).path.lower()
            if not path.endswith(VIDEO_EXTS):
                result["format"] = "hls"
            return result
        return {"parse": 1, "playUrl": "", "url": post_url, "header": headers}

    def liveContent(self, url=""):
        return ""

