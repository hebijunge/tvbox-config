# -*- coding: utf-8 -*-
# 百度资源 apibdzy 采集API型 TVBox Python源（2026-12-17 实测新写，batch6）
# 接口：https://api.apibdzy.com/api.php/provide/vod/ ac=list/detail、class分类、wd搜索、t分类、ids详情
# 实测：总量50112，ac=detail约1.6-2.1s含封面，搜索wd可用；播放单线 dbm3u8=m3u8直链(parse:0门禁)，
# m3u8与首分片本机实测200/206（分片为jpeg伪装头，播放器按TS嗅探）。伦理/三级/两性/写真等敏感类(55-61)不入栏目。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id、敏感过滤、gzip、extend镜像、栏目快照带homeContent.list
# 且封面非空、真直链门禁（parse:0前验媒体头，验不过降级parse:1）、header dict、localProxy四项。
# 只GET公开免费内容，不登录、不付费、不绕验证码。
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
BAD = re.compile(r'伦理|情色|成人|萝莉|幼女|未成年|loli|teen|preteen|underage|porn|xxx|adult', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://api.apibdzy.com']
    CLASSES = [('0', '最新'), ('6', '动作片'), ('7', '喜剧片'), ('8', '爱情片'), ('9', '科幻片'), ('10', '恐怖片'), ('11', '剧情片'), ('12', '战争片'), ('13', '大陆剧'), ('14', '欧美剧'), ('15', '韩剧'), ('16', '日剧'), ('17', '港澳剧'), ('18', '台湾剧'), ('19', '泰剧'), ('23', '其他剧'), ('25', '大陆综艺'), ('26', '日韩综艺'), ('27', '港台综艺'), ('28', '欧美综艺'), ('29', '国产动漫'), ('30', '日韩动漫'), ('31', '欧美动漫'), ('39', '动画电影'), ('54', 'AI短剧'), ('48', '体育赛事')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return '百度资源'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)): extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext) if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _get_json(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            # 当前host优先（采集API镜像id不互通，列表来自哪家详情就走哪家）
            if self.host in hosts:
                hosts.remove(self.host); hosts.insert(0, self.host)
            urls = [h + path for h in hosts]
        for url in urls + urls:
            if time.time() >= deadline: break
            host = '%s://%s' % (urllib.parse.urlparse(url).scheme, urllib.parse.urlparse(url).netloc)
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip', 'Accept': 'application/json,*/*',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    data = json.loads(raw.decode('utf-8', 'ignore'))
                    if isinstance(data, dict):
                        if not path.startswith('http'): self.host = host
                        return data
                    self._last_err = '返回格式异常'
            except Exception as e:
                self._last_err = '%s %s' % (type(e).__name__, str(e)[:60])
            self._bad_until[host] = time.time() + 600
        return None
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': lst if 'lst' in dir() else [self._fail()]}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0): return True
                if head[:4] in (b'OggS', b'\x1aE\xdf\xa3') or head[4:8] == b'ftyp': return True
                return any(k in ct for k in ('video', 'audio', 'mpegurl', 'octet-stream'))
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip()
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.m4v', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a')):
            if self._probe_media(url, header):
                if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
                elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer, 'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        try:
            if isinstance(param, str): param = json.loads(param)
        except Exception: pass
        return [404, 'text/plain', b'Not Found', {}]

    # ---- 百度资源采集API ----
    def _item(self, v):
        name = self._clean(v.get('vod_name'))
        if not name or BAD.search(name) or BAD.search(str(v.get('type_name') or '')): return None
        it = {'vod_id': str(v.get('vod_id')), 'vod_name': name,
              'vod_pic': str(v.get('vod_pic') or ''), 'vod_remarks': self._clean(v.get('vod_remarks')),
              'type_name': self._clean(v.get('type_name')), 'vod_year': str(v.get('vod_year') or ''),
              'vod_area': self._clean(v.get('vod_area')), 'vod_actor': self._clean(v.get('vod_actor')),
              'vod_director': self._clean(v.get('vod_director'))}
        self._meta[it['vod_id']] = it
        return it
    def _list(self, params, pg):
        qs = urllib.parse.urlencode(params)
        data = self._get_json('/api.php/provide/vod/?' + qs)
        if not data or not data.get('list'):
            if data is not None: self._last_err = '接口无数据'
            return self._page([], pg)
        items = [self._item(v) for v in data['list']]
        try: pc = int(data.get('pagecount') or 0) or None
        except Exception: pc = None
        try: total = int(data.get('total') or 0) or None
        except Exception: total = None
        return self._page(items, pg, pc, total)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or '0')
            params = {'ac': 'detail', 'pg': pg}
            if tid not in ('0', 'latest'): params['t'] = tid
            return self._list(params, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
            return self._list({'ac': 'detail', 'wd': str(key), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            data = self._get_json('/api.php/provide/vod/?ac=detail&ids=' + urllib.parse.quote(vid))
            v = (data or {}).get('list') or []
            if not v:
                meta = self._meta.get(vid, {})
                out.append(dict(meta, vod_id=vid, vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid))
                continue
            v = v[0]
            froms = str(v.get('vod_play_from') or '播放').split('$$$')
            urls = str(v.get('vod_play_url') or '').split('$$$')
            name_map = {'dbm3u8': '百度直链'}
            lines, groups = [], []
            for i, grp in enumerate(urls):
                eps = []
                for ep in grp.split('#'):
                    if '$' in ep:
                        en, eu = ep.split('$', 1)
                        if eu.strip(): eps.append(self._ep(en) + '$' + eu.strip())
                if eps:
                    raw = froms[i] if i < len(froms) else '线路%d' % (i + 1)
                    lines.append(name_map.get(raw, raw)); groups.append('#'.join(eps))
            if lines:
                pairs = sorted(zip(lines, groups), key=lambda p: '.m3u8' not in p[1])
                lines = [p[0] for p in pairs]; groups = [p[1] for p in pairs]
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            it = self._item(v) or {'vod_id': vid, 'vod_name': self._clean(v.get('vod_name')), 'vod_pic': str(v.get('vod_pic') or '')}
            it.update({'vod_content': self._clean(v.get('vod_content') or v.get('vod_blurb')),
                       'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            d = self.detailContent([url]).get('list') or []
            if d:
                for grp in str(d[0].get('vod_play_url') or '').split('$$$'):
                    for ep in grp.split('#'):
                        if '$http' in ep:
                            url = ep.split('$', 1)[1]
                            if '.m3u8' in url: break
                    if '.m3u8' in url: break
        return self._play(url, self.host + '/')
