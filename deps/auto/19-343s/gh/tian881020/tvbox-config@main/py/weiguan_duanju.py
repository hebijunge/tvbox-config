# -*- coding: utf-8 -*-
# [影视]围观短剧 自写源（2026-12-20 重试C组：公开免登录接口 B站短剧，单文件Spider五接口）
# 原站说明见同目录清单.md；未搬原仓代码/品牌/密钥。首页快照、移动UA、超时(5,12)、失败显示原因。
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
NAME='[影视]围观短剧'
SRC='B站短剧'
CATS=[('短剧 全集', '热门短剧'), ('都市逆袭短剧', '都市逆袭'), ('甜宠短剧', '甜宠言情'), ('总裁短剧', '霸道总裁'), ('战神短剧', '战神归来'), ('古装短剧', '古装宫斗')]
SNAPSHOT=[{'vod_id': '116032886932205', 'vod_name': '【ai短剧】末日寒潮我有移动堡垒我怕谁（全50集）', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/a09bb48bf7b7881f7dd89923641d1c64356ead2b.jpg', 'vod_remarks': 'B站短剧·北岛seaof'}, {'vod_id': '117795719224874', 'vod_name': '【已完结】新婚夜，世子居然选了花魁，第二日我果断退婚', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/763fb8386add37fb78d918a22beee77afb1156de.jpg', 'vod_remarks': 'B站短剧·Ai剧情社'}, {'vod_id': '117661266680218', 'vod_name': '野果短剧《来自姐姐的启蒙》姐弟找到一本叫禁忌之恋的图册, 姐姐提议要试一试..', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/4a3660ec832d81cb27bbf10aa203dfdaef2002b2.jpg', 'vod_remarks': 'B站短剧·rnp5945'}, {'vod_id': '117503996985385', 'vod_name': '横店微短剧之夜2026-10-25', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/f41467f6642355fcd1ee8397702a82bd12ac3b58.jpg', 'vod_remarks': 'B站短剧·祖库里尼2号机'}, {'vod_id': '117811657578322', 'vod_name': '喝彩，最近网络很火的AI短剧。视频来源于网络，如有侵权告知删除。', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/50b032de3af5a50fced090f4ec397446f869b8c5.jpg', 'vod_remarks': 'B站短剧·刚蛋留声机'}, {'vod_id': '117613669647737', 'vod_name': '【已完结】顾家老祖跪着求来的福气，可惜他的子孙们不知道珍惜', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/90d658177c37e95259e3d2fa5e00247d2d69c30a.jpg', 'vod_remarks': 'B站短剧·AI漫剧我来了'}, {'vod_id': '117533021570701', 'vod_name': '【抢先看】刚穿进必死恐怖副本血月降临！娇气大小姐以为死定了，回头一看全是熟人？', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/0df46793c39fc247ef068d831c17b6d3f77c61af.jpg', 'vod_remarks': 'B站短剧·㜦顩追剧'}, {'vod_id': '116947211523609', 'vod_name': '【完结短剧】《神瞳归来：一眼看破千年古董》', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/ec425a0f670c536944fc596dc60ca6d8e00af81f.jpg', 'vod_remarks': 'B站短剧·小右影视'}, {'vod_id': '117818519461681', 'vod_name': '【已完结】我从来不会委屈自己，只要发现情况不对，我就收拾包包跑路', 'vod_pic': 'https://i1.hdslb.com/bfs/archive/539b77bbac4699d0d072fe127783dac9e00c6cf4.jpg', 'vod_remarks': 'B站短剧·Ai剧情社'}, {'vod_id': '117469553366936', 'vod_name': '好心在雨夜救下被恶霸欺负的卖火机姑娘，刚做完笔录她却紧抓木盒不让我走', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/307d75cb8221313fcda310745b07dbce8241fe72.jpg', 'vod_remarks': 'B站短剧·嘻瓜漫馆'}, {'vod_id': '117745186445356', 'vod_name': '微短剧《我的憨憨学长》| NO.13 巴适得很', 'vod_pic': 'https://i0.hdslb.com/bfs/archive/60b0972dcf130d98da9ccac71d0cf085a81c9062.jpg', 'vod_remarks': 'B站短剧·一只富贵sp'}, {'vod_id': '117726999743293', 'vod_name': '央视《新闻1+1》谈“微短剧治理”：我们防的不是微短剧，而是价值偏差和隐性伤害', 'vod_pic': 'https://i2.hdslb.com/bfs/archive/a73de2715fca11f43bf2cb6a8823ddadc61aaccb.jpg', 'vod_remarks': 'B站短剧·视听新时代'}]
class Spider:
    def __init__(self): self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return NAME
    def getDependence(self): return []
    def init(self,extend=""): pass
    def destroy(self): pass
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|aac|flv)(\?|$)",url or "",re.I))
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
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":SRC,"vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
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
        r=self._get("https://api.bilibili.com/x/web-interface/search/all/v2","https://search.bilibili.com/",
                    {"keyword":kw,"page":int(pg)})
        d=r.json()
        if d.get("code")!=0: raise RuntimeError("搜索code=%s（风控稍后重试）"%d.get("code"))
        items=[]
        for sec in (d.get("data") or {}).get("result",[]):
            if sec.get("result_type")!="video": continue
            for v in sec.get("data",[]):
                pic=v.get("pic",""); pic="https:"+pic if pic.startswith("//") else pic
                items.append({"vod_id":str(v.get("aid")),"vod_name":re.sub(r"<[^>]+>","",v.get("title",""))[:60],
                              "vod_pic":pic,"vod_remarks":"%s·%s"%(SRC,v.get("author",""))})
        return items
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            items=self._search(str(tid),pg)
            if not items: raise RuntimeError("分类无结果")
            return self._page(items[:30],pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=self._search(str(key)+" 短剧",pg)
            if not items: raise RuntimeError("未找到「%s」"%key)
            return self._page(items[:30],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        aid=self._id(ids)
        try:
            r=self._get("https://api.bilibili.com/x/player/pagelist","https://www.bilibili.com/",{"aid":aid})
            eps=[(re.sub(r"[$#]"," ",p.get("part") or "第%s集"%(i+1))[:60],"%s|%s"%(aid,p.get("cid")))
                 for i,p in enumerate(r.json().get("data") or [])]
            if not eps: raise RuntimeError("无分P列表")
            c=self._cache.get(aid,{})
            return self._detail(aid,c.get("vod_name",""),c.get("vod_pic",""),eps[:200])
        except Exception as e:
            return self._detail(aid,"加载失败","",[("失败原因","error")],str(e)[:200])
    def playerContent(self,flag,ids,vipFlags=None):
        pid=self._id(ids)
        try:
            aid,cid=pid.split("|",1)
            for qn in (64,32,16):
                r=self._get("https://api.bilibili.com/x/player/playurl","https://www.bilibili.com/",
                            {"avid":aid,"cid":cid,"qn":qn,"fnval":1,"platform":"html5"})
                d=r.json(); durl=(d.get("data") or {}).get("durl") or []
                if durl: return self._play(durl[0].get("url",""),"https://www.bilibili.com/")
            raise RuntimeError("playurl无直链 code=%s"%d.get("code"))
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
