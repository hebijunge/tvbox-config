# coding=utf-8
# =============================================================================
# MINO（xmino）TVBox / 影视仓 Python 类源
# 编写日期：2026-11-22（协议依据：上传的 MINO.txt 海阔视界规则 + 当日真实接口实测）
#
# 站点形态：自研 APP 后端，不是 MacCMS、不是苹果CMS 采集 API、也没有 HTML 页面。
#   * 域名下发：GET {fallback}/api/v1/service/domains 或
#               https://xmino.oss-cn-beijing.aliyuncs.com/domains-1.txt
#               → Base64( 0x01 || nonce12 || ChaCha20-Poly1305(明文||tag) )
#               key = sha256(DOMAIN_A || b"K" || b"\0\0\0\0") 与 C5/C6 前 16+16 字节异或
#               AAD = "license/domain-file-v1"；明文 = base64url(JSON).签名，JSON.origins[0] 即源站
#   * 握手：POST /api/v1/security/init（ECDH secp256r1，客户端发 65 字节未压缩公钥）
#           Z = ECDH 共享密钥 X 坐标 32 字节
#           signKey = HKDF-SHA256(Z, salt=session_id, info="bwv/apisec/ecdh-signkey/v1", 32)
#           bodyKey = HKDF-SHA256(Z, salt=session_id, info="bwv/apisec/ecdh-bodykey/v1", 32)
#   * 签名：canonical = METHOD\nPATH\n排序后的query\nsha256(body)\nts\nnonce\ndevice_id\nsession_id\nversion
#           X-Sign = HMAC-SHA256(signKey, canonical) 十六进制；GET 也必须带 X-Body-Sha256(空串哈希)
#   * 响应：data.enc==1 时 data.payload = Base64(iv12 || AES-256-GCM(明文||tag))，用 bodyKey 解
#   * 播放：剧集播放值形如 tk:xxx → POST /api/v1/vod/ticket 换 ticket
#           ticket 首段是 Base64 JSON，data.parse_api + data.url 才是真正的解析地址
#           再 GET 该地址得 {"code":200,"url":"真直链"}
#
# 实测结论（2026-11-22，源站 http://43.248.128.122:578）：
#   已跑通：域名解密、security/init、channel/groups、recommend/labels、recommend/ranking、
#           recommend/daily_update、category/videos、video/detail、vod/ticket→vod/parse→真直链、
#           search；duanju 线路取到的 cmecloud mp4 可直连。
#   服务端异常（不是本源的错）：/api/v1/banner/list 稳定 502；
#           /api/v1/category/filters 大概率 502（网关报 upstream 未发完 body）。
#           源里对这两个接口都做了降级：首页轮播可缺，分类名改用 category/videos 的 type_name 反查。
#   未验证：本环境无法启动影视仓／海阔真机壳，六接口是在带 base.spider 桩的 Python 下实跑的。
#           部分线路（zijianm3u8 等）由第三方解析计费，会返回「调用超过今日限制」，属线路侧限制。
# 依赖：requests（壳端自带）；加密全部用标准库纯 Python 实现，不依赖 pycryptodome。
#
#
# ============ v3 播放链路修正（2026-11-22 晚，用户反馈真机点播放拿不到可播地址） ============
# 基准：MINO.txt 里 page「二级」的播放规则原文——
#   var res = minoRequest("/api/v1/vod/ticket", {token: input}, "POST");
#   var ticket = res.ticket.split(".")[0];
#   var parseres = JSON.parse(window0.atob(ticket)).data;
#   var parseApi = parseres.parse_api;
#   if (!/^https?:\/\//i.test(parseApi)) { parseApi = host + parseApi; }
#   var playUrl = parseApi + parseres.url;
#   var playdata = JSON.parse(request(playUrl));
#   if (playdata.code == "200") { return playdata.url + "#isVideo=true#" }
# 与旧版 python 的差异与修正：
#   1. 规则把 playdata.url 原样交出去，旧版多了 startswith("http") 过滤，把 // 开头的地址直接丢成空。
#      现改为 // 补 https:、http(s) 才收，其余记 bad。
#   2. 规则靠 #isVideo=true# 强制走视频；python 侧对应 parse=0（旧版已对），但旧版没有 header。
#      现回 {'parse':0,'url':...,'jx':0,'header':{'User-Agent','Referer'}}，CDN 有防盗链时能带上。
#   3. 规则只走一条线路；旧版同样只试一条，被第三方限流(-7)、授权锁定(503)、签名 403 时就返回空。
#      现用 play_ticket 里的 vod_id/ep 回查详情，同集按线路顺序换线，最多 3 条。
#   4. 旧版把"取不到直链"和"直链 403"都当成功返回（probe 失败还 or url），真机就是黑屏/提示失败。
#      现做三态门禁：ok(#EXTM3U 或 ftyp) / bad(401·403·404·410 或返回 HTML) / unknown(网络异常)，
#      bad 触发换线，unknown 保留原地址（网络抖动不误杀）。
#   5. 规则 code 用宽松比较 200=="200"；python 侧统一 str(code)=="200"，两种形态都吃。
#   6. ticket 解析失败的线路记为不可用，不再抛异常到壳端（旧版会静默返回空 url）。
# 实测（2026-11-22 22:00-22:40）：斗破苍穹剧场版 小腾4K code=503→换线得 1ljx HLS；1080P 直链 403→换线成功；
#   十万狂花 4K code=-7(额度)→自动落到 duanju cmecloud mp4；蓝光 1ljx 主清单 57 行、无 #EXT-X-KEY，
#   首片 https://omts.tc.qq.com/... 返回 200 video/MP2T 1,822,096 字节。
# 已知风险：1ljx 的 m3u8 用 Content-Type: image/png 下发（响应头带 @lirose_tv）。海阔靠 #isVideo=true# 无视它；
#   TVBox 里若把播放器设成 EXO 且按 MIME 判定类型，可能把它当图片。此时把壳的播放器切成 IJK/ffmpeg 即可，
#   源侧无法改 CDN 的 MIME，也没有可用的壳内代理入口去重写它。
#
# 【v4 画质修正 2026-11-22 22:55】用户实测：同剧《两京十五日》第1集，海阔拿到 video/hevc 3840x2160，
#   py 源只有 1280x720（画面上有 iQIYI 水印）。
# 原因定位：v3 的换线兜底条件写成 `if state != 'ok'`。cmecloud 的 4K 直链是 1.4GB 的 .mkv，
#   _check_media 只取前 2KB，大文件/网络抖动被判成 unknown → 触发换线 → 换成探测得通的 720P 转码线路。
#   也就是说，掉画质不是 ticket 少传了清晰度参数，而是 v3 自己把 4K 地址换掉了。
# 修正：① 兜底条件改为 state == 'bad'（明确 401/403/404/410 或返回 HTML）或压根没拿到 url，
#         unknown 一律保留主线路原地址；② 门禁补 EBML(mkv) 魔数 1A 45 DF A3、MPEG-TS 0x47、FLV 头，
#         4K 的 EOS .mkv 直链现在直接判 ok；③ 换线仅在 alt_state == 'ok' 时接受，绝不用 unknown 覆盖已有 url。
# 与规则的对应：MINO.txt 的 lazy 只做 ticket → parse_api+url → {"code":200,"url"} 一次，从不换线、
#   也不带任何清晰度/线路参数（POST body 只有 token 一个业务字段，ep 是 play_ticket 自带的 0 基集号），
#   所以 4K 与 720P 的差别不在参数，而在"直链有没有被自己的兜底逻辑换掉"。
# 实测（2026-11-22 22:50）：两京十五日 ep1 主线路 Range 请求 206，前 1MB 为 EBML，Tracks 解析为
#   V_MPEGH/ISO/HEVC + 3840x2160、A_AAC，总长 1,437,722,286 字节，与海阔截图一致；
#   斗破苍穹剧场版 ep1：MKV HEVC 3840x1608（7,362,150,796 字节）；十万狂花 ep1：ftyp mp4（498,046,502 字节）。
#   三部剧 playerContent 返回的 url 与主线路 _parse_once 完全一致（same_as_primary=True），未写死任何域名。
#
# 【文件里给的】来自 MINO.txt 的海阔规则（作者 狗浩啊，规则 v1）：
#   DOMAIN_A/C5/C6 三个域名解密常量、AAD "license/domain-file-v1"、签名 canonical 的 9 行结构
#   （METHOD/PATH/query/body_sha256/ts/nonce/device_id/session_id/version）、HKDF 两个 info 字符串、
#   X- 系列请求头清单与 4600-4609 重握手语义、接口路径与方法（channel/groups、banner/list、
#   recommend/labels、recommend/daily_update、recommend/ranking、category/filters、category/videos、
#   video/detail、vod/ticket、search）、字段名（vod_id/vod_name/vod_pic/vod_url_with_player 等）。
# 【实测补的】MINO.txt 没有写、这次抓真接口补上的：
#   * 域名：规则只写"API→OSS→兜底 IP"三步，实测解出的 origins[0] 就是 http://43.248.128.122:578 本身，
#     即站点当前没有独立域名，走 IP:端口。
#   * 加密算法实现：规则用 Java/BouncyCastle，这里必须用纯 Python 重写（AES-128/192/256、
#     256 位 GCM、ChaCha20-Poly1305、P-256 ECDH、HKDF），已用 FIPS-197/RFC8439 标准向量自校验。
#   * 响应解密后是整包 {code,data,msg} 还是裸 data，两种都出现过，源里做了兼容分支。
#   * 播放：ticket 首段 Base64 是 play_ticket，真正解析地址 = data.parse_api + data.url
#     （parse_api 为空时拼源站 host），GET 后是 {"code":200,"url":...}，code 可能是字符串 "200"。
#   * 线路差异：duanju 给 cmecloud 签名 mp4（可直连）；zijianm3u8 等第三方解析按日计费，
#     额度用尽返回 {"code":-7,"msg":"调用超过今日限制"}，源里如实返回空而不是硬凑地址。
#   * /api/v1/banner/list 稳定 502、/api/v1/category/filters 大概率 502（网关 upstream 未发完 body），
#     所以首页轮播不依赖 banner，分类名优先 filters，失败则用 category/videos 的 type_name 反查。
#   * 分页：category/videos 返回 pagination.total_pages（实测 883 页 / 21171 条），
#     search 返回 total_pages（实测 50 页 / 1000 条），均直接采用，不用伪分页。
#
# 使用：把本文件放进壳的 py 源目录并加进 JSON 源的 "api" 字段；ext 可填自定义源站地址（如换 IP 时）。
# =============================================================================
import base64
import hashlib
import hmac
import json
import os
import re
import struct
import time
from urllib.parse import quote, urlparse

