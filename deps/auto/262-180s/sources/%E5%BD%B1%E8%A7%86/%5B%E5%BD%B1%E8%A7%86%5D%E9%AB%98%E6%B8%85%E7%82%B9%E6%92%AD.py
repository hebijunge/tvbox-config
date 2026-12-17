# -*- coding: utf-8 -*-
import sys
import re
import json
import base64
import hashlib
import time
from urllib.parse import urljoin, quote

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def fetch(self, url, headers=None, **kw):
            import requests as rq
            kw.pop('timeout', None)
            r = rq.get(url, headers=headers, timeout=15, **kw)
            r.encoding = 'utf-8'
            return r

HOST = "https://hqvod.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

CATEGORIES = {
    "1": "电影", "2": "剧集", "3": "动漫", "4": "综艺", "5": "短剧",
}

_KEY = bytes.fromhex('4f6464664a6b74456247753767437639')
_IV = bytes.fromhex('6f6b6a75745533526a4770577142385a')
SBOX = bytes([0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16])
ISBOX = [0] * 256
for _i in range(256):
    ISBOX[SBOX[_i]] = _i
_G9 = [0] * 256
_G11 = [0] * 256
_G13 = [0] * 256
_G14 = [0] * 256
def _gm(_a, _b):
    _r = 0
    for _ in range(8):
        if _b & 1:
            _r ^= _a
        _h = _a & 0x80
        _a = (_a << 1) & 0xff
        if _h:
            _a ^= 0x1b
        _b >>= 1
    return _r
for _i in range(256):
    _G9[_i] = _gm(_i, 9)
    _G11[_i] = _gm(_i, 11)
    _G13[_i] = _gm(_i, 13)
    _G14[_i] = _gm(_i, 14)
def _ks(_k):
    _w = [int.from_bytes(_k[i:i+4], 'big') for i in range(0, 16, 4)]
    _rc = 1
    for _i in range(4, 44):
        _t = _w[_i-1]
        if _i % 4 == 0:
            _t = ((SBOX[(_t>>16)&255] << 24) | (SBOX[(_t>>8)&255] << 16) | (SBOX[_t&255] << 8) | SBOX[(_t>>24)&255]) ^ (_rc << 24)
            _rc = ((_rc << 1) ^ (0x11B if _rc & 0x80 else 0))
        _w.append(_w[_i-4] ^ _t)
    return b''.join(_x.to_bytes(4, 'big') for _x in _w)
_RK = _ks(_KEY)
def _db(_b):
    _s = list(_b)
    for _i in range(16):
        _s[_i] ^= _RK[160+_i]
    for _r in range(9, -1, -1):
        _s[1], _s[5], _s[9], _s[13] = _s[13], _s[1], _s[5], _s[9]
        _s[2], _s[6], _s[10], _s[14] = _s[10], _s[14], _s[2], _s[6]
        _s[3], _s[7], _s[11], _s[15] = _s[7], _s[11], _s[15], _s[3]
        for _i in range(16):
            _s[_i] = ISBOX[_s[_i]]
        for _i in range(16):
            _s[_i] ^= _RK[_r*16+_i]
        if _r > 0:
            for _c in range(4):
                _i = _c * 4
                _a0, _a1, _a2, _a3 = _s[_i], _s[_i+1], _s[_i+2], _s[_i+3]
                _s[_i] = _G14[_a0] ^ _G11[_a1] ^ _G13[_a2] ^ _G9[_a3]
                _s[_i+1] = _G9[_a0] ^ _G14[_a1] ^ _G11[_a2] ^ _G13[_a3]
                _s[_i+2] = _G13[_a0] ^ _G9[_a1] ^ _G14[_a2] ^ _G11[_a3]
                _s[_i+3] = _G11[_a0] ^ _G13[_a1] ^ _G9[_a2] ^ _G14[_a3]
    return bytes(_s)
def _dec(_b64):
    _data = base64.b64decode(_b64)
    try:
        from Crypto.Cipher import AES as _CA
        _d = _CA.new(_KEY, _CA.MODE_CBC, _IV).decrypt(_data)
    except:
        _out = bytearray()
        _prev = _IV
        for _i in range(0, len(_data), 16):
            _blk = _data[_i:_i+16]
            _p = _db(_blk)
            for _j in range(16):
                _out.append(_p[_j] ^ _prev[_j])
            _prev = _blk
        _d = bytes(_out)
    _pad = _d[-1] if _d else 0
    if 0 < _pad <= 16 and _d[-_pad:] == bytes([_pad]) * _pad:
        _d = _d[:-_pad]
    return _d

