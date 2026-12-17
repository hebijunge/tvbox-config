# -*- coding: utf-8 -*-
"""
XFreeHD新源 xfreehd.py (在线源写法, 2026-12-17 recon侦查+实测)
目标站 pornhd.com 与 fuq.com 均 Cloudflare 403 不可达, 按顺序换 xfreehd.com
 (www 跳 beta.xfreehd.com, SSR)。实测: 列表 /videos?o=mr|mv|tr|lg|bw|tf&page=N (30条/页),
 栏目 /videos/<slug>?page=N, 搜索 /search?search_query=<词>&search_type=videos&page=N
 (不带 search_type 返回404); 卡片 a.video-link>img[data-src](image.xfreehd.com真图)
 +duration-new时长+hd-text-icon HD标+video-title-new标题; 详情 /video/<id>/<slug>
 内 <source src=lb.xfreehd.com/*.mp4 title=SD|HD>, 取HD无则SD, 哈希每次现取。
未成年/偷拍/乱伦/强奸分类与标题过滤(不收 teen/college/old-young 栏目, 标题+slug双过滤);
首页快照秒开+后台刷新; 手机规格5s单请求/12s总时限, 失败显示加载失败不缓存。
"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://beta.xfreehd.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|incest|step\s?-?\s?(mom|dad|sis|bro|mother|father|sister|brother)|"
                 r"step-?fantasy|daughter|sister|brother|babysitter|hidden|spy ?cam|voyeur|rape|forced|"
                 r"sleeping|passed out|萝莉|少女|学生|乱伦|偷拍|未成年|强奸", re.I)
# (tid, 栏目名) tid: sort:<o>/cat:<slug>; slug均实测200有卡, teen/college/old-young已排除
CATS = [('sort:mr', '最新'), ('sort:mv', '热门'), ('sort:tr', '高评分'),
        ('sort:bw', '正在看'), ('sort:tf', '最多收藏'), ('sort:lg', '最长'),
        ('cat:japanese', '日本'), ('cat:asian', '亚洲'), ('cat:amateur', '素人'),
        ('cat:milf', '熟女'), ('cat:matures', 'Matures'), ('cat:lesbian', 'Lesbian'),
        ('cat:anal', 'Anal'), ('cat:big-tits', 'Big Tits'), ('cat:big-ass', 'Big Ass'),
        ('cat:small-tits', 'Small Tits'), ('cat:big-dick', 'Big Dick'), ('cat:pov', 'POV'),
        ('cat:creampie', 'Creampie'), ('cat:hardcore', 'Hardcore'), ('cat:blowjob', 'Blowjob'),
        ('cat:handjobs', 'Handjobs'), ('cat:facial', 'Facial'), ('cat:cumshots', 'Cumshots'),
        ('cat:threesome', 'Threesome'), ('cat:group-sex', 'Group Sex'), ('cat:gangbang', 'Gangbang'),
        ('cat:double-penetration', 'Double Penetration'), ('cat:interracial', 'Interracial'),
        ('cat:ebony', 'Ebony'), ('cat:latin', 'Latin'), ('cat:indian', 'Indian'),
        ('cat:french', 'French'), ('cat:german', 'German'), ('cat:russian', 'Russian'),
        ('cat:turkish', 'Turkish'), ('cat:blonde', 'Blonde'), ('cat:brunette', 'Brunette'),
        ('cat:red-head', 'Red Head'), ('cat:casting', 'Casting'), ('cat:pornstars', 'Pornstars'),
        ('cat:celebrity', 'Celebrity'), ('cat:solo', 'Solo'), ('cat:masturbation', 'Masturbation'),
        ('cat:striptease', 'Striptease'), ('cat:toys', 'Toys'), ('cat:fetish', 'Fetish'),
        ('cat:bondage', 'Bondage'), ('cat:outdoor', 'Outdoor'), ('cat:hentai', 'Hentai'),
        ('cat:vintage', 'Vintage')]
SNAP_B64 = "eJytV19v2zYQ/yoHP+wP4Its2XGcvsV23aydgSAJthVDYdAiLTEhRYGUmrhFv9Te9tpPtqPkZq4cS263CIhp8+5+v+Md704fO5FiznVewJ/vutBR0uV+/bHz3vCl5LTuBO8lFybo098gHAUx8gwTk2MsrUJuMDM27ZCu10iZFl4nPuEZkBB4IeAGdoUyGXmZJM8z9yIIpGaxOHlcWyESfhIZHWjBJatgXZDr1WD4hN4/ucviL4as0Mzee/KdYd91PnXhIO/TgHEunUkxl1pJ+khYjuzh/oFZjtpokeYY9vrDuicXlRrclmqAcEuKcFEpwqJU/Mkr/lxz7xmSfd3IMQyEwweZJ7gxRRoLiy4veJ3Qyxv4nWTgbSUDNzsyh6EHvWbs3hM258hSpg7BzmZwsbN9GHF43ojYPw/yRCBnqXQJrovonhulHGFzFNag39TM5cLWmdwmAmalGsy/qAGpwUtrgNRg8ZXad2cbMTyUbWHY7Ns4cA9C5Lgp7iU6YWXKMBa5w7X0MRMcc7MRvHTWu07LtTUaVyKR6V7Eb7wteEu24Ka0Ba/IFsy3trpw642VRzAvjcGcjMHkK2Pffwzjg8fQ72m4nDWexFlwrzGhqxIZK55NrDcLuNzuH5lZg1Hz6Y+eclmvD+byL5TLi/mxiO2OnnpQ7+ghRO/ksXDDVrihh4sTXK2iZ7BeXcJkMm0HCketQIOAYbFCi4KetbQu9xWUahOXz7t6AcUKLAh65l7cV04qUzN5rPeng+bwhoFTRZ5vUEu1piNPORXmGFeFk6lw7vPfe/enFIcFiVMUKnGY7Ik3HFNrPHrnwcrKPGfpBu9MkvpGI9I7s6GChrEV1Guoa/rjqnLEX3piUWc62dqA15UNqGwAg9IGzK664I10wVuBmpWGWjxudeA0iIiqRomKHoERGmrttLC7Ua8TnhI1DRIUPQKmYKjT08Luhr6d3rjfSq8XaKJnJRHyHFN8bKK1IFpWEpEFcUvh8dvonJ210gkDimhFoPx57xLcbiF/291tyPlhY873+v66R5QDOpPiuZFgWt9rLJ9t7g2DrFgpGWHGHmLUq89/1SGvyn24on1YTP7db7hEzR4O6pB717gGecS9bZxAwvMzSvkElaGcYjSIUGK55lxPQBlKqgvgPuvdNyb5uJnNKHAG15TbrInEjYE15TT7X7HH54EuXJ4pSmqHWsTMj15JkaEdDJGLSOgVVfywF45QKMeokNFAY1lWpB+EQlbQ7BzRWwQmQomUImgtXQujaAIq1zTbfKDfqbLFaj97F1voHx0sCNqPbwRNk/b1YAizLTh4cPrtJcF3qZGk9P96S4C+EwOYEoMuXHoKlCTWdunyeQ7lF1KdlyxoWqpodP/rZOSP7dBkdN5yxcIx9VUlIknBNo94x7ik3GaYCbsWETWLwlTdIk+Ih6O3jL0KU2rD3DzCD/B6q09eXlUWYFaYst/S+0rNQkObOG2l7SuDcxu0ZkP8MVKCJnHqvorxDdVkCje9Ru3fXFJZXpcqy+lWZfkrqSz/WFJ08mV4RP3YNol3n/4BRXSf3g=="

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "XFreeHD"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if len(text) < 3000 or ("video-link" not in text and "<source" not in text):
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<a class="video-link" href="https?://[^"/]+(/video/\d+/[^"]+)"(.*?)</a>', page, re.S):
            vid, b = m.group(1), m.group(2)
            if vid in seen: continue
            seen.add(vid)
            t = re.search(r'video-title-new[^>]*>([^<]+)</span>', b)
            name = html.unescape(t.group(1)).strip() if t else vid
            if BAD.search(name) or BAD.search(vid): continue
            img = re.search(r'data-src="([^"]+)"', b)
            dur = re.search(r'duration-new[^>]*>\s*([\dhms: ]+?)\s*</div>', b)
            rem = ((dur.group(1).strip() if dur else "") +
                   (" HD" if "hd-text-icon" in b else "")).strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": html.unescape(img.group(1)) if img else "",
                        "vod_remarks": rem})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get("/videos?o=mr")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/videos?o=mr", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _cat_path(self, tid, pg):
        tid = str(tid or "sort:mr")
        if tid.startswith("cat:"):
            base = "/videos/" + tid[4:]
            return base if pg <= 1 else base + "?page=" + str(pg)
        o = tid[5:] if tid.startswith("sort:") else "mr"
        p = "/videos?o=" + o
        return p if pg <= 1 else p + "&page=" + str(pg)

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        try:
            lst = self._cards(self._get(self._cat_path(tid, pg), time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(vid, time.time() + 12)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            tit = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(tit.group(1)).strip() if tit else vid
            full = re.search(r'<title>([^<]+)</title>', page)
            if BAD.search(name) or BAD.search(vid) or (full and BAD.search(full.group(1))):
                raise IOError("已过滤")
            srcs = re.findall(r'<source src="[^"]+" title="([^"]*)"', page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": html.unescape(pic.group(1)) if pic else "",
                   "vod_remarks": "HD" if "HD" in srcs else "SD",
                   "vod_play_from": "XFreeHD",
                   "vod_play_url": "播放$" + vid,
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "XFreeHD", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            p = ("/search?search_query=" + urllib.parse.quote(key) +
                 "&search_type=videos")
            if pg > 1: p += "&page=" + str(pg)
            lst = self._cards(self._get(p, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._get(id, time.time() + 12)
            srcs = re.findall(r'<source src="([^"]+)" title="([^"]*)"', page)
            if not srcs: raise IOError("无播放地址")
            srcs.sort(key=lambda s: 0 if s[1].upper() == "HD" else 1)
            return {"parse": 0, "playUrl": "", "url": html.unescape(srcs[0][0]),
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
