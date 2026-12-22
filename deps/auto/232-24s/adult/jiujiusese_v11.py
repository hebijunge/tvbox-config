# fixC: no-prefetch, two-hit-blacklist, good-host-first-retry, cover proxyUrl img + separate img pool(sem4)+cache, player no-probe
# 久久瑟瑟 v11 瘦身(2026-12-21): 逻辑/镜像/封面链/过滤不变,预取只预首屏6类+20s预算,补原站38类(共59,剔偷拍/萝莉/童颜) 封面改直连原图+@Referer后缀,proxy仅兜底(候选直连优先)
import base64
import html
import json
import re
import sys
import threading
import time
from urllib.parse import quote,unquote,urljoin,urlparse
sys.path.append('..')
from base.spider import Spider
class Spider(Spider):
  _CACHE={}
  _GOOD=''
  _BAD={}
  _SESSION=None
  _LOCK=threading.Lock()
  _FAIL={}
  _IMG_SESSION=None
  _IMG_SEM=threading.BoundedSemaphore(4)
  _IMG_CACHE={}
  _BUSY=0
  HOSTS=('https://iegeewiet-4mag.hscwang26y2m.xyz','https://www.hscwang26y2m.xyz','https://888hscwang10v.mom')
  CLASSES=[('63','AI短剧'),('45','视频一区'),('49','国产精品'),('50','日本无码'),('52','中文字幕'),('53','欧美极品'),('54','动漫精品'),('51','精品日韩'),('46','视频二区'),('64','网红主播'),('62','三级伦理'),('59','女优明星'),('47','视频三区'),('66','国产自拍'),('68','剧情解说'),('69','制服诱惑'),('202','麻豆传媒'),('205','天美传媒'),('206','果冻传媒'),('208','蜜桃传媒'),('223','星空传媒'),('55','淫欲痴女'),('56','SM变态'),('61','性感人妻'),('67','网曝吃瓜'),('70','同性世界'),('71','网曝黑料'),('72','门事件'),('200','国产传媒'),('201','综合传媒'),('203','葫芦影业'),('204','猫爪影像'),('207','91制片厂'),('209','精东影业'),('210','皇家华人'),('211','SWAG'),('212','台湾JVID'),('213','嗶哩嗶哩'),('214','杏吧专区'),('215','兔子先生'),('216','PsychoPornTW'),('217','MINI传媒'),('218','微啪 ＆ 陌丽影像传媒'),('219','大象传媒'),('220','乌鸦传媒'),('221','乐播传媒'),('222','糖心VLOG'),('224','爱妃传媒'),('225','肉肉传媒'),('226','鲸鱼传媒'),('227','91传媒'),('228','扣扣传媒'),('229','开心鬼传媒'),('230','渡边传媒'),('231','换妻传媒'),('232','涩会传媒'),('233','胖子传媒'),('234','SA国际传媒'),('235','桃视频')]
  BLOCK=('萝莉','幼女','未成年','偷拍','换脸','童颜','强奸','乱伦','迷奸')
  ANCHORS=('/vodtype/','/voddetail/','player_aaaa')
  NAME='久久瑟瑟'
  UA='Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36'
  def getName(self): return self.NAME
  def init(self,extend=''):
    self.hosts=list(self.HOSTS)
    self.host=self.hosts[0]
    self.headers={'User-Agent':self.UA,'Accept':'text/html,*/*;q=0.8','Accept-Language':'zh-CN,zh;q=0.9,en;q=0.8'}
    self.REFERER=self.host+'/'
    try:
      if isinstance(extend,dict): extend=extend.get('host','')
      ext=str(extend or '').strip()
      if ext.startswith('{'): ext=json.loads(ext).get('host','')
      if ext.startswith('http'):
        ext=ext.rstrip('/')
        self.hosts=[ext]+[h for h in self.hosts if h!=ext]
        self.host=ext
    except Exception: pass
    try:
      import requests
      with type(self)._LOCK:
        if type(self)._SESSION is None: type(self)._SESSION=requests.Session()
      self.session=type(self)._SESSION
    except Exception: self.session=None
  def _fetch(self,path,user=True,referer_path=None):
    cls=type(self)
    if user:
      with cls._LOCK:
        cls._BUSY+=1
      try: return self._fetch_inner(path,user,referer_path)
      finally:
        with cls._LOCK:
          cls._BUSY=max(0,cls._BUSY-1)
    return self._fetch_inner(path,user,referer_path)
  def _fetch_inner(self,path,user=True,referer_path=None):
    cls=type(self)
    if self.session is None: return ''
    if path.startswith('http'):
      p=urlparse(path)
      path=(p.path or '/')+(('?'+p.query)if p.query else '')
    path='/'+path.lstrip('/')
    with cls._LOCK: hit=cls._CACHE.get(path)
    if hit and time.time()-hit[0]<1800: return hit[1]
    now=time.time()
    good=cls._GOOD
    rest=[h for h in self.hosts if h!=good]
    rest.sort(key=lambda h:1 if cls._BAD.get(h,0)>now else 0)
    hosts=([good] if good in self.hosts else [])+rest
    deadline=time.time()+(6 if user else 3.5)
    read_cap=2.2 if user else 1.5
    for host in hosts[:3]:
      remain=deadline-time.time()
      if remain<1.0: break
      try:
        r=self.session.get(host+path,headers=dict(self.headers,Referer=host+(referer_path or '/'),Origin=host),timeout=(1.0,max(0.8,min(read_cap,remain-0.5))),verify=False)
        r.encoding='utf-8'
        text=r.text or ''
        low=text[:4000].lower()
        if r.status_code==200 and len(text)>500 and any(a in text for a in self.ANCHORS)and 'just a moment'not in low and 'cf-challenge'not in low and 'checkpoint'not in low:
          with cls._LOCK:
            cls._GOOD=host
            cls._BAD.pop(host,None);cls._FAIL.pop(host,None)
            cls._CACHE[path]=(time.time(),text)
          self.host=host
          self.REFERER=host+'/'
          return text
        with cls._LOCK:
          cls._FAIL[host]=cls._FAIL.get(host,0)+1
          if cls._FAIL[host]>=2: cls._BAD[host]=time.time()+45
      except Exception:
        with cls._LOCK:
          cls._FAIL[host]=cls._FAIL.get(host,0)+1
          if cls._FAIL[host]>=2: cls._BAD[host]=time.time()+45
    return hit[1]if hit else ''
  def _blocked(self,title):
    low=(title or '').lower()
    return any(w.lower()in low for w in self.BLOCK)
  @staticmethod
  def _clean(text):
    t=re.sub(r'<[^>]+>','',text or '')
    return re.sub(r'\s+',' ',html.unescape(html.unescape(t))).strip()
  @staticmethod
  def _pg(pg):
    try: return max(1,int(pg))
    except Exception: return 1
  def _weserv(self,pic,domain='images.weserv.nl'):
    pic=html.unescape((pic or '').strip())
    if pic.startswith('//'): pic='https:'+pic
    if not pic.startswith('http')or 'images.weserv.nl'in pic: return pic
    host_path=pic.split('://',1)[1].split('?',1)[0]
    return 'https://%s/?url=ssl:'%domain+host_path+'&w=480'
  def homeContent(self,filter=False):
    return{'class':[{'type_id':c,'type_name':n}for c,n in self.CLASSES],'filters':{},'list':[]}
  def _start_prefetch(self):
    return
  def categoryContent(self,tid,pg=1,filter=False,extend=None):
    pg=self._pg(pg)
    tid=str(tid or self.CLASSES[0][0])
    mp={n:c for c,n in self.CLASSES}
    tid=mp.get(tid,tid)
    page=self._fetch(self._cat_path(tid,pg))
    items=self._parse_list(page)
    pagecount=self._pagecount(page,tid,pg,items)
    return{'page':pg,'pagecount':pagecount,'limit':24,'total':pagecount*(len(items)or 20),'list':items}
  def searchContent(self,key,quick=False,pg=1):
    pg=self._pg(pg)
    if self._blocked(str(key)): return{'page':pg,'pagecount':pg,'limit':0,'total':0,'list':[]}
    items=self._parse_list(self._fetch(self._search_path(str(key),pg)))
    return{'page':pg,'pagecount':pg+1 if items else pg,'limit':24,'total':len(items),'list':items}
  def _img_session(self):
    cls=type(self)
    if cls._IMG_SESSION is None:
      with cls._LOCK:
        if cls._IMG_SESSION is None:
          import requests
          sess=requests.Session()
          try:
            from requests.adapters import HTTPAdapter
            ad=HTTPAdapter(pool_connections=4,pool_maxsize=4,max_retries=0)
            sess.mount('http://',ad);sess.mount('https://',ad)
          except Exception: pass
          cls._IMG_SESSION=sess
    return cls._IMG_SESSION
  def proxy(self,param):
    try:
      if isinstance(param,str): param=json.loads(param)
      param=param or{}
      url=param.get('url','')
      if param.get('type')!='img'or not url: return[404,'text/plain','',{}]
      cls=type(self)
      with cls._LOCK: hit=cls._IMG_CACHE.get(url)
      if hit and time.time()-hit[0]<1800: return[200,hit[1],hit[2],{}]
      if not cls._IMG_SEM.acquire(timeout=6): return[404,'text/plain','',{}]
      try: return self._proxy_img(url)
      finally: cls._IMG_SEM.release()
    except Exception: return[404,'text/plain','',{}]
  def _proxy_img(self,url):
    cls=type(self)
    getter=self._img_session().get
    for cand in self._pic_candidates(url)[:3]:
        try:
          r=getter(cand,headers={'User-Agent':self.UA,'Referer':self.REFERER,'Accept':'image/*,*/*;q=0.8'},timeout=(1.0,2.5),verify=False)
          c=r.content or b''
          if c[:3]==b'\xff\xd8\xff': cls._IMG_CACHE[url]=(time.time(),'image/jpeg',c);return[200,'image/jpeg',c,{}]
          if c[:8]==b'\x89PNG\r\n\x1a\n': cls._IMG_CACHE[url]=(time.time(),'image/png',c);return[200,'image/png',c,{}]
          if c[:4]==b'GIF8': cls._IMG_CACHE[url]=(time.time(),'image/gif',c);return[200,'image/gif',c,{}]
          if c[:4]==b'RIFF'and c[8:12]==b'WEBP': cls._IMG_CACHE[url]=(time.time(),'image/webp',c);return[200,'image/webp',c,{}]
        except Exception: continue
    return[404,'text/plain','',{}]
  localProxy=proxy
  def _pic_candidates(self,url):
    out=[url]
    if url.startswith('https://'): out.append('http://'+url[8:])
    out+=[self._weserv(url),self._weserv(url,'wsrv.nl')]
    return out
  def isVideoFormat(self,url): return bool(re.search(r'\.(?:m3u8|mp4)(?:$|[?#])',urlparse(str(url)).path,re.I))
  def manualVideoCheck(self): return False
  def destroy(self): pass
  def _cat_path(self,tid,pg): return '/vodtype/%s/'%tid if pg<=1 else '/vodtype/%s-%s/'%(tid,pg)
  def _search_path(self,key,pg): return '/vodsearch/%s----------%s---/'%(quote(key),pg)
  def _pagecount(self,page,tid,pg,items):
    pages=[int(x)for x in re.findall(r'/vodtype/%s-(\d+)/'%re.escape(tid),page)]
    return max(pages)if pages else pg
  def _pic(self,pic):
    pic=html.unescape((pic or '').strip())
    if '@Referer='in pic: return pic
    m=re.match(r'^(https?://[^/?#]+)([^?#]*)(.*)$',pic,re.S)
    if m: pic=m.group(1)+re.sub(r'/+','/',m.group(2))+m.group(3)
    if not pic.startswith('http')or 'do=py'in pic or '@Referer='in pic: return pic
    try: return self.proxyUrl({'type':'img','url':pic.replace(' ','%20')})
    except Exception: return pic+'@Referer='+(getattr(self,'REFERER','')or self.host+'/')
  def _parse_list(self,page_html):
    items,seen=[],set()
    pat=re.compile(r'<a[^>]+class="thumbnail"[^>]+href="/voddetail/(\d+)/"[^>]*'r'(?:title="([^"]*)")?[^>]*>(.*?)</a>',re.S)
    for m in pat.finditer(page_html or ''):
      vid,title,inner=m.group(1),self._clean(m.group(2)or ''),m.group(3)
      if vid in seen: continue
      if not title:
        alt=re.search(r'alt="([^"]*)"',inner)
        title=self._clean(alt.group(1))if alt else ''
      if not title or self._blocked(title): continue
      pm=re.search(r'(?:data-original|src)="(https?://[^"]+)"',inner)
      seen.add(vid)
      items.append({'vod_id':vid,'vod_name':title[:80],'vod_pic':self._pic(pm.group(1))if pm else '','vod_remarks':''})
      if len(items)>=24: break
    return items
  def homeVideoContent(self):
    items=self._parse_list(self._fetch('/jlhs/'))
    if not items: items=self._parse_list(self._fetch('/vodtype/63/'))
    return{'list':items}
  def detailContent(self,ids):
    vid=str(ids[0]if isinstance(ids,(list,tuple))else ids)
    m=re.search(r'(\d+)',vid)
    vid=m.group(1)if m else vid
    page=self._fetch('/voddetail/%s/'%vid)
    if not page: return{'list':[]}
    tm=re.search(r'<title>(.*?)</title>',page,re.S)
    title=self._clean(tm.group(1)).split('_')[0]if tm else vid
    if self._blocked(title): return{'list':[]}
    pm=re.search(r'property="og:image"\s+content="([^"]+)"',page)
    text=self._clean(re.sub(r'\s+',' ',page))
    km=re.search(r'类型[:：]\s*([^\s]+)',text)
    rm=re.search(r'(更新至\d+集|全\d+集|已完结)',text)
    ym=re.search(r'更新时间[:：]\s*(\d{4})',text)
    dm=re.search(r'property="og:description"\s+content="([^"]*)"',page)
    groups={}
    for em in re.finditer(r'href="(/vodplay/%s-(\d+)-(\d+)/)"[^>]*>(.*?)</a>'%vid,page,re.S):
      path,sid,nid=em.group(1),em.group(2),int(em.group(3))
      nm=self._clean(em.group(4))or('第%d集'%nid)
      groups.setdefault(sid,{})[nid]='%s$%s'%(nm,path)
    play_from,play_url=[],[]
    for sid in sorted(groups,key=lambda s:int(s)):
      eps=[groups[sid][n]for n in sorted(groups[sid])]
      if eps:
        play_from.append('线路%s'%sid)
        play_url.append('#'.join(eps))
    return{'list':[{'vod_id':vid,'vod_name':title[:100],'vod_pic':self._pic(pm.group(1))if pm else '','type_name':km.group(1)if km else '','vod_year':ym.group(1)if ym else '','vod_remarks':rm.group(1)if rm else '','vod_content':self._clean(dm.group(1))if dm else '','vod_play_from':'$$$'.join(play_from),'vod_play_url':'$$$'.join(play_url)}]}
  def playerContent(self,flag,id,vipFlags=None):
    play_id=str(id or '')
    if re.search(r'\.(?:m3u8|mp4)(?:$|[?#])',urlparse(play_id).path,re.I): return self._play_result(play_id)
    page=self._fetch(play_id)
    url=''
    m=re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>',page,re.S)or re.search(r'player_aaaa\s*=\s*(\{[^<]+\})',page)
    if m:
      try:
        data=json.loads(m.group(1))
        url=data.get('url','')or ''
        encrypt=str(data.get('encrypt','0'))
        if encrypt=='1': url=unquote(url)
        elif encrypt=='2': url=unquote(base64.b64decode(url).decode('utf-8','ignore'))
      except Exception: url=''
    if not url:
      mm=re.search(r'https?:\\/\\/[^"\' ]+?\.m3u8[^"\' ]*',page)
      if mm: url=mm.group(0).replace('\\/','/')
    if url: return self._play_result(url)
    return{'parse':1,'playUrl':'','url':urljoin(self.host+'/',play_id.lstrip('/')),'header':json.dumps({'User-Agent':self.UA,'Referer':self.host+'/'})}
  def _play_result(self,url):
    url=re.sub(r'[\s\x00-\x1f]+','',str(url or '')).replace('\\r','').replace('\\n','').replace('\\/','/')
    return{'parse':0,'playUrl':'','url':url,'header':json.dumps({'User-Agent':self.UA,'Referer':self.host+'/'})}
