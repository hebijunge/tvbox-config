# -*- coding: utf-8 -*-
# [影视]咖啡体育 自写源（2026-12-20 重试C组：公开免登录接口 B站游戏赛事·电竞，单文件Spider五接口）
# 原站说明见同目录清单.md；未搬原仓代码/品牌/密钥。首页快照、移动UA、超时(5,12)、失败显示原因。
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
NAME='[影视]咖啡体育'
SRC='B站游戏赛事·电竞'
CATS=[('game561', '游戏赛事', 13, 561, None), ('lol561', '英雄联盟赛事', 13, 561, ('英雄联盟', 'LPL', 'LCK')), ('wz561', '王者荣耀赛事', 13, 561, ('王者', 'KPL'))]
SNAPSHOT=[{'vod_id': 'b:7734200', 'vod_name': '恭喜GBS获得解说主持杯冠军', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/4ac97f34cea6f3132647ba844ea7538e39675552.jpg', 'vod_remarks': 'B站游戏赛事·电竞·哔哩哔哩英雄联盟赛事'}, {'vod_id': 'b:6650029', 'vod_name': '【重播】2026第五人格秋季赛附加赛D2', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/71e8cf57c5ecbdc9b4fec1bbc4aa2dbd6b15dac3.jpg', 'vod_remarks': 'B站游戏赛事·电竞·第五人格赛事'}, {'vod_id': 'b:21622811', 'vod_name': '2026极限之地CS亚洲公开赛', 'vod_pic': 'https://i0.hdslb.com/bfs/live/7209883829cca6964fe5833fe9e1bf5859d42d56.jpg', 'vod_remarks': 'B站游戏赛事·电竞·CSGO官方赛事'}, {'vod_id': 'b:22908869', 'vod_name': '恭喜IRON获得2026无畏契约解说主持杯冠军！', 'vod_pic': 'https://i0.hdslb.com/bfs/live/8d2824b0ab96507403911e943f37e984c4a7cb0b.png', 'vod_remarks': 'B站游戏赛事·电竞·无畏契约赛事'}, {'vod_id': 'b:21144080', 'vod_name': '30日14点直播 KPL常规赛第一周', 'vod_pic': 'https://i0.hdslb.com/bfs/live/0987efd4b6a7fd153d7a99a52a1c1f10e9efa5f4.jpg', 'vod_remarks': 'B站游戏赛事·电竞·哔哩哔哩王者荣耀赛事'}, {'vod_id': 'b:21743919', 'vod_name': '全国公开赛S9手游赛道决赛，冠军车队今日决出！', 'vod_pic': 'https://i0.hdslb.com/bfs/live/cover_edit/0e7f7ba24af02dd6e82e0721fd9996ec9a6b1708.jpg', 'vod_remarks': 'B站游戏赛事·电竞·QQ飞车手游官方赛事'}, {'vod_id': 'b:21654762', 'vod_name': '2026王者荣耀甲级职业联赛', 'vod_pic': 'https://i0.hdslb.com/bfs/live/new_room_cover/2bc2c8a01049e7bc4f2677ce3a32e90110aa967e.jpg', 'vod_remarks': 'B站游戏赛事·电竞·王者荣耀甲级职业联赛'}, {'vod_id': 'b:22532182', 'vod_name': '第五人格IVL秋季赛清流', 'vod_pic': 'https://i0.hdslb.com/bfs/live/58e17e6978121cfa14eeaa9e1fccebf6580ebf16.jpg', 'vod_remarks': 'B站游戏赛事·电竞·第五人格赛事观察团'}]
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
