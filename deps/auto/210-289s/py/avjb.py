import re
import threading
import urllib.parse

try:
    import requests
except Exception:
    requests = None

try:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
except Exception:
    BaseHTTPRequestHandler = None
    ThreadingHTTPServer = None

try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        def __init__(self):
            pass

_SITE = "https://avjb.com"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": _SITE + "/"}
_SESSION = None
_LINES = ["newz", "88newline", "99newline", "r22"]


def _session():
    global _SESSION
    if _SESSION is None and requests is not None:
        _SESSION = requests.Session()
        try:
            from requests.adapters import HTTPAdapter
            _SESSION.mount("https://", HTTPAdapter(
                pool_connections=10, pool_maxsize=10))
        except Exception:
            pass
    return _SESSION


def _http_text(url, timeout=20):
    try:
        s = _session()
        if s is not None:
            r = s.get(url, headers=_HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.text
    except Exception:
        pass
    try:
        import urllib.request as _u
        req = _u.Request(url, headers=_HEADERS)
        resp = _u.urlopen(req, timeout=timeout)
        if resp.status == 200:
            return resp.read().decode("utf-8", "ignore")
    except Exception:
        return ""
    return ""


import time as _time
_LIST_CACHE = {}


def _list_html(url, ttl=60):
    now = _time.time()
    hit = _LIST_CACHE.get(url)
    if hit and now - hit[0] < ttl:
        return hit[1]
    html = _http_text(url)
    if html:
        if len(_LIST_CACHE) > 40:
            _LIST_CACHE.clear()
        _LIST_CACHE[url] = (now, html)
    return html


def _head_status(url, timeout=10):

    try:
        s = _session()
        if s is not None:
            r = s.head(url, headers={"User-Agent": _UA}, timeout=timeout,
                       allow_redirects=True)
            return r.status_code
    except Exception:
        pass
    try:
        import urllib.request as _u
        req = _u.Request(url, headers={"User-Agent": _UA}, method="HEAD")
        with _u.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except Exception:
        try:
            import urllib.error as _e
            return -1
        except Exception:
            return -1
    return -1


def _line_order(vid):
    if vid >= 120000:
        first = "newz"
    elif vid >= 92803:
        first = "88newline"
    elif vid > 18400:
        first = "99newline"
    else:
        first = "r22"
    order = [first] + [h for h in _LINES if h != first]
    return order

_M3U8_PORT = [0]


def _m3u8_url(host, cat, vid, count, seg_dur):
    port = _M3U8_PORT[0]
    if not port:
        return ""
    return ("http://127.0.0.1:%d/m3u8?h=%s&c=%s&v=%s&n=%s&e=%.3f"
            % (port, host, cat, vid, count, seg_dur))


def _build_m3u8(host, cat, vid, count, seg_dur):
    import math
    target = max(1, int(math.ceil(seg_dur)))
    out = ["#EXTM3U", "#EXT-X-VERSION:3",
           "#EXT-X-TARGETDURATION:%d" % target,
           "#EXT-X-MEDIA-SEQUENCE:0", "#EXT-X-PLAYLIST-TYPE:VOD",
           "#EXT-X-DISCONTINUITY"]
    base = "https://%s.jb-aiwei.cc/videos/%s/%s" % (host, cat, vid)
    for i in range(count):
        out.append("#EXTINF:%.3f," % seg_dur)
        out.append("%s/%04d.jpg" % (base, i))
    out.append("#EXT-X-ENDLIST")
    return "\n".join(out)


_SEG_CACHE = {}


def _seg_ok(host, cat, vid, idx, timeout=6):
    url = ("https://%s.jb-aiwei.cc/videos/%s/%s/%04d.jpg"
           % (host, cat, vid, idx))
    return _head_status(url, timeout=timeout) == 200


def _find_count(host, cat, vid, dur):
    key = (host, vid)
    if key in _SEG_CACHE:
        return _SEG_CACHE[key]
    count, seg = 0, 2.0
    for cand in (2.0, 3.0, 1.0, 5.0 / 3.0, 10.0 / 3.0, 4.0, 5.0, 6.0):
        c = int(round(dur / cand))
        if c < 1:
            continue
        # 允许 ±1 的取整误差：找到 k 使 seg[k-1] 存在而 seg[k] 不存在
        if not _seg_ok(host, cat, vid, c - 1):
            if c >= 2 and _seg_ok(host, cat, vid, c - 2):
                count, seg = c - 1, dur / (c - 1)
                break
            continue
        if not _seg_ok(host, cat, vid, c):
            count, seg = c, dur / c
            break
        if not _seg_ok(host, cat, vid, c + 1):
            count, seg = c + 1, dur / (c + 1)
            break
        # seg[c+1] 也存在：本候选片长不对（实际片更短），换下一个候选
    if not count:
        lo, hi = 0, int(dur)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if _seg_ok(host, cat, vid, mid):
                lo = mid
            else:
                hi = mid - 1
        count = lo + 1
        seg = dur / count if count else 2.0
    if count < 1:
        count, seg = 1, float(dur)
    _SEG_CACHE[key] = (count, seg)
    return count, seg


_PLAY_CACHE = {}


def _prefetch_play(vid, cat, dur):
    try:
        v = int(vid)
        for host in _line_order(v):
            seg0 = "https://%s.jb-aiwei.cc/videos/%s/%s/0000.jpg" % (host, cat, vid)
            if _head_status(seg0, timeout=5) == 200:
                count, seg = _find_count(host, cat, vid, dur)
                _PLAY_CACHE[vid] = (host, count, seg)
                return
    except Exception:
        pass


def _start_prefetch(vid, cat, dur):
    try:
        if vid in _PLAY_CACHE:
            return
        t = threading.Thread(target=_prefetch_play, args=(vid, cat, dur),
                             daemon=True)
        t.start()
    except Exception:
        pass


def _start_m3u8_server():
    if _M3U8_PORT[0] or BaseHTTPRequestHandler is None:
        return
    if ThreadingHTTPServer is None:
        return
    for port in range(10040, 10061):
        try:
            class _H(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    try:
                        qs = urllib.parse.urlparse(self.path).query
                        q = urllib.parse.parse_qs(qs)
                        host = q.get("h", [""])[0]
                        cat = q.get("c", [""])[0]
                        vid = q.get("v", [""])[0]
                        count = int(q.get("n", ["0"])[0])
                        try:
                            seg_dur = float(q.get("e", ["2.0"])[0])
                        except Exception:
                            seg_dur = 2.0
                        if not host or not vid or count <= 0:
                            raise ValueError("bad param")
                        body = _build_m3u8(host, cat, vid, count,
                                           seg_dur).encode("utf-8")
                        self.send_response(200)
                        self.send_header("Content-Type",
                                         "application/vnd.apple.mpegurl")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    except Exception:
                        try:
                            self.send_response(404)
                            self.end_headers()
                        except Exception:
                            pass

            srv = ThreadingHTTPServer(("127.0.0.1", port), _H)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            _M3U8_PORT[0] = port
            return
        except Exception:
            continue


# ---------------------------------------------------------------- 分类（2026-12-04 从 /categories/ 抓取，去品牌后缀）
_CATS = [
    ("3d4a6e58c1ecaa694e79df22ce6230a6", "校园剧情"),
    ("49f3b2bc1aec44b8a0fc03926ffe7499", "女主播"),
    ("106d2424c60ca7d4cbe8f303ae25f753", "自慰与手部玩法"),
    ("90884db3ccf63485ae6bd49c0110269f", "主播福利"),
    ("6d09eabb325066957e2012825de866ae", "玩具与辅助玩法"),
    ("a3665c2f0a85fc128dcbb394a7a45bd3", "职场剧情"),
    ("9da4ab1067c562949177a3c4ee51486a", "旅行剧情"),
    ("69f0f187cf5451170be2d47792b0961a", "秘密禁忌与背叛剧情"),
    ("8ccdda36342dda37f37b8207d6b08f27", "恋爱与约会剧情"),
    ("f55db4f8f6c775f4c50770902206594e", "邻里生活剧情"),
    ("3258931ccc53bcc937aaf9defeeb57ab", "喜剧轻松剧情"),
    ("55a11df96ab7d807b6fd477df9a63ab3", "婚姻与家庭剧情"),
    ("426d7277ef8a7a3941917b97a66dd5c5", "体位玩法"),
    ("c216c7f1783dca2b878bd00bd68acec1", "射精与高潮"),
    ("7b43c401900fda19fd81d224ca4b50e2", "多人互动"),
    ("259237b594d4cec1672db89ce8ee45e0", "支配与束缚"),
    ("cd7eb3fad5d61c25732b50e767182e31", "亲密与前戏"),
    ("34956d4102137d53d264404c4ab126fd", "口腔玩法"),
    ("9d325d3d9ed2cc431143e6c42814ff9b", "常规性交"),
    ("35afc155d527d5a892c7656fac3c5843", "肛门玩法"),
    ("fd48c0b7690381b2febb475e8cef9a9b", "腿部特征"),
    ("e4aa70f45594d062d8cf35da1f24bb69", "运动健美体型"),
    ("a32c7fc0e6e9352c0a8d6e1c59de8ed2", "高挑修长体型"),
    ("2e99251dcc9e1f5f72fc6abb07b075f1", "臀腰特征"),
    ("dc0a5ffbefc1d795a4f7f0f1ca714b47", "胸部特征"),
    ("249fed1b69ff6926239a4d04f0f405c3", "娇小纤细体型"),
    ("ca7b4f3765581a3f878fec96ea8b4e46", "丰满曲线体型"),
    ("352f9552400d6c65b5cb4cee23f6a063", "肤色与外观特征"),
    ("de066999b25410c9d86b27115428c83e", "成熟体态"),
    ("54965eff48082b405d331e2c591e9ab7", "Cosplay与幻想角色"),
    ("18cc04036a8c240171e5c0b774d615d8", "服务业与制服角色"),
    ("6f0edd0cc332f3f61206b8461f249c16", "偶像与演艺角色"),
    ("d2cce57bdd9985032737271520039454", "医疗与护理角色"),
    ("fdc7ab2075e9f0e86d6f75525b707336", "邻里与生活关系"),
    ("ed14de6fbeb12755bbe4d300987bccca", "职场与商务角色"),
    ("d2d17b3e7f2a262554384e78439f4bae", "家庭与伴侣角色"),
    ("a274e16e05e31abe2f5f774496f8b866", "校园与教育角色"),
    ("83277573d59f680b24b48eabbb9f6478", "执法与权力角色"),
    ("4537a0086735dc1f14523f171b2900ba", "朋友与熟人关系"),
    ("a871da909755e69f0663fe2aa4e973c0", "家庭亲属关系"),
    ("d0ce21aeed987ea1c8774689da6fd5d0", "单人表演"),
    ("192acf3c119033c5bd9c4c387228bd28", "情侣与婚姻关系"),
    ("e6b5a0f44f82b3cffffbb25db285c912", "职场上下级关系"),
    ("672765d9e4ff08a0d1096ba97e091cb1", "多人组合关系"),
    ("ddda8f1092e0d92bd20053aea26da507", "师生与指导关系"),
    ("1f2dd6d428fbb567b6330c5510e4a1ac", "邻里与租住关系"),
    ("09e2df807de96d1658ab404752a61f84", "陌生邂逅关系"),
    ("25a5caeaba2f6d8db74b4c57933a0cee", "户外自然场景"),
    ("633a4b6b7396b6f17f6bce784f2f98b4", "酒店与旅行住宿场景"),
    ("0ec0f1389f16fe8905d3a5136871db93", "专业摄影棚场景"),
    ("f3011cfafaeea989da0b675d243860d3", "家庭室内场景"),
    ("bab6e3a7439500fbf74b120f274734aa", "公共空间场景"),
    ("791b7b749782acedd5941e58be8504c2", "交通工具场景"),
    ("49c045255a6dec7c0487aee43b68a514", "职场办公场景"),
    ("6c9e1c2ea70f32db5be0f615889ccb59", "娱乐社交场景"),
    ("07631e343f8ccb5db01d3cbf9190979c", "医疗护理场景"),
    ("2bca2cce8c3253e95af334ea840a1720", "校园教育场景"),
    ("a0b14da040498ca8c3882059087b722c", "欧美风情"),
    ("cba2b3bf1b2d7959c9defe5bf2ebd542", "东南亚"),
    ("5c977f3f8c18750a85d37f8d301f4f51", "网红黑料"),
    ("21c031e02ee6ad29acda82b9625b28ef", "国产自拍"),
    ("f770c0df1435be8aea4e2e2f4ad5d7f2", "传媒映画"),
    ("b83d6021cfa5cc3a3feff746a6f72b12", "卡通动漫"),
    ("e93b363376180bd0b49b90d343aa5cbc", "無修正動画"),
    ("cef1b78f39437e59468b08a2f76b5c9f", "モザイク破壊"),
    ("cd80c93db2d41150d80f5668f6e20b7f", "高清无码"),
    ("63cbb0b26b6f7ca4bd17265169418bea", "エロ動画"),
    ("6eec9fd0dad785e04651354b8ddab749", "中文字幕"),
    ("ddc1aab6fe0d5609e60d6941280b7660", "高清有码"),
    ("9e1f70dc69906a3341c6c8c18648d864", "素人投稿"),
    ("fa7224cfdf3ebea8b4da1083c0c407b8", "三级电影"),
]


def _cover_url(u):

    if not u:
        return u
    try:
        p = urllib.parse.urlparse(u)
        if p.netloc and p.netloc != "bmc2.imgclh.com" and p.path.startswith("/contents/"):
            return "https://bmc2.imgclh.com" + p.path
    except Exception:
        pass
    return u


def _parse_list(html):

    vods = []
    seen = set()
    blocks = re.split(r'class="item', html)
    for b in blocks[1:]:
        m = re.search(r'href="https?://avjb\.com/video/(\d+)/([^"/]+)/"\s+title="([^"]+)"', b)
        if not m:
            m = re.search(r'href="/video/(\d+)/([^"/]+)/"\s+title="([^"]+)"', b)
        if not m:
            continue
        vid, slug, title = m.group(1), m.group(2), m.group(3).strip()
        if vid in seen:
            continue
        seen.add(vid)

        cat0 = str((int(vid) // 1000) * 1000)
        pic = ("https://bmc2.imgclh.com/contents/videos_screenshots/%s/%s/preview.jpg"
               % (cat0, vid))
        dur = ""
        dm = re.search(r'<div class="duration">([^<]+)</div>', b)
        if dm:
            dur = dm.group(1).strip()
        remark = dur
        if "VIP" in b or "is-vip" in b or "VIP 专属" in b:
            remark = (dur + "·VIP") if dur else "VIP"
        elif "金币解锁" in b:
            remark = (dur + "·金币") if dur else "金币"
        elif "订阅专享" in b:
            remark = (dur + "·专享") if dur else "专享"
        vods.append({
            "vod_id": "%s/video/%s/%s/" % (_SITE, vid, slug),
            "vod_name": title,
            "vod_pic": _cover_url(pic),
            "vod_remarks": remark,
            "vod_play_url": "%s/video/%s/%s/" % (_SITE, vid, slug),
        })
    return vods


def _list_url(tid, pg):
    try:
        pg = int(pg)
    except Exception:
        pg = 1
    tail = "" if pg <= 1 else "%d/" % pg
    if tid in ("new", "premium", "exclusive"):
        return "%s/%s/%s" % (_SITE, tid, tail)
    if tid.startswith("cat:"):
        return "%s/categories/%s/%s" % (_SITE, tid[4:], tail)
    return "%s/new/%s" % (_SITE, tail)


def _fmt_dur(sec):
    try:
        sec = int(sec)
    except Exception:
        return ""
    if sec <= 0:
        return ""
    h, m = divmod(sec, 3600)
    m, s = divmod(m, 60)
    if h:
        return "%d:%02d:%02d" % (h, m, s)
    return "%d:%02d" % (m, s)


class Spider(Spider):
    def getName(self):
        return "爱薇社区"

    def init(self, extend=""):
        _start_m3u8_server()
        return

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        classes = [
            {"type_id": "new", "type_name": "最新视频"},
            {"type_id": "exclusive", "type_name": "专享区"},
            {"type_id": "premium", "type_name": "VIP专区"},
        ]
        for h, name in _CATS:
            classes.append({"type_id": "cat:" + h, "type_name": name})
        return {"class": classes, "list": self._home_list()}

    def _home_list(self):
        html = _list_html(_SITE + "/new/")
        return _parse_list(html)

    def homeVideoContent(self):
        return {"list": self._home_list()}

    def categoryContent(self, tid, pg, filter, extend):
        html = _list_html(_list_url(tid, pg))
        return {"list": _parse_list(html), "page": pg, "pagecount": 9999,
                "limit": 20, "total": 999999}

    def detailContent(self, ids):
        vid = ids[0]
        page_url = ""
        html = ""
        m = re.search(r"avjb\.com/video/(\d+)/([^/]+)/", vid)
        if m:
            page_url = "%s/video/%s/%s/" % (_SITE, m.group(1), m.group(2))
            html = _http_text(page_url)
            vid = m.group(1)
        else:
            html = _http_text("%s/search/%s/" % (_SITE, urllib.parse.quote(vid)))
            m2 = re.search(r'href="https?://avjb\.com/video/%s/([^"/]+)/"' % vid, html)
            if m2:
                page_url = "%s/video/%s/%s/" % (_SITE, vid, m2.group(1))
                html = _http_text(page_url)
        title = ""
        tm = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
        if tm:
            title = re.sub(r"\s*-\s*爱微社区\s*$", "", tm.group(1).strip())
            title = re.sub(r"\s+", " ", title)
        cat = str((int(vid) // 1000) * 1000) if vid.isdigit() else ""
        pic = ""
        pm = re.search(
            r"https://bmc2\.imgclh\.com/contents/videos_screenshots/(\d+)/(\d+)/preview\.jpg",
            html)
        if pm:
            cat, vid = pm.group(1), pm.group(2)
            pic = _cover_url(pm.group(0))
        if not pic and vid.isdigit():
            pic = ("https://bmc2.imgclh.com/contents/videos_screenshots/%s/%s/preview.jpg"
                   % (cat, vid))
        dur_sec = 0
        dm = re.search(r'duration" content="(\d+)"', html)
        if dm:
            dur_sec = int(dm.group(1))
        if not dur_sec:
            dm = re.search(r'<div class="duration">([^<]+)</div>', html)
            if dm:
                parts = [int(x) for x in dm.group(1).strip().split(":")]
                dur_sec = 0
                for x in parts:
                    dur_sec = dur_sec * 60 + x
        if not dur_sec:
            dur_sec = 300
        slug = ""
        sm = re.search(r"/video/%s/([^/]+)/" % vid, page_url)
        if sm:
            slug = sm.group(1)
        remark = _fmt_dur(dur_sec)
        if "VIP 专属" in html or "is-vip" in html:
            remark = (remark + "·VIP") if remark else "VIP"
        _start_prefetch(vid, cat, dur_sec)
        content = ""
        cm = re.search(r'<meta name="description" content="([^"]*)"', html)
        if cm:
            content = re.sub(r"\s*-\s*爱微社区.*$", "", cm.group(1).strip())
        vod = {
            "vod_id": vid,
            "vod_name": title or vid,
            "vod_pic": pic,
            "vod_remarks": remark,
            "vod_content": content,
            "vod_play_from": "爱薇线路",
            "vod_play_url": "播放$%s|%s|%s|%s" % (vid, cat, dur_sec, slug),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        tail = "" if pg <= 1 else "%d/" % pg
        url = "%s/search/%s/%s" % (_SITE, urllib.parse.quote(key), tail)
        html = _list_html(url)
        return {"list": _parse_list(html), "page": pg, "pagecount": 9999,
                "limit": 20, "total": 999999}

    def playerContent(self, flag, id, vipFlags):
        parts = id.split("|")
        vid = parts[0] if len(parts) > 0 else ""
        cat = parts[1] if len(parts) > 1 else ""
        try:
            dur = int(parts[2]) if len(parts) > 2 and parts[2] else 300
        except Exception:
            dur = 300
        slug = parts[3] if len(parts) > 3 else ""
        if not vid.isdigit():
            m = re.search(r"/video/(\d+)/([^/]+)/", id)
            if m:
                vid, slug = m.group(1), m.group(2)
                cat = str((int(vid) // 1000) * 1000)
                html = _http_text("%s/video/%s/%s/" % (_SITE, vid, slug))
                dm = re.search(r'duration" content="(\d+)"', html)
                if dm:
                    dur = int(dm.group(1))
            else:
                return {"parse": 1, "url": id, "header": _HEADERS}
        v = int(vid)
        if not cat:
            cat = str((v // 1000) * 1000)
        page_url = "%s/video/%s/%s/" % (_SITE, vid, slug) if slug else ""
        first = _line_order(v)[0]
        m3u8 = "https://%s.jb-aiwei.cc/videos/%s/%s/index.m3u8" % (first, cat, vid)
        hdr = {"User-Agent": _UA}
        if page_url:
            hdr["Referer"] = page_url
        # 详情页已预取好：直接用，0 次探测
        pre = _PLAY_CACHE.get(vid)
        if pre:
            host_ok, count, seg_dur = pre
            local = _m3u8_url(host_ok, cat, vid, count, seg_dur)
            if local:
                return {"parse": 0, "url": local,
                        "header": {"User-Agent": _UA}}
        host_ok = ""
        for host in _line_order(v):
            seg0 = "https://%s.jb-aiwei.cc/videos/%s/%s/0000.jpg" % (host, cat, vid)
            if _head_status(seg0, timeout=5) == 200:
                host_ok = host
                break
        if host_ok:
            count, seg_dur = _find_count(host_ok, cat, vid, dur)
            _PLAY_CACHE[vid] = (host_ok, count, seg_dur)
            local = _m3u8_url(host_ok, cat, vid, count, seg_dur)
            if local:
                return {"parse": 0, "url": local,
                        "header": {"User-Agent": _UA}}

        return {"parse": 0, "url": m3u8, "header": hdr}
