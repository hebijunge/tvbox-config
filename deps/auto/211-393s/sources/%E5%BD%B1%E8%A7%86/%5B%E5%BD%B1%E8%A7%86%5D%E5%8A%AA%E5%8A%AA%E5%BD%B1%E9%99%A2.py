#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
努努影院 (nnyy.la) TVBox / OK影视 Python 源

版本: v3 (播放多线路回退 + 缓存加速 + 高命中)

播放要点:
1. 详情页一次请求预解析全部 urlDictionary[sid][nid] → hex 缓存到 _URL_DICT。
2. 点集优先 0 请求命中缓存，直接 RC4 解密返回真实 m3u8。
3. 当前线路 HEAD 异常时自动切换到同集其他线路，缓解
   H.265/HEVC 硬解"有声音无图像"问题。
4. 全部失败返回播放页 URL，交给内核 WebView 兜底。
"""

import json
import re
from urllib.parse import quote, urljoin

import requests
from base.spider import Spider


C = [{"type_id": "1", "type_name": "电影"}, {"type_id": "2", "type_name": "电视剧"}, {"type_id": "3", "type_name": "综艺"}, {"type_id": "4", "type_name": "动漫"}, {"type_id": "5", "type_name": "短剧"}, {"type_id": "6", "type_name": "纪录片"}]

F = {"1":[{"key":"area","name":"地区","value":[{"n":"全部","v":""},{"n":"其它","v":"其它"},{"n":"印度","v":"印度"},{"n":"台湾","v":"台湾"},{"n":"大陆","v":"大陆"},{"n":"德国","v":"德国"},{"n":"意大利","v":"意大利"},{"n":"日本","v":"日本"},{"n":"欧美","v":"欧美"},{"n":"法国","v":"法国"},{"n":"泰国","v":"泰国"},{"n":"西班牙","v":"西班牙"},{"n":"韩国","v":"韩国"},{"n":"香港","v":"香港"}]},{"key":"class","name":"类型","value":[{"n":"全部","v":""},{"n":"传记","v":"传记"},{"n":"冒险","v":"冒险"},{"n":"剧情","v":"剧情"},{"n":"动作","v":"动作"},{"n":"动画","v":"动画"},{"n":"历史","v":"历史"},{"n":"同性","v":"同性"},{"n":"喜剧","v":"喜剧"},{"n":"奇幻","v":"奇幻"},{"n":"恐怖","v":"恐怖"},{"n":"悬疑","v":"悬疑"},{"n":"情色","v":"情色"},{"n":"惊悚","v":"惊悚"},{"n":"战争","v":"战争"},{"n":"歌舞","v":"歌舞"},{"n":"武侠","v":"武侠"},{"n":"灾难","v":"灾难"},{"n":"爱情","v":"爱情"},{"n":"犯罪","v":"犯罪"},{"n":"科幻","v":"科幻"},{"n":"经典","v":"经典"},{"n":"网络电影","v":"网络电影"},{"n":"西部","v":"西部"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2024","v":"2024"},{"n":"2023","v":"2023"},{"n":"2022","v":"2022"},{"n":"2021","v":"2021"},{"n":"2020","v":"2020"},{"n":"2019","v":"2019"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"70年代","v":"70年代"},{"n":"60年代","v":"60年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}],"2":[{"key":"area","name":"地区","value":[{"n":"全部","v":""},{"n":"其它","v":"其它"},{"n":"台湾","v":"台湾"},{"n":"大陆","v":"大陆"},{"n":"日本","v":"日本"},{"n":"欧美","v":"欧美"},{"n":"泰国","v":"泰国"},{"n":"英国","v":"英国"},{"n":"韩国","v":"韩国"},{"n":"香港","v":"香港"}]},{"key":"class","name":"类型","value":[{"n":"全部","v":""},{"n":"偶像","v":"偶像"},{"n":"军旅","v":"军旅"},{"n":"剧情","v":"剧情"},{"n":"动作","v":"动作"},{"n":"历史","v":"历史"},{"n":"历险","v":"历险"},{"n":"古装","v":"古装"},{"n":"同性","v":"同性"},{"n":"商战","v":"商战"},{"n":"喜剧","v":"喜剧"},{"n":"奇幻","v":"奇幻"},{"n":"宫廷","v":"宫廷"},{"n":"家庭","v":"家庭"},{"n":"年代","v":"年代"},{"n":"悬疑","v":"悬疑"},{"n":"惊悚","v":"惊悚"},{"n":"战争","v":"战争"},{"n":"武侠","v":"武侠"},{"n":"江湖","v":"江湖"},{"n":"爱情","v":"爱情"},{"n":"玄幻","v":"玄幻"},{"n":"神话","v":"神话"},{"n":"科幻","v":"科幻"},{"n":"穿越","v":"穿越"},{"n":"罪案","v":"罪案"},{"n":"言情","v":"言情"},{"n":"警匪","v":"警匪"},{"n":"谍战","v":"谍战"},{"n":"都市","v":"都市"},{"n":"青春","v":"青春"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2024","v":"2024"},{"n":"2023","v":"2023"},{"n":"2022","v":"2022"},{"n":"2021","v":"2021"},{"n":"2020","v":"2020"},{"n":"2019","v":"2019"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"70年代","v":"70年代"},{"n":"60年代","v":"60年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}],"3":[{"key":"area","name":"地区","value":[{"n":"全部","v":""},{"n":"中国大陆","v":"中国大陆"},{"n":"其它","v":"其它"},{"n":"台湾","v":"台湾"},{"n":"日本","v":"日本"},{"n":"欧美","v":"欧美"},{"n":"泰国","v":"泰国"},{"n":"英国","v":"英国"},{"n":"韩国","v":"韩国"},{"n":"香港","v":"香港"}]},{"key":"class","name":"类型","value":[{"n":"全部","v":""},{"n":"体育","v":"体育"},{"n":"其它","v":"其它"},{"n":"情感","v":"情感"},{"n":"搞笑","v":"搞笑"},{"n":"晚会","v":"晚会"},{"n":"歌舞","v":"歌舞"},{"n":"演唱会","v":"演唱会"},{"n":"真人秀","v":"真人秀"},{"n":"竞技","v":"竞技"},{"n":"脱口秀","v":"脱口秀"},{"n":"访谈","v":"访谈"},{"n":"音乐","v":"音乐"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}],"4":[{"key":"area","name":"地区","value":[{"n":"全部","v":""},{"n":"其他","v":"其他"},{"n":"内地","v":"内地"},{"n":"日本","v":"日本"},{"n":"欧美","v":"欧美"}]},{"key":"class","name":"类型","value":[{"n":"全部","v":""},{"n":"其他","v":"其他"},{"n":"冒险","v":"冒险"},{"n":"历史","v":"历史"},{"n":"恋爱","v":"恋爱"},{"n":"悬疑","v":"悬疑"},{"n":"战斗","v":"战斗"},{"n":"推理","v":"推理"},{"n":"搞笑","v":"搞笑"},{"n":"日常","v":"日常"},{"n":"校园","v":"校园"},{"n":"武侠","v":"武侠"},{"n":"玄幻","v":"玄幻"},{"n":"真人","v":"真人"},{"n":"科幻","v":"科幻"},{"n":"竞技","v":"竞技"},{"n":"经典","v":"经典"},{"n":"魔幻","v":"魔幻"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2024","v":"2024"},{"n":"2023","v":"2023"},{"n":"2022","v":"2022"},{"n":"2021","v":"2021"},{"n":"2020","v":"2020"},{"n":"2019","v":"2019"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"70年代","v":"70年代"},{"n":"60年代","v":"60年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}],"5":[{"key":"class","name":"类型","value":[{"n":"全部","v":""},{"n":"传记","v":"传记"},{"n":"冒险","v":"冒险"},{"n":"剧情","v":"剧情"},{"n":"动作","v":"动作"},{"n":"动画","v":"动画"},{"n":"历史","v":"历史"},{"n":"古装","v":"古装"},{"n":"喜剧","v":"喜剧"},{"n":"奇幻","v":"奇幻"},{"n":"家庭","v":"家庭"},{"n":"恐怖","v":"恐怖"},{"n":"悬疑","v":"悬疑"},{"n":"惊悚","v":"惊悚"},{"n":"战争","v":"战争"},{"n":"歌舞","v":"歌舞"},{"n":"武侠","v":"武侠"},{"n":"灾难","v":"灾难"},{"n":"爱情","v":"爱情"},{"n":"犯罪","v":"犯罪"},{"n":"科幻","v":"科幻"},{"n":"音乐","v":"音乐"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2024","v":"2024"},{"n":"2023","v":"2023"},{"n":"2022","v":"2022"},{"n":"2021","v":"2021"},{"n":"2020","v":"2020"},{"n":"2019","v":"2019"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"70年代","v":"70年代"},{"n":"60年代","v":"60年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}],"6":[{"key":"area","name":"地区","value":[{"n":"全部","v":""},{"n":"中国台湾","v":"中国台湾"},{"n":"中国大陆","v":"中国大陆"},{"n":"中国香港","v":"中国香港"},{"n":"丹麦","v":"丹麦"},{"n":"俄罗斯","v":"俄罗斯"},{"n":"加拿大","v":"加拿大"},{"n":"华语","v":"华语"},{"n":"印度","v":"印度"},{"n":"国外","v":"国外"},{"n":"巴西","v":"巴西"},{"n":"德国","v":"德国"},{"n":"意大利","v":"意大利"},{"n":"日本","v":"日本"},{"n":"欧美","v":"欧美"},{"n":"法国","v":"法国"},{"n":"泰国","v":"泰国"},{"n":"澳大利亚","v":"澳大利亚"},{"n":"爱尔兰","v":"爱尔兰"},{"n":"瑞典","v":"瑞典"},{"n":"美国","v":"美国"},{"n":"英国","v":"英国"},{"n":"西班牙","v":"西班牙"},{"n":"韩国","v":"韩国"}]},{"key":"year","name":"年份","value":[{"n":"全部","v":""},{"n":"2026","v":"2026"},{"n":"2025","v":"2025"},{"n":"2024","v":"2024"},{"n":"2023","v":"2023"},{"n":"2022","v":"2022"},{"n":"2021","v":"2021"},{"n":"2020","v":"2020"},{"n":"2019","v":"2019"},{"n":"2020年代","v":"2020年代"},{"n":"2010年代","v":"2010年代"},{"n":"2000年代","v":"2000年代"},{"n":"90年代","v":"90年代"},{"n":"80年代","v":"80年代"},{"n":"70年代","v":"70年代"},{"n":"60年代","v":"60年代"},{"n":"更早","v":"更早"}]},{"key":"order","name":"排序","value":[{"n":"按人气","v":"hits"},{"n":"按评分","v":"score"},{"n":"按时间","v":"time"}]}]}


# ================= 缓存 =================
_URL_DICT = {}    # vid -> {sid: {nid: hex}}
_PLAY_CACHE = {}  # vid@sid@nid -> result
_HEX_CACHE = {}   # hex -> 真实 url
_CACHE_MAX = 300


def _cache_put(cache, k, v, maxsize=_CACHE_MAX):
    if len(cache) >= maxsize:
        try:
            cache.popitem()
        except Exception:
            pass
    cache[k] = v


class Spider(Spider):

    # 全局 URL 字典正则（预编译）
    _RE_URL_DICT = re.compile(
        r'urlDictionary\s*\[\s*[\'"]?(\d+)[\'"]?\s*\]\s*'
        r'\[\s*[\'"]?(\d+)[\'"]?\s*\]\s*=\s*[\'"]([0-9a-fA-F]+)[\'"]'
    )

    def getName(self):
        return "努努影院"

    def init(self, extend=""):
        self.host = "https://nnyy.la"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                          "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                          "Version/16.0 Mobile/15E148 Safari/604.1",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        try:
            from requests.packages import urllib3 as _u
            _u.disable_warnings()
        except Exception:
            pass

    # ---------- 基础工具 ----------
    def _get(self, url):
        try:
            r = self.session.get(url, headers=self.headers, timeout=8,
                                 verify=False,
                                 proxies=self.session.proxies or None)
            r.encoding = "utf-8"
            return r.text
        except Exception:
            return ""

    def _fix(self, url):
        return urljoin(self.host + "/", url or "")

    def _clean(self, s):
        return " ".join(re.sub(r"<[^>]+>", " ", s or "").split())

    def _rc4(self, hexs):
        """hex -> RC4(key='i_love_you') -> 明文 URL"""
        try:
            hexs = re.sub(r'[^0-9a-fA-F]', '', hexs or "")
            if not hexs or len(hexs) % 2:
                return ""
            data = bytes.fromhex(hexs)
        except Exception:
            return ""
        key = "i_love_you"
        kl = len(key)
        s = list(range(256))
        j = 0
        for i in range(256):
            j = (j + s[i] + ord(key[i % kl])) % 256
            s[i], s[j] = s[j], s[i]
        i = j = 0
        out = bytearray()
        for b in data:
            i = (i + 1) % 256
            j = (j + s[i]) % 256
            s[i], s[j] = s[j], s[i]
            out.append(b ^ s[(s[i] + s[j]) % 256])
        return out.decode("utf-8", "ignore")

    # ---------- 列表解析 ----------
    def _items(self, html):
        out, seen = [], set()
        for m in re.finditer(
            r'<a[^>]*href="(/vodplay/(\d+)[^"]*)"[^>]*class="[^>]*thumbnail[^>]*"[^>]*>(.*?)</a>',
            html or "", re.S
        ):
            try:
                vid = m.group(2)
                if vid in seen:
                    continue
                seen.add(vid)
                blk = m.group(3)
                img = re.search(r'<img[^>]+data-src="([^"]+)"', blk)
                pic = self._fix(img.group(1)) if img else ""
                alt = re.search(r'alt="([^"]*)"', blk)
                name = alt.group(1) if alt else ""
                note = re.search(r'class="note"[^>]*>.*?<span[^>]*>([^<]+)', blk, re.S)
                remark = self._clean(note.group(1)) if note else ""
                out.append({
                    "vod_id": vid, "vod_name": name,
                    "vod_pic": pic, "vod_remarks": remark,
                })
            except Exception:
                continue
        return out

    def _cat(self, tid, pg, extend):
        e = extend or {}
        sl = [str(tid), quote(e.get("area", "") or ""), quote(e.get("order", "") or ""),
              quote(e.get("class", "") or ""), "", "", "", "", str(pg), "", "",
              quote(e.get("year", "") or "")]
        return self.host + "/vodshow/" + "-".join(sl) + ".html"

    # ---------- 顶层接口 ----------
    def homeContent(self, filter):
        return {"class": C, "filters": F, "list": self._items(self._get(self.host))}

    def homeVideoContent(self):
        return {"list": self._items(self._get(self.host))}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        html = self._get(self._cat(tid, pg, extend))
        items = self._items(html)
        pagecount = 1
        nums = [int(x) for x in re.findall(r'/vodshow/\d+[^"]*?-----((?:\d+))---', html or "")]
        if nums:
            pagecount = max(nums)
        elif not items and pg > 1:
            pagecount = pg
        return {"page": pg, "pagecount": pagecount,
                "limit": len(items) or 24, "total": 0, "list": items}

    # ---------- urlDictionary 解析（一次全扫，多处复用） ----------
    def _parse_url_dict(self, html):
        if not html or 'urlDictionary' not in html:
            return {}
        result = {}
        for m in self._RE_URL_DICT.finditer(html):
            sid, nid, hexs = m.group(1), m.group(2), m.group(3)
            result.setdefault(sid, {})[nid] = hexs
        return result

    def _merge_url_dict(self, vid, parsed):
        if not parsed:
            return
        bucket = _URL_DICT.setdefault(vid, {})
        for sid, n_dict in parsed.items():
            bucket.setdefault(sid, {}).update(n_dict)

    # ---------- 详情页（预载全部 hex，之后播放 0 请求） ----------
    def detailContent(self, ids):
        out = []
        for vid in ids:
            try:
                vid = str(vid)
                html = self._get(f"{self.host}/vodplay/{vid}-1-1.html")
                if not html:
                    continue

                # ★ 关键加速：详情页一次缓存整部剧的 hex
                self._merge_url_dict(vid, self._parse_url_dict(html))

                m = re.search(r'<h1[^>]*class="[^>]*product-title[^>]*"[^>]*>(.*?)<', html, re.S)
                name = self._clean(m.group(1)) if m else ""
                m = re.search(r'<img[^>]+data-src="([^"]+)"[^>]*alt="([^"]*)"', html)
                pic = self._fix(m.group(1)) if m else ""
                name = name if name else (m.group(2) if m else vid)

                sids = re.findall(r'<dt[^>]*data-sid="(\d+)"[^>]*>(.*?)</dt>', html, re.S)
                if not sids:
                    sids = re.findall(r'<ul[^>]*class="[^>]*sort-list[^>]*"[^>]*data-sid="(\d+)"', html)
                    sids = [(s, f"线路{s}") for s in dict.fromkeys(sids)]
                else:
                    sids = [(s, self._clean(t)) for s, t in sids]

                fs, us = [], []
                for sid, sname in sids:
                    m = re.search(
                        r'<ul[^>]*class="[^>]*sort-list[^>]*"[^>]*data-sid="%s"[^>]*>(.*?)</ul>' % sid,
                        html, re.S
                    )
                    blk = m.group(1) if m else ""
                    eps = re.findall(r'<li[^>]*data-nid="(\d+)"[^>]*>.*?<a[^>]*>(.*?)</a>', blk, re.S)
                    links = []
                    for nid, eptxt in eps:
                        ename = self._clean(eptxt) or f"第{nid}集"
                        links.append(f"{ename}${vid}@{sid}@{nid}")
                    if links:
                        fs.append(sname or f"线路{sid}")
                        us.append("#".join(links))

                out.append({
                    "vod_id": vid,
                    "vod_name": name,
                    "vod_pic": pic,
                    "vod_play_from": "$$$".join(fs),
                    "vod_play_url": "$$$".join(us),
                })
            except Exception:
                continue
        return {"list": out}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg) if str(pg).isdigit() else 1
            html = self._get(f"{self.host}/vodsearch/{quote(key)}----------{pg}---.html")
            return {"list": self._items(html), "page": pg}
        except Exception:
            return {"list": [], "page": int(pg) if str(pg).isdigit() else 1}

    # ---------- 播放：单线路解析 ----------
    def _resolve_line(self, vid, sid, nid):
        """优先缓存取 hex，miss 时请求播放页，返回解密后真实 URL，失败返回 ''"""
        hexs = _URL_DICT.get(vid, {}).get(sid, {}).get(nid)

        if not hexs:
            html = self._get(f"{self.host}/vodplay/{vid}-{sid}-{nid}.html")
            parsed = self._parse_url_dict(html)
            if parsed:
                self._merge_url_dict(vid, parsed)
                hexs = parsed.get(sid, {}).get(nid)

        if not hexs:
            return ""

        real = _HEX_CACHE.get(hexs)
        if real is None:
            real = self._rc4(hexs)
            if real:
                _cache_put(_HEX_CACHE, hexs, real)

        if not real:
            return ""
        if real.startswith("//"):
            real = "https:" + real
        return real if real.startswith("http") else ""

    # ---------- 播放：HEAD 健康检测 ----------
    def _probe_ok(self, url):
        """HEAD 探测链接是否可用，HEAD 被拒视为不确定不误杀"""
        try:
            r = self.session.head(
                url, headers=self.headers, timeout=5, verify=False,
                allow_redirects=True, proxies=self.session.proxies or None
            )
            if r.status_code in (200, 206):
                cl = r.headers.get("Content-Length", "")
                if cl.isdigit() and int(cl) == 0:
                    return False
                return True
            return False
        except Exception:
            # HEAD 被 CDN 拒绝时视为"不确定"，交给播放器尝试
            return True

    # ---------- 播放：主入口 ----------
    def playerContent(self, flag, id, vipFlags):
        try:
            if not id or "@" not in str(id):
                return {"parse": 1, "url": ""}

            parts = str(id).split("@")
            vid = parts[0]
            sid = parts[1] if len(parts) > 1 and parts[1] else "1"
            nid = parts[2] if len(parts) > 2 and parts[2] else "1"

            cache_key = "%s@%s@%s" % (vid, sid, nid)
            cached = _PLAY_CACHE.get(cache_key)
            if cached:
                return cached

            # 1) 当前线路（详情页预载时 0 请求）
            real = self._resolve_line(vid, sid, nid)
            if real and self._probe_ok(real):
                result = {"parse": 0, "url": real, "header": json.dumps(self.headers)}
                _cache_put(_PLAY_CACHE, cache_key, result)
                return result

            # 2) 当前线路异常：切同集其他线路，解决"有声无图"
            try:
                all_sids = list(_URL_DICT.get(vid, {}).keys())
            except Exception:
                all_sids = []
            for alt_sid in all_sids:
                if alt_sid == sid:
                    continue
                alt = self._resolve_line(vid, alt_sid, nid)
                if alt and self._probe_ok(alt):
                    result = {"parse": 0, "url": alt, "header": json.dumps(self.headers)}
                    _cache_put(_PLAY_CACHE, cache_key, result)
                    return result

            # 3) 缓存没覆盖到其他线路：补抓 -1-1 页后重试
            html = self._get(f"{self.host}/vodplay/{vid}-1-1.html")
            parsed = self._parse_url_dict(html)
            if parsed:
                self._merge_url_dict(vid, parsed)
                for alt_sid in parsed.keys():
                    if alt_sid == sid:
                        continue
                    alt = self._resolve_line(vid, alt_sid, nid)
                    if alt and self._probe_ok(alt):
                        result = {"parse": 0, "url": alt, "header": json.dumps(self.headers)}
                        _cache_put(_PLAY_CACHE, cache_key, result)
                        return result

            # 4) 全部失败：返回播放页交给内核 WebView 兜底
            play_page = f"{self.host}/vodplay/{vid}-{sid}-{nid}.html"
            return {"parse": 1, "url": play_page, "header": json.dumps(self.headers)}
        except Exception:
            return {"parse": 1, "url": ""}