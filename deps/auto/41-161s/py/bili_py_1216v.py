# coding=utf-8
# 哔哩哔哩 自建源：纯标准库，wbi 签名搜索 + 视频详情 + Cookie DASH→自建 MPD（电视端原生走 ExoPlayer，音画合一）+ MP4 兜底
import json
import time
import random
import string
import hashlib
import ssl
import sys
import glob
import urllib.request
import urllib.parse
import os
import re
import sqlite3

sys.path.append('..')

try:
    from base.spider import Spider as _Spider
except Exception:
    class _Spider(object):
        pass

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36'
REF = 'https://www.bilibili.com/'
BILI_COOKIE_BASE = 'https://cfg.m2027.icu/bili/cookie'
BILI_MPD_BASE = 'https://cfg.m2027.icu/bili/mpd'

TAB = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12,
       38, 41, 13, 37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62,
       11, 36, 20, 34, 44, 52]

_CTX = ssl._create_unverified_context()
_OPENER = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_CTX))


def _get(url, params=None, headers=None, timeout=15):
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers or {})
    with _OPENER.open(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'ignore')


def _post_text(url, data, headers=None, timeout=15):
    if isinstance(data, str):
        data = data.encode('utf-8')
    req = urllib.request.Request(url, data=data, headers=headers or {}, method='POST')
    with _OPENER.open(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'ignore')


def _clean(s):
    return str(s or '').replace('<em class="keyword">', '').replace('</em>', '').replace('&quot;', '"').replace('&amp;', '&')


_REC_MAP = [
    ('taocan1', '广场舞'),
    ('taocan2', '小姐姐'),
    ('meishi', '美食'),
    ('yanchanghui', '演唱会'),
    ('biancheng', '编程'),
    ('wushu', '武术'),
    ('xiqu', '戏曲'),
    ('tingshu', '有声小说'),
    ('qiulei', '足球'),
    ('qiuxing', '球星'),
    ('bili001', '动漫'),
    ('bilisong', '演唱会'),
    ('geqv', 'MV'),
]


def _rec_kw_by_json(j):
    jl = str(j or '').lower()
    for k, v in _REC_MAP:
        if k in jl:
            return v
    return ''


