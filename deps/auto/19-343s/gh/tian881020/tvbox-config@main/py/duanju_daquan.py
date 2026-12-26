# -*- coding: utf-8 -*-
# [短剧]短剧大全 - 多家公开 MacCMS 采集站短剧分类聚合 (自写)
# 聚合站(2026-12-18 探测): 红牛/极速/光速/虎牙/暴风/茅台(有题材分类)
#   + 非凡/如意/量子(无题材细分, 参与搜索与详情补线, 多为逐集线路)
# 同名剧在多站合并去重; 详情按剧名去各站精确匹配补线, 线路探活后排序,
#   确认 404/403 的线路降到最后并标注, 不直接删(手机网络可能与探测不同)。
# extend 可选: {"sub":["hn","bf"]} 只启用指定站码;
#   {"sites":[{"code":"xx","name":"某站","api":"https://.../api.php/provide/vod/",
#              "genre":{"yanqing":46},"short":[46]}]} 追加/覆盖站点。
# 规范: 首页快照秒开+后台刷新 / Redmi 移动 UA / 单请求5s 总时限12s
#   / 失败显示「加载失败: 原因」且不缓存失败 / 播放 parse=0 直链
import base64
import concurrent.futures
import json
import re
import sys
import threading
import time
import zlib
from urllib.parse import quote, urlparse

# ---- 三重 import fallback: 标准 base.spider / 同级 spider / 裸 object ----
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append("..")
        sys.path.append("../..")
        from base.spider import Spider as _Base
    except Exception:
        try:
            from spider import Spider as _Base
        except Exception:
            class _Base(object):
                pass

try:
    import requests
except Exception:
    requests = None

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")

CATS = [
    ("yanqing", "言情总裁"), ("dushi", "现代都市"), ("guzhuang", "古装仙侠"),
    ("chuanyue", "穿越年代"), ("chongsheng", "重生民国"), ("shuang", "反转爽剧"),
    ("naodong", "脑洞悬疑"), ("ai", "AI漫剧"),
]
CAT_KEYS = set(k for k, _ in CATS)

# genre: 统一题材 -> 该站 type_id; short: 该站全部短剧 type_id(搜索过滤用)
STATIONS = [
    {"code": "bf", "name": "暴风", "api": "https://bfzyapi.com/api.php/provide/vod/",
     "genre": {"yanqing": 63, "dushi": 61, "guzhuang": 66, "chuanyue": 60,
               "chongsheng": 59, "shuang": 62, "naodong": 65, "ai": 68},
     "short": [58, 59, 60, 61, 62, 63, 64, 65, 66, 68]},
    {"code": "mt", "name": "茅台", "api": "https://caiji.maotaizy.cc/api.php/provide/vod/",
     "genre": {"yanqing": 46, "dushi": 47, "guzhuang": 48, "chuanyue": 44,
               "chongsheng": 43, "shuang": 45, "naodong": 49, "ai": 54},
     "short": [37, 43, 44, 45, 46, 47, 48, 49, 54, 55]},
    {"code": "hy", "name": "虎牙", "api": "https://www.huyaapi.com/api.php/provide/vod/",
     "genre": {"yanqing": 45, "dushi": 43, "guzhuang": 42, "chuanyue": 44,
               "chongsheng": 46, "shuang": 47, "naodong": 48, "ai": 50},
     "short": [30, 42, 43, 44, 45, 46, 47, 48, 49, 50]},
    {"code": "ff", "name": "非凡", "api": "https://cj.ffzyapi.com/api.php/provide/vod/",
     "genre": {}, "short": [36]},
    {"code": "ry", "name": "如意", "api": "https://cj.rycjapi.com/api.php/provide/vod/",
     "genre": {}, "short": [46]},
    {"code": "lz", "name": "量子", "api": "https://cj.lziapi.com/api.php/provide/vod/",
     "genre": {}, "short": [46, 52]},    {"code": "hn", "name": "红牛", "api": "https://www.hongniuzy2.com/api.php/provide/vod/",
     "genre": {"yanqing": 46, "dushi": 44, "guzhuang": 43, "chuanyue": 45,
               "chongsheng": 47, "shuang": 48, "naodong": 49, "ai": 51},
     "short": [30, 43, 44, 45, 46, 47, 48, 49, 50, 51]},
    {"code": "js", "name": "极速", "api": "https://jszyapi.com/api.php/provide/vod/",
     "genre": {"yanqing": 48, "dushi": 46, "guzhuang": 45, "chuanyue": 47,
               "chongsheng": 49, "shuang": 50, "naodong": 52, "ai": 54},
     "short": [38, 45, 46, 47, 48, 49, 50, 52, 53, 54]},
    {"code": "gs", "name": "光速", "api": "https://api.guangsuapi.com/api.php/provide/vod/",
     "genre": {"yanqing": 47, "dushi": 45, "guzhuang": 44, "chuanyue": 46,
               "chongsheng": 48, "shuang": 49, "naodong": 50, "ai": 52},
     "short": [31, 44, 45, 46, 47, 48, 49, 50, 51, 52]},
]

