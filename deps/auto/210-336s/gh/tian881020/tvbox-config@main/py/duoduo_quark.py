#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# [影视]多多免登录夸克 duoduo_quark.py（自写，2026-12-21 实测，未上传）
# 学打法：嗷呜仓多多为 MacCMS 网盘分享站（同类站公开域名见其它仓 ext），
# 列表 /index.php/vod/show/id/{tid}/page/{pg}.html、搜索 vod/search、详情 data-clipboard-text 含夸克分享；
# 只走夸克免登录访客链取直链 parse=0。未复制代码/品牌/密钥/token。
NAME="[影视]多多免登录夸克"
MIRRORS=["https://tv.yydsys.top","https://tv.yydsys.cc","https://tv.214521.xyz"]
CLASSES=[("1","电影"),("2","剧集"),("4","动漫"),("5","短剧"),("3","综艺"),("20","纪录")]
SNAPSHOT=[{"vod_id": "10098", "vod_name": "疯狂喜剧人", "vod_pic": "https://www.imgzy360.com:7788/upload/vod/20260511-1/bb586b0df02b9df468ef326678d1d521.jpg", "vod_remarks": "4K"}, {"vod_id": "10093", "vod_name": "泥面人", "vod_pic": "https://tyyswimg3.com/upload/vod/20261023-1/5c2161e5ede39acf6fe9c9e5d86073c8.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10091", "vod_name": "心迷宫之三重罪", "vod_pic": "https://www.imgzy360.com:7788/upload/vod/20261218-1/9ff6fa5b0389fb3c0adcfb6c69e324f1.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10089", "vod_name": "我们仅有一次的人生", "vod_pic": "https://tyyswimg3.com/upload/vod/20261217-1/4fda2d10bfc2d10c245273b2bf09b9af.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10085", "vod_name": "功夫2026", "vod_pic": "https://img.jisuimage.com/cover/1e3f5c7224c234a243cfc8b8234d7d21.jpg", "vod_remarks": "4K"}, {"vod_id": "10084", "vod_name": "特种兵王之机械战警", "vod_pic": "https://www.imgzy360.com:7788/upload/vod/20261213-1/5bfb5a15d9a5926fa5609000d5c6b80d.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10080", "vod_name": "纸老虎", "vod_pic": "https://img.jisuimage.com/cover/ab4841bf4e5485807b0a743d97ad13f7.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10076", "vod_name": "什么意思夫妇", "vod_pic": "https://pic.ry-pic.com/upload/vod/20261012-1/b664d6d38a747f86e19754e63c572c95.webp", "vod_remarks": "4K SDR"}, {"vod_id": "10075", "vod_name": "想你了", "vod_pic": "https://pic.ry-pic.com/upload/vod/20260720-1/ecd3436331a8203029350ffff4a18313.webp", "vod_remarks": "4K杜比"}, {"vod_id": "10074", "vod_name": "去你的岛", "vod_pic": "https://pic.ry-pic.com/upload/vod/20260815-1/3b8dcd929be4199edb4f53b597006d4e.webp", "vod_remarks": "4K HDR10+"}, {"vod_id": "10061", "vod_name": "侦战", "vod_pic": "https://img.jisuimage.com/cover/877c98cb63b3e829aa7d1304895d7ca1.jpg", "vod_remarks": "4K HDR"}, {"vod_id": "10033", "vod_name": "极限逃生2026", "vod_pic": "https://img.jisuimage.com/cover/b759bef8e928beddff9dd0823f771161.jpg", "vod_remarks": "4K HDR"}]  # 2026-12-21 首页快照秒开，分类/搜索实时抓

import html as _h, json, re, sys, threading, time
from urllib.parse import quote, unquote
import requests
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append(".."); from base.spider import Spider as _Base
    except Exception:
        try:
            from spider import Spider as _Base
        except Exception:
            class _Base(object):
                def init(self, extend=""): pass
UA="Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
GUA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
VEXT=(".mp4",".mkv",".ts",".m2ts",".avi",".mov",".rmvb",".wmv",".flv",".m4v",".mpg",".mpeg",".iso",".webm",".3gp",".f4v")
QRE=re.compile(r"https?://pan\.quark\.cn/s/([0-9A-Za-z]+)(?:\?pwd=([0-9A-Za-z]+))?")
PAN=[("UC",r"drive\.uc\.cn/s/"),("百度",r"pan\.baidu\.com/s/"),("迅雷",r"pan\.xunlei\.com/s/"),("阿里",r"(?:alipan|aliyundrive)\.com/s/"),("123",r"123(?:pan|684|865)\.(?:com|cn)/s/"),("115",r"115\.com/s/"),("天翼",r"cloud\.189\.cn")]
class _B:
    def __init__(s,total=12.0): s.end=time.time()+total
    def t(s):
        left=s.end-time.time(); return min(5.0,left) if left>=0.8 else 0
