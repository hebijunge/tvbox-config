# -*- coding: utf-8 -*-
# 小苹果影视（com.hhkxxl.xcydzkj v1.0.0.8）python 源
#
# 协议机制说明（逆向自 小苹果影视_v1.0.0.8_最新.apk）：
#   1) 路由发现：轮询 Tencent COS（app_xpg_android.txt）取 enabled=true 的 domain/domain2...
#   2) 公共头 publicParams：libBaseNativeJNI.method01 -> AES-128-CBC-PKCS7（key=iv="ed5fdsgucxumegqa"）
#      转小写 hex，包一层 {"paramsData": hex}；有二级公钥时附带 RSA-1024(sig) + AES-256-ECB(sig2/sig3)
#   3) 公钥交换：POST /api/v5/find/app/zone（一级 RSA-1024 公钥）-> 重组二级 RSA-1024 公钥（剔除假段 2）
#   4) 业务接口：
#      - GET  /api/ex/v3/security/tag/list          双重 AES-256-ECB 解密 -> 栏目页签与推荐/奈飞/4K 板块
#      - GET  /api/ex/v3/drama/typeExtend?cate=     明文 JSON -> 分类筛选词典
#      - POST /api/proto/v5/drama/category          Protobuf 封装（AES-256-ECB + SecureRequest / ApiResult）
#      - POST /api/proto/v5/drama/search            Protobuf 搜索
#      - POST /api/proto/v5/drama/getDetail         Protobuf 详情与分集线路
#      - POST /api/proto/v5/videoUsableUrl          Protobuf 播放解析（含 direct=1 / .php 302 跳转追踪）
import base64
import json
import math
import os
import random
import re
import struct
import sys
import threading
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

import requests

sys.path.append('..')
try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        def fetch(self, url, headers=None, timeout=20):
            return requests.get(url, headers=headers or {}, timeout=timeout, verify=False)

# ---------------- 常量与密钥 ----------------
PKG_NAME = 'com.hhkxxl.xcydzkj'
APP_NAME_ENC = '%E5%B0%8F%E8%8B%B9%E6%9E%9C%E5%BD%B1%E8%A7%86'
APP_VER_CODE = '1008'
APP_VER_NAME = '1.0.0.8'
TENANT_ID = 'xpg'
UA = 'okhttp/4.12.0'

COS_URLS = [
    'https://xpgandroid01-1372779881.cos.ap-guangzhou.myqcloud.com/app_xpg_android.txt',
    'https://xpgandroid02-1372779881.cos.ap-hongkong.myqcloud.com/app_xpg_android.txt',
    'https://xpgandroid03-1372779881.cos.ap-beijing.myqcloud.com/app_xpg_android.txt',
    'https://xpgandroid04-1372779881.cos.ap-shanghai.myqcloud.com/app_xpg_android.txt',
    'https://xpgandroid05-1372779881-1372779881.cos.ap-chengdu.myqcloud.com/app_xpg_android.txt',
]
DEFAULT_HOSTS = ['http://122.228.193.199:30399']

METHOD01_KEY = b'ed5fdsgucxumegqa'
SAFE_CODE = b'TKIWCKTAALPASTQVEDL4VFHOY2Q0PQ=='
SAFE_SECRET = b'OC1A06E197EF10CF3F6058CA7A803B5E'
PUB1_B64 = (
    'MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50'
    'pWFoBkgUqMpKOiW+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtY'
    'hTPPC9Hz16qY7rpD6m0d2vr09/UpWQ5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZ'
    'SY/R8stwJoiitki3gwIDAQAB'
)
RAND_ALPHABET = '1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'

PAGE_SIZE = 24
CACHE_TTL = 1800
SEP_PLAY_ID = '@@@'

OFFICIAL_SOURCES = {
    'youku', 'qq', 'qiyi', 'mgtv', 'bilibili', 'sohu', 'pptv', 'leshi', 'letv', 'wasu'
}

