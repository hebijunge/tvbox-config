# -*- coding: utf-8 -*-
# [动漫]西瓜卡通 (www.xgcartoon.com) OK壳 py 源 — 国漫/日漫/欧美/韩国, 游客免费, 繁体站名
# 实测2026-12-17: 分类JSON API(/api/amp_query_cartoon_list) 首页/分类/翻页通(约1.5-1.9s);
# 搜索 /search?q= SSR卡片100条一页; 详情 /detail/{slug} 按卷(每150集)分线路选集;
# 播放: chapter_id -> /user/amp/content_pframe_url 取 vid ->
#   https://xgct-video.bzcdn.net/{vid}/playlist.m3u8 直链 parse=0 (主清单360p-4K自适应);
#   实测清单200+720/360变体+首分片TS 200。封面 static-a 真图JPEG探活200。
# 首页快照秒开+后台刷新; 移动UA; 单请求5s/总时限12s; 失败显示「加载失败:原因」且不缓存。
import re, json, time, gzip, zlib, base64, html
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://www.xgcartoon.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
# type_id=地区: all全部 cn国漫 jp日本 en欧美 kr韩国 (API region=*)
CATS = [("all", "全部动漫"), ("cn", "国漫"), ("jp", "日本动漫"),
        ("en", "欧美动漫"), ("kr", "韩国动漫")]
# 类型筛选码实测自 /classify 页
TYPES = [("*", "全部"), ("rexue", "热血"), ("dongzuo", "动作"), ("gaoxiao", "搞笑"),
         ("lianai", "恋爱"), ("qihuan", "奇幻"), ("kehuan", "科幻"),
         ("xuanyi", "悬疑"), ("xiaoyuan", "校园"), ("maoxian", "冒险"),
         ("richang", "日常"), ("xiuxian", "修仙"), ("xuanhuan", "玄幻"),
         ("wuxia", "武侠"), ("dongtaiman", "动态漫"), ("shaoer", "少儿")]
STATES = [("*", "全部"), ("serial", "连载中"), ("published", "已完结")]
HOME_SNAP_B64 = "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"


