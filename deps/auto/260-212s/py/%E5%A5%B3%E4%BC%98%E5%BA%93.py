import base64
import zlib
import json
# -*- coding: utf-8 -*-
# 女优库 (avporn.co) OK壳 py 源 — 游客免费播放，同源 JSON API
import re, json, time, gzip, zlib, base64
import urllib.parse, urllib.request, urllib.error
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider  # noqa
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://avporn.co"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
PAGE = 20
BAD = re.compile(r"萝莉|少女|学生|女子高生|女高|JK|teen|loli|step|スク水|未成年|幼|乱伦|偷拍", re.I)
SKIP_CAT = {14, 41, 59}  # 家庭乱伦/偷拍/AI换脸 不进壳
SORT_V = [{"n": "最新", "v": "latest"}, {"n": "最热", "v": "popular"}, {"n": "月榜", "v": "monthly_popular"}]
# 分类快照兜底 (2026-12-15 实测), tree 接口抖动时秒出
SNAP = [
    (1, "日本AV", [(3, "无码影片"), (4, "中文字幕"), (5, "素人"), (6, "剧情"), (7, "人妻熟女"),
                   (8, "制服"), (9, "职场OL"), (10, "角色扮演"), (11, "调教SM"), (12, "成人综艺"),
                   (13, "魔镜号"), (31, "NTR"), (42, "多人运动")]),
    (2, "国产精选", [(38, "素人原创"), (35, "国产自拍"), (40, "探花系列"), (46, "麻豆传媒"),
                     (48, "糖心vlog"), (36, "情侣自拍"), (37, "网红主播"), (60, "三级片"),
                     (39, "剧情"), (49, "蜜桃传媒"), (50, "星空传媒"), (51, "天美传媒"),
                     (52, "香蕉视频"), (53, "果冻传媒"), (54, "杏吧原版"), (55, "精东影业")]),
]


