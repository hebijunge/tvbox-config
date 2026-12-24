# -*- coding: utf-8 -*-
# [小说]博看听书 自写源（2026-12-20 重试C组：公开免登录接口 网易云人文听书，单文件Spider五接口）
# 原站说明见同目录清单.md；未搬原仓代码/品牌/密钥。首页快照、移动UA、超时(5,12)、失败显示原因。
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
NAME='[小说]博看听书'
SRC='网易云人文听书'
CATS=[(3080098, '人文历史'), (3148096, '文学出版'), (11, '知识'), (3088098, '相声曲艺')]
SNAPSHOT=[{'vod_id': '346617120', 'vod_name': '任志宏诵读经典', 'vod_pic': 'https://p2.music.126.net/n2UvFEqYIje9nuFn1YgLkA==/109951164599778115.jpg', 'vod_remarks': '网易云人文听书·108集'}, {'vod_id': '6102004', 'vod_name': '名家散文', 'vod_pic': 'https://p2.music.126.net/GPQDKae--hg-nbjplZ9bDw==/109951173682739355.jpg', 'vod_remarks': '网易云人文听书·3979集'}, {'vod_id': '526555635', 'vod_name': '听歌学英语', 'vod_pic': 'https://p2.music.126.net/GrkOuYwhTq4zUqcN6rSNlg==/109951168090275912.jpg', 'vod_remarks': '网易云人文听书·101集'}, {'vod_id': '527377695', 'vod_name': '杨亮背词攻略', 'vod_pic': 'https://p2.music.126.net/-oYAM4ARJZajiSrpxjXwlQ==/109951163388778951.jpg', 'vod_remarks': '网易云人文听书·102集'}, {'vod_id': '527180602', 'vod_name': '六神磊磊的唐诗课', 'vod_pic': 'https://p2.music.126.net/V2gIaWyMblQq_QyRehMjKA==/109951163324137633.jpg', 'vod_remarks': '网易云人文听书·68集'}, {'vod_id': '349391135', 'vod_name': '英语口语每日养成 @葫芦语言', 'vod_pic': 'https://p1.music.126.net/Frl5up2zDXcez-9jyx-U1g==/109951164325370586.jpg', 'vod_remarks': '网易云人文听书·2432集'}, {'vod_id': '792063372', 'vod_name': '一席英语·老外来了', 'vod_pic': 'https://p1.music.126.net/GiPb73xEcdJ1xlW5tTkvHw==/109951163954961074.jpg', 'vod_remarks': '网易云人文听书·535集'}, {'vod_id': '791663377', 'vod_name': '课间闲聊', 'vod_pic': 'https://p1.music.126.net/QkuysfcxGOIXLUXWFRCayw==/109951165392395687.jpg', 'vod_remarks': '网易云人文听书·96集'}, {'vod_id': '342547101', 'vod_name': '晚安日语', 'vod_pic': 'https://p1.music.126.net/5Y462pdCbJ5sZ1XPYdP4Tw==/18618030393943528.jpg', 'vod_remarks': '网易云人文听书·685集'}, {'vod_id': '6623011', 'vod_name': '早安英文', 'vod_pic': 'https://p1.music.126.net/Ap5EaxnqFWfYnOAtJ2wb8g==/109951163922829798.jpg', 'vod_remarks': '网易云人文听书·3838集'}, {'vod_id': '259020', 'vod_name': '英语美文朗读', 'vod_pic': 'https://p2.music.126.net/wwEMwO-YIVD9qoBAkSndgQ==/1422768054051074.jpg', 'vod_remarks': '网易云人文听书·570集'}, {'vod_id': '735001', 'vod_name': '北京外语广播王牌教学', 'vod_pic': 'https://p2.music.126.net/h4ik4m7lhWtjP7U-38IeNw==/109951163620832503.jpg', 'vod_remarks': '网易云人文听书·1576集'}]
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
