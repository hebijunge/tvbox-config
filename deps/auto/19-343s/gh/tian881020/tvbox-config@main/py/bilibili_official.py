# -*- coding: utf-8 -*-
"""哔哩哔哩官方：B站公开接口，普通视频 mp4 直链，番剧合集 parse=1。自写。"""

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
    NAME="[影视]哔哩哔哩官方"
    CLASSES=[('popular','热门'),('动画','动画'),('音乐','音乐'),('游戏','游戏'),('娱乐','娱乐'),('知识','知识'),('舞蹈','舞蹈'),('生活','生活'),('影视','影视')]
    SNAPSHOT=[{"vod_id": "BV1sFUtzoErg", "vod_name": "一口气跳完2026年热门舞蹈！", "vod_pic": "http://i1.hdslb.com/bfs/archive/143bb88309803dfb54db67de063cf5458457a51c.jpg", "vod_remarks": "宅舞"}, {"vod_id": "BV1VxU8zmEXE", "vod_name": "GPT6.3 Astra回答“人应该怎样度过一生？”竟然如此感性和通透！", "vod_pic": "http://i0.hdslb.com/bfs/archive/d7828a35d7ab2012cace872fe03071872ad11308.jpg", "vod_remarks": "日常"}, {"vod_id": "BV1xTUpz2Emm", "vod_name": "我泡到了全国最美的天然野温泉！这竟然0元？！", "vod_pic": "http://i0.hdslb.com/bfs/archive/eec0c24a9cb5af4af562f21de11059cfb57e15ae.jpg", "vod_remarks": "日常"}, {"vod_id": "BV1sumUz7Eko", "vod_name": "。", "vod_pic": "http://i0.hdslb.com/bfs/archive/c771f1b3b8b65bea85d89700d7226258434eedd0.jpg", "vod_remarks": "仿妆cos"}, {"vod_id": "BV1f1UWzzEWb", "vod_name": "(๑•̀ㅂ•́)拌饭总比困难多，大人不计小蛋糕", "vod_pic": "http://i0.hdslb.com/bfs/archive/2eacdcecd5503a3b5432878ba870ce9ded7d0ad2.jpg", "vod_remarks": "宅舞"}, {"vod_id": "BV16qUJzbEb2", "vod_name": "我在一个县城环球旅行！被狂加微信", "vod_pic": "http://i1.hdslb.com/bfs/archive/a2b2b39e8602c7228ca965a34515eaa5f3f46c87.jpg", "vod_remarks": "出行"}, {"vod_id": "BV1uKUVz4EGy", "vod_name": "明明没干体力活，怎么上班还是很累？", "vod_pic": "http://i2.hdslb.com/bfs/archive/95c270d9e9acd4c422db6060984b2b2907c77047.jpg", "vod_remarks": "软件应用"}, {"vod_id": "BV1LDmfzFEw6", "vod_name": "你管这叫圣诞老人？？", "vod_pic": "http://i0.hdslb.com/bfs/archive/8a2c57bf2fc269eaede786c6ec349ebb46c9987f.jpg", "vod_remarks": "明星舞蹈"}, {"vod_id": "BV1FLU8zsEkD", "vod_name": "⚡《新念诗之王》｜ 赵本山巡演美国场⚡【AI MV大赛】", "vod_pic": "http://i0.hdslb.com/bfs/archive/8315a02e1e44af017c4abf534076fbb8d0f346cb.jpg", "vod_remarks": "音乐综合"}, {"vod_id": "BV1WSUnzgEZP", "vod_name": "复联5前传：蜘蛛侠大战死侍＆金刚狼【复联5平行宇宙】", "vod_pic": "http://i0.hdslb.com/bfs/archive/9f8c61a56f1051b9733ec82088516f493c0ddeb5.jpg", "vod_remarks": "预告·资讯"}, {"vod_id": "BV1dGUWzwEHH", "vod_name": "戏里戏外这盘饺子都包不下去了", "vod_pic": "http://i0.hdslb.com/bfs/archive/9ef12baa68caa53f7680af24e5c58f797630b5bd.jpg", "vod_remarks": "影视杂谈"}, {"vod_id": "BV1GiUpzoE5U", "vod_name": "独居", "vod_pic": "http://i0.hdslb.com/bfs/archive/2bb47937eb677d5dd2a8fd13c51a313743ef8824.jpg", "vod_remarks": "喵星人"}]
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
