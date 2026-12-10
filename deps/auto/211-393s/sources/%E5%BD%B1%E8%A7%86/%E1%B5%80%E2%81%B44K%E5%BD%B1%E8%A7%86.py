# -*- coding: utf-8 -*-
"""
=================================================
  4K影视 TVBox 源（T4 检修版）
  站点：https://www.4kvms.org（域名池自动切换）
  播放：HMAC-SHA256 签名直链（/video/play），直连优先 parse=0
  签名：s = HMAC_SHA256(key=secret_key, msg="dataid:t:secret_key")[:32]
        k = base64(XOR(userlink, "nbmovie2024secretkey"))，userlink 为 0 时 k=0
        t = now_ms + (nb-st - nb-plt)（无 meta 时 t = now_ms）
=================================================
"""

import os
import sys
import re
import time
import json
import base64

try:
    from urllib.parse import quote, urlencode, parse_qs
    from urllib.request import urlopen, Request, build_opener
    from urllib.error import HTTPError, URLError
    import http.client as _httpclient
except ImportError:
    from urllib import quote, urlencode
    from urlparse import parse_qs
    from urllib2 import urlopen, Request, build_opener, HTTPError, URLError
    import httplib as _httpclient

try:
    import zlib as _zlib
except Exception:
    _zlib = None

try:
    import hmac as _hmac_mod
    import hashlib as _hashlib_mod
    _HAS_HMAC = True
    try:
        _hashlib_mod.sha256(b'abc').hexdigest()
    except Exception:
        _HAS_HMAC = False
except Exception:
    _hmac_mod = None
    _hashlib_mod = None
    _HAS_HMAC = False

try:
    _STR = basestring
except NameError:
    _STR = str

try:
    _UNISTR = unicode
except NameError:
    _UNISTR = str


def _txt(s):
    if s is None:
        return u''
    if isinstance(s, _UNISTR):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode('utf-8')
        except Exception:
            return s.decode('utf-8', 'ignore')
    try:
        return _UNISTR(s)
    except Exception:
        try:
            return str(s).decode('utf-8', 'ignore')
        except Exception:
            return u''


def _log(msg):
    try:
        sys.stderr.write(u'[4kys] %s\n' % _txt(msg))
    except Exception:
        pass


def _to_bytes(s):
    if s is None:
        return b''
    if isinstance(s, bytes):
        return s
    try:
        return _txt(s).encode('utf-8')
    except Exception:
        return b''


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    try:
        return len(_txt(s).encode('utf-8'))
    except Exception:
        return len(_txt(s))


# ---------- 纯 Python SHA-256（仅当 hashlib/hmac 不可用时兜底；已对 FIPS 向量验通） ----------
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
_SHA256_H0 = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
             0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]


def _rotr32(x, n):
    return ((x >> n) | (x << (32 - n))) & 0xffffffff


def _sha256_pure_hex(data):
    b = bytearray(_to_bytes(data))
    ml = len(b)
    b.append(0x80)
    while (len(b) % 64) != 56:
        b.append(0)
    bitlen = ml * 8
    for i in range(7, -1, -1):
        b.append((bitlen >> (i * 8)) & 0xff)
    h = list(_SHA256_H0)
    for off in range(0, len(b), 64):
        w = [0] * 64
        for i in range(16):
            w[i] = ((b[off + 4 * i] << 24) | (b[off + 4 * i + 1] << 16) |
                    (b[off + 4 * i + 2] << 8) | b[off + 4 * i + 3])
        for i in range(16, 64):
            s0 = _rotr32(w[i - 15], 7) ^ _rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3)
            s1 = _rotr32(w[i - 2], 17) ^ _rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10)
            w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & 0xffffffff
        a, bb, c, d, e, f, g, hh = h
        for i in range(64):
            s1 = _rotr32(e, 6) ^ _rotr32(e, 11) ^ _rotr32(e, 25)
            ch = (e & f) ^ ((~e) & g)
            t1 = (hh + s1 + ch + _SHA256_K[i] + w[i]) & 0xffffffff
            s0 = _rotr32(a, 2) ^ _rotr32(a, 13) ^ _rotr32(a, 22)
            maj = (a & bb) ^ (a & c) ^ (bb & c)
            t2 = (s0 + maj) & 0xffffffff
            hh, g, f, e, d, c, bb, a = (g, f, e, (d + t1) & 0xffffffff,
                                        c, bb, a, (t1 + t2) & 0xffffffff)
        h = [(x + y) & 0xffffffff for x, y in zip(h, [a, bb, c, d, e, f, g, hh])]
    return u''.join(u'%08x' % x for x in h)


