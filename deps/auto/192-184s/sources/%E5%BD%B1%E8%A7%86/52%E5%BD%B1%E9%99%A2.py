# -*- coding: utf-8 -*-
# VERSION: v2-20261212  分层分类版（顶栏 6 个一级栏目；35 个细分类放入“类型”筛选器）
# 判断是否新版：导入后顶栏只有 6 项——电影/电视剧/综艺/动漫/短剧/影视解说，且点“类型”能看到二级分类即为新版
# =============================================================================
# 52影院 (52vod.cc) TVBox Python 源  —— 单文件自包含，无需任何第三方依赖
# -----------------------------------------------------------------------------
# 适用壳子：支持 Python 蜘蛛（.py 源）的 TVBox 系壳，如
#   红苹果影视 / TVBox HPP 插件中心 / 影视仓 Python 版 / CatVod Python 版 等
#   托管方式：把本文件放到任意可直链访问的 HTTP 静态空间，源地址填该 .py 的 URL
# 若你的壳子不支持 .py 源，请改用同目录的 52vod_api.py（HTTP JSON 接口，
# 任何壳子都能吃），或把本文件里的 Spider 换成 HTTP 端口方案。
# -----------------------------------------------------------------------------
# 站点要点（已实测）
#   列表：/index.php/ajax/data.html?mid=1&limit=30&page=N&tid=T  纯 JSON，站点硬限制
#         page<=20、limit<=30，超限会静默回落第 1 页 —— 本源已做兜底，不会死循环
#   详情：/52kan/{id}/  解析线路 tab + 每集播放页 /52tv/{id}-{sid}-{nid}/
#   播放：播放页内 var player_aaaa={...} 里的 url 就是 m3u8 直链，encrypt=0 无加密
#   搜索：/index.php/ajax/suggest?mid=1&wd=关键词&limit=60   纯 JSON，一次请求出结果
# -----------------------------------------------------------------------------
# 加速设计
#   1) 列表/搜索全走 JSON 接口，不解析 HTML（比抓页面快一倍以上）
#   2) requests 连接池复用 + 分类/详情/播放地址三级 TTL 缓存
#   3) detailContent 只发 1 个请求，同时后台线程预解析各线路首集 m3u8
#      —— 用户点播放时直接命中缓存，几乎零等待
#   4) playerContent 返回 m3u8 直链（parse=0），不做二次跳转/解密
#   5) 线路按实测首包速度排序：BF > SN > IK > SDZY > FF > YZ > DY
#   6) 播放请求带 UA + Referer，规避部分 CDN 403 导致的黑屏
# =============================================================================
import re
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor

BASE = "https://www.52vod.cc"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": BASE + "/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# 分类树：一级分类进壳子顶栏，二级分类做成该一级分类下的"类型"筛选器
CAT_TREE = [
    ("1", u"电影", [("1", u"全部"), ("6", u"动作片"), ("7", u"喜剧片"), ("8", u"爱情片"),
                   ("9", u"科幻片"), ("10", u"恐怖片"), ("11", u"剧情片"),
                   ("12", u"战争片"), ("20", u"纪录片")]),
    ("2", u"电视剧", [("2", u"全部"), ("13", u"国产剧"), ("14", u"港台剧"),
                      ("15", u"日韩剧"), ("16", u"欧美剧"), ("21", u"海外剧")]),
    ("3", u"综艺", [("3", u"全部"), ("22", u"大陆综艺"), ("23", u"日韩综艺"),
                    ("24", u"港台综艺"), ("25", u"欧美综艺")]),
    ("4", u"动漫", [("4", u"全部"), ("26", u"国产动漫"), ("27", u"日韩动漫"),
                    ("28", u"港台动漫"), ("29", u"欧美动漫"), ("30", u"海外动漫"),
                    ("31", u"动画片")]),
    ("5", u"短剧", [("5", u"全部"), ("17", u"女频恋爱"), ("18", u"反转爽剧"),
                    ("32", u"古装仙侠"), ("33", u"年代穿越"), ("34", u"脑洞悬疑"),
                    ("35", u"现代都市")]),
    ("yjs", u"影视解说", [("yjs", u"全部")]),
]
# 一级分类（壳子顶栏只显示这 6 个）
CATS = [(t, n) for t, n, _subs in CAT_TREE]
TYPE_NAMES = dict(CATS)

# 父分类 -> 允许的子分类 tid 集合（用于校验 extend 里的 type）
SUB_OF = {}
for _p, _pn, _subs in CAT_TREE:
    SUB_OF[_p] = set(sv for sv, _sn in _subs)

