# -*- coding: utf-8 -*-
# 幕启星河 (zyapp) TVBox 爬虫 —— 精简版（无注释，行为与注释版一致）
# 注释完整版见同目录 幕启星河_注释版.py；两者逻辑逐项实测一致。
# 协议：引导 mqxh.txt 取 api_base → /security/attest(soft) + /security/device 拿会话
#   （ECDH+HKDF48 开 ZDV1，32B 根密钥约 5 分钟一换）→ 业务全走 POST /api/v1/zy 隧道
#   （请求 ZK1 帧 / 响应 ZYB1 帧 + v3 ECDSA 签名 + X-Zy-App 摘要头）
# extend：{"token":"<正式账号 token>","state_path":"<状态文件>","play_probe":false,"account_pool":N}
#   token 留空 = 自动注册游客（POST /auth/guest 下发 7 天 JWT，无需验证码）；
#   轮替池默认 3 个身份（可调 1-8，设 1 关闭），遇 1007/429/4002/401/1003/4014 自动换身份重试。
#   游客注册限流极凶（约 9 次/突发后回 1007 并挂连接 25 秒，重复触发递进惩罚）：
#   建池慢速（每身份间隔 3s），被限流立刻停手 10 分钟，退回无令牌状态（分类只 20 条）功能不挂。
# 缓存：内容级缓存全无（首页/分类/筛选/详情/直播/播放每次实时请求）；
#   唯一落盘是设备身份 + 会话密钥 + 令牌的 state 文件（协议必需）。
# 直播（咕噜式）：首页一个"直播"入口 → 分类页每个服务端分组一张卡片（vod_id=live://<分组id>，
#   组内频道全部作为"集"挂在"直播源"线下）→ 起播时 /live/resolve?id=<频道id> 现解析成 m3u8/flv。
#   直播直链不做实测过滤（多为短时效令牌，探测可能把一次性地址用掉）。
# 播放：铁律——宁可返回空，也不把错误页交给播放器。直链实测只读头部 2KB 判 m3u8/mp4/ts/mkv；
#   裸域名 / HTML 占位页 / 402 / 403 / 解析口空链 一律丢弃并给可读原因。
#   坑：探测不能带 Range 头（110.42.49.74:2222/jp/api.php 见 Range 直接 403）；
#       MP4 魔数 ftyp 在偏移 4（byteimg .jpg~tplv 实际回 MP4、Content-Type 报 image/jpeg）；
#       IP 风控 403（source ip is forbidden）不算死链，仍交给播放器。
# 弹幕：平台未开放弹幕接口（已扫 28 条路由均 4001/1004），本源不带弹幕。
_AI='okhttp/3.12'
_AH='application/octet-stream'
_AG='application/json'
_AF='X-App-Key'
_AE='unexpected alias'
_AD='/api/v1/home'
_AC='headers'
_AB='vod_play_url'
_AA='vod_play_from'
_A9='vod_content'
_A8='vod_remarks'
_A7='vod_pic'
_A6='vod_name'
_A5='/api/v1/zy'
_A4='Content-Type'
_A3='X-Device-Id'
_A2='P-256'
_A1='playUrl'
_A0='parse'
_z='User-Agent'
_y='exp'
_x='key'
_w='data'
_v='krot'
_u='ascii'
_t='header'
_s='class'
_r='POST'
_q='https'
_p='base'
_o='crypto_on'
_n='req'
_m='mode'
_l='user_token_exp'
_k='user_token'
_j='logo'
_i='type_name'
_h='vod_id'
_g='year'
_f='kid'
_e='session_binding'
_d='private_pem'
_c='channels'
_b='pool'
_a='http'
_Z='alias'
_Y='='
_X='session'
_W='fail'
_V='type_id'
_U='limit'
_T='pagecount'
_S='device_id'
_R='code'
_Q='renewal_pending'
_P='n'
_O='page'
_N='root'
_M='.'
_L='sha256'
_K='total'
_J='url'
_I='token'
_H='msg'
_G='id'
_F='list'
_E='name'
_D=True
_C='utf-8'
_B=False
_A=None
import base64,hashlib,hmac,html,json,os,re,secrets,struct,sys,tempfile,threading,time,uuid
from urllib.parse import quote,urljoin,urlsplit
_SITE_NAME='幕启星河'
APP_KEY='zy-e75233724e35'
APP_SIGNATURE='B07F1F20BE536E3E2B80311F6D18FDB15E03E980F9A6EB455831F871C60CD65A'
APP_VERSION='0.0.6'
APP_BUILD=6
APP_RUNTIME_PROOF='55de6f6d9adf19b28265a6f8f290b4a822c9711342f6d315b9dc54c5486a7b1cfb7963784b4c2b9dc6a2f7b3a4ba994131a2487e0f89c9'
_DEVICE_MODEL='Xiaomi 24122RKC7C'
_DEVICE_ENV=_P
TUNNEL_PREFIX='/api/v1'
BOOTSTRAP_URLS=['http://43.226.59.92:1257/mqxh.txt','http://110.42.67.130:7410/mqxh.txt']
DEFAULT_BASE='http://43.226.59.92:1999'
_PLATFORM='android'
_UA='Dart/3.13 (dart:io)'
_TIMEOUT=10,25
_TIMEOUT_FAST=4,8
_DISCOVER_TTL=600
_PROBE_TIMEOUT=5
_PROBE_DEADLINE=8
_PROBE_BYTES=2048
_GUEST_LIMIT=20
_ACCOUNT_POOL=3
_ROTATE_CODES=1007,429,4002,401,1003,4014
_REGISTER_COOLDOWN=15
_REGISTER_PACE=3.
_POOL_ABORT=600
_PROFILE_KEYS=_d,_X,_e,_Q,_k,_l
try:from base.spider import Spider as _BaseSpider
except Exception:
	class _BaseSpider:0
try:import requests
except Exception:requests=_A
try:from Crypto.Cipher import AES as _AES;from Crypto.Hash import SHA256 as _SHA256;from Crypto.PublicKey import ECC as _ECC;from Crypto.Signature import DSS as _DSS
except Exception:_AES=_SHA256=_ECC=_DSS=_A
def _log(msg):
	try:print('[muqixinghe] %s'%(msg,),file=sys.stderr)
	except Exception:0
class _ProtoError(Exception):
	def __init__(self,message,code=0):Exception.__init__(self,str(message));self.code=code if type(code)is int else 0
def _json_bytes(value):return json.dumps(value,ensure_ascii=_B,separators=(',',':'),allow_nan=_B).encode(_C)
def _nonce_hex():return secrets.token_hex(8)
def _text(value):return''if value is _A else str(value)
def _number(value,default=0):
	try:return int(value)
	except(ValueError,TypeError,OverflowError):return default
def _b64_std_decode(value):return base64.b64decode(value,validate=_D)
def _pkcs7_pad(data):count=16-len(data)%16;return data+bytes([count])*count
def _pkcs7_unpad(data):
	if not data or len(data)%16:raise ValueError('bad padded length')
	count=data[-1]
	if not 1<=count<=16 or data[-count:]!=bytes([count])*count:raise ValueError('bad pkcs7 padding')
	return data[:-count]
