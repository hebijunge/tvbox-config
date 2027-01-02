# -*- coding: utf-8 -*-
"""
华艺·蓝光4K（四源4K专线里的 华谊 AppDrama 线路）独立源 —— 从稀饭聚合 四源4K 模块抽出
- 只启用 华谊 一路（天堂/布布/苹果 已关，避免与其它源重复）
- 协议：AppDrama protobuf + AES + RSA，直链可解
"""
# ==================== 四源4K专线线路源 sk BEGIN ====================
# -*- coding: utf-8 -*-
# ============================================================================
# 四源 4K 专线 · 天堂 / 布布 / 华谊 / 苹果  (TVBox / AVBox / drpy 通用)
# ============================================================================
# 数据来源：https://9877.kstore.space/sun.json 解密后的 sites 配置
#   - 天堂 • APP  (csp_AppDrama)  pkg com.dytiantang.one
#   - 布布 • APP  (csp_YunDuo)    host 323433ssdfd.top
#   - 华谊 • APP  (csp_AppDrama)  pkg com.lxf.sncgtzxyx
#   - 苹果 • APP  (csp_AppDrama)  pkg com.juechufsh.android.xpg1
#
# 本文件做的事：把四个 APP 源各自实现一遍，并且**详情页只保留 4K 线路**
# （线路名含 4K 的才显示；若该片一条 4K 都没有，则原样保留全部线路）。
#
# 实测（2026-11-08）：
#   天堂：超级无敌4K / 高清4K / 高清蓝光4K / 4k专线2️⃣   → 全部可解直链
#   华谊：蓝光4K                                        → 可解直链
#   苹果：超级无敌4K / 高清4K / 高清蓝光4K / 4k专线2️⃣   → 全部可解直链
#   布布：CO4K                                          → 服务端返回
#         PLATFORM_NOT_ALLOWED（该线路只对 APP 客户端开放，Web 通道锁死），
#         代码里保留该线路并做了「自动回退到同片 1080P 线路」的兜底。
#
# 补充（用 ffprobe 逐条探过分辨率）：
#   天堂「超级无敌4K」1280x538、「高清4K」1716x720、「独家4K」1920x806
#   也就是说这些“4K”只是线路名，没有一条是真 4K（3840x2160）。
#   布布聚合源里「站外-极速」反而是 1920x1080，是全站画质最高的一条。
#
# 用法：一个 py 文件，配 4 个 site，ext 里用 src 指定源。
#   api 填 py 文件本身（本地文件名或 http 地址都行），ext 是传给 init() 的
#   参数，两者互不影响：
#   {"key":"天堂4K","name":"天堂 • 4K","type":3,
#    "api":"http://你的地址/四源4K专线.py","ext":"{\"src\":\"天堂\"}"}
#   同理 {"src":"布布"} / {"src":"华谊"} / {"src":"苹果"}
#   不传 ext 时默认“天堂”。
#
# 可选 ext 字段（覆盖内置配置）：
#   {"src":"华谊","host":"http://x.x.x.x:18004","only4k":false}
#
# 依赖：零第三方库。有 pycryptodome 时用 C 实现，没有则走内置纯 Python
#       AES / RSA（首页推荐需要 AES 解密，已一并实现）。
# ============================================================================

import json
import zlib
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

_BaseSpider = _Base

# ---------------------------------------------------------------- 加密层
# AVBox 1.3.0 的 pip 只带 lxml/requests/pyquery，没有 pycryptodome。
# 原文件在模块顶层 `from Crypto...` 直接把整个源卡在导入阶段。
# 现在：能用 Crypto 就用（行为与原来完全一致），没有就用内置纯 Python 实现。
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

# ---------------------------------------------------------------- AES 解密补充
# 内置的纯 Python AES 只有 encrypt；首页推荐数据(tag/list)是双层 AES-ECB
# 加密，这里补上逆变换，保证无 pycryptodome 的环境也能出首页。
sk4__INV_SBOX = [0] * 256
for _i, _v in enumerate(sk4__SBOX):
    sk4__INV_SBOX[_v] = _i


def sk4__inv_sub_bytes(state):
    for i in range(16):
        state[i] = sk4__INV_SBOX[state[i]]


def sk4__inv_shift_rows(state):
    for r in range(1, 4):
        row = [state[r + 4 * c] for c in range(4)]
        for c in range(4):
            state[r + 4 * c] = row[(c - r) % 4]


def sk4__inv_mix_columns(state):
    for c in range(4):
        a = [state[r + 4 * c] for r in range(4)]
        state[0 + 4 * c] = sk4__mul(a[0], 14) ^ sk4__mul(a[1], 11) ^ sk4__mul(a[2], 13) ^ sk4__mul(a[3], 9)
        state[1 + 4 * c] = sk4__mul(a[0], 9) ^ sk4__mul(a[1], 14) ^ sk4__mul(a[2], 11) ^ sk4__mul(a[3], 13)
        state[2 + 4 * c] = sk4__mul(a[0], 13) ^ sk4__mul(a[1], 9) ^ sk4__mul(a[2], 14) ^ sk4__mul(a[3], 11)
        state[3 + 4 * c] = sk4__mul(a[0], 11) ^ sk4__mul(a[1], 13) ^ sk4__mul(a[2], 9) ^ sk4__mul(a[3], 14)


def sk4__aes_decrypt_block(block, w, nr):
    state = list(block)
    sk4__add_round_key(state, w, nr)
    for rnd in range(nr - 1, 0, -1):
        sk4__inv_shift_rows(state)
        sk4__inv_sub_bytes(state)
        sk4__add_round_key(state, w, rnd)
        sk4__inv_mix_columns(state)
    sk4__inv_shift_rows(state)
    sk4__inv_sub_bytes(state)
    sk4__add_round_key(state, w, 0)
    return bytes(state)


