# coding=utf-8
# 八戒影视 T4 源（就地检修版）
# 原稿 hipy/CatVod 类框架：顶层 urllib3/concurrent.futures/typing/requests、
# f-string 与函数注解在 Jython 2.7 盒端加载即死；本版改 urllib 直连实现，
# 保留原稿全部 API 路径与播放 token 格式（virtual / episode 两路）。
# 域名走 domainPath.json 远程配置，游客 token 走 visitorInfo（GET）。
# 筛选：screenType 子分组按名称映射（地区->region、类型->classify、年份->year），
# 筛选值必须传站内名称原文（传子分类 id 会返回 0 条，实测确认）。
# 排序枚举站方只认 COLLECT/HOT/NEWEST/POPULARITY，默认 NEWEST。

import sys
import re
import json
import time
import gzip
import zlib

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getName(self):
            return ""
        def init(self, extend=""):
            pass
        def homeContent(self, filter=None):
            return {}
        def homeVideoContent(self):
            return {}
        def categoryContent(self, tid, pg, filter=None, extend=None):
            return {}
        def detailContent(self, ids):
            return {}
        def searchContent(self, key, quick=False, pg="1"):
            return {}
        def playerContent(self, flag, id, vipFlags=None):
            return {}
        def localProxy(self, param):
            return [404, "text/plain", b""]

try:
    import urllib.request as _ureq
    import urllib.error as _uerr
    from urllib.parse import quote as _quote_raw
    _PY2 = False
except Exception:
    import urllib2 as _ureq
    import urllib2 as _uerr
    from urllib import quote as _quote_raw
    _PY2 = True

try:
    _STR = basestring
    _UNI = unicode
except NameError:
    _STR = str
    _UNI = str


def _txt(x):
    if x is None:
        return u""
    if isinstance(x, _UNI):
        return x
    if isinstance(x, bytes):
        try:
            return x.decode("utf-8")
        except Exception:
            return x.decode("utf-8", "replace")
    try:
        return _UNI(x)
    except Exception:
        return u""


def _quote(s, safe=""):
    t = _txt(s)
    if _PY2:
        try:
            return _quote_raw(t.encode("utf-8"), safe)
        except Exception:
            return _quote_raw(t, safe)
    return _quote_raw(t, safe)


def _unescape_once(t):
    t = _txt(t)
    try:
        from HTMLParser import HTMLParser
        return HTMLParser().unescape(t)
    except Exception:
        pass
    try:
        import html as _html
        return _html.unescape(t)
    except Exception:
        pass
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")):
        t = t.replace(a, b)
    return t


def _gunzip(raw):
    # py2 没有 gzip.decompress，用 GzipFile 回退；py3 直接用 decompress。
    try:
        return gzip.decompress(raw)
    except Exception:
        pass
    try:
        from StringIO import StringIO
    except Exception:
        try:
            from io import BytesIO as StringIO
        except Exception:
            return raw
    try:
        return gzip.GzipFile(fileobj=StringIO(raw)).read()
    except Exception:
        return raw


def _clean_intro(raw):
    # 先去标签、再单次解码，禁止双重解码；推广行整行删、正文不动。
    t = _txt(raw)
    t = re.sub(u"<[^>]+>", u"", t)
    t = _unescape_once(t)
    out = []
    for line in t.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower()
        if (u"八戒影视" in s and (u"关注" in s or u"公众号" in s or u"下载" in s)):
            continue
        if low.startswith("http") and len(s) < 120:
            continue
        out.append(s)
    return u"\n".join(out).strip()


def _tag_list(raw, sep=u","):
    # 可点击小标签：[a=cr:{"name":"名"}/]名[/a]，多个以空格分隔。
    names = []
    for part in _txt(raw).replace(u"，", sep).split(sep):
        p = part.strip()
        if p and p not in (u"不详", u"未知"):
            names.append(p)
    tags = []
    for p in names:
        tags.append(u'[a=cr:{"name":"' + p + u'"}/]' + p + u"[/a]")
    return u" ".join(tags)


def _chunk_lines(episodes, show_name):
    # 多集按 <=1900 字节分段，线名同名重复；单集本身超长时单独成线。
    lines = []
    shows = []
    cur = []
    cur_len = 0
    for ep in episodes:
        blen = len(ep.encode("utf-8"))
        add = blen + (1 if cur else 0)
        if cur and cur_len + add > 1900:
            lines.append("#".join(cur))
            shows.append(show_name)
            cur = []
            cur_len = 0
        cur.append(ep)
        cur_len += blen + (1 if len(cur) > 1 else 0)
    if cur:
        lines.append("#".join(cur))
        shows.append(show_name)
    return lines, shows


