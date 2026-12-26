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
    SNAPSHOT = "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"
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
    NAME = "网易云音乐"
    HDR = {"Referer": "https://music.163.com/"}
    LISTS = [("3778678", "热歌榜"), ("19723756", "飙升榜"), ("3779629", "新歌榜"),
             ("2884035", "原创榜"), ("71385702", "说唱榜"), ("991319590", "电音榜"),
             ("2809513713", "欧美热歌"), ("2809577409", "日语榜"), ("745956260", "韩语榜"),
             ("1978921795", "国电榜")]
    def _tracks(self, pid):
        j = self._get_json("https://music.163.com/api/playlist/detail?id=" + pid, self.HDR)
        tr = ((j.get("result") or {}).get("tracks") or [])
        out = []
        for t in tr:
            arts = "/".join(a.get("name", "") for a in t.get("artists") or [])
            pic = ((t.get("album") or {}).get("picUrl") or "")
            out.append(self._vod(t.get("id"), t.get("name"), pic, arts))
        return out
    def _home_live(self):
        classes = [{"type_id": pid, "type_name": "[音乐]" + n} for pid, n in self.LISTS]
        return {"class": classes, "list": self._tracks(self.LISTS[0][0])[:30]}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin()
        try:
            items = self._tracks(str(tid))
            if not items: return self._fail("榜单无数据")
            pg = int(pg or 1); page = items[(pg-1)*30:pg*30] or items[:30]
            return {"page": pg, "pagecount": max(1, (len(items)+29)//30), "limit": len(page),
                    "total": len(items), "list": page}
        except Exception as e: return self._fail(str(e))
    def detailContent(self, ids):
        self._begin(); sid = str((ids or [""])[0])
        try:
            j = self._get_json("https://music.163.com/api/song/detail/?id=%s&ids=[%s]" % (sid, sid), self.HDR)
            songs = j.get("songs") or []
            if not songs: return self._fail("歌曲无数据")
            t = songs[0]
            arts = "/".join(a.get("name", "") for a in t.get("artists") or [])
            return {"list": [{"vod_id": sid, "vod_name": _clean(t.get("name")),
                "vod_pic": ((t.get("album") or {}).get("picUrl") or ""), "vod_actor": arts,
                "vod_content": _clean((t.get("album") or {}).get("name") or ""),
                "vod_play_from": "网易云", "vod_play_url": "播放$" + sid}]}
        except Exception as e: return self._fail(str(e))
    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            songs = []
            for _try in range(2):
                code, text, _ = self._req("https://music.163.com/api/cloudsearch/pc", method="POST",
                    data={"s": key, "type": 1, "offset": (int(pg or 1)-1)*30, "limit": 30}, headers=self.HDR)
                j = json.loads(text); songs = ((j.get("result") or {}).get("songs") or [])
                if songs: break
            items = []
            for t in songs:
                arts = "/".join(a.get("name", "") for a in t.get("ar") or [])
                items.append(self._vod(t.get("id"), t.get("name"), (t.get("al") or {}).get("picUrl") or "", arts))
            if not items: return self._fail("未找到「%s」" % key)
            return {"page": int(pg or 1), "pagecount": 99, "limit": len(items),
                    "total": int((j.get("result") or {}).get("songCount") or len(items)), "list": items}
        except Exception as e: return self._fail(str(e))
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        try:
            code, text, hdrs = self._req(
                "https://music.163.com/song/media/outer/url?id=%s.mp3" % id,
                headers=self.HDR, allow_redirects=False)
            loc = hdrs.get("Location") or hdrs.get("location") or ""
            if loc and "/404" not in loc:
                return {"parse": 0, "playUrl": "", "url": loc, "header": {"User-Agent": UA}}
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:该曲版权受限,换一首试试"}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:%s" % e}
