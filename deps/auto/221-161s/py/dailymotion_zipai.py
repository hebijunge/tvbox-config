# -*- coding: utf-8 -*-
# Dailymotion 自拍/时尚视频 TVBox Python 源 (2026-12-16 实测新写, 公开 API)
# 结构: api.dailymotion.com/videos?search=<词>&fields=...&page=<页> (explicit=false, 过滤 allow_embed);
#   播放 www.dailymotion.com/player/metadata/video/<id> qualities.auto m3u8 签名现取不缓存。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存视频 id、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list、m3u8 门禁、header dict、localProxy 四项。

import sys, re, json, time, gzip, zlib, html as _html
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|偷拍|流出|色情|成人|裸|nude|naked|porn|erotic|sexy|bikini|lingerie|voyeur|leaked|loli|preteen|underage|schoolgirl|teen', re.I)
SNAPSHOT = [{'vod_id': 'x8nnofv', 'vod_name': 'Selfie+danse = selfie ballet', 'vod_pic': 'https://s2.dmcdn.net/v/VCt9x1e0Hj4aU3y14/x480', 'vod_remarks': '0:46', 'type_name': '自拍视频'}, {'vod_id': 'x37i4nt', 'vod_name': 'Selfie+danse = selfie ballet', 'vod_pic': 'https://s2.dmcdn.net/v/Ba3iP1gvN2ftwpkub/x480', 'vod_remarks': '0:46', 'type_name': '自拍视频'}, {'vod_id': 'x8wd136', 'vod_name': 'Selfie', 'vod_pic': 'https://s2.dmcdn.net/v/W4eR21gSJ_G19iZ85/x480', 'vod_remarks': '0:38', 'type_name': '自拍视频'}, {'vod_id': 'x7zhe57', 'vod_name': 'Selfie', 'vod_pic': 'https://s1.dmcdn.net/v/Sn-3R1gVcFtDRcVNr/x480', 'vod_remarks': '0:02', 'type_name': '自拍视频'}, {'vod_id': 'x32vq7y', 'vod_name': "'Selfie of a selfie' Prank", 'vod_pic': 'https://s1.dmcdn.net/v/B6SH-1gsV6e8I7Z2D/x480', 'vod_remarks': '2:36', 'type_name': '自拍视频'}, {'vod_id': 'x9de65q', 'vod_name': 'selfie', 'vod_pic': 'https://s2.dmcdn.net/v/XnmUk1gvbUeajD6nu/x480', 'vod_remarks': '0:17', 'type_name': '自拍视频'}, {'vod_id': 'x8eehei', 'vod_name': 'Selfie', 'vod_pic': 'https://s2.dmcdn.net/v/UHZsQ1gwk0fpMbclj/x480', 'vod_remarks': '1:27', 'type_name': '自拍视频'}, {'vod_id': 'x2wkzsk', 'vod_name': 'Selfie', 'vod_pic': 'https://s2.dmcdn.net/v/AU5eq1gwL68uM2g5m/x480', 'vod_remarks': '1:33', 'type_name': '自拍视频'}, {'vod_id': 'x82pcnu', 'vod_name': 'selfie', 'vod_pic': 'https://s2.dmcdn.net/v/T6cvQ1gvbUeE9xE8h/x480', 'vod_remarks': '0:08', 'type_name': '自拍视频'}, {'vod_id': 'x8vuy3e', 'vod_name': 'selfie', 'vod_pic': 'https://s2.dmcdn.net/v/W1QSQ1gVcgQ3bG_6N/x480', 'vod_remarks': '0:14', 'type_name': '自拍视频'}, {'vod_id': 'x85i6cu', 'vod_name': 'SELFIE', 'vod_pic': 'https://s2.dmcdn.net/v/TOZMk1g3NxtFnKVo6/x480', 'vod_remarks': '0:24', 'type_name': '自拍视频'}, {'vod_id': 'x2wkzy4', 'vod_name': 'Selfie', 'vod_pic': 'https://s2.dmcdn.net/v/AU5hy1gv_Z7SiEURX/x480', 'vod_remarks': '3:41', 'type_name': '自拍视频'}]

