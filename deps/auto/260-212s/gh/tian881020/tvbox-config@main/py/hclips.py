# -*- coding: utf-8 -*-
# HClips 源（2026-12-15 实测新写，OK影视/Py影视/碎光 type=3）
# 站点形态：Vue SPA 空壳 + 同源 JSON API（KVS 族），游客免费浏览/搜索/播放。
#   分类 /api/json/categories/14400/str.all.en.json（实测 197 个）
#   列表 /api/json/videos2/7200/str/<sort>/<count>/<section>.<object>.<page>.<type>...json
#        section 空=全站，section=categories+object=分类 dir；total_count/pages 真值
#   搜索 /api/videos2.php?params=7200/str/relevance/<count>/search..<page>.all...&s=<词>
#   详情 /api/json/video/86400/<百万桶>/<千桶>/<id>.json
#   相关 /api/json/videos_related2/432000/60/<百万桶>/<千桶>/<id>.all.1.json
#   播放 /api/videofile.php?video_id=<id>&lifetime=864000
#        video_url 是西里尔同形字混淆的 base64，映射回拉丁字母后解码得
#        /get_file/...mp4/，逗号后一段 base64 解码是查询串（d/br/ti），拼上才 206。
# 手机优化：移动 UA（Redmi Turbo 3）、单请求 5 秒、12 秒总时限、失败显示
#   「加载失败: 原因」不空白、只缓存成功失败不缓存、base.spider 三级导入兜底、
#   无 requests 降级 urllib、强制 gzip 防 brotli、extend 可注入镜像域名、域名自动切换。
# 未成年相关分类/标题一律过滤；teens/step-fantasy/hidden-cam/upskirt/ai-porn 不进壳。
import base64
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
BAD_CATS = {"teens", "step-fantasy", "hidden-cam", "upskirt", "ai-porn",
            "young-old"}
# 西里尔同形字 -> 拉丁字母（videofile 的 video_url 混淆映射，实测）
HOMOGLYPH = {"А": "A", "В": "B", "С": "C", "Е": "E", "Н": "H", "К": "K",
             "М": "M", "О": "O", "Р": "P", "Т": "T", "Х": "X", "а": "a",
             "с": "c", "е": "e", "о": "o", "р": "p", "х": "x", "у": "y",
             "м": "m", "н": "h", "к": "k", "т": "t", "ь": "b", "і": "i",
             "ј": "j", "ѕ": "s", "һ": "h"}


