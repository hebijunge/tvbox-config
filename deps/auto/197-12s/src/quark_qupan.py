#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 作者：最后的夏天

import http.client as _lsp_http
import json
import zlib
import os
import re
import ssl as _lsp_ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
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
except ImportError:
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

VIDEO_EXT = ('.mp4', '.mkv', '.ts', '.iso', '.rmvb', '.avi', '.mov', '.mpeg', '.mpg',
             '.wmv', '.3gp', '.asf', '.m4v', '.flv', '.vob', '.strm', '.tp', '.f4v',
             '.webm', '.m2ts', '.ogv')

PAN_RES = [
    ("夸克", re.compile(r"https?://pan\.quark\.cn/s/[0-9a-zA-Z]+(?:\?pwd=\w+)?")),
]

SITE = {'id': '趣盘', 'name': '趣盘', 'type': 'webshare', 'site': ['https://b.funletu.com']}


_JUNK_WORD = ('演唱会', '花絮', '特辑', '周边', '先导', '预告', 'vlog', '采访',
              '见面会', '彩蛋', '直拍', 'reaction', '发布会', 'cut', '合集预告',
              '企划', '侦藏', '番外', '微综艺', '彩排', 'reaction', '未播')


_EPNUM_PAT = (r'第\s*(\d{1,4})\s*[集话期]', r'[Ss]\d{1,2}[Ee](\d{1,3})',
              r'[Ee][Pp]?\s*0*(\d{1,4})', r'[-_ .](\d{1,4})(?=\D*$)')


def _folder_start(f):
    """文件夹名里的集号起点：第231集 / 231-260 / 231 都取 231"""
    s = str(f or '')
    m = (re.search(r'(\d{1,4})\s*[-~〜到]\s*\d{1,4}', s)
         or re.search(r'第\s*(\d{1,4})\s*[集话期]', s)
         or re.search(r'(\d{1,4})', s))
    try:
        return int(m.group(1)) if m else 0
    except Exception:
        return 0

def _fam_key(name):
    s = re.sub(r'\.(mp4|mkv|avi|ts|m2ts|flv|wmv|mov|rmvb|rm|webm|m4v|mpg|mpeg|iso|m3u8)$', '', str(name or ''), flags=re.I)
    return re.sub(r'\d+', '#', s)


def _pick_family(items):
    """一个分享里常混着几套命名（F.S01E001 与 144 4K(v2)），集号会撞车；只留文件数最多的那套"""
    if not items:
        return items
    g = {}
    for x in items:
        g.setdefault(_fam_key(x.get('file_name')), []).append(x)
    if len(g) <= 1:
        return items
    best = max(g.values(), key=len)
    return best if len(best) > len(items) * 0.3 else items
def _ep_num(nm):
    """从文件名抠真实集号；先剔掉 2160p/1080P/1920x1080 这类分辨率，免得被当集号"""
    s = str(nm or '')
    s = re.sub(r'\.(mp4|mkv|avi|ts|m2ts|flv|wmv|mov|rmvb|rm|webm|m4v|mpg|mpeg|iso|m3u8)$', '', s, flags=re.I)
    s = re.sub(r'\d+\s*[Kk]\b', ' ', s)
    s = re.sub(r'\d{3,4}\s*[pPiI]\b', ' ', s)
    s = re.sub(r'\d{3,4}\s*[xX*]\s*\d{3,4}', ' ', s)
    for _p in _EPNUM_PAT:
        m = re.search(_p, s)
        if m:
            try:
                n = int(m.group(1))
            except Exception:
                n = 0
            if n and n not in (360, 480, 576, 720, 1080, 1440, 2160, 4320):
                return n
    m = re.search(r'(\d{1,4})(?=\D*$)', s)
    if m:
        try:
            n = int(m.group(1))
            if n and n not in (360, 480, 576, 720, 1080, 1440, 2160, 4320):
                return n
        except Exception:
            pass
    return 0

def _is_junk_file(fname):
    t = str(fname or '').lower()
    return any(k in t for k in _JUNK_WORD)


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
    for u in site["site"]:
        try:
            site["session"].head(u, timeout=1.5, allow_redirects=True)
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
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": PC_UA if cookie else GUEST_UA,
            "Referer": "https://pan.quark.cn/",
            "Accept": "application/json, text/plain, */*",
        })
        self._stoken_cache = {}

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

    def share_token(self, pwd_id, passcode=""):
        url = f"{self.PC_API}/share/sharepage/token?__t={int(time.time() * 1000)}"
        body = {"pwd_id": pwd_id, "passcode": passcode or ""}
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}, ""
        if data.get("code") != 0:
            return data, ""
        stoken = (data.get("data") or {}).get("stoken", "")
        if stoken:
            self._stoken_cache[pwd_id] = stoken
        return data, stoken

    def _get_stoken(self, pwd_id, passcode=""):
        if pwd_id in self._stoken_cache:
            return self._stoken_cache[pwd_id]
        _, stoken = self.share_token(pwd_id, passcode)
        return stoken

    def list_videos(self, share_url, passcode="", limit=0):
        pwd_id, pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        try:
            stoken = self._get_stoken(pwd_id, pc)
        except Exception:
            return []
        if not stoken:
            return []
        out = []
        self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        return out

    def _walk(self, pwd_id, stoken, pdir_fid, out, depth, limit=0, pdir_token="", folder=""):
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
            try:
                r = self.session.get(f"{self.PC_API}/share/sharepage/detail",
                                     params=params, headers=self._headers(), timeout=15)
                r.encoding = "utf-8"
                data = r.json()
            except Exception:
                break
            if data.get("code") != 0:
                break
            items = (data.get("data") or {}).get("list") or []
            if not items:
                break
            for it in items:
                is_dir = bool(it.get("dir")) or it.get("file_type") == 0
                if is_dir:
                    self._walk(pwd_id, stoken, it.get("fid", "0"), out, depth + 1,
                               limit, pdir_token=it.get("share_fid_token", "") or "", folder=it.get("file_name", "") or folder)
                else:
                    fname = it.get("file_name", "未命名")
                    is_video = (it.get("category") in (1, 2)
                                or fname.lower().endswith(VIDEO_EXT))
                    if (it.get("file") or it.get("file_type") == 1) and is_video:
                        out.append({"fid": it.get("fid", ""),
                                    "file_name": fname,
                                    "size": it.get("size", 0) or 0,
                                    "share_fid_token": it.get("share_fid_token", "") or "",
                                    "pwd_id": pwd_id, "stoken": stoken, "folder": folder})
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
        try:
            r = self.session.get(self.RICH_PREVIEW_URL, params=params,
                                 headers=headers, timeout=15)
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
        for base, fr, site in self.VIDEO_ATTEMPTS:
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
                r = self.session.get(base + "/share/sharepage/video/preview",
                                     params=params, headers=headers, timeout=15)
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
        self.thread = 128
        self.block = 256 << 10
        self.preload = 4 << 20
        self.cache_max = 24 << 20
        self._pool = ThreadPoolExecutor(max_workers=192)
        self._warm_pool = ThreadPoolExecutor(max_workers=16)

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
            sid = "%08x" % ((self._seq * 2654435761) & 0xFFFFFFFF)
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
                    try:
                        LocalStreamProxy._tls_ctx = _lsp_ssl._create_unverified_context()
                    except Exception:
                        ctx = _lsp_ssl.create_default_context()
                        ctx.check_hostname = False
                        ctx.verify_mode = _lsp_ssl.CERT_NONE
                        LocalStreamProxy._tls_ctx = ctx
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
        if scheme == "https":
            c = _lsp_http.HTTPSConnection(host, port, timeout=30, context=self._tls())
        else:
            c = _lsp_http.HTTPConnection(host, port, timeout=30)
        _LSP_TL.c = c
        _LSP_TL.k = key
        return c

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

    def _fetch_block(self, it, start, end):
        sh = int(it.get("shift") or 0)
        want = end - start + 1
        if want <= 0:
            return b""
        for attempt in range(3):
            url = it.get("url") or ""
            if not url:
                return b""
            h = dict(it.get("headers") or {})
            h["Range"] = "bytes=%d-%d" % (start + sh, end + sh)
            h["Accept-Encoding"] = "identity"
            h.setdefault("User-Agent", "Mozilla/5.0")
            try:
                _scheme, _host, _port, path = self._split(url)
                c = self._conn(url)
                c.request("GET", path, headers=h)
                r = c.getresponse()
                if r.status not in (200, 206):
                    try:
                        r.read(8192)
                    except Exception:
                        pass
                    self._drop()
                    if self._maybe_refresh(it):
                        continue
                    return b""
                buf, got = [], 0
                while got < want:
                    d = r.read(min(131072, want - got))
                    if not d:
                        break
                    buf.append(d)
                    got += len(d)
                if got >= want:
                    return b"".join(buf)[:want]
                self._drop()
            except Exception:
                self._drop()
                if attempt < 2 and self._maybe_refresh(it):
                    continue
        return b""

    def _total_size(self, it):
        if it.get("size"):
            return it["size"]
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
        lock = it.setdefault("_slock", threading.Lock())
        with lock:
            if "_sniffed" in it:
                return
            it["_sniffed"] = True
            head = b""
            try:
                head = self._fetch_range(it, 0, 511) or b""
            except Exception:
                pass
            it["shift"], it["ctype"] = self._sniff_head(head, it.get("url") or "")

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
        if off < (16 << 20):
            return 64 << 10
        if off < (64 << 20):
            return 128 << 10
        return max(65536, int(self.block or (256 << 10)))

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
        if it.get("warm") or self.preload <= 0:
            return
        it["warm"] = True

        def run():
            try:
                self._sniff(it)
                total = self._total_size(it) - int(it.get("shift") or 0)
                if total <= 0:
                    return
                top = min(total, self.preload)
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
        W = max(1, int(self.thread or 128))
        look = min(n, W * 2)
        cache = it.setdefault("cache", {})
        pending = {}
        idx = 0

        def push(i):
            p, b = bounds[i]
            hit = cache.get(p)
            if hit is not None and len(hit) == b - p + 1:
                pending[p] = hit
                return
            pending[p] = self._queue_block(it, p, b)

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
                    v = self._queue_block(it, p, b) or self._pool.submit(self._fetch_block, it, p, b)
            if isinstance(v, bytes):
                d = v
            else:
                try:
                    d = v.result(timeout=90)
                except Exception:
                    d = b""
            if not d:
                ok = False
                break
            try:
                wfile.write(d)
                wfile.flush()
            except Exception:
                ok = False
                break
            while idx < n and len(pending) < look:
                push(idx)
                idx += 1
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


