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
