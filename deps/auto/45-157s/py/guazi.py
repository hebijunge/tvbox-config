# -*- coding: utf-8 -*-
"""
瓜子影视（瓜子 App 接口）TVBox / 影视仓 Python 源
纯标准库实现：AES-128-CBC + RSA(PKCS1v15) 解密，不依赖 Crypto/cryptography
多域名自动切换：api.8utdtcq.com / apinew.uozvr.com
"""
import sys
import json
import time
import base64
import hashlib
from urllib.parse import quote

sys.path.append('..')

try:
    from base.spider import Spider as _Spider
except Exception:
    class _Spider(object):
        pass

TOKEN = ('1be86e8e18a9fa18b2b8d5432699dad0.ac008ed650fd087bfbecf2fda9d82e9835253ef24843e6b18fcd128b10763497bcf9d53e959f5377cde038c20ccf9d17f604c9b8bb6e61041def86729b2fc7408bd241e23c213ac57f0226ee656e2bb0a583ae0e4f3bf6c6ab6c490c9a6f0d8cdfd366aacf5d83193671a8f77cd1af1ff2e9145de92ec43ec87cf4bdc563f6e919fe32861b0e93b118ec37d8035fbb3c.59dd05c5d9a8ae726528783128218f15fe6f2c0c8145eddab112b374fcfe3d79')
SECRET = '*&zvdvdvddbfikkkumtmdwqppp?|4Y!s!2br'
AES_KEY = b'mvXBSW7ekreItNsT'
AES_IV = b'2U3IrJL8szAKp0Fj'
# 三组会话盐（与 App 客户端一致）
KS_INDEX = ('qDpotE2bedimK3QGqlyV5ieXXC3EhaPLQ+IOJyHnHflCj5w/7ESK7FgywMvrgjxbx0GklEFLI4+JshgySe63'
            '3OIRstuktwdiCy3CT+fLSpuxBJDIlfXQDaeH3ig1wiB0JsZ601XHiFweGMu4tZfnSpHg3OnoL6nz/uurUif2OK4=')
KS_PLAY = ('Qmxi5ciWXbQzkr7o+SUNiUuQxQEf8/AVyUWY4T/BGhcXBIUz4nOyHBGf9A4KbM0iKF3yp9M7WAY0rrs5PzdTAOB45'
           'plcS2zZ0wUibcXuGJ29VVGRWKGwE9zu2vLwhfgjTaaDpXo4rby+7GxXTktzJmxvneOUdYeHi+PZsThlvPI=')
KS_DETAIL = ('ZH8gpdp9bxjuG2NK97sol3o7Uiz+9eVEaVMlE2Fk3j7EResM3YHnECZUH7BONNTjpy7RVNi/YimGuNYriC7Cmswv'
             '4PNYiFYzw9QhlqZKwNfCM6IUpFZ0T4rZx8G78zkv2tNVbfYC4qNQedGi07nWZ33dlSuVxROVfY5JxOWHMI0=')
RSA_N = 0x7ba84aad62e2d734268d34f5a336c4e1074578918dc6e6f195de86ac51b18a6c5f32c301e81a49869713a2e02acb0005a6988a7ad50105b5f062c614d7036beb8f175663e608c0b2e2b63cbdd9621676cc523d3ce8353a67efe85c1756537fdbd46d0337713dc142d14b070a653df08ff702235bec0a6de08f64794aa900f58d
RSA_D = 0x247fb80b1574ff305570b881087bd200d9b497b1deb726d387f8f6a74635b135eba3800bc006824d47aa7418d688b4a8f653700c7172abccd7f74fa03716bb73912a71657d1669555ebf1585f073719a359d778d757153eed436c9a87fa1db5d731faf44c48625dd6dff99396c377dc00bd87480db94c020fb088a299e4a71d

# ---------------- AES-128-CBC ----------------
SBOX = [
0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16]
INV = [0] * 256
for _i, _v in enumerate(SBOX):
    INV[_v] = _i
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36]


def _xt(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _expand(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [SBOX[x] for x in t]
            t[0] ^= RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[i * 4:i * 4 + 4], []) for i in range(11)]


