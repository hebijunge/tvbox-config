# fixC: no-prefetch, two-hit-blacklist, good-host-first-retry, cover proxyUrl img + separate img pool(sem4)+cache, player no-probe
# av123_v5 cover-direct: icdn.123av.me direct+@Referer (was proxy-only); proxy kept fallback. v4: v3+分类补全(genres按部数收200,剔除未成年/乱伦/偷拍/非自愿);封面/镜像/预取不变
import base64,html,zlib
import json
import re
import sys
import threading
import time
from urllib.parse import quote,urlparse,parse_qs
sys.path.append('..')
from base.spider import Spider
class Spider(Spider):
 _PAGE_CACHE={}
 _GOOD=''
 _BAD={}
 _SESSION=None
 _LOCK=threading.Lock()
 _FAIL={}
 _IMG_SESSION=None
 _IMG_SEM=threading.BoundedSemaphore(4)
 _IMG_CACHE={}
 def getName(self):
  return '123AV'
 HOSTS=('https://123av.com','https://njav.tv','https://123av.me','https://njav.org')
 CLASSES=[('new','最新'),('hot','热门'),('recent','最近更新'),('all?sort=today','今日趋势'),('all?sort=week','本周趋势'),('all?sort=month','本月趋势'),('censored','有码'),('uncensored','无码'),('uncensored-leaked','无码流出'),('genres/creampie','中出'),('genres/big-tits','巨乳'),('genres/married-womanhousewife','人妻'),('genres/amateur','素人'),('genres/e22f5b4c15','口交'),('genres/beautiful-girl','美女'),('genres/slender','苗条'),('genres/slut','荡妇'),('genres/threesome-foursome','3P/4P'),('genres/squirting','潮吹'),('genres/paizuri','乳交'),('genres/cowgirl','骑乘'),('genres/handjob','手交'),('genres/facial','颜射'),('genres/anal','肛交'),('genres/f0f0e4571c','女同'),('genres/7889ef8307','角色扮演'),('genres/ol','OL'),('genres/uniform','制服'),('genres/massage-reflex','按摩'),('genres/big-ass','美臀'),('genres/deep-throat','深喉'),('genres/bukkake','群射'),('genres/pantyhosetights','连裤袜'),]
 _C='c-l=@+g97g8or;W*e{^fv`yOda<A39uI`KOy?Q^E#<q&2aW#^OyL7?HfH@ixFeDHlU``3AK)~1>UPd#L-(r6wi?nMI!UAdj`TzerS#XCBbAKq3^DA+;8{cop*Q2Ctm&!)f7B=^y{>L@dsgnYuVPF?S$0+!Wia<ok!$N#}NlM)Ni%0VGy_%g*c0Q@?4zcW#?ea*ioXe9||L9Zt<(;h05;HW1xMLal|I9MHz>og(zuyRZWjdj-t1L=pKgs!R!mG?To*QKz`XYKR&lgqeI_|aO&J1zbuvMnM6{(w#@$E%kQj}>G2UbEMYEiO&pRO+u%cm}l)byfk91va5H-s$$=121O3P;I<Cca3;p`K@Zr6|4|mD9__MR%cJpn>i_ojO+ab3(1q!Hcy>PIc4!L*nvK@W1#_7|Hz!HGZjDi^QXD1?8G2>FF`CxEZ?43n<=6y2tW<C234y0;uGmRw$x$`b~fBij+eazZn!u9^R)97eugEM!;(#QsedXdN)}(lJy%>pgt>5b0|`+ZP{+g$+|qBAVua<hZ!b!99CimZf>D!B=-*F$-Zn~CU3U>xw<e2xH*K~J+7rwBcw!~D1F$K`?rMqCEWC3FYfN?VY)24%}9^%pp3y4SzwDY6OpWA5v$4is%+nrAzKLjFH#F_+3XREp@K2M(^R)V`Wkp5x@i7B#yQd-Kg8R_wzy+5hZTG~z*tAG<@lm(&I5!0xG#FjaF*5|0V+SJ83A>M^ybsE6XG)w_|!(bYIaR+ZV_s_%s?YlxKYyE?C)G_@ZO)|L=l+Wt=LXJ=+6)Rk%nwerw>a+V1i#!9oSy&E5d=hbi6}Kp;L)u^F7`o4$lq%@YVHaHP=u}M+Dd{0IEQi5Qbi!9sp3*-(83wTk>#?pieXKZPRe6S++gQ_RSYLb2xZk?Jg4$7XH8^c2y4}?)1`wvGiavJy<4HyWrD+`;nSE)34y+3<a{eAnR@7+MbR38!i{rHluWPBH11#74CZi*o*%CJ1`L6t&t)?r`H&20L@KhTXv)W{z|@mUMSKZ3WaZ<M?d^T3f!}3iA8FDGU+XmD)nt3-QcDfR<hAyD9wrFU_Kq4i#u<LSq=*YtncA89bYA(Z+qEO!z>6iqvZLc+`CBjN1t#SFbqHwuzjgk)@5g!6zq~=+2&9=1bp=mk-Rxn+W=%3Se*OpRfP)%wol*4z19B4X8?=Tc<7akVY|rw{t3mF<bH2}o|+-3lQC*Rp5FG?KM*l&yCSrKmCMU?XBTtzOPC$Toorvpy$J$jIhokaEs-L%p%p{6r==u$yPl5CrDJ=V^+6f(<%%)~#};=7B-FUjZ46-Z1a-6llxV2CSi2XgnblvDH#Y>Y8lvLs@u<#`x@?fDZ*b44MZf<RcV5ej_qZ#gxR|<Vsq?G6p}$En%(LU}#^Ua&-Yyv9K_*%D4Q2M^?neSpV4hXmV$kNv^<-lUc<O&xf&>N3_!gHxOQtV~ehBz7hge{I|4cl8CRkub-#`22`LnpUOPmZfHp`U=?ds9FPgg)kxBw|~{<Uj0I-6c!q9t@gD)?Q1#T-t7NyI}_Xt|zr&mbHw_i(f2IkhpbzFcL;VjZ9l%0V0-Z{quHt=r5+sgOb5qV)bOZG6U6w6d2phSJ?Ss8a#3A)-T3GCipssYp#Ip*?_L|HDRq^F#l5DZX7JC5H-u<CBfM{>p}CCY*%18JSK$!dgVZrk<fCErW0SQa0yuZF@O{re6N?FZAV7+tPoGdy_ei^hEb2^e{{wR-9~L@xyL5nm>3U!b~*fOb1vt!b+4hZm|^zZAOboHLhj*c3``IhSUKp4OAOgFACbO%Pg1#+M<?)7v%h9-jeBasE!3K)K|_(R<eBuW_GOmE7e>BRiWX+C^($E42BxtzgDm3F?ql?Fw0TWy3$uKH~@lC2KJ+VZ%HmLL1_Z4^vjhz-GjIWx`?5*)cB{E4ish}sl<g(+8BVrDz@O3HjKTu>hz0RsmI+}!hGnbX#n4TjwyW$+pYMl1nEFyi!FJw@+21p^p>3uvtI0wGNTR%C^)U;;+iWkBm&TySxFAz6QCBDTQVvXh7tAa%kkaY3|t_zA7B;rWa}i|UC;YPUp#9VL;^pxSTYagqhu7M--hB>nL&$M5;VFsYpkjTgQi)O`1$vr^VYeK*yBNqwHea__w(^AY{}_&@EYxfd0)0y#T4yQChQu==i_RtEtl3HF&1+ob+`kB5Q}CIPP+TLg&@qHKE0ORlUzJ=z&-(W<Ny~W0_q=V3N_&uAcJSn3g&ALLI#Y=Wm&chV1tdgv#BPw((?~V`vg?-3ZV~TuP-O96@vbT5wx)MC^_otsFY=arwpKT3PcJ;C$`9N8B8~Fj6~|wfmYsu^$f%6ha-8mBlo9>L#>)c!%{hmVMr<Gi~3-QBHG5TWVZ!Vu^p?-xn&d~2A&o5H<#6idh+oWSrQpTM@2o@EO}{-0H`pT^yV^sH;cFdB50se2!IbntxU?99V8|#77pXEMGFmG9i-ilT6P38eKyEx2W#=|{?m>S3gIp0z^q`&YFQ@^<Wex$3*CY?_>svx?um+?uVb)c5jHL~zt!oCTA5bwv2^Zh#bnu@FfZ9$f`lLh`Zh?!09c)NfnhrXjB31AJ4b2*VI27h97SlX4M;8PZ*W9^e1YU%lgXYso7b|ZiCe3L1@LRY;k7Gu_71tpv7of0Q~k9|og?%15KwdQ$+@0RiC=l6T^wUu-GqDVV8VS%+d30j$fTtZq>ekYFsg3=I?ZYuqcU~ugtWtH$d50+d&aC6-@&$Zc$*r*ICRoN(}wsn1Pe1*zq!%ixj&W7TO5Hb7iL!iwv*mCv=J~KbOOF=HF85?Y8%jI+|YtGOcCdi^d?h8bdPH%)9DzQExAW5qrOgKu#Nrx#+2RyvrC@Av!n$I!fFNty&Fp!M{03d=P3lrswQ9yPB*7>6dsA>NfY(}zbBq;YE`moCCnc_9@MlLx9@=^wb|4fi4%*E@j?8VIRxp|_MKX7<qY9P0~|6~jftX;uGt_Sdpc%p+-1rC2?yA%FmtNqNH8$~9wo<ZtX8fc5?>qLpCJRX@DU4r=HP&8I}BnvkN_<!!%T~nXH?KO&oE4d0ol!zV!+n)@tyAQ#ml1k%>0r5^fFVfgIVlIYaaKgpcS5fAW9$Va^?uIrx|86X640bI<`Y9K1aA=1Fyg*D@!vT>FqJ@Y{<Q1e31Y;gAZdE+}LMi1CU=-Y{V}UaRV6^ctl`J&t_C(<o|WsdBX'
 CLASSES=CLASSES+[('genres/'+a,b)for a,b in(l.split('|')for l in zlib.decompress(base64.b85decode(_C)).decode().splitlines())]
 BLOCK=('萝莉','幼女','未成年','女学生','学生','校园','乱伦','偷拍','偷窥','强奸','迷奸','incest','schoolgirl','school girl','teen','underage','voyeur','hidden cam','stepmother','stepsister','step-mother','step-sister','mother and son','母子','兄妹','姐弟','父女')
 def init(self,extend=''):
  self.hosts=list(self.HOSTS)
  self.host=self.hosts[0]
  try:
   if isinstance(extend,dict):
    extend=extend.get('host','')
   ext=str(extend or '').strip()
   if ext.startswith('{'):
    ext=json.loads(ext).get('host','')
   if ext.startswith('http'):
    ext=ext.rstrip('/')
    self.hosts=[ext]+[h for h in self.hosts if h!=ext]
    self.host=ext
  except Exception:
   pass
  self.UA=('Mozilla/5.0 (Linux; Android 13; SM-S918B) ''AppleWebKit/537.36 (KHTML, like Gecko) ''Chrome/120.0.6099.230 Mobile Safari/537.36')
  self.headers={'User-Agent':self.UA,'Accept':'text/html,application/xhtml+xml,*/*;q=0.8','Accept-Language':'zh-CN,zh;q=0.9,en;q=0.8','Referer':self.host+'/',}
  self.REFERER=self.host+'/'
  try:
   import requests
   with type(self)._LOCK:
    if type(self)._SESSION is None:
     type(self)._SESSION=requests.Session()
   self.session=type(self)._SESSION
  except Exception:
   self.session=None
 @staticmethod
 def _valid(text):
  return bool(text)and('card__title' in text or 'player(JSON.parse' in text or 'class="empty"' in text)
 def _fetch(self,path,user=True):
  cls=type(self)
  if self.session is None:
   return ''
  with cls._LOCK:
   hit=cls._PAGE_CACHE.get(path)
  if hit and time.time()-hit[0]<1800:
   return hit[1]
  now=time.time()
  good=cls._GOOD
  rest=[h for h in self.hosts if h!=good]
  rest.sort(key=lambda h:1 if cls._BAD.get(h,0)>now else 0)
  hosts=([good] if good in self.hosts else [])+rest
  deadline=time.time()+(6 if user else 3.5)
  read_cap=2.5 if user else 1.5
  for host in hosts[:8]:
   remain=deadline-time.time()
   if remain<1.0:
    break
   try:
    r=self.session.get(host+path,headers=dict(self.headers,Referer=host+'/'),timeout=(1.0,max(0.8,min(read_cap,remain-0.5))),verify=False)
    r.encoding='utf-8'
    if r.status_code==200 and self._valid(r.text):
     with cls._LOCK:
      cls._GOOD=host
      cls._BAD.pop(host,None);cls._FAIL.pop(host,None)
      cls._PAGE_CACHE[path]=(time.time(),r.text)
     self.host=host
     self.REFERER=host+'/'
     return r.text
    with cls._LOCK:
     cls._FAIL[host]=cls._FAIL.get(host,0)+1
     if cls._FAIL[host]>=2:
      cls._BAD[host]=time.time()+45
   except Exception:
    with cls._LOCK:
     cls._FAIL[host]=cls._FAIL.get(host,0)+1
     if cls._FAIL[host]>=2:
      cls._BAD[host]=time.time()+45
    continue
  return hit[1]if hit else ''
 def _blocked(self,title):
  low=(title or '').lower()
  return any(w in low for w in self.BLOCK)
 def _pic(self,pic):
  pic=html.unescape((pic or '').strip())
  if pic.startswith('//'):
   pic='https:'+pic
  if not pic.startswith('http')or 'do=py'in pic or '@Referer='in pic:
   return pic
  try:
   return self.proxyUrl({'type':'img','url':pic.replace(' ','%20')})
  except Exception:
   return pic.replace(' ','%20')+'@Referer='+self.REFERER
 def _cards(self,page):
  items,seen=[],set()
  pat=re.compile(r'<a class="card__cover" href="(/cn/v/[^"]+)">\s*' r'<img class="card__img" src="([^"]+)"[^>]*>' r'(?:.*?<span class="card__dur">([^<]*)</span>)?' r'.*?<h3 class="card__title"><a class="card__link" ' r'href="/cn/v/[^"]+">(.*?)</a></h3>',re.S)
  for href,pic,dur,title in pat.findall(page or ''):
   if href in seen:
    continue
   title=html.unescape(re.sub(r'<[^>]+>','',title)).strip()
   if not title or self._blocked(title):
    continue
   seen.add(href)
   items.append({'vod_id':href,'vod_name':title[:100],'vod_pic':self._pic(pic),'vod_remarks':(dur or '').strip(),})
   if len(items)>=24:
    break
  return items
 def _list(self,path,pg):
  items=self._cards(self._fetch(path))
  return{'page':pg,'pagecount':pg+1 if items else pg,'limit':len(items),'total':len(items),'list':items}
 @staticmethod
 def _pg(pg):
  try:
   return max(1,int(pg))
  except Exception:
   return 1
 def homeContent(self,filter=False):
  return{'class':[{'type_id':c,'type_name':n}for c,n in self.CLASSES],'filters':{},'list':[]}
 def homeVideoContent(self):
  items=self._cards(self._fetch('/cn/new'))
  return{'list':items}
 def _cat_path(self,tid,pg):
  sep='&' if '?' in tid else '?'
  path='/cn/'+tid
  if pg>1:
   path+=sep+'page=%d'%pg
  return path
 def _start_prefetch(self):
  return
 def categoryContent(self,tid,pg=1,filter=False,extend=None):
  pg=self._pg(pg)
  if isinstance(tid,int)and 0<=tid<len(self.CLASSES):
   tid=self.CLASSES[tid][0]
  tid=str(tid or 'new')
  if tid.isdigit()and int(tid)<len(self.CLASSES)and tid not in[c for c,_ in self.CLASSES]:
   tid=self.CLASSES[int(tid)][0]
  mp={n:c for c,n in self.CLASSES}
  if tid in mp:
   tid=mp[tid]
  tid=tid.lstrip('/')
  if tid.startswith('cn/'):
   tid=tid[3:]
  return self._list(self._cat_path(tid,pg),pg)
 def searchContent(self,key,quick=False,pg=1):
  pg=self._pg(pg)
  if self._blocked(key):
   return{'page':pg,'pagecount':pg,'limit':0,'total':0,'list':[]}
  path='/cn/search?keyword='+quote(str(key))
  if pg>1:
   path+='&page=%d'%pg
  return self._list(path,pg)
 def detailContent(self,ids):
  href=ids[0]if isinstance(ids,(list,tuple))else ids
  href=str(href or '')
  path=urlparse(href).path if href.startswith('http')else href
  if not path.startswith('/cn/'):
   path='/cn/v/'+path.strip('/').split('/')[-1]
  page=self._fetch(path)
  plays=[]
  m=re.search(r"player\(JSON\.parse\('(.*?)'\)",page or '',re.S)
  if m:
   try:
    raw=bytes(m.group(1),'utf-8').decode('unicode_escape')
    for ep in json.loads(raw):
     url=str(ep.get('url','')).replace('\\/','/')
     if url.startswith('http'):
      name=str(ep.get('name')or ep.get('number')or len(plays)+1)
      plays.append(('线路'+name,url))
   except Exception:
    pass
  tm=re.search(r'<title>([^<]+)</title>',page or '')
  title=html.unescape(tm.group(1)).strip()if tm else href
  title=re.sub(r'\s*[—-]\s*123AV\s*$','',title).strip()
  if self._blocked(title):
   return{'list':[]}
  pm=re.search(r"background-image:url\('([^']+)'\)",page or '')
  vod={'vod_id':href,'vod_name':title[:120],'vod_pic':self._pic(pm.group(1)if pm else ''),'vod_play_from':'$$$'.join(l for l,_ in plays)or '123AV','vod_play_url':'$$$'.join('播放$'+u for _,u in plays),}
  return{'list':[vod]}
 def playerContent(self,flag,id,vipFlags=None):
  url=re.sub(r'[\s\x00-\x1f]+','',str(id or ''))
  url=url.replace('\\/','/')
  header=json.dumps({'User-Agent':self.UA,'Referer':self.host+'/'})
  if re.search(r'\.(?:m3u8|mp4)(?:$|[?#])',urlparse(url).path,re.I):
   return{'parse':0,'playUrl':'','url':url,'header':header}
  try:
   u=urlparse(url)
   hm=re.search(r'/e/([A-Za-z0-9_]+)',u.path)
   if hm and self.session is not None:
    api='%s://%s/stream?id=%s'%(u.scheme,u.netloc,hm.group(1))
    poster=parse_qs(u.query).get('poster',[''])[0]
    if poster:
     api+='&poster='+quote(poster,safe='')
    r=self.session.get(api,headers={'User-Agent':self.UA,'Referer':url,'Accept':'application/json',},timeout=(1.2,3),verify=False)
    stream=r.json()['media']['stream']
    if stream.startswith('http'):
     return{'parse':0,'playUrl':'','url':stream,'header':json.dumps({'User-Agent':self.UA,'Referer':url})}
  except Exception:
   pass
  return{'parse':1,'playUrl':'','url':url,'header':header}
 def _pic_candidates(self,url):
  out=[url]
  for alt in('cdn.123av.me','icdn.123av.com'):
   if 'icdn.123av.me' in url:
    out.append(url.replace('icdn.123av.me',alt))
  if url.startswith('https://'):
   out.append('http://'+url[8:])
  return out
 def _img_session(self):
  cls=type(self)
  if cls._IMG_SESSION is None:
   with cls._LOCK:
    if cls._IMG_SESSION is None:
     import requests
     s=requests.Session()
     try:
      from requests.adapters import HTTPAdapter
      ad=HTTPAdapter(pool_connections=4,pool_maxsize=4,max_retries=0)
      s.mount('http://',ad);s.mount('https://',ad)
     except Exception:
      pass
     cls._IMG_SESSION=s
  return cls._IMG_SESSION
 def proxy(self,param):
  try:
   if isinstance(param,str):
    param=json.loads(param)
   param=param or{}
   url=param.get('url','')
   if param.get('type')!='img' or not url:
    return[404,'text/plain','',{}]
   cls=type(self)
   with cls._LOCK:
    hit=cls._IMG_CACHE.get(url)
   if hit and time.time()-hit[0]<1800:
    return[200,hit[1],hit[2],{}]
   if not cls._IMG_SEM.acquire(timeout=6):
    return[404,'text/plain','',{}]
   try:
    return self._proxy_img(url)
   finally:
    cls._IMG_SEM.release()
  except Exception:
   return[404,'text/plain','',{}]
 def _proxy_img(self,url):
   cls=type(self)
   getter=self._img_session().get
   for cand in self._pic_candidates(url)[:3]:
    try:
     r=getter(cand,headers={'User-Agent':self.UA,'Accept':'image/jpeg,image/png,image/*;q=0.8','Referer':self.REFERER},timeout=(1.0,2.5),verify=False)
    except Exception:
     continue
    c=r.content or b''
    if c[:3]==b'\xff\xd8\xff':
     cls._IMG_CACHE[url]=(time.time(),'image/jpeg',c);return[200,'image/jpeg',c,{}]
    if c[:8]==b'\x89PNG\r\n\x1a\n':
     cls._IMG_CACHE[url]=(time.time(),'image/png',c);return[200,'image/png',c,{}]
    if c[:4]==b'GIF8':
     cls._IMG_CACHE[url]=(time.time(),'image/gif',c);return[200,'image/gif',c,{}]
    if c[:4]==b'RIFF' and c[8:12]==b'WEBP':
     cls._IMG_CACHE[url]=(time.time(),'image/webp',c);return[200,'image/webp',c,{}]
   return[404,'text/plain','',{}]
 localProxy=proxy
 def isVideoFormat(self,url):
  return bool(re.search(r'\.(?:m3u8|mp4)(?:$|[?#])',urlparse(str(url)).path,re.I))
 def manualVideoCheck(self):
  return False
 def destroy(self):
  pass