# tag/list show* 开关 -> typeExtend 字段 -> 分类请求参数名
FILTER_SPEC = [
    ('showOrder',    'extendSort', 'vodOrderBy',  '排序', False),
    ('showCategory', 'movieClass', 'vodClass',    '类型', True),
    ('showRegion',   'area',       'vodArea',     '地区', True),
    ('showLanguage', 'lang',       'vodLang',     '语言', True),
    ('showYear',     'year',       'vodYear',     '年份', True),
    ('showState',    'state',      'vodState',    '状态', True),
    ('showVersion',  'version',    'vodVersion',  '版本', True),
    ('showStar',     'star',       'vodActor',    '明星', True),
    ('showDirector', 'director',   'vodDirector', '导演', True),
]

_RSA_CACHE = {}
_RSA_LOCK = threading.Lock()


# ---------------- 基础加解密与 Protobuf 编解码 ----------------
def _pkcs7_pad(data, block=16):
    n = block - (len(data) % block)
    return data + bytes([n]) * n


def _pkcs7_unpad(data):
    if not data:
        return b''
    n = data[-1]
    if 1 <= n <= 16 and data[-n:] == bytes([n]) * n:
        return data[:-n]
    return data


def _aes_module():
    from Crypto.Cipher import AES
    return AES


def _aes_cbc_hex(key, iv, text):
    aes = _aes_module()
    raw = _pkcs7_pad(text.encode('utf-8'))
    return aes.new(key, aes.MODE_CBC, iv).encrypt(raw).hex()


def _aes_ecb_enc_b64(key, text):
    aes = _aes_module()
    raw = _pkcs7_pad(text.encode('utf-8'))
    return base64.b64encode(aes.new(key, aes.MODE_ECB).encrypt(raw)).decode('ascii')


def _aes_ecb_dec_b64(key, raw_b64):
    aes = _aes_module()
    ct = base64.b64decode(raw_b64)
    return _pkcs7_unpad(aes.new(key, aes.MODE_ECB).decrypt(ct))


def _read_der_len(buf, pos):
    first = buf[pos]
    pos += 1
    if first < 0x80:
        return first, pos
    cnt = first & 0x7F
    return int.from_bytes(buf[pos:pos + cnt], 'big'), pos + cnt


def _parse_rsa_spki(pub_b64):
    """解析 X.509 SubjectPublicKeyInfo Base64，返回 (n, e, modulus_bytes)。"""
    with _RSA_LOCK:
        cached = _RSA_CACHE.get(pub_b64)
        if cached:
            return cached
    der = base64.b64decode(pub_b64)
    if der[0] != 0x30:
        raise ValueError('Invalid SPKI sequence')
    _, pos = _read_der_len(der, 1)
    # 跳过 AlgorithmIdentifier SEQUENCE
    if der[pos] != 0x30:
        raise ValueError('Invalid SPKI alg')
    alg_len, alg_pos = _read_der_len(der, pos + 1)
    pos = alg_pos + alg_len
    # BIT STRING (跳过 1 字节 unused bits)
    if der[pos] != 0x03:
        raise ValueError('Invalid SPKI bitstring')
    _, pos = _read_der_len(der, pos + 1)
    pos += 1
    # RSAPublicKey SEQUENCE
    if der[pos] != 0x30:
        raise ValueError('Invalid RSAPublicKey')
    _, pos = _read_der_len(der, pos + 1)
    if der[pos] != 0x02:
        raise ValueError('Invalid RSA modulus')
    n_len, pos = _read_der_len(der, pos + 1)
    n = int.from_bytes(der[pos:pos + n_len], 'big')
    pos += n_len
    if der[pos] != 0x02:
        raise ValueError('Invalid RSA exponent')
    e_len, pos = _read_der_len(der, pos + 1)
    e = int.from_bytes(der[pos:pos + e_len], 'big')
    k = (n.bit_length() + 7) // 8
    val = (n, e, k)
    with _RSA_LOCK:
        _RSA_CACHE[pub_b64] = val
    return val


