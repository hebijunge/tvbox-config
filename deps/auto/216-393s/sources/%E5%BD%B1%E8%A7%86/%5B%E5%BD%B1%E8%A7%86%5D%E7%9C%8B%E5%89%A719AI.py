# -*- coding: utf-8 -*-
# 看剧AI kanju19.com (hipy t4 py源)
# 协议: HMAC-SHA256 请求签名; 剧集token经 /v1/playback/resolve 解析多线路
import sys
import time
import math
import re
import hmac
import hashlib
import secrets
import urllib.parse

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def fetch(self, url, headers=None, **kw):
            import requests as rq
            kw.pop('timeout', None)
            r = rq.get(url, headers=headers, timeout=15, **kw)
            r.encoding = 'utf-8'
            return r

import requests

HOSTS = [
    "https://kanju19.com",
    "https://main.kanju13.com",
    "https://kanju20.com",
    "https://kanju.ai",
]
KEY = "557d0e4ae929f438da6bd84412374e6086b8af09b3fed54bf22601d5bf8c54a0"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
YJ_M3U8 = "https://zy.baipiaozhe.com/v1/playback/yjm3u8/%s.m3u8"
CLIENT = {
    "x-ai-movie-client-name": "dianyingtiantang-frontend",
    "x-ai-movie-client-version": "1.0.0",
    "x-ai-movie-build-version": "dianyingtiantang-v2026.08.11.1-8cbb0b0d407e-672e67d62528",
    "x-ai-movie-protocol-version": "2026-07-05.library-v2.playback-v1",
}

CATEGORIES = {
    "movie": "电影", "series": "电视剧", "short_drama": "短剧",
    "anime": "动漫", "variety": "综艺", "documentary": "纪录片",
}

GENRES = {
    "movie": ["动作", "冒险", "剧情", "喜剧", "奇幻", "古装", "家庭", "科幻"],
    "series": ["动作", "冒险", "剧情", "刑侦", "古装", "历史", "台剧", "悬疑"],
    "short_drama": ["剧情", "动作", "反转爽剧", "古装仙侠", "喜剧", "女频恋爱", "家庭", "年代"],
    "anime": ["热血", "冒险", "奇幻", "日本动漫", "国产动漫", "爆笑", "武侠", "儿童"],
    "variety": ["大陆综艺", "真人秀", "情感", "爱情", "社交观察"],
    "documentary": ["历史", "纪录片"],
}