def _clean(x): return _h.unescape(re.sub(r"<[^>]+>"," ",x or "")).strip()
def _err(r): return {"vod_id":"err","vod_name":"⚠️ "+r,"vod_pic":"","vod_remarks":"点开看原因，返回重试"}
class Spider(_Base):
    def __init__(s):
        try: super(Spider,s).__init__()
        except Exception: pass
        s.mirrors=list(MIRRORS); s._tok={}
    def getName(s): return NAME
    def getDependence(s): return []
    def init(s,extend=""):
        try: ext=json.loads(extend) if isinstance(extend,str) and extend.strip() else extend
        except Exception: ext={}
        sites=[]
        if isinstance(ext,dict): sites=ext.get("site") or ext.get("sites") or []
        elif isinstance(ext,list): sites=ext
        elif isinstance(ext,str) and ext.startswith("http"): sites=[x.strip() for x in ext.split(",") if x.strip()]
        if sites: s.mirrors=[str(x).rstrip("/") for x in sites]
    def isVideoFormat(s,url): return (url or "").lower().split("?")[0].endswith(VEXT)
    def manualVideoCheck(s): return False
    def localProxy(s,params): return []
    def _fetch(s,path,budget):
        res,errs=[],[]; lock=threading.Lock()
        def one(base,delay):
            if delay:
                time.sleep(delay)
                if res: return
            t=budget.t()
            if not t: return
            try:
                r=requests.get(base.rstrip("/")+path,headers={"User-Agent":UA,"Referer":base.rstrip("/")+"/"},timeout=t)
                r.encoding="utf-8"
                with lock:
                    if r.status_code==200 and len(r.text)>1500: res.append(r.text)
                    else: errs.append("%s HTTP %s"%(base,r.status_code))
            except Exception as e:
                with lock: errs.append("%s %s"%(base,type(e).__name__))
        ths=[threading.Thread(target=one,args=(b,i*1.2),daemon=True) for i,b in enumerate(s.mirrors)]
        for th in ths: th.start()
        for th in ths:
            th.join(max(0.05,budget.end-time.time()))
            if res: break
        return (res[0],"") if res else ("","；".join(errs) or "站点无响应/超时")
    # ---- 夸克免登录链（公开分享访客接口，自行实现）----
    def _qs(s):
        x=requests.Session(); x.headers.update({"User-Agent":GUA,"Referer":"https://pan.quark.cn/","Accept":"application/json, text/plain, */*"}); return x
    def _qtoken(s,sess,pid,pwd,budget):
        k=pid+"|"+(pwd or "")
        if k in s._tok: return s._tok[k],""
        t=budget.t()
        if not t: return "","超时预算用完"
        try:
            d=sess.post("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/token?__t=%d"%int(time.time()*1000),json={"pwd_id":pid,"passcode":pwd or ""},timeout=t).json()
        except Exception as e: return "","夸克token请求失败 %s"%type(e).__name__
        if d.get("code")!=0: return "","夸克分享不可用：%s"%(d.get("message") or d.get("code"))
        tok=(d.get("data") or {}).get("stoken","")
        if tok: s._tok[k]=tok
        return tok,"" if tok else "夸克未返回stoken"
    def _qlist(s,pid,pwd,budget,limit=300):
        sess=s._qs(); tok,err=s._qtoken(sess,pid,pwd,budget)
        if not tok: return [],err
        files=[]; nodes=[0]
        def walk(pdir,ptok,depth):
            if depth>6 or len(files)>=limit: return
            pg=1
            while len(files)<limit and nodes[0]<40:
                t=budget.t()
                if not t: return
                nodes[0]+=1
                try:
                    d=sess.get("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/detail",params={"pr":"ucpro","fr":"pc","pwd_id":pid,"stoken":tok,"pdir_fid":pdir,"force":0,"_fetch_banner":0,"_fetch_share":0,"_fetch_total":1,"_sort":"file_type:asc,file_name:asc","share_fid_token":ptok,"_page":pg,"_size":50},timeout=t).json()
                except Exception: return
                if d.get("code")!=0: return
                rows=(d.get("data") or {}).get("list") or []
                if not rows: return
                for row in rows:
                    if row.get("dir") or row.get("file_type")==0:
                        walk(row.get("fid","0"),row.get("share_fid_token","") or "",depth+1)
                    else:
                        fn=row.get("file_name","") or ""
                        if row.get("category") in (1,2) or fn.lower().endswith(VEXT):
                            files.append({"fid":row.get("fid",""),"name":fn,"size":row.get("size",0) or 0,"token":row.get("share_fid_token","") or ""})
                    if len(files)>=limit: return
                if pg*50>=int((d.get("metadata") or {}).get("_total") or len(rows)): return
                pg+=1
        walk("0","",0)
        return files,"" if files else "夸克分享里没有视频文件（可能已失效或只有字幕/图片）"
    def _qdirect(s,pid,pwd,fid,ftok,budget):
        sess=s._qs(); tok,err=s._qtoken(sess,pid,pwd,budget)
        if not tok: return "",err
        bp={"fid":fid,"fid_token":ftok,"pr":"ucpro","pwd_id":pid,"stoken":tok}
        hdr={"Referer":"https://vt.quark.cn/","Origin":"https://vt.quark.cn","x-clouddrive-st":"null"}
        t=budget.t()
        if t:
            try:
                u=(sess.get("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview",params=dict(bp,fr="h5"),headers=hdr,timeout=t).json().get("data") or {}).get("download_url") or ""
                if u: return u,""
            except Exception: pass
        t=budget.t()
        if t:
            try:
                txt=sess.get("https://drive.quark.cn/1/clouddrive/share/sharepage/video/preview",params=dict(bp,fr="h5",resolution="low,normal,high,super,2k,4k",supports="fmp4,m3u8,dolby_vision"),headers=hdr,timeout=t).text
                urls=[u for u in re.findall(r"https?://[^\"\\ ]+",txt) if "quark.cn" in u]
                for u in urls:
                    if ".m3u8" not in u.lower(): return u,""
                if urls: return urls[0],""
            except Exception: pass
        t=budget.t()
        if t:
            try:
                rows=sess.post("https://drive-pc.quark.cn/1/clouddrive/file/download?pr=pc&fr=pc",json={"fids":[fid],"fids_token":[ftok],"pwd_id":pid,"stoken":tok},timeout=t).json().get("data") or []
                if rows and rows[0].get("download_url"): return rows[0]["download_url"],""
            except Exception: pass
        return "","夸克直链获取失败（分享可能失效/限流），请重试或换一集"
    @staticmethod
    def _label(fn,size):
        x=re.sub(r"\.(mp4|mkv|ts|m2ts|avi|mov|rmvb|wmv|flv|m4v|mpg|mpeg|iso|webm)$","",fn or "",flags=re.I)
        x=re.sub(r"[$#~|]"," ",x).strip()[:70] or "播放"
        try: size=int(size or 0)
        except Exception: size=0
        if size>=1073741824: x+=" · %.1fG"%(size/1073741824.0)
        elif size>0: x+=" · %dM"%(size/1048576)
        return x
    def _detail_from_page(s,vid,page,budget=None):
        title,pic,content=parse_detail_meta(page)
        clips=re.findall(r'data-clipboard-text="([^"]+)"',page)
        quark,seen=[],[]
        seen=set()
        for text in clips+[page]:
            for m in QRE.finditer(text):
                if m.group(1) not in seen: seen.add(m.group(1)); quark.append((m.group(1),m.group(2) or ""))
        others=[k for k,p in PAN if re.search(p,page)]
        budget=budget or _B(); results=[None]*len(quark[:3])
        def work(i,p,c): results[i]=s._qlist(p,c,budget)
        ths=[threading.Thread(target=work,args=(i,p,c),daemon=True) for i,(p,c) in enumerate(quark[:3])]
        for th in ths: th.start()
        for th in ths: th.join(max(0.05,budget.end-time.time()))
        lines,notes=[],[]
        for i,(pid,pwd) in enumerate(quark[:3]):
            if results[i] is None: notes.append("夸克分享解析超时"); continue
            files,ferr=results[i]
            if not files: notes.append(ferr); continue
            eps=["%s$%s"%(s._label(f["name"],f["size"]),"~".join(["q",pid,pwd,f["fid"],quote(f["token"],safe="")])) for f in files]
            lines.append((len(eps),"#".join(eps)))
        if lines:
            lines.sort(key=lambda x:-x[0])
            pf="$$$".join("夸克免登%d集·%d"%(n,i+1) for i,(n,_) in enumerate(lines)); pu="$$$".join(u for _,u in lines)
            if notes: content=(content+"\n注："+"；".join(notes)).strip()
        else:
            if quark: reason="夸克分享解析失败："+"；".join(notes or ["未知原因"])
            elif others: reason="本片只有%s分享，没有夸克分享，免登录线播不了，请换一片"%"/".join(others)
            else: reason="详情页未找到任何网盘分享链接（可能需登录/回复后可见）"
            pf,pu="提示",reason+"$none"; content=(content+"\n"+reason).strip()
        return {"list":[{"vod_id":vid,"vod_name":title or NAME,"vod_pic":pic,"vod_content":content,"vod_play_from":pf,"vod_play_url":pu}]}
    def playerContent(s,flag,play_id,vipFlags):
        pid=str(play_id or "")
        if pid in ("","none"): return {"parse":0,"msg":"该线路不可用，原因见详情页提示，请返回换片/换集"}
        if pid.startswith("http"):
            m=QRE.search(pid)
            if not m: return {"parse":0,"msg":"仅支持夸克分享免登录播放"}
            b=_B(); files,err=s._qlist(m.group(1),m.group(2) or "",b,limit=1)
            if not files: return {"parse":0,"msg":err or "夸克分享解析失败"}
            url,err=s._qdirect(m.group(1),m.group(2) or "",files[0]["fid"],files[0]["token"],b)
            if not url: return {"parse":0,"msg":err}
            return {"parse":0,"url":url,"header":{"User-Agent":GUA,"Accept-Encoding":"identity"}}
        p=pid.split("~")
        if len(p)==5 and p[0]=="q":
            url,err=s._qdirect(p[1],p[2],p[3],unquote(p[4]),_B())
            if not url: return {"parse":0,"msg":err}
            return {"parse":0,"url":url,"header":{"User-Agent":GUA,"Accept-Encoding":"identity"}}
        return {"parse":0,"msg":"无法识别的播放地址，请返回详情页重新进入"}

