# -*- coding: utf-8 -*-
"""
森之屋动漫 TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
站: https://senfun.in (森之屋动漫, SSR, 首页~1.4-1.9s)
分类: /show/{tv|movie|west}.html?page=N&class=&area=&year= (TV动画251页/剧场版89页/欧美49页)
详情: /voddetail/{id}.html 分集 /vodwatch/{id}/{ep}.html
播放: GET /_senfun_plays/{id}/{ep} -> JSON video_plays[].play_data 为 m3u8 直链(多源,取首个)
搜索: /search.html?wd=词 (无分页)
卡片: a.module-poster-item / 搜索 div.module-card-item, 封面 data-original=/pic/small/{id}.jpg
首页快照秒开+后台刷新; 移动UA; 5s单请求/12s总时限; 失败显示「加载失败:原因」且不缓存。
候选淘汰记录: 风车动漫 ditaier.com 全站停播跳正版; 橘子动漫 mgnacg.com 解析服
 play.mknacg.top:8585 本机超时无法验直链。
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

HOST = "https://senfun.in"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CLASSES = [("tv", "TV动画"), ("movie", "剧场版"), ("west", "欧美动画")]
GENRES = [("qi-huan", "奇幻"), ("mao-xian", "冒险"), ("ju-qing", "剧情"),
          ("gao-xiao", "搞笑"), ("ai-qing", "爱情"), ("xuan-yi", "悬疑"),
          ("qing-chun", "青春"), ("re-xue", "热血"), ("zhi-yu", "治愈"),
          ("fan-zui", "犯罪"), ("yun-dong", "运动"), ("xiao-yuan", "校园"),
          ("bai-he", "百合"), ("pao-mian-fan", "泡面番"), ("yin-le", "音乐"),
          ("zhan-zheng", "战争"), ("hou-gong", "后宫"), ("yi-shi-jie", "异世界")]
AREAS = [("cn", "中国"), ("jp", "日本"), ("west", "欧美"), ("other", "其他")]
YEARS = [(str(y), str(y)) for y in range(2026, 2009, -1)] + [("lt__2010", "更早")]
SNAP_B64 = "eNqdWNtOG1cU/RWL5yjMOWeu+YS8pO9VVaEmbWkSGgXalyiSuRg72PhCHDDYXBIwJYCxG+z47vxLM+ecmaf+Qs94xoqa45loW7IAYbxmsffae6+9X8w9WVxembsX+/7F3J+/P/xx8aH4eQ4rWFFVjBQ8dyc2/v3SwtNH3jvOpzJN9vnBBm1f2L1ejFXivJ+itdPYdwvPV+6iyd8/W/zJ+/NfV1aeLd+bn19+tPTzH0t3F5fmxRvzy08XnjyZ//KQu789+2XyweePni48f7zsfZhfX2PTLW/OvbwT+z87RDRVUYj2NTteOKKJNN3JONkrZ2ctJhDsTlywA9GaoIfTQmgqLcXUsY7J16zoWY6Xb2guLQJGO3kQlwAyggqZTkVRdV3DlhShrWt6VqG5VzAWAVoEDd2YykOkWDORYkoxGazR3rk9atFEFaqZMSAwIsiysEqIoauSoitv+XWRNnJstwFg8gUwQr2qqU6PCrJUYiEpKk6yaXe2+WpNFJg9PJlRvxP0CGLT9YssJP4fC8kCPuDDPfGClVGAFhWf6dHB2MKGTOMbvQfDghQ8JEJHOCR3hsg9kjojr7RZ/NBN5mbOmo8bTogo00vdMjVNztn5Lv8w8oLVGNF2E1buY8QIIiFtWbRzlSCiylw22Pqt3T/l+U2ROBiXABPcAZFuKgTJHdAd5lnlglVP3PKGCA9fHbkHI5iwA+Qo6UxPFcKmpZuWrJ1im9by7lXJ7tR48VjQYntV2unAaAXgcEVjoiFparFan1ePYnR7nXabzts4S5V4PQmsMQ8YPrs0rCFdrjCWP+LXBTa44sW+F5+dDExJASw4PoquWViT6LivP7q1NRgFHymissLGKMaaiQ1dFk7LLdahNTVBg0dCVXWihGkFWtdjqKhY6NNjQXQTGZo8PNvrdOvCPdxhJaClCADB4UAmVj1nJJubnnuapfkuS8P0MQEEG2IRTSLUJU0BFr/kr95DEzOGCudghI1t0faEI5Ly0irT7QNWSQtr/u/gwBl1+aDkvM048cSsozJ4UkTCQvovEjNfNaSZQAtD51OeH9/a3bS7dwHLWYAZkTMtbG6rCtEViUx1KKYlLWw59Vezm8AJOpyWZ2t1SxI1K/bp6S2r9LwiKx3PSitAj6AVUvUII5MocuqqSaecFiJ36jWg3/IBZxiXOtFEdKUANUe03mWtS3rzzql3nEKZ1oqslAVK2wcHshLO0RD+UZPE5HnA1Ra9OaS5Ont3DltwfMiIVBkhe4RuaLplGN9YhMcS6hXB63mADl7PsWJaKpJpsVTB27c6otpeiwbAr05oZo+12vbgBLia+vjhxBRreskZxMBYHmitjGicbr/Ez3p0+AZWZz4ksMxEzi1V0wiSykyEw2kOeDYNU1CAFpUqU5lORFM1S9fkKttt2J1d3rvk5zn3+Fa4Unp6BSMVIINbkGdZsDWlM7bb7EOG1c5hTL4Agpkg01QMbMnV3rwSWzpNNFijw1Z3nK2/abkGdCA+ckTGwk4aumKopnSSu//g/gNvC60m6fk+3dxx99/H/EErJAVs2P4T4A2bWMQ0NSlvn+N5Ufose+Hxq70XG9jneAHoHH1keCtCSCdiEH5NyR5s00TN7qx7fSi74WmqPASvXQE43B5hTdEMufjp9qrdSdqdS7rZFhuYUz+c9bIaPAC+zFvEICbBUfFilbgw3jRXoEdp2kkBb1U+Pjxk3n3WVEkoMWD1+WgzVJ9YLBGSvWT3lt58nMkd+YBgZSPVMHRE5CN4fYMXj2liGPO+FYZezSU3aWofFqAAfYaboup1fjLlDu2NkzcZOtxhh1XBykklxAto2nxwuKxNpFuKJt+oxkssz1zSsyZtFGjXOwvbgwPh4GiqQRNFWr1117NUtIe/8kCF+U8EU8WiRCzTlO+MWxdCXjy9JnYWVv7ge7rMDCfrMfpMZlxHimQThOl11od8f0RTm+Jr7J/EO7AP93C/SeiHl/8BVqnrYw=="


def _filters():
    out = {}
    for tid, _ in CLASSES:
        groups = [{"key": "class", "name": "类型",
                   "value": [{"n": "全部", "v": ""}] + [{"n": n, "v": v} for v, n in GENRES]}]
        if tid != "west":
            groups.append({"key": "area", "name": "地区",
                           "value": [{"n": "全部", "v": ""}] + [{"n": n, "v": v} for v, n in AREAS]})
        groups.append({"key": "year", "name": "年份",
                       "value": [{"n": "全部", "v": ""}] + [{"n": n, "v": v} for v, n in YEARS]})
        out[tid] = groups
    return out


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self._cache = {}
        self._snap = None

    def getName(self):
        return "森之屋动漫"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action):
        return None

    def destroy(self):
        pass

    # ---------- 网络: 5s单请求 / 12s总时限, 成功才缓存 ----------
    def _get(self, path, deadline=None, ajax=False):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        headers = dict(self.headers)
        if ajax:
            headers["X-Requested-With"] = "XMLHttpRequest"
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
                        text = resp.read().decode("utf-8", "ignore")
                if len(text) < 200:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _abs(self, u):
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        return urllib.parse.urljoin(self.host + "/", u)

    # ---------- 卡片解析 (列表/搜索两种形态) ----------
    def _cards(self, page):
        out, seen = [], set()
        pat = (r'href="/voddetail/(\d+)\.html"(?:\s+title="([^"]*)")?[^>]*>'
               r'.*?<div class="module-item-note">([^<]*)</div>'
               r'.*?<img[^>]+data-original="([^"]*)"[^>]*alt="([^"]*)"')
        for m in re.finditer(pat, page, re.S):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            name = html.unescape(m.group(2) or m.group(5) or "").strip()
            if not name:
                continue
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": self._abs(m.group(4)),
                        "vod_remarks": html.unescape(m.group(3)).strip()})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CLASSES]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"list": []}
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                self._get("/")
            except Exception:
                pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": self._classes(), "filters": _filters(),
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/", time.time() + 12))[:48]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        tid = str(tid) if str(tid) in ("tv", "movie", "west") else "tv"
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        q = {"page": pg}
        for k in ("class", "area", "year"):
            if ext.get(k):
                q[k] = ext[k]
        path = "/show/%s.html?%s" % (tid, urllib.parse.urlencode(q))
        try:
            page = self._get(path, time.time() + 12)
            lst = self._cards(page)
            if not lst:
                if "module-" not in page:
                    raise IOError("页面无内容")
                return {"list": [], "page": pg, "pagecount": pg,
                        "limit": 0, "total": 0}
            pages = [int(x) for x in re.findall(r"[?&]page=(\d+)", page)]
            pagecount = max(pages) if pages else pg
            return {"list": lst, "page": pg, "pagecount": max(pagecount, pg),
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "")
        m = re.search(r"(\d+)", vid)
        vid = m.group(1) if m else vid
        try:
            page = self._get("/voddetail/%s.html" % vid, time.time() + 12)
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            name = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip() if h1 else vid
            cover = re.search(r'(/pic/cover/\d+\.jpg)', page)
            intro = re.search(r'class="module-info-introduction[^"]*"[^>]*>(.*?)</div>', page, re.S)
            content = html.unescape(re.sub(r"<[^>]+>", "", intro.group(1))).strip() if intro else ""
            info = {}
            for k, v in re.findall(
                    r'<span class="module-info-item-title">([^<]+)</span>\s*'
                    r'<div class="module-info-item-content">(.*?)</div>', page, re.S):
                info[k.strip().rstrip("：")] = html.unescape(
                    re.sub(r"<[^>]+>", "/", v)).strip(" /")
            year = ""
            ym = re.search(r"(\d{4})", info.get("上映", ""))
            if ym:
                year = ym.group(1)
            tabs = re.findall(r'data-dropdown-value="([^"]+)"', page) or ["森之屋"]
            blocks = re.split(r'class="module-play-list-content[^"]*"', page)[1:]
            lines, urls = [], []
            for i, block in enumerate(blocks):
                eps, seen = [], set()
                for em in re.finditer(
                        r'class="module-play-list-link" href="/vodwatch/\d+/([^"]+)\.html"[^>]*>'
                        r'\s*<span>([^<]+)</span>', block):
                    ep, epname = em.group(1), html.unescape(em.group(2)).strip()
                    epname = epname.replace("$", "").replace("#", "") or ep
                    if ep in seen:
                        continue
                    seen.add(ep)
                    eps.append("%s$%s/%s" % (epname, vid, ep))
                if eps:
                    lines.append(tabs[i] if i < len(tabs) else "线路%d" % (i + 1))
                    urls.append("#".join(eps))
            if not urls:
                raise IOError("无分集")
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": self._abs(cover.group(1)) if cover else "",
                   "vod_remarks": info.get("集数", ""),
                   "vod_year": year, "vod_area": "",
                   "vod_actor": info.get("主演", ""),
                   "vod_director": info.get("导演", ""),
                   "vod_content": content,
                   "vod_play_from": "$$$".join(lines),
                   "vod_play_url": "$$$".join(urls)}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "森之屋", "vod_play_url": "重试$%s" % vid}]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = max(1, int(pg or 1))
        if pg > 1:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 0, "total": 0}
        try:
            path = "/search.html?wd=%s" % urllib.parse.quote(str(key))
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": 1, "pagecount": 1,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e, "vod_pic": ""}],
                    "page": 1, "pagecount": 1, "limit": 1, "total": 1}

    def playerContent(self, flag, id, vipFlags=None):
        pid = ids = id[0] if isinstance(id, (list, tuple)) else id
        pid = str(pid or "")
        try:
            if pid.startswith("http") and self.isVideoFormat(pid):
                return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                        "header": {"User-Agent": UA, "Referer": self.host + "/"}}
            m = re.match(r"(\d+)/([\w-]+)$", pid)
            if not m:
                raise IOError("播放id格式不对: %s" % pid)
            text = self._get("/_senfun_plays/%s/%s" % (m.group(1), m.group(2)),
                             time.time() + 12, ajax=True)
            data = json.loads(text)
            plays = data.get("video_plays") or []
            # 2026-12-17 本机实测: yhzy/mdzy/hnzy 直链通, lzzy 404, ffzy/wjzy2/snzy 403
            # (可能为本机网络拦截, 手机未必), 故优先通的线路并逐个探活选首个 EXTM3U。
            pref = {"yhzy": 0, "mdzy": 1, "hnzy": 2, "sdzy2": 3}
            plays = sorted([p for p in plays if p.get("play_data")],
                           key=lambda p: pref.get(p.get("src_site", ""), 9))
            if not plays:
                raise IOError("暂无播放源")
            deadline = time.time() + 12
            chosen = plays[0]["play_data"]
            for p in plays[:6]:
                remain = deadline - time.time()
                if remain <= 0.5:
                    break
                try:
                    if requests is not None:
                        r = requests.get(p["play_data"],
                                         headers={"User-Agent": UA,
                                                  "Referer": self.host + "/"},
                                         timeout=min(3, remain), stream=True)
                        head = next(r.iter_content(512), b"")
                        r.close()
                        ok = r.status_code == 200 and b"#EXTM3U" in head
                    else:
                        req = urllib.request.Request(
                            p["play_data"], headers={"User-Agent": UA})
                        with urllib.request.urlopen(req, timeout=min(3, remain)) as resp:
                            ok = b"#EXTM3U" in resp.read(512)
                except Exception:
                    ok = False
                if ok:
                    chosen = p["play_data"]
                    break
            return {"parse": 0, "jx": 0, "playUrl": "", "url": chosen,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "format": "application/x-mpegURL"}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/vodwatch/" + pid.replace("/", "/") + ".html"
                    if "/" in pid else self.host + "/",
                    "header": {"User-Agent": UA}, "msg": "加载失败: %s" % e}
