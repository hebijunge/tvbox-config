# -*- coding: utf-8 -*-
# [影视]兔小贝 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('/erge/zhuanti?id=17', '原创儿歌'), ('/erge/zhuanti?id=9', '经典儿歌'), ('/erge/zhuanti?id=25', '早教好习惯'), ('/erge/zhuanti?id=23', '英文儿歌'), ('/gushi/zhuanti?id=87', '神话成语故事'), ('/erge/zhuanti?id=16', '睡前儿歌')]
SNAPSHOT=[{'vod_id': '3840', 'vod_name': '小闹钟', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FlhBb795EmKVu9xMqcJPX5qcIEmI.jpg', 'vod_remarks': '02:38'}, {'vod_id': '3841', 'vod_name': '旋转木马', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FsFyBN5WRnvtMg8hdvcC_JlXyOVl.jpg', 'vod_remarks': '02:57'}, {'vod_id': '3842', 'vod_name': '竹蜻蜓', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/Fqk6fiwXGFCCIjlNWFWQtRFkdbv5.jpg', 'vod_remarks': '03:48'}, {'vod_id': '3837', 'vod_name': '请听我说', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/Fj11Bn3aRIMkVrBj-rSxr9hJQEZl.png', 'vod_remarks': '04:19'}, {'vod_id': '3844', 'vod_name': '学习礼貌我最行', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FisQdVOonTuJhUrOqVj6cADXSjhh.jpg', 'vod_remarks': '02:57'}, {'vod_id': '3843', 'vod_name': '一起来舞蹈', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/Fjo0Xz_D8P0MCCLDDphwtCnjvXyM.jpg', 'vod_remarks': '02:52'}, {'vod_id': '3845', 'vod_name': '做操歌', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/Fr1c0EnJx4LVuvLaxj5501UPorK7.jpg', 'vod_remarks': '03:18'}, {'vod_id': '3846', 'vod_name': '青蛙你真棒', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FqY7O0pTB8Ie4Ab-V_Br0qHoYTwS.jpg', 'vod_remarks': '03:06'}, {'vod_id': '3847', 'vod_name': '小丑鱼嘟嘟啦', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FiPZS-nPVBTHuPwkz6A9lpifnCGS.jpg', 'vod_remarks': '03:05'}, {'vod_id': '3848', 'vod_name': '宝宝爱运动', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FhrwwQnQH00cE_Ikb6Ef7GYBfSQo.jpg', 'vod_remarks': '03:04'}, {'vod_id': '3849', 'vod_name': '燕子燕子', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FrtayCMVnvHFWoiYBHejQ-I2MJ55.jpg', 'vod_remarks': '03:19'}, {'vod_id': '3838', 'vod_name': '勇敢的水手', 'vod_pic': 'https://resource-cdn.tuxiaobei.com/video/FoAfxjv9ybDPZaB1ZkwjasKyKuHa.png', 'vod_remarks': '03:13'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]兔小贝'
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
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":"播放","vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
    def _play(self,url,referer=""):
        if not url: return {"parse":0,"jx":0,"playUrl":"","url":"","header":{"User-Agent":UA},"msg":"未取到播放地址"}
        h={"User-Agent":UA}
        if referer: h["Referer"]=referer
        return {"parse":0,"jx":0,"playUrl":"","url":url,"header":h}
    @staticmethod
    def _id(ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")

    def _list(self,path):
        r=self._get("https://toutiao.tuxiaobei.com"+path,"https://toutiao.tuxiaobei.com/")
        items=[];seen=set()
        for vid,pic,title,tm in re.findall(r'href="/play/(\d+)">\s*<mip-img src="([^"]+)">.*?<p class="title">([^<]+)</p>.*?<span class="time">([^<]+)</span>',r.text,re.S):
            if vid in seen: continue
            seen.add(vid); items.append({"vod_id":vid,"vod_name":html.unescape(title),"vod_pic":pic,"vod_remarks":tm})
        return items
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            items=self._list(str(tid))
            if not items: raise RuntimeError("专题页无视频")
            per=40; pg=int(pg)
            return self._page(items[(pg-1)*per:pg*per],pg,len(items))
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[]
            for path,_ in CATS[:4]:
                try: items+=self._list(path)
                except Exception: pass
            items=[i for i in items if str(key) in i["vod_name"]]
            if not items: raise RuntimeError("专题扫描未找到「%s」"%key)
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        vid=self._id(ids); c=self._cache.get(vid,{})
        return self._detail(vid,c.get("vod_name","兔小贝视频"),c.get("vod_pic",""),[("播放",vid)])
    def playerContent(self,flag,ids,vipFlags=None):
        vid=self._id(ids)
        try:
            r=self._get("https://toutiao.tuxiaobei.com/play/%s"%vid,"https://toutiao.tuxiaobei.com/")
            m=re.search(r'https?://[^"\' ]+\.mp4[^"\' ]*',r.text)
            if not m: raise RuntimeError("播放页无mp4")
            return self._play(m.group(0),"https://toutiao.tuxiaobei.com/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
