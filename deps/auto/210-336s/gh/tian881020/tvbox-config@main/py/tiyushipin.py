# -*- coding: utf-8 -*-
# Dailymotion体育-G TVBox Python 源 (2026-12-17 实测新写, 公开免费站, 只 GET)
# 打法: RSS —— Dailymotion 官方 RSS 2.0 + Media RSS (media:thumbnail/media:content/media:category):
#   频道 /rss/channel/sport, 搜索 /rss/search/<词>, 翻页 /rss/no-live/(channel|search)/.../<页>
#   (channel 内 <link rel="next"> 判真分页, 每页实测 18 条, 封面 media:thumbnail 非空)。
#   详情/播放现取 player/metadata/video/<id> qualities.auto 签名 m3u8 不缓存;
#   我方网络 m3u8 实测 403, 门禁验不过降 parse:1 交壳嗅探视频页, 不冒充直链。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存视频 id、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list 封面非空、m3u8 门禁、parse:1 兜底。

import sys, re, json, time, gzip, zlib, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'偷拍|流出|色情|裸体|nude|naked|porn|erotic|voyeur|leaked|underage|preteen', re.I)
SNAPSHOT = [{'vod_id': 'xc631j2', 'vod_name': 'MARCA TV | Vuelve a jugar a los 40 años: ¡ocho después de retirarse!', 'vod_pic': 'https://s2.dmcdn.net/v/hsw1-1h8xCFN493x1/1920x1080', 'vod_remarks': '0:58', 'type_name': '体育视频'}, {'vod_id': 'xc630ze', 'vod_name': 'Las Navidades de Álex Márquez: "Invitaría a Moreira"', 'vod_pic': 'https://s1.dmcdn.net/v/hsvsw1h8x9w7lE-SM/1920x1080', 'vod_remarks': '4:22', 'type_name': '体育视频'}, {'vod_id': 'xc62yhm', 'vod_name': 'Raúl Varela reivindica a Arnau Ortiz y señala a Kang-in Lee', 'vod_pic': 'https://s2.dmcdn.net/v/hsv4Q1h8xBq2_7vwd/1920x1080', 'vod_remarks': '0:34', 'type_name': '体育视频'}, {'vod_id': 'xc62yja', 'vod_name': 'Un match par an au Qatar à partir de 2027 - Basket - NBA', 'vod_pic': 'https://s1.dmcdn.net/v/hsv5M1h8x16cAilgr/1920x1080', 'vod_remarks': '0:52', 'type_name': '体育视频'}, {'vod_id': 'xc62tqq', 'vod_name': 'Expansion NBA: 18,5 milliards de dollars pour Las Vegas et Seattle', 'vod_pic': 'https://s1.dmcdn.net/v/hstaI1h8wkUMwaZut/1920x1080', 'vod_remarks': '0:52', 'type_name': '体育视频'}, {'vod_id': 'xc62t9m', 'vod_name': "Villa's main man! All 9 Nicolas Jackson goals so far this season", 'vod_pic': 'https://s1.dmcdn.net/v/hstQg1h8wji4OD9_o/1920x1080', 'vod_remarks': '3:17', 'type_name': '体育视频'}, {'vod_id': 'xc62rwy', 'vod_name': 'Mamelodi - Cardoso : "Vraiment fier de mes joueurs"', 'vod_pic': 'https://s2.dmcdn.net/v/hss_I1h8wgvLEu5bJ/1920x1080', 'vod_remarks': '1:04', 'type_name': '体育视频'}, {'vod_id': 'xc62rvy', 'vod_name': 'PSG - Luis Enrique : "On n\'est pas fatigués de gagner des trophées"', 'vod_pic': 'https://s2.dmcdn.net/v/hss-k1h8wgO-rw_x3/1920x1080', 'vod_remarks': '0:30', 'type_name': '体育视频'}]

