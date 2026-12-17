# -*- coding: utf-8 -*-
"""
PeekVids TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
实测: www.peekvids.com 服务端渲染; /categories 动态分类400个(过滤后347栏+最新/热门);
 /category/<slug>?page=N; 首页 /?page=N; Trending /Trending-Porn?page=N; 搜索 /videos?qry=词&page=N;
 卡片 div.card.video-item-, 封面 img.card-img-top, 时长 span.duration; 详情 /v/<slug>/<id> 内
 <source src="...master.m3u8?seclink=..."> 直链(HLS, 带签名时效, 播放时现取)。
 未成年/偷拍/乱伦等分类与标题过滤; 首页快照秒开+后台刷新; 手机规格5s/12s。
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

HOST = "https://www.peekvids.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|incest|stepmom|stepdad|stepsis|stepbro|"
                 r"daughter|sister|brother|babysitter|hidden cam|spy cam|voyeur|rape|forced|"
                 r"sleeping|passed out|drunk|萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('3d', '3D'), ('acrobatic', 'Acrobatic'), ('aerobics', 'Aerobics'), ('african', 'African'), ('aged', 'Aged'), ('ai', 'AI'), ('amateur', 'Amateur'), ('amateur-anal', 'Amateur Anal'), ('amateur-blowjob', 'Amateur Blowjob'), ('amateur-cam', 'Amateur Cam'), ('amateur-gangbang', 'Amateur Gangbang'), ('amateur-interracial', 'Amateur Interracial'), ('amateur-milf', 'Amateur MILF'), ('amateur-threesome', 'Amateur Threesome'), ('amateur-wife', 'Amateur Wife'), ('anal', 'Anal'), ('anal-beads', 'Anal Beads'), ('anal-casting', 'Anal Casting'), ('anal-compilation', 'Anal Compilation'), ('anal-creampie', 'Anal Creampie'), ('anal-dilation', 'Anal Dilation'), ('anal-dildo', 'Anal Dildo'), ('anal-dp', 'Anal DP'), ('anal-gape', 'Anal Gape'), ('anal-orgasm', 'Anal Orgasm'), ('anal-squirt', 'Anal Squirt'), ('anal-toying', 'Anal Toying'), ('anime', 'Anime'), ('anus', 'Anus'), ('arabian', 'Arabian'), ('army', 'Army'), ('asian', 'Asian'), ('asian-anal', 'Asian Anal'), ('asian-interracial', 'Asian Interracial'), ('asian-massage', 'Asian Massage'), ('asian-milf', 'Asian MILF'), ('ass', 'Ass'), ('asslick', 'Asslick'), ('ballerina', 'Ballerina'), ('banging', 'Banging'), ('bbc', 'BBC'), ('bbw', 'BBW'), ('bbw-anal', 'BBW Anal'), ('bbw-face-sitting', 'BBW Face Sitting'), ('bbw-gangbang', 'BBW Gangbang'), ('bbw-threesome', 'BBW Threesome'), ('bdsm', 'BDSM'), ('beach', 'Beach'), ('begging', 'Begging'), ('behind-the-scenes', 'Behind The Scenes'), ('bend-over', 'Bend Over'), ('best-friend', 'Best Friend'), ('beurette', 'Beurette'), ('big-clit', 'Big Clit'), ('big-cock', 'Big Cock'), ('big-natural-tits', 'Big Natural Tits'), ('big-nipples', 'Big Nipples'), ('big-pussy', 'Big Pussy'), ('bigasses', 'Big Asses'), ('bigdick', 'Big Dick'), ('bigtits', 'Big Tits'), ('bikini', 'Bikini'), ('birthday', 'Birthday'), ('bisexual', 'Bisexual'), ('black-asian', 'Black & Asian'), ('black-butt', 'Black Butt'), ('black-cock', 'Black Cock'), ('black-girl', 'Black Girl'), ('black-japanese', 'Black & Japanese'), ('blackandebony', 'Black and Ebony'), ('blindfolded', 'Blindfolded'), ('blonde', 'Blonde'), ('blowbang', 'Blowbang'), ('blowjob', 'Blowjob'), ('blowjob-cum', 'Blowjob & Cum'), ('blowjob-cumshot', 'Blowjob & Cumshot'), ('boat', 'Boat'), ('bondage', 'Bondage'), ('boobs', 'Boobs'), ('brazilian', 'Brazilian'), ('bride', 'Bride'), ('british', 'British'), ('brunette', 'Brunette'), ('bukkake', 'Bukkake'), ('busty', 'Busty'), ('busty-amateur', 'Busty Amateur'), ('busty-asian', 'Busty Asian'), ('busty-milf', 'Busty MILF'), ('butt', 'Butt'), ('caning', 'Caning'), ('car', 'Car'), ('cartoons', 'Cartoons'), ('cash', 'Cash'), ('casting', 'Casting'), ('caught', 'Caught'), ('caught-masturbating', 'Caught Masturbating'), ('celebrity', 'Celebrity'), ('chained', 'Chained'), ('chastity-belt', 'Chastity Belt'), ('cheating', 'Cheating'), ('cheating-wife', 'Cheating Wife'), ('chinese', 'Chinese'), ('choking-play', 'Choking Play'), ('christmas-fuck', 'Christmas Fuck'), ('chubby', 'Chubby'), ('chubby-amateur', 'Chubby Amateur'), ('chubby-anal', 'Chubby Anal'), ('chubby-asian', 'Chubby Asian'), ('classic', 'Classic'), ('clinic', 'Clinic'), ('clit', 'Clit'), ('close-up', 'Close Up'), ('closed-captions', 'Closed Captions'), ('compilation', 'Compilation'), ('condom', 'Condom'), ('cosplay', 'Cosplay'), ('costume', 'Costume'), ('couple', 'Couple'), ('cowgirl', 'Cowgirl'), ('creampie', 'Creampie'), ('creampie-compilation', 'Creampie Compilation'), ('creampie-eating', 'Creampie Eating'), ('creampie-gangbang', 'Creampie Gangbang'), ('creamy-pussy', 'Creamy Pussy'), ('crossdressing', 'Crossdressing'), ('cuckold', 'Cuckold'), ('cuckold-bisexual', 'Cuckold Bisexual'), ('cuckold-humiliation', 'Cuckold Humiliation'), ('cum', 'Cum'), ('cum-in-ass', 'Cum in Ass'), ('cum-in-mouth', 'Cum In Mouth'), ('cum-in-pussy', 'Cum In Pussy'), ('cum-inside', 'Cum Inside'), ('cum-kissing', 'Cum Kissing'), ('cum-on-ass', 'Cum On Ass'), ('cum-on-tits', 'Cum On Tits'), ('cum-swallowing', 'Cum Swallowing'), ('cumshot', 'Cumshot'), ('cumshot-compilation', 'Cumshot Compilation'), ('czech', 'Czech'), ('czech-in-public', 'Czech In Public'), ('dancing', 'Dancing'), ('deepthroat', 'Deepthroat'), ('deepthroat-compilation', 'Deepthroat Compilation'), ('dildo', 'Dildo'), ('dirty', 'Dirty'), ('doctor', 'Doctor'), ('doggystyle', 'Doggystyle'), ('domination', 'Domination'), ('double-anal', 'Double Anal'), ('double-blowjob', 'Double Blowjob'), ('double-fucking', 'Double Fucking'), ('double-pussy', 'Double Pussy'), ('double-toying', 'Double Toying'), ('doublepenetration', 'Double Penetration'), ('dp', 'DP'), ('ebony', 'Ebony'), ('ebony-amateur', 'Ebony Amateur'), ('ebony-anal', 'Ebony Anal'), ('ebony-bbw', 'Ebony BBW'), ('ebony-milf', 'Ebony MILF'), ('ebony-shemale', 'Ebony Shemale'), ('erotic', 'Erotic'), ('exotic', 'Exotic'), ('face-sitting', 'Face Sitting'), ('facial', 'Facial'), ('facial-compilation', 'Facial Compilation'), ('fake-tits', 'Fake Tits'), ('farting', 'Farting'), ('fat-mature', 'Fat Mature'), ('feet', 'Feet'), ('femdom', 'Femdom'), ('femdom-handjob', 'Femdom Handjob'), ('femdom-pov', 'Femdom POV'), ('fetish', 'Fetish'), ('ffm', 'FFM'), ('fidget-spinner', 'Fidget Spinner'), ('fingering', 'Fingering'), ('first-time', 'First Time'), ('first-time-anal', 'First Time Anal'), ('foot-fetish', 'Foot Fetish'), ('footjob', 'Footjob'), ('foreplay', 'Foreplay'), ('french', 'French'), ('gagging', 'Gagging'), ('gaming', 'Gaming'), ('gangbang', 'Gangbang'), ('gaping-hole', 'Gaping Hole'), ('german', 'German'), ('german-amateur', 'German Amateur'), ('german-anal', 'German Anal'), ('german-bbw', 'German BBW'), ('german-bdsm', 'German BDSM'), ('german-casting', 'German Casting'), ('german-classic', 'German Classic'), ('german-gangbang', 'German Gangbang'), ('german-homemade', 'German Homemade'), ('german-mature', 'German Mature'), ('german-swinger', 'German Swinger'), ('german-threesome', 'German Threesome'), ('german-vintage', 'German Vintage'), ('ghetto', 'Ghetto'), ('gloryhole', 'Gloryhole'), ('golden-shower', 'Golden Shower'), ('grannies', 'Grannies'), ('group-orgy', 'Group Orgy'), ('groupsex', 'Group Sex'), ('gym', 'Gym'), ('gynecologist', 'Gynecologist'), ('hairy', 'Hairy'), ('hairy-mature', 'Hairy Mature'), ('hairy-pussy', 'Hairy Pussy'), ('halloween-xxx-parody', 'Halloween XXX Parody'), ('handjob', 'Handjob'), ('hardcore', 'Hardcore'), ('hd', 'HD'), ('hentai', 'Hentai'), ('hentai-monster', 'Hentai Monster'), ('high-heels', 'High Heels'), ('homemade', 'Homemade'), ('homemade-anal', 'Homemade Anal'), ('homemade-threesome', 'Homemade Threesome'), ('hospital', 'Hospital'), ('housewife', 'Housewife'), ('huge-cock', 'Huge Cock'), ('huge-dildo', 'Huge Dildo'), ('huge-tits', 'Huge Tits'), ('huge-toy', 'Huge Toy'), ('husband-watches-wife', 'Husband Watches Wife'), ('indian', 'Indian'), ('interactive', 'Interactive'), ('interracial', 'Interracial'), ('interracial-anal', 'Interracial Anal'), ('interracial-gangbang', 'Interracial Gangbang'), ('italian', 'Italian'), ('japanese', 'Japanese'), ('japanese-anal', 'Japanese Anal'), ('japanese-big-tits', 'Japanese Big Tits'), ('japanese-bukkake', 'Japanese Bukkake'), ('japanese-in-public', 'Japanese In Public'), ('japanese-massage', 'Japanese Massage'), ('japanese-mature', 'Japanese Mature'), ('jav', 'JAV'), ('jerking', 'Jerking'), ('kamasutra', 'Kamasutra'), ('kissing', 'Kissing'), ('korean', 'Korean'), ('latex', 'Latex'), ('latina', 'Latina'), ('latina-milf', 'Latina MILF'), ('lesbian', 'Lesbian'), ('lingerie', 'Lingerie'), ('live-cam', 'Live Cam'), ('machine-fucking', 'Machine Fucking'), ('maid', 'Maid'), ('massage', 'Massage'), ('masturbation', 'Masturbation'), ('masturbation-solo', 'Masturbation Solo'), ('mature', 'Mature'), ('mature-amateur', 'Mature Amateur'), ('mature-anal', 'Mature Anal'), ('mature-bbw', 'Mature BBW'), ('mature-gangbang', 'Mature Gangbang'), ('midget', 'Midget'), ('milf', 'MILF'), ('milf-anal', 'MILF Anal'), ('military', 'Military'), ('mistress', 'Mistress'), ('mmf', 'MMF'), ('monster-cock', 'Monster Cock'), ('monster-tits', 'Monster Tits'), ('muscular-men', 'Muscular Men'), ('music-porn', 'Music Porn'), ('natural-boobs', 'Natural Boobs'), ('natural-tits', 'Natural Tits'), ('naughty', 'Naughty'), ('nipples', 'Nipples'), ('no-panties', 'No Panties'), ('nurse', 'Nurse'), ('office', 'Office'), ('oiled', 'Oiled'), ('orgasm', 'Orgasm'), ('orgy', 'Orgy'), ('outdoor', 'Outdoor'), ('parody', 'Parody'), ('party', 'Party'), ('peeing', 'Peeing'), ('pegging', 'Pegging'), ('pick-up', 'Pick Up'), ('pointofview', 'Point of View'), ('pornstar', 'Pornstar'), ('pov', 'POV'), ('pov-anal', 'POV Anal'), ('pov-blowjob', 'POV Blowjob'), ('pregnant', 'Pregnant'), ('public-masturbation', 'Public Masturbation'), ('publicnudity', 'Public Nudity'), ('puffy-nipples', 'Puffy Nipples'), ('punishment', 'Punishment'), ('pussy', 'Pussy'), ('pussy-dp', 'Pussy DP'), ('pussy-eating', 'Pussy Eating'), ('pussy-licking', 'Pussy Licking'), ('reality', 'Reality'), ('redhead', 'Redhead'), ('role-play', 'Role Play'), ('romantic', 'Romantic'), ('rough-sex', 'Rough Sex'), ('russian', 'Russian'), ('secretary', 'Secretary'), ('sex-tape', 'Sex Tape'), ('sexguides', 'Sex Guides'), ('share-wife', 'Share Wife'), ('shemale', 'Shemale'), ('small-cock', 'Small Cock'), ('solo', 'Solo'), ('son', 'Son'), ('spanish', 'Spanish'), ('spanked', 'Spanked'), ('squirting', 'Squirting'), ('stockings', 'Stockings'), ('strap-on', 'Strap On'), ('striptease', 'Striptease'), ('swingers', 'Swingers'), ('taxi', 'Taxi'), ('teacher', 'Teacher'), ('threesomes', 'Threesomes'), ('tight-pussy', 'Tight Pussy'), ('tiny-dick', 'Tiny Dick'), ('tiny-tits', 'Tiny Tits'), ('titjob', 'Titjob'), ('toys', 'Toys'), ('transgender', 'Transgender'), ('uniform', 'Uniform'), ('upskirts', 'Upskirts'), ('vibrator', 'Vibrator'), ('vintage', 'Vintage'), ('virgin', 'Virgin'), ('vr', 'VR'), ('webcams', 'Webcams'), ('wife', 'Wife'), ('wife-anal', 'Wife Anal'), ('wife-gangbang', 'Wife Gangbang'), ('wife-homemade', 'Wife Homemade'), ('wife-interracial', 'Wife Interracial'), ('wife-swap', 'Wife Swap'), ('wife-threesome', 'Wife Threesome')]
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
    def getName(self): return "PeekVids"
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
                if "video-item" not in text and "/v/" not in path and "qry=" not in path:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<div class="card video-item-.*?<!-- /card -->', page, re.S):
            b = m.group(0)
            a = re.search(r'href="(/v/[^"]+)"', b)
            img = re.search(r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', b)
            if not a or a.group(1) in seen: continue
            seen.add(a.group(1))
            name = html.unescape(img.group(2)).strip() if img else a.group(1)
            if BAD.search(name): continue
            dur = re.search(r'class="duration[^"]*">([^<]+)<', b)
            hd = "HD " if 'class="hd"' in b else ""
            out.append({"vod_id": a.group(1), "vod_name": name,
                        "vod_pic": img.group(1) if img else "",
                        "vod_remarks": (hd + (dur.group(1).strip() if dur else "")).strip()})
        return out

    def _classes(self):
        return ([{"type_id": "home", "type_name": "最新"},
                 {"type_id": "trending", "type_name": "热门"}] +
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
            try: self._get("/?page=1")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/?page=1", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        if tid == "home": path = "/?page=%d" % pg
        elif tid == "trending": path = "/Trending-Porn?page=%d" % pg
        elif str(tid).startswith("cat:"):
            path = "/category/%s?page=%d" % (urllib.parse.quote(str(tid)[4:]), pg)
        else: path = "/?page=%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _detail_page(self, vid):
        return self._get(vid, time.time() + 12)

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._detail_page(vid)
            title = re.search(r'<title>(.*?)</title>', page, re.S)
            name = html.unescape(re.sub(r"\s+", " ", title.group(1))).strip() if title else vid
            name = re.sub(r"\s*[-|].*PeekVids.*$", "", name, flags=re.I)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            src = re.search(r'<source[^>]+src="([^"]+)"', page)
            play = html.unescape(src.group(1)) if src else ""
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": "HD" if play else "",
                   "vod_play_from": "PeekVids",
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
                              "vod_play_from": "PeekVids", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        try:
            path = "/videos?qry=%s&page=%d" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._detail_page(id)
            src = re.search(r'<source[^>]+src="([^"]+)"', page)
            if not src: raise IOError("无播放地址")
            url = html.unescape(src.group(1))
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
