# -*- coding: utf-8 -*-
"""[短剧]喜番短剧 TVBox/Py影视 单文件源 (type=3), 原创实现。
站点形态 (2026-12-18 自己 recon 实测): youlishipin短剧公开API: POST /xifan/drama/portalPage {reqType:aggregationPage,categoryId:"",offset,limit}; GET /xifan/search/getSearchList?keyword=&pageIndex=; GET /xifan/drama/getDuanjuInfo?source=&duanjuId= 选集playUrl为video302跳转mp4。
规矩: 首页快照(base64+zlib)秒开+后台刷新; Redmi Turbo 3 移动UA;
单请求5s/单接口总时限12s; 失败显示「加载失败: 原因」不空白不缓存失败,
成功缓存5分钟; urllib优先, requests仅兜底。extend可传 {"host": "..."} 换域名。
"""
import base64
import gzip
import html as _html
import io
import json
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        try:
            from base import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                def log(self, *args):
                    pass
try:
    import requests as _requests
except Exception:
    _requests = None

HOST = 'https://xifan-api-cn.youlishipin.com'
NAME = '[短剧]喜番短剧'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5
TOTAL_LIMIT = 12
CACHE_TTL = 300
PAGE_SIZE = 30
CLASSES = [('', '精选短剧'), ('都市', '都市'), ('古装', '古装'), ('逆袭', '逆袭'), ('甜宠', '甜宠'), ('总裁', '总裁'), ('重生', '重生'), ('战神', '战神')]
SNAP_B64 = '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'
_BAD = ('未成年', '偷拍', '乱伦', '幼女', '萝莉')


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _safe(s):
    return str(s or '').replace('$', '＄').replace('#', '＃').strip()


def _ok_title(s):
    return not any(b in str(s or '') for b in _BAD)


def _snapshot():
    try:
        d = json.loads(zlib.decompress(
            base64.b64decode(SNAP_B64)).decode('utf-8'))
        if isinstance(d, dict) and d.get('list'):
            return d
    except Exception:
        pass
    return {'class': [{'type_id': t, 'type_name': n} for t, n in CLASSES],
            'filters': {}, 'list': []}


