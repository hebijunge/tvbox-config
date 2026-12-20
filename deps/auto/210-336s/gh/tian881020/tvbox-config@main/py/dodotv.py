# -*- coding: utf-8 -*-
"""渡渡鸟：韩站网页自写解析，播放器页 parse=1/直链 m3u8。"""

import json, re, ssl, urllib.request, urllib.parse, html as _html
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
_CTX=ssl._create_unverified_context()
try: _CTX.set_alpn_protocols(["http/1.1"])
except Exception: pass
def _get(url,timeout=5,ref="",cookie=""):
    h={"User-Agent":UA,"Accept":"*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    if ref: h["Referer"]=ref
    if cookie: h["Cookie"]=cookie
    last=None; best=b""; final=url
    for _try in range(3):
        try:
            req=urllib.request.Request(url,headers=h)
            with urllib.request.urlopen(req,timeout=timeout,context=_CTX) as r:
                final=r.geturl()
                try: data=r.read()
                except Exception as e: data=getattr(e,"partial",b"") or b""
                if len(data)>len(best): best=data
                if data and len(data)>=len(best): return data.decode("utf-8","ignore"), final
        except Exception as e:
            last=e; part=getattr(e,"partial",None) or b""
            if len(part)>len(best): best=part
    if best: return best.decode("utf-8","ignore"), final
    raise last or Exception('empty response')
def _json(url,timeout=5,ref="",cookie=""):
    last=None
    for _i in range(3):
        t,_=_get(url,timeout,ref,cookie)
        try: return json.loads(t)
        except Exception as e: last=e
    raise last
def _clean(s): return _html.unescape(re.sub(r"<[^>]+>","",str(s or ""))).strip()
def _err(reason):
    return {"vod_id":"__err__","vod_name":"\u26a0 \u52a0\u8f7d\u5931\u8d25\uff1a"+str(reason)[:80],"vod_pic":"","vod_remarks":"\u8bf7\u7a0d\u540e\u91cd\u8bd5/\u6362\u7f51\u7edc"}
def _page(lst,pg=1,pc=1):
    return {"page":int(pg),"pagecount":int(pc),"limit":len(lst),"total":len(lst),"list":lst}
class _Base:
    NAME=""; CLASSES=[]; SNAPSHOT=[]
    def getName(self): return self.NAME
    def init(self,extend=""): pass
    def getDependence(self): return []
    def homeContent(self,filter=None):
        return {"class":[{"type_id":str(a),"type_name":b} for a,b in self.CLASSES],"filters":{}}
    def homeVideoContent(self): return {"list":list(self.SNAPSHOT)}
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)",str(url or ""),re.I))
    def localProxy(self,param=None): return [404,"text/plain",b"no proxy",{}]
    def action(self,a=""): return ""
    def destroy(self): pass
    def _ids(self,ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")

HOST='https://dodotv26.com'; MODE='dodo'
class Spider(_Base):
    NAME="[影视]渡渡鸟"
    CLASSES=[('1', '电影'), ('2', '电视剧'), ('3', '综艺'), ('4', '时事'), ('5', '动漫')]
    SNAPSHOT=[{"vod_id": "d83b954e8d79226e90a592767246dd362c1479c46c6ecfba16025b59ee28c372", "vod_name": "더 초즌: 세 명의 동방박사 (2026)", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-20/1797716667740888806.jpg", "vod_remarks": ""}, {"vod_id": "e3701c4b99342ca617486cd8f0a26a63e8c362822a0649572341efc5de51f605", "vod_name": "레이 건 (2026)", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-20/1797716725206588807.jpg", "vod_remarks": ""}, {"vod_id": "5e7004ff93b5f7460b183198ab8c68cdcc2710263fb1b3e19bf25e0b936d7c1e", "vod_name": "폭망 버스데이 투 유 (2026)", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-20/1797715954305688805.jpg", "vod_remarks": ""}, {"vod_id": "9dc2b49613db388146c525acd24b657db558e20102c2aa96e6e4b7c2728b845c", "vod_name": "천문: 하늘에 묻는다", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797242573322487192.jpg", "vod_remarks": ""}, {"vod_id": "855cb19054039326002ee1c292bea5d9aace26c2085063f4fa31a7f9386ed6b3", "vod_name": "항거: 유관순 이야기", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797242417272487191.webp", "vod_remarks": ""}, {"vod_id": "8947b8cfc53054da9b1ec8e4fa42a43b16bf8c435d293bea610a30460bca766e", "vod_name": "퍼펙트 맨", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797240775329087187.webp", "vod_remarks": ""}, {"vod_id": "2f06e992a72c4e2dd593c915aaf9fed442558f8ede9313290120734aff7cc3be", "vod_name": "걸캅스", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797241217612987188.webp", "vod_remarks": ""}, {"vod_id": "1faa51d890c26824a6f0562b3b72ee1eec920202aef0e97bbfd47dbfe756f479", "vod_name": "내안의 그놈", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797241486349987189.webp", "vod_remarks": ""}, {"vod_id": "62bca9a146a068c84c957e0d91db92ce5da8b9b89e3474fa2d2b730a87136477", "vod_name": "바람난 아내", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797242153440887190.webp", "vod_remarks": ""}, {"vod_id": "7ff7473515d512c0da5bb360e5e8f28401f94e8eba68c98ec353dfc5cfdf22ca", "vod_name": "블랙머니", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797183617458586881.jpg", "vod_remarks": ""}, {"vod_id": "bf744505824368a7aacdd346bc4909af3136cfbfd3fd658022c1fad037db66f2", "vod_name": "생일 (2019)", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797182520733986880.webp", "vod_remarks": ""}, {"vod_id": "e5c439e16e57dad530e44014b02e41b082621ce7ad424eef850816be4db83980", "vod_name": "1급기밀 (2018)", "vod_pic": "https://sj.xiaoca.top/sj/2026-12-14/1797175054196186877.webp", "vod_remarks": ""}]
    def _cards(self,html_text):
        out=[]; seen=set()
        if MODE=="meetgo":
            pat=re.compile(r'href=["\'](/index\.php/vod/detail/id/([0-9a-f]+)\.html)["\']([^>]*)>(.*?)</a>',re.S)
            for href,vid,attrs,inner in pat.findall(html_text):
                inner=attrs+">"+inner
                if vid in seen: continue
                pic=re.search(r'(?:data-original|src)=["\']([^"\']+)',inner)
                title=re.search(r'(?:title|alt)=["\']([^"\']+)',inner)
                _nm=(_clean(title.group(1)) if title and _clean(title.group(1)) else _clean(inner.replace(">"," "))[:40])
                if len(_nm)<2: continue
                seen.add(vid)
                out.append({"vod_id":vid,"vod_name":_nm,
                             "vod_pic":pic.group(1) if pic else "","vod_remarks":""})
        else:
            pat=re.compile(r'href=["\']([^"\']*shplay\.php\?id=([0-9a-f]+|\d+))["\'][^>]*(?:title=["\']([^"\']*))?[^>]*>(.*?)</a>',re.S)
            for href,vid,title,inner in pat.findall(html_text):
                if vid in seen: continue
                seen.add(vid)
                pic=re.search(r'(?:data-src|data-original|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)',inner,re.I)
                alt=re.search(r'alt=["\']([^"\']+)',inner)
                name=_clean(title) or _clean(alt.group(1) if alt else "") or _clean(inner)[:40]
                if not name: continue
                p=pic.group(1) if pic else ""
                if p.startswith("./"): p=HOST+"/"+p[2:]
                elif p.startswith("//"): p="https:"+p
                elif p.startswith("/"): p=HOST+p
                out.append({"vod_id":vid,"vod_name":name,"vod_pic":p,"vod_remarks":""})
        return out
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            pg=int(pg or 1)
            if MODE=="meetgo":
                url=HOST+"/index.php/vod/show/id/%s/page/%s.html"%(tid,pg)
            elif MODE=="dodo":
                url=HOST+"/show.php?tid=%s&order_type=&page=%s"%(tid,pg)
            else:
                url=HOST+"/mobile/" if str(tid)=="0" else HOST+"/mobile/list.php?tid=%s&page=%s"%(tid,pg)
            t,final=_get(url,5,HOST+"/")
            lst=self._cards(t)
            return _page(lst or [_err("列表解析为空 final="+final[:60])],pg,pg+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            kw=urllib.parse.quote(str(key or ""))
            if MODE=="meetgo": url=HOST+"/index.php/vod/search.html?wd=%s&page=%s"%(kw,pg or 1)
            elif MODE=="dodo": url=HOST+"/search.php?wd=%s"%kw
            else: url=HOST+"/mobile/search.php?wd=%s"%kw
            t,final=_get(url,5,HOST+"/")
            lst=self._cards(t)
            return _page(lst or [_err("搜索无结果或入口已变 final="+final[:60])],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try:
            if MODE=="meetgo":
                t,_=_get(HOST+"/index.php/vod/detail/id/%s.html"%vid,12,HOST+"/")
                title=re.search(r"<title>《([^》]+)》",t)
                plays=re.findall(r'href=["\'](/index\.php/vod/play/id/[0-9a-f]+/sid/\d+/nid/(\d+)\.html)',t)
                seen=set(); eps=[]
                for href,nid in plays:
                    if href in seen: continue
                    seen.add(href); eps.append("第%s集$%s"%(nid,HOST+href))
                pic=re.search(r'data-original=["\']([^"\']+)',t)
                return {"list":[{"vod_id":vid,"vod_name":title.group(1) if title else vid,"vod_pic":pic.group(1) if pic else "",
                                  "vod_play_from":"邂逅","vod_play_url":"#".join(eps)}]}
            else:
                base=HOST+"/mobile/shplay.php?id=" if MODE=="show" else HOST+"/shplay.php?id="
                t,_=_get(base+vid,12,HOST+"/")
                title=re.search(r"<title>([^<|]+)",t)
                return {"list":[{"vod_id":vid,"vod_name":_clean(title.group(1)) if title else vid,"vod_pic":"",
                                  "vod_play_from":"韩站","vod_play_url":"播放$"+base+vid}]}
        except Exception as e: return {"list":[dict(_err(e),vod_play_from="",vod_play_url="")]}
    def playerContent(self,flag,ids,vipFlags=None):
        url=self._ids(ids)
        try:
            t,_=_get(url,12,HOST+"/")
            m=re.search(r'"url"\s*:\s*"(https?:[^"]+\.m3u8[^"]*)"',t)
            if m:
                u=m.group(1).replace("\\/","/")
                return {"parse":1,"jx":1,"url":"https://xiaoca.top/one/onet.php?url="+u,"header":{"User-Agent":UA,"Referer":url}}
            ifr=re.findall(r'(?:src|href)=["\']([^"\']*onet\.php[^"\']*)',t)
            for f in ifr:
                if "onet.php" in f or "player" in f:
                    # 无签名 m3u8 本机 404，交壳嗅探播放器页
                    return {"parse":1,"jx":1,"url":f.replace("&amp;","&"),"header":{"User-Agent":UA,"Referer":url}}
            m3=re.findall(r'https?://[^"\' ]+\.m3u8[^"\' ]*',t)
            if m3: return {"parse":0,"jx":0,"url":m3[0],"header":{"User-Agent":UA,"Referer":HOST+"/"},"format":"application/x-mpegURL"}
            return {"parse":1,"jx":1,"url":url,"header":{"User-Agent":UA}}
        except Exception as e: return {"parse":0,"jx":0,"url":"","header":{},"msg":str(e)[:100]}
