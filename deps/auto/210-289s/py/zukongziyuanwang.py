# coding=utf-8
"""
足控资源网 (zu45.com, 入口 www.zukong8.com) - TVBox/CatVod Python 源
- 全站足控的 WordPress 站, 与 zbeen 同属 MeiJiao 内容池 (meijao123.com)
- WP REST API 被关 (401), 走 HTML 解析: 列表卡片自带标题与预览 gif
- 播放: 帖子页里的 vod.gif 同目录 index.m3u8 即完整流 (与 zbeen 同一机制)
- 封面 gif 走 localProxy 代理 (手机端播放器不带浏览器头时原站会拒图)
- 黄金/圣水 为搜索型分类 (?s=), 与其他分类一样翻页
"""
import re
import sys
import json
import requests
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin

sys.path.append('..')
from base.spider import Spider

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

HOST_CANDIDATES = [
    'https://zu45.com',
    'https://www.zukong8.com',
]
CHUNK = 512 * 1024  # 播放分片 Range 分块大小 (整包拉大分片会被源站卡住)

# (tid, name, slug)  slug 为空=首页; S: 前缀=搜索型分类
CLASSES = [
    ('new', '最新', ''),
    ('zhibo', '直播视频', 'zhiboshipin'),
    ('aicai', '艾彩系列', 'aicaixilie'),
    ('jigou', '机构系列', 'jigou'),
    ('shengyi', '绳艺精品', 'shengyijingpin'),
    ('tk', 'TK系列', 'tkxilie'),
    ('wangyou', '网友原创', 'wangyouyuanchuang'),
    ('manghe', '盲盒12V', 'suijitaocan'),
    ('S:黄金', '黄金', ''),
    ('S:圣水', '圣水', ''),
]
CLASS_MAP = {c[0]: c[2] for c in CLASSES}


