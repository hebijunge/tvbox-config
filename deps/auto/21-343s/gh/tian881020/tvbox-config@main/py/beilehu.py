# -*- coding: utf-8 -*-
# [影视]贝乐虎 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('/Popular', '热门'), ('/Classic', '经典'), ('/DomiKids', 'DomiKids'), ('/Dance', '舞蹈'), ('/Car', '汽车'), ('/Animal', '动物')]
SNAPSHOT=[{'vod_id': '9999595aa500039', 'vod_name': 'Baby Car', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999595.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999594aa500039', 'vod_name': 'Did You Ever See a Nose', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999594.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999593aa500039', 'vod_name': 'Good Morning Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999593.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999592aa500039', 'vod_name': 'Guess the Animal', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999592.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999591aa500039', 'vod_name': 'Happy Birthday Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999591.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999590aa500039', 'vod_name': 'Boo Boo Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999590.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999589aa500039', 'vod_name': 'I Can Do It by Myself', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999589.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999588aa500039', 'vod_name': 'Construction Vehicles Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999588.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999587aa500039', 'vod_name': 'Pasta Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999587.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999586aa500039', 'vod_name': 'Skidamarink', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999586.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999585aa500039', 'vod_name': 'Surprise Dino Egg Song', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999585.webp', 'vod_remarks': '贝乐虎'}, {'vod_id': '9999584aa500039', 'vod_name': 'Ten Little Buses', 'vod_pic': 'https://res.babytiger.tv/vdasset/image_webp/9999584.webp', 'vod_remarks': '贝乐虎'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]贝乐虎'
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
        r=self._get("https://babytiger.tv"+path,"https://babytiger.tv/")
        items=[];seen=set()
        for slug,title in re.findall(r'href="/videoDetail/([0-9a-z]+)"[^>]*>.*?<p class="card-title"[^>]*>([^<]+)</p>',r.text,re.S):
            if slug in seen: continue
            seen.add(slug); num=re.match(r"(\d+)",slug).group(1)
            items.append({"vod_id":slug,"vod_name":html.unescape(title).strip(),"vod_pic":"https://res.babytiger.tv/vdasset/image_webp/%s.webp"%num,"vod_remarks":"贝乐虎"})
        return items
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            if int(pg)>1: return self._page([],pg)
            items=self._list(str(tid))
            if not items: raise RuntimeError("分类页无视频")
            return self._page(items,pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[]
            for path,_ in CATS:
                try: items+=self._list(path)
                except Exception: pass
            k=str(key).lower(); items=[i for i in items if k in i["vod_name"].lower()]
            if not items: raise RuntimeError("分类扫描未找到「%s」（站内标题多为英文）"%key)
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        vid=self._id(ids); c=self._cache.get(vid,{})
        return self._detail(vid,c.get("vod_name","贝乐虎视频"),c.get("vod_pic",""),[("播放",vid)])
    def playerContent(self,flag,ids,vipFlags=None):
        vid=self._id(ids)
        try:
            r=self._get("https://babytiger.tv/videoDetail/%s"%vid,"https://babytiger.tv/")
            m=re.search(r'<video[^>]+src="(https?://[^"]+\.mp4[^"]*)"',r.text)
            if not m: raise RuntimeError("详情页无mp4")
            return self._play(m.group(1),"https://babytiger.tv/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
