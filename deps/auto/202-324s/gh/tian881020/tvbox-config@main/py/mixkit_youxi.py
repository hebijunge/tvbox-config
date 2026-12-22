# -*- coding: utf-8 -*-
# Mixkit 游戏视频 (mixkit.co) TVBox Python 源 (2026-12-17 实测新写, 公开免费素材站)
# 打法: sitemap 打法。robots.txt 指 sitemap-video.xml.gz 索引(19 个子表), 子表为 video sitemap:
#   每条含 video:title/thumbnail_loc/content_loc(720p mp4 直链)/duration/tag; 按标题+tag 关键词
#   本地过滤出游戏栏目, 子表逐个扫+实例缓存, 一次最多扫 3 个子表防 12 秒总时限, 本地分页。
#   实测: 全站 46072 条, 游戏综合约 808/电竞约 203/棋牌约 416/VR 约 87/街机约 58; mp4 Range 206 ftyp。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存站内数字 id、
#   敏感过滤、gzip(含 .gz 魔数解压)、extend 镜像、快照带 homeContent.list 封面非空、
#   直链 Range 门禁、parse:1 兜底、header dict、localProxy 四项。只 GET 公开页。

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
BAD = re.compile(r'萝莉|幼女|未成年|偷拍|流出|色情|成人|裸|赌场|博彩|nude|naked|porn|erotic|sexy|bikini|lingerie|voyeur|leaked|loli|preteen|underage|schoolgirl|casino|gambling|betting|child|children|\bgirls?\b|\bboys?\b|\bkids?\b', re.I)
SNAPSHOT = [{"vod_id": "49906", "vod_name": "Game with a marble chess and stopwatches", "vod_pic": "https://assets.mixkit.co/videos/49906/49906-thumb-360-0.jpg", "vod_remarks": "9秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/49906/49906-720.mp4", "_page": "https://mixkit.co/free-stock-video/game-with-a-marble-chess-and-stopwatches-49906/"}, {"vod_id": "100101", "vod_name": "A young couple sitting in a dark library play chess on the round table", "vod_pic": "https://assets.mixkit.co/active_storage/video_items/100101/1720116057/100101-video-thumb-360-0.jpg", "vod_remarks": "10秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/active_storage/video_items/100101/1720116057/100101-video-720.mp4", "_page": "https://mixkit.co/free-stock-video/a-young-couple-sitting-in-a-dark-library-play-chess-100101/"}, {"vod_id": "40452", "vod_name": "VR video game controllers", "vod_pic": "https://assets.mixkit.co/videos/40452/40452-thumb-360-0.jpg", "vod_remarks": "15秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/40452/40452-720.mp4", "_page": "https://mixkit.co/free-stock-video/vr-video-game-controllers-40452/"}, {"vod_id": "34144", "vod_name": "Selecting pieces of lego in a pile", "vod_pic": "https://assets.mixkit.co/videos/34144/34144-thumb-360-0.jpg", "vod_remarks": "30秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/34144/34144-720.mp4", "_page": "https://mixkit.co/free-stock-video/selecting-pieces-of-lego-in-a-pile-34144/"}, {"vod_id": "100130", "vod_name": "The camera glides backwards capturing the white chessboard pieces in close up", "vod_pic": "https://assets.mixkit.co/active_storage/video_items/100130/1720822490/100130-video-thumb-360-0.jpg", "vod_remarks": "8秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/active_storage/video_items/100130/1720822490/100130-video-720.mp4", "_page": "https://mixkit.co/free-stock-video/the-camera-glides-backwards-capturing-the-white-chessboard-pieces-in-100130/"}, {"vod_id": "16501", "vod_name": "Checking cards during a Poker game", "vod_pic": "https://assets.mixkit.co/videos/16501/16501-thumb-360-0.jpg", "vod_remarks": "13秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/16501/16501-720.mp4", "_page": "https://mixkit.co/free-stock-video/checking-cards-during-a-poker-game-16501/"}, {"vod_id": "100121", "vod_name": "A neatly arranged chessboard pieces over a round table and a pristine white back", "vod_pic": "https://assets.mixkit.co/active_storage/video_items/100121/1720821714/100121-video-thumb-360-0.jpg", "vod_remarks": "8秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/active_storage/video_items/100121/1720821714/100121-video-720.mp4", "_page": "https://mixkit.co/free-stock-video/a-neatly-arranged-chessboard-pieces-over-a-round-table-and-100121/"}, {"vod_id": "45735", "vod_name": "Frustrated gamer yelling at the screen in the dark", "vod_pic": "https://assets.mixkit.co/videos/45735/45735-thumb-360-3.jpg", "vod_remarks": "7秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/45735/45735-720.mp4", "_page": "https://mixkit.co/free-stock-video/frustrated-gamer-yelling-at-the-screen-in-the-dark-45735/"}, {"vod_id": "5516", "vod_name": "Friends enjoy video gaming on sofa at party", "vod_pic": "https://assets.mixkit.co/videos/5516/5516-thumb-360-0.jpg", "vod_remarks": "14秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/5516/5516-720.mp4", "_page": "https://mixkit.co/free-stock-video/friends-enjoy-video-gaming-on-sofa-at-party-5516/"}, {"vod_id": "100384", "vod_name": "Deck of Cards Being Shuffled", "vod_pic": "https://assets.mixkit.co/active_storage/video_items/100384/1723577320/100384-video-thumb-360-0.jpg", "vod_remarks": "19秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/active_storage/video_items/100384/1723577320/100384-video-720.mp4", "_page": "https://mixkit.co/free-stock-video/deck-of-cards-being-shuffled-100384/"}, {"vod_id": "5234", "vod_name": "Poker game", "vod_pic": "https://assets.mixkit.co/videos/5234/5234-thumb-360-0.jpg", "vod_remarks": "11秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/5234/5234-720.mp4", "_page": "https://mixkit.co/free-stock-video/poker-game-5234/"}, {"vod_id": "5236", "vod_name": "Dealer shuffling poker cards", "vod_pic": "https://assets.mixkit.co/videos/5236/5236-thumb-360-0.jpg", "vod_remarks": "16秒 · 720p", "type_name": "游戏视频", "_url": "https://assets.mixkit.co/videos/5236/5236-720.mp4", "_page": "https://mixkit.co/free-stock-video/dealer-shuffling-poker-cards-5236/"}]