_ZY_SEED=1779022910,3144152284,1013885227,2773462883,1359874086,2600809173,528712690,1541445440
_MASK32=4294967295
def _rol32(value,count):return(value<<count|value>>32-count)&_MASK32
def _zy_digest(data):
	A='<8I';state=list(_ZY_SEED);padded=data+b'\x80';padded+=b'\x00'*((24-len(padded))%32);padded+=struct.pack('<Q',len(data)*8)
	for offset in range(0,len(padded),32):
		words=struct.unpack(A,padded[offset:offset+32])
		for _ in range(10):
			for i in range(8):mixed=state[i]+state[i+1&7]&_MASK32;mixed=_rol32(mixed,5)^words[i];mixed=mixed*2246822507&_MASK32;state[i]=mixed^_rol32(state[i+3&7],13)
	return struct.pack(A,*state)
def _zy_digest_hex(data):return _zy_digest(data).hex()
_STD64='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
_ZY64='ZYXWVUTSRQPONMLKJIHGFEDCBAzyxwvutsrqponmlkjihgfedcba9876543210-_'
_TO_ZY=str.maketrans(_STD64,_ZY64)
_TO_STD=str.maketrans(_ZY64,_STD64)
def _zy64_encode(raw):return base64.b64encode(raw).decode(_u).rstrip(_Y).translate(_TO_ZY)
def _zy64_decode(text):
	if any(c not in _ZY64 for c in text)or len(text)%4==1:raise ValueError('invalid zy64')
	plain=text.translate(_TO_STD);return _b64_std_decode(plain+_Y*(-len(plain)%4))
def _layer_key(key,label):return hmac.digest(key,('zy-mx1|'+label).encode(_C),_L)
def _hmac_stream(key,seed,size):
	out=b'';counter=0
	while len(out)<size:out+=hmac.digest(key,seed+struct.pack('<Q',counter),_L);counter+=1
	return out[:size]
def _block_permutation(key):
	stream=_hmac_stream(key,b'pm',64);perm=list(range(16));cursor=0
	for i in range(15,0,-1):j=(stream[cursor]|stream[cursor+1]<<8)%(i+1);perm[i],perm[j]=perm[j],perm[i];cursor+=2
	return perm
def _permute_blocks(data,permutation):
	out=bytearray(data)
	for offset in range(0,len(data)-15,16):out[offset:offset+16]=bytes(data[offset+p]for p in permutation)
	return bytes(out)
def _aes_cbc_encrypt(key,iv,data):return _AES.new(key,_AES.MODE_CBC,iv).encrypt(data)
def _aes_cbc_decrypt(key,iv,data):return _AES.new(key,_AES.MODE_CBC,iv).decrypt(data)
def _frame_encrypt(plain,key,alias,iv=_A):
	if iv is _A:iv=secrets.token_bytes(16)
	if len(iv)!=16 or not alias or _M in alias:raise ValueError('invalid frame iv/alias')
	mask=_hmac_stream(_layer_key(key,'L1'),iv[:8],len(plain));stage=bytes(a^b for(a,b)in zip(plain,mask));stage=_permute_blocks(stage,_block_permutation(_layer_key(key,'L2')));cipher=_aes_cbc_encrypt(_layer_key(key,'L3')[:16],iv,_pkcs7_pad(stage));tag=hmac.digest(_layer_key(key,'L4'),b'zy-a'+iv+cipher+alias.encode(_C),_L)[:16];return('ZK1.'+_zy64_encode(iv)+_M+_zy64_encode(cipher)+_M+_zy64_encode(tag)+_M+alias).encode(_C)
def _frame_decrypt(frame,key,expected_alias=_A):
	if isinstance(frame,bytes):frame=frame.decode(_C)
	parts=frame.strip().split(_M)
	if len(parts)!=5 or parts[0]!='ZK1':raise ValueError('invalid ZK1 frame')
	iv,cipher,tag=_zy64_decode(parts[1]),_zy64_decode(parts[2]),_zy64_decode(parts[3]);alias=parts[4]
	if len(iv)!=16 or len(tag)!=16 or not cipher or len(cipher)%16:raise ValueError('invalid ZK1 fields')
	if expected_alias is not _A and alias!=expected_alias:raise ValueError(_AE)
	expected=hmac.digest(_layer_key(key,'L4'),b'zy-a'+iv+cipher+alias.encode(_C),_L)[:16]
	if not hmac.compare_digest(tag,expected):raise ValueError('ZK1 tag mismatch')
	stage=_pkcs7_unpad(_aes_cbc_decrypt(_layer_key(key,'L3')[:16],iv,cipher));permutation=_block_permutation(_layer_key(key,'L2'));inverse=[0]*16
	for(i,value)in enumerate(permutation):inverse[value]=i
	stage=_permute_blocks(stage,inverse);mask=_hmac_stream(_layer_key(key,'L1'),iv[:8],len(stage));return bytes(a^b for(a,b)in zip(stage,mask))
def _aes_ctr(data,key,iv):
	if len(key)!=16 or len(iv)!=16:raise ValueError('AES-128-CTR key/iv must be 16 bytes')
	counter=int.from_bytes(iv,'big');out=bytearray()
	for offset in range(0,len(data),16):stream=_AES.new(key,_AES.MODE_ECB).encrypt(counter.to_bytes(16,'big'));out.extend(a^b for(a,b)in zip(data[offset:offset+16],stream));counter=counter+1&(1<<128)-1
	return bytes(out)
def _bin_decrypt(frame,key,expected_alias=_A):
	frame=bytes(frame)
	if len(frame)<34 or frame[:4]!=b'ZYB1'or frame[4]!=1:raise ValueError('invalid ZYB1 frame')
	alias_len=frame[5];nonce_at=6+alias_len;cipher_at=nonce_at+12
	if len(frame)<cipher_at+16:raise ValueError('truncated ZYB1 frame')
	alias=frame[6:nonce_at].decode(_C);nonce=frame[nonce_at:nonce_at+8];declared=struct.unpack('>I',frame[nonce_at+8:cipher_at])[0];cipher,tag=frame[cipher_at:-16],frame[-16:]
	if len(cipher)!=declared:raise ValueError('ZYB1 length mismatch')
	if expected_alias is not _A and alias!=expected_alias:raise ValueError(_AE)
	expected=hmac.digest(_layer_key(key,'B3'),b'zy-b'+frame[:-16],_L)[:16]
	if not hmac.compare_digest(tag,expected):raise ValueError('ZYB1 tag mismatch')
	stage=_aes_ctr(cipher,_layer_key(key,'B2')[:16],nonce+bytes(8));stage=bytes(value-(131*i+nonce[1]&255)&255 for(i,value)in enumerate(stage));mask=_hmac_stream(_layer_key(key,'B1'),nonce,len(stage));return bytes(a^b for(a,b)in zip(stage,mask))
def _purpose_key(root,purpose,version,kid=''):
	if len(root)!=32:raise ValueError('session root must be 32 bytes')
	if version==0:return root
	if version==1:msg='zy-kdf-v1|'+purpose
	elif version==2 and kid:msg='zy-kdf-v2|'+kid+'|'+purpose
	else:raise ValueError('unsupported kdf version')
	return hmac.digest(root,msg.encode(_C),_L)
def _negotiated_kdf(session):
	if session.get('kdf')!=1:return 0
	return 2 if session.get(_v,0)>=2 and session.get(_f)else 1
