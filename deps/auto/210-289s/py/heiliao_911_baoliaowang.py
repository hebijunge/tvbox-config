# -*- coding: utf-8 -*-
# TVBox Python 影视/资讯源：911爆料网 (d3gn4v6ng8b20o.cloudfront.net)
# ============================================================
# 修复（2026-11-09）：Session 请求补 proxies——_fetch 与 localProxy 的
#   session.get 均带 proxies=self.session.proxies or None（壳注入的代理
#   不带上则被墙站直连失败）。其余未动（搜索翻页本来就是 pg+1/total 0）。
# 修复 v2（2026-11-09，真站实跑后修：分类/内容/封面三问题）：
#   1. 分类：homeContent 排除词去掉“往期”（与 51 同模板同步；911 站内暂无往期分类）。
#   2. 内容：详情播放地址改取播放器 JSON 的 "video":{"url":...}（m3u8 需先去 \/ 转义，旧正则匹配不上，之前播不了）；
#      标题为空的热门卡片抓详情页 h1 补标题，无播放器 JSON 的下线旧帖直接丢弃。
#   3. 封面：图床返回 AES-128-CBC 加密字节（非真图），封面一律走壳 9978 代理，localProxy 下载→解密→按魔数返回真图；
#      key/iv 运行时从站内图片 JS 现取（_ 分隔十进制字符码，1 小时缓存），值不进文件；详情封面改取 itemprop="image"。
# 修复 v2.1（2026-11-09，真站实跑后补修）：分类/搜索翻页改 {分类}/N/、/search/词/N/
#   （/page/N/ 在 51 返回 410、在 911 返回 404，第 2 页起一直是空的）；详情合集
#   多段视频全取出来做选集（之前只取第 1 个 video.url，每日大赛只剩第 1 段）。

import re
import json
import time
import urllib.parse
import urllib.request

try:
    import requests
    _HAS_REQUESTS = True
except Exception:
    _HAS_REQUESTS = False
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass


# ---- 纯 Python AES（复用 aihuangdou.py 的实现；真机走 javax/crypto 快路径，见 _aes_cbc_decrypt）----
def _gf_mul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = ((a << 1) & 0xFF) ^ (0x1B if hi else 0)
        b >>= 1
    return p


def _build_sboxes():
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if _gf_mul(i, j) == 1:
                inv[i] = j
                break

    def rotl8(x, n):
        return ((x << n) | (x >> (8 - n))) & 0xFF
    sbox = [0] * 256
    for i in range(256):
        a = inv[i]
        sbox[i] = (a ^ rotl8(a, 1) ^ rotl8(a, 2) ^ rotl8(a, 3) ^ rotl8(a, 4) ^ 0x63) & 0xFF
    inv_sbox = [0] * 256
    for i, v in enumerate(sbox):
        inv_sbox[v] = i
    return sbox, inv_sbox


_SBOX, _INV_SBOX = _build_sboxes()


def _expand_key(key):
    rcon = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)
    w = [0] * 44
    for i in range(4):
        w[i] = (key[4 * i] << 24) | (key[4 * i + 1] << 16) | (key[4 * i + 2] << 8) | key[4 * i + 3]
    for i in range(4, 44):
        t = w[i - 1]
        if i % 4 == 0:
            t = ((_SBOX[(t >> 16) & 0xFF] << 24) | (_SBOX[(t >> 8) & 0xFF] << 16) |
                 (_SBOX[t & 0xFF] << 8) | _SBOX[(t >> 24) & 0xFF]) ^ (rcon[i // 4 - 1] << 24)
        w[i] = w[i - 4] ^ t
    rk = []
    for r in range(11):
        kb = []
        for k in range(4):
            ww = w[r * 4 + k]
            kb += [(ww >> 24) & 0xFF, (ww >> 16) & 0xFF, (ww >> 8) & 0xFF, ww & 0xFF]
        rk.append(kb)
    return rk


def _aes_ecb_decrypt_pure(data, key):
    rk = _expand_key(key)
    out = []
    for off in range(0, len(data), 16):
        s = [data[off + i] ^ rk[10][i] for i in range(16)]
        for r in range(9, 0, -1):
            s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11],
                 s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
            s = [_INV_SBOX[x] for x in s]
            s = [s[i] ^ rk[r][i] for i in range(16)]
            o = [0] * 16
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
                o[4 * c] = _gf_mul(0x0E, a0) ^ _gf_mul(0x0B, a1) ^ _gf_mul(0x0D, a2) ^ _gf_mul(0x09, a3)
                o[4 * c + 1] = _gf_mul(0x09, a0) ^ _gf_mul(0x0E, a1) ^ _gf_mul(0x0B, a2) ^ _gf_mul(0x0D, a3)
                o[4 * c + 2] = _gf_mul(0x0D, a0) ^ _gf_mul(0x09, a1) ^ _gf_mul(0x0E, a2) ^ _gf_mul(0x0B, a3)
                o[4 * c + 3] = _gf_mul(0x0B, a0) ^ _gf_mul(0x0D, a1) ^ _gf_mul(0x09, a2) ^ _gf_mul(0x0E, a3)
            s = o
        s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11],
             s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
        s = [_INV_SBOX[x] for x in s]
        s = [s[i] ^ rk[0][i] for i in range(16)]
        out += s
    return bytes(bytearray(out))


