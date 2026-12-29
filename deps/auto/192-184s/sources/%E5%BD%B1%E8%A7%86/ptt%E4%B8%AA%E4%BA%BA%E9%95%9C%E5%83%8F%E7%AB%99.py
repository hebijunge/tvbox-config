#!/usr/bin/python
# -*- coding: utf-8 -*-
# PTT spider v08（详情预热池 + 起播快线 + 兄弟站三通道发现）
"""
v06 = 首加载优化（2026-10-05，用户反馈首加载太慢、弱网加载失败）：
参考已入库 qiqi233 v15 + av18 秒加载法：
- 磁盘缓存改持久化目录 _cdir()（脚本目录/.poolcache → /storage/emulated/0/ptpool → tempdir），
  替代裸 tempfile.gettempdir()（鱼壳沙盒下不持久，每次冷启动是首慢真凶之一）
- _domain() 永不阻塞：删掉 30s 同步探测；池空直接回种子[0]，后台线程补排名
- homeVideoContent 走推荐磁盘缓存（.ptthome 6h）：命中零网络秒回；未命中单次有界抓取；
  删掉"失败清池删缓存重试"死亡循环（弱网下 76s 卡死的真凶之二）
- _get 加 budget 总预算；_bg_health_check 改两阶段（先种子测活写池，再导航站发现合并）
"""
import json, os, re, time, base64, threading, tempfile
from urllib.parse import unquote, quote, urljoin
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
try:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    HAS_FUTURES = True
except Exception:
    HAS_FUTURES = False
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:  # 混合基类兜底
        def init(self, extend=""): pass
        def getName(self): return "PTT"
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False

UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"

# ---- 硬编码分类：首页零网络 ----
_CATS_BUILTIN = [
    ("/p/1", "🎬电影"),
    ("/p/3", "📺电视剧"),
    ("/p/4", "🎨动漫"),
    ("/p/2", "🎭综艺"),
    ("/p/66", "📱短剧"),
    ("/p/53", "⚽体育"),
]

# ---- 种子域名（2026-10-04 自 x99dh.cc encodedData 解出） ----
_DOMAINS_BUILTIN = [
    "https://ptt2.my",
    "https://ptt01.com",
    "https://ptt02.nl",
    "https://ptt02.cc",
    "https://ptt02.net",
    "https://ptt2.nl",
    "https://ptt02.com",
    "https://ptt2.art",
    "https://ptt2.one",
    "https://ptt01.ws",
    "https://ptt2.top",
]

# ---- 导航站（发布页）：实时抓取 PTT 线路 ----
# v07：导航站自身也做智能池化 —— 并发测活 + 失败沉底 + 磁盘缓存 + 后台刷新
_NAV_DOMAINS = [
    "https://x99dh.cc",
    "https://x99dh.vip",
    "https://x99dh.my",
]
_NAV_POOL = []          # [(nav_domain, latency_ms)] 按延迟升序
_NAV_POOL_TS = 0.0
_NAV_FAIL = {}          # nav -> 连续失败次数
_NAV_CHECKING = False

_CACHE_TTL = 3600 * 6  # 6 小时
_HOME_CACHE_TTL = 3600 * 6  # 首页推荐磁盘缓存 TTL（v06）

# v06 持久化缓存目录：脚本目录/.poolcache → /storage/emulated/0/ptpool → tempdir
# （裸 tempfile.gettempdir() 在鱼壳沙盒下不持久，是每次冷启动的真凶之一）
_CDIR = {}

def _cdir():
    if _CDIR:
        return _CDIR[0]
    cands = []
    try:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".poolcache"))
    except Exception:
        pass
    cands.append(os.path.join("/storage/emulated/0", "ptpool"))
    cands.append(tempfile.gettempdir())
    for d in cands:
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, ".probe")
            open(p, "wb").write(b"1")
            os.remove(p)
            _CDIR[0] = d
            return d
        except Exception:
            continue
    _CDIR[0] = tempfile.gettempdir()
    return _CDIR[0]


def _cache_file(name):
    return os.path.join(_cdir(), name)


_LEGACY_CACHE = os.path.join(tempfile.gettempdir(), "ptt_domain_pool.json")  # v05 旧缓存，兼容读取


