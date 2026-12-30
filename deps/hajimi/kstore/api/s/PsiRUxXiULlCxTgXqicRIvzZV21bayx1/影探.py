import base64
import hashlib
import hmac
import json
import os
import re
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
try:
    from base.spider import Spider as BaseSpider
except Exception:

    class BaseSpider(object):

        def init(self, extend=''):
            pass

def _fix_url(u):
    if not u:
        return u
    try:
        return re.sub('[^\\x00-\\x7f]', lambda m: ''.join(('%%%02X' % b for b in m.group(0).encode('utf-8'))), u)
    except Exception:
        return u
_SHARED_CACHE = {'detail': {}, 'pan': {}, 'home': {}, 'lines': {}, 'bad_lines': {}, 'bad_urls': {}, 'url_ok': {}, 'yt_home': {}}

def _cap_cache(d, cap=600):
    try:
        while len(d) > cap:
            for k in list(d)[:max(1, cap // 3)]:
                d.pop(k, None)
    except Exception:
        pass
_GATE = threading.Semaphore(4)
_GATE_LOCK = threading.Lock()
_LAST_REQ = [0.0]
_MIN_GAP = 0.15

def _throttle():
    import time as _t
    with _GATE:
        with _GATE_LOCK:
            gap = _t.time() - _LAST_REQ[0]
            if gap < _MIN_GAP:
                _t.sleep(_MIN_GAP - gap)
            _LAST_REQ[0] = _t.time()

def _enc_play(*parts):
    q = lambda x: urllib.parse.quote(str(x if x is not None else ''), safe='')
    return '|'.join((q(p) for p in parts))

def _dec_play(raw):
    raw = str(raw or '')
    if '$' in raw:
        raw = raw.split('$', 1)[1]
    parts = [urllib.parse.unquote(p) for p in raw.split('|')]
    if parts and parts[0] == 'nx' and (len(parts) >= 2):
        return parts
    if parts and parts[0] == 'nxm' and (len(parts) >= 3):
        return parts
    if len(parts) >= 3 and parts[0] == 'yt':
        return parts
    return []
YT_CMS_HOST = 'http://fkcms.lyyytv.cn'
YT_CMS_CANDIDATES = (('fkcms.lyyytv.cn', None), ('fkcms.lyyytv.cn', '103.236.87.68'), ('ytcms.lyyytv.cn', None), ('cms.lyyytv.cn', None), ('ytcms.lygdyy.cn', None), ('cms.lygdyy.cn', None), ('www.lyyytv.cn', None), ('api.lyyytv.cn', None), ('app.lyyytv.cn', None), ('www.lygdyy.cn', None), ('yzf.lygdyy.cn', None), ('ytcms.lyyytv.cn', '121.205.88.73'), ('cms.lyyytv.cn', '121.205.88.73'), ('www.lyyytv.cn', '121.205.88.73'), ('ytcms.lyyytv.cn', '64.90.22.52'), ('cms.lyyytv.cn', '64.90.22.52'), ('ytcms.lyyytv.cn', '114.66.51.163'), ('cms.lyyytv.cn', '114.66.51.163'), ('yzf.lygdyy.cn', '114.66.51.163'))
YT_CMS_SCHEMES = ('http', 'https')
YT_CMS_PROBE_BUDGET = 18.0
YT_CMS_FAIL_COOLDOWN = 30.0
YT_CMS_LIVE_TTL = 600
_YT_LIVE = {'cand': None, 'at': 0.0}
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

def _http_response(raw):
    head, _, body = raw.partition(b'\r\n\r\n')
    if b'chunked' in head.lower():
        out = b''
        buf = body
        while True:
            i = buf.find(b'\r\n')
            if i < 0:
                break
            try:
                n = int(buf[:i].split(b';')[0].strip(), 16)
            except Exception:
                break
            if n == 0:
                break
            out += buf[i + 2:i + 2 + n]
            buf = buf[i + 2 + n + 2:]
        body = out
    m = re.match(b'HTTP/1\\.[01] (\\d+)', head)
    return (int(m.group(1)) if m else 0, body)

def _raw_get(host, path, ip=None, scheme='http', headers=None, timeout=10, port=None):
    try:
        port = port or (443 if scheme == 'https' else 80)
        s = socket.create_connection((ip or host, port), timeout=timeout)
        if scheme == 'https':
            s = CTX.wrap_socket(s, server_hostname=host)
        hd = ['GET %s HTTP/1.1' % path, 'Host: %s' % host, 'User-Agent: okhttp/4.1.0', 'Accept: */*', 'Connection: close']
        for k, v in (headers or {}).items():
            hd.append('%s: %s' % (k, v))
        s.sendall(('\r\n'.join(hd) + '\r\n\r\n').encode())
        data = b''
        while True:
            try:
                c = s.recv(65536)
            except Exception:
                break
            if not c:
                break
            data += c
            if len(data) > 8 * 1024 * 1024:
                break
        s.close()
        return _http_response(data)
    except Exception:
        return (0, b'')
YT_PARSE_APIS = ('http://4kzj.lyyytv.cn/api/index?appid=10001&videoUrl=', 'http://fys.lyyytv.cn/api/index?appid=10001&videoUrl=', 'http://yjy.lyyytv.cn/api/index?appid=10001&videoUrl=')
YT_PARSE_COMBOS = ((0, 9), (1, 13), (2, 9), (1, 7), (1, 5), (1, 8))
YT_PARSE_HEADERS = {'User-Agent': 'okhttp/4.12.0', 'Accept-Encoding': 'identity'}
YT_PLAYER_HEADERS = {'User-Agent': 'Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36', 'Accept': '*/*'}
YT_DESKTOP_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
_YT_dead_pids = {}
_YT_dead_ttl = 300
_YT_fail_cache = {}
from Crypto.Cipher import AES as _AES
from Crypto.Util.Padding import unpad as _unpad

def _aes_cbc_decrypt(key, iv, data):
    try:
        return _unpad(_AES.new(key, _AES.MODE_CBC, iv).decrypt(data), 16)
    except Exception:
        return b''

def _yt_http(url, timeout=12):
    try:
        req = urllib.request.Request(url, headers=YT_PARSE_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return (r.status, r.read().decode('utf-8', 'ignore'))
    except Exception:
        return (0, '')

def _yt_find_url(v):
    if not isinstance(v, dict):
        return ''
    for k in ('url', 'playUrl', 'link'):
        x = v.get(k)
        if x:
            return str(x).strip()
    return _yt_find_url(v.get('data'))

def _yt_resolve(body):
    body = (body or '').strip()
    if not body:
        return ''
    cand = body
    if body.startswith('{'):
        try:
            parsed = json.loads(body)
            found = _yt_find_url(parsed)
            if found:
                cand = found
        except Exception:
            pass
    if cand.startswith('https://baidu.con/'):
        rest = cand[len('https://baidu.con/'):]
        if len(rest) <= 16:
            return ''
        key = rest[:16].encode('utf-8')
        try:
            enc = base64.b64decode(rest[16:])
            plain = _aes_cbc_decrypt(key, key, enc)
            if plain:
                r = plain.decode('utf-8', errors='replace').strip()
                if r.startswith('http'):
                    return r
        except Exception:
            pass
        return ''
    if cand.startswith('http'):
        return cand
    return ''
# ---------------------------------------------------------------- 站方加密链接 lvdou+
# 站方 CMS 里除每条线路第 1 集外，其余集都是 "lvdou+<base64>" 形式：
#   base64url 解码后 = IV(16 字节, 全站固定) + AES-CBC 密文(64 字节)
#   密钥只存在于影探 APP 内部，CMS/解析口都解不开（解析口一律返回"解析失败"）。
#   下面留了钩子：填入密钥（16/24/32 字节明文，或 32 位 hex）即可自动启用解密。
LVDOU_KEY = ''          # ← 填密钥即可启用（留空 = 未启用）
LVDOU_IV = bytes.fromhex('6e9b4029c74c50a56429b59f9e09f3f5')

def _lvdou_key_bytes():
    k = (LVDOU_KEY or '').strip()
    if not k:
        return b''
    if len(k) == 32 and re.fullmatch(r'[0-9a-fA-F]{32}', k):
        return bytes.fromhex(k)
    return k.encode('utf-8')

def _lvdou_decrypt(src):
    '''lvdou+ 密文 -> 明文播放地址；没有密钥或解不开时返回空串'''
    if not isinstance(src, str) or not src.startswith('lvdou+'):
        return ''
    key = _lvdou_key_bytes()
    if len(key) not in (16, 24, 32):
        return ''
    rest = src[len('lvdou+'):]
    try:
        raw = base64.urlsafe_b64decode(rest + '=' * ((4 - len(rest) % 4) % 4))
    except Exception:
        return ''
    if len(raw) <= 16:
        return ''
    iv, ct = raw[:16], raw[16:]
    if len(ct) % 16:
        return ''
    try:
        plain = _aes_cbc_decrypt(key, iv, ct) or _aes_cbc_decrypt(key, LVDOU_IV, ct)
        if plain:
            r = plain.decode('utf-8', 'ignore').strip()
            if r.startswith('http'):
                return r
    except Exception:
        pass
    return ''

_NX_COMBOS = (('http://4kzj.lyyytv.cn/api/index?appid=10001&videoUrl=', 10),)
_NX_CLOUD_OK = ('pan.wo.cn', 'cmecloud.cn', 'myqcloud.com', 'aliyuncs.com', 'telecomjs.com', 'qnlycc.cn')

def _nx_src(url):
    m = re.search('^(https?://[^/]+)/d/file/([0-9a-f]{32,34})/', url or '', re.I)
    if not m:
        return ''
    host = m.group(1).replace('lyyytw.cn', 'lyyytv.cn')
    # 保留原文件名(集名)，换链口按文件名定位到具体分集
    fname = str(url or '').rstrip('/').rsplit('/', 1)[-1]
    if not fname or '.' not in fname:
        fname = 'v.mp4'
    return '%s/d/file/%s/%s' % (host, m.group(2)[-32:], fname)

def _nx_link_alive(u, timeout=4):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'okhttp/4.12.0', 'Range': 'bytes=0-63'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            head = r.read(48)
            ct = (r.headers.get('Content-Type') or '').lower()
            if r.status not in (200, 206):
                return False
            if 'text' in ct and b'"' not in head[:20]:
                return False
            return True
    except urllib.error.HTTPError:
        return False
    except Exception:
        return True
_NX_PROXY_POOL = []
_NX_PROXY_AT = 0.0

def _nx_proxies(refresh=False):
    global _NX_PROXY_POOL, _NX_PROXY_AT
    if not refresh and _NX_PROXY_POOL and (time.time() - _NX_PROXY_AT < 600):
        return _NX_PROXY_POOL
    pool = []
    try:
        req = urllib.request.Request('https://proxylist.geonode.com/api/proxy-list?country=CN&protocols=http%2Chttps&limit=40&page=1&sort_by=lastChecked&sort_type=desc', headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as r:
            for it in json.loads(r.read().decode('utf-8', 'replace')).get('data') or []:
                if it.get('ip') and it.get('port'):
                    pool.append('%s:%s' % (it['ip'], it['port']))
    except Exception:
        pass
    _NX_PROXY_POOL = pool
    _NX_PROXY_AT = time.time()
    return pool
_NX_CT = {}

def _nx_real_ct(head, url):
    if not head:
        return ''
    if head[:4] == b'\x1aE\xdf\xa3':
        return 'video/x-matroska'
    if b'ftyp' in head[:16]:
        return 'video/mp4'
    if head[:3] == b'FLV':
        return 'video/x-flv'
    if head[:1] == b'G':
        return 'video/mp2t'
    return ''

class _NxDissect(object):
    _inst = None
    _cLock = threading.Lock()

    @classmethod
    def instance(cls):
        with cls._cLock:
            if cls._inst is None:
                cls._inst = cls()
            return cls._inst

    def __init__(self):
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = threading.Lock()
        self.pump_w = 24

    def _ensure_server(self):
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
                    outer._handle(self)

                def do_GET(self):
                    outer._handle(self)

            class _S(_ss.ThreadingMixIn, _hs.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True
            self._srv = _S(('127.0.0.1', 0), _H)
            self._port = self._srv.server_address[1]
            threading.Thread(target=self._srv.serve_forever, kwargs={'poll_interval': 0.2}, daemon=True).start()
            return True
        except Exception:
            self._srv = None
            return False

    def register(self, url, refresh=None, parallel=None, chunk=262144):
        if not url or not self._ensure_server():
            return ''
        par = max(1, min(64, int(parallel or self.pump_w or 24)))
        with self._lock:
            self._seq += 1
            sid = '%08x' % (self._seq * 2654435761 & 4294967295)
            self._items[sid] = {'url': url, 'refresh': refresh, 'size': 0, 'shift': 0, 'ctype': '', 'parallel': par, 'chunk': max(65536, int(chunk or 262144)), 'ready': False, 'init_lock': threading.Lock(), 'refresh_lock': threading.Lock(), 'refreshed_at': 0.0}
            if len(self._items) > 64:
                for k in list(self._items.keys())[:32]:
                    self._items.pop(k, None)
        return 'http://127.0.0.1:%d/r/%s' % (self._port, sid)

    @staticmethod
    def _sniff_head(head, url):
        shift, ctype = (0, '')
        if head:
            i = head.find(b'\x1aE\xdf\xa3', 0, 48)
            j = head.find(b'ftyp', 0, 48)
            if j >= 4 and (not 8 <= int.from_bytes(head[j - 4:j], 'big') <= 64):
                j = -1
            if i >= 0 and (j < 4 or i <= j - 4):
                shift, ctype = (i, 'video/x-matroska')
            elif j >= 4:
                shift = j - 4
                ctype = 'video/quicktime' if head[j + 4:j + 6] == b'qt' else 'video/mp4'
            elif head[:3] == b'FLV':
                ctype = 'video/x-flv'
            elif len(head) >= 377 and head[0] == 71 and (head[188] == 71) and (head[376] == 71):
                ctype = 'video/mp2t'
            elif head[:3] == b'ID3' or head[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
                ctype = 'audio/mpeg'
        if not ctype:
            ext = os.path.splitext((url or '').split('?')[0].lower())[1]
            ctype = {'.mp4': 'video/mp4', '.mkv': 'video/x-matroska', '.m3u8': 'application/vnd.apple.mpegurl', '.ts': 'video/mp2t', '.flv': 'video/x-flv', '.mov': 'video/quicktime'}.get(ext, 'video/mp4')
        return (shift, ctype)

    def _relay_refresh(self, it):
        fn = it.get('refresh')
        if not fn:
            return False
        with it['refresh_lock']:
            if time.time() - float(it.get('refreshed_at') or 0) < 3.0 and it.get('url'):
                return True
            it['refreshed_at'] = time.time()
            try:
                out = fn()
                if isinstance(out, (list, tuple)) and len(out) >= 1 and out[0]:
                    it['url'] = out[0]
                    if len(out) > 1 and out[1]:
                        it['headers'] = dict(out[1])
                    return True
            except Exception:
                pass
            return False

    def _ensure_meta(self, it):
        with it['init_lock']:
            if it.get('ready'):
                return True
            for attempt in range(2):
                try:
                    sess = requests.Session()
                    sess.trust_env = False
                    r = sess.get(it['url'], headers={'User-Agent': 'okhttp/4.12.0', 'Range': 'bytes=0-4095'}, stream=True, timeout=(3, 8))
                    st = r.status_code
                    if st in (403, 404, 410) and attempt == 0 and self._relay_refresh(it):
                        r.close()
                        sess.close()
                        continue
                    cr = r.headers.get('Content-Range') or ''
                    m = re.search('/(\\d+)\\s*$', cr)
                    size = int(m.group(1)) if m else 0
                    head = b''
                    for ch in r.iter_content(4096):
                        if ch:
                            head += ch
                        if len(head) >= 4096:
                            break
                    r.close()
                    sess.close()
                    if head:
                        sh, ct = self._sniff_head(head, it['url'])
                        it['shift'] = sh
                        it['ctype'] = ct
                        it['size'] = size
                        it['ready'] = True
                        return True
                except Exception:
                    pass
                if attempt == 0:
                    self._relay_refresh(it)
            return False

    def _fetch_part(self, sess, it, a, b):
        want = b - a + 1
        sh = int(it.get('shift') or 0)
        for attempt in range(2):
            try:
                h = dict(it.get('headers') or {})
                h['User-Agent'] = h.get('User-Agent') or 'okhttp/4.12.0'
                h['Range'] = 'bytes=%d-%d' % (a + sh, b + sh)
                r = sess.get(it.get('url') or '', headers=h, stream=True, timeout=(4, 15))
                st = r.status_code
                if st in (403, 404, 410) and attempt == 0:
                    r.close()
                    if self._relay_refresh(it):
                        continue
                    return None
                if st not in (200, 206):
                    r.close()
                    return None
                buf = []
                got = 0
                for c in r.iter_content(65536):
                    if not c:
                        continue
                    buf.append(c)
                    got += len(c)
                    if got >= want:
                        break
                r.close()
                if got >= want:
                    return b''.join(buf)[:want]
                if got > 0 and attempt == 1:
                    return b''.join(buf)
            except Exception:
                pass
            if attempt == 0 and (not self._relay_refresh(it)):
                continue
        return None

    def _relay_parallel(self, it, handler, start, end):
        par = int(it.get('parallel') or 24)
        chunk = int(it.get('chunk') or 262144)
        length = end - start + 1
        nchunks = max(1, (length + chunk - 1) // chunk)
        cond = threading.Condition()
        parts = {}
        nxt = 0
        stop = [False]
        err = [None]

        def worker(wid):
            sess = requests.Session()
            try:
                sess.trust_env = False
            except Exception:
                pass
            try:
                idx = wid
                while idx < nchunks and (not stop[0]):
                    a = start + idx * chunk
                    b = min(end, start + (idx + 1) * chunk - 1)
                    data = self._fetch_part(sess, it, a, b)
                    if data is None:
                        with cond:
                            err[0] = 'fetch'
                            cond.notify_all()
                        break
                    with cond:
                        parts[idx] = data
                        cond.notify_all()
                        while idx >= nxt + par * 2 and (not stop[0]):
                            cond.wait(0.2)
                    idx += par
            finally:
                try:
                    sess.close()
                except Exception:
                    pass
        ths = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(min(par, nchunks))]
        for t in ths:
            t.start()
        try:
            while nxt < nchunks:
                with cond:
                    while nxt not in parts and err[0] is None and (not stop[0]):
                        cond.wait(0.2)
                    data = parts.pop(nxt, None) if nxt in parts else None
                    if data is not None:
                        nxt += 1
                if data is None:
                    break
                handler.wfile.write(data)
                handler.wfile.flush()
                with cond:
                    cond.notify_all()
        finally:
            stop[0] = True
            with cond:
                cond.notify_all()

    def _relay_stream(self, it, handler):
        rg = handler.headers.get('Range')
        if not self._ensure_meta(it):
            raise RuntimeError('meta')
        sh = int(it.get('shift') or 0)
        size = max(0, int(it.get('size') or 0) - sh)
        par = int(it.get('parallel') or 1)
        ctype = it.get('ctype') or 'video/mp4'
        if par > 1 and size > 0:
            start, end = (0, size - 1)
            if rg:
                m = re.match('bytes=(\\d+)-(\\d*)', rg)
                if m:
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    ms = re.match('bytes=-(\\d+)', rg)
                    if ms:
                        n = int(ms.group(1))
                        start = max(0, size - n)
            end = min(end, size - 1)
            if end < start:
                end = start
            handler.send_response(206 if rg else 200)
            handler.send_header('Content-Type', ctype)
            handler.send_header('Accept-Ranges', 'bytes')
            handler.send_header('Content-Length', str(end - start + 1))
            if rg:
                handler.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
            handler.end_headers()
            if handler.command != 'HEAD':
                self._relay_parallel(it, handler, start, end)
            return
        sh_off = sh
        for attempt in range(2):
            try:
                h = dict(it.get('headers') or {'User-Agent': 'okhttp/4.12.0'})
                if rg:
                    m = re.match('bytes=(\\d+)-(\\d*)', rg)
                    if m and size > 0:
                        h['Range'] = 'bytes=%d-%d' % (int(m.group(1)) + sh_off, (int(m.group(2)) if m.group(2) else size - 1) + sh_off)
                    elif not m:
                        h['Range'] = rg
                else:
                    h['Range'] = 'bytes=%d-' % sh_off
                r = requests.get(it['url'], headers=h, stream=True, timeout=(4, 20))
                st = r.status_code
                if st in (403, 404, 410) and attempt == 0 and self._relay_refresh(it):
                    r.close()
                    continue
                handler.send_response(st if st < 400 else 502)
                handler.send_header('Content-Type', r.headers.get('Content-Type') or ctype)
                if r.headers.get('Content-Length'):
                    handler.send_header('Content-Length', r.headers['Content-Length'])
                if r.headers.get('Content-Range'):
                    cr = re.sub('/(\\d+)', lambda m2: '/' + str(int(m2.group(1)) - sh_off), r.headers['Content-Range'])
                    handler.send_header('Content-Range', cr)
                handler.end_headers()
                if handler.command != 'HEAD':
                    for c in r.iter_content(65536):
                        if c:
                            handler.wfile.write(c)
                r.close()
                return
            except Exception:
                if attempt == 0 and self._relay_refresh(it):
                    continue
        raise RuntimeError('stream fail')

    def _handle(self, handler):
        try:
            parts = handler.path.split('?')[0].strip('/').split('/')
            if len(parts) != 2 or parts[0] != 'r':
                raise ValueError('bad')
            with self._lock:
                it = self._items.get(parts[1])
            if not it:
                handler.send_response(404)
                handler.send_header('Content-Length', '0')
                handler.end_headers()
                return
            self._relay_stream(it, handler)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            try:
                handler.send_response(502)
                handler.send_header('Content-Length', '0')
                handler.end_headers()
            except Exception:
                pass
import requests
_NX_LAST_ERR = ['']
_NX_FAIL_UNTIL = {}

def _nx_resolve(src_url, budget=8):
    if not src_url:
        _NX_LAST_ERR[0] = '空URL'
        return ''
    traces = []
    deadline = time.time() + budget
    for combo_i, (api, pid) in enumerate(_NX_COMBOS):
        if time.time() >= deadline:
            break
        target = api + urllib.parse.quote(src_url, safe="!'()*") + '&parsesId=%d' % pid
        verdict = ''
        for attempt in (0, 1):
            try:
                req = urllib.request.Request(target, headers={'User-Agent': 'okhttp/4.12.0', 'Accept-Encoding': 'identity'})
                with urllib.request.urlopen(req, timeout=4) as r:
                    body = r.read().decode('utf-8', 'ignore').strip()
                if not body or body.startswith('<'):
                    verdict = 'WAF/空'
                else:
                    got = _yt_resolve(body)
                    if got and got.startswith('http') and (not any((k in got for k in ('ym4kjx', 'lyyytv.cn', 'lyyytw.cn')))):
                        return got
                    verdict = '回显' if got else body[:30]
            except urllib.error.HTTPError as e:
                verdict = 'HTTP%d' % e.code
                break
            except Exception as e:
                verdict = '%s' % type(e).__name__
            if verdict in ('WAF/空',) or verdict.startswith('HTTP') or verdict.startswith('Timeout'):
                break
            if attempt == 0 and combo_i == 0:
                time.sleep(0.2)
                continue
            break
        traces.append('%s%d=%s' % (api.split('/')[2][:3], pid, verdict))
    if _NX_COMBOS:
        p_api, p_pid = _NX_COMBOS[0]
        proxy_target = p_api + urllib.parse.quote(src_url, safe="!'()*") + '&parsesId=%d' % p_pid
        prox_at = time.time()
        for px in _nx_proxies()[:4]:
            if time.time() - prox_at > 6:
                break
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': 'http://' + px, 'https': 'http://' + px}))
                req = urllib.request.Request(proxy_target, headers={'User-Agent': 'okhttp/4.12.0', 'Accept-Encoding': 'identity'})
                with opener.open(req, timeout=3) as r:
                    body = r.read().decode('utf-8', 'ignore').strip()
                got = _yt_resolve(body) if body and (not body.startswith('<')) else ''
                if got and got.startswith('http') and (not any((k in got for k in ('ym4kjx', 'lyyytv.cn', 'lyyytw.cn')))):
                    return got
            except Exception:
                continue
    _NX_LAST_ERR[0] = ' | '.join(traces)[:180] or '直连与代理均无响应'
    return ''

def _yt_bust(raw):
    sep = '&' if '?' in raw else '?'
    return '%s%sv=%d' % (raw, sep, int(time.time() * 1000))

def _yt_parse(url, budget=12):
    if not url:
        return ''
    deadline = time.time() + budget
    now = time.time()
    for idx, (bi, pid) in enumerate(YT_PARSE_COMBOS):
        if bi >= len(YT_PARSE_APIS) or time.time() >= deadline:
            continue
        base = YT_PARSE_APIS[bi]
        host = base.split('/')[2]
        if _YT_dead_pids.get((host, pid), 0) > now:
            continue
        src = _yt_bust(url) if idx == len(YT_PARSE_COMBOS) - 1 else url
        target = '%s%s&parsesId=%d' % (base, urllib.parse.quote(src, safe="!'()*"), pid)
        left = deadline - time.time()
        if left <= 0:
            break
        st, body = _yt_http(target, timeout=max(3, min(12, left)))
        if st != 200 or not body:
            continue
        s = body.lstrip()
        if s[:1] == '<':
            _YT_dead_pids[host, pid] = time.time() + _YT_dead_ttl
            continue
        if s[:1] == '{':
            try:
                data = json.loads(s)
            except Exception:
                continue
            got = _yt_resolve(body)
            if got:
                return got
            try:
                code = int(data.get('code'))
            except Exception:
                code = -1
            if code not in (1, 200):
                continue
            continue
        got = _yt_resolve(body)
        if got:
            return got
    return ''

def _yt_play_headers(url):
    hdrs = dict(YT_PLAYER_HEADERS)
    try:
        host = (urllib.parse.urlparse(url or '').hostname or '').lower()
    except Exception:
        host = ''
    if 'bilivideo.com' in host or 'bilivideo.cn' in host or 'hdslb.com' in host:
        hdrs['User-Agent'] = YT_DESKTOP_UA
        hdrs['Referer'] = 'https://www.bilibili.com/'
    elif 'youku.com' in host:
        hdrs['Referer'] = 'https://v.youku.com/'
    return hdrs

class Spider(BaseSpider):
    HOME_CATS = [('home', '推荐'), ('1', '最新电影'), ('21', '热播国剧'), ('3', '新外语片'), ('25', '欧美剧'), ('56', '韩剧'), ('28', '港台剧'), ('30', '好莱坞'), ('23', '国漫'), ('24', '国综'), ('29', '少儿动画'), ('22', '短剧'), ('46', '恐怖片'), ('55', '纪录片')]
    HOME_KEYS = ['庆余年', '哪吒', '唐诡', '奔跑吧']
    FALLBACK_HOME = [('1608', '庆余年第二季', '4K 全剧集'), ('4044', '庆余年第一季', '4K 全剧集'), ('4347', '哪吒之魔童降世', '4K'), ('64915', '哪吒传奇', '4K 全剧集'), ('8875', '青少年哪吒', '4K修复'), ('47102', '哪吒之魔童闹海', '4K HDR'), ('78294', '我的哪吒与变形金刚', '4K 更新03集'), ('2448', '我是哪吒2之英雄归来', '4K')]
    CLASSES = [('庆余年', '庆余年'), ('漫长的季节', '漫长的季节'), ('甄嬛传', '甄嬛传'), ('山海情', '山海情'), ('唐诡', '唐诡'), ('哪吒', '哪吒'), ('斗罗大陆', '斗罗大陆'), ('奔跑吧', '奔跑吧')]

    def init(self, extend=''):
        cfg = {}
        try:
            for kv in (extend or '').split('&'):
                if '=' in kv:
                    k, v = kv.split('=', 1)
                    cfg[k.strip().lower()] = urllib.parse.unquote(v.strip())
        except Exception:
            cfg = {}
        self.yt_force_host = (cfg.get('ythost') or '').strip()
        self.yt_host = self.yt_force_host or YT_CMS_HOST
        try:
            _NxDissect.instance().pump_w = max(1, min(64, int(cfg.get('pump_w') or 32)))
        except Exception:
            pass
        self.yt_budget = int(cfg.get('ytbudget') or 12)
        self._bad_lines = _SHARED_CACHE['bad_lines']
        self._bad_urls = _SHARED_CACHE['bad_urls']
        self._url_ok = _SHARED_CACHE['url_ok']
        self._detail_cache = _SHARED_CACHE['detail']
        self._pan_cache = _SHARED_CACHE['pan']
        self._home_cache = _SHARED_CACHE['home']
        self._url_cache = {}
        self._yt_cache = {}
        self._yt_line_cache = {}
        self._home_lock = threading.Lock()

    def user(self):
        p = getattr(self.client, 'profile', None) or {}
        if not p:
            return None
        return {'uid': p.get('id'), 'username': p.get('username'), 'activeDays': p.get('activeDays'), 'activityEndDate': p.get('activityEndDate'), 'balance': p.get('passportBalance')}

    def _home_fallback(self):
        out = []
        for vid, name, remark in self.FALLBACK_HOME:
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': '', 'vod_remarks': remark})
        return out

    def _home_list(self):
        hit = _SHARED_CACHE['home'].get('list')
        if hit and hit[0] > time.time():
            return hit[1]
        vods = []
        seen = set()
        for key in self.HOME_KEYS:
            try:
                data = self._yt_cms('search', {'text': key, 'pg': '1'})
            except Exception:
                continue
            for it in data.get('list') or []:
                vid = str(it.get('vod_id') or '')
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                vods.append({'vod_id': vid, 'vod_name': it.get('vod_name') or '', 'vod_pic': it.get('vod_pic') or '', 'vod_remarks': it.get('vod_remarks') or ''})
            if len(vods) >= 30:
                break
        if not vods:
            vods = self._home_fallback()
        if vods:
            _SHARED_CACHE['home']['list'] = (time.time() + 1800, vods)
        return vods

    def homeVideoContent(self):
        try:
            vods = self._yt_home_vods()
            if vods:
                return {'list': vods}
        except Exception:
            pass
        try:
            vods = self._home_list()
            if vods:
                return {'list': vods}
        except Exception:
            pass
        return {'list': self._home_fallback()}

    def homeContent(self, filter):
        vlist = [{'type_id': tid, 'type_name': name} for tid, name in self.HOME_CATS]
        filters = {}
        try:
            hit = _SHARED_CACHE['yt_home'].get('nav_raw')
            raw = hit[1] if hit and hit[0] > time.time() else None
            if raw is None:
                self._yt_nav()
                hit = _SHARED_CACHE['yt_home'].get('nav_raw')
                raw = hit[1] if hit else []
            FNAMES = {'class': '类型', 'area': '地区', 'lang': '语言', 'year': '年份', 'letter': '字母', 'by': '排序'}
            my_tids = [c['type_id'] for c in vlist]
            for item in raw:
                try:
                    tid = str(item.get('type_id'))
                except Exception:
                    continue
                if tid not in my_tids:
                    continue
                ext = item.get('type_extend') or {}
                if isinstance(ext, str):
                    try:
                        ext = json.loads(ext)
                    except Exception:
                        ext = {}
                groups = []
                for k, disp in FNAMES.items():
                    vals = []
                    for x in str(ext.get(k) or '').split(','):
                        x = x.strip()
                        if x and x not in vals:
                            vals.append(x)
                    if vals:
                        groups.append({'key': k, 'name': disp, 'init': '', 'value': [{'n': '全部', 'v': ''}] + [{'n': v, 'v': v} for v in vals]})
                if groups:
                    filters[tid] = groups
        except Exception:
            filters = {}
        return {'class': vlist, 'filters': filters}

    def getHomeContent(self):
        res = self.homeContent(True)
        try:
            res['list'] = self._yt_home_vods() or self._home_list() or self._home_fallback()
        except Exception:
            res['list'] = []
        return res

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        if str(tid) == 'home':
            try:
                vods = self._yt_home_vods() or self._home_list()
                if vods:
                    return {'list': vods, 'page': 1, 'pagecount': 1, 'limit': len(vods), 'total': len(vods)}
            except Exception:
                pass
            except Exception:
                pass
        if str(tid).isdigit():
            try:
                data = self._yt_cms('video', {'tid': str(tid), 'pg': str(pg), 'limit': '18'})
                lst = data.get('list') or []
                if lst:
                    out = []
                    for it in lst:
                        out.append({'vod_id': str(it.get('vod_id') or ''), 'vod_name': it.get('vod_name') or '', 'vod_pic': it.get('vod_pic') or '', 'vod_remarks': it.get('vod_remarks') or '', 'vod_score': it.get('vod_score') or '', 'vod_year': it.get('vod_year') or '', 'vod_content': it.get('vod_content') or ''})
                    pc = data.get('pagecount') or 999
                    try:
                        pc = int(pc)
                    except Exception:
                        pc = 999
                    return {'list': out, 'page': pg, 'pagecount': pc, 'limit': len(out), 'total': 999999}
            except Exception:
                pass
        try:
            data = self._yt_cms('search', {'text': str(tid), 'pg': str(pg)})
            out = [{'vod_id': str(it.get('vod_id') or ''), 'vod_name': it.get('vod_name') or '', 'vod_pic': it.get('vod_pic') or '', 'vod_remarks': it.get('vod_remarks') or ''} for it in data.get('list') or []]
            more = len(out) >= 18
            return {'list': out, 'page': pg, 'pagecount': pg + 1 if more else pg, 'limit': len(out), 'total': 999999}
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 0, 'total': 0}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg or 1)
        try:
            data = self._yt_cms('search', {'text': str(key), 'pg': str(pg)})
            out = [{'vod_id': str(it.get('vod_id') or ''), 'vod_name': it.get('vod_name') or '', 'vod_pic': it.get('vod_pic') or '', 'vod_remarks': it.get('vod_remarks') or ''} for it in data.get('list') or []]
            more = len(out) >= 18
            return {'list': out, 'page': pg, 'pagecount': pg + 1 if more else pg, 'limit': len(out), 'total': 999999}
        except Exception:
            return {'list': []}

    @staticmethod
    def _vod(item):
        title = item.get('title') or ''
        remark = item.get('remarks') or item.get('subtitle') or ''
        if item.get('_pan') == '0':
            remark = (remark + ' ·暂无网盘线').strip()
        pic = item.get('coverUrl') or item.get('imageUrl') or ''
        year = item.get('yearLabel') or ''
        m = re.search('(19|20)\\d{2}', year)
        year = m.group(0) if m else ''
        return {'vod_id': str(item.get('mediaId') or ''), 'vod_name': title, 'vod_pic': pic, 'vod_remarks': remark, 'vod_score': item.get('score') or '', 'vod_year': year, 'vod_area': item.get('regionLabel') or item.get('typeName') or '', 'vod_actor': '', 'vod_director': '', 'vod_content': item.get('description') or '', 'vod_play_from': '', 'vod_play_url': ''}

    def detailContent(self, ids):
        if not ids:
            return {'list': []}
        media_id = str(ids[0]).split('#')[0].split('|')[0]
        title, pic, content = ('', '', '')
        detail_data = None
        try:
            detail_data = self._yt_cms('video_detail', {'id': media_id})
            d = detail_data.get('data') or {}
            title = d.get('vod_name') or ''
            pic = d.get('vod_pic') or ''
            content = d.get('vod_content') or ''
        except Exception:
            pass
        # ★ 修复：同名线路合并成一条
        #   旧逻辑把同一条线路拆成「网盘线(nx)」+「网页线(yt)」两条，再加 "·影探" 后缀区分，
        #   结果详情页出现 "联通云·影探 / 联通云·影探 / 移动云·影探 / 移动云·影探" 这种重复线路，
        #   而且用户点开只能看到网盘那一集的 1 集。
        #   现在：同 name 的集全部并进一条线路（网盘集在前、网页集随后），线路名保持干净。
        rows = []
        try:
            merged = {}
            order = []
            for name, code, eps in self._yt_web_lines(media_id, title, detail_data):
                key = name or code or '线路'
                if key not in merged:
                    merged[key] = {'prio': 99, 'eps': [], 'seen': set()}
                    order.append(key)
                slot = merged[key]
                pan_base = ''
                for _t, _u in eps:
                    mm = re.match(r'^(https?://[^/]+)/d/file/([0-9a-f]{32,34})/', _u or '', re.I)
                    if mm:
                        pan_base = '%s/d/file/%s/' % (mm.group(1), mm.group(2))
                        break
                for etitle, src_url in eps:
                    safe = re.sub('[#\$|]', ' ', etitle or '').strip() or '正片'
                    if safe in slot['seen']:
                        continue
                    slot['seen'].add(safe)
                    nx_src = _nx_src(src_url)
                    if nx_src:
                        slot['prio'] = min(slot['prio'], 1)
                        slot['eps'].append('%s$%s' % (safe, _enc_play('nx', nx_src)))
                    elif src_url.startswith('lvdou+') and pan_base:
                        # 站方加密链接(lvdou+): 用同线路第 1 集的网盘目录 + 集名拼出真实地址
                        # (站方网盘一个目录存整部剧, 文件名即集名, 换链口 4kzj pid=10 可直取)
                        slot['prio'] = min(slot['prio'], 1)
                        slot['eps'].append('%s$%s' % (safe, _enc_play('nxm', pan_base, safe + '.mp4')))
                    else:
                        slot['prio'] = min(slot['prio'], 20)
                        slot['eps'].append('%s$%s' % (safe, _enc_play('yt', code, src_url)))
            for key in order:
                slot = merged[key]
                if slot['eps']:
                    rows.append((slot['prio'], key, '#'.join(slot['eps'])))
        except Exception as e:
            print('[CMS] 线路获取失败:', e)
        if not rows:
            return {'list': []}
        rows.sort(key=lambda x: x[0])
        names = [r[1] for r in rows]
        play_from, play_url = ([], [])
        for _prio, name, eps in rows:
            play_from.append(name)
            play_url.append(eps)
        try:
            nx_first = None
            for _p, _n, _eps, _t in rows:
                if _p == 1:
                    _pid = _dec_play(_eps.split('#')[0].split('$')[1])
                    if _pid and _pid[0] == 'nx':
                        nx_first = _pid[1]
                        break
            if nx_first:

                def _prewarm():
                    try:
                        got = _nx_resolve(nx_first)
                        if got and _nx_link_alive(got):
                            if not hasattr(self, '_nx_cache'):
                                self._nx_cache = {}
                            self._nx_cache[nx_first] = (time.time() + 300, got, time.time())
                    except Exception:
                        pass
                threading.Thread(target=_prewarm, daemon=True).start()
        except Exception:
            pass
        return {'list': [{'vod_id': media_id, 'vod_name': title or '未知影片', 'vod_pic': pic, 'vod_content': content, 'vod_play_from': '$$$'.join(play_from), 'vod_play_url': '$$$'.join(play_url)}]}

    def _yt_cms(self, path, params=None, timeout=10):
        q = ''
        if params:
            q = '&' + urllib.parse.urlencode(params)
        path_q = '/api.php/app/%s?token=%s' % (path, q)
        if self.yt_force_host:
            host, ip, fp = self._yt_split_host(self.yt_force_host)
            for scheme in YT_CMS_SCHEMES:
                data = self._yt_try(host, path_q, ip=ip, scheme=scheme, timeout=timeout, port=fp)
                if data is not None:
                    return data
        c = _YT_LIVE.get('cand')
        if c and time.time() - _YT_LIVE.get('at', 0) < YT_CMS_LIVE_TTL:
            data = self._yt_try(c[0], path_q, ip=c[1], scheme=c[2], timeout=timeout, port=c[3])
            if data is not None:
                return data
        if time.time() - _YT_LIVE.get('fail_at', 0) < YT_CMS_FAIL_COOLDOWN:
            raise ValueError('yt cms 候选主机均不可用（站方接口疑似下线），冷却中')
        data, cand = self._yt_sweep(path_q, timeout=timeout)
        if data is not None:
            _YT_LIVE['cand'] = cand
            _YT_LIVE['at'] = time.time()
            _YT_LIVE['fail_at'] = 0
            return data
        _YT_LIVE['fail_at'] = time.time()
        raise ValueError('yt cms 全部候选主机不可用（站方接口疑似下线）')

    @staticmethod
    def _yt_split_host(spec):
        spec = (spec or '').strip()
        if '://' in spec:
            spec = spec.split('://', 1)[1]
        if '|' in spec:
            left, host = spec.split('|', 1)
            port = None
            if ':' in left:
                ip, ps = left.split(':', 1)
                try:
                    port = int(ps)
                except Exception:
                    port = None
            else:
                ip = left
            return (host.strip(), ip.strip(), port)
        return (spec, None, None)

    def _yt_try(self, host, path_q, ip=None, scheme='http', timeout=10, port=None):
        st, body = _raw_get(host, path_q, ip=ip, scheme=scheme, timeout=timeout, port=port)
        if st != 200 or not body:
            return None
        try:
            data = json.loads(body.decode('utf-8', 'ignore'))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        if str(data.get('code')) in ('1', '200') or 'list' in data or 'data' in data:
            return data
        return None

    def _yt_sweep(self, path_q, timeout=10):
        t0 = time.time()
        for host, ip in YT_CMS_CANDIDATES:
            for scheme in YT_CMS_SCHEMES:
                if time.time() - t0 > YT_CMS_PROBE_BUDGET:
                    return (None, None)
                data = self._yt_try(host, path_q, ip=ip, scheme=scheme, timeout=min(timeout, 4))
                if data is not None:
                    return (data, (host, ip, scheme, None))
        return (None, None)

    def _yt_nav(self):
        hit = _SHARED_CACHE['yt_home'].get('nav')
        if hit and hit[0] > time.time():
            return hit[1]
        data = self._yt_cms('nav')
        classes = []
        for c in data.get('list') or []:
            try:
                tid = str(c.get('type_id'))
                name = str(c.get('type_name') or '').strip()
            except Exception:
                continue
            if tid and name and (not re.fullmatch('[①②③④⑤⑥⑦⑧⑨⑩]+', name)):
                classes.append({'type_id': tid, 'type_name': name})
        if classes:
            _SHARED_CACHE['yt_home']['nav'] = (time.time() + 21600, classes)
            _SHARED_CACHE['yt_home']['nav_raw'] = (time.time() + 21600, data.get('list') or [])
        return classes

    def _yt_home_vods(self, limit=40):
        hit = _SHARED_CACHE['yt_home'].get('index')
        if hit and hit[0] > time.time():
            return hit[1]
        data = self._yt_cms('index_video')
        vods, seen = ([], set())
        for g in data.get('list') or []:
            for it in (g or {}).get('vlist') or []:
                vid = str(it.get('vod_id') or '')
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                vods.append({'vod_id': vid, 'vod_name': it.get('vod_name') or '', 'vod_pic': it.get('vod_pic') or '', 'vod_remarks': it.get('vod_remarks') or ''})
                if len(vods) >= limit:
                    break
            if len(vods) >= limit:
                break
        if not vods:
            for it in data.get('list') or []:
                if not isinstance(it, dict):
                    continue
                vid = str(it.get('vod_id') or it.get('id') or '')
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                vods.append({'vod_id': vid, 'vod_name': it.get('vod_name') or it.get('title') or '', 'vod_pic': it.get('vod_pic') or it.get('pic') or '', 'vod_remarks': it.get('vod_remarks') or it.get('state') or ''})
                if len(vods) >= limit:
                    break
        if vods:
            _SHARED_CACHE['yt_home']['index'] = (time.time() + 1800, vods)
        return vods

    def _yt_cms_detail(self, vid, data=None):
        if not vid:
            return []
        if data is None:
            try:
                data = self._yt_cms('video_detail', {'id': str(vid)})
            except Exception:
                return []
        d = data.get('data')
        if not isinstance(d, dict):
            return []
        players = d.get('vod_url_with_player')
        names = str(d.get('vod_play_from') or '').split('$$$')
        if isinstance(players, list):
            sources = players
        else:
            sources = [{'name': names[i] if i < len(names) else '', 'url': u} for i, u in enumerate(str(d.get('vod_play_url') or '').split('$$$'))]
        out = []
        for idx, s in enumerate(sources):
            if not isinstance(s, dict):
                continue
            code = str(s.get('code') or '')
            name = str(s.get('name') or '') or (names[idx] if idx < len(names) else '') or code
            eps = []
            for entry in str(s.get('url') or '').split('#'):
                sep = entry.find('$')
                if sep <= 0:
                    continue
                t = entry[:sep].strip()
                u = entry[sep + 1:].strip()
                if not u:
                    continue
                low = u.lower()
                if '/d/ty/' in low or re.search('/d/\\d+/file/', low):
                    continue
                eps.append((t, u))
            if not eps:
                continue
            out.append((name, code, eps))
        return out

    def _yt_web_lines(self, media_id, title='', data=None):
        key = str(media_id)
        hit = self._yt_line_cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        lines = self._yt_cms_detail(key, data)
        if not lines and title:
            sd = {}
            try:
                sd = self._yt_cms('search', {'text': title, 'pg': '1'})
            except Exception:
                sd = {}
            for it in (sd.get('list') or [])[:3]:
                lines = self._yt_cms_detail(str(it.get('vod_id') or ''))
                if lines:
                    break
        self._yt_line_cache[key] = (time.time(), lines)
        _cap_cache(self._yt_line_cache)
        return lines

    def _yt_play(self, code, src):
        # 站方加密链接：先用本地密钥解（若已配置），解不开再走解析口
        if isinstance(src, str) and src.startswith('lvdou+'):
            plain = _lvdou_decrypt(src)
            if plain:
                return {'parse': 0, 'playUrl': '', 'url': plain, 'header': _yt_play_headers(plain)}
            resolved = _yt_parse(src, self.yt_budget)
            if resolved:
                resolved = _fix_url(resolved)
                return {'parse': 0, 'playUrl': '', 'url': resolved, 'header': _yt_play_headers(resolved)}
            return {'parse': 0, 'url': '', 'header': dict(YT_PLAYER_HEADERS),
                    'msg': '该集为站方加密链接(lvdou+)，本地无密钥，无法直连'}
        original = _fix_url(src)
        now = time.time()
        cached = self._yt_cache.get(original)
        if cached and cached[0] > now:
            return {'parse': 0, 'playUrl': '', 'url': cached[1], 'header': _yt_play_headers(cached[1])}
        if _YT_fail_cache.get(original, 0) > now:
            return {'parse': 0, 'url': '', 'header': dict(YT_PLAYER_HEADERS)}
        resolved = _yt_parse(original, self.yt_budget)
        if not resolved:
            _YT_fail_cache[original] = time.time() + 120
            if len(_YT_fail_cache) > 64:
                for k in list(_YT_fail_cache)[:32]:
                    _YT_fail_cache.pop(k, None)
            return {'parse': 0, 'url': '', 'header': dict(YT_PLAYER_HEADERS)}
        resolved = _fix_url(resolved)
        self._yt_cache[original] = (now + 180, resolved)
        _cap_cache(self._yt_cache)
        return {'parse': 0, 'playUrl': '', 'url': resolved, 'header': _yt_play_headers(resolved)}

    def playerContent(self, flag, id, vipFlags):
        parts = _dec_play(id)
        if parts and parts[0] == 'nxm' and (len(parts) >= 3):
            # 网盘线 + 集名拼出的地址: 还原成标准 nx 链接走同一条换链流程
            parts = ['nx', parts[1].rstrip('/') + '/' + parts[2]]
        if parts and parts[0] == 'nx' and (len(parts) >= 2):
            src_url = parts[1]
            now = time.time()
            if not hasattr(self, '_nx_cache'):
                self._nx_cache = {}
            hit = self._nx_cache.get(src_url)
            if not (hit and hit[0] > now):
                got = _nx_resolve(src_url, budget=8)
                if not got:
                    return {'parse': 0, 'url': '', 'msg': '换链失败：%s' % (_NX_LAST_ERR[0] or '无响应')}
                hit = (now + 900, got, now)
                self._nx_cache[src_url] = hit
                if len(self._nx_cache) > 200:
                    for k in list(self._nx_cache)[:100]:
                        self._nx_cache.pop(k, None)
            else:
                got = hit[1]

            def _refresh_cb(_u=src_url):
                nu = _nx_resolve(_u, budget=6)
                return (nu, {'User-Agent': 'okhttp/4.12.0'}) if nu else None
            try:
                pxy = _NxDissect.instance().register(got, refresh=_refresh_cb)
                if pxy:
                    return {'parse': 0, 'url': pxy, 'header': {'User-Agent': 'okhttp/4.12.0', 'Accept': '*/*'}}
            except Exception:
                pass
            return {'parse': 0, 'url': got, 'header': {'User-Agent': 'okhttp/4.12.0', 'Accept': '*/*'}}
        if parts and parts[0] == 'yt' and (len(parts) >= 3):
            return self._yt_play(parts[1], parts[2])
        return {'parse': 0, 'url': '', 'msg': '未知播放地址'}

    def isVideoFormat(self, url):
        return True

    def isChinese(self, html):
        return True
