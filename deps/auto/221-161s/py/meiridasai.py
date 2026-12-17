# -*- coding: utf-8 -*-
# 每日大赛 (mrds66.com 系轮换域名) TVBox Python 源（2026-12-16 实测新写）
# 依据：库内 references/danyuan/每日大赛.py 打法（article 卡片、loadBannerDirect 封面、
#   DPlayer data-config video.url 签名 m3u8、/category/<slug>/<页>/、/search/<词>/<页>/），
#   按升级版骨架重写：继承 base 三级导入、移动 UA、单请求 5 秒/总时限 12 秒、失败条目、
#   失败不缓存、vod_id 只存站内数字 id、敏感分类/标题过滤、gzip、extend 镜像、
#   栏目快照带首页列表、真直链门禁、parse:1 兜底。封面 AES-CBC 加密走 localProxy 解密（key/iv 从站方前端 JS 现抠不写死）；集 id 只存站内 id，
#   播放时现取签名 URL，video/video_h265 双线路；真 pagecount（page-info）。不用 verify=False。
# 结构（实测）：入口域名轮换跳转到当前镜像；栏目 /category/<slug>/ 翻页 /category/<slug>/<页>/；
#   首页 / 翻页 /page/<页>/；搜索 /search/<词>/ 翻页 /search/<词>/<页>/；详情 /archives/<数字id>/，
#   多个 .dplayer 的 data-config JSON 里 video.url 为签名 m3u8（auth_key 时效，播放时实时解析不缓存）。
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生妹|loli|preteen|underage|schoolgirl', re.I)
SKIP_CAT = {'xazd', 'lqdp'}  # 校园学生/猎奇重口不进壳
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://d3gbed2ley04jq.gsinnvkkh.cc', 'https://www.mrds66.com',
             'https://mrdsa1.com', 'https://mrdsa2.com', 'https://mrdsk.com']
    CLASSES = [('latest', '最新'), ('mrds', '每日大赛'), ('ztds', '主题大赛'),
               ('rstt', '热搜吃瓜'), ('blyp', '必撸大赛'), ('fctg', '反差泄密'),
               ('mhds', '网红黑料'), ('jdsj', 'AV看片'), ('mxwh', '明星大赛'),
               ('smdh', '动漫之家'), ('dypd', '影视国漫'), ('mtds', 'cos写真'),
               ('ysds', '声控ASMR'), ('czds', '寸止挑战'), ('hjds', '混剪PMV'),
               ('tgds', '原创投稿'), ('omjp', '欧美精品'), ('qwcs', '全网参赛'),
               ('aijc', 'AI剧场')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._aes = None; self._aes_at = 0
    def getDependence(self): return []
    def getName(self): return '每日大赛'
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
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why, 'vod_pic': '',
                'vod_remarks': '下拉刷新重试'}
    def _get(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        for host in hosts:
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
                    if len(page) > 2000 and ('/archives/' in page or '每日大赛' in page) \
                            and 'Just a moment' not in page:
                        final = r.geturl()
                        self.host = '%s://%s' % (urllib.parse.urlparse(final).scheme,
                                                 urllib.parse.urlparse(final).netloc)
                        if self.host not in self.hosts:
                            self.hosts.insert(0, self.host)
                        return page
            except Exception: pass
            self._bad_until[host] = time.time() + 600
        return ''
    def _page(self, items, pg, pagecount=1):
        items = [i for i in items if i]
        pagecount = max(1, int(pagecount or 1))
        return {'list': items or [self._fail()], 'page': pg,
                'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': len(items) * pagecount if items else 0}
    def _pagecount(self, page):
        m = re.search(r'page-info">\s*\d+\s*/\s*(\d+)', page or '')
        if m: return int(m.group(1))
        nav = re.search(r'<ul class="page-navigator".*?</ul>', page or '', re.S)
        if nav:
            nums = [int(n) for n in re.findall(r'/(\d+)/["\']', nav.group(0))]
            if nums: return max(nums)
        return 1
    def _proxy_img(self, url):
        if not url: return ''
        b64 = base64.b64encode(url.encode()).decode()
        try: base = self.getProxyUrl()
        except Exception: base = 'http://127.0.0.1:9978/proxy?do=py'
        return base + ('&' if '?' in base else '?') + 'type=img&url=' + urllib.parse.quote(b64)
    def _snap(self):
        try:
            return json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
        except Exception:
            return {}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        snap = self._snap()
        if snap.get('class'):
            return {'class': snap['class'], 'filters': {}, 'list': [dict(i, vod_pic=self._proxy_img(i.get('vod_pic',''))) for i in snap.get('list', [])]}
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        lst = self.categoryContent('latest', 1).get('list', [])
        if not lst or lst[0].get('vod_id') == 'fail':
            return {'list': [dict(i, vod_pic=self._proxy_img(i.get('vod_pic',''))) for i in self._snap().get('list', [])]}
        return {'list': lst}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8'))
    def manualVideoCheck(self): return True

    def _items(self, page):
        items, seen = [], set()
        for block in re.findall(r'<article.*?</article>', page, re.S):
            m = re.search(r'/archives/(\d+)/', block)
            if not m: continue
            vid = m.group(1)
            if vid in seen: continue
            title = self._clean((re.search(r'post-card-title[^>]*>([^<]+)<', block) or [None, ''])[1])
            if not title or BAD.search(title): continue
            pic = (re.search(r"loadBannerDirect\('([^']+)'", block) or [None, ''])[1]
            if not pic:
                pic = (re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', block) or [None, ''])[1]
            date = (re.search(r'datePublished" content="([0-9-]+)', block) or [None, ''])[1]
            seen.add(vid)
            raw_pic = _html.unescape(pic)
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': self._proxy_img(raw_pic),
                  'vod_remarks': date}
            self._meta[vid] = dict(it, _raw_pic=raw_pic); items.append(it)
        return items
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'latest')
        if tid == 'latest':
            path = '/' if pg == 1 else '/page/%d/' % pg
        elif tid.startswith('tag:'):
            path = '/tag/' + urllib.parse.quote(tid[4:]) + '/'
            if pg > 1: path += '%d/' % pg
        else:
            path = '/category/%s/' % tid
            if pg > 1: path += '%d/' % pg
        page = self._get(path)
        if not page: return self._page([], pg)
        return self._page(self._items(page), pg, self._pagecount(page))
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/%s/' % urllib.parse.quote(str(key or ''))
        if pg > 1: path += '%d/' % pg
        page = self._get(path)
        if not page: return self._page([], pg)
        return self._page(self._items(page), pg, self._pagecount(page))
    def _play_pairs(self, page):
        pairs = []
        for m in re.finditer(r"data-config='([^']+)'", page or ''):
            try: cfg = json.loads(_html.unescape(m.group(1)))
            except Exception: continue
            def _u(v):
                if isinstance(v, dict): return v.get('url') or ''
                if isinstance(v, str) and v.startswith('http'): return v
                return ''
            url, h265 = _u(cfg.get('video')), _u(cfg.get('video_h265'))
            if url or h265: pairs.append((url, h265))
        if not pairs and page:
            for key in ('video', 'video_h265'):
                pass
            urls = []
            for url in re.findall(r'https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*', page):
                url = _html.unescape(url).replace('\\/', '/')
                if url not in urls and 'ad' not in url: urls.append(url)
            pairs = [(u, '') for u in urls]
        return pairs
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)): vid = str(ids[0]) if ids else ''
        else: vid = str(ids or '')
        vid = (re.search(r'(\d+)', vid) or [None, vid])[1]
        meta = self._meta.get(vid, {})
        page = self._get('/archives/%s/' % vid)
        pairs = self._play_pairs(page) if page else []
        title = self._clean((re.search(r'<title>([^<]+?)(?:\s*-\s*每日大赛)?</title>', page or '')
                             or [None, ''])[1]) or meta.get('vod_name', '每日大赛')
        raw_pic = meta.get('_raw_pic', '')
        if not raw_pic and page:
            raw_pic = (re.search(r"loadBannerDirect\('([^']+)'", page) or [None, ''])[1]
        if pairs:
            names, lines = ['默认线路'], ['#'.join(
                '视频%d$%s_%d' % (i + 1, vid, i) for i in range(len(pairs)))]
            if any(h for _, h in pairs):
                names.append('H265线路')
                lines.append('#'.join('视频%d$%s_%d_h265' % (i + 1, vid, i)
                                       for i, (_, h) in enumerate(pairs) if h))
            play_from, play_url = '$$$'.join(names), '$$$'.join(lines)
        else:
            play_from, play_url = '每日大赛', '网页$%s' % vid
        vod = {'vod_id': vid, 'vod_name': title, 'vod_pic': self._proxy_img(raw_pic),
               'vod_remarks': meta.get('vod_remarks', ''), 'vod_content': title,
               'vod_play_from': play_from, 'vod_play_url': play_url}
        return {'list': [vod]}
    def _probe_media(self, url):
        try:
            hdrs = {'User-Agent': UA, 'Referer': self.host + '/'}
            if '.m3u8' not in url: hdrs['Range'] = 'bytes=0-1023'
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(1024)
                ctype = (r.headers.get('Content-Type') or '').lower()
            if b'#EXTM3U' in head or b'ftyp' in head: return True
            return 'video' in ctype or 'mpegurl' in ctype
        except Exception:
            return True  # 网络异常不误杀
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '')
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        m = re.match(r'(\d+)(?:_(\d+))?(_h265)?$', raw)
        if m:
            vid, idx, h265 = m.group(1), int(m.group(2) or 0), bool(m.group(3)) or '265' in str(flag or '')
            page = self._get('/archives/%s/' % vid)  # 现取签名 URL，防 auth_key 过期
            pairs = self._play_pairs(page) if page else []
            url = ''
            if pairs:
                pair = pairs[idx] if idx < len(pairs) else pairs[0]
                url = pair[1] if h265 and pair[1] else pair[0]
            if url and self.isVideoFormat(url) and self._probe_media(url):
                fmt = 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': '%s/archives/%s/' % (self.host, vid), 'header': header}
        url = raw
        if self.isVideoFormat(url) and self._probe_media(url):
            fmt = 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header}
    # ---- 封面 AES：key/iv 从站方前端 JS 现抠（下划线 charCode 串），不写死 ----
    def _fetch_bytes(self, url, timeout=5):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': self.host + '/',
                                                    'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            if 'gzip' in (r.headers.get('Content-Encoding') or '').lower():
                raw = gzip.decompress(raw)
            return raw, (r.headers.get('Content-Type') or '').lower()
    def _aes_params(self):
        if self._aes and time.time() - self._aes_at < 1800: return self._aes
        try:
            page = self._get('/')
            srcs = re.findall(r'<script[^>]+src="([^"]+)"', page or '')
            srcs.sort(key=lambda x: 0 if ('zzz' in x or 'tbxw' in x) else 1)
            for src in srcs[:8]:
                try:
                    js, _ = self._fetch_bytes(urllib.parse.urljoin(self.host + '/', src))
                    js = js.decode('utf-8', 'ignore')
                except Exception:
                    continue
                if 'decryptImage' not in js: continue
                cands = []
                for codes in re.findall(r"'((?:\d{2,3}_){7,}\d{2,3})'", js):
                    try:
                        txt = ''.join(chr(int(c)) for c in codes.split('_'))
                    except Exception:
                        continue
                    if len(txt) in (16, 24, 32) and txt not in cands: cands.append(txt)
                if len(cands) >= 2:
                    self._aes, self._aes_at = cands[:2], time.time()
                    return self._aes
        except Exception:
            pass
        return self._aes or []
    def _aes_decrypt(self, data, key, iv):
        try:
            from Crypto.Cipher import AES
            from Crypto.Util.Padding import unpad
            return unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(data), 16)
        except Exception:
            pass
        return _aes_cbc_decrypt(data, key, iv)
    def localProxy(self, param):
        try:
            if isinstance(param, str):
                try: param = json.loads(param)
                except Exception: param = dict(urllib.parse.parse_qsl(param))
            if not isinstance(param, dict): param = {}
            if param.get('type') == 'img' and param.get('url'):
                url = base64.b64decode(urllib.parse.unquote(str(param['url']))).decode()
                data, ctype = self._fetch_bytes(url, timeout=8)
                mime = _img_mime(data)
                if mime: return [200, mime, data, {}]
                params = self._aes_params()
                for key, iv in (params[:2], params[:2][::-1]) if len(params) >= 2 else []:
                    try:
                        out = self._aes_decrypt(data, key.encode(), iv.encode())
                    except Exception:
                        continue
                    mime = _img_mime(out)
                    if mime: return [200, mime, out, {}]
                return [502, 'text/plain', b'decrypt failed', {}]
        except Exception:
            pass
        return [404, 'text/plain', b'Not Found', {}]

