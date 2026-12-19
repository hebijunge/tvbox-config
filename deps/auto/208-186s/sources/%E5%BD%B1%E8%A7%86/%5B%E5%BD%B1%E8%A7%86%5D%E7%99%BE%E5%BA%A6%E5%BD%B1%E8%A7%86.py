# -*- coding: utf-8 -*-
# 二合一 TVBox 爬虫
# - 主页面 / 分类 / 筛选数据：来自「速搜」（含「短剧」分类 + 短剧专用筛选）
# - 首页推荐 / 分类内容 / 搜索 / 详情 / 播放：来自「百度影视」
# - 速搜不参与搜索和播放
# - 所有影视剧名统一屏蔽 "-动漫合集" 字样
# - 屏蔽 Prime Theater 线路，若唯一线路被屏蔽则自动切到同名其它源

import json
import re
import sys
import threading
import time
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter

try:
    from concurrent.futures import ThreadPoolExecutor, as_completed
except ImportError:
    ThreadPoolExecutor = None
    as_completed = None

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

try:
    import sys
    sys.path.append('..')
    from base.spider import Spider as _BaseSpider
except ImportError:
    _BaseSpider = None


# ============================================================
# 常量
# ============================================================

DOMAIN_CANDIDATES = [
    "https://www.lcnwg.com",
    "https://lcnwg.com",
    "https://www.lcnwg.top",
    "https://lcnwg.top",
]
_CURRENT_DOMAIN = DOMAIN_CANDIDATES[0]
_DOMAIN_LOCK = threading.Lock()

_SITE_MARK = "maccms"
_VERIFY_MARK = "系统安全验证"
_MIN_OK_BYTES = 10000

# 需要从影视剧名中屏蔽的字样
_NAME_BLOCK_PATTERN = re.compile(r'-\s*动漫合集', re.I)

# 需要屏蔽的播放线路名称
_BLOCK_LINE_PATTERN = re.compile(r'prime\s*theater', re.I)

UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
    "Mobile/15E148 Safari/604.1"
)

TIMEOUT_PAGE = 8
TIMEOUT_API = 5
TIMEOUT_PLAY = 4

TTL_HOME = 600
TTL_DETAIL_OK = 300
TTL_DETAIL_EMPTY = 30
TTL_SEARCH = 180
TTL_PLAY = 900
TTL_NAV = 600
TTL_MERGE = 180

DOMAIN_FAIL_THRESHOLD = 3

CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "5", "type_name": "短剧"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "3", "type_name": "综艺"},
]
TYPE_NAMES = {"1": "电影", "2": "电视剧", "3": "综艺", "4": "动漫", "5": "短剧"}


# ============================================================
# 域名跟踪器
# ============================================================
class DomainTracker(object):
    def __init__(self, candidates=None, mark=_SITE_MARK):
        self.candidates = candidates or DOMAIN_CANDIDATES
        self.mark = mark
        self._probe_lock = threading.Lock()
        self._probing = False
        self._fail_count = 0
        self._last_probe = 0.0
        self._min_probe_interval = 30.0

    @staticmethod
    def current():
        with _DOMAIN_LOCK:
            return _CURRENT_DOMAIN

    def is_healthy(self):
        return self._fail_count < DOMAIN_FAIL_THRESHOLD

    def mark_failed(self):
        self._fail_count += 1
        if self._fail_count >= DOMAIN_FAIL_THRESHOLD:
            self.probe_async()

    def mark_ok(self):
        self._fail_count = 0

    def probe_async(self):
        with self._probe_lock:
            if self._probing:
                return
            if time.time() - self._last_probe < self._min_probe_interval:
                return
            self._probing = True
        threading.Thread(target=self._probe_worker, daemon=True).start()

    def _probe_worker(self):
        try:
            best = self._probe_all()
            if best:
                self._switch(best)
                self._fail_count = 0
        finally:
            with self._probe_lock:
                self._probing = False
                self._last_probe = time.time()

    def _probe_all(self):
        results = {}
        if ThreadPoolExecutor is not None and len(self.candidates) > 1:
            try:
                with ThreadPoolExecutor(max_workers=min(5, len(self.candidates))) as ex:
                    fut_map = {ex.submit(self._probe_one, d): d for d in self.candidates}
                    for f in as_completed(fut_map, timeout=TIMEOUT_API + 3):
                        d = fut_map[f]
                        try:
                            results[d] = f.result(timeout=TIMEOUT_API)
                        except Exception:
                            results[d] = False
            except Exception:
                for d in self.candidates:
                    results[d] = self._probe_one(d)
        else:
            for d in self.candidates:
                results[d] = self._probe_one(d)
        for d in self.candidates:
            if results.get(d):
                return d
        return None

    def _probe_one(self, domain):
        try:
            r = requests.get(
                domain + "/", timeout=min(TIMEOUT_API, 6),
                headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.8"},
                verify=False,
            )
            if r.status_code != 200:
                return False
            text = r.text
            if len(text) < _MIN_OK_BYTES:
                return False
            if _VERIFY_MARK in text:
                return False
            if self.mark not in text.lower():
                return False
            return True
        except Exception:
            return False

    @staticmethod
    def _switch(domain):
        global _CURRENT_DOMAIN
        with _DOMAIN_LOCK:
            if domain and domain != _CURRENT_DOMAIN:
                _CURRENT_DOMAIN = domain


