# -*- coding: utf-8 -*-
# Bilibili 哔哩哔哩 (api.bilibili.com 公开 API) TVBox Python 源（2026-12-16 实测新写，练手）
# 类型：哔哩型（公开 JSON API）。只 GET 公开免费内容，不登录、不碰签名直链。
# 结构（实测）：综合热门 /x/web-interface/popular?ps=20&pn=<页>（code 0，含 bvid/pic/duration/tname/owner/stat）；
#   分区最新 /x/web-interface/newlist?rid=<分区>&pn=1&ps=50&type=0（code 0，archives；实测 ps 上限 50、
#   pn 只偏移 2 条不可作分页，故一次取 50 本地切 20/页，只缓存成功）；
#   搜索 /x/web-interface/search/type?search_type=video&keyword=<词>&page=<页>（pic 为 // 开头、duration 为 mm:ss）；
#   排行 ranking/v2 多数分区回 code -352 风控、详情 view 回 HTTP 412，故不用：详情靠列表 meta 缓存+view 尝试兜底；
#   播放直链需签名不伪造，playerContent 一律 parse:1 交壳嗅探视频页 https://www.bilibili.com/video/<bvid>。
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒/总时限 12 秒、失败条目带原因、失败不缓存、
#   vod_id 只存站内 bvid、敏感过滤、gzip、extend 可注入镜像 host、栏目快照带 homeContent.list 封面非空、
#   parse:1 兜底、完整接口默认值、header dict、localProxy 四项。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'萝莉|幼女|未成年|loli|preteen|underage|schoolgirl', re.I)
_SNAP_B64 = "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"


