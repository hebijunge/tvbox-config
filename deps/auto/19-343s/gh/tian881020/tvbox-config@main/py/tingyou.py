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

    NAME = "[听书]听友听书"
    API = "https://appp.fdhtbz.cn/api/h5/listening/"
    CLASSES = [("all","[听书]全部"),("cat:有声小说","[听书]有声小说"),("type:1","[听书]评书"),("type:10","[听书]悬疑推理"),("type:20","[听书]儿童读物")]
    SNAPSHOT = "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"
    def _hdr(self):
        return {"Referer": "https://tingyoufm.com/listening", "Origin": "https://tingyoufm.com", "Accept": "application/json"}
    def _vod(self, x):
        return self._item(x.get("id"), x.get("title"), x.get("cover_url"), ("共%s集" % x.get("count")) if x.get("count") else (x.get("teller") or ""))
    def _cat(self, tid, pg):
        if tid.startswith("cat:"): q = {"cat": tid[4:], "page": pg}
        elif tid.startswith("type:"): q = {"type": tid[5:], "page": pg}
        else: q = {"page": pg}
        d = self._json(self.API + "category?" + urllib.parse.urlencode(q), headers=self._hdr())
        return [self._vod(x) for x in d.get("data", []) if not _bad(x.get("title"))]
    def _home_data(self):
        return {"class": self._classes(), "list": self._cat("all", 1)}
    def _category(self, tid, pg):
        return self._cat(tid, pg)
    def _search(self, key, pg):
        d = self._json(self.API + "search", headers=self._hdr(), data={"keyword": key, "page": pg})
        return [self._vod(x) for x in d.get("results", []) if not _bad(x.get("title"))]
    def _detail(self, vid):
        vid = re.search(r"(\d+)", vid).group(1)
        info = self._json(self.API + "album/" + vid, headers=self._hdr())
        d = self._json(self.API + "chapters/" + vid, headers=self._hdr())
        eps = []
        for ch in d.get("chapters", [])[:2000]:
            idx = ch.get("index")
            eps.append("%s$%s|%s" % (_clean(ch.get("title") or ("第%s集" % idx)).replace("#", " ").replace("$", " ")[:40], vid, idx))
        if not eps: raise RuntimeError("无章节")
        return {"vod_id": vid, "vod_name": info.get("title") or vid, "vod_pic": info.get("cover_url") or "", "vod_actor": info.get("teller") or "", "vod_content": _clean(info.get("synopsis") or ""), "vod_play_from": "听友线路", "vod_play_url": "#".join(eps)}
    def _play(self, flag, pid):
        vid, idx = (pid.split("|") + ["1"])[:2]
        d = self._json(self.API + "play", headers=self._hdr(), data={"album_id": str(vid), "chapter_idx": int(idx)})
        return d.get("play_url") or "", {"User-Agent": UA, "Referer": "https://tingyoufm.com/"}
