# -*- coding: utf-8 -*-
# GiriGiri动漫-G 动漫新站 JSON API打法 TVBox Python源（2026-12-17 实测新写，未上传）
# 接口：https://m3u8.girigirilove.com/api.php/Vod/get_list|get_detail|get_class（SPA ani.girigirilove.com 的公开JSON API，只GET）；type_id 2日番/3美番/21剧场版，vod_class风格，vod_name搜索，offset/limit真分页。
# 封面：列表绝对webp，详情相对路径补 https://jpg.girigirilove.com/；播放 m3u8/mp4 直链，集id只存站内id|线路|集序，播放现取。
# 骨架：继承base三级导入、移动UA、单请求5秒/总时限12秒、失败条目、失败不缓存、vod_id站内id、敏感过滤、gzip、extend镜像、快照带homeContent.list封面非空、真直链门禁、parse:1兜底。只GET公开页。

import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            sys.path.append('../..')
            from base.spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'伦理|情色|成人|擦边|萝莉|幼女|未成年|里番|loli|teen|preteen|underage|porn|xxx|adult', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://m3u8.girigirilove.com']
    CLASSES = [('2', '日番'), ('3', '美番'), ('21', '剧场版'), ('cls:热血', '热血'), ('cls:异世界', '异世界'), ('cls:校园', '校园'), ('cls:机甲', '机甲')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'GiriGiri动漫-G'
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
            if self.host in hosts:
                hosts.remove(self.host); hosts.insert(0, self.host)
            urls = [h + path for h in hosts]
        for url in urls + urls:
            if time.time() >= deadline: break
            host = '%s://%s' % (urllib.parse.urlparse(url).scheme, urllib.parse.urlparse(url).netloc)
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip', 'Accept': 'application/json,*/*',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': 'https://ani.girigirilove.com/'})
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
        lst = []
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': lst or [self._fail()]}
    def _probe_media(self, url, header):
        # 真直链门禁: m3u8验#EXTM3U / mp4验ftyp; 403/5xx/网络异常不误杀(降parse:1由_play处理时仍给直链交壳重试)
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                if head[:4] in (b'OggS', b'\x1aE\xdf\xa3') or head[4:8] == b'ftyp': return True
                return any(k in ct for k in ('video', 'audio', 'mpegurl'))
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def _play(self, url, referer):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip()
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.m4v', '.mov', '.mkv', '.webm')):
            fmt = 'application/x-mpegURL' if path.endswith('.m3u8') else 'video/mp4'
            if self._probe_media(url, header):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer, 'header': header, 'format': 'video/mp4'}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8', '.mov', '.mkv', '.webm'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        try:
            if isinstance(param, str): param = json.loads(param)
        except Exception: pass
        return [404, 'text/plain', b'Not Found', {}]
    def _item(self, v):
        name = self._clean(v.get('vod_name'))
        if not name or BAD.search(name) or BAD.search(str(v.get('type_name') or '')): return None
        pic = str(v.get('vod_pic') or '')
        if pic and not pic.startswith('http'): pic = 'https://jpg.girigirilove.com/' + pic.lstrip('/')
        it = {'vod_id': str(v.get('vod_id')), 'vod_name': name, 'vod_pic': pic,
              'vod_remarks': self._clean(v.get('vod_remarks')),
              'type_name': self._clean(v.get('type_name') or v.get('vod_class')),
              'vod_year': str(v.get('vod_year') or ''), 'vod_area': self._clean(v.get('vod_area')),
              'vod_actor': self._clean(v.get('vod_actor')), 'vod_director': self._clean(v.get('vod_director'))}
        self._meta[it['vod_id']] = it
        return it
    def _detail_vod(self, vid):
        raise NotImplementedError
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip().split('|')[0]
            if not vid or vid == 'fail': continue
            v = self._detail_vod(vid)
            if not v:
                meta = self._meta.get(vid, {})
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_pic=meta.get('vod_pic', ''), vod_play_from='播放',
                                vod_play_url='重试$' + vid))
                continue
            froms = str(v.get('vod_play_from') or '播放').split('$$$')
            urls = str(v.get('vod_play_url') or '').split('$$$')
            lines, groups = [], []
            for i, grp in enumerate(urls):
                eps = []
                for j, ep in enumerate(grp.split('#')):
                    if '$' in ep:
                        en, eu = ep.split('$', 1)
                        if eu.strip():
                            # 集id只存站内id|线路|集序, 播放时现取直链防签名过期
                            eps.append(self._ep(en) + '$%s|%d|%d' % (vid, i, j))
                if eps:
                    raw = self._clean(froms[i]) if i < len(froms) else '线路%d' % (i + 1)
                    q = '直链' if '.m3u8' in grp or '.mp4' in grp else '嗅探'
                    lines.append((raw or '线路') + '-' + q); groups.append('#'.join(eps))
            if not lines: lines, groups = ['播放'], ['播放$' + vid]
            it = self._item(v) or {'vod_id': vid, 'vod_name': self._clean(v.get('vod_name')), 'vod_pic': ''}
            it.update({'vod_content': self._clean(v.get('vod_content') or v.get('vod_blurb')),
                       'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(groups)})
            out.append(it)
        return {'list': out or [self._fail()]}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            parts = url.split('|')
            vid = parts[0]
            v = self._detail_vod(vid) if vid and vid != 'fail' else None
            if v:
                groups = str(v.get('vod_play_url') or '').split('$$$')
                try:
                    li = int(parts[1]) if len(parts) > 1 else 0
                    ei = int(parts[2]) if len(parts) > 2 else 0
                except Exception:
                    li, ei = 0, 0
                # 优先指定线路集, 否则扫第一条m3u8/mp4直链
                cands = []
                if 0 <= li < len(groups):
                    eps = groups[li].split('#')
                    if 0 <= ei < len(eps) and '$' in eps[ei]:
                        cands.append(eps[ei].split('$', 1)[1].strip())
                # 同集其他线路直链优先(share页线路自动升级到同集m3u8), 不串集
                for gi, grp in enumerate(groups):
                    if gi == li: continue
                    eps = grp.split('#')
                    if 0 <= ei < len(eps) and '$' in eps[ei]:
                        cands.append(eps[ei].split('$', 1)[1].strip())
                url = ''
                for c in cands:
                    if c.lower().split('?')[0].endswith(('.m3u8', '.mp4')):
                        url = c; break
                if not url and cands: url = cands[0]
            else:
                url = ''
        return self._play(url, 'https://ani.girigirilove.com/')

    # ---- GiriGiriLove动漫 JSON API打法 ----
    def _list(self, params, pg):
        limit = 24
        params = dict(params, offset=(pg - 1) * limit, limit=limit)
        data = self._get_json('/api.php/Vod/get_list?' + urllib.parse.urlencode(params))
        info = (data or {}).get('info') or {}
        rows = info.get('rows') or []
        if not rows:
            if data is not None: self._last_err = str((data or {}).get('msg') or '接口无数据')
            return self._page([], pg)
        items = [self._item(v) for v in rows]
        try: total = int(info.get('total') or 0) or None
        except Exception: total = None
        pc = (total + limit - 1) // limit if total else None
        return self._page(items, pg, pc, total)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or '2')
            if tid.startswith('cls:'):
                return self._list({'vod_class': tid[4:]}, pg)
            return self._list({'type_id': tid if tid.isdigit() else '2'}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
            return self._list({'vod_name': str(key)}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def _detail_vod(self, vid):
        data = self._get_json('/api.php/Vod/get_detail?vod_id=' + urllib.parse.quote(str(vid)))
        info = (data or {}).get('info') or {}
        return info if info.get('vod_id') else None