def _qp_headers():
    return {"Origin": "https://b.funletu.com", "Referer": "https://b.funletu.com/search",
            "Content-Type": "application/json", "Accept": "application/json"}


def qupan_query(site, key, pg, size=15):
    body = {"keyword": key or "", "categoryid": 0, "filetypeid": 1, "courseid": 1,
            "page": int(pg or 1), "pageSize": size, "sortBy": "sort", "order": "desc", "offset": 0}
    try:
        r = site["session"].post(site["url"] + "/search", json=body, headers=_qp_headers(),
                                 timeout=10)
        data = r.json()
    except Exception:
        return []
    if str(data.get("code")) != "200":
        return []
    vods = []
    for it in ((data.get("data") or {}).get("list") or []):
        u = (it.get("url") or "").strip()
        if not u or "pan.quark.cn" not in u:
            continue
        title = re.sub(r"</?em>", "", it.get("title") or "").strip()
        if not title:
            continue
        vods.append({"vod_id": u, "vod_name": title, "vod_pic": "",
                     "vod_remarks": (it.get("size") or "")})
    return vods


def _is4k(name):
    t = (name or "").upper()
    return ("4K" in t) or ("2160" in t) or ("蓝光" in t) or ("UHD" in t)


def _norm(t):
    t = re.sub(r"</?em>", "", t or "")
    return re.sub(r"[\s\[\]【】()（）《》「」・\-_.~·:：,，/\\|]+", "", t).lower()


def _tier(title, key):
    """3=标题以片名开头/书名号包裹，1=仅包含，0=不相关"""
    k = _norm(key)
    if not k:
        return 1
    n = _norm(title)
    if n.startswith(k) or ("《" + key + "》") in (title or ""):
        return 3
    return 1 if k in n else 0


def qupan_search(site, key, pg):
    vods = qupan_query(site, key, pg)
    t3 = [v for v in vods if _tier(v["vod_name"], key) >= 3]
    t1 = [v for v in vods if _tier(v["vod_name"], key) == 1]
    pool = t3 or t1 or vods
    four = [v for v in pool if _is4k(v["vod_name"] + " " + str(v.get("vod_remarks")))]
    rest = [v for v in pool if v not in four]
    return (four + rest)[:12]


def qupan_list(site, pg):
    return qupan_query(site, "", pg, size=30)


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


