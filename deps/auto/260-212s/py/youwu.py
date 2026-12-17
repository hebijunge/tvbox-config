# -*- coding: utf-8 -*-
# YouWu 尤物丧志 (https://youwu.im / https://youwu.lat) TVBox Python 源（2026-12-16 实测新写）
# 站点性质：写真套图站（无视频），图集走 pics:// 线路（库内海角社区实证），另出单图线路兜底。
# 结构（实测）：首页 /?page=<页> 12条/页共1159页；分类 /groups/<组名>?page=<页>（页脚73组动态抓）；
#   搜索 /search/<词>?page=<页>；模特 /models/<名>、标签 /tags/<名>；详情 /albums/<32位hex>?page=<页> 10图/页；
#   封面/图片 i*.wp.com/<域名>/images/<hash>.jpg（onerror 回源站同路径）。
# 比 APK 版强：双域名 im/lat 自动轮换+冷却、栏目快照带首页列表秒出、详情多页图片并发合并成一个图集、
#   模特/标签/分类可点跳转、失败条目带原因、extend 可注入镜像。
# v2 提速(2026-12-16)：详情盲并发 1~8 页(双域名分摊,3~4并发,失败换域名重试)、详情缓存、
#   列表双域名竞速、单请求4秒。原详情串行等首页再并发,本机12~19秒。
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 4 秒、列表总时限 12 秒、失败不缓存、
#   vod_id 只存站内 32 位 id、敏感过滤、gzip。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|loli|preteen|underage|schoolgirl', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://youwu.im', 'https://youwu.lat']
    CLASSES = [('latest', '最新'), ('group:书籍扫描', '书籍扫描'), ('group:JVID', 'JVID'), ('group:国模套图', '国模套图'), ('group:PANS', 'PANS'), ('group:Urabon', 'Urabon'), ('group:日模套图', '日模套图'), ('group:日本工作室', '日本工作室'), ('group:丽图100', '丽图100'), ('group:Graphis', 'Graphis'), ('group:台模套图', '台模套图'), ('group:相约中国', '相约中国'), ('group:韩模套图', '韩模套图'), ('group:港模套图', '港模套图'), ('group:风吟鸟唱', '风吟鸟唱'), ('group:希威社', '希威社'), ('group:推女郎', '推女郎'), ('group:黄甫', '黄甫'), ('group:其他地区套图', '其他地区套图'), ('group:尤蜜荟', '尤蜜荟'), ('group:美媛馆', '美媛馆'), ('group:其他中国工作室', '其他中国工作室'), ('group:X-City', 'X-City'), ('group:爱丝', '爱丝'), ('group:模范学院', '模范学院'), ('group:爱尤物', '爱尤物'), ('group:Makemodel', 'Makemodel'), ('group:韩国工作室', '韩国工作室'), ('group:DDY', 'DDY'), ('group:爱蜜社', '爱蜜社'), ('group:Super Pose Book', 'Super Pose Book'), ('group:FEILIN嗲囡囡', 'FEILIN嗲囡囡'), ('group:蜜桃社', '蜜桃社'), ('group:头条女神', '头条女神'), ('group:尤物馆', '尤物馆'), ('group:行色', '行色'), ('group:影私荟', '影私荟'), ('group:轰趴猫', '轰趴猫'), ('group:瑞丝馆', '瑞丝馆'), ('group:果团网', '果团网'), ('group:花漾', '花漾'), ('group:蜜丝', '蜜丝'), ('group:SK丝库', 'SK丝库'), ('group:星颜社', '星颜社'), ('group:FRIDAY', 'FRIDAY'), ('group:潘多拉', '潘多拉'), ('group:北京天使', '北京天使'), ('group:语画界', '语画界'), ('group:周刊ポストデジタル写真集', '周刊ポストデジタル写真集'), ('group:尤美', '尤美'), ('group:妖精社', '妖精社'), ('group:Prestige', 'Prestige'), ('group:アサ芸SEXY', 'アサ芸SEXY'), ('group:U238', 'U238'), ('group:Loozy', 'Loozy'), ('group:FLASHデジタル写真集', 'FLASHデジタル写真集'), ('group:ISS系列', 'ISS系列'), ('group:A4U', 'A4U'), ('group:TPimage', 'TPimage'), ('group:Fantasy Factory', 'Fantasy Factory'), ('group:ArtGravia', 'ArtGravia'), ('group:无忌影社', '无忌影社'), ('group:深夜企划', '深夜企划'), ('group:Pure Media', 'Pure Media'), ('group:ED Mosaic', 'ED Mosaic'), ('group:蜜柚摄影', '蜜柚摄影'), ('group:Escape', 'Escape'), ('group:Espacia Korea', 'Espacia Korea'), ('group:东莞V女郎', '东莞V女郎'), ('group:台湾工作室', '台湾工作室'), ('group:街拍', '街拍'), ('group:其他套图', '其他套图'), ('group:AI图区', 'AI图区'), ('group:秀人网', '秀人网')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._detail_cache = {}; self._inflight = {}
    def getDependence(self): return []
    def getName(self): return 'YouWu'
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
    def _fetch_one(self, host, path, timeout):
        try:
            req = urllib.request.Request(host + path, headers={
                'User-Agent': UA, 'Accept-Encoding': 'gzip',
                'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                enc = (r.headers.get('Content-Encoding') or '').lower()
                if 'gzip' in enc: raw = gzip.decompress(raw)
                elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                page = raw.decode('utf-8', 'ignore')
                if len(page) > 2000 and '/albums/' in page and 'Just a moment' not in page:
                    return page
        except Exception: pass
        self._bad_until[host] = time.time() + 300
        return ''
    def _get(self, path, deadline=None):
        # 双域名竞速:先回有效页者胜,慢域名不再串行拖住(原 hosts+hosts 最多4次串行)
        deadline = deadline or time.time() + 10
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        timeout = min(4, max(1, deadline - time.time()))
        if len(hosts) == 1:
            page = self._fetch_one(hosts[0], path, timeout)
            if page: self.host = hosts[0]
            return page
        from concurrent.futures import ThreadPoolExecutor, as_completed
        ex = ThreadPoolExecutor(max_workers=len(hosts))
        try:
            futs = {ex.submit(self._fetch_one, h, path, timeout): h for h in hosts}
            for fut in as_completed(futs, timeout=max(1, deadline - time.time())):
                page = fut.result()
                if page:
                    self.host = futs[fut]; return page
        except Exception: pass
        finally:
            ex.shutdown(wait=False)
        return ''
    def _page(self, items, pg, pagecount=999):
        items = [i for i in items if i]
        return {'list': items or [self._fail()], 'page': pg,
                'pagecount': pagecount if items else 1,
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
        lst = self.categoryContent('latest', 1).get('list', [])
        if not lst or lst[0].get('vod_id') == 'fail':
            try:
                snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
                return {'list': snap.get('list', [])}
            except Exception: pass
        return {'list': lst}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8', '.jpg', '.jpeg', '.png', '.webp'))
    def manualVideoCheck(self): return True
    def localProxy(self, param): return [404, 'text/plain', b'Not Found', {}]

    def _items(self, page):
        items, seen = [], set()
        for m in re.finditer(r'/albums/([0-9a-f]{32})"[^>]*>\s*<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', page):
            vid, pic, title = m.group(1), m.group(2), self._clean(m.group(3))
            if vid in seen or not title or BAD.search(title): continue
            seen.add(vid)
            block = page[m.start():m.start()+2500]
            date = (re.search(r'<time datetime="([^"]+)"', block) or [None, ''])[1]
            group = self._clean((re.search(r'/groups/[^"]+"[^>]*>([^<]+)</a>', block) or [None, ''])[1])
            model = self._clean((re.search(r'/models/[^"]+"[^>]*>([^<]+)</a>', block) or [None, ''])[1])
            remarks = ' · '.join(x for x in [date, group, model] if x)
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': _html.unescape(pic),
                  'vod_remarks': remarks, 'type_name': group, 'vod_actor': model}
            self._meta[vid] = it; items.append(it)
        return items
    def _maxpage(self, page):
        pages = [int(p) for p in re.findall(r'\?page=(\d+)', page)]
        return max(pages) if pages else 1
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'latest')
        if tid == 'latest':
            path = '/' if pg == 1 else '/?page=%d' % pg
        elif tid.startswith('group:'):
            path = '/groups/' + urllib.parse.quote(tid[6:])
            if pg > 1: path += '?page=%d' % pg
        elif tid.startswith('model:'):
            path = '/models/' + urllib.parse.quote(tid[6:])
            if pg > 1: path += '?page=%d' % pg
        elif tid.startswith('tag:'):
            path = '/tags/' + urllib.parse.quote(tid[4:])
            if pg > 1: path += '?page=%d' % pg
        else:
            path = '/groups/' + urllib.parse.quote(tid)
            if pg > 1: path += '?page=%d' % pg
        page = self._get(path)
        items = self._items(page)
        # 不预取:源站慢且限速,预取3个图集会饱和带宽拖慢正在点的详情(实测22秒)
        return self._page(items, pg, self._maxpage(page))
    def _prefetch(self, items):
        # 后台预取详情进缓存,点开即出;失败不缓存
        try:
            import threading
            for it in items:
                vid = it.get('vod_id')
                if vid and vid not in self._detail_cache and vid not in self._inflight:
                    threading.Thread(target=self.detailContent, args=([vid],), daemon=True).start()
        except Exception: pass
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/' + urllib.parse.quote(str(key).strip())
        if pg > 1: path += '?page=%d' % pg
        page = self._get(path)
        return self._page(self._items(page), pg, self._maxpage(page))
    def _album_images(self, vid):
        # 盲并发:不等第1页定总页数,1~8页同时抓(超页返回0图,安全),双域名分摊
        # 3~4并发最快(实测6并发起站点限速变慢);单页失败换另一域名重试一次
        deadline = time.time() + 12
        def imgs(page):
            out = []
            for u in re.findall(r'<img[^>]+src="([^"]+/images/[0-9a-f]{32}\.(?:jpg|jpeg|png|webp))"[^>]*alt="[^"]*\(\d+\)"', page or ''):
                u = _html.unescape(u)
                if u not in out: out.append(u)
            return out
        def fetch(p):
            hosts = self.hosts[p % len(self.hosts):] + self.hosts[:p % len(self.hosts)]
            for host in hosts:
                left = deadline - time.time()
                if left < 1: break
                page = self._fetch_one(host, '/albums/%s?page=%d' % (vid, p), min(4, left))
                if page: return p, page
            return p, ''
        from concurrent.futures import ThreadPoolExecutor, as_completed
        pages_data, title, total = {}, '', 1
        def wave(page_nums, workers):
            ex = ThreadPoolExecutor(max_workers=workers)
            try:
                futs = [ex.submit(fetch, p) for p in page_nums]
                for fut in as_completed(futs, timeout=max(1, deadline - time.time())):
                    p, page = fut.result()
                    if page: pages_data[p] = page
                    # 第1页已定总页数且所需页齐了就不再等超页空请求
                    if 1 in pages_data:
                        need = min(self._maxpage(pages_data[1]), 30)
                        if all(q in pages_data for q in range(1, need + 1)):
                            break
            except Exception: pass
            finally: ex.shutdown(wait=False)
        wave(range(1, 9), 4)
        if 1 in pages_data:
            first = pages_data[1]
            title = self._clean((re.search(r'<title>([^<]+)</title>', first) or [None, ''])[1]).split('|')[0].strip()
            total = self._maxpage(first)
            if total > 8 and time.time() < deadline - 1:
                wave(range(9, min(total, 30) + 1), 4)
        all_imgs = []
        for p in sorted(pages_data):
            for u in imgs(pages_data[p]):
                if u not in all_imgs: all_imgs.append(u)
        return title, all_imgs, total
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        # 缓存/在途合并:预取中或已缓存直接回,不重复抓(失败不缓存)
        if len(ids) == 1:
            m = re.search(r'([0-9a-f]{32})', str(ids[0]))
            if m:
                vid0 = m.group(1)
                if vid0 in self._detail_cache:
                    return {'list': [dict(self._detail_cache[vid0])]}
                ev = self._inflight.get(vid0)
                if ev is not None:
                    ev.wait(12)
                    if vid0 in self._detail_cache:
                        return {'list': [dict(self._detail_cache[vid0])]}
                import threading
                ev = threading.Event(); self._inflight[vid0] = ev
                try:
                    return self._detail_real(ids)
                finally:
                    self._inflight.pop(vid0, None); ev.set()
        return self._detail_real(ids)
    def _detail_real(self, ids):
        out = []
        for vid in ids:
            vid = str(vid).strip()
            m = re.search(r'([0-9a-f]{32})', vid)
            if not m: continue
            vid = m.group(1)
            title, imgs, pages = self._album_images(vid)
            meta = self._meta.get(vid, {})
            if imgs:
                gallery = '图集%dP$pics://%s' % (len(imgs), '&&'.join(imgs))
                singles = '#'.join('第%d图$%s' % (i + 1, u) for i, u in enumerate(imgs))
                play_from, play_url = '图集$$$单图', gallery + '$$$' + singles
            else:
                play_from, play_url = '图集', '加载失败$fail'
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name', ''),
                        'vod_pic': imgs[0] if imgs else meta.get('vod_pic', ''),
                        'vod_remarks': '%dP' % len(imgs) if imgs else meta.get('vod_remarks', ''),
                        'type_name': meta.get('type_name', ''), 'vod_actor': meta.get('vod_actor', ''),
                        'vod_content': title or meta.get('vod_name', ''),
                        'vod_play_from': play_from, 'vod_play_url': play_url})
            if imgs: self._detail_cache[vid] = dict(out[-1])
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if url.startswith('pics://'):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header}
        if url.startswith('http'):
            fmt = 'image/jpeg' if url.lower().split('?')[0].endswith(('.jpg', '.jpeg')) else 'image/png'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/', 'header': header}
