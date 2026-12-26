# -*- coding: utf-8 -*-
"""[影视]茶杯狐 TVBox/Py影视 单文件源 (type=3), 原创实现。

站点形态 (2026-12-18 自己 recon www.cupfox.in 实测):
  首页/分类/搜索均为 SSR HTML 卡片 (movie-list-item: /vod-detail/{id}.html
  + /simg/{id}.jpg 封面 + movie-title + movie-rating 评分), 每页 24 条。
  分类   GET /filter/?type=movie|tv|anime|show|doc
             &year=2026..2010|lt__2010 &country=cn|us|hk|tw|jp|kr|gb|fr|...
             (组合值 cn_hk_tw / us_gb_fr_de 亦可) &genre=ju-qing|xi-ju|...
             &page=N (实测 page 有效, p/sort/order 等参数站点忽略)
  搜索   GET /search?q={wd}&page=N
  详情   GET /vod-detail/{id}.html  选集 span.play-btn[ep_slug] (倒序),
         主演/导演/评分/别名/首播/简介在 movie-list-subject 块, 封面 /uimg/{id}.jpg
  线路   GET /tea/{id}-{ep_slug} (电影无 slug 时 /tea/{id}) 返回 JSON:
         video_plays[{play_data=m3u8直链, src_site}] + html_content 里
         span.pbtn[counter0] 为线路名 (FF云/LZ云/UK云...), 与 plays 同序。
         播放时现取该 JSON 选对应线路直链 parse=0; 取不到 parse=1 兜底详情页。

规矩 (统一规格): 首页快照 (base64+zlib) 秒开 + 后台线程刷新, 失败回退快照;
Redmi Turbo 3 移动 UA; 单请求 5s / 单接口总时限 12s; 失败显示
「加载失败: 原因」不空白且不缓存失败, 成功缓存 5 分钟; 不依赖 requests
(urllib 优先, requests 仅作兜底)。
extend (init 传 JSON 字符串或 dict): {"host": "https://www.cupfox.in",
"sort": "rating"}  host 可换镜像域名; sort=rating 时分类页内按评分降序
(站点无排序参数, 仅当前页内排序), 缺省保持站点顺序。分类筛选里也可
临时选排序, 优先于 extend。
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

# 三重 import fallback: 壳内 base.spider / 壳内 spider / 本地无壳空基类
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

HOST = 'https://www.cupfox.in'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5      # 单请求秒
TOTAL_LIMIT = 12     # 单接口总时限秒
CACHE_TTL = 300      # 成功缓存秒
PAGE_SIZE = 24

# (tid, 栏目名, 预置筛选) —— 18 栏
CLASSES = [
    ('movie', '电影', {}),
    ('tv', '电视剧', {}),
    ('anime', '动漫', {}),
    ('show', '综艺', {}),
    ('doc', '纪录片', {}),
    ('tv_cn', '国产剧', {'type': 'tv', 'country': 'cn'}),
    ('tv_us', '美剧', {'type': 'tv', 'country': 'us'}),
    ('tv_kr', '韩剧', {'type': 'tv', 'country': 'kr'}),
    ('tv_jp', '日剧', {'type': 'tv', 'country': 'jp'}),
    ('tv_gb', '英剧', {'type': 'tv', 'country': 'gb'}),
    ('movie_hy', '华语电影', {'type': 'movie', 'country': 'cn_hk_tw'}),
    ('movie_om', '欧美电影', {'type': 'movie', 'country': 'us_gb_fr_de'}),
    ('movie_dz', '动作片', {'type': 'movie', 'genre': 'dong-zuo'}),
    ('movie_xj', '喜剧片', {'type': 'movie', 'genre': 'xi-ju'}),
    ('movie_aq', '爱情片', {'type': 'movie', 'genre': 'ai-qing'}),
    ('movie_kh', '科幻片', {'type': 'movie', 'genre': 'ke-huan'}),
    ('movie_xy', '悬疑片', {'type': 'movie', 'genre': 'xuan-yi'}),
    ('movie_kb', '恐怖片', {'type': 'movie', 'genre': 'kong-bu'}),
]
_CLASS_MAP = dict((t, (n, p)) for t, n, p in CLASSES)
YEARS = [(str(y), str(y)) for y in range(2026, 2009, -1)] + [('lt__2010', '2010以前')]
COUNTRIES = [('cn', '大陆'), ('us', '美国'), ('hk', '香港'), ('tw', '台湾'),
             ('jp', '日本'), ('kr', '韩国'), ('gb', '英国'), ('fr', '法国'),
             ('de', '德国'), ('it', '意大利'), ('es', '西班牙'), ('in', '印度'),
             ('th', '泰国'), ('ru', '俄罗斯')]
GENRES = [('ju-qing', '剧情'), ('xi-ju', '喜剧'), ('ai-qing', '爱情'),
          ('dong-zuo', '动作'), ('jing-song', '惊悚'), ('fan-zui', '犯罪'),
          ('xuan-yi', '悬疑'), ('kong-bu', '恐怖'), ('ke-huan', '科幻'),
          ('qi-huan', '奇幻'), ('zhan-zheng', '战争'), ('jia-ting', '家庭'),
          ('mao-xian', '冒险'), ('gu-zhuang', '古装'), ('li-shi', '历史'),
          ('qing-chun', '青春'), ('gao-xiao', '搞笑'), ('wu-xia', '武侠'),
          ('jing-fei', '警匪'), ('man-hua-gai-bian', '漫画改编')]

# 首页快照 (2026-12-18 抓取): base64(zlib(json{class,filters,list}))
SNAP_B64 = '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'


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _safe(s):
    return str(s or '').replace('$', '＄').replace('#', '＃').strip()


def _snapshot():
    try:
        raw = zlib.decompress(base64.b64decode(SNAP_B64))
        d = json.loads(raw.decode('utf-8'))
        if isinstance(d, dict) and d.get('list'):
            return d
    except Exception:
        pass
    return {'class': [{'type_id': t, 'type_name': n} for t, n, _ in CLASSES],
            'filters': {}, 'list': []}


class Spider(BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.sort = ''
        self._cache = {}            # url -> (ts, text) 只存成功
        self._lock = threading.Lock()
        self._home_list = None      # 后台刷新后的首页
        self._refreshing = False

    # ---------------- 契约方法 ----------------
    def init(self, extend=''):
        ext = self._as_dict(extend)
        h = str(ext.get('host') or '').strip()
        if h:
            if not h.startswith('http'):
                h = 'https://' + h
            self.host = h.rstrip('/')
        self.sort = str(ext.get('sort') or '').strip()
        return True

    def getName(self):
        return '[影视]茶杯狐'

    def getDependence(self):
        return []

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|webm|ts)(\?|#|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    def action(self, action):
        return ''

    # ---------------- 请求层 (urllib 优先) ----------------
    def _headers(self, referer=None):
        return {'User-Agent': UA,
                'Referer': referer or (self.host + '/'),
                'Accept': 'text/html,application/json,*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Accept-Encoding': 'gzip'}

    def _fetch_once(self, url, timeout):
        """返回 (status, text); 网络异常抛给上层归类。"""
        req = urllib.request.Request(url, headers=self._headers())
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

    def _get(self, url, deadline):
        """成功返回 text; 失败抛 RuntimeError(原因). 失败不缓存."""
        with self._lock:
            hit = self._cache.get(url)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        last = '未知错误'
        while True:
            remain = deadline - time.time()
            if remain <= 0.3:
                raise RuntimeError(last)
            try:
                status, text = self._fetch_once(
                    url, timeout=min(REQ_TIMEOUT, remain))
                if status == 200 and len(text) > 200:
                    with self._lock:
                        self._cache[url] = (time.time(), text)
                    return text
                last = 'HTTP %s' % status if status else '空响应'
                if status in (403, 404):
                    raise RuntimeError(last)
            except RuntimeError:
                raise
            except Exception as e:
                # urllib 连续失败时 requests 兜底一次 (无 requests 不影响)
                if _requests is not None and deadline - time.time() > 1:
                    try:
                        r = _requests.get(
                            url, headers=self._headers(),
                            timeout=min(REQ_TIMEOUT,
                                        deadline - time.time()))
                        r.encoding = 'utf-8'
                        if r.status_code == 200 and len(r.text) > 200:
                            with self._lock:
                                self._cache[url] = (time.time(), r.text)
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

    @staticmethod
    def _deadline():
        return time.time() + TOTAL_LIMIT

    # ---------------- 解析 ----------------
    def _cards(self, text):
        out, seen = [], set()
        for chunk in re.split(r'movie-list-item">', text or '')[1:]:
            chunk = chunk[:2500]
            m = re.search(r'/vod-detail/(\d+)\.html', chunk)
            mt = re.search(r'movie-title[^>]*>([^<]+)<', chunk)
            if not m or not mt or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            mp = re.search(r'<img src="([^"]+)"[^>]*movie-post', chunk)
            pic = mp.group(1) if mp else '/simg/%s.jpg' % m.group(1)
            mr = re.search(r'movie-rating[^>]*>([^<]*)<', chunk)
            rating = mr.group(1).strip() if mr else ''
            out.append({'vod_id': m.group(1),
                        'vod_name': _clean(mt.group(1)),
                        'vod_pic': urllib.parse.urljoin(self.host + '/', pic),
                        'vod_remarks': ('评分 ' + rating) if rating else ''})
        return out

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'error',
                'vod_name': '加载失败: %s' % reason,
                'vod_pic': '', 'vod_remarks': '点返回重试'}

    @staticmethod
    def _page(pg):
        try:
            return max(int(str(pg)), 1)
        except Exception:
            return 1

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

    def _filters(self):
        groups = [
            {'key': 'year', 'name': '年份', 'value':
             [{'n': '全部', 'v': ''}] + [{'n': n, 'v': v} for v, n in YEARS]},
            {'key': 'country', 'name': '地区', 'value':
             [{'n': '全部', 'v': ''}] +
             [{'n': n, 'v': v} for v, n in COUNTRIES]},
            {'key': 'genre', 'name': '类型', 'value':
             [{'n': '全部', 'v': ''}] + [{'n': n, 'v': v} for v, n in GENRES]},
            {'key': 'sort', 'name': '排序', 'value':
             [{'n': '站点默认', 'v': ''}, {'n': '评分高到低(本页)', 'v': 'rating'}]},
        ]
        return dict((t, groups) for t, _n, _p in CLASSES)

    # ---------------- 首页: 快照秒开 + 后台刷新 ----------------
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                cards = self._cards(self._get(self.host + '/',
                                              self._deadline()))
                if cards:
                    with self._lock:
                        self._home_list = cards[:48]
            except Exception:
                pass  # 刷新失败保留快照, 不缓存失败
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def homeContent(self, filter=None):
        self._refresh_home_bg()
        snap = _snapshot()
        with self._lock:
            lst = self._home_list or [dict(x) for x in snap.get('list') or []]
        return {'class': snap.get('class') or
                [{'type_id': t, 'type_name': n} for t, n, _ in CLASSES],
                'filters': snap.get('filters') or self._filters(),
                'list': lst}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or \
                [dict(x) for x in _snapshot().get('list') or []]
        return {'list': lst}

    # ---------------- 分类 / 搜索 ----------------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        tid = str(tid or 'movie')
        ext = self._as_dict(extend) or self._as_dict(filter)
        _name, preset = _CLASS_MAP.get(tid, ('', {'type': 'movie'}))
        params = {'type': preset.get('type') or tid}
        for k in ('country', 'genre'):
            if preset.get(k):
                params[k] = preset[k]
        for k in ('year', 'country', 'genre'):   # 筛选覆盖预置
            v = str(ext.get(k) or '').strip()
            if v:
                params[k] = v
        if page > 1:
            params['page'] = str(page)
        url = self.host + '/filter/?' + urllib.parse.urlencode(params)
        try:
            cards = self._cards(self._get(url, self._deadline()))
            if not cards:
                raise RuntimeError('无数据(该筛选下暂无影片)' if page == 1
                                   else '已到最后一页')
            sort = str(ext.get('sort') or self.sort or '').strip()
            if sort == 'rating':
                def _r(c):
                    m = re.search(r'[\d.]+', c.get('vod_remarks') or '')
                    return float(m.group(0)) if m else -1.0
                cards = sorted(cards, key=_r, reverse=True)
            return {'list': cards, 'page': page,
                    'pagecount': page + 1 if len(cards) >= PAGE_SIZE else page,
                    'limit': PAGE_SIZE, 'total': page * PAGE_SIZE}
        except Exception as e:
            return {'list': [self._fail_item(str(e))], 'page': page,
                    'pagecount': page, 'limit': PAGE_SIZE, 'total': PAGE_SIZE}

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return {'list': [self._fail_item('关键词为空')], 'page': page,
                    'pagecount': page, 'limit': PAGE_SIZE, 'total': 0}
        params = {'q': wd}
        if page > 1:
            params['page'] = str(page)
        url = self.host + '/search?' + urllib.parse.urlencode(params)
        try:
            cards = self._cards(self._get(url, self._deadline()))
            if not cards:
                raise RuntimeError('未搜到「%s」' % wd if page == 1
                                   else '已到最后一页')
            return {'list': cards, 'page': page,
                    'pagecount': page + 1 if len(cards) >= PAGE_SIZE else page,
                    'limit': PAGE_SIZE, 'total': page * PAGE_SIZE}
        except Exception as e:
            return {'list': [self._fail_item(str(e))], 'page': page,
                    'pagecount': page, 'limit': PAGE_SIZE, 'total': 0}

    # ---------------- 线路 (/tea) ----------------
    def _tea(self, vid, slug, deadline):
        """返回 [(线路名, 直链), ...] 按站点顺序, 同直链去重保首个下标外信息。

        返回项为 (原下标, 线路名, 直链), 下标供 player 现取时定位。
        """
        path = '/tea/%s-%s' % (vid, slug) if slug else '/tea/%s' % vid
        text = self._get(self.host + path, deadline)
        data = json.loads(text)
        plays = data.get('video_plays') or []
        names = {}
        for m in re.finditer(r'pbtn" counter0="(\d+)">([^<]+)<',
                             data.get('html_content') or ''):
            names[int(m.group(1))] = _clean(m.group(2))
        out, seen_url = [], set()
        for i, p in enumerate(plays):
            url = str((p or {}).get('play_data') or '').strip()
            if not url or url in seen_url:
                continue
            seen_url.add(url)
            name = names.get(i) or str((p or {}).get('src_site') or '') \
                or '线路%d' % (i + 1)
            out.append((i, _safe(name), url))
        return out

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        m = re.search(r'(\d+)', str(ids or ''))
        vid = m.group(1) if m else ''
        if not vid or str(ids).strip() == 'error':
            return {'list': [{'vod_id': 'error',
                              'vod_name': '加载失败: 无效ID', 'vod_pic': '',
                              'vod_play_from': '提示',
                              'vod_play_url': '加载失败: 无效ID$error'}]}
        deadline = self._deadline()
        try:
            text = self._get('%s/vod-detail/%s.html' % (self.host, vid),
                             deadline)
        except Exception as e:
            return {'list': [{'vod_id': vid,
                              'vod_name': '加载失败: %s' % e, 'vod_pic': '',
                              'vod_play_from': '提示',
                              'vod_play_url': '加载失败: %s$error' % e}]}
        mt = re.search(r'<title>([^<]+)</title>', text)
        title = _clean(mt.group(1)).split(' 在线观看')[0] if mt else ''
        pic = '%s/uimg/%s.jpg' % (self.host, vid)

        def field(label):
            mm = re.search(label + r'[:：]\s*(.*?)(?:</span>|<br)', text, re.S)
            return _clean(mm.group(1)) if mm else ''
        actor = field('主演')
        director = field('导演')
        alias = field('别名')
        first = field('首播')
        year = ''
        my = re.search(r'(19|20)\d{2}', first)
        if my:
            year = my.group(0)
        content = ''
        mc = re.search(r'简介[:：]\s*(.*?)(?:</span>|<br)', text, re.S)
        if mc:
            content = _clean(mc.group(1))
        # 头部类型/地区/年份: 标题后紧跟的三个 subject 块
        type_name, area = '', ''
        head = re.findall(r'movie-list-subject[^"]*">([^<]{1,12})</span>', text)
        plain = [h.strip() for h in head if h.strip() and ':' not in h
                 and '：' not in h]
        if plain:
            type_name = plain[0]
        if len(plain) > 1:
            area = plain[1]
        if not year and len(plain) > 2 and re.fullmatch(r'(19|20)\d{2}',
                                                        plain[2]):
            year = plain[2]

        # 选集: 站点倒序 -> 正序, 预告等非 ep  slug 挪到末尾
        eps = [(slug, _safe(_clean(name))) for slug, name in
               re.findall(r'play-btn" ep_slug="([^"]+)">([^<]+)<', text)]
        eps = list(reversed(eps))
        eps.sort(key=lambda x: 0 if re.match(r'ep\d+$', x[0]) else 1)
        if not eps:
            eps = [('', '正片')]

        # 用首集探线路表 (多线路), 失败退单线路, player 再现取
        routes = []
        try:
            routes = self._tea(vid, eps[0][0], deadline)
        except Exception:
            routes = []
        lines, segs = [], []
        if routes:
            for idx, rname, _url in routes:
                name = rname
                if name in lines:
                    name = '%s%d' % (name, len(lines) + 1)
                lines.append(name)
                segs.append('#'.join(
                    '%s$%s|%s|%d' % (ename or '播放', vid, slug, idx)
                    for slug, ename in eps))
        else:
            lines.append('茶杯狐')
            segs.append('#'.join(
                '%s$%s|%s|0' % (ename or '播放', vid, slug)
                for slug, ename in eps))
        vod = {'vod_id': vid, 'vod_name': title or ('影片' + vid),
               'vod_pic': pic, 'type_name': type_name,
               'vod_year': year, 'vod_area': area,
               'vod_remarks': alias, 'vod_actor': actor,
               'vod_director': director, 'vod_content': content,
               'vod_play_from': '$$$'.join(lines),
               'vod_play_url': '$$$'.join(segs)}
        return {'list': [vod]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '').strip()
        parts = raw.split('|')
        vid = parts[0] if parts and parts[0].isdigit() else ''
        slug = parts[1] if len(parts) > 1 else ''
        try:
            idx = int(parts[2]) if len(parts) > 2 else 0
        except Exception:
            idx = 0
        detail_page = ('%s/vod-detail/%s.html' % (self.host, vid)
                       if vid else self.host + '/')
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if not vid:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': detail_page,
                    'header': header, 'msg': '加载失败: 无效播放ID'}
        try:
            routes = self._tea(vid, slug, self._deadline())
            url = ''
            for i, _name, u in routes:
                if i == idx:
                    url = u
                    break
            if not url and routes:
                url = routes[0][2]
            if url and self.isVideoFormat(url):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header,
                        'format': 'application/x-mpegURL'
                        if '.m3u8' in url else ''}
            if url:
                return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': detail_page,
                    'header': header, 'msg': '加载失败: 无直链,交壳嗅探'}
        except Exception as e:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': detail_page,
                    'header': header, 'msg': '加载失败: %s,交壳嗅探' % e}