def _hkdf48(shared,device_id,fingerprint):prk=hmac.digest(b'zy-device-v3',shared,_L);info=(device_id+'|'+fingerprint).encode(_C);first=hmac.digest(prk,info+b'\x01',_L);second=hmac.digest(prk,first+info+b'\x02',_L);return first+second[:16]
def _pub_fingerprint(public_b64):return hashlib.sha256(_b64_std_decode(public_b64)).hexdigest()
def _open_device_envelope(envelope,shared,device_id,fingerprint):
	if not envelope.startswith('ZDV1.')or not shared:raise ValueError('invalid device envelope')
	value=envelope[5:].replace('-','+').replace('_','/');raw=_b64_std_decode(value+_Y*(-len(value)%4))
	if len(raw)<48 or(len(raw)-32)%16:raise ValueError('invalid envelope length')
	iv,cipher,tag=raw[:16],raw[16:-16],raw[-16:];material=_hkdf48(shared,device_id,fingerprint);associated=('zy-device-key-wrap-v1|'+device_id+'|'+fingerprint).encode(_C);expected=hmac.digest(material[16:],associated+iv+cipher,_L)[:16]
	if not hmac.compare_digest(tag,expected):raise ValueError('envelope tag mismatch')
	return material[:16],iv,cipher
def _finish_enrollment(response,public_b64,device_id,ecdh_fn):
	C='attested';B='env';A='server_pub'
	if not isinstance(response,dict)or response.get(_R)!=0:msg=response.get(_H)if isinstance(response,dict)else _A;code=response.get(_R)if isinstance(response,dict)else 0;raise _ProtoError(msg or'device enrollment rejected',code)
	data=response.get(_w)or{}
	if not all(data.get(k)for k in(_I,A,B)):raise _ProtoError('incomplete enrollment response')
	shared=ecdh_fn(data[A]);fingerprint=_pub_fingerprint(public_b64);key,iv,cipher=_open_device_envelope(data[B],shared,device_id,fingerprint);meta=json.loads(_pkcs7_unpad(_aes_cbc_decrypt(key,iv,cipher)).decode(_C));root=bytes.fromhex(_text(meta.get(_x)).strip())
	if len(root)!=32:raise _ProtoError('bad session root')
	return{_N:root,_I:_text(data[_I]),_y:_number(data.get(_y)),_Z:_text(meta.get(_Z)),_m:_text(meta.get(_m))or'aes',_n:meta.get(_n)is _D,_o:data.get(_o)is _D,'kdf':data.get('kdf'),_v:_number(meta.get(_v,data.get('key_rot'))),_f:_text(meta.get(_f,meta.get(_Z,''))),'kexp':_number(meta.get('kexp',data.get('key_exp'))),C:data.get(C)is _D}
def _v3_message(method,path,ts,nonce,body,app_key,device_id,platform,app_version,device_env,device_fp,authorization,device_token):values='v3',method,path,str(ts),nonce,hashlib.sha256(body).hexdigest(),app_key,device_id,platform,app_version,device_env,device_fp,authorization,hashlib.sha256(device_token.encode(_C)).hexdigest();return'\n'.join(values)
def _zy_app_header(session_key,alias,device_id,method,path,ts,nonce,body):mixed=_zy_digest(session_key+_zy_digest(('zy-mx2|'+device_id).encode(_C)));message='\n'.join((method,path,str(ts),nonce,hashlib.sha256(body).hexdigest()));tail=_zy_digest(mixed+message.encode(_C)).hex();return'v1.'+alias+_M+str(ts)+_M+nonce+_M+tail
def _tunnel_payload(method,path,query=_A,body=_A,bearer=_A):
	query_text='&'.join(k+_Y+quote(v,safe="-_.!~*'()")for(k,v)in(query or{}).items()if v!='');payload={'m':method,'p':path,'q':query_text}
	if body is not _A:payload['b']=body
	if bearer is not _A:payload['h']={'Authorization':'Bearer '+bearer}
	return payload
def _default_state_path():
	try:from java import jclass;context=jclass('com.chaquo.python.Python').getPlatform().getApplication();directory=str(context.getFilesDir())
	except Exception:directory=os.path.join(os.path.expanduser('~'),'.config')
	return os.path.join(directory,'muqixinghe','muqixinghe-state-v1.json')
def _atomic_write_json(path,value):
	directory=os.path.dirname(path)
	if directory:os.makedirs(directory,exist_ok=_D)
	fd,temporary=tempfile.mkstemp(prefix='.mq-',suffix='.tmp',dir=directory or _M)
	try:
		with os.fdopen(fd,'w',encoding=_C)as stream:json.dump(value,stream,ensure_ascii=_B,separators=(',',':'));stream.flush();os.fsync(stream.fileno())
		os.replace(temporary,path)
	finally:
		if os.path.exists(temporary):
			try:os.unlink(temporary)
			except OSError:0
