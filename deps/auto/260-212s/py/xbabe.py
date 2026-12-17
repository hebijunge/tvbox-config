# -*- coding: utf-8 -*-
# XBabe (https://xbabe.com) TVBox Python 源（2026-12-16 实测新写）
# 结构：KVS 变体：首页 /<页>/ 分类 /categories/videos/<slug>/ 搜索 /search/?q=<词>，详情 /videos/<slug>/ 内 get_file 多清晰度 mp4（trailer 过滤）
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒总时限 12 秒、
# 失败条目、失败不缓存、敏感过滤、gzip、extend 镜像、栏目快照带首页列表、
# 真直链门禁（parse:0 前验媒体头，验不过降级 parse:1）。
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
    HOSTS = ['https://www.xbabe.com','https://xbabe.com','http://www.xbabe.com','http://xbabe.com']
    CLASSES = [('home','最新'),('mom','妈妈'),('milf','熟女'),('mature','成熟'),('japanese','日本'),('anal','肛交'),('big-tits','大胸'),('big-ass','大臀'),('solo-girl','独奏'),('erotic','情色'),('bbw','丰满'),('hd','高清')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._play_cache = {}
    def getDependence(self): return []
    def getName(self): return 'XBabe'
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
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        for host in hosts + hosts + hosts:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read()
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    page = raw.decode('utf-8', 'ignore')
                    if len(page) > 2000 and 'Just a moment' not in page:
                        self.host = host; return page
            except Exception: pass
            self._bad_until[host] = time.time() + 600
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
            with urllib.request.urlopen(req, timeout=5) as r:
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
        for m in re.finditer(r'href="https://(?:www\.)?xbabe\.com/videos/([a-z0-9-]+)/"', page):
            vid = m.group(1)
            if vid in seen: continue
            seen.add(vid)
            block = page[m.start():m.start()+1500]
            title = self._clean((re.search(r'class="title">([^<]+)<', block) or [None,''])[1]) or vid.replace('-',' ').title()
            pic = (re.search(r'data-original="(https://[^"]+\.jpg)"', block) or [None,''])[1]
            dur = (re.search(r'class="duration">([\d:]+)<', block) or [None,''])[1]
            if BAD.search(title): continue
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': dur}
            self._meta[vid] = it; items.append(it)
        return items[:60]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'home')
        if tid == 'home':
            path = '/' if pg == 1 else '/%d/' % pg
        else:
            path = '/categories/videos/%s/' % tid
            if pg > 1: path += '%d/' % pg
        return self._page(self._items(self._get(path)), pg)
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/?q=' + urllib.parse.quote(str(key))
        if pg > 1: path += '&page=%d' % pg
        return self._page(self._items(self._get(path)), pg)
    def _srcs(self, page):
        out = []
        for u in re.findall(r'https://(?:www\.)?xbabe\.com/get_file/[^"\' ]+\.mp4/[^"\' ]*', page):
            if 'trailer' in u: continue
            m = re.search(r'_(\d+p)\.mp4', u)
            label = m.group(1) if m else '原画'
            if label not in [l for l, _ in out]: out.append((label, _html.unescape(u)))
        return out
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
            srcs = self._srcs(page)
            lines = [l for l, _ in srcs] or ['播放']
            urls = ['%s$%s|%s' % (l, vid, l) for l in lines]
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name',''),
                        'vod_pic': pic or meta.get('vod_pic',''), 'vod_remarks': meta.get('vod_remarks',''),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        vid, _, label = str(id).partition('|')
        referer = self.host + '/videos/' + vid.strip('/') + '/'
        header = {'User-Agent': UA, 'Referer': referer}
        srcs = self._srcs(self._get('/videos/%s/' % vid.strip('/')))
        url = ''
        for l, u in srcs:
            if l == (label or flag): url = u; break
        if not url and srcs: url = srcs[0][1]
        if url and self._probe_media(url, header):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': referer, 'header': header, 'format': 'video/mp4'}
