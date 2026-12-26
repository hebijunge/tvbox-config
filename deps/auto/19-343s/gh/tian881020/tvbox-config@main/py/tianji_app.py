# -*- coding: utf-8 -*-
# 天际影视新（自写版）: APP接口型打法
# 目录/搜索/详情走APP签名+AES加密接口(游客token); 原站播放为P2P占位无直链,
# 故详情按片名+年份并行匹配MacCMS采集站高清m3u8多线, 原线保留兜底。
# 规格: 首页快照秒开+后台刷新, 单请求5s/总预算12s, 失败显示原因不空白。
import sys, re, json, time, base64, hashlib, threading, zlib
import urllib.request, urllib.parse
sys.path.append('..')
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        try:
            from base import Spider as _Base
        except Exception:
            class _Base(object):
                def log(self, *a): pass

_SALT = 'zD9[bM4~sF4~uY2)'
_KEY = b'aZ9$kU5%qI7=yC2=zH2#gM0@pX7^wF3a'
_IV = b'hY2&tN3]kF7,dL7='
_SHA1 = '00a3e9a5cb71a8495cfaeeb1bfc0f5687586c682'
_DEV = 'a1b2c3d4e5f60708'
_HOSTS = ['https://u.uccao.cn', 'https://u.gslock.com', 'https://u.alvzz.com']
_UA = 'Mozilla/5.0 (Linux; Android 14; 23127PN0CC Build/UKQ1.230804.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36'
_BAD = ('未成年', '偷拍', '乱伦', '幼女', '萝莉')

# ---- 纯Python AES-256-CBC解密(S盒算法生成, 无第三方依赖) ----
def _gf_mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1: r ^= a
        a = ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff
        b >>= 1
    return r

def _make_sbox():
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if _gf_mul(i, j) == 1:
                inv[i] = j; break
    sbox = []
    for i in range(256):
        x = inv[i]; s = x
        for k in range(1, 5):
            s ^= ((x << k) | (x >> (8 - k))) & 0xff
        sbox.append((s ^ 0x63) & 0xff)
    return sbox

_SBOX = _make_sbox()
_INV = [0] * 256
for _i, _v in enumerate(_SBOX): _INV[_v] = _i
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54, 108, 216, 171, 77]

