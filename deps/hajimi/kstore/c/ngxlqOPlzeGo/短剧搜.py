import sys
import os
import json
import time
import hashlib
import re
import threading
import urllib.parse
from urllib.parse import quote,unquote,urlencode
import base64
from concurrent.futures import ThreadPoolExecutor
import requests
try:requests.packages.urllib3.disable_warnings()
except Exception:pass
sys.path.append('..')
try:from base.spider import Spider
except ImportError:
	class Spider:
		def init(self,extend=''):pass
PC_UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
VIDEO_EXT='.mp4','.mkv','.ts','.iso','.rmvb','.avi','.mov','.mpeg','.mpg','.wmv','.3gp','.asf','.m4v','.flv','.vob','.strm','.tp','.f4v','.webm','.m2ts','.ogv'
def _is_video_name(name):return str(name or'').lower().endswith(VIDEO_EXT)
class QuarkDrive:
	PC_API='https://drive-pc.quark.cn/1/clouddrive';SHARE_RE=re.compile('https?://pan\\.quark\\.cn/s/([0-9a-zA-Z]+)(?:\\?pwd=(\\w+))?');DL_PR='pc'
	def __init__(self):self.session=requests.Session();self.session.headers.update({'User-Agent':PC_UA});self._stoken_cache={}
	def _headers(self):return{'Referer':'https://pan.quark.cn','User-Agent':PC_UA}
	def _post_json(self,url,body,headers=None,timeout=20):
		hdrs={'User-Agent':PC_UA,'Content-Type':'application/json; charset=utf-8'}
		if headers:hdrs.update(headers)
		resp=self.session.post(url,json=body,headers=hdrs,timeout=timeout);resp.encoding='utf-8';return resp.text
	def share_token(self,pwd_id,passcode=''):
		url=f"{self.PC_API}/share/sharepage/token?__t={int(time.time()*1000)}";body={'pwd_id':pwd_id,'passcode':passcode or''}
		try:text=self._post_json(url,body,self._headers());data=json.loads(text)
		except Exception:return{},''
		stoken=(data.get('data')or{}).get('stoken','')
		if stoken:self._stoken_cache[pwd_id]=stoken
		return data,stoken
	def _get_stoken(self,pwd_id,passcode=''):
		if pwd_id in self._stoken_cache:return self._stoken_cache[pwd_id]
		_,stoken=self.share_token(pwd_id,passcode);return stoken
	def list_videos(self,share_url,passcode='',limit=0):
		m=self.SHARE_RE.search(share_url or'')
		if not m:return[]
		pwd_id,url_pwd=m.group(1),m.group(2);pc=passcode or url_pwd or''
		try:stoken=self._get_stoken(pwd_id,pc)
		except Exception:return[]
		if not stoken:return[]
		out=[];self._walk(pwd_id,stoken,'0',out,depth=0,limit=limit);return out
	def _walk(self,pwd_id,stoken,pdir_fid,out,depth,limit=0):
		if depth>12 or limit and len(out)>=limit:return
		page=1
		while True:
			url=f"{self.PC_API}/share/sharepage/detail?pr=ucpro&fr=pc&pwd_id={pwd_id}&stoken={quote(stoken)}&pdir_fid={pdir_fid}&force=0&_page={page}&_size=50&_sort=file_type:asc,file_name:asc"
			try:r=self.session.get(url,headers=self._headers(),timeout=10);r.encoding='utf-8';data=r.json()
			except Exception:break
			items=(data.get('data')or{}).get('list')or[]
			if not items:break
			for it in items:
				if it.get('dir'):self._walk(pwd_id,stoken,it.get('fid','0'),out,depth+1,limit)
				elif it.get('file')and(it.get('category')in(1,2)or _is_video_name(it.get('file_name'))):out.append({'fid':it.get('fid',''),'file_name':it.get('file_name','未命名'),'size':it.get('size',0),'share_fid_token':it.get('share_fid_token',''),'pwd_id':pwd_id,'stoken':stoken})
				if limit and len(out)>=limit:return
			if len(items)<50:break
			page+=1
	def download_info(self,pwd_id,fid,fid_token):
		try:
			stoken=self._get_stoken(pwd_id)or'';body={'fids':[fid],'fids_token':[fid_token],'pwd_id':pwd_id,'stoken':stoken,'speedup_session':''};url=f"{self.PC_API}/file/download?pr=pc&fr=wechat";h=self._headers();h['Content-Type']='application/json; charset=utf-8';data=requests.post(url,json=body,headers=h,timeout=20).json();arr=data.get('data')or[]
			if not arr:return{}
			it=arr[0];return{'url':it.get('download_url','')or'','size':int(it.get('size')or 0),'name':it.get('file_name','')}
		except Exception:return{}
class BaiduDrive:
	PC='https://pan.baidu.com';UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';CDN='https://yqall06.baidupcs.com';SHARE_RE=re.compile('https?://pan\\.baidu\\.com/s/([0-9A-Za-z_\\-]+)(?:\\?pwd=([0-9A-Za-z]+))?');VID_EXT='.mp4','.mkv','.ts','.avi','.mov','.flv','.wmv','.rmvb','.m4v','.webm','.mpg','.mpeg','.m2ts','.iso'
	def __init__(self):self.session=requests.Session();self._ck={}
	@staticmethod
	def _logid():h=hashlib.md5(os.urandom(16)).hexdigest().upper();return base64.b64encode((h+':FC=1').encode()).decode()
	def _headers(self,ref='https://pan.baidu.com/'):
		h={'User-Agent':self.UA,'Referer':ref,'Accept-Language':'zh-CN,zh;q=0.9','Accept-Encoding':'identity'}
		if self._ck:h['Cookie']='; '.join('%s=%s'%(k,v)for(k,v)in self._ck.items())
		return h
	def _absorb(self,resp):
		try:
			raw=None
			try:raw=resp.raw.headers.get_all('Set-Cookie')
			except Exception:raw=None
			if not raw:
				v=None
				try:v=resp.headers.get('Set-Cookie')
				except Exception:v=None
				raw=[v]if v else[]
		except Exception:raw=[]
		for one in raw:
			if not one:continue
			head=one.split(';')[0].strip()
			if'='in head:
				k,v=head.split('=',1);k=k.strip()
				if k:self._ck[k]=v.strip()
	def _get(self,url,ref=None,timeout=15):r=self.session.get(url,headers=self._headers(ref or'https://pan.baidu.com/'),timeout=timeout);self._absorb(r);r.encoding='utf-8';return r.text
	def _post(self,url,body,ref=None,timeout=20):h=self._headers(ref or'https://pan.baidu.com/');h['Content-Type']='application/x-www-form-urlencoded';h['X-Requested-With']='XMLHttpRequest';h['Origin']='https://pan.baidu.com';r=self.session.post(url,data=body,headers=h,timeout=timeout);self._absorb(r);r.encoding='utf-8';return r.text
	def open_share(self,share_url,passcode='',timeout=20):
		m=self.SHARE_RE.search(share_url or'')
		if not m:return None
		full=m.group(1);pwd=passcode or m.group(2)or'';surl=full[1:]if full.startswith('1')else full;ref='https://pan.baidu.com/s/%s'%full
		try:self.session.get('https://pan.baidu.com/',headers=self._headers(ref),timeout=12)
		except Exception:pass
		ok=False
		for _ in range(3):
			try:
				txt=self._post('https://pan.baidu.com/share/verify?surl=%s&bioc=1&t=%s&channel=chunlei&web=1&app_id=250528&bdstoken=&logid=%s'%(surl,quote(str(int(time.time()*1000))),quote(self._logid())),{'pwd':pwd,'vcode':'','vcode_str':''},ref)
				if json.loads(txt).get('errno')==0:ok=True;break
			except Exception:pass
			time.sleep(1.)
		if not ok:return None
		randsk=''
		try:randsk=(json.loads(txt)or{}).get('randsk')or''
		except Exception:randsk=''
		if randsk:self._ck['BDCLND']=randsk
		sekey=unquote(randsk)or unquote(self._ck.get('BDCLND')or'')
		if not sekey:return None
		try:txt=self._get('https://pan.baidu.com/api/shorturlinfo?shorturl=%s&root=1&web=1&app_id=250528&clienttype=0&channel=chunlei'%full,ref,timeout);d=json.loads(txt);d=d.get('data')or d;uk,shareid=d.get('uk'),d.get('shareid')
		except Exception:return None
		if not uk or not shareid:return None
		try:txt=self._get('https://pan.baidu.com/share/tplconfig?surl=%s&fields=sign,timestamp&view_mode=1&channel=chunlei&web=1&app_id=250528&bdstoken=&logid=%s&clienttype=0'%(full,quote(self._logid())),ref,timeout);d=json.loads(txt).get('data')or{};sign,ts=d.get('sign'),d.get('timestamp')
		except Exception:return None
		if not sign:return None
		ctx={'uk':uk,'shareid':shareid,'sekey':sekey,'sign':sign,'ts':ts,'full':full,'ref':ref,'pwd':pwd};return ctx
	def _walk(self,ctx,dirpath,out,depth,limit,seen):
		if depth>4 or limit and len(out)>=limit or dirpath in seen:return
		seen.add(dirpath);page=1
		while page<=20:
			if depth==0:url='https://pan.baidu.com/share/list?uk=%s&shareid=%s&root=1&web=1&page=%d&num=100&order=time&desc=1&showempty=0&view_mode=1&channel=chunlei&app_id=250528&clienttype=0&logid=%s'%(ctx['uk'],ctx['shareid'],page,quote(self._logid()))
			else:url='https://pan.baidu.com/share/list?uk=%s&shareid=%s&dir=%s&web=1&page=%d&num=100&order=time&desc=1&showempty=0&view_mode=1&channel=chunlei&app_id=250528&clienttype=0&logid=%s'%(ctx['uk'],ctx['shareid'],quote(dirpath),page,quote(self._logid()))
			items=[]
			try:
				j=json.loads(self._get(url,ctx['ref']))
				if j.get('errno')==0:items=j.get('list')or[]
			except Exception:items=[]
			from_html=False
			if not items and page==1 and depth==0:
				try:
					html=self._get('https://pan.baidu.com/s/%s?pwd=%s'%(ctx['full'],quote(ctx.get('pwd')or'')),ctx['ref']);match=re.search('"file_list"\\s*:\\s*(\\[.*?\\])\\s*,\\s*"',html,re.S)or re.search('file_list\\s*:\\s*(\\[.*?\\])',html,re.S)
					if match:items=json.loads(match.group(1))or[];from_html=bool(items)
				except Exception:items=[]
			if not items:break
			for it in items:
				name=it.get('server_filename')or''
				if str(it.get('isdir'))=='1':self._walk(ctx,it.get('path')or'/',out,depth+1,limit,seen)
				else:out.append({'fs_id':str(it.get('fs_id')or''),'file_name':name,'size':int(it.get('size')or 0),'path':it.get('path')or'','ext':os.path.splitext(name)[1].lower(),'isdir':0})
				if limit and len(out)>=limit:return
			if from_html or len(items)<100:break
			page+=1
	def list_files(self,ctx,limit=0):out=[];self._walk(ctx,'/',out,0,limit,set());return out
	def list_videos(self,share_url,limit=0,code=None,timeout=20):
		ctx=self.open_share(share_url,code or'',timeout)
		if not ctx:return[]
		files=self.list_files(ctx);vids=[f for f in files if f['ext']in self.VID_EXT]
		if not vids:vids=[f for f in files if not f['isdir']]
		vids.sort(key=lambda f:-f['size'])
		for f in vids:f.update({'uk':ctx['uk'],'shareid':ctx['shareid'],'sign':ctx['sign'],'ts':ctx['ts'],'full':ctx['full'],'sekey':ctx['sekey'],'pwd':ctx.get('pwd','')})
		return vids[:limit]if limit else vids
	def play_by_ctx(self,uk,shareid,fid,sign,ts,timeout=20):
		url='https://pan.baidu.com/share/streaming?channel=chunlei&uk=%s&fid=%s&sign=%s&timestamp=%s&shareid=%s&type=M3U8_AUTO_1080&vip=0&jsToken=undefined&isplayer=1&check_blue=1&adToken='%(uk,fid,quote(str(sign or'')),ts,shareid);empty={'parse':0,'url':'','header':{}}
		try:
			txt=self._get(url,'https://pan.baidu.com/',timeout)
			if not txt.lstrip().startswith('#EXTM3U'):return empty
			segs=re.findall('https?://[^\\s]+',txt)
			if not segs:return empty
			u=urllib.parse.urlparse(segs[0]);q=dict(urllib.parse.parse_qsl(u.query,keep_blank_values=True));ts_size=int(q.get('ts_size')or 0);first_size=int(q.get('len')or 0)
			if ts_size<=0 or len(segs)>1 and ts_size<=first_size:return empty
			q.pop('range',None);full=u.scheme+'://'+u.netloc+u.path+'?'+urlencode(q)
		except Exception:return empty
		return{'parse':0,'url':full,'header':{'User-Agent':self.UA,'Referer':'https://pan.baidu.com/','Accept-Encoding':'identity'}}
	def play_share_by_id(self,full,pwd,fid,timeout=20):
		url='https://pan.baidu.com/s/%s?pwd=%s'%(full,pwd or'');ctx=self.open_share(url,pwd or'',timeout)
		if not ctx:return{'parse':0,'url':'','header':{}}
		return self.play_by_ctx(ctx['uk'],ctx['shareid'],fid,ctx['sign'],ctx['ts'],timeout)
