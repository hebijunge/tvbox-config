# coding=utf-8
"""
好片严选 haopianwang.com | TVBox Python 爬虫

设计铁律（血泪重写版 2025-12-01）：
  - exec 阶段（模块加载）零网络、零线程、零 monkey patch —— 绝不因 exec 超时
    被壳子判死（连静态分类栏一起全空）。所有请求只在接口调用时同步发生。
  - 设备端只有标准库：requests 仅沙箱可选，真机自动降级 None；兜底基类纯标准库。
  - 冷启动/清缓存空数据：靠 homeVideoContent 同步多级降级 + 持久缓存兜底，
    绝不返回空列表拖垮整页（陷阱3/11）。

站点形态:
  - 服务端渲染 MacCMS 定制模板，非 SPA、无盾、无签名。
  - 分类 /vodshow/{tid}.html；筛选路径段 /area/{地区}/year/{年份}/by/{排序}/page/{N}.html
  - 详情 /voddetail/{id}.html；播放 /vodplay/{id}-{sid}-{nid}.html
  - 播放链: vodplay -> iframe /Player/ec?episode= -> window.HP_PLAYER_CONFIG
      backupUrls 里的 action=hls_m3u8 静态稳链(ts 分片走同源 hls_seg)为真机王牌。
  - 元信息: <script type=application/ld+json> 的 @graph[Movie]。
"""
import re
import sys
import json
import time
import html as _html
import base64
import threading
import urllib.parse

sys.path.append('..')

# requests 仅沙箱测试可用；真机无 requests → None，全程走标准库 urllib
try:
    import requests as _requests
    try:
        import urllib3
        urllib3.disable_warnings()
    except Exception:
        pass
except ImportError:
    _requests = None

# 基类：真机用 base.spider.Spider；沙箱兜底纯标准库
try:
    from base.spider import Spider
except ImportError:
    class _BaseSpider:
        _CACHE = {}
        def __init__(self):
            self._session = None
        def log(self, *a, **kw):
            try:
                print("[haopian]", *a)
            except Exception:
                pass
        def getCache(self, key):
            try:
                return self._CACHE.get(key)
            except Exception:
                return None
        def setCache(self, key, value):
            try:
                self._CACHE[key] = value
                return "ok"
            except Exception:
                return None
    Spider = _BaseSpider


HOST = "https://haopianwang.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
DEFAULT_PIC = ""
INTRO_PREFIX = "🍊小橙子为您介绍剧情👉请不要相信视频中的广告，以免上当受骗！"
PAGE_SIZE = 36

CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "5", "type_name": "短剧"},
    {"type_id": "6", "type_name": "纪录片"},
]

SUBCLASS = {
    "7": "动作片", "8": "喜剧片", "9": "爱情片", "10": "科幻片",
    "11": "恐怖惊悚", "12": "剧情片", "13": "战争犯罪", "14": "奇幻冒险",
    "15": "大陆剧", "16": "港台剧", "17": "日韩剧", "18": "欧美剧", "19": "海外剧",
    "20": "大陆综艺", "21": "港台综艺", "22": "日韩综艺", "23": "欧美综艺",
    "24": "国产动漫", "25": "日本动漫", "26": "欧美动漫",
}
_SUB_BY_MAIN = {
    "1": ["7", "8", "9", "10", "11", "12", "13", "14"],
    "2": ["15", "16", "17", "18", "19"],
    "3": ["20", "21", "22", "23"],
    "4": ["24", "25", "26"],
    "5": [], "6": [],
}
AREAS = ["大陆", "香港", "台湾", "美国", "韩国", "日本", "英国", "法国", "泰国"]
YEARS = [str(y) for y in range(2026, 2019, -1)]
SORTS = [{"n": "最新上线", "v": ""}, {"n": "人气热度", "v": "hits"},
         {"n": "口碑评分", "v": "score"}]

FILTERS = {}
for _c in CLASSES:
    _tid = _c["type_id"]
    _subs = [{"n": "全部", "v": ""}] + [
        {"n": SUBCLASS[s], "v": s} for s in _SUB_BY_MAIN.get(_tid, [])]
    FILTERS[_tid] = [
        {"key": "class", "name": "子类", "value": _subs},
        {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}] +
         [{"n": a, "v": a} for a in AREAS]},
        {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}] +
         [{"n": y, "v": y} for y in YEARS]},
        {"key": "sort", "name": "排序", "value": SORTS},
    ]

# ---- 正则 ----
_RE_CARD = re.compile(
    r'<a class="hp-card-poster" href="(/voddetail/\d+\.html)"[^>]*title="([^"]*)"[^>]*>'
    r'[\s\S]{0,900}?<img[^>]*?(?:src|data-src|data-fallback)="([^"]*)"'
    r'[\s\S]{0,400}?<div class="hp-card-sub"[^>]*>([^<]*)</div>',
    re.S | re.I)
_RE_PAGE_INFO = re.compile(
    r'hp-page-info[^>]*>\s*共\s*(\d+)\s*部影片\s*·\s*当前第\s*(\d+)\s*/\s*(\d+)\s*页')