class _Client:
	def __init__(self,state_path=_A):
		if requests is _A or _ECC is _A:raise _ProtoError('运行环境缺少 requests/Crypto 库')
		self.state_path=os.path.abspath(os.path.expanduser(state_path or _default_state_path()));self.http=requests.Session();self.http.trust_env=_B;self.lock=threading.RLock();self.base='';self.state={};self.key=_A;self.public='';self.fingerprint='';self.commit_failed=_B;self.discovery_checked_at=0;self._register_retry_at=0;self._pool_retry_at=0;self._load_state()
	def _load_state(self):
		if os.path.exists(self.state_path):
			value=_A
			try:
				with open(self.state_path,'r',encoding=_C)as stream:value=json.load(stream)
			except Exception:value=_A
			if not isinstance(value,dict)or not value.get(_S)or not value.get(_d):
				try:os.replace(self.state_path,'%s.corrupt-%d'%(self.state_path,int(time.time())))
				except Exception:0
				value=_A
			if value is _A:key=_ECC.generate(curve=_A2);self.state={_S:str(uuid.uuid4()),_d:key.export_key(format='PEM')};self._save()
			else:self.state=value
		else:key=_ECC.generate(curve=_A2);self.state={_S:str(uuid.uuid4()),_d:key.export_key(format='PEM')};self._save()
		self.key=_ECC.import_key(self.state[_d]);self.public=base64.b64encode(self.key.public_key().export_key(format='DER')).decode(_u);self.fingerprint=_pub_fingerprint(self.public);self.state[_S]='zy-and-'+self.fingerprint[:16];self.base=_text(self.state.get(_p))
	def _save(self):_atomic_write_json(self.state_path,self.state)
	def _sign(self,message):digest=_SHA256.new(message.encode(_C));signature=_DSS.new(self.key,'fips-186-3',encoding='der').sign(digest);return base64.b64encode(signature).decode(_u)
	def _ecdh(self,peer_b64):point=_ECC.import_key(_b64_std_decode(peer_b64)).pointQ;shared_point=point*self.key.d;return int(shared_point.x).to_bytes(32,'big')
	def _headers(self):return{_z:_UA,'Accept':_AG,_AF:APP_KEY,'X-App-Version':APP_VERSION,'X-App-Sign':APP_SIGNATURE,'X-Platform':_PLATFORM,_A3:self.state[_S],'X-Device-Fp':self.fingerprint,'X-Device-Fp-Ver':'3','X-Device-Env':_P,'X-Device-Model':_DEVICE_MODEL,'X-Zy-Guard-V':'1','X-Zy-Runtime-Sig':APP_SIGNATURE,'X-Zy-Runtime-Proof':APP_RUNTIME_PROOF}
	def _raw(self,method,path,body=_A,headers=_A,fast=_B):
		merged=self._headers()
		if headers:merged.update(headers)
		response=self.http.request(method,self.base+path,data=body,headers=merged,timeout=_TIMEOUT_FAST if fast else _TIMEOUT,allow_redirects=_B)
		if response.status_code!=200:raise _ProtoError('HTTP %s'%response.status_code,response.status_code)
		return response
	def discover(self,fast=_B,force=_B):
		A='base_checked_at';now=int(time.time())
		if not force and self.base and now-self.discovery_checked_at<_DISCOVER_TTL:return
		previous=self.base;timeout=_TIMEOUT_FAST if fast else(8,15)
		for url in BOOTSTRAP_URLS:
			try:
				response=self.http.get(url,timeout=timeout);response.raise_for_status();value=response.text.strip()
				if value.startswith('{'):
					try:config=json.loads(value)
					except(ValueError,TypeError):config=_A
					value=''
					if isinstance(config,dict):
						for key in('api_base','apiBase',_p):
							if _text(config.get(key)).strip():value=_text(config.get(key)).strip();break
				parsed=urlsplit(value)
				if len(value)>2048 or parsed.scheme not in(_a,_q)or not parsed.hostname or parsed.query or parsed.fragment or parsed.username or parsed.password:continue
				self.base=value.rstrip('/');self.discovery_checked_at=now;self.state[_p]=self.base;self.state[A]=now;self._save();return
			except Exception:continue
		if not previous:
			parsed=urlsplit(DEFAULT_BASE)
			if parsed.scheme in(_a,_q)and parsed.hostname and not parsed.query and not parsed.fragment and not parsed.username and not parsed.password:self.base=DEFAULT_BASE;self.discovery_checked_at=now;self.state[_p]=self.base;self.state[A]=now;self._save();return
		if previous:
			parsed=urlsplit(previous)
			if parsed.scheme in(_a,_q)and parsed.hostname and not parsed.query and not parsed.fragment and not parsed.username and not parsed.password:self.discovery_checked_at=now;return
		raise _ProtoError('引导服务器暂时不可达')
	def ensure_session(self,fast=_B):
		B='app_version';A='app_key'
		with self.lock:
			self._load_state();pending=self.state.get(_Q)
			if pending:
				try:stale=int(time.time())-int(pending)>180
				except(TypeError,ValueError):stale=_D
				if stale:self.state.pop(_Q,_A);self.state.pop(_X,_A);self.state.pop(_e,_A);self.commit_failed=_B;self._save()
			if self.commit_failed or self.state.get(_Q):raise _ProtoError('设备会话提交结果待确认')
			self.discover(fast=fast);previous=self.state.get(_X)or{};binding={A:APP_KEY,B:APP_VERSION,'app_signature':APP_SIGNATURE,_p:self.base};saved_binding=self.state.get(_e)
			if isinstance(saved_binding,dict)and saved_binding.get(A)!=APP_KEY:self.state.pop(_X,_A);self.state.pop(_e,_A);self.state.pop(_Q,_A);self._save()
			if saved_binding==binding and previous.get(_I)and min(_number(previous.get('kexp')),_number(previous.get(_y)))>int(time.time())+30:return previous
			challenge_resp=self._raw('GET','/api/v1/security/attest',fast=fast).json()
			if challenge_resp.get(_R)!=0:raise _ProtoError(challenge_resp.get(_H)or'设备挑战失败',challenge_resp.get(_R))
			challenge=challenge_resp.get(_w)or{}
			if challenge.get('required')and challenge.get(_m)!='soft':raise _ProtoError('服务器要求原 APP 的设备证明')
			timestamp=int(time.time());nonce=_nonce_hex();message='\n'.join(('zy-device-reg-v1',self.state[_S],_PLATFORM,APP_VERSION,self.public,str(timestamp),nonce));payload={_S:self.state[_S],'platform':_PLATFORM,B:APP_VERSION,'public_key':self.public,'proof':self._sign(message),'ts':timestamp,'nonce':nonce,_v:2}
			if previous.get(_I):
				payload['renew_token']=previous[_I]
				if previous.get(_N):payload['rot_proof']=hmac.new(bytes.fromhex(previous[_N]),b'zy-rot-v1',hashlib.sha256).hexdigest()
			self.state[_Q]=timestamp;self._save()
			try:response=self._raw(_r,'/api/v1/security/device',body=_json_bytes(payload),headers={_A4:_AG},fast=fast).json();session=_finish_enrollment(response,self.public,self.state[_S],self._ecdh);session[_N]=session[_N].hex();self.state[_X]=session;self.state[_e]=binding;self.state.pop(_Q,_A);self._save()
			except Exception:self.commit_failed=_D;self.state[_X]=previous;self.state[_Q]=timestamp;raise
			return session
	def request(self,path,query=_A,bearer=_A,fast=_B,method='GET',body=_A):
		try:return self._tunnel_request(path,query,bearer,fast,method,body)
		except _ProtoError as error:
			if not _is_session_expired(error):raise
		except Exception:
			try:
				with self.lock:self.discovery_checked_at=0;self.base=''
				self.discover(fast=fast,force=_D)
			except Exception:0
			return self._tunnel_request(path,query,bearer,fast,method,body)
		with self.lock:self.state.pop(_X,_A);self.state.pop(_e,_A);self.state.pop(_Q,_A);self._save()
		return self._tunnel_request(path,query,bearer,fast,method,body)
	def _tunnel_request(self,path,query=_A,bearer=_A,fast=_B,method='GET',body=_A):
		with self.lock:
			stored=self.ensure_session(fast=fast);session=dict(stored);session[_N]=bytes.fromhex(stored[_N]);version=_negotiated_kdf(session)
			if session.get(_m)!='aes'or not session.get(_o)or not session.get(_n):raise _ProtoError('服务器加密模式不受支持')
			payload=_tunnel_payload(method,path,query=query,body=body,bearer=bearer);req_key=_purpose_key(session[_N],_n,version,session.get(_f,''));body=_frame_encrypt(_json_bytes(payload),req_key,session[_Z]);headers=self._signed_headers(session,version,body,fast=fast);response=self._raw(_r,_A5,body=body,headers=headers,fast=fast);plain=self._decrypt_response(session,version,response);return self._unwrap(plain)
	def _signed_headers(self,session,version,body,fast=_B):
		headers=self._headers();ts=int(time.time());device_nonce=_nonce_hex();app_nonce=_nonce_hex();canonical=_v3_message(_r,_A5,ts,device_nonce,body,headers[_AF],headers[_A3],_PLATFORM,APP_VERSION,_DEVICE_ENV,self.fingerprint,'',session[_I]);headers['X-Sign-V']='3';headers['X-Device-Token']=session[_I];headers['X-Device-Ts']=str(ts);headers['X-Device-Nonce']=device_nonce;headers['X-Device-Sig']=self._sign(canonical)
		if version:headers['X-Zy-Kdf']=str(version)
		if session.get(_o):hdr_key=_purpose_key(session[_N],'hdr',version,session.get(_f,''));headers['X-Zy-App']=_zy_app_header(hdr_key,session[_Z],headers[_A3],_r,_A5,ts,app_nonce,body)
		if session.get(_o)and session.get(_n):headers[_A4]=_AH;headers['X-Zy-Enc']=session[_m]
		return headers
	def _decrypt_response(self,session,version,response):
		content=response.content;resp_key=_purpose_key(session[_N],'resp',version,session.get(_f,''))
		if content.startswith(b'ZYB1'):return _bin_decrypt(content,resp_key,session[_Z])
		if content.startswith(b'ZK1.'):return _frame_decrypt(content,resp_key,session[_Z])
		if response.headers.get('X-Zy-Enc'):raise _ProtoError('无法识别服务器加密响应')
		return content
	@staticmethod
	def _unwrap(plain):
		A='s';result=json.loads(plain);_check_code(result);envelope=result.get(_w)
		if not isinstance(envelope,dict)or not all(k in envelope for k in(A,'b')):raise _ProtoError('接口信封格式错误')
		if _number(envelope[A])!=200:raise _ProtoError('接口 HTTP %s'%envelope[A],_number(envelope[A]))
		inner=json.loads(_b64_std_decode(envelope['b']));_check_code(inner);return inner.get(_w)
	def user_token(self):
		with self.lock:
			token=_text(self.state.get(_k));exp=_number(self.state.get(_l))
			if token and exp>int(time.time())+300:return token
			now=int(time.time())
			if now<self._register_retry_at:return''
			token=''
			try:
				data=self.request('/api/v1/auth/guest',method=_r,body={})
				if isinstance(data,dict):token=_text(data.get(_I))
			except Exception as error:self._register_retry_at=now+_REGISTER_COOLDOWN;_log('游客令牌获取失败（冷却 %ds）: %r'%(_REGISTER_COOLDOWN,error))
			if not token:self.state.pop(_k,_A);self.state.pop(_l,_A);return''
			self.state[_k]=token;self.state[_l]=_jwt_exp(token);self._save();return token
	def drop_user_token(self):
		with self.lock:
			if self.state.pop(_k,_A)is not _A:self.state.pop(_l,_A);self._save()
	def _current_profile(self):return{name:self.state[name]for name in _PROFILE_KEYS if name in self.state}
	def _swap_profile(self,profile):
		for name in _PROFILE_KEYS:
			if name in profile:self.state[name]=profile[name]
			else:self.state.pop(name,_A)
		self.commit_failed=_B;self._save();self._load_state()
	def new_identity(self):
		with self.lock:
			if int(time.time())<self._register_retry_at:return _B
			try:key=_ECC.generate(curve=_A2)
			except Exception as error:_log('生成设备密钥失败: %r'%(error,));return _B
			pool=self.state.setdefault(_b,[]);pool.append(self._current_profile());self.state[_b]=pool
			for name in _PROFILE_KEYS:self.state.pop(name,_A)
			self.state[_d]=key.export_key(format='PEM');self._swap_profile({})
			if _REGISTER_PACE:time.sleep(_REGISTER_PACE)
			try:return bool(self.user_token())
			except Exception as error:_log('新身份注册失败: %r'%(error,));return _B
	def rotate(self):
		with self.lock:
			pool=self.state.get(_b)
			if not isinstance(pool,list)or not pool:return _B
			nxt=pool.pop(0);pool.append(self._current_profile());self.state[_b]=pool;self._swap_profile(nxt);return _D
	def ensure_pool(self,size):
		with self.lock:
			pool=self.state.get(_b)
			if not isinstance(pool,list):pool=[]
			self.state[_b]=pool
			if len(pool)>=max(0,size-1):return len(pool)+1
			if int(time.time())<self._pool_retry_at:return len(pool)+1
			while len(pool)<max(0,size-1):
				if self.new_identity():continue
				self._pool_retry_at=int(time.time())+_POOL_ABORT;_log('建池中断：注册被限流，%d 秒内不再尝试（池子 %d 个）'%(_POOL_ABORT,len(pool)+1));break
			return len(self.state.get(_b)or[])+1
	def close(self):
		try:self.http.close()
		except Exception:0
