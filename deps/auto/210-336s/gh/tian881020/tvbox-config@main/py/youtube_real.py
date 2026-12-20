import base64
import zlib
# -*- coding: utf-8 -*-
# YouTube 真源（2026-12-16 实测，OK影视/Py影视/碎光 type=3）
# 数据层：Innertube(youtubei/v1) 搜索出列表/分类，IOS 客户端 player 出 HLS 清单，
#         ANDROID_VR 客户端 player 出 360p mp4 直链；Piped 公开实例做热门与兜底。
# 实测坑：WEB/TV 客户端 player 返回 UNPLAYABLE；ANDROID/IOS 旧版本 400；
#         IOS 20.10.4 给 hlsManifestUrl，ANDROID_VR 1.65.10 给直链 formats。
#         adaptiveFormats 是纯视频无声音，不做线路。搜索响应大(约0.8MB)但快(<1s)。
# 手机规格：移动UA、单请求5秒、12秒总时限、首页快照秒开+后台刷新、
#         失败显示原因不回空、失败不缓存、vod_id 只存 videoId。
import json
import re
import sys
import threading
import time

try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from base import Spider as _Base
    except Exception:
        try:
            sys.path.append("..")
            from base.spider import Spider as _Base
        except Exception:
            class _Base(object):
                def getName(self): return ""
                def isVideoFormat(self, url): return False
                def manualVideoCheck(self): return False
                def destroy(self): pass

try:
    import requests
except Exception:
    requests = None

_UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
_KEY = "AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8"
_API = "https://www.youtube.com/youtubei/v1"
_PIPED = ["https://pipedapi.ducks.party", "https://pipedapi.kavin.rocks",
          "https://pipedapi.adminforge.de"]
_CATS = [
    ("hot", "热门", None),
    ("music", "音乐", "热门音乐 MV"),
    ("game", "游戏", "热门游戏实况"),
    ("news", "新闻", "今日新闻"),
    ("movie", "电影", "电影预告片"),
    ("sport", "体育", "体育集锦"),
    ("tech", "科技", "科技评测"),
    ("funny", "搞笑", "搞笑视频"),
    ("food", "美食", "美食探店"),
    ("anime", "动漫", "动漫"),
    ("live", "直播", "直播"),
    ("travel", "旅行", "旅行vlog"),
]
_SNAP_B64 = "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"


