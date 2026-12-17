# -*- coding: utf-8 -*-
# 色剧场 MacCMS 源，OK影视/Py影视 type=3
# 发布页 sejuchang4.com，线路 sejuchang1-10.cc 自动轮换；extend 传新域名可覆盖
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

BAD = re.compile(r"萝莉|幼女|未成年|少女|学生|强奸|loli", re.I)


class Spider(_Base):
    HOSTS = ["https://www.sejuchang%d.cc" % i for i in range(1, 11)]
    UA = ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    FALLBACK = [("47", "国产传媒"), ("42", "酒店探花"), ("41", "吃瓜黑料"),
                ("20", "日韩无码"), ("34", "中文字幕"), ("21", "国产主播"),
                ("25", "自拍偷拍"), ("46", "熟女少妇"), ("35", "人妻系列"),
                ("33", "AI换脸"), ("40", "AV解说"), ("22", "日韩精品")]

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
        return "色剧场"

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
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        hosts = [self.host] + [h for h in self.HOSTS if h != self.host]
        last = None
        for host in hosts[:4]:
            url = path if path.startswith("http") else host + path
            headers["Referer"] = host + "/"
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=15, verify=False)
                    if r.status_code == 200 and len(r.content) > 2000:
                        self.host = host
                        return _html.unescape(r.content.decode("utf-8", "ignore"))
                    last = Exception("HTTP %s" % r.status_code)
                else:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        self.host = host
                        return _html.unescape(resp.read().decode("utf-8", "ignore"))
            except Exception as e:
                last = e
        raise last

    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="/voddetail/(\d+)\.html"><img[^>]+src="([^"]*)"[^>]*alt="([^"]*)"', re.S)
        for vid, pic, name in pat.findall(text):
            if vid in seen or BAD.search(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pic or "", "vod_remarks": ""})
        if not out:
            for vid, name in re.findall(
                    r'href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"', text):
                if vid not in seen and not BAD.search(name):
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": name.strip(),
                                "vod_pic": "", "vod_remarks": ""})
        return out

    def homeContent(self, filter=None):
        classes, lst = [], []
        try:
            text = self._get("/")
            seen = {}
            for href, name in re.findall(
                    r'href="/vodtype/(\d+)\.html"[^>]*>(.*?)</a>', text, re.S):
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
        path = "/vodtype/%s.html" % tid if pg <= 1 else "/vodtype/%s-%d.html" % (tid, pg)
        lst = self._cards(self._get(path))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.search(r"\d+", vid).group(0) if re.search(r"\d+", vid) else vid
        text = self._get("/voddetail/%s.html" % vid)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).split("-")[0].strip() if title else vid
        pic = re.search(r'(?:data-original|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', text)
        lines = {}
        for sid, nid in re.findall(r'href="/vodplay/%s-(\d+)-(\d+)\.html"' % vid, text):
            lines.setdefault(sid, {})[int(nid)] = "第%s集$/vodplay/%s-%s-%s.html" % (nid, vid, sid, nid)
        play_from, play_url = [], []
        for sid in sorted(lines, key=int):
            play_from.append("线路%s" % sid)
            play_url.append("#".join(lines[sid][k] for k in sorted(lines[sid])))
        if not play_url:
            play_from, play_url = ["在线播放"], ["播放$/vodplay/%s-1-1.html" % vid]
        vod = {"vod_id": vid, "vod_name": name,
               "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "$$$".join(play_from),
               "vod_play_url": "$$$".join(play_url),
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        wd = urllib.parse.quote(str(key))
        # 站内搜索表单 GET /vodsearch/-------------.html?wd=，频繁操作会被限流
        path = "/vodsearch/-------------.html?wd=%s" % wd
        try:
            lst = self._cards(self._get(path))
        except Exception:
            lst = []
        return {"list": lst, "page": pg, "pagecount": pg,
                "limit": len(lst), "total": len(lst)}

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
