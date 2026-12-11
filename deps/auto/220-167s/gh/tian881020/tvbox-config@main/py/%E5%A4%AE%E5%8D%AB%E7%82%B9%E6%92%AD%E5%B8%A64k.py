#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import base64, gzip, hashlib, hmac, json, os, random, re, secrets, struct, threading, time
import urllib.error, urllib.parse, urllib.request, uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"


def format_remarks(brand="央视频", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    return ("%s | %s" % (brand, clean_meta)) if clean_meta else brand


# ================================================================ JCE 协议

class W:
    def __init__(self): self.b = bytearray()
    def head(self, typ, tag):
        if tag < 15: self.b.append(((tag & 0xf) << 4) | (typ & 0xf))
        else: self.b.append(0xf0 | (typ & 0xf)); self.b.append(tag)
    def byte(self, v, tag):
        v = int(v)
        if v == 0: self.head(12, tag)
        else: self.head(0, tag); self.b += struct.pack('>b', v)
    def short(self, v, tag):
        v = int(v)
        if -128 <= v <= 127: self.byte(v, tag)
        else: self.head(1, tag); self.b += struct.pack('>h', v)
    def int(self, v, tag):
        v = int(v)
        if -32768 <= v <= 32767: self.short(v, tag)
        else: self.head(2, tag); self.b += struct.pack('>i', v)
    def long(self, v, tag):
        v = int(v)
        if -2147483648 <= v <= 2147483647: self.int(v, tag)
        else: self.head(3, tag); self.b += struct.pack('>q', v)
    def float(self, v, tag): self.head(4, tag); self.b += struct.pack('>f', float(v))
    def double(self, v, tag): self.head(5, tag); self.b += struct.pack('>d', float(v))
    def string(self, s, tag):
        if s is None: return
        data = str(s).encode('utf-8')
        if len(data) > 255: self.head(7, tag); self.b += struct.pack('>i', len(data)); self.b += data
        else: self.head(6, tag); self.b.append(len(data)); self.b += data
    def bytes(self, data, tag):
        data = bytes(data); self.head(13, tag); self.head(0, 0); self.int(len(data), 0); self.b += data
    def struct(self, fn, tag): self.head(10, tag); fn(self); self.head(11, 0)
    def list(self, items, tag, wf): self.head(9, tag); self.int(len(items), 0)
    def out(self): return bytes(self.b)


class R:
    def __init__(self, data): self.d = memoryview(data); self.p = 0
    def rem(self): return len(self.d) - self.p
    def get(self, n):
        if self.p + n > len(self.d): raise EOFError
        b = self.d[self.p:self.p + n].tobytes(); self.p += n; return b
    def u8(self): return self.get(1)[0]
    def head(self):
        b = self.u8(); typ = b & 0xf; tag = (b & 0xf0) >> 4
        if tag == 15: tag = self.u8()
        return typ, tag
    def value(self, typ):
        if typ == 0: return struct.unpack('>b', self.get(1))[0]
        if typ == 1: return struct.unpack('>h', self.get(2))[0]
        if typ == 2: return struct.unpack('>i', self.get(4))[0]
        if typ == 3: return struct.unpack('>q', self.get(8))[0]
        if typ == 4: return struct.unpack('>f', self.get(4))[0]
        if typ == 5: return struct.unpack('>d', self.get(8))[0]
        if typ == 6: n = self.u8(); return self.get(n).decode('utf-8', 'replace')
        if typ == 7: n = struct.unpack('>i', self.get(4))[0]; return self.get(n).decode('utf-8', 'replace')
        if typ == 8: n = self._int(); return {self._fv(): self._fv() for _ in range(n)}
        if typ == 9: n = self._int(); return [self._fv() for _ in range(n)]
        if typ == 10: return self.struct()
        if typ == 11: return None
        if typ == 12: return 0
        if typ == 13: t, _ = self.head(); n = self._int(); return self.get(n)
        raise ValueError('type %d' % typ)
    def _fv(self): t, _ = self.head(); return self.value(t)
    def _int(self): t, _ = self.head(); return int(self.value(t))
    def struct(self):
        m = {}
        while self.rem() > 0:
            t, tag = self.head()
            if t == 11: break
            m[tag] = self.value(t)
        return m


VER_NAME, VER_CODE = '3.2.7.26212', '302070'
APP_ID, QMF_APP_ID, QMF_PLATFORM, BIZ_ID = '1200013', 10012, 1, 0
CHAN_ID = '10070'
GUID = ''.join(random.choice('0123456789abcdef') for _ in range(32))


def _qua(w):
    w.string(VER_NAME, 0); w.string(VER_CODE, 1)
    w.int(1080, 2); w.int(2400, 3); w.int(3, 4); w.string('12', 5)
    w.int(1, 6); w.int(1, 7); w.int(420, 8); w.string(CHAN_ID, 9)
    for i in range(10, 15): w.string('', i)
    w.struct(lambda ww: (ww.int(0, 0), ww.byte(0, 1), ww.string('', 2)), 15)
    w.string('', 16); w.string('', 17); w.string('', 18)
    w.struct(lambda ww: (ww.int(0, 0), ww.float(0, 1), ww.float(0, 2), ww.double(0, 3)), 19)
    w.string(GUID[:16], 20); w.string('Pixel 6', 21)
    w.int(1, 22)
    for i in range(23, 27): w.int(0, i)
    w.string('', 27); w.string('', 28); w.string(GUID, 29)


def _head(w, cmd, reqid):
    w.int(reqid, 0); w.int(cmd, 1)
    w.struct(lambda ww: _qua(ww), 2)
    w.string(APP_ID, 3); w.string(GUID, 4)
    w.list([], 5, None); w.struct(lambda ww: None, 6)
    w.list([], 7, None)
    w.int(0, 8); w.int(0, 9); w.int(0, 10)


def _wrap(cmd, body, reqid):
    w = W()
    w.struct(lambda ww: _head(ww, cmd, reqid), 0)
    w.bytes(body, 1)
    reqcmd = w.out()
    inner = bytearray([38]) + struct.pack('>i', len(reqcmd) + 17) + bytes([1]) + b'\x00' * 10 + reqcmd + bytes([40])
    comp = gzip.compress(bytes(inner))
    out = bytearray([19]) + struct.pack('>i', 0) + struct.pack('>H', 2) + struct.pack('>H', 65281)
    out += struct.pack('>H', cmd) + struct.pack('>H', 0) + struct.pack('>q', reqid)
    out += struct.pack('>i', 531) + struct.pack('>i', QMF_APP_ID) + struct.pack('>q', BIZ_ID)
    g = GUID.encode()[:32]; out += g + b'\x00' * (32 - len(g))
    out += struct.pack('>b', QMF_PLATFORM) + struct.pack('>i', int(VER_CODE)) + b'\x00' * 6
    out += bytes([0]) + struct.pack('>H', 0) + struct.pack('>H', 0)
    out += struct.pack('>i', len(inner)) + comp + bytes([3])
    struct.pack_into('>i', out, 1, len(out))
    return bytes(out)


def _unwrap(data):
    if data[:1] != b'\x13' or len(data) < 90: return None
    flags = struct.unpack('>i', data[21:25])[0]
    payload = data[89:-1]
    if flags & 2: payload = gzip.decompress(payload)
    if payload[:1] != b'&' or payload[-1:] != b'(': return None
    rc = R(payload[16:-1]).struct()
    return rc.get(1) or b''


class DeadHostError(RuntimeError):
    pass


def jce_timeshift_url(pid, sid, start, end, stream='fhd'):
    w = W()
    w.string(pid, 0); w.string(sid, 1); w.long(start, 2); w.long(end, 3); w.string(stream, 4)
    body = w.out()
    CMD = 25312
    reqid = int(time.time() * 1000) & 0x7fffffff
    packet = _wrap(CMD, body, reqid)
    req = urllib.request.Request('https://jacc.ysp.cctv.cn', data=packet, method='POST')
    req.add_header('Content-Type', 'application/octet-stream')
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
    resp_body = _unwrap(raw)
    if not resp_body: raise RuntimeError('bad response')
    m = R(resp_body).struct()
    err = m.get(0, 0)
    if err != 0: raise RuntimeError(m.get(1, 'errCode=%s' % err))
    url = m.get(2, '')
    if not url: raise RuntimeError('empty m3u8')
    if 'liverecord.video.cloud.cctv.com' in url:
        raise DeadHostError('dead cdn host')
    return url


# ================================================================ cKey + bkliveinfo

_CK_PLATFORM = 4330403
_CK_APPVER = 'V8.22.1035.3031'
_CK_TEA = bytes.fromhex('59b2f7cf725ef43c34fdd7c123411ed3')
_CK_GTEA = bytes.fromhex('110DBEC10C23E7D2E56A1CAD6914EF1B')
_CK_XOR = bytes([0x84, 0x2e, 0xed, 0x08, 0xf0, 0x66, 0xe6, 0xea, 0x48, 0xb4, 0xca, 0xa9, 0x91, 0xed, 0x6f, 0xf3])
_CK_GXOR = bytes([0xb3, 0xc9, 0x53, 0xa0, 0x69, 0x13, 0xad, 0x4d])


def _u32(v): return v & 0xFFFFFFFF


def _tea_blk(blk, key):
    y, z = struct.unpack('>2I', blk)
    k = struct.unpack('>4I', key)
    s = 0
    for _ in range(16):
        s = _u32(s + 0x9e3779b9)
        y = _u32(y + _u32(_u32(_u32(z << 4) + k[0]) ^ _u32(z + s) ^ _u32((z >> 5) + k[1])))
        z = _u32(z + _u32(_u32(_u32(y << 4) + k[2]) ^ _u32(y + s) ^ _u32((y >> 5) + k[3])))
    return struct.pack('>2I', y, z)


def _cksum(buf):
    v = 0
    for b in buf: v = (0x83 * v + b) & 0x7fffffff
    return v


def _tea_pkt(data, key):
    pad = (8 - ((len(data) + 10) % 8)) % 8
    plain = bytes([(os.urandom(1)[0] & 0xf8) | pad]) + os.urandom(pad) + os.urandom(2) + data + bytes(7)
    out, pp, pc = b'', bytes(8), bytes(8)
    for off in range(0, len(plain), 8):
        mixed = bytes(a ^ b for a, b in zip(plain[off:off + 8], pc))
        enc = _tea_blk(mixed, key)
        cipher = bytes(a ^ b for a, b in zip(enc, pp))
        out += cipher
        pp, pc = mixed, cipher
    return out


def _lp(s):
    d = s.encode() if isinstance(s, str) else s
    return struct.pack('>H', len(d)) + d


def _ck_guard(ts, guid):
    def tail(v):
        t = str(v); return t[-5:] if len(t) >= 5 else ''
    body = struct.pack('>I', ts) + _lp(tail(guid)) + _lp(tail('null')) + _lp(tail('null')) + _lp('-1')
    plain = _lp(body)
    enc = _tea_pkt(plain, _CK_GTEA) + struct.pack('>I', _cksum(plain))
    enc = bytes(a ^ _CK_GXOR[i & 7] for i, a in enumerate(enc))
    return enc.hex().upper()


def _ckey(channel_id):
    ts = int(time.time())
    guid = os.urandom(16).hex()
    guard = _ck_guard(ts, guid)
    uid = os.urandom(4).hex().upper()
    body = (bytes.fromhex('0000004200000004000004d2') + struct.pack('>I', _CK_PLATFORM)
            + struct.pack('>I', 0) + struct.pack('>I', ts) + _lp('dcgh')
            + _lp('_zj1A5Gh6QYcxWjIUGos2w==') + _lp(_CK_APPVER) + _lp(str(channel_id))
            + _lp(guid) + struct.pack('>I', 1) + struct.pack('>I', 1) + _lp(uid) + _lp('nil')
            + _lp('57eab0c4-2c58-44c6-8ae9-dd2757525dc5') + _lp('nil') + _lp('v0.1.000')
            + _lp('com.cctv.yangshipin.app.iphone') + _lp(str(_CK_PLATFORM))
            + _lp('ex_json_bus') + _lp('ex_json_vs') + _lp(guard))
    pkt = bytearray(struct.pack('>H', len(body)) + body)
    pkt[18:22] = struct.pack('>I', _cksum(bytes(pkt)))
    pkt = bytes(pkt)
    enc = _tea_pkt(pkt, _CK_TEA) + struct.pack('>I', _cksum(pkt))
    enc = bytes(a ^ _CK_XOR[i & 15] for i, a in enumerate(enc))
    b64 = base64.b64encode(enc).decode().replace('+', '_').replace('/', '-').rstrip('=')
    return {'cKey': '--01' + b64, 'guid': guid, 'ts': ts,
            'flowId': '%s_%d' % (uuid.uuid4().hex.upper(), _CK_PLATFORM)}


_BK_H264 = base64.b64encode(b'H(30:1080,60:1080|30:1080,60:1080)').decode()


def bk_playurls(channel_id, live_pid, defn='fhd'):
    t = _ckey(channel_id)
    q = urllib.parse.urlencode({
        'atime': '120', 'livepid': live_pid, 'cnlid': channel_id,
        'appVer': _CK_APPVER, 'app_version': '300090', 'caplv': '1', 'cmd': '2',
        'defn': defn, 'device': 'iPhone', 'encryptVer': '4.2', 'getpreviewinfo': '0',
        'hevclv': '0', 'lang': 'zh-Hans_CN', 'livequeue': '0', 'logintype': '1',
        'nettype': '1', 'newnettype': '1', 'newplatform': str(_CK_PLATFORM),
        'platform': str(_CK_PLATFORM), 'sdtfrom': 'v3021', 'spacode': '23',
        'spaudio': '1', 'spdemuxer': '6', 'spdrm': '2', 'spdynamicrange': '1',
        'spflv': '1', 'spflvaudio': '1', 'sphdrfps': '60', 'sphttps': '1',
        'spvcode': _BK_H264, 'spvideo': '4', 'stream': '1', 'system': '1',
        'sysver': 'ios18.2.1', 'uhd_flag': '0', 'cKey': t['cKey'], 'guid': t['guid'],
        'fntick': str(t['ts']), 'flowid': t['flowId'], 'playbacktime': '0',
    })
    req = urllib.request.Request('https://bkliveinfo.ysp.cctv.cn/?' + q,
                                 headers={'User-Agent': 'qqlive', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as r:
        p = json.loads(r.read().decode())
    if int(p.get('iretcode', -1)) != 0:
        raise RuntimeError('iretcode=%s %s' % (p.get('iretcode'), p.get('errinfo', '')))
    urls = []
    if p.get('playurl'): urls.append(p['playurl'])
    bu = p.get('backurl_list') or p.get('backurlList') or p.get('backurl')
    if isinstance(bu, list):
        for it in bu: urls.append(it if isinstance(it, str) else (it.get('url') or it.get('playurl') or ''))
    elif isinstance(bu, str):
        urls += [x for x in re.split(r'[;,]', bu) if x.strip()]
    urls = [u for u in dict.fromkeys(urls) if u and '.cctv.' in u]
    if not urls: raise RuntimeError('no playurl')
    urls.sort(key=lambda u: (0 if 'bklive-' in u else 1, u))
    return urls


# ★ bk 地址 TTL 缓存: 避免每 2 秒重申请 cKey 触发风控
# ★ v3.1: 180 -> 120。实测 cKey 签名的清单地址有效期约 160s (t=162s 起 403),
#   TTL 必须小于有效期, 否则每轮缓存尾段都会踩 403; 120s 提前主动重取,
#   不等过期失败再换 (与 ysp-live 的主动重取思路一致, 取值按实测收紧)。
_BK_URL_CACHE = {}
_BK_URL_TTL = 120


def _bk_playurls_cached(sid, pid, defn):
    key = (sid, pid, defn)
    now = time.time()
    hit = _BK_URL_CACHE.get(key)
    if hit and now - hit[1] < _BK_URL_TTL:
        return list(hit[0])
    urls = bk_playurls(sid, pid, defn)
    _BK_URL_CACHE[key] = (list(urls), now)
    return urls


def _fetch_abs_playlist(url, depth=0):
    """★ 移植自 ysp-live v3 fetch_abs_playlist:
       递归解析 master 清单 (最多 2 层: master->master->media),
       分片地址一律绝对化; 请求头用 qqlive UA + Referer (央视 CDN 认这套)。
    """
    req = urllib.request.Request(url, headers={
        'User-Agent': 'qqlive', 'Referer': 'https://live.cctv.cn/',
        'Accept': 'application/vnd.apple.mpegurl,application/json,*/*'})
    with urllib.request.urlopen(req, timeout=20) as r:
        text = r.read().decode('utf-8', 'replace')
        final = r.geturl()
    if depth < 2:
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            if ln.strip().startswith('#EXT-X-STREAM-INF'):
                for j in range(i + 1, len(lines)):
                    s = lines[j].strip()
                    if s and not s.startswith('#'):
                        return _fetch_abs_playlist(
                            urllib.parse.urljoin(final, s), depth + 1)
                break
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s and not s.startswith('#'):
            out.append(urllib.parse.urljoin(final, s))
        else:
            out.append(ln)
    return '\n'.join(out)


# ================================================================ 4K/8K 设备协议引擎
#
# 只在 cctv4k / cctv8k / cctv164k 三个频道上尝试。
# 设计原则:
#   1. 4K/8K 是"加分项", 1080p 是"保命项": UHD 任何一步失败, 立刻回落
#      到现有的 JCE / bkliveinfo 1080p 链路, 保证一定能播。
#   2. 播放走本地中继: 设备协议签名的请求头 (UID/APPID/APPSIGN/APPRANDOMSTR)
#      必须逐片带上, 不能像 bk 那样把 CDN 原始清单直接丢给播放器。
#   3. 只保留播放必需的流程: app/start -> cloud get/register -> heartbeat
#      -> live/v1/01 -> live/v1/02 -> VDN getstream。ysp 里的 collect_report、
#      dictionary、device_info、index、DRM/version warmup 全部不搬。

AK = '9f5c54c4ed0e50109b800f7e28fec205'
RSA_PUBLIC_KEY_B64 = (
    'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAkKeLy4ywWLSnBkwRyqYgF3HMIj05V5uuh5HjyEsZOWnu1NHu3jPQv3sr32wwQNYv5qapsNXmNgLUDHtgHZxqPQAYXltjSRc0qhcD286t62wOIHId8zXS3s1Jy4rgU4qjQWzI9rp/1sE0pMsmwTaJa4zuJ5iz8VwF8Av5oJ1k+HxY+/HLnjNlW1hmWLpuDYmkZYuAoTHa1VGeHQh9FEKI8ZcL3GTQphShUoC+Kg3P1hGUVTtCYapmzPS5lkAdwebuzwvTCfGiTErYZCnPBUSeV7BVlgjtLYIi29KvF0a8FHsJMfe/UdHcyW/RihsIYOtDQcRRpFGXyPXbVrzFJse24QIDAQAB'
)
APP_START_URL = 'https://ytpaddr.cctv.cn/gsnw/api/app/start/v1/01'
CLOUD_GET_URL = 'https://ytpcloudws.cctv.cn/cloudps/wssapi/device/v2/get'
CLOUD_REGISTER_URL = 'https://ytpcloudws.cctv.cn/cloudps/wssapi/device/v2/register'
LIVE_V1_01_URL = 'https://ytpaddr.cctv.cn/gsnw/api/live/v1/01'
LIVE_V1_02_URL = 'https://ytpaddr.cctv.cn/gsnw/api/live/v1/02'
VDN_GETSTREAM_URL = 'https://ytpvdn.cctv.cn/cctvmobileinf/rest/cctv/videoliveUrl/getstream'
REPORT_SINGLE_URL = 'https://ytpdata.cctv.cn/das/app/data/message/single'
DEFAULT_LIVE_USER_ID = 'BAEBFF2B-C516-4F34-ABC0-A824A6461CBD'
DEFAULT_DEVICE_NAME = '央视频电视投屏助手'
VDN_APP_NAME = '央视频电视投屏助手'
REPORT_APP_KEY = '1178c84d-4818-44ff-b415-02106e87e144'
DEFAULT_ACCEPT_LANGUAGE = 'zh-CN,zh;q=0.8'

UHD_LIVE_IDS = {
    'cctv4k': 'Live1767871224782105',
    'cctv8k': 'Live1688400593818102',
    'cctv164k': 'Live1704966749996185',
}
UHD_CHANNELS = set(UHD_LIVE_IDS)
UHD_ENTRY_TTL = 50.0        # VDN 地址主动重取周期 (秒)
UHD_PLAYLIST_INTERVAL = 4.0  # UHD 清单刷新最小间隔 (秒)
UHD_COOLDOWN = 20.0         # 失败后多久再试 4K/8K (短冷却, 不让人干等)
UHD_SESSION_TTL = 7200.0    # 单设备会话最长复用时间
UHD_HEARTBEAT_INTERVAL = 30.0
UHD_MAX_ROTATE_PER_DAY = 5
UHD_ROTATE_MIN_GAP = 300.0
UHD_API_MIN_GAP = 0.35      # 央视频 API 全局最小间隔, 防风控
UHD_DEVICE_CACHE_KEY = 'ysp_uhd_device_v1'

# ---------------------------------------------------------------- AES-256-GCM

_SBOX = (99, 124, 119, 123, 242, 107, 111, 197, 48, 1, 103, 43, 254, 215, 171, 118,
         202, 130, 201, 125, 250, 89, 71, 240, 173, 212, 162, 175, 156, 164, 114, 192,
         183, 253, 147, 38, 54, 63, 247, 204, 52, 165, 229, 241, 113, 216, 49, 21, 4,
         199, 35, 195, 24, 150, 5, 154, 7, 18, 128, 226, 235, 39, 178, 117, 9, 131, 44,
         26, 27, 110, 90, 160, 82, 59, 214, 179, 41, 227, 47, 132, 83, 209, 0, 237, 32,
         252, 177, 91, 106, 203, 190, 57, 74, 76, 88, 207, 208, 239, 170, 251, 67, 77,
         51, 133, 69, 249, 2, 127, 80, 60, 159, 168, 81, 163, 64, 143, 146, 157, 56,
         245, 188, 182, 218, 33, 16, 255, 243, 210, 205, 12, 19, 236, 95, 151, 68, 23,
         196, 167, 126, 61, 100, 93, 25, 115, 96, 129, 79, 220, 34, 42, 144, 136, 70,
         238, 184, 20, 222, 94, 11, 219, 224, 50, 58, 10, 73, 6, 36, 92, 194, 211, 172,
         98, 145, 149, 228, 121, 231, 200, 55, 109, 141, 213, 78, 169, 108, 86, 244,
         234, 101, 122, 174, 8, 186, 120, 37, 46, 28, 166, 180, 198, 232, 221, 116, 31,
         75, 189, 139, 138, 112, 62, 181, 102, 72, 3, 246, 14, 97, 53, 87, 185, 134,
         193, 29, 158, 225, 248, 152, 17, 105, 217, 142, 148, 155, 30, 135, 233, 206,
         85, 40, 223, 140, 161, 137, 13, 191, 230, 66, 104, 65, 153, 45, 15, 176, 84,
         187, 22)
_RCON = (1, 2, 4, 8, 16, 32, 64, 128, 27, 54)


def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _aes256_key_schedule(key):
    if len(key) != 32:
        raise ValueError('AES-256 key must be 32 bytes')
    w = [int.from_bytes(key[i:i + 4], 'big') for i in range(0, 32, 4)]
    for i in range(8, 60):
        temp = w[i - 1]
        if i % 8 == 0:
            temp = (_SBOX[(temp >> 16) & 255] << 24 | _SBOX[(temp >> 8) & 255] << 16 |
                    _SBOX[temp & 255] << 8 | _SBOX[(temp >> 24) & 255])
            temp ^= _RCON[i // 8 - 1] << 24
        elif i % 8 == 4:
            temp = (_SBOX[(temp >> 24) & 255] << 24 | _SBOX[(temp >> 16) & 255] << 16 |
                    _SBOX[(temp >> 8) & 255] << 8 | _SBOX[temp & 255])
        w.append(w[i - 8] ^ temp)
    return [b''.join(word.to_bytes(4, 'big') for word in w[i:i + 4]) for i in range(0, 60, 4)]


def _aes_add_round_key(state, rk):
    for i in range(16):
        state[i] ^= rk[i]


def _aes_sub_bytes(state):
    for i in range(16):
        state[i] = _SBOX[state[i]]


def _aes_shift_rows(s):
    s[1], s[5], s[9], s[13] = s[5], s[9], s[13], s[1]
    s[2], s[6], s[10], s[14] = s[10], s[14], s[2], s[6]
    s[3], s[7], s[11], s[15] = s[15], s[3], s[7], s[11]


def _aes_mix_columns(s):
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
        s[4 * c] = _xtime(a0) ^ (_xtime(a1) ^ a1) ^ a2 ^ a3
        s[4 * c + 1] = a0 ^ _xtime(a1) ^ (_xtime(a2) ^ a2) ^ a3
        s[4 * c + 2] = a0 ^ a1 ^ _xtime(a2) ^ (_xtime(a3) ^ a3)
        s[4 * c + 3] = _xtime(a0) ^ a0 ^ a1 ^ a2 ^ _xtime(a3)


def _aes256_encrypt_block_rk(rk, block):
    s = bytearray(block)
    _aes_add_round_key(s, rk[0])
    for rnd in range(1, 14):
        _aes_sub_bytes(s)
        _aes_shift_rows(s)
        _aes_mix_columns(s)
        _aes_add_round_key(s, rk[rnd])
    _aes_sub_bytes(s)
    _aes_shift_rows(s)
    _aes_add_round_key(s, rk[14])
    return bytes(s)


def _gf_mult(x, y):
    r = 0xe1000000000000000000000000000000
    z = 0
    v = y
    for _ in range(128):
        if x & (1 << 127):
            z ^= v
        if v & 1:
            v = (v >> 1) ^ r
        else:
            v >>= 1
        x = (x << 1) & ((1 << 128) - 1)
    return z


def _ghash(h, aad, ct):
    x = 0

    def blocks(data):
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            if len(blk) < 16:
                blk = blk + b'\x00' * (16 - len(blk))
            yield int.from_bytes(blk, 'big')

    for b in blocks(aad):
        x = _gf_mult(x ^ b, h)
    for b in blocks(ct):
        x = _gf_mult(x ^ b, h)
    lens = (len(aad) * 8 << 64) | (len(ct) * 8)
    x = _gf_mult(x ^ lens, h)
    return x


def _inc32(block):
    ctr = int.from_bytes(block[12:], 'big')
    return block[:12] + ((ctr + 1) & 0xffffffff).to_bytes(4, 'big')


def _gctr_rk(rk, icb, data):
    out = bytearray()
    cb = icb
    for i in range(0, len(data), 16):
        ks = _aes256_encrypt_block_rk(rk, cb)
        chunk = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(chunk, ks))
        cb = _inc32(cb)
    return bytes(out)


def _aes_gcm_encrypt(key, nonce, plaintext, aad=b''):
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError('AES-GCM needs 32-byte key and 12-byte nonce')
    rk = _aes256_key_schedule(key)
    h = int.from_bytes(_aes256_encrypt_block_rk(rk, b'\x00' * 16), 'big')
    j0 = nonce + b'\x00\x00\x00\x01'
    ct = _gctr_rk(rk, _inc32(j0), plaintext)
    s = _ghash(h, aad, ct).to_bytes(16, 'big')
    tag = bytes(a ^ b for a, b in zip(_aes256_encrypt_block_rk(rk, j0), s))
    return ct + tag


def _aes_gcm_decrypt(key, nonce, ct_and_tag, aad=b''):
    if len(ct_and_tag) < 16:
        raise ValueError('AES-GCM payload too short')
    ct, tag = ct_and_tag[:-16], ct_and_tag[-16:]
    rk = _aes256_key_schedule(key)
    h = int.from_bytes(_aes256_encrypt_block_rk(rk, b'\x00' * 16), 'big')
    j0 = nonce + b'\x00\x00\x00\x01'
    s = _ghash(h, aad, ct).to_bytes(16, 'big')
    expect = bytes(a ^ b for a, b in zip(_aes256_encrypt_block_rk(rk, j0), s))
    if not hmac.compare_digest(tag, expect):
        raise ValueError('AES-GCM decrypt failed')
    return _gctr_rk(rk, _inc32(j0), ct)


def _normalize_aes_key(value):
    raw = value.encode('utf-8') if isinstance(value, str) else bytes(value)
    return (raw + b'\x00' * 32)[:32]


def _aes_gcm_decrypt_b64(value, key):
    raw = base64.b64decode(value, validate=True)
    if len(raw) <= 12:
        raise ValueError('AES-GCM payload too short')
    return _aes_gcm_decrypt(_normalize_aes_key(key), raw[:12], raw[12:]).decode('utf-8')


def _aes_gcm_encrypt_b64(value, key):
    nonce = secrets.token_bytes(12)
    enc = _aes_gcm_encrypt(_normalize_aes_key(key), nonce, value.encode('utf-8'))
    return base64.b64encode(nonce + enc).decode('ascii')


# ---------------------------------------------------------------- RSA-OAEP

def _mgf1_sha256(seed, length):
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(seed + counter.to_bytes(4, 'big')).digest()
        counter += 1
    return bytes(out[:length])


def _oaep_encode_sha256(message, k, seed):
    hlen = 32
    if len(message) > k - 2 * hlen - 2:
        raise ValueError('OAEP message too long')
    lhash = hashlib.sha256(b'').digest()
    ps = b'\x00' * (k - len(message) - 2 * hlen - 2)
    db = lhash + ps + b'\x01' + message
    db_mask = _mgf1_sha256(seed, k - hlen - 1)
    masked_db = bytes(a ^ b for a, b in zip(db, db_mask))
    seed_mask = _mgf1_sha256(masked_db, hlen)
    masked_seed = bytes(a ^ b for a, b in zip(seed, seed_mask))
    return b'\x00' + masked_seed + masked_db


def _der_read_len(der, pos):
    first = der[pos]
    pos += 1
    if first & 0x80 == 0:
        return first, pos
    n = first & 0x7f
    return int.from_bytes(der[pos:pos + n], 'big'), pos + n


def _der_read_tlv(der, pos):
    if der[pos] != 0x30:
        raise ValueError('expected DER SEQUENCE')
    pos += 1
    ln, pos = _der_read_len(der, pos)
    end = pos + ln
    items = []
    while pos < end:
        tag = der[pos]
        pos += 1
        ln2, pos = _der_read_len(der, pos)
        items.append((tag, der[pos:pos + ln2]))
        pos += ln2
    return items


def _parse_spki_rsa_pubkey(der):
    outer = _der_read_tlv(der, 0)
    bitstring = outer[1][1]
    if bitstring[0] != 0:
        raise ValueError('bad RSA bit string')
    inner = _der_read_tlv(bitstring[1:], 0)
    n = int.from_bytes(inner[0][1], 'big')
    e = int.from_bytes(inner[1][1], 'big')
    return n, e


def _rsa_oaep_sha256_encrypt(der, message, seed):
    n, e = _parse_spki_rsa_pubkey(der)
    k = (n.bit_length() + 7) // 8
    em = _oaep_encode_sha256(message, k, seed)
    c = pow(int.from_bytes(em, 'big'), e, n)
    return c.to_bytes(k, 'big')


def _rsa_encrypt_device_id(device_id):
    der = base64.b64decode(RSA_PUBLIC_KEY_B64, validate=True)
    n, e = _parse_spki_rsa_pubkey(der)
    k = (n.bit_length() + 7) // 8
    hlen = 32
    chunk_size = k - 2 * hlen - 2
    out = bytearray()
    data = device_id.encode('utf-8')
    for i in range(0, len(data), chunk_size):
        out += _rsa_oaep_sha256_encrypt(der, data[i:i + chunk_size], secrets.token_bytes(hlen))
    return base64.b64encode(bytes(out)).decode('ascii')


# ---------------------------------------------------------------- 设备身份

def _sha256_hex(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _md5_hex(value):
    return hashlib.md5(value.encode('utf-8')).hexdigest()


def _sha1_upper(value):
    return hashlib.sha1(value.encode('utf-8')).hexdigest().upper()


def _now_ms():
    return int(time.time() * 1000)


def _native_day0_ms(now_s):
    return 86400000 * ((now_s + 28800) // 86400) - 28800000


def _compute_fingerprint(x_uid, now_ms):
    day0_ms = _native_day0_ms(now_ms // 1000)
    first = _sha256_hex('%s%s%s%s' % (AK, x_uid, now_ms, day0_ms))
    return _sha256_hex(first), now_ms, day0_ms


def _java_string_hashcode(value):
    h = 0
    for ch in value:
        h = (h * 31 + ord(ch)) & 0xffffffff
    return h - 4294967296 if h & 0x80000000 else h


def _java_uuid_from_hashes(msb_hash, lsb_hash):
    msb = msb_hash & 0xffffffffffffffff
    lsb = lsb_hash & 0xffffffffffffffff
    return '%032x' % ((msb << 64) | lsb)


def _compute_x_uid(profile):
    build_identity_str = ('1698' + profile['hardware'] + profile['board'] + profile['brand'] +
                          profile['device'] + profile['manufacturer'] + profile['model'] +
                          profile['product'] + profile['tags'] + profile['build_type'] +
                          profile['user'] + profile['resolution'] + profile['mac'])
    uuid_part = _java_uuid_from_hashes(_java_string_hashcode(build_identity_str),
                                       _java_string_hashcode(profile['model']))
    return _sha1_upper('%s|%s' % (profile['android_id'], uuid_part))


def _sanitize_id(value):
    out = []
    last_us = False
    for ch in str(value):
        if ch.isascii() and ch.isalnum():
            out.append(ch.lower())
            last_us = False
        elif not last_us:
            out.append('_')
            last_us = True
    return ''.join(out).strip('_')


def _resolution_from_screen(screen_param):
    parts = str(screen_param).split('-')
    if len(parts) >= 2 and parts[0] and parts[1]:
        return '%s*%s' % (parts[0], parts[1])
    return '3840*2160'


def _random_mac():
    raw = bytearray(secrets.token_bytes(6))
    raw[0] = (raw[0] | 2) & 0xfe
    return ':'.join('%02x' % b for b in raw)


_UHD_DEVICE_TEMPLATES = [
    {'brand': 'Sony', 'manufacturer': 'Sony', 'model': 'XR-85Z9K', 'report_model': 'XR85Z9K',
     'hardware': 'mt5895', 'board': 'mt5895', 'version_id': 'SONYTV.2022.XR_85Z9K',
     'screen_param': '7680-4320-280', 'cast_model': 'XR-85Z9K'},
    {'brand': 'Samsung', 'manufacturer': 'Samsung', 'model': 'QA85QN900C',
     'report_model': 'QA85QN900C', 'hardware': 's5e9935', 'board': 'neo8k',
     'version_id': 'SAMSUNGTV.2023.QN900C', 'screen_param': '7680-4320-280',
     'cast_model': 'QA85QN900C'},
    {'brand': 'LG', 'manufacturer': 'LGE', 'model': 'OLED88Z3PCA', 'report_model': 'OLED88Z3PCA',
     'hardware': 'alpha9gen6', 'board': 'lg8k', 'version_id': 'LGTV.2023.OLED88Z3',
     'screen_param': '7680-4320-320', 'cast_model': 'OLED88Z3PCA'},
    {'brand': 'TCL', 'manufacturer': 'TCL', 'model': '85X925PRO', 'report_model': '85X925PRO',
     'hardware': 'mt9615', 'board': 'tcl8k', 'version_id': 'TCLTV.2021.X925PRO',
     'screen_param': '7680-4320-280', 'cast_model': '85X925 PRO'},
]


def _new_device_state():
    tpl = random.choice(_UHD_DEVICE_TEMPLATES)
    brand_id = _sanitize_id(tpl['brand'])
    model_id = _sanitize_id(tpl['model'])
    device = '%s_%s' % (brand_id, model_id)
    product = device
    profile = {
        'android_id': secrets.token_hex(8),
        'mac': _random_mac(),
        'hardware': tpl['hardware'],
        'board': tpl['board'],
        'brand': tpl['brand'],
        'device': device,
        'manufacturer': tpl['manufacturer'],
        'model': tpl['model'],
        'product': product,
        'tags': 'release-keys',
        'build_type': 'user',
        'user': 'build',
        'resolution': _resolution_from_screen(tpl['screen_param']),
        'display': '%s-user 13 %s 2024 release-keys' % (tpl['model'], tpl['version_id']),
        'version_id': tpl['version_id'],
        'host': '%s-tv-build' % brand_id,
        'fingerprint': '%s/%s/%s:13/%s/2024:user/release-keys' % (
            tpl['manufacturer'], product, device, tpl['version_id']),
        'report_model': tpl['report_model'],
    }
    return {
        'schema_version': 1,
        'profile_source': 'spider_pool.' + tpl['model'],
        'profile': profile,
        'screen_param': tpl['screen_param'],
        'cast_model': tpl['cast_model'],
        'x_uid': _compute_x_uid(profile),
        'cloud_guid': '',
        'registered_at': 0.0,
        'updated_at': time.time(),
    }


def _valid_device_state(state):
    if not isinstance(state, dict):
        return False
    profile = state.get('profile')
    if not isinstance(profile, dict):
        return False
    for key in ('android_id', 'mac', 'hardware', 'board', 'brand', 'device', 'manufacturer',
                'model', 'product', 'tags', 'build_type', 'user', 'resolution', 'display',
                'version_id', 'host', 'fingerprint', 'report_model'):
        if not isinstance(profile.get(key), str):
            return False
    if len(profile.get('android_id', '')) != 16 or not profile.get('mac'):
        return False
    state['x_uid'] = _compute_x_uid(profile)
    if not state.get('screen_param'):
        state['screen_param'] = '7680-4320-280'
    if not state.get('cast_model'):
        state['cast_model'] = profile.get('model', '')
    return True


_CACHE_GET = None
_CACHE_SET = None
_UHD_DEVICE_LOCK = threading.Lock()
_UHD_DEVICE_STATE = None


def _set_cache_backend(getter, setter):
    global _CACHE_GET, _CACHE_SET
    _CACHE_GET = getter
    _CACHE_SET = setter


def _device_state_paths():
    base = ''
    try:
        base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = ''
    home = os.path.expanduser('~')
    import tempfile
    paths = []
    if base:
        paths.append(os.path.join(base, '.ysp_uhd_device.json'))
    paths.append(os.path.join(home, '.ysp_uhd_device.json'))
    paths.append(os.path.join(tempfile.gettempdir(), 'ysp_uhd_device.json'))
    return paths


def _load_device_state():
    global _UHD_DEVICE_STATE
    with _UHD_DEVICE_LOCK:
        if _UHD_DEVICE_STATE is not None:
            return _UHD_DEVICE_STATE
        text = ''
        if _CACHE_GET is not None:
            try:
                text = _CACHE_GET(UHD_DEVICE_CACHE_KEY) or ''
            except Exception:
                text = ''
        if text:
            try:
                state = json.loads(text)
                if _valid_device_state(state):
                    _UHD_DEVICE_STATE = state
                    return state
            except Exception:
                pass
        for path in _device_state_paths():
            try:
                with open(path, encoding='utf-8') as f:
                    state = json.load(f)
                if _valid_device_state(state):
                    _UHD_DEVICE_STATE = state
                    _log('UHD 设备状态已从文件加载: %s' % path)
                    return state
            except Exception:
                continue
        state = _new_device_state()
        _UHD_DEVICE_STATE = state
        _persist_device_state(state)
        _log('UHD 设备身份已生成: %s' % state['profile']['model'])
        return state


def _persist_device_state(state):
    text = json.dumps(state, separators=(',', ':'), ensure_ascii=False, sort_keys=True)
    if _CACHE_SET is not None:
        try:
            _CACHE_SET(UHD_DEVICE_CACHE_KEY, text)
        except Exception:
            pass
    for path in _device_state_paths():
        try:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                f.write(text)
            os.replace(tmp, path)
            return
        except Exception:
            try:
                if os.path.exists(path + '.tmp'):
                    os.remove(path + '.tmp')
            except Exception:
                pass
            continue


def _save_device_state(state):
    state['updated_at'] = time.time()
    _persist_device_state(state)


def _identity_headers(profile, x_uid, x_fingerprint, version='1.4.1', app_channel='dangbei'):
    return {
        'Accept': 'application/json',
        'Accept-Language': DEFAULT_ACCEPT_LANGUAGE,
        'Referer': 'api.cctv.cn',
        'User-Agent': 'cctv_app_tv',
        'UID': profile['android_id'],
        'appChannel': app_channel,
        'X-Uid': x_uid,
        'X-Fingerprint': x_fingerprint,
        'X-Version': version,
        'Content-Type': 'application/json; charset=utf-8',
        'Connection': 'Keep-Alive',
        'Accept-Encoding': 'gzip',
        'Cache-Control': 'no-cache',
    }


def _fresh_headers(template, content_type, accept=None, force_ts=None):
    headers = {}
    if accept is not None:
        headers['Accept'] = accept
    req_ts = force_ts if force_ts is not None else _now_ms()
    headers['X-Timestamp'] = str(req_ts)
    headers['X-Nonce'] = str(uuid.uuid4())
    for key in ('Accept-Language', 'Referer', 'User-Agent', 'UID', 'appChannel',
                'X-Uid', 'X-Fingerprint', 'X-Version'):
        if key in template:
            headers[key] = template[key]
    if content_type:
        headers['Content-Type'] = content_type
    for key in ('Connection', 'Accept-Encoding', 'Cache-Control'):
        if key in template:
            headers[key] = template[key]
    return headers


def _cut(value, limit):
    return str(value)[:limit] if limit >= 0 else str(value)


def _report_common(profile, x_uid, app_channel, version, data_time_ms):
    model = profile.get('report_model') or profile['model'].replace(profile['manufacturer'], '').replace(' ', '')
    return {
        'cctv_id': _cut(x_uid, 64), 'device_id': _cut(profile['android_id'], 64),
        'idfa': '', 'idfv': '', 'user_id': '', 'app_key': _cut(REPORT_APP_KEY, 64),
        'imei': '', 'android_id': _cut(profile['android_id'], 64),
        'mac': _cut(profile['mac'], 64), 'device_builder_type': _cut(profile['build_type'], 64),
        'device_hardware': _cut(profile['hardware'], 64), 'device_board': _cut(profile['board'], 64),
        'device_brand': _cut(profile['brand'], 64), 'device_params': _cut(profile['device'], 64),
        'device_display': _cut(profile['display'], 64),
        'device_version_id': _cut(profile['version_id'], 64),
        'device_host': _cut(profile['host'], 128), 'device_product': _cut(profile['product'], 64),
        'device_tags': _cut(profile['tags'], 64), 'device_user': _cut(profile['user'], 30),
        'device_fingerprint': _cut(profile['fingerprint'], 128),
        'device_manufacturer': _cut(profile['manufacturer'], 64),
        'device_model': _cut(model, 50), 'device_resolution': _cut(profile['resolution'], 20),
        'system_type': 'Android', 'device_type': 'TV', 'app_language': 'CHINESE',
        'app_version': _cut(version, 30), 'sdk_version': '', 'os_version': '13',
        'app_channel': _cut(app_channel, 50), 'data_time': _cut(data_time_ms, 13),
    }


# ---------------------------------------------------------------- HTTP / API

class _UhdAuthError(RuntimeError):
    pass


_API_GATE_LOCK = threading.Lock()
_API_GATE_LAST = 0.0


def _api_gate():
    global _API_GATE_LAST
    with _API_GATE_LOCK:
        wait = _API_GATE_LAST + UHD_API_MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _API_GATE_LAST = time.time()


def _is_api_host(url):
    try:
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
    except Exception:
        return False
    return host in ('ytpaddr.cctv.cn', 'ytpcloudws.cctv.cn', 'ytpvdn.cctv.cn', 'ytpdata.cctv.cn')


def _http_raw(method, url, headers=None, data=None, timeout=15):
    if _is_api_host(url):
        _api_gate()
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        try:
            req.add_header(k, v)
        except Exception:
            pass
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status = r.status
            hdrs = {k.lower(): v for k, v in r.headers.items()}
            body = r.read()
            final_url = r.geturl()
    except urllib.error.HTTPError as e:
        status = e.code
        hdrs = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        try:
            body = e.read()
        except Exception:
            body = b''
        final_url = e.geturl() if hasattr(e, 'geturl') else url
    except Exception as e:
        raise RuntimeError('%s: %s' % (type(e).__name__, e))
    if 'gzip' in hdrs.get('content-encoding', '').lower():
        try:
            body = gzip.decompress(body)
        except Exception:
            pass
    return status, hdrs, body, final_url


def _json_value(raw):
    try:
        return json.loads(raw.decode('utf-8', 'replace'))
    except Exception:
        return None


def _post_json(url, headers, body, timeout=15):
    data = json.dumps(body, separators=(',', ':'), ensure_ascii=False, sort_keys=True).encode('utf-8')
    return _http_raw('POST', url, headers, data, timeout)


def _post_form(url, headers, pairs, timeout=15):
    data = urllib.parse.urlencode(pairs).encode('utf-8')
    return _http_raw('POST', url, headers, data, timeout)


def _parse_result_code(value):
    if isinstance(value, dict):
        for key in ('result', 'code', 'errCode', 'errcode', 'ret'):
            if key in value:
                raw = value[key]
                if isinstance(raw, bool):
                    continue
                if isinstance(raw, int):
                    return raw
                if isinstance(raw, str):
                    try:
                        return int(raw)
                    except ValueError:
                        pass
        for key in ('data', 'error', 'response'):
            if key in value:
                found = _parse_result_code(value[key])
                if found is not None:
                    return found
    return None


def _extract_guid(value):
    if isinstance(value, dict):
        data = value.get('data')
        if isinstance(data, dict):
            guid = data.get('guid')
            if isinstance(guid, str):
                return guid
    return ''


def _app_start(profile, identity):
    headers = identity['headers']
    x_uid = identity['x_uid']
    last = ''
    for attempt in (1, 2):
        if attempt > 1:
            time.sleep(1)
        token_time = _now_ms()
        xfp, ts, _day0 = _compute_fingerprint(x_uid, token_time)
        headers['X-Fingerprint'] = xfp
        body = {'key': 'app_start_d1',
                'value': _report_common(profile, x_uid, 'dangbei', '1.4.1', _now_ms())}
        payload = json.dumps(body, separators=(',', ':'), ensure_ascii=False,
                             sort_keys=True).replace('/', '\\/').encode('utf-8')
        h = _fresh_headers(headers, 'application/json', 'application/json', ts)
        h['UID'] = ''
        status, _hdrs, raw, _final = _http_raw('POST', APP_START_URL, h, payload, 15)
        if 200 <= status < 300:
            value = _json_value(raw)
            data = value.get('data') if isinstance(value, dict) else None
            encrypted = ''
            if isinstance(data, dict):
                key_val = data.get('key', data)
                encrypted = key_val if isinstance(key_val, str) else ''
            elif isinstance(data, str):
                encrypted = data
            if encrypted:
                try:
                    return _aes_gcm_decrypt_b64(encrypted, xfp[:32])
                except Exception as e:
                    last = 'app/start decrypt: %s' % e
                    continue
            last = 'app/start empty encrypted key'
        else:
            last = 'app/start HTTP %s: %s' % (status, raw[:160])
            if status in (401, 403):
                raise _UhdAuthError(last)
    raise _UhdAuthError(last or 'app/start failed')


def _cloud_register(identity):
    body = {'device_name': DEFAULT_DEVICE_NAME,
            'device_id': _rsa_encrypt_device_id(identity['x_uid'])}
    headers = _fresh_headers(identity['headers'], 'application/json', 'application/json', None)
    status, _hdrs, raw, _final = _post_json(CLOUD_GET_URL, headers, body, 15)
    value = _json_value(raw)
    result = _parse_result_code(value)
    if 200 <= status < 300 and result == 0:
        return _extract_guid(value)
    if result not in (2, 601):
        return ''
    last_result = None
    guid = ''
    for _ in range(2):
        headers = _fresh_headers(identity['headers'], 'application/json', 'application/json', None)
        status, _hdrs, raw, _final = _post_json(CLOUD_REGISTER_URL, headers, body, 15)
        value = _json_value(raw)
        last_result = _parse_result_code(value)
        guid = _extract_guid(value)
        if guid or last_result != 695:
            break
    if guid:
        return guid
    if last_result in (0, 2, 694):
        headers = _fresh_headers(identity['headers'], 'application/json', 'application/json', None)
        _status, _hdrs, raw, _final = _post_json(CLOUD_GET_URL, headers, body, 15)
        return _extract_guid(_json_value(raw))
    return ''


def _heartbeat(session):
    deep = session['device_state']
    identity = session['identity']
    value = _report_common(deep['profile'], identity['x_uid'], 'dangbei', '1.4.1', _now_ms())
    value['network_type'] = 'WiFi'
    value['guid'] = session['cloud_guid']
    value['other'] = ''
    body = {'key': 'app_heartbeat', 'value': value}
    headers = _fresh_headers(identity['headers'], 'application/json', 'application/json', None)
    status, _hdrs, raw, _final = _post_json(REPORT_SINGLE_URL, headers, body, 15)
    if status in (401, 403):
        raise _UhdAuthError('heartbeat HTTP %s' % status)
    return status


def _live_v1_01(session, live_id):
    body = {'screenParam': session['device_state']['screen_param'], 'rate': '',
            'systemType': 'ios', 'model': session['device_state']['cast_model'],
            'id': live_id, 'userId': DEFAULT_LIVE_USER_ID, 'clientSign': 'cctvVideo',
            'deviceId': {'serial': '', 'imei': '', 'android_id': ''}}
    headers = _fresh_headers(session['identity']['headers'], 'application/json',
                             'application/json', None)
    status, _hdrs, raw, _final = _post_json(LIVE_V1_01_URL, headers, body, 15)
    if status in (400, 401, 403):
        raise _UhdAuthError('live/v1/01 HTTP %s: %s' % (status, raw[:160]))
    if not 200 <= status < 300:
        raise RuntimeError('live/v1/01 HTTP %s' % status)
    value = _json_value(raw)
    videos = None
    if isinstance(value, dict):
        data = value.get('data')
        if isinstance(data, dict):
            videos = data.get('videoList') or data.get('videos')
    if not isinstance(videos, list) or not videos:
        raise RuntimeError('live/v1/01 missing videos')
    candidates = []
    for item in videos:
        if not isinstance(item, dict):
            continue
        url = item.get('url')
        if not isinstance(url, str) or not url:
            continue
        rate = str(item.get('rate') or '')
        score = 0
        m = re.match(r'^(\d+)p$', rate)
        if m:
            score = int(m.group(1))
        candidates.append((score, item))
    if not candidates:
        raise RuntimeError('live/v1/01 no usable URL')
    # 与 ysp-live 一致: 优先 36p (实测最稳的 4K 36M 档)。
    # 部分 8K 档是 AVS3 编码, 手机/TVBox 解不了, 抢最高档只会白白回落。
    item = None
    for _score, _item in candidates:
        if str(_item.get('rate') or '') == '36p':
            item = _item
            break
    if item is None:
        candidates.sort(key=lambda x: x[0], reverse=True)
        item = candidates[0][1]
    raw_url = item.get('url', '')
    if raw_url.startswith('http://') or raw_url.startswith('https://'):
        live_url = raw_url
    else:
        live_url = _aes_gcm_decrypt_b64(raw_url, session['session_key'])
    rate = item.get('rate')
    rate_name = item.get('rateName')
    return (live_url, rate if isinstance(rate, str) else '',
            rate_name if isinstance(rate_name, str) else '')


def _live_v1_02(session):
    headers = _fresh_headers(session['identity']['headers'], 'application/json',
                             'application/json', None)
    body = {'guid': _aes_gcm_encrypt_b64('', session['session_key'])}
    status, _hdrs, raw, _final = _post_json(LIVE_V1_02_URL, headers, body, 15)
    if status in (400, 401, 403):
        raise _UhdAuthError('live/v1/02 HTTP %s: %s' % (status, raw[:160]))
    if not 200 <= status < 300:
        raise RuntimeError('live/v1/02 HTTP %s' % status)
    value = _json_value(raw)
    encrypted = None
    if isinstance(value, dict):
        data = value.get('data')
        if isinstance(data, dict):
            for key in ('appSecret', 'app_secret'):
                v = data.get(key)
                if isinstance(v, str):
                    encrypted = v
                    break
        if encrypted is None and isinstance(data, str):
            encrypted = data
    if encrypted is None:
        raise RuntimeError('live/v1/02 missing appSecret')
    return _aes_gcm_decrypt_b64(encrypted, session['session_key'])


def _vdn_getstream(session, live_url, app_secret):
    random_str = '%08x-0000-%04x-0000-00000000%04x' % (
        secrets.randbits(32), secrets.randbits(32) & 0xffff, secrets.randbits(32) & 0xffff)
    app_sign = _md5_hex('%s%s%s' % (AK, app_secret, random_str))
    headers = _fresh_headers(session['identity']['headers'],
                             'application/x-www-form-urlencoded', None, None)
    headers['APPID'] = AK
    headers['APPSIGN'] = app_sign
    headers['APPRANDOMSTR'] = random_str
    appcommon = json.dumps({'adid': '', 'av': '1.4.1', 'an': VDN_APP_NAME, 'ap': 'cctv_app_tv'},
                           separators=(',', ':'), ensure_ascii=False, sort_keys=True)
    status, _hdrs, raw, _final = _post_form(
        VDN_GETSTREAM_URL, headers, [('appcommon', appcommon), ('url', live_url)], 15)
    if status in (400, 401, 403):
        raise _UhdAuthError('VDN HTTP %s: %s' % (status, raw[:160]))
    if not 200 <= status < 300:
        raise RuntimeError('VDN HTTP %s' % status)
    value = _json_value(raw)
    if isinstance(value, dict):
        succeed = value.get('succeed')
        succeed_str = succeed.strip('"') if isinstance(succeed, str) else str(succeed)
        if succeed_str == '1':
            url = value.get('url')
            if isinstance(url, str) and url:
                return url, app_sign, random_str
    raise RuntimeError('VDN did not return URL: %s' % raw[:200])


_UHD_SESSION_LOCK = threading.RLock()
_UHD_SESSION = None
_UHD_HB_STARTED = False
_UHD_ROTATE_DAY = ''
_UHD_ROTATE_COUNT = 0
_UHD_LAST_ROTATE = 0.0


def _rotate_device(reason):
    global _UHD_DEVICE_STATE, _UHD_ROTATE_DAY, _UHD_ROTATE_COUNT, _UHD_LAST_ROTATE
    now = time.time()
    day = time.strftime('%Y%m%d')
    with _UHD_DEVICE_LOCK:
        if day != _UHD_ROTATE_DAY:
            _UHD_ROTATE_DAY = day
            _UHD_ROTATE_COUNT = 0
        if _UHD_ROTATE_COUNT >= UHD_MAX_ROTATE_PER_DAY:
            return False
        if now - _UHD_LAST_ROTATE < UHD_ROTATE_MIN_GAP:
            return False
        _UHD_ROTATE_COUNT += 1
        _UHD_LAST_ROTATE = now
        _UHD_DEVICE_STATE = _new_device_state()
        _persist_device_state(_UHD_DEVICE_STATE)
    _log('UHD 设备身份轮换 #%d (%s)' % (_UHD_ROTATE_COUNT, reason[:80]))
    return True


def _bootstrap_session():
    state = _load_device_state()
    profile = state['profile']
    identity = {'x_uid': state['x_uid'], 'headers': {}}
    first_ms = _now_ms()
    xfp, _ts, _day0 = _compute_fingerprint(identity['x_uid'], first_ms)
    identity['headers'] = _identity_headers(profile, identity['x_uid'], xfp)
    session_key = _app_start(profile, identity)
    cloud_guid = _cloud_register(identity)
    if not cloud_guid:
        raise _UhdAuthError('cloud registration failed: empty guid')
    now = time.time()
    state['cloud_guid'] = cloud_guid
    if not state.get('registered_at'):
        state['registered_at'] = now
    _save_device_state(state)
    session = {
        'device_state': state,
        'identity': identity,
        'session_key': session_key,
        'cloud_guid': cloud_guid,
        'created_at': now,
        'last_heartbeat': 0.0,
    }
    try:
        _heartbeat(session)
        session['last_heartbeat'] = time.time()
    except Exception as e:
        _log('UHD 首次心跳失败(不影响取流): %s' % e)
    _log('UHD 会话建立成功 (%s, guid=%s)' % (profile['model'], cloud_guid[:8]))
    return session


def _ensure_session(force=False):
    global _UHD_SESSION
    now = time.time()
    with _UHD_SESSION_LOCK:
        session = _UHD_SESSION
        if session and not force and now - session['created_at'] < UHD_SESSION_TTL - 300.0:
            return session
        last_err = ''
        for attempt in (1, 2):
            try:
                session = _bootstrap_session()
                _UHD_SESSION = session
                _start_heartbeat_loop()
                return session
            except _UhdAuthError as e:
                last_err = str(e)
                if attempt == 1 and _rotate_device(last_err):
                    continue
                raise _UhdAuthError(last_err)
            except Exception as e:
                last_err = '%s: %s' % (type(e).__name__, e)
                if attempt == 1:
                    time.sleep(1)
                    continue
                raise RuntimeError(last_err)
        raise _UhdAuthError(last_err or 'UHD session failed')


def _heartbeat_loop():
    while True:
        time.sleep(UHD_HEARTBEAT_INTERVAL)
        session = _UHD_SESSION
        if not session:
            continue
        try:
            if time.time() - session['created_at'] > UHD_SESSION_TTL - 300.0:
                _ensure_session(force=True)
                continue
            if time.time() - session.get('last_heartbeat', 0) < UHD_HEARTBEAT_INTERVAL - 5:
                continue
            _heartbeat(session)
            session['last_heartbeat'] = time.time()
        except _UhdAuthError as e:
            _log('UHD 心跳失效, 下次取流重建会话: %s' % e)
            with _UHD_SESSION_LOCK:
                if _UHD_SESSION is session:
                    _UHD_SESSION = None
        except Exception:
            pass


def _prewarm_session():
    try:
        _ensure_session()
    except Exception as e:
        _log('UHD 会话预热失败(首次点播会重试): %s' % e)


def _start_heartbeat_loop():
    global _UHD_HB_STARTED
    if _UHD_HB_STARTED:
        return
    _UHD_HB_STARTED = True
    threading.Thread(target=_heartbeat_loop, daemon=True, name='uhd-heartbeat').start()


def _resolve_entry(ch):
    session = _ensure_session()
    live_id = UHD_LIVE_IDS.get(ch.slug)
    if not live_id:
        raise RuntimeError('unknown UHD channel %s' % ch.slug)
    try:
        live_url, rate, rate_name = _live_v1_01(session, live_id)
        app_secret = _live_v1_02(session)
        final_url, app_sign, random_str = _vdn_getstream(session, live_url, app_secret)
    except _UhdAuthError:
        global _UHD_SESSION
        with _UHD_SESSION_LOCK:
            if _UHD_SESSION is session:
                _UHD_SESSION = None
        raise
    headers = {
        'UID': session['device_state']['profile']['android_id'],
        'APPID': AK,
        'APPSIGN': app_sign,
        'APPRANDOMSTR': random_str,
        'Referer': 'api.cctv.cn',
        'User-Agent': 'cctv_app_tv',
    }
    now = time.time()
    return {
        'final_url': final_url,
        'headers': headers,
        'rate': rate,
        'rate_name': rate_name,
        'refreshed_at': now,
        'expires_at': now + UHD_ENTRY_TTL,
    }


def _fetch_uhd_playlist(url, headers, depth=0):
    req_headers = dict(headers)
    req_headers.setdefault('Accept', 'application/vnd.apple.mpegurl,application/json,*/*')
    status, _hdrs, body, final_url = _http_raw('GET', url, req_headers, None, 15)
    if status in (401, 403):
        raise _UhdAuthError('UHD playlist HTTP %s' % status)
    if not 200 <= status < 300:
        raise RuntimeError('UHD playlist HTTP %s' % status)
    text = body.decode('utf-8', 'replace')
    if '#EXTM3U' not in text:
        raise RuntimeError('UHD playlist invalid')
    if depth < 2:
        lines = text.splitlines()
        variants = []
        for i, ln in enumerate(lines):
            if not ln.strip().startswith('#EXT-X-STREAM-INF'):
                continue
            bandwidth = 0
            m = re.search(r'BANDWIDTH=(\d+)', ln)
            if m:
                bandwidth = int(m.group(1))
            pixels = 0
            m = re.search(r'RESOLUTION=(\d+)x(\d+)', ln)
            if m:
                pixels = int(m.group(1)) * int(m.group(2))
            avs = 1 if re.search(r'CODECS="[^"]*avs[23]', ln, re.I) else 0
            uri = ''
            for j in range(i + 1, len(lines)):
                s = lines[j].strip()
                if s and not s.startswith('#'):
                    uri = s
                    break
            if uri:
                variants.append((avs, pixels, bandwidth, uri))
        if variants:
            # AVS3/AVS2 档直接排除: 手机和 TVBox 都解不了; 有其它档就绝不选它。
            pool = [v for v in variants if v[0] == 0] or variants
            pool.sort(key=lambda v: (v[1], v[2]))
            return _fetch_uhd_playlist(urllib.parse.urljoin(final_url, pool[-1][3]),
                                       headers, depth + 1)
    return text, final_url


def _parse_m3u8_with_seq(text, base_url):
    segs = []
    dur = 6.0
    pdt = ''
    media_seq = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('#EXT-X-MEDIA-SEQUENCE:'):
            try:
                media_seq = int(line.split(':', 1)[1].strip())
            except ValueError:
                media_seq = None
        elif line.startswith('#EXTINF:'):
            try:
                dur = float(line[len('#EXTINF:'):].split(',')[0])
            except ValueError:
                dur = 6.0
        elif line.startswith('#EXT-X-PROGRAM-DATE-TIME:'):
            pdt = line[len('#EXT-X-PROGRAM-DATE-TIME:'):]
        elif line and not line.startswith('#'):
            segs.append((dur, pdt, urllib.parse.urljoin(base_url, line)))
            pdt = ''
    return segs, media_seq


def _strip_query(url):
    try:
        p = urllib.parse.urlsplit(url)
        return p.scheme + '://' + p.netloc + p.path
    except Exception:
        return url


def _prune_uhd_window(ch, media_seq, count):
    """UHD 清单的 MEDIA-SEQUENCE 偶尔会重置/跳变。只留下本次清单附近
       的绝对序号, 防止旧会话的 uhd:* 键和新清单混在一个窗口里。"""
    if media_seq is None:
        return
    lo = media_seq - 64
    hi = media_seq + count + 64
    with ch.lock:
        for k in list(ch.order):
            if not k.startswith('uhd:'):
                ch.order.remove(k)
                ch.segments.pop(k, None)
                continue
            try:
                idx = int(k[4:])
            except ValueError:
                continue
            if idx < lo or idx > hi:
                ch.order.remove(k)
                ch.segments.pop(k, None)


def _uhd_refresh(ch):
    now = time.time()
    if now < ch.uhd_cooldown_until:
        return False
    entry = ch.uhd_entry
    if not entry or now >= entry['expires_at']:
        entry = _resolve_entry(ch)
        ch.uhd_entry = entry
        ch.uhd_playlist_url = ''
        ch.uhd_playlist_at = 0.0
    if (now - ch.uhd_playlist_at < UHD_PLAYLIST_INTERVAL and
            ch.uhd_playlist_url and ch.window_source == 'uhd'):
        return True
    try:
        text, final_url = _fetch_uhd_playlist(entry['final_url'], entry['headers'])
    except _UhdAuthError:
        ch.uhd_entry = None
        entry = _resolve_entry(ch)
        ch.uhd_entry = entry
        text, final_url = _fetch_uhd_playlist(entry['final_url'], entry['headers'])
    segs, media_seq = _parse_m3u8_with_seq(text, final_url)
    if not segs:
        raise RuntimeError('UHD empty playlist')
    if media_seq is not None:
        keys = ['uhd:%d' % (media_seq + i) for i in range(len(segs))]
    else:
        keys = ['uhd:' + (pdt or _strip_query(url)) for _dur, pdt, url in segs]
    _append_segments(ch, segs, source='uhd', keys=keys, headers=entry['headers'])
    _prune_uhd_window(ch, media_seq, len(segs))
    ch.uhd_playlist_url = final_url
    ch.uhd_playlist_at = time.time()
    ch.uhd_last_error = ''
    ch.source = 'uhd'
    return True


def _is_uhd_auth_error(exc):
    text = str(exc).lower()
    if isinstance(exc, _UhdAuthError):
        return True
    return any(x in text for x in ('http 400', 'http 401', 'http 403', 'decrypt',
                                   'app/start', 'live/v1/01', 'live/v1/02', 'vdn',
                                   'session', 'cloud registration'))


def _fallback_1080p(ch):
    first = ch.mode if ch.mode in ('jce', 'bk') else 'jce'
    order = [first, 'bk' if first == 'jce' else 'jce']
    last_err = ''
    for mode in order:
        try:
            if mode == 'bk':
                _bk_refresh(ch)
            else:
                _jce_refresh(ch)
            ch.mode = mode
            ch.source = '1080p'
            ch.uhd_cooldown_until = time.time() + UHD_COOLDOWN
            ch.uhd_fail_count = 0
            if mode != first:
                _log('%s UHD 失败, 1080p 已切到备用链路 %s' % (ch.slug, mode))
            return True
        except Exception as e:
            last_err = '%s: %s' % (type(e).__name__, e)
            continue
    ch.uhd_last_error = last_err[:160]
    return False



# ================================================================ 频道表

CHANNELS = [
    ('cctv1', 'CCTV-1', '2024078201', '600001859', 'fhd'),
    ('cctv2', 'CCTV-2', '2024075401', '600001800', 'fhd'),
    ('cctv3', 'CCTV-3', '2024068501', '600001801', 'fhd'),
    ('cctv4', 'CCTV-4', '2029797101', '600001814', 'fhd'),
    ('cctv5', 'CCTV-5', '2024078401', '600001818', 'fhd'),
    ('cctv5p', 'CCTV-5+', '2024078001', '600001817', 'fhd'),
    ('cctv6', 'CCTV-6', '2013693901', '600108442', 'fhd'),
    ('cctv7', 'CCTV-7', '2024072001', '600004092', 'fhd'),
    ('cctv8', 'CCTV-8', '2029793001', '600001803', 'fhd'),
    ('cctv9', 'CCTV-9', '2024078601', '600004078', 'fhd'),
    ('cctv10', 'CCTV-10', '2024078701', '600001805', 'fhd'),
    ('cctv11', 'CCTV-11', '2027248701', '600001806', 'fhd'),
    ('cctv12', 'CCTV-12', '2027248801', '600001807', 'fhd'),
    ('cctv13', 'CCTV-13', '2029797201', '600001811', 'fhd'),
    ('cctv14', 'CCTV-14', '2027248901', '600001809', 'fhd'),
    ('cctv15', 'CCTV-15', '2027249001', '600001815', 'fhd'),
    ('cctv16', 'CCTV-16', '2027249101', '600098637', 'fhd'),
    ('cctv164k', 'CCTV-16 4K', '2027249301', '600099502', 'fhd'),
    ('cctv17', 'CCTV-17', '2027249401', '600001810', 'fhd'),
    ('cctv4k', 'CCTV-4K', '2029810301', '600002264', 'fhd'),
    ('cctv8k', 'CCTV-8K', '2026774101', '600156816', 'fhd'),
    ('cgtn', 'CGTN', '2024181701', '600014550', 'fhd'),
    ('cgtnfr', 'CGTN法语', '2024181801', '600084704', 'fhd'),
    ('cgtnru', 'CGTN俄语', '2024181901', '600084758', 'fhd'),
    ('cgtnar', 'CGTN阿拉伯语', '2024182001', '600084782', 'fhd'),
    ('cgtnes', 'CGTN西班牙语', '2024182101', '600084744', 'fhd'),
    ('cgtndoc', 'CGTN 纪录', '2024182301', '600084781', 'fhd'),
    ('cctvfyjc', 'CCTV 风云剧场', '2025637103', '600099658', 'shd'),
    ('cctvdyjc', 'CCTV 第一剧场', '2026874203', '600099655', 'shd'),
    ('cctvhjjc', 'CCTV 怀旧剧场', '2026874303', '600099620', 'shd'),
    ('bjws', '北京卫视', '2024052703', '600002309', 'fhd'),
    ('jsws', '江苏卫视', '2024171103', '600002521', 'fhd'),
    ('dfws', '东方卫视', '2024054503', '600002483', 'fhd'),
    ('zjws', '浙江卫视', '2024054703', '600002520', 'fhd'),
    ('hnws', '湖南卫视', '2024054803', '600002475', 'fhd'),
    ('hbws', '湖北卫视', '2024171203', '600002508', 'fhd'),
    ('gdws', '广东卫视', '2024060903', '600002485', 'fhd'),
    ('gxws', '广西卫视', '2024060703', '600002509', 'fhd'),
    ('hljws', '黑龙江卫视', '2029797003', '600002498', 'fhd'),
    ('hainanws', '海南卫视', '2024055603', '600002506', 'fhd'),
    ('cqws', '重庆卫视', '2024061103', '600002531', 'fhd'),
    ('szws', '深圳卫视', '2024061303', '600002481', 'fhd'),
    ('scws', '四川卫视', '2024061403', '600002516', 'fhd'),
    ('henanws', '河南卫视', '2029797303', '600002525', 'fhd'),
    ('dnws', '东南卫视', '2024061503', '600002484', 'fhd'),
    ('gzws', '贵州卫视', '2024061603', '600002490', 'fhd'),
    ('jxws', '江西卫视', '2024061703', '600002503', 'fhd'),
    ('lnws', '辽宁卫视', '2024171303', '600002505', 'fhd'),
    ('ahws', '安徽卫视', '2024171403', '600002532', 'fhd'),
    ('hebws', '河北卫视', '2024171503', '600002493', 'fhd'),
    ('sdws', '山东卫视', '2029787903', '600002513', 'fhd'),
    ('tjws', '天津卫视', '2019927003', '600152137', 'fhd'),
    ('jlws', '吉林卫视', '2025561503', '600190405', 'fhd'),
    ('saxws', '陕西卫视', '2029795103', '600190400', 'fhd'),
    ('nxws', '宁夏卫视', '2025608503', '600190737', 'fhd'),
    ('nmgws', '内蒙古卫视', '2025561203', '600190401', 'fhd'),
    ('ynws', '云南卫视', '2025561303', '600190402', 'fhd'),
    ('shanxiws', '山西卫视', '2025560803', '600190407', 'fhd'),
    ('gsws', '甘肃卫视', '2025561703', '600190408', 'fhd'),
    ('qhws', '青海卫视', '2025559103', '600190406', 'fhd'),
    ('xizangws', '西藏卫视', '2025558003', '600190403', 'fhd'),
    ('xjws', '新疆卫视', '2019927403', '600152138', 'fhd'),
    ('cetv1', 'CETV-1', '2022823801', '600171827', 'fhd'),
    ('guoxue', '国学频道', '2029360403', '600213139', 'fhd'),
]

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'

WINDOW = 300
REFRESH_INTERVAL = 2              # 后台刷新间隔, 越短越不容易断
IDLE_TIMEOUT = 120                # 无人观看 120s 停刷, 不再空烧 5 分钟接口
MAX_SEGS = 400                    # ★ v3.3: 120 -> 400。JCE 时移清单固定 150 段
                                  #   (2s 分片 × 300s 窗), 累积窗一旦小于清单长度, 每次刷新
                                  #   都会把清单开头(刚被逐出的旧段)当新键重新入队, 窗口几秒
                                  #   整体换血: 播放器清单里的段秒级被逐出 -> /chunk 503 硬失败,
                                  #   且队尾混入几分钟前的陈旧段冒充直播沿。>= 清单长度即无换血。
                                  #   不缓存 TS  body, 400 条索引内存占用可忽略。
PLAYLIST_WINDOW = 16              # ★ v3.2: 8 -> 16, 清单窗口加长, 播放器轮询慢时更耐冻
LOCAL_PORT_PREFERRED = 19876
LOCAL_PORT_RANGE = 50

CHANNEL_MAP = {c[0]: {'slug': c[0], 'name': c[1], 'sid': c[2], 'pid': c[3], 'defn': c[4]} for c in CHANNELS}

FORCE_BK = {'cctv11', 'cctv12', 'cctv14', 'cctv15', 'cctv16', 'cctv164k',
            'cctv17', 'cctv4k', 'cctv8k', 'cctvfyjc', 'cctvdyjc', 'cctvhjjc'}

BACKEND_CHANNELS = {
    'cctv1', 'cctv2', 'cctv3', 'cctv4', 'cctv5', 'cctv5p',
    'cctv7', 'cctv8', 'cctv9', 'cctv10', 'cctv11', 'cctv12',
    'cctv13', 'cctv14', 'cctv15', 'cctv16', 'cctv17',
    'cctv4k', 'cctv8k', 'cctv164k',
    'cgtn', 'cgtnfr', 'cgtnru', 'cgtnar', 'cgtnes', 'cgtndoc',
}

TRUE_4K_CHANNELS = {'cctv4k', 'cctv8k', 'cctv164k'}


# ================================================================ 频道 Logo
# 来源: live.fanmingming.cn 图标库 (永久免费直连)

_LOGO_BASE = "https://gitee.com/mytv-android/myTVlogo/raw/main/img/"

CHANNEL_LOGOS = {
    # ---- CCTV 央视 ----
    "cctv1":    _LOGO_BASE + "CCTV1.png",
    "cctv2":    _LOGO_BASE + "CCTV2.png",
    "cctv3":    _LOGO_BASE + "CCTV3.png",
    "cctv4":    _LOGO_BASE + "CCTV4.png",
    "cctv5":    _LOGO_BASE + "CCTV5.png",
    "cctv5p":   _LOGO_BASE + "CCTV5+.png",
    "cctv6":    _LOGO_BASE + "CCTV6.png",
    "cctv7":    _LOGO_BASE + "CCTV7.png",
    "cctv8":    _LOGO_BASE + "CCTV8.png",
    "cctv9":    _LOGO_BASE + "CCTV9.png",
    "cctv10":   _LOGO_BASE + "CCTV10.png",
    "cctv11":   _LOGO_BASE + "CCTV11.png",
    "cctv12":   _LOGO_BASE + "CCTV12.png",
    "cctv13":   _LOGO_BASE + "CCTV13.png",
    "cctv14":   _LOGO_BASE + "CCTV14.png",
    "cctv15":   _LOGO_BASE + "CCTV15.png",
    "cctv16":   _LOGO_BASE + "CCTV16.png",
    "cctv164k": _LOGO_BASE + "CCTV164K.png",
    "cctv17":   _LOGO_BASE + "CCTV17.png",
    "cctv4k":   _LOGO_BASE + "CCTV4K.png",
    "cctv8k":   _LOGO_BASE + "CCTV8K.png",
    # ---- CGTN ----
    "cgtn":     _LOGO_BASE + "CGTN.png",
    "cgtnfr":   _LOGO_BASE + "CGTN法语.png",
    "cgtnru":   _LOGO_BASE + "CGTN俄语.png",
    "cgtnar":   _LOGO_BASE + "CGTN阿拉伯语.png",
    "cgtnes":   _LOGO_BASE + "CGTN西班牙语.png",
    "cgtndoc":  _LOGO_BASE + "CGTN纪录.png",
    # ---- 央视付费/剧场 ----
    "cctvfyjc": _LOGO_BASE + "CCTV风云剧场.png",
    "cctvdyjc": _LOGO_BASE + "CCTV第一剧场.png",
    "cctvhjjc": _LOGO_BASE + "CCTV怀旧剧场.png",
    # ---- 卫视频道 ----
    "bjws":     _LOGO_BASE + "北京卫视.png",
    "jsws":     _LOGO_BASE + "江苏卫视.png",
    "dfws":     _LOGO_BASE + "东方卫视.png",
    "zjws":     _LOGO_BASE + "浙江卫视.png",
    "hnws":     _LOGO_BASE + "湖南卫视.png",
    "hbws":     _LOGO_BASE + "湖北卫视.png",
    "gdws":     _LOGO_BASE + "广东卫视.png",
    "gxws":     _LOGO_BASE + "广西卫视.png",
    "hljws":    _LOGO_BASE + "黑龙江卫视.png",
    "hainanws": _LOGO_BASE + "海南卫视.png",
    "cqws":     _LOGO_BASE + "重庆卫视.png",
    "szws":     _LOGO_BASE + "深圳卫视.png",
    "scws":     _LOGO_BASE + "四川卫视.png",
    "henanws":  _LOGO_BASE + "河南卫视.png",
    "dnws":     _LOGO_BASE + "东南卫视.png",
    "gzws":     _LOGO_BASE + "贵州卫视.png",
    "jxws":     _LOGO_BASE + "江西卫视.png",
    "lnws":     _LOGO_BASE + "辽宁卫视.png",
    "ahws":     _LOGO_BASE + "安徽卫视.png",
    "hebws":    _LOGO_BASE + "河北卫视.png",
    "sdws":     _LOGO_BASE + "山东卫视.png",
    "tjws":     _LOGO_BASE + "天津卫视.png",
    "jlws":     _LOGO_BASE + "吉林卫视.png",
    "saxws":    _LOGO_BASE + "陕西卫视.png",
    "nxws":     _LOGO_BASE + "宁夏卫视.png",
    "nmgws":    _LOGO_BASE + "内蒙古卫视.png",
    "ynws":     _LOGO_BASE + "云南卫视.png",
    "shanxiws": _LOGO_BASE + "山西卫视.png",
    "qhws":     _LOGO_BASE + "青海卫视.png",
    "xizangws": _LOGO_BASE + "西藏卫视.png",
    "xjws":     _LOGO_BASE + "新疆卫视.png",
    # ---- CETV / 其他 ----
    "cetv1":    _LOGO_BASE + "CETV1.png",
    "guoxue":   _LOGO_BASE + "国学频道.png",
}


# ================================================================ 活流状态

class _ChannelState:
    def __init__(self, slug, name, sid, pid, defn):
        self.slug = slug
        self.name = name
        self.sid = sid
        self.pid = pid
        self.defn = defn
        self.lock = threading.Lock()
        self.refresh_lock = threading.Lock()
        self.segments = {}
        self.order = deque()
        self.seq = 0
        self.last_access = 0.0
        self.thread = None
        self.last_error = ''
        self.mode = 'bk' if slug in FORCE_BK else 'jce'
        self._starting = False
        self._last_sync_refresh = 0.0   # ★ 同步刷新节流
        self.last_ok = 0.0              # ★ v3.2: 上次刷新成功时间, /diag 可见
        self.bk_playlist = ''           # ★ v3.1: bk 原始清单 (直连下发, 移植 ysp-live)
        self.bk_playlist_at = 0.0       # ★ bk 原始清单年龄, 过期不再直连
        self.window_source = ''         # 'uhd' / 'jce' / 'bk'
        self.discontinuity_seq = 0
        self.source = 'none'            # 当前选路: uhd / 1080p / none
        self.fail_count = 0
        self.next_retry_at = 0.0
        # ---- 4K/8K ----
        self.uhd_entry = None
        self.uhd_playlist_url = ''
        self.uhd_playlist_at = 0.0
        self.uhd_fail_count = 0
        self.uhd_last_error = ''
        self.uhd_cooldown_until = 0.0


CHANNEL_STATE = {c[0]: _ChannelState(c[0], c[1], c[2], c[3], c[4]) for c in CHANNELS}


def _log(msg):
    try:
        print('[ysp] %s' % msg, flush=True)
    except Exception:
        pass


def _seg_key(url, pdt):
    if pdt:
        return 'pdt:' + pdt
    p = urllib.parse.urlsplit(url)
    return p.scheme + '://' + p.netloc + p.path


def _append_segments(ch, segs, source=None, keys=None, headers=None):
    with ch.lock:
        if source and ch.window_source and source != ch.window_source:
            # 换源 (4K/8K <-> 1080p / JCE <-> bk): 清掉旧窗口,
            # 避免把两套不同编号、不同寿命的分片混在一个清单里。
            ch.segments.clear()
            ch.order.clear()
            ch.discontinuity_seq += 1
            _log('%s 直播源切换: %s -> %s' % (ch.slug, ch.window_source, source))
        if source:
            ch.window_source = source
        for i, (dur, pdt, url) in enumerate(segs):
            key = keys[i] if keys is not None and i < len(keys) else _seg_key(url, pdt)
            if key in ch.segments:
                ch.segments[key][3] = url
                ch.segments[key][4] = headers
                continue
            ch.seq += 1
            ch.segments[key] = [ch.seq, dur, pdt, url, headers]
            ch.order.append(key)
        while len(ch.order) > MAX_SEGS:
            ch.segments.pop(ch.order.popleft(), None)
        ch.last_error = ''


def _parse_m3u8(text, base_url):
    segs, dur, pdt = [], 6.0, ''
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('#EXTINF:'):
            try:
                dur = float(line[len('#EXTINF:'):].split(',')[0])
            except ValueError:
                dur = 6.0
        elif line.startswith('#EXT-X-PROGRAM-DATE-TIME:'):
            pdt = line[len('#EXT-X-PROGRAM-DATE-TIME:'):]
        elif line and not line.startswith('#'):
            segs.append((dur, pdt, urllib.parse.urljoin(base_url, line)))
            pdt = ''
    return segs


def _jce_refresh(ch):
    now = int(time.time())
    _api_gate()
    m3u8_url = jce_timeshift_url(ch.pid, ch.sid, now - WINDOW, now, ch.defn)
    req = urllib.request.Request(m3u8_url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        text = r.read().decode('utf-8', 'replace')
    segs = _parse_m3u8(text, m3u8_url)
    if not segs:
        raise RuntimeError('empty playlist')
    _append_segments(ch, segs, source='jce')
    return True


def _bk_refresh(ch):
    """★ v3.1 移植自 ysp-live v3 bk_refresh:
       - _fetch_abs_playlist 递归解析 master 清单并绝对化分片地址
       - 两段式重试: 第一轮全失败 -> 强制重取 cKey 地址 -> 再试一轮
       - 保存原始清单到 ch.bk_playlist: bk 模式直连下发 (播放器直连央视 CDN)
       - 同时解析分片进 segments: 本地中继兜底
       - 403 退避 0.5s 后重试
    """
    _api_gate()
    urls = _bk_playurls_cached(ch.sid, ch.pid, ch.defn)
    last_err = ''
    for attempt in range(2):
        for u in urls:
            try:
                pl = _fetch_abs_playlist(u)
                if '#EXTM3U' not in pl:
                    continue
                segs = _parse_m3u8(pl, '')  # 分片地址已绝对化, base 留空
                if not segs:
                    continue
                with ch.lock:
                    ch.bk_playlist = pl
                    ch.bk_playlist_at = time.time()
                    ch.last_error = ''
                _append_segments(ch, segs, source='bk')
                return True
            except urllib.error.HTTPError as e:
                last_err = 'HTTPError: HTTP %s' % e.code
                if e.code == 403:
                    time.sleep(0.5)
                continue
            except Exception as e:
                last_err = '%s: %s' % (type(e).__name__, e)
        if attempt == 0:
            # 第一轮全失败: 地址疑似过期, 强制重取签名再试一轮 (ysp 同款)
            _log('%s bk 第一轮失败(%s), 重取地址重试' % (ch.slug, last_err[:60]))
            try:
                _BK_URL_CACHE.pop((ch.sid, ch.pid, ch.defn), None)
                urls = _bk_playurls_cached(ch.sid, ch.pid, ch.defn)
            except Exception as e:
                last_err = '%s: %s' % (type(e).__name__, e)
    # 全失败: 清缓存, 下拍重取签名
    try:
        _BK_URL_CACHE.pop((ch.sid, ch.pid, ch.defn), None)
    except Exception:
        pass
    raise RuntimeError(last_err[:120] or 'bk playlist failed')


def _note_success(ch):
    ch.fail_count = 0
    ch.next_retry_at = 0.0
    ch.last_ok = time.time()
    ch._last_sync_refresh = ch.last_ok


def _note_failure(ch, message):
    ch.fail_count += 1
    ch.last_error = message[:120]
    now = time.time()
    # 只做一次快速重试: 首败 1.5s, 之后封顶 3s。不再 5/15/30/120 逐级拉长。
    delay = 1.5 if ch.fail_count == 1 else 3.0
    ch.next_retry_at = time.time() + delay


def _refresh_once(ch):
    """单频道刷新入口。refresh_lock 保证同一频道只有一个刷新在跑,
       后台 2s 循环、清单请求、分片 miss 不会再叠成刷新风暴。"""
    if not ch.refresh_lock.acquire(False):
        return bool(ch.last_ok and time.time() - ch.last_ok < 30.0)
    try:
        now = time.time()

        if ch.slug in UHD_CHANNELS:
            # 先试设备协议 4K/8K; 失败/冷却中走 1080p 保底。
            if ch.source != '1080p' and now >= ch.uhd_cooldown_until:
                try:
                    if _uhd_refresh(ch):
                        ch.source = 'uhd'
                        ch.uhd_fail_count = 0
                        ch.uhd_last_error = ''
                        _note_success(ch)
                        return True
                except Exception as e:
                    ch.uhd_fail_count += 1
                    ch.uhd_last_error = ('%s: %s' % (type(e).__name__, e))[:160]
                    hard = _is_uhd_auth_error(e)
                    _log('%s 4K/8K 取流失败(%d/%s): %s' % (
                        ch.slug, ch.uhd_fail_count, '硬' if hard else '软', ch.uhd_last_error[:90]))
                    # 首次软失败且已有 UHD 窗口: 留着最后几片, 2 秒后再试;
                    # 硬失败(400/401/403/解密/会话)或第二次失败: 立即回落。
                    if not hard and ch.uhd_fail_count < 2 and ch.window_source == 'uhd' and ch.order:
                        ch.last_error = ch.uhd_last_error
                        return False
                    ch.uhd_cooldown_until = now + UHD_COOLDOWN
                    ch.source = '1080p'

            if _fallback_1080p(ch):
                _note_success(ch)
                return True
            _note_failure(ch, ch.uhd_last_error or ch.last_error or 'UHD fallback failed')
            return False

        try:
            if ch.mode == 'bk':
                ok = _bk_refresh(ch)
            else:
                try:
                    ok = _jce_refresh(ch)
                except DeadHostError:
                    ch.mode = 'bk'
                    _log('%s JCE 坏域名, 切换 bkliveinfo' % ch.slug)
                    ok = _bk_refresh(ch)
        except Exception as e:
            _note_failure(ch, '%s: %s' % (type(e).__name__, e))
            return False

        if ok:
            _note_success(ch)
            return True
        _note_failure(ch, ch.last_error or 'refresh failed')
        return False
    finally:
        ch.refresh_lock.release()


def _refresh_loop(ch):
    while time.time() - ch.last_access < IDLE_TIMEOUT:
        ok = _refresh_once(ch)
        if ok:
            time.sleep(REFRESH_INTERVAL)
            continue
        # 失败只快速补一次: 1s, 最多 3s。窗口里还有片子就继续服务, 不影响播放。
        remain = ch.next_retry_at - time.time()
        time.sleep(max(1.0, min(3.0, remain)) if remain > 0 else 1.0)


def _ensure_channel(ch):
    now = time.time()
    idle = now - ch.last_access
    ch.last_access = now
    # 4K/8K 回落 1080p 后, 空闲超过 8 秒就重新试 UHD, 不打断正在播放的 1080p。
    if ch.slug in UHD_CHANNELS and idle > 8.0 and ch.source == '1080p':
        ch.source = 'none'
        ch.uhd_fail_count = 0
        ch.uhd_cooldown_until = 0.0
        ch.uhd_entry = None
        _log('%s 空闲后重新尝试 4K/8K' % ch.slug)

    with ch.lock:
        if ch._starting:
            return
        need_fetch = not ch.segments
        need_thread = ch.thread is None or not ch.thread.is_alive()
        if need_fetch or need_thread:
            ch._starting = True
        else:
            return
    try:
        # 首刷也放到后台: JCE/VDN 最坏要十几秒, 不能把 playerContent
        # 或 m3u8 请求本身卡死。请求线程只负责短暂等窗口出数据。
        if need_thread:
            ch.thread = threading.Thread(target=_refresh_loop, args=(ch,), daemon=True)
            ch.thread.start()
    finally:
        with ch.lock:
            ch._starting = False


def _prewarm_channel(ch):
    try:
        threading.Thread(target=_ensure_channel, args=(ch,), daemon=True,
                         name='prewarm-' + ch.slug).start()
    except Exception:
        pass


def _safe_refresh(ch):
    try:
        _refresh_once(ch)
    except Exception:
        pass


def _maybe_sync_refresh(ch):
    """播放器请求触发一次后台刷新。请求线程不等待网络:
       - 1s 节流, 失败后只等 1.5~3s 再补一次;
       - refresh_lock 已被后台线程占用时直接跳过, 不叠线程。
       这样即使 JCE/VDN 卡住, m3u8/chunk 请求也能立刻用现有窗口返回。"""
    now = time.time()
    if now < ch.next_retry_at:
        return
    last = getattr(ch, '_last_sync_refresh', 0.0)
    if now - last < 1.0:
        return
    if ch.refresh_lock.locked():
        return
    ch._last_sync_refresh = now
    try:
        threading.Thread(target=_safe_refresh, args=(ch,), daemon=True,
                         name='sync-' + ch.slug).start()
    except Exception:
        pass


# ================================================================ 本地 HTTP 服务

_LOCAL_PORT = None
_LOCAL_LOCK = threading.Lock()


class _LocalHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'ysp-live-spider'

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='text/plain; charset=utf-8', extra=None):
        data = body.encode('utf-8') if isinstance(body, str) else body
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Expires', '0')
            if extra:
                for k, v in extra.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_HEAD(self):
        path = urllib.parse.urlparse(self.path).path
        m = re.match(r'^/([\w]+)\.m3u8$', path)
        if m:
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.apple.mpegurl')
            self.send_header('Cache-Control', 'no-cache, no-store')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        m = re.match(r'^/(?:chunk/)?([\w]+)(?:/\d+)?\.ts$', path)
        if m:
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp2t')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cache-Control', 'no-cache, no-store')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        self.send_response(404)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path

        if path == '/health':
            self._send(200, 'ok')
            return
        if path == '/diag':
            lines = []
            now = time.time()
            sess = _UHD_SESSION
            sess_txt = ('%ds' % int(now - sess['created_at'])) if sess else 'none'
            head = ('UHD session=%s hb=%s' % (
                sess_txt,
                ('%ds' % int(now - sess.get('last_heartbeat', 0))) if sess else '-'))
            lines.append(head)
            for slug, ch in CHANNEL_STATE.items():
                with ch.lock:
                    n = len(ch.order)
                    bpl = len(ch.bk_playlist)
                alive = 'y' if (ch.thread and ch.thread.is_alive()) else 'n'
                age = ('%ds' % int(now - ch.last_ok)) if ch.last_ok else '从未'
                extra = ''
                if slug in UHD_CHANNELS:
                    rate = (ch.uhd_entry or {}).get('rate', '')
                    plage = ('%ds' % int(now - ch.uhd_playlist_at)) if ch.uhd_playlist_at else '-'
                    cd = max(0, int(ch.uhd_cooldown_until - now))
                    extra = (' src=%s rate=%s uhdpl=%s uhdcd=%ds uhdfail=%d uhrerr=%s' % (
                        ch.source, rate or '-', plage, cd, ch.uhd_fail_count,
                        ch.uhd_last_error[:60]))
                lines.append('%s mode=%s segs=%d bkpl=%d thread=%s lastok=%s%s err=%s' % (
                    slug, ch.mode, n, bpl, alive, age, extra, ch.last_error))
            self._send(200, '\n'.join(lines) + '\n')
            return

        m = re.match(r'^/([\w]+)\.m3u8$', path)
        if m:
            self._serve_m3u8(m.group(1))
            return

        m = re.match(r'^/chunk/([\w]+)/(\d+)\.ts$', path)
        if m:
            self._serve_chunk(m.group(1), int(m.group(2)))
            return

        self._send(404, 'not found\n')

    # ---------- HLS playlist ----------

    def _serve_m3u8(self, slug):
        ch = CHANNEL_STATE.get(slug)
        if not ch:
            self._send(404, 'unknown channel\n')
            return
        _ensure_channel(ch)

        # ★ 播放器请求驱动刷新 (1s 节流, 失败只快速补一次)。
        #   比只靠后台线程更抗 App 省电限速, 也不会再叠成刷新风暴。
        _maybe_sync_refresh(ch)

        # bk 直连只用于 1080p 回落: UHD 的签名头播放器带不了, 必须走本地中继。
        if ch.mode == 'bk' and ch.window_source != 'uhd' and ch.source != 'uhd':
            pl = self._bk_direct_playlist(ch)
            if pl:
                ch.last_access = time.time()
                self._send(200, pl, 'application/vnd.apple.mpegurl')
                return
            _log('%s bk 直连清单暂不可得, 回落本地中继' % ch.slug)

        with ch.lock:
            has_data = bool(ch.order)
        if not has_data:
            _maybe_sync_refresh(ch)

        # 没数据最多等 4s, 超时让播放器立刻重连, 不挂死。
        for _ in range(20):
            with ch.lock:
                if ch.order:
                    break
            time.sleep(0.2)

        with ch.lock:
            keys = list(ch.order)
            segs = [ch.segments[k] for k in keys if k in ch.segments]
            window = segs[-PLAYLIST_WINDOW:] if segs else []
            window_source = ch.window_source
            disc_seq = ch.discontinuity_seq

        if not window:
            self._send(503, 'no data: %s\n' % (ch.last_error or 'fetching'),
                       extra={'Retry-After': '1'})
            return

        ch.last_access = time.time()
        port = _LOCAL_PORT
        target = max(6, int(max(s[1] for s in window) + 0.5))
        is_uhd = (window_source == 'uhd')
        start_offset = -8.0 if is_uhd else -15.0

        out = [
            '#EXTM3U',
            '#EXT-X-VERSION:3',
            '#EXT-X-TARGETDURATION:%d' % target,
            '#EXT-X-MEDIA-SEQUENCE:%d' % window[0][0],
            '#EXT-X-DISCONTINUITY-SEQUENCE:%d' % disc_seq,
            '#EXT-X-START:TIME-OFFSET=%.1f' % start_offset,
        ]
        for seq, dur, pdt, _url, _hdr in window:
            if pdt:
                out.append('#EXT-X-PROGRAM-DATE-TIME:' + pdt)
            out.append('#EXTINF:%.3f,' % dur)
            out.append('http://127.0.0.1:%d/chunk/%s/%d.ts' % (port, slug, seq))

        self._send(200, '\n'.join(out) + '\n', 'application/vnd.apple.mpegurl')

    def _bk_direct_playlist(self, ch):
        """★ v3.3: bk 直连清单 = 最近一次成功拉取的 CDN 原始清单, 原样下发
           (仅注入 EXT-X-START, 让播放器从窗口头部起播)。
           实测依据 (cctv164k):
           - bk CDN 只保留约 3 片(13-18s)直播窗口, 分片 URL 寿命同样只有
             ~20-28s: 进清单后 0-10s 传播未生效(403), 10-20s 可靠, 之后被
             轮转(403)。顺序播放时每段被拉取的年龄恰好落在可靠区;
           - 因此不能用累积分片拼长窗口 (v3.2 的教训): 累加窗里老段签名早已
             失效, 播放器拿到即 403; 也不要丢末段 —— 丢末段会把次新段推进
             轮转危险区, 且损失缓冲。原始清单永远是最新签名, 原样下发即可;
           - MEDIA-SEQUENCE/PDT 均为 CDN 原始编号, 多次轮询间序号单调。
        """
        with ch.lock:
            raw = ch.bk_playlist
            at = ch.bk_playlist_at
        if not raw or '#EXTM3U' not in raw:
            return None
        # 原始清单超过 12 秒就不再直连: 其中的分片签名已进轮转危险区。
        if at and time.time() - at > 12.0:
            return None
        lines = raw.splitlines()
        out = []
        inserted = False
        for ln in lines:
            if ln.strip().startswith('#EXT-X-START'):
                continue
            out.append(ln)
            if not inserted and ln.strip() == '#EXTM3U':
                out.append('#EXT-X-START:TIME-OFFSET=-6.0')
                inserted = True
        if not inserted:
            out.insert(0, '#EXT-X-START:TIME-OFFSET=-6.0')
        return '\n'.join(out) + '\n'

    # ---------- 分片转发 ----------

    def _relay_upstream(self, url, headers, timeout=20):
        """把上游分片边下边转给播放器 (128KB 一块), 不整段进内存。
           4K 单段 20-30MB, 原来的 r.read() 在电视盒子上很容易 OOM/卡顿。
           返回 (上游状态码, 是否已经把响应头发给播放器)。"""
        req_headers = dict(headers or {})
        req_headers.setdefault('User-Agent', UA)
        req_headers.setdefault('Referer', 'https://live.cctv.cn/')
        range_hdr = self.headers.get('Range')
        if range_hdr:
            req_headers['Range'] = range_hdr
        req = urllib.request.Request(url, headers=req_headers)
        try:
            r = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return e.code, False
        except Exception:
            return 599, False

        status = r.status
        length = r.headers.get('Content-Length')
        content_range = r.headers.get('Content-Range')
        accept_ranges = r.headers.get('Accept-Ranges') or 'bytes'
        chunked = not length
        try:
            self.send_response(status)
            self.send_header('Content-Type', r.headers.get('Content-Type') or 'video/mp2t')
            self.send_header('Cache-Control', 'no-cache, no-store')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Accept-Ranges', accept_ranges)
            if content_range:
                self.send_header('Content-Range', content_range)
            if length:
                self.send_header('Content-Length', length)
            else:
                self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            try:
                self.connection.settimeout(30)
            except Exception:
                pass
            while True:
                buf = r.read(128 * 1024)
                if not buf:
                    break
                if chunked:
                    self.wfile.write(('%x\r\n' % len(buf)).encode('ascii'))
                    self.wfile.write(buf)
                    self.wfile.write(b'\r\n')
                else:
                    self.wfile.write(buf)
            if chunked:
                self.wfile.write(b'0\r\n\r\n')
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            pass
        finally:
            try:
                r.close()
            except Exception:
                pass
        return status, True

    def _serve_chunk(self, slug, seq):
        """分片转发:
           - 本地窗口找不到 -> 同步刷一次再找
           - 403/401 (4K/8K 签名过期) -> 强制重取 VDN 地址 -> 重试
           - 404/410 且不在直播沿才踢段; 直播沿 404 多为 CDN 未发布完
           - 全部失败回 503 + Retry-After, 播放器会自己退避重连
           - 4K/8K 连续失败立即回落 1080p, 不把播放器卡死在 4K 上
        """
        ch = CHANNEL_STATE.get(slug)
        if not ch:
            self._send(404, 'unknown\n')
            return

        ch.last_access = time.time()

        def _find_seg():
            with ch.lock:
                for k in ch.order:
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        return s
            return None

        def _is_live_edge():
            with ch.lock:
                for k in list(ch.order)[-3:]:
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        return True
            return False

        seg = _find_seg()
        if not seg:
            _maybe_sync_refresh(ch)
            seg = _find_seg()
        if not seg:
            self._send(503, 'chunk pending\n', extra={'Retry-After': '1'})
            return

        status = 0
        for attempt in range(2):
            if attempt:
                time.sleep(0.3)
                fresh = _find_seg()
                if fresh:
                    seg = fresh
            is_uhd_seg = bool(seg[4]) or ch.window_source == 'uhd'
            status, done = self._relay_upstream(seg[3], seg[4],
                                                timeout=15 if is_uhd_seg else 12)
            if done:
                return
            if status in (401, 403) and is_uhd_seg:
                # 4K/8K 签名过期: 清 entry, 强制重取; 成功的话窗口里的 URL 会原地更新。
                ch.uhd_entry = None
                ch.uhd_playlist_url = ''
                ch.uhd_playlist_at = 0.0
                try:
                    _refresh_once(ch)
                except Exception:
                    pass
                fresh = _find_seg()
                if fresh:
                    seg = fresh
                continue
            if status in (404, 410):
                continue

        if status in (404, 410) and not _is_live_edge():
            with ch.lock:
                for k in list(ch.order):
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        ch.order.remove(k)
                        ch.segments.pop(k, None)
                        break

        if ch.window_source == 'uhd':
            # 连续取片失败: 4K/8K 链路已不可用, 立刻切到 1080p 保底。
            ch.uhd_cooldown_until = time.time() + UHD_COOLDOWN
            ch.source = '1080p'
            ch.uhd_fail_count = max(ch.uhd_fail_count, 2)
            ch.uhd_last_error = 'segment relay failed HTTP %s' % status
            _log('%s 4K/8K 分片连续失败, 回落 1080p' % ch.slug)
            try:
                threading.Thread(target=_refresh_once, args=(ch,), daemon=True).start()
            except Exception:
                pass
        else:
            _maybe_sync_refresh(ch)
        self._send(503, 'chunk temp fail %s\n' % status, extra={'Retry-After': '1'})

    # ---------- TS 无限流中继 (备用) ----------

def _ensure_local_server():
    global _LOCAL_PORT
    with _LOCAL_LOCK:
        if _LOCAL_PORT is not None:
            return _LOCAL_PORT
        ports = list(range(LOCAL_PORT_PREFERRED, LOCAL_PORT_PREFERRED + LOCAL_PORT_RANGE)) + [0]
        last_err = None
        for port in ports:
            try:
                srv = ThreadingHTTPServer(('127.0.0.1', port), _LocalHandler)
                srv.daemon_threads = True
                _LOCAL_PORT = srv.server_address[1]
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                _log('本地服务已启动: http://127.0.0.1:%d/' % _LOCAL_PORT)
                return _LOCAL_PORT
            except OSError as e:
                last_err = e
                continue
        raise RuntimeError('无法绑定端口: %s' % last_err)


# ================================================================ Spider

class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.brandActor = "📺 央视频直播"
        self.brandDirector = "ysp-live"

    def init(self, extend=""):
        try:
            _set_cache_backend(self.getCache, self.setCache)
        except Exception:
            pass
        try:
            _ensure_local_server()
        except Exception as e:
            _log('本地服务启动失败: %s' % e)
        # 提前建 4K/8K 设备会话, 首次点播不用等 app/start + 注册 + 心跳。
        threading.Thread(target=_prewarm_session, daemon=True, name='uhd-prewarm').start()
        return True

    def getName(self): return "央视频直播"
    def isVideoFormat(self, url): return True
    def manualVideoCheck(self): return False
    def destroy(self): pass

    def homeContent(self, filter):
        return {"class": [
            {"type_name": "央视频道", "type_id": "cctv"},
            {"type_name": "卫视频道", "type_id": "satellite"},
            {"type_name": "CGTN",     "type_id": "cgtn"},
            {"type_name": "4K超清",    "type_id": "4k"},
            {"type_name": "付费剧场",  "type_id": "premium"},
            {"type_name": "其他",      "type_id": "other"},
        ], "filters": {}}

    def homeVideoContent(self): return {"list": []}

    def _classify(self, slug):
        cats = []
        if (re.match(r'^cctv\d', slug) or slug == 'cctv5p') and slug not in TRUE_4K_CHANNELS:
            cats.append('cctv')
        if slug in TRUE_4K_CHANNELS:
            cats.append('4k')
        if slug in ('cctvfyjc', 'cctvdyjc', 'cctvhjjc'):
            cats.append('premium')
        if slug.endswith('ws') or slug == 'cetv1':
            cats.append('satellite')
        if slug.startswith('cgtn'):
            cats.append('cgtn')
        if slug == 'guoxue':
            cats.append('other')
        return cats

    def _make_card(self, slug, name):
        tag = ''
        if slug in TRUE_4K_CHANNELS:
            tag = '4K/8K'
        elif slug in BACKEND_CHANNELS:
            tag = '高清'
        logo = CHANNEL_LOGOS.get(slug, '')
        return {"vod_id": slug, "vod_name": name, "vod_pic": logo,
                "vod_remarks": format_remarks("央视频", tag),
                "style": {"type": "rect", "ratio": 1.78}}

    def categoryContent(self, tid, pg, filter, extend):
        cards = [self._make_card(s, n) for s, n, _s, _p, _d in CHANNELS if tid in self._classify(s)]
        return {"page": 1, "pagecount": 1, "limit": len(cards), "total": len(cards), "list": cards}

    def detailContent(self, ids):
        slug = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        info = CHANNEL_MAP.get(slug)
        if not info:
            return {"list": []}
        name = info['name']

        try:
            _ensure_local_server()
            ch = CHANNEL_STATE.get(slug)
            if ch:
                # 详情页不再同步拉流, 后台预热, 打开详情不再卡 UI。
                _prewarm_channel(ch)
        except Exception:
            pass

        full_desc = (
            "【📺 央视频直播】\n"
            "频道: %s\n"
            "HLS 直播, 本地分片转发。"
        ) % name
        escaped_desc = (full_desc.replace("&", "&amp;")
                                .replace("<", "&lt;")
                                .replace(">", "&gt;"))

        logo = CHANNEL_LOGOS.get(slug, '')

        vod = {
            "vod_id": slug,
            "vod_name": name,
            "vod_pic": logo,
            "vod_actor": self.brandActor,
            "vod_director": self.brandDirector,
            "vod_remarks": format_remarks("央视频", "直播"),
            "vod_content": escaped_desc,
            "vod_play_from": "央视频",
            "vod_play_url": "超清$%s" % slug,
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        del flag, vipFlags
        slug = str(id).strip()
        if slug.startswith('http://') or slug.startswith('https://'):
            return {"parse": 0, "playUrl": "", "url": slug,
                    "header": {"User-Agent": UA, "Referer": "https://live.cctv.cn/"}}
        if slug not in CHANNEL_STATE:
            return {"parse": 0, "playUrl": "", "url": "", "header": {}}

        try:
            port = _ensure_local_server()
        except Exception:
            info = CHANNEL_MAP[slug]
            url = ''
            try:
                now = int(time.time())
                url = jce_timeshift_url(info['pid'], info['sid'], now - WINDOW, now, info['defn'])
            except Exception:
                pass
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": "https://live.cctv.cn/"}}

        ch = CHANNEL_STATE[slug]
        _ensure_channel(ch)
        # 最多等 6 秒, 超时也返回本地清单, 播放器自己重连, 不让 TVBox 干等。
        for _ in range(12):
            with ch.lock:
                if ch.order:
                    break
            time.sleep(0.5)

        return {
            "parse": 0,
            "playUrl": "",
            "url": "http://127.0.0.1:%d/%s.m3u8" % (port, slug),
            "header": {
                "User-Agent": UA,
                "Referer": "https://live.cctv.cn/",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        del quick, pg
        key = (key or "").strip().lower()
        cards = []
        if key:
            for slug, name, _s, _p, _d in CHANNELS:
                if key in name.lower() or key in slug.lower():
                    cards.append(self._make_card(slug, name))
        return {"page": 1, "pagecount": 1, "limit": len(cards), "total": len(cards), "list": cards}

    def action(self, action): return {"msg": "ok"}
    def liveContent(self): return ""
    def localProxy(self, params): return [404, "text/plain; charset=utf-8", "Proxy not configured"]
