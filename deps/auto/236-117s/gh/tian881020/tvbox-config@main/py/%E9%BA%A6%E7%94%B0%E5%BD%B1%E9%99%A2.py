# -*- coding: utf-8 -*-
# 麦田影院（mtyy7.com）MacCMS 源，OK影视/Py影视 type=3
# 域名轮换时改 HOST，或在配置 extend 里传新域名（http 开头即可）
import html as _html
import json
import re
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass


class Spider(_Base):
    HOST = "https://www.mtyy7.com"
    UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
    # 首页导航实测分类（2026-12-14）
    CATS = [("26", "短剧"), ("1", "电影"), ("2", "电视剧"),
            ("4", "动漫"), ("3", "综艺")]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None

    def getName(self):
        return "麦田影院"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))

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

    def _get(self, url):
        headers = {"User-Agent": self.UA, "Referer": self.host + "/"}
        last = None
        for _ in range(3):
            try:
                if self._sess:
                    r = self._sess.get(url, headers=headers, timeout=20)
                    r.encoding = "utf-8"
                    if r.status_code == 200 and len(r.text) > 2000:
                        return r.text
                    last = Exception("status %s" % r.status_code)
                else:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        return resp.read().decode("utf-8", "ignore")
            except Exception as e:
                last = e
        if last:
            raise last
        return ""

    def _cards(self, text):
        items, seen = [], set()
        # 卡片：public-list-exp 链接带 title，img data-src 封面，public-list-prb 角标
        pat = re.compile(
            r'href="/voddetail/(\d+)\.html"\s+title="([^"]*)"[^>]*>'
            r'(?:<img[^>]*data-src="([^"]*)"[^>]*>)?'
            r'(?:.*?<span class="public-list-prb[^"]*">([^<]*)</span>)?',
            re.S)
        for m in pat.finditer(text):
            vid, name, pic, remark = m.groups()
            if vid in seen or not name:
                continue
            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": _html.unescape(name).strip(),
                "vod_pic": pic or "",
                "vod_remarks": (remark or "").strip(),
            })
        return items

    def homeContent(self, filter=None):
        return {"class": [{"type_id": i, "type_name": n} for i, n in self.CATS],
                "filters": {}}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get(self.host + "/"))[:60]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        # 分类页一次给全、无服务端分页，只给第一页避免重复
        if int(pg or 1) > 1:
            return {"page": int(pg), "pagecount": 1, "limit": 0,
                    "total": 0, "list": []}
        text = self._get("%s/vodtype/%s.html" % (self.host, tid))
        items = self._cards(text)
        return {"page": 1, "pagecount": 1, "limit": len(items),
                "total": len(items), "list": items}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        vid = re.search(r"\d+", str(ids or ""))
        vid = vid.group(0) if vid else ""
        text = self._get("%s/voddetail/%s.html" % (self.host, vid))
        title = re.search(r"<title>([^<]*)", text)
        name = title.group(1).split("电影")[0].split("-")[0].strip() if title else vid
        pic = re.search(r'property="og:image"\s+content="([^"]*)"', text)
        # 线路名在 anthology-tab，集在 anthology-list-box，顺序对应
        tabs = re.findall(r'anthology-tab.*?>(.*?)</div>', text, re.S)
        tab_names = []
        if tabs:
            tab_names = [_html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
                         for t in re.findall(r"<a[^>]*>(.*?)</a>", tabs[0], re.S)]
        boxes = re.findall(r'anthology-list-box[^"]*">(.*?)</ul>', text, re.S)
        froms, urls = [], []
        for idx, box in enumerate(boxes):
            eps = re.findall(r'href="(/vodplay/[^"]+)"[^>]*>([^<]*)</a>', box)
            if not eps:
                continue
            line_name = (tab_names[idx] if idx < len(tab_names) and tab_names[idx]
                         else "线路%d" % (idx + 1))
            # NB源播放地址为加密 token（非直链），无法解析，跳过该线路
            if line_name.upper().startswith("NB"):
                continue
            froms.append(line_name)
            urls.append("#".join("%s$%s" % (ep_name.strip() or "正片", ep_url)
                                 for ep_url, ep_name in eps))
        # MD源直链实测可达性最好，排到第一位；其余线路 CDN 可能拦机房 IP
        pairs = sorted(zip(froms, urls),
                       key=lambda p: 0 if p[0].upper().startswith("MD") else 1)
        froms = [p[0] for p in pairs]
        urls = [p[1] for p in pairs]
        vod = {
            "vod_id": vid, "vod_name": name,
            "vod_pic": pic.group(1) if pic else "",
            "vod_remarks": "", "vod_content": "",
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        # 站内搜索有验证拦截，尽力一试，拿不到返回空
        try:
            kw = urllib.parse.quote(str(key or ""))
            text = self._get("%s/vodsearch/%s-------------.html" % (self.host, kw))
            items = self._cards(text)
        except Exception:
            items = []
        return {"page": 1, "pagecount": 1, "limit": len(items),
                "total": len(items), "list": items}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        path = str(ids or "")
        url = path if path.startswith("http") else self.host + path
        text = self._get(url)
        play_url = ""
        m = re.search(r"player_data\s*=\s*(\{.*?\})\s*;?\s*</script>", text, re.S)
        if m:
            try:
                data = json.loads(m.group(1))
                play_url = data.get("url", "") or ""
                if data.get("encrypt") == 1 and play_url:
                    play_url = urllib.parse.unquote(play_url)
            except Exception:
                pass
        if play_url and not play_url.startswith("http"):
            play_url = ""
        if not play_url:
            mm = re.search(r"https?://[^\s\"'<>\\]+\.m3u8[^\s\"'<>\\]*", text)
            play_url = mm.group(0) if mm else url
        return {"parse": 0 if play_url else 1, "jx": 0, "playUrl": "",
                "url": play_url,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}
