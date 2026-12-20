# -*- coding: utf-8 -*-
# [影视] 毒舌影视 自写源(公开网页结构) 实测2026-12-18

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
    HOST='https://m.xnhrsb.com'; NAME='毒舌影视'; CATS=[('1', '[影视]电影'), ('2', '[影视]电视剧'), ('3', '[影视]综艺'), ('4', '[动漫]动漫'), ('5', '[短剧]短剧'), ('6', '[影视]动作片'), ('7', '[影视]喜剧片'), ('8', '[影视]爱情片'), ('9', '[影视]科幻片'), ('10', '[影视]恐怖片'), ('11', '[影视]剧情片'), ('14', '[影视]悬疑片'), ('15', '[影视]犯罪片')]
    CARD='/dsshiyidt/\\d+\\.html'; DETAIL='/dsshiyidt/{id}.html'; PLAY='/dsshiyipy/\\d+-\\d+-\\d+\\.html'; CATURL='/dsshiyisw/{tid}--------{pg}---.html'; SEARCH='/dsshiyisc/{key}-------------.html'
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
