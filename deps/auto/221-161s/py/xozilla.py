# -*- coding: utf-8 -*-
# Xozilla (https://www.xozilla.com) TVBox Python 源（2026-12-16 实测新写）
# 结构：KVS：最新 /latest-updates/ 分类 /categories/<slug>/ 搜索 /search/<词>/，翻页 /<页>/，详情 /videos/<id>/<slug>/ flashvars video_url/video_alt_url get_file mp4
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒总时限 12 秒、
# 失败条目、失败不缓存、敏感过滤、gzip、extend 镜像、栏目快照带首页列表、
# 真直链门禁（parse:0 前验媒体头，验不过降级 parse:1）。
# 2026-12-16 修 parse=1/慢：详情把 get_file 直链 base64 编进集数 id，
#   player 零请求直接 parse=0（旧 ep 无直链才抓页，页缓存 5 分钟）；
#   _get 最多 2 次尝试防 428 限流连打，单请求 4 秒，探活只验非标准直链。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|loli|teen|preteen|underage|schoolgirl|student|stepmom|stepsister|stepdad', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://www.xozilla.com','https://xozilla.com']
    CLASSES = [('latest-updates','最新'),('most-popular','最热'),('top-rated','高分'),('categories/asian','亚洲'),('categories/japanese','日本'),('categories/milf','熟女'),('categories/amateur','素人'),('categories/lesbian','女同'),('categories/anal','肛交'),('categories/big-tits','大胸'),('categories/blonde','金发'),('categories/mature','成熟')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._play_cache = {}; self._page_cache = {}
    def getDependence(self): return []
    def getName(self): return 'Xozilla'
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
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _get(self, path, deadline=None):
        hit = self._page_cache.get(path)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        deadline = deadline or time.time() + 11
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        # 站点间歇 428/503/挂死：短超时 fresh 重试 3 次（www,www,裸域），
        # 成功通常 1-2 秒；连打间隔 0.6 秒防限流加重（2026-12-16 实测）
        seq = [hosts[0], hosts[0]] + hosts[1:2]
        for _att, host in enumerate(seq):
            if _att and deadline - time.time() > 4:
                time.sleep(0.6)
            remain = deadline - time.time()
            if remain <= 0.3: break
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/',
                    'Connection': 'close'})
                with urllib.request.urlopen(req, timeout=max(0.5, min(3.5, remain))) as r:
                    raw = r.read()
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    page = raw.decode('utf-8', 'ignore')
                    if len(page) > 2000 and 'Just a moment' not in page:
                        self.host = host
                        self._page_cache[path] = (time.time(), page)
                        return page
            except Exception: pass
            self._bad_until[host] = time.time() + 30
        return ''
    def _page(self, items, pg):
        items = [i for i in items if i]
        return {'list': items or [self._fail()], 'page': pg, 'pagecount': 999 if items else 1,
                 'limit': len(items), 'total': 9999 if items else 0}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class'):
                return {'class': snap['class'], 'filters': {}, 'list': snap.get('list', [])}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                 'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        return {'list': self.categoryContent(self.CLASSES[0][0], 1).get('list', [])}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=2) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                return head.startswith(b'#EXTM3U') or b'ftyp' in head[:16] or 'video' in ct or 'mpegurl' in ct
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8', '.mov', '.mkv'))
    def manualVideoCheck(self): return True
    def localProxy(self, param): return [404, 'text/plain', b'Not Found', {}]

    def _items(self, page):
        items, seen = [], set()
        for m in re.finditer(r'href="https://(?:www\.)?xozilla\.com/videos/(\d+)/([a-z0-9-]+)/"', page):
            vid = '%s/%s' % (m.group(1), m.group(2))
            if vid in seen: continue
            seen.add(vid)
            block = page[m.start():m.start()+6000]
            title = self._clean((re.search(r'title="([^"]+)"', block) or [None,''])[1]) or m.group(2).replace('-',' ').title()
            pic = (re.search(r'(?:data-original|data-src|thumb)="(https://[^"]+\.jpg[^"]*)"', block) or [None,''])[1]
            dur = (re.search(r'(\d+:\d+(?::\d+)?)', block) or [None,''])[1]
            if BAD.search(title): continue
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': dur}
            self._meta[vid] = it; items.append(it)
        return items[:60]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'latest-updates').strip('/')
        path = '/%s/' % tid if pg == 1 else '/%s/%d/' % (tid, pg)
        return self._page(self._items(self._get(path)), pg)
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        if not str(key or '').strip() or BAD.search(str(key)):
            return self._page([], pg)
        path = '/search/%s/' % urllib.parse.quote(str(key).replace(' ','-'))
        if pg > 1: path += '%d/' % pg
        return self._page(self._items(self._get(path)), pg)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            page = self._get('/videos/%s/' % vid.strip('/'))
            title = self._clean((re.search(r'property="og:title" content="([^"]+)"', page) or [None,''])[1])
            pic = (re.search(r'property="og:image" content="([^"]+)"', page) or [None,''])[1]
            meta = self._meta.get(vid, {})
            if BAD.search(title or meta.get('vod_name', '')):
                out.append({'vod_id': vid, 'vod_name': '该内容已被过滤', 'vod_pic': '',
                            'vod_remarks': '', 'vod_play_from': '播放',
                            'vod_play_url': '播放$%s|video_url' % vid})
                continue
            lines, urls = [], []
            for key in ('video_url', 'video_alt_url', 'video_alt_url2'):
                m = re.search(key + r":\s*'([^']+)'", page)
                t = re.search(key + r"_text:\s*'([^']+)'", page)
                if m:
                    label = t.group(1) if t else key
                    direct = _html.unescape(m.group(1)).replace('\\/', '/')
                    # 直链编进集数 id：player 零请求 parse=0，不再重复抓页/探活
                    enc = base64.urlsafe_b64encode(direct.encode()).decode().rstrip('=')
                    lines.append(label); urls.append('%s$%s|%s|%s' % (label, vid, key, enc))
                    self._play_cache[(vid, key)] = (time.time(), direct)
            if not lines: lines, urls = ['播放'], ['播放$%s|video_url' % vid]
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name',''),
                        'vod_pic': pic or meta.get('vod_pic',''), 'vod_remarks': meta.get('vod_remarks',''),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        parts = str(id).split('|')
        vid = parts[0]
        key = parts[1] if len(parts) > 1 else 'video_url'
        referer = self.host + '/videos/' + vid.strip('/') + '/'
        header = {'User-Agent': UA, 'Referer': referer}
        url = ''
        if len(parts) > 2 and parts[2]:
            try:
                enc = parts[2] + '=' * (-len(parts[2]) % 4)
                url = base64.urlsafe_b64decode(enc.encode()).decode()
            except Exception:
                url = ''
        if not url:
            hit = self._play_cache.get((vid, key))
            if hit and time.time() - hit[0] < 1800:
                url = hit[1]
        if not url:
            # 旧 ep/详情失败时抓页，两轮间隔 2.5 秒避开 428 限流窗口
            for _round in range(2):
                if _round:
                    time.sleep(2.5)
                    self._page_cache.pop('/videos/%s/' % vid.strip('/'), None)
                    self._bad_until.clear()
                page = self._get('/videos/%s/' % vid.strip('/'))
                for k in [key or 'video_url', 'video_alt_url', 'video_url']:
                    m = re.search(k + r":\s*'([^']+)'", page)
                    if m: url = _html.unescape(m.group(1)).replace('\\/', '/'); break
                if url: break
        if url and url.startswith('http'):
            # get_file/*.mp4 是本站标准直链，直接 parse=0 不探活（探活慢且易限流）；
            # 非标准地址才验媒体头，验不过降级 parse=1 兜底
            if '/get_file/' in url or url.split('?')[0].endswith(('.mp4', '.m3u8')):
                fmt = 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
            if self._probe_media(url, header):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': referer, 'header': header, 'format': 'video/mp4'}
