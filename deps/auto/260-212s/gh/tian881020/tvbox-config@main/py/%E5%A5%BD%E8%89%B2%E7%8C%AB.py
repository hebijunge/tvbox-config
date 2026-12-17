# -*- coding: utf-8 -*-
# 好色猫 MacCMS 源，OK影视/Py影视 type=3
# 永久入口 haosemao.buzz，线路 haosemao.sbs / haosemao2-4.sbs 自动轮换
# 注意：必须用手机 UA，桌面 UA 播放页会被 Cloudflare 403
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

BAD = re.compile(r"萝莉|幼女|未成年|少女|学生妹|嫩妹|loli|teen", re.I)


class Spider(_Base):
    HOSTS = ["https://haosemao.sbs", "https://haosemao2.sbs",
             "https://haosemao3.sbs", "https://haosemao4.sbs"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    FALLBACK = [("21", "网友自拍"), ("22", "酒店探花"), ("51", "AI短剧"),
                ("52", "AI换脸"), ("53", "AV解说"), ("27", "福利姬"),
                ("28", "人气主播"), ("30", "JAV无码中字"), ("32", "JAV无码"),
                ("29", "有码字幕"), ("50", "吃瓜黑料"), ("42", "欧美大片")]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.host = self.HOSTS[0]
        self._sess = requests.Session() if requests else None

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
            self.HOSTS = [self.host] + self.HOSTS
        return None

    def getName(self):
        return "好色猫"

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

    def _get(self, path):
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept": "text/html,application/xhtml+xml"}
        hosts = [self.host] + [h for h in self.HOSTS if h != self.host]
        last = None
        for host in hosts:
            url = path if path.startswith("http") else host + path
            headers["Referer"] = host + "/"
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=8, verify=False)
                    if r.status_code == 200 and len(r.content) > 2000:
                        self.host = host
                        return _html.unescape(r.content.decode("utf-8", "ignore"))
                    last = Exception("HTTP %s" % r.status_code)
                    continue
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    body = resp.read()
                    if len(body) > 2000:
                        self.host = host
                        return _html.unescape(body.decode("utf-8", "ignore"))
                    last = Exception("short body")
            except Exception as e:
                last = e
        raise last

    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="/index\.php/vod/play/id/(\d+)/sid/\d+/nid/\d+\.html"[^>]*>\s*'
            r'<div class="img">\s*<img[^>]+src="([^"]*)"[^>]*alt="([^"]*)"', re.S)
        for vid, pic, name in pat.findall(text):
            if vid in seen or BAD.search(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pic or "", "vod_remarks": ""})
        if not out:
            for vid in re.findall(r'/index\.php/vod/play/id/(\d+)/sid/', text):
                if vid not in seen:
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": vid,
                                "vod_pic": "", "vod_remarks": ""})
        return out

    def homeContent(self, filter=None):
        classes, lst = [], []
        try:
            text = self._get("/")
            seen = {}
            for href, name in re.findall(
                    r'href="/index\.php/vod/type/id/(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
                name = re.sub(r"<[^>]+>", "", name).strip()
                if name and href not in seen and not BAD.search(name):
                    seen[href] = name
            classes = [{"type_id": k, "type_name": v} for k, v in seen.items()]
            lst = self._cards(text)
        except Exception:
            pass
        if not classes:
            classes = [{"type_id": k, "type_name": v} for k, v in self.FALLBACK]
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = re.sub(r"\D", "", str(tid))
        pg = int(pg or 1)
        if pg <= 1:
            path = "/index.php/vod/type/id/%s.html" % tid
        else:
            path = "/index.php/vod/type/id/%s/page/%d.html" % (tid, pg)
        lst = self._cards(self._get(path))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.search(r"\d+", vid).group(0) if re.search(r"\d+", vid) else vid
        name, pic = vid, ""
        try:
            text = self._get("/index.php/vod/play/id/%s/sid/1/nid/1.html" % vid)
            m = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S) or \
                re.search(r'property="og:title" content="([^"]*)"', text)
            if m:
                name = re.sub(r"<[^>]+>", "", m.group(1)).strip() or vid
            p = re.search(r'property="og:image" content="([^"]*)"', text)
            pic = p.group(1) if p else ""
        except Exception:
            pass
        vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
               "vod_play_from": "在线播放",
               "vod_play_url": "播放$/index.php/vod/play/id/%s/sid/1/nid/1.html" % vid,
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        wd = urllib.parse.quote(str(key))
        path = "/index.php/vod/search.html?wd=%s" % wd
        if pg > 1:
            path += "&page=%d" % pg
        try:
            lst = self._cards(self._get(path))
        except Exception:
            lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            url = str(ids[0]) if ids else ""
        else:
            url = str(ids or "")
        if re.search(r"\.(m3u8|mp4)(\?|$)", url):
            return {"parse": 0, "jx": 0, "url": url,
                    "header": {"User-Agent": self.UA, "Referer": self.host + "/"}}
        text = self._get(url if url.startswith("/") else "/" + url.lstrip("/"))
        play = ""
        m = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>", text, re.S)
        if m:
            try:
                data = json.loads(m.group(1))
                play = data.get("url") or ""
                enc = data.get("encrypt", 0)
                if play and enc == 1:
                    import base64
                    play = base64.b64decode(play).decode("utf-8", "ignore")
                elif play and enc == 2:
                    import base64
                    play = urllib.parse.unquote(
                        base64.b64decode(play).decode("utf-8", "ignore"))
            except Exception:
                play = ""
        if not play:
            mm = re.search(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*',
                           text.replace("\\/", "/"))
            play = mm.group(0) if mm else ""
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}