def _rsa_enc(pub_b64, text):
    """纯 Python RSA PKCS#1 v1.5 Type-2 加密，避免 Chaquopy 缺失 RSA 模块。"""
    n, e, k = _parse_rsa_spki(pub_b64)
    msg = text.encode('utf-8')
    ps_len = k - 3 - len(msg)
    if ps_len < 8:
        raise ValueError('RSA message too long')
    ps = bytearray()
    while len(ps) < ps_len:
        for b in os.urandom(ps_len - len(ps) + 8):
            if b:
                ps.append(b)
                if len(ps) == ps_len:
                    break
    em = b'\x00\x02' + bytes(ps) + b'\x00' + msg
    ct = pow(int.from_bytes(em, 'big'), e, n).to_bytes(k, 'big')
    return base64.b64encode(ct).decode('ascii')


def _varint(n):
    out = bytearray()
    n = int(n)
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


def _pb_str(field, s):
    b = s.encode('utf-8') if isinstance(s, str) else s
    return _varint((field << 3) | 2) + _varint(len(b)) + b


def _pb_int(field, n):
    return _varint((field << 3) | 0) + _varint(n)


def _read_varint(buf, pos):
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _parse_pb(buf):
    fields = {}
    pos = 0
    end = len(buf)
    while pos < end:
        tag, pos = _read_varint(buf, pos)
        fn = tag >> 3
        wt = tag & 7
        if wt == 0:
            v, pos = _read_varint(buf, pos)
        elif wt == 2:
            ln, pos = _read_varint(buf, pos)
            v = buf[pos:pos + ln]
            pos += ln
        elif wt == 5:
            v = struct.unpack('<I', buf[pos:pos + 4])[0]
            pos += 4
        elif wt == 1:
            v = struct.unpack('<Q', buf[pos:pos + 8])[0]
            pos += 8
        else:
            raise ValueError('Unsupported protobuf wire type: %s' % wt)
        fields.setdefault(fn, []).append(v)
    return fields


def _pb_str_val(pb, fn, default=''):
    vals = pb.get(fn)
    if not vals:
        return default
    v = vals[0]
    if isinstance(v, (bytes, bytearray)):
        return v.decode('utf-8', 'replace')
    return str(v)


def _pb_int_val(pb, fn, default=0):
    vals = pb.get(fn)
    return int(vals[0]) if vals else default


def _pb_float_val(pb, fn, default=0.0):
    vals = pb.get(fn)
    if not vals:
        return default
    return struct.unpack('<f', struct.pack('<I', int(vals[0])))[0]


def _rand_str(length):
    return ''.join(random.sample(RAND_ALPHABET, length - 1)) + '='


def _clean_pic(url):
    u = str(url or '').strip()
    if not u:
        return ''
    if u.startswith('//'):
        u = 'https:' + u
    return u


def _to_int(v, default=0):
    try:
        return int(str(v).strip())
    except Exception:
        return default


def _extract_hosts_from_cfg(obj):
    if isinstance(obj, list):
        hosts = []
        for item in obj:
            hosts.extend(_extract_hosts_from_cfg(item))
        return hosts
    if not isinstance(obj, dict):
        return []
    if obj.get('enabled') is False:
        return []
    ordered = []
    for k in ('domain', 'domain2'):
        v = str(obj.get(k) or '').strip().rstrip('/')
        if v.startswith('http') and v not in ordered:
            ordered.append(v)
    extra = []
    for k, v in obj.items():
        if k.startswith('domain') and len(k) > 6 and k[6:].isdigit():
            u = str(v or '').strip().rstrip('/')
            if u.startswith('http'):
                extra.append((int(k[6:]), u))
    for _, u in sorted(extra):
        if u not in ordered:
            ordered.append(u)
    return ordered


def _is_official_line(source, path_u):
    s = (source or '').strip().lower()
    if s in OFFICIAL_SOURCES:
        return True
    p = (path_u or '').split('?', 1)[0].strip().lower()
    return p.endswith('.html') or p.endswith('.shtml')