def sk4__pureaes_decrypt(self, data):
    out = bytearray()
    prev = self.iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = sk4__aes_decrypt_block(blk, self._w, self._nr)
        if self.mode == sk4__PureAES.MODE_CBC:
            dec = bytes(a ^ b for a, b in zip(dec, prev))
            prev = blk
        out += dec
    return bytes(out)


sk4__PureAES.decrypt = sk4__pureaes_decrypt


# ---------------------------------------------------------------- 新协议常量
sk4_UA = 'okhttp/3.12.1'
sk4_NATIVE_K = 'ed5fdsgucxumegqa'   # publicParams 的 AES-CBC key / iv

sk4_PUB_DEFAULT = ('MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCr8SzZhjYy+rsya1K09t8d2K50pWFoBkgUqMpKOiW'
               '+3IEVKd4eTdvg9RSOjQ82kypL6R9BnsmrS1V8s4PVDwjQbUtYhTPPC9Hz16qY7rpD6m0d2vr09/UpW'
               'Q5uOy9PR0QTrsioveZ+DIe9jc3C+zBCu/kZSY/R8stwJoiitki3gwIDAQAB')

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

# ---------------------------------------------------------------- protobuf 工具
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

# ---------------------------------------------------------------- 内置分类兜底
# 新网关不提供 /api/v3/drama/getCategory（返回 400 No static resource），
# 与官方插件一致：接口拿不到时使用内置分类表。
sk4_CATEGORIES = [{'id': 20, 'name': '电影', 'converUrl': '{"class":"喜剧,爱情,恐怖,动作,科幻,剧情,战争,警匪,犯罪,动画,奇幻,武侠,冒险,枪战,恐怖,悬疑,惊悚,经典,青春,文艺,微电影,古装,历史,运动,农村,儿童,网络电影","area":"大陆,香港,台湾,美国,法国,英国,日本,韩国,德国,泰国,印度,意大利,西班牙,加拿大,其他","lang":"国语,英语,粤语,闽南语,韩语,日语,法语,德语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 2, 'typePid': 0}, {'id': 21, 'name': '剧集', 'converUrl': '{"class":"古装,战争,青春,偶像,喜剧,家庭,犯罪,动作,奇幻,剧情,历史,经典,乡村,情景,商战,网剧,其他","area":"内地,韩国,香港,台湾,日本,美国,泰国,英国,新加坡,其他","lang":"国语,英语,粤语,闽南语,韩语,日语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010,2009,2008,2007,2006,2005,2004,2003,2002,2001,2000","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 1, 'typePid': 0}, {'id': 22, 'name': '综艺', 'converUrl': '{"class":"选秀,情感,访谈,播报,旅游,音乐,美食,纪实,曲艺,生活,游戏互动,财经,求职","area":"内地,港台,日韩,欧美","lang":"国语,英语,粤语,闽南语,韩语,日语,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 3, 'typePid': 0}, {'id': 23, 'name': '动漫', 'converUrl': '{"year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 6, 'typePid': 0}, {'id': 24, 'name': '短剧', 'converUrl': '{"class":"重生民国,穿越年代,现代言情,反转爽文,女恋总裁,闪婚离婚,都市脑洞,古装仙侠,其它","year":"2026,2025,2024,2023,2022,2021,2020,2019,2018,2017,2016","extend_sort":"最新,最热,好评"}', 'typeMid': 1, 'typeSort': 4, 'typePid': 0}, {'id': 26, 'name': '漫剧', 'converUrl': '{}', 'typeMid': 1, 'typeSort': 5, 'typePid': 0}]

import hashlib


# ============================================================ 源定义
# 公钥说明：sun.json 里「天堂 / 苹果」的 publicKey 字段已过期（用它调
# zone 会返回 100002 RSA 校验失败），实测两家现在都改用与华谊相同的那把
# 公钥，这里统一填可用值。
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
sk4_SRC_ORDER = ('天堂', '布布', '华谊', '苹果')


def sk4__is4k(name):
    return '4K' in (name or '').upper()


# ============================================================ 引擎 A：AppDrama 系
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


# ============================================================ 引擎 B：布布 (YunDuo)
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


# ============================================================ 入口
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

# ---- 门面适配 sk：四源 4K 合并成一个一级源，不建独立站点 ----
class SK4KSpider(_BaseSpider):
    NAME = '四源4K专线'
    SRCS = ('华谊',)
    SEARCH_WAIT = 3.6
    DETAIL_WAIT = 6.0      # [FIX] 四源网关偶发 4s+，3.6s 会把详情截空
    PLAY_WAIT = 10.0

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

    def _catalog(self):
        """内置分类表：四源网关常常连不上，不能让首页/筛选栏全空。"""
        classes, filters = [], {}
        labels = (('class', '类型'), ('area', '地区'), ('lang', '语言'),
                  ('year', '年份'), ('extend_sort', '排序'))
        for c in sk4_CATEGORIES:
            tid = str(c.get('id') or '')
            name = str(c.get('name') or '')
            if not tid or not name:
                continue
            classes.append({'type_id': tid, 'type_name': name})
            try:
                cv = json.loads(c.get('converUrl') or '{}')
            except Exception:
                cv = {}
            groups = []
            for key, label in labels:
                vals = [v for v in str(cv.get(key) or '').split(',') if v]
                if vals:
                    groups.append({'key': key, 'name': label,
                                   'value': [{'n': v, 'v': v} for v in vals]})
            if groups:
                filters[tid] = groups
        return {'class': classes, 'filters': filters, 'list': []}

    def homeContent(self, filter=True):
        for n in self.SRCS:
            try:
                got = self.obs[n].homeContent(filter) or {}
                if got.get('class'):
                    return got
            except Exception:
                continue
        return self._catalog()

    def categoryContent(self, tid, pg='1', filter=True, extend=None):
        for n in self.SRCS:
            try:
                got = self.obs[n].categoryContent(tid, pg, filter, extend) or {}
                if got.get('list'):
                    return got
            except Exception:
                continue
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
                    froms.append(('华艺·%s' % f) if n == '华谊' else ('%s·%s' % (n, f)))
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

Spider = SK4KSpider

# ---- 优酷官方弹幕（国内直连，无需代理） BEGIN ----
import os, tempfile, threading, time, json, re, hashlib
import urllib.request, urllib.parse, http.cookiejar, concurrent.futures

_YKDU = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
         ' (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_YKDM = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15'
         ' (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1')
_YKAPP = '24679788'
_YKDIR = os.path.join(tempfile.gettempdir(), 'xmb_ykd')
_YKOP = None
_YKSRV = None
_YKPORT = 0
_YK_INF = {}
_YK_LK = threading.Lock()
_YK_EPS = {}
_YK_SHOW = {}


def _ykd_mkdir():
    try:
        if not os.path.isdir(_YKDIR):
            os.makedirs(_YKDIR, exist_ok=True)
    except Exception:
        pass


def _ykd_jload(fn, ttl=86400):
    try:
        p = os.path.join(_YKDIR, fn)
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < ttl:
            return json.loads(open(p, encoding='utf-8').read())
    except Exception:
        pass
    return None


def _ykd_jsave(fn, obj):
    try:
        _ykd_mkdir()
        open(os.path.join(_YKDIR, fn), 'w', encoding='utf-8').write(
            json.dumps(obj, ensure_ascii=False))
    except Exception:
        pass


def _ykd_opener():
    global _YKOP
    if _YKOP is None:
        jr = http.cookiejar.CookieJar()
        _YKOP = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jr))
        _YKOP._yk_jar = jr
    return _YKOP