def _jwt_exp(token):
	try:
		parts=_text(token).split(_M)
		if len(parts)<2:return 0
		raw=parts[1];raw+=_Y*(-len(raw)%4);claims=json.loads(base64.urlsafe_b64decode(raw).decode(_C));return _number(claims.get(_y))
	except Exception:return 0
def _is_session_expired(error):text=_text(error.args[0])if getattr(error,'args',_A)else'';return'会话密钥已过期'in text or'会话已过期'in text
def _check_code(result):
	if not isinstance(result,dict)or result.get(_R)!=0:msg=result.get(_H)if isinstance(result,dict)else _A;code=result.get(_R)if isinstance(result,dict)else 0;raise _ProtoError(msg or'服务器返回错误',code)
def _label(value):return _text(value).replace('$','＄').replace('#','＃')
def _vod_item(value,base=''):
	A='0.0'
	if not isinstance(value,dict)or not value.get(_G):return
	picture=_text(value.get('pic'));badge=_text(value.get('badge')).strip();remarks=_text(value.get('remarks'))
	if badge and badge not in remarks:remarks=badge+'·'+remarks if remarks else badge
	year=_text(value.get(_g))
	if year in('0',A):year=''
	score=_text(value.get('score')or value.get('douban_score'))
	if score in('0',A,'0.00'):score=''
	return{_h:_text(value[_G]),_A6:_text(value.get(_E)),_A7:urljoin(base,picture)if picture else'',_A8:remarks,'vod_year':year,'vod_area':_text(value.get('area')),'vod_score':score,_i:_text(value.get(_s))}
def _vod_items(values,base=''):return[entry for entry in(_vod_item(v,base)for v in(values if isinstance(values,list)else[]))if entry]
_LIVE_NAME='直播'
_LIVE_TAG='live'
_LIVE_TID='live'
_LIVE_GROUP='live://'
_LIVE_FLAG='直播源'
def _with_live(classes):
	rows=list(classes or[]);have=set(_text(r.get(_V))for r in rows)
	if _LIVE_TID not in have:rows.append({_V:_LIVE_TID,_i:_LIVE_NAME})
	return rows
def _numeric_classes(classes):return[r for r in classes or[]if _text(r.get(_V)).isdigit()]
def _is_live_id(value):text=_text(value);return text.startswith(_LIVE_TAG)and text[len(_LIVE_TAG):].isdigit()
def _live_cid(value):return int(_text(value)[len(_LIVE_TAG):])
def _is_live_group(value):text=_text(value);return text.startswith(_LIVE_GROUP)and bool(text[len(_LIVE_GROUP):])
def _live_gid(value):return _text(value)[len(_LIVE_GROUP):]
def _flatten_categories(values):
	result,seen=[],set()
	def visit(rows):
		for row in rows if isinstance(rows,list)else[]:
			if not isinstance(row,dict):continue
			key=_text(row.get(_G))
			if key and key not in seen:seen.add(key);result.append({_V:key,_i:_text(row.get(_E))})
			visit(row.get('children'))
	visit(values);return result
def _home_list(data,base=''):
	out,seen=[],set();sections=data.get('sections')if isinstance(data,dict)else _A
	for section in sections if isinstance(sections,list)else[]:
		if not isinstance(section,dict):continue
		for entry in _vod_items(section.get('items'),base):
			if entry[_h]not in seen:seen.add(entry[_h]);out.append(entry)
	return out
