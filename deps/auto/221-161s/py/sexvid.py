import base64
import zlib
# -*- coding: utf-8 -*-
# SexVid (https://www.sexvid.xxx) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，KVS 引擎型，页面小加载快）：
#   首页 /，翻页 /p/<页>/；分类 /c/<slug>/，搜索 /s/<词>/，
#   翻页统一加 <页>/。栏目用精选分类表（type_id 纯字母 slug）。
#   列表：a.thumb 块，href=/<slug>.html，img src 封面、
#         title_thumb 标题、time 时长、eye 观看量；每页只取前 30 条
#         减轻壳子渲染负担。
#   详情必须带 slug，vod_id 存站内路径，换域名收藏不失效。
#   播放：详情页 flashvars video_url/video_alt_url 是 get_file
#         明文 mp4 直链（720p/480p 两线），直链缓存 10 分钟，
#         拿不到时 parse:1 交壳子嗅探。video_categories 进 type_name，
#         video_models 进 vod_actor。
# 自动换域名：www.sexvid.xxx > sexvid.xxx，校验不过自动切，
#   失败域名冷却 10 分钟。
# extend 可传 JSON {"host": "https://新域名", "hosts": ["https://备用"]}
# 或直接传域名 URL 字符串；extend 域名优先于内置候选。
import sys
import re
import json
import time
import html as _html
import urllib.request
import urllib.error
import urllib.parse


