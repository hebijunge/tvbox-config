# -*- coding: utf-8 -*-
"""
DrTuber TVBox Python 源 v1 (在线源写法, 2026-12-17 侦查)
实测: drtuber.com 跳 m.drtuber.com(移动站, SSR); 首页 / 第2页起 /2; 分类 /categories 共102栏
 (过滤 teen/college/hidden-cams/voyeur/upskirt/old-young/uniform 后95栏+最新/HD/4K);
 分类页 /categories/<slug>[/页码]; 卡片 a.th.wrap-better-content, 封面 img.b-lazy
 (g*.drtst.com/media/videos/tmb/<id>/320_240/N.jpg), 时长 .time_thumb;
 详情 /video/<id>/<slug>, poster 在 <video poster>, 播放链 /play/<id>?from=video_bottom
 页内 gcdn.drtuber.com/mp4/*.mp4?md5=&expire= 签名直链(播放时现取, 勿缓存地址);
 搜索表单 GET /search?search_query=词&search_type=videos(翻页参数未实测确认, 失败显示原因)。
 站点响应慢(首页实测约6.7s), 故首页快照秒开+后台刷新; 手机规格5s单请求/12s总时限。
 未成年/偷拍/乱伦分类不设+标题过滤(BAD)。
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

HOST = "https://m.drtuber.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|college|incest|"
                 r"stepmom|stepdad|stepsis|stepbro|stepmother|stepfather|stepsister|"
                 r"stepbrother|stepdaughter|stepson|daughter|sister|brother|babysitter|"
                 r"hidden|spy cam|voyeur|upskirt|rape|forced|sleeping|passed out|drunk|"
                 r"\byoung\b|萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('3d', '3D'), ('4k', '4K'), ('amateur', 'Amateur'), ('anal', 'Anal'), ('asian', 'Asian'), ('ass', 'Ass'), ('asslick', 'Asslick'), ('babe', 'Babe'), ('bbw', 'BBW'), ('bdsm', 'BDSM'), ('beach', 'Beach'), ('big-cocks', 'Big Cock'), ('big-boobs', 'Big Tits'), ('bisexual', 'Bisexual'), ('black-and-ebony', 'Black And Ebony'), ('blonde', 'Blonde'), ('blowjob', 'Blowjob'), ('brazilian', 'Brazilian'), ('british', 'British'), ('brunette', 'Brunette'), ('bukkake', 'Bukkake'), ('casting', 'Casting'), ('celebrity', 'Celebrity'), ('cfnm', 'CFNM'), ('chinese', 'Chinese'), ('close-up', 'Close-up'), ('creampie', 'Creampie'), ('cuckold', 'Cuckold'), ('cumshot', 'Cumshot'), ('czech', 'Czech'), ('doggystyle', 'Doggystyle'), ('double-penetration', 'Double Penetration'), ('erotic', 'Erotic'), ('european', 'European'), ('facial', 'Facial'), ('fat', 'Fat'), ('femdom', 'Femdom'), ('fetish', 'Fetish'), ('fingering', 'Fingering'), ('first-time', 'First time'), ('fisting', 'Fisting'), ('foot-fetish', 'Foot Fetish'), ('french', 'French'), ('funny', 'Funny'), ('gangbang', 'Gangbang'), ('gaping', 'Gaping'), ('german', 'German'), ('glory-hole', 'Glory hole'), ('granny', 'Granny'), ('group-sex', 'Group Sex'), ('hairy', 'Hairy'), ('handjob', 'Handjob'), ('hardcore', 'Hardcore'), ('hentai', 'Hentai'), ('indian', 'Indian'), ('interracial', 'Interracial'), ('italian', 'Italian'), ('japanese', 'Japanese'), ('korean', 'Korean'), ('latex', 'Latex'), ('latin', 'Latin'), ('lesbian', 'Lesbian'), ('lick', 'Lick'), ('lingerie', 'Lingerie'), ('massage', 'Massage'), ('masturbation', 'Masturbation'), ('mature', 'Mature'), ('milf', 'MILF'), ('nipples', 'Nipples'), ('nylon', 'Nylon'), ('outdoor', 'Outdoor'), ('panties', 'Panties'), ('pornstar', 'Pornstar'), ('pov', 'POV'), ('public', 'Public'), ('reality', 'Reality'), ('redhead', 'Redhead'), ('russian', 'Russian'), ('shower', 'Shower'), ('small-cocks', 'Small Cock'), ('small-tits', 'Small Tits'), ('softcore', 'Softcore'), ('solo', 'Solo'), ('spanking', 'Spanking'), ('squirting', 'Squirting'), ('stockings', 'Stockings'), ('strapon', 'Strapon'), ('striptease', 'Striptease'), ('swingers', 'Swingers'), ('thai', 'Thai'), ('threesome', 'Threesome'), ('titjob', 'Titjob'), ('toys', 'Toy'), ('vintage', 'Vintage'), ('webcam', 'Webcam')]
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
    def getName(self): return "DrTuber"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            remain = 5
            if deadline:
                remain = min(5, deadline - time.time())
                if remain <= 0.5: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=remain)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=remain) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if len(text) < 2000: raise IOError("页面过短")
                self._cache[url] = (time.time(), text)  # 成功才缓存
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<a href="(/video/\d+/[^"]+)" title="([^"]*)"[^>]*class="th wrap-better-content"[^>]*>(.*?)</a>', page, re.S):
            vid, block = m.group(1), m.group(3)
            if vid in seen: continue
            seen.add(vid)
            name = html.unescape(m.group(2)).strip()
            if not name or BAD.search(name): continue
            img = re.search(r'<img[^>]+src="([^"]+)"', block)
            dur = re.search(r'time_thumb">\s*<em>([^<]+)</em>', block)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": img.group(1) if img else "",
                        "vod_remarks": dur.group(1).strip() if dur else ""})
        return out

    def _classes(self):
        return ([{"type_id": "home", "type_name": "最新"},
                 {"type_id": "hd", "type_name": "HD"},
                 {"type_id": "4k", "type_name": "4K"}] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS])

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()
        def refresh():
            try: self._get("/", time.time() + 12)
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        if tid == "home": path = "/" if pg == 1 else "/%d" % pg
        elif tid in ("hd", "4k"): path = "/%s" % tid if pg == 1 else "/%s/%d" % (tid, pg)
        elif str(tid).startswith("cat:"):
            slug = urllib.parse.quote(str(tid)[4:])
            path = "/categories/%s" % slug if pg == 1 else "/categories/%s/%d" % (slug, pg)
        else: path = "/" if pg == 1 else "/%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容(可能被过滤或站慢)")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "")
        try:
            page = self._get(vid, time.time() + 12)
            t = re.search(r'class="watch_title">([^<]+)<', page) or re.search(r"<title>(.*?)</title>", page, re.S)
            name = html.unescape(re.sub(r"\s+", " ", t.group(1))).strip() if t else vid
            name = re.sub(r"\s+at DrTuber.*$", "", name, flags=re.I)
            pic = re.search(r'<video[^>]+poster="([^"]+)"', page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": "", "vod_play_from": "DrTuber",
                   "vod_play_url": "播放$" + vid, "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "DrTuber", "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search?search_query=%s&search_type=videos" % urllib.parse.quote(key)
            if pg > 1: path += "&page=%d" % pg
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}],
                    "page": pg, "pagecount": pg}

    def playerContent(self, flag, id, vipFlags=None):
        vid = id[0] if isinstance(id, (list, tuple)) else id
        vid = str(vid or "")
        m = re.search(r"/video/(\d+)", vid)
        try:
            if not m: raise IOError("id格式不对")
            page = self._get("/play/%s?from=video_bottom" % m.group(1), time.time() + 12)
            urls = [html.unescape(u) for u in
                    re.findall(r'https://[^"\']+\.mp4\?[^"\']+', page)]
            urls = [u for u in urls if "/tmb/" not in u]
            if not urls: raise IOError("播放页无直链")
            return {"parse": 0, "playUrl": "", "url": urls[0],
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + vid,
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
