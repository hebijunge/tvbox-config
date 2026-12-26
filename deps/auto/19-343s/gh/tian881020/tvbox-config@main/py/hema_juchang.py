# -*- coding: utf-8 -*-
# [短剧]河马剧场 自写源(公开SSR页面数据,仅免费集) 实测2026-12-18

import re, json, time, zlib, base64, html, threading, ssl
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        try:
            from base.spider import BaseSpider
        except Exception:
            class BaseSpider(object):
                pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BLOCK = ("未成年","偷拍","乱伦","萝莉","幼女","强奸")
HOME_SNAP_B64 = "eNqtWFtPVFcU/iuGhz4ZZ98vJk3/RV+apiFKlFqEAq2mTZMZEGa4jIKtcpeLDKIgDorOMDLwZ84+l6f+ha6jgbN12xezEjj5YMJZfFlrf+v79g9/9vw+eP2n/us9Vy/1CEoIgW/JZM/lSx8+uN070Jd/lFXns+f7yf0ptzF2/tlQ/7X8o/Mfh/sGeodvjXz41V+XL33hxZRY+vmL47H9uDYfv70ftR9/7Yup1FZ8/uLk/Zqb76blSlJ799mLb46ODo1cLZVG+gZ7f+m/8sevt3pvj9z87cq1wYHStaGh3uHR233DJXGXlgS9S+BBPj7PS/n4ys9DN74b/ZZqoYzmgnEi9Df9A703+r7v77vDSqR0p8QIKd0sMaW/wMgdzMar+//LSwadSKrjrtmNjtdc60lc33L1s3hsB5WglD4uCGpuKWVGM45HUPJw1MaeuuOjbPGNm5iKXz51jS4mOyjoY699MJ6MS2IsYvts2L7l+/AVr9bSqdfpXNe93I4X13HnU/rYI2ilBXaGILaP0ODcuWonnprBZARFfOwNpOKMUCO1QGPE4TtoWe0wvvfAVWeiziYir7yUjwtelICSCMYkw+MFrw2k99GEOzxMpo/To3V3/Cb5Zx3GEpMg1PSxR5BTrqi0FG0UibRWB6O4suUONmAFuJ1aPH4ctevp2xYewQ81fXxBkCkijCLMcIJGUFERiEn6uJqtrrrTTXcABCeyR2eI7PKCPr5gx6Umhgk4fgqRHQnmM2rX3PZesnwvW2pli4eo1IjwcdE4TSVscGWNwJtMIW1w9DbH0+lDcFRRezp91YLGJSe7mJMJNX1cEBRUKWEExdMWwilVgWautLPyltsZc7W19FkFkVpezcf+WDLCYMURvN4Ry1U4ljNRu5zsLWWVKi61vJqPL6iBJReWC+ieROyaCfQkd5X1Sv5sVtzBu+h459+T2Wy1Go9Pu4ldt9JF7aORPr4gS7mkEty0UXhk4Q/DgDA3kcxNIzLKi/i4aJ/KjaVkBFEwGRU8cM6r7azyd3a65JqovKCUjz1elmnCmeQW78RBjArUcqEBVjleeOdqk2DGQDOj7gbmuYOaPj4nqCy31iilLKakEEECgrV5WHNu7LXbrbrGm6TxBJMdFPRxIZhMa0kEZYoito8GquK2n8VblfSoAZLimvNJrYXaOyp9XMiIhfAKtpMqg8YOnibQzO5GvPgq6nSyhaNkfD2p7CGyywv6uDh6EBkMh2WuEY8eFaGF3n4OYuK6D+O1BmbXoJSPixPHlJGgMYIJzJkMMl16thS1XyTLVfdyDnKBa3QhIOCOJfWx1ziirWJS40WDfBRY0Lj6dHKyGJ0dwEb4iN3cCmp6NczHXrjLgx2lllPEcMeCZeeaD8BCu4ezoCe4kpJX83FhnvPgo3Jvhhh8iP7SOojanbT6wrUO0/JsfPQeM/tAQR/7/plCMhDgvRCzjwomE/J4vLART5Wj0zXUyKOYj73Iw4jWxnCGF3mYNOFNNpB6UkGXyryUjwslARmBf93C6cOTSk2DfmXlyXSmDosAUx6hjo+9IYTsbaxWXOORMjwI4NnSZO5GtvdgccP6BtMVnaJaSqjp42LBGZ7fOWiLueBMeDUUv55K1jbjygwQROVVXArl2OeloXOEGsTG6fDmJGo/Bv8PZw14ucl6dHLiGqiLWxc3JzkuCEqrLZVgT1D9ZHC9kD49ApMMufvjcLoHtWTnfT6r1U76thl1JnHtpfKxby8pNVZKLRG7ycMMvr8ftcvx/ibEOkhAyLMKBX3stTK/n2VMc0zlNCRUzvG0lSe7pNJ0z+bd7iIqO/MJLtjBZoBFrsXXpfIf/wN93d27"

