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
    SNAPSHOT = "eNqtV1tPG0cU/iuIp0QK0t4veavah6YSSdUqVaM0iqKEB5SrkrRVlUZaA8bGBl9iY2xsYwIYzMVggwFf4x+TPTOzT/kLPWsDSVkWljbWaLXrOTvnm3O+883ZN4MPnzx49Wrw+sDdN4Ov/3oxcn/0ET4MPv7zOh0vk/L04LWB/v/PHjwdsWfuWoU9sxG7Z/kPSTB+ZPT22sDp10mqcvHrR0ZnvE5bUfDXmeHzgKFneiaGUAotPW2kb+pY5NnIdVFVNUXVXN+nnThJJ8zmUSzIau6sVXhdFURVVi5exlrOwEzAZRkEoyuCfvEq/cj2VrmHxk9GX73uJ/mP548+B2j49s83vr3PC5oicDxvr2pPHy8K7SZMZkkwfRQ+e+7F6EN76vjx5cjTBy8f2/wZtNIR2qqRVKCP+ww/Aq8qkiZwp/2YjSkIB9AV62bZ+2mS3R24ArEgJKtXhz4aIWs5ghuCiS4U9z4aYZrch07VrLespTSaXgzMrJch2zGbTVKJs7VlkvyArnBgvCC75IpWFDldUDBvp+FauyWr2obtPI6/wT/Dag2IbSHkRtsGmS2TuXUym8F7jNvVi/H1DWFlHocrGpnjFUl3ZKg7juy3gwTJGFSrsLIGuYqVC5zEiU4FoPLBU5xoJMyiu64IJEFC5smnIRDcsm+eRddZrGSNLZPcPot4cMYOdzDn7lTRRFlWREfojUmkY48UvTvcJlnYwBub9/X6JUgB7UWSr7j71wVJUxx7TayysXVmTLNuwIOL7QB5H7PyC+4UUxVdkRxeUNLmJ2gxhaz14CVoWOMR943IEqc6eMMOQiRfxCsUvbjYDiMaFq66elFQlWSec/KzgtKchHLMbKRweHFlVxUc1mB585zkiJyzFshEAUIlWFk/uslVvkqKRJkXeVkRHKJVn6G5RbMRhpVcrwBr65CPfmrPk3SBrjeshM/yJZCfMN1gO01oHkKljUqE+nhplv6Gv985TlC+v3Xn1tDw6K+uaHlFFzRZF51SXolDo3YFWk3wz9PMB3zowxj+xT4msruf2lND7rMXIyVLq3TiwF2+EBOvyQ5c1myXJgtsx/CgGMUuTeR+uH3T1YmuSaquOuoJCcVq+f7Vg5taniZW+5p8EniSj5D0LFuY+fxPKYTMYcHClzYQ2KGlRXcF1Thd40TNwSVmGCQVP49FNNOByATSmiZbtFC2VX1m1lNijjlzgvPO8I2f3EuLUzRR4R0qT4MHZnO3h/BdlQbreIXVYP+UYWuTMLV2GVbXkmZzi+yvu+uJJOuq7pSTmTkyt2ilu9AuWhnD7GQhtwzRQw8uZypsvEP2ZqEedCepitnhZM2hLEt+Fqqy/bCnMmDhwBAqN3Yt2INBdAV7039xZDJ7Tvnyks5pTgpbgQBLx1k0gAeDralrcSilv1JnIanYkwmC6GAlCY+RTGLgx5fPR3uX/8C1mze++8ada4qoYMnKDsdQGodEEMdXOi8USZQUWVWdEm6Y9Q1sDGFyD7bnPWhDBjvR6XOaFklQOM7ZMPoCbM1ndhYxe2TuAIwMmTJIbgprHIc13mGxDgQreO7DCgpvyC4zszNrtop0K0O3N61W+stKI9F3nsrM2kzD2txFZFPOCEsKQUB0AyFikdvDU5fgiWycrMua5CA4LRTtXjZYxWx46OhbLSufOWGZ2UrTrSyeI+fImqpLoq46S3v/kLb2+yzyUN3VDRaOkr1D9/1JOo9hdWoI5pMZ/nMlvutDfaKdOZLauXSjwCplkjnw3ihgUyjgB4XjUwz8ZSjP0VyBlQxracyD48gmVJJkseHuildUReMkB8/wywX76CGIFGhxAbJZiJdOGg/cdD8GdCr4P9qke2//AYVcEwQ="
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
import ast
class Spider(Spider):
    NAME = "聚合音乐"
    HDR163 = {"Referer": "https://music.163.com/"}
    CATS = [("kw:热歌", "酷我热歌"), ("kw:新歌", "酷我新歌"), ("kw:经典老歌", "酷我经典"),
            ("kw:抖音热歌", "酷我抖音"), ("ne:3778678", "网易云热歌榜"), ("ne:19723756", "网易云飙升榜"),
            ("ne:3779629", "网易云新歌榜")]
    def _kuwo(self, key, pg):
        url = ("http://search.kuwo.cn/r.s?all=%s&ft=music&itemset=web_2013&client=kt"
               "&pn=%d&rn=30&rformat=json&encoding=utf8" % (urllib.parse.quote(key), pg-1))
        code, text, _ = self._req(url, headers={"Referer": "http://www.kuwo.cn/"})
        d = ast.literal_eval(text)
        out = []
        for t in d.get("abslist") or []:
            rid = t.get("MUSICRID") or ""
            if not rid: continue
            name = _clean(str(t.get("SONGNAME") or "").replace("&nbsp;", " "))
            artist = _clean(str(t.get("ARTIST") or "").replace("&nbsp;", " "))
            out.append(self._vod("kw:" + rid, name, "", artist))
        return out
    def _netease_list(self, pid):
        j = self._get_json("https://music.163.com/api/playlist/detail?id=" + pid, self.HDR163)
        out = []
        for t in ((j.get("result") or {}).get("tracks") or [])[:30]:
            arts = "/".join(a.get("name", "") for a in t.get("artists") or [])
            out.append(self._vod("ne:%s" % t.get("id"), t.get("name"),
                                 (t.get("album") or {}).get("picUrl") or "", arts))
        return out
    def _netease_search(self, key, pg):
        code, text, _ = self._req("https://music.163.com/api/cloudsearch/pc", method="POST",
            data={"s": key, "type": 1, "offset": (pg-1)*15, "limit": 15}, headers=self.HDR163)
        j = json.loads(text); out = []
        for t in ((j.get("result") or {}).get("songs") or []):
            arts = "/".join(a.get("name", "") for a in t.get("ar") or [])
            out.append(self._vod("ne:%s" % t.get("id"), t.get("name"),
                                 (t.get("al") or {}).get("picUrl") or "", arts))
        return out
    def _home_live(self):
        classes = [{"type_id": t, "type_name": "[音乐]" + n} for t, n in self.CATS]
        return {"class": classes, "list": self._kuwo("热歌", 1)}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin(); pg = int(pg or 1); tid = str(tid)
        try:
            items = self._netease_list(tid[3:]) if tid.startswith("ne:") else self._kuwo(tid[3:], pg)
            if not items: return self._fail("分类无数据")
            return {"page": pg, "pagecount": 99, "limit": len(items), "total": 9999, "list": items}
        except Exception as e: return self._fail(str(e))
    def detailContent(self, ids):
        raw = str((ids or [""])[0])
        return {"list": [{"vod_id": raw, "vod_name": "歌曲", "vod_pic": "",
                          "vod_play_from": "聚合线路", "vod_play_url": "播放$" + raw}]}
    def searchContent(self, key, quick=False, pg="1"):
        self._begin(); pg = int(pg or 1); items, last = [], ""
        try: items += self._kuwo(key, pg)
        except Exception as e: last = str(e)
        if time.time() < self._deadline:
            try: items += self._netease_search(key, pg)
            except Exception as e: last = str(e)
        if not items: return self._fail(last or "未找到「%s」" % key)
        return {"page": pg, "pagecount": 99, "limit": len(items), "total": len(items), "list": items}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin(); raw = str(id)
        try:
            if raw.startswith("kw:"):
                url = ("https://antiserver.kuwo.cn/anti.s?type=convert_url3&rid=%s"
                       "&format=mp3&response=url" % raw[3:])
                j = self._get_json(url, {"Referer": "http://www.kuwo.cn/"})
                if j.get("url"):
                    return {"parse": 0, "playUrl": "", "url": j["url"], "header": {"User-Agent": UA}}
                return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:酷我无可用音源"}
            sid = raw[3:] if raw.startswith("ne:") else raw
            code, text, hdrs = self._req(
                "https://music.163.com/song/media/outer/url?id=%s.mp3" % sid,
                headers=self.HDR163, allow_redirects=False)
            loc = hdrs.get("Location") or hdrs.get("location") or ""
            if loc and "/404" not in loc:
                return {"parse": 0, "playUrl": "", "url": loc, "header": {"User-Agent": UA}}
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:该曲版权受限,换一首试试"}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:%s" % e}
