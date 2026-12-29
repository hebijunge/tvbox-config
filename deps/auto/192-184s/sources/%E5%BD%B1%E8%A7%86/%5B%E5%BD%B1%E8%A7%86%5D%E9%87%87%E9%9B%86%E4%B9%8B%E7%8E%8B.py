# -*- coding: utf-8 -*-
# 融合采集 - 首页推荐屏蔽 ㊙️ 资源站
# 支持 Cat/TVBox Python Spider
#
# 【★聚合采集/播放线路】采集全部资源站的所有剧集线路，不设上限
#   - 每个资源站的每条子线路都独立展示（不合并）
#   - 不再按"首集URL相同"去重（镜像 CDN 也全部保留）
#   - 如同一资源有 20 条线路 → 加载 20 条
#   - 命名：源名 / 源名2 / 源名3 ...（纯源名+序号，无附加文字）
# 【★线路排序】按播放 URL 域名实测速度升序，快的最前
# 【★海报位】线路数-资源站名称-剧集数
# 【★海报随动】先快速同步补图（0.5s）再后台补齐；图片缓存持久化
# 【★提速】_fetch_matches 优先 detail+wd 一次拿完整数据

import re
import os
import json
import time
import tempfile
import requests
import warnings
import threading
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlparse, parse_qs
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    warnings.filterwarnings('ignore')
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass

from base.spider import Spider

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

AGG_TAG_ID = '__AGG__'
AGG_TAG_NAME = '🔗聚合资源'

AGG_FILTERS = {
    'cate': ['全部', '电影', '电视剧', '动漫', '综艺', '短剧', '纪录'],
    'area': ['全部', '大陆', '香港', '台湾', '美国', '日本', '韩国',
             '泰国', '英国', '法国', '其他'],
    'year': ['全部', '2026', '2025', '2024', '2023', '2022',
             '2021', '2020', '2019', '2018', '2017', '更早'],
    'sort': ['默认', '最新', '最热'],
}

CATEGORY_KEYWORDS = {
    '电影':   ['电影', '电影片', '动作片', '喜剧片', '爱情片', '科幻片',
               '恐怖片', '剧情片', '战争片', '犯罪片', '悬疑片', '奇幻片'],
    '电视剧': ['电视剧', '连续剧', '国产剧', '港台剧', '日韩剧', '欧美剧',
               '海外剧', '剧集'],
    '动漫':   ['动漫', '动画', '动画片', '国漫', '日漫', '欧美动漫'],
    '综艺':   ['综艺', '综艺片', '真人秀', '脱口秀'],
    '短剧':   ['短剧', '微短剧', '竖屏短剧', '爽文短剧'],
    '纪录':   ['纪录片', '记录片'],
}

# ================== 可调参数 ==================
LINE_BATCH = 10
LINE_BATCH_FAST = 6
SPEED_TIMEOUT = 3
SPEED_WORKERS = 35
SEARCH_RESULT_LIMIT = 100
SEARCH_PER_SOURCE = 20
SEARCH_TOTAL_TIMEOUT = 4
FIRST_LOAD_SOURCES = 4
HOME_LIST_WORKERS = 4
SEARCH_WORKERS = 32
SEARCH_TIMEOUT = 1.2

# ★聚合详情采集（不设上限）
DETAIL_AGG_FIRST = 9999
DETAIL_AGG_WORKERS = 48
DETAIL_AGG_TIMEOUT = 1.3
DETAIL_AGG_WAIT_EXTRA = 1.2

CAT_TIMEOUT = 2
CAT_MAX_ATTEMPTS = 2

# ★线路实测速度
HOST_SPEED_TIMEOUT = 1.2
HOST_SPEED_WORKERS = 32
HOST_SPEED_TOTAL_WAIT = 1.5
CACHE_HOST_SPEED = 1800

# ★聚合采集
AGG_FETCH_TIMEOUT = 2.5
AGG_TOTAL_WAIT = 10
AGG_CONCURRENT = 64
AGG_PREPARE_WAIT = 3
AGG_PER_SOURCE_LIMIT = 0
AGG_PER_PAGE = 60
AGG_MAX_PAGECOUNT = 100
AGG_MAX_TYPE_IDS = 3
AGG_STRICT_CATE = False

# ★筛选探测
AGG_PROBE_FILTERS = True
AGG_PROBE_SOURCES = 5
AGG_PROBE_TIMEOUT = 2
AGG_PROBE_WORKERS = 16
AGG_PROBE_TOTAL_WAIT = 15
AGG_PROBE_TTL = 86400

# ★海报补图
ENRICH_TIMEOUT = 1.5
ENRICH_FAST_WAIT = 0.5
ENRICH_BG_WAIT = 3.0
ENRICH_PAGE_LIMIT = 60
ENRICH_SEARCH_LIMIT = 40
ENRICH_AGG_LIMIT = 60

CACHE_HOME = 120
CACHE_CAT = 300
CACHE_DETAIL = 300
CACHE_SEARCH = 180
CACHE_PLAY = 300
CACHE_CLASS = 3600
RESP_CACHE_MAX = 1200

VALIDATE_TIMEOUT = 3
VALIDATE_MAX_WORKERS = 20

FAIL_THRESHOLD = 3
FAIL_COOLDOWN = 600

DISK_SAVE_DEBOUNCE = 30

PIC_CACHE_MAX = 5000

# ================== 采集源列表 ==================
SOURCES = [
    {'key': 'dyttzy',   'name': '🎬电影天堂',   'api': 'http://caiji.dyttzyapi.com/api.php/provide/vod'},
    {'key': 'xsd',      'name': '⚡闪电',       'api': 'https://xsd.sdzyapi.com/api.php/provide/vod/'},
    {'key': 'sdzy',     'name': '⚡速度',       'api': 'https://sdzyapi.com/api.php/provide/vod'},
    {'key': 'bfzy',     'name': '🌪暴风',       'api': 'https://bfzyapi.com/api.php/provide/vod'},
    {'key': 'lzi',      'name': '🧸量子',       'api': 'https://cj.lziapi.com/api.php/provide/vod'},
    {'key': 'zy360',    'name': '🐾360',        'api': 'https://360zy5.com/api.php/provide/vod'},
    {'key': 'ty',       'name': '🗻天涯',       'api': 'https://tyyszy.com/api.php/provide/vod'},
    {'key': 'suoni',    'name': '🌐索尼',       'api': 'https://suoniapi.com/api.php/provide/vod'},
    {'key': 'ikun',     'name': '🐮爱酷',       'api': 'https://ikunzy.xyz/api.php/provide/vod/'},
    {'key': 'piaoling', 'name': '🍃飘零',       'api': 'https://p2100.net/api.php/provide/vod'},
    {'key': 'hyzy',     'name': '🐯虎牙',       'api': 'https://www.huyaapi.com/api.php/provide/vod'},
    {'key': 'ffzy',     'name': '👑非凡',       'api': 'https://cj.ffzyapi.com/api.php/provide/vod'},
    {'key': 'dbzy',     'name': '📉豆瓣',       'api': 'https://dbzy.tv/api.php/provide/vod'},
    {'key': 'hhzy',     'name': '🎊豪华',       'api': 'https://hhzyapi.com/api.php/provide/vod'},
    {'key': 'modu',     'name': '🏙魔都',       'api': 'https://www.mdzyapi.com/api.php/provide/vod'},
    {'key': 'wujin',    'name': '⛅无尽',       'api': 'https://api.wujinapi.cc/api.php/provide/vod'},
    {'key': 'guangsu',  'name': '🌕光速',       'api': 'https://api.guangsuapi.com/api.php/provide/vod'},
    {'key': 'xinlang',  'name': '🍂新浪',       'api': 'https://api.xinlangapi.com/xinlangapi.php/provide/vod'},
    {'key': 'zuid',     'name': '🍀最大',       'api': 'https://api.zuidapi.com/api.php/provide/vod'},
    {'key': 'yhzy',     'name': '🌸樱花',       'api': 'https://m3u8.apiyhzy.com/api.php/provide/vod'},
    {'key': 'nnzy',     'name': '🐮牛牛',       'api': 'https://api.niuniuzy.me/api.php/provide/vod'},
    {'key': 'subo',     'name': '🏎速播',       'api': 'https://subocaiji.com/api.php/provide/vod'},
    {'key': 'yaya',     'name': '🦆鸭鸭',       'api': 'https://yayazy2.com/api.php/provide/vod/'},
    {'key': 'jisu',     'name': '⚡极速',       'api': 'https://jszyapi.com/api.php/provide/vod'},
    {'key': 'hdzyk',    'name': '✨优质',       'api': 'https://api.yyzy-tv.vip/inc/apijson.php?ac=list'},
    {'key': 'wsyzy',    'name': '💧无水印',     'api': 'https://api.wsyzy.net/api.php/provide/vod'},
]