class Spider(_BaseSpider):
    HOSTS = ['https://api.bilibili.com']
    CLASSES = [('popular', '综合热门'), ('rid:1', '动画'), ('rid:3', '音乐'),
               ('rid:4', '游戏'), ('rid:5', '娱乐'), ('rid:36', '科技'),
               ('rid:119', '鬼畜'), ('rid:129', '舞蹈'), ('rid:160', '生活'),
               ('rid:181', '影视'), ('rid:211', '美食'), ('rid:234', '运动')]

    def __init__(self):
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
        self._bad_until = {}
        self._meta = {}
        self._cache = {}  # 只缓存成功结果，失败不缓存

    def getDependence(self):
        return []

    def getName(self):
        return '哔哩哔哩'

    def destroy(self):
        return None

    def action(self, action):
        return {}

    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'):
                        extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme,
                                   urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception:
            pass

    def _clean(self, s):
        return re.sub(r'\s+', ' ',
                      _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()

    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why,
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}

    def _get_json(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts,
                       key=lambda h: self._bad_until.get(h, 0) > time.time())
        last = '网络超时'
        for i, host in enumerate(hosts + hosts):
            if time.time() >= deadline:
                break
            if i >= len(hosts):
                time.sleep(0.6)  # 第二轮重试间隔，防搜索接口 412 风控
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9',
                    'Accept': 'application/json',
                    'Referer': 'https://www.bilibili.com/'})
                with urllib.request.urlopen(
                        req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(4 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc:
                        raw = gzip.decompress(raw)
                    elif 'deflate' in enc:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    data = json.loads(raw.decode('utf-8', 'ignore'))
                    if isinstance(data, dict) and data.get('code') == 0:
                        self.host = host
                        return data, ''
                    last = '接口 code=%s %s' % (data.get('code'),
                                                data.get('message', ''))
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
            self._bad_until[host] = time.time() + 600
        return None, last

    def _page(self, items, pg, pagecount=999, why='网络超时'):
        items = [i for i in items if i]
        return {'list': items or [self._fail(why)], 'page': pg,
                'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': 9999 if items else 0}

    def _pic(self, u):
        u = str(u or '').strip()
        if u.startswith('//'):
            u = 'https:' + u
        elif u.startswith('http://'):
            u = 'https://' + u[7:]
        return u

    def _dur(self, d):
        if isinstance(d, (int, float)) and d:
            d = int(d)
            return '%d:%02d' % (d // 60, d % 60) if d < 3600 else \
                '%d:%02d:%02d' % (d // 3600, d % 3600 // 60, d % 60)
        return str(d or '')

    def _items(self, lst, search=False):
        items, seen = [], set()
        for v in lst or []:
            try:
                bvid = str(v.get('bvid') or '').strip()
                title = self._clean(v.get('title'))
                pic = self._pic(v.get('pic'))
                if not bvid or bvid in seen or not title or not pic:
                    continue
                if BAD.search(title):
                    continue
                seen.add(bvid)
                if search:
                    author = self._clean(v.get('author'))
                    tname = self._clean(v.get('typename'))
                    play = v.get('play')
                    remarks = ' · '.join(x for x in [
                        self._dur(v.get('duration')),
                        ('%s播放' % play) if play else '', author] if x)
                    desc = self._clean(v.get('description'))
                else:
                    author = self._clean((v.get('owner') or {}).get('name'))
                    tname = self._clean(v.get('tname'))
                    view = (v.get('stat') or {}).get('view')
                    remarks = ' · '.join(x for x in [
                        self._dur(v.get('duration')),
                        ('%s播放' % view) if view else '', author] if x)
                    desc = self._clean(v.get('desc'))
                it = {'vod_id': bvid, 'vod_name': title, 'vod_pic': pic,
                      'vod_remarks': remarks, 'type_name': tname,
                      'vod_actor': author, 'vod_content': desc}
                self._meta[bvid] = it
                items.append(it)
            except Exception:
                continue
        return items

    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(
                base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {},
                        'list': snap['list']}
        except Exception:
            pass
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n in self.CLASSES],
                'filters': {},
                'list': self.homeVideoContent().get('list', [])}

    def homeVideoContent(self):
        lst = self.categoryContent('popular', 1).get('list', [])
        if not lst or lst[0].get('vod_id') == 'fail':
            try:
                snap = json.loads(zlib.decompress(
                    base64.b64decode(_SNAP_B64)).decode())
                return {'list': snap.get('list', [])}
            except Exception:
                pass
        return {'list': lst}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        tid = str(tid or 'popular')
        if tid.startswith('rid:'):
            items = self._cache.get(tid)
            why = ''
            if items is None:
                data, why = self._get_json(
                    '/x/web-interface/newlist?rid=%s&pn=1&ps=50&type=0'
                    % urllib.parse.quote(tid[4:]))
                if not data:
                    return self._page([], pg, 1, why)
                items = self._items(
                    (data.get('data') or {}).get('archives'))
                if items:
                    self._cache[tid] = items
            pagecount = max(1, (len(items) + 19) // 20)
            return self._page(items[(pg - 1) * 20:pg * 20], pg,
                              pagecount, why)
        data, why = self._get_json(
            '/x/web-interface/popular?ps=20&pn=%d' % pg)
        if not data:
            return self._page([], pg, 1, why)
        return self._page(
            self._items((data.get('data') or {}).get('list')), pg, 999, why)

    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = ('/x/web-interface/search/type?search_type=video&keyword=%s'
                '&page=%d' % (urllib.parse.quote(str(key).strip()), pg))
        data, why = self._get_json(path)
        if not data:
            return self._page([], pg, 1, why)
        d = data.get('data') or {}
        return self._page(self._items(d.get('result'), search=True), pg,
                          int(d.get('numPages') or 1), why)

    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            m = re.search(r'(BV[0-9A-Za-z]+)', str(vid))
            if not m:
                continue
            bvid = m.group(1)
            meta = dict(self._meta.get(bvid, {}))
            pages = []
            # view 接口实测常回 412，只作尝试兜底，失败不缓存、用 meta
            data, _why = self._get_json(
                '/x/web-interface/view?bvid=' + bvid,
                deadline=time.time() + 6)
            if data:
                v = data.get('data') or {}
                if v.get('title'):
                    meta = {'vod_id': bvid,
                            'vod_name': self._clean(v.get('title')),
                            'vod_pic': self._pic(v.get('pic')),
                            'vod_remarks': self._dur(v.get('duration')),
                            'type_name': self._clean(v.get('tname')),
                            'vod_actor': self._clean(
                                (v.get('owner') or {}).get('name')),
                            'vod_content': self._clean(v.get('desc'))}
                pages = v.get('pages') or []
            if len(pages) > 1:
                eps = '#'.join(
                    '%s$%s:%d' % ((self._clean(p.get('part')) or
                                    '第%dP' % (i + 1)).replace('$', '')
                                   .replace('#', '')[:30],
                                   bvid, p.get('page') or i + 1)
                    for i, p in enumerate(pages))
            else:
                eps = '播放$' + bvid
            out.append({'vod_id': bvid,
                        'vod_name': meta.get('vod_name') or bvid,
                        'vod_pic': meta.get('vod_pic', ''),
                        'vod_remarks': meta.get('vod_remarks', ''),
                        'type_name': meta.get('type_name', ''),
                        'vod_actor': meta.get('vod_actor', ''),
                        'vod_director': '', 'vod_year': '', 'vod_area': '',
                        'vod_content': meta.get('vod_content', ''),
                        'vod_play_from': '哔哩播放',
                        'vod_play_url': eps})
        return {'list': out}

    def playerContent(self, flag, id, vipFlags=None):
        # 直链需签名，不伪造 parse:0；parse:1 交壳嗅探公开视频页
        m = re.search(r'(BV[0-9A-Za-z]+)(?::(\d+))?', str(id or ''))
        url = 'https://www.bilibili.com/'
        if m:
            url = 'https://www.bilibili.com/video/' + m.group(1)
            if m.group(2):
                url += '/?p=' + m.group(2)
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                'header': {'User-Agent': UA,
                           'Referer': 'https://www.bilibili.com/'}}

    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.flv'))

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]
