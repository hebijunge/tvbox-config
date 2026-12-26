# -*- coding: utf-8 -*-
"""哔哩视频：B站公开接口，普通视频 mp4 直链，番剧合集 parse=1。自写。"""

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

API="https://api.bilibili.com"; REF="https://www.bilibili.com/"
_COOKIE=[""]
def _bjson(url,timeout=5):
    if not _COOKIE[0]:
        try:
            d=_json(API+"/x/frontend/finger/spi",5,REF); dd=d.get("data") or {}
            _COOKIE[0]="buvid3=%s; buvid4=%s"%(dd.get("b_3",""),dd.get("b_4",""))
        except Exception: _COOKIE[0]="buvid3=0"
    return _json(url,timeout,REF,_COOKIE[0])
class Spider(_Base):
    NAME="[影视]哔哩视频"
    CLASSES=[('番剧','番剧'),('国创','国创'),('电影','电影'),('电视剧','电视剧'),('popular','热门视频')]
    SNAPSHOT=[{"vod_id": "BV19VqMBKEMS", "vod_name": "【想要成为影之实力者 全两季】全32集 超清中字（未删减版）", "vod_pic": "https://i1.hdslb.com/bfs/archive/9d2d6388fd3a3c2f24a677fc82df8ec25b2f61e6.jpg", "vod_remarks": ""}, {"vod_id": "BV1tE411P7sh", "vod_name": "【重大发表】新“番”定档！", "vod_pic": "https://i0.hdslb.com/bfs/archive/c65d3b436c45a3684e10e2a665c7749c144f86c6.jpg", "vod_remarks": ""}, {"vod_id": "BV1ZZkiBqEq2", "vod_name": "【棋魂】全75话+特别篇 4K中字 （未删减版）", "vod_pic": "https://i2.hdslb.com/bfs/archive/c6729fd567ed0fa94f8c6b349fec0aa0e15e16e1.jpg", "vod_remarks": ""}, {"vod_id": "BV1go4y1y7Vm", "vod_name": "军医：我们的部队不需要伤者！（拔刀【雀巢的番剧 第三期】", "vod_pic": "https://i1.hdslb.com/bfs/archive/d7b26ced67be85715837122c0de5229325ed26b5.jpg", "vod_remarks": ""}, {"vod_id": "BV1tU4y137aT", "vod_name": "三句话，哆啦A梦打了我十八拳【雀巢的番剧 第四期】", "vod_pic": "https://i0.hdslb.com/bfs/archive/f1b4c38714b202b418938bd420b7071234daeadd.jpg", "vod_remarks": ""}, {"vod_id": "BV1k541137Ez", "vod_name": "医生：没关系，只是个小手术 【雀巢的番剧读 评论特别篇】", "vod_pic": "https://i0.hdslb.com/bfs/archive/e2d2fc46b21d2493849ca58b510d6f52c64bbbd1.jpg", "vod_remarks": ""}, {"vod_id": "BV1EN41167iD", "vod_name": "这是一部饱受争议的番，炸裂的三观！90%零零后没看过！补番推荐", "vod_pic": "https://i0.hdslb.com/bfs/archive/15e99c4d112d54f6d86d18e84cfebd8690f866b9.jpg", "vod_remarks": ""}, {"vod_id": "BV17ZzKBLEmy", "vod_name": "【我去，扫福瑞】全12话 超清中字（未删减版）", "vod_pic": "https://i1.hdslb.com/bfs/archive/8afe329911b1ea650d7a4d14560be2d289017734.jpg", "vod_remarks": ""}, {"vod_id": "BV13h4y1E7cb", "vod_name": "动漫推荐", "vod_pic": "https://i2.hdslb.com/bfs/archive/9cb11cff6bf132b2cbf199d24d879c2155a2ee6d.jpg", "vod_remarks": ""}, {"vod_id": "BV1iB4y1u7yv", "vod_name": "男科手术？我的最爱！！！！【雀巢的番剧 第二期】", "vod_pic": "https://i1.hdslb.com/bfs/archive/35d0dd4c319d99622c062a65374d06667f23fa11.jpg", "vod_remarks": ""}, {"vod_id": "BV1hx411k76e", "vod_name": "【游番剧】女神异闻录5 P5 中文全剧情 精剪辑版 合集 完结", "vod_pic": "https://i0.hdslb.com/bfs/archive/7cc6f24328483743d473019afb68846fb5085af9.jpg", "vod_remarks": ""}, {"vod_id": "BV1Fa411p7VF", "vod_name": "一口气看完《堀与宫村》，全集三十六分钟，一次性看到爽", "vod_pic": "https://i0.hdslb.com/bfs/archive/fbcd59f1ee3e7c4dca0e284710652fb2535b11f6.jpg", "vod_remarks": ""}]
    def _v(self,x):
        pic=x.get("pic") or x.get("cover") or ""
        if pic.startswith("//"): pic="https:"+pic
        return {"vod_id":x.get("bvid") or str(x.get("aid") or x.get("id") or ""),"vod_name":_clean(x.get("title")),
                 "vod_pic":pic,"vod_remarks":_clean(x.get("tname") or (x.get("owner") or {}).get("name") or "")}
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            pg=int(pg or 1); tid=str(tid)
            if tid=="popular":
                d=_bjson(API+"/x/web-interface/popular?ps=30&pn=%s"%pg,5); lst=[self._v(x) for x in (d.get("data") or {}).get("list") or []]
            elif tid in ("bangumi","ft"):
                st="media_bangumi" if tid=="bangumi" else "media_ft"
                d=_bjson(API+"/x/web-interface/search/type?search_type=%s&keyword=%s&page=%s"%(st,urllib.parse.quote("热门"),pg),5)
                lst=[]
                for x in (d.get("data") or {}).get("result") or []:
                    pic=x.get("cover") or ""
                    if pic.startswith("//"): pic="https:"+pic
                    lst.append({"vod_id":"season:"+str(x.get("season_id") or x.get("id") or ""),"vod_name":_clean(x.get("title")),"vod_pic":pic,"vod_remarks":_clean(x.get("index_show") or x.get("areas") or "")})
            else:
                d=_bjson(API+"/x/web-interface/search/type?search_type=video&keyword=%s&page=%s&order=click"%(urllib.parse.quote(tid),pg),5)
                lst=[self._v(x) for x in (d.get("data") or {}).get("result") or []]
            return _page(lst or [_err("接口返回空")],pg,pg+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            d=_bjson(API+"/x/web-interface/search/type?search_type=video&keyword=%s&page=%s"%(urllib.parse.quote(str(key or "")),pg or 1),5)
            lst=[self._v(x) for x in (d.get("data") or {}).get("result") or []]
            return _page(lst or [_err("无搜索结果")],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        if vid.startswith("season:"):
            sid=vid[7:]
            vod={"vod_id":vid,"vod_name":"番剧/影视合集","vod_pic":"","vod_play_from":"B站","vod_play_url":"播放$https://www.bilibili.com/bangumi/play/ss"+sid}
            return {"list":[vod]}
        try:
            d=_bjson(API+"/x/web-interface/view?bvid=%s"%vid,12); m=d.get("data") or {}
            pages=m.get("pages") or [{"cid":m.get("cid"),"part":"正片"}]
            url="#".join("%s$%s|%s"%(_clean(p.get("part")) or ("第%dP"%(i+1)),vid,p.get("cid")) for i,p in enumerate(pages))
            pic=m.get("pic") or ""
            if pic.startswith("//"): pic="https:"+pic
            return {"list":[{"vod_id":vid,"vod_name":m.get("title",""),"vod_pic":pic,"vod_actor":(m.get("owner") or {}).get("name",""),
                              "vod_content":m.get("desc",""),"vod_play_from":"B站直链","vod_play_url":url}]}
        except Exception as e: return {"list":[dict(_err(e),vod_play_from="",vod_play_url="")]}
    def playerContent(self,flag,ids,vipFlags=None):
        v=self._ids(ids)
        if v.startswith("http"): return {"parse":1,"jx":1,"url":v,"header":{"User-Agent":UA,"Referer":REF}}
        try:
            bvid,cid=v.split("|",1)
            d=_bjson(API+"/x/player/playurl?bvid=%s&cid=%s&qn=64&fnval=1&fnver=0&fourk=1"%(bvid,cid),12)
            durl=((d.get("data") or {}).get("durl") or [])
            if not durl: return {"parse":0,"jx":0,"url":"","header":{},"msg":"playurl无直链 code=%s"%d.get("code")}
            return {"parse":0,"jx":0,"url":durl[0]["url"],"header":{"User-Agent":UA,"Referer":REF},"format":"video/mp4"}
        except Exception as e: return {"parse":0,"jx":0,"url":"","header":{},"msg":str(e)[:100]}
