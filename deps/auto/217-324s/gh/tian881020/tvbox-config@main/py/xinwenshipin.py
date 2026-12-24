# -*- coding: utf-8 -*-
# 半岛新闻-G TVBox Python 源 (2026-12-17 实测新写, 公开免费站, 只 GET)
# 打法: GraphQL —— Al Jazeera 持久化 GraphQL (GET /graphql?wp-site=aje&operationName=...&variables=...,
#   头 wp-site: aje 必带, 无 query 文本/无登录)。列表 ArchipelagoAjeSectionPostsQuery
#   (category/categoryType=categories|where|tags, postTypes=["video"], quantity/offset 分页);
#   详情 ArchipelagoSingleArticleQuery (name=slug, postType=video) 返回 video.sourceUrl
#   akamaized mp4 直链 (实测 Range 206 ftypisom) + relatedArticles 相关推荐。
#   SearchQuery 实测 Access Denied, 搜索改走 tags/where/categories slug + 标题扫描兜底 (英文词)。
# 骨架: 继承 base 三级导入、移动 UA、5秒/12秒、失败条目、失败不缓存、vod_id 存站内 slug、
#   敏感过滤、gzip、extend 镜像、快照带 homeContent.list 封面非空、mp4 门禁、parse:1 兜底。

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
SNAPSHOT = [{'vod_id': 'indias-night-lights-up-for-diwali', 'vod_name': 'India’s night lights up for Diwali', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2026/11/image-1794183835.jpg', 'vod_remarks': '00:53 2026-11-09', 'type_name': '新闻视频'}, {'vod_id': 'brics-meeting-overshadowed-by-war-on-iran', 'vod_name': 'BRICS meeting overshadowed by war on Iran', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2026/05/BRICS-horizontal-thumb-1778765908.jpg', 'vod_remarks': '01:50 2026-05-14', 'type_name': '新闻视频'}, {'vod_id': 'aje-onl-qt-safal-andolankari-100925', 'vod_name': 'Nepali leader’s resignation is “not enough”', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2025/09/Quotable-thumbnail-16X9-1757488373.png', 'vod_remarks': '00:49 2025-09-10', 'type_name': '新闻视频'}, {'vod_id': 'pakistan-religious-kidnappings-pm-calls-for-end-of-practice', 'vod_name': 'Pakistan religious kidnappings: PM calls for end of practice', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2020/09/image-23.jpg', 'vod_remarks': '03:34 2020-09-16', 'type_name': '新闻视频'}, {'vod_id': 'china-responds-to-us-criticism-over-detained-hong-kong-activists', 'vod_name': 'China responds to US criticism over detained Hong Kong activists', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2020/09/image-20200913140148073.jpeg', 'vod_remarks': '02:41 2020-09-13', 'type_name': '新闻视频'}, {'vod_id': 'rohingya-crisis-relocation-plan-meets-opposition', 'vod_name': 'Rohingya crisis: Relocation plan meets opposition', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2020/09/image-20200912143628146.jpeg', 'vod_remarks': '02:43 2020-09-12', 'type_name': '新闻视频'}, {'vod_id': 'india-china-border-tensions-kashmiri-weavers-and-herders-suffer', 'vod_name': 'India-China border tensions: Kashmiri weavers and herders suffer', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2020/09/image-20200911172648238.jpeg', 'vod_remarks': '02:21 2020-09-11', 'type_name': '新闻视频'}, {'vod_id': 'india-has-worlds-second-highest-number-of-covid-19-cases', 'vod_name': 'India has world’s second-highest number of COVID-19 cases', 'vod_pic': 'https://www.aljazeera.com/wp-content/uploads/2020/09/image-20200907161151051.jpeg', 'vod_remarks': '02:30 2020-09-07', 'type_name': '新闻视频'}]

class Spider(_BaseSpider):
    HOSTS = ['https://www.aljazeera.com']
    # type_id = categoryType:category (GraphQL variables, 实测有视频的组合)
    CLASSES = [('where:asia', '亚洲'), ('where:middle-east', '中东'), ('where:europe', '欧洲'),
               ('where:africa', '非洲'), ('categories:news', '最新新闻'), ('tags:politics', '政治'),
               ('tags:gaza', '加沙'), ('tags:health', '健康'), ('tags:human-rights', '人权')]
    NAME = '半岛新闻-G'
    FALLBACK_PIC = 'https://www.aljazeera.com/favicon.ico'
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
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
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
                headers = {'User-Agent': UA, 'Accept-Encoding': 'gzip',
                           'Accept-Language': 'en;q=0.9,zh-CN;q=0.8',
                           'Referer': self.host + '/'}
                if '/graphql' in url:
                    headers['wp-site'] = 'aje'  # GraphQL 必带, 缺了 400 site header not specified
                req = urllib.request.Request(url, headers=headers)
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
    def _gql(self, operation, variables, deadline):
        # GraphQL 打法核心: 持久化 operation + variables 走 GET query, 只取所需字段由服务端 operation 定
        qs = urllib.parse.urlencode({'wp-site': 'aje', 'operationName': operation,
                                     'variables': json.dumps(variables), 'extensions': '{}'})
        raw, _, _ = self._get_bytes('/graphql?' + qs, deadline)
        data = json.loads(raw.decode('utf-8', 'ignore'))
        if data.get('errors') and not (data.get('data') or {}):
            raise IOError('GraphQL: ' + str(data['errors'][0].get('message', ''))[:60])
        return data.get('data') or {}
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
                            'vod_play_from': '新闻直链',
                            'vod_play_url': '播放$' + vid})
                return {'list': [self._public(vod)]}
            return {'list': [dict(self._fail(str(e)), vod_id=vid or 'fail',
                                  vod_play_from='提示', vod_play_url='重试$fail')]}
    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._play(str(flag or ''), str(id or ''), time.time() + 12)
        except Exception:
            meta = self._meta.get(str(id or ''), {})
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': meta.get('_link') or (self.host + '/'),
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.webm', '.mov'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # ---- GraphQL 业务层 ----
    def _item(self, a):
        title = self._clean(a.get('title'))
        slug = str(a.get('link') or '').rstrip('/').split('/')[-1]
        video = a.get('video') or {}
        if not title or not slug or not video.get('id') or BAD.search(title):
            return None
        pic = str((a.get('featuredImage') or {}).get('sourceUrl') or '')
        if pic.startswith('/'): pic = self.host + pic
        if pic.startswith('//'): pic = 'https:' + pic
        remarks = ' '.join(x for x in [str(video.get('duration') or ''),
                                       str(a.get('date') or '')[:10]] if x)
        return {'vod_id': slug, 'vod_name': title, 'vod_pic': pic,
                'vod_remarks': remarks, 'type_name': '新闻视频',
                'vod_year': str(a.get('date') or '')[:4],
                '_link': self.host + str(a.get('link') or '/'),
                '_date': str(a.get('date') or ''),
                '_excerpt': self._clean(a.get('excerpt'))}
    def _section(self, category_type, category, pg, deadline):
        data = self._gql('ArchipelagoAjeSectionPostsQuery',
                         {'category': category, 'categoryType': category_type,
                          'postTypes': ['video'], 'quantity': 20,
                          'offset': (pg - 1) * 20}, deadline)
        arts = data.get('articles') or []
        items = [i for i in (self._item(a) for a in arts) if i and i['vod_pic']]
        items.sort(key=lambda i: i.get('_date', ''), reverse=True)
        return items, len(arts)
    def _fetch_list(self, tid, pg, deadline):
        if ':' in tid:
            category_type, category = tid.split(':', 1)
        else:
            category_type, category = 'categories', tid
        items, raw = self._section(category_type, category, pg, deadline)
        if not items: raise IOError('暂无视频: ' + tid)
        return items, pg + 1 if raw >= 20 else pg, 0
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        slug = re.sub(r'[^a-z0-9]+', '-', key.lower()).strip('-')
        if slug:
            for category_type in ('tags', 'where', 'categories'):
                if time.time() >= deadline: break
                try:
                    items, raw = self._section(category_type, slug, pg, deadline)
                except Exception:
                    continue
                if items:
                    return items, pg + 1 if raw >= 20 else pg, 0
        # 兜底: 扫最新新闻标题/摘要 (SearchQuery 实测 Access Denied)
        items, _ = self._section('categories', 'news', 1, deadline)
        kw = key.lower()
        hits = [i for i in items if kw in i['vod_name'].lower()
                or kw in i.get('_excerpt', '').lower()]
        if hits: return hits, 1, len(hits)
        raise IOError('无结果(英文词更准): ' + key)
    def _article(self, slug, deadline):
        data = self._gql('ArchipelagoSingleArticleQuery',
                         {'name': slug, 'postType': 'video'}, deadline)
        art = data.get('article') or {}
        if not art.get('title'): raise IOError('详情为空: ' + slug)
        return art
    def _fetch_detail(self, vid, deadline):
        art = self._article(vid, deadline)
        item = self._item(art) or {'vod_id': vid, 'vod_name': self._clean(art.get('title')),
                                   'vod_pic': '', 'vod_remarks': '', 'type_name': '新闻视频'}
        meta = self._meta.get(vid, {})
        if not item.get('vod_pic'): item['vod_pic'] = meta.get('vod_pic', '')
        video = art.get('video') or {}
        if video.get('sourceUrl'): item['_url'] = video['sourceUrl']
        authors = [self._clean(x.get('name')) for x in (art.get('author') or [])
                   if isinstance(x, dict) and x.get('name')]
        related = []
        seen = set()
        for r in (art.get('relatedArticles') or []):
            if not isinstance(r, dict): continue
            ri = self._item(r)
            if ri and ri['vod_id'] != vid and ri['vod_id'] not in seen:
                seen.add(ri['vod_id']); related.append(ri)
            if len(related) >= 12: break
        if related: self._remember(related)
        play_from = '新闻直链'
        play_url = '播放$' + vid
        if related:
            play_from += '$$$相关推荐'
            play_url += '$$$' + '#'.join(self._ep(r['vod_name']) + '$' + r['vod_id']
                                          for r in related)
        item.update({'vod_content': self._clean(art.get('excerpt')) or item['vod_name'],
                     'vod_actor': ','.join(authors), 'vod_area': 'Al Jazeera',
                     'vod_play_from': play_from, 'vod_play_url': play_url})
        self._meta[vid] = dict(self._meta.get(vid, {}), **item)
        return item
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if pid.startswith('http'):
            ok, fmt = self._probe(pid, deadline)
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                        'header': header, 'format': fmt}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        # 点击时现取 GraphQL 详情直链, 不长期缓存
        url = ''
        fallback = ''
        try:
            art = self._article(pid, deadline)
            video = art.get('video') or {}
            url = str(video.get('sourceUrl') or '')
            if video.get('id') and video.get('accountId'):
                # 老视频 sourceUrl 为空: Brightcove 官方播放页交壳嗅探
                fallback = ('https://players.brightcove.net/%s/%s_default/index.html?videoId=%s'
                            % (video['accountId'], video.get('playerId') or 'default',
                               video['id']))
        except Exception:
            url = str(self._meta.get(pid, {}).get('_url') or '')
        if url:
            ok, fmt = self._probe(url, deadline)  # 真直链门禁: ftyp/EXTM3U 才 parse:0
            if ok:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header, 'format': fmt}
        meta = self._meta.get(pid, {})
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': fallback or meta.get('_link') or (self.host + '/'),
                'header': header}
