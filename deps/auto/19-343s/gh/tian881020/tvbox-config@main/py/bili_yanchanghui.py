# -*- coding: utf-8 -*-
# [音乐]哔哩演唱会 哔哩哔哩公开API(api.bilibili.com)自写源 (2026-12-20 实测)
# 栏目为首页快照(关键词类目); category/search=站内公开搜索, detail=分P列表,
# player=playurl fnval=1 取 mp4 直链 parse=0。规格: 单文件三重import fallback、
# 移动UA、单请求5s/总12s、失败显示原因不空白、过滤未成年/偷拍等关键词。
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
API = 'https://api.bilibili.com'

class Spider(_BaseSpider):
    NAME = '哔哩演唱会'
    CLASSES = [('演唱会超清', '演唱会筛选'), ('粤语歌曲超清', '粤语'), ('2022年热们歌曲超清', '热榜'), ('抖音神曲超清', '抖音神曲'), ('经典老歌超清', '经典老歌'), ('DJ歌曲超清', 'DJ'), ('网红翻唱歌曲超清', '网红翻唱'), ('韩国女团演唱会超清', '韩国女团')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._cookie = ''; self._last_err = ''; self._deadline = 0; self._meta = {}
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''): pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg, 'pagecount': 999 if len(items) >= 20 else pg,
                'limit': len(items), 'total': 9999}
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _http(self, url):
        hdrs = {'User-Agent': UA, 'Referer': 'https://www.bilibili.com/',
                'Accept': 'application/json,*/*', 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if self._cookie: hdrs['Cookie'] = self._cookie
        errs = []
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch):
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict): text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400): return text
                errs.append('HTTP %s' % code)
            except Exception as e: errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                raw = r.read(4 * 1024 * 1024)
                enc = (r.headers.get('Content-Encoding') or '').lower()
                if 'gzip' in enc: raw = gzip.decompress(raw)
                elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                return raw.decode('utf-8', 'ignore')
        except Exception as e: errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() >= (self._deadline or 0) and self._deadline:
            self._last_err = errs[-1] if errs else '网络超时'
            return ''
        try:
            import requests as _rq
            r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
            if r.status_code < 400 and r.text: return r.text
            errs.append('HTTP %s' % r.status_code)
        except ImportError: pass
        except Exception as e: errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _json(self, url):
        t = self._http(url)
        if not t: return None
        try: return json.loads(t)
        except Exception: self._last_err = '接口返回异常'; return None
    def _ensure_cookie(self):
        if self._cookie: return
        d = self._json(API + '/x/frontend/finger/spi')
        try:
            x = d['data']; self._cookie = 'buvid3=%s; buvid4=%s' % (x['b_3'], x['b_4'])
        except Exception: pass
    def _search(self, kw, pg):
        self._begin(); self._ensure_cookie()
        url = (API + '/x/web-interface/search/type?search_type=video&keyword='
               + urllib.parse.quote(kw) + '&page=%d' % pg)
        d = self._json(url)
        if not d or d.get('code') != 0:
            if d: self._last_err = '搜索接口 code=%s %s' % (d.get('code'), d.get('message', ''))
            return []
        items = []
        for v in (d.get('data') or {}).get('result') or []:
            title = self._clean(v.get('title'))
            if not title or BAD.search(title): continue
            pic = str(v.get('pic') or '')
            if pic.startswith('//'): pic = 'https:' + pic
            elif pic.startswith('http://'): pic = 'https://' + pic[7:]
            items.append({'vod_id': str(v.get('bvid') or ''), 'vod_name': title,
                           'vod_pic': pic,
                           'vod_remarks': self._clean(v.get('duration') or v.get('author') or '')})
            self._meta[str(v.get('bvid'))] = (title, pic)
        return items
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}}
    def homeVideoContent(self):
        return self.categoryContent(self.CLASSES[0][0], 1)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg))
        except Exception: pg = 1
        return self._page(self._search(str(tid), pg), pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg))
        except Exception: pg = 1
        return self._page(self._search(str(key).strip(), pg), pg)
    def detailContent(self, ids):
        self._begin(); self._ensure_cookie()
        bv = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        if not re.match(r'^BV[0-9A-Za-z]+$', bv):
            return {'list': [self._fail('无效的视频ID')]}
        title, pic = self._meta.get(bv, ('', ''))
        eps = []
        d = self._json(API + '/x/player/pagelist?bvid=' + bv)
        if d and d.get('code') == 0:
            for p in d.get('data') or []:
                name = self._clean(p.get('part')) or ('第%dP' % p.get('page', 1))
                name = name.replace('$', ' ').replace('#', ' ')[:50]
                eps.append('%s$%s|%s' % (name, bv, p.get('cid')))
                if not title: title = name
        if not eps:
            return {'list': [self._fail()]}
        return {'list': [{'vod_id': bv, 'vod_name': title or bv, 'vod_pic': pic,
                            'vod_remarks': '%dP' % len(eps),
                            'vod_play_from': '哔哩直连', 'vod_play_url': '#'.join(eps)}]}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin(); self._ensure_cookie()
        m = re.match(r'^(BV[0-9A-Za-z]+)\|(\d+)$', str(id).strip())
        if not m:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA, 'Referer': 'https://www.bilibili.com/'}}
        bv, cid = m.group(1), m.group(2)
        for qn in (64, 32, 16):
            d = self._json('%s/x/player/playurl?bvid=%s&cid=%s&qn=%d&fnval=1&fourk=0'
                           % (API, bv, cid, qn))
            try:
                url = d['data']['durl'][0]['url']
                if url:
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                            'header': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36', 'Cookie': self._cookie,
                                       'Referer': 'https://www.bilibili.com/'}}
            except Exception: continue
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                'header': {'User-Agent': UA, 'Referer': 'https://www.bilibili.com/'}}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.m3u8', '.mp4', '.flv', '.mp3', '.m4a'))
    def manualVideoCheck(self): return False
    def localProxy(self, param): return [404, 'text/plain', '', '']
