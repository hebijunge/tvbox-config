import zlib
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64
import sys
import time
from urllib.parse import quote, unquote

import requests

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        def init(self, extend=""):
            pass

_TX_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/tencent.py?v=1425&k=tqJ')
_NS = {}


def _tx():
    if _NS.get('_ok'):
        return _NS
    for _ in range(2):
        try:
            src = requests.get(_TX_URL, timeout=30).text
        except Exception:
            src = ''
        if not src:
            continue
        try:
            ns = {'__name__': 'tx_mod'}
            exec(compile(src, 'tx_mod.py', 'exec'), ns)
            _NS.update(ns)
            _NS['_ok'] = True
        except Exception:
            pass
        break
    return _NS

NAME = '双星·夸克'


class Spider(Spider):
    def __init__(self):
        pass

    def getName(self):
        return NAME

    def init(self, extend=""):
        pass

    def homeContent(self, filter):
        return {'class': [{'type_id': 'sx', 'type_name': NAME}]}

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        return {'list': [], 'page': int(pg or 1), 'pagecount': 1, 'limit': 90, 'total': 0}

    def searchContent(self, key, quick, pg='1'):
        ns = _tx()
        out = []
        try:
            o = ns.get('_xpg_obj')()
            r = o.searchContent(key, False, '1') if o else None
            for it in ((r or {}).get('list') or [])[:30]:
                nm = it.get('vod_name') or ''
                enc = base64.urlsafe_b64encode(str(nm).encode('utf-8')).decode('ascii')
                out.append({'vod_id': enc, 'vod_name': nm, 'vod_pic': it.get('vod_pic') or '',
                            'vod_remarks': NAME})
        except Exception:
            out = []
        return {'list': out}

    def detailContent(self, array):
        ns = _tx()
        out = []
        for vid in array:
            try:
                name = base64.urlsafe_b64decode(str(vid).encode('ascii')).decode('utf-8')
            except Exception:
                continue
            frs, urs = [], []
            try:
                _o, frs, urs = ns.get('_xpg_detail')(name)
            except Exception:
                frs, urs = [], []

            def _segs(i):
                try:
                    return [x for x in str(urs[i]).split('#') if x] if i < len(urs) else []
                except Exception:
                    return []

            # 上游给每部片挂 4K 线和普通高清线两种，按真实线名分开，各出第一条，名不冒充
            k4 = [i for i, f in enumerate(frs or []) if ('4K' in str(f).upper() or '2160' in str(f).upper())]
            k4.sort(key=lambda i: (0 if '真蓝光' in str(frs[i]) else 1, i))
            hd = [i for i in range(len(frs or [])) if i not in k4]
            picks = []
            if k4:
                picks.append(('双星·夸克4K', k4[0]))
            if hd:
                picks.append(('双星·夸克高清', hd[0]))
            if not picks and frs:
                picks.append(('双星·夸克', 0))

            fr_l, ur_l, first_n = [], [], 0
            for label, i in picks:
                segs = _segs(i)
                if not segs:
                    continue
                eps = ['第%d集$S|%s|%d|%d' % (k, quote(name, safe=''), k, i)
                       for k in range(1, len(segs) + 1)]
                fr_l.append('%s %d集' % (label, len(segs)))
                ur_l.append('#'.join(eps))
                first_n = max(first_n, len(segs))
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': '',
                        'vod_remarks': '共%d集' % first_n if first_n else '',
                        'vod_play_from': '$$$'.join(fr_l) if fr_l else '提示',
                        'vod_play_url': '$$$'.join(ur_l) if ur_l else '暂无$none'})
        return {'list': out}

    def playerContent(self, flag, pid, vipFlags=None):
        ns = _tx()
        s = str(pid or '')
        if not s.startswith('S|'):
            return {'parse': 0, 'url': '', 'header': {}}
        try:
            _p, name, ep, idx = s.split('|', 3)
            name, ep, idx = unquote(name), int(ep), int(idx)
        except Exception:
            return {'parse': 0, 'url': '', 'header': {}}
        # ① 按详情页选中的线路直取（小苹果内部会自己再挑 4K 线并验证可达）
        try:
            r = ns.get('_xpg_play')(name, ep, idx)
            if r and str(r.get('url') or '').startswith('http'):
                r.setdefault('parse', 0)
                r.setdefault('jx', 0)
                return r
        except Exception:
            pass
        # ② 不走壳的解析兜底：逐条线路直接取直链，谁先给出 http 地址就用谁
        try:
            o, frs, urs = ns.get('_xpg_detail')(name)
        except Exception:
            o, frs, urs = None, [], []
        if o and frs:
            order = ([idx] if 0 <= idx < len(frs) else []) + \
                    [i for i in range(len(frs)) if i != idx]
            best = None
            for i in order:
                if not (0 <= i < len(frs)) or i >= len(urs):
                    continue
                segs = [x for x in str(urs[i]).split('#') if x]
                if not (1 <= ep <= len(segs)):
                    continue
                seg = segs[ep - 1].split('$', 1)[-1]
                try:
                    res = o.playerContent(frs[i], seg, None) or {}
                except Exception:
                    continue
                url = str(res.get('url') or '')
                if not url.startswith('http'):
                    continue
                res['parse'] = 0
                res.setdefault('jx', 0)
                if best is None:
                    best = res
                # 有 m3u8/mp4 直链就直接用，不再往下试
                if '.m3u8' in url or '.mp4' in url:
                    return res
            if best is not None:
                return best
        return {'parse': 0, 'url': '', 'header': {}}

