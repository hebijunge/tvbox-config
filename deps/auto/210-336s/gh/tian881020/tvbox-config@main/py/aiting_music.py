# -*- coding: utf-8 -*-
# [音乐]爱听音乐 自写源(公开网页+play接口) 实测2026-12-18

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
    HOST='https://www.22a5.com'; NAME='爱听音乐'; CATS=[('new', '[音乐]新歌榜'), ('top', '[音乐]热歌榜')]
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

    CARD=r'/mp3/[a-z]+\.html'
    def _vid(self,href):
        return re.search(r'/mp3/([a-z]+)\.html',href).group(1)
    def _fetch(self,url,data=None,headers=None,referer=None):
        text=Spider._fetch_raw(self,url,data=data,headers=headers,referer=referer)
        if "安全验证" in text and "csrf_token" in text:
            tok=re.search(r'name="csrf_token" value="([^"]+)"',text)
            if tok:
                Spider._fetch_raw(self,url,data={"csrf_token":tok.group(1),"human_check":"on"})
                text=Spider._fetch_raw(self,url,data=data,headers=headers,referer=referer)
        return text
    def _category(self,tid,pg):
        url=self.host+"/list/%s.html"%tid
        if pg>1: url=self.host+"/list/%s_%s.html"%(tid,pg)
        return self._cards(self._fetch(url))
    def _search(self,key,pg):
        return self._cards(self._fetch(self.host+"/so/"+urllib.parse.quote(key)+".html"))
    def _detail(self,vid):
        text=self._fetch(self.host+"/mp3/%s.html"%vid)
        name=""
        m=re.search(r"<title[^>]*>([^<]+)</title>",text,re.I)
        if m: name=m.group(1).split("[")[0].strip()
        return {"vod_id":vid,"vod_name":name or vid,"vod_pic":"","vod_remarks":"",
                "vod_content":"","vod_play_from":"音乐","vod_play_url":"播放$"+vid}
    def _player(self,flag,pid):
        text=self._fetch(self.host+"/js/play.php",data={"id":pid,"type":"music"},
                         headers={"X-Requested-With":"XMLHttpRequest"},
                         referer=self.host+"/mp3/%s.html"%pid)
        d=json.loads(text); return d.get("url") or ""

