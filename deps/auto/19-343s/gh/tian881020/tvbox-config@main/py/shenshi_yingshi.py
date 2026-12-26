# -*- coding: utf-8 -*-
import base64, json, re, threading, time, zlib
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        try:
            from base import Spider as _Base
        except Exception:
            class _Base(object):
                def init(self, extend=""): pass
                def getName(self): return ""
                def isVideoFormat(self, url): return False
                def manualVideoCheck(self): return False
                def destroy(self): pass
try:
    import requests as _rq
except Exception:
    _rq = None
import urllib.request, urllib.parse, ssl
UA = "Mozilla/5.0 (Linux; Android 14; 23113RKC6C Build/UKQ1.230804.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36"
_BANNED = ("未成年","偷拍","乱伦","幼女","萝莉","小学生","初中生","高中生")
def _clean(t):
    t = re.sub(r"<[^>]+>", "", str(t or ""))
    t = re.sub(r"(QQ群|微信|电报|TG|群号)[:：]?\s*[A-Za-z0-9_-]*", "", t)
    return t.strip(" -_|")
def _bad(t):
    return any(b in str(t or "") for b in _BANNED)
class Spider(_Base):
    SNAPSHOT = "eNqlV9tuE1cU/ZUoz5Sc+4W3Plb9BISqc6VpSYlIWokipKRpggPIJCJyLiSlDQQHmgApRWDngtRv8ZlxnviFbhN4IOOJkUYa2R7PrDlr77P22ntuDLsrZmJi+MLQxRvDk9fHw3ejHk6GxfC5oZPzn8xY6P1zMR3udZtzl9Lt7c7hej5/a/jmuaHPMLIc01hP881+GFWKyWt72cxsP4wuxzQXU2u/HwajUlA2vZBNNfqCcHlE880SdpiUr1Rb6bTn+4Jo+UqPm8erc7BeEcTKV9pp5kf1viBeCjp++LQvolwL2fJWPwThA6LJ9w+68+0irnxn04PDTrsJ2ssO/i7gKDqLYS+s/jhRvlXs23zpNfwevnkJbrkyOjF5UiK/XPUfwfnqUWo/ucAJxx9E3Lvy6SnZ7uN86WH3yXSq7+drv2OEOm+fpfWXWaM1lO/sdNp30+6jT6DxUdfDfD85OT5xYWRkdOzyeet/vQ7f+Ly7Ojby8/iVq8aPwK0jBBGBCVZf4RFidXAKeS4js8ZYibRxAWMVsJQUifM/jF/+tMK1MGau/TjxgdmDf7PGy4/PkScZ6ROTYsWY3j7N1hoQTXq+mf1Z++9Nmp3JXi7lL25VC8RRF6yylnlkuBM+Shdx4IEZC5EhViUQzDQ9HUf6406+9AZ02Hm7n+rb1cijIFUI3nklFDbcO6UDjlZHzwm1GFcjr2SB/PZep7XQu6E2B58VM++NYcZgrYWSlFhCKDJEK68JjTToM8lTBHdLws6QUJF9rZ1Pv6hGWggegaiNHDnZo+xR1MJwqRyRwdozSUPtIXb8YK6MNKJKnCb99Ted9tz7g7ugmHR3H8q6Gv8IAlcKB6kN5VCwjrkQrdXEOwYbHiophqPT7HtX7q1kq+30eC1bqcidOBmM0YZbD3tgPJaaROo95ZRi/2WlKkoFQ7k+zb47NZ1tvAPPOV7/5/jZdrrXSAuL1WKAauU2gnCYUFYxRpRjQmItHZOSWTxIP5iU6wcqtmA3x8utfGMqrz+tWKtKeBpCDAohTLhFjhvCpQTRM0MRriibgm4wzn9r5TO7aeF1ai9XLFnsggdDwcHQgGyIGnlFPCUYyaBlHMSdY0JgpCjNeUE2aetVp93OaovZ+hSUbTX2IMwIDhO8RFxEJymXTEfucAwMmi+tknlJcYH74mH33ULaOoSjsmoi1U4jEwTxMCQoH42yjHlCdQwoOjMw80hihsozX2APMKjZtL3Src1Wo66dgk1HKlLJqTPYWgqDgUUEgX0qQ6vNN9DzCok/ep6erKbZV/mr/Yo2GbDiUgstiRUBC0e1pMKA5YcIIfCBLUqf0aKIKHpM1niRz7e69b00eyerb2Z/1eAB7w/WstfTMPn2RrbN+/nmYlUHgmIlCEuLYCoDp8S9evYqMILAlcLAqHh5VETRwrDQq2AYL4/qx4+qtlyJlCWCec65orA7JHqLpOOQTGEMGSglJBBGpRvCWcE9s/WNTmsjW11Ls7vVuHvQPqFGOUSixoFwyhFXBnGOkYFRYmDWVXnWKVVUF19dtnrHzO30bqZip0WMg0SCIV6GaGBexNDEnGTIEhsGpL3XaekZnVacvGN+xnxnE2ZjwOT799O9NxXJQ/FqqxWMaVxLY62JGnQUnUdKci4H2w9CRJVrhheNf26n8kuhhYxLo0WE/BAqIpHgm8o7TqJT3NIvVMulm/8DSy6tHA=="
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self._cache = {}; self._deadline = 0
    def init(self, extend=""):
        self.extend = extend or ""
    def getName(self): return self.NAME
    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mp3|m4a)(\?|$)", str(url or ""), re.I))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def localProxy(self, param): return [404, "text/plain", b""]
    # ---- http: single 5s, total 12s, requests first, urllib fallback ----
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 5
        return max(1.0, min(5.0, left))
    def _req(self, url, method="GET", data=None, json_body=None, headers=None, allow_redirects=True):
        h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if headers: h.update(headers)
        if _rq is not None:
            r = _rq.request(method, url, data=data, json=json_body, headers=h,
                            timeout=self._timeout(), verify=False, allow_redirects=allow_redirects)
            return r.status_code, r.text, dict(r.headers)
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode(); h["Content-Type"] = "application/json"
        elif data is not None:
            body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else str(data).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        ctx = ssl._create_unverified_context()
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
        if not allow_redirects:
            class _NoRedir(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, *a, **k): return None
            opener = urllib.request.build_opener(_NoRedir, urllib.request.HTTPSHandler(context=ctx))
        try:
            with opener.open(req, timeout=self._timeout()) as resp:
                return resp.status, resp.read().decode("utf-8", "ignore"), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "ignore"), dict(e.headers or {})
    def _get_json(self, url, headers=None):
        code, text, _ = self._req(url, headers=headers)
        if code >= 400: raise RuntimeError("HTTP %s" % code)
        return json.loads(text)
    def _post_json(self, url, body, headers=None):
        code, text, _ = self._req(url, method="POST", json_body=body, headers=headers)
        if code >= 400: raise RuntimeError("HTTP %s" % code)
        return json.loads(text)
    def _begin(self): self._deadline = time.time() + 12
    def _fail(self, reason):
        return {"page": 1, "pagecount": 1, "limit": 1, "total": 1, "list": [
            {"vod_id": "__fail__", "vod_name": "加载失败:%s" % _clean(reason)[:60],
             "vod_pic": "", "vod_remarks": "请稍后重试"}]}
    def _vod(self, vid, name, pic="", remarks=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": pic or "",
                "vod_remarks": _clean(remarks)}
    # ---- home: snapshot instant + background refresh ----
    def homeContent(self, filter=False):
        self._begin()
        hit = self._cache.get("home")
        if hit: return hit
        snap = None
        if self.SNAPSHOT and not self.SNAPSHOT.startswith("__"):
            try: snap = json.loads(zlib.decompress(base64.b64decode(self.SNAPSHOT)).decode())
            except Exception: snap = None
        def refresh():
            try:
                self._deadline = time.time() + 12
                data = self._home_live()
                if data and data.get("list"): self._cache["home"] = data
            except Exception: pass
        if snap:
            threading.Thread(target=refresh, daemon=True).start()
            return snap
        try:
            data = self._home_live()
            if data and (data.get("list") or data.get("class")):
                self._cache["home"] = data; return data
            return self._fail("首页无数据")
        except Exception as e:
            return self._fail(str(e) or type(e).__name__)
    def homeVideoContent(self):
        h = self.homeContent(False)
        return {"list": h.get("list", [])}
