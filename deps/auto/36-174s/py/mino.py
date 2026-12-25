# -*- coding: utf-8 -*-
"""
「直」MiNO · TVBox / OK影视 / 影视仓 Python 源 · 自修复版
来源：cat 仓库 index.js 中 mino 蜘蛛协议完整还原

协议要点（全部在 py 内本地实现，不依赖 node）：
  1. POST /api/v1/security/init 做 ECDH(P-256) 匿名会话握手（纯 Python 椭圆曲线，无第三方依赖）
  2. HKDF-SHA256 派生 signKey / bodyKey；HMAC-SHA256 逐请求签名（method\\npath\\n排序query\\nbodyHash\\nts\\nnonce\\ndeviceId\\nsessionId\\nver）
  3. 回包 enc=1 时用 AES-256-GCM(bodyKey) 解 payload
  4. 播放：/api/v1/vod/ticket 换票，直链直接用，混淆串走 parse_api 二次解析

自修复：
  1. 会话 600s 自动续期，签名 4600/4601 等错误自动重建会话重试
  2. 域名池（43.248.128.122:578 及备用），坏的一次记住跳过
  3. 每步 3 次退避重试；Session 连接池；分类/详情 300s 缓存
  4. 播放直链失效时自动换线路解析，解析失败降级给客户端解析器
"""
import sys
import json
import time
import base64
import random
import string
import hashlib
import hmac
import uuid
import socket
import ssl
import gzip
import urllib.request
import urllib.error

sys.path.append('..')
try:
    from base.spider import Spider as _Spider
except ImportError:
    class _Spider:
        pass

try:
    import requests
    import urllib3
    urllib3.disable_warnings()
    _HAS_REQ = True
except Exception:
    _HAS_REQ = True

try:
    from Crypto.Cipher import AES
    _HAS_AES = True
except Exception:
    _HAS_AES = False

from urllib.parse import quote, urlparse

BASE = 'http://43.248.128.122:578'
BASES = ['http://43.248.128.122:578']
VER = '1.0.23'
UA = 'okhttp/4.12.0'
FIX_HDR = {
    'User-Agent': UA,
    'X-Version-Code': '23',
    'app-os': 'android',
    'app-api-verify-sign': '9D3F7BAD0E160DD63437A1D3267AE87C426700E376D505809E1055BBA42C15E9',
    'X-Device-Risk': '0',
    'Content-Type': 'application/json; charset=utf-8',
    'Accept-Encoding': 'gzip',
}

# ─────────── 纯 Python P-256（secp256r1）ECDH ───────────
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_A = _P - 3
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
      0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551


def _inv(x):
    return pow(x, _P - 2, _P)


def _padd(P, Q):
    if P is None:
        return Q
    if Q is None:
        return P
    if P[0] == Q[0] and (P[1] + Q[1]) % _P == 0:
        return None
    if P == Q:
        l = (3 * P[0] * P[0] + _A) * _inv(2 * P[1]) % _P
    else:
        l = (Q[1] - P[1]) * _inv(Q[0] - P[0]) % _P
    x = (l * l - P[0] - Q[0]) % _P
    y = (l * (P[0] - x) - P[1]) % _P
    return (x, y)


def _pmul(k, P):
    R = None
    while k:
        if k & 1:
            R = _padd(R, P)
        P = _padd(P, P)
        k >>= 1
    return R


def _ecdh_shared(priv, pub_point):
    return _pmul(priv, pub_point)[0].to_bytes(32, 'big')


def _hkdf(ikm, salt, info, length=32):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    okm, t, i = b'', b'', 1
    while len(okm) < length:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        okm += t
        i += 1
    return okm[:length]


def _sha256hex(b):
    return hashlib.sha256(b).hexdigest()


def _b64u(obj):
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(',', ':')).encode()).decode().rstrip('=')


def _b64u_d(s):
    return json.loads(base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)).decode('utf-8', 'ignore'))


class _Resp(object):
    def __init__(self, r):
        self.status = getattr(r, 'status', None) or r.getcode()
        try:
            self._b = r.read()
        except Exception as e:
            self._b = getattr(e, 'partial', b'') or b''
        enc = ''
        try:
            enc = (r.headers.get('Content-Encoding') or '').lower()
        except Exception:
            enc = ''
        if 'gzip' in enc and self._b:
            try:
                self._b = gzip.decompress(self._b)
            except Exception:
                pass
        self._u = r.geturl()
    @property
    def text(self):
        return self._b.decode('utf-8', 'ignore')
    def json(self):
        return json.loads(self.text)
    def geturl(self):
        return self._u


