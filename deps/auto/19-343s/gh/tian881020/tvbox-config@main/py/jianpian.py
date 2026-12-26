# -*- coding: utf-8 -*-
"""[影视]荐片 TVBox/Py影视 单文件源 (type=3), 2026-12-18 自行侦查后原创实现。

接口形态 (本机实测):
  域名池   主 https://h5.jianpianips1.com; 备 https://wangerniu.zxfmj.com
           另可经 DNS TXT (swrdsfeiujo25sw.cc) 后台发现新域名 wangerniu.<域名>
  栏目     GET /api/v2/settings/homeCategory
           88首页 99Netflix 1电影 2电视剧 67短剧 3动漫 4综艺 50纪录片
  首页推荐 GET /api/dyTag/list?category_id=88|99  (板块 dataList 展开去重, 无分页)
  分类列表 GET /api/crumb/list?fcate_pid=&category_id=&area=&year=&type=&sort=&page=
           每页 15 条; 筛选项来自 /api/crumb/filterOptions (已实测写死)
  搜索     GET /api/v2/search/videoV2?key=&category_id=88&page=&pageSize=20
  详情     GET /api/video/detailv2?id=  source_list_source 多线路, 集 url 为 m3u8 直链
  封面     相对路径拼图片域名; /api/v2/settings/resourceDomainConfig 下发域名池,
           实测 img.cqkgy.com 等可达 (appAuthConfig 的 static.ztcuc.com 本机不通, 不用)
  播放     集 url 直链 parse=0; 非直链 parse=1 兜底交壳嗅探
           (部分线路直链本机 403/404 疑防盗链/地区限制, 手机待验)

规矩: 首页快照秒开 (base64+zlib) + 后台刷新; Redmi Turbo 3 移动 UA;
单请求 5s / 单接口总时限 12s; 失败显示「加载失败: 原因」不空白; 失败不缓存。
"""
import base64
import gzip
import html as _html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

# 三重 import fallback: base.spider 直引 -> 上级目录 -> object (纯 urllib)
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object

UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5      # 单请求秒
TOTAL_LIMIT = 12     # 单接口总时限秒
CACHE_TTL = 300      # 成功响应缓存秒 (失败不缓存)

HOSTS = ['https://h5.jianpianips1.com', 'https://wangerniu.zxfmj.com']
IMG_HOSTS = ['img.cqkgy.com', 'img.wangfeixiong.com',
             'img.shangesheng.com', 'img.hzllys.com']
CLASSES = [('88', '首页'), ('99', 'Netflix'), ('1', '电影'), ('2', '电视剧'),
           ('67', '短剧'), ('3', '动漫'), ('4', '综艺'), ('50', '纪录片')]

# 筛选项 (2026-12-18 /api/crumb/filterOptions 实测)
_TYPES = [('1', '剧情'), ('2', '爱情'), ('3', '动画'), ('4', '喜剧'),
          ('5', '战争'), ('6', '歌舞'), ('7', '古装'), ('8', '奇幻'),
          ('9', '冒险'), ('10', '动作'), ('11', '科幻'), ('12', '悬疑'),
          ('13', '犯罪'), ('14', '家庭'), ('15', '传记'), ('16', '运动'),
          ('17', '同性'), ('18', '惊悚'), ('20', '短片'), ('21', '历史'),
          ('22', '音乐'), ('23', '西部'), ('24', '武侠'), ('25', '恐怖')]
_AREAS = [('1', '国产'), ('3', '中国香港'), ('6', '中国台湾'),
          ('5', '美国'), ('18', '韩国'), ('2', '日本')]
_YEARS = [('162', '2026'), ('107', '2025'), ('119', '2024'), ('153', '2023'),
          ('101', '2022'), ('118', '2021'), ('16', '2020'), ('7', '2019'),
          ('2', '2018'), ('3', '2017'), ('22', '2016'), ('2015', '2015以前')]
_SORTS = [('update', '最新'), ('hot', '最热'), ('rating', '评分')]
_DOC_CATS = [('64', '动物'), ('62', '犯罪'), ('63', '灾难'), ('61', '财经'),
             ('60', '历史'), ('58', '美食'), ('59', '自然'), ('57', '旅游'),
             ('56', '科学'), ('55', '文化'), ('54', '军事'), ('53', '人物'),
             ('52', '社会'), ('51', '探索'), ('65', '首推')]
