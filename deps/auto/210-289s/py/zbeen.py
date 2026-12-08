# coding=utf-8
# 恋足踩踏直播回放 (zbeen.com) —— 影视/TVBox (CatVod Python)
# 全站恋足/踩踏/丝袜类直播回放, WordPress 站, 走官方 REST 接口:
#   分类 GET /wp-json/wp/v2/categories?per_page=100
#   列表 GET /wp-json/wp/v2/posts?per_page=20&page=N[&categories=ID]
#   搜索 GET /wp-json/wp/v2/posts?search=关键词&page=N
#   详情 GET /wp-json/wp/v2/posts/<id>
# 播放(2026-11-25 实测): 每篇正文里有一张预览图
#   https://wy2.meijao123.com/video/m3u8/<日期>/<哈希>/vod.gif
# 同目录下的 index.m3u8 就是正片(普通 HLS, 无加密、无防盗链),
# 预览图本身直接当动态封面用。
import re
import sys
import json
import html as htmllib
import requests
from urllib.parse import quote, urljoin

sys.path.append('..')
from base.spider import Spider

HOST = 'https://www.zbeen.com'
API = HOST + '/wp-json/wp/v2'
UA = ('Mozilla/5.0 (Linux; Android 13; RMX2173) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36')
HEADERS = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
LIST_FIELDS = 'id,title,date,content'
CHUNK = 512 * 1024  # 播放分片 Range 分块大小 (整包拉大分片会被源站卡住)


class Spider(Spider):
    def init(self, extend=''):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.classes_cache = None

    # ---------- 工具 ----------
    def get_json(self, url):
        try:
            r = self.s.get(url, timeout=25, verify=False)
            if r.status_code != 200:
                return None, {}
            return r.json(), r.headers
        except Exception:
            return None, {}

    def clean_title(self, raw):
        t = re.sub(r'<[^>]+>', '', raw or '')
        return htmllib.unescape(t).strip()

    def gif_of(self, post):
        m = re.search(r'https?://[^"\']+/vod\.gif', (post.get('content') or {}).get('rendered', ''))
        if not m:
            return ''
        # 站点给的地址里带双斜杠(m3u8//2026/...), 规整成单斜杠
        return re.sub(r'(?<!:)//+', '/', m.group(0))

    def img_proxy(self, url):
        return self.getProxyUrl() + '&type=img&url=' + quote(url, safe='')

    def play_proxy_url(self, url):
        return self.getProxyUrl() + '&type=play&url=' + quote(url, safe='')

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

    def posts_to_list(self, posts):
        out = []
        for p in posts or []:
            gif = self.gif_of(p)
            out.append({
                'vod_id': str(p['id']),
                'vod_name': self.clean_title((p.get('title') or {}).get('rendered', '')),
                'vod_pic': self.img_proxy(gif) if gif else '',
                'vod_remarks': (p.get('date') or '')[:10],
            })
        return out

    def get_classes(self):
        if self.classes_cache:
            return self.classes_cache
        classes = [{'type_id': '0', 'type_name': '最新'},
                   {'type_id': 'S:黄金', 'type_name': '黄金'},
                   {'type_id': 'S:圣水', 'type_name': '圣水'}]
        data, _ = self.get_json(API + '/categories?per_page=100&orderby=count&order=desc')
        for c in data or []:
            if c.get('count', 0) >= 20 and c.get('slug') != 'uncategorized':
                classes.append({'type_id': str(c['id']),
                                'type_name': self.clean_title(c.get('name', ''))})
        self.classes_cache = classes
        return classes

    # ---------- 接口 ----------
    def homeContent(self, filter):
        result = {'class': self.get_classes()}
        data, _ = self.get_json(API + '/posts?per_page=20&page=1&_fields=' + LIST_FIELDS)
        result['list'] = self.posts_to_list(data)
        return result

    def homeVideoContent(self):
        data, _ = self.get_json(API + '/posts?per_page=20&page=1&_fields=' + LIST_FIELDS)
        return {'list': self.posts_to_list(data)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        url = API + '/posts?per_page=20&page=%d&_fields=%s' % (pg, LIST_FIELDS)
        if tid and tid.startswith('S:'):
            from urllib.parse import quote
            url += '&search=' + quote(tid[2:])
        elif tid and tid != '0':
            url += '&categories=' + tid
        data, headers = self.get_json(url)
        total_pages = int(headers.get('X-WP-TotalPages', pg) or pg)
        return {'list': self.posts_to_list(data), 'page': pg,
                'pagecount': total_pages, 'limit': 20, 'total': total_pages * 20}

    def detailContent(self, ids):
        data, _ = self.get_json(API + '/posts/' + str(ids[0]) + '?_fields=' + LIST_FIELDS)
        if not data:
            return {'list': []}
        gif = self.gif_of(data)
        m3u8 = gif.replace('/vod.gif', '/index.m3u8') if gif else ''
        vod = {
            'vod_id': str(data['id']),
            'vod_name': self.clean_title((data.get('title') or {}).get('rendered', '')),
            'vod_pic': self.img_proxy(gif) if gif else '',
            'vod_remarks': (data.get('date') or '')[:10],
            'vod_play_from': '分块#直连',
            'vod_play_url': ('正片$' + m3u8 + '#正片$' + m3u8) if m3u8 else '',
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg)
        url = API + '/posts?per_page=20&page=%d&search=%s&_fields=%s' % (
            pg, quote(key), LIST_FIELDS)
        data, headers = self.get_json(url)
        total_pages = int(headers.get('X-WP-TotalPages', pg) or pg)
        return {'list': self.posts_to_list(data), 'page': pg,
                'pagecount': total_pages, 'total': total_pages * 20}

    def playerContent(self, flag, id, vipFlags):
        if flag and '直连' in flag:
            return {'parse': 0, 'url': id, 'header': {'User-Agent': UA}}
        return {'parse': 0, 'url': self.play_proxy_url(id),
                'header': {'User-Agent': UA}}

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
                    return [200, r.headers.get('Content-Type', 'image/gif'), r.content]
            except Exception:
                pass
            return [404, 'text/plain', b'']
        return [404, 'text/plain', b'']

    def isVideoFormat(self, url):
        return '.m3u8' in url or '.mp4' in url

    def manualVideoCheck(self):
        return False