def qp_detail_name(html):
    """从 maccms 详情页抽片名，用于去趣盘搜同片多个分享"""
    if not html:
        return ""
    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html)
    if not m:
        m = re.search(r"<title>(.*?)</title>", html, re.S)
    if not m:
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    t = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
    t = re.split(r"\s*[-_|｜]\s*|\s+", t)[0].strip()
    return t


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
        self.site = None
        self._name_cache = {}
        self.quark = None
        self.proxy = None
        self.accel_on = True
        self.fast_filter = True
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._proxy_ok_at = 0

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend else (extend or {})
        except Exception:
            ext = {}
        site = dict(SITE)
        site["session"] = make_session()
        site["url"] = site["site"][0]
        ck = ext.get(SITE["id"] + "cookie", "")
        if SITE["type"] == "bbs" and ck:
            site["extra_headers"] = {"Cookie": ck}
        self.site = site
        self.quark = QuarkDrive(ext.get("quark_cookie", "") or ext.get("cookie", ""))
        self.proxy = LocalStreamProxy.instance()
        self.accel_on = str(ext.get("accel", "1")).strip().lower() not in ("0", "false", "no", "off")
        try:
            self.proxy.thread = max(1, min(128, int(ext.get("accel_thread", "96") or 96)))
        except Exception:
            self.proxy.thread = 96
        self.fast_filter = str(ext.get("fast", "1")) == "1"
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._proxy_ok_at = 0

    def getName(self):
        return SITE["name"]

    def homeContent(self, filter):
        return {"class": [{"type_id": "qp", "type_name": "趣盘·4K"},
                          {"type_id": "qp2", "type_name": "趣盘·最新"}]}

    def homeVideoContent(self):
        return {"list": qupan_list(self.site, 1)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        _ensure_url(self.site)
        vods = qupan_list(self.site, pg)
        if str(tid) == "qp":
            vods = [v for v in vods if _is4k(v["vod_name"] + " " + str(v.get("vod_remarks")))]
        for v in vods:
            v["vod_id"] = SITE["id"] + "@" + str(v["vod_id"])
            self._name_cache[str(v["vod_id"]).split("@", 1)[-1]] = v.get("vod_name", "")
        return {"list": vods, "page": pg, "pagecount": 999, "limit": 90, "total": 999999}

    def searchContent(self, key, quick, pg="1"):
        _ensure_url(self.site)
        try:
            vods = qupan_search(self.site, key, pg)
        except Exception:
            vods = []
        for v in vods:
            v["vod_id"] = SITE["id"] + "@" + str(v["vod_id"])
            self._name_cache[str(v["vod_id"]).split("@", 1)[-1]] = v.get("vod_name", "")
        return {"list": vods}

    _qp_cache = {}
    _qp_items_cache = {}

    def _qp_clean(self, title):
        t = re.sub(r"</?em>", "", title or "")
        t = re.sub(r"\[[^\]]*\]", "", t)
        t = re.sub(r"【[^】]*】|\([^\)]*\)|（[^）]*）", "", t)
        t = re.split(r"[|｜/／,，.。:：!！?？\s]+", t)[0].strip()
        m = re.search(r"[^【\[\(（]*?第[一二三四五六七八九十百0-9]+季", t)
        if m and len(m.group(0)) >= 3:
            t = m.group(0)
        return t

    def _qp_items(self, url):
        try:
            items = self.quark.list_videos(url, limit=500)
        except Exception:
            items = []
        items = [it for it in items
                 if not str(it.get("file_name", "")).lower().endswith((".iso", ".img"))]
        return items

    def _qp_pick(self, name, seed_url):
        """在多个分享/多个文件里挑一个最优：种子优先（快），种子无效才搜同片其它分享"""
        key = re.sub(r"\s+", "", name or seed_url)
        ent = self._qp_cache.get(key)
        if ent and time.time() - ent[0] < 1800:
            return ent[1]

        def _probe(u):
            ch = self._qp_items_cache.get(u)
            if ch and time.time() - ch[0] < 600:
                return u, ch[1]
            try:
                it = self.quark.list_videos(u, limit=200)
            except Exception:
                it = []
            if it:
                self._qp_items_cache[u] = (time.time(), it)
            return u, it

        if seed_url:
            _u, _it = _probe(seed_url)
            if _it:
                self._qp_cache[key] = (time.time(), [seed_url])
                return [seed_url]

        base = self._qp_clean(name) if name else ""
        cands = []
        if base:
            for pg in (1, 2):
                try:
                    rows = qupan_query(self.site, base, pg)
                except Exception:
                    rows = []
                for v in rows:
                    u = v["vod_id"]
                    if "pan.quark.cn" not in u:
                        continue
                    if _tier(v["vod_name"], base) < 1:
                        continue
                    if "真人" in v["vod_name"] and "真人" not in base:
                        continue
                    if u in [x["vod_id"] for x in cands]:
                        continue
                    cands.append(v)
                if len(cands) >= 8:
                    break
        cands.sort(key=lambda v: 0 if _is4k(v["vod_name"] + " " + str(v.get("vod_remarks"))) else 1)
        urls = [v["vod_id"] for v in cands][:5]
        _TITLES = dict((v["vod_id"], v["vod_name"]) for v in cands)
        got = []
        try:
            ex = ThreadPoolExecutor(max_workers=6)
            futs = [ex.submit(_probe, u) for u in urls]
            for f_ in as_completed(futs, timeout=2.0):
                try:
                    got.append(f_.result())
                except Exception:
                    pass
            ex.shutdown(wait=False)
        except Exception:
            pass
        scored = []
        for u, items in got:
            if not items:
                continue
            names = [str(it.get("file_name", "")).lower() for it in items
                     if not _is_junk_file(it.get("file_name"))]
            if not names:
                continue
            hevc = sum(1 for n in names if ("265" in n or "hevc" in n))
            h264 = sum(1 for n in names if ("264" in n or "avc" in n))
            mp4 = sum(1 for n in names if n.endswith((".mp4", ".m4v")))
            grade = 0 if (h264 or (mp4 and not hevc)) else (2 if hevc >= max(1, len(names) // 2) else 1)
            is4k = 1 if (any(("2160" in n or "4k" in n or "uhd" in n) for n in names)
                         or _is4k(_TITLES.get(u, ""))) else 0
            _k3 = re.sub(r"[^\u4e00-\u9fa5]", "", base or "")[:3]
            hit = 1 if (_k3 and any(_k3 in n for n in names)) else 0
            _junk = 1 if any(k in (_TITLES.get(u, "") + "".join(names)) for k in
                             ("演唱会", "花絮", "特辑", "周边", "先导", "采访", "见面会")) else 0
            scored.append((-is4k, -hit, -len(names), _junk, grade, u))
        scored.sort()
        big = [x for x in scored if -x[2] >= 5]
        if big:
            scored = big
        best = [scored[0][-1]] if scored else []
        self._qp_cache[key] = (time.time(), best)
        return best

    def detailContent(self, array):
        if not array:
            return {"list": []}
        vod_id = array[0]
        _, real = vod_id.split("@", 1) if "@" in vod_id else (None, vod_id)
        if "pan.quark.cn" not in real:
            return {"list": [{"vod_id": vod_id, "vod_name": real, "vod_pic": "",
                              "vod_play_from": "提示", "vod_play_url": "仅支持夸克分享$none"}]}
        name = getattr(self, "_name_cache", {}).get(real, "")
        if not name:
            try:
                _pd, _ph = maccms_detail_pans(self.site, real)
                name = qp_detail_name(_ph)
            except Exception:
                name = ""
        try:
            best = self._qp_pick(name, real)
            if not best:
                return {"list": [{"vod_id": vod_id, "vod_name": name or real, "vod_pic": "",
                                  "vod_play_from": "提示",
                                  "vod_play_url": "趣盘暂无可用4K源，请换别的线路$none"}]}
            return {"list": [self._build_vod(vod_id, name or real, "", "", {"夸克": best})]}
        except Exception:
            return {"list": []}

    def _vod_pan_links(self, real_id):
        ent = self._link_cache.get(real_id)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        try:
            pans, _ = maccms_detail_pans(self.site, real_id)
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

    def _verify_pan(self, vods, check_play=True):
        def work(v):
            links = self._vod_pan_links(v["vod_id"])
            if not links:
                return False
            if not check_play:
                return True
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

    def localProxy(self, params):
        return []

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

    def _build_vod(self, vod_id, title, pic, content, pans):
        quark_lines = []
        for link in pans.get("夸克", []):
            _ch = self._qp_items_cache.get(link)
            if _ch and time.time() - _ch[0] < 600:
                items = _ch[1]
            else:
                try:
                    items = self.quark.list_videos(link, limit=500)
                except Exception:
                    items = []
                if items:
                    self._qp_items_cache[link] = (time.time(), items)
            if items:
                eps = []
                items = [it for it in items if not str(it.get("file_name", "")).lower().endswith((".iso", ".img"))]
                _clean_items = [it for it in items if not _is_junk_file(it.get("file_name"))]
                if _clean_items:
                    items = _clean_items
                    items = _pick_family(items)
                for it in items:
                    _n = _ep_num(it.get("file_name"))
                    it["_n"] = _n
                items.sort(key=lambda x: ((x.get("_n") or 10 ** 6), str(x.get("file_name"))))
                for i, it in enumerate(items):
                    _no = (it.get("_n") or (i + 1))
                    lb = self._ep_display(it["file_name"], _no, it.get("size"))
                    eps.append(f"{lb}$Q~{it['file_name']}__{it['fid']}+{it['pwd_id']}"
                               f"+{it['share_fid_token']}")
                if eps:
                    quark_lines.append((len(eps), "#".join(eps)))
        play_from, play_url = [], []
        _MARK = "①②③④⑤⑥⑦⑧⑨"
        for i, (cnt, urls) in enumerate(sorted(quark_lines, key=lambda x: -x[0])):
            low = str(urls).lower()
            tag = "夸克4K" if ("2160" in low or "4k" in low) else "夸克"
            mk = _MARK[i] if i < len(_MARK) else str(i + 1)
            play_from.append(f"趣盘·{tag}{mk} {cnt}集")
            play_url.append(urls)
        if not play_from:
            play_from, play_url = ["提示"], ["夸克分享已失效或未找到夸克链接，请返回换一条$none"]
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

    def playerContent(self, flag, play_id, vipFlags):
        # 壳可能把「集名$播放串」整串传进来，先剥掉集名前缀
        if isinstance(play_id, str) and '$' in play_id and not play_id.startswith('http'):
            play_id = play_id.split('$', 1)[-1]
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
                if head.lower().endswith((".iso", ".img")):
                    return {"parse": 0, "msg": "ISO/IMG 蓝光原盘不支持在线播放，请选其它线路"}
                fid = head.split("__", 1)[-1] if "__" in head else head
                rst = self._quark_play(pwd_id, fid, fid_token)
                if rst.get("url"):
                    return rst
                return {"parse": 0, "msg": "夸克无限线路获取失败，请重试或换集"}
            except Exception as e:
                return {"parse": 0, "msg": f"夸克解析失败: {e}"}
        return {"parse": 0, "msg": "无法识别的播放地址"}

# ---- 优酷官方弹幕（国内直连，无需代理） BEGIN ----
import os, tempfile, threading, time, json, re, hashlib
import urllib.request, urllib.parse, http.cookiejar, concurrent.futures

_YKDU = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
         ' (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_YKDM = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15'
         ' (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1')
_YKAPP = '24679788'
_YKDIR = os.path.join(tempfile.gettempdir(), 'xmb_ykd')
_YKOP = None
_YKSRV = None
_YKPORT = 0
_YK_INF = {}
_YK_LK = threading.Lock()
_YK_EPS = {}
_YK_SHOW = {}


def _ykd_mkdir():
    try:
        if not os.path.isdir(_YKDIR):
            os.makedirs(_YKDIR, exist_ok=True)
    except Exception:
        pass


def _ykd_jload(fn, ttl=86400):
    try:
        p = os.path.join(_YKDIR, fn)
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < ttl:
            return json.loads(open(p, encoding='utf-8').read())
    except Exception:
        pass
    return None


def _ykd_jsave(fn, obj):
    try:
        _ykd_mkdir()
        open(os.path.join(_YKDIR, fn), 'w', encoding='utf-8').write(
            json.dumps(obj, ensure_ascii=False))
    except Exception:
        pass


def _ykd_opener():
    global _YKOP
    if _YKOP is None:
        jr = http.cookiejar.CookieJar()
        _YKOP = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jr))
        _YKOP._yk_jar = jr
    return _YKOP


