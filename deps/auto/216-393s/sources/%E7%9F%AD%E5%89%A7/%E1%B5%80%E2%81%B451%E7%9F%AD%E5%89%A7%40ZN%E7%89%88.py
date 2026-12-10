# -*- coding: utf-8 -*-
# 51短剧 TVBox T4 Spider
# 站点: https://blue.xdrgcewe.cc (Nuxt SPA, __NUXT_DATA__ 解析)
# 播放: /play/{video_id}/{ep}/ 页内 m3u8?auth_key=... 直链 parse=0
# 封面: 站点自带 /_img/{base64url}.png 代理(同域 image/* MIME, 免 Referer)
# 分类: 4 大类 + 全部标签(70)文件夹化

import re
import json

try:
    import base64
except Exception:
    base64 = None

# ---- urllib py2/py3 双回退 ----
try:
    from urllib.parse import quote as _quote
    from urllib.request import Request as _Request, urlopen as _urlopen, \
        build_opener as _build_opener, HTTPCookieProcessor as _HTTPCookieProcessor, \
        HTTPSHandler as _HTTPSHandler
    try:
        from http.cookiejar import CookieJar as _CookieJar
    except Exception:
        from cookielib import CookieJar as _CookieJar
except ImportError:
    from urllib import quote as _quote
    from urllib2 import Request as _Request, urlopen as _urlopen, \
        build_opener as _build_opener, HTTPCookieProcessor as _HTTPCookieProcessor, \
        HTTPSHandler as _HTTPSHandler
    try:
        from cookielib import CookieJar as _CookieJar
    except Exception:
        _CookieJar = None

# ---- BaseSpider 四级兜底 ----
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from base.spider import BaseSpider
    except Exception:
        try:
            import base.spider as _bs
            BaseSpider = getattr(_bs, "BaseSpider", getattr(_bs, "Spider", object))
        except Exception:
            BaseSpider = object

try:
    unicode
except NameError:
    unicode = str  # noqa

HOST = "https://blue.xdrgcewe.cc"
UA = ("Mozilla/5.0 (Linux; Android 13; Mobile) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0.0.0 Mobile Safari/537.36")
TIMEOUT = 12
_BIG = {"type": "rect", "ratio": 1.33}
_ANTI = "视频里的广告都是骗子不要相信！\n\n"

# 70 个站内标签 (slug, 显示名)
TAGS = [
    ('%E4%B8%89%E8%A7%92%E5%B7%9E', '三角州'),
    ('%E4%B9%B1%E4%BC%A6', '乱伦'),
    ('%E4%BA%A4%E6%98%93', '交易'),
    ('%E4%BA%BA%E5%A6%BB', '人妻'),
    ('%E4%BC%A6%E7%90%86', '伦理'),
    ('%E5%81%B7%E6%83%85', '偷情'),
    ('%E5%85%A8%E8%A3%B8', '全裸'),
    ('%E5%87%BA%E8%BD%A8', '出轨'),
    ('%E5%8E%9F%E5%88%9B', '原创'),
    ('%E5%8F%8D%E5%B7%AE', '反差'),
    ('%E5%90%8C%E6%80%A7', '同性'),
    ('%E5%90%8E%E5%AE%AB', '后宫'),
    ('%E5%A4%96%E5%8D%96%E5%91%98', '外卖员'),
    ('%E5%A5%B3%E4%B8%8A%E5%8F%B8', '女上司'),
    ('%E5%A5%B3%E5%90%8C', '女同'),
    ('%E5%A5%B3%E6%80%A7%E7%BE%A4%E5%83%8F', '女性群像'),
    ('%E5%AB%8C%E7%96%91', '嫌疑'),
    ('%E5%B0%91%E5%A6%87', '少妇'),
    ('%E5%BE%81%E6%9C%8D', '征服'),
    ('%E6%88%90%E4%BA%BA', '成人'),
    ('%E6%88%90%E4%BA%BA%E5%90%91%E6%B7%98%E6%B1%B0%E8%B5%9B', '成人向淘汰赛'),
    ('%E6%88%90%E4%BA%BA%E7%9F%AD%E5%89%A7', '成人短剧'),
    ('%E6%88%BF%E4%B8%9C', '房东'),
    ('%E6%95%99%E7%BB%83%E5%AD%A6%E5%91%98%E6%89%93%E7%82%AE', '教练学员打炮'),
    ('%E6%98%8E%E6%98%9F', '明星'),
    ('%E6%9A%A7%E6%98%A7', '暧昧'),
    ('%E6%9D%83%E8%B0%8B', '权谋'),
    ('%E6%A0%A1%E5%9B%AD', '校园'),
    ('%E6%A0%BC%E6%96%97%E6%82%91%E7%96%91', '格斗悬疑'),
    ('%E6%AF%8D%E5%AD%90', '母子'),
    ('%E6%B7%AB%E5%A6%BB', '淫妻'),
    ('%E6%B8%B8%E6%88%8F', '游戏'),
    ('%E6%BD%9C%E8%A7%84%E5%88%99', '潜规则'),
    ('%E7%81%B5%E5%BC%82', '灵异'),
    ('%E7%86%9F%E5%A5%B3', '熟女'),
    ('%E7%8A%AF%E7%BD%AA', '犯罪'),
    ('%E7%8E%84%E5%B9%BB', '玄幻'),
    ('%E7%94%9C%E5%AE%A0', '甜宠'),
    ('%E7%99%BD%E9%AA%A8%E7%B2%BE', '白骨精'),
    ('%E7%9F%AD%E5%89%A7', '短剧'),
    ('%E7%A6%81%E5%BF%8C', '禁忌'),
    ('%E7%A9%BA%E5%A7%90', '空姐'),
    ('%E7%A9%BF%E8%B6%8A', '穿越'),
    ('%E7%B3%BB%E7%BB%9F', '系统'),
    ('%E7%BB%A7%E6%AF%8D', '继母'),
    ('%E7%BB%BF%E5%B8%BD', '绿帽'),
    ('%E7%BD%91%E7%BA%A2', '网红'),
    ('%E8%81%8C%E5%9C%BA', '职场'),
    ('%E8%8B%B1%E5%8F%94', '英叔'),
    ('%E8%8C%83%E4%BC%9F', '范伟'),
    ('%E8%A5%BF%E6%B8%B8', '西游'),
    ('%E8%AF%BB%E5%BF%83%E6%9C%AF', '读心术'),
    ('%E8%B0%83%E6%95%99', '调教'),
    ('%E8%B5%98%E5%A9%BF', '赘婿'),
    ('%E9%80%86%E8%A2%AD', '逆袭'),
    ('%E9%82%BB%E9%87%8C', '邻里'),
    ('%E9%83%BD%E5%B8%82', '都市'),
    ('%E9%99%88%E9%83%BD%E7%81%B5', '陈都灵'),
    ('%E9%9A%94%E5%A2%99%E6%9C%89%E9%80%BC', '隔墙有逼'),
    ('%E9%9D%A0%E5%A6%88%E4%B8%8A%E4%BD%8D', '靠妈上位'),
    ('%E9%9E%A0%E5%A9%A7%E7%A5%8E', '鞠婧祎'),
    ('51%E5%8E%9F%E5%88%9B', '51原创'),
    ('AI', 'AI'),
    ('AI%E6%8D%A2%E8%84%B8', 'AI换脸'),
    ('AI%E6%BC%AB%E5%89%A7', 'AI漫剧'),
    ('AI%E7%9F%AD%E5%89%A7', 'AI短剧'),
    ('AI%E9%AD%94%E6%94%B9', 'AI魔改'),
    ('AI%E9%AD%94%E6%94%B9%E7%9F%AD%E5%89%A7', 'AI魔改短剧'),
    ('SM', 'SM'),
    ('av%E5%A5%B3%E4%BC%98', 'av女优'),
]

# -------------------- 工具 --------------------
def _s(v):
    if v is None:
        return ""
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8", "ignore")
        except Exception:
            return ""
    try:
        return unicode(v)
    except Exception:
        return str(v)


def _q(v):
    s = _s(v)
    try:
        return _quote(s.encode("utf-8") if isinstance(s, unicode) else s, safe="")
    except Exception:
        try:
            return _quote(s, safe="")
        except Exception:
            return s


class Spider(BaseSpider):
    host = HOST

    def getName(self):
        return "51短剧"

    def init(self, extend=""):
        self.host = HOST
        ext = _s(extend).strip()
        if ext.startswith("http"):
            self.host = ext.rstrip("/")
        elif ext.startswith("{"):
            try:
                cfg = json.loads(ext)
                if cfg.get("host"):
                    self.host = _s(cfg.get("host")).rstrip("/")
            except Exception:
                pass
        self.headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self._cj = _CookieJar() if _CookieJar else None
        # 注意: 自定义 SSLContext(create_default_context)在该站点会握手超时,
        # 实测默认 urlopen 直连正常, 故不做任何 SSL 定制

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(?:m3u8|m3u|mp4|flv|ts)(?:$|[?#])", _s(url), re.I))

    def manualVideoCheck(self):
        return 0

    def action(self, action):
        return None

    def destroy(self):
        return None

    def localProxy(self, param):
        return [404, "text/plain", ""]

    # -------------------- 六接口 --------------------
    def homeContent(self, filter=False):
        classes = [
            {"type_id": "home", "type_name": "首页推荐"},
            {"type_id": "rank", "type_name": "排行榜"},
            {"type_id": "theater", "type_name": "剧场"},
            {"type_id": "new", "type_name": "最新"},
            {"type_id": "folder@tags", "type_name": "全部标签"},
        ]
        vods = []
        try:
            html = self._get("/")
            vods = self._merge_list(html)[:30]
        except Exception:
            pass
        return {"class": classes, "filters": {}, "list": vods}

    def homeVideoContent(self):
        try:
            html = self._get("/")
            return {"list": self._merge_list(html)[:30]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg="1", filter=False, extend=None):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = _s(tid)
        # 文件夹路由
        if tid == "folder@tags":
            vods = []
            for slug, name in TAGS:
                vods.append({
                    "vod_id": "tag@" + slug,
                    "vod_name": name,
                    "vod_pic": "",
                    "vod_remarks": "",
                    "vod_tag": "folder",
                })
            return {"list": vods, "page": 1, "pagecount": 1, "limit": len(vods), "total": len(vods)}
        if tid.startswith("tag@"):
            slug = tid[4:]
            path = "/tag/%s/" % slug
            if page > 1:
                path = "/tag/%s/page/%d" % (slug, page)
            html = self._get(path)
            vods = self._merge_list(html)
            pagecount = page + 1 if vods else page
            return {"list": vods, "page": page, "pagecount": pagecount,
                    "limit": len(vods) or 24, "total": pagecount * 24}
        if tid == "home":
            path = "/"
        elif tid in ("rank", "new"):
            path = "/rank/"
        elif tid == "theater":
            path = "/new-theater-category/"
        else:
            path = "/"
        html = self._get(path)
        vods = self._merge_list(html)
        pagecount = page + 1 if vods and page == 1 else page
        return {"list": vods, "page": page, "pagecount": pagecount,
                "limit": len(vods) or 24, "total": pagecount * 24}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        raw = _s(ids[0]).strip()
        m = re.search(r"/play/(\d+)/", raw)
        vid = m.group(1) if m else ""
        if not vid:
            m2 = re.search(r"(\d+)", raw)
            vid = m2.group(1) if m2 else raw
        html = self._get("/play/%s/1/" % vid)
        if not html:
            return {"list": []}
        meta = self._parse_detail_meta(html, vid)
        ep_count = meta["episodes"]
        if ep_count <= 1:
            nums = [int(x) for x in re.findall(r"/play/%s/(\d+)/" % re.escape(vid), html)]
            if nums:
                ep_count = max(max(nums), ep_count)
            em = re.search(r'"episodes"\s*:\s*(\d+)', html)
            if em:
                try:
                    ep_count = max(ep_count, int(em.group(1)))
                except Exception:
                    pass
        if ep_count < 1:
            ep_count = 1
        episodes = []
        for i in range(1, ep_count + 1):
            episodes.append("第%d集$%s/%d" % (i, vid, i))
        vod = {
            "vod_id": vid,
            "vod_name": meta["vod_name"],
            "vod_pic": meta["vod_pic"],
            "vod_actor": "",
            "vod_director": "",
            "vod_content": _ANTI + meta["vod_content"],
            "vod_play_from": "51短剧",
            "vod_play_url": "#".join(episodes),
            "vod_remarks": "全%d集" % ep_count,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        kw = _q((_s(key)).strip())
        html = self._get("/search?wd=%s" % kw)
        vods = self._merge_list(html)
        return {"list": vods, "page": 1, "pagecount": 1,
                "limit": len(vods) or 24, "total": len(vods)}

    def playerContent(self, flag, id, vipFlags=None):
        val = _s(id).strip()
        if "$" in val:
            val = val.split("$")[-1].strip()
        if self.isVideoFormat(val) and val.startswith("http"):
            return {"parse": 0, "url": val, "header": self._play_headers()}
        vid, ep = "", "1"
        m = re.search(r"(?:/play/)?(\d+)/(\d+)", val)
        if m:
            vid, ep = m.group(1), m.group(2)
        else:
            m2 = re.search(r"(\d+)", val)
            if m2:
                vid = m2.group(1)
        if not vid:
            return {"parse": 0, "url": "", "msg": "invalid id"}
        page = "/play/%s/%s/" % (vid, ep)
        html = self._get(page)
        m3u8 = self._extract_m3u8(html)
        if m3u8:
            return {"parse": 0, "url": m3u8, "header": self._play_headers()}
        return {"parse": 0, "url": "", "msg": "no stream"}

    # -------------------- helpers --------------------
    def _play_headers(self):
        return {
            "User-Agent": UA,
            "Referer": self.host + "/",
        }

    def _get(self, path_or_url, timeout=TIMEOUT):
        if path_or_url.startswith("http"):
            url = path_or_url
        else:
            url = self.host.rstrip("/") + (
                path_or_url if path_or_url.startswith("/") else "/" + path_or_url)
        # T4 壳自带 fetch 优先
        try:
            if hasattr(self, "fetch"):
                rsp = self.fetch(url, headers=self.headers)
                if rsp is not None:
                    if isinstance(rsp, str) and len(rsp) > 100:
                        return rsp
                    if hasattr(rsp, "text") and rsp.text and len(rsp.text) > 100:
                        return rsp.text
                    if hasattr(rsp, "content"):
                        return _s(rsp.content)
        except Exception:
            pass
        return self._raw_get(url, timeout=timeout)

    def _raw_get(self, url, timeout=TIMEOUT):
        try:
            if self._cj is not None:
                opener = _build_opener(_HTTPCookieProcessor(self._cj))
                req = _Request(url, headers=self.headers)
                resp = opener.open(req, timeout=timeout)
            else:
                req = _Request(url, headers=self.headers)
                resp = _urlopen(req, timeout=timeout)
            try:
                data = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            return _s(data)
        except Exception:
            return ""

    def _full_url(self, u):
        if not u:
            return ""
        u = _s(u).strip().replace("\\u002F", "/").replace("\\/", "/")
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http"):
            return u
        return self.host.rstrip("/") + (u if u.startswith("/") else "/" + u)

    def _img_proxy(self, real_url):
        """封面输出站点自带 /_img/{base64url}.png 代理(同域 image/* MIME, 免 Referer)"""
        if not real_url or base64 is None:
            return ""
        u = _s(real_url).strip().replace("\\u002F", "/").replace("\\/", "/")
        if u.startswith("/_img/"):
            return self._full_url(u)
        if not u.startswith("http"):
            return ""
        b64 = base64.urlsafe_b64encode(u.encode("utf-8")).decode("ascii").rstrip("=")
        return self.host.rstrip("/") + "/_img/" + b64 + ".png"

    def _decode_img_path(self, src):
        if not src:
            return ""
        src = _s(src).strip()
        if src.startswith("/_img/"):
            return self._full_url(src)
        if src.startswith("http"):
            return self._img_proxy(src)
        return self._full_url(src)

    def _card(self, vid, title, pic, remark=""):
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remark,
            "style": dict(_BIG),
        }

    def _parse_cards(self, html):
        items = []
        if not html:
            return items
        seen = set()
        for m in re.finditer(
                r'href="(/play/(\d+)/(\d+)/)"[^>]*>[\s\S]{0,1200}?alt="([^"]*)"', html):
            vid = m.group(2)
            title = m.group(4).strip()
            if vid in seen or not title or title == "广告":
                continue
            block = m.group(0)
            pic = ""
            pm = re.search(r'(?:data-src|src)="(https?://[^"]+|/_img/[^"]+)"', block)
            if pm:
                pic = self._decode_img_path(pm.group(1))
            remark = ""
            rm = re.search(r"(\d+(?:\.\d+)?[Ww万]?播放|全\d+集|共\d+集|\d+集)", block)
            if rm:
                remark = rm.group(1)
            seen.add(vid)
            items.append(self._card(vid, title, pic, remark))
        return items

    def _nuxt_resolve(self, arr, v, depth=0):
        if depth > 10:
            return v
        if isinstance(v, int) and 0 <= v < len(arr):
            nv = arr[v]
            if isinstance(nv, list) and len(nv) == 1 and isinstance(nv[0], int):
                return self._nuxt_resolve(arr, nv[0], depth + 1)
            return nv
        if isinstance(v, list):
            return [self._nuxt_resolve(arr, x, depth + 1) for x in v]
        return v

    def _parse_nuxt_payload(self, html):
        items = []
        if not html:
            return items
        m = re.search(r'id="__NUXT_DATA__">([\s\S]*?)</script>', html)
        if not m:
            return items
        try:
            arr = json.loads(m.group(1))
        except Exception:
            return items
        if not isinstance(arr, list):
            return items
        rows = []

        def walk(x):
            if isinstance(x, dict):
                if "video_id" in x and "title" in x and "cover" in x:
                    rows.append(x)
                for val in x.values():
                    walk(val)
            elif isinstance(x, list):
                for it in x:
                    walk(it)

        walk(arr)
        seen = set()
        for r in rows:
            vid = self._nuxt_resolve(arr, r.get("video_id"))
            title = self._nuxt_resolve(arr, r.get("title"))
            cover = self._nuxt_resolve(arr, r.get("cover"))
            key = _s(vid) if vid is not None else ""
            if not key or key in seen:
                continue
            if not isinstance(cover, str) or not cover.startswith("http"):
                continue
            if "social-default" in cover:
                continue
            seen.add(key)
            t = _s(title).strip() or ("短剧" + key)
            items.append(self._card(key, t, self._img_proxy(cover)))
        return items

    def _merge_list(self, html):
        payload = self._parse_nuxt_payload(html)
        if payload:
            return payload
        return self._parse_cards(html)

    def _clean_content(self, text):
        t = _s(text).strip()
        if not t:
            return ""
        # 去站外推广前缀
        lines = [ln.strip() for ln in t.splitlines()]
        kept = []
        for ln in lines:
            if not ln:
                continue
            low = ln.lower()
            if "xdrgcewe" in low or "51短剧官网" in ln or low.startswith("http"):
                continue
            if "关注" in ln and ("公众号" in ln or "微信" in ln or "TG" in ln or "群" in ln):
                continue
            kept.append(ln)
        return "\n".join(kept)

    def _parse_detail_meta(self, html, vid):
        info = {"vod_name": "", "vod_content": "", "vod_pic": "", "episodes": 1}
        if not html:
            info["vod_name"] = "短剧%s" % vid
            return info
        for m in re.finditer(
                r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>',
                html, re.I):
            try:
                data = json.loads(m.group(1))
            except Exception:
                continue
            if isinstance(data, dict) and data.get("@type") == "VideoObject":
                name = _s(data.get("name") or "")
                name = re.sub(r"第\d+集\s*$", "", name).strip()
                if name:
                    info["vod_name"] = name
                desc = self._clean_content(data.get("description"))
                if desc:
                    info["vod_content"] = desc
                thumb = _s(data.get("thumbnailUrl") or "")
                if thumb and "social-default" not in thumb:
                    info["vod_pic"] = self._img_proxy(thumb)
                try:
                    info["episodes"] = int(data.get("numEpisodes") or 1)
                except Exception:
                    pass
        if not info["vod_name"]:
            tm = re.search(r"<title>([^<]+)</title>", html, re.I)
            if tm:
                t = tm.group(1).split("-")[0].strip()
                t = re.sub(r"第\d+集\s*$", "", t).strip()
                if t:
                    info["vod_name"] = t
        if not info["vod_pic"]:
            pm = re.search(r'(/_img/[A-Za-z0-9_\-]+\.(?:png|jpg|jpeg|webp))', html, re.I)
            if pm:
                info["vod_pic"] = self._full_url(pm.group(1))
            else:
                pm2 = re.search(r'(https://pic\.[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)',
                                html, re.I)
                if pm2 and "social-default" not in pm2.group(1):
                    info["vod_pic"] = self._img_proxy(pm2.group(1))
        if not info["vod_name"]:
            info["vod_name"] = "短剧%s" % vid
        if not info["vod_content"]:
            info["vod_content"] = info["vod_name"]
        if info["episodes"] < 1:
            info["episodes"] = 1
        return info

    def _extract_m3u8(self, html):
        if not html:
            return ""
        ms = re.findall(r'(https?://[^"\'\s<>]+\.m3u8[^"\'\s<>]*)', html)
        for u in ms:
            if "auth_key=" in u or "hls." in u:
                return u.replace("&amp;", "&")
        if ms:
            return ms[0].replace("&amp;", "&")
        return ""
