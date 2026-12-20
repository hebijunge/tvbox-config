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

    NAME = "[影视]兔岛影院"
    HOST = "https://www.ct0592.com"
    CLASSES = [("1","[影视]电影"),("2","[影视]电视剧"),("3","[影视]综艺"),("4","[动漫]动漫"),("30","[短剧]短剧"),("5","[影视]动作片"),("6","[影视]爱情片"),("7","[影视]科幻片"),("13","[影视]国产剧"),("14","[影视]港剧"),("16","[影视]韩剧"),("49","[动漫]国产动漫"),("50","[动漫]日韩动漫")]
    SNAPSHOT = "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"
    def _list(self, text):
        out = []
        for it in self._cards(text, r"/ct0vod/\d+\.html", self.HOST):
            it["vod_id"] = re.search(r"(\d+)", it["vod_id"]).group(1); out.append(it)
        return out[:60]
    def _home_data(self):
        return {"class": self._classes(), "list": self._list(self._req(self.HOST + "/ct0list/1.html"))}
    def _category(self, tid, pg):
        path = "/ct0list/%s.html" % tid if pg <= 1 else "/ct0list/%s-%d.html" % (tid, pg)
        return self._list(self._req(self.HOST + path))
    def _search(self, key, pg):
        text = self._req(self.HOST + "/search.php?searchword=" + urllib.parse.quote(key))
        if "安全验证" in text: raise RuntimeError("搜索需安全验证")
        return self._list(text)
    def _detail(self, vid):
        vid = re.search(r"(\d+)", vid).group(1)
        text = self._req(self.HOST + "/ct0vod/%s.html" % vid)
        name = _clean((re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S) or [None, vid])[1])
        picm = re.search(r'(?:data-original|src)="(https?://[^"]+?\.(?:jpg|png|webp)[^"]*)"', text)
        groups = {}
        for m in re.finditer(r'href="/ct0player/(\d+)-(\d+)-(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
            if m.group(1) != vid: continue
            ep = "%s$%s-%s-%s" % (_clean(m.group(4)) or m.group(3), m.group(1), m.group(2), m.group(3))
            if ep.split("$")[1] not in [x.split("$")[1] for x in groups.get(m.group(2), [])]: groups.setdefault(m.group(2), []).append(ep)
        if not groups: raise RuntimeError("无选集")
        froms = ["线路%s" % (int(k)+1) for k in sorted(groups, key=int)]
        urls = ["#".join(groups[k]) for k in sorted(groups, key=int)]
        return {"vod_id": vid, "vod_name": name, "vod_pic": picm.group(1) if picm else "", "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)}
    def _play(self, flag, pid):
        text = self._req(self.HOST + "/ct0player/%s.html" % pid, headers={"Referer": self.HOST + "/"})
        m = re.search(r'https?://[^\s"\'<>\\]+?\.m3u8[^\s"\'<>\\]*', text)
        return (m.group(0) if m else ""), {"User-Agent": UA, "Referer": self.HOST + "/"}
