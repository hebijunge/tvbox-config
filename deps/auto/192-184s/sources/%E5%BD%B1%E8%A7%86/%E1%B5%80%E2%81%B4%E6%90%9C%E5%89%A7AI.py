# -*- coding: utf-8 -*-
"""
搜剧AI (souju.ai) - T4 Spider
HMAC-SHA256 签名 JSON API：首页 / 分类 / 搜索 / 详情(多线路) / 播放
站名取自实测首页标题「搜剧AI - souju.ai - AI影视搜索与内容发现」
封面走 images.weserv.nl 中转 + output=jpg（站内 poster 全是百度 gimg webp 直链）
不带域名池（2026-11-06 用户明确：只在明确说要加时才加）
"""
import os
import time
import json
import zlib
import struct
import binascii

# ---------------- 逐名独立守卫导入（py2/py3 双路，一个名字缺失不拖垮整组） ----------------
def _try_import(mod, name):
    try:
        m = __import__(mod, fromlist=[name])
        return getattr(m, name, None)
    except Exception:
        return None

_quote = _try_import('urllib.parse', 'quote') or _try_import('urllib', 'quote')
_unquote = _try_import('urllib.parse', 'unquote') or _try_import('urllib', 'unquote')
_urlparse = _try_import('urllib.parse', 'urlparse') or _try_import('urlparse', 'urlparse')
_Request = _try_import('urllib.request', 'Request') or _try_import('urllib2', 'Request')
_urlopen = _try_import('urllib.request', 'urlopen') or _try_import('urllib2', 'urlopen')
_HTTPError = _try_import('urllib.request', 'HTTPError') or _try_import('urllib2', 'HTTPError')

try:
    _STR = basestring
except NameError:
    _STR = str


# ---------------- 基础助手 ----------------
def _txt(s):
    if s is None:
        return u''
    if isinstance(s, bytes):
        try:
            return s.decode('utf-8')
        except Exception:
            try:
                return s.decode('utf-8', 'ignore')
            except Exception:
                return u''
    if isinstance(s, _STR):
        return s
    try:
        t = str(s)
    except Exception:
        return u''
    if isinstance(t, bytes):
        try:
            return t.decode('utf-8')
        except Exception:
            return u''
    return t


def _to_bytes(s):
    if isinstance(s, bytes):
        return s
    if isinstance(s, _STR):
        try:
            return s.encode('utf-8')
        except Exception:
            return b''
    try:
        return str(s).encode('utf-8')
    except Exception:
        return b''


def _blen(s):
    return len(_to_bytes(s))


def _q(s, safe=u''):
    """中文先转 utf-8 字节再 quote，返回 unicode；safe 内的字符不动。"""
    try:
        r = _quote(_to_bytes(s), safe=_to_bytes(safe))
    except Exception:
        return _txt(s)
    return _txt(r)


def _unq(s):
    try:
        r = _unquote(_to_bytes(s))
    except Exception:
        return _txt(s)
    return _txt(r)


def _hexlify(b):
    try:
        h = binascii.hexlify(_to_bytes(b))
    except Exception:
        return u''
    return _txt(h)


def _norm_url(url):
    """取流 URL 的 path+query 做百分号编码（原始中文进请求行会抛 UnicodeEncodeError）。
    已合法的 %XX 原样保留，不二次编码。"""
    u = _txt(url or u'').strip()
    if not u:
        return u''
    try:
        if _urlparse is None:
            raise ValueError('no urlparse')
        p = _urlparse(u)
        scheme = _txt(p[0])
        netloc = _txt(p[1])
        path = _txt(p[2])
        query = _txt(p[4]) if len(p) > 4 else u''
        if not scheme:
            return _q(u, safe=u'/:?&=%#')
        path = _q(path, safe=u'/%')
        if query:
            query = _q(query, safe=u'=&%')
        out = scheme + u'://' + netloc + path
        if query:
            out += u'?' + query
        return out
    except Exception:
        try:
            return _q(u, safe=u'/:?&=%#')
        except Exception:
            return u


def _gunzip(data):
    """gzip 解压；截断流抢前缀（Jython 的 decompressobj 没有 .eof，用 try 包住）。"""
    if not data:
        return data
    try:
        d = zlib.decompressobj(31)
        out = d.decompress(data)
        try:
            out += d.flush()
        except Exception:
            pass
        return out
    except Exception:
        return data


# ---------------- 纯 Python SHA-256 / HMAC（stdlib 不可用时兜底） ----------------
_SHA256_K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
    0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
    0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
    0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
    0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]