def _en(x, rk):
    s = [x[i] ^ rk[0][i] for i in range(16)]
    for r in range(1, 11):
        s = [SBOX[b] for b in s]
        s = [s[0], s[5], s[10], s[15], s[4], s[9], s[14], s[3], s[8], s[13], s[2], s[7], s[12], s[1], s[6], s[11]]
        if r != 10:
            n = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                n += [_mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3],
                      a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3],
                      a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3),
                      _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)]
            s = n
        s = [s[i] ^ rk[r][i] for i in range(16)]
    return s


def _de(x, rk):
    s = [x[i] ^ rk[10][i] for i in range(16)]
    for r in range(9, -1, -1):
        s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11], s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
        s = [INV[b] for b in s]
        s = [s[i] ^ rk[r][i] for i in range(16)]
        if r != 0:
            n = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                n += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9),
                      _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                      _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11),
                      _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
            s = n
    return s


def aes_enc(data, key=AES_KEY, iv=AES_IV):
    rk = _expand(key)
    p = 16 - len(data) % 16
    data = data + bytes([p]) * p
    out = b''
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        prev = bytes(_en(list(blk), rk))
        out += prev
    return out


def aes_dec(data, key, iv):
    rk = _expand(key)
    out = b''
    prev = iv
    for i in range(0, len(data), 16):
        c = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(_de(list(c), rk), prev))
        prev = c
    if out:
        p = out[-1]
        if 0 < p <= 16:
            out = out[:-p]
    return out