def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0"," ").strip()
def _abs(host,u):
    u=str(u or "").strip()
    if u.startswith("//"): return "https:"+u
    return urllib.parse.urljoin(host+"/", u) if u else ""
def _bad(t):
    return any(k in str(t or "") for k in BLOCK)

class Spider(BaseSpider):
    HOST='https://www.kuaikaw.cn'; NAME='河马剧场'; CATS=[('417-464', '[短剧]逆袭'), ('585', '[短剧]豪门恩怨'), ('713', '[短剧]闪婚'), ('1145', '[短剧]现代言情'), ('1147', '[短剧]总裁'), ('462', '[短剧]甜宠'), ('719', '[短剧]马甲'), ('438', '[短剧]神医')]
    CARD=''; DETAIL=''; PLAY=''; CATURL=''; SEARCH=''
    def __init__(self):
        try: super(Spider,self).__init__()
        except Exception: pass
        self.host=self.HOST; self._cache={}; self._deadline=0; self._sess=None
        self.headers={"User-Agent":UA,"Referer":self.HOST+"/","Accept":"text/html,*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    def getName(self): return self.NAME
    def init(self,extend=""):
        ext={}
        if isinstance(extend,dict): ext=extend
        elif extend and str(extend).strip().startswith("{"):
            try: ext=json.loads(str(extend))
            except Exception: ext={}
        elif extend and str(extend).strip().startswith("http"): ext={"host":str(extend).strip()}
        h=str(ext.get("host") or self.HOST).strip()
        if not h.startswith("http"): h="https://"+h
        self.host=h.rstrip("/"); self.headers["Referer"]=self.host+"/"
        return True
    def destroy(self): self._cache={}; return True
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a)(\?|#|$)",str(url or ""),re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def action(self,action): return ""
    def localProxy(self,param): return [400,"text/plain","no proxy",{}]
    def _begin(self): self._deadline=time.time()+12
    def _fetch_raw(self,url,data=None,headers=None,referer=None):
        left=self._deadline-time.time() if self._deadline else 5
        if left<=0.3: raise TimeoutError("总超时12s")
        to=min(5.0,left); hd=dict(self.headers)
        if referer: hd["Referer"]=referer
        if headers: hd.update(headers)
        if requests is not None:
            if self._sess is None:
                self._sess=requests.Session()
                try:
                    import urllib3; urllib3.disable_warnings()
                except Exception: pass
            if data is not None:
                r=self._sess.post(url,data=data,headers=hd,timeout=to,verify=False)
            else:
                r=self._sess.get(url,headers=hd,timeout=to,verify=False)
            r.encoding=r.apparent_encoding or "utf-8"
            if r.status_code>=400: raise RuntimeError("HTTP %s"%r.status_code)
            return r.text
        body=urllib.parse.urlencode(data).encode() if isinstance(data,dict) else data
        req=urllib.request.Request(url,data=body,headers=hd)
        ctx=ssl._create_unverified_context()
        with urllib.request.urlopen(req,timeout=to,context=ctx) as resp:
            return resp.read().decode("utf-8","ignore")
    def _fetch(self,url,data=None,headers=None,referer=None):
        try:
            return self._fetch_raw(url,data=data,headers=headers,referer=referer)
        except Exception as e:
            if data is not None or "timed out" not in str(e) and "Timeout" not in type(e).__name__:
                raise
            return self._fetch_raw(url,data=data,headers=headers,referer=referer)
    def _fail(self,reason):
        return [{"vod_id":"__fail__","vod_name":"加载失败:%s"%str(reason)[:80],"vod_pic":"","vod_remarks":"请重试"}]
    def _cards(self,text):
        out=[]; seen=set()
        for m in re.finditer(r'<a\b[^>]*href=["\']('+self.CARD+r')["\'][^>]*>(.*?)</a>',text or "",re.S|re.I):
            href,inner=m.group(1),m.group(2)
            vid=self._vid(href)
            if not vid or vid in seen: continue
            tag=m.group(0)
            title=""
            mt=re.search(r'title=["\']([^"\']+)["\']',tag)
            if mt: title=_clean(mt.group(1))
            if not title:
                mi=re.search(r'<img[^>]+alt=["\']([^"\']+)["\']',inner,re.I)
                title=_clean(mi.group(1)) if mi else _clean(inner)
            title=re.sub(r"\s+"," ",title).strip(" -|")
            if not title or _bad(title): continue
            pic=""
            mp=re.search(r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)["\']',inner,re.I)
            if mp: pic=_abs(self.host,mp.group(1))
            seen.add(vid)
            out.append({"vod_id":vid,"vod_name":title[:80],"vod_pic":pic,"vod_remarks":""})
            if len(out)>=60: break
        return out
    def _vid(self,href):
        return re.search(r'(\d+)',href).group(1)
    def _home_live(self):
        return self._cards(self._fetch(self.host+"/"))
    def _snap(self):
        try:
            return json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode())
        except Exception:
            return []
    def homeContent(self,filter=False):
        lst=self._cache.get("home") or self._snap()
        def refresh():
            try:
                self._begin(); v=self._home_live()
                if v: self._cache["home"]=v
            except Exception: pass
        threading.Thread(target=refresh,daemon=True).start()
        if not lst:
            self._begin()
            try: lst=self._home_live(); self._cache["home"]=lst
            except Exception as e: lst=self._fail(e)
        return {"class":[{"type_id":t,"type_name":n} for t,n in self.CATS],"list":lst}
    def homeVideoContent(self):
        lst=self._cache.get("home") or self._snap()
        if lst: return {"list":lst}
        self._begin()
        try:
            lst=self._home_live(); self._cache["home"]=lst; return {"list":lst}
        except Exception as e: return {"list":self._fail(e)}
    def categoryContent(self,tid,pg,filter=False,extend=None):
        self._begin(); pg=int(pg or 1)
        try:
            lst=self._category(str(tid),pg)
            if not lst: raise RuntimeError("分类无数据")
            return {"list":lst,"page":pg,"pagecount":pg+1,"limit":len(lst),"total":9999}
        except Exception as e:
            return {"list":self._fail(e),"page":pg,"pagecount":1,"limit":1,"total":1}
    def searchContent(self,key,quick=False,pg="1"):
        self._begin()
        try:
            lst=self._search(str(key),int(pg or 1))
            if not lst: raise RuntimeError("搜索无结果")
            return {"list":lst,"page":int(pg or 1)}
        except Exception as e:
            return {"list":self._fail(e),"page":1}
    def detailContent(self,ids):
        self._begin()
        vid=str(ids[0] if isinstance(ids,(list,tuple)) else ids)
        try:
            return {"list":[self._detail(vid)]}
        except Exception as e:
            return {"list":[{"vod_id":vid,"vod_name":"加载失败:%s"%str(e)[:80],"vod_pic":"","vod_play_from":"线路1","vod_play_url":"失败$__fail__"}]}
    def playerContent(self,flag,id,vipFlags=None):
        self._begin()
        try:
            url=self._player(str(flag or ""),str(id))
            if not url: raise RuntimeError("未解析到播放地址")
            return {"parse":0,"playUrl":"","url":url,"header":{"User-Agent":UA,"Referer":self.host+"/"}}
        except Exception as e:
            return {"parse":0,"playUrl":"","url":"","header":{"User-Agent":UA},"msg":"加载失败:%s"%str(e)[:80]}
    # ---- generic MacCMS-like ----
    def _category(self,tid,pg):
        url=self.host+self.CATURL.format(tid=tid,pg=pg)
        return self._cards(self._fetch(url))
    def _search(self,key,pg):
        url=self.host+self.SEARCH.format(key=urllib.parse.quote(key),pg=pg)
        return self._cards(self._fetch(url))
    def _detail(self,vid):
        text=self._fetch(self.host+self.DETAIL.format(id=vid))
        name=""
        m=re.search(r"<h1[^>]*>(.*?)</h1>",text,re.S|re.I) or re.search(r"<title[^>]*>([^<]+)</title>",text,re.I)
        if m: name=re.split(r"[-_|《]",_clean(m.group(1)))[0].strip() or _clean(m.group(1))
        pic=""
        m=re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',text,re.I) or re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image',text,re.I)
        if m: pic=_abs(self.host,m.group(1))
        lines={}
        for m in re.finditer(r'<a\b[^>]*href=["\']('+self.PLAY+r')["\'][^>]*>(.*?)</a>',text,re.S|re.I):
            href,label=m.group(1),_clean(m.group(2)) or "播放"
            sid=self._sid(href)
            ep="%s$%s"%(label.replace("$","").replace("#","")[:30],href)
            lines.setdefault(sid,[])
            if ep not in lines[sid]: lines[sid].append(ep)
        if not lines: raise RuntimeError("详情无选集")
        keys=sorted(lines.keys())
        return {"vod_id":vid,"vod_name":name or vid,"vod_pic":pic,"vod_remarks":"",
                "vod_content":"","vod_play_from":"$$$".join("线路%s"%k for k in keys),
                "vod_play_url":"$$$".join("#".join(lines[k]) for k in keys)}
    def _sid(self,href):
        m=re.search(r"-(\d+)-\d+(?:\.html|/)?$",href)
        return m.group(1) if m else "1"
    def _player(self,flag,pid):
        if re.search(r"\.(m3u8|mp4|mp3|m4a)(\?|$)",pid,re.I): return pid
        text=self._fetch(_abs(self.host,pid))
        m=re.search(r"player_(?:aaaa|data)\s*=\s*(\{.*?\})\s*</script>",text,re.S)
        if not m: m=re.search(r"player_(?:aaaa|data)\s*=\s*(\{.*?\});",text,re.S)
        if not m:
            m2=re.search(r'https?://[^"\'\\ ]+\.(?:m3u8|mp4)(?:\?[^"\'\\ ]*)?',text)
            return m2.group(0) if m2 else ""
        d=json.loads(m.group(1)); url=str(d.get("url") or ""); enc=int(d.get("encrypt") or 0)
        if enc==1: url=urllib.parse.unquote(url)
        elif enc==2: url=urllib.parse.unquote(base64.b64decode(url).decode("utf-8","ignore"))
        return url

    CARD=r'/drama/\d+'
    def _vid(self,href):
        return re.search(r'(\d+)',href).group(1)
    def _next(self,text):
        m=re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>',text,re.S)
        if not m: raise RuntimeError("页面无数据")
        return (json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}
    def _books(self,props):
        out=[]; seen=set()
        def walk(o):
            if isinstance(o,dict):
                bid=o.get("bookId"); bname=o.get("bookName")
                if bid and bname and str(bid) not in seen and not _bad(bname):
                    seen.add(str(bid))
                    out.append({"vod_id":str(bid),"vod_name":str(bname)[:80],
                                "vod_pic":o.get("coverWap") or o.get("cover") or "",
                                "vod_remarks":str(o.get("statusDesc") or "")})
                for v in o.values(): walk(v)
            elif isinstance(o,list):
                for v in o: walk(v)
        walk(props); return out[:60]
    def _home_live(self):
        return self._books(self._next(self._fetch(self.host+"/"))) or self._cards(self._fetch(self.host+"/"))
    def _category(self,tid,pg):
        url=self.host+"/browse/"+tid+("/"+str(pg) if pg>1 else "")
        text=self._fetch(url)
        try: return self._books(self._next(text)) or self._cards(text)
        except Exception: return self._cards(text)
    def _search(self,key,pg):
        text=self._fetch(self.host+"/search?searchValue="+urllib.parse.quote(key))
        try: return self._books(self._next(text)) or self._cards(text)
        except Exception: return self._cards(text)
    def _detail(self,vid):
        props=self._next(self._fetch(self.host+"/drama/"+vid))
        info=props.get("bookInfoVo") or {}; eps=[]
        for ch in props.get("chapterList") or []:
            if str(ch.get("isCharge")) not in ("0","", "None"): continue
            v=(ch.get("chapterVideoVo") or {})
            url=v.get("mp4") or v.get("m3u8") or ""
            if url: eps.append("%s$%s"%((ch.get("chapterName") or "播放").replace("$","").replace("#",""),url))
        if not eps: raise RuntimeError("无免费集")
        return {"vod_id":vid,"vod_name":info.get("bookName") or vid,
                "vod_pic":info.get("coverWap") or "","vod_remarks":str(info.get("statusDesc") or ""),
                "vod_content":info.get("introduction") or "",
                "vod_play_from":"免费线路","vod_play_url":"#".join(eps)}
    def _player(self,flag,pid):
        return pid if re.search(r"\.(mp4|m3u8)(\?|$)",pid,re.I) else ""

