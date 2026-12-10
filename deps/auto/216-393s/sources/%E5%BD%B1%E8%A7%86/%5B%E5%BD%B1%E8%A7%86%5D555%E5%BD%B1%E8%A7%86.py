# coding=utf-8
"""
目标站: 555电影
版本: V2.3 (加载速度优化)
"""
import re
import sys
import json
import time
import base64
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup

sys.path.append('..')
from base.spider import Spider

KNOWN_CDN_HOSTS = [
    'baofeng', 'fengbao', 'xgplay', 'ryplay', 'maowushi', 'rstu6',
    'ffzy-online', 'wsyzym3u8', 'phimgood', 'modujx', 'kuktxu',
    'uvjtih', 'ppqrrs', 'bfvvs', 'vip', 'svip', 'play', 'vod',
]

DEFAULT_PLAYER_TYPE = 0

FIELD_POS = {
    'tid': 0, 'area': 1, 'sort': 2, 'class': 3,
    'lang': 4, 'page': 8, 'year': 11,
}

FILTER_NAME_MAP = {
    '剧情': 'class', '类型': 'class', '分类': 'class',
    '地区': 'area', '语言': 'lang', '年份': 'year',
    '排序': 'sort', '字母': 'letter',
}

# 缓存时间
HOME_TTL = 300      # 首页 5 分钟
CAT_TTL = 60        # 分类页 1 分钟
DETAIL_TTL = 180    # 详情页 3 分钟
PLAY_TTL = 120      # 播放地址 2 分钟