SITE = 'https://www.sexvid.xxx'
DEFAULT_HOSTS = [
    'https://www.sexvid.xxx',
    'https://sexvid.xxx',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
ORDER_IDS = {
    'best': '/',
    'new': '/p/1/',
    'hd': '/c/hd-videos/',
}
FALLBACK_CATEGORIES = [
    ('best', '热门'),
    ('new', '最新'),
    ('hd', '高清'),
    ('asian', '亚洲'),
    ('japanese', '日本'),
    ('korean', '韩国'),
    ('chinese', '中国'),
    ('amateur', '素人'),
    ('massage', '按摩'),
    ('mature', '熟女'),
    ('big-tits', '巨乳'),
    ('lesbian', '女同'),
]


try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(DEFAULT_HOSTS)
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._ua = UA
        self._bad_until = {}
        self._classes = None
        self._home_items = None
        self._meta_cache = {}
        self._play_cache = {}

    # ------------------------------------------------------------ 基础
    def init(self, extend=''):
        if isinstance(extend, dict):
            extend = json.dumps(extend)
        try:
            extra = []
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if isinstance(cfg, dict):
                        if cfg.get('host'):
                            extra.append(str(cfg['host']))
                        for h in cfg.get('hosts') or []:
                            extra.append(str(h))
                elif ext.startswith('http'):
                    extra.append(ext)
            extra = [h.rstrip('/') for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass

    def getName(self):
        return 'SexVid'

    @staticmethod
    def _valid(page):
        if not page or len(page) < 50000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('title_thumb' in page or 'video_url' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
        })
        with urllib.request.urlopen(req, timeout=25) as r:
            final = r.geturl()
            data = r.read()
            charset = r.headers.get_content_charset() or 'utf-8'
        page = data.decode(charset, 'ignore')
        real_host = host
        try:
            u = urllib.parse.urlparse(final)
            if u.netloc:
                real_host = u.scheme + '://' + u.netloc
        except Exception:
            pass
        return real_host, page

    def _get(self, url, referer=''):
        """带自动换域名的 GET。"""
        if str(url).startswith('http'):
            u = urllib.parse.urlparse(url)
            path = u.path + (('?' + u.query) if u.query else '')
        else:
            path = str(url)
        if not path.startswith('/'):
            path = '/' + path
        now = time.time()
        order = [self.host] + [h for h in self.hosts if h != self.host]
        order.sort(key=lambda h: 1 if self._bad_until.get(h, 0) > now else 0)
        last_err = None
        last_page = ''
        for _round in range(2):
            for host in order:
                try:
                    real_host, page = self._fetch_once(host, path)
                    last_page = page
                    if self._valid(page):
                        self.host = real_host
                        self.siteUrl = real_host
                        if real_host not in self.hosts:
                            self.hosts.insert(0, real_host)
                        self._bad_until.pop(real_host, None)
                        return page
                    self._bad_until[host] = time.time() + 600
                except Exception as e:
                    last_err = e
                    self._bad_until[host] = time.time() + 600
            time.sleep(1)
        if last_page:
            return last_page
        if last_err:
            raise last_err
        return ''

    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        s = _html.unescape(s)
        return re.sub(r'\s+', ' ', s).strip()

    def _abs(self, url):
        url = _html.unescape(str(url or '')).strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        return url

    # ------------------------------------------------------------ 列表解析
    def _parse_list(self, page):
        items = []
        seen = set()
        for block in (page or '').split('<a href="')[1:]:
            m = re.match(r'(?:https?://[^"/]+)?(/[a-z0-9-]+\.html)"', block)
            if not m or 'class="thumb' not in block[:200]:
                continue
            path = m.group(1)
            if path in seen:
                continue
            tm = re.search(r'class="title_thumb">([^<]+)<', block)
            if not tm:
                tm = re.search(r'<img[^>]+alt="([^"]+)"', block)
            pm = re.search(r'<img[^>]+src="([^"]+)"', block)
            parts = []
            dm = re.search(r'class="time">.*?<span>([^<]+)</span>', block, re.S)
            if dm:
                parts.append(dm.group(1).strip())
            vm = re.search(r'class="eye">.*?<span>\s*([^<]+?)\s*</span>', block, re.S)
            if vm:
                parts.append(vm.group(1).strip() + ' views')
            seen.add(path)
            item = {
                'vod_id': path,
                'vod_name': self._clean(tm.group(1)) if tm else path,
                'vod_pic': self._abs(pm.group(1)) if pm else '',
                'vod_remarks': ' · '.join(parts),
                'vod_actor': '',
            }
            items.append(item)
            self._meta_cache[path] = item
            if len(items) >= 30:
                break
        return items

    def _load_home(self):
        page = self._get(self.host + '/')
        self._home_items = self._parse_list(page)
        classes = [{'type_id': t, 'type_name': n}
                   for t, n in FALLBACK_CATEGORIES[:3]]
        classes.extend({'type_id': t, 'type_name': n}
                       for t, n in FALLBACK_CATEGORIES[3:])
        self._classes = classes

    def homeContent(self, filter=None):
        # 栏目写死，列表一并带上（部分壳子只认 homeContent 的 list）
        if self._classes is None:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
        if self._home_items is None:
            try:
                self._home_items = self._parse_list(
                    self._get(self.host + '/'))
            except Exception:
                self._home_items = []
        return {'class': self._classes, 'filters': {}, 'list': self._home_items or []}

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._load_home()
            return {'list': self._home_items or []}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        tid = str(tid or '')
        try:
            if tid in ORDER_IDS:
                path = ORDER_IDS[tid]
                if tid in ('best', 'new') and pg > 1:
                    path = '/p/%d/' % pg
                    items = self._parse_list(self._get(self.host + path))
                    return {'list': items, 'page': pg, 'pagecount': 9999,
                            'limit': len(items), 'total': 999999}
            elif tid:
                path = '/c/%s/' % tid
            else:
                path = '/'
            if pg > 1:
                path += '%d/' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        try:
            term = urllib.parse.quote(
                '-'.join(str(key).strip().split()), safe='-')
            path = '/s/%s/' % term
            if pg > 1:
                path += '%d/' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    # ------------------------------------------------------------ 详情/播放
    def _detail_path(self, vid):
        vid = str(vid or '').strip()
        if vid.startswith('http'):
            return urllib.parse.urlparse(vid).path
        if not vid.startswith('/'):
            vid = '/' + vid
        return vid

    @staticmethod
    def _streams(page):
        fields = dict(re.findall(r"(video\w*):\s*'([^']*)'", page or ''))
        out = []
        for key in ('video_url', 'video_alt_url', 'video_alt_url2',
                    'video_alt_url3'):
            url = fields.get(key) or ''
            if not url or 'login' in url:
                continue
            label = fields.get(key + '_text') or 'MP4'
            out.append((label.strip(), url))

        def qnum(label):
            n = re.search(r'\d+', label or '')
            return int(n.group(0)) if n else 0

        out.sort(key=lambda x: -qnum(x[0]))
        return out

    def _fetch_streams(self, path):
        cached = self._play_cache.get(path)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        streams = []
        for _ in range(2):
            try:
                page = self._get(self.host + path)
            except Exception:
                break
            streams = self._streams(page)
            if streams:
                break
        if streams:
            self._play_cache[path] = (time.time(), streams)
        return streams

    def detailContent(self, ids):
        path = self._detail_path(ids[0] if ids else '')
        meta = self._meta_cache.get(path) or {}
        title = meta.get('vod_name') or path
        pic = meta.get('vod_pic') or ''
        type_name = ''
        content = ''
        actor = ''
        streams = []
        try:
            page = self._get(self.host + path)
            m = re.search(r'property="og:title" content="([^"]+)"', page)
            if m:
                title = self._clean(m.group(1)) or title
            m = re.search(r'property="og:image" content="([^"]+)"', page)
            if m:
                pic = self._abs(m.group(1))
            m = re.search(r'property="og:description" content="([^"]+)"',
                          page)
            if m:
                content = self._clean(m.group(1))
            m = re.search(r"video_categories:\s*'([^']*)'", page)
            if m and m.group(1).strip():
                cats = [c.strip() for c in m.group(1).split(',') if c.strip()]
                if cats:
                    type_name = cats[0]
                    content = (content + '\n分类：' + ' / '.join(cats)).strip()
            mm = re.search(r"video_models:\s*'([^']*)'", page)
            if mm:
                actor = mm.group(1).strip()
            streams = self._streams(page)
            if streams:
                self._play_cache[path] = (time.time(), streams)
        except Exception:
            pass
        if not streams:
            try:
                streams = self._fetch_streams(path)
            except Exception:
                streams = []
        if streams:
            lines = '$$$'.join(label for label, _ in streams)
            episodes = '$$$'.join('播放$' + path for _ in streams)
        else:
            lines = 'MP4'
            episodes = '播放$' + path
        vod = {
            'vod_id': path,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': type_name,
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': meta.get('vod_remarks') or '',
            'vod_actor': actor,
            'vod_director': '',
            'vod_content': content,
            'vod_play_from': lines,
            'vod_play_url': episodes,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        path = self._detail_path(id)
        url = self.host + path
        header = {'User-Agent': self._ua, 'Referer': url}
        streams = self._fetch_streams(path)
        if streams:
            flag = str(flag or '')
            chosen = ''
            for label, u in streams:
                if label.lower() == flag.lower():
                    chosen = u
                    break
            if not chosen:
                chosen = streams[0][1]
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': self._abs(chosen), 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(self._abs(chosen)) else 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(url) else 'video/mp4'}

    # ------------------------------------------------------------ 壳子杂项
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url or '')))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return {}

    def destroy(self):
        return None

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
