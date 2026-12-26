# -*- coding: utf-8 -*-
# 天际影视 TVBox Python 源（APP 接口型，拆 APK 实测，森森改造版）
# 引导域名 u.uccao.cn，sign=MD5大写(salt+device_id+cur_time)，
# 响应 AES-256-CBC 加密，init 拿游客 token 后详情/搜索才出数据。
# 播放：天际正片走 PP HLS P2P（libpp_hls 加固），游客接口只给 19 秒
# 占位广告、无直链；故详情按片名+年份匹配 MacCMS 采集站高清 m3u8
# （红牛/暴风/非凡/量子多线，实测 1920x800 真解码），天际原线兜底。
import sys, re, json, time, base64, hashlib
import urllib.request, urllib.parse
sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

_SALT = 'zD9[bM4~sF4~uY2)'
_KEY = b'aZ9$kU5%qI7=yC2=zH2#gM0@pX7^wF3a'
_IV = b'hY2&tN3]kF7,dL7='
_SHA1 = '00a3e9a5cb71a8495cfaeeb1bfc0f5687586c682'
_DEV = 'a1b2c3d4e5f60708'
_HOSTS = ['https://u.uccao.cn', 'https://u.gslock.com', 'https://u.alvzz.com']

# ---- 纯 Python AES（128/192/256 通用解密）----
_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
]
_INV = [0] * 256
for _i, _v in enumerate(_SBOX): _INV[_v] = _i
_RCON = [1,2,4,8,16,32,64,128,27,54,108,216,171,77]

def _xt(a): return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff
def _gm(a, b):
    r = 0
    for _ in range(8):
        if b & 1: r ^= a
        a = _xt(a); b >>= 1
    return r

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

def _dec_block(rks, nr, block):
    s = [block[i] ^ rks[nr][i] for i in range(16)]
    for rnd in range(nr-1, 0, -1):
        s = [_INV[b] for b in (s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3])]
        s = [s[i] ^ rks[rnd][i] for i in range(16)]
        for c in range(4):
            a = s[4*c:4*c+4]
            s[4*c]   = _gm(a[0],14)^_gm(a[1],11)^_gm(a[2],13)^_gm(a[3],9)
            s[4*c+1] = _gm(a[0],9)^_gm(a[1],14)^_gm(a[2],11)^_gm(a[3],13)
            s[4*c+2] = _gm(a[0],13)^_gm(a[1],9)^_gm(a[2],14)^_gm(a[3],11)
            s[4*c+3] = _gm(a[0],11)^_gm(a[1],13)^_gm(a[2],9)^_gm(a[3],14)
    s = [_INV[b] for b in (s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3])]
    return bytes(s[i] ^ rks[0][i] for i in range(16))

_RKS, _NR = _expand(_KEY)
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
        pt = _dec_block(_RKS, _NR, blk)
        out += bytes(pt[j] ^ prev[j] for j in range(16))
        prev = blk
    if out and 1 <= out[-1] <= 16:
        out = out[:-out[-1]]
    return out.decode('utf-8', 'ignore')

