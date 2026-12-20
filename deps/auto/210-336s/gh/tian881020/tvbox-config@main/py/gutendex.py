# -*- coding: utf-8 -*-
# Gutendex 小说型 TVBox Python 源 (2026-12-16 实测新写, 只 GET 公开免费内容)
# 结构: gutendex.com/books/ JSON API(公版图书) 热门列表 sort=popular 分页(32/页)+单本详情;
#   Gutendex 过滤/搜索查询实测 >20 秒超时, 分类/搜索换同类公开站 Open Library search.json 补齐
#   (1929 年前公版过滤, 封面 covers.openlibrary.org, 全文 archive.org metadata 找 txt);
#   vod_id 存图书数字 id 或 ol:<work id>; 封面 formats['image/jpeg']; 全文走 novel:// 线路,
#   网页版走网页线路 parse:1 兜底。
# 骨架: 继承 base.spider 三级导入、移动 UA、单请求 5 秒/总 12 秒、失败条目带原因、失败不缓存、
#   敏感过滤、gzip、extend 注入镜像 host、栏目快照带 homeContent.list 封面非空、header dict、localProxy 四项。

import sys, re, json, time, gzip, zlib, hashlib, html as _html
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|色情|成人|loli|preteen|underage|schoolgirl|porn|erotic|nude', re.I)

