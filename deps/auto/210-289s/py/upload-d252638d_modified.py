# coding=utf-8
import re, json, time, base64, threading, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests
from base.spider import Spider

_API = "https://api.yueseglobal.com"
_SITE = "https://ys.24fwwn44.icu"
_LANDING_URL = "https://yuese01.cc/"  # 最新地址中转页，失效时从这里提新地址
_API_KEY = b"LqzCOd16vnYhOHTz"      # 接口响应 AES-128-CBC，key = iv
_IMG_KEY = b"yuese!niubia!666"     # 封面 .aes 的 AES-128-CBC key，IV = 文件前 16 字节
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
_PAGE_LEN = 20
_COVER_PORT_RANGE = (10040, 10060)

_CATS = [
    ("all", "最新视频"), ("1", "国产视频"), ("16", "欧美情色"), ("48", "成人动漫"),
    ("22", "卡通动漫"), ("55", "国产传媒"), ("66", "国产主播"), ("65", "自拍偷拍"),
    ("30", "性情社"), ("64", "吃瓜黑料"), ("15", "日韩大片"), ("74", "AI剧情"),
    ("51", "家庭乱伦"), ("59", "直播裸聊"), ("2", "麻豆传媒"), ("62", "酒店探花"),
    ("5", "国产自拍"), ("67", "反差母狗"), ("49", "AI换脸"), ("52", "伦理影片"),
    ("57", "撸管必看"), ("68", "SM调教"), ("20", "强奸乱伦"), ("73", "短剧"),
    ("24", "黑料热点"), ("69", "学生空姐"), ("58", "偷情少妇"), ("61", "野战车震"),
    ("19", "国产传媒换脸"), ("23", "乱伦剧情"), ("7", "中文字幕"), ("26", "包罗万象"),
    ("4", "国产偷拍"), ("63", "百合女同"), ("60", "AV明星"), ("85", "大神精选"),
    ("56", "日韩无码"), ("18", "原创热点"), ("17", "日本无码"), ("47", "AV解说"),
    ("54", "欧美劲爆"), ("70", "SM重味"), ("42", "群P换妻"), ("36", "换脸"),
    ("41", "自慰系列"), ("39", "熟女少妇"), ("53", "人妻系列"), ("38", "口交视频"),
    ("46", "颜射系列"), ("50", "教师学生"), ("40", "巨乳尤物"), ("45", "制服诱惑"),
    ("43", "日韩精品"), ("44", "颜值正义"), ("29", "网暴"), ("8", "cosplay"),
    ("33", "台湾swag"), ("35", "网曝"), ("6", "国产裸聊"), ("28", "女同"),
    ("10", "主播视频"), ("71", "都市"), ("37", "主播"), ("9", "网友原创"),
    ("78", "出轨"), ("76", "禁忌"), ("79", "校园"), ("82", "古风"),
    ("75", "奇幻"), ("11", "国产盗摄"), ("3", "动漫"), ("77", "首发"),
    ("31", "探花"), ("86", "影视魔改"), ("72", "办公室"), ("21", "水果派解说"),
    ("80", "熟女"), ("81", "豪门"), ("32", "国产"), ("27", "户外"),
]

# ---------------------------------------------------------------- AES
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36, 0x6c, 0xd8, 0xab, 0x4d]

def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff

def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = _xtime(a); b >>= 1
    return r

def _rotl(x, n): return ((x << n) | (x >> (8 - n))) & 0xff
_SBOX = []
for _x in range(256):
    _inv = 0
    if _x:
        _inv = next(_y for _y in range(1, 256) if _mul(_x, _y) == 1)
    _SBOX.append(_inv ^ _rotl(_inv, 1) ^ _rotl(_inv, 2) ^ _rotl(_inv, 3) ^ _rotl(_inv, 4) ^ 0x63)
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i

class _PureAES:
    def __init__(self, key):
        self.nk = len(key) // 4; self.nr = self.nk + 6
        w = [list(key[i * 4:(i + 1) * 4]) for i in range(self.nk)]
        for i in range(self.nk, 4 * (self.nr + 1)):
            t = list(w[i - 1])
            if i % self.nk == 0:
                t = t[1:] + t[:1]; t = [_SBOX[x] for x in t]; t[0] ^= _RCON[i // self.nk - 1]
            elif self.nk > 6 and i % self.nk == 4:
                t = [_SBOX[x] for x in t]
            w.append([w[i - self.nk][j] ^ t[j] for j in range(4)])
        self.w = w
    def _add_rk(self, s, rnd):
        for c in range(4):
            for r in range(4): s[r][c] ^= self.w[rnd * 4 + c][r]
    def _sub(self, s, inv=False):
        box = _INV_SBOX if inv else _SBOX
        for r in range(4):
            for c in range(4): s[r][c] = box[s[r][c]]
    def _shift(self, s, inv=False):
        for r in range(1, 4):
            s[r] = s[r][-r:] + s[r][:-r] if inv else s[r][r:] + s[r][:r]
    def _mix(self, s, inv=False):
        for c in range(4):
            a = [s[r][c] for r in range(4)]
            if inv:
                s[0][c] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
                s[1][c] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
                s[2][c] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
                s[3][c] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)
            else:
                s[0][c] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
                s[3][c] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)
    def _block(self, blk, dec=False):
        s = [[blk[4 * c + r] for c in range(4)] for r in range(4)]
        if not dec:
            self._add_rk(s, 0)
            for rnd in range(1, self.nr):
                self._sub(s); self._shift(s); self._mix(s); self._add_rk(s, rnd)
            self._sub(s); self._shift(s); self._add_rk(s, self.nr)
        else:
            self._add_rk(s, self.nr)
            for rnd in range(self.nr - 1, 0, -1):
                self._shift(s, True); self._sub(s, True); self._add_rk(s, rnd); self._mix(s, True)
            self._shift(s, True); self._sub(s, True); self._add_rk(s, 0)
        return bytes(s[r][c] for c in range(4) for r in range(4))
    def encrypt_block(self, blk): return self._block(blk)
    def decrypt_block(self, blk): return self._block(blk, True)

def _strip_pad(data):
    if not data: return data
    n = data[-1]
    if 1 <= n <= 16 and data[-n:] == bytes([n]) * n: return data[:-n]
    return data.rstrip(b"\x00")

try:
    from Crypto.Cipher import AES as _CryptoAES
    def _aes_cbc_decrypt(key, iv, data):
        return _strip_pad(_CryptoAES.new(key, _CryptoAES.MODE_CBC, iv).decrypt(data))
    _USE_CRYPTO = True
except Exception:
    def _aes_cbc_decrypt(key, iv, data):
        a, out, prev = _PureAES(key), b"", iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            if len(blk) < 16: break
            out += bytes(x ^ y for x, y in zip(a.decrypt_block(blk), prev))
            prev = blk
        return _strip_pad(out)
    _USE_CRYPTO = False

def _ys_decrypt(content):
    """接口 content：{encrypt:1, encryptData} → 解密后的真实对象；否则原样。"""
    if isinstance(content, dict) and content.get("encrypt") == 1 and content.get("encryptData"):
        try:
            raw = base64.b64decode(content["encryptData"])
            return json.loads(_aes_cbc_decrypt(_API_KEY, _API_KEY, raw).decode("utf-8"))
        except Exception:
            return None
    return content

def _decrypt_cover_bytes(raw):
    """封面 .aes：前 16 字节 IV，余下 AES-128-CBC(key=yuese!niubia!666) → JPEG。"""
    if not raw or len(raw) <= 16: return None
    try: pt = _aes_cbc_decrypt(_IMG_KEY, raw[:16], raw[16:])
    except Exception: return None
    if not pt or pt[:2] != b"\xff\xd8": return None
    return pt

# ---------------------------------------------------------------- 网络
def _http_get_bytes(url, timeout=25):
    try:
        r = requests.get(url, headers={"User-Agent": _UA}, timeout=timeout)
        if r.status_code == 200: return r.content
    except Exception: pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp: return resp.read()
    except Exception: return None

def _abs_url(base, ref): return urllib.parse.urljoin(base, ref)

def _site_reachable(url, timeout=3):
    try:
        r = requests.get(url, headers={"User-Agent": _UA}, timeout=timeout)
        return r.status_code == 200 and ("月色".encode("utf-8") in r.content or b"flutter" in r.content.lower())
    except Exception:
        return False