_SHORT_CATS = [('70', '言情'), ('71', '爱情'), ('72', '战神'), ('73', '古代'),
               ('74', '萌娃'), ('75', '神医'), ('76', '玄幻'), ('77', '重生'),
               ('80', '穿越'), ('112', '闪婚'), ('82', '时尚'),
               ('83', '剧情演绎'), ('84', '影视'), ('85', '人文社科'),
               ('86', '二次元'), ('90', '音乐'), ('91', '汽车'), ('92', '休闲'),
               ('93', '校园教育'), ('94', '游戏'), ('95', '科普'), ('96', '科技'),
               ('97', '时政社会'), ('98', '萌宠'), ('113', '随拍'), ('114', '体育')]


def _group(key, name, pairs):
    return {'key': key, 'name': name,
            'value': [{'n': '全部', 'v': ''}] +
                     [{'n': n, 'v': v} for v, n in pairs]}


def _filters():
    std = [_group('type', '类型', _TYPES), _group('area', '地区', _AREAS),
           _group('year', '年份', _YEARS), _group('sort', '排序', _SORTS)]
    out = {tid: [dict(g) for g in std] for tid in ('1', '2', '3', '4')}
    out['88'] = [_group('category_id', '栏目',
                         [('1', '电影'), ('2', '电视剧'), ('3', '动漫'),
                          ('4', '综艺'), ('50', '纪录片')])]
    out['99'] = []
    out['67'] = [_group('category_id', '类型', _SHORT_CATS),
                 _group('sort', '排序', [('update', '最新'), ('hot', '最热')])]
    out['50'] = [_group('category_id', '类型', _DOC_CATS),
                 _group('area', '地区', [('1', '国内'), ('2', '国外')]),
                 _group('year', '年份', _YEARS),
                 _group('sort', '排序', _SORTS)]
    return out


# 首页快照 (2026-12-18 dyTag category_id=88 实抓 36 条): 秒开, 后台刷新替换
_SNAP_B64 = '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'


def _snapshot():
    try:
        return json.loads(zlib.decompress(
            base64.b64decode(_SNAP_B64)).decode('utf-8'))
    except Exception:
        return []