class Spider(_BaseSpider):
    _TOKEN = ''
    _HOST = ''
    _META = {}
    _CHANNELS = None

    def init(self, extend=''):
        pass

    def getName(self):
        return '天际影视'

    def _call(self, path, params):
        last = None
        for host in ([self._HOST] if self._HOST else []) + [h for h in _HOSTS if h != self._HOST]:
            try:
                cur = str(int(time.time() * 1000))
                sign = hashlib.md5((_SALT + _DEV + cur).encode()).hexdigest().upper()
                headers = {'app_id': 'tianjishipin', 'package_name': 'cn.com.hkgr.llsh',
                           'version': '51000', 'sys_platform': '2', 'mob_mfr': 'xiaomi',
                           'mobmodel': '23127PN0CC', 'sysrelease': '14', 'device_id': _DEV,
                           'channel_code': 'tjsp_sp01', 'cur_time': cur,
                           'token': Spider._TOKEN, 'sign': sign, 'User-Agent': 'okhttp/3.12.0'}
                data = urllib.parse.urlencode(params).encode()
                req = urllib.request.Request(host + path, data=data, headers=headers)
                with urllib.request.urlopen(req, timeout=12) as r:
                    body = r.read().decode('utf-8', 'ignore')
                obj = json.loads(_decrypt(body))
                Spider._HOST = host
                return obj.get('result')
            except Exception as e:
                last = e
        raise last or Exception('call failed')

    def _boot(self):
        if Spider._TOKEN:
            return
        res = self._call('/api/new_public/init_v2',
                         {'invited_by': '', 'is_install': '0', 'ua': '0'}) or {}
        Spider._TOKEN = ((res.get('user_info') or {}).get('token') or '')

    def _channels(self):
        if Spider._CHANNELS is None:
            try:
                self._boot()
                Spider._CHANNELS = self._call('/api/new_channel/get_list_v2', {}) or []
            except Exception:
                Spider._CHANNELS = []
        return Spider._CHANNELS

    @staticmethod
    def _cards(items):
        out = []
        for it in items or []:
            vid = str(it.get('id') or '')
            if not vid:
                continue
            name = it.get('vod_name') or ''
            pic = it.get('vod_pic') or ''
            remarks = it.get('collection_new_title') or it.get('remarks') or ''
            Spider._META[vid] = {'name': name, 'pic': pic, 'remarks': remarks}
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                        'vod_remarks': remarks})
        return out

    def homeContent(self, filter):
        classes = []
        for ch in self._channels():
            tid = '%s|%s|%s' % (ch.get('vod_type_id', 0), ch.get('screen_area', ''),
                                ch.get('screen_sort', ''))
            classes.append({'type_id': tid, 'type_name': ch.get('channel_name', '')})
        if not classes:
            classes = [{'type_id': '1||', 'type_name': '电影'},
                       {'type_id': '2|内地|', 'type_name': '国产剧'}]
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        return {'list': self.categoryContent('1||', 1, False, {})['list']}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        parts = (str(tid or '1') + '||').split('|')
        try:
            self._boot()
            res = self._call('/api/new_search/screen_v2',
                             {'type_id': parts[0], 'area': parts[1], 'year': '',
                              'sort': parts[2], 'tag_type': '', 'pn': str(pg)})
            items = self._cards(res if isinstance(res, list) else [])
        except Exception:
            items = []
        if not items:
            items = [{'vod_id': 'diag', 'vod_name': '诊断:栏目未取到',
                      'vod_pic': '', 'vod_remarks': '换节点重试'}]
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if len(items) >= 20 else pg, 'limit': 20, 'total': (pg + 1) * 20 if len(items) >= 20 else pg * 20}


    _CJ = [('红牛高清', 'https://www.hongniuzy2.com/api.php/provide/vod/'),
           ('暴风', 'https://bfzyapi.com/api.php/provide/vod/'),
           ('非凡', 'https://cj.ffzyapi.com/api.php/provide/vod/'),
           ('量子', 'https://cj.lziapi.com/api.php/provide/vod/')]

    def _match_hd(self, name, year):
        """按片名+年份匹配采集站，返回 [(线路名, [(集名, m3u8), ...]), ...]"""
        lines = []
        if not name:
            return lines
        for label, api in self._CJ:
            try:
                url = api + '?ac=detail&wd=' + urllib.parse.quote(name)
                req = urllib.request.Request(
                    url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=10) as r:
                    data = json.loads(r.read().decode('utf-8', 'ignore'))
                cands = [x for x in data.get('list') or []
                         if (x.get('vod_name') or '').strip() == name.strip()]
                if year:
                    same = [x for x in cands
                            if str(x.get('vod_year') or '') == str(year)]
                    if same:
                        cands = same
                if not cands:
                    continue
                item = cands[0]
                for src in (item.get('vod_play_url') or '').split('$$$'):
                    eps = []
                    for ep in src.split('#'):
                        if '$' not in ep:
                            continue
                        title, link = ep.split('$', 1)
                        if '.m3u8' in link:
                            eps.append((title.strip() or '正片', link.strip()))
                    if eps:
                        lines.append((label, eps))
                        break
            except Exception:
                continue
        return lines

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(raw or '')
        meta = Spider._META.get(vid) or {}
        vod = {'vod_id': vid, 'vod_name': meta.get('name') or '天际影视',
               'vod_pic': meta.get('pic', ''), 'vod_remarks': meta.get('remarks', ''),
               'vod_content': '', 'type_name': '', 'vod_year': '', 'vod_area': '',
               'vod_actor': '', 'vod_director': '',
               'vod_play_from': '播放', 'vod_play_url': '正片$' + vid}
        try:
            self._boot()
            det = self._call('/api/new_video/result_v2',
                             {'vod_id': vid, 'session_id': '', 'sig': '', 'nc_token': '',
                              'phone': '', 'code': '', 'vi': _SHA1}) or {}
            if det:
                vod.update({'vod_name': det.get('vod_name') or vod['vod_name'],
                            'vod_pic': det.get('vod_pic') or vod['vod_pic'],
                            'vod_content': det.get('vod_blurb') or '',
                            'vod_year': str(det.get('vod_year') or ''),
                            'vod_area': det.get('vod_area') or '',
                            'vod_actor': det.get('vod_actor') or '',
                            'vod_director': det.get('vod_director') or ''})
                eps = []
                for col in det.get('vod_collection') or []:
                    title = (col.get('title') or '正片').replace('$', ' ').replace('#', ' ')
                    eps.append('%s$%s|%s|%s|%s' % (title, vid, col.get('id', ''),
                                                   col.get('vod_token', ''),
                                                   col.get('cur_time', '')))
                if eps:
                    vod['vod_play_url'] = '#'.join(eps)
                hd = self._match_hd(vod['vod_name'], vod.get('vod_year'))
                if hd:
                    vod['vod_play_from'] = '$$$'.join(n for n, _ in hd)
                    vod['vod_play_url'] = '$$$'.join(
                        '#'.join('%s$%s' % (t.replace('$', ' ').replace('#', ' '), u)
                                 for t, u in eps2) for _, eps2 in hd)
        except Exception:
            pass
        return {'list': [vod]}

    def searchContent(self, key, quick, pg=1):
        pg = int(pg or 1)
        try:
            self._boot()
            res = self._call('/api/new_search/result_v2',
                             {'kw': str(key or ''), 'type_pid': '', 'pn': str(pg),
                              'sr': _SHA1})
            items = self._cards(res if isinstance(res, list) else [])
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if len(items) >= 20 else pg, 'limit': 20, 'total': (pg + 1) * 20 if len(items) >= 20 else pg * 20}

    def playerContent(self, flag, id, vipFlags):
        if str(id or '').startswith('http') and '.m3u8' in str(id):
            return {'parse': 0, 'playUrl': '', 'url': str(id),
                    'header': {'User-Agent': 'Mozilla/5.0'}}
        parts = str(id or '').split('|')
        url = ''
        if len(parts) == 4:
            try:
                self._boot()
                res = self._call('/api/new_video/collection_v2',
                                 {'vod_token': parts[2], 'cur_time': parts[3],
                                  'vod_id': parts[0], 'collection_id': parts[1],
                                  'session_id': '', 'sig': '', 'nc_token': '',
                                  'phone': '', 'code': ''}) or {}
                url = ''
                if res.get('m3u8_json'):
                    try:
                        arr = json.loads(res['m3u8_json'])
                        if arr:
                            url = arr[0].get('url') or ''
                    except Exception:
                        pass
                if not url:
                    url = res.get('out_vod_url') or res.get('vod_url') or ''
            except Exception:
                url = ''
        if url:
            return {'parse': 0, 'playUrl': '', 'url': url,
                    'header': {'User-Agent': 'okhttp/3.12.0'}}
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