# ================== 名称匹配 ==================
_SUFFIX_STRIP = re.compile(
    r'(国语版?|粤语版?|日语版?|英语版?|韩语版?|中文字幕|中字|'
    r'高清版?|超清|蓝光|720p|1080p|2160p|4k|hdr|'
    r'完整版|正片|高清|hd|bd|'
    r'网飞版?|netflix版?|官方版?)', re.I
)
_PUNCT = re.compile(r'[\s·•：:，,。！？!?（）()【】\[\]"\'`\-_、/\\]')
_SEASON_TAIL = re.compile(
    r'(第[一二三四五六七八九十\d]+季|第[一二三四五六七八九十\d]+部|season\s*\d+)$', re.I
)

_EP_PATTERNS = (
    re.compile(r'全\s*(\d+)\s*集'),
    re.compile(r'更新至?\s*(\d+)\s*集'),
    re.compile(r'第\s*(\d+)\s*集'),
    re.compile(r'(\d+)\s*集全'),
    re.compile(r'(\d+)\s*集'),
)


def _norm_name(s):
    s = _PUNCT.sub('', str(s or ''))
    s = _SUFFIX_STRIP.sub('', s)
    return s.lower()


def _match_score(a, b):
    x, y = _norm_name(a), _norm_name(b)
    if not x or not y:
        return 0
    if x == y:
        return 3
    xm = _SEASON_TAIL.search(x)
    ym = _SEASON_TAIL.search(y)
    if xm or ym:
        xb = _SEASON_TAIL.sub('', x)
        yb = _SEASON_TAIL.sub('', y)
        if xb == yb:
            return 3
        if xb in yb or yb in xb:
            return 2
    short, long_ = (x, y) if len(x) <= len(y) else (y, x)
    if len(short) <= 3:
        return 3 if short == long_ else 0
    if long_.startswith(short):
        return 2
    return 1 if short in long_ else 0


def _same_name(a, b):
    return _match_score(a, b) > 0


def _is_adult_source(src):
    name = src.get('name', '') or ''
    return ('㊙️' in name) or ('㊙' in name)


