# coding=utf-8
"""极影·直连版 —— 不经过 easy.json / 极影.js，直接连苹果CMS 站点采集接口

用的接口是苹果CMS V10 标准的 /api.php/provide/vod/：
    ?ac=list          分类 + 列表
    ?ac=videolist     带播放地址的列表/分类/搜索
    ?ac=detail        详情（含直链）
这条接口和极影.js 用的 /api.php/app/ 是同一台服务器上的两套 API，
提供方就算改了 JS 外壳或 easy.json 的 ext，这里也不受影响。

播放地址本身是"猫盘解析"（maopan）吐出的网盘直链，落在移动云 EOS 上，
py 里对直链做探活，坏了自动回详情换新地址。

自修复：
1. 域名候选自动探活（cmsyunN / cms / api 系列 + 落盘的上次可用域名），
   探到能出分类就切换并记住，不依赖 GitHub。
2. 双 API 模式：provide/vod 不通时自动退回 /api.php/app/（极影.js 那套）。
3. 直链失效回详情刷新。
4. 兜底分类，域名全挂也不出空白页。

extend：{"host": "http://域名"} 或 host=http://域名
"""

import json
import os
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request

HOST_DEFAULT = 'http://cmsyun2.qijiyun.vip'
UA_API = 'okhttp/3.12.11'
UA_WEB = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36')
VIDEO_RE = re.compile(r'\.(m3u8|mp4|flv|avi|mkv|rm|wmv|mpg)(\?|$)', re.I)
BAN_WORDS = ('伦理', '情色', '福利', 'q群', 'Q群', '正式版', '烈火鸟', '狮子心')
FALLBACK_CLASS = [('21', '剧集'), ('20', '电影'), ('1', '国漫')]
SKIP_PIC_HOSTS = ('img.wmdb.tv',)

_STATE_FILE = None
_STATE_LOCK = threading.RLock()


def _state_path():
    global _STATE_FILE
    if _STATE_FILE:
        return _STATE_FILE
    name = 'jiying_direct_state.json'
    for d in (tempfile.gettempdir(), os.getcwd(), os.path.expanduser('~')):
        try:
            p = os.path.join(d, name)
            if os.access(d, os.W_OK):
                _STATE_FILE = p
                return p
        except Exception:
            continue
    _STATE_FILE = ''
    return ''


def _load_state():
    try:
        p = _state_path()
        if not p or not os.path.exists(p):
            return {}
        with open(p, 'r', encoding='utf-8') as f:
            o = json.load(f)
        return o if isinstance(o, dict) else {}
    except Exception:
        return {}


def _save_state(st):
    try:
        p = _state_path()
        if not p:
            return
        with _STATE_LOCK:
            tmp = p + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(st, f, ensure_ascii=False)
            try:
                os.replace(tmp, p)
            except Exception:
                os.remove(tmp)
    except Exception:
        pass


def _clean(s):
    return str(s or '').replace('奇迹云', '').strip()


