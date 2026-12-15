# -*- coding: utf-8 -*-
# TNAFlix 成人站源，OK影视/Py影视 type=3（2026-12-14 实测）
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
    HOST = "https://www.tnaflix.com"
    NAME = "TNAFlix"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
    # 未成年相关噱头一律过滤（分类和标题）
    BAD = ("萝莉","幼女","未成年","loli","lolita","teen","underage","schoolgirl","school girl","young girl","child","preteen","jailbait")
    CATS = [('featured', '精选'), ('hd-videos', '高清'), ('blowjob-videos', '口交'), ('creampie-videos', '内射'), ('fetish-videos', '恋物'), ('masturbation-videos', '自慰'), ('squirting-videos', '潮吹'), ('softcore-videos', '软色情')]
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
        for path, pic, name in re.findall(r'href="(https://www\.tnaflix\.com/[^"]+/video\d+)"[^>]*>\s*<img[^>]+src="([^"]+)"[^>]+alt="([^"]*)"', text):
            if path in seen or self._bad(name) or self._bad(path): continue
            seen.add(path)
            out.append({"vod_id": path, "vod_name": name.strip(), "vod_pic": pic, "vod_remarks": ""})
        return out
    def homeContent(self, filter=None):
        lst = []
        try: lst = self._cards(self._get("/featured"))
        except Exception: pass
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS], "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        lst = self._cards(self._get("/%s/%d" % (str(tid), pg)))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def detailContent(self, ids):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        text = self._get(url)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).strip() if title else url
        mp4s = re.findall(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', text.replace("\\/", "/"))
        play = ""
        for res in ("720p", "480p", "360p", "240p"):
            hit = [u for u in mp4s if res in u]
            if hit: play = hit[0]; break
        if not play and mp4s: play = mp4s[-1]
        pic = re.search(r'property="og:image" content="([^"]+)"', text)
        vod = {"vod_id": url, "vod_name": name, "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "在线播放", "vod_play_url": ("第1集$" + play) if play else "",
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try: lst = self._cards(self._get("/search?what=%s&page=%d" % (urllib.parse.quote(str(key)), pg)))
        except Exception: lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        return self._play(url)
