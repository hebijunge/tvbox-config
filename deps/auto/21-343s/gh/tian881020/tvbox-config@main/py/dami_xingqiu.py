# -*- coding: utf-8 -*-
"""[影视]大米星球 TVBox/Py影视 单文件源 (type=3), 原创实现。
站点形态 (2026-12-18 自己 recon 实测): MacCMS HTML: /vodshow/{tid}----------{page}-.html 分类, /vodsearch/{wd}-------------.html 搜索, /voddetail/{id}.html 选集, /vodplay/{id}-{sid}-{nid}.html 内嵌player_aaaa(encrypt=0明文m3u8)。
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

HOST = 'https://www.dmxq22.com'
NAME = '[影视]大米星球'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5
TOTAL_LIMIT = 12
CACHE_TTL = 300
PAGE_SIZE = 30
CLASSES = [('20', '电影'), ('21', '电视剧'), ('22', '动漫'), ('23', '综艺'), ('36', '短剧')]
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


    # ---- MacCMS HTML 卡片/详情/播放页解析 ----
    def _cards(self, text):
        text = text or ''
        if '\\"' in text or '\\u' in text:
            text = text.replace('\\"', '"').replace('\\/', '/')
            text = re.sub(r'\\u([0-9a-fA-F]{4})',
                          lambda m: chr(int(m.group(1), 16)), text)
        out, seen = [], set()
        for m in re.finditer(
                r'<a[^>]+href="(/voddetail/(\d+)\.html)"[^>]*'
                r'title="([^"]+)"[^>]*>(.*?)</a>', text or '', re.S):
            vid, title, inner = m.group(2), _clean(m.group(3)), m.group(4)
            if vid in seen or not title or not _ok_title(title):
                continue
            seen.add(vid)
            seg = text[m.start():m.start() + 1600]
            pic = ''
            for attr in ('data-src', 'data-original', 'src'):
                mp = re.search(attr + r'="([^"]+\.(?:jpg|jpeg|png|webp)'
                               r'[^"]*)"', inner + seg, re.I)
                if mp and 'data:image' not in mp.group(1):
                    pic = mp.group(1)
                    break
            if not pic:
                mb = re.search(r'url\((https?://[^)]+)\)', seg)
                pic = mb.group(1) if mb else ''
            remarks = ''
            mr = re.search(r'(更新至[^<]{1,12}|已完结|HD|第\d+集|'
                           r'\d+\.\d分)', _clean(seg))
            if mr:
                remarks = mr.group(1)
            out.append({'vod_id': vid, 'vod_name': title,
                        'vod_pic': self._abs(pic) if pic else '',
                        'vod_remarks': remarks})
        if not out:
            for m in re.finditer(
                    r'<a[^>]+href="/voddetail/(\d+)\.html"[^>]*>(.*?)</a>',
                    text, re.S):
                vid, inner = m.group(1), m.group(2)
                if vid in seen:
                    continue
                seg = text[max(0, m.start() - 800):m.start() + 800]
                title = ''
                mh = re.search(r'<h[123][^>]*>([^<]+)</h[123]>', inner)
                if mh:
                    title = _clean(mh.group(1))
                if not title:
                    ma = re.search(r'alt="([^"]+)"', inner) or                         re.search(r'alt="([^"]+)"', seg)
                    title = _clean(ma.group(1)) if ma else ''
                if not title:
                    title = _clean(inner)
                title = title.replace('封面图', '').strip()
                if (not title or len(title) > 40 or not _ok_title(title)
                        or title in ('影片详情', '立即播放', '更多', '详情')):
                    continue
                seen.add(vid)
                pic = ''
                for attr in ('data-src', 'data-original', 'src'):
                    mp = re.search(attr + r'="([^"]+\.(?:jpg|jpeg|png|'
                                   r'webp)[^"]*)"', inner + seg, re.I)
                    if mp and 'data:image' not in mp.group(1):
                        pic = mp.group(1)
                        break
                out.append({'vod_id': vid, 'vod_name': title,
                            'vod_pic': self._abs(pic) if pic else '',
                            'vod_remarks': ''})
        return out

    def _detail_meta(self, text, vid):
        mt = re.search(r'<title>([^<]+)</title>', text)
        title = _clean(mt.group(1)) if mt else ''
        title = re.split(r'[_\-—|]|在线观看|高清完整版|免费观看', title)[0]
        mb = re.search(r'《([^》]+)》', title)
        if mb:
            title = mb.group(1)
        title = title.strip('《》 ')
        pic = ''
        mp = re.search(r'property="og:image" content="([^"]+)"', text)
        if mp:
            pic = mp.group(1)
        if not pic:
            mp = re.search(r'<img[^>]+(?:data-src|src)="([^"]+\.(?:jpg|'
                           r'jpeg|png|webp)[^"]*)"[^>]*alt="' +
                           re.escape(title[:8]), text)
            pic = mp.group(1) if mp else ''

        def field(*labels):
            for label in labels:
                mm = re.search(label + r'[:：]\s*(.*?)(?:</|\n|<br)',
                               text, re.S)
                if mm:
                    v = _clean(mm.group(1))
                    if v and len(v) < 200:
                        return v
            return ''
        year = ''
        my = re.search(r'(?:年份|年代)[:：]\s*((?:19|20)\d{2})', text)
        if my:
            year = my.group(1)
        content = ''
        mc = re.search(r'property="og:description" content="([^"]+)"', text)
        if mc:
            content = _clean(mc.group(1))[:500]
        return {'vod_id': vid, 'vod_name': title or ('影片' + vid),
                'vod_pic': self._abs(pic) if pic else '',
                'vod_year': year, 'vod_area': field('地区', '国家'),
                'vod_actor': field('主演', '演员'),
                'vod_director': field('导演'),
                'vod_remarks': field('状态', '更新'),
                'vod_content': content}

    def _episodes(self, text, vid, max_lines=6):
        """返回 [(sid, [(nid, 集名), ...]), ...] 按sid升序, 截前max_lines条线。"""
        groups = {}
        for m in re.finditer(
                r'href="/vodplay/' + vid + r'-(\d+)-(\d+)\.html"'
                r'[^>]*>(.*?)</a>', text or '', re.S):
            sid, nid = int(m.group(1)), int(m.group(2))
            name = _safe(_clean(m.group(3))) or ('第%d集' % nid)
            if len(name) > 30:
                name = '第%d集' % nid
            groups.setdefault(sid, {})[nid] = name
        out = []
        for sid in sorted(groups)[:max_lines]:
            eps = [(nid, groups[sid][nid]) for nid in sorted(groups[sid])]
            if eps:
                out.append((sid, eps))
        return out

    def _player_aaaa_url(self, text):
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>',
                      text or '', re.S)
        if not m:
            m2 = re.search(r'https?://[^"\' ]+\.m3u8[^"\' ]*', text or '')
            return m2.group(0) if m2 else ''
        try:
            d = json.loads(m.group(1))
        except Exception:
            return ''
        url = str(d.get('url') or '')
        enc = str(d.get('encrypt') or '0')
        try:
            if enc == '1':
                url = urllib.parse.unquote(url)
            elif enc == '2':
                url = urllib.parse.unquote(
                    base64.b64decode(url).decode('utf-8', 'ignore'))
        except Exception:
            pass
        return url if url.startswith('http') else ''


    SEARCH_FMT = '/vodsearch/{wd}-------------.html'
    CAT_FMT = ''

    def _home_fetch(self, deadline):
        return self._cards(self._get(self.host + '/', deadline))

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        tid = str(tid or CLASSES[0][0])
        try:
            cards = self._cat_cards(tid, page, self._deadline(),
                                    self._as_dict(extend)
                                    or self._as_dict(filter))
            if not cards:
                raise RuntimeError('无数据' if page == 1 else '已到最后一页')
            return self._list_result(cards, page)
        except Exception as e:
            return self._fail_result(str(e), page)

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return self._fail_result('关键词为空', page)
        url = self.host + self.SEARCH_FMT.format(
            wd=urllib.parse.quote(wd), page=page)
        try:
            cards = self._cards(self._get(url, self._deadline()))
            if not cards:
                raise RuntimeError('未搜到「%s」' % wd if page == 1
                                   else '已到最后一页')
            return self._list_result(cards, page, page)
        except Exception as e:
            return self._fail_result(str(e), page)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        m = re.search(r'(\d+)', str(ids or ''))
        vid = m.group(1) if m else ''
        if not vid or str(ids).strip() == 'error':
            return self._detail_fail(ids, '无效ID')
        try:
            text = self._get('%s/voddetail/%s.html' % (self.host, vid),
                             self._deadline())
        except Exception as e:
            return self._detail_fail(vid, str(e))
        vod = self._detail_meta(text, vid)
        groups = self._episodes(text, vid)
        if not groups:
            groups = [(1, [(1, '正片')])]
        lines, segs = [], []
        for i, (sid, eps) in enumerate(groups):
            lines.append('线路%d' % (i + 1))
            segs.append('#'.join('%s$%s-%d-%d' % (name, vid, sid, nid)
                                 for nid, name in eps))
        vod['vod_play_from'] = '$$$'.join(lines)
        vod['vod_play_url'] = '$$$'.join(segs)
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        pid = str(id or '').strip()
        if pid.startswith('http'):
            return {'parse': 0, 'url': pid, 'header': {'User-Agent': UA}}
        if not re.fullmatch(r'\d+-\d+-\d+', pid):
            return {'parse': 1, 'url': '', 'header': {}}
        play_page = '%s/vodplay/%s.html' % (self.host, pid)
        try:
            url = self._play_url(pid, play_page, self._deadline())
            if url:
                return {'parse': 0, 'url': url,
                        'header': {'User-Agent': UA,
                                   'Referer': self.host + '/'}}
        except Exception:
            pass
        return {'parse': 1, 'url': play_page, 'header': {}}

    def _cat_cards(self, tid, page, deadline, ext):
        url = '%s/vodshow/%s----------%d-.html' % (self.host, tid, page)
        return self._cards(self._get(url, deadline))

    def _play_url(self, pid, play_page, deadline):
        return self._player_aaaa_url(self._get(play_page, deadline))

