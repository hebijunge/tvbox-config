# -*- coding: utf-8 -*-
# [小说]世界听书 app.365ting.com 原生接口: appHomeByCategory 栏目、chapter 章节、AppGetChapterUrl(签名) 章节m4a直链; 搜索扫栏目首屏匹配 (2026-12-20 自行实测新写)
# 规格: 单文件 class Spider(base.spider) 三重import fallback、type=3五接口、
# 移动UA、单请求5s/总12s、静态栏目秒开、失败显示原因不空白、parse=0直连优先。
import sys, re, json, time, gzip, zlib, base64, hashlib, threading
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
    NAME = '世界听书'
    CLASSES = [('6', '玄幻奇幻'), ('7', '都市言情'), ('8', '宫斗女频'), ('9', '官场商战'), ('10', '武侠仙侠'), ('11', '刑侦推理'), ('12', '探险科幻'), ('13', '重生穿越'), ('14', '恐怖惊悚'), ('15', '文学历史')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0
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
    def _http(self, url, referer=None, headers=None, data=None):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
        if body is not None: hdrs.setdefault('Content-Type', 'application/x-www-form-urlencoded')
        errs = []
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch) and body is None:
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
                else:
                    errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.request('POST' if body is not None else 'GET', url,
                                headers=hdrs, data=body, timeout=self._timeout(), verify=False)
                if r.text and 'cdndefend' in r.text[:2000]:
                    errs.append('站点浏览器验证拦截(HTTP %s)' % r.status_code)
                elif r.status_code < 400 and r.text:
                    return r.text
                else:
                    errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12) and not any('验证拦截' in x for x in errs):
            try:
                req = urllib.request.Request(url, headers=hdrs, data=body)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = next((e for e in errs if '验证拦截' in e), errs[-1] if errs else '网络超时')
        return ''
    def _json(self, url, referer=None, headers=None, data=None):
        text = self._http(url, referer, headers, data)
        if not text: return None
        t = text.strip()
        m = re.match(r'^[A-Za-z_$][\w$]*\((.*)\)\s*;?$', t, re.S)
        if m: t = m.group(1)
        try:
            d = json.loads(t)
            if isinstance(d, str):
                try: d = json.loads(d)
                except Exception: return d
            return d
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=''):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return base + url
        return url
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': []}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst: return {'list': lst}
        except Exception: pass
        return {'list': [self._fail()]}
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.mp3', '.m4a', '.flv', '.mkv')):
            if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
            elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url or '.m4a' in url or '.mp3' in url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer,
                'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    BASE = 'https://app.365ting.com/listen/Apitzg2025/'
    # 章节地址接口签名盐 (站点App公开参数, 缺签名服务端不给地址)
    _SALT = 'J9gSpfUlzYxE8Hn5IXiGaD2jVMrwAm0K'
    def _book_item(self, x):
        name = self._clean(x.get('bookTitle'))
        if not name or BAD.search(name): return None
        it = {'vod_id': str(x.get('id')), 'vod_name': name,
              'vod_pic': self._abs(x.get('bookImage')),
              'vod_remarks': ('%s·%s集' % (self._clean(x.get('bookAnchor')), x.get('count') or '?'))}
        self._meta[it['vod_id']] = dict(it, _desc=self._clean(x.get('bookDesc')),
                                        _author=self._clean(x.get('bookName')))
        return it
    def _list_cat(self, tid, pg, size=30):
        url = self.BASE + 'appHomeByCategory?' + urllib.parse.urlencode(
            {'categoryId': tid, 'page': pg, 'size': size})
        d = self._json(url, 'https://app.365ting.com/')
        data = (d or {}).get('data') or []
        return [x for x in (self._book_item(v) for v in data if isinstance(v, dict)) if x]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            items = self._list_cat(str(tid), pg)
            if not items: self._last_err = self._last_err or '列表无数据'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        # 官方搜索接口需App令牌; 改为并行扫各栏目首屏按书名匹配
        self._begin()
        try:
            kw = str(key).strip()
            results = {}
            def scan(tid):
                try:
                    sp = type(self)(); sp._begin()
                    for it in sp._list_cat(tid, 1, 60):
                        if kw in it['vod_name']:
                            results[it['vod_id']] = it
                            self._meta[it['vod_id']] = sp._meta.get(it['vod_id'], it)
                except Exception:
                    pass
            threads = [threading.Thread(target=scan, args=(t,), daemon=True)
                       for t, _n in self.CLASSES]
            for th in threads: th.start()
            for th in threads: th.join(timeout=max(0.5, self._deadline - time.time()))
            items = list(results.values())
            if not items: self._last_err = '栏目首屏未搜到(官方搜索需App令牌)'
            return self._page(items, 1, 1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for bid in ids:
            bid = str(bid).strip()
            if not bid or bid == 'fail': continue
            meta = self._meta.get(bid, {})
            eps, total, name, pic = [], 0, meta.get('vod_name', ''), meta.get('vod_pic', '')
            page = 1
            while page <= 4 and time.time() < self._deadline - 0.5:
                url = self.BASE + 'chapter?' + urllib.parse.urlencode(
                    {'size': 1000, 'page': page, 'sort': 'asc', 'bookId': bid})
                d = self._json(url, 'https://app.365ting.com/')
                data = (d or {}).get('data') or {}
                lst = data.get('list') or []
                total = int(data.get('count') or total or 0)
                for ch in lst:
                    cid = ch.get('chapterId') or ch.get('url')
                    if not cid: continue
                    if not name: name = self._clean(ch.get('bookTitle'))
                    if not pic: pic = self._abs(ch.get('bookImage'))
                    eps.append(self._ep(ch.get('title')) + '$%s|%s' % (bid, cid))
                if not lst or (total and len(eps) >= total): break
                page += 1
            if not eps:
                out.append(dict(meta, vod_id=bid,
                                vod_name=name or '加载失败: ' + (self._last_err or '无章节'),
                                vod_play_from='听书', vod_play_url='重试$' + bid)); continue
            out.append({'vod_id': bid, 'vod_name': name or bid, 'vod_pic': pic,
                        'vod_remarks': meta.get('vod_remarks', '') or ('共%s集' % (total or len(eps))),
                        'vod_actor': meta.get('vod_remarks', ''),
                        'vod_content': meta.get('_desc', ''),
                        'vod_play_from': '听书', 'vod_play_url': '#'.join(eps)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        pid = str(id or '')
        if pid.startswith('http'):
            return self._play(pid, 'https://app.365ting.com/', 'audio/mpeg')
        if '|' not in pid:
            d = self.detailContent([pid]).get('list') or []
            if d:
                ep = str(d[0].get('vod_play_url') or '').split('#')[0]
                if '$' in ep: pid = ep.split('$', 1)[1]
        if '|' in pid:
            bid, cid = pid.split('|', 1)
            for path in ('AppGetChapterUrl', 'AppGetChapterUrl2023'):
                if time.time() > self._deadline - 0.5: break
                ts = str(int(time.time() * 1000))
                sign = hashlib.md5((hashlib.md5((ts + self._SALT).encode()).hexdigest()
                                    + self._SALT).encode()).hexdigest()
                url = self.BASE + path + '?' + urllib.parse.urlencode(
                    {'timeStamp': ts, 'uid': '', 'chapterId': cid,
                     'addItParapet': sign, 'bookId': bid})
                d = self._json(url, 'https://app.365ting.com/')
                src = str((d or {}).get('src') or '')
                # 2023接口偶回占位mp3, 跳过
                if src.startswith('http') and 'shiyinp.mp3' not in src:
                    return self._play(src, 'https://app.365ting.com/', 'audio/mpeg')
            self._last_err = '章节地址接口无直链'
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': 'https://app.365ting.com/',
                'header': {'User-Agent': UA}, 'format': 'audio/mpeg'}
