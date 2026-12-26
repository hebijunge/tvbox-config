# -*- coding: utf-8 -*-
"""CN影院 cn_cinema.py 自己实现: csxyy.com ajax/data列表(mid=1,tid分类), 详情页data-play-url选集m3u8直链, /search/wd搜索。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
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
SNAP_B64 = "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"

HOST="https://www.csxyy.com"
NAME="CN影院"
CATS=[("99","[影视]最新"),("1","[影视]电影"),("2","[影视]电视剧"),("3","[影视]综艺"),("4","[动漫]动漫")]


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
    # ---------- CN影院 csxyy: ajax列表 + 详情选集 + 播放页player_aaaa直链 ----------
    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _ajax(self, tid, pg, deadline):
        url = "%s/index.php/ajax/data?mid=1&tid=%s&page=%s&limit=30" % (
            self.host, tid, pg)
        d = self._json(url, deadline=deadline)
        out, seen = [], set()
        for v in d.get("list") or []:
            vid, name = str(v.get("vod_id") or ""), self._clean(v.get("vod_name") or "")
            if not vid or vid in seen or not self._ok(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("vod_pic") or "",
                        "vod_remarks": v.get("vod_remarks") or ""})
        return out, int(d.get("pagecount") or 1)

    def _home_list(self, deadline):
        return self._ajax("99", 1, deadline)[0][:36]

    def _category(self, tid, pg, deadline):
        return self._ajax(tid, pg, deadline)

    def _cards_html(self, text):
        out, seen = [], set()
        for m in re.finditer(r'href="/movie/(\d+)"', text):
            vid = m.group(1)
            if vid in seen:
                continue
            seg = text[m.start():m.start() + 800]
            alt = re.search(r'alt="([^"]+?)(?:封面图)?"', seg)
            img = re.search(r'data-src="([^"]+)"', seg)
            name = self._clean(alt.group(1)) if alt else ""
            if not self._ok(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": img.group(1) if img else "",
                        "vod_remarks": ""})
        return out

    def _search(self, key, pg, deadline):
        url = self.host + "/search/wd/" + urllib.parse.quote(key)
        if pg > 1:
            url = self.host + "/search/page/%s/wd/%s" % (pg, urllib.parse.quote(key))
        return self._cards_html(self._text(url, deadline=deadline))

    def _detail(self, ids, deadline):
        out = []
        for vid in ids:
            t = self._text(self.host + "/movie/" + vid, deadline=deadline)
            title = self._clean((re.search(r"<title>([^<]+)</title>", t) or [None, ""])[1])
            title = re.sub(r"[-_].*$", "", title).strip("《》 ").replace("》免费在线观看","").strip() or ("影片" + vid)
            if not self._ok(title):
                continue
            pic = re.search(r'property="og:image"\s+content="([^"]+)"', t)
            groups, order = {}, []
            for m in re.finditer(
                    r'data-play-sid="(\d+)"\s+href="/movie-play/%s-(\d+)"[^>]*>'
                    r'\s*([^<]+?)\s*</a>' % vid, t):
                sid, nid, ep = m.group(1), int(m.group(2)), \
                    self._clean(m.group(3)) or "播放"
                if sid not in groups:
                    groups[sid], _ = {}, order.append(sid)
                groups[sid][nid] = "%s$/movie-play/%s-%s-%s" % (
                    ep.replace("$", " "), vid, sid, nid)
            if not groups:
                continue
            out.append({"vod_id": vid, "vod_name": title,
                        "vod_pic": pic.group(1) if pic else "",
                        "vod_remarks": "", "vod_content": "",
                        "vod_play_from": "$$$".join("线路" + s for s in sorted(order, key=lambda x: -int(x))),
                        "vod_play_url": "$$$".join(
                            "#".join(groups[s][n] for n in sorted(groups[s]))
                            for s in sorted(order, key=lambda x: -int(x)))})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http"):
            return id, None
        t = self._text(self.host + id, deadline=deadline, cache=False)
        m = re.search(r'var player_aaaa=(\{.*?\})</script>', t, re.S)
        if m:
            d = json.loads(m.group(1))
            raw, enc = d.get("url") or "", str(d.get("encrypt") or "0")
            if enc == "1":
                raw = urllib.parse.unquote(raw)
            elif enc == "2":
                raw = urllib.parse.unquote(
                    base64.b64decode(raw).decode("utf-8", "ignore"))
            if raw.startswith("http"):
                return raw, None
        v = re.search(r'data-play-url="([^"]+\.m3u8[^"]*)"', t)
        if v:
            return html.unescape(v.group(1)), None
        raise IOError("播放页未给出直链")
