# -*- coding: utf-8 -*-
# [影视]飞球体育 自写源（2026-12-20 重试C组：公开免登录接口 B站赛事直播·篮球，单文件Spider五接口）
# 原站说明见同目录清单.md；未搬原仓代码/品牌/密钥。首页快照、移动UA、超时(5,12)、失败显示原因。
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
NAME='[影视]飞球体育'
SRC='B站赛事直播·篮球'
CATS=[('bask563', '篮球直播', 13, 563, ('篮球', 'NBA', 'CBA', '湖人', '勇士', '凯尔特人', '掘金', '骑士', '雄鹿', '快船', '太阳', '独行侠', '尼克斯', '热火', '76人', '森林狼', '雷霆', '火箭', '马刺', '篮网', '公牛')), ('bask628', '篮球聊球', 10, 628, ('篮球', 'NBA', 'CBA', '湖人', '勇士', '凯尔特人', '掘金', '骑士', '雄鹿', '快船', '太阳', '独行侠', '尼克斯', '热火', '76人', '森林狼', '雷霆', '火箭', '马刺', '篮网', '公牛')), ('all563', '赛事综合', 13, 563, None)]
SNAPSHOT=[{'vod_id': 'b:21568619', 'vod_name': '掘金新阵容', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/608d4922f977715edebb27c4cf52f294c0f44e3f.jpg', 'vod_remarks': 'B站赛事直播·篮球·夜观星象的发糕'}, {'vod_id': 'b:32206012', 'vod_name': '弗赖堡VS斯图加特', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/a42a79b535455a7fe12f7fa6db60f43d17f05e45.jpg', 'vod_remarks': 'B站赛事直播·篮球·解说花落'}, {'vod_id': 'b:1968487947', 'vod_name': '巴萨竞技VS卡拉莫查', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/569524e06e73b0be97438756b8316ce80a051efa.jpg', 'vod_remarks': 'B站赛事直播·篮球·Leo-Sana'}, {'vod_id': 'b:1840118317', 'vod_name': '德甲 弗赖堡VS斯图加特', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/2f6c48ca69e938e4a5fc7525827bd454354d703e.jpg', 'vod_remarks': 'B站赛事直播·篮球·亦菲看球啦'}, {'vod_id': 'b:1755257941', 'vod_name': '弗赖堡-斯图加特', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/d17daa5adcb0a7345f3ab227bde614f27fe070a1.jpg', 'vod_remarks': 'B站赛事直播·篮球·阿宽oif'}, {'vod_id': 'b:4889688', 'vod_name': '足球#英超#阿森纳', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/28c698deb5c373b2711336759873c55703b87e67.jpg', 'vod_remarks': 'B站赛事直播·篮球·0豌豆0爱看球'}, {'vod_id': 'b:1941166620', 'vod_name': '走进直播间一起来看足球赛', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/8757a8f85435f88d86408e9d400fac99314ff77f.jpg', 'vod_remarks': 'B站赛事直播·篮球·七七爱聊球'}, {'vod_id': 'b:1753880730', 'vod_name': '弗赖堡VS斯图加特的直播间', 'vod_pic': 'https://s1.hdslb.com/bfs/static/blive/live-assets/common/images/no-cover.png', 'vod_remarks': 'B站赛事直播·篮球·要开心小星'}, {'vod_id': 'b:1970625816', 'vod_name': '【西甲】督战马竞 埃弗顿 斯图加特', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/e380b0d7b2b2e1c57f29db3280407c9894bbc9c8.jpg', 'vod_remarks': 'B站赛事直播·篮球·阿智说球B'}, {'vod_id': 'b:1941168340', 'vod_name': '初来报道，关注一下吧~', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/45dfacba54ccb3b3f5ac0f80b38b33c2980e624a.jpg', 'vod_remarks': 'B站赛事直播·篮球·_Ytuo'}, {'vod_id': 'b:11692124', 'vod_name': '英超-阿森纳vs曼联', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/1366de095bc4e63832f9fac937096870097ca668.jpg', 'vod_remarks': 'B站赛事直播·篮球·热心市民吴先生的猫'}, {'vod_id': 'b:1765290093', 'vod_name': '原来是赛中王来了！', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/9812561a0e460c829a0064f5cf1da6b54550f0c9.jpg', 'vod_remarks': 'B站赛事直播·篮球·杨总侃球777'}]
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

    def _rooms(self,parent,area,pg):
        r=self._get("https://api.live.bilibili.com/room/v3/area/getRoomList","https://live.bilibili.com/",
                    {"platform":"web","parent_area_id":parent,"area_id":area,"sort_type":"online","page":int(pg),"page_size":30})
        d=r.json()
        if d.get("code")!=0: raise RuntimeError("直播列表code=%s"%d.get("code"))
        return d.get("data",{}).get("list",[])
    def _items(self,rooms,kw=None):
        out=[];seen=set()
        for x in rooms:
            if kw and not any(k in (x.get("title","")+x.get("uname","")) for k in kw): continue
            rid=str(x.get("roomid",""))
            if not rid or rid in seen: continue
            seen.add(rid)
            out.append({"vod_id":"b:"+rid,"vod_name":re.sub(r"<[^>]+>","",x.get("title",""))[:60],
                        "vod_pic":x.get("user_cover") or x.get("cover") or "",
                        "vod_remarks":"%s·%s"%(SRC,x.get("uname",""))})
        return out
    def _huya(self,key):
        import urllib.parse
        r=self._get("https://search.cdn.huya.com/?m=Search&do=getSearchContent&q="+urllib.parse.quote(key)+
                    "&uid=0&v=4&typ=-5&livestate=0&rows=20&start=0","https://www.huya.com/")
        docs=((r.json().get("response") or {}).get("1") or {}).get("docs") or []
        out=[]
        for x in docs:
            if not x.get("gameLiveOn") or not x.get("room_id"): continue
            txt=(x.get("live_intro") or "")+(x.get("game_nick") or "")+(x.get("game_name") or "")
            if key not in txt and not (key=="体育" and x.get("game_name")=="体育"): continue
            out.append({"vod_id":"h:"+str(x["room_id"]),
                        "vod_name":(x.get("live_intro") or x.get("game_nick") or "")[:60],
                        "vod_pic":x.get("game_avatarUrl180") or "",
                        "vod_remarks":"虎牙体育·%s"%(x.get("game_nick",""))})
        return out
    _HY={"foot563":"足球","foot628":"足球","bask563":"篮球","bask628":"篮球","all563":"体育",
         "sport628":"体育","game561":"电竞","lol561":"英雄联盟","wz561":"王者荣耀","small563":"斯诺克","small628":"斯诺克"}
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            cat=[c for c in CATS if str(c[0])==str(tid)]
            if not cat: raise RuntimeError("未知分类%s"%tid)
            _,_,parent,area,kw=cat[0]
            items=[]
            try: items=self._items(self._rooms(parent,area,pg),kw)
            except Exception: pass
            if int(pg)==1:
                try: items=self._huya(self._HY.get(str(tid),"体育"))+items
                except Exception: pass
            if not items:
                items=self._items(self._rooms(parent,area,pg))
            if not items: raise RuntimeError("该分类当前无直播间（稍后重试）")
            seen=set(); items=[i for i in items if not (i["vod_id"] in seen or seen.add(i["vod_id"]))]
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[]
            try: items+=self._huya(str(key))
            except Exception: pass
            for parent,area in ((13,563),(10,628),(13,561)):
                try: items+=self._items(self._rooms(parent,area,1))
                except Exception: pass
            items=[i for i in items if str(key) in i["vod_name"] or str(key) in i["vod_remarks"] or i["vod_id"].startswith("h:")]
            if not items: raise RuntimeError("当前直播间未找到「%s」"%key)
            seen=set(); items=[i for i in items if not (i["vod_id"] in seen or seen.add(i["vod_id"]))]
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        rid=self._id(ids); c=self._cache.get(rid,{})
        return self._detail(rid,c.get("vod_name","直播间"+rid),c.get("vod_pic",""),[("直播",rid)],c.get("vod_remarks",""))
    def playerContent(self,flag,ids,vipFlags=None):
        rid=self._id(ids)
        try:
            if rid.startswith("h:"):
                room=rid[2:]
                r=self._get("https://m.huya.com/"+room,"https://www.huya.com/")
                t=r.text.replace("\\u002F","/").replace("\\/","/")
                def fs(k): return re.findall(r'"%s"\s*:\s*"([^"]*)"'%k,t)
                bases=fs("sHlsUrl"); names=fs("sStreamName"); codes=fs("sHlsAntiCode")
                if not bases or not names: raise RuntimeError("虎牙房间无直播流（未开播）")
                base=sorted(bases,key=lambda b:0 if "//hs." in b else 1)[0]
                url="%s/%s.m3u8"%(base,names[0])
                if codes: url+="?"+codes[0]
                return self._play(url,"https://www.huya.com/")
            room=rid[2:] if rid.startswith("b:") else rid
            r=self._get("https://api.live.bilibili.com/room/v1/Room/playUrl","https://live.bilibili.com/"+room,
                        {"cid":room,"platform":"h5","qn":10000})
            d=r.json(); durl=(d.get("data") or {}).get("durl") or []
            if not durl: raise RuntimeError("未开播或无播放流 code=%s"%d.get("code"))
            return self._play(durl[0].get("url",""),"https://live.bilibili.com/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