def _http(url, timeout=12, ua=UA_API):
    req = urllib.request.Request(url, headers={'User-Agent': ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _norm(base):
    b = str(base or '').strip()
    if not b.startswith('http'):
        return ''
    b = b.rstrip('/')
    for tail in ('/api.php/provide/vod', '/api.php/app'):
        if tail in b:
            b = b[:b.index(tail)]
            break
    return b


def _host_cands(extra=''):
    out = []
    if extra:
        out.append(extra)
    out.append(HOST_DEFAULT)
    st = _load_state()
    if st.get('host'):
        out.append(str(st['host']))
    for p in ('cmsyun%d', 'cms%d'):
        for i in range(1, 10):
            out.append('http://%s.qijiyun.vip' % (p % i))
    for n in ('cmsyun', 'cms', 'api', 'app'):
        out.append('http://%s.qijiyun.vip' % n)
    seen, res = set(), []
    for u in out:
        u = _norm(u)
        if not u or u in seen:
            continue
        seen.add(u)
        res.append(u)
    return res


def _probe(base, timeout=6):
    """探活：返回 ('provide'|'app'|'')，能出分类才算活"""
    b = _norm(base)
    if not b:
        return ''
    try:
        d = _http(b + '/api.php/provide/vod/?ac=list', timeout=timeout)
        o = json.loads(d.decode('utf-8', 'ignore'))
        if isinstance(o.get('class'), list) and o['class']:
            return 'provide'
        if isinstance(o.get('list'), list) and o['list']:
            return 'provide'
    except Exception:
        pass
    try:
        d = _http(b + '/api.php/app/nav?token=', timeout=timeout)
        o = json.loads(d.decode('utf-8', 'ignore'))
        if isinstance(o.get('list'), list) and o['list']:
            return 'app'
    except Exception:
        pass
    return ''


class Spider(object):

    MODE_PROVIDE = 'provide'
    MODE_APP = 'app'

    def __init__(self):
        self.base = HOST_DEFAULT
        self.mode = self.MODE_PROVIDE
        self._cache = {}
        self._url2pid = {}
        self._lock = threading.RLock()
        self._last_switch = 0

    # ------------------------------------------------------------ 初始化
    def init(self, extend=''):
        want = ''
        try:
            if isinstance(extend, dict):
                want = extend.get('host') or extend.get('api') or ''
            else:
                s = str(extend or '').strip()
                if s.startswith('{'):
                    o = json.loads(s)
                    want = o.get('host') or o.get('api') or ''
                else:
                    mm = re.search(r'host\s*=\s*(https?://[^\s&,;]+)', s)
                    want = mm.group(1) if mm else (s if s.startswith('http') else '')
        except Exception:
            want = ''
        st = _load_state()
        self.base = _norm(want) or _norm(st.get('host') or '') or HOST_DEFAULT
        self.mode = st.get('mode') if st.get('mode') in (self.MODE_PROVIDE, self.MODE_APP) else self.MODE_PROVIDE
        self._cache = {}
        self._url2pid = {}
        self._extra = _norm(want)

    # ------------------------------------------------------------ 切换
    def _switch(self):
        with self._lock:
            now = time.time()
            if now - self._last_switch < 5:
                return False
            self._last_switch = now
            end = now + 8
            for u in _host_cands(self._extra):
                if u == self.base:
                    continue
                if time.time() > end:
                    break
                mode = _probe(u)
                if mode:
                    self.base = u
                    self.mode = mode
                    _save_state({'host': u, 'mode': mode, 'ts': time.time()})
                    return True
            return False

    def _api(self, path_qs, timeout=12):
        """provide/vod 请求；失败切域名/切模式"""
        for attempt in range(3):
            url = self.base + ('/api.php/provide/vod/' if self.mode == self.MODE_PROVIDE
                               else '/api.php/app/') + path_qs
            try:
                o = json.loads(_http(url, timeout=timeout).decode('utf-8', 'ignore'))
                if isinstance(o, dict) and (o.get('list') is not None or o.get('class')
                                            or o.get('data') is not None):
                    return o
            except Exception:
                pass
            if attempt == 0:
                time.sleep(0.5)
                continue
            if not self._switch():
                break
        return {}

    # ------------------------------------------------------------ 首页
    def homeContent(self, filter=False):
        ck = 'nav:%s:%s' % (self.base, self.mode)
        hit = self._cache.get(ck)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        if self.mode == self.MODE_PROVIDE:
            o = self._api('?ac=list')
            arr = o.get('class') or []
        else:
            o = self._api('nav?token=')
            arr = o.get('list') or []
        classes = []
        for it in arr:
            name = _clean(it.get('type_name'))
            tid = str(it.get('type_id') or '')
            if not name or not tid or any(b in name for b in BAN_WORDS):
                continue
            classes.append({'type_id': tid, 'type_name': name})
        if not classes:
            classes = [{'type_id': t, 'type_name': n} for t, n in FALLBACK_CLASS]
        out = {'class': classes, 'filters': {}}
        if arr:
            self._cache[ck] = (time.time(), out)
        return out

    def _item(self, v):
        pic = v.get('vod_pic') or ''
        return {
            'vod_id': v.get('vod_id', ''),
            'vod_name': _clean(v.get('vod_name')),
            'vod_pic': '' if any(h in pic for h in SKIP_PIC_HOSTS) and not pic else pic,
            'vod_remarks': _clean(v.get('vod_remarks') or v.get('vod_state')),
        }

    def homeVideoContent(self):
        if self.mode == self.MODE_PROVIDE:
            o = self._api('?ac=videolist&pg=1')
            arr = o.get('list') or []
        else:
            o = self._api('index_video?token=')
            arr = []
            for grp in (o.get('list') or []):
                arr.extend(grp.get('vlist') or [])
        return {'list': [self._item(v) for v in arr]}

    # ------------------------------------------------------------ 分类
    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        ck = 'cat:%s:%s' % (tid, pg)
        hit = self._cache.get(ck)
        if hit and time.time() - hit[0] < 60:
            return hit[1]
        if self.mode == self.MODE_PROVIDE:
            o = self._api('?ac=videolist&t=%s&pg=%d' % (urllib.parse.quote(str(tid)), pg))
        else:
            o = self._api('video?tid=%s&page=%d' % (urllib.parse.quote(str(tid)), pg))
        arr = o.get('list') or []
        lst = [self._item(v) for v in arr]
        try:
            pcount = int(o.get('pagecount') or 0)
        except Exception:
            pcount = 0
        try:
            total = int(o.get('total') or 0)
        except Exception:
            total = 0
        pagecount = pcount if pcount > 0 else (pg + 1 if len(lst) >= 18 else pg)
        out = {'list': lst, 'page': pg, 'pagecount': pagecount,
               'limit': max(len(lst), 1), 'total': total or len(lst)}
        if lst:
            self._cache[ck] = (time.time(), out)
        return out

    # ------------------------------------------------------------ 详情
    def _detail_raw(self, pid):
        if self.mode == self.MODE_PROVIDE:
            o = self._api('?ac=detail&ids=%s' % urllib.parse.quote(str(pid)))
            arr = o.get('list') or []
            return arr[0] if arr else {}
        o = self._api('video_detail?id=%s' % urllib.parse.quote(str(pid)))
        d = o.get('data') if isinstance(o.get('data'), dict) else {}
        if d:
            d['vod_play_from'] = '$$$'.join(
                (x.get('code') or x.get('name') or '') for x in (d.get('vod_url_with_player') or []))
            d['vod_play_url'] = '$$$'.join(
                (x.get('url') or '') for x in (d.get('vod_url_with_player') or []))
        return d

    def detailContent(self, ids):
        if isinstance(ids, str):
            ids = [ids]
        if not ids:
            return {'list': []}
        pid = str(ids[0])
        ck = 'det:' + pid
        hit = self._cache.get(ck)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        d = self._detail_raw(pid)
        if not d:
            return {'list': []}
        pf = [_clean(x) for x in str(d.get('vod_play_from') or '').split('$$$') if x]
        pf = ['4K' if 'qijiyun4k' in x.lower() else x for x in pf]
        pu = str(d.get('vod_play_url') or '')
        vod = {
            'vod_id': d.get('vod_id') or pid,
            'vod_name': _clean(d.get('vod_name')),
            'vod_pic': d.get('vod_pic') or '',
            'type_name': _clean(d.get('type_name') or d.get('vod_class')),
            'vod_year': _clean(d.get('vod_year')),
            'vod_area': _clean(d.get('vod_area')),
            'vod_remarks': _clean(d.get('vod_remarks')),
            'vod_actor': _clean(d.get('vod_actor')),
            'vod_director': _clean(d.get('vod_director')),
            'vod_content': _clean(d.get('vod_content') or d.get('vod_blurb') or ''),
            'vod_play_from': '$$$'.join(pf),
            'vod_play_url': pu,
        }
        out = {'list': [vod]}
        self._cache[ck] = (time.time(), out)
        try:
            for seg in pu.split('$$$'):
                for ep in seg.split('#'):
                    u = ep.split('$', 1)[1] if '$' in ep else ep
                    if u.startswith('http'):
                        self._url2pid[u] = pid
        except Exception:
            pass
        return out

    # ------------------------------------------------------------ 搜索
    def searchContent(self, key, quick=False, pg='1'):
        key = str(key or '').strip()
        if not key:
            return {'list': []}
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        ck = 'srch:%s:%s' % (key, pg)
        hit = self._cache.get(ck)
        if hit and time.time() - hit[0] < 120:
            return hit[1]
        if self.mode == self.MODE_PROVIDE:
            o = self._api('?ac=videolist&wd=%s&pg=%d' % (urllib.parse.quote(key, safe=''), pg))
        else:
            o = self._api('search?text=%s&pg=%d' % (urllib.parse.quote(key, safe=''), pg))
        arr = o.get('list') or []
        if not arr and isinstance(o.get('data'), dict):
            arr = o['data'].get('list') or []
        out = {'list': [self._item(v) for v in arr]}
        if out['list']:
            self._cache[ck] = (time.time(), out)
        return out

    # ------------------------------------------------------------ 播放
    def _probe_media(self, url, timeout=6):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA_API, 'Range': 'bytes=0-2047'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                code = int(getattr(r, 'status', 200) or 200)
                head = r.read(2048)
            return 200 <= code < 400 and len(head) > 0
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url:
            return {'parse': 1, 'url': '', 'jx': '1'}
        if url.startswith('//'):
            url = 'http:' + url
        hdr = {'User-Agent': UA_API} if 'qijiyun' in url else {
            'User-Agent': UA_WEB, 'Referer': 'https://www.qijiyun.vip/'}
        if VIDEO_RE.search(url):
            if self._probe_media(url):
                return {'parse': 0, 'url': url, 'header': hdr}
            fresh = self._refresh(url)
            if fresh and self._probe_media(fresh):
                return {'parse': 0, 'url': fresh, 'header': hdr}
            return {'parse': 0, 'url': url, 'header': hdr}
        return {'parse': 1, 'url': url, 'jx': '1', 'header': {'User-Agent': UA_WEB}}

    def _refresh(self, dead):
        tail = dead.split('/')[-1].split('?')[0]
        pid = self._url2pid.get(dead, '')
        if not pid:
            for u, p in list(self._url2pid.items()):
                if u.split('/')[-1].split('?')[0] == tail:
                    pid = p
                    break
        if not pid:
            return ''
        try:
            d = self._detail_raw(pid)
            for seg in str(d.get('vod_play_url') or '').split('$$$'):
                for ep in seg.split('#'):
                    u = ep.split('$', 1)[1] if '$' in ep else ep
                    if u.startswith('http') and u.split('/')[-1].split('?')[0] == tail:
                        return u
        except Exception:
            pass
        return ''


if __name__ == '__main__':
    import sys
    sp = Spider()
    sp.init(sys.argv[1] if len(sys.argv) > 1 else '')
    print('base=%s mode=%s' % (sp.base, sp.mode))
    t = time.time()
    nav = sp.homeContent(True)
    print('nav %.2fs %d 类' % (time.time() - t, len(nav['class'])))
    for c in nav['class']:
        print('  ', c['type_id'], c['type_name'])
    t = time.time()
    hv = sp.homeVideoContent()
    print('home %.2fs %d 条' % (time.time() - t, len(hv['list'])))
    for c in nav['class'][:3]:
        r = sp.categoryContent(c['type_id'], '1', False, {})
        print('cat %-6s n=%-3d total=%s  %s' % (
            c['type_id'], len(r['list']), r.get('total'),
            r['list'][0]['vod_name'] if r['list'] else ''))
    if hv['list']:
        d = sp.detailContent([hv['list'][0]['vod_id']])['list'][0]
        print('detail:', d['vod_name'], '| from:', d['vod_play_from'])
        if d['vod_play_url']:
            ep = d['vod_play_url'].split('#')[0].split('$')[-1]
            print('  ep1:', ep[:90])
            print('  play:', sp.playerContent('4K', ep)['parse'], sp._probe_media(ep))
    s = sp.searchContent('仙逆', False)
    print('search %d 条' % len(s['list']))
    print('--- 自愈演练：换成不存在的域名 ---')
    sp.base = 'http://cmsyun9.qijiyun.vip'
    sp.mode = 'provide'
    t = time.time()
    n2 = sp.homeContent(False)
    print('恢复 base=%s mode=%s %.2fs 分类=%d' % (sp.base, sp.mode, time.time() - t, len(n2['class'])))
    print('落盘:', _load_state())
