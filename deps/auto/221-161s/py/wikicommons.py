# -*- coding: utf-8 -*-
# Wikimedia Commons 图集型 TVBox Python 源 (2026-12-16 实测新写, 只 GET 公开免费内容)
# 结构: commons.wikimedia.org/w/api.php; 栏目走 generator=categorymembers(gcmtype=file, continue token 翻页),
#   搜索走 generator=search(gsrnamespace=6), 搜索繁忙时降级同名分类; vod_id 只存 pageid; 封面 imageinfo
#   thumburl(400宽); 详情主图(1200宽)+同分类相关图拼 pics:// 图集线(&& 连接, 库内海角/YouWu 实证)与单图线。
# 骨架: 继承 base.spider 三级导入、移动 UA、单请求 5 秒/总 12 秒、失败条目带原因、失败不缓存、
#   敏感过滤、gzip、extend 注入镜像 host、栏目快照带 homeContent.list 封面非空、单图 _probe 验图片魔数、
#   header dict、localProxy 四项。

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
    HOSTS = ['https://commons.wikimedia.org']
    CLASSES = [('cat:Featured pictures on Wikimedia Commons', '精选图片'), ('cat:Mountains', '山岳'), ('cat:Landscapes', '风景'), ('cat:Cats', '猫咪'), ('cat:Flowers', '花卉'), ('cat:Architecture', '建筑'), ('cat:Astronomy', '天文'), ('cat:Sunsets', '日落')]
    SNAPSHOT = [{'vod_id': '176106555', 'vod_name': '14 highest mountains on Earth', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/aa/14_highest_mountains_on_Earth.png/500px-14_highest_mountains_on_Earth.png', 'vod_remarks': '1000x800 · png', 'type_name': 'Mountains', '_cat': 'Mountains', '_url': 'https://upload.wikimedia.org/wikipedia/commons/a/aa/14_highest_mountains_on_Earth.png'}, {'vod_id': '113090152', 'vod_name': 'DRy A, Time For What', 'vod_pic': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/DRy_A%2C_Time_For_What.jpg/500px-DRy_A%2C_Time_For_What.jpg', 'vod_remarks': '4260x2826 · jpeg', 'type_name': 'Landscapes', '_cat': 'Landscapes', '_url': 'https://upload.wikimedia.org/wikipedia/commons/8/86/DRy_A%2C_Time_For_What.jpg'}]
    FALLBACK_PIC = 'https://commons.wikimedia.org/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        for s in self.SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return 'Wikimedia图集'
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

    # Wikimedia 机器人政策: 移动 UA 会被 429, 必须用描述型 UA (2026-12-16 实测)
    UA_OVERRIDE = 'TVBoxSpider/1.0 (personal TVBox source; contact via app) Python-urllib'
    def _api(self, params, deadline):
        params = dict(params); params.update({'action': 'query', 'format': 'json'})
        data = self._get_json('/w/api.php?' + urllib.parse.urlencode(params), deadline)
        if isinstance(data, dict) and data.get('error'):
            raise IOError(str((data['error'] or {}).get('info') or data['error'].get('code') or 'API 错误')[:80])
        return data
    def _img_items(self, data, cat=''):
        pages = ((data.get('query') or {}).get('pages') or {})
        items = []
        for page in sorted(pages.values(), key=lambda p: p.get('index', 9999)):
            info = (page.get('imageinfo') or [{}])[0]
            mime = info.get('mime') or ''
            if not mime.startswith('image/') or mime == 'image/svg+xml':
                continue
            title = self._clean(re.sub(r'^File:', '', page.get('title') or ''))
            name = re.sub(r'\.(jpe?g|png|gif|webp|tiff?)$', '', title, flags=re.I)
            if not name or BAD.search(name):
                continue
            pic = info.get('thumburl') or info.get('url') or ''
            if not pic:
                continue
            remarks = ' · '.join(x for x in [
                ('%sx%s' % (info['width'], info['height'])) if info.get('width') else '',
                mime.replace('image/', '')] if x)
            items.append({'vod_id': str(page.get('pageid') or ''), 'vod_name': name[:80],
                          'vod_pic': pic, 'vod_remarks': remarks,
                          'type_name': cat or '图片',
                          '_url': info.get('url') or pic, '_thumb': pic, '_cat': cat})
        return items
    def _fetch_list(self, tid, pg, deadline):
        cat = tid[4:] if tid.startswith('cat:') else tid
        params = {'generator': 'categorymembers', 'gcmtitle': 'Category:' + cat,
                  'gcmtype': 'file', 'gcmlimit': '30', 'prop': 'imageinfo',
                  'iiprop': 'url|mime|size', 'iiurlwidth': '400'}
        data = None
        for _ in range(pg):  # continue token 逐页推进, 总时限内
            data = self._api(params, deadline)
            cont = (data.get('continue') or {}).get('gcmcontinue')
            if not cont:
                break
            params['gcmcontinue'] = cont
        items = self._img_items(data, cat)
        if not items:
            raise IOError('分类 %s 暂无图片' % cat)
        has_next = bool((data.get('continue') or {}).get('gcmcontinue'))
        return items, (pg + 1 if has_next else pg), 9999
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        try:
            data = self._api({'generator': 'search', 'gsrsearch': key + ' filetype:bitmap',
                              'gsrnamespace': '6', 'gsrlimit': '30',
                              'gsroffset': str((pg - 1) * 30), 'prop': 'imageinfo',
                              'iiprop': 'url|mime|size', 'iiurlwidth': '400'}, deadline)
            items = self._img_items(data, '搜索')
            if items:
                return items, 999, 9999
            raise IOError('未找到图片: ' + key)
        except IOError as e:
            # 搜索服务繁忙时降级: 按同名分类取图 (如 mountain -> Category:Mountains)
            for cand in (key.title(), key.title() + 's'):
                try:
                    return self._fetch_list('cat:' + cand, pg, deadline)
                except Exception:
                    continue
            raise e
    def _detail_from_meta(self, vid, meta):
        if not meta.get('_url'): return None
        vod = dict(meta)
        vod.update({'vod_content': 'Wikimedia Commons 公开图片',
                    'vod_play_from': '图集$$$单图',
                    'vod_play_url': '图集1P$pics://%s$$$第1图$%s' % (meta['_url'], meta['_url'])})
        return vod
    def _fetch_detail(self, vid, deadline):
        data = self._api({'pageids': vid, 'prop': 'imageinfo',
                          'iiprop': 'url|mime|size', 'iiurlwidth': '1200'}, deadline)
        items = self._img_items(data, self._meta.get(vid, {}).get('_cat', ''))
        if not items:
            raise IOError('图片不存在或格式不支持')
        main = items[0]
        gallery = [main['_thumb'] or main['_url']]
        cat = main.get('_cat') or self._meta.get(vid, {}).get('_cat', '')
        if cat:  # 同分类相关图拼成图集, 失败只出单图不空白
            try:
                rel, _, _ = self._fetch_list('cat:' + cat, 1, deadline)
                for it in rel:
                    u = it.get('_thumb') or it.get('_url')
                    if u and u not in gallery:
                        gallery.append(u)
                    if len(gallery) >= 20:
                        break
            except Exception:
                pass
        self._remember([main])
        vod = dict(main)
        vod['vod_content'] = 'Wikimedia Commons 公开图片 · 原图: ' + main['_url']
        vod['vod_play_from'] = '图集$$$单图'
        vod['vod_play_url'] = ('图集%dP$pics://%s$$$%s' % (
            len(gallery), '&&'.join(gallery),
            '#'.join('第%d图$%s' % (i + 1, u) for i, u in enumerate(gallery))))
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('pics://'):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        if pid.startswith('http'):
            ok, fmt = self._probe(pid, deadline)
            if ok and fmt.startswith('image/'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/', 'header': header}

