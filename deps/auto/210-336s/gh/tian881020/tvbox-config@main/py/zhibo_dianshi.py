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
    SNAPSHOT = "eNq1lNFKwlAcxl9Fdm3bzqZOvfUVohuRkDlwpCVuCSHeRJkSpVZauiIIQSgMUwNTVy+zs823aHNKFPTHm3MzOOc73/l953D2FSkxk1QUKuqLFyn1KCftyilnQOHuq90rU36fN7mfzErudNzSxuZVP7GSS37fb9fFC+jy5L8u6+Yd62//ulZyKeEsyMiK6mUtHKRW9rSq5qIMg1iBRkGWDrE04jgmIxckRhTVAkqn6Cx/GHb3d03r7WOx7Z0tZM3muF5ZazlZdKX1MC9lk/k9ZZlxmcWLvjGag9CcPX6yZjVCaB5C886p7eqUEDoAoQPGpG+2zrCmL9qnhAIEoQBBQ7+2j4eE0CEIHfp56ATQAoQW3Au/G+KyZkzPCQUIQwHCztmdfx9Xe4ToEYgesabPWG8SQiMWrBjW6jXMZpsUHO43ZFZqpkbquSOw4RBndT+NeceYXJojYpcPNh3izdZgcTsjBQe7DgXwoIFPvkjBwZ5DwcXjyPiok4KDdYMEXL43Jh3naz40No+QKH0DF73sGA=="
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
    NAME = "直播电视"
    HOST = "http://107.150.60.122/live/"
    CHANNELS = [
        ("央视", [("CCTV-1综合","cctv1hd"),("CCTV-2财经","cctv2hd"),("CCTV-3综艺","cctv3hd"),
                  ("CCTV-4中文国际","cctv4hd"),("CCTV-5体育","cctv5hd"),("CCTV-6电影","cctv6hd"),
                  ("CCTV-7国防军事","cctv7hd"),("CCTV-8电视剧","cctv8hd"),("CCTV-9纪录","cctv9hd"),
                  ("CCTV-10科教","cctv10hd"),("CCTV-11戏曲","cctv11hd"),("CCTV-12社会与法","cctv12hd"),
                  ("CCTV-13新闻","cctv13hd"),("CCTV-14少儿","cctv14hd"),("CCTV-15音乐","cctv15hd"),
                  ("CCTV-17农业农村","cctv17hd")]),
        ("卫视", [("湖南卫视","hnwshd"),("江苏卫视","jswshd"),("东方卫视","dfwshd"),("北京卫视","bjwshd"),
                  ("浙江卫视","zjwshd"),("四川卫视","scwshd"),("广东卫视","gdwshd"),("安徽卫视","ahwshd"),
                  ("山东卫视","sdwshd"),("湖北卫视","hbwshd"),("河南卫视","hawshd"),("江西卫视","jxwshd"),
                  ("辽宁卫视","lnwshd"),("黑龙江卫视","hljwshd"),("吉林卫视","jlwshd"),("甘肃卫视","gswshd"),
                  ("广西卫视","gxwshd"),("贵州卫视","gzwshd"),("重庆卫视","cqwshd"),("东南卫视","dnwshd")]),
        ("电影", [("CHC高清电影","chchd"),("CHC动作电影","chcdz"),("CHC家庭影院","chcjt"),
                  ("电影频道","dyjc"),("风云足球","fyyzq"),("风云音乐","fyyy"),("第一剧场","dyjct"),
                  ("怀旧剧场","hjjc"),("女性时尚","nxss"),("世界地理","sjdl")]),
    ]
    def _items(self, group):
        return [self._vod(self.HOST + slug + ".m3u8", name, "", "直播")
                for name, slug in dict(self.CHANNELS).get(group, [])]
    def _home_live(self):
        classes = [{"type_id": g, "type_name": "[直播]" + g} for g, _ in self.CHANNELS]
        return {"class": classes, "list": self._items("央视")}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        items = self._items(str(tid))
        if not items: return self._fail("无此频道分组")
        return {"page": 1, "pagecount": 1, "limit": len(items), "total": len(items), "list": items}
    def detailContent(self, ids):
        url = str((ids or [""])[0])
        name = url.rsplit("/", 1)[-1].replace(".m3u8", "")
        for g, chans in self.CHANNELS:
            for n, slug in chans:
                if slug + ".m3u8" in url: name = n
        return {"list": [{"vod_id": url, "vod_name": name, "vod_pic": "", "vod_remarks": "直播",
                          "vod_play_from": "直播线路", "vod_play_url": "直播$" + url}]}
    def searchContent(self, key, quick=False, pg="1"):
        hits = [v for g, _ in self.CHANNELS for v in self._items(g) if key in v["vod_name"]]
        if not hits: return self._fail("未找到频道「%s」" % key)
        return {"page": 1, "pagecount": 1, "limit": len(hits), "total": len(hits), "list": hits}
    def playerContent(self, flag, id, vipFlags=None):
        return {"parse": 0, "playUrl": "", "url": id, "header": {"User-Agent": UA}}
