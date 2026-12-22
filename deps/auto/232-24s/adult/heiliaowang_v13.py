# heiliaowang v14:两击拉黑45s不清好域名+好域名第一原地重试+connect2.5s;页面/封面分Session池,封面信号量限流6;关联帖降并发4加总时限且只解析内嵌config。
import base64,html,json,re,sys,threading,time
from urllib.parse import quote as Q
sys.path.append('..')
from base.spider import Spider
U=html.unescape;T=time.time;F=re.findall;S=re.search;E=Exception
_S=[];_I=[];_D=None
def _gf(a,b):
 r=0
 while b:
  if b&1:r^=a
  a=((a<<1)^(27 if a&128 else 0))&255;b>>=1
 return r
def _sbox():
 if _S:return
 p=q=1;b=[0]*256
 while 1:
  p^=((p<<1)&255)^(27 if p&128 else 0);q^=(q<<1)&255;q^=(q<<2)&255;q^=(q<<4)&255;q&=255
  if q&128:q^=9
  x=s=q
  for _ in range(4):s=((s<<1)|(s>>7))&255;x^=s
  b[p]=(x^99)&255
  if p==1:break
 b[0]=99;_S.extend(b);v=[0]*256
 for i,x in enumerate(b):v[x]=i
 _I.extend(v)
def _td():
 global _D
 if _D:return _D
 _sbox();m={c:[_gf(i,c) for i in range(256)]for c in(9,11,13,14)};d=[[],[],[],[]]
 for x in range(256):
  v=_I[x];a,b,c,e=m[14][v],m[9][v],m[13][v],m[11][v]
  for i,w in enumerate(((a,b,c,e),(e,a,b,c),(c,e,a,b),(b,c,e,a))):d[i].append(w[0]<<24|w[1]<<16|w[2]<<8|w[3])
 _D=(d,m);return _D
