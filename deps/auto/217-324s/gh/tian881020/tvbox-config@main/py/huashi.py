# -*- coding: utf-8 -*-
import base64, hashlib, html as _html, json, re, threading, time, urllib.parse, urllib.request, zlib
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object):
            def fetch(self, url, headers=None, timeout=5, **kw):
                raise RuntimeError("no base fetch")
            def post(self, url, data=None, headers=None, timeout=5, **kw):
                raise RuntimeError("no base post")
UA = "Mozilla/5.0 (Linux; Android 14; 23113RKC6C Build/UKQ1.230804.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6478.71 Mobile Safari/537.36"
BAD = ("未成年", "偷拍", "乱伦", "幼女", "萝莉")
def _clean(s):
    return _html.unescape(re.sub(r"<[^>]+>", "", str(s or ""))).strip()
def _bad(s):
    return any(w in str(s or "") for w in BAD)

class Spider(_Base):
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self._snap = None; self._refreshing = False; self._deadline = 0
    def init(self, extend=""):
        self.extend = extend or ""
    def getName(self): return self.NAME
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a)(\?|$)", str(url or ""), re.I))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def localProxy(self, params): return [404, "text/plain", "not found"]
    # ---- network: single 5s, total 12s, urllib fallback ----
    def _req(self, url, headers=None, data=None, method=None):
        if not self._deadline: self._deadline = time.time() + 12
        left = self._deadline - time.time()
        if left <= 0: raise TimeoutError("总超时12s")
        timeout = max(1, min(5, left))
        h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if headers: h.update(headers)
        body = None
        if data is not None:
            body = data if isinstance(data, (bytes, str)) else json.dumps(data)
            if isinstance(body, str): body = body.encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        try:
            if method == "POST" or body is not None:
                r = self.post(url, data=body, headers=h, timeout=timeout)
            else:
                r = self.fetch(url, headers=h, timeout=timeout)
            text = r.text if hasattr(r, "text") else str(r)
            try:
                if "\\u00" not in text: text = text.encode("latin-1").decode("utf-8")
            except Exception: pass
            code = getattr(r, "status_code", 200)
            if code and code >= 400: raise RuntimeError("HTTP %s" % code)
            return text
        except Exception as e1:
            if "timed out" in str(e1).lower() or "timeout" in type(e1).__name__.lower():
                raise RuntimeError("请求超时5s")
            try:
                req = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body else "GET"))
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return resp.read().decode("utf-8", "ignore")
            except Exception as e2:
                raise RuntimeError(str(e2)[:80] or str(e1)[:80])
    def _json(self, url, headers=None, data=None):
        return json.loads(self._req(url, headers=headers, data=data))
    def _fail(self, reason):
        return [{"vod_id": "fail", "vod_name": "加载失败:" + str(reason)[:60], "vod_pic": "", "vod_remarks": "点返回重试"}]
    def _item(self, vid, name, pic="", remarks=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": pic or "", "vod_remarks": _clean(remarks)}
    def _cards(self, text, href_pat, base):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="(' + href_pat + r')"[^>]*>(.*?)</a>', text, re.S):
            href, inner = m.group(1), m.group(2)
            if href in seen: continue
            seg = text[max(0, m.start()-200):m.end()+400]
            title = ""
            tm = re.search(r'title="([^"]{1,80})"', m.group(0)) or re.search(r'alt="([^"]{1,80})"', inner)
            if tm: title = tm.group(1)
            if not title:
                title = _clean(inner)
            title = re.sub(r"^(HD|正片|完结|更新至\d+集|全\d+集|\d+\.\d+分)\s*", "", _clean(title))
            if not title or len(title) < 1 or _bad(title): continue
            pic = ""
            pm = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+?\.(?:jpg|jpeg|png|webp)[^"]*)"', seg, re.I)
            if pm and "placeholder" not in pm.group(1) and "logo" not in pm.group(1): pic = _html.unescape(pm.group(1))
            rm = re.search(r'(?:pic-text|remarks|note)[^>]*>([^<]{1,20})<', seg)
            seen.add(href)
            items.append(self._item(urllib.parse.urljoin(base, href), title, pic, rm.group(1) if rm else ""))
        return items
    # ---- home: snapshot instant + background refresh ----
    def _classes(self):
        return [{"type_id": str(i), "type_name": n} for i, n in self.CLASSES]
    def _snapshot(self):
        if self._snap is None:
            try: self._snap = json.loads(zlib.decompress(base64.b64decode(self.SNAPSHOT)).decode("utf-8"))
            except Exception: self._snap = {"class": self._classes(), "list": []}
        return self._snap
    def _refresh(self):
        if self._refreshing: return
        self._refreshing = True
        def run():
            try:
                self._deadline = time.time() + 12
                data = self._home_data()
                if data.get("list"): self._snap = data
            except Exception: pass
            self._refreshing = False; self._deadline = 0
        threading.Thread(target=run, daemon=True).start()
    def homeContent(self, filter=False):
        snap = self._snapshot()
        if snap.get("list"):
            self._refresh()
            return {"class": snap.get("class") or self._classes(), "list": snap["list"]}
        self._deadline = time.time() + 12
        try:
            data = self._home_data()
            if data.get("list"): self._snap = data; return data
            return {"class": self._classes(), "list": self._fail("首页无数据")}
        except Exception as e:
            return {"class": self._classes(), "list": self._fail(e)}
        finally: self._deadline = 0
    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._deadline = time.time() + 12
        try:
            lst = self._category(str(tid), int(pg or 1))
            if not lst: lst = self._fail("分类无数据")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": int(pg or 1), "pagecount": 1, "limit": 1, "total": 1}
        finally: self._deadline = 0
    def detailContent(self, ids):
        self._deadline = time.time() + 12
        try:
            vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
            return {"list": [self._detail(vid)]}
        except Exception as e:
            return {"list": [{"vod_id": "fail", "vod_name": "加载失败:" + str(e)[:60], "vod_pic": "", "vod_play_from": "线路", "vod_play_url": "重试$fail"}]}
        finally: self._deadline = 0
    def searchContent(self, key, quick=False, pg="1"):
        self._deadline = time.time() + 12
        try:
            lst = self._search(str(key), int(pg or 1))
            if not lst: lst = self._fail("搜索无结果")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": 1, "pagecount": 1, "limit": 1, "total": 1}
        finally: self._deadline = 0
    def playerContent(self, flag, id, vipFlags=None):
        self._deadline = time.time() + 12
        try:
            url, headers = self._play(str(flag or ""), str(id))
            if not url: raise RuntimeError("未解析出播放地址")
            return {"parse": 0, "url": url, "header": headers or {"User-Agent": UA}}
        except Exception as e:
            return {"parse": 0, "url": "", "header": {"User-Agent": UA}, "error": "加载失败:" + str(e)[:60]}
        finally: self._deadline = 0

    NAME = "[影视]华视影院"
    HOST = "https://www.lwdys.com"
    M = "https://m.lwdys.com"
    KEY = 'cb808529bae6b6be45ecfab29a4889bc'
    CLASSES = [("1","[影视]电影"),("2","[影视]电视剧"),("3","[影视]综艺"),("4","[动漫]动漫"),("88","[短剧]短剧")]
    SNAPSHOT = "eJytlV9P2lAYxr8K6bWBntPzp/WrGLLwL5EMBrHoshgSSKaAgMzomHEwNmW6iUtmxjYpEL9MT1uu9hV2oONC2rNkq1enfdun+Z3nvO/TXSmRiem6tB7a2JUKL/KpJ+kkv5GAtBZy75/Fsql5ZYNNb52r/ah98p1fScW10AMB/JuAL6x25dEoYs144tQMjwD5CA4+WZNB1F08AlX1KuzeFw4TdRepGOUvZNJ6wbVgJ5dcOoBUFeK5fF5bqq32V6d8YLXrywf5dGJe3ywU8vp6JJKL62GFqGo8lt7czoUTuWxkO5/JxZKRbG4nnYpAGRIAAYlwrUIIVRHE4eepeH75va1UNrb1VF/Au9t5iITAKhLrN81xxSntOeUT+20PByOjLpkMAC+IyKx313at6oNHEFrFs29uTKNh3l2b9x9Y62cgOlld0CEiU0wUER32AUNI9Rzlt4+z7rlpGEGQANQWSBRghDUgQnKOu2yv5mcY1Va5TOOIVbvmuB/Mqj9cMtEIFrYYRD5MFBAP07hkjqrWy5ZV6rL+gF1WgnUZcOH4AMhACCc0jQLq6bLygHUM537KKj8eA41Qqmmq8DwB8MFSZM9sWu039vuhU2/an0c8bTgin5sQazXYXdcc1a3qabDmg66PiAJEhfMg9hF58+38kh032Whoji+C+eiiEQ0ioAiDxCfiqKYontM96bFGmzVvrY7xa3JmV/dZ64j1O4HMk+FyQng6kH82D2HPlLBW3xy9ml0csuYhm75+jFzBUMEKpCI6xWd+AUIeA/kWZqdD3nGs3/5/LMwbzk1ggjWiAk2YwJD/V4u/AbUc768="
    def _api(self, path, params_str):
        t = str(int(time.time() * 1000))
        raw = (params_str + "&key=" + self.KEY + "&t=" + t) if params_str else ("key=" + self.KEY + "&t=" + t)
        sign = hashlib.sha1(hashlib.md5(raw.encode()).hexdigest().encode()).hexdigest()
        d = self._json(self.HOST + path, headers={"Referer": self.M + "/", "t": t, "sign": sign})
        if d.get("code") != 200: raise RuntimeError(d.get("msg") or "接口异常")
        return d.get("data")
    def _vod(self, x):
        return self._item(x.get("vodId"), x.get("vodName"), x.get("vodPic"), x.get("vodSerial") or x.get("vodVersion") or "")
    def _home_data(self):
        data = self._api("/api/mw-movie/anonymous/home/hotSearch", "") or []
        return {"class": self._classes(), "list": [self._vod(x) for x in data if not _bad(x.get("vodName"))][:60]}
    def _category(self, tid, pg):
        path = "/vod/show/id/%s" % tid if pg <= 1 else "/vod/show/id/%s/page/%d" % (tid, pg)
        text = self._req(self.M + path, headers={"RSC": "1"})
        out, seen = [], set()
        for m in re.finditer(r'"vodId":(\d+),"nid":[^,]+,"typeId":\d+,"typeId1":\d+,"vodName":"([^"]+)"', text):
            if m.group(1) in seen or _bad(m.group(2)): continue
            seg = text[m.start():m.start()+900]
            pm = re.search(r'"vodPic":"(https?://[^"]+)"', seg)
            rm = re.search(r'"vod(?:Serial|Version)":"([^"]*)"', seg)
            seen.add(m.group(1)); out.append(self._item(m.group(1), m.group(2), pm.group(1) if pm else "", rm.group(1) if rm else ""))
        return out[:60]
    def _search(self, key, pg):
        data = self._api("/api/mw-movie/anonymous/video/searchByWord?keyword=" + urllib.parse.quote(key, safe=""), "keyword=" + key) or {}
        lst = (data.get("result") or {}).get("list") or []
        return [self._vod(x) for x in lst if not _bad(x.get("vodName"))]
    def _detail(self, vid):
        vid = re.search(r"(\d+)", vid).group(1)
        text = self._req(self.M + "/detail/" + vid, headers={"RSC": "1"})
        segm = re.search(r'"vodId":%s,.*?"vodName":"([^"]+)".*?"vodPic":"(https?://[^"]+)"' % vid, text, re.S)
        nm = segm; pm = segm
        info = {"vodName": nm.group(1) if nm else vid, "vodPic": pm.group(2) if pm else ""}
        eps = []
        seen = set()
        for m in re.finditer(r'\\?"nid\\?":(\d+),\\?"name\\?":\\?"([^"\\]+)\\?"', text):
            if m.group(1) in seen: continue
            seen.add(m.group(1)); eps.append("%s$%s|%s" % (_clean(m.group(2)), vid, m.group(1)))
        if not eps:
            for m in re.finditer(r'href="/vod/play/%s/\d+/(\d+)"' % vid, text):
                if m.group(1) not in seen: seen.add(m.group(1)); eps.append("正片$%s|%s" % (vid, m.group(1)))
        if not eps: raise RuntimeError("无选集")
        return {"vod_id": vid, "vod_name": info.get("vodName") or vid, "vod_pic": info.get("vodPic") or "", "vod_actor": info.get("vodActor") or "", "vod_content": _clean(info.get("vodContent") or ""), "vod_play_from": "华视线路", "vod_play_url": "#".join(eps)}
    def _play(self, flag, pid):
        vid, nid = (pid.split("|") + [""])[:2]
        data = self._api("/api/mw-movie/anonymous/v2/video/episode/url?id=%s&nid=%s" % (vid, nid), "id=%s&nid=%s" % (vid, nid)) or {}
        lst = data.get("list") or []
        lst = [x for x in lst if x.get("url")]
        if not lst: return "", {}
        lst.sort(key=lambda x: x.get("resolution") or 0, reverse=True)
        return lst[0]["url"], {"User-Agent": UA, "Referer": self.M + "/"}