# ---- 优酷官方弹幕（国内直连，无需代理） BEGIN ----
import os, tempfile, threading, time, json, re, hashlib
import urllib.request, urllib.parse, http.cookiejar, concurrent.futures

_YKDU = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
         ' (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_YKDM = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15'
         ' (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1')
_YKAPP = '24679788'
_YKDIR = os.path.join(tempfile.gettempdir(), 'xmb_ykd')
_YKOP = None
_YKSRV = None
_YKPORT = 0
_YK_INF = {}
_YK_LK = threading.Lock()
_YK_EPS = {}
_YK_SHOW = {}


def _ykd_mkdir():
    try:
        if not os.path.isdir(_YKDIR):
            os.makedirs(_YKDIR, exist_ok=True)
    except Exception:
        pass


def _ykd_jload(fn, ttl=86400):
    try:
        p = os.path.join(_YKDIR, fn)
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < ttl:
            return json.loads(open(p, encoding='utf-8').read())
    except Exception:
        pass
    return None


def _ykd_jsave(fn, obj):
    try:
        _ykd_mkdir()
        open(os.path.join(_YKDIR, fn), 'w', encoding='utf-8').write(
            json.dumps(obj, ensure_ascii=False))
    except Exception:
        pass


def _ykd_opener():
    global _YKOP
    if _YKOP is None:
        jr = http.cookiejar.CookieJar()
        _YKOP = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jr))
        _YKOP._yk_jar = jr
    return _YKOP


def _ykd_token():
    try:
        for c in _ykd_opener()._yk_jar:
            if c.name == '_m_h5_tk':
                return str(c.value).split('_')[0]
    except Exception:
        pass
    return ''


def _ykd_get(url, ua=None, ref='https://www.youku.com/', timeout=8):
    req = urllib.request.Request(url, headers={
        'User-Agent': ua or _YKDU, 'Referer': ref,
        'Accept': 'text/html,application/json,*/*'})
    return _ykd_opener().open(req, timeout=timeout).read().decode('utf-8', 'replace')


def _ykd_call(obj, timeout=8):
    data = json.dumps(obj, separators=(',', ':'))
    t = str(int(time.time() * 1000))
    tk = _ykd_token()
    body = 'data=' + urllib.parse.quote(data)
    sign = hashlib.md5(('%s&%s&%s&%s' % (tk, t, _YKAPP, data)).encode()).hexdigest()
    q = ('jsv=2.5.1&appKey=%s&t=%s&sign=%s&api=mopen.youku.danmu.list&v=1.0'
         '&type=originaljson&dataType=json' % (_YKAPP, t, sign))
    req = urllib.request.Request(
        'https://acs.youku.com/h5/mopen.youku.danmu.list/1.0/?' + q,
        data=body.encode(), method='POST', headers={
            'User-Agent': _YKDM, 'Referer': 'https://v.youku.com/',
            'Content-Type': 'application/x-www-form-urlencoded'})
    return json.loads(_ykd_opener().open(req, timeout=timeout).read()
                      .decode('utf-8', 'replace'))


def _ykd_para(vid, mat):
    obj = {'vid': vid, 'type': 1, 'guid': 'xmb%05d' % (int(time.time()) % 99999),
           'pid': 0, 'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': mat}
    for _ in (0, 1):
        try:
            r = _ykd_call(obj)
        except Exception:
            return []
        ret = ' '.join([str(x) for x in (r.get('ret') or [])])
        if 'TOKEN_EMPTY' in ret or 'TOKEN_EXOIST' in ret:
            continue
        inner = (r.get('data') or {}).get('result')
        if not inner:
            return []
        try:
            arr = ((json.loads(inner).get('data') or {}).get('result')) or []
        except Exception:
            return []
        out = []
        for x in arr:
            try:
                c = str(x.get('content') or '').strip()
                if c:
                    out.append((int(x.get('playat') or 0) / 1000.0, c))
            except Exception:
                pass
        return out
    return []


def _ykd_norm(s):
    t = str(s or '')
    t = t.replace('（', '(').replace('）', ')').replace('：', ':')
    t = re.sub(r'[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]', '', t)
    t = re.sub(r'第[一二三四五六七八九十\d]+[季部]', '', t)
    for w in ('4k', '4K', '蓝光', '高清', '超清', 'hd', 'HD', '合集', '全集',
              '聚合', '普通话', '国语', '粤语', 'tv版', '完整版', '未删减',
              '夸克', '网盘', '动漫', '剧集'):
        t = t.replace(w, '')
    return t.lower()


