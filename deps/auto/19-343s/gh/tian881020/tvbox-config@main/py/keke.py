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

    NAME = "[影视]可可追剧"
    HOST = "https://www.kkys20.com"
    CLASSES = [("1","[影视]电影"),("2","[影视]连续剧"),("3","[动漫]动漫"),("4","[影视]综艺纪录"),("6","[短剧]短剧")]
    SNAPSHOT = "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"
    def _list(self, text):
        out, seen = [], set()
        for m in re.finditer(r'<a href="/detail/(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
            if m.group(1) in seen: continue
            seg = text[m.start():m.end()+600]
            pics = re.findall(r'data-original="([^"]+)"', seg)
            pic = next((urllib.parse.urljoin(self.HOST, p) for p in pics if "placeholder" not in p and "logo" not in p), "")
            titles = [x for x in re.findall(r'class="v-item-title"[^>]*>([^<]{1,60})<', seg) if "可可" not in x]
            nm = None
            name = _clean(titles[0]) if titles else ""
            if not name:
                nm2 = re.search(r'alt="([^"]{1,60})"', seg); name = _clean(nm2.group(1)) if nm2 else ""
            if not name or "可可" in name or _bad(name): continue
            seen.add(m.group(1)); out.append(self._item(m.group(1), name, pic))
        return out[:60]
    def _home_data(self):
        return {"class": self._classes(), "list": self._list(self._req(self.HOST + "/channel/1.html"))}
    def _category(self, tid, pg):
        path = "/channel/%s.html" % tid if pg <= 1 else "/channel/%s-%d.html" % (tid, pg)
        return self._list(self._req(self.HOST + path))
    def _search(self, key, pg):
        home = self._req(self.HOST + "/")
        tm = re.search(r'/search\?k=[^"]*?t=([^"&]+)', home)
        url = self.HOST + "/search?k=" + urllib.parse.quote(key) + (("&t=" + tm.group(1)) if tm else "")
        return self._list(self._req(url, headers={"Referer": self.HOST + "/"}))
    def _detail(self, vid):
        vid = re.search(r"(\d+)", vid).group(1)
        text = self._req(self.HOST + "/detail/%s.html" % vid)
        name = _clean((re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S) or [None, vid])[1])
        pics = re.findall(r'data-original="(https?://[^"]+)"', text)
        pic = next((p for p in pics if "placeholder" not in p and "logo" not in p), "")
        groups = {}
        for m in re.finditer(r'href="/play/(\d+)-(\d+)-(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
            if m.group(1) != vid: continue
            groups.setdefault(m.group(2), []).append("%s$%s-%s-%s" % (_clean(m.group(4)) or "正片", m.group(1), m.group(2), m.group(3)))
        if not groups: raise RuntimeError("无选集")
        pref = ["9","35","41","27","36","39"]
        keys = [k for k in pref if k in groups] + [k for k in groups if k not in pref]
        if name == vid:
            tm = re.search(r"<title>([^<\-_]+)", text)
            if tm: name = _clean(tm.group(1))
        return {"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_play_from": "$$$".join("线路%s" % k for k in keys), "vod_play_url": "$$$".join("#".join(groups[k]) for k in keys)}
    def _play(self, flag, pid):
        text = self._req(self.HOST + "/play/%s.html" % pid, headers={"Referer": self.HOST + "/"})
        m = re.search(r'https?://[^\s"\'<>\\]+?\.m3u8[^\s"\'<>\\]*', text)
        return (_html.unescape(m.group(0)) if m else ""), {"User-Agent": UA, "Referer": self.HOST + "/"}
