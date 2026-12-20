#!/usr/bin/python
import json
import re
import time
import urllib.parse
import requests
try:
    from lxml import etree
except Exception:
    etree = None
from base.spider import Spider


class Spider(Spider):
    HOSTS = ["https://www.juzong01.me", "https://www.juzong.me"]

    def getName(self):
        return "剧踪影院"

    def init(self, extend=""):
        self.host = self.HOSTS[0]
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            if s.startswith("{"):
                try:
                    self.host = json.loads(s).get("host", self.host)
                except Exception:
                    pass
            elif "://" in s:
                self.host = s
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._pcache = {}
        self._hcache = {}

    def _alt_hosts(self):
        return [h for h in self.HOSTS if h != self.host]

    def _get(self, url, depth=0):
        if depth > 3:
            return ""
        url = urllib.parse.urljoin(self.host + "/", url)
        c = self._hcache.get(url)
        if c and time.time() - c[0] < 120:
            return c[1]
        hosts = [self.host] + self._alt_hosts()
        for h in hosts:
            target = url if h == self.host else h + urllib.parse.urlsplit(url).path + (("?" + urllib.parse.urlsplit(url).query) if urllib.parse.urlsplit(url).query else "")
            for attempt in range(4):
                try:
                    r = self.session.get(target, timeout=18, verify=False, allow_redirects=False)
                    body = r.text or ""
                    if r.status_code == 200 and len(body) > 2500 and "window.location.href" not in body[:300]:
                        if h != self.host:
                            self.host = h
                            self.headers["Referer"] = h + "/"
                            self.session.headers.update(self.headers)
                        if depth == 0:
                            if len(self._hcache) > 150:
                                self._hcache.pop(next(iter(self._hcache)))
                            self._hcache[url] = (time.time(), body)
                        return body
                    time.sleep(1.2 + attempt * 0.5)
                except Exception:
                    time.sleep(1.0)
        return ""

    def _tree(self, html):
        return etree.HTML(html) if etree is not None else None

    def _pagecount(self, html, pg):
        m = re.search(r'<span class="num">\s*\d+/(\d+)\s*</span>', html)
        if m:
            return int(m.group(1))
        m = re.search(r'尾页[^>]*></a>|href="[^"]*?-(\d+)/?["\'][^>]*>\s*尾页', html)
        if m and m.group(1).isdigit():
            return int(m.group(1))
        return pg

    def _items(self, html):
        out, seen = [], set()
        tree = self._tree(html)
        nodes = tree.xpath('//a[contains(@class,"stui-vodlist__thumb")]') if tree is not None else []
        for a in nodes:
            try:
                href = a.get("href") or ""
                m = re.search(r"/voddetail/(\d+)/", href)
                if not m or m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                name = (a.get("title") or "").strip()
                if not name:
                    continue
                pic = a.get("data-original") or a.get("data-src") or a.get("src") or ""
                remark = ""
                st = a.find("span")
                if st is not None and st.get("class") and "pic-text" in (st.get("class") or ""):
                    remark = (st.text or "").strip()
                out.append({"vod_id": m.group(1), "vod_name": name, "vod_pic": pic, "vod_remarks": remark})
            except Exception:
                continue
        if not out:
            for m in re.finditer(r'<a[^>]*class="stui-vodlist__thumb[^"]*"[^>]*href="/voddetail/(\d+)/"[^>]*title="([^"]*)"[^>]*data-original="([^"]*)"[^>]*>(.*?)</a>', html, re.S):
                vid, name, pic, inner = m.group(1), m.group(2), m.group(3), m.group(4)
                if vid in seen or not name:
                    continue
                seen.add(vid)
                rm = re.search(r'pic-text[^>]*>([^<]+)<', inner)
                out.append({"vod_id": vid, "vod_name": name.strip(), "vod_pic": pic, "vod_remarks": rm.group(1).strip() if rm else ""})
        return out

    def _paged(self, html, pg):
        items = self._items(html)
        return {"page": pg, "pagecount": max(self._pagecount(html, pg), pg), "limit": len(items) or 20, "total": 0, "list": items}

    def homeContent(self, filter):
        cats = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "剧集"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "4", "type_name": "动漫"},
        ]
        html = self._get(self.host + "/")
        filters = {}
        sub = {
            "1": [("6", "动作片"), ("7", "喜剧片"), ("8", "爱情片"), ("9", "科幻片"), ("10", "恐怖片"), ("11", "剧情片"), ("12", "战争片"), ("22", "犯罪片"), ("23", "动画片")],
            "2": [("13", "国产剧"), ("14", "港台剧"), ("15", "日韩剧"), ("16", "欧美剧"), ("20", "海外剧")],
        }
        years = [{"n": str(y), "v": str(y)} for y in range(2026, 1999, -1)]
        orders = [{"n": "最新更新", "v": "time"}, {"n": "最近热播", "v": "hits"}]
        areas = {
            "1": ["大陆", "香港", "台湾", "美国", "法国", "英国", "日本", "韩国", "德国", "泰国", "印度", "意大利", "西班牙", "加拿大", "其他"],
            "2": ["大陆", "香港", "台湾", "日本", "韩国", "美国", "英国", "新加坡", "泰国", "其他"],
            "3": ["大陆", "港台", "日韩", "欧美"],
            "4": ["国产", "日本", "欧美", "其他"],
        }
        for cid, cname, _pos in [("1", "电影", "movie"), ("2", "剧集", "tv"), ("3", "综艺", "zy"), ("4", "动漫", "comic")]:
            fl = []
            subs = sub.get(cid) or []
            if subs:
                fl.append({"key": "type", "name": "类型", "value": [{"n": "全部", "v": ""}] + [{"n": sn, "v": sid} for sid, sn in subs]})
            fl.append({"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}] + [{"n": a, "v": a} for a in areas.get(cid, [])]})
            fl.append({"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}] + years})
            fl.append({"key": "order", "name": "排序", "value": [{"n": "默认", "v": ""}] + orders})
            filters[cid] = fl
        return {"class": cats, "list": self._items(html), "filters": filters}

    def homeVideoContent(self):
        html = self._get(self.host + "/")
        items = self._items(html)
        return {"list": items, "page": 1, "pagecount": max(1, len(items) // 20), "limit": len(items), "total": len(items)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid)
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        area = str(ext.get("area") or "")
        year = str(ext.get("year") or "")
        order = str(ext.get("order") or "")
        typ = str(ext.get("type") or "")
        tid_final = typ if typ and typ.isdigit() else tid
        slots = [tid_final, area, order, "", "", "", "", "", str(pg if pg > 1 else ""), "", "", year]
        url = self.host + "/vodshow/" + "-".join(slots) + "/"
        html = self._get(url)
        if not html and (pg > 1 or area or year or order):
            slots[8] = ""
            html = self._get(self.host + "/vodshow/" + "-".join(slots) + "/")
        return self._paged(html, pg)

    def detailContent(self, ids):
        out = []
        ids = ids if isinstance(ids, list) else [ids]
        for vid in ids:
            try:
                html = self._get(f"{self.host}/voddetail/{vid}/")
                if not html:
                    continue
                name = vid
                m = re.search(r'<h1 class="title[^"]*">\s*<a[^>]*>([^<]+)</a>', html) or re.search(r"<title>([^<\s-]+)", html)
                if m:
                    name = m.group(1).strip()
                pic = ""
                mp = re.search(r'stui-content__thumb.*?data-original="([^"]+)"', html, re.S)
                if mp:
                    pic = mp.group(1)
                blocks = re.findall(r'(<h3[^>]*class="title[^"]*"[^>]*>(.*?)</h3>|<ul[^>]*class="stui-content__playlist[^"]*"[^>]*>(.*?)</ul>)', html, re.S)
                fs, us, seen = [], [], set()
                cur = ""
                for b in blocks:
                    if b[1]:
                        cur = re.sub(r"<[^>]+>", "", b[1]).strip()
                    else:
                        eps = re.findall(r'<a href="(/vodplay/[^"]+)">([^<]+)</a>', b[2])
                        if not eps or cur in seen:
                            continue
                        seen.add(cur)
                        fs.append(cur)
                        us.append("#".join(f"{en}${urllib.parse.urljoin(self.host + '/', eu)}" for eu, en in eps))
                if not fs or len(fs) != len(us):
                    continue
                vod = {"vod_id": str(vid), "vod_name": name, "vod_pic": pic, "vod_play_from": "$$$".join(fs), "vod_play_url": "$$$".join(us)}
                md = re.search(r'stui-content__detail.*?</div>\s*</div>', html, re.S)
                if md:
                    seg = md.group(0)
                    txt = re.sub(r"<[^>]+>", "|", seg)
                    txt = re.sub(r"\|+", "|", txt)
                    gtype = re.search(r"类型：\|*([^|]+)", txt)
                    garea = re.search(r"地区：\|*([^|]+)", txt)
                    gyear = re.search(r"年份：\|*([^|]+)", txt)
                    gact = re.search(r"主演：\|*([^|]+)", txt)
                    gdir = re.search(r"导演：\|*([^|]+)", txt)
                    vod["type_name"] = gtype.group(1).strip() if gtype else ""
                    vod["vod_area"] = garea.group(1).strip() if garea else ""
                    vod["vod_year"] = gyear.group(1).strip() if gyear else ""
                    vod["vod_actor"] = gact.group(1).strip() if gact else ""
                    vod["vod_director"] = gdir.group(1).strip() if gdir else ""
                    gd = re.search(r"简介：\|*(.*?)(?:\|详情|\|立即播放|$)", txt, re.S)
                    if gd:
                        vod["vod_content"] = gd.group(1).strip()[:500]
                out.append(vod)
            except Exception:
                continue
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        wd = urllib.parse.quote(key or "")
        url = self.host + f"/vodsearch/{wd}----------{pg}---/"
        html = self._get(url)
        items = []
        for m in re.finditer(r'href="(/voddetail/(\d+)/)"[^>]*title="([^"]+)"', html):
            vid, name = m.group(2), m.group(3)
            if any(x["vod_id"] == vid for x in items):
                continue
            items.append({"vod_id": vid, "vod_name": name.strip(), "vod_pic": ""})
        seg = html[html.find(items[0]["vod_name"]) - 3000:] if items else ""
        for it in items:
            mm = re.search(re.escape(it["vod_name"]) + r'.{0,400}?data-original="([^"]+)"', html, re.S)
            if mm:
                it["vod_pic"] = mm.group(1)
        pagecount = self._pagecount(html, pg)
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": len(items), "total": 0}

    def _probe_media(self, url):
        try:
            r = self.session.get(url, headers={**self.headers, "Range": "bytes=0-4095"}, timeout=15, verify=False, stream=True)
            try:
                data = next(r.iter_content(4096), b"")
                ctype = r.headers.get("Content-Type", "").lower()
                if r.status_code in (200, 206) and (b"#EXTM3U" in data or "mpegurl" in ctype or b"ftyp" in data[:32] or "video/" in ctype):
                    return True
                return False
            finally:
                r.close()
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        url = id if id.startswith("http") else urllib.parse.urljoin(self.host + "/", id)
        html = self._get(url, depth=1)
        if not html:
            return {"parse": 1, "url": url, "header": json.dumps(self.headers)}
        m = re.search(r'player_data=(\{.*?\})</script>', html, re.S)
        if not m:
            return {"parse": 1, "url": url, "header": json.dumps(self.headers)}
        try:
            pd = json.loads(m.group(1))
        except Exception:
            pd = {}
        play_url = pd.get("url") or ""
        enc = str(pd.get("encrypt") or "0")
        if enc == "1":
            try:
                play_url = urllib.parse.unquote(play_url)
            except Exception:
                pass
        elif enc == "2":
            try:
                import base64
                play_url = urllib.parse.unquote(base64.b64decode(play_url).decode())
            except Exception:
                pass
        if play_url.startswith(("http://", "https://")) and (".m3u8" in play_url or ".mp4" in play_url or ".flv" in play_url):
            hdr = {"User-Agent": self.headers["User-Agent"], "Referer": self.host + "/"}
            if self._probe_media(play_url):
                return {"parse": 0, "url": play_url, "header": json.dumps(hdr)}
        token = play_url
        wg = ""
        if token and not token.startswith(("http://", "https://")):
            wg = "https://jzpic.ok1333.cn/?url=" + urllib.parse.quote(token)
            wghtml = self._get_wg(wg)
            mp = re.search(r'WGART_PARSE_TOKEN="([^"]+)"', wghtml or "")
            if mp:
                api = "https://jzpic.ok1333.cn/wgart/api.php?action=try_json_api&video_url=" + urllib.parse.quote(token) + "&parse_token=" + urllib.parse.quote(mp.group(1))
                try:
                    rj = self.session.get(api, headers={"User-Agent": self.headers["User-Agent"], "Referer": "https://jzpic.ok1333.cn/"}, timeout=20, verify=False).json()
                    mu = ((rj.get("data") or {}).get("url")) or ""
                    if mu.startswith(("http://", "https://")) and self._probe_media(mu):
                        return {"parse": 0, "url": mu, "header": json.dumps({"User-Agent": self.headers["User-Agent"], "Referer": "https://jzpic.ok1333.cn/"})}
                except Exception:
                    pass
        return {"parse": 1, "url": wg or url, "header": json.dumps(self.headers)}

    def _get_wg(self, url):
        try:
            r = self.session.get(url, headers={"User-Agent": self.headers["User-Agent"], "Referer": self.host + "/"}, timeout=20, verify=False)
            return r.text if r.status_code == 200 else ""
        except Exception:
            return ""

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def localProxy(self, param):
        return [200, "text/plain", b"", {}]

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def isTextFormat(self, url):
        return False