TRACKER = DomainTracker()


# ============================================================
# Spider 主类
# ============================================================
_Base = _BaseSpider if _BaseSpider is not None else object


class Spider(_Base):
    siteUrl = DOMAIN_CANDIDATES[0]
    headers = {
        'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Accept-Encoding': 'gzip, deflate',
        'Referer': DOMAIN_CANDIDATES[0] + '/',
    }

    _BLOCK_LINE_PATTERN = _BLOCK_LINE_PATTERN

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.session.headers['Connection'] = 'keep-alive'
        self.session.verify = False
        adapter = HTTPAdapter(pool_connections=20, pool_maxsize=40, max_retries=0, pool_block=False)
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)

        self._tracker = TRACKER
        self._lock = threading.Lock()
        self._home_cache = []
        self._home_cache_time = 0
        self._detail_cache = {}
        self._search_cache = {}
        self._play_cache = {}
        self._prefetching = set()
        self._nav_lock = threading.Lock()
        self._nav_map = {}
        self._nav_time = 0

        # 自动切源相关
        self._playurl_to_name = {}   # 播放页 URL -> 片名
        self._alt_play_cache = {}    # 屏蔽线路切源结果缓存
        self._merge_cache = {}       # 同名合并结果缓存

    def getName(self):
        return "速搜百度"

    def init(self, extend=""):
        self.extend = extend or ""
        try:
            super().init(extend)
        except Exception:
            pass
        self._tracker.probe_async()

    @property
    def HOST(self):
        return self._tracker.current()

    # ============================================================
    # 速搜部分：分类 & 筛选
    # ============================================================
    @staticmethod
    def _values(values):
        return [{"n": n, "v": v} for n, v in values]

    def _filters(self, type_id):
        types = {
            "1": ["剧情", "喜剧", "动作", "爱情", "科幻", "动画", "悬疑", "惊悚", "恐怖", "犯罪", "冒险", "奇幻", "战争", "历史", "传记", "家庭"],
            "2": ["剧情", "喜剧", "动作", "爱情", "玄幻", "科幻", "悬疑", "惊悚", "恐怖", "犯罪", "传记", "历史", "战争"],
            "3": ["真人秀", "脱口秀", "音乐", "歌舞", "喜剧", "竞技", "旅游", "美食", "纪实"],
            "4": ["动画", "动作", "冒险", "奇幻", "科幻", "校园", "恋爱", "搞笑", "热血", "悬疑", "治愈"],
            "5": [
                "都市", "甜宠", "逆袭", "重生", "穿越", "古装", "豪门", "虐恋",
                "战神", "神医", "悬疑", "喜剧", "家庭", "年代", "系统", "萌宝",
                "追妻", "复仇", "赘婿", "乡村", "职场", "校园", "婚姻", "亲情",
                "仙侠", "民国", "脑洞", "打脸",
            ],
        }
        areas = {
            "5": ["大陆", "港台", "日韩", "欧美", "其他"],
        }.get(type_id, ["大陆", "美国", "香港", "台湾", "日本", "韩国", "英国", "法国", "德国", "意大利", "西班牙", "印度", "泰国", "俄罗斯"])
        years = [str(y) for y in range(2026, 2009, -1)] + ["2000-2009", "1990-1999", "1980-1989"]
        return [
            {"key": "class", "name": "类型", "init": "", "value": self._values([("全部", "")] + [(x, x) for x in types.get(type_id, [])])},
            {"key": "area", "name": "地区", "init": "", "value": self._values([("全部", "")] + [(x, x) for x in areas])},
            {"key": "year", "name": "年份", "init": "", "value": self._values([("全部", "")] + [(x, x) for x in years])},
            {"key": "by", "name": "排序", "init": "time", "value": self._values([("最新", "time"), ("热度", "hits"), ("评分", "score")])},
        ]

    # ============================================================
    # 网络 & 工具
    # ============================================================
    def _mk_headers(self, referer=''):
        headers = {'Connection': 'keep-alive'}
        if referer:
            headers['Referer'] = referer
        return headers

    def _get(self, url, referer='', timeout=TIMEOUT_PAGE):
        for attempt in range(2):
            try:
                r = self.session.get(url, timeout=timeout, headers=self._mk_headers(referer))
                if r.status_code == 429:
                    time.sleep(2.0)
                    continue
                r.raise_for_status()
                r.encoding = r.apparent_encoding or 'utf-8'
                if _VERIFY_MARK in r.text[:2000]:
                    self._tracker.mark_failed()
                    return None
                self._tracker.mark_ok()
                return r
            except Exception:
                self._tracker.mark_failed()
                if attempt == 0:
                    time.sleep(0.3)
                else:
                    return None
        return None

    def _get_text(self, url, referer='', timeout=TIMEOUT_PAGE):
        r = self._get(url, referer, timeout)
        return r.text if r is not None else ""

    @staticmethod
    def _cache_get(cache, key, ttl=None):
        item = cache.get(key)
        if item and time.time() - item[0] < (ttl if ttl is not None else item[2]):
            return item[1]
        return None

    @staticmethod
    def _cache_set(cache, key, value, ttl=TTL_HOME):
        if len(cache) > 512:
            cache.clear()
        cache[key] = (time.time(), value, ttl)

    @staticmethod
    def _soup(html):
        if not html or BeautifulSoup is None:
            return None
        try:
            return BeautifulSoup(html, 'lxml')
        except Exception:
            try:
                return BeautifulSoup(html, 'html.parser')
            except Exception:
                return None

    @staticmethod
    def _abs(u):
        u = (u or '').strip()
        if not u:
            return ''
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('/'):
            return TRACKER.current() + u
        if not u.startswith('http'):
            return TRACKER.current() + '/' + u
        return u

    @staticmethod
    def _clean_name(raw):
        if not raw:
            return raw
        raw = re.sub(r'<span[^>]*class="[^"]*score[^"]*"[^>]*>.*?</span>', '', raw, flags=re.S)
        raw = _NAME_BLOCK_PATTERN.sub('', raw)
        raw = re.sub(r'\s+', ' ', raw).strip()
        raw = re.sub(r'\s+\d+\s*\.\s*\d+\s*$', '', raw).strip()
        return raw

    @staticmethod
    def _pick_pic(el):
        if el is None:
            return ''
        for attr in ('data-original', 'data-src', 'src'):
            val = str(el.get(attr) or '').strip()
            if val:
                return Spider._abs(val)
        return ''

    def _parse_cards(self, html, limit=60):
        if not html:
            return []
        soup = self._soup(html)
        if soup is None:
            return []
        items = {}
        for li in soup.select('li.dx-vod'):
            vid, pic = None, ''
            dj = str(li.get('data-json') or '')
            if dj:
                try:
                    d = json.loads(dj.replace('\\/', '/'))
                    vid = str(d.get('id') or '')
                    pic = str(d.get('pic') or '')
                except Exception:
                    pass
            if not vid:
                m = re.search(r'data-id="(\d+)"', str(li))
                vid = m.group(1) if m else None
            if not vid:
                continue

            a = li.select_one('a.cover-area, a[href*="/lcnwgdt/"]')
            if not a:
                continue
            title = str(a.get('title') or '').strip()
            if not title:
                h = li.select_one('h5.title, h5')
                if h:
                    title = h.get_text(strip=True)
            if not title:
                continue
            if not pic:
                pic = self._pick_pic(a)

            remarks = ''
            st = li.select_one('span.vod_remarks')
            if st:
                remarks = st.get_text(strip=True)

            items[vid] = {
                'vod_id': vid,
                'vod_name': self._clean_name(title),
                'vod_pic': pic,
                'vod_remarks': remarks,
            }
        return list(items.values())[:limit]

    # ============================================================
    # 导航 & URL 工具
    # ============================================================
    def _load_nav(self):
        now = time.time()
        with self._nav_lock:
            if self._nav_map and now - self._nav_time < TTL_NAV:
                return dict(self._nav_map)
        text = self._get_text(self.HOST + "/", timeout=6)
        soup = self._soup(text)
        nav = {}
        if soup:
            keywords = ("电影", "电视剧", "连续剧", "动漫", "综艺", "短剧", "微短剧", "短剧大全")
            for a in soup.select('a[href]'):
                t = (a.get_text(strip=True) or '').strip()
                h = str(a.get('href') or '').strip()
                if not h or not t or len(t) > 12:
                    continue
                for key in keywords:
                    if key in t:
                        nav.setdefault(key, self._abs(h))
        with self._nav_lock:
            if nav:
                self._nav_map = nav
                self._nav_time = now
        return nav

    def _type_url(self, type_name):
        mapping = {
            "电影": ["电影"],
            "电视剧": ["电视剧", "连续剧"],
            "动漫": ["动漫"],
            "综艺": ["综艺"],
            "短剧": ["短剧", "微短剧", "短剧大全"],
        }
        nav = self._load_nav()
        for key in mapping.get(type_name, [type_name]):
            if key in nav:
                return nav[key]
        return ""

    @staticmethod
    def _url_with_params(base, params):
        if not base:
            return base
        parts = urlsplit(base)
        q = dict(parse_qsl(parts.query))
        for k, v in params.items():
            if v:
                q[k] = v
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))

    @staticmethod
    def _pseudo_url(base_url, params):
        if not base_url:
            return ""
        parts = urlsplit(base_url)
        path = parts.path.rstrip("/")
        if path.endswith(".html"):
            return ""
        segs = []
        for k in ("class", "area", "year", "by"):
            v = params.get(k)
            if v:
                segs.append(f"{k}/{quote(str(v), safe='')}")
        p = params.get("page")
        if p and str(p) != "1":
            segs.append(f"page/{p}")
        if not segs:
            return ""
        new_path = path + "/" + "/".join(segs) + ".html"
        return urlunsplit((parts.scheme, parts.netloc, new_path, "", ""))

    # ============================================================
    # 首页
    # ============================================================
    def _load_home(self):
        now = int(time.time())
        with self._lock:
            if self._home_cache and now - self._home_cache_time < TTL_HOME:
                return list(self._home_cache[:60])
        try:
            html = self._get_text(self.HOST + "/", timeout=6)
            vod_list = self._parse_cards(html, limit=60)
            if vod_list:
                with self._lock:
                    self._home_cache = vod_list
                    self._home_cache_time = int(time.time())
            return vod_list
        except Exception:
            return []

    def homeContent(self, filter=False):
        vod_list = self._load_home()
        result = {"class": CLASSES, "list": vod_list}
        if filter:
            result["filters"] = {c["type_id"]: self._filters(c["type_id"]) for c in CLASSES}
        return result

    def homeVideoContent(self):
        return {"list": self._load_home()}

    # ============================================================
    # 分类
    # ============================================================
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        type_name = TYPE_NAMES.get(str(tid), "")
        base_url = self._type_url(type_name)
        if not base_url:
            return {"list": [], "page": page, "pagecount": 1, "limit": 36, "total": 0}

        params = {}
        for k in ("class", "area", "year", "by"):
            v = str((extend or {}).get(k, "") or "")
            if v:
                params[k] = v
        if page > 1:
            params["page"] = page

        url = self._url_with_params(base_url, params)
        try:
            text = self._get_text(url, referer=self.HOST + "/", timeout=8)
        except Exception:
            text = ""
        items = self._parse_cards(text, limit=36)

        if not items and params:
            alt = self._pseudo_url(base_url, params)
            if alt and alt != url:
                try:
                    alt_text = self._get_text(alt, referer=self.HOST + "/", timeout=8)
                except Exception:
                    alt_text = ""
                items = self._parse_cards(alt_text, limit=36)

        pagecount = page + 1 if len(items) >= 30 else page
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": 36,
            "total": len(items),
        }

    # ============================================================
    # 详情（含自动切源）
    # ============================================================
    def detailContent(self, ids):
        if isinstance(ids, str):
            ids = [ids]
        vid = str(ids[0]).split(',')[0].strip()
        if not vid:
            return {"list": []}

        cached = self._cache_get(self._detail_cache, vid, None)
        if cached is not None:
            return cached

        result = self._fetch_detail(vid)
        ttl = TTL_DETAIL_OK if result.get("list") else TTL_DETAIL_EMPTY
        self._cache_set(self._detail_cache, vid, result, ttl)
        if result.get("list"):
            self._prefetch_play(result["list"][0])
        return result

    def _fetch_detail(self, vid, _no_merge=False):
        html = self._get_text(f"{self.HOST}/lcnwgdt/{vid}.html", timeout=6)
        if not html:
            return {"list": []}
        soup = self._soup(html)
        if soup is None:
            return {"list": []}

        name = ''
        h1 = soup.select_one('h1')
        if h1:
            name = self._clean_name(h1.get_text(' ', strip=True))
        if not name:
            t1 = soup.title
            if t1:
                name = self._clean_name(
                    re.sub(r'[《》].*?[》]|全集在线播放.*$|_百度影视$', '',
                           t1.get_text(strip=True))
                )

        pic = ''
        img = soup.select_one('.obj-pic img') or soup.select_one('img.lazy')
        if img:
            pic = self._pick_pic(img)

        meta = {}
        tags = []
        vi = soup.select_one('.video-info')
        if vi:
            for a in vi.select('a'):
                t = a.get_text(strip=True)
                if t and t not in tags:
                    tags.append(t)
            for t in tags:
                if re.fullmatch(r'\d{4}', t):
                    meta['year'] = t
                    break

        AREA_ALIAS = {'中国大陆': '大陆', '中国香港': '香港', '中国台湾': '台湾'}
        key_map = {'导演': 'director', '主演': 'actor',
                   '制片国家/地区': 'area', '状态': 'remarks'}
        for p in soup.select('.info-items'):
            label_el = p.find('label')
            if label_el is None:
                continue
            label = (label_el.get_text(strip=True) or '').rstrip(':：')
            if label not in key_map:
                continue
            full = p.get_text(' ', strip=True)
            val = full[len(label_el.get_text(strip=True)):].strip()
            val = val.lstrip(':： ').strip()
            val = re.sub(r'^\s*[/|]\s*', '', val)
            val = re.sub(r'\s*/\s*$', '', val).strip()
            if key_map.get(label) == 'area' and val in AREA_ALIAS:
                val = AREA_ALIAS[val]
            if val:
                meta.setdefault(key_map[label], val)

        content = ''
        vc = soup.select_one('.vod_content')
        if vc:
            content = vc.get_text(' ', strip=True)
        if not content:
            meta_el = soup.find('meta', attrs={'name': 'description'})
            if meta_el:
                content = str(meta_el.get('content') or '')[:200]

        # ---------- 播放线路收集（屏蔽 Prime Theater） ----------
        play_groups = []
        for box in soup.select('div[id^="playlist_"]'):
            src_name = ''
            h2 = box.select_one('h2')
            if h2:
                src_name = h2.get_text(strip=True)
            src_name = (src_name or '').strip()

            if src_name and self._BLOCK_LINE_PATTERN.search(src_name):
                continue

            eps = []
            for a in box.select('a[href*="/lcnwgpy/"]'):
                ep_name = a.get_text(strip=True) or '播放'
                ep_url = self._abs(str(a.get('href') or ''))
                if ep_url:
                    eps.append((ep_name, ep_url))
            if eps:
                play_groups.append((src_name or '线路', eps))

        # ---------- 若为空且允许合并，自动切到同名其它源 ----------
        if not play_groups and not _no_merge and name:
            alt_groups = self._merge_other_sources(name, vid)
            if alt_groups:
                play_groups = alt_groups

        play_from, play_url = '', ''
        for src_name, eps in play_groups:
            ep_parts = [f"{n}${u}" for n, u in eps]
            play_from = ((play_from + '$$$' + src_name) if play_from else src_name)
            play_url = ((play_url + '$$$' + '#'.join(ep_parts)) if play_url else '#'.join(ep_parts))

        # 记录 URL → 片名 映射（用于屏蔽线路直调时自动切源）
        if name and play_url:
            if len(self._playurl_to_name) > 2000:
                self._playurl_to_name.clear()
            for seg in play_url.split('$$$'):
                for item in seg.split('#'):
                    parts = item.split('$', 1)
                    if len(parts) == 2 and parts[1]:
                        self._playurl_to_name[parts[1]] = name

        detail = {
            "vod_id": vid,
            "vod_name": name or f"视频{vid}",
            "vod_pic": pic or self.HOST,
            "type_name": tags[0] if tags else '',
            "vod_year": meta.get('year', ''),
            "vod_area": meta.get('area', ''),
            "vod_remarks": meta.get('remarks', ''),
            "vod_actor": meta.get('actor', ''),
            "vod_director": meta.get('director', ''),
            "vod_content": content,
            "vod_play_from": play_from or '默认',
            "vod_play_url": play_url or '',
        }
        return {"list": [detail]}

    # ---------- 同名其它源合并 ----------
    def _merge_other_sources(self, name, self_vid):
        name = (name or '').strip()
        if not name:
            return []

        cached = self._cache_get(self._merge_cache, name, TTL_MERGE)
        if cached is not None:
            return [(g[0], list(g[1])) for g in cached]

        try:
            results = self._suggest(name, limit=20)
        except Exception:
            results = []
        if not results:
            self._cache_set(self._merge_cache, name, [], 60)
            return []

        candidates = []
        self_vid = str(self_vid or '')
        for r in results:
            rid = str(r.get('vod_id') or '')
            rname = (r.get('vod_name') or '').strip()
            if not rid or rid == self_vid:
                continue
            if rname == name or (name in rname and len(name) >= 2):
                candidates.append(rid)
            if len(candidates) >= 4:
                break

        if not candidates:
            self._cache_set(self._merge_cache, name, [], 60)
            return []

        def _job(v):
            try:
                res = self._fetch_detail(v, _no_merge=True)
                return res.get('list') or []
            except Exception:
                return []

        all_vods = []
        if ThreadPoolExecutor is not None:
            try:
                with ThreadPoolExecutor(max_workers=min(4, len(candidates))) as ex:
                    futs = {ex.submit(_job, v): v for v in candidates}
                    for f in as_completed(futs, timeout=TIMEOUT_PAGE * 2 + 5):
                        try:
                            all_vods.extend(f.result(timeout=TIMEOUT_PAGE) or [])
                        except Exception:
                            continue
            except Exception:
                pass
        else:
            for v in candidates:
                all_vods.extend(_job(v))

        merged = []
        seen_names, seen_urls = set(), set()
        for vod in all_vods:
            self._collect_groups_from_vod(vod, merged, seen_names, seen_urls)

        # 转可缓存结构
        cache_data = [(g[0], tuple(g[1])) for g in merged]
        self._cache_set(self._merge_cache, name, cache_data, TTL_MERGE)
        return merged

    def _collect_groups_from_vod(self, vod, merged, seen_names, seen_urls):
        from_str = vod.get('vod_play_from') or ''
        url_str = vod.get('vod_play_url') or ''
        froms = from_str.split('$$$')
        urls = url_str.split('$$$')
        if len(froms) != len(urls):
            return
        for f_name, u_str in zip(froms, urls):
            f_name = (f_name or '').strip()
            if not f_name or not u_str:
                continue
            if self._BLOCK_LINE_PATTERN.search(f_name):
                continue
            f_name = re.sub(r'[\$#]', '', f_name) or '线路'
            final_name = f_name
            idx = 2
            while final_name in seen_names:
                final_name = f'{f_name}-{idx}'
                idx += 1
            eps = []
            for item in u_str.split('#'):
                parts = item.split('$', 1)
                if len(parts) == 2 and parts[1]:
                    purl = parts[1].strip()
                    if not purl or purl in seen_urls:
                        continue
                    seen_urls.add(purl)
                    eps.append((parts[0], purl))
            if eps:
                seen_names.add(final_name)
                merged.append((final_name, eps))

    # ---------- 屏蔽线路直调时切换其它源第一集 ----------
    def _alt_play_for_blocked(self, play_url):
        play_url = self._abs(str(play_url))
        if not play_url:
            return None

        cached = self._cache_get(self._alt_play_cache, play_url, TTL_PLAY)
        if cached is not None:
            return cached if cached.get('url') else None

        name = self._playurl_to_name.get(play_url)
        if not name:
            return None

        groups = self._merge_other_sources(name, '')
        if not groups:
            self._cache_set(self._alt_play_cache, play_url, {"url": ""}, 60)
            return None

        for _, eps in groups:
            if not eps:
                continue
            _, first_url = eps[0]
            try:
                m3u8 = self._resolve_play(first_url)
            except Exception:
                m3u8 = ''
            if m3u8:
                payload = self._play_payload(m3u8)
                self._cache_set(self._alt_play_cache, play_url, payload, TTL_PLAY)
                return payload

        self._cache_set(self._alt_play_cache, play_url, {"url": ""}, 60)
        return None

    # ============================================================
    # 播放
    # ============================================================
    def _resolve_play(self, play_url):
        cached = self._cache_get(self._play_cache, play_url, TTL_PLAY)
        if cached:
            return cached
        real = ''
        try:
            text = self._get_text(play_url, referer=self.HOST + '/', timeout=TIMEOUT_PLAY)
            if text:
                m = re.search(r'var\s+player_\w+\s*=\s*(\{.*?\})\s*[;<]', text, re.S)
                if m:
                    try:
                        data = json.loads(m.group(1))
                        u = (data.get('url') or '').replace('\\/', '/').strip()
                        if u:
                            real = self._abs(u)
                    except Exception:
                        pass
                if not real:
                    m2 = re.search(r'"url"\s*:\s*"([^"]+\.m3u8[^"]*)"', text)
                    if m2:
                        real = self._abs(m2.group(1).replace('\\/', '/'))
                if not real:
                    m3 = re.search(r'"url"\s*:\s*"(https?://[^"]+)"', text)
                    if m3:
                        u = m3.group(1).replace('\\/', '/').strip()
                        if '.m3u8' in u.lower() or '.mp4' in u.lower():
                            real = self._abs(u)
        except Exception:
            real = ''
        if real:
            self._cache_set(self._play_cache, play_url, real, TTL_PLAY)
        return real

    def _first_play_url(self, vod):
        for seg in (vod.get("vod_play_url") or "").split("$$$"):
            for item in seg.split("#"):
                parts = item.split("$", 1)
                if len(parts) == 2 and parts[1]:
                    return parts[1]
        return None

    def _prefetch_play(self, vod):
        target = self._first_play_url(vod)
        if not target:
            return
        with self._lock:
            if (self._cache_get(self._play_cache, target, TTL_PLAY)
                    or target in self._prefetching):
                return
            self._prefetching.add(target)

        def _job():
            try:
                self._resolve_play(target)
            except Exception:
                pass
            finally:
                with self._lock:
                    self._prefetching.discard(target)

        threading.Thread(target=_job, daemon=True).start()

    def _play_payload(self, playurl):
        is_m3u8 = '.m3u8' in playurl.lower()
        return {
            "parse": 0,
            "playUrl": "",
            "url": playurl,
            "header": {
                "User-Agent": UA,
                "Referer": self.HOST + "/",
                "Origin": self.HOST,
            },
            "format": "application/x-mpegURL" if is_m3u8 else "",
            "contentType": "application/x-mpegURL" if is_m3u8 else "",
        }

    def playerContent(self, flag, id, vipFlags):
        if not id:
            return {"parse": 0, "playUrl": "", "url": ""}

        # 屏蔽线路直调 → 自动切到同名其它源第一集
        if flag and self._BLOCK_LINE_PATTERN.search(str(flag)):
            alt = self._alt_play_for_blocked(id)
            if alt:
                return alt
            return {"parse": 0, "playUrl": "", "url": ""}

        play_url = self._abs(str(id))
        m3u8 = self._resolve_play(play_url)
        if m3u8:
            return self._play_payload(m3u8)
        return {
            "parse": 1,
            "playUrl": "",
            "url": play_url,
            "header": {"User-Agent": UA, "Referer": self.HOST + "/"},
        }

    # ============================================================
    # 搜索
    # ============================================================
    @staticmethod
    def _norm_keyword(keyword):
        if not isinstance(keyword, str):
            keyword = str(keyword or '')
        kw = (keyword or '').strip()
        kw = re.sub(r'[\s\u3000]+', '', kw)
        if '%' in kw:
            try:
                dec = unquote(kw)
                if dec != kw:
                    kw = dec.strip()
            except Exception:
                pass
        return kw

    def _suggest(self, keyword, limit=100):
        kw = self._norm_keyword(keyword)
        if not kw:
            return []
        try:
            url = f"{self.HOST}/index.php/ajax/suggest?mid=1&wd=" + quote(kw) + f"&limit={limit}"
            text = self._get_text(url, referer=self.HOST + '/', timeout=TIMEOUT_API)
            if not text:
                return []
            data = json.loads(text)
            if data.get('code') != 1:
                return []
            out, seen = [], set()
            for it in data.get('list') or []:
                vid = str(it.get('id') or '')
                name = str(it.get('name') or '').strip()
                if not vid or not name or vid in seen:
                    continue
                seen.add(vid)
                out.append({
                    'vod_id': vid,
                    'vod_name': self._clean_name(name),
                    'vod_pic': self._abs(it.get('pic') or ''),
                    'vod_remarks': str(it.get('remark') or ''),
                })
                if len(out) >= limit:
                    break
            return out
        except Exception:
            return []

    def suggest(self, word):
        return self._suggest(word, limit=20)

    def searchContent(self, keyword, quick=False, pg=1):
        key = self._norm_keyword(keyword)
        if not key:
            return {"list": []}

        cached = self._cache_get(self._search_cache, key, TTL_SEARCH)
        if cached is not None:
            return cached

        result = self._suggest(key, limit=100)
        if not result and not quick:
            for sub in self._split_keywords(key):
                sub_res = self._suggest(sub, limit=50)
                if sub_res:
                    kept = [r for r in sub_res if key in r['vod_name']]
                    if kept:
                        result = kept[:20]
                        break

        resp = {"list": result[:40]}
        self._cache_set(self._search_cache, key, resp, TTL_SEARCH)
        return resp

    @staticmethod
    def _split_keywords(key):
        cands = []
        n = len(key)
        if n <= 2:
            return [key]
        cands.append(key[:2])
        cands.append(key[-2:])
        if n >= 3:
            cands.append(key[0])
            cands.append(key[-1])
            cands.append(key[1])
        seen, out = set(), []
        for c in cands:
            if c and c not in seen:
                seen.add(c)
                out.append(c)
        return out

    # ============================================================
    # 生命周期
    # ============================================================
    def localProxy(self, param):
        action = param.get('do') if isinstance(param, dict) else ''
        if action == 'domain':
            return [200, "text/plain; charset=utf-8",
                    TRACKER.current().encode('utf-8'), ""]
        return [200, "text/plain; charset=utf-8", b"", ""]

    def destroy(self):
        try:
            self.session.close()
        except Exception:
            pass

    def close(self):
        try:
            self.session.close()
        except Exception:
            pass