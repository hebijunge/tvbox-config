# -*- coding: utf-8 -*-
import sys
import json
import re
import time
import ssl
import hmac
import random
import hashlib
import threading
import urllib.request
import urllib.parse
import http.cookiejar
from urllib.error import URLError, HTTPError

try:
    from concurrent.futures import ThreadPoolExecutor, as_completed
except Exception:
    ThreadPoolExecutor = None
    as_completed = None

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        def __init__(self):
            pass

# ==================== 网址配置（集中在最前） ====================
HOST = "https://lgzyz.xyz"
PARSE_HOST = "https://vv00.xyz"
DEMO_HOST = "https://yanshi.lgzyz.xyz"
SITE_NAME = "蓝光影视"
# ===============================================================

# ==================== 影视名清晰度清洗 ====================
_QUALITY_WORD = (
    r"(?:4K|8K|2160P|1080P|720P|480P|360P|"
    r"蓝光|高清|超清|超高清|标清|"
    r"BluRay|Blu-?ray|WEB-?DL|WEBRip|WEB-?Rip|REMUX|HDTV|FHD|UHD|HD|BD)"
)
_QUALITY_BRACKET_RE = re.compile(
    r"[（(【\[]\s*" + _QUALITY_WORD + r"\s*[）)】\]]",
    re.IGNORECASE,
)
_QUALITY_BARE_RE = re.compile(
    r"(?<!\S)" + _QUALITY_WORD + r"(?!\S)",
    re.IGNORECASE,
)
# =========================================================

# ==================== 海报备注（副标题）清洗 ====================
# 英文清晰度 / 编码 / 字幕类型等简称（整段删除）
_REMARKS_EN_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:"
    r"Blu-?ray|WEB-?DL|WEBRip|WEB-?Rip|REMUX|HDTV|HDRip|DVDRip|"
    r"2160P|1080P|720P|480P|360P|240P|4K|8K|"
    r"HEVC|AVC|X26[45]|H\.?26[45]|"
    r"DDP|AAC|AC3|EAC3|DTS|FLAC|MP3|"
    r"FHD|UHD|HDR|DVD|HD|BD|DV|TS|TC|CAM"
    r")"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)
# =========================================================


