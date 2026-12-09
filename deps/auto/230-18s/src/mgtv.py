# -*- coding: utf-8 -*-
"""芒果TV 片单源：列表走官方 pianku 接口，线路/播放全部走小蜜蜂。"""

import re
import json
import urllib.request
import urllib.parse
import time

UA = ('Mozilla/5.0 (Linux; Android 12; Pixel 5) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
CH = [('2', '电视剧'), ('3', '电影'), ('1', '综艺'),
      ('50', '动漫'), ('51', '纪录片'), ('10', '少儿')]


# ==================== 小蜜蜂线路桥 ====================
_XMF_HOST = 'https://www.xmfyy.com'
_XMFUA = ('Mozilla/5.0 (Linux; Android 12; Pixel 5) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
_XMF_LINES = ['全网·蓝光4K【推荐】', '小酷·4K', '河豚·蓝光4K', '橘汁·自建4K', '花卷·夸克无限4K']
_XV = {}


def _xmf_get(u, ref=None):
    r = urllib.request.Request(u, headers={
        'User-Agent': _XMFUA,
        'Referer': ref or (_XMF_HOST + '/'),
        'Accept-Encoding': 'identity'})
    return urllib.request.urlopen(r, timeout=10).read().decode('utf-8', 'ignore')


def _xmf_vid(nm):
    if not nm:
        return ''
    if nm in _XV:
        return _XV[nm]
    vid = ''
    try:
        h = _xmf_get('%s/search?keyword=%s&sort=hits&page=1'
                     % (_XMF_HOST, urllib.parse.quote(nm)))
        m = re.search(r'href="/detail/(\d+)\.html"', h)
        if m:
            vid = m.group(1)
    except Exception:
        vid = ''
    _XV[nm] = vid
    return vid


_YT_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/ytpro.py')
_YT_OBJ = {'o': None}
_YT_D = {}


def _yt_obj():
    if _YT_OBJ['o'] is not None:
        return _YT_OBJ['o'] or None
    _YT_OBJ['o'] = False
    try:
        src = _xmf_get(_YT_URL)
        ns = {'__name__': 'yt_emb'}
        exec(compile(src, 'yt_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _YT_OBJ['o'] = o
        return o
    except Exception:
        return None


def _yt_lines(name):
    if name in _YT_D:
        return _YT_D[name]
    yt = _yt_obj()
    if not yt or not name:
        return None
    try:
        r = yt.searchContent(name, False, '1') or {}
        cands = r.get('list') or []

        def _k(t):
            t = re.sub(r'[（(].*?[）)]', '', str(t or ''))
            t = re.sub(r'第[一二三四五六七八九十\d]+[季部篇]', '', t)
            return re.sub(r'[\s·\-—:：]', '', t).lower()

        key = _k(name)
        best = None
        for it in cands[:10]:
            if _k(it.get('vod_name')) == key:
                best = it
                break
        if best is None and key:
            for it in cands[:10]:
                a = _k(it.get('vod_name'))
                if a and (key in a or a in key):
                    best = it
                    break
        if best is None and cands:
            best = cands[0]
        if not best:
            return None
        d = (yt.detailContent([best.get('vod_id')]) or {}).get('list') or [{}]
        v = d[0]
        froms = (v.get('vod_play_from') or '').split('$$$')
        urls = (v.get('vod_play_url') or '').split('$$$')
        out = [(f, u) for f, u in zip(froms, urls)
               if f and u and '1080' not in str(f)]
        if out:
            _YT_D[name] = out
        return out or None
    except Exception:
        return None


def _yt_play(name, ep, li, want=''):
    lines = _yt_lines(name)
    if not lines:
        return None
    pick = None
    if want:
        for f, u in lines:
            if want in str(f):
                pick = (f, u)
                break
    if pick is None:
        try:
            pick = lines[(int(li) - 1) % len(lines)]
        except Exception:
            pick = lines[0]
    f, u = pick
    segs = [s for s in str(u).split('#') if s]
    if not segs:
        return None
    _epi = int(ep)
    if _epi < 1 or _epi > len(segs):
        return None
    k = _epi - 1
    seg = segs[k].split('$', 1)[-1]
    yt = _yt_obj()
    if not yt:
        return None
    try:
        r = yt.playerContent(f, seg, None) or {}
        if str(r.get('url') or '').startswith('http'):
            r.setdefault('parse', 0)
            r.setdefault('jx', 0)
            return r
    except Exception:
        pass
    return None


_MINO_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
             'gaijinxiang/wmz-five-src/main/src/mino_lib.py')
_MINO_OBJ = {'o': None}
_MINO_D = {}


def _mino_obj():
    if _MINO_OBJ['o'] is not None:
        return _MINO_OBJ['o'] or None
    _MINO_OBJ['o'] = False
    try:
        src = _xmf_get(_MINO_URL)
        ns = {'__name__': 'mino_emb'}
        exec(compile(src, 'mino_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _MINO_OBJ['o'] = o
        return o
    except Exception:
        return None


def _mino_lines(name):
    if name in _MINO_D:
        return _MINO_D[name]
    o = _mino_obj()
    if not o or not name:
        return None
    try:
        r = o.searchContent(name, False, '1') or {}
        best = None
        for it in (r.get('list') or [])[:6]:
            if str(it.get('vod_name') or '').strip() == name:
                best = it
                break
        if best is None and (r.get('list') or []):
            best = r['list'][0]
        if not best:
            return None
        d = (o.detailContent([best.get('vod_id')]) or {}).get('list') or [{}]
        v = d[0]
        froms = (v.get('vod_play_from') or '').split('$$$')
        urls = (v.get('vod_play_url') or '').split('$$$')
        out = [(f, u) for f, u in zip(froms, urls) if f and u]
        if out:
            _MINO_D[name] = out
        return out or None
    except Exception:
        return None


def _mino_play(name, ep, li, lname='', idx=None):
    lines = _mino_lines(name)
    if not lines:
        return None
    idx = (int(idx) if idx is not None else (int(li) - 3)) % len(lines)
    f, u = lines[idx]
    segs = [s for s in str(u).split('#') if s]
    if not segs:
        return None
    _epi = int(ep)
    if _epi < 1 or _epi > len(segs):
        return None
    k = _epi - 1
    seg = segs[k].split('$', 1)[-1]
    o = _mino_obj()
    try:
        r = o.playerContent(f, seg, None) or {}
        if str(r.get('url') or '').startswith('http'):
            r.setdefault('parse', 0)
            r.setdefault('jx', 0)
            return r
    except Exception:
        pass
    return None


_JZ_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/jz4k.py')
_JZ_OBJ = {'o': None}
_JZ_D = {}


def _jz_obj():
    if _JZ_OBJ['o'] is not None:
        return _JZ_OBJ['o'] or None
    _JZ_OBJ['o'] = False
    try:
        src = _xmf_get(_JZ_URL)
        ns = {'__name__': 'jz_emb'}
        exec(compile(src, 'jz_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _JZ_OBJ['o'] = o
        return o
    except Exception:
        return None


def _jz_lines(name):
    if name in _JZ_D:
        return _JZ_D[name]
    o = _jz_obj()
    if not o or not name:
        return None
    try:
        r = o.searchContent(name, False, '1') or {}
        cands, soft = [], []
        for it in (r.get('list') or [])[:10]:
            nm = str(it.get('vod_name') or '').strip()
            if nm == name:
                cands.append(it)
            elif nm.startswith(name) and len(nm) - len(name) <= 4:
                soft.append(it)
        for it in (cands + soft)[:6]:
            try:
                d = (o.detailContent([it.get('vod_id')]) or {}).get('list') or [{}]
                v = d[0]
            except Exception:
                continue
            froms = (v.get('vod_play_from') or '').split('$$$')
            urls = (v.get('vod_play_url') or '').split('$$$')
            out = [(f, u) for f, u in zip(froms, urls) if f and u]
            if not out:
                continue
            if any('4K' in f.upper() for f, _u in out):
                _JZ_D[name] = out
                return out
            if not soft and it in cands:
                continue
        # 一条 4K 都没有：退而取同名第一条，链上还有片帝兜底
        for it in (cands + soft)[:3]:
            try:
                d = (o.detailContent([it.get('vod_id')]) or {}).get('list') or [{}]
                v = d[0]
            except Exception:
                continue
            froms = (v.get('vod_play_from') or '').split('$$$')
            urls = (v.get('vod_play_url') or '').split('$$$')
            out = [(f, u) for f, u in zip(froms, urls) if f and u]
            if out:
                _JZ_D[name] = out
                return out
        return None
    except Exception:
        return None


_JZ_LIVE = {}


def _jz_ok(url):
    """橘子4K 播链探活：m3u8 要能读到 3840/2160p，mp4 要拉到 ftyp；否则换下一条，不转圈"""
    u = str(url or '')
    if not u.startswith('http'):
        return False
    if u in _JZ_LIVE:
        return _JZ_LIVE[u]
    ok = False
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'okhttp/3.12.0', 'Range': 'bytes=0-4095'})
        with urllib.request.urlopen(req, timeout=14) as r:
            head = r.read(4096) or b''
        if head.startswith(b'#EXTM3U'):
            txt = head.decode('utf-8', 'ignore')
            ok = bool(re.search(r'RESOLUTION=\d+x(2[1-9]\d\d|[3-9]\d\d\d)|3840x2160|2160p', txt, re.I))
        else:
            ok = head[4:8] == b'ftyp'
    except Exception:
        ok = False
    if len(_JZ_LIVE) > 200:
        _JZ_LIVE.clear()
    _JZ_LIVE[u] = ok
    return ok


def _jz_play(name, ep, pref='自建4K-4'):
    lines = _jz_lines(name)
    if not lines:
        return None
    order = []
    for want in (pref, '自建4K-4', '自建4K-3', '自建4K-2', '自建4K'):
        for f, u in lines:
            if f == want and (f, u) not in order:
                order.append((f, u))
    for f, u in lines:
        if '4K' in f.upper() and (f, u) not in order:
            order.append((f, u))
    o = _jz_obj()
    for f, u in order:
        segs = [s for s in str(u).split('#') if s]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            r = o.playerContent(f, seg, None) or {}
            url = str(r.get('url') or '')
            if url.startswith('http') and len(url) > 25 and 'iqiyi.com' not in url \
                    and (f == '自建4K-4' or _jz_ok(url)):
                r.setdefault('parse', 0)
                r.setdefault('jx', 0)
                return r
        except Exception:
            continue
    return None



_PD_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/pd4k.py')
_PD_OBJ = {'o': None}
_PD_D = {}


def _pd_obj():
    if _PD_OBJ['o'] is not None:
        return _PD_OBJ['o'] or None
    _PD_OBJ['o'] = False
    try:
        src = _xmf_get(_PD_URL)
        ns = {'__name__': 'pd_emb'}
        exec(compile(src, 'pd_emb.py', 'exec'), ns)
        o = ns['Pd']()
        _PD_OBJ['o'] = o
        return o
    except Exception:
        return None


def _pd_lines(name):
    if name in _PD_D:
        return _PD_D[name]
    o = _pd_obj()
    if not o or not name:
        return None
    try:
        vid = o.search(name)
        if not vid:
            return None
        froms, urls = o.lines(vid)
        out = [(f, u) for f, u in zip(froms, urls) if f and u]
        if out:
            _PD_D[name] = out
        return out or None
    except Exception:
        return None


def _pd_play(name, ep):
    lines = _pd_lines(name)
    if not lines:
        return None
    order = []
    for want in ('4K官方', '官方'):
        for f, u in lines:
            if want in f and '专享' not in f and (f, u) not in order:
                order.append((f, u))
    for f, u in lines:
        if '4K' in f.upper() and '专享' not in f and (f, u) not in order:
            order.append((f, u))
    o = _pd_obj()
    for f, u in order:
        segs = [s for s in str(u).split('#') if s]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        eid = segs[k].split('$', 1)[-1]
        if '@@' not in eid:
            continue
        tok, lid = eid.split('@@', 1)
        try:
            url = o.play(tok, lid)
            if url.startswith('http') and len(url) > 25:
                return {'parse': 0, 'url': url, 'jx': 0,
                        'header': {'User-Agent': o.ua}}
        except Exception:
            continue
    return None


_HJ_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/quark_huajuan.py')
_HJ_OBJ = {'o': None}


def _hj_obj():
    if _HJ_OBJ['o'] is not None:
        return _HJ_OBJ['o'] or None
    _HJ_OBJ['o'] = False
    try:
        src = _xmf_get(_HJ_URL)
        ns = {'__name__': 'hj_emb'}
        exec(compile(src, 'hj_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _HJ_OBJ['o'] = o
        return o
    except Exception:
        return None


_HJ_D = {}
_HJ_TTL = 180


def _hj_detail(nm):
    """花卷详情按片名缓存：返回 (对象, 线路名列表, 各线路选集串)"""
    now = time.time()
    c = _HJ_D.get(nm)
    if c and now - c[0] < _HJ_TTL:
        return c[1], c[2], c[3]
    o = _hj_obj()
    if not o:
        return None, [], []
    cands = [nm]
    m = re.search(r'《([^》]{1,30})》', nm)
    if m:
        cands.append(m.group(1).strip())
    t = re.split(r'[，,。：:！!？?\s]+', nm)[0].strip()
    if t and t not in cands:
        cands.append(t)
    lst = []
    for cn in cands:
        try:
            r = o.searchContent(cn, False, '1')
        except Exception:
            r = None
        if isinstance(r, dict) and (r.get('list') or []):
            lst = r.get('list') or []
            break
    if not lst:
        _HJ_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    pick = None
    for it in lst[:6]:
        if re.sub(r'\s+', '', str(it.get('vod_name') or '')) == key:
            pick = it
            break
    if pick is None:
        pick = lst[0]
    try:
        d = o.detailContent([pick['vod_id']]) or {}
        v = (d.get('list') or [None])[0]
    except Exception:
        v = None
    if not v:
        _HJ_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_HJ_D) > 40:
        _HJ_D.clear()
    _HJ_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _hj_line_list(nm):
    """花卷：[(显示名, 线路下标, 集数)] 名称统一为 花卷·夸克无限4K"""
    o, frs, urs = _hj_detail(nm)
    out = []
    if not frs:
        return out
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if not n:
            continue
        tail = ('#%d' % (i + 1)) if multi else ''
        out.append(('花卷·夸克无限4K%s' % tail, i, n))
    return out
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if not n:
            continue
        base = re.sub(r'\s+', '', str(f)) or '夸克无限'
        tail = ''
        if multi and ('#' not in base and '第' not in base):
            tail = '#%d' % (i + 1)
        label = '花卷·%s%s' % (base, tail)
        out.append((label, i, n))
    return out


def _hj_play_idx(nm, ep, idx=None):
    o, frs, urs = _hj_detail(nm)
    if not frs:
        return None
    cand = []
    if idx is not None and 0 <= idx < len(frs):
        cand = [(frs[idx], urs[idx] if idx < len(urs) else '')]
    if not cand or not str(cand[0][1]):
        best = None
        for f, u in zip(frs, urs):
            n = len([x for x in str(u).split('#') if x])
            if n and (best is None or n > best[0]):
                best = (n, f, u)
        if not best:
            return None
        cand = [(best[1], best[2])]
    for f, u in cand:
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None


def _hj_play(nm, ep):
    """花卷·夸克无限（只走花卷自家源）"""
    return _hj_play_idx(nm, ep, None)



_SX_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/webshare_sx.py')
_SX_OBJ = {'o': None}
_SX_D = {}
_SX_DOWN = [0.0]


def _sx_obj():
    if _SX_OBJ['o'] is not None:
        return _SX_OBJ['o'] or None
    _SX_OBJ['o'] = False
    try:
        src = _xmf_get(_SX_URL)
        ns = {'__name__': 'sx_emb'}
        exec(compile(src, 'sx_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _SX_OBJ['o'] = o
        return o
    except Exception:
        return None


def _sx_det(nm):
    """双星详情（按片名缓存 180s）：(对象, 线路名, 选集串)"""
    now = time.time()
    c = _SX_D.get(nm)
    if c and now - c[0] < 180:
        return c[1], c[2], c[3]
    # 双星整站 503 时，10 分钟内直接跳过，避免每次详情页都干等十几秒
    if now - _SX_DOWN[0] < 600:
        return None, [], []
    o = _sx_obj()
    if not o:
        return None, [], []
    _t0 = now
    try:
        r = o.searchContent(nm, False, '1') or {}
    except Exception:
        return None, [], []
    lst = r.get('list') or []
    if not lst:
        if time.time() - _t0 > 6:
            _SX_DOWN[0] = time.time()
        _SX_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    it = None
    for x in lst[:6]:
        if re.sub(r'\s+', '', str(x.get('vod_name') or '')) == key:
            it = x
            break
    if it is None:
        it = lst[0]
    try:
        d = o.detailContent([it['vod_id']]) or {}
        v = (d.get('list') or [None])[0]
    except Exception:
        v = None
    if not v:
        _SX_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_SX_D) > 40:
        _SX_D.clear()
    _SX_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _sx_line_list(nm):
    """双星：[(显示名, 线路下标, 集数)] 名称统一为 双星·夸克4K"""
    o, frs, urs = _sx_det(nm)
    out = []
    multi = len(frs) > 1
    for i, (f, u) in enumerate(zip(frs, urs)):
        n = len([x for x in str(u).split('#') if x])
        if n:
            tail = ('#%d' % (i + 1)) if multi else ''
            out.append(('双星·夸克4K%s' % tail, i, n))
    return out


def _sx_play_idx(nm, ep, idx=None):
    o, frs, urs = _sx_det(nm)
    if not frs:
        return None
    cand = []
    if idx is not None and 0 <= idx < len(frs):
        cand = [(frs[idx], urs[idx] if idx < len(urs) else '')]
    if not cand:
        best = None
        for f, u in zip(frs, urs):
            n = len([x for x in str(u).split('#') if x])
            if n and (best is None or n > best[0]):
                best = (n, f, u)
        if not best:
            return None
        cand = [(best[1], best[2])]
    for f, u in cand:
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None


def _sx_play(nm, ep):
    return _sx_play_idx(nm, ep, None)


_MO_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/muou_pan.py')
_MO_OBJ = {'o': None}


def _mo_obj():
    if _MO_OBJ['o'] is not None:
        return _MO_OBJ['o'] or None
    _MO_OBJ['o'] = False
    try:
        src = _xmf_get(_MO_URL)
        ns = {'__name__': 'mo_emb'}
        exec(compile(src, 'mo_emb.py', 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _MO_OBJ['o'] = o
        return o
    except Exception:
        return None


_MO_D = {}
_MO_TTL = 180


def _mo_detail(nm):
    """木偶详情按片名缓存：返回 (对象, 线路名, 各线路选集串)"""
    now = time.time()
    c = _MO_D.get(nm)
    if c and now - c[0] < _MO_TTL:
        return c[1], c[2], c[3]
    o = _mo_obj()
    if not o:
        return None, [], []
    cands = [nm]
    m = re.search(r'《([^》]{1,30})》', nm)
    if m:
        cands.append(m.group(1).strip())
    t = re.split(r'[，,。：:！!？?\s]+', nm)[0].strip()
    if t and t not in cands:
        cands.append(t)
    lst = []
    for cn in cands:
        try:
            r = o.searchContent(cn, False, '1')
        except Exception:
            r = None
        if isinstance(r, dict) and (r.get('list') or []):
            lst = r.get('list') or []
            break
    if not lst:
        _MO_D[nm] = (now, None, [], [])
        return None, [], []
    key = re.sub(r'\s+', '', nm)
    # 同名优先，其余按搜索序依次试；只要哪条真出了夸克/UC 链接就用它
    order = [it for it in lst[:6]
             if re.sub(r'\s+', '', str(it.get('vod_name') or '')) == key]
    order += [it for it in lst[:6] if it not in order]
    v = None
    for it in order:
        try:
            d = o.detailContent([it['vod_id']]) or {}
            cand = (d.get('list') or [None])[0]
        except Exception:
            cand = None
        if cand and '木偶·' in str(cand.get('vod_play_from') or ''):
            v = cand
            break
    if not v:
        _MO_D[nm] = (now, None, [], [])
        return None, [], []
    frs = [x for x in (v.get('vod_play_from') or '').split('$$$') if x]
    urs = (v.get('vod_play_url') or '').split('$$$')
    if len(_MO_D) > 40:
        _MO_D.clear()
    _MO_D[nm] = (now, o, frs, urs)
    return o, frs, urs


def _mo_line_list(nm):
    """木偶两条线：[(显示名, 线路代码, 集数)]"""
    def _pick(frs, urs):
        out = []
        for f, u in zip(frs, urs):
            if '夸克' in str(f):
                code = 'm0'
            elif 'UC' in str(f):
                code = 'm1'
            else:
                continue
            n = len([x for x in str(u).split('#') if x])
            if n:
                out.append((str(f), code, n))
        return out
    o, frs, urs = _mo_detail(nm)
    out = _pick(frs, urs)
    if not out:
        # 详情页偶尔被站点限流拿到「提示」页，清缓存再抓一次
        try:
            _MO_D.pop(nm, None)
            o, frs, urs = _mo_detail(nm)
            out = _pick(frs, urs)
        except Exception:
            out = []
    return out


def _mo_play(nm, ep, code):
    o, frs, urs = _mo_detail(nm)
    if not frs:
        return None
    want = '夸克' if code == 'm0' else 'UC'
    for f, u in zip(frs, urs):
        if want not in str(f):
            continue
        segs = [x for x in str(u).split('#') if x]
        if not segs:
            continue
        _epi = int(ep)
        if _epi < 1 or _epi > len(segs):
            return None
        k = _epi - 1
        seg = segs[k].split('$', 1)[-1]
        try:
            res = o.playerContent(f, seg, None) or {}
        except Exception:
            continue
        if str(res.get('url') or '').startswith('http'):
            res.setdefault('parse', 0)
            res.setdefault('jx', 0)
            return res
    return None



# ---------------- 华谊影视（HyProto）：详情页第 3 条「华谊·蓝光4K」 ----------------
# 华谊是 app 专用 protobuf 接口（RSA 握手 + AES 签名），逻辑全在 src/hy4k.py，
# 这里按需拉下来挂进详情页；取不到就自动退回片帝，不空线。
_HY_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/hy4k.py?v=4')
_HY_OBJ = {'o': None}
_HY_D = {}
_HY_DOWN = [0.0]
_HY_NOISE = re.compile(r"[\u300a\u300b\u3008\u3009()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\u201c\u201d\u2018\u2019\s]")


def _hy_obj():
    if _HY_OBJ['o'] is not None:
        return _HY_OBJ['o'] or None
    _HY_OBJ['o'] = False
    try:
        src = _xmf_get(_HY_URL)
        ns = {'__name__': 'hy_emb'}
        exec(compile(src, 'hy_emb.py', 'exec'), ns)
        _HY_OBJ['o'] = ns['Hy']()
        return _HY_OBJ['o']
    except Exception:
        return None


def _hy_norm(text):
    return _HY_NOISE.sub('', str(text or '')).lower()


def _hy_vid(name):
    if not name:
        return ''
    if time.time() < _HY_DOWN[0]:
        return ''
    o = _hy_obj()
    if not o:
        return ''
    try:
        hits = o.search(name) or []
    except Exception:
        _HY_DOWN[0] = time.time() + 600   # 整站挂了就 10 分钟内别再试，详情页别卡住
        return ''
    target = _hy_norm(name)
    best, score0 = '', 0.0
    for vid, title in hits:
        other = _hy_norm(title)
        if not other:
            continue
        if other == target:
            return str(vid)
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.82 and hit > score0:
                best, score0 = str(vid), hit
    return best


def _hy_lines(name):
    """华谊搜索结果 -> (线路名, [(集名, path, src)])，优先 4K/蓝光那条。"""
    if name in _HY_D:
        return _HY_D[name] or None
    vid = _hy_vid(name)
    if not vid:
        return None
    o = _hy_obj()
    try:
        lines = o.lines(vid) or []
    except Exception:
        return None
    if not lines:
        return None
    try:
        seg = o.pick(lines)          # 华谊部分「蓝光4K」是自建 m3u8，先试流再定线
    except Exception:
        seg = None
    if not seg:
        _HY_D[name] = False
        return None
    eps = [e for e in seg[1] if e[1]]
    if not eps:
        return None
    _HY_D[name] = (seg[0], eps)
    while len(_HY_D) > 40:
        _HY_D.pop(next(iter(_HY_D)), None)
    return _HY_D[name]


def _hy_play(name, ep):
    got = _hy_lines(name)
    if not got:
        return None
    _, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    _, path, src = eps[k]
    o = _hy_obj()
    if not o or not path:
        return None
    try:
        url = o.play_ok(src, path)   # 直链 + 试流，拉不动就当这条线空
    except Exception:
        return None
    url = str(url or '')
    if not url.startswith('http') or '***' in url:
        return None
    return {'parse': 0, 'url': url, 'jx': 0,
            'header': {'User-Agent': 'okhttp/3.12.1'}}


# ---------------- 河豚4K（河豚4K2 protobuf 协议）：详情页第 3 条「河豚·蓝光4K」 ----------------
# 逻辑在 src/hetun4k.py，按需拉下来用；取不到片/取不到流就退片帝，不空线。
_HT_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/hetun4k.py')
_HT_OBJ = {'o': None}
_HT_D = {}
_HT_DOWN = [0.0]
_HT_NOISE = re.compile(r"[\u300a\u300b()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\s]")


def _ht_obj():
    if _HT_OBJ['o'] is not None:
        return _HT_OBJ['o'] or None
    _HT_OBJ['o'] = False
    try:
        src = _xmf_get(_HT_URL)
        ns = {'__name__': 'ht_emb'}
        exec(compile(src, 'ht_emb.py', 'exec'), ns)
        _HT_OBJ['o'] = ns['Hetun']()
        return _HT_OBJ['o']
    except Exception:
        return None


def _ht_norm(text):
    return _HT_NOISE.sub('', str(text or '')).lower()


def _ht_lines(name):
    """河豚搜索 -> 取「蓝光4K」这条线路的剧集 [(集名, token)]。"""
    if name in _HT_D:
        return _HT_D[name] or None
    if not name or time.time() < _HT_DOWN[0]:
        return None
    o = _ht_obj()
    if not o:
        return None
    try:
        hits = o.search(name) or []
    except Exception:
        _HT_DOWN[0] = time.time() + 600
        _HT_D[name] = False
        return None
    target = _ht_norm(name)
    vid, score0 = '', 0.0
    for v, title in hits:
        other = _ht_norm(title)
        if not other:
            continue
        if other == target:
            vid = str(v)
            break
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.82 and hit > score0:
                vid, score0 = str(v), hit
    if not vid:
        _HT_D[name] = False
        return None
    try:
        lines = o.lines(vid) or []
    except Exception:
        _HT_D[name] = False
        return None
    pick = [kv for kv in lines if '4K' in str(kv[0]).upper()]
    seq = ([kv for kv in pick if '蓝光4K' in str(kv[0])] + pick) if pick else []
    if not seq:
        _HT_D[name] = False
        return None
    flag, eps = seq[0]
    eps = [e for e in eps if e and e[1]]
    if not eps:
        _HT_D[name] = False
        return None
    _HT_D[name] = (flag, eps)
    while len(_HT_D) > 40:
        _HT_D.pop(next(iter(_HT_D)), None)
    return _HT_D[name]


def _ht_play(name, ep):
    got = _ht_lines(name)
    if not got:
        return None
    flag, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    o = _ht_obj()
    if not o:
        return None
    try:
        r = o.play(flag, eps[k][1])
    except Exception:
        return None
    if not r or not str(r.get('url') or '').startswith('http'):
        return None
    return r


# ---------------- 咖啡4K（咖啡/咕噜 4K 同源 GuluSpiderV2）：详情页第 4 条「咖啡·4K」 ----------------
_KF_URL = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
           'gaijinxiang/wmz-five-src/main/src/co4k.py')
_KF_OBJ = {'o': None}
_KF_D = {}
_KF_NOISE = re.compile(r"[\u300a\u300b()\uff08\uff09\\[\\]\u3010\u3011:\uff1a\u00b7,\uff0c\u3001!\uff01?\uff1f'\"\s]")
_KF_LAB = ('咖啡4K超清', '咖啡4K', '玫瑰4K', '新咕噜4K', '咕噜4K-2', '咕噜4K', '鲸宝4K')


def _kf_obj():
    if _KF_OBJ['o'] is not None:
        return _KF_OBJ['o'] or None
    _KF_OBJ['o'] = False
    try:
        src = _xmf_get(_KF_URL)
        ns = {'__name__': 'kf_emb'}
        exec(compile(src, 'kf_emb.py', 'exec'), ns)
        cl = ns['GuluSpiderV2']()
        try:
            cl.init('')
        except Exception:
            pass
        _KF_OBJ['o'] = cl
        return cl
    except Exception:
        return None


def _kf_norm(t):
    return _KF_NOISE.sub('', str(t or '')).lower()


def _kf_lines(name):
    """咖啡4K：按片名取「咖啡4K超清/玫瑰4K」草的剧集 [(集名, 原始串)]"""
    if name in _KF_D:
        return _KF_D[name] or None
    cl = _kf_obj()
    if not cl or not name:
        return None
    try:
        res = cl.searchContent(name, False) or {}
    except Exception:
        _KF_D[name] = False
        return None
    target = _kf_norm(name)
    vid = ''
    best = 0.0
    for c in (res.get('list') or [])[:20]:
        other = _kf_norm(c.get('vod_name'))
        if not other or not c.get('vod_id'):
            continue
        if other == target:
            vid = str(c.get('vod_id'))
            break
        if target and (target in other or other in target):
            hit = min(len(target), len(other)) / float(max(len(target), len(other)))
            if hit >= 0.86 and hit > best:
                vid, best = str(c.get('vod_id')), hit
    if not vid:
        _KF_D[name] = False
        return None
    try:
        d = cl.detailContent([vid]) or {}
    except Exception:
        _KF_D[name] = False
        return None
    v = (d.get('list') or [{}])[0]
    fv = str(v.get('vod_play_from') or '').split('$$$')
    uv = str(v.get('vod_play_url') or '').split('$$$')
    pick, other4k = [], []
    for i, lab in enumerate(fv):
        lab = lab.strip()
        if i >= len(uv) or not uv[i].strip():
            continue
        if any(k in lab for k in _KF_LAB):
            pick.append((lab, uv[i]))
        elif '4K' in lab.upper():
            other4k.append((lab, uv[i]))
    order = sorted(pick, key=lambda t: _KF_LAB.index(t[0]) if t[0] in _KF_LAB else 9)
    seq = order or other4k
    if not seq:
        _KF_D[name] = False
        return None
    flag, block = seq[0]
    eps = []
    for j, e in enumerate(str(block).split('#')):
        if '$' not in e:
            continue
        lb, raw = e.split('$', 1)
        raw = raw.strip()
        if raw:
            eps.append((lb or ('第%d集' % (j + 1)), raw))
    if not eps:
        _KF_D[name] = False
        return None
    _KF_D[name] = (flag, eps)
    while len(_KF_D) > 40:
        _KF_D.pop(next(iter(_KF_D)), None)
    return _KF_D[name]


_KF_LIVE = {}


def _kf_ok(url):
    """咖啡4K 后端会吐同一个已 404 的 mp4（全站同一文件），探测不过就退橘汁，别让用户转圈"""
    u = str(url or '')
    if not u.startswith('http'):
        return False
    if u in _KF_LIVE:
        return _KF_LIVE[u]
    ok = False
    try:
        req = urllib.request.Request(u, headers={
            'User-Agent': 'Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)',
            'Range': 'bytes=0-1023'})
        with urllib.request.urlopen(req, timeout=12) as r:
            head = r.read(1024)
            ok = bool(head) and (head[4:8] == b'ftyp' or head.startswith(b'#EXTM3U')) or str(getattr(r, 'status', 200)) == '200'
            ok = bool(head) and (head[4:8] == b'ftyp' or head.startswith(b'#EXTM3U'))
    except Exception:
        ok = False
    if len(_KF_LIVE) > 200:
        _KF_LIVE.clear()
    _KF_LIVE[u] = ok
    return ok


def _kf_play(name, ep):
    got = _kf_lines(name)
    if not got:
        return None
    flag, eps = got
    _epi = int(ep)
    if _epi < 1 or _epi > len(eps):
        return None
    k = _epi - 1
    cl = _kf_obj()
    if not cl:
        return None
    try:
        r = cl.playerContent(flag, eps[k][1]) or {}
    except Exception:
        return None
    u = str(r.get('url') or '')
    if not u.startswith('http') or not _kf_ok(u):
        return None
    return {'url': u, 'headers': r.get('header') or {}, 'name': eps[k][0], 'flag': flag}


def _xmf_resolve(nm, ep, li):
    code = str(li or '')
    if code in ('m0', 'm1'):
        # 木偶：夸克 / UC 各一条；木偶是 H.265 4K，解不了就退花卷 H.264，别黑屏
        try:
            r = _mo_play(nm, ep, code)
            if r:
                return r
        except Exception:
            pass
        try:
            return _hj_play(nm, ep) or None
        except Exception:
            return None
    if code.startswith('h'):
        try:
            return _hj_play_idx(nm, ep, int(code[1:]))
        except Exception:
            return None
    try:
        li = int(li)
    except Exception:
        li = 0
    # 每条线「自己的源优先，其余源兜底」，避免某站缺片就只剩空线
    chains = {
        0: ('mn0', 'pd', 'jz'),
        1: ('mn1', 'pd', 'jz'),
        2: ('ht', 'pd', 'jz', 'mn1'),
        3: ('jz', 'pd', 'mn1'),
        4: ('sx',),
    }
    for src in chains.get(li, ('pd', 'jz', 'hj', 'mn1')):
        try:
            if src == 'mn0':
                r = _mino_play(nm, ep, 0, idx=0)
            elif src == 'mn1':
                r = _mino_play(nm, ep, 1, idx=1)
            elif src == 'ht':
                r = _ht_play(nm, ep)
            elif src == 'hy':
                r = _hy_play(nm, ep)
            elif src == 'pd':
                r = _pd_play(nm, ep)
            elif src == 'jz':
                r = _jz_play(nm, ep)
            elif src == 'sx':
                r = _sx_play(nm, ep)
            else:
                r = _hj_play(nm, ep)
            if r and str(r.get('url') or '').startswith('http'):
                return r
        except Exception:
            continue
    return None



class Spider:
    def getName(self):
        return '芒果TV'

    def init(self, extend=''):
        return None

    def _get(self, u, ref='https://www.mgtv.com/'):
        r = urllib.request.Request(u, headers={
            'User-Agent': UA, 'Referer': ref,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Encoding': 'identity'})
        return urllib.request.urlopen(r, timeout=10).read().decode('utf-8', 'ignore')

    def homeContent(self, filter):
        return {'class': [{'type_id': c, 'type_name': n} for c, n in CH], 'filters': {}}

    def homeVideoContent(self):
        try:
            r = self.categoryContent('2', 1, False, {})
            return {'list': (r.get('list') or [])[:30]}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        u = ('https://pianku.api.mgtv.com/rider/list/pcweb/v3?platform=pcweb'
             '&channelId=%s&pn=%d&pc=30&hudong=1&_support=10000000&kind=a1&area=a1'
             % (str(tid), pg))
        out = []
        try:
            j = json.loads(self._get(u))
            for it in ((j.get('data') or {}).get('hitDocs') or []):
                t = str(it.get('title') or '').strip()
                if not t:
                    continue
                rc = it.get('rightCorner') or {}
                rem = rc.get('text') if isinstance(rc, dict) else ''
                rem = rem or it.get('updateInfo') or ''
                out.append({'vod_id': 'mg|' + t, 'vod_name': t,
                            'vod_pic': it.get('img') or '',
                            'vod_remarks': str(rem)[:30]})
        except Exception:
            out = []
        return {'list': out, 'page': pg, 'pagecount': 999, 'limit': 30, 'total': 999999}

    def searchContent(self, key, quick, pg='1'):
        return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 30, 'total': 0}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, list) else ids
        nm = str(raw).split('|', 1)[-1] if '|' in str(raw) else str(raw)
        nm = nm.replace('|', ' ').strip()
        eps = 0
        pic = ''
        vid = _xmf_vid(nm)
        if vid:
            try:
                d = _xmf_get('%s/detail/%s.html' % (_XMF_HOST, vid))
                ns = [int(m.group(1)) for m in
                      re.finditer(r'/vodplay/%s-[A-Za-z0-9_]+-(\d+)\.html' % vid, d)]
                eps = max(ns) if ns else 0
                pm = re.search(r'<img[^>]+src="(https?://[^"]+)"', d)
                if pm:
                    pic = pm.group(1)
            except Exception:
                eps = 0
        if eps <= 0:
            eps = 40
        parts = []
        names = []
        for li in range(len(_XMF_LINES) - 1):
            names.append(_XMF_LINES[li])
            parts.append('#'.join(
                '第%d集$XMF|%s|%d|%d' % (k, nm, k, li) for k in range(1, eps + 1)))
        sxx = []
        try:
            sxx = _sx_line_list(nm)
        except Exception:
            sxx = []
        hjx = []
        try:
            hjx = _hj_line_list(nm)
        except Exception:
            hjx = []
        if sxx:
            for label, idx, cnt in sxx:
                names.append(label)
                parts.append('#'.join(
                    '第%d集$XMF|%s|%d|4' % (k, nm, k) for k in range(1, cnt + 1)))
        else:
            names.append('双星·夸克4K')
            parts.append('#'.join(
                '第%d集$XMF|%s|%d|4' % (k, nm, k) for k in range(1, eps + 1)))
        if hjx:
            for label, idx, cnt in hjx:
                names.append(label)
                parts.append('#'.join(
                    '第%d集$XMF|%s|%d|h%d' % (k, nm, k, idx) for k in range(1, cnt + 1)))
        else:
            names.append(_XMF_LINES[-1])
            parts.append('#'.join(
                '第%d集$XMF|%s|%d|4' % (k, nm, k) for k in range(1, eps + 1)))
        item = {'vod_id': 'mg|' + nm, 'vod_name': nm, 'vod_pic': pic,
                'vod_content': '', 'vod_remarks': '%d集' % eps,
                'vod_play_from': '$$$'.join(names),
                'vod_play_url': '$$$'.join(parts)}
        return {'list': [item]}

    def playerContent(self, flag, id, vipFlags):
        try:
            if isinstance(id, str) and id.startswith('XMF|'):
                _, nm, ep, li = id.split('|', 3)
                r = _xmf_resolve(nm, int(ep), li)
                if r:
                    return r
        except Exception:
            pass
        return {'parse': 1, 'url': 'https://www.mgtv.com/', 'header': {'User-Agent': UA}}

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]
