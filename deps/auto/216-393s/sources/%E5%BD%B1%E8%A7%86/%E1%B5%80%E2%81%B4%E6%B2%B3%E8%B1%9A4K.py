# -*- coding: utf-8 -*-
# 河豚 T4 检修版（就地修复自原稿 491 行，appName 河豚，包名 com.djlxxl.xcydzkj）
# 配置源：https://az1-1456692500.cos.ap-guangzhou.myqcloud.com/az1.txt
# 解析出域名 http://43.240.158.154:18004 后走 API：
#   /api/v3/drama/getCategory、/api/ex/v3/security/tag/list、
#   /api/proto/v5/drama/category|getDetail|search、/api/proto/v5/videoUsableUrl
#   protobuf + RSA/AES 加密请求体，线路过滤/排序来自 from 蓝光4k,蓝光
# 存活结论（2026-10-31 沙箱）：配置源 az1.txt HTTP 200、enabled:true；
# 解析域名根路径 HTTP 200，服务端活着，故按原流程继续检修。
# 本次检修重点：原稿顶层 requests/Crypto 只是 try/except 可选导入，
# 盒端 Jython 下两者均不可用时 session 与加解密直接全空、六接口全灭。
# 本版补齐 urllib 会话 + 纯 Python AES（S 盒由 GF 运算生成，无大表抄错风险）
# + 纯 Python RSA PKCS#1 v1.5（DER 解析公钥），无 Crypto 也能跑全链路。
# 本版正常卡图（用户只说检修、未说大图，不加 style 大图）。
import base64
import binascii
import json
import random
import re
import struct
import time
import uuid

try:
    import requests
except Exception:
    requests = None

try:
    from Crypto.Cipher import AES, PKCS1_v1_5
    from Crypto.PublicKey import RSA
    from Crypto.Util.Padding import pad, unpad
except Exception:
    AES = PKCS1_v1_5 = RSA = pad = unpad = None

try:
    from urllib.request import urlopen as _urlopen, Request as _Request
    from urllib.error import HTTPError as _HTTPError, URLError as _URLError
except Exception:
    try:
        from urllib2 import urlopen as _urlopen, Request as _Request
        from urllib2 import HTTPError as _HTTPError, URLError as _URLError
    except Exception:
        _urlopen = _Request = _HTTPError = _URLError = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

# ---------- py2/py3 兼容小助手 ----------
try:
    _STR = basestring
except NameError:
    _STR = str

try:
    _UNICODE = unicode
except NameError:
    _UNICODE = str


def _txt(value):
    """外部文本一律安全转文本：py2 下 unicode 原样返回，bytes 按 utf-8 解码，
    含中文的 unicode 绝不走裸 str()（Jython 下会报 UnicodeEncodeError）。"""
    if value is None:
        return ""
    if isinstance(value, _UNICODE):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    try:
        return _UNICODE(value)
    except Exception:
        return ""


def _bstr(value):
    """文本转 bytes（utf-8），py2/py3 通用。"""
    if isinstance(value, bytes):
        return value
    if isinstance(value, _STR):
        return value.encode("utf-8")
    return _txt(value).encode("utf-8")


def _b64enc(raw):
    return base64.b64encode(raw).decode("ascii")


def _b64dec(text):
    return base64.b64decode(_bstr(text))


# ---------- urllib 会话回退（无 requests 时用，接口与 requests 响应对齐） ----------
class _Resp(object):
    def __init__(self, content, status=200):
        self.content = content
        self.status_code = status

    @property
    def text(self):
        return self.content.decode("utf-8", "ignore")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception("HTTP %s" % self.status_code)


class _UrllibSession(object):
    def _do(self, url, data=None, headers=None, timeout=12):
        if _urlopen is None:
            raise RuntimeError("urllib 不可用")
        req = _Request(url, data=data, headers=headers or {})
        try:
            resp = _urlopen(req, timeout=timeout)
            return _Resp(resp.read(), getattr(resp, "getcode", lambda: 200)())
        except _HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b""
            return _Resp(body, getattr(e, "code", 0))
        except Exception:
            raise

    def get(self, url, headers=None, timeout=12, **kw):
        return self._do(url, data=None, headers=headers, timeout=timeout)

    def post(self, url, data=None, headers=None, timeout=12, **kw):
        if data is not None and not isinstance(data, bytes):
            data = _bstr(data)
        return self._do(url, data=data, headers=headers, timeout=timeout)

    def close(self):
        pass


