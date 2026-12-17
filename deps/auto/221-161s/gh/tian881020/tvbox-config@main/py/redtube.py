import base64
import zlib
# -*- coding: utf-8 -*-
# RedTube 源（2026-12-15 实测新写，OK影视/Py影视/碎光 type=3）
# 站点形态：官方开放 JSON API + embed 页播放定义，游客免费。
#   分类 api.redtube.com/?data=redtube.Categories.getCategoriesList&output=json
#        （实测 111 个，含测试垃圾分类，源里过滤）
#   列表/搜索 ...redtube.Videos.searchVideos&output=json
#        参数 search/category/page/ordering(newest|mostviewed|rating)
#        实测：ordering 只对 search 生效，category 恒最新；
#        故分类页排序筛选走 category+search=<分类名>+ordering 组合。
#        每页 20 条，count 为总数真值。
#   详情 ...redtube.Videos.getVideoById&output=json&video_id=<id>
#        （含 tags/duration/views/rating/publish_date，无分类字段）
#   播放 embed.redtube.com/?id=<id> 页内 mediaDefinitions 两项
#        /media/hls?s=... 与 /media/mp4?s=... 再请求一次返回各清晰度直链 JSON。
#        签名约 2 小时有效，详情顺手取并缓存 10 分钟，点播放免二次请求。
# 手机优化：移动 UA（Redmi Turbo 3）、单请求 5 秒、12 秒总时限、失败显示
#   「加载失败: 原因」不空白、只缓存成功失败不缓存、base.spider 三级导入兜底、
#   无 requests 降级 urllib、强制 gzip 防 brotli、extend 可注入镜像域名、域名自动切换。
# 未成年相关分类/标题一律过滤；Teens/Step Fantasy 不进壳。
# 2026-12-16 修 parse=1：embed/media 连接间歇截断/挂死。详情只查 API
#   (不预取不相关推荐，少打请求)；player 用 www 视频页(主)/embed(备)取
#   mediaDefinitions，流式抢救截断正文，media 两域名轮换+HLS/MP4 互备，
#   短超时 fresh 多轮重试，12s 预算；修 snap 未定义崩溃。
import gzip
import html as _html
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        import sys
        sys.path.append("..")
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def getProxyUrl(self):
                return ""

BAD = re.compile(
    r"萝莉|幼女|未成年|少女|学生|女子高生|スク水|义姐|义妹|继母|继父|继姐|继妹"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|school girl"
    r"|young girl|child|student"
    r"|stepmom|stepsister|stepbrother|stepdad|stepmother|stepfather"
    r"|stepdaughter|stepson|step sister|step mom|step brother|\bstep\b",
    re.I)
# 分类黑名单：未成年营销/乱伦 + API 里的测试垃圾分类
BAD_CATS = {"teens", "step fantasy", "test category", "all new categiry",
            "all category new12345", "yes", "sfw", "test prod",
            "animals and pets", "creative content", "culture & society",
            "educational content", "entertainment/comedy",
            "family and parenting", "food and cooking", "gaming",
            "live gaming", "music", "news and commentary",
            "personal branding", "product reviews and unboxings",
            "short vertical content", "storytelling", "vlogs",
            "celebrity", "popular with women", "young and old"}