def _ykd_token():
    try:
        for c in _ykd_opener()._yk_jar:
            if c.name == '_m_h5_tk':
                return str(c.value).split('_')[0]
    except Exception:
        pass
    return ''


def _ykd_get(url, ua=None, ref='https://www.youku.com/', timeout=8):
    req = urllib.request.Request(url, headers={
        'User-Agent': ua or _YKDU, 'Referer': ref,
        'Accept': 'text/html,application/json,*/*'})
    return _ykd_opener().open(req, timeout=timeout).read().decode('utf-8', 'replace')


def _ykd_call(obj, timeout=8):
    data = json.dumps(obj, separators=(',', ':'))
    t = str(int(time.time() * 1000))
    tk = _ykd_token()
    body = 'data=' + urllib.parse.quote(data)
    sign = hashlib.md5(('%s&%s&%s&%s' % (tk, t, _YKAPP, data)).encode()).hexdigest()
    q = ('jsv=2.5.1&appKey=%s&t=%s&sign=%s&api=mopen.youku.danmu.list&v=1.0'
         '&type=originaljson&dataType=json' % (_YKAPP, t, sign))
    req = urllib.request.Request(
        'https://acs.youku.com/h5/mopen.youku.danmu.list/1.0/?' + q,
        data=body.encode(), method='POST', headers={
            'User-Agent': _YKDM, 'Referer': 'https://v.youku.com/',
            'Content-Type': 'application/x-www-form-urlencoded'})
    return json.loads(_ykd_opener().open(req, timeout=timeout).read()
                      .decode('utf-8', 'replace'))


def _ykd_para(vid, mat):
    obj = {'vid': vid, 'type': 1, 'guid': 'xmb%05d' % (int(time.time()) % 99999),
           'pid': 0, 'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': mat}
    for _ in (0, 1):
        try:
            r = _ykd_call(obj)
        except Exception:
            return []
        ret = ' '.join([str(x) for x in (r.get('ret') or [])])
        if 'TOKEN_EMPTY' in ret or 'TOKEN_EXOIST' in ret:
            continue
        inner = (r.get('data') or {}).get('result')
        if not inner:
            return []
        try:
            arr = ((json.loads(inner).get('data') or {}).get('result')) or []
        except Exception:
            return []
        out = []
        for x in arr:
            try:
                c = str(x.get('content') or '').strip()
                if c:
                    out.append((int(x.get('playat') or 0) / 1000.0, c))
            except Exception:
                pass
        return out
    return []


def _ykd_norm(s):
    t = str(s or '')
    t = t.replace('（', '(').replace('）', ')').replace('：', ':')
    t = re.sub(r'[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]', '', t)
    t = re.sub(r'第[一二三四五六七八九十\d]+[季部]', '', t)
    for w in ('4k', '4K', '蓝光', '高清', '超清', 'hd', 'HD', '合集', '全集',
              '聚合', '普通话', '国语', '粤语', 'tv版', '完整版', '未删减',
              '夸克', '网盘', '动漫', '剧集'):
        t = t.replace(w, '')
    return t.lower()


def _ykd_search(name):
    """剧名 -> showId（search.youku.com 公开接口，国内直连）"""
    key = _ykd_norm(name)
    if not key:
        return ''
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    if not _YK_SHOW:
        d = _ykd_jload('shows.json', 7 * 86400)
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, list) and len(v) == 2:
                    _YK_SHOW[k] = (str(v[0]), float(v[1]) or time.time())
    hit = _YK_SHOW.get(key)
    if hit and time.time() - hit[1] < 7 * 86400:
        return hit[0]
    for kw in [str(name or '').strip(), re.sub(r'\s+', '', str(name or ''))]:
        if not kw:
            continue
        try:
            raw = _ykd_get('https://search.youku.com/api/search?keyword=%s&page=1'
                           % urllib.parse.quote(kw), _YKDU, 'https://so.youku.com/')
            j = json.loads(raw)
        except Exception:
            continue
        cands = []
        for c in (j.get('pageComponentList') or []):
            cd = c.get('commonData') or {}
            if cd.get('isYouku') != 1 or not cd.get('showId'):
                continue
            nm = ((cd.get('titleDTO') or {}).get('displayName')) or ''
            cands.append((str(cd.get('showId')), nm, int(cd.get('episodeTotal') or 0)))
        if not cands:
            continue
        # 优先：名称归一化后与关键词完全一致的
        best = ''
        for sid, nm, tot in cands:
            if _ykd_norm(nm) == key and tot > 0:
                best = sid
                break
        if not best:
            for sid, nm, tot in cands:
                if tot > 0 and (key in _ykd_norm(nm) or _ykd_norm(nm) in key):
                    best = sid
                    break
        if not best:
            best = cands[0][0]
        _YK_SHOW[key] = (best, time.time())
        _ykd_jsave('shows.json', {k: [v[0], v[1]] for k, v in _YK_SHOW.items()})
        return best
    return ''