def _aes_cbc_decrypt_pure(key, iv, data):
    out = bytearray()
    prev = list(iv)
    for off in range(0, len(data), 16):
        block = bytes(bytearray(data[off:off + 16]))
        dec = _aes_ecb_decrypt_pure(block, key)
        out += bytes(bytearray([dec[i] ^ prev[i] for i in range(16)]))
        prev = list(block)
    return bytes(out)

class Spider(BaseSpider):
    def init(self, extend=""):
        pass

    def __init__(self):
        super(Spider, self).__init__()
        self.site_name = "911爆料网"
        self.site_url = "https://d3gn4v6ng8b20o.cloudfront.net"
        self.entry_path = "/"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.site_url + "/",
        }
        self.session = requests.Session() if _HAS_REQUESTS else None
        if self.session:
            self.session.headers.update(self.headers)

    def _fetch(self, url, timeout=15):
        for _ in range(3):
            try:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=timeout, proxies=self.session.proxies or None)
                    if r.status_code == 200:
                        return r.text
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
                    for cs in ("utf-8", "gbk", "gb2312"):
                        try:
                            return raw.decode(cs)
                        except Exception:
                            continue
                    return raw.decode("utf-8", errors="ignore")
            except Exception:
                time.sleep(0.5)
        return ""

    def _abs(self, path):
        if not path:
            return ""
        path = path.strip()
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("//"):
            return "https:" + path
        return urllib.parse.urljoin(self.site_url + "/", path)

    @staticmethod
    def _clean(s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        for k, v in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " "), ("&quot;", "\""), ("&#039;", "'")):
            s = s.replace(k, v)
        return s.strip()

    def _format_pic(self, pic_url):
        # 封面是 AES 加密字节，直接给壳真实地址解不出图；一律走壳 9978 代理，
        # 由 localProxy 下载→解密→按魔数返回真图（见 _cover_cfg/_decrypt_cover_url）
        if not pic_url:
            return ""
        pic_url = self._abs(pic_url)
        if pic_url.startswith("data:"):
            return ""
        return self._proxy_pic(pic_url)


    # ---- 封面 AES 解密（v2，2026-11-09 真站实测）----
    # 图床（pic.gyezbp.cn / pic.hdhwqx.cn）返回的不是真图，是 AES-128-CBC 加密字节
    # （Content-Type: binary/octet-stream，头字节无图片魔数，壳直接加载必空白）。
    # key/iv 在站内图片 JS 的 AES.decrypt 调用处，以 _ 分隔的十进制字符码形式出现，
    # 运行时现取现解析（值不进文件），1 小时缓存。解密：AES-128-CBC + Pkcs7，
    # key/iv 按 UTF-8 文本直接用（不按十六进制解码），已用 openssl 交叉验证出真 JPEG。
    @staticmethod
    def _aes_cbc_decrypt(key, iv, data):
        # javax.crypto（Jython 真机）-> Crypto -> cryptography -> 纯 Python
        try:
            from javax.crypto import Cipher as _JCipher
            from javax.crypto.spec import SecretKeySpec as _JKey, IvParameterSpec as _JIV
            c = _JCipher.getInstance("AES/CBC/PKCS5Padding")
            c.init(_JCipher.DECRYPT_MODE, _JKey(key, "AES"), _JIV(iv))
            out = c.doFinal(bytearray(data))
            return bytes(bytearray(out))
        except Exception:
            pass
        try:
            from Crypto.Cipher import AES as _AES
            return _AES.new(key, _AES.MODE_CBC, iv).decrypt(data)
        except Exception:
            pass
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher as _CC, algorithms as _CA, modes as _CM
            dec = _CC(_CA.AES(key), _CM.CBC(iv)).decryptor()
            return dec.update(data) + dec.finalize()
        except Exception:
            pass
        try:
            if len(key) == 16 and len(data) % 16 == 0:
                return _aes_cbc_decrypt_pure(key, iv, data)
        except Exception:
            pass
        return b""

    @staticmethod
    def _pkcs7_unpad(pt):
        if not pt:
            return b""
        pad = pt[-1]
        if 1 <= pad <= 16 and len(pt) >= pad and pt[-pad:] == bytes([pad]) * pad:
            return pt[:-pad]
        return pt

    @staticmethod
    def _img_mime(data):
        if data[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        if data[:3] == b"GIF":
            return "image/gif"
        return ""

    def _decrypt_cover_bytes(self, raw, key, iv):
        if not raw or not key or not iv or len(raw) % 16 != 0:
            return b"", ""
        pt = self._aes_cbc_decrypt(key, iv, raw)
        if not pt:
            return b"", ""
        pt = self._pkcs7_unpad(pt)
        if pt[:3] == b"\xff\xd8\xff":
            end = pt.rfind(b"\xff\xd9")
            if end != -1:
                pt = pt[:end + 2]
        mime = self._img_mime(pt)
        if not mime:
            return b"", ""
        return pt, mime

    def _fetch_bytes(self, url, timeout=15):
        try:
            if self.session:
                r = self.session.get(url, headers=self.headers, timeout=timeout, proxies=self.session.proxies or None)
                if r.status_code == 200 and r.content:
                    return r.content
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception:
            return b""
        return b""

    def _cover_cfg(self, force=False):
        import time as _time
        now = _time.time()
        if not force and getattr(self, "_cfg_cache", None) and now - self._cfg_cache[0] < 3600:
            return self._cfg_cache[1]
        cfg = {"key": b"", "iv": b""}
        try:
            home = self._fetch(self.site_url + self.entry_path)
            js_url = ""
            for m in re.finditer(r'<script[^>]*src=[\x22\x27]([^\x22\x27]+)[\x22\x27]', home or "", re.I):
                u = m.group(1)
                if "image" in u.lower() and u.split("?")[0].lower().endswith(".js"):
                    js_url = self._abs(u)
                    break
            if js_url:
                js = self._fetch(js_url)
                dec = []
                for c in re.findall(r'["\']([0-9]+(?:_[0-9]+)+)["\']', js or ""):
                    try:
                        t = "".join(chr(int(x)) for x in c.split("_"))
                    except Exception:
                        continue
                    if len(t) == 16:
                        dec.append(t)
                if len(dec) >= 2:
                    cfg["key"] = dec[0].encode("utf-8")
                    cfg["iv"] = dec[1].encode("utf-8")
        except Exception:
            pass
        self._cfg_cache = (now, cfg)
        return cfg

    def _decrypt_cover_url(self, url):
        try:
            raw = self._fetch_bytes(url)
        except Exception:
            raw = b""
        if not raw:
            return "", b""
        mime = self._img_mime(raw)
        if mime:
            return mime, raw
        for force in (False, True):
            cfg = self._cover_cfg(force=force)
            if not cfg["key"] or not cfg["iv"]:
                continue
            body, mime = self._decrypt_cover_bytes(raw, cfg["key"], cfg["iv"])
            if body:
                return mime, body
        return "", b""

    def _proxy_pic(self, cipher_url):
        # 壳自带代理端口 9978（不是源自己起的 9979+）：壳按 from 找到本源，再调 localProxy
        if not cipher_url:
            return ""
        return ("http://127.0.0.1:9978/proxy?do=py&from=%s&type=pic&url=%s"
                % (urllib.parse.quote(self.getName(), safe=""),
                   urllib.parse.quote(cipher_url, safe="")))

    def _fetch_title(self, url, timeout=8):
        # 只给标题为空的热门卡片补标题：抓详情页 h1；无播放器 JSON 则视为下线旧帖，返回 ""
        try:
            html = ""
            if self.session:
                r = self.session.get(url, headers=self.headers, timeout=timeout, proxies=self.session.proxies or None)
                if r.status_code == 200:
                    html = r.text
            if not html:
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            return ""
        if not html or '"video":{"url":"' not in html:
            return ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
        return self._clean(m.group(1)) if m else ""

    def getName(self):
        return self.site_name

    def homeContent(self, filter):
        classes = []
        seen = set()

        html = self._fetch(self.site_url + self.entry_path)
        if html:
            for m in re.finditer(r"href=[\x22\x27]([^\x22\x27\s]*?/category/[^\x22\x27\s]+)[\x22\x27][^>]*>(.*?)</a>", html, re.I):
                href, raw_name = m.group(1).strip(), m.group(2)
                name = self._clean(raw_name)
                if not name or any(k in name for k in ("首页", "留言", "下载", "APP", "公告", "群", "关于", "合作", "常见问题", "充值")):
                    continue
                tid = self._abs(href)
                if tid not in seen and tid.rstrip("/") != self.site_url.rstrip("/"):
                    seen.add(tid)
                    classes.append({"type_id": tid, "type_name": name})

        if not classes:
            classes = [
                {"type_id": self.site_url + "/category/jrgb/", "type_name": "今日大瓜"},
                {"type_id": self.site_url + "/category/aidj/", "type_name": "AI短剧"},
                {"type_id": self.site_url + "/category/mrds/", "type_name": "每日大赛"},
                {"type_id": self.site_url + "/category/ssdbl/", "type_name": "热点吃瓜"},
                {"type_id": self.site_url + "/category/blqw/", "type_name": "猎奇吃瓜"},
                {"type_id": self.site_url + "/category/hjsq/", "type_name": "海角社区"},
                {"type_id": self.site_url + "/category/crfys/", "type_name": "午夜剧场"},
                {"type_id": self.site_url + "/category/thjx/", "type_name": "探花经典"},
                {"type_id": self.site_url + "/category/fljq/", "type_name": "福利视频"},
                {"type_id": self.site_url + "/category/dmhv/", "type_name": "动漫天堂"},
                {"type_id": self.site_url + "/category/crlz/", "type_name": "网黄专辑"},
                {"type_id": self.site_url + "/category/bgzq/", "type_name": "反差爆料"},
                {"type_id": self.site_url + "/category/tksm/", "type_name": "偷窥泄密"},
                {"type_id": self.site_url + "/category/rmgb/", "type_name": "独家爆料"},
                {"type_id": self.site_url + "/category/xyss/", "type_name": "校园吃瓜"},
                {"type_id": self.site_url + "/category/whbl/", "type_name": "网红黑料"},
                {"type_id": self.site_url + "/category/zksr/", "type_name": "SM专区"},
                {"type_id": self.site_url + "/category/slec/", "type_name": "影视床戏"},
                {"type_id": self.site_url + "/category/sgpjs/", "type_name": "水果派解说"},
                {"type_id": self.site_url + "/category/rlph/", "type_name": "黑料排行"},
                {"type_id": self.site_url + "/category/mxhl/", "type_name": "明星吃瓜"},
                {"type_id": self.site_url + "/category/kpzj/", "type_name": "看片专辑"},
                {"type_id": self.site_url + "/category/ntll/", "type_name": "男男女女"}
            ]
        return {"class": classes, "filters": {}}

    def _parse_cards(self, html):
        cards = []
        seen = set()

        blocks = re.findall(r"<article[^>]*>(.*?)</article>", html, re.S | re.I)
        if not blocks:
            blocks = re.findall(r"(<a[^>]*href=[\x22\x27][^\x22\x27]*?/archives/\d+/[^\x22\x27]*[\x22\x27][^>]*>.*?</a>)", html, re.S | re.I)
        if not blocks:
            blocks = [html]

        for blk in blocks:
            if "ad-item" in blk or "post-card-ads" in blk:
                continue

            lm = re.search(r"href=[\x22\x27]([^\x22\x27\s]*?/archives/\d+/[^\x22\x27\s]*)[\x22\x27]", blk, re.I)
            if not lm:
                continue

            href = lm.group(1)
            vid = self._abs(href)
            if vid in seen or vid.rstrip("/") == self.site_url.rstrip("/"):
                continue
            seen.add(vid)

            title = ""
            tm = re.search(r"<h2[^>]*class=[\x22\x27][^\x22\x27]*?post-card-title[^\x22\x27]*?[\x22\x27][^>]*>(.*?)</h2>", blk, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                tm2 = re.search(r"title=[\x22\x27]([^\x22\x27\n]+)[\x22\x27]", blk, re.I)
                if tm2:
                    title = self._clean(tm2.group(1))
            if not title:
                am = re.search(r"alt=[\x22\x27]([^\x22\x27\n]+)[\x22\x27]", blk, re.I)
                if am:
                    title = self._clean(am.group(1))
            pic = ""
            pm_direct = re.search(r"loadBannerDirect\s*\(\s*[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
            if pm_direct:
                pic = self._format_pic(pm_direct.group(1))
            if not pic:
                pm = re.search(r"(?:x-bg-loader-url|z-bg-loader-url|z-image-loader-url|data-original|data-src)=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
                if pm:
                    pic = self._format_pic(pm.group(1))
                else:
                    pm_src = re.search(r"src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", blk, re.I)
                    if pm_src and not pm_src.group(1).startswith("data:") and "home-cover-placeholder" not in pm_src.group(1):
                        pic = self._format_pic(pm_src.group(1))

            if not title or len(title) < 2:
                # 标题为空的卡片（热门区标题由 JS 填充，静态 HTML 里没有）：
                # 抓详情页 h1 补标题；详情页无播放器 JSON 说明是已下线/跳活动页的旧帖，直接丢弃
                title = self._fetch_title(vid)
            if not title or len(title) < 2:
                continue

            remark = ""
            rm = re.search(r"content=[\x22\x27](\d{4}-\d{2}-\d{2})[^\x22\x27]*[\x22\x27]", blk, re.I)
            if rm:
                remark = rm.group(1)
            if not remark:
                rm2 = re.search(r"(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)", blk, re.I)
                if rm2:
                    remark = self._clean(rm2.group(1))

            cards.append({"vod_id": vid, "vod_name": title, "vod_pic": pic, "vod_remarks": remark})
        return cards

    def homeVideoContent(self):
        html = self._fetch(self.site_url + self.entry_path)
        return {"list": self._parse_cards(html)[:20]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = str(tid)
        if not url.startswith("http"):
            url = self._abs(url)

        if pg > 1:
            # 真翻页是 {分类}/N/，/page/N/ 返回 410/404
            url = url.rstrip("/") + "/%d/" % pg

        html = self._fetch(url)
        items = self._parse_cards(html)
        return {"list": items, "page": pg, "pagecount": pg + 1 if len(items) >= 10 else pg, "limit": len(items), "total": 0}

    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        url = self._abs(vid)
        html = self._fetch(url)

        title = ""
        tm = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
        if tm:
            title = self._clean(tm.group(1))
        if not title:
            tm = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1).split("-")[0].split("_")[0])

        pic = ""
        pm_direct = re.search(r"loadBannerDirect\s*\(\s*[\x22\x27]([^\x22\x27\s]+)[\x22\x27]", html, re.I)
        if pm_direct:
            pic = self._format_pic(pm_direct.group(1))
        if not pic:
            # 详情封面取 schema.org 的 itemprop="image"（文章配图）；不要取第一个 src=（那是 jquery.js）
            pm = re.search(r'itemprop=[\x22\x27]image[\x22\x27][^>]*content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]', html, re.I)
            if not pm:
                pm = re.search(r'content=[\x22\x27]([^\x22\x27\s]+)[\x22\x27][^>]*itemprop=[\x22\x27]image[\x22\x27]', html, re.I)
            if pm:
                pic = self._format_pic(pm.group(1))

        play_url = ""
        # 播放地址在播放器 JSON 里："video":{"url":"https:\/\/hls...m3u8?auth_key=..."}，
        # 必须先取这个字段（旧正则匹配不上 \/ 转义的地址，之前播不了）。
        # 合集文章有多个视频（如每日大赛 NO1-NO10 各一段），全取出来按文档顺序
        # 与 NO.x 小标题配对做选集；只取第一个的话合集只剩第 1 段。
        # 先抓 video.url：video_ads_url / pre_ads / post_ads 里的 m3u8 是广告。
        play_urls = []
        for vm in re.finditer(r'"video":\s*\{\s*"url":\s*"((?:https?:)?\\/\\/[^"]+?\.m3u8[^"]*)"', html, re.I):
            u = vm.group(1).replace("\\/", "/")
            if u and u not in play_urls:
                play_urls.append(u)
        if not play_urls:
            for vm in re.finditer(r'"video":\s*\{\s*"url":\s*"((?:https?:)?\\/\\/[^"]+?\.(?:mp4|mov)[^"]*)"', html, re.I):
                u = vm.group(1).replace("\\/", "/")
                if u and u not in play_urls:
                    play_urls.append(u)
        if play_urls:
            heads = [m.group(1) for m in re.finditer(r'NO\.?\d+\s*[:：]?\s*网友【([^】]{1,20})】', html)]
            eps = []
            for i, u in enumerate(play_urls):
                if len(play_urls) == 1:
                    name = "正片"
                elif i < len(heads):
                    name = ("NO%d " % (i + 1) + heads[i]).replace("$", "").replace("#", "")
                else:
                    name = "第%d段" % (i + 1)
                eps.append("%s$%s" % (name, self._abs(u)))
            play_url = "#".join(eps)
        if not play_url:
            for pat in (
                r"<source[^>]+src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]",
                r"<video[^>]+src=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]",
                r"[\x22\x27](https?://[^\x22\x27\s]+\.m3u8[^\x22\x27\s]*)[\x22\x27]",
                r"[\x22\x27](https?://[^\x22\x27\s]+\.mp4[^\x22\x27\s]*)[\x22\x27]"
            ):
                m = re.search(pat, html, re.I)
                if m:
                    play_url = "正片$" + self._abs(m.group(1).replace("\\/", "/"))
                    break
        if not play_url:
            play_url = "正片$" + url
        vod = {
            "vod_id": vid,
            "vod_name": title or "未知",
            "vod_pic": pic,
            "vod_play_from": "在线播放",
            "vod_play_url": play_url
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id)
        url = raw.rsplit("$", 1)[-1] if "$" in raw else raw
        url = self._abs(url)
        if any(x in url.lower() for x in (".m3u8", ".mp4")):
            return {"parse": 0, "playUrl": "", "url": url, "header": self.headers}
        return {"parse": 1, "playUrl": "", "url": url, "header": self.headers}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        wd = urllib.parse.quote(str(key))
        url = "%s/search/%s/" % (self.site_url, wd)
        if pg > 1:
            # 搜索真翻页也是 /search/词/N/，/page/N/ 同样 410/404
            url = "%s/search/%s/%d/" % (self.site_url, wd, pg)
        html = self._fetch(url)
        items = self._parse_cards(html)
        return {"list": items, "page": pg, "pagecount": pg + 1 if len(items) >= 10 else pg, "limit": len(items), "total": 0}

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except Exception:
                params = {}
        if not isinstance(params, dict):
            params = {}

        t = params.get("type", "")
        if t == "pic":
            url = urllib.parse.unquote(params.get("url", ""))
            if not url or url.startswith("http://127.0.0.1"):
                return [404, "text/plain", b""]
            cache = getattr(self, "_pic_cache", None)
            if cache is None:
                cache = self._pic_cache = {}
            if url in cache:
                return cache[url]
            try:
                mime, body = self._decrypt_cover_url(url)
            except Exception:
                return [404, "text/plain", b""]
            if body:
                res = [200, mime, body]
                cache[url] = res
                return res
            return [404, "text/plain", b""]

        return [200, "text/plain", b""]

    def destroy(self):
        pass