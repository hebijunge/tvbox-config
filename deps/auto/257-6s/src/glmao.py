# -*- coding: utf-8 -*-
"""
咕噜冒泡 · TVBox / 影视壳 Python 站源（咕噜咕噜影院）
- 首页推荐 + 电影/剧集/综艺/动漫/短剧分类，分类带翻页
- 站内搜索、多线路详情、播放接口直接出 m3u8/mp4 直链
- 多 User-Agent 轮换；http 封面自动走站方图片代理，防挂图
- 广告/公告类条目与简介自动过滤，异常全部兜底
"""

import sys
import json
import re
import random
import urllib.parse

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

CLOUD = "https://af4ca36ceb842d97a.app.workbuddy.host"
SHARECODE = "47GIOZB6NU"

UAS = [
    "okhttp/4.12.0",
    "Mozilla/5.0 (Linux; Android 13; M2102J2SC) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Dalvik/2.1.0 (Linux; U; Android 12; SM-G9910 Build/SP1A.210812.016)",
]

CLASSES = [("1", "电影"), ("2", "剧集"), ("3", "综艺"), ("4", "动漫"), ("5", "短剧")]

NOISE_PAT = re.compile(r"跑马灯|公告|通知|维护|即将上线|测试|广告|推广|扫码|加群|TG频道|telegram|官网|请勿受骗")


class Spider(BaseSpider):

    def getName(self):
        return "咕噜冒泡"

    def init(self, extend=""):
        try:
            self._ua_index = random.randint(0, len(UAS) - 1)
            self._home_list = []
        except Exception:
            pass

    def destroy(self):
        try:
            self._home_list = []
        except Exception:
            pass

    # ---------- 请求基础 ----------

    def _ua(self):
        try:
            self._ua_index = (self._ua_index + 1) % len(UAS)
            return UAS[self._ua_index]
        except Exception:
            return UAS[0]

    def _api(self, path, params=None):
        # 统一带 sharecode 的 GET + JSON，容错返回 {}
        try:
            qs = {"sharecode": SHARECODE}
            if isinstance(params, dict):
                qs.update(dict([(k, v) for k, v in params.items() if v not in (None, "", [])]))
            url = CLOUD + "/api/" + path + "?" + urllib.parse.urlencode(qs)
            rsp = self.fetch(url, headers={"User-Agent": self._ua(), "Accept": "application/json, text/plain, */*"}, timeout=15)
            d = json.loads(rsp.text)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    # ---------- 数据规整 ----------

    def _is_noise(self, text):
        try:
            return bool(text) and bool(NOISE_PAT.search(str(text)))
        except Exception:
            return False

    def _fix_pic(self, pic):
        # http 图走站方代理（页面同款逻辑），避免混合内容挂图
        try:
            pic = str(pic or "").strip()
            if not pic:
                return ""
            if pic.startswith("http://"):
                return CLOUD + "/api/img?url=" + urllib.parse.quote(pic, safe="") + "&sharecode=" + SHARECODE
            return pic
        except Exception:
            return ""

    def _norm_vod(self, v):
        try:
            if not isinstance(v, dict):
                return None
            vid = v.get("vod_id")
            name = v.get("vod_name")
            if vid is None or not name or self._is_noise(name):
                return None
            remarks = v.get("vod_remarks", "")
            if self._is_noise(remarks):
                remarks = ""
            return {
                "vod_id": str(vid),
                "vod_name": str(name),
                "vod_pic": self._fix_pic(v.get("vod_pic", "")),
                "vod_remarks": str(remarks or ""),
            }
        except Exception:
            return None

    # ---------- 播放识别 ----------

    def isVideoFormat(self, url):
        try:
            u = str(url).split("#")[0].split("?")[0].lower()
            return any(u.endswith(e) for e in (".m3u8", ".mp4", ".flv", ".ts", ".mkv", ".aac", ".mp3"))
        except Exception:
            return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [200, "text/plain", ""]

    # ---------- 内容方法 ----------

    def homeContent(self, filter):
        try:
            classes = [{"type_id": tid, "type_name": name} for tid, name in CLASSES]
            return {"class": classes, "list": []}
        except Exception:
            return {"class": [{"type_id": tid, "type_name": name} for tid, name in CLASSES], "list": []}

    def homeVideoContent(self):
        try:
            if not self._home_list:
                d = self._api("home")
                items = []
                for it in d.get("videos", []) or []:
                    v = self._norm_vod(it)
                    if v:
                        items.append(v)
                self._home_list = items
            return {"list": self._home_list}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
            d = self._api("category", {"tid": str(tid), "pg": pg})
            items = []
            for it in d.get("list", []) or []:
                v = self._norm_vod(it)
                if v:
                    items.append(v)
            pagecount = int(d.get("pagecount", 1) or 1)
            total = int(d.get("total", 0) or 0)
            return {"list": items, "page": pg, "pagecount": pagecount or (pg + (1 if items else 0)), "total": total}
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "total": 0}

    def searchContent(self, key, quick, pg="1"):
        try:
            d = self._api("search", {"wd": key, "pg": int(pg or 1)})
            items = []
            for it in d.get("list", []) or []:
                v = self._norm_vod(it)
                if v:
                    items.append(v)
            return {"list": items}
        except Exception:
            return {"list": []}

    def detailContent(self, ids):
        try:
            vid = ids[0] if isinstance(ids, list) else str(ids)
            d = self._api("detail", {"id": vid})
            lst = d.get("list") or []
            if not lst:
                return {"list": []}
            v = lst[0]
            base = self._norm_vod(v) or {"vod_id": str(vid), "vod_name": "", "vod_pic": "", "vod_remarks": ""}
            for k in ("type_name", "vod_year", "vod_area", "vod_actor", "vod_director", "vod_content"):
                val = v.get(k)
                if val and not self._is_noise(val):
                    base[k] = val
            base["vod_play_from"] = str(v.get("vod_play_from", "") or "")
            base["vod_play_url"] = str(v.get("vod_play_url", "") or "")
            return {"list": [base]}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        # 播放接口直接返回直链和所需请求头，原样透传
        try:
            r = self._api("play", {"flag": str(flag or ""), "id": str(id or "")})
            url = str(r.get("url", "") or "")
            if url:
                result = {"parse": 0, "jx": 0, "url": url.split("#")[0], "header": ""}
                try:
                    hd = r.get("header")
                    if isinstance(hd, str) and hd.strip():
                        result["header"] = hd
                    elif isinstance(hd, dict):
                        result["header"] = json.dumps(hd, ensure_ascii=False)
                except Exception:
                    pass
                if r.get("danmaku"):
                    result["danmaku"] = str(r.get("danmaku"))
                return result
        except Exception:
            pass
        try:
            url = str(id or "").split("#")[0]
            if self.isVideoFormat(url):
                return {"parse": 0, "jx": 0, "url": url, "header": json.dumps({"User-Agent": self._ua()})}
        except Exception:
            pass
        return {"parse": 1, "jx": 1, "url": id, "header": ""}

