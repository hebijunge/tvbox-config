# -*- coding: utf-8 -*-
"""
新视觉影院 (www.sypfjy.com) - T4
- 正常卡图, 不带域名池
- 直连优先 parse=0
"""
import re
import json

try:
    from urllib.parse import quote as _quote3, unquote as _unquote3
except Exception:
    _quote3 = None
    _unquote3 = None
try:
    from urllib import quote as _quote2, unquote as _unquote2
except Exception:
    _quote2 = None
    _unquote2 = None
try:
    from urllib.request import urlopen as _urlopen, Request as _Request
    from urllib.request import HTTPError as _HTTPError
except Exception:
    from urllib2 import urlopen as _urlopen, Request as _Request
    from urllib2 import HTTPError as _HTTPError
try:
    import gzip
    from io import BytesIO as _BytesIO
except Exception:
    gzip = None
    _BytesIO = None
try:
    import zlib
except Exception:
    zlib = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def __init__(self):
            pass

try:
    _STR = basestring
except NameError:
    _STR = str
try:
    _UNI = unicode
except NameError:
    _UNI = str


def _chr(n):
    try:
        return unichr(n)
    except NameError:
        return chr(n)


def _txt(s):
    if s is None:
        return u''
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode('utf-8')
        except Exception:
            return s.decode('utf-8', 'ignore')
    return _UNI(s)


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    try:
        return len(s.encode('utf-8'))
    except Exception:
        return len(_txt(s))


def _q(s):
    """quote: 中文先转 utf-8 字节再 quote, 返回 unicode"""
    s = _txt(s)
    if not s:
        return u''
    if _quote3 is not None:
        try:
            return _txt(_quote3(s.encode('utf-8'), safe=''))
        except Exception:
            pass
    if _quote2 is not None:
        try:
            return _txt(_quote2(s.encode('utf-8'), safe=''))
        except Exception:
            pass
    return s


def _unq(s):
    """unquote: 先转 utf-8 字节再解码, 否则 py2 的 urllib.unquote 接 unicode 入参会把 %XX 展开成 latin-1 乱码"""
    s = _txt(s)
    if not s:
        return u''
    b = s.encode('utf-8')
    if _unquote3 is not None:
        try:
            return _txt(_unquote3(b))
        except Exception:
            pass
    if _unquote2 is not None:
        try:
            return _txt(_unquote2(b))
        except Exception:
            pass
    return s


def _log(s):
    try:
        print(s)
    except Exception:
        try:
            print(_txt(s).encode('utf-8'))
        except Exception:
            pass


def _html_unescape(s):
    s = _txt(s)
    if not s:
        return u''
    try:
        import html as _htmlmod
        return _txt(_htmlmod.unescape(s))
    except Exception:
        pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _txt(_HP().unescape(s))
    except Exception:
        pass
    s = re.sub(u'&#(\d+);', lambda m: _chr(int(m.group(1))), s)
    s = re.sub(u'&#x([0-9a-fA-F]+);', lambda m: _chr(int(m.group(1), 16)), s)
    for a, b in ((u'&amp;', u'&'), (u'&lt;', u'<'), (u'&gt;', u'>'),
                 (u'&quot;', u'"'), (u'&nbsp;', u' '), (u'&#39;', u"'")):
        s = s.replace(a, b)
    return s


def _gunzip(data):
    if not data:
        return None
    if gzip is not None and _BytesIO is not None:
        try:
            return gzip.GzipFile(fileobj=_BytesIO(data)).read()
        except Exception:
            pass
    if zlib is not None:
        try:
            d = zlib.decompressobj(31)
            out = d.decompress(data)
            try:
                _eof = d.eof
            except Exception:
                _eof = False
            if out:
                return out
        except Exception:
            pass
    return None


_SAFE_PATH = u"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~/!$&'()*+,;=:@"
_SAFE_Q = u"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~!$&'()*+,;=:@/?%"


def _pct(s, safe):
    s = _txt(s)
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == u'%' and i + 2 < n:
            h = s[i + 1:i + 3]
            ok = True
            for c in h:
                if c not in u'0123456789abcdefABCDEF':
                    ok = False
                    break
            if ok:
                out.append(s[i:i + 3])
                i += 3
                continue
        if ch in safe:
            out.append(ch)
        else:
            for b in bytearray(ch.encode('utf-8')):
                out.append(u'%%%02X' % b)
        i += 1
    return u''.join(out)


