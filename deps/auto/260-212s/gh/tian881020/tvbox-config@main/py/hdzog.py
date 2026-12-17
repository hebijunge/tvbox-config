# -*- coding: utf-8 -*-
"""
HDZog HD源 hdzog.py (在线源写法, 2026-12-17 recon侦查+实测)
实测: hdzog.com 为 Vue CSR 空壳, 数据走 JSON API(与同系站相同接口形态):
 列表 /api/json/videos2/14400/str/<sort>/60/<section>.<object>.<page>.hd...json
   sort=latest-updates/most-popular/most-viewed/top-rated/longest/most-commented;
   分类 section=categories,object=<dir>(官方分类API /api/json/categories/14400/str.all.en.json
   共201类, 排除 teen/old-and-young/step-fantasy/voyeur/upskirt/teacher/babysitters/
   college/hanging/emo 后191类+6榜单=197栏); type=hd, 样本多为1280x720;
 搜索 /api/videos2.php?params=14400/str/relevance/60/search..<page>.hd..&s=<词>;
 详情 /api/json/video/0/<id向下取整百万>/<十万>/<id>.jsond (thumb封面真图);
 相关 /api/json/videos_related2/432000/20/<同上>/<id>.all.1.json (详情第二线路);
 播放 /api/videofile.php?video_id=<id>&lifetime=864000 返回[{format,video_url}],
   video_url 为 base164 编码(字母表含西里尔АВСЕМ), 解码得 /get_file/...mp4/?d=&br=&ti=
   签名直链, Range探活206 video/mp4, 播放时现取不缓存地址。
封面 tn.hdzog.com 真图jpeg 200。单请求本机约3s, 故5s单请求失败在12s总时限内重试。
未成年/偷拍/乱伦/强奸分类不设栏, 含这些分类的视频与违规标题一并过滤, 搜索违规词拦截。
首页快照秒开+后台刷新; Redmi Turbo 3移动UA; 5s单请求/12s总时限; 失败显示原因不缓存。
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

HOST = "https://hdzog.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|college|"
                 r"cheerleader|babysitter|teacher|daughter|sister|brother|\bsons?\b|\bsis\b|\bbro\b|"
                 r"step|incest|family|\bmoms?\b|mother|\bdad\b|daddy|uncle|aunt|cousin|taboo|"
                 r"voyeur|hidden|spy ?cam|upskirt|rape|forced|non-?consensual|sleeping|"
                 r"passed out|drunk|unconscious|barely legal|"
                 r"\b1[0-7]\s*(yo|years? old)\b|萝莉|少女|学生|乱伦|偷拍|偷窥|未成年|强奸", re.I)
# 不设栏且按成员过滤整片的分类
DROP_CATS = {'teen', 'old-and-young', 'step-fantasy', 'voyeur', 'upskirt',
             'teacher', 'babysitters', 'college', 'hanging', 'emo'}
CATS = [('latest', '最新HD'), ('popular', '热门HD'), ('viewed', '最多观看HD'), ('rated', '最高评分HD'), ('longest', '最长HD'), ('commented', '最多评论HD'), ('cat:hd', 'HD'), ('cat:big-tits', 'Big Tits'), ('cat:brunette', 'Brunette'), ('cat:milf', 'MILF'), ('cat:blonde', 'Blonde'), ('cat:big-ass', 'Big Ass'), ('cat:big-cocks', 'Big Cock'), ('cat:cumshots', 'Cumshot'), ('cat:doggy-style', 'Doggystyle'), ('cat:deep-throat', 'Deepthroat'), ('cat:couple', 'Couple'), ('cat:amateur', 'Amateur'), ('cat:blowjob', 'Blowjob'), ('cat:anal', 'Anal'), ('cat:tattoos', 'Tattoo'), ('cat:pov', 'POV'), ('cat:hairy', 'Hairy'), ('cat:cunnilingus', 'Cunnilingus'), ('cat:handjob', 'Handjob'), ('cat:fetish', 'Fetish'), ('cat:stockings', 'Stockings'), ('cat:interracial', 'Interracial'), ('cat:toys', 'Toys'), ('cat:facial', 'Facial'), ('cat:creampie', 'Creampie'), ('cat:threesome', 'Threesome'), ('cat:mature', 'Mature'), ('cat:american', 'American'), ('cat:outdoor', 'Outdoor'), ('cat:ebony', 'Ebony'), ('cat:lingerie', 'Lingerie'), ('cat:group-sex', 'Group sex'), ('cat:hardcore', 'Hardcore'), ('cat:bbw', 'BBW'), ('cat:cowgirl', 'Cowgirl'), ('cat:lesbian', 'Lesbian'), ('cat:redhead', 'Red Head'), ('cat:solo', 'Solo Female'), ('cat:pornstars', 'Pornstar'), ('cat:small-tits', 'Small Tits'), ('cat:dp', 'Double Penetration'), ('cat:face-sitting', 'Face Sitting'), ('cat:bdsm', 'BDSM'), ('cat:babes', 'Babe'), ('cat:latina', 'Latina'), ('cat:masturbation', 'Masturbation'), ('cat:gangbang', 'Gangbang'), ('cat:fingering', 'Fingering'), ('cat:compilation', 'Compilation'), ('cat:bondage', 'Bondage'), ('cat:casting', 'Casting'), ('cat:female-orgasm', 'Female Orgasm'), ('cat:massage', 'Massage'), ('cat:cum-in-mouth', 'Cum In Mouth'), ('cat:office', 'Office'), ('cat:shaved', 'Shaved'), ('cat:oiled', 'Oiled'), ('cat:piercing', 'Piercing'), ('cat:grannies', 'Granny'), ('cat:german', 'German'), ('cat:skinny', 'Skinny'), ('cat:russian', 'Russian'), ('cat:foot-fetish', 'Foot Fetish'), ('cat:united', 'British'), ('cat:swallow', 'Swallow Cum'), ('cat:femdom', 'Femdom'), ('cat:public', 'Public'), ('cat:gym', 'Gym'), ('cat:french', 'French'), ('cat:european', 'European'), ('cat:device-bondage', 'Device Bondage'), ('cat:high-heels', 'High Heels'), ('cat:cuckold', 'Cuckold'), ('cat:webcams', 'Webcam'), ('cat:strapon', 'Strapon'), ('cat:sports', 'Sports'), ('cat:beach', 'Beach'), ('cat:squirting', 'Squirt'), ('cat:rimming', 'Rimming'), ('cat:pissing', 'Pissing'), ('cat:exhibitionism', 'Exhibitionism'), ('cat:arab', 'Arab'), ('cat:uniform', 'Uniform'), ('cat:fisting', 'Fisting'), ('cat:party', 'Party'), ('cat:asian', 'Asian'), ('cat:close-up', 'Close-up'), ('cat:muscular-man', 'Muscular Man'), ('cat:69-pose', '69 pose'), ('cat:latex', 'Latex'), ('cat:brazil', 'Brazilian'), ('cat:pregnant', 'Pregnant'), ('cat:celebrities', 'Celebrity'), ('cat:bathrooms', 'Bathrooms'), ('cat:hotel', 'Hotel'), ('cat:striptease', 'Striptease'), ('cat:gaping', 'Gaping'), ('cat:gagging', 'Gagging'), ('cat:czech', 'Czech'), ('cat:gags', 'Gags'), ('cat:spanking', 'Spanking'), ('cat:japanese', 'Japanese'), ('cat:bukkake', 'Bukkake'), ('cat:bikini', 'Bikini'), ('cat:ass-to-mouth', 'Ass to Mouth'), ('cat:humiliation', 'Humiliation'), ('cat:vintage', 'Vintage'), ('cat:fishnet', 'Fishnet'), ('cat:onlyfans', 'Onlyfans'), ('cat:domination', 'Domination'), ('cat:shower', 'Shower'), ('cat:smoking', 'Smoking'), ('cat:secretary', 'Secretary'), ('cat:footjob', 'Footjob'), ('cat:handcuffs', 'Handcuffs'), ('cat:glory-hole', 'Glory Hole'), ('cat:swingers', 'Swingers'), ('cat:softcore', 'Softcore'), ('cat:mistress', 'Mistress'), ('cat:lactating', 'Lactating'), ('cat:funny', 'Funny'), ('cat:car', 'Car'), ('cat:italy', 'Italian'), ('cat:bisexual', 'Bisexual Male'), ('cat:titty-fucking', 'Titty Fucking'), ('cat:nipples', 'Nipples'), ('cat:medical', 'Medical'), ('cat:toilet', 'Toilet'), ('cat:boots', 'Boots'), ('cat:spain', 'Spanish'), ('cat:colombian', 'Colombian'), ('cat:cosplay', 'Cosplay'), ('cat:african', 'African'), ('cat:behind-the-scenes', 'Behind The Scenes'), ('cat:whipping', 'Whipping'), ('cat:canadian', 'Canadian'), ('cat:pegging', 'Pegging'), ('cat:mask', 'Mask'), ('cat:jav-uncensored', 'JAV Uncensored'), ('cat:wrestling', 'Wrestling'), ('cat:fuck-machine', 'Fuck Machine'), ('cat:natural-tits', 'Natural Tits'), ('cat:military', 'Military'), ('cat:shibari-bondage', 'Shibari Bondage'), ('cat:leggings', 'Leggings'), ('cat:maid', 'Maid'), ('cat:romanian', 'Romanian'), ('cat:australian', 'Australian'), ('cat:ukrainian', 'Ukrainian'), ('cat:armenian', 'Armenian'), ('cat:ballbusting', 'Ballbusting'), ('cat:iranian', 'Iranian'), ('cat:cfnm', 'CFNM'), ('cat:romantic', 'Romantic'), ('cat:thai', 'Thai'), ('cat:submissive', 'Submissive'), ('cat:greek', 'Greek'), ('cat:hogtied', 'Hogtied'), ('cat:jav-censored', 'JAV Censored'), ('cat:lebanese', 'Lebanese'), ('cat:austrian', 'Austrian'), ('cat:estonian', 'Estonian'), ('cat:venezuelan', 'Venezuelan'), ('cat:cuba', 'Cuban'), ('cat:egyptian', 'Egyptian'), ('cat:jewish', 'Jewish'), ('cat:pakistani', 'Pakistani'), ('cat:spandex', 'Spandex'), ('cat:belgian', 'Belgian'), ('cat:indonesian', 'Indonesian'), ('cat:nigerian', 'Nigerian'), ('cat:azeri', 'Azeri'), ('cat:moroccan', 'Moroccan'), ('cat:algerian', 'Algerian'), ('cat:chilean', 'Chilean'), ('cat:norwegian', 'Norwegian'), ('cat:south-african', 'South African'), ('cat:swiss', 'Swiss'), ('cat:slovakian', 'Slovakian'), ('cat:peruvian', 'Peruvian'), ('cat:latvian', 'Latvian'), ('cat:irish', 'Irish'), ('cat:puerto-rican', 'Puerto Rican'), ('cat:finnish', 'Finnish'), ('cat:albanian', 'Albanian'), ('cat:indian', 'Indian'), ('cat:malaysian', 'Malaysian'), ('cat:bangladeshi', 'Bangladeshi'), ('cat:jamaican', 'Jamaican'), ('cat:sri-lankan', 'Sri Lankan'), ('cat:israeli', 'Israeli')]
ALPHA = 'АВСDЕFGHIJKLМNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,~'
SNAP_B64 = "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"
COUNT = 60  # 多抓, 过滤后截36条补足列表
SORTS = {"latest": "latest-updates", "popular": "most-popular",
         "viewed": "most-viewed", "rated": "top-rated",
         "longest": "longest", "commented": "most-commented"}


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None

    def getName(self):
        return "HDZog"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$|/)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    def destroy(self):
        pass

    # ---------- 网络: 5s 单请求, 12s 总时限由 deadline 控制, 失败不缓存 ----------
    def _get_json(self, path, deadline=None, cache=True):
        url = path if path.startswith("http") else self.host + path
        if cache:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < 300:
                return hit[1]
        last = None
        for _ in range(3):
            if deadline and time.time() > deadline:
                break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        if resp.status != 200:
                            raise IOError("HTTP %s" % resp.status)
                        text = resp.read().decode("utf-8", "ignore")
                if not text.strip():
                    raise IOError("空响应")
                data = json.loads(text)
                if isinstance(data, dict) and data.get("error"):
                    raise IOError(str(data.get("code") or "接口错误"))
                if cache:
                    self._cache[url] = (time.time(), data)
                return data
            except Exception as e:
                last = e
        raise last or IOError("请求超时(12s总时限)")

    def _cards(self, videos):
        out, seen = [], set()
        for v in videos or []:
            vid = str(v.get("video_id") or "")
            name = html.unescape(v.get("title") or "").strip()
            if not vid or vid in seen or not name:
                continue
            seen.add(vid)
            if BAD.search(name):
                continue
            dirs = [p.split("|")[0] for p in (v.get("categories_data") or "").split(",")
                    if "|" in p]
            if DROP_CATS.intersection(dirs):
                continue
            remarks = (v.get("duration") or "")
            if v.get("file_dimensions"):
                remarks = (remarks + " " + v["file_dimensions"]).strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("scr") or v.get("thumb") or "",
                        "vod_remarks": remarks})
        return out

    def _fail(self, pg, e):
        msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
        return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                "list": [{"vod_id": "no_data", "vod_name": msg,
                          "vod_pic": "", "vod_remarks": "点返回重试"}]}

    def _page(self, cards, pg):
        return {"page": pg, "pagecount": pg + 1 if cards else pg,
                "limit": len(cards) or 1, "total": 99999, "list": cards}

    def _list_path(self, tid, pg):
        tid = str(tid or "latest")
        if tid.startswith("cat:"):
            return ("/api/json/videos2/14400/str/latest-updates/%d/categories.%s.%d.hd...json"
                    % (COUNT, urllib.parse.quote(tid[4:]), pg))
        sort = SORTS.get(tid, "latest-updates")
        return ("/api/json/videos2/14400/str/%s/%d/..%d.hd...json"
                % (sort, COUNT, pg))

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = []
        return self._snap

    def _refresh_home(self):
        try:
            data = self._get_json(self._list_path("latest", 1),
                                  deadline=time.time() + 12)
            cards = self._cards(data.get("videos"))
            if cards:
                self._snap = cards[:36]
        except Exception:
            pass

    def homeContent(self, filter=None):
        threading.Thread(target=self._refresh_home, daemon=True).start()
        return {"class": [{"type_id": k, "type_name": v} for k, v in CATS],
                "filters": {}, "list": self._snapshot()}

    def homeVideoContent(self):
        return {"list": self._snapshot()}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "latest")
        try:
            if tid.startswith("cat:") and (tid[4:] in DROP_CATS or BAD.search(tid[4:])):
                raise IOError("该分类已过滤")
            data = self._get_json(self._list_path(tid, pg),
                                  deadline=time.time() + 12)
            cards = self._cards(data.get("videos"))[:36]
            if not cards:
                raise IOError("列表为空(可能被站点拦截)")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        try:
            if not str(key or "").strip():
                raise IOError("搜索词为空")
            if BAD.search(str(key)):
                raise IOError("该搜索词已过滤")
            path = ("/api/videos2.php?params=14400/str/relevance/%d/search..%d.hd..&s=%s"
                    % (COUNT, pg, urllib.parse.quote(str(key).strip())))
            data = self._get_json(path, deadline=time.time() + 12)
            cards = self._cards(data.get("videos"))[:36]
            if not cards:
                raise IOError("无搜索结果")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    # ---------- 详情/播放 ----------
    def _buckets(self, vid):
        n = int(vid)
        return "%d/%d" % (n // 1000000 * 1000000, n // 1000 * 1000)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        deadline = time.time() + 12
        try:
            if not vid:
                raise IOError("id为空")
            data = self._get_json("/api/json/video/0/%s/%s.jsond"
                                  % (self._buckets(vid), vid), deadline)
            v = data.get("video") or {}
            name = html.unescape(v.get("title") or "").strip() or vid
            if BAD.search(name):
                raise IOError("该内容已过滤")
            cat_dirs = [c.get("dir") for c in (v.get("categories") or {}).values()
                        if isinstance(c, dict)]
            if DROP_CATS.intersection(cat_dirs):
                raise IOError("该内容已过滤")
            rel = []
            try:
                rdata = self._get_json(
                    "/api/json/videos_related2/432000/20/%s/%s.all.1.json"
                    % (self._buckets(vid), vid), deadline)
                rel = [c for c in self._cards(rdata.get("videos"))
                       if c["vod_id"] != vid][:12]
            except Exception:
                rel = []
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": v.get("thumb") or "",
                   "vod_remarks": v.get("duration") or "HD",
                   "vod_content": name,
                   "vod_play_from": "HDZog",
                   "vod_play_url": "播放$" + vid}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                               c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
            return {"list": [{"vod_id": vid or "no_data", "vod_name": msg,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_play_from": "HDZog",
                              "vod_play_url": "播放$" + (vid or "no_data")}]}

    def _decode164(self, t):
        t = re.sub(r"[^АВСЕМA-Za-z0-9\.\,\~]", "", t or "")
        out, s = "", 0
        while s + 4 <= len(t):
            o, n, i, r = (ALPHA.index(t[s]), ALPHA.index(t[s + 1]),
                          ALPHA.index(t[s + 2]), ALPHA.index(t[s + 3]))
            s += 4
            out += chr((o << 2) | (n >> 4))
            if i != 64:
                out += chr(((15 & n) << 4) | (i >> 2))
            if r != 64:
                out += chr(((3 & i) << 6) | r)
        return urllib.parse.unquote(out)

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        deadline = time.time() + 12
        try:
            if not vid:
                raise IOError("id为空")
            data = self._get_json(
                "/api/videofile.php?video_id=%s&lifetime=864000" % vid,
                deadline, cache=False)
            items = [x for x in (data or [])
                     if isinstance(x, dict) and x.get("video_url")]
            if not items:
                raise IOError("无可用播放地址")
            def rank(x):
                f = str(x.get("format") or "").lower()
                for key, val in (("2160", 2160), ("4k", 2160), ("1080", 1080),
                                 ("hq", 720), ("720", 720), ("480", 480),
                                 ("360", 360)):
                    if key in f:
                        return val
                return 0
            url = self._decode164(max(items, key=rank)["video_url"])
            if url.startswith("/"):
                url = self.host + url
            if not url.startswith("http"):
                raise IOError("播放地址异常")
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/videos/" + (vid or "") + "/",
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "msg": "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)}