# TVBox filters：每个一级分类挂一个"类型"筛选行
FILTERS = {}
for _p, _pn, _subs in CAT_TREE:
    if len(_subs) <= 1:
        continue
    FILTERS[_p] = [{
        "key": "type",
        "name": u"类型",
        "value": [{"n": sn, "v": ("" if sv == _p else sv)} for sv, sn in _subs],
    }]


def ext_val(extend, keys=("type", "class", "cate", "tid2", "sub")):
    """从壳子回传的 extend 取二级分类 tid，兼容 dict / JSON 串 / k=v&k=v 三种形态"""
    if not extend:
        return ""
    if isinstance(extend, (list, tuple)):
        extend = extend[0] if extend else ""
    if isinstance(extend, str):
        t = extend.strip()
        if not t:
            return ""
        if t.startswith("{"):
            try:
                extend = json.loads(t)
            except Exception:
                extend = {}
        else:
            d = {}
            for kv in t.split("&"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    d[k] = v
            extend = d
    if isinstance(extend, dict):
        for k in keys:
            v = extend.get(k)
            if isinstance(v, (list, tuple)):
                v = v[0] if v else ""
            if v is None:
                continue
            s2 = str(v).strip()
            if s2 and s2.lower() not in ("null", "none", "true", "false", u"全部", "0"):
                return s2
    return ""


def pick_tid(tid, sub=None):
    """把 一级 tid + 子分类 sub 折算成真正请求用的 tid"""
    tid = str(tid or "")
    sub = str(sub or "")
    if not sub or sub == tid:
        return tid
    allowed = SUB_OF.get(tid)
    if allowed and sub in allowed:
        return sub
    return tid


# 站点硬限制：page 最大 20，limit 最大 30
MAX_PAGE = 20
PAGE_LIMIT = 30
# 播放页解析并发数
PLAY_WORKERS = 10
PLAY_TIMEOUT = 6
CACHE_TTL = 600          # 秒
PLAY_CACHE_TTL = 1800

# 线路优先级：实测首包耗时从低到高，越前越先起播（BF 0.48s / SN 0.70s / IK 0.78s）
LINE_PRIORITY = ["BF", "SN", "IK", "SDZY", "FF", "YZ", "DY"]

_RE_KAN = re.compile(r'<a href="/52kan/(\d+)/" class="tcl-img" title="([^"]*)"'
                     r'(?:[^>]*>\s*(?:<[^>]+>\s*)*<[^>]*data-original="([^"]*)"[^>]*>)?')
_RE_TAB = re.compile(r'switch="tab_con_playlist_(\d+)"><a href="javascript:void\(0\);"'
                     r'[^>]*>([^<]+)</a>')
_RE_TABBLOCK = re.compile(r'id="tab_con_playlist_(\d+)"')
_RE_EP = re.compile(r'href="(/52tv/(\d+)-(\d+)-(\d+)/)"[^>]*>([^<]+)</a>')
_RE_PLAYER = re.compile(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>', re.S)
_RE_PURL = re.compile(r'"url"\s*:\s*"([^"]+)"')
_RE_IMG = re.compile(r'data-original="([^"]+)"')


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
try:
    import requests
    _SESS = requests.Session()
    _SESS.headers.update(HEADERS)
    _ADAPTER_OK = True
    try:
        from requests.adapters import HTTPAdapter
        _ad = HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=0)
        _SESS.mount("https://", _ad)
        _SESS.mount("http://", _ad)
    except Exception:
        pass

    def _txt(url, referer=None, timeout=8.0):
        h = {}
        if referer:
            h["Referer"] = referer
        r = _SESS.get(url, headers=h or None, timeout=timeout)
        r.encoding = "utf-8"
        return r.text
except ImportError:  # 无 requests 时退化到 urllib
    import gzip
    import urllib.request
    import urllib.error

    def _txt(url, referer=None, timeout=8.0):
        h = dict(HEADERS)
        if referer:
            h["Referer"] = referer
        h["Accept-Encoding"] = "gzip"
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "ignore")


def _get(url, referer=None, timeout=8.0, retry=2):
    last = None
    for i in range(retry + 1):
        try:
            return _txt(url, referer, timeout)
        except Exception as e:
            last = e
            time.sleep(0.3 + i * 0.4)
    raise last


