# -*- coding: utf-8 -*-
"""
量子资源 Python Spider (提速优化版)
优化点：Session连接池 / 并发副源聚合 / 更长缓存 / 精简播放返回
"""

import sys
import json
import re
import time
import threading
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.append('..')

# ===== 兼容导入 & 全局 Session =====
_SESSION = None

try:
    from base.spider import Spider
except ImportError:
    try:
        import requests as _rq
        try:
            import urllib3; urllib3.disable_warnings()
        except Exception:
            pass
        _SESSION = _rq.Session()
        _SESSION.verify = False
        _SESSION.headers.update({"Connection": "keep-alive"})

        adapter = _rq.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=50, max_retries=1)
        _SESSION.mount('https://', adapter)
        _SESSION.mount('http://', adapter)

        class Spider:
            def fetch(self, url, headers=None, **kw):
                timeout = kw.pop('timeout', 15)
                r = _SESSION.get(url, headers=headers, timeout=timeout, **kw)
                r.encoding = 'utf-8'
                return r
    except ImportError:
        import urllib.request as _ur, ssl as _ssl

        class _FakeResp:
            def __init__(self, data):
                self.text = data.decode('utf-8', 'ignore')
                self.content = data

        class Spider:
            def fetch(self, url, headers=None, **kw):
                timeout = kw.pop('timeout', 15)
                ctx = _ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = _ssl.CERT_NONE
                req = _ur.Request(url, headers=headers or {})
                return _FakeResp(_ur.urlopen(req, timeout=timeout, context=ctx).read())

# ============================================================
# 常量
# ============================================================
HOST    = "https://cj.lziapi.com"
PRI_API = HOST + "/api.php/provide/vod/"
UA      = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) "
           "AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/120.0.0.0 Mobile Safari/537.36")

SEC_APIS = [
    ("速播", "https://subocj.com/api.php/provide/vod/"),
    ("就要", "https://jyzyapi.com/api.php/provide/vod/"),
    ("极速", "https://jszyapi.com/api.php/provide/vod/"),
]

ROUTE_ALIAS = {
    "liangzi": "量子线路", "lzm3u8": "M3U8-量子",
    "subyun": "速播线路", "subm3u8": "M3U8-速播",
    "jinyingyun": "就要线路", "jinyingm3u8": "M3U8-就要",
    "jsyun": "极速线路", "jsm3u8": "M3U8-极速",
    "http": "下载线路",
}

CLASSES = [
    {"type_id": "featured", "type_name": "精选"},
    {"type_id": "13",       "type_name": "电视剧"},
    {"type_id": "8",        "type_name": "电影"},
    {"type_id": "25",       "type_name": "综艺"},
    {"type_id": "29",       "type_name": "动漫"},
    {"type_id": "46",       "type_name": "短剧"},
    {"type_id": "37",       "type_name": "体育"},
]

# 筛选器（保持原样）
_YEAR = {"key": "year", "name": "年份", "value": [
    {"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"},
    {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}
]}
_BY = {"key": "by", "name": "排序", "value": [
    {"n": "最新", "v": "time"}, {"n": "人气", "v": "hits"}, {"n": "评分", "v": "score"}
]}

FILTERS = {
    "featured": [_BY],
    "13":  [_YEAR], "8": [_YEAR], "25": [_YEAR],
    "29":  [_YEAR], "46": [_YEAR, _BY], "37": [_YEAR],
}

# ============================================================
# 缓存（延长 TTL，提高命中率）
# ============================================================
class _TtlCache:
    def __init__(self):
        self._store = {}
    def get(self, key):
        item = self._store.get(key)
        if item and time.time() - item[1] < item[2]:
            return item[0]
        return None
    def set(self, key, value, ttl):
        self._store[key] = (value, time.time(), ttl)

_cache = _TtlCache()

