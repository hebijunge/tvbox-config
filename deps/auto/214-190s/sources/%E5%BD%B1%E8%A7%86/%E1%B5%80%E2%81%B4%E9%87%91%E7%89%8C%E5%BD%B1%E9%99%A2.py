# -*- coding: utf-8 -*-
# 金牌影院 (lwdys.com) - T4 py 源
# 检修说明: 就地保留原脚本的站点路由与签名 API 逻辑, 转 T4 契约并修缺陷:
#   - 去 f-string / 顶层裸 requests / base.spider 裸导入自遮蔽, 全部双回退
#   - homeContent 补 list(热门搜索), 补导航隐藏分类 88 短剧
#   - 筛选走标准 T4 filters(类型/剧情/地区/年份/语言/排序), 不做文件夹
#     (2026-10-24 按用户规范由筛选文件夹改回 filters, 选项仍为站点筛选栏实测值)
#   - 列表页改解析 Next.js flight 数据(原正则截断坏 JSON), 带真实 pagecount
#   - 详情演员可点击标签, 简介带分类标签, 分集按 1900 字节预算分线防截断
#   - playerContent 删除 error_url 假地址兜底, 取不到真链返空; 清晰度选
#     免登录档中最高一档(1080/720 标 needLogin), 全需登录时取最高档

import re
import json
import time
import gzip
import zlib
import hashlib

try:
    import requests as _requests
except Exception:
    _requests = None

try:
    import urllib.request as _urlreq
    from urllib.parse import quote as _uquote
except ImportError:
    import urllib2 as _urlreq
    from urllib import quote as _uquote

try:
    from io import BytesIO as _BytesIO
except ImportError:
    from StringIO import StringIO as _BytesIO

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        from t4.base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            class _BaseSpider(object):
                def __init__(self, *a, **kw):
                    pass

                def getProxyUrl(self):
                    return ''

try:
    _STR = basestring
except NameError:
    _STR = str
try:
    _UNI = unicode
except NameError:
    _UNI = str

_BASE = 'https://www.lwdys.com'
_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
_KEY = 'cb808529bae6b6be45ecfab29a4889bc'
_LINE_NAME = u'老僧酿酒'

_CATS = [
    ('1', u'电影'),
    ('2', u'电视剧'),
    ('3', u'综艺'),
    ('4', u'动漫'),
    ('88', u'短剧'),
]

# 排序保留 filters 不作分类 (原脚本各分类的排序项)
_SORTS = {
    '1': [(u'上映时间', '/sortType/1/sortOrder/0'),
          (u'人气高低', '/sortType/3/sortOrder/0'),
          (u'评分高低', '/sortType/4/sortOrder/0')],
    '2': [(u'最近更新', '/sortType/1/sortOrder/0'),
          (u'添加时间', '/sortType/2/sortOrder/0'),
          (u'人气高低', '/sortType/3/sortOrder/0'),
          (u'评分高低', '/sortType/4/sortOrder/0')],
    '3': [(u'最近更新', '/sortType/1/sortOrder/0'),
          (u'添加时间', '/sortType/2/sortOrder/0'),
          (u'人气高低', '/sortType/3/sortOrder/0'),
          (u'评分高低', '/sortType/4/sortOrder/0')],
    '4': [(u'最近更新', '/sortType/1/sortOrder/0'),
          (u'添加时间', '/sortType/2/sortOrder/0'),
          (u'人气高低', '/sortType/3/sortOrder/0'),
          (u'评分高低', '/sortType/4/sortOrder/0')],
    '88': [(u'最近更新', '/sortType/1/sortOrder/0'),
           (u'添加时间', '/sortType/2/sortOrder/0'),
           (u'人气高低', '/sortType/3/sortOrder/0'),
           (u'评分高低', '/sortType/4/sortOrder/0')],
}

_DIM_NAMES = {'type': u'类型', 'class': u'剧情', 'area': u'地区',
              'year': u'年份', 'lang': u'语言'}
_DIM_ORDER = ('type', 'class', 'area', 'year', 'lang')

