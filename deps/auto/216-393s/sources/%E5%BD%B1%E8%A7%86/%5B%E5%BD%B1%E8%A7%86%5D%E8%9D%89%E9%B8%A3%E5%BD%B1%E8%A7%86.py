# -*- coding: utf-8 -*-
# TVBox / FongMi 影视源 - chanmea.cc

import sys
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote, urljoin

import requests
from requests.adapters import HTTPAdapter

try:
    from urllib3.util.retry import Retry
except ImportError:
    from requests.packages.urllib3.util.retry import Retry

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        def getProxyUrl(self):
            return ""

try:
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass


# ==================== 站点配置 ====================
VERSION = "1.2.1"
HOST = "http://chanmea.cc"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0.0.0 Safari/537.36")

TTL_HOME = 1800
TTL_SUBCAT = 3600
TTL_CATEGORY = 180
TTL_DETAIL = 600
TTL_SEARCH = 60

POOL_SIZE = 32
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 15
# ==================================================


class Spider(BaseSpider):

    # 直链正则，类属性复用
    _STREAM_RE = re.compile(
        r'\.(?:m3u8|mp4|flv|mkv|ts|avi|mov|webm|m4v)(?:[?#]|$)',
        re.I,
    )

    def getName(self):
        return f"ChanMea影视 v{VERSION}"

    def init(self, extend=""):
        self.host = HOST
        self.ua = UA
        self.version = VERSION
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

        retry = Retry(
            total=2,
            backoff_factor=0.3,
            status_forcelist=[500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(
            pool_connections=POOL_SIZE,
            pool_maxsize=POOL_SIZE,
            max_retries=retry,
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        self._cache = {}
        self._cache_lock = threading.Lock()

        print(f"[ChanMea] 初始化完成 v{VERSION} - {self.host}")

    def destroy(self):
        try:
            with self._cache_lock:
                self._cache.clear()
        except Exception:
            pass
        try:
            self.session.close()
        except Exception:
            pass

    # ==================== 播放基础判定 ====================
    def _looks_like_stream(self, url):
        if not url:
            return False
        low = url.lower()
        if low.startswith(("data:", "blob:")):
            return False
        return bool(self._STREAM_RE.search(low))

    def isVideoFormat(self, url):
        return self._looks_like_stream(url or "")

    def manualVideoCheck(self):
        return False

    # ==================== 缓存工具 ====================
    def _cache_get(self, key):
        with self._cache_lock:
            item = self._cache.get(key)
            if not item:
                return None
            value, expire_at = item
            if time.time() > expire_at:
                self._cache.pop(key, None)
                return None
            return value

    def _cache_set(self, key, value, ttl):
        with self._cache_lock:
            self._cache[key] = (value, time.time() + ttl)

    # ==================== HTTP ====================
    def _get(self, url, referer=None, use_cache=True, ttl=300):
        if use_cache:
            cached = self._cache_get(url)
            if cached is not None:
                return cached

        headers = {}
        if referer:
            headers["Referer"] = referer

        try:
            r = self.session.get(
                url, headers=headers,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                verify=False,
            )
            if r.status_code == 200:
                r.encoding = "utf-8"
                text = r.text
                if use_cache:
                    self._cache_set(url, text, ttl)
                return text
            print(f"[ChanMea] HTTP {r.status_code} - {url}")
        except Exception as e:
            print(f"[ChanMea] Error: {url} - {e}")
        return ""

    # ==================== 图片 URL 优化 ====================
    def _fix_pic(self, pic):
        if not pic:
            return ""
        pic = pic.strip()
        if pic.startswith("//"):
            pic = "https:" + pic
        elif pic.startswith("http://"):
            pic = "https://" + pic[7:]
        if "?" in pic:
            base, qs = pic.split("?", 1)
            keep = []
            for part in qs.split("&"):
                key = part.split("=", 1)[0].lower()
                if key in ("auth", "auth_key", "sign", "token", "expires", "e"):
                    keep.append(part)
            pic = base + ("?" + "&".join(keep) if keep else "")
        return pic

    # ==================== 播放：URL 工具 ====================
    def _abs_url(self, url, base):
        """相对地址补全；同时清理 HTML 实体与引号。"""
        if not url:
            return ""
        u = url.strip().strip('\'"').replace("&amp;", "&")
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http://") or u.startswith("https://"):
            return u
        if u.startswith("/"):
            m = re.match(r'(https?://[^/]+)', base or self.host)
            return (m.group(1) if m else self.host) + u
        try:
            return urljoin(base or (self.host + "/"), u)
        except Exception:
            return u

    def _decode_url_param(self, s):
        """对 ?url= 参数做多次解码，处理多重 %25 编码。"""
        if not s:
            return ""
        cur = s.replace("&amp;", "&")
        for _ in range(3):
            if "%" not in cur:
                break
            try:
                nxt = unquote(cur)
            except Exception:
                break
            if nxt == cur:
                break
            cur = nxt
        return cur

    def _base_header(self, referer=None):
        return {
            "User-Agent": self.ua,
            "Referer": referer or (self.host + "/"),
        }

    def _resp_stream(self, url, referer=None):
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": self._base_header(referer=referer),
        }

    def _resp_parse(self, url, referer=None):
        return {
            "parse": 1,
            "playUrl": "",
            "url": url,
            "header": self._base_header(referer=referer),
        }

    def _extract_from_html(self, html, base_url):
        """
        从页面里抽取候选播放地址，返回 [(kind, url)]
        kind: 'stream' = 直链 | 'iframe' = 需外壳/解析器嗅探
        """
        if not html:
            return []

        out = []
        seen = set()

        def add(kind, u):
            if not u or u in seen:
                return
            seen.add(u)
            out.append((kind, u))

        # ① player_aaaa / player_bbb = {...}
        for m in re.finditer(r'player_[A-Za-z]+\s*=\s*(\{[\s\S]*?\})', html):
            blob = m.group(1)
            um = re.search(r'["\']url["\']\s*:\s*["\']([^"\']+)["\']', blob)
            if not um:
                continue
            u = self._abs_url(um.group(1), base_url)
            if self._looks_like_stream(u):
                add("stream", u)
            elif u.startswith("http"):
                add("iframe", u)

        # ② 页面级变量 / url: 字面量
        for pat in (
            r'["\']url["\']\s*:\s*["\']([^"\']+\.(?:m3u8|mp4|flv|mkv|ts)[^"\']*)["\']',
            r'\bvar\s+url\s*=\s*["\']([^"\']+)["\']',
            r'\bmain\s*=\s*["\']([^"\']+)["\']',
            r'\b(?:videoUrl|video_url|playUrl|play_url|now)\s*[:=]\s*["\']([^"\']+)["\']',
        ):
            for m in re.finditer(pat, html, re.I):
                u = self._abs_url(m.group(1), base_url)
                if self._looks_like_stream(u):
                    add("stream", u)

        # ③ <video>/<source>
        for m in re.finditer(r'<(?:video|source)\b[^>]*\bsrc=["\']([^"\']+)["\']', html, re.I):
            u = self._abs_url(m.group(1), base_url)
            if self._looks_like_stream(u):
                add("stream", u)

        # ④ iframe（含 ?url= 解包）
        for m in re.finditer(r'<iframe\b[^>]*\bsrc=["\']([^"\']+)["\']', html, re.I):
            src = self._abs_url(m.group(1), base_url)
            if not src:
                continue
            um = re.search(r'[?&]url=([^&"\']+)', src)
            if um:
                real = self._decode_url_param(um.group(1))
                real = self._abs_url(real, src)
                if self._looks_like_stream(real):
                    add("stream", real)
                    continue
            if self._looks_like_stream(src):
                add("stream", src)
            else:
                add("iframe", src)

        # ⑤ 全页兜底：直接甩在 JS / 注释里的 m3u8
        for m in re.finditer(
            r'https?://[^\s"\'<>]+?\.(?:m3u8|mp4|flv|mkv|ts)(?:\?[^\s"\'<>]*)?',
            html,
        ):
            add("stream", m.group(0))

        return out

    # ==================== 解析：列表页 ====================
    def _parse_list(self, html):
        if not html:
            return []
        items = []
        seen = set()
        li_blocks = re.findall(r'<li\s+class="col-[^"]*">(.*?)</li>', html, re.S)
        for b in li_blocks:
            m = re.search(r'href="\??vodss-(\d+)\.html"', b)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)

            tm = re.search(r'<h4\s+class="title text-overflow">\s*<a[^>]*title="([^"]*)"', b)
            if not tm:
                tm = re.search(r'<a[^>]*title="([^"]*)"', b)
            title = tm.group(1).strip() if tm else ""

            pm = re.search(r'data-original="([^"]*)"', b)
            if not pm:
                pm = re.search(r'background-image:\s*url\([\'"]?([^\'")]+)', b)
            pic = self._fix_pic(pm.group(1).strip() if pm else "")

            rm = re.search(r'<span\s+class="pic-tag[^"]*"[^>]*>([^<]+)</span>', b)
            remarks = rm.group(1).strip() if rm else ""

            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })
        return items

    # ==================== 解析：搜索页 ====================
    def _parse_search_list(self, html):
        if not html:
            return []
        m = re.search(
            r'<ul\s+[^>]*class="[^"]*myui-vodlist__media[^"]*"[^>]*id="searchList"[^>]*>(.*?)</ul>',
            html, re.S
        )
        if not m:
            m = re.search(
                r'<ul\s+[^>]*class="[^"]*myui-vodlist__media[^"]*"[^>]*>(.*?)</ul>',
                html, re.S
            )
        if not m:
            return []

        container = m.group(1)
        items = []
        seen = set()

        li_blocks = re.findall(r'<li\s+class="clearfix"[^>]*>(.*?)</li>', container, re.S)
        if not li_blocks:
            li_blocks = re.findall(r'<li[^>]*>(.*?)</li>', container, re.S)

        for b in li_blocks:
            idm = re.search(r'href="\??vodss-(\d+)\.html"', b)
            if not idm:
                continue
            vid = idm.group(1)
            if vid in seen:
                continue
            seen.add(vid)

            tm = re.search(r'<a[^>]*class="[^"]*myui-vodlist__thumb[^"]*"[^>]*title="([^"]*)"', b)
            if not tm:
                tm = re.search(r'<a[^>]*title="([^"]*)"', b)
            if not tm:
                tm = re.search(r'<h4\s+class="title">\s*<a[^>]*>\s*(.*?)\s*</a>', b, re.S)
                title = re.sub(r'<[^>]+>', '', tm.group(1)).strip() if tm else ""
            else:
                title = tm.group(1).strip()

            pm = re.search(r'data-original="([^"]*)"', b)
            if not pm:
                pm = re.search(r'background-image:\s*url\([\'"]?([^\'")]+)', b)
            pic = self._fix_pic(pm.group(1).strip() if pm else "")

            rm = re.search(r'<span\s+class="pic-tag[^"]*"[^>]*>([^<]+)</span>', b)
            remarks = rm.group(1).strip() if rm else ""

            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })
        return items

    # ==================== 解析：子分类 / 分页 ====================
    def _parse_subcats(self, html):
        if not html:
            return []
        subs = []
        seen = set()
        for sid, name in re.findall(r'href="\?lists-(\d+)\.html"[^>]*>([^<]+)</a>', html):
            sid = sid.strip()
            name = name.strip()
            if not sid or not name or sid in seen:
                continue
            seen.add(sid)
            subs.append({"n": name, "v": sid})
        return subs

    def _parse_max_page(self, html):
        if not html:
            return 1
        m = re.search(r'<ul[^>]*class="[^"]*myui-page[^"]*"[^>]*>(.*?)</ul>', html, re.S)
        block = m.group(1) if m else html
        pages = re.findall(r'href="\?lists-\d+-(\d+)\.html"', block)
        if pages:
            try:
                return max(int(p) for p in pages)
            except Exception:
                return 1
        return 1

    # ==================== 六接口 ====================
    def homeContent(self, filter):
        classes = [
            {"type_id": "cates-1",  "type_name": "电影"},
            {"type_id": "cates-15", "type_name": "连续剧"},
            {"type_id": "cates-24", "type_name": "综艺"},
            {"type_id": "cates-30", "type_name": "动漫"},
            {"type_id": "cates-47", "type_name": "短剧"},
        ]

        tasks = {"__home__": self.host + "/"}
        for c in classes:
            cat_id = c["type_id"].split("-", 1)[1]
            tasks[f"sub_{cat_id}"] = f"{self.host}/?cates-{cat_id}.html"

        results = {"__home__": "", "sub_1": "", "sub_15": "", "sub_24": "",
                   "sub_30": "", "sub_47": ""}

        pending = {}
        for k, u in tasks.items():
            cached = self._cache_get(u)
            if cached is not None:
                results[k] = cached
            else:
                pending[k] = u

        if pending:
            with ThreadPoolExecutor(max_workers=min(6, len(pending))) as ex:
                fut_map = {}
                for k, u in pending.items():
                    ttl = TTL_HOME if k == "__home__" else TTL_SUBCAT
                    fut = ex.submit(self._get, u, None, True, ttl)
                    fut_map[fut] = k
                for fut in fut_map:
                    k = fut_map[fut]
                    try:
                        results[k] = fut.result() or ""
                    except Exception:
                        results[k] = ""

        filters = {}
        for c in classes:
            tid = c["type_id"]
            cat_id = tid.split("-", 1)[1]
            subs = self._parse_subcats(results.get(f"sub_{cat_id}", ""))
            if subs:
                filters[tid] = [{
                    "key": "sub",
                    "name": "类型",
                    "value": [{"n": "全部", "v": ""}] + subs,
                }]

        videos = self._parse_list(results.get("__home__", ""))
        return {"class": classes, "filters": filters, "list": videos}

    def homeVideoContent(self):
        html = self._get(self.host + "/", use_cache=True, ttl=TTL_HOME)
        return {"list": self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1

        sub = ""
        if isinstance(extend, dict):
            sub = str(extend.get("sub", "") or "")

        tid = str(tid)
        m = re.match(r"cates-(\d+)", tid)
        if m:
            cat_id = m.group(1)
        else:
            m2 = re.match(r"lists-(\d+)", tid)
            if m2:
                cat_id = ""
                if not sub:
                    sub = m2.group(1)
            else:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 0, "total": 0}

        if sub:
            if pg == 1:
                url = f"{self.host}/?lists-{sub}.html"
            else:
                url = f"{self.host}/?lists-{sub}-{pg}.html"
        else:
            if pg > 1:
                return {"list": [], "page": pg, "pagecount": pg,
                        "limit": 0, "total": 0}
            url = f"{self.host}/?cates-{cat_id}.html"

        html = self._get(url, use_cache=True, ttl=TTL_CATEGORY)
        videos = self._parse_list(html)
        pagecount = self._parse_max_page(html)
        if pagecount < pg:
            pagecount = pg

        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": len(videos) if videos else 90,
            "total": pagecount * 90,
        }

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        m = re.search(r'(\d+)', str(raw))
        if not m:
            return {"list": []}
        vid = m.group(1)

        url = f"{self.host}/?vodss-{vid}.html"
        html = self._get(url, use_cache=True, ttl=TTL_DETAIL)
        if not html:
            return {"list": []}

        # ---------- 标题 ----------
        title = ""
        t1 = re.search(r'<h1[^>]*>\s*<a[^>]*title="([^"]*)"', html)
        if t1:
            title = t1.group(1).strip()
        if not title:
            t1b = re.search(r'<h1[^>]*class="title[^"]*"[^>]*>([^<]+)</h1>', html)
            if t1b:
                title = t1b.group(1).strip()
        if not title:
            t2 = re.search(r'<title>\s*《([^》]+)》', html)
            if t2:
                title = t2.group(1).strip()
        if not title:
            t3 = re.search(r'<title>([^,，\-\|]+)', html)
            if t3:
                title = t3.group(1).strip().strip("《》")

        # ---------- 封面 ----------
        pic = ""
        p1 = re.search(r'<meta\s+property="og:image"\s+content="([^"]*)"', html)
        if p1:
            pic = p1.group(1).strip()
        if not pic:
            p2 = re.search(r'<a[^>]*class="[^"]*myui-vodlist__thumb[^"]*"[^>]*title="[^"]*"[^>]*>\s*<img[^>]*data-original="([^"]+)"', html)
            if p2:
                pic = p2.group(1).strip()
        if not pic:
            p3 = re.search(r'<img[^>]*data-original="([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', html)
            if p3:
                pic = p3.group(1).strip()
        if not pic:
            p4 = re.search(r'class="myui-vodlist__thumb[^"]*"[^>]*style="background:\s*url\(([^)]+)\)', html)
            if p4:
                pic = p4.group(1).strip().strip('\'"')
        pic = self._fix_pic(pic)

        # ---------- 简介 ----------
        desc = ""
        d1 = re.search(r'<span\s+class="data"[^>]*>([\s\S]*?)</span>', html)
        if d1:
            desc = re.sub(r'<[^>]+>', '', d1.group(1))
            desc = re.sub(r'\s+', ' ', desc).strip()
        if not desc:
            d2 = re.search(r'<span\s+class="sketch[^"]*content"[^>]*>([\s\S]*?)</span>', html)
            if d2:
                desc = re.sub(r'<[^>]+>', '', d2.group(1))
                desc = re.sub(r'\s+', ' ', desc).strip()
        if not desc:
            d3 = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html)
            if d3:
                desc = d3.group(1).strip()
        if not desc:
            d4 = re.search(r'<meta\s+property="og:description"\s+content="([^"]*)"', html)
            if d4:
                desc = d4.group(1).strip()

        # ---------- 导演 ----------
        director = ""
        dm = re.search(
            r'<span\s+class="text-muted">\s*(?:导演|監督)\s*[:：]?\s*</span>\s*([^<\n]+)',
            html
        )
        if dm:
            director = re.sub(r'&nbsp;', ' ', dm.group(1)).strip().strip(',').strip()
            director = re.sub(r'\s+', ' ', director).strip()

        # ---------- 主演 ----------
        actor = ""
        am = re.search(
            r'<span\s+class="text-muted">\s*(?:主演|演员|出演|配音)\s*[:：]?\s*</span>\s*([^<\n]+)',
            html
        )
        if am:
            actor = re.sub(r'&nbsp;', ' ', am.group(1)).strip().strip(',').strip()
            actor = re.sub(r'\s+', ' ', actor).strip()

        # ---------- 备注 ----------
        remarks = ""
        rm = re.search(r'<h3\s+class="title[^"]*">\s*[^<]*<small[^>]*>([^<]+)</small>', html)
        if rm:
            remarks = rm.group(1).strip()
        if not remarks:
            rm2 = re.search(r'<span\s+class="text-red">([^<]+)</span>', html)
            if rm2:
                remarks = rm2.group(1).strip()
        if not remarks:
            rm3 = re.search(r'<span\s+class="pic-tag[^"]*"[^>]*>([^<]+)</span>', html)
            if rm3:
                remarks = rm3.group(1).strip()

        # ============================================================
        # ---------- 选集提取（兼容两种结构） ----------
        # ============================================================
        line_map = {}
        for sid, name in re.findall(
            r'href="#(?:player|playlist)(\d+)"[^>]*>([^<]+)</a>', html
        ):
            line_map[sid] = name.strip()

        play_from_list = []
        play_url_list = []

        pane_pattern = re.compile(
            r'<div\s+id="(?:player|playlist)(\d+)"[^>]*'
            r'class="[^"]*tab-pane[^"]*"[^>]*>'
            r'([\s\S]*?)'
            r'(?=<div\s+id="(?:player|playlist)\d+"\s|<div\s+class="[^"]*myui-foot|<footer|</body|$)',
            re.I
        )

        for pane_m in pane_pattern.finditer(html):
            sid = pane_m.group(1)
            block = pane_m.group(2)

            pl_blocks = re.findall(
                r'<ul\s+[^>]*class="[^"]*(?:playlist|sort-list|myui-content__list)[^"]*"[^>]*>'
                r'([\s\S]*?)</ul>',
                block, re.I
            )
            if not pl_blocks:
                continue

            eps = []
            for pl in pl_blocks:
                for a_m in re.finditer(
                    r'<a[^>]*href="[^"]*?plays-(\d+)-(\d+)-(\d+)\.html"[^>]*>([\s\S]*?)</a>',
                    pl
                ):
                    v, s, e, inner = a_m.groups()
                    ep_name = re.sub(r'<[^>]+>', '', inner).strip()
                    ep_name = re.sub(r'\s+', ' ', ep_name)
                    if not ep_name:
                        ep_name = "第%02d集" % int(e)
                    eps.append((int(e), ep_name, v, s, e))

            if not eps:
                continue

            seen_eids = set()
            eps_sorted = []
            for item in sorted(eps, key=lambda x: x[0]):
                if item[4] in seen_eids:
                    continue
                seen_eids.add(item[4])
                eps_sorted.append(item)

            line_name = line_map.get(sid, "线路%s" % sid)
            play_from_list.append(line_name)
            play_url_list.append("#".join(
                "%s$%s/?plays-%s-%s-%s.html" % (name, self.host, v, s, e)
                for _, name, v, s, e in eps_sorted
            ))

        # 兜底 1：无 tab-pane 结构，直接扫全页 playlist / sort-list
        if not play_url_list:
            pl_blocks = re.findall(
                r'<ul\s+[^>]*class="[^"]*(?:playlist|sort-list|myui-content__list)[^"]*"[^>]*>'
                r'([\s\S]*?)</ul>',
                html, re.I
            )
            for i, pl in enumerate(pl_blocks):
                eps = []
                for a_m in re.finditer(
                    r'<a[^>]*href="[^"]*?plays-(\d+)-(\d+)-(\d+)\.html"[^>]*>([\s\S]*?)</a>',
                    pl
                ):
                    v, s, e, inner = a_m.groups()
                    ep_name = re.sub(r'<[^>]+>', '', inner).strip()
                    ep_name = re.sub(r'\s+', ' ', ep_name)
                    if not ep_name:
                        ep_name = "第%02d集" % int(e)
                    eps.append((int(e), ep_name, v, s, e))
                if not eps:
                    continue
                seen_eids = set()
                eps_sorted = []
                for item in sorted(eps, key=lambda x: x[0]):
                    if item[4] in seen_eids:
                        continue
                    seen_eids.add(item[4])
                    eps_sorted.append(item)
                play_from_list.append("线路%d" % (i + 1))
                play_url_list.append("#".join(
                    "%s$%s/?plays-%s-%s-%s.html" % (name, self.host, v, s, e)
                    for _, name, v, s, e in eps_sorted
                ))

        # 兜底 2：扫全页所有 ?plays- 链接
        if not play_url_list:
            all_links = re.findall(
                r'<a[^>]*href="[^"]*?plays-(\d+)-(\d+)-(\d+)\.html"[^>]*>([\s\S]*?)</a>',
                html
            )
            eps = []
            for v, s, e, inner in all_links:
                ep_name = re.sub(r'<[^>]+>', '', inner).strip()
                ep_name = re.sub(r'\s+', ' ', ep_name)
                if not ep_name:
                    ep_name = "第%02d集" % int(e)
                eps.append((int(e), ep_name, v, s, e))
            if eps:
                by_sid = {}
                for e_int, name, v, s, e in eps:
                    by_sid.setdefault(s, []).append((e_int, name, v, s, e))
                for sid in sorted(by_sid.keys(), key=lambda x: int(x)):
                    group = by_sid[sid]
                    seen_eids = set()
                    eps_sorted = []
                    for item in sorted(group, key=lambda x: x[0]):
                        if item[4] in seen_eids:
                            continue
                        seen_eids.add(item[4])
                        eps_sorted.append(item)
                    line_name = line_map.get(sid, "线路%s" % sid)
                    play_from_list.append(line_name)
                    play_url_list.append("#".join(
                        "%s$%s/?plays-%s-%s-%s.html" % (name, self.host, v, s, e)
                        for _, name, v, s, e in eps_sorted
                    ))

        if not play_url_list:
            play_from_list = ["默认线路"]
            play_url_list = ["正片$%s/?plays-%s-1-1.html" % (self.host, vid)]

        return {
            "list": [{
                "vod_id": vid,
                "vod_name": title or vid,
                "vod_pic": pic,
                "type_name": "",
                "vod_year": "",
                "vod_area": "",
                "vod_remarks": remarks,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
                "vod_play_from": "$$$".join(play_from_list),
                "vod_play_url": "$$$".join(play_url_list),
            }]
        }

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        if pg > 1:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 0, "total": 0}
        url = f"{self.host}/?search.html&keyword={quote(key)}"
        html = self._get(url, referer=self.host + "/", use_cache=True, ttl=TTL_SEARCH)
        videos = self._parse_search_list(html)
        return {
            "list": videos,
            "page": 1,
            "pagecount": 1,
            "limit": len(videos) if videos else 30,
            "total": len(videos),
        }

    # ==================== 播放：多模式精修 ====================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id).strip()
        if not raw:
            return self._resp_parse("")

        # 模式 1：入参本身就是直链
        if raw.startswith("http") and self._looks_like_stream(raw):
            return self._resp_stream(raw, referer=self.host + "/")

        # 计算页面地址
        if raw.startswith("http"):
            page_url = raw
        elif raw.startswith("/"):
            page_url = self._abs_url(raw, self.host)
        else:
            page_url = f"{self.host}/?plays-{raw}.html"

        html = self._get(page_url, referer=self.host + "/",
                         use_cache=True, ttl=TTL_DETAIL)
        if not html:
            return self._resp_parse(raw)

        cands = self._extract_from_html(html, page_url)

        # 模式 2：页面直接给出直链（最优）
        for kind, u in cands:
            if kind == "stream":
                return self._resp_stream(u, referer=page_url)

        # 模式 3：站内 iframe / 播放页 —— 二次嗅探一次
        best_iframe = None
        for kind, u in cands:
            if kind == "iframe" and u.startswith(self.host):
                sub_html = self._get(u, referer=page_url,
                                     use_cache=True, ttl=TTL_DETAIL)
                if not sub_html:
                    continue
                for sk, su in self._extract_from_html(sub_html, u):
                    if sk == "stream":
                        return self._resp_stream(su, referer=u)
                    if sk == "iframe" and best_iframe is None:
                        best_iframe = (su, u)

        # 模式 4：外链 iframe 交给外壳嗅探/解析接口
        if best_iframe:
            return self._resp_parse(best_iframe[0], referer=best_iframe[1])
        for kind, u in cands:
            if kind == "iframe":
                return self._resp_parse(u, referer=page_url)

        # 模式 5：兜底原样返回，交由外壳处理
        return self._resp_parse(raw)