class Spider(Spider):
    host = DEFAULT_HOSTS[0]

    def init(self, extend=''):
        self._lock = threading.RLock()
        self._sess = requests.Session()
        self._sess.headers.update({'User-Agent': UA})
        raw_id = uuid.uuid4().hex
        self._udid = raw_id[:15]
        self._uuid = raw_id.upper()

        self._forced_host = ''
        self._page_size = PAGE_SIZE
        self._hosts = []
        self._hosts_ts = 0.0
        self._pub2 = ''
        self._zone_ts = 0.0
        self._tags_cache = None
        self._tags_ts = 0.0
        self._filters_cache = {}
        self._parse_ext(extend)

    def getName(self):
        return '小苹果APP'

    def isVideoFormat(self, url):
        u = (url or '').split('?', 1)[0].lower()
        return any(u.endswith(ext) or (ext in u) for ext in ('.m3u8', '.mp4', '.flv', '.mkv', '.ts'))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        sess = getattr(self, '_sess', None)
        if sess is not None:
            try:
                sess.close()
            except Exception:
                pass

    def localProxy(self, param):
        return None

    def _parse_ext(self, extend):
        ext = (extend or '').strip()
        if not ext:
            return
        if ext.startswith('{'):
            try:
                j = json.loads(ext)
            except Exception:
                j = None
            if isinstance(j, dict):
                h = str(j.get('host') or j.get('base') or j.get('url') or '').strip().rstrip('/')
                if h.startswith('http'):
                    self._forced_host = h
                ps = _to_int(j.get('page_size'), 0)
                if 5 <= ps <= 60:
                    self._page_size = ps
                return
        if ext.startswith('http'):
            self._forced_host = ext.rstrip('/')

    # ---------------- 域名发现与签名传输 ----------------
    def _discover_hosts(self, force=False):
        if self._forced_host:
            return [self._forced_host]
        now = time.time()
        if not force and self._hosts and (now - self._hosts_ts) < CACHE_TTL:
            return list(self._hosts)
        found = []
        for u in COS_URLS:
            try:
                r = self._sess.get(u, timeout=6, verify=False)
                if r.status_code != 200 or not r.text.strip():
                    continue
                cfg = r.json()
                found = _extract_hosts_from_cfg(cfg)
                if found:
                    break
            except Exception:
                continue
        for dh in DEFAULT_HOSTS:
            if dh not in found:
                found.append(dh)
        self._hosts = found
        self._hosts_ts = now
        return list(found)

    def _make_public_params(self, pub2=''):
        m = {
            'plat': 'android',
            'vOs': '15',
            '_vOsCode': '35',
            'vApp': APP_VER_CODE,
            'vName': APP_VER_NAME,
            'subPkg': PKG_NAME,
            'pkg': PKG_NAME,
            'appName': APP_NAME_ENC,
            'udid': self._udid,
            'uuid': self._uuid,
            'chid': '10000',
            'tenantId': TENANT_ID,
            'v': 1,
            'young': 0,
        }
        if pub2:
            ts = int(time.time() * 1000)
            rstr = _rand_str(16)
            aes_sig = _aes_ecb_enc_b64(SAFE_SECRET, str(ts) + rstr)
            m['timestamp'] = ts
            m['random_str'] = rstr
            m['sig'] = _rsa_enc(pub2, str(ts) + rstr + APP_VER_CODE)
            m['sig2'] = aes_sig[:8]
            m['sig3'] = aes_sig[8:]
        pd = _aes_cbc_hex(METHOD01_KEY, METHOD01_KEY, json.dumps(m, separators=(',', ':')))
        return json.dumps({'paramsData': pd}, separators=(',', ':'))

    def _fetch_zone(self, force=False):
        with self._lock:
            now = time.time()
            if not force and self._pub2 and (now - self._zone_ts) < CACHE_TTL:
                return self._hosts, self._pub2
            hosts = self._discover_hosts(force=force)
            ts = int(time.time() * 1000)
            rstr = _rand_str(16)
            sign = _rsa_enc(PUB1_B64, str(ts) + rstr)
            body = (
                _pb_int(1, ts)
                + _pb_str(2, sign)
                + _pb_str(3, _rand_str(16))
                + _pb_str(4, rstr)
                + _pb_str(5, _rand_str(16))
            )
            last_err = None
            for i, base in enumerate(hosts):
                try:
                    r = self._sess.post(
                        base + '/api/v5/find/app/zone',
                        data=body,
                        headers={
                            'Content-Type': 'application/x-protobuf',
                            'Accept': 'application/x-protobuf',
                            'publicParams': self._make_public_params(),
                        },
                        timeout=10,
                        verify=False,
                    )
                    if r.status_code != 200 or not r.content:
                        last_err = RuntimeError('zone HTTP %s' % r.status_code)
                        continue
                    api = _parse_pb(r.content)
                    if _pb_int_val(api, 1) != 200 or not api.get(3):
                        last_err = RuntimeError('zone code=%s msg=%s' % (_pb_int_val(api, 1), _pb_str_val(api, 2)))
                        continue
                    rp = _parse_pb(api[3][0])
                    # MaxApplication.fakePosStr == "2"，有效分段为 1, 3, 4, 5
                    pub2 = b''.join([rp[1][0], rp[3][0], rp[4][0], rp[5][0]]).decode('ascii')
                    if i > 0:
                        hosts = [base] + [h for h in hosts if h != base]
                        self._hosts = hosts
                    self._pub2 = pub2
                    self._zone_ts = now
                    return hosts, pub2
                except Exception as e:
                    last_err = e
                    continue
            raise last_err or RuntimeError('find/app/zone failed')

    def _encode_secure_query(self, params):
        parts = []
        for k, v in params.items():
            if v is None or v == '':
                continue
            parts.append('%s=%s' % (k, v))
        q = '&'.join(parts)
        ts = int(time.time() * 1000)
        r8 = _rand_str(8)
        s2 = r8 + _aes_ecb_enc_b64(SAFE_CODE, q + str(ts))
        return (
            _pb_str(1, s2[:20])
            + _pb_str(2, s2[20:])
            + _pb_str(3, _rand_str(20))
            + _pb_int(4, ts)
            + _pb_str(5, r8)
        )

    def _post_proto(self, path, params):
        last_err = None
        for attempt in range(2):
            hosts, pub2 = self._fetch_zone(force=(attempt > 0))
            body = self._encode_secure_query(params)
            for base in hosts:
                try:
                    r = self._sess.post(
                        base + path,
                        data=body,
                        headers={
                            'Content-Type': 'application/x-protobuf',
                            'Accept': 'application/x-protobuf',
                            'publicParams': self._make_public_params(pub2),
                        },
                        timeout=12,
                        verify=False,
                    )
                    if r.status_code != 200 or not r.content:
                        last_err = RuntimeError('%s HTTP %s' % (path, r.status_code))
                        continue
                    api = _parse_pb(r.content)
                    code = _pb_int_val(api, 1)
                    if code == 200:
                        return api
                    last_err = RuntimeError('%s code=%s msg=%s' % (path, code, _pb_str_val(api, 2)))
                    if code in (401, 403, 1001, 1002, 1008):
                        break  # 签名或公钥过期，触发下一轮 force 刷新
                    return api
                except Exception as e:
                    last_err = e
                    continue
        if last_err:
            raise last_err
        return {}

    def _get_json(self, path, encrypted=False):
        last_err = None
        for attempt in range(2):
            hosts, pub2 = self._fetch_zone(force=(attempt > 0))
            for base in hosts:
                try:
                    r = self._sess.get(
                        base + path,
                        headers={'publicParams': self._make_public_params(pub2)},
                        timeout=12,
                        verify=False,
                    )
                    if r.status_code != 200 or not r.content:
                        last_err = RuntimeError('%s HTTP %s' % (path, r.status_code))
                        continue
                    j = r.json()
                    if j.get('code') != 200:
                        last_err = RuntimeError('%s code=%s msg=%s' % (path, j.get('code'), j.get('msg')))
                        if j.get('code') in (401, 403, 1001, 1002, 1008):
                            break
                        return None
                    data = j.get('data')
                    if encrypted and isinstance(data, str):
                        p1 = _aes_ecb_dec_b64(SAFE_CODE, data)
                        p2 = _aes_ecb_dec_b64(SAFE_SECRET, p1)
                        return json.loads(p2.decode('utf-8'))
                    return data
                except Exception as e:
                    last_err = e
                    continue
        if last_err:
            print('小苹果APP GET 失败(%s): %s' % (path, last_err))
        return None

    # ---------------- 数据模型转换 ----------------
    def _tags(self, force=False):
        now = time.time()
        if not force and self._tags_cache is not None and (now - self._tags_ts) < CACHE_TTL:
            return self._tags_cache
        data = self._get_json('/api/ex/v3/security/tag/list', encrypted=True)
        if isinstance(data, list) and data:
            self._tags_cache = data
            self._tags_ts = now
            return data
        return self._tags_cache or []

    def _vod_from_json(self, item):
        vid = item.get('id')
        if not vid:
            return None
        cov = item.get('coverImage') or {}
        pic = _clean_pic(cov.get('path') or cov.get('thumbnailPath'))
        remark = str(item.get('remark') or '').strip()
        if not remark:
            stars = item.get('stars') or 0
            if stars:
                remark = '%s分' % stars
        return {
            'vod_id': str(vid),
            'vod_name': str(item.get('name') or '').strip(),
            'vod_pic': pic,
            'vod_remarks': remark,
        }

    def _vod_from_pb(self, raw):
        d = _parse_pb(raw)
        vid = _pb_int_val(d, 3)
        if not vid:
            return None
        pic = ''
        if d.get(2):
            cov = _parse_pb(d[2][0])
            pic = _clean_pic(_pb_str_val(cov, 1) or _pb_str_val(cov, 2))
        remark = _pb_str_val(d, 13).strip()
        if not remark:
            stars = _pb_float_val(d, 6)
            if stars > 0:
                remark = '%.1f分' % stars
        return {
            'vod_id': str(vid),
            'vod_name': _pb_str_val(d, 5).strip(),
            'vod_pic': pic,
            'vod_remarks': remark,
        }

    def _collect_section_vods(self, tag_obj):
        seen = set()
        out = []
        for sec in (tag_obj.get('sections') or []):
            for it in (sec.get('vodList') or []):
                v = self._vod_from_json(it)
                if v and v['vod_id'] not in seen:
                    seen.add(v['vod_id'])
                    out.append(v)
        return out

    def _build_filter_for_tag(self, tg):
        tid = _to_int(tg.get('typeId'))
        if tid <= 0:
            return tid, []
        cached = self._filters_cache.get(tid)
        if cached is not None:
            return tid, cached
        raw = self._get_json('/api/ex/v3/drama/typeExtend?cate=%d' % tid, encrypted=False) or {}
        items = []
        for show_key, ext_key, param_key, label, add_all in FILTER_SPEC:
            if tg.get(show_key, 0) != 1:
                continue
            vals = [x.strip() for x in str(raw.get(ext_key) or '').split(',') if x.strip()]
            if not vals:
                continue
            opts = [{'n': '全部', 'v': ''}] if add_all else []
            opts.extend({'n': x, 'v': x} for x in vals)
            items.append({'key': param_key, 'name': label, 'value': opts})
        if items:
            self._filters_cache[tid] = items
        return tid, items

    # ---------------- TVBox Spider 标准方法 ----------------
    def homeContent(self, filter):
        classes = []
        filters = {}
        videos = []
        try:
            tags = [t for t in self._tags() if t.get('state', 1) == 1]
            rec_tag = None
            mode1_tags = []
            for tg in tags:
                mode = _to_int(tg.get('mode'), 1)
                name = str(tg.get('name') or '').strip()
                if mode == 2:
                    if rec_tag is None and (name == '推荐' or tg.get('sections')):
                        rec_tag = tg
                    if name != '推荐' and tg.get('sections'):
                        classes.append({'type_id': 'tag:%s' % tg.get('id'), 'type_name': name})
                elif _to_int(tg.get('typeId')) > 0:
                    classes.append({'type_id': str(tg['typeId']), 'type_name': name})
                    mode1_tags.append(tg)
            if rec_tag:
                videos = self._collect_section_vods(rec_tag)
            if filter and mode1_tags:
                missing = [tg for tg in mode1_tags if _to_int(tg.get('typeId')) not in self._filters_cache]
                if missing:
                    with ThreadPoolExecutor(max_workers=min(8, len(missing))) as pool:
                        for tid, items in pool.map(self._build_filter_for_tag, missing):
                            if items:
                                filters[str(tid)] = items
                for tg in mode1_tags:
                    k = str(tg['typeId'])
                    if k not in filters and tg['typeId'] in self._filters_cache:
                        filters[k] = self._filters_cache[tg['typeId']]
        except Exception as e:
            print('小苹果APP 首页异常: %s' % e)
        if not classes:
            classes = [
                {'type_id': '2', 'type_name': '剧集'},
                {'type_id': '1', 'type_name': '电影'},
                {'type_id': '4', 'type_name': '动漫'},
                {'type_id': '3', 'type_name': '综艺'},
                {'type_id': '5', 'type_name': '短剧'},
                {'type_id': '20', 'type_name': '直播'},
            ]
        return {'class': classes, 'filters': filters, 'list': videos}

    def homeVideoContent(self):
        return {'list': self.homeContent(False).get('list', [])}

    def _query_drama_page(self, path, params, pg):
        """通用剧目分页接口封装（category / search 共用）。"""
        res = self._post_proto(path, params)
        vods, total = [], 0
        if res.get(3):
            page_pb = _parse_pb(res[3][0])
            total = _pb_int_val(page_pb, 16)
            for raw in page_pb.get(1, []):
                v = self._vod_from_pb(raw)
                if v:
                    vods.append(v)
        pagecount = max(1, int(math.ceil(float(total) / self._page_size))) if total else (
            pg + 1 if len(vods) >= self._page_size else pg
        )
        return {
            'list': vods,
            'page': pg,
            'pagecount': max(pagecount, pg),
            'limit': len(vods),
            'total': total or len(vods),
        }

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, _to_int(pg, 1))
        tid_s = str(tid or '2').strip()
        extend = extend or {}
        try:
            if tid_s.startswith('tag:'):
                want_id = _to_int(tid_s.split(':', 1)[1], 0)
                for tg in self._tags():
                    if _to_int(tg.get('id')) == want_id:
                        vods = self._collect_section_vods(tg) if pg == 1 else []
                        return {'list': vods, 'page': pg, 'pagecount': 1, 'limit': len(vods), 'total': len(vods)}
                return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}

            params = {
                'typeId1': tid_s,
                'page': str(pg),
                'pagesize': str(self._page_size),
            }
            for k in ('vodOrderBy', 'vodClass', 'vodArea', 'vodLang', 'vodYear',
                      'vodState', 'vodVersion', 'vodActor', 'vodDirector'):
                val = str(extend.get(k) or '').strip()
                if val:
                    params[k] = val
            return self._query_drama_page('/api/proto/v5/drama/category', params, pg)
        except Exception as e:
            print('小苹果APP 分类异常(%s/%s): %s' % (tid_s, pg, e))
            return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 0, 'total': 0}

    def detailContent(self, ids):
        try:
            vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
            res = self._post_proto('/api/proto/v5/drama/getDetail', {'id': vid})
            if not res.get(3):
                return {'list': []}
            dd = _parse_pb(res[3][0])
            pic = ''
            if dd.get(2):
                cov = _parse_pb(dd[2][0])
                pic = _clean_pic(_pb_str_val(cov, 1) or _pb_str_val(cov, 2))

            direct_groups = {}
            official_groups = {}
            for vb in dd.get(29, []):
                v = _parse_pb(vb)
                src = _pb_str_val(v, 9).strip()
                src_cn = (_pb_str_val(v, 10).strip() or src or '线路').replace('$$$', '')
                path_u = _pb_str_val(v, 4).strip()
                if not src or not path_u:
                    continue
                ep_no = _pb_int_val(v, 13)
                t_short = _pb_str_val(v, 2).strip()
                t_old = _pb_str_val(v, 3).strip()
                raw_title = t_old if (not t_short or (t_short.isdigit() and t_old)) else t_short
                title = (raw_title or ('第%d集' % ep_no if ep_no else '正片')).replace('$', '').replace('#', '')
                key = (src_cn, src)
                bucket = official_groups if _is_official_line(src, path_u) else direct_groups
                bucket.setdefault(key, []).append('%s$%s%s%s' % (title, src, SEP_PLAY_ID, path_u))

            froms, plays = [], []
            used_names = set()
            for group_dict in (direct_groups, official_groups):
                for (src_cn, src), eps in group_dict.items():
                    show_name = src_cn if src_cn not in used_names else '%s(%s)' % (src_cn, src)
                    used_names.add(show_name)
                    froms.append(show_name)
                    plays.append('#'.join(eps))

            if not froms:
                return {'list': []}

            year = _pb_int_val(dd, 18)
            stars = _pb_float_val(dd, 10)
            remark = _pb_str_val(dd, 26).strip()
            if not remark and _pb_int_val(dd, 27) == 1:
                remark = '已完结'
            content = (_pb_str_val(dd, 6) or _pb_str_val(dd, 7)).strip()
            vod = {
                'vod_id': str(_pb_int_val(dd, 4) or vid),
                'vod_name': _pb_str_val(dd, 9).strip(),
                'vod_pic': pic,
                'vod_year': str(year) if year else '',
                'vod_area': _pb_str_val(dd, 1).strip(),
                'vod_remarks': remark,
                'vod_score': '%.1f' % stars if stars > 0 else '',
                'vod_actor': _pb_str_val(dd, 25).strip()[:300],
                'vod_director': _pb_str_val(dd, 12).strip()[:200],
                'vod_tag': _pb_str_val(dd, 13).strip()[:200],
                'vod_content': content,
                'vod_play_from': '$$$'.join(froms),
                'vod_play_url': '$$$'.join(plays),
            }
            return {'list': [vod]}
        except Exception as e:
            print('小苹果APP 详情异常(%s): %s' % (ids, e))
            return {'list': []}

    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, _to_int(pg, 1))
        try:
            # 服务端按原始 query k=v& 切分搜索串，需规避 & 和 = 破坏参数结构
            kw = re.sub(r'[&=]+', ' ', str(key or '')).strip()
            if not kw:
                return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 0, 'total': 0}
            return self._query_drama_page('/api/proto/v5/drama/search', {
                'searchKeys': kw,
                'page': str(pg),
                'pagesize': str(self._page_size),
            }, pg)
        except Exception as e:
            print('小苹果APP 搜索异常(%s): %s' % (key, e))
            return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 0, 'total': 0}

    def _resolve_redirect(self, url, headers):
        try:
            r = self._sess.get(url, headers=headers, timeout=6, allow_redirects=False, stream=True, verify=False)
            loc = r.headers.get('Location') or ''
            status = r.status_code
            r.close()
            if status in (301, 302, 303, 307, 308) and loc:
                return urllib.parse.urljoin(url, loc)
        except Exception:
            pass
        return url

    def playerContent(self, flag, id, vipFlags):
        header = {'User-Agent': UA}
        sid = str(id or '').strip()
        if not sid:
            return {'parse': 0, 'url': '', 'header': header}
        if SEP_PLAY_ID in sid:
            src, path_u = sid.split(SEP_PLAY_ID, 1)
        elif sid.startswith('http'):
            return {'parse': 1 if _is_official_line(flag, sid) else 0, 'url': sid, 'header': header}
        else:
            src, path_u = str(flag or '').strip(), sid

        try:
            res = self._post_proto('/api/proto/v5/videoUsableUrl', {
                'vodPlayFrom': src,
                'playUrl': urllib.parse.quote(path_u, safe=''),
            })
            if not res.get(3):
                return {'parse': 0, 'url': '', 'header': header}
            pp = _parse_pb(res[3][0])
            url = _pb_str_val(pp, 1).strip()
            if not url and pp.get(10):
                url = _pb_str_val(pp, 10).strip()
            for raw_hdr in pp.get(6, []):
                hm = _parse_pb(raw_hdr)
                hk = _pb_str_val(hm, 1).strip()
                hv = _pb_str_val(hm, 2).strip()
                if hk:
                    header[hk] = hv

            direct = _pb_int_val(pp, 5)
            path_lower = url.split('?', 1)[0].lower()
            if url.startswith('http') and (direct == 1 or path_lower.endswith('.php')):
                url = self._resolve_redirect(url, header)

            if not url:
                return {'parse': 0, 'url': '', 'header': header}
            need_parse = 1 if _is_official_line(src, url) else 0
            return {'parse': need_parse, 'url': url, 'header': header}
        except Exception as e:
            print('小苹果APP 播放异常(%s): %s' % (sid[:60], e))
            return {'parse': 0, 'url': '', 'header': header}