class Spider(BaseSpider):
    HOSTS = ["https://hclips.com", "https://www.hclips.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    SORTS = [("latest-updates", "最新"), ("most-popular", "最热"),
             ("top-rated", "最高评分"), ("most-commented", "最多评论"),
             ("longest", "最长")]
    # 常用分类中文名（其余用站方英文名）
    CAT_CN = {
        "amateur": "素人", "hd": "高清", "brunette": "褐发",
        "big-tits": "巨乳", "milf": "辣妈", "big-dick": "巨屌",
        "big-ass": "美臀", "pov": "第一视角", "blonde": "金发",
        "deep-throat": "深喉", "webcam": "摄像头", "anal": "肛交",
        "tattoos": "纹身", "cumshot": "射颜", "solo": "自慰",
        "fetish": "恋物", "blowjob": "口交", "toys": "玩具",
        "interracial": "跨种族", "bbw": "胖女", "creampie": "中出",
        "ebony": "黑人", "handjob": "手活", "mature": "成熟",
        "small-tits": "小胸", "facial": "颜射", "stockings": "丝袜",
        "asian": "亚洲", "threesome": "三人", "hardcore": "硬核",
        "hairy": "多毛", "casting": "试镜", "latina": "拉丁",
        "couple": "情侣", "masturbation": "自慰女", "redhead": "红发",
        "lesbian": "女同", "russian": "俄罗斯", "wife": "人妻",
        "female-orgasm": "女高潮", "outdoor": "户外", "lingerie": "内衣",
        "cunnilingus": "舔阴", "group-sex": "群交", "compilation": "合集",
        "german": "德国", "french": "法国", "public": "公共场所",
        "bdsm": "调教", "japanese": "日本", "skinny": "苗条",
        "czech": "捷克", "doggy-style": "后入", "grannies": "老奶奶",
        "foot-fetish": "恋足", "fingering": "指交", "shaved": "无毛",
        "cum-in-mouth": "口爆", "european": "欧洲",
        "double-penetration": "双插", "cuckold": "出轨", "arab": "阿拉伯",
        "gangbang": "轮交", "swallow": "吞精", "squirting": "喷出",
        "american": "美国", "bondage": "捆绑", "beach": "海滩",
        "vintage": "复古", "femdom": "女王", "british": "英国",
        "close-up": "特写", "massage": "按摩", "chinese": "国产",
        "strip": "脱衣舞", "brazilian": "巴西", "rimming": "舔肛",
        "pissing": "尿", "cowgirl": "骑乘", "strapon": "假屌",
        "african": "非洲", "chaturbate": "直播", "fisting": "拳交",
        "nudism": "裸体", "device-bondage": "器械", "shower": "淋浴",
        "funny": "搞笑", "jewish": "犹太", "secretary": "秘书",
        "korean": "韩国", "Celebrities": "名人", "latex": "乳胶",
        "thai": "泰国", "selfshot": "自拍", "humiliation": "羞辱",
        "indian": "印度", "teacher": "教师", "irish": "爱尔兰",
        "pegging": "反攻", "italian": "意大利", "non-nude": "不裸",
        "premium": "精品",
    }
    # 兜底分类（动态取不到时用，2026-12-15 实测前列）
    FALLBACK_CATS = ["amateur", "hd", "milf", "big-tits", "big-ass", "pov",
                     "blonde", "brunette", "asian", "japanese", "chinese",
                     "latina", "ebony", "lesbian", "anal", "blowjob",
                     "creampie", "hardcore", "mature", "wife", "outdoor",
                     "public", "massage", "bdsm", "threesome", "group-sex"]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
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
            if host not in self.hosts:
                self.hosts.insert(0, host)
            self.host = host
        return None

    def getName(self):
        return "HClips"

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

    def _get(self, path):
        hit = self._cache.get(path)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        headers = {"User-Agent": self.UA, "Accept": "application/json",
                   "Accept-Language": "en-US,en;q=0.9",
                   "Accept-Encoding": "gzip, deflate",
                   "Referer": self.host + "/"}
        last_err = "未知错误"
        for host in self.hosts:
            for _ in range(2):
                remain = self._deadline - time.time()
                if remain <= 0:
                    raise TimeoutError("超过12秒总时限: " + last_err)
                url = host + path
                try:
                    if self._sess is not None:
                        r = self._sess.get(url, headers=headers,
                                           timeout=min(5, remain),
                                           verify=False)
                        status, body = r.status_code, r.content
                    else:
                        req = urllib.request.Request(url, headers=headers)
                        ctx = ssl._create_unverified_context()
                        with urllib.request.urlopen(
                                req, timeout=min(5, remain),
                                context=ctx) as resp:
                            status = resp.status
                            body = resp.read()
                            if resp.headers.get("Content-Encoding") == "gzip":
                                body = gzip.decompress(body)
                    if status != 200 or len(body) < 20:
                        last_err = "HTTP %s" % status
                        continue
                    text = body.decode("utf-8", "ignore")
                    if text.lstrip()[:1] not in "{[":
                        last_err = "非JSON响应(疑似挑战页)"
                        continue
                    self.host = host
                    self._cache[path] = (time.time(), text)
                    return text
                except Exception as e:
                    last_err = "%s: %s" % (type(e).__name__, str(e)[:80])
        raise RuntimeError(last_err)

    def _json(self, path):
        return json.loads(self._get(path))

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
            d = self._json("/api/json/categories/14400/str.all.en.json")
            for c in d.get("categories", []):
                dir_ = str(c.get("dir") or "")
                title = str(c.get("title") or dir_)
                if not dir_ or dir_ in BAD_CATS or BAD.search(title + " " + dir_):
                    continue
                cats.append((dir_, self.CAT_CN.get(dir_, title)))
            if len(cats) < 20:
                cats = []
        except Exception:
            cats = []
        if not cats:
            cats = [(d, self.CAT_CN.get(d, d)) for d in self.FALLBACK_CATS]
        self._cats = cats
        return cats

    def homeContent(self, filter=None):
        self._begin()
        classes = [{"type_id": "sort:" + s, "type_name": n}
                   for s, n in self.SORTS]
        classes += [{"type_id": "cat:" + d, "type_name": n}
                    for d, n in self._categories()]
        sort_filter = [{"key": "sort", "name": "排序",
                        "value": [{"n": n, "v": s} for s, n in self.SORTS]},
                       {"key": "type", "name": "画质",
                        "value": [{"n": "全部", "v": "all"},
                                  {"n": "高清HD", "v": "hd"}]}]
        filters = {c["type_id"]: sort_filter for c in classes
                   if c["type_id"].startswith("cat:")}
        result = {"class": classes, "filters": filters}
        try:
            result["list"] = self._videos("", "", "most-popular", 1, "all")[0]
        except Exception as e:
            result["list"] = self._fail_list(e)["list"]
        return result

    def homeVideoContent(self):
        self._begin()
        try:
            return {"list": self._videos("", "", "most-popular", 1, "all")[0]}
        except Exception as e:
            return {"list": self._fail_list(e)["list"]}

    # ---- 列表 ----
    def _item(self, v):
        title = _html.unescape(str(v.get("title") or "")).strip()
        if not title or BAD.search(title):
            return None
        remarks = str(v.get("duration") or "")
        views = v.get("video_viewed")
        if views:
            try:
                remarks += " · %s观看" % format(int(views), ",")
            except Exception:
                pass
        if (v.get("props") or {}).get("hd"):
            remarks += " · HD"
        return {"vod_id": str(v.get("video_id") or ""),
                "vod_name": title.replace("$", " ").replace("#", " "),
                "vod_pic": str(v.get("scr") or v.get("thumb") or ""),
                "vod_remarks": remarks}

    def _videos(self, section, obj, sort, page, typ):
        path = ("/api/json/videos2/7200/str/%s/60/%s.%s.%d.%s...json"
                % (sort, section, obj, page, typ or "all"))
        d = self._json(path)
        items, seen = [], set()
        for v in d.get("videos", []):
            it = self._item(v)
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                items.append(it)
        total = int(d.get("total_count") or len(items))
        pages = int(d.get("pages") or max(1, (total + 59) // 60))
        return items, total, pages

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        ext = extend if isinstance(extend, dict) else {}
        sort = str(ext.get("sort") or "most-popular")
        typ = str(ext.get("type") or "all")
        tid = str(tid or "")
        try:
            if tid.startswith("cat:"):
                items, total, pages = self._videos(
                    "categories", tid[4:], sort, page, typ)
            elif tid.startswith("sort:"):
                items, total, pages = self._videos(
                    "", "", tid[5:], page, typ)
            else:  # 裸 dir 兼容
                items, total, pages = self._videos(
                    "categories", tid, sort, page, typ)
        except Exception as e:
            return self._fail_list(e)
        if not items:
            return self._fail_list("该分类暂无内容(或已被过滤)")
        return {"page": page, "pagecount": pages, "limit": 60,
                "total": total, "list": items}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"page": page, "pagecount": 1, "limit": 60,
                    "total": 0, "list": []}
        path = ("/api/videos2.php?params=7200/str/relevance/60/search..%d.all..."
                "&s=%s" % (page, urllib.parse.quote(key)))
        try:
            d = self._json(path)
        except Exception as e:
            return self._fail_list(e)
        items, seen = [], set()
        for v in d.get("videos", []):
            it = self._item(v)
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                items.append(it)
        total = int(d.get("total_count") or len(items))
        return {"page": page, "pagecount": max(1, (total + 59) // 60),
                "limit": 60, "total": total, "list": items}

    # ---- 播放地址 ----
    def _decode_url(self, s):
        s = "".join(HOMOGLYPH.get(ch, ch) for ch in str(s or ""))
        parts = s.split(",", 1)
        def b64(x):
            x = x.strip().rstrip("~")
            return base64.b64decode(x + "=" * (-len(x) % 4)).decode(
                "utf-8", "ignore")
        path = b64(parts[0])
        if not path.startswith("/get_file/"):
            return ""
        url = self.host + path
        if len(parts) > 1 and parts[1].strip("~"):
            url += "?" + b64(parts[1])
        return url

    def _play_lines(self, vid):
        hit = self._play_cache.get(vid)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        d = self._json("/api/videofile.php?video_id=%s&lifetime=864000" % vid)
        lines = {}
        if isinstance(d, list):
            for f in d:
                fmt = str(f.get("format") or "")
                url = self._decode_url(f.get("video_url"))
                if not url:
                    continue
                name = "高清" if "_hq" in fmt else (
                    "标清" if "_tr" in fmt else fmt.strip("._mp4") or "播放")
                lines[name] = url
        if lines:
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
            return {"list": []}
        bucket = "%d/%d" % (int(vid) // 1000000 * 1000000,
                            int(vid) // 1000 * 1000)
        try:
            d = self._json("/api/json/video/86400/%s/%s.json" % (bucket, vid))
            v = d.get("video") or {}
        except Exception as e:
            return {"list": [{"vod_id": vid,
                              "vod_name": "加载失败: " + str(e)[:60],
                              "vod_pic": "", "vod_play_from": "播放",
                              "vod_play_url": "重试$" + vid}]}
        title = _html.unescape(str(v.get("title") or vid))
        cats = [c.get("title", "") for c in (v.get("categories") or {}).values()
                if c.get("dir") not in BAD_CATS
                and not BAD.search(c.get("title", ""))]
        tags = [t.get("title", "") for t in (v.get("tags") or {}).values()
                if not BAD.search(t.get("title", ""))]
        stats = v.get("statistics") or {}
        content = []
        if v.get("description"):
            content.append(str(v["description"]))
        if cats:
            content.append("分类: " + ", ".join(cats))
        if tags:
            content.append("标签: " + ", ".join(tags[:20]))
        if stats.get("viewed"):
            content.append("观看: %s 评分: %s" % (stats["viewed"],
                                                 stats.get("rating", "")))
        # 播放线路（详情顺手取直链缓存，点播放免二次请求）
        play_from, play_url = [], []
        try:
            lines = self._play_lines(vid)
        except Exception:
            lines = {}
        for name in lines:
            play_from.append(name)
            play_url.append("播放$" + vid)
        if not play_from:
            play_from, play_url = ["播放"], ["播放$" + vid]
        # 相关推荐做第二条线路
        try:
            rd = self._json(
                "/api/json/videos_related2/432000/60/%s/%s.all.1.json"
                % (bucket, vid))
            rel = []
            for rv in rd.get("videos", []):
                it = self._item(rv)
                if it and it["vod_id"] != vid:
                    rel.append("%s$%s" % (it["vod_name"][:40], it["vod_id"]))
                if len(rel) >= 20:
                    break
            if rel:
                play_from.append("相关推荐")
                play_url.append("#".join(rel))
        except Exception:
            pass
        vod = {
            "vod_id": vid, "vod_name": title,
            "vod_pic": str(v.get("thumbsrc") or v.get("thumb") or ""),
            "vod_remarks": str(v.get("duration") or ""),
            "vod_year": str(v.get("post_date") or "")[:4],
            "vod_area": ", ".join(cats[:3]),
            "vod_actor": str((v.get("user") or {}).get("username") or ""),
            "vod_director": str((v.get("channel") or {}).get("title") or ""),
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
        header = {"User-Agent": self.UA, "Referer": self.host + "/"}
        try:
            lines = self._play_lines(vid)
        except Exception:
            lines = {}
        if lines:
            url = lines.get(str(flag)) or next(iter(lines.values()))
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": header, "format": "video/mp4"}
        return {"parse": 1, "jx": 0, "playUrl": "",
                "url": self.host + "/videos/" + vid + "/",
                "header": header, "format": ""}