# 筛选选项表: 2026-10-24 实测各分类筛选栏渲染值 (紧凑 JSON, 运行时解析)
# 结构: {分类id: {维度key: [[选项名, URL片段], ...]}}; 片段即 filters 的 v,
# categoryContent 按 _DIM_ORDER 顺序拼回 /vod/show/id/... URL (与原文件夹版同一构造)
_OPTS_JSON = (
    "{\"1\":{\"class\":[[\"喜剧\",\"/class/喜剧\"],[\"动作\",\"/class/动作\"],[\"爱情\",\"/class/爱情\"],[\"科幻\",\"/class/科幻\"],[\"悬疑\",\"/class/悬疑\"],[\"奇幻\",\"/class/奇幻\"],[\"恐怖\",\"/class/恐怖\"],[\"剧情\",\"/class/剧情\"],[\"犯罪\",\"/class/犯罪\"],[\"动画\",\"/class/动画\"],[\"惊悚\",\"/class/惊悚\"],[\"战争\",\"/class/战争\"],[\"冒险\",\"/class/冒险\"],[\"灾难\",\"/class/灾难\"],[\"伦理\",\"/class/伦理\"],[\"其他\",\"/class/其他\"]],\"area\":[[\"中国大陆\",\"/area/中国大陆\"],[\"中国香港\",\"/area/中国香港\"],[\"中国台湾\",\"/area/中国台湾\"],[\"美国\",\"/area/美国\"],[\"日本\",\"/area/日本\"],[\"韩国\",\"/area/韩国\"],[\"印度\",\"/area/印度\"],[\"泰国\",\"/area/泰国\"],[\"英国\",\"/area/英国\"],[\"法国\",\"/area/法国\"],[\"其他\",\"/area/其他\"]],\"year\":[[\"2026\",\"/year/2026\"],[\"2025\",\"/year/2025\"],[\"2024\",\"/year/2024\"],[\"2023\",\"/year/2023\"],[\"2022\",\"/year/2022\"],[\"2021\",\"/year/2021\"],[\"2020\",\"/year/2020\"],[\"2019\",\"/year/2019\"],[\"2018\",\"/year/2018\"],[\"2017\",\"/year/2017\"],[\"2016\",\"/year/2016\"],[\"2015\",\"/year/2015\"],[\"2014\",\"/year/2014\"],[\"2013\",\"/year/2013\"],[\"2012\",\"/year/2012\"],[\"2011\",\"/year/2011\"],[\"2010\",\"/year/2010\"],[\"2009~2000\",\"/year/2009~2000\"]],\"lang\":[[\"国语\",\"/lang/国语\"],[\"英语\",\"/lang/英语\"],[\"粤语\",\"/lang/粤语\"],[\"韩语\",\"/lang/韩语\"],[\"日语\",\"/lang/日语\"],[\"其他\",\"/lang/其他\"]]},\"2\":{\"type\":[[\"国产剧\",\"/type/14\"],[\"欧美剧\",\"/type/15\"],[\"港台剧\",\"/type/16\"],[\"日韩剧\",\"/type/62\"],[\"其他剧\",\"/type/68\"]],\"class\":[[\"古装\",\"/cl"
    "ass/古装\"],[\"战争\",\"/class/战争\"],[\"喜剧\",\"/class/喜剧\"],[\"家庭\",\"/class/家庭\"],[\"犯罪\",\"/class/犯罪\"],[\"动作\",\"/class/动作\"],[\"奇幻\",\"/class/奇幻\"],[\"剧情\",\"/class/剧情\"],[\"历史\",\"/class/历史\"],[\"短片\",\"/class/短片\"],[\"其他\",\"/class/其他\"]],\"area\":[[\"中国大陆\",\"/area/中国大陆\"],[\"中国香港\",\"/area/中国香港\"],[\"中国台湾\",\"/area/中国台湾\"],[\"日本\",\"/area/日本\"],[\"韩国\",\"/area/韩国\"],[\"美国\",\"/area/美国\"],[\"泰国\",\"/area/泰国\"],[\"其他\",\"/area/其他\"]],\"year\":[[\"2026\",\"/year/2026\"],[\"2025\",\"/year/2025\"],[\"2024\",\"/year/2024\"],[\"2023\",\"/year/2023\"],[\"2022\",\"/year/2022\"],[\"2021\",\"/year/2021\"],[\"2020\",\"/year/2020\"],[\"2019\",\"/year/2019\"],[\"2018\",\"/year/2018\"],[\"2017\",\"/year/2017\"],[\"2016\",\"/year/2016\"],[\"2015\",\"/year/2015\"],[\"2014\",\"/year/2014\"],[\"2013\",\"/year/2013\"],[\"2012\",\"/year/2012\"],[\"2011\",\"/year/2011\"],[\"2010\",\"/year/2010\"]],\"lang\":[[\"国语\",\"/lang/国语\"],[\"英语\",\"/lang/英语\"],[\"粤语\",\"/lang/粤语\"],[\"韩语\",\"/lang/韩语\"],[\"日语\",\"/lang/日语\"],[\"泰语\",\"/lang/泰语\"],[\"其他\",\"/lang/其他\"]]},\"3\":{\"type\":[[\"国产综艺\",\"/type/69\"],[\"港台综艺\",\"/type/70\"],[\"日韩综艺\",\"/type/72\"],[\"欧美综艺\",\"/type/73\"]],\"class\":[[\"真人秀\",\"/class/真人秀\"],[\"音乐\",\"/class/音乐\"],[\"脱口秀\",\"/class/脱口秀\"]],\"area\":[[\"中国大陆\",\"/area/中国大陆\"],[\"中国香港\",\"/area/中国香港\"],[\"中国台湾\",\"/area/中国台湾\"],[\"日本\",\"/area/日本\"],[\"韩国\",\"/area/韩国\"],[\"美国\",\"/area/美国\"],[\"其他\",\"/area/其他\"]],\"yea"
    "r\":[[\"2026\",\"/year/2026\"],[\"2025\",\"/year/2025\"],[\"2024\",\"/year/2024\"],[\"2023\",\"/year/2023\"],[\"2022\",\"/year/2022\"],[\"2021\",\"/year/2021\"],[\"2020\",\"/year/2020\"]],\"lang\":[[\"国语\",\"/lang/国语\"],[\"英语\",\"/lang/英语\"],[\"粤语\",\"/lang/粤语\"],[\"韩语\",\"/lang/韩语\"],[\"日语\",\"/lang/日语\"],[\"其他\",\"/lang/其他\"]]},\"4\":{\"type\":[[\"国产动漫\",\"/type/75\"],[\"日韩动漫\",\"/type/76\"],[\"欧美动漫\",\"/type/77\"]],\"class\":[[\"喜剧\",\"/class/喜剧\"],[\"科幻\",\"/class/科幻\"],[\"热血\",\"/class/热血\"],[\"冒险\",\"/class/冒险\"],[\"动作\",\"/class/动作\"],[\"运动\",\"/class/运动\"],[\"战争\",\"/class/战争\"],[\"动画\",\"/class/动画\"]],\"area\":[[\"中国大陆\",\"/area/中国大陆\"],[\"日本\",\"/area/日本\"],[\"美国\",\"/area/美国\"],[\"其他\",\"/area/其他\"]],\"year\":[[\"2026\",\"/year/2026\"],[\"2025\",\"/year/2025\"],[\"2024\",\"/year/2024\"],[\"2023\",\"/year/2023\"],[\"2022\",\"/year/2022\"],[\"2021\",\"/year/2021\"],[\"2020\",\"/year/2020\"],[\"2019\",\"/year/2019\"],[\"2018\",\"/year/2018\"],[\"2017\",\"/year/2017\"],[\"2016\",\"/year/2016\"],[\"2015\",\"/year/2015\"],[\"2014\",\"/year/2014\"],[\"2013\",\"/year/2013\"],[\"2012\",\"/year/2012\"],[\"2011\",\"/year/2011\"],[\"2010\",\"/year/2010\"]],\"lang\":[[\"国语\",\"/lang/国语\"],[\"英语\",\"/lang/英语\"],[\"日语\",\"/lang/日语\"],[\"其他\",\"/lang/其他\"]]},\"88\":{\"type\":[[\"喜剧\",\"/type/100\"],[\"奇幻\",\"/type/99\"],[\"惊悚\",\"/type/98\"],[\"悬疑\",\"/type/97\"],[\"古装\",\"/type/96\"],[\"剧情\",\"/type/94\"],[\"爱情\",\"/type/9"
    "5\"]],\"class\":[[\"逆袭\",\"/class/逆袭\"],[\"甜宠\",\"/class/甜宠\"],[\"虐恋\",\"/class/虐恋\"],[\"穿越\",\"/class/穿越\"],[\"重生\",\"/class/重生\"],[\"剧情\",\"/class/剧情\"],[\"科幻\",\"/class/科幻\"],[\"武侠\",\"/class/武侠\"],[\"爱情\",\"/class/爱情\"],[\"动作\",\"/class/动作\"],[\"战争\",\"/class/战争\"],[\"冒险\",\"/class/冒险\"],[\"其他\",\"/class/其他\"]],\"year\":[[\"2026\",\"/year/2026\"],[\"2025\",\"/year/2025\"],[\"2024\",\"/year/2024\"],[\"2023\",\"/year/2023\"],[\"2022\",\"/year/2022\"],[\"2021\",\"/year/2021\"],[\"2020\",\"/year/2020\"],[\"更早\",\"/year/更早\"]]}}"
)

