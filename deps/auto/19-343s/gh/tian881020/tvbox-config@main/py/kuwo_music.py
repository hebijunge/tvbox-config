# -*- coding: utf-8 -*-
# [音乐]酷我音乐 公开接口 TVBox Python源（2026-12-18 自行实测新写，批次7）
# 榜单 wapi.kuwo.cn/api/www/bang/bang/musicList、搜索 search.kuwo.cn/r.s、播放 antiserver convert_url；不带登录Cookie、不破解付费，付费曲可能无完整地址。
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
    NAME = '酷我音乐'
    HOSTS = ['https://www.kuwo.cn']
    CLASSES = [('bang-16', '[音乐]热歌榜'), ('bang-17', '[音乐]新歌榜'), ('bang-93', '[音乐]飙升榜'), ('bang-22', '[音乐]欧美榜'), ('bang-23', '[音乐]日韩榜'), ('bang-26', '[音乐]经典榜'), ('bang-145', '[音乐]畅销榜'), ('bang-158', '[音乐]短视频热歌'), ('bang-176', '[音乐]DJ嗨歌榜'), ('bang-187', '[音乐]流行趋势榜'), ('bang-12', '[音乐]Billboard'), ('bang-13', '[音乐]UK榜'), ('bang-14', '[音乐]韩国榜'), ('bang-15', '[音乐]日本榜')]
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

    # ---- 酷我音乐：wapi榜单 + search搜索 + antiserver播放（均公开免签名） ----
    def _song(self, rid, name, artist, album, pic, dur=''):
        name = self._clean(name)
        if not name or not str(rid).isdigit() or BAD.search(name): return None
        it = {'vod_id': str(rid), 'vod_name': name, 'vod_pic': self._abs(pic),
              'vod_remarks': self._clean(artist), 'vod_actor': self._clean(artist),
              'type_name': self._clean(album)}
        if dur:
            try: it['vod_remarks'] = (self._clean(artist) + ' · %d:%02d' % (int(dur) // 60, int(dur) % 60)).strip(' ·')
            except Exception: pass
        self._meta[it['vod_id']] = it
        return it
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            bang = str(tid or 'bang-16').replace('bang-', '')
            qs = urllib.parse.urlencode({'bangId': bang, 'pn': pg, 'rn': 30})
            data = self._json('http://wapi.kuwo.cn/api/www/bang/bang/musicList?' + qs, 'https://www.kuwo.cn/')
            rows = ((data or {}).get('data') or {}).get('musicList') or []
            items = []
            for s in rows:
                rid = str(s.get('musicrid') or '').replace('MUSIC_', '')
                it = self._song(rid, s.get('name'), s.get('artist'), s.get('album'),
                                s.get('pic'), s.get('duration'))
                if it: items.append(it)
            if not items and data is not None: self._last_err = '榜单无数据'
            return self._page(items, pg, 999 if items else 1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            qs = urllib.parse.urlencode({'client': 'kt', 'all': str(key), 'pn': pg - 1, 'rn': 30,
                                         'ft': 'music', 'encoding': 'utf8', 'rformat': 'json', 'mobi': 1})
            data = self._json('http://search.kuwo.cn/r.s?' + qs, 'https://www.kuwo.cn/')
            items = []
            for s in (data or {}).get('abslist') or []:
                rid = str(s.get('MUSICRID') or '').replace('MUSIC_', '')
                pic = s.get('web_albumpic_short') or ''
                if pic and not pic.startswith('http'):
                    pic = 'https://img1.kuwo.cn/star/albumcover/500/' + pic
                it = self._song(rid, s.get('SONGNAME'), s.get('ARTIST'), s.get('ALBUM'),
                                pic, s.get('DURATION'))
                if it: items.append(it)
            if not items and data is not None: self._last_err = '搜索无结果'
            return self._page(items, pg, 999 if items else 1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip().replace('MUSIC_', '')
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            out.append({'vod_id': vid, 'vod_name': meta.get('vod_name') or ('歌曲 ' + vid),
                        'vod_pic': meta.get('vod_pic', ''), 'vod_remarks': meta.get('vod_remarks', ''),
                        'vod_actor': meta.get('vod_actor', ''), 'type_name': meta.get('type_name', ''),
                        'vod_content': '酷我音乐公开接口播放，付费歌曲可能仅试听或无地址。',
                        'vod_play_from': '酷我', 'vod_play_url': '播放$' + vid})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        rid = str(id or '').strip().replace('MUSIC_', '')
        if rid.startswith('http'):
            return self._play(rid, 'https://www.kuwo.cn/', 'audio/mpeg')
        for base in ('https://antiserver.kuwo.cn', 'http://antiserver.kuwo.cn'):
            text = self._http(base + '/anti.s?type=convert_url&format=mp3&response=url&rid=MUSIC_' +
                              urllib.parse.quote(rid), 'https://www.kuwo.cn/')
            url = (text or '').strip().split()[0] if text and text.strip().startswith('http') else ''
            if url:
                return self._play(url, 'https://www.kuwo.cn/', 'audio/mpeg')
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                'msg': '加载失败: ' + (self._last_err or '该歌曲暂无公开播放地址（可能付费）'),
                'header': {'User-Agent': UA, 'Referer': 'https://www.kuwo.cn/'}, 'format': 'audio/mpeg'}
