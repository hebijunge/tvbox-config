# -*- coding: utf-8 -*-
"""屠夫电影网（tufukaw.com）TVBox Python 爬虫，支持筛选。

适配 CatVod/TVBox 的 Python Spider 接口：
    init / homeContent / homeVideoContent / categoryContent /
    searchContent / detailContent / playerContent

特点：
- 只使用 Python 标准库，不需要 requests、lxml 或第三方解析库。
- 列表和详情直接解析站点服务端输出的 HTML。
- 自动读取 /s/{分类}.html 的分类、地区、年份、语言、字母筛选，并增加排序。
- 搜索走站点公开的 ajax/suggest JSON 接口；不绕过验证码。
- 播放页解析 player_aaaa，支持 encrypt=0/1/2。
"""

import base64
import html as html_lib
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

try:
    from base.spider import Spider as BaseSpider
except ImportError:  # 便于脱离 TVBox 本地测试
    class BaseSpider(object):
        pass


DEFAULTS = {
    "base_url": "https://tufukaw.com",
    "timeout": 15,
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}

# 站点主导航；/t/ 是频道专题页，/s/ 才是真正带筛选和分页的目录页。
CATEGORIES = [
    {"type_id": "dianying", "type_name": "电影"},
    {"type_id": "lianxuju", "type_name": "连续剧"},
    {"type_id": "zongyi", "type_name": "综艺"},
    {"type_id": "dongman", "type_name": "动漫"},
]

FILTER_NAMES = {
    "type": "类型",
    "area": "地区",
    "year": "年份",
    "lang": "语言",
    "letter": "字母",
}

FILTER_KEYS_BY_LABEL = {
    "分类": "type",
    "类型": "type",
    "地区": "area",
    "年份": "year",
    "语言": "lang",
    "字母": "letter",
}

SORT_FILTER = {
    "key": "by",
    "name": "排序",
    "init": "time",
    "value": [
        {"n": "按时间", "v": "time"},
        {"n": "按人气", "v": "hits"},
        {"n": "按评分", "v": "score"},
    ],
}


