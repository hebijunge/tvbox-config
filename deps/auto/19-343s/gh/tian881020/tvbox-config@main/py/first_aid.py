# -*- coding: utf-8 -*-
# [影视]急救教学 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('心肺复苏急救', '心肺复苏'), ('海姆立克急救', '海姆立克'), ('AED使用教学', 'AED'), ('急救教学', '急救教学'), ('止血包扎教学', '止血包扎')]
SNAPSHOT=[{'vod_id': '506678589', 'vod_name': '单人心肺复苏操作流程（临床技能竞赛）', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/720d81ee02717ffb8e64adfa805fe497197b0c5d.jpg', 'vod_remarks': '2:38'}, {'vod_id': '117812580320810', 'vod_name': '张雪峰教你如何做心肺复苏：猝死抢救要及时，高考谨防骗子诈骗', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/309c5f160e53515f86f3302222955186df93857d.jpg', 'vod_remarks': '2:11'}, {'vod_id': '535280676', 'vod_name': '心肺复苏详细操作教程', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/66e863fd7a359eea97b4a6d55cd6e33e2b0ab817.jpg', 'vod_remarks': '5:8'}, {'vod_id': '117817076680618', 'vod_name': 'AI美女心肺复苏急救合集', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/8588e1828cf806f10a616416653a30b3a353ee1d.jpg', 'vod_remarks': '11:49'}, {'vod_id': '117806842643239', 'vod_name': '左侧电极片到底贴哪？为何一个老师一个说法？#AED #急救 #心肺复苏', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/720c0a930c225d6b589d3913137187840f2f4e66.jpg', 'vod_remarks': '1:42'}, {'vod_id': '942346177', 'vod_name': 'CPR心肺复苏胸外按压每分钟110次的节拍器  有效CPR需要100-120次每分钟的按压频率 每分110次允许施救者有一些变化同时保持有效', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/6c72059f44db20b2ed92da2cbb598a74c52929d2.jpg', 'vod_remarks': '10:33'}, {'vod_id': '116853712163276', 'vod_name': '心肺复苏-口述', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/1ccfa5cc3086b15d8e6f152737f60e43162241f9.jpg', 'vod_remarks': '5:48'}, {'vod_id': '286798437', 'vod_name': '单人徒手心肺复苏教学.mp4_超清-24-147', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/231657057a3703da56c001f8b9fe7bc9d1a281d1.jpg', 'vod_remarks': '5:50'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]急救教学'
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