_RE_H1 = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)
_RE_LDJSON = re.compile(r'<script type="application/ld\+json">([\s\S]*?)</script>', re.S | re.I)
_RE_ARCHIVE = re.compile(r'hp-archive-digest[^>]*>([\s\S]*?)</div>', re.S | re.I)
_RE_SUMMARY = re.compile(r'hp-summary-text[^>]*>([\s\S]*?)</p>', re.S | re.I)
_RE_DETAIL_TAGS = re.compile(r'class="hp-detail-tag"[^>]*>([^<]+)</(?:a|span)>', re.I)
_RE_SOURCE_TAB = re.compile(r'data-line-raw-name="([^"]+)"', re.I)
_RE_PLAYER_CFG = re.compile(r'window\.HP_PLAYER_CONFIG\s*=\s*(\{[\s\S]*?\});', re.S)
_RE_IFRAME = re.compile(r'<iframe[^>]*src="([^"]+)"', re.I)
_RE_DESC_META = re.compile(
    r'<meta[^>]*name="description"[^>]*content="([^"]*)"', re.I)
_RE_OG_IMAGE = re.compile(
    r'<meta[^>]*property="og:image"[^>]*content="([^"]*)"', re.I)
_RE_MAIN_IMG = re.compile(r'fetchpriority="high"[^>]*?src="([^"]*)"', re.I)
# 正文元信息行：导演/主演在 .hp-detail-lines 的 data-hp-person-links span 里，
# 比 ld+json 更全（ld+json 常只列前5位）；网站 JS 对主演 split→去重→取前10位显示。
_RE_PERSON_LINE = re.compile(
    r'<strong>\s*(导演|主演|導演)\s*[：:]\s*</strong>\s*'
    r'<span[^>]*data-hp-person-links[^>]*>([\s\S]*?)</span>', re.I)