# 首页快照(base64+zlib): 2026-12-18 抓取的真实条目, 秒开后后台刷新替换
_SNAP_BLOB = ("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"
    "dzPg")


def _norm(name):
    """剧名归一化: 去标点/空格/全半角差异, 供跨站去重与精确匹配。"""
    s = str(name or "").lower()
    s = re.sub(r"[\s\-_·:：,，.。!！?？、;；'\"“”‘’()（）\[\]【】<>《》/\\|]+", "", s)
    return s


def _enc_id(code, vid, name):
    raw = json.dumps([code, str(vid), str(name or "")],
                     ensure_ascii=False).encode("utf-8")
    return "dq1." + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _dec_id(vid):
    vid = str(vid or "")
    if vid.startswith("dq1."):
        try:
            pad = "=" * (-len(vid[4:]) % 4)
            code, oid, name = json.loads(
                base64.urlsafe_b64decode(vid[4:] + pad).decode("utf-8"))
            return str(code), str(oid), str(name)
        except Exception:
            return "", "", ""
    return "hn", vid, ""  # 裸数字 id 兜底按红牛处理


def _fix_url(url):
    """部分站给的是 /play/<id> 或 /<日期>/<id> 形式, 补 /index.m3u8 成直链。"""
    url = str(url or "").strip()
    if url.startswith("http") and ".m3u8" not in url and ".mp4" not in url:
        if re.search(r"/play/[^/]+/?$", url) or re.search(r"/\d{6,8}/[^/]+/?$", url):
            url = url.rstrip("/") + "/index.m3u8"
    return url