def _img_mime(d):
    if d[:3] == b'\xff\xd8\xff': return 'image/jpeg'
    if d[:8] == b'\x89PNG\r\n\x1a\n': return 'image/png'
    if d[:4] == b'RIFF' and d[8:12] == b'WEBP': return 'image/webp'
    if d[:6] in (b'GIF87a', b'GIF89a'): return 'image/gif'
    return ''

# 纯 Python AES-CBC 解密（壳无 Crypto 时兜底，S 盒现场生成不写表）
def _aes_cbc_decrypt(data, key, iv):
    def gf_mul(a, b):
        r = 0
        while b:
            if b & 1: r ^= a
            a = ((a << 1) ^ 0x11B) & 0xFF if a & 0x80 else a << 1
            b >>= 1
        return r
    def gf_pow(a, e):
        r = 1
        while e:
            if e & 1: r = gf_mul(r, a)
            a = gf_mul(a, a); e >>= 1
        return r
    sbox = []
    for i in range(256):
        x = gf_pow(i, 254) if i else 0
        s = x
        for rot in (1, 2, 3, 4):
            s ^= ((x << rot) | (x >> (8 - rot))) & 0xFF
        sbox.append((s ^ 0x63) & 0xFF)
    inv_sbox = [0] * 256
    for i, v in enumerate(sbox): inv_sbox[v] = i
    nk = len(key) // 4; nr = nk + 6
    w = [list(key[i * 4:i * 4 + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [sbox[t[1]] ^ rcon, sbox[t[2]], sbox[t[3]], sbox[t[0]]]
            rcon = gf_mul(rcon, 2)
        elif nk > 6 and i % nk == 4:
            t = [sbox[c] for c in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    def add_rk(st, rnd):
        for c in range(4):
            for r in range(4): st[r + 4 * c] ^= w[rnd * 4 + c][r]
    def inv_shift(st):
        o = st[:]
        for r in range(4):
            for c in range(4): o[r + 4 * c] = st[r + 4 * ((c - r) % 4)]
        return o
    def inv_mix(st):
        o = [0] * 16
        for c in range(4):
            a = st[4 * c:4 * c + 4]
            o[4 * c] = gf_mul(a[0], 14) ^ gf_mul(a[1], 11) ^ gf_mul(a[2], 13) ^ gf_mul(a[3], 9)
            o[4 * c + 1] = gf_mul(a[0], 9) ^ gf_mul(a[1], 14) ^ gf_mul(a[2], 11) ^ gf_mul(a[3], 13)
            o[4 * c + 2] = gf_mul(a[0], 13) ^ gf_mul(a[1], 9) ^ gf_mul(a[2], 14) ^ gf_mul(a[3], 11)
            o[4 * c + 3] = gf_mul(a[0], 11) ^ gf_mul(a[1], 13) ^ gf_mul(a[2], 9) ^ gf_mul(a[3], 14)
        return o
    out, prev = b'', iv
    for off in range(0, len(data) - 15, 16):
        blk = data[off:off + 16]; st = list(blk)
        add_rk(st, nr)
        for rnd in range(nr - 1, 0, -1):
            st = inv_shift(st); st = [inv_sbox[b] for b in st]
            add_rk(st, rnd); st = inv_mix(st)
        st = inv_shift(st); st = [inv_sbox[b] for b in st]; add_rk(st, 0)
        out += bytes(st[i] ^ prev[i] for i in range(16)); prev = blk
    if not out: raise ValueError('empty')
    pad = out[-1]
    if pad < 1 or pad > 16 or out[-pad:] != bytes([pad]) * pad: raise ValueError('bad pad')
    return out[:-pad]
