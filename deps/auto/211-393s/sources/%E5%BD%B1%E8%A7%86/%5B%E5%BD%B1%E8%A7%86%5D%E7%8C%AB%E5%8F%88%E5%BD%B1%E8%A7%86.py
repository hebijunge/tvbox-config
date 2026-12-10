# -*- coding: utf-8 -*-
# 猫又影视 (www.imaoyou.net) —— TVBox / 影视仓 / OK影视 通用 py 爬虫
# 播放优化: 直链直出 + 暴风 from 兜底 + m3u8 广告预清洗 + 结果缓存

import re
import sys
import json
import time
import base64
import urllib.parse
import html as html_lib

import requests
import urllib3
from lxml import etree

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        def fetch(self, url, headers=None, timeout=20, verify=False, cookies=None):
            s = requests.Session()
            s.trust_env = False
            return s.get(url, headers=headers, timeout=timeout,
                         verify=verify, cookies=cookies)

        def post(self, url, headers=None, data=None, timeout=20, verify=False, cookies=None):
            s = requests.Session()
            s.trust_env = False
            return s.post(url, headers=headers, data=data, timeout=timeout,
                          verify=verify, cookies=cookies)


SITE = 'https://www.imaoyou.net'

CATEGORIES = [
    ("1", "电影"), ("2", "电视剧"), ("3", "综艺"),
    ("4", "动漫"), ("5", "短剧"),
]

SEG_INDEX = {
    'area': 1, 'by': 2, 'class': 3, 'lang': 4, 'letter': 5,
    'plot': 6, 'state': 7, 'page': 8, 'tag': 9, 'version': 10, 'year': 11,
}
SEG_COUNT = 12
SEARCH_SEG_COUNT = 14
SEARCH_PAGE_INDEX = 10
PAGE_SIZE = 48


def _years(a, b):
    v = [{"n": "全部", "v": ""}]
    v += [{"n": str(y), "v": str(y)} for y in range(a, b - 1, -1)]
    return v


_LETTERS = [{"n": "全部", "v": ""}] + \
           [{"n": c, "v": c} for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]

_AREAS = [{"n": "全部", "v": ""}] + [
    {"n": x, "v": x} for x in
    ["中国大陆", "中国香港", "中国台湾", "美国", "韩国", "日本", "泰国",
     "印度", "英国", "法国", "德国", "意大利", "西班牙", "俄罗斯",
     "加拿大", "澳大利亚", "新加坡", "马来西亚", "其他"]
]

_LANGS = [{"n": "全部", "v": ""}] + [
    {"n": x, "v": x} for x in
    ["国语", "粤语", "英语", "韩语", "日语", "泰语", "法语", "德语",
     "俄语", "印度语", "其它"]
]

_BY = [
    {"n": "最新", "v": "time"},
    {"n": "人气", "v": "hits"},
    {"n": "豆瓣评分", "v": "douban_score"},
]

