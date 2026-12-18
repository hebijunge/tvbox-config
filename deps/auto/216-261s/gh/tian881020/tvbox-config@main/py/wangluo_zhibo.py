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
    SNAPSHOT = "eNqlWVtTG0ca/SsUzxHu+yWPycPmIVk/p1Kp1Ex3z1q72LjAyZYrmy2wws3C5mLMVRgHA8Ym3GyMQQarKn8l6hnpyX9hv0EiTpBHWwaqC8TYLc3p833nO2f4sdN0B319nZ92fPNj563bN913eQu/dIb57vynqPOTjsbFG8F1l17+Jlncj6e2vv0s2ZxPClv12Y3Onz7paN1J2u88mYwPDz+8k7bdGY8WM3eKtjv9vYdxqfzhnbj9zo296tHEh3fy9jinX/nx3ZadxrQ52fRs5h58/nnG6dqe729/32Z7PDNb3zs+2/wt/LfufN+tBr0/9Ni/cCQFJQqfvlf6T2dv9Xv/RLU85e9uJHeO/PTe7/2TfnCjXl6vr5R8/3G8NQYknO25mTfplmu3bt3s+/TKlTzqumb7usMu03P9Shj1XenO/+CufN/ner8zPT+43ivWce5YYBihjmjiQsFCa5UyWkYodDrUIkAYq65/3vzH2Wf0uutB77/SEu1Myut+eyEXl5bihW0/OOqP9nP1lQ1Yfuhxx2+vO5ikiMhquUn0OcRYSi6x5pKex5y8mY9HJmt39+pTe8nCz8n0a3iP6uG96vFC9XjVVwoXBcwUVhZJbCiGLx5qRxnX1CohsaPcOUuoiqIoA/AXt3O1pf3a0kEuLi7GI3PJ2qPq4Zt4bOAULBFIskywWhFJtJS4Bez0q2TzkV97WX0zVB+c8uXZC9OpBHMBsU5pFXEXII4NCWSAAi2EjFyIw9BRjTLQxUsF3/8W2KwP38/5nYNkYbi29/yMSiQwzUYnMSFcCsnOo/usO19fn/HbB7+9rs0vxMVlP3DgC+ONYvb3By+K1ahAEKqFDRRgVjaiVEtOFJPWBQauaBSJgAQZWP/WG1hXPeyHkk3KT3P+wUBtv9lhDbRYqszCJZQTAZ93HmutMlGbWKvt7EPxQrX69Tt+9WntzhpIwEfBvOH+/V1vT8/1JlTKkA4lhlYkGgdUhDTC0hIrBPQOnIK2AUPEiAyofmImLr3yP1fgRa568sxPLPrtx01aKZOY4UygEsFBoBZSGwpUPZ6DQwOgSeHpJXoScWkjlVZtpLlxhlEZaRAfLp2gBqglkQ2xsBnwGlUVDxQBRK7BYK4hmCk+lAWNM46EagH2FpRmsjb6ooN2IWjtpFx5dzyQnMzGMzt+eMePPItfPoQrH4VVBgELJQuZJBH8oCwyAmEHlzWyOCIkBJicZfFX6x/w24/ioQ1/fyEVw18nYaXYCEeKtxEcrAmGOhUtggOqBQILk2Ok0vGfjgaNjZO7KIcwLaxwNNJSMCS5CBkoUWgBWRRiHmCHdRgJzTIHyUp9fSgHOu8XV5ocJpOlZo0SKgnOJBIjDU0vW6iMX+/51VJ8+Cxenq7PP68e71+mBy1wxYNACUMjqyxnVhkC+JSEoUFhoGhoSBzJLGn9pZCux/1f9VzvMdfyDVgIdKTNcJRwlCCqLSqz83P1aP3C3SaBCYNJiJ1whAaRMDawBG5GCGq1RAG2IWJh180bHwJSPdqt3fklWduASoTCjEsbfqxBEowAjLPRCKaIILxl+vndSRh9vjLoJwrxeulWz0184fFHNKM2iGwAJAVhpKOAEGmAImFCJTQUpdQC2+zh7lf3fGWoOeKT4qxfOzirQaQkpZk6SZgG/K1UVV5XT8b9+Ji/N1Atj8EUrD0ZrN29c6lK5NoJFgiruYWJS41wzASMc4MsYhxH2MAvOKvVvuqFm0oePW+AAnumsgVEEIwZQS2W1K+d+Ilf/dvZuDQK3RoXXtbvPKkePq+Why7KHaXcCEUYYALD4kBDHIEGA9oECR2DaS4sBjL/nzGLH4748nSu/uLQbwym64w+TJTOrk4uJAwE0oI0nj6oPR2CN/FDi5/APK+ePPQjB9WTUlJ5Uytv+ruL8PoybEYGEUQiGhhOo9R9pprJkCUMaAT/QrlwkrqsmvWrz+rzgzClMCIpTqwEp9lSqTWVjArZOhJKy02T/eZ+6lygrVdn6ksrl4KmiINZDhoHow6HHJwL9GNklGaIauwi6MaA0sxwMX/iV7dg5b6+fQpNgNvLnnYKWl0z3mpAa5XFeGktHn2C/fim316CddEiBcG0kBngABWMcA13byOiBNKMGSUCR9MqjpTLLtI0gm5NNAXG744nY5t+6sxiY651GwkFajV4XNlqOwsnwBl8h9gElhbsNsx20Od49qA+u39RsJJG8GkkiJzGVHIVKgTKQwJmNEEOnIcCZXWaZICtDwzXng7k4t39+HizPjzp9/Zy8YuXyYvR92gFyeSTIsQ00S3JEHgkDZtwmdLkFnytZYw7HOg0k2kIhIhHzijHmcPOgRZplqU2qf7BGhxJppeblrNaXvXjxQYucOmZLUgxQ5ywliqNS7+mVVp46U8epHUBELeeAYeXQknAmQQmCKUKrXKY4MCEgQA3rUWoOYb2FAaHNKsB18ehV65GUd7kg+5TaAwsnG4zL6jQYCRa48L2XDxzVNstJI+n30GEP3kcz+1U3/RXj0biuWVffvruePnCZaojijjEB2MhsTGI745r6xhIpyHISMssCizNohI+H6oy9+cnLGm2f5/qMeRlLNuYbMGRJqLF1zThjRbjUhnggQpBjwLFfmL2Y9Geo1VwMNRUYQpcgkXkyECmSJuTChohBsMMIgWkxKw4URyHBW4LpnX84pdTjFhBq7d5ciGoSh1iqxN9CMvv7qXQ5nagbqFoQd8+1gecA2hCGiAhLRaKhhEXmHIIiCE3VHBimUo9TqBVFsD0Nu7N1AsbuUZT5mrFvXhm+Ex2sKRtxwjTOv2IFj4bEBdX4qmtDnjVBV+XAckgLGHOCURdCknJSkNhLmIKUgSWHAwsBS8HvicD5NdXv7ya80ur/sFaUnwM6wweUlhktijhlHOqeesjqI14tujfFqEDkuFCUthKRvbSi1tj/smu3zmK7876o5e+fHgZyEQpcDnOwE+nqGORhGol2hqDGY+QCxliygY8U3VfxnP3U8H409OH949sMHhG3U53weSJlhL+/Foe4liuVoEOXU7T9elz248dm+eAhjBBAkyMxChKjatEzkFyJAoMXgCSHEL/SlCmDKB/uacmNKrbJEVoEMYRb9HdpLyTZqsnu385K7AI4NX92xFQo9r+Sgr6sg/jIMhiibgDX+RcBAk5VKkaiwghqigOtTOBtpkPHr9wQe+tpvj6t4N/lLIAV55ZygwpjVmLQUifuBWG4M064mIlvjcej0x21PsH0nMYv/Bzcs414VaR0GiIz4E0xoqIhzJt4cBCzFQUtIlnNeuXBoxfyVcKjbvI1UtD9eliE6ZWjGVzq6lioIOYf+DPAh98nvp7/2SHP+73Eyn1jaukCyWjI+AwLlPTAdgWbKUIuaOWg52HdAIHwGBFJvXDkUBwKFkUX73Rnb/hIGA/89ubuT8K8337aimwyHxYxwVtdRXr21DBMGv8zKv/XqpdGYiPFg4coEBRoJ1jTkbWhjwNLBZSCkRtR7PatT41CpjgbmD9PX8jb3pO8XCUbZVgyEBpkxYnj05DdLlWmQMRqlXmwUHUXr32d19cygaCPIQcbJIDtpDRDJKXwwzk1zkbRkQw5wB5VmqJH8361fHqUTHXgEVIQ2S//el/K9Y8ow=="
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
    NAME = "网络直播"
    CATS = [("bili:0", "B站热门"), ("bili:2", "B站网游"), ("bili:3", "B站手游"),
            ("bili:6", "B站单机"), ("bili:1", "B站娱乐"), ("bili:5", "B站电台"),
            ("cc:0", "网易CC热门"), ("douyu:0", "斗鱼热门")]
    def _bili(self, area, pg):
        url = ("https://api.live.bilibili.com/room/v1/Area/getRoomList?platform=web"
               "&parent_area_id=%s&cate_id=0&area_id=0&sort_type=online&page=%d&page_size=30" % (area, pg))
        j = self._get_json(url, {"Referer": "https://live.bilibili.com/"})
        out = []
        for r in j.get("data") or []:
            if _bad(r.get("title")): continue
            out.append(self._vod("bili:%s" % r.get("roomid"), r.get("title"),
                                 r.get("user_cover") or r.get("cover") or "",
                                 "%s · %s人" % (r.get("uname") or "", r.get("online") or 0)))
        return out
    def _cc(self, pg):
        url = "https://cc.163.com/api/category/live/?format=json&start=%d&size=30" % ((pg-1)*30)
        j = self._get_json(url, {"Referer": "https://cc.163.com/"})
        out = []
        for r in j.get("lives") or []:
            m3u8 = r.get("m3u8") or ""
            if not m3u8 or _bad(r.get("title")): continue
            out.append(self._vod("cc:%s" % urllib.parse.quote(m3u8, safe=""), r.get("title"),
                                 r.get("cover") or r.get("poster") or "",
                                 "%s · %s" % (r.get("nickname") or "", r.get("gamename") or "")))
        return out
    def _douyu(self, pg):
        j = self._get_json("https://www.douyu.com/japi/weblist/apinc/allpage/6/%d" % pg,
                           {"Referer": "https://www.douyu.com/"})
        out = []
        for r in ((j.get("data") or {}).get("rl") or []):
            if _bad(r.get("rn")): continue
            out.append(self._vod("douyu:%s" % r.get("rid"), r.get("rn"), r.get("rs1") or "",
                                 "%s · %s" % (r.get("nn") or "", r.get("c2name") or "")))
        return out
    def _home_live(self):
        classes = [{"type_id": t, "type_name": "[直播]" + n} for t, n in self.CATS]
        return {"class": classes, "list": self._bili("0", 1)}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin(); pg = int(pg or 1); tid = str(tid)
        try:
            if tid.startswith("cc:"): items = self._cc(pg)
            elif tid.startswith("douyu:"): items = self._douyu(pg)
            else: items = self._bili(tid.split(":")[-1] or "0", pg)
            if not items: return self._fail("该分类暂无直播间")
            return {"page": pg, "pagecount": 99, "limit": len(items), "total": 9999, "list": items}
        except Exception as e: return self._fail(str(e))
    def detailContent(self, ids):
        raw = str((ids or [""])[0])
        return {"list": [{"vod_id": raw, "vod_name": "直播间", "vod_pic": "", "vod_remarks": "直播",
                          "vod_play_from": "直播线路", "vod_play_url": "直播$" + raw}]}
    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            items = [v for v in self._bili("0", 1) + self._cc(1) if key in v["vod_name"]]
            if not items: return self._fail("热门直播间中未找到「%s」" % key)
            return {"page": 1, "pagecount": 1, "limit": len(items), "total": len(items), "list": items}
        except Exception as e: return self._fail(str(e))
    def playerContent(self, flag, id, vipFlags=None):
        self._begin(); raw = str(id)
        try:
            if raw.startswith("cc:"):
                return {"parse": 0, "playUrl": "", "url": urllib.parse.unquote(raw[3:]),
                        "header": {"User-Agent": UA, "Referer": "https://cc.163.com/"}}
            if raw.startswith("douyu:"):
                return {"parse": 0, "playUrl": "", "url": "",
                        "msg": "加载失败:斗鱼需签名验证,请看B站/CC线路"}
            room = raw.split(":")[-1]
            url = ("https://api.live.bilibili.com/xlive/web-room/v2/index/getRoomPlayInfo"
                   "?room_id=%s&protocol=0,1&format=0,1,2&codec=0,1&qn=10000&platform=web&ptype=8" % room)
            j = self._get_json(url, {"Referer": "https://live.bilibili.com/" + room})
            streams = (((j.get("data") or {}).get("playurl_info") or {}).get("playurl") or {}).get("stream") or []
            for st in streams:
                for fmt in st.get("format") or []:
                    for codec in fmt.get("codec") or []:
                        base = codec.get("base_url") or ""
                        for ui in codec.get("url_info") or []:
                            if base and ui.get("host"):
                                return {"parse": 0, "playUrl": "",
                                        "url": ui["host"] + base + (ui.get("extra") or ""),
                                        "header": {"User-Agent": UA, "Referer": "https://live.bilibili.com/"}}
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:主播未开播或无播放流"}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "", "msg": "加载失败:%s" % e}