class Spider(_Base):
    def __init__(self):
        self._stations = [dict(s) for s in STATIONS]
        self._cache = {}
        self._lock = threading.Lock()
        self._home = None
        self._refreshing = False
        self._seen = {}  # tid -> set(归一化剧名), 翻页去重

    # ---------- 契约方法 ----------
    def getName(self):
        return "短剧大全"

    def init(self, extend=""):
        try:
            self._apply_extend(extend)
        except Exception:
            pass
        self._bg_refresh()

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return

    def _apply_extend(self, extend):
        if not extend:
            return
        cfg = extend
        if isinstance(cfg, str):
            cfg = cfg.strip()
            if not cfg:
                return
            if cfg[0] not in "{[":
                cfg = {"sub": [c.strip() for c in cfg.split(",") if c.strip()]}
            else:
                cfg = json.loads(cfg)
        if isinstance(cfg, list):
            cfg = {"sub": cfg}
        if not isinstance(cfg, dict):
            return
        for site in cfg.get("sites") or []:
            if not isinstance(site, dict) or not site.get("api"):
                continue
            site = {"code": str(site.get("code") or "x%d" % len(self._stations)),
                    "name": str(site.get("name") or "自定义"),
                    "api": str(site["api"]),
                    "genre": dict(site.get("genre") or {}),
                    "short": list(site.get("short") or [])}
            self._stations = [s for s in self._stations
                              if s["code"] != site["code"]] + [site]
        sub = cfg.get("sub")
        if sub:
            keep = set(str(c) for c in sub)
            chosen = [s for s in self._stations if s["code"] in keep]
            if chosen:
                self._stations = chosen

    # ---------- 网络: 5s单请求 / 12s总时限 / 成功才缓存 / urllib 兜底 ----------
    def _get_json(self, url, deadline, referer=""):
        now = time.time()
        with self._lock:
            hit = self._cache.get(url)
        if hit and now - hit[0] < 300:
            return hit[1]
        remain = deadline - now
        if remain <= 0.3:
            raise RuntimeError("请求超时(总时限12s)")
        timeout = max(1.0, min(5.0, remain))
        headers = {"User-Agent": UA, "Accept": "application/json",
                   "Accept-Language": "zh-CN,zh;q=0.9"}
        if referer:
            headers["Referer"] = referer
        if requests is not None:
            r = requests.get(url, headers=headers, timeout=timeout)
            if r.status_code != 200:
                raise RuntimeError("HTTP %s" % r.status_code)
            data = r.json()
        else:
            import gzip
            from urllib import request as _rq
            h = dict(headers)
            h["Accept-Encoding"] = "gzip"
            req = _rq.Request(url, headers=h)
            with _rq.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(6000000)
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8", "ignore"))
        if not isinstance(data, dict) or "list" not in data:
            raise RuntimeError("接口返回异常")
        with self._lock:
            self._cache[url] = (time.time(), data)
        return data

    def _parallel(self, jobs, deadline, min_ok=None, soft_deadline=None,
                  workers=4):
        """jobs: [(key, callable)] 并发执行, 受总时限预算约束。
        返回 {key: (ok, value_or_error)}; 超时未完成的记为失败。
        min_ok+soft_deadline: 软截止后已有足够成功结果就不再等慢站。"""
        out = {}
        if not jobs:
            return out
        pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=min(workers, len(jobs)))
        futs = {pool.submit(fn): key for key, fn in jobs}
        pending = set(futs)
        ok_count = 0
        while pending:
            now = time.time()
            if now >= deadline:
                break
            if min_ok and soft_deadline and ok_count >= min_ok \
                    and now >= soft_deadline:
                break
            wait_until = deadline
            if min_ok and soft_deadline and ok_count >= min_ok:
                wait_until = min(wait_until, soft_deadline)
            done, pending = concurrent.futures.wait(
                pending, timeout=max(0.05, wait_until - now),
                return_when=concurrent.futures.FIRST_COMPLETED)
            for fut in done:
                try:
                    out[futs[fut]] = (True, fut.result())
                    ok_count += 1
                except Exception as e:
                    out[futs[fut]] = (False, e)
        for fut in pending:
            fut.cancel()
            out[futs[fut]] = (False, RuntimeError("慢站已跳过"))
        pool.shutdown(wait=False)
        return out

    def _station(self, code):
        for s in self._stations:
            if s["code"] == code:
                return s
        return self._stations[0] if self._stations else STATIONS[0]

    @staticmethod
    def _referer(api):
        p = urlparse(api)
        return "%s://%s/" % (p.scheme, p.netloc)

    @staticmethod
    def _fail(reason):
        return {"vod_id": "fail", "vod_name": "加载失败: %s" % reason,
                "vod_pic": "", "vod_remarks": "点分类或下拉重试"}

    def _vod(self, station, v, station_count=1):
        remarks = str(v.get("vod_remarks") or v.get("type_name") or "")
        if station_count > 1:
            remarks = (remarks + " ·%d站" % station_count).strip()
        return {"vod_id": _enc_id(station["code"], v.get("vod_id"),
                                  v.get("vod_name")),
                "vod_name": str(v.get("vod_name") or ""),
                "vod_pic": str(v.get("vod_pic") or ""),
                "vod_remarks": remarks}

    def _merge_rows(self, per_station):
        """per_station: [(station, [row,...]), ...] 按名次交错合并去重。"""
        counts = {}
        for _st, rows in per_station:
            seen_here = set()
            for v in rows:
                key = _norm(v.get("vod_name"))
                if key and key not in seen_here:
                    seen_here.add(key)
                    counts[key] = counts.get(key, 0) + 1
        merged, used = [], set()
        depth = max([len(rows) for _st, rows in per_station] or [0])
        for i in range(depth):
            for st, rows in per_station:
                if i >= len(rows):
                    continue
                v = rows[i]
                key = _norm(v.get("vod_name"))
                if not key or key in used:
                    continue
                used.add(key)
                merged.append(self._vod(st, v, counts.get(key, 1)))
        return merged

    # ---------- 首页: 快照秒开 + 后台刷新 + 失败回退 ----------
    def _snapshot(self):
        try:
            raw = zlib.decompress(base64.b64decode(_SNAP_BLOB))
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return []

    def _bg_refresh(self):
        if self._refreshing:
            return
        self._refreshing = True

        def work():
            try:
                deadline = time.time() + 12
                jobs = []
                for code, genre in (("bf", "shuang"), ("mt", "chongsheng"),
                                    ("hy", "yanqing"), ("mt", "guzhuang")):
                    st = self._station(code)
                    tid = st["genre"].get(genre)
                    if tid is None:
                        continue
                    jobs.append((code + genre, (lambda st=st, tid=tid:
                                 (st, self._get_json(
                                     "%s?ac=detail&t=%s&pg=1" % (st["api"], tid),
                                     deadline, self._referer(st["api"]))))))
                res = self._parallel(jobs, deadline)
                per = [(val[0], (val[1].get("list") or [])[:8])
                       for ok, val in res.values() if ok]
                items = self._merge_rows(per)[:24]
                if items:
                    self._home = items
            except Exception:
                pass
            finally:
                self._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            self._refreshing = False

    def homeContent(self, filter=False):
        self._bg_refresh()
        return {"class": [{"type_id": k, "type_name": n} for k, n in CATS],
                "list": list(self._home or self._snapshot())}

    def homeVideoContent(self):
        self._bg_refresh()
        return {"list": list(self._home or self._snapshot())}

    # ---------- 分类: 多站并发同题材合并去重 ----------
    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = max(1, int(pg or 1))
        tid = str(tid) if str(tid) in CAT_KEYS else "yanqing"
        deadline = time.time() + 12
        jobs = []
        for st in self._stations:
            st_tid = st["genre"].get(tid)
            if st_tid is None:
                continue
            jobs.append((st["code"], (lambda st=st, st_tid=st_tid:
                         self._get_json(
                             "%s?ac=detail&t=%s&pg=%d" % (st["api"], st_tid, pg),
                             deadline, self._referer(st["api"])))))
        res = self._parallel(jobs, deadline, min_ok=3,
                             soft_deadline=time.time() + 4)
        per, errors, pagecount, total = [], [], pg, 0
        for st in self._stations:
            if st["code"] not in res:
                continue
            ok, val = res[st["code"]]
            if ok:
                per.append((st, val.get("list") or []))
                pagecount = max(pagecount, int(val.get("pagecount") or pg))
                total = max(total, int(val.get("total") or 0))
            else:
                errors.append("%s:%s" % (st["name"], str(val)[:30]))
        lst = self._merge_rows(per)
        # 翻页去重: 各站排序不同会造成跨页重叠, 本会话内过滤已见剧名
        if pg == 1:
            self._seen[tid] = set(_norm(v["vod_name"]) for v in lst)
        else:
            seen = self._seen.setdefault(tid, set())
            lst = [v for v in lst if _norm(v["vod_name"]) not in seen]
            seen.update(_norm(v["vod_name"]) for v in lst)
        if not lst:
            reason = errors[0] if errors else "该分类暂无内容"
            return {"list": [self._fail(reason)], "page": pg,
                    "pagecount": pagecount, "limit": 20, "total": 1}
        return {"list": lst, "page": pg, "pagecount": pagecount,
                "limit": len(lst), "total": total or len(lst)}

    # ---------- 搜索: 全部站并发, 只留短剧分类, 同名合并 ----------
    def searchContent(self, key, quick=False, pg=1):
        pg = max(1, int(pg or 1))
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 20, "total": 0}
        deadline = time.time() + 12
        jobs = [(st["code"], (lambda st=st: self._get_json(
                    "%s?ac=detail&wd=%s&pg=%d" % (st["api"], quote(key), pg),
                    deadline, self._referer(st["api"]))))
                for st in self._stations]
        res = self._parallel(jobs, deadline, min_ok=3,
                             soft_deadline=time.time() + 4.5)
        nkey = _norm(key)
        per, errors = [], []
        for st in self._stations:
            ok, val = res.get(st["code"], (False, RuntimeError("无响应")))
            if not ok:
                errors.append("%s:%s" % (st["name"], str(val)[:30]))
                continue
            short = set(str(t) for t in st["short"])
            rows = [v for v in (val.get("list") or [])
                    if str(v.get("type_id")) in short
                    and nkey in _norm(v.get("vod_name"))]
            if rows:
                per.append((st, rows))
        lst = self._merge_rows(per)
        lst.sort(key=lambda v: 0 if _norm(v["vod_name"]) == nkey else 1)
        if not lst:
            reason = errors[0] if len(errors) == len(self._stations) \
                else "未找到短剧:%s" % key[:20]
            return {"list": [self._fail(reason)], "page": pg,
                    "pagecount": pg, "limit": 20, "total": 1}
        return {"list": lst, "page": pg, "pagecount": pg + 1,
                "limit": len(lst), "total": len(lst)}

    # ---------- 详情: 本站 + 按剧名去各站精确匹配补线 ----------
    @staticmethod
    def _parse_lines(station, row):
        """从一行采集数据提取最佳一条线路(同站多变体多为同一 CDN 重复)。"""
        froms = str(row.get("vod_play_from") or "").split("$$$")
        variants = str(row.get("vod_play_url") or "").split("$$$")
        best = None
        for i, variant in enumerate(variants):
            eps = []
            for ep in variant.split("#"):
                if "$" not in ep:
                    continue
                name, link = ep.split("$", 1)
                link = _fix_url(link)
                if link.startswith("http"):
                    eps.append((name.strip(), link))
            if not eps:
                continue
            m3u8_ratio = sum(1 for _n, u in eps if ".m3u8" in u) / len(eps)
            src = froms[i] if i < len(froms) else ""
            score = (m3u8_ratio, 1 if "m3u8" in src else 0, len(eps))
            if best is None or score > best[0]:
                best = (score, eps)
        if not best:
            return None
        eps = best[1]
        named = []
        for idx, (name, link) in enumerate(eps, 1):
            if not name or name in ("正片", "HD", "高清"):
                name = "全集" if len(eps) == 1 else "第%02d集" % idx
            elif len(eps) == 1 and ("全集" in name or "完结" in name):
                name = "全集(合集)"
            named.append("%s$%s" % (name, link))
        label = "%s·%s" % (station["name"],
                           "合集" if len(eps) == 1 else "%d集" % len(eps))
        return {"label": label, "eps": named, "count": len(eps),
                "first": eps[0][1], "station": station,
                "key": eps[0][1].split("?")[0]}

    def _probe(self, line, deadline):
        """探活首集直链: alive / dead(404/403等) / unknown(超时等)。"""
        remain = deadline - time.time()
        if remain <= 0.5:
            return "unknown"
        timeout = max(1.0, min(2.5, remain))
        headers = {"User-Agent": UA,
                   "Referer": self._referer(line["station"]["api"])}
        try:
            if requests is not None:
                r = requests.get(line["first"], headers=headers,
                                 timeout=timeout, stream=True)
                try:
                    head = r.raw.read(512) if r.status_code == 200 else b""
                finally:
                    r.close()
                if r.status_code in (403, 404, 410):
                    return "dead"
                if r.status_code == 200 and (b"#EXTM3U" in head or
                                             ".mp4" in line["first"]):
                    return "alive"
                return "unknown"
            from urllib import request as _rq
            req = _rq.Request(line["first"], headers=headers)
            with _rq.urlopen(req, timeout=timeout) as resp:
                head = resp.read(512)
                if resp.status == 200 and b"#EXTM3U" in head:
                    return "alive"
            return "unknown"
        except Exception as e:
            msg = str(e)
            if "404" in msg or "403" in msg or "410" in msg:
                return "dead"
            return "unknown"

    def _search_exact(self, title, deadline, exclude_code=""):
        """并发去各站按剧名搜索, 返回 {站码: 归一化完全同名的短剧行}。"""
        ntitle = _norm(title)
        prio = ["mt", "hy", "lz", "hn", "ff", "ry", "js", "gs", "bf"]
        ordered = sorted(self._stations,
                         key=lambda st: prio.index(st["code"])
                         if st["code"] in prio else 99)
        jobs = []
        for st in ordered:
            if st["code"] == exclude_code:
                continue
            jobs.append((st["code"], (lambda st=st: self._get_json(
                "%s?ac=detail&wd=%s&pg=1" % (st["api"], quote(title)),
                deadline, self._referer(st["api"])))))
        res = self._parallel(jobs, deadline, min_ok=4,
                             soft_deadline=time.time() + 5)
        found = {}
        for st in self._stations:
            if st["code"] not in res:
                continue
            ok, val = res[st["code"]]
            if not ok:
                continue
            short = set(str(t) for t in st["short"])
            for row in val.get("list") or []:
                if str(row.get("type_id")) in short and \
                        _norm(row.get("vod_name")) == ntitle:
                    found[st["code"]] = row
                    break
        return found

    def detailContent(self, ids):
        code, oid, known_name = _dec_id((ids or [""])[0])
        if not oid or oid == "fail":
            return {"list": [dict(self._fail("无效条目"),
                                  vod_play_from="", vod_play_url="")]}
        origin = self._station(code)
        deadline = time.time() + 12
        main, found = None, {}
        try:
            data = self._get_json("%s?ac=detail&ids=%s" % (origin["api"],
                                                           quote(oid)),
                                  deadline, self._referer(origin["api"]))
            rows = data.get("list") or []
            if not rows:
                raise RuntimeError("详情为空")
            main = rows[0]
        except Exception as e:
            # 本站挂了但知道剧名时, 去其他站按名找同剧兜底, 不直接失败
            if known_name:
                found = self._search_exact(known_name,
                                           min(deadline - 3, time.time() + 6),
                                           exclude_code=origin["code"])
                for st in self._stations:
                    if st["code"] in found:
                        origin, main = st, found.pop(st["code"])
                        break
            if main is None:
                return {"list": [dict(self._fail(str(e)[:60]),
                                      vod_play_from="", vod_play_url="")]}
        title = str(main.get("vod_name") or known_name)
        if not found:
            found = self._search_exact(title,
                                       min(deadline - 3, time.time() + 6),
                                       exclude_code=origin["code"])
        lines, used_keys = [], set()

        def add_line(st, row):
            line = self._parse_lines(st, row)
            if line and line["key"] not in used_keys:
                used_keys.add(line["key"])
                lines.append(line)

        add_line(origin, main)
        for st in self._stations:
            if st["code"] in found:
                add_line(st, found[st["code"]])
        if not lines:
            return {"list": [dict(self._fail("无播放地址"),
                                  vod_play_from="", vod_play_url="")]}
        # 线路探活(总预算内并发), 死链降序标注不删除
        probe_deadline = min(deadline, time.time() + 3)
        jobs = [(str(i), (lambda line=line: self._probe(line, probe_deadline)))
                for i, line in enumerate(lines)]
        pres = self._parallel(jobs, probe_deadline)
        rank = {"alive": 0, "unknown": 1, "dead": 2}
        for i, line in enumerate(lines):
            ok, val = pres.get(str(i), (False, "unknown"))
            line["status"] = val if ok else "unknown"
            if line["status"] == "dead":
                line["label"] += "(疑似失效)"
        lines.sort(key=lambda l: (rank[l["status"]],
                                  0 if l["count"] > 1 else 1,
                                  -l["count"]))
        content = re.sub(r"<[^>]+>", "", str(main.get("vod_content") or ""))
        vod = self._vod(origin, main, len(lines))
        vod.update({
            "vod_actor": str(main.get("vod_actor") or ""),
            "vod_director": str(main.get("vod_director") or ""),
            "vod_year": str(main.get("vod_year") or ""),
            "vod_area": str(main.get("vod_area") or ""),
            "vod_lang": str(main.get("vod_lang") or ""),
            "type_name": str(main.get("type_name") or "短剧"),
            "vod_content": content.strip(),
            "vod_play_from": "$$$".join(l["label"] for l in lines),
            "vod_play_url": "$$$".join("#".join(l["eps"]) for l in lines),
        })
        return {"list": [vod]}

    # ---------- 播放: m3u8 直链 parse=0 ----------
    def playerContent(self, flag, id, vipFlags=None):
        url = _fix_url(id)
        referer = ""
        for st in self._stations:
            if st["name"] in str(flag or ""):
                referer = self._referer(st["api"])
                break
        header = {"User-Agent": UA}
        if referer:
            header["Referer"] = referer
        return {"parse": 0, "playUrl": "", "url": url, "header": header}