class Spider(_Base):
    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self._deadline = 0
        self._cont = {}      # (query,page) -> continuation token for next page
        self._cache = {}     # key -> (ts, value) 成功才缓存
        self._piped_i = 0
        self.region = "HK"
        self._visitor = ""
        self._visitor_ts = 0

    def init(self, extend=""):
        try:
            if extend:
                cfg = json.loads(extend) if isinstance(extend, str) and extend.strip().startswith("{") else {}
                if cfg.get("region"):
                    self.region = str(cfg["region"])
                if cfg.get("piped"):
                    _PIPED.insert(0, str(cfg["piped"]).rstrip("/"))
        except Exception:
            pass

    def getName(self):
        return "YouTube真"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def getDependence(self):
        return []

    def localProxy(self, param):
        return None

    def action(self, action):
        return ""

    # ---------- http ----------
    def _begin(self):
        self._deadline = time.time() + 12

    def _timeout(self):
        left = self._deadline - time.time()
        return max(1.0, min(5.0, left))

    def _post_json(self, url, body):
        headers = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Content-Type": "application/json"}
        if requests is not None:
            r = requests.post(url, json=body, headers=headers,
                              timeout=self._timeout())
            if r.status_code != 200:
                raise RuntimeError("HTTP %s" % r.status_code)
            return r.json()
        import urllib.request
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"), headers=headers)
        with urllib.request.urlopen(req, timeout=self._timeout()) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))

    def _get_json(self, url):
        headers = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if requests is not None:
            r = requests.get(url, headers=headers, timeout=self._timeout())
            if r.status_code != 200:
                raise RuntimeError("HTTP %s" % r.status_code)
            return r.json()
        import urllib.request
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=self._timeout()) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))

    def _ctx(self, name, version, extra=None):
        c = {"clientName": name, "clientVersion": version,
             "hl": "zh-CN", "gl": self.region}
        if extra:
            c.update(extra)
        return {"client": c}

    # ---------- parse ----------
    def _text(self, node):
        if not isinstance(node, dict):
            return ""
        if node.get("simpleText"):
            return node["simpleText"]
        return "".join(r.get("text", "") for r in node.get("runs") or [])

    def _collect(self, obj, out, cont):
        if isinstance(obj, dict):
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict) and vr.get("videoId"):
                thumbs = ((vr.get("thumbnail") or {}).get("thumbnails") or [])
                out.append({
                    "vod_id": vr["videoId"],
                    "vod_name": self._text(vr.get("title")) or vr["videoId"],
                    "vod_pic": thumbs[-1].get("url", "") if thumbs else
                               "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vr["videoId"],
                    "vod_remarks": self._text(vr.get("lengthText")) or
                                   self._text(vr.get("publishedTimeText")),
                })
            ci = obj.get("continuationItemRenderer")
            if isinstance(ci, dict):
                try:
                    tok = ci["continuationEndpoint"]["continuationCommand"]["token"]
                    cont.append(tok)
                except Exception:
                    pass
            for v in obj.values():
                self._collect(v, out, cont)
        elif isinstance(obj, list):
            for v in obj:
                self._collect(v, out, cont)

    def _search(self, query, page=1):
        """Innertube 搜索一页，返回 (list, next_token)。"""
        body = {"context": self._ctx("WEB", "2.20241201.00.00"),
                "query": query, "params": "EgIQAQ=="}
        if page > 1:
            tok = self._cont.get((query, page))
            if not tok:
                # 没缓存 token 就从第一页顺着翻
                for p in range(1, page):
                    self._search(query, p)
                tok = self._cont.get((query, page))
            if not tok:
                return [], None
            body = {"context": self._ctx("WEB", "2.20241201.00.00"),
                    "continuation": tok}
        data = self._post_json("%s/search?key=%s" % (_API, _KEY), body)
        out, cont = [], []
        self._collect(data, out, cont)
        seen, uniq = set(), []
        for it in out:
            if it["vod_id"] not in seen:
                seen.add(it["vod_id"]); uniq.append(it)
        nxt = cont[0] if cont else None
        if nxt:
            self._cont[(query, page + 1)] = nxt
        return uniq, nxt

    def _piped_trending(self):
        last = None
        for i in range(len(_PIPED)):
            host = _PIPED[(self._piped_i + i) % len(_PIPED)]
            try:
                data = self._get_json("%s/trending?region=%s" % (host, self.region))
                out = []
                for it in data or []:
                    m = re.search(r"[?&]v=([\w-]{6,})", it.get("url") or "")
                    if not m:
                        continue
                    dur = it.get("duration") or 0
                    out.append({
                        "vod_id": m.group(1),
                        "vod_name": it.get("title") or m.group(1),
                        "vod_pic": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % m.group(1),
                        "vod_remarks": ("%d:%02d" % (dur // 60, dur % 60)) if dur else "",
                    })
                if out:
                    self._piped_i = (self._piped_i + i) % len(_PIPED)
                    return out
            except Exception as e:
                last = e
        raise RuntimeError("Piped热门失败: %s" % last)

    def _err_list(self, msg):
        return [{"vod_id": "err", "vod_name": "加载失败: %s" % str(msg)[:80],
                 "vod_pic": "", "vod_remarks": "下拉刷新重试"}]

    def _classes(self):
        return [{"type_id": c[0], "type_name": c[1]} for c in _CATS]

    # ---------- home ----------
    def homeContent(self, filter=False):
        try:
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class") or self._classes(),
                    "filters": {}, "list": snap.get("list", [])}
        except Exception:
            return {"class": self._classes(), "filters": {},
                    "list": self.homeVideoContent().get("list", [])}

    def homeVideoContent(self):
        self._begin()
        hit = self._cache.get("home")
        if hit and time.time() - hit[0] < 600:
            return {"list": hit[1]}
        try:
            lst = self._piped_trending()
        except Exception:
            try:
                lst, _ = self._search("热门视频", 1)
            except Exception as e:
                return {"list": self._err_list(e)}
        if lst:
            self._cache["home"] = (time.time(), lst)
        return {"list": lst}

    # ---------- category / search ----------
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin()
        pg = max(1, int(pg or 1))
        cat = next((c for c in _CATS if c[0] == tid), None)
        try:
            if cat and cat[2] is None:  # 热门
                if pg == 1:
                    lst = self._piped_trending()
                    return {"page": 1, "pagecount": 2, "limit": len(lst),
                            "total": len(lst) * 2, "list": lst}
                lst, nxt = self._search("热门视频", pg - 1)
            else:
                query = cat[2] if cat else str(tid)
                lst, nxt = self._search(query, pg)
            return {"page": pg, "pagecount": pg + (1 if nxt else 0),
                    "limit": len(lst), "total": len(lst) * (pg + 1),
                    "list": lst or self._err_list("没有内容")}
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 0, "total": 0,
                    "list": self._err_list(e)}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        pg = max(1, int(pg or 1))
        try:
            lst, nxt = self._search(str(key), pg)
            return {"page": pg, "pagecount": pg + (1 if nxt else 0),
                    "limit": len(lst), "total": len(lst) * (pg + 1),
                    "list": lst or self._err_list("没有搜到")}
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 0, "total": 0,
                    "list": self._err_list(e)}

    # ---------- detail / player ----------
    def _visitor_data(self):
        # 实测：不带 visitorData 多数视频 LOGIN_REQUIRED，带上即 OK
        if self._visitor and time.time() - self._visitor_ts < 1800:
            return self._visitor
        try:
            body = {"context": self._ctx("WEB", "2.20241201.00.00"),
                    "query": "youtube"}
            data = self._post_json("%s/search?key=%s" % (_API, _KEY), body)
            vd = (data.get("responseContext") or {}).get("visitorData") or ""
            if vd:
                self._visitor, self._visitor_ts = vd, time.time()
        except Exception:
            pass
        return self._visitor

    def _player(self, vid, client):
        if client == "IOS":
            ctx = self._ctx("IOS", "20.10.4",
                            {"deviceModel": "iPhone16,2", "osName": "iOS",
                             "osVersion": "18.3.2.22D82"})
        else:
            ctx = self._ctx("ANDROID_VR", "1.65.10",
                            {"deviceModel": "Quest 3", "osName": "Android",
                             "osVersion": "12L"})
        vd = self._visitor_data()
        if vd:
            ctx["client"]["visitorData"] = vd
        return self._post_json("%s/player?key=%s" % (_API, _KEY),
                               {"context": ctx, "videoId": vid})

    def _related(self, title, author, self_id):
        try:
            lst, _ = self._search(author or title, 1)
            return [x for x in lst if x["vod_id"] != self_id][:20]
        except Exception:
            return []

    def _piped_streams(self, vid):
        last = None
        for host in _PIPED:
            try:
                d = self._get_json("%s/streams/%s" % (host, vid))
                if d.get("title"):
                    return d
            except Exception as e:
                last = e
            if time.time() > self._deadline:
                break
        raise RuntimeError("Piped详情失败:%s" % last)

    def detailContent(self, ids):
        self._begin()
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        vid = vid.split("$")[-1]
        try:
            det, status = {}, None
            for client in ("ANDROID_VR", "IOS"):
                try:
                    data = self._player(vid, client)
                    det = data.get("videoDetails") or {}
                    status = (data.get("playabilityStatus") or {}).get("status")
                    if det.get("title"):
                        break
                except Exception:
                    pass
            if not det.get("title"):
                # 手机IP被判LOGIN_REQUIRED时走Piped/oEmbed，不再报详情为空
                try:
                    p = self._piped_streams(vid)
                    det = {"title": p.get("title"), "author": p.get("uploader", ""),
                           "lengthSeconds": p.get("duration") or 0,
                           "viewCount": p.get("views") or 0,
                           "shortDescription": p.get("description") or ""}
                except Exception:
                    o = self._get_json(
                        "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=%s&format=json" % vid)
                    det = {"title": o.get("title"), "author": o.get("author_name", ""),
                           "lengthSeconds": 0, "viewCount": 0, "shortDescription": ""}
            if not det.get("title"):
                raise RuntimeError("详情为空(%s)" % status)
            secs = int(det.get("lengthSeconds") or 0)
            views = int(det.get("viewCount") or 0)
            rel = self._related(det.get("title", ""), det.get("author", ""), vid)
            play_from = "高清HLS$$$标清MP4"
            play_url = "播放$%s$$$播放$%s" % (vid, vid)
            if rel:
                play_from += "$$$相关推荐"
                play_url += "$$$" + "#".join(
                    "%s$%s" % (re.sub(r"[$#]", " ", x["vod_name"])[:40], x["vod_id"])
                    for x in rel)
            vod = {
                "vod_id": vid,
                "vod_name": det.get("title"),
                "vod_pic": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
                "vod_remarks": ("%d:%02d" % (secs // 60, secs % 60)) if secs else "",
                "vod_actor": det.get("author", ""),
                "vod_director": det.get("author", ""),
                "vod_content": (det.get("shortDescription") or "")[:500],
                "vod_year": "",
                "vod_area": "YouTube",
                "vod_lang": "",
                "vod_play_from": play_from,
                "vod_play_url": play_url,
            }
            if views:
                vod["vod_remarks"] += " · %s次观看" % format(views, ",")
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % str(e)[:80],
                              "vod_pic": "", "vod_play_from": "高清HLS",
                              "vod_play_url": "播放$%s" % vid}]}

    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        vid = str(id).split("$")[-1]
        errors = []
        order = ["IOS", "ANDROID_VR"] if "MP4" not in str(flag) else ["ANDROID_VR", "IOS"]
        for client in order:
            try:
                data = self._player(vid, client)
                sd = data.get("streamingData") or {}
                if client == "IOS" and sd.get("hlsManifestUrl"):
                    return {"parse": 0, "url": sd["hlsManifestUrl"],
                            "header": {"User-Agent": _UA}}
                for f in sd.get("formats") or []:
                    if f.get("url"):
                        return {"parse": 0, "url": f["url"],
                                "header": {"User-Agent": _UA}}
                errors.append("%s无直链(%s)" % (
                    client, (data.get("playabilityStatus") or {}).get("status")))
            except Exception as e:
                errors.append("%s:%s" % (client, e))
        # Piped 兜底
        for host in _PIPED:
            try:
                data = self._get_json("%s/streams/%s" % (host, vid))
                if data.get("hls"):
                    return {"parse": 0, "url": data["hls"],
                            "header": {"User-Agent": _UA}}
                for v in data.get("videoStreams") or []:
                    if not v.get("videoOnly") and v.get("url"):
                        return {"parse": 0, "url": v["url"],
                                "header": {"User-Agent": _UA}}
            except Exception as e:
                errors.append("piped:%s" % e)
            if time.time() > self._deadline:
                break
        return {"parse": 1, "url": "https://www.youtube.com/watch?v=%s" % vid,
                "header": {"User-Agent": _UA},
                "msg": "直链失败(%s)，交壳子解析" % ";".join(errors)[:120]}