def _http_get_text(url, timeout=12):
    """不依赖 session 的直取文本（init 早期拉配置用）。"""
    if requests is not None:
        return requests.get(url, timeout=timeout).text
    return _UrllibSession().get(url, timeout=timeout).text


# ---------- 纯 Python AES（无 pycryptodome 时用，支持 128/192/256） ----------
def _gf_mul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return p


def _rotl8(x, n):
    return ((x << n) | (x >> (8 - n))) & 0xFF


def _build_sbox():
    sbox = [0] * 256
    inv_sbox = [0] * 256
    for a in range(256):
        if a == 0:
            inv = 0
        else:
            inv = 0
            for b in range(1, 256):
                if _gf_mul(a, b) == 1:
                    inv = b
                    break
        s = inv ^ _rotl8(inv, 1) ^ _rotl8(inv, 2) ^ _rotl8(inv, 3) ^ _rotl8(inv, 4) ^ 0x63
        sbox[a] = s
        inv_sbox[s] = a
    return sbox, inv_sbox


_SBOX, _INV_SBOX = _build_sbox()
_RCON = [0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C, 0xD8, 0xAB, 0x4D]


class _PureAES(object):
    def __init__(self, key_bytes):
        # Jython 2.7 下 str 索引出的是单字符 str 而非 int，必须先经 bytearray 转 int 表。
        kb = list(bytearray(_bstr(key_bytes)))
        self.Nk = len(kb) // 4
        self.Nr = self.Nk + 6
        w = []
        for i in range(self.Nk):
            w.append(list(kb[4 * i:4 * i + 4]))
        for i in range(self.Nk, 4 * (self.Nr + 1)):
            temp = list(w[i - 1])
            if i % self.Nk == 0:
                temp = [_SBOX[temp[1]] ^ _RCON[i // self.Nk], _SBOX[temp[2]], _SBOX[temp[3]], _SBOX[temp[0]]]
            elif self.Nk > 6 and i % self.Nk == 4:
                temp = [_SBOX[b] for b in temp]
            w.append([w[i - self.Nk][j] ^ temp[j] for j in range(4)])
        self.w = w

    def _round_key(self, rnd):
        rk = []
        for c in range(4):
            rk.extend(self.w[4 * rnd + c])
        return rk

    @staticmethod
    def _add_rk(state, rk):
        return [state[i] ^ rk[i] for i in range(16)]

    @staticmethod
    def _sub(state, box):
        return [box[b] for b in state]

    @staticmethod
    def _shift(state, inv=False):
        out = [0] * 16
        for r in range(4):
            for c in range(4):
                if inv:
                    out[r + 4 * c] = state[r + 4 * ((c - r) % 4)]
                else:
                    out[r + 4 * c] = state[r + 4 * ((c + r) % 4)]
        return out

    @staticmethod
    def _mix(state, inv=False):
        out = [0] * 16
        for c in range(4):
            a = state[4 * c:4 * c + 4]
            if inv:
                out[4 * c + 0] = _gf_mul(a[0], 14) ^ _gf_mul(a[1], 11) ^ _gf_mul(a[2], 13) ^ _gf_mul(a[3], 9)
                out[4 * c + 1] = _gf_mul(a[0], 9) ^ _gf_mul(a[1], 14) ^ _gf_mul(a[2], 11) ^ _gf_mul(a[3], 13)
                out[4 * c + 2] = _gf_mul(a[0], 13) ^ _gf_mul(a[1], 9) ^ _gf_mul(a[2], 14) ^ _gf_mul(a[3], 11)
                out[4 * c + 3] = _gf_mul(a[0], 11) ^ _gf_mul(a[1], 13) ^ _gf_mul(a[2], 9) ^ _gf_mul(a[3], 14)
            else:
                out[4 * c + 0] = _gf_mul(a[0], 2) ^ _gf_mul(a[1], 3) ^ a[2] ^ a[3]
                out[4 * c + 1] = a[0] ^ _gf_mul(a[1], 2) ^ _gf_mul(a[2], 3) ^ a[3]
                out[4 * c + 2] = a[0] ^ a[1] ^ _gf_mul(a[2], 2) ^ _gf_mul(a[3], 3)
                out[4 * c + 3] = _gf_mul(a[0], 3) ^ a[1] ^ a[2] ^ _gf_mul(a[3], 2)
        return out

    def encrypt_block(self, block):
        state = list(bytearray(block))
        state = self._add_rk(state, self._round_key(0))
        for rnd in range(1, self.Nr):
            state = self._sub(state, _SBOX)
            state = self._shift(state)
            state = self._mix(state)
            state = self._add_rk(state, self._round_key(rnd))
        state = self._sub(state, _SBOX)
        state = self._shift(state)
        state = self._add_rk(state, self._round_key(self.Nr))
        return bytes(bytearray(state))

    def decrypt_block(self, block):
        state = list(bytearray(block))
        state = self._add_rk(state, self._round_key(self.Nr))
        for rnd in range(self.Nr - 1, 0, -1):
            state = self._shift(state, inv=True)
            state = self._sub(state, _INV_SBOX)
            state = self._add_rk(state, self._round_key(rnd))
            state = self._mix(state, inv=True)
        state = self._shift(state, inv=True)
        state = self._sub(state, _INV_SBOX)
        state = self._add_rk(state, self._round_key(0))
        return bytes(bytearray(state))


def _pkcs7_pad(data):
    n = 16 - (len(data) % 16)
    return data + bytes(bytearray([n] * n))


def _pkcs7_unpad(data):
    if not data:
        raise ValueError("空密文")
    n = data[-1] if isinstance(data[-1], int) else ord(data[-1])
    if n < 1 or n > 16 or len(data) < n:
        raise ValueError("填充非法")
    if data[-n:] != bytes(bytearray([n] * n)):
        raise ValueError("填充非法")
    return data[:-n]


def _pure_aes_ecb_encrypt(text, key):
    aes = _PureAES(_bstr(key))
    out = b""
    for i in range(0, len(_pkcs7_pad(_bstr(text))), 16):
        out += aes.encrypt_block(_pkcs7_pad(_bstr(text))[i:i + 16])
    return _b64enc(out)


def _pure_aes_ecb_decrypt(text, key):
    raw = _b64dec(text)
    aes = _PureAES(_bstr(key))
    out = b""
    for i in range(0, len(raw), 16):
        out += aes.decrypt_block(raw[i:i + 16])
    return _pkcs7_unpad(out).decode("utf-8", "ignore")


def _pure_aes_cbc_hex(text, key):
    key_b = _bstr(key)
    aes = _PureAES(key_b)
    data = list(bytearray(_pkcs7_pad(_bstr(text))))
    prev = list(bytearray(key_b))
    out = b""
    for i in range(0, len(data), 16):
        block = bytes(bytearray([data[i + j] ^ prev[j] for j in range(16)]))
        enc = aes.encrypt_block(block)
        out += enc
        # Jython 下 bytes 即 str，再取下标会出单字符 str 而非 int，必须保持 int 表。
        prev = list(bytearray(enc))
    return binascii.hexlify(out).decode("ascii")


# ---------- 纯 Python RSA PKCS#1 v1.5（DER 解析 SPKI 公钥） ----------
def _der_len(data, pos):
    first = data[pos]
    if isinstance(first, _STR):
        first = ord(first)
    pos += 1
    if first < 0x80:
        return first, pos
    n = first & 0x7F
    ln = 0
    for i in range(n):
        b = data[pos + i]
        if isinstance(b, _STR):
            b = ord(b)
        ln = (ln << 8) | b
    return ln, pos + n


def _der_tlv(data, pos):
    tag = data[pos]
    if isinstance(tag, _STR):
        tag = ord(tag)
    ln, pos = _der_len(data, pos + 1)
    return tag, data[pos:pos + ln], pos + ln


def _bytes_to_int(raw):
    n = 0
    for b in raw:
        if isinstance(b, _STR):
            b = ord(b)
        n = (n << 8) | b
    return n


def _rsa_pub_from_spki(b64key):
    der = _b64dec(b64key)
    _tag, outer, _end = _der_tlv(der, 0)
    _t, _alg, pos = _der_tlv(outer, 0)
    _t, bitstr, _end = _der_tlv(outer, pos)
    inner = bitstr[1:]
    _t, seq, _end = _der_tlv(inner, 0)
    _t, mod_raw, pos = _der_tlv(seq, 0)
    _t, exp_raw, _end = _der_tlv(seq, pos)
    return _bytes_to_int(mod_raw), _bytes_to_int(exp_raw)


def _pure_rsa_encrypt(text, public_key_b64):
    n, e = _rsa_pub_from_spki(public_key_b64)
    k = (n.bit_length() + 7) // 8
    msg = _bstr(text)
    if len(msg) > k - 11:
        raise ValueError("RSA 明文过长")
    ps = bytearray()
    while len(ps) < k - len(msg) - 3:
        b = random.randint(1, 255)
        if b:
            ps.append(b)
    em = b"\x00\x02" + bytes(ps) + b"\x00" + msg
    c = pow(_bytes_to_int(em), e, n)
    out = bytearray(k)
    for i in range(k - 1, -1, -1):
        out[i] = c & 0xFF
        c >>= 8
    return _b64enc(bytes(out))


def _unescape_once(text):
    """单次 HTML 实体解码（封面 URL 里站方给的 &#039; 之类，不解会直接 404）。"""
    text = _txt(text)
    try:
        from html import unescape as _unescape
        return _unescape(text)
    except Exception:
        pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(text)
    except Exception:
        pass
    return text


# ---------- 简介清洗：先 strip 标签，再单次 unescape ----------
def _clean_text(raw):
    text = _txt(raw)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    try:
        from html import unescape as _unescape
        return _unescape(text)
    except Exception:
        pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(text)
    except Exception:
        pass
    return (text.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
                .replace("&#39;", "'").replace("&amp;", "&"))


def _tag_list(raw):
    """演员/类型字符串拆成可点击小标签；空则返回空串。"""
    parts = [p.strip() for p in re.split(r"[,，、/｜|;；\s]+", _txt(raw)) if p.strip()]
    out = []
    for p in parts:
        out.append('[a=cr:{"name":"' + p + '"}/]' + p + '[/a]')
    return ",".join(out)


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
        cfg = getattr(self, "cfg", None) or self.CONFIG
        return cfg.get("appName", "河豚")

    def init(self, extend=""):
        self.cfg = dict(self.CONFIG)
        if isinstance(extend, _STR) and '$' in extend:
            path, key = extend.split('$', 1)
            ext = self._load_config(path.strip(), key.strip())
            if isinstance(ext, dict):
                self.cfg.update(ext)
            elif ext:
                self.cfg['host'] = _txt(ext).strip()
        elif isinstance(extend, dict):
            self.cfg.update(extend)
        elif isinstance(extend, _STR) and extend.strip():
            try:
                if extend.startswith('{'):
                    self.cfg.update(json.loads(extend))
                else:
                    self.cfg['host'] = extend.strip()
            except Exception:
                self.cfg['host'] = extend.strip()

        self.host = _txt(self.cfg.get("host", "")).rstrip("/")
        self.public_key = _txt(self.cfg.get("publicKey", ""))
        self.data_key = _txt(self.cfg.get("mSafeCode", ""))
        self.data_iv = _txt(self.cfg.get("dataIv", ""))
        self.common_key = "ed5fdsgucxumegqa"
        self.version = _txt(self.cfg.get("vName", "3.0.2.1"))
        # 关键回退：无 requests 时用 urllib 会话，绝不再让 session 为 None 导致全接口空。
        self.session = requests.Session() if requests else _UrllibSession()
        self.dynamic_key = ""

        from_config = self.cfg.get("from", "")
        self.line_order, self.line_block = [], []
        if from_config and '@' in from_config:
            parts = from_config.split('@')
            if parts[0].strip():
                self.line_order = [k.strip() for k in re.split(r',|@@', parts[0]) if k.strip()]
            if len(parts) > 1 and parts[1].strip():
                self.line_block = [k.strip() for k in re.split(r',|@@', parts[1]) if k.strip()]
        elif from_config:
            self.line_order = [k.strip() for k in re.split(r',|@@', from_config) if k.strip()]

        if self.host and self.host.endswith(('.txt', '.json')):
            domain = ""
            try:
                fetch = getattr(self, "fetch", None)
                if callable(fetch):
                    resp = fetch(self.host, headers={})
                    data = resp.json() if hasattr(resp, "json") else json.loads(resp.text if hasattr(resp, "text") else _txt(resp))
                    domain = data.get("domain", "")
                else:
                    domain = self.session.get(self.host, timeout=12).json().get("domain", "")
                domain = _txt(domain).strip().rstrip("/")
            except Exception:
                domain = ""
            if domain:
                self.host = domain
            elif "az1-1456692500.cos.ap-guangzhou.myqcloud.com" in self.host:
                # 兜底（2026-10-31 沙箱实测该域名解析出的地址）：配置拉取失败时才用，
                # 配置恢复后仍以配置为准；仅避免“配置 CDN 一次握手失败就全站空”。
                self.host = "http://43.240.158.154:18004"

        if self.host:
            try:
                self._load_dynamic_key()
            except Exception:
                pass

    def _load_config(self, config_path, config_key=None):
        try:
            # 壳端优先用 BaseSpider.fetch（OkHttp，TLS 现代），Jython urllib2 在老 JDK 下
            # 对部分 CDN HTTPS 会握手断连；沙箱/无 fetch 时才走 urllib 直取。
            fetch = getattr(self, "fetch", None)
            if callable(fetch):
                resp = fetch(config_path, headers={})
                content = resp.text if hasattr(resp, "text") else _txt(resp)
            else:
                content = _http_get_text(config_path, timeout=12)
            try:
                config = json.loads(content)
            except Exception:
                content = re.sub(r'(export\s+default\s+|module\.exports\s*=)|//.*?$|/\*.*?\*/', '', content, flags=re.MULTILINE | re.DOTALL)
                config = json.loads(re.search(r'(\{[\s\S]*\})', content).group(1))
            return config.get(config_key) if config_key else config
        except Exception:
            return None

    def isVideoFormat(self, url):
        return bool(re.search(r"(?i)\.(?:mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv)(?:\?.*)?$", _txt(url)))

    def manualVideoCheck(self):
        return 0

    @staticmethod
    def _varint(value):
        value = int(value)
        out = bytearray()
        while value > 0x7f:
            out.append((value & 0x7f) | 0x80)
            value >>= 7
        out.append(value)
        return bytes(out)

    @classmethod
    def _pb_int(cls, field, value):
        return cls._varint(field << 3) + cls._varint(value)

    @classmethod
    def _pb_bytes(cls, field, value):
        return cls._varint((field << 3) | 2) + cls._varint(len(_bstr(value))) + _bstr(value)

    @staticmethod
    def _read_varint(data, pos):
        value = 0
        shift = 0
        while pos < len(data):
            b = data[pos]
            if isinstance(b, _STR):
                b = ord(b)
            pos += 1
            value |= (b & 0x7f) << shift
            if not b & 0x80:
                return value, pos
            shift += 7
        raise ValueError("bad protobuf varint")

    @classmethod
    def _pb_parse(cls, data):
        fields = {}
        pos = 0
        data = _bstr(data)
        while pos < len(data):
            key, pos = cls._read_varint(data, pos)
            field, wire = key >> 3, key & 7
            if wire == 0:
                value, pos = cls._read_varint(data, pos)
            elif wire == 1:
                value = data[pos:pos + 8]
                pos += 8
            elif wire == 2:
                size, pos = cls._read_varint(data, pos)
                value = data[pos:pos + size]
                pos += size
            elif wire == 5:
                value = data[pos:pos + 4]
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
        return _txt(value)

    @staticmethod
    def _random(length):
        chars = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        return "".join(random.choice(chars) for _ in range(max(0, length - 1))) + "="

    @classmethod
    def _aes_encrypt_ecb(cls, text, key):
        if AES is not None:
            cipher = AES.new(_bstr(key), AES.MODE_ECB)
            return base64.b64encode(cipher.encrypt(pad(_bstr(text), AES.block_size))).decode("utf-8")
        return _pure_aes_ecb_encrypt(text, key)

    @classmethod
    def _aes_decrypt_ecb(cls, text, key):
        if AES is not None:
            raw = base64.b64decode(_bstr(text))
            cipher = AES.new(_bstr(key), AES.MODE_ECB)
            return unpad(cipher.decrypt(raw), AES.block_size).decode("utf-8", "ignore")
        return _pure_aes_ecb_decrypt(text, key)

    @classmethod
    def _aes_encrypt_cbc_hex(cls, text, key):
        if AES is not None:
            key_b = _bstr(key)
            cipher = AES.new(key_b, AES.MODE_CBC, iv=key_b)
            return cipher.encrypt(pad(_bstr(text), AES.block_size)).hex()
        return _pure_aes_cbc_hex(text, key)

    @classmethod
    def _rsa_encrypt(cls, text, public_key_b64):
        if RSA is not None:
            der = base64.b64decode(_bstr(public_key_b64))
            key = RSA.import_key(der)
            return base64.b64encode(PKCS1_v1_5.new(key).encrypt(_bstr(text))).decode("utf-8")
        return _pure_rsa_encrypt(text, public_key_b64)

    def _device(self):
        uid = uuid.uuid4().hex.upper()
        return {
            "country": "CN", "vName": self.version, "cpuId": "MT6893Z%2FCZA", "young": 0,
            "facturer": "Xiaomi", "pkg": self.cfg.get("pkg", ""), "uuid": uid,
            "resolution": "1080x2272", "mac": "02%3A00%3A00%3A00%3A00%3A00", "abid": "397",
            "model": "M2012K11AC", "plat": "android", "udid": uid, "dpi": "440", "net": "1",
            "lang": "zh", "brand": "Xiaomi", "density": "2.75", "appName": self.cfg.get("appName", "橘汁"),
            "cpu": "arm64-v8a", "chid": "10000", "carrier": "%E8%81%94%E9%80%9A",
            "_vOsCode": 30, "vOs": "11", "v": 1, "tenantId": "",
            "vApp": self.version.replace(".", ""), "device": 0, "androidID": uid.lower()[:16]
        }

    def _public_headers(self, protobuf=True):
        key = self.dynamic_key or self.public_key
        device = self._device()
        # Jython 真机坑：device 里 appName“河豚”是 utf-8 字节串，json.dumps(ensure_ascii=False)
        # 在 Jython 下按 ascii 解字节串直接 UnicodeDecodeError，六接口全灭（CPython 测不出）。
        # 全部先转 unicode 再 dumps，线格式与原稿一致。
        device = dict((k, _txt(v) if isinstance(v, _STR) else v) for k, v in device.items())
        timestamp = int(time.time() * 1000)
        random_str = self._random(16)
        vapp = device.get("vApp") or "3019"
        device["sig"] = self._rsa_encrypt(str(timestamp) + random_str + vapp, key)
        device["random_str"] = random_str
        device["timestamp"] = timestamp
        sig23 = self._aes_encrypt_ecb(str(timestamp) + random_str, self.data_iv)
        device["sig2"] = sig23[:8]
        device["sig3"] = sig23[8:]
        params = self._aes_encrypt_cbc_hex(json.dumps(device, ensure_ascii=False, separators=(",", ":")), self.common_key)
        ctype = "application/x-protobuf" if protobuf else "application/json; charset=utf-8"
        accept = "application/x-protobuf" if protobuf else "application/json"
        return {
            "User-Agent": "okhttp/3.12.1", "Accept": accept, "Content-Type": ctype,
            "publicParams": json.dumps({"paramsData": params}, ensure_ascii=False, separators=(",", ":"))
        }

    def _secure_body(self, params):
        timestamp = int(time.time() * 1000)
        random8 = self._random(8)
        fake20 = self._random(20)
        query = "&".join("%s=%s" % (k, v) for k, v in params.items() if v is not None and _txt(v) != "")
        encrypted = random8 + self._aes_encrypt_ecb(query + str(timestamp), self.data_key)
        return b"".join([
            self._pb_bytes(1, encrypted[:20]), self._pb_bytes(2, encrypted[20:]),
            self._pb_bytes(3, fake20), self._pb_int(4, timestamp), self._pb_bytes(5, random8)
        ])

    def _post(self, path, body):
        if not self.session or not self.host:
            raise RuntimeError("接口域名获取失败")
        r = self.session.post(self.host + path, data=body, headers=self._public_headers(True), timeout=12)
        r.raise_for_status()
        return r.content

    def _get_json(self, path):
        if not self.session or not self.host:
            raise RuntimeError("接口域名获取失败")
        r = self.session.get(self.host + path, headers=self._public_headers(False), timeout=12)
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

    def _parse_cover(self, raw):
        f = self._pb_parse(raw)
        return {"path": self._text(self._first(f, 1)), "thumb": self._text(self._first(f, 2))}

    def _parse_drama(self, raw):
        f = self._pb_parse(raw)
        cover = self._parse_cover(self._first(f, 2, b"")) if self._first(f, 2, b"") else {}
        return {
            "vod_id": str(self._first(f, 3, 0)), "vod_name": self._text(self._first(f, 5)),
            "vod_pic": _unescape_once(cover.get("thumb") or cover.get("path", "")), "vod_remarks": self._text(self._first(f, 13)),
            "vod_year": str(self._first(f, 14, "")), "vod_area": self._text(self._first(f, 1))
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
            if key.startswith('/') and key.endswith('/'):
                return bool(re.search(key[1:-1], name, re.IGNORECASE))
        except Exception:
            pass
        return key.lower() in name

    def _sort_and_filter_lines(self, lines):
        if not lines:
            return lines
        if self.line_block:
            filtered = [l for l in lines if not any(self._is_match_line(l['name'], kw) for kw in self.line_block)]
            lines = filtered
        if self.line_order:
            sorted_lines = []
            remaining = lines[:]
            for keyword in self.line_order:
                matched, unmatched = [], []
                for line in remaining:
                    (matched if self._is_match_line(line['name'], keyword) else unmatched).append(line)
                sorted_lines.extend(matched)
                remaining = unmatched
            lines = sorted_lines + remaining
        return lines

    @staticmethod
    def _split_play_lines(lines):
        """单条线路的 play_url 按 ≤1900 字节分段，同线路名重复出线，防壳子 2048 截断。"""
        out = []
        for line in lines:
            urls = line.get("urls") or []
            cur, cur_len = [], 0
            for u in urls:
                blen = len(_bstr(u)) + (1 if cur else 0)
                if cur and cur_len + blen > 1900:
                    out.append({"name": line["name"], "urls": cur})
                    cur, cur_len = [], 0
                    blen = len(_bstr(u))
                cur.append(u)
                cur_len += blen
            if cur:
                out.append({"name": line["name"], "urls": cur})
        return out

    def homeContent(self, filter):
        try:
            obj = self._get_json("/api/v3/drama/getCategory?orderBy=type_id")
            classes = []
            for item in obj.get("data") or []:
                if _txt(item.get("name", "")) == "公告":
                    continue
                tid, name = _txt(item.get("id", "")), _txt(item.get("name", ""))
                if not tid:
                    continue
                classes.append({"type_id": tid, "type_name": name})
            # 壳子首页渲染要求 list：无推荐接口时用 homeVideoContent 补推荐。
            rec = []
            try:
                rec = self.homeVideoContent().get("list") or []
            except Exception:
                rec = []
            return {"class": classes, "list": rec, "filters": {}}
        except Exception:
            return {"class": [], "list": [], "filters": {}}

    def homeVideoContent(self):
        try:
            obj = self._get_json("/api/ex/v3/security/tag/list")
            data = obj.get("data", "")
            if data and isinstance(data, _STR):
                stripped = data.strip()
                if stripped and stripped[0] not in ('[', '{'):
                    data = self._aes_decrypt_ecb(data, self.data_key)
                    data = self._aes_decrypt_ecb(data, self.data_iv)
            arr = json.loads(data) if isinstance(data, _STR) else data
            videos = []
            for block in arr or []:
                for section in block.get("sections") or []:
                    for vod in section.get("vodList") or []:
                        pic = _unescape_once((vod.get("coverImage") or {}).get("path", ""))
                        videos.append({"vod_id": str(vod.get("id", "")), "vod_name": vod.get("name", ""), "vod_pic": pic, "vod_remarks": vod.get("remark", "")})
            return {"list": videos}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend if isinstance(extend, dict) else {}
        params = {
            "pagesize": "21",
            "typeId1": _txt(tid),
            "page": str(pg),
            "vodOrderBy": ext.get("排序", "最新"),
            "vodArea": ext.get("地区", ""),
            "vodLang": ext.get("语言", ""),
            "vodClass": ext.get("类型", ""),
            "vodYear": ext.get("年份", "")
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
                            t = self._text(v)
                            t = re.sub(r'^[^h]*', '', t)
                            if t.startswith('http'):
                                pic = _unescape_once(t)
                                break
                        if pic:
                            break
                dramas.append({
                    "vod_id": str(self._first(df, 3, 0)),
                    "vod_name": self._text(self._first(df, 5)),
                    "vod_pic": pic,
                    "vod_remarks": self._text(self._first(df, 13))
                })
            # 原稿 pagecount/total 写死 9999 属假分页；实测 pb 页结构无总数字段时
            # 宁可按“本页满 21 条则可能有下一页”保守估计，不再谎报 9999。
            pagecount = int(pg) + 1 if len(dramas) >= 21 else int(pg)
            return {"list": dramas, "page": int(pg), "pagecount": pagecount, "limit": len(dramas), "total": 0}
        except Exception:
            return {"list": [], "page": int(pg or 1), "pagecount": 0, "limit": 21, "total": 0}

    def detailContent(self, ids):
        try:
            raw = self._post("/api/proto/v5/drama/getDetail", self._secure_body({"id": _txt(ids[0])}))
            f = self._pb_parse(self._api_data(raw))
            cover_raw = self._first(f, 2, b"")
            cover = self._parse_cover(cover_raw) if cover_raw else {}
            sources = {}
            for item in f.get(29, []):
                video = self._parse_video(item)
                quality = video.get("source_cn", "") or video.get("source", "") or "未知"
                source = video.get("source", "") or ""
                line_name = "%s (%s)" % (quality, source) if source and quality != source else quality
                path = video["path"]
                if not self.isVideoFormat(path):
                    token = base64.b64encode(json.dumps({"vodPlayFrom": video["source"], "playUrl": path}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("utf-8")
                else:
                    token = path
                sources.setdefault(line_name, []).append((video["title"] or "播放") + "$" + token)

            lines = [{"name": name, "urls": urls} for name, urls in sources.items()]
            lines = self._sort_and_filter_lines(lines)
            lines = self._split_play_lines(lines)
            play_from = "$$$".join([line["name"] for line in lines])
            play_url = "$$$".join(["#".join(line["urls"]) for line in lines])

            vod = {
                "vod_id": _txt(ids[0]), "vod_name": self._text(self._first(f, 9)),
                "vod_pic": _unescape_once(cover.get("path") or cover.get("thumb", "")),
                "vod_actor": _tag_list(self._first(f, 25)),
                "vod_director": _tag_list(self._first(f, 12)),
                "vod_area": self._text(self._first(f, 1)), "vod_year": str(self._first(f, 18, "")),
                "vod_remarks": self._text(self._first(f, 26)), "vod_content": _clean_text(self._first(f, 6)),
                "vod_play_from": play_from, "vod_play_url": play_url
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        try:
            raw = self._post("/api/proto/v5/drama/search", self._secure_body({"searchKeys": key, "page": str(pg), "pagesize": "21"}))
            results = self._parse_drama_page(raw)
            # 原稿只取第一个搜索结果属丢结果 bug，改回全量返回。
            return {"list": results, "page": int(pg or 1)}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        try:
            if self.isVideoFormat(id):
                return {"parse": 0, "url": id, "header": {}}
            params = json.loads(base64.b64decode(_bstr(id)).decode("utf-8"))
            raw = self._post("/api/proto/v5/videoUsableUrl", self._secure_body(params))
            f = self._pb_parse(self._api_data(raw))
            headers = {}
            for entry in f.get(6, []):
                ef = self._pb_parse(entry)
                k, v = self._text(self._first(ef, 1)), self._text(self._first(ef, 2))
                if k:
                    headers[k] = v
            url = self._text(self._first(f, 1))
            if url:
                return {"parse": 0, "url": url, "header": headers}
            return {"parse": 1, "url": id, "header": {}}
        except Exception:
            return {"parse": 1, "url": id, "header": {}}

    def localProxy(self, param):
        return [404, "text/plain", b""]

    def destroy(self):
        if getattr(self, "session", None):
            try:
                self.session.close()
            except Exception:
                pass
