# -*- coding: utf-8 -*-
# 网曝盘/艹少小学妹 (wangpudpan-108 系轮换镜像) TVBox Python 源（2026-12-16 实测新写）
# 入口：门户页伪装百度新闻，按钮 data-vala=/oooo 跳真站首页 /oooo/；
#   页面 data-domain 永久域名 wangpudpan-2ccc222.xyz（轮换镜像，失效时经永久域名发现）。
# 结构（实测）：栏目导航 /t/<id>/ 动态抓（79 个，敏感类过滤后快照 40 个）；
#   列表走 AJAX JSON API /addons/Rank?tid=<id>&page=<页>&size=30，
#   首页推荐 /addons/Rank?page=1&size=30&void=x，搜索 /addons/Rank?wd=<词>&page=&size=；
#   返回 {code:1,data:[{vod_id,vod_name,vod_pic,vod_hits,type_name,vod_url}]}。
#   详情 /voddetail/<id>/，集链接 /v/<id>/sid/<sid>/nid/<nid>/；
#   播放页 player_aaaa JSON url 为 m3u8（encrypt 0/1/2 均处理），播放时实时解析。
# 骨架：继承 base 三级导入、移动 UA、单请求 5 秒/总时限 12 秒、失败条目带原因、
#   失败不缓存、vod_id 只存站内数字 id、敏感分类/标题过滤、gzip、extend 镜像、
#   栏目快照带首页列表（碎光只读 homeContent.list）、真直链门禁、parse:1 兜底。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'萝莉|幼女|未成年|学生|稚嫩|少女|童颜|强奸|乱伦|偷拍|偷窥|loli|underage|schoolgirl', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://enohbad--m.wangpudpan-108.com']
    PORTALS = ['wangpudpan-2ccc222.xyz', 'wangpudpan-108.com']
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._err = ''
    def getDependence(self): return []
    def getName(self): return '网曝盘'
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                extra = [extend.get('host')] + list(extend.get('hosts') or [])
            elif isinstance(extend, str) and extend.strip():
                e = extend.strip()
                if e.startswith('{'):
                    d = json.loads(e); extra = [d.get('host')] + list(d.get('hosts') or [])
                elif '://' in e:
                    extra = [e]
            for h in extra:
                if h and '://' in str(h):
                    p = urllib.parse.urlparse(str(h))
                    host = '%s://%s' % (p.scheme, p.netloc)
                    if host not in self.hosts:
                        self.hosts.insert(0, host)
            self.host = self.hosts[0]
        except Exception:
            pass
        return None
    # ---- 网络 ----
    def _fetch(self, host, path, timeout=5):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': UA, 'Accept-Encoding': 'gzip',
            'Referer': host + '/oooo/', 'Accept-Language': 'zh-CN,zh;q=0.9'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                b = gzip.decompress(b)
            final = r.geturl()
            p = urllib.parse.urlparse(final)
            if p.netloc and p.netloc != urllib.parse.urlparse(host).netloc:
                self.host = '%s://%s' % (p.scheme, p.netloc)
                if self.host not in self.hosts:
                    self.hosts.insert(0, self.host)
            return b.decode('utf-8', 'ignore')
    def _get(self, path, deadline=None):
        deadline = deadline or (time.time() + 12)
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        last = ''
        for host in hosts:
            left = deadline - time.time()
            if left <= 0.5:
                break
            try:
                s = self._fetch(host, path, timeout=max(1, min(5, left)))
                if len(s) > 200 and 'Just a moment' not in s:
                    self.host = host
                    m = re.search(r'data-domain="([^"]+)"', s)
                    if m and m.group(1) not in self.PORTALS:
                        self.PORTALS.insert(0, m.group(1))
                    return s
                last = '页面异常 len=%d' % len(s)
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, str(e)[:80])
                self._bad_until[host] = time.time() + 600
        # 镜像全失效：经永久域名入口发现新镜像
        for portal in self.PORTALS:
            if time.time() > deadline:
                break
            for scheme in ('https', 'http'):
                try:
                    s = self._fetch('%s://%s' % (scheme, portal), '/oooo/', timeout=5)
                    if '/t/' in s or 'voddetail' in s:
                        return self._get(path, deadline) if path != '/oooo/' else s
                except Exception as e:
                    last = '%s: %s' % (type(e).__name__, str(e)[:80])
        self._err = last or '网络失败'
        return ''
    def _api(self, params, deadline=None):
        s = self._get('/addons/Rank?' + urllib.parse.urlencode(params), deadline)
        if not s:
            return None
        try:
            d = json.loads(s)
            return d.get('data') if d.get('code') == 1 else None
        except Exception:
            self._err = '接口返回异常'
            return None
    # ---- 工具 ----
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', '', str(s or '')))).strip()
    def _items(self, data):
        out, seen = [], set()
        for it in data or []:
            vid = str(it.get('vod_id') or '')
            name = self._clean(it.get('vod_name'))
            if not vid or vid in seen or not name:
                continue
            if BAD.search(name) or BAD.search(str(it.get('type_name') or '')):
                continue
            seen.add(vid)
            pic = str(it.get('vod_pic') or '')
            if pic.startswith('//'):
                pic = 'https:' + pic
            vod = {'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                   'vod_remarks': self._clean(it.get('vod_remarks') or it.get('type_name') or '')}
            self._meta[vid] = vod
            out.append(vod)
        return out
    def _fail(self, why=''):
        return [{'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._err or '网络失败'),
                 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}]
    def _snap(self):
        try:
            return json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode('utf-8'))
        except Exception:
            return {'class': [], 'list': []}
    # ---- 接口 ----
    def homeContent(self, filter=None):
        snap = self._snap()
        classes = snap.get('class') or []
        lst = snap.get('list') or []
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {'class': classes, 'filters': {}, 'list': lst}
    def homeVideoContent(self):
        try:
            data = self._api({'page': 1, 'size': 30, 'void': 'x'})
            items = self._items(data)
            return {'list': items if items else self._fail()}
        except Exception as e:
            return {'list': self._fail(str(e)[:80])}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            data = self._api({'tid': tid, 'page': pg, 'size': 30})
            items = self._items(data)
            if not items:
                return {'list': self._fail() if pg == 1 else [], 'page': pg,
                        'pagecount': pg, 'limit': 30, 'total': 0}
            return {'list': items, 'page': pg, 'pagecount': pg + 1, 'limit': 30, 'total': 9999}
        except Exception as e:
            return {'list': self._fail(str(e)[:80]), 'page': pg, 'pagecount': pg, 'limit': 30, 'total': 0}
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            data = self._api({'wd': key, 'page': pg, 'size': 30})
            items = self._items(data)
            if not items:
                return {'list': self._fail('无结果或网络失败') if pg == 1 else [],
                        'page': pg, 'pagecount': pg, 'limit': 30, 'total': 0}
            return {'list': items, 'page': pg, 'pagecount': pg + 1, 'limit': 30, 'total': 9999}
        except Exception as e:
            return {'list': self._fail(str(e)[:80]), 'page': pg, 'pagecount': pg, 'limit': 30, 'total': 0}
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        vid = re.sub(r'\D', '', vid) or vid
        meta = self._meta.get(vid, {})
        page = self._get('/voddetail/%s/' % vid)
        eps = []
        seen = set()
        for sid, nid in re.findall(r'/v/%s/sid/(\d+)/nid/(\d+)/' % re.escape(vid), page or ''):
            k = (sid, nid)
            if k in seen:
                continue
            seen.add(k)
            eps.append('第%s集$%s-%s-%s' % (nid, vid, sid, nid))
        if not eps:
            eps = ['播放$%s-1-1' % vid]
        title = meta.get('vod_name') or ''
        m = re.search(r'<title>([^<|]+)', page or '')
        if m and not title:
            title = self._clean(m.group(1))
        pic = meta.get('vod_pic') or ''
        if not pic:
            m = re.search(r'property="og:image" content="([^"]+)"', page or '')
            pic = m.group(1) if m else ''
        vod = {'vod_id': vid, 'vod_name': title or ('视频' + vid), 'vod_pic': pic,
               'vod_remarks': meta.get('vod_remarks', ''), 'vod_content': '',
               'type_name': '', 'vod_year': '', 'vod_area': '', 'vod_actor': '',
               'vod_director': '', 'vod_play_from': '网曝盘',
               'vod_play_url': '#'.join(eps)}
        return {'list': [vod]}
    def _probe(self, url, referer):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': referer,
                                                       'Range': 'bytes=0-1023'})
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(1024)
                ct = r.headers.get('Content-Type', '')
            if b'#EXTM3U' in head or b'ftyp' in head or 'video' in ct or 'mpegurl' in ct:
                return True
            return False
        except Exception:
            return True  # 网络异常不误杀
    def playerContent(self, flag, id, vipFlags=None):
        ep = str(id or '')
        m = re.match(r'(\d+)-(\d+)-(\d+)', ep)
        if m:
            vid, sid, nid = m.groups()
        else:
            vid, sid, nid = re.sub(r'\D', '', ep), '1', '1'
        play_page = '%s/v/%s/sid/%s/nid/%s/' % (self.host, vid, sid, nid)
        page = self._get('/v/%s/sid/%s/nid/%s/' % (vid, sid, nid))
        url = ''
        mm = re.search(r'player_aaaa\s*=\s*(\{.*?\})</script>', page or '', re.S)
        if mm:
            try:
                d = json.loads(mm.group(1))
                url = d.get('url') or ''
                enc = d.get('encrypt', 0)
                if url and enc == 1:
                    url = base64.b64decode(url).decode('utf-8', 'ignore')
                elif url and enc == 2:
                    url = urllib.parse.unquote(base64.b64decode(url).decode('utf-8', 'ignore'))
            except Exception:
                url = ''
        if url and url.startswith('//'):
            url = 'https:' + url
        if url and self._probe(url, play_page):
            fmt = 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': {'User-Agent': UA, 'Referer': play_page}, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_page,
                'header': {'User-Agent': UA, 'Referer': self.host + '/oooo/'}}
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv)(\?|$)', str(url or ''), re.I))
    def manualVideoCheck(self):
        return False
    def localProxy(self, param):
        return [404, 'text/plain', b'not found', {}]
    def action(self, action):
        return {}
    def destroy(self):
        return None
