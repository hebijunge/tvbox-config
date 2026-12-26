# -*- coding: utf-8 -*-
"""[影视]奈飞工厂 TVBox/Py影视 单文件源 (type=3), 原创实现。
站点形态 (2026-12-18 自己 recon 实测): MacCMS: 分类 POST /index.php/ds_api/vod {type,by:time/hits/score,page} JSON; /vodsearch/{wd}-------------.html 搜索; /voddetail 选集; /vodplay player_aaaa encrypt=2(base64+urldecode)。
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

HOST = 'https://www.netflixgc.com'
NAME = '[影视]奈飞工厂'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5
TOTAL_LIMIT = 12
CACHE_TTL = 300
PAGE_SIZE = 30
CLASSES = [('1', '电影'), ('2', '连续剧'), ('3', '漫剧'), ('23', '综艺'), ('24', '纪录片')]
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
        by = str(ext.get('by') or 'time')
        if by not in ('time', 'hits', 'score'):
            by = 'time'
        d = self._json('POST', self.host + '/index.php/ds_api/vod',
                       deadline,
                       data={'type': tid, 'by': by, 'page': str(page)},
                       referer=self.host + '/vodshow/%s-----------.html'
                       % tid)
        if str(d.get('code')) != '1':
            raise RuntimeError('分类接口code=%s' % d.get('code'))
        cards = []
        for r in d.get('list') or []:
            title = _clean(r.get('vod_name'))
            if not title or not _ok_title(title):
                continue
            cards.append({'vod_id': str(r.get('vod_id') or ''),
                          'vod_name': title,
                          'vod_pic': self._abs(r.get('vod_pic') or ''),
                          'vod_remarks': _clean(r.get('vod_remarks'))})
        return cards

    def _play_url(self, pid, play_page, deadline):
        return self._player_aaaa_url(self._get(play_page, deadline))

