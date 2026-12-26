# -*- coding: utf-8 -*-
# [影视]花子动漫 www.huazidm.com 公开API: /api/videos 列表、/api/videos/{id} 详情、
# POST /api/stream/open {vodId,sourceCode,ep} 取直链 (2026-12-20 自行实测新写)
# 接口路径优先读站点公开配置 /api/site-config 的 apiRule.paths, 失效时用默认路径兜底。
# 规格: 单文件 class Spider(base.spider) 三重import fallback、type=3五接口、
# 移动UA、单请求5s/总12s、首页静态栏目快照秒开、失败显示原因不空白、parse=0直连优先。
# 站内搜索需滑块验证码, search 改为扫各栏目首屏标题匹配。
import sys, re, json, time, gzip, zlib, uuid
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
    NAME = '花子动漫'
    HOST = 'https://www.huazidm.com'
    # 2026-12-20 /api/categories 快照
    CLASSES = [('home', '推荐'), ('20', '连载动画'), ('1', 'TV动画'),
               ('2', '剧场'), ('4', '美漫'), ('3', '特摄')]
    PATHS = {'catalog': '/api/videos', 'detail': '/api/videos/:id',
             'resolve': '/api/stream/open', 'search': '/api/search'}
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0
        self._paths = None; self._device = str(uuid.uuid4())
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
    def _http(self, url, data=None):
        hdrs = {'User-Agent': UA, 'Accept': 'application/json,text/html,*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': self.HOST + '/',
                'X-Device-Id': self._device, 'X-Platform': 'web',
                'X-Device-Brand': 'Web', 'X-Device-Model': 'Chrome'}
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
    def _json(self, url, data=None):
        text = self._http(url, data)
        if not text: return None
        try:
            d = json.loads(text.strip())
            if isinstance(d, str): d = json.loads(d)
            return d
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _api_paths(self):
        if self._paths: return self._paths
        paths = dict(self.PATHS)
        d = self._json(self.HOST + '/api/site-config')
        rule = (d or {}).get('apiRule') or {}
        for k, v in (rule.get('paths') or {}).items():
            if k in paths and isinstance(v, str) and v.startswith('/'):
                paths[k] = v
        self._paths = paths
        return paths
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': []}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent('home', 1).get('list', [])
            if lst: return {'list': lst}
        except Exception: pass
        return {'list': [self._fail()]}
    def _card(self, it):
        name = self._clean(it.get('vodName'))
        vid = str(it.get('vodId') or '')
        if not name or not vid or BAD.search(name): return None
        pic = str(it.get('vodPic') or '')
        if pic.startswith('//'): pic = 'https:' + pic
        card = {'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                'vod_remarks': self._clean(it.get('vodRemarks'))}
        self._meta[vid] = card
        return card
    def _list(self, tid, pg):
        paths = self._api_paths()
        q = {'page': pg, 'pageSize': 24}
        if tid != 'home': q['typeId'] = tid
        d = self._json(self.HOST + paths['catalog'] + '?' + urllib.parse.urlencode(q))
        items = []
        for it in (d or {}).get('list') or []:
            c = self._card(it)
            if c: items.append(c)
        if not items and (d or {}).get('code') == 4001:
            self._last_err = '站点需要验证码'
        return items
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            items = self._list(str(tid), pg)
            if not items: self._last_err = self._last_err or '列表无数据'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            key = self._clean(key)
            seen, items = set(), []
            self._api_paths()
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=6) as ex:
                for cards in ex.map(lambda t: self._list(t, 1),
                                    [t for t, _ in self.CLASSES]):
                    for c in cards:
                        if key and key in c['vod_name'] and c['vod_id'] not in seen:
                            seen.add(c['vod_id']); items.append(c)
            if not items:
                self._last_err = '站内搜索需验证码, 首屏未匹配到「%s」, 请用分类浏览' % key
            return self._page(items, 1, pagecount=1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        paths = self._api_paths()
        out = []
        for vid in ids:
            vid = re.sub(r'\D', '', str(vid or ''))
            if not vid: continue
            meta = self._meta.get(vid, {})
            d = self._json(self.HOST + paths['detail'].replace(':id', vid))
            data = (d or {}).get('data') or {}
            if not data:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid)); continue
            lines, urls = [], []
            for src in data.get('playSources') or []:
                code = str(src.get('sourceCode') or '')
                eps = []
                for i, ep in enumerate(src.get('episodes') or []):
                    eps.append('%s$%s|%s|%d' % (self._ep(ep.get('name')), vid, code, i + 1))
                if eps:
                    lines.append(self._clean(src.get('sourceName')) or code or '线路')
                    urls.append('#'.join(eps))
            if not lines: lines, urls = ['播放'], ['播放$' + vid]
            pic = str(data.get('vodPic') or meta.get('vod_pic') or '')
            if pic.startswith('//'): pic = 'https:' + pic
            out.append({'vod_id': vid,
                        'vod_name': self._clean(data.get('vodName')) or meta.get('vod_name', vid),
                        'vod_pic': pic,
                        'vod_remarks': self._clean(data.get('vodRemarks')),
                        'vod_year': self._clean(data.get('vodYear')),
                        'vod_area': self._clean(data.get('vodArea')),
                        'vod_actor': self._clean(data.get('vodActor')),
                        'vod_director': self._clean(data.get('vodDirector')),
                        'vod_content': self._clean(data.get('vodContent') or data.get('vodBlurb')),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def _play(self, url, referer, kind=''):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        fmt = 'application/x-mpegURL' if ('.m3u8' in url.lower() or kind == 'm3u8') else 'video/mp4'
        # 解析接口返回的直链常无扩展名(capcutvod等), kind明确时直接parse=0
        if url.startswith('http') and (kind in ('mp4', 'm3u8', 'flv') or
                                       '.m3u8' in url or '.mp4' in url or '.flv' in url):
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
        if raw.startswith('http'):
            return self._play(raw, self.HOST + '/')
        parts = raw.split('|')
        vid = re.sub(r'\D', '', parts[0]) if parts else ''
        code = parts[1] if len(parts) > 1 else ''
        ep = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        if vid:
            paths = self._api_paths()
            d = self._json(self.HOST + paths['resolve'],
                           data={'vodId': int(vid), 'sourceCode': code, 'ep': ep})
            url = str((d or {}).get('playUrl') or (d or {}).get('url') or '')
            if url.startswith('http'):
                return self._play(url, self.HOST + '/', str((d or {}).get('kind') or ''))
            self._last_err = self._clean((d or {}).get('message')) or self._last_err or '解析无直链'
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': '%s/anime/%s?from=%s&ep=%d' % (self.HOST, vid, code, ep),
                'header': {'User-Agent': UA, 'Referer': self.HOST + '/'},
                'format': 'video/mp4'}