def _clean(s):
    if isinstance(s, (list, tuple)):
        s = ' '.join(_clean(x) for x in s)
    elif isinstance(s, dict):
        s = str(s.get('name') or s.get('title') or '')
    return re.sub(r'\s+', ' ', _html.unescape(
        re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()


def _safe(s):
    return _clean(s).replace('$', '＄').replace('#', '＃')


class Spider(_BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.hosts = list(HOSTS)
        self.img_host = IMG_HOSTS[0]
        self._cache = {}          # (path,params) -> (ts, data) 只存成功
        self._lock = threading.Lock()
        self._home_list = None
        self._refreshing = False
        self._discovered = False

    # ---------------- 契约方法 ----------------
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                extra = [extend.get('host')] + list(extend.get('hosts') or [])
            elif isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    extra = [cfg.get('host')] + list(cfg.get('hosts') or [])
                elif ext.startswith('http'):
                    extra = [h.strip() for h in re.split(r'[,#]', ext)]
            norm = []
            for h in extra:
                if not h:
                    continue
                p = urllib.parse.urlparse(str(h))
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
        except Exception:
            pass
        self._refresh_home_bg()

    def getName(self):
        return '[影视]荐片'

    def getDependence(self):
        return []

    def destroy(self):
        self._cache = {}

    def action(self, action):
        return ''

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|webm|ts)(\?|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    # ---------------- 请求层 ----------------
    def _headers(self, host):
        return {'User-Agent': UA, 'Referer': host + '/',
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Accept-Encoding': 'gzip'}

    def _fetch_json(self, url, host, timeout):
        """优先壳 fetch, 失败/不可用走 urllib fallback; 返回 dict 或抛异常."""
        fetch = getattr(self, 'fetch', None)
        if callable(fetch) and _BaseSpider is not object:
            try:
                rsp = fetch(url, headers=self._headers(host), timeout=timeout)
                status = getattr(rsp, 'status_code', 0)
                text = getattr(rsp, 'text', '') or ''
                if status == 200 and text:
                    return json.loads(text)
                raise RuntimeError('HTTP %s' % status if status else '空响应')
            except RuntimeError:
                raise
            except Exception:
                pass  # 落到 urllib
        req = urllib.request.Request(url, headers=self._headers(host))
        with urllib.request.urlopen(req, timeout=timeout) as rsp:
            raw = rsp.read(8 * 1024 * 1024)
            enc = (rsp.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in enc:
                raw = gzip.decompress(raw)
            elif 'deflate' in enc:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        return json.loads(raw.decode('utf-8', 'ignore'))

    def _api(self, path, params, deadline):
        """多域名轮换请求 JSON; 成功缓存, 失败抛 RuntimeError(原因) 不缓存."""
        key = (path, tuple(sorted((params or {}).items())))
        with self._lock:
            hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        qs = urllib.parse.urlencode(params or {})
        last = '网络超时'
        hosts = list(self.hosts)
        idx = 0
        while time.time() < deadline - 0.3:
            host = hosts[idx % len(hosts)]
            idx += 1
            timeout = min(REQ_TIMEOUT, deadline - time.time())
            if timeout <= 0.3:
                break
            try:
                data = self._fetch_json(
                    host + path + ('?' + qs if qs else ''), host, timeout)
                if isinstance(data, dict) and str(data.get('code')) == '1':
                    with self._lock:
                        self._cache[key] = (time.time(), data)
                    # 成功域名提到队首, 下次先试
                    with self._lock:
                        if host in self.hosts:
                            self.hosts.remove(host)
                            self.hosts.insert(0, host)
                    return data
                last = _clean(data.get('msg')) if isinstance(data, dict) \
                    else '接口返回异常'
                if not last:
                    last = '接口返回异常'
            except RuntimeError as e:
                last = str(e)
            except Exception as e:
                name = type(e).__name__
                if 'Timeout' in name or 'timed out' in str(e):
                    last = '网络超时'
                elif isinstance(e, urllib.error.HTTPError):
                    last = 'HTTP %s' % e.code
                else:
                    last = '连接失败(%s)' % name
            if idx >= len(hosts) * 2:
                break
        raise RuntimeError(last)

    @staticmethod
    def _deadline():
        return time.time() + TOTAL_LIMIT

    # ---------------- 封面 / 条目 ----------------
    def _pic(self, path):
        path = str(path or '').strip()
        if not path:
            return ''
        if path.startswith('http://') or path.startswith('https://'):
            return path
        if path.startswith('//'):
            return 'https:' + path
        return 'https://' + self.img_host + '/' + path.lstrip('/')

    def _item(self, x):
        vid = str(x.get('id') or '').strip()
        title = _clean(x.get('title') or x.get('name'))
        if not vid or not title:
            return None
        pic = self._pic(x.get('path') or x.get('thumbnail') or
                        x.get('tvimg') or x.get('tagimg'))
        remarks = _clean(x.get('mask'))
        if not remarks and x.get('score') not in (None, '', '0', '0.0'):
            remarks = '评分' + str(x.get('score'))
        item = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                'vod_remarks': remarks}
        years = x.get('years')
        if isinstance(years, list) and years and isinstance(years[0], dict):
            item['vod_year'] = str(years[0].get('year') or '')
        elif x.get('year'):
            item['vod_year'] = str(x.get('year'))
        return item

    def _items(self, rows):
        out, seen = [], set()
        for x in rows or []:
            if not isinstance(x, dict):
                continue
            item = self._item(x)
            if item and item['vod_id'] not in seen:
                seen.add(item['vod_id'])
                out.append(item)
        return out

    def _sections_items(self, data):
        rows = []
        for sec in (data or {}).get('data') or []:
            if isinstance(sec, dict):
                rows.extend(sec.get('dataList') or [])
        return self._items(rows)

    @staticmethod
    def _fail(reason):
        return {'vod_id': 'error', 'vod_name': '加载失败: %s' % reason,
                'vod_pic': '', 'vod_remarks': '点返回重试'}

    @staticmethod
    def _page(pg):
        try:
            return max(int(str(pg)), 1)
        except Exception:
            return 1

    @staticmethod
    def _extend(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    # ---------------- 后台刷新: 首页 / 图片域名 / 域名发现 ----------------
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                data = self._api('/api/dyTag/list', {'category_id': '88'},
                                 self._deadline())
                items = self._sections_items(data)
                if items:
                    with self._lock:
                        self._home_list = items[:54]
            except Exception:
                pass  # 刷新失败保留快照
            try:
                cfg = self._api('/api/v2/settings/resourceDomainConfig', {},
                                self._deadline())
                doms = [d.strip() for d in str(
                    (cfg.get('data') or {}).get('imgDomain') or '').split(',')
                    if d.strip()]
                if doms:
                    with self._lock:
                        self.img_host = doms[0]
            except Exception:
                pass
            self._discover_hosts()
            with self._lock:
                self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def _discover_hosts(self):
        """DNS TXT 后台发现备用域名, 只补池不阻塞前台."""
        with self._lock:
            if self._discovered:
                return
            self._discovered = True
        try:
            url = ('https://dns.alidns.com/resolve'
                   '?name=swrdsfeiujo25sw.cc&type=TXT')
            req = urllib.request.Request(
                url, headers={'User-Agent': UA,
                              'Accept': 'application/dns-json'})
            with urllib.request.urlopen(req, timeout=REQ_TIMEOUT) as rsp:
                data = json.loads(rsp.read().decode('utf-8', 'ignore'))
            found = []
            for ans in data.get('Answer') or []:
                txt = str(ans.get('data') or '').strip('" ')
                for dom in txt.split(','):
                    dom = dom.strip().strip('"')
                    if re.match(r'^[a-z0-9.-]+\.[a-z]{2,}$', dom):
                        found.append('https://wangerniu.' + dom)
            if found:
                with self._lock:
                    for h in found:
                        if h not in self.hosts:
                            self.hosts.append(h)
        except Exception:
            pass

    # ---------------- 首页 ----------------
    def homeContent(self, filter=None):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or _snapshot()
        return {'class': [{'type_id': t, 'type_name': n} for t, n in CLASSES],
                'filters': _filters(), 'list': [dict(x) for x in lst]}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or _snapshot()
        return {'list': [dict(x) for x in lst]}

    # ---------------- 分类 ----------------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        tid = str(tid or '88')
        ext = self._extend(extend)
        try:
            # 首页/Netflix 无筛选时走板块推荐 (无分页, 一页给全)
            if tid in ('88', '99') and not str(ext.get('category_id') or ''):
                if page > 1:
                    return {'list': [], 'page': page, 'pagecount': 1,
                            'limit': 54, 'total': 54}
                data = self._api('/api/dyTag/list', {'category_id': tid},
                                 self._deadline())
                items = self._sections_items(data)
                if not items:
                    raise RuntimeError('无数据')
                return {'list': items, 'page': 1, 'pagecount': 1,
                        'limit': len(items), 'total': len(items)}
            params = {'fcate_pid': tid,
                      'category_id': str(ext.get('category_id') or ''),
                      'area': str(ext.get('area') or ''),
                      'year': str(ext.get('year') or ''),
                      'type': str(ext.get('type') or ''),
                      'sort': str(ext.get('sort') or ''),
                      'page': str(page)}
            data = self._api('/api/crumb/list', params, self._deadline())
            items = self._items(data.get('data'))
            if not items:
                if page > 1:
                    return {'list': [], 'page': page,
                            'pagecount': page - 1, 'limit': 15,
                            'total': (page - 1) * 15}
                raise RuntimeError('该筛选下暂无影片')
            return {'list': items, 'page': page,
                    'pagecount': page + 1 if len(items) >= 15 else page,
                    'limit': 15, 'total': page * 15}
        except Exception as e:
            return {'list': [self._fail(str(e))], 'page': page,
                    'pagecount': page, 'limit': 15, 'total': 15}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return {'list': [self._fail('关键词为空')], 'page': page,
                    'pagecount': page, 'limit': 20, 'total': 0}
        try:
            data = self._api('/api/v2/search/videoV2',
                             {'key': wd, 'category_id': '88',
                              'page': str(page), 'pageSize': '20'},
                             self._deadline())
            items = self._items(data.get('data'))
            if not items:
                if page > 1:
                    return {'list': [], 'page': page,
                            'pagecount': page - 1, 'limit': 20,
                            'total': (page - 1) * 20}
                raise RuntimeError('未搜到「%s」' % wd)
            return {'list': items, 'page': page,
                    'pagecount': page + 1 if len(items) >= 20 else page,
                    'limit': 20, 'total': page * 20}
        except Exception as e:
            return {'list': [self._fail(str(e))], 'page': page,
                    'pagecount': page, 'limit': 20, 'total': 0}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        m = re.search(r'(\d+)', str(ids or ''))
        vid = m.group(1) if m else ''
        if not vid:
            return {'list': [{'vod_id': 'error',
                              'vod_name': '加载失败: 无效ID', 'vod_pic': '',
                              'vod_play_from': '提示',
                              'vod_play_url': '加载失败: 无效ID$error'}]}
        try:
            data = self._api('/api/video/detailv2', {'id': vid},
                             self._deadline())
        except Exception as e:
            return {'list': [{'vod_id': vid,
                              'vod_name': '加载失败: %s' % e, 'vod_pic': '',
                              'vod_play_from': '提示',
                              'vod_play_url': '加载失败: %s$error' % e}]}
        d = data.get('data') or {}
        if not isinstance(d, dict) or not d:
            return {'list': [{'vod_id': vid,
                              'vod_name': '加载失败: 详情无数据',
                              'vod_pic': '', 'vod_play_from': '提示',
                              'vod_play_url': '加载失败: 详情无数据$error'}]}
        lines, segs, seen = [], [], set()
        groups = list(d.get('source_list_source') or []) + \
            list(d.get('vip_source_list_source') or [])
        for g in groups:
            if not isinstance(g, dict):
                continue
            eps = []
            raw_eps = [e for e in (g.get('source_list') or [])
                       if isinstance(e, dict) and e.get('url')]

            def sort_key(e):
                s = str(e.get('sort') or '')
                return (0, int(s)) if s.isdigit() else (1, 0)
            if raw_eps and all(str(e.get('sort') or '').isdigit()
                               for e in raw_eps):
                raw_eps = sorted(raw_eps, key=sort_key)
            for e in raw_eps:
                url = str(e.get('url') or '').strip()
                if url.startswith('//'):
                    url = 'https:' + url
                if not url.startswith('http'):
                    continue
                name = _safe(e.get('source_name') or e.get('weight') or
                             e.get('title') or '播放') or '播放'
                eps.append('%s$%s' % (name, url.replace('#', '%23')
                                      .replace('$', '%24')))
            if not eps:
                continue
            name = _safe(g.get('name') or '线路') or '线路'
            key = (name, tuple(eps))
            if key in seen:
                continue
            seen.add(key)
            if name in lines:
                name = '%s%d' % (name, lines.count(name) + 1)
            lines.append(name)
            segs.append('#'.join(eps))
        top = d.get('top_category') or {}
        vod = {'vod_id': vid,
               'vod_name': _clean(d.get('title')) or ('影片' + vid),
               'vod_pic': self._pic(d.get('thumbnail') or d.get('tvimg')),
               'type_name': _clean(top.get('title') if isinstance(top, dict)
                                   else top) or
                            ' '.join(_clean(t) for t in
                                     (d.get('types') or []) if _clean(t)),
               'vod_year': str(d.get('year') or ''),
               'vod_area': _clean(d.get('area')),
               'vod_remarks': _clean(d.get('mask')),
               'vod_actor': ' '.join(_clean(a) for a in
                                     (d.get('actors') or []) if _clean(a)),
               'vod_director': ' '.join(_clean(a) for a in
                                        (d.get('directors') or [])
                                        if _clean(a)),
               'vod_content': _clean(d.get('description')),
               'vod_play_from': '$$$'.join(lines) if lines else '提示',
               'vod_play_url': '$$$'.join(segs) if segs
               else '加载失败: 详情无播放线路$error'}
        return {'list': [vod]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '').strip()
        header = {'User-Agent': UA, 'Referer': self.hosts[0] + '/'}
        if url.startswith('//'):
            url = 'https:' + url
        if self.isVideoFormat(url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header,
                    'format': 'application/x-mpegURL'
                    if '.m3u8' in url.lower() else ''}
        if url.startswith('http'):
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': self.hosts[0] + '/', 'header': header,
                'msg': '加载失败: 无效播放地址,交壳嗅探'}