def _ykd_search(name):
    """剧名 -> showId（search.youku.com 公开接口，国内直连）"""
    key = _ykd_norm(name)
    if not key:
        return ''
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    if not _YK_SHOW:
        d = _ykd_jload('shows.json', 7 * 86400)
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, list) and len(v) == 2:
                    _YK_SHOW[k] = (str(v[0]), float(v[1]) or time.time())
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    for kw in [str(name or '').strip(), re.sub(r'\s+', '', str(name or ''))]:
        if not kw:
            continue
        try:
            raw = _ykd_get('https://search.youku.com/api/search?keyword=%s&page=1'
                           % urllib.parse.quote(kw), _YKDU, 'https://so.youku.com/')
            j = json.loads(raw)
        except Exception:
            continue
        cands = []
        for c in (j.get('pageComponentList') or []):
            cd = c.get('commonData') or {}
            if cd.get('isYouku') != 1 or not cd.get('showId'):
                continue
            nm = ((cd.get('titleDTO') or {}).get('displayName')) or ''
            cands.append((str(cd.get('showId')), nm, int(cd.get('episodeTotal') or 0)))
        if not cands:
            continue
        # 优先：名称归一化后与关键词完全一致的
        best = ''
        for sid, nm, tot in cands:
            if _ykd_norm(nm) == key and tot > 0:
                best = sid
                break
        if not best:
            for sid, nm, tot in cands:
                if tot > 0 and (key in _ykd_norm(nm) or _ykd_norm(nm) in key):
                    best = sid
                    break
        if not best:
            best = cands[0][0]
        _YK_SHOW[key] = (best, time.time())
        _ykd_jsave('shows.json', {k: [v[0], v[1]] for k, v in _YK_SHOW.items()})
        return best
    return ''


def _ykd_eps(sid):
    """showId -> {集号: vid}（m.youku.com 详情页，国内直连不风控）"""
    if not sid:
        return {}
    if sid in _YK_EPS:
        return _YK_EPS[sid]
    fn = 'eps_%s.json' % re.sub(r'[^a-z0-9]', '', sid.lower())[:24]
    d = _ykd_jload(fn, 86400)
    if isinstance(d, dict) and d:
        out = {}
        for k, v in d.items():
            try:
                out[int(k)] = str(v)
            except Exception:
                pass
        if out:
            _YK_EPS[sid] = out
            return out
    html = ''
    for tpl in ('https://m.youku.com/video/id_%s.html',
                'https://m.youku.com/alipay_video/id_%s.html'):
        try:
            html = _ykd_get(tpl % sid, _YKDM, 'https://m.youku.com/')
            if 'window.__INITIAL_DATA__' in html:
                break
        except Exception:
            html = ''
    if not html:
        return {}
    i = html.find('window.__INITIAL_DATA__')
    p = html.find('{', i)
    if p < 0:
        return {}
    try:
        d, _ = json.JSONDecoder().raw_decode(html[p:])
    except Exception:
        return {}
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get('componentId') == 'h5-detail-anthology' or \
                    o.get('componentName') == '播放页选集':
                for nd in (o.get('dataNode') or []):
                    dd = nd.get('data') or {}
                    st = dd.get('stage')
                    act = dd.get('action') or {}
                    v = act.get('value')
                    if isinstance(st, int) and isinstance(v, str) and \
                            re.fullmatch(r'X[A-Za-z0-9+/=]{6,}', v):
                        if (dd.get('videoType') or '正片') == '正片':
                            out[st] = v
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    try:
        walk(d)
    except Exception:
        pass
    if out:
        _YK_EPS[sid] = out
        _ykd_jsave(fn, {str(k): v for k, v in out.items()})
    return out


