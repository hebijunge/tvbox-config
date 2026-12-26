# -*- coding: utf-8 -*-
# 旅游视频-G (Coverr 旅游素材 + Openverse 图集) TVBox Python 源 (2026-12-17 实测新写, 公开免费)
# # 打法: 图集 pics:// —— Coverr /s?q=<词> 旅游视频卡片(slug/thumbnail/360p 预览, 同目录
#   720p/1080p 直链), 详情三线路: 旅游视频 + pics:// 图集(Openverse 公开授权图片20P) + 单图兜底。
#   站方无分页参数一页36条不伪造; 中文搜索词映射英文。extend: {"host": Coverr镜像, "openverse": 镜像}。
# 骨架: 继承 base 三级导入、移动 UA、单请求5秒/接口总时限12秒(详情20秒)、失败条目、失败不缓存、
#   vod_id 存站内 id、敏感过滤、gzip、extend 镜像、快照带 homeContent.list 封面非空、
#   真直链门禁(probe 验 #EXTM3U/ftyp)、拿不到直链 parse:1 兜底、header dict、localProxy 四项。
# 只 GET 公开页/公开接口, 不登录不付费不绕验证码。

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
BAD = re.compile(r'萝莉|幼女|未成年|偷拍|流出|色情|成人|裸聊|赌博|博彩|nude|naked|porn|erotic|voyeur|leaked|loli|preteen|underage', re.I)
SNAPSHOT = [{'vod_id': 'motorcycle-journey-on-open-road', 'vod_name': 'Motorcycle Journey on Open Road', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-temp-mixkit-man-with-helmet-speeding-a-motorcycle-39919-hd-ready-mp4-5892/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-temp-mixkit-man-with-helmet-speeding-a-motorcycle-39919-hd-ready-mp4-5892/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'close-up-of-young-woman-with-suitcase-walking-outdoors', 'vod_name': 'Close-Up of Young Woman With Suitcase Walking Outdoors', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-ready-for-takeoff-traveler-with-suitcase/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-ready-for-takeoff-traveler-with-suitcase/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'woman-loading-car-trunk-with-suitcase-for-road-trip', 'vod_name': 'Woman Loading Car Trunk with Suitcase for Road Trip', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-urban-traveler-loading-car-trunk/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-urban-traveler-loading-car-trunk/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'traveler-unloading-luggage-from-car-at-vacation-destination', 'vod_name': 'Traveler Unloading Luggage from Car at Vacation Destination', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-traveler-unloading-luggage-from-car/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-traveler-unloading-luggage-from-car/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'urban-journey-woman-with-suitcase', 'vod_name': 'Woman Traveling with Suitcase Through Urban Area', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-urban-journey-woman-with-suitcase/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-urban-journey-woman-with-suitcase/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'traveler-checking-phone-with-luggage', 'vod_name': 'Young Woman with Luggage Checking her Phone at the Sidewalk', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-premium-traveler-checking-phone-with-luggage/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-premium-traveler-checking-phone-with-luggage/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'ready-for-travel-solo-suitcase', 'vod_name': 'Close-Up of a Person with a Suitcase Ready to Travel', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-ready-for-travel-solo-suitcase/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-ready-for-travel-solo-suitcase/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'contemplative-stroll-by-the-park-map', 'vod_name': 'Young Woman on a Contemplative Stroll in the Park', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-contemplative-stroll-by-the-park-map/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-contemplative-stroll-by-the-park-map/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'young-traveler-with-a-suitcase-crossing-the-street-at-the-crosswalk', 'vod_name': 'Young Traveler with a Suitcase Crossing the Street at the Crosswalk', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-young-traveler-with-a-suitcase-crossing-the-street-at-the-crosswalk/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-young-traveler-with-a-suitcase-crossing-the-street-at-the-crosswalk/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'urban-traveler-waiting-at-sidewalk', 'vod_name': 'Urban Traveler Grabs her Suitcase and Starts Walking', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-urban-traveler-waiting-at-sidewalk/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-urban-traveler-waiting-at-sidewalk/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'city-travels-ready-for-departure', 'vod_name': 'Female Traveler with a Suitcase Ready for Departure', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-city-travels-ready-for-departure/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-city-travels-ready-for-departure/360p.mp4', '_q': 'travel landscape'}, {'vod_id': 'a-man-tearing-a-luggage-label-off-his-suitcase-tvbjy5mdrw', 'vod_name': 'A man tearing a luggage label off his suitcase', 'vod_pic': 'https://cdn.coverr.co/videos/coverr-a-man-tearing-a-luggage-label-off-his-suitcase-3759/thumbnail?width=385', 'vod_remarks': 'Coverr免费素材', 'type_name': '旅游风光', '_url': 'https://cdn.coverr.co/videos/coverr-a-man-tearing-a-luggage-label-off-his-suitcase-3759/360p.mp4', '_q': 'travel landscape'}]


class Spider(_BaseSpider):
    HOSTS = ['https://example.com']
    CLASSES = []
    NAME = 'Spider'
    FALLBACK_PIC = ''
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self.cfg = {}
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        self._live_cache = None; self._live_cache_at = 0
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
                    cfg = json.loads(ext); self.cfg = cfg if isinstance(cfg, dict) else {}
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http') and urllib.parse.urlparse(h).netloc]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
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
            urls = [h + path for h in hosts]
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                    'Referer': self.host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(max_bytes + 1)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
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
    def _probe(self, url, deadline=None, referer='', ua=''):
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': ua or UA, 'Accept-Encoding': 'identity',
                'Referer': referer or (self.host + '/'), 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'): return True, 'application/x-mpegURL'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\x1a\x45\xdf\xa3'): return True, 'video/webm'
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
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.webm', '.ogv', '.mov', '.flv')) or (url or '').startswith('pics://')
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # ---- 旅游视频+图集: Coverr 旅游素材视频 + Openverse 公开授权图片 pics:// 图集 ----
    HOSTS = ['https://coverr.co']
    CLASSES = [('travel', '旅游风光'), ('beach travel', '海滩度假'),
               ('mountain travel', '山地旅行'), ('city travel', '城市旅行'),
               ('road trip', '公路旅行'), ('airplane travel', '飞行之旅')]
    NAME = '旅游视频-G'
    FALLBACK_PIC = 'https://coverr.co/favicon.ico'
    ZH2EN = {'海滩': 'beach travel', '山': 'mountain travel', '城市': 'city travel',
             '旅游': 'travel', '旅行': 'travel', '京都': 'kyoto', '雪山': 'snow mountain',
             '沙漠': 'desert', '森林': 'forest', '海岛': 'island', '日落': 'sunset travel',
             '公路': 'road trip', '飞机': 'airplane travel', '湖': 'lake travel'}
    def _openverse_host(self):
        h = str(self.cfg.get('openverse') or '').strip()
        if h.startswith('http'):
            p = urllib.parse.urlparse(h)
            if p.netloc: return '%s://%s' % (p.scheme, p.netloc)
        return 'https://api.openverse.org'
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
            items.append({'vod_id': slug, 'vod_name': title,
                          'vod_pic': _html.unescape(pic),
                          'vod_remarks': '视频+图集', 'type_name': '旅游视频',
                          '_url': vid, '_q': tid + ' landscape'})
            if len(items) >= 36: break
        if not items: raise IOError('暂无视频: ' + tid)
        return items, 1, len(items)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        q = key
        for zh, en in self.ZH2EN.items():
            if zh in key: q = en; break
        return self._fetch_list(q, pg, deadline)
    def _pics(self, query, deadline):
        url = (self._openverse_host() + '/v1/images/?q=' + urllib.parse.quote_plus(query)
               + '&page_size=20&license_type=all&filter_dead=false')
        data = self._get_json(url, deadline)
        imgs, seen = [], set()
        for x in data.get('results') or []:
            if x.get('mature'): continue
            title = self._clean(x.get('title'))
            u = str(x.get('url') or '')
            if not u.startswith('http') or u in seen or BAD.search(title): continue
            if '$' in u or '#' in u: continue
            if not re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', u, re.I): continue
            seen.add(u); imgs.append(u)
            if len(imgs) >= 20: break
        return imgs
    def _fetch_detail(self, vid, deadline):
        meta = dict(self._meta.get(vid, {}))
        url = meta.get('_url', '')
        if not url:
            items, _, _ = self._fetch_list(vid.replace('-', ' '), 1, deadline)
            for it in items:
                if it['vod_id'] == vid:
                    meta, url = dict(it), it['_url']; break
        if not url: raise IOError('视频不存在')
        base = url.rsplit('/', 1)[0]
        video_eps = '#'.join('%s$%s/%s.mp4' % (q, base, q)
                             for q in ('1080p', '720p', '360p'))
        query = meta.get('_q') or ' '.join(vid.split('-')[:3]) + ' travel'
        try:
            imgs = self._pics(query, deadline)
        except Exception:
            imgs = []
        if not imgs and meta.get('vod_pic'):
            imgs = [meta['vod_pic']]
        vod = dict(meta)
        if imgs:
            gallery = '图集%dP$pics://%s' % (len(imgs), '&&'.join(imgs))
            singles = '#'.join('第%d图$%s' % (i + 1, u) for i, u in enumerate(imgs))
            play_from = '旅游视频$$$图集$$$单图'
            play_url = video_eps + '$$$' + gallery + '$$$' + singles
        else:
            play_from, play_url = '旅游视频', video_eps
        vod.update({'vod_id': vid,
                    'vod_name': meta.get('vod_name') or vid.replace('-', ' '),
                    'vod_pic': meta.get('vod_pic', ''),
                    'vod_remarks': '1080p/720p/360p + 图集%dP' % len(imgs),
                    'type_name': '旅游视频',
                    'vod_content': 'Coverr 公开免费旅游素材视频; 图集来自 Openverse 公开授权图片(%s)。' % query,
                    'vod_play_from': play_from, 'vod_play_url': play_url})
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if pid.startswith('pics://'):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        if pid.startswith('http'):
            if re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', pid, re.I):
                fmt = 'image/png' if '.png' in pid.lower() else 'image/jpeg'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            ok, fmt = self._probe(pid, deadline)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': self.host + '/videos/' + pid, 'header': header}
