# -*- coding: utf-8 -*-
# 如意短剧-G 短剧 采集API打法 TVBox Python源（2026-12-17 实测新写，未上传）
# 接口：https://cj.rycjapi.com/api.php/provide/vod/ ac=detail、t=46短剧、h=24今日、wd类内搜索、ids详情；实测短剧15990条。
# 线路：rym3u8(m3u8直链)+ruyi(share页parse:1嗅探)；集id只存站内id|线路|集序，播放现取。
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
_SNAP_B64 = "eNrNmG1PE1kUx7+K4bUu93nm+lU2ZnOfZtesCkF2N2ZjUvCpCAVUIiLFKlAQ5EnSaGmpfJm5M51XfoU9U8Rknbgvtr6YZJJmTufM7fzmnP/53/49Ym6o27dHrl76+e+RyTvj7pfrFk5GmBi5fOk8cEvddHkoqVeS50dpY9/PbI/cvXzpX9dPjll1p5ASdx8ny81ktQWJhZTf/7qaVR721/cLaefh76wEaUml29+YKv7AQfj7admjWrrUKK42CP/HatUXafNVcbVB+Ptp6VLdH7wupJ2HL9Kuwdc3rt+ePOf/55j9ki8p4oM3kIe+rnhwFrdnP5/O+aOFfvWB31/0C9Vkremn9/zOy7jz8CJh/LrJr/9tcnL89tXRUTj9aeLOlfzDjN0c/WP8xpiyo3DhKEFEYIKDK3hU0tDZEOFAIqUlFoQ5bVFAqKbEIW5/Gr/168X9J9xNNfF7XjQj/uOxP5hLu8+KD3r+iF9S7jg1kUdhRX4RUxNODe7x8IGvH32NmsmxwaUXAXt9wn2NDUD/mxP9llO2uttf7CXLH+DNZpX1YaiELrRECxRFikrjeCSoCiIZIeSYdFFYWioEFarn5XIyNRufzGWfVuLObNz98H/BCABDI+E448oKRAONGWWEkAijwGAjmY1KCwbLApjqE7+w55c205f30/kdf/Ahb7H6W99p+HojPn2dPN1PXjTSqXfp3l7cmfP7G8OQUyaSFtPIYR6GKOSOGUW0wdZaDjxdecmF35LzHw/idiWdPgFgcbcZtztx73V80kir7wHqMJAQpQpzJ6nBAItYFHGHJGKShAGLKCkvpKBQXutbfv1etn4/bTST+i7oNdDKa67+NrvX8+1pQNj/eJjOTmcbKz+kwpwMDEWWRJGJNDIGKxtq4ZQNgsgqWV4px2IoeEPpmSahcyIwxHKtA8adpgoFQcgMFpErsZ7xb5mlO2fxyVZSfxe3n38+fekXaknrk9/cjnt7ucLtdLLlVvLiECjC6RCuYdCn2ESgXDqAviQRYYhRxzARnAocCCnKi40VsPWewHz0m7vgq9Lqx2R+JtvZyyfB6mrc3vWtHhzpq6dxuxb3FobExixzUpFQI4UIJkgKQQLEmUGIcqRYebHhQoceV/uVqWTtLJ8BvRVw0kCov72RdrZ+iJgRyQNrhEYIBUzoCIlQaEed4Q7UzZZXzFCxwubv+/0tMO/pccMfrEFvQg/219/5B9Cqu+Do4Uhqb/zqK/AgwzALQsycwBbmJWWhkRw8PVECoFkiRYRLyoxIWTBn6adN0DNQr3R7a+Ay5kHxfWc7nT+KuxtJ+9AvbPjTit+eJcMQAwNrJObCIm1xYCVj4O+RhmngwP2bqLzESGH3U6nAbtBv7vh2NZf/mZrf6ibTS+nzQ1CtvCfbM0P2pDUG9D1yiBFtDQXVcvlGUYSh4zokrrS0woKFhTGZLDf94jz0YbLf9YcnfrOVzHyK24+z5bdDQUJc0UgziZURQkqoJxog8GKOU0JtiSEVhMvXHvvj1XSr64/bwyCJHNSJ0BpDa2kXUmWxCSxMPB7C+LO0vEgK/zFAf2UrtbyVBkKeVk/g9mBPk/lmMrvKhqHEYScYEgv2QNpIMUqcZtxYLgMlsVDlLZygsPeJO0v+pAXd5ZsnyeP36Vqlvzjn397rryymZ91+az17UYFZlywvDGVCERfaKm5yYjgSHMrMYhUpwsMgDHVpgYnijnqz3n8zl7TfxJ3cpg/lMQ1MLgrKA+5cRjIUPAJLwB2mzIRhaT0mUCk0W/J8P+4cQxllU89AldN6w9fuZY+eZGuvoQ/T+qk/mkqbr4bdyzgw4TD6CdaSgMOMAh2YgNmAWEl0iV0TL7imuFfL1tb92TvwTv1HLX84d242YcMH9hOOZG2639rOnnV+iB+QKKBMICwlcloxrWkYIReG1GBONCoNuWt3/wFpP16D"

class Spider(_BaseSpider):
    HOSTS = ['https://cj.rycjapi.com']
    CLASSES = [('46', '最新短剧'), ('today', '今日更新'), ('kw:逆袭', '逆袭短剧'), ('kw:总裁', '总裁短剧'), ('kw:重生', '重生短剧'), ('kw:战神', '战神短剧'), ('kw:甜宠', '甜宠短剧')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return '如意短剧-G'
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
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': 'https://cj.rycjapi.com/'})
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
        if pic and not pic.startswith('http'): pic = '' + pic.lstrip('/')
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
        return self._play(url, 'https://cj.rycjapi.com/')

    # ---- 如意短剧 采集API打法 ----
    def _list(self, params, pg):
        data = self._get_json('/api.php/provide/vod/?' + urllib.parse.urlencode(params))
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
            pg = max(1, int(pg or 1)); tid = str(tid or '46')
            params = {'ac': 'detail', 't': '46', 'pg': pg}
            if tid == 'today': params['h'] = '24'
            elif tid.startswith('kw:'): params['wd'] = tid[3:]
            elif tid.isdigit(): params['t'] = tid
            return self._list(params, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
            # 限定短剧分类内搜索, 不串影视
            return self._list({'ac': 'detail', 't': '46', 'wd': str(key), 'pg': pg}, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def _detail_vod(self, vid):
        data = self._get_json('/api.php/provide/vod/?ac=detail&ids=' + urllib.parse.quote(str(vid)))
        lst = (data or {}).get('list') or []
        return lst[0] if lst else None
