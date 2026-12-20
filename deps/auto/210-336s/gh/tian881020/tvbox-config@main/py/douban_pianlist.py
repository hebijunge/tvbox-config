# -*- coding: utf-8 -*-
"""[影视]豆瓣片单 自写源（片单公开重写，2026-12-21）。

原站性质：DouDou 为豆瓣热播/片单推荐站，本身不提供正片播放，
点选后靠壳切源搜索。本源按公开接口自写：
  片单分类 豆瓣移动站公开接口 m.douban.com/rexxar/api/v2/subject_collection/{id}/items
  搜索     m.douban.com/rexxar/api/v2/search（subjects）
  详情     m.douban.com/rexxar/api/v2/{movie|tv}/{id} 取简介/评分
  播放     详情页列 B站公开搜索到的该片预告片/花絮（api.bilibili.com 公开接口，
           playurl platform=html5 直链 parse=0）；正片请用壳内切源搜索片名。
规矩：首页快照秒开、移动UA、超时 connect 5s/read 12s、失败显因不空白。
未复制原仓代码，未使用任何密钥/token。
"""
import html as _html
import re
import sys

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append("..")
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object

UA = ("Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")

CATS = [
    ("movie_showing", "正在热映"),
    ("movie_hot_gaia", "热门电影"),
    ("movie_weekly_best", "一周口碑榜"),
    ("tv_hot", "热门剧集"),
    ("tv_domestic", "国产剧"),
    ("tv_american", "美剧"),
    ("tv_japanese", "日剧"),
    ("tv_korean", "韩剧"),
    ("tv_animation", "动漫"),
    ("show_hot", "热门综艺"),
    ("movie_top250", "电影Top250"),
]