def _ykd_token():
    try:
        for c in _ykd_opener()._yk_jar:
            if c.name == '_m_h5_tk':
                return str(c.value).split('_')[0]
    except Exception:
        pass
    return ''


def _ykd_get(url, ua=None, ref='https://www.youku.com/', timeout=8):
    req = urllib.request.Request(url, headers={
        'User-Agent': ua or _YKDU, 'Referer': ref,
        'Accept': 'text/html,application/json,*/*'})
    return _ykd_opener().open(req, timeout=timeout).read().decode('utf-8', 'replace')


def _ykd_call(obj, timeout=8):
    data = json.dumps(obj, separators=(',', ':'))
    t = str(int(time.time() * 1000))
    tk = _ykd_token()
    body = 'data=' + urllib.parse.quote(data)
    sign = hashlib.md5(('%s&%s&%s&%s' % (tk, t, _YKAPP, data)).encode()).hexdigest()
    q = ('jsv=2.5.1&appKey=%s&t=%s&sign=%s&api=mopen.youku.danmu.list&v=1.0'
         '&type=originaljson&dataType=json' % (_YKAPP, t, sign))
    req = urllib.request.Request(
        'https://acs.youku.com/h5/mopen.youku.danmu.list/1.0/?' + q,
        data=body.encode(), method='POST', headers={
            'User-Agent': _YKDM, 'Referer': 'https://v.youku.com/',
            'Content-Type': 'application/x-www-form-urlencoded'})
    return json.loads(_ykd_opener().open(req, timeout=timeout).read()
                      .decode('utf-8', 'replace'))


def _ykd_para(vid, mat):
    obj = {'vid': vid, 'type': 1, 'guid': 'xmb%05d' % (int(time.time()) % 99999),
           'pid': 0, 'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': mat}
    for _ in (0, 1):
        try:
            r = _ykd_call(obj)
        except Exception:
            return []
        ret = ' '.join([str(x) for x in (r.get('ret') or [])])
        if 'TOKEN_EMPTY' in ret or 'TOKEN_EXOIST' in ret:
            continue
        inner = (r.get('data') or {}).get('result')
        if not inner:
            return []
        try:
            arr = ((json.loads(inner).get('data') or {}).get('result')) or []
        except Exception:
            return []
        out = []
        for x in arr:
            try:
                c = str(x.get('content') or '').strip()
                if c:
                    out.append((int(x.get('playat') or 0) / 1000.0, c))
            except Exception:
                pass
        return out
    return []


def _ykd_norm(s):
    t = str(s or '')
    t = t.replace('（', '(').replace('）', ')').replace('：', ':')
    t = re.sub(r'[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]', '', t)
    t = re.sub(r'第[一二三四五六七八九十\d]+[季部]', '', t)
    for w in ('4k', '4K', '蓝光', '高清', '超清', 'hd', 'HD', '合集', '全集',
              '聚合', '普通话', '国语', '粤语', 'tv版', '完整版', '未删减',
              '夸克', '网盘', '动漫', '剧集'):
        t = t.replace(w, '')
    return t.lower()