def _pack_episode(vod_id,group,episode):
	vid=_number(vod_id,-1)
	if vid<=0:raise ValueError('invalid vod id')
	raw=json.dumps([vid,_number(group),_number(episode)],separators=(',',':')).encode(_C);return'mqxh:'+base64.urlsafe_b64encode(raw).decode(_u).rstrip(_Y)
def _unpack_episode(value):
	A='invalid episode reference'
	if not isinstance(value,str)or not value.startswith('mqxh:')or len(value)>256:raise ValueError(A)
	raw=value[5:];decoded=json.loads(base64.urlsafe_b64decode(raw+_Y*(-len(raw)%4)).decode(_C))
	if not isinstance(decoded,list)or len(decoded)!=3 or any(type(v)is not int for v in decoded):raise ValueError(A)
	if decoded[0]<=0 or min(decoded[1:])<0:raise ValueError('invalid episode index')
	return decoded
_LINE_CN={'1':'一','2':'二','3':'三','4':'四','5':'五','6':'六','7':'七','8':'八','9':'九'}
def _line_style(raw):
	A='🔥';text=_text(raw)
	if not text:return text
	circled={'①':'1','②':'2','③':'3','④':'4','⑤':'5','⑥':'6','⑦':'7','⑧':'8','⑨':'9','⑩':'10'};base,num=text,''
	if text and text[-1]in circled:base,num=text[:-1],circled[text[-1]]
	if not num:return A+text+A
	if num=='1':return A+base+A
	return A+base+_LINE_CN.get(num,num)+A
def _detail_vod(data,base=''):
	A='$$$'
	if not isinstance(data,dict):return
	raw=data.get('item');vod=_vod_item(raw,base)
	if not vod:return
	content=_text(raw.get('content_html')or raw.get('blurb'));vod.update({'vod_actor':_text(raw.get('actor')),'vod_director':_text(raw.get('director')),_A9:html.unescape(re.sub('<[^>]*>','',content))});lines,playlists,seen=[],[],{}
	for(group_index,group)in enumerate(data.get('play_groups')or[]):
		if not isinstance(group,dict):continue
		title=_label(_line_style(group.get(_E)or group.get('from')or'线路'+str(group_index+1)));seen[title]=seen.get(title,0)+1
		if seen[title]>1:title+=' ('+str(seen[title])+')'
		episodes=[]
		for(index,ep)in enumerate(group.get('episodes')or[]):
			if not isinstance(ep,dict):continue
			try:ref=_pack_episode(vod[_h],group_index,index)
			except ValueError:continue
			episodes.append(_label(ep.get(_E)or str(index+1))+'$'+ref)
		if episodes:lines.append(title);playlists.append('#'.join(episodes))
	vod[_AA]=A.join(lines);vod[_AB]=A.join(playlists);return vod
def _media_headers(value):
	if isinstance(value,str):
		parsed={}
		for line in value.splitlines():
			if':'in line:k,v=line.split(':',1);parsed[k.strip()]=v.strip()
		value=parsed
	if not isinstance(value,dict):return{}
	result={}
	for(key,item_value)in value.items():
		key=str(key)
		if not isinstance(item_value,(str,int,float))or any(c in key+str(item_value)for c in'\r\n')or not re.fullmatch("[!#$%&'*+.^_`|~0-9A-Za-z-]+",key):continue
		for old_key in list(result):
			if old_key.lower()==key.lower():del result[old_key]
		result[key]=str(item_value)
	return result
_ERR_MSGS={1003:'当前账号无播放权限',2002:'当前线路解析失败，请切换其他线路',401:'登录状态已失效',4002:'登录已失效',403:'服务器拒绝请求',429:'请求过于频繁，请稍后重试',1004:'接口不存在',4001:'接口路径非法',1007:'请求过于频繁，请稍后再试',4010:'请求被服务端拒绝',4011:'源已过期（服务端要求更新版本）',4014:'游客模式每个分类最多浏览 %d 条，登录后可看更多'%_GUEST_LIMIT}
_YEAR_MIN=2000
def _full_years(values):
	years=[]
	for value in values or[]:
		text=_text(value)
		if text.isdigit()and len(text)==4:years.append(int(text))
	top=max(years)if years else time.localtime().tm_year;return[str(item)for item in range(top,_YEAR_MIN-1,-1)]
def _shape_filters(data,type_name=''):
	B='value';A='v';result=[]
	if not isinstance(data,dict):data={}
	if'短剧'in _text(type_name):result.append({_x:_g,_E:'年份',B:[{_P:'全部',A:''}]+[{_P:year,A:year}for year in _full_years(data.get(_g))]})
	else:
		for(key,title)in((_s,'类型'),('area','地区'),(_g,'年份'),('lang','语言')):
			values=data.get(key)
			if not isinstance(values,list)or not values:continue
			if key!=_g and len(values)<2:continue
			options=[{_P:'全部',A:''}];options+=[{_P:_text(v),A:_text(v)}for v in values if isinstance(v,(str,int))and _text(v)];result.append({_x:key,_E:title,B:options})
	result.append({_x:'order',_E:'排序',B:[{_P:'最新',A:''},{_P:'最热',A:'hits'},{_P:'评分',A:'score'}]});return result
