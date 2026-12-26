# -*- coding: utf-8 -*-
# [影视]哔哩哔哩戏曲 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('戏曲', '戏曲'), ('京剧', '京剧'), ('豫剧', '豫剧'), ('越剧', '越剧'), ('黄梅戏', '黄梅戏'), ('评剧', '评剧')]
SNAPSHOT=[{'vod_id': '21702870', 'vod_name': '京剧【穆桂英挂帅】（高清舞台版）李胜素 于魁智 杨赤 袁慧琴 杜喆 潘月娇 戴忠宇 黄炳强等', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/fb926e6dcaceee15d1f660d4575f19c8c5d86a68.png', 'vod_remarks': '105:35'}, {'vod_id': '91583502', 'vod_name': '【戏曲】黄梅戏合集（全剧）', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/e9f839ca2b87914b780ac4adfec4511b9dfac7ca.jpg', 'vod_remarks': '3343:53'}, {'vod_id': '117783958392062', 'vod_name': '豫剧《状元媒》#全场#平顶山市豫剧团#弘扬戏曲文化#点关注不迷路', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/711a6e531487701515d0d73fce15412fd98961ed.jpg', 'vod_remarks': '159:50'}, {'vod_id': '117767013467148', 'vod_name': '豫剧《借闺女》#全场#弘扬戏曲文化#青年戏曲传播者#点关注不迷路', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/7415427b94f867e4e5f7ad18b44be44036c9705a.jpg', 'vod_remarks': '101:40'}, {'vod_id': '117812160889020', 'vod_name': '全网独家率先高清修复黄梅戏《孟姜女》（中央新闻纪录电影制片厂 1986年出品）未名影像20261219完美校色1080P高清版', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/af905cd5f748cfebe41fe70214722000586ca8de.jpg', 'vod_remarks': '92:54'}, {'vod_id': '117812513218526', 'vod_name': '京剧花脸冷门“快板流水唱段”小合集(8)', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/d94a4a4928f745ce9bcdb1ad3a898cbf778092af.jpg', 'vod_remarks': '14:40'}, {'vod_id': '56932058', 'vod_name': '中国戏曲烂大街/高能唱段＋高能名场面合集', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/eea9f02edd3b948ed8b3550d3d2aedb55fee1735.jpg', 'vod_remarks': '775:34'}, {'vod_id': '115116062350796', 'vod_name': '豫剧《打金枝》— 全网最清晰完整高清修复｜刘忠河，黄爱菊，张卫华，90年代经典版', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/23288464b7cd9313a528a3cf0933241107f45f7b.jpg', 'vod_remarks': '133:34'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]哔哩哔哩戏曲'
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
