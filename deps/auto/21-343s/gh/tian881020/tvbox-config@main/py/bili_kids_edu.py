# -*- coding: utf-8 -*-
# [影视]少儿教育 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('少儿启蒙', '启蒙'), ('拼音启蒙', '拼音'), ('识字启蒙', '识字'), ('儿童英语启蒙', '英语'), ('数学启蒙', '数学启蒙')]
SNAPSHOT=[{'vod_id': '259090784', 'vod_name': '【拼音启蒙】看动画 识拼音 | 20集全 | 轻松掌握拼音', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/113034e61a972e9430c63c36ae53d2dd26ddb5cb.jpg', 'vod_remarks': '200:11'}, {'vod_id': '381787081', 'vod_name': '简单可爱少儿舞蹈《最美的眼睛》被萌到了吗？【单色舞蹈】(长沙)中国舞少儿启蒙班', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/557d424db731b1c3ed5547a3d3fec0197cd795cd.jpg', 'vod_remarks': '3:16'}, {'vod_id': '117066799652544', 'vod_name': '幼儿园儿歌舞蹈视频大合集3', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/01b7842466d5c62b7e4ebc7b0e1d9b9c4f8f1d80.jpg', 'vod_remarks': '170:57'}, {'vod_id': '402051134', 'vod_name': '适合宝宝的逻辑思维启蒙《谁吃了我的苹果》绘本故事亲子阅读', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/7d097bfae97256abea50e6ea7b3ab3ca1c64216e.jpg', 'vod_remarks': '12:47'}, {'vod_id': '707536377', 'vod_name': '【少儿JAZZ】 启蒙班的宝宝也太可爱了吧！', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/0eff68d0f6666ccdbf636774e58159c4c0756b25.jpg', 'vod_remarks': '1:22'}, {'vod_id': '114549462340240', 'vod_name': '《萨拉与乖乖鸭》/《Sarah & Duck》中文版BBC学龄前启蒙经典获奖动画片', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/8597d535dcb637170eac21231adca135936dc5a9.jpg', 'vod_remarks': '835:41'}, {'vod_id': '114217810134088', 'vod_name': '【被萌到了，可以刷一百遍】中英完美对照版本合集《If I were an Animal 假如我是一只动物》英语亲子启蒙神器-胜过枯燥的绘本', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/9ef9b2545ac6d46a5823f1f2b8c5663ed5302a8a.png', 'vod_remarks': '564:10'}, {'vod_id': '117799443759392', 'vod_name': '早教玩具：和海洋小生物一起玩沙子#亲子#早教玩具#益智#玩沙子#玩具', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/7949c310448bf47aaf6c7e3c40b27ceaa5d1355a.jpg', 'vod_remarks': '4:54'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]少儿教育'
    def getDependence(self): return []
    def init(self,extend=""): pass
    def destroy(self): pass
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|aac)(\?|$)",url or "",re.I))
    def action(self,action=""): return ""
    def localProxy(self,param=None): return [404,"text/plain",b"not found",{}]
    def homeVideoContent(self): return {"list":[]}
    def homeContent(self,filter=None):
        return {"class":[{"type_id":str(c[0]),"type_name":c[1]} for c in CATS],"filters":{},"list":[dict(i) for i in SNAPSHOT]}
    def _get(self,url,referer="",params=None):
        if requests is None: raise RuntimeError("缺少requests")
        h={"User-Agent":UA}
        if referer: h["Referer"]=referer
        r=requests.get(url,headers=h,params=params,timeout=(5,12))
        if r.status_code!=200: raise RuntimeError("HTTP %s"%r.status_code)
        return r
    def _err(self,e):
        return {"page":1,"pagecount":1,"limit":1,"total":1,"list":[{"vod_id":"error","vod_name":"加载失败","vod_pic":"","vod_remarks":str(e)[:100]}]}
    def _page(self,items,pg=1,total=None):
        for i in items: self._cache[i["vod_id"]]=dict(i)
        return {"page":int(pg),"pagecount":int(pg)+1 if items else int(pg),"limit":len(items),"total":total or len(items),"list":items}
    def _detail(self,vid,name,pic,eps,content=""):
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":"哔哩哔哩","vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
    def _play(self,url,referer=""):
        if not url: return {"parse":0,"jx":0,"playUrl":"","url":"","header":{"User-Agent":UA},"msg":"未取到播放地址"}
        h={"User-Agent":UA}
        if referer: h["Referer"]=referer
        return {"parse":0,"jx":0,"playUrl":"","url":url,"header":h}
    @staticmethod
    def _id(ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")

    def _search(self,kw,pg):
        r=self._get("https://api.bilibili.com/x/web-interface/search/all/v2","https://search.bilibili.com/",{"keyword":kw,"page":int(pg)})
        d=r.json()
        if d.get("code")!=0: raise RuntimeError("B站接口 code=%s %s"%(d.get("code"),d.get("message","")))
        vids=[]
        for sec in (d.get("data") or {}).get("result",[]):
            if sec.get("result_type")=="video": vids=sec.get("data") or []
        items=[]
        for v in vids:
            pic=v.get("pic","") or ""
            if pic.startswith("//"): pic="https:"+pic
            items.append({"vod_id":str(v["aid"]),"vod_name":html.unescape(re.sub(r"<[^>]+>","",v.get("title","")))[:100],"vod_pic":pic,"vod_remarks":str(v.get("duration",""))})
        if not items: raise RuntimeError("无结果（可能触发B站风控，稍后重试）")
        return self._page(items,pg)
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try: return self._search(str(tid),pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try: return self._search(str(key),pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        aid=self._id(ids)
        try:
            r=self._get("https://api.bilibili.com/x/player/pagelist","https://www.bilibili.com/",{"aid":aid})
            d=r.json()
            if d.get("code")!=0 or not d.get("data"): raise RuntimeError("分P接口 code=%s"%d.get("code"))
            eps=[(p.get("part") or ("第%d集"%(i+1)),"%s|%s"%(aid,p["cid"])) for i,p in enumerate(d["data"])]
            eps=[(re.sub(r"[$#]"," ",n)[:60],i) for n,i in eps]
            c=self._cache.get(aid,{})
            return self._detail(aid,c.get("vod_name") or eps[0][0],c.get("vod_pic",""),eps)
        except Exception as e:
            return self._detail(aid,"加载失败","",[("失败原因","error")],str(e)[:200])
    def playerContent(self,flag,ids,vipFlags=None):
        pid=self._id(ids)
        try:
            if "|" in pid: aid,cid=pid.split("|",1)
            else:
                aid=pid
                d=self._get("https://api.bilibili.com/x/player/pagelist","https://www.bilibili.com/",{"aid":aid}).json()
                cid=d["data"][0]["cid"]
            for qn in (64,16):
                d=self._get("https://api.bilibili.com/x/player/playurl","https://www.bilibili.com/",{"avid":aid,"cid":cid,"qn":qn,"fnval":1,"platform":"html5"}).json()
                durl=(d.get("data") or {}).get("durl") or []
                if durl and durl[0].get("url"): return self._play(durl[0]["url"],"https://www.bilibili.com/")
            raise RuntimeError("playurl无durl code=%s"%d.get("code"))
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