class Spider(_BaseSpider):
    HOSTS = ['https://api.dailymotion.com']
    CLASSES = [('selfie', '自拍'), ('fashion portrait', '时尚人像'), ('beauty selfie', '美妆自拍'), ('woman portrait', '女性写真'), ('makeup tutorial', '妆容'), ('fashion show', '时装秀')]
    NAME = 'Dailymotion自拍'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://www.dailymotion.com/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        for s in SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http') and urllib.parse.urlparse(h).netloc]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _ua(self): return self.UA_OVERRIDE or UA
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + str(why)[:80],
                'vod_pic': self.FALLBACK_PIC, 'vod_remarks': '下拉刷新重试'}
    def _public(self, it):
        return {k: v for k, v in dict(it).items() if not k.startswith('_')}
    def _remember(self, items):
        for it in items:
            if it.get('vod_id') and it['vod_id'] != 'fail':
                old = self._meta.get(str(it['vod_id']), {})
                merged = dict(old); merged.update(it)
                self._meta[str(it['vod_id'])] = merged
        return [self._public(i) for i in items]
    def _get_bytes(self, path, deadline=None, max_bytes=6000000):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts] * 2
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': self._ua(), 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                    'Referer': self.host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(max_bytes + 1)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                    if not path.startswith('http'):
                        self.host = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                                 urllib.parse.urlparse(url).netloc)
                    return raw, r.geturl(), ctype
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
                if getattr(e, 'code', None) == 429: break
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _get_json(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return json.loads(raw.decode('utf-8', 'ignore'))
    def _get_text(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return raw.decode('utf-8', 'ignore')
    def _probe(self, url, deadline=None):
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua(), 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'): return True, 'application/x-mpegURL'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\x1a\x45\xdf\xa3'): return True, 'video/webm'
            if head.startswith(b'OggS'): return True, 'video/ogg'
            if ctype.startswith('video/') or 'mpegurl' in ctype: return True, ctype
            return False, ctype
        except Exception:
            return False, ''
    def _page(self, items, pg, pagecount=1, total=0):
        items = [i for i in items if i]
        if not items and pg > 1:
            return {'list': [], 'page': pg, 'pagecount': pg - 1, 'limit': 0, 'total': 0}
        return {'list': items or [self._fail(getattr(self, '_last_err', '暂无内容'))],
                'page': pg, 'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': total if items else 0}
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        if self._home_cache: return {'list': self._home_cache}
        try:
            items, _, _ = self._fetch_list(self.CLASSES[0][0], 1, time.time() + 12)
            items = self._remember(items)
            if items and items[0].get('vod_id') != 'fail':
                self._home_cache = items
                return {'list': items}
        except Exception: pass
        return {'list': [self._public(s) for s in SNAPSHOT] or [self._fail()]}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_list(str(tid or self.CLASSES[0][0]), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e); return self._page([], pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_search(str(key or '').strip(), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e); return self._page([], pg)
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        try:
            vod = self._fetch_detail(vid, time.time() + 20)
            return {'list': [self._public(vod)]}
        except Exception as e:
            meta = self._meta.get(vid, {})
            if meta.get('_url') and meta.get('vod_name'):
                vod = dict(meta)
                vod.update({'vod_content': meta.get('vod_name', ''),
                            'vod_play_from': '直链',
                            'vod_play_url': '播放$' + meta['_url']})
                return {'list': [self._public(vod)]}
            return {'list': [dict(self._fail(str(e)), vod_id=vid or 'fail',
                                  vod_play_from='提示', vod_play_url='重试$fail')]}
    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._play(str(flag or ''), str(id or ''), time.time() + 12)
        except Exception:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                    'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.webm', '.ogv', '.mov'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
    def _play_direct(self, pid, deadline, fallback=None):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('http'):
            ok, fmt = self._probe(pid, deadline)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': fallback or (self.host + '/'),
                'header': header}

    def _fetch_list(self, tid, pg, deadline):
        params = {'search': tid, 'fields': 'id,title,thumbnail_480_url,duration,allow_embed,explicit',
                  'limit': '30', 'page': str(pg), 'sort': 'relevance'}
        data = self._get_json('/videos?' + urllib.parse.urlencode(params), deadline)
        items = []
        for v in data.get('list') or []:
            title = self._clean(v.get('title'))
            if not v.get('allow_embed') or v.get('explicit') or not title or BAD.search(title):
                continue
            dur = int(v.get('duration') or 0)
            items.append({'vod_id': str(v['id']), 'vod_name': title,
                          'vod_pic': v.get('thumbnail_480_url') or '',
                          'vod_remarks': '%d:%02d' % (dur // 60, dur % 60) if dur else '',
                          'type_name': '自拍视频'})
        if not items: raise IOError('暂无视频: ' + tid)
        return items, pg + 1 if data.get('has_more') else pg, int(data.get('total') or len(items))
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        meta = self._meta.get(vid, {})
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': meta.get('vod_name') or vid,
                    'vod_pic': meta.get('vod_pic', ''), 'type_name': '自拍视频',
                    'vod_content': 'Dailymotion 公开视频, 播放时现取签名 m3u8',
                    'vod_play_from': 'Dailymotion', 'vod_play_url': '播放$' + vid})
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': self._ua(), 'Referer': 'https://www.dailymotion.com/'}
        if pid.startswith('http'):
            return self._play_direct(pid, deadline)
        data = self._get_json('https://www.dailymotion.com/player/metadata/video/' + urllib.parse.quote(pid), deadline)
        if data.get('error'):
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': 'https://www.dailymotion.com/video/' + pid, 'header': header}
        for q in (data.get('qualities') or {}).values():
            for cand in q or []:
                url = cand.get('url') or ''
                if '.m3u8' in url:
                    ok, fmt = self._probe(url, deadline)
                    if ok:
                        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                                'header': header, 'format': 'application/x-mpegURL'}
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': 'https://www.dailymotion.com/video/' + pid, 'header': header}
