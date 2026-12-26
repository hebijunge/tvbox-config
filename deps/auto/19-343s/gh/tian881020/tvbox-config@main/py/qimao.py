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

    NAME = "[短剧]七猫短剧"
    STORE = "https://api-store.qmplaylet.com"
    READ = "https://api-read.qmplaylet.com"
    REG = 'd3dGiJc651gSQ8w1'
    TRACK = 'ec1280db127955061754851657967'
    CMAP = {'+': 'P', '/': 'X', '0': 'M', '1': 'U', '2': 'l', '3': 'E', '4': 'r', '5': 'Y', '6': 'W', '7': 'b', '8': 'd', '9': 'J', 'A': '9', 'B': 's', 'C': 'a', 'D': 'I', 'E': '0', 'F': 'o', 'G': 'y', 'H': '_', 'I': 'H', 'J': 'G', 'K': 'i', 'L': 't', 'M': 'g', 'N': 'A', 'O': 'A', 'P': '8', 'Q': 'F', 'R': 'k', 'S': '3', 'T': 'h', 'U': 'f', 'V': 'R', 'W': 'q', 'X': 'C', 'Y': '4', 'Z': 'p', 'a': 'm', 'b': 'B', 'c': 'O', 'd': 'u', 'e': 'c', 'f': '6', 'g': 'K', 'h': 'x', 'i': '5', 'j': 'T', 'k': '-', 'l': '2', 'm': 'z', 'n': 'S', 'o': 'Z', 'p': '1', 'q': 'V', 'r': 'v', 's': 'j', 't': 'Q', 'u': '7', 'v': 'D', 'w': 'w', 'x': 'n', 'y': 'L', 'z': 'e'}
    CLASSES = [("0","[短剧]推荐"),("1273","[短剧]都市情感"),("718","[短剧]婚姻"),("670","[短剧]家庭"),("1272","[短剧]古装"),("571","[短剧]都市"),("27","[短剧]悬疑"),("1290","[短剧]社会话题"),("1286","[短剧]玄幻仙侠"),("570","[短剧]奇幻"),("724","[短剧]职场"),("787","[短剧]系统")]
    SNAPSHOT = "eJy9mNlvE0ccx/8VlOcQz87OzswiVVWhiKgSVVH7wCEUrXdnweQysUlIEFJMkjr3QUPuNIFclBxOSkudOCRS/xbPrPeJf6HjppFaZl1eZnmxvLv+WvOZ3/WdfVLntjiZTN2lC3ee1GW706wp5cmLOlBXf+Hsus1pZdU7d4KVXT60dVeMv66MTdY9rb/wH4EBiVlTE/a958Vnom9A9K8oSmLQmkL+ywLfKikSTGqvj++940e7UeuDtTUT65W1AUVjEeMTSIoEktob92wnmJmKWJhdGyZYPykfL1QKy+GruQglxbWV4/38sFQuzZdPViPA/mf/NvJSqEYJopqSSm6ULx2pElp7M4K3paAkc+Gu/EFLKpM9S8DOdu98Hym2raq6eutczAf2+WlfsFgMBrbOn6VTbvXR/Ww2nbmUSLheW0NXtqerwW1vTSTb25tTrfcS6UfJlpSbSLU691gmkW5xultYtslt72QdibNPAwBg4oTRjB4SB3Xeb0xfdq+bON1zq+uHdMM331299uXji+2ZzMV0R7vLMpkv/v6vRAfLpHpYfWuTn3rMvPquJtMEiYePnJZUtrv+YRMF56vsYK1OR3PmLN3DxR/P9urfuIgiBXdvRCyN8e0cH9yPC9czXJa12a2OnuttPVdvX2WXoWZcEIkLLPNj3HBtXCwNitlVnt+NCRc2p9tSlLiNvnODeM3dsO3Kzc+BS2xkK7jT82J4OFx5x8fGw5cnsRE/gE4ngjez1xqz1tdJ7BBPLzE2I4ktaCj5vH4kYyxx9bMimMAOZZbrJYFnJFnDg/Q9fTGlUYSYUqVBBQtTfPMZPzgoF4fDxTcwJlBiOyCJvaTnUK2gNBqUGEprEksH4exrMbcRzh7FBIlNQBwXIJ/aeiFhJCSy1ApdG6+c5sXyhAzoh+NRPtYX5kdF7zLfG4qJGbkOJsgyMdWbwTiyK2FoAaVGf83xwvNgZUMszJRLP8XECZPMlF+R5WC9nFY0p9qLKltrMnsrL7fjIsTQtW2KmOfq7UXR2QsA+ZiwXOwNXs0GfStBblvsT+vnJFVOg3gMUMfxTE8rJ4p0SZZtQ4WztB5srwYLeT4Z12ABvm/7HjQNz9QKaZEakEpZiule8fNyXHguwBi71EHoM1SjRYg6Tn7P8cPfwvwYnyzwySkxsx9Mr8RFK091jHoIM6iX1o6ktQylMoP5Ei8c/vmHmClIamkYxIuBeGBtH1AKoQ1NX69TiB4oEvZTligmTua6ScOUbdAz9LZbHMmJ1IEiBqfKxTExV6iMHISL/fHY+QetTouHLKPxsv89u33zqys3vm1M6bXzZmRkkWkq5zV5UhMvRsPesTC3UT4pxBRZ23cAQwzYWK9VsCK9rmkjZcCExbXwcB1+OF4QxZfh8nNpC2NilXMUGhbzMfI/Q7WaGCtzprJXLL9fFXPjwcRqTJCy/TMEXd+leqcNRJGQsm5UZ5SvGvmDFdmV+MCGrFzR2xvs7JSPRvnuWkzYCLnQpYzJnqy3Q0XG1gBIiW0kdjy0lBo2dWES+kSz/Y0MsgFMZe6UizN8d7L6NmliNCZI4puUmCQJXL2nNTvSSQBMlUwOZ99UZOou9FfN/vyJjLB+VKtqmphHfGLCZBLoRY10iMCylWHDT/vKxV1JKmY3xNJgDJjgDNNCnkOw5+g9zURjUuWVAy+UxKvNcHNerB5Xi3UkhjcNliVzF/uGRzAybUuvYaoRUErVE81JMLTIJ7c+HOf4/hTfeBsDKfqHFFMjiQ29rciICiqyqdJ3w+nNoLTG8+vSSMRgC2kCE99yHXmqsSRs/MYBAaSUp+w/fGgqGNnh+8P6GWGV0TaxBXzLZ0zzSIk8hFOMleIU+8XK6ZLsQeGLU36S089pS07H9VzoUOS5ht5YorOpcvfpX+Mp11s="
    def _headers(self):
        if getattr(self, "_h", None): return self._h
        device = {"static_score":"0.8","uuid":"00000000-7fc7-08dc-0000-000000000000","device-id":"20250220125449b9b8cac84c2dd3d035c9052a2572f7dd0122edde3cc42","mac":"","sourceuid":"aa7de295aad621a6","refresh-type":"0","model":"23113RKC6C","wlb-imei":"","client-id":"aa7de295aad621a6","brand":"Redmi","oaid":"","oaid-no-cache":"","sys-ver":"14","trusted-id":"","phone-level":"H","imei":"","wlb-uid":"aa7de295aad621a6","session-id":str(int(time.time()*1000))}
        enc = base64.b64encode(json.dumps(device, separators=(",", ":"), ensure_ascii=True).encode()).decode()
        qm = "".join(self.CMAP.get(c, c) for c in enc)
        raw = "AUTHORIZATION=" + "app-version=10001" + "application-id=com.duoduo.read" + "channel=unknown" + "is-white=" + "net-env=5" + "platform=android" + "qm-params=" + qm + "reg=" + self.REG
        self._h = {"net-env":"5","reg":"","channel":"unknown","is-white":"","platform":"android","application-id":"com.duoduo.read","authorization":"","app-version":"10001","user-agent":"webviewversion/0","qm-params":qm,"sign":hashlib.md5(raw.encode()).hexdigest()}
        return self._h
    def _get(self, url, p):
        p = dict(p)
        p["sign"] = hashlib.md5(("".join(k + "=" + str(p[k]) for k in sorted(p)) + self.REG).encode()).hexdigest()
        d = self._json(url + "?" + urllib.parse.urlencode(p), headers=self._headers())
        if d.get("errors"): raise RuntimeError("验签失败")
        return d.get("data") or {}
    def _vod(self, x):
        return self._item(x.get("playlet_id") or x.get("id"), x.get("title"), x.get("image_link"), (str(x.get("total_episode_num") or x.get("total_num") or "") + "集") if (x.get("total_episode_num") or x.get("total_num")) else "")
    def _index(self, tid):
        data = self._get(self.STORE + "/api/v1/playlet/index", {"tag_id": str(tid), "playlet_privacy": "1", "operation": "1"})
        return [self._vod(x) for x in data.get("list", []) if not _bad(x.get("title"))]
    def _home_data(self):
        return {"class": self._classes(), "list": self._index("0")}
    def _category(self, tid, pg):
        return self._index(tid)
    def _search(self, key, pg):
        data = self._get(self.STORE + "/api/v1/playlet/search", {"extend": "", "page": str(pg), "wd": key, "read_preference": "0", "track_id": self.TRACK})
        return [self._vod(x) for x in data.get("list", []) if not _bad(_clean(x.get("title")))]
    def _detail(self, vid):
        vid = re.search(r"(\d+)", vid).group(1)
        data = self._get(self.READ + "/player/api/v1/playlet/info", {"playlet_id": vid})
        eps = []
        for i, ep in enumerate(data.get("play_list", []), 1):
            u = ep.get("video_url") or ""
            if u.startswith("http"): eps.append("第%d集$%s" % (i, u))
        if not eps: raise RuntimeError("无免费播放集")
        return {"vod_id": vid, "vod_name": data.get("title") or vid, "vod_pic": data.get("image_link") or "", "vod_content": _clean(data.get("intro") or ""), "vod_play_from": "七猫线路", "vod_play_url": "#".join(eps)}
    def _play(self, flag, pid):
        return pid, {"User-Agent": UA}
