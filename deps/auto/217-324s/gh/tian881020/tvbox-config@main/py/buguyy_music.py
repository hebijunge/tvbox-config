"""布谷音乐 buguyy.top 公开API：newlist/hotlist/random/search/geturl，mp3直链。自写。"""
# -*- coding: utf-8 -*-
import json, re, ssl, urllib.request, urllib.parse, html as _html
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
_CTX=ssl._create_unverified_context()
try: _CTX.set_alpn_protocols(["http/1.1"])
except Exception: pass
def _req(url,timeout=5,ref="",data=None):
    h={"User-Agent":UA,"Accept":"*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    if ref: h["Referer"]=ref
    if data is not None: h["Content-Type"]="application/x-www-form-urlencoded;charset=UTF-8"
    last=None; best=b""; final=url
    for _try in range(3):
        try:
            req=urllib.request.Request(url,data=data,headers=h)
            with urllib.request.urlopen(req,timeout=timeout,context=_CTX) as r:
                final=r.geturl()
                try: d=r.read()
                except Exception as e: d=getattr(e,"partial",b"") or b""
                if len(d)>len(best): best=d
                if d: return d.decode("utf-8","ignore"),final
        except Exception as e:
            last=e; part=getattr(e,"partial",None) or b""
            if len(part)>len(best): best=part
    if best: return best.decode("utf-8","ignore"),final
    raise last or Exception("empty response")
def _get(url,timeout=5,ref=""): return _req(url,timeout,ref)
def _json(url,timeout=5,ref="",data=None):
    last=None
    for _i in range(3):
        t,_=_req(url,timeout,ref,data)
        try: return json.loads(t)
        except Exception as e: last=e
    raise last
def _clean(s): return _html.unescape(re.sub(r"<[^>]+>","",str(s or ""))).strip()
def _err(reason):
    return {"vod_id":"__err__","vod_name":"⚠ 加载失败："+str(reason)[:80],"vod_pic":"","vod_remarks":"请稍后重试/换网络"}
def _page(lst,pg=1,pc=1):
    return {"page":int(pg or 1),"pagecount":int(pc or 1),"limit":len(lst),"total":len(lst),"list":lst}
class _Base:
    NAME=""; CLASSES=[]; SNAPSHOT=[]
    def getName(self): return self.NAME
    def init(self,extend=""): pass
    def getDependence(self): return []
    def homeContent(self,filter=None):
        return {"class":[{"type_id":str(a),"type_name":b} for a,b in self.CLASSES],"filters":{}}
    def homeVideoContent(self): return {"list":list(self.SNAPSHOT)}
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|flac)(\?|$)",str(url or ""),re.I))
    def localProxy(self,param=None): return [404,"text/plain",b"no proxy",{}]
    def action(self,a=""): return ""
    def destroy(self): pass
    def _ids(self,ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")
HOST="https://www.buguyy.top"; REF=HOST+"/"
class Spider(_Base):
    NAME="[音乐]布谷音乐"
    CLASSES=[("newlist","最新"),("hotlist","人气"),("random","精选")]
    SNAPSHOT=[{'vod_id': 'MTExNjEwNjU=', 'vod_name': 'Loving， Leaving', 'vod_pic': 'https://img3.kuwo.cn/star/albumcover/500/s4s37/40/569734521.jpg', 'vod_remarks': 'Tindersticks'}, {'vod_id': 'MTExNjE3NjA=', 'vod_name': '一吻天荒', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/500/s4s87/66/1646636459.jpg', 'vod_remarks': '萨吉'}, {'vod_id': 'MTExNjE3NjE=', 'vod_name': '听见日子翻页声', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/500/s4s87/66/1646636459.jpg', 'vod_remarks': '宿羽阳'}, {'vod_id': 'MTExNjE5MDE=', 'vod_name': '隔世诺', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/500/s4s87/66/1646636459.jpg', 'vod_remarks': '叶炫清&李琦'}, {'vod_id': 'MTExNjMyMTg=', 'vod_name': '契', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/500/s4s87/66/1646636459.jpg', 'vod_remarks': '黄霄雲'}, {'vod_id': 'MTExNjE5MzY=', 'vod_name': '值得', 'vod_pic': 'https://img2.kuwo.cn/star/albumcover/500/s4s83/44/859126626.jpg', 'vod_remarks': '李佩玲'}, {'vod_id': 'MTExNjM0NjI=', 'vod_name': '挥手', 'vod_pic': 'https://img2.kuwo.cn/star/albumcover/500/s4s83/44/859126626.jpg', 'vod_remarks': '小阿七'}, {'vod_id': 'MTExNjI3MDg=', 'vod_name': '后来才懂', 'vod_pic': 'https://img2.kuwo.cn/star/albumcover/500/s4s83/44/859126626.jpg', 'vod_remarks': '希林娜依高'}, {'vod_id': 'MTExNjI5MzI=', 'vod_name': '别轻易爱上我', 'vod_pic': 'https://img2.kuwo.cn/star/albumcover/500/s4s83/44/859126626.jpg', 'vod_remarks': '黄子弘凡'}, {'vod_id': 'MTExNjE3Nzg=', 'vod_name': '是否也一样', 'vod_pic': 'https://img3.kuwo.cn/star/albumcover/500/s4s20/27/1157499679.jpg', 'vod_remarks': '宋茜'}, {'vod_id': 'MTExNjE5Mzc=', 'vod_name': '劲草', 'vod_pic': 'https://img3.kuwo.cn/star/albumcover/500/s4s20/27/1157499679.jpg', 'vod_remarks': '黄子弘凡'}, {'vod_id': 'MTExNjMyMjA=', 'vod_name': '疾风', 'vod_pic': 'https://img3.kuwo.cn/star/albumcover/500/s4s20/27/1157499679.jpg', 'vod_remarks': '宝石Gem&莲花'}]
    def _v(self,x):
        return {"vod_id":str(x.get("id") or ""),"vod_name":_clean(x.get("title")),"vod_pic":x.get("picurl") or "","vod_remarks":_clean(x.get("singer") or "")}
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            d=_json(HOST+"/api/"+str(tid or "newlist"),5,REF)
            lst=[self._v(x) for x in d.get("data") or [] if x.get("id")]
            return _page(lst or [_err("接口返回空")],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            d=_json(HOST+"/api/search?keyword="+urllib.parse.quote(str(key or "")),5,REF)
            lst=[self._v(x) for x in d.get("data") or [] if x.get("id")]
            return _page(lst or [_err("无搜索结果")],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        name=next((x["vod_name"] for x in self.SNAPSHOT if x["vod_id"]==vid),"歌曲")
        pic=next((x["vod_pic"] for x in self.SNAPSHOT if x["vod_id"]==vid),"")
        return {"list":[{"vod_id":vid,"vod_name":name,"vod_pic":pic,"vod_play_from":"布谷","vod_play_url":"播放$"+vid}]}
    def playerContent(self,flag,ids,vipFlags=None):
        vid=self._ids(ids)
        try:
            d=_json(HOST+"/api/geturl?id="+urllib.parse.quote(vid),12,REF)
            if d.get("success") and d.get("url"):
                return {"parse":0,"jx":0,"url":d["url"],"header":{"User-Agent":UA,"Referer":REF}}
        except Exception: pass
        return {"parse":1,"jx":1,"url":REF,"header":{"User-Agent":UA,"Referer":REF}}