def _page_result(data,page,base=''):rows=_vod_items(data.get(_F),base)if isinstance(data,dict)else[];total=max(0,_number(data.get(_K)))if isinstance(data,dict)else 0;size=max(1,_number(data.get('size'),20))if isinstance(data,dict)else 20;return{_F:rows,_O:page,_T:max(1,(total+size-1)//size),_U:size,_K:total}
def _norm_options(extend):
	if isinstance(extend,dict):return dict(extend)
	if isinstance(extend,str)and extend.strip():
		try:value=json.loads(extend);return dict(value)if isinstance(value,dict)else{}
		except(ValueError,TypeError):return{}
	return{}
def _norm_ids(ids):
	if ids is _A:return[]
	if isinstance(ids,(list,tuple)):return list(ids)
	if isinstance(ids,str):
		text=ids.strip()
		if text.startswith('['):
			try:
				value=json.loads(text)
				if isinstance(value,list):return value
			except(ValueError,TypeError):0
		return[ids]if text else[]
	return[ids]
def _norm_extend(extend):
	if isinstance(extend,dict):return extend
	if isinstance(extend,str)and extend.strip():
		try:value=json.loads(extend);return value if isinstance(value,dict)else{}
		except(ValueError,TypeError):return{}
	return{}
_IP_BLOCK_MARKERS='source ip is forbidden','ip is forbidden','source_ip_forbidden','forbidden your ip'
_PROBE_UAS='okhttp/4.12.0',_AI,'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
def _looks_html(head,content_type=''):
	A=b'<html'
	if content_type.startswith('text/html'):return _D
	low=head[:96].lower();return low.startswith(A)or low.startswith(b'<!doctype html')or A in low
def _looks_media(head,content_type=''):
	A=b'ftyp'
	if not head:return _B
	if head[:7]==b'#EXTM3U':return _D
	if head[:4]==A or head[4:8]==A:return _D
	if head[:4]==b'\x1aE\xdf\xa3':return _D
	if head[:1]==b'G'and len(head)>188 and head[188:189]==b'G':return _D
	if content_type.startswith('video/'):return _D
	if content_type in('application/vnd.apple.mpegurl','application/x-mpegurl','application/mpegurl'):return _D
	if content_type==_AH:return _D
	return _B
def _pick_media_url(payload):
	if isinstance(payload,dict):
		for key in(_J,'play_url','parsed_url','m3u8','video_url'):
			value=payload.get(key)
			if isinstance(value,str):
				text=value.strip()
				if text.lower().startswith(('http://','https://')):return text
	return''
def _pick_media_headers(payload):
	if isinstance(payload,dict):
		for key in(_AC,_t):
			value=payload.get(key)
			if isinstance(value,dict):return _media_headers(value)
			if isinstance(value,str)and value.strip():return _media_headers(value)
	return{}
def _media_probe(url,headers=_A,timeout=_PROBE_TIMEOUT):
	B='replace';A='pass';base_headers={}
	if headers:base_headers.update(headers)
	reason='直链实测未通过';deadline=time.time()+_PROBE_DEADLINE
	for ua in _PROBE_UAS:
		remaining=deadline-time.time()
		if remaining<=0:break
		request_headers={_z:ua,'Accept':'*/*'};request_headers.update(base_headers)
		try:response=requests.get(url,headers=request_headers,timeout=min(timeout,max(2,remaining)),stream=_D,allow_redirects=_D)
		except Exception as error:reason='直链不可达（%s）'%str(error)[:50];continue
		status=response.status_code;content_type='';head=b''
		try:
			content_type=(response.headers.get(_A4)or'').split(';')[0].strip().lower()
			for chunk in response.iter_content(chunk_size=_PROBE_BYTES):head=chunk or b'';break
		except Exception:head=b''
		finally:
			try:response.close()
			except Exception:0
		head_text=head[:200].decode(_C,B).lower()
		if any(marker in head_text for marker in _IP_BLOCK_MARKERS):return A,url,{},'直链被源站按 IP 拦截'
		if status==403:
			if head[:1]in(b'{',b'['):return _W,url,{},'线路令牌无效或已过期（HTTP 403）'
			return A,url,{},'直链被源站按 IP 拦截（HTTP 403）'
		if status in(401,402,404,410,451):return _W,url,{},'线路已失效（HTTP %s）'%status
		if status>=400:return _W,url,{},'线路异常（HTTP %s）'%status
		if head[:1]in(b'{',b'['):
			try:payload=json.loads(head.decode(_C,B))
			except Exception:payload=_A
			inner=_pick_media_url(payload)
			if inner:
				state,final_url,extra,reason=_media_probe(inner,_pick_media_headers(payload),timeout)
				if state=='ok':return'ok',final_url,extra,''
				if state==A:return A,inner,extra,reason
				return _W,url,{},reason
			return _W,url,{},'解析接口没有返回直链'
		if _looks_media(head,content_type):
			extra={}
			if not any(key.lower()=='user-agent'for key in base_headers):extra[_z]=ua
			return'ok',url,extra,''
		if _looks_html(head,content_type):return _W,url,{},'线路返回的是网页占位页'
		snippet=head[:40].decode(_C,B).strip()
		if snippet and all(32<=ord(ch)<127 or ord(ch)>160 for ch in snippet):reason='直链不是媒体流（%s）'%snippet[:30]
		else:reason='直链内容不是媒体流'
	return _W,url,{},reason
class Spider(_BaseSpider):
	def __init__(self,*args,**kwargs):
		try:super().__init__()
		except Exception:0
		self.options={};self.client=_A;self.last_error='';self._lock=threading.RLock();self._resolved=set();self._guest_capped=set();self._pool_ready=_B
	def init(self,extend=''):
		self.options=_norm_options(extend)
		try:self._client()
		except Exception as error:self._fail(error)
	def getName(self):return _SITE_NAME
	def getDependence(self):return[]
	def _client(self):
		if self.client is _A:self.client=_Client(self.options.get('state_path')or _A)
		return self.client
	def _base(self):
		try:return self._client().base
		except Exception:return''
	def _pool_size(self):value=self.options.get('account_pool');size=_number(value,_ACCOUNT_POOL);return size if 1<=size<=8 else _ACCOUNT_POOL
	def _token(self):
		token=self.options.get(_I)
		if isinstance(token,str)and token:return token
		try:
			client=self._client();token=client.user_token()
			if token and not self._pool_ready:
				self._pool_ready=_D
				try:client.ensure_pool(self._pool_size())
				except Exception as error:_log('轮替池预注册失败: %r'%(error,))
				token=client.user_token()
			return token or _A
		except Exception as error:_log('游客令牌不可用，退回纯游客模式: %r'%(error,));return
	def _probe_enabled(self):
		value=self.options.get('play_probe')
		if value is _A:return _D
		if isinstance(value,str):return value.strip().lower()not in('0','false','no','off')
		return bool(value)
	def _fail(self,error):
		code=getattr(error,_R,0)
		if type(code)is not int or not 0<code<1000000:code=0
		if isinstance(error,_ProtoError):
			message=_ERR_MSGS.get(code)or _text(error)or'服务器请求失败'
			if code:message+='（%d）'%code
		else:message='请求失败，请稍后重试';_log('request failed: %r'%(error,))
		self.last_error=message;return message
	def _request(self,path,query=_A,fast=_B):
		client=self._client()
		try:return client.request(path,query,bearer=self._token(),fast=fast)
		except _ProtoError as error:
			code=getattr(error,_R,0)
			if code not in _ROTATE_CODES:raise
			if isinstance(self.options.get(_I),str)and self.options.get(_I):raise
			if not client.rotate():client.new_identity()
			return client.request(path,query,bearer=self._token(),fast=fast)
	def _types_and_filters(self):
		classes=_with_live(_flatten_categories(self._request('/api/v1/types')));filters={}
		for row in _numeric_classes(classes):
			try:data=self._request('/api/v1/vod/filters',{_V:row[_V]})
			except Exception:continue
			filters[row[_V]]=_shape_filters(data,row.get(_i))
		return classes,filters
	def homeContent(self,filter=_B):
		A='filters';result={_s:[],A:{},_F:[]}
		try:result[_F]=_home_list(self._request(_AD),self._base());classes,filters=self._types_and_filters();result[_s]=classes;result[A]=filters
		except Exception as error:result[_H]=self._fail(error)
		return result
	def homeVideoContent(self):
		try:return{_F:_home_list(self._request(_AD),self._base())}
		except Exception as error:return{_F:[],_H:self._fail(error)}
	def categoryContent(self,tid,pg,filter=_B,extend=_A):
		page=max(1,_number(pg,1));tid=_text(tid)
		if not tid:
			try:rows=_home_list(self._request(_AD),self._base())
			except Exception:rows=[]
			return{_F:rows,_O:page,_T:1,_U:len(rows)or 20,_K:len(rows)}
		if tid==_LIVE_TID:return self._live_category(page)
		if page>1 and tid in self._guest_capped:return{_F:[],_O:page,_T:1,_U:_GUEST_LIMIT,_K:_GUEST_LIMIT,_H:_ERR_MSGS[4014]}
		query={_V:tid,_O:str(page),'size':str(_GUEST_LIMIT)};ext=_norm_extend(extend)
		for key in(_s,'area',_g,'lang','order'):
			value=ext.get(key)
			if isinstance(value,(str,int))and _text(value):query[key]=_text(value)
		try:
			data=self._request('/api/v1/vod/list',query);result=_page_result(data,page,self._base())
			if self._token()is _A:result[_T]=1;result[_U]=_GUEST_LIMIT;result[_K]=min(_number(result.get(_K),_GUEST_LIMIT),_GUEST_LIMIT)
			return result
		except Exception as error:
			if getattr(error,_R,0)==4014:self._guest_capped.add(tid);return{_F:[],_O:page,_T:1,_U:_GUEST_LIMIT,_K:_GUEST_LIMIT,_H:self._fail(error)}
			return{_F:[],_O:page,_T:page,_U:_GUEST_LIMIT,_K:0,_H:self._fail(error)}
	def searchContent(self,key,quick=_B,pg='1'):
		page=max(1,_number(pg,1))
		try:data=self._request('/api/v1/search',{'kw':_text(key),_O:str(page)});return _page_result(data,page,self._base())
		except Exception as error:return{_F:[],_O:page,_T:page,_U:20,_K:0,_H:self._fail(error)}
	def searchContentPage(self,key,quick=_B,pg='1'):return self.searchContent(key,quick,pg)
	def _fetch_detail(self,vid):return self._request('/api/v1/vod/detail/'+str(vid))
	def _live_groups(self):
		data=self._request('/api/v1/live/channels');rows=[]
		for group in data if isinstance(data,list)else[]:
			if not isinstance(group,dict):continue
			gname=_text(group.get(_E));gid=_text(group.get(_G))or gname;chans=[]
			for chan in group.get(_c)if isinstance(group.get(_c),list)else[]:
				if not isinstance(chan,dict):continue
				cid=_text(chan.get(_G))
				if not cid:continue
				chans.append({_G:cid,_E:_text(chan.get(_E))or cid,_J:_text(chan.get(_J)),_j:_text(chan.get(_j))})
			if not chans or not gid:continue
			rows.append({_G:gid,_E:gname or _LIVE_NAME+gid,_j:_text(group.get(_j)),_c:chans})
		return rows
	def _live_card(self,group):pairs=['%s$%s%s'%(chan[_E],_LIVE_TAG,chan[_G])for chan in group[_c]];return{_h:_LIVE_GROUP+group[_G],_A6:group[_E],_A7:group[_j],_A8:'%d个频道'%len(group[_c]),_i:_LIVE_NAME,_AA:_LIVE_FLAG,_AB:'#'.join(pairs)}
	def _live_category(self,page):
		try:groups=self._live_groups()
		except Exception as error:return{_F:[],_O:1,_T:1,_U:0,_K:0,_H:self._fail(error)}
		items=[self._live_card(group)for group in groups];return{_F:items,_O:1,_T:1,_U:len(items),_K:len(items)}
	def _live_detail(self,value):
		if _is_live_group(value):
			gid=_live_gid(value)
			for group in self._live_groups():
				if group[_G]==gid:card=self._live_card(group);card[_A9]='%s 直播频道'%group[_E];return card
			raise _ProtoError('直播分组不存在')
		cid=str(_live_cid(value))
		for group in self._live_groups():
			for chan in group[_c]:
				if chan[_G]==cid:return{_h:_LIVE_TAG+cid,_A6:chan[_E],_A7:chan[_j],_A8:group[_E]or _LIVE_NAME,_i:_LIVE_NAME,_A9:'实时直播频道',_AA:_LIVE_FLAG,_AB:'%s$%s%s'%(chan[_E],_LIVE_TAG,cid)}
		raise _ProtoError('直播频道不存在')
	def _live_play(self,live_id):
		A='/api/v1/live/resolve'
		try:
			cid=str(_live_cid(live_id));url=''
			try:data=self._request(A,{_G:cid});url=_text(data.get(_J)).strip()if isinstance(data,dict)else''
			except Exception:url=''
			if not url.startswith(_a):
				for group in self._live_groups():
					for chan in group[_c]:
						if chan[_G]==cid:data=self._request(A,{_G:cid,_J:chan[_J]});url=_text(data.get(_J)).strip()if isinstance(data,dict)else'';break
					if url.startswith(_a):break
			parsed=urlsplit(url)
			if parsed.scheme not in(_a,_q):raise _ProtoError('直播地址解析失败')
			if parsed.path in('','/'):raise _ProtoError('直播地址异常（返回的是站点首页）')
			return{_A0:0,_A1:'',_J:url,_t:{_z:_AI}}
		except Exception as error:return{_A0:0,_A1:'',_J:'',_t:{},_H:self._fail(error)}
	def detailContent(self,ids):
		result=[]
		try:
			for value in _norm_ids(ids)[:5]:
				if _is_live_id(value)or _is_live_group(value):
					row=self._live_detail(value)
					if row:result.append(row)
					continue
				vid=_number(value)
				if vid<=0:continue
				data=self._fetch_detail(vid);row=_detail_vod(data,self._base())
				if row:result.append(row)
			return{_F:result}
		except Exception as error:return{_F:result,_H:self._fail(error)}
	def playerContent(self,flag,id,vipFlags=_A):
		if _is_live_id(id):return self._live_play(id)
		try:
			vid,group,episode=_unpack_episode(_text(id));data=self._request('/api/v1/vod/play/%d/%d/%d'%(vid,group+1,episode+1));value=data.get('episode')if isinstance(data,dict)else _A
			if not isinstance(value,dict):raise _ProtoError('服务器未返回播放信息')
			if value.get('encrypted')or value.get('drm'):raise _ProtoError('此线路需要原 APP 的专用解码器')
			url=_text(value.get(_J)).strip();parsed=urlsplit(url)
			if parsed.scheme not in(_a,_q):raise _ProtoError('播放地址为空或无效')
			if parsed.path in('','/'):raise _ProtoError('该线路返回的是站点地址，不是播放直链')
			headers=_media_headers(data.get(_AC))
			for(key,item_value)in _media_headers(value.get(_AC)).items():
				for old_key in list(headers):
					if old_key.lower()==key.lower():del headers[old_key]
				headers[key]=item_value
			if self._probe_enabled():
				state,final_url,extra,reason=_media_probe(url,headers)
				if state==_W:raise _ProtoError(reason or'直链实测未通过')
				if state=='ok':
					url=final_url
					for(key,item_value)in extra.items():headers[key]=item_value
				else:_log('直链实测被 IP 风控拦下，仍交给播放器: %s'%reason)
			with self._lock:
				if len(self._resolved)>=128:self._resolved.pop()
				self._resolved.add(url)
			return{_A0:0,_A1:'',_J:url,_t:headers}
		except Exception as error:return{_A0:0,_A1:'',_J:'',_t:{},_H:self._fail(error)}
	def isVideoFormat(self,url):
		if not isinstance(url,str):return _B
		with self._lock:
			if url in self._resolved:return _D
		try:return bool(re.search('\\.(m3u8|mp4|mpd|flv|mkv|ts)$',urlsplit(url).path,re.I))
		except ValueError:return _B
	def manualVideoCheck(self):return _B
	def action(self,action):
		if action=='version':return'%s %s / build %d'%(_SITE_NAME,APP_VERSION,APP_BUILD)
		return self.last_error if action=='status'else''
	def liveContent(self,url):return{}
	def localProxy(self,param):return[404,'text/plain','',{},0]
	def destroy(self):
		try:
			if self.client is not _A:self.client.close()
		except Exception:0
		with self._lock:self._resolved.clear()
