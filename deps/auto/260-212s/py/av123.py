# -*- coding: utf-8 -*-
# 123AV TVBox Python 源（优化版，2026-12-17 联网实测）
#
# 站点形态（保留原站逻辑）：JAV 聚合站，英文版路径 /en；
#   视频页 /en/v/<番号小写>，分类 /en/<slug>?page=N（每页 12 条实测），
#   榜单 /en/all?sort=today|week|month，搜索 /en/search?keyword=<词>&page=N。
#   列表卡片 a.card__link[href=/en/v/<id>]，封面 img .../<id>/cover.jpg，
#   span.card__dur 时长。
# 播放：详情页 x-data player(JSON.parse('[...]')) 内嵌 episodes，
#   每集 url 为第三方 embed 页 https://<hoster>/e/<hash>；
#   embed 页 JS 向同源 /stream?id=<hash> 取 JSON，media.stream 为 m3u8。
#   本源照此公开逻辑 GET 取直链，不执行 JS，只 GET 公开页。
# 域名：123av.com 实测可达；extend 可传 {"host": "..."} /
#   {"hosts": [...]} / JSON 字符串 / 逗号分隔域名串指定镜像（实例级，
#   不改全局）。只返回直链给壳子播，不下载落盘。
#
# 优化版骨架（tvbox-spider 升级版）：快照带 homeContent.list（真实首页
#   16 条注入，封面非空，刷新失败兜底）、失败条目带原因、单请求 5 秒 /
#   接口总时限 12 秒 deadline、移动 UA、gzip 解压、真直链门禁
#   _probe_media（m3u8 验 #EXTM3U / mp4 验 ftyp，探活失败降 parse:1，
#   网络异常不误杀不空白）、localProxy 四项、getDependence/action/
#   destroy/filters、真实分页（不用 99999）、敏感过滤（删无码流出栏目，
#   分类/标题/id 词表过滤）、空结果不缓存、封面懒加载全查、缓存 LRU
#   上限清理、header dict + format + jx、参数默认值。
import sys
import re
import json
import time
import gzip
import html as _html
from collections import OrderedDict
import urllib.request
import urllib.error
import urllib.parse

sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

DEFAULT_HOSTS = ['https://123av.com']
UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
      'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 '
      'Mobile/15E148 Safari/604.1')
REQ_TIMEOUT = 5          # 单请求超时（秒）
TOTAL_TIMEOUT = 12       # 接口总时限（秒）
PAGE_CACHE_TTL = 120
PAGE_CACHE_MAX = 64
META_CACHE_MAX = 256
SRC_CACHE_TTL = 600
SRC_CACHE_MAX = 64
MAX_BODY = 2 * 1024 * 1024

# 兜底分类（已删「无码流出」敏感栏目）；tid 即 /en/ 后路径
CATEGORIES = [
    ('new', '新作上架'), ('hot', '热门'), ('recent', '最近更新'),
    ('all?sort=today', '今日热门'), ('all?sort=week', '本周热门'),
    ('all?sort=month', '本月热门'), ('censored', '有码'),
    ('uncensored', '无码'),
]
_NAV_NAMES = dict(CATEGORIES)

# 敏感过滤：分类 slug / 标题 / vod_id 命中任一即剔除
_BAD_WORDS = (
    '流出', '偷拍', '偷录', '窃录', '迷奸', '强奸', '轮奸', '未成年',
    'leaked', 'voyeur', 'hidden cam', 'hidden-cam', 'spy cam',
    'spycam', 'rape', 'underage',
)

