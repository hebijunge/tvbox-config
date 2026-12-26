# -*- coding: utf-8 -*-
# 51原创短剧/51短剧源，OK影视/Py影视 type=3（2026-12-14 实测）
# 最新地址：主站 https://51djweb.com（canonical），镜像轮换时改 HOST 或配置 extend 传新域名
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
    HOST = "https://51djweb.com"
    MIRRORS = ["https://51djweb.com", "https://8843.vszsidmk.com", "https://bring.xqnexher.cc"]
    UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
    CATS = [("51-yuanchuang", "51原创"), ("ai-duanju", "AI成人短剧"),
            ("ai-manju", "AI成人漫剧"), ("ai-huanlian", "AI换脸"), ("ai-mogai", "AI魔改")]
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None
    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
            if self.host not in self.MIRRORS:
                self.MIRRORS = [self.host] + self.MIRRORS
        return None
    def getName(self): return "51原创短剧"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action=""): return ""
    def _fetch(self, host, path):
        url = path if path.startswith("http") else host + path
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9", "Referer": host + "/"}
        if self._sess is not None:
            r = self._sess.get(url, headers=headers, timeout=15, verify=False)
            if r.status_code >= 400:
                raise IOError("HTTP %s" % r.status_code)
            return _html.unescape(r.text)
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return _html.unescape(resp.read().decode("utf-8", "ignore"))
    def _get(self, path):
        hosts = [self.host] + [h for h in self.MIRRORS if h != self.host]
        last = None
        for host in hosts:
            try:
                text = self._fetch(host, path)
                self.host = host
                return text
            except Exception as e:
                last = e
        raise last
    def _cards(self, text):
        out, seen = [], set()
        pat = r'href="/video/(\d+)/"[^>]*>\s*<img[^>]+data-src="([^"]*)"[^>]*alt="([^"]*)"'
        for vid, pic, name in re.findall(pat, text):
            if vid in seen or not name.strip():
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pic, "vod_remarks": ""})
        if not out:
            for vid, name in re.findall(r'href="/video/(\d+)/"[^>]*>([^<]{2,60})<', text):
                if vid not in seen and name.strip():
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": name.strip(),
                                "vod_pic": "", "vod_remarks": ""})
        return out
    def homeContent(self, filter=None):
        try: lst = self._cards(self._get("/51-yuanchuang/"))
        except Exception: lst = []
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS],
                "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1); tid = str(tid).strip("/")
        # 站点分类页无服务端分页（?page= 返回同页），只给第一页避免重复
        lst = self._cards(self._get("/%s/" % tid)) if pg <= 1 else []
        return {"list": lst, "page": pg, "pagecount": 1,
                "limit": len(lst), "total": len(lst)}
    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        vid = re.search(r"\d+", vid).group(0)
        text = self._get("/video/%s/" % vid)
        m = re.search(r'property="og:title" content="([^"]*)"', text)
        name = m.group(1).split("-")[0].strip() if m else vid
        pic = re.search(r'property="og:image" content="([^"]*)"', text)
        eps = sorted(set(int(x) for x in re.findall(r'href="/video/%s/ep-(\d+)/"' % vid, text)))
        total = max(eps) if eps else 1
        items = ["第%d集$%s_%d" % (n, vid, n) for n in range(1, total + 1)]
        vod = {"vod_id": vid, "vod_name": name,
               "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "在线播放", "vod_play_url": "#".join(items),
               "vod_content": "", "vod_remarks": "共%d集" % total}
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try: lst = self._cards(self._get("/search/?q=" + urllib.parse.quote(str(key))))
        except Exception: lst = []
        return {"list": lst, "page": pg, "pagecount": pg, "limit": len(lst), "total": len(lst)}
    def playerContent(self, flag, ids, vipFlags=None):
        pid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        play = ""
        m = re.match(r"(\d+)_(\d+)$", pid.strip())
        if m:
            try:
                text = self._get("/api/videos/%s/play?ep=%s&page_texts=0" % (m.group(1), m.group(2)))
                data = json.loads(text)
                play = (data.get("data") or {}).get("video_url") or ""
            except Exception:
                play = ""
        elif re.search(r"\.(m3u8|mp4)(\?|$)", pid):
            play = pid
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}
