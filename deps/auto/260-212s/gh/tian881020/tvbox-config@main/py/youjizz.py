# -*- coding: utf-8 -*-
"""
YouJizz TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
实测: www.youjizz.com SSR; 首页/榜单 /most-popular|newest-clips|trending|
 highdefinition|top-rated|top-rated-week|top-rated-month/<页>.html (24卡/页);
 官方分类共49栏 /categories/<slug>-<页>.html, 过滤 teen/family/sister/step*/
 taboo/sleeping/daddy 等11栏后38栏; 另从 /tags/ 全表(12078标签)精选120个
 安全标签栏 /tags/<slug>-<页>.html; 合计 7榜单+38分类+120标签=165栏;
 搜索 /search/<词连字符>-<页>.html (中文词走 /search?q= 跳转);
 详情 /videos/x-<id>.html (纯id可达), 页内 var dataEncodings 给多清晰度
 MP4(240-1080, cdne-mobile) + HLS(master.m3u8, abre-videos) 签名链,
 现取不缓存; 相关推荐11卡同卡片结构, 做第二线路;
 卡片 data-videoId + img data-original + agego-content-title + span.time。
未成年/偷拍/乱伦/强奸分类不设+标题过滤(BAD)+搜索词过滤;
首页快照秒开+后台刷新; 手机规格移动UA/5s单请求/12s总时限/
失败显示原因/失败不缓存; vod_id 只存稳定数字id。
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

HOST = "https://www.youjizz.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|babysitter|"
                 r"daughter|sister|brother|\bsons?\b|\bsis\b|\bbro\b|step|incest|family|\bmoms?\b|mother|taboo|"
                 r"\bdad\b|daddy|uncle|aunt|cousin|voyeur|hidden cam|spy cam|spycam|upskirt|rape|forced|"
                 r"non[- ]?consensual|sleeping|passed out|drunk|unconscious|barely legal|"
                 r"\b1[0-7]\s*(yo|years? old)\b|萝莉|少女|学生|乱伦|偷拍|偷窥|未成年|强奸", re.I)
# tid: 榜单原slug / c-<官方分类> / t-<标签>
CATS = [('most-popular', '最多观看'), ('newest-clips', '最新'), ('trending', '热门趋势'), ('highdefinition', '高清'), ('top-rated', '最高评分'), ('top-rated-week', '本周最高'), ('top-rated-month', '本月最高'), ('c-milf', '熟女'), ('c-amateur', '素人'), ('c-anal', '肛交'), ('c-asian', '亚洲'), ('c-japanese', '日本'), ('c-japanese-uncensored', '日本无码'), ('c-japanese-wife', '日本人妻'), ('c-lesbian', '女同'), ('c-mature', '成熟'), ('c-big-tits', '巨乳'), ('c-blonde', '金发'), ('c-latina', '拉丁'), ('c-ebony', '黑人'), ('c-bbc', 'BBC'), ('c-blacked', '黑人调教'), ('c-interracial', '跨种族'), ('c-pinay', '菲律宾'), ('c-pov', '第一视角'), ('c-massage', '按摩'), ('c-creampie', '内射'), ('c-gangbang', '群交'), ('c-threesome', '三人'), ('c-compilation', '合集'), ('c-casting', '试镜'), ('c-cheating', '出轨'), ('c-homemade', '自拍素人'), ('c-hentai', '动漫'), ('c-vintage', '复古'), ('c-superheroine', '女英雄'), ('c-ai-generated', 'AI生成'), ('c-ai', 'AI'), ('c-czech-streets', '捷克街头'), ('c-private-society', '私人会所'), ('c-brandi-love', 'Brandi Love'), ('c-cory-chase', 'Cory Chase'), ('c-riley-reid', 'Riley Reid'), ('c-nvg', 'NVG'), ('c-no-title', '无题'), ('t-blowjob', '口交'), ('t-big-ass', '美臀'), ('t-hardcore', '硬核'), ('t-deepthroat', '深喉'), ('t-cumshot', '射精'), ('t-facial', '颜射'), ('t-bukkake', '轮射'), ('t-orgy', '派对群交'), ('t-group-sex', '多人'), ('t-double-penetration', '双插'), ('t-squirting', '潮吹'), ('t-masturbation', '自慰'), ('t-solo-female', '女独'), ('t-solo', '独角'), ('t-fingering', '指交'), ('t-handjob', '手交'), ('t-footjob', '足交'), ('t-feet', '恋足'), ('t-fetish', '恋物'), ('t-bondage', '捆绑'), ('t-bdsm', 'BDSM'), ('t-femdom', '女S'), ('t-spanking', '打屁股'), ('t-stockings', '丝袜'), ('t-pantyhose', '连裤袜'), ('t-lingerie', '内衣'), ('t-heels', '高跟鞋'), ('t-latex', '乳胶'), ('t-leather', '皮革'), ('t-cosplay', '角色扮演'), ('t-maid', '女仆'), ('t-secretary', '秘书'), ('t-housewife', '家庭主妇'), ('t-wife', '人妻'), ('t-hotwife', '热妻'), ('t-girlfriend', '女友'), ('t-cuckold', '绿帽'), ('t-swingers', '换妻'), ('t-oil', '精油'), ('t-shower', '淋浴'), ('t-bath', '浴缸'), ('t-public', '公共'), ('t-outdoor', '户外'), ('t-office', '办公室'), ('t-kitchen', '厨房'), ('t-bedroom', '卧室'), ('t-hotel', '酒店'), ('t-car', '车内'), ('t-party', '派对'), ('t-club', '夜店'), ('t-beach', '海滩'), ('t-pool', '泳池'), ('t-gym', '健身房'), ('t-yoga', '瑜伽'), ('t-bikini', '比基尼'), ('t-ass-to-mouth', '肛口'), ('t-rimming', '舔肛'), ('t-pegging', '女攻'), ('t-strap-on', '穿戴式'), ('t-toys', '玩具'), ('t-dildo', '假阳具'), ('t-vibrator', '振动棒'), ('t-female-orgasm', '女性高潮'), ('t-orgasm', '高潮'), ('t-pussy-licking', '舔阴'), ('t-cunnilingus', '口阴'), ('t-facesitting', '坐脸'), ('t-titjob', '乳交'), ('t-big-cock', '大屌'), ('t-huge-cock', '巨屌'), ('t-small-tits', '贫乳'), ('t-huge-tits', '超巨乳'), ('t-natural-tits', '天然乳'), ('t-big-natural-tits', '天然巨乳'), ('t-fake-tits', '隆乳'), ('t-hairy-pussy', '多毛'), ('t-shaved', '剃毛'), ('t-tattoo', '纹身'), ('t-glasses', '眼镜娘'), ('t-redhead', '红发'), ('t-brunette', '褐发'), ('t-indian', '印度'), ('t-korean', '韩国'), ('t-chinese', '中国'), ('t-thai', '泰国'), ('t-filipina', '菲律宾女'), ('t-arab', '阿拉伯'), ('t-russian', '俄罗斯'), ('t-german', '德国'), ('t-french', '法国'), ('t-italian', '意大利'), ('t-spanish', '西班牙'), ('t-brazilian', '巴西'), ('t-mexican', '墨西哥'), ('t-cartoon', '卡通'), ('t-anime', '二次元'), ('t-vr', 'VR'), ('t-1080p', '1080P'), ('t-hd', 'HD高清'), ('t-webcam', '直播秀'), ('t-striptease', '脱衣舞'), ('t-erotic', '情色'), ('t-romantic', '浪漫'), ('t-kissing', '接吻'), ('t-close-up', '特写'), ('t-audition', '海选'), ('t-interview', '访谈'), ('t-couple', '情侣'), ('t-real-couple', '真实情侣'), ('t-girl-on-girl', '女女'), ('t-lesbian-scissoring', '磨豆腐'), ('t-rough-sex', '粗暴'), ('t-passionate', '激情'), ('t-breeding', '播种'), ('t-gagging', '干呕'), ('t-sloppy-blowjob', '湿口'), ('t-throatpie', '喉射'), ('t-cum-on-face', '射脸'), ('t-cum-on-tits', '射乳'), ('t-cum-on-ass', '射臀')]
SNAP_B64 = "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"
SPECIAL = {"most-popular", "newest-clips", "trending", "highdefinition",
           "top-rated", "top-rated-week", "top-rated-month"}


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
        return "YouJizz"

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
    def _get(self, path, deadline=None, referer=None, use_cache=True):
        url = path if path.startswith("http") else self.host + path
        if use_cache:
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
                if use_cache:
                    self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("请求超时(12s总时限)")

    def _cards(self, text):
        out, seen = [], set()
        for block in text.split('video-thumb" data-videoId="')[1:]:
            m = re.match(r'(\d+)"', block)
            if not m:
                continue
            vid = m.group(1)
            pm = re.search(r'data-original="([^"]+)"', block)
            tm = re.search(r'agego-content-title[^"]*">([^<]+)</a>', block)
            dm = re.search(r'<span class="time">.*?(?:&nbsp;|\s)([0-9]+(?::[0-9]{2})+)</span>',
                           block, re.S)
            if not tm:
                continue
            name = html.unescape(tm.group(1)).strip()
            pic = html.unescape(pm.group(1)).strip() if pm else ""
            if vid in seen or not name or BAD.search(name):
                continue
            seen.add(vid)
            if pic.startswith("//"):
                pic = "https:" + pic
            remarks = dm.group(1) if dm else ""
            if 'class="i-hd"' in block:
                remarks = (remarks + " HD").strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": pic, "vod_remarks": remarks})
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
            cards = self._cards(self._get("/most-popular/1.html",
                                          deadline=time.time() + 12))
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
        tid = str(tid or "most-popular")
        deadline = time.time() + 12
        try:
            if BAD.search(tid):
                raise IOError("该分类已过滤")
            if tid in SPECIAL:
                path = "/%s/%d.html" % (tid, pg)
            elif tid.startswith("c-"):
                path = "/categories/%s-%d.html" % (
                    urllib.parse.quote(tid[2:]), pg)
            elif tid.startswith("t-"):
                path = "/tags/%s-%d.html" % (urllib.parse.quote(tid[2:]), pg)
            else:
                raise IOError("未知分类")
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
            key = str(key or "").strip()
            if not key:
                raise IOError("搜索词为空")
            if BAD.search(key):
                raise IOError("该搜索词已过滤")
            slug = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")
            if slug:
                path = "/search/%s-%d.html" % (urllib.parse.quote(slug), pg)
            elif pg == 1:
                path = "/search?q=" + urllib.parse.quote(key)
            else:
                raise IOError("该搜索词不支持翻页")
            cards = self._cards(self._get(path, deadline))
            if not cards:
                raise IOError("无搜索结果")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    # ---------- 详情/播放 ----------
    def _detail_data(self, vid, deadline, fresh=False):
        if not fresh:
            hit = self._detail.get(vid)
            if hit and time.time() - hit[0] < 90:
                return hit[1]
        text = self._get("/videos/x-%s.html" % vid, deadline,
                         use_cache=not fresh)
        title = ""
        m = re.search(r'property="og:title" content="([^"]+)"', text)
        if m:
            title = html.unescape(m.group(1)).strip()
        pic = ""
        m = re.search(r'property="og:image" content="([^"]+)"', text)
        if m:
            pic = html.unescape(m.group(1)).strip()
            if pic.startswith("//"):
                pic = "https:" + pic
        dur = ""
        m = re.search(r'data-length="(\d+)"', text)
        if m:
            sec = int(m.group(1))
            dur = "%d:%02d" % (sec // 60, sec % 60)
        encs = []
        m = re.search(r"var dataEncodings = (\[.*?\]);", text, re.S)
        if m:
            try:
                encs = json.loads(m.group(1))
            except Exception:
                encs = []
        related = [c for c in self._cards(text) if c["vod_id"] != vid][:12]
        data = {"title": title or vid, "pic": pic, "dur": dur,
                "encs": encs, "related": related}
        if encs and not fresh:
            # 只缓存元数据, 不缓存签名播放链
            meta = dict(data)
            meta["encs"] = [1]
            self._detail[vid] = (time.time(), meta)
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
            if not d["encs"]:
                raise IOError("详情无播放数据(可能地区不可用)")
            play_from = "YouJizz"
            play_url = "播放$" + vid
            if d["related"]:
                rel = "#".join(
                    "%s$%s" % (re.sub(r"[$#]", " ", c["vod_name"])[:40],
                                c["vod_id"])
                    for c in d["related"])
                play_from += "$$$相关推荐"
                play_url += "$$$" + rel
            vod = {"vod_id": vid, "vod_name": d["title"], "vod_pic": d["pic"],
                   "vod_remarks": d["dur"], "vod_content": "",
                   "vod_play_from": play_from, "vod_play_url": play_url}
            return {"list": [vod]}
        except Exception as e:
            msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
            return {"list": [{"vod_id": vid or "no_data", "vod_name": msg,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_play_from": "YouJizz",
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
            # 签名链现取, 不走任何缓存
            d = self._detail_data(vid, deadline, fresh=True)
            mp4 = [e for e in d["encs"]
                   if str(e.get("quality", "")).isdigit()
                   and ".mp4?" in str(e.get("filename", ""))]
            hls = [e for e in d["encs"]
                   if ".m3u8" in str(e.get("filename", ""))]
            pick = None
            if mp4:
                pick = max(mp4, key=lambda e: int(e["quality"]))
            elif hls:
                auto = [e for e in hls if e.get("quality") == "Auto"]
                pick = auto[0] if auto else max(
                    [e for e in hls if str(e.get("quality", "")).isdigit()],
                    key=lambda e: int(e["quality"]))
            if not pick:
                raise IOError("无可用播放地址")
            url = str(pick["filename"]).replace("\\/", "/")
            if url.startswith("//"):
                url = "https:" + url
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA,
                               "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/videos/x-%s.html" % (vid or ""),
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "msg": "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)}