def _sha256_hex(data):
    if _HAS_HMAC:
        try:
            return _txt(_hashlib_mod.sha256(_to_bytes(data)).hexdigest())
        except Exception:
            pass
    return _sha256_pure_hex(data)


def _hmac_sha256_hex(key, msg):
    kb = _to_bytes(key)
    mb = _to_bytes(msg)
    if _HAS_HMAC:
        try:
            return _txt(_hmac_mod.new(kb, mb, _hashlib_mod.sha256).hexdigest())
        except Exception:
            pass
    # 手工 HMAC（纯 Python 兜底）
    if len(kb) > 64:
        hx = _sha256_pure_hex(kb)
        kb = bytes(bytearray([int(hx[i:i + 2], 16) for i in range(0, 64, 2)]))
    kb = kb + b'\x00' * (64 - len(kb))
    ipad = bytes(bytearray([c ^ 0x36 for c in bytearray(kb)]))
    opad = bytes(bytearray([c ^ 0x5c for c in bytearray(kb)]))
    inner = _sha256_pure_hex(ipad + mb)
    inner_bytes = bytearray([int(inner[i:i + 2], 16) for i in range(0, 64, 2)])
    return _sha256_pure_hex(opad + bytes(inner_bytes))


# ---------- HTTP（urllib 直连；返回类 requests 的 _Resp） ----------
class _Resp(object):
    def __init__(self, status_code=0, text=u'', content=b'', url=u'', headers=None):
        self.status_code = status_code
        self.text = text
        self.content = content
        self.url = url
        self.headers = headers or {}


def _gunzip(raw):
    if not raw:
        return raw
    if _zlib is None:
        return raw
    try:
        return _zlib.decompressobj(31).decompress(raw)
    except Exception:
        try:
            return _zlib.decompress(raw, 31)
        except Exception:
            return raw


def _http_get(url, headers=None, timeout=12):
    u = _txt(url)
    hdrs = {}
    if headers:
        for k, v in headers.items():
            hdrs[_txt(k)] = _txt(v)
    # URL 保持 str/unicode（py3 urlopen 不接受 bytes URL；py2 的 urllib2 可接 unicode 纯 ASCII URL）
    req = Request(u)
    for k, v in hdrs.items():
        try:
            req.add_header(k, v)
        except Exception:
            pass
    try:
        resp = urlopen(req, timeout=timeout)
    except HTTPError as e:
        try:
            body = e.read() or b''
        except Exception:
            body = b''
        return _Resp(status_code=e.code, text=_txt(body), content=body,
                     url=_txt(getattr(e, 'geturl', lambda: u)()), headers={})
    except Exception:
        raise
    try:
        raw = resp.read()
    except Exception as e:
        # IncompleteRead：用已读 partial 兜底；若是 gzip 体先解压再当正文
        partial = getattr(e, 'partial', b'') or b''
        if partial:
            raw = partial
        else:
            raise
    try:
        final_url = resp.geturl()
    except Exception:
        final_url = u
    ctype = u''
    try:
        info = resp.info()
        if info is not None:
            try:
                ctype = _txt(info.get('Content-Type', u''))
            except Exception:
                try:
                    ctype = _txt(info.getheader('Content-Type'))
                except Exception:
                    ctype = u''
            try:
                enc = _txt(info.get('Content-Encoding', u''))
            except Exception:
                enc = u''
            if not enc:
                try:
                    enc = _txt(info.getheader('Content-Encoding'))
                except Exception:
                    enc = u''
        else:
            enc = u''
    except Exception:
        enc = u''
    if enc and u'gzip' in enc.lower():
        raw = _gunzip(raw)
    charset = u'utf-8'
    m = re.search(u'charset=([A-Za-z0-9_\-]+)', ctype or u'')
    if m:
        charset = m.group(1)
    try:
        text = raw.decode(charset, 'ignore') if isinstance(raw, bytes) else _txt(raw)
    except Exception:
        text = _txt(raw)
    try:
        code = resp.getcode()
    except Exception:
        code = 200
    return _Resp(status_code=code, text=text, content=raw if isinstance(raw, bytes) else _to_bytes(raw),
                 url=_txt(final_url), headers={})


# ---------- BaseSpider 兜底 ----------
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def fetch(self, url, headers=None, **kw):
            kw.pop('timeout', None)
            return _http_get(url, headers=headers, timeout=12)


# ---------- 域名池（2026-11-05 通用方案：磁盘 last-good → 远程配置 → 内置候选 → 301 跟随） ----------
SITE_KEY = '4kys'
CONFIG_URL = ''
CONFIG_TTL = 6 * 3600
_BUILTIN_HOSTS = ['https://www.4kvms.org']
_BAD_HOSTS = set(['baidu.com', 'www.baidu.com', 'google.com', 'www.google.com',
                  'bing.com', 'www.bing.com', 'sogou.com', 'www.sogou.com'])
