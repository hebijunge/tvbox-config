# coding=utf-8
# !/usr/bin/python
"""
================================================================================
 4K影视 · OK影视 / TVBox 单文件 PY 源
 站点：https://www.4kvm.top/
================================================================================

【结构】
  · 分类列表  : 站点 /filter 筛选页（电影/电视剧/动漫/综艺 + 类型/年份/地区筛选）
  · 搜索      : GET /search?q=关键词
  · 详情      : /play/{slug} 页（标题/封面/评分/简介/选集）
  · 播放      : 已逆向站点 WASM 签名算法，纯 Python 直出 m3u8：
        s = HMAC-SHA256(key=v, msg="{p}:{t}:{v}").hexdigest()[:32]
        k = base64( userlink 与 "nbmovie2024secretkey" 循环异或 )
        → GET /video/play?p={dataid}&v={slug}&q={quality}&s={s}&t={t}&k={k}
        返回 quality_urls，取未锁定的最高清晰度（4K 需 VIP，自动跳过取 1080p）
  · 封面走站点自带的 gimg0.baidu.com 代理，国内可直接加载。
  · 所有对外方法都有异常兜底，站点挂了也不至于白屏卡死。

【用法】
  OK影视 → 配置接口 → 填本文件 http 地址。
  本地自测：python3 4kvm.py
================================================================================
"""

import base64
import gzip
import hashlib
import hmac
import html as htmllib
import json
import re
import threading
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本机调试
    class BaseSpider(object):
        def init(self, extend=""):
            pass


SITE = "https://www.4kvm.top"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
TIMEOUT = 15
PAGE_SIZE = 30
SIGN_KEY = b"nbmovie2024secretkey"

# ── 封面加载开关（图不显示时按顺序改这里）──────────────────────────
# ""          : 直接用站点原图（默认，走 gimg0.baidu.com 代理，国内一般没问题）
# "https://images.weserv.nl/?url="  : weserv 代理
# "https://wsrv.nl/?url="           : weserv 备用域名
PIC_PROXY = ""
PIC_ARGS = ""

# 分类：tid -> 站点 classify 参数
CLASSES = [("1", "电影"), ("2", "电视剧"), ("3", "动漫"), ("4", "综艺")]

# 筛选映射（与站点 /filter 参数一致）
FILTER_TYPES = [("1", "剧情"), ("2", "悬疑"), ("3", "恐怖"), ("4", "惊悚"),
                ("5", "喜剧"), ("6", "爱情"), ("9", "犯罪"), ("10", "动作"),
                ("11", "动画"), ("12", "奇幻"), ("13", "音乐"), ("14", "科幻"),
                ("15", "历史"), ("16", "战争"), ("18", "冒险"), ("19", "家庭"),
                ("20", "纪录"), ("26", "真人秀"), ("27", "古装"), ("28", "传记"),
                ("30", "运动"), ("31", "武侠"), ("33", "纪录片"), ("34", "灾难")]
FILTER_YEARS = [("1", "2026"), ("3", "2025"), ("4", "2024"), ("56", "2023"),
                ("13", "2022"), ("2", "2021"), ("6", "2020"), ("8", "2019"),
                ("9", "2018"), ("12", "2017"), ("11", "2016"), ("14", "2015"),
                ("22", "2013"), ("10", "2012"), ("17", "2011"), ("25", "2010")]
FILTER_AREAS = [("7", "中国"), ("52", "中国大陆"), ("14", "中国香港"),
                ("21", "中国台湾"), ("5", "美国"), ("30", "英国"),
                ("11", "日本"), ("12", "韩国"), ("6", "法国"),
                ("16", "俄罗斯"), ("34", "印度"), ("33", "泰国"),
                ("32", "加拿大"), ("22", "澳大利亚"), ("78", "其他")]


# ============================== 工具 ==========================================

def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", "", s)
    s = htmllib.unescape(s).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


def _pic(u):
    if not u:
        return ""
    if PIC_PROXY:
        if u.startswith("http"):
            u = u.split("://", 1)[1]
        return PIC_PROXY + u + PIC_ARGS
    return u


def _http(url):
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept-Encoding": "gzip",
                "Referer": SITE + "/",
            })
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    try:
                        raw = gzip.decompress(raw)
                    except OSError:
                        pass
                return raw.decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            continue
    return ""


