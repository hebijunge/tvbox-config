# -*- coding: utf-8 -*-
# [音乐]哔哩哔哩音乐 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('音乐现场', '音乐现场'), ('翻唱', '翻唱'), ('原创音乐', '原创'), ('MV', 'MV'), ('演奏', '演奏'), ('电音', '电音')]
SNAPSHOT=[{'vod_id': '117266582604855', 'vod_name': '一人一首神级现场系列、最炸裂最巅峰现场195首、万人演唱会合唱现场', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/0e81e52b3a5f6bf7d70ea842b89b3c7fbbba5f72.jpg', 'vod_remarks': '791:10'}, {'vod_id': '117760185141633', 'vod_name': '2027中文DJ舞曲串烧 系列001', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/b016ede612b90d0f4f69599d764aceca9ab122b2.jpg', 'vod_remarks': '62:10'}, {'vod_id': '117702974835337', 'vod_name': '神级现场大合集1300首、时长100小时、精选华语1980-2020年500多场演唱会现场歌曲', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/a6679f7b0b20ed1519ab69f74333e6c001261653.jpg', 'vod_remarks': '6151:5'}, {'vod_id': '114233396172585', 'vod_name': '“感受华语神级Live现场”', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/d81261dbc203f0ef1d0943201ebc6eb57d0c58de.jpg', 'vod_remarks': '48:45'}, {'vod_id': '117818502684148', 'vod_name': '【单依纯】「纯妹妹2.0」北京收官全程|𝟏𝟎𝟖𝟎𝐏𝟓𝟎𝐅𝐏𝐒 𝟐𝟎𝟐𝟔𝟏𝟐𝟐𝟎', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/ac814324568547be806c295ab0d609289b6b0f54.jpg', 'vod_remarks': '149:55'}, {'vod_id': '117642845357674', 'vod_name': '【年度现场】那英、蔡健雅《Letting Go》神级现场！2026年最佳现场', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/139a78c9c55c6f84d0184ddf71e181bbff806ba3.jpg', 'vod_remarks': '5:33'}, {'vod_id': '117767365725069', 'vod_name': '【年度现场】2026年华语乐坛10个神级现场推荐！百花齐放才是春', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/3b351c1d07542786bed95cc90fa916c250adebd2.jpg', 'vod_remarks': '12:13'}, {'vod_id': '117062554880647', 'vod_name': '【时长10小时】一人一首 神级现场、炸裂万人合唱现场、我花了三年时间整理的现场精选', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/cc659f917554de0f766f082a5bcc76fe2354bf53.jpg', 'vod_remarks': '599:56'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[音乐]哔哩哔哩音乐'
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