FILTERS = {
    "1": [
        {"key": "tid", "name": "类型", "value": [
            {"n": "全部", "v": "1"},
            {"n": "动作片", "v": "6"}, {"n": "喜剧片", "v": "7"},
            {"n": "科幻片", "v": "8"}, {"n": "爱情片", "v": "9"},
            {"n": "恐怖片", "v": "10"}, {"n": "剧情片", "v": "11"},
            {"n": "战争片", "v": "12"}, {"n": "动画片", "v": "20"},
            {"n": "犯罪片", "v": "21"}, {"n": "奇幻片", "v": "22"},
            {"n": "悬疑片", "v": "23"}, {"n": "纪录片", "v": "24"},
            {"n": "经典片", "v": "44"}, {"n": "邵氏电影", "v": "25"},
        ]},
        {"key": "area", "name": "地区", "value": _AREAS},
        {"key": "year", "name": "年份", "value": _years(2026, 1990)},
        {"key": "lang", "name": "语言", "value": _LANGS},
        {"key": "letter", "name": "字母", "value": _LETTERS},
        {"key": "by", "name": "排序", "value": _BY},
    ],
    "2": [
        {"key": "tid", "name": "类型", "value": [
            {"n": "全部", "v": "2"},
            {"n": "国产剧", "v": "13"}, {"n": "韩剧", "v": "14"},
            {"n": "美剧", "v": "15"}, {"n": "日剧", "v": "16"},
            {"n": "港剧", "v": "26"}, {"n": "台剧", "v": "27"},
            {"n": "泰剧", "v": "28"}, {"n": "海外剧", "v": "29"},
        ]},
        {"key": "area", "name": "地区", "value": _AREAS},
        {"key": "year", "name": "年份", "value": _years(2026, 1990)},
        {"key": "lang", "name": "语言", "value": _LANGS},
        {"key": "letter", "name": "字母", "value": _LETTERS},
        {"key": "by", "name": "排序", "value": _BY},
    ],
    "3": [
        {"key": "tid", "name": "类型", "value": [
            {"n": "全部", "v": "3"},
            {"n": "大陆综艺", "v": "30"}, {"n": "日韩综艺", "v": "31"},
            {"n": "港台综艺", "v": "32"}, {"n": "欧美综艺", "v": "33"},
        ]},
        {"key": "area", "name": "地区", "value": _AREAS},
        {"key": "year", "name": "年份", "value": _years(2026, 2010)},
        {"key": "lang", "name": "语言", "value": _LANGS},
        {"key": "letter", "name": "字母", "value": _LETTERS},
        {"key": "by", "name": "排序", "value": _BY},
    ],
    "4": [
        {"key": "tid", "name": "类型", "value": [
            {"n": "全部", "v": "4"},
            {"n": "国产动漫", "v": "34"}, {"n": "日韩动漫", "v": "35"},
            {"n": "欧美动漫", "v": "36"}, {"n": "港台动漫", "v": "37"},
            {"n": "海外动漫", "v": "38"},
        ]},
        {"key": "area", "name": "地区", "value": _AREAS},
        {"key": "year", "name": "年份", "value": _years(2026, 2000)},
        {"key": "lang", "name": "语言", "value": _LANGS},
        {"key": "letter", "name": "字母", "value": _LETTERS},
        {"key": "by", "name": "排序", "value": _BY},
    ],
    "5": [
        {"key": "tid", "name": "类型", "value": [
            {"n": "全部", "v": "5"},
            {"n": "年代穿越", "v": "17"}, {"n": "现代都市", "v": "18"},
            {"n": "古装仙侠", "v": "39"}, {"n": "女频恋爱", "v": "40"},
            {"n": "反转爽剧", "v": "41"}, {"n": "脑洞悬疑", "v": "42"},
            {"n": "擦边短剧", "v": "43"},
        ]},
        {"key": "area", "name": "地区", "value": _AREAS},
        {"key": "year", "name": "年份", "value": _years(2026, 2023)},
        {"key": "lang", "name": "语言", "value": _LANGS},
        {"key": "letter", "name": "字母", "value": _LETTERS},
        {"key": "by", "name": "排序", "value": _BY},
    ],
}

PARSE_FLAGS = {'NSHD', 'NSYS', 'bilibili', 'qq', 'youku', 'qiyi', 'mgtv', 'rrmj'}