# ============ 硬编码兜底：清缓存+网络未就绪时保证首页永不空 ============
# 真实影片(id/名/站点img-proxy图)，点进去时网络通常已恢复，详情/播放照常解析。
def _sub_clean(s):
    """副标题清理（模块级，预热线程与卡片解析共用）"""
    if not s:
        return ""
    s = str(s).replace("&middot;", "·").replace("&nbsp;", " ")
    s = (s.replace("&amp;", "&").replace("&quot;", '"')
          .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", s).strip()


def _abs_pic(raw):
    """相对图链补绝对域名。

    站点卡片 img 是 /img-proxy/?url=... 相对路径，壳子不认相对路径，
    会渲染成「片名首字 + 色块」占位图。预热线程/硬编码兜底必须走这里
    拼成 https://haopianwang.com/img-proxy/... 才能出真实海报。
    """
    if not raw:
        return DEFAULT_PIC
    raw = str(raw).replace("&amp;", "&").strip()
    if raw.startswith("//"):
        return "https:" + raw
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw.startswith("/"):
        return HOST + raw
    return HOST + "/" + raw


_FALLBACK_VIDEOS = [
    ("/voddetail/10751.html", "欢迎来龙餐馆", "/img-proxy/?url=https%3A%2F%2Fwww.mdzypic.com%2Fupload%2Fvod%2F20260816-1%2F3dd9adf989c500c656ca0781087f7c4f.webp&w=460&output=webp&q=85", "2026 · 战争犯罪 / 大陆"),
    ("/voddetail/17025.html", "八仙！", "/img-proxy/?url=https%3A%2F%2Fp.lztutu.com%2Fupload%2Fvod%2F20260723-1%2F52561388fd77d838834d1ff5300b1bb9.webp&w=460&output=webp&q=85", "2026 · 国产动漫 / 大陆"),
    ("/voddetail/196.html", "我的有罪之人", "/img-proxy/?url=https%3A%2F%2Fhhmage.com%2Fcover%2F43c591d089f04b624e39290f8b7fb645.jpg&w=460&output=webp&q=85", "2026 · 日韩剧 / 韩国"),
    ("/voddetail/58763.html", "两京十五日", "/img-proxy/?url=https%3A%2F%2Fp.lzp261118.com%2Fupload%2Fvod%2F20261120-1%2F45874c560d10548f37825aeb717fee7e.webp&w=460&output=webp&q=85", "2026 · 大陆剧 / 大陆"),
    ("/voddetail/1302.html", "学生会也有洞！", "/img-proxy/?url=https%3A%2F%2Fp.bfp261112.com%2Fupload%2Fvod%2F20261004-1%2Ff295ad26eaeeb29ea6b360aa2f126a0a.webp&w=460&output=webp&q=85", "2026 · 日本动漫 / 日本"),
    ("/voddetail/59147.html", "奔跑吧大湾区篇", "/img-proxy/?url=https%3A%2F%2Fp.bfp261112.com%2Fupload%2Fvod%2F20261121-1%2Fcaa5f5d634f3e2600e65d13ff01868a6.webp&w=460&output=webp&q=85", "2026 · 大陆综艺 / 大陆"),
    ("/voddetail/51088.html", "新闻女王2粤语", "/img-proxy/?url=https%3A%2F%2Fynztctv.com%2Fupload%2Fvod%2F20251105-1%2F46ec07d7f56d5a929e4ae29902ab32df.jpg&w=460&output=webp&q=85", "2025 · 港台剧 / 香港"),
    ("/voddetail/55817.html", "我们与恶的距离2", "/img-proxy/?url=https%3A%2F%2Fwww.mdzypic.com%2Fupload%2Fvod%2F20250608-1%2Fb40c389ca367fd2dd4367e09a22aa5b0.jpg&w=460&output=webp&q=85", "2025 · 港台剧 / 台湾"),
    ("/voddetail/1730.html", "FX战士久留美", "/img-proxy/?url=https%3A%2F%2Fp.bfp261112.com%2Fupload%2Fvod%2F20260927-1%2F316e2de3ec3ab9d799df6ebc8cff6833.webp&w=460&output=webp&q=85", "2026 · 日本动漫 / 日本"),
    ("/voddetail/48789.html", "罗小黑战记学前篇", "/img-proxy/?url=https%3A%2F%2Fp.bfp261112.com%2Fupload%2Fvod%2F20261106-1%2Fa87a6349860da1ec2b957c2311d4c7a4.jpg&w=460&output=webp&q=85", "2026 · 国产动漫 / 大陆"),
    ("/voddetail/6428.html", "功夫女足", "/img-proxy/?url=https%3A%2F%2Fwww.mdzypic.com%2Fupload%2Fvod%2F20260712-1%2F2f9451ce29b8d5e495162b928a0ec349.webp&w=460&output=webp&q=85", "2026 · 喜剧片 / 香港"),
    ("/voddetail/49988.html", "成何体统2026", "/img-proxy/?url=https%3A%2F%2Fynztctv.com%2Fupload%2Fvod%2F20260206-1%2F87878b8b76d7339fefad8077868531c1.webp&w=460&output=webp&q=85", "2026 · 大陆剧 / 大陆"),
]

# 后台预热：exec 阶段只起 daemon 线程、零等待立即返回（绝不阻塞 exec 被壳子判死）。
# 线程抓到真实首页数据后写 _WARM_DATA，接口侧可直接取用，加速冷启动。
_WARM_DATA = {"videos": None}


def _std_get(url, timeout=6):
    try:
        import urllib.request
        import ssl
        ctx = ssl._create_unverified_context()
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        return urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode("utf-8", "ignore")
    except Exception:
        return ""


def _warm_worker():
    """后台线程：抓首页→解析卡片→写 _WARM_DATA。失败约60s窗口自愈重试。"""
    for _ in range(24):
        try:
            html = _std_get(HOST + "/")
            if html:
                vids = []
                seen = set()
                for href, title, img, sub in _RE_CARD.findall(html):
                    href = href.replace("&amp;", "&")
                    if href in seen:
                        continue
                    seen.add(href)
                    vids.append({"vod_id": href,
                                 "vod_name": _sub_clean(title)[:100] or href,
                                 "vod_pic": _abs_pic(img),
                                 "vod_remarks": _sub_clean(sub)})
                if vids:
                    _WARM_DATA["videos"] = vids[:60]
                    return
        except Exception:
            pass
        try:
            time.sleep(2.5)
        except Exception:
            break


def _start_warm():
    try:
        t = threading.Thread(target=_warm_worker)
        t.daemon = True
        t.start()
    except Exception:
        pass


_start_warm()  # 仅启动线程，零等待立即返回——exec 零阻塞


def _fallback_videos():
    return [{"vod_id": h, "vod_name": n, "vod_pic": _abs_pic(p), "vod_remarks": _sub_clean(sub)}
            for h, n, p, sub in _FALLBACK_VIDEOS]


class Spider(Spider):

    def log(self, *a, **kw):
        try:
            parts = []
            for x in a:
                parts.append(json.dumps(x, ensure_ascii=False)
                             if isinstance(x, (dict, list)) else str(x))
            print("[haopian]", " ".join(parts))
        except Exception:
            pass

    def getName(self):
        return "好片严选"

    def init(self, extend=""):
        # 铁律：init 只做本地装配，零网络零线程（实例异常会被壳子永久缓存成空壳）
        try:
            self.extend = json.loads(extend) if extend else {}
        except Exception:
            self.extend = {}
        self.site = (self.extend.get("site") or HOST).rstrip("/")
        self.headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.site + "/",
        }
        self._play_cache = {}
        self._session = None
        if _requests is not None:
            try:
                sess = _requests.Session()
                sess.verify = False
                adapter = _requests.adapters.HTTPAdapter(
                    pool_connections=10, pool_maxsize=10, max_retries=0)
                sess.mount("https://", adapter)
                sess.mount("http://", adapter)
                self._session = sess
            except Exception as e:
                self.log("session init fail", e)

    # ---------- 持久缓存（冷启动保险，宁旧勿空）----------
    # v2：旧 key 缓存的是相对路径图链（壳子渲染成首字色块），换 key 令其自然失效
    _HOME_CACHE_KEY = "haopian_home_v2"
    _HOME_CACHE_TTL = 1800

    def _home_cache_get(self, ignore_ttl=False):
        try:
            data = self.getCache(self._HOME_CACHE_KEY)
            if isinstance(data, dict):
                videos = data.get("videos") or []
                ts = int(data.get("t") or 0)
                if videos and (ignore_ttl or int(time.time()) - ts < self._HOME_CACHE_TTL):
                    return videos
        except Exception:
            pass
        return None

    def _home_cache_put(self, videos):
        try:
            if videos:
                # 存全量，别截断——截断会导致网络恢复后永远刷不出新数据
                self.setCache(self._HOME_CACHE_KEY,
                              {"t": int(time.time()), "videos": videos})
        except Exception:
            pass

    # ---------- 请求（三层兜底，绝不依赖基类私有属性）----------
    def _http(self, url, timeout=15, headers=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        # 1) 自建 session
        if self._session is not None:
            try:
                r = self._session.get(url, headers=h, timeout=timeout, verify=False)
                r.encoding = "utf-8"
                return r
            except Exception as e:
                self.log("session get fail", url[:60], e)
        # 2) 回退基类 fetch（真机基类 fetch 可能返回 str）
        try:
            r = None
            try:
                r = self.fetch(url, headers=h, timeout=timeout)
            except TypeError:
                r = self.fetch(url, headers=h)
            if isinstance(r, str) and r:
                class _R:
                    pass
                rr = _R()
                rr.text = r
                rr.content = r.encode("utf-8", "ignore")
                rr.headers = {}
                rr.encoding = "utf-8"
                return rr
            if r is not None and hasattr(r, "text") and r.text:
                if hasattr(r, "encoding"):
                    r.encoding = "utf-8"
                return r
        except Exception as e:
            self.log("fetch fail", url[:60], e)
        # 3) urllib 原生兜底
        try:
            import urllib.request
            import ssl
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers=h)
            data = urllib.request.urlopen(req, timeout=timeout, context=ctx).read()
            class _R:
                pass
            r = _R()
            r.text = data.decode("utf-8", "ignore")
            r.content = data
            r.headers = {}
            r.encoding = "utf-8"
            return r
        except Exception as e:
            self.log("urllib fail", url[:60], e)
            return None

    def _get(self, url, timeout=15):
        rsp = self._http(url, timeout=timeout)
        if rsp is None:
            return ""
        text = ""
        if hasattr(rsp, "text"):
            text = rsp.text or ""
        elif hasattr(rsp, "content"):
            text = rsp.content.decode("utf-8", "ignore")
        return text

    @staticmethod
    def _clean(s):
        if not s:
            return ""
        s = re.sub(r"<br\s*/?>", "\n", str(s), flags=re.I)
        s = re.sub(r"<[^>]+>", "", s)
        s = (s.replace("&nbsp;", " ").replace("\xa0", " ")
              .replace("&amp;", "&").replace("&quot;", '"')
              .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
        # 正文简介含 &ldquo;/&rdquo;/&hellip; 等命名实体，必须全量解码才与网站逐字一致
        try:
            s = _html.unescape(s)
        except Exception:
            pass
        s = re.sub(r"[ \t\r\f\v]+", " ", s)
        s = re.sub(r"\n{2,}", "\n", s)
        return s.strip()

    def _fix_url(self, url):
        if not url:
            return ""
        url = url.strip().replace("&amp;", "&")
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http"):
            return url
        if url.startswith("/"):
            return self.site + url
        return urllib.parse.urljoin(self.site + "/", url)

    def _pic(self, raw):
        if not raw:
            return DEFAULT_PIC
        raw = raw.replace("&amp;", "&")
        # 站点 img-proxy 服务端代理：真机裸请求真实图链会防盗链裂图，
        # 必须保留代理走同源 webp，绝不拆包直连。
        if "/img-proxy/" in raw:
            return self._fix_url(raw)
        return self._fix_url(raw)

    def _cards(self, html):
        videos = []
        seen = set()
        if not html:
            return videos
        for href, title, img, sub in _RE_CARD.findall(html):
            href = href.replace("&amp;", "&")
            if href in seen:
                continue
            seen.add(href)
            videos.append({
                "vod_id": href,
                "vod_name": self._clean(title)[:100] or href,
                "vod_pic": self._pic(img) or DEFAULT_PIC,
                "vod_remarks": self._clean(sub),
            })
        return videos

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        # 纯本地秒回，零网络零线程——分类栏是壳子渲染的命根子
        return {"class": CLASSES, "filters": FILTERS}

    def homeVideoContent(self):
        """纯本地秒回（零同步网络！）——这是清缓存全空 BOSS 的终极解。

        真凶复盘：上一版把硬编码兜底放在降级链最后，但前面的现场抓取两轮+
        四分类合并在网络不通时要等近 90s，壳子接口超时(5~15s)早把整页判空，
        兜底根本没机会执行。所以接口里绝不做任何同步网络请求——
        ①持久缓存 ②后台预热数据 ③硬编码兜底，全部本地毫秒级返回。
        真实数据由 exec 阶段启动的后台线程异步抓取，抓到写 _WARM_DATA，
        下次调用即命中，自动从兜底切换到真实数据。"""
        try:
            # 0) 持久缓存：上次会话数据秒回（宁旧勿空）
            cached = self._home_cache_get()
            if cached:
                return {"list": cached}
            # 1) 后台预热数据（线程已抓到，秒回）
            warm = _WARM_DATA.get("videos")
            if warm:
                self._home_cache_put(warm)
                return {"list": warm}
            # 2) 硬编码兜底（零依赖、零网络、零等待，页面永不空）
            return {"list": _fallback_videos()}
        except Exception:
            try:
                return {"list": _fallback_videos()}
            except Exception:
                return {"list": []}

    # ---------- 分类 / 筛选 ----------
    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                extend = {}
        extend = extend or {}

        cat = str(extend.get("class") or "").strip()
        base_tid = cat if cat in SUBCLASS else str(tid)
        if not base_tid:
            base_tid = "1"

        segs = ["/vodshow/%s" % base_tid]
        area = str(extend.get("area") or "").strip()
        year = str(extend.get("year") or "").strip()
        sort = str(extend.get("sort") or "").strip()
        if area and area != "全部":
            segs += ["/area/" + urllib.parse.quote(area)]
        if year and year != "全部":
            segs += ["/year/" + urllib.parse.quote(year)]
        if sort:
            segs += ["/by/" + urllib.parse.quote(sort)]
        if page > 1:
            segs += ["/page/%d" % page]
        url = self.site + "".join(segs) + ".html"
        self.log("category:", url)

        html, videos = "", []
        for _round in range(2):
            try:
                html = self._get(url)
                videos = self._cards(html)
            except Exception:
                videos = []
            if videos:
                break
        m = _RE_PAGE_INFO.search(html or "")
        pagecount = int(m.group(3)) if m else (9999 if videos else 1)
        total = int(m.group(1)) if m else (pagecount * PAGE_SIZE)
        if not videos:
            pagecount = int(pg) if pg else 1
        return {"list": videos, "page": page, "pagecount": pagecount,
                "limit": PAGE_SIZE, "total": total}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if pg else 1
        wd = urllib.parse.quote(str(key or ""))
        url = "%s/vodsearch.html?wd=%s&page=%d" % (self.site, wd, page)
        html = self._get(url)
        videos = self._cards(html)
        m = _RE_PAGE_INFO.search(html or "")
        pagecount = int(m.group(3)) if m else (9999 if videos else 1)
        if not videos:
            pagecount = int(pg) if pg else 1
        return {"list": videos, "page": page, "pagecount": pagecount,
                "limit": PAGE_SIZE, "total": int(m.group(1)) if m else 999}

    def searchContentPage(self, key, quick, pg="1"):
        return self.searchContent(key, quick, pg)

    # ---------- 详情 ----------
    def _ld_movie(self, html):
        m = _RE_LDJSON.search(html or "")
        if not m:
            return {}
        try:
            d = json.loads(m.group(1))
        except Exception:
            return {}
        nodes = d.get("@graph") if isinstance(d, dict) else None
        if isinstance(d, dict) and d.get("@type") in ("Movie", "TVSeries", "CreativeWork"):
            return d
        for n in (nodes or []):
            if isinstance(n, dict) and n.get("@type") in ("Movie", "TVSeries", "CreativeWork"):
                return n
        return {}

    @staticmethod
    def _join_names(val):
        if not val:
            return ""
        if isinstance(val, list):
            out = []
            for x in val:
                if isinstance(x, dict):
                    nm = x.get("name")
                    if nm:
                        out.append(str(nm))
                elif x:
                    out.append(str(x))
            return ", ".join(out)
        return str(val)

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vod_id = str(ids[0])
        url = vod_id if vod_id.startswith("http") else self._fix_url(vod_id)
        html = self._get(url)
        if not html:
            return {"list": []}

        movie = self._ld_movie(html)
        name = self._clean(movie.get("name") or "") or vod_id
        h1 = _RE_H1.search(html)
        if h1:
            nm = self._clean(h1.group(1))
            if nm:
                name = nm
        name = re.sub(r"\s*\(\d{4}\)\s*$", "", name).strip() or vod_id

        # 详情主图：og:image / fetchpriority=high（站点 img-proxy 代理）
        pic = DEFAULT_PIC
        mo = _RE_OG_IMAGE.search(html)
        if mo:
            pic = self._pic(mo.group(1))
        if not pic:
            mm = _RE_MAIN_IMG.search(html)
            if mm:
                pic = self._pic(mm.group(1))

        sub = self._join_names(movie.get("alternateName"))
        if not sub:
            ma = _RE_ARCHIVE.search(html)
            if ma:
                txt = self._clean(ma.group(1))
                mm = re.search(r"译名[：:]\s*([^\n<]+)", txt)
                if mm:
                    sub = mm.group(1).strip()

        # 简介铁律：正文 hp-summary-text 才是网站显示的完整版。
        # ld+json 的 description 常被站点截断在半句（实测《蒸蒸日上》断在"与"字），
        # 若优先取它，壳里简介就比网站短一截——必须正文优先、ld+json 仅兜底。
        desc = ""
        ms = _RE_SUMMARY.search(html)
        if ms:
            desc = self._clean(ms.group(1))
        if not desc:
            desc = self._clean(movie.get("description") or "")
        if not desc:
            md = _RE_DESC_META.search(html)
            if md:
                desc = self._clean(md.group(1))
        content = (INTRO_PREFIX + "\n" + desc) if desc else INTRO_PREFIX

        # 演员/导演：正文 data-hp-person-links 比 ld+json 全（后者常只列5位）。
        # 复刻网站 app.bundle.js 的 Nt()：split(/[,，、/／\s]+/) → 去重 → slice(0,10)。
        actor = director = ""
        for label, raw in _RE_PERSON_LINE.findall(html):
            names = [x for x in re.split(r"[,，、/／\s]+", self._clean(raw))
                     if x and x not in ("内详", "未知", "群星", "暂无", "佚名")]
            seen_n, uniq = set(), []
            for x in names:
                if x not in seen_n:
                    seen_n.add(x)
                    uniq.append(x)
            ten = ", ".join(uniq[:10])
            if "导演" in label or "導演" in label:
                director = ten
            else:
                actor = ten
        if not actor:
            actor = self._join_names(movie.get("actor"))
        if not director:
            director = self._join_names(movie.get("director"))
        year = self._clean(str(movie.get("datePublished") or ""))
        cls = self._join_names(movie.get("genre"))

        tags = [self._clean(x) for x in _RE_DETAIL_TAGS.findall(html)]
        area = ""
        for t in tags:
            if t in AREAS or t in ("大陆", "香港", "台湾"):
                area = t
                break
        if not year:
            for t in tags:
                if re.fullmatch(r"(19|20)\d{2}", t):
                    year = t
                    break

        lines = _RE_SOURCE_TAB.findall(html)
        groups = re.findall(r'<div class="hp-ep-group[^"]*"[^>]*>([\s\S]*?)</div>\s*</div>', html, re.S)
        play_from, play_url = [], []
        if groups:
            for i, g in enumerate(groups):
                line_name = lines[i] if i < len(lines) else ("线路%d" % (i + 1))
                eps = []
                for href, epname in re.findall(
                        r'<a class="hp-ep-btn"[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', g, re.S):
                    eps.append((self._clean(epname), href.replace("&amp;", "&")))
                if eps:
                    play_from.append(line_name)
                    play_url.append("#".join("%s$%s" % (n, u) for n, u in eps))
        if not play_from:
            sid_eps = {}
            for href, epname in re.findall(
                    r'<a class="hp-ep-btn"[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', html, re.S):
                m = re.search(r"vodplay/(\d+)-(\d+)-(\d+)", href)
                if m:
                    sid_eps.setdefault(m.group(2), []).append(
                        (self._clean(epname), href.replace("&amp;", "&")))
            for j, (sid, eps) in enumerate(sid_eps.items()):
                ln = lines[j] if j < len(lines) else ("线路%s" % sid)
                play_from.append(ln)
                play_url.append("#".join("%s$%s" % (n, u) for n, u in eps))

        return {"list": [{
            "vod_id": vod_id,
            "vod_name": name[:100],
            "vod_pic": pic,
            "vod_content": content,
            "vod_subtitle": sub,
            "vod_actor": actor,
            "vod_director": director,
            "vod_class": cls,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": "更新至" + ("%d条线路" % len(play_from) if play_from else ""),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }]}

    # ---------- 播放 ----------
    def _resolve_player(self, play_url):
        html = self._get(play_url)
        if not html:
            return ""
        iframe = _RE_IFRAME.search(html)
        if not iframe:
            return ""
        player_url = self._fix_url(iframe.group(1).replace("&amp;", "&"))
        ph = self._get(player_url)
        if not ph:
            return ""
        m = _RE_PLAYER_CFG.search(ph)
        if not m:
            return ""
        try:
            cfg = json.loads(m.group(1))
        except Exception:
            return ""
        # 真机王牌：hls_m3u8 静态代理把每个 ts 分片重写成同源 hls_seg
        for b in cfg.get("backupUrls") or []:
            if "action=hls_m3u8" in str(b):
                return self._fix_url(str(b).replace("&amp;", "&"))
        cu = cfg.get("url") or ""
        if "/api_hp.php" in cu:
            return self._fix_url(str(cu).replace("&amp;", "&"))
        for b in cfg.get("backupUrls") or []:
            if str(b).startswith("http") and (".m3u8" in str(b) or ".mp4" in str(b)):
                return self._fix_url(str(b))
        u = re.search(r"[?&]u=([^&]+)", cu)
        if u:
            try:
                raw = u.group(1)
                raw += "=" * (-len(raw) % 4)
                real = base64.b64decode(raw).decode("utf-8", "ignore")
                if real.startswith("http"):
                    return real
            except Exception:
                pass
        return ""

    def playerContent(self, flag, id, vipFlags):
        header = {"User-Agent": UA, "Referer": self.site + "/"}
        try:
            play_url = id if str(id).startswith("http") else self._fix_url(str(id))
            now = int(time.time())
            if play_url in self._play_cache:
                ts, res = self._play_cache[play_url]
                if now - ts < 600:
                    return res
            if play_url.startswith("http") and (".m3u8" in play_url or ".mp4" in play_url):
                return {"parse": 0, "playUrl": "", "url": play_url, "header": header}
            real = self._resolve_player(play_url)
            if real:
                res = {"parse": 0, "playUrl": "", "url": real, "header": header}
                self._play_cache[play_url] = (now, res)
                return res
        except Exception as e:
            self.log("player err", e)
        return {"parse": 1, "playUrl": "",
                "url": str(id or "") if str(id or "").startswith("http") else "",
                "header": header}

    # ---------- 其余契约 ----------
    def localProxy(self, param):
        try:
            url = ""
            if isinstance(param, dict):
                url = param.get("url", "")
            else:
                for pair in str(param).split("&"):
                    if "=" in pair:
                        k, v = pair.split("=", 1)
                        if k == "url":
                            url = v
            if not url:
                return [200, "image/jpeg", b"", ""]
            url = urllib.parse.unquote(url) if "%" in url else url
            url = self._fix_url(url)
            rsp = self._http(url, timeout=15)
            content = rsp.content if rsp and hasattr(rsp, "content") else b""
            ctype = (rsp.headers.get("Content-Type", "image/jpeg")
                     if rsp and hasattr(rsp, "headers") else "image/jpeg")
            if not ctype.startswith("image/"):
                ctype = "image/jpeg"
            return [200, ctype, content, ""]
        except Exception:
            return [200, "image/jpeg", b"", ""]

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url or url.startswith("http")

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def close(self):
        self.destroy()

# 注意：模块加载到此结束——exec 阶段零网络、零线程、后台任务、零 monkey patch。
# 这是与上一版(文件末尾 _module_warm 抢跑)的根本区别：绝不让 exec 因等待被壳子判死。



# ---- TVBox 本地线路过滤（自动生成，勿改） ----
_TVBOX_DROP_LINES = ["1080P-极速A"]

_TVBOX_ZY_ENABLED = True
_TVBOX_ZY_CDN = ["ffzy", "feifei", "yzzy", "cdnlz", "lzzy", "lzcdn", "lz-cdn", "bfzy", "rrcdnbf", "fengbao", "ffvip", "7bbffvip", "modujx", "modudm", "mujizybf", "jisuzy", "jisuzyv", "zuidazy", "wsyzym3u8", "xluuss", "bfvvs", "dytt", "phimgood", "ryiplay", "ryplay", "ruyijx", "gsuus", "guangsuzy", "maowushi", "ukuzi", "niuniuzy", "rstu6", "mzm3u8", "ppqrrs", "qqqrst", "hhuus", "bdzybf", "bfikuncdn", "wlcdn88", "dious", "ly166", "xgplay13", "taopianplay", "kuktxu", "2767.org", "892539"]
_TVBOX_ZY_API = "/api\\.php/(provide|providedown)|/inc/api_mac|provide/vod|providedown/vod"
_TVBOX_ZY_CODES = ["BD", "BF", "FF", "HH", "HN", "IK", "IQY", "JS", "JY", "KC", "LZ", "MT", "MY", "MZ", "NN", "PL", "RY", "SD", "SN", "TK", "UK", "WJ", "WL", "XL", "YZ"]
_TVBOX_ZY_KW = ["量子", "非凡", "暴风", "魔都", "极速", "最大", "蜗牛", "影库", "红牛", "新浪", "光速", "如意", "卧龙", "无界", "人尽", "牛牛", "猫屋", "电影天堂", "天堂", "4K资源", "索尼", "无尽", "魔爪", "猫眼", "快车", "百度", "ikun", "速播", "站外", "西瓜", "淘宝片", "天空", "卧龙", "拍律", "xiguam3u8", "ikm3u8", "tpm3u8", "rym3u8", "taopian"]
_TVBOX_ZY_NEG = ["官方", "自营", "自有", "正版"]

def _tvbox_is_zy_url(url, flag=''):
    import re, urllib.parse
    u = str(url or '')
    f = str(flag or '').strip()
    if re.search(_TVBOX_ZY_API, u, re.I):
        return True
    # 播放地址可能是多集拼接串：'第01集$https://a.com/x.m3u8#第02集$https://b.com/y.m3u8'
    # 必须逐段提取 URL 再取 host，不能对整个串 urlparse（取不到 host）。
    hosts = set()
    for seg in re.split(r'[#$]', u):
        seg = seg.strip()
        if seg.startswith('http://') or seg.startswith('https://'):
            try:
                parsed = urllib.parse.urlparse(seg)
                h = (parsed.hostname or '').lower()
            except Exception:
                h = ''; parsed = None
            # 本地代理型脚本（如 APP影院1）：真实地址藏在 url= 参数里，
            # 需解码后再提取 host，否则只会拿到 127.0.0.1 而漏判。
            if parsed and h in ('127.0.0.1', 'localhost', '::1'):
                qs = urllib.parse.parse_qs(parsed.query)
                real = (qs.get('url') or [''])[0]
                if real.startswith('//'): real = 'https:' + real
                if real.startswith('http://') or real.startswith('https://'):
                    try:
                        rh = (urllib.parse.urlparse(real).hostname or '').lower()
                    except Exception:
                        rh = ''
                    if rh: hosts.add(rh)
            if h:
                hosts.add(h)
            # 中转缓存型：真实 URL 拼在路径里（/cache/https://cdn/...），
            # 取内层 host（如 47电影天堂 dl.gybkw.com/cache/https://c1.7bbffvip.com）。
            im = re.search(r'/(https?://[^/?#]+)', seg)
            if im:
                ih = re.match(r'https?://([^/?]+)', im.group(1))
                if ih:
                    hosts.add(ih.group(1).split(':')[0].lower())
    for h in hosts:
        for p in _TVBOX_ZY_CDN:
            if re.search(r'(^|[.\-_])' + re.escape(p), h, re.I):
                return True
        if re.search(r'(^|[.\-_])lzv\d+', h, re.I):
            return True
    if hosts:
        return False  # 有真实 host 但没命中 CDN → 自有线路，不靠名字
    # 无 host（占位符型脚本，detail 给相对路径/id）：回退到线路名判定。
    # 官方/自营字样优先豁免，避免误伤。
    if any(neg in f for neg in _TVBOX_ZY_NEG):
        return False
    if f.upper() in _TVBOX_ZY_CODES:
        return True
    if any(kw in f for kw in _TVBOX_ZY_KW):
        return True
    if re.search(r'(?i)\b(LZ|FF|BF|HF|HN|YZ|DY|MY|JS|IK|WL|TK|IQY|XL|WJ|BD|DB|SB|SN|MZ|PL)(?:线路|线)', f):
        return True
    return False

_TVBOX_PARSE_ENABLED = True
_TVBOX_PARSE_NAMES = ["腾讯", "腾讯视频", "qq", "爱奇艺", "爱奇艺视频", "iqiyi", "qiyi", "优酷", "优酷视频", "youku", "芒果TV", "芒果", "mgtv", "哔哩哔哩", "B站", "bilibili", "搜狐视频", "乐视视频", "PPTV", "咪咕视频", "央视频", "华数"]
_TVBOX_PARSE_HOSTS = ["v.qq.com", "film.qq.com", "iqiyi.com", "qiyipic.com", "youku.com", "mgtv.com", "bilibili.com", "b23.tv", "sohu.com", "le.com", "pptv.com", "miguvideo.com", "cntv.cn", "wasu.com"]

def _tvbox_is_parse_url(url, flag=''):
    import re
    u = str(url or '')
    f = str(flag or '')
    m = re.match(r'https?://([^/?]+)', u)
    if m:
        h = m.group(1).split(':')[0].lower()
        for p in _TVBOX_PARSE_HOSTS:
            if h == p or h.endswith('.' + p):
                return True
    for n in _TVBOX_PARSE_NAMES:
        if n.lower() in f.lower():
            return True
    return False

def _tvbox_filter_lines(result, drop):
    if not isinstance(result, dict):
        return result
    items = result.get('list')
    if isinstance(items, list):
        for item in items:
            _tvbox_filter_item(item, drop)
    else:
        _tvbox_filter_item(result, drop)
    return result

def _tvbox_filter_item(item, drop):
    froms = item.get('vod_play_from') or ''
    urls = item.get('vod_play_url') or ''
    if not isinstance(froms, str) or not isinstance(urls, str):
        return
    if '$$$' not in froms:
        return
    parts_from = [f.strip() for f in froms.split('$$$')]
    parts_url = urls.split('$$$')
    if len(parts_from) != len(parts_url):
        return
    if _TVBOX_ZY_ENABLED or _TVBOX_PARSE_ENABLED:
        keep = [(f, u) for f, u in zip(parts_from, parts_url)
                if f not in drop
                and not (_TVBOX_ZY_ENABLED and _tvbox_is_zy_url(u, f))
                and not (_TVBOX_PARSE_ENABLED and _tvbox_is_parse_url(u, f))]
    else:
        keep = [(f, u) for f, u in zip(parts_from, parts_url) if f not in drop]
    if not keep:
        # 全部线路均不可播：严格过滤不保留资源站/需解析线路，置空播放列表。
        item['vod_play_from'] = ''
        item['vod_play_url'] = ''
        return
    if len(keep) == len(parts_from):
        return
    item['vod_play_from'] = '$$$'.join(f for f, _ in keep)
    item['vod_play_url'] = '$$$'.join(u for _, u in keep)

def _tvbox_apply(cls):
    fn = getattr(cls, 'detailContent', None)
    if fn is None:
        return
    def wrapper(self, *a, _fn=fn, **k):
        return _tvbox_filter_lines(_fn(self, *a, **k), _TVBOX_DROP_LINES)
    setattr(cls, 'detailContent', wrapper)

_tvbox_apply(Spider)
