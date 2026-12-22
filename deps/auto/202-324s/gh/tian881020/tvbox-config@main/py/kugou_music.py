# -*- coding: utf-8 -*-
# [音乐]酷狗音乐 公开接口 TVBox Python源（2026-12-18 自行实测新写，批次7）
# 榜单/搜索/歌手 mobilecdn /api/v3/...、播放 m.kugou.com getSongInfo；不破解付费，付费曲无地址时明确提示。
# 骨架：单文件 class Spider(base.spider) 五接口+契约方法、三重import fallback+urllib fallback、
# 首页base64+zlib快照秒开+后台刷新、Redmi Turbo 3移动UA、单请求5s/总12s、
# 失败显示「加载失败:原因」不空白不缓存失败。只用免费公开接口，不登录不付费不破解会员。
import sys, re, json, time, gzip, zlib, base64, threading
import html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage|伦理片|情色|擦边', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    NAME = '酷狗音乐'
    HOSTS = ['https://www.kugou.com']
    CLASSES = [('rank-8888', '[音乐]TOP500'), ('rank-6666', '[音乐]飙升榜'), ('rank-74534', '[音乐]新歌榜'), ('rank-31308', '[音乐]内地榜'), ('rank-31310', '[音乐]欧美榜'), ('rank-31311', '[音乐]韩国榜'), ('rank-31312', '[音乐]日本榜'), ('rank-33165', '[音乐]粤语金曲榜'), ('rank-51341', '[音乐]民谣榜'), ('rank-24971', '[音乐]DJ热歌榜'), ('rank-82831', '[音乐]网络热歌榜'), ('rank-59896', '[音乐]摇滚榜'), ('ac-1-1', '[音乐]华语男歌手'), ('ac-1-2', '[音乐]华语女歌手'), ('ac-1-3', '[音乐]华语组合'), ('ac-2-1', '[音乐]欧美男歌手'), ('ac-3-1', '[音乐]日韩男歌手')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._meta = {}; self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)): extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext) if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception: pass
    # ---- 通用 ----
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def _begin(self):
        self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _unwrap(self, text):
        t = (text or '').strip()
        if t.startswith('"') and t.endswith('"'):
            try:
                u = json.loads(t)
                if isinstance(u, str): return u
            except Exception: pass
        return text
    def _http(self, url, referer=None, headers=None):
        """GET文本：base.fetch -> requests -> urllib 三级fallback，单请求<=5s。"""
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        errs = []
        # 1) 宿主 base.fetch
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch):
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    return self._unwrap(text)
                errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 2) requests（若环境有）
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
                if r.status_code < 400 and r.text:
                    return self._unwrap(r.text)
                errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 3) urllib fallback
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    return self._unwrap(raw.decode('utf-8', 'ignore'))
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _json(self, url, referer=None, headers=None):
        text = self._http(url, referer, headers)
        if not text: return None
        try:
            data = json.loads(text)
            return data if isinstance(data, (dict, list)) else None
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=None):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return (base or self.host) + url
        return url
    def homeContent(self, filter=None):
        try:
            threading.Thread(target=lambda: type(self)().homeVideoContent(), daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        self._begin()
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': [self._fail()]}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0): return True
                if head[:4] in (b'OggS', b'\x1aE\xdf\xa3') or head[4:8] == b'ftyp': return True
                return any(k in ct for k in ('video', 'audio', 'mpegurl', 'octet-stream'))
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip()
        path = url.lower().split('?')[0]
        if url.startswith('http'):
            if self._probe_media(url, header):
                if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
                elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer, 'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # ---- 酷狗音乐：mobilecdn榜单/搜索/歌手 + m.kugou播放（公开接口） ----
    CDN = ['http://mobilecdnbj.kugou.com', 'http://mobilecdn.kugou.com']
    def _cdn(self, path):
        for base in self.CDN:
            data = self._json(base + path, 'https://www.kugou.com/')
            if data: return data
        return None
    def _song(self, row):
        h = str(row.get('hash') or row.get('FileHash') or '')
        name = self._clean(row.get('songname') or row.get('SongName') or row.get('filename'))
        if not h or not name or BAD.search(name): return None
        artist = self._clean(row.get('author_name') or row.get('singername') or row.get('SingerName'))
        if not artist and row.get('authors'):
            artist = self._clean(row['authors'][0].get('author_name'))
        pic = str(row.get('imgurl') or row.get('album_img') or '').replace('{size}', '400')
        if not pic and row.get('authors'):
            pic = str(row['authors'][0].get('sizable_avatar') or '').replace('{size}', '400')
        it = {'vod_id': h, 'vod_name': name, 'vod_pic': self._abs(pic),
              'vod_remarks': artist, 'vod_actor': artist}
        self._meta[h] = it
        return it
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'rank-8888')
            if tid.startswith('ac-'):
                _, typ, sex = tid.split('-')
                qs = urllib.parse.urlencode({'plat': 0, 'version': 9108, 'type': typ,
                                             'sextype': sex, 'musician': 0, 'page': pg, 'pagesize': 30})
                data = self._cdn('/api/v3/singer/list?' + qs)
                items = []
                for a in ((data or {}).get('data') or {}).get('info') or []:
                    sid = str(a.get('singerid') or '')
                    name = self._clean(a.get('singername'))
                    if not sid or not name: continue
                    it = {'vod_id': 'singer:' + sid, 'vod_name': name,
                          'vod_pic': self._abs(str(a.get('imgurl') or '').replace('{size}', '400')),
                          'vod_remarks': '歌手'}
                    self._meta[it['vod_id']] = it; items.append(it)
                if not items and data is not None: self._last_err = '歌手列表无数据'
                return self._page(items, pg, 999 if items else 1)
            rank = tid.replace('rank-', '')
            qs = urllib.parse.urlencode({'rankid': rank, 'page': pg, 'pagesize': 30,
                                         'plat': 0, 'version': 9108})
            data = self._cdn('/api/v3/rank/song?' + qs)
            rows = ((data or {}).get('data') or {}).get('info') or []
            items = [self._song(r) for r in rows]
            if not [i for i in items if i] and data is not None: self._last_err = '榜单无数据'
            return self._page(items[:60], pg, 999)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            qs = urllib.parse.urlencode({'keyword': str(key), 'page': pg, 'pagesize': 30,
                                         'plat': 0, 'version': 9108})
            data = self._cdn('/api/v3/search/song?' + qs)
            rows = ((data or {}).get('data') or {}).get('info') or []
            items = [self._song(r) for r in rows]
            if not [i for i in items if i] and data is not None: self._last_err = '搜索无结果'
            return self._page(items, pg, 999 if items else 1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            if vid.startswith('singer:'):
                sid = vid.split(':', 1)[1]
                qs = urllib.parse.urlencode({'singerid': sid, 'page': 1, 'pagesize': 50,
                                             'plat': 0, 'version': 9108})
                data = self._cdn('/api/v3/singer/song?' + qs)
                rows = ((data or {}).get('data') or {}).get('info') or []
                eps = []
                for r in rows:
                    it = self._song(r)
                    if it: eps.append(self._ep(it['vod_name']) + '$' + it['vod_id'])
                if not eps: eps = ['加载失败$' + vid]
                out.append({'vod_id': vid, 'vod_name': meta.get('vod_name') or '歌手',
                            'vod_pic': meta.get('vod_pic', ''), 'vod_remarks': '歌手歌曲',
                            'vod_content': '', 'vod_play_from': '酷狗', 'vod_play_url': '#'.join(eps)})
                continue
            out.append({'vod_id': vid, 'vod_name': meta.get('vod_name') or ('歌曲 ' + vid[:8]),
                        'vod_pic': meta.get('vod_pic', ''), 'vod_remarks': meta.get('vod_remarks', ''),
                        'vod_actor': meta.get('vod_actor', ''),
                        'vod_content': '酷狗音乐公开接口播放，付费歌曲可能无地址。',
                        'vod_play_from': '酷狗', 'vod_play_url': '播放$' + vid})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        h = str(id or '').strip()
        if h.startswith('http'):
            return self._play(h, 'https://m.kugou.com/', 'audio/mpeg')
        data = self._json('https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash=' +
                          urllib.parse.quote(h), 'https://m.kugou.com/')
        url = str((data or {}).get('url') or '')
        if url.startswith('http'):
            return self._play(url, 'https://m.kugou.com/', 'audio/mpeg')
        err = str((data or {}).get('error') or '')
        why = '该歌曲需要付费/会员，公开接口无地址' if re.search(r'付费|购买|会员', err) else (self._last_err or '暂无公开播放地址')
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'msg': '加载失败: ' + why,
                'header': {'User-Agent': UA, 'Referer': 'https://m.kugou.com/'}, 'format': 'audio/mpeg'}
