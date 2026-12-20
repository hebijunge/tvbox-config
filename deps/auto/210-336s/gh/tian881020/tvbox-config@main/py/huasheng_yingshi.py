# -*- coding: utf-8 -*-
# 花生影视 自写源: 仅按公开站点页面结构实现
import base64, html, json, re, threading, time, zlib
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        try:
            from base import Spider as _Base
        except Exception:
            class _Base(object):
                def init(self, extend=""): pass
                def getName(self): return ""
                def isVideoFormat(self, url): return False
                def manualVideoCheck(self): return False
                def destroy(self): pass
try:
    import requests as _rq
except Exception:
    _rq = None
import urllib.request, urllib.parse, ssl
UA = "Mozilla/5.0 (Linux; Android 14; 23113RKC6C Build/UKQ1.230804.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36"
_BANNED = ("未成年","偷拍","乱伦","幼女","萝莉","小学生","初中生","高中生")
def _clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", "", str(t or ""))).replace("\u200b","")
    return re.sub(r"\s+", " ", t).strip(" -_|")
def _bad(t): return any(b in str(t or "") for b in _BANNED)
class Spider(_Base):
    NAME = "花生影视"; HOST = "https://www.leti365.com"; SNAPSHOT = "eJyll+lOG1cUx18l4lMrJfHdl7xKFFV37tKmzYICrdRGkYgoxGYxIQ0NYklYA4iwCUKNDUHqs/jO2J/yCj2GpEozohqwZckz1hzN7577P+f87+Mee8/09fXcunb7cU//r73+u7sObnpwz/Vr5/cPzH3f+ed2PNlrrQ3fyV6+h6ueJ9ev/SeA/F8A/MTKWi6GXhzTOG5V6rkAdmFAHFlPjzfzVOjiV7zZOmO6Aw/cu9vXf56CXx66T6FaMiQ70Z2/Pgc3awPx9H26W0ufvojbY1njj7i1/Pmh3ru288wP/f29fbdKpeDvBvPgpvsNIXLTPrxf+rn33kPjSvBoiSAiMML4Bi5JQxkjhgQirA9Ee0KMM4lwngaBJb/5Y+/3n9/wyN83j37q7FbP+VK/wFWM469xs+punFuPu3vxWT1OTGbv3sXZ2SsTc0wwv0FLnFiBvcBCKYd1cNhLk1DBA+VaKMsKEmPMNM0R15fS1eN06S3C3UASUtIUKWqpUppKZi2mhDBtEgyIwhGDClIyjc9F9CVlrExmCwftqdNso94VJioFJpLgbbBeSYFkUNgIzThynEvpsSuKybHOb//bRtyYic+raXmytbQZK+NxZbNVHoJv3F5o1kbiykaX+EoxShzXjHmPuQxMWpYkKsEgaa9E4SwzKlgOf+O0dTgSJ1aajeWPx2OwiHRyJKuMNevD3VBjVUokNtohqZALDkoP0i4QdQ5KL0htfFFqJPPaaNYG48pU82g0K+91iu90ME4st2c+xOOBrqhlyclgjEEmQMIpp1DwCFMlmeLKJ5jYgtRUU6K/pk5fHaYDDZBHs16Pq0fZzO/Z7Ha68Cyd3mmeLMSpka7YeQkDtVFQeUw6w4JhWBuRSGghiTGQxaLsnBB1ocyz1ddxdT+urJ0vorVWaQ+/uLJaQBFIQIM2AnmvCXEYugcPicaYJJoKRwUliIWC6BLmSS7rpwPpQaO9OR13xmJtKNtvZI03sJBPai8/B/hYm28PnrQXD9P3T6+8EIJgIYF4ypwQFkaL4F5QnFjCMIybRCZMyIIL4ZLk2naz/i6t7cT1Z+ng0dUhQSklDhmWnAoVmE8Mh6wjq4mjlmmGGCs6XJjWPNe1h7bas4dxYuw8zx+PZyDJ7fmFOLvSOlhrDwy3lrbi0Ho6P3nVJbAzwXBqHeTIcUu1I8xhK4LxFimiLcjIFNU6fHKCKU82a432cjWdK38FWcQjaCHzWTnaby2OpVNDzfroVZ0MOdOXULBN0itPPBZe+xBUYq1nYBZIZw4XdTJAmZsFcWK2tTuejVXTSpeUYAZgG9TZXMcOK2bBuzjlVQJ6w7RoF+1Qklwn+lDNxg6y6ug36f5uVil/2x2q8jIIGE0cIB2RjhGJEBfCGwyOwRcVUgc17w1OXqV/7nRe1h0jIDmrEyKg0WPsnU04lUnojFZwiPYy6cy1x2x7Ma2uQRvMpj90RwkdG6wgwwpaOZFwETTFPEmkdZxAByxOKXKjM66etKp7cf51nNvNRve6A6WagwVkXHBqmERBQ/uApBpKiefgrC4Bmp+TcHIbWc8aB1l9H/a+O1AE9p+DjeKeQTVRLZ0FlWlh4ASjrS06FTuguVNWOnOQDZbjRC2du6K9/jed1lGjrFOSWu699SQxyCHnPDhsmOSXoBS5fS/X0/mBOL4IucwqR1BQXVY7MdJYyCnUeqAJY0ZSIj04JaI1VuISrLkm325U0+lqul2JkyfdUQZpYZgFrkOA8nFBW8fAS1tqDU8YuoxAc+0znRsA89M5Yz8fh+mc1d9mp7t//xUXX6YLx3H3JbjSLucU1p2W5a2SBEaUd5oEg7VEUmKKiIGjopAXt6w7T/4BQRf2fg=="
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self._cache = {}; self._deadline = 0
    def init(self, extend=""): self.extend = extend or ""
    def getName(self): return self.NAME
    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mp3|m4a)(\?|$)", str(url or ""), re.I))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def localProxy(self, param): return [404, "text/plain", b""]
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 5
        return max(1.0, min(5.0, left))
    def _get(self, url):
        if not url.startswith("http"): url = urllib.parse.urljoin(self.HOST + "/", url)
        h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9", "Referer": self.HOST + "/"}
        if _rq is not None:
            last = None
            for _try in range(2):
                try:
                    r = _rq.get(url, headers=h, timeout=self._timeout(), verify=False)
                    if r.status_code >= 400: raise RuntimeError("HTTP %s" % r.status_code)
                    return r.text
                except RuntimeError: raise
                except Exception as e:
                    last = e
                    if time.time() > self._deadline - 1: break
            raise last
        req = urllib.request.Request(url, headers=h)
        ctx = ssl._create_unverified_context()
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
        try:
            with opener.open(req, timeout=self._timeout()) as resp:
                return resp.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            raise RuntimeError("HTTP %s" % e.code)
    def _begin(self): self._deadline = time.time() + 12
    def _fail(self, reason):
        return {"page":1,"pagecount":1,"limit":1,"total":1,"list":[
            {"vod_id":"__fail__","vod_name":"加载失败:%s" % _clean(reason)[:60],
             "vod_pic":"","vod_remarks":"请稍后重试"}]}
    def _vod(self, vid, name, pic="", remarks=""):
        if pic and not pic.startswith("http"): pic = urllib.parse.urljoin(self.HOST + "/", pic)
        return {"vod_id":str(vid),"vod_name":_clean(name),"vod_pic":pic or "",
                "vod_remarks":_clean(remarks)}
    def homeContent(self, filter=False):
        self._begin()
        if self._cache.get("home"): return self._cache["home"]
        snap = None
        try: snap = json.loads(zlib.decompress(base64.b64decode(self.SNAPSHOT)).decode())
        except Exception: snap = None
        def refresh():
            try:
                self._deadline = time.time() + 12
                d = self._home_live()
                if d and d.get("list"): self._cache["home"] = d
            except Exception: pass
        if snap:
            threading.Thread(target=refresh, daemon=True).start(); return snap
        try:
            d = self._home_live()
            if d and d.get("list"): self._cache["home"] = d; return d
            return self._fail("首页无数据")
        except Exception as e: return self._fail(str(e) or type(e).__name__)
    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}

    CATS = [("1","电影"),("2","电视剧"),("3","综艺"),("4","动漫"),("20","短剧")]
    def _parse_list(self, page):
        items, seen = [], set()
        for m in re.finditer(r'href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"', page):
            vid, name = m.group(1), _clean(m.group(2))
            if vid in seen or not name or _bad(name): continue
            seg = page[m.start():m.start()+900]
            pic = re.search(r'(?:data-original|data-background|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', seg)
            rem = re.search(r'class="[^"]*(?:pic-text|remarks|info)[^"]*"[^>]*>(?:<span>)?([^<]{1,30})', seg)
            seen.add(vid)
            items.append(self._vod(vid, name, pic.group(1) if pic else "",
                                   rem.group(1) if rem else ""))
        return items
    def _home_live(self):
        items = self._parse_list(self._get(self.HOST + "/"))[:36]
        return {"class":[{"type_id":i,"type_name":"[影视]"+n} for i,n in self.CATS],
                "list":items}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._begin(); pg = int(pg or 1)
        try:
            url = "%s/vodshow/%s--------%s---.html" % (self.HOST, tid, pg if pg > 1 else "")
            items = self._parse_list(self._get(url))
            if not items: return self._fail("分类无数据")
            return {"page":pg,"pagecount":pg+1,"limit":len(items),
                    "total":len(items)*(pg+1),"list":items}
        except Exception as e: return self._fail(str(e))
    def detailContent(self, ids):
        self._begin(); vid = str((ids or [""])[0])
        try:
            page = self._get("%s/voddetail/%s.html" % (self.HOST, vid))
            name = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            pic = re.search(r'(?:data-original|src)="(https?://[^"]+\.jpg)"', page)
            lines = re.findall(r'href="#playlist\d*"[^>]*>([^<]+)</a>', page) or ["播放"]
            eps_by_sid = {}
            for sid, nid, ep in re.findall(
                    r'href="/vodplay/%s-(\d+)-(\d+)\.html"[^>]*>([^<]+)</a>' % vid, page):
                eps_by_sid.setdefault(sid, []).append(
                    "%s$%s/vodplay/%s-%s-%s.html" % (_clean(ep) or ("第"+nid+"集"),
                    self.HOST, vid, sid, nid))
            if not eps_by_sid: return self._fail("暂无播放地址")
            sids = sorted(eps_by_sid, key=int)
            play_from = "$$$".join(_clean(lines[i]) if i < len(lines) else "线路%d" % (i+1)
                                   for i in range(len(sids)))
            play_url = "$$$".join("#".join(eps_by_sid[s]) for s in sids)
            def field(label):
                m = re.search(label + r"[：:]\s*(?:<[^>]+>)*([^<]{1,120})", page)
                return _clean(m.group(1)) if m else ""
            return {"list":[{"vod_id":vid,
                "vod_name":_clean(re.sub(r"<span[^>]*score[^>]*>.*?</span>","",name.group(1),flags=re.S)) if name else "未知",
                "vod_pic":pic.group(1) if pic else "",
                "vod_year":field("年份"),"vod_area":field("地区"),
                "vod_actor":field("主演"),"vod_director":field("导演"),
                "vod_content":field("简介"),
                "vod_play_from":play_from,"vod_play_url":play_url}]}
        except Exception as e: return self._fail(str(e))
    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            url = "%s/vodsearch/-------------.html?wd=%s" % (
                self.HOST, urllib.parse.quote(str(key)))
            items = self._parse_list(self._get(url))
            if not items: return self._fail("未找到「%s」" % key)
            return {"page":1,"pagecount":1,"limit":len(items),"total":len(items),"list":items}
        except Exception as e: return self._fail(str(e))
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        try:
            if self.isVideoFormat(id):
                return {"parse":0,"playUrl":"","url":id,
                        "header":{"User-Agent":UA,"Referer":self.HOST+"/"}}
            page = self._get(str(id))
            m = re.search(r'player_aaaa\s*=\s*(\{.*?\})</script>', page, re.S)
            url = ""
            if m:
                try: url = json.loads(m.group(1)).get("url") or ""
                except Exception: pass
            if not url:
                m2 = re.search(r'(https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*)', page)
                url = m2.group(1) if m2 else ""
            if not url: raise RuntimeError("播放页无直链")
            return {"parse":0,"playUrl":"","url":url.replace("\\/","/"),
                    "header":{"User-Agent":UA,"Referer":self.HOST+"/"}}
        except Exception as e:
            return {"parse":1,"playUrl":"","url":str(id),
                    "header":{"User-Agent":UA,"Referer":self.HOST+"/"}}

