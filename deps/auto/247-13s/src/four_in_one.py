# -*- coding: utf-8 -*-
"""
四大平台合体源（tx / iq / yk / mg 一文件）
- 编码：腾讯 wx / 爱奇艺 iq / 优酷 yk / 芒果 mg；搜索结果自动四平台合并
- 详情 id 形如 tx|<原 id> / iq|… / yk|… / mg|…，播放按前缀原路派回
- 每个平台原脚本完整内嵌（zlib+base64），运行时各自独立命名空间，互不干扰
- 生成脚本: build_four.py；源: wmz-five-src/src/{tencent,iqiyi,youku,mgtv}.py
"""
import base64
import concurrent.futures
import urllib.request
import re
import zlib

_TAGS = ('tx', 'iq', 'yk', 'mg')
_NAMES = {'tx': '腾讯', 'iq': '爱奇艺', 'yk': '优酷', 'mg': '芒果'}
_B64 = {}
_NS = {}
_OBJ = {}


_SRC_FILES = {'tx': 'tencent', 'iq': 'iqiyi', 'yk': 'youku', 'mg': 'mgtv'}
_SRC_Q = 'v=1426&k=tqK'
_POOL = {}
_SRC_BASE = ('https://gh-proxy.com/https://raw.githubusercontent.com/'
             'gaijinxiang/wmz-five-src/main/src/',
             'https://cdn.jsdelivr.net/gh/gaijinxiang/wmz-five-src@main/src/',
             'https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/',
             'https://ghproxy.net/https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/')


def _src(tag):
    """运行时按需下载子脚本，文件里不再内嵌 base64（那串会被盒子当数据渲染成乱码）"""
    if tag in _POOL:
        return _POOL[tag] or ''
    _POOL[tag] = None
    name = _SRC_FILES.get(tag)
    if not name:
        return ''
    for base in _SRC_BASE:
        try:
            u = '%s%s.py?%s' % (base, name, _SRC_Q)
            req = urllib.request.Request(u, headers={'User-Agent': 'okhttp/4.12.0'})
            txt = urllib.request.urlopen(req, timeout=25).read().decode('utf-8', 'replace')
            if len(txt) > 1000 and 'def ' in txt:
                _POOL[tag] = txt
                return txt
        except Exception:
            continue
    return ''


def _obj(tag):
    """按平台懒加载：各自独立命名空间，互不污染"""
    if tag in _OBJ:
        return _OBJ[tag]
    _OBJ[tag] = None
    src = _src(tag)
    if not src:
        return None
    try:
        ns = {'__name__': 'plat_%s' % tag}
        _NS[tag] = ns
        exec(compile(src, 'plat_%s.py' % tag, 'exec'), ns)
        o = ns['Spider']()
        try:
            o.init('')
        except Exception:
            pass
        _OBJ[tag] = o
        return o
    except Exception:
        return None


def _split(tag_id):
    s = str(tag_id or '')
    if '|' in s:
        t, rest = s.split('|', 1)
        if t in _TAGS:
            return t, rest
    return '', s


def _tag_play_urls(tag, pu):
    out = []
    for grp in str(pu or '').split('$$$'):
        segs = []
        for sg in grp.split('#'):
            if not sg:
                continue
            if '$' in sg:
                t, sid = sg.split('$', 1)
                segs.append('%s$%s|%s' % (t, tag, sid))
            else:
                segs.append('%s|%s' % (tag, sg))
        out.append('#'.join(segs))
    return '$$$'.join(out)


