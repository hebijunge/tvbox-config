# -*- coding: utf-8 -*-
# Coverr 人像写真视频 (coverr.co) TVBox Python 源 (2026-12-16 实测新写, 公开免费素材站)
# 结构: /s?q=<词> 搜索页卡片 a.video-link(title/href slug)+img thumbnail+video 360p.mp4 预览;
#   同目录 720p/1080p.mp4 实测 Range 206 真 mp4; 站方无分页参数, 一页 36 条取完不伪造。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存 slug、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list、直链 Range 门禁、header dict、localProxy 四项。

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
SNAPSHOT = [{'vod_id': 'confident-mature-woman-in-tailored-beige-belted-coat', 'vod_name': 'Confident Mature Woman in Tailored Beige Belted Coat', 'vod_pic': 'https://cdn.coverr.co/videos/user-ai-generation-yH8hduOtrfSp/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/user-ai-generation-yH8hduOtrfSp/360p.mp4'}, {'vod_id': 'stylish-night-portrait-in-urban-setting', 'vod_name': 'Stylish Night Portrait in Urban Setting', 'vod_pic': 'https://cdn.coverr.co/videos/user-ai-generation-BuO561MpFe3N/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/user-ai-generation-BuO561MpFe3N/360p.mp4'}, {'vod_id': 'close-up-portrait-of-beautiful-blonde-woman-smiling', 'vod_name': 'Close-Up Portrait of Beautiful Blonde Woman Smiling', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-temp-rnllgen-3-alpha-3791795533-close-up-of-a-pretty-mp4-4929/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-temp-rnllgen-3-alpha-3791795533-close-up-of-a-pretty-mp4-4929/360p.mp4'}, {'vod_id': 'ethereal-redhead-in-mystic-forest', 'vod_name': 'Close-Up Portrait of Attractive Red-Haired Young Woman', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-temp-ul4z4f7d3119-e6b5-4ec0-8c9e-9b13dcca4f6frawvideo1video04b992c7a11834d2ab61d65134a6af3f7-mp4-7330/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-temp-ul4z4f7d3119-e6b5-4ec0-8c9e-9b13dcca4f6frawvideo1video04b992c7a11834d2ab61d65134a6af3f7-mp4-7330/360p.mp4'}, {'vod_id': 'reflective-moment-by-the-waterfront', 'vod_name': 'Close-Up of a Woman Stretching Slowly by the Waterfront', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-reflective-moment-by-the-waterfront/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-reflective-moment-by-the-waterfront/360p.mp4'}, {'vod_id': 'portrait-of-a-woman-in-a-surreal-smoky-dreamscape', 'vod_name': 'Portrait of a Woman in a Surreal Smoky Dreamscape', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-portrait-of-a-woman-in-a-surreal-smoky-dreamscape/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-portrait-of-a-woman-in-a-surreal-smoky-dreamscape/360p.mp4'}, {'vod_id': 'fiery-glance-intense-red-portrait', 'vod_name': 'Fiery Glance: Intense Red Portrait', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-fiery-glance-intense-red-portrait/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-fiery-glance-intense-red-portrait/360p.mp4'}, {'vod_id': 'woman-standing-on-the-beach-n8gugfmhhl', 'vod_name': 'Woman standing on the beach', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-woman-standing-on-the-beach-4194/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-woman-standing-on-the-beach-4194/360p.mp4'}, {'vod_id': 'woman-posing-behind-curtains-ke0aaeia5i', 'vod_name': 'Woman posing behind curtains', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-woman-posing-behind-curtains-7898/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-woman-posing-behind-curtains-7898/360p.mp4'}, {'vod_id': 'woman-posing-by-the-window-inqghnwzpc', 'vod_name': 'Woman posing by the window', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-woman-posing-by-the-window-6038/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-woman-posing-by-the-window-6038/360p.mp4'}, {'vod_id': 'brunette-woman-smiling-wyzooarbu0', 'vod_name': 'Brunette woman smiling', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-brunette-woman-smiling-2053/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-brunette-woman-smiling-2053/360p.mp4'}, {'vod_id': 'woman-watching-the-sunset-sbow3wgah8', 'vod_name': 'Woman watching the sunset', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-woman-watching-the-sunset-5104/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频', '_url': 'https://cdn.coverr.co/videos/coverr-woman-watching-the-sunset-5104/360p.mp4'}]

class Spider(_BaseSpider):
    HOSTS = ['https://coverr.co']
    CLASSES = [('woman portrait', '人像写真'), ('fashion woman', '时尚女性'), ('selfie', '自拍'), ('woman smiling', '微笑特写'), ('beauty portrait', '美妆特写'), ('woman lifestyle', '生活写真')]
    NAME = 'Coverr人像视频'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://coverr.co/favicon.ico'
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
        if pg > 1: return [], 1, 0
        page = self._get_text('/s?q=' + urllib.parse.quote_plus(tid), deadline)
        items, seen = [], set()
        for m in re.finditer(r'class="video-link" title="([^"]+)" href="/videos/([^"]+)"', page):
            title, slug = self._clean(m.group(1)), m.group(2)
            if slug in seen or not title or BAD.search(title): continue
            block = page[m.start():m.start() + 4000]
            pic = (re.search(r'<img[^>]+src="(https://cdn\.coverr\.co/[^"]+/thumbnail[^"]*)"', block) or [None, ''])[1]
            vid = (re.search(r'<video[^>]+src="(https://cdn\.coverr\.co/[^"]+/360p\.mp4)"', block) or [None, ''])[1]
            if not pic or not vid: continue
            seen.add(slug)
            items.append({'vod_id': slug, 'vod_name': title, 'vod_pic': _html.unescape(pic),
                          'vod_remarks': 'Coverr免费素材', 'type_name': '人像视频',
                          '_url': vid})
            if len(items) >= 36: break
        if not items: raise IOError('暂无视频: ' + tid)
        return items, 1, len(items)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        meta = self._meta.get(vid, {})
        url = meta.get('_url', '')
        if not url:
            items, _, _ = self._fetch_list(vid.replace('-', ' '), 1, deadline)
            for it in items:
                if it['vod_id'] == vid:
                    meta, url = it, it['_url']; break
        if not url: raise IOError('视频不存在')
        base = url.rsplit('/', 1)[0]
        eps = '#'.join('%s$%s/%s.mp4' % (q, base, q) for q in ('1080p', '720p', '360p'))
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': meta.get('vod_name') or vid.replace('-', ' '),
                    'vod_pic': meta.get('vod_pic', ''), 'vod_remarks': '1080p/720p/360p',
                    'type_name': '人像视频', 'vod_content': 'Coverr 公开免费素材视频',
                    'vod_play_from': 'Coverr直链', 'vod_play_url': eps})
        return vod
    def _play(self, flag, pid, deadline):
        return self._play_direct(pid, deadline, self.host + '/videos/' + pid)