def _http_get(url, timeout=10, referer=""):
    req = Request(url, headers={"User-Agent": UA, "Referer": referer or url})
    return urlopen(req, timeout=timeout).read().decode("utf-8", "replace")


def _decode_nav(html):
    """解 x99dh 导航站 encodedData：base64 套 URL 编码，取 PTT 卡片的全部镜像。"""
    m = re.search(r"encodedData\s*=\s*'([^']+)'", html or "")
    if not m:
        return []
    try:
        s = unquote(m.group(1))
        dec = base64.b64decode(s).decode("utf-8")
        data = json.loads(unquote(dec))
    except Exception:
        return []
    urls = []
    for c in data:
        if not isinstance(c, dict):
            continue
        if "三级片" in c.get("name", ""):
            # 主 url + urls[] 镜像
            if c.get("url"):
                urls.append(c["url"])
            for u in c.get("urls", []):
                uu = u.get("url") if isinstance(u, dict) else u
                if uu:
                    urls.append(uu)
            break
    # 只取域名部分去重
    seen, out = set(), []
    for u in urls:
        dm = re.match(r"(https?://[^/]+)", u or "")
        if dm and dm.group(1) not in seen:
            seen.add(dm.group(1))
            out.append(dm.group(1))
    return out


def _probe_with_latency(domain, timeout=8):
    """探测域名：返回 (domain, 延迟ms)，失败返回 None。"""
    import time as _t
    t0 = _t.time()
    try:
        html = _http_get(domain + "/enter", timeout=timeout)
        if len(html) > 10000 and re.search(r'href="/\d+"', html):
            return (domain, int((_t.time() - t0) * 1000))
    except Exception:
        pass
    return None

# ---- v07：导航站智能池（x99dh 自身也必须自愈）----

def _nav_probe(nav, timeout=6):
    """导航站测活：返回 (nav, 延迟ms)，失败 None。"""
    t0 = time.time()
    try:
        html = _http_get(nav + "/", timeout=timeout)
        if "encodedData" in html or len(html) > 5000:
            return (nav, int((time.time() - t0) * 1000))
    except Exception:
        pass
    return None


def _nav_health_check():
    """后台：导航站并发测活排名，写 _NAV_POOL + 磁盘缓存。绝不阻塞前台。"""
    global _NAV_POOL, _NAV_POOL_TS, _NAV_CHECKING
    if _NAV_CHECKING:
        return
    _NAV_CHECKING = True
    try:
        ranked = []
        cands = list(dict.fromkeys(_NAV_DOMAINS))
        try:
            if HAS_FUTURES and len(cands) > 1:
                with ThreadPoolExecutor(max_workers=3) as ex:
                    futs = {ex.submit(_nav_probe, n): n for n in cands}
                    for f in as_completed(futs, timeout=15):
                        try:
                            r = f.result()
                            if r:
                                ranked.append(r)
                        except Exception:
                            continue
            else:
                for n in cands:
                    r = _nav_probe(n)
                    if r:
                        ranked.append(r)
        except Exception:
            pass
        if ranked:
            ranked.sort(key=lambda x: x[1])
            _NAV_POOL = ranked
            _NAV_POOL_TS = time.time()
            try:
                json.dump({"ts": time.time(), "pool": ranked},
                          open(_cache_file("ptt_nav_pool.json"), "w", encoding="utf-8"))
            except Exception:
                pass
    finally:
        _NAV_CHECKING = False


def _nav_best():
    """取最优导航站：池有效→取首位；磁盘有→加载；全空→回种子[0]+后台测活。"""
    global _NAV_POOL, _NAV_POOL_TS
    if _NAV_POOL and time.time() - _NAV_POOL_TS < 3600:
        return _NAV_POOL[0][0]
    try:
        f = _cache_file("ptt_nav_pool.json")
        if os.path.exists(f):
            d = json.load(open(f, encoding="utf-8"))
            if time.time() - d.get("ts", 0) < 3600 and d.get("pool"):
                _NAV_POOL = [tuple(x) for x in d["pool"]]
                _NAV_POOL_TS = time.time()
                return _NAV_POOL[0][0]
    except Exception:
        pass
    try:
        t = threading.Thread(target=_nav_health_check, daemon=True)
        t.start()
    except Exception:
        pass
    return _NAV_DOMAINS[0]


