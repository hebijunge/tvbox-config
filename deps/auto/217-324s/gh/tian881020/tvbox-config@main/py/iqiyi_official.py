# -*- coding: utf-8 -*-
"""爱奇艺官方：360影视聚合接口按平台过滤，播放为官方页面 parse=1 待壳解析。自写。"""

import json, re, ssl, urllib.request, urllib.parse, html as _html
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
_CTX=ssl._create_unverified_context()
try: _CTX.set_alpn_protocols(["http/1.1"])
except Exception: pass
def _get(url,timeout=5,ref="",cookie=""):
    h={"User-Agent":UA,"Accept":"*/*","Accept-Language":"zh-CN,zh;q=0.9"}
    if ref: h["Referer"]=ref
    if cookie: h["Cookie"]=cookie
    last=None; best=b""; final=url
    for _try in range(3):
        try:
            req=urllib.request.Request(url,headers=h)
            with urllib.request.urlopen(req,timeout=timeout,context=_CTX) as r:
                final=r.geturl()
                try: data=r.read()
                except Exception as e: data=getattr(e,"partial",b"") or b""
                if len(data)>len(best): best=data
                if data and len(data)>=len(best): return data.decode("utf-8","ignore"), final
        except Exception as e:
            last=e; part=getattr(e,"partial",None) or b""
            if len(part)>len(best): best=part
    if best: return best.decode("utf-8","ignore"), final
    raise last or Exception('empty response')
def _json(url,timeout=5,ref="",cookie=""):
    last=None
    for _i in range(3):
        t,_=_get(url,timeout,ref,cookie)
        try: return json.loads(t)
        except Exception as e: last=e
    raise last
def _clean(s): return _html.unescape(re.sub(r"<[^>]+>","",str(s or ""))).strip()
def _err(reason):
    return {"vod_id":"__err__","vod_name":"\u26a0 \u52a0\u8f7d\u5931\u8d25\uff1a"+str(reason)[:80],"vod_pic":"","vod_remarks":"\u8bf7\u7a0d\u540e\u91cd\u8bd5/\u6362\u7f51\u7edc"}
def _page(lst,pg=1,pc=1):
    return {"page":int(pg),"pagecount":int(pc),"limit":len(lst),"total":len(lst),"list":lst}
class _Base:
    NAME=""; CLASSES=[]; SNAPSHOT=[]
    def getName(self): return self.NAME
    def init(self,extend=""): pass
    def getDependence(self): return []
    def homeContent(self,filter=None):
        return {"class":[{"type_id":str(a),"type_name":b} for a,b in self.CLASSES],"filters":{}}
    def homeVideoContent(self): return {"list":list(self.SNAPSHOT)}
    def manualVideoCheck(self): return False
    def isVideoFormat(self,url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)",str(url or ""),re.I))
    def localProxy(self,param=None): return [404,"text/plain",b"no proxy",{}]
    def action(self,a=""): return ""
    def destroy(self): pass
    def _ids(self,ids):
        if isinstance(ids,(list,tuple)): ids=ids[0] if ids else ""
        return str(ids or "")

