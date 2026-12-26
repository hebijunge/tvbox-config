# -*- coding: utf-8 -*-
# [小说]堇夏听书 自写源（2026-12-20 重试C组：公开免登录接口 网易云有声书，单文件Spider五接口）
# 原站说明见同目录清单.md；未搬原仓代码/品牌/密钥。首页快照、移动UA、超时(5,12)、失败显示原因。
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
NAME='[小说]堇夏听书'
SRC='网易云有声书'
CATS=[(10001, '有声书'), (3080097, '故事'), (3088097, '广播剧'), (3081098, '其他')]
SNAPSHOT=[{'vod_id': '795072566', 'vod_name': '《孤军》（试听版）', 'vod_pic': 'https://p1.music.126.net/3V7SfNz7ccEoBilHDs2rfQ==/109951165285172350.jpg', 'vod_remarks': '网易云有声书·70集'}, {'vod_id': '795084390', 'vod_name': '《活人纸扎店》（试听版）', 'vod_pic': 'https://p1.music.126.net/oW0qXBIQhFceMiPlO_gpVA==/109951165271007707.jpg', 'vod_remarks': '网易云有声书·70集'}, {'vod_id': '340476079', 'vod_name': '大凯故事会：奇闻怪谈、鬼故事、恐怖故事', 'vod_pic': 'https://p1.music.126.net/eJLRtOBZlWKLVG59Bb_33Q==/109951164907318746.jpg', 'vod_remarks': '网易云有声书·5482集'}, {'vod_id': '332412050', 'vod_name': '你的孤独虽败犹荣', 'vod_pic': 'https://p1.music.126.net/4T7PILzXMMfgnhhWxIql7g==/18741175696957239.jpg', 'vod_remarks': '网易云有声书·329集'}, {'vod_id': '526851643', 'vod_name': 'BBC 6 Minutes English BBC六分钟', 'vod_pic': 'https://p1.music.126.net/p8sPd9wkQjmud6WsW7X0Jg==/109951163208377050.jpg', 'vod_remarks': '网易云有声书·259集'}, {'vod_id': '333061068', 'vod_name': 'Le Petit Prince', 'vod_pic': 'https://p1.music.126.net/hLZ7UMClj3vnfU7VeT36-A==/109951164136328438.jpg', 'vod_remarks': '网易云有声书·93集'}, {'vod_id': '73002', 'vod_name': '哈喽怪谈-悬疑音乐广播剧', 'vod_pic': 'https://p2.music.126.net/ddxLpwtSv-qvQ5HWloTYuw==/109951164386838437.jpg', 'vod_remarks': '网易云有声书·1274集'}, {'vod_id': '350775092', 'vod_name': '《万历十五年》和我的其他作品', 'vod_pic': 'https://p2.music.126.net/IjbQYDsqwbUwh86s2TDSdQ==/19111711114489621.jpg', 'vod_remarks': '网易云有声书·2302集'}, {'vod_id': '526398595', 'vod_name': '《一千零一夜全集》', 'vod_pic': 'https://p2.music.126.net/IhStXJ9oDSsGydaggr2VuA==/109951163865250912.jpg', 'vod_remarks': '网易云有声书·223集'}, {'vod_id': '346210065', 'vod_name': '六朝事纪', 'vod_pic': 'https://p2.music.126.net/mm4fdSx-Y_ocoLbwBQWDSA==/18733479115710520.jpg', 'vod_remarks': '网易云有声书·47集'}, {'vod_id': '349619054', 'vod_name': '东北农村诡异故事', 'vod_pic': 'https://p2.music.126.net/0zjEHc6Uc695MDeVv4iBrw==/18875316114132177.jpg', 'vod_remarks': '网易云有声书·105集'}, {'vod_id': '1208056', 'vod_name': '十四桥广播剧社', 'vod_pic': 'https://p2.music.126.net/KmEUFkVHGqhRUwm_hqp40w==/7892294464903002.jpg', 'vod_remarks': '网易云有声书·120集'}]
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

    def _radios(self,rows):
        return [{"vod_id":str(x["id"]),"vod_name":(x.get("name") or "")[:60],"vod_pic":x.get("picUrl") or "",
                 "vod_remarks":"%s·%s集"%(SRC,x.get("programCount",""))} for x in rows if x.get("id")]
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            r=self._get("https://music.163.com/api/djradio/hot","https://music.163.com/",
                        {"cateId":tid,"limit":30,"offset":(int(pg)-1)*30})
            items=self._radios(r.json().get("djRadios") or [])
            if not items: raise RuntimeError("分类无电台")
            return self._page(items,pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[];seen=set()
            for cid,_name in CATS:
                try:
                    r=self._get("https://music.163.com/api/djradio/hot","https://music.163.com/",
                                {"cateId":cid,"limit":100,"offset":0})
                    for i in self._radios(r.json().get("djRadios") or []):
                        if str(key) in i["vod_name"] and i["vod_id"] not in seen:
                            seen.add(i["vod_id"]); items.append(i)
                except Exception: pass
            if not items: raise RuntimeError("分类扫描未找到「%s」（站内搜索接口已加密）"%key)
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        rid=self._id(ids)
        try:
            r=self._get("https://music.163.com/api/dj/program/byradio","https://music.163.com/",
                        {"radioId":rid,"limit":100,"offset":0,"asc":"true"})
            eps=[]
            for p in r.json().get("programs") or []:
                sid=(p.get("mainSong") or {}).get("id")
                if sid: eps.append((re.sub(r"[$#]"," ",p.get("name") or "")[:60],str(sid)))
            if not eps: raise RuntimeError("电台无节目（可能付费/下架）")
            c=self._cache.get(rid,{})
            return self._detail(rid,c.get("vod_name",""),c.get("vod_pic",""),eps)
        except Exception as e:
            return self._detail(rid,"加载失败","",[("失败原因","error")],str(e)[:200])
    def playerContent(self,flag,ids,vipFlags=None):
        sid=self._id(ids)
        try:
            r=self._get("https://music.163.com/api/song/enhance/player/url","https://music.163.com/",
                        {"ids":"[%s]"%sid,"br":128000})
            rows=r.json().get("data") or []
            url=rows[0].get("url") if rows else ""
            if not url: raise RuntimeError("无音频地址（可能付费/版权）")
            return self._play(url,"https://music.163.com/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
