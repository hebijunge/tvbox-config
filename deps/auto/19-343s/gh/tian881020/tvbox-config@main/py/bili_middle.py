# -*- coding: utf-8 -*-
# [影视]初中课堂 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('初中数学', '数学'), ('初中语文', '语文'), ('初中英语', '英语'), ('初中物理', '物理'), ('初中化学', '化学')]
SNAPSHOT=[{'vod_id': '900710035', 'vod_name': '【初一数学170讲】七年级数学全集：概念课、习题课 | 最全面的课程 | 持续更新中', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/29f8f1611ca5becc6f359c4a8a0e624b5287a79b.jpg', 'vod_remarks': '1307:51'}, {'vod_id': '117812832049222', 'vod_name': '初中数学！真神登场！', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/59fd4b411914cfb9aa051159d946af4d52890792.jpg', 'vod_remarks': '8:44'}, {'vod_id': '117682372347464', 'vod_name': '【初中数学】B站最好的初中数学课程！从初一到初三完整版课程，全程干货无废话，学完就是学霸！这还学不会，我退出教育圈！', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/bcebd58ea24af7a6bc3c92b649ad030d436f702d.jpg', 'vod_remarks': '2646:22'}, {'vod_id': '113184937615231', 'vod_name': '一口气学完初中数学，全程干货无废话，快速学完初中数学', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/d9ef85732f7b1984df570a0b7258fa0735bfc38b.jpg', 'vod_remarks': '164:7'}, {'vod_id': '92529051', 'vod_name': '中考数学复习全集|关注「一数-初中版」长期更新中考数学！', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/ed529f7b93b9ae10a6b74a290ef4172cdc0d831d.jpg', 'vod_remarks': '771:18'}, {'vod_id': '116781536513410', 'vod_name': '全189集【初一数学】2026新教材初中数学人教版七年级上册（数学初一七年级上册），名师课堂，初一数学详细讲解，（附送数学预习资料）建议收藏！', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/773a2bd0e5a980ebb2335408c1be737cfa489fb6.jpg', 'vod_remarks': '1239:55'}, {'vod_id': '117807161284588', 'vod_name': '【全268集】我花3w买的初中数学课程，初一到初三完整版课程，堪称B站最完整的数学课，全程干货，拿走不谢！', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/5284d362b455109d235982d3105420161070747b.jpg', 'vod_remarks': '2408:59'}, {'vod_id': '117817395381891', 'vod_name': '2027朱韬初中数学全套｜从基础到精通，初中数学提分天花板', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/a69692aec48e0c75845f7d96d86c28868ed31132.jpg', 'vod_remarks': '11844:22'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]初中课堂'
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
