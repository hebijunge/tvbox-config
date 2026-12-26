# -*- coding: utf-8 -*-
"""波莫4K（pomo.mom）— 夸克免登录 4K 原盘直出 + 网页在线 1080P 双栈源。"""

import gzip
import html as _html
import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

try:
    import requests
    try:
        requests.packages.urllib3.disable_warnings()
    except Exception:
        pass
except Exception:
    requests = None

sys.path.append("..")
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def init(self, extend=""):
            pass

        def getName(self):
            return ""

        def getDependence(self):
            return []

        def isVideoFormat(self, url):
            return False

        def manualVideoCheck(self):
            return False


DEFAULT_API_BASE = "https://pomo.mom"
API_PREFIX = "/content/plugins/plyr_player/api.php"

GUEST_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
PC_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) quark-cloud-drive/2.5.20 Chrome/100.0.4896.160 "
    "Electron/18.3.5.4-b478491100 Safari/537.36 Channel/pckk_other_ch"
)
VIDEO_EXT = (
    ".mp4", ".mkv", ".avi", ".mov", ".flv", ".wmv", ".ts",
    ".m2ts", ".rmvb", ".webm", ".m4v", ".3gp", ".mpg", ".mpeg",
)

FALLBACK_CLASSES = [
    {"type_id": "huayurm", "type_name": "华语热门"},
    {"type_id": "dianshiju", "type_name": "电视剧"},
    {"type_id": "donghuadadiany", "type_name": "动画电影"},
    {"type_id": "jiating", "type_name": "家庭喜剧"},
    {"type_id": "lengmenjiapian", "type_name": "冷门佳片"},
    {"type_id": "sort/12", "type_name": "其他精选"},
]

_CARD_RE = re.compile(
    r'<a\s+href="(?:https?://[^/"]+)?/(\d+)"[^>]*class="block[^"]*"[^>]*>.*?<img[^>]+src="([^"]+)"[^>]+alt="([^"]*)"',
    re.S,
)
_QUARK_SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/[0-9a-zA-Z]+(?:\?pwd=\w+)?")


def _s(val, default=""):
    if val is None:
        return default
    try:
        return str(val)
    except Exception:
        return default


def _clean_str(val, default=""):
    return _s(val, default).strip()


def _integer(val, default=0):
    try:
        return int(val)
    except Exception:
        return default


def _fmt_size(size):
    try:
        sz = int(size or 0)
    except Exception:
        return ""
    if sz <= 0:
        return ""
    if sz >= 1024 ** 3:
        return f"{sz / (1024 ** 3):.2f}GB"
    if sz >= 1024 ** 2:
        return f"{sz / (1024 ** 2):.0f}MB"
    return f"{sz // 1024}KB"


