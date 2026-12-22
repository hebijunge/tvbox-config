# 排查组D修复(2026-12-22): 删预取/后台线程;两击才拉黑45s;好域名钉首位并第一重试;封面proxyUrl({'type':'img','url':pic})+独立封面池(3并发限流);播放parse0无探测;页面超时收紧/最多5镜像。
# 奥斯卡 v12 瘦身(2026-12-21): 逻辑/镜像/封面链/过滤不变,预取只预首屏6类+20s预算,补31抖阴视频类(API28类对照) 封面改直连原图+@Referer后缀,proxy仅兜底(候选直连优先)
import html
import json
import re
import sys
import threading
import time
from urllib.parse import quote,urlparse
sys.path.append('..')
from base.spider import Spider
class Spider(Spider):
  _CACHE={}
  _GOOD=''
  _BAD={}
  _FAIL={}
  _FAIL_AT={}
  _PIC_SESSION=None
  _PIC_SEM=threading.BoundedSemaphore(3)
  _SESSION=None
  _LOCK=threading.Lock()
  _PREFETCHED=False
  _LAST_USER=0.0
  HOSTS=('https://aosikazy.com','https://aosikazy1.com','https://aosikazy2.com','https://aosikazy3.com','https://aosikazy5.com','http://aosikazy.com')
  CLASSES=[('20','国产视频'),('21','中文字幕'),('22','国产传媒'),('23','日本有码'),('24','日本无码'),('25','欧美无码'),('27','制服诱惑'),('28','国产主播'),('29','激情动漫'),('31','抖阴视频'),('32','女优明星'),('35','网曝黑料'),('37','伦理三级'),('38','AV解说'),('39','SM调教'),('41','极品媚黑'),('42','女同性恋'),('43','网红头条'),('45','人妖系列'),('46','韩国主播'),('47','VR视角'),]
  BLOCK=('萝莉','幼女','未成年','学生','少女','校园','偷拍','强奸','乱伦','迷奸','初中','高中','校服','海角')
  DIRECT_PIC=('aliyun.cctv05.com',)
  ANCHORS=()
  KEY='aosika8'
  def getName(self): return '奥斯卡'
  def init(self,extend=''):
    self.hosts=list(self.HOSTS)
    cls=type(self)
    self.host=self.hosts[0]
    self.UA=('Mozilla/5.0 (Linux; Android 13; SM-S918B) ''AppleWebKit/537.36 (KHTML, like Gecko) ''Chrome/120.0.6099.230 Mobile Safari/537.36')
    self.headers={'User-Agent':self.UA,'Accept':'text/html,application/json,*/*;q=0.8','Accept-Language':'zh-CN,zh;q=0.9'}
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
      with cls._LOCK:
        if cls._SESSION is None: cls._SESSION=requests.Session()
      self.session=cls._SESSION
    except Exception: self.session=None
    try:
      saved=self.getCache(self.KEY+':host')
      if isinstance(saved,str)and saved.startswith('http'):
        saved=saved.rstrip('/')
        if saved not in self.hosts: self.hosts.insert(0,saved)
        else:
          self.hosts.remove(saved)
          self.hosts.insert(0,saved)
        self.host=saved
        self.REFERER=saved+'/'
    except Exception: pass
  def _shell_get(self,key):
    try:
      v=self.getCache(key)
      if isinstance(v,str)and v: return json.loads(v)
    except Exception: pass
    return None
  def _shell_set(self,key,data):
    try: self.setCache(key,json.dumps(data,ensure_ascii=False))
    except Exception: pass
  @staticmethod
  def _cache_key(kind,path,params): return kind+'|'+path+'|'+json.dumps(params or{},sort_keys=True)
  def _order_hosts(self):
    cls=type(self)
    hosts=list(self.hosts)
    good=cls._GOOD
    if good in hosts:
      hosts.remove(good)
      hosts.insert(0,good)
    now=time.time()
    _first,_rest=hosts[:1],hosts[1:]
    _rest.sort(key=lambda h:1 if cls._BAD.get(h,0)>now else 0)
    hosts=_first+_rest
    return hosts
  def _mark_bad(self,host):
    cls=type(self)
    if len(self.hosts)<=1: return
    with cls._LOCK:
      if time.time()-cls._FAIL_AT.get(host,0)<3: return
      cls._FAIL_AT[host]=time.time()
      cls._FAIL[host]=cls._FAIL.get(host,0)+1
      if cls._FAIL[host]>=2:
        cls._BAD[host]=time.time()+45
        if cls._GOOD==host: cls._GOOD=''
  def _fetch(self,kind,path,params=None,user=True):
    cls=type(self)
    if user: cls._LAST_USER=time.time()
    if self.session is None: return{}if kind=='api'else ''
    key=self._cache_key(kind,path,params)
    with cls._LOCK: hit=cls._CACHE.get(key)
    if hit and time.time()-hit[0]<1800: return hit[1]
    deadline=time.time()+(7 if user else 3.5)
    read_cap=1.8 if user else 1.1
    hosts=self._order_hosts()
    tried=[]
    _try=hosts[:5]
    if cls._GOOD and _try and _try[0]==cls._GOOD: _try=[_try[0]]+_try
    for host in _try:
      remain=deadline-time.time()
      if remain<1.0: break
      tried.append(host)
      try:
        r=self.session.get(host+path,params=params,headers=dict(self.headers,Referer=host+'/'),timeout=(0.8,max(0.8,min(read_cap,remain-0.4))),verify=False)
        data=self._validate(kind,r)
        if data is not None:
          with cls._LOCK:
            cls._GOOD=host
            cls._BAD.pop(host,None);cls._FAIL.pop(host,None)
            cls._CACHE[key]=(time.time(),data)
          self.host=host
          self.REFERER=host+'/'
          if user:
            try: self.setCache(self.KEY+':host',host)
            except Exception: pass
            if kind=='api': self._shell_set(self.KEY+':'+key,data)
          return data
        self._mark_bad(host)
      except Exception:
        self._mark_bad(host)
        continue
    if hit: return hit[1]
    if kind=='api':
      shell=self._shell_get(self.KEY+':'+key)
      if isinstance(shell,dict)and shell.get('list'): return shell
      return{}
    return ''
  def _validate(self,kind,r):
    if r is None or r.status_code!=200: return None
    text=r.text or ''
    if kind=='api':
      if text.strip().startswith('err'): return{'code':1,'list':[],'total':0,'pagecount':1}
      try: data=json.loads(text)
      except Exception: return None
      if isinstance(data,dict)and isinstance(data.get('list'),list)and str(data.get('code'))in('1','None'): return data
      return None
    if len(text)<500: return None
    low=text[:4000].lower()
    for w in('checkpoint','just a moment','cf-challenge','verify you are human','系统安全验证','滑动验证'):
      if w in low: return None
    if self.ANCHORS and not any(a in text for a in self.ANCHORS): return None
    return text
  def _api(self,params,user=True): return self._fetch('api','/api.php/provide/vod/',params,user=user)
  def _blocked(self,title):
    low=(title or '').lower()
    return any(w in low for w in self.BLOCK)
  def _pic(self,pic):
    pic=html.unescape((pic or '').strip()).split('@Referer=')[0]
    if pic.startswith('//'): pic='https:'+pic
    if not pic.startswith('http') or 'do=py' in pic: return pic
    try: return self.proxyUrl({'type':'img','url':pic})
    except Exception: return pic
  @staticmethod
  def _pg(pg):
    try: return max(1,int(pg))
    except Exception: return 1
  def homeContent(self,filter=False):
    return{'class':[{'type_id':c,'type_name':n}for c,n in self.CLASSES],'filters':{},'list':[]}
  def _start_prefetch(self): return
  def playerContent(self,flag,id,vipFlags=None):
    url=re.sub(r'[\s\x00-\x1f]+','',str(id or ''))
    url=url.replace('\\r','').replace('\\n','').replace('\\/','/')
    return{'parse':0,'playUrl':'','url':url,'header':json.dumps({'User-Agent':self.UA,'Referer':self.host+'/'})}
  def _pic_candidates(self,url):
    out=[url]
    if url.startswith('https://'): out.append('http://'+url[8:])
    p=urlparse(url)
    src=('ssl:'if p.scheme=='https'else '')+p.netloc+p.path
    for domain in('images.weserv.nl','wsrv.nl'): out.append('https://%s/?url=%s&w=400&output=jpg'%(domain,quote(src,safe='')))
    return out[:1]+out[-2:-1] if len(out)>2 else out
  def _pic_get(self,cand):
    cls=type(self)
    if not cls._PIC_SEM.acquire(timeout=3): raise Exception('pic busy')
    try:
      import requests
      with cls._LOCK:
        if cls._PIC_SESSION is None:
          cls._PIC_SESSION=requests.Session()
          try:
            ad=requests.adapters.HTTPAdapter(pool_connections=2,pool_maxsize=3,max_retries=0)
            cls._PIC_SESSION.mount('http://',ad);cls._PIC_SESSION.mount('https://',ad)
          except Exception: pass
      return cls._PIC_SESSION.get(cand,headers={'User-Agent':getattr(self,'UA',''),'Referer':getattr(self,'REFERER',''),'Accept':'image/jpeg,image/png,image/*'},timeout=(0.8,2.0),verify=False)
    finally: cls._PIC_SEM.release()
  def proxy(self,param):
    try:
      if isinstance(param,str): param=json.loads(param)
      param=param or{}
      url=str(param.get('url','') or '').split('@Referer=')[0]
      if param.get('type')!='img'or not url: return[404,'text/plain','',{}]
      for cand in self._pic_candidates(url):
        try: r=self._pic_get(cand)
        except Exception: continue
        c=r.content or b''
        if c[:3]==b'\xff\xd8\xff': return[200,'image/jpeg',c,{}]
        if c[:8]==b'\x89PNG\r\n\x1a\n': return[200,'image/png',c,{}]
        if c[:4]==b'GIF8': return[200,'image/gif',c,{}]
        if c[:4]==b'RIFF'and c[8:12]==b'WEBP': return[200,'image/webp',c,{}]
      return[404,'text/plain','',{}]
    except Exception: return[404,'text/plain','',{}]
  localProxy=proxy
  def isVideoFormat(self,url): return bool(re.search(r'\.(?:m3u8|mp4)(?:$|[?#])',urlparse(str(url)).path,re.I))
  def manualVideoCheck(self): return False
  def destroy(self): pass
  AC='videolist'
  def _items(self,data):
    items=[]
    for v in(data.get('list')or[]):
      title=html.unescape(str(v.get('vod_name')or '')).strip()
      if not title or self._blocked(title): continue
      items.append({'vod_id':str(v.get('vod_id')or ''),'vod_name':title[:100],'vod_pic':self._pic(v.get('vod_pic')),'vod_remarks':str(v.get('vod_remarks')or ''),})
      if len(items)>=24: break
    return items
  def _prefetch_jobs(self): return[('api','/api.php/provide/vod/',{'ac':self.AC,'t':tid,'pg':1})for tid in[c for c,_ in self.CLASSES[:6]]]
  def homeVideoContent(self):
    items=self._items(self._api({'ac':self.AC,'pg':1}))
    return{'list':items}
  def categoryContent(self,tid,pg=1,filter=False,extend=None):
    pg=self._pg(pg)
    tid=str(tid or '')
    mp={n:c for c,n in self.CLASSES}
    tid=mp.get(tid,tid)
    data=self._api({'ac':self.AC,'t':tid,'pg':pg})
    items=self._items(data)
    return{'page':pg,'pagecount':int(data.get('pagecount')or pg),'limit':24,'total':int(data.get('total')or len(items)),'list':items}
  def searchContent(self,key,quick=False,pg=1):
    pg=self._pg(pg)
    if self._blocked(str(key)): return{'page':pg,'pagecount':pg,'limit':0,'total':0,'list':[]}
    data=self._api({'ac':self.AC,'wd':str(key),'pg':pg})
    items=self._items(data)
    return{'page':pg,'pagecount':int(data.get('pagecount')or pg),'limit':24,'total':int(data.get('total')or len(items)),'list':items}
  def _play_eps(self,play_url):
    lines=[]
    for line in str(play_url or '').split('$$$'):
      eps,seen=[],set()
      for part in line.split('#'):
        part=part.strip()
        if not part: continue
        if '$'in part: name,url=part.split('$',1)
        elif part.startswith('http'): name,url='播放',part
        else: continue
        name,url=name.strip()or '播放',url.strip()
        if not url.startswith('http')or url in seen: continue
        if self._blocked(name)or '广告'in name or '推广'in name: continue
        seen.add(url)
        eps.append('%s$%s'%(name,url))
      if eps: lines.append('#'.join(eps))
    return '$$$'.join(lines)
  def detailContent(self,ids):
    vid=ids[0]if isinstance(ids,(list,tuple))else ids
    vid=str(vid or '').strip()
    data=self._api({'ac':'detail','ids':vid})
    lst=data.get('list')or[]
    if not lst: return{'list':[]}
    v=lst[0]
    title=html.unescape(str(v.get('vod_name')or '')).strip()
    if self._blocked(title): return{'list':[]}
    return{'list':[{'vod_id':str(v.get('vod_id')or vid),'vod_name':title[:100],'vod_pic':self._pic(v.get('vod_pic')),'type_name':str(v.get('type_name')or ''),'vod_content':re.sub(r'<[^>]+>','',str(v.get('vod_content')or ''))[:500],'vod_play_from':str(v.get('vod_play_from')or '奥斯卡'),'vod_play_url':self._play_eps(v.get('vod_play_url')),}]}
