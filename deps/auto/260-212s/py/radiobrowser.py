# -*- coding: utf-8 -*-
# Radio Browser 电台型 TVBox Python 源 (2026-12-16 实测新写, 只 GET 公开免费内容)
# 结构: de1.api.radio-browser.info JSON API; topvote/topclick/bycountry/bylanguage/bytag/search 分页 limit+offset;
#   详情 /json/stations/byuuid/<stationuuid>, vod_id 只存 stationuuid; 播放 url_resolved 直链先 _probe 验音频头,
#   验不过 parse:1 交壳嗅探电台主页; 封面 favicon, 缺失用主页 favicon/站标兜底。
# 骨架: 继承 base.spider 三级导入、移动 UA、单请求 5 秒/总 12 秒、失败条目带原因、失败不缓存、
#   敏感过滤、gzip、extend 注入镜像 host、栏目快照带 homeContent.list 封面非空、header dict、localProxy 四项。

import sys, re, json, time, gzip, zlib, hashlib, html as _html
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|色情|成人|loli|preteen|underage|schoolgirl|porn|erotic|nude', re.I)

class Spider(_BaseSpider):
    HOSTS = ['https://de1.api.radio-browser.info', 'https://nl1.api.radio-browser.info', 'https://at1.api.radio-browser.info']
    CLASSES = [('topvote', '热门电台'), ('china', '中国电台'), ('chinese', '华语电台'), ('topclick', '最多收听'), ('music', '音乐'), ('news', '新闻'), ('jazz', '爵士'), ('classical', '古典')]
    SNAPSHOT = [{'vod_id': '78012206-1aa1-11e9-a80b-52543be04c81', 'vod_name': 'MANGORADIO', 'vod_pic': 'https://mangoradio.de/wp-content/uploads/cropped-Logo-192x192.webp', 'vod_remarks': 'Germany · music', 'type_name': 'music', '_url': 'https://mangoradio.stream.laut.fm/mangoradio', '_homepage': 'https://mangoradio.de/'}, {'vod_id': '24711f7f-8ff5-4141-8e0f-ab17f3da1b89', 'vod_name': '怀集音乐之声', 'vod_pic': 'http://www.hj0758.cn/favicon.ico', 'vod_remarks': 'China · MP3', 'type_name': 'music', '_url': 'https://lhttp.qingting.fm/live/4804/64k.mp3', '_homepage': 'http://www.hj0758.cn/'}]
    FALLBACK_PIC = 'https://www.radio-browser.info/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        for s in self.SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return 'RadioBrowser电台'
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
    def _ua(self):
        return getattr(self, 'UA_OVERRIDE', UA)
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
    def _get_bytes(self, path, deadline=None, max_bytes=4000000):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts] * 2  # 单请求5秒, 总时限内重试一轮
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
                if getattr(e, 'code', None) == 429:
                    break  # 限流不重试, 避免加重封禁
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _get_json(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return json.loads(raw.decode('utf-8', 'ignore'))
    def _get_text(self, path, deadline=None, max_bytes=4000000):
        raw, _, _ = self._get_bytes(path, deadline, max_bytes)
        return raw.decode('utf-8', 'ignore')
    def _probe(self, url, deadline=None):
        """真直链门禁: Range 读头部验魔数/Content-Type, 验不过不给 parse:0。"""
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua(), 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                    return True, ctype  # 流媒体先认 Content-Type, 不等读满头部
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'):
                return True, 'application/x-mpegURL'
            if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
                return True, ctype if ctype.startswith('audio/') else 'audio/mpeg'
            if head.startswith(b'OggS'): return True, 'audio/ogg'
            if head.startswith(b'fLaC'): return True, 'audio/flac'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\xff\xd8\xff'): return True, 'image/jpeg'
            if head.startswith(b'\x89PNG'): return True, 'image/png'
            if head.startswith((b'GIF87a', b'GIF89a')): return True, 'image/gif'
            if head.startswith(b'RIFF') and head[8:12] == b'WEBP': return True, 'image/webp'
            if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                return True, ctype
            return False, ctype
        except Exception:
            return False, ''
    def _page(self, items, pg, pagecount=999, total=9999):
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
        if self._home_cache:
            return {'list': self._home_cache}
        try:
            items, _, _ = self._fetch_list(self.CLASSES[0][0], 1, time.time() + 12)
            items = self._remember(items)
            if items and items[0].get('vod_id') != 'fail':
                self._home_cache = items  # 只缓存成功
                return {'list': items}
        except Exception:
            pass  # 失败不缓存, 用快照兜底, 下次重试
        return {'list': [self._public(s) for s in self.SNAPSHOT]}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_list(str(tid or self.CLASSES[0][0]), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_search(str(key or '').strip(), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        try:
            vod = self._fetch_detail(vid, time.time() + 12)
            return {'list': [self._public(vod)]}
        except Exception as e:
            meta = self._meta.get(vid, {})
            if meta.get('_url') or meta.get('vod_name'):
                vod = self._detail_from_meta(vid, meta)
                if vod: return {'list': [self._public(vod)]}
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
        return u.endswith(('.mp4', '.m3u8', '.mp3', '.aac', '.ogg', '.flac',
                           '.jpg', '.jpeg', '.png', '.webp', '.gif', '.txt')) \
            or u.startswith(('pics://', 'novel://'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    _ENDPOINTS = {
        'topvote': '/json/stations/topvote/{limit}?offset={offset}&hidebroken=true',
        'topclick': '/json/stations/topclick/{limit}?offset={offset}&hidebroken=true',
        'china': '/json/stations/bycountry/china?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
        'chinese': '/json/stations/bylanguage/chinese?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
        'music': '/json/stations/bytag/music?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
        'news': '/json/stations/bytag/news?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
        'jazz': '/json/stations/bytag/jazz?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
        'classical': '/json/stations/bytag/classical?limit={limit}&offset={offset}&order=votes&reverse=true&hidebroken=true',
    }
    def _station_item(self, st):
        name = self._clean(st.get('name'))
        url = (st.get('url_resolved') or st.get('url') or '').strip()
        if not name or not url or BAD.search(name + ' ' + str(st.get('tags') or '')):
            return None
        pic = (st.get('favicon') or '').strip()
        if not pic.startswith('http'):
            home = (st.get('homepage') or '').strip()
            pic = (home.rstrip('/') + '/favicon.ico') if home.startswith('http') else self.FALLBACK_PIC
        remarks = ' · '.join(x for x in [
            self._clean(st.get('country')), self._clean(st.get('codec')),
            ('%skbps' % st['bitrate']) if st.get('bitrate') else '',
            ('%s票' % st['votes']) if st.get('votes') else ''] if x)
        return {'vod_id': str(st.get('stationuuid') or ''), 'vod_name': name,
                'vod_pic': pic, 'vod_remarks': remarks,
                'type_name': self._clean((st.get('tags') or '').split(',')[0]) or '电台',
                'vod_area': self._clean(st.get('country')),
                'vod_actor': self._clean(st.get('language')),
                '_url': url, '_homepage': (st.get('homepage') or '').strip(),
                '_codec': self._clean(st.get('codec'))}
    def _stations(self, path, deadline):
        data = self._get_json(path, deadline)
        if not isinstance(data, list):
            raise IOError('接口返回异常')
        items, seen = [], set()
        for st in data:
            it = self._station_item(st)
            if it and it['vod_id'] and it['vod_id'] not in seen:
                seen.add(it['vod_id']); items.append(it)
        return items
    def _fetch_list(self, tid, pg, deadline):
        tpl = self._ENDPOINTS.get(tid, self._ENDPOINTS['topvote'])
        items = self._stations(tpl.format(limit=30, offset=(pg - 1) * 30), deadline)
        return items, 999, 9999
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        q = urllib.parse.urlencode({'name': key, 'limit': 30, 'offset': (pg - 1) * 30,
                                    'order': 'votes', 'reverse': 'true', 'hidebroken': 'true'})
        return self._stations('/json/stations/search?' + q, deadline), 999, 9999
    def _detail_from_meta(self, vid, meta):
        if not meta.get('_url'): return None
        vod = dict(meta)
        vod.update({'vod_content': '电台直播流: ' + meta['_url'],
                    'vod_play_from': '电台直播',
                    'vod_play_url': '直播$' + vid})
        return vod
    def _fetch_detail(self, vid, deadline):
        data = self._get_json('/json/stations/byuuid/' + urllib.parse.quote(vid), deadline)
        if not isinstance(data, list) or not data:
            raise IOError('电台不存在或已下线')
        it = self._station_item(data[0])
        if not it: raise IOError('电台无可用直播流')
        self._remember([it])
        vod = dict(it)
        vod['vod_content'] = ' · '.join(x for x in [
            '标签: ' + self._clean(data[0].get('tags')),
            '语言: ' + self._clean(data[0].get('language')),
            '主页: ' + str(data[0].get('homepage') or ''),
            '直播流: ' + it['_url']] if x.split(': ', 1)[-1])
        vod['vod_play_from'] = '电台直播'
        vod['vod_play_url'] = '直播$' + vid
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('http'):
            url, homepage = pid, ''
        else:
            meta = self._meta.get(pid, {})
            url, homepage = meta.get('_url', ''), meta.get('_homepage', '')
            if not url:
                vod = self._fetch_detail(pid, deadline)
                url, homepage = vod.get('_url', ''), vod.get('_homepage', '')
        if not url:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': homepage or self.host + '/',
                    'header': header}
        ok, fmt = self._probe(url, deadline)
        if ok:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt or 'audio/mpeg'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': homepage or url, 'header': header}