def _ykd_vid(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    sid = _ykd_search(name)
    if not sid:
        return ''
    eps = _ykd_eps(sid)
    return eps.get(ep) or ''


def _ykd_xml(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    vid = _ykd_vid(name, ep)
    if not vid:
        return b''
    fp = os.path.join(_YKDIR, 'dm_%s.xml' % re.sub(r'[^A-Za-z0-9]', '', vid))
    try:
        if os.path.exists(fp) and time.time() - os.path.getmtime(fp) < 6 * 3600:
            d = open(fp, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    # 首调取 token
    try:
        _ykd_call({'vid': vid, 'type': 1, 'guid': 'xmb0', 'pid': 0,
                   'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': 0})
    except Exception:
        pass
    items = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for part in ex.map(lambda m: _ykd_para(vid, m), range(0, 61)):
                if part:
                    items.extend(part)
    except Exception:
        pass
    items = [x for x in items if x[1]]
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i>'
            '<chatserver>chat.bilibili.com</chatserver><chatid>yk%s</chatid>'
            '<mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join(
        '<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
        % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        for t, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            _ykd_mkdir()
            open(fp, 'wb').write(data)
        except Exception:
            pass
    return data


def _ykd_prefetch(name, ep):
    try:
        key = (_ykd_norm(name), max(1, int(ep or 1)))
    except Exception:
        return
    if not key[0]:
        return
    with _YK_LK:
        if key in _YK_INF:
            return
        ev = threading.Event()
        _YK_INF[key] = [ev, None]

    def run():
        try:
            d = _ykd_xml(name, ep)
        except Exception:
            d = b''
        _YK_INF[key] = [ev, d]
        ev.set()

    try:
        threading.Thread(target=run, daemon=True).start()
    except Exception:
        pass


def _ykd_wait(name, ep, timeout=16):
    key = (_ykd_norm(name), max(1, int(ep or 1)))
    _ykd_prefetch(name, ep)
    ent = _YK_INF.get(key)
    if ent:
        ent[0].wait(timeout)
        if ent[1]:
            return ent[1]
    try:
        return _ykd_xml(name, ep)
    except Exception:
        return b''


def _ykd_serve():
    global _YKSRV, _YKPORT
    if _YKSRV is not None:
        return _YKPORT
    try:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import urllib.parse as _up

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):
                try:
                    q = _up.parse_qs(_up.urlparse(self.path).query)
                    nm = _up.unquote((q.get('n') or q.get('name') or
                                      q.get('title') or [''])[0])
                    epr = (q.get('ep') or q.get('episode') or ['1'])[0]
                    mm = re.search(r'(\d+)', str(epr))
                    ep = int(mm.group(1)) if mm else 1
                    try:
                        data = _ykd_wait(nm, ep, 16) or b''
                    except Exception:
                        data = b''
                    if len(data) < 60:
                        data = (b'<?xml version="1.0" encoding="UTF-8"?>'
                                b'<i></i>')
                    g = False
                    try:
                        import gzip as _gz
                        if 'gzip' in (self.headers.get('Accept-Encoding') or '').lower():
                            data = _gz.compress(data, 6)
                            g = True
                    except Exception:
                        g = False
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/xml; charset=utf-8')
                    if g:
                        self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Content-Length', str(len(data)))
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(data)
                except Exception:
                    pass

            def do_HEAD(self):
                self.send_response(200)
                self.send_header('Content-Type', 'application/xml; charset=utf-8')
                self.send_header('Content-Length', '0')
                self.end_headers()

        srv = None
        for _p in (9800, 0):
            try:
                srv = ThreadingHTTPServer(('127.0.0.1', _p), _H)
                break
            except Exception:
                srv = None
        if srv is None:
            return 0
        srv.daemon_threads = True
        _YKPORT = int(srv.server_address[1])
        _YKSRV = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return _YKPORT
    except Exception:
        return 0


def _ykd_url(name, ep):
    try:
        _ykd_prefetch(name, ep)
        port = _ykd_serve()
        if not port:
            return ''
        return 'http://127.0.0.1:%d/dm?n=%s&ep=%d' % (
            port, urllib.parse.quote(re.sub(r'\s+', '', str(name))),
            max(1, int(ep or 1)))
    except Exception:
        return ''


# ---- 网络加固：优酷域名强制 IPv4（家里 WiFi 常因 IPv6 黑洞导致弹幕为空） ----
try:
    import socket as _yksk
    if not getattr(_yksk, '_ykd_v4', False):
        _ykd_ogai = _yksk.getaddrinfo

        def _ykd_gai(host, port, family=0, type=0, proto=0, flags=0):
            try:
                if isinstance(host, str) and host.lower().endswith('youku.com'):
                    return _ykd_ogai(host, port, _yksk.AF_INET, type, proto, flags)
            except Exception:
                pass
            return _ykd_ogai(host, port, family, type, proto, flags)

        _yksk.getaddrinfo = _ykd_gai
        _yksk._ykd_v4 = True
except Exception:
    pass

# ---- 优酷官方弹幕 END ----


_YK_MAP = {}
_YK_MAPF = None


def _ykd_note(r):
    """详情阶段：把 播放id -> (剧名, 集号) 记下来"""
    global _YK_MAPF
    try:
        if _YK_MAPF is None:
            _YK_MAPF = os.path.join(_YKDIR, 'map.json')
            d = _ykd_jload('map.json', 30 * 86400) or {}
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, list) and len(v) == 2:
                        _YK_MAP[k] = (str(v[0]), int(v[1]))
        for it in ((r or {}).get('list') or []):
            nm = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
            pu = str(it.get('vod_play_url') or '')
            if not nm or not pu:
                continue
            for grp in pu.split('$$$'):
                i = 0
                for seg in [x for x in grp.split('#') if x]:
                    i += 1
                    sid = str(seg.split('$', 1)[-1])
                    if sid and len(sid) < 4000:
                        _YK_MAP[sid] = (nm, i)
        _ykd_jsave('map.json', dict(list(_YK_MAP.items())[-20000:]))
    except Exception:
        pass


def _ykd_attach(res, pid):
    try:
        if not isinstance(res, dict):
            return res
        p = str(pid or '')
        v = _YK_MAP.get(p) or _YK_MAP.get(p.split('$', 1)[-1])
        if not v:
            return res
        nm, ep = v
        u = _ykd_url(nm, ep)
        if u:
            res['danmaku'] = [{'name': '优酷', 'url': u}]
            res['danmu'] = u
            res['danmaku_url'] = u
    except Exception:
        pass
    return res


# ==== 优酷官方弹幕挂载（只追加字段，不改原播放逻辑） ====
try:
    _YKSP = globals().get('Spider')
    if _YKSP is not None and not getattr(_YKSP, '_ykd_on', False):
        _ykd_odc = _YKSP.detailContent
        _ykd_opc = _YKSP.playerContent

        def _ykd_dc(self, *a, **k):
            r = _ykd_odc(self, *a, **k)
            try:
                _ykd_note(r)
            except Exception:
                pass
            return r

        def _ykd_pc(self, *a, **k):
            r = _ykd_opc(self, *a, **k)
            try:
                pid = a[1] if len(a) > 1 else k.get('id', '')
                _ykd_attach(r, pid)
            except Exception:
                pass
            return r

        _YKSP.detailContent = _ykd_dc
        _YKSP.playerContent = _ykd_pc
        _YKSP._ykd_on = True
except Exception:
    pass

# ---------------- 哔哩哔哩 官方弹幕（免登录，仅需 buvid3，国内直连） ----------------
import ssl as _bl_ssl
import urllib.parse as _bl_up
import urllib.request as _bl_ur
import json as _bl_json
import os as _bl_os
import re as _bl_re
import time as _bl_time
import tempfile as _bl_temp
import threading as _bl_th
import concurrent.futures as _bl_cf

_BL_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_BL_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld')
_BL_EPMAP = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld_eps.json')
_BL_CK = {'v': '', 't': 0}
_BL_CK_LOCK = _bl_th.Lock()

try:
    _bl_ctx = _bl_ssl.create_default_context()
    _bl_ctx.check_hostname = False
    _bl_ctx.verify_mode = _bl_ssl.CERT_NONE
    _bl_op = _bl_ur.build_opener(_bl_ur.HTTPSHandler(context=_bl_ctx))
except Exception:
    _bl_op = _bl_ur.build_opener()


def _bl_buvid():
    """免登录只需要 buvid3，10 小时一换。"""
    with _BL_CK_LOCK:
        if _BL_CK['v'] and _bl_time.time() - _BL_CK['t'] < 10 * 3600:
            return _BL_CK['v']
    v = ''
    try:
        j = _bl_json.loads(_bl_get('https://api.bilibili.com/x/frontend/finger/spi', 8)
                           .decode('utf-8', 'replace'))
        v = str((j.get('data') or {}).get('b_3') or '')
    except Exception:
        v = ''
    with _BL_CK_LOCK:
        _BL_CK['v'] = v
        _BL_CK['t'] = _bl_time.time()
    return v


def _bl_get(u, t=10, ref='https://www.bilibili.com/'):
    h = {'User-Agent': _BL_UA, 'Referer': ref}
    b3 = _BL_CK['v']
    if b3:
        h['Cookie'] = 'buvid3=%s' % b3
    return _bl_op.open(_bl_ur.Request(u, headers=h), timeout=t).read()


def _bl_j(u, t=10, ref='https://www.bilibili.com/'):
    return _bl_json.loads(_bl_get(u, t, ref).decode('utf-8', 'replace'))


def _bl_norm(s):
    s = str(s or '')
    s = _bl_re.sub(r'[\s\u3000]+', '', s)
    s = _bl_re.sub(r'[（(【\[].*?[）)】\]]', '', s)
    for x in ('全集', '全剧', '电视剧', '国语', '高清', '4K', '更新至', '第季', '番剧'):
        s = s.replace(x, '')
    return s.strip().lower()


def _bl_search(name):
    """剧名 → (kind, id)。先按原名/去后缀名分别搜番剧，命中 season 就用；全落空才退回 UGC。"""
    _bl_buvid()
    raw = str(name or '').strip()
    if not raw:
        return ('', '')
    vars_ = []

    def _add(x):
        x = _bl_re.sub(r'\s+', '', str(x or ''))
        if x and x not in vars_:
            vars_.append(x)

    _add(raw)
    _add(_bl_re.sub(r'(年番|新番|周更|全集|全剧|完整版|国语版|国语|高清|4K|更新至.*)$', '', raw))
    _add(_bl_re.sub(r'(第[一二三四五六七八九十\d]+[季部篇]|Season\s*\d+)$', '', vars_[-1] if len(vars_) > 1 else raw))
    _add(_bl_re.sub(r'[（(【\[].*?[）)】\]]', '', vars_[-1]))
    for v in vars_:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=media_bangumi&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        res = ((j.get('data') or {}).get('result') or [])
        if not res:
            continue
        nv = _bl_norm(v)
        best = ''
        for it in res:
            sid = str(it.get('season_id') or '')
            if not sid.isdigit():
                continue
            t = _bl_re.sub(r'<[^>]+>', '', str(it.get('title') or ''))
            if _bl_norm(t) == nv:
                return ('season', sid)
            if not best:
                best = sid
        if best:
            return ('season', best)
    for v in vars_[:3]:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=video&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        for it in ((j.get('data') or {}).get('result') or []):
            bv = str(it.get('bvid') or '')
            if bv.startswith('BV'):
                return ('ugc', bv)
    return ('', '')


def _bl_eps(kind, ident):
    """→ [(集号, cid)]。按 title 里的数字对齐集号，预告/PV 一律排除。"""
    out = []
    if kind == 'season':
        try:
            j = _bl_j('https://api.bilibili.com/pgc/view/web/season?season_id=%s' % ident, 12)
            eps = ((j.get('result') or {}).get('episodes') or [])
            for e in eps:
                badge = str(e.get('badge') or '')
                if '预告' in badge or 'PV' in badge.upper() or '花絮' in badge:
                    continue
                cid = e.get('cid')
                if not cid:
                    continue
                m = _bl_re.search(r'(\d+)', str(e.get('title') or ''))
                idx = int(m.group(1)) if m else 0
                out.append((idx or (len(out) + 1), str(cid)))
            if not out:
                for i, e in enumerate(eps, 1):
                    if e.get('cid'):
                        out.append((i, str(e.get('cid'))))
        except Exception:
            pass
    else:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/view?bvid=%s' % ident, 10)
            pages = ((j.get('data') or {}).get('pages') or [])
            for i, pg in enumerate(pages, 1):
                if pg.get('cid'):
                    out.append((i, str(pg.get('cid'))))
        except Exception:
            pass
    return out


def _bl_varint(b, i):
    r = 0
    s = 0
    while i < len(b):
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            break
    return r, i


def _bl_pb(b):
    out = []
    i = 0
    while i < len(b):
        try:
            k, i = _bl_varint(b, i)
            f = k >> 3
            w = k & 7
            if w == 0:
                v, i = _bl_varint(b, i)
                out.append((f, 0, v))
            elif w == 2:
                n, i = _bl_varint(b, i)
                out.append((f, 2, b[i:i + n]))
                i += n
            elif w == 5:
                out.append((f, 5, b[i:i + 4]))
                i += 4
            elif w == 1:
                out.append((f, 1, b[i:i + 8]))
                i += 8
            else:
                break
        except Exception:
            break
    return out


def _bl_seg(cid, n):
    try:
        d = _bl_get('https://api.bilibili.com/x/v2/dm/web/seg.so?type=1&oid=%s&segment_index=%d'
                    % (cid, n), 10, 'https://www.bilibili.com/video/BV1xx411c7mD')
        if not d or len(d) < 20:
            return []
        rows = []
        for f, w, v in _bl_pb(d):
            if f != 1:
                continue
            t = {'p': 0, 'c': ''}
            for f2, w2, v2 in _bl_pb(v):
                if f2 == 2 and w2 == 0:
                    t['p'] = v2
                elif f2 == 7 and w2 == 2:
                    t['c'] = v2.decode('utf-8', 'replace')
            if t['c']:
                rows.append((t['p'] / 1000.0, t['c']))
        return rows
    except Exception:
        return []


def _bl_xml(name, ep, budget=14.0):
    """B站官方弹幕 → bilibili 兼容 XML。免登录、国内直连。"""
    name = str(name or '').strip()
    ep = max(1, int(ep or 1))
    if not name:
        return b''
    safe = _bl_re.sub(r'[^\w\u4e00-\u9fa5\-]+', '_', name)[:40]
    p = _bl_os.path.join(_BL_DIR, 'bl_%s_%d.xml' % (safe, ep))
    try:
        if _bl_os.path.isfile(p) and _bl_time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 400:
                return d
    except Exception:
        pass
    kind, ident = _bl_search(name)
    if not ident:
        return b''
    eps = _bl_eps(kind, ident)
    if not eps:
        return b''
    cid = ''
    for i, c in eps:
        if int(i) == ep:
            cid = c
            break
    if not cid:
        cid = eps[ep - 1][1] if len(eps) >= ep else ''
    if not cid:
        return b
    segs = list(range(1, 7))
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        for part in ex.map(lambda n: _bl_seg(cid, n), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>bl%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % cid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_BL_DIR):
            _bl_os.makedirs(_BL_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    return data
# ---------------- 哔哩哔哩 官方弹幕 结束 ----------------


# ==== 腾讯官方弹幕（B站、优酷都没有时兜底，国内直连） ====
_TXD_API = 'https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vplatform=2'
_TXD_UA = _BL_UA
_TXD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_txd')
_TXD_MEM = {}
_TXD_SG = {}


def _txd_req(url, body=None, to=12):
    hd = {'User-Agent': _TXD_UA, 'Referer': 'https://v.qq.com/', 'Origin': 'https://v.qq.com'}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        hd['Content-Type'] = 'application/json'
    rq = urllib.request.Request(url, data=data, headers=hd)
    return urllib.request.urlopen(rq, timeout=to).read()


def _txd_key(s):
    return re.sub(r'[\s\u200b-\u200f\ufeff·:：\-_]+', '', str(s or '')).lower()


def _txd_cid(name):
    nk = _txd_key(name)
    if not nk:
        return ''
    body = {
        'version': '25042201', 'clientType': 1, 'filterValue': '', 'uuid': 'tx-dm-%d' % int(time.time()),
        'retry': 0, 'query': str(name), 'pagenum': 0, 'isPrefetch': True, 'pagesize': 20,
        'queryFrom': 0, 'searchDatakey': '', 'transInfo': '', 'isneedQc': True, 'preQid': '',
        'adClientInfo': '', 'extraInfo': {'isNewMarkLabel': '1', 'multi_terminal_pc': '1',
                                          'themeType': '1', 'sugRelatedIds': '{}', 'appVersion': ''},
    }
    best = ''
    for attempt in range(2):
        body['uuid'] = 'tx-dm-%d-%d' % (int(time.time()), attempt)
        try:
            d = json.loads(_txd_req(_TXD_API, body, 15).decode('utf-8', 'replace'))
        except Exception:
            d = {}
        for row in (((d.get('data') or {}).get('normalList') or {}).get('itemList') or []):
            info = (row or {}).get('videoInfo') or {}
            doc = (row or {}).get('doc') or {}
            cid = str(doc.get('id') or '')
            if not re.fullmatch(r'[a-z0-9]{8,20}', cid):
                continue
            sites = [x for x in (info.get('playSites') or []) if isinstance(x, dict)]
            if sites and not [x for x in sites if x.get('enName') == 'qq']:
                continue
            nm = _txd_key(info.get('title'))
            if nm == nk:
                return cid
            if not best and nk and (nk in nm or nm in nk):
                best = cid
        if best:
            break
        time.sleep(0.3)
    return best


def _txd_vids(cid):
    try:
        b = _txd_req('https://node.video.qq.com/x/api/float_vinfo2?cid=%s' % cid, None, 15)
        s = b.decode('utf-8', 'replace')
    except Exception:
        return []
    m = re.search(r'video_ids"?\s*:\s*\[([^\]]*)\]', s)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def _txd_segs(vid):
    if vid in _TXD_SG:
        return _TXD_SG[vid]
    out = []
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/base/%s' % vid, None, 12).decode('utf-8', 'replace'))
        idx = d.get('segment_index') or {}
        rows = []
        for k, v in idx.items():
            try:
                rows.append((int(k), str((v or {}).get('segment_name') or '')))
            except Exception:
                pass
        rows.sort()
        out = [n for _, n in rows if n][:80]
    except Exception:
        out = []
    _TXD_SG[vid] = out
    return out


def _txd_part(vid, seg):
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/segment/%s/%s' % (vid, seg),
                                None, 12).decode('utf-8', 'replace'))
    except Exception:
        return []
    out = []
    for it in (d.get('barrage_list') or []):
        try:
            t = int(it.get('time_offset') or 0) / 1000.0
            c = str(it.get('content') or '')
        except Exception:
            continue
        if c:
            out.append((t, c))
    return out