try:
    _POOL_DIR = os.path.join(os.environ.get('SPIDER_ROOT', '/sdcard/Download'), '.' + SITE_KEY + '_pool')
except Exception:
    _POOL_DIR = '/tmp/.' + SITE_KEY + '_pool'
_POOL_STATE = {'config_ts': 0, 'config_hosts': []}


def _ok_host(origin):
    if not origin:
        return False
    o = _txt(origin).strip().lower()
    m = re.match(u'^https?://([^/:]+)(?::([0-9]+))?/?$', o)
    if not m:
        return False
    host = m.group(1)
    if host in _BAD_HOSTS:
        return False
    if re.match(u'^[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+$', host):
        return True
    if re.match(u'^[a-z0-9][a-z0-9.-]*\\.[a-z]{2,}$', host):
        return True
    return False


def _pool_host_file():
    return os.path.join(_POOL_DIR, 'host')


def _read_last_good():
    try:
        with open(_pool_host_file(), 'rb') as f:
            h = _txt(f.read()).strip()
        return h if _ok_host(h) else u''
    except Exception:
        return u''


def _write_last_good(origin):
    try:
        if not _ok_host(origin):
            return
        if not os.path.isdir(_POOL_DIR):
            os.makedirs(_POOL_DIR)
        with open(_pool_host_file(), 'wb') as f:
            f.write(_txt(origin).strip().encode('utf-8'))
    except Exception:
        pass


def _fetch_config():
    if not CONFIG_URL:
        return list(_POOL_STATE['config_hosts'])
    now = time.time()
    if _POOL_STATE['config_hosts'] and now - _POOL_STATE['config_ts'] < CONFIG_TTL:
        return list(_POOL_STATE['config_hosts'])
    try:
        r = _http_get(CONFIG_URL, {'User-Agent': 'Mozilla/5.0'}, timeout=3)
        if r is None or getattr(r, 'status_code', 0) != 200:
            raise ValueError('config http')
        d = json.loads(_txt(r.text))
        hosts = d.get('sites', {}).get(SITE_KEY, {}).get('hosts', [])
        good = [h for h in hosts if _ok_host(h)]
        if good:
            _POOL_STATE['config_hosts'] = good
            _POOL_STATE['config_ts'] = now
    except Exception:
        pass
    return list(_POOL_STATE['config_hosts'])


def _pool_hosts():
    seen = []
    for h in [_read_last_good()] + _fetch_config() + list(_BUILTIN_HOSTS):
        if h and _ok_host(h) and h not in seen:
            seen.append(h)
    return seen


def _adopt_host(origin):
    try:
        if _ok_host(origin):
            _write_last_good(origin)
            return True
    except Exception:
        pass
    return False


def _note_final_url(final_url, current_origin):
    try:
        if not final_url:
            return False
        m = re.match(u'^(https?://[^/]+)', _txt(final_url).strip().lower())
        if not m:
            return False
        final_origin = m.group(1)
        if final_origin != _txt(current_origin).strip().lower() and _ok_host(final_origin):
            return _adopt_host(final_origin)
    except Exception:
        pass
    return False

