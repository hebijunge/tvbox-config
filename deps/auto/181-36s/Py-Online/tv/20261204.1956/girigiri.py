# -*- coding: utf-8 -*-
# GiriGiri 动漫 (https://ani.girigirilove.com) — TVBox / FongMi Python 蜘蛛
#
# 站点是 Vite SPA，数据全走同一个 PHP API：
#   https://m3u8.girigirilove.com/api.php/{模块}/{动作}
#
# 站点接口（本蜘蛛主要用 Vod/*，其余为站点同源接口）：
#   App2/bannerList      首页轮播
#   App2/weekList        每周追番表
#   Vod/get_list         列表 / 搜索 / 筛选（分页 offset+limit）
#   Vod/get_detail       详情，vod_play_from + vod_play_url 就是全部线路
#   Vod/get_class        题材列表
#   Vod/get_year         年份列表
#   Vod/get_area         季度列表
#   Vod/getAllTagOption  版本 / 状态 / 语言等筛选项
#
# 线路：
#   vod_play_from 用 $$$ 分隔，常见 chs（简中）、cht（繁中）、DB（杜比音效）、at；
#   vod_play_url 同样是 $$$ 分线路、# 分集、名称$地址。
#   地址是直接可播的 m3u8 / mp4（akua、ana、ladios 等 girigirilove CDN），
#   实测 HLS 与分片均可直接 200，不需要解析、不需要会员。
#
# 说明：
#   - 首页、分类、搜索、详情全部走 API，不解析网页。
#   - 列表接口偶尔握手超时，脚本内置重试、退避与节流。
#   - 详情 / 列表带短 TTL 缓存，反复翻页、回看不会重复请求。
#   - ext 可选：{"site":"...","api":"...","img":"..."}

import html
import json
import re
import threading
import time
import urllib.parse

import requests
from base.spider import Spider

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

SITE = 'https://ani.girigirilove.com'
API = 'https://m3u8.girigirilove.com/api.php'
IMG = 'https://jpg.girigirilove.net/'

PAGE = 20
TIMEOUT = 15
LIST_TTL = 120
DETAIL_TTL = 300

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

VIDEO_RE = re.compile(r'\.(m3u8|mp4|mkv|flv|ts|mov|m4v|webm)(?:[?#]|$)', re.I)
TAG_RE = re.compile(r'<[^>]+>')
TIME_TAIL_RE = re.compile(r'\s*/\s*\d{1,2}\s*[點点:：]\s*\d{2}\s*分?\s*$')

CATS = [
    ('2', '日番'),
    ('3', '美番'),
    ('21', '剧场版'),
    ('20', '真人番剧'),
    ('24', 'BD副音轨'),
    ('26', '演唱会及其他'),
]
TYPE_NAME = {k: v for k, v in CATS}

DEFAULT_CLASSES = [
    '喜剧', '爱情', '恐怖', '动作', '科幻', '剧情', '战争', '奇幻', '冒险',
    '悬疑', '校园', '后宫', '热血', '运动', '职场', '百合', '乙女', '机甲',
    '日常', '魔法少女', '异世界', '爱抖露', '音乐', '萌',
]
DEFAULT_YEARS = [
    '2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018',
    '2017', '2016', '2015', '2014', '2013', '2012', '2011', '2010', '2009',
    '2008', '2007', '2006', '2005', '2004', '2003', '2002', '2001',
    '2000至90年代', '1989', '1988', '1986', '1985', '1984',
]
DEFAULT_AREAS = ['十月', '七月', '四月', '一月']
DEFAULT_VERSIONS = ['TV番', '泡面番', 'OVA']
DEFAULT_STATES = ['小说改', '漫画改', '游戏改', '原创']
DEFAULT_LANGS = ['日语', '国语']

SORTS = [
    ('', '最新'),
    ('hits', '最热'),
    ('score', '高分'),
    ('hits_day', '日榜'),
    ('hits_week', '周榜'),
    ('hits_month', '月榜'),
]