def _json_get(url, referer=None, timeout=8.0, retry=2):
    return json.loads(_get(url, referer, timeout, retry))


# ----------------------------------------------------------------------------
# 缓存
# ----------------------------------------------------------------------------
class _Cache(object):
    def __init__(self, ttl=CACHE_TTL, size=1024):
        self.ttl = ttl
        self.size = size
        self.d = {}
        self.lock = threading.Lock()

    def get(self, k):
        with self.lock:
            v = self.d.get(k)
            if not v:
                return None
            if time.time() - v[0] > self.ttl:
                self.d.pop(k, None)
                return None
            return v[1]

    def set(self, k, val):
        with self.lock:
            if len(self.d) > self.size:
                self.d.clear()
            self.d[k] = (time.time(), val)

    def pop(self, k):
        with self.lock:
            self.d.pop(k, None)


_LIST_CACHE = _Cache(CACHE_TTL, 256)
_DETAIL_CACHE = _Cache(CACHE_TTL, 256)
_PLAY_CACHE = _Cache(PLAY_CACHE_TTL, 4096)
_POOL = ThreadPoolExecutor(max_workers=12)          # 首页/预热
_PLAY_POOL = ThreadPoolExecutor(max_workers=16)     # 播放地址批量解析（独立，互不抢）


def _abs(u):
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http"):
        return u
    if u.startswith("/"):
        return BASE + u
    return BASE + "/" + u


def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


# ----------------------------------------------------------------------------
# 列表（走站点 ajax JSON，比抓 HTML 快一倍以上）
# ----------------------------------------------------------------------------
def _ajax(tid, page=1, limit=PAGE_LIMIT):
    url = "%s/index.php/ajax/data.html?mid=1&limit=%d&page=%d&tid=%s" % (
        BASE, limit, page, tid)
    return _json_get(url, timeout=8.0)


def _item2vod(x):
    vid = str(x.get("vod_id") or "")
    if not vid:
        return None
    name = (x.get("vod_name") or "").strip()
    if not name:
        return None
    t1 = x.get("type_1") or {}
    t2 = x.get("type") or {}
    cls = []
    for t in (t1, t2):
        n = (t.get("type_name") or "").strip() if isinstance(t, dict) else ""
        if n and n not in cls:
            cls.append(n)
    vod = {
        "vod_id": vid,
        "vod_name": name,
        "vod_pic": _abs(x.get("vod_pic") or x.get("vod_pic_thumb") or ""),
        "vod_remarks": (x.get("vod_remarks") or "").strip(),
        "vod_year": str(x.get("vod_year") or "").strip(),
        "vod_area": (x.get("vod_area") or "").strip(),
        "vod_lang": (x.get("vod_lang") or "").strip(),
        "vod_actor": (x.get("vod_actor") or "").strip(),
        "vod_director": (x.get("vod_director") or "").strip(),
        "vod_class": ",".join(cls),
        "type_name": (t2.get("type_name") or t1.get("type_name") or "") if isinstance(t2, dict) else "",
        "vod_content": _clean(x.get("vod_blurb") or x.get("vod_content") or ""),
    }
    return vod


def _parse_list_html(html):
    out, seen = [], set()
    for m in re.finditer(r'<a href="/52kan/(\d+)/" class="tcl-img" title="([^"]*)"', html):
        vid, name = m.group(1), _clean(m.group(2))
        if vid in seen or not name:
            continue
        seen.add(vid)
        out.append({"vod_id": vid, "vod_name": name, "vod_pic": "", "vod_remarks": ""})
    # 补封面：按出现顺序取 data-original
    pics = _RE_IMG.findall(html)
    pics = [_abs(p) for p in pics if "/upload/" in p]
    for i, v in enumerate(out):
        if i < len(pics):
            v["vod_pic"] = pics[i]
    return out


