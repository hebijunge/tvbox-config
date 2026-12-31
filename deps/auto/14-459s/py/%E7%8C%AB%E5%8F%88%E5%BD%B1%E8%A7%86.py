# 猫又影视 FongMi 爬虫 v1.1.0（Rocky，2026-12-02）
import base64
import gzip
import json
import re
import urllib.parse
import zlib
from urllib.parse import urlsplit

from base.spider import Spider as BaseSpider

TIMEOUT_MS = 8000


class Spider(BaseSpider):
    DEFAULT_HOST = "https://www.imaoyou.net"
    UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ASPECT = 0.67
    PAGE_SIZE = 48
    PARSE_FLAGS = ["NSHD", "NSYS", "bilibili", "qq", "youku", "qiyi", "mgtv", "rrmj"]
    AREAS = ["中国大陆", "中国香港", "中国台湾", "美国", "韩国", "日本", "泰国", "印度", "英国", "法国", "德国", "意大利", "西班牙", "俄罗斯", "加拿大", "澳大利亚", "新加坡", "马来西亚", "其他"]
    LANGS = ["国语", "粤语", "英语", "韩语", "日语", "泰语", "法语", "德语", "俄语", "印度语", "其它"]
    LETTERS = [chr(c) for c in range(65, 91)]
    BY = [("time", "最新"), ("hits", "人气"), ("douban_score", "豆瓣评分")]
    CATS = [
        ("1", "电影", 2026, 1990, [
            ("6", "动作片"), ("7", "喜剧片"), ("8", "科幻片"), ("9", "爱情片"),
            ("10", "恐怖片"), ("11", "剧情片"), ("12", "战争片"), ("20", "动画片"),
            ("21", "犯罪片"), ("22", "奇幻片"), ("23", "悬疑片"), ("24", "纪录片"),
            ("44", "经典片"), ("25", "邵氏电影"),
        ]),
        ("2", "电视剧", 2026, 1990, [
            ("13", "国产剧"), ("14", "韩剧"), ("15", "美剧"), ("16", "日剧"),
            ("26", "港剧"), ("27", "台剧"), ("28", "泰剧"), ("29", "海外剧"),
        ]),
        ("3", "综艺", 2026, 2010, [
            ("30", "大陆综艺"), ("31", "日韩综艺"), ("32", "港台综艺"), ("33", "欧美综艺"),
        ]),
        ("4", "动漫", 2026, 2000, [
            ("34", "国产动漫"), ("35", "日韩动漫"), ("36", "欧美动漫"),
            ("37", "港台动漫"), ("38", "海外动漫"),
        ]),
        ("5", "短剧", 2026, 2023, [
            ("17", "年代穿越"), ("18", "现代都市"), ("39", "古装仙侠"), ("40", "女频恋爱"),
            ("41", "反转爽剧"), ("42", "脑洞悬疑"), ("43", "擦边短剧"),
        ]),
    ]
    INFO_KEYS = ["分类", "类型", "地区", "年份", "语言", "更新", "主演", "导演", "编剧", "简介", "备注", "又名", "上映"]
    THUMB_RE = re.compile(r'<a([^>]*)class="[^"]*myui-vodlist__thumb[^"]*"([^>]*)>([\s\S]*?)</a>', re.I)
    EP_RE = re.compile(r'<a[^>]*href="/tv/(\d+)-(\d+)-(\d+)\.html"[^>]*>([\s\S]*?)</a>', re.I)
    COUNT_RE = re.compile(r"共\s*\d+\s*(?:集|首|部|个|条|话|片段)|解析汇聚")
    VIDEO_SUFFIXES = (".m3u8", ".mp4", ".flv", ".ts", ".mkv", ".avi", ".mpd")

    def init(self, extend=""):
        self.siteUrl = self.DEFAULT_HOST
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "").strip()
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("http"):
                host = text
            else:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        host = str(parsed.get("host") or "").strip()
                except Exception:
                    host = ""
        if host.startswith("http"):
            self.siteUrl = host.rstrip("/")
        self.meta_cache = {}
        return None

    def _fetch_raw(self, path, referer=None):
        url = path if str(path).startswith("http") else self.siteUrl + "/" + str(path).lstrip("/")
        headers = {
            "User-Agent": self.UA,
            "Referer": referer or (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }
        try:
            resp = self.net.req(url, {"headers": headers, "timeout": TIMEOUT_MS, "buffer": 3})
        except Exception:
            return 0, ""
        if not isinstance(resp, dict) or resp.get("error"):
            return 0, ""
        code = resp.get("code") or 0
        raw = resp.get("content") or b""
        if isinstance(raw, str):
            return code, raw
        resp_headers = resp.get("headers") or {}
        enc = ""
        if isinstance(resp_headers, dict):
            enc = resp_headers.get("Content-Encoding") or resp_headers.get("content-encoding") or ""
        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                return code, ""
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    return code, ""
        return code, raw.decode("utf-8", "replace")

    def _fetch(self, path, referer=None):
        code, text = self._fetch_raw(path, referer)
        if not 200 <= code < 300:
            return ""
        return text

    def _strip(self, s):
        if not s:
            return ""
        t = re.sub(r"<[^>]+>", "", str(s)).replace("&nbsp;", " ").replace("&amp;", "&")
        return re.sub(r"\s+", " ", t).strip()

    def _abs(self, href):
        if not href:
            return ""
        u = str(href).replace("&amp;", "&").strip()
        if u.startswith("http://") or u.startswith("https://"):
            return u
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.siteUrl + u
        return self.siteUrl + "/" + u

    def _attr(self, tag, name):
        m = re.search(name + r'\s*=\s*"([^"]*)"', tag, re.I)
        if not m:
            m = re.search(name + r"\s*=\s*'([^']*)'", tag, re.I)
        return m.group(1) if m else ""

    def _pic_from_anchor(self, open_tag, inner):
        cands = []
        for attr in ("data-original", "data-src"):
            v = self._attr(open_tag, attr)
            if v:
                cands.append(v)
        bm = re.search(r"background-image\s*:\s*url\(\s*['\"]?([^'\")]+)", open_tag, re.I)
        if bm:
            cands.append(bm.group(1))
        im_searches = (
            r'<img[^>]*data-original="([^"]*)"',
            r'<img[^>]*data-src="([^"]*)"',
            r'<img[^>]*src="([^"]*)"',
        )
        for pat in im_searches:
            im = re.search(pat, inner, re.I)
            if im:
                cands.append(im.group(1))
        for c in cands:
            c = (c or "").strip()
            if c and "load.gif" not in c and "loading" not in c and "blank" not in c:
                return self._abs(c)
        return ""

    def _parse_cards(self, html_text):
        items = []
        seen = set()
        for m in self.THUMB_RE.finditer(html_text or ""):
            open_tag = m.group(1) + m.group(2)
            inner = m.group(3)
            hm = re.search(r'href="/maoyou/(\d+)', open_tag)
            if not hm:
                continue
            cid = hm.group(1)
            if cid in seen:
                continue
            seen.add(cid)
            title = self._strip(self._attr(open_tag, "title"))
            if not title:
                h4 = re.search(r"<h4[^>]*>[\s\S]*?<a[^>]*>([^<]+)</a>", inner, re.I)
                if h4:
                    title = self._strip(h4.group(1))
            if not title:
                continue
            pic = self._pic_from_anchor(open_tag, inner)
            remarks = ""
            rm = re.search(r'<span[^>]*class="pic-text[^"]*"[^>]*>([^<]*)</span>', inner, re.I)
            if not rm:
                rm = re.search(r'<span[^>]*class="pic-tag[^"]*"[^>]*>([^<]*)</span>', inner, re.I)
            if rm:
                remarks = self._strip(rm.group(1))
            items.append({
                "vod_id": cid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": ("蝴蝶影视 | " + remarks) if remarks else "蝴蝶影视",
                "style": {"type": "rect", "ratio": self.ASPECT},
            })
            self.meta_cache[cid] = {"remarks": remarks}
        return items

    def _name_options(self, values):
        return [{"n": "全部", "v": ""}] + [{"n": v, "v": v} for v in values]

    def _filter_rows(self, cat):
        _cid, _name, year_from, year_to, subs = cat
        tid_opts = [{"n": "全部", "v": ""}] + [{"n": n, "v": v} for v, n in subs]
        year_opts = [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(year_from, year_to - 1, -1)]
        by_opts = [{"n": "全部", "v": ""}] + [{"n": n, "v": v} for v, n in self.BY]
        return [
            {"key": "tid", "name": "类型", "init": "", "value": tid_opts},
            {"key": "area", "name": "地区", "init": "", "value": self._name_options(self.AREAS)},
            {"key": "year", "name": "年份", "init": "", "value": year_opts},
            {"key": "lang", "name": "语言", "init": "", "value": self._name_options(self.LANGS)},
            {"key": "letter", "name": "字母", "init": "", "value": self._name_options(self.LETTERS)},
            {"key": "by", "name": "排序", "init": "", "value": by_opts},
        ]

    def _build_list_path(self, tid, filters, page):
        parts = ["", "", "", "", "", "", "", "", "", "", "", ""]
        parts[0] = urllib.parse.quote(str(tid), safe="")
        seg_map = {"area": 1, "by": 2, "class": 3, "lang": 4, "letter": 5, "plot": 6, "state": 7, "tag": 9, "version": 10, "year": 11}
        for k, idx in seg_map.items():
            if filters and filters.get(k):
                parts[idx] = urllib.parse.quote(str(filters[k]), safe="")
        if page > 1:
            parts[8] = str(page)
        return "/vodshow/" + "-".join(parts) + ".html"

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        return page

    def _empty(self, page):
        return {"list": [], "page": page, "pagecount": 1, "limit": self.PAGE_SIZE, "total": 0}

    def _pagination(self, html_text):
        current = 0
        max_page = 0
        start = (html_text or "").find('class="myui-page')
        if start < 0:
            return current, max_page
        end = html_text.find("</ul>", start)
        seg = html_text[start:end] if end > start else html_text[start:start + 4000]
        cm = re.search(r">(\d+)/(\d+)</a>", seg)
        if cm:
            current = int(cm.group(1))
            max_page = int(cm.group(2))
        for pm in re.finditer(r"-(\d+)---\.html", seg):
            num = int(pm.group(1))
            if num > max_page:
                max_page = num
        return current, max_page

    def _list_result(self, html_text, items, page):
        if not items:
            return self._empty(page)
        current, max_page = self._pagination(html_text)
        if max_page and page > max_page:
            return self._empty(page)
        if current and current != page:
            return self._empty(page)
        pagecount = max_page if max_page >= page else page
        return {"list": items, "page": page, "pagecount": pagecount, "limit": self.PAGE_SIZE, "total": 0}

    def _bad_text(self, text):
        return ("导演" in text) or bool(self.COUNT_RE.search(text))

    def _purify_intro(self, raw_html, title):
        if not raw_html:
            return ""
        chunks = re.split(r"</p\s*>|<br[^>]*>|\r?\n", str(raw_html), flags=re.I)
        lines = []
        for chunk in chunks:
            line = self._strip(chunk)
            if line and not self._bad_text(line):
                lines.append(line)
        folded = re.sub(r"\s+", " ", " ".join(lines)).strip()
        folded = re.sub(r"\s*\.{2,}\s*详情\s*$", "", folded).strip()
        if folded in ("暂无简介", "暂无内容") or folded == title:
            return ""
        if title and folded.replace(title, "").strip() == "剧情":
            return ""
        if len(folded) > 500:
            folded = folded[:500]
        if not folded or self._bad_text(folded):
            return ""
        return folded

    def _structured_body(self, title, genre, vid, related_names):
        def clean(value):
            return re.sub(r"\s+", " ", str(value or "")).strip().replace("导演", "导·演")
        parts = ["标题：" + clean(title)]
        parts.append("分类：" + clean(genre or "影视"))
        parts.append("片源：猫又影视")
        parts.append("编号：" + clean(vid))
        if related_names:
            parts.append("相关推荐：" + "、".join([clean(n) for n in related_names[:6]]))
        line = " · ".join(parts)
        segs = [s for s in line.split(" · ") if s and not self._bad_text(s)]
        if not segs:
            return ""
        body = " · ".join(segs)
        if self._bad_text(body):
            return ""
        return body

    def _brand_block(self):
        return [
            "🦋 蝴蝶影视交流群: @tvshare23",
            "当前主站: " + self.siteUrl,
            "━" * 28,
        ]

    def _direct(self, url, headers):
        result = {"parse": 0, "playUrl": "", "url": url, "header": headers}
        path = urlsplit(str(url or "")).path.lower()
        if not path.endswith(self.VIDEO_SUFFIXES):
            result["format"] = "hls"
        return result

    def homeContent(self, filter=False):
        classes = [{"type_id": c[0], "type_name": c[1]} for c in self.CATS]
        result = {"class": classes}
        if filter:
            result["filters"] = {c[0]: self._filter_rows(c) for c in self.CATS}
        return result

    def homeVideoContent(self):
        html_text = self._fetch("/")
        items = self._parse_cards(html_text) if html_text else []
        if not items:
            fb = self._fetch("/vodshow/1-----------.html")
            items = self._parse_cards(fb) if fb else []
        return {"list": items[:60]}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        ext = extend if isinstance(extend, dict) else {}
        real_tid = str(tid)
        if ext.get("tid") and str(ext["tid"]) != str(tid):
            real_tid = str(ext["tid"])
        path = self._build_list_path(real_tid, ext, page)
        html_text = self._fetch(path)
        items = self._parse_cards(html_text) if html_text else []
        return self._list_result(html_text, items, page)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        keyword = str(key or "").strip()
        if len(keyword) < 2:
            return self._empty(page)
        parts = ["", "", "", "", "", "", "", "", "", "", "", "", "", ""]
        parts[0] = urllib.parse.quote(keyword, safe="")
        if page > 1:
            parts[10] = str(page)
        html_text = self._fetch("/vodsearch/" + "-".join(parts) + ".html")
        if not html_text or len(html_text) < 1500 or "请不要频繁" in html_text or "mac_msg_jump" in html_text:
            return self._empty(page)
        media_html = ""
        for um in re.finditer(r'<ul[^>]*class="([^"]*myui-vodlist__media[^"]*)"[^>]*>([\s\S]*?)</ul>', html_text, re.I):
            if "active" in um.group(1):
                continue
            media_html += um.group(2)
        items = self._parse_cards(media_html) if media_html else []
        if not items:
            items = self._parse_cards(html_text)
        if any(it["vod_pic"] for it in items):
            items = [it for it in items if it["vod_pic"]]
        return self._list_result(html_text, items, page)

    def _parse_info(self, slice_html):
        info = {}
        for pm in re.finditer(r"<p[^>]*>([\s\S]*?)</p>", slice_html, re.I):
            raw = self._strip(pm.group(1))
            if not raw:
                continue
            hits = []
            for key in self.INFO_KEYS:
                idx = 0
                while True:
                    ki = raw.find(key, idx)
                    if ki < 0:
                        break
                    after = raw[ki + len(key):ki + len(key) + 1]
                    if after in ("：", ":"):
                        hits.append((ki, key, ki + len(key) + 1))
                        break
                    idx = ki + len(key)
            hits.sort(key=lambda h: h[0])
            for h, (pos, key, vstart) in enumerate(hits):
                end = hits[h + 1][0] if h + 1 < len(hits) else len(raw)
                v = re.sub(r"^[,、&\s]+", "", re.sub(r"[,、&\s]+$", "", raw[vstart:end].strip()))
                if v and (key not in info or len(v) > len(info[key])):
                    info[key] = v
        return info

    def _detail(self, video_id):
        vid = re.sub(r"\D", "", str(video_id or ""))
        if not vid:
            raise ValueError("无效的视频编号")
        code, html_text = self._fetch_raw("/maoyou/" + vid + ".html")
        if code == 404:
            raise ValueError("未找到该视频")
        if not 200 <= code < 300 or not html_text:
            raise RuntimeError("详情请求失败")
        if "获取失败" in html_text or "系统提示" in html_text:
            raise ValueError("未找到该视频")
        title = ""
        hm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html_text, re.I)
        if hm:
            title = self._strip(hm.group(1))
        if not title:
            tm = re.search(r"<title>([^<]+)</title>", html_text, re.I)
            if tm:
                bm = re.search(r"《([^》]+)》", tm.group(1))
                title = bm.group(1) if bm else self._strip(re.split(r"在线观看|全集", tm.group(1))[0])
        if not title:
            raise ValueError("未找到该视频")
        poster = ""
        ti = html_text.find("myui-content__thumb")
        if ti >= 0:
            sub = html_text[ti:ti + 3000]
            im = re.search(r'<img[^>]*data-original="([^"]*)"', sub, re.I) or re.search(r'<img[^>]*src="([^"]*)"', sub, re.I)
            if im and "load.gif" not in im.group(1):
                poster = self._abs(im.group(1))
        if not poster:
            og = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html_text, re.I)
            if og:
                poster = self._abs(og.group(1))
        info_slice = html_text
        di = html_text.find("myui-content__detail")
        if di >= 0:
            desc_idx = html_text.find('id="desc"', di)
            tab_idx = html_text.find("nav-tabs", di)
            end = len(html_text)
            if desc_idx >= 0:
                end = desc_idx
            elif tab_idx >= 0:
                end = tab_idx
            info_slice = html_text[di:end]
        info = self._parse_info(info_slice)
        remarks = info.get("更新") or info.get("备注") or ""
        if remarks:
            remarks = remarks.split("/")[0].strip()
        year = ""
        if info.get("年份"):
            digits = re.sub(r"\D", "", info["年份"])
            if digits:
                year = digits[:4]
        genre = info.get("分类") or info.get("类型") or ""
        intro_raw = ""
        dm = re.search(r'<span[^>]*class="[^"]*\bdata\b[^"]*"[^>]*>([\s\S]*?)</span>', html_text, re.I)
        if dm and self._strip(dm.group(1)):
            intro_raw = dm.group(1)
        if not intro_raw:
            sk = re.search(r'<span[^>]*class="[^"]*sketch[^"]*"[^>]*>([\s\S]*?)</span>', html_text, re.I)
            if sk and self._strip(sk.group(1)):
                intro_raw = sk.group(1)
        if not intro_raw:
            md = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html_text, re.I)
            if md and md.group(1).strip():
                meta_text = md.group(1).strip()
                if title:
                    meta_text = re.sub(r"^\s*" + re.escape(title) + r"\s*", "", meta_text)
                meta_text = re.sub(r"^.{0,30}?剧情\s*[：:]\s*", "", meta_text).strip()
                intro_raw = meta_text
        if not intro_raw:
            intro_raw = info.get("简介") or ""
        summary = self._purify_intro(intro_raw, title)
        tabs = []
        seen_tab = set()
        for tm2 in re.finditer(r'<a[^>]*href="#(playlist\d+)"[^>]*>([\s\S]*?)</a>', html_text, re.I):
            pid = tm2.group(1)
            if pid in seen_tab:
                continue
            seen_tab.add(pid)
            nm = self._strip(tm2.group(2)).replace("$", "").replace("#", "") or "线路"
            tabs.append((pid, nm))
        if not tabs:
            for dmi, dm2 in enumerate(re.finditer(r'<div[^>]*id="(playlist\d+)"[^>]*>', html_text, re.I)):
                tabs.append((dm2.group(1), "线路" + str(dmi + 1)))
        froms = []
        play_urls = []
        for pid, tname in tabs:
            ulm = re.search(r'<div[^>]*id="' + pid + r'"[^>]*>[\s\S]*?<ul[^>]*class="[^"]*myui-content__list[^"]*"[^>]*>([\s\S]*?)</ul>', html_text, re.I)
            if not ulm:
                continue
            eps = []
            for em in self.EP_RE.finditer(ulm.group(1)):
                ep_name = self._strip(em.group(4)).replace("#", "").replace("$", "") or "播放"
                eps.append(ep_name + "$" + json.dumps({"playId": em.group(1) + "-" + em.group(2) + "-" + em.group(3)}, ensure_ascii=False))
            if eps:
                froms.append(tname)
                play_urls.append("#".join(eps))
        if not play_urls:
            raise RuntimeError("暂无播放线路")
        related = []
        r_pos = html_text.find("猜你喜欢")
        if r_pos >= 0:
            r_end = html_text.find('<div class="myui-panel', r_pos + 100)
            r_seg = html_text[r_pos:r_end] if r_end > r_pos else html_text[r_pos:]
            for rit in self._parse_cards(r_seg):
                if rit["vod_id"] != vid:
                    related.append(rit)
        if related:
            rel_eps = []
            for rit in related:
                clean = rit["vod_name"].replace("$", "").replace("#", "").strip()
                if clean:
                    rel_eps.append(clean + "$rel:" + rit["vod_id"])
            if rel_eps:
                froms.append("相关推荐")
                play_urls.append("#".join(rel_eps))
        cached = self.meta_cache.get(vid) or {}
        status = cached.get("remarks") or remarks
        lines = self._brand_block()
        if summary:
            lines.append(summary)
        else:
            body = self._structured_body(title, genre, vid, [rit["vod_name"] for rit in related])
            if body:
                lines.append(body)
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_remarks": ("蝴蝶影视 | " + status) if status else "蝴蝶影视",
            "vod_year": year,
            "vod_class": genre,
            "vod_actor": "🦋 TG群: @tvshare23",
            "vod_director": "🦋 蝴蝶影视",
            "vod_content": "\n".join(lines),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(play_urls),
            "style": {"type": "rect", "ratio": self.ASPECT},
        }
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as e:
            return {"list": [], "msg": str(e)}
        merged = []
        for response in responses:
            merged.extend(response.get("list", []))
        result = dict(responses[0])
        result["list"] = merged
        return result

    def playerContent(self, flag, id, vipFlags):
        raw_id = str(id or "").strip()
        if raw_id.startswith("rel:"):
            target_id = raw_id[4:]
            target = self.detailContent([target_id])
            tvod = (target.get("list") or [{}])[0]
            t_groups = (tvod.get("vod_play_url") or "").split("$$$")
            t_froms = (tvod.get("vod_play_from") or "").split("$$$")
            if t_groups and t_groups[0]:
                first_ep = t_groups[0].split("#")[0]
                if "$" in first_ep:
                    return self.playerContent(t_froms[0] if t_froms else "", first_ep.split("$", 1)[1], vipFlags)
            return {
                "parse": 1,
                "playUrl": "",
                "url": self.siteUrl + "/maoyou/" + target_id + ".html",
                "header": {"User-Agent": self.UA, "Referer": self.siteUrl + "/"},
            }
        play_id = ""
        try:
            data = json.loads(id)
            if isinstance(data, dict):
                play_id = str(data.get("playId") or "").strip()
        except Exception:
            pass
        if not play_id:
            play_id = str(id or "").strip()
        if play_id.startswith("http"):
            return self._direct(play_id, {"User-Agent": self.UA})
        page_url = self.siteUrl + "/tv/" + play_id + ".html"
        html_text = self._fetch("/tv/" + play_id + ".html")
        real = ""
        pfrom = ""
        if html_text:
            mm = re.search(r"player_aaaa\s*=\s*(\{[\s\S]*?\})\s*</script>", html_text) or re.search(r"player_aaaa\s*=\s*(\{[\s\S]*?\})\s*;", html_text)
            if mm:
                try:
                    j = json.loads(mm.group(1))
                    real = str(j.get("url") or "").replace("\\/", "/")
                    pfrom = str(j.get("from") or "")
                    enc = str(j.get("encrypt", "0"))
                    if real and enc == "1":
                        try:
                            real = urllib.parse.unquote(real)
                        except Exception:
                            pass
                    elif real and enc == "2":
                        try:
                            real = urllib.parse.unquote(base64.b64decode(real).decode("utf-8", "replace"))
                        except Exception:
                            pass
                except Exception:
                    pass
            if not real:
                m2 = re.search(r'"url"\s*:\s*"([^"]+?\.m3u8[^"]*)"', html_text)
                if m2:
                    real = m2.group(1).replace("\\/", "/")
        if not real:
            return {"parse": 1, "playUrl": "", "url": page_url, "header": {"User-Agent": self.UA, "Referer": self.siteUrl + "/"}}
        if pfrom not in self.PARSE_FLAGS:
            path = urlsplit(real).path.lower()
            last_seg = path.rsplit("/", 1)[-1]
            if path.endswith(self.VIDEO_SUFFIXES) or (real.startswith("http") and "." not in last_seg):
                return self._direct(real, {"User-Agent": self.UA})
        return {"parse": 1, "playUrl": "", "url": real, "header": {"User-Agent": self.UA, "Referer": self.siteUrl + "/"}}

    def isVideoFormat(self, url):
        return urlsplit(str(url or "")).path.lower().endswith(self.VIDEO_SUFFIXES)

    def manualVideoCheck(self):
        return False

    def proxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]

    def destroy(self):
        return None
