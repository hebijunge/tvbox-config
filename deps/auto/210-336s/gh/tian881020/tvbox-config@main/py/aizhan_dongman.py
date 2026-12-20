# -*- coding: utf-8 -*-
# [动漫] 爱站动漫 自写源(公开网页结构) 实测2026-12-18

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
HOME_SNAP_B64 = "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"

def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0"," ").strip()
def _abs(host,u):
    u=str(u or "").strip()
    if u.startswith("//"): return "https:"+u
    return urllib.parse.urljoin(host+"/", u) if u else ""
def _bad(t):
    return any(k in str(t or "") for k in BLOCK)

class Spider(BaseSpider):
    HOST='https://bg.girigirilove.com'; NAME='爱站动漫'; CATS=[('2', '[动漫]番剧'), ('1', '[动漫]动漫电影')]
    CARD='/GV\\d+/'; DETAIL='/GV{id}/'; PLAY='/playGV\\d+-\\d+-\\d+/'; CATURL='/show/{tid}--------{pg}---/'; SEARCH='/search/{key}-------------/'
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
        return re.search(r'GV(\d+)',href).group(1)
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