# 快照：2026-12-17 联网抓 https://123av.com/en 真实首页列表注入
# （16 条，封面非空）；homeContent 刷新失败时以此兜底，碎光壳只读
# homeContent.list 也能秒出内容。
_SNAPSHOT_LIST = [
    {'vod_id': 'fc2-ppv-5014622', 'vod_name': 'FC2-PPV-5014622',
     'vod_pic': 'https://icdn.123av.me/img2/s500/9e/fc2-ppv-5014622/cover.jpg?6b23e582',
     'vod_remarks': '2:26:07'},
    {'vod_id': 'start-678', 'vod_name': 'START-678',
     'vod_pic': 'https://icdn.123av.me/img2/s500/f1/start-678/cover.jpg?6b23e56a',
     'vod_remarks': '2:28:00'},
    {'vod_id': 'start-690', 'vod_name': 'START-690',
     'vod_pic': 'https://icdn.123av.me/img2/s500/14/start-690/cover.jpg?6b23e54c',
     'vod_remarks': '2:10:38'},
    {'vod_id': 'fc2-ppv-5013960', 'vod_name': 'FC2-PPV-5013960',
     'vod_pic': 'https://icdn.123av.me/img2/s500/34/fc2-ppv-5013960/cover.jpg?6b23e509',
     'vod_remarks': '5:00:11'},
    {'vod_id': 'pts-561', 'vod_name': 'PTS-561',
     'vod_pic': 'https://icdn.123av.me/img2/s500/f6/pts-561/cover.jpg?6b23e547',
     'vod_remarks': '46:50'},
    {'vod_id': 'fc2-ppv-5021076', 'vod_name': 'FC2-PPV-5021076',
     'vod_pic': 'https://icdn.123av.me/img2/s500/30/fc2-ppv-5021076/cover.jpg?6b23e568',
     'vod_remarks': '2:03:11'},
    {'vod_id': 'fns-287', 'vod_name': 'FNS-287',
     'vod_pic': 'https://icdn.123av.me/img2/s500/71/fns-287/cover.jpg?6b23e542',
     'vod_remarks': '1:31:43'},
    {'vod_id': 'fc2-ppv-5023538', 'vod_name': 'FC2-PPV-5023538',
     'vod_pic': 'https://icdn.123av.me/img2/s500/b9/fc2-ppv-5023538/cover.jpg?6b23e558',
     'vod_remarks': '1:15:15'},
    {'vod_id': 'fc2-ppv-5020759', 'vod_name': 'FC2-PPV-5020759',
     'vod_pic': 'https://icdn.123av.me/img2/s500/62/fc2-ppv-5020759/cover.jpg?6b23e528',
     'vod_remarks': '1:11:47'},
    {'vod_id': 'fc2-ppv-5022365', 'vod_name': 'FC2-PPV-5022365',
     'vod_pic': 'https://icdn.123av.me/img2/s500/2c/fc2-ppv-5022365/cover.jpg?6b23e51f',
     'vod_remarks': '1:35:41'},
    {'vod_id': 'fc2-ppv-5023564', 'vod_name': 'FC2-PPV-5023564',
     'vod_pic': 'https://icdn.123av.me/img2/s500/80/fc2-ppv-5023564/cover.jpg?6b23e565',
     'vod_remarks': '1:55:42'},
    {'vod_id': 'fc2-ppv-5021549', 'vod_name': 'FC2-PPV-5021549',
     'vod_pic': 'https://icdn.123av.me/img2/s500/06/fc2-ppv-5021549/cover.jpg?6b23e550',
     'vod_remarks': '21:02'},
    {'vod_id': 'fc2-ppv-5023668', 'vod_name': 'FC2-PPV-5023668',
     'vod_pic': 'https://icdn.123av.me/img2/s500/3e/fc2-ppv-5023668/cover.jpg?6b23e557',
     'vod_remarks': '1:32:53'},
    {'vod_id': 'hoks-243', 'vod_name': 'HOKS-243',
     'vod_pic': 'https://icdn.123av.me/img2/s500/2b/hoks-243/cover.jpg?6b23e534',
     'vod_remarks': '1:58:05'},
    {'vod_id': 'fc2-ppv-5024381', 'vod_name': 'FC2-PPV-5024381',
     'vod_pic': 'https://icdn.123av.me/img2/s500/a2/fc2-ppv-5024381/cover.jpg?6b23e532',
     'vod_remarks': '40:26'},
    {'vod_id': 'fc2-ppv-5024085', 'vod_name': 'FC2-PPV-5024085',
     'vod_pic': 'https://icdn.123av.me/img2/s500/6b/fc2-ppv-5024085/cover.jpg?6b23e51d',
     'vod_remarks': '53:09'},
]