try:
    _OPTS = json.loads(_OPTS_JSON)
except Exception:
    _OPTS = {}


def _txt(x):
    if x is None:
        return u''
    if isinstance(x, _STR):
        if isinstance(x, _UNI):
            return x
        try:
            return x.decode('utf-8', 'ignore')
        except Exception:
            return _UNI(x)
    return _UNI(x)


def _unesc(s):
    if not isinstance(s, _STR):
        return _txt(s)
    try:
        return json.loads(u'"' + s + u'"')
    except Exception:
        return s.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')


def _q_url(url):
    try:
        return _uquote(url.encode('utf-8'), safe=':/?&=%#@!$()*+,;-._~[]')
    except Exception:
        return url


def _decompress(data, enc):
    try:
        if enc and 'gzip' in enc:
            return gzip.GzipFile(fileobj=_BytesIO(data)).read()
        if enc and 'deflate' in enc:
            try:
                return zlib.decompress(data)
            except Exception:
                return zlib.decompress(data, -15)
    except Exception:
        pass
    return data


def _fetch(url, headers=None, timeout=(8, 12)):
    h = {'User-Agent': _UA}
    if headers:
        h.update(headers)
    if _requests is not None:
        r = _requests.get(url, headers=h, timeout=timeout)
        r.encoding = 'utf-8'
        return r.text
    req = _urlreq.Request(url, headers=h)
    to = timeout[1] if isinstance(timeout, tuple) else timeout
    resp = _urlreq.urlopen(req, timeout=to)
    data = resp.read()
    enc = ''
    try:
        enc = resp.headers.get('Content-Encoding', '') or ''
    except Exception:
        enc = ''
    data = _decompress(data, enc.lower())
    try:
        return data.decode('utf-8', 'ignore')
    except Exception:
        return _txt(data)


