# -*- coding: utf-8 -*-
"""夸克推送（哈基米132 type4 so.yinpai.xyz）：盘搜API搜索/详情，夸克分享匿名展开免登录直连。自写，2026-12-21实测。"""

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

API="https://so.yinpai.xyz/api.php?type=quark"
HOT=["狂飙","电影","剧集","短剧","动漫","综艺"]
def _api(params,timeout=5):
    d=_json_req(API+"&"+urllib.parse.urlencode(params),timeout)
    if not isinstance(d,dict): raise Exception("盘搜接口返回异常")
    return d
def _items(d):
    out=[]
    for x in d.get("list") or []:
        out.append({"vod_id":str(x.get("vod_id","")),
            "vod_name":re.sub(r"https?://\S+","",str(x.get("vod_name",""))).strip()[:80],
            "vod_pic":x.get("vod_pic",""),"vod_remarks":x.get("vod_remarks","")})
    return out
class Spider(_Base):
    NAME="[影视]夸克推送"
    CLASSES=[(h,h) for h in HOT]
    SNAPSHOT=[{"vod_id": "8ADzK6TpxcTaCddqnv5om9xeSCUihri2ZvDxem0jjJVZDE-4nAHRJccyfgASQO4HJpXgh5-tYUUOpXGNvjqo4cirCrbAudtQj37dpL6V-68sVz9mEheMJeChXzQMd8sBGXmecb0-aELGgFNtZwB3ugO1BS9Sg81A_OaEzxt1fvsObvroy8_jIgiMvOTjV9oYxqQ-h_HIShM-HqY2V3nD_gcNLREmD5Hoi6bLR_5c6E8DUaxqtcwvoHzfcW5DxhkcotnceqT24_0F7X4O-wBJD5WuHPAr0Az2SMb4Hn0wgTnI1L0r3GUwNWS7pSpxJi1xM4gI0FLdOjNjqwOr79kVPA", "vod_name": "094800-冲喜嫁人后战死的亡夫回来了 (126集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-06"}, {"vod_id": "WYrA2dMwHcx52oUiROnQMaorFdTlIq35OtMaLKMQhM-AVN_6pTnwxHqqhIlvEso58oYU_tiCy0KJ4dfxWJ8ah94KVMJYY2Lljt20Mszjh1FTHs1aUL0omFHbPS5s8MxWhjZQWVkZFi5XdAaSFdkNIiC7SmOow5zTr1v5uxbMPcGhS8zH_YqSutKulfkdTDW8vsK8TSIGJKLypACG4xxI6U_cOgvcJxx2sJPCksmMQNKYGGxZbU3ZtrkeNOwYD3XpgcmeZwvi7F6W15dQF-h2Z1EAyO5ZbhGfxDW7HnRi5C24A-9QeemCsbQi1uXDLvnNqx9AwGI8F5u0bPcEgD1Nrw", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "o9OY4LaVMFP-BfdaBLbqAF1mWaTHvXhff5hM8ZMSDk6du9GL49h8HI7I76_JX4lq-1hUctBmnVbzUqvQmuXhRmWwopPcsuKoFVBEJiFTjRoj1vo-pniK44cLuHzFb2BnpfOhO3s2ogFoQ0-ILP30061KJSfs_6iq9_w6s4-wvubmuRptQhrI9VzX2m_MIxpwHeMvnyN3RLzjV1IUTHaJaOmWmwwqA1E_mnJsBRH3b6QBkuXjran_Q5Ky8Gcn9k5mKjnDQbQvGSbzsQtvKx1M_CY2d6gsdV7KVp7tQVLX0JHqWHqIFdfAXxqyoGmASP4YaMYezvSINiSzOdHaNxCtHA", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "EzcA-BVQqaOafs3fic36najmv1ySfzTvbBbXuRPXh5j3cOrNc_hGJEKVJln8O6WwV1_UNgakFHdJSqpZia8bzxsJpUarypyXxrgCNTUVjloeGeujM0j7ZMSY5iT8C8C7tgorneJl2OOn1v8sZ_8p4hdZwcLtk2BMYG3NBxtjxi7uy2C2Px9w1SzqeXjMG3_SN4ErtKIE9SxB6HxHMkaDcsoABL8kPYlMOLe1wBHAjVdJxDlnO6J9k426NFw9w3GRcE87iRsVM7Adp9HjB625ooQEYAr_2dYIPa0nI4hy_a3KqcH0rAx1h7TBliD3mxzqXrcfOjYcir-P1aqI9YGI0A", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "FW4PZW9SozzQhIGWAja9BXVtekGlUnJESNS3z-DNeNU229AYb8KyupbhUN9dmcVVq-Nlla-BnyARgzIHORylXv3oPOhKif58c43f2h4-VVbVBo5YtE65hTTQUMlSMvPXvpBa7jMhe7JvU1bZ4tNWSsaeuhcDc8xrPd3KCN-KLTZgDZrZ528pXYbe5u7-lmyoydkc2expYsFoqQl9l1QU7jA2rJACsyMl0VcQk2xs6SoIJ91H3kNiQ_R_kCyf-rol5ZEor82uzF-zX_fZNue-yr9hOLzNmUz30XybERfgoce99PXAyfeXJmT6uDgVkFlOFUXaoac_2o3oxk8D3k3i4g", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "j9Lj4Yjs1l2CFBbyC7oDLHNc2az20q2k42MMTn5Q30R0aLuN10lxKxMAlo8bFrqJsrqVQpd7qizcq60Ocy5-z3NQUcI3gCcdP3Vg28IEplmPckay1CVuNVKuxO4kH3ikZenxzPI_yWMnwdSQyd23SoW-2SpEz3WsbBAqEZJlxY3Jxso9JQz6KYGqtaH3kv5OmUgoHbEI1SXf-1eSJbutHvwaqMN6kujq68T4bBYNlIpbCqlII2ODbjVoUb6ojkqpIYxcVWpDCphb8FZosNwJvDgHwATZpfdKBL3gG3wkBdY_cAPjFrhm1Z7jhXUfY5Zi54zabvxz7XElteM60NbOaA", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "TpZJSapSv5FQd70-dfCcKUZl9l_0GJfPxkrvYQ8ZqSPYqQhtiAhx2rzvnPtJqnEuJOfhVIZJQ45kCJ-JhFtmzw6149SMEgMzpcyN9U0kTiZ9-j9xu31SnLrvz8kk0IWs9RuTfnevTNRdvPIE42gRDV5UUINZ2D3GgJFlB8_Kn1drDtNArd-lZrkOFJ6cpKjoNFUDi-XaXt6eId2kVIBdB_l65yqYCTKS8IQr-CpHCXluGtmqI9qCMLL-LzPyNz1sUdwNfXQikHP7GfMN53rcdiS29ZyOVbDWqwnFNKESwIf_MIfl5FwaEG2otCexE3OY85h5SzVQx9ixzdbUXB1QiQ", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "DrJm9rS9MfIFR20vtXFB7LSfmYMljih1y7tvHmEce_tgQs6Z5rQnxpQaz96tMxskoc0XwtOasacpk2fs_g0Kzln5Ojr5zUR-CHMqeAPRWMi_Mq_KS2wPCNOg15ljNT_NTyiCISGo_UfQiKlaOueMDIQB2_V6D3O1IhNHhoUFL72yIhqJpM_J292rSYgcEFr3aW4UG-CAU8LKkc3Il5bejLCHGv14req-gHHMRETe7DyAhXS80bu0lsjoi5cNfWO1FSgt9GWzRBVFbinFPkDBn-Kf9cTPLHXMpd5l0cky2P5LncvuPpNexiF-70aTQFogDbBF35eeL4E7jFH7Hq0njQ", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "kv3SSwh4V3-Bl28CMcplbEo1XU78cRfs2HRdyAWtbyCuPMYpyKvcvq1jujcXHVrdQ6mA20_Ejzk4OUfrh3vKuSKYOOYRGvAUVmoEZMm9FjdJeRI8tKtRfW9wXdQX5ri9ubXNXyOpjDAtnB-na1Q6aMfdxY48PHqqkQva5WPpHTdipwvod_naGzBrDYZqhWsB5nTGuo8nhkCrhyVJNtCE5D-z0etqLXIG1YfP4JYsaG2lhklkAqIOYJXL1R9LuQoSPNCBu5143cpuQzajCuoh69Ms2xphQ6kTa4UWNw0X-S-8gF6dm_zGQZZ1lNDqIkhEZYTVsYSeuR6wf0JdGJ8tHA", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}, {"vod_id": "ovz1jYxhbLlyoR_7xd3Ayhe_Z59yzX0WtW1o7Jp40jvWDsJDjdwQsh7cevxF9Cs16AtYIfQpSvFLAGCLW4OsoIrFCaLnpjo6wX-HYVMk4BAWlL_2Bw4TSUoebhTeRr62sQh4bj_-FcFVn-AUO_1J8uG9CQtdtyTlHvS6cnzb9mf-iwUkdZ5l7HE_5m2RaLwirGOAmCN6b5kgju79sv3-kRLsDs4MR4oY3Zpd5vf1z2PgC68Z6wIZDq4UD4PjWAV848S5EKi1sYfY0lRWi7UNWNOlUHi9Oy8UKzNUWsSNhiJ2PChDZ7eU0EbD3Nbfl-SbeSLCUTsbXKNzmnfCpyuhpQ", "vod_name": "093980-重生后我抱着老公大腿不撒手 (75集)", "vod_pic": "https://pic.rmb.bdstatic.com/bjh/3eaf6058614/250519/c05409394535206d19bc310f98c1c7b1.png", "vod_remarks": "quark-2026-12-03"}]
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        return self.searchContent(tid,False,pg)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            lst=_items(_api({"wd":str(key or "")},5))
            return _page(lst or [_err("无搜索结果")],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try:
            d=_api({"ac":"detail","ids":vid},12)
            x=(d.get("list") or [{}])[0]
            name=re.sub(r"https?://\S+","",str(x.get("vod_name","盘搜资源"))).strip()
            play=str(x.get("vod_play_url",""))
            links=dict.fromkeys(re.findall(r'https?://[^\s$#]+',play))
            shares=[("",l) for l in links]
            if not shares: raise Exception("详情无分享链接")
            return _detail_from_shares(vid,name,x.get("vod_pic",""),shares)
        except Exception as e:
            return {"list":[{"vod_id":vid,"vod_name":"⚠ 详情失败："+str(e)[:80],"vod_pic":"","vod_play_from":"失败","vod_play_url":"重试$"}]}
