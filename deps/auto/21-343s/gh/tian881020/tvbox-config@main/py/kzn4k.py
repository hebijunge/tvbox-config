# -*- coding: utf-8 -*-
"""4K指南（哈基米117小丑/119指南 csp_4KZhinan，同一站）：WordPress book列表/搜索，详情夸克分享匿名展开免登录直连，光鸭分享保留链接。自写，2026-12-21实测。"""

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

HOST="https://4kzn.com"
def _cards(t):
    out=[]; seen=set()
    for vid,pic,title in re.findall(r'href="https://4kzn\.com/book/(\d+)\.html"[^>]*>\s*<img[^>]+data-src="([^"]+)"[^>]*alt="([^"]*)"',t):
        if vid in seen or not title: continue
        seen.add(vid); out.append({"vod_id":vid,"vod_name":_clean(title),"vod_pic":pic,"vod_remarks":"4K指南"})
    return out
class Spider(_Base):
    NAME="[影视]4K指南"
    CLASSES=[("zuixin","最新"),("juji","剧集"),("juqing","剧情"),("dongzuo","动作"),("xiju","喜剧"),("kehuan","科幻"),("aiqing","爱情"),("fanzui","犯罪"),("qihuan","奇幻"),("top250","豆瓣TOP250")]
    SNAPSHOT=[{"vod_id": "21485", "vod_name": "妖精的尾巴", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/a32b9fd1d42c053c96e56954b80fdb3f.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21484", "vod_name": "火影忍者", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/045b343159f02f1d3b696300a60e42ef.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21483", "vod_name": "Re：从零开始的异世界生活 新编集版", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/c14bfad1b408070ec4c04bf813d2e7e3.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21482", "vod_name": "我们都是超能者", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/faaf1ffa5c60eb7badffde83531baee9.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21481", "vod_name": "苍穹浩瀚 第一季", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/9b578da4eb31370fd9279c3421e7853f.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21480", "vod_name": "白日焰火", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/286b1b0eff20027cc790f880b6e87578.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21479", "vod_name": "异形：契约", "vod_pic": "https://img.hddtool.com/uploads/2026/12/20/436a54f7c3fb022e644d615e6031a268.jpg", "vod_remarks": "4K指南"}, {"vod_id": "20575", "vod_name": "医院五日", "vod_pic": "https://img.alicdn.com/imgextra/i3/2355688876/O1CN01XUh4RM2FRGdTTkh84_!!2355688876.png", "vod_remarks": "4K指南"}, {"vod_id": "21478", "vod_name": "爱你如诗美丽", "vod_pic": "https://img.hddtool.com/uploads/2026/12/16/397b782927c53b6c2da8ad3c26f20e37.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21477", "vod_name": "扒手", "vod_pic": "https://img.hddtool.com/uploads/2026/12/16/6eb5cae91754dbf742650680e0c43ee1.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21476", "vod_name": "我们都是超能力者！电影版", "vod_pic": "https://img.hddtool.com/uploads/2026/12/16/b2dde2c28c752431e120913d38db5da6.jpg", "vod_remarks": "4K指南"}, {"vod_id": "21474", "vod_name": "钢之炼金术师", "vod_pic": "https://img.hddtool.com/uploads/2026/12/15/b4b781460ce7df017e382fd55518ed11.jpg", "vod_remarks": "4K指南"}]
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            path="/books/%s"%tid if int(pg or 1)<=1 else "/books/%s/page/%s"%(tid,pg)
            lst=_cards(_get(HOST+path,5,HOST+"/"))
            return _page(lst or [_err("分类页无数据")],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            t=_get(HOST+"/?s=%s&post_type=book"%urllib.parse.quote(str(key or "")),5,HOST+"/")
            lst=_cards(t)
            return _page(lst or [_err("无搜索结果/站方限流")],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try:
            t=_get(HOST+"/book/%s.html"%vid,12,HOST+"/")
            name=_clean((re.search(r"<title>([^<]+)</title>",t) or [None,"4K指南资源"])[1]).split("|")[0].strip()
            pic=(re.search(r'property="og:image" content="([^"]+)"',t) or [None,""])[1]
            shares=[]
            for link in dict.fromkeys(re.findall(r'https?://pan\.quark\.cn/s/[0-9A-Za-z]+(?:\?pwd=[0-9A-Za-z]+)?',t)):
                shares.append(("",link))
            for link in dict.fromkeys(re.findall(r'https?://www\.guangyapan\.com/s/[0-9A-Za-z_]+',t)):
                shares.append(("光鸭云盘（需本人账号）",link))
            if not shares: raise Exception("详情页无网盘分享链接（可能需登录查看）")
            return _detail_from_shares(vid,name,pic,shares)
        except Exception as e:
            return {"list":[{"vod_id":vid,"vod_name":"⚠ 详情失败："+str(e)[:80],"vod_pic":"","vod_play_from":"失败","vod_play_url":"重试$"}]}