_VIDEO_EXT = ('.m3u8', '.mp4', '.flv', '.ts', '.mkv', '.avi', '.mov', '.webm')

# ==================== 正则模式（字符串形式，交由 re 内部缓存） ====================
_RE_LIST_ITEM = r'href="/xiangqing/(\d+)\.html"[^>]*title="([^"]*)"'
_RE_LIST_REMARK = r'public-list-prb[^>]*>([^<]+)<'
_RE_COVER_ATTRS = [
    r'(?i)data-src="(https?://[^"]+?\.(?:jpg|jpeg|png|webp|avif))"',
    r'(?i)data-original="(https?://[^"]+?\.(?:jpg|jpeg|png|webp|avif))"',
    r'(?i)src="(https?://[^"]+?\.(?:jpg|jpeg|png|webp|avif))"',
    r'(?i)background-image:\s*url\([\'"]?(https?://[^\'")]+)[\'"]?\)',
]
_RE_TITLE = r'<title>(.*?)</title>'
_RE_TITLE_NAME = r'《(.*?)》'
_RE_PIC_BJ = r"this-pic-bj\" style=\"background-image: url\('([^']+)'\)"
_RE_DESC = r'name="description" content="([^"]*)"'
_RE_META_EM = r'<em class="cor4">(年份|地区|状态)：</em>(?:<[^>]+>)*\s*([^<]+)'
_RE_CLASS = r'<em class="cor4">类型：</em>([\s\S]{0,80}?)</li>'
_RE_ACTOR = r'<em class="cor4">主演：</em>([\s\S]{0,80}?)</li>'
_RE_DIRECTOR = r'<strong class="r6">导演:</strong>([\s\S]{0,80}?)(?:</li>|</div>)'
_RE_LINE_NAME = r'<a class="swiper-slide">[^<]*<i[^>]*></i>&nbsp;([^<]+)<span'
_RE_BOX = r'<div class="anthology-list-box[^"]*">([\s\S]*?)</div></div>'
_RE_EP = r'href="/bofang/(\d+-\d+-\d+)\.html"[^>]*>([^<]+)</a>'
_RE_STRIP_TAG = r'<[^>]+>'
_RE_PAGE = r'href="/fenlei/\d+-(\d+)\.html"'
_RE_M3U8 = r'"(https?://[^"\s<>]+\.m3u8[^"\s<>]*)"'
_RE_SOURCE = r'source\s*:\s*[\'"](https?://[^\'"]+)[\'"]'
# 新增：直链 mp4 兜底 + 通用 JSON url 字段兜底（提高播放命中率）
_RE_MP4 = r'"(https?://[^"\s<>]+\.mp4[^"\s<>]*)"'
_RE_URL_JSON = r'"url"\s*:\s*"(https?://[^"]+)"'
_RE_PLAYER_POS = r'player_aaaa'
_RE_BOFANG_ID = r'/bofang/(\d+)-(\d+)-(\d+)\.html'
_RE_LAST_NUM = r'-(\d+)\.html$'

# ==================== 播放直链缓存 ====================
_PLAY_CACHE = {}
_PLAY_CACHE_TTL = 1800  # 30 分钟

# ==================== 播放解析负缓存（失败 60s 内不重试，提高有效请求命中率） ====================
_PLAY_FAIL = {}
_PLAY_FAIL_TTL = 60

# ==================== 线路测速结果缓存（按播放地址） ====================
_LINE_SPEED_CACHE = {}
_LINE_SPEED_TTL = 300   # 5 分钟

# ==================== 详情页线路顺序缓存（按 vid，命中零测速） ====================
_LINE_ORDER_CACHE = {}
_LINE_ORDER_TTL = 600   # 10 分钟

# ==================== 线路先验统计（按线路名累计） ====================
# name -> [总耗时, 成功次数, 总次数]
_LINE_PRIOR = {}
_REFRESHING = set()