# 筛选键 -> 接口参数
FILTER_PARAM = {
    'class': 'vod_class',
    'year': 'vod_year',
    'area': 'vod_area',
    'version': 'vod_version',
    'state': 'vod_state',
    'lang': 'vod_lang',
    'order': 'orderby',
}


def _s(v):
    return '' if v is None else str(v).strip()


def _text(v):
    s = _s(v)
    if '&' in s:
        s = html.unescape(s)
    return s


def _num(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _score(v):
    try:
        f = float(v)
    except Exception:
        return ''
    if f <= 0:
        return ''
    return ('%.1f' % f).rstrip('0').rstrip('.')


def _plain(v):
    s = _s(v)
    if not s:
        return ''
    if '<' in s and '>' in s:
        s = TAG_RE.sub('\n', s)
        s = html.unescape(s)
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    s = re.sub(r'[ \t]+\n', '\n', s)
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()


def _pic(v, base=IMG):
    s = _s(v)
    if not s:
        return ''
    if s.startswith('//'):
        return 'https:' + s
    if s.startswith('upload/'):
        return base + s
    if s.startswith('/upload/'):
        return base + s[1:]
    if s.startswith('/'):
        return SITE + s
    return s


def _remark(v):
    s = _s(v)
    return TIME_TAIL_RE.sub('', s).strip() or s


def _line_name(raw):
    s = _s(raw)
    low = s.lower()
    if low in ('chs', 'sc', 'zh-cn', 'zh_cn', '简中', '简体'):
        return '简中'
    if low in ('cht', 'tc', 'zh-tw', 'zh_tw', '繁中', '繁体'):
        return '繁中'
    if low == 'db':
        return '杜比音效'
    if low == 'at':
        return 'AT-X'
    if low in ('ddzy', 'fsm3u8', 'lzm3u8', 'bfzym3u8', 'hongniu'):
        return '备用线路'
    if low in ('m3u8', 'hls'):
        return 'HLS'
    if low == 'mp4':
        return 'MP4'
    return s or '线路'


def _extend_dict(extend):
    """FongMi 一般传 dict；也兼容 JSON / a=1&b=2 字符串。"""
    out = {}
    if isinstance(extend, dict):
        out = dict(extend)
    else:
        raw = _s(extend)
        if not raw:
            return out
        if raw.startswith('{'):
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    out = obj
            except Exception:
                out = {}
        elif '=' in raw:
            try:
                out = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
            except Exception:
                out = {}
    cleaned = {}
    for k, v in out.items():
        if isinstance(v, (list, tuple)):
            v = v[0] if v else ''
        cleaned[k] = _s(v)
    return cleaned


class Spider(Spider):
    def __init__(self):
        self.site = SITE
        self.api = API
        self.img = IMG
        self.s = None
        self._lock = threading.RLock()
        self._pace = 0.0
        self._cache = {}
        self._opts = None
        self._opts_at = 0.0

    # ---------------------------------------------------------- init

    def init(self, extend=''):
        cfg = _extend_dict(extend)
        self.site = (_s(cfg.get('site')) or SITE).rstrip('/')
        self.api = (_s(cfg.get('api')) or API).rstrip('/')
        if not self.api.endswith('.php'):
            self.api += '/api.php'
        self.img = (_s(cfg.get('img')) or IMG)
        if not self.img.endswith('/'):
            self.img += '/'

        self.s = requests.Session()
        try:
            self.s.trust_env = False
            self.s.verify = False
        except Exception:
            pass
        try:
            adapter = requests.adapters.HTTPAdapter(pool_connections=8,
                                                    pool_maxsize=16, max_retries=0)
            self.s.mount('https://', adapter)
            self.s.mount('http://', adapter)
        except Exception:
            pass
        self.s.headers.update({
            'User-Agent': UA,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        })
        try:
            super().init(extend)
        except Exception:
            pass

    def getName(self):
        return 'GiriGiri 动漫'

    def isVideoFormat(self, url):
        return bool(VIDEO_RE.search(_s(url)))

    def manualVideoCheck(self):
        return False

    # ------------------------------------------------------- http

    def _pace_wait(self, gap=0.12):
        with self._lock:
            now = time.time()
            wait = gap - (now - self._pace)
            if wait > 0:
                time.sleep(wait)
            self._pace = time.time()

    def _headers(self):
        return {
            'User-Agent': UA,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.site + '/',
            'Origin': self.site,
        }

    def _api(self, action, params=None, timeout=TIMEOUT, retries=3):
        """GET /api.php/{action}，返回 info。失败抛异常。"""
        url = '%s/%s' % (self.api, action.lstrip('/'))
        last = None
        for attempt in range(retries + 1):
            try:
                self._pace_wait()
                with self._lock:
                    r = self.s.get(url, params=params or {},
                                   headers=self._headers(), timeout=timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    raise requests.HTTPError('HTTP %d' % r.status_code, response=r)
                r.raise_for_status()
                data = r.json()
                if not isinstance(data, dict):
                    raise ValueError('bad payload')
                code = _num(data.get('code'), -1)
                if code == 1:
                    return data.get('info')
                msg = _s(data.get('msg')) or ('接口码 %s' % code)
                if code == 1001:  # 参数错误，重试无意义
                    raise ValueError(msg)
                raise RuntimeError(msg)
            except Exception as exc:
                last = exc
                if attempt < retries:
                    time.sleep(0.5 * (attempt + 1))
        raise last

    # ------------------------------------------------------ cache

    def _get_cache(self, key, ttl):
        now = time.time()
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] > now:
                return True, hit[1]
        return False, None

    def _put_cache(self, key, value, ttl):
        with self._lock:
            if len(self._cache) > 240:
                for old in sorted(self._cache, key=lambda k: self._cache[k][0])[:80]:
                    self._cache.pop(old, None)
            self._cache[key] = (time.time() + ttl, value)

    # ------------------------------------------------------- list

    def _list(self, tid='0', pg=1, extend=None, keyword=''):
        ext = _extend_dict(extend)
        pg = max(1, _num(pg, 1))
        params = {
            'offset': (pg - 1) * PAGE,
            'limit': PAGE,
            'user_id': '',
        }
        tid = _s(tid)
        if tid and tid != '0':
            params['type_id'] = tid
        if keyword:
            params['vod_name'] = keyword
        for key, param in FILTER_PARAM.items():
            val = _s(ext.get(key))
            if val:
                params[param] = val

        cache_key = 'list:%s:%d:%s:%s' % (tid, pg, keyword,
                                          json.dumps(params, sort_keys=True,
                                                     ensure_ascii=False))
        hit, cached = self._get_cache(cache_key, LIST_TTL)
        if hit:
            return cached

        info = self._api('Vod/get_list', params) or {}
        rows = info.get('rows') if isinstance(info, dict) else []
        total = _num(info.get('total')) if isinstance(info, dict) else 0
        items = [self._vod(x) for x in (rows or []) if isinstance(x, dict)]
        result = {
            'list': items,
            'page': pg,
            'pagecount': max(1, (total + PAGE - 1) // PAGE),
            'limit': PAGE,
            'total': total,
        }
        self._put_cache(cache_key, result, LIST_TTL)
        return result

    def _vod(self, row):
        pic = _pic(row.get('vod_pic_slide') or row.get('vod_pic_thumb')
                   or row.get('vod_pic'), self.img)
        return {
            'vod_id': _s(row.get('vod_id')),
            'vod_name': _text(row.get('vod_name')) or '未命名',
            'vod_pic': pic,
            'vod_year': _s(row.get('vod_year')),
            'vod_area': _text(row.get('vod_area')),
            'vod_remarks': _remark(row.get('vod_remarks')),
            'vod_score': _score(row.get('vod_score')),
            'vod_actor': _text(row.get('vod_actor')),
            'vod_director': _text(row.get('vod_director')),
            'vod_blurb': _plain(row.get('vod_blurb')),
        }

    # ------------------------------------------------------- home

    def homeContent(self, filter):
        classes = [{'type_id': k, 'type_name': v} for k, v in CATS]
        filters = {}
        try:
            opts = self._options()
        except Exception:
            opts = {}
        fdef = [
            ('class', '类型', opts.get('class') or DEFAULT_CLASSES),
            ('year', '年份', opts.get('year') or DEFAULT_YEARS),
            ('area', '季度', opts.get('area') or DEFAULT_AREAS),
            ('version', '版本', opts.get('version') or DEFAULT_VERSIONS),
            ('state', '状态', opts.get('state') or DEFAULT_STATES),
            ('lang', '语言', opts.get('lang') or DEFAULT_LANGS),
        ]
        for key, name, values in fdef:
            values = [_s(x) for x in values if _s(x)]
            if not values:
                continue
            filters[key] = [{'n': '全部', 'v': ''}] + [
                {'n': v, 'v': v} for v in values]
        filters['order'] = [{'n': name, 'v': val} for val, name in SORTS]

        out = {'class': classes, 'filters': filters}
        try:
            latest = self._list('0', 1)
            out['list'] = latest.get('list') or []
        except Exception:
            out['list'] = []
        return out

    def homeVideoContent(self):
        try:
            return {'list': (self._list('0', 1).get('list') or [])}
        except Exception:
            return {'list': []}

    def _options(self):
        now = time.time()
        with self._lock:
            if self._opts and now - self._opts_at < 3600:
                return self._opts
        out = {}
        try:
            info = self._api('Vod/get_class') or {}
            rows = info.get('rows') if isinstance(info, dict) else info
            if isinstance(rows, list) and rows:
                out['class'] = [_s(x) for x in rows if _s(x)]
        except Exception:
            pass
        try:
            info = self._api('Vod/get_year', {'type_id_1': '0'}) or {}
            rows = info.get('rows') if isinstance(info, dict) else info
            if isinstance(rows, list) and rows:
                out['year'] = list(reversed([_s(x) for x in rows if _s(x)]))
        except Exception:
            pass
        try:
            info = self._api('Vod/get_area', {'type_id_1': '0'}) or {}
            rows = info.get('rows') if isinstance(info, dict) else info
            if isinstance(rows, list) and rows:
                out['area'] = [_s(x) for x in rows if _s(x)]
        except Exception:
            pass
        try:
            info = self._api('Vod/getAllTagOption') or {}
            if isinstance(info, dict):
                if info.get('vod_version'):
                    out['version'] = [_s(x) for x in info['vod_version']]
                if info.get('vod_state'):
                    out['state'] = [_s(x) for x in info['vod_state']]
                if info.get('vod_lang'):
                    out['lang'] = [_s(x) for x in info['vod_lang']]
        except Exception:
            pass
        with self._lock:
            self._opts = out
            self._opts_at = now
        return out

    # ---------------------------------------------------- category

    def categoryContent(self, tid, pg, filter, extend):
        try:
            return self._list(tid, pg, extend)
        except Exception:
            return {'list': [], 'page': _num(pg, 1), 'pagecount': 1,
                    'limit': PAGE, 'total': 0}

    # ------------------------------------------------------ search

    def searchContent(self, key, quick, pg='1'):
        key = _s(key)
        if not key:
            return {'list': [], 'page': 1, 'pagecount': 0, 'limit': PAGE,
                    'total': 0}
        try:
            return self._list('0', pg, None, keyword=key)
        except Exception:
            return {'list': [], 'page': _num(pg, 1), 'pagecount': 1,
                    'limit': PAGE, 'total': 0}

    # ------------------------------------------------------ detail

    def _detail(self, vid):
        info = self._api('Vod/get_detail', {'vod_id': vid, 'user_id': ''}) or {}
        if not isinstance(info, dict) or not info.get('vod_id'):
            return None
        return info

    @staticmethod
    def _parse_plays(from_str, url_str):
        names = _s(from_str).split('$$$')
        groups = _s(url_str).split('$$$')
        lines = []
        used = {}
        for idx, raw in enumerate(groups):
            raw = raw.strip()
            if not raw:
                continue
            label = _line_name(names[idx] if idx < len(names) else '')
            if label in used:
                used[label] += 1
                label = '%s %d' % (label, used[label])
            else:
                used[label] = 1
            eps = []
            items = [x.strip() for x in raw.split('#') if x.strip()]
            for pos, item in enumerate(items):
                if '$' in item:
                    name, url = item.split('$', 1)
                    name = name.strip()
                    url = url.strip()
                else:
                    name, url = '', item
                if not url:
                    continue
                if not name:
                    if len(items) > 1:
                        name = '第%d集' % (pos + 1)
                    else:
                        name = '正片'
                name = name.replace('$', '＄').replace('#', '＃')
                eps.append('%s$%s' % (name, url))
            if eps:
                lines.append((label, eps))
        return lines

    def _detail_one(self, vid):
        cache_key = 'detail:' + vid
        hit, cached = self._get_cache(cache_key, DETAIL_TTL)
        if hit:
            return cached

        item = self._detail(vid)
        if not item:
            return None

        lines = self._parse_plays(item.get('vod_play_from'),
                                  item.get('vod_play_url'))
        play_from = '$$$'.join(x[0] for x in lines)
        play_url = '$$$'.join('#'.join(x[1]) for x in lines)

        content = _plain(item.get('vod_content')) or _plain(item.get('vod_blurb'))
        type_id = _s(item.get('type_id'))
        vod = {
            'vod_id': _s(item.get('vod_id')) or vid,
            'vod_name': _text(item.get('vod_name')) or '未命名',
            'vod_pic': _pic(item.get('vod_pic') or item.get('vod_pic_slide')
                            or item.get('vod_pic_thumb'), self.img),
            'vod_year': _s(item.get('vod_year')),
            'vod_area': _text(item.get('vod_area')),
            'vod_lang': _text(item.get('vod_lang')),
            'vod_remarks': _remark(item.get('vod_remarks')),
            'vod_actor': _text(item.get('vod_actor')),
            'vod_director': _text(item.get('vod_director')),
            'vod_writer': _text(item.get('vod_writer')),
            'vod_pubdate': _s(item.get('vod_pubdate')),
            'vod_score': _score(item.get('vod_score')),
            'vod_class': _text(item.get('vod_class') or item.get('type_name')),
            'type_name': TYPE_NAME.get(type_id, _text(item.get('type_name'))),
            'vod_content': content,
            'vod_play_from': play_from or 'GiriGiri',
            'vod_play_url': play_url,
        }
        self._put_cache(cache_key, vod, DETAIL_TTL)
        return vod

    def detailContent(self, ids):
        raws = []
        src = ids if isinstance(ids, (list, tuple)) else [ids]
        for item in src:
            raws.extend(x.strip() for x in re.split(r'[,，&]', _s(item))
                        if x.strip())
        out = []
        for raw in raws[:8]:
            m = re.search(r'\d+', raw)
            if not m:
                continue
            try:
                vod = self._detail_one(m.group(0))
            except Exception:
                vod = None
            if vod:
                out.append(vod)
        return {'list': out}

    # ------------------------------------------------------ player

    def playerContent(self, flag, id, vipFlags):
        url = _s(id)
        if '$' in url:
            url = url.split('$')[-1]
        if not url:
            return {'parse': 0, 'url': '', 'msg': '播放地址为空'}
        if not url.startswith('http'):
            if url.startswith('//'):
                url = 'https:' + url
            else:
                return {'parse': 0, 'url': '', 'msg': '无法识别的播放地址'}

        try:
            if '.m3u8' in url.lower():
                url = urllib.parse.quote(url, safe=':/?&=#%')
        except Exception:
            pass

        host = ''
        try:
            host = (urllib.parse.urlparse(url).hostname or '').lower()
        except Exception:
            pass

        out = {'parse': 0, 'url': url}
        # 自家 CDN 需要站点来源；外部旧线路只给 UA，避免 Referer 触发 403
        if host.endswith('girigirilove.com'):
            out['header'] = {
                'User-Agent': UA,
                'Referer': self.site + '/',
                'Origin': self.site,
            }
        else:
            out['header'] = {'User-Agent': UA}
        return out

    def destroy(self):
        try:
            if self.s is not None:
                self.s.close()
        except Exception:
            pass
