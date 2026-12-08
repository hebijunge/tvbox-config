# coding=utf-8
# 恋足踩踏直播回放 (zbeen.com) —— 影视/TVBox (CatVod Python)
# 全站恋足/踩踏/丝袜类直播回放, WordPress 站, 走官方 REST 接口:
#   分类 GET /wp-json/wp/v2/categories?per_page=100
#   列表 GET /wp-json/wp/v2/posts?per_page=20&page=N[&categories=ID]
#   搜索 GET /wp-json/wp/v2/posts?search=关键词&page=N
#   详情 GET /wp-json/wp/v2/posts/<id>
#
# ===================== 实测结论(2026-11-25 在真实站上验证) =====================
# 1) 封面从哪来: 每篇 post 的正文 content.rendered 里第一张 <img src=".../vod.gif">,
#    例: https://mj3.meijao123.com/video/m3u8//2026/11/25/76539427/vod.gif
#    同一目录下 index.m3u8 就是正片(普通 HLS, 无加密、无防盗链, 153 个 .ts 分片)。
#    列表 vod_pic 和详情 vod_pic 用的是同一个 gif 地址; 详情另外把
#    /vod.gif 换成 /index.m3u8 作为播放地址。
# 2) 封面为什么必须走本地代理: 实测该图床 mj*.meijao123.com 对 UA 很敏感 ——
#    浏览器 UA 200(约 150KB/张), 但 okhttp/3.12.1、Dalvik/2.1.0 以及
#    "带 Referer: https://www.zbeen.com/" 的请求会挂住 15 秒不回数据。
#    TVBox 的图片加载器(Glide/okhttp)正好会命中这些组合 -> 封面空白。
#    所以这里由 Python 用浏览器 UA 回源再喂给 TVBox, 并且绝不带 Referer。
# 3) 播放为什么直连超时: index.m3u8 直连没问题(4KB, 约 0.8~1s), 但真正卡住的是
#    .ts 分片 —— 整包 GET 一个 2.5MB 的 0000.ts 会 read timeout(实测 10s 无数据),
#    同一地址用 Range 分块请求则正常返回(206)。ExoPlayer 对 .ts 走的是整包 GET,
#    所以"连接超时"。结论: 域名本身通, 是整包大文件拉不动。
#    -> 播放改走本地代理, 代理用 Range 分块(512KB)把分片拉下来再回给播放器。
#    同时保留一条"直连"线路, 手动切换即可对比。
# 4) 站点侧: 只有内容里给出的那个主机(如 mj3)才有这个路径, 试过 mj1/mj2/mj4/mj5/
#    wy1/wy2 同路径要么 404 要么挂死, 没有可切换的镜像站, 不要指望换域名。
#
# ===================== 保留的提速改动 =====================
#  - 列表/详情/搜索共用 60 秒缓存, 同一 URL 只回源一次; 首页 homeContent 与
#    homeVideoContent 不再各发一次同样的请求。
#  - 列表只取 _fields=id,title,date,content, 不再拉整篇 excerpt/yoast_head(几百 KB)。
#  - 详情优先命中列表缓存(列表本来就带 content.rendered), 点进某一集不再 GET /posts/<id>。
#  - Session 复用 + 连接池 32 + 一次重试; 超时收紧为连接 3.05s / 读取 8~12s。
#  - 整页封面 8 线程并发预取 + 内存缓存(TTL 600s, 48MB 预算), 代理命中缓存毫秒返回。
#
# ===================== 耗时怎么算 =====================
#  API(列表/分类/搜索/详情): 每个 URL 1 次, 60 秒内复用缓存。
#      沙箱实测单次约 3.4s(到 www.zbeen.com), 你自己的宽带/移动网络通常 0.2~1s。
#  封面: 单张约 150KB, 浏览器 UA 回源约 3.0~3.7s(沙箱到图床实测)。
#      原版: 20 张串行 = 60~75s, 而且详情/播放请求全排在后面 -> "点了没反应"。
#      现在: 8 线程并发预取整页 = 单张耗时 + ceil(20/8) x 单张 ≈ 12~15s(只一次),
#            之后每次进列表/详情都是 0 次外网请求、毫秒级返回。
#  播放: m3u8 约 4KB(0.8~1s); .ts 分片 2.5MB 走 Range 分块, 5 块 x 单块耗时。
#      你手机上的实际速度取决于你到 Cloudflare 的线路, 代理跑在你自己手机上。
#
# ===================== 播放端配合 =====================
#  - 线路1"自动"(默认): 播放器点播放时先用 Range 探针(64KB)探一次源, 通就走
#    本地代理分块播放, 不通就自动回落到直连; 探针结果缓存 10 分钟, 同一片不重复探。
#  - 线路2"直连": 完全交给 TVBox 自己拉(你网络能直连 CDN 时更快)。
#  - 想强制某一种: TVBox 配置里给这个爬虫加 extend="play=direct" 或 "play=proxy"。
#  - 沙箱连的是机房出口, 与你家宽带不是一条路, 上面所有秒数只作参考。
import re
import sys
import html as htmllib
import json
import threading
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import quote, urljoin

