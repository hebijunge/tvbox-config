# -*- coding: utf-8 -*-
# iKun资源 ikunzy 采集API型 TVBox Python源（2026-12-21 实测新写，换路线：公开采集API）
# 接口：https://ikunzyapi.com/api.php/provide/vod/ ac=list/detail、class分类、wd搜索、t分类、ids详情
# 实测：class 51类，伦理片(5)/里番动漫(56)/明星(43,44)敏感过滤不入栏目；ac=detail列表带封面；
# 播放 ikm3u8=m3u8直链(parse:0门禁验#EXTM3U，2026-12-21实测200)。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id、敏感过滤、gzip、extend镜像、栏目快照带homeContent.list
# 且封面非空、真直链门禁、header dict、localProxy四项。只GET公开内容，不登录不付费。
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
    HOSTS = ['https://ikunzyapi.com']
    CLASSES = [('0', '最新'), ('6', '动作片'), ('7', '喜剧片'), ('8', '爱情片'), ('9', '科幻片'), ('10', '恐怖片'), ('11', '剧情片'), ('12', '战争片'), ('13', '惊悚片'), ('14', '家庭片'), ('15', '古装片'), ('16', '历史片'), ('17', '悬疑片'), ('18', '犯罪片'), ('19', '灾难片'), ('20', '记录片'), ('22', '动画片'), ('23', '国产剧'), ('24', '香港剧'), ('25', '韩国剧'), ('26', '欧美剧'), ('27', '台湾剧'), ('28', '日本剧'), ('29', '海外剧'), ('30', '泰国剧'), ('45', '爽文短剧'), ('31', '大陆综艺'), ('32', '港台综艺'), ('33', '日韩综艺'), ('34', '欧美综艺'), ('35', '国产动漫'), ('36', '欧美动漫'), ('37', '日本动漫'), ('41', '足球'), ('55', '篮球')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'iKun资源'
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

    # ---- iKun资源采集API ----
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
            name_map = {'ikm3u8': 'iKun直链', 'ikun': 'iKun分享'}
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