def clean_html(value):
    """把 HTML 片段变成纯文本，并去掉会破坏 TVBox 分隔符的字符。"""
    text = "" if value is None else str(value)
    text = re.sub(r"<script\b[^>]*>.*?</script>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text.replace("$$$", " ").replace("$", " ").replace("#", " ").strip()


class Spider(BaseSpider):
    def init(self, extend=""):
        options = dict(DEFAULTS)
        if isinstance(extend, dict):
            options.update(extend)
        elif isinstance(extend, str) and extend.strip():
            try:
                parsed = json.loads(extend)
                if isinstance(parsed, dict):
                    options.update(parsed)
            except Exception:
                pass

        self.base_url = str(options["base_url"]).rstrip("/")
        self.timeout = int(options["timeout"])
        self.user_agent = str(options["user_agent"])
        self.headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
            "Accept-Encoding": "identity",
            "Referer": self.base_url + "/",
        }
        self._filters_cache = {}
        self._detail_cache = {}

    # ------------------------------------------------------------------
    # 基础请求
    # ------------------------------------------------------------------
    def _request(self, url, headers=None):
        request_headers = dict(self.headers)
        if headers:
            request_headers.update(headers)
        request = Request(url, headers=request_headers, method="GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8", "replace")
        except HTTPError as exc:
            raise RuntimeError("HTTP %s: %s" % (exc.code, url))
        except URLError as exc:
            raise RuntimeError("network error: %s" % exc.reason)

    def _get(self, path):
        if path.startswith("http://") or path.startswith("https://"):
            return self._request(path)
        if not path.startswith("/"):
            path = "/" + path
        return self._request(self.base_url + path)

    @staticmethod
    def _safe_page(pg):
        try:
            return max(1, int(str(pg)))
        except Exception:
            return 1

    @staticmethod
    def _empty_page(page, message=""):
        result = {"page": page, "pagecount": 0, "limit": 20, "total": 0, "list": []}
        if message:
            result["msg"] = message
        return result

    # ------------------------------------------------------------------
    # 筛选
    # ------------------------------------------------------------------
    def homeContent(self, filter):
        result = {"class": [dict(row) for row in CATEGORIES]}
        if filter:
            filters = {}
            for row in CATEGORIES:
                tid = row["type_id"]
                filters[tid] = self._load_filters(tid)
            result["filters"] = filters
        return result

    def _load_filters(self, tid):
        tid = self._safe_tid(tid)
        if tid in self._filters_cache:
            return self._filters_cache[tid]
        try:
            page = self._get("/s/%s.html" % tid)
            groups = self._parse_filter_groups(page)
        except Exception:
            groups = []
        if not groups:
            groups = [
                {"key": "type", "name": "类型", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "area", "name": "地区", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "year", "name": "年份", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "lang", "name": "语言", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "letter", "name": "字母", "init": "all", "value": [{"n": "全部", "v": "all"}]},
            ]
        groups.append(dict(SORT_FILTER))
        self._filters_cache[tid] = groups
        return groups

    def _parse_filter_groups(self, page):
        groups = []
        seen_keys = set()
        for block_match in re.finditer(r"<ul\b[^>]*>(.*?)</ul>", page, re.I | re.S):
            block = block_match.group(1)
            label_match = re.search(
                r"<span[^>]*class=[\"'][^\"']*text-muted[^\"']*[\"'][^>]*>\s*按([^<]+?)\s*</span>",
                block,
                re.I | re.S,
            )
            if not label_match:
                continue
            label = clean_html(label_match.group(1))
            key = FILTER_KEYS_BY_LABEL.get(label)
            if not key or key in seen_keys:
                continue

            options = []
            for href, text in re.findall(
                r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
                block,
                re.I | re.S,
            ):
                href = html_lib.unescape(href)
                name = clean_html(text)
                if not name:
                    continue
                value = self._filter_value(key, href, label_name=name)
                if value is None:
                    continue
                if any(row["v"] == value for row in options):
                    continue
                options.append({"n": name, "v": value})

            if not options:
                continue
            if not any(row["v"] == "all" for row in options):
                options.insert(0, {"n": "全部", "v": "all"})
            groups.append({
                "key": key,
                "name": FILTER_NAMES.get(key, label),
                "init": "all",
                "value": options,
            })
            seen_keys.add(key)
        return groups

    @staticmethod
    def _filter_value(key, href, label_name=""):
        if label_name in ("全部", "所有"):
            return "all"
        path = urlparse(href).path
        path = path.split("?", 1)[0]
        parts = [unquote(part) for part in path.split("/") if part]
        if len(parts) < 2 or parts[0] != "s":
            return None
        if key == "type":
            return parts[1].replace(".html", "")
        if len(parts) >= 4 and parts[2] == key:
            return parts[3].replace(".html", "")
        return None

    @staticmethod
    def _safe_tid(tid):
        value = re.sub(r"[^A-Za-z0-9_]", "", str(tid or ""))
        return value or "dianying"

    def _list_path(self, tid, extend, page):
        extend = self._extend_dict(extend)
        filter_type = str(extend.get("type") or "all").strip()
        base_type = self._safe_tid(filter_type if filter_type and filter_type != "all" else tid)

        parts = ["s", base_type]
        for key in ("area", "year", "lang", "letter"):
            value = str(extend.get(key) or "all").strip()
            if value and value != "all":
                parts.extend([key, quote(value, safe="")])

        sort = str(extend.get("by") or "time").strip().lower()
        if sort not in ("", "all", "time"):
            sort = re.sub(r"[^a-z]", "", sort)[:20] or "time"
            parts.extend(["by", sort])

        if page > 1:
            parts.extend(["page", str(page)])
        return "/" + "/".join(parts) + ".html"

    @staticmethod
    def _extend_dict(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip():
            try:
                value = json.loads(extend)
                if isinstance(value, dict):
                    return value
            except Exception:
                pass
        return {}

    # ------------------------------------------------------------------
    # 首页与分类
    # ------------------------------------------------------------------
    def homeVideoContent(self):
        try:
            page = self._get("/s/dianying.html")
            items, _, _ = self._parse_list_page(page, 1)
            return {"list": items}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._safe_page(pg)
        path = self._list_path(tid, extend, page)
        try:
            html = self._get(path)
        except Exception as exc:
            return self._empty_page(page, str(exc))

        items, current, total_pages = self._parse_list_page(html, page)
        limit = max(1, len(items)) if items else 20
        return {
            "page": current,
            "pagecount": max(1, total_pages),
            "limit": limit,
            "total": max(1, total_pages) * limit if total_pages else len(items),
            "list": items,
        }

    def _parse_list_page(self, html, requested_page):
        items = []
        list_match = re.search(
            r"<ul\b[^>]*class=[\"'][^\"']*dvdyy-vodlist\s+clearfix[^\"']*[\"'][^>]*>(.*?)</ul>",
            html,
            re.I | re.S,
        )
        if list_match:
            for li in re.findall(r"<li\b[^>]*>(.*?)</li>", list_match.group(1), re.I | re.S):
                card = self._parse_card(li)
                if card:
                    items.append(card)

        current = requested_page
        total_pages = 1
        page_match = re.search(
            r"class=[\"'][^\"']*num[^\"']*[\"'][^>]*>\s*(\d+)\s*/\s*(\d+)\s*<",
            html,
            re.I,
        )
        if page_match:
            current = int(page_match.group(1))
            total_pages = int(page_match.group(2))
        else:
            last_match = re.search(
                r"href=[\"'][^\"']*/page/(\d+)\.html[\"'][^>]*title=[\"']尾页[\"']",
                html,
                re.I,
            )
            if last_match:
                total_pages = int(last_match.group(1))
        return items, current, total_pages

    def _parse_card(self, li):
        href_match = re.search(
            r"<a\b[^>]*href=[\"']/v/(\d+)\.html[\"'][^>]*>",
            li,
            re.I | re.S,
        )
        if not href_match:
            href_match = re.search(
                r"href=[\"']/v/(\d+)\.html[\"']",
                li,
                re.I,
            )
        if not href_match:
            return None
        video_id = href_match.group(1)
        anchor_tag = href_match.group(0)
        title_match = re.search(r"\btitle=[\"']([^\"']*)[\"']", anchor_tag, re.I)
        if not title_match:
            h4_match = re.search(
                r"<h4\b[^>]*>.*?<a\b[^>]*href=[\"']/v/%s\.html[\"'][^>]*>(.*?)</a>" % video_id,
                li,
                re.I | re.S,
            )
            title = clean_html(h4_match.group(1)) if h4_match else ""
        else:
            title = clean_html(title_match.group(1))
        if not title:
            return None

        pic = ""
        pic_match = re.search(r"\bdata-original=[\"']([^\"']+)[\"']", li, re.I)
        if pic_match:
            pic = html_lib.unescape(pic_match.group(1))
        else:
            img_match = re.search(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", li, re.I)
            if img_match:
                src = html_lib.unescape(img_match.group(1))
                if "load.gif" not in src:
                    pic = src

        remarks = ""
        remark_match = re.search(
            r"<span\b[^>]*class=[\"'][^\"']*pic-tet[^\"']*[\"'][^>]*>(.*?)</span>",
            li,
            re.I | re.S,
        )
        if remark_match:
            remarks = clean_html(remark_match.group(1))
        if not remarks:
            score_match = re.search(
                r"<i\b[^>]*class=[\"'][^\"']*score[^\"']*[\"'][^>]*>(.*?)</i>",
                li,
                re.I | re.S,
            )
            if score_match:
                remarks = clean_html(score_match.group(1))

        return {
            "vod_id": video_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
        }

    # ------------------------------------------------------------------
    # 搜索
    # ------------------------------------------------------------------
    def searchContent(self, key, quick, pg="1"):
        page = self._safe_page(pg)
        keyword = str(key or "").strip()
        if not keyword:
            return self._empty_page(page)

        url = self.base_url + "/index.php/ajax/suggest?" + urlencode({"mid": "1", "wd": keyword})
        try:
            raw = self._request(url, headers={"Accept": "application/json, text/javascript, */*; q=0.01"})
            data = json.loads(raw.lstrip("\ufeff").strip())
        except Exception as exc:
            return self._empty_page(page, str(exc))

        rows = data.get("list") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return self._empty_page(page, "no search result")
        try:
            total = int(data.get("total") or len(rows))
        except Exception:
            total = len(rows)

        # ajax/suggest 只返回第一页；不要在第 2 页重复返回同一批结果。
        if page > 1:
            return {"page": page, "pagecount": 1, "limit": 20, "total": total, "list": []}

        items = []
        for row in rows:
            if not isinstance(row, dict) or not row.get("id") or not row.get("name"):
                continue
            items.append({
                "vod_id": str(row.get("id")),
                "vod_name": clean_html(row.get("name")),
                "vod_pic": str(row.get("pic") or ""),
                "vod_remarks": "",
            })
        return {"page": 1, "pagecount": 1, "limit": 20, "total": total, "list": items}

    # ------------------------------------------------------------------
    # 详情
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        if isinstance(ids, (str, int)):
            ids = [ids]
        results = []
        for video_id in ids or []:
            video_id = self._extract_video_id(video_id)
            if not video_id:
                continue
            try:
                page = self._get("/v/%s.html" % video_id)
            except Exception:
                continue
            item = self._parse_detail(page, video_id)
            if item:
                results.append(item)
        return {"list": results}

    @staticmethod
    def _extract_video_id(value):
        text = "" if value is None else str(value).strip()
        match = re.search(r"/v/(\d+)\.html", text)
        if match:
            return match.group(1)
        if re.match(r"^\d+$", text):
            return text
        return ""

    def _parse_detail(self, page, video_id):
        h1_match = re.search(r"<h1\b[^>]*class=[\"'][^\"']*title[^\"']*[\"'][^>]*>(.*?)</h1>", page, re.I | re.S)
        if h1_match:
            title = clean_html(h1_match.group(1))
        else:
            title_match = re.search(r"<title>(.*?)</title>", page, re.I | re.S)
            title = clean_html(title_match.group(1).split("_")[0]) if title_match else ""
        if not title:
            return None

        pic = ""
        thumb_match = re.search(
            r"<div\b[^>]*class=[\"'][^\"']*dvdyy-content__thumb[^\"']*[\"'][^>]*>(.*?)</div>",
            page,
            re.I | re.S,
        )
        if thumb_match:
            thumb = thumb_match.group(1)
            pic_match = re.search(r"\bdata-original=[\"']([^\"']+)[\"']", thumb, re.I)
            if not pic_match:
                pic_match = re.search(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", thumb, re.I)
            if pic_match:
                pic = html_lib.unescape(pic_match.group(1))
                if "load.gif" in pic:
                    pic = ""
        if not pic:
            og_match = re.search(r"<meta\b[^>]*property=[\"']og:image[\"'][^>]*content=[\"']([^\"']+)[\"']", page, re.I)
            if og_match:
                pic = html_lib.unescape(og_match.group(1))

        def first_link(label):
            match = re.search(
                r"%s：\s*</span>\s*<a\b[^>]*>(.*?)</a>" % re.escape(label),
                page,
                re.I | re.S,
            )
            return clean_html(match.group(1)) if match else ""

        def links_after(label):
            match = re.search(
                r"%s：\s*</span>\s*(.*?)</li>" % re.escape(label),
                page,
                re.I | re.S,
            )
            if not match:
                return []
            values = []
            for text in re.findall(r"<a\b[^>]*>(.*?)</a>", match.group(1), re.I | re.S):
                name = clean_html(text)
                if name and name not in values:
                    values.append(name)
            return values

        type_name = first_link("类型")
        year = first_link("年份")
        area = first_link("地区")
        actor = links_after("主演")
        director = links_after("导演")

        status = ""
        status_match = re.search(
            r"状态：\s*</span>\s*<span\b[^>]*>(.*?)</span>",
            page,
            re.I | re.S,
        )
        if status_match:
            status = clean_html(status_match.group(1))

        intro = ""
        detail_match = re.search(
            r"<span\b[^>]*class=[\"'][^\"']*detail-content[^\"']*[\"'][^>]*>(.*?)</span>",
            page,
            re.I | re.S,
        )
        if detail_match:
            intro = clean_html(detail_match.group(1))
        if not intro:
            sketch_match = re.search(
                r"<span\b[^>]*class=[\"'][^\"']*detail-sketch[^\"']*[\"'][^>]*>(.*?)</span>",
                page,
                re.I | re.S,
            )
            if sketch_match:
                intro = clean_html(sketch_match.group(1))

        flags, play_urls = self._parse_playlists(page)
        item = {
            "vod_id": video_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": status,
            "type_name": type_name,
            "vod_year": re.sub(r"[^\d]", "", year),
            "vod_area": area,
            "vod_actor": " / ".join(actor),
            "vod_director": " / ".join(director),
            "vod_content": intro,
        }
        if flags:
            item["vod_play_from"] = "$$$".join(flags)
            item["vod_play_url"] = "$$$".join(play_urls)
        return item

    def _parse_playlists(self, page):
        labels = {}
        tab_section = re.search(
            r"<ul\b[^>]*class=[\"'][^\"']*dvdyy-content__playlist\s+clearfix\s+column6[^\"']*[\"'][^>]*>(.*?)</ul>",
            page,
            re.I | re.S,
        )
        if tab_section:
            for sid, chunk in re.findall(
                r"<a\b[^>]*href=[\"']#playlist(\d+)[\"'][^>]*>(.*?)</a>",
                tab_section.group(1),
                re.I | re.S,
            ):
                label = clean_html(chunk)
                if label:
                    labels[sid] = label

        blocks = []
        for match in re.finditer(
            r"<div\b[^>]*id=[\"']playlist(\d+)[\"'][^>]*>(.*?)</div>",
            page,
            re.I | re.S,
        ):
            sid = match.group(1)
            block = match.group(2)
            episodes = []
            seen = set()
            for href, text in re.findall(
                r"<a\b[^>]*href=[\"']([^\"']*/p/[^\"']+)[\"'][^>]*>(.*?)</a>",
                block,
                re.I | re.S,
            ):
                href = html_lib.unescape(href)
                episode_name = clean_html(text) or "正片"
                if href in seen:
                    continue
                seen.add(href)
                episodes.append("%s$%s" % (episode_name, href))
            if episodes:
                flags = clean_html(labels.get(sid) or ("线路%s" % sid))
                blocks.append((flags, "#".join(episodes)))

        flags = []
        play_urls = []
        used = set()
        for flag, url_block in blocks:
            if flag in used:
                flag = "%s-%s" % (flag, len(flags) + 1)
            used.add(flag)
            flags.append(flag)
            play_urls.append(url_block)
        return flags, play_urls

    # ------------------------------------------------------------------
    # 播放
    # ------------------------------------------------------------------
    def playerContent(self, flag, id, vipFlags=None):
        play_path = str(id or "").strip()
        if not play_path:
            return {"parse": 0, "url": "", "msg": "empty play id"}
        if play_path.startswith("http://") or play_path.startswith("https://"):
            play_url = play_path
        elif play_path.startswith("/"):
            play_url = self.base_url + play_path
        else:
            play_url = self.base_url + "/" + play_path

        try:
            page = self._request(play_url)
        except Exception as exc:
            return {"parse": 0, "url": "", "msg": str(exc)}

        player = self._parse_player_data(page)
        if not player:
            return {"parse": 0, "url": "", "msg": "player_aaaa not found"}

        url = str(player.get("url") or "").strip()
        if not url:
            return {"parse": 0, "url": "", "msg": "empty player url"}

        encrypt = str(player.get("encrypt", "0")).strip()
        try:
            if encrypt == "1":
                url = unquote(url)
            elif encrypt == "2":
                raw = base64.b64decode(url)
                url = unquote(raw.decode("latin-1"))
        except Exception as exc:
            return {"parse": 0, "url": "", "msg": "player decrypt failed: %s" % exc}

        if url.startswith("//"):
            url = "https:" + url

        headers = {
            "User-Agent": self.user_agent,
            "Referer": self.base_url + "/",
        }
        header_data = player.get("header")
        if isinstance(header_data, dict):
            for key, value in header_data.items():
                if value:
                    headers[str(key)] = str(value)

        # 站点绝大多数线路是 m3u8/mp4 直链；非媒体地址交给 TVBox 嗅探。
        is_media = bool(
            re.search(r"\.(m3u8|mp4|flv|mkv|webm)(?:$|\?)", url, re.I)
            or "m3u8" in url.lower()
        )
        return {
            "parse": 0 if is_media else 1,
            "url": url,
            "header": headers,
        }

    @staticmethod
    def _parse_player_data(page):
        match = re.search(
            r"(?:var\s+)?player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>",
            page,
            re.I | re.S,
        )
        if not match:
            return None
        try:
            data = json.loads(match.group(1))
        except Exception:
            return None
        return data if isinstance(data, dict) else None
