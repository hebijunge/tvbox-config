# coding=utf-8
import re, html, time, base64, requests, urllib.parse
from base.spider import Spider

# 只做这一个分类：欧美中字
# 分类地址：https://223r4e.hdys.net/vodshow/oumeizhongzi-----------.html
# 实测：共 1487 条，38 页，每页 40 条
# 分页：第 2 页 https://223r4e.hdys.net/vodshow/oumeizhongzi--------2---.html
#      第 38 页 https://223r4e.hdys.net/vodshow/oumeizhongzi--------38---.html
# 详情链接：/voddetail<数字>.html，如 /voddetail31721.html
# 封面：https://a.7976.top/upload/vod/<日期>-1/<32位十六进制>.jpg
# 播放页：/vodplay/<影片ID>-<线路>-<集数>.html，如 /vodplay/31721-1-1.html，只有 1 集
# 播放地址（2026-12-04 实测）：播放页里有 player_data JSON，url 字段是 base64 编码
# 的 URL 编码字符串，解码后是 cdn.2767.org 的直链 index.m3u8（HTTP 200，
# Content-Type: application/vnd.apple.mpegurl）。playerContent 优先解析 player_data，
# 拿不到才找 iframe / m3u8 / mp4，最后 parse=1 交给播放器嗅探，不返回假地址。
# 注意：这个站没有 player_aaaa 变量，不要按 player_aaaa 去找。
# 去广告：列表只取站内 /voddetail 链接，再过滤广告词和外站封面/外站播放地址；
# 实测广告外站：www.hm7435t.vip:9527（“蜜桃视频”）
_AD_WORDS = ["广告", "棋牌", "赌场", "博彩", "澳门", "葡京", "开元", "注册送", "好色直播", "蜜桃视频", "casino", "betting", "1xbet", "bet365", "sex chat", "sexchat", "live chat", "dating", "meet girls"]
_AD_HOSTS = ["doubleclick", "googlesyndication", "adservice", "popads", "propeller", "exoclick", "trafficjunky", "adsterra", "hm7435t.vip", "hm7435t"]
_BAD_URLS = [".invalid", ".example", ".test", ".localhost"]
_CAT = "/vodshow/oumeizhongzi-----------.html"
_PAGECOUNT = 38
_LIMIT = 40
_TOTAL = 1487
domain_list = ["https://223r4e.hdys.net/"]

