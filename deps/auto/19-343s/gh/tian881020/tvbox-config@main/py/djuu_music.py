# -*- coding: utf-8 -*-
"""DJUU音乐 djuu_music.py 自己实现: m.djuu.com djlist分类列表(data-bs-id/whatever), POST /play/music取m4a签名直链(现取不缓存), /search?musicname搜索。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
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

HOST="https://m.djuu.com"
NAME="DJUU音乐"
CATS=[("115","[音乐]独家舞曲"),("116","[音乐]Y鼓"),("117","[音乐]福鼓"),("118","[音乐]咚鼓"),("119","[音乐]外文"),("122","[音乐]越南鼓"),("120","[音乐]CLUB"),("121","[音乐]DISCO"),("1","[音乐]迪高串烧"),("13","[音乐]中文串烧"),("2","[音乐]慢摇串烧"),("3","[音乐]慢歌串烧"),("4","[音乐]中文Remix"),("6","[音乐]HOUSE"),("7","[音乐]霓虹风格"),("43","[音乐]HipHop"),("50","[音乐]Rock"),("49","[音乐]Pop")]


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
    # ---------- DJUU音乐 m.djuu: djlist列表 + POST /play/music 取歌 ----------
    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _cards(self, text):
        out, seen = [], set()
        for m in re.finditer(
                r'data-bs-whatever="([^"]+)"\s+data-bs-id="(\d+)"', text):
            name, tid = self._clean(m.group(1)), m.group(2)
            if tid in seen or not self._ok(name):
                continue
            seen.add(tid)
            seg = text[max(0, m.start() - 500):m.start() + 500]
            img = re.search(r'<img[^>]+src="(https?://[^"]+)"', seg)
            pic = img.group(1) if img and "logo" not in img.group(1) else ""
            vid = tid + "|" + urllib.parse.quote(name) + "|" + \
                urllib.parse.quote(pic)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": "DJ舞曲"})
        return out

    def _home_list(self, deadline):
        return self._cards(self._text(self.host + "/", deadline=deadline))[:36]

    def _category(self, tid, pg, deadline):
        url = "%s/djlist/%s_0_%s_1.html" % (self.host, tid, pg)
        return self._cards(self._text(url, deadline=deadline)), pg + 1

    def _search(self, key, pg, deadline):
        url = self.host + "/search?musicname=" + urllib.parse.quote(key)
        return self._cards(self._text(url, deadline=deadline))

    def _detail(self, ids, deadline):
        out = []
        for vid in ids:
            parts = vid.split("|")
            tid = parts[0]
            name = urllib.parse.unquote(parts[1]) if len(parts) > 1 else "DJ曲目" + tid
            pic = urllib.parse.unquote(parts[2]) if len(parts) > 2 else ""
            if not self._ok(name):
                continue
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": "DJ舞曲", "vod_content": "",
                        "vod_play_from": "播放",
                        "vod_play_url": "播放$" + tid})
        return out

    def _player(self, flag, id, deadline):
        d = self._json(self.host + "/play/music", method="POST",
                       data={"id": id}, deadline=deadline)
        url = ((d.get("data") or {}).get("url") or "")
        if d.get("code") != 0 or not url:
            raise IOError(d.get("msg") or "取歌失败")
        return url, None
