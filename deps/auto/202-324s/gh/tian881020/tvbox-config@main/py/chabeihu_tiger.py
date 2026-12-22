# -*- coding: utf-8 -*-
# [影视]茶杯虎 cuptgr.com HTML站 TVBox Python源（2026-12-18 自行实测新写，批次7）
# 列表 /show/{tid}--------{pg}---.html、详情 /detail/{id}.html、播放 /play/{id}-{线}-{集}.html 页内player配置url为m3u8；搜索走MacCMS suggest接口。
# 骨架：单文件 class Spider(base.spider) 五接口+契约方法、三重import fallback+urllib fallback、
# 首页base64+zlib快照秒开+后台刷新、Redmi Turbo 3移动UA、单请求5s/总12s、
# 失败显示「加载失败:原因」不空白不缓存失败。只用免费公开接口，不登录不付费不破解会员。
import sys, re, json, time, gzip, zlib, base64, threading
import html as _html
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
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage|伦理片|情色|擦边', re.I)
_SNAP_B64 = "eNqVVl1vGkcU/SsWzym7M7M7s5u3POQh6kulVpWqyEKEoGRTY1ODIjmRJcd2AxjitKkdiEmwG/kzNmBiHJNdCH9mZz+e+hc6W4sk9QTL9wlY7eWcOefce+dxLDWVzOVi1yduP47l57LphHVX/Iih2LWJ89/TyUw6enKbDzrB3tNJf+1UfIvNX5v4XwEeWxAMG77T5KU9qYaMB3H6QcmWCrRvFKzse/3DyfOP2PykeGHKyuXPD/Rw5u7oPExXo+Loyag2eF0L6nX309Y//Q3ebXovj92PZa+6M3ova6Wi1+7n89ncdUXJonjq0aO57FRyLp6ayShWJnkvnVMQ0gwlO5PLp2dHhbPpTHL210jU2PkRvuJBDP0ij+9v/PTjzV9uChZ+eTEsrAoWfLgEY0GpCSChM3aRBP9U5WeNiMD7fagABoVg61jC3nV48w+sYgpF1tnVkQmmUgR4q8Bbr/jZvmvbUQp6Fa/e5916cHoGo0IIJAVEI3IaNyq89SFcL3gL74LjIhCeahD/NSJ5EKx0eGWLF23eegt0QaWAo2ONSdheZ9F7sh4s/A4DxuK/rg5sMN2Q7B8O/OUPbm/pkq63Umrc+s2as8S3L+iKSCtSTUQVZioIKw8TCGHDwFQ3EpkEVVEiQxMicAlC1fiD7L2rhELXpNHgvxrw53+GzTW+c+L2t8Rk8FdL/qDKix9hWmkGQpApJU9LXh/4q+W41+t5xedQowA+MWSSi9jh+pC3Sv5eLaw6433Cl/ikK3ewQlORT5oYG0jV9ZFPCAGNQkSVGLq9UiTQ0ZHbWwiX9sUsce2S162HtROYVhClmCkFhm8/c52CaKXgyZpf39SipeIUeWchWm3FmuAYtJvjJWTjJERINRTCFJVFEgqtiMEI+SyhBpSQYl2SkLeX/bVN3l/kg7fjGZqXmMwUYijafybTqDd1TEcMoQTFeaUO8A9sr/EOGH2EKGQ4flmBn2V5VuTbr4PBLrf/AmIzAul5ZspLofgiPDgKTg+RaUZREiOI7xSCdkMYBVwSVMUQHeQO83caXvkkOK349i7YAw3kgSl5IKavbfMXFd48EDcVqA0MAm9K6K694XXfB81d3t4UbRwe1vhq2beHQAc0Q6OQ65KK5A5w3vD2U9dx+MrfQBFMpgOyiKm0q72Nqnfc9c46fHsZuPsQ4H6iqUyK3q2ff/huZnrKmk4T+OikYpQQcUFT0B0xmLAm7qwiEaPtozMzwRiOZ6e/PZUm5/8FODfZ9g=="