def _sign_headers(raw):
    t = str(int(time.time() * 1000))
    data = raw.replace('{t}', t)
    md5 = hashlib.md5(data.encode('utf-8')).hexdigest()
    sha1 = hashlib.sha1(md5.encode('utf-8')).hexdigest()
    return {'User-Agent': _UA, 'Referer': _BASE, 't': t, 'sign': sha1}


def _api_json(path, raw):
    try:
        txt = _fetch(_BASE + path, headers=_sign_headers(raw), timeout=(8, 12))
    except Exception:
        return {}
    if not txt:
        return {}
    try:
        j = json.loads(txt)
    except Exception:
        return {}
    return j if isinstance(j, dict) else {}


def _card(i):
    remarks = i.get('vodVersion') if i.get('typeId1') == 1 else i.get('vodRemarks')
    if not remarks:
        remarks = i.get('vodRemarks') or i.get('vodVersion') or u''
    return {
        'vod_id': _txt(i.get('vodId')),
        'vod_name': _txt(i.get('vodName')),
        'vod_pic': _txt(i.get('vodPic')),
        'vod_remarks': _txt(remarks),
    }


_PUSH_MARK = 'self.__next_f.push([1,"'
_ID_RE = re.compile(r'\\"vodId\\":(\d+)')
_TOTALPAGE_RE = re.compile(r'\\"totalPage\\":(\d+)')
_TOTALCOUNT_RE = re.compile(r'\\"totalCount\\":(\d+)')


