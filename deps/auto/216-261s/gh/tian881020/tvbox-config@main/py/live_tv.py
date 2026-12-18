# -*- coding: utf-8 -*-
"""Live直播 live_tv.py 自己实现: live.yang-1989.eu.org/Live.m3u订阅解析(分组/台标/频道), 提示组与违规频道过滤, 直链播放。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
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

HOST="https://live.yang-1989.eu.org"
NAME="Live直播"
CATS=[("all","[直播]全部频道"),("虎牙「娱乐」","[直播]虎牙娱乐"),("歪歪「娱乐」","[直播]歪歪娱乐"),("斗鱼「娱乐」","[直播]斗鱼娱乐"),("斗鱼「游戏」","[直播]斗鱼游戏"),("游戏「赛事」","[直播]游戏赛事"),("哔哩「娱乐」","[直播]哔哩娱乐"),("虎牙「游戏」","[直播]虎牙游戏"),("抖音「娱乐」","[直播]抖音娱乐"),("Twitch「娱乐」","[直播]Twitch娱乐")]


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
    # ---------- Live直播: m3u订阅解析频道 ----------
    def _channels(self, deadline):
        hit = self._cache.get("channels")
        if hit and time.time() - hit[0] < 1800:
            return hit[1]
        text = self._text(self.host + "/Live.m3u", deadline=deadline)
        out, cur = [], None
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("#EXTINF"):
                name = line.rsplit(",", 1)[-1].strip()
                grp = re.search(r'group-title="([^"]*)"', line)
                logo = re.search(r'tvg-logo="([^"]*)"', line)
                cur = {"name": name,
                       "group": (grp.group(1) if grp else "其他").strip("• "),
                       "pic": logo.group(1) if logo else ""}
            elif line.startswith("http") and cur:
                if self._ok(cur["name"]) and self._ok(cur["group"]) and \
                        "提示" not in cur["group"]:
                    cur["url"] = line
                    out.append(cur)
                cur = None
        if out:
            self._cache["channels"] = (time.time(), out)
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _card(self, c):
        vid = "|".join([urllib.parse.quote(c["url"], safe=""),
                        urllib.parse.quote(c["name"]),
                        urllib.parse.quote(c["pic"])])
        return {"vod_id": vid, "vod_name": c["name"], "vod_pic": c["pic"],
                "vod_remarks": c["group"]}

    def _home_list(self, deadline):
        return [self._card(c) for c in self._channels(deadline)[:36]]

    def _category(self, tid, pg, deadline):
        chans = [c for c in self._channels(deadline)
                 if tid == "all" or c["group"] == tid]
        start = (pg - 1) * 60
        return [self._card(c) for c in chans[start:start + 60]], \
            max(1, (len(chans) + 59) // 60)

    def _search(self, key, pg, deadline):
        return [self._card(c) for c in self._channels(deadline)
                if key.lower() in c["name"].lower()][:60]

    def _detail(self, ids, deadline):
        out = []
        for vid in ids:
            p = vid.split("|")
            url = urllib.parse.unquote(p[0])
            name = urllib.parse.unquote(p[1]) if len(p) > 1 else "直播频道"
            pic = urllib.parse.unquote(p[2]) if len(p) > 2 else ""
            if not self._ok(name):
                continue
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": "直播", "vod_content": "",
                        "vod_play_from": "直播",
                        "vod_play_url": "直播$" + url})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http"):
            return id, None
        raise IOError("直播地址无效")
