# -*- coding: utf-8 -*-
"""
ptt01.com 影视源（Python；同时兼容 TVBox 影视仓 / FongMi(T3) 与 WebHomeTV / PeekPro(T4) 两套壳）

站点实测结构（2026-11-02 抓取验证，全部来自真实页面）：
  首页        https://ptt01.com/enter             根目录 / 会先进"继续访问"拦截页，/enter 直达内容
  分类列表    https://ptt01.com/p/{type_id}?page=N
  地区筛选    https://ptt01.com/p/{type_id}/c/{category_id}?page=N   （另见 ?category_id=、?year=）
  详情        https://ptt01.com/{vid}              页内嵌 Vue 的 node JSON + 线路 tab + 集数 seq + <source src="m3u8">
  播放页      https://ptt01.com/{vid}/{ep}/{sid}   sid 是线路 id，<source> 里就是 m3u8 直链
  搜索        https://ptt01.com/node/search        直连返回 503，参数名未确证，见 searchContent 注释

取数方式：纯 HTML 解析，不用站点 API（/api.php/provide/vod 会被 302 到广告导航域名，不是可用的 MacCMS 接口）。
播放方式：播放页直接给 m3u8 直链（实测 svip.ryiplay18.com 可 200 取到），所以返回 parse=0 的直链，不挂外部解析器。
          主播放列表若只有单码率变体，换成子列表绝对地址，避免壳代理 m3u8 后解析不了相对路径。

双壳兼容方案（关键）：
  T4/羊壳（WebHomeTV、PeekPro）要求类继承 base.spider.Spider；
  T3/影视仓（FongMi 等）只认裸类 class Spider。
  这里用"可选基类"写法：能导入 base.spider 就以它为父类，导入失败退回 object。
  同一个 class Spider 因此两边都满足：T4 的继承链检查通过且能用壳自带 fetch，T3 拿到的仍是
  名为 Spider、六方法齐全的类。比写两套类省事，也不会出现两套逻辑各自漂移。
"""

import json
import re
import threading
import time
import urllib.request
from urllib.parse import quote, urlencode
from concurrent.futures import ThreadPoolExecutor, as_completed

# —— 双壳基类探测：T4 有 base.spider，T3 没有 ——
try:
    from base.spider import Spider as _BaseSpider   # T4/羊壳
except Exception:
    _BaseSpider = object                            # T3/影视仓

try:
    import requests
    _HAS_REQUESTS = True
except Exception:
    _HAS_REQUESTS = False


