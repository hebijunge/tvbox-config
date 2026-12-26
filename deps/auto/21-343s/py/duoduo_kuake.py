#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 作者：最后的夏天
# 终极版：多多 / 花卷 / 木偶 / 玩偶 / 虎斑 / 欧歌 免登录夸克（单文件）
# 特性：重试+备用接口 / 镜像自动切换 / 失效跨站补源 / 多级缓存 / 搜索并发限时 / 选集自然排序
# 满速内核：1MB 大块并发 / 队首对冲抢块 / CDN 边缘节点赛跑 / 并发自适应 / 64MB 预读缓冲
# ── 首块快速起播版（基于原「免登录夸克满速版」改，仅动本地代理调度与解析时限）──
# 1) 起播低并发起步：_pump 初始只开 accel_start(默认2) 个块，0.5s 起逐步放大到 accel_thread(默认12)
#    不再一上来 72 路并发抢带宽，取消「越慢越加并发」的正反馈
# 2) 后台预热延后 accel_warm_delay(默认2.5s)、只预热前 accel_warm(默认2MB)、单独 2 线程池，不再和首块抢带宽
# 3) _sniff 与 _total_size 合并成一次 Range 0-511 探测（同时拿 shift/ctype/总大小），/probe 复用缓存头不再额外拉流
# 4) _rich_preview / _video_preview 加总时限 accel_resolve(默认8s)，避免风控时死等 15s×4
# 单文件可直接替换原 py 源；原 extend 配置项 accel_thread/accel_min/accel_max/accel_block/accel_buffer/accel_hedge/accel_edge/accel_log/accel 兼容

import http.client as _lsp_http
import json
import os
import re
import socket
import ssl as _lsp_ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait as _fwait
from urllib.parse import quote, urlsplit as _lsp_urlsplit

import requests
try:
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except Exception:
    HTTPAdapter = None
    Retry = None

sys.path.append('..')
try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        def init(self, extend=""):
            pass

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 11; M2007J3SC Build/RKQ1.200826.002; wv) "
             "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/77.0.3865.120 "
             "MQQBrowser/6.2 TBS/045714 Mobile Safari/537.36")
PC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 "
         "Safari/537.36 Channel/pckk_other_ch")
GUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
WOGG_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKlt/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"

VIDEO_EXT = ('.mp4', '.mkv', '.ts', '.iso', '.rmvb', '.avi', '.mov', '.mpeg', '.mpg',
             '.wmv', '.3gp', '.asf', '.m4v', '.flv', '.vob', '.strm', '.tp', '.f4v',
             '.webm', '.m2ts', '.ogv')

PAN_RES = [
    ("夸克", re.compile(r"https?://pan\.quark\.cn/s/[0-9a-zA-Z]+(?:\?pwd=\w+)?")),
]

SITES = [
    {'id': '多多', 'name': '多多', 'type': 'webshare',
     'site': ['https://tv.yydsys.top', 'https://tv.yydsys.cc', 'https://tv.214521.xyz']},
    {'id': '花卷', 'name': '花卷', 'type': 'webshare',
     'site': ['https://www.hjzhencai.top']},
    {'id': '木偶', 'name': '木偶', 'type': 'webshare',
     'site': ['https://123.666291.xyz',
              'https://666.666291.xyz',
              'https://www.muou.site',
              'https://www.muou.asia']},
    {'id': '玩偶', 'name': '玩偶', 'type': 'wogg',
     'site': ['http://edgeong.wogg.333232.xyz', 'https://www.wogg.net',
              'https://wogg.xxooo.cf', 'https://woggpan.xxooo.cf']},
    {'id': '虎斑', 'name': '虎斑', 'type': 'webshare',
     'site': ['http://38.76.197.172:16969']},
    {'id': '欧歌', 'name': '欧歌', 'type': 'webshare',
     'site': ['https://woog.nxog.eu.org', 'https://woog.nxog.fun', 'https://woog.430520.xyz']},
]
SITE_IDS = [s['id'] for s in SITES]


def make_session(ua=MOBILE_UA):
    s = requests.Session()
    s.headers.update({"User-Agent": ua})
    if HTTPAdapter is not None and Retry is not None:
        try:
            retry = Retry(total=1, backoff_factor=0.2, status_forcelist=[429, 500, 502, 503])
            adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=32)
            s.mount("https://", adapter)
            s.mount("http://", adapter)
        except Exception:
            pass
    return s


def _ensure_url(site):
    if site.get("_url_ok"):
        return
    ok = False
    strict = site.get("type") == "wogg"
    for u in site["site"]:
        try:
            r = site["session"].head(u, timeout=3 if strict else 1.5, allow_redirects=True)
            if strict and r.status_code >= 400:
                continue
            site["url"] = u
            ok = True
            break
        except Exception:
            continue
    site["_url_ok"] = True
    if not ok:
        site["_dead_until"] = time.time() + 300


def http_get(session, url, timeout=8, headers=None, binary=False):
    r = session.get(url, timeout=timeout, headers=headers or {})
    r.encoding = 'utf-8'
    return r.content if binary else r.text


def _abs(base, href):
    if not href:
        return ""
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return base + href
    if href.startswith("http"):
        return href
    return base + "/" + href


PLAY2DETAIL_RE = re.compile(r"/(?:index\.php/)?vod/play/id/(\d+)[^\"']*")


def _to_detail_url(url):
    m = PLAY2DETAIL_RE.search(url or "")
    if not m:
        return url
    base = url.split("/index.php")[0].split("/vod/")[0]
    return f"{base}/index.php/vod/detail/id/{m.group(1)}.html"


def _extract_pans(text):
    found = {}
    for name, rx in PAN_RES:
        for m in rx.finditer(text or ""):
            u = m.group(0).rstrip("\\\"'.,;)")
            if u not in found.setdefault(name, []):
                found[name].append(u)
    return found


