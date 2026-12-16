# -*- coding: utf-8 -*-
"""
极客影视 —— TVBox 蜘蛛（Python · 代理自适应 · 多线路自愈）
包装 MacCMS 资源站 API，多域名自动探测 + 失败降级 + 代理自适应。

【代理自适应】API 服务器在美国，国内必须走代理。本蜘蛛自动探测代理：
  1) App 通过 ext/extend 注入的代理（支持 URL / JSON / key=value 多种写法）
  2) 环境变量 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY（大小写均可）
  代理优先、直连兜底；若你用的是系统级 VPN/透明代理，流量在网络层已被接管，
  无需任何配置，本蜘蛛也不会绕开它。
  若要在 App 内单独指定代理，把地址填进该源的 ext 字段，例如：
    http://127.0.0.1:7890  或  {"proxy":"http://127.0.0.1:7890"}

【多线路】三个同站域名按序探测，成功线路缓存、失效自动切换。

【核心修复】搜索强制携带 ac=detail 参数：
  该 API 在裸 ?wd= 请求时不返回 vod_pic 封面字段（导致搜索结果灰图），
  ?ac=detail&wd= 才返回完整字段。本蜘蛛统一走 ac=detail，封面正常显示。
封面图床无防盗链，vod_pic 由 API 直接返回、原样透传（图床域名随 API 自动更新）。
仅依赖标准库（requests 可选）。
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    import requests as _requests
except Exception:
    _requests = None

# ================= 代理自适应网络层 =================
_EXT_PROXY = None        # ext/extend 注入的代理地址
_PROXY_MODE = "auto"     # auto=代理优先直连兜底 / direct=强制直连 / proxy=强制代理

def _norm_proxy(p):
    """把代理地址规范化成 {http:..., https:...}；无效返回 None。"""
    if not p:
        return None
    p = str(p).strip().strip('"\'')
    if not p or p.lower() in ("none", "null", "false", "0", "direct", ""):
        return None
    if "://" not in p:
        p = "http://" + p
    return {"http": p, "https": p}

def _detect_proxy():
    """按 ext 注入 > 环境变量 的顺序探测代理。"""
    pr = _norm_proxy(_EXT_PROXY)
    if pr:
        return pr
    for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy",
              "HTTP_PROXY", "http_proxy"):
        pr = _norm_proxy(os.environ.get(k))
        if pr:
            return pr
    return None

def _parse_ext_proxy(extend):
    """从 extend 里宽松解析代理：纯 URL / JSON / key=value / 分号分隔。"""
    if not extend:
        return None
    s = str(extend).strip()
    # JSON 形式
    if s.startswith("{"):
        try:
            obj = json.loads(s)
            for k in ("proxy", "PROXY", "http_proxy", "https_proxy"):
                if obj.get(k):
                    return str(obj[k])
        except Exception:
            pass
    # key=value 形式（可能混在其它参数里，用 ; & 分隔）
    for sep in (";", "&"):
        for seg in s.split(sep):
            seg = seg.strip()
            m = re.match(r"^(proxy|http_proxy|https_proxy)\s*=\s*(.+)$", seg, re.I)
            if m:
                return m.group(2).strip()
    # 整串就是一个代理 URL
    if re.match(r"^(https?|socks5h?|socks4)://", s, re.I):
        return s
    return None

# 多线路：三个同站域名，任一可用即可（挂代理后 Cloudflare 域名也能通）
API_HOSTS = [
    "https://jkunzy.com/api.php/provide/vod/",
    "https://www.jkunzy.com/api.php/provide/vod/",
    "https://jkunzyapi.com/api.php/provide/vod/",
]
_ACTIVE_HOST = None   # 当前探测成功并缓存的线路
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# 分类映射（探测自站点 ac=list 返回的 type_id/type_name；"home" 为最新上架，不带 t 参数）
CLASSES = [
    ("home", "最新上架"),
    ("1", "中文字幕"),
    ("2", "日本有码"),
    ("3", "日本无码"),
    ("4", "AV解说"),
    ("5", "cosplay"),
    ("27", "黑丝诱惑"),
    ("28", "SWAG"),
    ("29", "自拍偷拍"),
    ("30", "激情动漫"),
    ("31", "网红主播"),
    ("32", "探花系列"),
    ("33", "三级伦理"),
    ("34", "VR视角"),
    ("35", "国产传媒"),
    ("36", "素人搭讪"),
    ("37", "门事件"),
    ("38", "抖阴视频"),
]

# 播放线路名映射（vod_play_from 的 flag → 展示名）
FLAG_NAMES = {
    "jkm3u8": "JK高清",
    "jm3u8":  "极速线路",
    "mp4":    "直连MP4",
}


# ================= HTTP（代理自适应） =================

def _http_via_requests(url, headers, proxies, timeout):
    """用 requests 发请求；proxies=None 表示直连。成功返回 (text, status) 或 None。"""
    if _requests is None:
        return None
    try:
        s = _requests.Session()
        s.trust_env = bool(proxies)   # 有代理时允许读环境/会话代理，否则忽略
        kwargs = {"headers": headers, "timeout": timeout}
        if proxies:
            kwargs["proxies"] = proxies
        else:
            s.proxies.clear()
        r = s.get(url, **kwargs)
        if r.status_code == 200 and r.text:
            return r.text, r.status_code
    except Exception:
        pass
    return None

def _http_via_urllib(url, headers, proxies, timeout):
    """用 urllib 发请求；proxies=None 时禁用环境代理（纯直连）。"""
    try:
        ph = urllib.request.ProxyHandler(proxies) if proxies else urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(ph)
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "replace"), resp.status
    except urllib.error.HTTPError as e:
        try:
            return e.read().decode("utf-8", "replace"), e.code
        except Exception:
            return None
    except Exception:
        return None

def _http_get(url, timeout=20):
    """按代理优先、直连兜底发请求，返回 (text, status)；全失败返回 ("", 0)。
    每种网络方式都先试 requests、失败再试 urllib（该 API 对 requests 的 TLS 指纹敏感）。"""
    h = {"User-Agent": UA, "Accept": "application/json,text/html,*/*"}
    proxy = _detect_proxy()
    # 根据模式决定尝试顺序：auto=代理→直连；proxy=仅代理；direct=仅直连
    if _PROXY_MODE == "direct":
        attempts = [(None, "直连")]
    elif _PROXY_MODE == "proxy":
        attempts = [(proxy, "代理")] if proxy else [(None, "直连")]
    else:
        attempts = []
        if proxy:
            attempts.append((proxy, "代理"))
        attempts.append((None, "直连"))
    for pr, _ in attempts:
        for fn in (_http_via_requests, _http_via_urllib):
            res = fn(url, h, pr, timeout)
            if res and res[1] == 200 and res[0]:
                return res
    return "", 0


def _api(params):
    """多线路请求 API：优先用已缓存的可用线路，失败则按序探测其它线路。
    返回 dict；全部失败返回空 dict。"""
    global _ACTIVE_HOST
    qs = urllib.parse.urlencode(params, safe=":")
    # 已缓存线路排在最前，其余按配置顺序跟上
    hosts = ([_ACTIVE_HOST] if _ACTIVE_HOST else []) + [h for h in API_HOSTS if h != _ACTIVE_HOST]
    for base in hosts:
        text, status = _http_get("%s?%s" % (base, qs))
        if status == 200 and text:
            try:
                data = json.loads(text)
            except Exception:
                continue
            # 有效响应必须含 list 字段，避免把错误页当成功
            if isinstance(data, dict) and "list" in data:
                if base != _ACTIVE_HOST:
                    _ACTIVE_HOST = base
                return data
    return {}


# ================= 数据整理 =================

def _page_num(pg):
    try:
        return max(1, int(str(pg)))
    except Exception:
        return 1


def _cards(data):
    """API list -> TVBox 卡片；vod_pic 直连透传（无防盗链）。"""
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
            "vod_pic": str(it.get("vod_pic") or "").strip(),
            "vod_remarks": str(it.get("vod_remarks") or "").strip()[:60],
        })
    return items


def _list_result(items, page, data):
    pagecount = data.get("pagecount") or page
    try:
        pagecount = max(page, int(pagecount))
    except Exception:
        pagecount = page
    return {
        "page": page,
        "pagecount": pagecount,
        "limit": len(items),
        "total": data.get("total") if isinstance(data.get("total"), int) else len(items),
        "list": items,
    }


def _parse_play(play_from, play_url):
    """解析 vod_play_from / vod_play_url -> (线路名列表, 各线路选集串)。"""
    flags = [f.strip() for f in str(play_from or "").split("$$$") if f.strip()]
    groups = [g for g in str(play_url or "").split("$$$")]
    names, out = [], []
    for i, flag in enumerate(flags):
        eps = [e for e in (groups[i] if i < len(groups) else "").split("#") if "$" in e]
        if not eps:
            continue
        name = FLAG_NAMES.get(flag, flag or "线路%s" % (i + 1))
        names.append(name)
        out.append("#".join(e.strip() for e in eps if e.strip()))
    return names, out


# ================= 蜘蛛 =================

class Spider:

    def getName(self):
        return "极客影视"

    def getDependence(self):
        return []

    def init(self, extend=""):
        global _EXT_PROXY
        _EXT_PROXY = _parse_ext_proxy(extend)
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

    # ---- 接口 ----

    def homeContent(self, filter=False):
        return {"class": [{"type_id": tid, "type_name": name} for tid, name in CLASSES],
                "filters": {}}

    def homeVideoContent(self):
        data = _api({"ac": "detail", "pg": 1})
        return {"list": _cards(data)}

    def categoryContent(self, tid, pg="1", filter=True, extend=""):
        tid = str(tid or "home")
        page = _page_num(pg)
        params = {"ac": "detail", "pg": page}
        if tid != "home" and tid.isdigit():
            params["t"] = tid
        data = _api(params)
        items = _cards(data)
        if not items:
            return self._empty(page)
        return _list_result(items, page, data)

    def _empty(self, page):
        return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        if not key:
            return self._empty(1)
        page = _page_num(pg)
        # 关键修复：强制 ac=detail，确保 API 返回 vod_pic 封面字段
        data = _api({"ac": "detail", "wd": key, "pg": page})
        items = _cards(data)
        if not items:
            return self._empty(page)
        return _list_result(items, page, data)

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def detailContent(self, ids, flags=None):
        aid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or "").strip()
        if not aid.isdigit():
            return {"list": []}
        data = _api({"ac": "detail", "ids": aid})
        it = (data.get("list") or [{}])[0]
        if not isinstance(it, dict) or not it.get("vod_id"):
            return {"list": []}
        names, groups = _parse_play(it.get("vod_play_from"), it.get("vod_play_url"))
        vod = {
            "vod_id": aid,
            "vod_name": str(it.get("vod_name") or "").strip()[:240],
            "vod_pic": str(it.get("vod_pic") or "").strip(),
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
        # 本源封面无防盗链，无需本地代理；保留接口占位
        return [404, "text/plain", b"", None]


# ============ 模块级双入口（drpy site 模式 / 旧内核兼容） ============

_SINGLETON = None


def _get_singleton():
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = Spider()
    return _SINGLETON


def init(extend=""):
    return _get_singleton().init(extend)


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


if __name__ == "__main__":
    sp = Spider()
    print(json.dumps(sp.homeContent(), ensure_ascii=False)[:200])
    r = sp.searchContent("爱", pg="1")
    print("当前线路:", _ACTIVE_HOST or "无")
    print("代理:", _detect_proxy() or "无（直连/系统VPN）")
    print("搜索:", len(r["list"]), "条 | 首条封面:", r["list"][0]["vod_pic"][:60] if r["list"] else "无")
    if r["list"]:
        d = sp.detailContent([r["list"][0]["vod_id"]])
        vod = d["list"][0]
        print("详情:", vod["vod_name"][:30], "| 线路:", vod["vod_play_from"], "| 封面:", bool(vod["vod_pic"]))
        ep = vod["vod_play_url"].split("#")[0].split("$", 1)[1]
        p = sp.playerContent("", ep)
        print("播放:", p["parse"], p["url"][:70])
