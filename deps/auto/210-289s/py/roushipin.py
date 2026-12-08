# -*- coding: utf-8 -*-
# TVBox Python Spider: 肉視頻 (rou.video)
# ============================================================

import base64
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
        self.site_name = "肉視頻"
        self.site_url = "https://rou.video"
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
                    for cs in ("utf-8", "gbk"):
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
        # 短剧收成一个分类：/series 全部短剧，不再按 tag 展开
        classes = [
            {"type_id": "/series", "type_name": "短劇"},
        ]

        # 视频库：/cat 页（探索分類）是视频库体系的标签页，128 个 /t/ 标签，
        # 与 /series?tag= 短剧标签是两个命名空间，同名也不跨体系去重；
        # 个别链接带 ?order=likeCount 后缀，取 tag 名时先去掉问号后部分再 urldecode
        classes.append({"type_id": "/v", "type_name": "全部視頻"})
        cat_html = self._fetch(self.site_url + "/cat")
        if cat_html:
            seen_t = set()
            for m in re.finditer(r"href=[\x22\x27](/t/[^\x22\x27\s]+)[\x22\x27]", cat_html, re.I):
                raw = m.group(1).split("?")[0][3:]
                tag = urllib.parse.unquote(raw).strip()
                if not tag or tag in seen_t:
                    continue
                seen_t.add(tag)
                classes.append({
                    "type_id": "/t/" + urllib.parse.quote(tag),
                    "type_name": tag,
                })

        return {"class": classes, "filters": {}}

    @staticmethod
    def _list_array(html):
        # list:$R[N]=[...] 是 TSR 内嵌数据，数组内含内联对象与 tags 子数组，
        # 旧正则 [^\]]+ 会在第一个 tags 子数组的 ] 处截断，只剩 "$R[15"，
        # 用括号深度扫描取完整数组
        m = re.search(r"list:\$R\[\d+\]=\[", html)
        if not m:
            return ""
        start = m.end()
        depth = 1
        i = start
        in_str = False
        esc = False
        while i < len(html) and depth > 0:
            c = html[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "[":
                    depth += 1
                elif c == "]":
                    depth -= 1
            i += 1
        return html[start:i - 1] if depth == 0 else ""

    def _parse_tsr_or_html(self, html):
        cards = []
        seen = set()

        # 优先从 Next/TSR 内嵌数据中抓取结构化列表
        items_str = self._list_array(html)
        if items_str:
            for m_item in re.finditer(r"\{id:[\x22\x27]([^\x22\x27]+)[\x22\x27],name:[\x22\x27]([^\x22\x27]+)[\x22\x27].*?coverImageUrl:[\x22\x27]([^\x22\x27]+)[\x22\x27].*?epLabel:[\x22\x27]([^\x22\x27]+)[\x22\x27]", items_str, re.S):
                sid, name, cover, ep_label = m_item.group(1), m_item.group(2), m_item.group(3), m_item.group(4)
                vid = self._abs("/s/" + sid)
                if vid not in seen:
                    seen.add(vid)
                    cards.append({
                        "vod_id": vid,
                        "vod_name": self._clean(name),
                        "vod_pic": self._format_pic(cover),
                        "vod_remarks": self._clean(ep_label)
                    })

        if not cards:
            blocks = re.findall(r"<a[^>]*href=[\x22\x27](/s/[^\x22\x27\s]+|/v/[^\x22\x27\s]+)[\x22\x27][^>]*>(.*?)</a>", html, re.S | re.I)
            for href, blk in blocks:
                if "/api/hop/" in href or "app-download" in href:
                    continue
                vid = self._abs(href)
                if vid in seen or vid.rstrip("/") == self.site_url.rstrip("/"):
                    continue
                seen.add(vid)

                title = ""
                tm = re.search(r"<h3[^>]*>(.*?)</h3>", blk, re.S | re.I)
                if tm:
                    title = self._clean(tm.group(1))
                if not title:
                    am = re.search(r"alt=[\x22\x27]([^\x22\x27\n]+)[\x22\x27]", blk, re.I)
                    if am and len(am.group(1).strip()) > 1:
                        title = self._clean(am.group(1))
                if not title:
                    continue

                pic = ""
                pm = re.search(r"<img[^>]+src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27][^>]*class=[\x22\x27][^\x22\x27]*object-cover[^\x22\x27]*[\x22\x27]", blk, re.I)
                if pm:
                    pic = self._format_pic(pm.group(1))
                if not pic:
                    pms = re.findall(r"src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
                    for u in pms:
                        if not u.startswith("data:") and "android-chrome" not in u and ".gif" not in u:
                            pic = self._format_pic(u)
                            break

                remark = ""
                rm = re.search(r"class=[\x22\x27][^\x22\x27]*?text-white[^\x22\x27]*?[\x22\x27][^>]*>([^<]+)<", blk, re.I)
                if rm:
                    remark = self._clean(rm.group(1))

                cards.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark
                })

        return cards

    def homeVideoContent(self):
        html = self._fetch(self.site_url + "/series")
        items = self._parse_tsr_or_html(html)
        return {"list": items[:20]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1

        path = str(tid)
        sep = "&" if "?" in path else "?"
        url = "%s%s%spage=%d" % (self.site_url, path, sep, pg)
        html = self._fetch(url)
        items = self._parse_tsr_or_html(html)

        return {
            "list": items,
            "page": pg,
            "pagecount": pg + 1 if len(items) >= 15 else pg,
            "limit": len(items),
            "total": 0
        }

    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        url = self._abs(vid)
        html = self._fetch(url)

        title = "未知"
        tm = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
        if tm:
            title = self._clean(tm.group(1))
        if title == "未知":
            tm = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1).split("-")[0].strip())

        pic = ""
        # og:image 是完整封面地址 https://v.rn252.xyz/m/<token>/rs:fit:.../wm:1/<b64>.jpg，
        # 旧正则要求 URL 里含 /cover|series|hls/ 字面路径，实际没有，永远匹配不到
        pm = re.search(r"<meta[^>]+property=[\x22\x27]og:image[\x22\x27][^>]+content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", html, re.I)
        if not pm:
            pm = re.search(r"<meta[^>]+content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27][^>]+property=[\x22\x27]og:image[\x22\x27]", html, re.I)
        if pm:
            pic = self._format_pic(pm.group(1))
        if not pic:
            pm = re.search(r"coverImageUrl:[\x22\x27]([^\x22\x27]+)[\x22\x27]", html, re.I)
            if pm:
                pic = self._format_pic(pm.group(1))

        episodes = []
        seen_ep = set()

        if "/v/" in vid:
            # 单视频页（搜索结果就是 /v/ 链接）：页内只有相关推荐，没有选集，
            # 旧写法会把相关视频标题里的数字当成“第N集”，出垃圾选集
            episodes.append("正片$%s" % url)
        else:
            for m in re.finditer(r"href=[\x22\x27](/v/[^\x22\x27\s]+)[\x22\x27][^>]*>(.*?)</a>", html, re.S | re.I):
                ep_href = m.group(1).strip()
                ep_text = self._clean(m.group(2))
                if not ep_text or "app-download" in ep_href:
                    continue
                num_match = re.search(r"第\s*(\d+)\s*集|(\d+)", ep_text)
                label = ("第%s集" % (num_match.group(1) or num_match.group(2))) if num_match else ep_text[:12]
                if ep_href not in seen_ep:
                    seen_ep.add(ep_href)
                    episodes.append("%s$%s" % (label, self._abs(ep_href)))

            if not episodes:
                m_vids = re.findall(r"[\x22\x27]videoId[\x22\x27]\s*:\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]", html, re.I)
                for idx, ep_id in enumerate(m_vids, 1):
                    ep_url = self._abs("/v/" + ep_id)
                    if ep_url not in seen_ep:
                        seen_ep.add(ep_url)
                        episodes.append("第%d集$%s" % (idx, ep_url))

            if not episodes:
                episodes.append("正片$%s" % url)

        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_play_from": "肉視頻在線",
            "vod_play_url": "#".join(episodes)
        }
        return {"list": [vod]}

    def _decode_ev(self, html):
        # /v/ 页 loader 数据里有 ev:$R[N]={d:"<base64>",k:<数字>}，
        # 站内 JS: xk(d,k) = JSON.parse(atob(d) 逐字节减 k)，
        # 解出 {"videoUrl":"/api/hls/<id>","thumbVTTUrl":"..."}，即站内播放器 Shaka 加载的地址
        m = re.search(r"ev:\$R\[\d+\]=\{d:[\x22\x27]([A-Za-z0-9+/=]+)[\x22\x27],k:(\d+)\}", html)
        if not m:
            m = re.search(r"\bd:[\x22\x27]([A-Za-z0-9+/=]{40,})[\x22\x27],k:(\d+)", html)
        if not m:
            return ""
        try:
            raw = base64.b64decode(m.group(1))
            dec = bytes((b - int(m.group(2))) % 256 for b in raw)
            data = json.loads(dec.decode("utf-8"))
            return data.get("videoUrl", "") or ""
        except Exception:
            return ""

    def _probe_media(self, url):
        # 直链门禁：跟随 302 后看内容是不是真 m3u8（#EXTM3U 开头）；
        # /api/hls/<id> 302 到的签名 CDN 地址在本机实测回的是单视频模糊 PNG，
        # 不是 m3u8，门禁不通过就回 parse:1 走网页播放，不造假直链
        try:
            if self.session:
                r = self.session.get(url, headers=self.headers, timeout=10)
                if r.status_code == 200:
                    return r.text[:16].lstrip().startswith("#EXTM3U")
                return False
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.read(16).decode("utf-8", errors="ignore").lstrip().startswith("#EXTM3U")
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id)
        url = raw.rsplit("$", 1)[-1] if "$" in raw else raw
        url = self._abs(url)

        if any(x in url.lower() for x in (".m3u8", ".mp4")):
            return {"parse": 0, "playUrl": "", "url": url, "header": self.headers}

        html = self._fetch(url)

        # 首选：站内播放器走的 /api/hls/<id>，门禁通过才当直链给
        video_url = self._decode_ev(html)
        if video_url:
            play = self._abs(video_url)
            if self._probe_media(play):
                return {"parse": 0, "playUrl": "", "url": play, "header": self.headers}

        play = ""
        for pat in (
            r"<source[^>]+src=[\x22\x27]([^\x22\x27\s]+\.m3u8[^\x22\x27\s]*)[\x22\x27]",
            r"<video[^>]+src=[\x22\x27]([^\x22\x27\s]+\.m3u8[^\x22\x27\s]*)[\x22\x27]",
            r"[\x22\x27](https?://[^\x22\x27\s]+\.m3u8[^\x22\x27\s]*)[\x22\x27]",
            r"<source[^>]+src=[\x22\x27]([^\x22\x27\s]+\.mp4[^\x22\x27\s]*)[\x22\x27]",
            r"[\x22\x27](https?://[^\x22\x27\s]+\.mp4[^\x22\x27\s]*)[\x22\x27]"
        ):
            m = re.search(pat, html, re.I)
            if m:
                play = self._abs(m.group(1).replace("\\/", "/"))
                break

        if play:
            return {"parse": 0, "playUrl": "", "url": play, "header": self.headers}

        return {"parse": 1, "playUrl": "", "url": url, "header": self.headers}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1

        wd = urllib.parse.quote(str(key))
        url = "%s/search?q=%s&page=%d" % (self.site_url, wd, pg)
        html = self._fetch(url)
        items = self._parse_tsr_or_html(html)

        return {
            "list": items,
            "page": pg,
            "pagecount": pg + 1 if len(items) >= 15 else pg,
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