def _scan_str_end(s, start):
    # find the closing quote of a JSON string starting at start
    k = start
    n = len(s)
    while k < n:
        q = s.find('"', k)
        if q < 0:
            return -1
        bs = 0
        p = q - 1
        while p >= start and s[p] == '\\':
            bs += 1
            p -= 1
        if bs % 2 == 0:
            return q
        k = q + 1
    return -1


def _flight_text(html):
    # manual scan of Next.js flight chunks (regex alternation over the
    # whole page stack-overflows the Jython/Java regex engine)
    chunks = []
    pos = 0
    n = len(html)
    mlen = len(_PUSH_MARK)
    while pos < n:
        i = html.find(_PUSH_MARK, pos)
        if i < 0:
            break
        j = i + mlen
        q = _scan_str_end(html, j)
        if q < 0:
            break
        try:
            chunks.append(json.loads(u'"' + html[j:q] + u'"'))
        except Exception:
            pass
        pos = q + 1
    return u''.join([c for c in chunks if isinstance(c, _STR)])


def _esc_field(win, key):
    w = win.replace('\\"', '"')
    m = re.search(r'"' + key + r'":(\d+)', w)
    if m:
        return int(m.group(1))
    m = re.search(r'"' + key + r'":"([^"]*)"', w)
    if m:
        return m.group(1).replace('\\n', ' ')
    return None


def _scan_obj(s, start):
    depth = 0
    in_str = False
    esc = False
    i = start
    n = len(s)
    while i < n:
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    return s[start:i + 1]
        i += 1
    return None


def _parse_show(html):
    flight = _flight_text(html)
    data = None
    idx = flight.find(u'"videoList":')
    if idx >= 0:
        seg = flight[idx:]
        j = seg.find(u'"data":')
        if j >= 0:
            k = seg.find(u'{', j)
            if k >= 0:
                obj = _scan_obj(seg, k)
                if obj:
                    try:
                        data = json.loads(obj)
                    except Exception:
                        data = None
    if isinstance(data, dict) and isinstance(data.get('list'), list):
        return data
    return _parse_show_fallback(html)


def _parse_show_fallback(html):
    items = []
    hits = [m for m in _ID_RE.finditer(html)]
    for idx in range(len(hits)):
        m = hits[idx]
        end = hits[idx + 1].start() if idx + 1 < len(hits) else m.start() + 4000
        win = html[m.start():end]
        try:
            items.append({
                'vodId': int(m.group(1)),
                'typeId1': _esc_field(win, 'typeId1'),
                'vodName': _esc_field(win, 'vodName') or u'',
                'vodPic': _esc_field(win, 'vodPic') or u'',
                'vodVersion': _esc_field(win, 'vodVersion') or u'',
                'vodRemarks': _esc_field(win, 'vodRemarks') or u'',
            })
        except Exception:
            pass
    tp = _TOTALPAGE_RE.search(html)
    tc = _TOTALCOUNT_RE.search(html)
    return {
        'list': items,
        'totalPage': int(tp.group(1)) if tp else None,
        'totalCount': int(tc.group(1)) if tc else None,
    }


def _cr_tag(name):
    esc = name.replace('\\', '\\\\').replace('"', '\\"')
    return u'[a=cr:{"name":"' + esc + u'"}/]' + name + u'[/a]'


def _chunk_lines(name, entries):
    if not entries:
        return name, u''
    lines = []
    cur = []
    cur_bytes = 0
    for e in entries:
        b = len(e.encode('utf-8')) + 1
        if cur and cur_bytes + b > 1900:
            lines.append(u'#'.join(cur))
            cur = [e]
            cur_bytes = b
        else:
            cur.append(e)
            cur_bytes += b
    if cur:
        lines.append(u'#'.join(cur))
    return u'$$$'.join([name] * len(lines)), u'$$$'.join(lines)


def _sort_filters(cid):
    vals = [{'n': u'默认', 'v': ''}]
    for name, frag in _SORTS.get(cid, []):
        vals.append({'n': name, 'v': frag})
    return [{'key': 'by', 'name': u'排序', 'value': vals}]


