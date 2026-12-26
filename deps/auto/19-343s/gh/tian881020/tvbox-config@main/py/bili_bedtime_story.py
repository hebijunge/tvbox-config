# -*- coding: utf-8 -*-
# [小说]哔哩睡前故事 自写源（公开接口，单文件 Spider；嗷呜仓同类站无公开ext，以公开等价源替代，不冒充原站）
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
CATS=[('睡前故事', '睡前故事'), ('儿童睡前故事', '儿童故事'), ('成语故事', '成语故事'), ('民间故事', '民间故事')]
SNAPSHOT=[{'vod_id': '116441714002919', 'vod_name': '宝宝睡前故事', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/869a237616fc7f730ca59acae93b2ad7d3926480.jpg', 'vod_remarks': '318:4'}, {'vod_id': '392775736', 'vod_name': '【睡前故事】格林童话合集——温柔男声版（持续更新）', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/1d6ee7a0eb8ed8f51b603a85c354558f0cf3279f.png', 'vod_remarks': '252:18'}, {'vod_id': '117796155429139', 'vod_name': '一口气看完（十三个完结文小故事）来点电子榨菜吧，', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/3ea1c72d1dce6052f889655f1d555af988546a19.jpg', 'vod_remarks': '240:46'}, {'vod_id': '117812714545028', 'vod_name': '辽东雪夜：辽朝大雪封山的几日｜沉浸式古代生活故事｜睡前故事·助眠陪伴', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/5cf5ff8ec85e4ec2649f759edf2c78427fdd7bb7.jpg', 'vod_remarks': '42:4'}, {'vod_id': '807098119', 'vod_name': '睡前童话故事系列：经典童话故事–亲子时间Chinese Fairy Tales', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/2f9c594d679a8ffe801592767f03f21894522eef.jpg', 'vod_remarks': '146:58'}, {'vod_id': '117720590851859', 'vod_name': '【睡前故事】 《请吃半饱》（每日更新)', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/df02ccfd376d1c0479aa4af493967400903c391b.jpg', 'vod_remarks': '17:0'}, {'vod_id': '466478619', 'vod_name': '杨哥严选全网最棒《睡前故事合集①》（50集完整版）胆小勿进', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/9085add3c10d4337e78948837f31d44849402ada.jpg', 'vod_remarks': '813:29'}, {'vod_id': '481841241', 'vod_name': '【睡前故事】安徒生童话合集——温柔男声版（已完结）', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/e047ab25aaa563c91b90811406edb34340b3e280.png', 'vod_remarks': '552:52'}]
class Spider(_Base):
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[小说]哔哩睡前故事'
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
