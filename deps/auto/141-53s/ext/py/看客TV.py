# -*- coding: utf-8 -*-
"""看客影视（kanke.app）TVBox Python 爬虫。

适配 CatVod/TVBox 的 Python Spider 接口：
    init / homeContent / homeVideoContent / categoryContent /
    searchContent / detailContent / playerContent

仅使用 Python 标准库，便于在 Chaquopy 运行时里直接导入。

重要：
1. 本站是 APK 下载页，并不直接提供影视接口；这里的接口来自客户端配置链。
2. 上游地址、RC4 密钥和播放解析地址均由服务端下发，可能随时更换。
   可通过 TVBox 源的 ext 传入 JSON 覆盖，见 DEFAULTS。
3. 仅用于你有权访问、抓取或测试的内容，请遵守当地法律和站点授权范围。
"""

import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from base.spider import Spider as BaseSpider
except ImportError:  # 便于脱离 TVBox 做本地测试
    class BaseSpider(object):
        pass


DEFAULTS = {
    # 主控接口：来自 APK 启动配置解密结果
    "base_url": "http://43.248.117.4:1122",
    # 播放地址解析接口：来自 APK 启动配置解密结果
    "parser_url": "http://43.248.117.45:6002/Client",
    "host": "localhost1",
    # 列表/搜索/解析响应的 RC4 密钥，来自主控接口
    "pgkey": "520720ygq",
    "authorization": "Basic Og==",
    "app_id": "10000",
    "edition": "4.0",
    "user_agent": "okhttp/3.12.0",
    "timeout": 15,
}

# Category 接口不可用时的兜底分类。
FALLBACK_CLASSES = [
    ("tvplay", "电视剧"),
    ("movie", "电影"),
    ("tvshow", "综艺"),
    ("comic", "动漫"),
    ("oumeiju", "海外剧"),
    ("hanguoju", "4K"),
    ("movie_4k", "少儿"),
    ("movie_ZB", "短剧"),
]

PLAYER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def rc4(data, key):
    """与客户端 Rc4 相同的对称 RC4 实现。"""
    data = data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
    key_bytes = str(key).encode("utf-8")
    state = list(range(256))
    j = 0
    for i in range(256):
        j = (j + state[i] + key_bytes[i % len(key_bytes)]) & 255
        state[i], state[j] = state[j], state[i]

    i = 0
    j = 0
    out = bytearray()
    for value in data:
        i = (i + 1) & 255
        j = (j + state[i]) & 255
        state[i], state[j] = state[j], state[i]
        out.append(value ^ state[(state[i] + state[j]) & 255])
    return bytes(out)


