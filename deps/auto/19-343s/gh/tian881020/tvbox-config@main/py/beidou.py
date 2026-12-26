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

    NAME = "[影视]北斗影院"
    HOST = "http://www.bdjmcc.com"
    CLASSES = [("A1sQHJp3ggh3P","[影视]电影"),("A051pCM47kBg2","[影视]连续剧"),("A2yIcGx03608i","[动漫]动漫"),("A1U43X24bwf2t","[影视]综艺"),("A0hLbxS3mdi9Z","[影视]国产剧"),("A3acP230qrYEa","[影视]港台剧"),("A26NqI80kYj9l","[影视]欧美剧"),("A0IzOAf2AnMYc","[影视]韩国剧")]
    SNAPSHOT = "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"
    def _list(self, text):
        out = []
        for it in self._cards(text, r"/v/[A-Za-z0-9]+\.html", self.HOST):
            it["vod_id"] = re.search(r"/v/([A-Za-z0-9]+)\.html", it["vod_id"]).group(1); out.append(it)
        return out[:60]
    def _home_data(self):
        return {"class": self._classes(), "list": self._list(self._req(self.HOST + "/list/A1sQHJp3ggh3P/1.html"))}
    def _category(self, tid, pg):
        return self._list(self._req(self.HOST + "/list/%s/%d.html" % (tid, pg)))
    def _search(self, key, pg):
        text = self._req(self.HOST + "/search/" + urllib.parse.quote(key) + ".html")
        return self._list(text)
    def _detail(self, vid):
        vid = re.search(r"([A-Za-z0-9]{6,})", vid).group(1)
        text = self._req(self.HOST + "/v/%s.html" % vid)
        name = _clean((re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S) or [None, vid])[1])
        picm = re.search(r'data-original="(https?://[^"]+)"', text)
        groups = {}
        for m in re.finditer(r'href="/p/([A-Za-z0-9]+)/(\d+)/(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
            if m.group(1) != vid: continue
            groups.setdefault(m.group(2), []).append("%s$%s/%s/%s" % (_clean(m.group(4)) or m.group(3), m.group(1), m.group(2), m.group(3)))
        if not groups: raise RuntimeError("无选集")
        keys = sorted(groups, key=int)
        return {"vod_id": vid, "vod_name": name, "vod_pic": picm.group(1) if picm else "", "vod_play_from": "$$$".join("线路%s" % k for k in keys), "vod_play_url": "$$$".join("#".join(groups[k]) for k in keys)}
    def _play(self, flag, pid):
        text = self._req(self.HOST + "/p/%s.html" % pid, headers={"Referer": self.HOST + "/"})
        m = re.search(r'player\.html\?v=([A-Za-z0-9]+)', text)
        if not m: raise RuntimeError("无播放器参数")
        d = self._json("https://ttss.langfeng888.com/proxy/" + m.group(1), headers={"Referer": "https://ttss.langfeng888.com/"})
        return d.get("url") or "", {"User-Agent": UA}
