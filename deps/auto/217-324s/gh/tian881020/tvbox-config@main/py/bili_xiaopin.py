# -*- coding: utf-8 -*-
# [影视]哔哩哔哩小品 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('小品', '小品'), ('春晚小品', '春晚小品'), ('赵本山小品', '赵本山'), ('喜剧小品', '喜剧小品')]
SNAPSHOT=[{'vod_id': '117817915482089', 'vod_name': '第二期，上。【小品合集】', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/5faf561b602ecd6ad08c74f9c7c8f3be657a3d8c.jpg', 'vod_remarks': '117:20'}, {'vod_id': '117811758242084', 'vod_name': '【沈腾】小品合集', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/f2149bb5fe6c3f4724b78c1a2d14208c781a996d.jpg', 'vod_remarks': '69:52'}, {'vod_id': '117817898701024', 'vod_name': '第二期，下。【小品合集】', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/5faf561b602ecd6ad08c74f9c7c8f3be657a3d8c.jpg', 'vod_remarks': '133:37'}, {'vod_id': '117817579932094', 'vod_name': '最新喜夜小品来袭！柏林之家', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/062892ad887fc147813215eecce43118676ba3e0.jpg', 'vod_remarks': '40:2'}, {'vod_id': '117813335493081', 'vod_name': '小品《考核》，何云伟笑点过于密集，包袱不是飞机就是王炸', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/aef7287e1a667d87f904f110e16b22e482171d10.jpg', 'vod_remarks': '22:2'}, {'vod_id': '117810181183938', 'vod_name': '艾伦魏翔沈腾小品《梁山传》无损高清版，沈腾这么好的小品竟然被春晚毙了！开心麻花全员爆笑小品', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/3448e56a6b8675288f18c15b61df13f430d8bbec.jpg', 'vod_remarks': '15:12'}, {'vod_id': '117812395769876', 'vod_name': '第二期 完整的【小品合集】', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/e48c3ef8d32f88639ada30e1c81fbc1fb0d66140.jpg', 'vod_remarks': '120:28'}, {'vod_id': '117776224098980', 'vod_name': '开心麻花-艾伦魏翔沈腾小品《回娘家》无损高清版，女婿回家就带俩“梨”', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/bf8e251f7dd469addc6d30ebada05d02d221377d.jpg', 'vod_remarks': '16:40'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]哔哩哔哩小品'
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