def _brother_variants(domains):
    """v08 兄弟站变体生成：www/m 前缀 + 数字轮换 + TLD 保护域。"""
    out = set()
    for d in domains:
        dm = re.match(r"https?://([^/]+)", d or "")
        if not dm:
            continue
        host = dm.group(1)
        # www/m 前缀变体
        if not host.startswith("www."):
            out.add("https://www." + host)
            out.add("https://m." + host)
        # 数字轮换（ptt2 → ptt1/3/4...，ptt02 → ptt01/03...）
        mm = re.match(r"(.*?)(\d+)(.*)", host)
        if mm:
            pre, num, suf = mm.groups()
            for n in range(0, 20):
                if n != int(num):
                    out.add("https://%s%d%s" % (pre, n, suf))
        # TLD 保护域（ptt2.my → ptt2.com/net/cc...）
        parts = host.split(".")
        if len(parts) >= 2:
            base = ".".join(parts[:-1])
            for t in ("com", "net", "org", "cc", "tv", "co", "nl", "my"):
                if t != parts[-1]:
                    out.add("https://%s.%s" % (base, t))
    return sorted(out)


def _discover_from_page(html):
    """v08 活域首页反查：从 HTML 里抓所有 ptt 相关域（兄弟站+图床）。"""
    found = set()
    for d in re.findall(r"https?://([a-z0-9.-]*ptt[a-z0-9.-]*\.[a-z]{2,})", html or "", re.I):
        found.add("https://" + d.lower())
    return sorted(found)


def _nav_mark_fail(nav):
    """导航站失败沉底（连续 2 次），与主域池 _mark_fail 同构。"""
    global _NAV_POOL
    _NAV_FAIL[nav] = _NAV_FAIL.get(nav, 0) + 1
    if _NAV_FAIL[nav] >= 2 and len(_NAV_POOL) > 1:
        bad = [x for x in _NAV_POOL if x[0] == nav]
        good = [x for x in _NAV_POOL if x[0] != nav]
        if bad and good:
            _NAV_POOL = good + [(bad[0][0], 999999)]
            try:
                json.dump({"ts": time.time(), "pool": _NAV_POOL},
                          open(_cache_file("ptt_nav_pool.json"), "w", encoding="utf-8"))
            except Exception:
                pass


# v08：详情预热池（首开慢根治）—— categoryContent 返回后后台预抓前 N 条详情+首线路
_DETAIL_WARM = {}       # vid_path -> (ts, vod_dict)  详情缓存 30min
_PLAY_WARM = {}         # vid_path -> (ts, {sname: m3u8_url})  首线路播放页缓存 15min
_WARM_LOCK = threading.Lock()

