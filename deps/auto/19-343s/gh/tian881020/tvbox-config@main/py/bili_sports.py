# -*- coding: utf-8 -*-
# [影视]哔哩体育 自写源（公开接口，单文件 Spider；嗷呜仓同类站无公开ext，以公开等价源替代，不冒充原站）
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
CATS=[('足球比赛集锦', '足球'), ('NBA集锦', 'NBA'), ('CBA集锦', 'CBA'), ('乒乓球比赛', '乒乓球'), ('羽毛球比赛', '羽毛球'), ('综合格斗', '格斗')]
SNAPSHOT=[{'vod_id': '117809124220706', 'vod_name': '【实况足球手游】当你的对手叫作“专业捕鼠队”', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/b19e09ee46cb6f0ea2cf53a6f9883f02befc9412.jpg', 'vod_remarks': '2:32'}, {'vod_id': '117813637350478', 'vod_name': '261124-261216 足球集锦', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/1a5bbd066254317aea3e0952b3bab283279538be.jpg', 'vod_remarks': '3:19'}, {'vod_id': '117817345052719', 'vod_name': '2026年12月19日足球集锦', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/4911c442bbf924424fbe116533f503ee7b898c3f.jpg', 'vod_remarks': '7:26'}, {'vod_id': '117815902275886', 'vod_name': '35个离谱到像编的足球瞬间，看完直呼不可能', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/6e5f1cc10a653ce2917a1d2c23ff96647fff5050.png', 'vod_remarks': '11:12'}, {'vod_id': '117814476145838', 'vod_name': '哈兰德梅开二度！曼城2比1赫尔城！哈兰德面对26队全进球！', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/7b88aca59bd4ca1b17934b6bb240525f153b3405.jpg', 'vod_remarks': '5:47'}, {'vod_id': '117676668093905', 'vod_name': '燃到爆！足球史上最震撼的80个瞬间全收录', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/242d0829bd239a6a97cac64089ff40255d052255.png', 'vod_remarks': '30:43'}, {'vod_id': '117817747839308', 'vod_name': '还是踢8号位舒服吧', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/0f11cde67ede6bdf0c5c9cfc3560c5808171836c.jpg', 'vod_remarks': '8:19'}, {'vod_id': '117759782428115', 'vod_name': '【赵vv解说】欧冠第6轮 阿森纳2-4皇家马德里 何时才能取胜？！', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/977077170dae308a92d9dba00a73dd824e1f778b.jpg', 'vod_remarks': '8:57'}]
class Spider(_Base):
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]哔哩体育'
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