def _cards(html):
    """从列表/搜索页解析卡片：[play_slug, name, pic, remarks]"""
    out, seen = [], set()
    for m in re.finditer(
            r'<a href="/play/([a-z0-9]+)" data-vod="[a-z0-9]+"(.*?)(?:</a>\s*</div>|</a>\s*<)',
            html or "", re.S):
        slug, blk = m.group(1), m.group(2)
        if slug in seen:
            continue
        pm = re.search(r'data-src="([^"]+)"', blk)
        nm = re.search(r'alt="([^"]*)"', blk)
        if not pm or not nm:
            continue
        seen.add(slug)
        rm = re.search(r'from-black/80[^"]*"[^>]*>\s*([^<]{1,30}?)\s*<', blk)
        out.append([slug, _clean(nm.group(1)),
                    htmllib.unescape(pm.group(1)),
                    _clean(rm.group(1)) if rm else ""])
    return out


def _sign(dataid, slug, ts):
    """站点 WASM 逆向：HMAC-SHA256(key=slug, msg='{p}:{t}:{v}') 前 32 位 hex"""
    msg = "%s:%d:%s" % (dataid, ts, slug)
    return hmac.new(slug.encode("utf-8"), msg.encode("utf-8"),
                    hashlib.sha256).hexdigest()[:32]


def _k(userlink):
    """播放令牌：userlink 逐字节异或循环密钥后 base64"""
    if not userlink or userlink in ("0", " "):
        return "0"
    raw = userlink.encode("utf-8")
    out = bytes(c ^ SIGN_KEY[i % len(SIGN_KEY)] for i, c in enumerate(raw))
    return base64.b64encode(out).decode("ascii")