class QuarkDrive:
    PC_API = "https://drive-pc.quark.cn/1/clouddrive"
    RICH_PREVIEW_URL = "https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview"
    VIDEO_ATTEMPTS = [
        ("https://drive.quark.cn/1/clouddrive", "h5", "https://vt.quark.cn"),
        ("https://drive.quark.cn/1/clouddrive", "pc", "https://pan.quark.cn"),
        ("https://drive-h.quark.cn/1/clouddrive", "h5", "https://pan.quark.cn"),
    ]
    SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)")
    DL_PR = "pc"

    def __init__(self, cookie=""):
        self.cookie = cookie
        self.session = make_session(PC_UA if cookie else GUEST_UA)
        self.session.headers.update({
            "User-Agent": PC_UA if cookie else GUEST_UA,
            "Referer": "https://pan.quark.cn/",
            "Accept": "application/json, text/plain, */*",
        })
        self._stoken_cache = {}
        self._stoken_ts = {}
        self._err = {}
        self._list_cache = {}
        self.preview_budget = 8.0   # 首块快速起播版：取预览直链的总时限（秒）

    @staticmethod
    def _parse_share(share_url, passcode=""):
        s = (share_url or "").strip()
        m = QuarkDrive.SHARE_RE.search(s)
        if not m:
            return "", ""
        pwd_id = m.group(1)
        url_pwd = ""
        if "pwd=" in s:
            url_pwd = s.split("pwd=", 1)[1].split("&", 1)[0].split("#", 1)[0]
        return pwd_id, (passcode or url_pwd or "")

    def _headers(self):
        h = {
            "Referer": "https://pan.quark.cn/",
            "User-Agent": PC_UA if self.cookie else GUEST_UA,
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h

    def _cdn_clean_headers(self):
        return {"User-Agent": GUEST_UA, "Accept": "*/*", "Accept-Encoding": "identity"}

    def cookie_header(self):
        parts = []
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                parts += ["%s=%s" % (k, v) for k, v in ck.items()]
            else:
                for c in ck:
                    parts.append("%s=%s" % (c.name, c.value))
        except Exception:
            pass
        if self.cookie:
            parts.append(self.cookie)
        return "; ".join(parts)

    def _post_json(self, url, body, headers=None, timeout=20):
        hdrs = {"User-Agent": PC_UA if self.cookie else GUEST_UA,
                "Content-Type": "application/json; charset=utf-8"}
        if headers:
            hdrs.update(headers)
        resp = self.session.post(url, json=body, headers=hdrs, timeout=timeout)
        resp.encoding = "utf-8"
        return resp.text

    H5_API = "https://drive.quark.cn/1/clouddrive"
    STOKEN_TTL = 1500

    def last_error(self, share_url):
        pwd_id, _ = self._parse_share(share_url)
        return self._err.get(pwd_id, "")

    def share_token(self, pwd_id, passcode=""):
        body = {"pwd_id": pwd_id, "passcode": passcode or ""}
        last = {}
        reason = ""
        for attempt in range(3):
            permanent = 0
            for api, extra in ((self.PC_API, ""), (self.H5_API, "&pr=ucpro&fr=h5")):
                url = f"{api}/share/sharepage/token?__t={int(time.time() * 1000)}{extra}"
                try:
                    hdrs = self._headers()
                    hdrs["Content-Type"] = "application/json; charset=utf-8"
                    resp = self.session.post(url, json=body, headers=hdrs, timeout=15)
                    if resp.status_code in (429, 500, 502, 503, 504):
                        reason = "接口繁忙(HTTP %d)" % resp.status_code
                        continue
                    resp.encoding = "utf-8"
                    data = json.loads(resp.text)
                except Exception:
                    reason = "网络请求失败"
                    continue
                if data.get("code") == 0:
                    stoken = (data.get("data") or {}).get("stoken", "")
                    if stoken:
                        self._stoken_cache[pwd_id] = stoken
                        self._stoken_ts[pwd_id] = time.time()
                        self._err.pop(pwd_id, None)
                        return data, stoken
                last = data
                permanent += 1
                reason = "%s(code %s)" % (data.get("message") or "分享不可用", data.get("code"))
            if permanent >= 2:
                break
            time.sleep(0.3 * (attempt + 1))
        self._err[pwd_id] = reason or "获取分享凭证失败"
        return last, ""

    def _get_stoken(self, pwd_id, passcode=""):
        ts = self._stoken_ts.get(pwd_id, 0)
        if pwd_id in self._stoken_cache and time.time() - ts < self.STOKEN_TTL:
            return self._stoken_cache[pwd_id]
        _, stoken = self.share_token(pwd_id, passcode)
        return stoken

    def list_videos(self, share_url, passcode="", limit=0):
        pwd_id, _pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        now = time.time()
        ent = self._list_cache.get(pwd_id)
        if ent:
            items, ts, complete, ttl = ent
            if now - ts < ttl and (complete or (limit and len(items) >= limit)):
                return list(items[:limit] if limit else items)
        self._err.pop(pwd_id, None)
        out = self._list_videos_raw(share_url, passcode, limit)
        complete = (not limit) or len(out) < limit
        if out:
            ttl = 600
        elif self._err.get(pwd_id, "").find("code") >= 0 or "没有可播放" in self._err.get(pwd_id, ""):
            ttl = 300
        else:
            ttl = 45
        if len(self._list_cache) > 400:
            for k in list(self._list_cache.keys())[:200]:
                self._list_cache.pop(k, None)
        self._list_cache[pwd_id] = (list(out), now, complete, ttl)
        return out

    def _list_videos_raw(self, share_url, passcode="", limit=0):
        pwd_id, pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        try:
            stoken = self._get_stoken(pwd_id, pc)
        except Exception:
            stoken = ""
        if not stoken:
            return []
        out = []
        self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        if not out and self._err.get(pwd_id, "").startswith("目录读取失败"):
            self._stoken_cache.pop(pwd_id, None)
            self._stoken_ts.pop(pwd_id, None)
            _, stoken = self.share_token(pwd_id, pc)
            if stoken:
                self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        if not out and not self._err.get(pwd_id):
            self._err[pwd_id] = "分享内没有可播放的视频文件"
        return out

    def _walk(self, pwd_id, stoken, pdir_fid, out, depth, limit=0, pdir_token=""):
        if depth > 12 or (limit and len(out) >= limit):
            return
        page = 1
        while True:
            params = {
                "pr": "ucpro", "fr": "pc",
                "pwd_id": pwd_id, "stoken": stoken,
                "pdir_fid": pdir_fid, "force": 0,
                "_fetch_banner": 0, "_fetch_share": 0, "_fetch_total": 1,
                "_sort": "file_type:asc,file_name:asc",
                "share_fid_token": pdir_token,
                "_page": page, "_size": 50,
            }
            data = None
            for _try in range(2):
                try:
                    r = self.session.get(f"{self.PC_API}/share/sharepage/detail",
                                         params=params, headers=self._headers(), timeout=15)
                    r.encoding = "utf-8"
                    data = r.json()
                    break
                except Exception:
                    time.sleep(0.3)
            if data is None:
                self._err[pwd_id] = "目录读取失败: 网络请求失败"
                break
            if data.get("code") != 0:
                self._err[pwd_id] = "目录读取失败: %s(code %s)" % (data.get("message") or "未知", data.get("code"))
                break
            items = (data.get("data") or {}).get("list") or []
            if not items:
                break
            for it in items:
                is_dir = bool(it.get("dir")) or it.get("file_type") == 0
                if is_dir:
                    self._walk(pwd_id, stoken, it.get("fid", "0"), out, depth + 1,
                               limit, pdir_token=it.get("share_fid_token", "") or "")
                else:
                    fname = it.get("file_name", "未命名")
                    is_video = (it.get("category") in (1, 2)
                                or fname.lower().endswith(VIDEO_EXT))
                    if (it.get("file") or it.get("file_type") == 1) and is_video:
                        out.append({"fid": it.get("fid", ""),
                                    "file_name": fname,
                                    "size": it.get("size", 0) or 0,
                                    "share_fid_token": it.get("share_fid_token", "") or "",
                                    "pwd_id": pwd_id, "stoken": stoken})
                if limit and len(out) >= limit:
                    return
            meta = data.get("metadata") or {}
            size = meta.get("_size", 50)
            count = meta.get("_count", len(items))
            total = meta.get("_total", len(items))
            if count < size or page * size >= total:
                break
            page += 1

    @staticmethod
    def _iter_video_urls(data):
        if isinstance(data, dict):
            for v in data.values():
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, list):
            for v in data:
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, str) and data.startswith("http"):
            yield data

    def _rich_preview(self, pwd_id, stoken, fid, fid_token):
        headers = {
            "User-Agent": GUEST_UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://vt.quark.cn/",
            "Origin": "https://vt.quark.cn",
            "x-clouddrive-st": "null",
        }
        params = {
            "fid": fid, "fid_token": fid_token,
            "fr": "h5", "pr": "ucpro",
            "pwd_id": pwd_id, "stoken": stoken,
        }
        budget = max(1.5, float(getattr(self, "preview_budget", 8.0) or 8.0))
        try:
            r = self.session.get(self.RICH_PREVIEW_URL, params=params,
                                 headers=headers, timeout=min(6.0, budget * 0.6))
            if "text/html" in r.headers.get("Content-Type", "").lower():
                return ""
            d = r.json()
            if d.get("code") != 0:
                return ""
            return (d.get("data") or {}).get("download_url") or ""
        except Exception:
            return ""

    def _video_preview(self, pwd_id, stoken, fid, fid_token):
        fallback_m3u8 = ""
        budget = max(1.5, float(getattr(self, "preview_budget", 8.0) or 8.0))
        deadline = time.time() + budget
        for base, fr, site in self.VIDEO_ATTEMPTS:
            left = deadline - time.time()
            if left < 0.8:
                break
            headers = {
                "User-Agent": GUEST_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": site + "/",
                "Origin": site,
                "x-clouddrive-st": "null",
            }
            params = {
                "fid": fid, "fid_token": fid_token,
                "fr": fr, "pr": "ucpro",
                "pwd_id": pwd_id, "stoken": stoken,
                "resolution": "low,normal,high,super,2k,4k",
                "supports": "fmp4,m3u8,dolby_vision",
            }
            try:
                per_to = max(1.2, min(5.0, deadline - time.time()))
                r = self.session.get(base + "/share/sharepage/video/preview",
                                     params=params, headers=headers, timeout=per_to)
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                data = d.get("data") or {}
                for v in self._iter_video_urls(data):
                    if "drive.quark.cn" in v or "dl-c-" in v:
                        if ".m3u8" not in v.lower():
                            return v
                        if not fallback_m3u8:
                            fallback_m3u8 = v
            except Exception:
                continue
        return fallback_m3u8

    def _warm_session(self, pwd_id, stoken):
        names = set()
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                names = set(ck.keys())
            else:
                names = {c.name for c in ck}
        except Exception:
            pass
        if "__pugs" in names:
            return
        try:
            self._walk(pwd_id, stoken, "0", [], depth=0, limit=1)
        except Exception:
            pass

    def _file_download(self, pwd_id, stoken, fid, fid_token):
        self._warm_session(pwd_id, stoken)
        body = {"fids": [fid], "fids_token": [fid_token], "pwd_id": pwd_id, "stoken": stoken}
        url = f"{self.PC_API}/file/download?pr={self.DL_PR}&fr=pc"
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}
        arr = data.get("data") or []
        if not arr:
            return {}
        it = arr[0]
        dl = it.get("download_url", "") or ""
        if not dl:
            return {}
        h = {"User-Agent": PC_UA, "Accept-Encoding": "identity", "Referer": "https://pan.quark.cn"}
        ck = self.cookie_header()
        if ck:
            h["Cookie"] = ck
        return {"url": dl, "size": int(it.get("size") or 0),
                "name": it.get("file_name", ""), "headers": h}

    def download_info(self, pwd_id, fid, fid_token):
        try:
            stoken = self._get_stoken(pwd_id) or ""
        except Exception:
            stoken = ""
        if not stoken:
            return {}
        if self.cookie:
            res = self._file_download(pwd_id, stoken, fid, fid_token)
            if res.get("url"):
                return res
        dl = self._rich_preview(pwd_id, stoken, fid, fid_token)
        if not dl:
            dl = self._video_preview(pwd_id, stoken, fid, fid_token)
        if dl:
            return {"url": dl, "size": 0, "name": "", "headers": self._cdn_clean_headers()}
        if not self.cookie:
            return self._file_download(pwd_id, stoken, fid, fid_token)
        return {}

    def download_url_anon(self, pwd_id, fid, fid_token):
        return self.download_info(pwd_id, fid, fid_token).get("url", "") or ""

    def play_anonymous(self, pwd_id, fid, fid_token):
        info = self.download_info(pwd_id, fid, fid_token)
        dl = info.get("url", "") or ""
        if not dl:
            return {"parse": 0, "url": "", "header": self._headers()}
        return {"parse": 0, "url": dl, "header": info.get("headers") or self._cdn_clean_headers()}

    def stream_alive(self, dl, timeout=6, headers=None):
        if not dl:
            return False
        h = dict(headers or self._cdn_clean_headers())
        h["Range"] = "bytes=0-0"
        try:
            try:
                r = requests.get(dl, headers=h, stream=True, timeout=timeout)
            except TypeError:
                r = requests.get(dl, headers=h, timeout=timeout)
            ok = r.status_code in (200, 206)
            try:
                r.close()
            except Exception:
                pass
            return ok
        except Exception:
            return False