_SHA256_H = [
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
]


def _rotr(x, n):
    return ((x >> n) | (x << (32 - n))) & 0xffffffff


def _sha256_pure(data):
    data = _to_bytes(data)
    ml = len(data)
    data += b'\x80'
    data += b'\x00' * ((56 - (ml + 1) % 64) % 64)
    data += struct.pack('>Q', ml * 8)
    h = list(_SHA256_H)
    for off in range(0, len(data), 64):
        w = list(struct.unpack('>16I', data[off:off + 64]))
        for t in range(16, 64):
            s0 = (_rotr(w[t - 15], 7) ^ _rotr(w[t - 15], 18) ^ (w[t - 15] >> 3)) & 0xffffffff
            s1 = (_rotr(w[t - 2], 17) ^ _rotr(w[t - 2], 19) ^ (w[t - 2] >> 10)) & 0xffffffff
            w.append((w[t - 16] + s0 + w[t - 7] + s1) & 0xffffffff)
        a, b, c, d, e, f, g, hh = h
        for t in range(64):
            s1 = (_rotr(e, 6) ^ _rotr(e, 11) ^ _rotr(e, 25)) & 0xffffffff
            ch = ((e & f) ^ ((~e) & g)) & 0xffffffff
            t1 = (hh + s1 + ch + _SHA256_K[t] + w[t]) & 0xffffffff
            s0 = (_rotr(a, 2) ^ _rotr(a, 13) ^ _rotr(a, 22)) & 0xffffffff
            mj = ((a & b) ^ (a & c) ^ (b & c)) & 0xffffffff
            t2 = (s0 + mj) & 0xffffffff
            hh, g, f, e, d, c, b, a = g, f, e, (d + t1) & 0xffffffff, c, b, a, (t1 + t2) & 0xffffffff
        h = [(x + y) & 0xffffffff for x, y in zip(h, (a, b, c, d, e, f, g, hh))]
    return b''.join(struct.pack('>I', x) for x in h)


def _hmac_sha256_pure(key, msg):
    key = _to_bytes(key)
    msg = _to_bytes(msg)
    if len(key) > 64:
        key = _sha256_pure(key)
    key = key + b'\x00' * (64 - len(key))
    o_pad = bytes(bytearray((c ^ 0x5c) for c in bytearray(key)))
    i_pad = bytes(bytearray((c ^ 0x36) for c in bytearray(key)))
    return _sha256_pure(o_pad + _sha256_pure(i_pad + msg))


_HMAC_STD_OK = None


def _hmac_sha256(key, msg):
    """优先标准库 hmac/hashlib，验签向量不对或不可用时走纯 Python 兜底。"""
    global _HMAC_STD_OK
    if _HMAC_STD_OK is None:
        try:
            import hmac as _hm
            import hashlib as _hl
            t = _hm.new(b'key', b'The quick brown fox jumps over the lazy dog', _hl.sha256).hexdigest()
            _HMAC_STD_OK = (t == 'f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8')
        except Exception:
            _HMAC_STD_OK = False
    if _HMAC_STD_OK:
        try:
            import hmac as _hm
            import hashlib as _hl
            return _hm.new(_to_bytes(key), _to_bytes(msg), _hl.sha256).hexdigest()
        except Exception:
            pass
    return _hexlify(_hmac_sha256_pure(key, msg))


def _nonce_hex():
    try:
        return _hexlify(os.urandom(16))
    except Exception:
        try:
            import random
            return '%032x' % ((int(time.time() * 1000) << 64) | random.getrandbits(64))
        except Exception:
            return '%032x' % int(time.time() * 1000)


# ---------------- BaseSpider 兜底 ----------------
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def __init__(self):
            pass