# ================== Spider ==================
class Spider(Spider):
    def getName(self):
        return '融合采集'

    def init(self, extend=''):
        self.header = {
            'User-Agent': UA,
            'Accept': 'application/json, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.7',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }
        self.sess = self._build_session()
        self.by_key = {s['key']: s for s in SOURCES}

        self.class_cache = {}
        self.detail_cache = {}
        self.speed_cache = {}
        self._cate_id_cache = {}
        self._resp_cache = {}
        self._resp_lock = threading.Lock()

        self._fail_count = {}
        self._fail_until = {}
        self._fail_lock = threading.Lock()

        self._valid_sources = None
        self._valid_lock = threading.Lock()
        self._valid_event = threading.Event()

        self._disk_dirty = False
        self._disk_save_ts = 0
        self._disk_lock = threading.Lock()

        self._host_speed_cache = {}
        self._host_speed_lock = threading.Lock()

        self._pic_cache = {}
        self._pic_lock = threading.Lock()

        self._agg_filter_stats = {}
        self._agg_filter_probed = False
        self._agg_probe_lock = threading.Lock()

        self._disk_cache = self._load_disk_cache()
        for key, cats in self._disk_cache.get('classes', {}).items():
            if key in self.by_key:
                self.class_cache[key] = cats
        for key, sp in self._disk_cache.get('speeds', {}).items():
            if key in self.by_key:
                self.speed_cache[key] = sp

        now = time.time()
        host_ts = self._disk_cache.get('host_speeds_ts', {}) or {}
        for h, sp in (self._disk_cache.get('host_speeds', {}) or {}).items():
            ts = host_ts.get(h, 0)
            if now - ts < CACHE_HOST_SPEED:
                self._host_speed_cache[h] = sp

        for k, v in (self._disk_cache.get('pics', {}) or {}).items():
            if isinstance(v, str) and v:
                self._pic_cache[k] = v

        stats = self._disk_cache.get('agg_filter_stats') or {}
        stats_ts = self._disk_cache.get('agg_filter_stats_ts', 0)
        if stats and time.time() - stats_ts < AGG_PROBE_TTL:
            self._agg_filter_stats = dict(stats)
            self._agg_filter_probed = True

        cached_valid = self._disk_cache.get('valid_sources')
        cached_ts = self._disk_cache.get('valid_ts', 0)
        need_refresh = True
        if cached_valid:
            valid = [self.by_key[k] for k in cached_valid if k in self.by_key]
            if valid:
                self._valid_sources = valid
                self._valid_event.set()
                if time.time() - cached_ts < 86400:
                    need_refresh = False

        if need_refresh:
            threading.Thread(target=self._validate_all_sources, daemon=True).start()

    def _build_session(self):
        s = requests.Session()
        s.headers.update(self.header)
        s.verify = False
        try:
            from requests.adapters import HTTPAdapter
            adapter = HTTPAdapter(pool_connections=64, pool_maxsize=128,
                                  max_retries=0, pool_block=False)
            s.mount('https://', adapter)
            s.mount('http://', adapter)
        except Exception:
            pass
        return s

    # ============ ★JSON / XML 双格式解析 ============
    def _parse_response(self, r):
        try:
            text = r.text
        except Exception:
            return {}
        if not text:
            return {}
        stripped = text.lstrip()
        if not stripped:
            return {}
        if stripped.startswith(('<?xml', '<rss', '<RSS', '<!DOCTYPE rss')):
            return self._parse_xml_to_dict(text)
        try:
            j = r.json()
            if isinstance(j, dict) and j:
                return j
        except Exception:
            pass
        return self._parse_xml_to_dict(text)

    def _parse_xml_to_dict(self, text):
        if not text:
            return {}
        t = text.strip()
        if not t:
            return {}
        if t.startswith('\ufeff'):
            t = t[1:]

        root = None
        try:
            root = ET.fromstring(t)
        except Exception:
            m = re.search(r'<rss[\s\S]*?</rss>', t)
            if m:
                try:
                    root = ET.fromstring(m.group(0))
                except Exception:
                    return {}
            else:
                return {}

        if root.tag.lower() != 'rss':
            if root.tag.lower() == 'list':
                rss = ET.Element('rss')
                rss.append(root)
                root = rss
            else:
                rss = root.find('rss') or root.find('.//rss')
                if rss is None:
                    return {}
                root = rss

        result = {}
        for k in ('page', 'pagecount', 'pagesize', 'recordcount'):
            v = root.get(k)
            if v is not None:
                try:
                    result[k] = int(v)
                except (ValueError, TypeError):
                    pass

        list_el = root.find('list')
        if list_el is None and root.tag.lower() == 'list':
            list_el = root
        if list_el is None:
            return result

        for k in ('page', 'pagecount', 'pagesize', 'recordcount'):
            v = list_el.get(k)
            if v is not None:
                try:
                    result[k] = int(v)
                except (ValueError, TypeError):
                    pass

        class_el = list_el.find('class') or root.find('class')
        if class_el is not None:
            classes = []
            for ty in class_el.findall('ty'):
                c = {
                    'type_id': (ty.get('id', '') or '').strip(),
                    'type_name': (ty.text or '').strip(),
                }
                pid = ty.get('pid')
                if pid is None:
                    pid = ty.get('parent')
                c['type_pid'] = pid if pid is not None else '0'
                if c['type_id'] and c['type_name']:
                    classes.append(c)
            if classes:
                result['class'] = classes

        videos_el = list_el.findall('video')
        if videos_el:
            videos = []
            field_map = {
                'id': 'vod_id', 'tid': 'type_id', 'name': 'vod_name',
                'type': 'vod_class', 'pic': 'vod_pic', 'lang': 'vod_lang',
                'area': 'vod_area', 'year': 'vod_year', 'state': 'vod_state',
                'note': 'vod_remarks', 'actor': 'vod_actor',
                'director': 'vod_director', 'letter': 'vod_letter',
            }
            for v in videos_el:
                item = {}
                for child in v:
                    tag = child.tag.lower()
                    if tag == 'dl':
                        play_froms, play_urls = [], []
                        dd_items = child.findall('dd')
                        if dd_items:
                            for dd in dd_items:
                                flag = (dd.get('flag') or '').strip() or '线路'
                                url_text = (dd.text or '').strip()
                                if url_text:
                                    play_froms.append(flag)
                                    play_urls.append(url_text)
                        else:
                            url_text = (child.text or '').strip()
                            if url_text:
                                play_froms.append('默认')
                                play_urls.append(url_text)
                        if play_froms:
                            item['vod_play_from'] = '$$$'.join(play_froms)
                            item['vod_play_url'] = '$$$'.join(play_urls)
                    elif tag == 'des':
                        item['vod_content'] = (child.text or '').strip()
                    else:
                        text_val = (child.text or '').strip()
                        mapped = field_map.get(tag)
                        if mapped:
                            item[mapped] = text_val
                        else:
                            item['vod_' + tag] = text_val
                if item.get('vod_name'):
                    if not item.get('vod_id'):
                        vid_attr = v.get('id')
                        if vid_attr:
                            item['vod_id'] = vid_attr
                    videos.append(item)
            if videos:
                result['list'] = videos

        return result

    # ============ 分类响应解析 ============
    _CLASS_KEYS = ('class', 'classes', 'type_list', 'typelist',
                   'types', 'cate_list', 'category', 'categories')
    _ID_KEYS    = ('type_id', 'id', 'tid', 'cid', 'catid')
    _NAME_KEYS  = ('type_name', 'name', 'tname', 'title', 'type', 'catname')
    _PID_KEYS   = ('type_pid', 'pid', 'parent_id', 'parentid', 'parent')

    def _pick(self, d, keys, default=''):
        if not isinstance(d, dict):
            return default
        for k in keys:
            v = d.get(k)
            if v is not None and v != '':
                return v
        return default

    def _extract_class_list(self, data):
        if not isinstance(data, dict):
            return []
        for k in self._CLASS_KEYS:
            v = data.get(k)
            if isinstance(v, list) and v:
                return v
            if isinstance(v, dict) and v:
                return list(v.values())
        for wrapper in ('data', 'result', 'info', 'response', 'body'):
            sub = data.get(wrapper)
            if isinstance(sub, dict):
                for k in self._CLASS_KEYS:
                    v = sub.get(k)
                    if isinstance(v, list) and v:
                        return v
                    if isinstance(v, dict) and v:
                        return list(v.values())
            elif isinstance(sub, list) and sub:
                first = sub[0]
                if isinstance(first, dict) and (
                        any(k in first for k in self._ID_KEYS)
                        or any(k in first for k in self._NAME_KEYS)):
                    return sub
        return []

    # ---------- 源失败记录 ----------
    def _mark_fail(self, key):
        with self._fail_lock:
            n = self._fail_count.get(key, 0) + 1
            self._fail_count[key] = n
            if n >= FAIL_THRESHOLD:
                self._fail_until[key] = time.time() + FAIL_COOLDOWN

    def _mark_ok(self, key):
        with self._fail_lock:
            self._fail_count[key] = 0
            self._fail_until.pop(key, None)

    def _is_disabled(self, key):
        with self._fail_lock:
            until = self._fail_until.get(key, 0)
            if until and until > time.time():
                return True
            if until and until <= time.time():
                self._fail_until.pop(key, None)
                self._fail_count[key] = 0
            return False

    # ---------- 源验证 ----------
    def _validate_all_sources(self):
        def _check(s):
            try:
                api = s['api'].split('?')[0]
                r = self.sess.get(api, params={'ac': 'list', 'pg': 1},
                                  timeout=VALIDATE_TIMEOUT)
                if r.status_code == 200:
                    j = self._parse_response(r)
                    if j.get('list') or j.get('class'):
                        return s['key'], True
                return s['key'], False
            except Exception:
                return s['key'], False

        results = {}
        with ThreadPoolExecutor(max_workers=VALIDATE_MAX_WORKERS) as ex:
            futures = {ex.submit(_check, s): s for s in SOURCES}
            try:
                for fu in as_completed(futures, timeout=VALIDATE_TIMEOUT + 2):
                    try:
                        key, ok = fu.result()
                        results[key] = ok
                    except Exception:
                        pass
            except Exception:
                pass

        valid = [s for s in SOURCES if results.get(s['key'], True)]
        with self._valid_lock:
            self._valid_sources = valid if valid else SOURCES
        self._valid_event.set()
        try:
            self._disk_cache['valid_sources'] = [s['key'] for s in self._valid_sources]
            self._disk_cache['valid_ts'] = time.time()
            self._request_disk_save()
        except Exception:
            pass

    def _get_valid_sources(self, wait=0):
        if self._valid_sources is not None:
            return self._valid_sources
        if wait > 0:
            self._valid_event.wait(timeout=wait)
        with self._valid_lock:
            return self._valid_sources if self._valid_sources is not None else SOURCES

    # ---------- 内存缓存 ----------
    def _cache_get(self, key):
        now = time.time()
        with self._resp_lock:
            item = self._resp_cache.get(key)
            if item is None:
                return None
            exp, val = item
            if exp < now:
                self._resp_cache.pop(key, None)
                return None
            return val

    def _cache_set(self, key, val, ttl):
        with self._resp_lock:
            self._resp_cache[key] = (time.time() + ttl, val)
            if len(self._resp_cache) > RESP_CACHE_MAX:
                now = time.time()
                for k in [k for k, v in list(self._resp_cache.items()) if v[0] < now]:
                    self._resp_cache.pop(k, None)

    # ---------- 磁盘缓存 ----------
    def _disk_cache_path(self):
        for p in ('/storage/emulated/0/cc_cache.json', '/data/data/.../cc_cache.json'):
            try:
                d = os.path.dirname(p)
                if os.path.isdir(d) and os.access(d, os.W_OK):
                    return p
            except Exception:
                continue
        return os.path.join(tempfile.gettempdir(), 'cc_cache.json')

    def _load_disk_cache(self):
        try:
            p = self._disk_cache_path()
            if os.path.exists(p):
                with open(p, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _request_disk_save(self):
        with self._disk_lock:
            self._disk_dirty = True
            now = time.time()
            if now - self._disk_save_ts < DISK_SAVE_DEBOUNCE:
                return
            self._disk_save_ts = now
        threading.Thread(target=self._do_disk_save, daemon=True).start()

    def _do_disk_save(self):
        try:
            time.sleep(0.5)
            with self._disk_lock:
                if not self._disk_dirty:
                    return
                self._disk_dirty = False
            now = time.time()
            cls_kept = {}
            for k, v in (self.class_cache or {}).items():
                ts = self._disk_cache.get('classes_ts', {}).get(k)
                if not ts or now - ts < 86400:
                    cls_kept[k] = v
            spd_kept = {}
            for k, sp in (self.speed_cache or {}).items():
                ts = self._disk_cache.get('speeds_ts', {}).get(k)
                if ts and now - ts < 3600:
                    spd_kept[k] = sp

            hspd_kept = {}
            hspd_ts = {}
            with self._host_speed_lock:
                for h, sp in self._host_speed_cache.items():
                    hspd_kept[h] = sp
                    hspd_ts[h] = now

            pic_kept = {}
            with self._pic_lock:
                items = list(self._pic_cache.items())
                if len(items) > PIC_CACHE_MAX:
                    items = items[-PIC_CACHE_MAX:]
                for k, v in items:
                    pic_kept[k] = v

            data = dict(self._disk_cache)
            data['classes'] = cls_kept
            data['speeds'] = spd_kept
            data['host_speeds'] = hspd_kept
            data['host_speeds_ts'] = hspd_ts
            data['pics'] = pic_kept
            data['classes_ts'] = self._disk_cache.get('classes_ts', {})
            data['speeds_ts'] = self._disk_cache.get('speeds_ts', {})
            data['classes_ts'].update({k: now for k in self.class_cache})
            data['speeds_ts'].update({k: now for k in self.speed_cache})
            with open(self._disk_cache_path(), 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    # ---------- 源排序 ----------
    def _speed_key(self, s):
        if self._is_disabled(s['key']):
            return (2, 9999)
        sp = self.speed_cache.get(s['key'])
        if sp is not None:
            return (0, sp)
        return (1, 999)

    def sorted_sources(self):
        valid = self._get_valid_sources(wait=0)
        return sorted(valid, key=lambda s: self._speed_key(s))

    # ---------- 网络 ----------
    def _get(self, source, timeout=6, retry=True, cache=True, ttl=None,
             ignore_disabled=False, **params):
        key = source['key']
        if not ignore_disabled and self._is_disabled(key):
            return {}

        cache_key = None
        if cache:
            try:
                key_parts = (key,) + tuple(sorted((k, str(v)) for k, v in params.items()))
                cache_key = '|'.join(str(p) for p in key_parts)
                cached = self._cache_get(cache_key)
                if cached is not None:
                    return cached
            except Exception:
                cache_key = None

        api_base = source['api'].split('?')[0]

        try:
            r = self.sess.get(api_base, params=params, timeout=timeout)
            if r.status_code == 200:
                j = self._parse_response(r)
                if isinstance(j, dict) and j:
                    self._mark_ok(key)
                    if cache and cache_key:
                        use_ttl = ttl or (CACHE_HOME if j.get('list') else 30)
                        self._cache_set(cache_key, j, use_ttl)
                    return j
        except Exception:
            pass

        if retry:
            try:
                params2 = dict(params)
                params2['at'] = 'xml'
                r2 = self.sess.get(api_base, params=params2, timeout=timeout)
                if r2.status_code == 200:
                    j2 = self._parse_xml_to_dict(r2.text)
                    if isinstance(j2, dict) and j2:
                        self._mark_ok(key)
                        if cache and cache_key:
                            use_ttl = ttl or (CACHE_HOME if j2.get('list') else 30)
                            self._cache_set(cache_key, j2, use_ttl)
                        return j2
            except Exception:
                pass

        self._mark_fail(key)
        return {}

    # ---------- vod_id 解析 ----------
    def _parse_vid(self, vid):
        if not vid:
            return '', ''
        if vid.startswith('agg|'):
            parts = vid.split('|', 2)
            if len(parts) == 3:
                return parts[1], parts[2]
            return '', ''
        if '|' in vid:
            return tuple(vid.split('|', 1))
        return '', ''

    # ---------- 图片补全 ----------
    def _fix_pic_url(self, pic, src_key=''):
        if not pic or not isinstance(pic, str):
            return ''
        pic = pic.strip()
        if not pic:
            return ''
        if pic.startswith('//'):
            return 'https:' + pic
        if pic.startswith(('http://', 'https://')):
            return pic
        src = self.by_key.get(src_key)
        if src:
            try:
                p = urlparse(src['api'])
                base = f"{p.scheme}://{p.netloc}"
                return base + (pic if pic.startswith('/') else '/' + pic)
            except Exception:
                pass
        return pic

    # ---------- 列表格式化 ----------
    def _fmt(self, v, key, show_source=False):
        remarks = v.get('vod_remarks', '')
        if show_source:
            source_name = self.by_key.get(key, {}).get('name', '')
            remarks = f"{source_name} {remarks}".strip() if remarks else source_name

        vid_str = str(v.get('vod_id', ''))
        pic = self._fix_pic_url(v.get('vod_pic', ''), key)
        if not pic:
            with self._pic_lock:
                pic = self._pic_cache.get(f'{key}|{vid_str}', '')

        return {
            'vod_id': key + '|' + vid_str,
            'vod_name': v.get('vod_name', ''),
            'vod_pic': pic,
            'vod_remarks': remarks,
            'vod_actor': v.get('vod_actor', ''),
            'vod_year': v.get('vod_year', ''),
        }

    def _extract_episode_count(self, v):
        pu = str(v.get('vod_play_url', '') or '')
        if pu:
            cnt = 0
            for group in pu.split('$$$'):
                for ep in group.split('#'):
                    if ep and '$' in ep:
                        cnt += 1
            if cnt > 0:
                return cnt
        remarks = str(v.get('vod_remarks', '') or '')
        if not remarks:
            return 0
        for pat in _EP_PATTERNS:
            m = pat.search(remarks)
            if m:
                try:
                    n = int(m.group(1))
                    if n > 0:
                        return n
                except Exception:
                    pass
        return 0

    def _fmt_agg(self, v, key, src_count=1):
        item = self._fmt(v, key, show_source=False)
        src_name = self.by_key.get(key, {}).get('name', '')
        line_count = max(1, int(src_count or 1))
        ep_count = self._extract_episode_count(v)

        parts = [f'{line_count}线']
        if src_name:
            parts.append(src_name)
        if ep_count > 0:
            parts.append(f'{ep_count}集')

        item['vod_remarks'] = '-'.join(parts)
        return item

    # ---------- 批量补图 ----------
    def _batch_enrich_pics(self, items, timeout=ENRICH_TIMEOUT,
                            max_wait=ENRICH_FAST_WAIT, limit=None):
        if not items:
            return
        if limit is not None:
            items = items[:limit]
        need_pic = [it for it in items if not it.get('vod_pic')]
        if not need_pic:
            return

        groups = {}
        for item in need_pic:
            src_key, real_id = self._parse_vid(item.get('vod_id', ''))
            if src_key and real_id:
                groups.setdefault(src_key, []).append((item, real_id))
        if not groups:
            return

        def _fetch_one(src_key, pairs):
            src = self.by_key.get(src_key)
            if not src:
                return
            real_ids = [p[1] for p in pairs]
            for i in range(0, len(real_ids), 50):
                batch = real_ids[i:i + 50]
                ids_str = ','.join(batch)
                if not ids_str:
                    continue
                try:
                    j = self._get(src, ac='detail', ids=ids_str, timeout=timeout,
                                  retry=False, ttl=CACHE_DETAIL)
                    if not j or not j.get('list'):
                        continue
                    pic_map = {str(v.get('vod_id', '')): v.get('vod_pic', '')
                               for v in j['list']}
                    for item, rid in pairs:
                        if rid in pic_map and pic_map[rid] and not item.get('vod_pic'):
                            pic_url = self._fix_pic_url(pic_map[rid], src_key)
                            item['vod_pic'] = pic_url
                            with self._pic_lock:
                                self._pic_cache[f'{src_key}|{rid}'] = pic_url
                except Exception:
                    pass

        with ThreadPoolExecutor(max_workers=min(len(groups), 6)) as ex:
            futures = [ex.submit(_fetch_one, k, pairs) for k, pairs in groups.items()]
            try:
                for f in as_completed(futures, timeout=max_wait):
                    try:
                        f.result(timeout=0.1)
                    except Exception:
                        pass
            except Exception:
                pass

        self._request_disk_save()

    def _enrich_pics_fast_then_bg(self, items, limit=None):
        if not items:
            return
        snapshot = list(items) if limit is None else list(items[:limit])
        try:
            self._batch_enrich_pics(snapshot, max_wait=ENRICH_FAST_WAIT, limit=None)
        except Exception:
            pass
        if any(not it.get('vod_pic') for it in snapshot):
            def bg():
                try:
                    self._batch_enrich_pics(snapshot, max_wait=ENRICH_BG_WAIT, limit=None)
                except Exception:
                    pass
            threading.Thread(target=bg, daemon=True).start()

    # ============ ★线路实测速度 ============
    def _first_ep_url(self, play_url_group):
        first = (play_url_group or '').split('#')[0]
        if '$' in first:
            first = first.split('$', 1)[1]
        return self._norm_play_url(first)

    def _speed_test_url(self, url):
        if not url:
            return 999
        try:
            host = urlparse(url).netloc
        except Exception:
            return 999
        if not host:
            return 999

        with self._host_speed_lock:
            if host in self._host_speed_cache:
                return self._host_speed_cache[host]

        try:
            t0 = time.time()
            try:
                r = self.sess.head(url, timeout=HOST_SPEED_TIMEOUT,
                                   allow_redirects=True)
                ok = r.status_code < 500
                r.close()
            except Exception:
                ok = False

            if not ok:
                try:
                    r = self.sess.get(url, timeout=HOST_SPEED_TIMEOUT,
                                      allow_redirects=True, stream=True)
                    ok = r.status_code < 500
                    r.close()
                except Exception:
                    ok = False

            cost = time.time() - t0
            sp = cost if ok else 999
        except Exception:
            sp = 999

        with self._host_speed_lock:
            self._host_speed_cache[host] = sp
        return sp

    def _test_line_speeds(self, play_urls):
        if not play_urls:
            return
        unknown = []
        seen_host = set()
        for pu in play_urls:
            u = self._first_ep_url(pu)
            if not u:
                continue
            try:
                host = urlparse(u).netloc
            except Exception:
                continue
            if not host:
                continue
            with self._host_speed_lock:
                if host in self._host_speed_cache:
                    continue
            if host in seen_host:
                continue
            seen_host.add(host)
            unknown.append(u)

        if not unknown:
            return

        with ThreadPoolExecutor(max_workers=min(len(unknown), HOST_SPEED_WORKERS)) as ex:
            futures = [ex.submit(self._speed_test_url, u) for u in unknown]
            try:
                for _ in as_completed(futures, timeout=HOST_SPEED_TOTAL_WAIT):
                    pass
            except Exception:
                pass
        self._request_disk_save()

    def _line_speed(self, pu):
        u = self._first_ep_url(pu)
        if not u:
            return 999
        try:
            host = urlparse(u).netloc
        except Exception:
            return 999
        with self._host_speed_lock:
            return self._host_speed_cache.get(host, 999)

    # ============ 分类获取 ============
    def _get_categories(self, source):
        key = source['key']
        if key in self.class_cache and self.class_cache[key]:
            return self.class_cache[key]

        classes = []
        for params in (
            {'ac': 'list'},
            {'ac': 'detail', 'pg': 1},
        ):
            try:
                d = self._get(source, timeout=CAT_TIMEOUT, retry=False,
                              ttl=CACHE_CLASS, **params)
                classes = self._extract_class_list(d)
                if classes:
                    break
            except Exception:
                continue

        cats = []
        seen_tid = set()
        for c in classes:
            if not isinstance(c, dict):
                continue
            type_id   = str(self._pick(c, self._ID_KEYS, '')   or '').strip()
            type_name = str(self._pick(c, self._NAME_KEYS, '') or '').strip()
            type_pid  = str(self._pick(c, self._PID_KEYS, '0') or '0').strip()
            if not type_id or not type_name:
                continue
            if type_id in seen_tid:
                continue
            seen_tid.add(type_id)
            cats.append({'v': type_id, 'n': type_name, 'pid': type_pid})

        if cats:
            self.class_cache[key] = cats
            self._request_disk_save()
        return cats

    def _build_filter_values(self, cats):
        if not cats:
            return [{'n': '全部', 'v': ''}]
        values = [{'n': '全部(最新)', 'v': ''}]
        by_pid = {}
        for c in cats:
            pid = str(c.get('pid', '0') or '0')
            by_pid.setdefault(pid, []).append(c)
        seen = {''}

        def _walk(pid, depth=0):
            for c in by_pid.get(pid, []):
                tid = str(c.get('v', '') or '')
                name = str(c.get('n', '') or '')
                if not tid or not name or tid in seen:
                    continue
                seen.add(tid)
                prefix = '　' * depth
                values.append({'n': prefix + name, 'v': tid})
                if depth < 2 and tid in by_pid:
                    _walk(tid, depth + 1)

        _walk('0')
        if len(values) == 1:
            _walk(0)
        if len(values) == 1:
            for c in cats:
                tid = str(c.get('v', '') or '')
                name = str(c.get('n', '') or '')
                if tid and name and tid not in seen:
                    seen.add(tid)
                    values.append({'n': name, 'v': tid})
        return values

    # ============ ★聚合筛选器 ============
    def _build_agg_filters(self):
        def _filter_options(opts, prefix):
            out = []
            for v in opts:
                if v == '全部':
                    out.append({'n': v, 'v': v})
                else:
                    if self._agg_filter_stats.get(prefix + v, True):
                        out.append({'n': v, 'v': v})
            return out

        return [
            {'key': 'aggCate', 'name': '类型',
             'value': _filter_options(AGG_FILTERS['cate'], 'cate:')},
            {'key': 'aggArea', 'name': '地区',
             'value': _filter_options(AGG_FILTERS['area'], 'area:')},
            {'key': 'aggYear', 'name': '年份',
             'value': _filter_options(AGG_FILTERS['year'], 'year:')},
            {'key': 'aggSort', 'name': '排序',
             'value': [{'n': v, 'v': v} for v in AGG_FILTERS['sort']]},
        ]

    def _probe_agg_filters(self):
        if not AGG_PROBE_FILTERS:
            return
        if self._agg_filter_probed:
            return
        with self._agg_probe_lock:
            if self._agg_filter_probed:
                return

            sources = sorted(SOURCES, key=lambda s: self._speed_key(s))[:AGG_PROBE_SOURCES]
            if not sources:
                self._agg_filter_probed = True
                return

            def _probe_one(kind, val):
                if val == '全部':
                    return f'{kind}:{val}', True

                any_success = False
                for s in sources:
                    try:
                        if kind == 'cate':
                            tids = self._find_type_ids_for_category(s, val)
                            if not tids:
                                continue
                            d = self._get(s, retry=False, timeout=AGG_PROBE_TIMEOUT,
                                          ignore_disabled=True,
                                          ac='list', pg=1, t=tids[0])
                        elif kind == 'area':
                            d = self._get(s, retry=False, timeout=AGG_PROBE_TIMEOUT,
                                          ignore_disabled=True,
                                          ac='list', pg=1, area=val)
                        else:
                            d = self._get(s, retry=False, timeout=AGG_PROBE_TIMEOUT,
                                          ignore_disabled=True,
                                          ac='list', pg=1, year=val)

                        if d is not None and isinstance(d, dict) and 'list' in d:
                            any_success = True
                            if d.get('list'):
                                if kind == 'area':
                                    if any(self._match_area(v, val) for v in d['list']):
                                        return f'{kind}:{val}', True
                                elif kind == 'year':
                                    if any(self._match_year(v, val) for v in d['list']):
                                        return f'{kind}:{val}', True
                                else:
                                    return f'{kind}:{val}', True
                    except Exception:
                        continue

                if not any_success:
                    return f'{kind}:{val}', True
                return f'{kind}:{val}', False

            tasks = []
            for c in AGG_FILTERS['cate']:
                tasks.append(('cate', c))
            for a in AGG_FILTERS['area']:
                tasks.append(('area', a))
            for y in AGG_FILTERS['year']:
                tasks.append(('year', y))

            results = {}
            with ThreadPoolExecutor(max_workers=AGG_PROBE_WORKERS) as ex:
                futures = {ex.submit(_probe_one, k, v): (k, v) for k, v in tasks}
                try:
                    for f in as_completed(futures, timeout=AGG_PROBE_TOTAL_WAIT):
                        try:
                            key, ok = f.result()
                            results[key] = ok
                        except Exception:
                            pass
                except Exception:
                    pass

            for k, v in results.items():
                if v is True:
                    self._agg_filter_stats[k] = True
                else:
                    if self._agg_filter_stats.get(k) is not True:
                        self._agg_filter_stats[k] = False

            for k, v in tasks:
                key = f'{k}:{v}'
                if key not in self._agg_filter_stats:
                    self._agg_filter_stats[key] = True

            self._agg_filter_probed = True

            try:
                self._disk_cache['agg_filter_stats'] = self._agg_filter_stats
                self._disk_cache['agg_filter_stats_ts'] = time.time()
                self._request_disk_save()
            except Exception:
                pass

    def _find_type_ids_for_category(self, src, cate_name):
        if not cate_name or cate_name == '全部':
            return []

        ck = (src['key'], cate_name)
        if ck in self._cate_id_cache:
            return self._cate_id_cache[ck]

        cats = self._get_categories(src)
        if not cats:
            self._cate_id_cache[ck] = []
            return []

        keywords = CATEGORY_KEYWORDS.get(cate_name, [cate_name])

        for c in cats:
            name = (c.get('n') or '').strip()
            pid = str(c.get('pid') or '0')
            if pid == '0' and name in keywords:
                result = [c['v']]
                self._cate_id_cache[ck] = result
                return result

        for c in cats:
            name = (c.get('n') or '').strip()
            pid = str(c.get('pid') or '0')
            if pid == '0' and any(kw in name or name in kw for kw in keywords):
                result = [c['v']]
                self._cate_id_cache[ck] = result
                return result

        matched = []
        for c in cats:
            name = (c.get('n') or '').strip()
            if any(kw in name for kw in keywords):
                matched.append(c['v'])
                if len(matched) >= AGG_MAX_TYPE_IDS:
                    break

        self._cate_id_cache[ck] = matched
        return matched

    def _match_area(self, v, agg_area):
        if not agg_area or agg_area == '全部':
            return True
        area = (v.get('vod_area') or '').strip()
        if not area:
            return True
        if agg_area == '其他':
            common = ['大陆', '香港', '台湾', '美国', '日本', '韩国',
                      '泰国', '英国', '法国', '德国', '印度']
            return not any(c in area for c in common)
        return agg_area in area or area in agg_area

    def _match_year(self, v, agg_year):
        if not agg_year or agg_year == '全部':
            return True
        year = str(v.get('vod_year') or '').strip()
        if not year:
            return True
        return year.startswith(agg_year)

    # ---------- 首页 ----------
    def homeContent(self, filter):
        valid_sources = self._get_valid_sources(wait=0)
        valid_keys = {s['key'] for s in valid_sources}
        display_sources = [s for s in SOURCES if s['key'] in valid_keys]

        classes = [{'type_id': AGG_TAG_ID, 'type_name': AGG_TAG_NAME}]
        classes += [{'type_id': s['key'], 'type_name': s['name']} for s in display_sources]

        filters = {}
        filters[AGG_TAG_ID] = self._build_agg_filters()

        missing_sources = []
        for s in display_sources:
            if s['key'] in self.class_cache and self.class_cache[s['key']]:
                cats = self.class_cache[s['key']]
                filters[s['key']] = [{
                    'key': 'cateId',
                    'name': '分类',
                    'value': self._build_filter_values(cats),
                }]
            else:
                filters[s['key']] = [{
                    'key': 'cateId',
                    'name': '分类',
                    'value': [{'v': '', 'n': '全部'}]
                }]
                missing_sources.append(s)

        if missing_sources:
            threading.Thread(target=self._bg_load_classes,
                             args=(missing_sources,), daemon=True).start()

        recommend_sources = [s for s in valid_sources if not _is_adult_source(s)]
        if not recommend_sources:
            recommend_sources = valid_sources

        speed_sources = sorted(recommend_sources, key=lambda s: self._speed_key(s))
        items = []
        seen = set()
        target_sources = speed_sources[:FIRST_LOAD_SOURCES]

        with ThreadPoolExecutor(max_workers=HOME_LIST_WORKERS) as executor:
            futures = {executor.submit(self._get, s, timeout=3, retry=False,
                                       ac='list', pg=1, ttl=CACHE_HOME): s
                       for s in target_sources}
            try:
                for future in as_completed(futures, timeout=3):
                    s = futures[future]
                    try:
                        data = future.result()
                        if data and data.get('list'):
                            for v in data.get('list', []):
                                item = self._fmt(v, s['key'])
                                if item['vod_id'] in seen:
                                    continue
                                seen.add(item['vod_id'])
                                items.append(item)
                                if len(items) >= 20:
                                    break
                    except Exception:
                        continue
                    if len(items) >= 20:
                        break
            except Exception:
                pass

        items = items[:20]
        self._enrich_pics_fast_then_bg(items)
        self._background_speed_test()

        return {'class': classes, 'filters': filters, 'list': items}

    def _bg_load_classes(self, sources):
        try:
            with ThreadPoolExecutor(max_workers=min(12, len(sources))) as ex:
                futures = {ex.submit(self._get_categories, s): s for s in sources}
                try:
                    for fu in as_completed(futures, timeout=6):
                        try:
                            fu.result()
                        except Exception:
                            pass
                except Exception:
                    pass
            self._request_disk_save()
        except Exception:
            pass

    def _background_speed_test(self):
        def worker():
            try:
                sources = self._get_valid_sources(wait=1.0)
                with ThreadPoolExecutor(max_workers=SPEED_WORKERS) as executor:
                    futures = {executor.submit(self._speed_one, s): s for s in sources}
                    try:
                        for future in as_completed(futures, timeout=SPEED_TIMEOUT + 1):
                            s = futures[future]
                            try:
                                sp = future.result(timeout=1)
                                if sp is not None:
                                    self.speed_cache[s['key']] = sp
                            except Exception:
                                continue
                    except Exception:
                        pass
                self._request_disk_save()
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _speed_one(self, s):
        try:
            api = s['api'].split('?')[0]
            t0 = time.time()
            r = self.sess.head(api, timeout=SPEED_TIMEOUT, allow_redirects=True)
            return (time.time() - t0) if r.status_code < 500 else None
        except Exception:
            return None

    # ============================================================
    # ★聚合资源分类页
    # ============================================================
    def _category_aggregate(self, pg, extend=None):
        page = int(pg) if str(pg).isdigit() else 1
        if page < 1:
            page = 1
        extend = extend or {}

        if AGG_PROBE_FILTERS and not self._agg_filter_probed:
            threading.Thread(target=self._probe_agg_filters, daemon=True).start()

        agg_cate = (extend.get('aggCate') or '全部').strip()
        agg_area = (extend.get('aggArea') or '全部').strip()
        agg_year = (extend.get('aggYear') or '全部').strip()
        agg_sort = (extend.get('aggSort') or '默认').strip()

        by_map = {'最新': 'time', '最热': 'hits'}
        sort_param = by_map.get(agg_sort, '')

        empty_result = {
            'list': [], 'page': page, 'pagecount': 1,
            'limit': AGG_PER_PAGE, 'total': 0,
            'filters': {AGG_TAG_ID: self._build_agg_filters()},
        }

        all_sources = list(SOURCES)
        all_sources.sort(key=lambda s: self._speed_key(s))

        raw_items = []
        pagecounts = []
        lock = threading.Lock()

        def _take_all(lst):
            return lst if AGG_PER_SOURCE_LIMIT <= 0 else lst[:AGG_PER_SOURCE_LIMIT]

        def _fetch_one(s, tid):
            try:
                params = {'ac': 'list', 'pg': page}
                if tid:
                    params['t'] = tid
                if sort_param:
                    params['by'] = sort_param
                if agg_year and agg_year != '全部':
                    params['year'] = agg_year
                if agg_area and agg_area != '全部':
                    params['area'] = agg_area

                d = self._get(s, retry=False, timeout=AGG_FETCH_TIMEOUT,
                              ignore_disabled=True, **params)
                if d and d.get('list'):
                    with lock:
                        for v in _take_all(d['list']):
                            if v.get('vod_name'):
                                raw_items.append((s['key'], v))
                        pc = d.get('pagecount', 0)
                        if pc:
                            try:
                                pagecounts.append(int(pc))
                            except Exception:
                                pass
            except Exception:
                pass

        def _prepare(s):
            try:
                type_ids = self._find_type_ids_for_category(s, agg_cate)
                if agg_cate and agg_cate != '全部':
                    if not type_ids:
                        if AGG_STRICT_CATE:
                            return []
                        return ['']
                    return type_ids[:AGG_MAX_TYPE_IDS]
                return ['']
            except Exception:
                return ['']

        plans = []
        done_keys = set()
        with ThreadPoolExecutor(max_workers=min(len(all_sources), AGG_CONCURRENT)) as ex:
            futures = {ex.submit(_prepare, s): s for s in all_sources}
            try:
                for f in as_completed(futures, timeout=AGG_PREPARE_WAIT):
                    s = futures[f]
                    try:
                        tids = f.result()
                    except Exception:
                        tids = ['']
                    plans.append((s, tids))
                    done_keys.add(s['key'])
            except Exception:
                pass

        for s in all_sources:
            if s['key'] not in done_keys:
                plans.append((s, ['']))

        tasks = []
        for s, tids in plans:
            for tid in tids:
                tasks.append((s, tid))

        if not tasks:
            return empty_result

        with ThreadPoolExecutor(max_workers=AGG_CONCURRENT) as ex:
            futures = [ex.submit(_fetch_one, s, tid) for s, tid in tasks]
            try:
                for _ in as_completed(futures, timeout=AGG_TOTAL_WAIT):
                    pass
            except Exception:
                pass

        real_pagecount = 1
        if pagecounts:
            real_pagecount = min(max(pagecounts), AGG_MAX_PAGECOUNT)
        real_pagecount = max(real_pagecount, page)

        seen = set()
        deduped = []
        for k, v in raw_items:
            dk = (k, str(v.get('vod_id', '')))
            if dk in seen:
                continue
            seen.add(dk)
            deduped.append((k, v))
        raw_items = deduped

        if agg_area and agg_area != '全部':
            raw_items = [(k, v) for k, v in raw_items
                         if self._match_area(v, agg_area)]
        if agg_year and agg_year != '全部':
            raw_items = [(k, v) for k, v in raw_items
                         if self._match_year(v, agg_year)]

        active = []
        if agg_cate and agg_cate != '全部':
            active.append(('cate', agg_cate))
        if agg_area and agg_area != '全部':
            active.append(('area', agg_area))
        if agg_year and agg_year != '全部':
            active.append(('year', agg_year))
        if len(active) == 1 and raw_items:
            kind, val = active[0]
            key = f'{kind}:{val}'
            if self._agg_filter_stats.get(key) is False:
                self._agg_filter_stats[key] = True
                try:
                    self._disk_cache['agg_filter_stats'] = self._agg_filter_stats
                    self._disk_cache['agg_filter_stats_ts'] = time.time()
                    self._request_disk_save()
                except Exception:
                    pass

        if not raw_items:
            empty_result['pagecount'] = real_pagecount
            return empty_result

        buckets = self._merge_search_results(raw_items)
        buckets.sort(key=lambda b: (-len(b['entries']), b['name']))

        items = []
        for b in buckets:
            entries = b['entries']

            def _entry_rank(e):
                src_key, v = e
                has_pic = 0 if v.get('vod_pic') else 1
                sp = self.speed_cache.get(src_key, 9)
                return (has_pic, sp)

            entries.sort(key=_entry_rank)
            best_src_key, best_v = entries[0]
            item = self._fmt_agg(best_v, best_src_key, src_count=len(entries))
            item['vod_id'] = 'agg|' + item['vod_id']
            items.append(item)

        result_items = items[:AGG_PER_PAGE]
        self._enrich_pics_fast_then_bg(result_items, limit=ENRICH_AGG_LIMIT)

        return {
            'list': result_items,
            'page': page,
            'pagecount': real_pagecount,
            'limit': AGG_PER_PAGE,
            'total': len(items),
            'filters': {AGG_TAG_ID: self._build_agg_filters()},
        }

    # ---------- 分类内容 ----------
    def categoryContent(self, tid, pg, filter, extend):
        if tid == AGG_TAG_ID:
            return self._category_aggregate(pg, extend)

        page = int(pg) if str(pg).isdigit() else 1
        site_key = tid
        cate_id = ''

        if extend:
            if isinstance(extend, dict):
                cate_id = (extend.get('cateId') or extend.get('category')
                           or extend.get('t') or '')
            elif isinstance(extend, str):
                cate_id = extend

        src = self.by_key.get(site_key)
        if not src:
            return {'list': []}

        cats = self._get_categories(src)

        params = {'ac': 'list', 'pg': page}
        if cate_id:
            params['t'] = cate_id

        d = self._get(src, ttl=CACHE_CAT, timeout=5, retry=False, **params)
        items = [self._fmt(v, site_key) for v in d.get('list', [])]
        self._enrich_pics_fast_then_bg(items, limit=ENRICH_PAGE_LIMIT)

        return {
            'list': items,
            'page': page,
            'pagecount': int(d.get('pagecount', 1) or 1),
            'limit': 30,
            'total': int(d.get('total', 0) or 0),
            'filters': {
                'cateId': [{
                    'key': 'cateId',
                    'name': '分类',
                    'value': (self._build_filter_values(cats)
                              if cats else [{'v': '', 'n': '全部'}]),
                }]
            }
        }

    # ============================================================
    # 聚合搜索
    # ============================================================
    def _search_one_source(self, s, key):
        try:
            d = self._get(s, retry=False, timeout=SEARCH_TIMEOUT,
                          ac='list', wd=key, ttl=CACHE_SEARCH)
            if not d or not d.get('list'):
                d = self._get(s, retry=False, timeout=SEARCH_TIMEOUT,
                              ac='detail', wd=key, ttl=CACHE_SEARCH)
            if not d or not d.get('list'):
                return s['key'], []
            out = []
            for v in d.get('list', [])[:SEARCH_PER_SOURCE]:
                name = v.get('vod_name', '') or ''
                if name:
                    out.append(v)
            return s['key'], out
        except Exception:
            return s['key'], []

    def _merge_search_results(self, raw_items):
        buckets = []
        by_prefix = {}
        for src_key, v in raw_items:
            vname = v.get('vod_name', '') or ''
            if not vname:
                continue
            vnorm = _norm_name(vname)
            if not vnorm:
                continue
            prefix = vnorm[:2] if len(vnorm) >= 2 else vnorm
            hit = None
            for b in by_prefix.get(prefix, ()):
                if b['norm'] == vnorm or _match_score(b['name'], vname) >= 2:
                    hit = b
                    break
            if hit is not None:
                hit['entries'].append((src_key, v))
                if len(vnorm) > len(hit['norm']):
                    hit['norm'] = vnorm
            else:
                nb = {
                    'name': vname,
                    'norm': vnorm,
                    'entries': [(src_key, v)],
                }
                buckets.append(nb)
                by_prefix.setdefault(prefix, []).append(nb)
        return buckets

    def searchContent(self, key, quick, pg='1'):
        keyword = (key or '').strip()
        if not keyword:
            return {'list': []}

        cache_key = 'search|' + keyword + '|' + str(pg)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        all_sources = self.sorted_sources()
        if not all_sources:
            return {'list': []}

        raw_items = []
        lock = threading.Lock()

        def _run(s):
            src_key, arr = self._search_one_source(s, keyword)
            if arr:
                with lock:
                    for v in arr:
                        raw_items.append((src_key, v))

        with ThreadPoolExecutor(max_workers=SEARCH_WORKERS) as ex:
            futures = [ex.submit(_run, s) for s in all_sources]
            try:
                for _ in as_completed(futures, timeout=SEARCH_TOTAL_TIMEOUT):
                    pass
            except Exception:
                pass

        if not raw_items:
            out = {'list': []}
            self._cache_set(cache_key, out, CACHE_SEARCH)
            return out

        buckets = self._merge_search_results(raw_items)

        def rank(entry):
            src_key, v = entry
            has_pic = 0 if v.get('vod_pic') else 1
            try:
                score = float(v.get('vod_score', 0) or 0)
            except Exception:
                score = 0
            remarks = v.get('vod_remarks', '') or ''
            bonus = 0 if any(w in remarks for w in ('完结', 'HD', '正片')) else 1
            sp = self.speed_cache.get(src_key, 9)
            return (has_pic, bonus, -score, sp)

        result_list = []
        for b in buckets:
            entries = b['entries']
            entries.sort(key=rank)
            best_src_key, best_v = entries[0]
            item = self._fmt_agg(best_v, best_src_key, src_count=len(entries))
            item['vod_id'] = 'agg|' + item['vod_id']
            result_list.append(item)

        def _line_count(item):
            m = re.match(r'(\d+)线', item.get('vod_remarks', '') or '')
            return int(m.group(1)) if m else 0

        result_list.sort(key=lambda x: (-_line_count(x), x.get('vod_name', '')))

        top_items = result_list[:SEARCH_RESULT_LIMIT]
        self._enrich_pics_fast_then_bg(top_items, limit=ENRICH_SEARCH_LIMIT)

        out = {'list': top_items}
        self._cache_set(cache_key, out, CACHE_SEARCH)
        return out

    # ---------- URL 规范化 ----------
    def _norm_play_url(self, url):
        if not url or not isinstance(url, str):
            return ''
        u = url.strip()
        u = u.replace('\\/', '/')
        u = u.replace('&amp;', '&').replace('&#38;', '&')
        if u.startswith('//'):
            u = 'https:' + u
        if not u.startswith(('http://', 'https://')):
            return ''
        return u

    def _source_referer(self, src):
        try:
            p = urlparse(src['api'])
            return f"{p.scheme}://{p.netloc}/"
        except Exception:
            return ''

    # ============================================================
    # 融合详情（★采集全部资源站所有线路，不设上限）
    # ============================================================
    def detailContent(self, ids):
        if isinstance(ids, list):
            ids = ids[0]
        if not ids:
            return {'list': []}

        is_agg = ids.startswith('agg|')
        if is_agg:
            parts = ids.split('|', 2)
            if len(parts) != 3:
                return {'list': []}
            _, key, vid = parts
        else:
            if '|' not in ids:
                return {'list': []}
            key, vid = ids.split('|', 1)

        src = self.by_key.get(key)
        if not src:
            return {'list': []}

        cache_key = ('agg:' if is_agg else '') + f'{key}|{vid}'
        if cache_key in self.detail_cache:
            return self.detail_cache[cache_key]

        d = self._get(src, ac='detail', ids=vid, ttl=CACHE_DETAIL, timeout=6, retry=False)
        if not d.get('list'):
            return {'list': []}

        vod = d['list'][0]
        name = vod.get('vod_name', '') or ''
        main_pic = self._fix_pic_url(vod.get('vod_pic', ''), key)

        play_froms, play_urls = [], []
        self._collect_lines(src, vod, play_froms, play_urls)

        pic_holder = [main_pic]

        if is_agg:
            others = [s for s in self.sorted_sources() if s['key'] != key]

            if others:
                agg_lock = threading.Lock()

                def _agg_one(s):
                    try:
                        v2 = self._fetch_matches(s, name, timeout=DETAIL_AGG_TIMEOUT)
                        if not v2:
                            return
                        if not pic_holder[0]:
                            cand = self._fix_pic_url(v2.get('vod_pic', ''), s['key'])
                            if cand:
                                with agg_lock:
                                    if not pic_holder[0]:
                                        pic_holder[0] = cand
                        f2, u2 = [], []
                        self._collect_lines(s, v2, f2, u2)
                        if not u2:
                            return
                        with agg_lock:
                            play_froms.extend(f2)
                            play_urls.extend(u2)
                    except Exception:
                        pass

                total_wait = (DETAIL_AGG_TIMEOUT + DETAIL_AGG_WAIT_EXTRA
                              + len(others) * 0.05)
                with ThreadPoolExecutor(
                        max_workers=min(len(others), DETAIL_AGG_WORKERS)) as ex:
                    futures = [ex.submit(_agg_one, s) for s in others]
                    try:
                        for _ in as_completed(futures, timeout=total_wait):
                            pass
                    except Exception:
                        pass

        # ★仅按线路名去重（不按首集URL），保证全部线路都加载
        play_froms, play_urls = self._deduplicate_playlists(play_froms, play_urls)

        # ★按播放 URL 实测速度排序
        if play_urls:
            self._test_line_speeds(play_urls)
            paired = list(zip(play_froms, play_urls))
            paired.sort(key=lambda it: self._line_speed(it[1]))
            play_froms = [p[0] for p in paired]
            play_urls = [p[1] for p in paired]

        result = {
            'list': [{
                'vod_id': ids,
                'vod_name': name,
                'vod_pic': pic_holder[0],
                'vod_remarks': vod.get('vod_remarks', ''),
                'vod_year': vod.get('vod_year', ''),
                'vod_area': vod.get('vod_area', ''),
                'vod_actor': vod.get('vod_actor', ''),
                'vod_director': vod.get('vod_director', ''),
                'vod_content': re.sub(r'<[^>]+>', '', str(vod.get('vod_content', ''))),
                'vod_play_from': '$$$'.join(play_froms),
                'vod_play_url': '$$$'.join(play_urls),
            }]
        }
        self.detail_cache[cache_key] = result
        return result

    def _collect_lines(self, src, vod, play_froms, play_urls):
        """★线路加载：每源所有子线路独立展示，不设上限。
        命名：源名 / 源名2 / 源名3 ...（纯源名+序号）"""
        src_name = src.get('name', src.get('key', ''))
        if not src_name:
            return

        url_groups = [x.strip() for x in
                      str(vod.get('vod_play_url', '') or '').split('$$$')
                      if x.strip()]
        if not url_groups:
            return

        used_names = set(play_froms)
        src_count = sum(1 for pf in play_froms
                        if pf == src_name or pf.startswith(src_name))

        for url_group in url_groups:
            if src_count == 0 and src_name not in used_names:
                line_name = src_name
            else:
                suffix = src_count + 1
                line_name = f'{src_name}{suffix}'
                while line_name in used_names:
                    suffix += 1
                    line_name = f'{src_name}{suffix}'
            src_count += 1

            episodes, seen = [], set()
            for ep in url_group.split('#'):
                if not ep or '$' not in ep:
                    continue
                ep_name, ep_url = ep.split('$', 1)
                ep_name = ep_name.strip()
                ep_url = self._norm_play_url(ep_url)
                if not ep_url:
                    continue
                dedup_key = ep_name or ep_url
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                if not ep_name:
                    ep_name = '第%d集' % (len(episodes) + 1)
                episodes.append('%s$%s' % (ep_name, ep_url))

            if episodes:
                play_froms.append(line_name)
                play_urls.append('#'.join(episodes))
                used_names.add(line_name)

    def _fetch_matches(self, source, name, timeout=1.2):
        """★提速：优先 detail+wd 一次拿完整数据（含 play_url）；失败再走 list→detail"""
        try:
            d = self._get(source, retry=False, timeout=timeout,
                          ac='detail', wd=name, ttl=CACHE_SEARCH)
            if d and d.get('list'):
                best_score = 0
                best_v = None
                for v in d['list'][:20]:
                    if not v.get('vod_play_url'):
                        continue
                    sc = _match_score(v.get('vod_name', ''), name)
                    if sc >= 2 and sc > best_score:
                        best_score = sc
                        best_v = v
                if best_v:
                    return best_v
        except Exception:
            pass

        try:
            d1 = self._get(source, retry=False, timeout=timeout,
                           ac='list', wd=name, ttl=CACHE_SEARCH)
            if not d1 or not d1.get('list'):
                return None
            best_score = 0
            best_v = None
            for v in d1['list'][:15]:
                sc = _match_score(v.get('vod_name', ''), name)
                if sc >= 2 and sc > best_score:
                    best_score = sc
                    best_v = v
            if not best_v:
                return None
            if best_v.get('vod_play_url'):
                return best_v
            vid = str(best_v.get('vod_id', ''))
            if not vid:
                return None
            d2 = self._get(source, retry=False, timeout=timeout,
                           ac='detail', ids=vid, ttl=CACHE_DETAIL)
            if d2 and d2.get('list'):
                v2 = d2['list'][0]
                if _match_score(v2.get('vod_name', ''), name) >= 2 \
                        and v2.get('vod_play_url'):
                    return v2
        except Exception:
            pass
        return None

    def _deduplicate_playlists(self, play_froms, play_urls):
        """★只按线路名去重（保留第一条），不再按首集URL去重。
        保证每个资源站的每条子线路都被加载，即使首集URL相同（镜像CDN）也保留。"""
        unique_froms, unique_urls = [], []
        seen_names = set()
        for pf, pu in zip(play_froms, play_urls):
            n = (pf or '').strip()
            u = (pu or '').strip()
            if not n or not u:
                continue
            n_lower = n.lower()
            if n_lower in seen_names:
                continue
            seen_names.add(n_lower)
            unique_froms.append(pf)
            unique_urls.append(pu)
        return unique_froms, unique_urls

    # ---------- 融合播放 ----------
    def _is_valid_play_url(self, url):
        if not url or not isinstance(url, str):
            return False
        u = url.lower().strip()
        if not u.startswith(('http://', 'https://')):
            return False
        path = u.split('?', 1)[0]
        if path.endswith('.m3u8') or path.endswith('.mp4'):
            return True
        if '.m3u8' in path or '.mp4' in path:
            return True
        return False

    def _extract_media_from_page(self, page_url, referer=''):
        try:
            hdr = {'User-Agent': UA}
            if referer:
                hdr['Referer'] = referer
            r = self.sess.get(page_url, timeout=3, allow_redirects=True, headers=hdr)
            if r.status_code != 200:
                return ''
            text = r.text or ''
            patterns = (
                r'["\']url["\']\s*:\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)',
                r'["\'](?:source|src|playUrl|videoUrl)["\']\s*:\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)',
                r'var\s+(?:now|player|url|vurl)\s*=\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)',
                r'(https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*)',
            )
            for pat in patterns:
                m = re.search(pat, text, re.I)
                if m:
                    real = self._norm_play_url(m.group(1))
                    if real and self._is_valid_play_url(real):
                        return real
        except Exception:
            pass
        return ''

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '').strip()
        if not raw:
            return {'parse': 0, 'playUrl': '', 'url': ''}

        url = raw
        if re.search(r'%[0-9A-Fa-f]{2}', url):
            try:
                url = unquote(url)
            except Exception:
                url = raw
        url = self._norm_play_url(url) or raw

        cache_key = 'play|' + url
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        source_referer = ''
        try:
            pu = urlparse(url)
            source_referer = f"{pu.scheme}://{pu.netloc}/"
        except Exception:
            pass

        result = None

        if self._is_valid_play_url(url):
            hdr = dict(self.header)
            hdr['Referer'] = source_referer
            result = {'parse': 0, 'playUrl': '', 'url': url, 'header': hdr}

        if result is None and 'url=' in url:
            try:
                params = parse_qs(urlparse(url).query)
                if 'url' in params:
                    real = params['url'][0]
                    if re.search(r'%[0-9A-Fa-f]{2}', real):
                        real = unquote(real)
                    real = self._norm_play_url(real)
                    if real and self._is_valid_play_url(real):
                        hdr = dict(self.header)
                        try:
                            rp = urlparse(real)
                            hdr['Referer'] = f"{rp.scheme}://{rp.netloc}/"
                        except Exception:
                            pass
                        result = {'parse': 0, 'playUrl': '', 'url': real, 'header': hdr}
            except Exception:
                pass

        if result is None and url.startswith(('http://', 'https://')):
            extracted = self._extract_media_from_page(url, referer=source_referer)
            if extracted:
                try:
                    rp = urlparse(extracted)
                    hdr = dict(self.header)
                    hdr['Referer'] = f"{rp.scheme}://{rp.netloc}/"
                except Exception:
                    hdr = dict(self.header)
                result = {'parse': 0, 'playUrl': '', 'url': extracted, 'header': hdr}

        if result is None:
            result = {'parse': 1, 'playUrl': '', 'url': url, 'header': self.header}

        self._cache_set(cache_key, result, CACHE_PLAY)
        return result

    def isVideoFormat(self, url):
        if not url:
            return False
        u = url.lower()
        return 'm3u8' in u or 'mp4' in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            self.sess.close()
        except Exception:
            pass
        try:
            with self._disk_lock:
                self._disk_dirty = True
            self._do_disk_save()
        except Exception:
            pass
        try:
            self.class_cache.clear()
            self.detail_cache.clear()
            self._resp_cache.clear()
            self._cate_id_cache.clear()
        except Exception:
            pass