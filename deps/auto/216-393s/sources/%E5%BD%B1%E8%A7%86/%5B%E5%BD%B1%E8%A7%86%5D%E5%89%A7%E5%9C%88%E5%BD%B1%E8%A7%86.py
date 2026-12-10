# -*- coding: utf-8 -*-
# jqqzx.one（极速影视 / 剧圈圈）py 源 v1.2 (加速 + 高命中)

import re, json, sys, time

try:
    from urllib import quote
    from urllib2 import Request, urlopen, HTTPError
except ImportError:
    from urllib.parse import quote
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError

try:
    import hashlib as _hashlib
except Exception:
    _hashlib = None

try:
    import base64 as _b64
except Exception:
    _b64 = None
    
PY3 = sys.version_info[0] >= 3

# ---------- requests 连接复用（可选） ----------
try:
    import warnings as _warnings
    try:
        _warnings.filterwarnings('ignore')
    except Exception:
        pass
    import requests as _req
    _HAS_REQ = True
    _sess = _req.Session()
    _sess.headers.update({
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) '
                      'AppleWebKit/605.1.15 (KHTML, like Gecko) '
                      'Version/16.6 Mobile/15E148 Safari/604.1',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    })
    try:
        _sess.trust_env = False  # 忽略系统代理，提速
    except Exception:
        pass
    try:
        _sess.verify = False     # 盒子时钟/证书问题，关闭校验以提命中
    except Exception:
        pass
except Exception:
    _HAS_REQ = False
    _sess = None

try:
    from base.spider import Spider as _EngineSpider
except Exception:
    class _EngineSpider(object):
        _instance = None
        def __new__(cls, *args, **kwargs):
            if cls._instance:
                return cls._instance
            cls._instance = super(_EngineSpider, cls).__new__(cls)
            return cls._instance
        def __init__(self):
            self.extend = ''
        def init(self, extend=""):
            pass
        def fetch(self, url, *a, **k):
            return _http(url)
        def log(self, msg):
            print(msg)


SITE = {
    'name': 'jqqzx.one',
    'hosts': ["jqqzx.one", "www.jqqzx.one", "jqqzx.com", "www.jqqzx.com"],
    'base': 'https://www.jqqzx.one',
    'cms': 'applemac',
    'template': 'module',
    'route': 'rewrite',
    'home_path': '/',
    'list_path': '/vodshow/id/{tid}/page/{pg}.html',
    'detail_path': '/vod/{vid}.html',
    'play_path': '/play/{vid}-{sid}-{nid}.html',
    'search_path': '/vodsearch.html',
    'search_key': 'wd',
    'api_path': '/jx/api.php',
    'class': [
        ["dianying", "电影"],
        ["juji", "电视剧"],
        ["dongman", "动漫"],
        ["zongyi", "综艺"],
        ["duanju", "短剧"],
    ],
    'vod_re': [
        r"<a[^>]*href=\"(/vod/(\d+)\.html)\"[^>]*title=\"([^\"]*)\"[^>]*class=\"[^\"]*module-poster-item[^\"]*\"[^>]*>(.*?)</a>",
        r"<a[^>]*class=\"[^\"]*module-poster-item[^\"]*\"[^>]*href=\"(/vod/(\d+)\.html)\"[^>]*title=\"([^\"]*)\"[^>]*>(.*?)</a>",
    ],
}
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1'


# ================= 缓存 =================
_PLAY_CACHE = {}   # 播放页 URL -> 最终结果
_ENC_CACHE = {}    # 加密串 -> 真实直链
_PLAY_FAIL = {}    # 播放页 URL -> 失败时间戳
_DETAIL_CACHE = {} # vid -> vod dict
_CACHE_MAX = 200


def _cache_put(cache, k, v, maxsize=_CACHE_MAX):
    if len(cache) >= maxsize:
        try:
            cache.popitem()
        except Exception:
            pass
    cache[k] = v