def _cat_filters(cid):
    # 标准 T4 filters: 维度 key 即 _DIM_ORDER 中的维度名, v 为站点 URL 片段;
    # 每维度首项 '' 表示不限 (对应原文件夹版的「全部」)
    out = []
    dims = _OPTS.get(cid) or {}
    for dim in _DIM_ORDER:
        opts = dims.get(dim) or []
        if not opts:
            continue
        name = _DIM_NAMES.get(dim, dim)
        if cid == '1' and dim == 'class':
            name = u'类型'
        vals = [{'n': u'全部', 'v': ''}]
        for n, frag in opts:
            vals.append({'n': _txt(n), 'v': _txt(frag)})
        out.append({'key': dim, 'name': name, 'value': vals})
    out.extend(_sort_filters(cid))
    return out


class Spider(_BaseSpider):
    def getName(self):
        return u'金牌影院'

    def init(self, extend=None):
        self._ensure_state()
        return ''

    def _ensure_state(self):
        if not getattr(self, 'home_url', None):
            self.home_url = _BASE
        if not getattr(self, 'ua', None):
            self.ua = _UA

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        if not url:
            return False
        u = _txt(url).split('?')[0].lower()
        return u.endswith('.m3u8') or u.endswith('.mp4') or u.endswith('.flv')

    def manualVideoCheck(self):
        return 0

    def _hot_list(self):
        j = _api_json('/api/mw-movie/anonymous/home/hotSearch',
                      'key=' + _KEY + '&t={t}')
        data = j.get('data')
        out = []
        if isinstance(data, list):
            for i in data:
                if isinstance(i, dict):
                    out.append(_card(i))
        return out

    def homeContent(self, filter):
        self._ensure_state()
        classes = []
        filters = {}
        for cid, name in _CATS:
            classes.append({'type_id': cid, 'type_name': name})
            filters[cid] = _cat_filters(cid)
        try:
            lst = self._hot_list()
        except Exception:
            lst = []
        return {'class': classes, 'filters': filters, 'list': lst}

    def homeVideoContent(self):
        self._ensure_state()
        try:
            return {'list': self._hot_list()}
        except Exception:
            return {'list': []}

    def categoryContent(self, cid, page, filter, ext):
        self._ensure_state()
        try:
            page = int(page)
        except Exception:
            page = 1
        cid = _txt(cid)
        sel = {}
        if isinstance(ext, dict):
            for k, v in ext.items():
                sel[_txt(k)] = _txt(v)
        base = cid
        if '@' in cid:
            # 兼容旧文件夹版缓存的 cid@片段 id: 片段还原成对应维度的筛选
            base, frag = cid.split('@', 1)
            if frag:
                dims = _OPTS.get(base) or {}
                for dim in _DIM_ORDER:
                    for _n, f in (dims.get(dim) or []):
                        if f == frag:
                            sel[dim] = frag
        # 按维度顺序拼筛选片段 + 排序片段, 与原文件夹版同一 URL 构造
        frag = ''
        for dim in _DIM_ORDER:
            v = sel.get(dim) or ''
            if v:
                frag += v
        sortfrag = sel.get('by') or ''
        path = '/vod/show/id/' + base + frag + sortfrag + '/page/' + str(page)
        try:
            html = _fetch(_BASE + _q_url(path),
                          headers={'Referer': _BASE + '/'}, timeout=(8, 15))
        except Exception:
            html = ''
        if not html:
            return {'list': [], 'page': page, 'pagecount': page, 'limit': 48, 'total': 0}
        data = _parse_show(html)
        items = []
        lst = data.get('list') if isinstance(data, dict) else None
        if isinstance(lst, list):
            for i in lst:
                if isinstance(i, dict):
                    items.append(_card(i))
        try:
            total_page = int(data.get('totalPage'))
        except Exception:
            total_page = page if len(items) < 48 else page + 1
        try:
            total = int(data.get('totalCount'))
        except Exception:
            total = len(items)
        return {'list': items, 'page': page, 'pagecount': total_page,
                'limit': 48, 'total': total}

    def detailContent(self, did):
        self._ensure_state()
        ids = did[0] if isinstance(did, (list, tuple)) else did
        vid = _txt(ids)
        j = _api_json('/api/mw-movie/anonymous/video/detail?id=' + vid,
                      'id=' + vid + '&key=' + _KEY + '&t={t}')
        data = j.get('data')
        if not isinstance(data, dict):
            return {'list': []}
        entries = []
        eps = data.get('episodeList')
        if isinstance(eps, list):
            for e in eps:
                if not isinstance(e, dict):
                    continue
                name = _txt(e.get('name'))
                if name.isdigit():
                    name = u'第' + name + u'集'
                entries.append(name + u'$' + vid + u'/' + _txt(e.get('nid')))
        froms, urls = _chunk_lines(_LINE_NAME, entries)
        actors = []
        for p in re.split(r'[,、/]', _txt(data.get('vodActor'))):
            p = p.strip()
            if p:
                actors.append(_cr_tag(p))
        tags = []
        for p in re.split(r'[,、]', _txt(data.get('vodClass'))):
            p = p.strip()
            if p:
                tags.append(_cr_tag(p))
        body = _txt(data.get('vodContent')).strip()
        if tags and body:
            content = u' '.join(tags) + u'\n' + body
        elif tags:
            content = u' '.join(tags)
        else:
            content = body
        vod = {
            'vod_id': vid,
            'vod_name': _txt(data.get('vodName')),
            'vod_pic': _txt(data.get('vodPic')),
            'type_name': _txt(data.get('typeName')),
            'vod_year': _txt(data.get('vodYear')),
            'vod_area': _txt(data.get('vodArea')),
            'vod_lang': _txt(data.get('vodLang')),
            'vod_remarks': _txt(data.get('vodRemarks')),
            'vod_actor': u'  '.join(actors),
            'vod_director': _txt(data.get('vodDirector')),
            'vod_content': content,
            'vod_play_from': froms,
            'vod_play_url': urls,
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, page='1'):
        self._ensure_state()
        try:
            page = int(page)
        except Exception:
            page = 1
        kw = _txt(key)
        raw = ('keyword=' + kw + '&pageNum=' + str(page) +
               '&pageSize=12&key=' + _KEY + '&t={t}')
        path = ('/api/mw-movie/anonymous/video/searchByWord?keyword=' +
                _uquote(kw.encode('utf-8'), safe='') +
                '&pageNum=' + str(page) + '&pageSize=12')
        j = _api_json(path, raw)
        data = j.get('data')
        res = data.get('result') if isinstance(data, dict) else None
        items = []
        total_page = page
        total = 0
        if isinstance(res, dict):
            lst = res.get('list')
            if isinstance(lst, list):
                for i in lst:
                    if isinstance(i, dict):
                        items.append(_card(i))
            try:
                total_page = int(res.get('totalPage'))
            except Exception:
                total_page = page
            try:
                total = int(res.get('totalCount'))
            except Exception:
                total = len(items)
        return {'list': items, 'page': page, 'pagecount': total_page,
                'limit': 12, 'total': total}

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_state()
        out = {'parse': 0, 'jx': 0, 'url': u'',
               'header': {'User-Agent': _UA, 'Referer': _BASE + '/'}}
        parts = _txt(id).split('/')
        if len(parts) < 2:
            return out
        vid, nid = parts[0], parts[1]
        raw = 'id=' + vid + '&nid=' + nid + '&key=' + _KEY + '&t={t}'
        j = _api_json('/api/mw-movie/anonymous/v2/video/episode/url?id=' +
                      vid + '&nid=' + nid, raw)
        data = j.get('data')
        lst = data.get('list') if isinstance(data, dict) else None
        if isinstance(lst, list) and lst:
            best = None
            best_res = -1
            first = None
            for it in lst:
                if not isinstance(it, dict):
                    continue
                u = _txt(it.get('url'))
                if not u:
                    continue
                if first is None:
                    first = u
                if not it.get('needLogin'):
                    try:
                        r = int(it.get('resolution') or 0)
                    except Exception:
                        r = 0
                    if r > best_res:
                        best_res = r
                        best = u
            out['url'] = best or first or u''
        return out

    def localProxy(self, param):
        pass

    def destroy(self):
        return '正在Destroy'
