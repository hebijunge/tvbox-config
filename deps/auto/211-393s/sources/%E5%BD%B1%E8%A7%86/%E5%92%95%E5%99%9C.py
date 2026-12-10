import os
import time
import json
import base64
import zlib
import hmac
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import re as _re
import threading as _th
try:
    import socketserver as _ss
except Exception:
    import SocketServer as _ss
try:
    from http.server import BaseHTTPRequestHandler as _BHR
except Exception:
    from BaseHTTPServer import BaseHTTPRequestHandler as _BHR

_PROXY_PORT = 0
_PROXY_LOCK = _th.Lock()
_M3U8_CT = 'application/vnd.apple.mpegurl'

def _b64u_enc(s):
    return base64.urlsafe_b64encode(str(s).encode('utf-8')).decode('ascii').rstrip('=')

def _b64u_dec(s):
    s = str(s)
    return base64.urlsafe_b64decode((s + '=' * (-len(s) % 4)).encode('ascii')).decode('utf-8')

def _mk_proxy_handler():
    class _H(_BHR):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def _send(self, body, ctype):
            try:
                if isinstance(body, str):
                    body = body.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(body)
            except Exception:
                pass

        def do_GET(self):
            try:
                from urllib.parse import urlparse, parse_qs
                pr = urlparse(self.path)
                q = parse_qs(pr.query)
                if not q.get('u'):
                    self._send(b'gulu proxy', 'text/plain')
                    return
                u = _b64u_dec(q['u'][0])
                hdr = {'User-Agent': 'Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)'}
                if q.get('r'):
                    hdr['Referer'] = _b64u_dec(q['r'][0])
                req = urllib.request.Request(u, headers=hdr)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = resp.read()
                if pr.path.endswith('.m3u8') or pr.path == '/a.m3u8':
                    txt = body.decode('utf-8', 'ignore')
                    if txt.lstrip().startswith('#EXTM3U'):
                        from urllib.parse import urljoin
                        base = u.split('?')[0].rsplit('/', 1)[0] + '/'
                        out = []
                        for line in txt.replace('\r\n', '\n').split('\n'):
                            st = line.strip()
                            if not st or st.startswith('#') or st.startswith('http'):
                                out.append(line)
                            else:
                                out.append(urljoin(base, st))
                        self._send('\n'.join(out).encode('utf-8'), _M3U8_CT)
                        return
                if body[:7] == b'#EXTM3U':
                    self._send(body, _M3U8_CT)
                elif body[:1] == b'\x47':
                    self._send(body, 'video/mp2t')
                elif len(body) > 12 and body[4:8] in (b'ftyp', b'moov', b'mdat', b'styp'):
                    self._send(body, 'video/mp4')
                else:
                    self._send(body, 'application/octet-stream')
            except Exception as e:
                self._send(('proxy error: %s' % e).encode('utf-8'), 'text/plain')

    return _H

def _proxy_start():
    global _PROXY_PORT
    if _PROXY_PORT:
        return _PROXY_PORT
    with _PROXY_LOCK:
        if _PROXY_PORT:
            return _PROXY_PORT
        srv = _ss.ThreadingTCPServer(('127.0.0.1', 0), _mk_proxy_handler())
        srv.daemon_threads = True
        srv.allow_reuse_address = True
        _PROXY_PORT = srv.server_address[1]
        t = _th.Thread(target=srv.serve_forever)
        t.daemon = True
        t.start()
    return _PROXY_PORT

def _proxy_url(u):
    ""
    port = _proxy_start()
    return 'http://127.0.0.1:%d/a.m3u8?u=%s' % (port, _b64u_enc(u))

DGG_KEY = "IyPIHd"
_DGG_HEX = "0123456789ABCDEF"

def dg_decode(hex_str):
    b = bytearray()
    for i in range(0, len(hex_str), 2):
        b.append((_DGG_HEX.index(hex_str[i]) << 4) | _DGG_HEX.index(hex_str[i + 1]))
    for i in range(len(b)):
        b[i] ^= ord(DGG_KEY[i % len(DGG_KEY)])
    return b.decode("utf-8", "replace")

class PbField:
    __slots__ = ("field", "wire", "value")

    def __init__(self, field, wire, value):
        self.field = field
        self.wire = wire
        self.value = value

    def get_as_long(self):
        return self.value if isinstance(self.value, int) else 0

    def get_as_bytes(self):
        return self.value if isinstance(self.value, (bytes, bytearray)) else b""

    def get_as_string(self):
        return self.value.decode("utf-8", "replace") if isinstance(self.value, (bytes, bytearray)) else ""

class PbEncoder:
    def __init__(self):
        self._buf = bytearray()

    def to_bytes(self):
        return bytes(self._buf)

    def write_tag(self, field, wire):
        self._write_varint((wire & 0x07) | (field << 3))
        return self

    def write_varint(self, n):
        self._write_varint(n & 0xFFFFFFFFFFFFFFFF)
        return self

    def write_var(self, field, value):
        self.write_tag(field, 0)
        self.write_varint(value)
        return self

    def write_bytes(self, field, data):
        if data is None:
            data = b""
        self.write_tag(field, 2)
        self.write_varint(len(data))
        self._buf += data
        return self

    def write_str(self, field, s):
        if s is None:
            s = ""
        return self.write_bytes(field, s.encode("utf-8"))

    def _write_varint(self, n):
        while True:
            v = n & 0x7F
            n >>= 7
            if n == 0:
                self._buf.append(v)
                break
            self._buf.append(v | 0x80)

def _read_varint(data, pos):
    result = 0
    shift = 0
    while pos[0] < len(data):
        b = data[pos[0]]
        pos[0] += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result
        shift += 7
        if shift >= 64:
            raise ValueError("varint too long")
    raise ValueError("unexpected end of buffer")

def decode(data):
    fields = []
    if not data:
        return fields
    pos = [0]
    n = len(data)
    while pos[0] < n:
        tag = _read_varint(data, pos)
        field = tag >> 3
        wire = tag & 0x07
        if wire == 0:
            fields.append(PbField(field, wire, _read_varint(data, pos)))
        elif wire == 1:
            if pos[0] + 8 > n:
                break
            val = data[pos[0]:pos[0] + 8]
            pos[0] += 8
            fields.append(PbField(field, wire, val))
        elif wire == 2:
            ln = _read_varint(data, pos)
            if pos[0] + ln > n:
                break
            val = data[pos[0]:pos[0] + ln]
            pos[0] += ln
            fields.append(PbField(field, wire, val))
        elif wire == 5:
            if pos[0] + 4 > n:
                break
            val = data[pos[0]:pos[0] + 4]
            pos[0] += 4
            fields.append(PbField(field, wire, val))
        else:
            break
    return fields