def _norm_path(url):
    """取流 URL 的 path+query 做百分号编码(原始中文进请求行会在 CPython 下抛 UnicodeEncodeError)"""
    url = _txt(url)
    if not url:
        return url
    m = re.match(u'^([A-Za-z][A-Za-z0-9+.-]*://[^/]*)(.*)$', url, re.S)
    if m:
        head, rest = m.group(1), m.group(2)
    else:
        head, rest = u'', url
    if u'?' in rest:
        path, query = rest.split(u'?', 1)
        return head + _pct(path, _SAFE_PATH) + u'?' + _pct(query, _SAFE_Q)
    return head + _pct(rest, _SAFE_PATH)


def _http_get(url, headers=None, timeout=12):
    """返回 (status, body_bytes); 失败返回 (0, b'')"""
    url = _norm_path(url)
    try:
        req = _Request(url, headers=dict(headers or {}))
        try:
            resp = _urlopen(req, timeout=timeout)
        except _HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b''
            return (e.code, body)
        try:
            body = resp.read()
        except Exception as e:
            body = getattr(e, 'partial', b'') or b''
        try:
            code = resp.getcode()
        except Exception:
            code = 200
        try:
            resp.close()
        except Exception:
            pass
        if body[:2] == b'\x1f\x8b':
            g = _gunzip(body)
            if g:
                body = g
        return (code, body)
    except Exception:
        return (0, b'')


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.name = u"新视觉影院"
        self.host = u"https://www.sypfjy.com"
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.host,
        }

    def getName(self):
        return self.name

    def init(self, extend=''):
        pass

    def destroy(self):
        pass

    def isVideoFormat(self, url):
        u = _txt(url).lower()
        return any(u.endswith(f) for f in (u'.m3u8', u'.mp4', u'.flv', u'.ts'))

    def manualVideoCheck(self):
        return 0

    def getDependence(self):
        return ""

    def localProxy(self, params):
        return [404, "text/plain", ""]

    def _fetch(self, url, timeout=12, retries=0):
        for _ in range(retries + 1):
            code, body = _http_get(url, headers=self.header, timeout=timeout)
            if code == 200 and body:
                try:
                    return body.decode('utf-8')
                except Exception:
                    return body.decode('utf-8', 'ignore')
        return u''

    def _fetch_retry(self, url, ok=None, attempts=3, timeout=12):
        """站方偶发回空结果页/截断页(沙箱出口亦然): 按 ok 标记验完整, 不过则重试, 保留最长一次"""
        best = u''
        for _ in range(attempts):
            html = self._fetch(url, timeout=timeout)
            if html and len(html) > len(best):
                best = html
            if html and (ok is None or ok(html)):
                return html
        return best

    def _fix_url(self, url):
        url = _txt(url).strip()
        if not url:
            return u''
        if url.startswith(u'//'):
            return u'https:' + url
        if url.startswith(u'/'):
            return self.host + url
        return url

    def _parse_pic(self, block):
        for m in re.finditer(u'<img[^>]+>', _txt(block)):
            tag = m.group(0)
            dm = re.search(u'data-src="([^"]+)"', tag)
            sm = re.search(u'\\ssrc="([^"]+)"', tag)
            pic = u''
            if dm:
                pic = _txt(dm.group(1))
            elif sm:
                pic = _txt(sm.group(1))
            if not pic:
                continue
            if pic.startswith(u'data:image'):
                continue
            if u'loading.png' in pic:
                continue
            return self._fix_url(pic)
        return u''

    def _parse_list_item(self, block):
        block = _txt(block)
        m = re.search(u'href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"', block)
        name = u''
        if m:
            vid = m.group(1)
            name = _html_unescape(m.group(2)).strip()
        else:
            m = re.search(u'href="/voddetail/(\d+)\.html"', block)
            if not m:
                return None
            vid = m.group(1)
        if not name:
            m2 = re.search(u'<a[^>]*href="/voddetail/' + vid + u'\.html"[^>]*>([^<]+)</a>', block)
            if m2:
                name = _html_unescape(m2.group(1)).strip()
        pic = self._parse_pic(block)
        rm = u''
        cm = re.search(u'<div class="module-item-caption">(.*?)</div>', block, re.S)
        if cm:
            parts = []
            for p in re.findall(u'<span[^>]*>([^<]*)</span>', cm.group(1)):
                t = _html_unescape(p).strip()
                if t:
                    parts.append(t)
            rm = u' / '.join(parts)
        return {u'vod_id': vid, u'vod_name': name, u'vod_pic': pic, u'vod_remarks': rm}

    def _parse_items(self, html):
        out = []
        seen = set()
        for part in _txt(html).split(u'<div class="module-item">')[1:]:
            try:
                v = self._parse_list_item(part)
            except Exception:
                v = None
            if v and v.get(u'vod_id') not in seen:
                seen.add(v[u'vod_id'])
                out.append(v)
        return out

    def _tids(self):
        return [u'dsj', u'dianying', u'dongman', u'remenduanju', u'zongyi',
                u'tiyusaishi', u'hanju', u'riju', u'taiju', u'haiwaiju', u'oumeiju']

    def _norm_tid(self, tid):
        t = _txt(tid).strip()
        if not t:
            return u'dsj'
        if u'/vodshow/' in t:
            m = re.search(u'/vodshow/([^/\\-\\?]+)', t)
            if m:
                t = m.group(1)
        elif t.startswith(u'http'):
            m = re.search(u'/vodtype/([^/\\.\\?]+)', t)
            if m:
                t = m.group(1)
        t = t.strip(u'/')
        if t == u'1':
            return u'dianying'
        if t == u'2':
            return u'dsj'
        if t in self._tids():
            return t
        return u'dsj'

    def _build_vodshow(self, tid, area, order, cls, lang, pg, year):
        """12 段位: tid-area-order-class-lang-_-_-_-page-_-_-year
        页码与排序一律写明: 页码段留空时站方回空列表(实测), 排序默认 time"""
        tid = self._norm_tid(tid)
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        order = _txt(order or u'time')
        if order in (u'hits_week', u'hits_month'):
            order = u'hits'
        if order not in (u'time', u'hits', u'score'):
            order = u'time'
        segs = [tid, _q(area), order, _q(cls), _q(lang), u'', u'', u'', _txt(pg), u'', u'', _q(year)]
        return self.host + u'/vodshow/' + u'-'.join(segs) + u'.html'

    def _parse_extend(self, extend):
        if not extend:
            return {}
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, _STR):
            try:
                d = json.loads(_txt(extend))
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
            return {}
        return {}

    def _classes(self):
        return [
            {u'type_name': u'电视剧', u'type_id': u'dsj'},
            {u'type_name': u'电影', u'type_id': u'dianying'},
            {u'type_name': u'动漫', u'type_id': u'dongman'},
            {u'type_name': u'短剧', u'type_id': u'remenduanju'},
            {u'type_name': u'综艺', u'type_id': u'zongyi'},
            {u'type_name': u'体育', u'type_id': u'tiyusaishi'},
            {u'type_name': u'韩剧', u'type_id': u'hanju'},
            {u'type_name': u'日剧', u'type_id': u'riju'},
            {u'type_name': u'台剧', u'type_id': u'taiju'},
            {u'type_name': u'海外剧', u'type_id': u'haiwaiju'},
            {u'type_name': u'欧美剧', u'type_id': u'oumeiju'},
        ]

    def _filters(self):
        order_vals = [{u'n': u'时间排序', u'v': u'time'},
                      {u'n': u'人气排序', u'v': u'hits'},
                      {u'n': u'评分排序', u'v': u'score'}]
        area_vals = [{u'n': u'全部', u'v': u''}]
        for a in [u'内地', u'香港', u'台湾', u'韩国', u'日本', u'美国', u'泰国', u'英国', u'新加坡', u'其他']:
            area_vals.append({u'n': a, u'v': a})
        class_vals = [{u'n': u'全部', u'v': u''}]
        for c in [u'古装', u'战争', u'青春偶像', u'喜剧', u'家庭', u'犯罪', u'动作', u'奇幻',
                  u'剧情', u'历史', u'经典', u'科幻', u'悬疑', u'爱情', u'惊悚', u'恐怖',
                  u'灾难', u'网剧', u'商战', u'乡村', u'情景', u'武侠', u'冒险', u'谍战', u'其他']:
            class_vals.append({u'n': c, u'v': c})
        lang_vals = [{u'n': u'全部', u'v': u''}]
        for l in [u'国语', u'英语', u'粤语', u'闽南语', u'韩语', u'日语', u'其它']:
            lang_vals.append({u'n': l, u'v': l})
        year_vals = [{u'n': u'全部', u'v': u''}]
        for y in range(2026, 1999, -1):
            year_vals.append({u'n': _txt(y), u'v': _txt(y)})
        filters = {}
        for c in self._classes():
            filters[c[u'type_id']] = [
                {u'key': u'area', u'name': u'地区', u'value': area_vals},
                {u'key': u'class', u'name': u'类型', u'value': class_vals},
                {u'key': u'lang', u'name': u'语言', u'value': lang_vals},
                {u'key': u'year', u'name': u'年份', u'value': year_vals},
                {u'key': u'order', u'name': u'排序', u'value': order_vals},
            ]
        return filters

    def homeContent(self, filter=''):
        try:
            lst = self.homeVideoContent(1).get(u'list', [])
        except Exception:
            lst = []
        return {u'class': self._classes(), u'filters': self._filters(), u'list': lst}

    def homeVideoContent(self, pg=1):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        items = []
        try:
            html = self._fetch_retry(self.host,
                                     lambda h: h.count(u'module-item') > 50, 2)
            items = self._parse_items(html)
        except Exception:
            items = []
        per = 24
        total = len(items)
        pc = (total + per - 1) // per if total else 1
        start = (pg - 1) * per
        return {u'list': items[start:start + per], u'page': pg,
                u'pagecount': pc, u'limit': per, u'total': total}

    def categoryContent(self, tid, pg=1, filter='', extend=''):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        ext = self._parse_extend(extend)
        area = _txt(ext.get(u'area', u''))
        cls = _txt(ext.get(u'class', u''))
        year = _txt(ext.get(u'year', u''))
        lang = _txt(ext.get(u'lang', u''))
        order = _txt(ext.get(u'order', u'time'))
        url = self._build_vodshow(tid, area, order, cls, lang, pg, year)
        try:
            html = self._fetch_retry(url, lambda h: u'page-number' in h, 3)
        except Exception:
            html = u''
        items = self._parse_items(html) if html else []
        pm = 1
        if html:
            # 页码在第 9 段位(下标 8): 段前横杠数随前面空段变化(6~8 个), 不能按固定横杠数取;
            # 改按 '-' 切 12 段取下标 8, 对全部 vodshow 链接取最大
            pages = []
            for m in re.finditer(u'href="(/vodshow/[^"]*\.html)"', html):
                parts = m.group(1).split(u'-')
                if len(parts) == 12 and parts[8].isdigit():
                    pages.append(int(parts[8]))
            if pages:
                pm = max(pages)
        limit = 72
        return {u'list': items, u'page': pg, u'pagecount': pm,
                u'limit': limit, u'total': pm * limit}

    def _ef(self, html, label):
        """取 导演:/主演: 段内的 <a> 名字列表(站内自带,不拆 ·)"""
        p = html.find(u'class="video-info-itemtitle">' + label + u'</span>')
        if p < 0:
            return []
        end = html.find(u'class="video-info-items"', p + 1)
        if end < 0:
            end = p + 1200
        seg = html[p:end]
        names = []
        for m in re.finditer(u'<a[^>]*>([^<]+)</a>', seg):
            t = _html_unescape(m.group(1)).strip()
            if t and t not in names:
                names.append(t)
        if names:
            return names
        d = re.search(u'class="video-info-item"[^>]*>([^<]*)<', seg)
        if d and d.group(1).strip():
            return [d.group(1).strip()]
        return []

    def _tag(self, name):
        name = _txt(name).strip()
        if not name:
            return u''
        return u'[a=cr:{"name":"' + name + u'"/}]' + name + u'[/a]'

    def _split_play_line(self, from_name, eps):
        """单线按 utf-8 ≤1900B 分段, 同名重复; eps 为 [(名, url)]"""
        lines = []
        cur = []
        cur_len = 0
        for nm, u in eps:
            one = nm + u'$' + u
            if cur and cur_len + 1 + _blen(one) > 1900:
                lines.append((from_name, u'#'.join(cur)))
                cur = []
                cur_len = 0
            cur.append(one)
            cur_len += (1 if cur_len else 0) + _blen(one)
        if cur:
            lines.append((from_name, u'#'.join(cur)))
        return lines

    def detailContent(self, ids):
        try:
            if isinstance(ids, (list, tuple)):
                vod_id = _txt(ids[0]) if ids else u''
            else:
                vod_id = _txt(ids)
            vod_id = vod_id.strip()
            m = re.search(u'(\d+)', vod_id)
            if m:
                vod_id = m.group(1)
            if not vod_id:
                return {u'list': []}
            html = self._fetch_retry(self.host + u'/voddetail/' + vod_id + u'.html',
                                     lambda h: u'page-title' in h, 3)
            if not html:
                return {u'list': []}
            name = u''
            tm = re.search(u'<h1 class="page-title">([^<]*)</h1>', html)
            if tm:
                name = _html_unescape(tm.group(1)).strip()
            if not name:
                tm = re.search(u'<title>([^<]*)</title>', html)
                if tm:
                    name = _html_unescape(tm.group(1)).split(u'-')[0].strip()
            pic = u''
            cm = re.search(u'<div[^>]*class="video-cover"[^>]*>(.*?)</div>', html, re.S)
            if cm:
                pic = self._parse_pic(cm.group(1))
            if not pic:
                pic = self._parse_pic(html)
            year = u''
            area = u''
            vclass = u''
            for m in re.finditer(u'href="(/vodshow/[^"]*\.html)"', html):
                parts = _unq(m.group(1)).split(u'-')
                if len(parts) != 12:
                    continue
                if not year:
                    ym = re.match(u'^(\d{4})', parts[11])
                    if ym:
                        year = ym.group(1)
                if not area and parts[1]:
                    # 站内 area 值是 quote_plus 编码: '+' 即空格, '%2F' 即 '/'
                    area = re.sub(u'\s+', u' ', _unq(parts[1]).replace(u'+', u' ')).strip()
                if not vclass and parts[3]:
                    vclass = parts[3]
                if year and area and vclass:
                    break
            if not year:
                ym = re.search(u'/vodsearch/year/(\d{4})\.html', html)
                if ym:
                    year = ym.group(1)
            director_names = self._ef(html, u'导演：')
            vod_actor = u' '.join([self._tag(n) for n in self._ef(html, u'主演：')])
            vod_director = u' '.join([self._tag(n) for n in director_names])
            content = u''
            sq = re.search(u'<p class="sqjj_a"[^>]*>(.*?)</p>', html, re.S)
            if sq:
                content = re.sub(u'<[^>]+>', u'', sq.group(1))
            if not content.strip():
                zk = re.search(u'<p class="zkjj_a"[^>]*>(.*?)</p>', html, re.S)
                if zk:
                    content = re.sub(u'<[^>]+>', u'', zk.group(1))
            content = _html_unescape(content)
            content = re.sub(u'\[收起部分\]|\[展开全部\]', u'', content)
            content = re.sub(u'\s+', u' ', content).strip()
            tags = []
            for t in (vclass, year, area):
                if t and t not in tags:
                    tags.append(self._tag(t))
            if tags and content:
                content = content + u' ' + u' '.join(tags)
            elif tags:
                content = u' '.join(tags)
            tabs = []
            for m in re.finditer(u'data-dropdown-value="([^"]+)"', html):
                t = _html_unescape(m.group(1)).strip()
                if t and t != u'http下载' and t not in tabs:
                    tabs.append(t)
            marks = [m.start() for m in re.finditer(u'id="glist-\d+"', html)]
            froms = []
            urls = []
            for idx, t in enumerate(tabs):
                if idx >= len(marks):
                    break
                start = marks[idx]
                end = marks[idx + 1] if idx + 1 < len(marks) else len(html)
                sec = html[start:end]
                eps = []
                for em in re.finditer(u'href="(/vodplay/[^"]+)"[^>]*>(?:<span>)?([^<]*)(?:</span>)?</a>', sec):
                    h = em.group(1)
                    txt = _html_unescape(em.group(2)).strip()
                    if not txt:
                        mm = re.search(u'/vodplay/\d+-\d+-(\d+)\.html', h)
                        txt = u'第%d集' % int(mm.group(1)) if mm else h
                    eps.append((txt, self._fix_url(h)))
                if not eps:
                    continue
                for fn, line in self._split_play_line(t, eps):
                    froms.append(fn)
                    urls.append(line)
            return {u'list': [{u'vod_id': vod_id, u'vod_name': name, u'vod_pic': pic,
                u'vod_year': year, u'vod_area': area, u'vod_class': vclass,
                u'vod_actor': vod_actor, u'vod_director': vod_director,
                u'vod_content': content,
                u'vod_play_from': u'$$$'.join(froms) if froms else u'默认',
                u'vod_play_url': u'$$$'.join(urls) if urls else u''}]}
        except Exception:
            return {u'list': []}

    def _norm_play_id(self, pid):
        if isinstance(pid, dict):
            for k in (u'url', u'id', u'vod_id'):
                if pid.get(k):
                    return self._norm_play_id(pid.get(k))
            return u''
        if isinstance(pid, (list, tuple)):
            return self._norm_play_id(pid[0]) if pid else u''
        s = _txt(pid).strip()
        if u'$' in s:
            for p in reversed(s.split(u'$')):
                if p.startswith(u'http') or p.startswith(u'/'):
                    return p
            return s.split(u'$')[-1]
        return s

    def playerContent(self, flag, id, vipFlags=None):
        try:
            pid = self._norm_play_id(id)
            if self.isVideoFormat(pid):
                return {u'parse': 0, u'playUrl': u'', u'url': self._fix_url(pid), u'header': self.header}
            play_url = self._fix_url(pid) if pid else self.host
            if not pid:
                return {u'parse': 1, u'playUrl': u'', u'url': self.host, u'header': self.header}
            html = self._fetch_retry(play_url,
                                     lambda h: u'player_aaaa' in h or u'.m3u8' in h or u'<iframe' in h, 2)
            if not html:
                return {u'parse': 1, u'playUrl': u'', u'url': play_url, u'header': self.header}
            m = re.search(u'player_aaaa=(\{.*?\})\s*;?\s*</script>', html, re.S)
            if m:
                try:
                    d = json.loads(m.group(1))
                    url = _txt(d.get(u'url', u'')).strip()
                    if url:
                        if url.startswith(u'//'):
                            url = u'https:' + url
                        elif url.startswith(u'/'):
                            url = self.host + url
                        return {u'parse': 0 if self.isVideoFormat(url) else 1,
                                u'playUrl': u'', u'url': url, u'header': self.header}
                except Exception:
                    pass
            ifr = re.search(u'<iframe[^>]+src\s*=\s*"([^"]+)"', html)
            if ifr:
                u = self._fix_url(ifr.group(1))
                return {u'parse': 0 if self.isVideoFormat(u) else 1,
                        u'playUrl': u'', u'url': u, u'header': self.header}
            m3u8 = re.search(u'["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html)
            if m3u8:
                return {u'parse': 0, u'playUrl': u'', u'url': m3u8.group(1), u'header': self.header}
            mp4 = re.search(u'["\'](https?://[^"\']+\.(?:mp4|flv|ts))["\']', html)
            if mp4:
                return {u'parse': 0, u'playUrl': u'', u'url': mp4.group(1), u'header': self.header}
            return {u'parse': 1, u'playUrl': u'', u'url': play_url, u'header': self.header}
        except Exception:
            return {u'parse': 1, u'playUrl': u'', u'url': self.host, u'header': self.header}

    def searchContent(self, key, quick='', pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        key = _txt(key)
        url = self.host + u'/vodsearch' + _q(key) + u'/page/' + _txt(pg) + u'.html'
        try:
            html = self._fetch_retry(url, lambda h: u'module-search-item' in h, 3)
        except Exception:
            html = u''
        videos = []
        if html:
            for part in html.split(u'<div class="module-search-item">')[1:]:
                vm = re.search(u'href="/voddetail/(\d+)\.html"', part)
                if not vm:
                    continue
                nm = re.search(u'<h3><a href="/voddetail/\d+\.html" title="([^"]+)"', part)
                pm = re.search(u'data-src="([^"]+)"', part)
                rm = re.search(u'video-serial"[^>]*>([^<]+)<', part)
                videos.append({u'vod_id': vm.group(1),
                    u'vod_name': _html_unescape(nm.group(1)).strip() if nm else u'',
                    u'vod_pic': self._fix_url(pm.group(1)) if pm else u'',
                    u'vod_remarks': _html_unescape(rm.group(1)).strip() if rm else u''})
            seen = set()
            unique = []
            for v in videos:
                if v[u'vod_id'] not in seen:
                    seen.add(v[u'vod_id'])
                    unique.append(v)
            videos = unique
            total = 0
            tm = re.search(u'mac_total"\)\.text\(\'(\d+)\'', html)
            if tm:
                total = int(tm.group(1))
            pc = 1
            pages = []
            for m in re.finditer(u'/vodsearch[^"]*/page/(\d+)\.html', html):
                try:
                    pages.append(int(m.group(1)))
                except Exception:
                    pass
            if total and videos:
                pc = max(1, (total + len(videos) - 1) // len(videos))
            elif pages:
                pc = max(pages)
            if not total:
                total = pc * len(videos)
            return {u'list': videos, u'page': pg, u'pagecount': pc,
                    u'limit': len(videos) if videos else 10, u'total': total}
        return {u'list': [], u'page': pg, u'pagecount': 1, u'limit': 10, u'total': 0}