def _expand(key):
    nk = len(key) // 4; nr = nk + 6
    w = [list(key[i*4:(i+1)*4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i-1])
        if i % nk == 0:
            t = [_SBOX[t[1]] ^ _RCON[i//nk - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[x] for x in t]
        w.append([w[i-nk][j] ^ t[j] for j in range(4)])
    return [[w[4*r+c][row] for c in range(4) for row in range(4)] for r in range(nr+1)], nr

_RKS, _NR = _expand(_KEY)

def _dec_block(block):
    s = [block[i] ^ _RKS[_NR][i] for i in range(16)]
    for rnd in range(_NR-1, 0, -1):
        s = [_INV[s[i]] for i in (0,13,10,7,4,1,14,11,8,5,2,15,12,9,6,3)]
        s = [s[i] ^ _RKS[rnd][i] for i in range(16)]
        for c in range(4):
            a = s[4*c:4*c+4]
            s[4*c]   = _gf_mul(a[0],14)^_gf_mul(a[1],11)^_gf_mul(a[2],13)^_gf_mul(a[3],9)
            s[4*c+1] = _gf_mul(a[0],9)^_gf_mul(a[1],14)^_gf_mul(a[2],11)^_gf_mul(a[3],13)
            s[4*c+2] = _gf_mul(a[0],13)^_gf_mul(a[1],9)^_gf_mul(a[2],14)^_gf_mul(a[3],11)
            s[4*c+3] = _gf_mul(a[0],11)^_gf_mul(a[1],13)^_gf_mul(a[2],9)^_gf_mul(a[3],14)
    s = [_INV[s[i]] for i in (0,13,10,7,4,1,14,11,8,5,2,15,12,9,6,3)]
    return bytes(s[i] ^ _RKS[0][i] for i in range(16))

def _decrypt(text):
    try:
        from javax.crypto import Cipher
        from javax.crypto.spec import SecretKeySpec, IvParameterSpec
        c = Cipher.getInstance('AES/CBC/PKCS5Padding')
        c.init(c.DECRYPT_MODE, SecretKeySpec(_KEY, 'AES'), IvParameterSpec(_IV))
        return bytes(bytearray(c.doFinal(base64.b64decode(text.strip())))).decode('utf-8', 'ignore')
    except Exception:
        pass
    raw = base64.b64decode(text.strip())
    out, prev = b'', _IV
    for i in range(0, len(raw) - 15, 16):
        blk = raw[i:i+16]
        pt = _dec_block(blk)
        out += bytes(pt[j] ^ prev[j] for j in range(16))
        prev = blk
    if out and 1 <= out[-1] <= 16:
        out = out[:-out[-1]]
    return out.decode('utf-8', 'ignore')

# 首页快照(栏目+推荐卡片), 后台刷新覆盖; 占位由实测数据注入
_SNAP_B64 = 'eNqll9tyFFUUhl+FyjVD7/OBW73wAbyzKGsfNUBMisQDEqpQDMwEE6AqAjEDoWIOQohJjGiYnF5m+jBXvoJrSMUSuiNOeze9917dX6/+17/WXBtyl834+ND5Mx9dG5q4OhY+HvZwMYQmJ4fOnjle+cyMhP5aNvtzMXNv6PrZM28cJZPpram0vVUOSBcOup21tLVWiqG44v754kbl2aqje/tFq1M6yv4NJdtfLwVUYsy9TA+2K14zP5yF21QEwHoFN5nsLT6rDOivVwSwyezhStZ+UZF5WK+ghyeszme7mxUBu5vVSNnOVh9JlyNgox9xATYuD49PHCvii1F/kimpKGb9sP7a32ldnunu3S5uTBXfzOULi/xkf2zY9bc/nZgYO58kXw6PnPvq64tXL10850ZHks/HLo8an8C5hCAiMMEiEdwa5bWVPkSLsDJIOq5ZZNHESAI6d3Hsk5ObXwkj5sql8dfU00vpVPP4Pf/JSqUWb7N29250XzWz7+5mNx6ny+vp6u1atAjjhk5YDDFKj51wWnojMQsEUx0I0hYuxSm8vfVH2e5UmRdhUspt9mKpOJrNHq/0Dud7y/d6q7fq8CKFeQOjJCpilbGRYU2sFjLiYLQiCtGAvWRqMGChKSEl4Js73YOn3U5NToL7nMIApkNWMa65xswqKZS0wUh4pMRu0MQyjt/mzJ91sifPa0FqxPqQxENWtQ9O0iCIDN4FLAwXwnljpPSnQOa/LhebG3mrLFghJKGl4ppa7+7N1+KUhDRYEqxHDMrJMx8QMwi0yihRWDBOBJd8wFwqSlCJcXoRaqlm2ctESsMDV4oLo7TjzBgmKRKWI2Kd5acR4jIcSLhUQd3D1az5CPwOsl4PEbEEBcK0ZaA/SACo3mCPtA7MGuItEewUxA/eLzNiUSHGucX0+wfpzHbW7uTNW+nd++lyu542sWpg4I3GB8JD4MxqZ4KnLEQEUhXGEOP04B+9xJxtzqWLnXRrP5teTn/6H18fGxcYZy5o5HwIRqAQuYDiJ5F5HAZIrVRIlA10Ld/e6e4f1Pz2OlGaK8uBDjIYHUVUCR6xNlgQyKhT/x0Q3uodvZP9uf9jvtdMt6FL3QHZ1oBGYKKiQWXClWRgKcITbbl2ljlqEWHUW+BwekANCEl5yeyL9qNiYaF7+DT9bSN7sNVnfrhSz6soaohEoqBsIJqCDXjCgrPQWgmVzlOwLUsGlq3mpYQf3SyO/kh/WQfY7m6rd3smP3heV7wNnCgvlDWCOc6NijAdecEV0wKaAcbCxsGQmXzXdFVbERwlGEWOI0EUa+twRMZ6Rx3HkhONJJeDphfGilK5tVt5cztr3u/uvUg7093d6WKrWTO9NIlGUyqFdooiF2VwzIpouMRSw7giTgNGFa2BKlnqrfnKk2x2CYSQP/yhOHpVcxIkMAnySK3kTIFtURaJJ85KaY2XkWkNo8spoB++V2FicLxUZ62d3vxMeuewt/HtQJTBD4+eOBk0hgRGAsfAz7DymDuwWcK9wTADSgcatnYAs4WvX05o61W+NpNOvcxn7/TNoN3JlrbAxoqN1ZoaIADdd2HGQbDYSQQlDYKGJEv4hXx/KhzQyHhFlzieYNKVneL3nXr+hV8PrjYEheHPgAVzkFgHaG5K6qi41A5Rad6BeuH6XwCwa/c='

def _snap():
    try:
        return json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
    except Exception:
        return {'class': [{'type_id': '1||', 'type_name': '电影'},
                          {'type_id': '2|内地|', 'type_name': '国产剧'}], 'list': []}

class Spider(_Base):
    _TOKEN = ''
    _HOST = ''
    _META = {}
    _CLASSES = None
    _HOME_LIST = None
    _LOCK = threading.Lock()

    def init(self, extend=''):
        pass

    def getName(self):
        return '天际影视新'

    # ---- APP接口层 ----
    def _call(self, path, params, deadline=None):
        deadline = deadline or (time.time() + 12)
        last = None
        hosts = ([self._HOST] if self._HOST else []) + [h for h in _HOSTS if h != self._HOST]
        for host in hosts:
            left = deadline - time.time()
            if left <= 0.5:
                break
            try:
                cur = str(int(time.time() * 1000))
                sign = hashlib.md5((_SALT + _DEV + cur).encode()).hexdigest().upper()
                headers = {'app_id': 'tianjishipin', 'package_name': 'cn.com.hkgr.llsh',
                           'version': '51000', 'sys_platform': '2', 'mob_mfr': 'xiaomi',
                           'mobmodel': '23127PN0CC', 'sysrelease': '14', 'device_id': _DEV,
                           'channel_code': 'tjsp_sp01', 'cur_time': cur,
                           'token': Spider._TOKEN, 'sign': sign, 'User-Agent': 'okhttp/3.12.0'}
                req = urllib.request.Request(host + path,
                        data=urllib.parse.urlencode(params).encode(), headers=headers)
                with urllib.request.urlopen(req, timeout=min(5, left)) as r:
                    body = r.read().decode('utf-8', 'ignore')
                obj = json.loads(_decrypt(body))
                Spider._HOST = host
                return obj.get('result')
            except Exception as e:
                last = e
        raise last or Exception('接口无响应')

    def _boot(self, deadline=None):
        if Spider._TOKEN:
            return
        with Spider._LOCK:
            if Spider._TOKEN:
                return
            res = self._call('/api/new_public/init_v2',
                             {'invited_by': '', 'is_install': '0', 'ua': '0'}, deadline) or {}
            Spider._TOKEN = ((res.get('user_info') or {}).get('token') or '')
            if not Spider._TOKEN:
                raise Exception('游客token未取到')

    @staticmethod
    def _cards(items):
        out = []
        for it in items or []:
            vid = str(it.get('id') or '')
            name = (it.get('vod_name') or '').strip()
            if not vid or not name or any(b in name for b in _BAD):
                continue
            pic = it.get('vod_pic') or ''
            remarks = it.get('collection_new_title') or it.get('remarks') or ''
            Spider._META[vid] = {'name': name, 'pic': pic, 'remarks': remarks}
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                        'vod_remarks': remarks})
        return out

    @staticmethod
    def _fail(msg):
        return [{'vod_id': 'fail', 'vod_name': '加载失败: ' + str(msg)[:40],
                 'vod_pic': '', 'vod_remarks': '点返回重试'}]

    def _refresh_home(self):
        try:
            deadline = time.time() + 12
            self._boot(deadline)
            chans = self._call('/api/new_channel/get_list_v2', {}, deadline) or []
            classes = [{'type_id': '%s|%s|%s' % (c.get('vod_type_id', 0),
                        c.get('screen_area', ''), c.get('screen_sort', '')),
                        'type_name': c.get('channel_name', '')} for c in chans
                       if c.get('channel_name')]
            if classes:
                Spider._CLASSES = classes
            res = self._call('/api/new_search/screen_v2',
                             {'type_id': '1', 'area': '', 'year': '', 'sort': '',
                              'tag_type': '', 'pn': '1'}, deadline)
            cards = self._cards(res if isinstance(res, list) else [])
            if cards:
                Spider._HOME_LIST = cards
        except Exception:
            pass

    def homeContent(self, filter):
        snap = _snap()
        threading.Thread(target=self._refresh_home, daemon=True).start()
        return {'class': Spider._CLASSES or snap.get('class') or [], 'filters': {}}

    def homeVideoContent(self):
        if Spider._HOME_LIST:
            return {'list': Spider._HOME_LIST}
        snap = _snap()
        for c in snap.get('list') or []:
            Spider._META.setdefault(c['vod_id'], {'name': c['vod_name'],
                                    'pic': c.get('vod_pic', ''),
                                    'remarks': c.get('vod_remarks', '')})
        return {'list': snap.get('list') or self._fail('首页快照为空')}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        parts = (str(tid or '1') + '||').split('|')
        try:
            deadline = time.time() + 12
            self._boot(deadline)
            res = self._call('/api/new_search/screen_v2',
                             {'type_id': parts[0], 'area': parts[1], 'year': '',
                              'sort': parts[2], 'tag_type': '', 'pn': str(pg)}, deadline)
            items = self._cards(res if isinstance(res, list) else [])
            if not items:
                items = self._fail('栏目无数据')
        except Exception as e:
            items = self._fail(e)
        more = len(items) >= 20
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if more else pg,
                'limit': 20, 'total': (pg + 1) * 20 if more else pg * 20}

    def searchContent(self, key, quick, pg=1):
        pg = int(pg or 1)
        try:
            deadline = time.time() + 12
            self._boot(deadline)
            res = self._call('/api/new_search/result_v2',
                             {'kw': str(key or ''), 'type_pid': '', 'pn': str(pg),
                              'sr': _SHA1}, deadline)
            items = self._cards(res if isinstance(res, list) else [])
            if not items:
                items = self._fail('没搜到')
        except Exception as e:
            items = self._fail(e)
        more = len(items) >= 20
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if more else pg,
                'limit': 20, 'total': (pg + 1) * 20 if more else pg * 20}

    # ---- 播放绕行层: MacCMS采集站按片名+年份匹配 ----
    _CJ = [('红牛高清', 'https://www.hongniuzy2.com/api.php/provide/vod/'),
           ('暴风', 'https://bfzyapi.com/api.php/provide/vod/'),
           ('非凡', 'https://cj.ffzyapi.com/api.php/provide/vod/'),
           ('量子', 'https://cj.lziapi.com/api.php/provide/vod/')]

    @staticmethod
    def _norm(s):
        return re.sub(r'[\s\-_:：·・]', '', str(s or '')).lower()

    def _match_one(self, label, api, name, year, out):
        try:
            url = api + '?ac=detail&wd=' + urllib.parse.quote(name)
            req = urllib.request.Request(url, headers={'User-Agent': _UA})
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.loads(r.read().decode('utf-8', 'ignore'))
            cands = [x for x in data.get('list') or []
                     if self._norm(x.get('vod_name')) == self._norm(name)]
            if year:
                same = [x for x in cands if str(x.get('vod_year') or '') == str(year)]
                if same:
                    cands = same
            if not cands:
                return
            for src in (cands[0].get('vod_play_url') or '').split('$$$'):
                eps = []
                for ep in src.split('#'):
                    if '$' not in ep:
                        continue
                    title, link = ep.split('$', 1)
                    if '.m3u8' in link:
                        eps.append((title.strip() or '正片', urllib.parse.quote(link.strip(), safe=':/?&=#%')))
                if eps:
                    out[label] = eps
                    return
        except Exception:
            pass

    def _match_hd(self, name, year):
        if not name:
            return []
        out = {}
        threads = [threading.Thread(target=self._match_one,
                                    args=(label, api, name, year, out), daemon=True)
                   for label, api in self._CJ]
        for t in threads: t.start()
        deadline = time.time() + 6
        for t in threads:
            t.join(max(0, deadline - time.time()))
        lines = [(label, out[label]) for label, _ in self._CJ if label in out]
        # 并行探活首集: 能通的排前, 不删线(本机403手机可能通)
        status = {}
        def probe(label, eps):
            try:
                req = urllib.request.Request(eps[0][1], headers={'User-Agent': _UA})
                with urllib.request.urlopen(req, timeout=3) as r:
                    status[label] = 0 if r.status == 200 else 1
                    r.read(64)
            except Exception as e:
                status[label] = 2 if '404' in str(e) else 1
        ts = [threading.Thread(target=probe, args=(l, e), daemon=True) for l, e in lines]
        for t in ts: t.start()
        dl = time.time() + 3.5
        for t in ts: t.join(max(0, dl - time.time()))
        lines.sort(key=lambda x: status.get(x[0], 1))
        return lines

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(raw or '')
        meta = Spider._META.get(vid) or {}
        vod = {'vod_id': vid, 'vod_name': meta.get('name') or '天际影视新',
               'vod_pic': meta.get('pic', ''), 'vod_remarks': meta.get('remarks', ''),
               'vod_content': '', 'type_name': '', 'vod_year': '', 'vod_area': '',
               'vod_actor': '', 'vod_director': '',
               'vod_play_from': '天际原线', 'vod_play_url': '正片$' + vid}
        try:
            deadline = time.time() + 12
            self._boot(deadline)
            det = self._call('/api/new_video/result_v2',
                             {'vod_id': vid, 'session_id': '', 'sig': '', 'nc_token': '',
                              'phone': '', 'code': '', 'vi': _SHA1}, deadline) or {}
            if not det:
                raise Exception('详情无数据')
            vod.update({'vod_name': det.get('vod_name') or vod['vod_name'],
                        'vod_pic': det.get('vod_pic') or vod['vod_pic'],
                        'vod_content': det.get('vod_blurb') or '',
                        'vod_year': str(det.get('vod_year') or ''),
                        'vod_area': det.get('vod_area') or '',
                        'vod_actor': det.get('vod_actor') or '',
                        'vod_director': det.get('vod_director') or ''})
            orig = []
            for col in det.get('vod_collection') or []:
                title = (col.get('title') or '正片').replace('$', ' ').replace('#', ' ')
                orig.append('%s$%s|%s|%s|%s' % (title, vid, col.get('id', ''),
                                                col.get('vod_token', ''),
                                                col.get('cur_time', '')))
            hd = self._match_hd(vod['vod_name'], vod.get('vod_year'))
            lines, urls = [], []
            for label, eps in hd:
                lines.append(label)
                urls.append('#'.join('%s$%s' % (t.replace('$', ' ').replace('#', ' '), u)
                                     for t, u in eps))
            if orig:
                lines.append('天际原线')
                urls.append('#'.join(orig))
            if lines:
                vod['vod_play_from'] = '$$$'.join(lines)
                vod['vod_play_url'] = '$$$'.join(urls)
        except Exception as e:
            vod['vod_content'] = '加载失败: ' + str(e)[:60]
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        sid = str(id or '')
        if sid.startswith('http') and '.m3u8' in sid:
            return {'parse': 0, 'playUrl': '', 'url': sid,
                    'header': {'User-Agent': _UA}}
        parts = sid.split('|')
        if len(parts) == 4:
            try:
                deadline = time.time() + 12
                self._boot(deadline)
                res = self._call('/api/new_video/collection_v2',
                                 {'vod_token': parts[2], 'cur_time': parts[3],
                                  'vod_id': parts[0], 'collection_id': parts[1],
                                  'session_id': '', 'sig': '', 'nc_token': '',
                                  'phone': '', 'code': ''}, deadline) or {}
                url = ''
                if res.get('m3u8_json'):
                    try:
                        arr = json.loads(res['m3u8_json'])
                        if arr:
                            url = arr[0].get('url') or ''
                    except Exception:
                        pass
                url = url or res.get('out_vod_url') or res.get('vod_url') or ''
                if url:
                    return {'parse': 0, 'playUrl': '', 'url': url,
                            'header': {'User-Agent': 'okhttp/3.12.0'}}
            except Exception:
                pass
        return {'parse': 1, 'playUrl': '', 'url': '', 'header': {}}

    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8'))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return ''

    def destroy(self):
        pass

    def liveContent(self, url):
        return {}

    def localProxy(self, param):
        return [404, 'text/plain', b'']

    def download(self, url):
        return ''
