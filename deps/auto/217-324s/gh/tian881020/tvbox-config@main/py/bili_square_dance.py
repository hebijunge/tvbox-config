# -*- coding: utf-8 -*-
# [音乐]哔哩广场舞 自写源（公开接口，单文件 Spider；嗷呜仓同类站无公开ext，以公开等价源替代，不冒充原站）
import re, html, json, sys
sys.path.append("..")
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object): pass
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('广场舞', '广场舞'), ('广场舞健身操', '健身操'), ('广场舞歌曲', '歌曲'), ('中老年健身操', '中老年健身')]
SNAPSHOT=[{'vod_id': '805155383', 'vod_name': '54分钟广场舞长视频健身操，12首经典流行歌曲，早晚跟跳不瘦都难', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/326dec9c366467895174b267702bab3abb5a7d4e.jpg', 'vod_remarks': '54:30'}, {'vod_id': '117817798106515', 'vod_name': '西伯章村广场舞 都是为了爱', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/02b6e0ba932e73a167249ad8e6538b53440d5c54.jpg', 'vod_remarks': '3:10'}, {'vod_id': '117785300572227', 'vod_name': '广场舞《野山花》超火流行32步附分解，初学者一看就会', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/9d37f0e4f9592554772e469859810d48b38b5e13.jpg', 'vod_remarks': '3:2'}, {'vod_id': '117812093919007', 'vod_name': '广场舞《冬天都来了你还没来》简单动感64步，背面演示更好学', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/c136ab2e2303c35d365fb25d6f9062dba84ab388.jpg', 'vod_remarks': '2:41'}, {'vod_id': '116724493977382', 'vod_name': '40分钟广场舞，零基础跟练', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/9cfc53791518da226a579e7a2fffd1bd8448ca26.jpg', 'vod_remarks': '41:2'}, {'vod_id': '955230043', 'vod_name': '广场舞完整版健身系列八，30分钟跟跳长视频，帮助减肥降三高', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/f0723fa570ddf6cbc3d4a57ecd9fa880695b0477.jpg', 'vod_remarks': '28:34'}, {'vod_id': '117813939275153', 'vod_name': '贺岁广场舞《2027马上有钱》正反面演跳', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/6c7a7b3d558562e966a8f1db9b9a6d0eca13216e.jpg', 'vod_remarks': '2:0'}, {'vod_id': '117802748876867', 'vod_name': '广场舞教学4', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/754dab80bb0bcc2a98134267af2d6516e537ce98.jpg', 'vod_remarks': '6:51'}]
class Spider(_Base):
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[音乐]哔哩广场舞'
    def getDependence(self): return []
    def init(self,extend=""): pass
    def destroy(self): pass
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|aac)(\?|$)",url or "",re.I))
    def action(self,action=""): return ""
    def localProxy(self,param=None): return [404,"text/plain",b"not found",{}]
    def homeVideoContent(self): return {"list":[dict(i) for i in SNAPSHOT]}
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
    def _page(self,items,pg=1):
        for i in items: self._cache[i["vod_id"]]=dict(i)
        return {"page":int(pg),"pagecount":int(pg)+1 if items else int(pg),"limit":len(items),"total":len(items),"list":items}
    def _detail(self,vid,name,pic,eps,content=""):
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":'哔哩哔哩',"vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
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
            d=self._get("https://api.bilibili.com/x/player/pagelist","https://www.bilibili.com/",{"aid":aid}).json()
            if d.get("code")!=0 or not d.get("data"): raise RuntimeError("分P接口 code=%s"%d.get("code"))
            eps=[(re.sub(r"[$#]"," ",p.get("part") or ("第%d集"%(i+1)))[:60],"%s|%s"%(aid,p["cid"])) for i,p in enumerate(d["data"])]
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
