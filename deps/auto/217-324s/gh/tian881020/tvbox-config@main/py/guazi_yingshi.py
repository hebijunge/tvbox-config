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
    SNAPSHOT = "eNq1V1tPIkkU/iuGZ1e6qi90m8zT7vP+gYnZEGWVHVFX2V0nExPUFRAGkBFBBrC9cNMBR6Mzw039L6armn5afsKepjWzme5myCb9AumqOl+f75zvnFP9xjW76F1bc01PvHzjCr5e8f3in4MHV2B5jnFNThhLS96AT198Se6u+7XwjLrd1HJ1mqz3E3uujcmJby2RreXPvuCvi/51mr1SdyP2ANgWgF4+kOMttVOjm3s0lAUU9aZLojkrFHYUAdKpktSZepomqbdqNIwZLJDdmpqMWyFxtkgkVqe9DyR1qBZlpdNR7o5pMbTin31F9i+UVkjbrlvh8bZ4uh80VwFMPUYHF1bWgr03iRtyFVZaMbXzYGXpsY/IfpGk4ggjll5vQVQBAxywwhDtMRoNViLXMS2S1lonpJLtJ7/AL+wCoBWUNBKKfYJqX40BhZiRWCJgkXJN6eXUzCcdJX/fj12Pg4tG4UpD3EqFZj+SxMl3sUbIunhBosckkjKeLa3t5ay04vTo8whTe/2q1U36rjnC1F6qauUI6lD7cEiiYbVzQe4O7HgLI+UOOVb3tr+Xi0Vv0LcWHBHAEOhVV+3RZ5Otd9XnnYb0a/mwfekY25amWjVPWx9tTZ+2LU1po6beJ+3dNratTaENFBv2psa2tcPyOSnc2TtsbG/MwIFFP0R12P3/XJ57whAwywxzpi89G5NyQulG+qGd/mZGLcj8QM5UaOyU7ETV3ejzYeh8+tmFYHBlbdrt9gfmpwJrrLSyNDW7HHDPzi39MDvvh2XvvM/9+x/eRX/w9QuRmVzw+ecXgi+wgNzeuYB/ya3rApqRB7HYw0rMku+vqd9W5p/fsuoLeFdf6UPL5ZnijRB89R7xvCjyJvf3kkrvPfQ4WpQHci39GEoM5HJp+FdLQ/Zppg1t3DkiSEAeex60cAv67UdujOPgpIkW4+E4U1a0AoyZJt1KkGiof/L2sfT3P60U6YWgqB2jgniBl9gxuHBaIWyiwUoSy3xLQ+mkSbSkdMu6qvr5I6VdpY2zddI7hh3tPu8QFwGJCLHMWHmxJCNghDwmMg8nJPUFD+T3dbrVULNp6JT63aLbVO6KzjBhREbiGZ4VxmDCWxHhJWSMuv8SoadVsp8g7Vule/ZYrJPLON2pKe3MOmlmSNSpWoGIcqLEjUNFtKTCMyw2UbmpaKVTuKEN5MPrn340xoVxhySxgnN58SCRFQRBHNXBJLOsGJYz1QjN5tTj2348oZ63QU6k2IHG+xiK6yUDl1jSKintOHUoLQhjxHESxyN7JuIUY25aGPOmAlE3P5HTbWhXME0Gcjpm5NOhDGAYZhyPx6lx5LHQE/aYMqFtXpLy+UB+V3HQcygD0A6LWW4czyXL9oTNU3zviOQb9FBWzztQ0o5GHvxHEjTZcborb+k/b6pjpZvXQmGHQ89gXu9BMB7GEg2ynAwIS5KphJtV+GBU2vekVIbPB6W1TZpnw4uUgzrCemv3QBn839mgDznRVAMHEa251T/J6Tw6GeDxGOrB3ePp49Op0cAgRsLSOIoaMpnZ+BeLptr5"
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
    NAME = "瓜子影视"
    API = "https://haiwaiapi.1fc8ab0.com/Pc"
    HDR = {"Referer": "https://gz360.tv/home", "Origin": "https://gz360.tv"}
    def _modules(self):
        if "mods" in self._cache: return self._cache["mods"]
        j = self._post_json(self.API + "/Index/CategoryList", {}, self.HDR)
        mods = []
        for m in (j.get("data") or {}).get("list") or []:
            name = _clean(re.sub(r"[^\w\u4e00-\u9fff ]", "", m.get("type") or ""))
            if not name or _bad(name) or "18" in name or "大尺度" in name: continue
            items = [self._vod(v.get("vod_id"), v.get("c_name"), v.get("c_pic"),
                               v.get("vod_continu") or v.get("vod_douban_score") or "")
                     for v in (m.get("list") or []) if v.get("vod_id") and not _bad(v.get("c_name"))]
            if items: mods.append((name, items))
        if mods: self._cache["mods"] = mods
        return mods
    def _home_live(self):
        mods = self._modules()
        classes = [{"type_id": "mod%d" % i, "type_name": "[影视]" + n} for i, (n, _) in enumerate(mods)]
        classes += [{"type_id": "latest", "type_name": "[影视]最新上架"},
                    {"type_id": "area:大陆", "type_name": "[影视]大陆"},
                    {"type_id": "area:香港", "type_name": "[影视]香港"},
                    {"type_id": "area:欧美", "type_name": "[影视]欧美"},
                    {"type_id": "area:日本", "type_name": "[影视]日本"},
                    {"type_id": "area:韩国", "type_name": "[影视]韩国"}]
        lst = mods[0][1] if mods else []
        return {"class": classes, "list": lst}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin(); pg = int(pg or 1)
        try:
            if str(tid).startswith("mod"):
                mods = self._modules(); idx = int(str(tid)[3:])
                items = mods[idx][1] if idx < len(mods) else []
                return {"page": 1, "pagecount": 1, "limit": len(items), "total": len(items), "list": items}
            body = {"page": pg, "sort": "d_addtime"}
            if str(tid).startswith("area:"): body["area"] = str(tid)[5:]
            j = self._post_json(self.API + "/Search/GetConditionList", body, self.HDR)
            d = j.get("data") or {}; items = []
            for v in d.get("list") or []:
                if _bad(v.get("vod_name")): continue
                items.append(self._vod(v.get("vod_id"), v.get("vod_name"), v.get("vod_pic"),
                                       v.get("vod_title") or v.get("vod_year") or ""))
            if not items: return self._fail("分类无数据")
            total = int(d.get("total") or len(items))
            return {"page": pg, "pagecount": max(1, (total + 29) // 30), "limit": len(items),
                    "total": total, "list": items}
        except Exception as e: return self._fail(str(e))
    def detailContent(self, ids):
        self._begin(); vid = str((ids or [""])[0])
        try:
            info = (self._post_json(self.API + "/Resource/GetVodInfo", {"vod_id": vid}, self.HDR)
                    .get("data") or {}).get("vodInfo") or {}
            play = (self._post_json(self.API + "/Resource/GetOnePlayList",
                    {"vod_id": vid, "page": 1, "page_size": 100}, self.HDR).get("data") or {})
            eps = []
            for u in play.get("urls") or []:
                if u.get("url"): eps.append("%s$%s" % (_clean(u.get("name") or "播放"), u["url"]))
            if not eps: return self._fail("暂无播放地址")
            return {"list": [{"vod_id": vid, "vod_name": _clean(info.get("vod_name") or "未知"),
                "vod_pic": info.get("pic") or "", "vod_year": str(info.get("vod_year") or "")[:4],
                "vod_area": info.get("vod_area") or "", "vod_actor": info.get("vod_actor") or "",
                "vod_director": info.get("vod_director") or "",
                "vod_content": _clean(info.get("vod_content") or info.get("vod_blurb") or ""),
                "vod_play_from": "瓜子线路", "vod_play_url": "#".join(eps)}]}
        except Exception as e: return self._fail(str(e))
    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            hits, seen = [], set()
            for _, items in self._modules():
                for v in items:
                    if key in v["vod_name"] and v["vod_id"] not in seen:
                        seen.add(v["vod_id"]); hits.append(v)
            if not hits:
                j = self._post_json(self.API + "/Search/GetConditionList",
                                    {"page": 1, "sort": "d_addtime"}, self.HDR)
                for v in (j.get("data") or {}).get("list") or []:
                    if key in str(v.get("vod_name") or ""):
                        hits.append(self._vod(v.get("vod_id"), v.get("vod_name"), v.get("vod_pic")))
            if not hits: return self._fail("未找到「%s」(站内搜索接口无结果)" % key)
            return {"page": 1, "pagecount": 1, "limit": len(hits), "total": len(hits), "list": hits}
        except Exception as e: return self._fail(str(e))
    def playerContent(self, flag, id, vipFlags=None):
        return {"parse": 0, "playUrl": "", "url": id, "header": {"User-Agent": UA, "Referer": "https://gz360.tv/"}}
