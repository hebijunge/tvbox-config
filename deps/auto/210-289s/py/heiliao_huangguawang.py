# -*- coding: utf-8 -*-
# TVBox Python Spider: 黄瓜网 (www.hguaw.com) —— 修复版
# ============================================================
# 修复记录（2026-11-14 真站实测）：
#   原文件实测：分类 26 个全对、首页 20 条、封面明文 WebP、分类/搜索列表
#   均正常；坏了 2 处：① 详情拿不到播放地址（见下）；② 详情封面为空。
#   ① 播放链（已按站内播放器 JS 抠出并全程实测打通）：
#      详情页 <video data-media-id="<32位hex>">（无 src、无 m3u8 明文）→
#      拼 https://www.hguaw.com/api/play/<id>/master.m3u8（与 JS mediaIdSource
#      同构：base 为空时用本站域名；data-media-prefix='m' 时 id 前加 m）→
#      302 到 https://v.shuguowei.com/api/chigua-media/<id>/output/g3/master.m3u8?auth_key=…
#      → 真 #EXTM3U（master → stream.m3u8，AES-128 加密分片，key 接口可取，
#      首个分片 200）。源里只给 /api/play/… 地址（parse:0），让播放器在播放
#      时跟 302 拿新鲜签名，不用自己拼 auth_key。playerContent 先探针验
#      #EXTM3U 才给 parse:0，验不过回 parse:1。
#   ② 详情封面：原正则要 og:image=，但站内是 og:image" content="…"
#      （以及 itemprop="image" content="…"），永远匹配不上。改取
#      itemprop/og:image 的 content（/api/asset/file/…s480.webp 明文 WebP，
#      已验）；取不到时用首个视频 poster.jpg 兜底。注意站内详情大图
#      （img.uewvky.com/api/asset/file/x/…）是 AES 加密字节（img-unlock.js
#      用 data-zg-key 解密），源不取它，只取明文封面。
#   ③ 分类翻页：原 /page/N/ 靠 301 跳到 /N/ 才通（requests 跟随跳转才没
#      露馅）；站内分页模板就是 {分类}/__PAGE__/，改成直接拼 /N/。
#      搜索翻页不动：站内搜索模板就是 /search/词/page/__PAGE__/。
#   未动：homeContent、_parse_cards、homeVideoContent、searchContent、
#   localProxy（封面明文，按魔数回图即可）。

import re
import json
import time
import urllib.parse
import urllib.request

try:
    import requests
    _HAS_REQUESTS = True
except Exception:
    _HAS_REQUESTS = False
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass


class Spider(BaseSpider):
    def init(self, extend=""):
        pass

    def __init__(self):
        super(Spider, self).__init__()
        self.site_name = "黄瓜网"
        self.site_url = "https://www.hguaw.com"
        self.entry_path = "/"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.site_url + "/",
        }
        self.session = requests.Session() if _HAS_REQUESTS else None
        if self.session:
            self.session.headers.update(self.headers)

    def _fetch(self, url, timeout=15):
        for _ in range(3):
            try:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=timeout)
                    if r.status_code == 200:
                        return r.text
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
                    for cs in ("utf-8", "gbk", "gb2312"):
                        try:
                            return raw.decode(cs)
                        except Exception:
                            continue
                    return raw.decode("utf-8", errors="ignore")
            except Exception:
                time.sleep(0.5)
        return ""

    def _abs(self, path):
        if not path:
            return ""
        path = str(path).strip()
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("//"):
            return "https:" + path
        return urllib.parse.urljoin(self.site_url + "/", path)

    @staticmethod
    def _clean(s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        for k, v in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " "), ("&quot;", "\""), ("&#039;", "'")):
            s = s.replace(k, v)
        return s.strip()

    def _format_pic(self, pic_url):
        if not pic_url:
            return ""
        pic_url = self._abs(pic_url)
        if pic_url.startswith("data:"):
            return ""
        if "@Referer=" not in pic_url:
            return "%s@Referer=%s/" % (pic_url, self.site_url)
        return pic_url

    def getName(self):
        return self.site_name

    def homeContent(self, filter):
        classes = []
        seen = set()

        html = self._fetch(self.site_url + self.entry_path)
        if html:
            for m in re.finditer(r"href=[\x22\x27]([^\x22\x27\s]*?/category/[^\x22\x27\s]+)[\x22\x27][^>]*>(.*?)</a>", html, re.I):
                href, raw_name = m.group(1).strip(), m.group(2)
                name = self._clean(raw_name)
                if not name or any(k in name for k in ("首页", "留言", "下载", "APP", "公告", "群", "往期", "关于", "合作", "常见问题", "联系", "投稿求瓜")):
                    continue
                tid = self._abs(href)
                if tid not in seen and tid.rstrip("/") != self.site_url.rstrip("/"):
                    seen.add(tid)
                    classes.append({"type_id": tid, "type_name": name})

        if not classes:
            classes = [
                {"type_id": self.site_url + "/category/recent/", "type_name": "今日鲜瓜"},
                {"type_id": self.site_url + "/category/rebang/", "type_name": "黄瓜热榜"},
                {"type_id": self.site_url + "/category/aiduanju/", "type_name": "AI短剧"},
                {"type_id": self.site_url + "/category/baoliao/", "type_name": "吃瓜爆料"},
                {"type_id": self.site_url + "/category/hot/", "type_name": "热门爆料"},
                {"type_id": self.site_url + "/category/wanghong/", "type_name": "网红吃瓜"},
                {"type_id": self.site_url + "/category/mingxing/", "type_name": "明星吃瓜"},
                {"type_id": self.site_url + "/category/campus/", "type_name": "校园话题"},
                {"type_id": self.site_url + "/category/haiwai/", "type_name": "海外吃瓜"},
                {"type_id": self.site_url + "/category/guanchang/", "type_name": "官场秘闻"},
                {"type_id": self.site_url + "/category/shehui/", "type_name": "社会奇闻"},
                {"type_id": self.site_url + "/category/yingshi/", "type_name": "影视专区"},
                {"type_id": self.site_url + "/category/chengren/", "type_name": "成人影视"},
                {"type_id": self.site_url + "/category/juqing/", "type_name": "国产剧情"},
                {"type_id": self.site_url + "/category/lunli/", "type_name": "伦理道德"},
                {"type_id": self.site_url + "/category/wanghuang/", "type_name": "网黄专区"},
                {"type_id": self.site_url + "/category/whjx/", "type_name": "网黄精选"},
                {"type_id": self.site_url + "/category/tanhua/", "type_name": "探花精选"},
                {"type_id": self.site_url + "/category/aimingxing/", "type_name": "AI明星"},
                {"type_id": self.site_url + "/category/simi/", "type_name": "私密精选"},
                {"type_id": self.site_url + "/category/tese/", "type_name": "特色专区"},
                {"type_id": self.site_url + "/category/pincha/", "type_name": "黄瓜品茶"},
                {"type_id": self.site_url + "/category/cabian/", "type_name": "擦边专区"},
                {"type_id": self.site_url + "/category/taose/", "type_name": "桃色图集"},
                {"type_id": self.site_url + "/category/dasai/", "type_name": "每日大赛"},
                {"type_id": self.site_url + "/category/tougao/", "type_name": "瓜友投稿"}
            ]
        return {"class": classes, "filters": {}}

    def _parse_cards(self, html):
        cards = []
        seen = set()

        blocks = re.findall(r"<article[^>]*>(.*?)</article>", html, re.S | re.I)
        if not blocks:
            blocks = re.findall(r"(<a[^>]*href=[\x22\x27][^\x22\x27]*?/archives/\d+/[^\x22\x27]*[\x22\x27][^>]*>.*?</a>)", html, re.S | re.I)
        if not blocks:
            blocks = [html]

        for blk in blocks:
            if "zs-list" in blk or "ad-item" in blk:
                continue

            lm = re.search(r"href=[\x22\x27]([^\x22\x27\s]*?/archives/\d+/[^\x22\x27\s]*)[\x22\x27]", blk, re.I)
            if not lm:
                continue

            href = lm.group(1)
            vid = self._abs(href)
            if vid in seen or vid.rstrip("/") == self.site_url.rstrip("/"):
                continue
            seen.add(vid)

            title = ""
            tm = re.search(r"<h2[^>]*class=[\x22\x27][^\x22\x27]*?card-title[^\x22\x27]*?[\x22\x27][^>]*>(.*?)</h2>", blk, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                tm2 = re.search(r"title=[\x22\x27]([^\x22\x27\n]+)[\x22\x27]", blk, re.I)
                if tm2:
                    title = self._clean(tm2.group(1))
            if not title:
                am = re.search(r"alt=[\x22\x27]([^\x22\x27\n]+)[\x22\x27]", blk, re.I)
                if am:
                    title = self._clean(am.group(1))
            if not title or len(title) < 2:
                continue

            pic = ""
            pm_lazy = re.search(r"(?:data-original|data-src|data-echo|data-lazy-src)=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
            if pm_lazy:
                pic = self._format_pic(pm_lazy.group(1))
            else:
                pm_src = re.search(r"src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
                if pm_src and not pm_src.group(1).startswith("data:") and "Placeholder" not in pm_src.group(1):
                    pic = self._format_pic(pm_src.group(1))

            remark = ""
            bm = re.search(r"<span[^>]*class=[\x22\x27][^\x22\x27]*?card-badge[^\x22\x27]*?[\x22\x27][^>]*>(.*?)</span>", blk, re.S | re.I)
            if bm:
                remark = self._clean(bm.group(1))
            dm = re.search(r"<time[^>]*>(.*?)</time>", blk, re.S | re.I)
            if dm:
                d_str = self._clean(dm.group(1))
                remark = ("%s · %s" % (remark, d_str)) if remark and d_str else (d_str or remark)

            cards.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remark
            })
        return cards

    def homeVideoContent(self):
        html = self._fetch(self.site_url + self.entry_path)
        return {"list": self._parse_cards(html)[:20]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = str(tid)
        if not url.startswith("http"):
            url = self._abs(url)

        if pg > 1:
            # 站内分页模板是 {分类}/__PAGE__/（实测 /page/N/ 会 301 跳到 /N/，
            # 直接拼 /N/ 不依赖跳转；搜索翻页模板不同，见 searchContent）
            url = url.rstrip("/") + "/%d/" % pg

        html = self._fetch(url)
        items = self._parse_cards(html)
        return {
            "list": items,
            "page": pg,
            "pagecount": pg + 1 if len(items) >= 10 else pg,
            "limit": len(items),
            "total": 0
        }

    def _extract_play_urls(self, html):
        """按站内播放器 JS（mediaIdSource）从 <video> 标签拼播放地址。

        JS 逻辑：id = data-media-id（32 位 hex）；prefix = data-media-prefix
        为 'm' 时是 'm' 否则空；base = data-play-base 或空；地址 =
        base + '/api/play/' + prefix + id + '/master.m3u8'。实测本站视频
        标签都没有 data-play-base（base 为空，即本站域名），也没有 prefix。
        另保留 legacy：data-hls 属性、<source> 子标签的 m3u8。
        返回 (play_urls, first_poster)：play_urls 为 ["正片$<m3u8>", ...]。
        """
        play_urls = []
        seen_url = set()
        first_poster = ""

        def _add(u):
            u = (u or "").strip().replace("\\/", "/")
            if not u or u in seen_url:
                return
            seen_url.add(u)
            idx = len(play_urls) + 1
            label = "视频%d" % idx if idx > 1 else "正片"
            play_urls.append("%s$%s" % (label, u))

        for vm in re.finditer(r"<video\b[^>]*>", html, re.S | re.I):
            tag = vm.group(0)
            pm = re.search(r'poster=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]', tag, re.I)
            if pm and not first_poster:
                first_poster = pm.group(1)
            mid = re.search(r'data-media-id=[\x22\x27]([0-9a-fA-F]{32})[\x22\x27]', tag, re.I)
            if mid:
                prefix = "m" if re.search(r'data-media-prefix=[\x22\x27]m[\x22\x27]', tag, re.I) else ""
                bm = re.search(r'data-play-base=[\x22\x27]([^\x22\x27]*)[\x22\x27]', tag, re.I)
                base = (bm.group(1).strip() if bm else "")
                if not base:
                    base = self.site_url
                elif not base.startswith("http"):
                    base = self._abs(base)
                _add("%s/api/play/%s%s/master.m3u8" % (base.rstrip("/"), prefix, mid.group(1)))
                continue
            hm = re.search(r'data-hls=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]', tag, re.I)
            if hm:
                _add(self._abs(hm.group(1)))

        # 兜底：<source> 子标签与页面里直接出现的 m3u8/mp4
        for pat in (
            r"<source[^>]+src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]",
            r"[\x22\x27](https?://[^\x22\x27\s]+\.m3u8[^\x22\x27\s]*)[\x22\x27]",
            r"[\x22\x27](https?://[^\x22\x27\s]+\.mp4[^\x22\x27\s]*)[\x22\x27]",
        ):
            for m in re.finditer(pat, html, re.I):
                _add(self._abs(m.group(1)))
        return play_urls, first_poster

    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        url = self._abs(vid)
        html = self._fetch(url)

        title = ""
        tm = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
        if tm:
            title = self._clean(tm.group(1))
        if not title:
            tm = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1).split("-")[0].split("_")[0])

        pic = ""
        # 站内封面在 <meta itemprop="image" content="…"> 与 og:image 的
        # content 属性里（原正则要 og:image=，永远匹配不上）。只取明文封面
        # /api/asset/file/…，排除 /api/asset/file/x/…（加密大图）。
        for pat in (
            r'itemprop=[\x22\x27]image[\x22\x27][^>]*?content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]',
            r'property=[\x22\x27]og:image[\x22\x27][^>]*?content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]',
        ):
            pm = re.search(pat, html, re.I)
            if pm and "/api/asset/file/" in pm.group(1) and "/api/asset/file/x/" not in pm.group(1):
                pic = self._format_pic(pm.group(1))
                break

        play_urls, first_poster = self._extract_play_urls(html)

        if not pic and first_poster:
            # 兜底：首个视频的 poster.jpg（v.shuguowei.com 明文 JPEG，已验）
            pic = self._format_pic(first_poster)

        if not play_urls:
            play_urls.append("正片$" + url)

        vod = {
            "vod_id": vid,
            "vod_name": title or "未知",
            "vod_pic": pic,
            "vod_play_from": "黄瓜在线",
            "vod_play_url": "#".join(play_urls)
        }
        return {"list": [vod]}

    def _probe_media(self, url):
        """验直链是否真实可用（parse:0 前的门禁）。
        m3u8：跟随 302 后读前 1KB，含 #EXTM3U 才算真；mp4：HEAD 200 且
        Content-Type 带 video 才算真。任何异常都算不可用。"""
        u = (url or "").lower()
        try:
            if ".m3u8" in u:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=10, stream=True)
                    try:
                        head = next(r.iter_content(1024), b"")
                    finally:
                        r.close()
                    return r.status_code == 200 and b"#EXTM3U" in head
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return resp.status == 200 and b"#EXTM3U" in resp.read(1024)
            if ".mp4" in u:
                if self.session:
                    r = self.session.head(url, headers=self.headers, timeout=10, allow_redirects=True)
                    return r.status_code == 200 and "video" in (r.headers.get("Content-Type") or "").lower()
                req = urllib.request.Request(url, headers=self.headers, method="HEAD")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return resp.status == 200 and "video" in (resp.headers.get("Content-Type") or "").lower()
        except Exception:
            return False
        return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id)
        url = raw.rsplit("$", 1)[-1] if "$" in raw else raw
        url = self._abs(url)
        if any(x in url.lower() for x in (".m3u8", ".mp4")):
            if self._probe_media(url):
                return {"parse": 0, "playUrl": "", "url": url, "header": self.headers}
            return {"parse": 1, "playUrl": "", "url": url, "header": self.headers}
        return {"parse": 1, "playUrl": "", "url": url, "header": self.headers}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        wd = urllib.parse.quote(str(key))
        url = "%s/search/%s/" % (self.site_url, wd)
        if pg > 1:
            url = "%s/search/%s/page/%d/" % (self.site_url, wd, pg)
        html = self._fetch(url)
        items = self._parse_cards(html)
        return {
            "list": items,
            "page": pg,
            "pagecount": pg + 1 if len(items) >= 10 else pg,
            "limit": len(items),
            "total": 0
        }

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except Exception:
                params = {}
        if not isinstance(params, dict):
            params = {}

        t = params.get("type", "")
        if t == "pic":
            url = urllib.parse.unquote(params.get("url", ""))
            if not url or url.startswith("http://127.0.0.1"):
                return [404, "text/plain", b""]
            content = b""
            try:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=10)
                    if r.status_code == 200:
                        content = r.content
                if not content:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        content = resp.read()
            except Exception:
                return [404, "text/plain", b""]

            if not content:
                return [404, "text/plain", b""]

            if content[:3] == b"\xff\xd8\xff":
                return [200, "image/jpeg", content]
            elif content[:8] == b"\x89PNG\r\n\x1a\n":
                return [200, "image/png", content]
            elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
                return [200, "image/webp", content]
            elif content[:3] == b"GIF":
                return [200, "image/gif", content]
            return [200, "application/octet-stream", content]

        return [200, "text/plain", b""]

    def destroy(self):
        pass