class Spider(_BaseSpider):
    HOSTS = ['https://gutendex.com']
    CLASSES = [('popular', '热门图书'), ('subject:fiction', '小说'), ('subject:adventure', '冒险'), ('subject:history', '历史'), ('subject:science', '科学'), ('subject:philosophy', '哲学'), ('subject:poetry', '诗歌'), ('language:chi', '中文图书')]
    SNAPSHOT = [{'vod_id': '1342', 'vod_name': 'Pride and Prejudice', 'vod_pic': 'https://www.gutenberg.org/cache/epub/1342/pg1342.cover.medium.jpg', 'vod_remarks': 'Austen, Jane', 'vod_actor': 'Austen, Jane', 'type_name': '图书'}, {'vod_id': '11', 'vod_name': "Alice's Adventures in Wonderland", 'vod_pic': 'https://www.gutenberg.org/cache/epub/11/pg11.cover.medium.jpg', 'vod_remarks': 'Carroll, Lewis', 'vod_actor': 'Carroll, Lewis', 'type_name': '图书'}, {'vod_id': '84', 'vod_name': 'Frankenstein; Or, The Modern Prometheus', 'vod_pic': 'https://www.gutenberg.org/cache/epub/84/pg84.cover.medium.jpg', 'vod_remarks': 'Shelley, Mary Wollstonecraft', 'vod_actor': 'Shelley, Mary Wollstonecraft', 'type_name': '图书'}]
    FALLBACK_PIC = 'https://www.gutenberg.org/cache/epub/1342/pg1342.cover.medium.jpg'
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._home_cache = None
        for s in self.SNAPSHOT:
            self._meta[str(s.get('vod_id'))] = dict(s)
    def getDependence(self): return []
    def getName(self): return 'Gutendex小说'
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
    def _ua(self):
        return getattr(self, 'UA_OVERRIDE', UA)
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
    def _get_bytes(self, path, deadline=None, max_bytes=4000000):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            urls = [h + path for h in hosts] * 2  # 单请求5秒, 总时限内重试一轮
        last = '网络超时'
        for url in urls:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': self._ua(), 'Accept-Encoding': 'gzip',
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
                if getattr(e, 'code', None) == 429:
                    break  # 限流不重试, 避免加重封禁
                if not path.startswith('http'):
                    h = '%s://%s' % (urllib.parse.urlparse(url).scheme,
                                     urllib.parse.urlparse(url).netloc)
                    self._bad_until[h] = time.time() + 600
        raise IOError(last)
    def _get_json(self, path, deadline=None):
        raw, _, _ = self._get_bytes(path, deadline)
        return json.loads(raw.decode('utf-8', 'ignore'))
    def _get_text(self, path, deadline=None, max_bytes=4000000):
        raw, _, _ = self._get_bytes(path, deadline, max_bytes)
        return raw.decode('utf-8', 'ignore')
    def _probe(self, url, deadline=None):
        """真直链门禁: Range 读头部验魔数/Content-Type, 验不过不给 parse:0。"""
        deadline = deadline or time.time() + 12
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua(), 'Accept-Encoding': 'identity',
                'Referer': self.host + '/', 'Range': 'bytes=0-8191'})
            with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
                if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                    return True, ctype  # 流媒体先认 Content-Type, 不等读满头部
                head = r.read(4096)
            if head.lstrip().startswith(b'#EXTM3U'):
                return True, 'application/x-mpegURL'
            if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
                return True, ctype if ctype.startswith('audio/') else 'audio/mpeg'
            if head.startswith(b'OggS'): return True, 'audio/ogg'
            if head.startswith(b'fLaC'): return True, 'audio/flac'
            if len(head) > 8 and head[4:8] == b'ftyp': return True, 'video/mp4'
            if head.startswith(b'\xff\xd8\xff'): return True, 'image/jpeg'
            if head.startswith(b'\x89PNG'): return True, 'image/png'
            if head.startswith((b'GIF87a', b'GIF89a')): return True, 'image/gif'
            if head.startswith(b'RIFF') and head[8:12] == b'WEBP': return True, 'image/webp'
            if ctype.startswith(('audio/', 'video/', 'image/')) or 'mpegurl' in ctype:
                return True, ctype
            return False, ctype
        except Exception:
            return False, ''
    def _page(self, items, pg, pagecount=999, total=9999):
        items = [i for i in items if i]
        if not items and pg > 1:
            return {'list': [], 'page': pg, 'pagecount': pg - 1, 'limit': 0, 'total': 0}
        return {'list': items or [self._fail(getattr(self, '_last_err', '暂无内容'))],
                'page': pg, 'pagecount': pagecount if items else 1,
                'limit': len(items), 'total': total if items else 0}
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        if self._home_cache:
            return {'list': self._home_cache}
        try:
            items, _, _ = self._fetch_list(self.CLASSES[0][0], 1, time.time() + 12)
            items = self._remember(items)
            if items and items[0].get('vod_id') != 'fail':
                self._home_cache = items  # 只缓存成功
                return {'list': items}
        except Exception:
            pass  # 失败不缓存, 用快照兜底, 下次重试
        return {'list': [self._public(s) for s in self.SNAPSHOT]}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_list(str(tid or self.CLASSES[0][0]), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
    def searchContent(self, key, quick=False, pg='1'):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        try:
            items, pagecount, total = self._fetch_search(str(key or '').strip(), pg, time.time() + 12)
            return self._page(self._remember(items), pg, pagecount, total)
        except Exception as e:
            self._last_err = str(e)
            return self._page([], pg)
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
            if meta.get('_url') or meta.get('vod_name'):
                vod = self._detail_from_meta(vid, meta)
                if vod: return {'list': [self._public(vod)]}
            return {'list': [dict(self._fail(str(e)), vod_id=vid or 'fail',
                                  vod_play_from='提示', vod_play_url='重试$fail')]}
    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._play(str(flag or ''), str(id or ''), time.time() + 12)
        except Exception:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                    'header': {'User-Agent': self._ua(), 'Referer': self.host + '/'}}
    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mp3', '.aac', '.ogg', '.flac',
                           '.jpg', '.jpeg', '.png', '.webp', '.gif', '.txt')) \
            or u.startswith(('pics://', 'novel://'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    # Gutendex 过滤/搜索查询实测 >20 秒超时, 只有无过滤热门列表与单本详情快;
    # 分类/搜索按任务规则换同类公开站 Open Library 补齐 (公版年份过滤 + archive.org 全文)。
    def _book_item(self, bk):
        title = self._clean(bk.get('title'))
        if not title or BAD.search(title):
            return None
        formats = bk.get('formats') or {}
        pic = formats.get('image/jpeg') or \
            'https://www.gutenberg.org/cache/epub/%s/pg%s.cover.medium.jpg' % (bk.get('id'), bk.get('id'))
        authors = ', '.join(self._clean(a.get('name')) for a in bk.get('authors') or [])
        subjects = [self._clean(s) for s in bk.get('subjects') or []]
        remarks = ' · '.join(x for x in [authors,
            ('%s下载' % bk['download_count']) if bk.get('download_count') else ''] if x)
        return {'vod_id': str(bk.get('id') or ''), 'vod_name': title, 'vod_pic': pic,
                'vod_remarks': remarks, 'vod_actor': authors,
                'type_name': (subjects[0][:40] if subjects else '图书'),
                'vod_area': ', '.join(bk.get('languages') or [])}
    def _ol_item(self, doc):
        title = self._clean(doc.get('title'))
        key = str(doc.get('key') or '')
        if not title or not key or BAD.search(title):
            return None
        authors = ', '.join(self._clean(a) for a in doc.get('author_name') or [])
        pic = ('https://covers.openlibrary.org/b/id/%s-M.jpg' % doc['cover_i']) \
            if doc.get('cover_i') else self.FALLBACK_PIC
        ias = [str(x) for x in doc.get('ia') or []]
        ias.sort(key=lambda x: (0 if x.endswith('gut') else 1 if 'goog' in x or 'rich' in x else 2))
        return {'vod_id': 'ol:' + key.rsplit('/', 1)[-1], 'vod_name': title, 'vod_pic': pic,
                'vod_remarks': ' · '.join(x for x in [authors,
                    str(doc.get('first_publish_year') or '')] if x),
                'vod_actor': authors, 'type_name': '公版图书',
                'vod_year': str(doc.get('first_publish_year') or ''),
                '_ia': ias[:3], '_olkey': key}
    def _ol_search(self, query, pg, deadline, public_only=True, sort='rating'):
        q = query + (' first_publish_year:[* TO 1929]' if public_only else '')
        params = {'q': q, 'limit': 20, 'offset': (pg - 1) * 20,
                  'fields': 'key,title,author_name,cover_i,ia,first_publish_year'}
        if sort: params['sort'] = sort
        data = self._get_json('https://openlibrary.org/search.json?' +
                              urllib.parse.urlencode(params), deadline)
        items, seen = [], set()
        for doc in data.get('docs') or []:
            it = self._ol_item(doc)
            if it and it['vod_id'] not in seen:
                seen.add(it['vod_id']); items.append(it)
        total = int(data.get('numFound') or len(items))
        return items, max(1, (total + 19) // 20), total
    def _fetch_list(self, tid, pg, deadline):
        if tid == 'popular':
            data = self._get_json('/books/?' + urllib.parse.urlencode(
                {'page': pg, 'sort': 'popular'}), deadline)
            items, seen = [], set()
            for bk in data.get('results') or []:
                it = self._book_item(bk)
                if it and it['vod_id'] and it['vod_id'] not in seen:
                    seen.add(it['vod_id']); items.append(it)
            total = int(data.get('count') or len(items))
            return items, max(1, (total + 31) // 32), total
        return self._ol_search(tid, pg, deadline)
    def _fetch_search(self, key, pg, deadline):
        if not key: raise IOError('搜索词为空')
        items, pc, total = self._ol_search(key, pg, deadline, sort='')
        if not items and pg == 1:  # 公版过滤无结果时放宽年份重试
            items, pc, total = self._ol_search(key, pg, deadline, public_only=False, sort='')
        if not items: raise IOError('未找到图书: ' + key)
        return items, pc, total
    def _detail_from_meta(self, vid, meta):
        if not meta.get('vod_name'): return None
        vod = dict(meta)
        if vid.startswith('ol:'):
            web = 'https://openlibrary.org' + (meta.get('_olkey') or '/works/' + vid[3:])
            vod.update({'vod_content': meta.get('vod_content') or 'Open Library 公版图书',
                        'vod_play_from': '网页', 'vod_play_url': '网页阅读$' + web})
            return vod
        txt = 'https://www.gutenberg.org/ebooks/%s.txt.utf-8' % vid
        html_url = 'https://www.gutenberg.org/ebooks/%s.html.images' % vid
        vod.update({'vod_content': meta.get('vod_content') or 'Project Gutenberg 公版图书',
                    'vod_play_from': '小说$$$网页',
                    'vod_play_url': '全文$novel://%s$$$网页阅读$%s' % (txt, html_url)})
        return vod
    def _ol_detail(self, vid, deadline):
        meta = dict(self._meta.get(vid, {}))
        if not meta.get('_ia'):
            data = self._get_json('https://openlibrary.org/works/%s/editions.json?limit=20'
                                  % vid[3:], deadline)
            ias = [str(e.get('ocaid')) for e in data.get('entries') or [] if e.get('ocaid')]
            ias.sort(key=lambda x: (0 if x.endswith('gut') else 1))
            meta['_ia'] = ias[:3]
            meta.setdefault('vod_name', vid)
            meta.setdefault('vod_pic', self.FALLBACK_PIC)
        txt = ''
        for ia in meta.get('_ia') or []:
            try:
                md = self._get_json('https://archive.org/metadata/' + ia, deadline)
                names = [str(f.get('name') or '') for f in md.get('files') or []]
                cand = [n for n in names if n.endswith('_djvu.txt')] or \
                       [n for n in names if n.endswith('.txt') and not n.endswith('_files.xml')]
                if cand:
                    txt = 'https://archive.org/download/%s/%s' % (ia, cand[0])
                    break
            except Exception:
                continue
        vod = self._detail_from_meta(vid, meta)
        if txt:
            web = vod['vod_play_url'].split('$', 1)[1]
            vod['vod_play_from'] = '小说$$$网页'
            vod['vod_play_url'] = '全文$novel://%s$$$网页阅读$%s' % (txt, web)
            vod['vod_content'] = (vod.get('vod_content') or '') + ' · 全文: ' + txt
        self._remember([vod])
        return vod
    def _fetch_detail(self, vid, deadline):
        if vid.startswith('ol:'):
            return self._ol_detail(vid, deadline)
        bk = self._get_json('/books/' + urllib.parse.quote(vid), deadline)
        if not isinstance(bk, dict) or not bk.get('id'):
            raise IOError('图书不存在')
        it = self._book_item(bk)
        if not it: raise IOError('图书已被过滤')
        self._remember([it])
        formats = bk.get('formats') or {}
        txt = ''
        for k, v in formats.items():
            if k.startswith('text/plain'):
                txt = v; break
        html_url = formats.get('text/html') or ('https://www.gutenberg.org/ebooks/%s' % vid)
        vod = dict(it)
        vod['vod_content'] = '\n'.join(x for x in [
            ' '.join(bk.get('summaries') or []),
            '主题: ' + '; '.join(self._clean(s) for s in (bk.get('subjects') or [])[:6]),
            '书架: ' + '; '.join(self._clean(s) for s in (bk.get('bookshelves') or [])[:4])] if x.strip(' :;'))
        if txt:
            vod['vod_play_from'] = '小说$$$网页'
            vod['vod_play_url'] = '全文$novel://%s$$$网页阅读$%s' % (txt, html_url)
        else:
            vod['vod_play_from'] = '网页'
            vod['vod_play_url'] = '网页阅读$' + html_url
        return vod
    def _play(self, flag, pid, deadline):
        header = {'User-Agent': self._ua(), 'Referer': self.host + '/'}
        if pid.startswith('novel://'):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': pid,
                    'header': header, 'format': 'text/plain'}
        if pid.startswith('http') and ('.txt' in pid or 'text/plain' in pid):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': 'novel://' + pid,
                    'header': header, 'format': 'text/plain'}
        if pid.startswith('http'):
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': pid, 'header': header}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/', 'header': header}

