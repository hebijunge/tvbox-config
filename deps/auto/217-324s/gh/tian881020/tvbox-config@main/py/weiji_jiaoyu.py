# -*- coding: utf-8 -*-
# 维基教育视频 (commons.wikimedia.org) TVBox Python 源 (2026-12-17 实测新写, 公开免费)
# 打法: 表单 POST 打法。MediaWiki API 以 application/x-www-form-urlencoded POST 表单:
#   列表/搜索 generator=search(gsrsearch=<词> filetype:video, gsroffset 真分页, prop=imageinfo),
#   详情 POST pageids + prop=imageinfo|videoinfo(viprop=derivatives 取转码直链)。
#   隐藏字段/参数全在表单体, 带 Referer+同 UA; 站方 cirrussearch-too-busy 时隔 2 秒重试(限时限内)。
#   实测: physics/mathematics/biology/chemistry/astronomy/history lecture 等栏目均有视频,
#   封面 thumburl 非空, 原画 webm 直链 + derivatives 转码档。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存站内 pageid、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list 封面非空、直链 Range 门禁、
#   parse:1 兜底、header dict、localProxy 四项。只 POST 公开搜索表单, 不登录不绕验证码。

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
BAD = re.compile(r'萝莉|幼女|未成年|偷拍|流出|色情|成人|裸|nude|naked|porn|erotic|sexy|bikini|lingerie|voyeur|leaked|loli|preteen|underage|schoolgirl', re.I)
SNAPSHOT = [{"vod_id": "70743823", "vod_name": "Physics - Quantum Physics", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/Physics_-_Quantum_Physics.webm/250px-Physics_-_Quantum_Physics.webm.jpg", "vod_remarks": "23:20 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/b/b3/Physics_-_Quantum_Physics.webm"}, {"vod_id": "70744196", "vod_name": "Physics - Photo Electric Effect (Johns Hopkins Univ.) PSSC", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c7/Physics_-_Photo_Electric_Effect_%28Johns_Hopkins_Univ.%29_PSSC.webm/500px-Physics_-_Photo_Electric_Effect_%28Johns_Hopkins_Univ.%29_PSSC.webm.jpg", "vod_remarks": "27:13 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/c/c7/Physics_-_Photo_Electric_Effect_%28Johns_Hopkins_Univ.%29_PSSC.webm"}, {"vod_id": "69529397", "vod_name": "Physics - The Millikan Experiment", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8d/Physics_-_The_Millikan_Experiment.webm/500px-Physics_-_The_Millikan_Experiment.webm.jpg", "vod_remarks": "29:28 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/8/8d/Physics_-_The_Millikan_Experiment.webm"}, {"vod_id": "97275111", "vod_name": "Inevitability", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ac/Inevitability.webm/500px-Inevitability.webm.jpg", "vod_remarks": "5:36 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/a/ac/Inevitability.webm"}, {"vod_id": "200923399", "vod_name": "America's Army 1 and 2 Ragdoll Physics Comparison", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/68/America%27s_Army_1_and_2_Ragdoll_Physics_Comparison.webm/500px-America%27s_Army_1_and_2_Ragdoll_Physics_Comparison.webm.jpg", "vod_remarks": "0:24 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/6/68/America%27s_Army_1_and_2_Ragdoll_Physics_Comparison.webm"}, {"vod_id": "69529014", "vod_name": "Lifting lemon- Physics to go", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Lifting_lemon-_Physics_to_go.webm/500px-Lifting_lemon-_Physics_to_go.webm.jpg", "vod_remarks": "0:47 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/9/94/Lifting_lemon-_Physics_to_go.webm"}, {"vod_id": "69236428", "vod_name": "Physics Of Crystals by LesBrown", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ea/Physics_Of_Crystals_by_LesBrown.webm/500px-Physics_Of_Crystals_by_LesBrown.webm.jpg", "vod_remarks": "132:44 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/e/ea/Physics_Of_Crystals_by_LesBrown.webm"}, {"vod_id": "54026256", "vod_name": "Topological Phases of Matter - The Nobel in Physics 2016", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b5/Topological_Phases_of_Matter_-_The_Nobel_in_Physics_2016.webm/500px-Topological_Phases_of_Matter_-_The_Nobel_in_Physics_2016.webm.jpg", "vod_remarks": "4:09 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/b/b5/Topological_Phases_of_Matter_-_The_Nobel_in_Physics_2016.webm"}, {"vod_id": "73373323", "vod_name": "The Physics of Driving Through a Vertical Loop", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/58/The_Physics_of_Driving_Through_a_Vertical_Loop.webm/500px-The_Physics_of_Driving_Through_a_Vertical_Loop.webm.jpg", "vod_remarks": "2:52 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/5/58/The_Physics_of_Driving_Through_a_Vertical_Loop.webm"}, {"vod_id": "69529498", "vod_name": "A-level Physics Core Practical- Capacitor Discharge", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4c/A-level_Physics_Core_Practical-_Capacitor_Discharge.webm/500px-A-level_Physics_Core_Practical-_Capacitor_Discharge.webm.jpg", "vod_remarks": "5:58 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/4/4c/A-level_Physics_Core_Practical-_Capacitor_Discharge.webm"}, {"vod_id": "70083116", "vod_name": "Measurement of the horizontal field strength, UVM Physics labs", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/98/Measurement_of_the_horizontal_field_strength%2C_UVM_Physics_labs.webm/500px-Measurement_of_the_horizontal_field_strength%2C_UVM_Physics_labs.webm.jpg", "vod_remarks": "2:53 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/9/98/Measurement_of_the_horizontal_field_strength%2C_UVM_Physics_labs.webm"}, {"vod_id": "133083132", "vod_name": "What are Differential Equations- A Physics Example.", "vod_pic": "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/69/What_are_Differential_Equations-_A_Physics_Example..webm/500px-What_are_Differential_Equations-_A_Physics_Example..webm.jpg", "vod_remarks": "8:11 · webm", "type_name": "教育视频", "_url": "https://upload.wikimedia.org/wikipedia/commons/6/69/What_are_Differential_Equations-_A_Physics_Example..webm"}]

class Spider(_BaseSpider):
    HOSTS = ['https://commons.wikimedia.org']
    CLASSES = [('physics', '物理'), ('mathematics', '数学'), ('biology', '生物'), ('chemistry', '化学'), ('astronomy', '天文'), ('history lecture', '历史讲座'), ('geography', '地理'), ('science experiment', '科学实验')]
    NAME = '维基教育视频'
    UA_OVERRIDE = ''
    FALLBACK_PIC = 'https://commons.wikimedia.org/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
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
    def _ua(self): return self.UA_OVERRIDE or UA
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
            urls = [h + path for h in hosts] * 2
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
                    if 'gzip' in enc or raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                    if not path.startswith('http'):
                        self.host = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                                 urllib.parse.urlparse(url).netloc)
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
    def _probe(self, url, deadline=None):
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua(), 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'): return True, 'application/x-mpegURL'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\x1a\x45\xdf\xa3'): return True, 'video/webm'
            if head.startswith(b'OggS'): return True, 'video/ogg'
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
                    'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.webm', '.ogv', '.mov'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
    def _play_direct(self, pid, deadline, fallback=None):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('http'):
            ok, fmt = self._probe(pid, deadline)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': fallback or (self.host + '/'),
                'header': header}

    def _post_form(self, path, params, deadline):
        body = urllib.parse.urlencode(params).encode('utf-8')
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts]
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, data=body, headers={
                    'User-Agent': self._ua(), 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Referer': self.host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(6000001)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc or raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    if not path.startswith('http'):
                        self.host = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                                 urllib.parse.urlparse(url).netloc)
                    return json.loads(raw.decode('utf-8', 'ignore'))
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
                if getattr(e, 'code', None) == 429: break
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _api_post(self, params, deadline):
        params = dict(params); params.update({'action': 'query', 'format': 'json'})
        for attempt in range(3):
            data = self._post_form('/w/api.php', params, deadline)
            err = data.get('error') if isinstance(data, dict) else None
            if not err: return data
            info = str(err.get('info') or err.get('code') or 'API 错误')
            if 'busy' in info.lower() and attempt < 2 and time.time() + 3 < deadline:
                time.sleep(2); continue
            raise IOError(info[:80])
        raise IOError('搜索繁忙, 请稍后重试')
    def _items(self, data):
        pages = ((data.get('query') or {}).get('pages') or {})
        items = []
        for page in sorted(pages.values(), key=lambda p: p.get('index', 9999)):
            info = (page.get('imageinfo') or [{}])[0]
            mime = info.get('mime') or ''
            if not mime.startswith('video/'): continue
            title = self._clean(re.sub(r'^File:', '', page.get('title') or ''))
            if re.search(r'\.\d+p\.', title): continue
            name = re.sub(r'\.(webm|ogv|mp4|mov)$', '', title, flags=re.I)
            if not name or BAD.search(name): continue
            pic = (info.get('thumburl') or '').split('?')[0]
            url = (info.get('url') or '').split('?')[0]
            if not pic or not url: continue
            dur = int(info.get('duration') or 0)
            items.append({'vod_id': str(page.get('pageid') or ''), 'vod_name': name[:80],
                          'vod_pic': pic,
                          'vod_remarks': ('%d:%02d · ' % (dur // 60, dur % 60) if dur else '') + mime.replace('video/', ''),
                          'type_name': '教育视频', '_url': url})
        return items
    def _fetch_list(self, tid, pg, deadline):
        data = self._api_post({'generator': 'search', 'gsrsearch': str(tid) + ' filetype:video',
                               'gsrnamespace': '6', 'gsrlimit': '30',
                               'gsroffset': str((pg - 1) * 30), 'prop': 'imageinfo',
                               'iiprop': 'url|mime|size', 'iiurlwidth': '500'}, deadline)
        items = self._items(data)
        if not items: raise IOError('暂无教育视频: ' + str(tid))
        has_next = bool((data.get('continue') or {}).get('gsroffset'))
        return items, pg + 1 if has_next else pg, 9999
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_list(key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        data = self._api_post({'pageids': vid, 'prop': 'imageinfo|videoinfo',
                               'iiprop': 'url|mime|size', 'viprop': 'derivatives',
                               'iiurlwidth': '800'}, deadline)
        items = self._items(data)
        if not items: raise IOError('视频不存在')
        main = items[0]; self._remember([main])
        pages = ((data.get('query') or {}).get('pages') or {})
        derivs = []
        for page in pages.values():
            for vi in page.get('videoinfo') or []:
                derivs += vi.get('derivatives') or []
        mp4 = [d for d in derivs if 'mpeg4' in str(d.get('transcodekey') or '')
               and str(d.get('src') or '').startswith('http')]
        mp4.sort(key=lambda d: int(d.get('width') or 0), reverse=True)
        vod = dict(main)
        if mp4:
            vod.update({'vod_content': 'Wikimedia Commons 公开教育视频(表单 POST 查询)',
                        'vod_play_from': '转码直链$$$维基直链',
                        'vod_play_url': '播放$%s$$$播放$%s' % (mp4[0]['src'].split('?')[0], main['_url'])})
        else:
            vod.update({'vod_content': 'Wikimedia Commons 公开教育视频(表单 POST 查询)',
                        'vod_play_from': '维基直链', 'vod_play_url': '播放$' + main['_url']})
        return vod
    def _play(self, flag, pid, deadline):
        if pid.startswith('http'):
            return self._play_direct(pid, deadline, self.host + '/')
        meta = self._meta.get(pid, {})
        if meta.get('_url'):
            return self._play_direct(meta['_url'], deadline, self.host + '/')
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
