# -*- coding: utf-8 -*-
"""屁屁影院（www.parrothatch.com）TVBox Python 爬虫，支持筛选。

适配 CatVod/TVBox 的 Python Spider 接口：
    init / homeContent / homeVideoContent / categoryContent /
    searchContent / detailContent / playerContent

站点结构：
- 筛选目录：/show/{类型}-{地区}-{排序}-{剧情}-{语言}-{字母}---{页码}---{年份}.html
  路由一共 12 个以 - 分隔的字段。
- 详情页：/product/{id}.html（部分入口为 /single/{id}.html）
- 播放页：/bofang/{id}-{sid}-{nid}.html，内含 player_aaaa JSON。

注意：
- 站点的搜索页和 ajax/suggest 当前均提示搜索功能关闭；本爬虫不绕过验证码或关闭状态。
- 首页分类不包含站点成人分类。
"""

import base64
import html as html_lib
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode
from urllib.request import Request, urlopen

try:
    from base.spider import Spider as BaseSpider
except ImportError:  # 便于脱离 TVBox 本地测试
    class BaseSpider(object):
        pass


DEFAULTS = {
    "base_url": "https://www.parrothatch.com",
    "timeout": 15,
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}

# 站点主导航；成人分类未列入。
CATEGORIES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "30", "type_name": "爽文短剧"},
]

FILTER_NAMES = {
    "type": "类型",
    "plot": "剧情",
    "area": "地区",
    "year": "年份",
    "lang": "语言",
    "letter": "字母",
}

FILTER_LABELS = {
    "类型": "type",
    "剧情": "plot",
    "地区": "area",
    "年份": "year",
    "语言": "lang",
    "字母": "letter",
}