class Spider(_BaseSpider):
    HOSTS = ['https://mixkit.co']
    CLASSES = [('game', '游戏综合'), ('esports', '电竞玩家'), ('chess', '棋牌桌游'), ('vr', 'VR游戏'), ('arcade', '街机复古'), ('console', '主机手柄')]
    NAME = 'Mixkit游戏视频'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://mixkit.co/favicon.ico'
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
                    if 'gzip' in enc or raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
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

    PATTERNS = {
        'game': r'video game|gaming|gamer|\bgame\b|chess|poker|arcade',
        'esports': r'gamer|gaming|esport',
        'chess': r'chess|poker|board game|playing cards|dice|domino',
        'vr': r'\bvr\b|virtual reality',
        'arcade': r'arcade|retro game|pixel game|game room',
        'console': r'controller|playstation|xbox|nintendo|joystick|game console',
    }
    def _shards(self, deadline):
        cached = getattr(self, '_shard_urls', None)
        if cached: return cached
        urls = []
        try:
            text = self._get_text('/sitemaps/sitemap-video.xml.gz', deadline)
            urls = [u for u in re.findall(r'<loc>([^<]+)</loc>', text) if 'sitemap-video-' in u]
        except Exception:
            urls = []
        if not urls:
            urls = ['https://assets.mixkit.co/sitemaps/sitemap-video-%d.xml.gz' % i for i in range(19)]
        self._shard_urls = urls
        return urls
    def _shard_items(self, idx, deadline):
        cache = getattr(self, '_shard_cache', None)
        if cache is None:
            cache = self._shard_cache = {}
        if idx in cache: return cache[idx]
        text = self._get_text(self._shards(deadline)[idx], deadline)
        items = []
        for block in re.findall(r'<url>(.*?)</url>', text, re.S):
            loc = (re.search(r'<loc>(.*?)</loc>', block) or [None, ''])[1]
            m = re.search(r'-(\d+)/?$', loc)
            title = self._clean((re.search(r'<video:title>(.*?)</video:title>', block, re.S) or [None, ''])[1])
            thumb = (re.search(r'<video:thumbnail_loc>(.*?)</video:thumbnail_loc>', block) or [None, ''])[1]
            content = (re.search(r'<video:content_loc>(.*?)</video:content_loc>', block) or [None, ''])[1]
            if not m or not title or not thumb or not content: continue
            if BAD.search(title): continue
            tags = ' '.join(re.findall(r'<video:tag>(.*?)</video:tag>', block))
            dur = (re.search(r'<video:duration>(\d+)</video:duration>', block) or [None, '0'])[1]
            items.append({'vod_id': m.group(1), 'vod_name': title[:80], 'vod_pic': thumb,
                          'vod_remarks': '%s秒 · 720p' % dur, 'type_name': '游戏视频',
                          '_url': content, '_page': loc,
                          '_hay': (title + ' ' + tags + ' ' + loc).lower()})
        cache[idx] = items
        return items
    def _scan(self, pattern, pg, deadline, per=18):
        # sitemap 本地过滤+本地分页: 从第 1 个子表起扫, 凑够本页或扫满 3 个子表/到时限为止;
        # 已扫子表进实例缓存, 翻页复用不重下。失败不缓存(异常上抛由上层出失败条目)。
        rx = re.compile(pattern, re.I)
        need = pg * per
        found, seen = [], set()
        shards = self._shards(deadline)
        scanned = 0
        for idx in range(len(shards)):
            if len(found) >= need: break
            if scanned >= 3 and idx not in getattr(self, '_shard_cache', {}): break
            if time.time() + 1 >= deadline and found: break
            try:
                items = self._shard_items(idx, deadline)
            except Exception:
                if found: break
                raise
            scanned += 1
            for it in items:
                if it['vod_id'] in seen: continue
                if rx.search(it['_hay']):
                    seen.add(it['vod_id']); found.append(it)
        page_items = found[(pg - 1) * per: pg * per]
        if not page_items:
            raise IOError('暂无游戏视频')
        has_more = len(found) > pg * per or scanned < len(shards)
        return page_items, pg + 1 if has_more else pg, len(found)
    def _fetch_list(self, tid, pg, deadline):
        pattern = self.PATTERNS.get(str(tid), self.PATTERNS['game'])
        return self._scan(pattern, pg, deadline)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._scan(re.escape(key.lower()), pg, deadline)
    def _fetch_detail(self, vid, deadline):
        meta = self._meta.get(vid, {})
        if not meta.get('_url'):
            # 收藏/历史直达: 扫前 3 个子表按站内 id 找
            for idx in range(min(3, len(self._shards(deadline)))):
                for it in self._shard_items(idx, deadline):
                    if it['vod_id'] == vid:
                        meta = it; break
                if meta.get('_url'): break
        if not meta.get('_url'): raise IOError('视频不存在')
        self._remember([meta])
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': meta.get('vod_name') or vid,
                    'vod_pic': meta.get('vod_pic', ''), 'vod_remarks': meta.get('vod_remarks', '720p'),
                    'type_name': '游戏视频',
                    'vod_content': 'Mixkit 公开免费游戏素材视频(sitemap 索引)',
                    'vod_play_from': 'Mixkit直链', 'vod_play_url': '720p$' + meta['_url']})
        return vod
    def _play(self, flag, pid, deadline):
        if pid.startswith('http'):
            return self._play_direct(pid, deadline, self.host + '/free-stock-video/game/')
        meta = self._meta.get(pid, {})
        if meta.get('_url'):
            return self._play_direct(meta['_url'], deadline, meta.get('_page'))
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': self.host + '/free-stock-video/game/',
                'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
