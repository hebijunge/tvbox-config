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
import os
import tempfile
import sys
import threading
import time
import urllib.request
import urllib.parse
import json
import re
import zlib

_TAGS = ('tx', 'iq', 'yk', 'mg', 'jm')
# 首页只放这些平台的入口（腾讯/爱奇艺/优酷进首页会显示“暂无内容”，只留芒果）；搜索仍覆盖四家
_HOME_TAGS = ('mg',)
_NAMES = {'tx': '腾讯', 'iq': '爱奇艺', 'yk': '优酷', 'mg': '芒果', 'jm': '剧迷'}
_B64 = {}
_NS = {}
_OBJ = {}
_OBJ_FAIL = {}
_SRC_EVENTS = {}
_OBJ_EVENTS = {}


_SRC_FILES = {'tx': 'tencent', 'iq': 'iqiyi', 'yk': 'youku', 'mg': 'mgtv', 'mn': 'mino4k', 'jm': 'jumi'}
_SRC_Q = 'v=1470&k=tqP'
_POOL = {}
_SRC_BASE = ('https://gh-proxy.org/https://raw.githubusercontent.com/'
             'gaijinxiang/wmz-five-src/main/src/',
             'https://cdn.jsdelivr.net/gh/gaijinxiang/wmz-five-src@main/src/',
             'https://ghproxy.net/https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/',
             'https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/')



# ---------------- 四大平台弹幕（腾讯官方弹幕 → B站 XML，本机小服务中转） ----------------
_DM_H = {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)',
         'Referer': 'https://v.qq.com/'}
_DM_ALBUM = {}
_DM_VIDS = {}
_DM_XC = {}
_DM_LOCK = threading.Lock()
_DM_SRV = None
_DM_PORT = 0
_DM_DIR = os.path.join(tempfile.gettempdir(), 'xmb_dmk')
_DM_ALBUM_FILE = os.path.join(tempfile.gettempdir(), 'xmb_dm_album.json')


def _dm_get(u, t=12):
    return urllib.request.urlopen(urllib.request.Request(u, headers=_DM_H), timeout=t).read()


_DM_EPMAP = {}
_DM_NAME = {}
_DM_MAP_FILE = os.path.join(tempfile.gettempdir(), 'xmb_dm_epmap.json')


def _dm_map_load():
    try:
        d = json.loads(open(_DM_MAP_FILE, encoding='utf-8').read())
        for k, v in (d.get('ep') or {}).items():
            t, _, sid = k.partition('\x01')
            _DM_EPMAP[(t, sid)] = int(v)
        _DM_NAME.update({str(k): str(v) for k, v in (d.get('name') or {}).items()})
    except Exception:
        pass


def _dm_note_eps(tag, name, pu):
    """把 (平台, 该集 id) -> 集号 记下来，供 id 里不含集号的线路兜底。"""
    try:
        nm = re.sub(r'\s+', '', str(name or ''))
        if nm:
            _DM_NAME[tag] = nm
        n = 0
        for grp in str(pu or '').split('$$$'):
            for i, seg in enumerate([x for x in grp.split('#') if x], 1):
                sid = seg.split('$', 1)[-1]
                if '|' in sid:
                    sid = sid.split('|', 1)[1]
                if sid:
                    _DM_EPMAP[(tag, sid)] = i
                n += 1
        if n:
            _dm_map_save()
    except Exception:
        pass