def _ykd_eps(sid):
    """showId -> {集号: vid}（m.youku.com 详情页，国内直连不风控）"""
    if not sid:
        return {}
    if sid in _YK_EPS:
        return _YK_EPS[sid]
    fn = 'eps_%s.json' % re.sub(r'[^a-z0-9]', '', sid.lower())[:24]
    d = _ykd_jload(fn, 86400)
    if isinstance(d, dict) and d:
        out = {}
        for k, v in d.items():
            try:
                out[int(k)] = str(v)
            except Exception:
                pass
        if out:
            _YK_EPS[sid] = out
            return out
    html = ''
    for tpl in ('https://m.youku.com/video/id_%s.html',
                'https://m.youku.com/alipay_video/id_%s.html'):
        try:
            html = _ykd_get(tpl % sid, _YKDM, 'https://m.youku.com/')
            if 'window.__INITIAL_DATA__' in html:
                break
        except Exception:
            html = ''
    if not html:
        return {}
    i = html.find('window.__INITIAL_DATA__')
    p = html.find('{', i)
    if p < 0:
        return {}
    try:
        d, _ = json.JSONDecoder().raw_decode(html[p:])
    except Exception:
        return {}
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get('componentId') == 'h5-detail-anthology' or \
                    o.get('componentName') == '播放页选集':
                for nd in (o.get('dataNode') or []):
                    dd = nd.get('data') or {}
                    st = dd.get('stage')
                    act = dd.get('action') or {}
                    v = act.get('value')
                    if isinstance(st, int) and isinstance(v, str) and \
                            re.fullmatch(r'X[A-Za-z0-9+/=]{6,}', v):
                        if (dd.get('videoType') or '正片') == '正片':
                            out[st] = v
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    try:
        walk(d)
    except Exception:
        pass
    if out:
        _YK_EPS[sid] = out
        _ykd_jsave(fn, {str(k): v for k, v in out.items()})
    return out


def _ykd_vid(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    sid = _ykd_search(name)
    if not sid:
        return ''
    eps = _ykd_eps(sid)
    return eps.get(ep) or ''


def _ykd_xml(name, ep):
    try:
        ep = int(ep or 1)
    except Exception:
        ep = 1
    vid = _ykd_vid(name, ep)
    if not vid:
        return b''
    fp = os.path.join(_YKDIR, 'dm_%s.xml' % re.sub(r'[^A-Za-z0-9]', '', vid))
    try:
        if os.path.exists(fp) and time.time() - os.path.getmtime(fp) < 6 * 3600:
            d = open(fp, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    # 首调取 token
    try:
        _ykd_call({'vid': vid, 'type': 1, 'guid': 'xmb0', 'pid': 0,
                   'sver': '3.1.0', 'ctime': 0, 'mcount': 1, 'mat': 0})
    except Exception:
        pass
    items = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for part in ex.map(lambda m: _ykd_para(vid, m), range(0, 61)):
                if part:
                    items.extend(part)
    except Exception:
        pass
    items = [x for x in items if x[1]]
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i>'
            '<chatserver>chat.bilibili.com</chatserver><chatid>yk%s</chatid>'
            '<mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join(
        '<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
        % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        for t, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            _ykd_mkdir()
            open(fp, 'wb').write(data)
        except Exception:
            pass
    return data


def _ykd_prefetch(name, ep):
    try:
        key = (_ykd_norm(name), max(1, int(ep or 1)))
    except Exception:
        return
    if not key[0]:
        return
    with _YK_LK:
        if key in _YK_INF:
            return
        ev = threading.Event()
        _YK_INF[key] = [ev, None]

    def run():
        try:
            d = _ykd_xml(name, ep)
        except Exception:
            d = b''
        _YK_INF[key] = [ev, d]
        ev.set()

    try:
        threading.Thread(target=run, daemon=True).start()
    except Exception:
        pass


def _ykd_wait(name, ep, timeout=16):
    key = (_ykd_norm(name), max(1, int(ep or 1)))
    _ykd_prefetch(name, ep)
    ent = _YK_INF.get(key)
    if ent:
        ent[0].wait(timeout)
        if ent[1]:
            return ent[1]
    try:
        return _ykd_xml(name, ep)
    except Exception:
        return b''


def _ykd_serve():
    global _YKSRV, _YKPORT
    if _YKSRV is not None:
        return _YKPORT
    try:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import urllib.parse as _up

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):
                try:
                    q = _up.parse_qs(_up.urlparse(self.path).query)
                    nm = _up.unquote((q.get('n') or q.get('name') or
                                      q.get('title') or [''])[0])
                    epr = (q.get('ep') or q.get('episode') or ['1'])[0]
                    mm = re.search(r'(\d+)', str(epr))
                    ep = int(mm.group(1)) if mm else 1
                    try:
                        data = _ykd_wait(nm, ep, 16) or b''
                    except Exception:
                        data = b''
                    if len(data) < 60:
                        data = (b'<?xml version="1.0" encoding="UTF-8"?>'
                                b'<i></i>')
                    g = False
                    try:
                        import gzip as _gz
                        if 'gzip' in (self.headers.get('Accept-Encoding') or '').lower():
                            data = _gz.compress(data, 6)
                            g = True
                    except Exception:
                        g = False
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/xml; charset=utf-8')
                    if g:
                        self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Content-Length', str(len(data)))
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(data)
                except Exception:
                    pass

            def do_HEAD(self):
                self.send_response(200)
                self.send_header('Content-Type', 'application/xml; charset=utf-8')
                self.send_header('Content-Length', '0')
                self.end_headers()

        srv = None
        for _p in (9800, 0):
            try:
                srv = ThreadingHTTPServer(('127.0.0.1', _p), _H)
                break
            except Exception:
                srv = None
        if srv is None:
            return 0
        srv.daemon_threads = True
        _YKPORT = int(srv.server_address[1])
        _YKSRV = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return _YKPORT
    except Exception:
        return 0


def _ykd_url(name, ep):
    try:
        _ykd_prefetch(name, ep)
        port = _ykd_serve()
        if not port:
            return ''
        return 'http://127.0.0.1:%d/dm?n=%s&ep=%d' % (
            port, urllib.parse.quote(re.sub(r'\s+', '', str(name))),
            max(1, int(ep or 1)))
    except Exception:
        return ''


# ---- 网络加固：优酷域名强制 IPv4（家里 WiFi 常因 IPv6 黑洞导致弹幕为空） ----
try:
    import socket as _yksk
    if not getattr(_yksk, '_ykd_v4', False):
        _ykd_ogai = _yksk.getaddrinfo

        def _ykd_gai(host, port, family=0, type=0, proto=0, flags=0):
            try:
                if isinstance(host, str) and host.lower().endswith('youku.com'):
                    return _ykd_ogai(host, port, _yksk.AF_INET, type, proto, flags)
            except Exception:
                pass
            return _ykd_ogai(host, port, family, type, proto, flags)

        _yksk.getaddrinfo = _ykd_gai
        _yksk._ykd_v4 = True
except Exception:
    pass

# ---- 优酷官方弹幕 END ----


_YK_MAP = {}
_YK_MAPF = None


def _ykd_note(r):
    """详情阶段：把 播放id -> (剧名, 集号) 记下来"""
    global _YK_MAPF
    try:
        if _YK_MAPF is None:
            _YK_MAPF = os.path.join(_YKDIR, 'map.json')
            d = _ykd_jload('map.json', 30 * 86400) or {}
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, list) and len(v) == 2:
                        _YK_MAP[k] = (str(v[0]), int(v[1]))
        for it in ((r or {}).get('list') or []):
            nm = re.sub(r'\s+', '', str(it.get('vod_name') or ''))
            pu = str(it.get('vod_play_url') or '')
            if not nm or not pu:
                continue
            for grp in pu.split('$$$'):
                i = 0
                for seg in [x for x in grp.split('#') if x]:
                    i += 1
                    sid = str(seg.split('$', 1)[-1])
                    if sid and len(sid) < 4000:
                        _YK_MAP[sid] = (nm, i)
        _ykd_jsave('map.json', dict(list(_YK_MAP.items())[-20000:]))
    except Exception:
        pass


