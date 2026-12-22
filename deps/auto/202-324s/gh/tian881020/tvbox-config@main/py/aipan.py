# -*- coding: utf-8 -*-
"""爱盼*4K（哈基米121 csp_AiPan）：aipan.me影视索引列表，详情夸克分享匿名展开免登录直连，光鸭保留链接；站内搜索接口未公开，搜索在最新/华语列表内按标题过滤。自写，2026-12-21实测。"""

import json, re, ssl, urllib.request, urllib.parse, html as _html
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
Q_UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36 uc-cloud-drive/2.5.20"
_CTX=ssl._create_unverified_context()
try: _CTX.set_alpn_protocols(["http/1.1"])
except Exception: pass
def _req(url,timeout=5,data=None,headers=None):
    h={"User-Agent":UA,"Accept":"*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    if headers: h.update(headers)
    req=urllib.request.Request(url,data=data,headers=h)
    with urllib.request.urlopen(req,timeout=timeout,context=_CTX) as r:
        return r.read().decode("utf-8","ignore"),r.geturl(),r.status
def _get(url,timeout=5,ref=""):
    return _req(url,timeout,headers={"Referer":ref} if ref else None)[0]
def _json_req(url,timeout=12,body=None,headers=None):
    data=json.dumps(body).encode() if body is not None else None
    h={"Content-Type":"application/json"} if body is not None else {}
    if headers: h.update(headers)
    t,_,_= _req(url,timeout,data,h)
    return json.loads(t)
def _clean(s): return _html.unescape(re.sub(r"<[^>]+>","",str(s or ""))).strip()
def _err(reason):
    return {"vod_id":"__err__","vod_name":"⚠ 加载失败："+str(reason)[:90],"vod_pic":"","vod_remarks":"请稍后重试/换网络"}
def _page(lst,pg=1,pc=1):
    return {"page":int(pg),"pagecount":int(pc),"limit":len(lst),"total":len(lst),"list":lst}
# ---- 夸克分享匿名解析（免登录）：token -> 文件列表 -> rich_text/preview 直链 ----
def _quark_stoken(pwd_id,passcode=""):
    last=None
    for _try in range(3):
        try: return _quark_stoken_once(pwd_id,passcode)
        except Exception as e: last=e
    raise last
def _quark_stoken_once(pwd_id,passcode=""):
    d=_json_req("https://drive.quark.cn/1/clouddrive/share/sharepage/token?pr=ucpro&fr=pc",12,
        {"pwd_id":pwd_id,"passcode":passcode or ""},{"User-Agent":Q_UA,"Referer":"https://pan.quark.cn/"})
    st=(d.get("data") or {}).get("stoken","")
    if not st: raise Exception("夸克分享失效/需提取码："+str(d.get("message",""))[:40])
    return st
def _quark_list(pwd_id,stoken,pdir="0"):
    q=urllib.parse.urlencode({"pr":"ucpro","fr":"pc","pwd_id":pwd_id,"stoken":stoken,"pdir_fid":pdir,
        "force":"0","_page":"1","_size":"100","_sort":"file_type:asc,file_name:asc"})
    d=_json_req("https://drive.quark.cn/1/clouddrive/share/sharepage/detail?"+q,12,None,
        {"User-Agent":Q_UA,"Referer":"https://pan.quark.cn/"})
    return ((d.get("data") or {}).get("list") or [])
_VIDEO=re.compile(r"\.(mp4|mkv|avi|mov|ts|flv|wmv|m4v|webm|iso|rmvb)$",re.I)
def _quark_files(share_url):
    m=re.search(r"pan\.quark\.cn/s/([0-9A-Za-z]+)(?:\?pwd=([0-9A-Za-z]+))?",share_url)
    if not m: raise Exception("不是夸克分享链接")
    pwd_id,passcode=m.group(1),m.group(2) or ""
    stoken=_quark_stoken(pwd_id,passcode); out=[]; calls=[0]
    def walk(pdir,depth):
        calls[0]+=1
        if calls[0]>14 or len(out)>=200: return
        subdirs=[]
        for f in _quark_list(pwd_id,stoken,pdir):
            if f.get("dir"): subdirs.append(f.get("fid",""))
            elif _VIDEO.search(f.get("file_name","")):
                out.append((f.get("file_name",""),"|".join([pwd_id,f.get("fid",""),f.get("share_fid_token",""),passcode,stoken])))
        if depth<2 and subdirs:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(min(6,len(subdirs))) as ex:
                list(ex.map(lambda d: walk(d,depth+1),subdirs[:12]))
    walk("0",0)
    out.sort(key=lambda x:x[0])
    if not out: raise Exception("夸克分享内无视频文件/已失效")
    return out
def _quark_play(token):
    pwd_id,fid,fid_token,passcode,stoken=(token.split("|")+["","","","",""])[:5]
    if not stoken: stoken=_quark_stoken(pwd_id,passcode)  # fid_token绑定列表时的stoken，必须复用
    q=urllib.parse.urlencode({"pr":"ucpro","fr":"pc","pwd_id":pwd_id,"stoken":stoken,"fid":fid,"fid_token":fid_token})
    last=None; d={}
    for _try in range(3):
        try:
            d=_json_req("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview?"+q,12,None,
                {"User-Agent":Q_UA,"Referer":"https://pan.quark.cn/","x-clouddrive-st":"null"}); break
        except Exception as e: last=e
    else: raise last
    url=(d.get("data") or {}).get("download_url","")
    if not url: raise Exception("夸克预览无直链："+str(d.get("message",""))[:40])
    return url
def _detail_from_shares(vid,name,pic,shares,content=""):
    """shares=[(线路名,分享链接)]；夸克展开集数免登录直连，其它盘保留分享链接交壳推送。"""
    froms=[]; urls=[]; notes=[]
    for label,link in shares:
        if "pan.quark.cn/s/" in link:
            try:
                files=_quark_files(link)
                froms.append(label+"夸克免登录")
                urls.append("#".join("%s$%s"%((n.rsplit(".",1)[0][:40] or "播放").replace("$"," ").replace("#"," "),t) for n,t in files))
                continue
            except Exception as e: notes.append(str(e)[:60])
        if not label:
            label=("UC网盘（需本人账号）" if "drive.uc.cn" in link else
                   "百度网盘（需本人账号）" if "pan.baidu.com" in link else
                   "迅雷云盘（需本人账号）" if "pan.xunlei.com" in link else "网盘分享（需本人账号）")
        froms.append(label); urls.append("打开分享$"+link)
    if not froms: froms,urls=["无资源"],["暂无可用网盘链接$"]
    return {"list":[{"vod_id":str(vid),"vod_name":name,"vod_pic":pic,"vod_remarks":"；".join(notes),
        "vod_content":content,"vod_play_from":"$$$".join(froms),"vod_play_url":"$$$".join(urls)}]}
class _Base:
    NAME=""; CLASSES=[]; SNAPSHOT=[]
    def getName(self): return self.NAME
    def init(self,extend=""): pass
    def getDependence(self): return []
    def homeContent(self,filter=None):
        return {"class":[{"type_id":str(a),"type_name":b} for a,b in self.CLASSES],"filters":{}}
    def homeVideoContent(self): return {"list":list(self.SNAPSHOT)}
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4|mkv)(\?|$)",str(url or ""),re.I))
    def localProxy(self,param=None): return [404,"text/plain",b"no proxy",{}]
    def action(self,a=""): return ""
    def destroy(self): pass
    def _ids(self,ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")
    def playerContent(self,flag,ids,vipFlags=None):
        v=self._ids(ids)
        try:
            if v.count("|")>=3:
                return {"parse":0,"jx":0,"url":_quark_play(v),"header":{"User-Agent":Q_UA,"Referer":"https://pan.quark.cn/"}}
            if re.search(r"\.(m3u8|mp4|mkv)(\?|$)",v,re.I):
                return {"parse":0,"jx":0,"url":v,"header":{"User-Agent":UA}}
            return {"parse":1,"jx":0,"url":v,"header":{"User-Agent":UA}}
        except Exception as e:
            return {"parse":1,"jx":0,"url":"","header":{"User-Agent":UA},"msg":"播放解析失败："+str(e)[:80]}

HOSTS=["https://aipan.me","https://aipan.win"]
def _fetch(path,timeout=5):
    last=None
    for h in HOSTS:
        try:
            t=_get(h+path,timeout,h+"/")
            if "/movie/" in t or "pan.quark.cn" in t: return t
            last=Exception("站点返回异常页")
        except Exception as e: last=e
    raise last or Exception("爱盼站点不可达")
def _cards(t):
    out=[]; seen=set()
    for vid,pic,name,yr in re.findall(r'class="v2-cd" href="/movie/(\d+)".*?<img src="([^"]+)".*?<span class="n">([^<]+)</span><span class="m">([^<]*)</span>',t,re.S):
        if vid in seen: continue
        seen.add(vid); out.append({"vod_id":vid,"vod_name":_clean(name),"vod_pic":pic,"vod_remarks":yr})
    return out
class Spider(_Base):
    NAME="[影视]爱盼4K"
    CLASSES=[("latest","最新发布"),("huayu","华语热门"),("daily","每日推荐"),("top250","Top250")]
    SNAPSHOT=[{"vod_id": "4425", "vod_name": "功夫", "vod_pic": "https://r22.githublife.com/aipan-media/4425/card-da44d81e1bbe9f4f.jpg", "vod_remarks": "2026"}, {"vod_id": "110002381", "vod_name": "周杰伦丨2002-2016丨演唱会6合辑丨4K收藏版丨", "vod_pic": "https://r22.githublife.com/aipan-media/110002381/card-09e07d8cc568782c.jpg", "vod_remarks": "2002 · 9.5"}, {"vod_id": "10233970", "vod_name": "广州风云", "vod_pic": "https://r22.githublife.com/aipan-media/10233970/poster-992eb6b733957695.jpg", "vod_remarks": "2026"}, {"vod_id": "4412", "vod_name": "新聊斋", "vod_pic": "https://r22.githublife.com/aipan-media/4412/card-a3e46af166edc90d.jpg", "vod_remarks": "2026"}, {"vod_id": "4359", "vod_name": "第二个信号 두번째 시그널", "vod_pic": "https://r22.githublife.com/aipan-media/4359/card-73d11830f0a3f1be.jpg", "vod_remarks": "2026"}, {"vod_id": "2604", "vod_name": "色，戒", "vod_pic": "https://r22.githublife.com/aipan-media/2604/card-90f8fde15eecc66e.jpg", "vod_remarks": "2007 · 8.7"}, {"vod_id": "1037154591", "vod_name": "泥面人", "vod_pic": "https://r22.githublife.com/aipan-media/1037154591/poster-b852baf25722174b.jpg", "vod_remarks": "2026 · 7.7"}, {"vod_id": "1036439494", "vod_name": "丢失的圣诞礼物", "vod_pic": "https://r22.githublife.com/aipan-media/1036439494/poster-0f01204198979865.jpg", "vod_remarks": "2026"}, {"vod_id": "4339", "vod_name": "去你的岛", "vod_pic": "https://r22.githublife.com/aipan-media/4339/card-56e140c340e71f45.jpg", "vod_remarks": "2026 · 7.5"}, {"vod_id": "101269325", "vod_name": "误杀瞒天记3", "vod_pic": "https://r22.githublife.com/aipan-media/101269325/poster-58514e419688b6ad.jpg", "vod_remarks": "2026 · 7.9"}, {"vod_id": "20000009", "vod_name": "欢迎来龙餐馆 2026", "vod_pic": "https://r22.githublife.com/aipan-media/manual/poster-15f8d4030ef77649.jpg", "vod_remarks": "2026 · 8.7"}, {"vod_id": "10171802", "vod_name": "银翼杀手2099", "vod_pic": "https://r22.githublife.com/aipan-media/10171802/poster-2b53a9f1adaeb06e.jpg", "vod_remarks": "2026 · 10"}]
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            if tid=="daily": path="/movie/daily"
            elif tid=="top250": path="/top250"
            else: path="/browse/%s?page=%s"%(tid,pg or 1)
            lst=_cards(_fetch(path,5))
            return _page(lst or [_err("分类页无数据")],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        kw=str(key or "").strip()
        try:
            hits=[]; seen=set()
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(3) as ex:
                pages=list(ex.map(lambda p:_cards(_fetch(p,5)),["/browse/latest?page=1","/browse/latest?page=2","/browse/huayu?page=1"]))
            for lst in pages:
                for x in lst:
                    if kw and kw in x["vod_name"] and x["vod_id"] not in seen:
                        seen.add(x["vod_id"]); hits.append(x)
            return _page(hits or [_err("爱盼搜索接口未公开，最新/华语列表未命中「%s」"%kw)],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try:
            t=_fetch("/movie/%s"%vid,12)
            name=_clean((re.search(r"<title>([^<]+)</title>",t) or [None,"爱盼资源"])[1]).split("-")[0].replace("剧情介绍","").strip()
            pic=(re.search(r'property="og:image" content="([^"]+)"',t) or [None,""])[1]
            shares=[]
            for link in dict.fromkeys(re.findall(r'https?://pan\.quark\.cn/s/[0-9A-Za-z]+(?:\?pwd=[0-9A-Za-z]+)?',t)):
                shares.append(("",link))
            for link in dict.fromkeys(re.findall(r'https?://www\.guangyapan\.com/s/[0-9A-Za-z_]+',t)):
                shares.append(("光鸭云盘（需本人账号）",link))
            if not shares: raise Exception("详情页无网盘分享链接")
            return _detail_from_shares(vid,name,pic,shares)
        except Exception as e:
            return {"list":[{"vod_id":vid,"vod_name":"⚠ 详情失败："+str(e)[:80],"vod_pic":"","vod_play_from":"失败","vod_play_url":"重试$"}]}
