# -*- coding: utf-8 -*-
"""[影视]经典推荐 jingdian_recommend.py 自己实现(2026-12-21): 榜单来自豆瓣公开网页接口
(movie.douban.com/j/search_subjects 与 new_search_subjects, 无密钥),
点开详情按片名并行查公开 MacCMS 采集接口找同名片, 只保留 m3u8/mp4 直链 parse=0;
找不到/超时在详情里明示原因。首页内置快照秒开; 移动UA; 单请求<=5s, 单次总<=12s。
与嗷呜 jar 站只学"推荐榜单+点开能播"的打法, 数据源与代码均为自写, 未搬 jar 代码/品牌/密钥。"""
import sys, re, json, time, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append("..")
        from base.spider import Spider as _Base
    except Exception:
        try:
            from spider import Spider as _Base
        except Exception:
            class _Base(object):
                pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
NAME = "[影视]经典推荐"
# 分类: (type_id, 显示名, 模式, 参数) 模式 tag=search_subjects / new=new_search_subjects
CATS = [('classic_movie', '经典电影', 'tag', 'movie|经典'), ('classic_tv', '高分剧集', 'new', '电视剧|8,10'), ('cn_movie', '华语佳片', 'tag', 'movie|华语'), ('west_movie', '欧美佳片', 'tag', 'movie|欧美'), ('anime', '经典动画', 'tag', 'movie|动画'), ('doc', '纪录片', 'tag', 'tv|纪录片'), ('hk_tv', '港剧', 'tag', 'tv|港剧'), ('us_tv', '美剧', 'tag', 'tv|美剧')]
SNAPSHOT = [{'vod_id': 't|%E8%82%96%E7%94%B3%E5%85%8B%E7%9A%84%E6%95%91%E8%B5%8E', 'vod_name': '肖申克的救赎', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2936346968.jpg', 'vod_remarks': '豆瓣9.7'}, {'vod_id': 't|%E9%9C%B8%E7%8E%8B%E5%88%AB%E5%A7%AC', 'vod_name': '霸王别姬', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2911205318.jpg', 'vod_remarks': '豆瓣9.6'}, {'vod_id': 't|%E6%B3%B0%E5%9D%A6%E5%B0%BC%E5%85%8B%E5%8F%B7', 'vod_name': '泰坦尼克号', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p457760035.jpg', 'vod_remarks': '豆瓣9.5'}, {'vod_id': 't|%E5%8D%83%E4%B8%8E%E5%8D%83%E5%AF%BB', 'vod_name': '千与千寻', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2557573348.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E7%96%AF%E7%8B%82%E5%8A%A8%E7%89%A9%E5%9F%8E', 'vod_name': '疯狂动物城', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2924128964.jpg', 'vod_remarks': '豆瓣9.3'}, {'vod_id': 't|%E9%98%BF%E7%94%98%E6%AD%A3%E4%BC%A0', 'vod_name': '阿甘正传', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p510876253.jpg', 'vod_remarks': '豆瓣9.5'}, {'vod_id': 't|%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A', 'vod_name': '星际穿越', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2614988097.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E6%A5%9A%E9%97%A8%E7%9A%84%E4%B8%96%E7%95%8C', 'vod_name': '楚门的世界', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p479682972.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E8%BF%99%E4%B8%AA%E6%9D%80%E6%89%8B%E4%B8%8D%E5%A4%AA%E5%86%B7', 'vod_name': '这个杀手不太冷', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2913554676.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E7%9B%97%E6%A2%A6%E7%A9%BA%E9%97%B4', 'vod_name': '盗梦空间', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p513344864.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E5%AF%BB%E6%A2%A6%E7%8E%AF%E6%B8%B8%E8%AE%B0', 'vod_name': '寻梦环游记', 'vod_pic': 'https://img2.doubanio.com/view/photo/s_ratio_poster/public/p2505426431.jpg', 'vod_remarks': '豆瓣9.1'}, {'vod_id': 't|%E6%B5%B7%E4%B8%8A%E9%92%A2%E7%90%B4%E5%B8%88', 'vod_name': '海上钢琴师', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2914698334.jpg', 'vod_remarks': '豆瓣9.3'}]
# 公开采集接口(http 更快), 详情/搜索并行竞速, 先到先用
CAIJI = ["http://cj.rycjapi.com/api.php/provide/vod",
         "http://api.apibdzy.com/api.php/provide/vod/",
         "http://360zy.com/api.php/provide/vod",
         "http://bfzyapi.com/api.php/provide/vod"]
BAD = re.compile(r"未成年|偷拍|乱伦|萝莉|幼女|强奸|迷奸|伦理|三级|擦边|情色|"
                 r"underage|loli|preteen|voyeur|upskirt|hidden.?cam", re.I)
DIRECT = re.compile(r"\.(m3u8|mp4)(\?|$|/)", re.I)


class _Budget(object):
    def __init__(self, total=12.0):
        self.end = time.time() + total
    def timeout(self):
        left = self.end - time.time()
        return 0 if left < 0.8 else min(5.0, left)


def _err(reason):
    return {"vod_id": "__err__", "vod_name": "\u26a0 " + str(reason)[:90],
            "vod_pic": "", "vod_remarks": "返回重试/换一片"}


_CN_NUM = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
           "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}


def _norm(s):
    s = str(s or "")
    s = re.sub(r"第([一二三四五六七八九十])季",
               lambda m: "第" + _CN_NUM[m.group(1)] + "季", s)
    return re.sub(r"[\s\u3000·:：\-—_《》\[\]【】()（）]", "", s).lower()


class Spider(_Base):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass

    def getName(self):
        return NAME

    def init(self, extend=""):
        pass

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(DIRECT.search(url or ""))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param=None):
        return [404, "text/plain", b"no proxy", {}]

    def action(self, a=""):
        return ""

    def destroy(self):
        pass

    # ---------- 网络 ----------
    def _get_json(self, url, budget, referer=""):
        t = budget.timeout()
        if not t:
            raise TimeoutError("总预算12s已用完")
        headers = {"User-Agent": UA, "Accept": "application/json,text/plain,*/*",
                   "Accept-Language": "zh-CN,zh;q=0.9"}
        if referer:
            headers["Referer"] = referer
        if requests is not None:
            r = requests.get(url, headers=headers, timeout=t)
            r.encoding = "utf-8"
            if r.status_code != 200:
                raise IOError("HTTP %s" % r.status_code)
            return r.json()
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=t) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))

    # ---------- 首页/分类 ----------
    def homeContent(self, filter=None):
        return {"class": [{"type_id": c[0], "type_name": c[1]} for c in CATS],
                "filters": {}, "list": [dict(x) for x in SNAPSHOT]}

    def homeVideoContent(self):
        return {"list": [dict(x) for x in SNAPSHOT]}

    def _douban_list(self, cat, pg, budget):
        _tid, _name, mode, arg = cat
        start = (pg - 1) * 20
        if mode == "tag":
            typ, tag = arg.split("|", 1)
            url = ("https://movie.douban.com/j/search_subjects?type=%s&tag=%s"
                   "&sort=recommend&page_limit=20&page_start=%d"
                   % (typ, urllib.parse.quote(tag), start))
            rows = self._get_json(url, budget, "https://movie.douban.com/explore").get("subjects") or []
        else:
            tags, rng = arg.split("|", 1)
            url = ("https://movie.douban.com/j/new_search_subjects?sort=T&range=%s"
                   "&tags=%s&start=%d" % (rng, urllib.parse.quote(tags), start))
            rows = self._get_json(url, budget, "https://movie.douban.com/explore").get("data") or []
        out = []
        for x in rows:
            title = (x.get("title") or "").strip()
            if not title or BAD.search(title):
                continue
            rem = ("豆瓣" + x["rate"]) if x.get("rate") else (x.get("episodes_info") or "")
            out.append({"vod_id": "t|" + urllib.parse.quote(title),
                        "vod_name": title, "vod_pic": x.get("cover") or "",
                        "vod_remarks": rem})
        return out

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        cat = next((c for c in CATS if c[0] == str(tid)), CATS[0])
        budget = _Budget()
        try:
            try:
                lst = self._douban_list(cat, pg, budget)
            except Exception:
                if budget.timeout() < 1.5:
                    raise
                lst = self._douban_list(cat, pg, budget)
            if not lst:
                lst = [_err("该榜单暂无数据(豆瓣接口返回空), 换个分类试试")]
            return {"page": pg, "pagecount": pg + 1, "limit": len(lst),
                    "total": 9999, "list": lst}
        except Exception as e:
            return {"page": pg, "pagecount": 1, "limit": 1, "total": 1,
                    "list": [_err("榜单加载失败: %s, 请重试" % type(e).__name__)]}

    # ---------- 采集竞速找片 ----------
    def _caiji_search(self, title, budget):
        """并行查公开采集, 返回 (最佳匹配行, 错误说明)。"""
        results, errors = [], []
        lock = threading.Lock()
        want = _norm(title)

        def score(row):
            name = row.get("vod_name") or ""
            if BAD.search(name) or BAD.search(row.get("type_name") or ""):
                return -1
            n = _norm(re.sub(r"\[(电影解说|解说)\]|（[^）]*版）|\([^)]*版\)", "", name))
            if n == want:
                s = 100
            elif want and (want in n or n in want):
                s = 60
            else:
                return -1
            if "解说" in name:
                s -= 40
            if DIRECT.search(row.get("vod_play_url") or ""):
                s += 10
            return s

        def one(api):
            try:
                sep = "&" if "?" in api else "?"
                d = self._get_json(api + sep + "ac=detail&wd=" + urllib.parse.quote(kw), budget)
                for row in (d.get("list") or [])[:20]:
                    s = score(row)
                    if s > 0:
                        with lock:
                            results.append((s, row))
            except Exception as e:
                with lock:
                    errors.append("%s:%s" % (urllib.parse.urlparse(api).netloc, type(e).__name__))

        kw = re.split(r"第[一二三四五六七八九十\d]+季|·", title)[0].strip()
        if len(kw) < 2:
            kw = title
        for _round in range(2):
            ths = [threading.Thread(target=one, args=(a,), daemon=True) for a in CAIJI]
            for th in ths:
                th.start()
            for th in ths:
                th.join(max(0.05, budget.end - time.time()))
                if results and max(s for s, _ in results) >= 100:
                    break
            if results or budget.timeout() < 2:
                break
        if results:
            results.sort(key=lambda x: -x[0])
            return results[0][1], ""
        return None, ("; ".join(errors) or "采集接口无同名片")

    @staticmethod
    def _play_lines(row):
        froms = (row.get("vod_play_from") or "").split("$$$")
        urls = (row.get("vod_play_url") or "").split("$$$")
        keep_from, keep_url, seen = [], [], set()
        for i, group in enumerate(urls):
            eps = []
            for ep in group.split("#"):
                if "$" not in ep:
                    continue
                label, link = ep.split("$", 1)
                link = link.strip()
                if not DIRECT.search(link) or link in seen:
                    continue
                seen.add(link)
                eps.append("%s$%s" % (re.sub(r"[$#~|]", " ", label).strip()[:40] or "播放", link))
            if eps:
                keep_from.append(froms[i] if i < len(froms) and froms[i] else "线路%d" % (len(keep_from) + 1))
                keep_url.append("#".join(eps))
        return "$$$".join(keep_from), "$$$".join(keep_url)

    # ---------- 详情/搜索/播放 ----------
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        if vid == "__err__" or not vid.startswith("t|"):
            return {"list": [dict(_err("上一步加载失败, 返回重试"),
                                  vod_play_from="提示", vod_play_url="返回重试$none")]}
        title = urllib.parse.unquote(vid[2:])
        budget = _Budget()
        row, err = self._caiji_search(title, budget)
        if not row:
            return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": "",
                              "vod_content": "没找到可播线路: " + err + "。可换一片或稍后重试。",
                              "vod_play_from": "提示",
                              "vod_play_url": "暂无线路,换一片$none"}]}
        play_from, play_url = self._play_lines(row)
        if not play_url:
            return {"list": [{"vod_id": vid, "vod_name": title,
                              "vod_pic": row.get("vod_pic") or "",
                              "vod_content": "找到同名片但线路不是直链(m3u8/mp4), 播不了, 请换一片。",
                              "vod_play_from": "提示",
                              "vod_play_url": "无直链线路,换一片$none"}]}
        content = re.sub(r"<[^>]+>", " ", row.get("vod_content") or "")
        return {"list": [{"vod_id": vid, "vod_name": row.get("vod_name") or title,
                          "vod_pic": row.get("vod_pic") or "",
                          "vod_year": str(row.get("vod_year") or ""),
                          "vod_area": row.get("vod_area") or "",
                          "vod_actor": row.get("vod_actor") or "",
                          "vod_director": row.get("vod_director") or "",
                          "vod_content": html.unescape(content).strip(),
                          "vod_play_from": play_from, "vod_play_url": play_url}]}

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"page": 1, "pagecount": 1, "limit": 1, "total": 1,
                    "list": [_err("搜索词为空或不合规")]}
        budget = _Budget()
        row, err = self._caiji_search(key, budget)
        if row:
            lst = [{"vod_id": "t|" + urllib.parse.quote(row.get("vod_name") or key),
                    "vod_name": row.get("vod_name") or key,
                    "vod_pic": row.get("vod_pic") or "",
                    "vod_remarks": str(row.get("vod_year") or "")}]
        else:
            lst = [_err("没搜到「%s」: %s" % (key, err))]
        return {"page": 1, "pagecount": 1, "limit": len(lst), "total": len(lst), "list": lst}

    def playerContent(self, flag, ids, vipFlags=None):
        url = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        if not url or url == "none":
            return {"parse": 0, "jx": 0, "url": "", "header": {},
                    "msg": "该线路不可用, 原因见详情页提示"}
        if not DIRECT.search(url):
            return {"parse": 0, "jx": 0, "url": "", "header": {},
                    "msg": "不是直链(m3u8/mp4), 本站只播直链"}
        return {"parse": 0, "jx": 0, "url": url,
                "header": {"User-Agent": UA, "Accept-Encoding": "identity"}}