def _items(page):
    out,seen=[],[]
    seen=set()
    for chunk in re.split(r'class="module-(?:search-)?item"',page or "")[1:]:
        m=re.search(r'vod/detail/id/(\d+)\.html"\s+title="([^"]+)"',chunk) or re.search(r'<h3>\s*<a href="[^"]*vod/detail/id/(\d+)\.html"[^>]*title="([^"]+)"',chunk)
        if not m or m.group(1) in seen: continue
        seen.add(m.group(1))
        pic=re.search(r'data-src="([^"]+)"',chunk); rem=re.search(r'class="module-item-text">\s*([^<]*?)\s*<',chunk) or re.search(r'class="video-serial"[^>]*>([^<]+)<',chunk)
        out.append({"vod_id":m.group(1),"vod_name":re.sub(r"^立刻播放","",_h.unescape(m.group(2)).strip()),"vod_pic":_h.unescape(pic.group(1)) if pic else "","vod_remarks":rem.group(1).strip() if rem else ""})
    return out
def parse_detail_meta(page):
    h1=re.search(r"<h1[^>]*>(.*?)</h1>",page,re.S)
    pic=re.search(r'property="og:image"\s+content="([^"]+)"',page) or re.search(r'module-item-pic">.*?<img[^>]*data-src="([^"]+)"',page,re.S)
    desc=re.search(r'name="description"\s+content="([^"]*)"',page)
    return (_clean(h1.group(1)) if h1 else NAME, _h.unescape(pic.group(1)) if pic else "", _h.unescape(desc.group(1)).strip() if desc else "")