# ==================== HTTP 连接池 ====================
_SESSION = None
def _get_session():
    global _SESSION
    if _SESSION is None:
        try:
            import requests as _rq
            from requests.adapters import HTTPAdapter
            try:
                from urllib3.util.retry import Retry
            except Exception:
                from requests.packages.urllib3.util.retry import Retry
            s = _rq.Session()
            adapter = HTTPAdapter(
                pool_connections=64,
                pool_maxsize=64,
                max_retries=Retry(total=2, backoff_factor=0.2,
                                  status_forcelist=[500, 502, 503, 504]),
            )
            s.mount('http://', adapter)
            s.mount('https://', adapter)
            _SESSION = s
        except Exception:
            import requests as _rq
            _SESSION = _rq.Session()
    return _SESSION


class Spider(Spider):
    def init(self, extend=""):
        global HOST
        if extend and extend.startswith('http'):
            HOST = extend.rstrip('/')
        _get_session()  # 预热连接池

    # ==================== 高速 HTTP 请求 ====================
    def _http_get(self, url, referer=None, timeout=8, allow_redirects=True):
        s = _get_session()
        h = {'User-Agent': UA, 'Accept': '*/*', 'Accept-Encoding': 'gzip, deflate'}
        if referer:
            h['Referer'] = referer
        try:
            r = s.get(url, headers=h, timeout=timeout, allow_redirects=allow_redirects)
            r.encoding = 'utf-8'
            return r.text if hasattr(r, 'text') else str(r)
        except Exception:
            return ""

    def homeContent(self, filter=False):
        r = {"class": [], "list": []}
        for k, v in CATEGORIES.items():
            r["class"].append({"type_id": k, "type_name": v})
        return r

    def homeVideoContent(self):
        h = self._http_get(HOST + '/', referer=HOST + '/', timeout=8)
        return {"list": self._items(h) if h else []}

    def categoryContent(self, tid, pg=1, filter=False, extend=""):
        pn = 1
        try:
            pn = max(int(str(pg)), 1)
        except:
            pass
        url = f"{HOST}/fenlei/{tid}" + (f"-{pn}.html" if pn > 1 else ".html")
        h = self._http_get(url, referer=HOST + '/', timeout=10)
        if not h:
            return {"page": pn, "pagecount": 1, "limit": 30, "total": 0, "list": []}
        items = self._items(h)
        return {
            "page": pn,
            "pagecount": self._pagecount(h, pn),
            "limit": 30,
            "total": len(items),
            "list": items,
        }

    def searchContent(self, key, quick=False, pg="1"):
        url = f"{HOST}/sousuo/-------------.html?wd={quote(key)}"
        h = self._http_get(url, referer=HOST + '/', timeout=10)
        return {"list": self._items(h) if h else []}

    def detailContent(self, ids):
        if isinstance(ids, list):
            vid = ids[0] if ids else ""
        else:
            vid = str(ids) if ids else ""
        m = re.search(_RE_LAST_NUM, str(vid))
        if m:
            vid = m.group(1)
        else:
            m2 = re.search(r'(\d+)', str(vid))
            vid = m2.group(1) if m2 else ""
        if not vid:
            return {"list": []}

        h = self._http_get(f"{HOST}/xiangqing/{vid}.html", referer=HOST + '/', timeout=10)
        if not h:
            return {"list": []}

        d = {
            "vod_id": vid, "vod_name": "", "vod_pic": "", "vod_year": "",
            "vod_area": "", "vod_class": "", "vod_director": "", "vod_actor": "",
            "vod_content": "", "vod_remarks": "", "vod_play_from": "", "vod_play_url": ""
        }

        tn = re.search(_RE_TITLE, h)
        if tn:
            nm = re.search(_RE_TITLE_NAME, tn.group(1))
            d["vod_name"] = nm.group(1) if nm else re.split(r'[_-]', tn.group(1))[0].strip()[:50]

        pic = re.search(_RE_PIC_BJ, h)
        if not pic:
            for rx in _RE_COVER_ATTRS:
                pic = re.search(rx, h)
                if pic:
                    break
        if pic:
            d["vod_pic"] = self._pic(pic.group(1))

        dm = re.search(_RE_DESC, h)
        if dm:
            d["vod_content"] = dm.group(1).strip()[:500]

        meta_map = {'年份': 'vod_year', '地区': 'vod_area', '状态': 'vod_remarks'}
        for kw, val in re.findall(_RE_META_EM, h):
            if kw in meta_map:
                d[meta_map[kw]] = val.strip()

        cm = re.search(_RE_CLASS, h)
        if cm:
            d["vod_class"] = re.sub(_RE_STRIP_TAG, '', cm.group(1)).strip()
        am = re.search(_RE_ACTOR, h)
        if am:
            d["vod_actor"] = re.sub(_RE_STRIP_TAG, '', am.group(1)).strip()
        dr = re.search(_RE_DIRECTOR, h)
        if dr:
            d["vod_director"] = re.sub(_RE_STRIP_TAG, '', dr.group(1)).strip()

        # ---------- 线路解析 ----------
        ls = re.findall(_RE_LINE_NAME, h)
        boxes = re.findall(_RE_BOX, h)
        pf, pu = [], []
        seen_from = set()
        for i, box in enumerate(boxes):
            eps = re.findall(_RE_EP, box)
            if not eps:
                continue
            name = (ls[i] if i < len(ls) else f"线路{i+1}").strip()
            if not name or name in seen_from:
                continue
            seen_from.add(name)
            urls = []
            ep_seen = set()
            for pid, ename in eps:
                ename = ename.strip()
                if not ename or ename in ep_seen:
                    continue
                ep_seen.add(ename)
                urls.append(f"{ename}${HOST}/index.php/bofang/{pid}.html")
            if not urls:
                continue
            pf.append(name)
            pu.append("#".join(urls))

        if pf:
            # 线路排序：优先缓存命中，未命中用先验秒出 + 后台实测校正
            pf, pu = self._rank_lines(vid, pf, pu)
            d["vod_play_from"] = "$$$".join(pf)
            d["vod_play_url"] = "$$$".join(pu)

        return {"list": [d]}

    # ==================== 线路排序（缓存优先 + 先验秒出 + 后台校正） ====================
    def _prior_key(self, name):
        """线路先验排序键：成功优先、耗时升序；无记录置底"""
        st = _LINE_PRIOR.get(name)
        if not st:
            return (1, 999.0)
        total, ok, cnt = st
        if cnt <= 0:
            return (1, 999.0)
        avg = total / cnt
        return (0 if ok > 0 else 1, avg)

    def _rank_lines(self, vid, pf, pu):
        now = time.time()
        ck = _LINE_ORDER_CACHE.get(vid)
        if ck:
            ts, cpf, cpu = ck
            # 命中有效缓存：直接返回，零测速
            if now - ts < _LINE_ORDER_TTL and len(cpf) == len(pf):
                return cpf, cpu
            # 命中过期缓存：先返回旧顺序（秒出），后台刷新
            self._async_refresh(vid, pf, pu)
            return cpf, cpu
        # 无缓存：按先验排序秒出，后台实测校正
        order = sorted(range(len(pf)), key=lambda i: self._prior_key(pf[i]))
        opf = [pf[i] for i in order]
        opu = [pu[i] for i in order]
        self._async_refresh(vid, pf, pu)
        return opf, opu

    def _async_refresh(self, vid, pf, pu):
        if vid in _REFRESHING:
            return
        _REFRESHING.add(vid)
        def _job():
            try:
                order = self._measure_lines(pf, pu)
                cpf = [pf[i] for i in order]
                cpu = [pu[i] for i in order]
                _LINE_ORDER_CACHE[vid] = (time.time(), cpf, cpu)
                self._update_prior(pf, pu, order)
            except Exception:
                pass
            finally:
                _REFRESHING.discard(vid)
        try:
            import threading
            threading.Thread(target=_job, daemon=True).start()
        except Exception:
            # 环境不支持线程时退化为同步执行
            _job()

    def _update_prior(self, pf, pu, order):
        """根据本轮实测结果更新线路名先验统计"""
        for rank, idx in enumerate(order):
            name = pf[idx]
            # 用排名折算耗时（排名越靠前分越低）
            cost = float(rank) + 0.5
            ok = 1 if rank < len(order) else 0
            st = _LINE_PRIOR.get(name)
            if st is None:
                _LINE_PRIOR[name] = [cost, ok, 1]
            else:
                st[0] += cost
                st[1] += ok
                st[2] += 1

    def _measure_lines(self, pf, pu):
        """并行测速，返回按速度排序的索引列表"""
        n = len(pf)
        if n <= 1:
            return list(range(n))
        first_urls = []
        for u in pu:
            first = u.split('#', 1)[0]
            ep = first.split('$', 1)[1] if '$' in first else first
            first_urls.append(ep)
        try:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(n, 8)) as ex:
                results = list(ex.map(self._probe_speed, first_urls))
        except Exception:
            return list(range(n))
        return sorted(range(n), key=lambda i: (0 if results[i][1] else 1, results[i][0]))

    # ==================== 单点测速（HEAD 1.2s，失败回退 GET 32 字节） ====================
    def _probe_speed(self, ep_url):
        if not ep_url:
            return 9.9, False
        now = time.time()
        ck = _LINE_SPEED_CACHE.get(ep_url)
        if ck and now - ck[0] < _LINE_SPEED_TTL:
            return ck[1], ck[2]
        t0 = time.time()
        ok = False
        try:
            s = _get_session()
            hd = {'User-Agent': UA, 'Referer': HOST + '/'}
            try:
                r = s.head(ep_url, headers=hd, timeout=1.2, allow_redirects=True)
                code = getattr(r, 'status_code', 0)
            except Exception:
                r = None
                code = 0
            if not (200 <= code < 400):
                # 回退 GET：只读 32 字节后立即断开，避免拉全量
                r = s.get(ep_url, headers=hd, timeout=1.5, stream=True, allow_redirects=True)
                try:
                    next(r.iter_content(32), None)
                except Exception:
                    pass
                try:
                    r.close()
                except Exception:
                    pass
                code = getattr(r, 'status_code', 0)
            ok = 200 <= code < 400
        except Exception:
            ok = False
        cost = time.time() - t0
        _LINE_SPEED_CACHE[ep_url] = (now, cost, ok)
        return cost, ok

    # ==================== 播放解析（高命中率兜底） ====================
    def playerContent(self, flag, id, vipFlags=None):
        u = str(id)
        if not u.startswith('http'):
            return {"parse": 0, "url": ""}

        now = time.time()
        # 成功缓存命中
        ck = _PLAY_CACHE.get(u)
        if ck and now - ck[0] < _PLAY_CACHE_TTL:
            return {"parse": 0, "url": ck[1]}
        # 失败负缓存命中：60s 内直接交给嗅探，不重复抓取
        fk = _PLAY_FAIL.get(u)
        if fk and now - fk < _PLAY_FAIL_TTL:
            return {"parse": 1, "url": u}

        h = self._http_get(u, referer=HOST + '/', timeout=8)
        if not h:
            _PLAY_FAIL[u] = now
            return {"parse": 1, "url": u}

        # 1) player_aaaa 解析
        play_url = self._extract_player_url(h)
        if play_url:
            play_url = self._abs(play_url)
            if play_url.startswith('http') and any(e in play_url.lower() for e in _VIDEO_EXT):
                _PLAY_CACHE[u] = (now, play_url)
                return {"parse": 0, "url": play_url}
            pu = self._pe(play_url, u)
            if pu:
                pu = self._abs(pu)
                _PLAY_CACHE[u] = (now, pu)
                return {"parse": 0, "url": pu}
            if play_url.startswith('http'):
                _PLAY_CACHE[u] = (now, play_url)
                return {"parse": 1, "url": play_url}

        # 2) m3u8 正则兜底
        m = re.search(_RE_M3U8, h)
        if m:
            v = self._abs(m.group(1))
            _PLAY_CACHE[u] = (now, v)
            return {"parse": 0, "url": v}
        # 3) source: 字段兜底
        m = re.search(_RE_SOURCE, h)
        if m:
            v = self._abs(m.group(1))
            _PLAY_CACHE[u] = (now, v)
            return {"parse": 0, "url": v}
        # 4) 新增：mp4 直链兜底
        m = re.search(_RE_MP4, h)
        if m:
            v = self._abs(m.group(1))
            _PLAY_CACHE[u] = (now, v)
            return {"parse": 0, "url": v}
        # 5) 新增：通用 "url":"http..." JSON 字段兜底
        m = re.search(_RE_URL_JSON, h)
        if m:
            v = self._abs(m.group(1))
            if any(e in v.lower() for e in _VIDEO_EXT):
                _PLAY_CACHE[u] = (now, v)
                return {"parse": 0, "url": v}

        # 全部失败：写负缓存，交给客户端嗅探
        _PLAY_FAIL[u] = now
        return {"parse": 1, "url": u}

    def _extract_player_url(self, h):
        i = h.find('player_aaaa')
        if i < 0:
            return ""
        st = h.find('{', i)
        if st < 0:
            return ""
        dp = 0
        end = st
        n = len(h)
        for end in range(st, n):
            c = h[end]
            if c == '{':
                dp += 1
            elif c == '}':
                dp -= 1
                if dp == 0:
                    break
        try:
            d = json.loads(h[st:end + 1])
        except Exception:
            return ""
        return str(d.get("url", "") or "").strip()

    def _pe(self, enc, u):
        try:
            m = re.search(_RE_BOFANG_ID, u)
            if not m:
                return ""
            nu = re.sub(_RE_LAST_NUM, lambda x: '-' + str(int(x.group(1)) + 1) + '.html', u)
            uv = enc + '&next=//' + nu.split('//', 1)[1]
            def _rc4(_k, _d):
                _S = list(range(256)); _j = 0
                for _i in range(256):
                    _j = (_j + _S[_i] + _k[_i % len(_k)]) % 256
                    _S[_i], _S[_j] = _S[_j], _S[_i]
                _i = _j = 0; _o = bytearray()
                for _c in _d:
                    _i = (_i + 1) % 256; _j = (_j + _S[_i]) % 256
                    _S[_i], _S[_j] = _S[_j], _S[_i]
                    _o.append(_c ^ _S[(_S[_i] + _S[_j]) % 256])
                return bytes(_o)
            def _m5(_x):
                return hashlib.md5(_x.encode()).hexdigest()
            _ck = _m5(uv)[-20:] + ' P'
            _ep = lambda _x: base64.b64encode(_rc4(_ck.encode(), _x)).decode()
            _ts = int(time.time())
            _data = 'url=' + quote(uv, safe='') + '&key=' + quote(_ep(_m5(uv + 'stray').encode()), safe='') + '&vkey=' + quote(_ep((str(_ts) + _m5(_ck + 'stray')).encode()), safe='') + '&ckey=' + quote(_ep(_m5('xn--2p1a.bfapi.cyou' + 'stray').encode()), safe='')
            _hd = {
                'User-Agent': UA,
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json, text/javascript, */*; q=0.01',
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'Referer': 'https://xn--2p1a.bfapi.cyou/player/?url=' + quote(enc) + '&next=//' + nu.split('//', 1)[1]
            }
            s = _get_session()
            resp = s.post('https://xn--2p1a.bfapi.cyou/player/api.php', data=_data, headers=_hd, timeout=8)
            _j = resp.json()
            if _j.get('code') == 200 and _j.get('url'):
                _pt = _dec(_j['url'])
                if _pt:
                    low = _pt.lower()
                    if any(e.encode() in low for e in _VIDEO_EXT) or low.startswith(b'http'):
                        try:
                            txt = _pt.decode()
                        except Exception:
                            return ""
                        if txt.startswith('http'):
                            return txt
        except:
            pass
        return ""

    def localProxy(self, param):
        pass

    def _pagecount(self, html, current_page=1):
        mp = current_page
        for p in re.findall(_RE_PAGE, html):
            try:
                v = int(p)
                if v > mp:
                    mp = v
            except:
                pass
        if 'title="下一页"' in html and mp <= current_page:
            mp = current_page + 1
        return mp

    def _abs(self, url):
        if not url:
            return url
        u = url.strip()
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('/'):
            return HOST + u
        return u

    def _p(self, url):
        if not url:
            return url
        return 'https://pl3.vvvvvvvv.top/api/play?url=' + quote(url, safe='')

    def _pic(self, url):
        if not url:
            return url
        return self._abs(url)

    def _items(self, html):
        if not html:
            return []
        items, seen = [], set()
        for m in re.finditer(_RE_LIST_ITEM, html):
            vid = m.group(1)
            if vid in seen:
                continue
            name = m.group(2).strip()
            if not name or len(name) > 100:
                continue
            after = html[m.end():m.end() + 1200]
            cover = ""
            for rx in _RE_COVER_ATTRS:
                cm = re.search(rx, after)
                if cm:
                    cover = cm.group(1)
                    break
            rm = re.search(_RE_LIST_REMARK, after)
            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": name[:50],
                "vod_pic": self._pic(cover) if cover else "",
                "vod_remarks": rm.group(1).strip() if rm else "",
            })
        return items