# -*- coding: utf-8 -*-
# 河豚4K TVBox T4 Spider
# 站点: 河豚 (com.djlxxl.xcydzkj) 加密 API 源
# 协议: RSA(PKCS1_v1_5) 握手签名 + AES-ECB/AES-CBC 参数加密 + protobuf
# 说明: 本文件内含纯 Python 实现的 AES(128/192/256) 与 RSA，
#       不依赖 pycryptodome，可在 Jython 2.7 壳中直接运行。
import base64
import json
import random
import re
import sys
import time
import uuid

try:
    import requests
except Exception:
    requests = None

try:
    from urllib.request import Request as _Request, urlopen as _urlopen
except ImportError:
    from urllib2 import Request as _Request, urlopen as _urlopen

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    try:
        from base import Spider as BaseSpider
    except ImportError:
        try:
            import base.spider as _bsmod
            BaseSpider = _bsmod.Spider
        except Exception:
            class BaseSpider(object):
                pass

_PY3 = sys.version_info[0] >= 3
TIMEOUT = 12
UA = "okhttp/3.12.1"

# ---------------- py2/py3 兼容小工具 ----------------
def _b2i(c):
    return c if isinstance(c, int) else ord(c)

def _blist(data):
    if isinstance(data, str) and not _PY3:
        return [ord(c) for c in data]
    out = []
    for i in range(len(data)):
        c = data[i]
        out.append(c if isinstance(c, int) else ord(c))
    return out

def _mkbytes(lst):
    if _PY3:
        return bytes(bytearray(lst))
    return "".join(chr(c & 0xff) for c in lst)

def _tobytes(s):
    if isinstance(s, bytes):
        return s
    try:
        return s.encode("utf-8")
    except Exception:
        return b""

def _hexstr(data):
    try:
        return data.hex()
    except AttributeError:
        return _tobytes(data).encode("hex")

def _s(v):
    if v is None:
        return ""
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8", "ignore")
        except Exception:
            return ""
    try:
        return str(v)
    except Exception:
        return ""

# ---------------- 纯 Python AES ----------------
_SBOX = (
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
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
)
_INV_SBOX = (
    0x52,0x09,0x6a,0xd5,0x30,0x36,0xa5,0x38,0xbf,0x40,0xa3,0x9e,0x81,0xf3,0xd7,0xfb,
    0x7c,0xe3,0x39,0x82,0x9b,0x2f,0xff,0x87,0x34,0x8e,0x43,0x44,0xc4,0xde,0xe9,0xcb,
    0x54,0x7b,0x94,0x32,0xa6,0xc2,0x23,0x3d,0xee,0x4c,0x95,0x0b,0x42,0xfa,0xc3,0x4e,
    0x08,0x2e,0xa1,0x66,0x28,0xd9,0x24,0xb2,0x76,0x5b,0xa2,0x49,0x6d,0x8b,0xd1,0x25,
    0x72,0xf8,0xf6,0x64,0x86,0x68,0x98,0x16,0xd4,0xa4,0x5c,0xcc,0x5d,0x65,0xb6,0x92,
    0x6c,0x70,0x48,0x50,0xfd,0xed,0xb9,0xda,0x5e,0x15,0x46,0x57,0xa7,0x8d,0x9d,0x84,
    0x90,0xd8,0xab,0x00,0x8c,0xbc,0xd3,0x0a,0xf7,0xe4,0x58,0x05,0xb8,0xb3,0x45,0x06,
    0xd0,0x2c,0x1e,0x8f,0xca,0x3f,0x0f,0x02,0xc1,0xaf,0xbd,0x03,0x01,0x13,0x8a,0x6b,
    0x3a,0x91,0x11,0x41,0x4f,0x67,0xdc,0xea,0x97,0xf2,0xcf,0xce,0xf0,0xb4,0xe6,0x73,
    0x96,0xac,0x74,0x22,0xe7,0xad,0x35,0x85,0xe2,0xf9,0x37,0xe8,0x1c,0x75,0xdf,0x6e,
    0x47,0xf1,0x1a,0x71,0x1d,0x29,0xc5,0x89,0x6f,0xb7,0x62,0x0e,0xaa,0x18,0xbe,0x1b,
    0xfc,0x56,0x3e,0x4b,0xc6,0xd2,0x79,0x20,0x9a,0xdb,0xc0,0xfe,0x78,0xcd,0x5a,0xf4,
    0x1f,0xdd,0xa8,0x33,0x88,0x07,0xc7,0x31,0xb1,0x12,0x10,0x59,0x27,0x80,0xec,0x5f,
    0x60,0x51,0x7f,0xa9,0x19,0xb5,0x4a,0x0d,0x2d,0xe5,0x7a,0x9f,0x93,0xc9,0x9c,0xef,
    0xa0,0xe0,0x3b,0x4d,0xae,0x2a,0xf5,0xb0,0xc8,0xeb,0xbb,0x3c,0x83,0x53,0x99,0x61,
    0x17,0x2b,0x04,0x7e,0xba,0x77,0xd6,0x26,0xe1,0x69,0x14,0x63,0x55,0x21,0x0c,0x7d,
)
_RCON = (0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36,0x6c,0xd8,0xab,0x4d,0x9a)