def _ykd_attach(res, pid):
    try:
        if not isinstance(res, dict):
            return res
        p = str(pid or '')
        v = _YK_MAP.get(p) or _YK_MAP.get(p.split('$', 1)[-1])
        if not v:
            return res
        nm, ep = v
        u = _ykd_url(nm, ep)
        if u:
            res['danmaku'] = [{'name': '优酷', 'url': u}]
            res['danmu'] = u
            res['danmaku_url'] = u
    except Exception:
        pass
    return res


# ==== 优酷官方弹幕挂载（只追加字段，不改原播放逻辑） ====
try:
    _YKSP = globals().get('Spider')
    if _YKSP is not None and not getattr(_YKSP, '_ykd_on', False):
        _ykd_odc = _YKSP.detailContent
        _ykd_opc = _YKSP.playerContent

        def _ykd_dc(self, *a, **k):
            r = _ykd_odc(self, *a, **k)
            try:
                _ykd_note(r)
            except Exception:
                pass
            return r

        def _ykd_pc(self, *a, **k):
            r = _ykd_opc(self, *a, **k)
            try:
                pid = a[1] if len(a) > 1 else k.get('id', '')
                _ykd_attach(r, pid)
            except Exception:
                pass
            return r

        _YKSP.detailContent = _ykd_dc
        _YKSP.playerContent = _ykd_pc
        _YKSP._ykd_on = True
except Exception:
    pass

# ---------------- 哔哩哔哩 官方弹幕（免登录，仅需 buvid3，国内直连） ----------------
import ssl as _bl_ssl
import urllib.parse as _bl_up
import urllib.request as _bl_ur
import json as _bl_json
import os as _bl_os
import re as _bl_re
import time as _bl_time
import tempfile as _bl_temp
import threading as _bl_th
import concurrent.futures as _bl_cf

_BL_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_BL_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld')
_BL_EPMAP = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_bld_eps.json')
_BL_CK = {'v': '', 't': 0}
_BL_CK_LOCK = _bl_th.Lock()

try:
    _bl_ctx = _bl_ssl.create_default_context()
    _bl_ctx.check_hostname = False
    _bl_ctx.verify_mode = _bl_ssl.CERT_NONE
    _bl_op = _bl_ur.build_opener(_bl_ur.HTTPSHandler(context=_bl_ctx))
except Exception:
    _bl_op = _bl_ur.build_opener()


def _bl_buvid():
    """免登录只需要 buvid3，10 小时一换。"""
    with _BL_CK_LOCK:
        if _BL_CK['v'] and _bl_time.time() - _BL_CK['t'] < 10 * 3600:
            return _BL_CK['v']
    v = ''
    try:
        j = _bl_json.loads(_bl_get('https://api.bilibili.com/x/frontend/finger/spi', 8)
                           .decode('utf-8', 'replace'))
        v = str((j.get('data') or {}).get('b_3') or '')
    except Exception:
        v = ''
    with _BL_CK_LOCK:
        _BL_CK['v'] = v
        _BL_CK['t'] = _bl_time.time()
    return v


def _bl_get(u, t=10, ref='https://www.bilibili.com/'):
    h = {'User-Agent': _BL_UA, 'Referer': ref}
    b3 = _BL_CK['v']
    if b3:
        h['Cookie'] = 'buvid3=%s' % b3
    return _bl_op.open(_bl_ur.Request(u, headers=h), timeout=t).read()


def _bl_j(u, t=10, ref='https://www.bilibili.com/'):
    return _bl_json.loads(_bl_get(u, t, ref).decode('utf-8', 'replace'))


def _bl_norm(s):
    s = str(s or '')
    s = _bl_re.sub(r'[\s\u3000]+', '', s)
    s = _bl_re.sub(r'[（(【\[].*?[）)】\]]', '', s)
    for x in ('全集', '全剧', '电视剧', '国语', '高清', '4K', '更新至', '第季', '番剧'):
        s = s.replace(x, '')
    return s.strip().lower()


def _bl_search(name):
    """剧名 → (kind, id)。先按原名/去后缀名分别搜番剧，命中 season 就用；全落空才退回 UGC。"""
    _bl_buvid()
    raw = str(name or '').strip()
    if not raw:
        return ('', '')
    vars_ = []

    def _add(x):
        x = _bl_re.sub(r'\s+', '', str(x or ''))
        if x and x not in vars_:
            vars_.append(x)

    _add(raw)
    _add(_bl_re.sub(r'(年番|新番|周更|全集|全剧|完整版|国语版|国语|高清|4K|更新至.*)$', '', raw))
    _add(_bl_re.sub(r'(第[一二三四五六七八九十\d]+[季部篇]|Season\s*\d+)$', '', vars_[-1] if len(vars_) > 1 else raw))
    _add(_bl_re.sub(r'[（(【\[].*?[）)】\]]', '', vars_[-1]))
    for v in vars_:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=media_bangumi&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        res = ((j.get('data') or {}).get('result') or [])
        if not res:
            continue
        nv = _bl_norm(v)
        best = ''
        for it in res:
            sid = str(it.get('season_id') or '')
            if not sid.isdigit():
                continue
            t = _bl_re.sub(r'<[^>]+>', '', str(it.get('title') or ''))
            if _bl_norm(t) == nv:
                return ('season', sid)
            if not best:
                best = sid
        if best:
            return ('season', best)
    for v in vars_[:3]:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/search/type'
                      '?search_type=video&keyword=%s&page=1' % _bl_up.quote(v), 10)
        except Exception:
            continue
        for it in ((j.get('data') or {}).get('result') or []):
            bv = str(it.get('bvid') or '')
            if bv.startswith('BV'):
                return ('ugc', bv)
    return ('', '')