# ================= 基础 HTTP =================
def _decode(data, content_type=''):
    enc = content_type or ''
    cs = 'utf-8'
    if 'charset=' in enc:
        cs = enc.split('charset=')[-1].split(';')[0].strip()
    try:
        return data.decode(cs, 'ignore')
    except Exception:
        return data.decode('utf-8', 'ignore')


def _http(url, referer=None, timeout=8, retries=2, method='GET', data=None):
    if not url:
        return '', 0
    for _ in range(retries):
        h = {'User-Agent': UA,
             'Accept-Language': 'zh-CN,zh;q=0.9',
             'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'}
        if referer:
            h['Referer'] = referer
        if method.upper() == 'POST' and data is not None:
            h['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8'
            h['X-Requested-With'] = 'XMLHttpRequest'
        try:
            if _HAS_REQ:
                if method.upper() == 'POST':
                    r = _sess.post(url, data=data, headers=h, timeout=timeout)
                else:
                    r = _sess.get(url, headers=h, timeout=timeout)
                return _decode(r.content, r.headers.get('Content-Type', '')), r.status_code
            else:
                req = Request(url, headers=h, data=data)
                if method.upper() == 'POST':
                    req.get_method = lambda: 'POST'
                try:
                    r = urlopen(req, timeout=timeout)
                    return _decode(r.read(), r.headers.get('content-type', '')), r.getcode()
                except HTTPError as e:
                    try:
                        return _decode(e.read()), e.code
                    except Exception:
                        return '', e.code
        except Exception:
            continue
    return '', 0


def _post_json(url, fields, referer=None, timeout=6):
    def _q(v):
        try:
            return quote(str(v), safe='')
        except Exception:
            return str(v)
    body = '&'.join('%s=%s' % (_q(k), _q(v)) for k, v in fields.items())
    html, code = _http(url, referer=referer, timeout=timeout,
                       method='POST', data=body.encode('utf-8'))
    try:
        return json.loads(html), code
    except Exception:
        return None, code


def _url(base, path):
    if not path:
        return ''
    if path.startswith('http'):
        return path
    if path.startswith('//'):
        return 'http:' + path
    return base.rstrip('/') + ('' if path.startswith('/') else '/') + path


def _fix_url(u):
    if not u:
        return u
    u = u.strip()
    if u.startswith('//'):
        return 'https:' + u
    if u.startswith('/'):
        return SITE['base'].rstrip('/') + u
    return u


def _hdec(s):
    if not s:
        return s
    try:
        from html import unescape as _u
        return _u(s)
    except Exception:
        try:
            import HTMLParser
            return HTMLParser.HTMLParser().unescape(s)
        except Exception:
            return s


def _clean(s):
    if not s:
        return ''
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('\xa0', ' ').strip()
    return _hdec(s).strip()


def _is_direct(u):
    if not u:
        return False
    if re.search(r'\.(m3u8|mp4|flv|ts|m4s)(?=\?|#|$|%|\s|[">\'])', u, re.I):
        return True
    # 路径含 m3u8 但无扩展名（CDN token 路径常见）
    if re.search(r'/[^?#]*m3u8', u, re.I):
        return True
    return False


# ================= Base64 =================
def _to_bytes(s):
    if isinstance(s, bytes):
        return s
    if isinstance(s, str):
        if PY3:
            try:
                return s.encode('latin-1')
            except Exception:
                return s.encode('utf-8', 'ignore')
        return s
    try:
        return bytes(s)
    except Exception:
        return b''


def _b64d_bytes(s):
    if not s:
        return b''
    sb = _to_bytes(s)
    sb = sb.replace(b'-', b'+').replace(b'_', b'/')
    rem = len(sb) % 4
    if rem:
        sb += b'=' * (4 - rem)
    try:
        return _b64.b64decode(sb, validate=False)
    except TypeError:
        try:
            return _b64.b64decode(sb)
        except Exception:
            return b''
    except Exception:
        return b''


def _b64d(s):
    if not s:
        return ''
    try:
        return _b64d_bytes(s).decode('utf-8', 'ignore')
    except Exception:
        return ''


# ================= 解密 =================
_SIGN_KEY = None


def _sign_key():
    global _SIGN_KEY
    if _SIGN_KEY is None and _hashlib:
        try:
            _SIGN_KEY = _hashlib.md5(b'test').hexdigest().encode('ascii')
        except Exception:
            _SIGN_KEY = b''
    return _SIGN_KEY or b''


def _map_str(s, src, dst):
    try:
        idx = {}
        for i, c in enumerate(src):
            if c not in idx:
                idx[c] = i
        out = []
        dl = len(dst)
        for ch in s:
            i = idx.get(ch)
            if i is not None and i < dl:
                out.append(dst[i])
            else:
                out.append(ch)
        return ''.join(out)
    except Exception:
        return s


def _sign(url):
    """解密二级加密串；两个字母表方向都尝试，命中率更高"""
    if not url or not _hashlib or not _b64:
        return url
    try:
        d = _b64d_bytes(url)
        if not d:
            return url
        key = _sign_key()
        if not key:
            return url
        kl = len(key)
        xor = [d[i] ^ key[i % kl] for i in range(len(d))]
        if PY3:
            code = bytes(bytearray(xor))
        else:
            code = ''.join(chr(x) for x in xor)
        s = _b64d_bytes(code)
        if not s:
            return url
        parts = s.split(b'/')
        if len(parts) < 3:
            return url
        str3 = _b64d_bytes(b'/'.join(parts[2:])).decode('utf-8', 'ignore')
        if not str3:
            return url
        try:
            arr_b = json.loads(_b64d_bytes(parts[0]).decode('utf-8', 'ignore'))
            arr_a = json.loads(_b64d_bytes(parts[1]).decode('utf-8', 'ignore'))
        except Exception:
            return url
        if not isinstance(arr_a, list) or not isinstance(arr_b, list):
            return url
        # 双向尝试
        for src, dst in ((arr_a, arr_b), (arr_b, arr_a)):
            real = _map_str(str3, src, dst)
            if real.startswith('//'):
                real = 'https:' + real
            if real.startswith('http'):
                return real
        return url
    except Exception:
        return url


# ================= m3u8 探测 =================
def _probe_m3u8(url, referer=None, timeout=4):
    if not url or not url.startswith('http'):
        return False
    try:
        headers = {'User-Agent': UA, 'Range': 'bytes=0-4095'}
        if referer:
            headers['Referer'] = referer
        ct = ''
        head = b''
        if _HAS_REQ:
            r = _sess.get(url, headers=headers, timeout=timeout,
                          allow_redirects=True, stream=True)
            try:
                ct = (r.headers.get('Content-Type') or '').lower()
                if 'mpegurl' in ct or 'm3u8' in ct:
                    return True
                buf = b''
                for chunk in r.iter_content(1024):
                    if not chunk:
                        continue
                    buf += chunk
                    if len(buf) >= 2048:
                        break
                head = buf
            finally:
                try:
                    r.close()
                except Exception:
                    pass
        else:
            req = Request(url, headers=headers)
            r = urlopen(req, timeout=timeout)
            ct = (r.headers.get('content-type') or '').lower()
            if 'mpegurl' in ct or 'm3u8' in ct:
                return True
            head = r.read(2048)
        text = _decode(head, ct).lstrip()
        if text.startswith('#EXTM3U'):
            return True
    except Exception:
        return False
    return False


# ================= 列表 =================
def _vod_list(html):
    out, seen = [], set()
    for pat in SITE['vod_re']:
        if not pat:
            continue
        try:
            ms = re.finditer(pat, html, re.S)
        except re.error:
            continue
        any_hit = False
        for m in ms:
            try:
                href, vid, title, inner = m.groups()
            except Exception:
                continue
            if not href or not title:
                continue
            any_hit = True
            if vid in seen:
                continue
            seen.add(vid)
            pm = re.search(r'(?:data-original|src)="([^"]+)"', inner)
            pic = pm.group(1) if pm else ''
            rm = re.search(r'module-item-note[^>]*>\s*([^<]*?)\s*<', inner)
            remarks = _clean(rm.group(1)) if rm else ''
            out.append({
                'vod_id': vid,
                'vod_name': _hdec(title.strip()),
                'vod_pic': _url(SITE['base'], pic) if pic else '',
                'type_name': '',
                'vod_remarks': remarks,
            })
        if any_hit:
            break
    return out


def home():
    html, _ = _http(SITE['base'] + SITE['home_path'], timeout=8, retries=2)
    return _vod_list(html)


def list_page(tid, page=1):
    url = _url(SITE['base'], SITE['list_path'].format(tid=tid, pg=page))
    html, _ = _http(url, timeout=8, retries=2)
    return _vod_list(html)


# ================= 详情 =================
def _field(html, name):
    m = re.search(r'module-info-item-title">\s*%s：\s*</span>\s*<div class="module-info-item-content">\s*(.*?)\s*</div>' % name, html, re.S)
    if m:
        return _clean(m.group(1)).rstrip('/')
    return ''


def detail(vid):
    vid = str(vid)
    cached = _DETAIL_CACHE.get(vid)
    if cached:
        return cached
    url = _url(SITE['base'], SITE['detail_path'].format(vid=vid))
    html, _ = _http(url, timeout=8, retries=2)
    if not html:
        return None
    m = re.search(r'<h1[^>]*>\s*([^<]*?)\s*</h1>', html)
    title = _clean(m.group(1)) if m else vid
    pm = re.search(r'module-info-poster[^>]*>\s*<div[^>]*>\s*<div[^>]*>\s*<img[^>]*(?:data-original|src)="([^"]+)"', html)
    if not pm:
        pm = re.search(r'<img[^>]*class="[^"]*module-item-pic[^"]*"[^>]*(?:data-original|src)="([^"]+)"', html)
    pic = pm.group(1) if pm else ''
    dm = re.search(r'module-info-introduction[^>]*>\s*<p[^>]*>(.*?)</p>', html, re.S)
    desc = _clean(dm.group(1)) if dm else ''
    vod = {
        'vod_id': vid,
        'vod_name': title or vid,
        'vod_pic': _url(SITE['base'], pic) if pic else '',
        'type_name': _field(html, '类型'),
        'vod_actor': _field(html, '主演'),
        'vod_director': _field(html, '导演'),
        'vod_area': _field(html, '地区'),
        'vod_lang': _field(html, '语言'),
        'vod_year': _field(html, '年份'),
        'vod_remarks': _field(html, '更新') or _field(html, '集数'),
        'vod_content': desc,
    }
    tabs = re.findall(r'data-dropdown-value="([^"]+)"', html)
    blocks = re.split(r'<div class="module-play-list">', html)[1:]
    play_from, play_url = [], []
    for i, b in enumerate(blocks):
        eps = re.findall(r'href="/play/(\d+-\d+-\d+\.html)"[^>]*>\s*<span>([^<]*?)</span>', b)
        if not eps:
            continue
        eps_urls = []
        for e in eps:
            name = _clean(e[1]) or ('第%d集' % (len(eps_urls) + 1))
            eps_urls.append((name, _url(SITE['base'], '/play/' + e[0])))
        fname = tabs[i] if i < len(tabs) and tabs[i] else '线路%d' % (len(play_from) + 1)
        play_from.append(fname)
        play_url.append('#'.join('%s$%s' % (e[0], e[1]) for e in eps_urls))
    vod['vod_play_from'] = '$$$'.join(play_from)
    vod['vod_play_url'] = '$$$'.join(play_url)
    _cache_put(_DETAIL_CACHE, vid, vod)
    return vod


# ================= 播放 =================
def _extract_player_json(html):
    start = html.find('player_aaaa')
    if start < 0:
        return None
    jstart = html.find('{', start)
    if jstart < 0:
        return None
    depth = 0
    i = jstart
    in_str = False
    esc = False
    while i < len(html):
        c = html[i]
        if in_str:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    break
        i += 1
    raw = html[jstart:i + 1]
    try:
        return json.loads(raw)
    except Exception:
        return None


def _pick_data_url(d):
    if isinstance(d, dict):
        for k in ('url', 'play_url', 'src', 'link', 'path'):
            v = d.get(k)
            if v:
                return v
        return ''
    if isinstance(d, str):
        return d
    return ''


def _decode_and_probe(enc2, referer):
    # 1) 官方解密
    real = _sign(enc2)
    if real and real.startswith('http'):
        real = _fix_url(real)
        if _is_direct(real):
            return real
        if _probe_m3u8(real, referer):
            return real
        # 解密成功但不是已知直链，也交给外壳，比继续尝试更快
        return real
    # 2) 本身是直链
    if enc2.startswith('http') and _is_direct(enc2):
        return _fix_url(enc2)
    # 3) 纯 base64
    b = _b64d(enc2)
    if b and b.startswith('http'):
        b = _fix_url(b)
        if _is_direct(b) or _probe_m3u8(b, referer):
            return b
    # 4) 二次 base64
    if b and not b.startswith('http'):
        b2 = _b64d(b)
        if b2 and b2.startswith('http') and _is_direct(b2):
            return _fix_url(b2)
    return ''


def _api_resolve(enc, referer=None):
    if not enc:
        return ''
    c = _ENC_CACHE.get(enc)
    if c:
        return c
    api = _url(SITE['base'], SITE['api_path'])
    # 参数名顺序：vid 最可能；命中 code=200 后立刻停止换参数
    for key in ('vid', 'url', 'id'):
        jr, _ = _post_json(api, {key: enc}, referer=referer, timeout=6)
        if not jr or not isinstance(jr, dict):
            continue
        data = jr.get('data')
        enc2 = ''
        if isinstance(data, dict):
            enc2 = _pick_data_url(data)
        elif isinstance(data, str):
            enc2 = data
        if not enc2:
            for k2 in ('url', 'play_url', 'src', 'link'):
                if jr.get(k2):
                    enc2 = jr[k2]
                    break
        if enc2:
            real = _decode_and_probe(enc2, referer)
            if real:
                _cache_put(_ENC_CACHE, enc, real, maxsize=500)
                return real
        # 参数对了（code=200）但解密失败，换参数无意义
        code_ok = str(jr.get('code', '')).strip() in ('200', '1')
        if code_ok:
            break
    return ''


def play(url):
    if not url:
        return {'parse': 1, 'url': url}
    cached = _PLAY_CACHE.get(url)
    if cached:
        return cached
    now = time.time()
    fail_ts = _PLAY_FAIL.get(url)
    if fail_ts and now - fail_ts < 60:
        return {'parse': 1, 'url': url}

    # 播放页：超时 8s、最多 2 次
    html, _ = _http(url, referer=SITE['base'], timeout=8, retries=2)
    if not html:
        _PLAY_FAIL[url] = now
        return {'parse': 1, 'url': url}

    # 快速路径：播放页里直接有 m3u8（无需再调接口）
    m3 = re.search(r'(https?://[^"\'\s]+?\.m3u8[^"\'\s]*)', html)
    if m3:
        r = {'parse': 0, 'url': _fix_url(m3.group(1))}
        _cache_put(_PLAY_CACHE, url, r)
        return r

    # 提取 player_aaaa 里的加密串候选
    encs = []
    j = _extract_player_json(html)
    if j:
        for k in ('url', 'url_next', 'play_url', 'src'):
            v = j.get(k)
            if isinstance(v, str):
                v = v.replace('\\/', '/').strip()
                if v and v not in encs:
                    encs.append(v)
    # 兜底：全文再找一次（限长，减少误判）
    if not encs:
        for mm in re.finditer(r'"url"\s*:\s*"([^"]{16,})"', html):
            v = mm.group(1).replace('\\/', '/').strip()
            if v and v not in encs:
                encs.append(v)

    # 若其中某个本身就是直链，直接返回
    for e in encs:
        if e.startswith('http') and _is_direct(e):
            r = {'parse': 0, 'url': _fix_url(e)}
            _cache_put(_PLAY_CACHE, url, r)
            return r

    # 调接口 + 解密
    for enc in encs:
        real = _api_resolve(enc, referer=url)
        if real:
            r = {'parse': 0, 'url': real}
            _cache_put(_PLAY_CACHE, url, r)
            return r

    # 兜底 mp4/flv
    m4 = re.search(r'(https?://[^"\'\s]+\.(?:mp4|flv)[^"\'\s]*)', html)
    if m4:
        r = {'parse': 0, 'url': _fix_url(m4.group(1))}
        _cache_put(_PLAY_CACHE, url, r)
        return r

    _PLAY_FAIL[url] = now
    return {'parse': 1, 'url': url}


# ================= 搜索 =================
def _search_suggest(wd):
    url = _url(SITE['base'], '/index.php/ajax/suggest') + '?wd=' + quote(wd) + '&mid=1'
    html, _ = _http(url, timeout=8, retries=2)
    if not html:
        return []
    try:
        j = json.loads(html)
    except Exception:
        return []
    if not isinstance(j, dict) or j.get('code') != 1:
        return []
    out = []
    for it in j.get('list') or []:
        out.append({
            'vod_id': str(it.get('id', '')),
            'vod_name': it.get('name', ''),
            'vod_pic': it.get('pic', ''),
            'type_name': '',
            'vod_remarks': '',
        })
    return out


def search(key):
    wd = quote(key)
    url = _url(SITE['base'], SITE['search_path']) + '?' + SITE['search_key'] + '=' + wd
    html, _ = _http(url, timeout=8, retries=2)
    if html and '系统安全验证' not in html:
        lst = _vod_list(html)
        if lst:
            return lst
    return _search_suggest(key)


# ================= 顶层接口 =================
def _class_list():
    return [{'type_id': tid, 'type_name': name} for tid, name in SITE['class']]


def _pick_vid(raw):
    m = re.search(r'(\d+)', str(raw))
    return m.group(1) if m else str(raw)


class Spider(_EngineSpider):
    def init(self, extend=""):
        pass

    def homeContent(self, filter=False):
        return {'class': _class_list(), 'list': home()}

    def homeVideoContent(self):
        return {'list': home()}

    def categoryContent(self, tid, pg, filter=False, extend=""):
        pg = int(pg) if str(pg).isdigit() else 1
        vlist = list_page(tid, pg)
        return {'page': pg, 'pagecount': 9999, 'limit': 40,
                'total': 99999, 'list': vlist}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, list) and ids else ids
        vid = _pick_vid(raw)
        vod = detail(vid)
        return {'list': [vod]} if vod else {'list': []}

    def searchContent(self, key, quick=False, pg="1"):
        return {'list': search(key)}

    def playerContent(self, flag, id, vipFlags):
        s = str(id).strip()
        if s.startswith('http'):
            return play(s)
        nums = re.findall(r'\d+', s)
        if len(nums) >= 3:
            u = _url(SITE['base'], SITE['play_path'].format(
                vid=nums[0], sid=nums[1], nid=nums[2]))
            return play(u)
        if nums:
            u = _url(SITE['base'], SITE['detail_path'].format(vid=nums[0]))
            return {'parse': 1, 'url': u}
        return {'parse': 1, 'url': s}


def homeContent(filter=False):
    return Spider().homeContent(filter)

def homeVideoContent():
    return Spider().homeVideoContent()

def categoryContent(tid, pg, filter=False, extend=""):
    return Spider().categoryContent(tid, pg, filter, extend)

def detailContent(ids):
    return Spider().detailContent(ids)

def searchContent(key, quick=False, pg="1"):
    return Spider().searchContent(key, quick, pg)

def playerContent(flag, id, vipFlags):
    return Spider().playerContent(flag, id, vipFlags)