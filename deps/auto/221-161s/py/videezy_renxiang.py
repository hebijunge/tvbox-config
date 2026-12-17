# -*- coding: utf-8 -*-
# Videezy 人像写真视频 (videezy.com) TVBox Python 源 (2026-12-16 实测新写, 公开免费素材站)
# 结构: /free-video/<词>?page=<页> 卡片 ez-resource-thumb(data-resource-id/title/懒加载封面, premium 过滤);
#   详情 /<分类>/<id>-<slug> 页 static previews original mp4 预览直链。vod_id 存站内路径。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、敏感过滤、gzip、
#   extend 镜像、快照带 homeContent.list、直链 Range 门禁、header dict、localProxy 四项。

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
SNAPSHOT = [{'vod_id': 'people/42927-portrait-of-asian-woman', 'vod_name': 'Portrait of Asian woman', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/042/927/small/VDO2019HD_0210.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'abstract/42941-portrait-of-woman-smiling', 'vod_name': 'Portrait of woman smiling', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/042/941/small/VDO2019HD_0239.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/45515-portrait-of-woman-wearing-a-protective-mask', 'vod_name': 'Portrait of Woman Wearing A Protective Mask', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/045/515/small/7743.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/48117-portrait-young-woman-pregnant-a-beautiful', 'vod_name': 'Portrait Young woman pregnant a beautiful', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/048/117/small/9427.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/33912-portrait-of-a-worried-and-very-stressed-senior-woman', 'vod_name': 'Portrait of a worried and very stressed senior woman', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/033/912/small/senior-sad1.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/33919-portrait-of-a-worried-and-very-stressed-senior-woman', 'vod_name': 'Portrait of a worried and very stressed senior woman', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/033/919/small/senior-sad2.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/33928-portrait-of-a-worried-and-very-stressed-senior-woman', 'vod_name': 'Portrait of a worried and very stressed senior woman', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/033/928/small/senior-sad3.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'abstract/33626-portrait-of-young-beautiful-asian-woman-jogging-in-the-park', 'vod_name': 'Portrait of Young beautiful asian woman Jogging in the park', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/033/626/small/4k-woman-running5.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/32983-portrait-of-woman-traveler-smiling-in-the-nature', 'vod_name': 'Portrait of woman traveler smiling in the nature', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/032/983/small/Womantravelface1.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/32986-portrait-of-woman-traveler-smiling-in-the-nature', 'vod_name': 'Portrait of woman traveler smiling in the nature', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/032/986/small/Womantravelface2.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'people/32989-portrait-of-woman-traveler-smiling-in-the-nature', 'vod_name': 'Portrait of woman traveler smiling in the nature', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/032/989/small/Womantravelface3.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}, {'vod_id': 'abstract/50648-portrait-and-close-up-view-of-woman-getting-a-massage', 'vod_name': 'Portrait and close up view of woman getting a massage', 'vod_pic': 'https://static.videezy.com/system/resources/thumbnails/000/050/648/small/01_CloseupMassageWoman01.jpg', 'vod_remarks': 'Videezy免费素材', 'type_name': '人像视频'}]

class Spider(_BaseSpider):
    HOSTS = ['https://www.videezy.com']
    CLASSES = [('woman-portrait', '人像写真'), ('selfie', '自拍'), ('fashion-woman', '时尚女性'), ('woman-smiling', '微笑特写'), ('beauty', '美妆'), ('woman', '女性')]
    NAME = 'Videezy人像视频'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://www.videezy.com/favicon.ico'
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
        path = '/free-video/' + urllib.parse.quote(tid)
        if pg > 1: path += '?page=%d' % pg
        page = self._get_text(path, deadline)
        items, seen = [], set()
        for m in re.finditer(r'href="(/[^"]+/(\d+)-[^"]+)"[^>]*data-resource-id="\2"[^>]*data-resource-is-premium="(true|false)"[^>]*title="([^"]+)"', page):
            path_id, premium, title = m.group(1), m.group(3), self._clean(m.group(4))
            if premium == 'true' or path_id in seen or not title or BAD.search(title): continue
            block = page[m.start():m.start() + 2500]
            pic = (re.search(r'data-lazy-src="(https://static\.videezy\.com/[^"]+\.jpg)"', block) or [None, ''])[1]
            if not pic: continue
            seen.add(path_id)
            items.append({'vod_id': path_id.lstrip('/'), 'vod_name': title,
                          'vod_pic': _html.unescape(pic), 'vod_remarks': 'Videezy免费素材',
                          'type_name': '人像视频'})
            if len(items) >= 40: break
        if not items: raise IOError('暂无视频: ' + tid)
        return items, pg + 1, 9999
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key.strip().lower().replace(' ', '-'), pg, deadline)
    def _fetch_detail(self, vid, deadline):
        page = self._get_text('/' + vid.lstrip('/'), deadline)
        mp4s = []
        for u in re.findall(r'https://static\.videezy\.com/system/resources/previews/[^" ]+\.mp4', page):
            if u not in mp4s: mp4s.append(u)
        if not mp4s: raise IOError('未找到预览直链')
        meta = self._meta.get(vid, {})
        title = meta.get('vod_name') or self._clean((re.search(r'<title>([^<]+)</title>', page) or [None, vid])[1])
        pic = meta.get('vod_pic') or (re.search(r'property="og:image" content="([^"]+)"', page) or [None, ''])[1]
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                    'vod_remarks': '预览直链', 'type_name': '人像视频',
                    'vod_content': 'Videezy 公开免费素材视频',
                    'vod_play_from': 'Videezy直链',
                    'vod_play_url': '#'.join('播放%d$%s' % (i + 1, u) for i, u in enumerate(mp4s[:3]))})
        return vod
    def _play(self, flag, pid, deadline):
        return self._play_direct(pid, deadline)