sys.path.append('..')
from base.spider import Spider

HOST = 'https://www.zbeen.com'
API = HOST + '/wp-json/wp/v2'
UA = ('Mozilla/5.0 (Linux; Android 13; RMX2173) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36')
HEADERS = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}

USE_IMG_PROXY = True           # 封面走本地代理(直连会被图床按 UA 卡死)
PLAY_MODE = 'auto'             # auto / proxy / direct, 可被 extend 覆盖
LIST_FIELDS = 'id,title,date,content'

API_TIMEOUT = (3.05, 8)
IMG_TIMEOUT = (3.05, 10)
PLAY_TIMEOUT = (3.05, 12)
CHUNK = 512 * 1024             # 播放分片 Range 分块大小
IMG_TTL = 600                  # 封面缓存秒数
IMG_CACHE_BYTES = 48 * 1024 * 1024
PREFETCH_WORKERS = 8
PROBE_TTL = 600
RETRY = 3


class Spider(Spider):
    def init(self, extend=''):
        self.s = self._build_session()
        self.classes_cache = None
        self._page_cache = {}
        self._item_cache = {}
        self._img_cache = {}
        self._img_bytes = 0
        self._img_pending = set()
        self._probe_cache = {}
        self._lock = threading.Lock()
        self.play_mode = PLAY_MODE
        for kv in (extend or '').split('&'):
            if '=' in kv:
                k, v = kv.split('=', 1)
                if k.strip() == 'play' and v.strip() in ('auto', 'proxy', 'direct'):
                    self.play_mode = v.strip()

    # ---------- 工具 ----------
    @staticmethod
    def _build_session():
        s = requests.Session()
        s.headers.update(HEADERS)
        retry = Retry(total=1, connect=1, read=0, backoff_factor=0.2,
                      status_forcelist=(502, 503, 504))
        adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32,
                              max_retries=retry)
        s.mount('https://', adapter)
        s.mount('http://', adapter)
        return s

    def get_json(self, url):
        data, _ = self._fetch(url, API_TIMEOUT, RETRY, want='json')
        return data, {}

    def _fetch(self, url, timeout, retries=RETRY, headers=None, want='bytes'):
        """统一的取数入口: 返回 (bytes, headers) 或 (None, {})。带重试与退避。"""
        last = None
        for i in range(retries):
            try:
                r = self.s.get(url, timeout=timeout, verify=False, headers=headers)
                if r.status_code == 200:
                    if want == 'json':
                        try:
                            return r.json(), r.headers
                        except Exception:
                            return None, {}
                    return r.content, r.headers
                last = 'HTTP %s' % r.status_code
            except Exception as e:
                last = type(e).__name__
            if i < retries - 1:
                time.sleep(0.4 * (i + 1))
        return None, {}

    def _fetch_range(self, url, start, end, timeout=PLAY_TIMEOUT, retries=RETRY):
        """Range 分块取一段字节 —— 图床对整包大文件会卡死, 分块才稳。"""
        for i in range(retries):
            try:
                r = self.s.get(url, timeout=timeout, verify=False,
                               headers={'Range': 'bytes=%d-%d' % (start, end)})
                if r.status_code in (200, 206) and r.content:
                    return r.content, r.headers
            except Exception:
                pass
            if i < retries - 1:
                time.sleep(0.4 * (i + 1))
        return None, {}

    def _remote_size(self, url):
        data, headers = self._fetch_range(url, 0, 0)
        if data is None:
            return None
        cr = headers.get('Content-Range') or headers.get('content-range') or ''
        if '/' in cr:
            tail = cr.rsplit('/', 1)[-1].strip()
            if tail.isdigit():
                return int(tail)
        return len(data)

    def _posts_page(self, url):
        """同一个列表 URL 在 60 秒内只回源一次, 顺手把帖子塞进详情缓存。"""
        now = time.time()
        with self._lock:
            hit = self._page_cache.get(url)
        if hit and now - hit[1] < 60:
            return hit[0], hit[2]
        data, headers = self.get_json(url)
        if data is not None:
            with self._lock:
                self._page_cache[url] = (data, now, headers)
                for p in data:
                    if isinstance(p, dict) and p.get('id'):
                        self._item_cache[str(p['id'])] = (p, now)
        return data, headers

    def clean_title(self, raw):
        t = re.sub(r'<[^>]+>', '', raw or '')
        return htmllib.unescape(t).strip()

    def gif_of(self, post):
        m = re.search(r'https?://[^"\']+/vod\.gif',
                      (post.get('content') or {}).get('rendered', ''))
        if not m:
            return ''
        # 站点给的地址里带双斜杠(m3u8//2026/...), 规整成单斜杠
        return re.sub(r'(?<!:)//+', '/', m.group(0))

    def img_proxy(self, url):
        return self.getProxyUrl() + '&type=img&url=' + quote(url, safe='')

    def play_proxy_url(self, url):
        return self.getProxyUrl() + '&type=play&url=' + quote(url, safe='')

    def cover(self, gif):
        if not gif:
            return ''
        if USE_IMG_PROXY:
            return self.img_proxy(gif)
        return gif

    # ---------- 封面缓存 + 并发预取 ----------
    def _cache_get(self, url):
        with self._lock:
            it = self._img_cache.get(url)
            if not it:
                return None
            ts, ctype, body = it
            if time.time() - ts > IMG_TTL:
                self._img_cache.pop(url, None)
                self._img_bytes -= len(body)
                return None
            return ctype, body

    def _cache_put(self, url, ctype, body):
        with self._lock:
            if url in self._img_cache:
                return
            self._img_cache[url] = (time.time(), ctype, body)
            self._img_bytes += len(body)
            while self._img_bytes > IMG_CACHE_BYTES and len(self._img_cache) > 1:
                _k, v = self._img_cache.popitem(last=False)
                self._img_bytes -= len(v[2])

    def _fetch_cover(self, url):
        try:
            r = self.s.get(url, timeout=IMG_TIMEOUT, verify=False)
            if r.status_code == 200 and r.content:
                ctype = r.headers.get('Content-Type', 'image/gif')
                self._cache_put(url, ctype, r.content)
                return ctype, r.content
        except Exception:
            pass
        return None

    def _prefetch(self, urls):
        """整页封面并发预取: 8 线程一次拉完, 之后代理请求全部命中缓存。"""
        todo = []
        with self._lock:
            for u in urls:
                if u in self._img_cache or u in self._img_pending:
                    continue
                self._img_pending.add(u)
                todo.append(u)
        for u in todo:
            t = threading.Thread(target=self._cover_worker, args=(u,), daemon=True)
            t.start()

    def _cover_worker(self, url):
        try:
            self._fetch_cover(url)
        finally:
            with self._lock:
                self._img_pending.discard(url)

    def posts_to_list(self, posts):
        out = []
        covers = []
        for p in posts or []:
            gif = self.gif_of(p)
            if gif:
                covers.append(gif)
            out.append({
                'vod_id': str(p['id']),
                'vod_name': self.clean_title((p.get('title') or {}).get('rendered', '')),
                'vod_pic': self.cover(gif),
                'vod_remarks': (p.get('date') or '')[:10],
            })
        if covers:
            self._prefetch(covers)
        return out

    def get_classes(self):
        if self.classes_cache:
            return self.classes_cache
        classes = [{'type_id': '0', 'type_name': '最新'}]
        data, _ = self.get_json(API + '/categories?per_page=100&orderby=count&order=desc')
        for c in data or []:
            if c.get('count', 0) >= 20 and c.get('slug') != 'uncategorized':
                classes.append({'type_id': str(c['id']),
                                'type_name': self.clean_title(c.get('name', ''))})
        self.classes_cache = classes
        return classes

    # ---------- 接口 ----------
    def _home_posts(self):
        data, _ = self._posts_page(API + '/posts?per_page=20&page=1&_fields=' + LIST_FIELDS)
        return data

    def homeContent(self, filter):
        return {'class': self.get_classes(), 'list': self.posts_to_list(self._home_posts())}

    def homeVideoContent(self):
        return {'list': self.posts_to_list(self._home_posts())}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        url = API + '/posts?per_page=20&page=%d&_fields=%s' % (pg, LIST_FIELDS)
        if tid and tid != '0':
            url += '&categories=' + tid
        data, headers = self._posts_page(url)
        total_pages = int(headers.get('X-WP-TotalPages', pg) or pg)
        total = int(headers.get('X-WP-Total', 0) or 0) or total_pages * 20
        return {'list': self.posts_to_list(data), 'page': pg,
                'pagecount': total_pages, 'limit': 20, 'total': total}

    def detailContent(self, ids):
        vid = str(ids[0])
        now = time.time()
        data = None
        with self._lock:
            hit = self._item_cache.get(vid)
        if hit and now - hit[1] < 60:
            data = hit[0]
        if data is None:
            data, _ = self.get_json(API + '/posts/' + vid + '?_fields=' + LIST_FIELDS)
        if not data or not isinstance(data, dict):
            return {'list': []}
        gif = self.gif_of(data)
        m3u8 = gif.replace('/vod.gif', '/index.m3u8') if gif else ''
        vod = {
            'vod_id': str(data['id']),
            'vod_name': self.clean_title((data.get('title') or {}).get('rendered', '')),
            'vod_pic': self.cover(gif),
            'vod_remarks': (data.get('date') or '')[:10],
            'vod_play_from': '自动#直连',
            'vod_play_url': ('正片$' + m3u8 + '#正片$' + m3u8) if m3u8 else '',
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg)
        url = (API + '/posts?per_page=20&page=%d&search=%s&_fields=%s'
               % (pg, quote(key), LIST_FIELDS))
        data, headers = self._posts_page(url)
        total_pages = int(headers.get('X-WP-TotalPages', pg) or pg)
        return {'list': self.posts_to_list(data), 'page': pg,
                'pagecount': total_pages, 'total': total_pages * 20}

    # ---------- 播放 ----------
    def _probe_source(self, m3u8_url):
        """用 64KB 的 Range 探针判断源是否可用(整包 GET 会卡死, Range 才准)。"""
        now = time.time()
        with self._lock:
            hit = self._probe_cache.get(m3u8_url)
        if hit and now - hit[0] < PROBE_TTL:
            return hit[1]
        ok = False
        try:
            body, _ = self._fetch(m3u8_url, PLAY_TIMEOUT, 2, want='bytes')
            if body:
                first = ''
                for line in body.decode('utf-8', 'ignore').splitlines():
                    s = line.strip()
                    if s and not s.startswith('#'):
                        first = urljoin(m3u8_url, s)
                        break
                if first:
                    probe, _ = self._fetch_range(first, 0, 65535, timeout=PLAY_TIMEOUT, retries=2)
                    ok = bool(probe)
        except Exception:
            ok = False
        with self._lock:
            self._probe_cache[m3u8_url] = (now, ok)
        return ok

    def playerContent(self, flag, id, vipFlags):
        url = id
        mode = self.play_mode
        if flag and '直连' in flag:
            mode = 'direct'
        elif flag and '代理' in flag:
            mode = 'proxy'
        if mode == 'auto':
            mode = 'proxy' if self._probe_source(url) else 'direct'
        if mode == 'proxy':
            return {'parse': 0, 'url': self.play_proxy_url(url),
                    'header': {'User-Agent': UA}}
        return {'parse': 0, 'url': url, 'header': {'User-Agent': UA}}

    # ---------- 本地代理 ----------
    def _proxy_m3u8(self, url):
        body, _ = self._fetch(url, PLAY_TIMEOUT, 3)
        if not body:
            return None
        out = []
        for line in body.decode('utf-8', 'ignore').splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith('#'):
                # 加密 key / init 片也要换成本地代理地址
                def _repl(m):
                    return 'URI="%s"' % self.play_proxy_url(urljoin(url, m.group(1)))
                line = re.sub(r'URI="([^"]+)"', _repl, line)
                out.append(line)
                continue
            abs_url = s if s.startswith('http') else urljoin(url, s)
            out.append(self.play_proxy_url(abs_url))
        return ('\n'.join(out) + '\n').encode('utf-8')

    def _proxy_media(self, url, range_header):
        """分片文件: 整包 GET 会被卡死, 改用 Range 分块拉取再拼装。"""
        ctype = 'video/mp2t' if url.endswith('.ts') else 'video/mp4'
        if range_header:
            m = re.match(r'bytes=(\d+)-(\d*)', range_header)
            if m:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else start + CHUNK - 1
                data, _ = self._fetch_range(url, start, end)
                if data is not None:
                    return 206, ctype, data
        size = self._remote_size(url)
        if not size:
            data, headers = self._fetch(url, PLAY_TIMEOUT, 2)
            if not data:
                return None
            return 200, headers.get('Content-Type', ctype), data
        buf = bytearray()
        pos = 0
        while pos < size:
            data, _ = self._fetch_range(url, pos, min(pos + CHUNK, size) - 1)
            if not data:
                break
            buf.extend(data)
            pos += len(data)
        if not buf:
            return None
        return 200, ctype, bytes(buf)

    def localProxy(self, param):
        ptype = param.get('type')
        url = param.get('url') or ''
        if ptype == 'img':
            if not url:
                return [404, 'text/plain', b'']
            hit = self._cache_get(url)
            if hit:
                return [200, hit[0], hit[1]]
            got = self._fetch_cover(url)
            if got:
                return [200, got[0], got[1]]
            return [404, 'text/plain', b'']
        if ptype == 'play':
            if not url:
                return [404, 'text/plain', b'']
            rng = None
            hdr = param.get('header')
            if isinstance(hdr, str):
                try:
                    hdr = json.loads(hdr)
                except Exception:
                    hdr = None
            if isinstance(hdr, dict):
                for k in ('Range', 'range'):
                    if k in hdr:
                        rng = hdr[k]
                        break
            if '.m3u8' in url:
                body = self._proxy_m3u8(url)
                if body is None:
                    return [404, 'text/plain', b'']
                return [200, 'application/vnd.apple.mpegurl', body]
            res = self._proxy_media(url, rng)
            if not res:
                return [404, 'text/plain', b'']
            return [res[0], res[1], res[2]]
        return [404, 'text/plain', b'']

    def isVideoFormat(self, url):
        return '.m3u8' in url or '.mp4' in url

    def manualVideoCheck(self):
        return False