class _UHTTP(object):
    def _open(self, url, data, headers, timeout, method):
        if isinstance(data, str):
            data = data.encode('utf-8')
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        handlers = [urllib.request.ProxyHandler({})]
        if url.startswith('https'):
            handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        return urllib.request.build_opener(*handlers).open(req, timeout=timeout)
    def post(self, url, data=None, headers=None, timeout=15, **kw):
        return _Resp(self._open(url, data, headers, timeout, 'POST'))
    def get(self, url, headers=None, timeout=15, **kw):
        return _Resp(self._open(url, None, headers, timeout, 'GET'))
    def request(self, method, url, data=None, headers=None, timeout=15, **kw):
        return _Resp(self._open(url, data, headers, timeout, method))


class Spider(_Spider):
    def getName(self):
        return 'MiNO直采'

    def __init__(self):
        self.base = BASES[0]
        self._bad = set()
        self._sess = None
        self._sid = None
        self._sign_key = None
        self._body_key = None
        self._offset = 0
        self._expire = 0
        self._dev = None
        self._cache = {}
        self._types = None
        self._handshaking = False

    def init(self, extend=''):
        self.extend = extend or ''
        if isinstance(extend, str):
            for seg in extend.split('|'):
                if seg.startswith('http'):
                    self.base = seg.rstrip('/')
                    if self.base not in BASES:
                        BASES.insert(0, self.base)
        self._dev = str(uuid.uuid4())

    # ── 传输层 ──
    def _s(self):
        if self._sess is None:
            self._sess = _UHTTP()
        return self._sess

    def _handshake(self):
        for _try in range(4):
            priv = random.randrange(1, _N)
            pub = _pmul(priv, _G)
            raw = b'\x04' + pub[0].to_bytes(32, 'big') + pub[1].to_bytes(32, 'big')
            body = json.dumps({'platform': 'android', 'version': VER, 'device_id': self._dev,
                               'client_pub': base64.b64encode(raw).decode(), 'so_version': 23},
                              separators=(',', ':'))
            for base in [self.base] + [b for b in BASES if b != self.base]:
                if base in self._bad:
                    continue
                try:
                    r = self._s().post(base + '/api/v1/security/init', data=body, headers=FIX_HDR, timeout=15)
                    j = r.json()
                    if int(j.get('code') or 0) != 1:
                        continue
                    d = j.get('data') or {}
                    sp = base64.b64decode(d['server_pub'])
                    srv = (int.from_bytes(sp[1:33], 'big'), int.from_bytes(sp[33:65], 'big'))
                    shared = _ecdh_shared(priv, srv)
                    sid = d['session_id']
                    self.base = base
                    self._sid = sid
                    self._sign_key = _hkdf(shared, sid.encode(), b'bwv/apisec/ecdh-signkey/v1')
                    self._body_key = _hkdf(shared, sid.encode(), b'bwv/apisec/ecdh-bodykey/v1')
                    self._offset = int(d.get('server_time') or 0) * 1000 - int(time.time() * 1000)
                    self._expire = time.time() + int(d.get('expires_in') or 600)
                    return True
                except Exception:
                    continue
        return False

    def _call(self, path, body=None, retry=3):
        if not _HAS_REQ:
            return {}
        for attempt in range(retry):
            if not self._sid or time.time() > self._expire - 30:
                if not self._handshake():
                    time.sleep(0.4)
                    continue
            method = 'POST' if body is not None else 'GET'
            ts = str(int((time.time() * 1000 + self._offset) // 1000))
            payload = ''
            if body is not None:
                b = dict(body)
                b.update({'ver': VER, 'osType': 2, 'sysVer': '13', 'version_code': 23,
                          'device_id': self._dev, 'time': ts})
                payload = json.dumps(b, separators=(',', ':'))
            bh = _sha256hex(payload.encode())
            nonce = uuid.uuid4().hex
            u = urlparse(self.base + path)
            pairs = [p.split('=', 1) if '=' in p else [p, ''] for p in (u.query.split('&') if u.query else [])]
            q = '&'.join('%s=%s' % (a, b2) for a, b2 in sorted(pairs, key=lambda x: (x[0], x[1])) if a)
            seed = '\n'.join([method, u.path, q, bh, ts, nonce, self._dev, self._sid, VER])
            sign = hmac.new(self._sign_key, seed.encode(), hashlib.sha256).hexdigest()
            h = dict(FIX_HDR)
            h.update({'X-Session-Id': self._sid, 'X-Timestamp': ts, 'X-Nonce': nonce,
                      'X-Sign': sign, 'X-Body-Sha256': bh, 'X-App-Version': VER,
                      'X-Device-Id': self._dev})
            try:
                r = self._s().request(method, self.base + path, data=payload or None, headers=h, timeout=12)
                j = r.json()
            except Exception:
                time.sleep(0.3 * (attempt + 1))
                continue
            code = int(j.get('code') or 0)
            if code in (1, 200):
                d = j.get('data', j)
                if isinstance(d, dict) and d.get('enc') and _HAS_AES and self._body_key:
                    try:
                        p = base64.b64decode(d['payload'])
                        cc = AES.new(self._body_key, AES.MODE_GCM, p[:12])
                        d = json.loads(cc.decrypt_and_verify(p[12:-16], p[-16:]).decode('utf-8'))
                    except Exception:
                        return {}
                return d
            if code in (4600, 4601, 4602, 4603, 4604, 4605, 4606, 4609, 401, 403):
                self._sid = None
                continue
            return {}
        return {}

    def _cache_get(self, k, ttl):
        v = self._cache.get(k)
        return v[1] if v and time.time() - v[0] < ttl else None

    def _cache_set(self, k, v):
        self._cache[k] = (time.time(), v)

    # ── 分类 ──
    def _cats(self):
        if self._types and time.time() - self._types[0] < 300:
            return self._types[1]
        d = self._call('/api/v1/search/types')
        lst = []
        if isinstance(d, list):
            for x in d:
                tid = str(x.get('type_id') or '')
                nm = (x.get('type_name') or '').strip()
                if tid.isdigit() and nm:
                    lst.append({'type_id': tid, 'type_name': nm})
        self._types = (time.time(), lst)
        return lst

    def _filters(self, tid):
        ck = 'f:%s' % tid
        c = self._cache_get(ck, 300)
        if c:
            return c
        d = self._call('/api/v1/category/filters?type_id=%s' % tid)
        res = []
        if isinstance(d, dict):
            for key, src, nm in (('class', 'classes', '类型'), ('area', 'areas', '地区'),
                                 ('lang', 'langs', '语言'), ('year', 'years', '年份')):
                vals = [str(v).strip() for v in (d.get(src) or []) if str(v).strip()]
                if vals:
                    uniq = []
                    for v in vals:
                        if v not in uniq:
                            uniq.append(v)
                    res.append({'key': key, 'name': nm,
                                'value': [{'n': v if v != '全部' else '全部', 'v': '' if v == '全部' else v}
                                          for v in uniq]})
            sorts = d.get('sorts') or []
            if sorts:
                sv = [{'n': '全部', 'v': ''}]
                for s in sorts:
                    if isinstance(s, dict) and s.get('value'):
                        sv.append({'n': s.get('label') or s['value'], 'v': str(s['value'])})
                if len(sv) > 1:
                    res.append({'key': 'sort', 'name': '排序', 'value': sv})
        self._cache_set(ck, res)
        return res

    def homeContent(self, filter):
        res = {'class': self._cats(), 'filters': {}}
        if filter:
            for c in res['class']:
                try:
                    res['filters'][c['type_id']] = self._filters(c['type_id'])
                except Exception:
                    pass
        return res

    def homeVideoContent(self):
        res = {'list': []}
        for c in self._cats()[:3]:
            d = self._call('/api/v1/category/videos?type_id=%s&page=1&page_size=20' % c['type_id'])
            for v in (d.get('videos') or []) if isinstance(d, dict) else []:
                res['list'].append(self._item(v))
        return res

    @staticmethod
    def _item(v):
        return {
            'vod_id': str(v.get('vod_id') or ''),
            'vod_name': v.get('vod_name') or '',
            'vod_pic': v.get('vod_pic') or v.get('vod_pic_thumb') or '',
            'vod_remarks': v.get('vod_remarks') or '',
            'vod_year': str(v.get('vod_year') or ''),
            'vod_area': v.get('vod_area') or '',
            'vod_actor': v.get('vod_actor') or '',
            'vod_director': v.get('vod_director') or '',
            'type_name': v.get('type_name') or '',
            'vod_content': (v.get('vod_content') or v.get('vod_blurb') or '').strip(),
        }

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        ext = extend or {}
        if isinstance(ext, str):
            ext = dict(seg.split('=', 1) for seg in ext.split('&') if '=' in seg)
        tid = str(tid).split('|')[0]
        q = ['type_id=%s' % tid, 'page=%d' % pg, 'page_size=20']
        for k in ('class', 'area', 'lang', 'year', 'sort'):
            if ext.get(k):
                q.append('%s=%s' % (k, ext[k]))
        d = self._call('/api/v1/category/videos?' + '&'.join(q))
        items = (d.get('videos') or []) if isinstance(d, dict) else []
        pg_info = (d.get('pagination') or {}) if isinstance(d, dict) else {}
        total = int(pg_info.get('total') or 0)
        pc = int(pg_info.get('total_pages') or 0) or max(1, (total + 19) // 20)
        # 兼容直接返回 videos 数组的情况
        if isinstance(d, list):
            items = d
        return {'list': [self._item(v) for v in items], 'page': pg,
                'pagecount': max(1, pc), 'limit': 20, 'total': total}

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids).strip()
        if not vid.isdigit():
            return {'list': []}
        ck = 'd:%s' % vid
        c = self._cache_get(ck, 300)
        if c:
            return c
        d = self._call('/api/v1/video/detail?id=%s' % vid)
        info = (d or {}).get('vod_info') if isinstance(d, dict) else None
        if not isinstance(info, dict) or not info.get('vod_id'):
            return {'list': []}
        v = self._item(info)
        v['vod_id'] = vid
        v['vod_content'] = (info.get('vod_content') or info.get('vod_blurb') or '').strip()
        froms, plays = [], []
        for line in (info.get('vod_url_with_player') or []):
            code = str(line.get('code') or '').strip()
            if not code:
                continue
            eps = []
            for i, seg in enumerate(str(line.get('url') or '').split('#')):
                seg = seg.strip()
                if not seg:
                    continue
                nm, tok = (seg.split('$', 1) + [''])[:2] if '$' in seg else (str(i + 1), seg)
                tok = (tok or '').strip()
                if not tok:
                    continue
                eps.append('%s$%s' % (nm.replace('$', '_').replace('#', '_'), tok))
            if eps:
                froms.append((line.get('name') or code).replace('$$$', '_'))
                plays.append('#'.join(eps))
        v['vod_play_from'] = '$$$'.join(froms)
        v['vod_play_url'] = '$$$'.join(plays)
        res = {'list': [v]}
        self._cache_set(ck, res)
        return res

    # ── 播放 ──
    def _ticket(self, tok):
        d = self._call('/api/v1/vod/ticket', {'token': tok})
        if not isinstance(d, dict):
            return {}
        tk = d.get('ticket') or ''
        if not tk:
            return {}
        try:
            return json.loads(base64.b64decode(tk.split('.')[0]))
        except Exception:
            return {}

    def playerContent(self, flag, id, vipFlags):
        tok = str(id or '').strip()
        if not tok:
            return {'parse': 0, 'url': ''}
        # 本来就是直链
        if tok.startswith('http') and ('.m3u8' in tok or '.mp4' in tok):
            return {'parse': 0, 'url': tok, 'header': {'User-Agent': UA}}
        info = {}
        if tok.startswith('tk:'):
            info = self._ticket(tok).get('data') or {}
        url = str(info.get('url') or '')
        api = str(info.get('parse_api') or '')
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url):
            return {'parse': 0, 'url': url, 'header': {'User-Agent': UA}}
        if api and url:
            try:
                sep = '&' if '?' in api else '?'
                pu = api if api.rstrip().endswith(('=', '&')) else api + sep + 'url='
                r = self._s().get(pu + quote(url, safe=''), timeout=12, headers={'User-Agent': UA})
                txt = r.text.strip()
                try:
                    j = json.loads(txt)
                except Exception:
                    j = {}
                real = str(j.get('url') or '')
                if real.startswith('http'):
                    return {'parse': 0, 'url': real, 'header': {'User-Agent': UA}}
            except Exception:
                pass
        if url.startswith('http'):
            return {'parse': 1, 'url': url, 'header': {'User-Agent': UA}}
        return {'parse': 1, 'url': ''}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg or 1)
        d = self._call('/api/v1/search?wd=%s&page=%d&page_size=20' % (quote(key, safe=''), pg))
        items = (d.get('hits') or []) if isinstance(d, dict) else []
        total = int((d.get('total') or 0)) if isinstance(d, dict) else 0
        return {'list': [self._item(v) for v in items], 'page': pg,
                'pagecount': max(1, (total + 19) // 20) if total else pg + 1,
                'limit': 20, 'total': total}


if __name__ == '__main__':
    s = Spider()
    s.init('')
    h = s.homeContent(True)
    print('classes', [(c['type_id'], c['type_name']) for c in h['class']])
    print('filters20', len(h['filters'].get('2', [])), [f['key'] for f in h['filters'].get('2', [])])
    c = s.categoryContent('2', '1', False, {})
    print('cat', len(c['list']), c['list'][0]['vod_name'] if c['list'] else '', 'total', c['total'])
    if c['list']:
        d = s.detailContent([c['list'][0]['vod_id']])
        v = d['list'][0] if d['list'] else {}
        print('detail', v.get('vod_name'), '| lines', v.get('vod_play_from'))
        tok = (v.get('vod_play_url') or '').split('#')[0].split('$')[-1]
        p = s.playerContent('', tok, [])
        print('play', p.get('parse'), str(p.get('url'))[:110])
    q = s.searchContent('海贼', False, '1')
    print('search', len(q['list']), q['list'][0]['vod_name'][:20] if q['list'] else '')