class Spider(_BaseSpider):
    # ------------------------- 基础配置 -------------------------
    host = "https://ptt01.com"
    home_path = "/enter"        # 根会跳拦截页，实测 /enter 才是真正的首页
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    # 分类：实测首页 tab 的 href
    # 3 电视剧 / 1 电影 / 4 动漫 / 2 综艺 / 66 短剧 / 53 体育
    TYPES = [
        ("3", "电视剧"),
        ("1", "电影"),
        ("4", "动漫"),
        ("2", "综艺"),
        ("66", "短剧"),
        ("53", "体育"),
    ]

    # 年份：实测每个分类页都有这一排，取值 2016~2026
    YEARS = [("2026", "2026"), ("2025", "2025"), ("2024", "2024"), ("2023", "2023"),
             ("2022", "2022"), ("2021", "2021"), ("2020", "2020"), ("2019", "2019"),
             ("2018", "2018"), ("2017", "2017"), ("2016", "2016")]

    # 各分类的筛选项：全部照抄 /p/{tid} 页面上真实的筛选链接，各分类不一样，不套通用模板。
    #   mode="path"  → /p/{tid}/c/{值}（站点把"地区/题材"都做成 category id）
    #   mode="query" → /p/{tid}?{param}={值}
    # 实测：电视剧/动漫/综艺的地区走 path；电影的地区走 ?area_id=，剧情走 path；
    #       短剧只有题材、体育只有赛事，都没有地区；六个分类都没有语言与排序入口。
    FILTERS = {
        "3": [  # 电视剧
            {"key": "area", "name": "地区", "mode": "path", "values": [
                ("19", "大陆"), ("20", "香港"), ("81", "台湾"), ("83", "日本"),
                ("82", "韩国"), ("22", "欧美"), ("92", "泰国"), ("23", "其他")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
        "1": [  # 电影
            {"key": "area", "name": "地区", "mode": "query", "param": "area_id", "values": [
                ("2", "大陆"), ("5", "香港"), ("4", "台湾"), ("17", "韩国"),
                ("18", "日本"), ("6", "欧美"), ("10", "泰国"), ("14", "印度"), ("3", "其他")]},
            {"key": "cat", "name": "剧情", "mode": "path", "values": [
                ("33", "伦理"), ("5", "动作"), ("6", "喜剧"), ("7", "爱情"),
                ("8", "科幻"), ("9", "恐怖"), ("10", "犯罪"), ("11", "战争"),
                ("12", "动漫"), ("13", "剧情"), ("30", "纪录"), ("34", "悬疑"),
                ("35", "动画"), ("48", "其他"), ("32", "解说")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
        "4": [  # 动漫
            {"key": "area", "name": "地区", "mode": "path", "values": [
                ("26", "大陆"), ("86", "日本"), ("87", "韩国"), ("27", "欧美"), ("28", "其他")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
        "2": [  # 综艺
            {"key": "area", "name": "地区", "mode": "path", "values": [
                ("15", "大陆"), ("89", "台湾"), ("88", "香港"), ("90", "日本"),
                ("91", "韩国"), ("18", "欧美"), ("16", "其他")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
        "66": [  # 短剧：只有题材，没有地区
            {"key": "cat", "name": "题材", "mode": "path", "values": [
                ("67", "爽剧"), ("68", "言情"), ("70", "穿越"), ("71", "悬疑"),
                ("73", "古装"), ("80", "都市"), ("84", "甜宠"), ("85", "恋爱"), ("74", "其他")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
        "53": [  # 体育：只有赛事分类，没有地区
            {"key": "cat", "name": "赛事", "mode": "path", "values": [
                ("54", "足球"), ("55", "篮球"), ("59", "游戏"), ("63", "撞球"),
                ("64", "网球"), ("93", "其他")]},
            {"key": "year", "name": "年份", "mode": "query", "param": "year", "values": YEARS},
        ],
    }

    # 搜索接口直连 503 时的浅层兜底开关（在各类目首页里过滤关键词）
    SEARCH_LOCAL_FALLBACK = True

    # 请求超时 (连接, 读取)：站点正常 0.3~0.6s 返回，8s 足够；死线路不要挂满 15s
    TIMEOUT = (3.05, 8.0)
    LIST_TTL = 30        # 列表页缓存秒数（翻回上一页不重复请求）
    DETAIL_TTL = 120     # 详情页缓存秒数
    PLAY_TTL = 180       # 播放页→直链解析结果缓存秒数
    LINE_OK_TTL = 600    # 某线路可用，记多久
    LINE_BAD_TTL = 300   # 某线路不可用，记多久

    def __init__(self):
        self.header = {
            "User-Agent": self.UA,
            "Referer": self.host + "/enter",
            "Accept-Language": "zh-CN,zh;q=0.9,zh-TW;q=0.8",
        }
        self._detail_cache = {}   # vid -> (时间戳, 详情)，播放兜底时复用，少发请求
        self._sess = None         # requests.Session，复用 TCP/TLS 连接
        self._cache = {}          # url -> (时间戳, 文本)，列表页/详情页短缓存
        self._play_cache = {}     # (vid,ep,sid) -> (时间戳, 直链)，避免壳重试时重复解析
        self._line_health = {}    # sid -> (是否可用, 时间戳)，用于把死线路排到末尾
        self._lock = threading.Lock()

    # T4 壳会调 init(extend)；T3 不调也没关系
    def init(self, extend=""):
        try:
            if isinstance(extend, str) and extend.strip():
                cfg = json.loads(extend)
                # 支持 {"host": "镜像域名"} 覆盖主域，站点换域名时不必改代码
                if isinstance(cfg, dict) and cfg.get("host"):
                    self.host = str(cfg["host"]).rstrip("/")
                    self.header["Referer"] = self.host + "/enter"
        except Exception:
            pass
        return self

    def getName(self):
        return "ptt01"

    def isVideoFormat(self, url):
        return bool(url) and (".m3u8" in url or ".mp4" in url)

    def manualVideoCheck(self):
        return False

    # ------------------------- 网络层 -------------------------
    def _session(self):
        """复用连接：每次 requests.get 都要重新握手，实测单次要 200~400ms 白费在 TLS 上。"""
        if self._sess is None and _HAS_REQUESTS:
            try:
                sess = requests.Session()
                ad = requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=0)
                sess.mount("https://", ad)
                sess.mount("http://", ad)
                self._sess = sess
            except Exception:
                self._sess = None
        return self._sess

    def _status_text(self, url, timeout=(2.5, 4.0)):
        """返回 (状态码, 文本)。超时/异常给 (0, "")，用来区分"确定 404"和"网络抖动"。"""
        if _HAS_REQUESTS:
            try:
                r = self._session().get(url, headers=self.header, timeout=timeout, verify=False)
                return r.status_code, (r.text or "")
            except Exception:
                return 0, ""
        txt = self._http(url, timeout=timeout)
        return (200 if txt else 0), txt

    def _cache_get(self, key):
        hit = self._cache.get(key)
        return hit[1] if hit else None

    def _cache_set(self, key, txt):
        if len(self._cache) > 200:      # 简单上限，防止长跑进程内存膨胀
            self._cache.clear()
        self._cache[key] = (time.time(), txt)

    def _http(self, url, headers=None, timeout=None, cache_ttl=0):
        """优先 requests(带连接复用)，其次壳自带 fetch，最后 urllib；返回文本，失败返回空串。"""
        h = dict(self.header)
        if headers:
            h.update(headers)
        tmo = timeout or self.TIMEOUT
        if cache_ttl:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < cache_ttl:
                return hit[1]
        txt = ""
        if _HAS_REQUESTS:
            try:
                sess = self._session()
                r = sess.get(url, headers=h, timeout=tmo, verify=False)
                if r.status_code == 200:
                    if not r.encoding or r.encoding.lower() in ("iso-8859-1", "ascii"):
                        r.encoding = "utf-8"
                    txt = r.text
            except Exception:
                txt = ""
        if not txt:
            fetch = getattr(self, "fetch", None)      # T4 base.spider 自带
            if callable(fetch):
                try:
                    t = fetch(url, headers=h)
                    if t:
                        txt = t if isinstance(t, str) else str(t)
                except Exception:
                    txt = ""
        if not txt:
            try:
                req = urllib.request.Request(url, headers=h)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    txt = resp.read().decode("utf-8", "ignore")
            except Exception:
                txt = ""
        if cache_ttl and txt:
            self._cache_set(url, txt)
        return txt

    # ------------------------- 解析工具 -------------------------
    @staticmethod
    def _fix(s):
        if s is None:
            return ""
        s = s.replace("\\/", "/")
        s = re.sub(r"<[^>]+>", "", s)
        for a, b in (("&amp;", "&"), ("&quot;", '"'), ("&#039;", "'"),
                     ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " ")):
            s = s.replace(a, b)
        return s.strip()

    def _abs(self, u):
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http"):
            return u
        if u.startswith("/"):
            return self.host + u
        return self.host + "/" + u.lstrip("./")

    def _parse_list(self, html):
        """卡片列表解析。实测单张卡片：
        <a class="visited" href="/691605"><img class="card-img-top lazyimage" src="图" alt="嫁金钗">
        角标：<span class="badge badge-dark">2026年</span> <span class="badge badge-success">共27集</span>"""
        out = []
        if not html:
            return out
        blocks = re.split(r'<div class="col-(?:xl|lg|md|sm)?-?\d*[^"]* item', html)
        if len(blocks) <= 1:
            blocks = re.split(r'<div class="card">', html)
        for b in blocks[1:]:
            m = re.search(r'href="(/(\d+))"[^>]*>\s*<img[^>]*?(?:src|data-src)="([^"]+)"[^>]*?alt="([^"]*)"', b, re.S)
            if m:
                href, vid, pic, name = m.group(1), m.group(2), m.group(3), m.group(4)
            else:
                m = re.search(r'href="(/(\d+))".*?<img[^>]*?alt="([^"]*)"', b, re.S)
                if not m:
                    continue
                href, vid, pic, name = m.group(1), m.group(2), "", m.group(3)
            if not name:
                continue
            head = b.split("card-body")[0]
            year = re.search(r'badge-dark">\s*(\d{4})年', head)
            # 优先 badge-success（共27集/第24集），没有再退其它角标，避免把分类角标当集数
            note = (re.search(r'badge-success">\s*([^<]{1,20})</span>', head)
                    or re.search(r'badge-(?:warning|info|primary)">\s*([^<]{1,20})</span>', head))
            remark = self._fix(note.group(1)) if note else ""
            # 角标有时是分类名（如"其他电视剧"），只保留真正像更新信息的
            if remark and not re.search(r"(\d+\s*集|完结|更新|HD|BD|TC|抢先|预告)", remark):
                remark = ""
            out.append({
                "vod_id": vid,
                "vod_name": self._fix(name),
                "vod_pic": self._fix(pic),
                "vod_remarks": remark,
                "vod_year": year.group(1) if year else "",
            })
        # 去重（广告块可能造成同一 id 被重复匹配）
        seen, uniq = set(), []
        for it in out:
            if it["vod_id"] in seen:
                continue
            seen.add(it["vod_id"])
            uniq.append(it)
        return uniq

    # ------------------------- 首页 -------------------------
    def homeContent(self, filter=False):
        classes = [{"type_id": t[0], "type_name": t[1]} for t in self.TYPES]
        # 每个分类按自己的筛选配置给壳，互不套用（电影有剧情、短剧只有题材…）
        filters = {}
        for tid, _ in self.TYPES:
            filters[tid] = []
            for f in self.FILTERS.get(tid, []):
                filters[tid].append({
                    "key": f["key"],
                    "name": f["name"],
                    "value": [{"n": "全部", "v": ""}] +
                             [{"n": n, "v": v} for v, n in f["values"]],
                })
        html = self._http(self.host + self.home_path, cache_ttl=self.LIST_TTL)
        lst = self._parse_list(html)
        if not lst:   # 兜底：/enter 异常时退到 /p/3
            lst = self._parse_list(self._http(self.host + "/p/3"))
        return {"class": classes, "filters": filters, "list": lst}

    def homeVideoContent(self):
        html = self._http(self.host + self.home_path, cache_ttl=self.LIST_TTL)
        return {"list": self._parse_list(html)}

    # ------------------------- 分类 -------------------------
    def categoryContent(self, tid, pg, filter, extend):
        """按该分类自己的筛选配置拼请求：path 型（/c/{值}）与 query 型（?area_id= 等）可以叠加，
        实测 /p/1/c/13?area_id=2&year=2016&page=1 这类组合是生效的。"""
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid)
        extend = extend if isinstance(extend, dict) else {}
        cfg = self.FILTERS.get(tid, [])

        # 逐项取值；顺带兼容壳传过来的别名键（class / area_id / category_id）
        picked = {}
        for f in cfg:
            v = extend.get(f["key"], "")
            if not v and f["key"] == "cat":
                v = extend.get("class", "") or extend.get("type", "")
            if not v and f["key"] == "area":
                v = extend.get("area_id", "") or extend.get("category_id", "")
            picked[f["key"]] = str(v or "")

        path = "/p/%s" % tid
        query = {}
        for f in cfg:
            v = picked.get(f["key"], "")
            if not v:
                continue
            if f.get("mode") == "path":
                path += "/c/%s" % v          # 地区/题材在站点上都表现为 category id
            else:
                query[f.get("param") or f["key"]] = v
        query["page"] = str(pg)

        # 组合优先，逐级退化：全筛选 → 只留翻页（保留 category 路径）→ 纯分类翻页
        combos = [(path, dict(query))]
        if any(k != "page" for k in query):
            combos.append((path, {"page": str(pg)}))
        combos.append(("/p/%s" % tid, {"page": str(pg)}))

        vlist, used = [], ""
        for pth, q in combos:
            used = self.host + pth + "?" + urlencode(q)
            vlist = self._parse_list(self._http(used, cache_ttl=self.LIST_TTL))
            if vlist:
                break
        pagecount = pg + 1 if len(vlist) >= 20 else pg    # 单页实测 47~48 条
        return {"page": pg, "pagecount": pagecount, "limit": 47,
                "total": pagecount * 47, "list": vlist}

    # ------------------------- 详情 -------------------------
    @staticmethod
    def _extract_m3u8(html):
        """播放页直链：优先 <source src>，其次 JSON-LD 的 contentUrl。"""
        m = re.search(r'<source[^>]+src="([^"]+)"', html)
        if m and ".m3u8" in m.group(1):
            return m.group(1).replace("\\/", "/")
        m = re.search(r'"contentUrl"\s*:\s*"([^"]+)"', html)
        if m:
            return m.group(1).replace("\\/", "/")
        m = re.search(r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)', html)
        return m.group(1).replace("\\/", "/") if m else ""

    def _parse_detail(self, html, vid):
        """从详情页抽：Vue 的 node JSON（标题/简介/演员/年份/总集数…）、线路 tab、集数 seq。"""
        info = {"vod_id": str(vid)}
        node = None
        m = re.search(r'node:\s*(\{.*?\})\s*,\s*likedNodes', html, re.S)
        if m:
            try:
                node = json.loads(m.group(1))
            except Exception:
                node = None
        if node:
            info["vod_name"] = node.get("title") or ""
            info["vod_pic"] = self._abs(node.get("thumbnail") or "")
            info["vod_content"] = self._fix(node.get("description") or "")
            info["vod_actor"] = node.get("actors") or ""
            info["vod_director"] = node.get("director") or ""
            info["vod_year"] = str(node.get("year") or "")
            info["vod_area"] = node.get("_area") or ""
            info["vod_lang"] = node.get("lang") or ""
            info["vod_remarks"] = node.get("note") or ""
            info["_total"] = int(node.get("total") or 0)
        else:
            t = re.search(r"<title>([^<]+)</title>", html)
            info["vod_name"] = self._fix(t.group(1).split("-")[0]) if t else ""

        # 线路 tab：<a class="py-2 px-2 nav-link active" href="/691605/1/96" title="如意" rel="nofollow">玥云</a>
        lines = []
        for mm in re.finditer(r'href="/(\d+)/(\d+)/(\d+)"[^>]*rel="nofollow"[^>]*>([^<]*)</a>', html):
            sid, name = mm.group(3), self._fix(mm.group(4))
            if sid and all(sid != x[0] for x in lines):
                lines.append((sid, name or ("线路" + str(len(lines) + 1))))
        if not lines:   # 站点改版兜底：任意 {id}/{ep}/{sid} 链接
            for mm in re.finditer(r'href="/(\d+)/(\d+)/(\d+)"', html):
                sid = mm.group(3)
                if all(sid != x[0] for x in lines):
                    lines.append((sid, "线路" + str(len(lines) + 1)))

        # 集数 seq（当前线路）：<a class="seq border " href="/691605/2/96" title="如意">2</a>
        eps = {}
        for mm in re.finditer(r'class="seq[^"]*"\s+href="/(\d+)/(\d+)/(\d+)"', html):
            ep, sid = int(mm.group(2)), mm.group(3)
            eps.setdefault(sid, []).append(ep)
        max_seq = max([max(v) for v in eps.values()] or [0])

        # 按实测健康度排序：可用线路在前、未知居中、已确认播不了的垫底，
        # 这样壳默认打开的第一条线路大概率是能播的
        lines.sort(key=lambda x: self._line_rank(x[0]))
        froms, urls = [], []
        for sid, name in lines:
            n = max([max_seq] + eps.get(sid, []) + [info.get("_total") or 0])
            if n <= 0:
                n = 1
            # 用播放页地址做条目，真正取流在 playerContent 里完成（页面里就是 m3u8 直链）
            picks = ["第%d集$%s/%s/%d/%s" % (ep, self.host, vid, ep, sid) for ep in range(1, n + 1)]
            froms.append(name)
            urls.append("#".join(picks))
        info["vod_play_from"] = "$$$".join(froms)
        info["vod_play_url"] = "$$$".join(urls)
        return info

    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        vid = re.sub(r"[^\d]", "", vid) or vid
        html = self._http("%s/%s" % (self.host, vid), cache_ttl=self.DETAIL_TTL)
        info = self._parse_detail(html, vid)
        info.pop("_total", None)
        for k in ("vod_name", "vod_pic", "vod_content", "vod_actor", "vod_director",
                  "vod_year", "vod_area", "vod_lang", "vod_remarks",
                  "vod_play_from", "vod_play_url"):
            info.setdefault(k, "")
        self._detail_cache[vid] = (time.time(), info)
        return {"list": [info]}

    # ------------------------- 搜索 -------------------------
    def searchContent(self, key, quick=False, pg="1"):
        """实测：https://ptt01.com/node/search 及其 ?keyword= 形式直连均返回 HTTP 503，
        参数名（keyword / q）无法确证。这里按常见参数依次尝试，任一命中即用；
        全部失败返回空列表，不编造结果。"""
        key = (key or "").strip()
        if not key:
            return {"list": []}
        from urllib.parse import quote
        q = quote(key)
        for u in ("%s/node/search?keyword=%s" % (self.host, q),
                  "%s/node/search?q=%s" % (self.host, q),
                  "%s/search?keyword=%s" % (self.host, q)):
            lst = self._parse_list(self._http(u))
            if lst:
                return {"list": lst}
        # 站点搜索接口直连一律 503，退一步：在各类目首页的最新条目里做关键词过滤。
        # 只覆盖最新一页，属于浅层兜底，命中率有限，但不会伪造结果。
        if self.SEARCH_LOCAL_FALLBACK:
            hit, seen = [], set()
            for tid, _ in self.TYPES:
                for it in self._parse_list(self._http("%s/p/%s" % (self.host, tid))):
                    if key in it["vod_name"] and it["vod_id"] not in seen:
                        seen.add(it["vod_id"])
                        hit.append(it)
            return {"list": hit}
        return {"list": []}

    # ------------------------- 播放 -------------------------
    def _line_rank(self, sid):
        """0=已知可用 1=未知 2=已知不可用；配合稳定排序把死线路后移。"""
        h = self._line_health.get(str(sid))
        if not h:
            return 1
        ok, ts = h
        if ok and time.time() - ts < self.LINE_OK_TTL:
            return 0
        if (not ok) and time.time() - ts < self.LINE_BAD_TTL:
            return 2
        return 1

    def _mark_line(self, sid, ok):
        with self._lock:
            self._line_health[str(sid)] = (bool(ok), time.time())

    def _play_from_page(self, url):
        return self._extract_m3u8(self._http(url, cache_ttl=self.PLAY_TTL))

    @staticmethod
    def _is_m3u8(txt):
        return bool(txt) and txt.lstrip().startswith("#EXTM3U")

    def _resolve_master(self, m3u8_url, verify=False):
        """主播放列表只有单码率变体时换成子列表绝对地址（壳代理后解析不了相对路径）。
        verify=True 时顺带校验子列表真能取到，取不到返回空串——这一步正是抓
        "主列表 200、子列表 404" 那种假活线路的关键。"""
        txt = self._http(m3u8_url, timeout=(2.5, 5.0), cache_ttl=self.PLAY_TTL)
        if not txt:
            # 主列表都取不到（挂死/超时），当作本线路失败；真正的最后兜底在 playerContent 里
            return "" if verify else m3u8_url
        if "#EXT-X-STREAM-INF" in txt:
            variants = [l.strip() for l in txt.splitlines()
                        if l.strip() and not l.strip().startswith("#")]
            if len(variants) == 1:
                v = variants[0]
                sub = v if v.startswith("http") else m3u8_url.rsplit("/", 1)[0] + "/" + v
                if not verify:
                    return sub
                code, sub_txt = self._status_text(sub)
                if self._is_m3u8(sub_txt):
                    return sub
                # 明确 404/403 或返回的是 HTML 错误页 → 这条线路确实死了
                if code in (403, 404, 410) or (code == 200 and not self._is_m3u8(sub_txt)):
                    return ""
                # 超时（code=0）也按失败处理：实测达云/凤云这类主机是挂死不是慢，
                # 放行会让用户点在一条永远转圈的地址上；真没线路可用时 playerContent 还有未校验兜底
                return ""
            # 多码率主列表交给壳自己选（相对路径已由壳按主列表地址解析）
            return m3u8_url
        return m3u8_url if self._is_m3u8(txt) else ("" if verify else m3u8_url)

    def _probe_line(self, vid, ep, sid):
        """解析某条线路某集的直链并校验可播；带结果缓存，壳重试/拖动时不重复解析。"""
        key = (str(vid), str(ep), str(sid))
        hit = self._play_cache.get(key)
        if hit and time.time() - hit[0] < self.PLAY_TTL:
            return hit[1]
        # 播放页不缓存文本：并发试线路时同页多取一次没问题，缓存到坏页反而会误判 180 秒
        html = self._http("%s/%s/%s/%s" % (self.host, vid, ep, sid))
        u = self._extract_m3u8(html)
        play = self._resolve_master(u, verify=True) if u else ""
        if play:   # 只缓存成功结果：失败可能只是瞬时抖动，不锁死 180 秒
            with self._lock:
                self._play_cache[key] = (time.time(), play)
        return play

    def _line_sids_from_page(self, html, vid):
        """从详情/播放页取该片全部线路 id（顺序保持页面顺序）。"""
        sids = []
        for mm in re.finditer(r'href="/%s/\d+/(\d+)"[^>]*rel="nofollow"' % vid, html):
            if mm.group(1) not in sids:
                sids.append(mm.group(1))
        if not sids:
            for mm in re.finditer(r'href="/%s/\d+/(\d+)"' % vid, html):
                if mm.group(1) not in sids:
                    sids.append(mm.group(1))
        return sids

    def _candidate_sids(self, vid, ep, skip):
        """候选线路：详情缓存里的 + 详情页现抓的，按健康度排序，跳过已试过的。"""
        html = self._http("%s/%s" % (self.host, vid), cache_ttl=self.DETAIL_TTL)
        sids = [x for x in self._line_sids_from_page(html, vid) if x != str(skip)]
        sids.sort(key=self._line_rank)
        return sids

    def _race(self, vid, ep, sids, budget=12.0, head=3.0):
        """先给请求的那条线路 head 秒独占时间（正常 1.5s 内能出流）；
        超时才把候补线路并发拉进来，先出流者胜。这样既不会让死线路拖住用户，
        也不会因为某条线路已被缓存就抢走用户主动选的那条。"""
        if not sids:
            return ""
        first, rest = sids[0], sids[1:]
        ex = ThreadPoolExecutor(max_workers=2)
        try:
            f0 = ex.submit(self._probe_line, vid, ep, first)
            try:
                play = f0.result(timeout=head)
            except Exception:
                play = ""
            if play:
                self._mark_line(first, True)
                return play
            if not rest:
                self._mark_line(first, False)
                return ""
            self._mark_line(first, False)
            futs = {f0: first}
            for sid in rest:
                futs[ex.submit(self._probe_line, vid, ep, sid)] = sid
            for fut in as_completed(futs, timeout=budget - head):
                sid = futs[fut]
                try:
                    play = fut.result()
                except Exception:
                    play = ""
                self._mark_line(sid, bool(play))
                if play:
                    return play
        except Exception:
            pass
        finally:
            ex.shutdown(wait=False)
        return ""

    def playerContent(self, flag, pid, vipFlags):
        """pid 为 vod_play_url 里 '$' 后面的播放页地址 {host}/{vid}/{ep}/{sid}。
        播放页里就是 m3u8 直链，故返回 parse=0；线路取不到时并发换线兜底。"""
        url = pid or ""
        hdr = {"User-Agent": self.UA, "Referer": self.host + "/"}
        if ".m3u8" in url or ".mp4" in url:
            return {"parse": 0, "playUrl": "", "url": url, "header": hdr, "jia": ""}

        if url.startswith("http"):
            full = url
        elif url.startswith("/"):
            full = self.host + url
        else:
            full = "%s/%s" % (self.host, url.lstrip("/"))

        play = ""
        m = re.search(r"/(\d+)/(\d+)/(\d+)/?$", full)
        if m:
            vid, ep, sid = m.group(1), m.group(2), m.group(3)
            rank = self._line_rank(sid)
            if rank == 0:
                # 这条线路刚验证过可用：直接走，省掉一次并发调度
                play = self._probe_line(vid, ep, sid)
                if not play:
                    self._mark_line(sid, False)
            if not play:
                # 未知或已确认播不了的线路：把本条和多条候补一起并发试，先出流者胜。
                # 已确认死的线路不再给它 head 秒，直接从候补里挑（健康的那条排第一）。
                cands = self._candidate_sids(vid, ep, sid)
                sids = ([sid] + cands) if rank != 2 else cands
                # _race 内部已逐条更新线路健康度，这里不再重复标记
                play = self._race(vid, ep, sids)
                if not play:
                    # 最后兜底：CDN 慢到超过整体预算时，返回未校验的直链也好过黑屏
                    html = self._http("%s/%s/%s/%s" % (self.host, vid, ep, sid))
                    u = self._extract_m3u8(html)
                    if u:
                        play = self._resolve_master(u, verify=False)
        else:
            play = self._resolve_master(self._play_from_page(full), verify=True)

        return {"parse": 0, "playUrl": "", "url": play or "", "header": hdr, "jia": ""}
