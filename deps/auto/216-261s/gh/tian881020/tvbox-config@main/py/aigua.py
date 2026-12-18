# -*- coding: utf-8 -*-
# [影视]爱瓜 自写源(公开网页+play-url接口) 实测2026-12-18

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
    HOST='https://aigua8.com'; NAME='爱瓜'; CATS=[('2', '[影视]电视剧'), ('1', '[影视]电影'), ('3', '[影视]综艺'), ('4', '[动漫]动漫'), ('32', '[短剧]短剧')]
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

    CARD=r'/video/detail\?video_id=\d+'
    def _vid(self,href):
        return re.search(r'video_id=(\d+)',href).group(1)
    def _category(self,tid,pg):
        url=self.host+"/video/channel?channel_id="+tid
        if pg>1: url=self.host+"/video/list?channel_id=%s&page=%s"%(tid,pg)
        return self._cards(self._fetch(url))
    def _search(self,key,pg):
        # site search page pattern
        for u in ["/video/search?keyword="+urllib.parse.quote(key),
                  "/video/list?keyword="+urllib.parse.quote(key)]:
            try:
                lst=self._cards(self._fetch(self.host+u))
                if lst: return lst
            except Exception: pass
        raise RuntimeError("搜索无结果")
    def _detail(self,vid):
        text=self._fetch(self.host+"/video/detail?video_id="+vid)
        name=""
        m=re.search(r"<title[^>]*>([^<]+)</title>",text,re.I)
        if m: name=m.group(1).split("-")[0].strip()
        pic=""
        m=re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',text,re.I)
        if m: pic=_abs(self.host,m.group(1))
        eps=[]; seen=set()
        for m in re.finditer(r'data-chapter-id="(\d+)"[^>]*data-source-id="(\d+)"|data-source-id="(\d+)"[^>]*data-chapter-id="(\d+)"',text):
            ch=m.group(1) or m.group(4); sid=m.group(2) or m.group(3)
            if ch in seen: continue
            seen.add(ch); eps.append("第%s集$%s|%s|%s"%(len(eps)+1,vid,ch,sid))
        if not eps:
            m=re.search(r"arrIndex\['chapterId'\]\s*=\s*'(\d+)'",text)
            s=re.search(r"arrIndex\['sourceId'\]\s*=\s*'(\d+)'",text)
            if m: eps=["播放$%s|%s|%s"%(vid,m.group(1),s.group(1) if s else "1")]
        if not eps: raise RuntimeError("详情无选集")
        return {"vod_id":vid,"vod_name":name or vid,"vod_pic":pic,"vod_remarks":"",
                "vod_content":"","vod_play_from":"线路1","vod_play_url":"#".join(eps)}
    def _player(self,flag,pid):
        vid,ch,sid=(pid.split("|")+["","1"])[:3]
        q=urllib.parse.urlencode({"citycode":"","page":"detail","chapterId":ch,"videoId":vid,"sourceId":sid})
        text=self._fetch(self.host+"/video/play-url?"+q,referer=self.host+"/video/detail?video_id="+vid)
        d=json.loads(text); info=(d.get("data") or {}).get("urlinfo") or {}
        if str(info.get("vip"))=="1": raise RuntimeError("会员内容不破解")
        return info.get("resource_url") or ""

