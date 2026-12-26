# -*- coding: utf-8 -*-
# [影视]高中课堂 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('高中数学', '数学'), ('高中语文', '语文'), ('高中英语', '英语'), ('高中物理', '物理'), ('高中化学', '化学')]
SNAPSHOT=[{'vod_id': '91849600', 'vod_name': '高中数学基础与解法全集（涵盖所有）|长期更新|从零开始拯救所有学渣！2025年新视频持续更新中！|涵盖新教材必修一必修二选必一选必二选必三|看完视频记得刷题练习', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/8c963f3eef8a75aef37807da987b2b6805863821.jpg', 'vod_remarks': '6827:23'}, {'vod_id': '117811808705988', 'vod_name': '共600集【高中数学】终于把高中数学做成了动漫片，2026最新版！数学必修一到必修五详细讲解，通俗易懂，从基础到精通，轻松学好高中数学！建议收藏！', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/06849afbd5c76a769476f0b3a9db31e5a9d8ae4a.jpg', 'vod_remarks': '586:30'}, {'vod_id': '879325044', 'vod_name': '【重磅发布】高中数学概率统计新题压轴题大合集', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/bbb107c6917eee9304339f32c8b44709c46466d1.png', 'vod_remarks': '956:7'}, {'vod_id': '117811691127557', 'vod_name': '【高中数学必修一】【全388集】终于把高中数学做成了动漫片，2026最新版！数学必修+选修全五册详细讲解，通俗易懂，从基础到精通，轻松学会', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/ced10630d33d5882f85c90bfc1c1a6cf39eb4767.jpg', 'vod_remarks': '1298:1'}, {'vod_id': '117813687685159', 'vod_name': '【2029届高一数学】高中数学必修一 | 高一数学基础课 0基础 全网最新最全 全套系统课程干货', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/9d2508b36e8ef6bb3b36f40ce8cfde79bb192179.jpg', 'vod_remarks': '18106:49'}, {'vod_id': '115896773252518', 'vod_name': '【全190集】【高中数学】高一数学必修一同步全集 2026新版 人教A版 新教材 高中数学必修一数学 附高清完整版＋讲义!建议收藏！！', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/401dedc526747541ac34a65f1298aa04d1ec32d2.jpg', 'vod_remarks': '3035:19'}, {'vod_id': '117819274494232', 'vod_name': '高中数学基础与解法全集（涵盖所有）|长期更新|从零开始拯救所有学渣！2025年新视频持续更新中！|涵盖新教材必修一必修二选必一选必二选必三|看完视频记得刷题练习', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/7df3df3fafb2305a21ebdff194524bc4cf25547f.jpg', 'vod_remarks': '1618:37'}, {'vod_id': '117688126996813', 'vod_name': '【2027高三数学一轮复习】 高三数学础课 0基础 | 高中数学一轮复习 全网最新最全 高中数学课 全套系统课程干货', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/2d7781b250d86e7a8c1c4cfc11e4e1c3b2ad6d64.jpg', 'vod_remarks': '6892:11'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]高中课堂'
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
