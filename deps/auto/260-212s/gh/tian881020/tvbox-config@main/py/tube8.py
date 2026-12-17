# -*- coding: utf-8 -*-
"""
Tube8 TVBox Python 源 v1 (在线源写法, 2026-12-17 实测; 原定 DrTuber 本机链路
 player_config 反复超时且 gcdn 直链 403, HQporner 403, 故换 Tube8)
实测: www.tube8.com SSR; 首页 / (62卡); 特殊榜单 最新 /newest.html/ 翻页 /newest/page/N/,
 最多观看 /mostviewed.html/ 翻页 /most-viewed/page/N/, 最高评分 /top.html/ 翻页 /top/page/N/,
 最长 /longest.html/ 翻页 /longest/page/N/; 分类 /categories.html 共75栏, 过滤
 teens/youngandold/stepfantasy 后72栏+4榜单=76栏; 分类页 /cat/<slug>/ 翻页 ?page=N (31卡/页);
 搜索 /searches.html/?q=词 翻页 &page=N; 详情 /porn-video/<id>/, 页内 mediaDefinitions
 给 /media/hls/?s= 与 /media/mp4/?s= 接口, 返回多清晰度 JSON (HLS 240-1080 / MP4 240-1080,
 签名时效现取勿缓存地址); 卡片封面 data-poster, 时长 .video-duration。
未成年/偷拍/乱伦分类不设+标题过滤(BAD); 首页快照秒开+后台刷新;
手机规格移动UA/5s单请求/12s总时限/失败显示原因/失败不缓存; vod_id 只存稳定数字id。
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

HOST = "https://www.tube8.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|babysitter|"
                 r"daughter|sister|brother|\bsons?\b|\bsis\b|\bbro\b|step|incest|family|\bmoms?\b|mother|taboo|"
                 r"\bdad\b|daddy|uncle|aunt|cousin|voyeur|hidden|spy cam|upskirt|rape|forced|"
                 r"sleeping|passed out|drunk|unconscious|barely legal|"
                 r"\b1[0-7]\s*(yo|years? old)\b|萝莉|少女|学生|乱伦|偷拍|偷窥|未成年", re.I)
CATS = [('newest', '最新'), ('mostviewed', '最多观看'), ('top', '最高评分'), ('longest', '最长'), ('lesbian', '女同'), ('amateur', '素人'), ('mature', '成熟'), ('anal', '肛交'), ('milf', '熟女'), ('creampie', '内射'), ('doublepenetration', '双插'), ('bondage', '捆绑'), ('gangbang', '群交'), ('blowjob', '口交'), ('bigdick', '大屌'), ('masturbation', '自慰'), ('bigtits', '巨乳'), ('hardcore', '硬核'), ('arab', '阿拉伯'), ('asian', '亚洲'), ('bbw', '丰满'), ('bigass', '美臀'), ('blonde', '金发'), ('brazilian', '巴西'), ('brunette', '褐发'), ('bukkake', '颜射'), ('cartoon', '卡通'), ('casting', '试镜'), ('celebrity', '名人'), ('college', '大学'), ('compilation', '合集'), ('cosplay', '角色扮演'), ('cuckold', '绿帽'), ('cumshot', '射精'), ('ebony', '黑人'), ('erotic', '情色'), ('feet', '足交'), ('femaleorgasm', '女性高潮'), ('fetish', '恋物'), ('fingering', '指交'), ('fisting', '拳交'), ('french', '法国'), ('funny', '搞笑'), ('german', '德国'), ('group', '多人'), ('handjob', '手交'), ('hd', '高清'), ('hentai', '动漫'), ('indian', '印度'), ('interracial', '跨种族'), ('japanese', '日本'), ('latina', '拉丁'), ('massage', '按摩'), ('orgy', '派对'), ('parody', '恶搞'), ('party', '聚会'), ('pissing', '尿'), ('popular-with-women', '女性热门'), ('pov', '第一视角'), ('public', '公共'), ('pussy-licking', '舔阴'), ('reality', '真人秀'), ('redhead', '红发'), ('rough', '粗暴'), ('small-tits', '贫乳'), ('solomale', '男独'), ('squirting', '潮吹'), ('strip', '脱衣'), ('striptease', '脱衣舞'), ('threesome', '三人'), ('toys', '玩具'), ('transgender', '跨性别'), ('verifiedamateurs', '认证素人'), ('vintage', '复古'), ('virtualreality', 'VR'), ('webcam', '直播秀')]
SNAP_B64 = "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"
SPECIAL = {"newest": ("/newest.html/", "/newest/page/%d/"),
           "mostviewed": ("/mostviewed.html/", "/most-viewed/page/%d/"),
           "top": ("/top.html/", "/top/page/%d/"),
           "longest": ("/longest.html/", "/longest/page/%d/")}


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
        self._detail = {}

    def getName(self):
        return "Tube8"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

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
    def _get(self, path, deadline=None, referer=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline:
                break
            try:
                if requests is not None:
                    r = requests.get(url, headers=headers, timeout=5)
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        if resp.status != 200:
                            raise IOError("HTTP %s" % resp.status)
                        text = resp.read().decode("utf-8", "ignore")
                if not text.strip():
                    raise IOError("空响应")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("请求超时(12s总时限)")

    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="/porn-video/(\d+)/"[^>]*data-poster=\'([^\']+)\''
            r'.*?alt="([^"]*)".*?video-duration[^>]*>\s*<span>\s*([0-9:]+)', re.S)
        for vid, pic, name, dur in pat.findall(text):
            name = html.unescape(name).strip()
            pic = html.unescape(pic).strip()
            if vid in seen or not name or BAD.search(name):
                continue
            seen.add(vid)
            if pic.startswith("//"):
                pic = "https:" + pic
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": pic, "vod_remarks": dur})
        return out

    def _fail(self, pg, e):
        msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
        return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                "list": [{"vod_id": "no_data", "vod_name": msg,
                          "vod_pic": "", "vod_remarks": "点返回重试"}]}

    def _page(self, cards, pg):
        return {"page": pg, "pagecount": pg + 1 if cards else pg,
                "limit": len(cards) or 1, "total": 9999, "list": cards}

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
            cards = self._cards(self._get("/", deadline=time.time() + 12))
            if cards:
                self._snap = cards[:36]
        except Exception:
            pass

    def homeContent(self, filter=None):
        threading.Thread(target=self._refresh_home, daemon=True).start()
        return {"class": [{"type_id": k, "type_name": v} for k, v in CATS],
                "filters": {}, "list": self._snapshot()}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "newest")
        deadline = time.time() + 12
        try:
            if tid in SPECIAL:
                first, rest = SPECIAL[tid]
                path = first if pg == 1 else rest % pg
            else:
                if BAD.search(tid):
                    raise IOError("该分类已过滤")
                path = "/cat/%s/" % urllib.parse.quote(tid)
                if pg > 1:
                    path += "?page=%d" % pg
            cards = self._cards(self._get(path, deadline))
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
        deadline = time.time() + 12
        try:
            if not str(key or "").strip():
                raise IOError("搜索词为空")
            if BAD.search(str(key)):
                raise IOError("该搜索词已过滤")
            path = "/searches.html/?q=" + urllib.parse.quote(str(key).strip())
            if pg > 1:
                path += "&page=%d" % pg
            cards = self._cards(self._get(path, deadline))
            if not cards:
                raise IOError("无搜索结果")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    # ---------- 详情/播放 ----------
    def _detail_data(self, vid, deadline):
        hit = self._detail.get(vid)
        if hit and time.time() - hit[0] < 90:
            return hit[1]
        text = self._get("/porn-video/%s/" % vid, deadline)
        title = ""
        m = re.search(r'property="og:title" content="([^"]+)"', text)
        if m:
            title = html.unescape(m.group(1))
            title = re.sub(r"\s*(Porn Videos\s*-\s*Tube8|\|\s*Tube8.*)$", "", title).strip()
        pic = ""
        m = re.search(r'property="og:image" content="([^"]+)"', text)
        if m:
            pic = html.unescape(m.group(1))
        dur = ""
        m = re.search(r'"video_duration":"(\d+)"', text)
        if m:
            sec = int(m.group(1))
            dur = "%d:%02d" % (sec // 60, sec % 60)
        defs = []
        m = re.search(r'"mediaDefinitions":(\[.*?\]),"video_unavailable', text, re.S)
        if m:
            try:
                defs = json.loads(m.group(1))
            except Exception:
                defs = []
        data = {"title": title or vid, "pic": pic, "dur": dur, "defs": defs}
        if defs:
            self._detail[vid] = (time.time(), data)
        return data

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
            d = self._detail_data(vid, deadline)
            if BAD.search(d["title"]):
                raise IOError("该内容已过滤")
            if not d["defs"]:
                raise IOError("详情无播放数据(可能地区不可用)")
            vod = {"vod_id": vid, "vod_name": d["title"], "vod_pic": d["pic"],
                   "vod_remarks": d["dur"], "vod_content": "",
                   "vod_play_from": "Tube8", "vod_play_url": "播放$" + vid}
            return {"list": [vod]}
        except Exception as e:
            msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
            return {"list": [{"vod_id": vid or "no_data", "vod_name": msg,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_play_from": "Tube8",
                              "vod_play_url": "播放$" + (vid or "no_data")}]}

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
            d = self._detail_data(vid, deadline)
            # 优先 HLS 接口, 其次 MP4; 接口返回多清晰度, 取最高档
            last = None
            for fmt in ("hls", "mp4"):
                for item in d["defs"]:
                    if item.get("format") != fmt or not item.get("videoUrl"):
                        continue
                    try:
                        raw = self._get(item["videoUrl"], deadline,
                                        referer=self.host + "/porn-video/%s/" % vid)
                        opts = json.loads(raw)
                        opts = [o for o in opts if o.get("videoUrl")]
                        if not opts:
                            continue
                        def q(o):
                            try:
                                return int(o.get("quality") or 0)
                            except Exception:
                                return 0
                        best = max(opts, key=q)
                        url = best["videoUrl"].replace("\\/", "/")
                        return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                                "header": {"User-Agent": UA,
                                           "Referer": self.host + "/"}}
                    except Exception as e:
                        last = e
            raise last or IOError("无可用播放地址")
        except Exception as e:
            # 失败不返回空地址: parse:1 交壳嗅探详情页, 并在 url 保留页面
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/porn-video/%s/" % (vid or ""),
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "msg": "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)}