SITE='qiyi'; LABEL='爱奇艺'
class Spider(_Base):
    NAME="[影视]爱奇艺官方"
    CLASSES=[("1","电影"),("2","电视剧"),("3","综艺"),("4","动漫")]
    SNAPSHOT=[{"vod_id": "1|fqfmaRH8QnrASx", "vod_name": "抓特务", "vod_pic": "https://p0.qhimg.com/d/dy_180dbcd5a8635102d926f6387993700e.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|haXkaRH8Qnb8SB", "vod_name": "镖人：风起大漠", "vod_pic": "https://p5.qhimg.com/d/dy_d6b1644e97e7adfa402714bb05a0d702.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|hKPiZRH4QHP7Tx", "vod_name": "战狼2", "vod_pic": "https://p0.qhimg.com/t01cf5c3a769c367ee6.jpg", "vod_remarks": "2017", "vod_year": "2017"}, {"vod_id": "1|gqPpYRH8QXn1Sx", "vod_name": "猎枭风暴", "vod_pic": "https://p3.qhimg.com/d/dy_8d5a9218637cf607e35a09eff1451635.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|faXnYhH8Qnr3SB", "vod_name": "速战速决", "vod_pic": "https://p6.qhimg.com/d/dy_cc6ed291700c55ad0f85b5d01dddbde0.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|haLqZkDAS0X1TR", "vod_name": "四渡赤水", "vod_pic": "https://p8.qhimg.com/d/dy_7e9729c7d957b736ed6898a8bb2c4ea6.jpg", "vod_remarks": "1983", "vod_year": "1983"}, {"vod_id": "1|gqfmZBH8Qnr1Tx", "vod_name": "火遮眼（普通话）", "vod_pic": "https://p3.qhimg.com/d/dy_e4bd4dc66984dd5887d8bc4bf40f3499.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|gqfkYRH8R0H5TR", "vod_name": "出入平安", "vod_pic": "https://p5.qhimg.com/d/dy_9090f4a50e4f3144a48e162f4b2c768f.jpg", "vod_remarks": "2026", "vod_year": "2026"}, {"vod_id": "1|gKfkYRH8QXX2TR", "vod_name": "魔法蓝精灵（普通话）", "vod_pic": "https://p4.qhimg.com/d/dy_cd873389aec8b37eb86fe9f4d7563d6e.jpg", "vod_remarks": "2025", "vod_year": "2025"}, {"vod_id": "1|gafmZRH7S0T2Th", "vod_name": "三大队", "vod_pic": "https://p0.qhimg.com/d/dy_bdaff6a27d70ff87e3358094b0b8cedc.jpg", "vod_remarks": "2023", "vod_year": "2023"}, {"vod_id": "1|g6fnZhH4SHT0UB", "vod_name": "我不是药神", "vod_pic": "https://p0.qhimg.com/t018839bbcde726cc55.jpg", "vod_remarks": "2018", "vod_year": "2018"}, {"vod_id": "1|f6PmZkQsQXn7Sh", "vod_name": "一眉道人", "vod_pic": "https://p2.qhimg.com/d/dy_71f27d67a027e11fa35174d014dd3cb0.jpg", "vod_remarks": "1989", "vod_year": "1989"}]
    def _movies(self,cat,pg):
        out=[]; seen=set()
        pages=[pg] if not SITE else [pg*3-2,pg*3-1,pg*3]
        for p in pages:
            d=_json("https://api.web.360kan.com/v1/filter/list?catid=%s&pageno=%s"%(cat,p),5)
            for m in (d.get("data") or {}).get("movies") or []:
                if SITE and SITE not in (m.get("playlink_sites") or []): continue
                if m.get("id") in seen: continue
                seen.add(m.get("id"))
                pic=m.get("cdncover") or m.get("cover") or ""
                if pic.startswith("//"): pic="https:"+pic
                out.append({"vod_id":"%s|%s"%(cat,m.get("id")),"vod_name":m.get("title",""),"vod_pic":pic,
                             "vod_remarks":("更新至%s集"%m["upinfo"]) if m.get("upinfo") else str(m.get("pubdate",""))[:4],
                             "vod_year":str(m.get("pubdate",""))[:4]})
        return out
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            lst=self._movies(str(tid),int(pg or 1))
            return _page(lst or [_err("该分类暂无%s片源"%LABEL)],pg,int(pg or 1)+1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        # 360 搜索页本机不可达时只在热榜内匹配，并明说
        try:
            kw=str(key or ""); out=[]
            for cat,_n in self.CLASSES[:2]:
                for v in self._movies(cat,1):
                    if kw and kw in v["vod_name"]: out.append(v)
            return _page(out or [_err("360搜索接口不可达，热榜内无「%s」，请用分类浏览"%kw)],pg,1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        if vid=="__err__": return {"list":[dict(_err("上一步加载失败"),vod_play_from="",vod_play_url="")]}
        try:
            cat,eid=vid.split("|",1)
            d=_json("https://api.web.360kan.com/v1/detail?cat=%s&id=%s"%(cat,eid),12)
            m=d.get("data") or {}
            eps=m.get("allepidetail") or {}; links=m.get("playlinks") or {}; pld=m.get("playlinksdetail") or {}
            froms=[]; urls=[]
            sites=[SITE] if SITE else list(dict.fromkeys(list(eps.keys())+list(links.keys())+list(pld.keys())))
            for s in sites:
                items=eps.get(s) or []
                if items:
                    froms.append(s); urls.append("#".join("第%s集$%s"%(i.get("playlink_num") or (n+1),i.get("url","")) for n,i in enumerate(items) if i.get("url")))
                elif links.get(s) or (pld.get(s) or {}).get("default_url"):
                    froms.append(s); urls.append("播放$"+(links.get(s) or pld[s]["default_url"]))
            pic=m.get("cdncover") or ""
            if pic.startswith("//"): pic="https:"+pic
            vod={"vod_id":vid,"vod_name":m.get("title",""),"vod_pic":pic,"vod_year":str(m.get("pubdate",""))[:4],
                  "vod_area":",".join(m.get("area") or []),"vod_actor":",".join(m.get("actor") or []),
                  "vod_director":",".join(m.get("director") or []),"vod_content":m.get("description") or m.get("comment") or "",
                  "vod_play_from":"$$$".join(froms),"vod_play_url":"$$$".join(urls)}
            if not urls: vod["vod_remarks"]="⚠ 无可用播放线路"
            return {"list":[vod]}
        except Exception as e: return {"list":[dict(_err(e),vod_play_from="",vod_play_url="")]}
    def playerContent(self,flag,ids,vipFlags=None):
        url=self._ids(ids)
        if not url.startswith("http"): return {"parse":0,"jx":0,"url":"","header":{},"msg":"播放地址为空"}
        # 官方平台页面，交壳解析/嗅探
        return {"parse":1,"jx":1,"url":url,"header":{"User-Agent":UA}}
