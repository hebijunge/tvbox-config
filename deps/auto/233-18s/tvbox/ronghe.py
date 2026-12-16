# -*- coding: utf-8 -*-
"""
MacCMS 资源站通用蜘蛛（Python · 直连版）
把任意苹果CMS JSON API（.../api.php/provide/vod/）包装成 type 3 蜘蛛源。

【核心修复】搜索强制携带 ac=detail 参数：
  大量资源站在裸 ?wd= 请求时不返回 vod_pic 封面字段（TVBox 搜索结果灰图），
  ?ac=detail&wd= 才返回完整字段。本蜘蛛搜索依次尝试
  ac=detail -> ac=videolist -> 裸wd，取首个有结果的方案。

【用法】站点 ext 填 API 地址，例如：
  {"key":"xx","name":"xx","type":3,
   "api":"https://你的托管地址/maccms.py",
   "ext":"https://bhziyuan.com/api.php/provide/vod/"}

其他特性：
  - 所有网络请求强制直连（requests trust_env=False / urllib ProxyHandler({})），
    不经过任何网络代理；
  - requests 被 API 拒绝 TLS 握手时自动落到 urllib 兜底；
  - 分类表：内置常见站点映射，未知站点首次访问时动态探测（ac=list 逐 t 探测）并缓存；
  - 封面 vod_pic 直连透传，播放地址 parse:0 直连。
仅依赖标准库（requests 可选）。
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    from concurrent.futures import ThreadPoolExecutor as _Pool
except Exception:
    _Pool = None

try:
    import requests as _requests
except Exception:
    _requests = None

# ================= 强制直连网络层（不走任何代理） =================
def _build_direct_session():
    if _requests is None:
        return None
    s = _requests.Session()
    s.trust_env = False          # 忽略 HTTP_PROXY/HTTPS_PROXY/ALL_PROXY 等环境代理
    s.proxies.clear()            # 清空会话级代理
    return s

_DIRECT_SESSION = _build_direct_session()
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# ================= 已探测分类表（host -> {type_id: 名称}） =================
KNOWN_CATEGORIES = {
    "bhziyuan.com": {"20": "变态另类", "26": "强奸乱伦", "30": "日韩无码", "31": "日本AV", "33": "黑料吃瓜", "34": "传媒视频", "35": "国产精品", "36": "欧美电影", "37": "经典三级", "38": "AI换脸", "39": "AV解说", "40": "动漫电影", "41": "少女嫩模", "42": "短片精选", "53": "深夜视频", "54": "原创", "55": "国产综艺", "56": "人兽", "57": "二次元", "58": "同性恋", "59": "国产探花", "60": "制服诱惑"},
    "ckzy.me": {"20": "伦理片"},
    "api.douapi.cc": {"47": "国产视频", "48": "国产传媒", "49": "国产探花", "50": "极品学生", "51": "野战户外", "52": "网曝黑料", "53": "日本有码", "54": "主播大秀", "56": "校园春色", "57": "SM虐待", "59": "巨乳系列"},
    "souavzy.net": {"3": "欧美AV", "6": "传媒-麻豆传媒", "7": "传媒-精东影业", "8": "传媒-蜜桃传媒", "9": "传媒-果冻传媒", "10": "传媒-星空无限传媒", "11": "传媒-SA国际传媒", "12": "传媒-性视界传媒", "13": "国产-自拍", "14": "国产-偷拍", "15": "国产-探花", "16": "国产-主播", "20": "传媒-天美传媒", "25": "欧美-高清无码", "26": "欧美-高清有码", "29": "日本-中文字幕", "30": "日本-无码流出", "31": "日本-高清有码", "39": "传媒-皇家华人", "47": "欧美-中文字幕", "49": "刘玥", "50": "玩偶姐姐", "51": "动漫", "52": "台湾粉红兔", "57": "小众女同", "58": "TS人妖"},
    "19q.cc": {"1": "麻豆视频", "2": "91制片厂", "3": "天美传媒", "4": "蜜桃传媒", "5": "皇家华人", "6": "星空传媒", "7": "精东影业", "8": "海角社区", "9": "成人头条", "10": "乌鸦传媒", "20": "兔子先生", "21": "杏吧原创", "22": "玩偶姐姐", "23": "mini传媒", "24": "大象传媒", "25": "91视频", "26": "PsychoPorn", "27": "糖心Vlog", "29": "萝莉社", "30": "性视界"},
    "heiliaozyapi.com": {"1": "中文字幕", "2": "日本有码", "3": "日本无码", "4": "AV解说", "5": "cosplay", "27": "黑丝诱惑", "28": "SWAG", "29": "自拍偷拍", "30": "激情动漫", "31": "网红主播", "32": "探花系列", "33": "三级伦理", "34": "VR视角", "35": "国产传媒", "36": "素人搭讪", "37": "门事件", "38": "抖阴视频"},
    "api.heiapi.cc": {"48": "国产视频", "49": "国产自拍", "50": "国产偷拍", "51": "国产探花", "52": "国产主播", "53": "国产户外", "54": "黑料吃瓜", "56": "麻豆传媒", "57": "精东影业", "58": "蜜桃传媒", "59": "果冻传媒", "60": "天美传媒"},
    "jipinvip1.com": {"54": "日韩无码", "55": "国产精品", "57": "日韩精品", "58": "欧美精品", "59": "动漫精品", "60": "自拍偷拍"},
    "fqzy.me": {"3": "欧美精品", "6": "偷拍自拍", "7": "国产大制作", "8": "乱伦毁三观", "9": "主播女网红", "10": "黑料网曝", "13": "高清无码", "14": "中文字幕", "21": "淫乱学生妹", "22": "动漫精选", "24": "高清有码", "25": "日本素人", "27": "无码流出", "28": "FC2", "29": "会所技师", "30": "国产推荐", "31": "探花约炮", "32": "韩国直播", "33": "国产直播", "34": "淫妻绿帽", "35": "制服诱惑", "36": "重口猎奇", "37": "东京热", "38": "一本道", "39": "AI短剧"},
    "thzy1.me": {"6": "国产精品", "7": "华语AV", "9": "欧美", "10": "禁漫", "22": "学生", "23": "乱伦", "24": "探花", "25": "日本无码", "26": "日本有码", "27": "主播网红", "28": "日本素人", "29": "AI短剧"},
    "apilsbzy1.com": {"20": "精品推荐", "21": "国产精品", "22": "主播秀色", "23": "日本有码", "24": "日本无码", "25": "中文字幕", "26": "童颜巨乳", "27": "性感人妻", "28": "强奸乱伦", "29": "欧美情色", "31": "三级伦理", "32": "卡通动漫", "33": "丝袜OL", "35": "自拍偷拍", "36": "日本片商", "44": "剧情介绍", "56": "网曝系列", "57": "麻豆传媒", "60": "明星换脸"},
}

# 播放线路名映射（vod_play_from 的 flag → 展示名），未收录的 flag 原样展示
FLAG_NAMES = {
    "jkm3u8": "JK高清", "bfm3u8": "暴风高清", "ysm3u8": "云速高清",
    "sdm3u8": "闪电高清", "kbm3u8": "快播高清", "hnm3u8": "华为云高清",
    "xlm3u8": "新浪高清", "wjm3u8": "无边高清", "zuid": "最大线路",
    "mp4": "直连MP4", "m3u8": "直连M3U8",
}


# ================= HTTP（直连） =================

def _http_get(url, timeout=18):
    """直连请求，返回 (text, status)；requests 被拒时自动落 urllib 兜底。"""
    h = {"User-Agent": UA, "Accept": "application/json,text/html,*/*"}
    if _requests is not None:
        try:
            r = _DIRECT_SESSION.get(url, headers=h, timeout=timeout)
            if r.status_code == 200 and r.text:
                return r.text, r.status_code
        except Exception:
            pass
        # requests 失败/被拒 -> urllib 兜底
    try:
        req = urllib.request.Request(url, headers=h)
        with _DIRECT_OPENER.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "replace"), resp.status
    except urllib.error.HTTPError as e:
        try:
            return e.read().decode("utf-8", "replace"), e.code
        except Exception:
            return "", e.code
    except Exception:
        return "", 0


def _api(api, params, timeout=18):
    """请求 MacCMS API，返回 dict；失败返回空 dict。"""
    qs = urllib.parse.urlencode(params, safe=":")
    text, status = _http_get("%s?%s" % (api.rstrip("?&/ ") + "/", qs) if not api.endswith(".json") else api, timeout)
    if status != 200 or not text:
        return {}
    try:
        data = json.loads(text)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


# ================= 数据整理 =================

def _page_num(pg):
    try:
        return max(1, int(str(pg)))
    except Exception:
        return 1


# 失效图床 -> 可用图床 的域名替换（key=失效域名，value=可用域名）。
# 实测失效域名的图片路径在可用图床上原样存在，仅域名不同。
_PIC_HOST_REPLACE = {
    "www.jkuntupiaxxzz.com": "hltp.heiliaozyimg.com",   # 黑色影视 中文字幕/日本有码 封面
}


def _fix_pic(url):
    """把失效图床域名替换为可用图床，保留路径不变。"""
    url = str(url or "").strip()
    if not url:
        return ""
    try:
        parts = urllib.parse.urlsplit(url)
        new = _PIC_HOST_REPLACE.get(parts.netloc.lower())
        if new:
            return urllib.parse.urlunsplit((parts.scheme, new, parts.path, parts.query, parts.fragment))
    except Exception:
        pass
    return url


def _cards(data):
    items = []
    for it in data.get("list") or []:
        if not isinstance(it, dict):
            continue
        vid = str(it.get("vod_id") or "").strip()
        name = re.sub(r"\s+", " ", str(it.get("vod_name") or "")).strip()
        if not vid or not name:
            continue
        items.append({
            "vod_id": vid,
            "vod_name": name[:240],
            "vod_pic": _fix_pic(it.get("vod_pic")),
            "vod_remarks": str(it.get("vod_remarks") or "").strip()[:60],
        })
    return items


def _list_result(items, page, data):
    pagecount = data.get("pagecount") or page
    try:
        pagecount = max(page, int(pagecount))
    except Exception:
        pagecount = page
    total = data.get("total")
    return {"page": page, "pagecount": pagecount, "limit": len(items),
            "total": total if isinstance(total, int) else len(items), "list": items}


def _parse_play(play_from, play_url):
    flags = [f.strip() for f in str(play_from or "").split("$$$") if f.strip()]
    groups = [g for g in str(play_url or "").split("$$$")]
    names, out = [], []
    for i, flag in enumerate(flags):
        eps = [e.strip() for e in (groups[i] if i < len(groups) else "").split("#") if "$" in e]
        if not eps:
            continue
        names.append(FLAG_NAMES.get(flag, flag or "线路%s" % (i + 1)))
        out.append("#".join(e for e in eps if e))
    return names, out


# ================= 蜘蛛 =================

class Spider:

    def __init__(self):
        self._api = ""
        self._classes = None   # [(tid, name)]
        self._cats_probed = False

    # ---- 基础 ----

    def getName(self):
        return "MacCMS直连"

    def getDependence(self):
        return []

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext.startswith("http"):
            self._api = ext.rstrip("/")
            if not self._api.endswith(".json"):
                self._api += "/"
        return None

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        u = (url or "").split("?")[0].lower()
        return u.endswith((".m3u8", ".mp4", ".flv", ".ts"))

    def action(self, action):
        return {}

    def _base(self):
        return self._api

    def _host(self):
        try:
            return urllib.parse.urlsplit(self._api).netloc.lower()
        except Exception:
            return ""

    # ---- 分类（内置表 + 动态探测兜底） ----

    def _probe_categories(self):
        """对未知站点动态探测分类：ac=list 逐 t 探测 type_id/type_name。"""
        api = self._base()
        found = {}

        def probe(t):
            d = _api(api, {"ac": "list", "t": t, "pg": 1}, timeout=10)
            lst = d.get("list") or []
            if lst:
                tid = lst[0].get("type_id")
                name = str(lst[0].get("type_name") or "").strip()
                if tid is not None and name and name.lower() != "none":
                    return (str(int(tid)), name)
            return None

        tasks = list(range(1, 61))
        if _Pool is not None:
            try:
                with _Pool(10) as pool:
                    for r in pool.map(probe, tasks):
                        if r:
                            found[r[0]] = r[1]
            except Exception:
                found = {}
        if not found:  # 线程池不可用/全部失败 -> 串行兜底（只探前 40）
            for t in tasks[:40]:
                r = probe(t)
                if r:
                    found[r[0]] = r[1]
        return sorted(found.items(), key=lambda x: int(x[0]))

    def _get_classes(self):
        if self._classes is not None:
            return self._classes
        host = self._host()
        cats = dict(KNOWN_CATEGORIES.get(host, {}))
        if cats:
            # 已知站点：直接用内置分类表，不做动态探测
            # （探测一次要发几十个请求，会拖慢首页甚至超时导致浏览页无图）
            self._cats_probed = True
        else:
            # 未知站点：动态探测一次并缓存
            for tid, name in self._probe_categories():
                cats.setdefault(tid, name)
            self._cats_probed = True
        self._classes = [("home", "最新上架")] + sorted(cats.items(), key=lambda x: int(x[0]))
        return self._classes

    # ---- 接口 ----

    def homeContent(self, filter=False):
        return {"class": [{"type_id": tid, "type_name": name} for tid, name in self._get_classes()],
                "filters": {}}

    def homeVideoContent(self):
        return {"list": self._list("latest", 1)[0]}

    def _search_params_chain(self, key, page):
        """搜索参数方案链：ac=detail -> ac=videolist -> 裸wd（灰图修复核心）。"""
        return [{"ac": "detail", "wd": key, "pg": page},
                {"ac": "videolist", "wd": key, "pg": page},
                {"wd": key, "pg": page}]

    def _list(self, tid, page):
        """分类/首页数据。关键：遍历全部参数方案，优先采用带封面的结果，
        避免某方案有数据但无 vod_pic 时提前返回导致浏览页灰图。"""
        api = self._base()
        if tid in ("latest", "home"):
            chains = [{"ac": "detail", "pg": page},
                      {"ac": "videolist", "pg": page},
                      {"pg": page}]
        else:
            chains = [{"ac": "detail", "t": tid, "pg": page},
                      {"ac": "videolist", "t": tid, "pg": page},
                      {"t": tid, "pg": page}]
        fallback = ([], {"pagecount": page, "total": 0})   # 有数据但没图的兜底
        for params in chains:
            data = _api(api, params)
            items = _cards(data)
            if not items:
                continue
            if all(i["vod_pic"] for i in items[:5]):
                return (items, data)        # 首个带封面的方案直接采用
            if not fallback[0]:
                fallback = (items, data)    # 记住有数据没图的方案，留作兜底
        return fallback

    def categoryContent(self, tid, pg="1", filter=True, extend=""):
        tid = str(tid or "home")
        page = _page_num(pg)
        items, data = self._list(tid, page)
        if not items:
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        return _list_result(items, page, data)

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        if not key:
            return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": []}
        page = _page_num(pg)
        for params in self._search_params_chain(key, page):
            data = _api(self._base(), params)
            items = _cards(data)
            if items:
                return _list_result(items, page, data)
        return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def detailContent(self, ids, flags=None):
        aid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "").strip()
        if not aid.isdigit():
            return {"list": []}
        data = _api(self._base(), {"ac": "detail", "ids": aid})
        it = (data.get("list") or [{}])[0]
        if not isinstance(it, dict) or not it.get("vod_id"):
            # 兜底：部分站详情走 videolist
            data = _api(self._base(), {"ac": "videolist", "ids": aid})
            it = (data.get("list") or [{}])[0]
            if not isinstance(it, dict) or not it.get("vod_id"):
                return {"list": []}
        names, groups = _parse_play(it.get("vod_play_from"), it.get("vod_play_url"))
        vod = {
            "vod_id": aid,
            "vod_name": str(it.get("vod_name") or "").strip()[:240],
            "vod_pic": _fix_pic(it.get("vod_pic")),
            "vod_remarks": str(it.get("vod_remarks") or "").strip()[:60],
            "vod_year": str(it.get("vod_year") or "").strip()[:10],
            "vod_area": str(it.get("vod_area") or "").strip()[:20],
            "vod_actor": str(it.get("vod_actor") or "").strip()[:300],
            "vod_director": str(it.get("vod_director") or "").strip()[:100],
            "vod_content": re.sub(r"\s+", " ", str(it.get("vod_content") or it.get("vod_blurb") or "")).strip()[:2000],
            "vod_play_from": "$$$".join(names) if names else "",
            "vod_play_url": "$$$".join(groups) if groups else "",
        }
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0] if isinstance(ids, (list, tuple)) and ids else ids or "").strip()
        header = {"User-Agent": UA}
        # 直连播放：m3u8/mp4 直链，parse=0 不经解析代理
        return {"parse": 0, "url": url, "header": json.dumps(header)}

    def localProxy(self, param):
        # 本蜘蛛封面均为站点直链，无需本地代理；保留接口占位
        return [404, "text/plain", b"", None]


# ============ 模块级双入口（drpy site 模式 / 旧内核兼容） ============

_SINGLETON = None


def _get_singleton():
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = Spider()
    return _SINGLETON


def homeContent(filter=False):
    return _get_singleton().homeContent(filter)


def homeVideoContent():
    return _get_singleton().homeVideoContent()


def categoryContent(tid, pg="1", filter=True, extend=""):
    return _get_singleton().categoryContent(tid, pg, filter, extend)


def detailContent(ids, flags=None):
    return _get_singleton().detailContent(ids, flags)


def searchContent(key, quick=False, pg="1"):
    return _get_singleton().searchContent(key, quick, pg)


def searchContentPage(key, quick, pg):
    return _get_singleton().searchContentPage(key, quick, pg)


def playerContent(flag, ids, vipFlags=None):
    return _get_singleton().playerContent(flag, ids, vipFlags)


def localProxy(param):
    return _get_singleton().localProxy(param)