_LSP_TL = threading.local()


class LocalStreamProxy:
    _inst = None
    _tls_ctx = None
    _tls_lock = threading.Lock()

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def __init__(self):
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = threading.Lock()
        self.thread = 12
        self.min_thread = 2
        self.max_thread = 32
        self.block = 1 << 20
        self.preload = 8 << 20
        self.cache_max = 64 << 20
        self.hedge_ms = 1.2
        self.start_thread = 2
        self.warm_bytes = 2 << 20
        self.warm_delay = 2.5
        self.edge_race = True
        self.log_on = True
        self._pool = ThreadPoolExecutor(max_workers=96)
        self._warm_pool = ThreadPoolExecutor(max_workers=2)
        self._hosts = {}
        self._hosts_lock = threading.Lock()
        self._stat_lock = threading.Lock()
        self._stat = {"t0": time.time(), "bytes": 0, "last": 0.0, "conn": 0}

    def _ensure_server(self):
        if self._srv is not None:
            return True
        try:
            import http.server as _hs
            import socketserver as _ss
            outer = self

            class _Handler(_hs.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"
                timeout = 30

                def log_message(self, *a):
                    pass

                def do_HEAD(self):
                    self.do_GET()

                def do_GET(self):
                    outer._handle(self)

            class _Server(_ss.ThreadingMixIn, _hs.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True

                def handle_error(self, request, client_address):
                    pass

            self._srv = _Server(("127.0.0.1", 0), _Handler)
            self._port = self._srv.server_address[1]
            threading.Thread(target=self._srv.serve_forever,
                             kwargs={"poll_interval": 0.3}, daemon=True).start()
            return True
        except Exception:
            self._srv = None
            return False

    def base_url(self):
        return "http://127.0.0.1:%d" % self._port

    def register(self, url, headers=None, size=0, refresh=None):
        if not url or not self._ensure_server():
            return ""
        it = {"url": url, "headers": dict(headers or {}), "size": int(size or 0),
              "refresh": refresh, "cache": {}, "corder": [], "csize": 0, "busy": {}}
        with self._lock:
            self._seq += 1
            sid = os.urandom(8).hex()
            self._items[sid] = it
            if len(self._items) > 96:
                for k in list(self._items.keys())[:48]:
                    self._items.pop(k, None)
        self._start_warm(it)
        return sid

    @staticmethod
    def _tls():
        if LocalStreamProxy._tls_ctx is None:
            with LocalStreamProxy._tls_lock:
                if LocalStreamProxy._tls_ctx is None:
                    LocalStreamProxy._tls_ctx = _lsp_ssl.create_default_context()
        return LocalStreamProxy._tls_ctx

    @staticmethod
    def _split(url):
        u = _lsp_urlsplit(url)
        scheme = (u.scheme or "https").lower()
        host = u.hostname or ""
        port = u.port or (443 if scheme == "https" else 80)
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        return scheme, host, port, path

    def _conn(self, url):
        scheme, host, port, _p = self._split(url)
        key = (scheme, host, port)
        c = getattr(_LSP_TL, "c", None)
        if c is not None and getattr(_LSP_TL, "k", None) == key:
            return c
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        sock = None
        if self.edge_race:
            sock = self._connect_fast(host, port, scheme == "https")
        if sock is not None:
            c = _lsp_http.HTTPConnection(host, port, timeout=30)
            c.sock = sock
        elif scheme == "https":
            c = _lsp_http.HTTPSConnection(host, port, timeout=30, context=self._tls())
        else:
            c = _lsp_http.HTTPConnection(host, port, timeout=30)
        _LSP_TL.c = c
        _LSP_TL.k = key
        try:
            with self._stat_lock:
                self._stat["conn"] += 1
        except Exception:
            pass
        return c

    @staticmethod
    def _probe_ips(host, port):
        ips, seen = [], set()
        try:
            for info in socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM):
                ip = info[4][0]
                if ip and ip not in seen:
                    seen.add(ip)
                    ips.append(ip)
        except Exception:
            return []
        ips = ips[:8]
        if not ips:
            return []

        def one(ip):
            t0 = time.time()
            s = None
            try:
                s = socket.create_connection((ip, port), timeout=1.2)
                return (time.time() - t0, ip)
            except Exception:
                return (9.0, ip)
            finally:
                if s is not None:
                    try:
                        s.close()
                    except Exception:
                        pass

        out = []
        try:
            with ThreadPoolExecutor(max_workers=len(ips)) as ex:
                out = [r for r in ex.map(one, ips) if r[0] < 9.0]
        except Exception:
            out = []
        out.sort()
        return [ip for _d, ip in out]

    def _rank_edges(self, host, port):
        now = time.time()
        with self._hosts_lock:
            ent = self._hosts.get(host)
            if ent and now - ent[0] < 900:
                return ent[1]
            ips = self._probe_ips(host, port)
            self._hosts[host] = (time.time(), ips)
            return ips

    def _connect_fast(self, host, port, tlsize):
        try:
            ips = self._rank_edges(host, port)[:3]
        except Exception:
            ips = []
        for ip in ips:
            s = None
            try:
                s = socket.create_connection((ip, port), timeout=3.0)
                try:
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except Exception:
                    pass
                if tlsize:
                    s = self._tls().wrap_socket(s, server_hostname=host)
                return s
            except Exception:
                if s is not None:
                    try:
                        s.close()
                    except Exception:
                        pass
        return None

    def _note_bytes(self, n):
        try:
            with self._stat_lock:
                self._stat["bytes"] += int(n)
        except Exception:
            pass

    def _report(self, extra=""):
        if not self.log_on:
            return
        try:
            now = time.time()
            with self._stat_lock:
                dt = now - self._stat["t0"]
                if dt < 3.0:
                    return
                by = self._stat["bytes"]
                mbps = (by - self._stat["last"]) / dt / 1048576.0
                self._stat["last"] = by
                self._stat["t0"] = now
                conns = self._stat["conn"]
            print("[夸克满速] %.2f MB/s  累计%.0fMB  %s" % (mbps, by / 1048576.0, extra))
        except Exception:
            pass

    @staticmethod
    def _drop():
        c = getattr(_LSP_TL, "c", None)
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        _LSP_TL.c = None
        _LSP_TL.k = None

    def _maybe_refresh(self, it):
        if not it.get("refresh"):
            return False
        lock = it.setdefault("_rlock", threading.Lock())
        with lock:
            if time.time() - it.get("_refreshed_at", 0) < 15:
                return bool(it.get("url"))
            it["_refreshed_at"] = time.time()
            try:
                url, headers = it["refresh"]() or ("", {})
                if url:
                    it["url"] = url
                    it["headers"] = dict(headers or {})
                    return True
            except Exception:
                pass
            return False

    def _fetch_block(self, it, start, end, meta_out=None):
        sh = int(it.get("shift") or 0)
        want = end - start + 1
        if want <= 0:
            return b""
        for attempt in range(4):
            url = it.get("url") or ""
            if not url:
                return b""
            try:
                for _hop in range(4):
                    h = dict(it.get("headers") or {})
                    h["Range"] = "bytes=%d-%d" % (start + sh, end + sh)
                    h["Accept-Encoding"] = "identity"
                    h.setdefault("User-Agent", "Mozilla/5.0")
                    _scheme, _host, _port, path = self._split(url)
                    c = self._conn(url)
                    c.request("GET", path, headers=h)
                    r = c.getresponse()
                    if r.status in (301, 302, 303, 307, 308):
                        loc = r.getheader("Location") or ""
                        try:
                            r.read(4096)
                        except Exception:
                            pass
                        self._drop()
                        if not loc:
                            break
                        if loc.startswith("//"):
                            loc = _scheme + ":" + loc
                        elif loc.startswith("/"):
                            loc = "%s://%s:%d%s" % (_scheme, _host, _port, loc)
                        elif not loc.startswith("http"):
                            break
                        url = loc
                        continue
                    if r.status not in (200, 206):
                        try:
                            r.read(8192)
                        except Exception:
                            pass
                        self._drop()
                        if r.status in (403, 429):
                            try:
                                self.thread = max(int(self.min_thread or 8), int(self.thread * 0.7))
                            except Exception:
                                pass
                            time.sleep(0.25 * (attempt + 1))
                            continue
                        if self._maybe_refresh(it):
                            break
                        if attempt < 2 and self.edge_race:
                            with self._hosts_lock:
                                self._hosts.pop(_host, None)
                        break
                    buf, got = [], 0
                    if meta_out is not None:
                        try:
                            m = re.search(r"/(\d+)\s*$", r.getheader("Content-Range") or "")
                            if m:
                                meta_out["total"] = int(m.group(1))
                            ct = r.getheader("Content-Type")
                            if ct:
                                meta_out["ctype"] = ct
                        except Exception:
                            pass
                    while got < want:
                        d = r.read(min(262144, want - got))
                        if not d:
                            break
                        buf.append(d)
                        got += len(d)
                    if got >= want:
                        out = b"".join(buf)[:want]
                        self._note_bytes(len(out))
                        return out
                    self._drop()
                    break
            except Exception:
                self._drop()
                if attempt < 2 and self._maybe_refresh(it):
                    continue
        return b""

    def _probe_meta(self, it):
        """首块快速起播版：一次 Range 0-511 同时拿 shift / ctype / 总大小（原来要 sniff + size 两次请求）。
        失败不会把 _sniffed 锁死，后续还会重试。"""
        lock = it.setdefault("_slock", threading.Lock())
        with lock:
            if it.get("_probed"):
                return it
            meta = {}
            head = b""
            try:
                head = self._fetch_block(it, 0, 511, meta_out=meta) or b""
            except Exception:
                head = b""
            if head:
                it["_head"] = head[:512]
                shift, ctype = self._sniff_head(head, it.get("url") or "")
                it["shift"] = shift
                it["ctype"] = meta.get("ctype") or ctype
                if meta.get("total"):
                    it["size"] = int(meta["total"])
                it["_sniffed"] = True
                it["_probed"] = True
        return it

    def _total_size(self, it):
        if it.get("size"):
            return it["size"]
        self._probe_meta(it)
        if it.get("size"):
            return it["size"]
        # 兜底：Range 0-0 只取 Content-Range 总长
        lock = it.setdefault("_slock", threading.Lock())
        with lock:
            if it.get("size"):
                return it["size"]
            sh = int(it.get("shift") or 0)
            url = it.get("url") or ""
            try:
                h = dict(it.get("headers") or {})
                h["Range"] = "bytes=%d-%d" % (sh, sh)
                h["Accept-Encoding"] = "identity"
                h.setdefault("User-Agent", "Mozilla/5.0")
                _scheme, _host, _port, path = self._split(url)
                c = self._conn(url)
                c.request("GET", path, headers=h)
                r = c.getresponse()
                m = re.search(r"/(\d+)\s*$", r.getheader("Content-Range") or "")
                if m:
                    it["size"] = int(m.group(1))
                ct = r.getheader("Content-Type")
                if ct:
                    it["ctype"] = ct
                try:
                    r.read(4096)
                except Exception:
                    pass
                self._drop()
            except Exception:
                self._drop()
        return it.get("size") or 0

    @staticmethod
    def _parse_range(hdr, total):
        start, end = 0, (total - 1 if total else 0)
        if hdr:
            m = re.search(r"bytes=(\d*)-(\d*)", hdr)
            if m:
                s, e = m.group(1), m.group(2)
                if s == "" and e:
                    n = int(e)
                    start = max(0, total - n)
                    end = total - 1
                else:
                    start = int(s or 0)
                    end = int(e) if e else (total - 1 if total else start)
        if total and end >= total:
            end = total - 1
        if end < start:
            end = start
        return start, end

    def _sniff(self, it):
        self._probe_meta(it)

    @staticmethod
    def _sniff_head(head, url):
        shift, ctype = 0, ""
        if head:
            i = head.find(b"\x1a\x45\xdf\xa3", 0, 48)
            j = head.find(b"ftyp", 0, 48)
            if j >= 4 and not (8 <= int.from_bytes(head[j - 4:j], "big") <= 64):
                j = -1
            if i >= 0 and (j < 4 or i <= j - 4):
                shift, ctype = i, "video/x-matroska"
            elif j >= 4:
                shift = j - 4
                ctype = "video/quicktime" if head[j + 4:j + 6] == b"qt" else "video/mp4"
            elif head[:3] == b"FLV":
                ctype = "video/x-flv"
            elif len(head) >= 377 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47:
                ctype = "video/mp2t"
            elif head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
                ctype = "audio/mpeg"
        if not ctype:
            ctype = LocalStreamProxy._ext_mime(url)
        return shift, ctype

    @staticmethod
    def _ext_mime(url):
        ext = os.path.splitext((url or "").split("?")[0].lower())[1]
        return {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".flv": "video/x-flv",
                ".ts": "video/mp2t", ".m3u8": "application/vnd.apple.mpegurl",
                ".avi": "video/x-msvideo", ".mov": "video/quicktime"}.get(ext, "video/mp4")

    def _fetch_range(self, it, start, end):
        return self._fetch_block(it, start, end)

    def _chunk(self, off):
        try:
            base = int(self.block or (1 << 20))
        except Exception:
            base = 1 << 20
        if base > (512 << 10):
            if off < (1 << 20):
                return 256 << 10
            if off < (6 << 20):
                return base // 2
        return max(64 << 10, base)

    def _cache_put(self, it, p, d):
        cache = it.get("cache")
        if cache is None or p in cache:
            return
        cache[p] = d
        it["csize"] = it.get("csize", 0) + len(d)
        order = it.setdefault("corder", [])
        order.append(p)
        cap = max(4 << 20, int(self.cache_max or (24 << 20)))
        while it["csize"] > cap and order:
            k = order.pop(0)
            old = cache.pop(k, None)
            if old is not None:
                it["csize"] -= len(old)

    def _queue_block(self, it, p, b, pool=None):
        hit = it.get("cache", {}).get(p)
        if hit is not None and len(hit) == b - p + 1:
            return None
        busy = it.setdefault("busy", {})
        cur = busy.get(p)
        if cur is not None and cur[0] == b:
            return cur[1]
        f = (pool or self._pool).submit(self._fetch_block, it, p, b)
        busy[p] = (b, f)

        def _done(ff, p=p, b=b):
            try:
                d = ff.result()
            except Exception:
                d = b""
            if d and len(d) == b - p + 1:
                self._cache_put(it, p, d)
            cur2 = busy.get(p)
            if cur2 is not None and cur2[1] is ff:
                busy.pop(p, None)

        f.add_done_callback(_done)
        return f

    def _start_warm(self, it):
        """首块快速起播版：预热延后 warm_delay 秒、只热前 warm_bytes（默认 2MB）、单独 2 线程池。
        原来一 register 就并发 ~32 个 1MB 块，和播放器首块抢带宽，是起播慢的大头。"""
        if it.get("warm") or int(self.warm_bytes or 0) <= 0:
            return
        it["warm"] = True

        def run():
            try:
                dly = float(self.warm_delay or 0)
                if dly > 0:
                    time.sleep(dly)
                self._sniff(it)
                total = self._total_size(it) - int(it.get("shift") or 0)
                if total <= 0:
                    return
                top = min(total, int(self.warm_bytes or 0))
                jobs, p = [], 0
                while p < top:
                    b = min(top - 1, p + self._chunk(p) - 1)
                    jobs.append((p, b))
                    p = b + 1
                for a, b in jobs:
                    self._queue_block(it, a, b, pool=self._warm_pool)
            except Exception:
                pass

        try:
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            pass

    def _pump(self, it, handler, start, end):
        total = end - start + 1
        if total <= 0:
            return True
        wfile = handler.wfile
        bounds, pos = [], start
        while pos <= end:
            b = min(end, pos + self._chunk(pos - start) - 1)
            bounds.append((pos, b))
            pos = b + 1
        n = len(bounds)
        lo = max(2, int(self.min_thread or 16))
        hi = max(lo, int(self.max_thread or 160))
        W = max(lo, min(hi, int(self.thread or 12)))
        # 首块快速起播版：从 start_thread（默认 2）个小并发起步，0.5s 一档放大到 W
        start_w = max(1, min(W, int(getattr(self, "start_thread", 2) or 2)))
        win = start_w
        cache = it.setdefault("cache", {})
        pending = {}
        idx = 0
        good = 0
        st = {"slow": 0, "hedges": 0}
        t_last = time.time()
        t_ramp = t_last
        b_last = 0

        def push(i):
            p, b = bounds[i]
            hit = cache.get(p)
            if hit is not None and len(hit) == b - p + 1:
                pending[p] = hit
                return
            pending[p] = self._queue_block(it, p, b)

        def take(v, p, b):
            want = b - p + 1
            if isinstance(v, bytes):
                return v if len(v) == want else b""
            if v is None:
                v = self._queue_block(it, p, b)
            if v is None:
                v = self._pool.submit(self._fetch_block, it, p, b)
            t0 = time.time()
            d = b""
            if self.hedge_ms and self.hedge_ms > 0:
                try:
                    d = v.result(timeout=float(self.hedge_ms))
                except Exception:
                    d = b""
            if d and len(d) == want:
                st["slow"] = 0
                return d
            spent = time.time() - t0
            if (self.hedge_ms and self.hedge_ms > 0 and st["hedges"] < 3
                    and (st["slow"] >= 2 or spent > float(self.hedge_ms) * 3)):
                st["hedges"] += 1
                try:
                    alt = self._pool.submit(self._fetch_block, it, p, b)
                    try:
                        d = alt.result(timeout=10)
                    except Exception:
                        d = b""
                finally:
                    st["hedges"] -= 1
                if d and len(d) == want:
                    return d
            try:
                d = v.result(timeout=25)
            except Exception:
                d = b""
            if d and len(d) == want:
                st["slow"] = st["slow"] + 1
                return d
            return b""

        look = min(n, win)
        while idx < look:
            push(idx)
            idx += 1

        ok = True
        for k in range(n):
            p, b = bounds[k]
            v = pending.pop(p, None)
            if v is None:
                hit = cache.get(p)
                if hit is not None and len(hit) == b - p + 1:
                    v = hit
                else:
                    v = self._queue_block(it, p, b)
            d = take(v, p, b)
            if not d:
                ok = False
                break
            try:
                wfile.write(d)
                wfile.flush()
            except Exception:
                ok = False
                break
            good += len(d)
            while idx < n and len(pending) < look:
                push(idx)
                idx += 1
            now = time.time()
            # 首块快速起播版：起播窗口 2 → 3 → 4 → 6 → 9 → 12 逐档放大，不再「越慢越加并发」
            if win < W and now - t_ramp >= 0.5:
                win = min(W, win + max(1, win // 2))
                t_ramp = now
                look = min(n, win)
                while idx < n and len(pending) < look:
                    push(idx)
                    idx += 1
            if now - t_last >= 1.0:
                spd = (good - b_last) / max(0.2, now - t_last)
                t_last, b_last = now, good
                buf = int(it.get("csize") or 0)
                if buf > int(self.cache_max * 0.85) and win > max(1, start_w):
                    win = max(1, int(win * 0.8))
                    look = min(n, win)
                it["_spd"] = spd
                self._report("播放%.1fMB/s 并发%d/%d 缓冲%dMB" % (spd / 1048576.0, win, W, buf >> 20))
        return ok

    @staticmethod
    def _empty(handler, code):
        try:
            handler.send_response(code)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
        except Exception:
            pass

    def _handle(self, handler):
        try:
            path = handler.path.split("?")[0].strip("/")
            parts = path.split("/")
            if len(parts) != 2 or parts[0] not in ("s", "probe"):
                self._empty(handler, 404)
                return
            mode, sid = parts
            with self._lock:
                it = self._items.get(sid)
            if not it:
                self._empty(handler, 404)
                return
            if mode == "probe":
                # 首块快速起播版：探活复用 _probe_meta 已缓存的头部，不再额外发一次 Range 0-255
                self._probe_meta(it)
                body = (it.get("_head") or b"")[:256]
                if not body:
                    body = self._fetch_range(it, 0, 255)
                handler.send_response(200 if body else 502)
                handler.send_header("Content-Type", "application/octet-stream")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                if body:
                    handler.wfile.write(body)
                return
            self._sniff(it)
            total = self._total_size(it) - int(it.get("shift") or 0)
            if total <= 0:
                self._empty(handler, 502)
                return
            raw = handler.headers.get("Range") or ""
            first = re.search(r"bytes=(\d+)", raw)
            if first and total and int(first.group(1)) >= total:
                handler.send_response(416)
                handler.send_header("Content-Range", "bytes */%d" % total)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            start, end = self._parse_range(raw, total)
            length = end - start + 1
            has_range = bool(handler.headers.get("Range"))
            handler.send_response(206 if has_range else 200)
            handler.send_header("Content-Type", it.get("ctype") or self._ext_mime(it.get("url") or ""))
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Content-Length", str(length))
            if has_range:
                handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
            handler.end_headers()
            if handler.command == "HEAD":
                return
            if not self._pump(it, handler, start, end):
                handler.close_connection = True
        except Exception:
            try:
                handler.send_response(500)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
            except Exception:
                pass


FILTERS_WEBSHARE = {
    "cateId": [{"n": "电影", "v": "1"}, {"n": "剧集", "v": "2"}, {"n": "综艺", "v": "3"},
               {"n": "动漫", "v": "4"}, {"n": "纪录片", "v": "5"}, {"n": "短剧", "v": "26"}],
    "class": [{"n": "全部", "v": ""}, {"n": "Netflix", "v": "Netflix"},
              {"n": "惊悚", "v": "惊悚"}, {"n": "悬疑", "v": "悬疑"}, {"n": "剧情", "v": "剧情"},
              {"n": "灾难", "v": "灾难"}, {"n": "冒险", "v": "冒险"}, {"n": "动作", "v": "动作"},
              {"n": "科幻", "v": "科幻"}, {"n": "喜剧", "v": "喜剧"}, {"n": "爱情", "v": "爱情"},
              {"n": "奇幻", "v": "奇幻"}, {"n": "恐怖", "v": "恐怖"}, {"n": "战争", "v": "战争"},
              {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"}, {"n": "古装", "v": "古装"},
              {"n": "武侠", "v": "武侠"}, {"n": "权谋", "v": "权谋"}, {"n": "家庭", "v": "家庭"},
              {"n": "历史", "v": "历史"}, {"n": "传记", "v": "传记"}, {"n": "警匪", "v": "警匪"},
              {"n": "江湖", "v": "江湖"}, {"n": "职场", "v": "职场"}, {"n": "音乐", "v": "音乐"},
              {"n": "歌舞", "v": "歌舞"}, {"n": "运动", "v": "运动"}, {"n": "励志", "v": "励志"},
              {"n": "同xing", "v": "同xing"}, {"n": "换身", "v": "换身"}],
    "area": [{"n": "全部", "v": ""}, {"n": "大陆", "v": "大陆"}, {"n": "香港", "v": "香港"},
             {"n": "台湾", "v": "台湾"}, {"n": "美国", "v": "美国"}, {"n": "韩国", "v": "韩国"},
             {"n": "日本", "v": "日本"}, {"n": "英国", "v": "英国"}, {"n": "泰国", "v": "泰国"},
             {"n": "法国", "v": "法国"}, {"n": "印度", "v": "印度"}, {"n": "西班牙", "v": "西班牙"},
             {"n": "俄罗斯", "v": "俄罗斯"}, {"n": "加拿大", "v": "加拿大"},
             {"n": "澳大利亚", "v": "澳大利亚"}, {"n": "意大利", "v": "意大利"},
             {"n": "德国", "v": "德国"}, {"n": "其他", "v": "其他"}],
    "year": [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(2026, 1999, -1)],
    "by": [{"n": "最新", "v": "time"}, {"n": "最热", "v": "hits"}, {"n": "高分好评", "v": "score"}],
}

FILTERS_WOGG = {
    "cateId": [{"n": "综艺", "v": "zongyi"}, {"n": "动漫", "v": "dongman"},
               {"n": "纪录片", "v": "jilupian"}],
    "class": [{"n": "全部", "v": ""}, {"n": "动作", "v": "动作"}, {"n": "喜剧", "v": "喜剧"},
              {"n": "爱情", "v": "爱情"}, {"n": "科幻", "v": "科幻"}, {"n": "恐怖", "v": "恐怖"},
              {"n": "剧情", "v": "剧情"}, {"n": "战争", "v": "战争"}, {"n": "警匪", "v": "警匪"},
              {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"}, {"n": "奇幻", "v": "奇幻"},
              {"n": "武侠", "v": "武侠"}, {"n": "冒险", "v": "冒险"}, {"n": "枪战", "v": "枪战"},
              {"n": "悬疑", "v": "悬疑"}, {"n": "惊悚", "v": "惊悚"}, {"n": "经典", "v": "经典"},
              {"n": "青春", "v": "青春"}, {"n": "文艺", "v": "文艺"}, {"n": "古装", "v": "古装"},
              {"n": "历史", "v": "历史"}, {"n": "运动", "v": "运动"}, {"n": "纪录片", "v": "纪录片"}],
    "area": [{"n": "全部", "v": ""}, {"n": "大陆", "v": "大陆"}, {"n": "香港", "v": "香港"},
             {"n": "台湾", "v": "台湾"}, {"n": "美国", "v": "美国"}, {"n": "法国", "v": "法国"},
             {"n": "英国", "v": "英国"}, {"n": "日本", "v": "日本"}, {"n": "韩国", "v": "韩国"},
             {"n": "德国", "v": "德国"}, {"n": "泰国", "v": "泰国"}, {"n": "印度", "v": "印度"},
             {"n": "意大利", "v": "意大利"}, {"n": "西班牙", "v": "西班牙"},
             {"n": "加拿大", "v": "加拿大"}, {"n": "其他", "v": "其他"}],
    "year": [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(2026, 1999, -1)],
    "by": [{"n": "最新", "v": "time"}, {"n": "最热", "v": "hits"}, {"n": "高分好评", "v": "score"}],
}

WOGG_CATS = [{"n": "玩偶电影", "v": "1"}, {"n": "玩偶剧集", "v": "2"},
             {"n": "动漫", "v": "3"}, {"n": "综艺", "v": "4"},
             {"n": "音乐", "v": "5"}, {"n": "短漫剧", "v": "6"}]

CAT_ALIASES = {
    "1":  ("电影", "影片"),
    "2":  ("剧集", "电视剧", "连续剧"),
    "3":  ("综艺", "娱乐"),
    "4":  ("动漫", "动画", "卡通"),
    "5":  ("纪录片", "纪录"),
    "26": ("短剧", "微短剧"),
}
_CAT_SKIP_PREFIX = ("更多", "全部", "查看", "首页")


def maccms_categories(site):
    if site["type"] == "wogg":
        return FILTERS_WOGG["cateId"]
    return FILTERS_WEBSHARE["cateId"]


def webshare_type_map(site):
    if "_typemap" in site:
        return site["_typemap"]
    tmap = None
    try:
        _ensure_url(site)
        pairs = []
        for path in ("/", "/index.php/vod/show/id/1.html"):
            try:
                html = http_get(site["session"], site["url"] + path, timeout=8)
            except Exception:
                continue
            if BeautifulSoup is not None:
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.select("a[href*='/vod/type/id/'], a[href*='/vod/show/id/']"):
                    m = re.search(r"/id/(\d+)", a.get("href", ""))
                    name = (a.get("title") or a.get_text(strip=True) or "").strip()
                    if m and name:
                        pairs.append((m.group(1), name))
            else:
                for m in re.finditer(r'<a[^>]*href="[^"]*/vod/(?:type|show)/id/(\d+)[^"]*"[^>]*>(.*?)</a>',
                                     html, re.S):
                    name = re.sub(r"<[^>]+>", "", m.group(2)).strip()
                    if name:
                        pairs.append((m.group(1), name))
            if pairs:
                break
        clean, seen = [], set()
        for rid, name in pairs:
            name = name.replace("\xa0", "").replace("&nbsp;", "").strip()
            if not name or name.startswith(_CAT_SKIP_PREFIX) or (rid, name) in seen:
                continue
            seen.add((rid, name))
            clean.append((rid, name))
        if clean:
            tmap = {}
            for std, aliases in CAT_ALIASES.items():
                for rid, name in clean:
                    if any(a in name for a in aliases):
                        tmap.setdefault(std, rid)
                        break
            if not tmap:
                ids = {rid for rid, _ in clean}
                if {"1", "2", "3", "4"} <= ids:
                    tmap = {"1": "1", "2": "2", "3": "3", "4": "4"}
    except Exception:
        tmap = None
    site["_typemap"] = tmap
    return tmap


def resolve_webshare_cat(site, std_id):
    tmap = webshare_type_map(site)
    if tmap is None:
        return str(std_id)
    return tmap.get(str(std_id))


def maccms_category_url(site, cat_id, pg, extend):
    extend = extend or {}
    cls = quote(extend.get("class", "") or "")
    area = quote(extend.get("area", "") or "")
    year = extend.get("year", "") or ""
    by = extend.get("by", "") or ""
    if site["type"] == "wogg":
        return f"{site['url']}/vodshow/{cat_id}-{area}-{by}-{cls}-----{pg}---{year}.html"
    if cls or area or year or by:
        u = f"{site['url']}/index.php/vod/show"
        if area:
            u += f"/area/{area}"
        if by:
            u += f"/by/{by}"
        if cls:
            u += f"/class/{cls}"
        u += f"/id/{cat_id}/page/{pg}"
        if year:
            u += f"/year/{year}"
        return u + ".html"
    return f"{site['url']}/index.php/vod/show/id/{cat_id}/page/{pg}.html"


def maccms_parse_list(site, html):
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    vods = []
    for item in soup.select(".module-item"):
        link = item.select_one(".module-item-pic a") or item.select_one("a")
        if link is None and item.name == "a" and item.get("href"):
            link = item
        title = item.select_one(".module-item-title") or item.select_one(".module-poster-item-title")
        pic = item.select_one(".module-item-pic img") or item.select_one("img")
        remark = item.select_one(".module-item-text") or item.select_one(".module-item-note")
        if link and (title or link.get("title")):
            vods.append({
                "vod_id": _to_detail_url(_abs(site["url"], link.get("href", ""))),
                "vod_name": (title.get_text(strip=True) if title else "") or link.get("title", ""),
                "vod_pic": (pic.get("data-src") or pic.get("data-original") or pic.get("src")) if pic else "",
                "vod_remarks": remark.get_text(strip=True) if remark else "",
            })
    if not vods:
        for item in soup.select(".module-card-item, .module-search-item, .module-items .module-item"):
            link = item.select_one("a")
            pic = item.select_one("img")
            if link and link.get("href"):
                name = link.get("title") or (pic.get("alt") if pic else "") or link.get_text(strip=True)
                vods.append({"vod_id": _to_detail_url(_abs(site["url"], link["href"])),
                             "vod_name": name,
                             "vod_pic": (pic.get("data-src") or pic.get("src")) if pic else "",
                             "vod_remarks": ""})
    return vods


def maccms_category_html(site, tid, pg, extend):
    cat_id = (extend or {}).get("cateId") or maccms_categories(site)[0]["v"]
    if site["type"] == "webshare":
        cat_id = resolve_webshare_cat(site, cat_id)
        if cat_id is None:
            return []
    html = http_get(site["session"], maccms_category_url(site, cat_id, pg, extend or {}))
    return maccms_parse_list(site, html)


def maccms_search(site, key, pg):
    if site["type"] == "wogg":
        url = f"{site['url']}/vodsearch/-------------.html?wd={quote(key)}&submit="
        html = http_get(site["session"], url)
        return maccms_parse_list(site, html)
    url = f"{site['url']}/index.php/vod/search/page/{pg}/wd/{quote(key)}.html"
    html = http_get(site["session"], url)
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    vods = []
    for card in soup.select(".module-search-item"):
        link = card.select_one("a")
        title = card.select_one("h3") or card.select_one(".module-item-title")
        pic = card.select_one("img")
        remark = card.select_one(".video-info-aux") or card.select_one(".module-item-text")
        if link and title:
            vods.append({
                "vod_id": _to_detail_url(_abs(site["url"], link.get("href", ""))),
                "vod_name": title.get_text(strip=True),
                "vod_pic": (pic.get("data-src") or pic.get("src")) if pic else "",
                "vod_remarks": remark.get_text(strip=True) if remark else "",
            })
    if not vods:
        vods = maccms_parse_list(site, html)
    return vods


def maccms_detail_pans(site, detail_url):
    html = http_get(site["session"], _to_detail_url(detail_url), timeout=10)
    found = {}
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for row in soup.select(".module-row-text"):
            link_elem = row.select_one("[data-clipboard-text]")
            if link_elem:
                url = link_elem.get("data-clipboard-text", "")
                for name, rx in PAN_RES:
                    if rx.search(url):
                        found.setdefault(name, [])
                        if url not in found[name]:
                            found[name].append(url)
    if not found:
        found = _extract_pans(html)
    return found, html


_HOST_RE = re.compile(r"^https?://[^/]+")


def detail_pans_failover(site, detail_url):
    try:
        return maccms_detail_pans(site, detail_url)
    except Exception as first:
        m = _HOST_RE.match(detail_url or "")
        if m:
            for u in site["site"]:
                if u == m.group(0):
                    continue
                try:
                    res = maccms_detail_pans(site, u + detail_url[m.end():])
                    site["url"] = u
                    return res
                except Exception:
                    continue
        raise first


def maccms_api_list(site, cat_id, pg):
    try:
        url = (f"{site['url']}/index.php/ajax/data?mid=1&tid={quote(str(cat_id))}"
               f"&page={pg}&limit=20")
        data = json.loads(http_get(site["session"], url, timeout=8))
    except Exception:
        return [], []
    if not isinstance(data, dict) or str(data.get("code")) not in ("1", "200"):
        return [], []
    items = data.get("list") or []
    vods = []
    for it in items:
        name = (it.get("vod_name") or "").strip()
        if not name:
            continue
        link = it.get("detail_link") or ""
        if not link:
            vid = it.get("vod_id")
            link = f"/index.php/vod/detail/id/{vid}.html" if vid else ""
        if not link:
            continue
        pic = it.get("vod_pic") or ""
        if pic and not pic.startswith("http"):
            pic = _abs(site["url"], pic)
        vods.append({"vod_id": _to_detail_url(_abs(site["url"], link)),
                     "vod_name": name,
                     "vod_pic": pic,
                     "vod_remarks": it.get("vod_remarks") or (it.get("vod_time") or "")[:10]})
    return vods, items


def _maccms_api_match(items, cat_id):
    if len(items) < 3:
        return False
    want = str(cat_id)
    hit = 0
    for it in items:
        if str(it.get("type_id")) == want or str(it.get("type_id_1")) == want:
            hit += 1
    return hit >= len(items) * 0.9


def maccms_category(site, tid, pg, extend):
    ext = dict(extend or {})
    cat_id = ext.get("cateId") or maccms_categories(site)[0]["v"]
    if site["type"] == "webshare":
        real = resolve_webshare_cat(site, cat_id)
        if real is None:
            return []
        cache = site.setdefault("_api_ok", {})
        key = str(real)
        if cache.get(key) is not False:
            vods, raw = maccms_api_list(site, real, pg)
            if vods and _maccms_api_match(raw, real):
                cache[key] = True
                return vods
            if pg == 1:
                cache[key] = False
    return maccms_category_html(site, tid, pg, extend)


class Spider(Spider):
    def __init__(self):
        self.sites = {}
        self.quark = None
        self.proxy = None
        self.accel_on = True
        self.fast_filter = True
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._alive_cache = {}
        self._fb_cache = {}
        self._page_cache = {}
        self._detail_cache = {}
        self._proxy_ok_at = 0

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend else (extend or {})
        except Exception:
            ext = {}
        self.sites = {}
        for cfg in SITES:
            site = dict(cfg)
            site["session"] = make_session(WOGG_UA if cfg["type"] == "wogg" else MOBILE_UA)
            site["url"] = cfg["site"][0]
            self.sites[cfg["id"]] = site
        self.quark = QuarkDrive(ext.get("quark_cookie", "") or ext.get("cookie", ""))
        self.proxy = LocalStreamProxy.instance()
        self.accel_on = str(ext.get("accel", "1")).strip().lower() not in ("0", "false", "no", "off")

        def _f(k, d):
            v = ext.get(k, None)
            if v is None or v == "":
                return float(d)
            try:
                return float(v)
            except Exception:
                return float(d)

        try:
            th = int(_f("accel_thread", 12))
        except Exception:
            th = 12
        self.proxy.thread = max(2, min(96, th))
        self.proxy.min_thread = max(2, min(self.proxy.thread, int(_f("accel_min", 2))))
        self.proxy.max_thread = max(self.proxy.thread, min(256, int(_f("accel_max", 32))))
        self.proxy.start_thread = max(1, min(self.proxy.thread, int(_f("accel_start", 2))))
        self.proxy.block = max(64 << 10, int(_f("accel_block", 1) * (1 << 20)))
        self.proxy.warm_bytes = max(0, int(_f("accel_warm", 2) * (1 << 20)))
        self.proxy.warm_delay = max(0.0, _f("accel_warm_delay", 2.5))
        self.proxy.preload = max(1 << 20, int(_f("accel_buffer", 8) * (1 << 20)))
        self.proxy.cache_max = max(self.proxy.preload + (24 << 20), 64 << 20)
        self.proxy.hedge_ms = max(0.0, _f("accel_hedge", 1.2))
        self.proxy.edge_race = str(ext.get("accel_edge", "1")).strip().lower() not in ("0", "false", "no", "off")
        self.proxy.log_on = str(ext.get("accel_log", "1")).strip().lower() not in ("0", "false", "no", "off")
        try:
            self.quark.preview_budget = max(1.5, min(30.0, _f("accel_resolve", 8.0)))
        except Exception:
            pass
        self.fast_filter = str(ext.get("fast", "1")) == "1"
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._alive_cache = {}
        self._fb_cache = {}
        self._page_cache = {}
        self._detail_cache = {}
        self._proxy_ok_at = 0

    def getName(self):
        return "免登录夸克·满速版"

    def _ensure_sites(self):
        if not self.sites:
            self.init("")

    @staticmethod
    def _url_alive(site, url, timeout=3):
        try:
            r = site["session"].head(url, timeout=timeout, allow_redirects=True)
            return r.status_code < (400 if site["type"] == "wogg" else 500)
        except Exception:
            return False

    def _switch_mirror(self, site):
        cur = site.get("url")
        for u in site["site"]:
            if u != cur and self._url_alive(site, u):
                site["url"] = u
                return True
        return False

    def _call(self, site, fn):
        try:
            r = fn()
        except Exception:
            r = None
            if len(site["site"]) > 1 and self._switch_mirror(site):
                try:
                    return fn() or []
                except Exception:
                    return []
            return []
        if r:
            return r
        if len(site["site"]) > 1 and not self._url_alive(site, site["url"]) and self._switch_mirror(site):
            try:
                return fn() or []
            except Exception:
                return []
        return r or []

    def _site_cats(self, site):
        return WOGG_CATS if site["type"] == "wogg" else FILTERS_WEBSHARE["cateId"]

    def _home_list(self):
        # 碎光等壳只读 homeContent.list：六站并发取首个非空分类，限时等待不拖死首页
        try:
            ex = ThreadPoolExecutor(max_workers=len(SITE_IDS))
            futs = [ex.submit(self.categoryContent, tid, 1, False, {}) for tid in SITE_IDS]
            _fwait(futs, timeout=12)
            ex.shutdown(wait=False)
            for f in futs:
                if f.done():
                    try:
                        lst = (f.result() or {}).get("list") or []
                    except Exception:
                        lst = []
                    if lst:
                        return lst[:30]
        except Exception:
            pass
        return []

    def homeContent(self, filter=None):
        self._ensure_sites()
        classes = [{"type_id": s["id"], "type_name": s["name"]} for s in SITES]
        res = {"class": classes}
        if filter:
            filters = {}
            for cfg in SITES:
                site = self.sites[cfg["id"]]
                f = FILTERS_WOGG if cfg["type"] == "wogg" else FILTERS_WEBSHARE
                filters[cfg["id"]] = [
                    {"key": "cateId", "name": "分类", "value": self._site_cats(site)},
                    {"key": "by", "name": "排序", "value": f["by"]},
                    {"key": "class", "name": "类型", "value": f["class"]},
                    {"key": "area", "name": "地区", "value": f["area"]},
                    {"key": "year", "name": "年份", "value": f["year"]},
                    {"key": "quark", "name": "夸克",
                     "value": [{"n": "不限", "v": "0"}, {"n": "仅夸克免登", "v": "1"}]},
                ]
            res["filters"] = filters
        res["list"] = self._home_list()
        return res

    def homeVideoContent(self):
        return {"list": self._home_list()}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._ensure_sites()
        pg = int(pg or 1)
        site = self.sites.get(str(tid))
        if site is None:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 90, "total": 0}
        _ensure_url(site)
        ext = dict(extend or {})
        if not ext.get("cateId"):
            ext["cateId"] = self._site_cats(site)[0]["v"]
        ckey = (site["id"], pg, json.dumps(ext, sort_keys=True, ensure_ascii=False),
                self.fast_filter, bool(self.quark.cookie))
        ent = self._page_cache.get(ckey)
        if ent and time.time() - ent[1] < 300:
            return {"list": [dict(v) for v in ent[0]], "page": pg, "pagecount": 999,
                    "limit": 90, "total": 999999}
        vods = self._call(site, lambda: maccms_category(site, tid, pg, ext))
        if vods and str(ext.get("quark")) == "1":
            vods = self._verify_pan(site, vods, check_play=not self.fast_filter)
        for v in vods:
            v["vod_id"] = site["id"] + "@" + str(v["vod_id"])
        if vods:
            if len(self._page_cache) > 200:
                for k in list(self._page_cache.keys())[:100]:
                    self._page_cache.pop(k, None)
            self._page_cache[ckey] = ([dict(v) for v in vods], time.time())
        return {"list": vods, "page": pg, "pagecount": 999, "limit": 90, "total": 999999}

    def _search_one(self, site, key, pg):
        try:
            _ensure_url(site)
            vods = self._call(site, lambda: maccms_search(site, key, pg))
        except Exception:
            return []
        for v in vods:
            v["vod_id"] = site["id"] + "@" + str(v["vod_id"])
            rk = v.get("vod_remarks") or ""
            v["vod_remarks"] = ("[%s] %s" % (site["name"], rk)).strip()
        return vods

    def searchContent(self, key, quick=False, pg="1"):
        self._ensure_sites()
        pg = int(pg or 1)
        order = [self.sites[i] for i in SITE_IDS]
        ex = ThreadPoolExecutor(max_workers=len(order))
        futs = [ex.submit(self._search_one, s, key, pg) for s in order]
        _fwait(futs, timeout=15)
        ex.shutdown(wait=False)
        out = []
        for f in futs:
            if f.done():
                try:
                    out.extend(f.result())
                except Exception:
                    pass
        return {"list": out}

    def detailContent(self, array):
        self._ensure_sites()
        if not array:
            return {"list": []}
        vod_id = array[0]
        site = None
        if "@" in vod_id:
            sid, real_id = vod_id.split("@", 1)
            site = self.sites.get(sid)
        if site is None:
            pans = {}
            for name, rx in PAN_RES:
                if rx.search(vod_id):
                    pans[name] = [vod_id]
            if not pans:
                return {"list": [{"vod_id": vod_id, "vod_name": vod_id, "vod_pic": "",
                                  "vod_play_from": "直连$$$嗅探$$$解析",
                                  "vod_play_url": "播放$%s$$$播放$%s$$$播放$%s" % (vod_id, vod_id, vod_id)}]}
            return {"list": [self._build_vod(vod_id, vod_id, "", "", pans)]}
        _ensure_url(site)
        ent = self._detail_cache.get(vod_id)
        if ent and time.time() - ent[1] < 600:
            return {"list": [dict(ent[0])]}
        try:
            pans, raw_html = detail_pans_failover(site, real_id)
            soup = BeautifulSoup(raw_html, "html.parser") if BeautifulSoup else None
            title = (soup.select_one("h1") or soup.select_one("title")).get_text(strip=True) if soup else ""
            pic = ""
            content = ""
            if soup:
                img = soup.select_one(".module-item-pic img") or soup.select_one(".video-cover img")
                if img:
                    pic = img.get("data-src") or img.get("src", "")
                info = soup.select_one(".module-info-introduction-content") or soup.select_one(".vod_content")
                content = info.get_text(strip=True) if info else ""
            if not pans:
                vod = {"vod_id": vod_id, "vod_name": title or site["id"], "vod_pic": pic,
                       "vod_content": content,
                       "vod_play_from": "提示",
                       "vod_play_url": "未找到夸克网盘链接$none"}
            else:
                vod = self._build_vod(vod_id, title, pic, content, pans)
            if vod["vod_play_from"] == "提示" and title:
                vod = self._fallback_other_sites(site, vod, title, pans.get("夸克", []))
            if vod["vod_play_from"] != "提示":
                if len(self._detail_cache) > 200:
                    for k in list(self._detail_cache.keys())[:100]:
                        self._detail_cache.pop(k, None)
                self._detail_cache[vod_id] = (dict(vod), time.time())
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    @staticmethod
    def _norm_title(t):
        t = re.sub(r"[\(（\[【]\s*(19|20)\d{2}\s*[\)）\]】]", "", t or "")
        return re.sub(r"[\s\W_]+", "", t).lower()

    def _fallback_other_sites(self, cur, vod, title, tried_links):
        key = self._norm_title(title)
        if not key:
            return vod
        ent = self._fb_cache.get(key)
        if ent and time.time() - ent[1] < 600:
            found = ent[0]
        else:
            tried = set()
            for l in tried_links:
                pid, _ = QuarkDrive._parse_share(l)
                tried.add(pid)

            def probe(other):
                links = []
                try:
                    _ensure_url(other)
                    cands = [v for v in maccms_search(other, title, 1)
                             if self._norm_title(v.get("vod_name")) == key][:2]
                    for v in cands:
                        pans, _ = detail_pans_failover(other, v["vod_id"])
                        for l in pans.get("夸克", []):
                            pid, _ = QuarkDrive._parse_share(l)
                            if pid and pid not in tried:
                                links.append(l)
                except Exception:
                    pass
                return other, links

            others = [self.sites[i] for i in SITE_IDS if i != cur["id"]]
            with ThreadPoolExecutor(max_workers=len(others)) as ex:
                res = list(ex.map(probe, others))
            found, seen = [], set(tried)
            for other, links in res:
                uniq = []
                for l in links:
                    pid, _ = QuarkDrive._parse_share(l)
                    if pid not in seen:
                        seen.add(pid)
                        uniq.append(l)
                if uniq:
                    found.append((other["name"], uniq))
            self._fb_cache[key] = (found, time.time())
        froms, urls = [], []
        for name, links in found:
            v = self._build_vod(vod["vod_id"], title, "", "", {"夸克": links}, src="[%s]" % name)
            if v["vod_play_from"] != "提示":
                froms.append(v["vod_play_from"])
                urls.append(v["vod_play_url"])
        if not froms:
            return vod
        vod["vod_play_from"] = "$$$".join(froms)
        vod["vod_play_url"] = "$$$".join(urls)
        return vod

    def _vod_pan_links(self, site, real_id):
        ent = self._link_cache.get(real_id)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        try:
            pans, _ = detail_pans_failover(site, real_id)
            links = pans.get("夸克") or []
        except Exception:
            links = []
        self._link_cache[real_id] = (links, time.time())
        return links

    def _quark_playable(self, url):
        ent = self._play_cache.get(url)
        if ent and time.time() - ent[1] < (ent[2] if len(ent) > 2 else 6 * 3600):
            return ent[0]
        ok = False
        try:
            items = self.quark.list_videos(url, limit=1)
            if items:
                it = items[0]
                dl = self.quark.download_url_anon(it["pwd_id"], it["fid"], it["share_fid_token"])
                ok = bool(dl)
        except Exception:
            ok = False
        self._play_cache[url] = (ok, time.time(), 6 * 3600 if ok else 600)
        return ok

    def _share_alive(self, url):
        ent = self._alive_cache.get(url)
        if ent and time.time() - ent[1] < ent[2]:
            return ent[0]
        try:
            ok = bool(self.quark.list_videos(url, limit=1))
        except Exception:
            ok = False
        self._alive_cache[url] = (ok, time.time(), 1800 if ok else 300)
        return ok

    def _verify_pan(self, site, vods, check_play=True):
        def work(v):
            links = self._vod_pan_links(site, v["vod_id"])
            if not links:
                return False
            if not check_play:
                return any(self._share_alive(u) for u in links[:3])
            for u in links[:2]:
                if self._quark_playable(u):
                    return True
            return False
        with ThreadPoolExecutor(max_workers=16) as ex:
            keep = list(ex.map(work, vods))
        return [v for v, k in zip(vods, keep) if k]

    def isVideoFormat(self, url):
        return url.lower().endswith(VIDEO_EXT)

    def manualVideoCheck(self):
        return False

    def localProxy(self, params=None):
        return [404, "text/plain", b"", {}]

    def action(self, action=None):
        return {}

    def destroy(self):
        return None

    @staticmethod
    def _fmt_size(sz):
        try:
            sz = int(sz or 0)
        except Exception:
            sz = 0
        if sz >= 1073741824:
            return f"{sz / 1073741824:.1f}G"
        if sz > 0:
            return f"{sz / 1048576:.0f}M"
        return ""

    def _ep_display(self, fname, idx, size=0):
        raw = (fname or "").strip()
        m = re.search(r"\.(mp4|mkv|avi|ts|m2ts|flv|wmv|mov|rmvb|rm|webm|m4v|mpg|mpeg|iso|m3u8)$", raw, re.I)
        ext = m.group(1).upper() if m else ""
        base = raw[:m.start()] if m else raw
        sz = self._fmt_size(size)
        parts = [base or str(idx)]
        if sz:
            parts.append(sz)
        if ext:
            parts.append(ext)
        return " · ".join(parts)

    @staticmethod
    def _nat_key(name):
        parts = re.split(r"(\d+)", (name or "").lower())
        return [int(x) if i % 2 else x for i, x in enumerate(parts)]

    def _build_vod(self, vod_id, title, pic, content, pans, src=""):
        links, seen = [], set()
        for link in sorted(pans.get("夸克", []), key=lambda u: "pwd=" not in u):
            pid, _ = QuarkDrive._parse_share(link)
            if pid and pid not in seen:
                seen.add(pid)
                links.append(link)

        def one(link):
            try:
                return link, self.quark.list_videos(link, limit=500)
            except Exception:
                return link, []

        if len(links) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(links))) as ex:
                results = list(ex.map(one, links))
        else:
            results = [one(l) for l in links]

        quark_lines, reasons = [], []
        for link, items in results:
            if items:
                eps = []
                items = sorted(items, key=lambda it: self._nat_key(it.get("file_name", "")))
                for i, it in enumerate(items):
                    lb = self._ep_display(it["file_name"], i + 1, it.get("size"))
                    eps.append(f"{lb}$Q~{it['file_name']}__{it['fid']}+{it['pwd_id']}"
                               f"+{it['share_fid_token']}")
                quark_lines.append((len(eps), "#".join(eps)))
            else:
                r = self.quark.last_error(link)
                if r and r not in reasons:
                    reasons.append(r)
        play_from, play_url = [], []
        for i, (cnt, urls) in enumerate(sorted(quark_lines, key=lambda x: -x[0])):
            play_from.append(f"{src}夸克无限{cnt}集#{i + 1}")
            play_url.append(urls)
        if not play_from:
            why = "；".join(reasons[:2]) or "未找到夸克链接"
            play_from = ["提示"]
            play_url = ["夸克分享不可用：%s，请返回换一条$none" % why.replace("$", "").replace("#", "")]
        return {"vod_id": vod_id, "vod_name": title, "vod_pic": pic, "vod_content": content,
                "vod_play_from": "$$$".join(play_from), "vod_play_url": "$$$".join(play_url)}

    def _slow_link(self, url, headers, probe=98304, budget=0.35):
        ent = self._slow_cache.get(url)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        slow = True
        try:
            h = dict(headers)
            h["Range"] = "bytes=0-%d" % (probe - 1)
            t0 = time.time()
            r = requests.get(url, headers=h, stream=True, timeout=(6, 10))
            if r.status_code not in (200, 206):
                try:
                    r.close()
                except Exception:
                    pass
            else:
                got = 0
                for c in r.iter_content(32768):
                    if not c:
                        continue
                    got += len(c)
                    if got >= probe:
                        break
                try:
                    r.close()
                except Exception:
                    pass
                slow = got > 0 and (time.time() - t0) > budget
        except Exception:
            pass
        self._slow_cache[url] = (slow, time.time())
        return slow

    def _proxy_alive(self, sid, timeout=5):
        if time.time() - getattr(self, "_proxy_ok_at", 0) < 300:
            return True
        try:
            url = "%s/probe/%s" % (self.proxy.base_url(), sid)
            s = requests.Session()
            s.trust_env = False
            r = s.get(url, timeout=timeout, stream=True)
            ok = r.status_code == 200
            try:
                r.close()
            except Exception:
                pass
            if ok:
                self._proxy_ok_at = time.time()
            return ok
        except Exception:
            return False

    def _quark_fresh_link(self, pwd_id, fid, fid_token=None):
        info = self.quark.download_info(pwd_id, fid, fid_token) if fid_token else {}
        if not info:
            try:
                for it in self.quark.list_videos("https://pan.quark.cn/s/%s" % pwd_id, limit=300):
                    if it.get("fid") == fid:
                        info = self.quark.download_info(pwd_id, fid, it["share_fid_token"])
                        break
            except Exception:
                pass
        dl = (info or {}).get("url") or ""
        if not dl:
            return "", {}, 0
        h = (info or {}).get("headers") or self.quark._cdn_clean_headers()
        return dl, h, int((info or {}).get("size") or 0)

    def _quark_play(self, pwd_id, fid, fid_token):
        dl, headers, size = self._quark_fresh_link(pwd_id, fid, fid_token)
        if not dl:
            return {"parse": 0, "msg": "夸克直链获取失败，请重试或换集"}
        direct = {"parse": 0, "url": dl, "header": headers}
        if not self.accel_on or ".m3u8" in dl.lower():
            return direct
        try:
            if self.quark.cookie and not self._slow_link(dl, headers):
                return direct
            refresh = lambda: self._quark_fresh_link(pwd_id, fid)[:2]
            sid = self.proxy.register(dl, headers, size, refresh=refresh)
            if not sid:
                return direct
            if not self._proxy_alive(sid):
                return direct
            return {"parse": 0, "url": "%s/s/%s" % (self.proxy.base_url(), sid),
                    "header": {"User-Agent": headers.get("User-Agent", GUEST_UA)}}
        except Exception:
            return direct

    def playerContent(self, flag, play_id, vipFlags=None):
        if flag == "直连":
            return {"parse": 0, "url": play_id}
        if flag == "嗅探":
            return {"parse": 1, "url": play_id}
        if flag == "解析":
            return {"parse": 2, "jx": 1, "url": play_id}
        if play_id.startswith("http"):
            if re.search(r"https?://pan\.quark\.cn/s/", play_id):
                try:
                    items = self.quark.list_videos(play_id)
                except Exception:
                    items = []
                if items:
                    it = items[0]
                    return self._quark_play(it["pwd_id"], it["fid"], it["share_fid_token"])
                return {"parse": 0, "msg": "夸克分享解析失败，请重试"}
            return {"parse": 0, "msg": "仅支持夸克分享免登播放"}
        if play_id.endswith(".htm") or "分享$" in flag + play_id or play_id == "none":
            return {"parse": 0, "msg": "该分享解析失败或未找到可用夸克链接，请重试或换线路"}
        if play_id.startswith("Q~"):
            try:
                rest = play_id[2:]
                head, pwd_id, fid_token = rest.rsplit("+", 2)
                fid = head.split("__", 1)[-1] if "__" in head else head
                rst = self._quark_play(pwd_id, fid, fid_token)
                if not rst.get("url"):
                    time.sleep(0.5)
                    rst = self._quark_play(pwd_id, fid, fid_token)
                if rst.get("url"):
                    return rst
                return {"parse": 0, "msg": "夸克无限线路获取失败，请重试或换集"}
            except Exception as e:
                return {"parse": 0, "msg": f"夸克解析失败: {e}"}
        return {"parse": 0, "msg": "无法识别的播放地址"}