def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0", " ").strip()


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept": "text/html,application/xhtml+xml,application/json,*/*",
                        "Accept-Language": "zh-CN,zh;q=0.9", "Connection": "close"}
        self._cache = {}

    def getName(self):
        return "西瓜卡通"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend and str(extend).strip().startswith("{"):
            try:
                ext = json.loads(str(extend))
            except Exception:
                ext = {}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        return True

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return ""

    # ---------- 网络: 单请求5s, 总时限12s(deadline), 失败不缓存 ----------
    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        last = "网络超时"
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None, last
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=left, verify=False)
                    if r.status_code == 200 and len(r.text) > 200:
                        return r.text, ""
                    last = "HTTP %s" % r.status_code
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                            raw = gzip.decompress(raw)
                        txt = raw.decode("utf-8", "ignore")
                        if len(txt) > 200:
                            return txt, ""
                        last = "页面过短"
            except Exception as e:
                last = "请求失败:%s" % type(e).__name__
            if not deadline or time.time() + 0.4 >= deadline:
                return None, last
            time.sleep(0.3)

    def _cached(self, key, ttl, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        if val:  # 失败不缓存
            if len(self._cache) > 200:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + str(why),
                "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    def _page(self, items, pg, pagecount, why=""):
        return {"list": items or [self._fail(why or "无数据")], "page": pg,
                "pagecount": max(1, pagecount), "limit": 36,
                "total": max(1, pagecount) * max(1, len(items))}

    # ---------- 分类API: type/region/filter(状态)/filter(首字母) ----------
    def _api_list(self, region, typ, state, pg):
        qs = urllib.parse.urlencode(
            [("type", typ), ("region", region), ("filter", state),
             ("filter", "*"), ("page", pg), ("limit", 36),
             ("language", "tw"), ("zone_code", "main")])
        txt, why = self._get("/api/amp_query_cartoon_list?" + qs,
                             deadline=time.time() + 12)
        if not txt:
            return None, why
        try:
            data = json.loads(txt)
        except Exception:
            return None, "接口返回异常"
        items = []
        for it in data.get("items") or []:
            cid = str(it.get("cartoon_id") or "").strip()
            if not cid:
                continue
            img = str(it.get("topic_img") or "").strip()
            pic = ("https://static-a.xgcartoon.com/cover/%s?w=300&h=256&q=100" % img
                   if img else "")
            remarks = "·".join([x for x in [it.get("region_name") or ""]
                                 + list(it.get("type_names") or [])[:2] if x])
            items.append({"vod_id": cid, "vod_name": _clean(it.get("name")),
                          "vod_pic": pic, "vod_remarks": remarks,
                          "vod_actor": _clean(it.get("author"))})
        has_next = bool(data.get("next")) and bool(items)
        return (items, pg + 1 if has_next else pg), ""

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CATS]
        filters = {}
        for tid, _ in CATS:
            filters[tid] = [
                {"key": "type", "name": "类型",
                 "value": [{"n": n, "v": v} for v, n in TYPES]},
                {"key": "state", "name": "状态",
                 "value": [{"n": n, "v": v} for v, n in STATES]},
            ]
        try:
            lst = json.loads(zlib.decompress(
                base64.b64decode(HOME_SNAP_B64)).decode()).get("list") or []
        except Exception:
            lst = []
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {"class": classes, "filters": filters, "list": lst}

    def homeVideoContent(self):
        def fetch():
            got, _ = self._api_list("*", "*", "*", 1)
            return got[0][:24] if got else []
        items = self._cached("home", 600, fetch)
        return {"list": items or [self._fail()]}

    # ---------- 分类/翻页 ----------
    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "all").strip()
        if tid not in dict(CATS):
            tid = "all"
        region = "*" if tid == "all" else tid
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        typ = ext.get("type") if ext.get("type") in dict(TYPES) else "*"
        state = ext.get("state") if ext.get("state") in dict(STATES) else "*"
        got = self._cached(("cat", region, typ, state, pg), 300,
                           lambda: self._api_list(region, typ, state, pg)[0])
        if not got:
            return self._page([], pg, pg, "分类加载失败/超时")
        return self._page(got[0], pg, got[1])

    # ---------- 搜索: SSR卡片, 一页约100条 ----------
    def _cards(self, page_html, limit=100):
        items, seen = [], set()
        pat = re.compile(
            r'href="/detail/([^"]+)"[^>]*class="topic-list-item"[^>]*>(.*?)</a>',
            re.S)
        for m in pat.finditer(page_html or ""):
            cid, seg = m.group(1), m.group(2)
            if cid in seen:
                continue
            name_m = re.search(r'class="h3 mb12"[^>]*>(.*?)</div>', seg, re.S)
            if not name_m:
                continue
            pic_m = re.search(r'<amp-img[^>]+src="([^"]+)"', seg)
            author_m = re.search(
                r'topic-list-item--author[^>]*>(.*?)</div>', seg, re.S)
            tags = re.findall(r'class="tag tag-secondary"[^>]*>\s*([^<]+?)\s*<', seg)
            seen.add(cid)
            items.append({
                "vod_id": cid, "vod_name": _clean(name_m.group(1)),
                "vod_pic": html.unescape(pic_m.group(1)) if pic_m else "",
                "vod_remarks": "·".join(_clean(t) for t in tags[:3]),
                "vod_actor": _clean(author_m.group(1)) if author_m else ""})
            if len(items) >= limit:
                break
        return items

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 1, "关键词为空")
        if pg > 1:  # 站内搜索一页出全部(约100条), 无第二页
            return self._page([], pg, 1, "搜索只有一页")
        path = "/search?q=" + urllib.parse.quote(key)
        def fetch():
            txt, _ = self._get(path, deadline=time.time() + 12)
            return self._cards(txt) if txt else []
        items = self._cached(("search", key), 300, fetch)
        if not items:
            return self._page([], pg, pg, "搜索无结果/超时")
        return self._page(items, pg, 1)

    # ---------- 详情: 按卷分线路 ----------
    def detailContent(self, array):
        ids = array if isinstance(array, (list, tuple)) else [array]
        out = []
        for raw in ids:
            one = str(raw).strip()
            if not one or one == "fail":
                continue
            try:
                v = self._detail(one)
            except Exception:
                v = None
            out.append(v or {"vod_id": one, "vod_name": "加载失败: 详情取不到",
                              "vod_pic": "", "vod_remarks": "返回重试"})
        return {"list": out}

    def _detail(self, cid):
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", cid):
            return None
        txt = self._cached(("detail", cid), 600,
                           lambda: self._get("/detail/" + cid,
                                             deadline=time.time() + 12)[0])
        if not txt:
            return None
        name_m = re.search(r'detail-heading-title"[^>]*>(.*?)</h1>', txt, re.S)
        name = _clean(name_m.group(1)) if name_m else cid
        author_m = re.search(r'class="detail-author"[^>]*>(.*?)</div>', txt, re.S)
        author = _clean(author_m.group(1)) if author_m else ""
        total_m = re.search(r"共\s*(\d+)\s*集", author)
        pic_m = (re.search(r'data-param-media="([^"]+)"', txt)
                 or re.search(r'src="(https://static-a\.xgcartoon\.com/cover/[^"]+)"', txt))
        desc_m = re.search(r'class="detail-right__desc[^>]*>.*?<p[^>]*>(.*?)</p>', txt, re.S)
        # 卷标题与集链接按出现顺序切分
        body = txt[txt.find("detail-right__volumes"):]
        parts = re.split(r'class="col-12 volume-title"[^>]*>([^<]+)<', body)
        froms, urls = [], []
        # parts: [前段, 卷名1, 卷内容1, 卷名2, 卷内容2, ...]
        chunks = []
        if len(parts) > 2:
            for i in range(1, len(parts) - 1, 2):
                chunks.append((_clean(parts[i]), parts[i + 1]))
        else:
            chunks = [("西瓜卡通", body)]
        for vol_name, seg in chunks:
            eps, seen = [], set()
            for em in re.finditer(
                    r'href="/user/page_direct\?cartoon_id=[^&"]+&amp;chapter_id='
                    r'([A-Za-z0-9_\-]+)"[^>]*title="([^"]*)"[^>]*class="goto-chapter',
                    seg):
                chap, ep_name = em.group(1), _clean(em.group(2))
                if chap in seen:
                    continue
                seen.add(chap)
                ep_name = ep_name.replace("$", " ").replace("#", " ") or chap
                eps.append("%s$%s" % (ep_name, chap))
            if eps:
                line = vol_name.replace("$", " ").strip() or "西瓜卡通"
                if len(chunks) == 1:
                    line = "西瓜卡通"
                froms.append(line)
                urls.append("#".join(eps))
        out = {"vod_id": cid, "vod_name": name,
               "vod_pic": html.unescape(pic_m.group(1)) if pic_m else "",
               "vod_actor": re.sub(r"\[.*?\]", "", author).strip(),
               "vod_remarks": ("共%s集" % total_m.group(1)) if total_m else "",
               "vod_content": _clean(desc_m.group(1))[:2000] if desc_m else ""}
        if froms:
            out["vod_play_from"] = "$$$".join(froms)
            out["vod_play_url"] = "$$$".join(urls)
        return out

    # ---------- 播放: chapter_id -> pframe vid -> bzcdn m3u8 直链 ----------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").strip()
        header = {"User-Agent": UA, "Referer": "https://pframe.xgcartoon.com/",
                  "Accept": "*/*"}
        if raw.startswith("http") and self.isVideoFormat(raw):
            return {"parse": 0, "url": raw, "header": header,
                    "format": "application/x-mpegURL"}
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", raw):
            return {"parse": 0, "url": "", "header": {}}
        qs = urllib.parse.urlencode(
            [("chapter_id", raw), ("level", "middle"), ("expires", 3600)])
        txt, _ = self._get("/user/amp/content_pframe_url?" + qs,
                           deadline=time.time() + 12)
        pframe = ""
        if txt:
            try:
                pframe = str(json.loads(txt).get("data") or "")
            except Exception:
                pframe = ""
        vid_m = re.search(r"[?&]vid=([0-9a-fA-F\-]{36})", pframe)
        if vid_m:
            url = "https://xgct-video.bzcdn.net/%s/playlist.m3u8" % vid_m.group(1)
            return {"parse": 0, "url": url, "header": header,
                    "format": "application/x-mpegURL"}
        if pframe.startswith("http"):
            # vid 取不到才交壳嗅探播放器页, 不假装直链成功
            return {"parse": 1, "url": pframe, "header": header}
        return {"parse": 1,
                "url": self.host + "/user/page_direct?chapter_id=" + raw,
                "header": header}

    def localProxy(self, param):
        return [400, "text/plain", "no proxy", {}]
