"""无损音乐 flac.music.hi.cn 公开ajax.php：act=search/getUrl（酷我平台），mp3/flac直链。自写。"""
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
    NAME=""; CLASSES=[("夜曲","夜曲"),("江南","江南"),("光年之外","光年之外"),("起风了","起风了"),("十年","十年"),("演员","演员"),("成都","成都"),("平凡之路","平凡之路")]; SNAPSHOT=[]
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
HOST="https://flac.music.hi.cn"; REF=HOST+"/"
class Spider(_Base):
    NAME="[音乐]无损音乐"
    CLASSES=[("热歌","热歌"),("周杰伦","周杰伦"),("林俊杰","林俊杰"),("邓紫棋","邓紫棋"),("经典老歌","经典老歌"),("抖音热歌","抖音热歌"),("纯音乐","纯音乐"),("粤语","粤语")]
    SNAPSHOT=[{'vod_id': '{"id": "443391658", "time": 1797783317, "sign": "2627f24b934913a113410654de81ee9a", "name": "晴天 (深情版)", "artist": "Lucky小爱", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s37/76/3967654023.jpg"}', 'vod_name': '晴天 (深情版)', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s37/76/3967654023.jpg', 'vod_remarks': 'Lucky小爱'}, {'vod_id': '{"id": "539121879", "time": 1797783317, "sign": "15aa85423150531cf8f0bb5c8a936674", "name": "晴天", "artist": "何老希", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s95/90/4022323467.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s95/90/4022323467.jpg', 'vod_remarks': '何老希'}, {'vod_id': '{"id": "665158562", "time": 1797783317, "sign": "a5cac58530eb8a3fb1678496d709ac90", "name": "晴天（超盛大弦乐)", "artist": "Jerry音乐站", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s33/95/2377393253.jpg"}', 'vod_name': '晴天（超盛大弦乐)', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s33/95/2377393253.jpg', 'vod_remarks': 'Jerry音乐站'}, {'vod_id': '{"id": "456593448", "time": 1797783317, "sign": "2169393b154a2fa95142a8f6de05a4f3", "name": "像晴天像雨天-电视剧《难哄》心动曲", "artist": "汪苏泷", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s38/21/3966098545.jpg"}', 'vod_name': '像晴天像雨天-电视剧《难哄》心动曲', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s38/21/3966098545.jpg', 'vod_remarks': '汪苏泷'}, {'vod_id': '{"id": "78932517", "time": 1797783317, "sign": "3dfe9b09313167bce7ddec1b7de5f7c4", "name": "晴天", "artist": "蓝心羽", "pic": "https://img1.kuwo.cn/star/starheads/120/s4s88/11/575776886.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/starheads/120/s4s88/11/575776886.jpg', 'vod_remarks': '蓝心羽'}, {'vod_id': '{"id": "549871808", "time": 1797783317, "sign": "0f057e011df2170982764fa4ba2763f8", "name": "晴天", "artist": "ProdbyMend", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s69/65/3704378097.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s69/65/3704378097.jpg', 'vod_remarks': 'ProdbyMend'}, {'vod_id': '{"id": "6239986", "time": 1797783317, "sign": "dcd606b80ffc22d315f8e7ee1e104bbd", "name": "晴天", "artist": "刘瑞琦", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s23/43/135849307.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s23/43/135849307.jpg', 'vod_remarks': '刘瑞琦'}, {'vod_id': '{"id": "200402404", "time": 1797783317, "sign": "656b8e7a37c2e71a52dd34b7ca8a4b02", "name": "晴天", "artist": "梅菜扣肉肉", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s44/9/2337503647.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s44/9/2337503647.jpg', 'vod_remarks': '梅菜扣肉肉'}, {'vod_id': '{"id": "661993130", "time": 1797783317, "sign": "688b125f71bb0f7253bae2b45697c2e9", "name": "晴天", "artist": "维也纳碎片", "pic": "https://img1.kuwo.cn/star/starheads/120/s4s32/17/1019052026.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/starheads/120/s4s32/17/1019052026.jpg', 'vod_remarks': '维也纳碎片'}, {'vod_id': '{"id": "366185327", "time": 1797783317, "sign": "75d5f36ea848e84f6d83be3cdd1561bc", "name": "稻香+简单爱+甜甜的+花海+珊瑚海+爱的飞行日记+阳光宅男+她的睫毛+晴天+七里香+一路向北+最长的电影+最伟大的作品+夜的第七章+兰亭序+烟花易冷+千里之外+红尘客栈+青花瓷", "artist": "浅影阿&九三", "pic": "https://img1.kuwo.cn/star/starheads/120/1/66/1498570493.jpg"}', 'vod_name': '稻香+简单爱+甜甜的+花海+珊瑚海+爱的飞行日记+阳光宅男+她的睫毛+晴天+七里香+一路向北+最长的电影+最伟大的作品+夜的第七章+兰亭序+烟花易冷+千里之外+红尘客栈+青花瓷', 'vod_pic': 'https://img1.kuwo.cn/star/starheads/120/1/66/1498570493.jpg', 'vod_remarks': '浅影阿&九三'}, {'vod_id': '{"id": "682943867", "time": 1797783317, "sign": "9ec0de44281c491903f5d4c3173b5b46", "name": "晴天（男女合唱R&B版）", "artist": "薇薇vivi", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s43/52/3943363829.jpg"}', 'vod_name': '晴天（男女合唱R&B版）', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s43/52/3943363829.jpg', 'vod_remarks': '薇薇vivi'}, {'vod_id': '{"id": "220585439", "time": 1797783317, "sign": "fa0ac5ec18143a2dfea2ac81d1ac522b", "name": "晴天", "artist": "昼夜", "pic": "https://img1.kuwo.cn/star/albumcover/120/s4s94/5/1028898158.jpg"}', 'vod_name': '晴天', 'vod_pic': 'https://img1.kuwo.cn/star/albumcover/120/s4s94/5/1028898158.jpg', 'vod_remarks': '昼夜'}]
    def _search(self,key,pg=1):
        data=urllib.parse.urlencode({"platform":"kuwo","keyword":key,"page":pg,"size":20}).encode()
        d={}
        for _i in range(3):
            d=_json(HOST+"/ajax.php?act=search",5,REF,data)
            if d.get("code")==0 and (d.get("data") or {}).get("list"): break
        if d.get("code")!=0: raise Exception(d.get("msg") or "search fail")
        out=[]
        for x in (d.get("data") or {}).get("list") or []:
            vid=json.dumps({"id":x.get("id"),"time":x.get("time"),"sign":x.get("sign"),"name":x.get("name"),"artist":x.get("artist"),"pic":x.get("pic_url","")},ensure_ascii=False)
            out.append({"vod_id":vid,"vod_name":_clean(x.get("name")),"vod_pic":x.get("pic_url") or "","vod_remarks":_clean(x.get("artist") or "")})
        return out
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            lst=self._search(str(tid or "热歌"),pg)
            return _page(lst or [_err("接口返回空/稍后重试")],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            lst=self._search(str(key or ""),pg)
            return _page(lst or [_err("无搜索结果")],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try: m=json.loads(vid)
        except Exception: m={}
        ep1=urllib.parse.quote(json.dumps(dict(m,fmt="mp3",br="320"),ensure_ascii=False))
        ep2=urllib.parse.quote(json.dumps(dict(m,fmt="flac",br="2000"),ensure_ascii=False))
        return {"list":[{"vod_id":vid,"vod_name":m.get("name") or "歌曲","vod_pic":m.get("pic") or "","vod_remarks":m.get("artist") or "","vod_play_from":"无损","vod_play_url":"MP3 320$"+ep1+"#FLAC无损$"+ep2}]}
    def playerContent(self,flag,ids,vipFlags=None):
        v=self._ids(ids)
        try:
            m=json.loads(urllib.parse.unquote(v))
            data=urllib.parse.urlencode({"platform":"kuwo","songid":m.get("id"),"format":m.get("fmt","mp3"),"bitrate":m.get("br","320"),"time":m.get("time"),"sign":m.get("sign")}).encode()
            d=_json(HOST+"/ajax.php?act=getUrl",12,REF,data)
            url=(d.get("data") or {}).get("url")
            if url: return {"parse":0,"jx":0,"url":url,"header":{"User-Agent":UA,"Referer":REF}}
        except Exception: pass
        return {"parse":1,"jx":1,"url":REF,"header":{"User-Agent":UA,"Referer":REF}}