import gzip
import uuid
import struct
from collections import deque
def _p114__v5_video_detail_network(series_id):
	sid=str(series_id or'').strip()
	if not sid.isdigit():raise HongguoPluginError('剧集编号无效')
	ident=_p114__v5_detail_identity();values={'aid':'8662','app_name':'novelread','version_code':'73932','version_name':'7.3.9.32','update_version_code':'73932','manifest_version_code':'73932','os':'android','ssmix':'a','channel':'update_64','device_platform':'android','device_type':'25053RT47C','device_brand':'Redmi','os_version':'16','os_api':'36','ac':'wifi','language':'zh','host_abi':'arm64-v8a','device_id':str(ident.get('device_id')or''),'iid':str(ident.get('iid')or''),'video_series_id':sid,'vs_id_type':'1','source':'7'};query=_p114__v5_encode_v5_query(values);url=_p114__V5_DETAIL_API+'?'+query;ts=int(time.time());headers={'User-Agent':_p114__V5_DETAIL_UA,'Accept':'application/json','X-Khronos':str(ts),'X-SS-STUB':hashlib.md5(b'').hexdigest().upper(),'X-Helios':_p114__v5_helios_v5(ts),'X-Medusa':_p114__v5_medusa_v5(url,None,ts,values)};last_error=None
	for attempt in range(2):
		try:
			resp=requests.get(url,headers=headers,timeout=12,allow_redirects=False)
			if resp.status_code==200:
				payload=resp.json();code=int(payload.get('code',payload.get('Code',0))or 0);video_data=(payload.get('data')or{}).get('video_data')or{}
				if code==0 and isinstance(video_data,dict):
					rows=[]
					for(pos,item)in enumerate(video_data.get('video_list')or[],1):
						if not isinstance(item,dict):continue
						vid=str(item.get('vid')or'')
						if not vid.isdigit():continue
						try:idx=int(item.get('vid_index')or item.get('idx')or pos)
						except(TypeError,ValueError):idx=pos
						rows.append({'vid':vid,'idx':idx})
					rows.sort(key=lambda row:row['idx'])
					if rows:return{'title':str(video_data.get('series_title')or''),'list':rows}
				last_error=HongguoPluginError('App 详情无分集 code=%s'%code)
			else:last_error=HongguoPluginError('App 详情 HTTP %d'%resp.status_code)
		except Exception as exc:last_error=exc
		if attempt==0:time.sleep(.35)
	raise HongguoPluginError('App 详情失败: %s'%last_error)