class Spider(Spider):
    def init(self, extend=""):
        self._hi = 0
        for i, h in enumerate(HOSTS):
            try:
                r = requests.get(h + "/v1/runtime/bootstrap",
                                 headers={"User-Agent": UA}, timeout=(5, 10))
                if r.status_code == 200:
                    self._hi = i
                    break
            except Exception:
                continue
        return ""

    def getName(self):
        return "看剧AI19"

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def _host(self):
        return HOSTS[getattr(self, '_hi', 0)]

    def _sign(self, method, path):
        ts = str(int(time.time() * 1000))
        nonce = secrets.token_hex(16)
        msg = "%s\n%s\n%s\n%s" % (method, path, ts, nonce)
        sig = hmac.new(KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()
        return ts, nonce, sig

    def _req(self, method, path, body=None):
        for _ in range(len(HOSTS)):
            host = self._host()
            try:
                ts, nonce, sig = self._sign(method, path)
                hdrs = {
                    "User-Agent": UA, "Accept": "application/json",
                    "Referer": host + "/",
                    "x-ai-movie-timestamp": ts, "x-ai-movie-nonce": nonce,
                    "x-ai-movie-signature": sig,
                }
                hdrs.update(CLIENT)
                if body is not None:
                    hdrs["Content-Type"] = "application/json"
                    r = requests.post(host + path, json=body, headers=hdrs, timeout=10)
                else:
                    r = requests.get(host + path, headers=hdrs, timeout=10)
                if r.status_code in (200, 201):
                    return r.json()
            except Exception:
                pass
            self._hi = (self._hi + 1) % len(HOSTS)
        return {}

    def _vod(self, c):
        return {
            "vod_id": c.get("id", ""),
            "vod_name": c.get("title", ""),
            "vod_pic": c.get("poster_url", ""),
            "vod_remarks": c.get("remarks") or str(c.get("year") or ""),
            "vod_year": str(c.get("year") or ""),
            "vod_area": c.get("area") or "",
            "vod_class": "/".join((c.get("genres") or [])[:3]),
        }

    def homeContent(self, filter=False):
        cls = []
        for k, v in CATEGORIES.items():
            cls.append({
                "type_id": k, "type_name": v,
                "subs": [{"type_id": "%s:%s" % (k, g), "type_name": g}
                         for g in GENRES[k]],
            })
        return {"class": cls, "list": []}

    def homeVideoContent(self):
        seen, lst = set(), []
        j = self._req("GET", "/v1/feed/home")
        for s in (j.get("sections") or []):
            for c in (s.get("cards") or []):
                v = self._vod(c)
                if v["vod_id"] and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    lst.append(v)
        for c in (j.get("cards") or []):
            v = self._vod(c)
            if v["vod_id"] and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                lst.append(v)
        return {"list": lst}

    def categoryContent(self, tid, pg=1, filter=False, extend=""):
        try:
            pn = max(int(str(pg)), 1)
        except Exception:
            pn = 1
        cat, gen = str(tid), ""
        if ":" in cat:
            cat, gen = cat.split(":", 1)
        if cat not in CATEGORIES:
            cat = "movie"
        limit = 40
        path = "/v1/browse/catalog?kind=%s&page=%d&limit=%d" % (cat, pn, limit)
        if gen:
            path += "&genre=%s" % urllib.parse.quote(gen)
        j = self._req("GET", path)
        cards = j.get("cards") or []
        total = int((j.get("pagination") or {}).get("total") or 0)
        return {
            "page": pn,
            "pagecount": max(int(math.ceil(total / float(limit))), 1),
            "limit": limit,
            "total": total,
            "list": [self._vod(c) for c in cards],
        }

    def detailContent(self, ids):
        if isinstance(ids, list):
            vid = ids[0] if ids else ""
        else:
            vid = str(ids) if ids else ""
        vid = vid.split("/")[0]
        if not vid:
            return {"list": []}
        d = self._req("GET", "/v1/catalog/%s" % vid)
        if not d or d.get("error"):
            return {"list": []}
        eps = d.get("episodes") or []
        urls = []
        for e in eps:
            tok = e.get("token")
            if not tok:
                continue
            name = e.get("title") or e.get("display_name") or "第%d集" % (len(urls) + 1)
            urls.append("%s$%s" % (name, tok))
        play_from, play_url = "kanju", "#".join(urls)
        if eps and urls:
            tok0 = eps[0].get("token")
            if tok0:
                rj = self._req("GET", "/v1/playback/resolve/%s" % tok0)
                names, seen = [], set()
                for lo in (rj.get("line_options") or []):
                    n = lo.get("provider_name") or lo.get("label") or ""
                    if n and n not in seen:
                        seen.add(n)
                        names.append(n)
                    if len(names) >= 12:
                        break
                if names:
                    play_from = "$$$".join(names)
                    play_url = "$$$".join(["#".join(urls)] * len(names))
        kind = d.get("content_kind") or ""
        remark = d.get("remarks") or ""
        if kind and kind != "movie" and d.get("episode_count"):
            remark = remark or "全%s集" % d.get("episode_count")
        return {"list": [{
            "vod_id": vid, "vod_name": d.get("title", ""),
            "vod_pic": d.get("poster_url", ""),
            "vod_year": str(d.get("year") or ""),
            "vod_area": d.get("area") or "",
            "vod_class": "/".join((d.get("genres") or [])[:3]),
            "vod_director": "/".join((d.get("directors") or [])[:2]),
            "vod_actor": "/".join((d.get("actors") or [])[:3]),
            "vod_content": d.get("description") or "",
            "vod_remarks": remark,
            "vod_play_from": play_from, "vod_play_url": play_url,
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        k = str(key or "").strip()
        if not k:
            return {"list": []}
        try:
            pn = max(int(str(pg)), 1)
        except Exception:
            pn = 1
        j = self._req("GET", "/v1/browse/catalog?q=%s&page=%d&limit=20"
                      % (urllib.parse.quote(k), pn))
        return {"list": [self._vod(c) for c in (j.get("cards") or [])]}

    # ================================================================== #
    # ★ 播放（核心修复：黑屏/加载中问题）
    # ================================================================== #
    def _play_headers(self):
        host = self._host()
        return {
            "User-Agent": UA,
            "Referer": host + "/",
            "Origin": host,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }

    def _pick_variant(self, m3u8_text, base_url):
        """
        master playlist 变体选择：
          - 优先 ≤1080p 中最高码率（兼容性最佳）
          - 无分辨率信息 → 取最低码率
          - 完全没有变体 → 返回空
        """
        if not m3u8_text or "#EXT-X-STREAM-INF" not in m3u8_text:
            return ""
        base = base_url.rsplit("/", 1)[0] + "/" if "/" in base_url else base_url
        lines = m3u8_text.splitlines()
        variants = []  # (res_height, bandwidth, url)
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("#EXT-X-STREAM-INF"):
                bw = 0
                res_h = 0
                m = re.search(r'BANDWIDTH=(\d+)', line)
                if m:
                    bw = int(m.group(1))
                m = re.search(r'RESOLUTION=(\d+)x(\d+)', line)
                if m:
                    res_h = int(m.group(2))
                for j in range(i + 1, len(lines)):
                    nxt = lines[j].strip()
                    if nxt and not nxt.startswith("#"):
                        full = nxt if nxt.startswith("http") else base + nxt
                        variants.append((res_h, bw, full))
                        break
            i += 1

        if not variants:
            return ""

        # 策略1：≤1080p 中最高分辨率 + 最高码率
        le_1080 = [v for v in variants if 0 < v[0] <= 1080]
        if le_1080:
            le_1080.sort(key=lambda x: (-x[0], -x[1]))
            return le_1080[0][2]
        # 策略2：无分辨率信息 → 选最低码率（保底）
        no_res = [v for v in variants if v[0] == 0]
        if no_res:
            no_res.sort(key=lambda x: x[1])
            return no_res[0][2]
        # 策略3：都是 1080p+ → 取最低
        variants.sort(key=lambda x: (x[0], x[1]))
        return variants[0][2]

    def _finalize(self, url, hdrs):
        """
        对 m3u8 做预处理：
          1. 检测加密流 → parse=1 交外部
          2. master playlist → 选变体
          3. 返回最终可播放 URL
        """
        final_url = url
        if ".m3u8" in url.lower():
            try:
                r = requests.get(url, headers=hdrs, timeout=8)
                if r.status_code == 200:
                    text = r.text or ""
                    # 加密 HLS：TVBox 无法处理 key 请求 → 交外部解析
                    if "#EXT-X-KEY" in text and "METHOD=NONE" not in text:
                        print("[看剧AI] 检测到加密 HLS，交外部解析器")
                        return {"parse": 1, "url": url, "header": hdrs}
                    # master playlist：主动选变体
                    if "#EXT-X-STREAM-INF" in text:
                        variant = self._pick_variant(text, url)
                        if variant:
                            final_url = variant
                            print("[看剧AI] master→变体: %s" % variant[:120])
            except Exception as e:
                print("[看剧AI] m3u8 预处理失败: %s" % e)

        direct = bool(re.search(r'\.(m3u8|mp4|flv|mkv)(\?|$)', final_url, re.I))
        return {
            "parse": 0 if direct else 1,
            "url": final_url,
            "header": hdrs,
        }

    def playerContent(self, flag, id, vipFlags=None):
        hdrs = self._play_headers()
        tok = str(id or "").strip()

        if not tok:
            return {"parse": 1, "url": "", "header": hdrs}

        # 情形1：id 本身就是直链
        if tok.startswith("http") and re.search(
                r'\.(m3u8|mp4|flv|mkv)(\?|$)', tok, re.I):
            return self._finalize(tok, hdrs)

        # 情形2：请求 resolve 拿线路
        rj = self._req("GET", "/v1/playback/resolve/%s" % tok)
        lines = rj.get("line_options") or []

        def resolve_line(ticket):
            rj2 = self._req("POST", "/v1/playback/resolve-line",
                            {"ticket": ticket})
            return ((rj2.get("line") or {}).get("url") or "").strip()

        def pick(cands):
            for lo in cands:
                u = (lo.get("url") or "").strip()
                if u.startswith("resolve://"):
                    u = resolve_line(u[10:])
                if u.startswith("http"):
                    return u
            return ""

        ordered = []
        if flag:
            ordered += [lo for lo in lines
                        if (lo.get("provider_name") or "") == str(flag)]
        ordered += [lo for lo in lines
                    if lo.get("url_kind") == "m3u8" and lo.get("resolved")]
        ordered += lines
        url = pick(ordered)

        # 情形3：兜底 YJ m3u8
        if not url:
            murl = YJ_M3U8 % tok
            try:
                r = requests.get(murl, headers=hdrs, timeout=8)
                if r.status_code == 200 and "#EXTM3U" in r.text:
                    url = murl
            except Exception:
                pass

        if not url:
            return {"parse": 1, "url": "", "header": hdrs}

        return self._finalize(url, hdrs)

    def localProxy(self, param):
        return None