# 2026-12-21 热门电影快照（首页秒开，分类页实时拉取）
SNAPSHOT = [
    {"vod_id": "db:movie:37854570", "vod_name": "以他人之名", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2938352566.jpg", "vod_remarks": "豆瓣8.5 2026"},
    {"vod_id": "db:movie:37154591", "vod_name": "泥面人", "vod_pic": "https://img2.doubanio.com/view/photo/m_ratio_poster/public/p2937582871.jpg", "vod_remarks": "豆瓣7.5 2026"},
    {"vod_id": "db:movie:37425898", "vod_name": "冷藏", "vod_pic": "https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2932201020.jpg", "vod_remarks": "豆瓣6.4 2026"},
    {"vod_id": "db:movie:37077011", "vod_name": "温柔以待", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2937251914.jpg", "vod_remarks": "豆瓣7.2 2026"},
    {"vod_id": "db:movie:38613270", "vod_name": "蝙蝠侠：骑士陨落 第二部", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2938325755.jpg", "vod_remarks": "豆瓣7.2 2026"},
    {"vod_id": "db:movie:37168181", "vod_name": "峡湾", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2935830446.jpg", "vod_remarks": "豆瓣8.0 2026"},
    {"vod_id": "db:movie:36847425", "vod_name": "可能的爱", "vod_pic": "https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2935488630.jpg", "vod_remarks": "豆瓣8.6 2026"},
    {"vod_id": "db:movie:37824195", "vod_name": "疯了！我女友是女性主义者", "vod_pic": "https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2937986758.jpg", "vod_remarks": "豆瓣6.8 2026"},
    {"vod_id": "db:movie:37487816", "vod_name": "故土", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2935691855.jpg", "vod_remarks": "豆瓣7.6 2026"},
    {"vod_id": "db:movie:36618556", "vod_name": "编个丈夫", "vod_pic": "https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2937802985.jpg", "vod_remarks": "豆瓣7.4 2026"},
    {"vod_id": "db:movie:35524329", "vod_name": "戴高乐之战：淬炼时代", "vod_pic": "https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2938023287.jpg", "vod_remarks": "豆瓣7.7 2026"},
    {"vod_id": "db:movie:37215318", "vod_name": "黑球", "vod_pic": "https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2936994837.jpg", "vod_remarks": "豆瓣8.7 2026"},
]


class Spider(_BaseSpider):
    def __init__(self):
        self._cache = {i["vod_id"]: dict(i) for i in SNAPSHOT}

    def getName(self):
        return "[影视]豆瓣片单"

    def getDependence(self):
        return []

    def init(self, extend=""):
        pass

    def destroy(self):
        pass

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|aac)(\?|$)", url or "", re.I))

    def action(self, action=""):
        return ""

    def localProxy(self, param=None):
        return [404, "text/plain", b"not found", {}]

    def homeVideoContent(self):
        return {"list": [dict(i) for i in SNAPSHOT]}

    def homeContent(self, filter=None):
        return {
            "class": [{"type_id": c[0], "type_name": c[1]} for c in CATS],
            "filters": {},
            "list": [dict(i) for i in SNAPSHOT],
        }

    # ---------- 工具 ----------
    def _get_json(self, url, referer, params=None):
        if requests is None:
            raise RuntimeError("缺少requests")
        r = requests.get(url, headers={"User-Agent": UA, "Referer": referer},
                         params=params, timeout=(5, 12))
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        return r.json()

    @staticmethod
    def _err(e):
        return {"page": 1, "pagecount": 1, "limit": 1, "total": 1,
                "list": [{"vod_id": "error", "vod_name": "加载失败",
                          "vod_pic": "", "vod_remarks": str(e)[:100]}]}

    @staticmethod
    def _id(ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        return str(ids or "")

    def _item(self, it):
        rating = (it.get("rating") or {}).get("value") or ""
        remarks = " ".join(x for x in [
            ("豆瓣%s" % rating) if rating else "",
            str(it.get("year") or "")] if x)
        cover = it.get("cover") or {}
        pic = cover.get("url", "") if isinstance(cover, dict) else ""
        pic = pic or (it.get("cover_url", "") or "").split("?")[0]
        item = {"vod_id": "db:%s:%s" % (it.get("type") or "movie", it.get("id")),
                "vod_name": it.get("title") or "",
                "vod_pic": pic, "vod_remarks": remarks}
        self._cache[item["vod_id"]] = dict(item)
        return item

    # ---------- 五接口 ----------
    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = max(1, int(pg))
            d = self._get_json(
                "https://m.douban.com/rexxar/api/v2/subject_collection/%s/items" % tid,
                "https://m.douban.com/movie/",
                {"os": "ios", "start": (pg - 1) * 20, "count": 20})
            items = [self._item(it) for it in d.get("subject_collection_items") or []]
            if not items:
                raise RuntimeError("该片单暂无数据")
            total = int(d.get("total") or len(items))
            return {"page": pg, "pagecount": max(pg, (total + 19) // 20),
                    "limit": len(items), "total": total, "list": items}
        except Exception as e:
            return self._err(e)

    def searchContent(self, key, quick=False, pg="1"):
        try:
            d = self._get_json("https://m.douban.com/rexxar/api/v2/search",
                               "https://m.douban.com/movie/",
                               {"q": key, "type": "movie", "count": 20})
            items = []
            for it in (d.get("subjects") or {}).get("items") or []:
                t = it.get("target") or {}
                if it.get("target_type") not in ("movie", "tv") or not t.get("id"):
                    continue
                t = dict(t)
                t["type"] = it.get("target_type")
                items.append(self._item(t))
            if not items:
                raise RuntimeError("豆瓣未搜到「%s」" % key)
            return {"page": 1, "pagecount": 1, "limit": len(items),
                    "total": len(items), "list": items}
        except Exception as e:
            return self._err(e)

    def detailContent(self, ids):
        vid = self._id(ids)
        cached = self._cache.get(vid, {})
        name, pic, content = cached.get("vod_name", ""), cached.get("vod_pic", ""), ""
        m = re.match(r"db:(movie|tv):(\d+)$", vid)
        if m:
            try:
                d = self._get_json(
                    "https://m.douban.com/rexxar/api/v2/%s/%s" % (m.group(1), m.group(2)),
                    "https://m.douban.com/movie/", {"os": "ios"})
                name = d.get("title") or name
                pic = (d.get("cover_url") or pic)
                rating = (d.get("rating") or {}).get("value") or ""
                intro = d.get("intro") or ""
                content = ("豆瓣评分 %s。%s 正片请在壳内切源搜索片名观看；"
                           "下方为预告片/花絮。" % (rating, intro)) if rating else intro
            except Exception:
                pass  # 详情接口失败仍用缓存片名继续找预告
        eps, err = [], ""
        if name:
            try:
                eps = self._trailers(name)
            except Exception as e:
                err = str(e)[:80]
        if not eps:
            reason = err or "未找到预告片"
            eps = [("加载失败:%s(正片请切源搜片名)" % reason, "error")]
        return {"list": [{
            "vod_id": vid, "vod_name": name or vid, "vod_pic": pic,
            "vod_remarks": cached.get("vod_remarks", ""),
            "vod_content": content,
            "vod_play_from": "预告片(B站)",
            "vod_play_url": "#".join("%s$%s" % (n.replace("#", " ").replace("$", " "), i)
                                     for n, i in eps),
        }]}

    def _trailers(self, name):
        d = self._get_json("https://api.bilibili.com/x/web-interface/search/all/v2",
                           "https://search.bilibili.com/",
                           {"keyword": name + " 预告片", "page": 1})
        if d.get("code") != 0:
            raise RuntimeError("B站接口 code=%s %s" % (d.get("code"), d.get("message", "")))
        vids = []
        for sec in (d.get("data") or {}).get("result", []):
            if sec.get("result_type") == "video":
                vids = sec.get("data") or []
        eps = []
        for v in vids[:10]:
            title = _html.unescape(re.sub(r"<[^>]+>", "", v.get("title", "")))[:60]
            eps.append((title or "预告片", "bili:%s" % v.get("aid")))
        if not eps:
            raise RuntimeError("B站未搜到预告片")
        return eps

    def playerContent(self, flag, id, vipFlags=None):
        pid = self._id(id)
        try:
            m = re.match(r"bili:(\d+)$", pid)
            if not m:
                raise RuntimeError("无播放地址(正片请切源搜片名)")
            aid = m.group(1)
            d = self._get_json("https://api.bilibili.com/x/player/pagelist",
                               "https://www.bilibili.com/", {"aid": aid})
            pages = d.get("data") or []
            if d.get("code") != 0 or not pages:
                raise RuntimeError("B站分P接口 code=%s" % d.get("code"))
            cid = pages[0]["cid"]
            d = self._get_json("https://api.bilibili.com/x/player/playurl",
                               "https://www.bilibili.com/",
                               {"avid": aid, "cid": cid, "qn": 64, "fnval": 1,
                                "platform": "html5", "high_quality": 1})
            durl = (d.get("data") or {}).get("durl") or []
            url = durl[0].get("url", "") if durl else ""
            if not url:
                raise RuntimeError("B站未返回播放地址 code=%s" % d.get("code"))
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": "https://www.bilibili.com/"}}
        except Exception as e:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "播放失败:%s" % str(e)[:100]}
