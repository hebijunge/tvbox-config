# -*- coding: utf-8 -*-
# Wikimedia Commons 时尚/人像视频 TVBox Python 源 (2026-12-16 实测新写, 公开免费)
# 结构: commons.wikimedia.org/w/api.php generator=search(gsrsearch=<词> filetype:video, gsroffset 翻页),
#   imageinfo url(webm/ogv/mp4 直链)+thumburl 封面; 详情 pageids 取直链。描述型 UA 防 429。
# 骨架: 继承 base 三级导入、5秒/12秒、失败条目、失败不缓存、vod_id 存 pageid、敏感过滤、
#   gzip、extend 镜像、快照带 homeContent.list、直链门禁、header dict、localProxy 四项。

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
SNAPSHOT = [{'vod_id': '57950986', 'vod_name': 'Amsterdam Fashion Week - Aftermovie', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/dd/Amsterdam_Fashion_Week_-_Aftermovie.webm/500px-Amsterdam_Fashion_Week_-_Aftermovie.webm.jpg', 'vod_remarks': '2:31 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/d/dd/Amsterdam_Fashion_Week_-_Aftermovie.webm'}, {'vod_id': '40929214', 'vod_name': 'Holland the next fashion hub', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c9/Holland_the_next_fashion_hub.webm/500px-Holland_the_next_fashion_hub.webm.jpg', 'vod_remarks': '2:24 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/c/c9/Holland_the_next_fashion_hub.webm'}, {'vod_id': '85199980', 'vod_name': 'Fashion Magazine', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2d/Fashion_Magazine.webm/500px-Fashion_Magazine.webm.jpg', 'vod_remarks': '3:28 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/2/2d/Fashion_Magazine.webm'}, {'vod_id': '145138910', 'vod_name': 'Typical fashion in California - 1925', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/3/3f/Typical_fashion_in_California_-_1925.webm/500px-Typical_fashion_in_California_-_1925.webm.jpg', 'vod_remarks': '0:16 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/3/3f/Typical_fashion_in_California_-_1925.webm'}, {'vod_id': '178705515', 'vod_name': 'Shenzhen Original Fashion Week', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7e/Shenzhen_Original_Fashion_Week.webm/500px-Shenzhen_Original_Fashion_Week.webm.jpg', 'vod_remarks': '0:01 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/7/7e/Shenzhen_Original_Fashion_Week.webm'}, {'vod_id': '48855449', 'vod_name': 'Discussion of Fashion Brand at the Reykjavík Art Museum', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/6/69/Discussion_of_Fashion_Brand_at_the_Reykjav%C3%ADk_Art_Museum.webm/500px-Discussion_of_Fashion_Brand_at_the_Reykjav%C3%ADk_Art_Museum.webm.jpg', 'vod_remarks': '2:13 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/6/69/Discussion_of_Fashion_Brand_at_the_Reykjav%C3%ADk_Art_Museum.webm'}, {'vod_id': '85196721', 'vod_name': '(Fashion film) THYREN 2018 SPIRNG - SUMMER COLLECTION Fashion Ad Film (feat.Juli', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2e/%28Fashion_film%29_THYREN_2018_SPIRNG_-_SUMMER_COLLECTION_Fashion_Ad_Film_%28feat.Julia_Ratner%29.webm/500px-%28Fashion_film%29_THYREN_2018_SPIRNG_-_SUMMER_COLLECTION_Fashion_Ad_Film_%28feat.Julia_Ratner%29.webm.jpg', 'vod_remarks': '0:42 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/2/2e/%28Fashion_film%29_THYREN_2018_SPIRNG_-_SUMMER_COLLECTION_Fashion_Ad_Film_%28feat.Julia_Ratner%29.webm'}, {'vod_id': '80235722', 'vod_name': 'Lifestyle and fashion of the 1900s', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ed/Lifestyle_and_fashion_of_the_1900s.webm/500px-Lifestyle_and_fashion_of_the_1900s.webm.jpg', 'vod_remarks': '8:56 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/e/ed/Lifestyle_and_fashion_of_the_1900s.webm'}, {'vod_id': '45818178', 'vod_name': 'Ethical fashion show berlin 2012', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d3/Ethical_fashion_show_berlin_2012.webm/500px-Ethical_fashion_show_berlin_2012.webm.jpg', 'vod_remarks': '2:23 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/d/d3/Ethical_fashion_show_berlin_2012.webm'}, {'vod_id': '71566102', 'vod_name': 'Melt Swim Fashion Video Summer 2013', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f8/Melt_Swim_Fashion_Video_Summer_2013.webm/500px-Melt_Swim_Fashion_Video_Summer_2013.webm.jpg', 'vod_remarks': '1:50 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/f/f8/Melt_Swim_Fashion_Video_Summer_2013.webm'}, {'vod_id': '66530446', 'vod_name': 'Fashion Show in Oman Qurum garden for oman national day', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/5/50/Fashion_Show_in_Oman_Qurum_garden_for_oman_national_day.webm/500px-Fashion_Show_in_Oman_Qurum_garden_for_oman_national_day.webm.jpg', 'vod_remarks': '3:54 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/5/50/Fashion_Show_in_Oman_Qurum_garden_for_oman_national_day.webm'}, {'vod_id': '140142781', 'vod_name': 'Einde Wiki Loves Fashion 2023 en bekendmaking winnaar schrijfchallenge', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/78/Einde_Wiki_Loves_Fashion_2023_en_bekendmaking_winnaar_schrijfchallenge.webm/500px-Einde_Wiki_Loves_Fashion_2023_en_bekendmaking_winnaar_schrijfchallenge.webm.jpg', 'vod_remarks': '1:17 · webm', 'type_name': '时尚视频', '_url': 'https://upload.wikimedia.org/wikipedia/commons/7/78/Einde_Wiki_Loves_Fashion_2023_en_bekendmaking_winnaar_schrijfchallenge.webm'}]