class Spider(BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self._cache = {}
        self._lock = threading.Lock()
        self._home_list = None
        self._refreshing = False

    def init(self, extend=''):
        ext = self._as_dict(extend)
        h = str(ext.get('host') or '').strip()
        if h:
            if not h.startswith('http'):
                h = 'https://' + h
            self.host = h.rstrip('/')
        return True

    def getName(self):
        return NAME

    def getDependence(self):
        return []

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|webm|ts|mp3|m4a)(\?|#|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    def action(self, action):
        return ''

    @staticmethod
    def _as_dict(v):
        if isinstance(v, dict):
            return v
        if isinstance(v, str) and v.strip().startswith('{'):
            try:
                d = json.loads(v)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    @staticmethod
    def _page(pg):
        try:
            return max(int(str(pg)), 1)
        except Exception:
            return 1

    @staticmethod
    def _deadline():
        return time.time() + TOTAL_LIMIT

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'error', 'vod_name': '加载失败: %s' % reason,
                'vod_pic': '', 'vod_remarks': '点返回重试'}

    def _headers(self, referer=None, extra=None):
        h = {'User-Agent': UA, 'Referer': referer or (self.host + '/'),
             'Accept': 'text/html,application/json,*/*',
             'Accept-Language': 'zh-CN,zh;q=0.9',
             'Accept-Encoding': 'gzip'}
        if extra:
            h.update(extra)
        return h

    def _req_once(self, method, url, body, headers, timeout):
        req = urllib.request.Request(url, data=body, headers=headers,
                                     method=method)
        try:
            rsp = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return e.code, '', e.headers
        except ssl.SSLError:
            ctx = ssl._create_unverified_context()
            rsp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raw = rsp.read()
        if (rsp.headers.get('Content-Encoding') or '').lower() == 'gzip':
            try:
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            except Exception:
                pass
        return rsp.getcode(), raw.decode('utf-8', 'replace'), rsp.headers

    def _req(self, method, url, deadline, data=None, json_body=None,
             headers=None, referer=None, min_len=2):
        """成功返回text; 失败抛RuntimeError(原因); 失败不缓存。"""
        body = None
        hdrs = self._headers(referer, headers)
        if json_body is not None:
            body = json.dumps(json_body).encode('utf-8')
            hdrs['Content-Type'] = 'application/json'
        elif data is not None:
            body = urllib.parse.urlencode(data).encode('utf-8')
            hdrs['Content-Type'] = 'application/x-www-form-urlencoded'
        key = method + ' ' + url + ' ' + (body.decode('utf-8', 'ignore')
                                          if body else '')
        with self._lock:
            hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        last = '未知错误'
        while True:
            remain = deadline - time.time()
            if remain <= 0.3:
                raise RuntimeError(last)
            try:
                status, text, _h = self._req_once(
                    method, url, body, hdrs, min(REQ_TIMEOUT, remain))
                if status == 200 and len(text) >= min_len:
                    with self._lock:
                        self._cache[key] = (time.time(), text)
                    return text
                last = 'HTTP %s' % status if status else '空响应'
                if status in (403, 404):
                    raise RuntimeError(last + '(站点拦截或不存在)')
            except RuntimeError:
                raise
            except Exception as e:
                if _requests is not None and deadline - time.time() > 1:
                    try:
                        r = _requests.request(
                            method, url, data=body, headers=hdrs,
                            timeout=min(REQ_TIMEOUT,
                                        deadline - time.time()),
                            verify=False)
                        r.encoding = 'utf-8'
                        if r.status_code == 200 and len(r.text) >= min_len:
                            with self._lock:
                                self._cache[key] = (time.time(), r.text)
                            return r.text
                        last = 'HTTP %s' % r.status_code
                    except Exception:
                        pass
                name = type(e).__name__
                last = '超时' if ('Timeout' in name or 'timed out' in str(e)
                                  ) else '连接失败(%s)' % name
            if deadline - time.time() <= 0.3:
                raise RuntimeError(last)
            time.sleep(0.3)

    def _get(self, url, deadline, **kw):
        return self._req('GET', url, deadline, **kw)

    def _json(self, method, url, deadline, **kw):
        text = self._req(method, url, deadline, **kw)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError('接口返回非JSON')

    def _abs(self, u):
        u = _html.unescape(str(u or '')).strip()
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    # ---- 首页: 快照秒开 + 后台刷新 ----
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                cards = self._home_fetch(self._deadline())
                if cards:
                    with self._lock:
                        self._home_list = cards[:48]
            except Exception:
                pass
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def homeContent(self, filter=None):
        self._refresh_home_bg()
        snap = _snapshot()
        with self._lock:
            lst = self._home_list or [dict(x) for x in snap.get('list') or []]
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n in CLASSES],
                'filters': snap.get('filters') or {},
                'list': lst}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or \
                [dict(x) for x in _snapshot().get('list') or []]
        return {'list': lst}

    def _list_result(self, cards, page, pagecount=None):
        if pagecount is None:
            pagecount = page + 1 if len(cards) >= PAGE_SIZE else page
        return {'list': cards, 'page': page, 'pagecount': pagecount,
                'limit': PAGE_SIZE, 'total': pagecount * PAGE_SIZE}

    def _fail_result(self, reason, page=1):
        return {'list': [self._fail_item(reason)], 'page': page,
                'pagecount': page, 'limit': PAGE_SIZE, 'total': PAGE_SIZE}

    def _detail_fail(self, vid, reason):
        return {'list': [{'vod_id': str(vid or 'error'),
                          'vod_name': '加载失败: %s' % reason,
                          'vod_pic': '', 'vod_play_from': '提示',
                          'vod_play_url': '加载失败: %s$error' % reason}]}


    def _vo_card(self, vo):
        title = _clean(vo.get('title'))
        if not title or not _ok_title(title):
            return None
        total = vo.get('total') or ''
        return {'vod_id': '%s|%s' % (vo.get('source') or '',
                                     vo.get('duanjuId') or ''),
                'vod_name': title,
                'vod_pic': str(vo.get('coverImageUrl') or ''),
                'vod_remarks': ('共%s集' % total) if total else ''}

    def _contents_cards(self, result):
        cards, seen = [], set()
        for el in (result or {}).get('elements') or []:
            for item in el.get('contents') or []:
                vo = item.get('duanjuVo') or {}
                card = self._vo_card(vo)
                if card and card['vod_id'] not in seen:
                    seen.add(card['vod_id'])
                    cards.append(card)
        return cards

    def _portal(self, page, deadline):
        d = self._json('POST', self.host + '/xifan/drama/portalPage',
                       deadline,
                       json_body={'reqType': 'aggregationPage',
                                  'categoryId': '',
                                  'offset': (page - 1) * PAGE_SIZE,
                                  'limit': PAGE_SIZE})
        if d.get('ret') != 0:
            raise RuntimeError('接口ret=%s' % d.get('ret'))
        result = d.get('result') or {}
        return self._contents_cards(result), bool(result.get('hasMore'))

    def _search(self, wd, page, deadline):
        url = (self.host + '/xifan/search/getSearchList?keyword='
               + urllib.parse.quote(wd) + '&pageIndex=%d' % page)
        d = self._json('GET', url, deadline)
        if d.get('ret') != 0:
            raise RuntimeError('接口ret=%s' % d.get('ret'))
        return self._contents_cards(d.get('result') or {})

    def _home_fetch(self, deadline):
        cards, _more = self._portal(1, deadline)
        return cards

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        tid = str(tid or '')
        try:
            deadline = self._deadline()
            if tid:
                cards = self._search(tid, page, deadline)
                pagecount = page + 1 if len(cards) >= 10 else page
            else:
                cards, has_more = self._portal(page, deadline)
                pagecount = page + 1 if has_more else page
            if not cards:
                raise RuntimeError('无数据' if page == 1 else '已到最后一页')
            return self._list_result(cards, page, pagecount)
        except Exception as e:
            return self._fail_result(str(e), page)

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return self._fail_result('关键词为空', page)
        try:
            cards = self._search(wd, page, self._deadline())
            if not cards:
                raise RuntimeError('未搜到「%s」' % wd if page == 1
                                   else '已到最后一页')
            return self._list_result(
                cards, page, page + 1 if len(cards) >= 10 else page)
        except Exception as e:
            return self._fail_result(str(e), page)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        ids = str(ids or '')
        if '|' not in ids:
            return self._detail_fail(ids, '无效ID')
        src, did = ids.split('|', 1)
        url = (self.host + '/xifan/drama/getDuanjuInfo?source='
               + urllib.parse.quote(src) + '&duanjuId='
               + urllib.parse.quote(did))
        try:
            d = self._json('GET', url, self._deadline())
            if d.get('ret') != 0:
                raise RuntimeError('接口ret=%s' % d.get('ret'))
            r = d.get('result') or {}
        except Exception as e:
            return self._detail_fail(ids, str(e))
        eps = []
        for e in r.get('episodeList') or []:
            play = str(e.get('playUrl') or '')
            if not play:
                continue
            idx = e.get('index') or (len(eps) + 1)
            eps.append('第%s集$%s' % (idx, play))
        if not eps:
            return self._detail_fail(ids, '无选集(可能需付费解锁)')
        cats = r.get('categories') or []
        vod = {'vod_id': ids, 'vod_name': _clean(r.get('title')),
               'vod_pic': str(r.get('coverImageUrl') or ''),
               'vod_remarks': '共%s集' % (r.get('total') or len(eps)),
               'type_name': '/'.join(str(c) for c in cats[:3]),
               'vod_content': _clean(r.get('desc'))[:500],
               'vod_play_from': '喜番短剧',
               'vod_play_url': '#'.join(eps)}
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            return {'parse': 1, 'url': '', 'header': {}}
        # video302 跳转到签名mp4, 先解析跳转拿直链, 失败则原样交给播放器
        try:
            req = urllib.request.Request(
                url, headers=self._headers(),
                method='GET')

            class _NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, *a, **kw):
                    return None
            opener = urllib.request.build_opener(_NoRedirect)
            try:
                rsp = opener.open(req, timeout=REQ_TIMEOUT)
                loc = rsp.headers.get('Location') or ''
            except urllib.error.HTTPError as e:
                loc = e.headers.get('Location') or ''
            if loc.startswith('http'):
                return {'parse': 0, 'url': loc,
                        'header': {'User-Agent': UA}}
        except Exception:
            pass
        return {'parse': 0, 'url': url, 'header': {'User-Agent': UA}}