class Spider(_BaseSpider):
    NAME = '茶杯虎'
    HOSTS = ['https://cuptgr.com']
    CLASSES = [('1', '[影视]电影'), ('2', '[影视]连续剧'), ('3', '[影视]综艺'), ('4', '[动漫]动漫')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._meta = {}; self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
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
    # ---- 通用 ----
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def _begin(self):
        self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _unwrap(self, text):
        t = (text or '').strip()
        if t.startswith('"') and t.endswith('"'):
            try:
                u = json.loads(t)
                if isinstance(u, str): return u
            except Exception: pass
        return text
    def _http(self, url, referer=None, headers=None):
        """GET文本：base.fetch -> requests -> urllib 三级fallback，单请求<=5s。"""
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        errs = []
        # 1) 宿主 base.fetch
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch):
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    return self._unwrap(text)
                errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 2) requests（若环境有）
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
                if r.status_code < 400 and r.text:
                    return self._unwrap(r.text)
                errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        # 3) urllib fallback
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    return self._unwrap(raw.decode('utf-8', 'ignore'))
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _json(self, url, referer=None, headers=None):
        text = self._http(url, referer, headers)
        if not text: return None
        try:
            data = json.loads(text)
            return data if isinstance(data, (dict, list)) else None
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=None):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return (base or self.host) + url
        return url
    def homeContent(self, filter=None):
        try:
            threading.Thread(target=lambda: type(self)().homeVideoContent(), daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        self._begin()
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': [self._fail()]}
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
        if url.startswith('http'):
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
        return [404, 'text/plain', b'Not Found', {}]

    DETAIL_PATH = '/detail/%s.html'
    PLAY_PATH = '/play/%s-%s-%s.html'
    # ---- HTML站 ----
    DETAIL_RE = re.compile('/detail/(\\d+)\\.html')
    PLAY_RE = re.compile('/play/(\\d+)-(\\d+)-(\\d+)\\.html')
    def _cards(self, text):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href=["\']' + self.DETAIL_RE.pattern + r'["\'][^>]*>', text):
            vid = m.group(1)
            if vid in seen: continue
            tag = m.group(0)
            chunk = text[m.start():m.end() + 700]
            tm = re.search(r'title=["\']([^"\']+)["\']', tag) or re.search(r'title=["\']([^"\']+)["\']', chunk)
            name = self._clean(tm.group(1)) if tm else ''
            if not name:
                am = re.search(r'alt=["\']([^"\']+)["\']', chunk)
                name = self._clean(am.group(1)) if am else ''
            if not name or BAD.search(name): continue
            pic = ''
            for pm in re.finditer(r'(?:data-original|data-src|src)=["\']([^"\']+)["\']', chunk):
                if not any(k in pm.group(1) for k in ('logo', 'lazyload', 'error-poster', 'icon')):
                    pic = pm.group(1); break
            if not pic:
                bm = re.search(r'background(?:-image)?\s*:\s*url\(["\']?([^"\')]+)', chunk)
                if bm: pic = bm.group(1)
            rm = re.search(r'(?:全\d+集|更新至[^<]{1,12}|HD|完结)', chunk)
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name, 'vod_pic': self._abs(pic),
                  'vod_remarks': rm.group(0) if rm else ''}
            self._meta[vid] = it
            items.append(it)
            if len(items) >= 60: break
        return items
    def _list_url(self, tid, pg):
        return '/show/%s--------%d---.html' % (tid, pg)

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            text = self._http(self.host + self._list_url(str(tid), pg), self.host + '/')
            items = self._cards(text) if text else []
            if not items and text: self._last_err = '列表无数据'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            url = (self.host + '/index.php/ajax/suggest?mid=1&wd=' +
                   urllib.parse.quote(str(key)) + '&limit=30&page=' + str(pg))
            data = self._json(url, self.host + '/', {'X-Requested-With': 'XMLHttpRequest'})
            items = []
            for v in (data or {}).get('list') or []:
                name = self._clean(v.get('name'))
                if not name or BAD.search(name): continue
                it = {'vod_id': str(v.get('id')), 'vod_name': name,
                      'vod_pic': self._abs(v.get('pic')), 'vod_remarks': ''}
                self._meta[it['vod_id']] = it; items.append(it)
            if not items: self._last_err = self._last_err or '搜索无结果'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            text = self._http(self.host + self.DETAIL_PATH % vid, self.host + '/')
            if not text:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid))
                continue
            hm = re.search(r'<h1[^>]*>(.*?)</h1>', text, re.S)
            name = self._clean(hm.group(1)) if hm else ''
            if not name:
                tm = re.search(r'<title>([^<]+)</title>', text)
                name = self._clean(tm.group(1)).split('详情')[0].split('-')[0].strip() if tm else meta.get('vod_name', vid)
            om = re.search(r'property=["\']og:image["\'][^>]+content=["\']([^"\']+)', text)
            pic = self._abs(om.group(1)) if om else meta.get('vod_pic', '')
            dm = re.search(r'name=["\']description["\'][^>]+content=["\']([^"\']+)', text)
            groups = {}
            for m in re.finditer(r'<a[^>]+href=["\']' + self.PLAY_RE.pattern + r'["\'][^>]*>(.*?)</a>', text, re.S):
                if m.group(1) != vid: continue
                sid, nid = m.group(2), m.group(3)
                ep_name = self._ep(m.group(4)) or ('第%s集' % nid)
                if ep_name in ('立即播放', '播放'): ep_name = '第%s集' % nid
                groups.setdefault(sid, {})
                groups[sid][int(nid)] = ep_name + '$' + self.host + m.group(0).split('href=')[1].split('"')[1] if False else ep_name + '$' + (self.PLAY_PATH % (vid, sid, nid))
            lines, urls = [], []
            for sid in sorted(groups, key=lambda s: int(s))[:4]:
                eps = [groups[sid][k] for k in sorted(groups[sid])]
                # 去重同集名保留首个
                seen_ep, uniq = set(), []
                for e in eps:
                    if e.split('$')[0] in seen_ep: continue
                    seen_ep.add(e.split('$')[0]); uniq.append(e)
                lines.append('线路' + sid); urls.append('#'.join(uniq))
            if not lines: lines, urls = ['播放'], ['播放$' + vid]
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                        'vod_remarks': meta.get('vod_remarks', ''),
                        'vod_content': self._clean(dm.group(1)) if dm else '',
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        url = str(id or '')
        if url.startswith('/') or url.startswith('http'):
            play_page = self._abs(url)
            text = self._http(play_page, self.host + '/')
            if text:
                um = re.search(r'"url"\s*:\s*"((?:https?:)?\\?/\\?/[^"]+\.(?:m3u8|mp4)[^"]*)"', text)
                if not um:
                    um = re.search(r'(https?://[^\s"\'<>$]+\.(?:m3u8|mp4)[^\s"\'<>$]*)', text.replace('\\/', '/'))
                if um:
                    return self._play(um.group(1).replace('\\/', '/'), play_page)
            self._last_err = self._last_err or '播放页无直链'
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_page,
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}, 'format': 'video/mp4'}
        d = self.detailContent([url]).get('list') or []
        if d:
            for grp in str(d[0].get('vod_play_url') or '').split('$$$'):
                ep = grp.split('#')[0]
                if '$' in ep:
                    return self.playerContent(flag, ep.split('$', 1)[1], vipFlags)
        return self._play('', self.host + '/')
