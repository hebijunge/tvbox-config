# -*- coding: utf-8 -*-
"""Internet Archive 公版影视 (合法公开资源)
仅访问 archive.org 公开 API: advancedsearch + metadata + download。
集合由配置 ext 传入: feature_films / prelinger / classic_tv
"""
import json
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本地测试兜底
    class BaseSpider(object):
        pass

BASE = "https://archive.org"
UA = {"User-Agent": "Mozilla/5.0 (TVBox Archive Spider)"}
CLASSES = [
    {"type_id": "feature_films", "type_name": "公版电影"},
    {"type_id": "prelinger", "type_name": "Prelinger档案"},
    {"type_id": "classic_tv", "type_name": "经典电视"},
    {"type_id": "animationandcartoons", "type_name": "经典动画"},
]


def _get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def _search(query, page=1, rows=24):
    params = [
        ("q", query),
        ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "year"),
        ("fl[]", "description"), ("sort[]", "downloads desc"),
        ("rows", str(rows)), ("page", str(page)), ("output", "json"),
    ]
    url = BASE + "/advancedsearch.php?" + urllib.parse.urlencode(params)
    data = _get_json(url)
    resp = data.get("response", {})
    docs = resp.get("docs", [])
    out = []
    for d in docs:
        ident = d.get("identifier")
        if not ident:
            continue
        title = d.get("title") or ident
        if isinstance(title, list):
            title = title[0] if title else ident
        out.append({
            "vod_id": ident,
            "vod_name": str(title),
            "vod_pic": BASE + "/services/img/" + urllib.parse.quote(str(ident)),
            "vod_remarks": str(d.get("year") or ""),
        })
    total = resp.get("numFound", len(out))
    return out, total


class Spider(BaseSpider):
    def __init__(self):
        self.collection = "feature_films"

    def getName(self):
        return "Archive公版影视"

    def init(self, extend=""):
        ext = (extend or "").strip()
        if ext:
            self.collection = ext

    def homeContent(self, filter):
        return {"class": CLASSES, "filters": {}}

    def homeVideoContent(self):
        try:
            lst, _ = _search(
                "collection:(%s) AND mediatype:(movies) AND format:(h.264)" % self.collection, 1, 24)
        except Exception:
            lst = []
        return {"list": lst}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg or 1)
        coll = tid or self.collection
        try:
            lst, total = _search(
                "collection:(%s) AND mediatype:(movies) AND format:(h.264)" % coll, page, 24)
        except Exception:
            lst, total = [], 0
        pagecount = max(1, (total + 23) // 24)
        return {"list": lst, "page": page, "pagecount": pagecount,
                "limit": 24, "total": total}

    def detailContent(self, ids):
        ident = ids[0] if ids else ""
        try:
            data = _get_json(BASE + "/metadata/" + urllib.parse.quote(str(ident)))
        except Exception:
            return {"list": []}
        meta = data.get("metadata", {})
        title = meta.get("title") or ident
        if isinstance(title, list):
            title = title[0] if title else ident
        desc = meta.get("description") or ""
        if isinstance(desc, list):
            desc = " ".join(str(x) for x in desc)
        files = []
        for f in data.get("files", []):
            name = f.get("name", "")
            low = name.lower()
            if low.endswith((".mp4", ".m4v", ".webm", ".ogv", ".mkv", ".mov", ".mpg", ".mpeg")):
                try:
                    size = int(f.get("size") or 0)
                except Exception:
                    size = 0
                prio = 2 if low.endswith((".mp4", ".m4v")) else 1
                files.append((prio, size, name))
        files.sort(reverse=True)
        plays = []
        for prio, size, name in files[:20]:
            label = name.rsplit(".", 1)[0][-40:] or "播放"
            label = label.replace("#", " ").replace("$", " ")
            url = BASE + "/download/%s/%s" % (
                urllib.parse.quote(str(ident)), urllib.parse.quote(name))
            plays.append("%s$%s" % (label, url))
        if not plays:
            return {"list": []}
        return {"list": [{
            "vod_id": ident,
            "vod_name": str(title),
            "vod_pic": BASE + "/services/img/" + urllib.parse.quote(str(ident)),
            "vod_remarks": str(meta.get("year") or meta.get("date") or ""),
            "vod_content": str(desc)[:1000],
            "vod_play_from": "Archive",
            "vod_play_url": "#".join(plays),
        }]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg or 1)
        q = 'title:(%s) AND collection:(%s) AND mediatype:(movies) AND format:(h.264)' % (
            key, self.collection)
        try:
            lst, total = _search(q, page, 24)
        except Exception:
            lst, total = [], 0
        return {"list": lst, "page": page,
                "pagecount": max(1, (total + 23) // 24), "limit": 24, "total": total}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "playUrl": "", "url": id,
                "header": {"User-Agent": UA["User-Agent"]}}

    def localProxy(self, params):
        return None

    def destroy(self):
        pass
