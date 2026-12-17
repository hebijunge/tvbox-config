# -*- coding: utf-8 -*-
"""
Empflix TVBox Python 源 (在线源写法, 2026-12-17 recon+实测)
实测: www.empflix.com SSR; /categories 68栏, 过滤 teens/voyeur/upskirt/flashing/celebrity 后63栏
 +精选/最新/高分=66栏; 精选 /featured[/N], 最新 /new[/N], 高分 /toprated[/N],
 分类 /<slug>-porn 第1页, /<slug>-porn/featured/N 翻页(站内分页链接实测, /<slug>/2 非同序勿用);
 搜索 /search?what=词&page=N; 卡片 div[data-vid] a.thumb + img(data-src优先,真jpg) + 时长/清晰度;
 详情 /<cat>-porn/<slug>/video<id> 内 <source src="...-1080p/720p/480p.mp4?secure=签名"> 多清晰度,
 签名时效播放时现取, 优先720p(手机流畅)无则最高档。站慢(冷启动5-9s), 用Session复用连接压到1.5-4s。
 未成年/偷拍/乱伦分类不设栏+标题过滤(teen/student/step/incest/18yo等); 首页快照秒开+后台刷新; 手机规格5s/12s。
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

HOST = "https://www.empflix.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school|student|incest|step|"
                 r"daughter|sister|brother|babysitter|hidden|spy|voyeur|upskirt|leaked|"
                 r"rape|forced|sleeping|passed out|drunk|\b1[0-9]\s*(yo|years?\s*old)\b|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('amateur-porn', 'Amateur'), ('anal-porn', 'Anal'), ('arab-porn', 'Arab Sex'), ('asian-porn', 'Asian'), ('ass-porn', 'Ass'), ('babe-porn', 'Babes'), ('bbw-porn', 'BBW'), ('bigboobs-porn', 'Big Boobs'), ('bigcock-porn', 'Big Cock'), ('bizarre-porn', 'Bizarre'), ('blonde-porn', 'Blonde'), ('blowjobs-porn', 'Blowjobs & Oral Sex'), ('brunette-porn', 'Brunette'), ('cartoon-porn', 'Cartoon Sex'), ('classic-porn', 'Classic'), ('clubchix-porn', 'Club Chix'), ('creampie-porn', 'Creampie'), ('cumshots-porn', 'Cumshots'), ('dp-porn', 'Double Penetration'), ('ebony-porn', 'Ebony'), ('euro-porn', 'Euro Porn'), ('extreme-porn', 'Extreme'), ('facial-porn', 'Facial Cum Shots'), ('fat-porn', 'Fat'), ('fetish-porn', 'Fetish Sex'), ('fisting-porn', 'Fisting'), ('foot-porn', 'Foot Fetish'), ('funny-porn', 'Funny'), ('gangbang-porn', 'Gang Bang'), ('gay-porn', 'Gay/Bi-Male'), ('german-porn', 'German Porn'), ('gothic-porn', 'Gothic'), ('granny-porn', 'Granny'), ('groupsex-porn', 'Group Sex'), ('hairy-porn', 'Hairy'), ('hardcore-porn', 'Hardcore Porn'), ('hentai-porn', 'Hentai'), ('homemade-porn', 'Home made'), ('indian-porn', 'Indian'), ('insertions-porn', 'Insertions'), ('interracial-porn', 'Interracial'), ('japanese-porn', 'Japanese porn'), ('latinas-porn', 'Latinas'), ('lesbian-porn', 'Lesbian'), ('mature-porn', 'Mature'), ('milf-porn', 'MILF'), ('petite-porn', 'Petite'), ('piss-porn', 'Piss'), ('pornstars-porn', 'Porn Stars'), ('pov-porn', 'POV'), ('pregnant-porn', 'Pregnant'), ('outdoor-porn', 'Public / Out Door'), ('redhead-porn', 'Redhead'), ('toys-porn', 'Sex Toys'), ('shemale-porn', 'Shemale/Trans'), ('softcore-porn', 'Softcore'), ('solo-porn', 'Solo'), ('spanking-porn', 'Spanking'), ('squirting-porn', 'Squirting'), ('storyline-porn', 'Storyline'), ('swingers-porn', 'Swingers'), ('dogging-porn', 'UK Dogging'), ('vr-porn', 'VR Porn')]
SNAP_B64 = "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"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
                self._sess.headers.update(self.headers)
            except Exception:
                self._sess = None
    def getName(self): return "[瑟]Empflix"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
            if self._sess is not None:
                self._sess.headers.update(self.headers)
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
                if self._sess is not None:
                    r = self._sess.get(url, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                elif requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if "data-vid=" not in text:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<div data-vid="(\d+)"[^>]*class="col-xs-6.*?(?=<div data-vid=|pagination)', page, re.S):
            b = m.group(0)
            a = re.search(r'class="thumb[^"]*" href="(?:https://www\.empflix\.com)?(/[^"]+/video\d+)"', b)
            if not a or a.group(1) in seen: continue
            seen.add(a.group(1))
            img = re.search(r'<img[^>]*?(?:data-src|src)="(https://[^"]+)"[^>]*alt="([^"]*)"', b)
            name = html.unescape(img.group(2)).strip() if img else a.group(1)
            if BAD.search(name): continue
            dur = re.search(r'video-duration">([^<]+)<', b)
            q = re.search(r'max-quality">([^<]+)<', b)
            rem = " ".join(x for x in [(q.group(1).strip() if q else ""),
                                        (dur.group(1).strip() if dur else "")] if x)
            out.append({"vod_id": a.group(1), "vod_name": name,
                        "vod_pic": html.unescape(img.group(1)) if img else "",
                        "vod_remarks": rem})
        return out

    def _classes(self):
        return ([{"type_id": "featured", "type_name": "精选"},
                 {"type_id": "new", "type_name": "最新"},
                 {"type_id": "toprated", "type_name": "高分"}] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS])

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
            try: self._get("/featured")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/featured", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        tid = str(tid)
        if tid in ("featured", "new", "toprated"):
            path = "/%s" % tid if pg <= 1 else "/%s/%d" % (tid, pg)
        elif tid.startswith("cat:"):
            slug = urllib.parse.quote(tid[4:])
            path = "/%s" % slug if pg <= 1 else "/%s/featured/%d" % (slug, pg)
        else:
            path = "/featured" if pg <= 1 else "/featured/%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容(过滤后为空)")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _sources(self, page):
        out = []
        for u in re.findall(r'<source[^>]+src="([^"]+\.mp4[^"]*)"', page):
            u = html.unescape(u)
            q = re.search(r"-(\d+)p\.mp4", u)
            out.append((int(q.group(1)) if q else 0, u))
        return sorted(out, reverse=True)

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(vid, time.time() + 12)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            tit = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(tit.group(1)).strip() if tit else vid
            srcs = self._sources(page)
            quals = "/".join("%dp" % q for q, _ in srcs if q)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": html.unescape(pic.group(1)) if pic else "",
                   "vod_remarks": quals,
                   "vod_play_from": "Empflix",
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
                              "vod_play_from": "Empflix", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search?what=%s&page=%d" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._get(id, time.time() + 12)
            srcs = self._sources(page)
            if not srcs: raise IOError("无播放地址")
            url = next((u for q, u in srcs if q == 720), srcs[0][1])
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