def _bl_eps(kind, ident):
    """→ [(集号, cid)]。按 title 里的数字对齐集号，预告/PV 一律排除。"""
    out = []
    if kind == 'season':
        try:
            j = _bl_j('https://api.bilibili.com/pgc/view/web/season?season_id=%s' % ident, 12)
            eps = ((j.get('result') or {}).get('episodes') or [])
            for e in eps:
                badge = str(e.get('badge') or '')
                if '预告' in badge or 'PV' in badge.upper() or '花絮' in badge:
                    continue
                cid = e.get('cid')
                if not cid:
                    continue
                m = _bl_re.search(r'(\d+)', str(e.get('title') or ''))
                idx = int(m.group(1)) if m else 0
                out.append((idx or (len(out) + 1), str(cid)))
            if not out:
                for i, e in enumerate(eps, 1):
                    if e.get('cid'):
                        out.append((i, str(e.get('cid'))))
        except Exception:
            pass
    else:
        try:
            j = _bl_j('https://api.bilibili.com/x/web-interface/view?bvid=%s' % ident, 10)
            pages = ((j.get('data') or {}).get('pages') or [])
            for i, pg in enumerate(pages, 1):
                if pg.get('cid'):
                    out.append((i, str(pg.get('cid'))))
        except Exception:
            pass
    return out


def _bl_varint(b, i):
    r = 0
    s = 0
    while i < len(b):
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            break
    return r, i


def _bl_pb(b):
    out = []
    i = 0
    while i < len(b):
        try:
            k, i = _bl_varint(b, i)
            f = k >> 3
            w = k & 7
            if w == 0:
                v, i = _bl_varint(b, i)
                out.append((f, 0, v))
            elif w == 2:
                n, i = _bl_varint(b, i)
                out.append((f, 2, b[i:i + n]))
                i += n
            elif w == 5:
                out.append((f, 5, b[i:i + 4]))
                i += 4
            elif w == 1:
                out.append((f, 1, b[i:i + 8]))
                i += 8
            else:
                break
        except Exception:
            break
    return out


def _bl_seg(cid, n):
    try:
        d = _bl_get('https://api.bilibili.com/x/v2/dm/web/seg.so?type=1&oid=%s&segment_index=%d'
                    % (cid, n), 10, 'https://www.bilibili.com/video/BV1xx411c7mD')
        if not d or len(d) < 20:
            return []
        rows = []
        for f, w, v in _bl_pb(d):
            if f != 1:
                continue
            t = {'p': 0, 'c': ''}
            for f2, w2, v2 in _bl_pb(v):
                if f2 == 2 and w2 == 0:
                    t['p'] = v2
                elif f2 == 7 and w2 == 2:
                    t['c'] = v2.decode('utf-8', 'replace')
            if t['c']:
                rows.append((t['p'] / 1000.0, t['c']))
        return rows
    except Exception:
        return []


