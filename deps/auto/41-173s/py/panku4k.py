      
      
      
# -*- coding: utf-8 -*-
"""
盘库4K (https://4k01.pianku.online) → TVBox/影视仓 py 源
苹果CMS v10 改版 · 纯在线播放版（不要磁力、不要网盘、不需要 Cookie）

已实测链路（2026-12-06）：
  首页/分类/分页/搜索/详情 全部公开 HTML，无验证；
  详情页 .source-tabs + .source-pane 直出所有线路和集数；
  vodplay 页 var player_aaaa={...} encrypt=0 明文直出播放地址：
    - wsym3u8 线路 = 自有 m3u8 直链，直接播；
    - mjzy(自营4K60帧)/jlm3u8(自营) 线路 = 自营 m3u8 直链（jimaoys90 会 302 到 CDN），直接播；
    - 腾讯/优酷/爱奇艺/B站 线路 = 官方页面链接，源内解析失败再交影视仓嗅探（parse=1）。
"""
import re
import json
import time
import base64
import urllib.parse
import urllib.request
import urllib.error

BASE = "https://4k01.pianku.online"
UA = ("Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": BASE + "/"}

# 站点 playerconfig.js 全量线路解析配置（2026-12-07 重新抓取核对，原样照搬）：
#   qq                       -> https://jx.juhuang.xyz/index.php?url=
#   qiyi/youku/mgtv/bilibili -> https://jx1.lxyy.club/index.php?url=
#   360zy(无广告线路)        -> https://free.maccms.xyz/?url=
#   mjzy(自营4K60帧)         -> https://mujizybf.com/m3u8/?url=
#   FY-NS4K(NS4K)            -> https://jx.lxyy.club/index.php?url=
#   jlm3u8(自营)             -> https://jimaoys99.com/parse?url=
# 这些接口返回的是“解析页”，需由播放器/壳再解析一层；源内解析失败时作为兜底回传给影视仓。
# 实测 2026-12-07：juhuang 当前 403（站点配置如此，真机失效就改 PARSE_API_QQ）；
# mjzy/jlm3u8 的 url 本身已是 m3u8 直链，走直链分支，正常不会用到解析接口。
PARSE_API_QQ = "https://jx.juhuang.xyz/index.php?url="
PARSE_API_LX = "https://jx1.lxyy.club/index.php?url="
PARSE_API = {
    "qq": PARSE_API_QQ,
    "qiyi": PARSE_API_LX,
    "iqiyi": PARSE_API_LX,
    "youku": PARSE_API_LX,
    "mgtv": PARSE_API_LX,
    "bilibili": PARSE_API_LX,
    "bili": PARSE_API_LX,
    "360zy": "https://free.maccms.xyz/?url=",
    "mjzy": "https://mujizybf.com/m3u8/?url=",
    "fy-ns4k": "https://jx.lxyy.club/index.php?url=",
    "jlm3u8": "https://jimaoys99.com/parse?url=",
}

# 主分类（vodtype id → 显示名），取首页导航前四大主类
TYPE_MAP = [("20", "电影"), ("37", "剧集"), ("43", "动漫"), ("45", "综艺")]

# 搜索结果缓存：壳搜索会调两轮（输入联想 quick + 回车确认），
# 同关键字第二轮直接秒回，弱网下不会因联想超时被判搜索失败
_SEARCH_CACHE = {}          # (kw, pg) -> (expire_ts, result_dict)
_SEARCH_CACHE_TTL = 120     # 2 分钟

_CARD_RX = re.compile(
    r'<a href="/voddetail/(\d+)\.html" title="([^"]*)">'
    r'.*?<img src="([^"]*)"'
    r'(?:.*?<span class="remarks">([^<]*)</span>)?'
    r'.*?<h4 class="title">([^<]*)</h4>'
    r'(?:.*?<p class="subtitle">([^<]*)</p>)?', re.S)


_SSL_CTX = None
try:
    import ssl as _ssl
    _SSL_CTX = _ssl._create_unverified_context()
except Exception:
    _SSL_CTX = None


# 全局 Cookie 会话：站点对 /vodsearch/ 有"请完成验证"防护，
# 浏览器靠执行验证 JS 拿到放行 cookie；源用 cookiejar 自动保存/回传，
# 先访问首页建立会话再搜索，多数情况下即可免验证
try:
    import http.cookiejar as _cookiejar
    _COOKIE_JAR = _cookiejar.CookieJar()
    _OPENER = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(_COOKIE_JAR),
        urllib.request.HTTPSHandler(context=_SSL_CTX))
except Exception:
    _OPENER = None


def _get(url, timeout=12, retries=2, headers=None, session=False):
    last = None
    for i in range(retries + 1):
        try:
            hdrs = dict(headers or HEADERS)
            # 显式只声明 gzip。urllib 默认不发 Accept-Encoding 时，
            # Cloudflare 可能主动回 brotli(br) 压缩，源解不开就变成乱码页 → 0 条
            hdrs.setdefault("Accept-Encoding", "gzip")
            req = urllib.request.Request(url, headers=hdrs)
            kw = {"timeout": timeout}
            if session and _OPENER is not None:
                # Cookie 会话通道（仅搜索用）：站点对 /vodsearch/ 有验证防护，
                # 需要自动保存/回传 cookie；HTTPSHandler 在 build_opener 时已带 context
                open_fn = _OPENER.open
            else:
                # 裸连通道（播放/首页/详情，行为与原版完全一致）
                if _SSL_CTX is not None:
                    kw["context"] = _SSL_CTX
                open_fn = urllib.request.urlopen
            with open_fn(req, **kw) as r:
                raw = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    try:
                        import gzip
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                elif "deflate" in enc:
                    try:
                        import zlib
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
                return raw.decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise last


def _is_verify_page(html):
    """站点对搜索路径的"请完成验证"防护页"""
    return bool(html) and ("请完成验证" in html or "完成验证" in html)


def _parse_cards(html):
    """列表/首页卡片 → vod 字典列表"""
    out, seen = [], set()
    for m in _CARD_RX.finditer(html or ""):
        vid, name, pic, remarks, title, sub = m.groups()
        name = (name or title or "").strip()
        if not name or vid in seen:
            continue
        seen.add(vid)
        year, area = "", ""
        if sub:
            # subtitle 实际格式："类型 / 年份"，如 "国产剧 / 2026"
            parts = [p.strip() for p in sub.split("/")]
            if len(parts) > 1:
                year = parts[-1]          # 末尾是年份
                area = parts[0]           # 第一段其实是分类/地区标签
        out.append({
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic or "",
            "vod_remarks": (remarks or "").strip(),
            "vod_year": year,
            "vod_area": area,
        })
    return out


def _home_blocks(html):
    """首页按 <h2>分类名</h2> 分块"""
    blocks = []
    for m in re.finditer(r'<section class="vod-list-section".*?<h2>([^<]+)</h2>(.*?)</section>',
                         html or "", re.S):
        blocks.append((m.group(1).strip(), m.group(2)))
    return blocks


def _play_groups(html):
    """详情页 → [(线路名, sid, [(集名, nid), ...]), ...]"""
    tabs = {m.group(1): m.group(2).strip()
            for m in re.finditer(r'class="source-tab-item" data-target="playlist-(\d+)">([^<]+)<', html or "")}
    groups = []
    for m in re.finditer(r'<div class="source-pane" id="playlist-(\d+)">(.*?)</div></div>', html or "", re.S):
        sid, pane = m.group(1), m.group(2)
        eps = []
        for am in re.finditer(r'href="/vodplay/\d+-(\d+)-(\d+)\.html"([^>]*)', pane):
            sid_m, nid_m, attrs = am.group(1), am.group(2), am.group(3)
            tm = re.search(r'title="([^"]*)"', attrs)
            ep_name = (tm.group(1) if tm else nid_m).strip() or nid_m
            eps.append((ep_name, nid_m))
        name = tabs.get(sid, "线路" + sid)
        if eps:
            groups.append((name, sid, eps))
    return groups


def _detail_meta(html):
    title, pic, remarks = "", "", ""
    m = re.search(r'<h1 class="detail-title">([^<]*)<span class="detail-remarks">([^<]*)</span>', html or "")
    if m:
        title, remarks = m.group(1).strip(), m.group(2).strip()
    if not title:
        m = re.search(r'<title>([^<]+?)详情介绍', html or "")
        if m:
            title = m.group(1).strip()
    m = re.search(r'class="detail-poster"><img src="([^"]+)"', html or "")
    if m:
        pic = m.group(1)
    meta = {}
    for mm in re.finditer(r'<div class="detail-meta">(.*?)</div>', html or "", re.S):
        for sm in re.finditer(r'<span>(.*?)</span>', mm.group(1), re.S):
            text = re.sub(r"<[^>]+>", "", sm.group(1))
            if "：" in text:
                k, v = text.split("：", 1)
            elif ":" in text:
                k, v = text.split(":", 1)
            else:
                continue
            meta[k.strip()] = v.strip()
    desc = ""
    m = re.search(r'<div class="detail-desc">.*?<p>(.*?)</p></div>', html or "", re.S)
    if m:
        desc = re.sub(r"<[^>]+>", "", m.group(1))
        desc = re.sub(r"\s+", " ", desc).strip()
    type_name = meta.get("分类", "")
    area = meta.get("地区", "")
    year = meta.get("年份", "")
    return title, pic, remarks, type_name, area, year, desc


