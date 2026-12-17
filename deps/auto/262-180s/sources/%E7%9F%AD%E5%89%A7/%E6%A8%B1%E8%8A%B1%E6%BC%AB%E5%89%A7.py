# -*- coding: utf-8 -*-
"""樱花漫剧（yhmanju.com）TVBox / 影视仓 Python 源

站点接口（2026-12 实测）：
  - 列表/搜索：/api/v1/content/list（content_type + cat_id + page + page_size）
      全部短剧：content_type=1&cat_id=9
      栏目：content_type=0&cat_id=9&level1=...&level2=...
      每页 20 条稳定，按返回 total 计算 pagecount
  - 详情：/api/v1/content/detail?content_type=1&id=<content_id>
  - 剧集：/api/v1/content/episodes?resource_id=...&content_type=1&page=N&page_size=100
      page_size 最大 100，total 可能是字符串且超过 100，必须翻页取全
  - 播放：/api/v1/content/body?resource_id=...&content_type=1&detail_id=...
      返回 playback_sources[].url，即 /api/v1/content/playback-playlist?ticket=...
      该地址直接返回 #EXTM3U（application/vnd.apple.mpegurl，AES-128），约 3 小时有效；
      每次 playerContent 都重新申请票据，返回 parse=0 直链并由客户端完成 HLS 解密。
  - 只覆盖站点的短剧目录（cat_id=9）。不绕过付费、会员或登录限制；不可播放时返回空直链。
"""

import gzip
import html
import json
import math
import re
import threading
import time
from urllib.parse import urljoin, urlparse

import requests

try:
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except Exception:
    pass

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        """本地测试缺少宿主时使用的最小占位基类。"""
        pass


NAME = "樱花漫剧"
DEFAULT_HOST = "https://yhmanju.com"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

CAT_ID = "9"                 # 影视-短剧；不带 cat_id 会混入站内其他目录
PER_PAGE = 20
EP_PAGE_SIZE = 100
EP_MAX_PAGES = 200
TIMEOUT = (10, 20)
PLAY_TIMEOUT = (8, 15)
TTL_LIST = 60
TTL_HOME = 90
TTL_DETAIL = 120
TTL_EPISODES = 300

SORT_OPTIONS = [
    {"n": "默认", "v": ""},
    {"n": "最新上架", "v": "latest"},
    {"n": "最热", "v": "hottest"},
    {"n": "最多观看", "v": "most_watched"},
    {"n": "最多喜欢", "v": "most_liked"},
    {"n": "最多收藏", "v": "most_collected"},
]
ALLOWED_SORTS = set(o["v"] for o in SORT_OPTIONS if o["v"])

