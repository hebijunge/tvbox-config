# -*- coding: utf-8 -*-
# 久久瑟瑟（站点 title）MacCMS 源，OK影视/Py影视 type=3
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
    HOST = "https://iegeewiet-4mag.hscwang26y2m.xyz"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
    # 首页导航解析失败时的兜底分类（id 实测于 2026-12-14）
    FALLBACK = [("63", "AI短剧"), ("45", "视频一区"), ("46", "视频二区"),
                ("47", "视频三区"), ("49", "国产精品"), ("50", "日本无码"),
                ("52", "中文字幕"), ("53", "欧美极品"), ("54", "动漫精品"),
                ("51", "精品日韩"), ("64", "网红主播"), ("66", "国产自拍")]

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
        return "久久瑟瑟"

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

    # ---------- 网络 ----------
    def _get(self, path):
        url = path if path.startswith("http") else self.host + path
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Referer": self.host + "/"}
        last = None
        for _ in range(2):
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=15, verify=False)
                    # 跟随跳转后更新 host，域名轮换自动适配
                    if r.url and "/vod" in r.url:
                        self.host = urllib.parse.urlparse(r.url).scheme + "://" + \
                            urllib.parse.urlparse(r.url).netloc
                    return _html.unescape(r.text)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return _html.unescape(resp.read().decode("utf-8", "ignore"))
            except Exception as e:
                last = e
        raise last

    # ---------- 解析 ----------
    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="/voddetail/(\d+)/"[^>]*title="([^"]*)"[^>]*>'
            r'(?:<img[^>]+(?:data-original|src)="([^"]*)")?', re.S)
        for vid, name, pic in pat.findall(text):
            if vid in seen:
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pic or "", "vod_remarks": ""})
        if not out:  # 兜底：只有链接和标题文本
            for vid, name in re.findall(
                    r'href="/voddetail/(\d+)/"[^>]*>([^<]{2,60})<', text):
                if vid not in seen:
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": name.strip(),
                                "vod_pic": "", "vod_remarks": ""})
        return out

    def homeContent(self, filter=None):
        classes = []
        try:
            text = self._get("/jlhs")
            seen = {}
            for href, name in re.findall(
                    r'href="/vodtype/(\d+)/"[^>]*>(.*?)</a>', text, re.S):
                name = re.sub(r"<[^>]+>", "", name).strip()
                if name and href not in seen:
                    seen[href] = name
            classes = [{"type_id": k, "type_name": v} for k, v in seen.items()]
            lst = self._cards(text)
        except Exception:
            lst = []
        if not classes:
            classes = [{"type_id": k, "type_name": v} for k, v in self.FALLBACK]
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid).strip("/")
        tid = re.sub(r"^vodtype/", "", tid)
        pg = int(pg or 1)
        path = "/vodtype/%s/" % tid if pg <= 1 else "/vodtype/%s-%d/" % (tid, pg)
        lst = self._cards(self._get(path))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.search(r"\d+", vid).group(0) if re.search(r"\d+", vid) else vid
        text = self._get("/voddetail/%s/" % vid)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).split("_")[0].strip() if title else vid
        pic = re.search(r'(?:data-original|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', text)
        lines = {}
        for sid, nid, ep in re.findall(
                r'href="/vodplay/%s-(\d+)-(\d+)/"[^>]*>([^<]*)<' % vid, text):
            ep = ep.strip() or ("第%s集" % nid)
            lines.setdefault(sid, {})[int(nid)] = "%s$/vodplay/%s-%s-%s/" % (ep, vid, sid, nid)
        play_from, play_url = [], []
        for sid in sorted(lines, key=int):
            play_from.append("线路%s" % sid)
            play_url.append("#".join(lines[sid][k] for k in sorted(lines[sid])))
        vod = {"vod_id": vid, "vod_name": name,
               "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "$$$".join(play_from) or "在线播放",
               "vod_play_url": "$$$".join(play_url),
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        wd = urllib.parse.quote(str(key))
        if pg <= 1:
            path = "/vodsearch/%s-------------/" % wd
        else:
            path = "/vodsearch/%s----------%d---/" % (wd, pg)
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
