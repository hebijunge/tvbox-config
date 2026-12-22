# -*- coding: utf-8 -*-
# [影视]养生堂 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('北京卫视养生堂', '养生堂'), ('养生堂中医', '中医养生'), ('养生堂饮食', '饮食养生')]
SNAPSHOT=[{'vod_id': '117709031343798', 'vod_name': '北京卫视养生堂_2026年11月30日1726养生堂今日播出_', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/0595828b4b947d1d70a9531649735dd14bba7514.jpg', 'vod_remarks': '60:4'}, {'vod_id': '116072699139867', 'vod_name': '【养生堂】01-17期    国医大师教您“精准”护肾', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/4fbe3731198e1535a710d39a149782ac3d5a467e.jpg', 'vod_remarks': '56:28'}, {'vod_id': '117726714593753', 'vod_name': '北京卫视养生堂_2026年12月03日1731养生堂今日播出_', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/6217f2d7eeeac02558f194453dc2147fdcf74cd6.jpg', 'vod_remarks': '55:44'}, {'vod_id': '113349572431078', 'vod_name': '【BRTV】北京广播电视台《养生堂》历年OP/ED合集（2009至今）', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/66f8adb9004a5e682eb2870f0b20357f4b6c231b.jpg', 'vod_remarks': '7:21'}, {'vod_id': '117813234763261', 'vod_name': '《北京新闻》2026年12月19日【李杰 孙超峰】北京卫视新闻联播', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/1abefc1a78cdcb33d5fa32254dea722f9f86ea0f.jpg', 'vod_remarks': '23:43'}, {'vod_id': '117818855066051', 'vod_name': '《北京新闻》2026年12月20日【聂一菁 燕兆麟】北京卫视新闻联播', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/1f1c4d4b308a6c5737e94d8321ac7a82977e55f4.jpg', 'vod_remarks': '24:15'}, {'vod_id': '113439531864159', 'vod_name': '66节回春医疗保健操原声配音解说（带动作特写）', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/9ff578290ee8078db28415d768d191fada89414f.jpg', 'vod_remarks': '43:22'}, {'vod_id': '116073001262752', 'vod_name': '【养生堂】01-30期    听懂血管告急的“话”', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/cb021d3acc3b48b6abb48fe51a64b94b962df29e.jpg', 'vod_remarks': '58:38'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]养生堂'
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
