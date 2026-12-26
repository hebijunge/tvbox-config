# -*- coding: utf-8 -*-
# [小说]哔哩哔哩听书 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('有声小说', '有声小说'), ('有声书', '有声书'), ('听书', '听书'), ('评书', '评书'), ('广播剧', '广播剧')]
SNAPSHOT=[{'vod_id': '117766073949776', 'vod_name': '一口气看完/有声书《九域凡仙》经典玄幻/逆天改命/热血修真/仙魔乱战/精品修仙多人剧', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/b2d6decd9340e7f08d6988bb9c77ef460803f419.jpg', 'vod_remarks': '18996:48'}, {'vod_id': '117777566269909', 'vod_name': '有声书《每天一门功法圆满》全集', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/9ca199341b2435babb7f2d055d9e2796d513c60d.jpg', 'vod_remarks': '14235:48'}, {'vod_id': '117813385693024', 'vod_name': '有声书《花醉满堂》全集，古言架空，多人有声剧', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/3b3885854d0e081f5a871bcfa49d18ace6f980f8.jpg', 'vod_remarks': '7527:24'}, {'vod_id': '117610029127602', 'vod_name': '一口气看完/有声书《青山》经典爆笑、穿越、重生、轻松、古代、权谋小说/多人有声剧', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/6056bc2d0c28c4a67ed3157e8cbf5f6ead671450.jpg', 'vod_remarks': '10381:57'}, {'vod_id': '117813134034020', 'vod_name': '凡人流系统修仙多人有声《竊仙》连载最新', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/d532c09bc8d8ff7c99845929658ea13b24d9e495.jpg', 'vod_remarks': '2344:12'}, {'vod_id': '117790853828303', 'vod_name': '家族修仙流多人有声《清和仙族》连载最新', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/a12fe821f64cc23dbd8f73ead2694a853d5a066b.jpg', 'vod_remarks': '18253:4'}, {'vod_id': '117779277551862', 'vod_name': '【甜文完结文】先婚后爱/甜宠/暗恋/占有欲/轻松搞笑      超好听小说一口气看完！', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/37d94298e4ea905622b183b465302459a9094963.jpg', 'vod_remarks': '30:7'}, {'vod_id': '117720506964670', 'vod_name': '玄学小说 《道门往事》 已完结', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/1d34d159bc7d11fcd3f714bb491c1b647dc288fe.jpg', 'vod_remarks': '5024:55'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[小说]哔哩哔哩听书'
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