class Spider(_Spider):
    def getName(self):
        return '哔哩哔哩'

    def init(self, extend=''):
        if extend:
            self.extend = extend
        self.tk = ''
        try:
            raw = getattr(self, 'extend', '')
            cfg = json.loads(raw) if isinstance(raw, str) and raw.strip().startswith('{') else (raw if isinstance(raw, dict) else {})
            self.tk = str(cfg.get('tk') or cfg.get('token') or '').strip()
            hv = cfg.get('hevc')
            self.allow_hevc = bool(hv) and str(hv).lower() not in ('0', 'false', 'no', 'off')
            jj = str(cfg.get('json') or '').lower()
            self.rec_kw = _rec_kw_by_json(jj)
        except Exception:
            self.tk = ''
            self.allow_hevc = False
            self.rec_kw = ''
        self.cookie = self._cookie()
        self._quality_map = {}
        self.wbi_key = ''
        self.wbi_ts = 0

    def _cookie(self):
        parts = []
        try:
            ext = getattr(self, 'extend', '')
            cfg = json.loads(ext) if isinstance(ext, str) and ext.strip().startswith('{') else (ext if isinstance(ext, dict) else {})
            c = str(cfg.get('cookie') or '')
            if c.startswith('http://') or c.startswith('https://'):
                try:
                    c = _get(c, headers={'User-Agent': UA}, timeout=8)
                except Exception:
                    c = ''
            if c.strip().startswith('{'):
                try:
                    d = json.loads(c)
                    if isinstance(d, dict):
                        c = str(d.get('cookie') or d.get('Cookie') or '')
                except Exception:
                    pass
            if '=' in c:
                parts.append(c.strip().strip(';'))
        except Exception:
            pass
        if 'SESSDATA=' not in '; '.join(parts) and getattr(self, 'tk', ''):
            try:
                rc = _get(BILI_COOKIE_BASE + '?t=' + urllib.parse.quote(self.tk), headers={'User-Agent': UA}, timeout=10).strip()
                if 'SESSDATA=' in rc:
                    parts.append(rc.strip().strip(';'))
            except Exception:
                pass
        for t in (self._local_cookie(), self._buvid()):
            if t:
                parts.append(t.strip().strip(';'))
        out = []
        seen = set()
        for p in '; '.join(parts).split(';'):
            p = p.strip()
            if not p or '=' not in p:
                continue
            k = p.split('=', 1)[0].strip()
            if k in seen:
                continue
            seen.add(k)
            out.append(p)
        return '; '.join(out)

    def _merge_cookie(self, extra):
        parts = []
        for raw in (self.cookie or '', extra or ''):
            for p in str(raw).split(';'):
                p = p.strip()
                if p and '=' in p:
                    parts.append(p)
        out = []
        seen = set()
        for p in parts:
            k = p.split('=', 1)[0].strip()
            if k in seen:
                continue
            seen.add(k)
            out.append(p)
        self.cookie = '; '.join(out)
        return self.cookie

    def _ensure_cookie(self):
        # 有些播放器初始化时本地文件服务还没起来，播放前再补读一次 cookie
        if 'SESSDATA=' in self.cookie:
            return self.cookie
        now = time.time()
        if now - getattr(self, '_cookie_try_ts', 0) < 15:
            return self.cookie
        self._cookie_try_ts = now
        c = self._local_cookie()
        if (not c or 'SESSDATA=' not in c) and getattr(self, 'tk', ''):
            try:
                rc = _get(BILI_COOKIE_BASE + '?t=' + urllib.parse.quote(self.tk), headers={'User-Agent': UA}, timeout=10).strip()
                if 'SESSDATA=' in rc:
                    c = rc
            except Exception:
                pass
        if c:
            self._merge_cookie(c)
        return self.cookie

    def _app_cookie(self):
        """从 App 的 WebView Cookies / SharedPreferences 里捞 B 站登录 Cookie。"""
        parts = []
        bases = []
        try:
            for p in (os.getcwd(), os.path.dirname(os.path.abspath(__file__)), sys.path[0] if sys.path else ''):
                p = str(p or '')
                m = re.search(r'/data/(?:data|user/0)/([^/]+)', p)
                if m:
                    bases.append('/data/data/' + m.group(1))
                    bases.append('/data/user/0/' + m.group(1))
        except Exception:
            pass
        for pkg in ('com.fongmi.android.tv', 'com.fongmi.android.tv.python', 'com.tvbox.tw',
                    'com.tvbox.one', 'com.qingfeng.tv', 'com.tyys.tv', 'com.fongmi.android.tv.leanback'):
            bases.append('/data/data/' + pkg)
            bases.append('/data/user/0/' + pkg)
        bases = list(dict.fromkeys(bases))
        for base in bases:
            for rel in ('app_webview/Cookies', 'app_webview/Default/Cookies'):
                db = base + '/' + rel
                try:
                    con = sqlite3.connect('file:%s?mode=ro' % db, uri=True, timeout=2)
                    rows = con.execute("select host_key,name,value from cookies where host_key like '%bilibili.com%'").fetchall()
                    con.close()
                    for host, name, val in rows:
                        if name and val:
                            parts.append('%s=%s' % (name, val))
                except Exception:
                    pass
            for pat in ('shared_prefs/*.xml', 'files/*.xml', 'files/**/*.xml', 'app_webview/**/*.xml'):
                for fn in glob.glob(base + '/' + pat):
                    try:
                        t = open(fn, 'r', encoding='utf-8', errors='ignore').read()
                        for m in re.finditer(r'(SESSDATA|bili_jct|DedeUserID|DedeUserID__ckMd5)=([^;\s<"\']+)', t):
                            parts.append(m.group(1) + '=' + m.group(2))
                    except Exception:
                        pass
        out = []
        seen = set()
        for x in parts:
            k = x.split('=', 1)[0]
            if k not in seen:
                seen.add(k)
                out.append(x)
        return '; '.join(out)

    def _local_cookie(self):
        texts = []
        paths = [
            '/sdcard/TVBox/bili_cookie.txt', '/storage/emulated/0/TVBox/bili_cookie.txt',
            '/sdcard/Download/bili_cookie.txt', '/storage/emulated/0/Download/bili_cookie.txt',
            '/sdcard/TV/.bili', '/storage/emulated/0/TV/.bili',
            '/sdcard/TVBox/.bili', '/storage/emulated/0/TVBox/.bili',
            'TVBox/bili_cookie.txt', 'bili_cookie.txt',
            'files/TVBox/bili_cookie.txt', 'files/bili_cookie.txt',
            '/data/data/com.fongmi.android.tv/files/TVBox/bili_cookie.txt',
            '/data/user/0/com.fongmi.android.tv/files/TVBox/bili_cookie.txt',
            '/data/data/com.fongmi.android.tv/files/bili_cookie.txt',
            '/data/user/0/com.fongmi.android.tv/files/bili_cookie.txt',
        ]
        for pat in (
            '/sdcard/Android/data/*/files/TVBox/bili_cookie.txt',
            '/storage/emulated/0/Android/data/*/files/TVBox/bili_cookie.txt',
            '/sdcard/Android/data/*/files/bili_cookie.txt',
            '/storage/emulated/0/Android/data/*/files/bili_cookie.txt',
            '/data/data/*/files/TVBox/bili_cookie.txt',
            '/data/user/0/*/files/TVBox/bili_cookie.txt',
            '/data/data/*/files/bili_cookie.txt',
            '/data/user/0/*/files/bili_cookie.txt',
        ):
            try:
                paths.extend(glob.glob(pat))
            except Exception:
                pass
        for path in paths:
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    texts.append(f.read())
            except Exception:
                pass
        for u in (
            'http://127.0.0.1:9978/file/TVBox/bili_cookie.txt',
            'http://127.0.0.1:9978/file/bili_cookie.txt',
        ):
            try:
                texts.append(_get(u, timeout=3))
            except Exception:
                pass
        app = self._app_cookie()
        if app:
            texts.append(app)
        for t in texts:
            t = str(t or '').strip()
            if not t:
                continue
            try:
                d = json.loads(t)
                if isinstance(d, dict):
                    t = str(d.get('cookie') or d.get('Cookie') or '')
            except Exception:
                pass
            if 'SESSDATA=' in t or 'bili_jct=' in t:
                return t
        return ''

    def _hdr(self):
        ck = getattr(self, 'cookie', '')
        if not ck:
            try:
                ck = self._cookie()
            except Exception:
                ck = ''
            try:
                self.cookie = ck
            except Exception:
                pass
        return {'User-Agent': UA, 'Referer': REF, 'Cookie': ck}

    def _buvid(self):
        try:
            d = json.loads(_get('https://api.bilibili.com/x/frontend/finger/spi',
                                headers={'User-Agent': UA}))
            b3 = d['data']['b_3']
            b4 = d['data']['b_4']
            return 'buvid3=%s; buvid4=%s; b_nut=%d' % (b3, b4, int(time.time()))
        except Exception:
            return ''

    def _json(self, url, params=None):
        last = None
        for i in range(3):
            try:
                return json.loads(_get(url, params=params, headers=self._hdr(), timeout=15))
            except Exception as e:
                last = e
                time.sleep(0.4)
        raise last

    def _key(self):
        if self.wbi_key and time.time() - self.wbi_ts < 3600:
            return self.wbi_key
        try:
            d = self._json('https://api.bilibili.com/x/web-interface/nav')
            img = d['data']['wbi_img']['img_url'].rsplit('/', 1)[1].split('.')[0]
            sub = d['data']['wbi_img']['sub_url'].rsplit('/', 1)[1].split('.')[0]
            raw = img + sub
            self.wbi_key = ''.join(raw[i] for i in TAB)[:32]
            self.wbi_ts = time.time()
        except Exception:
            self.wbi_key = ''
        return self.wbi_key

    def _sign(self, params):
        p = dict(params)
        p['wts'] = str(int(time.time()))
        q = '&'.join('%s=%s' % (k, urllib.parse.quote(str(v), safe='')) for k, v in sorted(p.items()))
        p['w_rid'] = hashlib.md5((q + self._key()).encode()).hexdigest()
        return urllib.parse.urlencode(p)

    def _search(self, key, pg=1):
        try:
            return self._search_inner(key, pg)
        except Exception:
            return []

    def _search_inner(self, key, pg=1):
        q = self._sign({
            'search_type': 'video', 'keyword': key, 'page': pg, 'page_size': 20,
            'order': 'totalrank', 'duration': 0, 'web_location': 1430654,
            'qv_id': ''.join(random.choice(string.ascii_letters + string.digits) for _ in range(32))
        })
        d = self._json('https://api.bilibili.com/x/web-interface/wbi/search/type?' + q)
        if d.get('code') != 0:
            return []
        res = (d.get('data') or {}).get('result') or []
        out = []
        for x in res:
            if x.get('type') != 'video':
                continue
            bv = x.get('bvid') or ''
            if not bv:
                continue
            pic = x.get('pic') or ''
            if pic.startswith('//'):
                pic = 'https:' + pic
            if pic.startswith('http://'):
                pic = 'https://' + pic[7:]
            out.append({
                'vod_id': bv,
                'vod_name': _clean(x.get('title')),
                'vod_pic': pic,
                'vod_remarks': _clean(x.get('duration')) + ' · ' + _clean(x.get('author')),
                'vod_content': _clean(x.get('description')),
                'vod_year': ''
            })
        return out

    def _ensure_init(self):
        if not hasattr(self, 'wbi_key'):
            try:
                self.init(getattr(self, 'extend', ''))
            except Exception:
                pass

    def _rec_kw(self):
        ext = getattr(self, 'extend', '')
        j = ''
        try:
            if isinstance(ext, dict):
                j = str(ext.get('json') or '')
            else:
                cfg = json.loads(ext) if str(ext).strip().startswith('{') else {}
                j = str(cfg.get('json') or '')
        except Exception:
            j = ''
        return _rec_kw_by_json(j)

    def homeContent(self, filter):
        self._ensure_init()
        ext = getattr(self, 'extend', '')
        cfg = {}
        if isinstance(ext, dict):
            cfg = ext
        else:
            try:
                cfg = json.loads(ext) if str(ext).strip().startswith('{') else {}
            except Exception:
                cfg = {}
        classes = []
        j = cfg.get('json')
        if j:
            try:
                d = json.loads(_get(j, headers={'User-Agent': UA}))
                classes = d.get('class') or []
            except Exception:
                classes = []
        # 歌曲首页的「推荐」由播放器自动取 homeVideoContent，这里不再额外插入分类
        # 保留「登陆配置」分类：首页照旧展示，进入后用更新推荐填充
        if not classes and cfg.get('n'):
            classes = [{'type_name': cfg['n'], 'type_id': cfg['n']}]
        return {'class': classes}

    def homeVideoContent(self):
        self._ensure_init()
        rk = self._rec_kw()
        if rk:
            return {'list': self._search(rk, 1)}
        try:
            d = self._json('https://api.bilibili.com/x/web-interface/popular', {'ps': 20, 'pn': 1})
            out = []
            for x in (d.get('data') or {}).get('list') or []:
                pic = x.get('pic') or ''
                if pic.startswith('//'):
                    pic = 'https:' + pic
                if pic.startswith('http://'):
                    pic = 'https://' + pic[7:]
                out.append({
                    'vod_id': x.get('bvid'),
                    'vod_name': _clean(x.get('title')),
                    'vod_pic': pic,
                    'vod_remarks': _clean((x.get('owner') or {}).get('name')),
                    'vod_content': _clean(x.get('desc'))
                })
            return {'list': out}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_init()
        pg = int(pg or 1)
        tid = str(tid or '')
        if tid == '推荐':
            rk = self._rec_kw()
            if rk:
                items = self._search(rk, pg)
                return {'list': items, 'page': pg, 'pagecount': 9999, 'limit': 20, 'total': 999999}
        if tid in ('peizhi', '配置') or '登陆配置' in tid or '登录配置' in tid:
            items = self.homeVideoContent().get('list') or []
            return {'list': items, 'page': pg, 'pagecount': 1, 'limit': 20, 'total': len(items)}
        items = self._search(tid, pg)
        return {'list': items, 'page': pg, 'pagecount': 9999, 'limit': 20, 'total': 999999}

    def searchContent(self, key, quick, pg='1'):
        self._ensure_init()
        pg = int(pg or 1)
        return {'list': self._search(key, pg), 'page': pg, 'pagecount': 9999, 'limit': 20, 'total': 999999}

    def detailContent(self, ids):
        self._ensure_init()
        try:
            return self._detail(ids)
        except Exception:
            return {'list': []}

    def _detail(self, ids):
        bvid = str(ids[0]).split('|')[0]
        self._ensure_cookie()
        d = self._json('https://api.bilibili.com/x/web-interface/view', {'bvid': bvid})
        if d.get('code') != 0 or not d.get('data'):
            return {'list': []}
        v = d['data']
        pages = v.get('pages') or [{'cid': v.get('cid'), 'part': v.get('title')}]
        eps = []
        for i, p in enumerate(pages):
            cid = p.get('cid')
            if not cid:
                continue
            nm = _clean(p.get('part') or ('P%d' % (i + 1))).replace('$', ' ').replace('#', ' ')
            eps.append('%s$%s|%s' % (nm, bvid, cid))
        pic = v.get('pic') or ''
        if pic.startswith('//'):
            pic = 'https:' + pic
        if pic.startswith('http://'):
            pic = 'https://' + pic[7:]
        year = ''
        try:
            year = time.strftime('%Y', time.localtime(v.get('pubdate') or 0))
        except Exception:
            pass
        # 按账号真实可用的画质生成面板：会员登录后会出现 8K/4K/1080P60 等
        has_login = 'SESSDATA=' in self.cookie
        pairs = []
        try:
            pd = self._json('https://api.bilibili.com/x/player/playurl', {
                'bvid': bvid, 'cid': pages[0].get('cid') if pages else v.get('cid'),
                'qn': 127, 'fnval': 4048, 'fourk': 1, 'platform': 'pc', 'high_quality': 1
            })
            pdata = pd.get('data') or {}
            qs = pdata.get('accept_quality') or []
            ds = pdata.get('accept_description') or []
            avc_qs = set()
            hevc_qs = set()
            try:
                for vv in ((pdata.get('dash') or {}).get('video') or []):
                    cc = int(vv.get('codecid') or 0)
                    if cc == 7:
                        avc_qs.add(int(vv.get('id') or 0))
                    elif cc == 12:
                        hevc_qs.add(int(vv.get('id') or 0))
            except Exception:
                avc_qs = set()
                hevc_qs = set()
            try:
                allow_hevc = bool(getattr(self, 'allow_hevc', False))
            except Exception:
                allow_hevc = False
            if avc_qs or hevc_qs:
                allowed_qs = set(avc_qs)
                if allow_hevc:
                    allowed_qs |= set(q for q in hevc_qs if q not in (125, 126))
                for i, q in enumerate(qs):
                    try:
                        q = int(q)
                    except Exception:
                        continue
                    if q not in allowed_qs:
                        continue
                    label = str(ds[i]) if i < len(ds) else ('%dP' % q)
                    pairs.append((q, label))
            else:
                for i, q in enumerate(qs):
                    try:
                        q = int(q)
                    except Exception:
                        continue
                    label = str(ds[i]) if i < len(ds) else ('%dP' % q)
                    pairs.append((q, label))
        except Exception:
            pass
        # 去重并按清晰度从高到低
        seen_q = set()
        pairs = [x for x in pairs if not (x[0] in seen_q or seen_q.add(x[0]))]
        if not pairs:
            if has_login:
                pairs = [(116, '高清 1080P60'), (80, '高清 1080P'), (64, '高清 720P'), (32, '清晰 480P'), (16, '流畅 360P')]
            else:
                pairs = [(80, '高清 1080P'), (64, '高清 720P'), (32, '清晰 480P'), (16, '流畅 360P')]
        self._quality_map = {label: q for q, label in pairs}
        quality_names = [label for q, label in pairs]
        quality_urls = []
        for qi, qn in enumerate(quality_names):
            # 用零宽字符让各画质线的 URL 字符串不同，防止播放器把画质线去重合并
            mark = '\u200b' * qi
            line = '#'.join((x.replace('$', mark + '$', 1) if mark else x) for x in eps)
            quality_urls.append(line)
        top = quality_names[0] if quality_names else '720P'
        login_note = top if has_login else '未登录·' + top + '·登录后1080P'
        vod = {
            'vod_id': bvid,
            'vod_name': _clean(v.get('title')),
            'vod_pic': pic,
            'vod_year': year,
            'vod_area': '哔哩哔哩',
            'vod_remarks': '%sP · %s' % (len(eps), login_note),
            'vod_actor': _clean((v.get('owner') or {}).get('name')),
            'vod_content': _clean(v.get('desc')),
            'vod_play_from': '$$$'.join(quality_names),
            'vod_play_url': '$$$'.join(quality_urls)
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        try:
            return self._player(id, flag)
        except Exception:
            return {'parse': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA, 'Referer': REF}}

    def _esc_xml(self, s):
        return str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

    def _build_mpd(self, data, qn):
        dash = data.get('dash') or {}
        vids = dash.get('video') or []
        if not vids:
            return ''
        allow_hevc = bool(getattr(self, 'allow_hevc', False))
        if allow_hevc and int(qn) >= 120:
            pref_codecs = [12, 7]
        elif allow_hevc:
            pref_codecs = [7, 12]
        else:
            pref_codecs = [7]
        pool = []
        for cc in pref_codecs:
            pool.extend([v for v in vids if int(v.get('codecid') or 0) == cc])
        if not pool:
            return ''
        def _rank(x):
            try:
                return pref_codecs.index(int(x.get('codecid') or 0))
            except Exception:
                return 99
        exact = [v for v in pool if int(v.get('id') or 0) == int(qn)]
        if exact:
            v = sorted(exact, key=lambda x: (_rank(x), -int(x.get('bandwidth') or 0)))[0]
        else:
            lower = [v for v in pool if int(v.get('id') or 0) <= int(qn)]
            if lower:
                v = sorted(lower, key=lambda x: (-int(x.get('id') or 0), _rank(x), -int(x.get('bandwidth') or 0)))[0]
            else:
                v = sorted(pool, key=lambda x: (int(x.get('id') or 0), _rank(x), -int(x.get('bandwidth') or 0)))[0]
        auds = sorted((dash.get('audio') or []), key=lambda x: int(x.get('bandwidth') or 0), reverse=True)
        a = auds[0] if auds else None
        if not v.get('baseUrl') and not v.get('base_url'):
            return ''
        esc = self._esc_xml
        sr_map = {'30280': '192000', '30232': '132000', '30216': '64000'}
        sb = v.get('SegmentBase') or {}
        init_r = sb.get('Initialization') or sb.get('initialization') or ''
        idx_r = sb.get('indexRange') or sb.get('index_range') or ''
        v_attrs = ''
        for k in ('height', 'width', 'frameRate', 'sar'):
            if v.get(k) is not None:
                v_attrs += ' %s="%s"' % (k, esc(v.get(k)))
        vb = v.get('baseUrl') or v.get('base_url')
        v_rep = ''.join([
            '<AdaptationSet>\n<ContentComponent contentType="video"/>\n',
            '<Representation id="%s_video" bandwidth="%s" codecs="%s" mimeType="%s"%s startWithSAP="1">\n' % (
                esc(v.get('id')), esc(v.get('bandwidth')), esc(v.get('codecs')), esc(v.get('mimeType') or 'video/mp4'), v_attrs),
            '<BaseURL>%s</BaseURL>\n' % esc(vb),
            '<SegmentBase indexRange="%s">\n<Initialization range="%s"/>\n</SegmentBase>\n' % (esc(idx_r), esc(init_r)),
            '</Representation>\n</AdaptationSet>'
        ])
        a_rep = ''
        if a and (a.get('baseUrl') or a.get('base_url')):
            ab = a.get('SegmentBase') or {}
            a_init = ab.get('Initialization') or ab.get('initialization') or ''
            a_idx = ab.get('indexRange') or ab.get('index_range') or ''
            sr = sr_map.get(str(a.get('id') or ''), '192000')
            abase = a.get('baseUrl') or a.get('base_url')
            a_rep = ''.join([
                '<AdaptationSet>\n<ContentComponent contentType="audio"/>\n',
                '<Representation id="%s_audio" bandwidth="%s" codecs="%s" mimeType="%s" numChannels="2" sampleRate="%s" startWithSAP="1">\n' % (
                    esc(a.get('id')), esc(a.get('bandwidth')), esc(a.get('codecs')), esc(a.get('mimeType') or 'audio/mp4'), sr),
                '<BaseURL>%s</BaseURL>\n' % esc(abase),
                '<SegmentBase indexRange="%s">\n<Initialization range="%s"/>\n</SegmentBase>\n' % (esc(a_idx), esc(a_init)),
                '</Representation>\n</AdaptationSet>'
            ])
        dur = dash.get('duration')
        if dur is None:
            dur = (data.get('timelength') or 0) / 1000.0
        try:
            dur = float(dur or 0)
        except Exception:
            dur = 0.0
        mb = dash.get('minBufferTime')
        try:
            mb = float(mb if mb is not None else 1.5)
        except Exception:
            mb = 1.5
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<MPD xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns="urn:mpeg:dash:schema:mpd:2011" '
                'xsi:schemaLocation="urn:mpeg:dash:schema:mpd:2011 DASH-MPD.xsd" type="static" '
                'mediaPresentationDuration="PT%sS" minBufferTime="PT%sS" '
                'profiles="urn:mpeg:dash:profile:isoff-on-demand:2011">\n'
                '<Period duration="PT%sS" start="PT0S">\n%s\n%s\n</Period>\n</MPD>') % (dur, mb, dur, v_rep, a_rep)

    def _upload_mpd(self, mpd):
        if not getattr(self, 'tk', ''):
            return ''
        uid = hashlib.md5((mpd[:120] + str(time.time()) + str(random.random())).encode('utf-8')).hexdigest()[:16]
        tkq = urllib.parse.quote(self.tk)
        post_url = BILI_MPD_BASE + '?id=' + uid + '&t=' + tkq
        headers = {'User-Agent': UA, 'Referer': 'https://cfg.m2027.icu/', 'Content-Type': 'application/dash+xml'}
        try:
            out = _post_text(post_url, mpd, headers=headers, timeout=15).strip()
        except Exception:
            return ''
        if out.startswith('http'):
            return out + ('&' if '?' in out else '?') + 'type=mpd'
        return BILI_MPD_BASE + '?id=' + uid + '&t=' + tkq + '&type=mpd'

    def _dash_attempt(self, qlist):
        try:
            d = self._json('https://api.bilibili.com/x/player/playurl', {
                'bvid': self._cur_bvid, 'cid': self._cur_cid, 'qn': 127, 'fnval': 4048,
                'fourk': 1, 'platform': 'pc', 'high_quality': 1
            })
            data = d.get('data') or {}
        except Exception:
            return 0, ''
        for qn in qlist:
            try:
                mpd = self._build_mpd(data, qn)
                if mpd:
                    url = self._upload_mpd(mpd)
                    if url:
                        return qn, url
            except Exception:
                continue
        return 0, ''

    def _player(self, id, flag=''):
        payload = str(id or '')
        if '$' in payload:
            payload = payload.rsplit('$', 1)[-1]
        parts = payload.split('|')
        bvid, cid = parts[0], parts[1] if len(parts) > 1 else ''
        if not cid:
            d = self._json('https://api.bilibili.com/x/web-interface/view', {'bvid': bvid})
            cid = str(((d.get('data') or {}).get('cid')) or '')
        self._cur_bvid, self._cur_cid = bvid, cid
        self._ensure_cookie()

        def attempt_mp4(qlist):
            best_q = 0
            best_url = ''
            for qn in qlist:
                d = self._json('https://api.bilibili.com/x/player/playurl', {
                    'bvid': bvid, 'cid': cid, 'qn': qn, 'fnval': 1, 'fourk': 1,
                    'platform': 'html5', 'high_quality': 1
                })
                try:
                    data = d.get('data') or {}
                    q = int(data.get('quality') or 0)
                    durl = data.get('durl') or []
                    u = durl[0].get('url') if durl else ''
                except Exception:
                    q, u = 0, ''
                if u and q >= best_q:
                    best_q, best_url = q, u
                if q >= qn:
                    break
            return best_q, best_url

        flag_name = str(flag or '').strip()
        qns = None
        try:
            qn0 = self._quality_map.get(flag_name)
            if qn0:
                qns = [int(qn0)]
        except Exception:
            qns = None
        if not qns:
            fu = flag_name.upper()
            if '8K' in fu:
                qns = [127, 120, 116]
            elif '4K' in fu:
                qns = [120, 116]
            elif '1080P60' in fu or '1080P 60' in fu:
                qns = [116, 80]
            elif '1080P+' in fu:
                qns = [112, 80]
            elif '1080' in fu:
                qns = [80]
            elif '720P60' in fu or '720P 60' in fu:
                qns = [74, 64]
            elif '720' in fu:
                qns = [64]
            elif '480' in fu:
                qns = [32]
            elif '360' in fu:
                qns = [16]
        if not qns:
            qns = [116, 80, 64, 32] if 'SESSDATA=' in self.cookie else [80, 64, 32, 16]
        q_dash, dash_url = self._dash_attempt(qns)
        if dash_url:
            return {'parse': 0, 'playUrl': '', 'url': dash_url,
                    'header': {'User-Agent': UA, 'Referer': REF, 'Cookie': self.cookie}}
        best_q, best_url = attempt_mp4(qns)
        if not best_url and qns != [32]:
            best_q, best_url = attempt_mp4([32])
        if not best_url and 'SESSDATA=' in self.cookie:
            old = self.cookie
            self.cookie = '; '.join(
                p.strip() for p in old.split(';')
                if p.strip() and not p.strip().startswith('SESSDATA=')
            )
            try:
                best_q, best_url = attempt_mp4([32])
            finally:
                self.cookie = old
        return {'parse': 0, 'playUrl': '', 'url': best_url,
                'header': {'User-Agent': UA, 'Referer': REF, 'Cookie': self.cookie}}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass