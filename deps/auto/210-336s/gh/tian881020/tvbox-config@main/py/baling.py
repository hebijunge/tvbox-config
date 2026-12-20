# -*- coding: utf-8 -*-
# [影视]八零 自写源(摸鱼儿仓公开站学习重写,未搬jar/品牌) 实测2026-12-20
import re, json, time, zlib, base64, html, threading, ssl, hashlib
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
BLOCK = ("未成年","偷拍","乱伦","萝莉","幼女","强奸","小姐姐")
HOME_SNAP_B64 = "eNrNl99OGkEUxl/FcN3K/mVdX6VpGgRsSZUaIO1F0wRsKyD/xGhBBGVVLK6ooFTWZQlJn2XPzOyVr9DZNt4wibedu80kk/mdb7/5zplXnwMfP0TfxKOB5YWArKniUuDFwt+lRHg95i+iQhFVDShnXXuG8g08uXh0SmTaJ/ald9Ih51vwvQfDzNO2jXjE3/Uund5ILQeDiUgqHU7HIy9X42uxxcha7NP6YiKWDiZTyUhQEiQ1KOiyQL+CuqKGQ7ImSZIiKXJUXpWjITmyIgt6RFjRVsTFjcTbp0OSsfVw8n3KPyjw5cXCfA0aU0O+5rU7UDDJaRb/HHgtC/a38H6JJ+jQPDQ223C47VoZuL6HnO3aW65lYqNPSn0w7+A8xxO9Mk/v5cp47xh2Kv+0p2XgkzoajLyuDdUaLYnkRnDD1R8Q52uA4RDahmtt46sCmZ7j5jdqepgOOYIWmPtKNg3cPYLuPc5bvIAqosAYBBcPIDdxH4q4Unx0mqhZR21uUkRUQ6LA2GHQwE6DF0RJ19jMcK0KlZNePDSaULvivbFr29y4QFBkNuWmdVS7IEbZ2zylNnCdDnRzMDokv8bccMuqynB7V3te3/E1bjnozuSGVVpisxhs2kaKqFWgZlB4UlV9jlTmh1TRdIZ09pXMxnB9SRPMtQp+u5ty4wJR0nTtucDlyQSsXc9a6KYM013U7vIEKjMZMKmgRoUqSsccjkJWZc16s+uLmjHJIM+TohKjqPPgOR1ilGC7R7sBMTLoqM4TMTMjeqdH1KaoZ+LrK44CK8Q0LHR74FoNjkJVVZgJyx9c6l3XKsOM5uoOP01VD7EPnMPx7zFUz1CWPoib3qTmT7CNYzjmKQok5oaRTBa1Z3Ru8Vq3ntmD6g/Yqf0/4td/AC1jk0c="
def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0"," ").strip()
def _bad(t):
    return any(k in str(t or "") for k in BLOCK)