# /show/... 路由的 12 个字段中，筛选参数对应的位置。
FILTER_FIELDS = {
    "type": 0,
    "area": 1,
    "by": 2,
    "plot": 3,
    "lang": 4,
    "letter": 5,
    "year": 11,
}
PAGE_FIELD = 8
SHOW_FIELD_COUNT = 12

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
    text = re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]",
        "",
        text,
    )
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

    def _abs_url(self, value):
        url = str(value or "").strip()
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if not url.startswith("/"):
            url = "/" + url
        return self.base_url + url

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
            page = self._get("/show/%s-----------.html" % tid)
            groups = self._parse_filter_groups(page, tid)
        except Exception:
            groups = []
        if not groups:
            groups = [
                {"key": "type", "name": "类型", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "plot", "name": "剧情", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "area", "name": "地区", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "year", "name": "年份", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "lang", "name": "语言", "init": "all", "value": [{"n": "全部", "v": "all"}]},
                {"key": "letter", "name": "字母", "init": "all", "value": [{"n": "全部", "v": "all"}]},
            ]
        groups.append(dict(SORT_FILTER))
        self._filters_cache[tid] = groups
        return groups

    def _parse_filter_groups(self, page, tid):
        # 站点把筛选项文字写成数字 HTML 实体，先还原再做正则匹配。
        page = html_lib.unescape(page)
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
            key = FILTER_LABELS.get(label)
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
                if not name or not href.startswith("/show/"):
                    continue
                value = self._filter_value(key, href, name)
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
    def _show_fields(href):
        path = href.split("?", 1)[0]
        if "/show/" not in path:
            return None
        payload = path.split("/show/", 1)[1]
        if payload.endswith(".html"):
            payload = payload[:-5]
        fields = unquote(payload).split("-")
        if len(fields) > SHOW_FIELD_COUNT:
            fields = fields[:SHOW_FIELD_COUNT]
        if len(fields) < SHOW_FIELD_COUNT:
            fields += [""] * (SHOW_FIELD_COUNT - len(fields))
        return fields

    def _filter_value(self, key, href, label_name=""):
        if label_name in ("全部", "所有"):
            return "all"
        fields = self._show_fields(href)
        if not fields:
            return None
        index = FILTER_FIELDS.get(key)
        if index is None:
            return None
        value = fields[index].strip()
        return value or None

    @staticmethod
    def _safe_tid(tid):
        value = re.sub(r"[^\d]", "", str(tid or ""))
        return value or "1"

    def _list_path(self, tid, extend, page):
        extend = self._extend_dict(extend)
        filter_type = str(extend.get("type") or "all").strip()
        base_type = filter_type if filter_type and filter_type != "all" else tid
        base_type = self._safe_tid(base_type)

        fields = [""] * SHOW_FIELD_COUNT
        fields[0] = base_type

        for key, index in FILTER_FIELDS.items():
            if key == "type":
                continue
            value = str(extend.get(key) or "all").strip()
            if not value or value == "all":
                continue
            if key == "by":
                value = value.lower()
                if value not in ("time", "hits", "score"):
                    continue
                if value == "time":
                    continue
            if key == "year":
                value = re.sub(r"[^\d]", "", value)
                if not value:
                    continue
            fields[index] = value

        if page > 1:
            fields[PAGE_FIELD] = str(page)

        encoded = "-".join(quote(part, safe="") for part in fields)
        return "/show/%s.html" % encoded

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
            page = self._get("/show/%s-----------.html" % CATEGORIES[0]["type_id"])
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
            r"<ul\b[^>]*class=[\"'][^\"']*stui-vodlist\s+clearfix[^\"']*[\"'][^>]*>(.*?)</ul>",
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
            r"class=[\"'][^\"']*\bnum\b[^\"']*[\"'][^>]*>\s*(\d+)\s*/\s*(\d+)\s*<",
            html,
            re.I,
        )
        if page_match:
            current = int(page_match.group(1))
            total_pages = int(page_match.group(2))
        else:
            last_match = re.search(
                r"href=[\"']/show/[^\"']*?(\d+)[^\"']*?[\"'][^>]*>\s*尾页\s*<",
                html,
                re.I,
            )
            if last_match:
                total_pages = int(last_match.group(1))
        return items, current, total_pages

    def _parse_card(self, li):
        href_match = re.search(
            r"<a\b[^>]*href=[\"'](/(?:product|single|drive|news)/(?:[^/\"']*/)?(?:id)?\d+\.html)[\"'][^>]*>",
            li,
            re.I | re.S,
        )
        if not href_match:
            return None
        video_id = html_lib.unescape(href_match.group(1))
        anchor_tag = href_match.group(0)
        title_match = re.search(r"\btitle=[\"']([^\"']*)[\"']", anchor_tag, re.I)
        if title_match:
            title = clean_html(title_match.group(1))
        else:
            h4_match = re.search(
                r"<h4\b[^>]*>.*?<a\b[^>]*href=[\"']%s[\"'][^>]*>(.*?)</a>" % re.escape(video_id),
                li,
                re.I | re.S,
            )
            title = clean_html(h4_match.group(1)) if h4_match else ""
        if not title:
            return None

        pic = ""
        pic_match = re.search(r"\bdata-original=[\"']([^\"']+)[\"']", li, re.I)
        if pic_match:
            pic = self._abs_url(pic_match.group(1))
        else:
            img_match = re.search(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", li, re.I)
            if img_match:
                src = img_match.group(1)
                if "load.gif" not in src:
                    pic = self._abs_url(src)

        remarks = ""
        remark_match = re.search(
            r"<span\b[^>]*class=[\"'][^\"']*pic-text[^\"']*[\"'][^>]*>(.*?)</span>",
            li,
            re.I | re.S,
        )
        if remark_match:
            remarks = clean_html(remark_match.group(1))

        return {
            "vod_id": video_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
        }

    # ------------------------------------------------------------------
    # 搜索（站点当前关闭）
    # ------------------------------------------------------------------
    def searchContent(self, key, quick, pg="1"):
        page = self._safe_page(pg)
        keyword = str(key or "").strip()
        if not keyword:
            return self._empty_page(page)

        # 站点未来若重新开放建议接口，这里可以直接生效。
        url = self.base_url + "/index.php/ajax/suggest?" + urlencode({"mid": "1", "wd": keyword})
        try:
            raw = self._request(url, headers={"Accept": "application/json, text/javascript, */*; q=0.01"})
            data = json.loads(raw.lstrip("\ufeff").strip())
        except Exception as exc:
            return self._empty_page(page, str(exc))

        rows = data.get("list") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            message = str(data.get("msg") or "搜索功能关闭") if isinstance(data, dict) else "搜索功能关闭"
            return self._empty_page(page, message)

        if page > 1:
            return {"page": page, "pagecount": 1, "limit": 20, "total": len(rows), "list": []}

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
        return {
            "page": 1,
            "pagecount": 1,
            "limit": 20,
            "total": len(items),
            "list": items,
        }

    # ------------------------------------------------------------------
    # 详情
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        if isinstance(ids, (str, int)):
            ids = [ids]
        results = []
        for video_id in ids or []:
            detail_ref = self._detail_ref(video_id)
            if not detail_ref:
                continue
            page = None
            if detail_ref.startswith("http://") or detail_ref.startswith("https://"):
                try:
                    page = self._request(detail_ref)
                except Exception:
                    page = None
            elif detail_ref.startswith("/"):
                try:
                    page = self._get(detail_ref)
                except Exception:
                    page = None
            else:
                for detail_path in (
                    "/product/%s.html" % detail_ref,
                    "/drive/%s.html" % detail_ref,
                    "/news/%s.html" % detail_ref,
                    "/single/%s.html" % detail_ref,
                ):
                    try:
                        page = self._get(detail_path)
                        break
                    except Exception:
                        continue
            if not page:
                continue
            item = self._parse_detail(page, str(video_id), detail_ref)
            if item:
                results.append(item)
        return {"list": results}

    @staticmethod
    def _detail_ref(value):
        text = "" if value is None else str(value).strip()
        if text.startswith("http://") or text.startswith("https://"):
            return text
        match = re.search(
            r"/(?:product|single|drive|news)/(?:[^/]+/)?(?:id)?\d+\.html",
            text,
        )
        if match:
            return match.group(0)
        if re.match(r"^\d+$", text):
            return text
        if re.match(r"^(?:product|single|drive|news)/", text):
            return "/" + text
        return ""

    def _parse_detail(self, page, video_id, detail_ref=""):
        page = html_lib.unescape(page)
        h1_match = re.search(
            r"<h1\b[^>]*class=[\"'][^\"']*title[^\"']*[\"'][^>]*>(.*?)</h1>",
            page,
            re.I | re.S,
        )
        title = ""
        if h1_match:
            h1_html = re.sub(
                r"<span\b[^>]*class=[\"'][^\"']*score[^\"']*[\"'][^>]*>.*?</span>",
                "",
                h1_match.group(1),
                flags=re.I | re.S,
            )
            title = clean_html(h1_html)
        if not title:
            title_match = re.search(r"<title>(.*?)</title>", page, re.I | re.S)
            title = clean_html(title_match.group(1).split("_")[0]) if title_match else ""
        if not title:
            return None

        pic = ""
        remarks = ""
        thumb_match = re.search(
            r"<div\b[^>]*class=[\"'][^\"']*stui-content__thumb[^\"']*[\"'][^>]*>(.*?)</div>",
            page,
            re.I | re.S,
        )
        if thumb_match:
            thumb = thumb_match.group(1)
            pic_match = re.search(r"\bdata-original=[\"']([^\"']+)[\"']", thumb, re.I)
            if not pic_match:
                pic_match = re.search(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", thumb, re.I)
            if pic_match:
                pic = self._abs_url(pic_match.group(1))
                if "load.gif" in pic:
                    pic = ""
            remark_match = re.search(
                r"<span\b[^>]*class=[\"'][^\"']*pic-text[^\"']*[\"'][^>]*>(.*?)</span>",
                thumb,
                re.I | re.S,
            )
            if remark_match:
                remarks = clean_html(remark_match.group(1))
        if not pic:
            og_match = re.search(
                r"<meta\b[^>]*property=[\"']og:image[\"'][^>]*content=[\"']([^\"']+)[\"']",
                page,
                re.I,
            )
            if og_match:
                pic = self._abs_url(og_match.group(1))

        def links_after(label, stop):
            match = re.search(
                r"%s：\s*</span>(.*?)(?:%s|</p>)" % (re.escape(label), stop),
                page,
                re.I | re.S,
            )
            if not match:
                return []
            names = []
            for text in re.findall(r"<a\b[^>]*>(.*?)</a>", match.group(1), re.I | re.S):
                name = clean_html(text)
                if name and name not in names:
                    names.append(name)
            return names

        def first_link(label, stop="</p>"):
            values = links_after(label, stop)
            return values[0] if values else ""

        split_line = r"<span\b[^>]*class=[\"'][^\"']*split-line[^\"']*[\"'][^>]*>"
        plots = links_after("类型", split_line)
        area = first_link("地区", split_line)
        year = first_link("年份")
        actor = links_after("主演", r"</p>")
        director = links_after("导演", r"</p>")

        intro = ""
        detail_match = re.search(
            r"<p\b[^>]*class=[\"'][^\"']*detail-content[^\"']*[\"'][^>]*>(.*?)</p>",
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
            "vod_remarks": remarks,
            "type_name": plots[0] if plots else "",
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
        page = html_lib.unescape(page)
        h3_pattern = re.compile(
            r"<h3\b[^>]*class=[\"'][^\"']*title[^\"']*[\"'][^>]*>(.*?)</h3>",
            re.I | re.S,
        )
        blocks = []
        for index, match in enumerate(re.finditer(
            r"<ul\b[^>]*class=[\"'][^\"']*stui-content__playlist[^\"']*[\"'][^>]*>(.*?)</ul>",
            page,
            re.I | re.S,
        ), 1):
            block = match.group(1)
            h3_matches = list(h3_pattern.finditer(page[:match.start()]))
            label = clean_html(h3_matches[-1].group(1)) if h3_matches else ""
            label = label or ("线路%s" % index)

            episodes = []
            seen = set()
            sid = ""
            for href, text in re.findall(
                r"<a\b[^>]*href=[\"']([^\"']*/bofang/[^\"']+)[\"'][^>]*>(.*?)</a>",
                block,
                re.I | re.S,
            ):
                href = html_lib.unescape(href)
                if href in seen:
                    continue
                seen.add(href)
                episode_name = clean_html(text) or "正片"
                episodes.append("%s$%s" % (episode_name, href))
                if not sid:
                    sid_match = re.search(r"/bofang/\d+-(\d+)-", href)
                    if sid_match:
                        sid = sid_match.group(1)
            if episodes:
                blocks.append({"label": label, "sid": sid, "episodes": episodes})

        flags = []
        play_urls = []
        used = set()
        for index, block in enumerate(blocks, 1):
            label = block["label"]
            if label in used:
                suffix = block["sid"] or str(index)
                label = "%s-%s" % (label, suffix)
            while label in used:
                label = "%s-%s" % (block["label"], index)
                index += 1
            used.add(label)
            flags.append(label)
            play_urls.append("#".join(block["episodes"]))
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
        # 部分线路的路径含中文（例如 .../第01集/index.m3u8），统一做百分号编码。
        url = quote(url, safe=":/?&=%#[]@!$'()*+,;~-._")

        headers = {
            "User-Agent": self.user_agent,
            "Referer": self.base_url + "/",
        }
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
