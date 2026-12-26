# -*- coding: utf-8 -*-
# 美食直播-G (iptv-org cooking 频道 + 斗鱼美食房) TVBox Python 源 (2026-12-17 实测新写, 公开免费)
# # 打法: WebSocket/直播流 —— iptv-org cooking.m3u 解析 HLS 直播频道(同频道多线路合并),
#   斗鱼美食分区(2_194)直播房列表 + 纯标准库 WebSocket 握手/STT 协议抓实时弹幕进详情,
#   斗鱼播放 parse:1 交壳嗅探直播间, 频道 HLS probe 验 #EXTM3U 后 parse:0。
# extend: {"host": 斗鱼镜像, "iptv": iptv-org 镜像} 或纯 URL(斗鱼镜像)。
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
SNAPSHOT = [{'vod_id': 'live:AmericasTestKitchen.us@SD', 'vod_name': "America's Test Kitchen (720p)", 'vod_pic': 'https://i.imgur.com/prMkTsZ.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://jmp2.uk/plu-5e84f54a82f05300080e6746.m3u8'}, {'vod_id': 'live:AsianFoodNetwork.sg@Vietnam', 'vod_name': 'Asian Food Network Vietnam (1080p)', 'vod_pic': 'https://i.imgur.com/pux6WN8.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://freem3u.xyz/api/live/play.m3u8?vid=215'}, {'vod_id': 'live:BBCFood.us@SD', 'vod_name': 'BBC Food (1080p)', 'vod_pic': 'https://i.imgur.com/kcmHcSx.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://d1e9r0b71zfwk7.cloudfront.net/playlist.m3u8'}, {'vod_id': 'live:beINGourmet.qa@SD', 'vod_name': 'beIN Gourmet (720p)', 'vod_pic': 'https://i.imgur.com/Iqvl7GS.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'http://edge01.cdn.omxx.net/live/ar/qa/bein/bein_gourmet_hd/index.m3u8'}, {'vod_id': 'live:Boligkjopiblinde.se@NO', 'vod_name': 'Boligkjop i blinde', 'vod_pic': 'https://images.pluto.tv/channels/63c6a1c46d126a000760b91c/colorLogoPNG.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://jmp2.uk/plu-63c6a1c46d126a000760b91c.m3u8'}, {'vod_id': 'live:Boligkobiblinde.se@DK', 'vod_name': 'Boligkob i blinde', 'vod_pic': 'https://images.pluto.tv/channels/63c6a27a4faf1c0007b48f7b/colorLogoPNG.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://jmp2.uk/plu-63c6a27a4faf1c0007b48f7b.m3u8'}, {'vod_id': 'live:bonappetit.us@SD', 'vod_name': 'bon appetit (1080p)', 'vod_pic': 'https://i.imgur.com/YhFFxlE.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://bonappetit-samsung.amagi.tv/playlist.m3u8'}, {'vod_id': 'live:BuyingBlindDenmark.se@SE', 'vod_name': 'Buying Blind Denmark', 'vod_pic': 'https://images.pluto.tv/channels/63c6a7544faf1c0007b496d7/colorLogoPNG.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://jmp2.uk/plu-63c6a7544faf1c0007b496d7.m3u8'}, {'vod_id': 'live:CanalPlusKuchnia.pl@SD', 'vod_name': 'Canal+ Kuchnia (576i)', 'vod_pic': 'https://i.imgur.com/d1JTJBl.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'http://92.114.85.87:8019/play/a009/index.m3u8'}, {'vod_id': 'live:ChefChampion.us@SD', 'vod_name': 'Chef Champion (720p) [Not 24/7]', 'vod_pic': 'https://i.imgur.com/15a9pG9.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://rpn.bozztv.com/gusa/gusa-chefchampion/index.m3u8'}, {'vod_id': 'live:ChefRocShow.us@SD', 'vod_name': 'Chef Roc Show (720p) [Not 24/7]', 'vod_pic': 'https://i.imgur.com/vhVnAzE.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://rpn.bozztv.com/gusa/gusa-chefrock/index.m3u8'}, {'vod_id': 'live:Chefilacutite.ro@SD', 'vod_name': 'Chefi la cutite (576p)', 'vod_pic': 'https://assets.antenaplay.ro/2026/11/04/G8N7skUwdPOXMI5hwmDm.png', 'vod_remarks': '美食直播', 'type_name': '美食直播频道', '_url': 'https://live77cdn2.antenaplay.ro/live2_sport05/live2_sport05.m3u8'}]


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

    # ---- 美食直播: iptv-org cooking.m3u 直播流 + 斗鱼美食房 WebSocket 弹幕 ----
    HOSTS = ['https://www.douyu.com']
    CLASSES = [('live', '美食直播频道'), ('douyu', '斗鱼美食房'),
               ('foodnet', 'Food频道'), ('chef', '名厨烹饪')]
    NAME = '美食直播-G'
    FALLBACK_PIC = 'https://i.imgur.com/kcmHcSx.png'
    def _iptv_host(self):
        h = str(self.cfg.get('iptv') or '').strip()
        if h.startswith('http'):
            p = urllib.parse.urlparse(h)
            if p.netloc: return '%s://%s' % (p.scheme, p.netloc)
        return 'https://iptv-org.github.io'
    def _live_items(self, deadline):
        if self._live_cache and time.time() - self._live_cache_at < 600:
            return self._live_cache
        text = self._get_text(self._iptv_host() + '/iptv/categories/cooking.m3u', deadline)
        items, lines = [], text.splitlines()
        for i, line in enumerate(lines):
            if not line.startswith('#EXTINF'): continue
            name = self._clean(line.rsplit(',', 1)[-1])
            logo = (re.search(r'tvg-logo="([^"]*)"', line) or [None, ''])[1]
            tid = (re.search(r'tvg-id="([^"]*)"', line) or [None, ''])[1]
            ref = (re.search(r'http-referrer="([^"]*)"', line) or [None, ''])[1]
            ua2 = (re.search(r'http-user-agent="([^"]*)"', line) or [None, ''])[1]
            url = lines[i + 1].strip() if i + 1 < len(lines) else ''
            if not name or not tid or not url.startswith('http') or BAD.search(name): continue
            items.append({'vod_id': 'live:' + tid, 'vod_name': name,
                          'vod_pic': logo or self.FALLBACK_PIC,
                          'vod_remarks': '直播中', 'type_name': '美食直播频道',
                          '_url': url, '_referer': ref, '_ua2': ua2})
        if not items: raise IOError('直播频道列表为空')
        self._live_cache, self._live_cache_at = items, time.time()
        return items
    def _douyu_items(self, pg, deadline):
        data = self._get_json('/gapi/rkc/directory/2_194/%d' % pg, deadline)
        rl = ((data.get('data') or {}).get('rl') or [])
        pgcnt = int((data.get('data') or {}).get('pgcnt') or 1)
        items = []
        for x in rl:
            rid = str(x.get('rid') or '')
            title = self._clean(x.get('rn'))
            if not rid or not title or BAD.search(title): continue
            pic = x.get('rs16') or ''
            if not pic and x.get('av'):
                pic = 'https://apic.douyucdn.cn/upload/%s_middle.jpg' % x['av']
            items.append({'vod_id': 'dy:' + rid, 'vod_name': title,
                          'vod_pic': pic or self.FALLBACK_PIC,
                          'vod_remarks': '%s · 人气%s' % (self._clean(x.get('nn')), x.get('ol') or 0),
                          'type_name': '斗鱼美食房',
                          'vod_actor': self._clean(x.get('nn')),
                          '_url': self.host + '/' + rid})
        if not items: raise IOError('斗鱼美食房暂无直播')
        return items, max(1, pgcnt)
    def _fetch_list(self, tid, pg, deadline):
        if tid == 'douyu':
            items, pgcnt = self._douyu_items(pg, deadline)
            return items, pgcnt, len(items)
        items = self._live_items(deadline)
        if tid == 'foodnet':
            items = [i for i in items if 'food' in i['vod_name'].lower()]
        elif tid == 'chef':
            items = [i for i in items if re.search(r'chef|kitchen|cooking|cocina|gourmet|cuisine', i['vod_name'], re.I)]
        if not items: raise IOError('该栏目暂无频道')
        per = 30
        pagecount = (len(items) + per - 1) // per
        return items[(pg - 1) * per:pg * per], pagecount, len(items)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        kw = key.lower()
        found = []
        try:
            found += [i for i in self._live_items(deadline)
                      if kw in i['vod_name'].lower()]
        except Exception: pass
        try:
            dy, _ = self._douyu_items(1, deadline)
            found += [i for i in dy if kw in i['vod_name'].lower()
                      or kw in (i.get('vod_remarks') or '').lower()]
        except Exception: pass
        if not found: raise IOError('未找到: ' + key)
        per = 30
        return found[(pg - 1) * per:pg * per], (len(found) + per - 1) // per, len(found)
    def _fetch_detail(self, vid, deadline):
        meta = dict(self._meta.get(vid, {}))
        if vid.startswith('dy:'):
            rid = vid[3:]
            if not meta.get('vod_name'):
                items, _ = self._douyu_items(1, deadline)
                for it in items:
                    if it['vod_id'] == vid: meta = dict(it); break
            if not meta.get('vod_name'): raise IOError('直播间不存在或已下播')
            danmaku = self._ws_danmaku(rid, min(deadline, time.time() + 5))
            content = '斗鱼美食直播间 %s, 主播 %s。' % (rid, meta.get('vod_actor') or '')
            if danmaku:
                content += ' 实时弹幕(WebSocket): ' + ' | '.join(danmaku[:8])
            else:
                content += ' 弹幕通道暂未取到, 不影响播放嗅探。'
            meta.update({'vod_id': vid, 'vod_content': content,
                         'type_name': '斗鱼美食房',
                         'vod_play_from': '斗鱼直播',
                         'vod_play_url': '直播间$' + vid})
            return meta
        if vid.startswith('live:'):
            base = vid[5:].split('@')[0]
            streams = []
            try:
                for it in self._live_items(deadline):
                    if it['vod_id'][5:].split('@')[0] == base:
                        streams.append(it)
            except Exception: pass
            if not streams and meta.get('_url'): streams = [meta]
            if not streams: raise IOError('频道不存在')
            main = streams[0]
            eps = '#'.join('%s$%s' % (self._ep(s['vod_name']), s['_url']) for s in streams)
            vod = dict(main)
            vod.update({'vod_id': vid, 'vod_remarks': '直播中 · %d条线路' % len(streams),
                        'vod_content': 'iptv-org 公开美食直播频道 %s, HLS 直播流。' % main['vod_name'],
                        'vod_play_from': '直播流', 'vod_play_url': eps})
            return vod
        raise IOError('未知条目')
    def _play(self, flag, pid, deadline):
        if pid.startswith('dy:'):
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': self.host + '/' + pid[3:],
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
        if pid.startswith('http'):
            ref, ua2 = '', ''
            for m in self._meta.values():
                if m.get('_url') == pid:
                    ref, ua2 = m.get('_referer', ''), m.get('_ua2', ''); break
            header = {'User-Agent': ua2 or UA, 'Referer': ref or (self.host + '/')}
            ok, fmt = self._probe(pid, deadline, referer=ref, ua=ua2)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
    # ---- WebSocket 弹幕打法: 纯标准库 socket 实现 WS 握手/帧编解码 + 斗鱼 STT 协议 ----
    def _ws_danmaku(self, rid, deadline):
        import socket, struct, os, base64, ssl
        host, port = 'danmuproxy.douyu.com', 8506
        def stt(s):
            b = s.encode('utf-8') + b'\0'
            return struct.pack('<I', len(b) + 8) * 2 + struct.pack('<H', 689) + b'\0\0' + b
        def send_frame(sock, payload, opcode=2):
            mask = os.urandom(4); n = len(payload)
            hdr = bytearray([0x80 | opcode])
            if n < 126: hdr.append(0x80 | n)
            elif n < 65536: hdr.append(0x80 | 126); hdr += struct.pack('>H', n)
            else: hdr.append(0x80 | 127); hdr += struct.pack('>Q', n)
            sock.sendall(bytes(hdr) + mask +
                         bytes(c ^ mask[i % 4] for i, c in enumerate(payload)))
        def recv_exact(sock, n):
            buf = b''
            while len(buf) < n:
                chunk = sock.recv(n - len(buf))
                if not chunk: raise IOError('ws closed')
                buf += chunk
            return buf
        sock = None
        try:
            timeout = max(1.0, min(5.0, deadline - time.time()))
            proxy = (os.environ.get('https_proxy') or os.environ.get('HTTPS_PROXY')
                     or os.environ.get('http_proxy') or os.environ.get('HTTP_PROXY') or '')
            if proxy:
                p = urllib.parse.urlparse(proxy)
                sock = socket.create_connection((p.hostname, p.port or 3128), timeout=timeout)
                req = 'CONNECT %s:%d HTTP/1.1\r\nHost: %s:%d\r\n' % (host, port, host, port)
                if p.username:
                    cred = base64.b64encode(('%s:%s' % (urllib.parse.unquote(p.username),
                        urllib.parse.unquote(p.password or ''))).encode()).decode()
                    req += 'Proxy-Authorization: Basic %s\r\n' % cred
                sock.sendall((req + '\r\n').encode())
                resp = b''
                while b'\r\n\r\n' not in resp:
                    resp += sock.recv(4096)
                if b' 200 ' not in resp.split(b'\r\n')[0]:
                    raise IOError('proxy connect failed')
            else:
                sock = socket.create_connection((host, port), timeout=timeout)
            sock.settimeout(timeout)
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            sock.settimeout(timeout)
            key = base64.b64encode(os.urandom(16)).decode()
            sock.sendall(('GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n'
                          'Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
                          'Sec-WebSocket-Version: 13\r\nOrigin: https://www.douyu.com\r\n'
                          'User-Agent: %s\r\n\r\n' % (host, port, key, UA)).encode())
            resp = b''
            while b'\r\n\r\n' not in resp:
                resp += sock.recv(4096)
            if b' 101 ' not in resp.split(b'\r\n')[0]:
                raise IOError('ws handshake failed')
            send_frame(sock, stt('type@=loginreq/roomid@=%s/' % rid))
            send_frame(sock, stt('type@=joingroup/rid@=%s/gid@=-9999/' % rid))
            msgs = []; ws_start = time.time()
            while time.time() < deadline and len(msgs) < 8:
                sock.settimeout(max(0.5, deadline - time.time()))
                try:
                    h = recv_exact(sock, 2)
                except Exception:
                    break
                opcode, n = h[0] & 15, h[1] & 127
                if n == 126: n = struct.unpack('>H', recv_exact(sock, 2))[0]
                elif n == 127: n = struct.unpack('>Q', recv_exact(sock, 8))[0]
                payload = recv_exact(sock, n) if n else b''
                if opcode == 9:
                    send_frame(sock, payload, opcode=10); continue
                if opcode == 8: break
                text = payload.decode('utf-8', 'ignore')
                clean = lambda s: s.replace('@S', '/').replace('@A', '@')
                for nn, txt in re.findall(r'type@=chatmsg/.*?nn@=([^/]*)/.*?txt@=([^/]*)', text):
                    t = self._clean(clean(txt))
                    if t and not BAD.search(t):
                        msgs.append('%s: %s' % (self._clean(clean(nn)), t))
                for nn in re.findall(r'type@=uenter/.*?nn@=([^/]*)', text):
                    n = self._clean(clean(nn))
                    if n and not BAD.search(n):
                        msgs.append('%s 进入直播间' % n)
                m = re.search(r'type@=oun/un@=(\d+)', text)
                if m and not any('在线' in x for x in msgs):
                    msgs.insert(0, 'WebSocket已连接 · 在线%s' % m.group(1))
                if 'type@=loginres' in text and not msgs:
                    msgs.append('WebSocket已连接 · 弹幕通道已登录')
                if msgs and time.time() > ws_start + 3.5:
                    break
            return msgs
        except Exception:
            return []
        finally:
            try:
                if sock: sock.close()
            except Exception: pass