def _pkcs7_unpad(data):
    if not data:
        return data
    pad = data[-1]
    return data[:-pad] if 1 <= pad <= 16 else data

def _pkcs7_pad(data, block=16):
    pad = block - (len(data) % block)
    return data + bytes([pad]) * pad

SBOX = [
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
]
INV_SBOX = [0] * 256
for _i in range(256):
    INV_SBOX[SBOX[_i]] = _i
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]

def _gmul(a, b):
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

def _key_expansion(key):
    Nk = len(key) // 4
    Nr = Nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(Nk)]
    for i in range(Nk, 4 * (Nr + 1)):
        t = list(w[i - 1])
        if i % Nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[x] for x in t]
            t[0] ^= RCON[i // Nk - 1]
        elif Nk > 6 and i % Nk == 4:
            t = [SBOX[x] for x in t]
        w.append([w[i - Nk][j] ^ t[j] for j in range(4)])
    return [w[4 * i] + w[4 * i + 1] + w[4 * i + 2] + w[4 * i + 3] for i in range(Nr + 1)], Nr

def _sub_bytes(s):
    return [SBOX[x] for x in s]

def _inv_sub_bytes(s):
    return [INV_SBOX[x] for x in s]

def _shift_rows(s):
    out = s[:]
    for r in range(4):
        for c in range(4):
            out[r + 4 * c] = s[r + 4 * ((c + r) % 4)]
    return out

def _inv_shift_rows(s):
    out = s[:]
    for r in range(4):
        for c in range(4):
            out[r + 4 * c] = s[r + 4 * ((c - r) % 4)]
    return out

def _mix_columns(s):
    out = s[:]
    for c in range(4):
        a = [s[r + 4 * c] for r in range(4)]
        out[0 + 4 * c] = _gmul(a[0], 2) ^ _gmul(a[1], 3) ^ a[2] ^ a[3]
        out[1 + 4 * c] = a[0] ^ _gmul(a[1], 2) ^ _gmul(a[2], 3) ^ a[3]
        out[2 + 4 * c] = a[0] ^ a[1] ^ _gmul(a[2], 2) ^ _gmul(a[3], 3)
        out[3 + 4 * c] = _gmul(a[0], 3) ^ a[1] ^ a[2] ^ _gmul(a[3], 2)
    return out

def _inv_mix_columns(s):
    out = s[:]
    for c in range(4):
        a = [s[r + 4 * c] for r in range(4)]
        out[0 + 4 * c] = _gmul(a[0], 14) ^ _gmul(a[1], 11) ^ _gmul(a[2], 13) ^ _gmul(a[3], 9)
        out[1 + 4 * c] = _gmul(a[0], 9) ^ _gmul(a[1], 14) ^ _gmul(a[2], 11) ^ _gmul(a[3], 13)
        out[2 + 4 * c] = _gmul(a[0], 13) ^ _gmul(a[1], 9) ^ _gmul(a[2], 14) ^ _gmul(a[3], 11)
        out[3 + 4 * c] = _gmul(a[0], 11) ^ _gmul(a[1], 13) ^ _gmul(a[2], 9) ^ _gmul(a[3], 14)
    return out

def _add_round_key(s, rk):
    return [s[i] ^ rk[i] for i in range(16)]

def _aes_enc_block(block, rk, Nr):
    s = _add_round_key(list(block), rk[0])
    for rnd in range(1, Nr):
        s = _sub_bytes(s)
        s = _shift_rows(s)
        s = _mix_columns(s)
        s = _add_round_key(s, rk[rnd])
    s = _sub_bytes(s)
    s = _shift_rows(s)
    s = _add_round_key(s, rk[Nr])
    return bytes(s)

def _aes_dec_block(block, rk, Nr):
    s = _add_round_key(list(block), rk[Nr])
    for rnd in range(Nr - 1, 0, -1):
        s = _inv_shift_rows(s)
        s = _inv_sub_bytes(s)
        s = _add_round_key(s, rk[rnd])
        s = _inv_mix_columns(s)
    s = _inv_shift_rows(s)
    s = _inv_sub_bytes(s)
    s = _add_round_key(s, rk[0])
    return bytes(s)

def aes_cbc_encrypt(key, iv, data):
    rk, Nr = _key_expansion(key)
    data = _pkcs7_pad(data)
    out, prev = b"", iv
    for i in range(0, len(data), 16):
        enc = _aes_enc_block(bytes(a ^ b for a, b in zip(data[i:i + 16], prev)), rk, Nr)
        out += enc
        prev = enc
    return out

def aes_cbc_decrypt(key, iv, data):
    rk, Nr = _key_expansion(key)
    out, prev = b"", iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = _aes_dec_block(blk, rk, Nr)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    return _pkcs7_unpad(out)

def _gf_mult(x, y):
    R = 0xE1 << 120
    z = 0
    v = y
    for _ in range(128):
        if x & (1 << (127 - _)):
            z ^= v
        if v & 1:
            v = (v >> 1) ^ R
        else:
            v >>= 1
    return z

def _ghash(h, data):
    y = 0
    for i in range(0, len(data), 16):
        y ^= int.from_bytes(data[i:i + 16], "big")
        y = _gf_mult(y, h)
    return y

def aes_gcm_encrypt(key, nonce, data):
    rk, Nr = _key_expansion(key)
    H = int.from_bytes(_aes_enc_block(b"\x00" * 16, rk, Nr), "big")
    j0 = (int.from_bytes(nonce, "big") << 32) | 1
    ct, ctr = b"", j0 + 1
    for i in range(0, len(data), 16):
        e = _aes_enc_block((ctr & ((1 << 128) - 1)).to_bytes(16, "big"), rk, Nr)
        ct += bytes(a ^ b for a, b in zip(data[i:i + 16], e))
        ctr += 1
    cpad = ct + b"\x00" * ((16 - len(ct) % 16) % 16)
    len_block = (0).to_bytes(8, "big") + (len(data) * 8).to_bytes(8, "big")
    s = _ghash(H, cpad + len_block)
    tag = (s ^ int.from_bytes(_aes_enc_block(j0.to_bytes(16, "big"), rk, Nr), "big")).to_bytes(16, "big")
    return ct + tag

def aes_gcm_decrypt(key, nonce, data):
    tag, ct = data[-16:], data[:-16]
    rk, Nr = _key_expansion(key)
    H = int.from_bytes(_aes_enc_block(b"\x00" * 16, rk, Nr), "big")
    j0 = (int.from_bytes(nonce, "big") << 32) | 1
    pt, ctr = b"", j0 + 1
    for i in range(0, len(ct), 16):
        e = _aes_enc_block((ctr & ((1 << 128) - 1)).to_bytes(16, "big"), rk, Nr)
        pt += bytes(a ^ b for a, b in zip(ct[i:i + 16], e))
        ctr += 1
    cpad = ct + b"\x00" * ((16 - len(ct) % 16) % 16)
    len_block = (0).to_bytes(8, "big") + (len(ct) * 8).to_bytes(8, "big")
    s = _ghash(H, cpad + len_block)
    exp = (s ^ int.from_bytes(_aes_enc_block(j0.to_bytes(16, "big"), rk, Nr), "big")).to_bytes(16, "big")
    if exp != tag:
        return None
    return pt

def hmac_sha256(key, msg):
    return hmac.new(key, msg, hashlib.sha256).digest()

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = (_P - 3) % _P
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551

def _ec_add(Pp, Q):
    if Pp is None:
        return Q
    if Q is None:
        return Pp
    x1, y1 = Pp
    x2, y2 = Q
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if Pp == Q:
        lam = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % _P, -1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)

