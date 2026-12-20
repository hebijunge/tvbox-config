# -*- coding: utf-8 -*-
"""
风车动漫 TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
站: www.123kan.net (樱花风车动漫, 樱花发布页 yy444.cc 所指风车动漫域名)
实测: SSR MacCMS/myui; 分类 /fenlei/{1国产,2日韩,3美国,4动漫电影}.html, 翻页 /fenlei/{id}-{pg}.html;
 搜索 /sou/{词}-------------.html, 翻页 /sou/{词}----------{pg}---.html;
 详情 /xiangqing/{id}.html 多路线分集 (playlist tab); 播放 /bofangye/{id}-{sid}-{nid}.html
 内 player_aaaa JSON url 多为 m3u8 直链 (sn/hy/dytt/lz/wj 等资源线), parse=0 现取;
 个别路线 url 为 ivdy_ 令牌无直链, 回 parse=1 播放页。
 注: 资源 CDN 对本机(境外)IP 多为 403 地区拒绝, 直链探活未通, 需手机(国内)实测。
 首页快照秒开+后台刷新; 移动UA; 5s单请求/12s总时限; 失败显示「加载失败:原因」且不缓存。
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

HOST = "https://www.123kan.net"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CLASSES = [{"type_id": "1", "type_name": "国产动漫"},
           {"type_id": "2", "type_name": "日韩动漫"},
           {"type_id": "3", "type_name": "美国动漫"},
           {"type_id": "4", "type_name": "动漫电影"}]
SNAP_B64 = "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"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self._cache = {}
        self._snap = None
    def getName(self): return "风车动漫"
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
                    r.encoding = "utf-8"
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if "myui-" not in text and "player_aaaa" not in text:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        pat = (r'myui-vodlist__thumb[^>]*href="(/xiangqing/\d+\.html)"[^>]*'
               r'title="([^"]+)"[^>]*data-original="([^"]+)"(.*?)</a>')
        for m in re.finditer(pat, page, re.S):
            if m.group(1) in seen: continue
            seen.add(m.group(1))
            pic = html.unescape(m.group(3))
            if pic.startswith("/"): pic = self.host + pic
            rem = re.search(r'pic-text[^>]*>([^<]+)<', m.group(4))
            score = re.search(r'pic-tag[^>]*>([^<]+)<', m.group(4))
            remarks = (rem.group(1).strip() if rem else "")
            if score and "分" in score.group(1):
                remarks = (score.group(1).strip() + " " + remarks).strip()
            out.append({"vod_id": m.group(1),
                        "vod_name": html.unescape(m.group(2)).strip(),
                        "vod_pic": pic, "vod_remarks": remarks})
        return out

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": CLASSES, "list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get("/fenlei/2.html")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or CLASSES, "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            lst = self._cards(self._get("/fenlei/2.html", time.time() + 12))[:24]
            if not lst: raise IOError("无内容")
            return {"list": lst}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        tid = str(tid) if str(tid) in ("1", "2", "3", "4") else "2"
        path = "/fenlei/%s.html" % tid if pg == 1 else "/fenlei/%s-%d.html" % (tid, pg)
        try:
            page = self._get(path, time.time() + 12)
            lst = self._cards(page)
            if not lst: raise IOError("无内容")
            pages = [int(x) for x in re.findall(r'/fenlei/%s-(\d+)\.html' % tid, page)]
            pagecount = max(pages) if pages else pg
            return {"list": lst, "page": pg, "pagecount": pagecount,
                    "limit": len(lst), "total": pagecount * len(lst)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(str(vid), time.time() + 12)
            h1 = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
            name = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip() if h1 else str(vid)
            pic = re.search(r'myui-content__thumb.*?data-original="([^"]+)"', page, re.S)
            pic = html.unescape(pic.group(1)) if pic else ""
            if pic.startswith("/"): pic = self.host + pic
            tabs = dict(re.findall(r'href="#playlist(\d+)"[^>]*>([^<]+)<', page))
            froms, urls = [], []
            for m in re.finditer(r'<div id="playlist(\d+)"[^>]*>(.*?)</ul>', page, re.S):
                eps = []
                for href, label in re.findall(r'href="(/bofangye/[^"]+)"[^>]*>([^<]+)<', m.group(2)):
                    label = html.unescape(label).strip()
                    if label.isdigit(): label = "第%s集" % label
                    label = label.replace("$", "").replace("#", "") or "播放"
                    eps.append("%s$%s" % (label, href))
                if eps:
                    froms.append(tabs.get(m.group(1), "路线%s" % m.group(1)).strip())
                    urls.append("#".join(eps))
            if not urls: raise IOError("无分集")
            meta = []
            for p in re.findall(r'<p class="data[^"]*">(.*?)</p>', page, re.S):
                t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
                t = re.sub(r"详情\s*$", "", t).strip()
                if t: meta.append(t)
            content = " ".join(meta)
            year = re.search(r'年份：\s*(\d{4})', content)
            area = re.search(r'地区：\s*([^\s]+)', content)
            remarks = re.search(r'更新：\s*([^/\s]+)', content)
            vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
                   "vod_remarks": remarks.group(1) if remarks else "",
                   "vod_year": year.group(1) if year else "",
                   "vod_area": area.group(1) if area else "",
                   "vod_play_from": "$$$".join(froms),
                   "vod_play_url": "$$$".join(urls),
                   "vod_content": content}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "风车动漫", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        q = urllib.parse.quote(str(key))
        path = ("/sou/%s-------------.html" % q if pg == 1
                else "/sou/%s----------%d---.html" % (q, pg))
        try:
            page = self._get(path, time.time() + 12)
            lst = self._cards(page)
            pages = [int(x) for x in re.findall(r'/sou/[^"]*?----------(\d+)---\.html', page)]
            return {"list": lst, "page": pg,
                    "pagecount": max(pages) if pages else pg}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._get(str(id), time.time() + 12)
            m = re.search(r'var player_aaaa=(\{.*?\})</script>', page, re.S)
            if not m: raise IOError("无播放数据")
            data = json.loads(m.group(1))
            url = str(data.get("url") or "")
            enc = data.get("encrypt")
            if enc == 1:
                try: url = base64.b64decode(url).decode("utf-8", "ignore")
                except Exception: pass
            elif enc == 2:
                url = urllib.parse.unquote(url)
            if re.search(r"\.(m3u8|mp4)(\?|$)", url, re.I):
                return {"parse": 0, "playUrl": "", "url": url,
                        "header": {"User-Agent": UA, "Referer": self.host + "/"}}
            raise IOError("该路线无直链(%s)" % (data.get("from") or url[:20]))
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "加载失败: %s" % e}
