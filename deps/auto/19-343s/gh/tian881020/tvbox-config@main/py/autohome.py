# -*- coding: utf-8 -*-
# [影视]汽车之家 自写源（公开网页/API，单文件 Spider）
import re, html, json
try:
    import requests
except Exception:
    requests=None
UA="Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
CATS=[('5', '评测体验'), ('7', '海选导购'), ('4', '新车资讯'), ('23', '用车攻略'), ('28', '二手车'), ('24', '改装车'), ('9', '自驾旅行'), ('14', '越野')]
SNAPSHOT=[{'vod_id': '27149594|F8723E41EE7133826F15C4841F4F2CE2', 'vod_name': '上汽大众ID.ERA 5X动态实测｜好开又好玩的纯电SUV', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g36/M05/15/81/240x133_q100_c43_autohomecar__pIYBAGsn7OOATp7cAB0fHPGruaY804.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149594|EDDB16124264256D6F15C4841F4F2CE2', 'vod_name': '奕境X9试驾体验：好开舒适坐到位！能照顾全家人的大六座幸福旗舰', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g36/M06/15/4B/240x133_q100_c43_autohomecar__pYYBAGsn5VSAT1ltAB40oy14qZ0405.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149534|109B2417035E4C5B6F15C4841F4F2CE2', 'vod_name': '有闪充！海狮 08EV 冬日长途依然轻松跑', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g35/M07/15/4A/240x133_q100_c43_autohomecar__ooYBAGsn50yARC-HADduz3TJWSM572.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149548|0E29A6A41D21FCD16F15C4841F4F2CE2', 'vod_name': '风云A9L！15万C级旗舰有多香', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g35/M02/15/3A/240x133_q100_c43_autohomecar__ooYBAGsn5CSAGhUEABT2b1K-qVs669.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149503|B4122BB77820AFA86F15C4841F4F2CE2', 'vod_name': '聊聊新普拉多LC250的底盘在越野赛道的表现。', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g35/M05/15/37/240x133_q100_c43_autohomecar__oYYBAGsn4vSAUh_EABox2gZdowI449.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149489|46F6D309FFABE0936F15C4841F4F2CE2', 'vod_name': '20多万买它值吗？魏牌高山8HEV城中村烂路实测', 'vod_pic': 'https://car2.autoimg.cn/cardfs/product/g34/M06/DE/6D/240x133_q100_c43_autohomecar__ChtpWGrsOdKAMAV7ACfQ___MXBw550.jpg', 'vod_remarks': '汽车之家'}, {'vod_id': '27149469|29128370014C2E7F6F15C4841F4F2CE2', 'vod_name': '两把进两把出！5米3大车极限车位泊车，90%司机都服了', 'vod_pic': 'https://car3.autoimg.cn/cardfs/product/g34/M08/E2/70/240x133_q100_c43_autohomecar__ChxpWGrsOdOAU3nzACctBXvV7JQ073.jpg', 'vod_remarks': '汽车之家'}, {'vod_id': '27149468|360D00BEE80C62496F15C4841F4F2CE2', 'vod_name': '智驾闯关城中村：行人逆行临停车，它竟自己开过去了？', 'vod_pic': 'https://car3.autoimg.cn/cardfs/product/g34/M05/E2/72/240x133_q100_c43_autohomecar__ChxpV2rsOdOAYSj4ACQXu_MNZs8547.jpg', 'vod_remarks': '汽车之家'}, {'vod_id': '27149467|BA338494EE2FBC496F15C4841F4F2CE2', 'vod_name': '村路NOA实测：大车穿窄巷，比人工还稳？', 'vod_pic': 'https://car3.autoimg.cn/cardfs/product/g34/M08/E2/70/240x133_q100_c43_autohomecar__ChxpWGrsOdOAU3nzACctBXvV7JQ073.jpg', 'vod_remarks': '汽车之家'}, {'vod_id': '27149464|D34DF8DED7B56B976F15C4841F4F2CE2', 'vod_name': '广州老城区实测高山8 HEV，智能驾驶能搞定吗？', 'vod_pic': 'https://car2.autoimg.cn/cardfs/product/g34/M06/DE/6D/240x133_q100_c43_autohomecar__ChtpWGrsOdKAMAV7ACfQ___MXBw550.jpg', 'vod_remarks': '汽车之家'}, {'vod_id': '27149466|A597E797A13CC9526F15C4841F4F2CE2', 'vod_name': '机械增压的老奔驰W211开起来怎么样？', 'vod_pic': 'https://cjh2.autoimg.cn/chejiahaodfs/g36/M0B/15/16/240x133_q100_c43_autohomecar__poYBAGsn2zyAJQ5SABclIG57VQA710.png', 'vod_remarks': '汽车之家'}, {'vod_id': '27149386|39CCDD7E72E05F4C6F15C4841F4F2CE2', 'vod_name': '提前2公里变道，这智驾比老司机还稳？', 'vod_pic': 'https://car2.autoimg.cn/cardfs/product/g34/M06/DE/6D/240x133_q100_c43_autohomecar__ChtpWGrsOdKAMAV7ACfQ___MXBw550.jpg', 'vod_remarks': '汽车之家'}]
class Spider:
    def __init__(self):
        self._cache={i["vod_id"]:dict(i) for i in SNAPSHOT}
    def getName(self): return '[影视]汽车之家'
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

    def _list(self,tag):
        r=self._get("https://chejiahao.autohome.com.cn/tag/%s"%tag,"https://chejiahao.autohome.com.cn/")
        items=[];seen=set()
        for block in re.split(r'data-infoid="',r.text)[1:]:
            m=re.match(r'(\d+)"',block)
            if not m: continue
            bid=m.group(1)
            tm=re.search(r'<div class="title">(.*?)</div>',block,re.S)
            vm=re.search(r'videoShow\("([0-9A-F]+)"',block)
            pm=re.search(r'data-original="([^"]+)"',block)
            if not tm or not vm or bid in seen: continue
            seen.add(bid)
            items.append({"vod_id":bid+"|"+vm.group(1),"vod_name":html.unescape(re.sub(r"<[^>]+>","",tm.group(1))).strip()[:100],"vod_pic":pm.group(1) if pm else "","vod_remarks":"汽车之家"})
        return items
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            if int(pg)>1: return self._page([],pg)
            items=self._list(str(tid))
            if not items: raise RuntimeError("标签页无视频")
            return self._page(items,pg)
        except Exception as e: return self._err(e)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            items=[]
            for tag,_ in CATS[:4]:
                try: items+=self._list(tag)
                except Exception: pass
            items=[i for i in items if str(key) in i["vod_name"]]
            if not items: raise RuntimeError("标签扫描未找到「%s」"%key)
            return self._page(items[:40],pg)
        except Exception as e: return self._err(e)
    def detailContent(self,ids):
        vid=self._id(ids); c=self._cache.get(vid,{})
        return self._detail(vid,c.get("vod_name","汽车之家视频"),c.get("vod_pic",""),[("播放",vid)])
    def playerContent(self,flag,ids,vipFlags=None):
        vid=self._id(ids)
        try:
            biz,mid=vid.split("|",1)
            r=self._get("https://p-vp.autohome.com.cn/api/gpi","https://chejiahao.autohome.com.cn/info/%s"%biz,{"mid":mid,"ft":"mp4","strategy":2,"callback":"cb"})
            m=re.match(r"cb\((.*)\)\s*$",r.text,re.S)
            d=json.loads(m.group(1)) if m else r.json()
            qs=((d.get("result") or {}).get("media") or {}).get("qualities") or []
            if not qs: raise RuntimeError("播放接口无清晰度列表")
            best=max(qs,key=lambda q:q.get("value",0))
            return self._play(best.get("copy",""),"https://chejiahao.autohome.com.cn/")
        except Exception as e:
            r=self._play(""); r["msg"]=str(e)[:150]; return r
