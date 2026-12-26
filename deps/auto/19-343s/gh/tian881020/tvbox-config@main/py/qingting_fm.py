# -*- coding: utf-8 -*-
# [音乐]蜻蜓FM 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('521', '小说'), ('3496', '评书'), ('3251', '脱口秀'), ('1599', '儿童故事'), ('3613', '文化'), ('529', '情感故事'), ('537', '教育'), ('531', '历史')]
SNAPSHOT=[{'vod_id': '192218', 'vod_name': '声东击西', 'vod_pic': 'https://pic.qtfm.cn/device/e65a55f51e3743f09a1142978ac6727b/1641446029134_PkcsFhsKD.png', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '504729', 'vod_name': '新闻早高峰', 'vod_pic': 'https://pic.qtfm.cn/device/f66c997ac8274e53a3007a9af11490de/1744943622878_evyfqGKBS.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '429625', 'vod_name': '王骁陪你看世界', 'vod_pic': 'https://pic.qtfm.cn/channel/2025/04/16/c8b1ba783f3ea7d18152c3562232d73b.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '377999', 'vod_name': '从书说起', 'vod_pic': 'https://pic.qtfm.cn/device/602360ce9dac4ceda80f608be160c2fc/1602746747185_fPa7l224J.jpeg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '357606', 'vod_name': '东亚观察局', 'vod_pic': 'https://pic.qtfm.cn/device/b46c5e12f70c4d4b9f4aab9307350bb3/1778162903182_czEdUB7Lp.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '584657', 'vod_name': '经典评书：大破冲霄楼', 'vod_pic': 'https://pic.qtfm.cn/device/491ad3c4679c4251acc28c5dd6e133a2/1796885995041_4k3OVQcXf.png', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '418896', 'vod_name': '极品富二代', 'vod_pic': 'https://pic.qtfm.cn/channel/2021/09/08/d17ea519333d040f75ccfa6aeb55c42b.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '418898', 'vod_name': '重生农家小娘子', 'vod_pic': 'https://pic.qtfm.cn/channel/2022/07/14/d8e1cf2d290ee7575ffc034ee704cfb0.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '424072', 'vod_name': '上门狂婿', 'vod_pic': 'https://pic.qtfm.cn/device/a259c7193944dfd78cc964a140f1111e/20211123/C73G8zPNN8TQZ5iOi0Qz', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '370519', 'vod_name': '修真万年归来', 'vod_pic': 'https://pic.qtfm.cn/channel/2020/11/13/37f4f04b4e4f9f0151ce32efb6e40c6c.jpg', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '447519', 'vod_name': '功夫神医在都市', 'vod_pic': 'https://pic.qtfm.cn/device/a259c7193944dfd78cc964a140f1111e/20220805/c61f0bf7-7375-4d30-a53b-1199fff5644f', 'vod_remarks': '蜻蜓FM'}, {'vod_id': '388713', 'vod_name': '《西游记》原著完整-儿童版', 'vod_pic': 'https://pic.qtfm.cn/channel/2023/02/22/229ff46d151a3fbaea12e4e60b59ccb8.jpg', 'vod_remarks': '蜻蜓FM'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[音乐]蜻蜓FM'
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
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":"蜻蜓FM","vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
    def _play(self,url,referer=""):
        if not url: return {"parse":0,"jx":0,"playUrl":"","url":"","header":{"User-Agent":UA},"msg":"未取到播放地址"}
        h={"User-Agent":UA}
        if referer: h["Referer"]=referer
        return {"parse":0,"jx":0,"playUrl":"","url":url,"header":h}
    @staticmethod
    def _id(ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")

    def _cards(self,text):
        items=[];seen=set()
        for title,pic,cid in re.findall(r'\{"title":"([^"]+)","recWords":"[^"]*","imgUrl":"([^"]+)".*?"link":\{"type":"Channel","content":"(\d+)"',text):
            if cid in seen: continue
            seen.add(cid); items.append({"vod_id":cid,"vod_name":html.unescape(title),"vod_pic":pic,"vod_remarks":"蜻蜓FM"})
        if items: return items
        for cid,pic,title in re.findall(r'href="/vchannels/(\d+)"><div class="cover-wrapper"><img class="cover" src="([^"]+)" alt="([^"]+)"',text):
            if cid in seen: continue
            seen.add(cid); items.append({"vod_id":cid,"vod_name":html.unescape(title),"vod_pic":pic,"vod_remarks":"蜻蜓FM"})
        if not items:
            for cid,pic,title in re.findall(r'href="/vchannels/(\d+)"[^>]*>.*?<img[^>]+src="([^"]+)"[^>]*alt="([^"]+)"',text,re.S):
                if cid in seen or not title: continue
                seen.add(cid); items.append({"vod_id":cid,"vod_name":html.unescape(title),"vod_pic":pic,"vod_remarks":"蜻蜓FM"})
        return items
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            if int(pg)>1: return self._page([],pg)
            r=self._get("https://m.qtfm.cn/categories/%s/"%tid,"https://m.qtfm.cn/")
            if "Access Verification" in r.text: raise RuntimeError("蜻蜓FM触发访问验证")
            items=self._cards(r.text)
            if not items: raise RuntimeError("分类页无专辑卡片")
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[]
            for tid in ("521","3496","3251","1599"):
                try: items+=self._cards(self._get("https://m.qtfm.cn/categories/%s/"%tid,"https://m.qtfm.cn/").text)
                except Exception: pass
            items=[i for i in items if str(key) in i["vod_name"]]
            if not items: raise RuntimeError("站内搜索需App，分类扫描未找到「%s」"%key)
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        cid=self._id(ids)
        try:
            r=self._get("https://m.qtfm.cn/vchannels/%s"%cid,"https://m.qtfm.cn/")
            eps=[]
            for pid,title in re.findall(r'href="/vchannels/%s/programs/(\d+)"><img[^>]*><div><h2 class="title[^"]*">([^<]+)</h2>'%cid,r.text):
                eps.append((re.sub(r"[$#]"," ",html.unescape(title))[:60],"%s|%s"%(cid,pid)))
            if not eps: raise RuntimeError("专辑页无节目列表")
            c=self._cache.get(cid,{})
            return self._detail(cid,c.get("vod_name",""),c.get("vod_pic",""),eps[:60])
        except Exception as e:
            return self._detail(cid,"加载失败","",[("失败原因","error")],str(e)[:200])
    def playerContent(self,flag,ids,vipFlags=None):
        pid=self._id(ids)
        try:
            cid,prog=pid.split("|",1)
            r=self._get("https://m.qtfm.cn/vchannels/%s/programs/%s"%(cid,prog),"https://m.qtfm.cn/")
            m=re.search(r'"audioUrl":"([^"]+)"',r.text)
            if not m: raise RuntimeError("节目页无audioUrl（可能付费/下架）")
            return self._play(html.unescape(m.group(1)).replace("\\/","/"),"https://m.qtfm.cn/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