def category(tid, pg=1, sub=""):
    """分类列表。tid 为一级分类，sub 为二级分类 tid（见 FILTERS）；
    pg 超过站点上限时返回空页，避免壳子死循环。"""
    tid = pick_tid(tid, sub)
    try:
        pg = int(pg)
    except Exception:
        pg = 1
    if pg < 1:
        pg = 1
    ck = "cat|%s|%d" % (tid, pg)
    hit = _LIST_CACHE.get(ck)
    if hit:
        return hit

    if tid in ("yjs", "影视解说"):
        vods = _parse_yjs() if pg == 1 else []
        res = {"list": vods, "page": pg, "pagecount": 1, "total": 18, "limit": 30}
        _LIST_CACHE.set(ck, res)
        return res

    if pg > MAX_PAGE:
        return {"list": [], "page": pg, "pagecount": MAX_PAGE, "total": 0, "limit": PAGE_LIMIT}

    try:
        data = _ajax(tid, pg, PAGE_LIMIT)
    except Exception:
        data = None
    if not data or data.get("code") != 1:
        return {"list": [], "page": pg, "pagecount": MAX_PAGE, "total": 0, "limit": PAGE_LIMIT}

    # 站点 page 超限会静默回落到第 1 页，这里做一次兜底，返回空页
    if int(data.get("page") or 0) != pg:
        return {"list": [], "page": pg, "pagecount": MAX_PAGE, "total": 0, "limit": PAGE_LIMIT}

    vods = [v for v in (_item2vod(x) for x in data.get("list") or []) if v]
    total = int(data.get("total") or 0)
    pcs = max(1, (total + PAGE_LIMIT - 1) // PAGE_LIMIT)
    res = {"list": vods, "page": pg, "pagecount": min(pcs, MAX_PAGE),
           "total": total, "limit": PAGE_LIMIT}
    _LIST_CACHE.set(ck, res)
    return res


def _parse_yjs():
    hit = _LIST_CACHE.get("yjs")
    if hit:
        return hit
    try:
        html = _get(BASE + "/52vod/yingshijieshuo/", timeout=8.0)
    except Exception:
        return []
    vods = _parse_list_html(html)
    _LIST_CACHE.set("yjs", vods)
    return vods


# ----------------------------------------------------------------------------
# 详情
# ----------------------------------------------------------------------------
def _line_sort_key(name):
    try:
        return (LINE_PRIORITY.index(name), name)
    except ValueError:
        return (len(LINE_PRIORITY), name)


def _parse_detail(html, vid):
    vod = {"vod_id": vid}
    m = re.search(r'<h1 class="l"><a[^>]*title="([^"]*)"', html) or \
        re.search(r"<h1[^>]*>\s*<a[^>]*title=\"([^\"]*)\"", html)
    vod["vod_name"] = _clean(m.group(1)) if m else ""
    m = re.search(r'<div class="img_wrapper lazyload" data-original="([^"]+)"', html) or _RE_IMG.search(html)
    vod["vod_pic"] = _abs(m.group(1)) if m else ""

    def _field(label):
        m = re.search(label + r"[:：]\s*(?:<[^>]+>)*\s*<span>(.*?)</span>", html, re.S)
        if not m:
            m = re.search(label + r"[:：]\s*([^<]{1,60})<", html)
        return _clean(m.group(1)) if m else ""

    vod["vod_actor"] = _field(u"主演")
    vod["vod_director"] = _field(u"导演")
    vod["vod_year"] = _field(u"年份")
    vod["vod_area"] = _field(u"地区")
    vod["vod_lang"] = _field(u"语言")
    vod["vod_remarks"] = _field(u"状态")
    m = re.search(r'简介[:：]\s*(?:<[^>]+>)*\s*(?:<a[^>]*>[^<]*</a>)?\s*<span>(.*?)</span>', html, re.S)
    vod["vod_content"] = _clean(m.group(1)) if m else ""
    cls = re.findall(r'href="/52vodfl/\d+----[^"]*"[^>]*>([^<]+)</a>', html)
    vod["vod_class"] = ",".join(dict.fromkeys([_clean(c) for c in cls if _clean(c)]))
    # 面包屑：首页 » 一级分类 » 影片名
    bc = []
    m = re.search(r'您当前的位置[：:](.*?)</div>', html, re.S)
    if m:
        names = [_clean(x) for x in re.findall(r'<a[^>]*>(.*?)</a>', m.group(1), re.S)]
        bc = [n for n in names if n and n not in (u"首页",)]
        if bc and bc[-1] == vod.get("vod_name"):
            bc = bc[:-1]
    vod["breadcrumb"] = bc

    # 线路 + 分集
    tabs = _RE_TAB.findall(html)
    blocks = {}
    idxs = [(m.group(1), m.start()) for m in _RE_TABBLOCK.finditer(html)]
    for i, (n, pos) in enumerate(idxs):
        end = idxs[i + 1][1] if i + 1 < len(idxs) else len(html)
        blocks[n] = html[pos:end]

    lines = []
    for n, name in tabs:
        eps = _RE_EP.findall(blocks.get(n, ""))
        if not eps:
            continue
        urls = ["%s$%s" % (_clean(e[4]) or ("第%d集" % (k + 1)), _abs(e[0]))
                for k, e in enumerate(eps)]
        lines.append({"name": _clean(name) or ("线路" + n), "urls": urls})
    lines.sort(key=lambda x: _line_sort_key(x["name"]))
    vod["lines"] = lines
    vod["vod_play_from"] = "$$$".join(l["name"] for l in lines)
    vod["vod_play_url"] = "$$$".join("#".join(l["urls"]) for l in lines)
    return vod


def detail(vid, warm=True):
    vid = str(vid).strip()
    if not vid.isdigit():
        return {"list": []}
    hit = _DETAIL_CACHE.get(vid)
    if hit:
        return {"list": [hit]}
    url = "%s/52kan/%s/" % (BASE, vid)
    try:
        html = _get(url, timeout=9.0, retry=1)
    except Exception:
        return {"list": []}
    vod = _parse_detail(html, vid)
    if not vod.get("vod_name"):
        return {"list": []}
    if not vod.get("vod_pic"):
        m = re.search(r'poster"\s+content="([^"]+)"', html) or re.search(r'og:image"\s+content="([^"]+)"', html)
        if m:
            vod["vod_pic"] = _abs(m.group(1))
    vod["type_name"] = (vod.get("breadcrumb") or [""])[-1] or \
        (vod.get("vod_class", "").split(",")[-1] if vod.get("vod_class") else "")
    _DETAIL_CACHE.set(vid, vod)
    if warm and vod.get("lines"):
        _warm(vod["lines"])
    return {"list": [vod]}


def _warm(lines):
    """后台预解析每条线路首集的 m3u8，用户点开即秒开"""
    todo = []
    for l in lines[:4]:
        if not l["urls"]:
            continue
        u = l["urls"][0].split("$", 1)[-1]
        if _PLAY_CACHE.get(u) is None:
            todo.append(u)
    if not todo:
        return
    for u in todo:
        try:
            _POOL.submit(resolve_play, u)
        except Exception:
            pass


# ----------------------------------------------------------------------------
# 播放地址解析
# ----------------------------------------------------------------------------
def resolve_play(play_url):
    """播放页 -> m3u8 直链（带缓存）"""
    hit = _PLAY_CACHE.get(play_url)
    if hit:
        return hit
    try:
        html = _get(play_url, referer=BASE + "/", timeout=PLAY_TIMEOUT, retry=1)
    except Exception:
        return ""
    url = ""
    m = _RE_PLAYER.search(html)
    if m:
        raw = m.group(1)
        try:
            j = json.loads(raw.replace("\\/", "/"))
            url = (j.get("url") or "").strip()
            if url.startswith("//"):
                url = "https:" + url
        except Exception:
            m2 = _RE_PURL.search(raw)
            if m2:
                url = m2.group(1).replace("\\/", "/")
    if not url:
        m2 = _RE_PURL.search(html)
        if m2:
            url = m2.group(1).replace("\\/", "/")
    if url:
        _PLAY_CACHE.set(play_url, url)
    return url


# ----------------------------------------------------------------------------
# 搜索（suggest 接口，纯 JSON，一次请求）
# ----------------------------------------------------------------------------
def search(wd, pg=1):
    wd = (wd or "").strip()
    if not wd:
        return {"list": [], "page": 1, "pagecount": 1, "total": 0}
    ck = "s|%s|%s" % (wd, pg)
    hit = _LIST_CACHE.get(ck)
    if hit:
        return hit
    from urllib.parse import quote
    url = "%s/index.php/ajax/suggest?mid=1&wd=%s&limit=60" % (BASE, quote(wd))
    try:
        data = _json_get(url, timeout=7.0, retry=1)
    except Exception:
        data = None
    vods = []
    if data and data.get("code") == 1:
        for x in data.get("list") or []:
            v = {"vod_id": str(x.get("id")),
                 "vod_name": (x.get("name") or "").strip(),
                 "vod_pic": _abs(x.get("pic") or ""),
                 "vod_remarks": ""}
            if v["vod_id"] and v["vod_name"]:
                vods.append(v)
    res = {"list": vods, "page": 1, "pagecount": 1, "total": len(vods)}
    _LIST_CACHE.set(ck, res)
    return res


# ----------------------------------------------------------------------------
# 预填播放地址（JSON 接口必需：并发把每一集的 m3u8 解析出来）
# ----------------------------------------------------------------------------
def fill_play_urls(vod, workers=PLAY_WORKERS, only_first_line=False, timeout=25):
    if vod.get("_filled"):
        return vod
    lines = vod.get("lines") or []
    if not lines:
        vod["_filled"] = True
        return vod
    targets = lines[:1] if only_first_line else lines
    jobs = []
    for l in targets:
        for ep in l["urls"]:
            jobs.append((l, ep))
    t0 = time.time()

    def _one(pair):
        l, ep = pair
        name, u = ep.split("$", 1)
        return pair, resolve_play(u)

    result = {}
    try:
        for pair, u in _PLAY_POOL.map(_one, jobs):
            result[id(pair)] = u
            if time.time() - t0 > timeout:
                pass
    except Exception:
        pass

    froms, urls = [], []
    for l in targets:
        eps = []
        for ep in l["urls"]:
            name, u = ep.split("$", 1)
            real = result.get(id((l, ep))) or resolve_play(u)
            eps.append("%s$%s" % (name, real or u))
        froms.append(l["name"])
        urls.append("#".join(eps))
    if not only_first_line:
        for l in lines[len(targets):]:
            froms.append(l["name"])
            urls.append("#".join(l["urls"]))
    vod["vod_play_from"] = "$$$".join(froms)
    vod["vod_play_url"] = "$$$".join(urls)
    vod["_filled"] = True
    return vod


# ----------------------------------------------------------------------------
# 首页预热：后台把常用分类第 1 页拉进缓存，用户切分类时直达
# ----------------------------------------------------------------------------
def warm_home(count=10):
    def _run():
        for tid, _name in CATS[:count]:
            try:
                category(tid, 1)
            except Exception:
                pass
    t = threading.Thread(target=_run)
    t.daemon = True
    t.start()
    return True


def home_mix(n=3, per=8):
    """首页推荐：并发取前 n 个分类第 1 页，去重混合（并发保证首屏快）"""
    out, seen = [], set()
    try:
        futs = [(_POOL.submit(category, t, 1), t) for t, _x in CATS[:n]]
    except Exception:
        return out
    for f, _t in futs:
        try:
            r = f.result(timeout=8)
        except Exception:
            continue
        for v in (r.get("list") or [])[:per]:
            vid = v.get("vod_id")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            out.append(v)
    return out

def cat_first(n=3):
    return CATS[:n]


# =============================================================================
# TVBox 蜘蛛入口
# =============================================================================
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    def getName(self):
        return u"52影院"

    def init(self, extend=""):
        # 后台预热常用分类，首页/切分类不空转
        try:
            warm_home(10)
        except Exception:
            pass
        return self

    # ---------------- 首页分类 ----------------
    def homeContent(self, filter):
        classes = [{"type_id": t, "type_name": n} for t, n in CATS]
        res = {"class": classes, "filters": FILTERS}
        try:
            mix = home_mix(3, 8)
            if mix:
                res["list"] = mix
        except Exception:
            pass
        return res

    def homeVideoContent(self):
        return self.homeContent(1)

    # ---------------- 分类列表 ----------------
    def categoryContent(self, tid, pg, filter, extend):
        sub = ext_val(extend)
        r = category(str(tid), pg, sub)
        return {
            "list": r.get("list") or [],
            "page": r.get("page") or 1,
            "pagecount": r.get("pagecount") or 1,
            "total": r.get("total") or 0,
            "limit": r.get("limit") or PAGE_LIMIT,
        }

    # ---------------- 详情（含全部线路/分集） ----------------
    def detailContent(self, ids):
        try:
            vid = ids[0] if isinstance(ids, (list, tuple)) else ids
            res = detail(str(vid))
            vod = (res.get("list") or [None])[0]
            if not vod:
                return {"list": []}
            # 清掉内部字段，避免个别壳子解析报错
            vod.pop("lines", None)
            vod.pop("breadcrumb", None)
            vod.pop("_filled", None)
            vod.setdefault("vod_id", str(vid))
            vod.setdefault("vod_name", "")
            vod.setdefault("vod_pic", "")
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        return search(key, pg)

    # ---------------- 播放（播放页 -> m3u8 直链） ----------------
    def playerContent(self, flag, id, vipFlags):
        url = ""
        try:
            url = resolve_play(id)
        except Exception:
            url = ""
        if not url:
            return {"parse": 0, "url": id, "header": dict(HEADERS)}
        return {"parse": 0, "url": url, "header": dict(HEADERS)}

    def localProxy(self, param):
        return None
