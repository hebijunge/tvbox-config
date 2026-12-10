# coding=utf-8
"""
西瓜影视聚合爬虫（内置去广告清洗）
- 多源合并（西瓜）
- 播放 M3U8 时自动通过本地代理清洗广告（fingerprint + grid 检测，无 deep）
- 无需外部清洗服务器
- 无弹幕
- 缓存优化：只缓存最近一次播放的清洗结果，换源自动覆盖，无过期时间
- 分类标签化：顶级标签固定为 首页/电影/电视剧/短剧/动漫/综艺，
  站点子分类归类为该标签下的筛选器
"""

import sys
import json
import concurrent.futures
import re
import requests
import time
from urllib.parse import urljoin, urlparse, quote, unquote, parse_qs, urlencode, urlunparse

sys.path.append('..')
from base.spider import Spider

class Spider(Spider):
    SOURCES = {
        '西瓜': {'name': '西瓜', 'api': 'https://caiji.xgzyapi.com/api.php/provide/vod/from/xiguam3u8/at/json/'}
    }

    # 顶级标签定义：标签名 -> 匹配站点父类名（None 表示特殊标签，不做父类匹配）
    TAG_DEFS = [
        ('电影', ('电影', '电影片')),
        ('电视剧', ('连续剧', '电视剧', '剧集')),
        ('短剧', ('短剧', '微短剧', '爽文短剧')),
        ('动漫', ('动漫', '动画', '动画片')),
        ('综艺', ('综艺', '综艺片')),
    ]

    def init(self, extend=""):
        self.session = requests.Session()
        try:
            from requests.adapters import HTTPAdapter
            _ad = HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=0)
            self.session.mount('http://', _ad)
            self.session.mount('https://', _ad)
        except Exception:
            pass
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        }
        # ---------- 缓存 ----------
        self._home_cache = None
        self._home_video_cache = None
        self._tag_tree = None        # ★标签树缓存（父类 -> 子类映射）
        self._clean_store = {}
        self._clean_order = []

    # ==================== 清洗引擎 ====================
    GRID_CANDIDATES = (1 / 25.0, 1 / 50.0, 1 / 24.0, 1 / 30.0, 1 / 60.0,
                       1001 / 24000.0, 1001 / 30000.0, 1 / 48.0)
    GRID_TOL = 0.002
    GRID_MIN_RATIO = 0.90
    GRID_MAX_SEG_ITEMS = 20
    GRID_MAX_SEG_DUR = 90.0
    AD_FINGERPRINTS = (
        ((4.6, 5.533, 0.233), 0.05),
        ((5.567, 2.933, 5.7, 3.333, 1.533), 0.20),
        ((6.667, 2.133, 3.233, 3.733), 0.20),
    )
    MAX_REMOVE_RATIO = 0.25

    def _split_playlist(self, content):
        lines = [l.strip() for l in content.splitlines() if l.strip()]
        header = []
        i = 0
        while i < len(lines) and lines[i].startswith('#EXT') and \
                not lines[i].startswith(('#EXTINF', '#EXT-X-DISCONTINUITY')):
            header.append(lines[i])
            i += 1
        footer, end = [], len(lines)
        for j in range(len(lines) - 1, i - 1, -1):
            if lines[j] == '#EXT-X-ENDLIST':
                footer.append(lines[j])
                end = j
                break
        segs, cur, disc = [], [], False
        for l in lines[i:end]:
            if l == '#EXT-X-DISCONTINUITY':
                if cur:
                    segs.append((disc, cur))
                cur, disc = [], True
            else:
                cur.append(l)
        if cur:
            segs.append((disc, cur))
        out = []
        for d, s in segs:
            items, extras, k = [], [], 0
            while k < len(s):
                if s[k].startswith('#EXTINF'):
                    try:
                        dur = float(s[k].split(':', 1)[1].split(',')[0])
                    except (ValueError, IndexError):
                        dur = 0.0
                    j, uri = k + 1, None
                    while j < len(s):
                        l2 = s[j]
                        if l2.startswith('#'):
                            extras.append(l2)
                        else:
                            uri = l2
                            j += 1
                            break
                        j += 1
                    if uri is not None:
                        items.append((dur, s[k], uri))
                        k = j
                        continue
                    k += 1
                    continue
                elif s[k].startswith('#'):
                    extras.append(s[k])
                k += 1
            if items or extras:
                out.append({'disc': d, 'items': items, 'extras': extras})
        return header, out, footer

    def _pick_grid(self, durs):
        best, best_ratio = None, 0.0
        for g in self.GRID_CANDIDATES:
            ok = sum(1 for d in durs if abs(d / g - round(d / g)) * g <= self.GRID_TOL)
            ratio = ok / len(durs)
            if ratio > best_ratio:
                best, best_ratio = g, ratio
        return best, best_ratio

    def _detect_grid(self, segs):
        all_durs = [d for s in segs for d, _, _ in s['items']]
        if len(all_durs) < 20:
            return set(), 'grid: 分片过少，跳过'
        g, ratio = self._pick_grid(all_durs)
        if not g or ratio < self.GRID_MIN_RATIO:
            return set(), 'grid: 最佳网格一致性仅 %.1f%%，规则不适用' % (ratio * 100)
        main_idx, main_dur = -1, -1.0
        for i, s in enumerate(segs):
            sd = sum(d for d, _, _ in s['items'])
            if sd > main_dur:
                main_idx, main_dur = i, sd
        ads = set()
        for i, s in enumerate(segs):
            if i == main_idx or not s['items']:
                continue
            seg_dur = sum(d for d, _, _ in s['items'])
            if len(s['items']) > self.GRID_MAX_SEG_ITEMS or seg_dur > self.GRID_MAX_SEG_DUR:
                continue
            if any(abs(d / g - round(d / g)) * g > self.GRID_TOL for d, _, _ in s['items']):
                ads.add(i)
        return ads, 'grid: 网格 1/%.4g 一致性 %.1f%%，命中 %d 段' % (1 / g, ratio * 100, len(ads))

    def _detect_fingerprint(self, segs):
        ads = set()
        for i, s in enumerate(segs):
            durs = sorted(d for d, _, _ in s['items'])
            for fp, tol in self.AD_FINGERPRINTS:
                if len(durs) == len(fp) and \
                        all(abs(a - b) <= tol for a, b in zip(durs, fp)):
                    ads.add(i)
                    break
        return ads, 'fingerprint: 命中 %d 段' % len(ads)

    def _rewrite_extra(self, line, base_url):
        if 'URI="' in line:
            m = re.search(r'URI="([^"]+)"', line)
            if m and not m.group(1).startswith(('http://', 'https://')):
                return line.replace('URI="%s"' % m.group(1),
                                    'URI="%s"' % urljoin(base_url, m.group(1)))
        return line

    def _clean_m3u8(self, content, base_url):
        header, segs, footer = self._split_playlist(content)
        if not segs:
            return content

        total = sum(d for s in segs for d, _, _ in s['items'])

        fp_ads, logs = set(), []
        hit, log = self._detect_fingerprint(segs)
        fp_removed = sum(d for i in hit for d, _, _ in segs[i]['items'])
        fp_ok = total <= 0 or fp_removed / total <= self.MAX_REMOVE_RATIO
        if fp_ok:
            fp_ads = hit
        else:
            fp_removed = 0.0
            log += ' [超保护线已放弃]'
        logs.append(log)

        hit, log = self._detect_grid(segs)
        grid_ads = hit - fp_ads
        grid_removed = sum(d for i in grid_ads for d, _, _ in segs[i]['items'])
        if total > 0 and (fp_removed + grid_removed) / total > self.MAX_REMOVE_RATIO:
            grid_ads = set()
            grid_removed = 0.0
            log += ' [超保护线仅放弃网格判据]'
        logs.append(log)
        ads = fp_ads | grid_ads
        removed = fp_removed + grid_removed

        body, maxdur, pending_disc = [], 0.0, False
        for i, s in enumerate(segs):
            if i in ads:
                pending_disc = True
                continue
            if (s['disc'] or pending_disc) and body:
                body.append('#EXT-X-DISCONTINUITY')
            pending_disc = False
            for l in s['extras']:
                body.append(self._rewrite_extra(l, base_url))
            for dur, inf, uri in s['items']:
                maxdur = max(maxdur, dur)
                body.append(inf)
                body.append(uri if uri.startswith(('http://', 'https://'))
                            else urljoin(base_url, uri))

        out = [self._rewrite_extra(l, base_url) for l in header
               if not l.startswith('#EXT-X-TARGETDURATION')]
        if not out or not out[0].startswith('#EXTM3U'):
            out.insert(0, '#EXTM3U')
        if not any(l.startswith('#EXT-X-VERSION') for l in out):
            out.append('#EXT-X-VERSION:3')
        if not any(l.startswith('#EXT-X-PLAYLIST-TYPE') for l in out):
            out.append('#EXT-X-PLAYLIST-TYPE:VOD')
        if not any(l.startswith('#EXT-X-MEDIA-SEQUENCE') for l in out):
            out.append('#EXT-X-MEDIA-SEQUENCE:0')
        out.append('#EXT-X-TARGETDURATION:%d' % max(1, int(maxdur + 0.999)))
        out.extend(body)
        out.extend(footer if footer else ['#EXT-X-ENDLIST'])
        return '\n'.join(out) + '\n'

    def _pick_variant(self, content, base_url, visited_urls):
        lines = [l.strip() for l in content.splitlines() if l.strip()]
        best, best_bw = None, -1
        for i, l in enumerate(lines):
            if not l.startswith('#EXT-X-STREAM-INF'):
                continue
            m = re.search(r'BANDWIDTH=(\d+)', l)
            bw = int(m.group(1)) if m else 0
            for j in range(i + 1, len(lines)):
                if not lines[j].startswith('#'):
                    variant_url = urljoin(base_url, lines[j])
                    if variant_url not in visited_urls and bw >= best_bw:
                        best, best_bw = variant_url, bw
                    break
        return best

    # ==================== URL 规范化 ====================

    CLEAN_CACHE_MAX = 8

    def _clean_get(self, key):
        try:
            v = self._clean_store.get(key)
            if v is None:
                return None
            if key in self._clean_order:
                self._clean_order.remove(key)
            self._clean_order.append(key)
            return v
        except Exception:
            return None

    def _clean_put(self, key, val):
        try:
            if key in self._clean_store and key in self._clean_order:
                self._clean_order.remove(key)
            self._clean_store[key] = val
            self._clean_order.append(key)
            while len(self._clean_order) > self.CLEAN_CACHE_MAX:
                old = self._clean_order.pop(0)
                self._clean_store.pop(old, None)
        except Exception:
            pass

    def _normalize_url(self, url):
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query, keep_blank_values=True)
        for param in ['_', 'rand', 'cb', 'callback', 'timestamp']:
            query_params.pop(param, None)
        new_query = urlencode(query_params, doseq=True)
        return urlunparse(parsed._replace(query=new_query))

    # ==================== 基础工具 ====================
    def build_url(self, base, query):
        if '?' in base:
            if base.endswith('?') or base.endswith('&'):
                return base + query
            else:
                return base + '&' + query
        else:
            return base + '?' + query

    def fetch_json(self, url, timeout=10, retries=2):
        for attempt in range(retries):
            try:
                resp = self.session.get(url, headers=self.headers, timeout=timeout)
                if resp.status_code == 200:
                    return resp.json()
            except Exception:
                pass
            if attempt < retries - 1:
                time.sleep(0.2)
        return None

    def clean_item(self, item, source_key, source_name, is_detail=False):
        if not is_detail:
            item['vod_id'] = f"{source_key}@@{item['vod_id']}"
        old_remark = item.get('vod_remarks', '')
        item['vod_remarks'] = f"{source_name} | {old_remark}" if old_remark else source_name
        item.pop('vod_down_from', None)
        item.pop('vod_down_url', None)
        return item

    # ==================== 标签树构建 ====================
    def _get_tag_tree(self):
        """首次请求时拉取分类表，按 TAG_DEFS 映射成 6 个顶级标签。
        返回形如：
        {
            '首页':   {'parent_id': None, 'children': []},           # 首页聚合全站，不靠 t 参数
            '电影':   {'parent_id': 1,   'children': [子分类dict, ...]},
            '电视剧': {'parent_id': 2,   'children': [...]},
            ...
        }
        """
        if self._tag_tree is not None:
            return self._tag_tree
        source_key = next(iter(self.SOURCES))
        source = self.SOURCES[source_key]
        url = self.build_url(source['api'], "ac=list")
        data = self.fetch_json(url, timeout=5)
        if not data or 'class' not in data:
            return None

        all_classes = data['class']
        parents = [c for c in all_classes if c.get('type_pid') == 0]
        children_map = {}
        for c in all_classes:
            pid = c.get('type_pid')
            if pid:
                children_map.setdefault(pid, []).append(c)

        tree = {}
        for tag_name, keywords in self.TAG_DEFS:
            if keywords is None:
                tree[tag_name] = {'parent_id': None, 'children': []}
                continue
            found_parent = None
            for p in parents:
                if p.get('type_name') in keywords:
                    found_parent = p
                    break
            tree[tag_name] = {
                'parent_id': found_parent['type_id'] if found_parent else None,
                'children': children_map.get(found_parent['type_id'], []) if found_parent else [],
            }
        self._tag_tree = tree
        return tree

    # ==================== 首页 ====================
    def homeContent(self, filter=False):
        if getattr(self, '_home_cache', None):
            return self._home_cache

        tree = self._get_tag_tree()
        classes, filters = [], {}

        if not tree:
            return {'class': [], 'filters': {}, 'list': []}

        # 按 TAG_DEFS 顺序输出，保证标签顺序固定
        for tag_name, _ in self.TAG_DEFS:
            info = tree.get(tag_name)
            if not info:
                continue
            # 首页始终显示；其它标签需要有子分类才显示
            if tag_name != '首页' and not info['children']:
                continue
            classes.append({'type_id': tag_name, 'type_name': tag_name})

            # 非首页标签：将该父类下的所有子分类作为筛选器选项
            if tag_name != '首页' and info['children']:
                filter_values = [{'n': '全部', 'v': ''}]
                for c in info['children']:
                    filter_values.append({'n': c['type_name'], 'v': str(c['type_id'])})
                filters[tag_name] = [{'key': 'cateId', 'name': '分类', 'value': filter_values}]

        self._home_cache = {'class': classes, 'filters': filters, 'list': []}
        return {'class': classes, 'filters': filters, 'list': []}

    def homeVideoContent(self):
        if getattr(self, '_home_video_cache', None):
            cached, ts = self._home_video_cache
            if time.time() - ts < 600:
                return cached
        try:
            source_key = next(iter(self.SOURCES))
            source = self.SOURCES[source_key]
            url = self.build_url(source['api'], "ac=detail&pg=1")
            data = self.fetch_json(url, timeout=6)
            result = {'list': []}
            if data and data.get('list'):
                result = {'list': [self.clean_item(v, source_key, source['name'], is_detail=False)
                                   for v in data['list']]}
            self._home_video_cache = (result, time.time())
            return result
        except Exception:
            return {'list': []}

    # ==================== 分类页（标签 + 筛选） ====================
    def _aggregate_children(self, children, pg, source_key, source):
        """将某父类下所有子分类同一页结果并发拉取并合并（用于"全部"）。"""
        def fetch(child):
            try:
                url = self.build_url(source['api'], f"ac=detail&pg={pg}&t={child['type_id']}")
                return self.fetch_json(url, timeout=6)
            except Exception:
                return None

        all_items, seen_ids = [], set()
        max_pagecount, total = 0, 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            futures = [ex.submit(fetch, c) for c in children]
            for f in concurrent.futures.as_completed(futures):
                data = f.result()
                if not data:
                    continue
                for item in data.get('list', []):
                    vid = item.get('vod_id')
                    if vid in seen_ids:
                        continue
                    seen_ids.add(vid)
                    all_items.append(self.clean_item(item, source_key, source['name'], is_detail=False))
                if data.get('pagecount', 0) > max_pagecount:
                    max_pagecount = data.get('pagecount', 0)
                total += data.get('total', 0) or 0

        return {
            'list': all_items,
            'page': pg,
            'pagecount': max_pagecount if max_pagecount else 1,
            'limit': 20,
            'total': total
        }

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        tree = self._get_tag_tree()
        if not tree or tid not in tree:
            return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 20, 'total': 0}

        extend = extend or {}
        cate_id = extend.get('cateId', '')
        source_key = next(iter(self.SOURCES))
        source = self.SOURCES[source_key]

        # 首页：不传 t 参数（拉全站最新）
        if tid == '首页':
            url = self.build_url(source['api'], f"ac=detail&pg={pg}")
            data = self.fetch_json(url, timeout=6)
            if not data:
                return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 20, 'total': 0}
            video_list = [self.clean_item(item, source_key, source['name'], is_detail=False)
                          for item in data.get('list', [])]
            return {
                'list': video_list,
                'page': data.get('page', pg),
                'pagecount': data.get('pagecount', 0),
                'limit': data.get('limit', 20),
                'total': data.get('total', 0)
            }

        children = tree[tid]['children']
        if not children:
            return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 20, 'total': 0}

        # 选中具体子分类：直接请求 t=cate_id
        if cate_id:
            url = self.build_url(source['api'], f"ac=detail&pg={pg}&t={cate_id}")
            data = self.fetch_json(url, timeout=6)
            if not data:
                return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 20, 'total': 0}
            video_list = [self.clean_item(item, source_key, source['name'], is_detail=False)
                          for item in data.get('list', [])]
            return {
                'list': video_list,
                'page': data.get('page', pg),
                'pagecount': data.get('pagecount', 0),
                'limit': data.get('limit', 20),
                'total': data.get('total', 0)
            }

        # "全部"：并发聚合该父类下所有子分类
        return self._aggregate_children(children, pg, source_key, source)

    # ==================== 详情 / 搜索 / 播放 ====================
    def detailContent(self, ids):
        if not ids:
            return {'list': []}
        full_id = ids[0]
        if '@@' not in full_id:
            return {'list': []}
        source_key, real_id = full_id.split('@@', 1)
        if source_key not in self.SOURCES:
            return {'list': []}
        source = self.SOURCES[source_key]
        url = self.build_url(source['api'], f"ac=detail&ids={real_id}")
        data = self.fetch_json(url, timeout=6)
        if not data or 'list' not in data:
            return {'list': []}
        result_list = []
        for item in data['list']:
            cleaned = self.clean_item(item, source_key, source['name'], is_detail=True)
            cleaned['vod_id'] = full_id
            result_list.append(cleaned)
        return {'list': result_list}

    def searchContent(self, key, quick=False, pg=1):
        keyword = key.strip()
        if not keyword:
            return {'list': [], 'page': pg, 'pagecount': 0, 'limit': 40, 'total': 0}
        encoded_keyword = quote(keyword)

        def search_source(source_key, source_info):
            test_urls = [
                self.build_url(source_info['api'], f"ac=detail&wd={encoded_keyword}&pg={pg}"),
                self.build_url(source_info['api'], f"ac=list&wd={encoded_keyword}&pg={pg}")
            ]
            for url in test_urls:
                data = self.fetch_json(url, timeout=5)
                if not data:
                    continue
                items = None
                if isinstance(data, dict):
                    if 'list' in data:
                        items = data['list']
                    elif 'data' in data and isinstance(data['data'], dict) and 'list' in data['data']:
                        items = data['data']['list']
                    elif 'data' in data and isinstance(data['data'], list):
                        items = data['data']
                if items:
                    return source_key, source_info, data, items
            return source_key, source_info, None, []

        all_items = []
        max_pagecount = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(search_source, k, v): k for k, v in self.SOURCES.items()}
            for future in concurrent.futures.as_completed(futures):
                source_key, source_info, data, items = future.result()
                if items:
                    for item in items:
                        cleaned = self.clean_item(item, source_key, source_info['name'], is_detail=False)
                        all_items.append(cleaned)
                    if data and data.get('pagecount', 0) > max_pagecount:
                        max_pagecount = data.get('pagecount', 0)
        seen = set()
        unique = []
        for v in all_items:
            if v['vod_id'] not in seen:
                seen.add(v['vod_id'])
                unique.append(v)
        return {
            'list': unique,
            'page': pg,
            'pagecount': max_pagecount if max_pagecount else 1,
            'limit': 40,
            'total': 9999
        }

    def playerContent(self, flag, id, vipFlags=None):
        raw_url = id
        if '.m3u8' in raw_url:
            proxy_url = self.getProxyUrl(local=True)
            if '?' in proxy_url:
                sep = '' if (proxy_url.endswith('?') or proxy_url.endswith('&')) else '&'
            else:
                sep = '?'
            proxy_url += f'{sep}action=clean&src={quote(raw_url, safe=":/")}'
            return {
                'parse': 0,
                'url': proxy_url,
            }
        else:
            return {
                'parse': 0,
                'url': raw_url,
                'header': self.headers,
            }

    def _fetch_with_retry(self, url, timeout=3, retries=1):
        if not getattr(self, '_ssl_warn_done', False):
            self._ssl_warn_done = True
            try:
                import urllib3
                urllib3.disable_warnings()
            except Exception:
                pass

        p = urlparse(url)
        alt_headers = dict(self.headers)
        alt_headers['Referer'] = '%s://%s/' % (p.scheme, p.netloc)
        header_sets = (self.headers, alt_headers)

        for attempt in range(retries + 1):
            for hdrs in header_sets:
                try:
                    resp = self.fetch(url, headers=hdrs, timeout=timeout)
                    if resp is not None:
                        if isinstance(resp, str):
                            if resp.strip().startswith('#EXTM3U'):
                                return resp
                        elif hasattr(resp, 'text') and hasattr(resp, 'status_code'):
                            if resp.status_code == 200 and resp.text and \
                                    resp.text.strip().startswith('#EXTM3U'):
                                return resp.text
                except Exception:
                    pass
                try:
                    r = self.session.get(url, headers=hdrs, timeout=timeout, verify=False)
                    if r.status_code == 200 and r.text and \
                            r.text.strip().startswith('#EXTM3U'):
                        return r.text
                except Exception:
                    pass
            if attempt < retries:
                time.sleep(0.2 * (attempt + 1))
        return None

    def localProxy(self, param):
        if param.get('action') != 'clean':
            return [404, 'text/plain', 'unknown action: %s' % param.get('action')]

        src_url = param.get('src')
        if not src_url:
            return [400, 'text/plain', '缺少 src 参数']

        norm_url = self._normalize_url(src_url)
        _hit = self._clean_get(norm_url)
        if _hit is not None:
            return [
                200,
                'application/vnd.apple.mpegurl',
                _hit,
                {'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-cache, no-store'}
            ]

        try:
            raw_content = self._fetch_with_retry(src_url)
            if not raw_content:
                return [500, 'text/plain', '获取 m3u8 失败']

            if not raw_content.strip().startswith('#EXTM3U'):
                return [500, 'text/plain', '无效的 m3u8 内容（缺少 #EXTM3U 标记）']

            base_url = src_url.rsplit('/', 1)[0] + '/'
            hops = 0
            visited = {src_url}
            while '#EXT-X-STREAM-INF' in raw_content and hops < 3:
                variant = self._pick_variant(raw_content, base_url, visited)
                if not variant or variant in visited:
                    break
                visited.add(variant)
                sub_content = self._fetch_with_retry(variant)
                if not sub_content:
                    break
                raw_content = sub_content
                base_url = variant.rsplit('/', 1)[0] + '/'
                hops += 1

            cleaned = self._clean_m3u8(raw_content, base_url)
            if not cleaned.strip().startswith('#EXTM3U'):
                return [500, 'text/plain', '清洗后 m3u8 无效']

            self._clean_put(norm_url, cleaned)
            return [
                200,
                'application/vnd.apple.mpegurl',
                cleaned,
                {'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-cache, no-store'}
            ]
        except Exception as e:
            return [500, 'text/plain', '清洗失败: %s' % e]

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass