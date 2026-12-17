# -*- coding: utf-8 -*-
# Internet Archive 时尚/人像影片 TVBox Python 源 (2026-12-16 实测新写, 公开免费)
# 结构: archive.org/advancedsearch.php?q=mediatype:movies AND <词> (rows/page 真分页),
#   封面 services/img/<identifier>; 详情 /metadata/<identifier> files 里 mp4/webm 直链 /download/<id>/<file>。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存 identifier、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list、直链门禁、header dict、localProxy 四项。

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
SNAPSHOT = [{'vod_id': 'VoyagetothePlanetofPrehistoricWomen', 'vod_name': 'Voyage to the Planet of Prehistoric Women', 'vod_pic': 'https://archive.org/services/img/VoyagetothePlanetofPrehistoricWomen', 'vod_remarks': '下载 1171056', 'type_name': '时尚影片'}, {'vod_id': 'DiaryofaNudist', 'vod_name': 'Diary of a Nudist', 'vod_pic': 'https://archive.org/services/img/DiaryofaNudist', 'vod_remarks': '下载 791881', 'type_name': '时尚影片'}, {'vod_id': 'ShinGodzilla_201811', 'vod_name': 'SHIN GODZILLA (2016) English-Language Version', 'vod_pic': 'https://archive.org/services/img/ShinGodzilla_201811', 'vod_remarks': '下载 570306', 'type_name': '时尚影片'}, {'vod_id': 'MakeMine1948', 'vod_name': 'Make Mine Freedom', 'vod_pic': 'https://archive.org/services/img/MakeMine1948', 'vod_remarks': '下载 540344', 'type_name': '时尚影片'}, {'vod_id': 'Cosmos_War_of_the_Planets', 'vod_name': 'Cosmos: War of the Planets', 'vod_pic': 'https://archive.org/services/img/Cosmos_War_of_the_Planets', 'vod_remarks': '下载 495791', 'type_name': '时尚影片'}, {'vod_id': 'AsBoysGr1957', 'vod_name': 'As Boys Grow', 'vod_pic': 'https://archive.org/services/img/AsBoysGr1957', 'vod_remarks': '下载 437712', 'type_name': '时尚影片'}, {'vod_id': 'Designfo1956', 'vod_name': 'Design for Dreaming', 'vod_pic': 'https://archive.org/services/img/Designfo1956', 'vod_remarks': '下载 364877', 'type_name': '时尚影片'}, {'vod_id': 'MyJapan1945', 'vod_name': 'My Japan', 'vod_pic': 'https://archive.org/services/img/MyJapan1945', 'vod_remarks': '下载 354899', 'type_name': '时尚影片'}, {'vod_id': 'HowtoBeW1949', 'vod_name': 'How to Be Well Groomed', 'vod_pic': 'https://archive.org/services/img/HowtoBeW1949', 'vod_remarks': '下载 325300', 'type_name': '时尚影片'}, {'vod_id': 'In_The_Year_2889', 'vod_name': 'In The Year 2889', 'vod_pic': 'https://archive.org/services/img/In_The_Year_2889', 'vod_remarks': '下载 312202', 'type_name': '时尚影片'}, {'vod_id': 'HalfLife_4545', 'vod_name': 'Half-Life (PC) - 0:45:45 - David Rickard', 'vod_pic': 'https://archive.org/services/img/HalfLife_4545', 'vod_remarks': '下载 268492', 'type_name': '时尚影片'}, {'vod_id': 'Lectures_on_Image_Processing', 'vod_name': 'Lectures on Image Processing', 'vod_pic': 'https://archive.org/services/img/Lectures_on_Image_Processing', 'vod_remarks': '下载 220440', 'type_name': '时尚影片'}]

class Spider(_BaseSpider):
    HOSTS = ['https://archive.org']
    CLASSES = [('fashion show', '时装秀'), ('fashion', '时尚'), ('portrait', '人像'), ('beauty', '美妆'), ('model', '模特'), ('selfie', '自拍')]
    NAME = 'Archive时尚影片'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://archive.org/favicon.ico'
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
        q = 'mediatype:movies AND (%s)' % tid
        params = [('q', q), ('fl[]', 'identifier'), ('fl[]', 'title'),
                  ('fl[]', 'downloads'), ('rows', '30'), ('page', str(pg)),
                  ('sort[]', 'downloads desc'), ('output', 'json')]
        data = self._get_json('/advancedsearch.php?' + urllib.parse.urlencode(params), deadline)
        resp = data.get('response') or {}
        items = []
        for doc in resp.get('docs') or []:
            title = self._clean(doc.get('title'))
            ident = str(doc.get('identifier') or '')
            if not ident or not title or BAD.search(title): continue
            items.append({'vod_id': ident, 'vod_name': title[:80],
                          'vod_pic': 'https://archive.org/services/img/' + urllib.parse.quote(ident),
                          'vod_remarks': '下载 %s' % doc.get('downloads', ''),
                          'type_name': '时尚影片'})
        if not items: raise IOError('暂无影片: ' + tid)
        total = int(resp.get('numFound') or len(items))
        return items, max(pg, (total + 29) // 30), total
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        data = self._get_json('/metadata/' + urllib.parse.quote(vid), deadline)
        files = []
        for f in data.get('files') or []:
            name = f.get('name') or ''
            if name.lower().endswith(('.mp4', '.webm', '.ogv')) and 'thumb' not in name.lower():
                files.append((0 if name.lower().endswith('.mp4') else 1,
                              -int(f.get('size') or 0), name))
        if not files: raise IOError('无可播文件')
        files.sort()
        meta = self._meta.get(vid, {})
        md = data.get('metadata') or {}
        eps = '#'.join('%s$https://archive.org/download/%s/%s' % (
            self._ep(name.rsplit('.', 1)[0][-24:]), urllib.parse.quote(vid),
            urllib.parse.quote(name)) for _, _, name in files[:6])
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': meta.get('vod_name') or self._clean(md.get('title')) or vid,
                    'vod_pic': meta.get('vod_pic') or ('https://archive.org/services/img/' + urllib.parse.quote(vid)),
                    'type_name': '时尚影片',
                    'vod_content': self._clean(md.get('description'))[:300] or 'Internet Archive 公开影片',
                    'vod_play_from': 'Archive直链', 'vod_play_url': eps})
        return vod
    def _play(self, flag, pid, deadline):
        return self._play_direct(pid, deadline)