def _txd_xml(name, ep):
    ep = max(1, int(ep or 1))
    nm0 = re.sub(r'\s+', '', str(name or ''))
    key = (nm0, ep)
    if key in _TXD_MEM:
        return _TXD_MEM[key]
    p = _bl_os.path.join(_TXD_DIR, 'tx_%s_%d.xml' % (re.sub(r'[^\w\u4e00-\u9fa5]', '', nm0)[:40], ep))
    try:
        if _bl_os.path.isfile(p) and time.time() - _bl_os.path.getmtime(p) < 12 * 3600:
            b = open(p, 'rb').read()
            if b:
                _TXD_MEM[key] = b
                return b
    except Exception:
        pass
    cid = _txd_cid(name)
    if not cid:
        return b''
    vids = [v for v in _txd_vids(cid) if len(_txd_segs(v)) >= 20]
    if len(vids) < ep:
        return b''
    vid = vids[ep - 1]
    segs = _txd_segs(vid)
    if not segs:
        return b''
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=16) as ex:
        for part in ex.map(lambda s: _txd_part(vid, s), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    # 腾讯一集能有两万多条，盒子渲染不动；均匀抽样到 12000 条，观感不变
    if len(rows) > 12000:
        _st = len(rows) / 12000.0
        rows = [rows[int(i * _st)] for i in range(12000)]
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>barrage.video.qq.com</chatserver>'
            '<chatid>tx%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_TXD_DIR):
            _bl_os.makedirs(_TXD_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    _TXD_MEM[key] = data
    return data
# ---------------- 腾讯官方弹幕 结束 ----------------

# ==== 爱奇艺官方弹幕（B站、优酷、腾讯都没有时兜底） ====
_IQD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_iqd')
_IQD_C = {}


def _iqd_get(url, to=12):
    rq = urllib.request.Request(url, headers={'User-Agent': _BL_UA, 'Referer': 'https://www.iqiyi.com/'})
    return urllib.request.urlopen(rq, timeout=to).read()


def _iqd_album(name):
    key = _txd_key(name)
    hit = _IQD_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1], hit[2]
    aid, title, best = '', '', None
    try:
        u = ('https://search.video.iqiyi.com/o?if=html5&key=%s&pageNum=1&pageSize=12'
             % urllib.parse.quote(re.sub(r'\s+', '', str(name))))
        d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        for x in ((d.get('data') or {}).get('docinfos') or []):
            a = x.get('albumDocInfo') or {}
            t = str(a.get('albumTitle') or '')
            if _txd_key(t) == key:
                aid, title = a.get('albumId'), t
                break
            if best is None and key and key in _txd_key(t):
                best = (a.get('albumId'), t)
        if not aid and best:
            aid, title = best
    except Exception:
        pass
    _IQD_C[key] = (time.time(), aid, title)
    return aid, title


def _iqd_eps(aid):
    out = {}
    for pg in range(1, 4):
        try:
            u = 'https://pcw-api.iqiyi.com/albums/album/avlistinfo?aid=%s&page=%d&size=50' % (aid, pg)
            d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        except Exception:
            break
        lst = (d.get('data') or {}).get('epsodelist') or []
        if not lst:
            break
        for e in lst:
            n = e.get('itemNumber') or e.get('order')
            m = re.search(r'第\s*(\d+)\s*集', str(e.get('name') or ''))
            if m:
                n = int(m.group(1))
            try:
                n = int(n or 0)
            except Exception:
                n = 0
            if n and e.get('tvId') and n not in out:
                out[n] = str(e.get('tvId'))
    return out


def _iqd_seg(tvid, n):
    s_ = str(tvid)
    u = 'https://cmts.iqiyi.com/bullet/%s/%s/%s_300_%d.z' % (s_[-4:-2], s_[-2:], s_, n)
    try:
        raw = _iqd_get(u, 12)
        try:
            return zlib.decompress(raw).decode('utf-8', 'replace')
        except Exception:
            import gzip as _gz
            return _gz.decompress(raw).decode('utf-8', 'replace')
    except Exception:
        return ''


def _iqd_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    aid, _t = _iqd_album(name)
    if not aid:
        return b''
    tv = _iqd_eps(aid).get(ep)
    if not tv:
        return b''
    p = _bl_os.path.join(_IQD_DIR, 'iq_%s.xml' % tv)
    try:
        if _bl_os.path.exists(p) and time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        txts = list(ex.map(lambda n: _iqd_seg(tv, n), range(1, 17)))
    items = []
    for txt in txts:
        if not txt:
            continue
        for blk in re.findall(r'<bulletInfo>(.*?)</bulletInfo>', txt, re.S):
            c = re.search(r'<content>(.*?)</content>', blk, re.S)
            t = re.search(r'<showTime>(\d+)</showTime>', blk)
            col = re.search(r'<color>([0-9a-fA-F]{6})</color>', blk)
            if not (c and t):
                continue
            body = c.group(1).replace('<![CDATA[', '').replace(']]>', '').strip()
            if not body:
                continue
            try:
                ms = int(t.group(1))
            except Exception:
                ms = 0
            items.append((ms / 1000.0 if ms > 10000 else float(ms), body,
                          int(col.group(1), 16) if col else 16777215))
    if not items:
        return b''
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>iq%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % tv)
    body = ''.join('<d p="%.2f,1,25,%d,0,0,0,0">%s</d>'
                   % (t, c, x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, x, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            if not _bl_os.path.isdir(_IQD_DIR):
                _bl_os.makedirs(_IQD_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data
# ---------------- 爱奇艺官方弹幕 结束 ----------------


# ==== 哔哩哔哩官方弹幕（B站优先；B站没有才回退优酷） ====
try:
    _BLD_WAIT0 = _ykd_wait

    def _ykd_wait(name, ep, timeout=16):
        try:
            b = _bl_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        b = _BLD_WAIT0(name, ep, timeout)
        if b and len(b) > 400:
            return b
        try:
            b = _txd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        try:
            b = _iqd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        return b or b''
except Exception:
    pass