def _ykd_search(name):
    """剧名 -> showId（search.youku.com 公开接口，国内直连）"""
    key = _ykd_norm(name)
    if not key:
        return ''
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    if not _YK_SHOW:
        d = _ykd_jload('shows.json', 7 * 86400)
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, list) and len(v) == 2:
                    _YK_SHOW[k] = (str(v[0]), float(v[1]) or time.time())
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    for kw in [str(name or '').strip(), re.sub(r'\s+', '', str(name or ''))]:
        if not kw:
            continue
        try:
            raw = _ykd_get('https://search.youku.com/api/search?keyword=%s&page=1'
                           % urllib.parse.quote(kw), _YKDU, 'https://so.youku.com/')
            j = json.loads(raw)
        except Exception:
            continue
        cands = []
        for c in (j.get('pageComponentList') or []):
            cd = c.get('commonData') or {}
            if cd.get('isYouku') != 1 or not cd.get('showId'):
                continue
            nm = ((cd.get('titleDTO') or {}).get('displayName')) or ''
            cands.append((str(cd.get('showId')), nm, int(cd.get('episodeTotal') or 0)))
        if not cands:
            continue
        # 优先：名称归一化后与关键词完全一致的
        best = ''
        for sid, nm, tot in cands:
            if _ykd_norm(nm) == key and tot > 0:
                best = sid
                break
        if not best:
            for sid, nm, tot in cands:
                if tot > 0 and (key in _ykd_norm(nm) or _ykd_norm(nm) in key):
                    best = sid
                    break
        if not best:
            best = cands[0][0]
        _YK_SHOW[key] = (best, time.time())
        _ykd_jsave('shows.json', {k: [v[0], v[1]] for k, v in _YK_SHOW.items()})
        return best
    return ''


def _ykd_eps(sid):
    """showId -> {集号: vid}（m.youku.com 详情页，国内直连不风控）"""
    if not sid:
        return {}
    if sid in _YK_EPS:
        return _YK_EPS[sid]
    fn = 'eps_%s.json' % re.sub(r'[^a-z0-9]', '', sid.lower())[:24]
    d = _ykd_jload(fn, 86400)
    if isinstance(d, dict) and d:
        out = {}
        for k, v in d.items():
            try:
                out[int(k)] = str(v)
            except Exception:
                pass
        if out:
            _YK_EPS[sid] = out
            return out
    html = ''
    for tpl in ('https://m.youku.com/video/id_%s.html',
                'https://m.youku.com/alipay_video/id_%s.html'):
        try:
            html = _ykd_get(tpl % sid, _YKDM, 'https://m.youku.com/')
            if 'window.__INITIAL_DATA__' in html:
                break
        except Exception:
            html = ''
    if not html:
        return {}
    i = html.find('window.__INITIAL_DATA__')
    p = html.find('{', i)
    if p < 0:
        return {}
    try:
        d, _ = json.JSONDecoder().raw_decode(html[p:])
    except Exception:
        return {}
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get('componentId') == 'h5-detail-anthology' or \
                    o.get('componentName') == '播放页选集':
                for nd in (o.get('dataNode') or []):
                    dd = nd.get('data') or {}
                    st = dd.get('stage')
                    act = dd.get('action') or {}
                    v = act.get('value')
                    if isinstance(st, int) and isinstance(v, str) and \
                            re.fullmatch(r'X[A-Za-z0-9+/=]{6,}', v):
                        if (dd.get('videoType') or '正片') == '正片':
                            out[st] = v
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    try:
        walk(d)
    except Exception:
        pass
    if out:
        _YK_EPS[sid] = out
        _ykd_jsave(fn, {str(k): v for k, v in out.items()})
    return out


