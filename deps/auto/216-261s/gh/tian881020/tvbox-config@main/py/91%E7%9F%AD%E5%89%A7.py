# -*- coding: utf-8 -*-
# 91短剧源（91dj1.com），OK影视/Py影视 type=3，2026-12-14 实测
# 替代 Netflav短剧：手机 UA、超时8秒失败快切域名、列表减负、失败返回空不抛错
# 域名轮换时改 HOST，或在配置 extend 里传新域名（http 开头即可）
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
    HOST = "https://91dj1.com"
    HOSTS = ["https://91dj1.com", "https://91dj14.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    # 过滤未成年相关分类（校园青春不收）与标题关键词
    BAD = ("萝莉", "幼女", "未成年", "少女", "学生妹", "校服", "loli", "teen")
    CATS = [("rec-hot-drama", "热门精选"), ("rec-new-releases", "最新更新"),
            ("rec-urban-emotion", "都市情感"), ("rec-ancient-travel", "古装穿越"),
            ("rec-suspense-mind", "悬疑脑洞"), ("rec-family-drama", "家庭伦理"),
            ("rec-tearjerker", "虐恋催泪"), ("rec-career-inspire", "职场逆袭")]

    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None

    def getName(self): return "91短剧"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action=""): return ""

    def _get(self, path):
        if path.startswith("http"):
            urls = [path]
        else:
            hosts = [self.host] + [h for h in self.HOSTS if h != self.host]
            urls = [h + path for h in hosts]
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept-Encoding": "gzip, deflate", "Referer": self.host + "/"}
        last = None
        for url in urls:
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=(4, 8), verify=False)
                    if r.status_code != 200 or len(r.text) < 3000:
                        last = Exception("HTTP %s len %s" % (r.status_code, len(r.text)))
                        continue
                    return _html.unescape(r.text)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    text = resp.read().decode("utf-8", "ignore")
                    if len(text) < 3000:
                        last = Exception("short response")
                        continue
                    return _html.unescape(text)
            except Exception as e:
                last = e
        raise last

    def _bad(self, name):
        n = (name or "").lower()
        return any(k in n for k in self.BAD)

    def _cards(self, text):
        # 封面在 Nuxt payload 里：id,"标题","封面URL" 形态
        pics = {}
        for vid, pic in re.findall(r'(\d+),"[^"]*","(https:(?:\\u002F|/)(?:\\u002F|/)pic\.[^"]+?\.(?:jpg|png|webp))"', text):
            pics.setdefault(vid, pic.replace("\\u002F", "/"))
        out, seen = [], set()
        for vid, name in re.findall(r'href="/drama/detail/(\d+)/"[^>]*>.*?<img[^>]+alt="([^"]*)"', text, re.S):
            if vid in seen or self._bad(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pics.get(vid, ""), "vod_remarks": ""})
        return out

    def homeContent(self, filter=None):
        try:
            lst = self._cards(self._get("/drama/rec-hot-drama/"))[:30]
        except Exception:
            lst = []
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS],
                "filters": {}, "list": lst}

    def homeVideoContent(self): return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        tid = str(tid).strip("/")
        if tid not in dict(self.CATS):
            tid = "rec-hot-drama"
        path = "/drama/%s/" % tid if pg <= 1 else "/drama/%s/page/%d/" % (tid, pg)
        try:
            lst = self._cards(self._get(path))[:36]
        except Exception:
            lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        m = re.search(r"\d+", vid)
        vid = m.group(0) if m else ""
        text = self._get("/drama/detail/%s/" % vid)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).split("-")[0].strip() if title else vid
        pic = re.search(r'https:(?:\\u002F|/)(?:\\u002F|/)pic\.[^"\\]+?\.(?:jpg|png|webp)', text)
        pic_url = pic.group(0).replace("\\u002F", "/") if pic else ""
        eps = sorted(set(int(x) for x in re.findall(r'href="/drama/video/%s/ep-(\d+)/"' % vid, text)))
        items = ["第1集$/drama/video/%s/" % vid]
        items += ["第%d集$/drama/video/%s/ep-%d/" % (n, vid, n) for n in eps if n > 1]
        vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic_url,
               "vod_play_from": "在线播放", "vod_play_url": "#".join(items),
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        # 站内搜索为前端接口，服务端页面不带结果；拿不到返回空不抛错
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        play = ""
        if re.search(r"\.(m3u8|mp4)(\?|$)", url):
            play = url
        else:
            try:
                text = self._get(url if url.startswith("/") else "/" + url.lstrip("/"))
                text = text.replace("\\u002F", "/").replace("\\/", "/")
                mm = re.search(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*', text)
                play = mm.group(0) if mm else ""
            except Exception:
                play = ""
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}