class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._ensure()

    def init(self, extend=""):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._ensure()

    def _ensure(self):
        if getattr(self, 'site_url', None):
            return
        self.site_url = u'https://souju.ai'
        self.api_secret = u'f39d73aa7a6426203cdee1ef17b31d3b7ea8c23f4c59c62a3a8aa0f39ee5e79d'
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.site_url + u'/',
            'Origin': self.site_url,
        }
        self.default_pic = u'https://pic.rmb.bdstatic.com/bjh/user/default.png'
        # py2 dict 不保序，分类顺序用显式有序对
        self._cat_order = [
            (u'movie', u'电影'),
            (u'series', u'电视剧'),
            (u'anime', u'动漫'),
            (u'variety', u'综艺'),
            (u'short_drama', u'短剧'),
        ]
        self.categories = dict(self._cat_order)
        self.filters = {
            'movie': [
                {'key': 'genre', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'动作', 'v': u'动作'}, {'n': u'喜剧', 'v': u'喜剧'},
                    {'n': u'爱情', 'v': u'爱情'}, {'n': u'科幻', 'v': u'科幻'}, {'n': u'恐怖', 'v': u'恐怖'},
                    {'n': u'剧情', 'v': u'剧情'}, {'n': u'战争', 'v': u'战争'}, {'n': u'动画', 'v': u'动画'},
                    {'n': u'悬疑', 'v': u'悬疑'}, {'n': u'犯罪', 'v': u'犯罪'}, {'n': u'冒险', 'v': u'冒险'},
                ]},
                {'key': 'region', 'name': u'地区', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'中国大陆', 'v': u'中国大陆'}, {'n': u'中国香港', 'v': u'中国香港'},
                    {'n': u'中国台湾', 'v': u'中国台湾'}, {'n': u'美国', 'v': u'美国'}, {'n': u'韩国', 'v': u'韩国'},
                    {'n': u'日本', 'v': u'日本'}, {'n': u'英国', 'v': u'英国'}, {'n': u'法国', 'v': u'法国'},
                    {'n': u'印度', 'v': u'印度'}, {'n': u'泰国', 'v': u'泰国'},
                ]},
                {'key': 'year', 'name': u'年份', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'2026', 'v': u'2026'}, {'n': u'2025', 'v': u'2025'},
                    {'n': u'2024', 'v': u'2024'}, {'n': u'2023', 'v': u'2023'}, {'n': u'2022', 'v': u'2022'},
                    {'n': u'2021', 'v': u'2021'}, {'n': u'2020', 'v': u'2020'}, {'n': u'2019', 'v': u'2019'},
                    {'n': u'2018', 'v': u'2018'}, {'n': u'更早', 'v': u'2010_2017'},
                ]},
                {'key': 'sort', 'name': u'排序', 'value': [
                    {'n': u'最新', 'v': u'newest'}, {'n': u'最热', 'v': u'hottest'}, {'n': u'好评', 'v': u'rating'},
                ]},
            ],
            'series': [
                {'key': 'genre', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'古装', 'v': u'古装'}, {'n': u'都市', 'v': u'都市'},
                    {'n': u'悬疑', 'v': u'悬疑'}, {'n': u'武侠', 'v': u'武侠'}, {'n': u'科幻', 'v': u'科幻'},
                    {'n': u'战争', 'v': u'战争'}, {'n': u'喜剧', 'v': u'喜剧'}, {'n': u'爱情', 'v': u'爱情'},
                    {'n': u'家庭', 'v': u'家庭'}, {'n': u'历史', 'v': u'历史'}, {'n': u'谍战', 'v': u'谍战'},
                ]},
                {'key': 'region', 'name': u'地区', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'中国大陆', 'v': u'中国大陆'}, {'n': u'韩国', 'v': u'韩国'},
                    {'n': u'美国', 'v': u'美国'}, {'n': u'日本', 'v': u'日本'}, {'n': u'中国香港', 'v': u'中国香港'},
                    {'n': u'中国台湾', 'v': u'中国台湾'}, {'n': u'英国', 'v': u'英国'},
                ]},
                {'key': 'year', 'name': u'年份', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'2026', 'v': u'2026'}, {'n': u'2025', 'v': u'2025'},
                    {'n': u'2024', 'v': u'2024'}, {'n': u'2023', 'v': u'2023'}, {'n': u'2022', 'v': u'2022'},
                    {'n': u'2021', 'v': u'2021'}, {'n': u'2020', 'v': u'2020'}, {'n': u'2019', 'v': u'2019'},
                ]},
                {'key': 'status', 'name': u'状态', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'连载', 'v': u'ongoing'}, {'n': u'完结', 'v': u'completed'},
                ]},
            ],
            'anime': [
                {'key': 'genre', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'热血', 'v': u'热血'}, {'n': u'恋爱', 'v': u'恋爱'},
                    {'n': u'校园', 'v': u'校园'}, {'n': u'奇幻', 'v': u'奇幻'}, {'n': u'科幻', 'v': u'科幻'},
                    {'n': u'搞笑', 'v': u'搞笑'}, {'n': u'冒险', 'v': u'冒险'}, {'n': u'运动', 'v': u'运动'},
                ]},
                {'key': 'region', 'name': u'地区', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'日本', 'v': u'日本'}, {'n': u'中国', 'v': u'中国'},
                    {'n': u'欧美', 'v': u'欧美'}, {'n': u'韩国', 'v': u'韩国'},
                ]},
                {'key': 'year', 'name': u'年份', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'2026', 'v': u'2026'}, {'n': u'2025', 'v': u'2025'},
                    {'n': u'2024', 'v': u'2024'}, {'n': u'2023', 'v': u'2023'}, {'n': u'2022', 'v': u'2022'},
                ]},
            ],
            'variety': [
                {'key': 'region', 'name': u'地区', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'中国大陆', 'v': u'中国大陆'}, {'n': u'韩国', 'v': u'韩国'},
                    {'n': u'中国台湾', 'v': u'中国台湾'}, {'n': u'美国', 'v': u'美国'}, {'n': u'日本', 'v': u'日本'},
                ]},
                {'key': 'year', 'name': u'年份', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'2026', 'v': u'2026'}, {'n': u'2025', 'v': u'2025'},
                    {'n': u'2024', 'v': u'2024'}, {'n': u'2023', 'v': u'2023'},
                ]},
            ],
            'short_drama': [
                {'key': 'genre', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'都市', 'v': u'都市'}, {'n': u'古装', 'v': u'古装'},
                    {'n': u'逆袭', 'v': u'逆袭'}, {'n': u'甜宠', 'v': u'甜宠'}, {'n': u'赘婿', 'v': u'赘婿'},
                ]},
                {'key': 'year', 'name': u'年份', 'value': [
                    {'n': u'全部', 'v': ''}, {'n': u'2026', 'v': u'2026'}, {'n': u'2025', 'v': u'2025'}, {'n': u'2024', 'v': u'2024'},
                ]},
            ],
        }

    def getName(self):
        return u'搜剧AI'

    def manualVideoCheck(self):
        return 0

    def isVideoFormat(self, url):
        u = _txt(url or u'').lower()
        for ext in (u'.m3u8', u'.mp4', u'.mkv', u'.flv', u'.avi', u'.mov', u'.ts'):
            if u.endswith(ext):
                return 1
        return 0

    def getDependence(self):
        return ''

    def localProxy(self, param):
        return [404, 'text/plain', '']

    # ---------------- 取流层（自有 urllib，不依赖壳子 self.fetch） ----------------
    def _http_raw(self, url, headers=None, data=None):
        """返回 (status:int, body:bytes)；网络失败 status=0。"""
        url = _norm_url(url)
        if not url:
            return 0, b''
        h = {}
        try:
            for k, v in (headers or {}).items():
                h[_txt(k)] = _txt(v)
        except Exception:
            h = {}
        body = None
        if data is not None:
            body = _to_bytes(data)
        if _Request is None or _urlopen is None:
            return 0, b''
        try:
            req = _Request(url, data=body, headers=h)
        except Exception:
            return 0, b''
        resp = None
        try:
            resp = _urlopen(req, timeout=12)
            try:
                status = resp.getcode()
            except Exception:
                status = 200
            raw = b''
            try:
                raw = resp.read()
            except Exception as e:
                partial = getattr(e, 'partial', None)
                if partial:
                    raw = partial
            if raw is None:
                raw = b''
            if not isinstance(raw, bytes):
                raw = _to_bytes(raw)
            # gzip 体（或 IncompleteRead 截回的 gzip partial）先解压再当正文
            if len(raw) >= 2 and raw[0:2] == b'\x1f\x8b':
                raw = _gunzip(raw)
            return status or 0, raw
        except Exception as e:
            try:
                status = getattr(e, 'code', 0) or 0
            except Exception:
                status = 0
            if status:
                try:
                    raw = e.read()
                except Exception:
                    raw = b''
                return status, _to_bytes(raw or b'')
            return 0, b''
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    def _http_text(self, url, headers=None, data=None):
        status, raw = self._http_raw(url, headers, data)
        if not raw:
            return status, u''
        return status, _txt(raw)

    # ---------------- 签名 API ----------------
    def _sign_headers(self, method, path):
        ts = str(int(time.time() * 1000))
        nonce = _nonce_hex()
        msg = u'{0}\n{1}\n{2}\n{3}'.format(method, path, ts, nonce)
        sig = _hmac_sha256(self.api_secret, msg)
        headers = dict(self.headers)
        headers['x-ai-movie-timestamp'] = ts
        headers['x-ai-movie-nonce'] = nonce
        headers['x-ai-movie-signature'] = sig
        return headers

    def _play_headers(self):
        return {
            'User-Agent': self.headers.get('User-Agent', ''),
            'Referer': self.site_url + u'/',
        }

    def _api_get(self, path, retry=1):
        self._ensure()
        url = self.site_url + path
        for attempt in range(retry + 1):
            headers = self._sign_headers('GET', path)
            status, text = self._http_text(url, headers=headers)
            if status == 200 and text:
                try:
                    data = json.loads(text)
                except Exception:
                    data = None
                if isinstance(data, dict):
                    return data
            if attempt < retry:
                continue
        return {}

    def _api_post(self, path, payload, retry=1):
        self._ensure()
        url = self.site_url + path
        try:
            body = json.dumps(payload, ensure_ascii=False)
        except Exception:
            return {}
        for attempt in range(retry + 1):
            headers = self._sign_headers('POST', path)
            headers['Content-Type'] = 'application/json'
            status, text = self._http_text(url, headers=headers, data=body)
            if status in (200, 201) and text:
                try:
                    data = json.loads(text)
                except Exception:
                    data = None
                if isinstance(data, dict):
                    return data
            if attempt < retry:
                continue
        return {}

    # ---------------- 卡片 / 封面 / 标签 ----------------
    def _cover(self, url):
        """封面优先 images.weserv.nl 中转 + output=jpg（站内 poster 全是百度 gimg webp 直链）。"""
        u = _txt(url or u'').strip()
        if not u:
            return self.default_pic
        if u.startswith(u'http://') or u.startswith(u'https://'):
            hostpath = u.split(u'://', 1)[1]
            return u'https://images.weserv.nl/?url=' + _q(hostpath, safe=u'/%') + u'&output=jpg'
        return u

    def _tag(self, name):
        n = _txt(name or u'').strip()
        if not n:
            return u''
        try:
            j = json.dumps({'name': n}, ensure_ascii=False, separators=(',', ':'))
        except Exception:
            j = u'{"name":"' + n.replace(u'"', u'') + u'"}'
        return u'[a=cr:' + _txt(j) + u'/]' + n + u'[/a]'

    def _parse_card(self, card):
        if not isinstance(card, dict):
            return None
        vid = _txt(card.get('id', '') or u'')
        if not vid:
            return None
        name = _txt(card.get('title', '') or u'')
        pic = self._cover(card.get('poster_url', '') or u'')
        remark = _txt(card.get('remarks', '') or u'')
        year = _txt(card.get('year', '') or u'')
        area = _txt(card.get('area', '') or u'')
        genres = card.get('genres', []) or []
        if not isinstance(genres, list):
            genres = []
        type_name = u' / '.join([_txt(g) for g in genres[:3]])
        return {
            'vod_id': vid,
            'vod_name': name,
            'vod_pic': pic,
            'vod_remarks': remark,
            'vod_year': year,
            'vod_area': area,
            'vod_type': type_name,
        }

    def _calc_pagecount(self, pag, page, limit):
        if not isinstance(pag, dict):
            return page
        try:
            total = int(pag.get('total', 0) or 0)
        except Exception:
            total = 0
        if total and limit:
            return (total + limit - 1) // limit
        if pag.get('has_more'):
            return page + 1
        return page

    def _split_lines(self, name, items):
        """播放串按线每线 ≤1900B（utf-8）分段，同名重复。"""
        out = []
        cur = []
        cur_len = 0
        for it in items:
            l = _blen(it) + 1
            if cur and cur_len + l > 1900:
                out.append((name, u'#'.join(cur)))
                cur = []
                cur_len = 0
            cur.append(it)
            cur_len += l
        if cur:
            out.append((name, u'#'.join(cur)))
        return out

    def _norm_tid(self, tid):
        """归一壳子实际传值的 tid 形态：int / 数字串 / 中文名 / 裸 slug / 编码 slug。"""
        t = _txt(tid if tid is not None else u'').strip()
        if not t:
            return self._cat_order[0][0]
        try:
            n = int(t)
            if 1 <= n <= len(self._cat_order):
                return self._cat_order[n - 1][0]
            if n == 0:
                return self._cat_order[0][0]
        except Exception:
            pass
        if t in self.categories:
            return t
        for k, v in self._cat_order:
            if t == v:
                return k
        t2 = t.strip(u'/')
        if t2 in self.categories:
            return t2
        return t

    def _is_valid_video_url(self, url):
        """只看 URL 路径（问号之前）的后缀：带签名的 CDN 地址里可能出现 .jpg 之类子串，
        只有路径真正以图片扩展名结尾才拒绝。"""
        u = _txt(url or u'').strip()
        if not u:
            return False
        path = u.split(u'?', 1)[0].split(u'#', 1)[0].lower()
        for ext in (u'.jpg', u'.jpeg', u'.png', u'.webp', u'.gif', u'.bmp'):
            if path.endswith(ext):
                return False
        return True

    # ---------------- 六接口 ----------------
    def homeContent(self, filter):
        self._ensure()
        categories = [{'type_id': k, 'type_name': v} for k, v in self._cat_order]
        data = self._api_get(u'/v1/feed/home')
        videos = []
        seen = set()
        if isinstance(data, dict):
            for sec in data.get('sections', []) or []:
                if not isinstance(sec, dict):
                    continue
                for card in sec.get('cards', []) or []:
                    if not isinstance(card, dict):
                        continue
                    vid = card.get('id', '')
                    if not vid or vid in seen:
                        continue
                    seen.add(vid)
                    c = self._parse_card(card)
                    if c:
                        videos.append(c)
        filters = {}
        for k in self.categories:
            if k in self.filters:
                filters[k] = self.filters[k]
        return {'class': categories, 'filters': filters, 'list': videos[:30]}

    def homeVideoContent(self, pg=1):
        self._ensure()
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        if page == 1:
            data = self._api_get(u'/v1/feed/home')
            videos = []
            seen = set()
            if isinstance(data, dict):
                for sec in data.get('sections', []) or []:
                    if not isinstance(sec, dict):
                        continue
                    for card in sec.get('cards', []) or []:
                        if not isinstance(card, dict):
                            continue
                        vid = card.get('id', '')
                        if not vid or vid in seen:
                            continue
                        seen.add(vid)
                        c = self._parse_card(card)
                        if c:
                            videos.append(c)
            return {'list': videos[:30]}
        return self.categoryContent(u'movie', page, None, None)

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure()
        kind = self._norm_tid(tid)
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        limit = 30
        params = [u'kind=' + _q(kind, safe=u''),
                  u'page=' + u'{0}'.format(page),
                  u'limit=' + u'{0}'.format(limit)]
        if isinstance(extend, dict):
            g = _txt(extend.get('genre', '') or u'')
            if g:
                params.append(u'genre=' + _q(g, safe=u''))
            r = _txt(extend.get('region', '') or u'')
            if r:
                params.append(u'region=' + _q(r, safe=u''))
            y = _txt(extend.get('year', '') or u'')
            if y:
                if u'_' in y:
                    parts = y.split(u'_')
                    if len(parts) == 2:
                        params.append(u'year_from=' + parts[0] + u'&year_to=' + parts[1])
                else:
                    params.append(u'year=' + _q(y, safe=u''))
            s = _txt(extend.get('sort', '') or u'')
            if s:
                params.append(u'sort=' + _q(s, safe=u''))
            st = _txt(extend.get('status', '') or u'')
            if st:
                params.append(u'status=' + _q(st, safe=u''))
        path = u'/v1/browse/catalog?' + u'&'.join(params)
        data = self._api_get(path)
        cards = []
        pag = {}
        if isinstance(data, dict):
            cards = data.get('cards', []) or []
            pag = data.get('pagination', {}) or {}
        videos = []
        for c in cards:
            v = self._parse_card(c)
            if v:
                videos.append(v)
        total = 0
        try:
            total = int(pag.get('total', 0) or 0)
        except Exception:
            total = 0
        if not total:
            total = len(videos)
        pagecount = self._calc_pagecount(pag, page, limit)
        return {
            'list': videos,
            'page': page,
            'pagecount': pagecount,
            'limit': limit,
            'total': total,
        }

    def searchContent(self, key, quick, pg='1'):
        self._ensure()
        kw = _txt(key or u'').strip()
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        limit = 30
        if not kw:
            return {'list': [], 'page': page, 'pagecount': 1, 'limit': limit, 'total': 0}
        path = (u'/v1/browse/catalog?q=' + _q(kw, safe=u'')
                + u'&page=' + u'{0}'.format(page)
                + u'&limit=' + u'{0}'.format(limit))
        data = self._api_get(path)
        cards = []
        pag = {}
        if isinstance(data, dict):
            cards = data.get('cards', []) or []
            pag = data.get('pagination', {}) or {}
        videos = []
        for c in cards:
            v = self._parse_card(c)
            if v:
                videos.append(v)
        total = 0
        try:
            total = int(pag.get('total', 0) or 0)
        except Exception:
            total = 0
        if not total:
            total = len(videos)
        pagecount = self._calc_pagecount(pag, page, limit)
        return {
            'list': videos,
            'page': page,
            'pagecount': pagecount,
            'limit': limit,
            'total': total,
        }

    def _extract_episodes(self, episodes, provider_id=''):
        ep_list = []
        suffix = u'@@' + provider_id if provider_id else u''
        for ep in episodes:
            if not isinstance(ep, dict):
                continue
            ep_title = _txt(ep.get('title', '') or u'')
            if not ep_title:
                num = ep.get('number')
                if num is not None:
                    try:
                        ep_title = u'第{0}集'.format(int(num))
                    except Exception:
                        ep_title = u'播放'
                else:
                    ep_title = u'播放'
            token = _txt(ep.get('token', '') or u'').strip()
            if not token:
                continue
            ep_list.append(u'{0}${1}{2}'.format(ep_title, token, suffix))
        return ep_list

    def detailContent(self, ids):
        self._ensure()
        if isinstance(ids, _STR):
            ids = [ids]
        if not ids:
            return {'list': []}
        vid = _txt(ids[0] or u'').strip()
        if not vid:
            return {'list': []}
        data = self._api_get(u'/v1/catalog/' + _q(vid, safe=u''))
        if not data or 'id' not in data:
            return {'list': []}
        title = _txt(data.get('title', '') or u'')
        pic = self._cover(data.get('poster_url', '') or u'')
        content = _txt(data.get('description', '') or u'')
        actors = data.get('actors', []) or []
        if not isinstance(actors, list):
            actors = []
        actor_tags = u''.join([self._tag(a) for a in actors[:20] if _txt(a).strip()])
        directors = data.get('directors', []) or []
        if not isinstance(directors, list):
            directors = []
        director = u' / '.join([_txt(d) for d in directors[:10] if _txt(d).strip()])
        year = _txt(data.get('year', '') or u'')
        area = _txt(data.get('area', '') or u'')
        genres = data.get('genres', []) or []
        if not isinstance(genres, list):
            genres = []
        type_name = u' / '.join([_txt(g) for g in genres[:5] if _txt(g).strip()])
        tags = []
        for g in genres[:5]:
            t = self._tag(g)
            if t:
                tags.append(t)
        if area:
            t = self._tag(area)
            if t:
                tags.append(t)
        if year:
            t = self._tag(year)
            if t:
                tags.append(t)
        if tags:
            content = content + (u'\n' if content else u'') + u' '.join(tags)

        episodes = data.get('episodes', []) or []
        if not episodes:
            ep_data = self._api_get(u'/v1/catalog/' + _q(vid, safe=u'') + u'/episodes')
            if isinstance(ep_data, dict):
                episodes = ep_data.get('episodes', []) or []

        play_from = []
        play_url = []
        if episodes:
            first_token = u''
            for ep in episodes:
                if isinstance(ep, dict):
                    t = _txt(ep.get('token', '') or u'').strip()
                    if t:
                        first_token = t
                        break
            valid_lines = []
            if first_token:
                resolve_data = self._api_get(u'/v1/playback/resolve/' + _q(first_token, safe=u''))
                line_options = []
                if isinstance(resolve_data, dict):
                    line_options = resolve_data.get('line_options', []) or []
                seen_providers = set()
                for opt in line_options:
                    if not isinstance(opt, dict):
                        continue
                    if not opt.get('url'):
                        continue
                    pid = _txt(opt.get('provider_id', '') or u'')
                    if pid in seen_providers:
                        continue
                    seen_providers.add(pid)
                    valid_lines.append(opt)

                def _rank(o):
                    sel = 1 if o.get('selected') else 0
                    try:
                        w = int(o.get('preference_weight', 0) or 0)
                    except Exception:
                        w = 0
                    return (-sel, -w)

                valid_lines.sort(key=_rank)
                valid_lines = valid_lines[:12]
            if valid_lines:
                for line in valid_lines:
                    provider_name = _txt(line.get('provider_name', '') or line.get('label', '') or u'默认线路')
                    provider_id = _txt(line.get('provider_id', '') or u'')
                    ep_list = self._extract_episodes(episodes, provider_id)
                    if not ep_list:
                        continue
                    for nm, chunk in self._split_lines(provider_name, ep_list):
                        play_from.append(nm)
                        play_url.append(chunk)
            if not play_from:
                ep_list = self._extract_episodes(episodes)
                for nm, chunk in self._split_lines(u'默认线路', ep_list):
                    play_from.append(nm)
                    play_url.append(chunk)
        if not play_from:
            play_from.append(u'默认线路')
            play_url.append(u'播放$' + vid)

        result = [{
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': pic,
            'vod_content': content,
            'vod_actor': actor_tags,
            'vod_director': director,
            'vod_year': year,
            'vod_area': area,
            'vod_type': type_name,
            'vod_class': type_name,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }]
        return {'list': result}

    def playerContent(self, flag, id, vipFlags):
        self._ensure()
        raw_id = id
        if isinstance(raw_id, dict):
            raw_id = raw_id.get('url', '') or raw_id.get('id', '') or raw_id.get('vod_id', '') or u''
        elif isinstance(raw_id, (list, tuple)):
            raw_id = raw_id[0] if raw_id else u''
        raw_id = _txt(raw_id or u'').strip()
        if u'$' in raw_id:
            raw_id = raw_id.split(u'$')[-1]
        raw_id = raw_id.strip()
        token = raw_id
        selected_provider = u''
        if u'@@' in token:
            token, selected_provider = token.split(u'@@', 1)
        token = _txt(token or u'').strip()
        selected_provider = _txt(selected_provider or u'').strip()
        if not token:
            return {'parse': 1, 'url': self.site_url + u'/', 'header': dict(self.headers)}
        if token.startswith(u'http'):
            if u'.m3u8' in token or u'.mp4' in token:
                return {'parse': 0, 'url': token, 'header': self._play_headers()}
            return {'parse': 1, 'url': token, 'header': dict(self.headers)}
        # 剧集 token（实测为 av_... 形态，不是原稿假定的 YJ- 前缀）走 resolve 接口
        try:
            resolve_data = self._api_get(u'/v1/playback/resolve/' + _q(token, safe=u''))
        except Exception:
            resolve_data = {}
        line_options = []
        if isinstance(resolve_data, dict):
            line_options = resolve_data.get('line_options', []) or []
        if not line_options:
            return {'parse': 1, 'url': self.site_url + u'/', 'header': dict(self.headers)}

        def _sel(o):
            pid = _txt(o.get('provider_id', '') or u'')
            pname = _txt(o.get('provider_name', '') or u'')
            pf = _txt(o.get('play_from', '') or u'')
            if selected_provider and (pid == selected_provider or pf == selected_provider):
                return 0
            if flag and pname == _txt(flag):
                return 0
            return 1

        def _w(o):
            try:
                return -int(o.get('preference_weight', 0) or 0)
            except Exception:
                return 0

        direct = []
        tickets = []
        for o in line_options:
            if not isinstance(o, dict):
                continue
            raw_url = _txt(o.get('url', '') or u'')
            if not raw_url:
                continue
            kind = _txt(o.get('url_kind', '') or u'')
            if kind in (u'm3u8', u'mp4', u'hls') and raw_url.startswith(u'http'):
                direct.append(o)
            elif kind == u'resolve_ticket':
                tickets.append(o)
        direct.sort(key=lambda o: (_sel(o), _w(o)))
        tickets.sort(key=lambda o: (_sel(o), _w(o)))
        # 直链优先（无需二次请求），再走 ticket 解析
        for o in direct:
            raw_url = _txt(o.get('url', '') or u'')
            if raw_url and self._is_valid_video_url(raw_url):
                return {'parse': 0, 'url': raw_url, 'header': self._play_headers()}
        # ticket 线最多试 3 条，每条只发一次请求（resolve-line 偶发慢，避免叠加超时）
        for o in tickets[:3]:
            raw_url = _txt(o.get('url', '') or u'')
            ticket = raw_url.replace(u'resolve://', u'')
            if not ticket:
                continue
            payload = {
                'ticket': ticket,
                'line': _txt(o.get('playback_source_id', '') or u''),
                'provider_id': _txt(o.get('provider_id', '') or u''),
                'play_from': _txt(o.get('play_from', '') or u''),
            }
            try:
                line_data = self._api_post(u'/v1/playback/resolve-line', payload, retry=0)
            except Exception:
                continue
            line_info = {}
            if isinstance(line_data, dict):
                line_info = line_data.get('line', {}) or {}
            real_url = _txt(line_info.get('url', '') or u'')
            if real_url and self._is_valid_video_url(real_url):
                return {'parse': 0, 'url': real_url, 'header': self._play_headers()}
        return {'parse': 1, 'url': self.site_url + u'/', 'header': dict(self.headers)}