class Spider(BaseSpider):

    def getName(self):
        return "4K影视"

    def init(self, extend=""):
        try:
            self.extend = (extend or "").strip()
            self._meta = {}       # slug -> 播放页信息缓存
            self._list = {}       # url -> 卡片缓存
            self._lock = threading.Lock()
        except Exception:  # noqa: BLE001
            pass
        return self

    def destroy(self):
        return ""

    def localProxy(self, param):
        return [200, "text/plain", "", ""]

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    # ---------------------------------------------------------------- 首页
    def homeContent(self, filter=False):
        classes = [{"type_id": c[0], "type_name": c[1]} for c in CLASSES]
        result = {"class": classes}
        if filter:
            filters = {}
            for cid, _ in CLASSES:
                filters[cid] = [
                    {"key": "type", "name": "类型",
                     "value": [{"n": n, "v": v} for v, n in FILTER_TYPES]},
                    {"key": "year", "name": "年份",
                     "value": [{"n": n, "v": v} for v, n in FILTER_YEARS]},
                    {"key": "area", "name": "地区",
                     "value": [{"n": n, "v": v} for v, n in FILTER_AREAS]},
                ]
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        try:
            h = self._cached(SITE + "/filter")
            return {"list": [self._brief(*c) for c in _cards(h)[:20]]}
        except Exception:  # noqa: BLE001
            return {"list": []}

    # ---------------------------------------------------------------- 分类
    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(1, int(pg or 1))
        except (TypeError, ValueError):
            pg = 1
        try:
            q = {"classify": str(tid) if str(tid) in ("1", "2", "3", "4") else "", "page": str(pg)}
            ext = {}
            if extend:
                try:
                    ext = json.loads(extend) if isinstance(extend, str) else dict(extend)
                except Exception:  # noqa: BLE001
                    ext = {}
            for k_src, k_dst in (("type", "types"), ("year", "years"), ("area", "areas")):
                v = str(ext.get(k_src) or "").strip()
                if v:
                    q[k_dst] = v
            qs = urllib.parse.urlencode({k: v for k, v in q.items() if v})
            url = SITE + "/filter" + (("?" + qs) if qs else "")
            h = self._cached(url)
            rows = _cards(h)
            return {
                "page": pg,
                "pagecount": max(pg, 500 if rows else pg),
                "limit": PAGE_SIZE,
                "total": 15000,
                "list": [self._brief(*c) for c in rows],
            }
        except Exception:  # noqa: BLE001
            return {"page": pg, "pagecount": 1, "limit": PAGE_SIZE,
                    "total": 0, "list": []}

    # ---------------------------------------------------------------- 详情
    def detailContent(self, ids):
        try:
            slug = str(ids[0]).split("$")[0] if ids else ""
            meta = self._get_meta(slug)
            eps = meta.get("eps") or [slug]
            play = "#".join("第%d集$%s" % (i + 1, s)
                            for i, s in enumerate(eps)) or ("第1集$%s" % slug)
            if len(eps) <= 1:
                play = "第1集$%s" % slug
            vod = self._brief(slug, meta.get("name") or slug,
                              _pic(meta.get("pic", "")),
                              meta.get("remarks", ""))
            vod.update({
                "vod_year": meta.get("year", ""),
                "vod_area": meta.get("area", ""),
                "vod_actor": meta.get("actor", ""),
                "vod_content": meta.get("content", "") or vod["vod_name"],
                "vod_remarks": meta.get("remarks", ""),
                "vod_play_from": "4K影视",
                "vod_play_url": play,
            })
            return {"list": [vod]}
        except Exception:  # noqa: BLE001
            return {"list": [{"vod_id": str(ids[0]) if ids else "",
                              "vod_name": "加载失败", "vod_play_url": ""}]}

    # ---------------------------------------------------------------- 搜索
    def searchContent(self, key, quick, pg="1"):
        try:
            key = (key or "").strip()
            if not key:
                return {"list": []}
            try:
                pg = max(1, int(pg or 1))
            except (TypeError, ValueError):
                pg = 1
            if pg > 1:
                # 站点搜索无分页，只有一页结果
                return {"list": [], "page": pg}
            h = _http(SITE + "/search?" + urllib.parse.urlencode({"q": key}))
            return {"list": [self._brief(*c) for c in _cards(h)], "page": 1}
        except Exception:  # noqa: BLE001
            return {"list": []}

    # ---------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags):
        try:
            slug = (id or "").split("$")[-1]
            m3u8 = self._play(slug)
            if m3u8:
                return {"parse": 0, "playUrl": "", "url": m3u8,
                        "header": {"User-Agent": UA,
                                   "Referer": SITE + "/"}}
            # 兜底：让 app 走网页解析
            return {"parse": 1, "playUrl": "", "url": "%s/play/%s" % (SITE, slug),
                    "header": {"User-Agent": UA}}
        except Exception:  # noqa: BLE001
            return {"parse": 1, "playUrl": "", "url": id or "",
                    "header": {"User-Agent": UA}}

    # ---------------------------------------------------------------- 内部
    def _hdr(self):
        return {"User-Agent": UA, "Referer": SITE + "/"}

    def _brief(self, slug, name, pic="", remarks=""):
        return {"vod_id": slug, "vod_name": name or ("影片" + slug),
                "vod_pic": pic or "", "vod_remarks": remarks or ""}

    def _cached(self, url):
        with self._lock:
            if url in self._list:
                return self._list[url]
        h = _http(url)
        if h:
            with self._lock:
                self._list[url] = h
        return h

    def _get_meta(self, slug):
        with self._lock:
            if slug in self._meta:
                return self._meta[slug]
        meta = self._fetch_meta(slug) or {}
        if meta:
            with self._lock:
                self._meta[slug] = meta
        return meta

    def _fetch_meta(self, slug):
        h = _http("%s/play/%s" % (SITE, slug))
        if not h:
            return {}
        m = {"eps": [slug], "userlink": ""}
        t = re.search(r"<h1[^>]*>([^<]+)</h1>", h)
        if t:
            m["name"] = _clean(t.group(1))
        p = re.search(r'property="og:image" content="([^"]+)"', h)
        if p:
            m["pic"] = htmllib.unescape(p.group(1))
        # keywords 形如 "片名,年份,类型,类型,地区,地区,语言,导演"
        kw = re.search(r'name="keywords" content="([^"]+)"', h)
        if kw:
            parts = [x.strip() for x in htmllib.unescape(kw.group(1)).split(",")]
            if len(parts) >= 2:
                m["year"] = parts[1] if re.match(r"^\d{4}", parts[1]) else ""
                types = [x for x in parts[2:] if x not in
                         ("大陆", "香港", "台湾", "内地")][:2]
                m["actor"] = ",".join(types[:1])
            if parts:
                areas = [x for x in parts if x in
                         ("中国", "中国大陆", "中国香港", "中国台湾", "美国", "英国",
                          "日本", "韩国", "法国", "俄罗斯", "印度", "泰国",
                          "加拿大", "澳大利亚", "德国", "意大利", "西班牙")]
                if areas:
                    m["area"] = areas[0]
        d = re.search(r"剧情简介</h3>\s*<p[^>]*>([^<]{10,3000})", h)
        if d:
            m["content"] = _clean(d.group(1))
        s = re.search(r'<div class="text-xl font-bold[^>]*>([\d.]+)</div>\s*'
                      r'<div class="text-xs[^>]*>评分', h)
        if s:
            m["score"] = s.group(1)
        r = re.search(r'>(更新至[^<]{1,20}|全\d+集?|HD[^<]{0,10}|[\w]{1,10}资源)</', h) \
            or re.search(r'text-right">\s*([^<]{1,20}?)\s*</span>\s*</div>\s*</div>\s*<h3', h)
        if r:
            m["remarks"] = _clean(r.group(1))
        u = re.search(r"userlink:'([^']+)'", h)
        if u:
            m["userlink"] = u.group(1)
        # 选集：选集 区块内的 /play/ 链接（每集一个页面）
        i0 = h.find("选集")
        i1 = h.find("相关推荐")
        seg = h[i0:i1] if (i0 >= 0 and i1 > i0) else (h[i0:] if i0 >= 0 else "")
        eps = []
        for em in re.finditer(r'href="/play/([a-z0-9]+)"', seg):
            if em.group(1) not in eps:
                eps.append(em.group(1))
        if eps:
            m["eps"] = eps
        return m

    def _play(self, slug):
        """逆向 WASM 签名 → /video/play → 未锁定最高清晰度 m3u8"""
        try:
            meta = self._get_meta(slug)
            di = self._fetch_dataid(slug)
            if not di:
                return ""
            ul = meta.get("userlink") or ""
            ts = int(time.time() * 1000)
            s = _sign(di, slug, ts)
            k = _k(ul)
            q = "1080"
            url = ("%s/video/play?p=%s&v=%s&q=%s&s=%s&t=%d&k=%s"
                   % (SITE, di, slug, q, s, ts, urllib.parse.quote(k, safe="")))
            h = _http(url)
            if not h:
                return ""
            try:
                j = json.loads(h)
            except ValueError:
                return ""
            data = (j or {}).get("data") or {}
            best = ""
            best_br = -1
            for qu in data.get("quality_urls") or []:
                u = qu.get("url") or ""
                if not u.startswith("http") or qu.get("locked") or qu.get("isvip"):
                    continue
                br = int(qu.get("bitrate") or 0)
                if br > best_br:
                    best_br = br
                    best = u
            return best
        except Exception:  # noqa: BLE001
            return ""

    def _fetch_dataid(self, slug):
        meta = self._get_meta(slug) or {}
        di = meta.get("dataid")
        if di:
            return di
        h = _http("%s/play/%s" % (SITE, slug))
        if not h:
            return ""
        dm = re.search(r'dataid="(\d+)"', h)
        di = dm.group(1) if dm else ""
        if di:
            meta["dataid"] = di
            if not meta.get("userlink"):
                um = re.search(r"userlink:'([^']+)'", h)
                if um:
                    meta["userlink"] = um.group(1)
        return di


# ============================== 自测 ==========================================

if __name__ == "__main__":
    sp = Spider()
    sp.init()
    print("== 分类 ==")
    print(sp.homeContent(True)["class"])
    cat = sp.categoryContent("1", "1", True, "")
    print("电影第1页:", len(cat["list"]), cat["list"][:2])
    if cat["list"]:
        sid = cat["list"][0]["vod_id"]
        d = sp.detailContent([sid])
        v = d["list"][0]
        print("== 详情 ==", v["vod_name"], v["vod_pic"][:60])
        print("选集:", v["vod_play_url"][:120])
        ep = v["vod_play_url"].split("#")[0].split("$")[-1]
        p = sp.playerContent("4K影视", ep, {})
        print("== 播放 ==", p["url"][:110])
    print("== 搜索 ==")
    print([x["vod_name"] for x in sp.searchContent("斗罗", "", "1")["list"][:5]])