def _resolve_latest_site():
    try:
        raw = _http_get_bytes(_LANDING_URL, timeout=5)
        if not raw: return None
        html = raw.decode("utf-8", "ignore")
        m = re.search(r"window\.location\.href\s*=\s*['\"](https?://[^'\"]+)['\"]", html)
        if m:
            raw = _http_get_bytes(m.group(1), timeout=5)
            if not raw: return None
            html = raw.decode("utf-8", "ignore")
        m = re.search(r"domainsH5Codes\s*=\s*\[\[([0-9,\s]+)\]", html)
        if m:
            codes = [int(x) for x in m.group(1).split(",") if x.strip().isdigit()]
            if codes: return "".join(chr(c) for c in codes).rstrip("/")
        m = re.search(r"最新地址[^<]{0,80}(https?://[a-zA-Z0-9.-]+)", html)
        if m: return m.group(1).rstrip("/")
    except Exception:
        pass
    return None

# ---------------------------------------------------------------- 本机服务：解密封面 + 转播 HLS
_COVER_CACHE, _COVER_LOCK = {}, threading.Lock()
_COVER_STATE = {"port": 0, "server": None}

def _fetch_cover(url):
    return _decrypt_cover_bytes(_http_get_bytes(url, timeout=20))

class _LocalHandler(BaseHTTPRequestHandler):
    """本机服务：/cover 解密封面；/play.m3u8、/seg、/key 转播 HLS。"""
    def log_message(self, *args): pass
    def _fail(self, code, body=b""):
        try:
            self.send_response(code); self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            if body: self.wfile.write(body)
        except Exception: pass
    def _send_bytes(self, body, ctype):
        try:
            self.send_response(200); self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        except Exception: pass
    def _serve_cover(self, qs):
        url = (qs.get("u") or [""])[0]
        if not url: return self._fail(400, b"missing u")
        img = _COVER_CACHE.get(url)
        if img is None:
            img = _fetch_cover(url)
            if img:
                with _COVER_LOCK:
                    if len(_COVER_CACHE) > 200: _COVER_CACHE.clear()
                    _COVER_CACHE[url] = img
        if not img: return self._fail(502, b"cover failed")
        self._send_bytes(img, "image/jpeg")
    def _serve_play(self, qs):
        """/play.m3u8?u=<master 地址>：取 master→取最高码率 variant→重写为本机地址。"""
        master = (qs.get("u") or [""])[0]
        if not master: return self._fail(400, b"missing u")
        base_local = "http://127.0.0.1:%d" % _COVER_STATE["port"]
        mraw = _http_get_bytes(master)
        if not mraw: return self._fail(502, b"master failed")
        mtext = mraw.decode("utf-8", "ignore")
        best_ref, best_bw = None, -1
        lines = mtext.splitlines()
        for i, line in enumerate(lines):
            s = line.strip()
            if s.startswith("#EXT-X-STREAM-INF"):
                m = re.search(r"BANDWIDTH=(\d+)", s)
                bw = int(m.group(1)) if m else 0
                for j in range(i + 1, len(lines)):
                    ref = lines[j].strip()
                    if ref and not ref.startswith("#"):
                        if bw >= best_bw: best_bw, best_ref = bw, ref
                        break
        if best_ref:
            vurl = _abs_url(master, best_ref); vraw = _http_get_bytes(vurl)
            if not vraw: return self._fail(502, b"variant failed")
            vtext, vbase = vraw.decode("utf-8", "ignore"), vurl
        else:
            vtext, vbase = mtext, master
        out = []
        for line in vtext.splitlines():
            s = line.strip()
            if s.startswith("#EXT-X-KEY"):
                m = re.search(r'URI="([^"]+)"', s)
                if m: s = s[:m.start(1)] + base_local + "/key?u=" + urllib.parse.quote(_abs_url(vbase, m.group(1)), safe="") + s[m.end(1):]
                out.append(s)
            elif s and not s.startswith("#"):
                out.append(base_local + "/seg?u=" + urllib.parse.quote(_abs_url(vbase, s), safe=""))
            else: out.append(line)
        self._send_bytes(("\n".join(out) + "\n").encode("utf-8"), "application/vnd.apple.mpegurl")
    def _serve_file(self, qs, timeout, ctype):
        url = (qs.get("u") or [""])[0]
        if not url: return self._fail(400, b"missing u")
        data = _http_get_bytes(url, timeout=timeout)
        if data is None: return self._fail(502, b"failed")
        self._send_bytes(data, ctype)
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path); qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/cover": self._serve_cover(qs)
        elif parsed.path == "/play.m3u8": self._serve_play(qs)
        elif parsed.path == "/seg": self._serve_file(qs, 30, "video/MP2T")
        elif parsed.path == "/key": self._serve_file(qs, 15, "application/octet-stream")
        else: self._fail(404, b"not found")