# 站点应用菜单树中实测非空、且只取短剧目录的叶子栏目。
# 元组：(type_id, 显示名, [level1, level2...])；type_id 直接使用站点菜单 id。
CATEGORIES = [
    ("a18bb06cfd2d604a9961c4b6", "完结精选", ["af984ead4ad9493f7cf332e5", "a18bb06cfd2d604a9961c4b6"]),
    ("013af7751a56e6aa71988b22", "追剧精选", ["af984ead4ad9493f7cf332e5", "013af7751a56e6aa71988b22"]),
    ("0da349b94086f76cc5f34566", "近期上新", ["af984ead4ad9493f7cf332e5", "0da349b94086f76cc5f34566"]),
    ("d472a9840f784505180625a7", "热门推荐", ["af984ead4ad9493f7cf332e5", "d472a9840f784505180625a7"]),
    ("6a6f337d09556c3cba1e15b9", "玄幻", ["108a4792afb9287e86332f2b", "6a6f337d09556c3cba1e15b9"]),
    ("7348c99e434c764fa06aef76", "奇幻", ["108a4792afb9287e86332f2b", "7348c99e434c764fa06aef76"]),
    ("3b06970b5759f34f93923bb6", "仙侠", ["108a4792afb9287e86332f2b", "3b06970b5759f34f93923bb6"]),
    ("17067736a626d1e1431d7310", "爱情", ["108a4792afb9287e86332f2b", "17067736a626d1e1431d7310"]),
    ("f917ca37279b9996c0cb6a9c", "重生", ["108a4792afb9287e86332f2b", "f917ca37279b9996c0cb6a9c"]),
    ("668e828b7e37401cddc14036", "现代", ["108a4792afb9287e86332f2b", "668e828b7e37401cddc14036"]),
    ("9e6079042df2bbf164155983", "最近完结", ["0a9ea6d8bf08d8144cdd8ae3", "9e6079042df2bbf164155983"]),
    ("387da1b256f8ac6e56e6159e", "本周上新", ["0a9ea6d8bf08d8144cdd8ae3", "387da1b256f8ac6e56e6159e"]),
    ("d1c5c9a7cc7a0e671f80e926", "近期更新", ["0a9ea6d8bf08d8144cdd8ae3", "d1c5c9a7cc7a0e671f80e926"]),
    ("4d0511c757315faadaa6f687", "新作榜", ["3738d5242152c27ae8cd74de", "4d0511c757315faadaa6f687"]),
    ("302af5b428b50c45f2939bda", "收藏榜", ["3738d5242152c27ae8cd74de", "302af5b428b50c45f2939bda"]),
    ("5a5889070e6c66e532ed5017", "好评榜", ["3738d5242152c27ae8cd74de", "5a5889070e6c66e532ed5017"]),
    ("b698322f468b348dfc1b8e1e", "热播榜", ["3738d5242152c27ae8cd74de", "b698322f468b348dfc1b8e1e"]),
    ("f2605e03311aa73164c12bef", "奇幻完结", ["bf042c792827b4eccf4c1c1a", "f2605e03311aa73164c12bef"]),
    ("c928957738eee54dfad139f9", "仙侠完结", ["bf042c792827b4eccf4c1c1a", "c928957738eee54dfad139f9"]),
    ("833841ea31b57d96a4de24f0", "玄幻完结", ["bf042c792827b4eccf4c1c1a", "833841ea31b57d96a4de24f0"]),
    ("bac657c2b4e643c44eef3ecb", "爱情完结", ["bf042c792827b4eccf4c1c1a", "bac657c2b4e643c44eef3ecb"]),
    ("00796732bb748bcb719b6b93", "重生完结", ["bf042c792827b4eccf4c1c1a", "00796732bb748bcb719b6b93"]),
    ("1e94d52d8976bbae823121c9", "现代完结", ["bf042c792827b4eccf4c1c1a", "1e94d52d8976bbae823121c9"]),
    ("04f1c6465fa879129bfe8650", "男频", ["04f1c6465fa879129bfe8650"]),
    ("979ac8cc2438c30f76d7c084", "热搜聚合", ["979ac8cc2438c30f76d7c084"]),
    ("b72cbf2c1855c8f1f18b7f08", "精品推荐", ["b72cbf2c1855c8f1f18b7f08"]),
    ("0bd012fa731aa2cc19320dff", "女频", ["0bd012fa731aa2cc19320dff"]),
]
CAT_MAP = dict((tid, (name, levels)) for tid, name, levels in CATEGORIES)

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _s(value):
    if value is None:
        return ""
    return str(value).strip()


def _clean(value):
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = _TAG_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except Exception:
        return default


