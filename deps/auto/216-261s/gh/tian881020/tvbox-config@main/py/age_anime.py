# -*- coding: utf-8 -*-
"""AGE动漫 age_anime.py 自己实现: agedm.io 首页/目录/更新/排行HTML卡片, 详情多线路选集, 播放页iframe云播放器页内Vurl m3u8直链。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object):
            pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"未成年|偷拍|乱伦|萝莉|少女|幼女|强奸|迷奸|incest|voyeur|"
                 r"upskirt|hidden.?cam|underage|loli|preteen|rape", re.I)
SNAP_B64 = "eNrFWG1PGlkU/isTPrVJW2eGCthv3chuNzG10W6zG2M2rFqXtFajttlN0wRqUZB3RUBe6iuKiIKLL8PLwH9p5tw786l/Yc9I+2G9YBo2VL4Al7nnPvc55zznHN4axl7a5uYMD7iRt4b5v2cmfreP4xfD65lx2/yE4Q7XXHxlm5rQl0dgOUtqh6OK5IBwliRPSbRoeHeH+8/eWdurF213ksCKuuUjeylm25ht3vZyerLtTnBltYUsTR6DvGZ4N4qPvbTPzTeRv5ke/2JF5EUTL1pE3Yy++tWKVg2DLwqh/c81J6R2IFOC3X2lUqH5vFLxwdHO1w0z9jH9+T/n52fmHvT0zAj3/hj/yz752mafmrw3Nj3VMz1rn7S/6hGMZouJx9eEke81ihbLc0F4/tXI7MSUbfaFTqsBDxBELbnYvO9VoAIDVN0+VBsyidRp4oMq52lkQ1vya7kw7BzSSJZIEnEH6UZGLSxCzUFimxD0dRG62NsWel/fVeggr6iNuOpwIXTtKEJKa+qek3rK4D7kvgvPQluwlvsMWJdMA15ytEczHxWpDFKaeFPEeXAz+Ez8VXw//krccXS6UnbRtXVaD9xIgBrvM8Aw5Tkqh2loAfmDoxD3y13BrEhRuuYj6QIsltSzJHGHIBzHz3CcwGvcDHTRyOTWZT4hOEWqYICCJ8zdbP4bexl61fS6mt5U6pufa4lm2mvrWTUkf0GKEtgtpLrAtsRp5vk+RqdIykOTy2rlUJFXMd9p5ALVtFvQZt60gMXzgklgdL6+rkgB3bmZUhddalQL6Vtw7KPV1dssNMHCCwKrOJlTLXEOvgpH3GEEKRr1+pP40FzvFtiRp884XrgriKOtKTT2MjhDeQR46dMzUtrGmnkT2AQzcmhiVbukVAIITy/gQS+JFxQph90ISeXJ0Q6tBnXY2/vkZFNtrCvVc6Xi7WZi85gw14YBLzL0Dj6zDg0MDvV/B+lZy8FutAUuIy/wjPBAMKfndOYjdheaU8/ppqhf4pQ8iPMWkq7/Xli63bWI+KG/bUTwvUinmdEhT5ikHbB7oMgNkjqDyqoaSnfR5/evdzliNJtYrdyAugtSWUgVFckLGwHt/XvN4UK+tcg6hGLdLj7XADYiqWwROi5il61rU6oI5RKtNLosAWJvK4ejASNTxHXxrOZ1bEdxpLSbza/pWur0+s2z8ZjOqEs5tZEi0fIVbC1OadN0sbWjGMTWH47POzQpsIMGCR/Qaq5De6KFiRlF3oSMrNc2VGUIxqCxoEjLWOKIx0E8ceQFnAni9FL3ieovNEcEtkh/M0ei2La7g9UMSAvkYwzzS6k6lLJbix1r23E20b75uibmtCfDvw1ZH3PY42KD2xzLOr2KwMQ4lWNk26UGPEpF758xHTu0zfexYpSvqAX3/0PcQjHOkuBPkJQXXF5OrZdpLY5zPs6CYqeU8wwr2DNhkNGkhFEE7iI6G8IyFGXYPe30EDOTv0r5BOse+Be0pTAHjhx64JNjH9wHJFrQthpcM8pwgIDsEtROmg/qalQLY23EeRIjHvwBRZKbw7n+b0Un4Hr17ozxnSNHPQdQK9PgJtdvfdiPvcSwlRuyDgw+7Lf2dyoOZlYcIlXYKZFUBZazWnyDe/rIyv30aHD4Kffz48svw4+sAwMdiwfDOixekIstveeQQ2psF0LYF+1hRwKFsi4oKyvIdqen9VmY0y4JJCcyKZ7S1XNtyac70L8A/zibJ3NPbLPznNhxejBjiXrugostDt9Iegs8frXu7tQ4zzoLBSgaU8pe7eg9NzI0McrRaho7N1yhB5VvOWf03b8e/J3v"

HOST="https://www.agedm.io"
NAME="AGE动漫"
CATS=[("update","[动漫]一周更新"),("rank","[动漫]排行榜"),("catalog","[动漫]全部目录")]


class Spider(_Base):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
        self._cache = {}
        self._snap = None
        self._live_home = None

    def getName(self):
        return NAME

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|flv)(\?|$|/)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return None

    def action(self, action):
        return None

    def destroy(self):
        pass

    # ---------- http: single 5s, caller deadline 12s, success-only cache ----------
    def _req(self, url, method="GET", data=None, headers=None, deadline=None):
        if url.startswith("/"):
            url = self.host + url
        if deadline and time.time() > deadline:
            raise IOError("超时")
        hd = dict(self.headers)
        if headers:
            hd.update(headers)
        if requests is not None:
            r = requests.request(method, url, data=data, headers=hd,
                                 timeout=5, verify=False)
            if r.status_code != 200:
                raise IOError("HTTP %s" % r.status_code)
            return r.text
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            hd["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=body, headers=hd, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                raise IOError("HTTP %s" % resp.status)
            return resp.read().decode("utf-8", "ignore")

    def _text(self, url, deadline=None, cache=True):
        if cache:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < 300:
                return hit[1]
        last = None
        for _ in range(2):
            try:
                t = self._req(url, deadline=deadline)
                if cache:
                    self._cache[url] = (time.time(), t)
                return t
            except Exception as e:
                last = e
                if deadline and time.time() > deadline:
                    break
        raise last or IOError("请求失败")

    def _json(self, url, deadline=None, method="GET", data=None):
        t = self._req(url, method=method, data=data, deadline=deadline) \
            if method != "GET" else self._text(url, deadline=deadline)
        return json.loads(t)

    def _err(self, e):
        msg = str(e)[:80] or e.__class__.__name__
        return {"list": [{"vod_id": "err", "vod_name": "加载失败:" + msg,
                          "vod_pic": "", "vod_remarks": "点开重试"}],
                "page": 1, "pagecount": 1, "limit": 1, "total": 1}

    def _clean(self, s):
        return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()

    def _ok(self, name):
        return bool(name) and not BAD.search(name)

    # ---------- home: snapshot instant + background refresh ----------
    def _snapshot(self):
        if self._snap is None and SNAP_B64 and not SNAP_B64.startswith("__"):
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
        return self._snap or {}

    def _fetch_home(self):
        deadline = time.time() + 12
        return {"class": self._classes(),
                "list": self._home_list(deadline)}

    def homeContent(self, filter=False):
        if self._live_home:
            return self._live_home
        snap = self._snapshot()
        if snap.get("list"):
            def refresh():
                try:
                    h = self._fetch_home()
                    if h.get("list"):
                        self._live_home = h
                except Exception:
                    pass
            threading.Thread(target=refresh, daemon=True).start()
            return snap
        try:
            h = self._fetch_home()
            if not h.get("list"):
                raise IOError("首页为空")
            self._live_home = h
            return h
        except Exception as e:
            r = self._err(e)
            r["class"] = self._classes()
            return r

    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            lst, pagecount = self._category(str(tid), int(pg or 1),
                                            time.time() + 12)
            if not lst:
                raise IOError("分类为空")
            return {"list": lst, "page": int(pg or 1),
                    "pagecount": pagecount or int(pg or 1),
                    "limit": len(lst), "total": len(lst) * (pagecount or 1)}
        except Exception as e:
            return self._err(e)

    def searchContent(self, key, quick=False, pg="1"):
        if BAD.search(key or ""):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        try:
            lst = self._search(key, int(pg or 1), time.time() + 12)
            return {"list": lst, "page": int(pg or 1), "pagecount": 1,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            return self._err(e)

    def detailContent(self, ids):
        try:
            lst = self._detail([str(i) for i in (ids or [])], time.time() + 12)
            if not lst:
                raise IOError("详情为空")
            return {"list": lst}
        except Exception as e:
            return self._err(e)

    def playerContent(self, flag, id, vipFlags=None):
        try:
            url, headers = self._player(flag or "", str(id), time.time() + 12)
            if not url:
                raise IOError("未解析出播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": headers or {"User-Agent": UA,
                                           "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "",
                    "msg": "加载失败:" + str(e)[:80]}
    # ---------- AGE动漫 agedm: 目录/更新/排行HTML + 播放页iframe取直链 ----------
    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _cards(self, text):
        out, seen = [], set()
        for m in re.finditer(
                r'href="(?:https?://www\.agedm\.io)?/detail/(\d+)"[^>]*>([^<]+)</a>',
                text):
            vid, name = m.group(1), self._clean(m.group(2))
            if vid in seen or not self._ok(name):
                continue
            seen.add(vid)
            before = text[max(0, m.start() - 900):m.start()]
            imgs = re.findall(r'<img[^>]+src="([^"]+)"', before)
            pic = html.unescape(imgs[-1]) if imgs else ""
            if "src=" in pic:  # baidu image proxy wraps real cover
                q = urllib.parse.parse_qs(urllib.parse.urlparse(pic).query)
                if q.get("src"):
                    pic = q["src"][0]
            info = re.findall(r'video_item--info[^>]*>([^<]+)<', before)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": self._clean(info[-1]) if info else ""})
        return out

    def _home_list(self, deadline):
        return self._cards(self._text(self.host + "/", deadline=deadline))[:36]

    def _category(self, tid, pg, deadline):
        if tid == "catalog":
            url = self.host + "/catalog/all-all-all-all-all-time-%s" % pg
            return self._cards(self._text(url, deadline=deadline)), pg + 1
        if pg > 1:
            return [], 1
        return self._cards(self._text(self.host + "/" + tid, deadline=deadline)), 1

    def _search(self, key, pg, deadline):
        url = self.host + "/search?query=" + urllib.parse.quote(key)
        return self._cards(self._text(url, deadline=deadline))

    def _detail(self, ids, deadline):
        out = []
        for vid in ids:
            t = self._text(self.host + "/detail/" + vid, deadline=deadline)
            title = self._clean((re.search(r"<title>([^<]+)</title>", t) or [None, ""])[1])
            title = re.sub(r"[-_].*$", "", title).strip() or ("动漫" + vid)
            if not self._ok(title):
                continue
            names = [self._clean(x) for x in re.findall(
                r'data-bs-target="#playlist-source-[a-z0-9]+"[^>]*>(.*?)</button>',
                t, re.S)]
            groups = {}
            for m in re.finditer(
                    r'href="/play/%s/(\d+)/(\d+)"[^>]*>(.*?)</a>' % vid, t, re.S):
                sid, nid, ep = int(m.group(1)), int(m.group(2)), \
                    self._clean(m.group(3)) or ("第%s集" % m.group(2))
                groups.setdefault(sid, {})[nid] = "%s$/play/%s/%s/%s" % (
                    ep.replace("$", " "), vid, sid, nid)
            if not groups:
                continue
            order = [s for s in sorted(groups, key=lambda s: (
                     0 if 0 < s <= len(names) and "红牛" in names[s - 1] else 1, s))
                     if not (0 < s <= len(names) and "VIP" in names[s - 1])]
            if not order:
                continue
            pic = re.search(r'property="og:image"\s+content="([^"]+)"', t)
            out.append({
                "vod_id": vid, "vod_name": title,
                "vod_pic": pic.group(1) if pic else "", "vod_remarks": "",
                "vod_content": "",
                "vod_play_from": "$$$".join(
                    (names[s - 1] if 0 < s <= len(names) and names[s - 1]
                     else "线路%s" % s) for s in order),
                "vod_play_url": "$$$".join(
                    "#".join(groups[s][n] for n in sorted(groups[s]))
                    for s in order)})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http") and (".m3u8" in id or ".mp4" in id):
            return id, None
        t = self._text(self.host + id, deadline=deadline, cache=False)
        m = re.search(r'<iframe[^>]+src="([^"]+)"', t)
        if not m:
            raise IOError("播放页无播放器")
        frame = html.unescape(m.group(1))
        page = self._req(frame, headers={"Referer": self.host + "/"},
                         deadline=deadline)
        v = re.search(r"Vurl\s*=\s*'([^']+)'", page) or \
            re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', page)
        if not v:
            raise IOError("播放器页未给出直链")
        return v.group(1), None