class Spider(BaseSpider):
    # v04 智能域名池：[(domain, latency_ms), ...] 按延迟升序
    _pool = []
    _pool_ts = 0
    _checking = False   # 后台测活标志
    _fail = {}          # domain -> 连续失败次数

    def getName(self):
        return "PTT v08"

    def init(self, extend=""):
        # v06：同步预热磁盘池到内存（本地 IO，不做任何网络），再起后台线程补排名
        try:
            disk = self._rdisk()
            if disk:
                disk.sort(key=lambda x: x[1])
                Spider._pool = disk
                Spider._pool_ts = time.time()
        except Exception:
            pass
        try:
            t = threading.Thread(target=self._bg_health_check, daemon=True)
            t.start()
        except Exception:
            pass
        # v07：导航站池后台测活（不阻塞，磁盘有缓存直接复用）
        try:
            t2 = threading.Thread(target=_nav_health_check, daemon=True)
            t2.start()
        except Exception:
            pass

    # ---------- 智能域名池（v04） ----------
    def _rdisk(self):
        # v06：优先读持久化目录，兼容 v05 旧 tempdir 缓存
        for f in (_cache_file("ptt_domain_pool.json"), _LEGACY_CACHE):
            try:
                if os.path.exists(f):
                    d = json.load(open(f, encoding="utf-8"))
                    if time.time() - d.get("ts", 0) < _CACHE_TTL and d.get("pool"):
                        # 兼容旧格式 [domain] 和新格式 [[domain, latency]]
                        pool = d["pool"]
                        if pool and isinstance(pool[0], str):
                            pool = [(x, 9999) for x in pool]
                        return pool
            except Exception:
                continue
        return []

    def _wdisk(self, pool):
        try:
            json.dump({"ts": time.time(), "pool": pool},
                      open(_cache_file("ptt_domain_pool.json"), "w", encoding="utf-8"))
        except Exception:
            pass

    # v06 首页推荐磁盘缓存（qiqi233 .qqhome 模式）：命中则 homeVideoContent 零网络秒回
    def _rhome(self):
        try:
            f = _cache_file("ptt_home.json")
            if os.path.exists(f):
                d = json.load(open(f, encoding="utf-8"))
                if time.time() - d.get("ts", 0) < _HOME_CACHE_TTL and d.get("list"):
                    return d["list"]
        except Exception:
            pass
        return []

    def _whome(self, items):
        try:
            json.dump({"ts": time.time(), "list": items},
                      open(_cache_file("ptt_home.json"), "w", encoding="utf-8"))
        except Exception:
            pass

    def _probe_many(self, domains, timeout=40):
        """并发测活一批域，返回按延迟升序的 [(domain, ms)]。"""
        ranked = []
        cands = list(dict.fromkeys(domains))
        try:
            if HAS_FUTURES and len(cands) > 1:
                with ThreadPoolExecutor(max_workers=6) as ex:
                    futs = {ex.submit(_probe_with_latency, d): d for d in cands}
                    for f in as_completed(futs, timeout=timeout):
                        try:
                            r = f.result()
                            if r:
                                ranked.append(r)
                        except Exception:
                            continue
            else:
                for d in cands:
                    r = _probe_with_latency(d)
                    if r:
                        ranked.append(r)
        except Exception:
            pass
        ranked.sort(key=lambda x: x[1])
        return ranked

    def _bg_health_check(self):
        """v06 两阶段后台测活：先种子域并发测活写池（池子早可用），
        再导航站发现新镜像合并重排。全程不阻塞前台。"""
        if Spider._checking:
            return
        Spider._checking = True
        try:
            # 阶段一：种子域先行（快，池子先可用）
            ranked = self._probe_many(_DOMAINS_BUILTIN, timeout=40)
            if ranked:
                Spider._pool = ranked
                Spider._pool_ts = time.time()
                Spider._fail = {}  # 重置失败计数
                self._wdisk(ranked)
            # 阶段二：导航站实时发现新镜像（慢，合并）—— v07 走智能池
            nav_urls = []
            _nav_tried = set()
            for _attempt in range(3):   # 最多尝试 3 个导航站（失败沉底让位）
                nd = _nav_best()
                if not nd or nd in _nav_tried:
                    break
                _nav_tried.add(nd)
                try:
                    html = _http_get(nd + "/", timeout=8)
                    urls = _decode_nav(html)
                    if urls:
                        nav_urls = urls
                        break
                except Exception:
                    _nav_mark_fail(nd)
                    continue
            have = {x[0] for x in ranked}
            fresh = [u for u in nav_urls if u not in have and u not in _DOMAINS_BUILTIN]
            if fresh:
                ranked2 = self._probe_many(fresh, timeout=30)
                if ranked2:
                    merged = ranked + [r for r in ranked2 if r[0] not in have]
                    merged.sort(key=lambda x: x[1])
                    Spider._pool = merged
                    Spider._pool_ts = time.time()
                    Spider._fail = {}
                    self._wdisk(merged)
            # 阶段三：v08 兄弟站发现（www 变体 + 活域首页反查 + 数字轮换）
            try:
                all_cands = []
                # ① www/m 前缀变体 + 数字轮换
                vars1 = _brother_variants([x[0] for x in Spider._pool] or _DOMAINS_BUILTIN)
                have = {x[0] for x in Spider._pool}
                vars1 = [v for v in vars1 if v not in have]
                if vars1:
                    ranked_v = self._probe_many(vars1[:20], timeout=12)
                    all_cands += ranked_v
                # ② 活域首页反查
                if Spider._pool:
                    try:
                        html0 = _http_get(Spider._pool[0][0] + "/enter", timeout=8)
                        found = _discover_from_page(html0)
                        fresh2 = [f for f in found
                                  if f not in {x[0] for x in Spider._pool}
                                  and f not in {x[0] for x in all_cands}]
                        if fresh2:
                            ranked_f = self._probe_many(fresh2[:10], timeout=10)
                            all_cands += ranked_f
                    except Exception:
                        pass
                # 合并入池（去重 + 延迟排序 + 上限 15）
                if all_cands:
                    merged = list(Spider._pool)
                    seen2 = {x[0] for x in merged}
                    for d, ms in all_cands:
                        if d not in seen2:
                            merged.append((d, ms))
                            seen2.add(d)
                    merged.sort(key=lambda x: x[1])
                    Spider._pool = merged[:15]
                    Spider._pool_ts = time.time()
                    self._wdisk(Spider._pool)
            except Exception:
                pass
            # v06：后台顺手刷新推荐缓存（弱网下前台永不等待，后台慢慢补）
            try:
                if Spider._pool:
                    d0 = Spider._pool[0][0]
                    html = _http_get(d0 + "/enter", timeout=10, referer=d0 + "/")
                    items = self._cards(html)[:24]
                    if items:
                        self._whome(items)
            except Exception:
                pass
        except Exception:
            pass
        finally:
            Spider._checking = False
    def _mark_ok(self, domain):
        """成功清零该域失败计数（与 _mark_fail 的连续 2 次沉底配对）。"""
        if domain in Spider._fail:
            Spider._fail[domain] = 0

    def _mark_fail(self, domain):
        """标记域名失败；连续失败 2 次则降级到池尾。"""
        Spider._fail[domain] = Spider._fail.get(domain, 0) + 1
        if Spider._fail[domain] >= 2 and len(Spider._pool) > 1:
            # 把坏域移到池尾
            bad = [x for x in Spider._pool if x[0] == domain]
            good = [x for x in Spider._pool if x[0] != domain]
            if bad and good:
                # 坏域延迟设为极大，沉底
                Spider._pool = good + [(bad[0][0], 999999)]
                self._wdisk(Spider._pool)

    def _domain(self):
        """v06：永不阻塞。内存池有效→取最优；磁盘有→加载返回最优+后台刷新；
        全空→直接回种子[0]并起后台线程补排名（首域若失效由 _get failover 兜底）。"""
        if Spider._pool and time.time() - Spider._pool_ts < _CACHE_TTL:
            best = Spider._pool[0][0]
            # 顺手触发后台测活（静默，不阻塞）
            if not Spider._checking and time.time() - Spider._pool_ts > 1800:
                try:
                    t = threading.Thread(target=self._bg_health_check, daemon=True)
                    t.start()
                except Exception:
                    pass
            return best
        # 磁盘缓存
        disk = self._rdisk()
        if disk:
            disk.sort(key=lambda x: x[1])
            Spider._pool = disk
            Spider._pool_ts = time.time()
            try:
                t = threading.Thread(target=self._bg_health_check, daemon=True)
                t.start()
            except Exception:
                pass
            return disk[0][0]
        # 全空：不做同步探测，直接回种子[0]，后台补排名
        try:
            t = threading.Thread(target=self._bg_health_check, daemon=True)
            t.start()
        except Exception:
            pass
        return _DOMAINS_BUILTIN[0]

    def _get(self, url, timeout=10, referer="", budget=0):
        """带自动 failover 的 GET：当前域失败则静默切到次优域重试。
        v06：budget>0 时为本次调用设总耗时上限（单次≤6s），弱网下不拖死；
        budget=0 时保持原有行为。"""
        deadline = (time.time() + budget) if budget and budget > 0 else 0

        def _to(default):
            if not deadline:
                return default
            return max(2, min(6, deadline - time.time()))

        def _ok(u):
            dm = re.match(r"(https?://[^/]+)", u)
            if dm:
                self._mark_ok(dm.group(1))

        domain = self._domain()
        try:
            r = _http_get(url, timeout=_to(timeout), referer=referer)
            _ok(url)
            return r
        except Exception:
            # 标记失败并切到次优
            dm = re.match(r"(https?://[^/]+)", url)
            if dm:
                self._mark_fail(dm.group(1))
            if len(Spider._pool) > 1 and (not deadline or time.time() < deadline - 1):
                # 用池中次优域重构 URL 重试
                new_domain = Spider._pool[0][0]
                new_url = re.sub(r"^https?://[^/]+", new_domain, url)
                try:
                    r = _http_get(new_url, timeout=_to(timeout), referer=referer)
                    _ok(new_url)
                    return r
                except Exception:
                    pass
            raise

    # ---------- 首页：零网络 ----------
    def homeContent(self, filter):
        return {"class": [{"type_id": tid, "type_name": tn} for tid, tn in _CATS_BUILTIN],
                "filters": {}, "list": []}

    def homeVideoContent(self):
        # v06：推荐磁盘缓存（qiqi233 .qqhome 模式）——命中则零网络秒回；
        # 未命中单次有界抓取（budget=10），失败返回空列表，永不拖死首加载。
        # 删掉了 v05 的"失败清池删缓存重试"：弱网下那是 76 秒死亡循环。
        try:
            cached = self._rhome()
            if cached:
                return {"list": cached}
        except Exception:
            pass
        domain = self._domain()
        try:
            html = self._get(domain + "/enter", timeout=8, budget=10, referer=domain + "/")
            items = self._cards(html)[:24]
            if items:
                try:
                    self._whome(items)
                except Exception:
                    pass
                return {"list": items}
        except Exception:
            pass
        return {"list": []}

    # ---------- 列表 ----------
    def _cards(self, html):
        items, seen = [], set()
        # v03：图床用固定主域名 https://ptt2.my（导航站主推，实测全 200）
        # v02 用动态域名导致用户端大面积缺图，已回滚
        IMG_HOST = "https://ptt2.my"
        domain = self._domain()
        # 卡片：<a href="/675149"><img src="..." alt="TITLE">
        # （src 在前，alt 在后，顺序不定，分开提取）
        for m in re.finditer(r'<a[^>]*href="(/(\d+))"[^>]*>', html or ""):
            href, vid = m.group(1), m.group(2)
            if not vid or vid in seen:
                continue
            # 取 a 标签内 500 字符找 img 的 alt 和 src
            chunk = html[m.end():m.end()+500]
            am = re.search(r'alt="([^"]*)"', chunk)
            sm = re.search(r'src="([^"]+)"', chunk)
            name = am.group(1).strip() if am else ""
            pic = sm.group(1) if sm else ""
            if not name:
                continue
            seen.add(vid)
            # 图床域名统一为固定主域名（pttimg.* 492 坏图在主域名 200）
            pic = re.sub(r"https?://pttimg\.[^/]+", IMG_HOST, pic)
            if pic.startswith("/"):
                pic = IMG_HOST + pic
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
        return items

    def categoryContent(self, tid, pg, filter, extend):
        pg = str(pg or "1")
        tid = str(tid or "/p/1")          # v07：防 int tid 拼接失败
        domain = self._domain()
        url = domain + "/enter" + tid
        if pg != "1":
            url += ("&" if "?" in tid else "?") + "page=" + pg
        # 分类页实际是 /p/1?page=N，enter 拼接需处理
        if tid.startswith("/p/"):
            url = domain + tid
            if pg != "1":
                url += "?page=" + pg
        try:
            html = self._get(url, timeout=10, referer=domain + "/enter")
        except Exception:
            html = ""
        return {"list": self._cards(html), "page": int(pg), "pagecount": 50,
                "limit": 0, "total": 0}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid_path = (ids[0] if ids else "").strip()
        # v08：命中预热缓存 → 零网络秒回（首开 5s → 0.1s）
        with _WARM_LOCK:
            hit = _DETAIL_WARM.get(vid_path)
        if hit and time.time() - hit[0] < 1800:
            return {"list": [hit[1]]}
        domain = self._domain()
        url = domain + vid_path if vid_path.startswith("/") else domain + "/" + vid_path
        vod = {"vod_id": vid_path, "vod_name": "", "vod_pic": "",
               "vod_play_from": "", "vod_play_url": ""}
        try:
            html = self._get(url, timeout=12, referer=domain + "/enter")
        except Exception:
            return {"list": [vod]}
        # 标题
        m = re.search(r"<title>([^<]*)", html)
        if m:
            vod["vod_name"] = m.group(1).split(" - ")[0].strip()
        # 选集：线路 tab（含 nav-link 类）给线路名+server_id；数字链接给集数
        # <a class="...nav-link..." href="/675149/1/96" ...>玥云</a>
        # 注：静态 HTML 只含当前线路集数，其他线路按 server_id 拼装
        srv_map = {}  # server_id -> (线路名, tab_href)
        for m in re.finditer(
                r'<a[^>]*class="[^"]*nav-link[^"]*"[^>]*href="(/\d+/\d+/(\d+))"[^>]*>([^<]{1,20})</a>',
                html):
            srv_map[m.group(2)] = (m.group(3).strip(), m.group(1))
        # 集数链接：/675149/2/96 -> 第2集（只取一套模板）
        eps = re.findall(r'href="(/\d+/(\d+)/(\d+))"[^>]*>(\d+)</a>', html)
        # 按集数去重，取模板
        ep_template = {}
        for href, ep, srv, _num in eps:
            if ep not in ep_template:
                ep_template[ep] = href
        vid = vid_path.strip("/")
        servers = {}
        if ep_template:
            # 剧集：为每条线路拼装选集
            for srv_id, (sname, _tab_href) in srv_map.items():
                lst = []
                for ep in sorted(ep_template.keys(), key=int):
                    href = re.sub(r"/\d+$", "/" + srv_id, ep_template[ep])
                    lst.append(("第%s集" % ep, href))
                servers[sname] = lst
        else:
            # v02：单片（电影/短剧/体育等无集数链接）→ 线路 tab href 直接作播放地址
            for srv_id, (sname, tab_href) in srv_map.items():
                servers[sname] = [("正片", tab_href)]
        fs, us = [], []
        for sname in sorted(servers.keys()):
            fs.append(sname)
            lst = servers[sname]
            us.append("#".join("%s$%s" % (n, h) for n, h in lst))
        vod["vod_play_from"] = "$$$".join(fs)
        vod["vod_play_url"] = "$$$".join(us)
        # v08：写预热缓存 + 后台预抓首线路播放页（起播快线来源）
        with _WARM_LOCK:
            _DETAIL_WARM[vid_path] = (time.time(), vod)
            if len(_DETAIL_WARM) > 200:
                for k in sorted(_DETAIL_WARM, key=lambda x: _DETAIL_WARM[x][0])[:80]:
                    _DETAIL_WARM.pop(k, None)
        try:
            threading.Thread(target=self._warm_play, args=(vid_path,),
                             daemon=True).start()
        except Exception:
            pass
        return {"list": [vod]}

    def _warm_play(self, vid_path):
        """v08 后台预热：抓首线路播放页，提取 source 存 _PLAY_WARM。
        用户点播放时 playerContent 直接命中 → 起播零等待。"""
        with _WARM_LOCK:
            if vid_path in _PLAY_WARM and time.time() - _PLAY_WARM[vid_path][0] < 900:
                return
        domain = self._domain()
        try:
            html = self._get(domain + vid_path, timeout=10, referer=domain + "/enter")
            srv_map = {}
            for mm in re.finditer(
                    r'<a[^>]*class="[^"]*nav-link[^"]*"[^>]*href="(/\d+/\d+/\d+)"[^>]*>([^<]{1,20})</a>',
                    html):
                srv_map[mm.group(2).strip()] = mm.group(1)
            if not srv_map:
                return
            # 预抓首线路播放页
            first_sname = list(srv_map.keys())[0]
            tab_href = srv_map[first_sname]
            play_html = self._get(domain + tab_href, timeout=10,
                                  referer=domain + "/enter")
            m = re.search(r'<source\s+src="([^"]+)"', play_html)
            if not m:
                m = re.search(r'(https?://[^"\'\s<>]+\.m3u8[^"\'\s<>]*)', play_html)
            if m:
                with _WARM_LOCK:
                    _PLAY_WARM[vid_path] = (time.time(), {first_sname: m.group(1)})
        except Exception:
            pass

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        header = {"User-Agent": UA}
        empty = {"parse": 0, "playUrl": "", "url": "", "header": header}
        # v08 起播快线①：命中后台预热缓存 → 零网络秒交（首开 5s → 0.1s）
        vid_path_m = re.match(r"(/\d+)", id)
        vid_key = vid_path_m.group(1) if vid_path_m else id
        with _WARM_LOCK:
            warm = _PLAY_WARM.get(vid_key)
        if warm and time.time() - warm[0] < 900:
            cached = warm[1].get(flag) or list(warm[1].values())[0]
            if cached:
                return {"parse": 0, "playUrl": "", "url": cached, "header": header,
                        "note": "预热快线"}
        domain = self._domain()
        url = domain + id if id.startswith("/") else id
        html = ""
        try:
            html = self._get(url, timeout=12, referer=domain + "/enter")
        except Exception:
            # v07 自愈①：当前域失败 → 切次优域重试一次
            if len(Spider._pool) > 1:
                alt_domain = Spider._pool[0][0]
                alt_url = re.sub(r"^https?://[^/]+", alt_domain, url)
                try:
                    html = self._get(alt_url, timeout=10, referer=alt_domain + "/enter")
                except Exception:
                    return empty
            else:
                return empty
        m = re.search(r'<source\s+src="([^"]+)"', html)
        if not m:
            # 兜底：找 m3u8
            m = re.search(r'(https?://[^"\'\s<>]+\.m3u8[^"\'\s<>]*)', html)
        if m:
            # v08：写预热缓存（起播快线，下次零等待）
            with _WARM_LOCK:
                _PLAY_WARM[vid_key] = (time.time(), {flag: m.group(1)})
            return {"parse": 0, "playUrl": "", "url": m.group(1), "header": header}
        # v07 自愈②：当前线路无 source → 从详情页换其他线路 tab 重抓
        try:
            vid_path = re.match(r"(/\d+)", id)
            if vid_path:
                detail_html = self._get(domain + vid_path.group(1), timeout=10,
                                        referer=domain + "/enter")
                srv_map = {}
                for mm in re.finditer(
                        r'<a[^>]*class="[^"]*nav-link[^"]*"[^>]*href="(/\d+/\d+/\d+)"[^>]*>([^<]{1,20})</a>',
                        detail_html):
                    srv_map[mm.group(2).strip()] = mm.group(1)
                for sname, tab_href in srv_map.items():
                    if sname == flag:
                        continue
                    try:
                        alt_html = self._get(domain + tab_href, timeout=8,
                                             referer=domain + "/enter")
                        m2 = re.search(r'<source\s+src="([^"]+)"', alt_html)
                        if m2:
                            return {"parse": 0, "playUrl": "", "url": m2.group(1),
                                    "header": header,
                                    "note": "原线路[%s]无源，已切换[%s]" % (flag, sname)}
                    except Exception:
                        continue
        except Exception:
            pass
        return empty

    # ---------- 壳代理（PTT 直链播放无需代理，契约占位） ----------
    def localProxy(self, param):
        return [404, "text/plain", b"no proxy", {}]

    # ---------- 搜索（best-effort） ----------
    def searchContent(self, key, quick, pg="1"):
        domain = self._domain()
        # v07：强制 quote 编码（safe='' 确保 / 也编码），防中文 UnicodeEncodeError
        url = domain + "/node/search?title=" + quote(str(key), safe='')
        try:
            html = self._get(url, timeout=10, referer=domain + "/enter")
        except Exception:
            html = ""
        items = self._cards(html)
        # 503 时尝试 POST
        if not items:
            try:
                from urllib.parse import urlencode
                data = urlencode({"title": key}).encode()
                req = Request(domain + "/node/search", data=data,
                              headers={"User-Agent": UA, "Referer": domain + "/enter"})
                html = urlopen(req, timeout=10).read().decode("utf-8", "replace")
                items = self._cards(html)
            except Exception:
                pass
        return {"list": items, "page": int(pg or 1), "pagecount": 1, "limit": 0, "total": 0}
