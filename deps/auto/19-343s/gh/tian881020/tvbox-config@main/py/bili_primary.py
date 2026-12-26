# -*- coding: utf-8 -*-
# [影视]小学课堂 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('小学语文', '语文'), ('小学数学', '数学'), ('小学英语', '英语'), ('小学科学', '科学')]
SNAPSHOT=[{'vod_id': '117114530759751', 'vod_name': '【98集全】2026新版 小学语文 一年级上册 统编版 部编版 人教版 空中云课堂 含课件教案 学习任务单 课后练习 1年级语文 1年级语文下册', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/4b3cb14ab73191e3a9ba3a3f0b103a9ab3fc1f51.jpg', 'vod_remarks': '2538:24'}, {'vod_id': '117788723190274', 'vod_name': '【附送配套讲义，清华大佬把小学语文做成动漫片，全程干货通俗易懂，1-6 年级系统精讲，名师授课，孩子提分必备，轻松拿捏高分！】', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/3b4ef28e9c481ce5b1e6af77c333113bf24f2e13.jpg', 'vod_remarks': '2288:40'}, {'vod_id': '115751130240752', 'vod_name': '【全58集】2026年B站最新全网最好的小学语文阅读理解全套课程，1-6年级详细讲解，名师详细讲解！孩子提分必备！高分轻轻松松拿捏！', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/1d51ae5fca868a48d60315c2b5a0f2843a0d9d7e.jpg', 'vod_remarks': '1901:1'}, {'vod_id': '117437726982423', 'vod_name': '【全72集】人教版一年级语文上册动画课  看趣味动画学语文 语文拼音提前学#开学秒变学霸 让学习更轻松', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/e50c569a5f62051f4219a8b4ba2547468a1b9c7e.jpg', 'vod_remarks': '497:36'}, {'vod_id': '114691363904291', 'vod_name': '【全75集】小学1~6年级必背古诗词视频动画【语文大师】', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/fc2b756e708d2778f264169105d08ee98f5db163.jpg', 'vod_remarks': '253:40'}, {'vod_id': '115807837227392', 'vod_name': '清华大佬终于把小学语文做成了动漫片，全程干货通俗易懂， 1-6年级详细讲解，名师详细讲解！孩子提分必备！高分轻轻松松拿捏！', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/4c430270a565cc3578ab6d36c5e4483264f4299c.jpg', 'vod_remarks': '2288:40'}, {'vod_id': '667769495', 'vod_name': '【语文大师】小学必背古诗词视频合辑！【大师一百】APP 解锁', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/e8664da806cb62e6ca0fb64c28670fb69940ff79.jpg', 'vod_remarks': '385:17'}, {'vod_id': '87853631', 'vod_name': '小学必看（强烈推荐）—小学语文基础知识精讲45讲', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/5930cb7095ce6394e5f20405d4dd37829f6686a9.jpg', 'vod_remarks': '518:56'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]小学课堂'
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