class Spider(BaseSpider):

    _VIDEO_RE = re.compile(r'\.(m3u8|mp4|flv|ts|mkv|avi|mov|wmv)(\?|#|$)', re.I)

    _PARSE_HOSTS = re.compile(
        r'(iqiyi|qiyi\.com|v\.qq\.com|youku|mgtv|bilibili|b23\.tv|'
        r'le\.com|pptv|sohu|tudou|1905\.com|wasu\.cn|funshion)',
        re.I
    )

    _DIRECT_HINTS = re.compile(
        r'(bfzy|bfzyapi|fengbao|bf\.|/bf/|/play/|/hls/|m3u8|playlist)',
        re.I
    )

    # 广告分片 URL 特征
    _AD_RE = re.compile(
        r'(/ad[sx]?/|/adv/|/gg/|guanggao|/qian/|/pre[-_]?roll|'
        r'/promo/|/sponsor/|advert|/ads_|/advertise)',
        re.I
    )

    _BF_FLAGS = ('bf', 'bfzy', 'bfzyapi', 'fengbao')

    # ---------------------------------------------------------------- 基础
    def getName(self):
        return "猫又影视"

    def init(self, extend=""):
        self._last = {}
        self.debug = False
        self._play_cache = {}
        self._play_cache_max = 128
        self._play_cache_ttl = 300
        try:
            if extend:
                if isinstance(extend, str):
                    extend = json.loads(extend) if extend.strip().startswith('{') else {}
                if isinstance(extend, dict):
                    self.debug = bool(extend.get('debug'))
        except Exception:
            pass
        return {}

    def isVideoFormat(self, url):
        return bool(self._VIDEO_RE.search(url or ''))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return {}

    # ============================================================
    #   localProxy: 图片代理 + m3u8 广告清洗
    # ============================================================
    def localProxy(self, param):
        param = param or {}
        url = param.get('url', '')
        typ = (param.get('type') or '').lower()
        if not url:
            return [404, 'text/plain', b'']

        try:
            # 拉取
            headers = {
                'User-Agent': self.header()['User-Agent'],
                'Referer': SITE + '/',
            }
            # 非图片走原始请求头
            if typ != 'img':
                headers['Accept'] = '*/*'
            r = self.fetch(url, headers=headers, timeout=20, verify=False)
            status = getattr(r, 'status_code', 200)
            content = getattr(r, 'content', b'') or b''

            # ---- m3u8 清洗 ----
            is_m3u8 = (typ == 'm3u8') or (url.split('?')[0].lower().endswith('.m3u8'))
            if is_m3u8:
                text = content.decode('utf-8', 'ignore')
                if '#EXTM3U' in text:
                    cleaned, cnt = self._clean_m3u8(text, url)
                    if cnt > 0:
                        self._log('m3u8 cleaned removed=%d url=%s' % (cnt, url))
                    return [200, 'application/vnd.apple.mpegurl',
                            cleaned.encode('utf-8')]
                return [200, 'text/plain', content]

            # ---- 图片 / ts / key 原样返回 ----
            ct = r.headers.get('Content-Type', 'application/octet-stream')
            return [status, ct, content]
        except Exception as e:
            self._log('localProxy err', e)
            return [500, 'text/plain', b'']

    def header(self):
        return {
            'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                           '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': SITE + '/',
        }

    # ---------------------------------------------------------------- 通用工具
    def _log(self, *a):
        if getattr(self, 'debug', False):
            try:
                print('[猫又影视]', *a)
            except Exception:
                pass

    def _throttle(self, key, gap=1.0):
        if not hasattr(self, '_last'):
            self._last = {}
        wait = gap - (time.time() - self._last.get(key, 0))
        if wait > 0:
            time.sleep(wait)
        self._last[key] = time.time()

    @staticmethod
    def _is_limited(html):
        if not html or len(html) < 1500:
            return True
        return ('请不要频繁' in html) or ('mac_msg_jump' in html) or \
               ('系统提示' in html and '搜索' in html and len(html) < 6000)

    def _get_text(self, url, tries=3, key=None, gap=1.0):
        html = ''
        for i in range(tries):
            if key:
                self._throttle(key, gap)
            try:
                r = self.fetch(url, headers=self.header(), timeout=20, verify=False)
                if getattr(r, 'status_code', 200) == 404:
                    return ''
                r.encoding = 'utf-8'
                html = r.text
            except Exception:
                html = ''
            if html and not self._is_limited(html):
                return html
            time.sleep(1.2 + i)
        return html

    def _get(self, url, tries=3, key=None, gap=1.0):
        html = self._get_text(url, tries=tries, key=key, gap=gap)
        if not html:
            return None
        try:
            return etree.HTML(html)
        except Exception:
            return None

    @staticmethod
    def _abs(u):
        if not u:
            return ''
        u = u.strip()
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('http'):
            return u
        if u.startswith('/'):
            return SITE + u
        return SITE + '/' + u

    @staticmethod
    def _txt(node, xp):
        try:
            v = node.xpath(xp)
        except Exception:
            return ''
        if not v:
            return ''
        x = v[0]
        return (x if isinstance(x, str) else ''.join(x.itertext())).strip()

    @staticmethod
    def _bg(style):
        if not style:
            return ''
        m = re.search(r'background-image\s*:\s*url\(\s*[\'"]?([^\'")]+)', style, re.I)
        return m.group(1).strip() if m else ''

    def _pic_of(self, a, li=None):
        def ok(c):
            return c and 'load.gif' not in c and 'loading' not in c and 'blank' not in c
        for getter in (lambda: a.get('data-original'),
                       lambda: a.get('data-src'),
                       lambda: self._bg(a.get('style')),
                       lambda: self._txt(a, './/img/@data-original'),
                       lambda: self._txt(a, './/img/@data-src'),
                       lambda: self._txt(a, './/img/@src')):
            try:
                c = getter() or ''
            except Exception:
                c = ''
            if ok(c):
                return self._abs(c)
        if li is not None:
            for st in li.xpath('.//*[@style]/@style'):
                c = self._bg(st)
                if ok(c):
                    return self._abs(c)
            for xp in ('.//img/@data-original', './/img/@data-src', './/img/@src'):
                c = self._txt(li, xp)
                if ok(c):
                    return self._abs(c)
        return ''

    # ------------------------------------------------------- URL 构造
    def _build_list_url(self, tid, seg):
        parts = [''] * SEG_COUNT
        parts[0] = urllib.parse.quote(str(tid), safe='')
        for k, v in (seg or {}).items():
            if v not in (None, '') and k in SEG_INDEX:
                parts[SEG_INDEX[k]] = urllib.parse.quote(str(v), safe='')
        return '%s/vodshow/%s.html' % (SITE, '-'.join(parts))

    def _build_search_url(self, wd, page):
        parts = [''] * SEARCH_SEG_COUNT
        parts[0] = urllib.parse.quote(str(wd), safe='')
        if page and int(page) > 1:
            parts[SEARCH_PAGE_INDEX] = str(int(page))
        return '%s/vodsearch/%s.html' % (SITE, '-'.join(parts))

    # ------------------------------------------------------- 列表解析
    @staticmethod
    def _vid(href):
        m = re.search(r'/maoyou/(\d+)', href or '')
        return m.group(1) if m else ''

    def _parse_vodlist(self, doc):
        vods = []
        if doc is None:
            return vods
        for li in doc.xpath('//ul[contains(@class,"myui-vodlist")]/li'):
            a = li.xpath('.//a[contains(@class,"myui-vodlist__thumb")]')
            if not a:
                a = li.xpath('.//a[@href and @title]')
            if not a:
                continue
            a = a[0]
            vid = self._vid(a.get('href'))
            if not vid:
                continue
            name = (a.get('title') or '').strip() or self._txt(li, './/h4//a')
            remark = self._txt(li, './/span[contains(@class,"pic-text")]') or \
                     self._txt(li, './/span[contains(@class,"pic-tag")]')
            vods.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._pic_of(a, li),
                'vod_remarks': remark,
            })
        return vods

    def _parse_medialist(self, doc):
        vods = []
        if doc is None:
            return vods
        nodes = doc.xpath('//ul[contains(@class,"myui-vodlist__media")'
                          ' and not(contains(@class,"active"))]/li')
        for li in nodes:
            a = li.xpath('.//a[contains(@href,"/maoyou/")]')
            if not a:
                continue
            a = a[0]
            vid = self._vid(a.get('href'))
            if not vid:
                continue
            name = (a.get('title') or '').strip() or self._txt(li, './/h4//a')
            remark = self._txt(li, './/span[contains(@class,"pic-text")]')
            if not remark:
                notes = [re.sub(r'\s+', ' ', ''.join(p.itertext())).strip()
                         for p in li.xpath('.//p[contains(@class,"text-muted")]')]
                notes = [x for x in notes if x]
                remark = notes[0][:40] if notes else ''
            vods.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._pic_of(a, li),
                'vod_remarks': remark,
            })
        return vods

    @staticmethod
    def _parse_pagecount(doc):
        if doc is None:
            return 1
        txt = ' '.join(x.strip() for x in
                       doc.xpath('//ul[contains(@class,"myui-page")]//text()') if x.strip())
        m = re.search(r'(\d+)\s*/\s*(\d+)', txt)
        if m:
            try:
                return max(1, int(m.group(2)))
            except Exception:
                pass
        pages = []
        for h in doc.xpath('//ul[contains(@class,"myui-page")]//a/@href'):
            u = urllib.parse.unquote(h or '')
            mm = re.search(r'/vodshow/(?:[^-/]*-){8}(\d+)', u)
            if mm:
                pages.append(int(mm.group(1)))
            mm = re.search(r'/vodsearch/(?:[^-/]*-){10}(\d+)', u)
            if mm:
                pages.append(int(mm.group(1)))
            mm = re.search(r'/miao/[a-z]+-(\d+)\.html', u)
            if mm:
                pages.append(int(mm.group(1)))
        return max(pages) if pages else 1

    @staticmethod
    def _dedup(vods):
        seen, out = set(), []
        for v in vods:
            if not v.get('vod_id') or v['vod_id'] in seen:
                continue
            seen.add(v['vod_id'])
            out.append(v)
        return out

    # ---------------------------------------------------------------- 首页
    def homeContent(self, filter=False):
        classes = [{'type_id': t, 'type_name': n} for t, n in CATEGORIES]
        result = {'class': classes, 'filters': FILTERS, 'parse': 0, 'jx': 0}
        try:
            doc = self._get(SITE + '/', key='home')
            result['list'] = self._dedup(self._parse_vodlist(doc))[:60]
        except Exception as e:
            self._log('homeContent err', e)
            result['list'] = []
        return result

    def homeVideoContent(self):
        try:
            doc = self._get(SITE + '/', key='home')
            return {'list': self._dedup(self._parse_vodlist(doc))[:60], 'parse': 0, 'jx': 0}
        except Exception as e:
            self._log('homeVideoContent err', e)
            return {'list': []}

    # ---------------------------------------------------------------- 分类
    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        try:
            page = int(pg) if pg else 1
        except Exception:
            page = 1
        page = max(1, page)

        if isinstance(extend, str):
            try:
                extend = json.loads(extend) if extend.strip().startswith('{') else {}
            except Exception:
                extend = {}
        if not isinstance(extend, dict):
            extend = {}

        real_tid = extend.get('tid') or tid
        seg = {
            'area': extend.get('area', ''),
            'by': extend.get('by', ''),
            'class': extend.get('class', ''),
            'lang': extend.get('lang', ''),
            'letter': extend.get('letter', ''),
            'year': extend.get('year', ''),
        }
        if page > 1:
            seg['page'] = page

        url = self._build_list_url(real_tid, seg)
        doc = self._get(url, key='list')
        vods = self._dedup(self._parse_vodlist(doc))
        pagecount = self._parse_pagecount(doc)
        if page > pagecount:
            pagecount = page
        return {
            'list': vods, 'page': page, 'pagecount': pagecount,
            'limit': PAGE_SIZE, 'total': pagecount * PAGE_SIZE if vods else 0,
        }

    # ---------------------------------------------------------------- 详情
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(vid).strip()
        m = re.search(r'(\d+)', vid)
        vid = m.group(1) if m else vid
        url = '%s/maoyou/%s.html' % (SITE, vid)
        html = self._get_text(url, key='detail')
        if not html:
            return {'list': []}
        try:
            doc = etree.HTML(html)
        except Exception:
            return {'list': []}
        if doc is None:
            return {'list': []}

        detail = doc.xpath('//div[contains(@class,"myui-content__detail")]')
        detail = detail[0] if detail else doc

        name = self._txt(detail, './/h1') or self._txt(doc, '//h1')

        pic = ''
        thumb = doc.xpath('//div[contains(@class,"myui-content__thumb")]//a')
        if thumb:
            pic = self._pic_of(thumb[0], thumb[0])
        if not pic:
            for xp in ('//div[contains(@class,"myui-content__thumb")]//img/@data-original',
                       '//div[contains(@class,"myui-content__thumb")]//img/@src'):
                c = self._txt(doc, xp)
                if c and 'load.gif' not in c:
                    pic = self._abs(c)
                    break
        if not pic:
            c = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html, re.I)
            if c:
                pic = self._abs(c.group(1))

        info = {}
        _keys = ('分类', '类型', '地区', '年份', '语言', '更新', '主演',
                 '导演', '编剧', '简介', '备注', '又名', '上映')
        _kk = '|'.join(_keys)
        _pat = re.compile(r'(%s)\s*[：:]\s*(.*?)(?=\s*(?:%s)\s*[：:]|$)' % (_kk, _kk), re.S)
        for p in detail.xpath('.//p'):
            raw = re.sub(r'[\s\u00a0]+', ' ', ''.join(p.itertext())).strip()
            if not raw:
                continue
            for k, v in _pat.findall(raw):
                v = v.strip(' ,、&')
                if v and (k not in info or len(v) > len(info[k])):
                    info[k] = v

        remarks = info.get('更新', '')
        if remarks:
            remarks = remarks.split('/')[0].strip()
        if not remarks:
            remarks = info.get('备注', '')

        year = re.sub(r'\D', '', info.get('年份', ''))[:4]

        desc = self._txt(doc, '//div[@id="desc"]//span[contains(@class,"data")]')
        if not desc:
            desc = self._txt(doc, '//div[@id="desc"]//p')
        if not desc:
            md = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html, re.I)
            if md:
                desc = md.group(1).strip()
                if name:
                    desc = re.sub(r'^\s*' + re.escape(name) + r'\s*', '', desc)
                desc = re.sub(r'^.{0,30}?剧情\s*[：:]\s*', '', desc, count=1).strip()
        if not desc:
            desc = info.get('简介', '')
        desc = re.sub(r'[\s\u00a0]+', ' ', desc).strip()
        desc = re.sub(r'\s*\.{2,}\s*详情\s*$', '', desc).strip()
        if desc in ('暂无简介', '暂无内容', name) or desc.replace(name, '').strip() in ('', '剧情'):
            desc = ''

        play_from, play_url = [], []
        tabs = doc.xpath('//ul[contains(@class,"nav-tabs")]//a[starts-with(@href,"#playlist")]')
        pairs = []
        for a in tabs:
            pid = (a.get('href') or '').lstrip('#')
            nm = re.sub(r'\s+', ' ', ''.join(a.itertext())).strip()
            nm = nm.replace('$', '').replace('#', '') or '线路'
            pairs.append((pid, nm))
        if not pairs:
            for i, d in enumerate(doc.xpath('//div[starts-with(@id,"playlist")]')):
                pairs.append((d.get('id'), '线路%d' % (i + 1)))

        for pid, nm in pairs:
            eps = []
            for a in doc.xpath('//div[@id="%s"]//ul[contains(@class,"myui-content__list")]/li/a' % pid):
                t = re.sub(r'\s+', ' ', ''.join(a.itertext())).strip()
                mm = re.search(r'/tv/(\d+)-(\d+)-(\d+)', a.get('href') or '')
                if not mm:
                    continue
                t = (t or '播放').replace('#', '').replace('$', '')
                eps.append('%s$%s-%s-%s' % (t, mm.group(1), mm.group(2), mm.group(3)))
            if eps:
                play_from.append(nm)
                play_url.append('#'.join(eps))

        vod = {
            'vod_id': vid,
            'vod_name': name,
            'vod_pic': pic,
            'type_name': info.get('分类', '') or info.get('类型', ''),
            'vod_year': year,
            'vod_area': info.get('地区', ''),
            'vod_lang': info.get('语言', ''),
            'vod_remarks': remarks,
            'vod_actor': info.get('主演', ''),
            'vod_director': info.get('导演', ''),
            'vod_content': desc,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [vod]}

    # ============================================================
    #                    播放优化核心
    # ============================================================
    @staticmethod
    def _direct_ret(url):
        ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')
        return {'parse': 0, 'playUrl': '', 'url': url,
                'header': {'User-Agent': ua}, 'jx': 0}

    def _parse_ret(self, url):
        return {'parse': 1, 'playUrl': '', 'url': url,
                'header': self.header(), 'jx': 0}

    def _cache_get(self, pid):
        c = self._play_cache.get(pid)
        if c and time.time() - c[1] < self._play_cache_ttl:
            return c[0]
        if c:
            self._play_cache.pop(pid, None)
        return None

    def _cache_put(self, pid, result):
        if len(self._play_cache) >= self._play_cache_max:
            items = sorted(self._play_cache.items(), key=lambda x: x[1][1])
            drop = len(items) // 4 + 1
            for k, _ in items[:drop]:
                self._play_cache.pop(k, None)
        self._play_cache[pid] = (result, time.time())

    def _is_direct(self, url):
        if not url or not url.startswith('http'):
            return False
        if self._PARSE_HOSTS.search(url):
            return False
        if self._VIDEO_RE.search(url):
            return True
        if self._DIRECT_HINTS.search(url):
            return True
        return False

    def _is_bf(self, pfrom):
        pf = (pfrom or '').strip().lower()
        if not pf:
            return False
        if pf in self._BF_FLAGS:
            return True
        if ('bf' in pf) or ('fengbao' in pf) or ('暴风' in (pfrom or '')):
            return True
        return False

    @staticmethod
    def _is_m3u8(url):
        if not url:
            return False
        u = url.split('?')[0].lower()
        return u.endswith('.m3u8') or ('m3u8' in url.lower()) or ('/hls/' in url.lower())

    def _is_ad_url(self, url):
        return bool(url and self._AD_RE.search(url))

    # --------- 代理 URL（走 localProxy 清洗 m3u8） ---------
    def _proxy_url(self, url, type_='m3u8'):
        base = None
        try:
            if hasattr(self, 'getProxyUrl'):
                base = self.getProxyUrl()
        except Exception:
            base = None
        if not base:
            base = 'http://127.0.0.1:9978/proxy'
        sep = '&' if '?' in base else '?'
        q = urllib.parse.urlencode({'do': 'py', 'type': type_, 'url': url})
        return '%s%s%s' % (base, sep, q)

    # --------- m3u8 广告清洗 ---------
    def _clean_m3u8(self, text, base_url):
        """剔除前贴片广告分片，并把所有 URI 绝对化
           返回 (cleaned_text, removed_count)"""
        if not text or '#EXTM3U' not in text:
            return text, 0

        lines = text.splitlines()
        n = len(lines)

        # 解析分片
        segs = []
        i = 0
        while i < n:
            ln = lines[i]
            if ln.startswith('#EXTINF:'):
                try:
                    dur = float(ln.split(':', 1)[1].split(',', 1)[0])
                except Exception:
                    dur = 0.0
                j = i + 1
                while j < n and (lines[j].startswith('#') or not lines[j].strip()):
                    j += 1
                if j < n:
                    segs.append({'extinf_idx': i, 'dur': dur,
                                 'url_idx': j, 'url': lines[j].strip()})
                    i = j + 1
                    continue
            i += 1

        if not segs:
            return text, 0

        # 正片平均时长（>=8s）
        normal = [s['dur'] for s in segs if s['dur'] >= 8]
        avg = (sum(normal) / len(normal)) if normal else 0.0

        removed = set()
        removed_count = 0
        for s in segs[:6]:
            is_ad = False
            if self._is_ad_url(s['url']):
                is_ad = True
            elif avg > 0 and s['dur'] < min(8.0, avg * 0.5):
                is_ad = True
            elif 0 < s['dur'] < 5.0 and s is not segs[-1]:
                is_ad = True
            if is_ad:
                removed.add(s['extinf_idx'])
                removed.add(s['url_idx'])
                removed_count += 1
            else:
                break

        # 安全：剔除后需 ≥ 2 片
        remain = len(segs) - removed_count
        if removed_count == 0 or remain < 2:
            return text, 0

        # 重建 + 绝对化
        out = []
        for idx, ln in enumerate(lines):
            if idx in removed:
                continue
            stripped = ln.strip()
            if stripped and not stripped.startswith('#'):
                ln = urllib.parse.urljoin(base_url, stripped)
            elif ln.startswith('#EXT-X-KEY:') or ln.startswith('#EXT-X-MAP:'):
                ln = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: 'URI="%s"' % urllib.parse.urljoin(base_url, m.group(1)),
                    ln
                )
            out.append(ln)
        return '\n'.join(out), removed_count

    # --------- 播放页抓取 ---------
    def _fetch_play(self, url):
        try:
            r = self.fetch(url, headers=self.header(), timeout=6, verify=False)
            r.encoding = 'utf-8'
            if getattr(r, 'status_code', 200) == 200:
                return r.text or '', getattr(r, 'url', url) or url
        except Exception as e:
            self._log('fetch_play err', url, e)
        return '', ''

    def _extract_player_fast(self, html):
        real, enc, pfrom = '', '0', ''
        idx = html.find('player_aaaa')
        scope = html[idx:idx + 8000] if idx >= 0 else html

        m = re.search(r'''["']url["']\s*:\s*["']((?:[^"'\\]|\\.)*?)["']''', scope)
        if m:
            real = m.group(1)
        m = re.search(r'''["']encrypt["']\s*:\s*["']?(\d+)''', scope)
        if m:
            enc = m.group(1)
        m = re.search(r'''["']from["']\s*:\s*["']([^"']*)["']''', scope)
        if m:
            pfrom = m.group(1)

        if not real:
            m = re.search(
                r'''["']url["']\s*:\s*["']((?:[^"'\\]|\\.)+?\.(?:m3u8|mp4|flv|ts)[^"']*)["']''',
                html, re.I
            )
            if m:
                real = m.group(1)
        if not real:
            m = re.search(r'<video[^>]+src=["\']([^"\']+)["\']', html)
            if m:
                real = m.group(1)
        if not real:
            m = re.search(r'''["'](https?://[^"']+\.m3u8[^"']*)["']''', html)
            if m:
                real = m.group(1)
        return real, enc, pfrom

    def _decode_play_url(self, url, enc):
        if not url:
            return ''
        url = url.strip()
        try:
            url = html_lib.unescape(url)
        except Exception:
            pass
        url = url.replace('\\/', '/')
        url = re.sub(r'\\u([0-9a-fA-F]{4})',
                     lambda m: chr(int(m.group(1), 16)), url)
        enc = str(enc).lower()
        try:
            if enc in ('1', 'escape', 'urlencode'):
                url = re.sub(r'%u([0-9a-fA-F]{4})',
                             lambda m: chr(int(m.group(1), 16)), url)
                url = urllib.parse.unquote(url)
            elif enc in ('2', 'base64'):
                u2 = urllib.parse.unquote(url)
                try:
                    pad = '=' * (-len(u2) % 4)
                    raw = base64.b64decode(u2 + pad)
                    url = raw.decode('utf-8', 'ignore')
                except Exception:
                    url = u2
        except Exception:
            pass
        url = url.strip()
        if url.startswith('//'):
            url = 'https:' + url
        return url

    def _resolve_play(self, pid):
        cached = self._cache_get(pid)
        if cached:
            return cached

        if self._is_direct(pid):
            r = self._direct_ret(pid)
            self._cache_put(pid, r)
            return r

        m = re.search(r'(\d+)-(\d+)-(\d+)', pid)
        if pid.startswith('http'):
            page_url = pid
        elif m:
            page_url = '%s/tv/%s.html' % (SITE, m.group(0))
        elif pid.isdigit():
            page_url = '%s/tv/%s-1-1.html' % (SITE, pid)
        else:
            page_url = self._abs(pid)

        html, final_url = self._fetch_play(page_url)

        if final_url and final_url != page_url and self._is_direct(final_url):
            r = self._direct_ret(final_url)
            self._cache_put(pid, r)
            return r

        if not html:
            r = self._parse_ret(page_url)
            self._cache_put(pid, r)
            return r

        if html.lstrip().startswith('#EXTM3U'):
            r = self._direct_ret(page_url)
            self._cache_put(pid, r)
            return r

        real, enc, pfrom = self._extract_player_fast(html)
        real = self._decode_play_url(real, enc)

        if real and real.startswith('/') and not real.startswith('//'):
            real = urllib.parse.urljoin(page_url, real)

        if not real:
            self._log('no play url', page_url)
            r = self._parse_ret(page_url)
            self._cache_put(pid, r)
            return r

        # ===== 关键：暴风 m3u8 → 代理清洗广告；其它 → 直链 =====
        if self._is_direct(real) or (self._is_bf(pfrom) and real.startswith('http')):
            if self._is_bf(pfrom) and self._is_m3u8(real):
                pxy = self._proxy_url(real, 'm3u8')
                self._log('bf m3u8 -> proxy clean', real)
                r = self._direct_ret(pxy)
            else:
                r = self._direct_ret(real)
        else:
            self._log('need parse', pfrom, real)
            r = self._parse_ret(real)
        self._cache_put(pid, r)
        return r

    # ---------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        pid = str(id).strip() if id is not None else ''
        if not pid:
            return self._parse_ret('')
        try:
            return self._resolve_play(pid)
        except Exception as e:
            self._log('playerContent err', e)
            return self._parse_ret(pid)

    # ---------------------------------------------------------------- 搜索
    def searchContent(self, key, quick=False, pg='1'):
        return self.searchContentPage(key, quick, pg)

    def searchContentPage(self, key, quick=False, pg='1'):
        try:
            page = int(pg) if pg else 1
        except Exception:
            page = 1
        page = max(1, page)

        key = (key or '').strip()
        if len(key) < 2:
            self._log('keyword too short:', key)

        url = self._build_search_url(key, page)
        doc = self._get(url, key='search', gap=3.2)
        vods = self._parse_medialist(doc)
        if not vods:
            vods = self._parse_vodlist(doc)
        vods = self._dedup(vods)
        if any(v.get('vod_pic') for v in vods):
            vods = [v for v in vods if v.get('vod_pic')]
        return {'list': vods, 'page': page,
                'pagecount': self._parse_pagecount(doc),
                'limit': len(vods), 'total': len(vods)}