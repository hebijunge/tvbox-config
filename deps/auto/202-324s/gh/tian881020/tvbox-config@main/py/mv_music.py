# -*- coding: utf-8 -*-
"""MV mv_music.py 自己实现: mv.176660.xyz /api.php/tvbox MacCMS式接口(ac=detail/wd), 音乐MV直链。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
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

HOST="http://mv.176660.xyz"
NAME="MV"
API_PATH="/api.php/tvbox"
DROP_TYPES=set()
CATS=[("new","[音乐]最新MV"),("29","[音乐]音乐MV")]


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
    # ---------- MacCMS provide API ----------
    def _api(self, params, deadline):
        q = urllib.parse.urlencode(params)
        d = self._json(self.host + API_PATH + "?" + q, deadline=deadline)
        if not isinstance(d, dict) or not d.get("list"):
            return d if isinstance(d, dict) else {}
        return d

    def _cards(self, items):
        out, seen = [], set()
        for v in items or []:
            vid = str(v.get("vod_id") or "")
            name = self._clean(v.get("vod_name") or "")
            if not vid or vid in seen or not self._ok(name):
                continue
            if str(v.get("type_id")) in DROP_TYPES:
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("vod_pic") or "",
                        "vod_remarks": v.get("vod_remarks") or ""})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _home_list(self, deadline):
        d = self._api({"ac": "detail", "pg": 1}, deadline)
        return self._cards(d.get("list"))[:36]

    def _category(self, tid, pg, deadline):
        p = {"ac": "detail", "pg": pg}
        if tid not in ("new", "0", ""):
            p["t"] = tid
        d = self._api(p, deadline)
        return self._cards(d.get("list")), int(d.get("pagecount") or 1)

    def _search(self, key, pg, deadline):
        d = self._api({"ac": "detail", "wd": key, "pg": pg}, deadline)
        return self._cards(d.get("list"))

    def _detail(self, ids, deadline):
        d = self._api({"ac": "detail", "ids": ",".join(ids)}, deadline)
        out = []
        for v in d.get("list") or []:
            name = self._clean(v.get("vod_name") or "")
            if not self._ok(name) or not v.get("vod_play_url"):
                continue
            out.append({
                "vod_id": str(v.get("vod_id")), "vod_name": name,
                "vod_pic": v.get("vod_pic") or "",
                "vod_remarks": v.get("vod_remarks") or "",
                "vod_year": str(v.get("vod_year") or ""),
                "vod_area": v.get("vod_area") or "",
                "vod_actor": v.get("vod_actor") or "",
                "vod_director": v.get("vod_director") or "",
                "vod_content": self._clean(v.get("vod_content") or ""),
                "vod_play_from": v.get("vod_play_from") or "播放",
                "vod_play_url": v.get("vod_play_url") or ""})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http"):
            return id, None
        raise IOError("播放地址无效")