def _home(s,filter=None):
    return {"class":[{"type_id":t,"type_name":n} for t,n in CLASSES],"list":[dict(x) for x in SNAPSHOT]}
Spider.homeContent=_home
Spider.homeVideoContent=lambda s:{"list":[dict(x) for x in SNAPSHOT]}
def _cat(s,tid,pg,filter,extend):
    pg=max(1,int(pg or 1)); page,err=s._fetch("/index.php/vod/show/id/%s/page/%d.html"%(tid,pg),_B())
    v=_items(page) if page else []
    if not v: v=[_err("分类加载失败："+(err or "页面无影片，可能分类不存在"))]
    return {"list":v,"page":pg,"pagecount":999,"limit":90,"total":999999}
Spider.categoryContent=_cat
def _search(s,key,quick,pg="1"):
    pg=max(1,int(pg or 1)); page,err=s._fetch("/index.php/vod/search/page/%d/wd/%s.html"%(pg,quote(str(key))),_B())
    v=_items(page) if page else []
    if not v: v=[_err("搜索无结果或失败："+(err or "未找到「%s」"%key))]
    return {"list":v,"page":pg,"pagecount":999,"limit":90,"total":999999}
Spider.searchContent=_search
def _detail(s,array):
    vid=str(array[0]) if array else ""
    if not vid or vid=="err":
        return {"list":[{"vod_id":"err","vod_name":"加载失败","vod_pic":"","vod_content":"上一页加载失败，请返回重试。","vod_play_from":"提示","vod_play_url":"返回重试$none"}]}
    b=_B(); page,err=s._fetch("/index.php/vod/detail/id/%s.html"%vid,b)
    if not page:
        return {"list":[{"vod_id":vid,"vod_name":"详情加载失败","vod_pic":"","vod_content":"详情页抓取失败："+err,"vod_play_from":"提示","vod_play_url":"详情失败，返回重试$none"}]}
    return s._detail_from_page(vid,page,b)
Spider.detailContent=_detail