def clean_text(value):
    """去掉会破坏 TVBox 播放字段分隔符的字符。"""
    text = "" if value is None else str(value)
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
                # TVBox 的 ext 有时不是 JSON；继续使用内置默认配置。
                pass

        self.base_url = str(options["base_url"]).rstrip("/")
        self.parser_url = str(options["parser_url"]).rstrip("/")
        self.host = str(options["host"])
        self.pgkey = str(options["pgkey"])
        self.authorization = str(options["authorization"])
        self.app_id = str(options["app_id"])
        self.edition = str(options["edition"])
        self.user_agent = str(options["user_agent"])
        self.timeout = int(options["timeout"])
        self.headers = {
            "User-Agent": self.user_agent,
            "Authorization": self.authorization,
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "identity",
        }
        # 本次初始化期间缓存分类，避免首页和分类页重复请求。
        self._classes = None

    # ------------------------------------------------------------------
    # 基础请求/解密
    # ------------------------------------------------------------------
    def _request(self, url, headers=None, timeout=None):
        request_headers = dict(self.headers)
        if headers:
            request_headers.update(headers)
        request = Request(url, headers=request_headers, method="GET")
        try:
            with urlopen(request, timeout=timeout or self.timeout) as response:
                return response.read().decode("utf-8", "replace")
        except HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", "replace")[:200]
            except Exception:
                detail = ""
            raise RuntimeError("HTTP %s: %s" % (exc.code, detail))
        except URLError as exc:
            raise RuntimeError("network error: %s" % exc.reason)

    def _decode_json(self, raw):
        """接口有的直接回 JSON，有的回 RC4(JSON).hex()。"""
        text = (raw or "").lstrip("\ufeff").strip()
        if text.startswith("{") or text.startswith("["):
            return json.loads(text)

        compact = re.sub(r"\s+", "", text)
        if not compact or len(compact) % 2:
            raise ValueError("unexpected response: %s" % text[:80])
        try:
            plain = rc4(bytes.fromhex(compact), self.pgkey).decode("utf-8", "replace")
        except Exception as exc:
            raise ValueError("RC4 response decode failed: %s" % exc)
        return json.loads(plain.lstrip("\ufeff").strip())

    def _time_params(self):
        """客户端在 key=1 时附加的防重放参数。"""
        stamp = str(int(time.time()))
        return {"key": rc4(stamp, stamp).hex(), "tt": stamp}

    def _api_json(self, path, params=None, with_auth=True):
        query = urlencode(params or {})
        url = self.base_url + path + (("?" if "?" not in path else "&") + query if query else "")
        raw = self._request(url, headers=None if with_auth else {"Authorization": ""})
        return self._decode_json(raw)

    # ------------------------------------------------------------------
    # 分类与列表
    # ------------------------------------------------------------------
    def _load_classes(self):
        if self._classes is not None:
            return self._classes
        try:
            data = self._api_json("/api.php/%s/Category" % self.host, self._time_params())
            rows = data if isinstance(data, list) else (data.get("data") or [])
            classes = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                type_id = str(row.get("type_en") or "").strip()
                type_name = str(row.get("type_name") or type_id).strip()
                if type_id and type_name and str(row.get("type_status", 1)) != "0":
                    classes.append({"type_id": type_id, "type_name": type_name})
            if classes:
                self._classes = classes
                return classes
        except Exception:
            pass
        self._classes = [
            {"type_id": type_id, "type_name": type_name}
            for type_id, type_name in FALLBACK_CLASSES
        ]
        return self._classes

    def homeContent(self, filter):
        return {"class": self._load_classes()}

    def homeVideoContent(self):
        """首页推荐。失败不影响分类页和搜索。"""
        try:
            data = self._api_json("/api.php/%s/top" % self.host, with_auth=True)
        except Exception:
            return {"list": []}

        rows = data.get("data") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return {"list": []}

        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            video_id = self._extract_id(
                row.get("tjurl") or row.get("url") or row.get("nextlink") or row.get("id")
            )
            title = row.get("title") or row.get("tjinfo") or ""
            if not video_id or not title:
                continue
            items.append({
                "vod_id": video_id,
                "vod_name": str(title),
                "vod_pic": row.get("tjpicurl") or row.get("pic") or "",
                "vod_remarks": row.get("tjtype") or "",
            })
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._safe_page(pg)
        params = {"ac": "list", "class": str(tid), "page": page}
        params.update(self._time_params())
        try:
            data = self._api_json("/api.php/%s/vod/" % self.host, params)
        except Exception as exc:
            return self._empty_page(page, str(exc))

        rows = data.get("data") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return self._empty_page(page, "no data")
        return self._make_page([self._to_card(row) for row in rows], page, data)

    def searchContent(self, key, quick, pg="1"):
        page = self._safe_page(pg)
        params = {"ac": "list", "zm": str(key or "").strip(), "page": page}
        params.update(self._time_params())
        try:
            data = self._api_json("/api.php/%s/So/" % self.host, params)
        except Exception as exc:
            return self._empty_page(page, str(exc))

        rows = data.get("data") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return self._empty_page(page, "no data")
        return self._make_page([self._to_card(row) for row in rows], page, data)

    def _to_card(self, row):
        if not isinstance(row, dict):
            return {"vod_id": "", "vod_name": "", "vod_pic": "", "vod_remarks": ""}
        link = row.get("nextlink") or row.get("url") or row.get("id") or row.get("vod_id")
        return {
            "vod_id": self._extract_id(link),
            "vod_name": str(row.get("title") or row.get("name") or ""),
            "vod_pic": row.get("pic") or row.get("img_url") or "",
            "vod_remarks": str(row.get("state") or row.get("trunk") or row.get("remarks") or ""),
        }

    @staticmethod
    def _extract_id(value):
        text = "" if value is None else str(value)
        match = re.search(r"(?:^|[?&])(?:ids|id)=([^&#]+)", text)
        if match:
            return match.group(1)
        return text if re.match(r"^[A-Za-z0-9_-]+$", text) else ""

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

    @staticmethod
    def _make_page(items, page, data):
        try:
            total = int(data.get("videonum") or len(items))
        except Exception:
            total = len(items)
        try:
            pagecount = int(data.get("totalpage") or 1)
        except Exception:
            pagecount = 1
        try:
            current = int(data.get("pageindex") or page)
        except Exception:
            current = page
        return {
            "page": current,
            "pagecount": max(1, pagecount),
            "limit": max(1, len(items)) if items else 20,
            "total": total,
            "list": items,
        }

    # ------------------------------------------------------------------
    # 详情与播放
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        if isinstance(ids, (str, int)):
            ids = [ids]
        results = []
        for video_id in ids or []:
            video_id = str(video_id).strip()
            if not video_id:
                continue
            params = {"ac": "detail", "ids": video_id}
            params.update(self._time_params())
            try:
                data = self._api_json("/api.php/%s/vod/" % self.host, params)
            except Exception:
                continue
            if isinstance(data, dict) and data.get("title"):
                results.append(self._to_detail(data, video_id))
        return {"list": results}

    def _to_detail(self, data, fallback_id):
        actor = data.get("actor") or []
        director = data.get("director") or []
        area = data.get("area") or []
        genres = data.get("type") or []
        players = self._player_map(data.get("player"))

        sources = data.get("videolist") or {}
        if not isinstance(sources, dict):
            sources = {}

        ordered_keys = [key for key in players if key in sources]
        for key in sources:
            if key not in ordered_keys:
                ordered_keys.append(key)

        flags = []
        url_blocks = []
        used_labels = set()
        for key in ordered_keys:
            episodes = sources.get(key) or []
            if not isinstance(episodes, list) or not episodes:
                continue
            label = clean_text(players.get(key) or key) or str(key)
            if label in used_labels:
                label = "%s-%s" % (label, str(key))
            used_labels.add(label)

            episode_parts = []
            for episode in episodes:
                if not isinstance(episode, dict):
                    continue
                episode_url = str(episode.get("url") or "").strip()
                if not episode_url:
                    continue
                episode_name = clean_text(episode.get("title") or "正片") or "正片"
                episode_parts.append("%s$%s" % (episode_name, episode_url))
            if not episode_parts:
                continue
            flags.append(label)
            url_blocks.append("#".join(episode_parts))

        item = {
            "vod_id": str(data.get("id") or fallback_id),
            "vod_name": str(data.get("title") or ""),
            "vod_pic": data.get("img_url") or "",
            "vod_remarks": str(data.get("trunk") or ""),
            "vod_year": str(data.get("pubtime") or ""),
            "vod_area": self._join_values(area),
            "vod_actor": self._join_values(actor),
            "vod_director": self._join_values(director),
            "vod_content": str(data.get("intro") or ""),
        }
        if flags:
            item["vod_play_from"] = "$$$".join(flags)
            item["vod_play_url"] = "$$$".join(url_blocks)
        return item

    def _player_map(self, encrypted):
        """返回 {接口 source key: 显示名称}，按客户端 sort 倒序。"""
        if not encrypted:
            return {}
        try:
            if str(encrypted).strip().startswith("["):
                rows = json.loads(encrypted)
            else:
                rows = json.loads(rc4(bytes.fromhex(str(encrypted).strip()), self.pgkey).decode("utf-8", "replace"))
        except Exception:
            return {}
        if not isinstance(rows, list):
            return {}

        rows = [row for row in rows if isinstance(row, dict) and row.get("from")]
        rows.sort(key=self._sort_key, reverse=True)
        result = {}
        for row in rows:
            key = str(row.get("from") or "").strip()
            if key and key not in result:
                result[key] = str(row.get("show") or key).strip()
        return result

    @staticmethod
    def _sort_key(row):
        match = re.match(r"\d+", str(row.get("sort") or ""))
        return int(match.group(0)) if match else 0

    @staticmethod
    def _join_values(values):
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, (list, tuple)):
            return ""
        cleaned = []
        for value in values:
            text = str(value or "").strip()
            if text and text.lower() not in ("null", "none"):
                cleaned.append(text)
        return " / ".join(cleaned)

    def playerContent(self, flag, id, vipFlags=None):
        video_url = str(id or "").strip()
        if video_url.startswith("http://") or video_url.startswith("https://"):
            return {"parse": 0, "url": video_url, "header": {"User-Agent": PLAYER_UA}}

        # 解析接口接收详情里的原始 RC4 十六进制串，不能先解密再提交。
        params = {"url": video_url, "app": self.app_id}
        url = self.parser_url + "/?" + urlencode(params)
        try:
            raw = self._request(url)
            data = self._decode_json(raw)
        except Exception as exc:
            fallback = self._maybe_direct_url(video_url)
            if fallback:
                return {"parse": 0, "url": fallback, "header": {"User-Agent": PLAYER_UA}}
            return {"parse": 0, "url": "", "msg": str(exc)}

        final_url = str(data.get("url") or "") if isinstance(data, dict) else ""
        if not final_url:
            return {"parse": 0, "url": "", "msg": str(data.get("msg") if isinstance(data, dict) else "play resolve failed")}
        if final_url.startswith("//"):
            final_url = "http:" + final_url

        header = {"User-Agent": str(data.get("UserAgent") or PLAYER_UA).strip() or PLAYER_UA}
        for source_key, header_name in (
            ("Referer", "Referer"),
            ("Origin", "Origin"),
            ("Cookie", "Cookie"),
        ):
            value = data.get(source_key)
            if value:
                header[header_name] = str(value)
        return {"parse": 0, "url": final_url, "header": header}

    def _maybe_direct_url(self, encrypted):
        """部分源解密后本身就是直链，可在解析服务异常时兜底。"""
        try:
            plain = rc4(bytes.fromhex(encrypted), self.pgkey).decode("utf-8", "replace")
        except Exception:
            return ""
        return plain if plain.startswith("http://") or plain.startswith("https://") else ""