class HongguoPluginError(RuntimeError):pass
_p114__v5_SBOX=99,124,119,123,242,107,111,197,48,1,103,43,254,215,171,118,202,130,201,125,250,89,71,240,173,212,162,175,156,164,114,192,183,253,147,38,54,63,247,204,52,165,229,241,113,216,49,21,4,199,35,195,24,150,5,154,7,18,128,226,235,39,178,117,9,131,44,26,27,110,90,160,82,59,214,179,41,227,47,132,83,209,0,237,32,252,177,91,106,203,190,57,74,76,88,207,208,239,170,251,67,77,51,133,69,249,2,127,80,60,159,168,81,163,64,143,146,157,56,245,188,182,218,33,16,255,243,210,205,12,19,236,95,151,68,23,196,167,126,61,100,93,25,115,96,129,79,220,34,42,144,136,70,238,184,20,222,94,11,219,224,50,58,10,73,6,36,92,194,211,172,98,145,149,228,121,231,200,55,109,141,213,78,169,108,86,244,234,101,122,174,8,186,120,37,46,28,166,180,198,232,221,116,31,75,189,139,138,112,62,181,102,72,3,246,14,97,53,87,185,134,193,29,158,225,248,152,17,105,217,142,148,155,30,135,233,206,85,40,223,140,161,137,13,191,230,66,104,65,153,45,15,176,84,187,22
_p114__v5_RCON=0,1,2,4,8,16,32,64,128,27,54
_p114__v5__SHIFT=0,5,10,15,4,9,14,3,8,13,2,7,12,1,6,11
def _p114__v5__expand_key(key):
	w=list(key)
	for i in range(4,44):
		t0,t1,t2,t3=w[-4],w[-3],w[-2],w[-1]
		if i%4==0:t0,t1,t2,t3=_p114__v5_SBOX[t1],_p114__v5_SBOX[t2],_p114__v5_SBOX[t3],_p114__v5_SBOX[t0];t0^=_p114__v5_RCON[i//4]
		base=(i-4)*4;w.extend((w[base]^t0,w[base+1]^t1,w[base+2]^t2,w[base+3]^t3))
	return w
def _p114__v5__xtime(a):return(a<<1^27)&255 if a&128 else a<<1&255
def _p114__v5_encrypt_block(rk,block):
	s=list(block)
	for i in range(16):s[i]^=rk[i]
	for rnd in range(1,10):
		s=[_p114__v5_SBOX[b]for b in s];s=[s[i]for i in _p114__v5__SHIFT]
		for c in range(4):i=c*4;a,b,cc,d=s[i],s[i+1],s[i+2],s[i+3];t=a^b^cc^d;u=a;a^=t^_p114__v5__xtime(a^b);b^=t^_p114__v5__xtime(b^cc);cc^=t^_p114__v5__xtime(cc^d);d^=t^_p114__v5__xtime(d^u);s[i],s[i+1],s[i+2],s[i+3]=a,b,cc,d
		off=rnd*16
		for i in range(16):s[i]^=rk[off+i]
	s=[_p114__v5_SBOX[b]for b in s];s=[s[i]for i in _p114__v5__SHIFT]
	for i in range(16):s[i]^=rk[160+i]
	return bytes(s)
def _p114__v5_std_aes_cbc_encrypt(key,iv,data):
	assert len(data)%16==0 and len(key)==16 and len(iv)==16;rk=_p114__v5__expand_key(key);prev=iv;out=bytearray()
	for at in range(0,len(data),16):block=bytes(x^y for(x,y)in zip(data[at:at+16],prev));prev=_p114__v5_encrypt_block(rk,block);out.extend(prev)
	return bytes(out)
_p114__v5_U32=4294967295
_p114__v5_U64=(1<<64)-1
_p114__v5_M64=_p114__v5_U64
def _p114__v5_u32(x):return int(x)&_p114__v5_U32
def _p114__v5_i32(x):x=int(x)&_p114__v5_U32;return x-(1<<32)if x&2147483648 else x
def _p114__v5_rotl(x,n):x=_p114__v5_u32(x);k=n&31;return _p114__v5_u32(x<<k|x>>(32-k&31))
def _p114__v5_ror(x,n):x=_p114__v5_u32(x);k=n&31;return _p114__v5_u32(x>>k|x<<(32-k&31))
def _p114__v5_rotl8(x):return(x<<4|x>>4)&255
def _p114__v5_rotl8_3(x):return(x<<3|x>>5)&255
def _p114__v5_le32(v):return struct.pack('<I',_p114__v5_u32(v))
def _p114__v5_be32(v):return struct.pack('>I',_p114__v5_u32(v))
def _p114__v5_read_be32(b,off):return _p114__v5_i32(int.from_bytes(b[off:off+4],'big'))
def _p114__v5_put_be32(buf,off,v):buf[off:off+4]=_p114__v5_be32(v)
def _p114__v5_rotr64(x,n):
	v=int(x)&_p114__v5_M64;k=n&63
	if k==0:return v
	return(v>>k|v<<64-k)&_p114__v5_M64
def _p114__v5_xor_bytes(a,b):bl=len(b);return bytes(x^b[i%bl]for(i,x)in enumerate(a))
def _p114__v5_md5(data):return hashlib.md5(data).digest()
def _p114__v5__sm3_rotl(x,k):
	k&=31;x&=_p114__v5_U32
	if k==0:return x
	return(x<<k|x>>32-k)&_p114__v5_U32
class _p114__v5__SM3Impl:
	_IV=[1937774191,1226093241,388252375,3666478592,2842636476,372324522,3817729613,2969243214]
	def __init__(self,data):
		h=list(self._IV);n=len(data);bitlen=n*8;msg=bytearray(data);msg.append(128)
		while len(msg)%64!=56:msg.append(0)
		msg+=bitlen.to_bytes(8,'big')
		for off in range(0,len(msg),64):
			w=[int.from_bytes(msg[off+i*4:off+i*4+4],'big')for i in range(16)]
			for j in range(16,68):x=w[j-16]^w[j-9]^_p114__v5__sm3_rotl(w[j-3],15);w.append(_p114__v5_u32(x^_p114__v5__sm3_rotl(x,15)^_p114__v5__sm3_rotl(x,23)^_p114__v5__sm3_rotl(w[j-13],7)^w[j-6]))
			w1=[w[j]^w[j+4]for j in range(64)];a,b,c,d,e,f,g,hh=h
			for j in range(64):
				tj=2043430169 if j<16 else 2055708042;ss1=_p114__v5__sm3_rotl(_p114__v5_u32(_p114__v5__sm3_rotl(a,12)+e+_p114__v5__sm3_rotl(tj,j)),7);ss2=ss1^_p114__v5__sm3_rotl(a,12)
				if j<16:ff=a^b^c;gg=e^f^g
				else:ff=a&b|a&c|b&c;gg=e&f|~e&_p114__v5_U32&g
				tt1=_p114__v5_u32(ff+d+ss2+w1[j]);tt2=_p114__v5_u32(gg+hh+ss1+w[j]);d,c,b,a=c,_p114__v5__sm3_rotl(b,9),a,tt1;hh,g,f,e=g,_p114__v5__sm3_rotl(f,19),e,_p114__v5_u32(tt2^_p114__v5__sm3_rotl(tt2,9)^_p114__v5__sm3_rotl(tt2,17))
			h=[_p114__v5_u32(x^y)for(x,y)in zip(h,[a,b,c,d,e,f,g,hh])]
		self._h=b''.join(x.to_bytes(4,'big')for x in h)
	def digest(self):return self._h
def _p114__v5_sm3(data):
	try:return hashlib.new('sm3',data).digest()
	except Exception:return _p114__v5__SM3Impl(data).digest()
def _p114__v5_varint(value):
	n=int(value);out=bytearray()
	while n>127:out.append(n&127|128);n>>=7
	out.append(n);return bytes(out)
def _p114__v5_zigzag(value):value=int(value);return-value*2-1 if value<0 else value*2
def _p114__v5_proto_field(tag,value,typ):
	if value is None:return b''
	if typ=='string'and value=='':return b''
	if typ in('bytes','message'):body=bytes(value);head=_p114__v5_varint(tag<<3|2)+_p114__v5_varint(len(body))
	elif typ=='string':body=str(value).encode('utf-8');head=_p114__v5_varint(tag<<3|2)+_p114__v5_varint(len(body))
	elif typ=='float':body=struct.pack('<f',float(value));head=_p114__v5_varint(tag<<3|5)
	else:v=int(value);head=_p114__v5_varint(tag<<3);body=_p114__v5_varint(_p114__v5_zigzag(v)if typ=='sint'else v)
	return head+body
def _p114__v5_proto(fields):return b''.join(_p114__v5_proto_field(f[0],f[1],str(f[2])if len(f)>2 else'string')for f in fields)
_p114__v5_HASH_TABLE=[3954593711,128638146,3476129727,3759225087,1829502207,1513137086,3021657656,873991864,4063488879,2980414668,3435335111,1204935505,3579204574,1890078625,1464286226,4151247496,738688778,3658336976,4223168364,4257533696,1753874957,3866543782,2362848139,440175886,3437801579,1792077067,2689738519,3698437251,579197809,3585400230,1936688720,1700802668,1635574438,3827515774,172024131,1414414386,2296380202,1902910176,1279687304,95566771,3788552294,3131301048,2922607827,3275233872,386070363,4268598120,4038381384,1309670328,1923797261,650459709,4072464630,3025499521,1243971549,2352054946,2869640070,1029569300,1326462516,3548074711,1146027798,3943314385,1822977902,2640807,137919738,1605596550]
def _p114__v5_sum_md5(data):
	check=539100192
	for i in range(12):
		temp=check>>3^check if i&1==0 else check>>5^check
		if i&1==0:check=data[i]&255^check<<7
		else:check=data[i]&255|check<<11;check=~check
		check=(check^temp)&_p114__v5_U32
	return _p114__v5_u32(_p114__v5_u32(check|4)^16777216)
def _p114__v5_hash_f13v5(query_sm3,body_md5,ts_bytes,khronos):
	iv_v1=_p114__v5_i32(2638911426);count_v1=iv_v1+khronos+1&255;count_v2=_p114__v5_i32(iv_v1+khronos);tt=[_p114__v5_ror(x,count_v1)for x in _p114__v5_HASH_TABLE];n0=count_v2+2&7;seed=[250,69,97,215];pad=bytes((s|s<<8)>>n0&255 for s in seed);data=query_sm3+body_md5+ts_bytes+pad+bytes.fromhex('00000000000001a0');di=[0]*(len(data)//4+112+16);di_len=0
	for i in range(0,len(data)-3,4):di[di_len]=_p114__v5_read_be32(data,i);di_len+=1
	di0=di[0]
	for i in range(112):di1=di[i+1];di14=di[i+14];r1=_p114__v5_rotl(di1,14)^_p114__v5_rotl(di1,25)^_p114__v5_u32(di1)>>3;r2=_p114__v5_rotl(di14,13)^_p114__v5_rotl(di14,15)^_p114__v5_u32(di14)>>10;di[di_len]=_p114__v5_i32(di0+di[i+9]+r1+r2);di_len+=1;di0=di1
	init_raw=[2059030472,1729520903,1677982208,873419055,984304912,3005047866,2874125293,2152413264];init=[_p114__v5_ror(x,count_v2&31)for x in init_raw];chosen=[96,1,3,4,0,6,5,2,0,7,7];d=list(init)
	for i in range(chosen[0]):
		base=_p114__v5_i32(iv_v1+i);n0v=di[base&127];n1=(d[chosen[3]]^d[chosen[4]])&d[chosen[1]]^d[chosen[3]];n2=_p114__v5_rotl(d[chosen[1]],26)^_p114__v5_rotl(d[chosen[1]],21)^_p114__v5_rotl(d[chosen[1]],7);n4=_p114__v5_i32(n0v+n1+n2+tt[base&63]+d[chosen[5]]);n5=_p114__v5_rotl(d[chosen[2]],30)^_p114__v5_rotl(d[chosen[2]],19)^_p114__v5_rotl(d[chosen[2]],10);n6=d[chosen[2]]&d[chosen[6]]|(d[chosen[2]]|d[chosen[6]])&d[chosen[7]];n7=_p114__v5_i32(n5+n6);old=d[chosen[9]];last=d[-1]
		for k in range(len(d)-1,0,-1):d[k]=d[k-1]
		d[0]=last;d[chosen[10]]=_p114__v5_i32(n7+n4);d[chosen[8]]=_p114__v5_i32(old+n4)
	ret=bytearray(32)
	for i in range(8):_p114__v5_put_be32(ret,i*4,_p114__v5_i32(d[i]+init[i]))
	for i in range(16):ret[i]^=ret[i+16]
	return bytes(ret[:16])+_p114__v5_le32(_p114__v5_u32(_p114__v5_sum_md5(bytes(ret[:16]))|32))
_p114__v5_V5_SBOX_HEX='53290fe9e51f316f90f74a7e034d367784ab49237cd0135cdc632c322fd3be0e2624a417ecd9151a7ff64f60730a87f9445ec6ada2f865d22b696c4188f24c0df37b75510b939f6bc2fe6883e68bc8c722181ba0bdb08c9871b50c9a16b46eea8eed20ba4b8a14e0fcf1468dbbef05a93e5a9d7dcf06898635c1fd99f5de287a80c594daaab19b6279fbd75070cb52eb2555c456e39e7839853874e2f0013ac0b64742d8ca10e4b79c955de8b843ce4ed464a6a72ed508091c92e7b3eedd1e1dd12afac321618fa3d65f9167c982f43d66a53c6a1997585b346dbf9672ff37cdbc073b2dae11453304df00815476b2a13fccdb30b957a8acafe127400248591238922563e36406d37a24100b7902a028044e218453c2a399199c9d13dc40c55ba67e502273850ebdc1a2e2188b8f2d9e3cb909b8c46a2a9f4a6dd93007eafa65b7b3a881aa908cc74f0ad76bbbb58617c37012ca05a469fd44e62eecf1e4272ce860c0ae5eadf99b20d8f0234174006f3f110d7657d01645d4eff8f71471cbfe1cb2f52648727bf3c9de55153e031b4d61757db63dbf7782eeafe9018a8891362fb14759ac32bab03b349aeb5a377c5156be4c8dfbe13a684bda39cf836697c894545fe0f2491acea9fc6252f4ff1e0fe72bd2df6e67a7f635e5bcc6d1a5dd951d89960887a18eb40c785cdb1f80ed42299333ab98cdd67f316cd54346585dccd759fb722789b08807cc0fda293f7e5e1819bb0353517020b31d3d00374952bea2c421e862040a9ec892a05b266b7a0d0cc316f483b81af39715657ffe32ad8de0c13077646035236ee5363e5f900e9a7cf850a81cd9960b6df73317226f99eaa6fff15cec34acb98246639b918ab2851466a7cdfc4ad1b52c2ae95a58d3734e47ddd5b7560193f644ef9c408b7dee39b4d6aabf4de761e3252d4c7ba3843187745d55e6a5db05d42b45caed43c0c5d0b64bfa9d94a4a9d8f2f0e1a108dcfd288fd2bc1fc7bd675412138169cb09249875ba3b68cfb11180afae104fc9789571c6dfce02413886796ae21e3c488cc21b9f423a066c2eabf98e2fdeeb5776e4f5d09a515ba58cbbab3e37b09fd4f6d9244df80512e84cd7956be301cf64f1429d58577cc241f3a2c655144f81aaf95a4e108da894b38970561ae9002619fbbac91fa922ed202bfc62cb08e0de2a7f3631435f8b47c8a3c563b4db4071ce74c46da6fa696a9e282d1e825d663b93bfd56c48dce1884bb10fccea063929f746443fd830a4232e53da21a1f2d1bdfebc3a02c10a1b8ad31d04fd616590d272ac737e98eb33af60528716bee78ec0ee8699031177277d9cff32542c67caf5f44591681335ae0e178f3409a7803db83892dde5b9b7f0c750e24aef077badd678a09b850b84ec1597e4963cb5e675df1c0d6fb618496ecd76c35c798325590c2fb27a5e'
_p114__v5_V5_SBOX=bytes.fromhex(_p114__v5_V5_SBOX_HEX)
def _p114__v5__aes_src(data,idx):return data[idx]&255 if idx<len(data)else 0
def _p114__v5__aes_put(out,idx,value):
	if 0<=idx<len(out):out[idx]=value&255
def _p114__v5__aes_xt(x):return(x<<1^(27 if x&128 else 0))&255
def _p114__v5__aes_mix(rows):
	for i in range(4):t=rows[0][i]^rows[1][i]^rows[2][i]^rows[3][i];u=rows[0][i];rows[0][i]^=t^_p114__v5__aes_xt(rows[0][i]^rows[1][i]);rows[1][i]^=t^_p114__v5__aes_xt(rows[1][i]^rows[2][i]);rows[2][i]^=t^_p114__v5__aes_xt(rows[2][i]^rows[3][i]);rows[3][i]^=t^_p114__v5__aes_xt(rows[3][i]^u)
class _p114__v5_AesV3:
	CON2_TABLE=[[2,0,3,1],[1,3,2,0],[3,2,1,0],[2,3,1,0]];ORDER_TABLE=[[0,9,14,15,4,13,2,7,8,1,6,3,12,5,10,11],[0,9,14,11,4,13,2,3,8,1,6,15,12,5,10,7],[0,9,14,3,4,13,2,15,8,1,6,11,12,5,10,7],[0,9,14,15,4,13,2,3,8,1,6,11,12,5,10,7]];WIRE=[6,5,3,4,2,7,1,0];COMPACT=[1,7,3,6,2,0,4,5];INIT=[3149258354,3563294043,2460350267,2314772937]
	def __init__(self,key,khronos):
		self.word_size=khronos&3;ws=self.word_size;self.box=_p114__v5_V5_SBOX[ws*256:(ws+1)*256];self.con2=self.CON2_TABLE[ws];self.order=self.ORDER_TABLE[ws];init=self.INIT[ws];initial=_p114__v5_le32(init)*4;mk=_p114__v5_xor_bytes(initial,key);expanded=bytearray(mk+bytes(32));rounds=8
		for i in range(4,12):
			at=4*(i-1);a=expanded[at]&255;b=expanded[at+1]&255;c=expanded[at+2]&255;d=expanded[at+3]&255
			if i&3==0:t=(init>>(rounds&24)^self.box[b])&255;b=self.box[c];c=self.box[d];d=self.box[a];a=t
			rounds+=2;expanded[at+4]=a^expanded[at-12]&255;expanded[at+5]=b^expanded[at-11]&255;expanded[at+6]=c^expanded[at-10]&255;expanded[at+7]=d^expanded[at-9]&255
		self.keys=[[expanded[i*4+j]&255 for j in range(4)]for i in range(12)]
	def _add(self,rows,key):
		for i in range(4):
			for j in range(4):rows[i][j]^=key[i][j]
	def _add_con(self,rows,ks):
		for i in range(4):
			for j in range(4):rows[i][j]^=ks[i][self.con2[j]]
	def _sub(self,rows):
		for i in range(4):
			for j in range(4):rows[i][j]=self.box[rows[i][j]]&255
		old=[r[:]for r in rows]
		for i in range(4):rows[i]=old[self.con2[i]]
	def _shift(self,rows):
		flat=bytes(rows[i][j]&255 for i in range(4)for j in range(4))
		for i in range(16):rows[i//4][i%4]=flat[self.order[i]]&255
	def _shift_con(self,rows):
		old=[r[:]for r in rows]
		for i in range(4):
			for j in range(4):rows[i][j]=old[i][self.con2[j]]
	def _sub_keys(self,frm):return[self.keys[frm+i][:4]for i in range(4)]
	def _block(self,value):
		rows=[[value[i*4+j]&255 for j in range(4)]for i in range(4)];self._add_con(rows,self._sub_keys(0))
		for i in range(1,3):
			self._sub(rows);self._shift(rows)
			if i==1:self._shift_con(rows);_p114__v5__aes_mix(rows)
			self._add_con(rows,self._sub_keys(i*4))
		self._add(rows,self._sub_keys(4));return bytes(rows[i][j]&255 for i in range(4)for j in range(4))
	def encrypt(self,data,iv):
		wire,compact=self.WIRE,self.COMPACT;plaintext=bytearray(32)
		for i in range(31):
			at=i*8;acc=0
			for j in range(8):acc|=(_p114__v5__aes_src(data,at+j)>>wire[j]&1)<<compact[j]
			plaintext[i]=acc&255
		plaintext[31]=1;blocks=[];previous=bytes(iv)
		for i in range(0,len(plaintext),16):value=self._block(_p114__v5_xor_bytes(bytes(plaintext[i:i+16]),previous));blocks.append(value);previous=value
		key=b''.join(blocks);out=bytearray(data)
		for i in range(31):
			at=i*8;k=key[i]&255
			for j in range(8):bit=wire[j];mask=1<<bit&255;_p114__v5__aes_put(out,at+j,_p114__v5__aes_src(out,at+j)&(~mask&255)|(k>>compact[j]&1)<<bit)
		return bytes([key[-1]])+bytes(out)
def _p114__v5_xmxor(data,key):
	n=len(data);encoded=bytearray(n)
	for i in range(n):at=i*4&28;d0=key[at]&255;d1=key[at+1]&255;d2=_p114__v5_rotl8(data[i]&255)+d0;d2=~d2^d1;d2=_p114__v5_rotl8_3(d2&255);d2=d2+d1&255;d2=(d2^d0)&255;encoded[n-i-1]=~d2&255
	last=(encoded[-1]^encoded[-2])&255;first=encoded[0]&255;encoded[0]=~last+first&255;encoded[1]=(encoded[0]^encoded[-1]^254)+encoded[1]&255;encoded[2]=encoded[2]+(last-first^_p114__v5_rotl8_3(encoded[1]&255)^2)&255
	for i in range(n-4):temp=_p114__v5_rotl8_3(encoded[i+2]&255)^encoded[i+1]^i+3;encoded[i+3]=~temp+encoded[i+3]&255
	encoded[-1]=(encoded[-1]^encoded[-2])&255;total=sum(encoded[i+1]&255 for i in range(n-1));encoded[0]=(encoded[0]^encoded[1])+total&255;return bytes(encoded)
def _p114__v5_key_hash(sign_key,random):h=_p114__v5_sm3(sign_key+_p114__v5_le32(random)+sign_key);d1=random>>16&255;d2=(d1<<11|random>>24)^d1>>5^d1;d2=~d2;return h,_p114__v5_le32(d2)
_p114__v5_V5_MAGIC=bytes.fromhex('2d4b4fca49750d433fb5ae2c226dcc56')
_p114__v5_V5_LICENSE='646637794'
_p114__v5_V5_SIGN_KEY=bytes.fromhex('b23c2a470a20d105dc3f8c4438f8272ed46d6c89ffdcdedd5108698d26e9489d')
_p114__v5_PROCESS_NONCE=base64.urlsafe_b64encode(os.urandom(18)).decode().rstrip('=')
_p114__v5_PROCESS_STARTED=int(time.time()*1000)
def _p114__v5_rnd_int32():return int.from_bytes(os.urandom(4),'big')
def _p114__v5_medusa_v5(url,body,khronos,who):
	body_md5=_p114__v5_md5(body)if body else bytes(16);qpos=url.find('?');query=url[qpos+1:]if qpos>=0 else'';query_bytes=query.encode('utf-8');query_sm3=_p114__v5_sm3(query_bytes);ts=_p114__v5_le32(khronos);f13=_p114__v5_hash_f13v5(query_sm3,body_md5,ts,khronos);version=who['version_name'];device_info=_p114__v5_proto([[1,1,'sint'],[2,2,'sint'],[3,'8662'],[4,who['device_id']],[5,_p114__v5_PROCESS_NONCE],[6,'!noperm!'],[12,'Asia/Shanghai,8'],[13,'zh_CN'],[22,who['os_version']],[25,_p114__v5_PROCESS_STARTED,'sint'],[30,who['device_type']],[31,'HONOR'],[32,who['device_type']],[34,'HONOR']]);env=_p114__v5_proto([[6,'v04.10.03.04-bugfix'],[8,who['channel']],[12,device_info,'message'],[14,version]]);message=_p114__v5_proto([[1,_p114__v5_V5_MAGIC,'bytes'],[2,5,'sint'],[3,_p114__v5_rnd_int32(),'sint'],[4,'8662'],[5,who['device_id']],[6,_p114__v5_V5_LICENSE],[7,version],[8,'v04.10.03-ml-android'],[9,67764992,'sint'],[10,bytes(8),'bytes'],[12,khronos,'sint'],[13,f13,'bytes'],[14,query_sm3[:6],'bytes'],[15,_p114__v5_proto([[1,1,'sint'],[2,1,'sint'],[3,1,'sint'],[5,1,'sint']]),'message'],[17,khronos,'sint'],[20,'none'],[21,312,'sint'],[23,env,'message'],[24,'{"cmr":16777216,"cmr2":16777216,"un_h":11,"vpn":0,"kd":0,"dyn":"","do":1,"tk":true}']]);nonce=_p114__v5_rnd_int32();hash_,seed=_p114__v5_key_hash(_p114__v5_V5_SIGN_KEY,nonce);transformed=bytearray(_p114__v5_xmxor(message,hash_));transformed=bytearray(8)+transformed;transformed.reverse()
	for i in range(len(transformed)):transformed[i]=(transformed[i]^seed[~i&3])&255
	check=((query_sm3[0]&63)<<14|402653185|(f13[0]&63)<<8)&_p114__v5_U32;xm_rand=_p114__v5_rnd_int32();packed=bytes([202])+_p114__v5_le32(xm_rand)+_p114__v5_le32(check)+bytes(transformed)+bytes([nonce>>16&255,nonce>>24&255]);encrypted=_p114__v5_AesV3(_p114__v5_md5(_p114__v5_V5_SIGN_KEY[:16]),khronos).encrypt(packed,_p114__v5_md5(_p114__v5_V5_SIGN_KEY[16:32]));prefix=bytearray(_p114__v5_le32(5)+_p114__v5_V5_MAGIC);ts_le=_p114__v5_le32(khronos)
	for i in range(len(prefix)):prefix[i]^=ts_le[i&3]
	return base64.b64encode(bytes(prefix)+bytes([nonce&255,nonce>>8&255,0,1])+encrypted).decode('ascii')
def _p114__v5_helios_v5(khronos):
	random=_p114__v5_rnd_int32();digest=_p114__v5_md5(_p114__v5_le32(random)+b'8662');hex_ascii=digest.hex().encode('ascii');words=[int.from_bytes(hex_ascii[i*8:i*8+8],'little')for i in range(4)];queue=deque([words[2],words[3]]);b0=words[0];b8=words[1];table=[0]*35;table[0]=words[0]
	for i in range(34):x8=_p114__v5_rotr64(b8,8)+b0&_p114__v5_M64;x8^=i;queue.append(x8);x8^=_p114__v5_rotr64(b0,61);table[i+1]=x8;b0=x8;b8=queue.popleft()
	text=('%d-%s-8662'%(khronos,_p114__v5_V5_LICENSE)).encode('utf-8');pad_len=(len(text)+1+15)//16*16;pad=bytearray([16-len(text)%16&255])*pad_len;pad[:len(text)]=text;output=[]
	for at in range(0,len(pad),16):
		a=int.from_bytes(pad[at:at+8],'little');b=int.from_bytes(pad[at+8:at+16],'little')
		for i in range(34):b=table[i]^a+_p114__v5_rotr64(b,8)&_p114__v5_M64;a=b^_p114__v5_rotr64(a,61)
		output.append(a.to_bytes(8,'little')+b.to_bytes(8,'little'))
	return base64.b64encode(_p114__v5_le32(random)+b''.join(output)).decode('ascii')
def _p114__v5_encode_v5_query(values):
	parts=[]
	for(k,v)in values.items():parts.append(quote(str(k),safe='*-._~')+'='+quote(str(v),safe='*-._~'))
	return'&'.join(parts)
_p114__v5_KDF_SALT=bytes.fromhex('4dd4c2e6b83162090e52b3c7a6733ba41cb2462b829ab58a196b39db57177524f49baf7f08e8d68d26a72e37c1a95a2f1f05a51892aef2949732b62a38aadd58')
_p114__v5_REGISTER_URL='https://log5-applog-lf.fqnovel.com/service/2/device_register/?tt_data=a&cronet_version=8d40f833_2026-03-03&ttnet_version=4.2.243.31-douyin&use_store_region_cookie=1'
_p114__v5_REGISTER_UA='com.phoenix.read/72232 (Linux; U; Android 16; zh_CN; 25053RT47C; Build/BP2A.250605.031.A3)'
def _p114__v5__pkcs7(data):n=16-len(data)%16;return data+bytes([n])*n
def _p114__v5__aes_cbc_encrypt(key,iv,data):
	data=_p114__v5__pkcs7(data)
	try:from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes;enc=Cipher(algorithms.AES(key),modes.CBC(iv)).encryptor();return enc.update(data)+enc.finalize()
	except Exception:pass
	try:from Crypto.Cipher import AES;return AES.new(key,AES.MODE_CBC,iv).encrypt(data)
	except Exception:pass
	return _p114__v5_std_aes_cbc_encrypt(key,iv,data)
def _p114__v5__seal(compressed,random):derived=hashlib.sha512(hashlib.sha512(random).digest()+_p114__v5_KDF_SALT).digest();plaintext=hashlib.sha512(compressed).digest()+compressed;return bytes.fromhex('746305100000')+random+_p114__v5__aes_cbc_encrypt(derived[:16],derived[16:32],plaintext)
def _p114__v5_build_body(now,cdid,random=None):header={'display_name':'红果免费短剧','update_version_code':73932,'manifest_version_code':73932,'app_version_minor':'7.3.9.32','aid':8662,'channel':'update_64','package':'com.phoenix.read','app_version':'7.3.9.32','version_code':73932,'sdk_version':'3.7.0-rc.34-fanqie-xiaoshuo','sdk_target_version':29,'git_hash':'3a88f4e','os':'Android','os_version':'16','os_api':36,'device_model':'25053RT47C','device_brand':'Redmi','device_manufacturer':'Redmi','cpu_abi':'arm64-v8a','release_build':'b5e187f','density_dpi':520,'display_density':'mdpi','resolution':'1280x2772','language':'zh','timezone':8,'access':'wifi','not_request_sender':0,'carrier':'CHINA MOBILE','mcc_mnc':'46000','rom':'eng.root.20231116.160340','rom_version':'W528JS release-keys','cdid':cdid,'sig_hash':'56a962410c494bbaf0b58dba20cae56f','openudid':os.urandom(8).hex(),'clientudid':str(uuid.uuid4()),'ipv6_list':[],'region':'CN','tz_name':'Asia/Shanghai','tz_offset':28800,'sim_region':'cn','sim_serial_number':[],'oaid_may_support':False,'req_id':str(uuid.uuid4()),'device_platform':'android','custom':{'account_region_src':'fallback','account_region':'cn','host_bit':64,'dragon_device_type':'phone'},'pre_installed_channel':'','apk_first_install_time':now,'is_system_app':0,'sdk_flavor':'china','guest_mode':0};payload={'magic_tag':'ss_app_log','header':header,'_gen_time':now};compressed=gzip.compress(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8'),mtime=0);random=random if random is not None else os.urandom(32);return _p114__v5__seal(compressed,random)
def _p114__v5_build_headers(body,now):return{'User-Agent':_p114__v5_REGISTER_UA,'Accept':'application/json','Content-Type':'application/octet-stream;tt-data=a','log-encode-type':'gzip','x-ss-dp':'8662','x-ss-req-ticket':str(now),'x-vc-bdturing-sdk-version':'4.0.3.cn','lc':'101','sdk-version':'2','passport-sdk-version':'5051452','x-neptune':'-8|50:51:59:30:40:47:49:39','x-ss-stub':hashlib.md5(body).hexdigest().upper()}
def _p114__v5_response_id(response,name):
	value=response.get(name+'_str')
	if value in(None,''):value=response.get(name)
	if isinstance(value,bool):return''
	if isinstance(value,int):return str(value)if value>0 else''
	if isinstance(value,str):return value if value.isdigit()and any(c!='0'for c in value)and len(value)<=30 else''
	return''
def _p114__v5_parse_response(resp_bytes,status):
	if status!=200:raise RuntimeError('HTTP %d'%status)
	try:j=json.loads(resp_bytes.decode('utf-8'))
	except Exception:raise RuntimeError('无效的注册响应(JSON)')
	did=_p114__v5_response_id(j,'device_id');iid=_p114__v5_response_id(j,'install_id');code=int(j.get('code',j.get('Code',0))or 0)
	if not did or not iid or code!=0:raise RuntimeError('无效的注册响应')
	return{'device_id':did,'iid':iid,'cdid':j.get('cdid','')}
def _p114__v5_register_identity():
	last_err=None
	for attempt in range(2):
		now=int(time.time()*1000);cdid=str(uuid.uuid4());body=_p114__v5_build_body(now,cdid);headers=_p114__v5_build_headers(body,now)
		try:
			resp=requests.post(_p114__v5_REGISTER_URL,data=body,headers=headers,timeout=10)
			if resp.status_code==429 or resp.status_code>=500:raise HongguoPluginError('设备注册 HTTP %d'%resp.status_code)
			return _p114__v5_parse_response(resp.content,resp.status_code)
		except(requests.RequestException,HongguoPluginError,RuntimeError)as err:
			last_err=err
			if attempt==0:time.sleep(.35)
	raise HongguoPluginError('匿名设备注册失败: %s'%last_err)
_p114__V5_DETAIL_API='https://api5-normal-sinfonlineb.fqnovel.com/reading/bookapi/video_tab/video_detail/v1/'
_p114__V5_DETAIL_UA='com.phoenix.read/73932 (Linux; U; Android 16; zh_CN; 25053RT47C; Build/BP2A.250605.031.A3)'
_p114__V5_DETAIL_LOCK=threading.RLock()
_p114__V5_DETAIL_IDENT=None
_p114__V5_DETAIL_IDENT_AT=.0
def _p114__v5_detail_identity(force=False):
	global _p114__V5_DETAIL_IDENT,_p114__V5_DETAIL_IDENT_AT
	with _p114__V5_DETAIL_LOCK:
		if not force and _p114__V5_DETAIL_IDENT and time.time()-_p114__V5_DETAIL_IDENT_AT<6*3600:return dict(_p114__V5_DETAIL_IDENT)
		ident=_p114__v5_register_identity();_p114__V5_DETAIL_IDENT=dict(ident);_p114__V5_DETAIL_IDENT_AT=time.time();return dict(ident)
_HG_SITE='https://hongguoduanju.com'
_HG_WEB_UA='Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36'
def _hg_norm(name):return re.sub('[\\s·:：,，。!！?？~～_\\-—（）()\\[\\]【】]','',str(name or'')).lower()
def _hg_suggest(name):
	url=_HG_SITE+'/incent_resource/suggestion?app_id=8662&web_id=1234567890123456789&query='+quote(str(name or''),safe='')+'&count=20'
	try:r=requests.get(url,headers={'User-Agent':_HG_WEB_UA},timeout=(4,7));data=r.json()
	except Exception:return[]
	rows=[]
	for sug in data.get('suggest_list')or[]:
		if not isinstance(sug,dict):continue
		vd=sug.get('video_data')or{}
		if isinstance(vd,dict)and vd.get('series_id'):rows.append(vd)
	return rows
def _hg_match(name):
	wanted=_hg_norm(name)
	if not wanted:return{}
	for vd in _hg_suggest(name):
		if _hg_norm(vd.get('series_title'))==wanted:return vd
	return{}
def _dm_fetch_web(sid,vid):
	rows,seen=[],set();cursor=''
	for _ in range(12):
		q={'series_id':str(sid),'item_id':str(vid),'start_time':'0','end_time':'60','video_duration':'300','count':'50','offset':'0'}
		if cursor:q['cursor']=cursor
		try:r=requests.get(_HG_SITE+'/api/pc/danmaku',params=q,headers={'User-Agent':_HG_WEB_UA,'Referer':_HG_SITE+'/player/'+str(sid)+'/'+str(vid)},timeout=(4,8));data=r.json().get('data')or{}
		except Exception:break
		for row in data.get('items')or[]:
			try:
				rid=str(row.get('id')or'');text=str(row.get('content')or'').strip();ms=max(0,int(row.get('offset_time_ms')or 0));key=rid or(text,ms)
				if text and key not in seen:seen.add(key);rows.append((ms,text))
			except Exception:pass
		if not data.get('has_more'):break
		new_cursor=str(data.get('next_cursor')or'')
		if not new_cursor or new_cursor==cursor:break
		cursor=new_cursor
	rows.sort(key=lambda x:x[0]);return rows
def _dm_escape(text):text=re.sub('[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]','',str(text or''));return text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;').replace("'",'&apos;')
def _dm_xml(vid,rows):
	out=['<?xml version="1.0" encoding="UTF-8"?><i><chatserver>hongguo</chatserver><chatid>',_dm_escape(vid),'</chatid><mission>0</mission><maxlimit>99999</maxlimit>','<state>0</state><real_name>0</real_name><source>k-v</source>']
	for(ms,text)in rows:out.append('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'%(ms/1e3,_dm_escape(text)))
	out.append('</i>');return''.join(out).encode('utf-8')
def _dm_from_token(token):
	vid='0'
	try:
		raw=token+'='*(-len(token)%4);info=json.loads(base64.urlsafe_b64decode(raw).decode('utf-8'));name=str(info.get('n')or'');ep=int(info.get('e')or 0)
		if not name or ep<=0:return _dm_xml(vid,[])
		vd=_hg_match(name);sid=str(vd.get('series_id')or'')
		if not sid:return _dm_xml(vid,[])
		vids=[str(v or'')for v in vd.get('vid_list')or[]]
		if ep<=len(vids)and vids[ep-1].isdigit():vid=vids[ep-1]
		else:
			detail=_p114__v5_video_detail_network(sid);episodes=detail.get('list')or[];picked=next((x for x in episodes if int(x.get('idx')or 0)==ep),None)
			if picked is None and 0<ep<=len(episodes):picked=episodes[ep-1]
			vid=str((picked or{}).get('vid')or'')
		if not vid:return _dm_xml('0',[])
		return _dm_xml(vid,_dm_fetch_web(sid,vid))
	except Exception:return _dm_xml(vid,[])
class LocalStreamProxy:
	_inst=None
	@classmethod
	def instance(cls):
		if cls._inst is None:cls._inst=cls()
		return cls._inst
	def __init__(self):self._srv=None;self._port=0;self._items={};self._seq=0;self._lock=threading.Lock();self.thread=96;self.block=65536;self.readahead=8;self.hedge_after=1.5;self.max_rescue=4;self.cache=64*1024*1024
	def _ensure_server(self):
		if self._srv is not None:return True
		try:
			import http.server as _hs;import socketserver as _ss;outer=self
			class _Handler(_hs.BaseHTTPRequestHandler):
				protocol_version='HTTP/1.1'
				def log_message(self,*a):pass
				def do_HEAD(self):self.do_GET()
				def do_GET(self):outer._handle(self)
			class _Server(_ss.ThreadingMixIn,_hs.HTTPServer):daemon_threads=True;allow_reuse_address=True
			self._srv=_Server(('127.0.0.1',0),_Handler);self._port=self._srv.server_address[1];threading.Thread(target=self._srv.serve_forever,kwargs={'poll_interval':.3},daemon=True).start();return True
		except Exception:self._srv=None;return False
	def base_url(self):return'http://127.0.0.1:%d'%self._port
	def register(self,url,headers=None,size=0,refresh=None):
		if not url or not self._ensure_server():return''
		with self._lock:
			self._seq+=1;sid='%08x'%(self._seq*2654435761&4294967295);self._items[sid]={'url':url,'headers':dict(headers or{}),'size':int(size or 0),'refresh':refresh}
			if len(self._items)>96:
				for k in list(self._items.keys())[:48]:self._items.pop(k,None)
		return sid
	def _total_size(self,it):
		if it.get('size'):return it['size']
		try:
			h=dict(it['headers']);h['Range']='bytes=0-0';r=requests.get(it['url'],headers=h,stream=True,timeout=(8,12));m=re.search('/(\\d+)\\s*$',r.headers.get('Content-Range')or'')
			if m:it['size']=int(m.group(1))
			ct=r.headers.get('Content-Type')
			if ct:it['ctype']=ct
			try:r.close()
			except Exception:pass
		except Exception:pass
		return it.get('size')or 0
	@staticmethod
	def _parse_range(hdr,total):
		start,end=0,total-1 if total else 0
		if hdr:
			m=re.search('bytes=(\\d*)-(\\d*)',hdr)
			if m:
				s,e=m.group(1),m.group(2)
				if s==''and e:n=int(e);start=max(0,total-n);end=total-1
				else:start=int(s or 0);end=int(e)if e else total-1 if total else start
		if total and end>=total:end=total-1
		if end<start:end=start
		return start,end
	def _maybe_refresh(self,it):
		if not it.get('refresh'):return False
		lock=it.setdefault('_rlock',threading.Lock())
		with lock:
			if time.time()-it.get('_refreshed_at',0)<(3 if it.get('baidu')else 15):return bool(it.get('url'))
			it['_refreshed_at']=time.time()
			try:
				url,headers=it['refresh']()or('',{})
				if url:it['url']=url;it['headers']=dict(headers or{});return True
			except Exception:pass
			return False
	def _fetch_block(self,sess,it,start,end):
		sh=int(it.get('shift')or 0);want=end-start+1;expected=start+sh
		for attempt in range(3):
			try:
				h=dict(it['headers']);h['Range']='bytes=%d-%d'%(expected,end+sh);r=sess.get(it['url'],headers=h,stream=True,timeout=(10,30));status=r.status_code
				if status in(429,503):
					try:retry_after=int(r.headers.get('Retry-After')or 0)
					except Exception:retry_after=0
					try:r.close()
					except Exception:pass
					if attempt<2:time.sleep(min(5.,max(.5*(attempt+1),retry_after)));continue
					return b''
				if status!=206:
					try:r.close()
					except Exception:pass
					if(it.get('baidu')or status in(401,403,410,412))and self._maybe_refresh(it):continue
					return b''
				cr=r.headers.get('Content-Range')or'';match=re.match('bytes\\s+(\\d+)-(\\d+)/(\\d+|\\*)',cr,re.I)
				if not match or int(match.group(1))!=expected:
					try:r.close()
					except Exception:pass
					if it.get('baidu')and self._maybe_refresh(it):continue
					return b''
				buf,got=[],0
				for c in r.iter_content(65536):
					if not c:continue
					buf.append(c);got+=len(c)
					if got>=want:break
				try:r.close()
				except Exception:pass
				if got>=want:return b''.join(buf)[:want]
			except Exception:
				if it.get('baidu')and self._maybe_refresh(it):continue
		return b''
	def _sniff(self,it):
		if'_sniffed'in it:return
		it['_sniffed']=True;head=b''
		try:head=self._fetch_range(it,0,511)or b''
		except Exception:pass
		it['shift'],it['ctype']=self._sniff_head(head,it.get('url')or'')
	@staticmethod
	def _sniff_head(head,url):
		shift,ctype=0,''
		if head:
			i=head.find(b'\x1aE\xdf\xa3',0,48);j=head.find(b'ftyp',0,48)
			if j>=4 and not 8<=int.from_bytes(head[j-4:j],'big')<=64:j=-1
			if i>=0 and(j<4 or i<=j-4):shift,ctype=i,'video/x-matroska'
			elif j>=4:shift=j-4;ctype='video/quicktime'if head[j+4:j+6]==b'qt'else'video/mp4'
			elif head[:3]==b'FLV':ctype='video/x-flv'
			elif len(head)>=377 and head[0]==71 and head[188]==71 and head[376]==71:ctype='video/mp2t'
			elif head[:3]==b'ID3'or head[:2]in(b'\xff\xfb',b'\xff\xf3',b'\xff\xf2'):ctype='audio/mpeg'
		if not ctype:ctype=LocalStreamProxy._ext_mime(url)
		return shift,ctype
	@staticmethod
	def _ext_mime(url):ext=os.path.splitext((url or'').split('?')[0].lower())[1];return{'.mp4':'video/mp4','.mkv':'video/x-matroska','.flv':'video/x-flv','.ts':'video/mp2t','.m3u8':'application/vnd.apple.mpegurl','.avi':'video/x-msvideo','.mov':'video/quicktime'}.get(ext,'video/mp4')
	def _fetch_range(self,it,start,end):
		sess=requests.Session()
		try:sess.trust_env=False
		except Exception:pass
		try:return self._fetch_block(sess,it,start,end)
		finally:
			try:sess.close()
			except Exception:pass
	@staticmethod
	def _cache_get(it,idx):
		lock=it.setdefault('_cache_lock',threading.Lock());cache=it.setdefault('_cache',{})
		with lock:
			data=cache.get(idx)
			if data is not None:cache.pop(idx,None);cache[idx]=data
			return data
	def _cache_put(self,it,idx,data):
		if not data or idx<int(it.get('_played_upto')or 0):return
		lock=it.setdefault('_cache_lock',threading.Lock());cache=it.setdefault('_cache',{});limit=int(getattr(self,'cache',64*1024*1024)or 0)
		if limit<len(data):return
		with lock:
			if idx in cache:return
			cache[idx]=data;it['_cache_bytes']=int(it.get('_cache_bytes')or 0)+len(data)
			while it['_cache_bytes']>limit and len(cache)>1:oldest=next(iter(cache));old=cache.pop(oldest);it['_cache_bytes']-=len(old)
	@staticmethod
	def _cache_drop(it,idx):
		lock=it.setdefault('_cache_lock',threading.Lock());cache=it.setdefault('_cache',{})
		with lock:
			data=cache.pop(idx,None)
			if data is not None:it['_cache_bytes']=max(0,int(it.get('_cache_bytes')or 0)-len(data));it['_played_upto']=max(int(it.get('_played_upto')or 0),idx+1)
	def _pump(self,it,wfile,start,end):
		W=max(1,min(int(self.thread or 96),128));B=max(32768,int(self.block or 65536));prefetch=W*max(1,min(8,int(getattr(self,'readahead',8)or 8)));hedge_after=max(.8,float(getattr(self,'hedge_after',1.5)or 1.5));max_rescue=max(1,min(8,int(getattr(self,'max_rescue',4)or 4)));logical_total=max(0,self._total_size(it)-int(it.get('shift')or 0));first_block=start//B;last_block=end//B;nblocks=last_block-first_block+1
		if nblocks<=0 or logical_total<=0:return
		cond=threading.Condition();done={};active={};state={'next':0,'claim':0,'stop':False,'client_gone':False,'rescues':0,'cond':cond};pump_lock=it.setdefault('_cache_lock',threading.Lock())
		with pump_lock:
			previous=it.get('_pump_state');it['_pump_state']=state;played_upto=int(it.get('_played_upto')or 0);it['_played_upto']=first_block if first_block<played_upto else played_upto;cache=it.setdefault('_cache',{})
			for old_idx in[k for k in cache if k<it['_played_upto']]:old=cache.pop(old_idx);it['_cache_bytes']=max(0,int(it.get('_cache_bytes')or 0)-len(old))
		if previous is not None:
			with previous['cond']:previous['stop']=True;previous['cond'].notify_all()
		def claim_task():
			now=time.monotonic()
			while state['claim']<nblocks and state['claim']<state['next']+prefetch:
				idx=state['claim'];state['claim']+=1
				if self._cache_get(it,first_block+idx)is not None:done[idx]=True;continue
				active[idx]={'running':1,'started':now,'retried':False};return idx,False
			if state['rescues']<max_rescue:
				candidates=[idx for(idx,meta)in active.items()if idx>=state['next']and idx not in done and not meta['retried']and now-meta['started']>=hedge_after]
				if candidates:idx=min(candidates);meta=active[idx];meta['retried']=True;meta['running']+=1;state['rescues']+=1;return idx,True
			return None
		def worker():
			sess=None
			try:sess=requests.Session();sess.trust_env=False
			except Exception:sess=None
			try:
				while True:
					task=None
					with cond:
						while not state['stop']:
							task=claim_task()
							if task is not None:break
							if not active and(state['claim']>=nblocks or state['client_gone']and state['claim']>=state['next']+prefetch):return
							cond.wait(.2)
						if state['stop']or task is None:return
					idx,rescued=task;global_idx=first_block+idx;s=global_idx*B;e=min(logical_total-1,s+B-1);data=self._fetch_block(sess,it,s,e)if sess is not None else b''
					if data:self._cache_put(it,global_idx,data)
					with cond:
						if rescued:state['rescues']=max(0,state['rescues']-1)
						meta=active.get(idx)
						if meta is not None:meta['running']=max(0,meta['running']-1)
						if idx not in done:
							if data:done[idx]=True;active.pop(idx,None)
							elif meta is not None and meta['running']<=0:done[idx]=False;active.pop(idx,None)
						cond.notify_all()
			finally:
				try:
					if sess is not None:sess.close()
				except Exception:pass
		for _ in range(min(W,nblocks)):threading.Thread(target=worker,daemon=True).start()
		try:
			while True:
				data=None
				with cond:
					while state['next']<nblocks and not state['stop']:
						data=self._cache_get(it,first_block+state['next'])
						if data is not None or state['next']in done:break
						cond.wait(.3)
					if state['stop']or state['next']>=nblocks:break
					idx=state['next']
					if data is None:break
					state['next']=idx+1;cond.notify_all()
				global_idx=first_block+idx;block_start=global_idx*B;out_start=max(start,block_start);out_end=min(end,block_start+len(data)-1)
				if out_end<out_start:break
				wfile.write(data[out_start-block_start:out_end-block_start+1]);wfile.flush();self._cache_drop(it,global_idx)
		except Exception:pass
		finally:
			with cond:
				if state['next']>=nblocks:state['stop']=True
				else:state['client_gone']=True
				cond.notify_all()
	def _handle(self,handler):
		try:
			parts=handler.path.split('?')[0].strip('/').split('/')
			if len(parts)==2 and parts[0]=='dm':
				body=_dm_from_token(parts[1]);handler.send_response(200);handler.send_header('Content-Type','application/xml; charset=utf-8');handler.send_header('Content-Length',str(len(body)));handler.send_header('Cache-Control','no-store');handler.end_headers()
				if handler.command!='HEAD':handler.wfile.write(body)
				return
			if len(parts)!=2 or parts[0]!='s':handler.send_response(404);handler.send_header('Content-Length','0');handler.end_headers();return
			with self._lock:it=self._items.get(parts[1])
			if not it:handler.send_response(404);handler.send_header('Content-Length','0');handler.end_headers();return
			self._sniff(it);total=self._total_size(it)-int(it.get('shift')or 0)
			if total<=0:handler.send_response(502);handler.send_header('Content-Length','0');handler.end_headers();return
			start,end=self._parse_range(handler.headers.get('Range'),total);length=end-start+1;has_range=bool(handler.headers.get('Range'));handler.send_response(206 if has_range else 200);handler.send_header('Content-Type',it.get('ctype')or self._ext_mime(it.get('url')or''));handler.send_header('Accept-Ranges','bytes');handler.send_header('Content-Length',str(length))
			if has_range:handler.send_header('Content-Range','bytes %d-%d/%d'%(start,end,total))
			handler.end_headers();self._pump(it,handler.wfile,start,end)
		except Exception:
			try:handler.send_response(500);handler.send_header('Content-Length','0');handler.end_headers()
			except Exception:pass
class Spider(Spider):
	name='短剧搜';host='https://duanjuso.online';site_ip='154.94.234.183';BROWSER_UA='Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36'
	def __init__(self):self._quark=QuarkDrive();self._baidu=BaiduDrive();self._cover_map=None
	def _get(self,path):
		hdr={'User-Agent':self.BROWSER_UA,'Referer':self.host+'/'}
		for(url,hd,ver)in((self.host+path,hdr,True),(self.host+path,hdr,False)):
			try:
				r=requests.get(url,headers=hd,timeout=8,verify=ver)
				if r.status_code==200:return r.json()
			except Exception:pass
		try:
			h2=dict(hdr);h2['Host']='duanjuso.online';r=requests.get('https://'+self.site_ip+path,headers=h2,timeout=8,verify=False)
			if r.status_code==200:return r.json()
		except Exception:pass
		return{}
	@staticmethod
	def _b64e(obj):return base64.urlsafe_b64encode(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode('utf-8')).decode('utf-8')
	@staticmethod
	def _b64d(s):return json.loads(base64.urlsafe_b64decode(s+'='*(-len(s)%4)).decode('utf-8'))
	@staticmethod
	def _abs(url):
		if not url:return''
		full=url if url.startswith('http')else Spider.host+url;p=urllib.parse.urlsplit(full);return urllib.parse.urlunsplit((p.scheme,p.netloc,urllib.parse.quote(p.path),p.query,p.fragment))
	@staticmethod
	def _epnum(name):
		stem=re.sub('\\.[^.]+$','',str(name or''));m=re.search('第\\s*(\\d+)\\s*[集话期]',stem)
		if m:return int(m.group(1))
		nums=re.findall('\\d+',stem);return int(nums[-1])if nums else 0
	def _covers(self):
		if self._cover_map is not None:return self._cover_map
		m={}
		try:
			for it in self._get('/api/hot').get('data')or[]:
				if it.get('name')and it.get('cover'):m[it['name']]=self._abs(it['cover'])
			mj=self._get('/api/manju').get('data')or{}
			for key in('rebo','xinju'):
				for it in mj.get(key)or[]:
					if it.get('name')and it.get('cover'):m.setdefault(it['name'],self._abs(it['cover']))
		except Exception:pass
		self._cover_map=m;return m
	def _sort_dedup(self,eps):
		eps=sorted(eps,key=lambda e:self._epnum(e.get('file_name')or''));out,seen=[],set()
		for ep in eps:
			num=self._epnum(ep.get('file_name')or'')
			if num>0:
				if num in seen:continue
				seen.add(num)
			out.append(ep)
		return out
	def _quark_eps(self,share_url,drive=None):drive=drive or self._quark;return self._sort_dedup(drive.list_videos(share_url))
	def _baidu_eps(self,share_url,drive=None):
		drive=drive or self._baidu;pwd='';m=re.search('[?&]pwd=([0-9A-Za-z]+)',share_url or'')
		if m:pwd=m.group(1)
		eps=[]
		try:eps=self._sort_dedup(drive.list_videos(share_url,code=pwd))
		except Exception:eps=[]
		return eps
	def init(self,extend=''):return None
	def getName(self):return self.name
	def homeContent(self,filter=False):classes=[{'type_name':'每日新增','type_id':'daily'},{'type_name':'短剧热榜','type_id':'hot'},{'type_name':'漫剧热播','type_id':'mrebo'},{'type_name':'漫剧新剧','type_id':'mxinju'}];return{'class':classes,'filters':{},'list':[]}
	def homeVideoContent(self):
		try:r=self.categoryContent('daily','1',False,{});return{'list':r.get('list')or[]}
		except Exception:return{'list':[]}
	def _hg_search_covers(self,items):
		local=self._covers();missing=[]
		for it in items:
			name=it.get('name')or''
			if local.get(name):it['cover']=local[name]
			elif name:missing.append(name)
		names=list(dict.fromkeys(missing))
		if not names:return
		def one(name):
			try:return str(_hg_match(name).get('series_cover')or'')
			except Exception:return''
		try:
			with ThreadPoolExecutor(max_workers=8)as pool:covers=dict(zip(names,pool.map(one,names)))
			for it in items:
				if not it.get('cover')and covers.get(it.get('name')or''):it['cover']=covers[it.get('name')or'']
		except Exception:pass
	@staticmethod
	def _season_num(text):
		text=str(text or'')
		if text.isdigit():num=int(text)
		else:
			digits={'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
			if'十'in text:
				left,right=text.split('十',1)
				if left and left not in digits or right and right not in digits:return 0
				num=(digits.get(left,1)if left else 1)*10+(digits.get(right,0)if right else 0)
			else:num=digits.get(text,0)
		return num if 1<=num<=99 else 0
	@classmethod
	def _season_title(cls,name):
		raw=str(name or'').strip()
		if not raw:return 0,''
		raw=re.sub('[（(]\\s*(?:(?:更(?:新)?至?|更新至|全)\\s*)?\\d+\\s*集\\s*[）)]\\s*$','',raw).strip();token='\\d{1,2}|[零一二两三四五六七八九十]{1,3}'
		if re.search('[（(]?\\s*(?:'+token+')\\s*[-—~～至到]\\s*(?:'+token+')\\s*[季部]\\s*[）)]?',raw):return-1,''
		match=re.search('第\\s*('+token+')\\s*[季部]',raw)
		if match:num=cls._season_num(match.group(1));base=raw[:match.start()]+raw[match.end():]
		else:
			match=re.search('[（(]?\\s*('+token+')\\s*[季部]\\s*[）)]?\\s*$',raw)
			if match:num=cls._season_num(match.group(1));base=raw[:match.start()]
			else:
				num,base=0,raw;match=re.search('^(.*?)([2-9])$',raw)
				if match and len(re.findall('[\\u4e00-\\u9fff]',match.group(1)))>=2:num,base=int(match.group(2)),match.group(1)
		base=re.sub('[（(]\\s*[）)]','',base).strip(' \t\r\n：:·-—_');return(num,base)if num else(0,base)
	@staticmethod
	def _season_key(base):return re.sub('[\\W_]+','',str(base or''),flags=re.UNICODE).lower()
	def _collection_info(self,it):
		info={'n':it.get('name')or'','e':str(it.get('episodes')or''),'q':it.get('quark_url')or'','b':it.get('baidu_url')or'','p':self._abs(it.get('cover')or'')}
		if not info['p']and info['n']:info['p']=self._covers().get(info['n'],'')
		return info
	def _items_vods(self,items):
		infos=[self._collection_info(it)for it in items];groups={}
		for(idx,info)in enumerate(infos):
			season_no,base=self._season_title(info.get('n')or'');key=self._season_key(base)
			if season_no<0 or len(key)<2:continue
			groups.setdefault(key,[]).append((idx,season_no or 1,base,info))
		for entries in groups.values():
			for(_idx,season_no,_base,info)in entries:
				b_urls=[]
				for(_oidx,other_season,_obase,other)in entries:
					if other_season!=season_no or info.get('e')and str(other.get('e')or'')!=str(info.get('e')):continue
					b_url=other.get('b')or''
					if b_url and b_url not in b_urls:b_urls.append(b_url)
				own_b=info.get('b')or'';info['ba']=[u for u in b_urls if u and u!=own_b]
		collections=[]
		for entries in groups.values():
			if len(set(row[1]for row in entries))<2:continue
			merged={}
			for(_idx,season_no,_base,info)in entries:
				if season_no not in merged:merged[season_no]=dict(info)
				else:
					value=merged[season_no]
					for field in('q','b','e','p'):
						if not value.get(field)and info.get(field):value[field]=info[field]
			for(season_no,value)in merged.items():
				declared=str(value.get('e')or'');b_urls=[]
				for(_idx,row_season,_base,info)in entries:
					if row_season!=season_no or declared and str(info.get('e')or'')!=declared:continue
					b_url=info.get('b')or''
					if b_url and b_url not in b_urls:b_urls.append(b_url)
				value['b']=b_urls[0]if b_urls else'';value['ba']=b_urls[1:]
			seasons=[[season_no,merged[season_no]]for season_no in sorted(merged)];base=entries[0][2];pic=next((row[3].get('p')or''for row in entries if row[3].get('p')),'');data={'n':base,'p':pic,'s':seasons};collections.append({'vod_id':'c@'+self._b64e(data),'vod_name':base+'（合集）','vod_pic':pic,'vod_remarks':'%d季合集'%len(seasons)})
		return collections+[self._item_vod(it,infos[idx])for(idx,it)in enumerate(items)]
	def _item_vod(self,it,info=None):info=info or self._collection_info(it);rem='全%s集'%info['e']if info['e']else str(it.get('tags')or it.get('heat')or it.get('source_no')or'');return{'vod_id':'d@'+self._b64e(info),'vod_name':info['n'],'vod_pic':info['p'],'vod_remarks':rem}
	def categoryContent(self,tid,pg=1,filter=False,extend=None):
		self._cover_map=None
		try:
			pg=int(pg or 1);vods,pagecount=[],pg
			if tid=='daily':d=self._get('/api/daily_new?page=%d'%pg);items=d.get('data')or[];vods=self._items_vods(items);pagecount=pg+1 if len(items)>=20 else pg
			elif tid=='hot':
				d=self._get('/api/hot')
				for it in d.get('data')or[]:v=self._item_vod(dict(it,episodes=''));v['vod_id']='l@'+v['vod_name'];vods.append(v)
				pagecount=1
			elif tid in('mrebo','mxinju'):
				d=self._get('/api/manju');items=(d.get('data')or{}).get('rebo'if tid=='mrebo'else'xinju')or[]
				for it in items:v=self._item_vod(dict(it,episodes=''));v['vod_id']='l@'+v['vod_name'];v['vod_remarks']=str(it.get('heat')or it.get('episodes')or'');vods.append(v)
				pagecount=1
			return{'list':vods,'page':pg,'pagecount':pagecount,'limit':20,'total':len(vods)if pagecount==1 else pagecount*20}
		except Exception as e:return{'list':[],'page':int(pg or 1),'pagecount':1,'limit':20,'total':0,'error':str(e)}
	def _collection_season_eps(self,season_info):
		q,b=season_info.get('q')or'',season_info.get('b')or'';quark,baidu=QuarkDrive(),BaiduDrive()
		try:q_eps=self._quark_eps(q,quark)if q else[]
		except Exception:q_eps=[]
		b_eps=[];b_urls=[]
		for b_url in[b]+list(season_info.get('ba')or[]):
			if b_url and b_url not in b_urls:b_urls.append(b_url)
		for b_url in b_urls:
			b_eps=self._baidu_eps(b_url,baidu)if b_url else[]
			if b_eps:break
		return q_eps,b_eps,quark._stoken_cache
	def _collection_detail(self,vid,data):
		try:
			seasons=[(int(row[0]),row[1])for row in data.get('s')or[]]
			if len(seasons)<2:return{'list':[]}
			base=str(data.get('n')or'短剧');title=base+'（合集）';vod={'vod_id':vid,'vod_name':title,'vod_pic':data.get('p')or'','type_name':'短剧','vod_year':'','vod_area':'','vod_remarks':'%d季合集'%len(seasons),'vod_actor':'','vod_director':'','vod_content':title}
			with ThreadPoolExecutor(max_workers=min(6,len(seasons)))as pool:results=list(pool.map(self._collection_season_eps,[row[1]for row in seasons]))
			froms,groups=[],[]
			for((season_no,season_info),(q_eps,b_eps,stokens))in zip(seasons,results):
				self._quark._stoken_cache.update(stokens);prefix='第%d季·'%season_no
				if q_eps:
					entries=[]
					for(pos,ep)in enumerate(q_eps,1):num=self._epnum(ep.get('file_name')or'');ep_title='第%02d集'%num if 0<num<=999 else re.sub('\\.[^.]+$','',ep.get('file_name')or'');payload={'p':ep['pwd_id'],'f':ep['fid'],'t':ep.get('share_fid_token')or'','n':season_info.get('n')or'','e':num if num>0 else pos};entries.append(ep_title+'$qk:'+self._b64e(payload))
					froms.append(prefix+'夸克无限');groups.append('#'.join(entries))
				if b_eps:
					entries=[]
					for(pos,ep)in enumerate(b_eps,1):num=self._epnum(ep.get('file_name')or'');ep_title='第%02d集'%num if 0<num<=999 else re.sub('\\.[^.]+$','',ep.get('file_name')or'');payload={'u':ep.get('full')or'','w':ep.get('pwd')or'','f':ep.get('fs_id')or'','uk':ep.get('uk')or'','si':ep.get('shareid')or'','sg':ep.get('sign')or'','ts':ep.get('ts')or 0,'n':season_info.get('n')or'','e':num if num>0 else pos,'alt':season_info.get('ba')or[]};entries.append(ep_title+'$bd:'+self._b64e(payload))
					froms.append(prefix+'百度直链');groups.append('#'.join(entries))
			if not froms:return{'list':[]}
			vod['vod_play_from']='$$$'.join(froms);vod['vod_play_url']='$$$'.join(groups);return{'list':[vod]}
		except Exception as e:return{'list':[],'error':str(e)}
	def detailContent(self,ids):
		self._cover_map=None
		try:
			vid=str(ids[0])
			if vid.startswith('c@'):return self._collection_detail(vid,self._b64d(vid[2:]))
			if vid.startswith('d@'):info=self._b64d(vid[2:])
			elif vid.startswith('l@'):
				name=vid[2:];d=self._get('/api/search?q=%s&page=1&page_size=20'%quote(name));items=d.get('data')or[];exact=[it for it in items if(it.get('name_norm')or it.get('name'))==name];pick=exact[0]if exact else items[0]if items else None
				if not pick:return{'list':[]}
				info={'n':pick.get('name')or name,'e':str(pick.get('episodes')or''),'q':pick.get('quark_url')or'','b':pick.get('baidu_url')or'','p':self._covers().get(name,'')}
			else:info={'n':vid,'e':'','q':vid if'quark.cn/s/'in vid else'','b':vid if'baidu.com/s/'in vid else'','p':''}
			q,b=info.get('q')or'',info.get('b')or''
			if not q and not b and info.get('n'):
				d=self._get('/api/search?q=%s&page=1&page_size=20'%quote(str(info['n'])))
				for it in d.get('data')or[]:
					if it.get('quark_url')or it.get('baidu_url'):q=q or(it.get('quark_url')or'');b=b or(it.get('baidu_url')or'')
					if q and b:break
			vod={'vod_id':vid,'vod_name':info.get('n')or'','vod_pic':info.get('p')or'','type_name':'短剧','vod_year':'','vod_area':'','vod_remarks':'','vod_actor':'','vod_director':'','vod_content':info.get('n')or''};froms,groups=[],[];q_eps=self._quark_eps(q)if q else[]
			if q_eps:
				declared=0;mm=re.search('\\d+',str(info.get('e')or''))
				if mm:declared=int(mm.group(0))
				if len(q_eps)<3 or declared>=20 and len(q_eps)<declared*.3:
					alt=self._best_quark(info.get('n')or'',q,declared)
					if alt:q_eps=alt
				entries=[]
				for(pos,ep)in enumerate(q_eps,1):num=self._epnum(ep.get('file_name')or'');title='第%02d集'%num if 0<num<=999 else re.sub('\\.[^.]+$','',ep.get('file_name')or'');payload={'p':ep['pwd_id'],'f':ep['fid'],'t':ep.get('share_fid_token')or'','n':info.get('n')or'','e':num if num>0 else pos};entries.append(title+'$qk:'+self._b64e(payload))
				grp='#'.join(entries);froms.append('夸克无限');groups.append(grp)
			b_eps=self._baidu_eps(b)if b else[]
			if b_eps:
				entries=[]
				for(pos,ep)in enumerate(b_eps,1):num=self._epnum(ep.get('file_name')or'');title='第%02d集'%num if 0<num<=999 else re.sub('\\.[^.]+$','',ep.get('file_name')or'');payload={'u':ep.get('full')or'','w':ep.get('pwd')or'','f':ep.get('fs_id')or'','uk':ep.get('uk')or'','si':ep.get('shareid')or'','sg':ep.get('sign')or'','ts':ep.get('ts')or 0,'n':info.get('n')or'','e':num if num>0 else pos,'alt':info.get('ba')or[]};entries.append(title+'$bd:'+self._b64e(payload))
				froms.append('百度直链');groups.append('#'.join(entries))
			if not froms:
				if b:label='全%s集'%info['e']if info.get('e')else'全集';vod['vod_play_from']='百度网盘';vod['vod_play_url']=label+'$'+b;return{'list':[vod]}
				if q:vod['vod_play_from']='夸克分享(需解析)';vod['vod_play_url']='全集$'+q;return{'list':[vod]}
				return{'list':[]}
			vod['vod_play_from']='$$$'.join(froms);vod['vod_play_url']='$$$'.join(groups);vod['vod_remarks']='%d集'%(len(groups[0].split('#'))if groups[0]else 0);return{'list':[vod]}
		except Exception as e:return{'list':[],'error':str(e)}
	def _best_quark(self,name,primary_q,declared):
		best_eps=self._quark_eps(primary_q);best_n=len(best_eps);d=self._get('/api/search?q=%s&page=1&page_size=20'%quote(str(name)));items=d.get('data')or[];exact=[it for it in items if(it.get('name_norm')or it.get('name'))==name];tried,n={primary_q},0
		for it in exact+[it for it in items if it not in exact]:
			q=it.get('quark_url')or''
			if not q or q in tried:continue
			tried.add(q);n+=1
			if n>3:break
			eps=self._quark_eps(q)
			if len(eps)>best_n:best_n,best_eps=len(eps),eps
			if declared and best_n>=declared*.6:break
		return best_eps
	def searchContent(self,key,quick=False,pg='1'):
		self._cover_map=None
		try:pg=int(pg or 1);d=self._get('/api/search?q=%s&page=%d&page_size=100'%(quote(str(key)),pg));items=d.get('data')or[];self._hg_search_covers(items);vods=self._items_vods(items);tp=int(d.get('total_pages')or 1);return{'list':vods,'page':pg,'pagecount':tp if tp>=pg else pg,'limit':100,'total':d.get('total')or len(vods)}
		except Exception as e:return{'list':[],'error':str(e)}
	def _accel(self,url,headers,refresh,size=0):
		if not url:return''
		try:
			px=LocalStreamProxy.instance();px.thread=16;sid=px.register(url,headers=headers,size=size,refresh=refresh)
			if not sid:return url
			base=px.base_url();return base+'/s/'+sid
		except Exception:return url
	def _quark_dl(self,pwd_id,fid,token):info=self._quark.download_info(pwd_id,fid,token);return info.get('url')or'',int(info.get('size')or 0)
	def _danmaku(self,info):
		try:
			name=str(info.get('n')or'');ep=int(info.get('e')or 0)
			if not name or ep<=0:return{}
			px=LocalStreamProxy.instance()
			if not px._ensure_server():return{}
			token=self._b64e({'n':name,'e':ep});url=px.base_url()+'/dm/'+token;return{'danmaku':[{'name':'红果弹幕','url':url}]}
		except Exception:return{}
	def _baidu_valid(self,url,headers):
		if not url:return False,0
		try:rq=requests.get(url,headers=dict(headers or{},Range='bytes=0-0'),stream=True,timeout=(8,15));cr=rq.headers.get('Content-Range')or'';status=rq.status_code;rq.close();mm=re.search('/(\\d+)$',cr);ts_match=re.search('[?&]ts_size=(\\d+)',url);expected=int(ts_match.group(1))if ts_match else 0;return status==206 and(not expected or mm and int(mm.group(1))==expected),expected
		except Exception:return False,0
	def _baidu_candidate(self,info,attempt,cache):
		fid=info['f']
		if attempt==0 and info.get('uk')and info.get('sg'):return self._baidu.play_by_ctx(info['uk'],info['si'],fid,info['sg'],info.get('ts')or 0)
		alt=[u for u in info.get('alt')or[]if u];driver=BaiduDrive()
		if alt and attempt%2==1:
			alt_url=alt[(attempt-1)//2%len(alt)]
			if alt_url not in cache:cache[alt_url]=driver,driver.list_videos(alt_url)
			adriver,eps=cache[alt_url];target=int(info.get('e')or 0);matches=[ep for ep in eps if self._epnum(ep.get('file_name')or'')==target]
			if matches:
				ep=matches[0];r=adriver.play_by_ctx(ep.get('uk')or'',ep.get('shareid')or'',ep.get('fs_id')or fid,ep.get('sign')or'',ep.get('ts')or 0)
				if r.get('url'):return r
		return driver.play_share_by_id(info['u'],info['w'],fid)
	def playerContent(self,flag,id,vipFlags=None):
		try:
			if str(id).startswith('qk:'):
				info=self._b64d(str(id)[3:]);pwd_id,fid,token=info['p'],info['f'],info['t'];dl,size=self._quark_dl(pwd_id,fid,token);headers={'User-Agent':PC_UA,'Referer':'https://pan.quark.cn','Accept-Encoding':'identity'}
				def refresh():u,_=self._quark_dl(pwd_id,fid,token);return u,headers
				result={'parse':0,'playUrl':'','url':self._accel(dl,headers,refresh,size=size),'header':headers};result.update(self._danmaku(info));return result
			if str(id).startswith('bd:'):
				info=self._b64d(str(id)[3:]);headers={'User-Agent':BaiduDrive.UA,'Referer':'https://pan.baidu.com/'};url,expected,cache='',0,{}
				for attempt in range(12):
					r=self._baidu_candidate(info,attempt,cache);candidate=r.get('url')or'';candidate_headers=r.get('header')or headers;good,expected=self._baidu_valid(candidate,candidate_headers)
					if good:url,headers=candidate,candidate_headers;break
					if attempt<11:time.sleep(min(2.,.5*(attempt+1)))
				if url:
					px=LocalStreamProxy.instance();px.thread=16
					def refresh_baidu():
						refresh_cache={}
						for retry in range(1,9):
							try:
								rr=self._baidu_candidate(info,retry,refresh_cache);uu=rr.get('url')or'';hh=rr.get('header')or headers;good,_size=self._baidu_valid(uu,hh)
								if good:return uu,hh
							except Exception:pass
							time.sleep(.5)
						return'',{}
					sid=px.register(url,headers=headers,size=expected,refresh=refresh_baidu)
					if sid:
						with px._lock:
							if sid in px._items:px._items[sid]['baidu']=True
						url=px.base_url()+'/s/'+sid
				result={'parse':0,'playUrl':'','url':url,'header':headers};result.update(self._danmaku(info));return result
			return{'parse':1,'playUrl':'','url':id,'header':{'User-Agent':self.BROWSER_UA}}
		except Exception as e:return{'parse':0,'playUrl':'','url':'','header':{},'error':str(e)}
	def isVideoFormat(self,url):return bool(re.search('(?i)\\.(?:mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv)(?:\\?.*)?$',str(url)))
	def manualVideoCheck(self):return False
	def localProxy(self,param):return[404,'text/plain','',None]