class Spider(BaseSpider):
    host = 'https://www.4kvms.org'

    header = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }

    classes = [
        {'type_name': u'电影', 'type_id': '1'},
        {'type_name': u'电视剧', 'type_id': '2'},
        {'type_name': u'动漫', 'type_id': '3'},
        {'type_name': u'综艺', 'type_id': '4'},
    ]

    _filter_area = [
        {'n': u'全部', 'v': ''},
        {'n': u'中国大陆', 'v': '52'},
        {'n': u'中国香港', 'v': '14'},
        {'n': u'中国台湾', 'v': '21'},
        {'n': u'美国', 'v': '5'},
        {'n': u'日本', 'v': '11'},
        {'n': u'韩国', 'v': '12'},
        {'n': u'英国', 'v': '30'},
        {'n': u'法国', 'v': '6'},
        {'n': u'加拿大', 'v': '32'},
        {'n': u'泰国', 'v': '33'},
        {'n': u'印度', 'v': '34'},
    ]

    _filter_type = [
        {'n': u'全部', 'v': ''},
        {'n': u'剧情', 'v': '1'},
        {'n': u'动作', 'v': '10'},
        {'n': u'喜剧', 'v': '5'},
        {'n': u'爱情', 'v': '6'},
        {'n': u'科幻', 'v': '14'},
        {'n': u'悬疑', 'v': '2'},
        {'n': u'惊悚', 'v': '4'},
        {'n': u'恐怖', 'v': '3'},
        {'n': u'犯罪', 'v': '9'},
        {'n': u'奇幻', 'v': '12'},
        {'n': u'战争', 'v': '16'},
        {'n': u'动画', 'v': '11'},
        {'n': u'冒险', 'v': '18'},
        {'n': u'家庭', 'v': '19'},
        {'n': u'纪录', 'v': '20'},
        {'n': u'古装', 'v': '27'},
        {'n': u'灾难', 'v': '34'},
    ]

    _filter_year = [
        {'n': u'全部', 'v': ''},
        {'n': u'2026', 'v': '1'},
        {'n': u'2025', 'v': '3'},
        {'n': u'2024', 'v': '4'},
        {'n': u'2023', 'v': '56'},
        {'n': u'2022', 'v': '13'},
        {'n': u'2021', 'v': '2'},
        {'n': u'2020', 'v': '6'},
        {'n': u'2019', 'v': '8'},
        {'n': u'2018', 'v': '9'},
        {'n': u'2015-2010', 'v': '17'},
        {'n': u'2009-2000', 'v': '23'},
        {'n': u'更早', 'v': '24'},
    ]

    _filter_sort = [
        {'n': u'最新上映', 'v': 'update_time'},
        {'n': u'最受欢迎', 'v': 'hits'},
        {'n': u'评分最高', 'v': 'score'},
    ]

    _XOR_KEY = b'nbmovie2024secretkey'

    # ---------- 基础方法 ----------
    def getName(self):
        return u'4K影视'

    def init(self, extend=''):
        self.extend = extend or ''
        self._cur_origin = self.host

    def isVideoFormat(self, url):
        return any(x in _txt(url) for x in ['.m3u8', '.mp4', '.flv'])

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        pass

    def _origin(self):
        o = getattr(self, '_cur_origin', None)
        if o:
            return o
        hosts = _pool_hosts()
        if hosts:
            return hosts[0]
        return self.host

    # ---------- 请求（走域名池） ----------
    def _fetch_html(self, path):
        p = _txt(path)
        for origin in _pool_hosts():
            url = p if p.startswith('http') else _txt(origin) + p
            try:
                r = _http_get(url, headers=self.header, timeout=12)
            except Exception:
                continue
            if r is None:
                continue
            try:
                _note_final_url(getattr(r, 'url', u''), origin)
            except Exception:
                pass
            if getattr(r, 'status_code', 0) == 200:
                _adopt_host(origin)
                self._cur_origin = _txt(origin)
                return _txt(r.text)
        return u''

    def _fetch_json(self, path, referer=u''):
        p = _txt(path)
        hdrs = dict(self.header)
        hdrs['Accept'] = 'application/json, text/javascript, */*; q=0.01'
        if referer:
            hdrs['Referer'] = _txt(referer)
        for origin in _pool_hosts():
            url = p if p.startswith('http') else _txt(origin) + p
            try:
                r = _http_get(url, headers=hdrs, timeout=12)
            except Exception:
                continue
            if r is None:
                continue
            try:
                _note_final_url(getattr(r, 'url', u''), origin)
            except Exception:
                pass
            if getattr(r, 'status_code', 0) == 200:
                _adopt_host(origin)
                self._cur_origin = _txt(origin)
                try:
                    return json.loads(_txt(r.text))
                except Exception:
                    return None
        return None

    # ---------- 图片处理 ----------
    def _wrap_pic(self, pic_url):
        if not pic_url:
            return u''
        pic_url = _txt(pic_url).strip()
        if pic_url.startswith((u'"', u"'")) and pic_url.endswith((u'"', u"'")):
            pic_url = pic_url[1:-1]
        pic_url = pic_url.replace(u'&amp;', u'&')
        if pic_url.startswith(u'//'):
            pic_url = u'https:' + pic_url
        elif not pic_url.startswith((u'http://', u'https://')):
            if pic_url.startswith(u'/'):
                pic_url = self._origin() + pic_url
            else:
                pic_url = self._origin() + u'/' + pic_url
        return pic_url

    def _tag_list(self, raw, sep=u'/'):
        out = []
        if not raw:
            return u''
        for part in _txt(raw).split(sep):
            name = part.strip()
            if not name:
                continue
            out.append(u'[a=cr:{"name":"%s"}/]%s[/a]' % (name, name))
        return u' '.join(out)

    # ---------- 首页 ----------
    def homeContent(self, filter):
        filters = {}
        for c in self.classes:
            tid = c['type_id']
            filters[tid] = [
                {'key': 'areas', 'name': u'地区', 'value': self._filter_area},
                {'key': 'types', 'name': u'类型', 'value': self._filter_type},
                {'key': 'years', 'name': u'年份', 'value': self._filter_year},
                {'key': 'sort_by', 'name': u'排序', 'value': self._filter_sort},
            ]
        vod_list = []
        try:
            html = self._fetch_html(u'/')
            vod_list = self._parse_cards(html)[:30]
        except Exception:
            vod_list = []
        return {'class': self.classes, 'filters': filters, 'list': vod_list}

    def homeVideoContent(self):
        try:
            html = self._fetch_html(u'/')
            vod_list = self._parse_cards(html)
            return {'list': vod_list[:30]}
        except Exception:
            return {'list': []}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            ext = {}
            if extend:
                if isinstance(extend, dict):
                    ext = extend
                elif isinstance(extend, _STR):
                    try:
                        ext = json.loads(_txt(extend))
                    except Exception:
                        ext = {}
            areas = _txt(ext.get('areas', u''))
            types = _txt(ext.get('types', u''))
            years = _txt(ext.get('years', u''))
            sort_by = _txt(ext.get('sort_by', u'update_time') or u'update_time')
            params = {}
            if tid:
                params['classify'] = _txt(tid)
            if areas:
                params['areas'] = areas
            if types:
                params['types'] = types
            if years:
                params['years'] = years
            if sort_by:
                params['sort_by'] = sort_by
            if pg > 1:
                params['page'] = str(pg)
            url = u'/filter?' + urlencode(params)
            html = self._fetch_html(url)
            vod_list = self._parse_cards(html)
            pagecount = self._parse_pagecount(html)
            return {
                'page': pg,
                'pagecount': pagecount,
                'limit': len(vod_list),
                'total': pagecount * 24,
                'list': vod_list,
            }
        except Exception:
            return {'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0, 'list': []}

    def _parse_pagecount(self, html):
        try:
            m = re.search(u'共\s*(\d+)\s*页', _txt(html))
            if m:
                return int(m.group(1))
            nums = []
            for nm in re.finditer(u'[?&]page=(\d+)', _txt(html)):
                try:
                    nums.append(int(nm.group(1)))
                except Exception:
                    pass
            if nums:
                return max(nums)
        except Exception:
            pass
        return 1

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            vod_id = ids[0] if isinstance(ids, list) else _txt(ids)
            vod_id = _txt(vod_id)
            html = self._fetch_html(u'/play/%s' % vod_id)

            vod_name = u''
            title_match = re.search(u'<title>(.*?)</title>', html, re.S)
            if title_match:
                vod_name = _txt(title_match.group(1)).strip()
                vod_name = re.sub(u'\s*-\s*第\d+集.*$', u'', vod_name)
                vod_name = re.sub(u'\s*-?\s*4k影视.*$', u'', vod_name, flags=re.I)

            vod_pic = u''
            og = re.search(u'<meta\s+property="og:image"\s+content="([^"]*)"', html)
            if og:
                vod_pic = og.group(1)
            if not vod_pic:
                poster_m = re.search(u'data-poster="([^"]*)"', html)
                if poster_m:
                    vod_pic = poster_m.group(1)
            vod_pic = self._wrap_pic(vod_pic)

            vod_content = u''
            desc_m = re.search(u'<meta\s+name="description"\s+content="([^"]*)"', html)
            if desc_m:
                vod_content = _txt(desc_m.group(1)).strip()

            vod_class = vod_year = vod_area = vod_director = vod_actor = u''
            info_re = re.compile(
                u'<div class="col-span-1 text-gray-500">(.*?)</div>\s*<div class="col-span-2 text-gray-300">(.*?)</div>',
                re.S)
            for im in info_re.finditer(html):
                label = _txt(im.group(1)).strip()
                value = re.sub(u'<[^>]+>', u'', _txt(im.group(2))).strip()
                if label == u'导演':
                    vod_director = value
                elif label == u'主演':
                    vod_actor = value
                elif label == u'类型':
                    vod_class = value
                elif label == u'地区':
                    vod_area = value
                elif label == u'上映':
                    year_m = re.search(u'(20\d{2})', value)
                    if year_m:
                        vod_year = year_m.group(1)

            # 选集：按 data-line 分组
            line_eps = {}
            ep_re = re.compile(
                u'href="(/play/[^"]+)"((?:(?!</a>).)*?)'
                u'data-line="(\d+)"\s+data-episode="(\d+)"\s+dataid="(\d+)"',
                re.S)
            for em in ep_re.finditer(html):
                href = _txt(em.group(1))
                line = _txt(em.group(3))
                ep = _txt(em.group(4))
                dataid = _txt(em.group(5))
                dataid_pos = html.find(u'dataid="%s"' % dataid)
                clean_name = u''
                if dataid_pos >= 0:
                    end_pos = html.find(u'</a>', dataid_pos)
                    if end_pos < 0:
                        end_pos = dataid_pos + 500
                    ep_inner = html[dataid_pos:end_pos]
                    span_m = re.search(u'<span[^>]*>(.*?)</span>', ep_inner, re.S)
                    if span_m:
                        clean_name = re.sub(u'<[^>]+>', u'', _txt(span_m.group(1))).strip()
                if not clean_name:
                    clean_name = u'第%s集' % ep
                elif clean_name.isdigit():
                    clean_name = u'第%s集' % clean_name
                if line not in line_eps:
                    line_eps[line] = []
                line_eps[line].append(u'%s$%s|%s' % (clean_name, dataid, href))

            play_from_list = []
            play_url_list = []
            for line in sorted(line_eps.keys()):
                eps = line_eps[line]
                if not eps:
                    continue
                line_name = u'线路%s' % line
                for chunk in self._split_play(eps):
                    play_from_list.append(line_name)
                    play_url_list.append(chunk)

            if not play_from_list:
                play_from_list.append(u'4K影视')
                play_url_list.append(u'播放$/play/%s' % vod_id)

            vod = {
                'vod_id': vod_id,
                'vod_name': vod_name,
                'vod_pic': vod_pic,
                'type_name': vod_class or u'4K影视',
                'vod_year': vod_year,
                'vod_area': vod_area,
                'vod_actor': self._tag_list(vod_actor),
                'vod_director': vod_director,
                'vod_content': vod_content,
                'vod_remarks': u'',
                'vod_play_from': u'$$$'.join(play_from_list),
                'vod_play_url': u'$$$'.join(play_url_list),
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def _split_play(self, eps):
        # 每线按 utf-8 字节 ≤1900B 分段，同名重复
        chunks = []
        cur = []
        cur_len = 0
        for ep in eps:
            n = _blen(ep) + (1 if cur else 0)
            if cur and cur_len + n > 1900:
                chunks.append(u'#'.join(cur))
                cur = [ep]
                cur_len = _blen(ep)
            else:
                cur.append(ep)
                cur_len += n
        if cur:
            chunks.append(u'#'.join(cur))
        return chunks

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg=1):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            encoded_key = quote(_to_bytes(_txt(key)))
            search_path = u'/search?q=%s' % _txt(encoded_key)
            if pg > 1:
                search_path += u'&page=%d' % pg
            html = self._fetch_html(search_path)
            vod_list = self._parse_cards(html)
            return {
                'list': vod_list[:30],
                'page': pg,
                'pagecount': 1,
            }
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1}

    def searchContentPage(self, key, quick, pg=1):
        return self.searchContent(key, quick, pg)

    # ---------- 播放（HMAC-SHA256 签名直链） ----------
    def playerContent(self, flag, id, vipFlags):
        play_url = self._origin() + u'/'
        try:
            play_id = _txt(id or u'')
            dataid = u''
            vod_slug = u''
            if u'|' in play_id:
                head, tail = play_id.split(u'|', 1)
                if u'$' in head:
                    dataid = head.split(u'$', 1)[1].strip()
                elif head.strip().isdigit():
                    dataid = head.strip()
                m = re.search(u'/play/([A-Za-z0-9\-]+)', tail)
                if m:
                    vod_slug = m.group(1)
                elif tail.strip():
                    vod_slug = tail.strip()
            elif u'/play/' in play_id:
                m = re.search(u'/play/([A-Za-z0-9\-]+)', play_id)
                if m:
                    vod_slug = m.group(1)
            else:
                vod_slug = play_id.strip()
            if not vod_slug:
                return {'parse': 1, 'url': play_url, 'header': dict(self.header)}

            play_url = self._origin() + u'/play/' + vod_slug
            t_fetch = int(time.time() * 1000)
            html = self._fetch_html(u'/play/%s' % vod_slug)
            if not dataid:
                did_m = re.search(u'dataid="(\d+)"', html or u'')
                if did_m:
                    dataid = did_m.group(1)
            userlink = u'0'
            ul_m = re.search(u"userlink:'([^']+)'", html or u'')
            if ul_m:
                userlink = ul_m.group(1)
            nb_st = u''
            nb_m = re.search(u'id="nb-st"\s+content="([^"]+)"', html or u'')
            if nb_m:
                nb_st = nb_m.group(1)

            m3u8 = self._play_m3u8(dataid, vod_slug, userlink, nb_st, t_fetch)
            if m3u8:
                return {
                    'parse': 0,
                    'url': m3u8,
                    'header': {
                        'User-Agent': self.header['User-Agent'],
                        'Referer': play_url,
                    },
                }
            return {
                'parse': 1,
                'url': play_url,
                'header': {
                    'User-Agent': self.header['User-Agent'],
                    'Referer': self._origin() + u'/',
                },
            }
        except Exception:
            return {
                'parse': 1,
                'url': play_url,
                'header': {
                    'User-Agent': self.header['User-Agent'],
                    'Referer': self._origin() + u'/',
                },
            }

    def _xor_k(self, userlink):
        u = _txt(userlink or u'')
        if not u or u == u'0':
            return u'0'
        data = _to_bytes(u)
        key = self._XOR_KEY
        out = bytearray()
        for i in range(len(data)):
            b = data[i]
            if isinstance(b, _STR):
                b = ord(b)
            kb = key[i % len(key)]
            if isinstance(kb, _STR):
                kb = ord(kb)
            out.append(b ^ kb)
        try:
            enc = base64.b64encode(bytes(out))
        except Exception:
            enc = base64.b64encode(str(out))
        return _txt(enc)

    def _build_play_url(self, dataid, slug, userlink, t):
        v = _txt(slug)
        msg = u'%s:%s:%s' % (_txt(dataid), _txt(str(t)), v)
        s = _hmac_sha256_hex(_to_bytes(v), _to_bytes(msg))[:32]
        k = self._xor_k(userlink)
        # 与站内 WASM 一致：k 原样拼进 URL，不做 quote
        return u'/video/play?p=%s&v=%s&q=1080&s=%s&t=%s&k=%s' % (
            _txt(dataid), v, s, _txt(str(t)), k)

    def _play_m3u8(self, dataid, slug, userlink, nb_st, t_fetch_ms=None):
        if not dataid or not slug:
            return u''
        now_ms = int(time.time() * 1000)
        skew = 0
        if nb_st and _txt(nb_st).isdigit():
            try:
                base = t_fetch_ms if t_fetch_ms else now_ms
                skew = int(nb_st) - int(base)
            except Exception:
                skew = 0
        referer = self._origin() + u'/play/' + _txt(slug)
        for attempt in (0, 1):
            if attempt == 0:
                t = now_ms + skew
            else:
                t = int(time.time() * 1000)
            path = self._build_play_url(dataid, slug, userlink, t)
            data = self._fetch_json(path, referer=referer)
            if not data:
                continue
            try:
                if data.get('code') != 200:
                    continue
                qurls = data.get('data', {}).get('quality_urls', []) or []
            except Exception:
                continue
            best = u''
            best_br = -1
            for q in qurls:
                try:
                    if not isinstance(q, dict):
                        continue
                    if q.get('locked'):
                        continue
                    u = _txt(q.get('url') or u'')
                    if not u or u == u'1':
                        continue
                    br = q.get('bitrate') or 0
                    try:
                        br = int(br)
                    except Exception:
                        br = 0
                    if br > best_br:
                        best_br = br
                        best = u
                except Exception:
                    continue
            if best:
                return best
            if qurls:
                return u''
        return u''

    # ---------- 本地代理 ----------
    def localProxy(self, param):
        try:
            if isinstance(param, _STR):
                param_dict = parse_qs(param)
            else:
                param_dict = param
            do = param_dict.get('do', '')
            if isinstance(do, list):
                do = do[0] if do else ''
            if do == 'img':
                url = param_dict.get('url', '')
                if isinstance(url, list):
                    url = url[0] if url else ''
                if url:
                    try:
                        url = base64.urlsafe_b64decode(_to_bytes(url)).decode('utf-8')
                    except Exception:
                        pass
                    if url:
                        headers = {
                            'User-Agent': self.header['User-Agent'],
                            'Referer': self._origin() + '/',
                            'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                        }
                        r = _http_get(url, headers=headers, timeout=12)
                        content_type = ''
                        if hasattr(r, 'headers') and r.headers:
                            ct = r.headers.get('Content-Type', '')
                            if ct and 'image' in ct:
                                content_type = ct
                        if not content_type:
                            if '.png' in url:
                                content_type = 'image/png'
                            elif '.webp' in url:
                                content_type = 'image/webp'
                            elif '.gif' in url:
                                content_type = 'image/gif'
                            else:
                                content_type = 'image/jpeg'
                        content = r.content if hasattr(r, 'content') else _to_bytes(r.text)
                        return [200, content_type, content, {}]
        except Exception:
            pass
        return [404, 'text/plain', '', {}]

    # ---------- 卡片解析 ----------
    def _parse_cards(self, html):
        vod_list = []
        seen = set()
        html = _txt(html)

        card_re = re.compile(
            u'<div[^>]*class="[^"]*movie-card[^"]*"[^>]*data-vod-id="([^"]*)"')
        card_opens = list(card_re.finditer(html))

        for i, m in enumerate(card_opens):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            start = m.end()
            if i + 1 < len(card_opens):
                end = card_opens[i + 1].start()
            else:
                end = min(start + 3000, len(html))
            inner = html[start:end]
            name = u''
            h3_m = re.search(u'<h3[^>]*>(.*?)</h3>', inner, re.S)
            if h3_m:
                name = re.sub(u'<[^>]+>', u'', _txt(h3_m.group(1))).strip()
            if not name:
                alt_m = re.search(u'alt="([^"]*)"', inner)
                if alt_m:
                    name = _txt(alt_m.group(1)).strip()
            pic_url = u''
            for ds_m in re.finditer(u'data-src="([^"]+)"', inner):
                url = ds_m.group(1)
                if 'placeholder' not in url and 'static/images' not in url:
                    pic_url = url
                    break
            pic_url = self._wrap_pic(pic_url)
            remark = u''
            score_m = re.search(u'text-green-500[^>]*>([^<]+)', inner)
            if score_m:
                score = _txt(score_m.group(1)).strip()
                if score and score.replace(u'.', u'').isdigit():
                    remark = score
            if not remark:
                year_m = re.search(u'text-gray-400[^>]*>(20\d{2})', inner)
                if year_m:
                    remark = year_m.group(1)
            vod_list.append({
                'vod_id': vid,
                'vod_name': name or vid,
                'vod_pic': pic_url,
                'vod_remarks': remark,
            })

        if not vod_list:
            # 搜索页：<a href="/play/xxx" data-vod="..." class="block">
            search_re = re.compile(
                u'<a\s+href="(/play/([a-zA-Z0-9-]+))"[^>]*class="block">')
            search_matches = list(search_re.finditer(html))
            for i, m in enumerate(search_matches):
                href = m.group(1)
                vid = m.group(2)
                if vid in seen:
                    continue
                seen.add(vid)
                start = m.end()
                if i + 1 < len(search_matches):
                    end = search_matches[i + 1].start()
                else:
                    end = min(start + 1500, len(html))
                inner = html[start:end]
                name = u''
                alt_m = re.search(u'alt="([^"]*)"', inner)
                if alt_m:
                    name = _txt(alt_m.group(1)).strip()
                if not name:
                    h3_m = re.search(u'<h3[^>]*>(.*?)</h3>', inner, re.S)
                    if h3_m:
                        name = re.sub(u'<[^>]+>', u'', _txt(h3_m.group(1))).strip()
                pic_url = u''
                ds_m = re.search(u'data-src="([^"]+)"', inner)
                if ds_m:
                    url = ds_m.group(1)
                    if 'placeholder' not in url and 'static/images' not in url:
                        pic_url = url
                if not pic_url:
                    src_m = re.search(u'<img[^>]*\ssrc="([^"]+)"', inner)
                    if src_m:
                        url = src_m.group(1)
                        if 'placeholder' not in url and 'static/images' not in url:
                            pic_url = url
                pic_url = self._wrap_pic(pic_url)
                remark = u''
                year_m = re.search(u'>(20\d{2})<', inner)
                if year_m:
                    remark = year_m.group(1)
                vod_list.append({
                    'vod_id': vid,
                    'vod_name': name or vid,
                    'vod_pic': pic_url,
                    'vod_remarks': remark,
                })

        if not vod_list:
            pattern3 = re.compile(u'href="/play/([a-zA-Z0-9-]+)"', re.S)
            matches3 = list(pattern3.finditer(html))
            for i, m in enumerate(matches3):
                vid = m.group(1)
                if vid in seen:
                    continue
                seen.add(vid)
                start = max(0, m.start() - 200)
                if i + 1 < len(matches3):
                    end = matches3[i + 1].start()
                else:
                    end = min(m.end() + 800, len(html))
                context = html[start:end]
                name = u''
                alt_m = re.search(u'alt="([^"]*)"', context)
                if alt_m:
                    name = _txt(alt_m.group(1)).strip()
                pic_url = u''
                ds_m = re.search(u'data-src="([^"]+)"', context)
                if ds_m:
                    url = ds_m.group(1)
                    if 'placeholder' not in url and 'static/images' not in url:
                        pic_url = url
                pic_url = self._wrap_pic(pic_url)
                vod_list.append({
                    'vod_id': vid,
                    'vod_name': name or vid,
                    'vod_pic': pic_url,
                    'vod_remarks': '',
                })

        return vod_list
