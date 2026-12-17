# -*- coding: utf-8 -*-
"""
ThisVid TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
原定 HQporner 本机 403 打不开, 按候选换 ThisVid (thisvid.com, KVS 系服务端渲染)。
实测: /latest-updates/ 最新 /most-popular/ 热门 /top-rated/ 高分, 翻页 /<栏>/<页>/;
 分类 /categories/<slug>/[<页>/] 共75栏, 过滤 teens/twinks/flashing 后72栏+3固定=75栏;
 搜索 /search/?q=词, 翻页 /search/<页>/?q=词;
 卡片 a.tumbpu (href=/videos/<slug>/, title, img data-original 封面, span.duration/quality);
 详情 flashvars video_url=HQ mp4 直链(get_file 带 v-acctoken 时效, 播放时现取),
 video_alt_url=240p; 私密视频无直链时显示原因。
未成年/偷拍/乱伦等分类与标题过滤; 首页快照秒开+后台刷新; 手机规格移动UA/5s单请求/12s总时限。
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
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://thisvid.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|twink|incest|stepmom|stepdad|"
                 r"stepsis|stepbro|daughter|sister|brother|babysitter|hidden cam|spy cam|voyeur|"
                 r"upskirt|flashing|rape|forced|sleeping|passed out|drunk|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('3d', '3D'), ('amateurs', 'Amateur'), ('amputee', 'Amputee'), ('anal', 'Anal'), ('asian', 'Asian'), ('bdsm', 'BDSM'), ('big-women', 'Big Women'), ('bisexual', 'Bisexual'), ('bizarre', 'Bizarre'), ('black-and-ebony', 'Black and Ebony'), ('blowjob', 'Blowjob'), ('celebrity', 'Celebrity'), ('creampie', 'Creampie'), ('deepthroat', 'Deepthroat'), ('farting', 'Farting'), ('femdom', 'Femdom'), ('fetish', 'Fetish'), ('fisting', 'Fisting'), ('fun', 'Fun'), ('gangbang', 'Gangbang'), ('girlfriends', 'Girlfriend'), ('group-sex', 'Group Sex'), ('handjob', 'Handjob'), ('hentai', 'Hentai'), ('interracial', 'Interracial'), ('japanese', 'Japanese'), ('latina', 'Latina'), ('lesbian', 'Lesbian'), ('male', 'Male'), ('mature', 'Mature'), ('nudism', 'Nudism'), ('other', 'Other'), ('paraplegic', 'Paraplegic'), ('pissing', 'Pissing'), ('preggo-sex', 'Preggo Sex'), ('public', 'Public'), ('shemale', 'Shemale'), ('squirting', 'Squirting'), ('toilet', 'Toilet'), ('wetting', 'Wetting'), ('ai-generated', 'AI Generated'), ('gay', 'Gay'), ('3d-gay', 'Gay 3D & Toons'), ('gay-asian', 'Gay Asian'), ('gay-bareback', 'Gay Bareback'), ('gay-bdsm', 'Gay BDSM'), ('gay-bear', 'Gay Bear'), ('gay-big-cock', 'Gay Big Cock'), ('gay-bizarre', 'Gay Bizarre'), ('gay-black-men', 'Gay Black Men'), ('gay-blowjob', 'Gay Blowjob'), ('gay-feet', 'Gay Feet'), ('gay-fetish', 'Gay Fetish'), ('gay-fisting', 'Gay Fisting'), ('gay-glory-hole', 'Gay Glory Hole'), ('gay-handjob', 'Gay Handjob'), ('gay-indian', 'Gay Indian'), ('gay-interracial', 'Gay Interracial'), ('gay-massage', 'Gay Massage'), ('gay-mature', 'Gay Mature'), ('gay-muscle-men', 'Gay Muscle Men'), ('gay-orgy', 'Gay Orgy'), ('male-pissing', 'Gay Pissing'), ('gay-smoking', 'Gay Smoking'), ('gay-spanking', 'Gay Spanking'), ('male-butts', 'Male Butts'), ('male-farting', 'Male Farting'), ('male-humping', 'Male Humping'), ('male-verbal', 'Male Verbal'), ('penis-pumping', 'Penis Pumping'), ('crossdresser', 'Sissy Crossdresser'), ('str8-guys', 'Str8 Guys')]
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
    def getName(self): return "ThisVid"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)([/?]|$)", url or "", re.I))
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
                if "tumbpu" not in text and "/videos/" not in path:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        pat = r'<a href="https://thisvid\.com(/videos/[a-z0-9-]+/)" title="([^"]*)" class="tumbpu">(.*?)</a>'
        for m in re.finditer(pat, page, re.S):
            vid = m.group(1)
            name = html.unescape(m.group(2)).strip()
            b = m.group(3)
            if vid in seen or not name or BAD.search(name): continue
            seen.add(vid)
            img = re.search(r'data-original="([^"]+)"', b)
            pic = img.group(1) if img else ""
            if pic.startswith("//"): pic = "https:" + pic
            dur = re.search(r'class="duration">([^<]+)<', b)
            hd = "HD " if 'class="quality"' in b else ""
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": (hd + (dur.group(1).strip() if dur else "")).strip()})
        return out

    def _classes(self):
        return ([{"type_id": "latest-updates", "type_name": "最新"},
                 {"type_id": "most-popular", "type_name": "热门"},
                 {"type_id": "top-rated", "type_name": "高分"}] +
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
            try: self._get("/latest-updates/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/latest-updates/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        tid = str(tid or "latest-updates")
        if tid.startswith("cat:"):
            base = "/categories/%s/" % urllib.parse.quote(tid[4:])
        elif tid in ("latest-updates", "most-popular", "top-rated"):
            base = "/%s/" % tid
        else:
            base = "/latest-updates/"
        path = base if pg == 1 else base + "%d/" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _play_urls(self, page):
        urls = {}
        for key, label in (("video_url", "HQ"), ("video_alt_url", "240p")):
            m = re.search(key + r"\s*:\s*'([^']+)'", page)
            if m and ".mp4" in m.group(1):
                urls[label] = html.unescape(m.group(1))
        return urls

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "")
        try:
            page = self._get(vid, time.time() + 12)
            t = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(t.group(1)).strip() if t else vid
            if BAD.search(name): raise IOError("内容已过滤")
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            urls = self._play_urls(page)
            if urls:
                lines = list(urls.keys())
                vod = {"vod_id": vid, "vod_name": name,
                       "vod_pic": pic.group(1) if pic else "",
                       "vod_remarks": "/".join(lines),
                       "vod_play_from": "$$$".join(lines),
                       "vod_play_url": "$$$".join("播放$" + vid for _ in lines),
                       "vod_content": name}
            else:
                vod = {"vod_id": vid, "vod_name": name,
                       "vod_pic": pic.group(1) if pic else "",
                       "vod_remarks": "私密视频需登录",
                       "vod_play_from": "ThisVid",
                       "vod_play_url": "播放$" + vid,
                       "vod_content": name}
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "ThisVid", "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        try:
            q = urllib.parse.quote(str(key or ""))
            path = "/search/?q=%s" % q if pg == 1 else "/search/%d/?q=%s" % (pg, q)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0),
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        vid = id[0] if isinstance(id, (list, tuple)) else id
        vid = str(vid or "")
        try:
            page = self._get(vid, time.time() + 12)
            urls = self._play_urls(page)
            if not urls: raise IOError("私密视频需登录或无播放地址")
            url = urls.get(str(flag)) or urls.get("HQ") or list(urls.values())[0]
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + vid}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + vid,
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