def _player_aaaa(url):
    """vodplay 页 → (play_url, from, encrypt)"""
    html = _get(url)
    m = re.search(r"var player_aaaa=(\{.*?\})\s*</script>", html, re.S)
    if not m:
        return "", "", 0
    try:
        cfg = json.loads(m.group(1))
    except Exception:
        return "", "", 0
    u = str(cfg.get("url") or "")
    enc = int(cfg.get("encrypt") or 0)
    if enc and u:
        # 苹果CMS 常见 encrypt=1/2：unescape + base64，做防御性解码（当前站点实测全为 0）
        try:
            u2 = urllib.parse.unquote(u)
            pad = "=" * (-len(u2) % 4)
            dec = base64.b64decode(u2 + pad).decode("utf-8", "replace")
            if dec:
                u = dec
        except Exception:
            pass
    return u, str(cfg.get("from") or ""), enc


# ===== 官方站三级解析（照搬站点 player.js → public.php 的真实链路）=====
# 实测 2026-12-07：public.php 指定 HLS 线路 id，直接返回 format=hls 的 ticket url，
# 再请求 ticket url 即得 #EXTM3U 正片，两级搞定，不用走 qlplayer 第三级。
# code=qq/qiyi/youku/mgtv/bilibili 全部实测可用；qq/bilibili 线路额外下发 4K 接口。
import secrets as _secrets

# 优先尝试的 HLS 线路 id（从 public.php 的 interfaces 动态确认，这里是实测命中的）
_HLS_IFACE_IDS = (
    "a91df2fc82cfbbd7",  # LX-4K   (2026-12-07 新增，qq 线路默认直出 hls)
    "4490061a07d5750e",  # FY-4K   (2026-12-07 新增)
    "5574ef209f3fff55",  # ZX-1080
    "f731830786c6eb56",  # LX1-1080
    "521f02885e3fa948",  # FY-1080
    "f14dd7ed1f8c84de",  # LX2-1080
)
# 站点码映射：player_aaaa 的 from → public.php 的 code
_SITE_CODE = {
    "qq": "qq", "qiyi": "qiyi", "iqiyi": "qiyi",
    "youku": "youku", "bilibili": "bilibili", "bili": "bilibili",
    "mgtv": "mgtv", "sohu": "sohu", "tespa": "tespa",
}
_LX_APIS = ("https://jx.lxyy.club/public.php",      # 主域
            "https://jx1.lxyy.club/public.php")     # 站点官方配置用的备用域，主域挂了切换
_LX_PAGE = "https://jx.lxyy.club/"
_PARSE_CACHE = {}          # url -> (expire_ts, m3u8)
_PARSE_CACHE_TTL = 180     # 3 分钟（ticket 带签名，缓存太久会拿到过期票转圈）
_PARSE_FAIL = {}           # url -> fail_ts（负缓存，快速跳过）
_PARSE_FAIL_TTL = 20       # 失败负缓存 20 秒（原来 120 秒太长，一次失败就 2 分钟全走 parse:1 等待页）


def _check_mpd_4k(url, timeout=6):
    """4K mpd 加固：拉下来确认是真 mpd、并且带 4K 尺寸，才交给播放器。

    只用于「B站4K」这一条新线路，不影响原版任何一条。
    验不过就返回 False → 落回原来的解析链（1080P 那条照样能播）。
    """
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
            body = r.read(8000).decode("utf-8", "replace")
    except Exception:
        return False
    if "<MPD" not in body:
        return False
    for w, h in re.findall(r'width="(\d+)" height="(\d+)"', body):
        if int(w) >= 3840 or int(h) >= 2160:
            return True
    return False