# ---------- 壳适配层：base.spider 缺失或没有 fetch/post 时自带一份 ----------
try:
    import requests as _sp_rq
except Exception:
    _sp_rq = None
def _sp_need_rq():
    global _sp_rq
    if _sp_rq is None:
        import requests as _sp_r2
        _sp_rq = _sp_r2
    return _sp_rq
def _sp_fetch(self, url, headers=None, timeout=10, verify=True, **kw):
    return _sp_need_rq().get(url, headers=headers, timeout=timeout, verify=verify, **kw)
def _sp_post(self, url, data=None, headers=None, timeout=10, verify=True, **kw):
    return _sp_need_rq().post(url, data=data, headers=headers, timeout=timeout, verify=verify, **kw)
def _sp_get(self, url, headers=None, timeout=10, verify=True, **kw):
    return _sp_need_rq().get(url, headers=headers, timeout=timeout, verify=verify, **kw)
if not hasattr(Spider, 'fetch'):
    Spider.fetch = _sp_fetch
if not hasattr(Spider, 'post'):
    Spider.post = _sp_post
if not hasattr(Spider, 'get'):
    Spider.get = _sp_get

_SP_CACHE = {}
def _sp_setCache(self, key, val, ttl=3600):
    _SP_CACHE[key] = (val, time.time() + (ttl or 0))
def _sp_getCache(self, key):
    it = _SP_CACHE.get(key)
    if not it:
        return None
    if it[1] and time.time() > it[1]:
        _SP_CACHE.pop(key, None)
        return None
    return it[0]
if not hasattr(Spider, 'setCache'):
    Spider.setCache = _sp_setCache
if not hasattr(Spider, 'getCache'):
    Spider.getCache = _sp_getCache