class Spider:
    def __init__(self):
        self._tags = list(_TAGS)

    def init(self, extend=''):
        ext = str(extend or '').strip().lower()
        want = [t for t in re.split(r'[^a-z]+', ext) if t in _TAGS]
        self._tags = want or list(_TAGS)
        return None

    def getName(self):
        return '四平台合体'

    def isVideoFormat(self, url):
        return any(str(url).lower().split('?')[0].endswith(x)
                   for x in ('.m3u8', '.mp4', '.mkv', '.flv'))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        for o in list(_OBJ.values()):
            try:
                o.destroy()
            except Exception:
                pass

    def _first(self):
        for t in self._tags:
            o = _obj(t)
            if o:
                return t, o
        return None, None

    def homeContent(self, filter=False):
        out = []
        for t in self._tags:
            o = _obj(t)
            if not o:
                continue
            try:
                r = o.homeContent(filter) or {}
            except Exception:
                continue
            for c in (r.get('class') or []):
                try:
                    c2 = dict(c)
                    c2['type_id'] = '%s|%s' % (t, c.get('type_id'))
                    c2['type_name'] = '%s·%s' % (_NAMES.get(t, t), c.get('type_name'))
                    out.append(c2)
                except Exception:
                    pass
        t0 = self._tags[0]
        o0 = _obj(t0)
        vids = []
        if o0:
            try:
                vids = (o0.homeContent(filter) or {}).get('list') or []
            except Exception:
                vids = []
        for it in vids:
            try:
                it['vod_id'] = '%s|%s' % (t0, it.get('vod_id'))
            except Exception:
                pass
        return {'class': out, 'list': vids}

    def homeVideoContent(self):
        t, o = self._first()
        if not o:
            return {'list': []}
        try:
            r = o.homeVideoContent() or {}
        except Exception:
            r = {}
        for it in (r.get('list') or []):
            try:
                if not str(it.get('vod_id') or '').startswith(t + '|'):
                    it['vod_id'] = '%s|%s' % (t, it.get('vod_id'))
            except Exception:
                pass
        return r

    def categoryContent(self, tid, pg, filter, extend=''):
        tag, rest = _split(tid)
        if not tag:
            tag, rest = self._tags[0], str(tid)
        o = _obj(tag) or self._first()[1]
        if not o:
            return {'list': [], 'page': int(pg or 1), 'pagecount': 1, 'limit': 20, 'total': 0}
        try:
            r = o.categoryContent(rest, pg, filter, extend)
        except Exception:
            r = {}
        r = r if isinstance(r, dict) else {}
        for it in (r.get('list') or []):
            try:
                if not str(it.get('vod_id') or '').startswith(tag + '|'):
                    it['vod_id'] = '%s|%s' % (tag, it.get('vod_id'))
            except Exception:
                pass
        return r

    def searchContent(self, key, quick=False, pg='1'):
        first_page = str(pg or '1') == '1'
        res = {}

        def _one(t):
            o = _obj(t)
            if not o:
                return
            try:
                res[t] = o.searchContent(key, quick, pg) or {}
            except Exception:
                res[t] = {}

        try:
            import threading as _th
            ths = [_th.Thread(target=_one, args=(t,)) for t in self._tags]
            for th in ths:
                th.start()
            for th in ths:
                th.join(12)
        except Exception:
            for t in self._tags:
                _one(t)

        k = re.sub(r'\s+', '', str(key or ''))
        cand = []
        for t in self._tags:
            for it in ((res.get(t) or {}).get('list') or []):
                nm = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
                if not nm or not k:
                    continue
                if nm == k:
                    rank = 0
                elif nm.startswith(k) or k.startswith(nm):
                    rank = 1
                elif k in nm:
                    rank = 2
                else:
                    continue
                cand.append((rank, len(nm), t, it))

        cand.sort(key=lambda x: (x[0], x[1]))
        out, seen = [], set()
        for _r, _ln, t, it in cand:
            nm = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
            if nm in seen:
                continue
            seen.add(nm)
            it = dict(it)
            it['vod_id'] = '%s|%s' % (t, it.get('vod_id') or '')
            # 来源·年份·分类·原备注：卡片上一眼看出是哪家、哪年、什么类型
            _rk = str(it.get('vod_remarks') or '').strip()
            _nmc = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
            if _rk and _nmc and (_nmc in re.sub(r'\s+', '', _rk) or re.sub(r'\s+', '', _rk) in _nmc):
                _rk = ''
            if _rk and not re.search(r'\d', _rk) and len(_rk) > 6:
                _rk = ''
            it['_rk0'] = _rk
            _yr = str(it.get('vod_year') or '').strip()
            _ty = str(it.get('vod_type') or '').strip()
            _ar = str(it.get('vod_area') or '').strip()
            _bits = [_NAMES.get(t, t)]
            if _yr:
                _bits.append(_yr)
            if _ty:
                _bits.append(_ty)
            elif _ar:
                _bits.append(_ar)
            if _rk and _rk not in _bits:
                _bits.append(_rk)
            it['vod_remarks'] = ' · '.join(_bits)
            out.append(it)
            if len(out) >= 30:
                break
        # 集数：先跨平台互借（同名剧别家可能写着「全36集/更新至24集」），再从腾讯浮层补已更新集数
        try:
            import json as _js
            _rkmap = {}
            for _x in out:
                _n2 = re.sub(r'\s+', '', str(_x.get('vod_name') or ''))
                _q = str(_x.get('_rk0') or '')
                if _q and re.search(r'\d', _q):
                    _rkmap.setdefault(_n2, _q)
            for _x in out:
                if not str(_x.get('_rk0') or '').strip():
                    _n2 = re.sub(r'\s+', '', str(_x.get('vod_name') or ''))
                    if _n2 in _rkmap:
                        _x['_rk0'] = _rkmap[_n2]

            def _tx_eps(album):
                try:
                    u = 'https://node.video.qq.com/x/api/float_vinfo2?cid=%s' % album
                    rq = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 Chrome/122', 'Referer': 'https://v.qq.com/'})
                    b = urllib.request.urlopen(rq, timeout=8).read().decode('utf-8', 'replace')
                    d = _js.loads(re.sub(r'^[^(]*\(', '', b).rstrip(')')) if b[:1] in 'Qq' else _js.loads(b)
                    def _f(o):
                        if isinstance(o, dict):
                            if 'video_ids' in o:
                                return o
                            for v in o.values():
                                r = _f(v)
                                if r:
                                    return r
                        return None
                    c = _f(d) or {}
                    vids = c.get('video_ids') or []
                    if not vids:
                        return 0
                    # 条数会把预告/彩蛋算进来；取最后一集的官方标题「剧名_36」，用集号当准数
                    for _vid in (vids[-1], vids[-2] if len(vids) > 1 else ''):
                        if not _vid:
                            continue
                        try:
                            u2 = 'https://vv.video.qq.com/getinfo?vids=%s&platform=10201&otype=json&defn=shd&charge=0&qn=0' % _vid
                            b2 = urllib.request.urlopen(urllib.request.Request(u2, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://v.qq.com/'}), timeout=8).read().decode('utf-8', 'replace')
                            mm = re.search(r'"ti":"([^"]*)"', b2)
                            if mm:
                                tt = str(mm.group(1))
                                nm2 = re.search(r'第\s*(\d+)\s*集', tt) or re.search(r'_\s*(\d+)\s*$', tt) or re.search(r'(\d+)\s*$', tt)
                                if nm2:
                                    return int(nm2.group(1))
                        except Exception:
                            continue
                    return len(vids)
                except Exception:
                    return 0

            def _xf_eps(raw):
                try:
                    fx = (_NS.get('tx') or {}).get('_xf_detail')
                    if not fx:
                        return 0
                    r = fx(str(raw).split('|')[-1])
                    it = (r.get('list') or [{}])[0]
                    pu = str(it.get('vod_play_url') or '').split('$$$')[0]
                    return len([s for s in pu.split('#') if s])
                except Exception:
                    return 0

            _mo = [x for x in out if not re.search(r'\d', str(x.get('_rk0') or '')) and re.search(r'XF\|', str(x.get('vod_id') or ''))][:8]
            if _mo:
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as _ex2:
                    _res2 = list(_ex2.map(lambda x: _xf_eps(str(x.get('vod_id') or '')), _mo))
                for _x, _num in zip(_mo, _res2):
                    if _num:
                        _x['_rk0'] = '已更%d集' % _num
            _tq = [x for x in out if str(x.get('vod_id') or '').startswith('tx|') and not str(x.get('_rk0') or '').strip()][:12]
            if _tq:
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as _ex:
                    _res = list(_ex.map(lambda x: _tx_eps(str(x.get('vod_id') or '').split('|', 1)[1]), _tq))
                for _x, _num in zip(_tq, _res):
                    if _num:
                        _x['_rk0'] = '已更%d集' % _num

            for _x in out:
                _rk = str(_x.pop('_rk0', '') or '').strip()
                _tag = str(_x.get('vod_id') or '').split('|', 1)[0]
                _yr = str(_x.get('vod_year') or '').strip()
                _ty = str(_x.get('vod_type') or '').strip()
                _ar = str(_x.get('vod_area') or '').strip()
                _bits = [_NAMES.get(_tag, _tag)]
                if _yr and not re.fullmatch(r'(19[5-9]\d|20\d{2})', _yr):
                    _yr = ''
                if _yr:
                    _bits.append(_yr)
                if _ty:
                    _bits.append(_ty)
                elif _ar:
                    _bits.append(_ar)
                if _rk:
                    _bits.append(_rk)
                _x['vod_remarks'] = ' · '.join(_bits)
        except Exception:
            for _x in out:
                _rk = str(_x.pop('_rk0', '') or '').strip()
                _tag = str(_x.get('vod_id') or '').split('|', 1)[0]
                _bits = [_NAMES.get(_tag, _tag)]
                _yr = str(_x.get('vod_year') or '').strip()
                if _yr and not re.fullmatch(r'(19[5-9]\d|20\d{2})', _yr):
                    _yr = ''
                if _yr:
                    _bits.append(_yr)
                if _rk:
                    _bits.append(_rk)
                _x['vod_remarks'] = ' · '.join(_bits)
        if not first_page:
            out = []
        return {'list': out, 'page': int(pg) if str(pg).isdigit() else 1,
                'pagecount': 1, 'limit': 30, 'total': len(out)}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        tag, rest = _split(raw)
        if not tag:
            # 首页推荐等场景可能给的是裸 id：默认按第一个平台解析
            tag, rest = self._tags[0], str(raw)
        o = _obj(tag)
        if not o:
            return {'list': []}
        try:
            r = o.detailContent([rest]) or {}
        except Exception:
            return {'list': []}
        try:
            it = (r.get('list') or [{}])[0]
            if it:
                it['vod_id'] = '%s|%s' % (tag, it.get('vod_id') or rest)
                it['vod_play_url'] = _tag_play_urls(tag, it.get('vod_play_url'))
                # 详情页只留平台官方线，网盘线一律不挂（网盘走独立站点搜索）
                _f = str(it.get('vod_play_from') or '')
                _u = str(it.get('vod_play_url') or '')
                if _f and _u:
                    _pan = ('夸克', '觅盘', '趣盘', '双星', '八零', '网盘', 'UC', '百度', '115', '迅雷', '阿里')
                    _fl, _ul = [], []
                    for _a, _b in zip(_f.split('$$$'), _u.split('$$$')):
                        if not _a or not _b:
                            continue
                        if any(_k in _a for _k in _pan):
                            continue
                        _fl.append(_a)
                        _ul.append(_b)
                    if _fl:
                        it['vod_play_from'] = '$$$'.join(_fl)
                        it['vod_play_url'] = '$$$'.join(_ul)
        except Exception:
            pass
        return r

    def playerContent(self, flag, id, vipFlags=None):
        tag, rest = _split(id)
        if not tag:
            return {'parse': 0, 'url': '', 'header': {}}
        o = _obj(tag)
        if not o:
            return {'parse': 0, 'url': '', 'header': {}}
        try:
            r = o.playerContent(flag, rest, vipFlags) or {}
        except Exception:
            r = {}
        return r if isinstance(r, dict) else {'parse': 0, 'url': '', 'header': {}}
