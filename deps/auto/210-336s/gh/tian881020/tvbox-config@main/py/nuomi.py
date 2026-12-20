# -*- coding: utf-8 -*-
# [影视]糯米 自写源(摸鱼儿仓公开站学习重写,未搬jar/品牌) 实测2026-12-20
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
HOME_SNAP_B64 = "eNqt19lPG0ccB/B/JeI5wXPvTN6MOYwxGBOOhKqK1rvrA+P7IFBVCk3SkBAg0BSSQA41JEqVA9JWSYDS/C+Vx8dT/4XOOuGhrCKttX2wbO08+KPfzO833/3mu65qzrycMrvOn+mCGAmudZ09036W1TOW/bT+ZlcuHTUeXm/ce1L/4+hkOZ8y7NVkuZwvnff5ZvWKmcqdM8xsd9nKGla2nKmUUka3kcv4Uhk9YfkQ0DCmvr7BaTiYmBvQcADPzkbKl6EmGAZAfUFAumfyVuLkL4pWRi+mS/bfdH1/9sx/qRgCfJpaO1yXS49qR7tekZPGJX2s2oMuLEyXpkp51kZyRAXGgAGFdGWECBGHUe4+lJs7tY9X5dv3tcPDv68ue8XG0pHRojE+MkeuJKvpCb+NJRxTRARTFc1n3WKRcGBXFmsfbzaWf2jefidvPK//8qL+6LlXbzZS6J8i4UhoXA9NDAWSn72IAcgRh90z8VTcJVhAx2Hdeiqf7avDKrcfy59WvFJDC6HCQDkTGCdkMqmxrE2lUMMahYRRl+dAMCroaWhz/0Nr+6VXXxKFRvKj6WGeCRUiIwVk+zC3zypFgrktpWBEY46tf7XYurne2tjyatR6QGWBzpcT8X4YHQmUbCOCysepxoX7GgLuIO6vySerzVt79c0Dr8qhQnKqKvSRoezcYKXSt9BWUi4YI5hBt0pKIDitbB2ty9+2G9vrjeV3XpXDViR8xfBf0sSEGU+H2sMTQAYJ5IC6Po8UIuKo5Y+vVS0bd1blzfdelZXesBkZoGQsXyll54ldSy4AQgwRJJBbJVbH2DHgDx61tr7WNW3DOU0VQnSrpeyM0V3I276sT5+NVTLqtw9wnWuYqwIYGtWFZVoxYZpxQ9N0g1pYd4tDFEPnsLzWevHAA46o64VCbFHKcCwWjyFu6tAghgl1ZsUM4L5XiPMU/ronbxzJt0ty6YHX/dXnOe0hJdQ3gBP91Vyu3Stq7gimYei2o9UNjpizpT9da+7d8grMBQfDxfGMRslcNn/xwpAN1NQQFhrnmHUCdI7Fg0/yw+PWs1WVNbwycSnK5nv0mRkrQENVf+4zk3OOBMG4AyZ2tHN9c7+5eLu+6TlchEPUyhgm9l8oFirRqNk2EqgaAHAMOzA6g2Xz2k79+lr9/hu5suo5U+izlWgwkae94Wh+amaszdQY1oAgEHXAJI5Sth7ebTzeqB0s1w6XEUDMK3U2gHC4Gi/F0v7R6EQw/XnXgVrVKCau448KwM4p3lh8JXcOm5+O/4cpnpzOBYaHixcLwTQIwGSq7QQQcM3OGO6dajI4c+Xabu3gruoitfXy+Gev1NG8Pxid760GU7w30v8lpglVU1VSwjqI68IxN+XegQrqcuNOfclzv1vVojk9BMTcWA5Hx0rjJ2mSqQ/gnfS7cywp487L+l+/f/16dB965zPBvl6YmKD65FhQfGl5DNTbBMTUNVMFUMfLT+P169rhPXl3Ra6tK7JX6UAMLLDQZLgfFYO4N220X9OgulYYUZGokyPKnVHj+Kl8fvzPn/bG1+/vNd+8kHtPvIL9aT4NrGpofGpwpJIyRRuspj3DmGjkq6X99l/xpzrL"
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

    HOSTS=["https://vip.wwgz.cn:5200"]; NAME="糯米"
    CATS=[("1","[影视]电影"),("2","[影视]连续剧"),("3","[影视]综艺"),("4","[影视]动漫"),("26","[影视]短剧"),("31","[音乐]音乐")]
    CARD=r'/vod-detail-id-\d+\.html'
    def _category(self,tid,pg):
        return self._cards(self._path("/vod-type-id-%s-pg-%d.html"%(tid,pg)))
    def _search(self,key,pg):
        # site search template is broken; scan home+category first pages
        out=[]; seen=set()
        for path in ["/"]+["/vod-type-id-%s-pg-1.html"%t for t,_ in self.CATS]:
            try: lst=self._cards(self._path(path))
            except Exception: continue
            for v in lst:
                if key in v["vod_name"] and v["vod_id"] not in seen:
                    seen.add(v["vod_id"]); out.append(v)
            if out: break
        return out
    def _detail(self,vid):
        text=self._path("/vod-detail-id-%s.html"%vid)
        name,pic=self._title_pic(text,vid)
        lines={}
        for m in re.finditer(r'<a\b[^>]*href=["\'](/vod-play-id-%s-src-(\d+)-num-(\d+)\.html)["\'][^>]*>(.*?)</a>'%vid,text,re.S|re.I):
            href,sid,num,label=m.group(1),m.group(2),int(m.group(3)),_clean(m.group(4)) or ("第%d集"%int(m.group(3)))
            lines.setdefault(sid,{})[num]="%s$%s"%(label.replace("$","").replace("#","")[:30],href)
        if not lines: raise RuntimeError("详情无选集")
        keys=sorted(lines.keys(),key=lambda x:int(x))
        play_from="$$$".join("线路%s"%k for k in keys)
        play_url="$$$".join("#".join(lines[k][n] for n in sorted(lines[k])) for k in keys)
        return {"vod_id":vid,"vod_name":name,"vod_pic":pic,"vod_remarks":"","vod_content":"",
                "vod_play_from":play_from,"vod_play_url":play_url}
    def _player(self,flag,pid):
        if re.search(r'\.(m3u8|mp4)(\?|$)',pid,re.I): return pid
        text=self._path(pid if pid.startswith("/") else "/"+pid)
        nm=re.search(r'-num-(\d+)\.html',pid); num=int(nm.group(1)) if nm else 1
        pairs=re.findall(r'([^$#\'"]{1,20})\$((?:https?:)?//[^$#\'"]+?\.m3u8[^$#\'"]*)',text)
        for label,u in pairs:
            dm=re.search(r'(\d+)',label)
            if dm and int(dm.group(1))==num:
                return u if u.startswith("http") else "https:"+u
        urls=re.findall(r'https?://[^"\' ]+?\.m3u8[^"\' ]*',text)
        urls=[u.split("#")[0].split("$")[-1] for u in urls]
        if urls: return urls[min(num-1,len(urls)-1)]
        raise RuntimeError("播放页无m3u8")