def _bl_xml(name, ep, budget=14.0):
    """B站官方弹幕 → bilibili 兼容 XML。免登录、国内直连。"""
    name = str(name or '').strip()
    ep = max(1, int(ep or 1))
    if not name:
        return b''
    safe = _bl_re.sub(r'[^\w\u4e00-\u9fa5\-]+', '_', name)[:40]
    p = _bl_os.path.join(_BL_DIR, 'bl_%s_%d.xml' % (safe, ep))
    try:
        if _bl_os.path.isfile(p) and _bl_time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 400:
                return d
    except Exception:
        pass
    kind, ident = _bl_search(name)
    if not ident:
        return b''
    eps = _bl_eps(kind, ident)
    if not eps:
        return b''
    cid = ''
    for i, c in eps:
        if int(i) == ep:
            cid = c
            break
    if not cid:
        cid = eps[ep - 1][1] if len(eps) >= ep else ''
    if not cid:
        return b
    segs = list(range(1, 7))
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        for part in ex.map(lambda n: _bl_seg(cid, n), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>bl%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % cid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_BL_DIR):
            _bl_os.makedirs(_BL_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    return data
# ---------------- 哔哩哔哩 官方弹幕 结束 ----------------


# ==== 腾讯官方弹幕（B站、优酷都没有时兜底，国内直连） ====
_TXD_API = 'https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vplatform=2'
_TXD_UA = _BL_UA
_TXD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_txd')
_TXD_MEM = {}
_TXD_SG = {}


def _txd_req(url, body=None, to=12):
    hd = {'User-Agent': _TXD_UA, 'Referer': 'https://v.qq.com/', 'Origin': 'https://v.qq.com'}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        hd['Content-Type'] = 'application/json'
    rq = urllib.request.Request(url, data=data, headers=hd)
    return urllib.request.urlopen(rq, timeout=to).read()


def _txd_key(s):
    return re.sub(r'[\s\u200b-\u200f\ufeff·:：\-_]+', '', str(s or '')).lower()


def _txd_cid(name):
    nk = _txd_key(name)
    if not nk:
        return ''
    body = {
        'version': '25042201', 'clientType': 1, 'filterValue': '', 'uuid': 'tx-dm-%d' % int(time.time()),
        'retry': 0, 'query': str(name), 'pagenum': 0, 'isPrefetch': True, 'pagesize': 20,
        'queryFrom': 0, 'searchDatakey': '', 'transInfo': '', 'isneedQc': True, 'preQid': '',
        'adClientInfo': '', 'extraInfo': {'isNewMarkLabel': '1', 'multi_terminal_pc': '1',
                                          'themeType': '1', 'sugRelatedIds': '{}', 'appVersion': ''},
    }
    best = ''
    for attempt in range(2):
        body['uuid'] = 'tx-dm-%d-%d' % (int(time.time()), attempt)
        try:
            d = json.loads(_txd_req(_TXD_API, body, 15).decode('utf-8', 'replace'))
        except Exception:
            d = {}
        for row in (((d.get('data') or {}).get('normalList') or {}).get('itemList') or []):
            info = (row or {}).get('videoInfo') or {}
            doc = (row or {}).get('doc') or {}
            cid = str(doc.get('id') or '')
            if not re.fullmatch(r'[a-z0-9]{8,20}', cid):
                continue
            sites = [x for x in (info.get('playSites') or []) if isinstance(x, dict)]
            if sites and not [x for x in sites if x.get('enName') == 'qq']:
                continue
            nm = _txd_key(info.get('title'))
            if nm == nk:
                return cid
            if not best and nk and (nk in nm or nm in nk):
                best = cid
        if best:
            break
        time.sleep(0.3)
    return best


def _txd_vids(cid):
    try:
        b = _txd_req('https://node.video.qq.com/x/api/float_vinfo2?cid=%s' % cid, None, 15)
        s = b.decode('utf-8', 'replace')
    except Exception:
        return []
    m = re.search(r'video_ids"?\s*:\s*\[([^\]]*)\]', s)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def _txd_segs(vid):
    if vid in _TXD_SG:
        return _TXD_SG[vid]
    out = []
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/base/%s' % vid, None, 12).decode('utf-8', 'replace'))
        idx = d.get('segment_index') or {}
        rows = []
        for k, v in idx.items():
            try:
                rows.append((int(k), str((v or {}).get('segment_name') or '')))
            except Exception:
                pass
        rows.sort()
        out = [n for _, n in rows if n][:80]
    except Exception:
        out = []
    _TXD_SG[vid] = out
    return out


def _txd_part(vid, seg):
    try:
        d = json.loads(_txd_req('https://dm.video.qq.com/barrage/segment/%s/%s' % (vid, seg),
                                None, 12).decode('utf-8', 'replace'))
    except Exception:
        return []
    out = []
    for it in (d.get('barrage_list') or []):
        try:
            t = int(it.get('time_offset') or 0) / 1000.0
            c = str(it.get('content') or '')
        except Exception:
            continue
        if c:
            out.append((t, c))
    return out


def _txd_xml(name, ep):
    ep = max(1, int(ep or 1))
    nm0 = re.sub(r'\s+', '', str(name or ''))
    key = (nm0, ep)
    if key in _TXD_MEM:
        return _TXD_MEM[key]
    p = _bl_os.path.join(_TXD_DIR, 'tx_%s_%d.xml' % (re.sub(r'[^\w\u4e00-\u9fa5]', '', nm0)[:40], ep))
    try:
        if _bl_os.path.isfile(p) and time.time() - _bl_os.path.getmtime(p) < 12 * 3600:
            b = open(p, 'rb').read()
            if b:
                _TXD_MEM[key] = b
                return b
    except Exception:
        pass
    cid = _txd_cid(name)
    if not cid:
        return b''
    vids = [v for v in _txd_vids(cid) if len(_txd_segs(v)) >= 20]
    if len(vids) < ep:
        return b''
    vid = vids[ep - 1]
    segs = _txd_segs(vid)
    if not segs:
        return b''
    rows = []
    with _bl_cf.ThreadPoolExecutor(max_workers=16) as ex:
        for part in ex.map(lambda s: _txd_part(vid, s), segs):
            if part:
                rows.extend(part)
    if not rows:
        return b''
    rows.sort()
    # 腾讯一集能有两万多条，盒子渲染不动；均匀抽样到 12000 条，观感不变
    if len(rows) > 12000:
        _st = len(rows) / 12000.0
        rows = [rows[int(i * _st)] for i in range(12000)]
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>barrage.video.qq.com</chatserver>'
            '<chatid>tx%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % vid)
    body = ''.join('<d p="%.2f,1,25,16777215,0,0,0,0">%s</d>'
                   % (t, c.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, c in rows)
    data = (head + body + '</i>').encode('utf-8')
    try:
        if not _bl_os.path.isdir(_TXD_DIR):
            _bl_os.makedirs(_TXD_DIR, exist_ok=True)
        open(p, 'wb').write(data)
    except Exception:
        pass
    _TXD_MEM[key] = data
    return data
# ---------------- 腾讯官方弹幕 结束 ----------------

# ==== 爱奇艺官方弹幕（B站、优酷、腾讯都没有时兜底） ====
_IQD_DIR = _bl_os.path.join(_bl_temp.gettempdir(), 'xmb_iqd')
_IQD_C = {}


def _iqd_get(url, to=12):
    rq = urllib.request.Request(url, headers={'User-Agent': _BL_UA, 'Referer': 'https://www.iqiyi.com/'})
    return urllib.request.urlopen(rq, timeout=to).read()


def _iqd_album(name):
    key = _txd_key(name)
    hit = _IQD_C.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1], hit[2]
    aid, title, best = '', '', None
    try:
        u = ('https://search.video.iqiyi.com/o?if=html5&key=%s&pageNum=1&pageSize=12'
             % urllib.parse.quote(re.sub(r'\s+', '', str(name))))
        d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        for x in ((d.get('data') or {}).get('docinfos') or []):
            a = x.get('albumDocInfo') or {}
            t = str(a.get('albumTitle') or '')
            if _txd_key(t) == key:
                aid, title = a.get('albumId'), t
                break
            if best is None and key and key in _txd_key(t):
                best = (a.get('albumId'), t)
        if not aid and best:
            aid, title = best
    except Exception:
        pass
    _IQD_C[key] = (time.time(), aid, title)
    return aid, title


def _iqd_eps(aid):
    out = {}
    for pg in range(1, 4):
        try:
            u = 'https://pcw-api.iqiyi.com/albums/album/avlistinfo?aid=%s&page=%d&size=50' % (aid, pg)
            d = json.loads(_iqd_get(u).decode('utf-8', 'replace'))
        except Exception:
            break
        lst = (d.get('data') or {}).get('epsodelist') or []
        if not lst:
            break
        for e in lst:
            n = e.get('itemNumber') or e.get('order')
            m = re.search(r'第\s*(\d+)\s*集', str(e.get('name') or ''))
            if m:
                n = int(m.group(1))
            try:
                n = int(n or 0)
            except Exception:
                n = 0
            if n and e.get('tvId') and n not in out:
                out[n] = str(e.get('tvId'))
    return out


def _iqd_seg(tvid, n):
    s_ = str(tvid)
    u = 'https://cmts.iqiyi.com/bullet/%s/%s/%s_300_%d.z' % (s_[-4:-2], s_[-2:], s_, n)
    try:
        raw = _iqd_get(u, 12)
        try:
            return zlib.decompress(raw).decode('utf-8', 'replace')
        except Exception:
            import gzip as _gz
            return _gz.decompress(raw).decode('utf-8', 'replace')
    except Exception:
        return ''


def _iqd_xml(name, ep):
    try:
        ep = int(ep or 0)
    except Exception:
        ep = 0
    if ep < 1:
        return b''
    aid, _t = _iqd_album(name)
    if not aid:
        return b''
    tv = _iqd_eps(aid).get(ep)
    if not tv:
        return b''
    p = _bl_os.path.join(_IQD_DIR, 'iq_%s.xml' % tv)
    try:
        if _bl_os.path.exists(p) and time.time() - _bl_os.path.getmtime(p) < 6 * 3600:
            d = open(p, 'rb').read()
            if len(d) > 200:
                return d
    except Exception:
        pass
    with _bl_cf.ThreadPoolExecutor(max_workers=5) as ex:
        txts = list(ex.map(lambda n: _iqd_seg(tv, n), range(1, 17)))
    items = []
    for txt in txts:
        if not txt:
            continue
        for blk in re.findall(r'<bulletInfo>(.*?)</bulletInfo>', txt, re.S):
            c = re.search(r'<content>(.*?)</content>', blk, re.S)
            t = re.search(r'<showTime>(\d+)</showTime>', blk)
            col = re.search(r'<color>([0-9a-fA-F]{6})</color>', blk)
            if not (c and t):
                continue
            body = c.group(1).replace('<![CDATA[', '').replace(']]>', '').strip()
            if not body:
                continue
            try:
                ms = int(t.group(1))
            except Exception:
                ms = 0
            items.append((ms / 1000.0 if ms > 10000 else float(ms), body,
                          int(col.group(1), 16) if col else 16777215))
    if not items:
        return b''
    items.sort()
    head = ('<?xml version="1.0" encoding="UTF-8"?><i><chatserver>chat.bilibili.com</chatserver>'
            '<chatid>iq%s</chatid><mission>0</mission><maxlimit>99999</maxlimit>' % tv)
    body = ''.join('<d p="%.2f,1,25,%d,0,0,0,0">%s</d>'
                   % (t, c, x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                   for t, x, c in items)
    data = (head + body + '</i>').encode('utf-8')
    if len(data) > 200:
        try:
            if not _bl_os.path.isdir(_IQD_DIR):
                _bl_os.makedirs(_IQD_DIR, exist_ok=True)
            open(p, 'wb').write(data)
        except Exception:
            pass
    return data
# ---------------- 爱奇艺官方弹幕 结束 ----------------


# ==== 哔哩哔哩官方弹幕（B站优先；B站没有才回退优酷） ====
try:
    _BLD_WAIT0 = _ykd_wait

    def _ykd_wait(name, ep, timeout=16):
        try:
            b = _bl_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        b = _BLD_WAIT0(name, ep, timeout)
        if b and len(b) > 400:
            return b
        try:
            b = _txd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        try:
            b = _iqd_xml(name, ep)
            if b and len(b) > 400:
                return b
        except Exception:
            pass
        return b or b''
except Exception:
    pass