class Spider(Spider):
    def getName(self): return "欧美中字"
    def init(self, extend=""):
        self.ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
        self.session = requests.Session()
        self.cache = {}
        self.headers = {"User-Agent": self.ua, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "zh-CN,zh;q=0.9", "Referer": "https://223r4e.hdys.net/"}
        self.host = self._domain()
        self.headers["Referer"] = self.host
        self.mheaders = {"User-Agent": "Mozilla/5.0 (Linux; Android 12; Pixel 3 XL) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.101 Mobile Safari/537.36"}
        # 直接分成 38 个分类，一页一个分类：点“第 20 页”就进第 20 页的 40 部
        self.fallback = [{"type_id": self._cat_url(n), "type_name": "欧美中字 第%d页" % n} for n in range(1, _PAGECOUNT + 1)]
        self._apply_extend(extend)
    def _apply_extend(self, extend):
        if not extend: return
        s = str(extend).strip()
        if s.startswith("cookie="): s = s[len("cookie="):]
        for part in s.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                k, v = k.strip(), v.strip()
                if k:
                    try: self.session.cookies.set(k, v, domain=".hdys.net")
                    except Exception: pass
    def _get(self, url):
        if url in self.cache: return self.cache[url]
        text = ""
        for attempt in range(2):
            try:
                r = self.session.get(url, headers=self.headers, timeout=10, verify=False, allow_redirects=True)
                r.encoding = "utf-8"
                text = r.text or ""
                if r.status_code in (403, 503) or not text:
                    text = ""
                    time.sleep(1)
                    continue
                break
            except Exception:
                text = ""
                time.sleep(1)
                continue
        if text:
            self.cache[url] = text
        return text
    def _fix(self, u):
        if not u: return ""
        if u.startswith("//"): return "https:" + u
        if u.startswith("/"): return self.host.rstrip("/") + u
        return u
    def _ok(self, u):
        t = self._get(u)
        return len(t) > 200 and any(x in t for x in ["花都影视", "欧美中字", "oumeizhongzi"])
    def _domain(self):
        for u in domain_list:
            if self._ok(u): return u
        return domain_list[0]
    def _mid(self, text, a, b):
        i = text.find(a)
        if i < 0: return ""
        j = text.find(b, i + len(a))
        return "" if j < 0 else text[i + len(a):j].replace("\\", "")
    def _txt(self, s):
        return re.sub(r'\s+', " ", re.sub(r'<[^>]+>', "", html.unescape(s))).strip()
    def _is_ad(self, s):
        if not s: return False
        low = s.lower()
        return any(w in low for w in _AD_WORDS) or any(h in low for h in _AD_HOSTS)
    def _is_bad_url(self, s):
        if not s: return True
        low = s.lower()
        return any(w in low for w in _BAD_URLS)
    def _pic(self, s):
        for k in ["data-src", "data-original", "data-lazy-src", "src"]:
            m = re.search(r'<img[^>]+%s=["\']([^"\']+)' % k, s)
            if m:
                u = m.group(1).strip()
                if u and "blank" not in u.lower() and "loading" not in u.lower() and "default" not in u.lower():
                    return self._fix(u)
        m = re.search(r'(https?://[^\s"\'<>]+\.(?:jpg|jpeg|png|webp))', s)
        return self._fix(m.group(1)) if m else ""
    def _videos(self, text):
        # 封面一个链接、标题另一个链接很常见：先找所有详情链接，
        # 再在链接前后找标题和封面
        out, seen = [], set()
        for m in re.finditer(r'href=["\']([^"\']*?/voddetail(\d+)\.html)["\']', text):
            raw_href, vid = m.group(1), m.group(2)
            href = self._fix(raw_href)
            if href in seen: continue
            window = text[max(0, m.start() - 1500):m.start() + 1500]
            names, pic = [], ""
            for am in re.finditer(r'(<a[^>]*href=["\']' + re.escape(raw_href) + r'["\'][^>]*>)([\s\S]*?)</a>', text):
                tag, inner = am.group(1), am.group(2)
                tm = re.search(r'title=["\']([^"\']+)["\']', tag)
                if tm: names.append(tm.group(1).strip())
                alt = re.search(r'alt=["\']([^"\']+)["\']', inner)
                if alt: names.append(alt.group(1).strip())
                t = self._txt(inner)
                if t: names.append(t)
                if not pic: pic = self._pic(tag + inner)
            if not pic: pic = self._pic(window)
            name = max(names, key=len) if names else ""
            name = re.sub(r'\s+', " ", name).strip()
            if not name or len(name) < 2: continue
            if self._is_ad(href + name): continue
            if not pic: continue
            if self._is_ad(pic) or self._is_bad_url(pic): continue
            if "7976.top" not in pic and "hdys.net" not in pic: continue
            seen.add(href)
            txt_window = re.sub(r'<img[^>]+>', '', text[m.start():m.start() + 1500])
            dm = re.search(r'(\d{1,2}:\d{2}:\d{2})', txt_window)
            remark = dm.group(1) if dm else ""
            out.append({"vod_id": href, "vod_name": name, "vod_pic": pic, "vod_remarks": remark})
        return out
    def _cat_url(self, pg):
        if pg <= 1: return self._fix(_CAT)
        return self.host.rstrip("/") + "/vodshow/oumeizhongzi--------%d---.html" % pg
    def _cat_text(self, pg):
        return self._get(self._cat_url(pg))
    def homeContent(self, filter):
        return {"class": self.fallback, "list": self._videos(self._cat_text(1)), "filters": {}}
    def homeVideoContent(self):
        return {"list": self._videos(self._cat_text(1))}
    def categoryContent(self, cid, pg, filter, ext):
        # 分类就是页码：cid 是 /vodshow/oumeizhongzi-----------.html 就是第 1 页，
        # /vodshow/oumeizhongzi--------20---.html 就是第 20 页；pg 参数也认，cid 优先
        pg = int(pg or 1)
        m = re.search(r'oumeizhongzi--------(\d+)---', str(cid or ""))
        if m: pg = int(m.group(1))
        text = self._cat_text(pg)
        return {"page": pg, "pagecount": _PAGECOUNT, "limit": _LIMIT, "total": _TOTAL, "list": self._videos(text)}
    def detailContent(self, ids):
        did = self._fix(ids[0])
        text = html.unescape(self._get(did))
        name = ""
        hm = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', text)
        if hm: name = self._txt(hm.group(1))
        if not name:
            m = re.search(r'<title>([\s\S]*?)</title>', text)
            name = self._txt(m.group(1)).replace("详情介绍", "").replace("-欧美中字-欧美-花都影视-花都资源", "").strip() if m else ""
        pic = self._pic(text)
        if self._is_ad(pic): pic = ""
        # 演员：页面“演员：”后的一串人名；时长：05:03:40 这种；年份：原标题 MarcDorcel.2025. 里的 2025
        actor = ""
        am = re.search(r'演员[：:]\s*([^<\n]{2,200})', self._txt(text))
        if am: actor = re.split(r'时长|分类|日期|类别|播放|简介', am.group(1))[0].strip()
        dur = ""
        dm = re.search(r'(\d{1,2}:\d{2}:\d{2})', text)
        if dm: dur = dm.group(1)
        year = ""
        ym = re.search(r'(20\d\d)', text)
        if ym: year = ym.group(1)
        tags = " ".join(dict.fromkeys([html.unescape(x).strip() for x in re.findall(r'/vodsearch/[^"\']+["\'][^>]*>([^<]+)</a>', text)]))
        content = ""
        cm = re.search(r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)["\']', text)
        if cm: content = html.unescape(cm.group(1)).strip()
        # 播放地址：/vodplay/<ID>-<线路>-<集数>.html，按线路分组，实测只有 1 条线路、1 集
        plays = {}
        for raw, vid, line, ep in re.findall(r'href=["\']([^"\']*?/vodplay/(\d+)-(\d+)-(\d+)\.html)["\']', text):
            plays.setdefault(line, []).append((ep, self._fix(raw)))
        if not plays:
            vid = re.search(r'/voddetail(\d+)\.html', did)
            if vid: plays = {"1": [("1", self._fix("/vodplay/%s-1-1.html" % vid.group(1)))]}
        play_from, play_url = [], []
        for line in sorted(plays, key=lambda x: int(x)):
            eps = sorted(plays[line], key=lambda x: int(x[0]))
            play_from.append("线路%s" % line)
            play_url.append("#".join(["第%s集$%s" % (ep, u) for ep, u in eps]))
        return {"list": [{"vod_id": did, "vod_name": name, "vod_pic": pic, "vod_director": "", "vod_actor": actor, "vod_remarks": dur, "vod_year": year, "vod_area": "", "vod_tag": tags, "vod_content": content or name, "vod_play_from": "$$$".join(play_from), "vod_play_url": "$$$".join(play_url)}]}
    def searchContentPage(self, key, quick, pg):
        pg = int(pg or 1)
        # 实测：/vodsearch/-------------.html?wd=<URL编码>，如 wd=%E5%95%84%E6%9C%A8%E9%B8%9F
        url = self.host.rstrip("/") + "/vodsearch/-------------.html?wd=" + urllib.parse.quote(key)
        text = self._get(url)
        out = self._videos(text)
        total = 0
        tm = re.search(r'查找到[^0-9]*(\d+)\s*个结果', text)
        if tm: total = int(tm.group(1))
        pagecount = 1
        pm = re.search(r'当前第\s*\d+\s*/\s*(\d+)\s*页', text)
        if pm: pagecount = int(pm.group(1))
        return {"list": out, "page": pg, "pagecount": pagecount, "limit": _LIMIT, "total": total}
    def searchContent(self, key, quick, pg="1"):
        return self.searchContentPage(key, quick, pg)
    def _decode_player_data_url(self, enc):
        # player_data.url 是 base64 编码的 URL 编码字符串：base64 解码后再 URL 解码
        try:
            s = enc.strip()
            # 补齐 base64 填充
            s += "=" * (-len(s) % 4)
            step1 = base64.b64decode(s).decode("utf-8", errors="ignore")
            real = urllib.parse.unquote(step1).strip()
            return real
        except Exception:
            return ""
    def playerContent(self, flag, id, vipFlags):
        # id 是播放页 /vodplay/<ID>-<线路>-<集数>.html。
        # 优先解析 player_data.url（base64 + URL 编码的直链 m3u8），拿不到再找
        # iframe / m3u8 / mp4，最后 parse=1 交给播放器在播放页里嗅探；广告外站一律跳过
        did = self._fix(str(id).strip().split("$")[-1])
        text = self._get(did)
        if not text:
            return {"parse": 1, "playUrl": "", "url": did, "header": getattr(self, "mheaders", {})}
        # 1) player_data.url：{"flag":"play","encrypt":2,...,"url":"<base64>"}
        pm = re.search(r'player_data\s*=\s*\{[^}]*?"url"\s*:\s*"([^"]+)"', text, re.S)
        if pm:
            u = self._decode_player_data_url(pm.group(1))
            if u.startswith("http") and not self._is_ad(u) and not self._is_bad_url(u):
                return {"parse": 0, "playUrl": "", "url": u, "header": getattr(self, "mheaders", {})}
        # 2) 直链 / iframe / video 标签
        for pat in [r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', r'<iframe[^>]+src=["\']([^"\']+)["\']', r'<video[^>]+src=["\']([^"\']+)["\']', r'file\s*:\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)["\']', r'source\s+src=["\']([^"\']+)["\']', r'(?:video_url|play_url|url)\s*[:=]\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)["\']']:
            for m in re.finditer(pat, text):
                u = self._fix(html.unescape(m.group(1)).strip())
                if self._is_ad(u) or self._is_bad_url(u): continue
                if u.startswith("http"):
                    if u.endswith(".m3u8") or u.endswith(".mp4"):
                        return {"parse": 0, "playUrl": "", "url": u, "header": getattr(self, "mheaders", {})}
                    return {"parse": 1, "playUrl": "", "url": u, "header": getattr(self, "mheaders", {})}
        return {"parse": 1, "playUrl": "", "url": did, "header": getattr(self, "mheaders", {})}