class Spider(BaseSpider):
    HOSTS=[]; NAME=""; CATS=[]; CARD=""
    def __init__(self):
        try: super(Spider,self).__init__()
        except Exception: pass
        self.hosts=list(self.HOSTS); self.host=self.hosts[0] if self.hosts else ""
        self._cache={}; self._deadline=0; self._sess=None
        self.headers={"User-Agent":UA,"Accept":"text/html,application/json,*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    def getName(self): return self.NAME
    def init(self,extend=""):
        ext={}
        if isinstance(extend,dict): ext=extend
        elif extend and str(extend).strip().startswith("{"):
            try: ext=json.loads(str(extend))
            except Exception: ext={}
        elif extend and str(extend).strip().startswith("http"): ext={"host":str(extend).strip()}
        h=str(ext.get("host") or "").strip().rstrip("/")
        if h:
            if not h.startswith("http"): h="https://"+h
            self.hosts=[h]+[x for x in self.hosts if x!=h]; self.host=h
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
        hd["Referer"]=referer or (self.host+"/")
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
            r.encoding="utf-8"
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
            if data is not None or ("timed out" not in str(e) and "Timeout" not in type(e).__name__):
                raise
            return self._fetch_raw(url,data=data,headers=headers,referer=referer)
    def _path(self,path):
        # try each host mirror within deadline
        err=None
        for h in self.hosts:
            try:
                t=self._fetch(h+path,referer=h+"/")
                if len(t)<200: raise RuntimeError("页面过短")
                self.host=h; return t
            except Exception as e:
                err=e
                if self._deadline and time.time()>self._deadline-0.5: break
        raise RuntimeError("站点不可达:%s"%str(err)[:60])
    def _abs(self,u):
        u=str(u or "").strip().replace("\\/","/")
        if u.startswith("//"): return "https:"+u
        return urllib.parse.urljoin(self.host+"/",u) if u else ""
    def _fail(self,reason):
        return [{"vod_id":"__fail__","vod_name":"加载失败:%s"%str(reason)[:80],"vod_pic":"","vod_remarks":"请重试"}]
    def _cards(self,text):
        out=[]; seen=set()
        for m in re.finditer(r'<a\b[^>]*href=["\']('+self.CARD+r')["\'][^>]*>(.*?)</a>',text or "",re.S|re.I):
            href,inner=m.group(1),m.group(2)
            vm=re.search(r'(\d+)',href)
            if not vm: continue
            vid=vm.group(1)
            if vid in seen: continue
            title=""
            mt=re.search(r'title=["\']([^"\']+)',m.group(0))
            if mt: title=_clean(mt.group(1))
            if not title:
                mi=re.search(r'<img[^>]+alt=["\']([^"\']+)',inner,re.I)
                title=_clean(mi.group(1)) if mi else _clean(inner)
            title=re.sub(r"\s+"," ",title).strip(" -|")
            if not title or len(title)>70 or _bad(title): continue
            pic=""
            seg=text[m.start():m.end()+500]
            mp=re.search(r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)',seg,re.I)
            if mp: pic=self._abs(mp.group(1))
            seen.add(vid)
            out.append({"vod_id":vid,"vod_name":title[:80],"vod_pic":pic,"vod_remarks":""})
            if len(out)>=60: break
        return out
    def _snap(self):
        try: return json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode())
        except Exception: return []
    def _home_live(self):
        return self._cards(self._path("/"))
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
            if isinstance(url,dict):
                return {"parse":0,"playUrl":"","url":url["url"],"header":url.get("header") or {"User-Agent":UA,"Referer":self.host+"/"}}
            return {"parse":0,"playUrl":"","url":url,"header":{"User-Agent":UA,"Referer":self.host+"/"}}
        except Exception as e:
            return {"parse":0,"playUrl":"","url":"","header":{"User-Agent":UA},"msg":"加载失败:%s"%str(e)[:80]}
    def _title_pic(self,text,vid):
        name=""
        mt=re.search(r"<title[^>]*>([^<]+)</title>",text,re.I)
        if mt:
            mm=re.search(r"《([^》]+)》",mt.group(1))
            if mm: name=mm.group(1).strip()
        if not name:
            m=re.search(r"<h1[^>]*>(.*?)</h1>",text,re.S|re.I) or mt
            if m: name=re.split(r"[-_|《]",_clean(m.group(1)))[0].strip() or _clean(m.group(1))
        pic=""
        m=re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',text,re.I) or re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image',text,re.I)
        if m: pic=self._abs(m.group(1))
        return name or vid,pic

    HOSTS=['https://ogkk.nxog.eu.org', 'https://woog.nxog.eu.org', 'https://woog.430520.xyz']; NAME="八零"
    CATS=[("1","[影视]电影"),("2","[影视]剧集"),("3","[影视]动漫"),("4","[影视]综艺"),("5","[影视]短剧"),("21","[影视]综合")]
    CARD=r'/index\.php/vod/detail/id/\d+\.html'
    def _category(self,tid,pg):
        path="/index.php/vod/type/id/%s.html"%tid
        if pg>1: path="/index.php/vod/type/id/%s/page/%d.html"%(tid,pg)
        return self._cards(self._path(path))
    def _search(self,key,pg):
        return self._cards(self._path("/index.php/vod/search/wd/%s.html"%urllib.parse.quote(key)))
    def _detail(self,vid):
        text=self._path("/index.php/vod/detail/id/%s.html"%vid)
        name,pic=self._title_pic(text,vid)
        eps=self._quark_eps(text)
        if not eps: raise RuntimeError("详情无夸克分享(可能已失效)")
        return {"vod_id":vid,"vod_name":name,"vod_pic":pic,"vod_remarks":"夸克","vod_content":"",
                "vod_play_from":"夸克","vod_play_url":"#".join(eps)}
    def _player(self,flag,pid):
        return self._quark_player(pid)

    # ---- quark guest share (public share page API, no account) ----
    def _quark_eps(self,text):
        links=[]
        for u in re.findall(r'https?://pan\.quark\.cn/s/[0-9a-zA-Z]+(?:\?pwd=[0-9a-zA-Z]+)?',text.replace("\\/","/")):
            if u not in links: links.append(u)
        eps=[]
        for link in links[:3]:
            try: eps+=self._quark_list(link)
            except Exception: pass
            if eps: break
        return eps
    def _quark_list(self,link):
        m=re.search(r'pan\.quark\.cn/s/([0-9a-zA-Z]+)',link); pwd=m.group(1)
        pc=""
        if "pwd=" in link: pc=link.split("pwd=",1)[1].split("&")[0]
        hd={"Referer":"https://pan.quark.cn/","Content-Type":"application/json"}
        body=json.dumps({"pwd_id":pwd,"passcode":pc}).encode()
        t=self._fetch("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/token?__t=%d"%(time.time()*1000),
                      data=body,headers=hd,referer="https://pan.quark.cn/")
        st=(json.loads(t).get("data") or {}).get("stoken","")
        if not st: raise RuntimeError("夸克分享失效")
        out=[]
        self._quark_walk(pwd,st,"0","",0,out)
        return out
    def _quark_walk(self,pwd,st,pdir,ptok,depth,out):
        if depth>3 or len(out)>=80: return
        page=1
        while page<=3 and len(out)<80:
            q=urllib.parse.urlencode({"pr":"ucpro","fr":"pc","pwd_id":pwd,"stoken":st,"pdir_fid":pdir,
                "force":0,"_fetch_banner":0,"_fetch_share":0,"_fetch_total":1,
                "_sort":"file_type:asc,file_name:asc","share_fid_token":ptok,"_page":page,"_size":50})
            t=self._fetch("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/detail?"+q,
                          headers={"Referer":"https://pan.quark.cn/"},referer="https://pan.quark.cn/")
            d=json.loads(t); items=(d.get("data") or {}).get("list") or []
            if not items: break
            for it in items:
                if it.get("dir") or it.get("file_type")==0:
                    self._quark_walk(pwd,st,it.get("fid","0"),it.get("share_fid_token","") or "",depth+1,out)
                else:
                    fn=str(it.get("file_name") or "播放")
                    if it.get("category") in (1,2) or re.search(r'\.(mp4|mkv|avi|mov|ts|m3u8)$',fn,re.I):
                        if _bad(fn): continue
                        payload=base64.urlsafe_b64encode(json.dumps(
                            {"pwd":pwd,"fid":it.get("fid",""),"tok":it.get("share_fid_token","") or ""}).encode()).decode()
                        label=re.sub(r'[$#]','',fn)[:40]
                        out.append("%s$%s"%(label,payload))
            if len(items)<50: break
            page+=1
    def _quark_player(self,pid):
        d=json.loads(base64.urlsafe_b64decode(pid.encode()).decode())
        pwd,fid,tok=d["pwd"],d["fid"],d.get("tok","")
        hd={"Referer":"https://pan.quark.cn/","Content-Type":"application/json"}
        body=json.dumps({"pwd_id":pwd,"passcode":""}).encode()
        t=self._fetch("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/token?__t=%d"%(time.time()*1000),
                      data=body,headers=hd,referer="https://pan.quark.cn/")
        st=(json.loads(t).get("data") or {}).get("stoken","")
        if not st: raise RuntimeError("夸克分享失效")
        # fid_token is bound to the listing stoken: re-list to get a fresh one
        found=[]
        def _find(pdir,ptok,depth):
            if depth>3 or found: return
            q=urllib.parse.urlencode({"pr":"ucpro","fr":"pc","pwd_id":pwd,"stoken":st,"pdir_fid":pdir,
                "force":0,"_fetch_banner":0,"_fetch_share":0,"_fetch_total":1,
                "_sort":"file_type:asc,file_name:asc","share_fid_token":ptok,"_page":1,"_size":50})
            tt=self._fetch("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/detail?"+q,
                          headers={"Referer":"https://pan.quark.cn/"},referer="https://pan.quark.cn/")
            for it in (json.loads(tt).get("data") or {}).get("list") or []:
                if it.get("fid")==fid:
                    found.append(it.get("share_fid_token","") or ""); return
                if it.get("dir") or it.get("file_type")==0:
                    _find(it.get("fid","0"),it.get("share_fid_token","") or "",depth+1)
                    if found: return
        try:
            _find("0","",0)
            if found: tok=found[0]
        except Exception:
            pass
        # rich preview download url (guest, verified 2026-12-20)
        try:
            q=urllib.parse.urlencode({"fid":fid,"fid_token":tok,"fr":"h5","pr":"ucpro","pwd_id":pwd,"stoken":st})
            tt=self._fetch("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview?"+q,
                          headers={"Referer":"https://vt.quark.cn/","Origin":"https://vt.quark.cn","x-clouddrive-st":"null"},
                          referer="https://vt.quark.cn/")
            u=(json.loads(tt).get("data") or {}).get("download_url") or ""
            if u: return {"url":u,"header":{"User-Agent":UA,"Accept":"*/*","Accept-Encoding":"identity"}}
        except Exception:
            pass
        # video preview (guest)
        for base,fr,site in [("https://drive.quark.cn/1/clouddrive","h5","https://vt.quark.cn"),
                              ("https://drive.quark.cn/1/clouddrive","pc","https://pan.quark.cn")]:
            try:
                q=urllib.parse.urlencode({"fid":fid,"fid_token":tok,"fr":fr,"pr":"ucpro","pwd_id":pwd,
                    "stoken":st,"resolution":"low,normal,high,super,2k,4k","supports":"fmp4,m3u8"})
                t=self._fetch(base+"/share/sharepage/video/preview?"+q,
                              headers={"Referer":site+"/","Origin":site,"x-clouddrive-st":"null"},referer=site+"/")
                dd=json.loads(t)
                urls=[]
                def walk(x):
                    if isinstance(x,dict):
                        for v in x.values(): walk(v)
                    elif isinstance(x,list):
                        for v in x: walk(v)
                    elif isinstance(x,str) and x.startswith("http"): urls.append(x)
                walk(dd.get("data") or {})
                for u in urls:
                    if ".m3u8" not in u.lower():
                        return {"url":u,"header":{"User-Agent":UA,"Accept":"*/*","Accept-Encoding":"identity"}}
                if urls:
                    return {"url":urls[0],"header":{"User-Agent":UA,"Accept":"*/*","Accept-Encoding":"identity"}}
            except Exception:
                continue
        # rich preview download url
        q=urllib.parse.urlencode({"fid":fid,"fid_token":tok,"fr":"h5","pr":"ucpro","pwd_id":pwd,"stoken":st})
        t=self._fetch("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview?"+q,
                      headers={"Referer":"https://vt.quark.cn/","Origin":"https://vt.quark.cn","x-clouddrive-st":"null"},
                      referer="https://vt.quark.cn/")
        u=(json.loads(t).get("data") or {}).get("download_url") or ""
        if u: return {"url":u,"header":{"User-Agent":UA,"Accept":"*/*","Accept-Encoding":"identity"}}
        raise RuntimeError("夸克预览无地址(可能需登录)")