# ============================================================
# Spider 主类
# ============================================================
class Spider(Spider):

    def __init__(self):
        self._home_cache = []
        self._home_cache_time = 0
        self.header = {"User-Agent": UA, "Referer": HOST + "/"}
        self._sess = _SESSION

    def getName(self):
        return "量子资源"

    def init(self, extend=""):
        self.extend = "" if isinstance(extend, list) else (extend or "")

    # ─── 网络工具（复用 Session）─────────────────────────────────────
    def _rsp_text(self, rsp):
        if rsp is None: return ""
        if isinstance(rsp, str): return rsp
        if isinstance(rsp, bytes): return rsp.decode('utf-8', 'ignore')
        try: return rsp.text
        except Exception:
            try: return rsp.content.decode('utf-8', 'ignore')
            except Exception: return ""

    def _get_json(self, url, timeout=6):
        try:
            if self._sess:
                r = self._sess.get(url, headers=self.header, timeout=timeout)
                r.encoding = 'utf-8'
                return r.json()
            else:
                text = self._rsp_text(self.fetch(url, headers=self.header, timeout=timeout))
                return json.loads(text) if text else None
        except Exception:
            return None

    def _get_json_raw(self, url, timeout=4):
        try:
            if self._sess:
                r = self._sess.get(url, headers={"User-Agent": UA}, timeout=timeout)
                r.encoding = 'utf-8'
                return r.json()
            else:
                import urllib.request as ur, ssl
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                req = ur.Request(url, headers={"User-Agent": UA})
                data = ur.urlopen(req, timeout=timeout, context=ctx).read()
                return json.loads(data.decode('utf-8', 'ignore'))
        except Exception:
            return None

    # ─── 辅助 ────────────────────────────────────────────────────────
    @staticmethod
    def _norm_pic(pic):
        pic = (pic or "").strip()
        return ("https:" + pic) if pic.startswith("//") else pic

    @staticmethod
    def _alias_routes(from_str):
        parts = from_str.split("$$$") if from_str else []
        return "$$$".join(ROUTE_ALIAS.get(p.strip(), p.strip()) for p in parts)

    def _item_to_card(self, item):
        return {
            "vod_id":      str(item.get("vod_id", "")),
            "vod_name":    item.get("vod_name", "未知"),
            "vod_pic":     self._norm_pic(item.get("vod_pic", "")),
            "vod_remarks": item.get("vod_remarks", ""),
        }

    # ─── 多源线路并发聚合 ─────────────────────────────────────────────
    def _fetch_sec_routes_parallel(self, title):
        results = []

        def fetch_one(name, api):
            try:
                enc = quote(title, safe='')
                r = self._get_json_raw(api + "?ac=videolist&wd=" + enc + "&pg=1", timeout=4)
                if not r or not r.get("list"):
                    return
                for item in r["list"]:
                    if title in item.get("vod_name", ""):
                        d = self._get_json_raw(
                            api + "?ac=videolist&ids=" + str(item["vod_id"]), timeout=4)
                        if d and d.get("list"):
                            sec = d["list"][0]
                            f, u = sec.get("vod_play_from", ""), sec.get("vod_play_url", "")
                            if f and u:
                                results.append((f, u))
                        break
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=len(SEC_APIS)) as executor:
            futures = [executor.submit(fetch_one, n, a) for n, a in SEC_APIS]
            for f in as_completed(futures, timeout=6):
                try: f.result()
                except Exception: pass
        return results

    def _build_detail(self, item):
        content = re.sub(r'<[^>]+>', '', item.get("vod_content") or item.get("vod_blurb") or "").strip()
        pri_from = item.get("vod_play_from", "")
        pri_url = item.get("vod_play_url", "")
        down_from = item.get("vod_down_from", "")
        down_url = item.get("vod_down_url", "")

        sec_results = []
        title = item.get("vod_name", "")
        if title:
            sec_results = self._fetch_sec_routes_parallel(title)

        all_froms = pri_from.split("$$$") if pri_from else []
        all_urls = pri_url.split("$$$") if pri_url else []
        if down_url and down_url.strip():
            all_froms.append(down_from or "http")
            all_urls.append(down_url)
        for sec_f, sec_u in sec_results:
            for f, u in zip(sec_f.split("$$$"), sec_u.split("$$$")):
                if f.strip() and u.strip():
                    all_froms.append(f.strip())
                    all_urls.append(u.strip())

        return {
            "vod_id": str(item.get("vod_id", "")),
            "vod_name": item.get("vod_name", "未知"),
            "vod_pic": self._norm_pic(item.get("vod_pic", "")),
            "type_name": item.get("type_name", ""),
            "vod_year": str(item.get("vod_year", "")),
            "vod_area": item.get("vod_area", ""),
            "vod_remarks": item.get("vod_remarks", ""),
            "vod_actor": item.get("vod_actor", ""),
            "vod_director": item.get("vod_director", ""),
            "vod_content": content,
            "vod_play_from": self._alias_routes("$$$".join(all_froms)),
            "vod_play_url": "$$$".join(all_urls),
        }

    # ============================================================
    # 首页（缓存 10 分钟）
    # ============================================================
    def homeContent(self, filter):
        return {"class": CLASSES, "filters": FILTERS}

    def homeVideoContent(self):
        now = int(time.time())
        if self._home_cache and now - self._home_cache_time < 600:
            return {"list": self._home_cache}
        data = self._get_json(PRI_API + "?ac=videolist&pg=1&by=time", timeout=6)
        if not data or not data.get("list"):
            return {"list": []}
        cards = [self._item_to_card(i) for i in data["list"]]
        self._home_cache = cards
        self._home_cache_time = now
        return {"list": cards}

    # ============================================================
    # 分类（缓存 5 分钟）
    # ============================================================
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
            ext = {}
            if extend:
                if isinstance(extend, dict): ext = extend
                elif isinstance(extend, str):
                    try: ext = json.loads(extend)
                    except: ext = {}

            year = ext.get("year", "")
            by = ext.get("by", "time")
            area = ext.get("area", "")
            lang = ext.get("lang", "")
            sub_t = ext.get("t", "")

            if tid == "featured":
                url = PRI_API + "?ac=videolist&pg=%d&by=%s" % (page, by or "time")
            else:
                eff_tid = sub_t if sub_t else tid
                url = PRI_API + "?ac=videolist&t=%s&pg=%d" % (eff_tid, page)
                if by: url += "&by=" + by
                if year: url += "&year=" + year
                if area: url += "&area=" + quote(area, safe='')
                if lang: url += "&lang=" + quote(lang, safe='')

            cached = _cache.get("cat_" + url)
            if cached: return cached

            data = self._get_json(url, timeout=6)
            if not data:
                return {"page": page, "pagecount": 1, "limit": 20, "total": 0, "list": []}

            result = {
                "list": [self._item_to_card(i) for i in data.get("list", [])],
                "page": page,
                "pagecount": int(data.get("pagecount", 1)),
                "limit": 20,
                "total": int(data.get("total", 0)),
            }
            _cache.set("cat_" + url, result, ttl=300)
            return result
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": 20, "total": 0, "list": []}

    # ============================================================
    # 详情（缓存 5 分钟，副源并发）
    # ============================================================
    def detailContent(self, ids):
        if isinstance(ids, str): ids = [ids]
        vod_id = str(ids[0])
        cached = _cache.get("det_" + vod_id)
        if cached: return cached

        data = self._get_json(PRI_API + "?ac=videolist&ids=" + vod_id, timeout=6)
        if not data or not data.get("list"):
            return {"list": []}

        vod = self._build_detail(data["list"][0])
        if not vod.get("vod_play_url"):
            return {"list": []}

        result = {"list": [vod]}
        _cache.set("det_" + vod_id, result, ttl=300)
        return result

    # ============================================================
    # 搜索
    # ============================================================
    def searchContent(self, key, quick, pg="1"):
        try:
            key = (key or "").strip()
            if not key: return {"list": []}
            page = max(1, int(pg or 1))
            encoded = quote(key, safe='')
            data = self._get_json(PRI_API + "?ac=videolist&wd=%s&pg=%d" % (encoded, page), timeout=8)
            if not data or not data.get("list"):
                return {"list": []}
            return {"list": [self._item_to_card(i) for i in data["list"]]}
        except Exception:
            return {"list": []}

    # ============================================================
    # 播放（核心修复）
    # ============================================================
    def _pick_referer(self, url):
        """根据播放地址域名匹配最合适的 Referer；未知 CDN 不设避免 403"""
        u = (url or "").lower()
        # 量子资源 CDN 通常不校验 Referer，设了反而可能 403
        if "lziapi" in u:
            return ""
        if "subocj" in u:
            return "https://subocj.com/"
        if "jyzyapi" in u:
            return "https://www.jyzy.com/"
        if "jszyapi" in u:
            return "https://jszyapi.com/"
        # 未知 CDN（如阿里/腾讯/自建），不设 Referer 最通用
        return ""

    def playerContent(self, flag, id, vipFlags):
        try:
            if not id:
                return {"parse": 0, "url": ""}

            play_url = str(id).strip().replace("\\/", "/")

            # 处理 "名称$URL" 格式
            if "$" in play_url:
                parts = play_url.split("$", 1)
                if len(parts) == 2 and parts[1].startswith(("http://", "https://")):
                    play_url = parts[1]

            # 非 HTTP 地址，交给播放器嗅探
            if not play_url.startswith(("http://", "https://")):
                return {"parse": 1, "url": play_url, "header": {"User-Agent": UA}}

            url_lower = play_url.lower()

            headers = {"User-Agent": UA}
            referer = self._pick_referer(play_url)
            if referer:
                headers["Referer"] = referer

            # 明确媒体直链（宽松匹配，兼容带参数无后缀的 m3u8）
            is_media = any(ext in url_lower for ext in (
                ".m3u8", ".mp4", ".flv", ".ts", ".mkv",
                "m3u8?", "mp4?", "format=m3u8",
            ))

            if is_media:
                result = {"parse": 0, "url": play_url, "header": headers}
                if ".m3u8" in url_lower or "m3u8?" in url_lower:
                    result["format"] = "application/x-mpegurl"
                return result

            # 苹果CMS API 返回的 vod_play_url 基本都是直链，直接 parse=0
            return {"parse": 0, "url": play_url, "header": headers}
        except Exception as e:
            print(f"播放数据获取失败: {e}")
            return {"parse": 0, "url": str(id), "header": {"User-Agent": UA}}

    def localProxy(self, param):
        # parse=0 直连时不会被调用；保留兼容
        return [200, "text/plain", b"ok", {}]

    def destroy(self): pass
    def close(self): self.destroy()