# -*- coding: utf-8 -*-
"""[影视]下饭推荐 xiafan_recommend.py 自己实现(2026-12-21): 榜单来自豆瓣公开网页接口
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
NAME = "[影视]下饭推荐"
# 分类: (type_id, 显示名, 模式, 参数) 模式 tag=search_subjects / new=new_search_subjects
CATS = [('variety', '下饭综艺', 'tag', 'tv|综艺'), ('comedy', '喜剧电影', 'new', '电影,喜剧|7,10'), ('doc', '纪录片', 'tag', 'tv|纪录片'), ('cn_tv', '国产剧', 'tag', 'tv|国产剧'), ('hot_movie', '热门电影', 'tag', 'movie|热门'), ('anime', '动画电影', 'tag', 'movie|动画'), ('kr_tv', '韩剧', 'tag', 'tv|韩剧'), ('cold', '冷门佳片', 'tag', 'movie|冷门佳片')]
SNAPSHOT = [{'vod_id': 't|%E7%8E%B0%E5%9C%A8%E5%B0%B1%E5%87%BA%E5%8F%91%20%E7%AC%AC%E4%BA%8C%E5%AD%A3', 'vod_name': '现在就出发 第二季', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2914647358.jpg', 'vod_remarks': '豆瓣8.8'}, {'vod_id': 't|%E8%8A%B1%E5%84%BF%E4%B8%8E%E5%B0%91%E5%B9%B4%C2%B7%E4%B8%9D%E8%B7%AF%E5%AD%A3', 'vod_name': '花儿与少年·丝路季', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2900797398.jpg', 'vod_remarks': '豆瓣9.3'}, {'vod_id': 't|%E7%B2%89%E9%9B%84%E6%95%91%E5%85%B5%20%E7%AC%AC%E4%B9%9D%E5%AD%A3', 'vod_name': '粉雄救兵 第九季', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2937610199.jpg', 'vod_remarks': '豆瓣8.1'}, {'vod_id': 't|%E5%96%9C%E5%89%A7%E4%B9%8B%E7%8E%8B%E5%8D%95%E5%8F%A3%E5%AD%A3', 'vod_name': '喜剧之王单口季', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2911851430.jpg', 'vod_remarks': '豆瓣8.2'}, {'vod_id': 't|%E5%86%8D%E8%A7%81%E7%88%B1%E4%BA%BA%20%E7%AC%AC%E5%9B%9B%E5%AD%A3', 'vod_name': '再见爱人 第四季', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2914330680.jpg', 'vod_remarks': '豆瓣6.5'}, {'vod_id': 't|%E6%98%8E%E6%98%9F%E5%A4%A7%E4%BE%A6%E6%8E%A2%20%E7%AC%AC%E4%BA%94%E5%AD%A3', 'vod_name': '明星大侦探 第五季', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2574618624.jpg', 'vod_remarks': '豆瓣8.3'}, {'vod_id': 't|%E5%96%9C%E4%BA%BA%E5%A5%87%E5%A6%99%E5%A4%9C', 'vod_name': '喜人奇妙夜', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2909967290.jpg', 'vod_remarks': '豆瓣7.6'}, {'vod_id': 't|%E6%80%9D%E6%83%B3%E9%AA%8C%E8%AF%81%E5%8C%BA%E5%9F%9F%EF%BC%9AThe%20Community', 'vod_name': '思想验证区域：The Community', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2903848858.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E6%98%8E%E6%98%9F%E5%A4%A7%E4%BE%A6%E6%8E%A2%20%E7%AC%AC%E4%B8%80%E5%AD%A3', 'vod_name': '明星大侦探 第一季', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2328705965.jpg', 'vod_remarks': '豆瓣9.4'}, {'vod_id': 't|%E9%BB%91%E7%99%BD%E5%8E%A8%E5%B8%88%EF%BC%9A%E6%96%99%E7%90%86%E9%98%B6%E7%BA%A7%E6%88%98%E4%BA%89%20%E7%AC%AC%E4%B8%80%E5%AD%A3', 'vod_name': '黑白厨师：料理阶级战争 第一季', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2926846435.jpg', 'vod_remarks': '豆瓣8.7'}, {'vod_id': 't|%E5%85%8B%E6%8B%89%E5%85%8B%E6%A3%AE%E7%9A%84%E5%86%9C%E5%9C%BA%20%E7%AC%AC%E4%B8%89%E5%AD%A3', 'vod_name': '克拉克森的农场 第三季', 'vod_pic': 'https://img2.doubanio.com/view/photo/s_ratio_poster/public/p2907412231.jpg', 'vod_remarks': '豆瓣9.6'}, {'vod_id': 't|%E5%BF%AB%E4%B9%90%E5%86%8D%E5%87%BA%E5%8F%91', 'vod_name': '快乐再出发', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2885753659.jpg', 'vod_remarks': '豆瓣9.6'}]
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