class Spider(BaseSpider):
    def __init__(self):
        self.host = ""
        self.userid = ""
        self._token = ""
        self._cache = {}
        self._device_id = "2d590b9842d064a1"
        self._screen = None

    def getName(self):
        return u"八戒影视"

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        self._cache = {}

    def localProxy(self, param):
        return [404, "text/plain", b""]

    # ---------- 传输 ----------
    def _headers(self, extra=None):
        h = {
            "User-Agent": "okhttp/4.12.0",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "Content-Type": "application/json;charset=UTF-8",
            "Cache-Control": "no-cache",
            "token": self._token,
            "deviceId": self._device_id,
            "client": "app",
            "deviceType": "Android",
        }
        if extra:
            h.update(extra)
        return h

    def _http_json(self, method, url, payload=None, headers=None):
        data = None
        if payload is not None:
            try:
                data = json.dumps(payload).encode("utf-8")
            except Exception:
                data = json.dumps(payload)
        try:
            req = _ureq.Request(url, data=data, headers=headers or {})
            try:
                req.get_method = lambda: method
            except Exception:
                pass
            resp = _ureq.urlopen(req, timeout=12)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            enc = ""
            try:
                enc = resp.headers.get("Content-Encoding", "") or ""
            except Exception:
                pass
            if enc == "gzip":
                raw = _gunzip(raw)
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -15)
                    except Exception:
                        pass
            if isinstance(raw, bytes):
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("utf-8", "replace")
            else:
                text = _txt(raw)
            return json.loads(text)
        except Exception:
            return None

    def _api(self, path, payload=None, method="POST"):
        if not self.host:
            return None
        url = self.host.rstrip("/") + "/" + path.lstrip("/")
        j = self._http_json(method, url, payload=payload, headers=self._headers())
        if not isinstance(j, dict):
            return None
        code = j.get("code", 200)
        if code not in (200, 0):
            return None
        return j.get("data")

    def _ensure_state(self):
        if self.host and self._token:
            return True
        # 域名配置：单次请求，不重试、不阻塞首页以外的接口
        try:
            j = self._http_json("GET",
                "http://osstexll.oss-rg-china-mainland.aliyuncs.com/domainPath.json",
                headers={"User-Agent": "okhttp/4.12.0",
                         "Connection": "Keep-Alive",
                         "Accept-Encoding": "gzip"})
            urls = j.get("url") if isinstance(j, dict) else None
            if urls:
                self.host = _txt(urls[0])
        except Exception:
            pass
        if not self.host:
            return False
        try:
            j = self._http_json("GET",
                self.host.rstrip("/") + "/api/v1/app/user/visitorInfo",
                headers=self._headers())
            if isinstance(j, dict):
                d = j.get("data") or {}
                self.userid = _txt(d.get("id", ""))
                self._token = _txt(d.get("token", ""))
        except Exception:
            pass
        return bool(self._token)

    def init(self, extend=""):
        try:
            self._ensure_state()
        except Exception:
            pass

    # ---------- 列表 ----------
    def _build_video_item(self, data):
        if not isinstance(data, dict):
            return None
        vid = _txt(data.get("id", ""))
        if not vid:
            return None
        return {
            "vod_id": vid,
            "vod_name": _txt(data.get("name", u"未知影片")),
            "vod_pic": _txt(data.get("cover", "")),
            "vod_remarks": _txt(data.get("area", "")),
            "vod_year": _txt(data.get("year", "")),
        }

    def _items(self, records):
        out = []
        for r in records or []:
            it = self._build_video_item(r)
            if it:
                out.append(it)
        return out

    def _page_info(self, data, pg):
        total = 0
        pages = 0
        if isinstance(data, dict):
            try:
                total = int(data.get("total", 0) or 0)
            except Exception:
                total = 0
            try:
                pages = int(data.get("pages", 0) or 0)
            except Exception:
                pages = 0
        if not pages and total:
            pages = (total + 39) // 40
        return total, pages

    def _screen_types(self):
        if self._screen is not None:
            return self._screen
        data = self._api("api/v1/app/screen/screenType", payload={})
        if isinstance(data, list) and data:
            self._screen = data
            return self._screen
        return data if isinstance(data, list) else []

    def homeContent(self, filter=None):
        if not self._ensure_state():
            return {"class": [], "list": [], "filters": {}}
        types = self._screen_types()
        classes = []
        filters = {}
        key_map = {u"地区": "region", u"类型": "classify", u"年份": "year"}
        for t in types:
            if not isinstance(t, dict):
                continue
            tid = _txt(t.get("id", ""))
            if not tid or _txt(t.get("parentId", "")) not in (u"0", u""):
                # 顶级分类 parentId 为 0；子分组不在此层
                if _txt(t.get("parentId", "")) != u"0":
                    continue
            classes.append({"type_id": tid, "type_name": _txt(t.get("name", u"未命名分类"))})
            flist = []
            for grp in t.get("children") or []:
                if not isinstance(grp, dict):
                    continue
                key = key_map.get(_txt(grp.get("name", "")), "")
                if not key:
                    continue
                vals = [{"n": u"全部", "v": ""}]
                for ch in grp.get("children") or []:
                    if isinstance(ch, dict) and _txt(ch.get("name", "")):
                        # 筛选值用站内名称原文，id 传过去会返回 0 条
                        vals.append({"n": _txt(ch.get("name", "")), "v": _txt(ch.get("name", ""))})
                if len(vals) > 1:
                    flist.append({"key": key, "name": _txt(grp.get("name", "")), "value": vals})
            flist.append({"key": "sort", "name": u"排序", "value": [
                {"n": u"最新", "v": "NEWEST"},
                {"n": u"最热", "v": "HOT"},
                {"n": u"收藏", "v": "COLLECT"},
                {"n": u"人气", "v": "POPULARITY"},
            ]})
            if flist:
                filters[tid] = flist
        # 首页 list：推荐首组单次取 18 条，不扫全部推荐组，避免首页阻塞
        videos = []
        try:
            rec = self._api("api/v1/app/recommend/recommendList", payload={})
            if isinstance(rec, list) and rec:
                gid = rec[0].get("id")
                if gid is not None:
                    sub = self._api("api/v1/app/recommend/recommendSubList",
                                    payload={"condition": gid, "pageNum": 1, "pageSize": 18})
                    if isinstance(sub, dict):
                        videos = self._items(sub.get("records") or [])
        except Exception:
            videos = []
        return {"class": classes, "list": videos, "filters": filters}

    def homeVideoContent(self):
        if not self._ensure_state():
            return {"list": []}
        videos = []
        rec = self._api("api/v1/app/recommend/recommendList", payload={})
        if isinstance(rec, list):
            for g in rec:
                if not isinstance(g, dict):
                    continue
                gid = g.get("id")
                if gid is None:
                    continue
                sub = self._api("api/v1/app/recommend/recommendSubList",
                                payload={"condition": gid, "pageNum": 1, "pageSize": 6})
                if isinstance(sub, dict):
                    videos.extend(self._items(sub.get("records") or []))
        return {"list": videos}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        if not self._ensure_state():
            return {"list": [], "page": pg, "pagecount": 0, "limit": 40, "total": 0}
        ext = extend if isinstance(extend, dict) else {}
        sort = _txt(ext.get("sort", "NEWEST")) or "NEWEST"
        if sort not in ("COLLECT", "HOT", "NEWEST", "POPULARITY"):
            sort = "NEWEST"
        try:
            pgnum = int(pg)
        except Exception:
            pgnum = 1
        payload = {
            "condition": {
                "classify": _txt(ext.get("classify", "")),
                "region": _txt(ext.get("region", "")),
                "sreecnTypeEnum": sort,
                "typeId": _txt(tid),
                "year": _txt(ext.get("year", "")),
            },
            "pageNum": pgnum,
            "pageSize": 40,
        }
        data = self._api("api/v1/app/screen/screenMovie", payload=payload)
        if not isinstance(data, dict):
            return {"list": [], "page": pg, "pagecount": 0, "limit": 40, "total": 0}
        total, pages = self._page_info(data, pg)
        return {"list": self._items(data.get("records") or []),
                "page": pg, "pagecount": pages, "limit": 40, "total": total}

    def searchContent(self, key, quick=False, pg="1"):
        if not self._ensure_state():
            return {"list": [], "page": pg, "pagecount": 0, "limit": 40, "total": 0}
        try:
            pgnum = int(pg)
        except Exception:
            pgnum = 1
        data = self._api("api/v1/app/search/searchMovie",
                         payload={"condition": {"value": _txt(key)}, "pageNum": pgnum, "pageSize": 40})
        if not isinstance(data, dict):
            return {"list": [], "page": pg, "pagecount": 0, "limit": 40, "total": 0}
        total, pages = self._page_info(data, pg)
        return {"list": self._items(data.get("records") or []),
                "page": pg, "pagecount": pages, "limit": 40, "total": total}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if not self._ensure_state():
            return {"list": []}
        video_id = _txt(ids[0])
        if not video_id:
            return {"list": []}
        data = self._api("api/v1/app/play/movieDetails",
                         payload={"id": video_id, "source": 0, "typeId": "M17", "userId": self.userid})
        if not isinstance(data, dict) or not data:
            return {"list": []}
        d2 = self._api("api/v1/app/play/movieDesc",
                       payload={"id": video_id, "typeId": "M17"})
        if not isinstance(d2, dict):
            d2 = {}
        video = self._build_detail_data(video_id, data, d2)
        return {"list": [video]}

    def _build_detail_data(self, video_id, data, desc_data):
        currentplayerid = data.get("playerId", 0)
        episode_list = data.get("episodeList") or []
        movie_player_list = data.get("moviePlayerList") or []
        if self._is_short_drama(data, movie_player_list):
            play_urls, show = self._build_short_drama_playlist(video_id, movie_player_list, currentplayerid)
        else:
            play_urls, show = self._build_normal_playlist(video_id, episode_list, movie_player_list, currentplayerid)
        if not play_urls:
            show = [u"默认源"]
            play_urls = [u"第1集$1@0@" + video_id + u"@virtual"]
        classify = _txt(desc_data.get("classify", data.get("classify", "")))
        star = _txt(desc_data.get("star", desc_data.get("actor", "")))
        return {
            "vod_id": _txt(desc_data.get("id", video_id)),
            "vod_name": _txt(desc_data.get("name", data.get("name", u"未知影片"))),
            "vod_pic": _txt(desc_data.get("cover", data.get("cover", ""))),
            "vod_content": _clean_intro(desc_data.get("introduce", data.get("introduce", ""))),
            "vod_year": _txt(desc_data.get("year", data.get("year", ""))),
            "vod_area": _txt(desc_data.get("area", data.get("area", ""))),
            "vod_score": _txt(desc_data.get("score", data.get("score", ""))),
            "vod_actor": _tag_list(star),
            "vod_director": _txt(desc_data.get("director", data.get("director", ""))),
            "type_name": classify,
            "vod_type": _tag_list(classify),
            "vod_play_from": "$$$".join(show),
            "vod_play_url": "$$$".join(play_urls),
        }

    def _is_short_drama(self, data, player_list):
        type_id = _txt(data.get("typeId", ""))
        if type_id == "M16":
            return True
        type_name = _txt(data.get("typeName", "")) or _txt(data.get("classify", ""))
        if u"短剧" in type_name:
            return True
        short_drama_keywords = [u"合集", u"短剧", u"RO", u"分集"]
        for pl in player_list:
            if not isinstance(pl, dict):
                continue
            pl_name = _txt(pl.get("moviePlayerName", ""))
            for keyword in short_drama_keywords:
                if keyword in pl_name:
                    return True
        for pl in player_list:
            if not isinstance(pl, dict):
                continue
            try:
                episode_total = int(pl.get("episodeTotal", 0) or 0)
            except Exception:
                episode_total = 0
            if episode_total > 80:
                return True
        return False

    def _build_short_drama_playlist(self, video_id, player_list, current_id):
        play_urls = []
        show = []
        for pl in player_list:
            if not isinstance(pl, dict):
                continue
            pl_id = pl.get("id")
            try:
                episode_total = int(pl.get("episodeTotal", 0) or 0)
            except Exception:
                episode_total = 0
            if not episode_total:
                continue
            pl_name = _txt(pl.get("moviePlayerName", u"未知源"))
            pu = [u"第" + _txt(ep) + u"集$" + _txt(ep) + u"@" + _txt(pl_id) + u"@" + video_id + u"@virtual"
                  for ep in range(1, min(episode_total + 1, 500))]
            if pu:
                lines, shows = _chunk_lines(pu, pl_name)
                play_urls.extend(lines)
                show.extend(shows)
        return play_urls, show

    def _build_normal_playlist(self, video_id, episode_list, player_list, current_id):
        play_urls = []
        show = []
        if episode_list:
            current_source_name = u"默认源"
            for pl in player_list:
                if isinstance(pl, dict) and pl.get("id") == current_id:
                    current_source_name = _txt(pl.get("moviePlayerName", u"默认源"))
                    break
            play_url = []
            for idx, ep in enumerate(episode_list):
                if not isinstance(ep, dict):
                    continue
                ep_name = _txt(ep.get("episode", _txt(idx + 1)))
                play_url.append(ep_name + u"$" + video_id + u"@" + _txt(current_id) + u"@" + _txt(ep.get("id", "")) + u"@episode")
            if play_url:
                lines, shows = _chunk_lines(play_url, current_source_name)
                play_urls.extend(lines)
                show.extend(shows)
            for pl in player_list:
                if not isinstance(pl, dict):
                    continue
                pl_id = pl.get("id")
                if pl_id == current_id:
                    continue
                pl_name = _txt(pl.get("moviePlayerName", u"未知源"))
                if pl_name in show:
                    continue
                try:
                    ep_total = int(pl.get("episodeTotal", len(episode_list)) or 0)
                except Exception:
                    ep_total = 0
                if ep_total > 0:
                    pu = [u"第" + _txt(ep) + u"集$" + _txt(ep) + u"@" + _txt(pl_id) + u"@" + video_id + u"@virtual"
                          for ep in range(1, min(ep_total + 1, 200))]
                    if pu:
                        lines, shows = _chunk_lines(pu, pl_name)
                        play_urls.extend(lines)
                        show.extend(shows)
        else:
            for pl in player_list:
                if not isinstance(pl, dict):
                    continue
                pl_id = pl.get("id")
                try:
                    episode_total = int(pl.get("episodeTotal", 0) or 0)
                except Exception:
                    episode_total = 0
                if episode_total > 0:
                    pl_name = _txt(pl.get("moviePlayerName", u"默认源"))
                    pu = [u"第" + _txt(ep) + u"集$" + _txt(ep) + u"@" + _txt(pl_id) + u"@" + video_id + u"@virtual"
                          for ep in range(1, min(episode_total + 1, 200))]
                    if pu:
                        lines, shows = _chunk_lines(pu, pl_name)
                        play_urls.extend(lines)
                        show.extend(shows)
                        break
        return play_urls, show

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        try:
            parts = _txt(id).split("@")
            if len(parts) < 4:
                return {"jx": 0, "parse": 0, "url": "", "header": {}}
            param, playerid, param2, param3 = parts[0], parts[1], parts[2], parts[3]
            if param3 == "virtual":
                try:
                    ep_index = int(param) - 1
                    if ep_index < 0:
                        ep_index = 0
                except Exception:
                    ep_index = 0
                payload = {
                    "episodeIndex": str(ep_index),
                    "id": int(param2),
                    "playerId": playerid,
                    "source": 0,
                    "typeId": "M16",
                    "userId": self.userid,
                }
            else:
                payload = {
                    "episodeId": param2,
                    "id": param,
                    "playerId": playerid,
                    "source": 0,
                    "typeId": "M16",
                    "userId": self.userid,
                }
            if not self._ensure_state():
                return {"jx": 0, "parse": 0, "url": "", "header": {}}
            data = self._api("api/v1/app/play/movieDetails", payload=payload)
            if not isinstance(data, dict):
                return {"jx": 0, "parse": 0, "url": "", "header": {}}
            parse_url = _txt(data.get("url", ""))
            pid = data.get("playerId", playerid)
            if not parse_url:
                return {"jx": 0, "parse": 0, "url": "", "header": {}}
            url = ""
            try:
                ana = self._http_json("GET",
                    self.host.rstrip("/") + "/api/v1/app/play/analysisMovieUrl?playerUrl="
                    + _quote(parse_url, "") + "&playerId=" + _quote(pid, ""),
                    headers=self._headers())
                if isinstance(ana, dict):
                    url = _txt(ana.get("data", ""))
            except Exception:
                url = ""
            if not url:
                # 解析接口无返回时回退解析地址本身（若已是直链则可播）
                if parse_url.startswith("http") and (".m3u8" in parse_url or ".mp4" in parse_url):
                    url = parse_url
            return {
                "jx": 0,
                "parse": 0,
                "url": url,
                "header": {
                    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 13_2_3 like Mac OS X) "
                                  "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.0.3 "
                                  "Mobile/15E148 Safari/604.1",
                },
            }
        except Exception:
            return {"jx": 0, "parse": 0, "url": "", "header": {}}
