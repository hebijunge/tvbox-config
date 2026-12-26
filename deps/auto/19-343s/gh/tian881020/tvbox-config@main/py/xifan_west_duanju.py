# -*- coding: utf-8 -*-
"""[短剧]西饭短剧 TVBox/Py影视 单文件源 (type=3), 原创实现。
站点形态 (2026-12-18 自己 recon 实测): youlishipin 短剧公开 API 的西饭入口:
GET /xifan/drama/portalPage?reqType=aggregationPage&offset=&categoryNames=<分类名>
(分类名单独传才有数据, categoryId 与名不匹配时返回空; 精选传空名);
GET /xifan/search/getSearchList?keyword=&pageIndex= (标题带 <tag> 高亮需剥);
GET /xifan/drama/getDuanjuInfo?duanjuId=&source= 选集 playUrl 为
dj.youlishipin.com/duanju/video302 跳转签名 mp4。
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
NAME = '[短剧]西饭短剧'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5
TOTAL_LIMIT = 12
CACHE_TTL = 300
PAGE_SIZE = 30
# type_id 即 categoryNames; '' 为精选聚合
CLASSES = [('', '精选'), ('都市', '都市'), ('大女主', '大女主'),
           ('现代言情', '现代言情'), ('豪门', '豪门'), ('逆袭', '逆袭'),
           ('穿越', '穿越'), ('青春', '青春'), ('打脸虐渣', '打脸虐渣')]
SNAP_B64 = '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'
_BAD = ('未成年', '偷拍', '乱伦', '幼女', '萝莉')


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _snapshot_list():
    try:
        d = json.loads(zlib.decompress(
            base64.b64decode(SNAP_B64)).decode('utf-8'))
        if isinstance(d, dict) and d.get('list'):
            return [dict(x) for x in d['list']]
    except Exception:
        pass
    return []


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

    def _headers(self, extra=None):
        h = {'User-Agent': UA, 'Referer': self.host + '/',
             'Accept': 'application/json,text/html,*/*',
             'Accept-Language': 'zh-CN,zh;q=0.9',
             'Accept-Encoding': 'gzip'}
        if extra:
            h.update(extra)
        return h

    def _req_once(self, url, headers, timeout):
        req = urllib.request.Request(url, headers=headers, method='GET')
        try:
            rsp = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return e.code, ''
        except ssl.SSLError:
            ctx = ssl._create_unverified_context()
            rsp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raw = rsp.read()
        if (rsp.headers.get('Content-Encoding') or '').lower() == 'gzip':
            try:
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            except Exception:
                pass
        return rsp.getcode(), raw.decode('utf-8', 'replace')

    def _get_text(self, url, deadline):
        """成功返回text并缓存5分钟; 失败抛RuntimeError(原因), 不缓存失败。"""
        with self._lock:
            hit = self._cache.get(url)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        hdrs = self._headers()
        last = '未知错误'
        while True:
            remain = deadline - time.time()
            if remain <= 0.3:
                raise RuntimeError(last)
            try:
                status, text = self._req_once(
                    url, hdrs, min(REQ_TIMEOUT, remain))
                if status == 200 and len(text) >= 2:
                    with self._lock:
                        self._cache[url] = (time.time(), text)
                    return text
                last = 'HTTP %s' % status if status else '空响应'
                if status in (403, 404):
                    raise RuntimeError(last + '(站点拦截或不存在)')
            except RuntimeError:
                raise
            except Exception as e:
                if _requests is not None and deadline - time.time() > 1:
                    try:
                        r = _requests.get(
                            url, headers=hdrs,
                            timeout=min(REQ_TIMEOUT,
                                        deadline - time.time()),
                            verify=False)
                        r.encoding = 'utf-8'
                        if r.status_code == 200 and len(r.text) >= 2:
                            with self._lock:
                                self._cache[url] = (time.time(), r.text)
                            return r.text
                        last = 'HTTP %s' % r.status_code
                    except Exception:
                        pass
                name = type(e).__name__
                last = '超时' if ('Timeout' in name
                                  or 'timed out' in str(e)) \
                    else '连接失败(%s)' % name
            if deadline - time.time() <= 0.3:
                raise RuntimeError(last)
            time.sleep(0.3)

    def _get_json(self, url, deadline):
        text = self._get_text(url, deadline)
        try:
            d = json.loads(text)
        except Exception:
            raise RuntimeError('接口返回非JSON')
        if not isinstance(d, dict):
            raise RuntimeError('接口返回结构异常')
        if d.get('ret') not in (0, None):
            msg = str(d.get('errmsg') or '').strip()
            raise RuntimeError('接口ret=%s%s' % (d.get('ret'),
                                                 (': ' + msg) if msg else ''))
        return d

    # ---- 数据组装 ----
    @staticmethod
    def _card(vo):
        if not isinstance(vo, dict):
            return None
        title = _clean(vo.get('title'))
        did = str(vo.get('duanjuId') or '').strip()
        if not title or not did:
            return None
        if any(b in title for b in _BAD):
            return None
        total = vo.get('total') or ''
        return {'vod_id': '%s::%s' % (str(vo.get('source') or ''), did),
                'vod_name': title,
                'vod_pic': str(vo.get('coverImageUrl') or ''),
                'vod_remarks': ('共%s集' % total) if total else ''}

    def _cards(self, result):
        cards, seen = [], set()
        for el in (result or {}).get('elements') or []:
            if not isinstance(el, dict):
                continue
            for item in el.get('contents') or []:
                if not isinstance(item, dict):
                    continue
                card = self._card(item.get('duanjuVo'))
                if card and card['vod_id'] not in seen:
                    seen.add(card['vod_id'])
                    cards.append(card)
        return cards

    def _common_qs(self):
        return {'quickEngineVersion': '-1', 'scene': '',
                'categoryVersion': '1', 'density': '1.5',
                'pageID': 'page_theater', 'version': '2001001',
                'androidVersionCode': '28',
                'requestId': str(int(time.time())) + 'aa498144140ef297',
                'appId': 'drama', 'teenMode': 'false',
                'userBaseMode': 'false'}

    def _portal(self, category_name, page, deadline):
        qs = {'reqType': 'aggregationPage',
              'offset': (page - 1) * PAGE_SIZE,
              'categoryId': '', 'categoryNames': category_name}
        qs.update(self._common_qs())
        url = self.host + '/xifan/drama/portalPage?' + \
            urllib.parse.urlencode(qs)
        d = self._get_json(url, deadline)
        result = d.get('result') or {}
        return self._cards(result), bool(result.get('hasMore'))

    def _search(self, wd, page, deadline):
        qs = {'keyword': wd, 'pageIndex': page, 'version': '2001001',
              'androidVersionCode': '28',
              'requestId': str(int(time.time())) + 'ea3a14bc0317d76f',
              'appId': 'drama', 'teenMode': 'false',
              'userBaseMode': 'false'}
        url = self.host + '/xifan/search/getSearchList?' + \
            urllib.parse.urlencode(qs)
        d = self._get_json(url, deadline)
        result = d.get('result') or {}
        return self._cards(result), bool(result.get('hasMore'))

    # ---- 首页: 快照秒开 + 后台刷新 ----
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                cards, _more = self._portal('都市', 1, self._deadline())
                if cards:
                    with self._lock:
                        self._home_list = cards[:36]
            except Exception:
                pass
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def homeContent(self, filter=None):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or _snapshot_list()
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n in CLASSES],
                'filters': {}, 'list': [dict(x) for x in lst]}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or _snapshot_list()
        return {'list': [dict(x) for x in lst]}

    def _list_result(self, cards, page, pagecount):
        return {'list': cards, 'page': page, 'pagecount': pagecount,
                'limit': PAGE_SIZE, 'total': pagecount * PAGE_SIZE}

    def _fail_result(self, reason, page=1):
        return {'list': [self._fail_item(reason)], 'page': page,
                'pagecount': page, 'limit': PAGE_SIZE, 'total': PAGE_SIZE}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        name = str(tid or '').strip()
        # 兼容 extend 里传 area/category 的旧习惯
        ext = self._as_dict(extend)
        if not name and ext:
            name = str(ext.get('area') or ext.get('category') or '').strip()
            if '@' in name:
                name = name.split('@', 1)[1]
        try:
            cards, has_more = self._portal(name, page, self._deadline())
            if not cards:
                raise RuntimeError('无数据' if page == 1 else '已到最后一页')
            return self._list_result(
                cards, page, page + 1 if has_more else page)
        except Exception as e:
            return self._fail_result(str(e), page)

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return self._fail_result('关键词为空', page)
        try:
            cards, has_more = self._search(wd, page, self._deadline())
            if not cards:
                raise RuntimeError('未搜到「%s」' % wd if page == 1
                                   else '已到最后一页')
            pagecount = page + 1 if (has_more or len(cards) >= 10) else page
            return self._list_result(cards, page, pagecount)
        except Exception as e:
            return self._fail_result(str(e), page)

    def _detail_fail(self, vid, reason):
        return {'list': [{'vod_id': str(vid or 'error'),
                          'vod_name': '加载失败: %s' % reason,
                          'vod_pic': '', 'vod_play_from': '提示',
                          'vod_play_url': '加载失败: %s$error' % reason}]}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        ids = str(ids or '')
        if '::' not in ids:
            return self._detail_fail(ids, '无效ID')
        src, did = ids.split('::', 1)
        qs = urllib.parse.urlencode({'duanjuId': did, 'source': src})
        try:
            d = self._get_json(
                self.host + '/xifan/drama/getDuanjuInfo?' + qs,
                self._deadline())
            r = d.get('result') or {}
            if not isinstance(r, dict) or not r:
                raise RuntimeError('详情返回结构异常')
        except Exception as e:
            return self._detail_fail(ids, str(e))
        eps = []
        for e in r.get('episodeList') or []:
            if not isinstance(e, dict):
                continue
            play = str(e.get('playUrl') or '').strip()
            if not play.startswith('http'):
                continue
            idx = e.get('index') or (len(eps) + 1)
            eps.append('第%s集$%s' % (idx, play))
        title = _clean(r.get('title'))
        if not eps:
            return self._detail_fail(ids, '无选集(可能需付费解锁)')
        total = r.get('total') or len(eps)
        remarks = '共%s集' % total
        if r.get('updateStatus') == 'over':
            remarks += ' 已完结'
        cats = [str(c) for c in (r.get('categories') or []) if str(c).strip()]
        vod = {'vod_id': ids, 'vod_name': title or did,
               'vod_pic': str(r.get('coverImageUrl') or ''),
               'vod_remarks': remarks,
               'type_name': '/'.join(cats[:3]) or '短剧',
               'vod_content': _clean(r.get('desc'))[:500],
               'vod_play_from': '西饭短剧',
               'vod_play_url': '#'.join(eps)}
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '').strip()
        if not url.startswith('http'):
            return {'parse': 0, 'url': '', 'msg': '播放参数无效'}
        if re.search(r'\.(m3u8|mp4)(\?|#|$)', url, re.I):
            return {'parse': 0, 'url': url, 'header': {'User-Agent': UA}}
        # video302 跳转签名 mp4: 先解析跳转拿直链, 失败原样交播放器
        try:
            req = urllib.request.Request(url, headers=self._headers(),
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