def _resolve_4k(page_url, from_="", budget=12):
    """B站 4K：单独取 public.php 的 mpd（DASH）。

    为什么单独一条线路：
      - mpd 里视频 3840x1600 / 4096x1716，是真 4K；
      - mpd 本身、mpd 指向的 B站 CDN 分片，**都不需要 Referer**
        （实测：不带 Referer 也 200），播放器认不认 header 都能播；
      - mpd 里 video / audio 两个 AdaptationSet 齐全，音轨不缺；
      - native_hls 那条 HLS 要 Referer 且子列表用 EXT-X-DEFINE，风险大，不用它。

    拿不到就返回 ""，调用方落回原来的解析链，行为跟原版完全一致。
    """
    now = time.time()
    deadline = now + budget
    code = "bilibili"
    if not page_url or "bilibili" not in page_url.lower():
        code = _SITE_CODE.get((from_ or "").lower()) or ""
        if not code:
            return ""
    for api in _LX_APIS:
        if time.time() > deadline:
            break
        for iid in ("", "a91df2fc82cfbbd7", "4490061a07d5750e"):
            if time.time() > deadline:
                break
            try:
                body = {"url": page_url, "code": code,
                        "browser": _secrets.token_hex(16),
                        "interface": iid, "excluded": [], "caller": _LX_PAGE}
                res = json.loads(_http_post_json(api, body, timeout=12))
            except Exception:
                continue
            if not res.get("success"):
                continue
            if str(res.get("format") or "").lower() == "dash":
                u = str(res.get("url") or "")
                if u.startswith("http") and _check_mpd_4k(u):
                    # 独立缓存 key！原版 _resolve_official 用的是 _PARSE_CACHE[page_url]，
                    # 共用一个 key 会让先播 4K 再播原版 B站 时，原版拿到 mpd，行为被污染。
                    _PARSE_CACHE["4k|" + page_url] = (now + _PARSE_CACHE_TTL, u)
                    return u
    return ""


def _http_post_json(url, obj, timeout=15):
    data = json.dumps(obj).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Referer": _LX_PAGE,
        "Content-Type": "application/json", "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
        return r.read().decode("utf-8", "replace")


def _resolve_official(page_url, from_="", budget=12):
    """官网页 → m3u8。成功返回 m3u8 url，失败返回 ""。"""
    now = time.time()
    deadline = now + budget   # 总耗时预算：真机点播不能久等，超时快速退回，避免转圈
    hit = _PARSE_CACHE.get(page_url)
    if hit and hit[0] > now:
        return hit[1]
    if _PARSE_FAIL.get(page_url, 0) > now:
        return ""
    code = _SITE_CODE.get((from_ or "").lower()) or _SITE_CODE.get(
        (from_ or "").lower().split("_")[0]) or ""
    if not code:
        # 从域名猜
        if "qq.com" in page_url:
            code = "qq"
        elif "iqiyi.com" in page_url:
            code = "qiyi"
        elif "youku.com" in page_url:
            code = "youku"
        elif "bilibili.com" in page_url:
            code = "bilibili"
        elif "mgtv.com" in page_url:
            code = "mgtv"
    if not code:
        return ""
    for api in _LX_APIS:      # 主域失败切备用域（jx1 是站点官方配置在用的）
        try:
            # 每个线路用独立 browser：public.php 对 browser 有会话绑定，复用/固定都可能失败
            def _body(iid, br):
                return {"url": page_url, "code": code, "browser": br,
                        "interface": iid, "excluded": [], "caller": _LX_PAGE}

            # 1) 动态拿 interfaces（优先用服务端实时下发的线路 id，硬编码仅兜底）
            ids = []
            probe_br = _secrets.token_hex(16)
            for _ in range(2):  # 探测本身也重试一次
                if time.time() > deadline:
                    break
                try:
                    probe = json.loads(_http_post_json(api, _body("", probe_br), timeout=12))
                    for it in probe.get("interfaces") or []:
                        if it.get("type") in ("json", "hls") and it.get("id"):
                            if it["id"] not in ids:
                                ids.append(it["id"])
                    if ids:
                        break
                except Exception:
                    probe_br = _secrets.token_hex(16)
            # 动态优先，硬编码兜底追加
            for x in _HLS_IFACE_IDS:
                if x not in ids:
                    ids.append(x)

            # 2) 逐线路取 hls/m3u8。format=hls 的 ticket 直接信任，不再预读校验
            #    （原来多请求一次做校验，真机上一超时就误判失败 → 退回 parse:1 等待页）
            for iid in ids:
                if time.time() > deadline:
                    break
                res = None
                got = False
                for attempt in range(2):  # 每条线路重试一次，不同 browser
                    if time.time() > deadline:
                        break
                    br = _secrets.token_hex(16)
                    try:
                        res = json.loads(_http_post_json(api, _body(iid, br), timeout=12))
                        got = True
                    except Exception:
                        continue
                # 原版这里没判断"这条线路到底拿到响应没有"：
                # 首个接口两次都失败时 res 根本没定义 → NameError →
                # 被外层 except 吞掉 → 整条链断掉 → 只能走 playerContent 的兜底。
                # 现在只把"这条线路一个响应都没拿到"判成跳过，
                # **其余行为与原版完全一致**：同样用最后一次拿到的 res、
                # 同样的接口顺序、同样的格式判断、同样打两次。
                if not got or not res.get("success") or not res.get("url"):
                    continue
                fmt = str(res.get("format") or "")
                hls_url = str(res.get("url") or "")
                # native = 官方 CDN 原始文件（B站 flv/mp4 等），Ijk/Exo 都能直接播
                if fmt in ("hls", "m3u8", "native") and hls_url.startswith("http"):
                    _PARSE_CACHE[page_url] = (now + _PARSE_CACHE_TTL, hls_url)
                    return hls_url
                # format=web/qq 是二级页、format=dash 是 mpd（Ijk 解不了），跳过
        except Exception:
            continue          # 该域整体失败 → 切下一个解析域
    _PARSE_FAIL[page_url] = now + _PARSE_FAIL_TTL
    return ""


