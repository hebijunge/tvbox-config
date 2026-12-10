# -*- coding: utf-8 -*-
# 帧屿嗅探 TVBox / AVBox spider（橘汁视频 + 影探线路 + 咕噜咕噜 三源合并版）
# 合并版 v5：
#   1) 4K 优先：所有源的线路按画质排序（4K/超高清 → 蓝光/1080 → 高清 → 其它），
#      画质高于“是否直链”，只让明确失效的线路沉底；换线时也先试 4K
#   2) 首页推荐只出点播：直播分类的推荐位与直播频道条目全部过滤，
#      直播仍保留在导航栏，点进「直播 / 咕噜·直播」时才真正请求
#   3) 默认线路之外，另把最高画质线路的首集一起预热，起播更快
#   4) 并入源详情偶发空结果时自动重试一次，仍失败用列表信息兜底，不出空白页
# 合并版 v4：
#   1) 咕噜咕噜并入：分类（咕噜·电影/剧集…带榜单筛选）、搜索、详情、直播；
#      接口连不上时自动隐藏且 2 分钟内不再重试，不影响主源
#   2) 下架修不了的线路：咕噜 旋风金牌/鲸宝4K/咕噜4K二线/爱壹帆（解析接口已 404 或超时）
#   3) 咕噜播放前先探测，坏链 1 秒左右自动切同集其它线路；解析出的地址缓存 60 秒
#   4) 首页推荐追加咕噜「今日热门 + 豆瓣Top250」榜单（后台取，不拖首页）
#   6) 并入片帝 / FoFo影院 / 稀饭动漫 / 四源4K（来自稀饭聚合，实测可用的四个），
#      分类、搜索、详情、播放全接入；坏链自动换同集其它线路，失败 3 次且从未
#      播通过的线路自动下架；播放地址后台预热，点播放时不用再等解析
#   7) extend 里 gl=0 关闭咕噜，yt=0 关闭影探，xf=0 关闭这四个源
# 修复加固版 v3（线路自适应）：
#   0) 播放前真机探测：被 403 / 过期 / IP 白名单挡住的线路自动跳过，
#      同集多条线路并发探路，谁先能拉流就用谁（点坏线路也能 1~3 秒出画面）；
#      线路成败记录落盘，下次打开把坏线路排到后面，网页线路垫底
# 修复加固版 v2：
#   1) 分类 id 对照真实服务端（20电影 21剧集 22综艺 23动漫 24短剧 25直播 26漫剧），
#      首页分类与推荐改由 /api/ex/v3/security/tag/list 动态生成，接口挂了才回落静态表
#   2) playerContent 解析失败时不再把 base64 串当播放地址返回；增加同集自动换线
#   3) 补全纯 Python AES 解密（无 pycryptodome 的盒子也能读首页/历史加密数据）
#   4) 请求带重试、gzip、可配置超时与域名；token/签名失效自动重登一次
#   5) 列表/详情/播放地址三级缓存，详情失败用列表缓存兜底，避免整页空白
#   6) 播放历史用本机账号，不再读别人的 username
import json
import re
import time
import base64
import os
import gzip
import string
import random
import hashlib
import hmac
import secrets
import zlib
import threading
import urllib.request
import urllib.parse
import urllib.error
import ssl

try:
    from base.spider import Spider as _Base
except Exception:
    class _Base:
        pass

# ---------------------------------------------------------------- 加密层
# AVBox 1.3.0 的 pip 只有 lxml/requests/pyquery，没有 pycryptodome。
# 能 import Crypto 就用（与原实现完全一致），否则用内置纯 Python 实现。
try:
    from Crypto.PublicKey import RSA as _CryptoRSA
    from Crypto.Cipher import PKCS1_v1_5 as _CryptoPKCS1
    from Crypto.Cipher import AES as _CryptoAES
    _HAVE_CRYPTO = True
except Exception:
    _HAVE_CRYPTO = False


def _pad(data, block=16):
    n = block - (len(data) % block)
    return data + bytes([n]) * n


try:
    _SSL_CTX = ssl._create_unverified_context()
except Exception:
    _SSL_CTX = None


def _unpad(data, block=16):
    if not data:
        return data
    n = data[-1]
    if 0 < n <= block and len(data) >= n:
        return data[:-n]
    return data


def _gf_tables():
    alog = [0] * 256
    log = [0] * 256
    x = 1
    for i in range(255):
        alog[i] = x
        log[x] = i
        h = ((x << 1) ^ (0x1B if (x & 0x80) else 0)) & 0xFF
        x = h ^ x
    return alog, log


def _mk_sbox():
    alog, log = _gf_tables()
    sbox = [0] * 256
    for i in range(256):
        s = 0 if i == 0 else alog[(255 - log[i]) % 255]
        r = s
        for _ in range(4):
            s = ((s << 1) | (s >> 7)) & 0xFF
            r ^= s
        sbox[i] = r ^ 0x63
    return sbox


_SBOX = _mk_sbox()
_INV_SBOX = [0] * 256
for _i, _s in enumerate(_SBOX):
    _INV_SBOX[_s] = _i


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1) & 0xFF


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


# 乘法查表，纯 Python 实现提速一个数量级（盒子 CPU 很弱）
_M2 = [_mul(i, 2) for i in range(256)]
_M3 = [_mul(i, 3) for i in range(256)]
_M9 = [_mul(i, 9) for i in range(256)]
_M11 = [_mul(i, 11) for i in range(256)]
_M13 = [_mul(i, 13) for i in range(256)]
_M14 = [_mul(i, 14) for i in range(256)]


def _key_expansion(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _add_round_key(state, w, rnd):
    for c in range(4):
        kw = w[4 * rnd + c]
        for r in range(4):
            state[r + 4 * c] ^= kw[r]


def _sub_bytes(state):
    for i in range(16):
        state[i] = _SBOX[state[i]]


def _inv_sub_bytes(state):
    for i in range(16):
        state[i] = _INV_SBOX[state[i]]


def _shift_rows(state):
    for r in range(1, 4):
        row = [state[r + 4 * c] for c in range(4)]
        for c in range(4):
            state[r + 4 * c] = row[(c + r) % 4]


def _inv_shift_rows(state):
    for r in range(1, 4):
        row = [state[r + 4 * c] for c in range(4)]
        for c in range(4):
            state[r + 4 * c] = row[(c - r) % 4]


def _mix_columns(state):
    for c in range(4):
        i = 4 * c
        a0, a1, a2, a3 = state[i], state[i + 1], state[i + 2], state[i + 3]
        state[i] = _M2[a0] ^ _M3[a1] ^ a2 ^ a3
        state[i + 1] = a0 ^ _M2[a1] ^ _M3[a2] ^ a3
        state[i + 2] = a0 ^ a1 ^ _M2[a2] ^ _M3[a3]
        state[i + 3] = _M3[a0] ^ a1 ^ a2 ^ _M2[a3]


def _inv_mix_columns(state):
    for c in range(4):
        i = 4 * c
        a0, a1, a2, a3 = state[i], state[i + 1], state[i + 2], state[i + 3]
        state[i] = _M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3]
        state[i + 1] = _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3]
        state[i + 2] = _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3]
        state[i + 3] = _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]


def _aes_encrypt_block(block, w, nr):
    state = list(block)
    _add_round_key(state, w, 0)
    for rnd in range(1, nr):
        _sub_bytes(state)
        _shift_rows(state)
        _mix_columns(state)
        _add_round_key(state, w, rnd)
    _sub_bytes(state)
    _shift_rows(state)
    _add_round_key(state, w, nr)
    return bytes(state)


def _aes_decrypt_block(block, w, nr):
    state = list(block)
    _add_round_key(state, w, nr)
    for rnd in range(nr - 1, 0, -1):
        _inv_shift_rows(state)
        _inv_sub_bytes(state)
        _add_round_key(state, w, rnd)
        _inv_mix_columns(state)
    _inv_shift_rows(state)
    _inv_sub_bytes(state)
    _add_round_key(state, w, 0)
    return bytes(state)


class _PureAES:
    MODE_ECB = 1
    MODE_CBC = 2

    @classmethod
    def new(cls, key, mode, iv=None):
        return cls(key, mode, iv)

    def __init__(self, key, mode, iv=None):
        if len(key) not in (16, 24, 32):
            raise ValueError('invalid AES key size')
        self.key = bytes(key)
        self.mode = mode
        self.iv = bytes(iv) if iv else b'\x00' * 16
        self._w, self._nr = _key_expansion(self.key)

    def encrypt(self, data):
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            if self.mode == _PureAES.MODE_CBC:
                blk = bytes(a ^ b for a, b in zip(blk, prev))
            enc = _aes_encrypt_block(blk, self._w, self._nr)
            out += enc
            prev = enc
        return bytes(out)

    def decrypt(self, data):
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            dec = _aes_decrypt_block(blk, self._w, self._nr)
            if self.mode == _PureAES.MODE_CBC:
                dec = bytes(a ^ b for a, b in zip(dec, prev))
                prev = blk
            out += dec
        return bytes(out)


def _der_read(buf, i):
    tag = buf[i]
    i += 1
    ln = buf[i]
    i += 1
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(buf[i:i + n], 'big')
        i += n
    return tag, buf[i:i + ln], i + ln


def _rsa_pub_from_der(der):
    """解析 DER：兼容 SubjectPublicKeyInfo 与裸 RSAPublicKey"""
    tag, seq, _ = _der_read(der, 0)
    if tag != 0x30:
        raise ValueError('bad rsa key')
    i = 0
    _, _, i = _der_read(seq, i)
    if i >= len(seq):
        raise ValueError('bad rsa key')
    t2, second, _ = _der_read(seq, i)
    if t2 == 0x03:
        _, rs, _ = _der_read(second[1:], 0)
    elif t2 == 0x30:
        rs = second
    else:
        raise ValueError('bad rsa key')
    j = 0
    _, nb, j = _der_read(rs, j)
    _, eb, _ = _der_read(rs, j)
    return int.from_bytes(nb, 'big'), int.from_bytes(eb, 'big')


class _PurePKCS1:
    def __init__(self, key):
        self.n, self.e = key

    def encrypt(self, msg):
        k = (self.n.bit_length() + 7) // 8
        if len(msg) > k - 11:
            raise ValueError('data too long for RSA')
        ps = bytearray()
        while len(ps) < k - len(msg) - 3:
            b = os.urandom(1)
            if b != b'\x00':
                ps += b
        em = b'\x00\x02' + bytes(ps) + b'\x00' + msg
        c = pow(int.from_bytes(em, 'big'), self.e, self.n)
        return c.to_bytes(k, 'big')


if _HAVE_CRYPTO:
    AES = _CryptoAES
    PKCS1_v1_5 = _CryptoPKCS1

    def _rsa_public(der_b64):
        return _CryptoPKCS1.new(_CryptoRSA.import_key(base64.b64decode(der_b64)))
else:
    AES = _PureAES
    PKCS1_v1_5 = _PurePKCS1

    def _rsa_public(der_b64):
        return _PurePKCS1(_rsa_pub_from_der(base64.b64decode(der_b64)))


# ---------------------------------------------------------------- 常量
PUB1_B64 = 'MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50pWFoBkgUqMpKOiW+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtYhTPPC9Hz16qY7rpD6m0d2vr09/UpWQ5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZSY/R8stwJoiitki3gwIDAQAB'
NATIVE_K = b'ed5fdsgucxumegqa'
SAFE = b'OC1A06E197EF10CF3F6058CA7A803B5E'
PW_SAFE = b'11GK2we32144LO&hilUITB)FMd1khdaF'
CERT_MD5 = '6457E81AF1F6D3BC229E33ED60F248A5'
CERT_SHA1 = '8350E6AAEC7A4D8A174377892B4364CFA2066B85'
PKG = 'com.exxammpea.a1'
VC = '3026'
HOST = 'https://gdsaj.hzhcbkj.cn'
UA = 'okhttp/3.12.1'
APP_NAME_ENC = '%E6%A9%98%E6%B1%81'

_e = base64.b64encode(AES.new(PW_SAFE, AES.MODE_ECB).encrypt(_pad(  # noqa: F821
    (CERT_MD5 + '######' + CERT_SHA1 + '~~~~~~' + PKG + '>>>+++' + VC).encode(), 16))).decode()
_e2 = base64.b64encode(_e.encode()).decode()
SAFECODE = (_e2[:16] + _e2[-16:]).upper()

# 真实分类对照（服务端 typeId1）：接口拿不到 tag 配置时用这张表
FALLBACK_CATS = [
    ('21', '剧集'), ('20', '电影'), ('22', '综艺'),
    ('23', '动漫'), ('24', '短剧'), ('26', '漫剧'), ('25', '直播'),
]

_VIDEO_EXT_RE = re.compile(
    r'(?i)^(?:https?:)?//.*\.(mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv|php|m3u)(\?.*)?$')
_HTML_RE = re.compile(r'(?i)^https?://.*\.(html?|shtml|jhtml)(\?.*)?$')
# 这些线路返回的是二次 token（网盘/直连 key），服务端换不出 http，排序直接沉底
_TOKEN_RE = re.compile(r'(?i)^(PAN\d?-|JD-|KZNB-|v0[0-9a-z]{2}aag|zijian_)')
# 媒体直链后缀：有这些后缀的才是真视频流
_MEDIA_RE = re.compile(r'(?i)\.(m3u8|m3u|mp4|flv|ts|mov|webm|mkv|avi|mp3|m4a|aac)(\?|$)')
# 这些站点的播放页是网页，必须交给客户端解析器（parse=1），当直链给播放器只会黑屏
_SITE_RE = re.compile(r'(?i)^https?://(v\.qq\.com|v\.youku\.com|www\.bilibili\.com|'
                      r'b23\.tv|www\.iqiyi\.com|www\.mgtv\.com|tv\.sohu\.com|'
                      r'www\.le\.com|film\.qq\.com|www\.pptv\.com|v\.kuaishou\.com|'
                      r'www\.douyin\.com|www\.bilibili\.tv)/')


def _q_rank(name):
    """线路画质分级（越小越靠前）：4K / 超高清 → 蓝光/1080 → 高清 → 其它"""
    n = str(name or '').upper()
    if '4K' in n or '超高清' in n or 'UHD' in n or '2160' in n:
        return 0
    if '蓝光' in n or '1080' in n or 'BD' in n or 'BBD' in n:
        return 1
    if '超清' in n or '720' in n:
        return 2
    return 3


def _ep_no(name):
    """从集名里取集号：'第01集'/'1'/'EP12' → 1/1/12；取不到返回 None"""
    mm = re.search(r'\d+', str(name or ''))
    return int(mm.group(0)) if mm else None


def _is_web(u):
    """判断是不是"网页播放页"（需要解析器），而不是能直接拉的视频流"""
    try:
        if not u or not u.startswith('http'):
            return False
        if _HTML_RE.match(u):
            return True
        if _MEDIA_RE.search(u):
            return False
        return bool(_SITE_RE.match(u))
    except Exception:
        return False


# ---------------------------------------------------------------- 磁盘缓存
_CACHE_NAME = 'zhenyu_spider_cache.json'
_DISK_LOCK = threading.Lock()
_WARM_LOCK = threading.Lock()


def _disk_path():
    cands = []
    try:
        import tempfile
        cands.append(os.path.join(tempfile.gettempdir(), _CACHE_NAME))
    except Exception:
        pass
    try:
        cands.append(os.path.join(os.getcwd(), _CACHE_NAME))
    except Exception:
        pass
    try:
        cands.append(os.path.join(os.path.expanduser('~'), _CACHE_NAME))
    except Exception:
        pass
    for p in cands:
        try:
            d = os.path.dirname(p) or '.'
            if os.access(d, os.W_OK):
                return p
        except Exception:
            continue
    return ''


_DISK_FILE = _disk_path()


def _disk_load():
    try:
        if not _DISK_FILE or not os.path.exists(_DISK_FILE):
            return {}
        with open(_DISK_FILE, 'r', encoding='utf-8') as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _disk_save(obj):
    if not _DISK_FILE or not isinstance(obj, dict):
        return
    with _DISK_LOCK:
        try:
            tmp = _DISK_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False)
            try:
                os.replace(tmp, _DISK_FILE)
            except Exception:
                os.remove(tmp)
        except Exception:
            pass


def _bg_later(delay, fn, *args):
    """错峰启动后台预热线程：几个源同时握手会互相抢带宽，把首屏拖慢"""
    def run():
        try:
            time.sleep(delay)
            fn(*args)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- protobuf 工具
def _varint(n):
    b = b''
    while True:
        x = n & 0x7f
        n >>= 7
        if n:
            b += bytes([x | 0x80])
        else:
            return b + bytes([x])


def _f(num, wire, payload):
    t = _varint((num << 3) | wire)
    if wire == 2:
        return t + _varint(len(payload)) + payload
    return t + payload


def _pb(buf):
    """protobuf 解析：字段号 > 15 时 tag 是多字节 varint，必须按 varint 读，
    否则整体错位（老版本源文件只能退化成字节扫描）。"""
    out = []
    i = 0
    n = len(buf)
    while i < n:
        tag = 0
        sh = 0
        while i < n:
            x = buf[i]
            i += 1
            tag |= (x & 0x7f) << sh
            sh += 7
            if not x & 0x80:
                break
        fn, wt = tag >> 3, tag & 7
        if fn == 0:
            break
        if wt == 0:
            v = 0
            sh = 0
            while i < n:
                x = buf[i]
                i += 1
                v |= (x & 0x7f) << sh
                sh += 7
                if not x & 0x80:
                    break
            out.append((fn, wt, v))
        elif wt == 2:
            ln = 0
            sh = 0
            while i < n:
                x = buf[i]
                i += 1
                ln |= (x & 0x7f) << sh
                sh += 7
                if not x & 0x80:
                    break
            out.append((fn, wt, buf[i:i + ln]))
            i += ln
        elif wt == 5:
            out.append((fn, wt, buf[i:i + 4]))
            i += 4
        elif wt == 1:
            out.append((fn, wt, buf[i:i + 8]))
            i += 8
        else:
            i += 1
    return out


def _first_int(fields, fn, default=None):
    for a, b, c in fields:
        if a == fn and b == 0:
            return c
    return default


def _first_bytes(fields, fn):
    for a, b, c in fields:
        if a == fn and b == 2:
            return c
    return None


def _all_bytes(fields, fn):
    return [c for a, b, c in fields if a == fn and b == 2]


def _txt(b):
    try:
        return b.decode('utf-8', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)
    except Exception:
        return ''


def _rnd(k):
    CH = string.ascii_letters + string.digits
    return ''.join(random.sample(list(CH), k - 1)) + '='


def _b64j(obj):
    return base64.b64encode(json.dumps(obj, separators=(',', ':')).encode()).decode()


def _pick_pic(blob):
    """海报字段里常常是 [{url...}] 的 protobuf 串，挑 https 优先"""
    cands = [_txt(x) for x in _all_bytes(_pb(blob), 1) + _all_bytes(_pb(blob), 2)]
    cands = [u for u in cands if u.startswith('http')]
    if not cands:
        return ''
    return next((u for u in cands if u.startswith('https')), cands[0])


# ---------------------------------------------------------------- Spider
# ===================== 影探补充线路（移植自影探本地并发代理） =====================
# 影探 CMS：api.php/app/{nav,search,video_detail}，同片可按片名检索；
# 网页线路解析口：fys / yjy，返回 {"code":200,"url":"https://baidu.con/<16位key>/<密文>"}
# 解密 = AES-CBC(key=前16位, iv=同key) + PKCS7（用本文件自带的 AES，无 Crypto 也能解）；
# 网盘线路：/d/file/<md5>/... → 取 md5 后 32 位拼 v.mp4 → 解析口换出云盘签名直链。
YT_CMS_HOSTS = ('http://cms.lyyytv.cn', 'http://cms.lyyytw.cn')
YT_PARSE = (('http://fys.lyyytv.cn/api/index?appid=10001&videoUrl=', 13),
            ('http://yjy.lyyytv.cn/api/index?appid=10001&videoUrl=', 9),
            ('http://fys.lyyytv.cn/api/index?appid=10001&videoUrl=', 7))
YT_NX_PARSE = (('http://4kzj.lyyytv.cn/api/index?appid=10001&videoUrl=', 10),
               ('http://fys.lyyytv.cn/api/index?appid=10001&videoUrl=', 16))
YT_UA = 'okhttp/4.12.0'
_YT_STATE = {'cms_ok': None, 'cms_at': 0.0, 'dead': {}, 'fail': {}}


def _fix_url(u):
    """地址里带中文时做 UTF-8 转码，否则播放器拼请求会直接报错"""
    try:
        return re.sub(r'[^\x00-\x7f]',
                      lambda mm: ''.join('%%%02X' % b
                                         for b in mm.group(0).encode('utf-8')),
                      u or '')
    except Exception:
        return u or ''


def _yt_resolve(body):
    """解析口响应 -> 真实地址（JSON 包裹 / baidu.con 密文 / 明文）"""
    try:
        cand = (body or '').strip()
        if cand.startswith('{'):
            d = json.loads(cand)
            v = d.get('data') if isinstance(d.get('data'), dict) else d
            cand = str(v.get('url') or v.get('playUrl') or v.get('link') or '')
        if cand.startswith('https://baidu.con/'):
            rest = cand[len('https://baidu.con/'):]
            if len(rest) <= 16:
                return ''
            key = rest[:16].encode('utf-8')
            plain = _unpad(AES.new(key, AES.MODE_CBC, key).decrypt(  # noqa: F821
                base64.b64decode(rest[16:])), 16)
            r = plain.decode('utf-8', 'replace').strip()
            return r if r.startswith('http') else ''
        return cand if cand.startswith('http') else ''
    except Exception:
        return ''


def _yt_http(url, timeout):
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': YT_UA, 'Accept-Encoding': 'identity'})
        with urllib.request.urlopen(req, timeout=timeout,
                                    context=_SSL_CTX) as r:
            return r.status, r.read().decode('utf-8', 'ignore')
    except Exception:
        return 0, ''


def _yt_parse(src, budget=10):
    """网页线路解析：级联解析口，命中第一个活口即返回直链"""
    src = _fix_url(src)
    if not src:
        return ''
    hit = _YT_STATE['fail'].get(src, 0)
    if hit > time.time():
        return ''
    deadline = time.time() + budget
    now = time.time()
    for i, (api, pid) in enumerate(YT_PARSE):
        left = deadline - time.time()
        if left <= 1:
            break
        if _YT_STATE['dead'].get(pid, 0) > now:
            continue
        target = '%s%s&parsesId=%d' % (
            api, urllib.parse.quote(src, safe="!'()*"), pid)
        st, body = _yt_http(target, timeout=min(8, left))
        s = body.lstrip()
        if st != 200 or not s:
            continue
        if s[:1] == '<':
            _YT_STATE['dead'][pid] = time.time() + 300
            continue
        got = _yt_resolve(body)
        if got and 'lyyyt' not in got:
            return _fix_url(got)
    if len(_YT_STATE['fail']) > 80:
        for k in list(_YT_STATE['fail'])[:40]:
            _YT_STATE['fail'].pop(k, None)
    _YT_STATE['fail'][src] = time.time() + 90
    return ''


def _yt_nx_src(url):
    """网盘线路原始地址 -> 换链用的标准形态"""
    mm = re.search(r'^(https?://[^/]+)/d/file/([0-9a-f]{32,34})/', url or '', re.I)
    if not mm:
        return ''
    host = mm.group(1).replace('lyyytw.cn', 'lyyytv.cn')
    return '%s/d/file/%s/v.mp4' % (host, mm.group(2)[-32:])


def _yt_nx(src, budget=10):
    """网盘线路换链：4kzj(10) 主力，fys(16) 备用；失败冷却 60 秒防止被限流"""
    if not src:
        return ''
    if _YT_STATE['fail'].get('nx:' + src, 0) > time.time():
        return ''
    deadline = time.time() + budget
    for api, pid in YT_NX_PARSE:
        left = deadline - time.time()
        if left <= 1:
            break
        target = '%s%s&parsesId=%d' % (
            api, urllib.parse.quote(src, safe="!'()*"), pid)
        st, body = _yt_http(target, timeout=min(7, left))
        if st != 200:
            continue
        got = _yt_resolve(body)
        if got and 'lyyyt' not in got:
            return _fix_url(got)
    if len(_YT_STATE['fail']) > 80:
        for k in list(_YT_STATE['fail'])[:40]:
            _YT_STATE['fail'].pop(k, None)
    _YT_STATE['fail']['nx:' + src] = time.time() + 60
    return ''


def _yt_headers(url):
    h = {'User-Agent': YT_UA, 'Accept': '*/*'}
    try:
        host = (urllib.parse.urlparse(url or '').hostname or '').lower()
    except Exception:
        host = ''
    if 'hdslb.com' in host or 'bilivideo' in host:
        h['User-Agent'] = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                           'AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36')
        h['Referer'] = 'https://www.bilibili.com/'
    elif 'youku.com' in host:
        h['Referer'] = 'https://v.youku.com/'
    return h


class _Pump(object):
    """本地并发拉流代理（移植自影探的解刨代理，按盒子性能收敛参数）：
    大文件直链被单连接限速时，播放器连 127.0.0.1，这里用多连接 Range 分块
    并发抓取、按序写出，把"能连但一直缓冲"的线路救回来。
    只用于 mp4/mkv/flv 这类整文件直链，m3u8 分片本身由播放器并发拉，不需要它。"""

    _inst = None
    _clk = threading.Lock()

    @classmethod
    def instance(cls):
        with cls._clk:
            if cls._inst is None:
                cls._inst = cls()
            return cls._inst

    def __init__(self):
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = threading.Lock()
        try:
            self.workers = max(2, min(12, int(
                (os.environ.get('JUZHI_PUMP') or '6'))))
        except Exception:
            self.workers = 6
        self.block = 262144          # 256KB/块，盒子内存友好

    def _ensure(self):
        if self._srv is not None:
            return True
        try:
            import http.server as _hs
            import socketserver as _ss
            outer = self

            class _H(_hs.BaseHTTPRequestHandler):
                protocol_version = 'HTTP/1.1'

                def log_message(self, *a):
                    pass

                def do_HEAD(self):
                    outer._serve(self)

                def do_GET(self):
                    outer._serve(self)

            class _S(_ss.ThreadingMixIn, _hs.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True

            self._srv = _S(('127.0.0.1', 0), _H)
            self._port = self._srv.server_address[1]
            threading.Thread(target=self._srv.serve_forever,
                             kwargs={'poll_interval': 0.3},
                             daemon=True).start()
            return True
        except Exception:
            self._srv = None
            return False

    def register(self, url, size, ctype):
        try:
            if not url or size <= 0 or not self._ensure():
                return ''
            with self._lock:
                for sid, it in self._items.items():
                    if it['url'] == url:
                        return 'http://127.0.0.1:%d/p/%s' % (self._port, sid)
                self._seq += 1
                sid = '%06x' % (self._seq & 0xFFFFFF)
                self._items[sid] = {'url': url, 'size': size, 'ctype': ctype,
                                    'cache': {}}
                if len(self._items) > 12:
                    for k in list(self._items)[:6]:
                        self._items.pop(k, None)
            return 'http://127.0.0.1:%d/p/%s' % (self._port, sid)
        except Exception:
            return ''

    def _block(self, it, s, e):
        for _ in range(3):
            try:
                req = urllib.request.Request(it['url'], headers={
                    'User-Agent': UA,
                    'Range': 'bytes=%d-%d' % (s, e)})
                with urllib.request.urlopen(req, timeout=12) as r:
                    if int(getattr(r, 'status', 0) or 0) not in (200, 206):
                        continue
                    data = r.read(e - s + 1)
                    if len(data) > 0:
                        return data
            except Exception:
                pass
            time.sleep(0.15)
        return b''

    def _serve(self, h):
        try:
            parts = h.path.split('?')[0].strip('/').split('/')
            if len(parts) != 2 or parts[0] != 'p':
                raise ValueError('bad')
            with self._lock:
                it = self._items.get(parts[1])
            if not it:
                raise ValueError('gone')
            total = int(it['size'])
            start, end = 0, total - 1
            rng = h.headers.get('Range') or ''
            m = re.search(r'bytes=(\d+)-(\d*)', rng)
            if m:
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), total - 1)
            if start >= total:
                h.send_response(416)
                h.send_header('Content-Range', 'bytes */%d' % total)
                h.send_header('Content-Length', '0')
                h.end_headers()
                return
            length = end - start + 1
            h.send_response(206 if rng else 200)
            h.send_header('Content-Type', it['ctype'] or 'video/mp4')
            h.send_header('Accept-Ranges', 'bytes')
            h.send_header('Content-Length', str(length))
            if rng:
                h.send_header('Content-Range',
                              'bytes %d-%d/%d' % (start, end, total))
            h.end_headers()
            if h.command == 'HEAD':
                return
            self._stream(it, h.wfile, start, end, total)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            try:
                h.send_response(502)
                h.send_header('Content-Length', '0')
                h.end_headers()
            except Exception:
                pass

    def _stream(self, it, wfile, start, end, total):
        # 大文件用 1MB 块：每块都要新建一次 TLS 连接，块太小连接开销占大头
        B = 1048576 if total >= 64 * 1048576 else self.block
        first, last = start // B, end // B
        n = last - first + 1
        cond = threading.Condition()
        results, next_i, stop = {}, [0], [False]
        claimed = [0]            # 已领取的块号（加锁领取，避免多线程重复拉同一块）
        cache = it.setdefault('cache', {})

        def worker():
            while not stop[0]:
                with cond:
                    # 最多领先播放位置 2 轮，免得用户拖动进度后白拉一堆
                    if claimed[0] >= n or claimed[0] >= next_i[0] + self.workers * 2:
                        cond.wait(0.1)
                        if stop[0]:
                            break
                        continue
                    cur = claimed[0]
                    claimed[0] += 1
                g = first + cur
                data = cache.get(g)
                if not data:
                    s = g * B
                    e = min(end, s + B - 1)
                    data = self._block(it, s, e)
                    if data and len(cache) < 24:
                        cache[g] = data
                with cond:
                    results[cur] = data
                    cond.notify_all()

        for _ in range(min(self.workers, n)):
            threading.Thread(target=worker, daemon=True).start()
        try:
            while next_i[0] < n and not stop[0]:
                with cond:
                    while next_i[0] not in results and not stop[0]:
                        cond.wait(0.3)
                    data = results.pop(next_i[0], None)
                    if data is None:
                        break
                    if not data:
                        break
                    cur = next_i[0]
                    next_i[0] += 1
                g = first + cur
                bs = g * B
                o_s = max(start, bs)
                o_e = min(end, bs + len(data) - 1)
                if o_e < o_s:
                    break
                wfile.write(data[o_s - bs:o_e - bs + 1])
                wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with cond:
                stop[0] = True
                cond.notify_all()


# ============================================================
#  咕噜咕噜源（合并进来的第二个数据源，接口不可用时自动隐藏，不拖慢主源）
# ============================================================
GL_BASE = "http://103.45.132.22:19987/app/bn"
GL_UA = "Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)"

# ============ 客户端版本闸门 (2026-11-30 修复) ============
# 服务端已把 2.1.2/212 判为「当前客户端版本已停用或未登记」: boot 仍返回 ok,
# 但后续所有业务接口 (m=60/61/62/66) 一律 code=4612 + 空 payload ——
# 表现就是首页空、分类空、搜索空、详情空, 于是"导入后无法播放"。
# 这里改成候选版本表逐版试探, 探针通过后缓存, 避免下次服务端抬版再次全挂。
APP_VERSIONS = [("2.3.0", "230"), ("2.4.0", "240"), ("2.8.0", "280")]
_APP_VERSION = APP_VERSIONS[0]

# ============ 加密后端 (三级降级) ============
_BACKEND = None
try:
    from Crypto.Cipher import AES as _PAES
    _BACKEND = "pycryptodome"
except ImportError:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        _BACKEND = "cryptography"
    except ImportError:
        _BACKEND = "pure"