def _ykd_vid(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    sid = _ykd_search(name)
    if not sid:
        return ''
    eps = _ykd_eps(sid)
    return eps.get(ep) or ''


def _ykd_xml(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    vid = _ykd_vid(name, ep)
    if not vid:
        return b''
    fp = os.path.join(_YKDIR, 'dm_%s.xml' % re.sub(r'[^A-Za-z0-9]', '', vid))
    try:
        if os.path.exists(fp) and time.time() - os.path.getmtime(fp) < 6 * 3600:
            d = open(fp, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    # 首调取 token
    try:
        _ykd_call({'vid': vid, 'type': 1, 'guid': 'xmb0', 'pid': 0,
                   'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': 0})
    except Exception:
        pass
    items = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for part in ex.map(lambda m: _ykd_para(vid, m), range(0, 61)):
                if part:
                    items.extend(part)
    except Exception:
        pass
    items = [x for x in items if x[1]]
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i>'
            '<chatserver>chat.bilibili.com</chatserver><chatid>yk%s</chatid>'
            '<mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join(
        '<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
        % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        for t, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            _ykd_mkdir()
            open(fp, 'wb').write(data)
        except Exception:
            pass
    return data


def _ykd_prefetch(name, ep):
    try:
        key = (_ykd_norm(name), max(1, int(ep or 1)))
    except Exception:
        return
    if not key[0]:
        return
    with _YK_LK:
        if key in _YK_INF:
            return
        ev = threading.Event()
        _YK_INF[key] = [ev, None]

    def run():
        try:
            d = _ykd_xml(name, ep)
        except Exception:
            d = b''
        _YK_INF[key] = [ev, d]
        ev.set()

    try:
        threading.Thread(target=run, daemon=True).start()
    except Exception:
        pass


def _ykd_wait(name, ep, timeout=16):
    key = (_ykd_norm(name), max(1, int(ep or 1)))
    _ykd_prefetch(name, ep)
    ent = _YK_INF.get(key)
    if ent:
        ent[0].wait(timeout)
        if ent[1]:
            return ent[1]
    try:
        return _ykd_xml(name, ep)
    except Exception:
        return b''


def _ykd_serve():
    global _YKSRV, _YKPORT
    if _YKSRV is not None:
        return _YKPORT
    try:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import urllib.parse as _up

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):
                try:
                    q = _up.parse_qs(_up.urlparse(self.path).query)
                    nm = _up.unquote((q.get('n') or q.get('name') or
                                      q.get('title') or [''])[0])
                    epr = (q.get('ep') or q.get('episode') or ['1'])[0]
                    mm = re.search(r'(\d+)', str(epr))
                    ep = int(mm.group(1)) if mm else 1
                    try:
                        data = _ykd_wait(nm, ep, 16) or b''
                    except Exception:
                        data = b''
                    if len(data) < 60:
                        data = (b'<?xml version="1.0" encoding="UTF-8"?>'
                                b'<i></i>')
                    g = False
                    try:
                        import gzip as _gz
                        if 'gzip' in (self.headers.get('Accept-Encoding') or '').lower():
                            data = _gz.compress(data, 6)
                            g = True
                    except Exception:
                        g = False
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/xml; charset=utf-8')
                    if g:
                        self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Content-Length', str(len(data)))
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(data)
                except Exception:
                    pass

            def do_HEAD(self):
                self.send_response(200)
                self.send_header('Content-Type', 'application/xml; charset=utf-8')
                self.send_header('Content-Length', '0')
                self.end_headers()

        srv = None
        for _p in (9800, 0):
            try:
                srv = ThreadingHTTPServer(('127.0.0.1', _p), _H)
                break
            except Exception:
                srv = None
        if srv is None:
            return 0
        srv.daemon_threads = True
        _YKPORT = int(srv.server_address[1])
        _YKSRV = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return _YKPORT
    except Exception:
        return 0


def _ykd_url(name, ep):
    try:
        _ykd_prefetch(name, ep)
        port = _ykd_serve()
        if not port:
            return ''
        return 'http://127.0.0.1:%d/dm?n=%s&ep=%d' % (
            port, urllib.parse.quote(re.sub(r'\s+', '', str(name))),
            max(1, int(ep or 1)))
    except Exception:
        return ''


# ---- 网络加固：优酷域名强制 IPv4（家里 WiFi 常因 IPv6 黑洞导致弹幕为空） ----
try:
    import socket as _yksk
    if not getattr(_yksk, '_ykd_v4', False):
        _ykd_ogai = _yksk.getaddrinfo

        def _ykd_gai(host, port, family=0, type=0, proto=0, flags=0):
            try:
                if isinstance(host, str) and host.lower().endswith('youku.com'):
                    return _ykd_ogai(host, port, _yksk.AF_INET, type, proto, flags)
            except Exception:
                pass
            return _ykd_ogai(host, port, family, type, proto, flags)

        _yksk.getaddrinfo = _ykd_gai
        _yksk._ykd_v4 = True
except Exception:
    pass

# ---- 优酷官方弹幕 END ----


_YK_MAP = {}
_YK_MAPF = None


def _ykd_note(r):
    """详情阶段：把 播放id -> (剧名, 集号) 记下来"""
    global _YK_MAPF
    try:
        if _YK_MAPF is None:
            _YK_MAPF = os.path.join(_YKDIR, 'map.json')
            d = _ykd_jload('map.json', 30 * 86400) or {}
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, list) and len(v) == 2:
                        _YK_MAP[k] = (str(v[0]), int(v[1]))
        for it in ((r or {}).get('list') or []):
            nm = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
            pu = str(it.get('vod_play_url') or '')
            if not nm or not pu:
                continue
            for grp in pu.split('$$$'):
                i = 0
                for seg in [x for x in grp.split('#') if x]:
                    i += 1
                    sid = str(seg.split('$', 1)[-1])
                    if sid and len(sid) < 4000:
                        _YK_MAP[sid] = (nm, i)
        _ykd_jsave('map.json', dict(list(_YK_MAP.items())[-20000:]))
    except Exception:
        pass


def _ykd_attach(res, pid):
    try:
        if not isinstance(res, dict):
            return res
        p = str(pid or '')
        v = _YK_MAP.get(p) or _YK_MAP.get(p.split('$', 1)[-1])
        if not v:
            return res
        nm, ep = v
        u = _ykd_url(nm, ep)
        if u:
            res['danmaku'] = [{'name': '优酷', 'url': u}]
            res['danmu'] = u
            res['danmaku_url'] = u
    except Exception:
        pass
    return res


# ==== 优酷官方弹幕挂载（只追加字段，不改原播放逻辑） ====
try:
    _YKSP = globals().get('Spider')
    if _YKSP is not None and not getattr(_YKSP, '_ykd_on', False):
        _ykd_odc = _YKSP.detailContent
        _ykd_opc = _YKSP.playerContent

        def _ykd_dc(self, *a, **k):
            r = _ykd_odc(self, *a, **k)
            try:
                _ykd_note(r)
            except Exception:
                pass
            return r

        def _ykd_pc(self, *a, **k):
            r = _ykd_opc(self, *a, **k)
            try:
                pid = a[1] if len(a) > 1 else k.get('id', '')
                _ykd_attach(r, pid)
            except Exception:
                pass
            return r

        _YKSP.detailContent = _ykd_dc
        _YKSP.playerContent = _ykd_pc
        _YKSP._ykd_on = True
except Exception:
    pass

# ---------------- 哔哩哔哩 官方弹幕（免登录，仅需 buvid3，国内直连） ----------------
import ssl as _bl_ssl
import urllib.parse as _bl_up
import urllib.request as _bl_ur
import json as _bl_json
import os as _bl_os
import re as _bl_re
import time as _bl_time
import tempfile as _bl_temp
import threading as _bl_th
import concurrent.futures as _bl_cf

_BL_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_BL_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld')
_BL_EPMAP = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld_eps.json')
_BL_CK = {'v': '', 't': 0}
_BL_CK_LOCK = _bl_th.Lock()

try:
    _bl_ctx = _bl_ssl.create_default_context()
    _bl_ctx.check_hostname = False
    _bl_ctx.verify_mode = _bl_ssl.CERT_NONE
    _bl_op = _bl_ur.build_opener(_bl_ur.HTTPSHandler(context=_bl_ctx))
except Exception:
    _bl_op = _bl_ur.build_opener()


def _bl_buvid():
    """免登录只需要 buvid3，10 小时一换。"""
    with _BL_CK_LOCK:
        if _BL_CK['v'] and _bl_time.time() - _BL_CK['t'] < 10 * 3600:
            return _BL_CK['v']
    v = ''
    try:
        j = _bl_json.loads(_bl_get('https://api.bilibili.com/x/frontend/finger/spi', 8)
                           .decode('utf-8', 'replace'))
        v = str((j.get('data') or {}).get('b_3') or '')
    except Exception:
        v = ''
    with _BL_CK_LOCK:
        _BL_CK['v'] = v
        _BL_CK['t'] = _bl_time.time()
    return v


def _bl_get(u, t=10, ref='https://www.bilibili.com/'):
    h = {'User-Agent': _BL_UA, 'Referer': ref}
    b3 = _BL_CK['v']
    if b3:
        h['Cookie'] = 'buvid3=%s' % b3
    return _bl_op.open(_bl_ur.Request(u, headers=h), timeout=t).read()


def _bl_j(u, t=10, ref='https://www.bilibili.com/'):
    return _bl_json.loads(_bl_get(u, t, ref).decode('utf-8', 'replace'))


def _bl_norm(s):
    s = str(s or '')
    s = _bl_re.sub(r'[\s\u3000]+', '', s)
    s = _bl_re.sub(r'[（(【\[].*?[）)】\]]', '', s)
    for x in ('全集', '全剧', '电视剧', '国语', '高清', '4K', '更新至', '第季', '番剧'):
        s = s.replace(x, '')
    return s.strip().lower()


def _bl_search(name):
    """剧名 → (kind, id)。先按原名/去后缀名分别搜番剧，命中 season 就用；全落空才退回 UGC。"""
    _bl_buvid()
    raw = str(name or '').strip()
    if not raw:
        return ('', '')
    vars_ = []

    def _add(x):
        x = _bl_re.sub(r'\s+', '', str(x or ''))
        if x and x not in vars_:
            vars_.append(x)

    _add(raw)
    _add(_bl_re.sub(r'(年番|新番|周更|全集|全剧|完整版|国语版|国语|高清|4K|更新至.*)$', '', raw))
    _add(_bl_re.sub(r'(第[一二三四五六七八九十\d]+[季部篇]|Season\s*\d+)$', '', vars_[-1] if len(vars_) > 1 else raw))
    _add(_bl_re.sub(r'[（(【\[].*?[）)】\]]', '', vars_[-1]))
    for v in vars_:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=media_bangumi&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        res = ((j.get('data') or {}).get('result') or [])
        if not res:
            continue
        nv = _bl_norm(v)
        best = ''
        for it in res:
            sid = str(it.get('season_id') or '')
            if not sid.isdigit():
                continue
            t = _bl_re.sub(r'<[^>]+>', '', str(it.get('title') or ''))
            if _bl_norm(t) == nv:
                return ('season', sid)
            if not best:
                best = sid
        if best:
            return ('season', best)
    for v in vars_[:3]:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=video&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        for it in ((j.get('data') or {}).get('result') or []):
            bv = str(it.get('bvid') or '')
            if bv.startswith('BV'):
                return ('ugc', bv)
    return ('', '')


def _bl_eps(kind, ident):
    """→ [(集号, cid)]。按 title 里的数字对齐集号，预告/PV 一律排除。"""
    out = []
    if kind == 'season':
        try:
            j = _bl_j('https://api.bilibili.com/pgc/view/web/season?season_id=%s' % ident, 12)
            eps = ((j.get('result') or {}).get('episodes') or [])
            for e in eps:
                badge = str(e.get('badge') or '')
                if '预告' in badge or 'PV' in badge.upper() or '花絮' in badge:
                    continue
                cid = e.get('cid')
                if not cid:
                    continue
                m = _bl_re.search(r'(\d+)', str(e.get('title') or ''))
                idx = int(m.group(1)) if m else 0
                out.append((idx or (len(out) + 1), str(cid)))
            if not out:
                for i, e in enumerate(eps, 1):
                    if e.get('cid'):
                        out.append((i, str(e.get('cid'))))
        except Exception:
            pass
    else:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/view?bvid=%s' % ident, 10)
            pages = ((j.get('data') or {}).get('pages') or [])
            for i, pg in enumerate(pages, 1):
                if pg.get('cid'):
                    out.append((i, str(pg.get('cid'))))
        except Exception:
            pass
    return out


def _bl_varint(b, i):
    r = 0
    s = 0
    while i < len(b):
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            break
    return r, i


def _bl_pb(b):
    out = []
    i = 0
    while i < len(b):
        try:
            k, i = _bl_varint(b, i)
            f = k >> 3
            w = k & 7
            if w == 0:
                v, i = _bl_varint(b, i)
                out.append((f, 0, v))
            elif w == 2:
                n, i = _bl_varint(b, i)
                out.append((f, 2, b[i:i + n]))
                i += n
            elif w == 5:
                out.append((f, 5, b[i:i + 4]))
                i += 4
            elif w == 1:
                out.append((f, 1, b[i:i + 8]))
                i += 8
            else:
                break
        except Exception:
            break
    return out


def _bl_seg(cid, n):
    try:
        d = _bl_get('https://api.bilibili.com/x/v2/dm/web/seg.so?type=1&oid=%s&segment_index=%d'
                    % (cid, n), 10, 'https://www.bilibili.com/video/BV1xx411c7mD')
        if not d or len(d) < 20:
            return []
        rows = []
        for f, w, v in _bl_pb(d):
            if f != 1:
                continue
            t = {'p': 0, 'c': ''}
            for f2, w2, v2 in _bl_pb(v):
                if f2 == 2 and w2 == 0:
                    t['p'] = v2
                elif f2 == 7 and w2 == 2:
                    t['c'] = v2.decode('utf-8', 'replace')
            if t['c']:
                rows.append((t['p'] / 1000.0, t['c']))
        return rows
    except Exception:
        return []


def _bl_xml(name, ep, budget=14.0):
    """B站官方弹幕 → bilibili 兼容 XML。免登录、国内直连。"""
    name = str(name or '').strip()
    ep = max(1, int(ep or 1))
    if not name:
        return b''
    safe = _bl_re.sub(r'[^\w\u4e00-\u9fa5\-]+', '_', name)[:40]
    p = _bl_os.path.join(_BL_DIR, 'bl_%s_%d.xml' % (safe, ep))
    try:
        if _bl_os.path.isfile(p) and _bl_time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 400:
                return d
    except Exception:
        pass
    kind, ident = _bl_search(name)
    if not ident:
        return b''
    eps = _bl_eps(kind, ident)
    if not eps:
        return b''
    cid = ''
    for i, c in eps:
        if int(i) == ep:
            cid = c
            break
    if not cid:
        cid = eps[ep - 1][1] if len(eps) >= ep else ''
    if not cid:
        return b
    segs = list(range(1, 7))
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        for part in ex.map(lambda n: _bl_seg(cid, n), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>bl%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % cid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_BL_DIR):
            _bl_os.makedirs(_BL_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    return data
# ---------------- 哔哩哔哩 官方弹幕 结束 ----------------


# ==== 腾讯官方弹幕（B站、优酷都没有时兜底，国内直连） ====
_TXD_API = 'https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vplatform=2'
_TXD_UA = _BL_UA
_TXD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_txd')
_TXD_MEM = {}
_TXD_SG = {}


def _txd_req(url, body=None, to=12):
    hd = {'User-Agent': _TXD_UA, 'Referer': 'https://v.qq.com/', 'Origin': 'https://v.qq.com'}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        hd['Content-Type'] = 'application/json'
    rq = urllib.request.Request(url, data=data, headers=hd)
    return urllib.request.urlopen(rq, timeout=to).read()


def _txd_key(s):
    return re.sub(r'[\s\u200b-\u200f\ufeff·:：\-_]+', '', str(s or '')).lower()


def _txd_cid(name):
    nk = _txd_key(name)
    if not nk:
        return ''
    body = {
        'version': '25042201', 'clientType': 1, 'filterValue': '', 'uuid': 'tx-dm-%d' % int(time.time()),
        'retry': 0, 'query': str(name), 'pagenum': 0, 'isPrefetch': True, 'pagesize': 20,
        'queryFrom': 0, 'searchDatakey': '', 'transInfo': '', 'isneedQc': True, 'preQid': '',
        'adClientInfo': '', 'extraInfo': {'isNewMarkLabel': '1', 'multi_terminal_pc': '1',
                                          'themeType': '1', 'sugRelatedIds': '{}', 'appVersion': ''},
    }
    best = ''
    for attempt in range(2):
        body['uuid'] = 'tx-dm-%d-%d' % (int(time.time()), attempt)
        try:
            d = json.loads(_txd_req(_TXD_API, body, 15).decode('utf-8', 'replace'))
        except Exception:
            d = {}
        for row in (((d.get('data') or {}).get('normalList') or {}).get('itemList') or []):
            info = (row or {}).get('videoInfo') or {}
            doc = (row or {}).get('doc') or {}
            cid = str(doc.get('id') or '')
            if not re.fullmatch(r'[a-z0-9]{8,20}', cid):
                continue
            sites = [x for x in (info.get('playSites') or []) if isinstance(x, dict)]
            if sites and not [x for x in sites if x.get('enName') == 'qq']:
                continue
            nm = _txd_key(info.get('title'))
            if nm == nk:
                return cid
            if not best and nk and (nk in nm or nm in nk):
                best = cid
        if best:
            break
        time.sleep(0.3)
    return best


def _txd_vids(cid):
    try:
        b = _txd_req('https://node.video.qq.com/x/api/float_vinfo2?cid=%s' % cid, None, 15)
        s = b.decode('utf-8', 'replace')
    except Exception:
        return []
    m = re.search(r'video_ids"?\s*:\s*\[([^\]]*)\]', s)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def _txd_segs(vid):
    if vid in _TXD_SG:
        return _TXD_SG[vid]
    out = []
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/base/%s' % vid, None, 12).decode('utf-8', 'replace'))
        idx = d.get('segment_index') or {}
        rows = []
        for k, v in idx.items():
            try:
                rows.append((int(k), str((v or {}).get('segment_name') or '')))
            except Exception:
                pass
        rows.sort()
        out = [n for _, n in rows if n][:80]
    except Exception:
        out = []
    _TXD_SG[vid] = out
    return out


def _txd_part(vid, seg):
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/segment/%s/%s' % (vid, seg),
                                None, 12).decode('utf-8', 'replace'))
    except Exception:
        return []
    out = []
    for it in (d.get('barrage_list') or []):
        try:
            t = int(it.get('time_offset') or 0) / 1000.0
            c = str(it.get('content') or '')
        except Exception:
            continue
        if c:
            out.append((t, c))
    return out


