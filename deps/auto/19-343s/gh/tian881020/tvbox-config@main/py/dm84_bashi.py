# -*- coding: utf-8 -*-
# [影视]巴士动漫(动漫巴士) dm84.tv/.top/.net 镜像轮换: /list-{tid}[-{pg}].html 列表、
# /v/{id}.html 详情、/p/{id}-{线}-{集}.html 播放页取解析iframe, 再POST解析接口取直链
# (2026-12-20 自行实测新写)。站点响应偏慢(本机3-7s), 镜像轮换+总预算内重试,
# 解析超时则回退 parse=1 交壳嗅探。规格: 单文件 class Spider(base.spider) 三重import
# fallback、type=3五接口、移动UA、单请求5s/总12s、首页静态栏目快照秒开、
# 失败显示原因不空白、parse=0直连优先。
import sys, re, json, time, gzip, zlib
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
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage', re.I)

class Spider(_BaseSpider):
    NAME = '巴士动漫'
    HOSTS = ['https://dm84.tv', 'https://dm84.net', 'https://dm84.top']
    # 2026-12-20 首页导航快照
    CLASSES = [('home', '推荐'), ('1', '国漫'), ('2', '日漫'),
               ('3', '欧美动漫'), ('4', '动漫电影')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0; self._host = self.HOSTS[0]
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''): pass
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:40] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': 9999}
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _http(self, url, referer=None, data=None):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            hdrs['Content-Type'] = 'application/json'
        errs = []
        try:
            import requests as _rq
            r = _rq.request('POST' if body is not None else 'GET', url,
                            headers=hdrs, data=body, timeout=self._timeout(), verify=False)
            if r.status_code < 400 and r.text:
                return r.text
            errs.append('HTTP %s' % r.status_code)
        except ImportError:
            pass
        except Exception as e:
            errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs, data=body)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if text: return text
                    errs.append('空响应')
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _site(self, path):
        # 镜像轮换: 当前域名优先, 失败换下一个, 总预算内为止
        hosts = [self._host] + [h for h in self.HOSTS if h != self._host]
        for host in hosts:
            if time.time() > (self._deadline or time.time() + 12) - 1:
                break
            text = self._http(host + path, host + '/')
            if text and ('/v/' in text or '/p/' in text or '<title>' in text):
                self._host = host
                return text
        return ''
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': []}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent('home', 1).get('list', [])
            if lst: return {'list': lst}
        except Exception: pass
        return {'list': [self._fail()]}
    def _cards(self, text):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="/v/(\d+)\.html"[^>]*>', text or ''):
            vid = m.group(1)
            if vid in seen: continue
            chunk = text[m.start():m.start() + 700]
            tm = re.search(r'class="title"[^>]*title="([^"]+)"', chunk) or \
                re.search(r'title="([^"]+?)(?:在线观看)?"', m.group(0))
            name = self._clean(tm.group(1)) if tm else ''
            name = re.sub(r'在线观看$', '', name)
            if not name or BAD.search(name): continue
            pm = re.search(r'data-bg="(https?://[^"]+)"', chunk) or \
                re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', chunk)
            rm = re.search(r'class="desc"[^>]*>\s*([^<]*)', chunk)
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name,
                  'vod_pic': pm.group(1) if pm else '',
                  'vod_remarks': self._clean(rm.group(1)) if rm else ''}
            self._meta[vid] = it; items.append(it)
            if len(items) >= 60: break
        return items
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1)); tid = str(tid)
            if tid == 'home':
                path = '/' if pg <= 1 else '/new.html'
            elif pg <= 1:
                path = '/list-%s.html' % tid
            else:
                path = '/list-%s-%d.html' % (tid, pg)
            items = self._cards(self._site(path))
            if not items: self._last_err = self._last_err or '列表无数据(站点慢, 请重试)'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            path = '/s----------.html?wd=' + urllib.parse.quote(str(key))
            items = self._cards(self._site(path))
            if not items: self._last_err = self._last_err or '搜索无结果'
            return self._page(items, 1, pagecount=1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = re.sub(r'\D', '', str(vid or ''))
            if not vid: continue
            meta = self._meta.get(vid, {})
            text = self._site('/v/%s.html' % vid)
            if not text:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid)); continue
            og = re.search(r'property="og:title"[^>]+content="《([^》]+)》', text)
            name = self._clean(og.group(1)) if og else meta.get('vod_name', vid)
            pm = re.search(r'property="og:image"[^>]+content="([^"]+)', text)
            groups = {}
            for mm in re.finditer(r'href="(/p/%s-(\d+)-(\d+)\.html)"[^>]*>(.*?)</a>' % vid, text, re.S):
                ep = self._ep(mm.group(4))
                if ep.isdigit(): ep = '第%s集' % ep
                groups.setdefault(mm.group(2), {})[int(mm.group(3))] = ep + '$' + mm.group(1)
            lines, urls = [], []
            for sid in sorted(groups, key=int)[:4]:
                eps = [groups[sid][k] for k in sorted(groups[sid])]
                lines.append('线路' + sid); urls.append('#'.join(eps))
            if not lines: lines, urls = ['播放'], ['播放$/p/%s-1-1.html' % vid]
            dm = re.search(r'name="description"[^>]+content="([^"]+)', text)
            out.append({'vod_id': vid, 'vod_name': name,
                        'vod_pic': pm.group(1) if pm else meta.get('vod_pic', ''),
                        'vod_remarks': meta.get('vod_remarks', ''),
                        'vod_content': self._clean(dm.group(1)) if dm else '',
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def _play(self, url, referer):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        fmt = 'application/x-mpegURL' if '.m3u8' in url.lower() else 'video/mp4'
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url or '.flv' in url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer,
                'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        raw = str(id or '')
        if raw.startswith('http') and ('.m3u8' in raw or '.mp4' in raw):
            return self._play(raw, self._host + '/')
        path = raw if raw.startswith('/p/') else '/p/%s-1-1.html' % re.sub(r'\D', '', raw)
        page = self._host + path
        text = self._site(path)
        iframe = ''
        if text:
            m = re.search(r'<iframe[^>]+src="([^"]+)"', text)
            iframe = _html.unescape(m.group(1)) if m else ''
            direct = re.findall(r'https?://[^"\' ]+?\.m3u8[^"\' ]*', text)
            if direct:
                return self._play(direct[0], page)
        if iframe:
            boot_text = self._http(iframe, page)
            bm = re.search(r'__HHJX_BOOTSTRAP__=(\{.*?\});</script>', boot_text or '', re.S)
            if bm:
                try:
                    boot = json.loads(bm.group(1))
                    origin = re.match(r'(https?://[^/]+)', iframe).group(1)
                    resp = self._http(origin + '/api/parse', iframe, data={
                        'url': boot.get('url'), 't': boot.get('t'),
                        'key': boot.get('key'), 'client_fallback': False})
                    d = json.loads(resp) if resp else {}
                    if str(d.get('url') or '').startswith('http'):
                        return self._play(d['url'], iframe)
                    self._last_err = '解析接口无直链'
                except Exception as e:
                    self._last_err = '解析失败 %s' % str(e)[:40]
            # 解析超时/失败: 回退 parse=1 交壳嗅探播放页
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': iframe,
                    'header': {'User-Agent': UA, 'Referer': page}, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': page,
                'header': {'User-Agent': UA, 'Referer': self._host + '/'},
                'format': 'video/mp4'}