# ---------- 纯 Python AES + GCM (仅当无库时) ----------
if _BACKEND == "pure":
    _SBOX = None
    def _init_sbox():
        global _SBOX, _INV_SBOX, _MUL2, _MUL3, _MUL9, _MUL11, _MUL13, _MUL14
        if _SBOX is not None: return
        p = q = 1
        sb = [0]*256
        while True:
            p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0))
            q ^= q << 1; q ^= q << 2; q ^= q << 4
            q &= 0xFF
            if q & 0x80: q ^= 0x09
            x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
            sb[p] = x & 0xFF ^ 0x63
            if p == 1: break
        sb[0] = 0x63
        _SBOX = sb
        _INV_SBOX = [0]*256
        for i in range(256): _INV_SBOX[sb[i]] = i
        def xt(a):
            a <<= 1
            return (a ^ 0x1B) & 0xFF if a & 0x100 else a
        _MUL2 = [xt(i) for i in range(256)]
        _MUL3 = [_MUL2[i] ^ i for i in range(256)]
        _MUL9 = [0]*256; _MUL11 = [0]*256; _MUL13 = [0]*256; _MUL14 = [0]*256
        for i in range(256):
            m2 = _MUL2[i]; m4 = _MUL2[m2]; m8 = _MUL2[m4]
            _MUL9[i] = m8 ^ i; _MUL11[i] = m8 ^ m2 ^ i
            _MUL13[i] = m8 ^ m4 ^ i; _MUL14[i] = m8 ^ m4 ^ m2

    def _xtime(a):
        a <<= 1
        return (a ^ 0x1B) & 0xFF if a & 0x100 else a

    _RCON = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1B,0x36,0x6C,0xD8,0xAB,0x4D]

    def _aes128_key_expand(key):
        _init_sbox()
        w = [list(key[i*4:i*4+4]) for i in range(4)]
        for i in range(4, 44):
            t = list(w[i-1])
            if i % 4 == 0:
                t = t[1:] + t[:1]
                t = [_SBOX[b] for b in t]
                t[0] ^= _RCON[i//4-1]
            w.append([w[i-4][j] ^ t[j] for j in range(4)])
        return w

    def _aes256_key_expand(key):
        _init_sbox()
        w = [list(key[i*4:i*4+4]) for i in range(8)]
        for i in range(8, 60):
            t = list(w[i-1])
            if i % 8 == 0:
                t = t[1:] + t[:1]
                t = [_SBOX[b] for b in t]
                t[0] ^= _RCON[i//8-1]
            elif i % 8 == 4:
                t = [_SBOX[b] for b in t]
            w.append([w[i-8][j] ^ t[j] for j in range(4)])
        return w

    def _aes_encrypt_block(w, block):
        s = [[block[r + 4*c] for c in range(4)] for r in range(4)]
        def add_round_key(rnd):
            for c in range(4):
                for r in range(4):
                    s[r][c] ^= w[rnd*4 + c][r]
        def sub_shift():
            for r in range(4):
                row = [_SBOX[s[r][(c + r) % 4]] for c in range(4)]
                for c in range(4): s[r][c] = row[c]
        def mix():
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _MUL2[a[0]] ^ _MUL3[a[1]] ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _MUL2[a[1]] ^ _MUL3[a[2]] ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _MUL2[a[2]] ^ _MUL3[a[3]]
                s[3][c] = _MUL3[a[0]] ^ a[1] ^ a[2] ^ _MUL2[a[3]]
        nr = len(w)//4 - 1
        add_round_key(0)
        for rnd in range(1, nr):
            sub_shift(); mix(); add_round_key(rnd)
        sub_shift(); add_round_key(nr)
        out = bytearray(16)
        for c in range(4):
            for r in range(4): out[r + 4*c] = s[r][c]
        return bytes(out)

    def _aes_ecb_encrypt(w, data):
        return b"".join(_aes_encrypt_block(w, data[i:i+16]) for i in range(0, len(data), 16))

    def _pkcs7_pad(d):
        n = 16 - len(d) % 16
        return d + bytes([n])*n

    def _pkcs7_unpad(d):
        return d[:-d[-1]] if d and 1 <= d[-1] <= 16 else d

    def _cbc_encrypt(key, iv, data):
        w = _aes128_key_expand(key) if len(key) == 16 else _aes256_key_expand(key)
        data = _pkcs7_pad(data)
        out = bytearray(); prev = iv
        for i in range(0, len(data), 16):
            blk = bytes(a ^ b for a, b in zip(data[i:i+16], prev))
            prev = _aes_ecb_encrypt(w, blk)
            out += prev
        return bytes(out)

    def _cbc_decrypt(key, iv, data):
        _init_sbox()
        # ECB decrypt 需要逆向… 为性能考虑, 纯Python 握手解密仅此一处, 用逐块实现
        w = _aes128_key_expand(key) if len(key) == 16 else _aes256_key_expand(key)
        nr = len(w)//4 - 1
        inv_sbox = _INV_SBOX
        def dec_block(blk):
            # state 列主序
            s = [[blk[r + 4*c] for c in range(4)] for r in range(4)]
            def inv_shift():
                for r in range(4):
                    row = [s[r][(c - r) % 4] for c in range(4)]
                    for c in range(4): s[r][c] = row[c]
            def add_rk(rnd):
                for c in range(4):
                    for r in range(4): s[r][c] ^= w[rnd*4 + c][r]
            def inv_sub():
                for r in range(4):
                    for c in range(4): s[r][c] = inv_sbox[s[r][c]]
            def inv_mix():
                for c in range(4):
                    a = [s[r][c] for r in range(4)]
                    s[0][c] = _MUL14[a[0]] ^ _MUL11[a[1]] ^ _MUL13[a[2]] ^ _MUL9[a[3]]
                    s[1][c] = _MUL9[a[0]] ^ _MUL14[a[1]] ^ _MUL11[a[2]] ^ _MUL13[a[3]]
                    s[2][c] = _MUL13[a[0]] ^ _MUL9[a[1]] ^ _MUL14[a[2]] ^ _MUL11[a[3]]
                    s[3][c] = _MUL11[a[0]] ^ _MUL13[a[1]] ^ _MUL9[a[2]] ^ _MUL14[a[3]]
            add_rk(nr)
            for rnd in range(nr-1, 0, -1):
                inv_shift(); inv_sub(); add_rk(rnd); inv_mix()
            inv_shift(); inv_sub(); add_rk(0)
            out = bytearray(16)
            for c in range(4):
                for r in range(4): out[r + 4*c] = s[r][c]
            return bytes(out)
        out = bytearray(); prev = iv
        for i in range(0, len(data), 16):
            blk = data[i:i+16]
            out += bytes(a ^ b for a, b in zip(dec_block(blk), prev))
            prev = blk
        return bytes(out)

    # ---- GCM ----
    def _ghash(h, data):
        # h: 16B hash 子密钥; 纯Python 位运算 GF(2^128)
        def gmul(a, b):
            # GCM 位串约定: MSB=x^0, 倍乘=右移, 溢出(bit0)约减 R=0xE1<<120
            r = 0; v = b
            for i in range(127, -1, -1):
                if (a >> i) & 1: r ^= v
                v = (v >> 1) ^ (0xE1 << 120 if v & 1 else 0)
            return r
        # 将字节串转 int (大端)
        def b2i(b): return int.from_bytes(b, "big")
        def i2b(i): return i.to_bytes(16, "big")
        y = 0
        for i in range(0, len(data), 16):
            blk = data[i:i+16]
            if len(blk) < 16: blk = blk + b"\x00" * (16 - len(blk))
            y = gmul(y ^ b2i(blk), b2i(h))
        return i2b(y)

    def _gcm_encrypt(key, nonce, plain):
        w = _aes256_key_expand(key)
        h = _aes_ecb_encrypt(w, b"\x00"*16)
        j0 = nonce + b"\x00\x00\x00\x01"  # 96-bit nonce
        # 计数器加密 (CTR)
        ct = bytearray(); counter = 2
        for i in range(0, len(plain), 16):
            ctr_blk = nonce + counter.to_bytes(4, "big")
            ks = _aes_ecb_encrypt(w, ctr_blk)
            blk = plain[i:i+16]
            ct += bytes(a ^ b for a, b in zip(blk, ks[:len(blk)]))
            counter += 1
        # GHASH: AAD(empty) || ct || len block
        pad_ct = ct + b"\x00" * ((16 - len(ct) % 16) % 16)
        lenblk = (0).to_bytes(8, "big") + (len(plain) * 8).to_bytes(8, "big")
        s = _ghash(h, pad_ct + lenblk)
        ekj0 = _aes_ecb_encrypt(w, j0)
        tag = bytes(a ^ b for a, b in zip(s, ekj0))
        return bytes(ct), tag

    def _gcm_decrypt(key, nonce, ct_tag):
        # ct_tag = ciphertext + tag(16B) — 无校验解密 (tag 忽略)
        nonce = ct_tag[:12] if nonce is None else nonce
        w = _aes256_key_expand(key)
        ct = ct_tag[:-16] if len(ct_tag) > 16 else ct_tag
        pt = bytearray(); counter = 2
        for i in range(0, len(ct), 16):
            ctr_blk = nonce + counter.to_bytes(4, "big")
            ks = _aes_ecb_encrypt(w, ctr_blk)
            blk = ct[i:i+16]
            pt += bytes(a ^ b for a, b in zip(blk, ks[:len(blk)]))
            counter += 1
        return bytes(pt)

# ---------- 统一加密接口 ----------
def aes_cbc_encrypt(key, iv, data):
    if _BACKEND == "pycryptodome":
        return _PAES.new(key, _PAES.MODE_CBC, iv).encrypt(
            data + bytes([16 - len(data) % 16]) * (16 - len(data) % 16))
    if _BACKEND == "cryptography":
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        pad = 16 - len(data) % 16
        return enc.update(data + bytes([pad])*pad) + enc.finalize()
    return _cbc_encrypt(key, iv, data)

def aes_cbc_decrypt(key, iv, data):
    if _BACKEND == "pycryptodome":
        return _PAES.new(key, _PAES.MODE_CBC, iv).decrypt(data)
    if _BACKEND == "cryptography":
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return dec.update(data) + dec.finalize()
    return _cbc_decrypt(key, iv, data)

def pkcs7_unpad(d):
    return d[:-d[-1]] if d and 1 <= d[-1] <= 16 else d

def aes_gcm_encrypt(key, nonce, data):
    """返回 nonce+ct+tag"""
    if _BACKEND == "pycryptodome":
        ci = _PAES.new(key, _PAES.MODE_GCM, nonce, mac_len=16)
        ct = ci.encrypt(data)
        return nonce + ct + ci.digest()
    if _BACKEND == "cryptography":
        ct = AESGCM(key).encrypt(nonce, data, None)
        return nonce + ct
    ct, tag = _gcm_encrypt(key, nonce, data)
    return nonce + ct + tag

def aes_gcm_decrypt(key, nonce, ct):
    """ct 含尾部 16B tag (忽略校验)"""
    if _BACKEND == "pycryptodome":
        return _PAES.new(key, _PAES.MODE_GCM, nonce, mac_len=16).decrypt(ct)
    if _BACKEND == "cryptography":
        return AESGCM(key).decrypt(nonce, ct, None)
    return _gcm_decrypt(key, nonce, ct)

# ---------- 纯 Python secp256r1 ECDH ----------
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = P_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551

def _pt_add(p1, p2):
    if p1 is None: return p2
    if p2 is None: return p1
    x1, y1 = p1; x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P == 0: return None
        lam = (3 * x1 * x1 + _A) * pow(2 * y1, _P - 2, _P) % _P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % _P, _P - 2, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)

def _pt_mul(k, pt):
    r = None
    while k:
        if k & 1: r = _pt_add(r, pt)
        pt = _pt_add(pt, pt)
        k >>= 1
    return r

def ecdh_keypair():
    priv = secrets.randbelow(_N - 1) + 1
    pub = _pt_mul(priv, (_GX, _GY))
    pub65 = b"\x04" + pub[0].to_bytes(32, "big") + pub[1].to_bytes(32, "big")
    return priv, pub65

def ecdh_shared(priv, server_pub65):
    sx = int.from_bytes(server_pub65[1:33], "big")
    sy = int.from_bytes(server_pub65[33:65], "big")
    shared = _pt_mul(priv, (sx, sy))
    return shared[0].to_bytes(32, "big")

# ============ protobuf 裸编解码 ============
def pb_varint(n):
    out = b""
    while True:
        b = n & 0x7F; n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n: return out

def pb_read_varint(data, i):
    r, s = 0, 0
    while True:
        b = data[i]; i += 1
        r |= (b & 0x7F) << s
        if not (b & 0x80): return r, i
        s += 7

def pb_field(fnum, wire, payload):
    tag = pb_varint((fnum << 3) | wire)
    if wire == 0: return tag + pb_varint(payload)
    if wire == 2: return tag + pb_varint(len(payload)) + payload
    raise ValueError("wire")

def pb_var(fnum, val):  return pb_field(fnum, 0, val)
def pb_bytes(fnum, b):  return pb_field(fnum, 2, b)
def pb_str(fnum, s):    return pb_field(fnum, 2, s.encode("utf-8") if isinstance(s, str) else s)

def pb_decode(data):
    out, i, n = [], 0, len(data)
    while i < n:
        try:
            tag, i = pb_read_varint(data, i)
            fnum, wire = tag >> 3, tag & 7
            if wire == 0:
                val, i = pb_read_varint(data, i)
                out.append((fnum, 0, val))
            elif wire == 2:
                ln, i = pb_read_varint(data, i)
                out.append((fnum, 2, data[i:i+ln])); i += ln
            elif wire == 1:
                out.append((fnum, 1, data[i:i+8])); i += 8
            elif wire == 5:
                out.append((fnum, 5, data[i:i+4])); i += 4
            else:
                break
        except (IndexError, ValueError):
            break
    return out

def deflate_raw(data, level=6):
    c = zlib.compressobj(level, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()

def inflate_raw(data):
    return zlib.decompressobj(-15).decompress(data)

# ============ 协议客户端 ============
class GuluClient:
    def __init__(self):
        self.session_id = None
        self.key = None
        self.android_id = secrets.token_hex(8).encode()   # 16 hex 字符
        self._booted = False
        self._last_search = 0
        self._last_m61 = 0        # m=61 (搜索/分类浏览) 全局节流时间戳
        self.parse_apis = {}       # boot f7 解析接口配置 {名称: URL模板}
        self.parse_api_ids = {}    # boot f7 接口id {名称: id} (m=69 服务器代理解析用)
        self.app_ver = _APP_VERSION     # 当前试探/生效的客户端版本 (版本名, versionCode)

    def _post(self, body, session_id="", handshake_key=""):
        req = urllib.request.Request(GL_BASE + "/v2", data=body, method="POST")
        req.add_header("Content-Type", "application/x-protobuf")
        req.add_header("User-Agent", GL_UA)
        req.add_header("X-Player-Page-Protection", "1")
        if session_id: req.add_header("X-Session-Id", session_id)
        if handshake_key: req.add_header("X-Handshake-Key", handshake_key)
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.read()

    def ensure(self):
        """握手 + boot (含设备指纹, 是解锁播放的关键)"""
        if self.key is not None and self._booted:
            return True
        if not self.handshake():
            return False
        return self.boot()

    def handshake(self):
        priv, pub65 = ecdh_keypair()
        inner = pb_var(1, 1) + pb_var(2, 1) + pb_var(3, 1)
        outer = pb_bytes(1, pub65) + pb_str(2, "1.0.0") + pb_bytes(3, inner)
        hex_key = secrets.token_hex(16)          # 32 字符 AES-128 key
        iv = os.urandom(16)
        ct = aes_cbc_encrypt(hex_key.encode(), iv, zlib.compress(outer, 5))
        body = base64.b64encode(iv + ct)
        try:
            resp = self._post(body, handshake_key=hex_key)
        except Exception:
            return False
        raw = base64.b64decode(resp)
        plain = pkcs7_unpad(aes_cbc_decrypt(hex_key.encode(), raw[:16], raw[16:]))
        data = zlib.decompress(plain)
        fields = {}
        for f, w, v in pb_decode(data):
            fields.setdefault(f, v)
        if 1 not in fields or 2 not in fields: return False
        self.session_id = fields[1].decode()
        spub = fields[2]
        shared = ecdh_shared(priv, spub)
        # HKDF: PRK = HMAC(sessionId, shared); OKM = Expand(prk, "v2-session", 32)
        prk = hmac.new(self.session_id.encode(), shared, hashlib.sha256).digest()
        okm = b""; t = b""; i = 1
        while len(okm) < 32:
            t = hmac.new(prk, t + b"v2-session" + bytes([i]), hashlib.sha256).digest()
            okm += t; i += 1
        self.key = okm[:32]
        return True

    def boot(self):
        """选出一个服务端认可的客户端版本并完成 boot (失败则换下一个候选版本)"""
        return self._select_version()

    def _version_ok(self):
        """版本闸门探针: m=66 feed48 能拿到列表才算这个版本没过期"""
        try:
            r = self.api(3, 66, _m66_body(48, 1))
            p = (r or {}).get("payload") or b""
            return len(p) > 100
        except Exception:
            return False

    def _select_version(self):
        global _APP_VERSION
        cands = list(APP_VERSIONS)
        if _APP_VERSION in cands:
            cands.remove(_APP_VERSION)
            cands.insert(0, _APP_VERSION)
        for vn, vc in cands:
            self.app_ver = (vn, vc)
            self._booted = False
            try:
                if not self._do_boot():
                    continue
                if self._version_ok():
                    _APP_VERSION = (vn, vc)
                    return True
            except Exception:
                continue
        return False

    def _do_boot(self):
        """AppBoot — 三层嵌套设备信息; 不带版本号服务器返回 500 getAppVersion() on null"""
        aid = self.android_id.decode()
        vn, vc = self.app_ver
        device_info = pb_str(1, "咕噜咕噜") + pb_str(2, vn) \
                    + pb_str(3, "com.jymqfh.xee") + pb_str(4, aid) + pb_str(5, vc)
        device_state = pb_str(1, aid) + pb_var(2, 0) + pb_str(3, "11") \
                     + pb_str(4, "Pixel 4") + pb_str(5, "google/redfin/redfin:11/RQ3A.211001.001") \
                     + pb_str(6, "google") + pb_str(7, "redfin") + pb_var(8, 0) \
                     + pb_str(9, "unknown") + pb_str(10, "unknown") + pb_var(11, 0) \
                     + pb_var(12, 30)
        boot_body = pb_str(1, "v1") + pb_str(2, "Android 11") + pb_str(3, "gulu") \
                  + pb_bytes(4, device_info) + pb_bytes(5, device_state)
        r = self.api(1, 0, boot_body)
        self._booted = r is not None
        # 提取解析接口配置 (f7: {f1:接口id, f2:名称, f3:URL模板})
        if r and r.get("payload"):
            try:
                self.parse_apis = {}
                self.parse_api_ids = {}
                for f, w, v in pb_decode(r["payload"]):
                    if f == 7 and w == 2:
                        aid = name = url = None
                        for sf, sw, sv in pb_decode(v):
                            if sf == 1 and sw == 0: aid = sv
                            elif sf == 2 and sw == 2: name = _safe_str(sv)
                            elif sf == 3 and sw == 2: url = _safe_str(sv)
                        if name and url:
                            self.parse_apis[name] = url
                            if aid is not None:
                                self.parse_api_ids[name] = aid
            except Exception:
                pass
        return self._booted

    def api(self, service, method, body=b""):
        if self.key is None: return None
        # m=61 (VodSearch) 搜索与分类浏览共享服务器令牌桶:
        # 全局节流 2.8s, 防分类翻页吃空桶导致后续搜索被拒
        if method == 61:
            wait = 2.8 - (time.time() - self._last_m61)
            if wait > 0 and self._last_m61 > 0:
                time.sleep(wait)
            self._last_m61 = time.time()
        req_id = int(time.time() * 1000)
        ts = req_id
        inner = pb_var(1, req_id) + pb_var(2, service) + pb_var(3, method) \
              + pb_bytes(4, self.android_id) + pb_bytes(5, b"") \
              + pb_bytes(6, body) + pb_var(7, ts)
        compressed = deflate_raw(inner, 6)
        blob = aes_gcm_encrypt(self.key, os.urandom(12), compressed)
        outer = pb_var(1, ts) + pb_bytes(2, blob)
        try:
            resp = self._post(outer, session_id=self.session_id)
        except Exception:
            return None
        fields = pb_decode(resp)
        enc = next((v for f, w, v in fields if f == 2 and w == 2), None)
        if enc is None or len(enc) < 28: return None
        plain = aes_gcm_decrypt(self.key, enc[:12], enc[12:])
        try:
            data = inflate_raw(plain)
        except Exception:
            return None
        out = pb_decode(data)
        code = next((v for f, w, v in out if f == 2 and w == 0), None)
        # payload: f3 = 消息/错误, f4 = 数据体
        msg = next((v for f, w, v in out if f == 3 and w == 2), None)
        payload = next((v for f, w, v in out if f == 4 and w == 2), None)
        return {"code": code, "msg": msg, "payload": payload}

# ============ 业务解析 ============
# 分类体系 (对齐 APP 2.1.3 分类页, 2026-09-01 实测)
# APP 分类页 = 7 频道: 1推荐/2电影/3剧集/5短剧/6动漫/7综艺 (+20直播为跳转页)
# 每频道内是「榜单板块」堆叠 (m=60 频道详情返回 f6 板块表, m=66 按板块id分页)
# 请求体: f1=varint频道或板块ID; f2=varint页码(plain! 旧版wrapped编码服务器不识别)
# 响应: f66=视频列表, f65=分页元数据{f1:页码,f2:每页,f3:总数}
# 分类走 m=66 不占 m=61 搜索令牌桶 —— 搜索稳定性的关键
CATEGORIES = [
    {"type_id": "1", "type_name": "推荐"},
    {"type_id": "2", "type_name": "电影"},
    {"type_id": "3", "type_name": "剧集"},
    {"type_id": "5", "type_name": "短剧"},
    {"type_id": "6", "type_name": "动漫"},
    {"type_id": "7", "type_name": "综艺"},
]
# 频道 → (默认feed板块id, [(板块id, 榜单名), ...])
# 板块名取自 m=66 响应 f7 显示名 (2026-09-01 拉取)
# 注意: m=66 f1=5/6/7 (短剧/动漫/综艺频道号) 的 flat feed 实测返回混杂内容
# (综艺 feed 里混着剧集/电影), 不可用; 这三个频道默认走「今日热门」板块
CHANNEL_CONF = {
    "1": ("48", [("48", "今日最受欢迎")]),
    "2": ("2",  [("2", "全部"), ("50", "今日热门"),
                 ("79", "海外上升榜"), ("65", "豆瓣Top250")]),
    "3": ("3",  [("3", "全部"), ("55", "今日热门"), ("67", "美剧人气榜"),
                 ("68", "韩剧热播榜"), ("69", "日剧热度榜")]),
    "5": ("61", [("61", "今日热门")]),
    "6": ("59", [("59", "今日热门"), ("72", "日漫人气榜"), ("73", "少儿必看榜")]),
    "7": ("57", [("57", "今日热门"), ("75", "海外综艺榜")]),
}
# 旧版 type_id → 新频道 (TVBox 可能缓存旧分类入口)
_LEGACY_MAP = {
    "movie": "2", "tv": "3", "variety": "7", "anime": "6", "short": "5",
    "doc": "6", "cn": "3", "hk": "3", "tw": "3", "us": "3", "kr": "3",
    "jp": "3", "th": "3", "uk": "3", "ru": "3",
    "c1": "2", "c2": "3", "c3": "7", "c4": "6", "c5": "5",
}

def _m66_body(cat_id, page, year="", sort=""):
    """m=66 VodChannelPage 请求体
    f1=varint频道/板块ID; f2=varint页码 (plain varint, wrapped 编码会被忽略!)
    f3年份/f5排序: 服务器实测无效 (APP 分类页无筛选UI), 保留参数仅为兼容"""
    body = pb_var(1, cat_id) + pb_var(2, page if page > 0 else 1)
    return body

# 线路显示名 (详情响应 f75 线路名 → TVBox 线路名)
LINE_NAMES = {"dyttm3u8": "电影天堂", "bfzym3u8": "暴风资源",
              "lzm3u8": "量子资源", "ffm3u8": "非凡资源",
              "qq": "腾讯视频", "qiyi": "爱奇艺", "youku": "优酷",
              "mgtv": "芒果TV",
              "newxfyun": "咕噜4K", "xfyun": "咕噜4K二线",
              "CO4K": "咖啡4K超清", "jplink": "金牌极速",
              "rose": "玫瑰4K", "NBY": "蚂蚁资源",
              "qsvip": "旋风VIP", "qingshan": "青山资源",
              "JD4K": "鲸宝4K", "iyf4k": "爱壹帆4K",
              "pylg": "片源LG", "covip": "咖啡VIP", "bilibili": "哔哩哔哩"}

# 密文前缀 → 解析接口名 (boot f7 配置里的 f2 名称)
# 验证日期 2026-08-25: 7 种前缀全部真解析+可播
# 2026-09-01 新增 JD- (鲸宝4K, boot 新增「鲸澜解析」接口, MP4直链可播)
CIPHER_API = {
    "CO4K_":     "咖啡4K",
    "rose_":     "咖啡4K",
    "NBY-":      "蚂蚁",
    "qsvip-":    "熊出没",
    "qingshan-": "熊出没",
    "JP-":       "旋风金牌",
    "xfy-":      "新咕噜4K",
    "JD-":       "鲸澜解析",
}
# 线路名 → 解析接口 (优先于前缀: xfyun/newxfyun 密文同为 xfy- 但接口不同)
# xfyun二线 → 咕噜4K总接口(p.php, 域名慢~9s); newxfyun → 新咕噜4K(dsxt)
# 2026-08-25 实测: dsxt 不认 xfyun 的密文, p.php 都认
FLAG_API = {
    "咕噜4K":     "新咕噜4K",
    "咕噜4K二线": "咕噜4K总接口",
    "玫瑰4K":     "咖啡4K",
    "咖啡4K":     "咖啡4K",
    "金牌极速":   "旋风金牌",
    "蚂蚁资源":   "蚂蚁",
    "旋风VIP":    "熊出没",
    "青山资源":   "熊出没",
    "鲸宝4K":     "鲸澜解析",
}
# 解析接口兜底 URL 模板 (boot 配置缺失时用; 2026-09-01 抓取)
API_FALLBACK = {
    "咖啡4K":   "https://co4k.1ljx.com:32010/api/?key=6db7285d-c228-4cee-918e-67a01ef7c3f8&url=",
    "蚂蚁":     "https://api.nbyjson.top:7788/api/?key=8LJohkjTZHC2F9ct48&url=",
    "熊出没":   "https://jf.hxx2023.cc/api?key=Uw5rZokFSAywqcLN&url=",
    "旋风金牌": "http://111.170.58.215:4470/api.php?id=",
    "咕噜金牌": "http://111.170.58.215:4470/api.php?id=",
    "鲸澜解析": "https://jiexi.jdyx.pro/api/?key=8a94da668d980bae94fbc8dd3fd115ce&url=",
    "咕噜4K总接口": "https://xfyvideochandi.online/p.php?id=",
    "新咕噜4K": "http://172.247.189.48:7788/dsxt/api.php?user=xt&key=969632c8da19b3ef8c56e5b51011d5e0&j=19227eae77225a30&url=",
    "咕噜4K":   "http://172.247.189.48:7788/dsxt/api.php?user=xt&key=e1234a9df0358c6d78f20721a1b7b055&j=b8582063bca37121&url=",
}

def _cipher_prefix(url):
    """密文前缀识别: xfy-xxx / CO4K_xxx / NBY-xxx ..."""
    for p in CIPHER_API:
        if url.startswith(p):
            return p
    return None

# ---------- 未知密文线路的通用兜底 (2026-09-01) ----------
# 背景: 服务器 8 月底新增 JD4K(鲸宝4K)/iyf4k(爱壹帆) 等新密文线路。
# JD- 已确认走「鲸澜解析」; iyf4k- 服务器与客户端均无专属解析通道
# (m=69 全部接口 id 1-130 实测无效, 咖啡4K 只返回死链兜底), 且
# 实测含 iyf4k 的影片平均伴随 12 条其他线路 —— 死线路整体跳过最稳。
# 为应对未来再新增前缀, 未知密文统一走「m=69 服务器代理解析(咖啡4K
# 万能受理口) + 可播性校验」, 线路级探测结果缓存 2 小时自愈。
_UNK_LINE_STATE = {}   # {线路名: (时间戳, 是否存活)}

def _ssl_ctx():
    """忽略证书校验的 SSL 上下文 (播放探测用)"""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

def _quick_playable(url, timeout=7):
    """快速可播性校验: 前16字节为 m3u8/ftyp 或 HTTP 200"""
    try:
        rq = urllib.request.Request(url)
        rq.add_header("User-Agent", GL_UA)
        with urllib.request.urlopen(rq, timeout=timeout, context=_ssl_ctx()) as r:
            head = r.read(16)
            if head.startswith(b"#EXTM3U") or head[4:8] == b"ftyp":
                return True
            return r.status == 200
    except Exception:
        return False

def _server_parse(cid, timeout_note=""):
    """m=69 服务器代理解析: 请求 {f1:接口id, f2:密文}, 走咖啡4K 万能受理口"""
    c = _gl_get(None)
    if not c:
        return ""
    for name, hard_id in (("咖啡4K", 23), ("咖啡", 22)):
        aid = (getattr(c, "parse_api_ids", None) or {}).get(name, hard_id)
        try:
            r = c.api(3, 69, pb_var(1, aid) + pb_str(2, cid))
            p = (r or {}).get("payload") or b""
            if p:
                url = next((v.decode("utf-8", "replace")
                            for f, w, v in pb_decode(p) if f == 2 and w == 2), "")
                url = url.replace("\\/", "/")
                if url.startswith("http"):
                    return url
        except Exception:
            continue
    return ""

def _unknown_line_alive(line_name, sample_url):
    """未知前缀线路存活探测 (缓存2h): 解析出可播真链才算活"""
    now = time.time()
    st = _UNK_LINE_STATE.get(line_name)
    if st and now - st[0] < 7200:
        return st[1]
    ok = False
    try:
        url = _server_parse(sample_url)
        ok = bool(url) and _quick_playable(url)
    except Exception:
        ok = False
    _UNK_LINE_STATE[line_name] = (now, ok)
    return ok

_GL_FAIL_UNTIL = 0.0   # 握手失败后的冷却截止时间（秒）：坏源不再每次点击都重试拖慢界面
_GL_LOCK = threading.RLock()   # 后台预热线程与前台点击共用同一个客户端，必须串行
_GL_COOLDOWN = 8.0     # 一次失败只冷却 8 秒，不再把整个源锁死 2 分钟

def _gl_reset():
    """丢掉当前会话，下一次调用重新握手（服务器踢会话/版本闸门抖动时用）"""
    global _GL_CLIENT, _GL_FAIL_UNTIL
    with _GL_LOCK:
        _GL_CLIENT = None
        _GL_FAIL_UNTIL = 0.0

def _gl_get(client):
    """获取(或重建)客户端单例；加锁 + 只做短冷却，避免预热线程握手到一半被前台调用打断"""
    global _GL_CLIENT, _GL_FAIL_UNTIL
    with _GL_LOCK:
        if _GL_CLIENT is not None and _GL_CLIENT.key is not None and _GL_CLIENT._booted:
            return _GL_CLIENT
        if time.time() < _GL_FAIL_UNTIL:
            return None
        if _GL_CLIENT is None:
            _GL_CLIENT = GuluClient()
        try:
            ok = _GL_CLIENT.ensure()
        except Exception:
            ok = False
        if ok:
            _GL_FAIL_UNTIL = 0.0
            return _GL_CLIENT
        _GL_CLIENT = None
        _GL_FAIL_UNTIL = time.time() + _GL_COOLDOWN
        return None

_GL_CLIENT = None

# 修不了的线路直接下架（解析接口已 404/超时，2026-12-09 实测）：
#   jplink(JP- 旋风金牌) / JD4K(JD- 鲸澜解析) / xfyun(咕噜4K二线 p.php) / iyf4k(无解析通道)
GL_DEAD_SRC = {'jplink', 'JD4K', 'iyf4k', 'xfyun'}
# 仍然可用的解析接口（boot 没下发配置时才用）
GL_PARSE_OK = ('咖啡4K', '蚂蚁', '熊出没', '新咕噜4K', '咕噜4K')
GL_CATS = [{'type_id': c['type_id'], 'type_name': c['type_name']} for c in CATEGORIES]
GL_CATS.append({'type_id': 'live', 'type_name': '直播'})
_search_cache = {}   # {关键词: (时间戳, 结果)} 10 分钟搜索缓存

def _safe_str(b):
    try:
        return b.decode("utf-8")
    except Exception:
        return ""

def _parse_vod_item(item_bytes):
    """搜索/榜单 里的视频条目 -> dict"""
    fields = pb_decode(item_bytes)
    d = {}
    for f, w, v in fields:
        if w == 0:
            if f == 1: d["id"] = v
            elif f == 2: d["year"] = v
            elif f == 4: d["type"] = v
        elif w == 2:
            if f == 3: d["name"] = _safe_str(v)
            elif f == 6: d["pic"] = _safe_str(v)
            elif f == 9: d["remark_alt"] = _safe_str(v)
            elif f == 11: d["remark"] = _safe_str(v)
    return d

def _rank_modules(payload):
    """解析 VodRankPage 响应为模块列表 [(模块名, 分类名, [video,...]), ...]"""
    mods = []
    if not payload: return mods
    for f, w, v in pb_decode(payload):
        if w != 2 or len(v) < 100: continue
        try:
            sub = pb_decode(v)
        except Exception:
            continue
        f66s = [vv for ff, ww, vv in sub if ff == 66 and ww == 2]
        if not f66s: continue
        name = ""
        cat = ""
        for ff, ww, vv in sub:
            if ff == 3 and ww == 2: name = _safe_str(vv)
            elif ff == 7 and ww == 2: cat = _safe_str(vv)
        vids = []
        for vv in f66s:
            d = _parse_vod_item(vv)
            if d.get("id") and d.get("name"):
                vids.append(d)
        if vids:
            mods.append((name, cat, vids))
    return mods

def _vod_list_from_payload(payload):
    """从 API payload 提取视频列表 (兼容三种结构)
    1. VodRankPage: payload {f1: 模块{f66: [video]}} → 展开所有模块
    2. 包装器: {f1: id, f2: name(str), f3: video}
    3. 直接视频: {f1: vod_id(int), f2: year(int), f3: title}
    """
    if not payload: return []
    items = []
    for f, w, v in pb_decode(payload):
        if w != 2 or len(v) < 30: continue
        try:
            sub = pb_decode(v)
        except Exception:
            continue
        # 1) 模块结构: 有 f66 视频列表
        f66s = [vv for ff, ww, vv in sub if ff == 66 and ww == 2]
        if f66s:
            for vv in f66s:
                d = _parse_vod_item(vv)
                if d.get("id") and d.get("name"):
                    items.append(d)
            continue
        # 2/3) f2 是 varint → 视频条目; 否则 → 包装器提取 f3
        f2_is_int = any(ff == 2 and ww == 0 for ff, ww, _ in sub)
        if f2_is_int:
            d = _parse_vod_item(v)
            if d.get("id") and d.get("name"):
                items.append(d)
        else:
            for ff, ww, vv in sub:
                if ff == 3 and ww == 2 and len(vv) > 30:
                    d = _parse_vod_item(vv)
                    if d.get("id") and d.get("name"):
                        items.append(d)
    return items

# ---------- 直播 (m=76) ----------
def _parse_live_channels(line_bytes):
    """解析 f75 线路中的频道列表"""
    channels = []
    line_fields = pb_decode(line_bytes)
    for lf, lw, lv in line_fields:
        if lf == 2 and lw == 2:
            ch = pb_decode(lv)
            ch_url = next((_safe_str(v) for f, w, v in ch if f == 3 and w == 2), "")
            ch_name = next((_safe_str(v) for f, w, v in ch if f == 4 and w == 2), "")
            if ch_url and ch_name:
                channels.append((ch_name, ch_url))
    return channels

def _parse_live_from_payload(payload):
    """解析 m=76 直播接口返回的数据"""
    if not payload: return []
    result = []
    fields = pb_decode(payload)
    for f, w, v in fields:
        if f != 2 or w != 2: continue
        try:
            wrapper = pb_decode(v)
            sf1 = next((sv for sf, sw, sv in wrapper if sf == 1 and sw == 2), None)
            if not sf1: continue
            inner = pb_decode(sf1)
            cat_name = next((_safe_str(sv) for sf, sw, sv in inner if sf == 5 and sw == 2), "")
            cat_pic = next((_safe_str(sv) for sf, sw, sv in inner if sf == 13 and sw == 2), "")
            # 获取所有 f75 线路，取第一个有频道的
            f75_list = [sv2 for sf2, sw2, sv2 in inner if sf2 == 75 and sw2 == 2]
            all_channels = []
            for line_bytes in f75_list:
                chs = _parse_live_channels(line_bytes)
                if chs:
                    all_channels = chs
                    break
            if all_channels:
                # 用分类名作为条目名，vod_id 用特殊前缀 live://分类名
                result.append({
                    "id": f"live://{cat_name}",
                    "name": cat_name,
                    "pic": cat_pic,
                    "channels": all_channels,
                })
        except Exception:
            continue
    return result


# ============================================================
#  并入的第三方源（来自「稀饭聚合」里实测可用的四个）：
#   片帝(pd) / FoFo影院(ff) / 稀饭动漫(xf) / 四源4K(sk，仅搜索)
#   小山、小鸡、橘汁新网关、河豚、找剧 实测取不到内容，已剔除；
#   原文件里的远程自更新、设备号轮换代码没有带进来。
#   代码在独立命名空间里执行，不与本文件的函数名互相干扰。
# ============================================================
XF_TAGS = (('pd', 'PDSpider', '片帝'), ('ff', 'FofoSpider', 'FoFo'),
           ('xf', 'XifanAggSpider', '稀饭'), ('sk', 'SK4KSpider', '四源'))
XF_LABEL = {t: n for t, _c, n in XF_TAGS}
# 首次启动（还没拿到各源分类表之前）导航栏用的静态分类
XF_FALLBACK = {
    'pd': [('all', '热播榜'), ('movie', '电影'), ('series', '剧集'),
           ('short_drama', '短剧'), ('anime', '动漫'), ('variety', '综艺')],
    'ff': [('dianying', '电影'), ('dianshiju', '剧集'),
           ('zongyi', '综艺'), ('dongman', '动漫')],
    'xf': [('gg_new', '日漫·最新'), ('gg_hot', '日漫·热门'),
           ('gg_score', '日漫·高分'), ('gg_us', '欧美动漫')],
}
_XF_NS = None
_XF_NS_LOCK = threading.Lock()


def _xf_lib():
    """第一次用到时才加载并入的源，不拖启动；只编译一次"""
    global _XF_NS
    if _XF_NS is None:
        with _XF_NS_LOCK:
            if _XF_NS is None:
                ns = {'__name__': 'xf_lib'}
                exec(compile(_XF_SRC, 'xf_lib', 'exec'), ns)
                _XF_NS = ns
    return _XF_NS


_XF_SRC = r'''
import base64

import gzip

import hashlib

import hmac

import json

import os

import re

import secrets

import socket

import ssl

import threading

import time

import urllib.error

import urllib.parse

import urllib.request

import uuid

import zlib

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

NL = '\n'

_CACHE_LOCK = threading.Lock()

import sys

import re

import os

import json

import time

import base64

import difflib

import tempfile

import urllib.parse

import urllib.request

import urllib.error

try:
    import http.client as http_client
except Exception:
    http_client = None

try:
    from base.spider import Spider as _SpiderBase
except Exception:
    class _SpiderBase(object):
        pass

XF_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

VIDEO_EXTS = ('.m3u8', '.mp4', '.mkv', '.flv', '.avi', '.ts', '.mov',
              '.m4v', '.webm', '.wmv', '.rmvb', '.mpd')

EXT_HOSTS = ('v.qq.com', 'qq.com', 'youku.com', 'iqiyi.com', 'bilibili.com',
             'mgtv.com', 'sohu.com', 'pptv.com', 'le.com', 'wasu.cn', '1905.com')

US = chr(31)          # 线路 flag 与原始 id 的内部分隔符

class _DummyLock(object):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

_POOL = {}

XF_CACHE = {}

_POOL_MAX = 5

_POOL_IDLE = 25.0

_CACHE_MAX = 200

_SSL = None

_SSL_READY = False

try:
    _POOL_LOCK = threading.Lock() if threading else _DummyLock()
    _CACHE_LOCK = threading.Lock() if threading else _DummyLock()
except Exception:
    _POOL_LOCK = _CACHE_LOCK = _DummyLock()

def _ssl_ctx():
    global _SSL, _SSL_READY
    if not _SSL_READY:
        _SSL_READY = True
        try:
            # TVBox 内置 Python 常缺系统根证书；这些是公开采集接口，统一不校验
            _SSL = ssl._create_unverified_context() if ssl else None
        except Exception:
            _SSL = None
    return _SSL

def xf_cache_get(key):
    try:
        with _CACHE_LOCK:
            it = XF_CACHE.get(key)
            if not it:
                return None
            if it[0] > time.time():
                return it[1]
            XF_CACHE.pop(key, None)
    except Exception:
        pass
    return None

def xf_cache_put(key, val, ttl):
    try:
        with _CACHE_LOCK:
            if len(XF_CACHE) >= _CACHE_MAX:
                now = time.time()
                for k in [k for k, v in XF_CACHE.items() if v[0] <= now]:
                    XF_CACHE.pop(k, None)
                if len(XF_CACHE) >= _CACHE_MAX:
                    XF_CACHE.clear()
            XF_CACHE[key] = (time.time() + ttl, val)
    except Exception:
        pass

def _new_conn(scheme, netloc, timeout):
    kw = {'timeout': timeout}
    if scheme == 'https':
        ctx = _ssl_ctx()
        if ctx is not None:
            kw['context'] = ctx
        return http_client.HTTPSConnection(netloc, **kw)
    return http_client.HTTPConnection(netloc, **kw)

def _pool_take(netloc):
    try:
        with _POOL_LOCK:
            lst = _POOL.get(netloc)
            now = time.time()
            while lst:
                conn, ts = lst.pop()
                if now - ts < _POOL_IDLE and getattr(conn, 'sock', None) is not None:
                    return conn
                try:
                    conn.close()
                except Exception:
                    pass
    except Exception:
        pass
    return None

def _pool_give(netloc, conn):
    try:
        with _POOL_LOCK:
            lst = _POOL.setdefault(netloc, [])
            if len(lst) < _POOL_MAX:
                lst.append((conn, time.time()))
                return
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass

def pool_clear():
    try:
        with _POOL_LOCK:
            for lst in list(_POOL.values()):
                for conn, _ in lst:
                    try:
                        conn.close()
                    except Exception:
                        pass
            _POOL.clear()
    except Exception:
        pass

def _unzip(data, enc):
    try:
        if not data or not enc:
            return data
        if 'gzip' in enc and gzip:
            return gzip.decompress(data)
        if 'deflate' in enc and zlib:
            try:
                return zlib.decompress(data)
            except Exception:
                return zlib.decompress(data, -zlib.MAX_WBITS)
    except Exception:
        pass
    return data

def _decode(data, ctype):
    cs = 'utf-8'
    try:
        m = re.search(r'charset=([\w-]+)', ctype or '')
        if m:
            cs = m.group(1)
    except Exception:
        pass
    try:
        return data.decode(cs, 'ignore')
    except Exception:
        return data.decode('utf-8', 'ignore')

def _urllib_req(url, method, data, h, timeout):
    try:
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        kw = {'timeout': timeout}
        ctx = _ssl_ctx()
        if ctx is not None:
            kw['context'] = ctx
        with urllib.request.urlopen(req, **kw) as resp:
            raw = resp.read()
            enc = (resp.headers.get('Content-Encoding') or '').lower()
            return resp.status, _decode(_unzip(raw, enc), resp.headers.get('Content-Type'))
    except urllib.error.HTTPError as e:
        try:
            raw = _unzip(e.read(), (e.headers.get('Content-Encoding') or '').lower())
            return e.code, raw.decode('utf-8', 'ignore')
        except Exception:
            return e.code, ''
    except Exception:
        return 0, ''

def request_ex(url, method='GET', body=None, headers=None, timeout=8.0, ttl=0):
    """返回 (status, text)。body 为 dict/list 时自动序列化并置 Content-Type。
    连接池按 netloc 复用；仅 2xx 会回池；短 TTL 缓存只存原始文本。"""
    try:
        p = urllib.parse.urlsplit(str(url or ''))
    except Exception:
        return 0, ''
    netloc = p.netloc
    if not netloc:
        return 0, ''
    scheme = (p.scheme or 'https').lower()
    path = (p.path or '/') + (('?' + p.query) if p.query else '')
    try:
        if any(ord(c) > 127 for c in path):
            path = urllib.parse.quote(path, safe="/?&=%:@+,~$!*'();[]")
    except Exception:
        pass

    h = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body, ensure_ascii=False).encode('utf-8')
            h.setdefault('Content-Type', 'application/json')
        elif isinstance(body, str):
            data = body.encode('utf-8')
        else:
            data = body
        if method == 'GET':
            method = 'POST'
    if gzip or zlib:
        h.setdefault('Accept-Encoding', 'gzip, deflate')
    h.setdefault('User-Agent', XF_UA)

    ck = None
    if ttl:
        ck = '%s|%s|%s|%s' % (method, url, (data or b'')[:160],
                              h.get('Authorization', ''))
        hit = xf_cache_get(ck)
        if hit is not None:
            return 200, hit

    st, txt = 0, ''
    if http_client is None:
        st, txt = _urllib_req(url, method, data, h, timeout)
    else:
        for attempt in (0, 1, 2):
            conn = _pool_take(netloc) if attempt < 2 else None
            reused = conn is not None
            if conn is None:
                try:
                    conn = _new_conn(scheme, netloc, timeout)
                except Exception:
                    break
            t0 = time.time()
            try:
                conn.request(method, path, body=data, headers=h)
                resp = conn.getresponse()
                raw = resp.read()
                enc = (resp.getheader('Content-Encoding') or '').lower()
                ctype = resp.getheader('Content-Type') or ''
                st = resp.status or 0
                txt = _decode(_unzip(raw, enc), ctype)
                if 200 <= st < 300:
                    _pool_give(netloc, conn)
                else:
                    try:
                        conn.close()
                    except Exception:
                        pass
                break
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                if reused:
                    continue
                # 真超时不重试，只有 <1.2s 的快速失败才重来
                if attempt == 0 and (time.time() - t0) < 1.2:
                    continue
                break
    if ck and 200 <= st < 300 and txt:
        xf_cache_put(ck, txt, ttl)
    return st, txt

def xf_loads(txt):
    """兼容普通 JSON / NDJSON / 前后带噪声的接口响应"""
    if not txt:
        return {}
    s = txt.strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    out = []
    for line in s.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        if isinstance(o, list):
            out += o
        elif isinstance(o, dict):
            out.append(o)
    if out:
        return out
    m = re.search(r'[\{\[].*[\}\]]', s, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return {}

def is_video(u):
    try:
        x = str(u or '').split('#')[0].split('?')[0].strip().lower()
        return any(x.endswith(e) for e in VIDEO_EXTS)
    except Exception:
        return False

def enc_url(u):
    """路径含中文/空格时百分号编码，保留 query 里的 sign 参数"""
    try:
        s = str(u or '').strip()
        if not s or all(ord(c) < 128 for c in s):
            return s
        p = urllib.parse.urlsplit(s)
        return urllib.parse.urlunsplit((
            p.scheme, p.netloc,
            urllib.parse.quote(p.path, safe="/%:@&=+$,~"),
            urllib.parse.quote(p.query, safe="=&%:/?:@+,~"), ''))
    except Exception:
        return str(u or '')

def abs_url(base, u):
    try:
        s = str(u or '').strip()
        if not s:
            return s
        if s.startswith('//'):
            return enc_url('https:' + s)
        if s.startswith('http'):
            return enc_url(s)
        return enc_url(urllib.parse.urljoin(base, s))
    except Exception:
        return u

def xf_clean_name(s):
    try:
        t = str(s or '').strip()
        t = t.replace('$', ' ').replace('#', ' ').replace('|', ' ')
        t = t.replace('\r', ' ').replace('\n', ' ')
        return re.sub(r'\s+', ' ', t).strip()
    except Exception:
        return ''

def xf_norm_title(s):
    try:
        s = str(s or '').lower()
        return re.sub(r'[\s\u3000\-—–_·:：!！?？,，.。\[\]【】()（）「」『』《》<>／/\\|+~～]', '', s)
    except Exception:
        return ''

def xf_sim(a, b):
    """标题相似度：完全相同 > 包含 > 序列相似"""
    try:
        x, y = xf_norm_title(a), xf_norm_title(b)
        if not x or not y:
            return 0.0
        if x == y:
            return 1.0
        if x in y or y in x:
            r = float(min(len(x), len(y))) / max(len(x), len(y))
            return 0.85 + 0.12 * r if r >= 0.5 else 0.0
        return difflib.SequenceMatcher(None, x, y).ratio()
    except Exception:
        return 0.0

_SEASON_RE = re.compile(
    r'(第[一二三四五六七八九十0-9]+季|season\s*[0-9]+|part\s*[0-9]+|\bs[0-9]{1,2}\b)',
    re.I)

def season_tag(s):
    try:
        m = _SEASON_RE.search(str(s or ''))
        return m.group(0).lower() if m else ''
    except Exception:
        return ''

def search_keywords(title):
    """完整标题 → 去括号/季数的核心词 → 核心词前 6 / 4 字"""
    t = str(title or '').strip()
    out = []

    def add(x):
        x = str(x or '').strip()
        if x and x not in out and len(x) >= 2:
            out.append(x)

    add(t)
    core = re.sub(r'[\[\(（【].*?[\]\)）】]', '', t)
    core = _SEASON_RE.sub('', core)
    core = re.sub(r'\s+', ' ', core).strip()
    add(core)
    for n in (6, 4):
        if len(core) > n:
            add(core[:n])
    return out

def xf_best_match(title, items, threshold=0.70):
    best, score = None, 0.0
    ts = season_tag(title)
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = it.get('vod_name') or ''
        s = xf_sim(title, name)
        cs = season_tag(name)
        if ts and cs and ts != cs:
            s *= 0.45          # 双方季数标记都存在却不一致，避免错季
        if s > score:
            best, score = it, s
    return best if score >= threshold else None

def search_best(src, title):
    """跨站译名有差异时逐级降级搜索；降级轮只接受近乎精确匹配，
    防止把第一季的线路挂到第二季上。"""
    for i, kw in enumerate(search_keywords(title)):
        try:
            items = src.search(kw)
        except Exception:
            continue
        if not items:
            continue
        pick = xf_best_match(title, items, 0.70 if i == 0 else 0.97)
        if pick:
            return pick
    return None

def enc_pid(tag, flag, pid):
    try:
        raw = ('%s%s%s' % (flag, US, pid)).encode('utf-8')
        return tag + '|' + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')
    except Exception:
        return ''

def dec_pid(s):
    try:
        tag, b = str(s).split('|', 1)
        b += '=' * ((4 - len(b) % 4) % 4)
        raw = base64.urlsafe_b64decode(b.encode('ascii')).decode('utf-8')
        flag, pid = raw.split(US, 1)
        return tag, flag, pid
    except Exception:
        return '', '', ''

def play_header(host, ref=None):
    return {'User-Agent': XF_UA, 'Referer': ref or (host + '/'),
            'Origin': host, 'Accept': '*/*',
            'Accept-Language': 'zh-CN,zh;q=0.9'}

def is_ext_link(u):
    try:
        net = urllib.parse.urlsplit(str(u or '')).netloc.lower()
        return any(net == k or net.endswith('.' + k) for k in EXT_HOSTS)
    except Exception:
        return False

def ep_label(raw, idx):
    try:
        t = str(raw or '').strip()
        if not t:
            return '第%02d集' % (idx + 1)
        if re.match(r'^[0-9]{1,4}$', t):
            return '第%02d集' % int(t)
        return t
    except Exception:
        return '第%02d集' % (idx + 1)

def as_lines(episodes):
    """把 [(集名, flag, pid)] 规整化"""
    out = []
    for e in episodes or []:
        try:
            if len(e) >= 3 and e[2]:
                out.append((xf_clean_name(e[0]) or '正片', str(e[1] or ''), str(e[2])))
        except Exception:
            pass
    return out

def _epnum(e):
    try:
        return float(e.get('episode_number') or 0)
    except Exception:
        return 0.0

class XifanSpider(object):
    """修复版：移除无效的 RSC 请求，改用 issue-web-playback 的 candidates 建线路。"""
    TAG = 'xf'
    HOST = 'https://next.xifanacg.com'
    API = 'https://api.xifanacg.com'
    KEY = 'sb_publishable_OBIVAWACIX6lPXrO98_z24_HcsmalkA'
    PAGE_SIZE = 24
    MAX_LINES = 4
    FLAG = 'xfline'

    CATEGORIES = [
        {'tid': '1', 'name': '连载新番', 'type_id': 1, 'sort': 'updated_at'},
        {'tid': '2', 'name': '完结旧番', 'type_id': 2, 'sort': 'updated_at'},
        {'tid': '3', 'name': '剧场版', 'type_id': 3, 'sort': 'updated_at'},
        {'tid': '4', 'name': '美漫', 'type_id': 4, 'sort': 'updated_at'},
        {'tid': 'hot', 'name': '热门播放', 'sort': 'view_count'},
        {'tid': 'score', 'name': '高分好评', 'sort': 'bangumi_score'},
        {'tid': 'new', 'name': '最近上新', 'sort': 'created_at'},
        {'tid': 'tv', 'name': 'TV动画', 'fmt': 'tv', 'sort': 'updated_at'},
        {'tid': 'movie', 'name': '剧场动画', 'fmt': 'movie', 'sort': 'updated_at'},
        {'tid': 'ova', 'name': 'OVA', 'fmt': 'ova', 'sort': 'updated_at'},
        {'tid': 'web', 'name': 'WEB动画', 'fmt': 'web', 'sort': 'updated_at'},
        {'tid': 'fin', 'name': '已完结', 'finished': True, 'sort': 'updated_at'},
        {'tid': 'ing', 'name': '连载中', 'finished': False, 'sort': 'updated_at'},
        {'tid': 'y2026', 'name': '2026年', 'year': 2026, 'sort': 'updated_at'},
        {'tid': 'y2025', 'name': '2025年', 'year': 2025, 'sort': 'updated_at'},
        {'tid': 'y2024', 'name': '2024年', 'year': 2024, 'sort': 'updated_at'},
        {'tid': 'y2023', 'name': '2023年', 'year': 2023, 'sort': 'updated_at'},
    ]
    TID_ALIAS = {
        '0': '1', 'all': '1', 'ongoing': '1', 'anime': '1',
        'finished': '2', 'theater': '3', 'western': '4', 'drama': 'tv',
    }

    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.host = str(cfg.get('host') or self.HOST).rstrip('/')
        self.api = str(cfg.get('api') or self.API).rstrip('/')
        self.key = str(cfg.get('key') or self.KEY)
        try:
            self.timeout = float(cfg.get('timeout') or 4)
        except Exception:
            self.timeout = 4.0
        # 健康标记：连续网络层失败就临时下线，别再让首页/分类每次白等超时
        self._fails = 0
        self._cool = 0.0
        self.alive = True

    def _mark(self, ok):
        if ok:
            self._fails = 0
            self.alive = True
            return
        self._fails += 1
        if self._fails >= 1:
            self.alive = False
            self._cool = time.time() + 120

    def health(self):
        """冷却期过后自动试探恢复。"""
        if not self.alive and time.time() > self._cool:
            self.alive = True
            self._fails = 0
        return self.alive

    def hdr(self, ref=None):
        return {
            'User-Agent': XF_UA,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': ref or (self.host + '/'),
            'Origin': self.host,
            'x-platform': 'web',
            'x-requested-with': 'XMLHttpRequest',
            'apikey': self.key,
            'authorization': 'Bearer ' + self.key,
            'x-client-info': 'supabase-ssr/0.10.3 createBrowserClient',
            'content-profile': 'public',
            'Accept-Encoding': 'gzip, deflate',
        }

    def get(self, path, params=None, ttl=0):
        url = self.api + path
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
        st, txt = request_ex(url, 'GET', headers=self.hdr(),
                             timeout=self.timeout, ttl=ttl)
        self._mark(bool(st))
        return xf_loads(txt) if st and st < 400 else {}

    def post(self, path, body, ttl=0):
        st, txt = request_ex(self.api + path, 'POST', body=body,
                             headers=self.hdr(), timeout=self.timeout, ttl=ttl)
        self._mark(bool(st))
        return xf_loads(txt) if st and st < 400 else {}

    def cat(self, tid):
        t = str(tid or '').strip()
        t = self.TID_ALIAS.get(t.lower(), t)
        for c in self.CATEGORIES:
            if c['tid'] == t:
                return c
        return {'tid': t}

    def query(self, tid, pg, ext=None, kw=''):
        c = self.cat(tid)
        ext = ext if isinstance(ext, dict) else {}
        page = int(pg) if str(pg or '').isdigit() and int(pg) > 0 else 1
        q = {'page_number': page, 'items_per_page': self.PAGE_SIZE,
             'sort_by': c.get('sort') or 'updated_at', 'sort_order': 'desc',
             'filter_only_published': True}
        if kw:
            q['search_term'] = str(kw).strip()
        if c.get('type_id'):
            q['filter_type_id'] = c['type_id']
        if c.get('fmt'):
            q['filter_format'] = c['fmt']
        if 'finished' in c:
            q['filter_is_finished'] = c['finished']
        if c.get('year'):
            q['filter_release_year'] = c['year']
        for k, dst in (('sort_by', 'sort_by'), ('sort_order', 'sort_order'),
                       ('year', 'filter_release_year'),
                       ('type_id', 'filter_type_id'), ('format', 'filter_format')):
            if ext.get(k) not in (None, ''):
                q[dst] = ext[k]
        return q

    def rpc(self, tid, pg, ext=None, kw='', ttl=0):
        arr = self.post('/rest/v1/rpc/search_animes',
                        self.query(tid, pg, ext, kw), ttl=ttl)
        if not isinstance(arr, list):
            return [], 0
        total = 0
        try:
            total = int(arr[0].get('total_count') or 0) if arr else 0
        except Exception:
            total = 0
        return arr, total

    def vod(self, it):
        try:
            if not isinstance(it, dict):
                return None
            aid = it.get('id')
            if aid in (None, ''):
                return None
            # img2 走 AWS 新加坡，国内实测超时；img 是 Cloudflare 同路径可直出
            pic = str(it.get('cover_url') or '').replace(
                'img2.xfmanga.top', 'img.xfmanga.top')
            cur = it.get('current_episodes') or 0
            tot = it.get('total_episodes') or 0
            remark = ''
            if it.get('is_finished'):
                remark = ('全%d集' % tot) if tot else '已完结'
            elif cur:
                remark = ('更新至%d集' % cur) + (('/%d' % tot) if tot and tot > cur else '')
            desc = str(it.get('description') or '')
            tags = it.get('meta_tags') or []
            if isinstance(tags, list) and tags:
                desc = (desc + NL + '标签：' + ' / '.join([str(t) for t in tags[:8]])).strip()
            actors = it.get('actors')
            return {
                'vod_id': str(aid),
                'vod_name': str(it.get('title') or it.get('title_original') or ''),
                'vod_pic': pic,
                'vod_remarks': remark,
                'vod_year': str(it.get('release_year') or ''),
                'vod_area': str(it.get('region') or ''),
                'vod_lang': '日语',
                'vod_actor': ('、'.join([str(a) for a in actors[:6]])
                              if isinstance(actors, list) else ''),
                'vod_director': str(it.get('director') or ''),
                'vod_score': str(it.get('bangumi_score') or ''),
                'vod_content': desc,
                'vod_tag': '',
            }
        except Exception:
            return None

    def vod_list(self, arr):
        out = []
        for it in arr or []:
            v = self.vod(it)
            if v:
                out.append(v)
        return out

    def filters(self):
        years = [{'n': '全部', 'v': ''}]
        years += [{'n': str(y), 'v': str(y)} for y in range(2026, 2018, -1)]
        sorts = [{'n': '最近更新', 'v': ''},
                 {'n': '最多播放', 'v': 'view_count'},
                 {'n': '高分好评', 'v': 'bangumi_score'},
                 {'n': '最近上新', 'v': 'created_at'}]
        out = {}
        for c in self.CATEGORIES:
            out[c['tid']] = [{'key': 'sort_by', 'name': '排序', 'value': sorts},
                             {'key': 'year', 'name': '年份', 'value': years}]
        return out

    def homeContent(self, filter):
        classes = [{'type_id': c['tid'], 'type_name': c['name']}
                   for c in self.CATEGORIES]
        try:
            arr, _ = self.rpc('1', 1, None, '', ttl=90)
            vlist = self.vod_list(arr)[:18]
            if len(vlist) < 8:
                more, _ = self.rpc('3', 1, None, '', ttl=90)
                vlist += self.vod_list(more)[:10]
        except Exception:
            vlist = []
        return {'class': classes, 'filters': self.filters() if filter else {},
                'list': vlist}

    def homeVideoContent(self):
        try:
            arr, _ = self.rpc('new', 1, None, '', ttl=90)
            vlist = self.vod_list(arr)
            if not vlist:
                arr, _ = self.rpc('1', 1, None, '', ttl=90)
                vlist = self.vod_list(arr)
            return {'list': vlist}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        try:
            arr, total = self.rpc(tid, pg, ext, '', ttl=60)
            vlist = self.vod_list(arr)
            page = int(pg) if str(pg or '').isdigit() and int(pg) > 0 else 1
            if total:
                pagecount = (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE
            else:
                pagecount = 9999 if vlist else 1
            return {'list': vlist, 'page': page,
                    'pagecount': max(pagecount, page),
                    'limit': self.PAGE_SIZE, 'total': total or len(vlist)}
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1,
                    'limit': self.PAGE_SIZE, 'total': 0}

    def searchContent(self, key, quick, pg='1'):
        word = str(key or '').strip()
        if not word:
            return {'list': []}
        try:
            page = 1 if quick else (int(pg) if str(pg or '').isdigit() else 1)
            arr, _ = self.rpc('', page, None, word, ttl=30)
            return {'list': self.vod_list(arr)}
        except Exception:
            return {'list': []}

    def search(self, kw, page=1):
        """统一接口：按标题查本站条目（供诊断 / 跨源匹配使用）"""
        try:
            arr, _ = self.rpc('', page, None, kw, ttl=30)
            return self.vod_list(arr)
        except Exception:
            return []

    def match_lines(self, title):
        # 首页源本身就是元数据来源，详情直接由 detail() 产出线路
        return []

    def anime_eps(self, aid):
        """详情 + 剧集一次取回；嵌套 select 失败时回退成两次单独请求"""
        try:
            arr = self.get('/rest/v1/animes', {
                'id': 'eq.' + str(aid),
                'select': '*,episodes(id,episode_number,title,kind,release_date,duration_seconds)',
                'limit': 1}, ttl=120)
            if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                it = arr[0]
                eps = it.pop('episodes', None) or []
                if isinstance(eps, list) and eps:
                    eps.sort(key=_epnum)
                    return it, [e for e in eps if isinstance(e, dict) and e.get('id')]
        except Exception:
            pass
        plain = self.get('/rest/v1/animes',
                         {'id': 'eq.' + str(aid), 'select': '*', 'limit': 1}, ttl=120)
        it = plain[0] if isinstance(plain, list) and plain and isinstance(plain[0], dict) else {}
        arr = self.get('/rest/v1/episodes', {
            'anime_id': 'eq.' + str(aid),
            'select': 'id,episode_number,title,kind,release_date,duration_seconds',
            'order': 'episode_number.asc', 'limit': 2000}, ttl=300)
        eps = arr if isinstance(arr, list) else []
        return it, [e for e in eps if isinstance(e, dict) and e.get('id')]

    def ep_name(self, ep, idx):
        try:
            num = int(float(ep.get('episode_number') or (idx + 1)))
        except Exception:
            num = idx + 1
        t = str(ep.get('title') or '').strip()
        return xf_clean_name(('第%02d集 %s' % (num, t)) if t else ('第%02d集' % num))

    def source_lines(self, aid, eps):
        """【核心修复】用第一集取流响应的 candidates 枚举真实线路。
        旧版解析 Next.js RSC payload，实测该页已无 sources 数据且耗时 10.6s。"""
        out = []
        eids = [e.get('id') for e in eps if e.get('id')]
        if not eids:
            return out
        try:
            first_eid = int(eids[0])
        except Exception:
            return out
        d = self.post('/functions/v1/issue-web-playback',
                      {'action': 'fallback', 'episode_id': first_eid}, ttl=180)
        cands = d.get('candidates') if isinstance(d, dict) else None
        if not isinstance(cands, list) or not cands:
            cands = [{'source_id': 0, 'source_name': '稀饭线路'}]
        used = {}
        for c in cands[:self.MAX_LINES]:
            if not isinstance(c, dict):
                continue
            try:
                sid = int(c.get('source_id') or 0)
            except Exception:
                sid = 0
            base = xf_clean_name(c.get('source_name') or c.get('source_code') or '稀饭线路') or '稀饭线路'
            name = base
            if name in used:
                used[name] += 1
                name = '%s·%d' % (base, used[name])
            else:
                used[name] = 1
            items = []
            for i, e in enumerate(eps):
                eid = e.get('id')
                if not eid:
                    continue
                items.append((self.ep_name(e, i), self.FLAG,
                              '%s|%s|%s' % (aid, eid, sid)))
            if items:
                out.append({'name': name, 'eps': as_lines(items)})
        return out

    def detail(self, aid):
        info, eps = self.anime_eps(aid)
        v = self.vod(info) or {'vod_id': aid}
        v['vod_id'] = aid
        if not v.get('vod_name'):
            v['vod_name'] = '稀饭动漫 %s' % aid
        v['vod_pubdate'] = str(info.get('release_date') or '')
        lines = self.source_lines(aid, eps)
        if eps:
            page = '%s/anime/%s/play/%s' % (self.host, aid, eps[0].get('id'))
            lines.append({'name': '网页解析',
                          'eps': [('正片', 'xfpage', 'playpage:' + page)]})
        return v, lines

    def fetch_playable(self, eid, sid):
        """按线路 source_id 取流；不缓存（url 带时效性 sign）"""
        try:
            eid_i = int(eid)
        except Exception:
            return ''
        body = {'action': 'fallback', 'episode_id': eid_i}
        try:
            if str(sid) not in ('', '0', 'None'):
                body['source_id'] = int(sid)
        except Exception:
            pass
        d = self.post('/functions/v1/issue-web-playback', body)
        u = str((d or {}).get('url') or '') if isinstance(d, dict) else ''
        if not u and body.get('source_id'):
            d2 = self.post('/functions/v1/issue-web-playback',
                           {'action': 'fallback', 'episode_id': eid_i})
            u = str((d2 or {}).get('url') or '') if isinstance(d2, dict) else ''
        return enc_url(u)

    def play(self, flag, pid):
        res = {'parse': 0, 'jx': 0, 'url': '', 'header': play_header(self.host)}
        raw = str(pid or '').strip()
        if not raw:
            return res
        if raw.startswith('playpage:'):
            page = raw[len('playpage:'):]
            return {'parse': 1, 'jx': 1, 'url': page,
                    'header': play_header(self.host, page)}
        if raw.startswith('http') or raw.startswith('//'):
            u = ('https:' + raw) if raw.startswith('//') else raw
            res['url'] = enc_url(u) if is_video(u) else u
            return res
        m = re.match(r'^([0-9]+)\|([0-9]+)\|([0-9]+)$', raw)
        if m:
            url = self.fetch_playable(m.group(2), m.group(3))
            if url:
                res['url'] = url
                return res
            page = '%s/anime/%s/play/%s' % (self.host, m.group(1), m.group(2))
            return {'parse': 1, 'jx': 1, 'url': page,
                    'header': play_header(self.host, page)}
        if raw.isdigit():
            url = self.fetch_playable(raw, 0)
            if url:
                res['url'] = url
        return res

class GirigiriSpider(object):
    TAG = 'gg'
    HOST = 'https://ani.girigirilove.com'
    API = 'https://m3u8.girigirilove.com/api.php'
    IMG = 'https://jpg.girigirilove.com'
    PAGE_SIZE = 24
    MAX_LINES = 4
    LINE_NAME = {'cht': '繁中字幕', 'chs': '简中字幕', 'cht,chs': '繁简双字'}

    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.host = str(cfg.get('giri_host') or self.HOST).rstrip('/')
        self.api = str(cfg.get('giri_api') or self.API).rstrip('/')
        try:
            self.timeout = float(cfg.get('timeout') or 6)
        except Exception:
            self.timeout = 6.0

    def hdr(self, ref=None):
        return {'User-Agent': XF_UA, 'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Referer': ref or (self.host + '/'), 'Origin': self.host,
                'x-platform': 'web', 'x-requested-with': 'XMLHttpRequest',
                'Accept-Encoding': 'gzip, deflate'}

    def call(self, path, params=None, ttl=0):
        url = self.api + path
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
        st, txt = request_ex(url, 'GET', headers=self.hdr(),
                             timeout=self.timeout, ttl=ttl)
        return xf_loads(txt) if st and st < 400 else {}

    def pic(self, p):
        try:
            s = str(p or '').strip()
            if not s:
                return ''
            if s.startswith('//'):
                return 'https:' + s
            if s.startswith('http'):
                return s
            return self.IMG + '/' + s.lstrip('/')
        except Exception:
            return ''

    def vod(self, it):
        try:
            if not isinstance(it, dict):
                return None
            vid = it.get('vod_id')
            if vid in (None, ''):
                return None
            desc = str(it.get('vod_blurb') or it.get('vod_content') or '')
            cls = it.get('vod_class') or ''
            if cls and isinstance(cls, str):
                desc = (desc + NL + '类型：' + cls.replace(',', ' / ')).strip()
            return {'vod_id': str(vid),
                    'vod_name': str(it.get('vod_name') or ''),
                    'vod_pic': self.pic(it.get('vod_pic')),
                    'vod_remarks': str(it.get('vod_remarks') or ''),
                    'vod_year': str(it.get('vod_year') or ''),
                    'vod_area': str(it.get('vod_area') or ''),
                    'vod_lang': str(it.get('vod_lang') or ''),
                    'vod_content': desc}
        except Exception:
            return None

    def vod_list(self, arr):
        out = []
        for it in arr or []:
            v = self.vod(it)
            if v:
                out.append(v)
        return out

    def list_params(self, page, kw=''):
        q = {'type_id': 2, 'offset': (max(1, page) - 1) * self.PAGE_SIZE,
             'limit': self.PAGE_SIZE, 'vod_name': '', 'vod_area': '',
             'vod_year': '', 'orderby': '', 'vod_class': '', 'vod_lang': '',
             'vod_version': '', 'vod_state': '', 'vod_weekday': '',
             'vod_letter': '', 'vod_tag': '', 'user_id': ''}
        if kw:
            q['vod_name'] = str(kw).strip()
            q.pop('type_id', None)   # 搜索时带 type_id（哪怕空串）会返回 total=0
        return q

    # ---------- 备用主源（xifanacg 的 Supabase API 挂掉时顶上） ----------
    # 实测该 API 的 /Vod/get_list 支持 type_id + offset 翻页 + orderby 排序，
    # type_id=2 日漫 3147 条、type_id=3 欧美 38 条，orderby 可选 ''/hits/score。
    CATS = [
        {'type_id': 'gg_new', 'type_name': '日漫·最新'},
        {'type_id': 'gg_hot', 'type_name': '日漫·热门'},
        {'type_id': 'gg_score', 'type_name': '日漫·高分'},
        {'type_id': 'gg_us', 'type_name': '欧美动漫'},
    ]
    CAT_RULE = {'gg_new': (2, ''), 'gg_hot': (2, 'hits'),
                'gg_score': (2, 'score'), 'gg_us': (3, '')}

    def _q(self, tid, pg):
        type_id, orderby = self.CAT_RULE.get(str(tid or 'gg_new').strip(), (2, ''))
        page = int(pg) if str(pg or '').isdigit() and int(pg) > 0 else 1
        return {'type_id': type_id, 'offset': (page - 1) * self.PAGE_SIZE,
                'limit': self.PAGE_SIZE, 'vod_name': '', 'vod_area': '',
                'vod_year': '', 'orderby': orderby, 'vod_class': '',
                'vod_lang': '', 'vod_version': '', 'vod_state': '',
                'vod_weekday': '', 'vod_letter': '', 'vod_tag': '', 'user_id': ''}

    def _rows(self, q, ttl=0):
        d = self.call('/Vod/get_list', q, ttl=ttl)
        info = d.get('info') if isinstance(d.get('info'), dict) else {}
        rows = info.get('rows') if isinstance(info.get('rows'), list) else []
        try:
            total = int(info.get('total') or 0)
        except Exception:
            total = 0
        return rows, total

    def homeContent(self, filter=False):
        classes = [{'type_id': c['type_id'], 'type_name': c['type_name']}
                   for c in self.CATS]
        filters = {}
        for c in self.CATS:
            filters[c['type_id']] = [{
                'key': 'orderby', 'name': '排序',
                'value': [{'n': '默认', 'v': ''}, {'n': '最热', 'v': 'hits'},
                          {'n': '评分', 'v': 'score'}]}]
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        rows, _ = self._rows(self._q('gg_new', 1), ttl=120)
        return {'list': self.vod_list(rows)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg or '').isdigit() and int(pg) > 0 else 1
        q = self._q(tid, page)
        if isinstance(extend, dict) and extend.get('orderby') not in (None, ''):
            q['orderby'] = str(extend['orderby'])
        rows, total = self._rows(q)
        items = self.vod_list(rows)
        pagecount = (max(1, (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
                     if total else page)
        return {'list': items, 'total': total or len(items),
                'page': page, 'pagecount': pagecount}

    def searchContent(self, key, quick, pg='1'):
        page = int(pg) if str(pg or '').isdigit() and int(pg) > 0 else 1
        items = self.search(key, page)
        return {'list': items, 'total': len(items), 'page': page,
                'pagecount': page}

    def detail(self, vid):
        """→ (vod, 线路列表)。vod_id 带 'g:' 前缀，门面据此区分来源、避免与 xf 的 id 撞车。"""
        vid = str(vid or '').strip()
        d = self.call('/Vod/get_detail', {'vod_id': vid}, ttl=180)
        info = d.get('info') if isinstance(d.get('info'), dict) else {}
        vod = self.vod(info) if info else None
        if not vod:
            vod = {'vod_id': vid, 'vod_name': vid, 'vod_pic': '', 'vod_remarks': ''}
        vod['vod_id'] = 'g:' + vid
        return vod, self.lines(vid)

    def search(self, kw, page=1):
        d = self.call('/Vod/get_list', self.list_params(page, kw), ttl=30)
        info = d.get('info') if isinstance(d.get('info'), dict) else {}
        rows = info.get('rows') if isinstance(info.get('rows'), list) else []
        return self.vod_list(rows)

    def match_lines(self, title):
        pick = search_best(self, title)
        if not pick:
            return []
        return self.lines(str(pick.get('vod_id')))

    def lines(self, vid):
        d = self.call('/Vod/get_detail', {'vod_id': vid}, ttl=180)
        info = d.get('info') if isinstance(d.get('info'), dict) else {}
        froms = str(info.get('vod_play_from') or '').split('$$$')
        segs = str(info.get('vod_play_url') or '').split('$$$')
        out, used = [], {}
        for i, seg in enumerate(segs):
            code = froms[i] if i < len(froms) else ''
            base = (self.LINE_NAME.get(str(code or '').strip().lower())
                    or xf_clean_name(code) or '线路')
            name = base
            if name in used:
                used[name] += 1
                name = '%s·%d' % (base, used[name])
            else:
                used[name] = 1
            items = []
            for j, part in enumerate(seg.split('#')):
                part = part.strip()
                if not part:
                    continue
                if '$' in part:
                    t, u = part.split('$', 1)
                else:
                    t, u = '', part
                u = u.strip()
                if not u or not is_video(u):
                    continue
                items.append((ep_label(t, j), name, u))
            if items:
                out.append({'name': name, 'eps': as_lines(items)})
            if len(out) >= self.MAX_LINES:
                break
        return out

    def play(self, flag, pid):
        res = {'parse': 0, 'jx': 0, 'url': '', 'header': play_header(self.host)}
        raw = str(pid or '').strip()
        if not raw:
            return res
        if raw.startswith('page:'):
            page = raw[5:]
            return {'parse': 1, 'jx': 1, 'url': page,
                    'header': play_header(self.host, page)}
        if raw.startswith('http') or raw.startswith('//'):
            u = ('https:' + raw) if raw.startswith('//') else raw
            if is_video(u):
                res['url'] = enc_url(u)
            elif is_ext_link(u):
                res.update({'parse': 1, 'jx': 1, 'url': u,
                            'header': play_header(self.host, u)})
            else:
                res['url'] = u
            return res
        if raw.isdigit():
            d = self.call('/Vod/get_detail', {'vod_id': raw}, ttl=180)
            info = d.get('info') if isinstance(d.get('info'), dict) else {}
            for seg in str(info.get('vod_play_url') or '').split('$$$'):
                for part in seg.split('#'):
                    if '$' in part:
                        u = part.split('$', 1)[1].strip()
                        if is_video(u):
                            res['url'] = enc_url(u)
                            return res
        return res

class CycaniSpider(object):
    TAG = 'cy'
    HOST = 'https://www.cycani.org'
    PAGE_SIZE = 18
    MAX_LINES = 3
    APP_NAME = 'cyc_web'
    APP_VERSION = 'cycweb'
    TIME_ZONE = 'Asia/Shanghai'

    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.host = str(cfg.get('cyc_host') or self.HOST).rstrip('/')
        self.api = str(cfg.get('cyc_api') or (self.host + '/api')).rstrip('/')
        try:
            self.timeout = float(cfg.get('timeout') or 8)
        except Exception:
            self.timeout = 8.0
        self.username = str(cfg.get('cyc_username') or '').strip()
        self.password = str(cfg.get('cyc_password') or '').strip()
        # 旧脚本里硬编码的 Token 已于 2026-11-04 过期且无法 refresh，此处不再内置
        self.token = self._norm(str(cfg.get('cyc_token') or '').strip())
        if not self.token:
            self.token = self._load_auth()

    # ---- Token ----
    def _auth_path(self):
        try:
            return os.path.join(tempfile.gettempdir(), '.cyc_auth.json')
        except Exception:
            return ''

    def _load_auth(self):
        try:
            p = self._auth_path()
            if p and os.path.isfile(p):
                with open(p, 'r', encoding='utf-8') as f:
                    d = json.load(f)
                return self._norm(str(d.get('token') or ''))
        except Exception:
            pass
        return ''

    def _save_auth(self):
        try:
            p = self._auth_path()
            if p and self.token:
                with open(p, 'w', encoding='utf-8') as f:
                    json.dump({'token': self.token, 'username': self.username},
                              f, ensure_ascii=False)
        except Exception:
            pass

    @staticmethod
    def _norm(t):
        s = str(t or '').strip()
        if s.lower().startswith('bearer '):
            s = s[7:].strip()
        return s

    @staticmethod
    def _jwt_exp(tok):
        try:
            p = str(tok or '').split('.')[1]
            p += '=' * ((4 - len(p) % 4) % 4)
            d = json.loads(base64.urlsafe_b64decode(p.encode('ascii')).decode('utf-8', 'ignore'))
            return float(d.get('exp') or 0)
        except Exception:
            return 0

    def _token_ok(self):
        if not self.token:
            return False
        exp = self._jwt_exp(self.token)
        return not (exp and exp < time.time() + 60)

    def logged_in(self):
        return self._token_ok()

    def _take_token(self, j):
        d = j.get('data') if isinstance(j, dict) else None
        if isinstance(d, dict):
            return self._norm(str(d.get('token') or ''))
        return self._norm(str((j or {}).get('token') or '')) if isinstance(j, dict) else ''

    def _login(self):
        if not self.username or not self.password:
            return False
        try:
            st, txt = request_ex(
                self.api + '/auth/login', 'POST',
                body={'username': self.username, 'password': self.password},
                headers=self.hdr(), timeout=self.timeout)
            tok = self._take_token(xf_loads(txt))
            if tok:
                self.token = tok
                self._save_auth()
                return True
        except Exception:
            pass
        return False

    def _refresh(self):
        if not self.token:
            return False
        try:
            st, txt = request_ex(self.api + '/auth/refresh', 'POST', body={},
                                 headers=self.hdr(auth=True), timeout=self.timeout)
            tok = self._take_token(xf_loads(txt))
            if tok:
                self.token = tok
                self._save_auth()
                return True
        except Exception:
            pass
        return False

    def _ensure_token(self):
        if self._token_ok():
            exp = self._jwt_exp(self.token)
            if exp and exp - time.time() < 259200:
                self._refresh()
            return True
        if self.token and self._refresh():
            return True
        return self._login()

    # ---- HTTP / API ----
    def hdr(self, auth=False, ref=None):
        h = {'User-Agent': XF_UA, 'Accept': 'application/json',
             'X-App-Name': self.APP_NAME, 'X-App-Version': self.APP_VERSION,
             'X-Time-Zone': self.TIME_ZONE,
             'Referer': ref or (self.host + '/'), 'Origin': self.host,
             'Accept-Encoding': 'gzip, deflate'}
        if auth and self.token:
            h['Authorization'] = 'Bearer ' + self.token
        return h

    def call(self, path, params=None, auth=False, ttl=0):
        url = self.api + path
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
        st, txt = request_ex(url, 'GET', headers=self.hdr(auth),
                             timeout=self.timeout, ttl=ttl)
        if auth and st == 401 and self._ensure_token():
            st, txt = request_ex(url, 'GET', headers=self.hdr(auth),
                                 timeout=self.timeout)
        j = xf_loads(txt)
        if isinstance(j, dict) and 'data' in j:
            d = j.get('data')
            return d if isinstance(d, dict) else {}
        return j if isinstance(j, dict) else {}

    def card(self, it):
        try:
            if not isinstance(it, dict):
                return None
            vid = it.get('video_id') or it.get('id')
            if vid in (None, ''):
                return None
            remark = str(it.get('remarks') or '')
            if not remark:
                total = it.get('total')
                if isinstance(total, int) and total > 1:
                    remark = ('全%d集' % total) if it.get('completed') else ('更新至%d集' % total)
            return {'vod_id': str(vid),
                    'vod_name': str(it.get('title') or ''),
                    'vod_pic': str(it.get('cover_url') or ''),
                    'vod_remarks': remark}
        except Exception:
            return None

    def card_list(self, arr):
        out = []
        for it in arr or []:
            v = self.card(it)
            if v:
                out.append(v)
        return out

    def search(self, kw):
        d = self.call('/videos/search',
                     {'q': str(kw), 'page': 1, 'page_size': self.PAGE_SIZE}, ttl=30)
        items = d.get('list') if isinstance(d, dict) else []
        return self.card_list(items if isinstance(items, list) else [])

    def sections(self, vid, code):
        out, seen = [], set()
        base = '/videos/%s/sections' % urllib.parse.quote(str(vid), safe='')
        for page in range(1, 6):
            d = self.call(base, {'player_code': code, 'page': page, 'page_size': 100},
                         ttl=180)
            arr = d.get('list') if isinstance(d, dict) else []
            if not isinstance(arr, list) or not arr:
                break
            added = 0
            for s in arr:
                if not isinstance(s, dict):
                    continue
                sid = str(s.get('id') or '')
                if not sid or sid in seen:
                    continue
                seen.add(sid)
                out.append({'id': sid, 'title': str(s.get('title') or '')})
                added += 1
            if added == 0 or len(arr) < 100:
                break
        return out

    def match_lines(self, title):
        pick = search_best(self, title)
        if not pick:
            return []
        return self.lines(str(pick.get('vod_id')))

    def lines(self, vid):
        d = self.call('/videos/%s' % urllib.parse.quote(str(vid), safe=''), ttl=120)
        srcs = d.get('play_from') if isinstance(d.get('play_from'), list) else []
        if not srcs:
            srcs = [{'code': 'cychub', 'title': '默认线路'}]
        out = []
        for s in srcs[:self.MAX_LINES]:
            if not isinstance(s, dict):
                continue
            code = str(s.get('code') or '')
            if not code:
                continue
            name = xf_clean_name(s.get('title') or code) or code
            items = []
            for i, sec in enumerate(self.sections(vid, code)):
                t = xf_clean_name(sec.get('title')) or ('第%d集' % (i + 1))
                items.append((t, name, sec['id']))
            if items:
                out.append({'name': name, 'eps': as_lines(items)})
        return out

    def play(self, flag, pid):
        res = {'parse': 0, 'jx': 0, 'url': '', 'header': play_header(self.host)}
        raw = str(pid or '').strip()
        if not raw:
            return res
        if raw.startswith('http') or raw.startswith('//'):
            u = ('https:' + raw) if raw.startswith('//') else raw
            res['url'] = enc_url(u) if is_video(u) else u
            return res
        d = self.call('/v2/sections/%s/play-url' %
                     urllib.parse.quote(raw, safe=''), auth=True)
        u = str((d or {}).get('url') or '') if isinstance(d, dict) else ''
        if not u:
            return res
        if u.startswith('//'):
            u = 'https:' + u
        if is_ext_link(u):
            res.update({'parse': 1, 'jx': 1, 'url': u,
                        'header': play_header(self.host, u)})
        else:
            res['url'] = enc_url(u)
        return res

class OmoFunSpider(object):
    TAG = 'om'
    HOSTS = ['https://omofun.in', 'https://omofun2.com']
    MAX_LINES = 4

    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.host = str(cfg.get('omo_host') or self.HOSTS[0]).rstrip('/')
        try:
            self.timeout = float(cfg.get('timeout') or 7)
        except Exception:
            self.timeout = 7.0
        self._dead = {}

    def hdr(self, ref=None):
        return {'User-Agent': XF_UA,
                'Accept': 'text/html,application/xhtml+xml,application/json, text/javascript, */*; q=0.01',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Referer': ref or (self.host + '/'),
                'x-platform': 'web',
                'x-requested-with': 'XMLHttpRequest',
                'Accept-Encoding': 'gzip, deflate'}

    def get(self, path, ttl=0, valid=None):
        key = 'omo:' + path
        if ttl:
            hit = xf_cache_get(key)
            if hit is not None:
                return hit
        hosts = [self.host] + [h for h in self.HOSTS if h != self.host]
        for h in hosts:
            if self._dead.get(h, 0) > time.time():
                continue
            st, txt = request_ex(h + path, 'GET', headers=self.hdr(h + '/'),
                                 timeout=self.timeout)
            if st and 200 <= st < 300 and txt and (not valid or valid in txt):
                self._dead.pop(h, None)
                if ttl:
                    xf_cache_put(key, txt, ttl)
                return txt
            self._dead[h] = time.time() + 60
        return ''

    def _abs(self, u):
        if not u:
            return ''
        if str(u).startswith('http'):
            return u
        return self.host + str(u)

    def parse_items(self, html):
        out = []
        try:
            blocks = re.findall(
                r'<a href="(/vod/detail/([0-9]+)\.html)"[^>]*title="([^"]*)"[^>]*class="[^"]*module-poster-item[^"]*"[^>]*>(.*?)(?=<a href="/vod/detail/|</div>\s*<div class="module-main|<div class="module-foot|$)',
                html, re.S)
            for href, vid, title, blk in blocks:
                if not title:
                    m = re.search(r'module-poster-item-title">\s*([^<]+)', blk)
                    title = m.group(1).strip() if m else ''
                m = re.search(r'module-item-note">\s*([^<]*)', blk)
                note = m.group(1).strip() if m else ''
                m = re.search(r'data-original="([^"]+)"', blk)
                pic = m.group(1) if m else ''
                out.append({'vod_id': vid, 'vod_name': title.strip(),
                            'vod_pic': self._abs(pic), 'vod_remarks': note})
        except Exception:
            pass
        if not out:
            try:
                blocks = re.findall(
                    r'<div class="module-card-item module-item">(.*?)(?=<div class="module-card-item module-item">|$)',
                    html, re.S)
                for blk in blocks:
                    m = re.search(r'href="/vod/detail/([0-9]+)\.html"', blk)
                    if not m:
                        continue
                    m2 = re.search(r'module-card-item-title">\s*<a[^>]*>\s*<strong>([^<]+)</strong>', blk)
                    title = m2.group(1).strip() if m2 else ''
                    m3 = re.search(r'data-original="([^"]+)"', blk)
                    pic = m3.group(1) if m3 else ''
                    m4 = re.search(r'module-item-note">\s*([^<]*)', blk)
                    note = m4.group(1).strip() if m4 else ''
                    out.append({'vod_id': m.group(1), 'vod_name': title,
                                'vod_pic': self._abs(pic), 'vod_remarks': note})
            except Exception:
                pass
        return out

    def dyn(self, vid, ep):
        e = str(ep or '').strip()
        if not e.startswith('ep'):
            e = 'ep' + e
        return xf_loads(self.get('/_dyn_plays/%s/%s' % (vid, e), ttl=180))

    def search(self, kw):
        path = '/vod/search.html?wd=%s&page=1' % urllib.parse.quote(str(kw))
        return self.parse_items(self.get(path, ttl=30, valid='/vod/'))

    def match_lines(self, title):
        pick = search_best(self, title)
        if not pick:
            return []
        return self.lines(str(pick.get('vod_id')))

    def lines(self, vid):
        html = self.get('/vod/detail/%s.html' % vid, ttl=180, valid='/vod/')
        if not html:
            return []
        eps = re.findall(
            r'<a class="module-play-list-link" href="/vod/play/([0-9]+)/ep([0-9]+)\.html"[^>]*>\s*<span>([^<]+)</span>',
            html)
        if not eps:
            eps = [(v, e, t) for v, e, t in re.findall(
                r'href="/vod/play/([0-9]+)/ep([0-9]+)\.html"[^>]*>\s*(?:<span>)?([^<]+)', html)]
        seen, ep_list = set(), []
        for v, e, t in eps:
            k = (v, e)
            if k in seen:
                continue
            seen.add(k)
            ep_list.append((v, e, xf_clean_name(t) or '正片'))
        if not ep_list:
            ep_list = [(vid, '1', 'HD')]

        plays = self.dyn(vid, ep_list[0][1]).get('video_plays') or []
        sites = []
        for p in plays:
            if not isinstance(p, dict):
                continue
            u = p.get('play_data') or ''
            if u and is_video(u):
                s = xf_clean_name(p.get('src_site') or '线路')
                if s and s not in sites:
                    sites.append(s)
        sites = sorted(sites)[:self.MAX_LINES] or ['OmoFun解析']
        out = []
        for s in sites:
            items = [(t, s, '%s/ep%s' % (v, e)) for v, e, t in ep_list]
            out.append({'name': s, 'eps': as_lines(items)})
        return out

    def play(self, flag, pid):
        res = {'parse': 0, 'jx': 0, 'url': '', 'header': play_header(self.host)}
        raw = str(pid or '').strip().replace('!parse', '')
        if not raw:
            return res
        parts = raw.split('/')
        if len(parts) == 2:
            vid, ep = parts
        elif len(parts) >= 3:
            vid, ep = parts[-2], parts[-1]
        else:
            return res
        plays = self.dyn(vid, ep).get('video_plays') or []
        cands = []
        for p in plays:
            if isinstance(p, dict) and p.get('play_data'):
                cands.append((xf_clean_name(p.get('src_site') or ''), p.get('play_data')))
        pick = ''
        for s, u in cands:
            if s == flag and is_video(u):
                pick = u
                break
        if not pick:
            for s, u in cands:
                if is_video(u):
                    pick = u
                    break
        if not pick and cands:
            pick = cands[0][1]
        if pick and is_video(pick):
            res['url'] = enc_url(pick)
        else:
            res['parse'] = 1
            res['jx'] = 1
            res['url'] = pick or (self.host + '/vod/play/' + raw + '.html')
        return res

class XifanAggSpider(_SpiderBase):
    """首页/分类/搜索 = 稀饭动漫；详情页 = 四源线路聚合。

    线路顺序（用户 2026-11-04 指定）：xf > gg > cy > om。
    TVBox 默认播放第一条线路，因此该顺序同时是默认选线顺序。
    """

    LINE_ORDER = ('xf', 'gg', 'cy', 'om')      # 稀饭 → GiriGiri → 次元城 → OmoFun
    LABELS = {'xf': '稀饭', 'gg': 'GiriGiri', 'cy': '次元城', 'om': 'OmoFun'}
    MAX_LINES_PER_SRC = 4
    CACHE_TTL = 300

    # 类级兜底：有些壳只调 init() 不调 __init__()
    order = list(LINE_ORDER)
    detail_budget = 7.0
    sources = {}
    xf = None
    cy = None
    cfg = {}

    def __init__(self):
        self.cfg = {}
        self.order = list(self.LINE_ORDER)
        self.detail_budget = 7.0
        self._build({})

    def _build(self, cfg):
        self.xf = XifanSpider(cfg)
        self.cy = CycaniSpider(cfg)
        self.sources = {
            'xf': self.xf,
            'gg': GirigiriSpider(cfg),
            'cy': self.cy,
            'om': OmoFunSpider(cfg),
        }

    def _x(self):
        if self.xf is None:
            self._build({})
        return self.xf

    def init(self, extend=''):
        cfg = {}
        try:
            if isinstance(extend, dict):
                cfg = dict(extend)
            elif isinstance(extend, str) and extend.strip().startswith('{'):
                cfg = json.loads(extend)
        except Exception:
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        self.cfg = cfg
        self._build(cfg)
        order = cfg.get('lines')
        if isinstance(order, (list, tuple)) and order:
            picked = [str(t).strip() for t in order
                      if str(t).strip() in self.sources]
            self.order = picked or list(self.LINE_ORDER)
        else:
            self.order = list(self.LINE_ORDER)
        try:
            self.detail_budget = max(2.0, min(20.0,
                                              float(cfg.get('detail_budget') or 7)))
        except Exception:
            self.detail_budget = 7.0
        self._probe()
        return None

    def _probe(self):
        """后台探活 xifan：它的 API 会整站超时，不能在首页路径上白等。

        探活完成前先按「不可用」处理（首页直接走 GiriGiri，约 0.8s 出内容），
        探到通了再切回 xifan 的 17 个分类。
        """
        xf = self._x()
        if xf is None:
            return
        try:
            xf.alive = False
            xf._cool = time.time() + 4.0      # 探活期间别被 health() 提前放行
        except Exception:
            return

        def run():
            try:
                st, _ = request_ex(xf.api + '/rest/v1/', 'GET',
                                   headers=xf.hdr(), timeout=3)
                xf._mark(bool(st and st < 500))
            except Exception:
                pass

        if threading:
            try:
                th = threading.Thread(target=run)
                th.daemon = True
                th.start()
                return
            except Exception:
                pass
        run()          # 没有 threading 时同步探一次（上限 3s）

    def getName(self):
        return '稀饭聚合'

    def destroy(self):
        pool_clear()
        return None

    def isVideoFormat(self, url):
        return is_video(url)

    def manualVideoCheck(self):
        return False

    # ---------- 首页数据：主源优先 xifan，其 API 挂了自动切 GiriGiri ----------
    def _main(self):
        xf = self._x()
        if xf is not None:
            if getattr(xf, 'alive', True):
                return xf, 'xf'
            # 冷却到期不再当场重试（那会把首页卡住 4s），改用后台探活，
            # 这次仍走 gg，探通了下一轮请求自动切回来
            if time.time() > getattr(xf, '_cool', 0):
                self._probe()
        return self.sources.get('gg') or xf, 'gg'

    def _alive(self, tag):
        """该源当前是否值得发请求（主要是 xifan 会整站超时）。"""
        if tag == 'xf':
            try:
                return bool(self._x() and getattr(self._x(), 'alive', True))
            except Exception:
                return False
        return tag in self.sources

    def _tagged(self, res, tag):
        """主源为 gg 时给列表 id 打 'g:' 前缀，详情页才能知道该回哪个源取数据。"""
        if tag != 'gg' or not isinstance(res, dict):
            return res
        for it in (res.get('list') or []):
            try:
                vid = str(it.get('vod_id') or '')
                if vid and not vid.startswith('g:'):
                    it['vod_id'] = 'g:' + vid
            except Exception:
                pass
        return res

    def homeContent(self, filter):
        src, tag = self._main()
        return src.homeContent(filter)

    def homeVideoContent(self):
        src, tag = self._main()
        return self._tagged(src.homeVideoContent(), tag)

    def categoryContent(self, tid, pg, filter, extend):
        src, tag = self._main()
        return self._tagged(src.categoryContent(tid, pg, filter, extend), tag)

    def searchContent(self, key, quick, pg='1'):
        src, tag = self._main()
        return self._tagged(src.searchContent(key, quick, pg), tag)

    # ---------- 详情：主源取基础信息 + 四源线路聚合 ----------
    def detailContent(self, ids):
        try:
            raw = str(ids[0] if isinstance(ids, (list, tuple)) and ids else (ids or ''))
            raw = raw.strip()
            # 'g:' 前缀 = 来自 GiriGiri（备用主源）；纯数字 = 来自 xifan。
            # 两个站点的 id 空间互不相通，必须靠前缀区分，否则会串片。
            by_gg = raw.startswith('g:')
            aid = re.sub(r'[^0-9]', '', raw)
            if not aid:
                return {'list': []}

            ck = 'agg3:%s:%s:%s' % ('g' if by_gg else 'x', aid, ','.join(self.order))
            hit = xf_cache_get(ck)
            if hit is not None:
                try:
                    return json.loads(hit)
                except Exception:
                    pass

            if by_gg:
                main_tag = 'gg'
                vod, main_lines = self.sources['gg'].detail(aid)
            else:
                if not self._alive('xf'):
                    # xifan 的 API 整站超时中：历史收藏的纯数字 id 已无从解析，
                    # 直接返回空，别让详情页卡几十秒
                    return {'list': []}
                main_tag = 'xf'
                vod, main_lines = self._x().detail(aid)
                if not main_lines:
                    # 瞬时抖动（CDN 换节点 / 秒断）时重试一次；失败响应不进缓存，
                    # 因此第二次是真实重发，不会把等待翻倍到不可接受
                    time.sleep(0.2)
                    vod, main_lines = self._x().detail(aid)
            title = str(vod.get('vod_name') or '')

            # 其余三源并发按标题匹配；慢源超时即跳过，不拖累整体
            boxes = {}
            ths = []
            for tag in self.order:
                if tag == main_tag or not self._alive(tag):
                    continue
                src = self.sources.get(tag)
                if not src:
                    continue

                def work(t=tag, s=src, w=title):
                    try:
                        boxes[t] = s.match_lines(w)
                    except Exception:
                        boxes[t] = []

                if threading:
                    try:
                        th = threading.Thread(target=work)
                        th.daemon = True
                        th.start()
                        ths.append(th)
                    except Exception:
                        work()
                else:
                    work()
            deadline = time.time() + self.detail_budget
            for th in ths:
                try:
                    th.join(max(0.05, deadline - time.time()))
                except Exception:
                    pass

            cy_need_login = ('cy' in self.order and self.cy is not None
                             and not self.cy.logged_in())
            froms, urls, used, tail = [], [], {}, []
            for tag in self.order:
                lines = main_lines if tag == main_tag else (boxes.get(tag) or [])
                label = self.LABELS.get(tag, tag)
                for line in (lines or [])[:self.MAX_LINES_PER_SRC]:
                    if not isinstance(line, dict):
                        continue
                    raw_name = str(line.get('name') or '线路')
                    base = xf_clean_name(label + '·' + raw_name) or label
                    if tag == 'cy' and cy_need_login:
                        base += '(需登录)'
                    name = base
                    if name in used:
                        used[name] += 1
                        name = '%s·%d' % (base, used[name])
                    else:
                        used[name] = 1
                    segs = []
                    for ep in as_lines(line.get('eps')):
                        code = enc_pid(tag, ep[1], ep[2])
                        if code:
                            segs.append('%s$%s' % (ep[0] or '正片', code))
                    if not segs:
                        continue
                    # 需要壳嗅探的「网页解析」兜底线路统一排到最后
                    if '网页解析' in raw_name:
                        tail.append((name, '#'.join(segs)))
                    else:
                        froms.append(name)
                        urls.append('#'.join(segs))
            for name, joined in tail:
                froms.append(name)
                urls.append(joined)

            vod['vod_play_from'] = '$$$'.join(froms)
            vod['vod_play_url'] = '$$$'.join(urls)

            if cy_need_login:
                if self.cy.username and self.cy.password:
                    tip = '[次元城] 已配置账号，播放时将自动登录。'
                else:
                    tip = ('[次元城线路需登录] 请在源配置 extend 填 cyc_username / '
                           'cyc_password，或填浏览器复制的 cyc_token。')
                vod['vod_content'] = (
                    str(vod.get('vod_content') or '') + NL + NL + tip).strip()

            result = {'list': [vod]}
            # 只缓存序列化文本：避免把同一个可变 dict 交给壳后被改写污染缓存
            try:
                xf_cache_put(ck, json.dumps(result, ensure_ascii=False), self.CACHE_TTL)
            except Exception:
                pass
            return result
        except Exception as e:
            global _LAST_ERR
            try:
                _LAST_ERR = '%s: %s' % (type(e).__name__, str(e)[:200])
            except Exception:
                pass
            return {'list': []}

    # ---------- 播放：按线路 tag 派发回原源 ----------
    def playerContent(self, flag, id, vipFlags):
        res = {'parse': 0, 'jx': 0, 'url': '',
               'header': play_header(self._x().host)}
        try:
            raw = str(id or '').strip()
            if not raw:
                return res
            low = raw.upper()
            if '%7C' in low or '%24' in low or '%3A' in low:
                try:
                    raw = urllib.parse.unquote(raw)
                except Exception:
                    pass
            tag, inner_flag, pid = dec_pid(raw)
            src = self.sources.get(tag) if tag else None
            if src and pid:
                return src.play(inner_flag or flag, pid)
            if raw.startswith('http') or raw.startswith('playpage:') or raw.startswith('page:'):
                return self._x().play(flag, raw)
        except Exception:
            pass
        return res

    def localProxy(self, param):
        """m3u8 相对分片改写（四源通用）"""
        try:
            url = ''
            if isinstance(param, dict):
                url = str(param.get('url') or param.get('u') or '')
            elif isinstance(param, str):
                p = param.strip()
                if p.startswith('http'):
                    url = p
                else:
                    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(p).query)
                    url = str((qs.get('url') or qs.get('u') or [''])[0])
            if not url:
                return None
            st, txt = request_ex(
                url, 'GET',
                headers={'User-Agent': XF_UA, 'Accept': '*/*',
                         'Referer': self._x().host + '/'}, timeout=8)
            if not txt or '#EXTM3U' not in txt:
                return None
            base = url.rsplit('/', 1)[0] + '/'
            out = []
            for line in txt.splitlines():
                s = line.strip()
                if not s:
                    out.append('')
                elif s.startswith('#'):
                    m = re.search(r'URI="([^"]+)"', s)
                    if m:
                        s = s.replace(m.group(1), abs_url(base, m.group(1)))
                    out.append(s)
                else:
                    out.append(abs_url(base, s))
            return [200, 'application/vnd.apple.mpegurl', NL.join(out)]
        except Exception:
            return None

import sys

import json

import time

import random

import hashlib

import base64

import re

import ssl

import gzip

import http.client as xj_http

import urllib.parse

import uuid as _uuid

import threading as _th

import sys

import json

import re

import urllib.parse

class FofoSpider(_BaseSpider):

    HOST = 'https://www.fofo33.com'
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
    TIMEOUT = 15

    # 旧配置 tid(1/2/3/4) → 站点真实分类路径
    TID_MAP = {'1': 'dianying', '2': 'dianshiju', '3': 'zongyi', '4': 'dongman'}
    CATS = [
        {'type_id': 'dianying', 'type_name': '电影'},
        {'type_id': 'dianshiju', 'type_name': '剧集'},
        {'type_id': 'zongyi', 'type_name': '综艺'},
        {'type_id': 'dongman', 'type_name': '动漫'},
    ]
    TYPE_MAP = {
        'dianying': [('0', '全部'), ('1', '剧情'), ('2', '喜剧'), ('3', '动作'), ('4', '爱情'),
                     ('5', '科幻'), ('6', '悬疑'), ('7', '惊悚'), ('8', '恐怖'), ('9', '犯罪'),
                     ('10', '同性'), ('11', '音乐'), ('12', '歌舞'), ('13', '传记'), ('14', '历史'),
                     ('15', '战争'), ('16', '西部'), ('17', '奇幻'), ('18', '冒险'), ('19', '灾难'),
                     ('20', '武侠'), ('21', '伦理')],
        'dianshiju': [('0', '全部'), ('1', '剧情'), ('2', '喜剧'), ('3', '动作'), ('4', '爱情'),
                      ('5', '科幻'), ('6', '悬疑'), ('7', '惊悚'), ('8', '恐怖'), ('9', '犯罪'),
                      ('10', '同性'), ('11', '音乐'), ('12', '歌舞'), ('13', '传记'), ('14', '历史'),
                      ('15', '战争'), ('16', '西部'), ('17', '奇幻'), ('18', '冒险'), ('19', '灾难'),
                      ('20', '武侠'), ('21', '伦理')],
        'zongyi': [('0', '全部'), ('1', '真人秀'), ('2', '脱口秀'), ('3', '纪录片'),
                   ('4', '传记'), ('5', '歌舞')],
        'dongman': [('0', '全部'), ('1', '剧情'), ('2', '喜剧'), ('3', '动作'), ('4', '爱情'),
                    ('5', '科幻'), ('6', '悬疑'), ('7', '惊悚'), ('8', '恐怖'), ('9', '犯罪'),
                    ('10', '同性'), ('11', '音乐'), ('12', '歌舞'), ('13', '传记'), ('14', '历史'),
                    ('15', '战争'), ('16', '西部'), ('17', '奇幻'), ('18', '冒险'), ('19', '灾难'),
                    ('20', '武侠'), ('21', '伦理')],
    }
    AREA_MAP = [('0', '全部'), ('1', '中国大陆'), ('2', '美国'), ('3', '香港'), ('4', '台湾'),
                ('5', '日本'), ('6', '韩国'), ('7', '英国'), ('8', '法国'), ('9', '德国'),
                ('10', '意大利'), ('11', '西班牙'), ('12', '印度'), ('13', '泰国'), ('14', '俄罗斯'),
                ('15', '伊朗'), ('16', '加拿大'), ('17', '澳大利亚'), ('18', '爱尔兰'),
                ('19', '瑞典'), ('20', '巴西'), ('21', '丹麦')]
    YEARS = [('0', '全部')] + [(str(y), str(y)) for y in range(2026, 2004, -1)] + [('1', '其他')]
    SORTS = [('0', '最新'), ('1', '热门'), ('2', '高分')]

    def __init__(self):
        self.host = self.HOST
        self.extend = ''
        self._line_cache = {}   # detail path -> 解析后的线路数据
        self._detail_cache = {} # detail path -> vod 基础信息

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    def init(self, extend=""):
        try:
            self.extend = extend or ''
            if isinstance(extend, str) and extend.strip().startswith('{'):
                ext = json.loads(extend)
                if isinstance(ext, dict) and ext.get('host'):
                    self.host = str(ext['host']).strip().rstrip('/')
        except Exception:
            pass

    def getName(self):
        return 'FoFo影院'

    def destroy(self):
        try:
            self._line_cache.clear()
            self._detail_cache.clear()
        except Exception:
            pass

    def isVideoFormat(self, url):
        # 选集字符串可能带 # 后缀（如 .m3u8#下一集），先剥离再判断
        try:
            url = str(url or '').split('#')[0].split('?')[0].lower()
            return any(url.endswith(ext) for ext in
                       ('.m3u8', '.mp4', '.mkv', '.flv', '.avi', '.ts', '.webm'))
        except Exception:
            return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return []

    # ------------------------------------------------------------------
    # 基础网络封装
    # ------------------------------------------------------------------
    def _headers(self, referer='', web_sign=''):
        h = {
            'User-Agent': self.UA,
            'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
            'Referer': referer or (self.host + '/'),
            'x-platform': 'web',
            'x-requested-with': 'XMLHttpRequest',
        }
        # 站点当前不需要 web-sign；若后续启用，在此注入
        if web_sign:
            h['web-sign'] = web_sign
        return h

    def _api_get(self, url, referer=''):
        """GET + JSON 解析，容错返回 {}"""
        try:
            import urllib.request
            req = urllib.request.Request(url, headers=self._headers(referer))
            with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
                return json.loads(resp.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    def _html_get(self, url, referer=''):
        try:
            import urllib.request
            req = urllib.request.Request(url, headers=self._headers(referer))
            with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
                return resp.read().decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _source_post(self, sid, referer=''):
        """POST /source/ 取 m3u8/mp4 直链（纯文本返回）"""
        try:
            import urllib.request
            data = urllib.parse.urlencode({'id': str(sid)}).encode('utf-8')
            h = self._headers(referer)
            h['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8'
            req = urllib.request.Request(self.host + '/source/', data=data, headers=h)
            with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
                return resp.read().decode('utf-8', 'ignore').strip()
        except Exception:
            return ''

    # ------------------------------------------------------------------
    # 恺撒解密（站点 decryptDict 逻辑：字符 charCode -1）
    # ------------------------------------------------------------------
    def _shift(self, s):
        try:
            return ''.join(chr(ord(c) - 1) for c in s)
        except Exception:
            return s

    def _decrypt_dict(self, val):
        try:
            if isinstance(val, list):
                return [self._decrypt_dict(x) for x in val]
            if isinstance(val, dict):
                return {self._shift(k): self._decrypt_dict(v) for k, v in val.items()}
            if isinstance(val, str):
                s = self._shift(val)
                # 与站点 JS 一致：对解密结果尝试 JSON.parse
                # （字符串值多为 "\uXXXX" 形式的 JSON 字符串字面量，需解码为中文）
                if s[:1] in ('"', '[', '{'):
                    try:
                        return json.loads(s)
                    except Exception:
                        return s
                return s
            return val
        except Exception:
            return val

    def _extract_urllist(self, html):
        """从详情页提取并解密内嵌线路数据"""
        try:
            m = re.search(r'var\s+urlList\s*=\s*decryptDict\((\{.*?\})\)', html, re.S)
            if not m:
                return {'source': [], 'url_list': []}
            raw = m.group(1).replace("'", '"')
            data = json.loads(raw)
            out = {}
            for k, v in data.items():
                out[self._shift(k)] = self._decrypt_dict(v)
            sources = out.get('source') or []
            url_list = out.get('url_list') or []
            if not isinstance(url_list, list):
                url_list = []
            return {'source': sources, 'url_list': url_list}
        except Exception:
            return {'source': [], 'url_list': []}

    # ------------------------------------------------------------------
    # HTML 列表解析
    # ------------------------------------------------------------------
    def _parse_items(self, html):
        """解析列表页/搜索页 <li> 条目，返回 vod 列表"""
        result = []
        try:
            for block in re.findall(r'<li>(.*?)</li>', html, re.S):
                if 'class="thumbnail"' not in block:
                    continue
                m = re.search(
                    r'href="/(dianying|dianshiju|zongyi|dongman)/(\d+)"[^>]*class="thumbnail"',
                    block)
                if not m:
                    continue
                cat, vid = m.group(1), m.group(2)
                img = ''
                mi = re.search(r'src="([^"]+)"[^>]*class="thumb"', block)
                if not mi:
                    mi = re.search(r'class="thumb"[^>]*src="([^"]+)"', block)
                if mi:
                    img = mi.group(1)
                note = ''
                mn = re.search(r'class="note"[^>]*>\s*<span>([^<]*)</span>', block)
                if mn:
                    note = mn.group(1).strip()
                title = ''
                mt = re.search(r'<h2><a[^>]*>([^<]+)</a></h2>', block)
                if mt:
                    title = mt.group(1).strip()
                if not title:
                    mt = re.search(r'alt="([^"]+)"', block)
                    if mt:
                        title = mt.group(1).strip()
                if not title or not vid:
                    continue
                result.append({
                    'vod_id': cat + '/' + vid,
                    'vod_name': title,
                    'vod_pic': img,
                    'vod_remarks': note,
                })
        except Exception:
            pass
        return result

    def _parse_pagecount(self, html, cur_pg, per_page=24):
        try:
            pages = [int(x) for x in re.findall(r'[?&]page=(\d+)', html)]
            if pages:
                return max(pages)
            # 无分页链接时按是否满页外推
            return cur_pg + 1 if html.count('class="thumbnail"') >= per_page else cur_pg
        except Exception:
            return cur_pg

    def _strip_tags(self, s):
        try:
            return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s or '')).strip()
        except Exception:
            return (s or '').strip()

    # ------------------------------------------------------------------
    # 内容方法
    # ------------------------------------------------------------------
    def homeContent(self, filter):
        classes = [{'type_id': c['type_id'], 'type_name': c['type_name']} for c in self.CATS]
        filters = {}
        for c in self.CATS:
            filters[c['type_id']] = [
                {'key': 'type', 'name': '类型',
                 'value': [{'n': n, 'v': v} for v, n in self.TYPE_MAP[c['type_id']]]},
                {'key': 'area', 'name': '地区',
                 'value': [{'n': n, 'v': v} for v, n in self.AREA_MAP]},
                {'key': 'year', 'name': '年代',
                 'value': [{'n': n, 'v': v} for v, n in self.YEARS]},
                {'key': 'sort', 'name': '排序',
                 'value': [{'n': n, 'v': v} for v, n in self.SORTS]},
            ]
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        try:
            html = self._html_get(self.host + '/')
            items = self._parse_items(html)
            seen, result = set(), []
            for it in items:
                if it['vod_id'] in seen:
                    continue
                seen.add(it['vod_id'])
                result.append(it)
            return {'list': result[:30]}
        except Exception:
            return {'list': []}

    def _norm_tid(self, tid):
        try:
            tid = str(tid or '1').strip()
            if tid in self.TID_MAP:
                return self.TID_MAP[tid]
            if tid in self.TID_MAP.values():
                return tid
            names = {c['type_name']: c['type_id'] for c in self.CATS}
            return names.get(tid, 'dianying')
        except Exception:
            return 'dianying'

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).strip().isdigit() else 1
        cat = self._norm_tid(tid)
        ext = {}
        try:
            if isinstance(extend, str) and extend.strip():
                ext = json.loads(extend)
            elif isinstance(extend, dict):
                ext = extend
        except Exception:
            ext = {}
        t = str(ext.get('type') or '0')
        a = str(ext.get('area') or '0')
        y = str(ext.get('year') or '0')
        s = str(ext.get('sort') or '0')
        path = '%s-%s-%s-%s' % (re.sub(r'\D', '', t) or '0',
                                re.sub(r'\D', '', a) or '0',
                                re.sub(r'\D', '', y) or '0',
                                re.sub(r'\D', '', s) or '0')
        result = {'list': [], 'total': 0, 'page': pg, 'pagecount': pg}
        try:
            url = '%s/%s/%s?page=%d' % (self.host, cat, path, pg)
            html = self._html_get(url)
            items = self._parse_items(html)
            # 本地二次过滤：仅保留当前分类条目（防接口混类）
            items = [it for it in items if it['vod_id'].startswith(cat + '/')]
            # 过滤后条目 < 8 时补抓后续 2 页
            extra_pages = []
            if len(items) < 8:
                fetch_pg = pg
                for _ in range(2):
                    fetch_pg += 1
                    html2 = self._html_get('%s/%s/%s?page=%d' % (self.host, cat, path, fetch_pg))
                    items2 = [it for it in self._parse_items(html2)
                              if it['vod_id'].startswith(cat + '/')]
                    extra_pages.append(html2)
                    items.extend(items2)
                    if len(items) >= 8:
                        break
            seen = set()
            uniq = []
            for it in items:
                if it['vod_id'] in seen:
                    continue
                seen.add(it['vod_id'])
                uniq.append(it)
            pagecount = self._parse_pagecount(html, pg)
            for h2 in extra_pages:
                pagecount = max(pagecount, self._parse_pagecount(h2, pg))
            result = {
                'list': uniq,
                'total': max(pagecount, pg) * 24,
                'page': pg,
                'pagecount': max(pagecount, pg),
            }
        except Exception:
            pass
        return result

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).strip().isdigit() else 1
        try:
            url = '%s/search?q=%s&page=%d' % (
                self.host, urllib.parse.quote(str(key or '').strip()), pg)
            html = self._html_get(url)
            items = self._parse_items(html)
            # 站点搜索无结果时会回吐推荐列表，必须本地关键词过滤
            kw = str(key or '').strip().lower()
            if kw:
                items = [it for it in items if kw in it['vod_name'].lower()]
            pagecount = pg + 1 if html.count('class="thumbnail"') >= 24 else pg
            return {'list': items, 'total': pagecount * 24,
                    'page': pg, 'pagecount': pagecount}
        except Exception:
            return {'list': [], 'total': 0, 'page': pg, 'pagecount': pg}

    def detailContent(self, ids):
        try:
            raw = ids[0] if isinstance(ids, list) and ids else str(ids)
            raw = str(raw).strip().strip('/')
            paths = []
            if '/' in raw:
                paths.append(raw)
            else:
                # 旧配置纯数字 id：轮询四个分类定位详情页
                for cat in ('dianying', 'dianshiju', 'zongyi', 'dongman'):
                    paths.append(cat + '/' + raw)
            html, path = '', paths[0]
            for p in paths:
                html = self._html_get('%s/%s' % (self.host, p))
                if html and 'urlList' in html:
                    path = p
                    break
            if not html:
                return {'list': []}
            cat = path.split('/')[0]
            vid = path.split('/')[1] if '/' in path else path

            # ---- 基础信息 ----
            title, year = '', ''
            mt = re.search(r'<h1 class="product-title">(.*?)</h1>', html, re.S)
            if mt:
                raw_t = mt.group(1)
                my = re.search(r'<span>\s*\((\d{4})\)\s*</span>', raw_t)
                if my:
                    year = my.group(1)
                title = self._strip_tags(re.sub(r'<span.*?</span>', ' ', raw_t, flags=re.S))
            mi = re.search(r'class="product-header">\s*<img[^>]*src="([^"]+)"', html)
            cover = mi.group(1) if mi else ''

            director, actor, vod_class, area, desc = '', '', '', '', ''
            for label, holder in (('导演', 'director'), ('主演', 'actor'),
                                  ('类型', 'cls'), ('制片国家/地区', 'area'), ('剧情简介', 'desc')):
                mm = re.search(r'class="product-excerpt">\s*' + re.escape(label) +
                               r'：\s*<span>(.*?)</span>', html, re.S)
                if not mm:
                    continue
                val = self._strip_tags(mm.group(1))
                if holder == 'director':
                    director = val
                elif holder == 'actor':
                    actor = val
                elif holder == 'cls':
                    vod_class = val.replace(' ', '')
                elif holder == 'area':
                    area = val
                elif holder == 'desc':
                    desc = val

            # ---- 线路数据（聚合解密） ----
            data = self._extract_urllist(html)
            play_from, play_urls, remarks = self._build_sources(data, path)
            if not remarks and year:
                remarks = year

            vod = {
                'vod_id': path,
                'vod_name': title or vid,
                'vod_pic': cover,
                'type_name': vod_class,
                'vod_year': year,
                'vod_area': area,
                'vod_director': director,
                'vod_actor': actor,
                'vod_content': desc,
                'vod_remarks': remarks,
                'vod_play_from': play_from,
                'vod_play_url': play_urls,
            }
            self._detail_cache[path] = vod
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def _build_sources(self, data, path):
        """
        组装播放线路：
        1) 优先取内嵌线路数据（每集 sid 经 POST /source/ 兑换 m3u8/mp4 直链），
           线路按名称排序，最多 4 条；
        2) 无任何直链线路时兜底详情页；
        3) 最后追加一条解析线路（交由壳内 webview 播放详情页）。
        """
        try:
            sources = data.get('source') or []
            url_list = data.get('url_list') or []
            lines = []
            for i, name in enumerate(sources):
                if i >= len(url_list):
                    break
                eps = url_list[i]
                if not isinstance(eps, list) or not eps:
                    continue
                clean = re.sub(r'\(\d+\)\s*$', '', str(name or ('线路%d' % (i + 1)))).strip()
                lines.append((clean or ('线路%d' % (i + 1)), eps))
            lines.sort(key=lambda x: x[0])
            lines = lines[:4]

            play_from, play_urls, remarks = [], [], ''
            for name, eps in lines:
                flags = []
                for ep in eps:
                    try:
                        # 解密后键名为 title/sid/name，兼容加密原名 ujumf/tje/obnf
                        ep_title = str(ep.get('title') or ep.get('ujumf') or '播放').strip()
                        sid = str(ep.get('sid') or ep.get('tje') or '').strip()
                    except Exception:
                        ep_title, sid = '播放', ''
                    if not sid:
                        continue
                    flags.append('%s$%s@%s' % (ep_title, sid, path))
                if flags:
                    play_from.append(name)
                    play_urls.append('#'.join(flags))
                    if not remarks:
                        first = eps[0]
                        try:
                            remarks = str(first.get('title') or first.get('ujumf') or '').strip()
                            if len(eps) > 1:
                                remarks = '全%d集' % len(eps)
                        except Exception:
                            remarks = ''
            if not play_from:
                play_from.append('网页解析')
                play_urls.append('立即播放$web@%s' % path)
            else:
                play_from.append('网页解析')
                play_urls.append('立即播放$web@%s' % path)
            return '$$$'.join(play_from), '$$$'.join(play_urls), remarks
        except Exception:
            return '网页解析', '立即播放$web@%s' % path, ''

    def playerContent(self, flag, id, vipFlags):
        play_id = str(id or '').strip()
        result = {
            'parse': 1, 'jx': 1, 'url': '',
            'header': {'User-Agent': self.UA, 'Referer': self.host + '/'},
        }
        try:
            if '@' in play_id:
                sid, path = play_id.split('@', 1)
            else:
                sid, path = play_id, ''
            detail_url = '%s/%s' % (self.host, path) if path else self.host + '/'
            # 站外/网页解析线路 → 交壳解析
            if sid == 'web' or not sid:
                result['parse'] = 1
                result['jx'] = 1
                result['url'] = detail_url
                return result
            # 直链：POST /source/ 兑换 m3u8/mp4
            text = self._source_post(sid, referer=detail_url)
            text = text.strip().strip('"')
            if text and self.isVideoFormat(text):
                result['parse'] = 0
                result['jx'] = 0
                result['url'] = text
                result['header'] = {
                    'User-Agent': self.UA,
                    'Referer': detail_url,
                    'x-platform': 'web',
                    'x-requested-with': 'XMLHttpRequest',
                }
                return result
            # 兑换失败 → 兜底交壳解析详情页
            result['parse'] = 1
            result['jx'] = 1
            result['url'] = detail_url
        except Exception:
            try:
                result['parse'] = 1
                result['jx'] = 1
                result['url'] = self.host + '/'
            except Exception:
                pass
        return result

import json

import time

import uuid

import base64

import hashlib

import hmac

import urllib.parse

import urllib.request          # 原脚本漏了这行：只用 parse 却调 request，壳里必崩

import os

import random

import base64

import hashlib

import hmac

import json

import re

import secrets

import threading

import time

import zlib

from urllib.parse import quote

import json

import re

import ssl

import time

import base64

import string

import random

import uuid

import os

import threading

import urllib.request

import urllib.parse

import collections

import json

import re

import ssl

import time

import base64

import string

import random

import uuid

import os

import threading

import urllib.request

import urllib.parse

import collections

try:
    from base.spider import Spider as _Base
except Exception:
    class _Base:
        pass

try:
    from Crypto.PublicKey import RSA as _CryptoRSA
    from Crypto.Cipher import PKCS1_v1_5 as _CryptoPKCS1
    from Crypto.Cipher import AES as _CryptoAES
    sk4__HAVE_CRYPTO = True
except Exception:
    sk4__HAVE_CRYPTO = False

def sk4__pad(data, block=16):
    """PKCS#7 填充（与 Crypto.Util.Padding.pad 一致）"""
    n = block - (len(data) % block)
    return data + bytes([n]) * n

def sk4__unpad(data, block=16):
    n = data[-1]
    if 0 < n <= block and len(data) >= n:
        return data[:-n]
    return data

def sk4__gf_tables():
    alog = [0] * 256
    log = [0] * 256
    x = 1
    for i in range(255):
        alog[i] = x
        log[x] = i
        h = ((x << 1) ^ (0x1B if (x & 0x80) else 0)) & 0xFF
        x = h ^ x
    return alog, log

def sk4__mk_sbox():
    alog, log = sk4__gf_tables()
    sbox = [0] * 256
    for i in range(256):
        if i == 0:
            s = 0
        else:
            s = alog[(255 - log[i]) % 255]
        r = s
        for _ in range(4):
            s = ((s << 1) | (s >> 7)) & 0xFF
            r ^= s
        sbox[i] = r ^ 0x63
    return sbox

sk4__SBOX = sk4__mk_sbox()

def sk4__xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1) & 0xFF

def sk4__mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = sk4__xtime(a)
        b >>= 1
    return r

def sk4__key_expansion(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [sk4__SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = sk4__xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [sk4__SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr

def sk4__add_round_key(state, w, rnd):
    for c in range(4):
        kw = w[4 * rnd + c]
        for r in range(4):
            state[r + 4 * c] ^= kw[r]

def sk4__sub_bytes(state):
    for i in range(16):
        state[i] = sk4__SBOX[state[i]]

def sk4__shift_rows(state):
    # AES 行移位：第 r 行循环左移 r 位（state 为列主序 flat 索引 r + 4c）
    for r in range(1, 4):
        row = [state[r + 4 * c] for c in range(4)]
        for c in range(4):
            state[r + 4 * c] = row[(c + r) % 4]

def sk4__mix_columns(state):
    for c in range(4):
        a = [state[r + 4 * c] for r in range(4)]
        state[0 + 4 * c] = sk4__mul(a[0], 2) ^ sk4__mul(a[1], 3) ^ a[2] ^ a[3]
        state[1 + 4 * c] = a[0] ^ sk4__mul(a[1], 2) ^ sk4__mul(a[2], 3) ^ a[3]
        state[2 + 4 * c] = a[0] ^ a[1] ^ sk4__mul(a[2], 2) ^ sk4__mul(a[3], 3)
        state[3 + 4 * c] = sk4__mul(a[0], 3) ^ a[1] ^ a[2] ^ sk4__mul(a[3], 2)

def sk4__aes_encrypt_block(block, w, nr):
    state = list(block)
    sk4__add_round_key(state, w, 0)
    for rnd in range(1, nr):
        sk4__sub_bytes(state)
        sk4__shift_rows(state)
        sk4__mix_columns(state)
        sk4__add_round_key(state, w, rnd)
    sk4__sub_bytes(state)
    sk4__shift_rows(state)
    sk4__add_round_key(state, w, nr)
    return bytes(state)

class sk4__PureAES:
    MODE_ECB = 1
    MODE_CBC = 2

    @classmethod
    def new(cls, key, mode, iv=None):
        return cls(key, mode, iv)

    def __init__(self, key, mode, iv=None):
        if len(key) not in (16, 24, 32):
            raise ValueError('invalid AES key size')
        self.key = bytes(key)
        self.mode = mode
        self.iv = bytes(iv) if iv else b'\x00' * 16
        self._w, self._nr = sk4__key_expansion(self.key)

    def encrypt(self, data):
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            if self.mode == sk4__PureAES.MODE_CBC:
                blk = bytes(a ^ b for a, b in zip(blk, prev))
            enc = sk4__aes_encrypt_block(blk, self._w, self._nr)
            out += enc
            prev = enc
        return bytes(out)

def sk4__der_read(buf, i):
    tag = buf[i]
    i += 1
    ln = buf[i]
    i += 1
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(buf[i:i + n], 'big')
        i += n
    return tag, buf[i:i + ln], i + ln

def sk4__rsa_pub_from_der(der):
    """解析 DER：支持 SubjectPublicKeyInfo 与裸 RSAPublicKey"""
    tag, seq, _ = sk4__der_read(der, 0)
    if tag != 0x30:
        raise ValueError('bad rsa key')
    i = 0
    t1, first, i = sk4__der_read(seq, i)
    if i >= len(seq):
        raise ValueError('bad rsa key')
    t2, second, _ = sk4__der_read(seq, i)
    if t2 == 0x03:
        inner = second[1:]
        _, rs, _ = sk4__der_read(inner, 0)
    elif t2 == 0x30:
        rs = second
    else:
        raise ValueError('bad rsa key')
    j = 0
    _, nb, j = sk4__der_read(rs, j)
    _, eb, _ = sk4__der_read(rs, j)
    return int.from_bytes(nb, 'big'), int.from_bytes(eb, 'big')

class sk4__PurePKCS1:
    def __init__(self, key):
        self.n, self.e = key

    def encrypt(self, msg):
        k = (self.n.bit_length() + 7) // 8
        if len(msg) > k - 11:
            raise ValueError('data too long for RSA')
        ps = bytearray()
        while len(ps) < k - len(msg) - 3:
            b = os.urandom(1)
            if b != b'\x00':
                ps += b
        em = b'\x00\x02' + bytes(ps) + b'\x00' + msg
        c = pow(int.from_bytes(em, 'big'), self.e, self.n)
        return c.to_bytes(k, 'big')

if sk4__HAVE_CRYPTO:
    sk4_AES = _CryptoAES
    sk4_PKCS1_v1_5 = _CryptoPKCS1

    def sk4__rsa_public(der_b64):
        return _CryptoPKCS1.new(_CryptoRSA.import_key(base64.b64decode(der_b64)))
else:
    sk4_AES = sk4__PureAES
    sk4_PKCS1_v1_5 = sk4__PurePKCS1

    def sk4__rsa_public(der_b64):
        return sk4__PurePKCS1(sk4__rsa_pub_from_der(base64.b64decode(der_b64)))

sk4_UA = 'okhttp/3.12.1'

sk4_NATIVE_K = 'ed5fdsgucxumegqa'   # publicParams 的 AES-CBC key / iv

sk4_VIDEO_RE = re.compile(r'(?i)\.(mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv)(\?.*)?$')

def sk4__key_bytes(k):
    return k.encode() if isinstance(k, str) else k

def sk4__ecb_enc(s, key):
    return base64.b64encode(
        sk4_AES.new(sk4__key_bytes(key), sk4_AES.MODE_ECB).encrypt(sk4__pad(s.encode(), 16))).decode()

def sk4__ecb_dec(s, key):
    ct = base64.b64decode(s)
    if sk4__HAVE_CRYPTO:
        plain = sk4_AES.new(sk4__key_bytes(key), sk4_AES.MODE_ECB).decrypt(ct)
    else:
        plain = sk4__PureAES(sk4__key_bytes(key), sk4__PureAES.MODE_ECB).decrypt(ct)
    return sk4__unpad(plain).decode('utf-8', 'replace')

def sk4__cbc_enc(s, key, iv=None):
    iv = sk4__key_bytes(iv or key)
    return sk4_AES.new(sk4__key_bytes(key), sk4_AES.MODE_CBC, iv).encrypt(
        sk4__pad(s.encode(), 16)).hex()

def sk4__rsa_sign(data, pub):
    return base64.b64encode(sk4__rsa_public(pub).encrypt(data.encode())).decode()

def sk4__pb_data(raw):
    """取 ApiResult.data (field 3)"""
    for fn, wt, v in sk4__pb(raw):
        if fn == 3 and wt == 2:
            return v
    return b''

def sk4__pb_code(raw):
    for fn, wt, v in sk4__pb(raw):
        if fn == 1 and wt == 0:
            return v
    return -1

def sk4__varint(n):
    b = b''
    while True:
        x = n & 0x7f
        n >>= 7
        if n:
            b += bytes([x | 0x80])
        else:
            return b + bytes([x])

def sk4__f(num, wire, payload):
    t = sk4__varint((num << 3) | wire)
    if wire == 2:
        return t + sk4__varint(len(payload)) + payload
    return t + payload

def sk4__pb(buf):
    # 正确的 protobuf 解析：字段号 > 15 时 tag 是多字节 varint，
    # 只读一个字节会造成整体错位（老版本源文件就是因此只能按原始字节扫描）
    out = []
    i = 0
    n = len(buf)
    while i < n:
        tag = 0
        sh = 0
        while i < n:
            x = buf[i]; i += 1
            tag |= (x & 0x7f) << sh; sh += 7
            if not x & 0x80:
                break
        fn, wt = tag >> 3, tag & 7
        if fn == 0:
            break
        if wt == 0:
            v = 0; sh = 0
            while i < n:
                x = buf[i]; i += 1
                v |= (x & 0x7f) << sh; sh += 7
                if not x & 0x80:
                    break
            out.append((fn, wt, v))
        elif wt == 2:
            ln = 0; sh = 0
            while i < n:
                x = buf[i]; i += 1
                ln |= (x & 0x7f) << sh; sh += 7
                if not x & 0x80:
                    break
            out.append((fn, wt, buf[i:i + ln])); i += ln
        elif wt == 5:
            out.append((fn, wt, buf[i:i + 4])); i += 4
        elif wt == 1:
            out.append((fn, wt, buf[i:i + 8])); i += 8
        else:
            i += 1
    return out

def sk4__rnd(k):
    CH = string.ascii_letters + string.digits
    return ''.join(random.sample(list(CH), k - 1)) + '='

sk4_CATEGORIES = [{'id': 20, 'name': '电影', 'converUrl': '{"class":"喜剧,爱情,恐怖,动作,科幻,剧情,战争,警匪,犯罪,动画,奇幻,武侠,冒险,枪战,恐怖,悬疑,惊悚,经典,青春,文艺,微电影,古装,历史,运动,农村,儿童,网络电影","area":"大陆,香港,台湾,美国,法国,英国,日本,韩国,德国,泰国,印度,意大利,西班牙,加拿大,其他","lang":"国语,英语,粤语,闽南语,韩语,日语,法语,德语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 2, 'typePid': 0}, {'id': 21, 'name': '剧集', 'converUrl': '{"class":"古装,战争,青春,偶像,喜剧,家庭,犯罪,动作,奇幻,剧情,历史,经典,乡村,情景,商战,网剧,其他","area":"内地,韩国,香港,台湾,日本,美国,泰国,英国,新加坡,其他","lang":"国语,英语,粤语,闽南语,韩语,日语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010,2009,2008,2007,2006,2005,2004,2003,2002,2001,2000","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 1, 'typePid': 0}, {'id': 22, 'name': '综艺', 'converUrl': '{"class":"选秀,情感,访谈,播报,旅游,音乐,美食,纪实,曲艺,生活,游戏互动,财经,求职","area":"内地,港台,日韩,欧美","lang":"国语,英语,粤语,闽南语,韩语,日语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 3, 'typePid': 0}, {'id': 23, 'name': '动漫', 'converUrl': '{"year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 6, 'typePid': 0}, {'id': 24, 'name': '短剧', 'converUrl': '{"class":"重生民国,穿越年代,现代言情,反转爽文,女恋总裁,闪婚离婚,都市脑洞,古装仙侠,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 4, 'typePid': 0}, {'id': 26, 'name': '漫剧', 'converUrl': '{}', 'typeMid': 1, 'typeSort': 5, 'typePid': 0}]

import hashlib

sk4_PUB_KEY = ('MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50pWFoBkgUqMpKOiW'
           '+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtYhTPPC9Hz16qY7rpD6m0d2vr09/UpW'
           'Q5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZSY/R8stwJoiitki3gwIDAQAB')

sk4_DATA_IV = 'OC1A06E197EF10CF3F6058CA7A803B5E'

sk4_APP_SOURCES = {
    '天堂': {
        'host': 'http://122.228.193.211:18008',
        'site': 'https://dyttandroid04-1372779881.cos.ap-shanghai.myqcloud.com/app_dyttandroid.txt',
        'publicKey': sk4_PUB_KEY,
        'dataKey': 'D2KREWRIBVNAUJJYEDL4VFHOY2Q0PQ==',
        'dataIv': sk4_DATA_IV,
        'pkg': 'com.dytiantang.one',
        'appName': '电影天堂',
        'version': '3.0.0.7',
        'decrypt': '0',
    },
    '华谊': {
        'host': 'http://43.240.158.154:18004',
        'site': 'https://1851089669.cdn.123clouddisk.com/1851089669/44107727',
        'publicKey': sk4_PUB_KEY,
        'dataKey': 'V04XQZNYRWN6T0JODZFIAG5CTZB3PT0=',
        'dataIv': sk4_DATA_IV,
        'pkg': 'com.lxf.sncgtzxyx',
        'appName': '华谊',
        'version': '6.0.0.1',
        'decrypt': '0',
    },
    '苹果': {
        'host': 'http://122.228.193.211:18008',
        'site': 'https://xpgandroid03-1372779881.cos.ap-beijing.myqcloud.com/app_xpg_android.txt',
        'publicKey': sk4_PUB_KEY,
        'dataKey': 'S0VNDTJHOFHHCNMRAW5IV2TOS2PBPQ==',
        'dataIv': sk4_DATA_IV,
        'pkg': 'com.juechufsh.android.xpg1',
        'appName': '小苹果',
        'version': '1.0.0.3',
        'decrypt': '0',
    },
    '河豚': {
        'host': 'https://az1-1456692500.cos.ap-guangzhou.myqcloud.com/az1.txt',
        'site': 'https://az1-1456692500.cos.ap-guangzhou.myqcloud.com/az1.txt',
        'publicKey': sk4_PUB_KEY,
        'dataKey': 'V04XQZNYRWN6T0JODZFIAG5CTZB3PT0=',
        'dataIv': sk4_DATA_IV,
        'pkg': 'com.djlxxl.xcydzkj',
        'appName': '河豚',
        'version': '7.0.0.2',
        'decrypt': '0',
    },
}

sk4_BUBU_DEFAULT = {
    'host': 'https://323433ssdfd.top',
    'aid': 'com.web.player',
    'x_client': '8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a',
    'web_sign': 'ddtvf65f3a83d6d9ad6f',
    'finger': 'WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2',
    'sk': 'WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1',
}

sk4_SRC_ALIAS = {'步步': '布布', '电影天堂': '天堂', '小苹果': '苹果'}

sk4_SRC_ORDER = ('天堂', '布布', '华谊', '苹果', '河豚')

def sk4__is4k(name):
    return '4K' in (name or '').upper()

class sk4__AppEngine(object):
    """天堂 / 华谊 / 苹果 —— 同一套 AppDrama 协议（protobuf + AES + RSA）"""

    ONLY_4K = True
    TIMEOUT = 15
    CACHE_LIMIT = 128
    sk4_UA = sk4_UA

    def __init__(self, cfg):
        self.cfg = dict(cfg)
        self.host = (self.cfg.get('host') or '').rstrip('/')
        self.udid = uuid.uuid4().hex.upper()
        self.sec = ''
        self._ready = False
        self._site_done = False
        self._cats = None
        self._detail_cache = {}
        self._home_cache = None
        self._lock = threading.Lock()

    def setup(self, ext):
        if not isinstance(ext, dict):
            return
        for k in ('host', 'site', 'publicKey', 'dataKey', 'dataIv', 'pkg',
                  'appName', 'version', 'decrypt'):
            v = ext.get(k)
            if v not in (None, ''):
                self.cfg[k] = str(v)
        if ext.get('host'):
            self.host = self.cfg['host'].rstrip('/')
            self._site_done = True
        if str(ext.get('only4k', '')).lower() in ('1', 'true', 'yes'):
            self.ONLY_4K = True
        self._ready = False
        self.sec = ''

    # -------------------------------------------------- 网络
    def _http(self, url, data=None, headers=None, timeout=None):
        req = urllib.request.Request(url, data=data, headers=headers or {})
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout or self.TIMEOUT,
                                    context=ctx) as r:
            return r.read()

    def _get(self, path, headers, timeout=None):
        try:
            return self._http(self.host + path, None, headers, timeout)
        except Exception:
            return b''

    def _ensure(self):
        if self._ready:
            return True
        with self._lock:
            if self._ready:
                return True
            if not self._site_done:
                self._site_done = True
                site = self.cfg.get('site', '')
                if site:
                    try:
                        raw = self._http(site, None, {'User-Agent': self.sk4_UA}, 8)
                        domain = (json.loads(raw.decode('utf-8', 'ignore'))
                                  or {}).get('domain', '')
                        if domain.startswith('http'):
                            self.host = domain.rstrip('/')
                    except Exception:
                        pass
            sec = self._zone()
            if sec:
                self.sec = sec
                self._ready = True
        return self._ready

    def _zone(self):
        ts = int(time.time() * 1000)
        r = sk4__rnd(16)
        sign = sk4__rsa_sign(str(ts) + r, self.cfg['publicKey'])
        body = (sk4__f(1, 0, sk4__varint(ts)) + sk4__f(2, 2, sign.encode()) +
                sk4__f(3, 2, r.encode()) + sk4__f(4, 2, r.encode()) +
                sk4__f(5, 2, sk4__rnd(16).encode()))
        try:
            raw = self._http(self.host + '/api/v5/find/app/zone', body,
                             self._c_head(self.cfg['publicKey']))
        except Exception:
            return ''
        data = sk4__pb_data(raw)
        if not data:
            return ''
        strs = {fn: v.decode('utf-8', 'replace') for fn, wt, v in sk4__pb(data)
                if wt == 2}
        # 分片位置有两种版本：新版 f1 是公钥开头，老版 f2 才是开头。
        for order in ((1, 3, 4, 5), (2, 3, 4, 5)):
            key = ''.join(strs.get(k, '') for k in order)
            if key.startswith('MIGf') and len(key) % 4 == 0 and len(key) > 100:
                return key
        return ''

    def _d_obj(self):
        return {"country": "CN", "vName": self.cfg['version'],
                "cpuId": "MT6893Z%2FCZA", "young": 0, "facturer": "OnePlus",
                "pkg": self.cfg['pkg'], "uuid": self.udid,
                "resolution": "1080x2272", "mac": "02%3A00%3A00%3A00%3A00%3A00",
                "abid": "397", "model": "PJX110", "plat": "android",
                "udid": self.udid, "dpi": "440", "net": "1", "lang": "zh",
                "brand": "OnePlus", "density": "2.75",
                "appName": self.cfg['appName'], "cpu": "arm64-v8a",
                "chid": "10000", "carrier": "%E8%81%94%E9%80%9A",
                "_vOsCode": "36", "vOs": "16", "v": 1, "tenantId": "",
                "vApp": self.cfg['version'].replace('.', ''),
                "device": 0, "androidID": self.udid}

    def _c_head(self, sec):
        d = self._d_obj()
        ts = int(time.time() * 1000)
        f = sk4__rnd(16)
        d['sig'] = sk4__rsa_sign(str(ts) + f + d['vApp'], sec)
        b = sk4__ecb_enc(str(ts) + f, self.cfg['dataIv'])
        d.update({'random_str': f, 'timestamp': ts, 'sig2': b[:8], 'sig3': b[8:]})
        p = sk4__cbc_enc(json.dumps(d, separators=(',', ':'), ensure_ascii=False),
                     sk4_NATIVE_K)
        return {'User-Agent': self.sk4_UA, 'Accept': 'application/x-protobuf',
                'Content-Type': 'application/x-protobuf',
                'Cache-Control': 'no-cache',
                'publicParams': json.dumps({'paramsData': p},
                                           separators=(',', ':'))}

    def _e_head(self):
        p = sk4__cbc_enc(json.dumps(self._d_obj(), separators=(',', ':'),
                                ensure_ascii=False), sk4_NATIVE_K)
        return {'User-Agent': self.sk4_UA, 'Accept': 'application/json',
                'Content-Type': 'application/json; charset=utf-8',
                'publicParams': json.dumps({'paramsData': p},
                                           separators=(',', ':'))}

    def _g_body(self, mp):
        ts = int(time.time() * 1000)
        f8, f20 = sk4__rnd(8), sk4__rnd(20)
        sb = '&'.join('%s=%s' % (k, v) for k, v in mp.items()
                      if v not in (None, ''))
        s3 = f8 + sk4__ecb_enc(sb + str(ts), self.cfg['dataKey'])
        return (sk4__f(1, 2, s3[:20].encode()) + sk4__f(2, 2, s3[20:].encode()) +
                sk4__f(3, 2, f20.encode()) + sk4__f(4, 0, sk4__varint(ts)) +
                sk4__f(5, 2, f8.encode()))

    def _post(self, path, mp):
        if not self._ensure():
            return b''
        for attempt in (0, 1):
            try:
                raw = self._http(self.host + path, self._g_body(mp),
                                 self._c_head(self.sec or self.cfg['publicKey']))
            except Exception:
                return b''
            code = sk4__pb_code(raw)
            if code == 200:
                return sk4__pb_data(raw)
            if code in (100001, 100002, 100003) and attempt == 0:
                self._ready, self.sec = False, ''
                if not self._ensure():
                    return b''
                continue
            return b''
        return b''

    # -------------------------------------------------- 解析
    @staticmethod
    def _pic(cov):
        if not cov:
            return ''
        m = re.search(r'https?://[^\x00-\x20"\\]+', cov)
        return m.group(0) if m else ''

    @classmethod
    def _parse_list(cls, data):
        out = []
        if not data:
            return out
        for fn, wt, v in sk4__pb(data):
            if fn != 1 or wt != 2 or not isinstance(v, bytes) or len(v) < 8:
                continue
            d = {}
            for f2, w2, x in sk4__pb(v):
                if w2 == 2 and isinstance(x, bytes):
                    d[f2] = x.decode('utf-8', 'replace')
                elif w2 == 0:
                    d[f2] = x
            if not isinstance(d.get(3), int) or not d.get(5):
                continue
            out.append({'vod_id': str(d[3]), 'vod_name': d.get(5, ''),
                        'vod_pic': cls._pic(d.get(2, '')),
                        'vod_remarks': d.get(13, '') or ''})
        return out

    def _cache_put(self, cache, key, value):
        try:
            if len(cache) >= self.CACHE_LIMIT:
                cache.clear()
            cache[key] = value
        except Exception:
            pass

    # -------------------------------------------------- 首页 / 分类
    def _categories(self):
        if self._cats:
            return self._cats
        raw = self._get('/api/v3/drama/getCategory?orderBy=type_id',
                        self._e_head())
        try:
            d = (json.loads(raw.decode('utf-8', 'ignore')) or {}).get('data')
            if isinstance(d, list) and d:
                self._cats = d
                return d
        except Exception:
            pass
        self._cats = sk4_CATEGORIES
        return self._cats

    def homeContent(self, filter):
        try:
            cats = self._categories()
            # 直播 / CCTV / 卫视 这些是直播源，点播详情拉不出片单，直接隐藏
            bad = ('直播', 'CCTV', '卫视', '广播', '听书', 'FM', '音乐', '4K专区')
            classes = [{'type_id': str(c['id']), 'type_name': c['name']}
                       for c in cats
                       if c.get('name') and c.get('name') != '公告'
                       and not any(b in c['name'] for b in bad)]
            labels = [('class', '类型'), ('area', '地区'), ('lang', '语言'),
                      ('year', '年份'), ('extend_sort', '排序')]
            filters = {}
            for c in cats:
                try:
                    cv = json.loads(c.get('converUrl') or '{}')
                except Exception:
                    cv = {}
                fl = []
                for k, label in labels:
                    v = cv.get(k)
                    if v:
                        fl.append({'key': k, 'name': label,
                                   'value': [{'n': x, 'v': x}
                                             for x in v.split(',') if x]})
                if fl:
                    filters[str(c['id'])] = fl
            return {'class': classes, 'filters': filters}
        except Exception:
            return {'class': [], 'filters': {}}

    def homeVideoContent(self):
        if self._home_cache and time.time() - self._home_cache[0] < 60:
            return {'list': self._home_cache[1]}
        try:
            raw = self._get('/api/ex/v3/security/tag/list', self._e_head())
            j = json.loads(raw.decode('utf-8', 'ignore'))
            ds = j.get('data') or []
            # decrypt=1 的源两次 ECB 解密后才是 JSON；decrypt=0 直接给数组
            if isinstance(ds, str):
                if self.cfg.get('decrypt', '1') != '0' and ds:
                    ds = sk4__ecb_dec(ds, self.cfg['dataKey'])
                    ds = sk4__ecb_dec(ds, self.cfg['dataIv'])
                arr = json.loads(ds) if ds else []
            else:
                arr = ds if isinstance(ds, list) else []
            seen, out = set(), []
            for block in arr:
                for sec in (block.get('sections') or []):
                    for v in (sec.get('vodList') or []):
                        vid = str(v.get('id', ''))
                        if not vid or vid in seen:
                            continue
                        seen.add(vid)
                        out.append({'vod_id': vid,
                                    'vod_name': v.get('name', ''),
                                    'vod_pic': (v.get('coverImage') or {}).get('path', '') or '',
                                    'vod_remarks': v.get('remark', '') or ''})
            self._home_cache = (time.time(), out)
            return {'list': out}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            mp = {'pagesize': '21', 'typeId1': str(tid), 'page': str(pg or 1),
                  'vodOrderBy': '最新'}
            ext = extend if isinstance(extend, dict) else {}
            for k, dst in (('extend_sort', 'vodOrderBy'), ('area', 'vodArea'),
                           ('lang', 'vodLang'), ('class', 'vodClass'),
                           ('year', 'vodYear')):
                if ext.get(k):
                    mp[dst] = str(ext[k])
            lst = self._parse_list(
                self._post('/api/proto/v5/drama/category', mp))
            page = int(pg or 1)
            return {'list': lst, 'page': page,
                    'pagecount': page + 1 if len(lst) >= 21 else page,
                    'limit': 21, 'total': len(lst)}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, pg="1"):
        try:
            data = self._post('/api/proto/v5/drama/search',
                              {'searchKeys': str(key), 'page': str(pg or 1),
                               'pagesize': '21'})
            return {'list': self._parse_list(data)}
        except Exception:
            return {'list': []}

    # -------------------------------------------------- 详情
    def detailContent(self, ids):
        try:
            raw = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids)
            vid = str(raw).strip().strip('/')
            if vid in self._detail_cache:
                return {'list': [self._detail_cache[vid]]}
            data = self._post('/api/proto/v5/drama/getDetail', {'id': vid})
            if not data:
                return {'list': []}
            dd = sk4__pb(data)
            meta = {}
            for fn, wt, v in dd:
                if wt == 2 and isinstance(v, bytes):
                    meta[fn] = v.decode('utf-8', 'replace')
                elif wt == 0:
                    meta[fn] = v

            lines = collections.OrderedDict()
            for fn, wt, v in dd:
                if fn != 29 or wt != 2:
                    continue
                e = {}
                for f2, w2, x in sk4__pb(v):
                    if w2 == 2 and isinstance(x, bytes):
                        e[f2] = x.decode('utf-8', 'replace')
                    elif w2 == 0:
                        e[f2] = x
                cn = e.get(10) or e.get(9) or 'APP'
                src, path = e.get(9, ''), e.get(4, '')
                title = e.get(3) or e.get(2) or '正片'
                if not path:
                    continue
                if not sk4_VIDEO_RE.search(path):
                    path = base64.b64encode(json.dumps(
                        {'vodPlayFrom': src, 'playUrl': path},
                        separators=(',', ':'), ensure_ascii=False).encode()).decode()
                lines.setdefault(cn, []).append(title + '$' + path)

            if self.ONLY_4K:
                k4 = [k for k in lines if sk4__is4k(k)]
                if k4:
                    lines = collections.OrderedDict((k, lines[k]) for k in k4)

            intro = re.sub(r'<[^>]+>', '', meta.get(6) or meta.get(7) or '').strip()
            vod = {
                'vod_id': vid,
                'vod_name': meta.get(9, '') or '',
                'vod_pic': self._pic(meta.get(2, '')),
                'vod_remarks': meta.get(26, '') or '',
                'vod_year': str(meta.get(18, '') or ''),
                'vod_area': meta.get(1, '') or '',
                'vod_actor': meta.get(25, '') or '',
                'vod_director': meta.get(12, '') or '',
                'vod_content': intro,
                'vod_play_from': '$$$'.join(lines.keys()),
                'vod_play_url': '$$$'.join('#'.join(v) for v in lines.values()),
            }
            self._cache_put(self._detail_cache, vid, vod)
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    # -------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        try:
            pid = str(id).strip()
            if sk4_VIDEO_RE.search(pid):
                return {'parse': 0, 'url': pid, 'header': {}}
            try:
                j = json.loads(base64.b64decode(pid).decode('utf-8', 'replace'))
            except Exception:
                return {'parse': 0, 'url': pid, 'header': {}}
            data = self._post('/api/proto/v5/videoUsableUrl',
                              {'vodPlayFrom': j.get('vodPlayFrom', ''),
                               'playUrl': j.get('playUrl', '')})
            url = ''
            if data:
                for fn, wt, v in sk4__pb(data):
                    if fn == 1 and wt == 2:
                        url = v.decode('utf-8', 'replace')
                        break
            if not url.startswith('http'):
                return {'parse': 0, 'url': '', 'header': {}}
            return {'parse': 0, 'url': url, 'header': {'User-Agent': self.sk4_UA}}
        except Exception:
            return {'parse': 0, 'url': '', 'header': {}}

    def liveContent(self, params):
        return {'list': []}

class sk4__BubuEngine(object):
    """布布 —— JSON 接口 + /decode/url protobuf 解链"""

    ONLY_4K = True
    TIMEOUT = 15
    sk4_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    def __init__(self, cfg=None):
        self.cfg = dict(sk4_BUBU_DEFAULT)
        self.cfg.update(cfg or {})
        self.host = self.cfg['host'].rstrip('/')
        self.api = self.host + '/api.php/web'
        self._det = {}
        self._home = None

    def setup(self, ext):
        if not isinstance(ext, dict):
            return
        for k in sk4_BUBU_DEFAULT:
            v = ext.get(k)
            if v not in (None, ''):
                self.cfg[k] = str(v)
        self.host = self.cfg['host'].rstrip('/')
        self.api = self.host + '/api.php/web'
        if str(ext.get('only4k', '')).lower() in ('1', 'true', 'yes'):
            self.ONLY_4K = True

    # -------------------------------------------------- 网络
    def _hdr(self, extra=None):
        h = {'User-Agent': self.sk4_UA, 'Accept': 'application/json',
             'X-Client': self.cfg['x_client'],
             'web-sign': self.cfg['web_sign']}
        if extra:
            h.update(extra)
        return h

    def _raw(self, url, data=None, headers=None, timeout=None):
        req = urllib.request.Request(url, data=data,
                                     headers=headers or self._hdr())
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout or self.TIMEOUT,
                                    context=ctx) as r:
            return r.read()

    def _json(self, url):
        try:
            return json.loads(self._raw(url).decode('utf-8', 'ignore')) or {}
        except Exception:
            return {}

    def _get(self, path):
        return self._json(self.api + path)

    # -------------------------------------------------- 解链
    def _decode(self, token, frm):
        try:
            ts = int(time.time() * 1000)
            nonce = os.urandom(16).hex()
            msg = ('finger=%s&id=%s&nonce=%s&sk=%s&time=%d&v=1'
                   % (self.cfg['finger'], self.cfg['aid'], nonce,
                      self.cfg['sk'], ts))
            sign = hashlib.sha256(msg.encode()).hexdigest().upper()
            body = (sk4__f(1, 2, token.encode()) + sk4__f(2, 2, frm.encode()) +
                    sk4__f(3, 0, sk4__varint(ts)) + sk4__f(4, 2, nonce.encode()) +
                    sk4__f(5, 2, sign.encode()) + sk4__f(6, 2, self.cfg['aid'].encode()) +
                    sk4__f(7, 0, sk4__varint(1)))
            h = {'User-Agent': self.sk4_UA,
                 'Content-Type': 'application/x-protobuf',
                 'Accept': 'application/x-protobuf',
                 'X-Client': self.cfg['x_client'],
                 'web-sign': self.cfg['web_sign']}
            raw = self._raw(self.api + '/decode/url', body, h)
            for fn, wt, v in sk4__pb(raw):
                if fn == 3 and wt == 2:
                    s = v.decode('utf-8', 'replace')
                    if s.startswith('http'):
                        return s
            # 解不出时把服务端 msg 记下来，方便排查
            for fn, wt, v in sk4__pb(raw):
                if fn == 2 and wt == 2:
                    self.last_err = v.decode('utf-8', 'replace')
                    break
        except Exception as e:
            self.last_err = str(e)
        return ''

    # -------------------------------------------------- 首页 / 分类
    def homeContent(self, filter):
        try:
            j = self._get('/index/home')
            cats = ((j.get('data') or {}).get('categories') or [])
            classes, vids, seen = [], [], set()
            for c in cats:
                name = c.get('type_name') or c.get('type_en') or ''
                if not name:
                    continue
                classes.append({'type_id': name, 'type_name': name})
                for v in (c.get('videos') or []):
                    vid = str(v.get('vod_id') or '')
                    if not vid or vid in seen:
                        continue
                    seen.add(vid)
                    vids.append({'vod_id': vid,
                                 'vod_name': v.get('vod_name', ''),
                                 'vod_pic': v.get('vod_pic', '') or '',
                                 'vod_remarks': v.get('vod_remarks', '') or ''})
            return {'class': classes, 'list': vids,
                    'filters': {name: [] for name in
                                (c['type_name'] for c in classes)}}
        except Exception:
            return {'class': [], 'list': [], 'filters': {}}

    def homeVideoContent(self):
        if self._home and time.time() - self._home[0] < 60:
            return {'list': self._home[1]}
        try:
            j = self._get('/index/home')
            out, seen = [], set()
            for c in ((j.get('data') or {}).get('categories') or []):
                for v in (c.get('videos') or []):
                    vid = str(v.get('vod_id') or '')
                    if not vid or vid in seen:
                        continue
                    seen.add(vid)
                    out.append({'vod_id': vid,
                                'vod_name': v.get('vod_name', ''),
                                'vod_pic': v.get('vod_pic', '') or '',
                                'vod_remarks': v.get('vod_remarks', '') or ''})
            self._home = (time.time(), out)
            return {'list': out}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg or 1)
            url = ('%s/filter/vod?type_name=%s&page=%d&sort=hits'
                   % (self.api, urllib.parse.quote(str(tid)), page))
            ext = extend if isinstance(extend, dict) else {}
            for k, v in ext.items():
                if v not in (None, '', '全部'):
                    url += '&%s=%s' % (k, urllib.parse.quote(str(v)))
            j = self._json(url)
            lst = []
            for v in (j.get('data') or []):
                lst.append({'vod_id': str(v.get('vod_id') or ''),
                            'vod_name': v.get('vod_name', ''),
                            'vod_pic': v.get('vod_pic', '') or '',
                            'vod_remarks': v.get('vod_remarks', '') or ''})
            # 服务端 pageCount 常年写 1，不可信；按本页条数判断有没有下一页
            return {'list': lst, 'page': page,
                    'pagecount': page + 1 if len(lst) >= 20 else page,
                    'limit': 24, 'total': len(lst)}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, pg="1"):
        try:
            j = self._json('%s/search/index?wd=%s&pg=%s'
                           % (self.api, urllib.parse.quote(str(key)),
                              str(pg or 1)))
            out = []
            low = str(key).lower()
            for v in (j.get('data') or []):
                vid = str(v.get('vod_id') or '')
                nm = (v.get('vod_name') or '').strip()
                if not vid or not nm or 'http' in nm or '.com' in nm:
                    continue
                if low not in nm.lower():
                    continue
                out.append({'vod_id': vid, 'vod_name': nm,
                            'vod_pic': v.get('vod_pic', '') or '',
                            'vod_remarks': v.get('vod_remarks', '') or ''})
            return {'list': out}
        except Exception:
            return {'list': []}

    # -------------------------------------------------- 详情
    def _detail(self, vid):
        if vid in self._det:
            return self._det[vid]
        j = self._get('/vod/get_detail?vod_id=' + str(vid))
        d = j.get('data')
        if isinstance(d, list):
            d = d[0] if d else {}
        d = d or {}
        froms = (d.get('vod_play_from') or '').split('$$$')
        urls = (d.get('vod_play_url') or '').split('$$$')
        eps = collections.OrderedDict()
        all_eps = collections.OrderedDict()
        for fr, u in zip(froms, urls):
            if not fr or not u:
                continue
            items = []
            for seg in u.split('#'):
                if '$' not in seg:
                    continue
                title, token = seg.split('$', 1)
                if not token:
                    continue
                items.append((title.strip() or '正片', token.strip()))
            if items:
                all_eps[fr] = items
                if (not self.ONLY_4K) or sk4__is4k(fr):
                    eps[fr] = items
        if not eps:
            eps = collections.OrderedDict(all_eps)
        rec = (d, eps, all_eps)
        if len(self._det) > 64:
            self._det.clear()
        self._det[vid] = rec
        return rec

    def detailContent(self, ids):
        try:
            vid = str(ids[0] if isinstance(ids, (list, tuple)) and ids
                      else ids).strip()
            d, eps, _ = self._detail(vid)
            if not d:
                return {'list': []}
            lines, urls = [], []
            for fr, items in eps.items():
                lines.append(fr)
                urls.append('#'.join(
                    '%s$token@%s@%s@%s@%s' % (t, tok, fr, vid,
                                               urllib.parse.quote(t))
                    for t, tok in items))
            vod = {
                'vod_id': vid,
                'vod_name': d.get('vod_name', '') or '',
                'vod_pic': d.get('vod_pic', '') or '',
                'vod_remarks': d.get('vod_remarks', '') or '',
                'vod_year': str(d.get('vod_year', '') or ''),
                'vod_area': d.get('vod_area', '') or '',
                'vod_actor': d.get('vod_actor', '') or '',
                'vod_director': d.get('vod_director', '') or '',
                'vod_content': re.sub(r'<[^>]+>', '',
                                      d.get('vod_content', '') or '').strip(),
                'vod_play_from': '$$$'.join(lines),
                'vod_play_url': '$$$'.join(urls),
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    # -------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        try:
            pid = str(id)
            if pid.startswith('http'):
                return {'parse': 0, 'url': pid, 'header': {'User-Agent': self.sk4_UA}}
            if not pid.startswith('token@'):
                return {'parse': 0, 'url': '', 'header': {}}
            p = pid.split('@', 4)
            token = p[1] if len(p) > 1 else ''
            frm = p[2] if len(p) > 2 else ''
            vid = p[3] if len(p) > 3 else ''
            title = urllib.parse.unquote(p[4]) if len(p) > 4 else ''
            url = self._decode(token, frm)
            if not url and vid:
                # 该线路被平台锁死（布布 CO4K 会返回 PLATFORM_NOT_ALLOWED）
                # → 先换同片的其它高清线路，避免直接黑屏。
                url = self._fallback(vid, frm, title)
            if not url and vid:
                # 最后兜底：和官方 spider 一样交给 /play 网页，让播放器自己嗅探
                return {'parse': 1,
                        'url': '%s/play/%s#sid=%s' % (self.host, vid, frm),
                        'header': {'User-Agent': self.sk4_UA,
                                   'Referer': self.host + '/'}}
            if not url:
                return {'parse': 0, 'url': '', 'header': {}}
            return {'parse': 0, 'url': url,
                    'header': {'User-Agent': self.sk4_UA,
                               'Referer': self.host + '/'}}
        except Exception:
            return {'parse': 0, 'url': '', 'header': {}}

    # 实测画质：BBA 1920x804 > NBY ≈ PAN1 > zijianm3u8 / qsvip
    _FB_ORDER = ('BBA', 'NBY', 'PAN1', 'zijianm3u8', 'qsvip')

    def _fallback(self, vid, frm, title):
        try:
            _, _, all_eps = self._detail(vid)
            order = [k for k in self._FB_ORDER if k in all_eps and k != frm]
            order += [k for k in all_eps
                      if k != frm and not sk4__is4k(k) and k not in order]
            order += [k for k in all_eps if k != frm and sk4__is4k(k)]
            for k in order:
                items = all_eps.get(k) or []
                tok = ''
                for t, tk in items:
                    if title and t == title:
                        tok = tk
                        break
                if not tok and items:
                    tok = items[0][1]
                if tok:
                    u = self._decode(tok, k)
                    if u:
                        return u
        except Exception:
            pass
        return ''

class SK4KRaw(_Base):
    def __init__(self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except Exception:
            pass
        self.src = '天堂'
        self.eng = None
        self._build('天堂', {})

    # -------------------------------------------------- 生命周期
    def _build(self, name, ext):
        if name in sk4_APP_SOURCES:
            eng = sk4__AppEngine(sk4_APP_SOURCES[name])
        else:
            eng = sk4__BubuEngine()
        eng.setup(ext)
        self.src = name
        self.eng = eng

    def init(self, extend=""):
        # 不联网：导入阶段只解析配置
        ext = {}
        try:
            if isinstance(extend, str):
                s = extend.strip()
                if s.startswith('{') and s.endswith('}'):
                    ext = json.loads(s) or {}
                elif s:
                    ext = {'src': s}
            elif isinstance(extend, dict):
                ext = dict(extend)
        except Exception:
            ext = {}
        name = str(ext.get('src') or ext.get('name') or '天堂').strip()
        name = sk4_SRC_ALIAS.get(name, name)
        if name not in sk4_SRC_ORDER:
            name = '天堂'
        rest = dict(ext)
        rest.pop('src', None)
        rest.pop('name', None)
        self._build(name, rest)

    def getName(self):
        return self.src + '·4K'

    def destroy(self):
        try:
            self.eng = None
        except Exception:
            pass

    def _e(self):
        if self.eng is None:
            self._build('天堂', {})
        return self.eng

    # -------------------------------------------------- 标准接口
    def homeContent(self, filter=False):
        return self._e().homeContent(filter)

    def homeVideoContent(self):
        return self._e().homeVideoContent()

    def categoryContent(self, tid, pg, filter, extend):
        return self._e().categoryContent(tid, pg, filter, extend)

    def searchContent(self, key, quick, pg="1"):
        return self._e().searchContent(key, quick, pg)

    def detailContent(self, ids):
        return self._e().detailContent(ids)

    def playerContent(self, flag, id, vipFlags=None):
        return self._e().playerContent(flag, id, vipFlags)

    def liveContent(self, params):
        return {'list': []}

class SK4KSpider(_BaseSpider):
    NAME = '四源4K专线'
    SRCS = ('天堂', '布布', '华谊', '苹果')
    SEARCH_WAIT = 2.6
    DETAIL_WAIT = 3.6
    PLAY_WAIT = 8.0

    def __init__(self):
        # init 绝不联网：四个引擎只解析配置；站点不通由各处限时兜住。
        self.obs = {}
        for n in self.SRCS:
            try:
                ob = SK4KRaw()
                ob.init(json.dumps({'src': n}, ensure_ascii=False))
                self.obs[n] = ob
            except Exception:
                pass
        # 四源搜索偶发有子源超过门面 2.8s 预算。晚到的结果仍由后台线程
        # 累加进这里，详情时按 (子源, vid) 回填，保证四源线路不缺。
        self._key_ids = {}
        self._vid_key = {}
        self._lock = threading.Lock()

    def init(self, extend=''):
        return None

    def destroy(self):
        for ob in list(self.obs.values()):
            try:
                ob.destroy()
            except Exception:
                pass

    @staticmethod
    def _b64(raw):
        return base64.urlsafe_b64encode(
            raw.encode('utf-8')).decode('ascii').rstrip('=')

    @staticmethod
    def _unb64(s):
        s = str(s or '')
        s += '=' * (-len(s) % 4)
        return base64.urlsafe_b64decode(
            s.encode('ascii')).decode('utf-8', 'replace')

    def _enc_id(self, ids):
        return 'sk4:' + self._b64(json.dumps(
            ids, ensure_ascii=False, separators=(',', ':')))

    def _dec_id(self, code):
        s = str(code or '')
        if not s.startswith('sk4:'):
            return None
        try:
            v = json.loads(self._unb64(s[4:]))
            return v if isinstance(v, dict) else None
        except Exception:
            return None

    @classmethod
    def _fan(cls, work, wait):
        box, ths = {}, []

        def run(k):
            try:
                box[k] = work(k)
            except Exception:
                pass

        for k in cls.SRCS:
            th = threading.Thread(target=run, args=(k,), daemon=True)
            th.start()
            ths.append(th)
        deadline = time.time() + wait
        for th in ths:
            th.join(max(0.0, deadline - time.time()))
        return box

    def homeContent(self, filter=True):
        return {'class': [], 'list': []}

    def categoryContent(self, tid, pg='1', filter=True, extend=None):
        return {'list': [], 'page': 1, 'pagecount': 1, 'total': 0}

    @staticmethod
    def _key(nm):
        # 布布习惯把片名写成「庆余年 第一季」。只归并「第一季/第1季」这类
        # 默认季后缀；第二季及衍生片一律不合并，防止把错片的线路挂进来。
        k = re.sub(r'\s+', '', str(nm or '')).lower()
        return re.sub(r'(第一季|第1季|season1|s01)$', '', k)

    def _absorb(self, nm, vid, n):
        k = self._key(nm)
        with self._lock:
            self._key_ids.setdefault(k, {}).setdefault(n, vid)
            self._vid_key[(n, vid)] = k
        return k

    def searchContent(self, key, quick=False, pg='1'):
        kw = str(key or '').strip()
        if not kw:
            return {'list': []}

        def work(n):
            lst = (self.obs[n].searchContent(
                kw, quick, str(pg or '1')) or {}).get('list') or []
            # 在线程内就累加：_fan 超时返回后，晚到的子源仍会写进来
            for it in lst:
                if isinstance(it, dict):
                    nm = str(it.get('vod_name') or '').strip()
                    vid = str(it.get('vod_id') or '').strip()
                    if nm and vid:
                        self._absorb(nm, vid, n)
            return lst

        box = self._fan(work, self.SEARCH_WAIT)
        # 四源同名合并成一张卡，id 里带上目前已知的每个子源 vod_id。
        merged, order = {}, []
        for n in self.SRCS:
            for it in (box.get(n) or []):
                if not isinstance(it, dict):
                    continue
                nm = str(it.get('vod_name') or '').strip()
                vid = str(it.get('vod_id') or '').strip()
                if not nm or not vid:
                    continue
                k = self._key(nm)
                if k not in merged:
                    merged[k] = {
                        'vod_name': nm,
                        'vod_pic': it.get('vod_pic') or '',
                        'vod_remarks': it.get('vod_remarks') or ''}
                    order.append(k)
                elif nm == kw:
                    # 优先用与搜索词完全一致的片名，strict_match 才能命中
                    merged[k]['vod_name'] = nm
        with self._lock:
            snap = dict((k, dict(v)) for k, v in self._key_ids.items())
        return {'list': [
            {'vod_id': self._enc_id(snap.get(k, {})),
             'vod_name': merged[k]['vod_name'],
             'vod_pic': merged[k]['vod_pic'],
             'vod_remarks': merged[k]['vod_remarks']}
            for k in order[:24] if snap.get(k)]}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        code = str(raw or '')
        idmap = dict(self._dec_id(code) or {})
        # 用累加缓存回填：本次搜索里晚到、没编进卡片 id 的子源也补上
        with self._lock:
            snap = dict((k, dict(v)) for k, v in self._key_ids.items())
            keys = [self._vid_key.get((n, v)) for n, v in idmap.items()]
        for k in keys:
            for n2, v2 in (snap.get(k) or {}).items():
                idmap.setdefault(n2, v2)
        if not idmap:
            # 兜底：非本源编码的 id，四个子源拿同一个 id 各试一次
            idmap = dict((n, code) for n in self.SRCS)

        def work(n):
            vid = idmap.get(n)
            if not vid:
                return None
            v = (self.obs[n].detailContent([vid]) or {}).get('list') or []
            return v[0] if v and isinstance(v[0], dict) else None

        box = self._fan(work, self.DETAIL_WAIT)
        froms, urls, meta = [], [], None
        for n in self.SRCS:
            v = box.get(n)
            if not isinstance(v, dict):
                continue
            if meta is None:
                meta = v
            fr = str(v.get('vod_play_from') or '').split('$$$')
            ur = str(v.get('vod_play_url') or '').split('$$$')
            for i, f in enumerate(fr):
                f = str(f or '').strip()
                if not f:
                    continue
                seg = ur[i] if i < len(ur) else ''
                eps = []
                for part in str(seg).split('#'):
                    part = part.strip()
                    if not part:
                        continue
                    nm, sep, pid = part.partition('$')
                    if not sep:
                        nm, pid = '正片', part
                    eps.append('%s$sk4|%s|%s'
                               % (nm.strip() or '正片', n, pid))
                if eps:
                    froms.append('%s·%s' % (n, f))
                    urls.append('#'.join(eps))
        if not froms:
            return {'list': []}
        vod = dict(meta or {})
        vod['vod_id'] = code
        vod['vod_play_from'] = '$$$'.join(froms)
        vod['vod_play_url'] = '$$$'.join(urls)
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        pid = str(id or '')
        name, rest = '', pid
        if pid.startswith('sk4|'):
            p = pid[4:].split('|', 1)
            if len(p) == 2:
                name, rest = p[0], p[1]
        f = str(flag or '')
        if name not in self.obs:
            for n in self.SRCS:
                if f.startswith(n):
                    name = n
                    break
        if name not in self.obs:
            name = self.SRCS[0]
        ob = self.obs.get(name)
        if ob is None:
            return {'parse': 0, 'url': '', 'header': {}}
        for n in self.SRCS:
            if f.startswith(n + '·'):
                f = f[len(n) + 1:]
                break
        box = {}

        def run():
            try:
                box['r'] = ob.playerContent(f, rest, vipFlags)
            except Exception:
                pass

        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(self.PLAY_WAIT)
        r = box.get('r')
        return r if isinstance(r, dict) else {
            'parse': 0, 'url': '', 'header': {}}

try:
    import requests as _pd_requests
except Exception:
    _pd_requests = None

class PDSpider(_BaseSpider):
    NAME = '懂片帝'
    SIGN_KEY = "8b9a908a05eac640e1ee06f52acaa741bfe4ba9e004eeffdbeb635e532e06666"
    KINDS = [("all", "全部"), ("movie", "电影"), ("series", "剧集"), ("short_drama", "短剧"), ("anime", "动漫"), ("variety", "综艺")]
    WINDOWS = [("day", "日榜"), ("week", "周榜"), ("month", "月榜"), ("total", "总榜")]

    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = "https://dongpian17.com"
        self.ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"
        self.session = _pd_requests.Session() if _pd_requests else None
        self.account, self.password, self.cookie_str = "", "", ""
        self._logged_in = False

    def init(self, extend=""):
        try:
            if not extend: extend = getattr(self, 'extend', '')
            if isinstance(extend, str):
                try: ext = json.loads(extend) if extend.strip() else {}
                except Exception: ext = {}
            elif isinstance(extend, dict): ext = extend
            else: ext = {}
            self.host = ext.get("host", self.host).rstrip("/")
            self.ua = ext.get("ua", self.ua)
            self.account = ext.get("account", self.account)
            self.password = ext.get("password", self.password)
            self.cookie_str = ext.get("cookie", self.cookie_str)
            if self.cookie_str:
                self._apply_cookie(self.cookie_str)
                self._logged_in = True
        except Exception: pass

    def getName(self): return self.NAME
    def destroy(self):
        try:
            if self.session: self.session.close()
        except Exception: pass
    def isVideoFormat(self, url): return False
    def manualVideoCheck(self): return False
    def localProxy(self, param): return None

    def _apply_cookie(self, cookie_str):
        try:
            if not self.session: return
            for kv in cookie_str.split(";"):
                kv = kv.strip()
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    self.session.cookies.set(k.strip(), v.strip())
        except Exception: pass

    def _anonymous_login(self):
        if not self.session: return False
        try:
            path = "/v1/users/anonymous"
            headers = self._headers("POST", path, "")
            headers["Content-Type"] = "application/json"
            resp = self.session.post(self.host + path, headers=headers, json={"anonymous_id": "web_" + uuid.uuid4().hex}, timeout=15, verify=False)
            if resp.status_code in (200, 201):
                self._logged_in = True
                return True
        except Exception: pass
        return False

    def _ensure_login(self):
        if self._logged_in: return True
        return self._anonymous_login()

    def _headers(self, method, path, search):
        ts = str(int(time.time() * 1000))
        nonce = os.urandom(16).hex()
        msg = "{}\n{}{}\n{}\n{}".format(method, path, search, ts, nonce)
        sign = hmac.new(self.SIGN_KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()
        return {
            "User-Agent": self.ua, "Accept": "application/json",
            "x-ai-movie-client-name": "movie-search-frontend", "x-ai-movie-client-version": "1.0.0",
            "x-ai-movie-build-version": "dongpiandi-v2026.10.04.1-episode-resume-efd9a7f2e87e-web",
            "x-ai-movie-protocol-version": "2026-07-05.library-v2.playback-v1",
            "x-ai-movie-timestamp": ts, "x-ai-movie-nonce": nonce, "x-ai-movie-signature": sign,
        }

    def _get(self, path, search=""):
        if not self.session: return {}
        try:
            resp = self.session.get(self.host + path + search, headers=self._headers("GET", path, search), timeout=15, verify=False)
            return json.loads(resp.text)
        except Exception: return {}

    def _post(self, path, search, body):
        if not self.session: return {}
        try:
            headers = self._headers("POST", path, search)
            headers["Content-Type"] = "application/json"
            resp = self.session.post(self.host + path + search, headers=headers, json=body, timeout=15, verify=False)
            return json.loads(resp.text)
        except Exception: return {}

    def _resolve_line(self, ticket, retried=False):
        d2 = self._post("/v1/playback/resolve-line", "?view=compact", {"ticket": ticket})
        if d2.get("code") == "playback_user_session_required" and not retried:
            if self._ensure_login():
                d2 = self._post("/v1/playback/resolve-line", "?view=compact", {"ticket": ticket})
        return d2.get("line", {}) or {}

    def homeContent(self, filter):
        classes = [{"type_id": tid, "type_name": tname} for tid, tname in self.KINDS]
        filters = {}
        if filter:
            window_values = [{"n": n, "v": v} for v, n in self.WINDOWS]
            for tid, _ in self.KINDS:
                filters[tid] = [{"key": "window", "name": "榜单", "value": window_values}]
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        data = self._get("/v1/feed/home", "?scope=public&mode=preview&sections=3&cards=12")
        videos = []
        for sec in data.get("sections", []):
            if sec.get("id") == "feed_sec_everyone_watching" or sec.get("type") == "trend":
                for card in sec.get("cards", []): videos.append(self._parse_card(card))
                break
        if not videos:
            for sec in data.get("sections", []):
                for card in sec.get("cards", []): videos.append(self._parse_card(card))
                if videos: break
        return {"list": videos}

    def categoryContent(self, tid, pg, filter, extend):
        window = extend.get("window", "day") if extend else "day"
        search = "?sort=trending&window={}&page={}&limit=20".format(window, pg)
        if tid and tid != "all": search += "&kind=" + tid
        data = self._get("/v1/browse/catalog", search)
        videos = [self._parse_card(card) for card in data.get("cards", [])]
        pagination = data.get("pagination", {}) or {}
        page = int(pg) if str(pg).isdigit() else 1
        pagecount = page + 1 if pagination.get("has_more") else page
        return {"page": page, "pagecount": pagecount, "limit": 20, "total": pagecount * 20, "list": videos}

    def searchContent(self, key, quick, pg="1"):
        q = urllib.parse.quote(str(key or ''))
        data = self._get("/v1/browse/catalog", "?q={}&page=1&limit=20".format(q))
        return {"list": [self._parse_card(c) for c in data.get("cards", [])]}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        data = self._get("/v1/catalog/" + str(vid))
        card = data.get("card", data) if isinstance(data, dict) else {}
        episodes = card.get("episodes") or []
        if (card.get("episode_count") or len(episodes)) > len(episodes):
            episodes = self._fetch_all_episodes(vid, episodes)
        play_urls = []
        for ep in episodes:
            title = ep.get("title") or ep.get("display_name") or "第{}集".format(ep.get("number", ""))
            token = ep.get("token", "")
            if token: play_urls.append("{}${}".format(title, token))
        vod = self._parse_card(card)
        vod["vod_id"] = str(vid)
        lines = []
        if episodes:
            first_token = episodes[0].get("token", "")
            if first_token:
                rdata = self._get("/v1/playback/resolve/" + first_token, "?view=compact")
                lines = rdata.get("line_options", []) or []
        lines = [ln for ln in lines if self._is_official_line(ln)]
        lines.sort(key=lambda ln: 0 if "4K" in (ln.get("label") or "").upper() else 1)
        if lines and play_urls:
            froms, urls_per_line, used_names = [], [], {}
            for ln in lines:
                line_id = ln.get("id", "")
                if not line_id: continue
                label = self._short_line_name(ln.get("label") or ln.get("play_from") or ln.get("provider_id") or "线路")
                if label in used_names:
                    used_names[label] += 1
                    label = "{}{}".format(label, used_names[label])
                else: used_names[label] = 1
                froms.append(label)
                urls_per_line.append("#".join(["{}${}@@{}".format(pu.split("$", 1)[0], pu.split("$", 1)[1], line_id) for pu in play_urls]))
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls_per_line)
        else:
            vod["vod_play_from"] = self.NAME
            vod["vod_play_url"] = "#".join(play_urls)
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        token, line_id = (id.split("@@", 1) + [""])[:2] if "@@" in id else (id, "")
        data = self._get("/v1/playback/resolve/" + token, "?view=compact")
        lines = data.get("line_options", []) or []
        play_url, target = "", None
        if line_id:
            target = next((ln for ln in lines if ln.get("id") == line_id), None)
        if not target and flag and flag != self.NAME:
            target = next((ln for ln in lines if (ln.get("label") or "") == flag or (ln.get("play_from") or "") == flag or self._short_line_name(ln.get("label") or "") == flag), None)
        if target:
            if target.get("url_kind") == "m3u8" and not target.get("resolve_required") and target.get("url"):
                play_url = target["url"]
            else:
                ticket = (target.get("url") or "").replace("resolve://", "")
                if ticket:
                    line = self._resolve_line(ticket)
                    if line.get("url"): play_url = line["url"]
        if not play_url:
            off_lines = [ln for ln in lines if self._is_official_line(ln)]
            fallback = off_lines + [ln for ln in lines if ln not in off_lines]
            for ln in ([l for l in fallback if l.get("selected")] or fallback):
                ticket = (ln.get("url") or "").replace("resolve://", "")
                if ticket:
                    line = self._resolve_line(ticket)
                    if line.get("url"):
                        play_url = line["url"]
                        break
        if not play_url:
            for ln in fallback:
                if ln.get("url_kind") == "m3u8" and not ln.get("resolve_required") and ln.get("url"):
                    play_url = ln["url"]
                    break
        return {"parse": 0, "playUrl": "", "url": play_url, "header": {"User-Agent": self.ua}}

    def _short_line_name(self, label):
        if "官方" in label:
            base = label.split("·")[0].strip()
            for seg in reversed(base.split("-")):
                if "官方" in seg:
                    name = seg.strip()
                    if "4K" in base.upper() and not name.upper().startswith("4K"): name = "4K" + name
                    return name
        return label

    def _is_official_line(self, ln):
        label = ln.get("label") or ""
        provider = (ln.get("provider_id") or "").lower()
        return "官方" in label or provider.startswith("official") or provider.startswith("bytevod")

    def _fetch_all_episodes(self, vid, inline_eps):
        episodes = list(inline_eps)
        try:
            offset = len(episodes)
            while True:
                data = self._get("/v1/catalog/{}/episodes".format(vid), "?limit=48&offset={}".format(offset))
                eps = data.get("episodes", []) or []
                if not eps: break
                episodes.extend(eps)
                if not (data.get("episode_pagination", {}) or {}).get("has_more"): break
                offset += len(eps)
        except Exception: pass
        return episodes

    def _parse_card(self, card):
        return {
            "vod_id": str(card.get("id", "")),
            "vod_name": card.get("title", "") or card.get("normalized_title", ""),
            "vod_pic": card.get("poster_url", "") or card.get("backdrop_url", ""),
            "vod_remarks": card.get("remarks", "") or "",
            "vod_year": str(card.get("year", "") or ""),
            "vod_area": card.get("area", "") or "",
            "vod_director": "、".join(card.get("directors", []) or []),
            "vod_actor": "、".join(card.get("actors", []) or []),
            "vod_content": card.get("content", "") or card.get("description", "") or card.get("blurb", ""),
        }
'''


class Spider(_Base):
    HOST_NAME = '帧屿嗅探'

    def getName(self):
        return '帧屿嗅探'

    # ---------------- 生命周期 ----------------
    def init(self, extend=''):
        self.extend = extend if isinstance(extend, str) else json.dumps(extend)
        self.host = HOST
        self.timeout = 18
        self._parse_extend(extend)

        self._lock = threading.RLock()
        self._ssl_ctx = ssl._create_unverified_context()

        self._rsa1 = None
        self._rsa2 = None
        self._token = ''
        self._ready = False
        self._block_until = 0.0
        self._fail_count = 0
        self._warm_ev = None

        self._cache = {}          # 通用缓存：(key) -> (ts, val)
        self._detail_cache = {}    # vod_id -> (ts, item)
        self._play_cache = {}      # 'pf|pu' -> (ts, url)
        self._line_health = {}     # 线路名 -> [成功数, 失败数, 时间]
        self._token_lines = set()  # 换不出 http 的线路代码（PAN1/JD/v0d...）
        self._probe_cache = {}     # url -> 三态（ok/bad/unknown）
        self._pre_cache = {}       # 'pf|pu' -> (ts, url, kind) 秒播预热
        self._last_hdr = {}
        # 影探补充线路：extend 里 yt=0 可关闭；后台探活，不拖首屏
        self._yt_on = not re.search(r'(^|&)yt=0(&|$)', str(extend or ''))
        if self._yt_on and _YT_STATE['cms_ok'] is None:
            _bg_later(0.6, self._yt_probe)
        try:
            self._dead_lines = set(self._disk.get('dead_lines') or [])
        except Exception:
            self._dead_lines = set()

        # 磁盘缓存：分类 / 首页推荐 / token / udid，跨进程复用
        self._disk = _disk_load()
        # 咕噜咕噜源：extend 里 gl=0 可关闭；后台握手，不拖首屏
        self._gl_c = None
        self._gl_on = not re.search(r'(^|&)gl=0(&|$)', str(extend or ''))
        if self._gl_on:
            _bg_later(0.3, self._gl_alive)
        # 并入的第三方源：后台加载并取分类表，不拖首屏
        self._xf = None
        self._xf_lock = threading.RLock()
        self._xf_cls = {}
        self._xf_on = not re.search(r'(^|&)xf=0(&|$)', str(extend or ''))
        if self._xf_on:
            try:
                self._xf_cls = self._disk.get('xf_cls') or {}
            except Exception:
                self._xf_cls = {}
            _bg_later(0.9, self._xf_boot)
        # 上次各线路的成败记录，用来决定详情里的线路顺序
        try:
            for _k, _v in (self._disk.get('line_health') or {}).items():
                if isinstance(_v, list) and len(_v) >= 2:
                    self._line_health[_k] = _v
        except Exception:
            pass
        # 换了接口域名，旧缓存（含 token）一律作废
        if self._disk.get('host') and self._disk.get('host') != self.host:
            self._disk = {}
            _disk_save(self._disk)
        if self._disk.get('host') != self.host:
            self._disk['host'] = self.host
            _disk_save(self._disk)
        self.udid = (self._disk.get('udid') or
                     hashlib.md5((str(time.time()) + str(random.random())).encode())
                     .hexdigest()[:16].upper())
        if self._disk.get('udid') != self.udid:
            self._disk['udid'] = self.udid
            _disk_save(self._disk)
        # 上次的登录态（与同一 udid 绑定）可直接复用，省掉注册+登录两次往返
        if self._disk.get('token') and time.time() - (self._disk.get('token_ts') or 0) < 86400:
            self._token = self._disk['token']

        try:
            self._rsa1 = _rsa_public(PUB1_B64)
        except Exception:
            self._rsa1 = None

        # init 就启动后台预热：用户还在看首页导航时，登录和推荐位已在并行拉取
        try:
            self._warmup(0)
        except Exception:
            pass

    def _parse_extend(self, extend):
        """允许源配置里用 {"host": "...", "timeout": 12} 或 host=... 覆盖域名，
        服务端换域名时不必改文件。"""
        try:
            if isinstance(extend, dict):
                obj = extend
            elif isinstance(extend, str) and extend.strip().startswith('{'):
                obj = json.loads(extend)
            else:
                obj = None
            if isinstance(obj, dict):
                h = obj.get('host') or obj.get('api') or obj.get('base')
                if isinstance(h, str) and h.startswith('http'):
                    self.host = h.strip().rstrip('/')
                t = obj.get('timeout')
                if isinstance(t, (int, float)) and 3 <= t <= 60:
                    self.timeout = int(t)
                return
        except Exception:
            pass
        if isinstance(extend, str):
            mm = re.search(r'host\s*=\s*(https?://[^\s&,;]+)', extend)
            if mm:
                self.host = mm.group(1).rstrip('/')

    def destroy(self):
        try:
            self._ready = False
            self._cache.clear()
            self._detail_cache.clear()
            self._play_cache.clear()
        except Exception:
            pass

    # ---------------- 网络 ----------------
    def _http(self, url, data=None, headers=None, timeout=None, retries=2):
        last = None
        for i in range(retries + 1):
            try:
                req = urllib.request.Request(url, data=data, headers=headers or {})
                resp = urllib.request.urlopen(
                    req, timeout=timeout or self.timeout, context=self._ssl_ctx)
                raw = resp.read()
                enc = (resp.headers.get('Content-Encoding') or '').lower()
                if enc == 'gzip' and raw[:2] == b'\x1f\x8b':
                    raw = gzip.decompress(raw)
                return raw
            except urllib.error.HTTPError as e:
                last = e
                # 4xx/5xx 重试没意义，交给上层判断
                if 400 <= e.code < 500:
                    break
            except Exception as e:
                last = e
                if i < retries:
                    time.sleep(0.35 * (i + 1))
        raise last if last else RuntimeError('http failed')

    def _ensure(self):
        """懒登录 + 取二级公钥；失败冷却 45 秒，绝不把异常抛给客户端。"""
        with self._lock:
            if self._ready and self._rsa2 is not None:
                return True
            if self._rsa1 is None:
                try:
                    self._rsa1 = _rsa_public(PUB1_B64)
                except Exception:
                    return False
            now = time.time()
            if self._block_until > now:
                return False
            for i in range(3):
                try:
                    if not self._token:
                        # 登录与取公钥互不依赖，并发发出，省掉一整个往返
                        th = threading.Thread(target=self._login, daemon=True)
                        th.start()
                        try:
                            self._zone()
                        finally:
                            th.join(timeout=8)
                    else:
                        self._zone()
                    if self._rsa2 is not None:
                        self._ready = True
                        self._block_until = 0
                        return True
                except Exception:
                    pass
                if i < 2:
                    time.sleep(0.4 * (i + 1))
            self._ready = False
            self._block_until = time.time() + 45
            return False

    def _invalidate(self):
        """token / 二级公钥失效时清状态，下次调用立刻重登（绕过冷却）"""
        with self._lock:
            self._ready = False
            self._rsa2 = None
            self._token = ''
            self._block_until = 0

    def _login(self):
        """先登录，账号不存在才注册。
        注册与第二次登录并行发出：账号已存在时直接命中，首次安装也能省一个往返。"""
        self._token = self._try_login()
        if self._token:
            self._save_token()
            return
        reg = threading.Thread(target=self._register, daemon=True)
        reg.start()
        self._token = self._try_login()
        try:
            reg.join(8)
        except Exception:
            pass
        if not self._token:
            self._token = self._try_login()
        if self._token:
            self._save_token()

    def _register(self):
        try:
            name = 'tv_%s' % self.udid[:10].lower()
            body = json.dumps({'username': name,
                               'password': hashlib.md5(('tv' + self.udid).encode()).hexdigest(),
                               'udid': self.udid}).encode()
            self._http(self.host + '/api/ex/v3/user/register', body, {
                'User-Agent': UA, 'Content-Type': 'application/json'}, timeout=8, retries=0)
        except Exception:
            pass

    def _try_login(self):
        try:
            name = 'tv_%s' % self.udid[:10].lower()
            body = json.dumps({'username': name,
                               'password': hashlib.md5(('tv' + self.udid).encode()).hexdigest(),
                               'udid': self.udid}).encode()
            d = self._http(self.host + '/api/ex/v3/user/login', body, {
                'User-Agent': UA, 'Content-Type': 'application/json'}, timeout=10)
            j = json.loads(d)
            if str(j.get('code')) not in ('200', '0', 'None'):
                return ''
            data = j.get('data') or {}
            if not isinstance(data, dict):
                return ''
            return (data.get('token')
                    or (data.get('user') or {}).get('token') or '')
        except Exception:
            return ''

    def _save_token(self):
        # token 与 udid 一起落盘，下次冷启动省掉注册+登录
        try:
            self._disk['token'] = self._token
            self._disk['token_ts'] = time.time()
            _disk_save(self._disk)
        except Exception:
            pass

    def _zone(self):
        if self._rsa1 is None:
            return
        ts = int(time.time() * 1000)
        rnd = _rnd(16)
        sign = base64.b64encode(self._rsa1.encrypt((str(ts) + rnd).encode())).decode()
        body = (_f(1, 0, _varint(ts)) + _f(2, 2, sign.encode()) +
                _f(3, 2, rnd.encode()) + _f(4, 2, rnd.encode()) + _f(5, 2, rnd.encode()))
        P = {'plat': 'tv', 'vOs': '16', '_vOsCode': '36', 'vApp': VC,
             'vName': '3.0.2.6', 'pkg': PKG, 'appName': APP_NAME_ENC,
             'udid': self.udid, 'uuid': self.udid, 'chid': '10000',
             'androidID': self.udid, 'net': '1', 'young': 0, 'tenantId': '*',
             'v': 1, 'device': 0, 'lang': 'zh', 'country': 'CN', 'cpu': 'arm64-v8a'}
        d = self._http(self.host + '/api/v5/find/app/zone', body, {
            'User-Agent': UA, 'Content-Type': 'application/x-protobuf',
            'Accept': 'application/x-protobuf', 'Cache-Control': 'no-cache',
            'publicParams': json.dumps(P, separators=(',', ':'))},
            timeout=15)
        top = _pb(d)
        inner = _all_bytes(top, 3)
        if not inner:
            raise ValueError('no secondary key')
        strs = {fn: v for fn, wt, v in _pb(inner[0]) if wt == 2}
        parts = [strs.get(k, b'') for k in (1, 2, 4, 5)]
        key = b''.join(parts).decode()
        if len(key) < 32:
            raise ValueError('bad secondary key')
        self._rsa2 = _rsa_public(key)

    def _hdr(self):
        ts = int(time.time() * 1000)
        rnd = _rnd(16)
        sig = base64.b64encode(self._rsa2.encrypt((str(ts) + rnd + VC).encode())).decode()
        ao = base64.b64encode(AES.new(SAFE, AES.MODE_ECB).encrypt(  # noqa: F821
            _pad((str(ts) + rnd).encode(), 16))).decode()
        J = {'country': 'CN', 'vName': '3.0.2.6', 'cpuId': '', 'young': 0,
             'facturer': 'OnePlus', 'pkg': PKG, 'uuid': self.udid,
             'resolution': '1080x2256', 'mac': '02%3A00%3A00%3A00%3A00',
             'sig': sig, 'abid': '7470', 'model': 'PJX110', 'plat': 'tv',
             'udid': self.udid, 'dpi': '480', 'net': '1', 'lang': 'zh',
             'random_str': rnd, 'brand': 'OnePlus', 'timestamp': ts,
             'density': '3.0', 'appName': APP_NAME_ENC,
             'cpu': 'arm64-v8a', 'chid': '10000', 'carrier': '%E8%81%94%E9%80%9A',
             'sig2': ao[:8], 'v': 1, 'sig3': ao[8:], 'tenantId': '*',
             '_vOsCode': '36', 'vOs': '16', 'vApp': VC, 'device': 0,
             'androidID': self.udid}
        h = {'User-Agent': UA, 'Accept': 'application/json',
             'Cache-Control': 'no-cache',
             'publicParams': json.dumps(J, separators=(',', ':'), ensure_ascii=False)}
        if self._token:
            h['token'] = self._token
        return h

    # ---------------- 加密参数 ----------------
    def _dec_data(self, data):
        """ex/v3 的 data 是双层 AES：先 SAFECODE 解，再 SAFE 解"""
        try:
            if not data or not isinstance(data, str):
                return data
            r1 = _unpad(AES.new(SAFECODE.encode(), AES.MODE_ECB).decrypt(  # noqa: F821
                base64.b64decode(data)))
            r2 = _unpad(AES.new(SAFE, AES.MODE_ECB).decrypt(  # noqa: F821
                base64.b64decode(r1)))
            return json.loads(r2.decode('utf-8', 'replace'))
        except Exception:
            return None

    def _secure_map(self, param):
        """详情/播放走 map 直传：k=v&k2=v2 拼接后 + 时间戳，再单层 AES(SAFECODE)"""
        ts = int(time.time() * 1000)
        rnd = _rnd(16)
        plain = (param + str(ts)).encode()
        ct = AES.new(SAFECODE.encode(), AES.MODE_ECB).encrypt(_pad(plain, 16))  # noqa: F821
        b64 = base64.b64encode(ct).decode()
        return (_f(1, 2, (rnd + b64[:4]).encode()) +
                _f(2, 2, b64[4:].encode()) +
                _f(3, 2, _rnd(20).encode()) + _f(4, 0, _varint(ts)) +
                _f(5, 2, rnd.encode()))

    def _secure(self, mapkv):
        """proto/v5 偶发需要双层 AES 的 query= 封装（保留兼容）"""
        e1 = base64.b64encode(AES.new(SAFE, AES.MODE_ECB).encrypt(  # noqa: F821
            _pad(mapkv.encode(), 16))).decode()
        e2 = base64.b64encode(AES.new(SAFECODE.encode(), AES.MODE_ECB).encrypt(  # noqa: F821
            _pad(e1.encode(), 16))).decode()
        ts = int(time.time() * 1000)
        rnd16 = _rnd(16)
        b64 = base64.b64encode(AES.new(SAFECODE.encode(), AES.MODE_ECB).encrypt(  # noqa: F821
            _pad((('query=' + e2) + str(ts)).encode(), 16))).decode()
        return (_f(1, 2, (rnd16 + b64[:4]).encode()) +
                _f(2, 2, b64[4:].encode()) +
                _f(3, 2, _rnd(20).encode()) + _f(4, 0, _varint(ts)) +
                _f(5, 2, rnd16.encode()))

    # ---------------- 统一请求入口 ----------------
    def _proto(self, path, qs, retry_auth=True, timeout=None, retries=2):
        """返回 protobuf 顶层字段列表；失败返回 None。非 200 时重登一次再试。
        两次尝试共享同一个超时预算，避免个别慢接口把播放拖到一分钟。"""
        t0 = time.time()
        budget = timeout or self.timeout
        for attempt in (0, 1):
            left = budget - (time.time() - t0)
            if left <= 1:
                return None
            if not self._ensure():
                return None
            try:
                hh = self._hdr()
                hh.update({'Content-Type': 'application/x-protobuf',
                           'Accept': 'application/x-protobuf'})
                raw = self._http(self.host + path, self._secure_map(qs), hh,
                                 timeout=left, retries=retries)
                top = _pb(raw)
            except Exception:
                if attempt == 0:
                    time.sleep(0.4)
                    continue
                return None
            code = _first_int(top, 1, 0)
            if code == 200:
                self._fail_count = 0
                return top
            # 签名/ token 过期（100001 等）或 401：清状态重登后重试一次
            self._fail_count += 1
            if not retry_auth or attempt == 1:
                return top
            self._invalidate()
            time.sleep(0.2)
        return None

    # ---------------- 缓存 ----------------
    def _cache_get(self, store, key, ttl):
        try:
            ts, val = store.get(key) or (0, None)
            if ts and time.time() - ts < ttl:
                return val
        except Exception:
            pass
        return None

    def _cache_put(self, store, key, val, limit=300):
        try:
            if len(store) > limit:
                store.clear()
            store[key] = (time.time(), val)
        except Exception:
            pass

    # ---------------- 解析 ----------------
    def _parse_list_item(self, v):
        """列表/搜索共用：字段 3=id 5=名称 2=海报 13=备注 4=简介 14=年份"""
        info = {'vod_id': '', 'vod_name': '', 'vod_pic': '', 'vod_remarks': ''}
        try:
            fields = _pb(v)
        except Exception:
            return None
        for fn, wt, v2 in fields:
            if fn == 3 and wt == 0:
                info['vod_id'] = str(v2)
            elif fn == 5 and wt == 2:
                info['vod_name'] = _txt(v2)
            elif fn == 2 and wt == 2:
                pic = _pick_pic(v2)
                if pic:
                    info['vod_pic'] = pic
            elif fn == 13 and wt == 2:
                info['vod_remarks'] = _txt(v2)
            elif fn == 14 and wt == 0:
                info['vod_year'] = str(v2)
        if not info['vod_name'] and not info['vod_id']:
            return None
        return info

    def _list_from_top(self, top):
        out = []
        if not top:
            return out
        data = _all_bytes(top, 3)
        if not data:
            return out
        for fn, wt, v in _pb(data[0]):
            if fn != 1 or wt != 2:
                continue
            it = self._parse_list_item(v)
            if it and it['vod_id']:
                out.append(it)
        return out

    def _tags(self, allow_network=True):
        """首页配置：分类 + 推荐位（服务端下发的真实结构，77KB 双层加密）"""
        cached = self._cache_get(self._cache, 'tags', 300)
        if cached:
            return cached
        tags = []
        if allow_network:
            try:
                if self._ensure():
                    d = self._http(self.host + '/api/ex/v3/security/tag/list', None,
                                   self._hdr(), timeout=12)
                    tags = self._dec_data(json.loads(d).get('data')) or []
                    if not isinstance(tags, list):
                        tags = []
            except Exception:
                tags = []
        if tags:
            self._cache_put(self._cache, 'tags', tags)
            # 落盘：下次冷启动直接出首页，不再等 4 次握手
            try:
                self._disk['tags'] = tags
                self._disk['tags_ts'] = time.time()
                _disk_save(self._disk)
            except Exception:
                pass
        return tags

    def _tags_disk(self, ttl):
        try:
            ts = self._disk.get('tags_ts') or 0
            tags = self._disk.get('tags')
            if tags and isinstance(tags, list) and time.time() - ts < ttl:
                return tags
        except Exception:
            pass
        return []

    def _warmup(self, wait=0.0):
        """后台预热：登录/取公钥/拉首页配置，绝不阻塞界面"""
        ev = self._warm_ev
        if ev is not None and not ev.is_set():
            if wait:
                ev.wait(wait)
            return
        with _WARM_LOCK:
            ev = self._warm_ev
            if ev is not None and not ev.is_set():
                pass
            else:
                ev = threading.Event()
                self._warm_ev = ev

                def run():
                    try:
                        self._tags()
                    except Exception:
                        pass
                    finally:
                        ev.set()
                threading.Thread(target=run, daemon=True).start()
        if wait:
            ev.wait(wait)

    # ---------------- 首页 ----------------
    def homeContent(self, filter=False):
        """导航栏必须零网络：先出磁盘缓存的分类，再后台刷新。
        原实现在这里串行走 注册→登录→zone→tag/list 四次往返，
        实测 6~14 秒，这就是“导航栏加载慢”的直接原因。"""
        cats = []
        seen = set()
        self._live_tids = set()      # 直播分类 id：首页推荐要排除
        tags = self._tags_disk(7 * 86400) or self._cache_get(self._cache, 'tags', 300) or []
        try:
            for t in tags:
                tid = str(t.get('typeId') or '')
                if not tid or tid in seen:
                    continue
                if str(t.get('state', '1')) == '0':
                    continue
                seen.add(tid)
                cname = t.get('typeName') or t.get('name') or ''
                if self._is_live_cat(tid, cname):
                    self._live_tids.add(tid)
                cats.append({'type_id': tid, 'type_name': cname})
            order = {str(t.get('typeId')): t.get('displayOrder', 99)
                     for t in tags if t.get('typeId')}
            cats.sort(key=lambda c: order.get(c['type_id'], 99))
        except Exception:
            cats = []
        if not cats:
            cats = [{'type_id': tid, 'type_name': name} for tid, name in FALLBACK_CATS]
        else:
            # 服务端配置偶尔漏项（例如漫剧），有内容的分类补回来
            for tid, name in FALLBACK_CATS:
                if tid == '25' or tid in seen:
                    continue
                seen.add(tid)
                cats.append({'type_id': tid, 'type_name': name})
        # 咕噜分类：零网络。只要源没被 extend 关掉就挂上；连不上时点进去会自动重建会话重试
        gl_on = self._gl_on
        if gl_on:
            for c in GL_CATS:
                cats.append({'type_id': 'gl:' + c['type_id'],
                             'type_name': '咕噜·' + c['type_name']})
        # 并入的第三方源分类：零网络（静态表或上次拿到的分类表），确认失效的自动隐藏
        xf_filters = {}
        if self._xf_on:
            for tag in ('pd', 'ff', 'xf'):
                if self._xf_state(tag) is False:
                    continue
                conf = self._xf_cls.get(tag) or {}
                for tid, name in (conf.get('class') or XF_FALLBACK.get(tag) or []):
                    cats.append({'type_id': 'xf:' + tag + ':' + str(tid),
                                 'type_name': XF_LABEL[tag] + '·' + str(name)})
                    fl = (conf.get('filters') or {}).get(str(tid))
                    if fl:
                        xf_filters['xf:' + tag + ':' + str(tid)] = fl
        # 直播只作为分类入口存在（点进去才请求），首页推荐里不出现
        self._live_tids.update(('25', 'gl:live'))
        # 历史有内容才挂“最近在看”，且只读缓存，不为它联网
        try:
            if self._cache_get(self._cache, 'history', 180):
                cats.append({'type_id': 'history', 'type_name': '最近在看'})
        except Exception:
            pass
        # 后台把登录态和首页数据备好，下一次点进来就全命中
        try:
            self._warmup(0)
        except Exception:
            pass
        filters = self._gl_filters() if gl_on else {}
        filters.update(xf_filters)
        return {'class': cats, 'filters': filters}

    def _is_live_cat(self, tid, name):
        """判断是不是直播分类（按名字，不额外联网）"""
        n = str(name or '')
        if str(tid) == '25' or str(tid).endswith(':live'):
            return True
        return any(k in n for k in ('直播', '电视直播', 'CCTV', '卫视', '广播', '听书'))

    def _vod_only(self, items):
        """首页推荐过滤：去掉直播频道/电视台一类的条目，只留点播"""
        out = []
        live_kw = ('直播', 'CCTV', '央视', '卫视', '频道', '广播', '电台', 'FM',
                   '湖南卫视', '浙江卫视', '东方卫视', '江苏卫视', '北京卫视', '翡翠台',
                   '凤凰', 'TVB', '新闻台', '体育台')
        for x in items or []:
            try:
                vid = str(x.get('vod_id') or '')
                if vid in ('25', 'gl:live') or vid.startswith('gl:live://'):
                    continue
                nm = str(x.get('vod_name') or '')
                rk = str(x.get('vod_remarks') or '')
                if any(k in nm for k in live_kw) or any(k in rk for k in ('直播', '频道', '个频道')):
                    continue
                out.append(x)
            except Exception:
                out.append(x)
        return out

    def _home_items(self, tags):
        items = []
        seen = set()
        live = getattr(self, '_live_tids', set()) or set()
        try:
            for t in tags:
                if str(t.get('typeId') or '') in live:
                    continue      # 直播分类的推荐位不进首页
                # 轮播图（link 里带视频 id）
                for c in (t.get('carousels') or []):
                    mm = re.search(r'id=(\d+)', str(c.get('link') or ''))
                    if not mm or mm.group(1) in seen:
                        continue
                    seen.add(mm.group(1))
                    items.append({'vod_id': mm.group(1),
                                  'vod_name': c.get('title') or '',
                                  'vod_pic': c.get('cover') or c.get('picLink') or '',
                                  'vod_remarks': '推荐'})
                # 各分类推荐位
                for sec in (t.get('sections') or []):
                    for v in (sec.get('vodList') or []):
                        vid = str(v.get('id') or '')
                        if not vid or vid in seen:
                            continue
                        seen.add(vid)
                        cover = v.get('coverImage')
                        if isinstance(cover, dict):
                            cover = cover.get('path') or cover.get('thumbnailPath') or ''
                        items.append({'vod_id': vid,
                                      'vod_name': v.get('name') or '',
                                      'vod_pic': cover or '',
                                      'vod_remarks': v.get('remark') or v.get('clazz') or ''})
        except Exception:
            pass
        return items

    def homeVideoContent(self):
        """首页推荐：命中磁盘缓存立刻返回；没缓存时最多等 1.5 秒预热，
        等不到就先给空列表，界面不再被 4 次握手拖住。"""
        cached = self._cache_get(self._cache, 'home', 1800)
        if cached and len(cached) > 0:
            return {'list': self._vod_only(self._ext_home(cached))}

        disk_home = self._disk.get('home')
        if disk_home and len(disk_home) > 0 and time.time() - (self._disk.get('home_ts') or 0) < 1800:
            self._cache_put(self._cache, 'home', disk_home)
            return {'list': self._vod_only(self._ext_home(disk_home))}

        tags = self._tags_disk(6 * 3600) or self._cache_get(self._cache, 'tags', 300) or []
        if not tags:
            # 已经确认拉取失败（冷却中）就别再干等
            if self._block_until > time.time():
                return {'list': []}
            # 有界等待：预热线程（init 时已启动）最多等 2.5 秒，等不到先给空
            self._warmup(2.5)
            tags = self._cache_get(self._cache, 'tags', 300) or []

        items = self._home_items(tags)
        if not items and self._ready:
            items = self._list('page=1&pagesize=24')
        if items:
            self._cache_put(self._cache, 'home', items)
            try:
                self._disk['home'] = items
                self._disk['home_ts'] = time.time()
                _disk_save(self._disk)
            except Exception:
                pass
        items = self._vod_only(self._ext_home(items or []))
        return {'list': items}

    def _history_items(self):
        cached = self._cache_get(self._cache, 'history', 180)
        if cached is not None:
            return cached
        out = []
        try:
            if not self._ensure():
                return []
            hh = self._hdr()
            hh['Accept'] = 'application/json'
            # 必须用本机注册的账号，不能读别人的 username
            name = 'tv_%s' % self.udid[:10].lower()
            d = self._http(self.host + '/api/ex/v3/user/history?username=' +
                           urllib.parse.quote(name), None, hh, timeout=12)
            rows = json.loads(d).get('data') or []
            for it in rows if isinstance(rows, list) else []:
                if not isinstance(it, dict):
                    continue
                vid = str(it.get('videoId') or it.get('vodId') or '')
                url = str(it.get('videoUrl') or it.get('playUrl') or '')
                if '|' in vid:
                    frm, url2 = vid.split('|', 1)
                    url = url or url2
                else:
                    frm = str(it.get('vodPlayFrom') or it.get('from') or '')
                if not (url or '').startswith('http'):
                    continue
                out.append({
                    'vod_id': 'h$%s$%s' % (frm, url),
                    'vod_name': it.get('videoName') or it.get('name') or '继续观看',
                    'vod_pic': it.get('videoCover') or it.get('pic') or '',
                    'vod_remarks': '%s·第%s集' % (frm or '继续', it.get('videoPart', '')),
                })
        except Exception:
            out = []
        self._cache_put(self._cache, 'history', out)
        return out

    def _history_list(self):
        return self._history_items()

    # ---------------- 分类列表 ----------------
    def _list(self, qs):
        key = 'list:' + qs
        cached = self._cache_get(self._cache, key, 60)
        if cached is not None:
            return cached
        out = []
        try:
            top = self._proto('/api/proto/v5/drama/category', qs)
            out = self._list_from_top(top)
        except Exception:
            out = []
        if out:
            self._cache_put(self._cache, key, out, limit=200)
        return out

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            if str(tid) == 'history':
                lst = self._history_items()
                return {'list': lst, 'page': 1, 'pagecount': 1,
                        'limit': 40, 'total': len(lst)}
            if str(tid).startswith('gl:'):
                return self._gl_category(str(tid)[3:], pg, extend)
            if str(tid).startswith('xf:'):
                tag, _, sub = str(tid)[3:].partition(':')
                return self._xf_category(tag, sub, pg, extend)
            qs = 'page=%d&pagesize=24&typeId1=%s' % (pg, urllib.parse.quote(str(tid)))
            lst = self._list(qs)
            # 结果不足一页说明到底了，别再让客户端无限翻
            pagecount = pg if len(lst) < 24 else 999
            return {'list': lst, 'page': pg, 'pagecount': pagecount,
                    'limit': 24, 'total': pagecount * 24 if pagecount < 999 else 99999}
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 24, 'total': 0}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        try:
            if isinstance(ids, str):
                ids = [ids]
            ids = list(ids or [])
            if not ids:
                return {'list': []}
        except Exception:
            return {'list': []}
        pid = str(ids[0])

        if pid.startswith('h$'):
            try:
                _, frm, url = pid.split('$', 2)
            except Exception:
                return {'list': []}
            return {'list': [{'vod_id': pid, 'vod_name': '继续观看',
                              'vod_play_from': frm or '正片',
                              'vod_play_url': '正片$%s' % url,
                              'vod_pic': '',
                              'vod_content': '播放历史·线路:' + (frm or '正片')}]}

        if pid.startswith('gl:'):
            return self._gl_detail(pid)
        if pid.startswith('xf:'):
            return self._xf_detail(pid)
        cached = self._cache_get(self._detail_cache, pid, 600)
        if cached:
            return {'list': [cached]}

        try:
            top = self._proto('/api/proto/v5/drama/getDetail', 'id=' + urllib.parse.quote(pid))
            code = _first_int(top, 1, 0) if top else 0
            data = _all_bytes(top or [], 3)
            if code != 200 or not data:
                raise ValueError('detail unavailable')
            item = self._parse_detail(pid, data[0])
            if item and item.get('vod_name'):
                # 影探站点能连上才并入它的线路（查过一次有缓存，基本不增加耗时）
                if self._yt_on and _YT_STATE['cms_ok'] is True:
                    item = self._yt_enrich(item)
                self._cache_put(self._detail_cache, pid, item, limit=200)
                self._spawn_prewarm(item)
            return {'list': [item] if item else []}
        except Exception:
            # 详情失败时用列表缓存兜底，至少能显示名字/海报而不是整页空白
            fb = self._cache_get(self._cache, 'name:' + pid, 1800)
            if fb:
                return {'list': [dict(fb, vod_play_from='', vod_play_url='')]}
            return {'list': []}

    def _spawn_prewarm(self, item):
        """详情一回来就在后台把默认线路首集换好（不阻塞详情返回）"""
        try:
            frs = (item.get('vod_play_from') or '').split('$$$')
            segs = (item.get('vod_play_url') or '').split('$$$')
            if not frs or not segs or not frs[0]:
                return
            first = segs[0].split('#')[0]
            if '$' not in first:
                return
            payload = first.split('$', 1)[1]
            if payload.startswith('http'):
                pf, pu = '', payload
            else:
                jm = json.loads(base64.b64decode(payload))
                pf, pu = str(jm.get('vodPlayFrom') or ''), str(jm.get('playUrl') or '')
            if not pu or (pf or '') in self._token_lines:
                return
            threading.Thread(target=self._prewarm,
                             args=(frs[0], pf, pu), daemon=True).start()
            # 4K 优先：另有更高画质线路时，把它的首集也提前备好
            if _q_rank(frs[0]) > 0:
                for i, nm in enumerate(frs[1:], 1):
                    if _q_rank(nm) == 0 and i < len(segs):
                        ep = segs[i].split('#')[0]
                        if '$' not in ep:
                            break
                        pl = ep.split('$', 1)[1]
                        if pl.startswith('http'):
                            pf2, pu2 = '', pl
                        else:
                            j2 = json.loads(base64.b64decode(pl))
                            pf2, pu2 = str(j2.get('vodPlayFrom') or ''), str(j2.get('playUrl') or '')
                        if pu2 and pf2 not in self._token_lines:
                            threading.Thread(target=self._prewarm,
                                             args=(nm, pf2, pu2), daemon=True).start()
                        break
        except Exception:
            pass

    def _parse_detail(self, pid, blob):
        out = {'vod_id': pid}
        eps = []
        for fn, wt, v in _pb(blob):
            if wt == 2 and fn == 29:
                ep = {}
                for f3, w3, v3 in _pb(v):
                    if w3 == 2:
                        ep[f3] = _txt(v3)
                if ep.get(4):
                    eps.append(ep)
                continue
            if wt != 2:
                if fn == 18 and 'vod_year' not in out:
                    out['vod_year'] = str(v)
                continue
            if fn == 9 and 'vod_name' not in out:
                out['vod_name'] = _txt(v)
            elif fn == 1 and 'vod_area' not in out:
                out['vod_area'] = _txt(v)
            elif fn == 2 and 'vod_pic' not in out:
                pic = _pick_pic(v)
                if pic:
                    out['vod_pic'] = pic
            elif fn == 6 and 'vod_content' not in out:
                out['vod_content'] = re.sub(r'<[^>]+>', '', _txt(v))
            elif fn == 12 and 'vod_director' not in out:
                out['vod_director'] = _txt(v)
            elif fn == 25 and 'vod_actor' not in out:
                out['vod_actor'] = _txt(v)
            elif fn == 26 and 'vod_remarks' not in out:
                out['vod_remarks'] = _txt(v)
            elif fn == 28 and 'vod_note' not in out:
                out['vod_note'] = _txt(v)

        # 分集 -> 线路：ep[4]=playUrl ep[9]=线路代码 ep[10]=线路中文名
        lines, order, direct, webc, tokc = {}, [], {}, {}, {}
        for ep in eps:
            title = ep.get(2) or ep.get(3) or ''
            pth = ep.get(4) or ''
            src = ep.get(9) or ''
            line = (ep.get(10) or src or '正片').strip() or '正片'
            if line not in lines:
                lines[line] = []
                order.append(line)
                direct[line] = 0
            if pth.startswith('http'):
                direct[line] += 1
                if _is_web(pth):
                    webc[line] = webc.get(line, 0) + 1
                # 直链也带上线路信息：万一直链挂了，播放时还能自动换到别的线路
                ep_url = _b64j({'vodPlayFrom': src, 'playUrl': pth,
                                'vodId': pid, 'line': line,
                                'idx': len(lines[line]), 'direct': 1})
            else:
                if _TOKEN_RE.match(pth):
                    tokc[line] = tokc.get(line, 0) + 1
                ep_url = _b64j({'vodPlayFrom': src, 'playUrl': pth,
                                'vodId': pid, 'line': line,
                                'idx': len(lines[line])})
            mm = re.match(r'^第?0*(\d{1,4})[集话期](?:完结)?$', title)
            if mm:
                title = mm.group(1)
            lines[line].append('%s$%s' % (title or '正片', ep_url))

        if lines:
            # 下架无法修复的线路：整条线路的地址都是服务端换不出 http 的二次 token
            # （PAN1/PAN2/v0d5aag/zijian_…），或者实测连试连败，点开只会转圈
            keep = []
            for nm in order:
                total = max(1, len(lines[nm]))
                if nm in self._dead_lines:
                    continue
                if tokc.get(nm, 0) >= total:
                    continue
                keep.append(nm)
            if keep and len(keep) < len(order):
                order = keep
                lines = dict((k, v) for k, v in lines.items() if k in keep)

            # 全直链的线路排前面：默认线路就能直接播，token 线留给换线兜底
            pos = {nm: i for i, nm in enumerate(order)}

            def rank(nm):
                d = direct.get(nm, 0)
                total = max(1, len(lines[nm]))
                sc = self._score(nm)
                # 网页线路（腾讯/优酷页面）需要客户端解析器，垫底；
                # 直链优先，真播不出来的直链往后让位给能播的线路
                web = webc.get(nm, 0) >= max(1, total * 0.5)
                tok = tokc.get(nm, 0) >= max(1, total * 0.5)
                # 4K 优先：画质高于“是否直链”，只让明确失效的线路沉底
                return (9 if tok else 8 if web else _q_rank(nm),
                        0 if (d >= total * 0.9 and sc >= 0) else 1,
                        -sc,
                        pos.get(nm, 99))
            order.sort(key=rank)
            out['vod_play_from'] = '$$$'.join(order)
            out['vod_play_url'] = '$$$'.join('#'.join(lines[nm]) for nm in order)
            out['vod_remarks'] = out.get('vod_remarks') or ('全集' if eps else '')
        out.setdefault('vod_name', '')
        out.setdefault('vod_pic', '')
        if out.get('vod_name'):
            # 只缓存名字/海报等静态信息，供详情失败兜底
            self._cache_put(self._cache, 'name:' + pid,
                            {'vod_id': pid, 'vod_name': out['vod_name'],
                             'vod_pic': out['vod_pic'],
                             'vod_remarks': out.get('vod_remarks', '')})
        return out

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg='1'):
        """三源并发搜索：橘汁 + 咕噜 + 片帝同时搜，总预算 2.2 秒，
        谁没回来就先返回已到的结果（不再各等 10s/6s/2s 串行叠加）"""
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        key = (key or '').strip()
        if not key:
            return {'list': [], 'page': pg}
        hit = self._cache_get(self._cache, 'srch:%s:%s' % (key, pg), 180)
        if hit is not None:
            return {'list': hit, 'page': pg, 'pagecount': pg}
        box = {}

        def run_jz():
            try:
                qs = 'page=%d&pagesize=24&searchKeys=%s' % (
                    pg, urllib.parse.quote(key, safe=''))
                top = self._proto('/api/proto/v5/drama/search', qs)
                box['jz'] = self._list_from_top(top)
            except Exception:
                box['jz'] = []

        def run_gl():
            try:
                box['gl'] = self._gl_search(key, pg)
            except Exception:
                box['gl'] = []

        def run_xf():
            try:
                box['xf'] = self._xf_search(key)
            except Exception:
                box['xf'] = []

        tx = threading.Thread(target=run_xf, daemon=True) if self._xf_on else None
        if tx:
            tx.start()
        tj = threading.Thread(target=run_jz, daemon=True); tj.start()
        tg = threading.Thread(target=run_gl, daemon=True) if self._gl_on else None
        if tg:
            tg.start()
        # 总预算 1.8 秒：并发线程各自在跑，这里只等"剩余时间"，不按源串行累加
        deadline = time.time() + 1.8
        for th in (tj, tg, tx):
            if th is None:
                continue
            left = deadline - time.time()
            if left <= 0:
                break
            th.join(left)
        lst = box.get('jz') or []
        if lst:
            self._cache_put(self._cache, 'last_search', lst, limit=5)
        lst += box.get('gl') or []
        lst += box.get('xf') or []
        out = {'list': lst, 'page': pg,
               'pagecount': pg if len(box.get('jz') or []) < 24 else 999}
        if lst:
            self._cache_put(self._cache, 'srch:%s:%s' % (key, pg), lst, limit=80)
        return out

    # ---------------- 播放 ----------------
    def _probe_state(self, url, timeout=3):
        """真机探测，返回三态（借用影探的判断口径，减少误杀）：
          ok      = 真能拉到数据
          bad     = 明确失效（404/403/410/518、过期页、错误页）
          unknown = 超时/TLS 断开等网络原因，不据此否定，交给播放器
        注意：不少 CDN 不认 Range（会回 400/403），Range 探测失败要去掉 Range 再试一次，
        否则会把本来能播的地址误判成坏链。"""
        if not url:
            return 'bad'
        hit = self._cache_get(self._probe_cache, url, 20)
        if hit is not None:
            return hit
        state = 'unknown'
        for use_range in (True, False):
            try:
                hh = {'User-Agent': UA, 'Accept': '*/*'}
                if use_range:
                    hh['Range'] = 'bytes=0-2047'
                req = urllib.request.Request(url, headers=hh)
                resp = urllib.request.urlopen(req, timeout=timeout,
                                              context=self._ssl_ctx)
                try:
                    code = int(getattr(resp, 'status', None) or resp.getcode() or 200)
                    head = resp.read(2048)
                    ct = (resp.headers.get('Content-Type') or '').lower()
                finally:
                    resp.close()
                if not 200 <= code < 400:
                    state = 'bad'
                elif 'text/plain' in ct and head[:1] not in (b'#', b'{', b''):
                    state = 'bad'      # "expired" / "the source ip is forbidden"
                elif b'<html' in head[:120].lower() or b'<!doctype html' in head[:120].lower():
                    state = 'bad'      # 视频地址返回网页
                else:
                    state = 'ok'
                    break
            except urllib.error.HTTPError as e:
                state = 'bad' if 400 <= e.code < 500 else 'unknown'
            except Exception:
                state = 'unknown'
            if state == 'bad' and use_range:
                state = 'unknown'
                continue           # 可能只是 CDN 不认 Range，去掉 Range 复测一次
            break
        self._cache_put(self._probe_cache, url, state, limit=400)
        return state

    def _probe(self, url, timeout=3):
        return self._probe_state(url, timeout) == 'ok'

    def _proxy_for(self, url):
        """把"能连但龟速"的大文件直链接到本地并发代理上（影探的做法）。
        只对整文件直链生效；m3u8 分片由播放器自己并发，不必代理。"""
        try:
            low = (url or '').lower()
            if not low.startswith('http') or '.m3u8' in low or '.m3u' in low:
                return ''
            # 拿文件大小：Range 0-0 的 Content-Range 最稳
            size, ctype = 0, ''
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Range': 'bytes=0-0', 'Accept': '*/*'})
                with urllib.request.urlopen(req, timeout=6,
                                            context=self._ssl_ctx) as r:
                    m = re.search(r'/(\d+)\s*$',
                                  r.headers.get('Content-Range') or '')
                    size = int(m.group(1)) if m else 0
                    ct = (r.headers.get('Content-Type') or '').lower()
                    if 'video' in ct:
                        ctype = ct.split(';')[0].strip()
                    head = r.read(64)
            except Exception:
                return ''
            if size < 8 * 1024 * 1024:
                return ''           # 小文件没有代理价值
            if not ctype:
                if head[:4] == b'\x1aE\xdf\xa3':
                    ctype = 'video/x-matroska'
                elif b'ftyp' in head[:16]:
                    ctype = 'video/mp4'
                elif head[:3] == b'FLV':
                    ctype = 'video/x-flv'
                else:
                    ctype = 'video/mp4'
            return _Pump.instance().register(url, size, ctype)
        except Exception:
            return ''

    def _speed_ok(self, url, need=49152, budget=2.2):
        """首包测速（移植自影探）：budget 秒内拉不到 need 字节就是龟速线路，
        换一条，别让用户对着"能连但一直缓冲"的线路干等。
        m3u8/ts 清单本身很小，不测（拉不到 48KB 不代表慢）。"""
        if not url or not url.startswith('http'):
            return True
        low = url.lower()
        if '.m3u8' in low or '.m3u' in low or low.endswith('.ts'):
            return True
        t0 = time.time()
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Range': 'bytes=0-%d' % (need * 2 - 1),
                'Accept': '*/*'})
            resp = urllib.request.urlopen(req, timeout=budget,
                                          context=self._ssl_ctx)
            got = 0
            try:
                while got < need and time.time() - t0 < budget:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    got += len(chunk)
            finally:
                resp.close()
            return got >= need
        except Exception:
            # 网络原因不否定，交给播放器（影探同样口径）
            return True

    def _prewarm(self, line, pf, pu):
        """秒播预热：详情刚回来就在后台把默认线路首集换好，
        用户点播放时地址已在手里，起播少等一次换链往返。"""
        try:
            got, kind = self._usable(pf, pu, timeout=5, retries=0)
            if got and kind != 'html' and self._probe_state(got, 3) == 'ok':
                self._pre_cache[(line or '') + '|' + pu] = (
                    time.time(), got, kind)
                if len(self._pre_cache) > 60:
                    for k in list(self._pre_cache)[:30]:
                        self._pre_cache.pop(k, None)
        except Exception:
            pass

    def _cache_pre(self, key):
        try:
            hit = self._pre_cache.get(key)
            if hit and time.time() - hit[0] < 90:
                return hit[1], hit[2]
        except Exception:
            pass
        return '', ''

    def _note(self, name, ok):
        """记录线路健康度，用于后续排序：失败多的线路自动排到后面"""
        try:
            h = self._line_health.setdefault(name or '?', [0, 0, 0.0])
            if ok:
                h[0] += 1
            else:
                h[1] += 1
            h[2] = time.time()
            # 连试连败且从未成功过的线路：直接从线路列表里下架，
            # 免得用户每次点开都是转圈（真正能播的线路失败 1~2 次还会留着）
            if h[1] >= 3 and h[0] == 0 and (name or ''):
                self._dead_lines.add(name)
            # 落盘节流：2 秒内只写一次，下次打开按上次的成败排序
            with self._lock:
                now = time.time()
                if now - getattr(self, '_health_ts', 0) > 2:
                    self._health_ts = now
                    try:
                        self._disk['line_health'] = dict(
                            list(self._line_health.items())[:40])
                        self._disk['dead_lines'] = list(self._dead_lines)[:80]
                        _disk_save(self._disk)
                    except Exception:
                        pass
        except Exception:
            pass

    def _score(self, name):
        try:
            h = self._line_health.get(name)
            return (h[0] - h[1]) if h else 0
        except Exception:
            return 0

    def _usable(self, pf, pu, timeout=10, retries=1):
        """把线路 token 换成真实播放地址，返回 (url, kind)；kind: http/html/token"""
        if not pu:
            return '', 'token'
        if pu.startswith('http'):
            return pu, ('html' if _is_web(pu) else 'http')
        cache_key = (pf or '') + '|' + pu
        # 很多线路的地址带时效（几十秒就 expired），缓存只保留 25 秒
        hit = self._cache_get(self._play_cache, cache_key, 25)
        if hit:
            return hit, ('html' if _is_web(hit) else 'http')
        try:
            qs = 'vodPlayFrom=%s&playUrl=%s' % (
                urllib.parse.quote(pf or ''), urllib.parse.quote(pu, safe=''))
            top = self._proto('/api/proto/v5/videoUsableUrl', qs,
                              timeout=timeout, retries=retries)
            if not top or _first_int(top, 1, 0) != 200:
                return '', 'token'
            data = _all_bytes(top, 3)
            if not data:
                return '', 'token'
            flds = _pb(data[0])
            got = _txt(_first_bytes(flds, 1) or b'')
            if not got.startswith('http'):
                inner = _first_bytes(flds, 1) or b''
                mm = re.search(rb'https?://[\x21-\x7e]+', inner)
                got = mm.group(0).decode('utf-8', 'replace') if mm else ''
            if not got.startswith('http'):
                # 这类线路会吐回二次 token（PAN1-xxx / v0d5aag... / JD-xxx），
                # 服务端换不出 http，记下来后面换线时直接跳过
                try:
                    self._token_lines.add(pf or '')
                except Exception:
                    pass
                return '', 'token'
            self._cache_put(self._play_cache, cache_key, got, limit=200)
            return got, ('html' if _is_web(got) else 'http')
        except Exception:
            return '', 'token'

    def _lines_of(self, item):
        try:
            froms = (item.get('vod_play_from') or '').split('$$$')
            segs = (item.get('vod_play_url') or '').split('$$$')
            return list(zip(froms, segs))
        except Exception:
            return []

    # ---------------- 影探补充线路 ----------------
    def _yt_cms(self, path, params, timeout=5):
        """影探 CMS 请求；两个主域轮换，整体不可用时 10 分钟内不再尝试"""
        st = _YT_STATE
        if st['cms_ok'] is False and time.time() - st['cms_at'] < 600:
            return None
        for host in YT_CMS_HOSTS:
            url = '%s/api.php/app/%s?token=' % (host, path)
            if params:
                url += '&' + urllib.parse.urlencode(params)
            code, body = _yt_http(url, timeout)
            if code != 200 or body.lstrip()[:1] != '{':
                continue
            try:
                d = json.loads(body)
            except Exception:
                continue
            if str(d.get('code')) not in ('1', '200'):
                continue
            st['cms_ok'], st['cms_at'] = True, time.time()
            return d
        st['cms_ok'], st['cms_at'] = False, time.time()
        return None

    def _yt_probe(self):
        """后台探活：影探站能不能连上（首页导航），决定详情要不要带影探线路"""
        try:
            self._yt_cms('nav', None, timeout=5)
        except Exception:
            pass

    def _yt_lines(self, title, data=None):
        """影探同片线路 -> [(线路名, 'nx'|'web', [(集名, 地址), ...]), ...]
        nx = 网盘直链（换链后是云盘签名直链）；web = 网页解析线"""
        try:
            if not title:
                return []
            key = 'yt:' + title
            hit = self._cache_get(self._cache, key, 600)
            if hit is not None:
                return hit
            d = data
            if d is None:
                sd = self._yt_cms('search', {'text': title, 'pg': 1})
                d = None
                for it in ((sd or {}).get('list') or [])[:4]:
                    nm = str(it.get('vod_name') or '')
                    if nm and (title in nm or nm in title):
                        d = self._yt_cms('video_detail', {'id': it.get('vod_id')})
                        if d:
                            break
            info = (d or {}).get('data')
            if not isinstance(info, dict):
                self._cache_put(self._cache, key, [])
                return []
            players = info.get('vod_url_with_player')
            names = str(info.get('vod_play_from') or '').split('$$$')
            if not isinstance(players, list):
                players = [{'name': names[i] if i < len(names) else '', 'url': u}
                           for i, u in enumerate(str(info.get('vod_play_url') or '').split('$$$'))]
            out = []
            for i, src in enumerate(players):
                if not isinstance(src, dict):
                    continue
                name = str(src.get('name') or '').strip() or (
                    names[i] if i < len(names) else '') or '影探'
                nx, web = [], []
                for entry in str(src.get('url') or '').split('#'):
                    sep = entry.find('$')
                    if sep <= 0:
                        continue
                    t = re.sub(r'[#$|]', ' ', entry[:sep]).strip() or '正片'
                    u = entry[sep + 1:].strip()
                    low = u.lower()
                    if not u or '/d/ty/' in low:
                        continue
                    if re.search(r'/d/file/[0-9a-f]{32,34}/', low):
                        s2 = _yt_nx_src(u)
                        if s2:
                            nx.append((t, s2))
                    elif u.startswith('http'):
                        web.append((t, u))
                if nx:
                    out.append(('影探·网盘', 'nx', nx))
                if web:
                    out.append(('影探·' + name, 'web', web))
            self._cache_put(self._cache, key, out)
            return out
        except Exception:
            return []

    def _yt_enrich(self, item):
        """把影探线路并进橘汁详情的线路列表（放最后，不抢橘汁自己的线路）"""
        try:
            lines = self._yt_lines(item.get('vod_name') or '')
            if not lines:
                return item
            cur_f = (item.get('vod_play_from') or '').split('$$$')
            cur_u = (item.get('vod_play_url') or '').split('$$$')
            if cur_f == ['']:
                cur_f, cur_u = [], []
            have = set(cur_f)
            for name, kind, eps in lines:
                if name in have:
                    continue
                parts = []
                for i, (t, u) in enumerate(eps):
                    parts.append('%s$%s' % (t, _b64j({
                        'yt': kind, 'src': u, 'line': name, 'idx': i,
                        'vodId': item.get('vod_id') or ''})))
                if not parts:
                    continue
                cur_f.append(name)
                cur_u.append('#'.join(parts))
            # 4K 线路优先：按画质分组，组内保持原有顺序
            pair = list(zip(cur_f, cur_u))
            pair.sort(key=lambda p: _q_rank(p[0]))
            cur_f = [p[0] for p in pair]
            cur_u = [p[1] for p in pair]
            item['vod_play_from'] = '$$$'.join(cur_f)
            item['vod_play_url'] = '$$$'.join(cur_u)
            return item
        except Exception:
            return item

    def _yt_play(self, jm, budget=10):
        """影探线路取源：网盘线先换链，网页线走解析口；返回 (url, headers)"""
        kind = jm.get('yt')
        src = str(jm.get('src') or '')
        name = str(jm.get('line') or '')
        got, hdr = '', {}
        try:
            if kind == 'nx':
                got = _yt_nx(_yt_nx_src(src) or src, budget)
            else:
                got = _yt_parse(src, budget)
            if got:
                hdr = _yt_headers(got)
                if _is_web(got):
                    return got, hdr
                if self._probe_state(got, 3) in ('ok', 'unknown'):
                    self._note(name, True)
                    return got, hdr
                got = ''
        except Exception:
            got = ''
        self._note(name, False)
        return '', {}

    def playerContent(self, flag, id, vipFlags=None):
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        html_hdr = {'User-Agent': UA, 'Referer': self.host + '/'}
        try:
            if not id:
                return {'parse': 0, 'playUrl': '', 'url': '', 'header': header}

            # 1) 直接就是地址
            if id.startswith('http'):
                if _is_web(id):
                    return {'parse': 1, 'jx': 1, 'url': id, 'header': html_hdr}
                if self._probe(id, 4):
                    return {'parse': 0, 'playUrl': '', 'url': id, 'header': header}
                return {'parse': 0, 'playUrl': '', 'url': id, 'header': header}

            try:
                jm = json.loads(base64.b64decode(id))
            except Exception:
                jm = None
            if not isinstance(jm, dict):
                return {'parse': 0, 'playUrl': '', 'url': '', 'header': header}

            pf = str(jm.get('vodPlayFrom') or '')
            pu = str(jm.get('playUrl') or '')
            pid = str(jm.get('vodId') or '')
            line = str(jm.get('line') or '')
            if jm.get('xf'):
                # 并入源线路：解析/探测不过就接着走同集其它线路
                got, hdr = self._xf_play(jm, 6)
                if got:
                    if _is_web(got):
                        return {'parse': 1, 'jx': 1, 'url': got, 'header': hdr}
                    return {'parse': 0, 'playUrl': '', 'url': got,
                            'header': hdr or header}
                pf, pu, line, pid = '', '', str(jm.get('line') or ''), str(jm.get('vodId') or '')
            if jm.get('gl'):
                # 咕噜线路：解析/探测不过就接着走同集其它线路
                got, hdr = self._gl_play(jm, 9)
                if got:
                    if _is_web(got):
                        return {'parse': 1, 'jx': 1, 'url': got, 'header': hdr}
                    px = self._proxy_for(got)
                    if px and not self._speed_ok(px):
                        px = ''
                    return {'parse': 0, 'playUrl': '', 'url': px or got,
                            'header': hdr or header}
                pf, pu, line, pid = '', '', str(jm.get('line') or ''), str(jm.get('vodId') or '')
            if jm.get('yt'):
                # 影探补充线路：换链/解析失败就接着走同集换线
                got, hdr = self._yt_play(jm, 8)
                if got:
                    if _is_web(got):
                        return {'parse': 1, 'jx': 1, 'url': got, 'header': hdr}
                    px = self._proxy_for(got)
                    if px and not self._speed_ok(px):
                        px = ''
                    return {'parse': 0, 'playUrl': '', 'url': px or got,
                            'header': hdr or header}
                pf, pu = '', 
            try:
                idx = int(jm.get('idx') or 0)
            except Exception:
                idx = 0

            # 本线路与同集其它线路一起并发探路：谁先探通就用谁，
            # 坏的线路（403 / expired / 只吐 token）2~4 秒内自动绕过去。
            url, kind = self._resolve_play(pid, line, pf, pu, idx)
            if url:
                if kind == 'html' or _is_web(url):
                    return {'parse': 1, 'jx': 1, 'url': url,
                            'header': self._last_hdr or html_hdr}
                return {'parse': 0, 'playUrl': '', 'url': url,
                        'header': self._last_hdr or header}
        except Exception:
            pass
        # 什么都没有就回空地址，绝不把 token / base64 丢给播放器
        return {'parse': 0, 'playUrl': '', 'url': '', 'header': header}

    def _detail_item(self, pid):
        """优先用详情缓存，没有再拉一次（10 分钟缓存，换线时不必重复请求）"""
        try:
            if not pid:
                return None
            if pid.startswith('gl:'):
                return (self._gl_detail(pid).get('list') or [None])[0]
            if pid.startswith('xf:'):
                return (self._xf_detail(pid).get('list') or [None])[0]
            item = self._cache_get(self._detail_cache, pid, 600)
            if item:
                return item
            top = self._proto('/api/proto/v5/drama/getDetail',
                              'id=' + urllib.parse.quote(pid))
            data = _all_bytes(top or [], 3)
            if not data:
                return None
            item = self._parse_detail(pid, data[0])
            if item:
                self._cache_put(self._detail_cache, pid, item, limit=200)
            return item
        except Exception:
            return None

    # ---------------- 咕噜咕噜源 ----------------
    def _gl_alive(self):
        """后台握手：结果落盘，决定下次导航栏是否挂咕噜分类"""
        self._gl()

    def _gl(self):
        if not self._gl_on:
            return None
        c = _gl_get(None)
        try:
            ok = c is not None
            if self._disk.get('gl_ok') is not ok:
                self._disk['gl_ok'] = ok
                _disk_save(self._disk)
        except Exception:
            pass
        return c

    def _gl_filters(self):
        out = {}
        for cat in GL_CATS:
            conf = CHANNEL_CONF.get(cat['type_id'])
            if conf and len(conf[1]) > 1:
                out['gl:' + cat['type_id']] = [
                    {'key': 'by', 'name': '榜单',
                     'value': [{'n': n, 'v': v} for v, n in conf[1]]}]
        return out

    def _gl_item(self, d, mark=''):
        return {'vod_id': 'gl:' + str(d.get('id') or ''),
                'vod_name': d.get('name') or '',
                'vod_pic': d.get('pic') or '',
                'vod_remarks': (mark + ' ' if mark else '') + (
                    d.get('remark') or d.get('remark_alt') or '')}

    def _gl_search(self, key, pg):
        out = []
        c = self._gl()
        if not c or pg > 3:
            return out
        hit = self._cache_get(self._cache, 'gl_search:' + key + '|' + str(pg), 600)
        if hit is not None:
            return hit
        body = pb_str(1, key) + pb_var(2, pg) + pb_bytes(5, pb_var(1, 1))
        r = c.api(3, 61, body)
        p = (r or {}).get('payload') or b''
        if len(p) < 200:
            # 服务端偶发空包：短等一次就收，不再干睡 5.5 秒拖死整个搜索
            time.sleep(1.0)
            r = c.api(3, 61, body)
            p = (r or {}).get('payload') or b''
        if len(p) >= 200:
            out = [self._gl_item(d) for d in _vod_list_from_payload(p) if d.get('name')]
        self._cache_put(self._cache, 'gl_search:' + key + '|' + str(pg), out, limit=60)
        return out

    def _gl_category(self, tid, pg, extend):
        pg = int(pg or 1)
        if tid == 'live':
            c = self._gl()
            if not c:
                return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 20, 'total': 0}
            r = c.api(3, 76, b'')
            lst = [{'vod_id': 'gl:live://' + d['name'], 'vod_name': d['name'],
                    'vod_pic': d.get('pic') or '',
                    'vod_remarks': '%d个频道' % len(d['channels'])}
                   for d in _parse_live_from_payload((r or {}).get('payload') or b'')]
            return {'list': lst, 'page': 1, 'pagecount': 1,
                    'limit': len(lst), 'total': len(lst)}
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend:
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        conf = CHANNEL_CONF.get(tid)
        if conf:
            feed = str(ext.get('by') or ext.get('sort') or '')
            feed_id = int(feed) if any(v == feed for v, _ in conf[1]) else int(conf[0])
        else:
            feed_id = int(_LEGACY_MAP.get(tid) and CHANNEL_CONF[_LEGACY_MAP[tid]][0] or tid)
        key = 'gl_cat:%s:%s' % (feed_id, pg)
        hit = self._cache_get(self._cache, key, 120)
        if hit is not None:
            return hit
        c = self._gl()
        body = _m66_body(feed_id, pg)
        items, pcount, total = [], 0, 0
        for round_ in range(2):
            if not c:
                # 第一轮没拿到客户端：可能预热线程刚失败进入短冷却，丢掉会话再来一次
                if round_ == 0:
                    _gl_reset()
                    time.sleep(0.6)
                    c = self._gl()
                    continue
                return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 5, 'total': 0}
            for attempt in range(2):
                try:
                    r = c.api(3, 66, body)
                except Exception:
                    r = None
                p = (r or {}).get('payload') or b''
                if p and len(p) > 100:
                    items = [self._gl_item(d) for d in _vod_list_from_payload(p)]
                    for f, w, v in pb_decode(p):
                        if f == 65 and w == 2:
                            m = {sf: sv for sf, sw, sv in pb_decode(v) if sw == 0}
                            pcount, total = int(m.get(3) or 0), int(m.get(4) or 0)
                    break
                if attempt == 0:
                    time.sleep(0.8)
            if items:
                break
            if round_ == 0:
                # 空表：换新会话再试一次（服务器踢掉旧 session 时 payload 会变空）
                _gl_reset()
                time.sleep(0.6)
                c = self._gl()
        pagecount = pcount if pcount > 0 else (pg + 1 if len(items) >= 2 else pg)
        out = {'list': items, 'page': pg, 'pagecount': pagecount,
               'limit': max(len(items), 1), 'total': total or len(items)}
        if items:
            self._cache_put(self._cache, key, out, limit=80)
        return out

    def _ext_home(self, items):
        """首页推荐 = 主源 + 咕噜榜单 + 片帝热播榜（后两者只读缓存，后台补）"""
        return self._xf_home_merge(self._gl_home_merge(items))

    def _gl_home_merge(self, items):
        """首页推荐并入咕噜榜单（今日热门 + 豆瓣Top250），只读缓存，没缓存就后台取"""
        if not self._gl_on or not items:
            return items
        hit = self._cache_get(self._cache, 'gl_home', 900)
        if hit is None:
            if not self._cache_get(self._cache, 'gl_home_busy', 30):
                self._cache_put(self._cache, 'gl_home_busy', 1)
                threading.Thread(target=self._gl_home_fetch, daemon=True).start()
            return items
        return items + hit

    def _gl_home_fetch(self):
        c = self._gl()
        if not c:
            return
        box = {}

        def get(feed, mark, n):
            try:
                r = c.api(3, 66, _m66_body(feed, 1))
                box[feed] = [self._gl_item(d, mark) for d in
                             _vod_list_from_payload((r or {}).get('payload') or b'')[:n]]
            except Exception:
                box[feed] = []
        th = [threading.Thread(target=get, args=a, daemon=True)
              for a in ((48, '咕噜·今日热门', 18), (65, '咕噜·豆瓣Top250', 12))]
        for t in th:
            t.start()
        for t in th:
            t.join(8)
        out = box.get(48, []) + box.get(65, [])
        if out:
            self._cache_put(self._cache, 'gl_home', out)

    def _gl_enc(self, pid, line, flag, src, idx):
        jm = {'gl': 1, 'vodId': pid, 'line': line, 'flag': flag, 'src': src, 'idx': idx}
        return base64.b64encode(json.dumps(jm, ensure_ascii=False).encode()).decode()

    def _gl_detail(self, pid):
        hit = self._cache_get(self._detail_cache, pid, 300)
        if hit:
            return {'list': [hit]}
        if pid.startswith('gl:live://'):
            return self._gl_live_detail(pid)
        try:
            vid = int(pid[3:])
        except Exception:
            return {'list': []}
        c = self._gl()
        if not c:
            return {'list': []}
        r = c.api(3, 62, pb_var(1, vid) + pb_str(4, 'APP_PLATFORM_ANDROID_TV') + pb_var(5, 0))
        if not r or not r.get('payload'):
            return {'list': []}
        vod = {'vod_id': pid, 'vod_name': '', 'vod_pic': '', 'vod_actor': '',
               'vod_director': '', 'vod_area': '', 'vod_year': '', 'vod_content': '',
               'vod_remarks': '', 'type_name': ''}
        genres, actors, directors, sources = [], [], [], []
        for f, w, v in pb_decode(r['payload']):
            if w == 0:
                continue
            if f == 5:
                vod['vod_name'] = _safe_str(v)
            elif f == 13:
                vod['vod_pic'] = _safe_str(v)
            elif f == 17:
                actors.append(_safe_str(v))
            elif f == 18:
                directors.append(_safe_str(v))
            elif f == 12:
                genres.append(_safe_str(v))
            elif f == 21:
                vod['vod_content'] = _safe_str(v)
            elif f == 22:
                vod['vod_remarks'] = _safe_str(v)
            elif f == 28:
                vod['vod_area'] = _safe_str(v)
            elif f == 30:
                vod['vod_year'] = _safe_str(v)
            elif f == 75 and w == 2:
                src_name, eps = '', []
                for sf, sw, sv in pb_decode(v):
                    if sf == 1 and sw == 2:
                        src_name = _safe_str(sv)
                    elif sf == 2 and sw == 2 and len(sv) > 10:
                        ep = pb_decode(sv)
                        ep_idx = next((x for ef, ew, x in ep if ef == 1 and ew == 0), None)
                        ep_url = next((x for ef, ew, x in ep if ef == 3 and ew == 2), b'')
                        ep_name = next((x for ef, ew, x in ep if ef == 4 and ew == 2), None)
                        if ep_url:
                            nm = _safe_str(ep_name) if ep_name else (
                                '第%s集' % ep_idx if ep_idx is not None else '')
                            eps.append((nm.replace('#', '＃').replace('$', '＄'), _safe_str(ep_url)))
                if eps:
                    sources.append((src_name, eps))
        vod['vod_actor'] = '、'.join(actors[:12])
        vod['vod_director'] = '、'.join(directors)
        vod['type_name'] = '/'.join([g for g in genres if g][:4])
        flags, seen = [], set()
        for src_name, eps in sources:
            fname = LINE_NAMES.get(src_name, src_name)
            # 下架：解析接口已死的线路、历史上从未播通过的线路
            if src_name in GL_DEAD_SRC or ('咕噜·' + fname) in self._dead_lines:
                continue
            keep = [(nm, u) for nm, u in eps if u.startswith('http') or _cipher_prefix(u)]
            if not keep:
                continue
            if fname in seen:
                fname += '2'
            seen.add(fname)
            # 直链与密文统一编码成 JSON：直链探测不通时才能接着走同集其它线路
            pairs = ['%s$%s' % (nm, self._gl_enc(pid, '咕噜·' + fname, src_name, u, i))
                     for i, (nm, u) in enumerate(keep)]
            flags.append(('咕噜·' + fname, '#'.join(pairs)))
        if flags:
            flags.sort(key=lambda p: _q_rank(p[0]))
            vod['vod_play_from'] = '$$$'.join(f for f, _ in flags)
            vod['vod_play_url'] = '$$$'.join(u for _, u in flags)
        self._cache_put(self._detail_cache, pid, vod, limit=200)
        return {'list': [vod]}

    def _gl_live_detail(self, pid):
        c = self._gl()
        if not c:
            return {'list': []}
        r = c.api(3, 76, b'')
        for d in _parse_live_from_payload((r or {}).get('payload') or b''):
            if 'gl:live://' + d['name'] == pid:
                pairs = ['%s$%s' % (nm.replace('#', '＃').replace('$', '＄'), self._gl_enc(
                    pid, '咕噜直播', 'live', url, i))
                    for i, (nm, url) in enumerate(d['channels'])]
                return {'list': [{'vod_id': pid, 'vod_name': d['name'],
                                  'vod_pic': d.get('pic') or '',
                                  'vod_content': d['name'] + ' 直播频道',
                                  'vod_play_from': '咕噜·直播',
                                  'vod_play_url': '#'.join(pairs)}]}
        return {'list': []}

    def _gl_parse_url(self, api_name, cid):
        """调咕噜的解析接口把密文换成直链"""
        c = self._gl()
        tmpl = ((c.parse_apis.get(api_name) if c else None)
                or API_FALLBACK.get(api_name))
        if not tmpl:
            return ''
        req = urllib.request.Request(tmpl + urllib.parse.quote(cid, safe=''))
        req.add_header('User-Agent', GL_UA)
        with urllib.request.urlopen(req, timeout=10, context=self._ssl_ctx) as rr:
            txt = rr.read(4096).decode('utf-8', errors='replace')
        got = ''
        try:
            got = (json.loads(txt).get('url') or '').strip()
        except Exception:
            mm = re.search(r'"url"\s*:\s*"([^"]+)"', txt)
            got = mm.group(1) if mm else ''
        return got.replace('\\/', '/')

    def _gl_play(self, jm, budget=9):
        """咕噜播放：直链直接给；密文走解析接口；出来的地址再探测一次，
        坏地址不交给播放器（咖啡4K 对任何密文都会回一个兜底地址，必须探测）"""
        src = str(jm.get('src') or '')
        line = str(jm.get('line') or '')
        flag = str(jm.get('flag') or '')
        hdr = {'User-Agent': GL_UA}
        if not src:
            return '', {}
        if src.startswith('http'):
            if _is_web(src) or str(jm.get('vodId') or '').startswith('gl:live'):
                return src, hdr
            st = self._probe_state(src, 4)
            if st == 'bad':
                self._note(line, False)
                return '', {}
            self._note(line, True)
            return src, hdr
        cid = src
        if cid.startswith(('CO4K_', 'rose_')) and '+' in cid and '%2B' not in cid:
            cid = cid.replace(' ', '+')
            cid = urllib.parse.quote(cid, safe=':,_-')
        ck = 'gl_play:' + cid
        hit = self._cache_get(self._cache, ck, 60)
        if hit:
            return hit, hdr
        names = []
        n = (FLAG_API.get(flag) or FLAG_API.get(line.replace('咕噜·', ''))
             or CIPHER_API.get(_cipher_prefix(cid)))
        if n:
            names.append(n)
        if flag == 'xfyun':
            names = ['咕噜4K总接口']
        if _cipher_prefix(cid):
            names += [x for x in GL_PARSE_OK if x not in names]
        got = ''
        for n in names:
            try:
                u = self._gl_parse_url(n, cid)
            except Exception:
                u = ''
            if not u.startswith('http') or _is_web(u):
                continue
            st = self._probe_state(u, 4)
            if st == 'ok' or st == 'unknown':
                got = u
                break
        self._note(line, bool(got))
        if got:
            self._cache_put(self._cache, ck, got, limit=300)
        return got, hdr

    # ---------------- 并入的第三方源（片帝 / FoFo / 稀饭 / 四源4K） ----------------
    def _xf_state(self, tag):
        """True/False/None(未知)：上次是否可用，决定分类挂不挂"""
        try:
            return (self._disk.get('xf_ok') or {}).get(tag)
        except Exception:
            return None

    def _xf_mark(self, tag, ok):
        try:
            if self._xf_state(tag) is not ok:
                d = dict(self._disk.get('xf_ok') or {})
                d[tag] = ok
                self._disk['xf_ok'] = d
                _disk_save(self._disk)
        except Exception:
            pass

    def _xf_objs(self):
        if not self._xf_on:
            return {}
        try:
            with self._xf_lock:
                if self._xf is None:
                    ns = _xf_lib()
                    objs = {}
                    for tag, cls, _n in XF_TAGS:
                        try:
                            ob = ns[cls]()
                            try:
                                ob.init('')
                            except Exception:
                                pass
                            objs[tag] = ob
                        except Exception:
                            pass
                    self._xf = objs
            return self._xf
        except Exception:
            return {}

    def _xf_boot(self):
        """后台：加载并入的源并取各自的分类/筛选表（纯本地，不联网）"""
        objs = self._xf_objs()
        for tag in ('pd', 'ff', 'xf'):
            ob = objs.get(tag)
            if not ob:
                continue
            try:
                h = ob.homeContent(True) or {}
                cls = [(c.get('type_id'), c.get('type_name')) for c in h.get('class', [])
                       if c.get('type_id') is not None]
                fl = {}
                for k, v in (h.get('filters') or {}).items():
                    try:
                        fl[str(k)] = json.loads(json.dumps(v, ensure_ascii=False))
                    except Exception:
                        pass
                if cls:
                    self._xf_cls[tag] = {'class': cls, 'filters': fl}
            except Exception:
                continue
        try:
            self._disk['xf_cls'] = self._xf_cls
            _disk_save(self._disk)
        except Exception:
            pass

    def _xf_call(self, tag, fn, *a, **kw):
        """带超时调用并入的源；超时/异常记一次失败，成功则恢复"""
        budget = kw.pop('budget', 8)
        box = {}

        def run():
            try:
                box['r'] = fn(*a)
            except Exception as e:
                box['e'] = e
        ob = self._xf_objs().get(tag)
        if not ob:
            return None
        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(budget)
        if 'r' in box:
            self._xf_mark(tag, True)
            return box['r']
        self._xf_mark(tag, False)
        return None

    def _xf_clean(self, o, depth=0):
        """各源返回的必须是 JSON 干净数据（时间戳/字节串等转成字符串）"""
        if depth > 6:
            return ''
        if o is None or isinstance(o, (bool, int, float, str)):
            return o
        if isinstance(o, bytes):
            return o.decode('utf-8', 'replace')
        if isinstance(o, dict):
            return {str(k): self._xf_clean(v, depth + 1) for k, v in list(o.items())[:60]}
        if isinstance(o, (list, tuple)):
            return [self._xf_clean(v, depth + 1) for v in o[:2000]]
        return str(o)

    def _xf_item(self, tag, it):
        it = self._xf_clean(it) or {}
        try:
            if it.get('vod_name'):
                self._cache_put(self._cache, 'xf_name:xf:%s:%s' % (tag, it.get('vod_id')),
                                {'vod_id': 'xf:%s:%s' % (tag, it.get('vod_id')),
                                 'vod_name': it.get('vod_name'),
                                 'vod_pic': it.get('vod_pic') or '',
                                 'vod_remarks': it.get('vod_remarks') or ''}, limit=800)
        except Exception:
            pass
        return {'vod_id': 'xf:%s:%s' % (tag, it.get('vod_id') or ''),
                'vod_name': it.get('vod_name') or '',
                'vod_pic': it.get('vod_pic') or '',
                'vod_remarks': it.get('vod_remarks') or ''}

    def _xf_category(self, tag, tid, pg, extend):
        ext = {}
        if isinstance(extend, dict):
            ext = dict(extend)
        elif isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        key = 'xf_cat:%s:%s:%s:%s' % (tag, tid, pg, json.dumps(ext, sort_keys=True, ensure_ascii=False))
        hit = self._cache_get(self._cache, key, 180)
        if hit is not None:
            return hit
        ob = self._xf_objs().get(tag)
        r = self._xf_call(tag, ob.categoryContent, tid, pg, False, ext, budget=9) if ob else None
        if not isinstance(r, dict):
            return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 20, 'total': 0}
        r = self._xf_clean(r)
        lst = [self._xf_item(tag, x) for x in (r.get('list') or [])]
        pc = r.get('pagecount') or (pg + 1 if lst else pg)
        try:
            pc = int(pc)
        except Exception:
            pc = pg + 1 if lst else pg
        out = {'list': lst, 'page': pg, 'pagecount': max(pc, pg),
               'limit': r.get('limit') or max(len(lst), 1),
               'total': r.get('total') or len(lst)}
        if lst:
            self._cache_put(self._cache, key, out, limit=500)
        return out

    def _xf_search(self, key):
        out = []
        hit = self._cache_get(self._cache, 'xf_search:' + key, 300)
        if hit is not None:
            return hit
        objs = self._xf_objs()
        box = {}

        def run(tag, ob):
            try:
                r = ob.searchContent(key, False)
                lst = (r or {}).get('list') or [] if isinstance(r, dict) else []
                box[tag] = [self._xf_item(tag, x) for x in lst[:8]
                            if isinstance(x, dict) and x.get('vod_id') is not None]
            except Exception:
                box[tag] = []
        ths = [threading.Thread(target=run, args=(t, o), daemon=True)
               for t, o in objs.items() if self._xf_state(t) is not False]
        for t in ths:
            t.start()
        # 子源逐个 join(5.5) 单线程就要 5.5 秒；这里改成总预算 1.5 秒，到点就收
        deadline = time.time() + 1.5
        for t in ths:
            left = deadline - time.time()
            if left <= 0:
                break
            t.join(left)
        for tag in ('pd', 'ff', 'xf', 'sk'):
            out += box.get(tag, [])
        seen, ded = set(), []
        for x in out:
            k = x['vod_name']
            if k in seen:
                continue
            seen.add(k)
            ded.append(x)
        # 有子源超时没回来就别落 5 分钟缓存，下次搜索重新补齐
        if not any(t.is_alive() for t in ths):
            self._cache_put(self._cache, 'xf_search:' + key, ded, limit=60)
        return ded

    def _xf_enc(self, pid, tag, line, flag, pid2, idx):
        jm = {'xf': 1, 'tag': tag, 'flag': flag, 'id': pid2, 'idx': idx,
              'line': line, 'vodId': pid}
        return base64.b64encode(json.dumps(jm, ensure_ascii=False).encode()).decode()

    def _xf_detail(self, pid):
        hit = self._cache_get(self._detail_cache, pid, 300)
        if hit:
            return {'list': [hit]}
        try:
            tag, _, orig = pid[3:].partition(':')
        except Exception:
            return {'list': []}
        if tag not in XF_LABEL or not orig:
            return {'list': []}
        ob = self._xf_objs().get(tag)
        r = self._xf_call(tag, ob.detailContent, [orig], budget=12) if ob else None
        if not (isinstance(r, dict) and r.get('list')) and ob:
            r = self._xf_call(tag, ob.detailContent, [orig], budget=8)
        try:
            v = (r or {}).get('list') or []
            v = self._xf_clean(v[0]) if v else None
        except Exception:
            v = None
        if not v or not v.get('vod_name'):
            fb = self._cache_get(self._cache, 'xf_name:' + pid, 1800)
            if fb:
                return {'list': [dict(fb, vod_play_from='', vod_play_url='')]}
            return {'list': []}
        vod = {'vod_id': pid}
        for k in ('vod_name', 'vod_pic', 'vod_remarks', 'vod_year', 'vod_area',
                  'vod_director', 'vod_actor', 'vod_content', 'type_name'):
            if v.get(k):
                vod[k] = v[k]
        frs = (v.get('vod_play_from') or '').split('$$$')
        segs = (v.get('vod_play_url') or '').split('$$$')
        pre = XF_LABEL[tag] + '·'
        out_f, out_u = [], []
        for f, seg in zip(frs, segs):
            name = str(f) if str(f or '').startswith(XF_LABEL[tag]) else pre + str(f or '播放')
            # 下架：需要登录才出地址的线路、历史上从未播通过的线路
            if ('需登录' in name or '网页解析' in name or '官网' in name
                    or name in self._dead_lines):
                continue
            pairs = []
            for i, ep in enumerate(seg.split('#')):
                if '$' not in ep:
                    continue
                nm, u = ep.split('$', 1)
                if not u:
                    continue
                pairs.append('%s$%s' % (nm.replace('#', '＃').replace('$', '＄'),
                                        self._xf_enc(pid, tag, name, f, u, i)))
            if pairs:
                out_f.append(name)
                out_u.append('#'.join(pairs))
        if out_f:
            pair = sorted(zip(out_f, out_u), key=lambda p: _q_rank(p[0]))
            vod['vod_play_from'] = '$$$'.join(p[0] for p in pair)
            vod['vod_play_url'] = '$$$'.join(p[1] for p in pair)
        self._cache_put(self._detail_cache, pid, vod, limit=200)
        self._xf_prewarm(vod)
        return {'list': [vod]}

    def _xf_prewarm(self, vod):
        """详情一回来就后台把默认线路第一集解析好，点播放时直接出地址"""
        try:
            frs = (vod.get('vod_play_from') or '').split('$$$')
            segs = (vod.get('vod_play_url') or '').split('$$$')
            if not frs or not segs or not frs[0]:
                return
            first = segs[0].split('#')[0]
            if '$' not in first:
                return
            payload = first.split('$', 1)[1]
            jm = json.loads(base64.b64decode(payload))
            line = frs[0]

            def run():
                got, _h = self._xf_play(jm, 9, prewarm=True)
                if got:
                    self._pre_cache[line + '|' + payload] = (time.time(), got, 'http')
                    if len(self._pre_cache) > 60:
                        for k in list(self._pre_cache)[:30]:
                            self._pre_cache.pop(k, None)
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            pass

    def _xf_play(self, jm, budget=8, prewarm=False):
        """并入源播放：交给原源解析 → 得到地址后探测一次，坏地址不交给播放器"""
        tag = str(jm.get('tag') or '')
        line = str(jm.get('line') or '')
        ob = self._xf_objs().get(tag)
        if not ob or not jm.get('id'):
            return '', {}
        ck = 'xf_play:' + tag + '|' + str(jm.get('id'))
        hit = self._cache_get(self._cache, ck, 120)
        if hit:
            return hit[0], hit[1]
        r = self._xf_call(tag, ob.playerContent, jm.get('flag'), jm.get('id'), [],
                          budget=budget)
        if not isinstance(r, dict):
            self._note(line, False)
            return '', {}
        r = self._xf_clean(r)
        url = str(r.get('url') or '')
        hdr = r.get('header') if isinstance(r.get('header'), dict) else {}
        if str(r.get('parse')) == '1':
            # 网页嗅探：只交真正的视频网页；把站点页面当播放地址的按失败处理
            if url and _is_web(url):
                return url, hdr
            self._note(line, False)
            return '', {}
        if url and _is_web(url):
            return url, hdr
        if not url.startswith('http'):
            self._note(line, False)
            return '', {}
        if '127.0.0.1' in url or 'localhost' in url:
            self._note(line, True)
            return url, hdr            # 原源自带的本地代理，无法探测，直接给
        st = self._probe_state(url, 4)
        if st == 'bad':
            self._note(line, False)
            return '', {}
        self._note(line, True)
        if not prewarm:
            self._cache_put(self._cache, ck, (url, hdr), limit=400)
        return url, hdr

    def _xf_home_merge(self, items):
        """首页推荐追加片帝热播榜（只读缓存，没有就后台取一次）"""
        if not self._xf_on or not items or self._xf_state('pd') is False:
            return items
        hit = self._cache_get(self._cache, 'xf_home', 900)
        if hit is None:
            if not self._cache_get(self._cache, 'xf_home_busy', 30):
                self._cache_put(self._cache, 'xf_home_busy', 1)
                threading.Thread(target=self._xf_home_fetch, daemon=True).start()
            return items
        return items + hit

    def _xf_home_fetch(self):
        try:
            out = self._xf_category('pd', 'all', 1, {})
            if out.get('list'):
                self._cache_put(self._cache, 'xf_home', out['list'][:12])
        except Exception:
            pass

    def _cand_key(self, c):
        """候选优先级：直链 > 能换出 http 的 token > 疑似换不出地址的 > 网页"""
        nm, pf2, pu2 = c
        if (pf2 or '').startswith('xf:'):
            t = 1 if self._score(nm) >= 0 else 2
        elif (pf2 or '').startswith('gl:'):
            t = (3 if _is_web(pu2) else 0) if pu2.startswith('http') else 1
        elif (pf2 or '').startswith('yt:'):
            t = 1 if pf2 == 'yt:nx' else 2
        elif pu2.startswith('http'):
            t = 3 if _is_web(pu2) else 0
        elif _TOKEN_RE.match(pu2 or ''):
            t = 2
        else:
            t = 1
        if (pf2 or '') in self._token_lines and t < 3:
            t = 2
        if self._score(nm) < 0 and t < 2:
            t = 2   # 上次就失败过的线路先让位
        # 同为可用候选时，4K/超高清线路先试
        return (t, -self._score(nm), _q_rank(nm), len(pu2 or ''))

    def _line_cands(self, item, line, idx):
        """从详情里取同集可换的其它线路：[(线路名, vodPlayFrom, playUrl)]"""
        cands = []
        try:
            pairs = self._lines_of(item)
            label, want = '', 0
            for lname, seg in pairs:
                if lname != line:
                    continue
                eps = seg.split('#')
                want = len(eps)
                if eps and 0 <= idx < len(eps) and '$' in eps[idx]:
                    label = eps[idx].split('$', 1)[0]
                break
            for lname, seg in pairs:
                if lname == line:
                    continue
                eps = seg.split('#')
                if not eps:
                    continue
                pick = ''
                if label:
                    pick = next((e for e in eps
                                 if '$' in e and e.split('$', 1)[0] == label), '')
                if not pick and want and len(eps) == want:
                    pick = eps[min(idx, len(eps) - 1)]
                if not pick and label:
                    # 各源集名写法不同（“1” / “第01集”），按集号对齐
                    no = _ep_no(label)
                    if no is not None:
                        pick = next((e for e in eps if '$' in e
                                     and _ep_no(e.split('$', 1)[0]) == no), '')
                if not pick or '$' not in pick:
                    continue
                payload = pick.split('$', 1)[1]
                if payload.startswith('http'):
                    cands.append((lname, '', payload))
                else:
                    try:
                        jm = json.loads(base64.b64decode(payload))
                        if jm.get('xf'):
                            cands.append((lname, 'xf:' + str(jm.get('tag') or '') + ':'
                                          + str(jm.get('flag') or ''), str(jm.get('id') or '')))
                        elif jm.get('gl'):
                            cands.append((lname, 'gl:' + str(jm.get('flag') or ''),
                                          str(jm.get('src') or '')))
                        elif jm.get('yt'):
                            cands.append((lname, 'yt:' + str(jm.get('yt')),
                                          str(jm.get('src') or '')))
                        else:
                            cands.append((lname, str(jm.get('vodPlayFrom') or ''),
                                          str(jm.get('playUrl') or '')))
                    except Exception:
                        continue
        except Exception:
            pass
        return cands

    def _yt_cands(self, item, line, idx):
        """橘汁线路都不行时的补充：按片名到影探找同片线路
        （只用已查过的缓存，站点不可达或没查过就直接跳过，不拖慢播放）"""
        out = []
        try:
            if not self._yt_on or _YT_STATE['cms_ok'] is not True:
                return out
            title = item.get('vod_name') or ''
            hit = self._cache_get(self._cache, 'yt:' + title, 600)
            if hit is None:
                threading.Thread(target=lambda: self._yt_lines(title),
                                 daemon=True).start()
                return out
            label = ''
            for lname, seg in self._lines_of(item):
                if lname == line:
                    eps = seg.split('#')
                    if eps and 0 <= idx < len(eps) and '$' in eps[idx]:
                        label = eps[idx].split('$', 1)[0]
                    break
            for name, kind, eps in hit:
                pick = ''
                if label:
                    pick = next((e for e in eps if e[0] == label), '')
                if not pick and eps:
                    pick = eps[min(idx, len(eps) - 1)]
                if pick:
                    out.append((name, 'yt:' + kind, pick[1]))
        except Exception:
            pass
        return out

    def _resolve_play(self, pid, line, pf, pu, idx, width=5):
        """并发解析 + 真机探测：返回 (url, kind)，kind 为 http/html/空"""
        # 先确保登录态就绪，避免几条线程同时去重登
        try:
            self._ensure()
        except Exception:
            pass
        res = {'url': '', 'kind': 'http', 'html': '', 'fb': '', 'hdr': {},
               'html_hdr': {}, 'ev': threading.Event(),
               'done': threading.Event()}
        self._last_hdr = {}
        try:
            # 直播流：地址本身能换出来，但服务端做了跳转限制（301），
            # 探测一定不过，不能拿探测结果把直播判死，直接交出去
            if pu and (pu.startswith('zb-') or (pf or '') == '直播'):
                got, _k = self._usable(pf, pu, timeout=6, retries=0)
                return got, ('html' if _is_web(got) else 'http')

            cands = []
            if pu:
                cands.append((line or pf, pf, pu))
            item = self._detail_item(pid) if pid else None
            if item:
                cands.extend(self._line_cands(item, line, idx))
                cands.extend(self._yt_cands(item, line, idx))

            seen, pool = set(), []
            for nm, pf2, pu2 in cands:
                if not pu2:
                    continue
                k = (pf2 or '', pu2)
                if k in seen:
                    continue
                seen.add(k)
                pool.append((nm, pf2, pu2))
            if not pool:
                return '', 'http'

            # 原线路固定排第一，但它上次就播不出来的话，不占并发名额
            head, rest = [], pool
            if self._score(pool[0][0]) >= 0:
                head, rest = pool[:1], pool[1:]
            # 吐不出 http 的线路沉底；其余按历史成功率，同分短地址优先
            rest.sort(key=self._cand_key)
            pool = head + rest
            # 并入源（咕噜/影探/片帝等）的线路必须走下面的线程分支解析，不能走橘汁换链的快捷分支
            ext_only = str(pool[0][1] or '').startswith(('xf:', 'gl:', 'yt:'))
            if len(pool) == 1 and not ext_only:
                got, kind = self._cache_pre((line or '') + '|' + (pu or ''))
                if not got:
                    got, kind = self._usable(pf, pu, timeout=6, retries=0)
                if got and kind != 'html':
                    st = self._probe_state(got, 3)
                    if st == 'ok' and self._speed_ok(got):
                        self._note(line or pf, True)
                    else:
                        self._note(line or pf, False)
                    return got, kind   # 探测不过也交出去兜底
                if got:
                    return got, kind
                self._note(line or pf, False)
                return '', 'http'

            guard = threading.Lock()
            left = [min(width, len(pool))]

            def work(nm, pf2, pu2):
                try:
                    if res['ev'].is_set():
                        return
                    got, kind = self._cache_pre((nm or '') + '|' + (pu2 or ''))
                    hdr = {}
                    if (pf2 or '').startswith('xf:'):
                        got, hdr = self._xf_play({'xf': 1, 'tag': pf2[3:].split(':', 1)[0],
                                                  'flag': pf2[3:].split(':', 1)[1], 'id': pu2,
                                                  'line': nm}, 5)
                        kind = 'html' if got and _is_web(got) else (
                            'http' if got else 'token')
                    elif (pf2 or '').startswith('gl:'):
                        got, hdr = self._gl_play({'gl': 1, 'src': pu2, 'line': nm,
                                                  'flag': pf2[3:]}, 7)
                        kind = 'html' if got and _is_web(got) else (
                            'http' if got else 'token')
                    elif (pf2 or '').startswith('yt:'):
                        got, hdr = self._yt_play({'yt': pf2[3:], 'src': pu2,
                                                  'line': nm}, 6)
                        kind = 'html' if got and _is_web(got) else (
                            'http' if got else 'token')
                    elif not got:
                        got, kind = self._usable(pf2, pu2, timeout=5, retries=0)
                    if not got:
                        self._note(nm, False)
                        return
                    if kind == 'html' or _is_web(got):
                        # 网页（腾讯/优酷/B站页面）只作最后兜底，不能顶掉真视频流
                        if not res['html']:
                            res['html'] = got
                            res['html_hdr'] = hdr
                        return
                    st = self._probe_state(got, 3)
                    if st == 'ok' and self._speed_ok(got):
                        self._note(nm, True)
                        if not res['ev'].is_set():
                            res['url'] = got
                            res['hdr'] = hdr
                            res['kind'] = 'http'
                            res['ev'].set()
                        return
                    if st == 'ok':
                        # 能连但龟速：大文件直链挂本地并发代理再测一次，拉到就救活了
                        px = self._proxy_for(got)
                        if px and self._speed_ok(px):
                            self._note(nm, True)
                            if not res['ev'].is_set():
                                res['url'] = px
                                res['hdr'] = hdr
                                res['kind'] = 'http'
                                res['ev'].set()
                            return
                        self._note(nm, False)
                    elif st == 'bad':
                        self._note(nm, False)
                    if not res['fb']:
                        res['fb'] = got
                except Exception:
                    pass
                finally:
                    try:
                        with guard:
                            left[0] -= 1
                            if left[0] <= 0:
                                res['done'].set()
                    except Exception:
                        pass

            for nm, pf2, pu2 in pool[:width]:
                threading.Thread(target=work, args=(nm, pf2, pu2),
                                 daemon=True).start()
            # 任意一条探通立刻返回；全都失败也等最快的那批结束就收工
            wait_ev = res['ev'].wait(timeout=7)
            if not wait_ev:
                res['done'].wait(timeout=3)
            res['ev'].set()
            res['done'].set()
            if res['url']:
                self._last_hdr = res.get('hdr') or {}
                return res['url'], 'http'
            if res['html']:
                self._last_hdr = res.get('html_hdr') or {}
                return res['html'], 'html'
            self._last_hdr = {}
            return res['fb'], 'http'
        except Exception:
            return '', 'http'

    def _pick_lines(self, pid, line, idx, first_http=''):
        """兼容旧调用"""
        got, _kind = self._resolve_play(pid, line, '', first_http, idx)
        return got or first_http

    def _fallback_lines(self, pid, line, idx):
        return self._pick_lines(pid, line, idx)

    # ---------------- 其他 ----------------
    def localProxy(self, param):
        # 不重写播放流：原样返回，客户端按直链处理（返回其它类型会被当成本地文件）
        try:
            return param if isinstance(param, str) else None
        except Exception:
            return None

    def liveContent(self, filter=False):
        return {'list': []}

    def isVideoFormat(self, url):
        try:
            if not url:
                return False
            u = str(url)
            if _is_web(u):
                return False
            return True
        except Exception:
            return False

    def isTextFormat(self, url):
        return False