def _txd_xml(name, ep):
    ep = max(1, int(ep or 1))
    nm0 = re.sub(r'\s+', '', str(name or ''))
    key = (nm0, ep)
    if key in _TXD_MEM:
        return _TXD_MEM[key]
    p = _bl_os.path.join(_TXD_DIR, 'tx_%s_%d.xml' % (re.sub(r'[^\w\u4e00-\u9fa5]', '', nm0)[:40], ep))
    try:
        if _bl_os.path.isfile(p) and time.time() - _bl_os.path.getmtime(p) < 12 * 3600:
            b = open(p, 'rb').read()
            if b:
                _TXD_MEM[key] = b
                return b
    except Exception:
        pass
    cid = _txd_cid(name)
    if not cid:
        return b''
    vids = [v for v in _txd_vids(cid) if len(_txd_segs(v)) >= 20]
    if len(vids) < ep:
        return b''
    vid = vids[ep - 1]
    segs = _txd_segs(vid)
    if not segs:
        return b''
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=16) as ex:
        for part in ex.map(lambda s: _txd_part(vid, s), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    # 腾讯一集能有两万多条，盒子渲染不动；均匀抽样到 12000 条，观感不变
    if len(rows) > 12000:
        _st = len(rows) / 12000.0
        rows = [rows[int(i * _st)] for i in range(12000)]
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>barrage.video.qq.com</chatserver>'
            '<chatid>tx%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_TXD_DIR):
            _bl_os.makedirs(_TXD_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    _TXD_MEM[key] = data
    return data
# ---------------- 腾讯官方弹幕 结束 ----------------

# ==== 爱奇艺官方弹幕（B站、优酷、腾讯都没有时兜底） ====
_IQD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_iqd')
_IQD_C = {}


def _iqd_get(url, to=12):
    rq = urllib.request.Request(url, headers={'User-Agent': _BL_UA, 'Referer': 'https://www.iqiyi.com/'})
    return urllib.request.urlopen(rq, timeout=to).read()


def _iqd_album(name):
    key = _txd_key(name)
    hit = _IQD_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1], hit[2]
    aid, title, best = '', '', None
    try:
        u = ('https://search.video.iqiyi.com/o?if=html5&key=%s&pageNum=1&pageSize=12'
             % urllib.parse.quote(re.sub(r'\s+', '', str(name))))
        d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        for x in ((d.get('data') or {}).get('docinfos') or []):
            a = x.get('albumDocInfo') or {}
            t = str(a.get('albumTitle') or '')
            if _txd_key(t) == key:
                aid, title = a.get('albumId'), t
                break
            if best is None and key and key in _txd_key(t):
                best = (a.get('albumId'), t)
        if not aid and best:
            aid, title = best
    except Exception:
        pass
    _IQD_C[key] = (time.time(), aid, title)
    return aid, title


def _iqd_eps(aid):
    out = {}
    for pg in range(1, 4):
        try:
            u = 'https://pcw-api.iqiyi.com/albums/album/avlistinfo?aid=%s&page=%d&size=50' % (aid, pg)
            d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        except Exception:
            break
        lst = (d.get('data') or {}).get('epsodelist') or []
        if not lst:
            break
        for e in lst:
            n = e.get('itemNumber') or e.get('order')
            m = re.search(r'第\s*(\d+)\s*集', str(e.get('name') or ''))
            if m:
                n = int(m.group(1))
            try:
                n = int(n or 0)
            except Exception:
                n = 0
            if n and e.get('tvId') and n not in out:
                out[n] = str(e.get('tvId'))
    return out


def _iqd_seg(tvid, n):
    s_ = str(tvid)
    u = 'https://cmts.iqiyi.com/bullet/%s/%s/%s_300_%d.z' % (s_[-4:-2], s_[-2:], s_, n)
    try:
        raw = _iqd_get(u, 12)
        try:
            return zlib.decompress(raw).decode('utf-8', 'replace')
        except Exception:
            import gzip as _gz
            return _gz.decompress(raw).decode('utf-8', 'replace')
    except Exception:
        return ''


def _iqd_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    aid, _t = _iqd_album(name)
    if not aid:
        return b''
    tv = _iqd_eps(aid).get(ep)
    if not tv:
        return b''
    p = _bl_os.path.join(_IQD_DIR, 'iq_%s.xml' % tv)
    try:
        if _bl_os.path.exists(p) and time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        txts = list(ex.map(lambda n: _iqd_seg(tv, n), range(1, 17)))
    items = []
    for txt in txts:
        if not txt:
            continue
        for blk in re.findall(r'<bulletInfo>(.*?)</bulletInfo>', txt, re.S):
            c = re.search(r'<content>(.*?)</content>', blk, re.S)
            t = re.search(r'<showTime>(\d+)</showTime>', blk)
            col = re.search(r'<color>([0-9a-fA-F]{6})</color>', blk)
            if not (c and t):
                continue
            body = c.group(1).replace('<![CDATA[', '').replace(']]>', '').strip()
            if not body:
                continue
            try:
                ms = int(t.group(1))
            except Exception:
                ms = 0
            items.append((ms / 1000.0 if ms > 10000 else float(ms), body,
                          int(col.group(1), 16) if col else 16777215))
    if not items:
        return b''
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>iq%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % tv)
    body = ''.join('<d p="%.2f,1,25,%d,0,0,0,0">%s</d>'
                   % (t, c, x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, x, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            if not _bl_os.path.isdir(_IQD_DIR):
                _bl_os.makedirs(_IQD_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data
# ---------------- 爱奇艺官方弹幕 结束 ----------------


# ==== 哔哩哔哩官方弹幕（B站优先；B站没有才回退优酷） ====
try:
    _BLD_WAIT0 = _ykd_wait

    def _ykd_wait(name, ep, timeout=16):
        try:
            b = _bl_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        b = _BLD_WAIT0(name, ep, timeout)
        if b and len(b) > 400:
            return b
        try:
            b = _txd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        try:
            b = _iqd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        return b or b''
except Exception:
    pass