class Spider(_BaseSpider):
    HOSTS = ['https://www.dailymotion.com']
    # type_id = channel:sport 或 search:<词> (RSS 路径, 实测每页 18 条带封面)
    CLASSES = [('channel:sport', '综合体育'), ('search:football', '足球'),
               ('search:basketball', '篮球'), ('search:nba', 'NBA'),
               ('search:tennis', '网球'), ('search:boxing', '拳击'),
               ('search:golf', '高尔夫'), ('search:formula 1', 'F1'),
               ('search:olympics', '奥运')]
    NAME = 'Dailymotion体育-G'
    FALLBACK_PIC = 'https://www.dailymotion.com/favicon.ico'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None; self._last_err = ''
        for s in SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http') and urllib.parse.urlparse(h).netloc]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + str(why)[:80],
                'vod_pic': self.FALLBACK_PIC, 'vod_remarks': '下拉刷新重试'}
    def _public(self, it):
        return {k: v for k, v in dict(it).items() if not k.startswith('_')}
    def _remember(self, items):
        for it in items:
            if it.get('vod_id') and it['vod_id'] != 'fail':
                old = self._meta.get(str(it['vod_id']), {})
                merged = dict(old); merged.update(it)
                self._meta[str(it['vod_id'])] = merged
        return [self._public(i) for i in items]
    def _get_bytes(self, path, deadline=None, max_bytes=6000000):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts] * 2
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                    'Referer': self.host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(max_bytes + 1)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                    if not path.startswith('http'):
                        self.host = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                                 urllib.parse.urlparse(url).netloc)
                    return raw, r.geturl(), ctype
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
                if getattr(e, 'code', None) == 429: break
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _get_text(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return raw.decode('utf-8', 'ignore')
    def _get_json(self, path, deadline=None):
        return json.loads(self._get_text(path, deadline))
    def _probe(self, url, deadline=None):
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'): return True, 'application/x-mpegURL'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if ctype.startswith('video/') or 'mpegurl' in ctype: return True, ctype
            return False, ctype
        except Exception:
            return False, ''
    def _page(self, items, pg, pagecount=1, total=0):
        items = [i for i in items if i]
        if not items and pg > 1:
            return {'list': [], 'page': pg, 'pagecount': pg - 1, 'limit': 0, 'total': 0}
        return {'list': items or [self._fail(self._last_err or '暂无内容')],
                'page': pg, 'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': total if items else 0}
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        if self._home_cache: return {'list': self._home_cache}
        try:
            items, _, _ = self._fetch_list(self.CLASSES[0][0], 1, time.time() + 12)
            items = self._remember(items)
            if items and items[0].get('vod_id') != 'fail':
                self._home_cache = items  # 只缓存成功, 失败不缓存
                return {'list': items}
        except Exception: pass
        return {'list': [self._public(s) for s in SNAPSHOT] or [self._fail()]}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_list(str(tid or self.CLASSES[0][0]), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e); return self._page([], pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_search(str(key or '').strip(), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e); return self._page([], pg)
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        try:
            vod = self._fetch_detail(vid, time.time() + 12)
            return {'list': [self._public(vod)]}
        except Exception as e:
            meta = self._meta.get(vid, {})
            if meta.get('vod_name'):
                vod = dict(meta)
                vod.update({'vod_content': meta.get('vod_name', ''),
                            'vod_play_from': 'Dailymotion',
                            'vod_play_url': '播放$' + vid})
                return {'list': [self._public(vod)]}
            return {'list': [dict(self._fail(str(e)), vod_id=vid or 'fail',
                                  vod_play_from='提示', vod_play_url='重试$fail')]}
    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._play(str(flag or ''), str(id or ''), time.time() + 12)
        except Exception:
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': self.host + '/video/' + str(id or ''),
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.webm', '.mov'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # ---- RSS 业务层 ----
    def _rss_path(self, kind, value, pg):
        value = urllib.parse.quote(value, safe='')
        if pg <= 1:
            return '/rss/%s/%s' % (kind, value)
        return '/rss/no-live/%s/%s/%d' % (kind, value, pg)
    def _parse_rss(self, xml):
        # RSS 2.0 + Media RSS: item 内 title/link/guid/pubDate/media:thumbnail/media:content duration
        items = []
        seen = set()
        for block in re.findall(r'<item>(.*?)</item>', xml, re.S):
            def tag(name, block=block):
                m = re.search(r'<%s>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</%s>' % (name, name),
                              block, re.S)
                return self._clean(m.group(1)) if m else ''
            vid = tag('guid')
            if not vid:
                m = re.search(r'dailymotion\.com/video/([A-Za-z0-9]+)', block)
                vid = m.group(1) if m else ''
            title = tag('title')
            m = re.search(r'<media:thumbnail[^>]+url="([^"]+)"', block)
            pic = _html.unescape(m.group(1)) if m else ''
            m = re.search(r'<media:content[^>]+duration="(\d+)"', block)
            dur = int(m.group(1)) if m else 0
            if not vid or not title or not pic or vid in seen or BAD.search(title):
                continue
            seen.add(vid)
            items.append({'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                          'vod_remarks': '%d:%02d' % (dur // 60, dur % 60) if dur else tag('pubDate')[:16],
                          'type_name': '体育视频',
                          '_desc': tag('description'), '_date': tag('pubDate')})
        has_next = 'rel="next"' in xml
        return items, has_next
    def _fetch_rss(self, kind, value, pg, deadline):
        xml = self._get_text(self._rss_path(kind, value, pg), deadline)
        if '<rss' not in xml and '<item>' not in xml:
            raise IOError('RSS 响应异常')
        items, has_next = self._parse_rss(xml)
        if not items: raise IOError('暂无视频: ' + value)
        return items, pg + 1 if has_next else pg, 0
    def _fetch_list(self, tid, pg, deadline):
        if ':' in tid:
            kind, value = tid.split(':', 1)
            if kind not in ('channel', 'search'):
                kind, value = 'search', tid
        else:
            kind, value = 'search', tid
        return self._fetch_rss(kind, value, pg, deadline)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        return self._fetch_rss('search', key, pg, deadline)
    def _fetch_detail(self, vid, deadline):
        meta = dict(self._meta.get(vid, {}))
        vod = dict(meta)
        vod.update({'vod_id': vid, 'vod_name': meta.get('vod_name') or vid,
                    'vod_pic': meta.get('vod_pic', ''), 'type_name': '体育视频',
                    'vod_content': meta.get('_desc') or meta.get('vod_name') or vid,
                    'vod_play_from': 'Dailymotion', 'vod_play_url': '播放$' + vid})
        try:
            data = self._get_json('/player/metadata/video/' + urllib.parse.quote(vid), deadline)
            if data.get('title') and not BAD.search(str(data['title'])):
                vod['vod_name'] = self._clean(data['title'])
            if data.get('description'):
                vod['vod_content'] = self._clean(data['description'])
            thumbs = data.get('thumbnails') or {}
            pic = thumbs.get('720') or thumbs.get('480') or ''
            if pic and not vod.get('vod_pic'): vod['vod_pic'] = pic
            owner = data.get('owner') or {}
            if isinstance(owner, dict) and owner.get('screenname'):
                vod['vod_actor'] = self._clean(owner['screenname'])
        except Exception:
            pass  # metadata 失败用 RSS meta 兜底, 不空白
        self._meta[vid] = dict(self._meta.get(vid, {}), **vod)
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if pid.startswith('http'):
            ok, fmt = self._probe(pid, deadline)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        # 点击时现取签名 m3u8 (qualities, 避开 advertising 的 ad manifest), 不缓存
        try:
            data = self._get_json('/player/metadata/video/' + urllib.parse.quote(pid), deadline)
            for cands in (data.get('qualities') or {}).values():
                for cand in cands or []:
                    url = str(cand.get('url') or '')
                    if '.m3u8' in url:
                        ok, fmt = self._probe(url, deadline)  # 真直链门禁
                        if ok:
                            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                                    'header': header, 'format': 'application/x-mpegURL'}
        except Exception:
            pass
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': self.host + '/video/' + pid, 'header': header}