class Spider(BaseSpider):
    TAG_ORDER = ["短剧", "电影", "电视剧", "动漫", "综艺", "电影解说", "预告片"]
    TAG_PID = {"电影": 1, "电视剧": 2, "动漫": 47, "综艺": 48,
               "短剧": 50, "电影解说": 51, "预告片": 52}
    PAGE_SIZE = 20

    # 缓存 TTL（秒）
    LIST_CACHE_TTL = 120       # 分类/列表 2 分钟
    DETAIL_CACHE_TTL = 300     # 详情 5 分钟
    TOTALS_CACHE_TTL = 3600    # 分类总数 60 分钟
    PLAY_CACHE_TTL = 300       # 播放真链 5 分钟

    PLAY_INDICATORS = {
        "platform": "Win32",
        "language": "zh-CN",
        "hardwareConcurrency": 8,
        "mimeTypes": 2,
        "deviceMemory": 8,
        "timezone": -480,
        "plugins": "Chrome PDF Viewer",
        "audioFingerprint": "48000:2",
        "fontList": "Arial,Helvetica,Times New Roman,Segoe UI,Tahoma,Verdana,Microsoft YaHei,SimSun",
        "canvasNoise": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMgAAAAoCAYAAAA",
        "webglVendor": "WebKit",
        "webglRenderer": "Google Inc. (NVIDIA) / ANGLE (NVIDIA, NVIDIA GeForce GTX 1050 Direct3D11 vs_5_0 ps_5_0, D3D11)",
        "touchSupport": 0,
        "screenInfo": "1920x1080x24"
    }

    def __init__(self):
        super(Spider, self).__init__()
        self.host = HOST
        self.parse_host = PARSE_HOST
        self.demo_host = DEMO_HOST
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Encoding": "identity"
        }
        self.ctx = ssl._create_unverified_context()
        self.brandDirector = SITE_NAME
        self.play_cache = {}
        self._groups_cache = None
        self._groups_lock = threading.Lock()
        self._pid_children = {}
        self._totals_cache = {}
        # 新增缓存
        self._list_cache = {}
        self._detail_cache = {}

    def getName(self):
        return SITE_NAME

    def init(self, extend=""):
        if extend:
            try:
                cfg = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(cfg, dict):
                    if "host" in cfg and cfg["host"]:
                        self.host = cfg["host"].rstrip("/")
                    if "api" in cfg and cfg["api"]:
                        self.host = cfg["api"].rstrip("/")
                    if "parse_host" in cfg and cfg["parse_host"]:
                        self.parse_host = cfg["parse_host"].rstrip("/")
                    if "demo_host" in cfg and cfg["demo_host"]:
                        self.demo_host = cfg["demo_host"].rstrip("/")
            except Exception:
                pass

    # ==================== HTTP 工具 ====================
    def _http_get(self, url, headers=None, timeout=8):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, headers=h)
        for _ in range(3):
            try:
                with urllib.request.urlopen(req, context=self.ctx, timeout=timeout) as resp:
                    return resp.read().decode("utf-8", "ignore")
            except Exception:
                time.sleep(0.3)
        return ""

    def _opener(self):
        try:
            return urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                urllib.request.HTTPSHandler(context=self.ctx))
        except Exception:
            return urllib.request.build_opener(urllib.request.HTTPSHandler(context=self.ctx))

    @staticmethod
    def _q(u):
        try:
            return urllib.parse.quote(u, safe=":/?&=#%+,;@!$()*[]~")
        except Exception:
            return u

    def _oget(self, opener, url, headers=None, timeout=12, data=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        if data is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(self._q(url), data=body, headers=h, method="POST")
        else:
            req = urllib.request.Request(self._q(url), headers=h)
        try:
            with opener.open(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "ignore"), resp.status, resp.headers
        except Exception:
            return "", 0, {}

    def _clean_vod_name(self, name):
        """去除影视名中的清晰度相关文字（4K / 1080P / 蓝光 / HD ...）"""
        if not name:
            return ""
        s = str(name)
        s = _QUALITY_BRACKET_RE.sub("", s)
        s = _QUALITY_BARE_RE.sub("", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s or str(name).strip()

    def _clean_remarks(self, remarks):
        """清洗海报副标题：去除品牌前缀与英文清晰度/编码等简称，
        只保留真实剧集数（如“更新至20集/全40集”）与中文字幕标识（中字/国语/粤语等）"""
        if not remarks:
            return ""
        s = str(remarks)
        # 统一字幕标识为中文
        s = re.sub(r"中英[双]?字(?:幕)?", "中字", s)
        s = re.sub(r"双语字幕", "中字", s)
        s = re.sub(r"简繁(?:双)?字(?:幕)?", "中字", s)
        s = re.sub(r"内封(?:中字|字幕)", "中字", s)
        # 删除英文清晰度/编码/字幕类型简称
        s = _REMARKS_EN_RE.sub("", s)
        # 整理多余空白与分隔符
        s = re.sub(r"[\s\.\-_·|/,;]+", " ", s).strip()
        s = re.sub(r"^[\s,;|/\-·]+|[\s,;|/\-·]+$", "", s)
        return s

    def _format_remarks(self, brand, meta):
        # 海报副标题不再叠加品牌名（去掉“蓝光影视”标识），只显示真实剧集/字幕信息
        return self._clean_remarks(meta)

    # ==================== 分类归组（加锁） ====================
    def _load_groups(self):
        if self._groups_cache is not None:
            return self._groups_cache
        with self._groups_lock:
            if self._groups_cache is not None:
                return self._groups_cache
            url = "%s/api.php/provide/vod/?ac=list" % self.host
            txt = self._http_get(url, timeout=10)
            groups = {}
            children = {}
            if txt:
                try:
                    data = json.loads(txt)
                    for c in data.get("class", []) or []:
                        try:
                            tid = int(c.get("type_id", 0))
                            pid = int(c.get("type_pid", 0) or 0)
                        except Exception:
                            continue
                        if pid == 0:
                            continue
                        children.setdefault(pid, []).append(
                            {"id": str(tid), "name": c.get("type_name", "")})
                    self._pid_children = children
                    for tag in self.TAG_ORDER:
                        pid = self.TAG_PID.get(tag, 0)
                        subs = children.get(pid) or []
                        groups[tag] = subs if subs else [{"id": str(pid), "name": tag}]
                except Exception:
                    pass
            if not groups:
                for tag in self.TAG_ORDER:
                    groups[tag] = [{"id": str(self.TAG_PID.get(tag, "")), "name": tag}]
            self._groups_cache = groups
            return groups

    def _tag_subs(self, tag):
        groups = self._load_groups()
        tag = ("" if tag is None else str(tag)).strip()
        if tag in groups:
            return groups[tag]
        for name, pid in self.TAG_PID.items():
            if tag == str(pid):
                return groups.get(name) or [{"id": tag, "name": name}]
        return [{"id": tag, "name": tag}]

    def _first_tid_of(self, tag):
        subs = self._tag_subs(tag)
        return subs[0]["id"] if subs else str(tag)

    # ==================== 合并分页 ====================
    def _sub_totals(self, tag, year=""):
        key = (tag, year or "")
        now = time.time()
        hit = self._totals_cache.get(key)
        if hit and now < hit[0]:
            return hit[1]
        subs = self._tag_subs(tag)
        if len(subs) <= 1:
            return {}

        def one(s):
            try:
                got = self._fetch_list(s["id"], 1, year)
                if got.get("total"):
                    return s["id"], int(got["total"])
            except Exception:
                pass
            return s["id"], None

        res = {}
        if ThreadPoolExecutor:
            try:
                with ThreadPoolExecutor(max_workers=10) as ex:
                    for tid, tot in ex.map(one, subs):
                        if tot:
                            res[tid] = tot
            except Exception:
                res = {}
        if not res:
            for s in subs[:4]:
                tid, tot = one(s)
                if tot:
                    res[tid] = tot
        ordered = {}
        for s in subs:
            if s["id"] in res:
                ordered[s["id"]] = res[s["id"]]
        self._totals_cache[key] = (now + self.TOTALS_CACHE_TTL, ordered)
        return ordered

    def _merged_list(self, tag, pg, year=""):
        subs = self._tag_subs(tag)
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        totals = self._sub_totals(tag, year)
        if not totals:
            return self._fetch_list(subs[0]["id"] if subs else tag, pg, year)
        size = self.PAGE_SIZE
        grand = sum(totals.values())
        pagecount = int((grand + size - 1) // size) if grand else 1
        result = {"list": [], "page": pg, "pagecount": pagecount, "limit": size, "total": grand}
        if pg > pagecount:
            return result
        offset = (pg - 1) * size
        end = offset + size
        need = []
        pos = 0
        for tid, tot in totals.items():
            seg_start = pos
            seg_end = pos + tot
            pos = seg_end
            if seg_end <= offset or seg_start >= end:
                continue
            a = max(offset, seg_start) - seg_start
            b = min(end, seg_end) - seg_start
            cur = a
            while cur < b:
                p = cur // size + 1
                inpage = cur - (p - 1) * size
                take = min(b - cur, size - inpage)
                need.append((tid, p, inpage, take))
                cur += take
        uniq = []
        seen = set()
        for tid, p, _i, _t in need:
            if (tid, p) not in seen:
                seen.add((tid, p))
                uniq.append((tid, p))

        def one(item):
            try:
                got = self._fetch_list(item[0], item[1], year)
                return item, got.get("list", [])
            except Exception:
                return item, []

        pages = {}
        if len(uniq) > 1 and ThreadPoolExecutor:
            try:
                with ThreadPoolExecutor(max_workers=min(4, len(uniq))) as ex:
                    for k, lst in ex.map(one, uniq):
                        pages[k] = lst
            except Exception:
                pages = {}
        for k in uniq:
            if k not in pages:
                kk, lst = one(k)
                pages[kk] = lst
        out = []
        for tid, p, inpage, take in need:
            lst = pages.get((tid, p)) or []
            out.extend(lst[inpage:inpage + take])
        if not out and pg == 1:
            return self._fetch_list(subs[0]["id"] if subs else tag, 1, year)
        result["list"] = out
        return result

    # ==================== 首页 / 分类 ====================
    def _filters_for(self, tag):
        subs = self._tag_subs(tag)
        out = []
        if len(subs) > 1:
            vals = [{"n": "全部", "v": ""}]
            for s in subs:
                vals.append({"n": s["name"], "v": s["id"]})
            out.append({"key": "class", "name": "分类", "value": vals})
        years = [{"n": "全部", "v": ""}]
        for y in range(2026, 2009, -1):
            years.append({"n": str(y), "v": str(y)})
        out.append({"key": "year", "name": "年份", "value": years})
        return out

    def homeContent(self, filter):
        result = {"class": [], "filters": {}, "list": []}
        groups = self._load_groups()
        if not groups:
            return result
        for tag in self.TAG_ORDER:
            if not groups.get(tag):
                continue
            result["class"].append({"type_id": tag, "type_name": tag})
            result["filters"][tag] = self._filters_for(tag)
        try:
            result["list"] = self._merged_list("电影", 1, "").get("list", [])
        except Exception:
            result["list"] = []
        if not result["list"]:
            try:
                result["list"] = self._fetch_list(self._first_tid_of("电影"), 1, "").get("list", [])
            except Exception:
                pass
        return result

    def homeVideoContent(self):
        res = self.homeContent(False)
        return {"list": res.get("list", [])}

    def _fetch_list(self, tid, pg, year=""):
        result = {"list": [], "page": int(pg), "pagecount": 1, "limit": 20, "total": 0}
        cache_key = (str(tid), str(pg), str(year or ""))
        now = time.time()
        hit = self._list_cache.get(cache_key)
        if hit and now < hit[0]:
            cached = hit[1]
            return {
                "list": [dict(x) for x in cached["list"]],
                "page": cached["page"],
                "pagecount": cached["pagecount"],
                "limit": cached["limit"],
                "total": cached["total"],
            }
        url = "%s/api.php/provide/vod/?ac=detail&t=%s&pg=%s" % (self.host, tid, pg)
        if year:
            url += "&year=%s" % urllib.parse.quote(str(year))
        txt = self._http_get(url, timeout=15)
        if not txt:
            return result
        try:
            data = json.loads(txt)
            result["page"] = int(data.get("page", pg) or pg)
            result["pagecount"] = int(data.get("pagecount", 1) or 1)
            result["limit"] = int(data.get("limit", 20) or 20)
            result["total"] = int(data.get("total", 0) or 0)
            vod_list = []
            for it in data.get("list", []) or []:
                vod_list.append({
                    "vod_id": str(it.get("vod_id", "")),
                    "vod_name": self._clean_vod_name(it.get("vod_name", "")),
                    "vod_pic": it.get("vod_pic", ""),
                    "vod_remarks": self._clean_remarks(it.get("vod_remarks", "")),
                    "vod_year": it.get("vod_year", ""),
                    "type_id": str(it.get("type_id", "")),
                    "type_name": it.get("type_name", "")
                })
            result["list"] = vod_list
            if vod_list:
                self._list_cache[cache_key] = (now + self.LIST_CACHE_TTL, {
                    "list": [dict(x) for x in vod_list],
                    "page": result["page"],
                    "pagecount": result["pagecount"],
                    "limit": result["limit"],
                    "total": result["total"],
                })
        except Exception:
            pass
        return result

    def categoryContent(self, tid, pg, filter, extend):
        extend = extend or {}
        real_tid = str(extend.get("class") or "").strip()
        year = str(extend.get("year") or "").strip()
        if real_tid:
            return self._fetch_list(real_tid, pg, year)
        return self._merged_list(tid, pg, year)

    # ==================== 详情 ====================
    def _clean_play_url(self, play_url):
        out = []
        for line in (play_url or "").split("$$$"):
            eps = []
            for item in line.split("#"):
                item = item.strip()
                if not item:
                    continue
                if "$" in item:
                    name, url = item.split("$", 1)
                    name = name.replace("#", " ").replace("$", " ").strip()
                    url = url.strip()
                    if not name:
                        name = "正片"
                    eps.append("%s$%s" % (name, url))
                else:
                    eps.append(item.replace("#", " "))
            out.append("#".join(eps))
        return "$$$".join(out)

    def detailContent(self, ids):
        result = {"list": []}
        id_str = ",".join(str(i) for i in ids)
        cache_key = ("detail", id_str)
        now = time.time()
        hit = self._detail_cache.get(cache_key)
        if hit and now < hit[0]:
            return {"list": [dict(x) for x in hit[1]]}
        url = "%s/api.php/provide/vod/?ac=detail&ids=%s" % (self.host, id_str)
        txt = self._http_get(url, timeout=20)
        if not txt:
            return result
        try:
            data = json.loads(txt)
            for it in data.get("list", []):
                result["list"].append({
                    "vod_id": str(it.get("vod_id", "")),
                    "vod_name": self._clean_vod_name(it.get("vod_name", "")),
                    "vod_pic": it.get("vod_pic", ""),
                    "type_name": it.get("type_name", ""),
                    "vod_year": it.get("vod_year", ""),
                    "vod_area": it.get("vod_area", ""),
                    "vod_remarks": self._clean_remarks(it.get("vod_remarks", "")),
                    "vod_actor": (it.get("vod_actor") or "").strip(),
                    "vod_director": (it.get("vod_director") or "").strip(),
                    "vod_content": (it.get("vod_content") or "").strip(),
                    "vod_play_from": it.get("vod_play_from", ""),
                    "vod_play_url": self._clean_play_url(it.get("vod_play_url", ""))
                })
            if result["list"]:
                self._detail_cache[cache_key] = (
                    now + self.DETAIL_CACHE_TTL,
                    [dict(x) for x in result["list"]]
                )
        except Exception:
            pass
        return result

    # ==================== 播放解析 ====================
    def _play_headers(self):
        return {
            "User-Agent": self.headers["User-Agent"],
            "Referer": "%s/" % self.demo_host
        }

    def _random_device_id(self):
        try:
            return str(random.randint(-2147483648, 2147483647))
        except Exception:
            return str(int(time.time()))

    @staticmethod
    def _json_list(text):
        try:
            val = json.loads(text) if text else []
            return [str(x) for x in val] if isinstance(val, list) else []
        except Exception:
            return []

    def _resolve_stream(self, target_url):
        now = time.time()
        cached = self.play_cache.get(target_url)
        if cached and now < cached[1]:
            return cached[0]
        result = ""
        for variant in (1, 2):
            try:
                result = self._resolve_once(target_url, variant)
            except Exception:
                result = ""
            if result:
                break
        if result:
            self.play_cache[target_url] = (result, now + self.PLAY_CACHE_TTL)
        return result

    def _resolve_once(self, target_url, variant=1):
        opener = self._opener()
        page_url = "%s?url=%s" % (self.parse_host, urllib.parse.quote(target_url, safe=""))
        html, _st, _hd = self._oget(opener, page_url,
                                    {"Referer": "%s/" % self.demo_host}, 10)
        if not html:
            return ""
        sess_m = re.search(r"hishow\.php\?session=([a-fA-F0-9]+)", html)
        vu_m = re.search(r'videoUrl:\s*"([^"]+)"', html) or re.search(r"videoUrl:\s*'([^']+)'", html)
        if not sess_m or not vu_m:
            return ""
        sess = sess_m.group(1)
        js, _s2, _h2 = self._oget(opener, "%s/godoo/hishow.php?session=%s" % (self.parse_host, sess),
                                  {"Referer": page_url}, 10)
        nonce_m = re.search(r"var NONCE\s*=\s*['\"]([^'\"]+)", js)
        dtok_m = re.search(r'var DEVICE_TOKEN\s*=\s*["\']([^"\']+)', js)
        sec_m = re.search(r"var SECRET\s*=\s*['\"]([a-fA-F0-9]+)", js)
        rind_m = re.search(r"var RANDOM_INDICATORS\s*=\s*(\[[^\]]*\])", js)
        rkeys = self._json_list(rind_m.group(1) if rind_m else "")
        cind_m = re.search(r"var CORE_INDICATORS\s*=\s*(\[[^\]]*\])", js)
        ckeys = self._json_list(cind_m.group(1) if cind_m else "")
        rand_data = {}
        for k in rkeys:
            rand_data[k] = self.PLAY_INDICATORS.get(k, "")
        core_data = {}
        for k in ckeys:
            core_data[k] = self.PLAY_INDICATORS.get(k, "")
        domain = urllib.parse.urlparse(self.demo_host).hostname or "yanshi.lgzyz.xyz"
        boom_body = None
        if dtok_m:
            token = dtok_m.group(1)
            device_id = token if variant == 1 else self._random_device_id()
            payload = {
                "sessionId": sess,
                "isTop": True,
                "isRealBrowser": True,
                "isTrusted": variant != 1,
                "deviceId": device_id,
                "deviceToken": token,
                "domain": domain,
                "coreIndicators": core_data,
                "randomIndicators": rand_data
            }
            boom_body = {"payload": payload,
                         "nonce": nonce_m.group(1) if nonce_m else ""}
        elif nonce_m:
            payload = {
                "sessionId": sess,
                "isTop": True,
                "isRealBrowser": True,
                "isTrusted": False,
                "deviceId": self._random_device_id(),
                "domain": domain,
                "randomIndicators": rand_data
            }
            boom_body = {"payload": payload, "nonce": nonce_m.group(1)}
        elif sec_m:
            payload = {
                "sessionId": sess,
                "isTop": True,
                "isRealBrowser": True,
                "isTrusted": False,
                "deviceId": self._random_device_id(),
                "domain": domain,
                "randomIndicators": rand_data
            }
            pstr = json.dumps(payload, separators=(",", ":"))
            sig = hmac.new(sec_m.group(1).encode("utf-8"), pstr.encode("utf-8"),
                           hashlib.sha256).hexdigest()
            boom_body = {"payload": payload, "signature": sig}
        else:
            return ""
        resp, bst, _bh = self._oget(opener, "%s/godoo/boom.php" % self.parse_host,
                                    {"Referer": page_url, "Origin": self.parse_host},
                                    15, data=boom_body)
        if bst != 200 or '"success":true' not in (resp or "").replace(" ", ""):
            return ""
        pb_url = vu_m.group(1)
        if not pb_url.startswith("http"):
            pb_url = "%s%s" % (self.parse_host, pb_url)
        pb_html, pst, _ph = self._oget(opener, pb_url,
                                       {"Referer": page_url, "Accept": "text/html,*/*"}, 15)
        if not pb_html:
            return ""
        return self._pick_play_url(opener, pb_url, pb_html)

    def _pick_play_url(self, opener, pb_url, pb_html):
        cands = []

        def add(u):
            if not u:
                return
            u = u.strip()
            if u.startswith("//"):
                u = "https:" + u
            if u.startswith("http") and u not in cands and "/player/" not in u:
                cands.append(u)

        m = re.search(r'normalPlayUrl\s*:\s*["\']([^"\']+)', pb_html)
        if m:
            add(m.group(1))
        m = re.search(r"normalPlaySource\s*:\s*\{([\s\S]*?)\}", pb_html)
        if m:
            for k in ("real_play_url", "cached_url", "play_url"):
                mm = re.search(k + r'\s*:\s*["\']([^"\']+)', m.group(1))
                if mm:
                    add(mm.group(1))
        block = ""
        sm = re.search(r"window\.specialPlayConfig\s*=\s*\{([\s\S]*?)\n\s{8,}\};", pb_html)
        if sm:
            block = sm.group(1)
        if block:
            for k in ("cachedUrl",):
                mm = re.search(k + r'\s*:\s*["\']([^"\']+)', block)
                if mm:
                    add(mm.group(1))
            for mm in re.finditer(r'"(?:real_play_url|cached_url|play_url)"\s*:\s*"([^"]+)"', block):
                add(mm.group(1))
        for mm in re.finditer(r"raceSources\s*=\s*(\[[\s\S]*?\])\s*;", pb_html):
            try:
                for it in json.loads(mm.group(1)):
                    add(it.get("url"))
            except Exception:
                pass
        m = re.search(r'playerConfig\.videoUrl|videoUrl:\s*"([^"]+)"', pb_html)
        if m and m.group(1):
            add(m.group(1))

        # 并行探测：快速命中直链（这是线路加载提速的关键）
        if cands:
            if ThreadPoolExecutor and as_completed and len(cands) > 1:
                ex = None
                try:
                    ex = ThreadPoolExecutor(max_workers=min(len(cands), 6))
                    futures = [ex.submit(self._probe_stream, opener, u) for u in cands]
                    for fut in as_completed(futures):
                        try:
                            r = fut.result()
                        except Exception:
                            r = ""
                        if r:
                            for f in futures:
                                f.cancel()
                            return r
                except Exception:
                    pass
                finally:
                    if ex is not None:
                        try:
                            ex.shutdown(wait=False)
                        except Exception:
                            pass
            # 串行兜底
            for u in cands:
                ok = self._probe_stream(opener, u)
                if ok:
                    return ok

        if block:
            for mm in re.finditer(r'\{[^{}]*"mac_play_source"\s*:\s*"([^"]+)"[^{}]*\}', block):
                src = mm.group(1)
                got = self._resolve_special(opener, pb_url, src, pb_html)
                if not got:
                    continue
                ok = self._probe_stream(opener, got)
                if ok:
                    return ok
        return ""

    def _resolve_special(self, opener, pb_url, mac_src, pb_html):
        if mac_src == "dujia":
            sep = "&" if "?" in pb_url else "?"
            url = pb_url + sep + "resolve_dujia_plain=1"
        else:
            sep = "&" if "?" in pb_url else "?"
            url = pb_url + sep + "resolve_special_plain=1&resolve_source=" + urllib.parse.quote(mac_src)
        txt, st, _hd = self._oget(opener, url,
                                  {"Referer": pb_url, "Accept": "application/json"}, 12)
        try:
            data = json.loads(txt or "")
        except Exception:
            return ""
        if data.get("ok") is not True:
            return ""
        for k in ("url", "cached_url"):
            v = data.get(k)
            if v and str(v).startswith("http"):
                return v
        return ""

    def _probe_stream(self, opener, url):
        # 探测超时下调到 8s：拿不到就快速换下一条，用户感知更快
        txt, st, _hd = self._oget(opener, url, {"Accept": "*/*"}, 8)
        body = (txt or "").lstrip()
        if st != 200 or not body.startswith("#EXTM3U"):
            return ""
        if "#EXT-X-STREAM-INF" in body:
            best_url = ""
            best_bw = 0
            for m in re.finditer(r"#EXT-X-STREAM-INF:([^\n]*)\n([^\n#]+)", body):
                bw_m = re.search(r"BANDWIDTH=(\d+)", m.group(1))
                bw = int(bw_m.group(1)) if bw_m else 0
                if bw > best_bw:
                    best_bw = bw
                    best_url = m.group(2).strip()
            if best_url:
                vurl = urllib.parse.urljoin(url, best_url)
                t2, s2, _h2 = self._oget(opener, vurl, {"Accept": "*/*"}, 8)
                if s2 == 200 and (t2 or "").lstrip().startswith("#EXTM3U"):
                    return vurl
            return ""
        return url

    def playerContent(self, flag, id, vipFlags):
        raw_url = (id or "").strip()
        if not raw_url:
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        if raw_url.startswith("//"):
            raw_url = "https:" + raw_url
        if self.isVideoFormat(raw_url):
            return {"parse": 0, "playUrl": "", "url": raw_url, "header": self._play_headers()}
        if raw_url.startswith("http://") or raw_url.startswith("https://"):
            try:
                resolved = self._resolve_stream(raw_url)
            except Exception:
                resolved = ""
            if resolved:
                return {"parse": 0, "playUrl": "", "url": resolved,
                        "header": self._play_headers()}
        fallback = raw_url
        if raw_url.startswith("http") and "/player/" in raw_url:
            fallback = "%s?url=%s" % (self.parse_host, urllib.parse.quote(raw_url, safe=""))
        return {"parse": 1, "playUrl": fallback, "url": raw_url, "header": self.headers}

    # ==================== 搜索 ====================
    def searchContent(self, key, quick, pg="1"):
        result = {"list": [], "page": int(pg), "pagecount": 1, "limit": 20, "total": 0}
        url = "%s/api.php/provide/vod/?ac=detail&wd=%s&pg=%s" % (
            self.host, urllib.parse.quote(key), pg)
        txt = self._http_get(url, timeout=20)
        if not txt:
            return result
        try:
            data = json.loads(txt)
            result["page"] = int(data.get("page", pg) or pg)
            result["pagecount"] = int(data.get("pagecount", 1) or 1)
            result["limit"] = int(data.get("limit", 20) or 20)
            result["total"] = int(data.get("total", 0) or 0)
            vod_list = []
            for it in data.get("list", []) or []:
                vod_list.append({
                    "vod_id": str(it.get("vod_id", "")),
                    "vod_name": self._clean_vod_name(it.get("vod_name", "")),
                    "vod_pic": it.get("vod_pic", ""),
                    "vod_remarks": self._clean_remarks(it.get("vod_remarks", "")),
                    "vod_year": it.get("vod_year", "")
                })
            result["list"] = vod_list
        except Exception:
            pass
        return result

    def isVideoFormat(self, url):
        if not url:
            return False
        clean = url.split("?")[0].lower()
        return any(clean.endswith(ext) for ext in [".m3u8", ".mp4", ".ts", ".flv", ".mkv"])


if __name__ == "__main__":
    spider = Spider()
    spider.init("")
    print("=== 1. 标签与筛选 ===")
    home = spider.homeContent(False)
    for c in home.get("class", []):
        print("  -", c["type_id"], c["type_name"], "| filters:",
              [f["key"] for f in home["filters"].get(c["type_id"], [])])
    print("  首页条数:", len(home.get("list", [])))
    for it in home.get("list", [])[:5]:
        print("    ", it["vod_id"], "|", it["vod_name"][:24], "|", it.get("vod_remarks", ""))

    print("\n=== 2. 电影标签（两页） ===")
    for pg in (1, 2):
        page = spider.categoryContent("电影", pg, False, {"class": "", "year": ""})
        print("  第%s页 条数:%s pagecount:%s" % (pg, len(page.get("list", [])), page.get("pagecount")))
        for it in page.get("list", [])[:3]:
            print("    ", it["vod_id"], "|", it["vod_name"][:20], "|", it.get("vod_remarks", ""))

    print("\n=== 3. 详情 & 播放 ===")
    for vid in ("34590", "195089"):
        d = spider.detailContent([vid]).get("list", [])
        if not d:
            continue
        vod = d[0]
        ep = vod["vod_play_url"].split("#")[0].split("$")
        print("  ", vid, vod["vod_name"], "| 备注:", vod.get("vod_remarks", ""),
              "| 集数:", len(vod["vod_play_url"].split("#")))
        res = spider.playerContent(vod["vod_play_from"], ep[1], [])
        print("   parse:", res.get("parse"), "url:", (res.get("url") or "")[:90])