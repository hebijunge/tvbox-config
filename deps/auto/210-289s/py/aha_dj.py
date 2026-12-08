import re, json
try:
    import requests as _requests
except Exception:
    _requests = None


class Spider:
    VIDEO_CATS = [(20, '中文抒情视频'), (21, '国外夜店视频'), (46, '英文抒情视频'), (50, '日韩歌曲视频'), (58, '高清车展视频'), (62, '串烧舞曲视频'), (64, '钢管舞曲视频'), (65, '国外舞曲视频'), (90, '音乐派对视频'), (112, '劲爆舞蹈视频'), (114, '粤语舞曲视频'), (125, '车载发烧视频'), (161, '模特DJ视频'), (163, 'DJ打碟视频'), (180, '中文夜店视频')]
    MUSIC_CATS = [(6, '国外串烧'), (13, '国外单曲'), (16, '无损中文舞曲'), (17, '无损英文舞曲'), (18, '无损中文歌曲'), (19, '无损英文歌曲'), (22, '中文DJ单曲'), (29, '粤语DJ舞曲'), (30, '英文歌曲'), (31, '华语超清MV'), (33, '无损串烧舞曲'), (35, '草原DJ舞曲'), (36, 'DutchHouse'), (37, 'ElectroHouse'), (38, 'Mash Up'), (39, 'FunkyHouse'), (40, 'Club Dance'), (41, 'Club House'), (42, 'Pure House'), (43, 'Vocal House'), (44, '国外超清MV'), (47, '印度舞曲'), (53, '说唱歌曲'), (54, '经典粤语歌曲'), (63, '中文DJ串烧'), (66, '中四'), (67, '并四'), (68, '快四'), (69, '慢四'), (70, '快三'), (71, '中三'), (72, '慢三'), (73, '伦巴'), (74, '恰恰'), (75, '探戈'), (76, '吉特巴'), (77, '摇并'), (78, '桑巴'), (79, '拉丁'), (80, '三步踩'), (81, '广场舞曲'), (82, '自由步'), (85, '车载音乐'), (92, '外文3D舞曲'), (93, '中文3D舞曲'), (110, 'club 舞曲'), (116, '车载3D音乐'), (117, '蓝调爵士'), (118, '雷鬼音乐'), (119, 'Hip Hop'), (120, '优美纯音乐'), (121, '纯DJ音乐'), (124, 'Exclusive'), (126, 'Deep 舞曲'), (127, 'Deep House'), (128, 'HouseFuture'), (129, 'House Dance'), (130, 'Club Killers'), (131, 'BarBangerz'), (132, 'Trap 舞曲'), (133, 'MyMP3Pool'), (134, 'BigRoom'), (135, 'Ibiza 舞曲'), (137, '8倍音质草原歌'), (138, '8倍音质国外曲'), (139, '华尔兹'), (140, 'Crooklyn'), (141, 'Dubstep'), (143, 'Tits Exclu'), (144, 'Chartbusters'), (146, 'Bounce EDM'), (147, 'Beezo BeeHive'), (148, 'Tech House'), (149, 'Headliner'), (150, 'Nothing'), (151, 'Rock'), (152, 'Techno'), (153, 'Transition'), (164, '8倍音质歌曲'), (165, 'DJ伴奏'), (166, '中文的士高'), (167, '国外的士高'), (168, '中文抖音歌曲'), (169, '英文抖音音乐'), (184, '原味越鼓'), (186, 'Vina House'), (187, '早场 Mix'), (188, '中场 Mix'), (189, '后场 Mix'), (190, '主场 Mix'), (191, '开场嗨曲')]

    def __init__(self):
        self.site = "https://m.pgdjz.com"
        self.name = "啊哈DJ"
        self.header = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; SM-S9080) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Referer": self.site + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        self.s = self.session = self.sess = _requests.Session() if _requests else None
        self._extend = {}

    def getDependence(self):
        return []

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        if not url:
            return False
        u = str(url).lower()
        return u.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".avi", ".mp3", ".m4a", ".aac", ".flac")) or "m3u8" in u

    def destroy(self):
        pass

    def action(self, action):
        return {}

    def _get(self, url, referer=None):
        h = dict(self.header)
        if referer:
            h["Referer"] = referer
        if self.s is not None:
            try:
                r = self.s.get(url, headers=h, timeout=12, allow_redirects=True)
                if r.status_code < 400:
                    return r.text
            except Exception:
                pass
        try:
            import urllib.request
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=12) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception:
            return ""

    def _u(self, u):
        if not u:
            return u
        u = u.strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http"):
            return u
        if u.startswith("/"):
            m = re.match(r"(https?://[^/]+)", self.site)
            return (m.group(1) if m else self.site) + u
        return self.site.rstrip("/") + "/" + u.lstrip("/")

    def _pic(self, u):
        u = self._u(u)
        if not u:
            return u
        return u + "@Referer=" + self.site + "/"

    def _clean(self, s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        import html as _h
        return _h.unescape(s).strip()

    def _pagecount(self, html):
        m = re.search(r'class="page_box[^>]*>([\s\S]{0,600}?)</div>', html)
        if m:
            n = re.search(r"(\d+)\s*/\s*(\d+)", re.sub(r"<[^>]+>", " ", m.group(1)))
            if n:
                try:
                    return int(n.group(2))
                except Exception:
                    pass
        return 1

    def _items(self, html):
        out, seen = [], set()
        for bm in re.finditer(r"<li>([\s\S]{0,2500}?)</li>", html):
            block = bm.group(1)
            hm = re.search(r'href="(/music/\d+\.html)"', block)
            if not hm:
                continue
            tm = re.search(r"<h[23]>([\s\S]{0,200}?)</h[23]>", block)
            if not tm:
                continue
            title = self._clean(tm.group(1))
            if not title:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            im = re.search(r'<img[^>]+src="([^"]+)"', block)
            rm = re.search(r'icon-type"></i>([^<]{1,12})', block)
            out.append({"vod_id": "music_" + re.search(r"(\d+)", vid).group(1),
                        "vod_name": title,
                        "vod_pic": self._pic(im.group(1)) if im else "",
                        "vod_remarks": rm.group(1).strip() if rm else ""})
        return out

    def _albums(self, html):
        out, seen = [], set()
        anchors = [m for m in re.finditer(r'href="(/zhuanji/\d+-\d+\.html)"', html)]
        for i, am in enumerate(anchors):
            href = am.group(1)
            aid = re.search(r"(\d+)", href).group(1)
            if aid in seen:
                continue
            seen.add(aid)
            end = anchors[i + 1].start() if i + 1 < len(anchors) else len(html)
            seg = html[am.start():end]
            nm = re.search(r"名称：</label><span>([^<]+)</span>", seg)
            wk = re.search(r"作品：</label><span>([^<]+)</span>", seg)
            im = re.search(r'<img[^>]+src="([^"]+)"', seg)
            name = nm.group(1).strip() if nm else ""
            if not name:
                continue
            out.append({"vod_id": "album_" + aid,
                        "vod_name": name,
                        "vod_pic": self._pic(im.group(1)) if im else "",
                        "vod_remarks": wk.group(1).strip() if wk else ""})
        return out

    def _media(self, html):
        if not html:
            return ""
        m = re.search(r'<source[^>]+src="([^"]+)"', html)
        if m:
            return m.group(1).strip()
        m = re.search(r'<audio[^>]+src="([^"]+)"', html)
        if m:
            return m.group(1).strip()
        return ""

    def init(self, extend=""):
        self._extend = {}
        if isinstance(extend, dict):
            self._extend = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                e = json.loads(extend)
                if isinstance(e, dict):
                    self._extend = e
            except Exception:
                pass

    def homeContent(self, filter=None):
        cats = [{"type_id": "shipin", "type_name": "视频"},
                {"type_id": "yinyue", "type_name": "音乐"},
                {"type_id": "tuijian", "type_name": "推荐"},
                {"type_id": "zhuanji", "type_name": "专辑"}]
        filters = {
            "shipin": [{"key": "cat", "name": "分类", "value": [{"n": n, "v": str(c)} for c, n in self.VIDEO_CATS]}],
            "yinyue": [{"key": "cat", "name": "分类", "value": [{"n": n, "v": str(c)} for c, n in self.MUSIC_CATS]}],
        }
        vod_list = []
        html = self._get(self.site + "/")
        if html:
            vod_list = self._items(html)
        return {"class": cats, "filters": filters, "list": vod_list}

    def homeVideoContent(self):
        html = self._get(self.site + "/")
        if html:
            return {"list": self._items(html)}
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        t = str(tid)
        if t in ("shipin", "yinyue"):
            cats = self.VIDEO_CATS if t == "shipin" else self.MUSIC_CATS
            cid = ""
            if isinstance(extend, dict):
                cid = str(extend.get("cat") or "")
            if not cid:
                cid = str(cats[0][0])
            html = self._get(self.site + "/music/id-%s-%d.html" % (cid, pg))
            if not html:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 16, "total": 0}
            items = self._items(html)
            return {"list": items, "page": pg, "pagecount": self._pagecount(html), "limit": 16, "total": 0}
        if t == "tuijian":
            html = self._get(self.site + "/")
            if not html:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 32, "total": 0}
            return {"list": self._items(html), "page": 1, "pagecount": 1, "limit": 32, "total": 0}
        if t == "zhuanji":
            html = self._get(self.site + "/zhuanji/%d.html" % pg)
            if not html:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 10, "total": 0}
            items = self._albums(html)
            return {"list": items, "page": pg, "pagecount": self._pagecount(html), "limit": 10, "total": 0}
        return {"list": [], "page": pg, "pagecount": 1, "limit": 16, "total": 0}

    def detailContent(self, ids):
        vid = ids
        if isinstance(ids, (list, tuple)):
            vid = ids[0] if ids else ""
        vid = str(vid or "").strip()
        if vid.startswith("album_"):
            aid = vid[6:]
            html = self._get(self.site + "/zhuanji/%s-1.html" % aid)
            if not html:
                return {"list": []}
            name = ""
            tm = re.search(r"<title>([^<]+)</title>", html)
            if tm:
                name = self._clean(tm.group(1)).replace("批量下载", "").strip()
            pc = self._pagecount(html)
            eps, seen = [], set()
            for p in range(1, min(pc, 10) + 1):
                h = html if p == 1 else self._get(self.site + "/zhuanji/%s-%d.html" % (aid, p))
                if not h:
                    continue
                for it in self._items(h):
                    u = self.site + "/music/%s.html" % it["vod_id"][6:]
                    if u in seen:
                        continue
                    seen.add(u)
                    eps.append("%s$%s" % (it["vod_name"].replace("$", "").replace("#", ""), u))
            return {"list": [{"vod_id": vid, "vod_name": name, "vod_pic": "",
                              "vod_play_from": "专辑曲目", "vod_play_url": "#".join(eps)}]}
        if vid.startswith("music_"):
            mid = vid[6:]
            url = self.site + "/music/%s.html" % mid
            html = self._get(url)
            if not html:
                return {"list": []}
            title = ""
            tm = re.search(r"<title>([^<]+)</title>", html)
            if tm:
                title = self._clean(tm.group(1)).replace(" 在线试听 - 啊哈DJ网", "").strip()
            media = self._media(html)
            im = re.search(r'<img[^>]+src="(https?://[^"]+)"', html)
            pic = ""
            if im:
                pic = self._pic(im.group(1))
            play_from, play_url = "", ""
            if media:
                play_from = "在线播放"
                play_url = "正片$%s" % self._u(media)
            return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                              "vod_play_from": play_from, "vod_play_url": play_url}]}
        return {"list": []}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        from urllib.parse import quote
        html = self._get(self.site + "/search/?key=%s&page=%d.html" % (quote(str(key)), pg))
        if not html:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 16, "total": 0}
        return {"list": self._items(html), "page": pg, "pagecount": self._pagecount(html), "limit": 16, "total": 0}

    def playerContent(self, flag, ids, vipFlags=None):
        url = ids
        if isinstance(ids, (list, tuple)):
            url = ids[0] if ids else ""
        url = str(url or "").strip()
        if not url:
            return {"parse": 0, "url": "", "header": dict(self.header)}
        if not url.startswith("http"):
            url = self._u(url)
        u = url.lower()
        if u.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".avi", ".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg")) or "m3u8" in u:
            return {"parse": 0, "url": url, "header": dict(self.header)}
        html = self._get(url, referer=self.site + "/")
        media = self._media(html)
        if media:
            return {"parse": 0, "url": self._u(media), "header": dict(self.header)}
        return {"parse": 0, "url": "", "header": dict(self.header)}