class Spider(BaseSpider):
    API_HOSTS = ["https://api.redtube.com"]
    EMBED_HOSTS = ["https://embed.redtube.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    SORTS = [("newest", "最新"), ("mostviewed", "最热"), ("rating", "最高评分")]
    CAT_CN = {
        "Big Tits": "巨乳", "Lesbian": "女同", "Blowjob": "口交",
        "Anal": "肛交", "Amateur": "素人", "Asian": "亚洲",
        "Public": "公共场所", "Cumshot": "射颜", "Ebony": "黑人",
        "Group": "群交", "Hentai": "动漫", "Mature": "成熟",
        "Fetish": "恋物", "Japanese": "日本", "Facials": "颜射",
        "MILF": "辣妈", "Latina": "拉丁", "Gangbang": "轮交",
        "Squirting": "喷出", "Interracial": "跨种族",
        "Masturbation": "自慰", "Blonde": "金发", "Creampie": "中出",
        "Double Penetration": "双插", "Lingerie": "内衣", "POV": "第一视角",
        "Redhead": "红发", "Vintage": "复古", "Arab": "阿拉伯",
        "Brazilian": "巴西", "HD": "高清", "Virtual Reality": "VR",
        "Compilation": "合集", "Casting": "试镜",
        "Verified Amateurs": "认证素人", "Indian": "印度", "BBW": "胖女",
        "Romantic": "浪漫", "Massage": "按摩", "Cartoon": "卡通",
        "French": "法国", "Bondage": "捆绑", "Pissing": "尿",
        "Feet": "恋足", "Brunette": "褐发", "German": "德国",
        "Rough": "粗暴", "Big Ass": "美臀", "Funny": "搞笑",
        "Threesome": "三人", "European": "欧洲", "Orgy": "群P",
        "Reality": "真人秀", "College": "大学", "Bukkake": "颜射群",
        "Party": "派对", "Cosplay": "角色扮演", "Webcam": "摄像头",
        "Big Dick": "巨屌", "Female Orgasm": "女高潮", "Toys": "玩具",
        "Solo Male": "男自慰", "Bisexual Male": "双性男",
        "Bisexual": "双性恋", "Cuckold": "出轨", "Fingering": "指交",
        "Fisting": "拳交", "Handjob": "手活", "Muscle": "肌肉",
        "Parody": "恶搞", "Pussy Licking": "舔阴", "Small Tits": "小胸",
        "Solo girl": "单女", "Striptease": "脱衣舞", "Tattoos": "纹身",
        "Erotic": "情色", "Hardcore": "硬核", "Strip": "脱衣",
        "Shemale": "人妖", "Transgender": "变性",
    }
    FALLBACK_CATS = ["MILF", "Amateur", "Asian", "Japanese", "Big Tits",
                     "Big Ass", "Blonde", "Brunette", "Lesbian", "Anal",
                     "Blowjob", "Creampie", "Ebony", "Latina", "Mature",
                     "POV", "Hardcore", "Massage", "Public", "Compilation"]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.api_hosts = list(self.API_HOSTS)
        self.embed_hosts = list(self.EMBED_HOSTS)
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None
        self._cache = {}
        self._play_cache = {}
        self._cats = None
        self._deadline = 0

    def init(self, extend=""):
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "")
        elif isinstance(extend, str) and extend.strip():
            s = extend.strip()
            if s.startswith("{"):
                try:
                    host = str(json.loads(s).get("host") or "")
                except Exception:
                    host = ""
            else:
                host = s
        if host:
            if not host.startswith("http"):
                host = "https://" + host
            host = host.rstrip("/")
            if host not in self.api_hosts:
                self.api_hosts.insert(0, host)
        return None

    def getName(self):
        return "RedTube"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    # ---- 请求层 ----
    def _begin(self):
        self._deadline = time.time() + 12

    def _get(self, hosts, path, referer="", timeout=4, attempts=2,
             fresh=False, deadline=None, alt=0, marker=None):
        key = hosts[0] + path
        if not fresh:
            hit = self._cache.get(key)
            if hit and time.time() - hit[0] < 600:
                return hit[1]
        headers = {"User-Agent": self.UA,
                   "Accept": "application/json,text/html",
                   "Accept-Language": "en-US,en;q=0.9",
                   "Accept-Encoding": "gzip, deflate",
                   "Connection": "close"}
        if referer:
            headers["Referer"] = referer
        end = deadline or self._deadline
        last_err = "未知错误"
        for host in hosts:
            for att in range(attempts):
                remain = end - time.time()
                if remain <= 0.3:
                    raise TimeoutError("超过总时限: " + last_err)
                url = host + path
                t = max(0.5, min(timeout, remain))
                status, body, complete = 0, b"", False
                try:
                    # fresh 流式请求 + 交替传输：连接常中途断开(IncompleteRead)，
                    # 已收到的部分正文若含 marker 照样可用，不整轮作废
                    if requests is not None and (att + alt) % 2 == 0:
                        chunks = []
                        try:
                            with requests.get(
                                    url, headers=headers, stream=True,
                                    timeout=(min(3, t), t),
                                    verify=False) as r:
                                status = r.status_code
                                for c in r.iter_content(8192):
                                    if c:
                                        chunks.append(c)
                                    if marker == "mediaDefinitions":
                                        txt = b"".join(chunks).decode(
                                            "utf-8", "ignore")
                                        m = re.search(
                                            r'"mediaDefinitions"\s*:\s*', txt)
                                        if m:
                                            try:
                                                json.JSONDecoder().raw_decode(
                                                    txt[m.end():].lstrip())
                                                complete = True
                                                break
                                            except Exception:
                                                pass
                                    if time.time() > end:
                                        break
                                else:
                                    complete = True
                        except Exception as e:
                            last_err = "%s: %s" % (type(e).__name__,
                                                   str(e)[:80])
                        body = b"".join(chunks)
                    else:
                        req = urllib.request.Request(url, headers=headers)
                        ctx = ssl._create_unverified_context()
                        raw_chunks, enc = [], ""
                        try:
                            with urllib.request.urlopen(
                                    req, timeout=t, context=ctx) as resp:
                                status = resp.status
                                enc = resp.headers.get(
                                    "Content-Encoding") or ""
                                while time.time() <= end:
                                    c = resp.read(8192)
                                    if not c:
                                        complete = True
                                        break
                                    raw_chunks.append(c)
                        except Exception as e:
                            last_err = "%s: %s" % (type(e).__name__,
                                                   str(e)[:80])
                            partial = getattr(e, "partial", None)
                            if partial:
                                raw_chunks.append(partial)
                        raw = b"".join(raw_chunks)
                        if enc == "gzip" or raw[:2] == b"\x1f\x8b":
                            try:
                                body = gzip.decompress(raw)
                            except Exception:
                                import zlib as _zlib
                                try:
                                    body = _zlib.decompressobj(31).decompress(raw)
                                except Exception:
                                    body = raw
                        else:
                            body = raw
                    if status != 200 or len(body) < 20:
                        last_err = last_err if status == 0 else "HTTP %s" % status
                        continue
                    text = body.decode("utf-8", "ignore")
                    if not complete and marker and marker not in text:
                        last_err = "连接中断且未收到" + marker
                        continue
                    if not complete and not marker:
                        continue
                    self._cache[key] = (time.time(), text)
                    return text
                except Exception as e:
                    last_err = "%s: %s" % (type(e).__name__, str(e)[:80])
        raise RuntimeError(last_err)

    def _api(self, data, params=None):
        # thumbsize=small 把列表响应从 238K 降到 64K（实测），手机加载快很多
        q = {"data": data, "output": "json", "thumbsize": "small"}
        if params:
            q.update(params)
        text = self._get(self.api_hosts, "/?" + urllib.parse.urlencode(q),
                         timeout=3, attempts=2)
        return json.loads(text)

    def _fail_list(self, err):
        return {"page": 1, "pagecount": 1, "limit": 1, "total": 1,
                "list": [{"vod_id": "0", "vod_name": "加载失败: " + str(err)[:60],
                          "vod_pic": "", "vod_remarks": "下拉刷新重试"}]}

    # ---- 分类 ----
    def _categories(self):
        if self._cats:
            return self._cats
        cats = []
        try:
            d = self._api("redtube.Categories.getCategoriesList")
            for c in d.get("categories", []):
                name = str(c.get("category") or "")
                if (not name or name.lower() in BAD_CATS
                        or BAD.search(name)):
                    continue
                cats.append(name)
            if len(cats) < 20:
                cats = []
        except Exception:
            cats = []
        if not cats:
            cats = list(self.FALLBACK_CATS)
        self._cats = cats
        return cats

    def homeContent(self, filter=None):
        self._begin()
        classes = [{"type_id": "sort:" + s, "type_name": n}
                   for s, n in self.SORTS]
        classes += [{"type_id": "cat:" + c,
                     "type_name": self.CAT_CN.get(c, c)}
                    for c in self._categories()]
        sort_filter = [{"key": "sort", "name": "排序",
                        "value": [{"n": n, "v": s} for s, n in self.SORTS]}]
        filters = {c["type_id"]: sort_filter for c in classes
                   if c["type_id"].startswith("cat:")}
        result = {"class": classes, "filters": filters}
        try:
            result["list"] = self._search("", "", "mostviewed", 1)[0]
        except Exception as e:
            result["list"] = self._fail_list(e)["list"]
        return result

    def homeVideoContent(self):
        self._begin()
        try:
            return {"list": self._search("", "", "mostviewed", 1)[0]}
        except Exception as e:
            return {"list": self._fail_list(e)["list"]}

    # ---- 列表 ----
    def _item(self, v):
        title = _html.unescape(str(v.get("title") or "")).strip()
        if not title or BAD.search(title):
            return None
        remarks = str(v.get("duration") or "")
        if v.get("views"):
            try:
                remarks += " · %s观看" % format(int(v["views"]), ",")
            except Exception:
                pass
        if v.get("rating"):
            try:
                remarks += " · %.0f%%" % float(v["rating"])
            except Exception:
                pass
        return {"vod_id": str(v.get("video_id") or ""),
                "vod_name": title.replace("$", " ").replace("#", " "),
                "vod_pic": str(v.get("default_thumb") or v.get("thumb") or ""),
                "vod_remarks": remarks}

    def _search(self, category, keyword, ordering, page):
        params = {"page": page}
        if category:
            params["category"] = category
        if keyword:
            params["search"] = keyword
        if ordering and ordering != "newest":
            params["ordering"] = ordering
            if not keyword:
                # ordering 只对 search 生效（实测），无关键词时用分类名/通用词
                params["search"] = category or "sex"
        d = self._api("redtube.Videos.searchVideos", params)
        items, seen = [], set()
        for entry in d.get("videos", []):
            it = self._item(entry.get("video") or {})
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                items.append(it)
        total = int(d.get("count") or len(items))
        return items, total, max(1, (total + 19) // 20)

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        ext = extend if isinstance(extend, dict) else {}
        sort = str(ext.get("sort") or "newest")
        tid = str(tid or "")
        try:
            if tid.startswith("cat:"):
                items, total, pages = self._search(tid[4:], "", sort, page)
            elif tid.startswith("sort:"):
                items, total, pages = self._search("", "", tid[5:], page)
            else:
                items, total, pages = self._search(tid, "", sort, page)
        except Exception as e:
            return self._fail_list(e)
        if not items:
            return self._fail_list("该分类暂无内容(或已被过滤)")
        return {"page": page, "pagecount": pages, "limit": 20,
                "total": total, "list": items}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"page": page, "pagecount": 1, "limit": 20,
                    "total": 0, "list": []}
        try:
            items, total, pages = self._search("", key, "mostviewed", page)
        except Exception as e:
            return self._fail_list(e)
        return {"page": page, "pagecount": pages, "limit": 20,
                "total": total, "list": items}

    # ---- 播放地址 ----
    def _play_lines(self, vid, want_fmt=None, budget=None):
        # want_fmt=None 取全部；详情只取 hls 并限时，MP4 点播时再取。
        # embed/media 间歇挂死：短超时 fresh 重试，HLS 取不到同页备 MP4，
        # 保证 player 尽量 parse=0 直链，实在不行才由 player 降级 parse=1。
        hit = self._play_cache.get(vid)
        if hit and time.time() - hit[0] < 600:
            if want_fmt is None or any(
                    k.startswith(want_fmt.upper()) for k in hit[1]):
                return hit[1]
        lines = dict(hit[1]) if hit else {}
        end = self._deadline
        if budget:
            end = min(end, budget)
        fmts = ([want_fmt, "mp4" if want_fmt == "hls" else "hls"]
                if want_fmt else ["hls", "mp4"])
        defs = []
        try:
            for attempt in range(5):
                if lines and want_fmt and any(
                        k.startswith(want_fmt.upper()) for k in lines):
                    break
                if time.time() >= end - 0.3:
                    break
                # 定义页只在没有/第3轮刷新时抓，media 失败不重抓页浪费预算
                if not defs or attempt == 3:
                    try:
                        # www 视频页含同一 mediaDefinitions 且本机成功率远高于
                        # embed 页（embed 常截断在定义之前，2026-12-16 实测）
                        if attempt % 2 == 0:
                            dhosts, epath = ["https://www.redtube.com"], "/" + vid
                        else:
                            dhosts, epath = self.embed_hosts, "/?id=" + vid
                        page = self._get(dhosts, epath,
                                         referer="https://www.redtube.com/",
                                         timeout=3, attempts=1,
                                         fresh=attempt > 0, deadline=end,
                                         alt=attempt, marker="mediaDefinitions")
                        m = re.search(r'"mediaDefinitions"\s*:\s*', page)
                        if m:
                            new_defs, _ = json.JSONDecoder().raw_decode(
                                page[m.end():].lstrip())
                            if isinstance(new_defs, list) and new_defs:
                                defs = new_defs
                    except Exception:
                        pass
                if not defs:
                    continue
                # media 接口 embed/www 两域名轮换（实测都通、都间歇断）
                mhosts = (self.embed_hosts if attempt % 2 == 0
                          else ["https://www.redtube.com"])
                for fmt in fmts:
                    got = False
                    for d in defs:
                        if str(d.get("format") or "") != fmt:
                            continue
                        path = str(d.get("videoUrl") or "").replace(
                            "\\/", "/")
                        if path.startswith("http"):
                            u = urllib.parse.urlparse(path)
                            path = u.path + ("?" + u.query if u.query else "")
                        if not path.startswith("/media/"):
                            continue
                        try:
                            text = self._get(
                                mhosts, path,
                                referer=self.embed_hosts[0] + "/?id=" + vid,
                                timeout=2.5, attempts=1,
                                fresh=True, deadline=end,
                                alt=attempt + 1, marker="videoUrl")
                        except Exception:
                            continue
                        items = []
                        try:
                            arr = json.loads(text)
                            if isinstance(arr, list):
                                items = [(str(i.get("quality") or ""),
                                          str(i.get("videoUrl") or ""))
                                         for i in arr]
                        except Exception:
                            # JSON 被截断时正则抢救已到的直链
                            items = re.findall(
                                r'"quality"\s*:\s*"?([0-9]*)"?[^}]*?'
                                r'"videoUrl"\s*:\s*"([^"]+)"', text)
                            items += [("", u) for u in re.findall(
                                r'"videoUrl"\s*:\s*"(https:[^"]+)"', text)]
                        for quality, url in items:
                            url = url.replace("\\/", "/")
                            if not url.startswith("http"):
                                continue
                            name = ("HLS" if fmt == "hls" else "MP4") + (
                                quality + "p" if quality else "")
                            lines[name] = url
                            got = True
                    if got and want_fmt:
                        break
                if lines:
                    break
        except Exception:
            pass
        if lines:
            def rank(name):
                q = re.search(r"(\d+)p", name)
                return (0 if name.startswith("HLS") else 1,
                        -int(q.group(1)) if q else 0)
            lines = dict(sorted(lines.items(), key=lambda kv: rank(kv[0])))
            self._play_cache[vid] = (time.time(), lines)
        return lines

    # ---- 详情 ----
    def detailContent(self, ids):
        self._begin()
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        if not vid:
            return {"list": [{"vod_id": "0", "vod_name": "加载失败: 无视频ID",
                              "vod_pic": "", "vod_play_from": "播放",
                              "vod_play_url": "重试$0"}]}
        try:
            d = self._api("redtube.Videos.getVideoById", {"video_id": vid})
            v = d.get("video") or {}
            if not v:
                raise RuntimeError("视频不存在")
        except Exception as e:
            return {"list": [{"vod_id": vid,
                              "vod_name": "加载失败: " + str(e)[:60],
                              "vod_pic": "", "vod_play_from": "播放",
                              "vod_play_url": "重试$" + vid}]}
        title = _html.unescape(str(v.get("title") or vid))
        if BAD.search(title):
            return {"list": [{"vod_id": vid, "vod_name": "该内容已被过滤",
                              "vod_pic": "", "vod_play_from": "播放",
                              "vod_play_url": "重试$" + vid}]}
        tags = [t for t in (v.get("tags") or []) if not BAD.search(str(t))]
        content = []
        if tags:
            content.append("标签: " + ", ".join(tags))
        if v.get("views"):
            content.append("观看: %s 评分: %s%%" % (v["views"],
                                                   v.get("rating", "")))
        # 详情不预取播放地址、不取相关推荐：少打请求防限流挂死，
        # 点播放时 player 用满 12 秒预算 fresh 重试取直链（2026-12-16）
        play_from = ["HLS", "MP4"]
        play_url = ["播放$" + vid, "播放$" + vid]
        vod = {
            "vod_id": vid, "vod_name": title,
            "vod_pic": str(v.get("default_thumb") or v.get("thumb") or ""),
            "vod_remarks": str(v.get("duration") or ""),
            "vod_year": str(v.get("publish_date") or "")[:4],
            "vod_area": "",
            "vod_actor": ", ".join(tags[:3]),
            "vod_director": "",
            "vod_content": "\n".join(content),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        self._begin()
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        header = {"User-Agent": self.UA,
                  "Referer": "https://embed.redtube.com/?id=" + vid}
        want = "mp4" if str(flag).upper().startswith("MP4") else "hls"
        try:
            lines = self._play_lines(vid, want_fmt=want)
        except Exception:
            lines = {}
        if lines:
            url = lines.get(str(flag)) or next(
                (u for n, u in lines.items()
                 if n.upper().startswith(want.upper())),
                next(iter(lines.values())))
            fmt = "application/x-mpegURL" if ".m3u8" in url else "video/mp4"
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": header, "format": fmt}
        return {"parse": 1, "jx": 0, "playUrl": "",
                "url": "https://embed.redtube.com/?id=" + vid,
                "header": header, "format": ""}


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