try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        pass


class Spider(_BaseSpider):
    def __init__(self):
        self._nav = []
        self._ext = {}
        self._last_diag = ""
        self._last_verify_html = ""

    def init(self, extend=""):
        # 影视仓加载后第一步会调 init(extend)：必须存在，缺了首页整个空白
        try:
            if isinstance(extend, dict):
                self._ext = dict(extend)
            elif extend:
                self._ext = json.loads(str(extend))
        except Exception:
            self._ext = {}

    def getDependence(self):
        return []

    def homeContent(self, filter):
        result = {"class": [{"type_id": t, "type_name": n} for t, n in TYPE_MAP]}
        try:
            html = _get(BASE + "/")
            blocks = _home_blocks(html)
            alias = {"电影": "20", "剧集": "37", "连续剧": "37", "动漫": "43", "综艺": "45"}
            videos = []
            for name, body in blocks:
                if name in alias:
                    wanted_id = alias[name]
                    for v in _parse_cards(body)[:12]:
                        v["type_id"] = wanted_id
                        videos.append(v)

            result["list"] = videos
        except Exception as e:
            result["list"] = [{"vod_id": "0", "vod_name": "ERR " + str(e)[:120],
                               "vod_pic": "", "vod_remarks": "diagnostic"}]
        return result

    def homeVideoContent(self):
        # 影视仓首页推荐位只认 list 字段
        try:
            return {"list": self.homeContent(None).get("list", [])}
        except Exception as e:
            return {"list": [{"vod_id": "0", "vod_name": "ERR-HVC " + str(e)[:120],
                              "vod_pic": "", "vod_remarks": "diagnostic"}]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        url = "%s/vodtype/%s%s.html" % (BASE, tid, ("-" + str(pg)) if pg > 1 else "")
        html = _get(url)
        vods = _parse_cards(html)
        # 每页 30 条，取不满视为尾页
        return {"list": vods, "page": pg, "pagecount": pg + 1 if len(vods) >= 30 else pg,
                "limit": 30, "total": 99999}

    def detailContent(self, ids):
        vid = str(ids[0]).split("-")[0]
        if vid == "0":
            # 诊断卡被点击：简介里直接展示完整诊断信息（同一 Spider 实例内可读回）
            return {"list": [{"vod_id": "0", "vod_name": "盘库搜索诊断",
                              "vod_pic": "", "vod_remarks": "诊断",
                              "vod_year": "", "vod_area": "", "type_name": "",
                              "vod_content": (self._last_diag or
                                              "未取到诊断信息。请回到搜索结果页，"
                                              "把诊断卡片的标题文字截图反馈。"),
                              "vod_play_from": "", "vod_play_url": ""}]}
        html = _get("%s/voddetail/%s.html" % (BASE, vid))
        title, pic, remarks, type_name, area, year, desc = _detail_meta(html)
        play_from, play_url = [], []
        bili = None
        for name, sid, eps in _play_groups(html):
            names, urls = [], []
            for ep_name, nid in eps:
                names.append(ep_name)
                urls.append("%s-%s-%s" % (vid, sid, nid))
            play_from.append(name)
            play_url.append("#".join(n + "$" + u for n, u in zip(names, urls)))
            # 记下 B站 那条线路的集数，后面再加一条「B站4K」
            if bili is None and ("b站" in name.lower() or "bilibili" in name.lower()):
                bili = (names, urls)
        # 额外挂一条「B站4K」：走 mpd(DASH) 的真 4K，原来的线路一条都没动
        if bili:
            names, urls = bili
            play_from.append("B站4K")
            play_url.append("#".join(n + "$" + u for n, u in zip(names, urls)))
        # 仅调整输出，不改网页解析和播放逻辑：同名线路合并，B站4K第一、
        # 腾讯第二，其他主线路保持原顺序，备用线路最后。
        merged, merged_index = [], {}
        for name, urls in zip(play_from, play_url):
            key = name.strip().lower()
            if key not in merged_index:
                merged_index[key] = len(merged)
                merged.append([name, urls])
                continue
            old_urls = merged[merged_index[key]][1]
            seen = set(x.rsplit("$", 1)[-1] for x in old_urls.split("#") if x)
            additions = []
            for item in urls.split("#"):
                play_id = item.rsplit("$", 1)[-1]
                if item and play_id not in seen:
                    seen.add(play_id)
                    additions.append(item)
            if additions:
                merged[merged_index[key]][1] = old_urls + "#" + "#".join(additions)
        bili4k_rows = [r for r in merged if r[0] == "B站4K"]
        qq_rows = [r for r in merged if "腾讯" in r[0] or r[0].strip().lower() in ("qq", "tencent")]
        backup_rows = [r for r in merged if "备用" in r[0] or "备线" in r[0] or "backup" in r[0].lower()]
        other_rows = [r for r in merged if r not in bili4k_rows and r not in qq_rows and r not in backup_rows]
        ordered = bili4k_rows + qq_rows + other_rows + backup_rows
        play_from = [r[0] for r in ordered]
        play_url = [r[1] for r in ordered]
        vod = {
            "vod_id": vid, "vod_name": title, "vod_pic": pic,
            "vod_remarks": remarks, "vod_year": year, "vod_area": area,
            "type_name": type_name, "vod_content": desc,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        # 影视仓/catvod 传入的 id 是列表，正常应为 ["<vid>-<sid>-<nid>"]，
        # 也可能带线路名前缀（"名称$vid-sid-nid"），这里统一提取并清洗。
        raw = str(id[0]) if isinstance(id, (list, tuple)) and id else str(id)
        if "$" in raw:
            raw = raw.split("$")[-1]
        raw = raw.strip()
        if not raw or not re.match(r"^\d+-\d+-\d+$", raw):
            return {"parse": 0, "playUrl": "", "url": "",
                    "header": dict(HEADERS)}
        url = "%s/vodplay/%s.html" % (BASE, raw)
        try:
            u, from_, enc = _player_aaaa(url)
        except Exception:
            return {"parse": 0, "playUrl": "", "url": "",
                    "header": dict(HEADERS)}
        if not u:
            return {"parse": 0, "playUrl": "", "url": "",
                    "header": dict(HEADERS)}
        # 官方站页面链接（qq/youku/qiyi/bilibili）：源内走站点同款解析链
        if not re.search(r"\.(m3u8|mp4|flv)(\?|$)", u, re.I):
            # 「B站4K」线路：单独取 mpd（DASH）拿真 4K。
            # 拿不到就直接落回下面原来的解析链，原版行为一点没动。
            if "4K" in str(flag or "").upper():
                u4k = _resolve_4k(u, from_)
                if u4k:
                    return {"parse": 0, "playUrl": "", "url": u4k,
                            "header": dict(HEADERS)}
            resolved = _resolve_official(u, from_)
            if not resolved:
                # 第一次失败可能是负缓存/瞬时抖动：清掉负缓存强制再解析一轮，
                # 尽量直出 m3u8（避免退回影视仓的"正在准备画面"等待页）
                _PARSE_FAIL.pop(u, None)
                resolved = _resolve_official(u, from_, budget=8)
            if resolved:
                # 解析出 m3u8，直出给播放器（ticket 带签名，header 带上站点来源）
                hdr = dict(HEADERS)
                hdr["Referer"] = _LX_PAGE
                return {"parse": 0, "playUrl": "", "url": resolved,
                        "header": hdr}
            # 极端情况仍解不出 → 退回站点 playerconfig.js 给该线路配置的同款解析页，
            # 交给影视仓嗅探（能播，但会显示等待页）；无配置的线路回传原始官网页
            api = PARSE_API.get((from_ or "").lower())
            return {"parse": 1, "playUrl": "", "url": (api + u) if api else u,
                    "header": dict(HEADERS), "flag": from_ or flag}
        # m3u8 直链：master 或子索引都交给播放器自行展开；注入完整 header
        return {"parse": 0, "playUrl": "", "url": u,
                "header": dict(HEADERS)}

    def searchContent(self, key, quick, pg="1"):
        # 搜索永不抛异常：异常时吐"诊断卡"到结果里，设备上直接能看到失败原因
        # 注意：壳传的 quick 可能是 True/"1"（联想）或 "0"/""（确认），先归一化成 bool
        qk = str(quick).lower() in ("1", "true", "True", True)
        try:
            return self._do_search(key, pg, quick=qk)
        except Exception as e:
            self._last_diag = "关键字:%s\r\n搜索异常:%r\r\n\r\n这是源代码内部错误而非网络问题。" % (key, e)
            return {"list": [{"vod_id": "0", "vod_name": "搜索异常:" + str(e)[:80],
                              "vod_pic": "", "vod_remarks": "诊断",
                              "vod_year": "", "vod_area": ""}],
                    "page": 1, "pagecount": 1, "limit": 30, "total": 1}

    def quickSearchContent(self, key, quick, pg="1"):
        # 部分壳优先调用 quickSearchContent，缺这个方法会直接搜索失败
        return self.searchContent(key, quick, pg)

    def _do_search(self, key, pg, quick=False):
        pg = int(pg or 1)
        # 关键字预处理：设备端可能传入已编码（%xx）或把空格写成 + 的关键字
        kw = (key or "").strip()
        if "%" in kw:
            try:
                dec = urllib.parse.unquote(kw)
                if dec and dec.strip():
                    kw = dec.strip()
            except Exception:
                pass
        kw = kw.replace("+", " ").strip()
        if not kw:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 30, "total": 0}
        # 结果缓存：壳搜索会调两轮（输入联想 quick=True + 回车确认 quick=False），
        # 同关键字第二轮直接秒回，弱网下不会因联想超时被判搜索失败
        ck = (kw, pg)
        now = time.time()
        hit = _SEARCH_CACHE.get(ck)
        if hit and hit[0] > now:
            return hit[1]
        enc = urllib.parse.quote(kw)
        # quick 联想模式：单次 6 秒极速返回，绝不让壳的联想阶段超时；
        # 确认模式：8 秒 × 多轮兜底
        timeout, retries = (6, 0) if quick else (8, 1)
        html, vods = "", []
        last_err = ""
        # ① 优先走站内 suggest JSON 接口（mid=1）：轻量、无验证、自带图片。
        #    HTML /vodsearch/ 页会被站点"请完成验证"拦截，suggest 不设防。
        #    苹果CMS suggest 不分页，仅第一页可用；pg>1 走 HTML 兜底链。
        if pg == 1:
            try:
                rj = _get(BASE + "/index.php/ajax/suggest?mid=1&wd=%s&limit=50" % enc,
                          timeout=timeout, retries=retries, session=True, headers={
                              "User-Agent": UA, "Referer": BASE + "/",
                              "Accept": "application/json"})
                j = json.loads(rj)
                if int(j.get("code") or 0) == 1 and j.get("list"):
                    vods = [{"vod_id": str(it.get("id") or "").strip(),
                             "vod_name": str(it.get("name") or "").strip(),
                             "vod_pic": str(it.get("pic") or ""),
                             "vod_remarks": "", "vod_year": "", "vod_area": ""}
                            for it in j["list"]
                            if str(it.get("id") or "").strip() and str(it.get("name") or "").strip()]
            except Exception as e:
                last_err = str(e)
                vods = []
            if vods:
                result = {"list": vods, "page": 1, "pagecount": 1,
                          "limit": 50, "total": 99999}
                _SEARCH_CACHE[ck] = (now + _SEARCH_CACHE_TTL, result)
                return result
        # ② HTML 兜底链：三种搜索 URL 变体（标准伪静态 / 表单 query 式 / index.php 式）
        paths = ["/vodsearch/%s----------%d---.html" % (enc, pg),
                 "/vodsearch/-------------%d.html?wd=%s" % (pg, enc),
                 "/index.php/vodsearch/%s----------%d---.html" % (enc, pg)]
        # 搜索请求走 Cookie 会话通道（session=True）；其它页面不受影响
        for p in paths:
            try:
                html = _get(BASE + p, timeout=timeout, retries=retries, session=True, headers={
                    "User-Agent": UA, "Referer": BASE + "/",
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9"})
                vods = _parse_cards(html)
            except Exception as e:
                last_err = str(e)
                vods = []
            if vods:
                break
            if quick:
                break        # 联想模式只打一条路径，剩下的留给回车后的完整搜索
        # 移动 UA 拿不到 → 退避 1 秒后换桌面 UA 再试一轮（部分 CDN/风控按 UA 区分）；
        # 联想模式跳过，绝不让壳的联想阶段久等
        if not vods and not quick:
            time.sleep(1.0)
            desk = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Referer": BASE + "/",
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9"}
            for p in paths:
                try:
                    html = _get(BASE + p, timeout=timeout, retries=retries, session=True, headers=desk)
                    vods = _parse_cards(html)
                except Exception as e:
                    last_err = str(e)
                    vods = []
                if vods:
                    break
        # 站点对 /vodsearch/ 有"请完成验证"防护（浏览器靠验证 JS 拿放行 cookie）：
        # 先访问首页建立 Cookie 会话，再重试搜索；联想模式不做（太慢）
        if not vods and not quick and _is_verify_page(html):
            self._last_verify_html = html          # 留档，action("verify_dump") 可取
            try:
                _get(BASE + "/", timeout=8, retries=0, session=True)
            except Exception:
                pass
            for p in paths:
                try:
                    html = _get(BASE + p, timeout=timeout, retries=0, session=True)
                    vods = _parse_cards(html)
                except Exception as e:
                    last_err = str(e)
                    vods = []
                if vods:
                    break
        # 搜索结果唯一时站点会 302 跳详情页 → 用详情页信息兜底成一张卡片
        if not vods and html and 'class="detail-title"' in html:
            try:
                title, pic, remarks, _, _, year, _ = _detail_meta(html)
                m = re.search(r'href="/voddetail/(\d+)\.html"', html)
                vid = m.group(1) if m else ""
                if vid and title:
                    vods = [{"vod_id": vid, "vod_name": title, "vod_pic": pic or "",
                             "vod_remarks": remarks or "", "vod_year": year or "",
                             "vod_area": ""}]
            except Exception:
                vods = []
        result = {"list": vods, "page": pg, "pagecount": pg + 1 if len(vods) >= 30 else pg,
                  "limit": 30, "total": 99999}
        if vods:
            # 只缓存有结果的；空结果不缓存，回车确认后允许重试完整链路
            _SEARCH_CACHE[ck] = (now + _SEARCH_CACHE_TTL, result)
        else:
            # 诊断卡只在"确认搜索"时给；联想阶段静默空结果，避免界面闪诊断卡
            if not quick:
                if _is_verify_page(html):
                    note = "站点验证拦截(已尝试suggest+建会话+换UA重试)"
                elif html:
                    # 带页面片段：能直接看出拿到的是正常页、限流页还是乱码
                    frag = re.sub(r"<[^>]+>", " ", html[:600])
                    frag = re.sub(r"\s+", " ", frag).strip()[:42]
                    note = "页面%d字节 片段:%s" % (len(html), frag or "纯乱码(压缩未解)")
                else:
                    note = "网络层失败:%s" % last_err[:60]
                self._last_diag = ("关键字:%s\r\n%s\r\n\r\n已尝试:suggest接口 + 3种搜索URL"
                                   " + 桌面UA + 建Cookie会话\r\n"
                                   "看到这条信息说明网络能连上站点，"
                                   "但返回的内容不是正常搜索页。") % (key, note)
                result["list"] = [{"vod_id": "0",
                                   "vod_name": ("诊断|收到:%s|%s" % (repr(key)[:30], note))[:110],
                                   "vod_pic": "", "vod_remarks": "诊断",
                                   "vod_year": "", "vod_area": ""}]
        return result

    def isVideoFormat(self, url):
        return True

    def manualVideoCheck(self):
        return False

    def action(self, action):
        # 设备端一键网络自检：TVBox/影视仓里执行 action("net_check")
        # 依次测 DNS → 首页 → 搜索，能直接看出卡在哪一层
        result = ""
        if action and str(action).strip().startswith("net_check"):
            lines = ["盘库网络自检 " + time.strftime("%H:%M:%S")]
            try:
                import socket
                ip = socket.getaddrinfo("4k01.pianku.online", 443)[0][4][0]
                lines.append("1.DNS解析: OK -> " + ip)
            except Exception as e:
                lines.append("1.DNS解析: 失败 -> " + str(e)[:80])
            t0 = time.time()
            try:
                h = _get(BASE + "/", timeout=8, retries=0)
                lines.append("2.首页: OK %d字节 耗时%.1fs" % (len(h), time.time() - t0))
            except Exception as e:
                lines.append("2.首页: 失败 -> %s (耗时%.1fs)" % (str(e)[:80], time.time() - t0))
            t0 = time.time()
            try:
                h2 = _get(BASE + "/vodsearch/%E5%BA%86%E4%BD%99%E5%B9%B4----------1---.html",
                          timeout=8, retries=0, session=True)
                n = len(_parse_cards(h2))
                lines.append("3.搜索: OK %d条 耗时%.1fs" % (n, time.time() - t0))
            except Exception as e:
                lines.append("3.搜索: 失败 -> %s (耗时%.1fs)" % (str(e)[:80], time.time() - t0))
            result = "\n".join(lines)
        elif action and str(action).strip().startswith("verify_dump"):
            # 输出最近一次验证页的原始内容片段，用于分析站点验证 JS
            h = self._last_verify_html or ""
            if h:
                result = ("验证页%d字节:\r\n%s" % (len(h), h[:1500]))
            else:
                result = "暂无验证页存档(需先触发一次搜索)"
        return result

    def localProxy(self, param):
        return None

    def getName(self):
        return "盘库4K"

    def destroy(self):
        pass

    

    

    