def _start_cover_server():
    with _COVER_LOCK:
        if _COVER_STATE["port"]: return int(_COVER_STATE["port"])
        for port in range(_COVER_PORT_RANGE[0], _COVER_PORT_RANGE[1]):
            try: server = ThreadingHTTPServer(("127.0.0.1", port), _LocalHandler)
            except OSError: continue
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            _COVER_STATE["port"] = port; _COVER_STATE["server"] = server
            return port
    return 0

# ---------------------------------------------------------------- 工具
def _fmt_len(sec):
    try: sec = int(sec)
    except Exception: return ""
    if sec <= 0: return ""
    m, s = divmod(sec, 60); h, m = divmod(m, 60)
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%02d:%02d" % (m, s))

def _fmt_num(n):
    try: n = int(n)
    except Exception: return ""
    if n <= 0: return ""
    if n >= 10000: return "%.1f万" % (n / 10000.0)
    return str(n)

# ---------------------------------------------------------------- Spider
class Spider(Spider):
    def getName(self): return "月色视频"
    def init(self, extend=""):
        self._sess = requests.Session()
        self._sess.headers.update({"User-Agent": _UA})
        self._cover_port = _start_cover_server()
        self._site = _SITE
        self._site_checked = False
        try: self._ensure_site()
        except Exception: pass
        return {"code": 0, "msg": "init ok"}
    def _ensure_site(self):
        if self._site_checked: return self._site
        self._site_checked = True
        if not _site_reachable(_SITE):
            latest = None
            for _ in range(2):
                latest = _resolve_latest_site()
                if latest: break
            if latest: self._site = latest
        return self._site
    def _api_post(self, path, params):
        url = _API + "/" + path
        data = json.dumps(params or {}).encode("utf-8")
        raw = None
        try:
            r = self._sess.post(url, data=data, headers={"Content-Type": "application/json"}, timeout=8)
            if r.status_code == 200: raw = r.content
        except Exception:
            return {}
        if raw is None: return {}
        try: d = json.loads(raw.decode("utf-8", "ignore"))
        except Exception: return {}
        content = _ys_decrypt(d.get("content"))
        if content is None: return {}
        # 有的接口解密后还是 {error, content} 双层
        if isinstance(content, dict) and "content" in content and "error" in content:
            return content.get("content") or {}
        return content
    def _pic(self, aes_url):
        """把 .aes 封面地址换成本机解密服务地址；服务起不来时返回空。"""
        if not aes_url or not self._cover_port: return ""
        return "http://127.0.0.1:%d/cover?u=%s" % (self._cover_port, urllib.parse.quote(aes_url, safe=""))
    def _vod(self, v):
        try: vid = int(v.get("video_id") or 0)
        except Exception: return None
        name = (v.get("title") or "").strip()
        if not vid or not name: return None
        remarks = _fmt_len(v.get("duration"))
        if v.get("is_hd"): remarks = (remarks + " · 高清") if remarks else "高清"
        return {"vod_id": str(vid), "vod_name": name, "vod_pic": self._pic(v.get("video_img") or ""), "vod_remarks": remarks}
    def _list(self, items):
        out, seen = [], set()
        for v in items or []:
            item = self._vod(v)
            if item and item["vod_id"] not in seen: seen.add(item["vod_id"]); out.append(item)
        return out
    def _page(self, content, pg):
        try: total = int(content.get("total") or 0)
        except Exception: total = 0
        try: per = int(content.get("per_page") or _PAGE_LEN)
        except Exception: per = _PAGE_LEN
        if per <= 0: per = _PAGE_LEN
        pagecount = (total + per - 1) // per if total else 1
        return {"list": self._list(content.get("data") or []), "page": pg,
                "pagecount": min(pagecount, 5000), "limit": 90, "total": total}
    def homeContent(self, filter):
        return {"class": [{"type_id": tid, "type_name": name} for tid, name in _CATS], "list": [], "filters": {}}
    def homeVideoContent(self):
        return {"list": []}
    def categoryContent(self, tid, pg, filter, extend):
        try: pg = int(pg)
        except Exception: pg = 1
        pg = max(pg, 1); tid = str(tid)
        params = {"page": pg, "size": _PAGE_LEN, "sort": "latest"}
        if tid != "all":
            try: params["categories"] = int(tid)
            except Exception: return {"list": []}
        content = self._api_post("videos/index", params)
        if not isinstance(content, dict) or "data" not in content: return {"list": []}
        return self._page(content, pg)
    def detailContent(self, ids):
        try: vid = int(str(ids[0]).strip())
        except Exception: return {"list": []}
        c = self._api_post("videos/detail", {"id": vid})
        if not isinstance(c, dict) or not c.get("video_id"): return {"list": []}
        name = (c.get("title") or "").strip()
        remarks = []
        length = _fmt_len(c.get("duration"))
        if length: remarks.append("时长 " + length)
        if c.get("is_hd"): remarks.append("高清")
        if c.get("file_dimensions"): remarks.append(str(c.get("file_dimensions")))
        if c.get("vip_required"): remarks.append("VIP")
        cats = c.get("categories") or []
        type_name = (cats[0].get("title") or "").strip() if cats else ""
        return {"list": [{"vod_id": str(vid), "vod_name": name, "vod_pic": self._pic(c.get("video_img") or ""),
                          "type_name": type_name,
                          "vod_tag": ",".join(str(t) for t in (c.get("tags") or []) if t) if isinstance(c.get("tags"), list) else "",
                          "vod_remarks": " · ".join(remarks), "vod_actor": "", "vod_director": "",
                          "vod_content": (c.get("description") or "").strip(),
                          "vod_play_from": "月色视频", "vod_play_url": "播放$%d" % vid}]}
    def _js_url(self, vid):
        bucket = (vid // 1000) * 1000
        return ("https://yuese.b-cdn.net/hls/contents/videos/%d/%d/,"
                "%d.mp4,%d_720p.mp4,.urlset/list-f1-v1-a1.m3u8" % (bucket, vid, vid, vid))
    def _to_f1(self, url):
        if not url or "master.m3u8" not in url: return url
        return url.replace("master.m3u8", "list-f1-v1-a1.m3u8")
    def _play_url(self, cdn_url):
        if not cdn_url or not cdn_url.startswith("http"): return ""
        return cdn_url
    def playerContent(self, flag, id, vipFlags):
        try:
            raw = str(id).strip().split("$")[-1]
            parts = raw.split("|")
            vid = int(parts[0])
            line_idx = int(parts[1]) if len(parts) > 1 else None
        except Exception:
            return {"parse": 1, "url": "", "header": ""}
        if line_idx is not None:
            if line_idx == 2:
                return {"parse": 0, "url": self._play_url(self._js_url(vid)), "header": ""}
            try:
                r = self._api_post("videos/switch_line", {"video_id": vid, "line_idx": line_idx})
                url = (r.get("video_url") or "").strip() if isinstance(r, dict) else ""
                if url.startswith("http"):
                    return {"parse": 0, "url": self._play_url(self._to_f1(url)), "header": ""}
            except Exception:
                pass
            c = self._api_post("videos/detail", {"id": vid})
            if isinstance(c, dict):
                url = (c.get("video_url") or "").strip()
                if url.startswith("http"):
                    return {"parse": 0, "url": self._play_url(self._to_f1(url)), "header": ""}
            return {"parse": 0, "url": self._play_url(self._js_url(vid)), "header": ""}
        return {"parse": 0, "url": self._play_url(self._js_url(vid)), "header": ""}
    def searchContent(self, key, quick, pg):
        try: pg = int(pg)
        except Exception: pg = 1
        pg = max(pg, 1); key = (key or "").strip()
        if not key: return {"list": []}
        content = self._api_post("videos/search", {"keyword": key, "page": pg, "size": 24, "sort": "latest"})
        if not isinstance(content, dict) or "data" not in content: return {"list": []}
        return self._page(content, pg)
    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)
    def isVideoFormat(self, url):
        return False
    def manualVideoCheck(self):
        return False
    def localProxy(self, param):
        return [200, "video/MP2T", None, ""]
