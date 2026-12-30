# -*- coding: utf-8 -*-
"""
屁屁影院（https://www.parrothatch.com/）TVBox Python 爬虫（type=3）
=================================================================
在 TVBox 设备端运行，由设备网络直接访问站点（不需要 lxi 服务器访问站点）。

支持：
  - 首页：31 个分类 + 最近更新（ajax/data JSON，回退首页 HTML）
  - 分类：HTML 列表页（约 36 条/页），支持分页
  - 详情：全部线路与选集（如新聊斋 5 条线路 × 30 集）
  - 搜索：站点搜索已关闭，读取 /rss.xml 最新 1000 条更新标题筛选
  - 播放：解析播放页 player_aaaa，m3u8 直链 parse=0；否则回退播放页 parse=1
  - 详情页路由 /single/、/product/、/news/、/drive/ 统一通过 /single/<id>.html 获取

运行契约：TVBox Python Spider（base.spider.Spider），与目录内其它 .py 源一致。
"""
import sys
import os
import re
import json
import html
import time
import ssl
import gzip
import zlib
import base64
import urllib.request
import urllib.error
import urllib.parse
import http.cookiejar

sys.path.append('..')

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

try:
    import requests as _requests
except Exception:
    _requests = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass


class Spider(_BaseSpider):

    SITE = 'https://www.parrothatch.com'
    HOSTS = ('www.parrothatch.com', 'parrothatch.com')
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/126.0 Safari/537.36')
    RECENT_TID = '500'
    TIMEOUT = 15

    # (type_id, type_name)，顺序与站点导航一致
    CLASSES = [
        ('500', '最近更新'),
        ('1', '电影'), ('2', '电视剧'), ('3', '综艺'), ('4', '动漫'),
        ('30', '爽文短剧'), ('36', '伦理片'),
        ('7', '动作片'), ('8', '喜剧片'), ('9', '爱情片'), ('10', '科幻片'),
        ('11', '恐怖片'), ('12', '剧情片'), ('29', '犯罪片'), ('13', '战争片'),
        ('14', '国产剧'), ('15', '港剧'), ('16', '台湾剧'), ('17', '韩剧'),
        ('18', '日剧'), ('31', '泰剧'), ('19', '欧美剧'), ('20', '海外剧'),
        ('21', '大陆综艺'), ('22', '日韩综艺'), ('23', '港台综艺'), ('24', '欧美综艺'),
        ('25', '国产动漫'), ('26', '日本动漫'), ('27', '欧美动漫'), ('28', '海外动漫'),
    ]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self._session = None
        self._opener = None
        self._rss_cache_text = ''
        self._rss_cache_time = 0.0

    def getName(self):
        return '屁屁影院'

    def init(self, extend=''):
        try:
            self._ensure_http()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    def _ensure_http(self):
        if self._opener is None:
            try:
                cj = http.cookiejar.CookieJar()
                ctx = ssl._create_unverified_context()
                self._opener = urllib.request.build_opener(
                    urllib.request.HTTPCookieProcessor(cj),
                    urllib.request.HTTPSHandler(context=ctx)
                )
            except Exception:
                self._opener = None
        if _requests is not None and self._session is None:
            try:
                s = _requests.Session()
                try:
                    s.verify = False
                except Exception:
                    pass
                self._session = s
            except Exception:
                self._session = None

    def _http(self, url, referer=None, timeout=None):
        """返回 (status, text)。requests 优先，失败自动改用 urllib。"""
        self._ensure_http()
        timeout = timeout or self.TIMEOUT
        headers = {
            'User-Agent': self.UA,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        }
        if referer:
            headers['Referer'] = referer

        if self._session is not None:
            try:
                r = self._session.get(url, headers=headers, timeout=timeout,
                                      verify=False, allow_redirects=True)
                try:
                    r.encoding = 'utf-8'
                except Exception:
                    pass
                return int(getattr(r, 'status_code', 0) or 0), (getattr(r, 'text', '') or '')
            except Exception:
                # 若 requests 因缺少依赖/网络库失败，改为 urllib；不要永久禁用。
                pass

        if self._opener is None:
            return 0, ''
        try:
            req = urllib.request.Request(url, headers=headers)
            resp = self._opener.open(req, timeout=timeout)
            status = getattr(resp, 'status', None) or getattr(resp, 'code', 200) or 200
            data = resp.read()
            enc = ''
            try:
                enc = (resp.headers.get('Content-Encoding') or '').lower()
            except Exception:
                pass
            if enc == 'gzip':
                try:
                    data = gzip.decompress(data)
                except Exception:
                    pass
            elif enc == 'deflate':
                try:
                    data = zlib.decompress(data)
                except Exception:
                    try:
                        data = zlib.decompress(data, -zlib.MAX_WBITS)
                    except Exception:
                        pass
            text = data.decode('utf-8', 'ignore')
            return int(status), text
        except urllib.error.HTTPError as e:
            try:
                text = e.read().decode('utf-8', 'ignore')
            except Exception:
                text = ''
            return int(getattr(e, 'code', 0) or 0), text
        except Exception:
            return 0, ''

    def _fetch_text(self, url, referer=None, timeout=None):
        status, text = 0, ''
        for attempt in range(2):
            status, text = self._http(url, referer, timeout)
            if status == 200 and text and len(text) >= 200:
                return text
            if 'Your IP is not allowed' in (text or ''):
                return ''
            if attempt == 0:
                try:
                    time.sleep(0.3)
                except Exception:
                    pass
        # 旧式 Cookie 自跳壳兜底：访问一次首页再重放
        if status != 200 or not text:
            try:
                self._http(self.SITE + '/', self.SITE + '/', timeout)
                status, text = self._http(url, referer, timeout)
            except Exception:
                pass
        return text if status == 200 and text else ''

    # ------------------------------------------------------------------
    # 通用解析工具
    # ------------------------------------------------------------------
    def _clean_text(self, s, multiline=False):
        s = str(s or '')
        if not s:
            return ''
        s = re.sub(r'<br\s*/?>', '\n', s, flags=re.I)
        s = re.sub(r'<[^>]+>', '', s)
        s = html.unescape(s)
        s = s.replace('\xa0', ' ').replace('&nbsp;', ' ')
        s = re.sub(r'[ \t\r\f\v]+', ' ', s)
        if multiline:
            s = re.sub(r'\n\s*\n+', '\n', s)
        else:
            s = re.sub(r'\s+', ' ', s)
        return s.strip()

    def _fix_url(self, url):
        url = html.unescape(str(url or '')).strip()
        if not url:
            return ''
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('http://') or url.startswith('https://'):
            return url
        if url.startswith('/'):
            return self.SITE + url
        return self.SITE + '/' + url

    def _is_media_url(self, url):
        try:
            p = urllib.parse.urlparse(url)
            hay = (p.path or '') + (('?' + p.query) if p.query else '')
            return re.search(r'\.(?:m3u8|mp4|flv|mkv|webm|ts|m4v|m3u)(?:$|[?#&])', hay, re.I) is not None
        except Exception:
            return False

    def _first_id(self, ids):
        if isinstance(ids, (list, tuple)):
            s = ids[0] if ids else ''
        else:
            s = ids
        s = str(s or '').strip()
        if not s:
            return ''
        s = s.split('###')[0]
        # 兼容 klhj.php 风格的多段 ids，例如 "0,1087928"
        if ',' in s:
            for part in reversed(s.split(',')):
                part = part.strip()
                if part:
                    s = part
                    break
        m = re.search(r'/(?:single|product|news|drive|voddetail)/(\d+)(?:\.html|/)?', s, re.I)
        if m:
            return m.group(1)
        if s.isdigit():
            return s
        m = re.search(r'(\d+)', s)
        return m.group(1) if m else ''

    # ------------------------------------------------------------------
    # 列表卡片 / 分页
    # ------------------------------------------------------------------
    def _parse_cards(self, page):
        out = []
        seen = set()
        if not page:
            return out
        for m in re.finditer(r'<a\b[^>]*stui-vodlist__thumb[^>]*>[\s\S]*?</a>', page, re.I):
            block = m.group(0)
            hm = re.search(r'href="[^"]*/(?:single|product|news|drive)/(\d+)\.html"', block, re.I)
            if not hm:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue
            tm = re.search(r'\btitle="([^"]*)"', block, re.I)
            if not tm:
                continue
            title = self._clean_text(tm.group(1))
            if not title:
                continue

            pm = re.search(r'\bdata-original="([^"]*)"', block, re.I)
            if not pm:
                pm = re.search(r'<img\b[^>]*\bsrc="([^"]*)"', block, re.I)
            if not pm:
                pm = re.search(r'background(?:-image)?\s*:\s*url\(\s*[\'"]?([^\'")]+)', block, re.I)
            pic = html.unescape(pm.group(1)).strip() if pm else ''
            if ('/statics/img/load.gif' in pic) or ('/statics/icon/' in pic) or pic.lower().startswith('data:'):
                pic = ''
            pic = self._fix_url(pic)

            rm = re.search(r'<span[^>]*class="[^"]*pic-text[^"]*"[^>]*>([\s\S]*?)</span>', block, re.I)
            remarks = self._clean_text(rm.group(1)) if rm else ''
            if remarks == title:
                remarks = ''

            seen.add(vid)
            out.append({
                'vod_id': vid,
                'vod_name': title[:100],
                'vod_remarks': remarks,
                'vod_pic': pic,
            })
        return out

    def _parse_page_count(self, page):
        if not page:
            return 1
        m = re.search(r'<ul[^>]*class="[^"]*stui-page[^"]*"[^>]*>([\s\S]*?)</ul>', page, re.I)
        if not m:
            return 1
        scope = m.group(1)
        text = self._clean_text(scope)
        nm = re.search(r'(\d+)\s*/\s*(\d+)', text)
        if nm:
            return max(1, int(nm.group(2)))
        nums = re.findall(r'show/\d+--------(\d+)---\.html', scope, re.I)
        if nums:
            return max(1, max(int(x) for x in nums))
        nums = re.findall(r'-(\d+)/?', scope)
        if nums:
            return max(1, max(int(x) for x in nums))
        return 1

    def _extract_people(self, d, label):
        m = re.search(re.escape(label) + r'：\s*</span>([\s\S]*?)</p>', d, re.I)
        if not m:
            return ''
        block = m.group(1)
        names = [self._clean_text(x) for x in re.findall(r'<a[^>]*>([\s\S]*?)</a>', block, re.I)]
        names = [x for x in names if x]
        if not names:
            x = self._clean_text(block)
            if x:
                names = [x]
        result = []
        for x in names:
            if x not in result:
                result.append(x)
        return ','.join(result)

    def _parse_lines(self, d):
        froms = []
        groups = []
        used = set()
        parts = re.split(r'(?=<div[^>]*class="[^"]*stui-pannel stui-pannel-bg clearfix[^"]*"[^>]*>)', d, flags=re.I)
        for panel in parts:
            if 'stui-content__playlist' not in panel:
                continue
            line_name = ''
            hm = re.search(r'<h3[^>]*class="[^"]*title[^"]*"[^>]*>([\s\S]*?)</h3>', panel, re.I)
            if hm:
                line_name = self._clean_text(hm.group(1))

            eps = []
            seen_href = set()
            for ul in re.findall(r'<ul[^>]*class="[^"]*stui-content__playlist[^"]*"[^>]*>([\s\S]*?)</ul>', panel, re.I):
                for am in re.finditer(r'<a[^>]*href="([^"]*/bofang/[^"]*)"[^>]*>([\s\S]*?)</a>', ul, re.I):
                    href = am.group(1).strip()
                    if not href:
                        continue
                    if not href.startswith('http'):
                        href = self._fix_url(href)
                    if href in seen_href:
                        continue
                    seen_href.add(href)
                    ep = self._clean_text(am.group(2))
                    if not ep:
                        ep = '第%d集' % (len(eps) + 1)
                    eps.append((ep, href))
            if not eps:
                continue

            base = re.sub(r'[$#]', ' ', line_name)
            base = re.sub(r'\s+', ' ', base).strip()
            if not base:
                base = '线路%d' % (len(froms) + 1)
            candidate = base
            k = 2
            while candidate in used:
                candidate = '%s(%d)' % (base, k)
                k += 1
            used.add(candidate)

            ep_strs = []
            for i, (ep, href) in enumerate(eps):
                safe = re.sub(r'[$#]', ' ', ep).strip()
                if not safe:
                    safe = '第%d集' % (i + 1)
                ep_strs.append(safe + '$' + href)
            froms.append(candidate)
            groups.append('#'.join(ep_strs))
        return froms, groups

    def _parse_detail(self, raw, vid):
        raw = str(raw or '')
        if not raw:
            return None
        d = html.unescape(raw)

        # 片名：优先取 /bofang/ 海报/卡片锚点 title，避免 h1 打分混入
        name = ''
        m = re.search(r'<a\b[^>]*stui-vodlist__thumb[^>]*href="[^"]*/bofang/[^"]*"[^>]*\btitle="([^"]+)"', raw, re.I)
        if not m:
            m = re.search(r'<a\b[^>]*href="[^"]*/bofang/[^"]*"[^>]*\btitle="([^"]+)"', raw, re.I)
        if m:
            name = self._clean_text(m.group(1))
        if not name:
            m = re.search(r'<h1[^>]*class="[^"]*title[^"]*"[^>]*>([\s\S]*?)</h1>', raw, re.I)
            if m:
                h1 = re.sub(r'<span[^>]*class="[^"]*score[^"]*"[^>]*>[\s\S]*?</span>', '', m.group(1), flags=re.I)
                name = self._clean_text(h1)
        if not name:
            m = re.search(r'<title>([\s\S]*?)</title>', d, re.I)
            if m:
                t = self._clean_text(m.group(1))
                mm = re.search(r'《([^》]+)》', t)
                if mm:
                    name = mm.group(1).strip()
                else:
                    name = re.split(r'[-_]', t)[0].strip()
        if not name:
            name = '影片' + str(vid)

        # 海报
        pic = ''
        for im in re.findall(r'<img\b[^>]*>', raw, re.I):
            if 'lazyload' not in im.lower():
                continue
            pm = re.search(r'\bdata-original="([^"]+)"', im, re.I) or re.search(r'\bsrc="([^"]+)"', im, re.I)
            if not pm:
                continue
            src = html.unescape(pm.group(1)).strip()
            if (not src) or ('/statics/img/load.gif' in src) or ('/statics/icon/' in src) or src.lower().startswith('data:'):
                continue
            pic = self._fix_url(src)
            break
        if not pic:
            pm = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']', raw, re.I)
            if pm:
                pic = self._fix_url(html.unescape(pm.group(1)))

        # 简介：优先 meta description，回退 detail-content / detail-sketch
        content = ''
        mm = re.search(r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', raw, re.I | re.S)
        if mm:
            meta = self._clean_text(mm.group(1))
            cm = re.search(r'(?:剧情简介|剧情介绍)\s*[:：]\s*(.*)$', meta, re.S)
            content = cm.group(1).strip() if cm else meta
        if not content:
            for pat in (
                r'<p[^>]*class="[^"]*detail-content[^"]*"[^>]*>([\s\S]*?)</p>',
                r'<span[^>]*class="[^"]*detail-content[^"]*"[^>]*>([\s\S]*?)</span>',
                r'<div[^>]*class="[^"]*detail-content[^"]*"[^>]*>([\s\S]*?)</div>',
                r'<span[^>]*class="[^"]*detail-sketch[^"]*"[^>]*>([\s\S]*?)</span>',
                r'<p[^>]*class="[^"]*detail-sketch[^"]*"[^>]*>([\s\S]*?)</p>',
            ):
                t = re.search(pat, d, re.I)
                if t:
                    val = self._clean_text(t.group(1), True)
                    if val:
                        content = val
                        break
        content = content[:3000]

        actor = self._extract_people(d, '主演')
        director = self._extract_people(d, '导演')

        classify = ''
        tm = re.search(r'类型：</span>([\s\S]*?)(?=<span[^>]*class="[^"]*split-line[^"]*"|</p>)', d, re.I)
        if tm:
            anchors = re.findall(r'<a[^>]*>([\s\S]*?)</a>', tm.group(1), re.I)
            if anchors:
                cs = []
                for a in anchors:
                    x = self._clean_text(a)
                    if x and x not in cs:
                        cs.append(x)
                classify = ','.join(cs)
            else:
                classify = self._clean_text(tm.group(1))

        area = ''
        am = re.search(r'地区：</span>\s*(?:<a[^>]*>([\s\S]*?)</a>|([^<]*))', d, re.I)
        if am:
            area = self._clean_text((am.group(1) or am.group(2) or ''))

        year = ''
        ym = re.search(r'年份：</span>\s*(?:<a[^>]*>([\s\S]*?)</a>|([^<]*))', d, re.I)
        if ym:
            year = self._clean_text((ym.group(1) or ym.group(2) or ''))

        update = ''
        um = re.search(r'更新：</span>\s*([^<]*)', d, re.I)
        if um:
            update = self._clean_text(um.group(1))

        froms, groups = self._parse_lines(d)
        if not froms:
            return None
        # 站点对不存在/已删除的 ID 会返回随机内容页；播放链接必须指向该视频自身
        if ('/bofang/%s-' % vid) not in raw:
            return None
        remarks = update if update else ('%d条线路' % len(froms))

        return {
            'vod_id': str(vid),
            'vod_name': name[:100],
            'vod_pic': pic,
            'vod_content': content,
            'vod_actor': actor,
            'vod_director': director,
            'vod_score': '',
            'vod_remarks': remarks,
            'vod_area': area,
            'vod_year': year,
            'vod_lang': '',
            'vod_class': classify,
            'type_name': classify,
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(groups),
        }

    # ------------------------------------------------------------------
    # 播放解析
    # ------------------------------------------------------------------
    def _extract_player(self, text):
        out = {'url': '', 'from': ''}
        if not text:
            return out
        pos = -1
        for key in ('player_aaaa', 'player_data'):
            p = text.find(key)
            if p != -1:
                pos = p
                break
        raw = ''
        if pos != -1:
            start = text.find('{', pos)
            if start != -1:
                depth = 0
                in_str = False
                esc = False
                for i in range(start, len(text)):
                    c = text[i]
                    if esc:
                        esc = False
                        continue
                    if c == '\\':
                        esc = True
                        continue
                    if c == '"':
                        in_str = not in_str
                        continue
                    if in_str:
                        continue
                    if c == '{':
                        depth += 1
                    elif c == '}':
                        depth -= 1
                        if depth == 0:
                            raw = text[start:i + 1]
                            break
        if raw:
            data = None
            try:
                data = json.loads(raw)
            except Exception:
                try:
                    data = json.loads(raw.replace('\\/', '/'))
                except Exception:
                    data = None
            if isinstance(data, dict):
                out['from'] = str(data.get('from') or '')
                url = str(data.get('url') or '')
                enc = str(data.get('encrypt') if data.get('encrypt') is not None else '0')
                if url:
                    url = url.replace('\\/', '/').strip()
                    if enc == '1':
                        url = urllib.parse.unquote(url)
                    elif enc == '2':
                        try:
                            url = urllib.parse.unquote(base64.b64decode(url).decode('utf-8', 'ignore'))
                        except Exception:
                            pass
                    out['url'] = url
        if not out['url']:
            flat = text.replace('\\/', '/')
            m = re.search(r'https?://[^"\'\s<>]+\.(?:m3u8|mp4)(?:\?[^"\'\s<>]*)?', flat, re.I)
            if m:
                out['url'] = html.unescape(m.group(0))
        return out

    def _resolve_master(self, url, referer):
        if not url or '.m3u8' not in url.lower():
            return url
        status, body = self._http(url, referer, timeout=10)
        if status != 200 or '#EXT-X-STREAM-INF' not in (body or ''):
            return url
        candidates = []
        for line in re.split(r'\r?\n', body or ''):
            line = line.strip().replace('\\/', '/')
            if not line or line.startswith('#'):
                continue
            candidates.append(urllib.parse.urljoin(url, line))
            if len(candidates) >= 3:
                break
        for sub in candidates:
            st, txt = self._http(sub, referer, timeout=8)
            if st == 200 and '#EXTM3U' in (txt or ''):
                return sub
        return url

    def _normalize_play_url(self, value):
        s = str(value or '').strip()
        if not s:
            return ''
        if s.startswith('//'):
            s = 'https:' + s
        if s.startswith('/'):
            s = self.SITE + s
        try:
            p = urllib.parse.urlparse(s)
        except Exception:
            return ''
        if p.scheme not in ('http', 'https'):
            return ''
        host = (p.hostname or '').lower()
        if host not in self.HOSTS:
            return ''
        if not (p.path or '').startswith('/bofang/'):
            return ''
        return s

    # ------------------------------------------------------------------
    # MacCMS ajax/data
    # ------------------------------------------------------------------
    def _fetch_ajax(self, tid, page):
        page = max(1, int(page or 1))
        query = 'mid=1&page=%d' % page
        if str(tid) != self.RECENT_TID and str(tid) != '':
            query += '&tid=' + urllib.parse.quote(str(tid))
        for path in ('/index.php/ajax/data.html?', '/ajax/data.html?'):
            status, text = self._http(self.SITE + path + query, self.SITE + '/')
            if status != 200 or not text:
                continue
            try:
                data = json.loads(text)
            except Exception:
                continue
            if not isinstance(data, dict) or not isinstance(data.get('list'), list):
                continue
            if data.get('code') is not None and int(data.get('code')) != 1:
                continue
            items = []
            for v in data.get('list') or []:
                if not isinstance(v, dict) or not v.get('vod_id'):
                    continue
                pic = html.unescape(str(v.get('vod_pic') or '')).strip()
                items.append({
                    'vod_id': str(v.get('vod_id')),
                    'vod_name': self._clean_text(str(v.get('vod_name') or ''))[:100],
                    'vod_remarks': self._clean_text(str(v.get('vod_remarks') or '')),
                    'vod_pic': self._fix_url(pic),
                })
            return {
                'list': items,
                'page': int(data.get('page') or page),
                'pagecount': int(data.get('pagecount') or 1),
                'limit': int(data.get('limit') or len(items)),
                'total': int(data.get('total') or len(items)),
            }
        return None

    # ------------------------------------------------------------------
    # 搜索（RSS 最新 1000 条更新标题索引）
    # ------------------------------------------------------------------
    def _get_rss(self):
        now = time.time()
        if self._rss_cache_text and (now - self._rss_cache_time) < 300:
            return self._rss_cache_text
        text = self._fetch_text(self.SITE + '/rss.xml', self.SITE + '/')
        if text:
            self._rss_cache_text = text
            self._rss_cache_time = now
        return text

    def _split_rss_title(self, title):
        title = re.sub(r'\s+', ' ', str(title or '')).strip()
        if not title:
            return '', ''
        parts = title.split(' ')
        if len(parts) > 1:
            last = parts[-1]
            pat = (r'^(?:更新至\S*|第\s*\d+\s*[集期话]\S*|全\s*\d+\s*集\S*|\d+\s*集全\S*|'
                   r'HD\S*|TC\S*|BD\S*|正片\S*|完结\S*|已完结\S*|超清\S*|高清\S*|抢先\S*|'
                   r'中字\S*|国语\S*|粤语\S*|1080P\S*|720P\S*|4K\S*|更新\S*|连载\S*|第\s*\d+\s*期\S*)$')
            if re.match(pat, last, re.I):
                name = ' '.join(parts[:-1]).strip()
                if name:
                    return name, last
        return title, ''

    # ------------------------------------------------------------------
    # TVBox Spider 契约
    # ------------------------------------------------------------------
    def homeContent(self, filter=True):
        try:
            result = {
                'class': [{'type_name': name, 'type_id': tid} for tid, name in self.CLASSES],
                'filters': {},
            }
            return result
        except Exception:
            return {'class': [], 'filters': {}}

    def homeVideoContent(self):
        try:
            ajax = self._fetch_ajax(self.RECENT_TID, 1)
            if ajax and ajax.get('list'):
                return {'list': ajax['list'][:12]}
            page = self._fetch_text(self.SITE + '/', self.SITE + '/')
            if page:
                return {'list': self._parse_cards(page)[:12]}
        except Exception:
            pass
        return {'list': []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            tid = str(tid)
            try:
                pg = max(1, int(pg or 1))
            except Exception:
                pg = 1

            if tid == self.RECENT_TID:
                ajax = self._fetch_ajax(tid, pg)
                if ajax and (ajax.get('list') or pg > 1):
                    return {'list': ajax['list'], 'page': ajax['page'],
                            'pagecount': ajax['pagecount'], 'limit': ajax['limit'],
                            'total': ajax['total']}
                if pg == 1:
                    page = self._fetch_text(self.SITE + '/', self.SITE + '/')
                    cards = self._parse_cards(page)[:60] if page else []
                    return {'list': cards, 'page': 1, 'pagecount': 1,
                            'limit': len(cards), 'total': len(cards)}
                return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}

            if tid not in [x[0] for x in self.CLASSES]:
                return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}

            if pg == 1:
                url = '%s/show/%s-----------.html' % (self.SITE, tid)
            else:
                url = '%s/show/%s--------%d---.html' % (self.SITE, tid, pg)
            page = self._fetch_text(url, self.SITE + '/')
            cards = self._parse_cards(page) if page else []
            pagecount = self._parse_page_count(page) if page else 1
            if not cards:
                ajax = self._fetch_ajax(tid, pg)
                if ajax and (ajax.get('list') or pg > 1):
                    return {'list': ajax['list'], 'page': ajax['page'],
                            'pagecount': ajax['pagecount'], 'limit': ajax['limit'],
                            'total': ajax['total']}
            return {'list': cards, 'page': pg, 'pagecount': pagecount,
                    'limit': len(cards),
                    'total': pagecount * max(1, len(cards))}
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 0, 'total': 0}

    def searchContent(self, key, quick=False, pg='1'):
        empty = {'list': [], 'page': 1, 'pagecount': 1, 'limit': 0, 'total': 0}
        try:
            keyword = str(key or '').strip()
            if not keyword:
                return empty
            try:
                page = max(1, int(pg or 1))
            except Exception:
                page = 1
            rss = self._get_rss()
            if not rss:
                return empty
            items = re.findall(r'<item>([\s\S]*?)</item>', rss, re.I)
            matches = []
            seen = set()
            kw = keyword.lower()
            for it in items:
                tm = re.search(r'<title>\s*<!\[CDATA\[([\s\S]*?)\]\]>\s*</title>', it, re.I)
                if not tm:
                    tm = re.search(r'<title>([\s\S]*?)</title>', it, re.I)
                if not tm:
                    continue
                title = html.unescape(tm.group(1)).strip()
                if not title:
                    continue
                if kw not in title.lower():
                    continue
                lm = re.search(r'<link>([\s\S]*?)</link>', it, re.I)
                if not lm:
                    continue
                im = re.search(r'/(?:product|single)/(\d+)\.html', lm.group(1), re.I)
                if not im:
                    continue
                vid = im.group(1)
                if vid in seen:
                    continue
                seen.add(vid)
                name, remark = self._split_rss_title(title)
                if not name:
                    name = title
                matches.append({
                    'vod_id': vid,
                    'vod_name': name[:100],
                    'vod_remarks': remark,
                    'vod_pic': '',
                })
            per = 30
            total = len(matches)
            pagecount = max(1, (total + per - 1) // per)
            start = (page - 1) * per
            sliced = matches[start:start + per]
            return {'list': sliced, 'page': page, 'pagecount': pagecount,
                    'limit': len(sliced), 'total': total}
        except Exception:
            return empty

    def searchContentPage(self, key, quick=False, pg='1'):
        return self.searchContent(key, quick, pg)

    def detailContent(self, ids):
        try:
            vid = self._first_id(ids)
            if not vid:
                return {'list': []}
            raw = self._fetch_text('%s/single/%s.html' % (self.SITE, vid), self.SITE + '/')
            if not raw:
                return {'list': []}
            d = self._parse_detail(raw, vid)
            return {'list': [d]} if d else {'list': []}
        except Exception:
            return {'list': []}

    def playerContent(self, flag, id, vipFlags=None):
        header = {'User-Agent': self.UA, 'Referer': self.SITE + '/'}
        # 非法/外部地址不抓取，也不交给播放器当网页解析
        fallback = {'parse': 1, 'playUrl': '', 'url': '', 'header': header}
        try:
            url = self._normalize_play_url(id)
            if not url:
                return fallback
            status, raw = self._http(url, self.SITE + '/')
            if status != 200 or not raw:
                return {'parse': 1, 'playUrl': '', 'url': url, 'header': header}
            pd = self._extract_player(raw)
            target = str(pd.get('url') or '').strip()
            if target.startswith('//'):
                target = 'https:' + target
            if target.startswith('http://') or target.startswith('https://'):
                if self._is_media_url(target):
                    target = self._resolve_master(target, self.SITE + '/')
                    return {'parse': 0, 'playUrl': '', 'url': target, 'header': header}
                return {'parse': 1, 'playUrl': '', 'url': target, 'header': header}
            return {'parse': 1, 'playUrl': '', 'url': url, 'header': header}
        except Exception:
            return fallback

    def isVideoFormat(self, url):
        u = str(url or '').lower()
        return '.m3u8' in u or '.mp4' in u or '.flv' in u or '.mkv' in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            if self._session is not None:
                self._session.close()
        except Exception:
            pass
        self._session = None
        self._opener = None

    def close(self):
        self.destroy()
