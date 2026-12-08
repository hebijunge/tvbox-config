# coding: utf-8
"""P网（wap.pwang1.cc）- MacCMS 站
分类导航动态解析（nav-primary 父组 + sub-item 叶子），卡片 a.vod-item，
封面取 data-original（src 只是占位图），播放页 player_aaaa 直链 m3u8。
注意：该站连接不稳定，请求带重试；页面可能被截断，解析按部分内容容错。
"""
import re
from urllib.parse import quote

from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    def getName(self):
        return "P网"

    def getDependence(self):
        return []

    def init(self, extend=""):
        self.host = "https://wap.pwang1.cc"
        self.base = self.host + "/a"
        self.headers = {
            "User-Agent": ("Mozilla/5.0 (Linux; Android 14; 22127RK46C Build/TP1A.220624.014) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
                           "Chrome/120.0.0.0 Mobile Safari/537.36"),
        }
        # 导航解析失败时的兜底（父组 id，叶子动态解析为主）
        self._fallback_parents = [
            ("386", "黄瓜资源"), ("358", "番号资源"), ("119", "不卡资源"),
            ("286", "兔儿资源"), ("329", "裤子资源"), ("370", "森林资源"),
            ("244", "163资源"),
        ]

    # ---------- 基础 ----------
    def _get(self, url, retries=3):
        txt = ""
        for _ in range(retries):
            try:
                r = self.fetch(url, headers=self.headers)
                txt = r.text or ""
                if len(txt) > 5000:
                    return txt
            except Exception:
                continue
        return txt

    def _abs(self, u):
        if not u:
            return ""
        if u.startswith("http"):
            return u
        return self.host + u

    def _parse_nav(self, html):
        """[(父名, 父id, [(子名, 子id), ...]), ...]，按导航原顺序"""
        groups = []
        for m in re.finditer(
                r'<a[^>]*href="/a/index\.php/vod/type/id/(\d+)\.html"[^>]*class="nav-primary"[^>]*>([^<]+)</a>\s*'
                r'<div class="nav-subs">(.*?)</div>\s*</div>', html, re.S):
            pid, pname, subs = m.group(1), m.group(2).strip(), m.group(3)
            children = [(n.strip(), cid) for cid, n in
                        re.findall(r'<a[^>]*href="/a/index\.php/vod/type/id/(\d+)\.html"[^>]*class="sub-item"[^>]*>([^<]+)</a>', subs)]
            groups.append((pname, pid, children))
        return groups

    def _cards(self, html):
        """[(详情地址, 封面, 标题)]，封面优先 data-original（真图），src 占位图排除"""
        out, seen = [], set()
        for m in re.finditer(r'<a[^>]*class="vod-item"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
            href, body = m.group(1), m.group(2)
            if "/vod/detail/" not in href:
                continue
            url = self._abs(href)
            if url in seen:
                continue
            seen.add(url)
            pic = ""
            im = re.search(r'<img[^>]*>', body)
            if im:
                tag = im.group(0)
                dm = re.search(r'data-original="([^"]+)"', tag)
                if dm:
                    pic = dm.group(1)
                else:
                    sm = re.search(r'src="([^"]+)"', tag)
                    if sm and "load.png" not in sm.group(1) and "placeholder" not in sm.group(1):
                        pic = self._abs(sm.group(1))
            nm = re.search(r'<div class="vod-name">([^<]+)</div>', body)
            name = nm.group(1).strip() if nm else ""
            if not name:
                am = re.search(r'alt="([^"]+)"', body)
                name = am.group(1).strip() if am else ""
            if name:
                out.append((url, pic, name))
        return out

    def _classes(self):
        try:
            html = self._get(self.base + "/")
            groups = self._parse_nav(html)
        except Exception:
            groups = []
        classes = []
        if groups:
            for pname, pid, children in groups:
                classes.append({"type_id": pid, "type_name": pname})
                for cname, cid in children:
                    classes.append({"type_id": cid, "type_name": "%s-%s" % (pname, cname)})
        else:
            for pid, pname in self._fallback_parents:
                classes.append({"type_id": pid, "type_name": pname})
        return classes

    # ---------- 接口 ----------
    def homeContent(self, filter):
        classes = self._classes()
        lst = []
        try:
            first_id = classes[0]["type_id"] if classes else "386"
            html = self._get("%s/index.php/vod/type/id/%s.html" % (self.base, first_id))
            for url, pic, name in self._cards(html):
                vid = re.search(r'/id/(\d+)\.html', url)
                lst.append({"vod_id": vid.group(1) if vid else url,
                            "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
        except Exception:
            pass
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": self.homeContent(False)["list"]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg or 1)
        lst = []
        try:
            url = "%s/index.php/vod/type/id/%s/page/%d.html" % (self.base, tid, page)
            html = self._get(url)
            for durl, pic, name in self._cards(html):
                vid = re.search(r'/id/(\d+)\.html', durl)
                lst.append({"vod_id": vid.group(1) if vid else durl,
                            "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
            # 末页号：分页区最大 page/N
            pages = [int(x) for x in re.findall(r'/type/id/%s/page/(\d+)\.html' % tid, html)]
            pagecount = max(pages) if pages else page + 1
        except Exception:
            pagecount = page + 1
        return {"list": lst, "page": page, "pagecount": pagecount,
                "limit": 20, "total": pagecount * 20}

    def detailContent(self, ids):
        vid = str(ids[0]).split("/")[-1].split(".")[0] if "/" in str(ids[0]) else str(ids[0])
        vid = re.search(r'(\d+)', vid).group(1) if re.search(r'(\d+)', vid) else vid
        vod = {"vod_id": vid, "vod_name": "", "vod_pic": "",
               "vod_play_from": "", "vod_play_url": ""}
        try:
            html = self._get("%s/index.php/vod/detail/id/%s.html" % (self.base, vid))
            tm = re.search(r'<title>(.*?)</title>', html, re.S)
            if tm:
                vod["vod_name"] = re.sub(r'^(正在播放：|)', '', tm.group(1)).replace(" - P网", "").strip()
            pm = re.search(r'<img[^>]*src="(https?://[^"]+)"[^>]*alt=', html)
            if pm:
                vod["vod_pic"] = pm.group(1)
            # 按播放源分组
            froms, urls = [], []
            for sm in re.finditer(
                    r'<div class="play-section">.*?<div class="section-title">([^<]+)</div>.*?<div class="play-list">(.*?)</div>\s*</div>',
                    html, re.S):
                sname = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]+', '', sm.group(1)).strip() or "在线播放"
                items = []
                for href, ename in re.findall(
                        r'<a[^>]*class="play-item"[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', sm.group(2)):
                    items.append("%s$%s" % (ename.strip(), self._abs(href)))
                if items:
                    froms.append(sname)
                    urls.append("#".join(items))
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
        except Exception:
            pass
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg or 1)
        lst = []
        try:
            kw = quote(key)
            if page <= 1:
                url = "%s/index.php/vod/search/wd/%s.html" % (self.base, kw)
            else:
                # 注意：搜索翻页是 /search/page/{n}/wd/{词}.html，与分类翻页形态不同
                url = "%s/index.php/vod/search/page/%d/wd/%s.html" % (self.base, page, kw)
            html = self._get(url)
            for durl, pic, name in self._cards(html):
                vid = re.search(r'/id/(\d+)\.html', durl)
                lst.append({"vod_id": vid.group(1) if vid else durl,
                            "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
            pages = [int(x) for x in re.findall(r'/search/page/(\d+)/wd/', html)]
            pagecount = max(pages) if pages else page + 1
        except Exception:
            pagecount = page + 1
        return {"list": lst, "page": page, "pagecount": pagecount,
                "limit": 20, "total": pagecount * 20}

    def playerContent(self, flag, id, vipFlags):
        play_url = self._abs(str(id))
        headers = dict(self.headers, Referer=play_url)
        # 1) player_aaaa 明文直链
        try:
            html = self._get(play_url)
            m = re.search(r'player_aaaa\s*=\s*\{.*?"url"\s*:\s*"([^"]+)"', html, re.S)
            if m:
                real = m.group(1).replace("\\/", "/")
                if re.search(r'\.m3u8($|\?)', real) or re.search(r'\.mp4($|\?)', real):
                    return {"parse": 0, "url": real, "header": headers}
            # 2) 全量扫描直链并验形态
            for pat in (r'<source[^>]+src="([^"]+)"', r'<video[^>]+src="([^"]+)"'):
                for um in re.finditer(pat, html):
                    u = um.group(1)
                    if re.search(r'\.(m3u8|mp4)($|\?)', u) and not re.search(r'preview|sample|trailer', u, re.I):
                        return {"parse": 0, "url": u, "header": headers}
            for um in re.finditer(r'https?://[^"\'\s<>]+\.m3u8[^"\'\s<>]*', html):
                u = um.group(0).replace("\\/", "/")
                if not re.search(r'preview|sample|trailer', u, re.I):
                    return {"parse": 0, "url": u, "header": headers}
            # 3) iframe 交嗅探
            im = re.search(r'<iframe[^>]+src="([^"]+)"', html)
            if im:
                return {"parse": 1, "url": self._abs(im.group(1)), "header": headers}
        except Exception:
            pass
        return {"parse": 1, "url": play_url, "header": headers}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return [200, "text/plain", ""]

    def destroy(self):
        pass