class QuarkDrive(object):
    NAME = "夸克"
    PC_API = "https://drive-pc.quark.cn/1/clouddrive"
    RICH_PREVIEW_URLS = [
        ("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview", "https://vt.quark.cn"),
    ]
    VIDEO_ATTEMPTS = [
        ("https://drive.quark.cn/1/clouddrive", "h5", "https://vt.quark.cn"),
        ("https://drive.quark.cn/1/clouddrive", "pc", "https://pan.quark.cn"),
        ("https://drive-h.quark.cn/1/clouddrive", "h5", "https://pan.quark.cn"),
    ]
    SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)")
    SHARE_BASE = "https://pan.quark.cn/s/"
    REFERER = "https://pan.quark.cn/"
    PR = "ucpro"
    CDN_HINTS = ("drive.quark.cn", "dl-c-")

    def __init__(self, cookie=""):
        self.cookie = _clean_str(cookie)
        self.session = self._new_session()
        self._stoken_cache = {}

    def _new_session(self):
        if requests is None:
            return None
        sess = requests.Session()
        sess.trust_env = False
        sess.verify = False
        sess.headers.update(
            {
                "User-Agent": PC_UA if self.cookie else GUEST_UA,
                "Referer": self.REFERER,
                "Accept": "application/json, text/plain, */*",
            }
        )
        return sess

    def close(self):
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
            self.session = None

    @classmethod
    def _parse_share(cls, share_url, passcode=""):
        s = _clean_str(share_url)
        m = cls.SHARE_RE.search(s)
        if not m:
            return "", ""
        pwd_id = m.group(1)
        url_pwd = ""
        if "pwd=" in s:
            url_pwd = s.split("pwd=", 1)[1].split("&", 1)[0].split("#", 1)[0]
        return pwd_id, (passcode or url_pwd or "")

    def _headers(self):
        h = {
            "Referer": self.REFERER,
            "User-Agent": PC_UA if self.cookie else GUEST_UA,
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h

    def _cdn_clean_headers(self):
        return {"User-Agent": GUEST_UA, "Accept": "*/*", "Accept-Encoding": "identity"}

    def _post_json(self, url, body, headers=None, timeout=(6, 15)):
        if self.session is None:
            return "{}"
        hdrs = {
            "User-Agent": PC_UA if self.cookie else GUEST_UA,
            "Content-Type": "application/json; charset=utf-8",
        }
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

    def list_videos(self, share_url, passcode="", limit=80):
        if self.session is None:
            self.session = self._new_session()
        pwd_id, pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        stoken = self._get_stoken(pwd_id, pc)
        if not stoken:
            return []
        out = []
        self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        return out

    def _walk(self, pwd_id, stoken, pdir_fid, out, depth, limit=80, pdir_token=""):
        if depth > 6 or (limit and len(out) >= limit) or self.session is None:
            return
        page = 1
        while True:
            params = {
                "pr": self.PR,
                "fr": "pc",
                "pwd_id": pwd_id,
                "stoken": stoken,
                "pdir_fid": pdir_fid,
                "force": 0,
                "_fetch_banner": 0,
                "_fetch_share": 0,
                "_fetch_total": 1,
                "_sort": "file_type:asc,file_name:asc",
                "share_fid_token": pdir_token,
                "_page": page,
                "_size": 50,
            }
            try:
                r = self.session.get(
                    f"{self.PC_API}/share/sharepage/detail",
                    params=params,
                    headers=self._headers(),
                    timeout=(6, 12),
                )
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
                    self._walk(
                        pwd_id,
                        stoken,
                        it.get("fid", "0"),
                        out,
                        depth + 1,
                        limit,
                        pdir_token=it.get("share_fid_token", "") or "",
                    )
                else:
                    fname = _clean_str(it.get("file_name"), "未命名")
                    is_video = it.get("category") in (1, 2) or fname.lower().endswith(VIDEO_EXT)
                    if (it.get("file") or it.get("file_type") == 1) and is_video:
                        out.append(
                            {
                                "fid": _clean_str(it.get("fid")),
                                "file_name": fname,
                                "size": _integer(it.get("size"), 0),
                                "share_fid_token": _clean_str(it.get("share_fid_token")),
                                "pwd_id": pwd_id,
                                "stoken": stoken,
                            }
                        )
                if limit and len(out) >= limit:
                    return
            meta = data.get("metadata") or {}
            size = _integer(meta.get("_size"), 50)
            count = _integer(meta.get("_count"), len(items))
            total = _integer(meta.get("_total"), len(items))
            if count < size or page * size >= total:
                break
            page += 1

    @staticmethod
    def _iter_video_urls(data):
        if isinstance(data, dict):
            for v in data.values():
                for x in QuarkDrive._iter_video_urls(v):
                    yield x
        elif isinstance(data, list):
            for v in data:
                for x in QuarkDrive._iter_video_urls(v):
                    yield x
        elif isinstance(data, str) and data.startswith("http"):
            yield data

    def _rich_preview(self, pwd_id, stoken, fid, fid_token):
        if self.session is None:
            return ""
        for url, site in self.RICH_PREVIEW_URLS:
            headers = {
                "User-Agent": GUEST_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": site + "/",
                "Origin": site,
                "x-clouddrive-st": "null",
            }
            params = {
                "fid": fid,
                "fid_token": fid_token,
                "fr": "h5",
                "pr": self.PR,
                "pwd_id": pwd_id,
                "stoken": stoken,
            }
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=(6, 12))
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                dl = _clean_str((d.get("data") or {}).get("download_url"))
                if dl:
                    return dl
            except Exception:
                continue
        return ""

    def _video_preview(self, pwd_id, stoken, fid, fid_token):
        if self.session is None:
            return ""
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
                "fid": fid,
                "fid_token": fid_token,
                "fr": fr,
                "pr": self.PR,
                "pwd_id": pwd_id,
                "stoken": stoken,
                "resolution": "low,normal,high,super,2k,4k",
                "supports": "fmp4,m3u8,dolby_vision",
            }
            try:
                r = self.session.get(
                    base + "/share/sharepage/video/preview",
                    params=params,
                    headers=headers,
                    timeout=(6, 12),
                )
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                data = d.get("data") or {}
                for v in self._iter_video_urls(data):
                    if any(hint in v for hint in self.CDN_HINTS):
                        if ".m3u8" not in v.lower():
                            return v
                        if not fallback_m3u8:
                            fallback_m3u8 = v
            except Exception:
                continue
        return fallback_m3u8

    def play_anonymous(self, pwd_id, fid, fid_token, deadline=None):
        if self.session is None:
            self.session = self._new_session()
        stoken = self._get_stoken(pwd_id)
        if not stoken or (deadline and time.monotonic() > deadline):
            return {"parse": 0, "url": "", "header": {}}
        dl = self._rich_preview(pwd_id, stoken, fid, fid_token)
        if not dl and (not deadline or time.monotonic() <= deadline):
            dl = self._video_preview(pwd_id, stoken, fid, fid_token)
        if not dl:
            return {"parse": 0, "url": "", "header": {}}
        return {"parse": 0, "url": dl, "header": self._cdn_clean_headers()}


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.api_base = DEFAULT_API_BASE
        self.session = self._new_session()
        self.quark = QuarkDrive()

    def _new_session(self):
        if requests is None:
            return None
        sess = requests.Session()
        sess.trust_env = False
        sess.verify = False
        return sess

    def getName(self):
        return "波莫4K"

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def init(self, extend=""):
        if self.session is None and requests is not None:
            self.session = self._new_session()
        if self.quark is None:
            self.quark = QuarkDrive()
        elif self.quark.session is None:
            self.quark.session = self.quark._new_session()

        ext = _clean_str(extend)
        if not ext:
            return
        cfg = {}
        if ext.startswith("{"):
            try:
                parsed = json.loads(ext)
                if isinstance(parsed, dict):
                    cfg = parsed
            except Exception:
                cfg = {}
        else:
            try:
                qs = urllib.parse.parse_qs(ext, keep_blank_values=False)
                cfg = {k: v[0] for k, v in qs.items() if v}
            except Exception:
                cfg = {}

        base = _clean_str(cfg.get("api_base") or cfg.get("host"))
        if base.startswith("http://") or base.startswith("https://"):
            self.api_base = base.rstrip("/")
        ck = _clean_str(cfg.get("cookie"))
        if ck:
            self.quark.cookie = ck

    def destroy(self):
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
            self.session = None
        if self.quark is not None:
            self.quark.close()

    def _http_get_text(self, url, headers=None, timeout=(6, 12)):
        hdrs = {"User-Agent": GUEST_UA}
        if isinstance(headers, dict):
            hdrs.update(headers)
        if self.session is not None:
            try:
                resp = self.session.get(url, headers=hdrs, timeout=timeout)
                if resp.status_code == 200:
                    resp.encoding = "utf-8"
                    return resp.text
            except Exception:
                return ""
            return ""

        try:
            ctx = ssl._create_unverified_context()
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPSHandler(context=ctx),
            )
            req = urllib.request.Request(url, headers=hdrs)
            with opener.open(req, timeout=timeout[1]) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", errors="replace")
        except Exception:
            return ""

    def _parse_cards(self, html_text):
        vods = []
        seen = set()
        for gid, pic, title in _CARD_RE.findall(html_text or ""):
            if gid in seen:
                continue
            seen.add(gid)
            vods.append(
                {
                    "vod_id": gid,
                    "vod_name": _html.unescape(title).strip(),
                    "vod_pic": _clean_str(pic).replace(" ", ""),
                    "vod_remarks": "4K夸克/在线",
                }
            )
        return vods

    def homeContent(self, filter):
        return {"class": list(FALLBACK_CLASSES), "filters": {}, "list": []}

    def homeVideoContent(self):
        return self.categoryContent("huayurm", "1", False, {})

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, _integer(pg, 1))
        path = _clean_str(tid, "huayurm").strip("/") or "huayurm"
        url = f"{self.api_base}/{path}" if page == 1 else f"{self.api_base}/{path}/page/{page}"
        html_text = self._http_get_text(url)
        vods = self._parse_cards(html_text)
        return {
            "list": vods,
            "page": page,
            "pagecount": page + 1 if len(vods) >= 12 else page,
            "limit": 24,
            "total": 999 if len(vods) >= 12 else len(vods),
        }

    def searchContent(self, key, quick=False, pg="1"):
        kw = _clean_str(key)
        if not kw:
            return {"list": []}
        page = max(1, _integer(pg, 1))
        params = urllib.parse.urlencode({"keyword": kw, "page": str(page)})
        url = f"{self.api_base}/?{params}"
        vods = self._parse_cards(self._http_get_text(url))
        return {"list": vods, "page": page}

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def _fetch_online_routes(self, title, gid):
        if not title:
            return [], []
        q = urllib.parse.urlencode({"type": "auto_search", "wd": title})
        url = f"{self.api_base}{API_PREFIX}?{q}"
        text = self._http_get_text(
            url,
            headers={"Referer": f"{self.api_base}/?plugin=plyr_player&gid={gid}"},
            timeout=(6, 10),
        )
        if not text:
            return [], []
        try:
            data = json.loads(text)
        except Exception:
            return [], []
        src_map = data.get("data") or {}
        if not isinstance(src_map, dict):
            return [], []

        play_from = []
        play_url = []
        for sname, items in src_map.items():
            if not isinstance(items, list) or not items:
                continue
            item = items[0]
            raw_play = _clean_str(item.get("play_url"))
            if not raw_play:
                continue
            for part in raw_play.split("$$$"):
                if ".m3u8" not in part.lower():
                    continue
                eps = [ep.strip() for ep in part.split("#") if "$" in ep and "http" in ep]
                if eps:
                    play_from.append(f"在线1080P-{sname}")
                    play_url.append("#".join(eps))
                    break
        return play_from, play_url

    def detailContent(self, ids):
        gid = ""
        if isinstance(ids, list) and ids:
            gid = _clean_str(ids[0])
        elif isinstance(ids, str):
            gid = _clean_str(ids)
        if not gid:
            return {"list": []}

        html_text = self._http_get_text(f"{self.api_base}/{gid}")
        if not html_text:
            return {"list": []}

        m_title = re.search(r"<title>\s*([^<]+?)\s*</title>", html_text)
        title = _html.unescape(m_title.group(1)).split(" - ", 1)[0].strip() if m_title else gid
        title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip() or title

        m_pic = re.search(r'class="x-dbjs-poster"[^>]*>.*?<img[^>]+src="([^"]+)"', html_text, re.S)
        pic = _clean_str(m_pic.group(1) if m_pic else "").replace(" ", "")

        m_desc = re.search(r'class="x-dbjs-desc-block"[^>]*>.*?<p>(.*?)</p>', html_text, re.S)
        desc = _html.unescape(re.sub(r"<[^>]+>", "", m_desc.group(1))).strip() if m_desc else ""

        play_from = []
        play_url = []

        shares = list(dict.fromkeys(_QUARK_SHARE_RE.findall(html_text)))
        if self.quark is None:
            self.quark = QuarkDrive()
        for idx, share_url in enumerate(shares, 1):
            vids = self.quark.list_videos(share_url, limit=80)
            if not vids:
                continue
            eps = []
            for it in vids:
                sz = _fmt_size(it.get("size"))
                label = f"{it['file_name']} [{sz}]" if sz else it["file_name"]
                label = label.replace("$", "").replace("#", "")
                eps.append(f"{label}$Q~{it['fid']}+{it['pwd_id']}+{it['share_fid_token']}")
            if eps:
                play_from.append(f"夸克免登4K#{idx}")
                play_url.append("#".join(eps))

        on_from, on_url = self._fetch_online_routes(title, gid)
        play_from.extend(on_from)
        play_url.extend(on_url)

        vod = {
            "vod_id": gid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": "夸克免登4K / 在线1080P",
            "vod_content": desc,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        deadline = time.monotonic() + 15.0
        raw_id = _clean_str(id)
        if "$" in raw_id:
            raw_id = raw_id.split("$", 1)[1].strip()
        if not raw_id:
            return {"parse": 0, "url": "", "header": {}}

        if raw_id.startswith("Q~"):
            try:
                fid, pwd_id, fid_token = raw_id[2:].rsplit("+", 2)
                if self.quark is None:
                    self.quark = QuarkDrive()
                return self.quark.play_anonymous(pwd_id, fid, fid_token, deadline=deadline)
            except Exception:
                return {"parse": 0, "url": "", "header": {}}

        if raw_id.startswith("http://") or raw_id.startswith("https://"):
            return {"parse": 0, "url": raw_id, "header": {"User-Agent": GUEST_UA}}

        return {"parse": 0, "url": "", "header": {}}

    def localProxy(self, param):
        return []