class Spider(Spider):
    def init(self, extend=""):
        self.site_urls = [
            "https://55kp8.com", "https://555dy3.com", "https://5dy4.vip",
            "https://5dy7.vip", "https://555k58.com", "https://555k2.com",
            "https://555k08.com", "https://555kp39.com",
        ]
        self.home_urls = ["https://55dy48.com", "https://55dy1.top"]
        self.site_url = self.site_urls[0]

        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
        }
        self._dead_domains = set()

        # 并发探测域名（最坏 6s，原来 64s）
        self.site_url = self._detect_alive_domain()
        self.headers['Referer'] = self.site_url + '/'

        # 全部懒加载 + 缓存
        self.categories = None
        self._filters_cache = {}
        self._home_result = None
        self._home_ts = 0
        self._cat_cache = {}
        self._detail_cache = {}
        self._play_cache = {}

    # ------------------------------------------------------------------ #
    # 域名探测：并发，第一个成功即返回
    # ------------------------------------------------------------------ #
    def _detect_alive_domain(self):
        ua = self.headers['User-Agent']
        accept = self.headers['Accept']
        lang = self.headers['Accept-Language']

        def _probe(domain):
            try:
                resp = self.fetch(domain + "/", headers={
                    'User-Agent': ua, 'Accept': accept, 'Accept-Language': lang,
                }, timeout=6)
                if resp and resp.status_code == 200 and len(resp.text or '') > 200:
                    return domain
            except Exception:
                pass
            return None

        try:
            with ThreadPoolExecutor(max_workers=len(self.site_urls)) as ex:
                futures = [ex.submit(_probe, d) for d in self.site_urls]
                for f in as_completed(futures):
                    r = f.result()
                    if r:
                        for ff in futures:
                            ff.cancel()
                        print(f"[555电影] 使用域名: {r}")
                        return r
        except Exception:
            pass
        print(f"[555电影] 所有域名均不可用，使用默认: {self.site_urls[0]}")
        return self.site_urls[0]

    def _request(self, path_or_url, referer=None):
        if path_or_url.startswith('http'):
            try:
                return self.fetch(path_or_url, headers=self.headers, timeout=8)
            except Exception:
                return None

        # 优先当前域名，跳过已知死域名
        domains = [self.site_url] + [
            d for d in self.site_urls
            if d != self.site_url and d not in self._dead_domains
        ]
        tried = set()
        for domain in domains:
            if domain in tried:
                continue
            tried.add(domain)
            url = domain + path_or_url
            try:
                headers = dict(self.headers)
                headers['Referer'] = (referer or domain) + '/'
                resp = self.fetch(url, headers=headers, timeout=6)
                if resp and resp.status_code == 200:
                    if domain != self.site_url:
                        print(f"[555电影] 切换域名: {self.site_url} -> {domain}")
                        self.site_url = domain
                        self.headers['Referer'] = domain + '/'
                    return resp
            except Exception:
                # 备用域名失败 → 标记为死域名，避免后续重复尝试
                if domain != self.site_url:
                    self._dead_domains.add(domain)
                continue
        return None

    # ------------------------------------------------------------------ #
    # 分类
    # ------------------------------------------------------------------ #
    def _parse_categories(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, 'html.parser')
        categories, seen = [], set()
        for a in soup.select('.navbar-items a.links'):
            href = a.get('href', '')
            m = re.search(r'/vodtype/(\d+)\.html', href)
            if not m:
                continue
            tid = m.group(1)
            if tid in seen:
                continue
            name_el = a.select_one('span')
            name = name_el.get_text(strip=True) if name_el else a.get_text(strip=True)
            if not name:
                continue
            seen.add(tid)
            categories.append({"type_id": tid, "type_name": name})
        return categories

    def _default_categories(self):
        return [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "连续剧"},
            {"type_id": "124", "type_name": "福利"},
            {"type_id": "126", "type_name": "擦边短剧"},
            {"type_id": "4", "type_name": "动漫"},
            {"type_id": "3", "type_name": "综艺纪录"},
        ]

    # ------------------------------------------------------------------ #
    # 工具
    # ------------------------------------------------------------------ #
    def _fix_url(self, url):
        if not url:
            return ""
        url = url.strip().replace('\\/', '/')
        if url.startswith("//"):
            return "https:" + url
        if not url.startswith("http"):
            return urllib.parse.urljoin(self.site_url + "/", url)
        return url

    # ------------------------------------------------------------------ #
    # 视频列表解析
    # ------------------------------------------------------------------ #
    def _parse_video_list(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, 'html.parser')
        results, seen = [], set()

        for a in soup.select('a.module-poster-item[href*="/voddetail/"]'):
            v = self._parse_poster_anchor(a)
            if v and v['vod_id'] not in seen:
                seen.add(v['vod_id'])
                results.append(v)

        for item in soup.select('.module-card-item'):
            v = self._parse_card_item(item)
            if v and v['vod_id'] not in seen:
                seen.add(v['vod_id'])
                results.append(v)

        if not results:
            for a in soup.select('a[href*="/voddetail/"]'):
                v = self._parse_generic_anchor(a)
                if v and v['vod_id'] not in seen:
                    seen.add(v['vod_id'])
                    results.append(v)

        return results

    def _parse_poster_anchor(self, a):
        href = a.get('href', '')
        m = re.search(r'/voddetail/(\d+)\.html', href)
        if not m:
            return None
        vid = m.group(1)
        name = a.get('title', '')
        if not name:
            t = a.select_one('.module-poster-item-title')
            if t:
                name = t.get_text(strip=True)
        pic = ''
        img = a.select_one('.module-item-pic img') or a.select_one('img')
        if img:
            pic = img.get('data-original') or img.get('src') or ''
        note = ''
        n = a.select_one('.module-item-note')
        if n:
            note = n.get_text(strip=True)
        douban = ''
        d = a.select_one('.module-item-douban')
        if d:
            dm = re.search(r'([\d.]+)', d.get_text(strip=True))
            if dm:
                douban = dm.group(1)
        return {
            "vod_id": vid, "vod_name": name.strip(),
            "vod_pic": self._fix_url(pic), "vod_remarks": note,
            "vod_year": "", "vod_area": "", "vod_actor": "",
            "vod_type": "", "vod_douban_score": douban,
        }

    def _parse_card_item(self, item):
        detail_a = item.select_one('a.module-card-item-poster') or \
                   item.select_one('a[href*="/voddetail/"]')
        if not detail_a:
            return None
        m = re.search(r'/voddetail/(\d+)\.html', detail_a.get('href', ''))
        if not m:
            return None
        vid = m.group(1)
        title_el = item.select_one('.module-card-item-title a') or \
                   item.select_one('.module-card-item-title')
        name = ''
        if title_el:
            for em in title_el.select('em'):
                em.unwrap()
            name = title_el.get_text(' ', strip=True)
        pic = ''
        img = item.select_one('.module-item-pic img') or item.select_one('img')
        if img:
            pic = img.get('data-original') or img.get('src') or ''
        note = ''
        n = item.select_one('.module-item-note')
        if n:
            note = n.get_text(strip=True)
        year = area = type_str = actor = ''
        divs = item.select('.module-info-item-content')
        if divs:
            first = divs[0].get_text(' ', strip=True)
            parts = [p.strip() for p in re.split(r'[/|]', first) if p.strip()]
            if parts:
                year = parts[0]
            if len(parts) >= 2:
                area = parts[1]
            if len(parts) >= 3:
                type_str = ','.join(parts[2:])
        if len(divs) >= 2:
            actor = divs[1].get_text(' ', strip=True)
        cls_el = item.select_one('.module-card-item-class')
        class_name = cls_el.get_text(strip=True) if cls_el else ''
        if class_name and type_str:
            type_str = class_name + ',' + type_str
        elif class_name:
            type_str = class_name
        return {
            "vod_id": vid, "vod_name": name,
            "vod_pic": self._fix_url(pic), "vod_remarks": note,
            "vod_year": year, "vod_area": area,
            "vod_actor": actor, "vod_type": type_str,
            "vod_douban_score": "",
        }

    def _parse_generic_anchor(self, a):
        href = a.get('href', '')
        m = re.search(r'/voddetail/(\d+)\.html', href)
        if not m:
            return None
        vid = m.group(1)
        name = a.get('title', '') or a.get_text(strip=True)
        pic = ''
        img = a.select_one('img')
        if img:
            pic = img.get('data-original') or img.get('src') or ''
        return {
            "vod_id": vid, "vod_name": name.strip(),
            "vod_pic": self._fix_url(pic), "vod_remarks": "",
        }

    # ------------------------------------------------------------------ #
    # 筛选解析
    # ------------------------------------------------------------------ #
    def _filter_name_to_key(self, name):
        name = (name or '').strip()
        for k, v in FILTER_NAME_MAP.items():
            if k in name:
                return v
        return None

    def _extract_field_from_href(self, href, position):
        if not href or position < 0:
            return ''
        m = re.search(r'/vodshow/([^?]+?)\.html', href)
        if not m:
            return ''
        parts = m.group(1).split('-')
        if position < len(parts):
            return urllib.parse.unquote(parts[position])
        return ''

    def _parse_filters(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, 'html.parser')
        filters = []
        for class_item in soup.select('.module-class-item'):
            title_el = class_item.select_one('.module-item-title')
            box = class_item.select_one('.module-item-box')
            if not title_el or not box:
                continue
            raw_name = title_el.get_text(' ', strip=True)
            group_name = raw_name.replace(' ', '').strip()
            if not group_name:
                continue
            key = self._filter_name_to_key(group_name)
            if not key:
                continue
            position = FIELD_POS.get(key, -1)
            if position < 0:
                continue
            options, seen_vals = [], set()
            for a in box.select('a'):
                display_name = a.get_text(strip=True)
                if not display_name:
                    continue
                val = self._extract_field_from_href(a.get('href', ''), position)
                if val in seen_vals:
                    continue
                seen_vals.add(val)
                options.append({"n": display_name, "v": val})
            if len(options) < 2:
                continue
            filters.append({"key": key, "name": group_name, "value": options})
        return filters

    def _fetch_filters(self, tid):
        """抓取单个分类的筛选组，结果缓存到 _filters_cache"""
        if tid in self._filters_cache:
            return self._filters_cache[tid]
        filters = []
        try:
            resp = self._request(f"/vodtype/{tid}.html")
            if resp and resp.text:
                filters = self._parse_filters(resp.text)
        except Exception:
            pass
        self._filters_cache[tid] = filters
        return filters

    # ------------------------------------------------------------------ #
    # URL 构造
    # ------------------------------------------------------------------ #
    def _build_category_url(self, tid, area="", cls="", lang="", year="", sort="hits", page=1):
        page_str = str(page) if page and page > 1 else ""
        fields = [
            str(tid), area or "", sort or "hits", cls or "", lang or "",
            "", "", "", page_str, "", "", year or "",
        ]
        return "/vodshow/" + "-".join(fields) + ".html"

    # ------------------------------------------------------------------ #
    # 首页（带缓存 + filters 懒加载）
    # ------------------------------------------------------------------ #
    def homeContent(self, filter):
        now = time.time()
        if self._home_result and now - self._home_ts < HOME_TTL:
            return self._home_result

        resp = self._request("/")
        html = resp.text if resp else ""

        categories = self._parse_categories(html) if html else []
        if not categories:
            categories = self._default_categories()
        self.categories = categories

        # 并发抓 filters（只抓未缓存的，worker 数 = 缺失数，一轮跑完）
        missing = [c['type_id'] for c in categories
                   if c['type_id'] not in self._filters_cache]
        if missing:
            try:
                with ThreadPoolExecutor(max_workers=min(8, len(missing))) as ex:
                    futures = {ex.submit(self._fetch_filters, tid): tid
                               for tid in missing}
                    for f in as_completed(futures):
                        tid = futures[f]
                        try:
                            self._filters_cache[tid] = f.result()
                        except Exception:
                            self._filters_cache[tid] = []
            except Exception as e:
                print(f"[555电影] 并发抓取筛选失败: {e}")
                for tid in missing:
                    self._filters_cache.setdefault(tid, [])

        filters = {c['type_id']: self._filters_cache.get(c['type_id'], [])
                   for c in categories}
        video_list = self._parse_video_list(html)[:30] if html else []

        result = {"class": categories, "list": video_list, "filters": filters}
        self._home_result = result
        self._home_ts = now
        return result

    def homeVideoContent(self):
        # 复用 homeContent 缓存
        return self.homeContent(False)

    # ------------------------------------------------------------------ #
    # 分类内容（缓存 + fallback）
    # ------------------------------------------------------------------ #
    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        extend = extend or {}
        area = extend.get('area', '') or ''
        cls = extend.get('class', '') or ''
        lang = extend.get('lang', '') or ''
        year = extend.get('year', '') or ''
        sort = extend.get('sort', '') or 'hits'

        cache_key = (str(tid), page, area, cls, lang, year, sort)
        now = time.time()
        cached = self._cat_cache.get(cache_key)
        if cached and now - cached[0] < CAT_TTL:
            return cached[1]

        url = self._build_category_url(tid, area, cls, lang, year, sort, page)
        print(f"[555电影] 分类请求: {url}")
        resp = self._request(url)

        if not resp or not resp.text or len(resp.text) < 500:
            fallbacks = []
            if page == 1:
                fallbacks = [
                    self._build_category_url(tid, "", "", "", "", sort, page),
                    f"/vodtype/{tid}.html",
                    f"/vodshow/{tid}.html",
                ]
            else:
                fallbacks = [
                    f"/vodtype/{tid}-{page}.html",
                    f"/vodshow/{tid}-{page}.html",
                ]
            for fb in fallbacks:
                r = self._request(fb)
                if r and r.text and len(r.text) > 500:
                    resp = r
                    break

        if not resp or not resp.text:
            return {"list": [], "page": page, "pagecount": 1, "limit": 24, "total": 0}

        html = resp.text
        video_list = self._parse_video_list(html)
        pagecount = self._parse_pagecount(html, page)
        result = {
            "list": video_list, "page": page, "pagecount": pagecount,
            "limit": 24, "total": len(video_list) * max(pagecount, 1),
        }
        if len(self._cat_cache) > 100:
            self._cat_cache.clear()
        self._cat_cache[cache_key] = (now, result)
        return result

    def _parse_pagecount(self, html, current):
        if not html:
            return current
        soup = BeautifulSoup(html, 'html.parser')
        nums = [current]
        for a in soup.select('#page .page-number, .page .page-number'):
            t = a.get_text(strip=True)
            if t.isdigit():
                nums.append(int(t))
        for a in soup.select('#page a[title="尾页"], .page a[title="尾页"]'):
            m = re.search(r'-{4,}(\d+)-{3}\.html', a.get('href', ''))
            if m:
                nums.append(int(m.group(1)))
        return max(nums) if nums else current

    # ------------------------------------------------------------------ #
    # 详情页（缓存）
    # ------------------------------------------------------------------ #
    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vod_id = str(ids[0])

        now = time.time()
        cached = self._detail_cache.get(vod_id)
        if cached and now - cached[0] < DETAIL_TTL:
            return cached[1]

        resp = self._request(f"/voddetail/{vod_id}.html")
        if not resp:
            return {"list": []}
        html = resp.text
        soup = BeautifulSoup(html, 'html.parser')

        title_elem = soup.select_one('h1') or soup.select_one('.vod-title')
        vod_name = title_elem.get_text(strip=True) if title_elem else vod_id

        vod_pic = ''
        img_elem = soup.select_one('.module-info-poster img, .vod-pic img, '
                                   '.detail-pic img, .cover img')
        if img_elem:
            vod_pic = img_elem.get('data-original') or img_elem.get('src') or ''
            vod_pic = self._fix_url(vod_pic)

        vod_content = ''
        content_elem = soup.select_one(
            '.module-info-introduction-content, .vod-content, .detail-content, .desc')
        if content_elem:
            vod_content = content_elem.get_text(' ', strip=True)

        vod_actor = vod_director = ''
        for item in soup.select('.module-info-item'):
            t = item.select_one('.module-info-item-title')
            c = item.select_one('.module-info-item-content')
            if not t or not c:
                continue
            label = t.get_text(strip=True).rstrip('：:').strip()
            val = c.get_text(' ', strip=True).strip('/ ').strip()
            if '主演' in label or '演员' in label:
                vod_actor = val
            elif '导演' in label:
                vod_director = val

        vod_year = ''
        year_a = soup.select_one('.module-info-tag-link a[href*="/vodshow/"]')
        if year_a:
            vod_year = year_a.get_text(strip=True)

        line_names, seen_names = [], set()
        for tab in soup.select('#mobile-tab-box .module-tab-item, .module-tab-item'):
            span = tab.find('span')
            name = span.get_text(strip=True) if span else tab.get_text(strip=True)
            name = (name or '').strip()
            if not name or name in seen_names:
                continue
            seen_names.add(name)
            line_names.append(name)

        play_blocks = soup.select('.module-list.sort-list.tab-list.play-tab-list')
        if not play_blocks:
            play_blocks = soup.select('.module-list.sort-list.tab-list')
        if not play_blocks:
            play_blocks = soup.select('.module-play-list')

        play_from_list, play_url_list = [], []
        for idx, block in enumerate(play_blocks):
            line_name = line_names[idx] if idx < len(line_names) and line_names[idx] else f"线路{idx + 1}"
            episodes, seen_eps = [], set()
            for a in block.select('a[href*="/vodplay/"]'):
                href = a.get('href', '')
                if not href or 'javascript:' in href:
                    continue
                ep_name = a.get_text(strip=True)
                if not ep_name:
                    t = a.get('title', '')
                    mm = re.search(r'播放.*?([A-Za-z0-9\u4e00-\u9fa5]+)\s*$', t)
                    ep_name = mm.group(1) if mm else f"第{len(episodes) + 1}集"
                full_url = self._fix_url(href)
                if full_url in seen_eps:
                    continue
                seen_eps.add(full_url)
                episodes.append(f"{ep_name}${full_url}")
            if episodes:
                play_from_list.append(line_name)
                play_url_list.append('#'.join(episodes))

        if not play_url_list:
            seen_eps, episodes = set(), []
            for a in soup.select('a[href*="/vodplay/"]'):
                href = a.get('href', '')
                if not href:
                    continue
                full_url = self._fix_url(href)
                if full_url in seen_eps:
                    continue
                seen_eps.add(full_url)
                ep_name = a.get_text(strip=True) or f"第{len(episodes) + 1}集"
                episodes.append(f"{ep_name}${full_url}")
            if episodes:
                play_from_list.append('默认线路')
                play_url_list.append('#'.join(episodes))

        if not play_url_list:
            m = re.search(r'href="(/vodplay/\d+-\d+-\d+\.html)"', html)
            if m:
                play_from_list.append('默认线路')
                play_url_list.append(f"正片${self._fix_url(m.group(1))}")

        active_url = None
        active_btn = soup.select_one('.module-mobile-play a.main-btn, '
                                     '.module-info-play a.main-btn, '
                                     'a.main-btn[href*="/vodplay/"]')
        if active_btn and active_btn.get('href'):
            active_url = self._fix_url(active_btn['href'])
        if not active_url:
            ae = soup.select_one('.module-list.tab-list.active .module-play-list-link, '
                                 '.module-play-list-link.active')
            if ae and ae.get('href'):
                active_url = self._fix_url(ae['href'])

        if active_url and play_url_list:
            for i, pu in enumerate(play_url_list):
                if active_url in pu:
                    if i > 0:
                        play_from_list.insert(0, play_from_list.pop(i))
                        play_url_list.insert(0, play_url_list.pop(i))
                    break

        result = {"list": [{
            "vod_id": vod_id, "vod_name": vod_name, "vod_pic": vod_pic,
            "vod_content": vod_content, "vod_actor": vod_actor,
            "vod_director": vod_director, "vod_area": "", "vod_year": vod_year,
            "vod_play_from": '$$$'.join(play_from_list) if play_from_list else '默认源',
            "vod_play_url": '$$$'.join(play_url_list) if play_url_list else '',
        }]}
        if len(self._detail_cache) > 100:
            self._detail_cache.clear()
        self._detail_cache[vod_id] = (now, result)
        return result

    # ------------------------------------------------------------------ #
    # 搜索
    # ------------------------------------------------------------------ #
    def _build_search_url(self, key, page):
        encoded = urllib.parse.quote(key)
        if page <= 1:
            return f"/vodsearch/{encoded}-------------.html"
        return f"/vodsearch/{encoded}----------{page}---.html"

    def _parse_search_pagecount(self, html, current_page):
        if not html:
            return current_page
        soup = BeautifulSoup(html, 'html.parser')
        nums = [current_page]
        for a in soup.select('#page a.page-link'):
            t = a.get_text(strip=True)
            if t.isdigit():
                nums.append(int(t))
            if a.get('title') == '尾页':
                m = re.search(r'-{5,}(\d+)-{3}\.html', a.get('href', ''))
                if m:
                    nums.append(int(m.group(1)))
        return max(nums) if nums else current_page

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if pg else 1
        if not key:
            return {"list": [], "page": page, "pagecount": 1}

        url = self._build_search_url(key, page)
        resp = self._request(url)

        if not resp:
            encoded = urllib.parse.quote(key)
            fallback = f"/vodsearch/-------------.html?wd={encoded}"
            if page > 1:
                fallback += f"&page={page}"
            resp = self._request(fallback)

        if not resp or not resp.text:
            print(f"[555电影] 搜索失败: {key}")
            return {"list": [], "page": page, "pagecount": 1}

        html = resp.text
        video_list = self._parse_video_list(html)
        if not video_list:
            soup = BeautifulSoup(html, 'html.parser')
            for item in soup.select('.module-card-item'):
                v = self._parse_card_item(item)
                if v:
                    video_list.append(v)

        pagecount = self._parse_search_pagecount(html, page)
        print(f"[555电影] 搜索 '{key}' 第{page}页: {len(video_list)}条, 总{pagecount}页")
        return {"list": video_list, "page": page, "pagecount": pagecount}

    # ================================================================== #
    # 播放嗅探（原逻辑不变，仅加缓存）
    # ================================================================== #
    def _parse_player_aaaa(self, html):
        m = re.search(r'(?:var\s+)?player_aaaa\s*=\s*', html)
        if not m:
            return None
        start = html.find('{', m.end())
        if start == -1:
            return None
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(html)):
            ch = html[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == '\\':
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        raw = html[start:i + 1]
                        try:
                            return json.loads(raw)
                        except Exception:
                            try:
                                return json.loads(
                                    raw.encode('utf-8').decode('unicode_escape'))
                            except Exception:
                                return None
        return None

    def _b64_try_decode(self, s):
        s = (s or '').strip()
        if not s or len(s) < 12:
            return None
        for raw_bytes in (self._safe_b64(s), self._safe_b64(s, url=True)):
            if not raw_bytes:
                continue
            for enc in ('utf-8', 'gbk', 'latin-1'):
                try:
                    txt = raw_bytes.decode(enc)
                    break
                except Exception:
                    txt = None
            if not txt:
                continue
            txt = urllib.parse.unquote(txt)
            if re.search(r'https?://', txt) or '.m3u8' in txt or '.mp4' in txt:
                return txt
        try:
            dec = urllib.parse.unquote(s)
            if dec != s and (re.search(r'https?://', dec) or '.m3u8' in dec):
                return dec
        except Exception:
            pass
        return None

    @staticmethod
    def _safe_b64(s, url=False):
        try:
            if url:
                return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
            return base64.b64decode(s + '=' * (-len(s) % 4))
        except Exception:
            return None

    def _build_play_headers(self, video_url):
        host = ''
        m = re.match(r'https?://([^/]+)/', video_url or '')
        if m:
            host = m.group(1).lower()
        headers = dict(self.headers)
        headers['Referer'] = self.site_url + '/'
        headers['Origin'] = self.site_url
        for token in KNOWN_CDN_HOSTS:
            if token in host:
                headers['Referer'] = self.site_url + '/'
                break
        return headers

    def _play_result(self, parse, url, header):
        return {
            "parse": parse, "url": url, "header": header,
            "playerType": DEFAULT_PLAYER_TYPE,
        }

    def playerContent(self, flag, id, vipFlags):
        key = str(id)
        now = time.time()
        cached = self._play_cache.get(key)
        if cached and now - cached[0] < PLAY_TTL:
            return cached[1]

        result = self._do_player_content(flag, id, vipFlags)

        if len(self._play_cache) > 64:
            self._play_cache.clear()
        self._play_cache[key] = (now, result)
        return result

    def _do_player_content(self, flag, id, vipFlags):
        headers = dict(self.headers)
        headers['Referer'] = self.site_url + '/'
        play_url = self._fix_url(id)

        if re.search(r'\.(m3u8|mp4|flv)(\?|#|$)', play_url, re.I):
            return self._play_result(0, play_url, self._build_play_headers(play_url))

        try:
            resp = self.fetch(play_url, headers=headers, timeout=10)
        except Exception:
            resp = self._request(play_url)

        if not resp:
            return self._play_result(1, play_url, headers)

        html = resp.text or ''

        # ① player_aaaa
        data = self._parse_player_aaaa(html)
        if data:
            raw_url = (data.get('url') or '').strip().replace('\\/', '/')
            encrypt = str(data.get('encrypt', '0'))
            if raw_url and encrypt == '1':
                dec = self._b64_try_decode(raw_url)
                if dec:
                    raw_url = dec
            if raw_url and re.search(r'\.(m3u8|mp4|flv)', raw_url, re.I):
                final = self._fix_url(raw_url)
                return self._play_result(0, final, self._build_play_headers(final))
            if raw_url and raw_url.startswith(('http', '//', '/')):
                nxt = self._fix_url(raw_url)
                if nxt != play_url:
                    sub = self.playerContent(flag, nxt, vipFlags)
                    if sub and sub.get('url'):
                        return sub
            link = (data.get('link') or '').strip().replace('\\/', '/')
            if link:
                nxt = self._fix_url(link)
                if nxt != play_url:
                    sub = self.playerContent(flag, nxt, vipFlags)
                    if sub and sub.get('url'):
                        return sub

        # ② iframe
        for m in re.finditer(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.I):
            iu = m.group(1).replace('\\/', '/').strip()
            if not iu or iu.startswith('about:') or iu.startswith('javascript'):
                continue
            iu = self._fix_url(iu)
            if iu == play_url:
                continue
            try:
                r = self.fetch(iu, headers=headers, timeout=10)
                if not (r and r.text):
                    continue
                inner = r.text
                d2 = self._parse_player_aaaa(inner)
                if d2:
                    u2 = (d2.get('url') or '').strip().replace('\\/', '/')
                    if str(d2.get('encrypt', '0')) == '1':
                        dec = self._b64_try_decode(u2)
                        if dec:
                            u2 = dec
                    if u2 and re.search(r'\.(m3u8|mp4|flv)', u2, re.I):
                        final = self._fix_url(u2)
                        return self._play_result(0, final, self._build_play_headers(final))
                m3u8 = re.search(
                    r'["\'](https?://[^"\']+?\.(?:m3u8|mp4)[^"\']*)["\']',
                    inner, re.I)
                if m3u8:
                    final = self._fix_url(m3u8.group(1))
                    return self._play_result(0, final, self._build_play_headers(final))
            except Exception:
                continue

        # ③ 页面内匹配
        m = re.search(r'["\'](https?://[^"\']+?\.(?:m3u8|mp4)[^"\']*)["\']',
                      html, re.I)
        if m:
            final = self._fix_url(m.group(1))
            return self._play_result(0, final, self._build_play_headers(final))

        return self._play_result(1, play_url, headers)

    # ------------------------------------------------------------------ #
    def getHomeUrls(self):
        return self.home_urls

    def getSiteUrls(self):
        return self.site_urls