try:
    import requests
except Exception:
    requests = None

from base.spider import Spider

# ---------------------------------------------------------------- 常量
FALLBACK_BASE = "http://43.248.128.122:578"
OSS_DOMAIN_URL = "https://xmino.oss-cn-beijing.aliyuncs.com/domains-1.txt"
VERSION_NAME = "1.0.23"
VERSION_CODE = 10
DOMAIN_A = bytes.fromhex("50196b82bded45848cccbaf87881eacf60b914a53d1593d66fab69a1369bd795")
DOMAIN_C5 = bytes.fromhex("c269b925df4bb6c01e58037742d5241c")
DOMAIN_C6 = bytes.fromhex("994072cfe428331052495a814a2131c2")
DOMAIN_AAD = b"license/domain-file-v1"
UA_OKHTTP = "okhttp/4.12.0"


# ================================================================= 纯 Python 加密
def _xtime(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x1b) & 0xff
    return a & 0xff


def _init_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xff) ^ (0x1b if p & 0x80 else 0)) & 0xff
        q ^= (q << 1) & 0xff
        q ^= (q << 2) & 0xff
        q ^= (q << 4) & 0xff
        q &= 0xff
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        sbox[p] = (x ^ 0x63) & 0xff
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


_SBOX = _init_sbox()


def _aes_expand(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[i * 4:(i + 1) * 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[v] for v in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[v] for v in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _aes_block(sched, block):
    w, nr = sched
    s = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
    for c in range(4):
        for r in range(4):
            s[r][c] ^= w[c][r]
    for rnd in range(1, nr + 1):
        for r in range(4):
            for c in range(4):
                s[r][c] = _SBOX[s[r][c]]
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]
        if rnd != nr:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _xtime(a[0]) ^ _xtime(a[1]) ^ a[1] ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _xtime(a[1]) ^ _xtime(a[2]) ^ a[2] ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _xtime(a[2]) ^ _xtime(a[3]) ^ a[3]
                s[3][c] = _xtime(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ _xtime(a[3])
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]
    return bytes([s[r][c] for c in range(4) for r in range(4)])


def _gmul(x, y):
    z = 0
    v = y
    for i in range(128):
        if (x >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ 0xe1000000000000000000000000000000
        else:
            v >>= 1
    return z


def _ghash(h, data):
    y = 0
    for i in range(0, len(data), 16):
        y ^= int.from_bytes(data[i:i + 16], 'big')
        y = _gmul(y, h)
    return y.to_bytes(16, 'big')


def _pad16(b):
    return b'\x00' * ((16 - len(b) % 16) % 16)


def aes_gcm_decrypt(key, iv, ct_tag, aad=b''):
    ct, tag = ct_tag[:-16], ct_tag[-16:]
    sched = _aes_expand(key)
    h = int.from_bytes(_aes_block(sched, b'\x00' * 16), 'big')
    j0 = iv + b'\x00\x00\x00\x01'
    out = bytearray()
    ctr = 2
    for i in range(0, len(ct), 16):
        ks = _aes_block(sched, j0[:12] + ctr.to_bytes(4, 'big'))
        out += bytes([a ^ b for a, b in zip(ct[i:i + 16], ks)])
        ctr = (ctr + 1) & 0xffffffff
    mac = aad + _pad16(aad) + ct + _pad16(ct) + struct.pack('>QQ', len(aad) * 8, len(ct) * 8)
    calc = bytes([a ^ b for a, b in zip(_ghash(h, mac), _aes_block(sched, j0))])
    if not hmac.compare_digest(calc, tag):
        raise ValueError('aes-gcm tag mismatch')
    return bytes(out)


def _rotl32(v, c):
    return ((v << c) | (v >> (32 - c))) & 0xffffffff


def _chacha_block(key, counter, nonce):
    st = [0x61707865, 0x3320646e, 0x79622d32, 0x6b206574]
    st += list(struct.unpack('<8I', key))
    st += [counter & 0xffffffff]
    st += list(struct.unpack('<3I', nonce))
    x = list(st)

    def qr(a, b, c, d):
        x[a] = (x[a] + x[b]) & 0xffffffff
        x[d] = _rotl32(x[d] ^ x[a], 16)
        x[c] = (x[c] + x[d]) & 0xffffffff
        x[b] = _rotl32(x[b] ^ x[c], 12)
        x[a] = (x[a] + x[b]) & 0xffffffff
        x[d] = _rotl32(x[d] ^ x[a], 8)
        x[c] = (x[c] + x[d]) & 0xffffffff
        x[b] = _rotl32(x[b] ^ x[c], 7)

    for _ in range(10):
        qr(0, 4, 8, 12); qr(1, 5, 9, 13); qr(2, 6, 10, 14); qr(3, 7, 11, 15)
        qr(0, 5, 10, 15); qr(1, 6, 11, 12); qr(2, 7, 8, 13); qr(3, 4, 9, 14)
    return struct.pack('<16I', *[(x[i] + st[i]) & 0xffffffff for i in range(16)])


def _chacha_xor(key, nonce, data, counter=1):
    out = bytearray()
    for i in range(0, len(data), 64):
        ks = _chacha_block(key, counter + i // 64, nonce)
        out += bytes([a ^ b for a, b in zip(data[i:i + 64], ks)])
    return bytes(out)


def _poly1305(msg, key):
    r = int.from_bytes(key[:16], 'little') & 0x0ffffffc0ffffffc0ffffffc0fffffff
    s = int.from_bytes(key[16:32], 'little')
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        acc = ((acc + int.from_bytes(msg[i:i + 16] + b'\x01', 'little')) * r) % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, 'little')


def chacha20poly1305_decrypt(key, nonce, ct_tag, aad=b''):
    ct, tag = ct_tag[:-16], ct_tag[-16:]
    otk = _chacha_block(key, 0, nonce)[:32]
    mac = aad + _pad16(aad) + ct + _pad16(ct) + struct.pack('<QQ', len(aad), len(ct))
    if not hmac.compare_digest(_poly1305(mac, otk), tag):
        raise ValueError('poly1305 tag mismatch')
    return _chacha_xor(key, nonce, ct, 1)


_P256 = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_P256_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_P256_GX = 0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296
_P256_GY = 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5


def _ec_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P256 == 0:
            return None
        lam = (3 * x1 * x1 - 3) * pow(2 * y1, _P256 - 2, _P256) % _P256
    else:
        lam = (y2 - y1) * pow(x2 - x1, _P256 - 2, _P256) % _P256
    x3 = (lam * lam - x1 - x2) % _P256
    return x3, (lam * (x1 - x3) - y1) % _P256


def _ec_mul(k, point):
    r = None
    add = point
    while k:
        if k & 1:
            r = _ec_add(r, add)
        add = _ec_add(add, add)
        k >>= 1
    return r


def ecdh_new_keypair():
    d = int.from_bytes(os.urandom(32), 'big') % (_P256_N - 1) + 1
    q = _ec_mul(d, (_P256_GX, _P256_GY))
    return d, q


def ec_pub_b64(point):
    return base64.b64encode(b'\x04' + point[0].to_bytes(32, 'big') + point[1].to_bytes(32, 'big')).decode()


def ecdh_shared(d, server_pub_b64):
    raw = base64.b64decode(server_pub_b64 + '=' * (-len(server_pub_b64) % 4))
    z = _ec_mul(d, (int.from_bytes(raw[1:33], 'big'), int.from_bytes(raw[33:65], 'big')))[0]
    return z.to_bytes(32, 'big')


def hkdf_sha256(ikm, salt, info, length):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    okm, t, i = b'', b'', 1
    while len(okm) < length:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        okm += t
        i += 1
    return okm[:length]


def _b64d(s):
    s = (s or '').strip()
    return base64.b64decode(s + '=' * (-len(s) % 4))


# ================================================================= 站点客户端
class Spider(Spider):

    def getName(self):
        return 'MINO影视'

    def init(self, extend=''):
        self.name = 'MINO影视'
        self.extend = extend or ''
        self.host = self._cached_host()
        self.headers = {
            'User-Agent': UA_OKHTTP,
            'Accept': 'application/json',
            'X-Device-Risk': '0',
        }
        self.session = requests.Session() if requests else None
        if self.session is not None:
            self.session.headers.update(self.headers)
        self.device_id = self._device_id()
        self._sess = None
        self._home_cache = None
        self._cats = None

    # ------------------------------------------------------------ 缓存
    def _get_cache(self, key):
        try:
            return self.getCache(key)
        except Exception:
            return ''

    def _set_cache(self, key, val):
        try:
            self.setCache(key, val)
        except Exception:
            pass

    def _cached_host(self):
        return self._get_cache('mino_host') or ''

    def _device_id(self):
        did = self._get_cache('mino_did')
        if did and len(did) >= 16:
            return did
        did = os.urandom(16).hex()
        self._set_cache('mino_did', did)
        return did

    # ------------------------------------------------------------ HTTP
    def _http(self, url, method='GET', headers=None, body=None, timeout=15):
        hdr = dict(headers or {})
        if self.session is not None:
            r = self.session.request(method, url, headers=hdr, data=body, timeout=timeout)
            return r.status_code, r.text
        import urllib.request
        req = urllib.request.Request(url, data=body, headers=hdr, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read().decode('utf-8', 'replace')
        except Exception as e:
            code = getattr(e, 'code', 0)
            if code:
                return code, ''
            raise

    # ------------------------------------------------------------ 域名
    @staticmethod
    def _domain_key():
        h = hashlib.sha256(DOMAIN_A + b'K' + b'\x00\x00\x00\x00').digest()
        key = bytearray(32)
        for i in range(16):
            key[i] = h[i] ^ DOMAIN_C5[i]
            key[i + 16] = h[i + 16] ^ DOMAIN_C6[i]
        return bytes(key)

    @classmethod
    def _decrypt_domain(cls, b64_text):
        try:
            raw = _b64d((b64_text or '').lstrip('\ufeff'))
            if len(raw) < 29 or raw[0] != 1:
                return ''
            plain = chacha20poly1305_decrypt(cls._domain_key(), raw[1:13], raw[13:], DOMAIN_AAD).decode('utf-8')
            head = plain[:plain.rfind('.')]
            doc = json.loads(_b64d(head.replace('-', '+').replace('_', '/')).decode('utf-8'))
            origins = doc.get('origins') or []
            return origins[0] if origins else ''
        except Exception:
            return ''

    def _fetch_host(self):
        try:
            code, text = self._http(FALLBACK_BASE + '/api/v1/service/domains', headers={'User-Agent': UA_OKHTTP})
            if code == 200:
                b64 = text
                try:
                    j = json.loads(text)
                    if isinstance(j, dict):
                        b64 = ((j.get('data') or {}).get('domain_file') or j.get('domain_file') or text)
                except Exception:
                    pass
                origin = self._decrypt_domain(b64)
                if origin:
                    return origin
        except Exception:
            pass
        try:
            code, text = self._http(OSS_DOMAIN_URL, headers={'User-Agent': UA_OKHTTP})
            if code == 200:
                origin = self._decrypt_domain(text)
                if origin:
                    return origin
        except Exception:
            pass
        return FALLBACK_BASE

    def _ensure_host(self):
        if not self.host:
            self.host = self._fetch_host()
            self._set_cache('mino_host', self.host)
        return self.host

    # ------------------------------------------------------------ 握手
    def _security_init(self):
        host = self._ensure_host().rstrip('/')
        priv, pub = ecdh_new_keypair()
        payload = {
            'platform': 'android', 'version': VERSION_NAME, 'device_id': self.device_id,
            'client_pub': ec_pub_b64(pub), 'device_brand': 'Xiaomi',
            'device_manufacturer': 'Xiaomi', 'device_model': 'M2012K11AC', 'sig_src': 'java',
        }
        hdr = {'Content-Type': 'application/json; charset=utf-8', 'User-Agent': UA_OKHTTP, 'X-Device-Risk': '0'}
        code, text = self._http(host + '/api/v1/security/init', 'POST', hdr,
                                json.dumps(payload).encode('utf-8'), timeout=12)
        j = json.loads(text) if text else {}
        if j.get('code') != 1 or not (j.get('data') or {}).get('server_pub'):
            raise RuntimeError('security/init 失败: %s' % str(text)[:120])
        data = j['data']
        z = ecdh_shared(priv, data['server_pub'])
        sid = data['session_id']
        now = int(time.time())
        self._sess = {
            'sid': sid,
            'sign': hkdf_sha256(z, sid.encode(), b'bwv/apisec/ecdh-signkey/v1', 32),
            'body': hkdf_sha256(z, sid.encode(), b'bwv/apisec/ecdh-bodykey/v1', 32),
            'exp': int(data.get('expires_in') or 600),
            'offset': int(data.get('server_time') or now) - now,
            'born': now,
        }
        return self._sess

    def _session(self, force=False):
        s = self._sess
        if force or not s or int(time.time()) - s['born'] >= max(60, s['exp'] - 60):
            return self._security_init()
        return s

    # ------------------------------------------------------------ 业务请求
    def _api(self, path, params=None, method='GET', retry=True):
        s = self._session()
        params = params or {}
        now = int(time.time()) + s['offset']
        nonce = os.urandom(16).hex()
        body = ''
        bsha = hashlib.sha256(b'').hexdigest()
        url = self._ensure_host().rstrip('/') + path
        cq = ''
        if method == 'GET':
            qs = []
            for k, v in params.items():
                if v is None or v == '':
                    continue
                qs.append(quote(str(k), safe='') + '=' + quote(str(v), safe=''))
            qs.sort()
            if qs:
                cq = '&'.join(qs)
                url += '?' + cq
        else:
            payload = dict(params)
            payload.setdefault('ver', VERSION_NAME)
            payload['osType'] = 2
            payload['sysVer'] = '14'
            payload['version_code'] = VERSION_CODE
            payload.setdefault('device_id', self.device_id)
            payload.setdefault('time', str(now))
            body = json.dumps(payload, separators=(',', ':'), ensure_ascii=False)
            bsha = hashlib.sha256(body.encode('utf-8')).hexdigest()
        canonical = '\n'.join([method, path, cq, bsha, str(now), nonce, self.device_id, s['sid'], VERSION_NAME])
        sign = hmac.new(s['sign'], canonical.encode('utf-8'), hashlib.sha256).hexdigest()
        hdr = {
            'Content-Type': 'application/json; charset=utf-8', 'User-Agent': UA_OKHTTP,
            'X-Session-Id': s['sid'], 'X-Timestamp': str(now), 'X-Nonce': nonce,
            'X-Sign': sign, 'X-App-Version': VERSION_NAME, 'X-Device-Id': self.device_id,
            'X-Device-Risk': '0', 'X-Version-Code': str(VERSION_CODE), 'X-Body-Sha256': bsha,
        }
        code, text = self._http(url, method, hdr, body.encode('utf-8') if body else None)
        if code >= 500:
            raise RuntimeError('网关 %d: %s' % (code, path))
        j = json.loads(text)
        data = j.get('data')
        if isinstance(data, dict) and data.get('enc') == 1 and data.get('payload'):
            raw = base64.b64decode(data['payload'])
            plain = json.loads(aes_gcm_decrypt(s['body'], raw[:12], raw[12:]).decode('utf-8'))
            if isinstance(plain, dict) and plain.get('code') is not None and 'data' in plain:
                j = plain
            else:
                j['data'] = plain
        rcode = j.get('code')
        if isinstance(rcode, int) and 4600 <= rcode <= 4609 and retry:
            self._session(force=True)
            return self._api(path, params, method, False)
        if rcode != 1:
            raise RuntimeError('接口错误 %s: %s' % (rcode, str(j.get('msg'))[:80]))
        return j.get('data')

    def _api_soft(self, path, params=None, method='GET', tries=2):
        for i in range(tries):
            try:
                return self._api(path, params, method)
            except Exception:
                if i + 1 >= tries:
                    return None
                time.sleep(0.4)
        return None

    # ------------------------------------------------------------ 数据规整
    @staticmethod
    def _fix_pic(pic):
        pic = (pic or '').strip()
        if pic.startswith('//'):
            return 'https:' + pic
        return pic

    def _vod_from_label(self, item):
        return {
            'vod_id': str(item.get('id') or ''),
            'vod_name': item.get('title') or '',
            'vod_pic': self._fix_pic(item.get('coverUrl') or item.get('coverUrlHorizontal')),
            'vod_remarks': item.get('updateInfo') or '',
            'vod_year': str(item.get('year') or ''),
            'vod_content': item.get('blurb') or '',
            'type_name': ' · '.join(item.get('tags') or []),
        }

    def _vod_from_video(self, item):
        remarks = item.get('vod_remarks') or ''
        if not remarks and item.get('vod_score'):
            remarks = '★%s' % item.get('vod_score')
        return {
            'vod_id': str(item.get('vod_id') or ''),
            'vod_name': item.get('vod_name') or '',
            'vod_pic': self._fix_pic(item.get('vod_pic') or item.get('vod_pic_slide') or item.get('vod_pic_thumb')),
            'vod_remarks': remarks,
            'vod_area': item.get('vod_area') or '',
            'vod_year': str(item.get('vod_year') or ''),
            'vod_actor': item.get('vod_actor') or '',
            'type_name': item.get('type_name') or '',
        }

    # ------------------------------------------------------------ 分类
    def _categories(self):
        if self._cats:
            return self._cats
        cats = []
        data = self._api_soft('/api/v1/category/filters', {'type_id': 1}, tries=2)
        if isinstance(data, dict):
            for c in (data.get('categories') or []):
                tid = c.get('type_id')
                name = c.get('type_name') or ''
                if tid not in (None, '') and name:
                    cats.append({'type_id': str(tid), 'type_name': name})
        if not cats:
            # filters 接口 502 时的降级：用 category/videos 返回的 type_name 反查分类名
            for tid in range(1, 31):
                d = self._api_soft('/api/v1/category/videos',
                                   {'type_id': tid, 'sort': 'time', 'page': 1, 'page_size': 1}, tries=1)
                if not isinstance(d, dict):
                    continue
                name = ''
                for v in (d.get('videos') or []):
                    name = v.get('type_name') or ''
                    if name:
                        break
                if name:
                    cats.append({'type_id': str(tid), 'type_name': name})
        if not cats:
            cats = [{'type_id': '2', 'type_name': '连续剧'}]
        self._cats = cats
        return cats

    # ------------------------------------------------------------ 六接口
    def homeContent(self, filter=False):
        result = {'class': self._categories(), 'list': [], 'filters': {}}
        result['list'] = self.homeVideoContent()
        return result

    def homeVideoContent(self):
        if self._home_cache:
            return self._home_cache
        items = []
        data = self._api_soft('/api/v1/recommend/labels',
                              {'channel_id': 'home', 'platform': 'android', 'caps': 'h5page'})
        if isinstance(data, list):
            for grp in data:
                for it in (grp.get('list') or []):
                    if it.get('title') and it.get('id'):
                        items.append(self._vod_from_label(it))
                if len(items) >= 30:
                    break
        if not items:
            d = self._api_soft('/api/v1/category/videos',
                               {'type_id': 2, 'sort': 'time', 'page': 1, 'page_size': 24})
            if isinstance(d, dict):
                items = [self._vod_from_video(v) for v in (d.get('videos') or [])]
        self._home_cache = items
        return items

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        d = self._api_soft('/api/v1/category/videos',
                           {'type_id': tid, 'sort': 'time', 'page': page, 'page_size': 24})
        videos = (d or {}).get('videos') or []
        pg_info = (d or {}).get('pagination') or {}
        total_pages = int(pg_info.get('total_pages') or 0)
        total = int(pg_info.get('total') or 0)
        if not total_pages:
            total_pages = page if videos else page - 1
        return {
            'list': [self._vod_from_video(v) for v in videos],
            'page': page,
            'pagecount': total_pages if total_pages >= page else page,
            'limit': len(videos),
            'total': total or len(videos),
        }

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids)
        if '#' in vid:
            vid = vid.split('#')[0]
        d = self._api_soft('/api/v1/video/detail', {'id': vid})
        if not isinstance(d, dict):
            return {'list': []}
        info = d.get('vod_info') or d
        players = info.get('vod_url_with_player') or []
        froms, urls = [], []
        for p in players:
            name = (p.get('name') or p.get('code') or '线路').strip()
            eps = [x for x in (p.get('url') or '').split('#') if x and '$' in x]
            if not eps:
                continue
            if name in froms:
                name = '%s%d' % (name, len(froms) + 1)
            froms.append(name)
            urls.append('#'.join(eps))
        if not froms and info.get('vod_play_from') and info.get('vod_play_url'):
            f = info['vod_play_from'].split('$$$')
            u = info['vod_play_url'].split('$$$')
            for i, n in enumerate(f):
                if i < len(u) and u[i]:
                    froms.append(n)
                    urls.append(u[i])
        vod = {
            'vod_id': str(info.get('vod_id') or vid),
            'vod_name': info.get('vod_name') or '',
            'vod_pic': self._fix_pic(info.get('vod_pic')),
            'vod_remarks': info.get('vod_remarks') or ('%s集' % info.get('vod_serial') if info.get('vod_serial') else ''),
            'vod_year': str(info.get('vod_year') or ''),
            'vod_area': info.get('vod_area') or '',
            'vod_actor': info.get('vod_actor') or '',
            'vod_director': info.get('vod_director') or '',
            'vod_content': (info.get('vod_content') or info.get('vod_blurb') or '').strip(),
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        d = self._api_soft('/api/v1/search', {'wd': key, 'page': page, 'page_size': 20})
        hits = (d or {}).get('hits') or []
        total_pages = int((d or {}).get('total_pages') or 0)
        out = []
        for v in hits:
            out.append({
                'vod_id': str(v.get('vod_id') or ''),
                'vod_name': v.get('vod_name') or '',
                'vod_pic': self._fix_pic(v.get('vod_pic')),
                'vod_remarks': v.get('vod_remarks') or ('%s集' % v.get('vod_serial') if v.get('vod_serial') else ''),
                'vod_year': str(v.get('vod_year') or ''),
                'vod_area': v.get('vod_area') or '',
                'vod_actor': v.get('vod_actor') or '',
                'vod_content': (v.get('vod_blurb') or '').strip(),
            })
        res = {'list': out, 'page': page, 'limit': len(out), 'total': (d or {}).get('total') or len(out)}
        res['pagecount'] = total_pages if total_pages >= page else page
        return res

    # ------------------------------------------------------------ 播放
    @staticmethod
    def _is_media(url):
        p = urlparse(url or '')
        if p.scheme not in ('http', 'https'):
            return False
        return bool(re.search(r'\.(?:m3u8|mp4|mkv|flv|ts|mov)(?:$|[?#])', p.path, re.I))

    def _probe_media(self, url):
        # 真直链门禁：m3u8 必须含 #EXTM3U，mp4 看 ftyp/video
        if not self._is_media(url):
            return ''
        code, data, ctype = 0, b'', ''
        try:
            if self.session is not None:
                r = self.session.get(url, headers={'User-Agent': UA_OKHTTP, 'Range': 'bytes=0-2047'},
                                     timeout=15, stream=True)
                code = r.status_code
                ctype = (r.headers.get('Content-Type') or '').lower()
                data = next(r.iter_content(2048), b'')
            else:
                import urllib.request
                req = urllib.request.Request(url, headers={'User-Agent': UA_OKHTTP, 'Range': 'bytes=0-2047'})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    code = resp.status
                    ctype = (resp.headers.get('Content-Type') or '').lower()
                    data = resp.read(2048)
        except Exception:
            return ''
        if code not in (200, 206) or not data:
            return ''
        if b'#EXTM3U' in data:
            return url
        if '.m3u8' in urlparse(url).path.lower():
            return ''
        if 'video/' in ctype or data[4:12].find(b'ftyp') >= 0:
            return url
        if '.mp4' in urlparse(url).path.lower() and 'html' not in ctype:
            return url
        return ''

    def _ticket_payload(self, token):
        """POST /api/v1/vod/ticket → ticket 首段 Base64 解出的 play_ticket"""
        d = self._api_soft('/api/v1/vod/ticket', {'token': token}, 'POST', tries=3)
        if not isinstance(d, dict) or not d.get('ticket'):
            return None
        try:
            return json.loads(_b64d((d['ticket'] or '').split('.')[0]).decode('utf-8'))
        except Exception:
            return None

    def _parse_once(self, token):
        """一条线路的完整链路：ticket → parse_api+url → {"code":200,"url":直链}
        返回 (直链, play_ticket)；直链为空时 play_ticket 仍可用（换线兜底要用 vod_id/ep）"""
        payload = self._ticket_payload(token)
        if not payload:
            return '', None
        info = payload.get('data') or {}
        api = info.get('parse_api') or ''
        tail = info.get('url') or ''
        if not api.lower().startswith('http'):
            api = self._ensure_host().rstrip('/') + api
        play_url = api + tail
        try:
            code, text = self._http(play_url, 'GET', {'User-Agent': UA_OKHTTP}, timeout=15)
        except Exception:
            return '', payload
        if code != 200 or not text:
            return '', payload
        try:
            j = json.loads(text)
        except Exception:
            return '', payload
        # 站点两种形态都出现过：{"code":200,...} 与 {"code":"200",...}；-7/503 表示线路侧不可用
        if str(j.get('code')) != '200':
            return '', payload
        url = j.get('url') or (j.get('data') or {}).get('url') or ''
        if url.startswith('//'):
            url = 'https:' + url
        return (url if url.lower().startswith('http') else ''), payload

    def _check_media(self, url):
        """三态门禁：ok=确认是媒体（m3u8 含 #EXTM3U / mp4 含 ftyp）
        bad=明确不可播（401/403/404/410 或返回 HTML）；unknown=网络异常/无法判定，保留原地址"""
        if not url or not url.lower().startswith('http'):
            return 'bad'
        code, ctype, data = 0, '', b''
        try:
            if self.session is not None:
                r = self.session.get(url, headers={'User-Agent': UA_OKHTTP, 'Range': 'bytes=0-2047'},
                                     timeout=15, stream=True)
                code = r.status_code
                ctype = (r.headers.get('Content-Type') or '').lower()
                data = next(r.iter_content(2048), b'')
                r.close()
            else:
                import urllib.request
                req = urllib.request.Request(url, headers={'User-Agent': UA_OKHTTP, 'Range': 'bytes=0-2047'})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    code = resp.status
                    ctype = (resp.headers.get('Content-Type') or '').lower()
                    data = resp.read(2048)
        except Exception:
            return 'unknown'
        if code in (401, 403, 404, 410):
            return 'bad'
        if code not in (200, 206) or not data:
            return 'unknown'
        if b'#EXTM3U' in data:
            return 'ok'
        if data[4:12].find(b'ftyp') >= 0 or 'video/' in ctype:
            return 'ok'
        # EBML（mkv/webm）：duanju 线路的 4K HEVC 就是 EOS 上的 .mkv 直链，1.4GB 大文件
        if data[:4] == b'\x1aE\xdf\xa3':
            return 'ok'
        # MPEG-TS：首字节 0x47；flv：'FLV'
        if data[:1] == b'G' or data[:3] == b'FLV':
            return 'ok'
        if 'html' in ctype or data[:20].lstrip().startswith(b'<'):
            return 'bad'
        return 'unknown'

    def _probe_media(self, url):
        return url if self._check_media(url) == 'ok' else ''

    def _fallback_token(self, payload, skip):
        """主线路不可用时，用 play_ticket 里的 vod_id/ep 换同集的其他线路"""
        try:
            vid = str(payload.get('vod_id') or '')
            ep = int(payload.get('ep') or 0)
        except Exception:
            return ''
        if not vid:
            return ''
        detail = self.detailContent([vid]).get('list') or []
        if not detail:
            return ''
        urls = (detail[0].get('vod_play_url') or '').split('$$$')
        for i in range(len(urls)):
            eps = [x for x in urls[i].split('#') if '$' in x]
            if not eps:
                continue
            item = eps[ep] if ep < len(eps) else eps[0]
            tok = item.split('$', 1)[1]
            if tok in skip or tok == (payload.get('token') or ''):
                continue
            skip.add(tok)
            return tok
        return ''

    def playerContent(self, flag, id, vipFlags):
        token = str(id or '').strip()
        if '$' in token:
            token = token.split('$')[-1]
        if not token.startswith('tk:'):
            token = 'tk:' + token
        result = {'parse': 0, 'url': '', 'jx': 0,
                  'header': {'User-Agent': UA_OKHTTP, 'Referer': self._ensure_host().rstrip('/') + '/'}}
        url, payload = self._parse_once(token)
        state = self._check_media(url) if url else 'bad'
        # 只有「明确不可播」（403/404/410/HTML）或根本没拿到直链才换线。
        # unknown（本机网络抖动、大文件探测超时）必须保留主线路原地址，
        # 否则会把 4K HEVC 的 EOS 直链换成探测得通的 720P 转码线路（v3 的画质事故就是这条）。
        if state == 'bad' and payload:
            skip = {token}
            for _ in range(3):
                alt = self._fallback_token(payload, skip)
                if not alt:
                    break
                alt_url, alt_payload = self._parse_once(alt)
                if alt_payload:
                    payload = alt_payload
                if not alt_url:
                    continue
                alt_state = self._check_media(alt_url)
                if alt_state == 'ok':
                    url, state = alt_url, 'ok'
                    break
                if not url and alt_state == 'unknown':
                    url, state = alt_url, 'unknown'
        if not url:
            result['msg'] = '线路未返回直链（额度或授权限制）'
            return result
        result['url'] = url
        result['verified'] = 1 if state == 'ok' else 0
        return result

# ====================== 四平台官方弹幕（自动注入，勿删） ======================
_DMI_SRC = (
    'https://gh-proxy.org/https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/dm4k.py?v=dm5',
    'https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/dm4k.py?v=dm5',
    'https://ghproxy.net/https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/dm4k.py?v=dm5',
)
_DMI = {'mod': None, 'done': False, 'url': {}}
_DMI_LK = [None]


def _dmi_load():
    import threading as _th
    if _DMI['mod'] is not None:
        return _DMI['mod']
    if _DMI_LK[0] is None:
        _DMI_LK[0] = _th.Lock()
    with _DMI_LK[0]:
        if _DMI['mod'] is not None:
            return _DMI['mod']
        if _DMI['done']:
            return None
        _DMI['done'] = True
        return _dmi_fetch()
    return None


def _dmi_fetch():
    import os as _os, tempfile as _tf, time as _t, urllib.request as _ur
    _cache = _os.path.join(_tf.gettempdir(), 'xmb_dm4k_mod_v2.py')
    src = ''
    try:
        if _os.path.exists(_cache) and _t.time() - _os.path.getmtime(_cache) < 86400:
            src = open(_cache, encoding='utf-8').read()
    except Exception:
        src = ''
    if 'def dm_url' not in src:
        src = ''
        for u in _DMI_SRC:
            try:
                src = _ur.urlopen(_ur.Request(u, headers={'User-Agent': 'okhttp/3.12.0'}),
                                  timeout=10).read().decode('utf-8', 'replace')
                if 'def dm_url' in src:
                    break
                src = ''
            except Exception:
                src = ''
            if src:
                break
        if src:
            try:
                open(_cache, 'w', encoding='utf-8').write(src)
            except Exception:
                pass
    if not src:
        return None
    g = {'__name__': 'xmb_dm4k_inj'}
    try:
        exec(compile(src, 'dm4k.py', 'exec'), g)
        _DMI['mod'] = g
        return g
    except Exception:
        return None


def _dmi_names(nm):
    """《庆余年2》在腾讯叫《庆余年 第二季》，平台只认归一化同名，所以补个季数变体。"""
    import re as _re
    n = str(nm or '').strip()
    out = []
    m = _re.search(r'^(.*?)[\s·:：]*([2-9])$', n)
    if m and m.group(1):
        cn = '一二三四五六七八九'[int(m.group(2)) - 1]
        out.append('%s第%s季' % (m.group(1), cn))
    out.append(n)
    for pat in (r'[\s·:：]*第[一二三四五六七八九十\d]+季$',
                r'[\s·:：]*第[一二三四五六七八九十\d]+部$',
                r'[\s·:：]*[（(]?[2-9][)）]?$',
                r'[\s·:：]*[ⅡⅢ]$'):
        q = _re.sub(pat, '', n).strip()
        if q and q not in out:
            out.append(q)
    if not _re.search(r'第[一二三四五六七八九十\d]+季$', n):
        out.append(n + '第一季')
    seen, ret = set(), []
    for x in out:
        if x and x not in seen:
            seen.add(x)
            ret.append(x)
    return ret[:4]


def _dmi_has(url):
    import urllib.request as _ur
    try:
        if not str(url).startswith('http'):
            return False
        b = _ur.urlopen(_ur.Request(url, headers={'User-Agent': 'okhttp/3.12.0'}),
                        timeout=14).read(6000)
        return b'<d p=' in b
    except Exception:
        return False


def _dmi_url(name, ep, wait=10.0):
    if not name:
        return ''
    key = '%s|%s' % (name, ep)
    hit = _DMI['url'].get(key)
    if hit is not None:
        return hit
    import threading as _th
    box = {}

    def _do():
        g = _dmi_load()
        if not g:
            return
        for cand in _dmi_names(name):
            try:
                u = g['dm_url'](cand, max(1, int(ep or 1))) or ''
            except Exception:
                u = ''
            if u and _dmi_has(u):
                box['u'] = u
                _DMI['url'][key] = u
                return

    th = _th.Thread(target=_do, daemon=True)
    th.start()
    th.join(max(1.0, wait))
    return box.get('u') or _DMI['url'].get(key) or ''


def _dmi_bind(cls):
    import re as _re, threading as _th
    _od = cls.detailContent
    _op = cls.playerContent

    def detailContent(self, ids):
        r = _od(self, ids)
        try:
            v = (r.get('list') or [{}])[0]
            self._dm_name = str(v.get('vod_name') or '')
            mp = {}
            for ln in str(v.get('vod_play_url') or '').split('$$$'):
                for i, e in enumerate([x for x in ln.split('#') if x]):
                    tok = e.rsplit('$', 1)[-1] if '$' in e else e
                    mp.setdefault(str(tok), i + 1)
            self._dm_map = mp
            if self._dm_name:
                _th.Thread(target=lambda: _dmi_url(self._dm_name, 1), daemon=True).start()
        except Exception:
            pass
        return r

    def playerContent(self, flag, pid, *a, **k):
        r = _op(self, flag, pid, *a, **k)
        try:
            if isinstance(r, dict) and str(r.get('url') or '').startswith('http'):
                nm = getattr(self, '_dm_name', '') or ''
                ep = (getattr(self, '_dm_map', {}) or {}).get(str(pid), 0)
                if not ep:
                    m = _re.search(r'(\d{1,4})\s*[集话]', '%s %s' % (flag, pid))
                    ep = int(m.group(1)) if m else 1
                u = _dmi_url(nm, ep)
                if u:
                    r['danmaku'] = u
                    r['danmu'] = u
                    r['danmaku_url'] = u
        except Exception:
            pass
        return r

    cls.detailContent = detailContent
    cls.playerContent = playerContent


try:
    _dmi_bind(Spider)
except Exception:
    pass