def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if (a & 0x80) else ((a << 1) & 0xff)

def _gmul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        a = _xtime(a)
        b >>= 1
    return p

_aes_rk_cache = {}

def _aes_expand(key):
    kb = _blist(key)
    nk = len(kb) // 4
    nr = nk + 6
    ck = _mkbytes(kb)
    hit = _aes_rk_cache.get(ck)
    if hit:
        return hit
    nb = 4 * (nr + 1)
    w = [0] * nb
    for i in range(nk):
        w[i] = (kb[4*i] << 24) | (kb[4*i+1] << 16) | (kb[4*i+2] << 8) | kb[4*i+3]
    for i in range(nk, nb):
        t = w[i-1]
        if i % nk == 0:
            t = (_SBOX[(t >> 16) & 0xff] << 24) | (_SBOX[(t >> 8) & 0xff] << 16) | \
                (_SBOX[t & 0xff] << 8) | _SBOX[(t >> 24) & 0xff]
            t ^= _RCON[i // nk - 1] << 24
        elif nk > 6 and i % nk == 4:
            t = (_SBOX[(t >> 24) & 0xff] << 24) | (_SBOX[(t >> 16) & 0xff] << 16) | \
                (_SBOX[(t >> 8) & 0xff] << 8) | _SBOX[t & 0xff]
        w[i] = w[i-nk] ^ t
    rks = []
    for r in range(nr + 1):
        rk = []
        for i in range(4):
            wv = w[r*4+i]
            rk += [(wv >> 24) & 0xff, (wv >> 16) & 0xff, (wv >> 8) & 0xff, wv & 0xff]
        rks.append(rk)
    res = (rks, nr)
    if len(_aes_rk_cache) < 32:
        _aes_rk_cache[ck] = res
    return res

def _aes_enc_block(s, rks, nr):
    s = [s[i] ^ rks[0][i] for i in range(16)]
    for r in range(1, nr):
        s = [_SBOX[x] for x in s]
        s = [s[0],s[5],s[10],s[15], s[4],s[9],s[14],s[3],
             s[8],s[13],s[2],s[7], s[12],s[1],s[6],s[11]]
        t = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[4*c], s[4*c+1], s[4*c+2], s[4*c+3]
            t[4*c]   = _xtime(a0) ^ (_xtime(a1) ^ a1) ^ a2 ^ a3
            t[4*c+1] = a0 ^ _xtime(a1) ^ (_xtime(a2) ^ a2) ^ a3
            t[4*c+2] = a0 ^ a1 ^ _xtime(a2) ^ (_xtime(a3) ^ a3)
            t[4*c+3] = (_xtime(a0) ^ a0) ^ a1 ^ a2 ^ _xtime(a3)
        rk = rks[r]
        s = [t[i] ^ rk[i] for i in range(16)]
    s = [_SBOX[x] for x in s]
    s = [s[0],s[5],s[10],s[15], s[4],s[9],s[14],s[3],
         s[8],s[13],s[2],s[7], s[12],s[1],s[6],s[11]]
    rk = rks[nr]
    return [s[i] ^ rk[i] for i in range(16)]

def _aes_dec_block(s, rks, nr):
    rk = rks[nr]
    s = [s[i] ^ rk[i] for i in range(16)]
    for r in range(nr-1, 0, -1):
        s = [s[0],s[13],s[10],s[7], s[4],s[1],s[14],s[11],
             s[8],s[5],s[2],s[15], s[12],s[9],s[6],s[3]]
        s = [_INV_SBOX[x] for x in s]
        rk = rks[r]
        s = [s[i] ^ rk[i] for i in range(16)]
        t = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[4*c], s[4*c+1], s[4*c+2], s[4*c+3]
            t[4*c]   = _gmul(a0,0x0e)^_gmul(a1,0x0b)^_gmul(a2,0x0d)^_gmul(a3,0x09)
            t[4*c+1] = _gmul(a0,0x09)^_gmul(a1,0x0e)^_gmul(a2,0x0b)^_gmul(a3,0x0d)
            t[4*c+2] = _gmul(a0,0x0d)^_gmul(a1,0x09)^_gmul(a2,0x0e)^_gmul(a3,0x0b)
            t[4*c+3] = _gmul(a0,0x0b)^_gmul(a1,0x0d)^_gmul(a2,0x09)^_gmul(a3,0x0e)
        s = t
    s = [s[0],s[13],s[10],s[7], s[4],s[1],s[14],s[11],
         s[8],s[5],s[2],s[15], s[12],s[9],s[6],s[3]]
    s = [_INV_SBOX[x] for x in s]
    rk = rks[0]
    return [s[i] ^ rk[i] for i in range(16)]

def _pkcs7_pad(lst):
    n = 16 - (len(lst) % 16)
    return lst + [n] * n

def _pkcs7_unpad(lst):
    if not lst:
        return lst
    n = lst[-1]
    if 1 <= n <= 16 and lst[-n:] == [n] * n:
        return lst[:-n]
    return lst

def _aes_ecb_encrypt(data, key):
    rks, nr = _aes_expand(key)
    d = _pkcs7_pad(_blist(data))
    out = []
    for i in range(0, len(d), 16):
        out += _aes_enc_block(d[i:i+16], rks, nr)
    return _mkbytes(out)

def _aes_ecb_decrypt(data, key):
    rks, nr = _aes_expand(key)
    d = _blist(data)
    out = []
    for i in range(0, len(d), 16):
        out += _aes_dec_block(d[i:i+16], rks, nr)
    return _mkbytes(_pkcs7_unpad(out))

def _aes_cbc_encrypt(data, key, iv):
    rks, nr = _aes_expand(key)
    d = _pkcs7_pad(_blist(data))
    pv = _blist(iv)
    out = []
    for i in range(0, len(d), 16):
        blk = [d[i+j] ^ pv[j] for j in range(16)]
        enc = _aes_enc_block(blk, rks, nr)
        out += enc
        pv = enc
    return _mkbytes(out)

# ---------------- 纯 Python RSA (PKCS#1 v1.5 加密) ----------------
def _bytes_to_int(data):
    v = 0
    for c in _blist(data):
        v = (v << 8) | c
    return v

def _int_to_bytes(v, ln):
    out = [0] * ln
    for i in range(ln - 1, -1, -1):
        out[i] = v & 0xff
        v >>= 8
    return _mkbytes(out)

def _der_tlv(data, pos):
    d = _blist(data)
    tag = d[pos]
    pos += 1
    ln = d[pos]
    pos += 1
    if ln & 0x80:
        n = ln & 0x7f
        ln = 0
        for _ in range(n):
            ln = (ln << 8) | d[pos]
            pos += 1
    return tag, _mkbytes(d[pos:pos+ln]), pos + ln

_rsa_key_cache = {}

def _rsa_pubkey_from_b64(b64):
    hit = _rsa_key_cache.get(b64)
    if hit:
        return hit
    der = base64.b64decode(b64)
    _, spki, _ = _der_tlv(der, 0)
    _, _, p = _der_tlv(spki, 0)
    _, bs, _ = _der_tlv(spki, p)
    _, rsaseq, _ = _der_tlv(bs, 1)
    _, nb, p2 = _der_tlv(rsaseq, 0)
    _, eb, _ = _der_tlv(rsaseq, p2)
    res = (_bytes_to_int(nb), _bytes_to_int(eb))
    _rsa_key_cache[b64] = res
    return res

def _rsa_encrypt_pkcs1_v15(msg, n, e):
    m = _blist(msg)
    k = (n.bit_length() + 7) // 8
    if len(m) > k - 11:
        raise ValueError("message too long for RSA")
    ps = []
    while len(ps) < k - len(m) - 3:
        ps.append(random.randint(1, 255))
    em = [0x00, 0x02] + ps + [0x00] + m
    c = pow(_bytes_to_int(_mkbytes(em)), e, n)
    return base64.b64encode(_int_to_bytes(c, k)).decode("ascii")

# ---------------- requests 缺失时的 urllib 会话 ----------------
class _Resp(object):
    def __init__(self, status, content):
        self.status_code = status
        self.content = content
    @property
    def text(self):
        try:
            return self.content.decode("utf-8", "ignore")
        except Exception:
            return ""
    def json(self):
        return json.loads(self.text)
    def raise_for_status(self):
        if not (200 <= self.status_code < 300):
            raise IOError("http status %s" % self.status_code)

class _Session(object):
    def _do(self, url, data=None, headers=None, timeout=TIMEOUT):
        body = None
        if data is not None:
            body = data if isinstance(data, bytes) else _tobytes(data)
        req = _Request(url, data=body, headers=dict(headers or {}))
        try:
            resp = _urlopen(req, timeout=timeout)
        except Exception as e:
            code = getattr(e, "code", None)
            raise IOError("http error: %s" % (code or e))
        try:
            try:
                status = resp.getcode()
            except Exception:
                status = 200
            content = resp.read()
        finally:
            try:
                resp.close()
            except Exception:
                pass
        return _Resp(status, content)
    def get(self, url, timeout=TIMEOUT, **kw):
        return self._do(url, headers=kw.get("headers"), timeout=timeout)
    def post(self, url, data=None, headers=None, timeout=TIMEOUT, **kw):
        return self._do(url, data=data, headers=headers, timeout=timeout)
    def close(self):
        pass

# ================= Spider =================
class Spider(BaseSpider):
    CONFIG = {
        "appName": "河豚",
        "publicKey": "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50pWFoBkgUqMpKOiW+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtYhTPPC9Hz16qY7rpD6m0d2vr09/UpWQ5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZSY/R8stwJoiitki3gwIDAQAB",
        "mSafeCode": "V04XQZNYRWN6T0JODZFIAG5CTZB3PT0=",
        "dataIv": "OC1A06E197EF10CF3F6058CA7A803B5E",
        "pkg": "com.djlxxl.xcydzkj",
        "host": "https://az1-1456692500.cos.ap-guangzhou.myqcloud.com/az1.txt",
        "vName": "7.0.0.2",
        "from": "蓝光4k,蓝光"
    }

    def getName(self):
        try:
            return self.cfg.get("appName", "河豚")
        except Exception:
            return "河豚"

    def init(self, extend=""):
        self.cfg = dict(self.CONFIG)
        if isinstance(extend, str) and "$" in extend:
            path, key = extend.split("$", 1)
            ext = self._load_config(path.strip(), key.strip())
            if isinstance(ext, dict):
                self.cfg.update(ext)
            elif ext:
                self.cfg["host"] = str(ext).strip()
        elif isinstance(extend, dict):
            self.cfg.update(extend)
        elif isinstance(extend, str) and extend.strip():
            try:
                if extend.startswith("{"):
                    self.cfg.update(json.loads(extend))
                else:
                    self.cfg["host"] = extend.strip()
            except Exception:
                self.cfg["host"] = extend.strip()

        self.host = str(self.cfg.get("host", "")).rstrip("/")
        self.public_key = str(self.cfg.get("publicKey", ""))
        self.data_key = str(self.cfg.get("mSafeCode", ""))
        self.data_iv = str(self.cfg.get("dataIv", ""))
        self.common_key = "ed5fdsgucxumegqa"
        self.version = str(self.cfg.get("vName", "3.0.2.1"))
        self.session = requests.Session() if requests else _Session()
        self.dynamic_key = ""

        from_config = self.cfg.get("from", "")
        self.line_order, self.line_block = [], []
        if from_config and "@" in from_config:
            parts = from_config.split("@")
            if parts[0].strip():
                self.line_order = [k.strip() for k in re.split(r",|@@", parts[0]) if k.strip()]
            if len(parts) > 1 and parts[1].strip():
                self.line_block = [k.strip() for k in re.split(r",|@@", parts[1]) if k.strip()]
        elif from_config:
            self.line_order = [k.strip() for k in re.split(r",|@@", from_config) if k.strip()]

        if self.host and self.host.endswith((".txt", ".json")):
            try:
                domain = self.session.get(self.host, timeout=TIMEOUT).json().get("domain", "").strip().rstrip("/")
                if domain:
                    self.host = domain
            except Exception:
                pass

        if self.host:
            try:
                self._load_dynamic_key()
            except Exception:
                pass

    def _load_config(self, config_path, config_key=None):
        try:
            r = self.session.get(config_path, timeout=TIMEOUT)
            content = r.text
            try:
                config = json.loads(content)
            except Exception:
                content = re.sub(r"(export\s+default\s+|module\.exports\s*=)|//.*?$|/\*.*?\*/",
                                 "", content, flags=re.MULTILINE | re.DOTALL)
                config = json.loads(re.search(r"(\{[\s\S]*\})", content).group(1))
            return config.get(config_key) if config_key else config
        except Exception:
            return None

    def isVideoFormat(self, url):
        return bool(re.search(r"(?i)\.(?:mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv)(?:\?.*)?$", _s(url)))

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        return [404, "text/plain", ""]

    # ---------- 纯 Python 密码学封装（替代 pycryptodome） ----------
    @classmethod
    def _aes_encrypt_ecb(cls, text, key):
        data = _aes_ecb_encrypt(_tobytes(text), _tobytes(key))
        return base64.b64encode(data).decode("ascii")

    @classmethod
    def _aes_decrypt_ecb(cls, text, key):
        raw = base64.b64decode(_tobytes(text))
        return _s(_aes_ecb_decrypt(raw, _tobytes(key)))

    @classmethod
    def _aes_encrypt_cbc_hex(cls, text, key):
        key_b = _tobytes(key)
        data = _aes_cbc_encrypt(_tobytes(text), key_b, key_b)
        return _hexstr(data)

    @classmethod
    def _rsa_encrypt(cls, text, public_key_b64):
        n, e = _rsa_pubkey_from_b64(public_key_b64)
        return _rsa_encrypt_pkcs1_v15(_tobytes(text), n, e)

    # ---------- protobuf 裸编解码（py2/py3 兼容） ----------
    @staticmethod
    def _varint(value):
        value = int(value)
        out = []
        while value > 0x7f:
            out.append((value & 0x7f) | 0x80)
            value >>= 7
        out.append(value)
        return _mkbytes(out)

    @classmethod
    def _pb_int(cls, field, value):
        return cls._varint(field << 3) + cls._varint(value)

    @classmethod
    def _pb_bytes(cls, field, value):
        if isinstance(value, str):
            value = value.encode("utf-8")
        return cls._varint((field << 3) | 2) + cls._varint(len(value)) + _tobytes(value)

    @staticmethod
    def _read_varint(data, pos):
        value = 0
        shift = 0
        ln = len(data)
        while pos < ln:
            b = _b2i(data[pos])
            pos += 1
            value |= (b & 0x7f) << shift
            if not b & 0x80:
                return value, pos
            shift += 7
        raise ValueError("bad protobuf varint")

    @classmethod
    def _pb_parse(cls, data):
        data = _tobytes(data)
        fields = {}
        pos = 0
        ln = len(data)
        while pos < ln:
            key, pos = cls._read_varint(data, pos)
            field, wire = key >> 3, key & 7
            if wire == 0:
                value, pos = cls._read_varint(data, pos)
            elif wire == 1:
                value = data[pos:pos+8]
                pos += 8
            elif wire == 2:
                size, pos = cls._read_varint(data, pos)
                value = data[pos:pos+size]
                pos += size
            elif wire == 5:
                value = data[pos:pos+4]
                pos += 4
            else:
                raise ValueError("unsupported protobuf wire type: %s" % wire)
            fields.setdefault(field, []).append(value)
        return fields

    @staticmethod
    def _first(fields, number, default=b""):
        values = fields.get(number)
        return values[0] if values else default

    @staticmethod
    def _text(value):
        return _s(value)

    @staticmethod
    def _random(length):
        chars = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        return "".join(random.choice(chars) for _ in range(max(0, length - 1))) + "="

    # ---------- 请求封装 ----------
    def _device(self):
        uid = uuid.uuid4().hex.upper()
        return {
            "country": "CN", "vName": self.version, "cpuId": "MT6893Z%2FCZA", "young": 0,
            "facturer": "Xiaomi", "pkg": self.cfg.get("pkg", ""), "uuid": uid,
            "resolution": "1080x2272", "mac": "02%3A00%3A00%3A00%3A00%3A00", "abid": "397",
            "model": "M2012K11AC", "plat": "android", "udid": uid, "dpi": "440", "net": "1",
            "lang": "zh", "brand": "Xiaomi", "density": "2.75", "appName": self.cfg.get("appName", "河豚"),
            "cpu": "arm64-v8a", "chid": "10000", "carrier": "%E8%81%94%E9%80%9A",
            "_vOsCode": 30, "vOs": "11", "v": 1, "tenantId": "",
            "vApp": self.version.replace(".", ""), "device": 0, "androidID": uid.lower()[:16]
        }

    def _public_headers(self, protobuf=True):
        key = self.dynamic_key or self.public_key
        device = self._device()
        timestamp = int(time.time() * 1000)
        random_str = self._random(16)
        vapp = device.get("vApp") or "3019"
        device["sig"] = self._rsa_encrypt(str(timestamp) + random_str + vapp, key)
        device["random_str"] = random_str
        device["timestamp"] = timestamp
        sig23 = self._aes_encrypt_ecb(str(timestamp) + random_str, self.data_iv)
        device["sig2"] = sig23[:8]
        device["sig3"] = sig23[8:]
        params = self._aes_encrypt_cbc_hex(
            json.dumps(device, ensure_ascii=False, separators=(",", ":")), self.common_key)
        ctype = "application/x-protobuf" if protobuf else "application/json; charset=utf-8"
        accept = "application/x-protobuf" if protobuf else "application/json"
        return {
            "User-Agent": UA, "Accept": accept, "Content-Type": ctype,
            "publicParams": json.dumps({"paramsData": params}, ensure_ascii=False, separators=(",", ":"))
        }

    def _secure_body(self, params):
        timestamp = int(time.time() * 1000)
        random8 = self._random(8)
        fake20 = self._random(20)
        query = "&".join("%s=%s" % (k, v) for k, v in params.items()
                         if v is not None and str(v) != "")
        encrypted = random8 + self._aes_encrypt_ecb(query + str(timestamp), self.data_key)
        return b"".join([
            self._pb_bytes(1, encrypted[:20]), self._pb_bytes(2, encrypted[20:]),
            self._pb_bytes(3, fake20), self._pb_int(4, timestamp), self._pb_bytes(5, random8)
        ])

    def _post(self, path, body):
        if not self.session or not self.host:
            raise RuntimeError("接口域名获取失败")
        r = self.session.post(self.host + path, data=body,
                              headers=self._public_headers(True), timeout=TIMEOUT)
        r.raise_for_status()
        return r.content

    def _get_json(self, path):
        if not self.session or not self.host:
            raise RuntimeError("接口域名获取失败")
        r = self.session.get(self.host + path, headers=self._public_headers(False), timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()

    def _api_data(self, raw):
        return self._first(self._pb_parse(raw), 3, b"")

    def _load_dynamic_key(self):
        timestamp = int(time.time() * 1000)
        random_str = self._random(16)
        sign = self._rsa_encrypt(str(timestamp) + random_str, self.public_key)
        body = b"".join([
            self._pb_int(1, timestamp), self._pb_bytes(2, sign), self._pb_bytes(3, self._random(16)),
            self._pb_bytes(4, random_str), self._pb_bytes(5, self._random(16))
        ])
        data = self._api_data(self._post("/api/v5/find/app/zone", body))
        f = self._pb_parse(data)
        self.dynamic_key = "".join(self._text(self._first(f, n)) for n in (2, 3, 4, 5))

    # ---------- 解析 ----------
    def _parse_cover(self, raw):
        f = self._pb_parse(raw)
        return {"path": self._text(self._first(f, 1)), "thumb": self._text(self._first(f, 2))}

    def _parse_drama(self, raw):
        f = self._pb_parse(raw)
        cover_raw = self._first(f, 2, b"")
        cover = self._parse_cover(cover_raw) if cover_raw else {}
        return {
            "vod_id": str(self._first(f, 3, 0)),
            "vod_name": self._text(self._first(f, 5)).strip(),
            "vod_pic": cover.get("thumb") or cover.get("path", ""),
            "vod_remarks": self._text(self._first(f, 13)),
            "vod_year": str(self._first(f, 14, "")),
            "vod_area": self._text(self._first(f, 1))
        }

    def _parse_drama_page(self, raw):
        page = self._pb_parse(self._api_data(raw))
        return [self._parse_drama(v) for v in page.get(1, [])]

    def _parse_video(self, raw):
        f = self._pb_parse(raw)
        return {
            "title": self._text(self._first(f, 2)), "path": self._text(self._first(f, 4)),
            "source": self._text(self._first(f, 9)), "source_cn": self._text(self._first(f, 10))
        }

    def _is_match_line(self, line_name, keyword):
        name = line_name.strip().lower()
        key = keyword.strip()
        try:
            if key.startswith("/") and key.endswith("/"):
                return bool(re.search(key[1:-1], name, re.IGNORECASE))
        except Exception:
            pass
        return key.lower() in name

    def _sort_and_filter_lines(self, lines):
        if not lines:
            return lines
        if self.line_block:
            lines = [l for l in lines
                     if not any(self._is_match_line(l["name"], kw) for kw in self.line_block)]
        if self.line_order:
            sorted_lines, remaining = [], lines[:]
            for keyword in self.line_order:
                matched, unmatched = [], []
                for line in remaining:
                    (matched if self._is_match_line(line["name"], keyword) else unmatched).append(line)
                sorted_lines.extend(matched)
                remaining = unmatched
            lines = sorted_lines + remaining
        return lines

    def _home_videos(self):
        try:
            obj = self._get_json("/api/ex/v3/security/tag/list")
            data = obj.get("data", "")
            if data and isinstance(data, str):
                stripped = data.strip()
                if stripped and stripped[0] not in ("[", "{"):
                    data = self._aes_decrypt_ecb(data, self.data_key)
                    data = self._aes_decrypt_ecb(data, self.data_iv)
            arr = json.loads(data) if isinstance(data, str) else data
            videos = []
            for block in arr or []:
                for section in block.get("sections") or []:
                    for vod in section.get("vodList") or []:
                        pic = (vod.get("coverImage") or {}).get("path", "")
                        videos.append({
                            "vod_id": str(vod.get("id", "")),
                            "vod_name": _s(vod.get("name", "")).strip(),
                            "vod_pic": pic,
                            "vod_remarks": _s(vod.get("remark", ""))
                        })
                        if len(videos) >= 24:
                            return videos
            return videos
        except Exception:
            return []

    # ---------- T4 六接口 ----------
    def homeContent(self, filter=False):
        try:
            obj = self._get_json("/api/v3/drama/getCategory?orderBy=type_id")
            classes = []
            for item in obj.get("data") or []:
                if str(item.get("name", "")) == "公告":
                    continue
                tid, name = str(item.get("id", "")), str(item.get("name", ""))
                if not tid:
                    continue
                classes.append({"type_id": tid, "type_name": name})
        except Exception:
            classes = []
        vods = []
        try:
            vods = self._home_videos()
        except Exception:
            pass
        return {"class": classes, "list": vods, "filters": {}}

    def homeVideoContent(self):
        try:
            return {"list": self._home_videos()}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        params = {
            "pagesize": "21",
            "typeId1": str(tid),
            "page": str(pg),
            "vodOrderBy": (extend or {}).get("排序", "最新"),
            "vodArea": (extend or {}).get("地区", ""),
            "vodLang": (extend or {}).get("语言", ""),
            "vodClass": (extend or {}).get("类型", ""),
            "vodYear": (extend or {}).get("年份", "")
        }
        try:
            raw = self._post("/api/proto/v5/drama/category", self._secure_body(params))
            f = self._pb_parse(self._api_data(raw))
            dramas = []
            for item in f.get(1, []):
                if not isinstance(item, bytes):
                    continue
                df = self._pb_parse(item)
                pic = ""
                cover_raw = self._first(df, 2, b"")
                if cover_raw:
                    cf = self._pb_parse(cover_raw)
                    for vals in cf.values():
                        for v in vals:
                            t = re.sub(r"^[^h]*", "", self._text(v))
                            if t.startswith("http"):
                                pic = t
                                break
                        if pic:
                            break
                dramas.append({
                    "vod_id": str(self._first(df, 3, 0)),
                    "vod_name": self._text(self._first(df, 5)).strip(),
                    "vod_pic": pic,
                    "vod_remarks": self._text(self._first(df, 13))
                })
            return {"list": dramas, "page": pg, "pagecount": 9999, "limit": 21, "total": 9999}
        except Exception:
            return {"list": [], "page": pg, "pagecount": 0, "limit": 21, "total": 0}

    def detailContent(self, ids):
        try:
            raw = self._post("/api/proto/v5/drama/getDetail",
                             self._secure_body({"id": str(ids[0])}))
            f = self._pb_parse(self._api_data(raw))
            cover_raw = self._first(f, 2, b"")
            cover = self._parse_cover(cover_raw) if cover_raw else {}
            sources = {}
            for item in f.get(29, []):
                video = self._parse_video(item)
                quality = video.get("source_cn", "") or video.get("source", "") or "未知"
                source = video.get("source", "") or ""
                if source and quality != source:
                    line_name = "%s (%s)" % (quality, source)
                else:
                    line_name = quality
                path = video["path"]
                if not self.isVideoFormat(path):
                    token = base64.b64encode(_tobytes(json.dumps(
                        {"vodPlayFrom": video["source"], "playUrl": path},
                        ensure_ascii=False, separators=(",", ":")))).decode("ascii")
                else:
                    token = path
                sources.setdefault(line_name, []).append(
                    (video["title"] or "播放") + "$" + token)

            lines = [{"name": name, "urls": urls} for name, urls in sources.items()]
            lines = self._sort_and_filter_lines(lines)
            play_from = "$$$".join([line["name"] for line in lines])
            play_url = "$$$".join(["#".join(line["urls"]) for line in lines])

            vod = {
                "vod_id": str(ids[0]),
                "vod_name": self._text(self._first(f, 9)).strip(),
                "vod_pic": cover.get("path") or cover.get("thumb", ""),
                "vod_actor": self._text(self._first(f, 25)),
                "vod_director": self._text(self._first(f, 12)),
                "vod_area": self._text(self._first(f, 1)),
                "vod_year": str(self._first(f, 18, "")),
                "vod_remarks": self._text(self._first(f, 26)),
                "vod_content": re.sub(r"<[^>]+>", "", self._text(self._first(f, 6))).strip(),
                "vod_play_from": play_from,
                "vod_play_url": play_url
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        try:
            raw = self._post("/api/proto/v5/drama/search",
                             self._secure_body({"searchKeys": key, "page": str(pg), "pagesize": "21"}))
            results = self._parse_drama_page(raw)
            if results:
                return {"list": [results[0]]}
            return {"list": []}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            val = _s(id).strip()
            if self.isVideoFormat(val):
                return {"parse": 0, "url": val,
                        "header": {"User-Agent": UA, "Referer": (self.host or "") + "/"}}
            params = json.loads(base64.b64decode(_tobytes(val)).decode("utf-8"))
            raw = self._post("/api/proto/v5/videoUsableUrl", self._secure_body(params))
            f = self._pb_parse(self._api_data(raw))
            headers = {}
            for entry in f.get(6, []):
                ef = self._pb_parse(entry)
                k, v = self._text(self._first(ef, 1)), self._text(self._first(ef, 2))
                if k:
                    headers[k] = v
            if not isinstance(headers, dict):
                headers = {}
            url = self._text(self._first(f, 1))
            if url:
                return {"parse": 0, "url": url, "header": headers}
            return {"parse": 0, "url": "", "header": {}}
        except Exception:
            return {"parse": 0, "url": "", "header": {}}

    def destroy(self):
        try:
            if self.session:
                self.session.close()
        except Exception:
            pass