# 页面缓存（模块级，壳子每次新建实例也复用）：(host+path) -> (过期, text)
# 只缓存成功页，LRU 上限清理；失败/空结果不缓存，下次重试。
_PAGE_CACHE = OrderedDict()


def _lru_put(cache, key, value, maxsize):
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > maxsize:
        cache.popitem(last=False)


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(DEFAULT_HOSTS)   # 实例级候选域名，不改全局
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._bad_until = {}
        self._src_cache = OrderedDict()    # (vid, ep) -> (过期, url, embed)
        self._meta = OrderedDict()         # vid -> {name, pic, remarks}
        self._last_error = ''

    # ---------- 契约补齐 ----------
    def getDependence(self):
        return []

    def getName(self):
        return '123AV'

    def action(self, action=None):
        return {}

    def destroy(self):
        self._src_cache.clear()
        self._meta.clear()
        self._bad_until.clear()
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url=''):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', url or ''))

    @staticmethod
    def _norm_host(h):
        h = str(h or '').strip().rstrip('/')
        if not h:
            return ''
        if not h.startswith(('http://', 'https://')):
            h = 'https://' + h
        try:
            p = urllib.parse.urlsplit(h)
        except Exception:
            return ''
        if p.scheme not in ('http', 'https') or '.' not in p.netloc:
            return ''
        return '%s://%s' % (p.scheme, p.netloc)   # 只留 scheme+netloc

    def init(self, extend=''):
        try:
            hosts = []
            ext = extend
            if isinstance(ext, str) and ext.strip().startswith(('{', '[')):
                try:
                    ext = json.loads(ext)
                except Exception:
                    ext = extend
            if isinstance(ext, dict):
                if ext.get('host'):
                    hosts.append(ext['host'])
                hs = ext.get('hosts')
                if isinstance(hs, (list, tuple)):
                    hosts.extend(hs)
                elif isinstance(hs, str):
                    hosts.extend(re.split(r'[,;，\s]+', hs))
            elif isinstance(ext, (list, tuple)):
                hosts.extend(ext)
            elif isinstance(ext, str) and ext.strip():
                hosts.extend(re.split(r'[,;，\s]+', ext.strip()))
            norm = []
            for h in hosts:
                nh = self._norm_host(h)
                if nh and nh not in norm:
                    norm.append(nh)
            if norm:   # extend 域名优先，实例级拼接，不动全局 DEFAULT_HOSTS
                self.hosts = norm + [h for h in DEFAULT_HOSTS
                                     if h not in norm]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass

    # ---------- 工具 ----------
    @staticmethod
    def _deadline():
        return time.time() + TOTAL_TIMEOUT

    @staticmethod
    def _remaining(deadline):
        return max(0.0, deadline - time.time()) if deadline else REQ_TIMEOUT

    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        return re.sub(r'\s+', ' ', _html.unescape(s)).strip()

    @staticmethod
    def _is_bad(*texts):
        blob = ' '.join(str(t or '') for t in texts).lower()
        return any(w in blob for w in _BAD_WORDS)

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': '__load_failed__',
                'vod_name': '加载失败: %s' % (reason or '网络异常'),
                'vod_pic': '', 'vod_remarks': '点击重试'}

    def _abs(self, u):
        u = _html.unescape(str(u or '')).strip()
        if not u or u.startswith('data:'):
            return ''
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    # ---------- 网络：候选域名轮试 + 校验 + 冷却 + gzip + deadline ----------
    @staticmethod
    def _valid(text):
        return bool(text) and 'Just a moment' not in text \
            and 'cf_chl' not in text and '123AV' in text

    def _fetch(self, url, referer='', deadline=None):
        """GET 公开页，返回 text；失败抛异常由调用方记原因。"""
        timeout = min(REQ_TIMEOUT, self._remaining(deadline) or REQ_TIMEOUT)
        req = urllib.request.Request(url, headers={
            'User-Agent': UA,
            'Referer': referer or (self.host + '/en'),
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(MAX_BODY + 1)[:MAX_BODY]
            enc = (r.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in enc or data[:2] == b'\x1f\x8b':
                try:
                    data = gzip.decompress(data)
                except Exception:
                    pass
            return data.decode('utf-8', 'ignore')

    def _get(self, path, deadline=None):
        """成功返回页面 text；失败返回 '' 并把原因记入 _last_error。
        只缓存成功页（空/失败不缓存）。"""
        now = time.time()
        order = [self.host] + [h for h in self.hosts if h != self.host]
        errors = []
        for host in order:
            key = host + path
            hit = _PAGE_CACHE.get(key)
            if hit and hit[0] > now:
                _PAGE_CACHE.move_to_end(key)
                self.host, self.siteUrl = host, host
                return hit[1]
            if hit:
                _PAGE_CACHE.pop(key, None)   # 过期清理
            if self._bad_until.get(host, 0) > now:
                errors.append('%s 冷却中' % host)
                continue
            if deadline and self._remaining(deadline) <= 0:
                errors.append('接口总时限 %d 秒已到' % TOTAL_TIMEOUT)
                break
            try:
                text = self._fetch(host + path, host + '/en', deadline)
            except urllib.error.HTTPError as e:
                text, err = '', 'HTTP %s' % e.code
            except Exception as e:
                text, err = '', '%s: %s' % (type(e).__name__, e)
            else:
                err = ''
            if self._valid(text):
                self.host, self.siteUrl = host, host
                _lru_put(_PAGE_CACHE, key,
                         (time.time() + PAGE_CACHE_TTL, text),
                         PAGE_CACHE_MAX)
                return text
            if text and ('Just a moment' in text or 'cf_chl' in text):
                err = 'Cloudflare 挑战页'
            elif text:
                err = '页面无站内标记（可能改版/跳首页）'
            errors.append('%s %s' % (host, err or '空响应'))
            self._bad_until[host] = time.time() + 600
        self._last_error = '; '.join(errors) or '无可用域名'
        return ''

    # ---------- 封面懒加载全查 ----------
    @staticmethod
    def _srcset_best(srcset):
        best, best_w = '', -1
        for part in str(srcset or '').split(','):
            bits = part.strip().split()
            if not bits:
                continue
            w = 0
            if len(bits) > 1:
                m = re.match(r'(\d+(?:\.\d+)?)[wx]', bits[1])
                if m:
                    w = float(m.group(1))
            if w >= best_w:
                best, best_w = bits[0], w
        return best

    def _img_url(self, tag):
        """单个 <img> 标签取真图：data-src/data-original/data-lazy-src/
        data-thumb/thumb > srcset/data-srcset 最大档 > src（跳占位图）。"""
        attrs = {}
        for m in re.finditer(r'([\w-]+)\s*=\s*"([^"]*)"', tag):
            attrs.setdefault(m.group(1).lower(), _html.unescape(m.group(2)))
        for name in ('data-src', 'data-original', 'data-lazy-src',
                     'data-thumb', 'thumb'):
            u = attrs.get(name, '').strip()
            if u and not u.startswith('data:'):
                return self._abs(u)
        for name in ('srcset', 'data-srcset'):
            u = self._srcset_best(attrs.get(name, ''))
            if u and not u.startswith('data:'):
                return self._abs(u)
        u = attrs.get('src', '').strip()
        if u and not u.startswith('data:') \
                and 'placeholder' not in u.lower() \
                and not u.lower().endswith(('.gif', '.svg')):
            return self._abs(u)
        return ''

    def _covers(self, text):
        covers = {}
        for m in re.finditer(r'<img\b[^>]*>', text, re.I):
            tag = m.group(0)
            vm = re.search(r'/([a-z0-9][a-z0-9-]*)/cover\.', tag, re.I)
            if not vm:
                continue
            vid = vm.group(1).lower()
            if vid not in covers:
                url = self._img_url(tag)
                if url:
                    covers[vid] = url
        return covers

    # ---------- 列表解析 ----------
    def _parse_list(self, text):
        covers = self._covers(text)
        durs = {}
        for m in re.finditer(
                r'href="/en/v/([a-z0-9-]+)"[^>]*>.*?'
                r'<span class="(?:card|featured)__dur">\s*([0-9:]+)\s*</span>',
                text, re.S):
            durs.setdefault(m.group(1), m.group(2))
        items, seen = [], set()
        for m in re.finditer(
                r'<a\s+class="card__link[^"]*"\s+href="/en/v/([a-z0-9-]+)"'
                r'[^>]*>(.*?)</a>', text, re.S):
            vid, title = m.group(1), self._clean(m.group(2))
            if vid in seen or not title:
                continue
            if self._is_bad(vid, title):   # 敏感过滤
                continue
            seen.add(vid)
            item = {'vod_id': vid, 'vod_name': title,
                    'vod_pic': covers.get(vid, ''),
                    'vod_remarks': durs.get(vid, '')}
            items.append(item)
            _lru_put(self._meta, vid,
                     {'name': title, 'pic': item['vod_pic'],
                      'remarks': item['vod_remarks']}, META_CACHE_MAX)
        return items

    @staticmethod
    def _pagecount(text, pg, items):
        """真实分页：页面分页链接最大值；无链接时满页（12 条）报下一页，
        不满页/空页报当前页。不伪造 99999。"""
        pages = [int(p) for p in re.findall(r'[?&]page=(\d+)', text or '')]
        pages += [int(p) for p in re.findall(r'/page/(\d+)', text or '')]
        if pages:
            return max(max(pages), int(pg))
        return int(pg) + 1 if len(items) >= 12 else int(pg)

    def _list_result(self, path, pg, deadline=None):
        pg = max(1, int(pg or 1))
        text = self._get(path, deadline)
        if not text:
            item = self._fail_item(self._last_error)
            return {'list': [item], 'page': pg, 'pagecount': pg,
                    'limit': 1, 'total': 1}
        items = self._parse_list(text)
        pagecount = self._pagecount(text, pg, items)
        limit = len(items)   # limit 与实际条数一致（实测每页 12）
        if not items:
            return {'list': [], 'page': pg, 'pagecount': pg,
                    'limit': 0, 'total': 0}
        # total 由真实 pagecount × 本页条数推导，不写 99999
        total = (pagecount - 1) * limit + limit if pagecount > pg \
            else (pg - 1) * limit + limit
        return {'list': items, 'page': pg, 'pagecount': pagecount,
                'limit': limit, 'total': total}

    @staticmethod
    def _with_page(path, pg):
        return path + ('&' if '?' in path else '?') + 'page=%s' % pg

    # ---------- 首页 / 分类 / 搜索 ----------
    def _categories(self, text):
        found = []
        if text:
            for m in re.finditer(
                    r'href="/en/([a-z-]+(?:\?sort=[a-z]+)?)"', text):
                tid = m.group(1)
                if tid in _NAV_NAMES and tid not in found \
                        and not self._is_bad(tid):
                    found.append(tid)
        tids = found if len(found) >= 4 else [t for t, _n in CATEGORIES]
        return [{'type_id': t, 'type_name': _NAV_NAMES[t]} for t in tids]

    @staticmethod
    def _snapshot_categories():
        return [{'type_id': t, 'type_name': n} for t, n in CATEGORIES]

    def homeContent(self, filter=None):
        # 先以快照类目+list 为基线，再尝试刷新；刷新成功用真实首页，
        # 失败回快照并附失败原因条目，不空白。
        deadline = self._deadline()
        try:
            text = self._get('/en', deadline)
            items = self._parse_list(text) if text else []
            if items:
                return {'class': self._categories(text), 'filters': {},
                        'list': items}
            reason = self._last_error if not text else '首页列表解析为空'
        except Exception as e:
            reason = '%s: %s' % (type(e).__name__, e)
        snap = [dict(it) for it in _SNAPSHOT_LIST]
        return {'class': self._snapshot_categories(), 'filters': {},
                'list': snap + [self._fail_item(reason)]}

    def homeVideoContent(self):
        deadline = self._deadline()
        try:
            text = self._get('/en', deadline)
            items = self._parse_list(text) if text else []
            if items:
                return {'list': items}
        except Exception:
            pass
        return {'list': [dict(it) for it in _SNAPSHOT_LIST]}

    def categoryContent(self, tid='new', pg=1, filter=None, extend=None):
        deadline = self._deadline()
        tid = str(tid or 'new').strip().lstrip('/')
        if tid.startswith('en/'):
            tid = tid[3:]
        if self._is_bad(tid):
            item = self._fail_item('该分类已过滤')
            return {'list': [item], 'page': 1, 'pagecount': 1,
                    'limit': 1, 'total': 1}
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        return self._list_result(
            self._with_page('/en/' + tid, pg), pg, deadline)

    def searchContent(self, key='', quick=False, pg=1):
        deadline = self._deadline()
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        if self._is_bad(key):
            item = self._fail_item('该关键词已过滤')
            return {'list': [item], 'page': pg, 'pagecount': pg,
                    'limit': 1, 'total': 1}
        path = '/en/search?keyword=%s&page=%s' % (
            urllib.parse.quote(str(key or ''), safe=''), pg)
        return self._list_result(path, pg, deadline)

    # ---------- 详情：episodes 与元数据 ----------
    @staticmethod
    def _episodes(text):
        m = re.search(r"player\(JSON\.parse\('(.*?)'\)", text or '', re.S)
        if not m:
            return []
        try:
            raw = json.loads('"' + m.group(1).replace('"', '\\"') + '"')
            eps = json.loads(raw)
        except Exception:
            return []
        out = []
        for ep in eps if isinstance(eps, list) else []:
            if isinstance(ep, dict) and ep.get('url'):
                out.append({'name': str(ep.get('name') or len(out) + 1),
                            'url': _html.unescape(str(ep['url']))})
        return out

    def _meta_rows(self, text):
        rows = {}
        for m in re.finditer(r'watch__info-row">(.*?)</div>', text, re.S):
            seg = m.group(1)
            label = re.search(r'watch__info-label[^>]*>(.*?)</', seg, re.S)
            if not label:
                parts = [self._clean(p) for p in re.split(r'<[^>]+>', seg)]
                parts = [p for p in parts if p]
                if len(parts) >= 2:
                    rows.setdefault(parts[0], parts[1:])
                continue
            links = [self._clean(a) for a in
                     re.findall(r'<a[^>]*>(.*?)</a>', seg, re.S)]
            vals = [v for v in links if v] or \
                [p for p in (self._clean(x)
                             for x in re.split(r'<[^>]+>', seg)) if p][1:]
            rows.setdefault(self._clean(label.group(1)), vals)
        return rows

    @staticmethod
    def _og(text, prop):
        m = re.search(r'<meta property="%s" content="([^"]*)"' % prop,
                      text or '')
        return _html.unescape(m.group(1)) if m else ''

    @staticmethod
    def _ep_name(name):
        return str(name or '播放').replace('$', '').replace('#', '')[:30] \
            or '播放'

    def detailContent(self, ids=''):
        deadline = self._deadline()
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(raw or '').strip().lower().rstrip('/').split('/')[-1]
        vid = vid.partition('@')[0]
        if not vid or vid == '__load_failed__':
            return {'list': [dict(self._fail_item('无有效视频 id'),
                                  vod_play_from='提示',
                                  vod_play_url='重试$__load_failed__')]}
        if self._is_bad(vid):
            return {'list': [{'vod_id': vid, 'vod_name': '该内容已过滤',
                              'vod_pic': '', 'vod_remarks': '已过滤',
                              'vod_play_from': '提示',
                              'vod_play_url': '已过滤$__load_failed__'}]}
        text = self._get('/en/v/' + vid, deadline)
        if not text:
            # 详情拉不到也给骨架+原因+播放线，点播放时再试；meta 兜底封面
            meta = self._meta.get(vid) or {}
            return {'list': [{
                'vod_id': vid,
                'vod_name': meta.get('name') or vid.upper(),
                'vod_pic': meta.get('pic', ''),
                'vod_remarks': '加载失败: %s' % self._last_error,
                'vod_year': '', 'vod_actor': '', 'vod_director': '',
                'vod_class': '',
                'vod_content': '详情加载失败: %s' % self._last_error,
                'vod_play_from': '播放',
                'vod_play_url': '播放$' + vid}]}
        rows = self._meta_rows(text)
        tm = re.search(r'watch__title[^>]*>(.*?)</h1>', text, re.S)
        title = self._clean(tm.group(1)) if tm else \
            (self._og(text, 'og:title') or vid.upper())
        cover = self._covers(text).get(vid, '') \
            or self._abs(self._og(text, 'og:image'))
        if not cover:
            cm = re.search(r'(https?://[^"\']+/%s/cover\.jpg[^"\']*)'
                           % re.escape(vid), text)
            cover = _html.unescape(cm.group(1)) if cm else ''
        eps = self._episodes(text)
        flags, lines = ['播放'], []
        if eps:
            lines.append('#'.join(
                '%s$%s@%d' % (self._ep_name(ep['name']), vid, i)
                for i, ep in enumerate(eps)))
        else:
            lines.append('播放$' + vid)
        rel, seen_rel = [], set()
        for m in re.finditer(
                r'<a class="vside" href="/en/v/([a-z0-9-]+)">.*?'
                r'vside__title">(.*?)</span>', text, re.S):
            rid, rname = m.group(1), self._clean(m.group(2))
            if rid != vid and rid not in seen_rel \
                    and not self._is_bad(rid, rname):
                seen_rel.add(rid)
                rel.append({'vod_id': rid, 'vod_name': rname})
        if not rel:
            rel = [it for it in self._parse_list(text)
                   if it['vod_id'] != vid]
        rel = rel[:12]
        if rel:
            flags.append('相关推荐')
            lines.append('#'.join('%s$%s' % (
                self._ep_name(it['vod_name']), it['vod_id']) for it in rel))
        release = (rows.get('Release date') or [''])[0]
        genres = [g for g in (rows.get('Genres') or [])
                  if not self._is_bad(g)][:8]
        vod = {
            'vod_id': vid, 'vod_name': title, 'vod_pic': cover,
            'vod_remarks': (rows.get('Duration') or [''])[0],
            'vod_year': release[:4],
            'vod_actor': ','.join(rows.get('Actresses') or
                                  rows.get('Actress') or
                                  rows.get('Cast') or []),
            'vod_director': ','.join(rows.get('Director') or []),
            'vod_class': ','.join(genres),
            'vod_content': '番号: %s 类型: %s 发行日期: %s 制作商: %s 系列: %s' % (
                (rows.get('Code') or [vid.upper()])[0],
                (rows.get('Type') or [''])[0], release,
                ','.join(rows.get('Maker') or []),
                ','.join(rows.get('Series') or [])),
            'vod_play_from': '$$$'.join(flags),
            'vod_play_url': '$$$'.join(lines),
        }
        _lru_put(self._meta, vid,
                 {'name': title, 'pic': cover,
                  'remarks': vod['vod_remarks']}, META_CACHE_MAX)
        return {'list': [vod]}

    # ---------- 播放：embed -> /stream?id= -> m3u8 ----------
    def _stream_url(self, embed_url, deadline=None):
        parts = urllib.parse.urlsplit(embed_url or '')
        hash_id = parts.path.rstrip('/').split('/')[-1]
        if not hash_id or not parts.netloc:
            return ''
        api = '%s://%s/stream?id=%s' % (
            parts.scheme or 'https', parts.netloc,
            urllib.parse.quote(hash_id, safe=''))
        try:
            data = json.loads(self._fetch(api, embed_url, deadline))
            return str((data.get('media') or {}).get('stream') or '')
        except Exception:
            return ''

    def _probe_media(self, url, referer='', deadline=None):
        """真直链门禁：m3u8 验 #EXTM3U、mp4 验 ftyp。
        True=真直链；False=明确假直链（HTML/403/404 等）；
        None=网络异常无法判定（不误杀，调用方降 parse:1 不空白）。"""
        if not url:
            return False
        timeout = min(REQ_TIMEOUT, self._remaining(deadline) or REQ_TIMEOUT)
        req = urllib.request.Request(url, headers={
            'User-Agent': UA,
            'Referer': referer or (self.host + '/en'),
            'Accept-Encoding': 'gzip',
            'Range': 'bytes=0-8191'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(8192)
                ctype = (r.headers.get('Content-Type') or '').lower()
                if data[:2] == b'\x1f\x8b':
                    try:
                        data = gzip.decompress(data)
                    except Exception:
                        pass
        except urllib.error.HTTPError as e:
            return False if e.code in (401, 403, 404, 410) else None
        except Exception:
            return None
        low = url.lower().split('?')[0]
        if low.endswith('.m3u8') or 'mpegurl' in ctype:
            return b'#EXTM3U' in data[:512]
        if low.endswith('.mp4') or 'video/mp4' in ctype:
            return len(data) >= 8 and data[4:8] == b'ftyp'
        if 'text/html' in ctype or \
                data[:15].lower().startswith((b'<!doctype', b'<html')):
            return False
        return True if ctype.startswith(('video/', 'application/octet')) \
            else None

    @staticmethod
    def _format_of(url):
        low = (url or '').lower().split('?')[0]
        if low.endswith('.m3u8'):
            return 'application/x-mpegURL'
        if low.endswith('.mp4'):
            return 'video/mp4'
        return ''

    def playerContent(self, flag='', id='', vipFlags=None):
        deadline = self._deadline()
        raw = str(id or '').strip().lower()
        vid, _at, idx = raw.partition('@')
        vid = vid.rstrip('/').split('/')[-1]
        try:
            ep_idx = int(idx) if idx else 0
        except Exception:
            ep_idx = 0
        embed, url = '', ''
        if vid and vid != '__load_failed__':
            now = time.time()
            hit = self._src_cache.get((vid, ep_idx))
            if hit and hit[0] > now and hit[1]:
                self._src_cache.move_to_end((vid, ep_idx))
                url, embed = hit[1], hit[2]
            else:
                if hit:
                    self._src_cache.pop((vid, ep_idx), None)
                text = self._get('/en/v/' + vid, deadline)
                eps = self._episodes(text) if text else []
                embed = eps[ep_idx]['url'] if ep_idx < len(eps) else \
                    (eps[0]['url'] if eps else '')
                url = self._stream_url(embed, deadline) if embed else ''
                if url:   # 空 url 不缓存，避免一次失败锁死 600 秒
                    _lru_put(self._src_cache, (vid, ep_idx),
                             (time.time() + SRC_CACHE_TTL, url, embed),
                             SRC_CACHE_MAX)
        referer = embed or ('%s/en/v/%s' % (self.host, vid))
        header = {'User-Agent': UA, 'Referer': referer}
        if url:
            probe = self._probe_media(url, referer, deadline)
            if probe is True:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header, 'format': self._format_of(url)}
            # 探活失败/网络异常：降 parse:1 交壳嗅探同一 URL，不空白
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': self._format_of(url)}
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': embed or ('%s/en/v/%s' % (self.host, vid)),
                'header': header, 'format': ''}

    # ---------- localProxy 四项 ----------
    def localProxy(self, param=None):
        try:
            p = param
            if isinstance(p, str):
                try:
                    p = json.loads(p)
                except Exception:
                    p = {'url': p}
            url = str((p or {}).get('url') or '') \
                if isinstance(p, dict) else ''
            if url.startswith(('http://', 'https://')):
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Referer': self.host + '/en',
                    'Accept-Encoding': 'gzip'})
                with urllib.request.urlopen(req, timeout=REQ_TIMEOUT) as r:
                    data = r.read(5 * 1024 * 1024)
                    mime = (r.headers.get('Content-Type')
                            or 'application/octet-stream').split(';')[0]
                    if data[:2] == b'\x1f\x8b':
                        try:
                            data = gzip.decompress(data)
                        except Exception:
                            pass
                return [200, mime, data, {}]
        except Exception as e:
            return [502, 'text/plain',
                    ('proxy failed: %s' % e).encode('utf-8', 'ignore'), {}]
        return [404, 'text/plain', b'not found', {}]