class Spider(Spider):
    NAME = "绅士影视"
    SITES = [("百度", "https://api.apibdzy.com/api.php/provide/vod/"),
             ("非凡", "https://api.ffzyapi.com/api.php/provide/vod/from/ffm3u8"),
             ("豪华", "https://hhzyapi.com/api.php/provide/vod/from/hhm3u8")]
    CATS = [("6", "动作片"), ("7", "喜剧片"), ("8", "爱情片"), ("9", "科幻片"),
            ("10", "恐怖片"), ("11", "剧情片"), ("12", "战争片"), ("13", "大陆剧"),
            ("14", "欧美剧"), ("15", "韩剧"), ("16", "日剧"), ("25", "大陆综艺"),
            ("29", "国产动漫"), ("30", "日韩动漫"), ("62", "4K电影")]
    def _api(self, site, params):
        base = dict(self.SITES)[site]
        qs = urllib.parse.urlencode(params)
        return self._get_json(base + "?" + qs)
    def _items(self, site, lst):
        out = []
        for v in lst or []:
            if _bad(v.get("vod_name")) or _bad(v.get("type_name")): continue
            if any(x in str(v.get("type_name") or "") for x in ("伦理", "福利")): continue
            out.append(self._vod("%s:%s" % (site, v.get("vod_id")), v.get("vod_name"),
                                 v.get("vod_pic"), v.get("vod_remarks") or v.get("type_name") or ""))
        return out
    def _home_live(self):
        classes = [{"type_id": t, "type_name": "[影视]" + n} for t, n in self.CATS]
        j = self._api("百度", {"ac": "detail", "pg": 1})
        return {"class": classes, "list": self._items("百度", j.get("list"))}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin(); pg = int(pg or 1); last = ""
        for site, _ in self.SITES:
            if time.time() > self._deadline: break
            try:
                j = self._api(site, {"ac": "detail", "t": tid, "pg": pg})
                items = self._items(site, j.get("list"))
                if items:
                    return {"page": pg, "pagecount": int(j.get("pagecount") or 1),
                            "limit": len(items), "total": int(j.get("total") or len(items)), "list": items}
            except Exception as e: last = str(e)
        return self._fail(last or "分类无数据")
    def detailContent(self, ids):
        self._begin(); raw = str((ids or [""])[0])
        site, _, vid = raw.partition(":")
        if site not in dict(self.SITES): site, vid = "百度", raw
        try:
            j = self._api(site, {"ac": "detail", "ids": vid})
            lst = j.get("list") or []
            if not lst: return self._fail("详情无数据")
            v = lst[0]
            url = v.get("vod_play_url") or ""
            # keep only direct m3u8 episodes
            lines = []
            for line in url.split("$$$"):
                eps = [e for e in line.split("#") if ".m3u8" in e]
                if eps: lines.append("#".join(eps))
            if not lines: return self._fail("暂无直链播放地址")
            return {"list": [{"vod_id": raw, "vod_name": _clean(v.get("vod_name")),
                "vod_pic": v.get("vod_pic") or "", "vod_year": str(v.get("vod_year") or ""),
                "vod_area": v.get("vod_area") or "", "vod_actor": v.get("vod_actor") or "",
                "vod_director": v.get("vod_director") or "",
                "vod_content": _clean(v.get("vod_content") or ""),
                "vod_play_from": site + "线路", "vod_play_url": "$$$".join(lines)}]}
        except Exception as e: return self._fail(str(e))
    def searchContent(self, key, quick=False, pg="1"):
        self._begin(); last = ""
        for site, _ in self.SITES:
            if time.time() > self._deadline: break
            try:
                j = self._api(site, {"ac": "detail", "wd": key, "pg": int(pg or 1)})
                items = self._items(site, j.get("list"))
                if items:
                    return {"page": int(pg or 1), "pagecount": int(j.get("pagecount") or 1),
                            "limit": len(items), "total": int(j.get("total") or len(items)), "list": items}
            except Exception as e: last = str(e)
        return self._fail(last or "未找到「%s」" % key)
    def playerContent(self, flag, id, vipFlags=None):
        return {"parse": 0, "playUrl": "", "url": id, "header": {"User-Agent": UA}}
