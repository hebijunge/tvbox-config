#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import base64, gzip, json, os, random, re, struct, threading, time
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
IDLE_TIMEOUT = 300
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
            'cctv17', 'cctv4k', 'cctvfyjc', 'cctvdyjc', 'cctvhjjc'}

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
    "gsws":     _LOGO_BASE + "甘肃卫视.png",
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
        self.refresh_lock = threading.Lock()   # 后台/请求/分片三路刷新合并成一路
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
        self.bk_playlist_at = 0.0       # bk 原始清单时间, 过旧不再直连
        self.window_source = ''         # 当前窗口来自 jce 还是 bk
        self.discontinuity_seq = 0      # 切源次数, 写进 HLS 清单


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


def _append_segments(ch, segs, source=''):
    with ch.lock:
        if source and ch.window_source and source != ch.window_source:
            # JCE <-> bk 切源: 旧源分片留在窗口里会让播放器跨源取片,
            # 直接清窗并递增 discontinuity 序号, 让播放器干净重连续。
            ch.order.clear()
            ch.segments.clear()
            ch.discontinuity_seq += 1
            _log('%s 切源 %s -> %s, 已清窗' % (ch.slug, ch.window_source, source))
        if source:
            ch.window_source = source
        for dur, pdt, url in segs:
            key = _seg_key(url, pdt)
            if key in ch.segments:
                ch.segments[key][3] = url
                continue
            ch.seq += 1
            ch.segments[key] = [ch.seq, dur, pdt, url]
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
       - 403 退避 2s (ysp 同款)
    """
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


def _refresh_once(ch):
    if not ch.refresh_lock.acquire(False):
        return bool(ch.last_ok and time.time() - ch.last_ok < 30.0)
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
        if ok:
            ch.last_ok = time.time()
            # 后台线程刷成功时也压制同步刷新, 避免同一频道双路重复拉取
            ch._last_sync_refresh = time.time()
        return ok
    except Exception as e:
        ch.last_error = ('%s: %s' % (type(e).__name__, e))[:120]
        return False
    finally:
        ch.refresh_lock.release()


def _refresh_loop(ch):
    fails = 0
    while time.time() - ch.last_access < IDLE_TIMEOUT:
        ok = _refresh_once(ch)
        fails = 0 if ok else fails + 1
        # ★ 失败退避 15s -> 5s, 更快恢复
        time.sleep(REFRESH_INTERVAL if fails < 3 else 5)


def _ensure_channel(ch):
    ch.last_access = time.time()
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
        # 首刷放后台: JCE/bk 最坏十几秒, 不能把 playerContent 和
        # m3u8 请求卡在网络调用上。请求线程只短暂等窗口出数据。
        if need_thread:
            ch.thread = threading.Thread(target=_refresh_loop, args=(ch,), daemon=True)
            ch.thread.start()
    finally:
        with ch.lock:
            ch._starting = False


def _safe_refresh(ch):
    try:
        _refresh_once(ch)
    except Exception:
        pass


def _maybe_sync_refresh(ch):
    """播放器请求触发一次后台刷新 (1s 节流)。
       请求线程不等待网络, 清单/分片请求不会被 JCE/bk 慢请求卡住。"""
    now = time.time()
    last = getattr(ch, '_last_sync_refresh', 0.0)
    if now - last < 1.0:
        return
    if ch.refresh_lock.locked():
        return
    ch._last_sync_refresh = now
    try:
        threading.Thread(target=_safe_refresh, args=(ch,), daemon=True).start()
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
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path

        if path == '/health':
            self._send(200, 'ok')
            return
        if path == '/diag':
            lines = []
            now = time.time()
            for slug, ch in CHANNEL_STATE.items():
                with ch.lock:
                    n = len(ch.order)
                    bpl = len(ch.bk_playlist)
                alive = 'y' if (ch.thread and ch.thread.is_alive()) else 'n'
                age = ('%ds' % int(now - ch.last_ok)) if ch.last_ok else '从未'
                lines.append('%s mode=%s segs=%d bkpl=%d thread=%s lastok=%s err=%s' % (
                    slug, ch.mode, n, bpl, alive, age, ch.last_error))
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

        # ★ v3.2: 每次拉清单都尝试刷新 (1s 节流, 后台线程刷成功也会压制)。
        #   保鲜不再只靠后台刷新线程独撑 —— App 里该线程可能被系统限速/挂起,
        #   表现为"能起播, 但窗口播完就冻住"。改为播放器请求驱动:
        #   播放器每次轮询拿到的都是刚刷过的清单, 冻窗问题随之消失。
        _maybe_sync_refresh(ch)

        # ★ v3.3: bk 模式直连下发 CDN 原始清单(仅注入 EXT-X-START)。不能用
        #   累积分片拼长窗口: bk 分片 URL 只有 ~20s 寿命, 累加窗里老段签名
        #   早已失效(403)。详见 _bk_direct_playlist 注释。
        if ch.mode == 'bk':
            pl = self._bk_direct_playlist(ch)
            if pl:
                ch.last_access = time.time()
                self._send(200, pl, 'application/vnd.apple.mpegurl')
                return
            _log('%s bk 直连清单暂不可得, 回落本地中继' % ch.slug)

        # ★ 无数据时主动同步刷一次, 不再干等
        with ch.lock:
            has_data = bool(ch.order)
        if not has_data:
            _maybe_sync_refresh(ch)

        # 不在请求时反复刷新, 由后台线程负责, 避免 media-seq 跳变
        for _ in range(20):
            with ch.lock:
                if ch.order:
                    break
            time.sleep(0.2)

        with ch.lock:
            keys = list(ch.order)
            segs = [ch.segments[k] for k in keys if k in ch.segments]
            window = segs[-PLAYLIST_WINDOW:] if segs else []
            disc_seq = ch.discontinuity_seq

        if not window:
            self._send(503, 'no data: %s\n' % (ch.last_error or 'fetching'))
            return

        ch.last_access = time.time()
        port = _LOCAL_PORT
        target = max(6, int(max(s[1] for s in window) + 0.5))

        out = [
            '#EXTM3U',
            '#EXT-X-VERSION:3',
            '#EXT-X-TARGETDURATION:%d' % target,
            '#EXT-X-MEDIA-SEQUENCE:%d' % window[0][0],
            '#EXT-X-DISCONTINUITY-SEQUENCE:%d' % disc_seq,
            '#EXT-X-START:TIME-OFFSET=-15.0',   # ★ 从直播点前 15 秒开始 (Exo/MPV)
        ]
        for seq, dur, pdt, _url in window:
            if pdt:
                out.append('#EXT-X-PROGRAM-DATE-TIME:' + pdt)   # ★ 加回 PDT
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
        # 原始清单里的分片签名只有 ~20s 寿命, 超过 12s 直接走本地中继。
        if at and time.time() - at > 12.0:
            return None
        if 'EXT-X-START' in raw:
            return raw
        lines = raw.splitlines()
        for i, ln in enumerate(lines):
            if ln.strip() == '#EXTM3U':
                lines.insert(i + 1, '#EXT-X-START:TIME-OFFSET=-15.0')
                break
        return '\n'.join(lines) + '\n'

    # ---------- 分片转发 ----------

    def _serve_chunk(self, slug, seq):
        """★ 点播/小内存优化:
           - chunk miss 先同步刷新一次再找
           - 403 / 404 / 5xx / 网络抖动: 重试 1 次, 重读 URL(自愈签名过期)
           - 404/410 且不在直播沿才踢段; 直播沿 404 多为未发布完, 踢了反而卡死
           - 最终失败回 503, 让播放器退避重试, 不直接 502/403
           - 不做 TS 内容缓存, 内存零增加
        """
        ch = CHANNEL_STATE.get(slug)
        if not ch:
            self._send(404, 'unknown\n')
            return

        ch.last_access = time.time()

        def _find_url():
            with ch.lock:
                for k in ch.order:
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        return s[3]
            return None

        def _is_live_edge():
            """seq 是否位于窗口最新 3 片 (直播沿)。
               JCE/直播清单会先列出最新分片, CDN 节点尚未发布完, 此时 404 是暂时的;
               若当场踢段, 播放器重试只会拿到 'pending', 直接卡住。"""
            with ch.lock:
                for k in list(ch.order)[-3:]:
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        return True
            return False

        url = _find_url()
        if not url:
            # 段不在窗口内: 先同步刷一次, 再找一次
            _maybe_sync_refresh(ch)
            url = _find_url()
        if not url:
            # 还是不在了(窗口推进/被踢): 回 503, 让播放器退避, 不返回 404
            self._send(503, 'chunk pending\n')
            return

        status = 0
        body = b''
        for attempt in range(2):
            if attempt:
                time.sleep(0.3)
                # 每次重试都重读 URL: 刷新线程对同 key 会原地替换成新签名
                fresh = _find_url()
                if fresh:
                    url = fresh
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA,
                    'Referer': 'https://live.cctv.cn/',
                })
                with urllib.request.urlopen(req, timeout=12) as r:
                    body = r.read()
                if body:
                    break
            except urllib.error.HTTPError as e:
                status = e.code
                # 404/410 也走重试: 直播沿分片"未发布完"同样是 404, 踢段反而卡死
                continue
            except Exception:
                status = 599
                continue

        if body:
            self._send(200, body, 'video/mp2t')
            return

        # 两次都失败。只有 404/410 且不在直播沿才认定死链踢段 (窗口卫生);
        # 直播沿的 404 留给播放器退避重试, 几秒后 CDN 发布完即可成功。
        if status in (404, 410) and not _is_live_edge():
            with ch.lock:
                for k in list(ch.order):
                    s = ch.segments.get(k)
                    if s and s[0] == seq:
                        ch.order.remove(k)
                        ch.segments.pop(k, None)
                        break
        # 再刷一次, 然后 503 交给播放器退避
        _maybe_sync_refresh(ch)
        self._send(503, 'chunk temp fail %s\n' % status, extra={'Retry-After': '1'})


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
            _ensure_local_server()
        except Exception as e:
            _log('本地服务启动失败: %s' % e)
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
            tag = '真4K'
        elif slug in BACKEND_CHANNELS:
            tag = '高码率'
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
                _ensure_channel(ch)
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
        # 最多等 6 秒; 超时也返回本地清单, 播放器自己重连, 不在 TVBox 里干等。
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