class Spider(_BaseSpider):
    HOSTS = ['https://commons.wikimedia.org']
    CLASSES = [('fashion', '时尚'), ('portrait woman', '女性人像'), ('selfie', '自拍'), ('fashion model', '模特'), ('beauty pageant', '选美'), ('fashion week', '时装周')]
    NAME = '维基时尚视频'
    UA_OVERRIDE = 'TVBoxSpider/1.0 (personal TVBox source; contact via app) Python-urllib'
    FALLBACK_PIC = 'https://commons.wikimedia.org/favicon.ico'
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

    def _api(self, params, deadline):
        params = dict(params); params.update({'action': 'query', 'format': 'json'})
        data = self._get_json('/w/api.php?' + urllib.parse.urlencode(params), deadline)
        if isinstance(data, dict) and data.get('error'):
            raise IOError(str((data['error'] or {}).get('info') or 'API 错误')[:80])
        return data
    def _items(self, data):
        pages = ((data.get('query') or {}).get('pages') or {})
        items = []
        for page in sorted(pages.values(), key=lambda p: p.get('index', 9999)):
            info = (page.get('imageinfo') or [{}])[0]
            mime = info.get('mime') or ''
            if not mime.startswith('video/'): continue
            title = self._clean(re.sub(r'^File:', '', page.get('title') or ''))
            name = re.sub(r'\.(webm|ogv|mp4|mov)$', '', title, flags=re.I)
            if not name or BAD.search(name): continue
            pic = info.get('thumburl') or ''
            url = (info.get('url') or '').split('?')[0]
            if not pic or not url: continue
            dur = int(info.get('duration') or 0)
            items.append({'vod_id': str(page.get('pageid') or ''), 'vod_name': name[:80],
                          'vod_pic': pic.split('?')[0],
                          'vod_remarks': ('%d:%02d · ' % (dur // 60, dur % 60) if dur else '') + mime.replace('video/', ''),
                          'type_name': '时尚视频', '_url': url})
        return items
    def _fetch_list(self, tid, pg, deadline):
        try:
            return self._fetch_list_once(tid, pg, deadline)
        except IOError as e:
            if 'busy' in str(e).lower() and time.time() + 3 < deadline:
                time.sleep(2)
                return self._fetch_list_once(tid, pg, deadline)
            raise
    def _fetch_list_once(self, tid, pg, deadline):
        data = self._api({'generator': 'search', 'gsrsearch': tid + ' filetype:video',
                          'gsrnamespace': '6', 'gsrlimit': '30',
                          'gsroffset': str((pg - 1) * 30), 'prop': 'imageinfo',
                          'iiprop': 'url|mime|size', 'iiurlwidth': '400'}, deadline)
        items = self._items(data)
        if not items: raise IOError('暂无视频: ' + tid)
        has_next = bool((data.get('continue') or {}).get('gsroffset'))
        return items, pg + 1 if has_next else pg, 9999
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        data = self._api({'pageids': vid, 'prop': 'imageinfo',
                          'iiprop': 'url|mime|size', 'iiurlwidth': '800'}, deadline)
        items = self._items(data)
        if not items: raise IOError('视频不存在')
        main = items[0]; self._remember([main])
        vod = dict(main)
        vod.update({'vod_content': 'Wikimedia Commons 公开视频',
                    'vod_play_from': '维基直链', 'vod_play_url': '播放$' + main['_url']})
        return vod
    def _play(self, flag, pid, deadline):
        return self._play_direct(pid, deadline)
