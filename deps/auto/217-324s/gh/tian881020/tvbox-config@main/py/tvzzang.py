# -*- coding: utf-8 -*-
"""电视王：站点公开 JSON 接口，详情含签名 m3u8 直链。自写。"""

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

API="http://api.komovie.xyz/user_api2/"; REF="https://tvzzang5.com/"
class Spider(_Base):
    NAME="[影视]电视王"
    CLASSES=[("0","全部"),("1","电影"),("2","电视剧"),("3","综艺"),("5","动漫")]
    SNAPSHOT=[{"vod_id": "c637ed2cd82411efbcc7d24c1d00000f", "vod_name": "개그콘서트", "vod_pic": "https://sj.xiaoca.top/sj/2026-01-19/176878976053281259.webp", "vod_remarks": "12-20", "vod_actor": "", "vod_content": "매주 새로운 개그를 통해 웃음을 주는 공개 코미디 프로그램"}, {"vod_id": "c638c042d82411efbcc7d24c1d00000f", "vod_name": "냉장고를 부탁해 since 2014", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-22/1795353092153581131.jpg", "vod_remarks": "12-20", "vod_actor": "김성주 / 안정환", "vod_content": "최고의 셰프들이 스타들의 냉장고 속 재료를 활용해 요리 대결을 펼치는 요리 토크쇼"}, {"vod_id": "c63889d8d82411efbcc7d24c1d00000f", "vod_name": "미운 우리 새끼", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-22/1795352940349581130.jpg", "vod_remarks": "12-20", "vod_actor": "신동엽 / 서장훈", "vod_content": "<미운 우리 새끼>는 엄마가 화자가 되어 아들의 일상을 관찰하고, 육아일기라는 장치를 통해 순간을 기록하는 프로그램"}, {"vod_id": "c539ab81db7d11f1a7d6d24c1d00004e", "vod_name": "문무", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-08/1794146397566377193.jpg", "vod_remarks": "12-20", "vod_actor": "이현욱,장혁,김강우,박성웅,정웅인", "vod_content": "600년간 이어진 전쟁으로 혼란에 빠진 삼국. 한 작은 나라가 막강한 적들에 맞서, 분열된 땅을 통일하기 위한 싸움에 나선다."}, {"vod_id": "798b6225f0b511f1a7d6d24c1d00004e", "vod_name": "기프트", "vod_pic": "https://img.smartnote.blog/pp3/2026-12-05/1796479620409685033.jpg", "vod_remarks": "12-20", "vod_actor": "김우빈,서은수,차빈,한시현", "vod_content": "불의의 사고 이후 남다른 능력이 생긴 프로팀 야구 코치가 아마추어 꼴찌 팀인 덕천고 야구부 감독으로 부임하면서 벌어지는 뜨겁고 치열하고 눈물나는 한 시즌의 이야기"}, {"vod_id": "ee669ca2c4b511f1be23d24c1d00004e", "vod_name": "신인감독 김연경2", "vod_pic": "https://img.smartnote.blog/pp3/2026-10-10/1791641900170369271.webp", "vod_remarks": "12-20", "vod_actor": "김연경 / 부승관 / 양효진", "vod_content": "‘신인감독’ 김연경 이제는 ‘경력감독’이 되어 돌아왔다! 더 막강해진 상대와 치열하게 맞서 원더독스의 가치를 세상에 증명하라!"}, {"vod_id": "c6399c08d82411efbcc7d24c1d00000f", "vod_name": "휴먼다큐 사노라면", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-24/1795523287377481801.jpg", "vod_remarks": "12-20", "vod_actor": "", "vod_content": "때로는 생명과도 같은 나의 핏줄, 때로는 원수보다 못한 징글징글한 전생의 업, 가족! 소소하지만 나름의 삶을 지탱하는 '위대한 일상'을 통해 시청자들의 공감하는 '삶의 비법'을 풀어가는 프로그램"}, {"vod_id": "c63837e1d82411efbcc7d24c1d00000f", "vod_name": "이제 만나러 갑니다", "vod_pic": "https://img.smartnote.blog/pp3/2026-07-12/1783864266455543809.webp", "vod_remarks": "12-20", "vod_actor": "남희석 / 김태훈 / 김종민", "vod_content": "탈북, 북송, 그리고 몇 차례의 죽을 고비를 넘기고 이제는 대한민국의 국민으로 정착한 탈북 미녀들! 6.25 전쟁 이후 단절되어 있던 민족의 벽. 아직도 그들을 울리는 남한 사회의 오해와 편견! 남과 북의 화합을 모색하는 소통 버라이어티 프로그램"}, {"vod_id": "30701801882411f18e4dd24c1d00004e", "vod_name": "사랑이 온다", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-22/1795354262969881135.jpg", "vod_remarks": "12-20", "vod_actor": "하석진 / 안희연", "vod_content": "깨진 가족의 파편을 모아 세상에서 가장 따뜻한 인생 한 상을 차려내는 두 남녀의 패밀리 레시피 드라마"}, {"vod_id": "89443dc2ec1f11f1a7d6d24c1d00004e", "vod_name": "보검 매직컬2", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-30/1795975156165083144.jpg", "vod_remarks": "12-20", "vod_actor": "박보검,이상이", "vod_content": "시골 바다 마을에 찾아온 특별한 미용실! 머리도 마음도 새로 단장해 주는 정 많은 형제들의 헤어샵 운영기"}, {"vod_id": "c63b21c8d82411efbcc7d24c1d00000f", "vod_name": "사장님 귀는 당나귀 귀", "vod_pic": "https://img.smartnote.blog/pp3/2025-09-28/12514_1759128623_7151.jpg", "vod_remarks": "12-20", "vod_actor": "정호영 / 정지선 / 박명수 / 엄지인", "vod_content": "일할 맛 나는 일터를 만들기 위한 대한민국 보스들의 자발적 자아성찰 프로그램"}, {"vod_id": "c63a87c4d82411efbcc7d24c1d00000f", "vod_name": "런닝맨", "vod_pic": "https://img.smartnote.blog/pp3/2026-11-22/1795349921781681114.jpg", "vod_remarks": "12-20", "vod_actor": "유재석 / 지석진 / 김종국 / 하하", "vod_content": "[기획의도 by 유재석] 버라이어티 예능이 점점 사라지고 있는 요즘 10년 넘게 일요일 저녁을 책임지고 있는 대한민국 대표 버라이어티 중 하나. 이 프로그램은 수많은 스타와 멤버들이 함께 미션을 하는 것이 특징이며 특히 이 프로그램은 예능의 많은 요소 중 오로지 '웃음'에 집중한다."}]
    def _v(self,x):
        return {"vod_id":str(x.get("id") or ""),"vod_name":x.get("title",""),"vod_pic":x.get("image") or "",
                "vod_remarks":str(x.get("update") or ""),"vod_actor":x.get("star",""),"vod_content":x.get("intor","")}
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            d=_json(API+"type?mark=tvzzang&type0=%s&type1=0&type2=0&type3=0&type4=0&order=0&page=%s"%(tid,pg or 1),5,REF)
            lst=[self._v(x) for x in (d.get("data") or {}).get("list") or []]
            return _page(lst or [_err("接口返回空 code=%s"%d.get("code"))],pg,d.get("pagecount") or 1)
        except Exception as e: return _page([_err(e)],pg,1)
    def searchContent(self,key,quick=False,pg="1"):
        try:
            kw=urllib.parse.quote(str(key or ""))
            d=_json(API+"disp?type=search&mark=tvzzang&keys=%s&type0=0&type1=0&type2=0&type3=0&type4=0&order=0&limit=30&page=%s"%(kw,pg or 1),5,REF)
            data=d.get("data") or {}
            lst=[self._v(x) for x in (data.get("list") if isinstance(data,dict) else []) or []]
            return _page(lst or [_err("搜索无结果 code=%s %s"%(d.get("code"),d.get("msg","")))],pg,d.get("pagecount") or 1)
        except Exception as e: return _page([_err(e)],pg,1)
    def detailContent(self,ids):
        vid=self._ids(ids)
        try:
            d=_json(API+"detail?mark=tvzzang&top=8&id=%s"%vid,12,REF)
            m=(d.get("data") or {}).get("detail") or {}
            eps=[]
            for i,p in enumerate(m.get("play1") or []):
                if p.get("url"): eps.append("%s$%s"%(_clean(p.get("tit")) or ("第%d集"%(i+1)),p["url"]))
            return {"list":[{"vod_id":vid,"vod_name":m.get("title",""),"vod_pic":m.get("image") or "",
                             "vod_year":str(m.get("year") or ""),"vod_area":m.get("country",""),"vod_actor":m.get("star",""),
                             "vod_director":m.get("director",""),"vod_content":m.get("intor",""),
                             "vod_play_from":"电视王直链","vod_play_url":"#".join(eps)}]}
        except Exception as e: return {"list":[dict(_err(e),vod_play_from="",vod_play_url="")]}
    def playerContent(self,flag,ids,vipFlags=None):
        url=self._ids(ids)
        if ".m3u8" in url: return {"parse":0,"jx":0,"url":url,"header":{"User-Agent":UA,"Referer":REF},"format":"application/x-mpegURL"}
        return {"parse":0,"jx":0,"url":"","header":{},"msg":"播放地址为空"}
