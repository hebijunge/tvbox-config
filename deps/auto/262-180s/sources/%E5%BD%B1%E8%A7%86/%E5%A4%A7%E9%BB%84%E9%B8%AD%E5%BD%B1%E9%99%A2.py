# -*- coding: utf-8 -*-
# 大黄鸭影院专用爬虫插件 | 基于 OK影视 base.spider.Spider
# 逆向来源：大黄鸭影院 APP v0.33.5 (com.meoo.app.a86458c3d834)
# 数据后端：Supabase (PostgREST)，静态逆向 Hermes bundle 得到 apikey 与接口结构
import re
import json
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
requests.packages.urllib3.disable_warnings()

from base.spider import Spider


class Spider(Spider):
    # ========== 插件基础配置 ==========
    def getName(self):
        return "大黄鸭影院"

    def init(self, extend=""):
        super().init(extend)
        # 后端 REST 地址与 anon key（静态逆向自 APP bundle）
        self.api = "https://zwysjt286ehdp3vc.database.meoo.xyz/rest/v1"
        self.apikey = (
            "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9."
            "eyJpc3MiOiJzdXBhYmFzZSIsInJvbGUiOiJhbm9uIiwiaWF0IjoxNzk1NDI5MTM0LCJleHAiOjEzMzA2MDY5MTM0fQ."
            "WWD42VQj9Y9t-Ruh53XCwlhjKPEqXtINJZyFlhNu2bo"
        )
        self.headers = {
            "apikey": self.apikey,
            "Authorization": "Bearer " + self.apikey,
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Mobile Safari/537.36",
        }
        self.page_size = 60
        self.sess = requests.Session()
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
        self.sess.mount("https://", HTTPAdapter(max_retries=retry))
        self.sess.mount("http://", HTTPAdapter(max_retries=retry))
        # 一级分类缓存
        self._cats = None

    # ========== 通用请求 ==========
    def fetch(self, url, params=None, headers=None, timeout=15):
        try:
            h = dict(self.headers)
            if headers:
                h.update(headers)
            return self.sess.get(url, params=params, headers=h, timeout=timeout, verify=False)
        except Exception:
            return None

    def _api(self, table, params=None, prefer=None):
        """查询 PostgREST 表，返回 JSON 列表"""
        h = {}
        if prefer:
            h["Prefer"] = prefer
        res = self.fetch("%s/%s" % (self.api, table), params=params, headers=h)
        if res is not None and res.ok:
            try:
                return res.json()
            except Exception:
                return []
        return []

    def _total(self, table, params=None):
        """用 Prefer: count=exact 获取精确总数"""
        h = {"Prefer": "count=exact"}
        res = self.fetch("%s/%s" % (self.api, table), params=params, headers=h)
        if res is not None and "content-range" in res.headers:
            try:
                return int(res.headers["content-range"].split("/")[-1])
            except Exception:
                return 0
        return 0

    # ========== 分类 ==========
    def _load_cats(self):
        if self._cats is not None:
            return self._cats
        rows = self._api("video_categories", {"select": "kind,name,parent_name,sort_order", "order": "sort_order.asc", "limit": 500})
        tops, subs = [], {}
        for r in rows or []:
            if r.get("kind") == "top" and r.get("name"):
                tops.append(r["name"])
            elif r.get("kind") == "sub" and r.get("name") and r.get("parent_name"):
                subs.setdefault(r["parent_name"], []).append(r["name"])
        self._cats = {"tops": tops, "subs": subs}
        return self._cats

    def homeContent(self, filter):
        cats = self._load_cats()
        cate_list = [{"type_name": name, "type_id": name} for name in cats["tops"]]
        if not cate_list:  # 兜底
            cate_list = [
                {"type_name": "电影", "type_id": "电影"},
                {"type_name": "电视剧", "type_id": "电视剧"},
                {"type_name": "动漫", "type_id": "动漫"},
                {"type_name": "综艺", "type_id": "综艺"},
                {"type_name": "短剧", "type_id": "短剧"},
                {"type_name": "体育", "type_id": "体育"},
            ]
        # 为每个一级分类提供二级筛选
        filters = {}
        for top, subs in cats["subs"].items():
            if subs:
                filters[top] = [{"key": "sub", "name": "类型", "value": [{"v": s, "n": s} for s in subs]}]
        return {"class": cate_list, "filters": filters}

    def homeVideoContent(self):
        res = self._api("videos", {
            "select": "id,title,pic,remarks,top_type,sub_type,year",
            "order": "updated_at.desc", "limit": 24,
        })
        return {"list": self._to_videos(res or [])}

    # ========== 列表字段映射 ==========
    def _to_videos(self, rows):
        out = []
        for r in rows:
            vid = r.get("id")
            if not vid:
                continue
            out.append({
                "vod_id": vid,
                "vod_name": r.get("title") or "",
                "vod_pic": r.get("pic") or "",
                "vod_remarks": r.get("remarks") or r.get("sub_type") or r.get("year") or "",
                "style": {"type": "rect", "ratio": 0.75},
            })
        return out

    # ========== 分类列表 ==========
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        size = self.page_size
        offset = (pg - 1) * size
        params = {
            "select": "id,title,pic,remarks,top_type,sub_type,year",
            "order": "updated_at.desc",
            "limit": size,
            "offset": offset,
        }
        if tid:
            params["top_type"] = "eq." + tid
        # 二级分类筛选
        if isinstance(extend, dict):
            sub = extend.get("sub") or ""
            if sub:
                params["sub_type"] = "eq." + sub
        res = self._api("videos", params)
        total = self._total("videos", {k: v for k, v in params.items() if k in ("top_type", "sub_type")})
        pagecount = max(1, (total + size - 1) // size)
        return {
            "list": self._to_videos(res or []),
            "page": pg,
            "pagecount": pagecount,
            "limit": size,
            "total": total,
        }

    # ========== 搜索 ==========
    def searchContent(self, key, quick, pg=1):
        pg = int(pg) if str(pg).isdigit() else 1
        size = self.page_size
        offset = (pg - 1) * size
        kw = re.sub(r"[,*()\\]", " ", key).strip()
        params = {
            "select": "id,title,pic,remarks,top_type,sub_type,year",
            "or": "(title.ilike.*%s*,normalized_title.ilike.*%s*)" % (kw, kw),
            "order": "updated_at.desc",
            "limit": size,
            "offset": offset,
        }
        res = self._api("videos", params)
        total = self._total("videos", {"or": params["or"]})
        pagecount = max(1, (total + size - 1) // size)
        lst = self._to_videos(res or [])
        for v in lst:
            v["vod_remarks"] = v.get("vod_remarks") or "搜索"
        return {"list": lst, "page": pg, "pagecount": pagecount, "limit": size, "total": total}

    # ========== 详情 ==========
    def detailContent(self, ids):
        vid = ids[0] if ids else ""
        if not vid:
            return {"list": [{"vod_name": "视频ID为空"}]}
        vids = self._api("videos", {"select": "*", "id": "eq." + vid, "limit": 1})
        if not vids:
            return {"list": [{"vod_id": vid, "vod_name": "未找到该视频"}]}
        v = vids[0]
        sources = self._api("video_sources", {"select": "site_name,play_from", "video_id": "eq." + vid}) or []

        play_from_list = []   # 线路名
        play_url_list = []    # 每线路: 集名$url#集名$url
        for src in sources:
            for line in (src.get("play_from") or []):
                frm = line.get("from") or "default"
                eps = line.get("episodes") or []
                if not eps:
                    continue
                # 线路名带站点前缀，避免重复
                label = "%s-%s" % (src.get("site_name") or "资源", frm)
                segs = []
                for e in eps:
                    u = e.get("url") or ""
                    n = e.get("name") or "播放"
                    if u:
                        segs.append("%s$%s" % (n, u))
                if segs:
                    play_from_list.append(label)
                    play_url_list.append("#".join(segs))

        vod_play_from = "$$$".join(play_from_list)
        vod_play_url = "$$$".join(play_url_list)
        detail = {
            "vod_id": vid,
            "vod_name": v.get("title") or "",
            "vod_pic": v.get("pic") or "",
            "type_name": v.get("top_type") or v.get("type_name") or "",
            "year": v.get("year") or "",
            "vod_remarks": v.get("remarks") or v.get("sub_type") or "",
            "vod_content": v.get("vod_content") or v.get("blurb") or "",
            "vod_director": v.get("director") or "",
            "vod_actor": v.get("actor") or "",
            "vod_play_from": vod_play_from,
            "vod_play_url": vod_play_url,
        }
        return {"list": [detail]}

    # ========== 播放解析 ==========
    def playerContent(self, flag, id, vipFlags):
        url = id.split("$")[-1] if "$" in id else id
        if not url:
            return {"parse": 0, "url": "", "header": self.headers}
        # m3u8/mp4 直链无需二次解析
        if re.search(r"\.m3u8(\?|$)", url) or re.search(r"\.(mp4|flv)(\?|$)", url):
            return {"parse": 0, "url": url, "header": self.headers}
        # player/yun 跳转页：尝试从 HTML 中提取真实 m3u8
        res = self.fetch(url, headers={"Referer": url})
        if res is not None and res.ok:
            html = res.text
            m = re.search(r"(https?://[^\s\"']+\.m3u8[^\s\"']*)", html)
            if m:
                return {"parse": 0, "url": m.group(1).replace("\\/", "/"), "header": self.headers}
            m = re.search(r"(?:var\s+)?(?:playUrl|videoUrl|m3u8)\s*[:=]\s*[\"']([^\"']+)[\"']", html)
            if m:
                return {"parse": 0, "url": m.group(1), "header": self.headers}
        # 无法解析则交给播放器 parse=1 二次解析
        return {"parse": 1, "url": url, "header": self.headers}

    # ========== 其他 ==========
    def isVideoFormat(self, url):
        return super().isVideoFormat(url)

    def manualVideoCheck(self):
        return super().manualVideoCheck()

    def destroy(self):
        try:
            self.sess.close()
        except Exception:
            pass