class Spider(BaseSpider):
    """TVBox type=4 / FongMi / 影视仓 单文件 Python 源。"""

    name = NAME

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    def getName(self):
        return NAME

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = dict(extend)
        else:
            text = _s(extend)
            if text.startswith("{"):
                try:
                    value = json.loads(text)
                    if isinstance(value, dict):
                        ext = value
                except Exception:
                    ext = {}
            elif text.startswith(("http://", "https://")):
                ext = {"host": text}

        host = _s(ext.get("host") or ext.get("site") or "").rstrip("/")
        if not host.startswith(("http://", "https://")):
            host = DEFAULT_HOST
        self.host = host
        self._cache = {}
        self._lock = threading.RLock()

        session = requests.Session()
        session.trust_env = True
        session.verify = False
        session.headers.update({
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        })
        proxy = ext.get("proxy") or ext.get("proxies")
        if isinstance(proxy, str) and proxy.strip():
            session.proxies.update({"http": proxy.strip(), "https": proxy.strip()})
        elif isinstance(proxy, dict):
            session.proxies.update(proxy)
        self.session = session
        return self

    def _ensure(self):
        if not getattr(self, "session", None):
            self.init("")

    def destroy(self):
        session = getattr(self, "session", None)
        self.session = None
        if session is not None:
            try:
                session.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # 通用请求 / 缓存
    # ------------------------------------------------------------------
    def _api(self, path, params, ttl=0):
        """请求 JSON 接口；成功(code=0)返回 data 字典，其他情况返回 {}。"""
        self._ensure()
        key = None
        if ttl > 0:
            key = path + "|" + "&".join(
                "%s=%s" % (k, params[k]) for k in sorted(params.keys()) if params[k] is not None
            )
            now = time.time()
            with self._lock:
                hit = self._cache.get(key)
                if hit is not None and hit[0] > now:
                    return hit[1]

        url = self.host + "/api/v1" + path
        try:
            resp = self.session.get(url, params=params, timeout=TIMEOUT)
            if resp.status_code != 200:
                return {}
            obj = resp.json()
        except Exception:
            return {}
        if not isinstance(obj, dict):
            return {}
        code = obj.get("code")
        if code not in (0, "0", None):
            return {}
        data = obj.get("data")
        if not isinstance(data, dict):
            return {}

        if ttl > 0 and key:
            with self._lock:
                if len(self._cache) > 160:
                    self._cache.clear()
                self._cache[key] = (time.time() + ttl, data)
        return data

    def _episodes(self, resource_id, content_type):
        """取全部剧集；每页 100，自动翻页并按 detail_id 去重。"""
        key = "episodes|%s|%s" % (content_type, resource_id)
        now = time.time()
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None and hit[0] > now:
                return hit[1]

        episodes = []
        seen = set()
        total = 0
        for page in range(1, EP_MAX_PAGES + 1):
            data = self._api("/content/episodes", {
                "resource_id": resource_id,
                "content_type": content_type,
                "page": page,
                "page_size": EP_PAGE_SIZE,
            }, ttl=0)
            rows = data.get("list")
            if not isinstance(rows, list) or not rows:
                break
            total = _int(data.get("total"), 0) or total
            added = 0
            for row in rows:
                if not isinstance(row, dict):
                    continue
                did = _s(row.get("detail_id") or row.get("id") or "")
                if did and did in seen:
                    continue
                if did:
                    seen.add(did)
                episodes.append(row)
                added += 1
            if total > 0 and len(episodes) >= total:
                break
            if len(rows) < EP_PAGE_SIZE or added == 0:
                break

        if episodes:
            with self._lock:
                self._cache[key] = (time.time() + TTL_EPISODES, episodes)
        return episodes

    # ------------------------------------------------------------------
    # 字段转换
    # ------------------------------------------------------------------
    def _video_item(self, row):
        if not isinstance(row, dict):
            return None
        cid = _s(row.get("id") or row.get("content_id") or "")
        if not cid:
            return None
        video = row.get("video") if isinstance(row.get("video"), dict) else {}

        pic = _s(row.get("cover_image") or row.get("cover_imagey") or "")
        if pic.startswith("//"):
            pic = "https:" + pic

        count = _s(video.get("details_count") or row.get("details_count") or row.get("chapter_count") or "")
        remarks = (count + "集") if count.isdigit() else ""

        year = _s(video.get("status_date") or row.get("published_at") or "")
        if len(year) >= 4 and year[:4].isdigit():
            year = year[:4]
        else:
            year = ""

        item = {
            "vod_id": cid,
            "vod_name": _clean(row.get("name") or row.get("title") or ""),
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": year,
            "vod_actor": _clean(video.get("actor") or ""),
            "vod_director": _clean(video.get("director") or ""),
            "vod_content": _clean(row.get("description") or row.get("body_text") or ""),
        }
        lang = _clean(video.get("language") or "")
        if lang:
            item["vod_lang"] = lang
        score = _s(video.get("score") or "")
        if score and re.match(r"^\d+(\.\d+)?$", score):
            item["vod_score"] = score
        return item

    def _videos(self, rows):
        out = []
        seen = set()
        if not isinstance(rows, list):
            return out
        for row in rows:
            item = self._video_item(row)
            if not item:
                continue
            vid = item["vod_id"]
            if vid in seen:
                continue
            seen.add(vid)
            out.append(item)
        return out

    def _first_id(self, ids):
        if isinstance(ids, (list, tuple)):
            if not ids:
                return ""
            value = ids[0]
        else:
            value = ids
        value = _s(value)
        if "," in value:
            value = value.split(",", 1)[0].strip()
        return value

    # ------------------------------------------------------------------
    # TVBox 接口：首页 / 分类
    # ------------------------------------------------------------------
    def _classes(self):
        classes = [{"type_id": "all", "type_name": "全部短剧"}]
        for tid, name, _levels in CATEGORIES:
            classes.append({"type_id": tid, "type_name": name})
        return classes

    def _home_list(self):
        data = self._api("/content/list", {
            "content_type": 1,
            "cat_id": CAT_ID,
            "page": 1,
            "page_size": PER_PAGE,
            "sort": "hottest",
        }, ttl=TTL_HOME)
        return self._videos(data.get("list") or [])

    def homeContent(self, filter=False):
        self._ensure()
        classes = self._classes()
        filters = {}
        for cls in classes:
            filters[cls["type_id"]] = [{
                "key": "sort",
                "name": "排序",
                "value": [{"n": o["n"], "v": o["v"]} for o in SORT_OPTIONS],
            }]
        try:
            videos = self._home_list()
        except Exception:
            videos = []
        return {"class": classes, "filters": filters, "list": videos}

    def homeVideoContent(self):
        self._ensure()
        try:
            return {"list": self._home_list()}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        self._ensure()
        page = max(1, _int(pg, 1))
        tid = _s(tid)
        params = {
            "cat_id": CAT_ID,
            "page": page,
            "page_size": PER_PAGE,
        }
        info = CAT_MAP.get(tid)
        if info:
            params["content_type"] = 0
            for index, menu_id in enumerate(info[1], 1):
                params["level%d" % index] = menu_id
        else:
            # "all" 以及未知 tid 都走短剧总目录，避免旧壳传值造成空页
            params["content_type"] = 1

        # 排序筛选；extend 可能是 dict 或 JSON 字符串
        ext = extend
        if isinstance(ext, str):
            try:
                ext = json.loads(ext or "{}")
            except Exception:
                ext = {}
        sort = ""
        if isinstance(ext, dict):
            sort = _s(ext.get("sort") or "")
        if sort in ALLOWED_SORTS:
            params["sort"] = sort

        data = self._api("/content/list", params, ttl=TTL_LIST)
        rows = data.get("list") or []
        videos = self._videos(rows)
        total = _int(data.get("total"), 0)
        if total < 0:
            total = 0
        if total == 0 and videos:
            total = (page - 1) * PER_PAGE + len(videos)
        if total > 0:
            pagecount = int(math.ceil(total / float(PER_PAGE)))
        else:
            pagecount = page
        if pagecount < page:
            pagecount = page
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": PER_PAGE,
            "total": total,
            "list": videos,
        }

    # ------------------------------------------------------------------
    # TVBox 接口：搜索
    # ------------------------------------------------------------------
    def searchContent(self, key, quick=False, pg="1"):
        self._ensure()
        page = max(1, _int(pg, 1))
        keyword = _clean(key)
        if not keyword:
            return {"page": page, "pagecount": page, "limit": PER_PAGE, "total": 0, "list": []}
        data = self._api("/content/list", {
            "content_type": 1,
            "cat_id": CAT_ID,
            "keyword": keyword,
            "page": page,
            "page_size": PER_PAGE,
        }, ttl=TTL_LIST)
        videos = self._videos(data.get("list") or [])
        total = _int(data.get("total"), 0)
        if total < 0:
            total = 0
        if total == 0 and videos:
            total = (page - 1) * PER_PAGE + len(videos)
        if total > 0:
            pagecount = int(math.ceil(total / float(PER_PAGE)))
        else:
            pagecount = page
        if pagecount < page:
            pagecount = page
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": PER_PAGE,
            "total": total,
            "list": videos,
        }

    # ------------------------------------------------------------------
    # TVBox 接口：详情
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        self._ensure()
        vid = self._first_id(ids)
        if not vid:
            return {"list": []}
        data = self._api("/content/detail", {"content_type": 1, "id": vid}, ttl=TTL_DETAIL)
        content = data.get("content")
        if not isinstance(content, dict):
            return {"list": []}

        cid = _s(content.get("id") or vid)
        ctype = _int(content.get("content_type"), 1) or 1
        rid = _s(content.get("resource_id") or "").replace("|", "")
        episodes = self._episodes(rid, ctype) if rid else []

        item = self._video_item(content)
        if not item:
            item = {
                "vod_id": cid,
                "vod_name": _clean(content.get("name") or ""),
                "vod_pic": _s(content.get("cover_image") or ""),
                "vod_remarks": "",
                "vod_year": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": _clean(content.get("description") or ""),
            }
        item["vod_id"] = cid
        if episodes and not item.get("vod_remarks"):
            item["vod_remarks"] = "%d集" % len(episodes)

        parts = []
        for index, ep in enumerate(episodes, 1):
            if not isinstance(ep, dict):
                continue
            did = _s(ep.get("detail_id") or ep.get("id") or "").replace("|", "")
            if not did:
                continue
            name = _clean(ep.get("name") or "")
            # TVBox 用 # 分集、$ 分名称与地址，标题里不能残留半角分隔符
            name = name.replace("#", "＃").replace("$", "＄")
            if not name:
                name = "第%d集" % index
            token = "yh|%d|%s|%s" % (ctype, rid, did)
            parts.append(name + "$" + token)

        item["vod_play_from"] = NAME
        item["vod_play_url"] = "#".join(parts)
        return {"list": [item]}

    # ------------------------------------------------------------------
    # TVBox 接口：播放
    # ------------------------------------------------------------------
    def _media_headers(self):
        return {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Accept": "*/*",
        }

    def _probe_media(self, url, headers):
        """真下头部校验；返回 m3u8/media 类型，失败返回空串。"""
        if not url.startswith(("http://", "https://")):
            return ""
        try:
            resp = self.session.get(url, headers=headers, timeout=PLAY_TIMEOUT, stream=True)
            try:
                if resp.status_code not in (200, 206):
                    return ""
                ctype = _s(resp.headers.get("Content-Type")).lower()
                head = b""
                for chunk in resp.iter_content(4096):
                    if chunk:
                        head += chunk
                        if len(head) >= 4096:
                            break
                if head[:2] == b"\x1f\x8b":
                    try:
                        head = gzip.decompress(head)
                    except Exception:
                        pass
                if b"#EXTM3U" in head[:1024]:
                    return "m3u8"
                if ctype.startswith(("video/", "audio/")):
                    return ctype.split(";", 1)[0].strip()
                if b"ftyp" in head[:64]:
                    return "mp4"
                return ""
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except Exception:
            return ""

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure()
        headers = self._media_headers()
        raw = _s(id)

        # 兼容直接传入媒体地址
        if raw.startswith(("http://", "https://")):
            fmt = self._probe_media(raw, headers)
            if fmt:
                return self._play_ok(raw, fmt)
            return self._play_empty(headers)

        parts = raw.split("|")
        if len(parts) < 4 or parts[0] != "yh":
            return self._play_empty(headers)
        ctype = _int(parts[1], 1) or 1
        resource_id = parts[2].strip()
        detail_id = parts[3].strip()
        if not resource_id or not detail_id:
            return self._play_empty(headers)

        data = self._api("/content/body", {
            "resource_id": resource_id,
            "content_type": ctype,
            "detail_id": detail_id,
        }, ttl=0)
        if not data:
            return self._play_empty(headers)

        # 与站点前端一致：access ∈ [1,3,4] 才使用 playback_sources；
        # 其他情况仅使用站点公开的 preview，不尝试任何绕过。
        access = _int(data.get("access"), 0)
        raw_url = ""
        if access in (1, 3, 4):
            sources = data.get("playback_sources")
            if isinstance(sources, list):
                for src in sources:
                    if isinstance(src, dict):
                        value = _s(src.get("url") or "")
                        if value:
                            raw_url = value
                            break
        if not raw_url:
            preview = _s(data.get("preview") or "")
            if preview:
                raw_url = preview
        if not raw_url:
            return self._play_empty(headers)

        url = urljoin(self.host + "/", raw_url)
        fmt = self._probe_media(url, headers)
        if not fmt:
            return self._play_empty(headers)
        return self._play_ok(url, fmt)

    def _play_empty(self, headers):
        return {
            "parse": 1,
            "jx": 0,
            "playUrl": "",
            "url": "",
            "header": headers,
        }

    def _play_ok(self, url, fmt):
        play_url = url
        if fmt == "m3u8" and ".m3u8" not in urlparse(play_url).path.lower():
            # 站点播放清单路径本身不带扩展名；附加一个被服务端忽略的查询参数，
            # 让按 URL 字符串判断 HLS 的壳也能识别（实测接口仍返回 200 + #EXTM3U）。
            if "#" not in play_url:
                sep = "&" if "?" in play_url else "?"
                play_url = play_url + sep + "f=.m3u8"
        return {
            "parse": 0,
            "jx": 0,
            "playUrl": "",
            "url": play_url,
            "header": self._media_headers(),
            "format": fmt,
        }

    # ------------------------------------------------------------------
    # 兼容辅助
    # ------------------------------------------------------------------
    def isVideoFormat(self, url):
        low = _s(url).lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".ts", "/playback-playlist", "/content/preview/"))

    def manualVideoCheck(self):
        return False

    def action(self, action=None):
        return {}