class Spider(Spider):

    def getName(self):
        return '足控资源网'

    def init(self, extend=''):
        self.s = requests.Session()
        self.s.headers.update({
            'User-Agent': UA,
            'Accept-Language': 'zh-CN,zh;q=0.9',
        })
        self.host = self._probe()
        return self.host

    # ---------------- 基础 ----------------

    def _check(self, host):
        try:
            r = self.s.get(host + '/', timeout=8, verify=False)
            if r.status_code == 200 and '足控' in r.text:
                return str(r.url).rstrip('/')
        except Exception:
            pass
        return None

    def _probe(self):
        with ThreadPoolExecutor(max_workers=len(HOST_CANDIDATES)) as ex:
            for res in ex.map(self._check, HOST_CANDIDATES):
                if res:
                    return res
        return HOST_CANDIDATES[0]

    def get_text(self, url):
        # 偶尔会拿到空/拦截页, 失败重试一次
        for _ in range(2):
            try:
                r = self.s.get(url, timeout=25, verify=False)
                if r.status_code == 200 and len(r.text) > 3000:
                    r.encoding = 'utf-8'
                    return r.text
            except Exception:
                pass
        return ''

    def img_proxy(self, url):
        if not url:
            return ''
        return (self.getProxyUrl() + '&type=img&url=' + quote(url, safe=''))

    def play_proxy_url(self, url):
        return (self.getProxyUrl() + '&type=play&url=' + quote(url, safe=''))

    # ---------- 分块代理播放 ----------
    def _fetch_range(self, url, start, end, retries=3):
        """Range 分块取一段字节 —— 源站对整包大文件会卡死, 分块才稳。"""
        for _ in range(retries):
            try:
                r = self.s.get(url, timeout=(3.05, 12), verify=False,
                               headers={'Range': 'bytes=%d-%d' % (start, end)})
                if r.status_code in (200, 206) and r.content:
                    return r.content, r.headers
            except Exception:
                pass
        return None, {}

    def _proxy_m3u8(self, url):
        try:
            r = self.s.get(url, timeout=(3.05, 12), verify=False)
            if r.status_code != 200:
                return None
            body = r.text
        except Exception:
            return None
        out = []
        for line in body.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith('#'):
                line = re.sub(r'URI="([^"]+)"',
                              lambda m: 'URI="%s"' % self.play_proxy_url(
                                  urljoin(url, m.group(1))), line)
                out.append(line)
                continue
            out.append(self.play_proxy_url(urljoin(url, s)))
        return ('\n'.join(out) + '\n').encode('utf-8')

    def _proxy_media(self, url, range_header):
        ctype = 'video/mp2t' if '.ts' in url else 'video/mp4'
        if range_header:
            m = re.match(r'bytes=(\d+)-(\d*)', range_header)
            if m:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else start + CHUNK - 1
                data, _ = self._fetch_range(url, start, end)
                if data is not None:
                    return [206, ctype, data]
        size = None
        _d, hdrs = self._fetch_range(url, 0, 0)
        cr = (hdrs or {}).get('Content-Range') or ''
        if '/' in cr and cr.rsplit('/', 1)[-1].strip().isdigit():
            size = int(cr.rsplit('/', 1)[-1])
        if not size:
            try:
                r = self.s.get(url, timeout=(3.05, 15), verify=False)
                if r.status_code == 200:
                    return [200, ctype, r.content]
            except Exception:
                pass
            return [404, 'text/plain', b'']
        buf = bytearray()
        pos = 0
        while pos < size:
            data, _ = self._fetch_range(url, pos, min(pos + CHUNK, size) - 1)
            if not data:
                break
            buf.extend(data)
            pos += len(data)
        if not buf:
            return [404, 'text/plain', b'']
        return [200, ctype, bytes(buf)]

    @staticmethod
    def norm_gif(url):
        return re.sub(r'(?<!:)//', '/', url or '')

    def parse_cards(self, htmltxt):
        out = []
        seen = set()
        for m in re.finditer(r'<a[^>]+href="[^"]*/archives/(\d+)\.html"[^>]*>',
                             htmltxt):
            tag = m.group(0)
            did = m.group(1)
            if did in seen:
                continue
            mt = re.search(r'title="([^"]+)"', tag)
            mg = re.search(r'data-bg="([^"]+)"', tag)
            if not mt:
                continue
            seen.add(did)
            gif = self.norm_gif(mg.group(1)) if mg else ''
            out.append({'vod_id': did, 'vod_name': mt.group(1),
                        'vod_pic': self.img_proxy(gif) if gif else '',
                        'vod_remarks': ''})
        return out

    def list_result(self, items, page):
        return {'list': items, 'page': int(page), 'pagecount': 9999,
                'limit': 24, 'total': 999999}

    # ---------------- 接口 ----------------

    def homeContent(self, filter):
        result = {'class': [{'type_id': c[0], 'type_name': c[1]} for c in CLASSES]}
        result['list'] = self.parse_cards(self.get_text(self.host + '/'))
        return result

    def homeVideoContent(self):
        return self.parse_cards(self.get_text(self.host + '/'))

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        if tid.startswith('S:'):
            url = self._search_url(tid[2:], pg)
        else:
            slug = CLASS_MAP.get(tid, '')
            url = self.host + ('/' + slug if slug else '/')
            if pg > 1:
                url = url.rstrip('/') + '/page/%d' % pg
        return self.list_result(self.parse_cards(self.get_text(url)), pg)

    def _search_url(self, key, pg):
        if pg > 1:
            return '%s/page/%d/?s=%s' % (self.host, pg, quote(key))
        return '%s/?s=%s' % (self.host, quote(key))

    def detailContent(self, ids):
        did = str(ids[0])
        htmltxt = self.get_text('%s/archives/%s.html' % (self.host, did))
        name, m3u8, gif = '', '', ''
        if htmltxt:
            mt = re.search(r'<title>([^<]+?)(?:-足控资源网)?</title>', htmltxt)
            if mt:
                name = mt.group(1)
            mg = re.search(r'https?://[^"\s]*?meijao123\.com/video/m3u8/[^"\s]*?/vod\.gif',
                           htmltxt)
            if mg:
                gif = self.norm_gif(mg.group(0))
                m3u8 = gif.replace('/vod.gif', '/index.m3u8')
        vod = {
            'vod_id': did,
            'vod_name': name,
            'vod_pic': self.img_proxy(gif) if gif else '',
            'vod_play_from': '分块#直连',
            'vod_play_url': ('正片$' + m3u8 + '#正片$' + m3u8) if m3u8 else '',
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        if flag and '直连' in flag:
            return {'parse': 0, 'url': id, 'header': {'User-Agent': UA}}
        return {'parse': 0, 'url': self.play_proxy_url(id),
                'header': {'User-Agent': UA}}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg)
        return self.list_result(
            self.parse_cards(self.get_text(self._search_url(key, pg))), pg)

    def localProxy(self, param):
        if param.get('type') == 'play':
            url = param.get('url') or ''
            if not url:
                return [404, 'text/plain', b'']
            if '.m3u8' in url:
                body = self._proxy_m3u8(url)
                if body is None:
                    return [404, 'text/plain', b'']
                return [200, 'application/vnd.apple.mpegurl', body]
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
            return self._proxy_media(url, rng)
        if param.get('type') == 'img':
            try:
                r = self.s.get(param['url'], timeout=20, verify=False)
                if r.status_code == 200:
                    return [200, r.headers.get('Content-Type', 'image/gif'),
                            r.content]
            except Exception:
                pass
            return [404, 'text/plain', b'']
        return [404, 'text/plain', b'']

    def isVideoFormat(self, url):
        return '.m3u8' in url or '.mp4' in url
