# -*- coding: utf-8 -*-
# XNXX 成人站源，OK影视/Py影视 type=3（2026-12-14 实测）
# 域名轮换时改 HOST，或在配置 extend 里传新域名
import html as _html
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
    HOST = "https://www.xnxx.com"
    NAME = "XNXX"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
    # 未成年相关噱头一律过滤（分类和标题）
    BAD = ("萝莉","幼女","未成年","loli","lolita","teen","underage","schoolgirl","school girl","young girl","child","preteen","jailbait")
    CATS = [('best', '热门'), ('chinese', '国产'), ('japanese', '日本'), ('milf', '熟女'), ('amateur', '素人'), ('lesbian', '女同'), ('anal', '肛交')]
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None
    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None
    def getName(self): return self.NAME
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action=""): return ""
    def _bad(self, s):
        s = (s or "").lower()
        return any(b in s for b in self.BAD)
    def _get(self, path):
        url = path if path.startswith("http") else self.host + path
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9", "Referer": self.host + "/"}
        last = None
        for _ in range(2):
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=20, verify=False)
                    return _html.unescape(r.text)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return _html.unescape(resp.read().decode("utf-8", "ignore"))
            except Exception as e:
                last = e
        raise last
    def _play(self, play):
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}

    def _cards(self, text):
        out, seen = [], set()
        for m in re.finditer(r'href="(/video-[^"]+)"[^>]*>.*?<img[^>]+data-src="([^"]+\.jpg[^"]*)"', text, re.S):
            path, pic = m.group(1), m.group(2)
            if path in seen: continue
            seen.add(path)
            seg = text[m.end():m.end()+1200]
            tm = re.search(r'title="([^"]{3,120})"', seg)
            name = tm.group(1) if tm else path.rstrip("/").split("/")[-1].replace("_", " ")
            if self._bad(name) or self._bad(path): continue
            out.append({"vod_id": path, "vod_name": name.strip(), "vod_pic": pic, "vod_remarks": ""})
        return out
    def homeContent(self, filter=None):
        lst = []
        try: lst = self._cards(self._get("/best/1"))
        except Exception: pass
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS], "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1); tid = str(tid)
        if tid in ("new", "best"):
            lst = self._cards(self._get("/%s/%d" % (tid, pg)))
        else:
            lst = self._cards(self._get("/search/%s/%d" % (urllib.parse.quote(tid), pg - 1)))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def detailContent(self, ids):
        path = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        text = self._get(path)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).strip() if title else path
        m = re.search(r"setVideoHLS\(['\"]([^'\"]+)", text) or re.search(r"setVideoUrlHigh\(['\"]([^'\"]+)", text)
        play = m.group(1) if m else ""
        pic = re.search(r'property="og:image" content="([^"]+)"', text)
        vod = {"vod_id": path, "vod_name": name, "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "在线播放", "vod_play_url": ("第1集$" + play) if play else "",
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try: lst = self._cards(self._get("/search/%s/%d" % (urllib.parse.quote(str(key)), pg - 1)))
        except Exception: lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        return self._play(url)
