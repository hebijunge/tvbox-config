# -*- coding: utf-8 -*-
# [小说]中文播客 自写源（公开接口，单文件 Spider；嗷呜仓同类站无公开ext，以公开等价源替代，不冒充原站）
import re, html, json, sys
sys.path.append("..")
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object): pass
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('读书', '读书'), ('历史故事', '历史'), ('小说故事', '小说'), ('睡前故事', '睡前'), ('相声评书', '相声评书')]
SNAPSHOT=[{'vod_id': 'http://rss.lizhi.fm/rss/353471.xml', 'vod_name': '十点读书官方播客', 'vod_pic': 'https://is1-ssl.mzstatic.com/image/thumb/Podcasts125/v4/d0/b3/30/d0b33098-0908-876a-9cab-541231181065/mza_4522992425004370637.jpg/600x600bb.jpg', 'vod_remarks': '十点读书官方播客'}, {'vod_id': 'https://www.ximalaya.com/album/79743055.xml', 'vod_name': '上下五千年——畅游5000年中国历史|睡前故事', 'vod_pic': 'https://is1-ssl.mzstatic.com/image/thumb/Podcasts112/v4/19/fc/79/19fc796c-e7a7-13d3-4df2-d379629ef8ab/mza_17390065979779802471.jpeg/600x600bb.jpg', 'vod_remarks': '瘦筷子'}, {'vod_id': 'http://www.ximalaya.com/album/39391561.xml', 'vod_name': '每晚一个历史故事', 'vod_pic': 'https://is1-ssl.mzstatic.com/image/thumb/Podcasts115/v4/4d/d0/ed/4dd0ed96-034f-9edc-1268-12c50fb45a56/mza_11645674933943843283.jpeg/600x600bb.jpg', 'vod_remarks': '半碗nsc'}, {'vod_id': 'https://s1.proxy.wavpub.com/yeshixiajiu.xml', 'vod_name': '野史下酒｜有趣的历史故事', 'vod_pic': 'https://is1-ssl.mzstatic.com/image/thumb/Podcasts112/v4/61/ae/92/61ae9286-a181-2c61-cd48-a7d855995e16/mza_12425421836901232713.jpg/600x600bb.jpg', 'vod_remarks': '恶霸波'}, {'vod_id': 'https://feed.xyzfm.space/6ufc83jqq3ad', 'vod_name': '中国历史故事130讲', 'vod_pic': 'https://is1-ssl.mzstatic.com/image/thumb/Podcasts211/v4/77/d5/c8/77d5c85d-f99b-8247-a528-29cf7ef77d4a/mza_12797340069541966713.jpg/600x600bb.jpg', 'vod_remarks': '秦宇熙_Yuxi'}]
class Spider(_Base):
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[小说]中文播客'
    def getDependence(self): return []
    def init(self,extend=""): pass
    def destroy(self): pass
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|aac)(\?|$)",url or "",re.I))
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
        return {"list":[{"vod_id":vid,"vod_name":name or vid,"vod_pic":pic or "","vod_remarks":"","vod_content":content,"vod_play_from":'播客RSS',"vod_play_url":"#".join("%s$%s"%(n,i) for n,i in eps)}]}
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
        r=self._get("https://itunes.apple.com/search","",{"term":kw,"media":"podcast","country":"CN","limit":30})
        items=[]
        for x in r.json().get("results",[]):
            if not x.get("feedUrl"): continue
            items.append({"vod_id":x["feedUrl"],"vod_name":(x.get("collectionName") or "")[:100],"vod_pic":x.get("artworkUrl600",""),"vod_remarks":x.get("artistName","")})
        items.sort(key=lambda i: 1 if "ximalaya" in i["vod_id"] else 0)
        if not items: raise RuntimeError("播客搜索无结果")
        return self._page(items,pg)
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try: return self._search(str(tid),pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try: return self._search(str(key),pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        feed=self._id(ids)
        try:
            from urllib.parse import quote
            text=self._get(feed).text
            eps=[]
            for item in re.findall(r"<item>(.*?)</item>",text,re.S)[:60]:
                tm=re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>",item,re.S)
                em=re.search(r'<enclosure[^>]+url="([^"]+)"',item)
                if not em: continue
                title=html.unescape(re.sub(r"<[^>]+>","",tm.group(1))).strip() if tm else "节目"
                eps.append((re.sub(r"[$#]"," ",title)[:60],quote(html.unescape(em.group(1)),safe="")))
            if not eps: raise RuntimeError("RSS无音频enclosure（可能已下架）")
            c=self._cache.get(feed,{})
            return self._detail(feed,c.get("vod_name","中文播客"),c.get("vod_pic",""),eps)
        except Exception as e:
            return self._detail(feed,"加载失败","",[("失败原因","error")],str(e)[:200])
    def playerContent(self,flag,ids,vipFlags=None):
        from urllib.parse import unquote
        url=unquote(self._id(ids))
        if not url.startswith("http"):
            r=self._play(""); r["msg"]="播放地址无效"; return r
        return self._play(url)