def rsa_dec(b64):
    c = int.from_bytes(base64.b64decode(b64), 'big')
    m = pow(c, RSA_D, RSA_N)
    b = m.to_bytes((m.bit_length() + 7) // 8, 'big')
    i = b.find(b'\x00', 2)
    return b[i + 1:]


class GuaziAPI(object):
    headers = {
        'Cache-Control': 'no-cache',
        'Version': '2406025',
        'PackageName': 'com.uf076bf0c246.qe439f0d5e.m8aaf56b725a.ifeb647346f',
        'Ver': '1.9.2',
        'X-Customer-Client-Ip': '127.0.0.1',
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': 'okhttp/3.12.0',
    }

    def __init__(self, hosts):
        self.hosts = list(hosts)
        self.host = self.hosts[0]

    def _http(self, url, body):
        try:
            import requests
            r = requests.post(url, data=body.encode(), headers=self.headers, timeout=15)
            return r.text if getattr(r, 'status_code', 200) == 200 else ''
        except Exception:
            pass
        import urllib.request
        req = urllib.request.Request(url, data=body.encode(), headers=self.headers, method='POST')
        return urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')

    def call(self, path, obj, keys, upper=True):
        t = str(int(time.time()))
        rk = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
        rk2 = aes_enc(rk.encode('utf-8')).hex().upper()
        sig = ('token_id=,token=%s,phone_type=1,request_key=%s,app_id=1,time=%s,keys=%s%s'
               % (TOKEN, rk2, t, keys, SECRET))
        s2 = hashlib.md5(sig.encode('utf-8')).hexdigest()
        if upper:
            s2 = s2.upper()
        body = ('token=%s&token_id=&phone_type=1&time=%s&phone_model=xiaomi-22021211rc&keys=%s'
                '&request_key=%s&signature=%s&app_id=1&ad_version=1'
                % (TOKEN, t, quote(keys, safe=''), rk2, s2))
        last = None
        for h in self.hosts:
            try:
                txt = self._http(h + path, body)
                if not txt:
                    continue
                j = json.loads(txt)
                if str(j.get('code')) != '200':
                    last = j
                    continue
                d = j['data']
                kv = json.loads(rsa_dec(d['keys']).decode('utf-8'))
                plain = aes_dec(bytes.fromhex(d['response_key']), kv['key'].encode(), kv['iv'].encode())
                self.host = h
                return json.loads(plain.decode('utf-8'))
            except Exception as e:
                last = str(e)
                continue
        raise RuntimeError('guazi api failed: %s' % (str(last)[:200],))


class Spider(_Spider):
    hosts = ['https://api.8utdtcq.com', 'https://apinew.uozvr.com']

    classes = [
        {'type_id': '2', 'type_name': '电视剧'},
        {'type_id': '1', 'type_name': '电影'},
        {'type_id': '4', 'type_name': '动漫'},
        {'type_id': '3', 'type_name': '综艺'},
        {'type_id': '64', 'type_name': '短剧'},
    ]
    subs = {'1': '5', '2': '12', '4': '30', '3': '22', '64': ''}

    def __init__(self):
        self.api = GuaziAPI(self.hosts)
        self.extend = ''

    def getName(self):
        return '瓜子影视'

    def init(self, extend=''):
        self.extend = extend or ''
        try:
            if extend and str(extend).startswith('http'):
                hs = [str(extend).rstrip('/')] + [h for h in self.hosts if h != str(extend).rstrip('/')]
                self.api = GuaziAPI(hs)
        except Exception:
            pass

    def isVideoFormat(self, url):
        return bool(url) and any(x in url for x in ('.m3u8', '.mp4', '.flv'))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _videos(self, arr):
        out = []
        for v in arr or []:
            vid = v.get('vod_id') or v.get('id')
            if not vid:
                continue
            out.append({
                'vod_id': str(vid),
                'vod_name': v.get('vod_name') or v.get('name') or '',
                'vod_pic': v.get('vod_pic') or v.get('pic') or '',
                'vod_remarks': v.get('vod_remarks') or v.get('remarks') or '',
            })
        return out

    def homeContent(self, filter=False):
        return {'class': self.classes, 'filters': {}}

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter=False, extend=''):
        pg = int(pg or 1)
        rk = {'area': '0', 'sub': self.subs.get(str(tid), ''), 'year': '0',
              'pageSize': '30', 'sort': 'd_id', 'page': pg, 'tid': str(tid)}
        r = self.api.call('/App/IndexList/indexList', rk, KS_INDEX)
        total = int(r.get('total') or 0)
        return {'list': self._videos(r.get('list')), 'page': pg,
                'pagecount': max(1, (total + 29) // 30), 'limit': 30, 'total': total}

    def detailContent(self, ids):
        vod = str(ids[0])
        info = self.api.call('/App/IndexPlay/playInfo',
                             {'token_id': '393668', 'vod_id': vod, 'mobile_time': str(int(time.time())), 'token': TOKEN},
                             KS_PLAY, False).get('vodInfo') or {}
        lines = self.api.call('/App/Resource/Vurl/show', {'vurl_cloud_id': '2', 'vod_d_id': vod}, KS_PLAY, False).get('list') or []
        eps = []
        for it in lines:
            title = (it.get('title') or '').strip() or '线路'
            last = None
            for p in reversed(list((it.get('play') or {}).values())):
                if p.get('param'):
                    last = p['param']
                    break
            if not last:
                continue
            import re
            mv = re.search(r'vurl_id=(\d+)', last)
            mr = re.search(r'resolution=(\d+)', last)
            if not mv:
                continue
            eps.append('%s$%s|%s|%s' % (title, vod, mv.group(1), mr.group(1) if mr else '0'))
        video = {
            'vod_id': vod,
            'vod_name': info.get('vod_name') or '',
            'vod_pic': info.get('vod_pic') or '',
            'vod_content': info.get('vod_use_content') or info.get('vod_blurb') or '',
            'vod_actor': info.get('vod_actor') or '',
            'vod_director': info.get('vod_director') or '',
            'vod_area': info.get('vod_area') or '',
            'vod_year': str(info.get('vod_year') or ''),
            'vod_remarks': info.get('vod_remarks') or '',
            'vod_play_from': '瓜子线路',
            'vod_play_url': '#'.join(eps),
        }
        return {'list': [video]}

    def searchContent(self, key, quick=False, pg=1):
        r = self.api.call('/App/Index/findMoreVod', {'keywords': key, 'order_val': '1'}, KS_INDEX)
        return {'list': self._videos(r.get('list')), 'page': 1}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            vod, vurl, res = str(id).split('|')
        except Exception:
            return {'parse': 0, 'url': '', 'header': {}}
        r = self.api.call('/App/Resource/VurlDetail/showOne',
                          {'domain_type': '8', 'vod_id': vod, 'type': 'play', 'resolution': res, 'vurl_id': vurl},
                          KS_DETAIL, False)
        url = r.get('url') or ''
        return {'parse': 0, 'playUrl': '', 'url': url,
                'header': {'User-Agent': 'okhttp/3.12.0', 'Referer': self.api.host + '/'}}
