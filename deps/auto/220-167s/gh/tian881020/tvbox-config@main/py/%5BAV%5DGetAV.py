# GetAV FongMi 爬虫 v1.0.0（nl373，2026-12-01）
import re
import json
import gzip
import zlib
import html as html_mod
import urllib.parse

TIMEOUT_MS = 8000

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        pass


def format_seconds(secs):
    try:
        total = int(secs)
    except Exception:
        return ""
    if total <= 0:
        return ""
    hours = total // 3600
    minutes = (total % 3600) // 60
    seconds = total % 60
    if hours > 0:
        return "%02d:%02d:%02d" % (
            hours,
            minutes,
            seconds
        )
    return "%02d:%02d" % (
        minutes,
        seconds
    )


def format_remarks(brand, meta):
    if meta:
        return brand + " · " + meta
    return brand


def _movie_id_from_url(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("http"):
        path = urllib.parse.urlparse(text).path
        text = path.rstrip("/").rsplit("/", 1)[-1]
    return text.strip().lower()


def _to_int(value, default):
    try:
        return int(value)
    except Exception:
        return default


def _clean_text(raw):
    if raw is None:
        return ""
    text = str(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _placeholder_url(text, width, height, is_ctrl):
    palette = [
        ("4f46e5", "7c3aed"),
        ("2563eb", "06b6d4"),
        ("059669", "10b981"),
        ("d97706", "f59e0b"),
        ("dc2626", "ea580c"),
        ("db2777", "f43f5e"),
        ("475569", "334155"),
        ("0891b2", "0284c7")
    ]
    label = (text or "GetAV").strip()
    if is_ctrl:
        bg = "1e293b"
        fg = "f8fafc"
    else:
        digest = zlib.crc32(label.encode("utf-8"))
        pair = palette[digest % len(palette)]
        bg = pair[0]
        fg = pair[1]
    display = label[:12]
    encoded = urllib.parse.quote(display, safe="")
    return (
        "https://dummyimage.com/%dx%d/%s/%s.png&text=%s"
        % (
            width,
            height,
            bg,
            fg,
            encoded
        )
    )


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = "https://getav.me"
        self.staticHost = "https://static.worldstatic.com"
        self.brandActor = "TG群: @channel"
        self.brandDirector = "影视"
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        self.options = {}

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return None

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(
            key in low
            for key in (
                ".m3u8",
                ".mp4",
                ".flv",
                ".mkv",
                ".avi",
                ".ts",
                ".mpd",
                "index.png",
                "index.txt"
            )
        )

    def manualVideoCheck(self):
        return False

    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {
                "code": 0,
                "text": "",
                "bytes": b"",
                "err": "",
                "final_url": ""
            }
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/zh"),
            "Origin": self.siteUrl,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        last_err = ""
        for attempt in range(2):
            try:
                resp = self.net.req(
                    target_url,
                    {
                        "headers": headers,
                        "timeout": TIMEOUT_MS,
                        "buffer": 3
                    }
                )
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    "final_url": target_url
                }
            if resp.get("error"):
                last_err = str(resp.get("error"))
                if attempt == 0:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    "final_url": target_url
                }
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            if not 200 <= code < 300:
                if code in (451, 403, 429) and attempt == 0:
                    continue
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("latin1", errors="ignore")
                return {
                    "code": code,
                    "text": text,
                    "bytes": b"",
                    "err": "HTTP %s" % code,
                    "final_url": target_url
                }
            headers_out = resp.get("headers") or {}
            enc = ""
            if isinstance(headers_out, dict):
                enc = headers_out.get("Content-Encoding", "") or ""
                if isinstance(enc, list):
                    if enc:
                        enc = enc[0]
                    else:
                        enc = ""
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
                text = raw.decode("latin1", errors="ignore")
            return {
                "code": code,
                "text": text,
                "bytes": raw,
                "err": "",
                "final_url": target_url
            }
        return {
            "code": -1,
            "text": "",
            "bytes": b"",
            "err": last_err,
            "final_url": target_url
        }

    def _api_json(self, path):
        res = self._fetch(path)
        if res.get("err"):
            msg = res.get("err")
            try:
                err_data = json.loads(res.get("text", ""))
                if isinstance(err_data, dict):
                    api_msg = err_data.get("message", "")
                    if api_msg:
                        msg = api_msg
            except Exception:
                pass
            raise RuntimeError(msg)
        try:
            parsed = json.loads(res.get("text", ""))
        except Exception:
            raise RuntimeError("invalid JSON")
        return parsed

    def _static_url(self, raw):
        if not raw:
            return ""
        url = str(raw).strip()
        if url.startswith("http"):
            return url
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.staticHost + url
        return self.staticHost + "/" + url

    @staticmethod
    def _mime_of(data):
        if not data:
            return ""
        if len(data) >= 12:
            if data[4:8] == b"ftyp":
                if data[8:12] in (b"avif", b"avis"):
                    return "image/avif"
        if data[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        return ""

    def _proxy_pic(self, url):
        if not url:
            return ""
        try:
            return self.proxyUrl(
                {
                    "type": "img",
                    "url": url
                }
            )
        except Exception:
            return "%s@Referer=%s@User-Agent=%s" % (
                url,
                self.siteUrl + "/",
                urllib.parse.quote(self._ua, safe="")
            )

    def proxy(self, params):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url", "") or "").strip()
        if not url.startswith("http"):
            return [400, "text/plain", b"bad url"]
        try:
            resp = self.net.req(
                url,
                {
                    "headers": {
                        "User-Agent": self._ua,
                        "Referer": self.siteUrl + "/",
                        "Accept": "*/*"
                    },
                    "timeout": TIMEOUT_MS,
                    "buffer": 3
                }
            )
        except Exception:
            return [502, "text/plain", b"proxy fetch failed"]
        if resp.get("error"):
            return [502, "text/plain", b"proxy fetch failed"]
        code = resp.get("code", 0)
        if not 200 <= code < 300:
            return [502, "text/plain", b"proxy upstream error"]
        raw = resp.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 20 * 1024 * 1024:
            return [502, "text/plain", b"body over 20MiB"]
        mime = self._mime_of(raw)
        if not mime:
            return [404, "text/plain", b"bad image data"]
        return [200, mime, raw]

    def _pagination(self, data_obj):
        pagination = data_obj.get("pagination") or {}
        total = pagination.get("total")
        if total is None:
            total = data_obj.get("total")
        total_pages = pagination.get("totalPages")
        if total_pages is None:
            total_pages = data_obj.get("totalPages")
        return total, total_pages

    def _page_result(self, cards, pg, page_size, pagecount, total):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        if not cards:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": page_size,
                "total": 0
            }
        pagecount = _to_int(pagecount, 1)
        if pagecount < 1:
            pagecount = 1
        if total is None:
            total = len(cards)
        else:
            total = _to_int(total, len(cards))
            if total < 0:
                total = len(cards)
        return {
            "list": cards,
            "page": page,
            "pagecount": pagecount,
            "limit": len(cards),
            "total": total
        }

    def _summary(self, title, type_name, vid, rec_names, desc):
        host = self.siteUrl.replace("https://", "").replace("http://", "")
        lines = []
        lines.append("影视官方交流群：@channel")
        lines.append("当前主站：" + host)
        lines.append("━" * 28)
        lines.append("━" * 7)
        if desc:
            lines.append(desc)
        else:
            lines.append("片名：" + title)
            if type_name:
                lines.append("分类：" + type_name)
            lines.append("片源：影视")
            lines.append("编号：" + str(vid))
            if rec_names:
                lines.append("相关推荐：" + "、".join(rec_names[:6]))
        lines.append("━" * 7)
        lines.append("影视 | TG群: @channel")
        return "\n".join(lines)

    def _clean_ep_name(self, name):
        cleaned = _clean_text(name)
        cleaned = cleaned.replace("$", " ")
        cleaned = cleaned.replace("#", " ")
        return cleaned.strip()

    def _movie_card(self, m):
        cid = str(m.get("id", "") or "").strip().lower()
        if not cid or cid.isdigit():
            return None
        title = m.get("title") or cid.upper()
        raw_pic = m.get("localImg") or m.get("img") or ""
        if raw_pic:
            pic = self._proxy_pic(self._static_url(raw_pic))
        else:
            pic = ""
        dur_raw = m.get("videoLength")
        if dur_raw is None:
            dur_raw = m.get("durationSeconds")
        dur_str = format_seconds(dur_raw)
        if dur_str:
            remarks = format_remarks("影视", dur_str)
        else:
            remarks = "影视"
        card = {
            "vod_id": cid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "style": {
                "type": "rect",
                "ratio": 1.49
            }
        }
        return card

    def homeContent(self, filter):
        classes = [
            {
                "type_name": "🔥 最近更新",
                "type_id": "api@@latest"
            },
            {
                "type_name": "📈 热门影片",
                "type_id": "api@@hot"
            },
            {
                "type_name": "✨ 新片上市",
                "type_id": "api@@new-releases"
            },
            {
                "type_name": "无码影片",
                "type_id": "api@@uncensored"
            },
            {
                "type_name": "🈵 有码影片",
                "type_id": "api@@censored"
            },
            {
                "type_name": "🔤 字幕专区",
                "type_id": "api@@subtitle"
            },
            {
                "type_name": "💎 4K 超高清",
                "type_id": "api@@4k"
            },
            {
                "type_name": "📂 类型大全",
                "type_id": "folder@@genres"
            },
            {
                "type_name": "📂 演员大全",
                "type_id": "folder@@stars"
            },
            {
                "type_name": "📂 片商大全",
                "type_id": "folder@@studios"
            },
            {
                "type_name": "📂 番号系列",
                "type_id": "folder@@codes"
            }
        ]
        result = {
            "class": classes
        }
        if filter:
            video_filters = [
                {
                    "key": "sortBy",
                    "name": "排序",
                    "value": [
                        {
                            "n": "最新",
                            "v": "latest"
                        },
                        {
                            "n": "最热",
                            "v": "popular"
                        },
                        {
                            "n": "评分",
                            "v": "rating"
                        },
                        {
                            "n": "时长",
                            "v": "duration"
                        }
                    ]
                },
                {
                    "key": "subtitles",
                    "name": "字幕",
                    "value": [
                        {
                            "n": "全部",
                            "v": ""
                        },
                        {
                            "n": "中文字幕",
                            "v": "true"
                        }
                    ]
                },
                {
                    "key": "resolution",
                    "name": "画质",
                    "value": [
                        {
                            "n": "全部",
                            "v": ""
                        },
                        {
                            "n": "4K超高清",
                            "v": "4k"
                        }
                    ]
                }
            ]
            folder_sort_filters = [
                {
                    "key": "sort",
                    "name": "排序",
                    "value": [
                        {
                            "n": "最热",
                            "v": "popular"
                        },
                        {
                            "n": "名称",
                            "v": "name"
                        },
                        {
                            "n": "数量",
                            "v": "movies"
                        }
                    ]
                }
            ]
            filters = {
                "api@@latest": video_filters,
                "api@@hot": video_filters,
                "api@@new-releases": video_filters,
                "api@@uncensored": video_filters,
                "api@@censored": video_filters,
                "api@@subtitle": video_filters,
                "api@@4k": video_filters,
                "folder@@genres": folder_sort_filters,
                "folder@@studios": folder_sort_filters,
                "folder@@codes": folder_sort_filters,
                "folder@@stars": [
                    {
                        "key": "gender",
                        "name": "性别",
                        "value": [
                            {
                                "n": "女优",
                                "v": "2"
                            },
                            {
                                "n": "男优",
                                "v": "1"
                            }
                        ]
                    },
                    {
                        "key": "sort",
                        "name": "排序",
                        "value": [
                            {
                                "n": "最热",
                                "v": "popular"
                            },
                            {
                                "n": "最新",
                                "v": "latest"
                            },
                            {
                                "n": "数量",
                                "v": "movies"
                            },
                            {
                                "n": "名称",
                                "v": "name"
                            }
                        ]
                    }
                ]
            }
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        try:
            res = self._api_json(
                "/api/movies?category=latest&sortBy=latest&limit=20&page=1&locale=zh"
            )
        except Exception:
            return {"list": []}
        movies = (res.get("data") or {}).get("movies") or []
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        return {"list": v_list}

    def categoryContent(self, tid, pg, filter, extend):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        extend = extend or {}
        tid_text = str(tid or "")
        if tid_text.startswith("folder@@"):
            f_type = tid_text.replace("folder@@", "", 1)
            if f_type == "stars":
                return self._folder_stars(page, extend)
            if f_type == "genres":
                return self._folder_items(page, extend, "genres", "genre")
            if f_type == "studios":
                return self._folder_items(page, extend, "studios", "studio")
            if f_type == "codes":
                return self._folder_items(page, extend, "codes", "code")
            return self._page_result([], page, 40, 1, 0)
        if tid_text.startswith("subfolder@@"):
            return self._subfolder(page, tid_text)
        return self._category_movies(page, tid_text, extend)

    def _folder_stars(self, page, extend):
        gender = str(extend.get("gender", "2") or "")
        sort_type = str(extend.get("sort", "popular") or "popular")
        params = {
            "page": str(page),
            "limit": "24",
            "sort": sort_type,
            "locale": "zh"
        }
        if gender:
            params["gender"] = gender
        path = "/api/stars?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path)
        except Exception:
            return self._page_result([], page, 24, 1, 0)
        data_obj = res.get("data") or {}
        stars = data_obj.get("stars") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for s in stars:
            s_id = str(s.get("id", "") or "").strip()
            base_name = (
                s.get("name")
                or s.get("originalName")
                or s.get("nameJp")
                or ""
            )
            if not base_name:
                continue
            count = s.get("movieCount") or s.get("movie_count") or ""
            if count:
                display_name = base_name + " (" + str(count) + "部)"
                remarks = "影视 · " + str(count) + "部"
            else:
                display_name = base_name
                remarks = "影视"
            raw_avatar = (
                s.get("localAvatar")
                or s.get("avatar")
                or s.get("localImg")
                or s.get("img")
                or ""
            )
            if raw_avatar:
                avatar = self._proxy_pic(self._static_url(raw_avatar))
            else:
                avatar = _placeholder_url(base_name, 300, 300, False)
            sub_id = (
                "subfolder@@star@@"
                + s_id
                + "@@sortBy=popular@@subtitles=@@resolution=@@name="
                + urllib.parse.quote(base_name)
            )
            v_list.append(
                {
                    "vod_id": sub_id,
                    "vod_name": display_name,
                    "vod_pic": avatar,
                    "vod_remarks": remarks,
                    "vod_tag": "folder",
                    "style": {
                        "type": "oval",
                        "ratio": 1.0
                    }
                }
            )
        return self._page_result(v_list, page, 24, total_pages, total)

    def _folder_items(self, page, extend, kind, sub_type):
        sort_type = str(extend.get("sort", "popular") or "popular")
        params = {
            "page": str(page),
            "limit": "100",
            "sort": sort_type,
            "locale": "zh-CN"
        }
        path = "/api/" + kind + "?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path)
        except Exception:
            return self._page_result([], page, 100, 1, 0)
        data_obj = res.get("data") or {}
        items = data_obj.get(kind) or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for item in items:
            if kind == "codes":
                code = str(
                    item.get("code") or item.get("name", "")
                ).strip().upper()
                item_id = code
                name = code
            else:
                item_id = str(item.get("id", "") or "")
                name = (
                    item.get("name")
                    or item.get("originalName", "")
                    or ""
                )
            if not name:
                continue
            count = item.get("movieCount") or item.get("movie_count") or ""
            if count:
                remarks = "影视 · " + str(count) + "部"
            else:
                remarks = "影视"
            sub_id = (
                "subfolder@@"
                + sub_type
                + "@@"
                + item_id
                + "@@sortBy=latest@@subtitles=@@resolution=@@name="
                + urllib.parse.quote(name)
            )
            v_list.append(
                {
                    "vod_id": sub_id,
                    "vod_name": name,
                    "vod_pic": _placeholder_url(name, 640, 360, False),
                    "vod_remarks": remarks,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.78
                    }
                }
            )
        return self._page_result(v_list, page, 100, total_pages, total)

    def _subfolder(self, page, tid_text):
        parts = tid_text.split("@@")
        if len(parts) < 3:
            return self._page_result([], page, 40, 1, 0)
        sub_type = parts[1]
        target_id = parts[2]
        p_dict = {
            "sortBy": "popular" if sub_type == "star" else "latest",
            "subtitles": "",
            "resolution": "",
            "name": target_id
        }
        for p in parts[3:]:
            if "=" in p:
                key, value = p.split("=", 1)
                p_dict[key] = urllib.parse.unquote(value)
        curr_sort = p_dict.get("sortBy", "latest")
        curr_sub = p_dict.get("subtitles", "")
        curr_res = p_dict.get("resolution", "")
        sub_name = p_dict.get("name", target_id)
        if sub_type == "star":
            base_path = "/api/stars/" + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "genre":
            base_path = "/api/genres/" + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "studio":
            base_path = "/api/studios/" + urllib.parse.quote(
                target_id,
                safe=""
            )
        elif sub_type == "code":
            base_path = "/api/codes/" + urllib.parse.quote(
                target_id,
                safe=""
            )
        else:
            return self._page_result([], page, 40, 1, 0)
        params = {
            "page": str(page),
            "limit": "40",
            "sortBy": curr_sort,
            "locale": "zh"
        }
        if curr_sub == "true":
            params["sub"] = "1"
        if curr_res == "4k":
            params["4k"] = "1"
        path = base_path + "?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path)
        except Exception:
            return self._page_result([], page, 40, 1, 0)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        if page == 1:
            sort_next_map = {
                "popular": ("latest", "最热", "最新"),
                "latest": ("duration", "最新", "时长"),
                "duration": ("popular", "时长", "最热")
            }
            next_sort, cur_s_n, next_s_n = sort_next_map.get(
                curr_sort,
                ("popular", curr_sort, "最热")
            )
            sort_tid = (
                "subfolder@@"
                + sub_type
                + "@@"
                + target_id
                + "@@sortBy="
                + next_sort
                + "@@subtitles="
                + curr_sub
                + "@@resolution="
                + curr_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": sort_tid,
                    "vod_name": "🔀 排序: " + cur_s_n + " (点击切换)",
                    "vod_pic": _placeholder_url(
                        "排序:" + cur_s_n,
                        640,
                        430,
                        True
                    ),
                    "vod_remarks": "切至 " + next_s_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
            next_sub = "" if curr_sub == "true" else "true"
            cur_sub_n = "中文字幕" if curr_sub == "true" else "全部版本"
            next_sub_n = "全部版本" if curr_sub == "true" else "中文字幕"
            sub_tid = (
                "subfolder@@"
                + sub_type
                + "@@"
                + target_id
                + "@@sortBy="
                + curr_sort
                + "@@subtitles="
                + next_sub
                + "@@resolution="
                + curr_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": sub_tid,
                    "vod_name": "🔤 字幕: " + cur_sub_n,
                    "vod_pic": _placeholder_url(cur_sub_n, 640, 430, True),
                    "vod_remarks": "切至 " + next_sub_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
            next_res = "" if curr_res == "4k" else "4k"
            cur_res_n = "4K超清" if curr_res == "4k" else "全部画质"
            next_res_n = "全部画质" if curr_res == "4k" else "4K超清"
            res_tid = (
                "subfolder@@"
                + sub_type
                + "@@"
                + target_id
                + "@@sortBy="
                + curr_sort
                + "@@subtitles="
                + curr_sub
                + "@@resolution="
                + next_res
                + "@@name="
                + urllib.parse.quote(sub_name)
            )
            v_list.append(
                {
                    "vod_id": res_tid,
                    "vod_name": "💎 画质: " + cur_res_n,
                    "vod_pic": _placeholder_url(cur_res_n, 640, 430, True),
                    "vod_remarks": "切至 " + next_res_n,
                    "vod_tag": "folder",
                    "style": {
                        "type": "rect",
                        "ratio": 1.49
                    }
                }
            )
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        if not movies:
            total = 0
            total_pages = 1
        return self._page_result(v_list, page, 40, total_pages, total)

    def _category_movies(self, page, tid_text, extend):
        if tid_text.startswith("api@@"):
            cat = tid_text.replace("api@@", "", 1)
        else:
            cat = "latest"
        sort_val = str(extend.get("sortBy", "latest") or "latest")
        params = {
            "category": cat,
            "sortBy": sort_val,
            "limit": "40",
            "page": str(page),
            "locale": "zh"
        }
        if extend.get("subtitles") == "true":
            params["sub"] = "1"
        if extend.get("resolution") == "4k":
            params["4k"] = "1"
        path = "/api/movies?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path)
        except Exception:
            return self._page_result([], page, 40, 1, 0)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        return self._page_result(v_list, page, 40, total_pages, total)

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, (list, tuple)):
            id_list = list(ids)
        else:
            id_list = [str(ids)]
        if len(id_list) == 1:
            single = str(id_list[0] or "")
            if single.startswith("subfolder@@"):
                return self.categoryContent(single, 1, None, None)
        responses = []
        for video_id in id_list:
            responses.append(self._detail(video_id))
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg", "详情解析失败")
                }
        merged = []
        for response in responses:
            merged.extend(response.get("list") or [])
        result = dict(responses[0])
        result["list"] = merged
        return result

    def _detail(self, video_id):
        code = str(video_id or "").strip().lower()
        if not code:
            return {"list": [], "msg": "缺少影片 ID"}
        try:
            res = self._api_json(
                "/api/movies/" + urllib.parse.quote(code, safe="")
            )
        except Exception as e:
            return {"list": [], "msg": str(e) or "详情解析失败"}
        data = res.get("data") or {}
        if not data or not data.get("id"):
            return {"list": [], "msg": "影片不存在或已下架"}
        title = _clean_text(data.get("title")) or code.upper()
        raw_pic = data.get("localImg") or data.get("img") or ""
        if raw_pic:
            pic = self._proxy_pic(self._static_url(raw_pic))
            bg = self._static_url(raw_pic)
        else:
            pic = ""
            bg = ""
        stars = data.get("stars") or []
        actor_names = []
        for star in stars:
            star_name = _clean_text(star.get("name"))
            if star_name:
                actor_names.append(star_name)
        if actor_names:
            actor_str = ", ".join(actor_names) + " " + self.brandActor
        else:
            actor_str = self.brandActor
        genres = data.get("genres") or []
        genre_names = []
        for genre in genres:
            genre_name = _clean_text(genre.get("name"))
            if genre_name:
                genre_names.append(genre_name)
        if genre_names:
            type_str = " / ".join(genre_names)
        else:
            type_str = "情色"
        dur_raw = data.get("videoLength")
        if dur_raw is None:
            dur_raw = data.get("durationSeconds")
        dur_str = format_seconds(dur_raw)
        if dur_str:
            remarks = format_remarks("影视", dur_str)
        else:
            remarks = "影视"
        desc = _clean_text(data.get("description") or data.get("plot") or "")
        related = data.get("relatedMovies") or []
        rec_names = []
        for rec in related:
            rec_title = _clean_text(rec.get("title"))
            if rec_title:
                rec_names.append(rec_title)
        rank_map = {
            "raw_1080p": 4,
            "raw_720p": 3,
            "raw_480p": 2,
            "raw_240p": 1
        }
        label_map = {
            "raw_1080p": "正片 1080P",
            "raw_720p": "高清 720P",
            "raw_480p": "标清 480P",
            "raw_240p": "流畅 240P"
        }
        video_sources = data.get("videoSources") or []
        ranked = []
        for vs in video_sources:
            s_url = vs.get("url", "")
            if not s_url:
                continue
            s_type = str(vs.get("type", "") or "")
            rank = rank_map.get(s_type, 0)
            try:
                prio = int(vs.get("priority", 0) or 0)
            except Exception:
                prio = 0
            ranked.append((rank, prio, s_type, s_url))
        ranked.sort(reverse=True)
        episodes = []
        for rank, prio, s_type, s_url in ranked:
            label = label_map.get(s_type, s_type or "默认线路")
            episodes.append(
                self._clean_ep_name(label) + "$" + s_url
            )
        if not episodes:
            if data.get("localM3u8Path4k"):
                episodes.append(
                    "超清 4K$"
                    + self._static_url(data.get("localM3u8Path4k"))
                )
            if data.get("localM3u8Path"):
                episodes.append(
                    "高清 1080P$"
                    + self._static_url(data.get("localM3u8Path"))
                )
            if data.get("localM3u8PathUc"):
                episodes.append(
                    "无码专线$"
                    + self._static_url(data.get("localM3u8PathUc"))
                )
        preview = data.get("previewVideoUrl")
        if preview:
            episodes.append(
                "精彩预告$" + self._static_url(preview)
            )
        for rec in related:
            rec_id = str(rec.get("id", "") or "").strip().lower()
            rec_title = _clean_text(rec.get("title"))
            if not rec_id or not rec_title:
                continue
            rec_name = self._clean_ep_name(rec_title)
            if not rec_name:
                continue
            rec_url = self.siteUrl + "/zh/videos/" + rec_id
            episodes.append(rec_url + "@@@" + rec_name)
        if not episodes:
            return {"list": [], "msg": "该影片暂无可用线路"}
        content = self._summary(
            title,
            type_str,
            code.upper(),
            rec_names,
            desc
        )
        escaped = content.replace("&", "&amp;")
        escaped = escaped.replace("<", "&lt;")
        escaped = escaped.replace(">", "&gt;")
        vod = {
            "vod_id": code,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": bg,
            "vod_background": bg,
            "vod_banner": bg,
            "type_name": type_str,
            "vod_year": str(data.get("date", "") or "")[:4],
            "vod_area": "日本",
            "vod_remarks": remarks,
            "vod_actor": actor_str,
            "vod_director": self.brandDirector,
            "vod_content": escaped,
            "vod_play_from": "默认线路",
            "vod_play_url": "#".join(episodes)
        }
        return {"list": [vod]}

    def _direct_play(self, url, headers):
        if not url:
            return {"parse": 0, "msg": "无播放地址"}
        result = {
            "parse": 0,
            "url": url,
            "header": headers
        }
        path = urllib.parse.urlparse(url).path
        if not path.lower().endswith(".m3u8"):
            result["format"] = "hls"
        return result

    def _resolve_movie_play(self, movie_id, headers):
        detail = self._detail(movie_id)
        if not detail.get("list"):
            return {
                "parse": 0,
                "msg": detail.get("msg", "影片解析失败")
            }
        vod = detail["list"][0]
        play_url = vod.get("vod_play_url", "")
        if not play_url:
            return {"parse": 0, "msg": "该影片暂无可用线路"}
        first = play_url.split("#", 1)[0]
        if "$" in first:
            direct = first.split("$", 1)[1]
        else:
            direct = first
        return self._direct_play(direct, headers)

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/zh",
            "Origin": self.siteUrl
        }
        if not raw:
            return {"parse": 0, "msg": "无播放地址"}
        if "@@@" in raw:
            head = raw.split("@@@", 1)[0].strip()
            movie_id = _movie_id_from_url(head)
            if not movie_id:
                return {"parse": 0, "msg": "无播放地址"}
            return self._resolve_movie_play(movie_id, headers)
        if raw.startswith("http"):
            return self._direct_play(raw, headers)
        return self._resolve_movie_play(raw.lower(), headers)

    def searchContent(self, key, quick, pg="1"):
        page = _to_int(pg, 1)
        if page < 1:
            page = 1
        params = {
            "q": str(key or "").strip(),
            "sortBy": "latest",
            "limit": "40",
            "page": str(page),
            "locale": "zh"
        }
        path = "/api/search?" + urllib.parse.urlencode(params)
        try:
            res = self._api_json(path)
        except Exception:
            return self._page_result([], page, 40, 1, 0)
        data_obj = res.get("data") or {}
        movies = data_obj.get("movies") or []
        total, total_pages = self._pagination(data_obj)
        v_list = []
        for m in movies:
            card = self._movie_card(m)
            if card:
                v_list.append(card)
        return self._page_result(v_list, page, 40, total_pages, total)

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def destroy(self):
        self.options = {}
        return None