def _dm_map_save():
    try:
        if len(_DM_EPMAP) > 40000:
            return
        d = {'ep': {'%s\x01%s' % (k[0], k[1]): v for k, v in list(_DM_EPMAP.items())[-30000:]},
             'name': dict(list(_DM_NAME.items())[-200:])}
        open(_DM_MAP_FILE, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    except Exception:
        pass


def _dm_album_load():
    try:
        d = json.loads(open(_DM_ALBUM_FILE, encoding='utf-8').read())
        if isinstance(d, dict):
            _DM_ALBUM.update({str(k): str(v) for k, v in d.items() if k and v})
    except Exception:
        pass


def _dm_album_note(name, album):
    n = re.sub(r'\s+', '', str(name or ''))
    a = str(album or '').strip()
    if not n or not a or len(a) < 6:
        return
    if not (a.startswith('mzc') or a.isalnum()):
        return
    _DM_ALBUM[n] = a
    try:
        old = {}
        if os.path.exists(_DM_ALBUM_FILE):
            old = json.loads(open(_DM_ALBUM_FILE, encoding='utf-8').read()) or {}
        old[n] = a
        if len(old) > 800:
            old = dict(list(old.items())[-800:])
        open(_DM_ALBUM_FILE, 'w', encoding='utf-8').write(json.dumps(old, ensure_ascii=False))
    except Exception:
        pass


def _dm_album_of(name):
    if not _DM_ALBUM:
        _dm_album_load()
    n = _dm_norm(name)
    if not n:
        return ''
    for k, v in list(_DM_ALBUM.items()):
        if _dm_norm(k) == n:
            return v
    return ''


def _dm_vids(album):
    now = time.time()
    hit = _DM_VIDS.get(album)
    if hit and now - hit[0] < 6 * 3600:
        return hit[1]
    try:
        raw = _dm_get('https://node.video.qq.com/x/api/float_vinfo2?cid=%s' % album)
        d = json.loads(raw.decode('utf-8', 'replace'))

        def _f(o):
            if isinstance(o, dict):
                if 'video_ids' in o:
                    return o
                for v in o.values():
                    r = _f(v)
                    if r:
                        return r
            return None

        vids = (_f(d) or {}).get('video_ids') or []
    except Exception:
        vids = []
    _DM_VIDS[album] = (now, vids)
    return vids


def _dm_tx_xml(vid, budget=9.0):
    now = time.time()
    hit = _DM_XC.get(vid)
    if hit and now - hit[0] < 6 * 3600:
        return hit[1]
    try:
        p = os.path.join(_DM_DIR, vid + '.xml')
        if os.path.exists(p) and now - os.path.getmtime(p) < 6 * 3600:
            data = open(p, 'rb').read()
            if len(data) > 200:
                _DM_XC[vid] = (now, data)
                return data
    except Exception:
        pass
    t0 = time.time()
    items = []
    try:
        base = json.loads(_dm_get('https://dm.video.qq.com/barrage/base/' + vid).decode('utf-8', 'replace'))
        keys = sorted((base.get('segment_index') or {}).keys(), key=lambda x: int(x))
    except Exception:
        keys = []

    def _one(k):
        try:
            s = int(k)
            u = 'https://dm.video.qq.com/barrage/segment/%s/t/v1/%d/%d' % (vid, s, s + 30000)
            j = json.loads(_dm_get(u).decode('utf-8', 'replace'))
            r = []
            for it in (j.get('barrage_list') or []):
                try:
                    c = str(it.get('content') or '').replace('\n', ' ').strip()
                    if c:
                        r.append((int(float(it.get('time_offset') or 0)) / 1000.0, c))
                except Exception:
                    pass
            return r
        except Exception:
            return []

    if keys:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for r in ex.map(_one, keys):
                items.extend(r)
                if time.time() - t0 > budget:
                    break
    items.sort()
    esc = [(t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')) for t, c in items]
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>' % (t, c) for t, c in esc)
    data = (head + body + '</i>').encode('utf-8')
    _DM_XC[vid] = (now, data)
    try:
        if not os.path.isdir(_DM_DIR):
            os.makedirs(_DM_DIR, exist_ok=True)
        import gzip as _gz
        open(os.path.join(_DM_DIR, vid + '.xml'), 'wb').write(data)
    except Exception:
        pass
    return data


def _dm_serve():
    global _DM_SRV, _DM_PORT
    if _DM_SRV is not None:
        return _DM_PORT
    try:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import urllib.parse as _up

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):
                try:
                    q = _up.parse_qs(_up.urlparse(self.path).query)
                    _nm = _up.unquote((q.get('n') or [''])[0])
                    _ep = (q.get('ep') or ['1'])[0]
                    _tg = (q.get('t') or [''])[0]
                    try:
                        data = _dm_fetch(_nm, _ep, _tg) or b''
                    except Exception:
                        data = b''
                    if len(data) < 60:
                        data = b'<?xml version="1.0" encoding="UTF-8"?><i></i>'
                    try:
                        import gzip as _gz
                        _g = 'gzip' in (self.headers.get('Accept-Encoding') or '').lower()
                        if _g:
                            data = _gz.compress(data, 6)
                    except Exception:
                        _g = False
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/xml; charset=utf-8')
                    if _g:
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

        srv = ThreadingHTTPServer(('127.0.0.1', 0), _H)
        srv.daemon_threads = True
        _DM_PORT = int(srv.server_address[1])
        _DM_SRV = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return _DM_PORT
    except Exception:
        return 0


def _dm_norm(s):
    t = str(s or '')
    t = t.replace('（', '(').replace('）', ')').replace('：', ':').replace('，', ',')
    t = re.sub(r'[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]', '', t)
    return t.lower()


def _dm_clean(s):
    t = _dm_norm(s)
    t = re.sub(r'第[一二三四五六七八九十\d]+[季部]', '', t)
    for w in ('4k', '蓝光', '高清', '超清', 'hd', '合集', '全集', '聚合', '普通话', '国语', '粤语', 'tv版', '完整版', '未删减'):
        t = t.replace(w, '')
    return t


def _dm_album_search(name):
    """把剧名丢给本文件的腾讯子源搜一次拿 album；只认归一化后完全同名，宁缺勿错。"""
    n = _dm_norm(name)
    c = _dm_clean(name)
    if not n:
        return ''
    try:
        _o = _obj('tx')
        if not _o:
            return ''
        r = _o.searchContent(re.sub(r'\s+', '', str(name)), False) or {}
        for x in (r.get('list') or [])[:12]:
            _tn = _dm_norm(x.get('vod_name'))
            if _tn == n or (c and _dm_clean(x.get('vod_name')) == c):
                aid = str(x.get('vod_id') or '').strip()
                if aid:
                    _dm_album_note(name, aid)
                    return aid
    except Exception:
        pass
    return ''


def _dm_resolve(name, ep):
    """剧名 + 集号 → vid；任何一环拿不到就返回空。"""
    n = re.sub(r'\s+', '', str(name or ''))
    if not n:
        return ''
    album = _dm_album_of(n) or _dm_album_search(n)
    if not album:
        return ''
    vids = _dm_vids(album)
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if not vids or ep < 1 or ep > len(vids):
        return ''
    return vids[ep - 1]


def _dm_warm(name):
    """详情阶段后台预热：把 album 和 vids 提前拉好，开播时只剩抓弹幕。"""
    def _run():
        try:
            album = _dm_album_of(name) or _dm_album_search(name)
            if album:
                _dm_vids(album)
        except Exception:
            pass
    try:
        threading.Thread(target=_run, daemon=True).start()
    except Exception:
        pass


_DM3_BASE = 'https://dm.66608880.xyz/87654321'
_DM3_C = {}
_DM3_DIR = os.path.join(tempfile.gettempdir(), 'xmb_dm3')
_DM3_LOCK = threading.Lock()


def _dm3_get(path, timeout=20, retries=2):
    last = None
    for i in range(max(1, retries)):
        try:
            req = urllib.request.Request(_DM3_BASE + path, headers={'User-Agent': 'okhttp/3.12.0'})
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as e:
            last = e
            time.sleep(0.6)
    return b''


def _dm3_search(name):
    """按剧名在 dm3 里找片，返回 (候选集号 -> episodeId)。"""
    key = _dm_norm(name)
    if not key:
        return {}
    with _DM3_LOCK:
        hit = _DM3_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    raw = _dm3_get('/api/v2/search/episodes?anime=' + urllib.parse.quote(str(name)))
    m = {}
    try:
        an = (json.loads(raw.decode('utf-8', 'replace')).get('animes') or []) if raw else []
    except Exception:
        an = []
    n = _dm_norm(name)
    c = _dm_clean(name)
    best, bs = None, 0
    for a in an:
        t = str(a.get('animeTitle') or '')
        tn = _dm_norm(re.split(r'[（(\[【]', t)[0])
        tc = _dm_clean(tn)
        sc = 3 if tn == n else (2 if (c and tc == c) else 0)
        if sc > bs:
            best, bs = a, sc
    if best and bs:
        for e in (best.get('episodes') or []):
            t = str(e.get('episodeTitle') or '')
            mm = re.search(r'第\s*(\d+)\s*集', t) or re.search(r'(\d+)', t)
            eid = e.get('episodeId')
            if mm and eid:
                m.setdefault(int(mm.group(1)), str(eid))
    with _DM3_LOCK:
        _DM3_C[key] = (time.time(), m)
    return m


def _dm3_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    m = _dm3_search(name)
    eid = m.get(ep) or ''
    if not eid:
        return b''
    now = time.time()
    p = os.path.join(_DM3_DIR, eid + '.xml')
    try:
        if os.path.exists(p) and now - os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    d = _dm3_get('/api/v2/comment/%s?withRelated=true&format=xml' % eid, timeout=25, retries=2)
    if len(d) > 200:
        try:
            if not os.path.isdir(_DM3_DIR):
                os.makedirs(_DM3_DIR, exist_ok=True)
            open(p, 'wb').write(d)
        except Exception:
            pass
    return d if len(d) > 60 else b''


# ---------------- 爱奇艺官方弹幕 ----------------
_IQ_C = {}


def _iq_album(name):
    key = _dm_norm(name)
    hit = _IQ_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1], hit[2]
    aid, title = '', ''
    try:
        u = ('https://search.video.iqiyi.com/o?if=html5&key=%s&pageNum=1&pageSize=12'
             % urllib.parse.quote(re.sub(r'\s+', '', str(name))))
        d = json.loads(_dm_get(u).decode('utf-8', 'replace'))
        best = None
        for x in ((d.get('data') or {}).get('docinfos') or []):
            a = x.get('albumDocInfo') or {}
            t = str(a.get('albumTitle') or '')
            if _dm_norm(t) == key:
                aid, title = a.get('albumId'), t
                break
            if best is None and key and key in _dm_norm(t):
                best = (a.get('albumId'), t)
        if not aid and best:
            aid, title = best
    except Exception:
        pass
    _IQ_C[key] = (time.time(), aid, title)
    return aid, title


def _iq_eps(aid):
    out = {}
    for p in range(1, 4):
        try:
            u = 'https://pcw-api.iqiyi.com/albums/album/avlistinfo?aid=%s&page=%d&size=50' % (aid, p)
            d = json.loads(_dm_get(u).decode('utf-8', 'replace'))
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


def _iq_seg(tvid, n):
    s_ = str(tvid)
    u = 'https://cmts.iqiyi.com/bullet/%s/%s/%s_300_%d.z' % (s_[-4:-2], s_[-2:], s_, n)
    try:
        raw = _dm_get(u, 12)
        try:
            return zlib.decompress(raw).decode('utf-8', 'replace')
        except Exception:
            import gzip as _gz
            return _gz.decompress(raw).decode('utf-8', 'replace')
    except Exception:
        return ''


def _iq_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    aid, title = _iq_album(name)
    if not aid:
        return b''
    m = _iq_eps(aid)
    tv = m.get(ep)
    if not tv:
        return b''
    p = os.path.join(_DM3_DIR, 'iq_%s.xml' % tv)
    try:
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        txts = list(ex.map(lambda n: _iq_seg(tv, n), range(1, 17)))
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
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>iq%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % tv)
    body = ''.join('<d p="%.2f,1,25,%d,0,0,0,0">%s</d>'
                   % (t, c, x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, x, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            if not os.path.isdir(_DM3_DIR):
                os.makedirs(_DM3_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data


# ---------------- 优酷官方弹幕 ----------------
_YK_LOCK = threading.Lock()
_YK_OP = None
_YK_TK = {'t': 0, 'v': ''}
_YK_C = {}
_YK_APP = '24679788'
_YK_URL = 'https://acs.youku.com/h5/mopen.youku.danmu.list/1.0/'


def _yk_opener():
    global _YK_OP
    if _YK_OP is None:
        import http.cookiejar as _cj
        jr = _cj.CookieJar()
        _YK_OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jr))
        _YK_OP._dm_jar = jr
    return _YK_OP


def _yk_token():
    op = _yk_opener()
    for c in op._dm_jar:
        if c.name == '_m_h5_tk':
            return str(c.value).split('_')[0]
    return ''


def _yk_call(obj):
    import hashlib
    op = _yk_opener()
    data = json.dumps(obj, separators=(',', ':'))
    t = str(int(time.time() * 1000))
    token = _yk_token()
    body = 'data=' + urllib.parse.quote(data)
    sign = hashlib.md5(('%s&%s&%s&%s' % (token, t, _YK_APP, data)).encode()).hexdigest()
    q = ('jsv=2.5.1&appKey=%s&t=%s&sign=%s&api=mopen.youku.danmu.list&v=1.0'
         '&type=originaljson&dataType=json' % (_YK_APP, t, sign))
    req = urllib.request.Request(_YK_URL + '?' + q, data=body.encode(), headers={
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)',
        'Referer': 'https://v.youku.com/', 'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST')
    raw = op.open(req, timeout=15).read().decode('utf-8', 'replace')
    return json.loads(raw)


def _yk_find(name):
    key = _dm_norm(name)
    hit = _YK_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    out = {}
    try:
        u = 'https://so.youku.com/search_video/q_' + urllib.parse.quote(re.sub(r'\s+', '', str(name)))
        h = _dm_get(u, 15).decode('utf-8', 'replace')
        for m in re.finditer(r'"displayName":"(\d+)","chapterName":"[^"]*","videoId":"([^"]+)"', h):
            n = int(m.group(1))
            if n and n not in out:
                out[n] = m.group(2)
        if not out:
            # 退化：按标题里的集号配
            for m in re.finditer(r'"videoId":"([^"]+)"[^{}]{0,400}?"title":"([^"]+)"', h):
                mm = re.search(r'(\d{1,4})\s*$', m.group(2))
                if mm:
                    out.setdefault(int(mm.group(1)), m.group(1))
    except Exception:
        out = {}
    _YK_C[key] = (time.time(), out)
    return out


def _yk_para(base, mat):
    try:
        r = _yk_call(dict(base, mat=mat))
    except Exception:
        return []
    inner = (r.get('data') or {}).get('result')
    if not inner:
        return []
    try:
        arr = ((json.loads(inner).get('data') or {}).get('result')) or []
    except Exception:
        return []
    return [(int(x.get('playat') or 0) / 1000.0, str(x.get('content') or '').strip()) for x in arr]


def _yk_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    m = _yk_find(name)
    vid = m.get(ep)
    if not vid:
        return b''
    p = os.path.join(_DM3_DIR, 'yk_%s.xml' % vid)
    try:
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    base = {'vid': vid, 'type': 1, 'guid': 'xmb%d' % (int(time.time()) % 100000),
            'pid': 0, 'sver': '3.1.0', 'ctime': 0, 'mcount': 1}

    def _one(mat):
        with _YK_LOCK:
            try:
                if mat == 0:
                    _yk_call(dict(base, mat=0))  # 预热拿 token
                r = _yk_call(dict(base, mat=mat))
            except Exception:
                return []
        inner = (r.get('data') or {}).get('result')
        if not inner:
            return []
        try:
            arr = ((json.loads(inner).get('data') or {}).get('result')) or []
        except Exception:
            return []
        return [(int(x.get('playat') or 0) / 1000.0, str(x.get('content') or '').strip()) for x in arr]

    with _YK_LOCK:
        try:
            _yk_call(dict(base, mat=0))  # 预热拿 token，之后并发才不会被判定非法请求
        except Exception:
            pass
    items = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for part in ex.map(lambda mt: (_yk_para(base, mt)), range(0, 61)):
            if part:
                items.extend(part)
    items = [x for x in items if x[1]]
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>yk%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, x in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            if not os.path.isdir(_DM3_DIR):
                os.makedirs(_DM3_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data


# ==================== 云盘加密链接解析（4K专区那套） ====================
# 有些线路不直接给视频流，只丢一个加密串（lvdou+… / https://baidu.con/…），
# 送 4K专区 的三个解析口轮询，再把结果 AES-128-CBC 解出真直链。
_K4_PARSE_HOSTS = ['4kzj.lyyytv.cn', 'yjy.lyyytv.cn', 'fys.lyyytv.cn']
_K4_COMBOS = [(0, 10), (1, 12), (0, 9), (1, 9), (2, 16), (0, 8)]
_K4_BAD = re.compile(r'(ydownload\.pan\.wo\.cn|openapi/download)', re.I)
_K4_HINT = re.compile(r'^(lvdou|kuaikan|kuyun)\+|baidu\.con/|ym4kjx\.lyyytv\.cn', re.I)
_K4_CACHE = {}


def _k4_decrypt(url):
    u = str(url or '').strip()
    if not u.startswith('https://baidu.con/'):
        return u
    rest = u[len('https://baidu.con/'):]
    if len(rest) <= 16:
        return ''
    key = rest[:16].encode('utf-8')
    try:
        ct = base64.b64decode(rest[16:])
    except Exception:
        return ''
    out = b''
    try:
        from Crypto.Cipher import AES as _A4
        out = _A4.new(key, _A4.MODE_CBC, key).decrypt(ct)
    except Exception:
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            _d = Cipher(algorithms.AES(key), modes.CBC(key)).decryptor()
            out = _d.update(ct) + _d.finalize()
        except Exception:
            return ''
    if not out:
        return ''
    pad = out[-1]
    if 0 < pad <= 16:
        out = out[:-pad]
    return out.decode('utf-8', 'replace').strip()


def _k4_needs(raw):
    return bool(_K4_HINT.search(str(raw or '')))


def _k4_resolve(raw, timeout=6):
    """按组合顺序试解析口，拿到 baidu.con 后解密；下载中转链接跳过"""
    raw = str(raw or '').strip()
    if not raw:
        return ''
    if '|||' in raw:
        for _one in raw.split('|||'):
            _g = _k4_resolve(_one, timeout)
            if _g:
                return _g
        return ''
    if _K4_BAD.search(raw):
        return ''
    _ck = 'k4|' + raw
    _hit = _K4_CACHE.get(_ck)
    if _hit and time.time() - _hit[1] < 1800:
        return _hit[0]
    _q = urllib.parse.quote(raw, safe='')
    for _hi, _pid in _K4_COMBOS:
        if _hi >= len(_K4_PARSE_HOSTS):
            continue
        _u = 'http://%s/api/index?appid=10001&videoUrl=%s&parsesId=%d' % (_K4_PARSE_HOSTS[_hi], _q, _pid)
        try:
            _rq = urllib.request.Request(_u, headers={'User-Agent': 'okhttp/4.12.0', 'Accept-Encoding': 'identity'})
            _j = json.loads(urllib.request.urlopen(_rq, timeout=timeout).read().decode('utf-8', 'replace'))
        except Exception:
            continue
        _got = str(_j.get('url') or '').strip()
        if not _got:
            continue
        _got = _k4_decrypt(_got)
        if not _got or _K4_BAD.search(_got):
            continue
        _K4_CACHE[_ck] = (_got, time.time())
        return _got
    return ''


def _dm_fetch(name, ep, tag=''):
    """各线路优先自己的官方弹幕，拿不到再按 dm3 → 腾讯官方 兜底。"""
    # 全官方，不碰第三方：本平台拿不到就按 腾讯 -> 爱奇艺 -> 优酷 依次兜底
    order = {'tx': ('tx', 'iq', 'yk'), 'iq': ('iq', 'tx', 'yk'),
             'yk': ('yk', 'iq', 'tx'), 'mg': ('mg', 'iq', 'tx')}.get(tag, ('tx', 'iq', 'yk'))
    for src in order:
        try:
            if src == 'iq':
                d = _iq_xml(name, ep)
            elif src == 'yk':
                d = _yk_xml(name, ep)
            elif src == 'mg':
                d = _mgd_xml(name, ep)
            elif src == 'dm3':
                d = _dm3_xml(name, ep)
            else:
                _v = _dm_resolve(name, ep)
                d = _dm_tx_xml(_v) if _v else b''
        except Exception:
            d = b''
        if d and len(d) > 400:
            return d
    return b''


def _dm_url(name, ep, tag=''):
    try:
        port = _dm_serve()
        if not port:
            return ''
        return 'http://127.0.0.1:%d/dm?n=%s&ep=%d&t=%s' % (
            port, urllib.parse.quote(re.sub(r'\s+', '', str(name or ''))),
            max(1, int(ep or 1)), urllib.parse.quote(str(tag or '')))
    except Exception:
        return ''


def _dm_push(u):
    def _run():
        try:
            q = ('http://127.0.0.1:9978/action?do=refresh&type=danmaku&path='
                 + urllib.parse.quote(u, safe=''))
            urllib.request.urlopen(urllib.request.Request(q, headers={'User-Agent': 'okhttp/3.12.0'}), timeout=1).read()
        except Exception:
            pass
    try:
        threading.Thread(target=_run, daemon=True).start()
    except Exception:
        pass
# ---------------- 芒果TV 官方弹幕（国内直连，无需登录/代理） ----------------
import hashlib as _mg_hash
import random as _mg_rand
import ssl as _mg_ssl
import urllib.parse as _mg_up
import urllib.request as _mg_ur
import time as _mg_time
import json as _mg_json
import os as _mg_os
import re as _mg_re
import tempfile as _mg_temp
import concurrent.futures as _mg_cf

_MGD_SALT = 'xHAa3YZflWLogZUOzl'
_MGD_SAFE = ":/?#[]@!$&'()*+,;=-_.~%"
_MGD_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_MGD_DIR = _mg_os.path.join(_mg_temp.gettempdir(), 'xmb_mgd')
_MGD_MAP = _mg_os.path.join(_mg_temp.gettempdir(), 'xmb_mgd_eps.json')

try:
    _mgd_ctx = _mg_ssl.create_default_context()
    _mgd_ctx.check_hostname = False
    _mgd_ctx.verify_mode = _mg_ssl.CERT_NONE
    _mgd_op = _mg_ur.build_opener(_mg_ur.HTTPSHandler(context=_mgd_ctx))
except Exception:
    _mgd_op = _mg_ur.build_opener()


def _mgd_sign(p):
    parts = [(k, v) for k, v in p.items() if k != 'signature' and str(v).strip()]
    parts.sort(key=lambda kv: kv[0])
    src = '&'.join('%s=%s' % (_mg_up.quote(str(k), safe=_MGD_SAFE),
                              _mg_up.quote(str(v), safe=_MGD_SAFE)) for k, v in parts)
    return _mg_hash.md5((_MGD_SALT + src + _MGD_SALT).encode()).hexdigest()


def _mgd_get(u, t=12, ref='https://www.mgtv.com/'):
    req = _mg_ur.Request(u, headers={'User-Agent': _MGD_UA, 'Referer': ref})
    return _mgd_op.open(req, timeout=t).read()


def _mgd_j(u, t=12, ref='https://www.mgtv.com/'):
    return _mg_json.loads(_mgd_get(u, t, ref).decode('utf-8', 'replace'))


def _mgd_norm(s):
    s = str(s or '')
    s = _mg_re.sub(r'[\s\u3000]+', '', s)
    s = _mg_re.sub(r'[（(【\[].*?[）)】\]]', '', s)
    for x in ('全集', '全剧', '电视剧', '国语版', '国语', '高清版', '高清', '4K', '更新至', '第季',
              'DVD版', 'DVD', '蓝光版', '蓝光', 'TV版', '网络版', '未删减', '完整版', '抢先版', '年番', '新番'):
        s = s.replace(x, '')
    return s.strip().lower()


def _mgd_search(name):
    """剧名 → (cid, vid)。原名搜不到就自动去 DVD版/蓝光/TV版/年番 等后缀重搜。"""
    raw = str(name or '').strip()
    if not raw:
        return ('', '')
    vars_ = []

    def _add(x):
        x = _mg_re.sub(r'[\s\u3000]+', '', str(x or ''))
        if x and x not in vars_:
            vars_.append(x)

    _add(raw)
    _add(_mg_re.sub(r'(DVD版|DVD|蓝光版|蓝光|TV版|网络版|未删减|完整版|抢先版|高清版|国语版|国语|4K|年番|新番|全集|全剧)$', '', raw))
    _add(_mg_re.sub(r'[（(【\[].*?[）)】\]]', '', raw))
    _add(_mg_re.sub(r'(电影版|舞台纯享版|竖屏直拍版|成长日记|日常篇)$', '', vars_[-1]))
    for v in vars_[:3]:
        try:
            got = _mgd_search_once(v)
        except Exception:
            got = ('', '')
        if got and got[1]:
            return got
    return ('', '')


def _mgd_search_once(name):
    """单次搜索：剧名 → (cid, vid)。"""
    try:
        tm = _mg_time.gmtime()
        p = {'allowedRC': '1', 'src': 'mgtv', 'did': '3000000000',
             'timestamp': _mg_time.strftime('%Y-%m-%dT%H:%M:%SZ', tm),
             'signVersion': '1', 'signNonce': '%032x' % _mg_rand.getrandbits(128),
             'q': name, 'pn': '1', 'pc': '20', 'uid': '', 'corr': '1',
             '_support': '10000000'}
        p['signature'] = _mgd_sign(p)
        url = ('https://mobileso.bz.mgtv.com/pc/search/v2?'
               + '&'.join('%s=%s' % (k, _mg_up.quote(str(v), safe='')) for k, v in p.items()))
        d = _mgd_j(url, 10)
    except Exception:
        return ('', '')
    cands = []
    stack = [((d.get('data') or {}).get('contents') or [])]
    seen = 0
    for e in ((d.get('data') or {}).get('contents') or []):
        b = e.get('data') or {}
        title = str(b.get('title') or '')
        for src in ((b.get('sourceList') or []) + (b.get('yearList') or [])):
            for s2 in ([src] if isinstance(src, dict) else [src]):
                u = str((s2 or {}).get('url') or '')
                m = _mg_re.search(r'/b/(\d+)/(\d+)\.html', u)
                if m:
                    cands.append((title, m.group(1), m.group(2)))
        if seen == 0 and b.get('url'):
            m = _mg_re.search(r'/b/(\d+)/(\d+)\.html', str(b.get('url')))
            if m:
                cands.append((title, m.group(1), m.group(2)))
        seen += 1
    if not cands:
        # 兜底：原文里任何 /b/{cid}/{vid}.html
        raw = _mg_json.dumps(d, ensure_ascii=False)
        for m in _mg_re.finditer(r'/b/(\d{3,})/(\d{5,})\.html', raw):
            cands.append(('', m.group(1), m.group(2)))
    if not cands:
        return ('', '')
    n = _mgd_norm(name)
    for t, c, v in cands:
        if _mgd_norm(t) == n:
            return (c, v)
    return (cands[0][1], cands[0][2])


def _mgd_epsvid(cid, vid, ep):
    """剧集 → 第 ep 集 video_id。"""
    key = _mgd_norm('%s|%s' % (cid, vid))
    cache = {}
    try:
        if _mg_os.path.isfile(_MGD_MAP):
            cache = _mg_json.loads(open(_MGD_MAP, 'r').read() or '{}')
    except Exception:
        cache = {}
    row = cache.get(key) or []
    if len(row) >= ep and row[ep - 1]:
        return str(row[ep - 1])
    got = []
    page = 1
    while page <= 6 and len(got) < max(ep, 1):
        try:
            j = _mgd_j('https://pcweb.api.mgtv.com/episode/list?video_id=%s&page=%d&pc=30'
                       % (vid, page))
        except Exception:
            break
        lst = (j.get('data') or {}).get('list') or []
        if not lst:
            break
        for it in lst:
            m = _mg_re.search(r'/b/\d+/(\d+)\.html', str(it.get('url') or ''))
            if m:
                got.append(m.group(1))
        tp = int((j.get('data') or {}).get('total_page') or 1)
        if page >= tp:
            break
        page += 1
    if not got:
        # 兜底：单集就是 vid 本身
        got = [vid]
    try:
        cache[key] = got
        open(_MGD_MAP, 'w').write(_mg_json.dumps(cache, ensure_ascii=False)[:80000])
    except Exception:
        pass
    if len(got) >= ep and got[ep - 1]:
        return str(got[ep - 1])
    return str(got[0])


def _mgd_ctl(vid, cid):
    """从 getctlbarrage 取 cdn_version（弹幕静态文件目录）。"""
    j = _mgd_j('https://galaxy.bz.mgtv.com/getctlbarrage?vid=%s&cid=%s&time=0' % (vid, cid),
               12, 'https://www.mgtv.com/b/%s/%s.html' % (cid, vid))
    d = j.get('data') or {}
    return (str(d.get('cdn_version') or ''), str(d.get('barrage_count') or ''))


def _mgd_shard(cv, n, host='https://bullet-ali.hitv.com/'):
    try:
        j = _mgd_j('%s%s/%d.json' % (host, cv, n), 10)
        return (j.get('data') or {}).get('items') or []
    except Exception:
        return None


def _mgd_items(cv, cap=120):
    items = []
    n = 0
    while n < cap:
        rng = list(range(n, min(n + 8, cap)))
        stop = False
        with _mg_cf.ThreadPoolExecutor(max_workers=8) as ex:
            for idx, part in enumerate(ex.map(lambda k: _mgd_shard(cv, k), rng)):
                if part is None:
                    stop = True
                    break
                if part:
                    items.extend(part)
        if stop:
            break
        n += 8
    return items


def _mgd_xml(name, ep, budget=14.0):
    """芒果TV 官方弹幕 → bilibili 兼容 XML。全程国内直连。"""
    name = str(name or '').strip()
    ep = max(1, int(ep or 1))
    if not name:
        return b''
    safe = _mg_re.sub(r'[^\w\u4e00-\u9fa5\-]+', '_', name)[:40]
    p = _mg_os.path.join(_MGD_DIR, 'mg_%s_%d.xml' % (safe, ep))
    try:
        if _mg_os.path.isfile(p) and _mg_time.time() - _mg_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 400:
                return d
    except Exception:
        pass
    _t0 = _mg_time.time()
    cid, vid = _mgd_search(name)
    if not vid:
        return b''
    ev = _mgd_epsvid(cid, vid, ep)
    cv, cnt = _mgd_ctl(ev, cid)
    if not cv:
        return b''
    rows = _mgd_items(cv)
    out = []
    for it in rows:
        try:
            t = int(it.get('time') or 0) / 1000.0
            c = str(it.get('content') or '').strip()
            if c:
                out.append((t, c))
        except Exception:
            continue
    if _mg_time.time() - _t0 > budget and len(out) < 20:
        return b''
    out.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>mg%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % ev)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in out)
    data = (head + body + '</i>').encode('utf-8')
    if out:
        try:
            if not _mg_os.path.isdir(_MGD_DIR):
                _mg_os.makedirs(_MGD_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data
# ---------------- 芒果TV 官方弹幕 结束 ----------------


# ---------------- 弹幕结束 ----------------


_DETAIL_CACHE = {}
_DETAIL_CACHE_TTL = 6 * 3600
_DETAIL_LOCK = threading.Lock()
_WARM_LOCK = threading.Lock()
_WARMING = set()


def _detail_cache_get(key):
    with _DETAIL_LOCK:
        row = _DETAIL_CACHE.get(str(key))
    if not isinstance(row, tuple) or len(row) != 2:
        return None
    ts, data = row
    if time.time() - float(ts or 0) > _DETAIL_CACHE_TTL:
        return None
    return json.loads(json.dumps(data, ensure_ascii=False))


def _detail_cache_put(key, data):
    if not isinstance(data, dict) or not (data.get('list') or []):
        return
    with _DETAIL_LOCK:
        _DETAIL_CACHE[str(key)] = (time.time(), json.loads(json.dumps(data, ensure_ascii=False)))
        if len(_DETAIL_CACHE) > 200:
            for _k in sorted(_DETAIL_CACHE, key=lambda k: float(_DETAIL_CACHE[k][0] or 0))[:50]:
                _DETAIL_CACHE.pop(_k, None)

_SRC_CACHE_TTL = 12 * 3600
_SRC_CACHE_DIR = os.path.join(tempfile.gettempdir(), 'hg_src_cache')


def _src_cache_path(name):
    return os.path.join(_SRC_CACHE_DIR, '%s_%s.py' % (name, _SRC_Q.replace('=', '').replace('&', '_')))


def _src(tag):
    """运行时按需下载子脚本（文件里不内嵌，避免盒子把 base64 渲染成乱码）。

    2026-12-19：原来每次都现下、超时 25 秒、依次试 4 个镜像，
    一次冷启动能把「四平台」搜索拖到 17 秒、详情 13 秒——这就是详情页卡的根因。
    现在脚本落盘缓存 12 小时，命中直接读本地；单次下载超时压到 8 秒。
    """
    if tag in _POOL:
        ev = _SRC_EVENTS.get(tag)
        if ev is not None:
            ev.wait(20)
        return _POOL.get(tag) or ''
    _POOL[tag] = None
    _ev = threading.Event()
    _SRC_EVENTS[tag] = _ev
    try:
        return _src_load(tag)
    finally:
        _ev.set()


def _src_load(tag):
    name = _SRC_FILES.get(tag)
    if not name:
        return ''
    path = _src_cache_path(name)
    try:
        if time.time() - os.path.getmtime(path) < _SRC_CACHE_TTL:
            with open(path, 'r', encoding='utf-8', errors='replace') as fp:
                txt = fp.read()
            if len(txt) > 1000 and 'def ' in txt:
                _POOL[tag] = txt
                return txt
    except Exception:
        pass
    for base in _SRC_BASE:
        try:
            u = '%s%s.py?%s' % (base, name, _SRC_Q)
            req = urllib.request.Request(u, headers={'User-Agent': 'okhttp/4.12.0'})
            txt = urllib.request.urlopen(req, timeout=8).read().decode('utf-8', 'replace')
            if len(txt) > 1000 and 'def ' in txt:
                _POOL[tag] = txt
                try:
                    os.makedirs(_SRC_CACHE_DIR, exist_ok=True)
                    tmp = path + '.tmp'
                    with open(tmp, 'w', encoding='utf-8') as fp:
                        fp.write(txt)
                    os.replace(tmp, path)
                except Exception:
                    pass
                return txt
        except Exception:
            continue
    return ''


def _preload_all(wait=0.0):
    """并发预热四个平台的子脚本：首页/搜索在跑的时候，详情要用的脚本已经在下载了。"""
    ths = []
    # MINO 不在搜索平台里，但它是 4K 线的兜底，趁搜索时先在后台把源文件拉好
    for t in _TAGS + ('mn',):
        if t in _POOL:
            continue
        th = threading.Thread(target=lambda _t=t: _obj(_t), daemon=True)
        th.start()
        ths.append(th)
    if wait and ths:
        end = time.time() + float(wait)
        for th in ths:
            left = end - time.time()
            if left <= 0:
                break
            th.join(left)


_MN_PC = {}


def _mn_key(s):
    return re.sub(r'[\s\u200b-\u200f\ufeff·.\-_:：]+', '', str(s or '')).lower()


def _mn_resolve(name, ep):
    o = _obj('mn')
    if not o:
        return {}
    n0 = _mn_key(name)
    r = o.searchContent(name) or {}
    lst = [x for x in (r.get('list') or []) if _mn_key(x.get('vod_name')) == n0]
    if not lst:
        lst = [x for x in (r.get('list') or []) if n0 and n0 in _mn_key(x.get('vod_name'))]
    for it in lst[:3]:
        d = o.detailContent([it.get('vod_id')]) or {}
        v = (d.get('list') or [{}])[0]
        fs = str(v.get('vod_play_from') or '').split('$$$')
        us = str(v.get('vod_play_url') or '').split('$$$')
        order = [i for i, f in enumerate(fs) if '蓝光4K' in f]
        order += [i for i, f in enumerate(fs) if '4K' in f and '蓝光4K' not in f]
        for i in order:
            eps = [x for x in us[i].split('#') if x]
            if len(eps) < ep:
                continue
            pid = eps[ep - 1].split('$', 1)[-1]
            pr = o.playerContent(fs[i], pid, True) or {}
            u = str(pr.get('url') or '')
            if u.startswith('http'):
                return {'parse': 0, 'url': u,
                        'header': pr.get('header') or {'User-Agent': 'okhttp/4.12.0'}}
    return {}


def _mn_play(name, ep):
    """MINO 兜底：同名剧第 ep 集的 4K 直链，最多等 8 秒"""
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if not name or ep <= 0:
        return {}
    k = (str(name), ep)
    if k in _MN_PC:
        return _MN_PC[k]
    box = {}

    def _w():
        try:
            box.update(_mn_resolve(str(name), ep))
        except Exception:
            pass

    try:
        th = threading.Thread(target=_w, daemon=True)
        th.start()
        th.join(12)
    except Exception:
        pass
    _MN_PC[k] = box
    return box


def _obj(tag):
    """按平台懒加载：各自独立命名空间，互不污染"""
    if tag in _OBJ:
        if _OBJ.get(tag) is None:
            # 另一个线程正在加载：等它，别重复加载（否则会重复注册设备）
            ev0 = _OBJ_EVENTS.get(tag)
            if ev0 is not None and not ev0.is_set():
                ev0.wait(30)
                return _OBJ.get(tag)
            # 上一次加载失败（网络/超时）不能永久判死，冷却 8 秒后允许重试
            if time.time() - _OBJ_FAIL.get(tag, 0) < 8:
                return None
            _OBJ.pop(tag, None)
            _OBJ_EVENTS.pop(tag, None)
        else:
            ev = _OBJ_EVENTS.get(tag)
            if ev is not None:
                ev.wait(30)
            return _OBJ.get(tag)
    _OBJ[tag] = None
    _ev = threading.Event()
    _OBJ_EVENTS[tag] = _ev
    try:
        return _obj_load(tag)
    finally:
        if _OBJ.get(tag) is None:
            _OBJ_FAIL[tag] = time.time()
        _ev.set()


def _obj_load(tag):
    src = _src(tag)
    if not src:
        return None
    try:
        try:
            import base.spider  # noqa: F401
        except Exception:
            import types as _tp
            if 'base.spider' not in sys.modules:
                class _BS(object):
                    def __init__(self, *a, **k):
                        pass
                    def init(self, *a, **k):
                        pass
                _bm = _tp.ModuleType('base')
                _sm = _tp.ModuleType('base.spider')
                _sm.Spider, _sm.BaseSpider = _BS, _BS
                _bm.spider = _sm
                sys.modules.setdefault('base', _bm)
                sys.modules.setdefault('base.spider', _sm)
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


_TAG_CODE = {'tx': '1', 'iq': '2', 'yk': '3', 'mg': '4', 'jm': '5'}
_ID_SEPS = ('|', '@@', '@', '~~', '~', ':', '-')


def _code_tid(tag, index):
    """分类号做成纯数字（101/102…），壳不会改写，也不会和 | 分隔符打架。"""
    return _TAG_CODE.get(tag, '9') + '%02d' % int(index)


def _split_code(tid):
    s = str(tid or '')
    if s.isdigit() and 3 <= len(s) <= 4:
        head, tail = s[:1], int(s[1:])
        for tag, code in _TAG_CODE.items():
            if code == head and tail > 0:
                return tag, tail
    return None, 0


def _split(tag_id):
    """把「平台|分类」拆开；有的壳会吞掉分隔符，所以再按平台名前缀兜一层。"""
    s = str(tag_id or '')
    for sep in _ID_SEPS:
        if sep in s:
            t, rest = s.split(sep, 1)
            if t in _TAGS:
                return t, rest
    for t in _TAGS:
        if s == t:
            return t, ''
        if s.startswith(t) and len(s) > len(t) and not s[len(t)].isdigit():
            return t, s[len(t):]
    return '', s


def _dedup_play(it):
    """线路去重：同一播放源（选集串一致）只留一条；集数残缺的坏线和不挂网盘线。
    只删重复线，不拿某条线的地址去顶替别的线，各线照旧播自家的源。"""
    if not isinstance(it, dict):
        return it
    frs = str(it.get('vod_play_from') or '')
    urs = str(it.get('vod_play_url') or '')
    if not frs or not urs:
        return it
    import hashlib as _hh
    pan = ('夸克', '觅盘', '趣盘', '双星', '八零', '网盘', 'UC', '百度', '115', '迅雷', '阿里')
    pairs = []
    for a, b in zip(frs.split('$$$'), urs.split('$$$')):
        if not a or not b:
            continue
        if any(k in a for k in pan):
            continue
        items = [x for x in str(b).split('#') if x]
        if not items:
            continue
        pairs.append((a, b, items))
    if not pairs:
        return it
    top = max(len(items) for _, _, items in pairs)
    out, seen = [], set()
    for a, b, items in pairs:
        key = _hh.md5(('|'.join(x.split('$')[-1] for x in items)).encode()).hexdigest()
        if key in seen:
            continue
        # 集数明显残缺（不足最多那条的三分之一）的坏线不挂，点了也只能播一两集
        if top >= 10 and len(items) * 3 < top:
            continue
        seen.add(key)
        out.append((a, b))
    if out:
        it['vod_play_from'] = '$$$'.join(a for a, _ in out)
        it['vod_play_url'] = '$$$'.join(b for _, b in out)
    return it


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
        try:
            _preload_all()
        except Exception:
            pass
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
        home = [x for x in self._tags if x in _HOME_TAGS] or self._tags
        for t in home:
            o = _obj(t)
            if not o:
                continue
            try:
                r = o.homeContent(filter) or {}
            except Exception:
                continue
            for index, c in enumerate(r.get('class') or [], 1):
                try:
                    c2 = dict(c)
                    # 纯数字分类号：有的壳会把 | 当分隔符吃掉，数字怎么都不会被改
                    c2['type_id'] = _code_tid(t, index)
                    c2['type_name'] = '%s·%s' % (_NAMES.get(t, t), c.get('type_name'))
                    out.append(c2)
                except Exception:
                    pass
        vids, t0 = [], home[0]
        for cand in home + [x for x in self._tags if x not in home]:
            o0 = _obj(cand)
            if not o0:
                continue
            try:
                vids = (o0.homeContent(filter) or {}).get('list') or []
            except Exception:
                vids = []
            if vids:
                t0 = cand
                break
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

    def _tid_at(self, tag, obj, index):
        """按 homeContent 里看到的顺序，把第 index 个分类的内层 type_id 取回来。"""
        cache = getattr(self, '_tid_list_cache', None)
        if cache is None:
            cache = self._tid_list_cache = {}
        if tag not in cache:
            tids = []
            try:
                cls = (obj.homeContent(False) or {}).get('class') or []
                tids = [str(c.get('type_id') or '') for c in cls]
            except Exception:
                tids = []
            cache[tag] = tids
        tids = cache[tag]
        if 1 <= int(index) <= len(tids):
            return tids[int(index) - 1]
        return ''

    def _default_tid(self, tag, obj):
        cache = getattr(self, '_default_tid_cache', None)
        if cache is None:
            cache = self._default_tid_cache = {}
        if tag in cache:
            return cache[tag]
        tid = ''
        try:
            cls = (obj.homeContent(False) or {}).get('class') or []
            if cls:
                tid = str(cls[0].get('type_id') or '')
        except Exception:
            tid = ''
        cache[tag] = tid
        return tid

    def categoryContent(self, tid, pg, filter, extend=''):
        tag, rest = _split(tid)
        index = 0
        if not tag:
            code_tag, code_index = _split_code(tid)
            if code_tag:
                tag, index, rest = code_tag, code_index, ''
        if not tag:
            tag, rest = self._tags[0], str(tid)
        o = _obj(tag) or self._first()[1]
        if o and index:
            rest = self._tid_at(tag, o, index) or rest
        if not o:
            return {'list': [], 'page': int(pg or 1), 'pagecount': 1, 'limit': 20, 'total': 0}
        try:
            r = o.categoryContent(rest, pg, filter, extend)
        except Exception:
            r = {}
        r = r if isinstance(r, dict) else {}
        if not (r.get('list') or []) and str(pg or '1') == '1':
            # 分类号被壳改坏（吞分隔符/丢后缀）时，退回该平台第一个分类，别让分区直接空白
            fallback = self._default_tid(tag, o)
            if fallback and fallback != str(rest):
                try:
                    r2 = o.categoryContent(fallback, pg, filter, extend)
                except Exception:
                    r2 = {}
                if isinstance(r2, dict) and (r2.get('list') or []):
                    r = r2
        for it in (r.get('list') or []):
            try:
                if not str(it.get('vod_id') or '').startswith(tag + '|'):
                    it['vod_id'] = '%s|%s' % (tag, it.get('vod_id'))
            except Exception:
                pass
        return r

    def searchContent(self, key, quick=False, pg='1'):
        first_page = str(pg or '1') == '1'
        try:
            _preload_all(wait=6.0)
        except Exception:
            pass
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
        try:
            # 每个平台各预热一条（前三条覆盖最常见的选择），用户点进去时详情已在本地
            _warm_targets, _tag_cnt = [], {}
            for _it in out[:4]:
                _vid = str(_it.get('vod_id') or '')
                _tg = _vid.split('|', 1)[0]
                if not _vid:
                    continue
                if _tag_cnt.get(_tg, 0) >= 2:   # 同平台最多预热两条，避免并发打爆接口
                    continue
                _tag_cnt[_tg] = _tag_cnt.get(_tg, 0) + 1
                _warm_targets.append(_vid)
                if len(_warm_targets) >= 3:
                    break
            for _warm in _warm_targets:
                with _WARM_LOCK:
                    _need = _warm not in _WARMING
                    if _need:
                        _WARMING.add(_warm)
                if not _need:
                    continue

                def _warm_detail(_vid=_warm):
                    try:
                        self.detailContent([_vid])
                    except Exception:
                        pass
                    finally:
                        with _WARM_LOCK:
                            _WARMING.discard(_vid)

                threading.Thread(target=_warm_detail, daemon=True).start()
        except Exception:
            pass
        return {'list': out, 'page': int(pg) if str(pg).isdigit() else 1,
                'pagecount': 1, 'limit': 30, 'total': len(out)}

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        if '%' in str(raw):
            raw = urllib.parse.unquote(str(raw))   # 有的壳会把 & = 编码进 id
        tag, rest = _split(raw)
        _hit = _detail_cache_get(raw)
        if _hit is not None:
            try:
                for _one in (_hit.get('list') or []):
                    _dedup_play(_one)
            except Exception:
                pass
            # 详情走缓存时也要把集号映射补上，否则播放阶段认不出是第几集
            try:
                if tag == 'tx':
                    _dm_album_note((_hit.get('list') or [{}])[0].get('vod_name'), rest)
                _it = (_hit.get('list') or [{}])[0]
                if _it:
                    _dm_note_eps(tag, _it.get('vod_name'), _it.get('vod_play_url'))
            except Exception:
                pass
            return _hit
        if not tag:
            # 首页推荐等场景可能给的是裸 id：默认按第一个平台解析
            tag, rest = self._tags[0], str(raw)
        try:
            _preload_all(wait=4.0)
        except Exception:
            pass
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
                try:
                    if tag == 'tx':
                        _dm_album_note(it.get('vod_name'), rest)
                    else:
                        _dm_warm(it.get('vod_name'))
                    _dm_note_eps(tag, it.get('vod_name'), it.get('vod_play_url'))
                except Exception:
                    pass
                # 腾讯详情只剔掉预告/花絮/片花/特辑/彩蛋/陪看/小剧场/MV 等非正片，
                # 集名和集号全部沿用片源自带的，不自己编、不重排、不并线
                if tag == 'tx':
                    try:
                        _JW = ('预告', '花絮', '片花', '特辑', '彩蛋', '先导', '幕后', '采访',
                               '未播', '抢先看', '陪看', '小剧场', '番外', '名场面', '发布会',
                               '彩排', '杀青', '直播回放', '见面会', '纯享', '解说',
                               'MV', '片头曲', '片尾曲', '主题曲', '插曲', 'OST', '推广曲',
                               '音乐特辑', '群像')
                        _f0 = str(it.get('vod_play_from') or '')
                        _u0 = str(it.get('vod_play_url') or '')
                        if _f0 and _u0:
                            _nf, _nu = [], []
                            for _a2, _b2 in zip(_f0.split('$$$'), _u0.split('$$$')):
                                _e = [x for x in _b2.split('#') if x]
                                _k = [x for x in _e if not any(w in x.split('$')[0] for w in _JW)]
                                _nf.append(_a2)
                                _nu.append('#'.join(_k if _k else _e))
                            # 所有线路集数对齐：以集数最多的那条为准，其余线路共用同一套集，
                            # 免得「真蓝光4K」这类线集数比主线少一截
                            if _nu:
                                # 以「真蓝光4K」这条线为基准，全线跟它集数对齐；
                                # 没有这条线时退回集数最多的那条
                                _bi = -1
                                for _ii, _fn in enumerate(_nf):
                                    if '真蓝光4K' in str(_fn):
                                        _bi = _ii
                                        break
                                if _bi < 0:
                                    _cnt = [len([x for x in _u.split('#') if x]) for _u in _nu]
                                    _bi = _cnt.index(max(_cnt)) if _cnt and max(_cnt) > 0 else -1
                                if _bi >= 0:
                                    # 集数按真蓝光4K 对齐，但每条线仍旧播自己的源，
                                    # 不拿基准线的地址去顶替别人的
                                    _want = len([x for x in _nu[_bi].split('#') if x])
                                    _out = []
                                    for _u in _nu:
                                        _it0 = [x for x in _u.split('#') if x]
                                        if not _it0:
                                            _out.append(_u)
                                            continue
                                        while len(_it0) < _want:
                                            _it0.append(_it0[-1])
                                        _out.append('#'.join(_it0[:_want]))
                                    _nu = _out
                            it['vod_play_from'] = '$$$'.join(_nf)
                            it['vod_play_url'] = '$$$'.join(_nu)
                    except Exception:
                        pass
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
        try:
            for _one in ((r or {}).get('list') or []):
                _dedup_play(_one)
        except Exception:
            pass
        try:
            _detail_cache_put(raw, r)
        except Exception:
            pass
        # 云盘加密链接兜底：线路只给 lvdou+ / baidu.con 这类串时，解成真直链再播
        try:
            _cu = str((r or {}).get('url') or '').strip()
            if _cu and _k4_needs(_cu) and not str((r or {}).get('parse')) == '0':
                _k4u = _k4_resolve(_cu)
                if _k4u:
                    r['url'] = _k4u
                    r['parse'] = 0
                    r['jx'] = 0
                    r['header'] = {'User-Agent': 'Mozilla/5.0'}
        except Exception:
            pass
        return r

    def playerContent(self, flag, id, vipFlags=None):
        if '%' in str(id):
            id = urllib.parse.unquote(str(id))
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
        if not isinstance(r, dict):
            return {'parse': 0, 'url': '', 'header': {}}
        try:
            _p = str(rest).split('|')
            _nm = _p[1] if len(_p) > 2 else ''
            _ep = int(_p[2]) if len(_p) > 2 and str(_p[2]).isdigit() else 0
            if not _nm or not _ep:
                if not _DM_NAME:
                    _dm_map_load()
                _nm = _nm or _DM_NAME.get(tag, '')
                _ep = _ep or _DM_EPMAP.get((tag, str(rest)), 0)
                if not _ep:
                    _cs = [str(rest)]
                    if '|' in str(rest):
                        _cs.append(str(rest).split('|', 1)[1])
                        _cs.append(str(rest).split('|')[-1])
                    for _c in _cs:
                        _ep = _DM_EPMAP.get((tag, _c), 0)
                        if _ep:
                            break
            if _nm and _ep:
                _u = _dm_url(_nm, _ep, tag)
                if _u:
                    r['danmaku'] = [{'name': '四大平台弹幕', 'url': _u}]
                    r['danmu'] = _u
                    r['danmaku_url'] = _u
                    _dm_push(_u)
        except Exception:
            pass
        # 蓝光4K【推荐】/芒果TV·4K 这类线：原平台只丢个平台网页地址、或者根本播不出来，
        # 就用 MINO 同名剧同集的 EOS 4K 直链顶上。线路名不变，能出真直链的不碰。
        try:
            if re.search(r'4K|蓝光', str(flag or '')):
                _u0 = str((r or {}).get('url') or '').strip()
                _ok = bool(_u0) and (str((r or {}).get('parse')) == '0' or not re.search(
                    r'(v\.qq\.com|iqiyi\.com|youku\.com|mgtv\.com|bilibili\.com)/', _u0))
                if not _ok:
                    _L = locals()
                    _r2 = _mn_play(_L.get('_nm') or '', _L.get('_ep') or 0)
                    if _r2.get('url'):
                        _dm_keep = dict((k, r[k]) for k in ('danmaku', 'danmu', 'danmaku_url') if isinstance(r, dict) and r.get(k))
                        r = dict(_r2)
                        r.update(_dm_keep)
        except Exception:
            pass
        return r