def _ec_mul(k, Pp):
    R = None
    while k:
        if k & 1:
            R = _ec_add(R, Pp)
        Pp = _ec_add(Pp, Pp)
        k >>= 1
    return R

def ecdh_keypair():
    d = int.from_bytes(os.urandom(32), "big") % _N
    Q = _ec_mul(d, (_GX, _GY))
    pub65 = b"\x04" + Q[0].to_bytes(32, "big") + Q[1].to_bytes(32, "big")
    return d, pub65

def ecdh_shared(d, peer_pub65):
    px = int.from_bytes(peer_pub65[1:33], "big")
    py = int.from_bytes(peer_pub65[33:65], "big")
    S = _ec_mul(d, (px, py))
    return S[0].to_bytes(32, "big")

def _inflate(data):
    try:
        return zlib.decompress(data, -15)
    except Exception:
        return zlib.decompress(data)

def _deflate_raw(data, level=6):
    co = zlib.compressobj(level, zlib.DEFLATED, -15)
    return co.compress(data) + co.flush()

def _http_post(url, body, headers, timeout=20):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def _http_get(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")

DEFAULT_BASE_URL = "http://103.45.132.22:19987/app/bn/v2"
H_USER_AGENT = "Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)"
H_CONTENT_TYPE = "application/x-protobuf"
H_XPPP = "1"
UA_HEADER = {"User-Agent": H_USER_AGENT}
SORT_WEEK = dg_decode("3F163416200D3D0A0F3E2D0122")      # vod_hits_week
PLATFORM = dg_decode("082900161828082D16061A2B003D0F1D1E")  # APP_PLATFORM_ANDROID_TV
CUSTOM_PARSERS = {
    "qq": {
        "name": "腾讯视频(自定义解析)",
        "apis": ["https://yulu-parse.app.workbuddy.host/?url="],
        "match": ("v.qq.com", "v.qq.com/x/cover", "v.qq.com/x/film"),
    },
    "qiyi": {
        "name": "爱奇艺(自定义解析)",
        "apis": [
            "http://sspa8.top:8100/api/?key=250612&url=",
            "https://kalbim.xatut.top/kalbim2025/781718/play/video_player.php?url=",
            "https://yparse.ik9.cc/index.php?url=",
        ],
        "match": ("iqiyi.com", "iqiyi.com/v_"),
    },
    "youku": {
        "name": "优酷(自定义解析)",
        "apis": ["http://sspa8.top:8100/api/?key=250612&url="],
        "match": ("youku.com", "v.youku.com"),
    },
    "mgtv": {
        "name": "芒果TV(自定义解析)",
        "apis": ["http://sspa8.top:8100/api/?key=250612&url="],
        "match": ("mgtv.com", "www.mgtv.com"),
    },
}

def _custom_parser_urls(vid):
    ""
    for key, cfg in CUSTOM_PARSERS.items():
        host_match = any(m in vid for m in cfg["match"])
        if host_match:
            return [api + vid for api in cfg["apis"]]
    return []

CAT_MAP = {
    "movie": 8, "tv": 9, "variety": 10, "anime": 11, "short": 12, "live": 63,
}
CAT_NAMES = {
    "movie": "电影", "tv": "电视剧", "variety": "综艺", "anime": "动漫",
    "short": "短剧", "live": "直播",
}
CAT_FILTERS = {
    "movie": ["type", "lang", "region", "year"],
    "tv": ["type", "lang", "region", "year"],
    "variety": ["lang", "region", "year"],
    "anime": ["type", "lang", "region", "year"],
    "short": ["lang", "region", "year"],
    "live": [],
}
LIVE_GROUPS = [
    {"name": "CCTV", "vod_id": 154843},
    {"name": "地方频道", "vod_id": 155121},
    {"name": "少儿频道", "vod_id": 155106},
    {"name": "体育频道", "vod_id": 155017},
]
FLAG2NAME = {
    "newxfyun": "新咕噜4K",       # pid=38 boot: 新咕噜4K
    "xfyun": "咕噜4K",            # pid=27 boot: 咕噜4K
    "pylg": "橘汁TOS",            # pid=39 boot: 橘汁TOS
    "tos-cn-": "橘汁TOS4K",       # pid=43 boot: 橘汁TOS4K
    "JD4K": "鲸澜4K",             # pid=32 boot: 鲸澜解析
    "CO4K": "咖啡4K",             # pid=23 boot: 咖啡4K
    "covip": "咖啡",              # pid=22 boot: 咖啡, APP显示"咖啡" ✓截图
    "rose": "玫瑰4K",             # pid=23 boot: 咖啡4K (同解析器不同线路组)
    "NBY": "蚂蚁",                # pid=25 boot: 蚂蚁, APP显示"蚂蚁" ✓截图
    "qsvip": "旋风VIP",           # pid=26 boot: 熊出没
    "qingshan": "青山资源",       # pid=26 boot: 熊出没
    
    "jplink": "金牌极速",         # pid=30 boot: 旋风金牌
    "qiyi": "爱奇艺",
    "qq": "腾讯视频",
    "youku": "优酷",
    "mgtv": "芒果TV",
    "bilibili": "B站",
    "dyttm3u8": "电影天堂",
    "bfzym3u8": "暴风",           # APP截图"暴风", boot: 暴风去广告(pid=34)
    "lzm3u8": "量子",             # APP截图"量子", boot: 量子去广告(pid=33)
    "ffm3u8": "非凡",             # APP截图"非凡", boot: 非凡去广告(pid=35)
}

def _extract_cover(f66_item_inner):
    ""
    import re as _re
    for field_id in (6, 7):
        for sf in f66_item_inner:
            if sf.field == field_id and sf.wire == 2:
                raw = sf.get_as_bytes()
                m = _re.match(rb'https?://[^\x00-\x1f<>"\']+', raw)
                if m:
                    url = m.group(0).decode("utf-8", "replace")
                    idx = 0
                    for i, b in enumerate(url):
                        if ord(b) < 32:
                            idx = i
                            break
                    if idx:
                        url = url[:idx]
                    if url.startswith("http"):
                        return url
    return ""
APP_VERSION = "2.3.0"

PREFIX2PARSER = (
    ("CO4K_", 23),      # 咖啡4K
    ("rose_", 23),      # 咖啡4K
    ("NBY-", 25),       # 蚂蚁
    ("qsvip-", 26),     # 熊出没
    ("qingshan-", 26),  # 熊出没
    ("JP-", 30),        # 旋风金牌
    ("xfy-", 38),       # 新咕噜4K
    ("JD-", 32),        # 鲸宝4K → 官方 pid=32 鲸澜解析
    ("covip_", 22),     # 咖啡海外 → 官方 pid=22 咖啡
    ("tos-cn-", 43),    # 橘汁TOS4K
    ("v0", 39),         # 橘汁TOS（pylg 裸 token 形如 v03...）
)
PARSER_FALLBACK_IDS = (23, 25, 26, 38, 39, 43, 22, 21, 30, 28)

FLAG2PARSER = {
    "咕噜4K": 38, "咕噜4K二线": 27,
    "橘汁TOS": 39, "橘汁TOS4K": 43,
    "鲸澜4K": 32, "鲸澜": 32,
    "咖啡4K超清": 23, "玫瑰4K": 23,
    "咖啡": 22,
    "金牌极速": 30, "青山资源": 26,
    "蚂蚁资源": 25,
    "旋风VIP": 26,
    "newxfyun": 38, "xfyun": 27,
    "pylg": 39, "tos-cn-": 43,
    "JD4K": 32,
    "CO4K": 23, "covip": 22, "rose": 23,
    "jplink": 30, "qingshan": 26,
    "NBY": 25,
    "qsvip": 26,
}

def _parser_id(tok):
    ""
    if not tok:
        return None
    for prefix, pid in PREFIX2PARSER:
        if tok.startswith(prefix):
            return pid
    return None

def _can_play(tok):
    ""
    if not tok:
        return False
    if tok.startswith("http"):
        return True
    return _parser_id(tok) is not None

class GuluCrypto:
    def __init__(self, base_url=DEFAULT_BASE_URL):
        self.base_url = base_url
        self.device_id = os.urandom(8).hex()
        self.session_key = None
        self.session_str = None
        self.booted = False
        self.parsers = {}
        self.key2display = {}  # f75.f1 key → APP 显示主名（boot f4 sf2）
        self.key2alias = {}   # f75.f1 key → APP 显示副标题/别名（boot f4 sf4）
        self.key2online = {}   # f75.f1 key → 是否在线（sf5，1=在线/4=需权限）
        self.display2key = {}  # APP 显示名 → f75.f1 key（反向映射）

    def handshake(self):
        d, pub65 = ecdh_keypair()
        random32 = os.urandom(16).hex()
        cbc_key = random32.encode("utf-8")
        iv = os.urandom(16)
        inner = (PbEncoder().write_var(1, 1).write_var(2, 1).write_var(3, 1).to_bytes())
        body = (PbEncoder().write_bytes(1, pub65).write_str(2, APP_VERSION).write_bytes(3, inner).to_bytes())
        compressed = zlib.compress(body, 5)
        cipher = aes_cbc_encrypt(cbc_key, iv, compressed)
        b64 = base64.b64encode(iv + cipher)
        headers = {
            "Content-Type": H_CONTENT_TYPE, "User-Agent": H_USER_AGENT,
            "X-Player-Page-Protection": H_XPPP, "X-Handshake-Key": random32,
        }
        try:
            raw = _http_post(self.base_url, b64, headers)
        except Exception as e:
            print("[handshake] 错误:", e)
            return False
        resp = base64.b64decode(raw)
        if len(resp) < 32:
            return False
        rc = aes_cbc_decrypt(cbc_key, resp[:16], resp[16:])
        decom = zlib.decompress(rc)
        fields = decode(decom)
        peer = session = None
        for f in fields:
            if f.field == 1 and f.wire == 2:
                session = f.get_as_string()
            elif f.field == 2 and f.wire == 2:
                peer = f.get_as_bytes()
        if not session or not peer or len(peer) < 65:
            return False
        shared = ecdh_shared(d, peer)
        k1 = hmac_sha256(session.encode("utf-8"), shared)
        k2 = hmac_sha256(k1, b"v2-session\x01")
        self.session_key = k2[:32]
        self.session_str = session
        return True

    def boot(self):
        ""
        if self.booted:
            return True
        if self.session_key is None:
            return False
        payload = PbEncoder().write_bytes(
            4, PbEncoder().write_str(2, APP_VERSION).to_bytes()).to_bytes()
        resp = self.call_api(1, 0, payload)
        if not resp:
            return False
        parsers = {}
        key2display = {}
        key2alias = {}  # f4 sf4 是线路副标题/别名（APP 某些地方显示的）
        key2online = {}
        display2key = {}
        for f in decode(resp):
            if f.wire != 2:
                continue
            sub = f.get_as_bytes()
            if f.field == 7:
                try:
                    item = {}
                    for s in decode(sub):
                        if s.field == 1 and s.wire == 0:
                            item["id"] = s.get_as_long()
                        elif s.field == 2 and s.wire == 2:
                            item["name"] = s.get_as_string()
                        elif s.field == 3 and s.wire == 2:
                            item["api"] = s.get_as_string()
                        elif s.field == 10 and s.wire == 2:
                            item["param"] = s.get_as_string()
                    if item.get("id") and item.get("api"):
                        parsers[int(item["id"])] = item
                except Exception:
                    pass
            elif f.field == 4:
                try:
                    sf = {}
                    for s in decode(sub):
                        if s.wire == 0: sf[s.field] = s.get_as_long()
                        elif s.wire == 2: sf[s.field] = s.get_as_string()
                    key = sf.get(3, "")
                    disp = sf.get(2, "")
                    alias = sf.get(4, "")
                    online = sf.get(5, 1)
                    if key and disp:
                        key2display[key] = disp
                        key2alias[key] = alias
                        key2online[key] = online
                        display2key[disp] = key
                except Exception:
                    pass
        if parsers:
            self.parsers = parsers
        if key2display:
            self.key2display = key2display
            self.key2alias = key2alias
            self.key2online = key2online
            self.display2key = display2key
            _OVERRIDE = {
                "pylg": "橘汁TOS",       # boot 原始: 橘汁字节
                "NBY": "蚂蚁",           # boot 原始: 小蚂蚁
                "qsvip": "旋风VIP",       # boot 原始: 青山-神话
                "mgtv": "芒果TV",         # boot 原始: 芒果tv（大小写）
                "dyttm3u8": "电影天堂",   # boot 原始: 天堂
                "jplink": "金牌极速",     # boot 原始: 咕噜金牌
                "zydj": "旋风红果",       # boot 原始: 旋风红果
                "JD4K": "鲸宝4K",         # boot 原始: 鲸宝4K ✅
                "rose": "玫瑰4K",         # boot 原始: 咖啡 ❌ 实际是玫瑰4K
                "tocyyds": "咕噜4K-2",   # boot 原始: TOS4K（英文难看），副标题=咕噜4K-2
                "KZNB": "橘汁口子",       # boot 原始: 橘汁口子 ✅ 已是中文
                "newxfyun": "新咕噜4K",  # boot 原始: 新咕噜4K ✅ 已是中文
                "cctv": "CCTV直播",       # boot 原始: CCTV直播 ✅
                "zhibo": "直播（地方卫视+其他）",  # boot 原始 ✅
                "zhibo2": "地方卫视合集",  # boot 原始 ✅
                "beiyong": "直播备用线路",  # boot 原始 ✅
                "qiyi": "爱奇艺",          # boot 原始 ✅
                "qq": "腾讯",              # boot 原始 ✅
                "youku": "优酷",            # boot 原始 ✅
                "bilibili": "B站",          # boot 原始 ✅
            }
            for k, v in _OVERRIDE.items():
                if k in self.key2display:
                    old_disp = self.key2display.get(k)
                    if old_disp in self.display2key:
                        del self.display2key[old_disp]
                    self.key2display[k] = v
                    self.display2key[v] = k
        self.booted = True
        return True

    def call_api(self, cmd, sub, data):
        if self.session_key is None:
            return None
        ts = int(time.time() * 1000)
        req = (PbEncoder()
               .write_var(1, ts).write_var(2, cmd).write_var(3, sub)
               .write_str(4, self.device_id).write_bytes(5, b"")
               .write_bytes(6, data if data else b"").write_var(7, ts).to_bytes())
        nonce = os.urandom(12)
        comp = _deflate_raw(req, 6)
        full = nonce + aes_gcm_encrypt(self.session_key, nonce, comp)
        body = PbEncoder().write_var(1, ts).write_bytes(2, full).to_bytes()
        headers = {
            "Content-Type": H_CONTENT_TYPE, "User-Agent": H_USER_AGENT,
            "X-Player-Page-Protection": H_XPPP, "X-Session-Id": self.session_str,
        }
        try:
            raw = _http_post(self.base_url, body, headers)
        except Exception:
            return None
        try:
            enc = None
            for f in decode(raw):
                if f.field == 2 and f.wire == 2:
                    enc = f.get_as_bytes()
            if not enc or len(enc) < 28:
                return None
            rc = aes_gcm_decrypt(self.session_key, enc[:12], enc[12:])
            decom = _inflate(rc)
            for f in decode(decom):
                if f.field == 4 and f.wire == 2:
                    return f.get_as_bytes()
            return None
        except Exception:
            return None

    def parser_base(self, pid):
        item = self.parsers.get(pid)
        if not item:
            return ""
        api = (item.get("api") or "").strip()
        if not api:
            return ""
        param = (item.get("param") or "url").strip() or "url"
        if api.endswith("="):
            return api
        sep = "&" if "?" in api else "?"
        return api + sep + param + "="

    def _parse_via(self, pid, vid):
        base = self.parser_base(pid)
        if not base:
            return ""
        try:
            data = json.loads(_http_get(base + vid, UA_HEADER))
        except Exception:
            return ""
        if not isinstance(data, dict):
            return ""
        for k in ("url", "main_url", "play_url"):
            real = data.get(k)
            if isinstance(real, str) and real.startswith("http"):
                return real
        return ""

    def _parse_custom(self, api_url):
        ""
        try:
            data = json.loads(_http_get(api_url, UA_HEADER, timeout=15))
        except Exception:
            return ""
        if not isinstance(data, dict):
            return ""
        for k in ("url", "main_url", "play_url", "playurl", "playUrl", "src"):
            real = data.get(k)
            if isinstance(real, str) and real.startswith("http") and (".m3u8" in real or ".mp4" in real or ".flv" in real):
                return real
        return ""

    def resolve_play(self, flag, vid):
        if not self.parsers:
            self.boot()

        if isinstance(vid, str) and "$" in vid:
            vid = vid.split("$", 1)[1]

        pid_by_tok = _parser_id(vid)
        if pid_by_tok:
            real = self._parse_via(pid_by_tok, vid)
            if real:
                return {"parse": 0, "url": _fix_quality(real), "header": UA_HEADER, "from": "parser"}
            if vid.startswith("http") and re.search(r"\.(m3u8|mp4|flv|mkv|php)(\?|$)", vid, re.I):
                return {"parse": 0, "url": _fix_quality(vid), "header": UA_HEADER, "from": "fallback_direct"}
            return {"parse": 0, "url": "", "header": UA_HEADER, "msg": "Parse Failed (可能是机房IP白名单，手机端可播)"}

        if vid.startswith("http"):
            if re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", vid, re.I):
                return {"parse": 0, "url": _fix_quality(vid), "header": UA_HEADER}
            api_urls = _custom_parser_urls(vid)
            for api_url in api_urls:
                real = self._parse_custom(api_url)
                if real:
                    return {"parse": 0, "url": _fix_quality(real), "header": UA_HEADER, "from": "custom"}
            return {"parse": 0, "url": "", "header": UA_HEADER, "msg": "无解析途径"}

        raw_key = self.display2key.get(str(flag or "").strip(), str(flag or "").strip())
        pid_by_flag = _parser_id(raw_key + "_")  # 给 key 加下划线凑成前缀
        if pid_by_flag:
            real = self._parse_via(pid_by_flag, vid)
            if real:
                return {"parse": 0, "url": _fix_quality(real), "header": UA_HEADER, "from": "parser_by_flag"}
            return {"parse": 0, "url": "", "header": UA_HEADER, "msg": "Parse Failed"}

        return {"parse": 0, "url": "", "header": UA_HEADER, "msg": "Unknown Prefix"}

def _fix_quality(s):
    import re
    s = re.sub(r"/\d{3,4}k[bB]?/", "/2000k/", s)
    s = re.sub(r"index_\d+k", "index_2000k", s)
    s = re.sub(r"/720[pP]/", "/1080p/", s)
    return s

def parse_detail(resp, key2display=None):
    out = {"name": None, "content": "", "type": [], "actors": [], "sources": [], "pic": "", "year": 0, "score": 0.0}
    name_map = key2display or FLAG2NAME
    for f in decode(resp):
        if f.field == 5 and f.wire == 2:
            out["name"] = f.get_as_string()
        elif f.field in (21, 71) and f.wire == 2:
            content = f.get_as_string()
            if content and len(content) > len(out.get("content", "")):
                out["content"] = content
        elif f.field == 13 and f.wire == 2:
            out["pic"] = f.get_as_string()
        elif f.field == 55 and f.wire == 0:
            out["year"] = f.value
        elif f.field in (52, 81) and f.wire == 5:
            try:
                import struct
                out["score"] = struct.unpack("<f", f.value)[0]
            except Exception:
                pass
        elif f.field == 12 and f.wire == 2:
            out["type"].append(f.get_as_string())
        elif f.field == 17 and f.wire == 2:
            out["actors"].append(f.get_as_string())
        elif f.field == 75 and f.wire == 2:
            src = decode(f.get_as_bytes())
            sname = None  # f75.f1 = 线路组 key（newxfyun/pylg/CO4K...）
            eps = []
            for s in src:
                if s.field == 1 and s.wire == 2:
                    sname = s.get_as_string()
                elif s.field == 2 and s.wire == 2:
                    ep = decode(s.get_as_bytes())
                    e = {"title": None, "url": None}
                    for x in ep:
                        if x.field == 3 and x.wire == 2:
                            e["url"] = x.get_as_string()
                        elif x.field == 4 and x.wire == 2:
                            e["title"] = x.get_as_string()
                    if e["url"]:
                        eps.append(e)
            if sname and eps:
                display_name = name_map.get(sname, sname)
                out["sources"].append({"name": display_name, "key": sname, "episodes": eps})
    return out

def parse_live_channels(resp):
    ""
    if not resp:
        return []
    url_template = ""
    for f in decode(resp):
        if f.wire != 2:
            continue
        raw = f.get_as_bytes()
        import re as _re
        m = _re.search(rb'http://[^\x00-\x1f<>"\']+?live\.php[^\x00-\x1f<>"\']+', raw)
        if m:
            url_template = m.group(0).decode("utf-8", "replace")
            break
    if url_template:
        qidx = url_template.find("?")
        if qidx >= 0:
            qs = url_template[qidx+1:]
            parts = []
            for p in qs.split("&"):
                if p.startswith("token="):
                    parts.append(p)
                elif p.startswith("i="):
                    pass
            url_template = url_template[:qidx+1] + "&".join(parts) + "&i="

    groups = []
    for f in decode(resp):
        if f.field != 75 or f.wire != 2:
            continue
        try:
            inner = decode(f.get_as_bytes())
        except Exception:
            continue
        group_name = ""
        channels = []
        for sf in inner:
            if sf.field == 1 and sf.wire == 2:
                group_name = sf.get_as_string()
            elif sf.field == 2 and sf.wire == 2:
                try:
                    ch_inner = decode(sf.get_as_bytes())
                except Exception:
                    continue
                idx = 0
                name = ""
                for ch in ch_inner:
                    if ch.field == 1 and ch.wire == 0:
                        idx = ch.value
                    elif ch.field == 4 and ch.wire == 2:
                        name = ch.get_as_string()
                if name:
                    channels.append({"name": name, "idx": idx})
        if channels:
            groups.append({"group": group_name or "直播", "channels": channels})

    if url_template and groups:
        for g in groups:
            for ch in g["channels"]:
                ch["url"] = url_template + str(ch["idx"])
    return groups

def parse_page_info(resp):
    ""
    page_size = total = pages = 0
    try:
        for f in decode(resp):
            if f.wire != 0:
                continue
            if f.field == 2:  # page_size
                page_size = f.value
            elif f.field == 12:  # 总条数
                total = f.value
            elif f.field == 15:  # 总页数
                pages = f.value
    except Exception:
        pass
    return page_size, total, pages

def parse_vod_items(resp):
    ""
    if not resp:
        return []
    items = []
    seen_ids = set()
    for f in decode(resp):
        if f.wire != 2:
            continue
        if f.field not in (1, 66):
            continue
        try:
            inner = f.get_as_bytes()
            has_name = False
            inner_fields = []  # 保存原始 decode 结果，后面用 _extract_cover 需要
            inner_dict = {}
            try:
                inner_fields = list(decode(inner))
                for sf in inner_fields:
                    if sf.field == 3 and sf.wire == 2:
                        has_name = True
                        inner_dict["name"] = sf.get_as_string()
                    elif sf.field == 1 and sf.wire == 0:
                        inner_dict["id"] = sf.get_as_long()
                    elif sf.field == 2 and sf.wire == 0:
                        inner_dict["year"] = sf.get_as_long()
                    elif sf.field == 4 and sf.wire == 0:
                        inner_dict["status"] = sf.get_as_long()
                    elif sf.field == 16 and sf.wire == 2:
                        inner_dict["region"] = sf.get_as_string()
                    elif sf.field == 17 and sf.wire == 2:
                        inner_dict.setdefault("types", []).append(sf.get_as_string())
                    elif sf.field == 22 and sf.wire == 0:
                        inner_dict["hits"] = sf.get_as_long()
                    elif sf.field == 23 and sf.wire == 0:
                        inner_dict["hits_day"] = sf.get_as_long()
                    elif sf.field == 24 and sf.wire == 0:
                        inner_dict["hits_week"] = sf.get_as_long()
                    elif sf.field == 25 and sf.wire == 0:
                        inner_dict["hits_month"] = sf.get_as_long()
                    elif sf.field == 18 and sf.wire == 2:
                        inner_dict["time_str"] = sf.get_as_string()
            except Exception:
                pass
            if not has_name or "name" not in inner_dict:
                continue
            inner_dict["pic"] = _extract_cover(inner_fields)
            vid = inner_dict.get("id")
            if vid and vid in seen_ids:
                continue
            if vid:
                seen_ids.add(vid)
            items.append(inner_dict)
        except Exception:
            continue
    return items

def parse_page_info(resp):
    ""
    if not resp:
        return (0, 0, 0)
    page_size = total = pages = 0
    for f in decode(resp):
        if f.wire != 0:
            continue
        if f.field == 2:
            page_size = f.value
        elif f.field == 12:
            total = f.value
        elif f.field == 15:
            pages = f.value
    return (page_size, total, pages)

def _safe_region_match(tag, allow_list):
    ""
    if not allow_list:
        return True
    if not tag:
        return False
    norm = tag.replace(" ", "").replace("/", "")
    for want in allow_list:
        if want in norm or norm in want:
            return True
    return False

def _filter_items(items, extend, cat_key):
    ""
    if not extend or not isinstance(extend, dict):
        return items
    filters = CAT_FILTERS.get(cat_key, [])

    def _in(val, want):
        if want is None or want == "" or want == "全部":
            return True
        if isinstance(want, str):
            want = [want]
        return val in want

    filtered = items
    if "year" in filters:
        y = extend.get("year")
        if y and y != "全部":
            want = [int(y)] if str(y).isdigit() else [str(y)]
            filtered = [i for i in filtered if _in(str(i.get("year", "")), want) or _in(i.get("year", 0), want)]
    if "region" in filters:
        r = extend.get("region")
        if r and r != "全部":
            want = [r] if isinstance(r, str) else list(r)
            filtered = [i for i in filtered if _safe_region_match(i.get("region", ""), want)]
    if "status" in filters:
        s = extend.get("status")
        if s and s != "全部":
            want_val = 1 if ("完结" in str(s)) or s in ("1", 1) else 2
            filtered = [i for i in filtered if i.get("status") == want_val]
    if "type" in filters:
        t = extend.get("type")
        if t and t != "全部":
            want = [t] if isinstance(t, str) else list(t)
            filtered = [i for i in filtered if any(w in (i.get("types") or []) for w in want)]
    return filtered

def _sort_items(items, sort_key):
    ""
    if not sort_key:
        sort_key = "vod_hits_week"
    k = sort_key.strip().lower() if isinstance(sort_key, str) else ""
    def _safe_get(d, key, default=0):
        v = d.get(key, default)
        return v if v is not None else default

    if k in ("vod_hits_day",):
        items.sort(key=lambda x: _safe_get(x, "hits_day"), reverse=True)
    elif k in ("vod_hits_month",):
        items.sort(key=lambda x: _safe_get(x, "hits_month"), reverse=True)
    elif k in ("vod_hits_week", "最热"):
        items.sort(key=lambda x: _safe_get(x, "hits_week") or _safe_get(x, "hits"), reverse=True)
    elif k in ("vod_time", "最新"):
        def _time_key(it):
            t = it.get("time_str") or ""
            if t:
                return t.replace("-", "")
            return str(it.get("year", 0))
        items.sort(key=_time_key, reverse=True)
    else:  # vod_score 或其他：没有评分字段，降级为最热
        items.sort(key=lambda x: _safe_get(x, "hits_week") or _safe_get(x, "hits"), reverse=True)
    return items

import re

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def fetch(self, url, headers=None, timeout=15, **kwargs):
            import urllib.request
            req = urllib.request.Request(url, headers=headers or {})
            return urllib.request.urlopen(req, timeout=timeout)

        def post(self, url, headers=None, data=None, timeout=15, **kwargs):
            import urllib.request
            body = data.encode("utf-8") if isinstance(data, str) else (data or b"")
            req = urllib.request.Request(url, data=body, headers=headers or {})
            return urllib.request.urlopen(req, timeout=timeout)

class Spider(BaseSpider):
    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.c = GuluCrypto()
        self.host = DEFAULT_BASE_URL
        self._live_cache = {}
        self._cat_cache = {}

    def getName(self):
        return "咕噜咕噜 gulu"

    def getDependence(self):
        return []

    def init(self, extend=""):
        return ""

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url), re.I))

    def manualVideoCheck(self):
        return True

    def action(self, action):
        return None

    def destroy(self):
        return None

    def liveContent(self, url):
        ""
        try:
            if not self._ensure():
                return {"list": []}
            lives = []
            for grp in LIVE_GROUPS:
                vod_id = grp["vod_id"]
                detail_resp = self._live_cache.get(vod_id)
                now = time.time()
                if detail_resp and now - detail_resp["ts"] < 300:
                    resp = detail_resp["detail"]
                else:
                    enc = PbEncoder().write_var(1, vod_id).write_str(4, PLATFORM).write_var(5, 0).to_bytes()
                    resp = self.c.call_api(3, 62, enc)
                    if resp:
                        self._live_cache[vod_id] = {"detail": resp, "ts": now}
                if not resp:
                    continue
                groups = parse_live_channels(resp)
                if not groups:
                    continue
                channels = []
                main_group = None
                for g in groups:
                    if g.get("group") not in ("beiyong", "备用"):
                        main_group = g
                        break
                if not main_group:
                    main_group = groups[0]
                for ch in main_group["channels"]:
                    proxy_url = (f"http://localhost:9978/proxy?do=py&type=live"
                                 f"&pid=live_{vod_id}_{ch['idx']}")
                    channels.append({"name": ch["name"], "urls": [proxy_url]})
                if channels:
                    lives.append({"name": grp["name"], "channels": channels})
            return {"lives": lives}
        except Exception as e:
            self.log("liveContent 失败 %s" % e)
            return {"list": []}

    def localProxy(self, param):
        ""
        try:
            pid = ""
            if isinstance(param, dict):
                pid = str(param.get("pid") or "")
            elif isinstance(param, str):
                if "pid=" in param:
                    pid = param.split("pid=")[-1].split("&")[0]
                elif param.startswith("live_"):
                    pid = param
            pid = urllib.parse.unquote(pid)
            if not pid.startswith("live_"):
                return [404, "text/plain", "Unknown"]
            parts = pid.split("_")
            if len(parts) < 3:
                return [400, "text/plain", "Bad pid"]
            vod_id = int(parts[1])
            channel_idx = int(parts[2])
            if not self._ensure():
                return [502, "text/plain", "No Session"]
            cached = self._live_cache.get(vod_id)
            now = time.time()
            if cached and now - cached["ts"] < 300:
                resp = cached["detail"]
            else:
                enc = PbEncoder().write_var(1, vod_id).write_str(4, PLATFORM).write_var(5, 0).to_bytes()
                resp = self.c.call_api(3, 62, enc)
                if resp:
                    self._live_cache[vod_id] = {"detail": resp, "ts": now}
            if not resp:
                return [502, "text/plain", "No Detail"]
            groups = parse_live_channels(resp)
            target = None
            for g in groups:
                for ch in g["channels"]:
                    if ch.get("idx") == channel_idx and ch.get("url"):
                        target = ch
                        break
                if target:
                    break
            if not target:
                return [404, "text/plain", "Channel Not Found"]
            return [200, "application/vnd.apple.mpegurl", {
                "type": "stream", "url": target["url"], "header": UA_HEADER, "after": None,
            }, None]
        except Exception as e:
            self.log("localProxy 异常 %s" % e)
            return [500, "text/plain", str(e)]

    def log(self, msg):
        try:
            print("[gulu] " + str(msg))
        except Exception:
            pass

    def _ensure(self):
        ""
        try:
            if not getattr(self.c, "session_key", None):
                if not self.c.handshake():
                    return False
            if not getattr(self.c, "booted", False):
                self.c.boot()
            return bool(self.c.session_key)
        except Exception as e:
            self.log("握手失败 %s" % e)
            return False

    def homeContent(self, filter=False):
        try:
            self._ensure()
        except Exception:
            pass
        classes = [{"type_id": k, "type_name": CAT_NAMES.get(k, k)} for k in CAT_MAP]
        return {"class": classes}

    def homeVideoContent(self):
        ""
        vods = []
        try:
            if self._ensure():
                req = (PbEncoder().write_var(1, 9).write_var(2, 1)
                       .write_bytes(5, PbEncoder().write_var(1, 1).write_var(2, 0)
                                    .write_str(3, SORT_WEEK).to_bytes()).to_bytes())
                items = parse_vod_items(self.c.call_api(3, 66, req))
                vods = [{"vod_id": str(v["id"]), "vod_name": v["name"],
                         "vod_pic": v.get("pic", ""), "vod_year": v.get("year", ""),
                         "vod_hits": v.get("hits", 0)} for v in items[:30]]
        except Exception as e:
            self.log("首页推荐失败 %s" % e)
        return {"list": vods}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        cat_id = CAT_MAP.get(str(tid))
        if cat_id is None:
            try:
                num_tid = int(tid)
                for k, v in CAT_MAP.items():
                    if v == num_tid:
                        cat_id = v
                        break
            except (ValueError, TypeError):
                pass
        if cat_id is None:
            return {"list": [], "page": pg, "pagecount": 0, "limit": 0, "total": 0}

        try:
            if not self._ensure():
                raise Exception("握手未完成")

            enc = PbEncoder().write_var(1, cat_id).write_var(2, pg)
            enc.write_bytes(5, PbEncoder().write_var(1, 1).write_var(2, 0)
                            .write_str(3, SORT_WEEK).to_bytes())
            resp = self.c.call_api(3, 66, enc.to_bytes())
            items = parse_vod_items(resp)
            page_size, total, pages = parse_page_info(resp) if resp else (0, 0, 0)

        except Exception as e:
            self.log("分类失败 %s" % e)
            items = []
            total = pages = page_size = 0

        vods = [{"vod_id": str(v.get("id", "")), "vod_name": v.get("name", ""),
                 "vod_pic": v.get("pic", ""), "vod_year": v.get("year", ""),
                 "vod_remarks": v.get("region", ""),
                 "vod_hits": v.get("hits", 0)} for v in items]
        if page_size <= 0:
            page_size = 21
        if pages <= 0:
            pages = pg if vods else 0
        return {"list": vods, "page": pg, "pagecount": pages,
                "limit": page_size, "total": total}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            vid = int(vid)
        except Exception:
            pass
        from_list, url_list = [], []
        d = {}
        try:
            if self._ensure():
                req = PbEncoder().write_var(1, vid).write_str(4, PLATFORM).write_var(5, 0).to_bytes()
                resp = self.c.call_api(3, 62, req)
                d = parse_detail(resp, key2display=self.c.key2display) if resp else {}
                for src in d.get("sources", []):
                    eps_all = src.get("episodes") or []
                    if not eps_all:
                        continue
                    if not _can_play(eps_all[0].get("url", "")):
                        continue
                    display_flag = src.get("name") or src.get("key", "")
                    eps = ["%s$%s" % (ep.get("title") or "正片", ep["url"])
                           for ep in eps_all]
                    if display_flag in from_list:
                        url_list[from_list.index(display_flag)] += "#" + "#".join(eps)
                    else:
                        from_list.append(display_flag)
                        url_list.append("#".join(eps))
        except Exception as e:
            self.log("详情失败 %s" % e)
        vod = {
            "vod_id": str(vid),
            "vod_name": d.get("name") or "",
            "vod_pic": d.get("pic", ""),
            "vod_year": d.get("year", 0),
            "vod_score": d.get("score", 0),
            "type_name": " / ".join(d.get("type") or []),
            "vod_class": " / ".join(d.get("type") or []),
            "vod_actor": " / ".join((d.get("actors") or [])[:10]),
            "vod_content": d.get("content", ""),
            "vod_remarks": d.get("remarks", ""),
            "vod_play_from": "$$$".join(from_list),
            "vod_play_url": "$$$".join(url_list),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        items = []
        try:
            if self._ensure():
                req = (PbEncoder().write_str(1, key)
                       .write_bytes(5, PbEncoder().write_var(1, 1).write_var(2, 0)
                                    .write_str(3, SORT_WEEK).to_bytes()).to_bytes())
                items = parse_vod_items(self.c.call_api(3, 61, req))
                if not items:
                    time.sleep(1.2)
                    items = parse_vod_items(self.c.call_api(3, 61, req))
        except Exception as e:
            self.log("搜索失败 %s" % e)
        vods = [{"vod_id": str(v["id"]), "vod_name": v["name"],
                 "vod_pic": v.get("pic", "")} for v in items]
        total = len(vods)
        return {"list": vods, "page": pg, "pagecount": max(pg if vods else 0, 1),
                "limit": max(total, 12), "total": total}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            self._ensure()
            r = self.c.resolve_play(flag, id)
            if isinstance(r, dict) and r.get("url"):
                real_url = r["url"]
                if "xfyvideo.online/m.php" in real_url:
                    r["url"] = _proxy_url(real_url)
                    r["from"] = "relay_proxy"
                return r
            if isinstance(r, dict):
                return r
            return {"parse": 0, "url": str(r), "header": {}}
        except Exception as e:
            self.log("播放解析失败 %s" % e)
            u = id if isinstance(id, str) and id.startswith("http") else ""
            return {"parse": 1 if u else 0, "url": u, "header": {}}

spider = Spider()