def _aes(data,key,iv):
 d,m=_td();w=list(key)
 for i in range(4,44):
  t=w[(i-1)*4:i*4]
  if i%4==0:t=[_S[x]for x in t[1:]+t[:1]];t[0]^=(1,2,4,8,16,32,64,128,27,54)[i//4-1]
  w+=[w[(i-4)*4+j]^t[j]for j in range(4)]
 W=[int.from_bytes(bytes(w[i*4:i*4+4]),'big')for i in range(44)]
 def im(x):
  a,b,c,e=x>>24&255,x>>16&255,x>>8&255,x&255
  return(m[14][a]^m[11][b]^m[13][c]^m[9][e])<<24|(m[9][a]^m[14][b]^m[11][c]^m[13][e])<<16|(m[13][a]^m[9][b]^m[14][c]^m[11][e])<<8|(m[11][a]^m[13][b]^m[9][c]^m[14][e])
 rk=[W[40:]]+[[im(x)for x in W[r*4:r*4+4]]for r in range(9,0,-1)]+[W[:4]]
 out=bytearray();prev=int.from_bytes(iv,'big')
 for i in range(0,len(data)-15,16):
  blk=data[i:i+16];s=[int.from_bytes(blk[j*4:j*4+4],'big')^rk[0][j]for j in range(4)]
  for r in range(1,10):
   k=rk[r];s=[d[0][s[j]>>24&255]^d[1][s[(j-1)%4]>>16&255]^d[2][s[(j-2)%4]>>8&255]^d[3][s[(j-3)%4]&255]^k[j]for j in range(4)]
  k=rk[10];pl=bytearray()
  for j in range(4):
   word=bytes((_I[s[j]>>24&255],_I[s[(j-1)%4]>>16&255],_I[s[(j-2)%4]>>8&255],_I[s[(j-3)%4]&255]))
   pl+=(int.from_bytes(word,'big')^k[j]).to_bytes(4,'big')
  cur=int.from_bytes(blk,'big');out+=(int.from_bytes(pl,'big')^prev).to_bytes(16,'big');prev=cur
 return bytes(out)
class Spider(Spider):
 _C={};_R={};_G='';_B={};_F={};_SE=None;_SI=None;_L=threading.Lock();_IS=threading.BoundedSemaphore(6)
 NAME='黑料网';CP='heiliaowangv8:';IK=b'f5d965df75336270';IV=b'97b60394abc2fbe1';DS='/';ROOT=1;IDX=1;RF='https://heiliao.com/'
 HS='a1.jbkjahkk.cc b2.jbkjahkk.cc og4mb.jbkjahkk.cc heiliao.com'.split()
 CL=[tuple(x.split(':'))for x in'hlcg:最新黑料|jrrs:今日热瓜|jqrm:热门黑料|lsdg:经典黑料|whhl:网红黑料|mxcw:明星丑闻|djbl:独家爆料|fczq:反差专区|thzq:探花专区|whhj:网黄合集|yqby:有求必应|ysdj:成人短剧|ycsq:原创社区|ttsq:推特社区|shxw:社会新闻|gchl:官场爆料|qqqw:全球奇闻|hlbg:黑料爆改|syzy:深夜综艺|mrrb:日榜黑料|zbjx:周榜精选|ybrg:月榜热瓜|mrds:每日大赛|sjb:体育直播|ttzz:成人动漫|hlkt:黑料课堂'.split('|')]
 BL=tuple('萝莉|幼女|未成年|童颜|少女|学生|校园|偷拍|偷窥|监控|乱伦|强奸|换脸|去衣|私拍流出|私密视频流出|视频泄密|广告|推广|点击下载|下载APP|官方入口|注册送|海角|厕拍'.split('|'))
 UA='Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36'
 def getName(s):return s.NAME
 def init(s,extend=''):
  s.hosts=['https://'+h for h in s.HS];s.host=s.hosts[0]
  s.headers={'User-Agent':s.UA,'Accept':'text/html,application/xhtml+xml,*/*;q=0.8','Accept-Language':'zh-CN,zh;q=0.9','Accept-Encoding':'gzip'}
  try:
   if isinstance(extend,dict):extend=extend.get('host','')
   e=str(extend or'').strip()
   if e.startswith('{'):e=json.loads(e).get('host','')
   if e.startswith('http'):e=e.rstrip('/');s.hosts=[e]+[h for h in s.hosts if h!=e];s.host=e
  except E:pass
  try:
   import requests
   from requests.adapters import HTTPAdapter as HA
   def mk(n):
    x=requests.Session()
    try:
     a=HA(pool_connections=n,pool_maxsize=n);x.mount('https://',a);x.mount('http://',a)
    except E:pass
    return x
   with type(s)._L:
    if type(s)._SE is None:type(s)._SE=mk(8)
    if type(s)._SI is None:type(s)._SI=mk(6)
   s.session=type(s)._SE;s.isession=type(s)._SI
  except E:s.session=None;s.isession=None
 def _fetch(s,path,user=1,referer=''):
  C=type(s)
  if s.session is None:return''
  with C._L:hit=C._C.get(path)
  if hit and T()-hit[0]<1800:return hit[1]
  hs=list(s.hosts)
  if C._G in hs:hs.remove(C._G);hs.insert(0,C._G)
  now=T();hs=hs[:1]+sorted(hs[1:],key=lambda h:1 if C._B.get(h,0)>now else 0)
  pl=path.startswith('/player.php');dl=T()+(9 if user else 5)
  for hi,host in enumerate(hs):
   for att in range(2 if hi==0 else 1):
    rem=dl-T()
    if rem<1.2:break
    try:
     r=s.session.get(host+path,headers=dict(s.headers,Referer=referer or host+'/'),timeout=(min(2.5,rem),min(3.,rem)),verify=False,stream=True)
     ch=[];sz=0
     for c in r.iter_content(65536):
      if c:ch.append(c);sz+=len(c)
      if T()>dl or sz>1500000:break
     r.close();tx=b''.join(ch).decode('utf-8','ignore');low=tx[:4000].lower()
     if not(r.status_code==200 and len(tx)>500 and'checkpoint'not in low and'just a moment'not in low and('eval(function'in tx if pl else('/archives/'in tx or'post-card'in tx or'm3u8'in tx))):raise ValueError
     with C._L:
      C._G=host;C._B.pop(host,None);C._F.pop(host,None);C._C[path]=(T(),tx)
      while len(C._C)>60:C._C.pop(next(iter(C._C)))
     s.host=host;return tx
    except E as e:
     with C._L:
      C._F[host]=C._F.get(host,0)+1
      if C._F[host]>=2:C._B[host]=T()+45
     if host!=C._G and type(e).__name__ in('ConnectTimeout','ConnectionError'):break
   if T()>dl-1.2:break
  return hit[1]if hit else''
 @staticmethod
 def _clean(t):return U(re.sub(r'<[^>]+>','',t or'')).strip()
 def _blocked(s,t):return any(w in(t or'')for w in s.BL)
 @staticmethod
 def _pg(p):
  try:return max(1,int(p))
  except E:return 1
 def _pic(s,pic):
  pic=U((pic or'').strip());m=re.match(r'^(https?://[^/?#]+)([^?#]*)(.*)$',pic,re.S)
  if m:pic=m.group(1)+re.sub(r'/+','/',m.group(2))+m.group(3)
  if not pic.startswith('http'):return pic
  try:return s.proxyUrl({'type':'img','url':pic})
  except E:pass
  try:
   b=s.getProxyUrl()or'';k=getattr(s,'siteKey','')or''
   if b and k:return b+('&'if'?'in b else'?')+'siteKey='+Q(k,safe='')+'&type=img&url='+Q(pic,safe='')
  except E:pass
  return pic
 def _parse(s,page):
  it=[];seen=set();page=page or''
  def add(v,p,t):
   t=s._clean(t)
   if v in seen or not t or s._blocked(t):return
   seen.add(v);it.append({'vod_id':v,'vod_name':t[:80],'vod_pic':s._pic(U(p))if p else'','vod_remarks':''})
  for m in re.finditer(r'<div class="video-item">\s*<a[^>]*href="/archives/(\d+)/"[\s\S]{0,800}?z-image-loader-url="([^"]+)"[^>]*alt="([^"]*)"',page):
   if any(w in m.group(3) for w in('最新入口','APP全新','下载体验','回家路')):continue
   add(m.group(1),m.group(2),m.group(3))
   if len(it)>=24:return it
  if len(it)>=5:return it
  pats=[(re.compile(r'href="(?:https?://[^"]*)?/archives/(\d+)(?:\.html|/)"[\s\S]{0,1500}?(?:[xz]-(?:bg|image)-loader-url="([^"]+)"|loadBannerDirect\(\'([^\']+)\')[\s\S]{0,3000}?post-card-(?:bottom-)?title"[^>]*>(?:\s*<p[^>]*>)?\s*([^<]+)<'),(2,3,4)),(re.compile(r'href="(?:https?://[^"]*)?/archives/(\d+)/"[\s\S]{0,1200}?z-image-loader-url="([^"]+)"[\s\S]{0,2500}?<h3[^>]*>([^<]+)</h3>'),(2,None,3))]
  for pat,(a,b,c)in pats:
   for m in pat.finditer(page):
    add(m.group(1),m.group(a)or(m.group(b)if b else'')or'',m.group(c))
    if len(it)>=24:return it
   if len(it)>=5:return it
  if len(it)<5:
   for m in re.finditer(r'href="/archives/(\d+)/"[\s\S]{0,800}?<img[^>]+(?:z-image-loader-url|src)="([^"]+)"[^>]*alt="([^"]+)"',page):
    add(m.group(1),m.group(2),m.group(3))
    if len(it)>=24:break
  if len(it)<5:
   for m in re.finditer(r'"@id":\s*"[^"]*/archives/(\d+)/?",\s*"name":\s*"([^"]+)"',page):add(m.group(1),'',m.group(2))
  return it[:24]
 def _slug(s,tid):
  tid=(''if tid is None else str(tid)).strip().strip('/')
  for a,n in s.CL:
   if tid in(a,n):return a
  if tid.isdigit()and int(tid)<len(s.CL):return s.CL[int(tid)][0]
  m=S(r'category/([A-Za-z0-9_-]+)',tid)
  if m:return m.group(1)
  h=tid.split('/')[0];return h if h in[c[0]for c in s.CL]else tid
 def _cp(s,slug,pg):
  if s.ROOT:return'/%s/'%slug if pg==1 else'/%s/page/%s/'%(slug,pg)
  return'/category/%s/'%slug if pg==1 else'/category/%s/%s/'%(slug,pg)
 def _cat(s,slug,pg,user=1):
  C=type(s);key='%s:%s'%(slug,pg)
  with C._L:hit=C._R.get(key)
  if hit and T()-hit[0]<1800:return hit[1],hit[2]
  page=s._fetch(s._cp(slug,pg),user=user);it=s._parse(page)
  if it:
   ps=[int(x)for x in F((r'/%s/page/(\d+)/'if s.ROOT else r'/category/%s/(\d+)/')%re.escape(slug),page)];pc=max(ps)if ps else pg
   with C._L:C._R[key]=(T(),it,pc)
   return it,pc
  if hit:return hit[1],hit[2]
  return[],pg
 def homeContent(s,filter=False):
    return{'class':[{'type_id':t,'type_name':n}for t,n in s.CL],'filters':{},'list':[]}
 def homeVideoContent(s):
  it,_=s._cat(s.CL[0][0],1);return{'list':it[:24]}
 def categoryContent(s,tid,pg=1,filter=False,extend=None):
  pg=s._pg(pg);it,pc=s._cat(s._slug(tid),pg)
  return{'list':it,'page':pg,'pagecount':pc,'limit':24,'total':pc*(len(it)or 20)}
 @staticmethod
 def _unpack(x):
  m=S(r"\}\('(.*)',(\d+),(\d+),'([^']*)'\.split\('\|'\)",x or'',re.S)
  if not m:return''
  p,a,c,k=m.group(1),int(m.group(2)),int(m.group(3)),m.group(4).split('|')
  def e(n):return(''if n<a else e(n//a))+(chr(n%a+29)if n%a>35 else'0123456789abcdefghijklmnopqrstuvwxyz'[n%a])
  d={e(i):(k[i]or e(i))for i in range(c)}
  return re.sub(r'\b\w+\b',lambda z:d.get(z.group(0),z.group(0)),p)
 @staticmethod
 def _cfg(cfgs):
  ad=set();lines=[];single=[]
  def hs(u):return set(F(r'/videos5/([0-9a-f]{32})/',str(u or'')))
  def cl(u):return re.sub(r'[\s\x00-\x1f]+','',U(str(u or'')).replace('\\/','/')).strip('"\'')
  for d in cfgs:
   for k,v in d.items():
    if'ad'in k:ad|=hs(json.dumps(v,ensure_ascii=False))
  for d in cfgs:
   v=d.get('video')or{};urls=[x.get('url')for x in(v.get('urls')or[])if isinstance(x,dict)]
   if urls:
    for i,u0 in enumerate(urls):
     u=cl(u0)
     if not(u.startswith('http')and'.m3u8'in u)or hs(u)&ad:continue
     while len(lines)<=i:lines.append([])
     if u not in lines[i]:lines[i].append(u)
   elif v.get('url'):
    u=cl(v['url'])
    if u.startswith('http')and'.m3u8'in u and not(hs(u)&ad)and u not in single:single.append(u)
  lines=[l for l in lines if l]
  if single:lines.append(single)
  return lines,ad
 def _play(s,page,vid,deep=1):
  cfgs=[]
  for c in F(r"(?:data-config|config)='(\{.*?\})'",page or'',re.S):
   try:cfgs.append(json.loads(U(c)))
   except E:pass
  lines,ad=s._cfg(cfgs)
  if lines:return lines
  if not deep:return[]
  try:
   box=S(r'player-box-([0-9a-f]+)',page or'');hexes=F(r'\b[0-9a-f]{200,}\b',page or'')
   if box and hexes:
    path='/player.php?enc=%s&f=%s&g=%d'%(max(hexes,key=len),box.group(1),int(T()*1000))
    good=type(s)._G or s.hosts[0]
    un=s._unpack(s._fetch(path,referer=good+'/archives/%s%s'%(vid,s.DS)))
    for tok in F(r'[A-Za-z0-9+/=]{200,}',un):
     try:cfgs.append(json.loads(base64.b64decode(tok).decode('utf-8','ignore')))
     except E:continue
    lines,ad=s._cfg(cfgs)
    if lines:return lines
    urls=[];seen=set()
    for u in F(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*',un.replace('\\/','/')):
     h=set(F(r'/videos5/([0-9a-f]{32})/',u))
     if u not in seen and not(h&ad):seen.add(u);urls.append(u)
    if urls:return[urls]
  except E:pass
  return[]

 def _ids(s,page,vid):
  ids=[]
  for m in re.finditer(r'href="[^"]*/archives/(\d+)(?:\.html|/)"[^>]*>([\s\S]{0,120}?)</a>',(page or'').split('上一篇')[0]):
   t=s._clean(m.group(2)).replace('点击查看完整爆料','').replace('点击查看-','').strip(' -')
   if m.group(1)!=vid and all(x[0]!=m.group(1) for x in ids) and '点击查看完整版'not in t and not s._blocked(t):ids.append((m.group(1),re.sub(r'[$#]','',t)[:30]))
   if len(ids)>=12:break
  return ids
 def _linked(s,page,vid):
  from concurrent.futures import ThreadPoolExecutor as TP
  dl=T()+6.5
  def one(x):
   v,t=x
   try:
    h=type(s)._G or s.hosts[0];r=s.session.get(h+'/archives/%s%s'%(v,s.DS),headers=dict(s.headers,Referer=h+'/'),timeout=(2.5,3),verify=False,stream=True);ch=[];sz=0
    for c in r.iter_content(16384):
     ch.append(c);sz+=len(c);tx=b''.join(ch);i=tx.find(b"config='")
     if(i>=0 and sz>i+15000)or sz>320000 or T()>dl:break
    r.close();tx=b''.join(ch).decode('utf-8','ignore');ln=s._play(tx,v,deep=0)
    return(t or'播放',ln[0][0])if ln and ln[0]else(v,tx)
   except E:return None
  def run(ids):
   out=[]
   if not ids or T()>dl-.5:return out
   ex=TP(4);fs=[ex.submit(one,x)for x in ids]
   for f in fs:
    try:out.append(f.result(timeout=max(.1,dl-T())))
    except E:break
   ex.shutdown(wait=False)
   return[x for x in out if x]
  eps=[];arts=[]
  for x in run(s._ids(page,vid)):
   (eps if x[1].startswith('http')else arts).append(x)
  if len(eps)<3 and arts and T()<dl-1:
   ids2=[]
   for v,tx in arts:
    for x in s._ids(tx,v):
     if x[0]!=vid and all(y[0]!=x[0]for y in ids2):ids2.append(x)
   eps+=[x for x in run(ids2[:8])if x[1].startswith('http')]
  return eps[:12]
 def detailContent(s,ids):
  try:
   vid=ids[0]if isinstance(ids,(list,tuple))else ids;m=S(r'(\d+)',str(vid or''));vid=m.group(1)if m else str(vid or'')
   page=s._fetch('/archives/%s%s'%(vid,s.DS))
   if not page:return{'list':[]}
   tm=S(r'<title>(.*?)</title>',page,re.S);title=s._clean(tm.group(1)).split('|')[0].strip()if tm else''
   pm=S(r'property="og:image"\s+content="([^"]+)"',page);pic=U(pm.group(1))if pm else''
   if not pic:
    pm=S(r'[xz]-(?:bg|image)-loader-url="([^"]+)"',page);pic=U(pm.group(1))if pm else''
   dm=S(r'property="og:description"\s+content="([^"]*)"',page);desc=s._clean(dm.group(1))if dm else''
   lines=s._play(page,vid);eps=[] if lines else s._linked(page,vid)
   return{'list':[{'vod_id':vid,'vod_name':title,'vod_pic':s._pic(pic),'type_name':s.NAME,'vod_year':'','vod_remarks':'','vod_content':desc,'vod_play_from':'$$$'.join('线路%d'%(i+1)for i in range(len(lines)))or('选集'if eps else''),'vod_play_url':'$$$'.join('#'.join('%s$%s'%('播放'if j==0 else'播放%d'%(j+1),u)for j,u in enumerate(l))for l in lines)or'#'.join('%s$%s'%(t or'第%d集'%(i+1),u)for i,(t,u)in enumerate(eps))}]}
  except E:return{'list':[]}
 def searchContent(s,key,quick=False,pg=1):
  pg=s._pg(pg)
  if s._blocked(str(key or'')):return{'list':[],'page':pg,'pagecount':pg,'limit':0,'total':0}
  try:
   path=('/index/search?keyword=%s&page=%s'%(Q(str(key or'')),pg)if s.IDX else'/search/%s/%s/'%(Q(str(key or'')),pg))
   it=s._parse(s._fetch(path))
  except E:it=[]
  return{'list':it,'page':pg,'pagecount':pg+1 if len(it)>=12 else pg,'limit':24,'total':len(it)}
 def playerContent(s,flag,id,vipFlags=None):
  url=re.sub(r'[\s\x00-\x1f]+','',str(id or'')).replace('\\r','').replace('\\n','').replace('\\/','/')
  return{'parse':0,'playUrl':'','url':url,'header':json.dumps({'User-Agent':s.UA,'Referer':s.RF})}
 @staticmethod
 def _ct(c):
  for sig,ct in((b'\xff\xd8\xff','image/jpeg'),(b'\x89PNG\r\n\x1a\n','image/png'),(b'GIF8','image/gif')):
   if c[:len(sig)]==sig:return ct
  return'image/webp'if c[:4]==b'RIFF'and c[8:12]==b'WEBP'else''
 def _dec(s,data):
  try:
   try:
    from Crypto.Cipher import AES;dec=AES.new(s.IK,AES.MODE_CBC,s.IV).decrypt(data)
   except ImportError:dec=_aes(data,s.IK,s.IV)
   if dec[:3]==b'\xff\xd8\xff':
    e=dec.rfind(b'\xff\xd9');return dec[:e+2]if e!=-1 else dec
   if s._ct(dec):
    p=dec[-1];return dec[:-p]if 0<p<=16 else dec
  except E:pass
 def proxy(s,param):
  try:
   if isinstance(param,str):param=json.loads(param)
   try:param=dict(param)
   except E:param={}
   url=str(param.get('url')or'')
   if param.get('type')!='img'or not url:return[404,'text/plain','']
   cands=[url]
   if re.match(r'https?://pic\.[a-z0-9]+\.cn/',url):
    for h in('pic.biacea.cn','pic.ksfwni.cn','pic.utukdp.cn'):
     u=re.sub(r'^(https?://)[^/]+',r'\g<1>'+h,url)
     if u not in cands:cands.append(u)
   if url.startswith('https://'):cands.append('http://'+url[8:])
   import requests;get=(getattr(s,'isession',None)or s.session or requests).get
   if not type(s)._IS.acquire(timeout=10):return[404,'text/plain','']
   try:
    for cand in cands:
     try:
      r=get(cand,headers={'User-Agent':s.UA,'Referer':s.RF},timeout=(2.5,4),verify=False);c=r.content or b''
      if c and not s._ct(c):c=s._dec(c)or b''
      if c and s._ct(c):return[200,s._ct(c),c]
     except E:continue
    return[404,'text/plain','']
   finally:type(s)._IS.release()
  except E:return[404,'text/plain','']
 localProxy=proxy
 def destroy(s):pass