def _hms(sec):
    try:
        sec = int(sec or 0)
    except Exception:
        return ""
    if sec <= 0:
        return ""
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Encoding": "gzip, deflate",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self.sess = None
        self._cache = {}
        self._tree = None
        self._tree_t = 0

    def getName(self):
        return "女优库"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend:
            s = str(extend).strip()
            if s.startswith("{"):
                try:
                    ext = json.loads(s)
                except Exception:
                    ext = {}
            elif "." in s and "=" not in s:
                ext = {"host": s}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        if requests is not None:
            try:
                self.sess = requests.Session()
                self.sess.headers.update(self.headers)
                self.sess.trust_env = False
            except Exception:
                self.sess = None
        return True

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    # ---------- 网络: 单请求5s, 总时限由调用方 deadline 控制 ----------
    def _get(self, path, params=None, deadline=None):
        url = self.host + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None
            try:
                if self.sess is not None:
                    try:
                        r = self.sess.get(url, timeout=left, verify=False)
                        if r.status_code == 200:
                            return r.text
                    except Exception:
                        pass  # requests 挂了降级 urllib 再试
                if True:
                    req = urllib.request.Request(url, headers=self.headers)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        enc = (resp.headers.get("Content-Encoding") or "").lower()
                        if "gzip" in enc:
                            raw = gzip.decompress(raw)
                        elif "deflate" in enc:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        return raw.decode("utf-8", "ignore")
            except Exception:
                pass
            if not deadline or time.time() + 0.4 >= deadline:
                return None
            time.sleep(0.3)

    def _api(self, path, params=None, deadline=None):
        txt = self._get("/api/v1" + path, params, deadline)
        if not txt:
            return None
        try:
            j = json.loads(txt)
        except Exception:
            return None
        if not isinstance(j, dict) or not j.get("success"):
            return None
        return j.get("data")

    def _cached(self, key, ttl, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        if val:  # 失败不缓存
            if len(self._cache) > 300:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fix(self, u):
        u = str(u or "").strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _bad(self, *texts):
        return bool(BAD.search(" ".join(str(t or "") for t in texts)))

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + why, "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    # ---------- 分类 ----------
    def _tree_data(self):
        if self._tree and time.time() - self._tree_t < 1800:
            return self._tree
        if not self._tree:
            # 首屏先出快照, 后台拉真树覆盖, 不干等抖动的 tree 接口
            self._tree, self._tree_t = SNAP, time.time() - 1500
            try:
                import threading
                threading.Thread(target=self._tree_refresh, daemon=True).start()
            except Exception:
                pass
            return self._tree
        return self._tree_refresh()

    def _tree_refresh(self):
        data = self._api("/category/tree", deadline=time.time() + 10)
        roots = []
        if isinstance(data, list):
            for r in data:
                if not isinstance(r, dict) or r.get("id") in SKIP_CAT:
                    continue
                kids = [(c["id"], c.get("categoryName") or "") for c in (r.get("children") or [])
                        if isinstance(c, dict) and c.get("id") not in SKIP_CAT
                        and not self._bad(c.get("categoryName"))]
                roots.append((r["id"], r.get("categoryName") or "", kids))
        if not roots:
            roots = SNAP
        self._tree, self._tree_t = roots, time.time()
        return roots

    def homeContent(self, filter=False):
        classes, filters = [], {}
        for rid, rname, kids in self._tree_data():
            if rid in (43, 58, 45):
                continue
            classes.append({"type_id": "cat:%s" % rid, "type_name": rname})
            filters["cat:%s" % rid] = [
                {"key": "cat", "name": "子分类",
                 "value": [{"n": "全部", "v": ""}] + [{"n": n, "v": str(i)} for i, n in kids]},
                {"key": "sort", "name": "排序", "value": SORT_V}]
            for cid, cname in kids:
                classes.append({"type_id": "cat:%s" % cid, "type_name": "%s·%s" % (rname, cname)})
                filters["cat:%s" % cid] = [{"key": "sort", "name": "排序", "value": SORT_V}]
        classes += [{"type_id": "short", "type_name": "短视频"},
                    {"type_id": "pmv", "type_name": "PMV混剪"},
                    {"type_id": "drama", "type_name": "短剧"},
                    {"type_id": "actress", "type_name": "女优库"},
                    {"type_id": "rank", "type_name": "女优排行"}]
        filters["short"] = [{"key": "sort", "name": "排序", "value": SORT_V}]
        filters["pmv"] = [{"key": "sort", "name": "排序", "value": SORT_V}]
        filters["drama"] = [{"key": "sort", "name": "排序", "value": [
            {"n": "最新", "v": "latest"}, {"n": "最热", "v": "popular"},
            {"n": "收藏", "v": "favorite"}, {"n": "评分", "v": "score"}]}]
        filters["actress"] = [{"key": "sort", "name": "排序", "value": [
            {"n": "人气", "v": "popularity"}, {"n": "作品数", "v": "workCount"}, {"n": "最新", "v": "newest"}]}]
        filters["rank"] = [{"key": "rank", "name": "榜单", "value": [
            {"n": "热门榜", "v": "hot"}, {"n": "新人榜", "v": "newcomer"}]}]
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        dl = time.time() + 12
        data = self._api("/homepage", deadline=dl)
        items, seen = [], set()
        if isinstance(data, dict):
            hp = data.get("homepage") if isinstance(data.get("homepage"), dict) else data
            for key in ("heroVideos", "popularVideos", "recentVideos", "monthlyHotVideos"):
                for v in hp.get(key) or []:
                    it = self._vod(v)
                    if it and it["vod_id"] not in seen:
                        seen.add(it["vod_id"])
                        items.append(it)
        if not items:
            # homepage 接口抖动时用最新列表兜底，不空白
            data = self._api("/video/list", {"categoryIds": 1, "sort": "latest",
                                             "page": 1, "size": PAGE},
                             deadline=time.time() + 12)
            box = (data or {}).get("videos") or {}
            items = [self._vod(v) for v in box.get("items") or []]
            items = [i for i in items if i]
        return {"list": items or [self._fail()]}

    # ---------- 条目 ----------
    def _actors(self, v):
        names = []
        for a in v.get("actresses") or []:
            n = (a.get("nameZh") or a.get("name") or "") if isinstance(a, dict) else str(a)
            if str(n).strip():
                names.append(str(n).strip())
        return " / ".join(names)

    def _vod(self, v):
        if not isinstance(v, dict) or v.get("id") in (None, ""):
            return {}
        title = str(v.get("title") or v.get("code") or v.get("id")).strip()
        tags = [str(t.get("name") if isinstance(t, dict) else t)
                for t in (v.get("tags") or v.get("tagNames") or [])]
        if self._bad(title, " ".join(tags), v.get("categoryName")):
            return {}
        attrs = [str(a.get("attrName")) for a in (v.get("attributes") or [])
                 if isinstance(a, dict) and a.get("attrName")]
        extra = []
        if v.get("code"):
            extra.append("番号: %s" % v["code"])
        if self._actors(v):
            extra.append("女优: %s" % self._actors(v))
        if v.get("studio"):
            extra.append("片商: %s" % v["studio"])
        if v.get("releaseDate"):
            extra.append("发行: %s" % v["releaseDate"])
        if tags:
            extra.append("标签: %s" % "、".join(tags[:20]))
        return {"vod_id": str(v["id"]), "vod_name": title,
                "vod_pic": self._fix(v.get("coverUrl")),
                "vod_remarks": " ".join(attrs[:3]) or _hms(v.get("durationSeconds")) or "HD",
                "vod_actor": self._actors(v), "vod_director": str(v.get("studio") or ""),
                "vod_year": str(v.get("releaseYear") or ""),
                "vod_content": ((str(v.get("description") or "") + "\n\n" + "\n".join(extra)).strip())[:3000]}

    def _vod_short(self, v):
        if not isinstance(v, dict) or v.get("id") in (None, "") or self._bad(v.get("title")):
            return {}
        return {"vod_id": "sv:%s" % v["id"], "vod_name": str(v.get("title") or ""),
                "vod_pic": self._fix(v.get("coverUrl")),
                "vod_remarks": _hms(v.get("durationSeconds")) or "短视频"}

    def _vod_actress(self, a):
        if not isinstance(a, dict) or a.get("id") in (None, ""):
            return {}
        wc = a.get("workCount")
        return {"vod_id": "ac:%s" % a["id"],
                "vod_name": str(a.get("nameZh") or a.get("name") or ""),
                "vod_pic": self._fix(a.get("coverUrl") or a.get("avatarUrl") or a.get("sourceImageUrl")),
                "vod_remarks": ("%s部" % wc) if wc not in (None, "") else "",
                "vod_actor": str(a.get("nameZh") or "")}

    def _vod_drama(self, d):
        if not isinstance(d, dict) or d.get("id") in (None, "") or self._bad(d.get("title")):
            return {}
        total, upd = d.get("totalEpisodes") or 0, d.get("updatedEpisodes") or d.get("totalEpisodes") or 0
        return {"vod_id": "dr:%s" % d["id"], "vod_name": str(d.get("title") or ""),
                "vod_pic": self._fix(d.get("coverUrl")),
                "vod_remarks": ("%s/%s集" % (upd, total)) if total else "短剧"}

    def _page(self, items, pg, total):
        items = [i for i in items if i]
        try:
            total = int(total or 0)
        except Exception:
            total = 0
        return {"list": items or [self._fail()], "page": pg,
                "pagecount": max(1, -(-total // PAGE)) if total else 1,
                "limit": PAGE, "total": total}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "").strip()
        ext = extend if isinstance(extend, dict) else {}
        dl = time.time() + 12
        try:
            if tid.startswith("cat:"):
                cid = tid[4:]
                sub = str(ext.get("cat") or "").strip()
                if sub.isdigit():
                    cid = sub
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "monthly_popular") else "latest"
                data = self._api("/video/list", {"categoryIds": cid, "sort": sort, "page": pg, "size": PAGE}, dl)
                box = (data or {}).get("videos") or {}
                return self._page([self._vod(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid in ("short", "pmv"):
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "monthly_popular") else "latest"
                data = self._api("/short-video/list",
                                 {"categoryIds": 58 if tid == "pmv" else 43, "sort": sort,
                                  "page": pg, "size": PAGE}, dl)
                box = (data or {}).get("shortVideos") or {}
                return self._page([self._vod_short(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid == "drama":
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "favorite", "score") else "latest"
                data = self._api("/drama/list", {"page": pg, "size": PAGE, "sort": sort}, dl)
                box = (data or {}).get("dramas") or {}
                return self._page([self._vod_drama(d) for d in box.get("items") or []], pg, box.get("total"))
            if tid == "actress":
                sort = ext.get("sort") if ext.get("sort") in ("popularity", "workCount", "newest") else "popularity"
                data = self._api("/actress/library", {"page": pg, "size": PAGE, "sort": sort}, dl)
                box = (data or {}).get("items") or {}
                return self._page([self._vod_actress(a) for a in box.get("items") or []], pg, box.get("total"))
            if tid == "rank":
                path = "/actress/ranking/newcomer" if ext.get("rank") == "newcomer" else "/actress/ranking/hot"
                data = self._api(path, {"page": pg, "size": PAGE}, dl)
                box = (data or {}).get("items") or {}
                return self._page([self._vod_actress(a) for a in box.get("items") or []], pg, box.get("total"))
        except Exception:
            pass
        return self._page([], pg, 0)

    # ---------- 详情 ----------
    def detailContent(self, array):
        ids = array if isinstance(array, (list, tuple)) else [array]
        out = []
        for raw in ids:
            for one in str(raw).split("$$$"):
                one = one.strip()
                if not one or one == "fail":
                    continue
                try:
                    v = self._detail(one)
                except Exception:
                    v = None
                out.append(v or {"vod_id": one, "vod_name": "加载失败: 详情取不到",
                                  "vod_pic": "", "vod_remarks": "返回重试"})
        return {"list": out}

    def _ep(self, title, vid):
        name = re.sub(r"[$#\n]", " ", str(title or "").strip())[:70] or ("视频%s" % vid)
        return "%s$%s" % (name, vid)

    def _detail(self, one):
        dl = time.time() + 12
        if one.startswith("ac:"):
            return self._detail_actress(one[3:], dl)
        if one.startswith("dr:"):
            data = self._api("/drama/%s" % urllib.parse.quote(one[3:], safe=""), deadline=dl)
            if not isinstance(data, dict) or data.get("id") in (None, ""):
                return None
            eps = ["第%s集$dr:%s:%s" % (e["episodeNo"], data["id"], e["episodeNo"])
                   for e in (data.get("episodes") or [])
                   if isinstance(e, dict) and e.get("episodeNo") not in (None, "")]
            out = self._vod_drama(data)
            out["vod_content"] = str(data.get("blurb") or "")[:3000]
            if eps:
                out["vod_play_from"], out["vod_play_url"] = "短剧", "#".join(eps)
            return out
        if one.startswith("sv:"):
            data = self._api("/short-video/%s" % urllib.parse.quote(one[3:], safe=""), deadline=dl)
            det = (data or {}).get("detail") if isinstance(data, dict) else None
            if not isinstance(det, dict):
                return None
            out = self._vod_short(det)
            out["vod_play_from"] = "短视频"
            out["vod_play_url"] = "正片$sv:%s" % det["id"]
            return out
        vid = one[2:] if one.startswith("v:") else one
        data = self._cached(("dv", vid), 120,
                             lambda: self._api("/video/%s" % urllib.parse.quote(vid, safe=""), deadline=dl))
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        if not isinstance(det, dict):
            return None
        out = self._vod(det)
        if not out:
            return None
        out["type_name"] = str(det.get("categoryName") or "")
        out["vod_play_from"] = "女优库"
        out["vod_play_url"] = "正片$%s" % det["id"]
        return out

    def _detail_actress(self, aid, dl):
        qid = urllib.parse.quote(str(aid), safe="")
        data = self._api("/actress/%s" % qid, {"page": 1, "size": 30}, dl)
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        if not isinstance(det, dict):
            return None
        box = det.get("videos") or {}
        vids, page = list(box.get("items") or []), 1
        while box.get("hasMore") and page < 4 and len(vids) < 120 and time.time() < dl:
            page += 1
            more = self._api("/actress/%s" % qid, {"page": page, "size": 30}, dl)
            mdet = (more or {}).get("detail") if isinstance(more, dict) else None
            if not isinstance(mdet, dict):
                break
            box = mdet.get("videos") or {}
            if not box.get("items"):
                break
            vids.extend(box["items"])
        eps = [self._ep(v.get("title") or v.get("code"), v["id"]) for v in vids
               if isinstance(v, dict) and v.get("id") not in (None, "")
               and not self._bad(v.get("title"))]
        info = ["%s: %s" % (lb, det[k]) for lb, k in
                (("生日", "birthday"), ("身高", "height"), ("罩杯", "cupSize"),
                 ("出道", "debutYear"), ("作品数", "workCount"))
                if det.get(k) not in (None, "", 0)]
        out = {"vod_id": "ac:%s" % det["id"],
               "vod_name": str(det.get("nameZh") or det.get("nameJa") or ""),
               "vod_pic": self._fix(det.get("coverUrl") or det.get("avatarUrl") or det.get("sourceImageUrl")),
               "vod_actor": str(det.get("nameZh") or ""),
               "vod_content": ((str(det.get("bio") or "") + "\n\n" + "\n".join(info)).strip())[:3000],
               "vod_remarks": ("%s部作品" % det["workCount"]) if det.get("workCount") else "女优"}
        if eps:
            out["vod_play_from"], out["vod_play_url"] = "女优作品", "#".join(eps)
        return out

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 0)
        data = self._api("/search/multi",
                         {"q": key, "page": pg, "size": PAGE, "recommendSize": 8,
                          "types": "video,short_video,drama,actress"},
                         deadline=time.time() + 12)
        conv = {"video": self._vod, "short_video": self._vod_short,
                "drama": self._vod_drama, "actress": self._vod_actress}
        items, total = [], 0
        for t in (data or {}).get("tabs") or []:
            if not isinstance(t, dict) or t.get("type") not in conv:
                continue
            items += [conv[t["type"]](v) for v in t.get("items") or []]
            if t["type"] == "video":
                total = t.get("total") or 0
        return self._page(items, pg, total or len(items))

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").strip()
        header = {"User-Agent": UA, "Referer": self.host + "/", "Accept": "*/*"}
        url = ""
        for _ in range(2):
            try:
                url = self._resolve(raw)
            except Exception:
                url = ""
            if url:
                break
            time.sleep(0.3)
        if url:
            return {"parse": 0, "url": url, "header": header}
        if raw and raw != "fail":
            return {"parse": 1, "url": self.host + "/video/" + urllib.parse.quote(raw.split(":")[-1], safe=""),
                    "header": header}
        return {"parse": 0, "url": "", "header": {}}

    def _resolve(self, raw):
        dl = time.time() + 10
        if raw.startswith("http"):
            return raw
        if raw.startswith("sv:"):
            data = self._api("/short-video/%s" % urllib.parse.quote(raw[3:], safe=""), deadline=dl)
            det = (data or {}).get("detail") if isinstance(data, dict) else None
            return self._fix(det.get("sourceUrl")) if isinstance(det, dict) else ""
        if raw.startswith("dr:"):
            p = raw.split(":")
            if len(p) >= 3:
                data = self._api("/drama/%s/episodes/%s/play" % (p[1], p[2]), deadline=dl)
                if isinstance(data, dict):
                    return self._fix(data.get("playUrl") or data.get("sourceUrl"))
            return ""
        vid = raw[2:] if raw.startswith("v:") else raw
        data = self._cached(("dv", vid), 120,
                             lambda: self._api("/video/%s" % urllib.parse.quote(vid, safe=""), deadline=dl))
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        return self._fix(det.get("sourceUrl")) if isinstance(det, dict) else ""

    def localProxy(self, param):
        if isinstance(param, str):
            try:
                param = json.loads(param)
            except Exception:
                param = {"url": param}
        if not isinstance(param, dict):
            return [400, "text/plain", "bad param"]
        url = str(param.get("url") or param.get("u") or "").strip()
        if url and not url.startswith("http"):
            try:
                url = base64.urlsafe_b64decode(url + "=" * (-len(url) % 4)).decode("utf-8", "ignore")
            except Exception:
                url = ""
        if not url.startswith("http"):
            return [400, "text/plain", "no url"]
        txt = self._get(url.replace(self.host, "", 1) if url.startswith(self.host) else url,
                        deadline=time.time() + 10) if url.startswith(self.host) else None
        if txt is None:
            return [502, "text/plain", "upstream error"]
        return [200, "application/vnd.apple.mpegurl", txt]

    def getDependence(self):
        return []

    def action(self, action):
        return ""


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
