# -*- coding: utf-8 -*-
# TVBox Python 影视/资讯源：黑料不打烊 (hl365.com) v2.0（修复版）
# 修复（2026-11-05，实测）：
#  1. 分类正则失效：站内分类是相对路径 /category/xxx/，原正则只认绝对地址致 0 分类，
#     改认相对路径，实测 23 个真实分类（原版只剩 3 个写死兜底）
#  2. 封面 AES 加密：图床 pic.hdhwqx.cn 返回 AES-128-CBC 加密字节（与萤石云/91aisp 同 key/iv，
#     已验证解密出有效 JPEG），原 localProxy 只直传不解密致封面全坏；现 localProxy 内解密，
#     封面统一走 getProxyUrl 包一层
#  3. 播放地址抓错：详情页 m3u8 在 DPlayer JSON 里且用 \/ 转义，原正则一个都抓不到，
#     退回详情页 URL + parse=1；且就算抓到也会先命中广告 m3u8（video_ads_url 在正片前面）；
#     现精确定位 "video":{"url":"..."} 并反转义，parse=0 直播
#  4. 翻页：/page/N/ 404、?page=N 被忽略，真翻页是 {分类}/N/（/category/24hcg/2/ 实测 30 条全不同）
#  5. 换域名：站会轮换子域名（如 3sv92.boxwccnn.cc），卡片链接不限定 annual，任意域名 + /archives/ID.html 都认
#  6. 多视频合集：合集文章有 NO.1-NO.10 多个视频，原代码只取第一个；现全取并按文档顺序
#     与 NO.x 小标题配对做选集（名$地址#名$地址），单视频仍为"正片$地址"
# ============================================================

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


# ---- AES 解密（封面用，与萤石云/91aisp 同 key/iv，pic.hdhwqx.cn 加密图床） ----
def _ys_gmul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        a = _ys_xtime(a)
        b >>= 1
    return r
def _ys_xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff
_YS_AES_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16]
_YS_AES_INV_SBOX = [0] * 256
for _i, _v in enumerate(_YS_AES_SBOX):
    _YS_AES_INV_SBOX[_v] = _i
_YS_AES_RCON = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36]
def _ys_aes_key_expansion(key):
    w = [int.from_bytes(key[i*4:(i+1)*4], "big") for i in range(4)]
    for i in range(4, 44):
        t = w[i-1]
        if i % 4 == 0:
            t = (_YS_AES_SBOX[(t >> 16) & 0xff] << 24 |
                 _YS_AES_SBOX[(t >> 8) & 0xff] << 16 |
                 _YS_AES_SBOX[t & 0xff] << 8 |
                 _YS_AES_SBOX[(t >> 24) & 0xff]) ^ (_YS_AES_RCON[i // 4 - 1] << 24)
        w.append(w[i-4] ^ t)
    return [b"".join(x.to_bytes(4, "big") for x in w[i:i+4])
            for i in range(0, 44, 4)]

def _ys_aes_decrypt_block(rks, block):
    s = [block[i] ^ rks[10][i] for i in range(16)]
    for rnd in range(9, 0, -1):
        s = [_YS_AES_INV_SBOX[b] for b in
             (s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],
              s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3])]
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
        for c in range(4):
            a0,a1,a2,a3 = s[4*c],s[4*c+1],s[4*c+2],s[4*c+3]
            s[4*c]   = _ys_gmul(a0,0x0e)^_ys_gmul(a1,0x0b)^_ys_gmul(a2,0x0d)^_ys_gmul(a3,0x09)
            s[4*c+1] = _ys_gmul(a0,0x09)^_ys_gmul(a1,0x0e)^_ys_gmul(a2,0x0b)^_ys_gmul(a3,0x0d)
            s[4*c+2] = _ys_gmul(a0,0x0d)^_ys_gmul(a1,0x09)^_ys_gmul(a2,0x0e)^_ys_gmul(a3,0x0b)
            s[4*c+3] = _ys_gmul(a0,0x0b)^_ys_gmul(a1,0x0d)^_ys_gmul(a2,0x09)^_ys_gmul(a3,0x0e)
    s = [_YS_AES_INV_SBOX[b] for b in
         (s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],
          s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3])]
    return bytes(s[i] ^ rks[0][i] for i in range(16))

def _ys_pkcs7_unpad(data):
    if not data:
        return data
    pad = data[-1]
    if 1 <= pad <= 16 and len(data) >= pad \
            and data[-pad:] == bytes([pad]) * pad:
        return data[:-pad]
    return data

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass


class Spider(BaseSpider):
    def init(self, extend=""):
        pass

    IMG_KEY = b"f5d965df75336270"
    IMG_IV = b"97b60394abc2fbe1"

    def __init__(self):
        super(Spider, self).__init__()
        self.site_name = "黑料不打烊"
        self.site_url = "https://annual.boxwccnn.cc"
        self.entry_path = "/"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.site_url + "/",
        }
        self.session = requests.Session() if _HAS_REQUESTS else None
        if self.session:
            self.session.headers.update(self.headers)
        self._img_rks = _ys_aes_key_expansion(self.IMG_KEY)

    def _fetch(self, url, timeout=15):
        for _ in range(3):
            try:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=timeout)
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

    def _proxy_base(self):
        try:
            return self.getProxyUrl()
        except Exception:
            return "http://127.0.0.1:9978/proxy?do=py"

    def _format_pic(self, pic_url):
        if not pic_url:
            return ""
        pic_url = self._abs(pic_url)
        if pic_url.startswith("data:") or pic_url.startswith("http://127.0.0.1"):
            return pic_url
        # 封面走 localProxy 解密（pic.hdhwqx.cn 是 AES 加密图床）
        base = self._proxy_base()
        sep = "&" if "?" in base else "?"
        return "%s%stype=pic&url=%s" % (base, sep, urllib.parse.quote(pic_url, safe=""))

    def getName(self):
        return self.site_name

    def homeContent(self, filter):
        classes = []
        seen = set()

        html = self._fetch(self.site_url + self.entry_path)
        if html:
            # 修复：站内分类是相对路径 /category/xxx/（原正则只认绝对地址，0 命中）
            for m in re.finditer(r'href=[\x22\x27](/category/[^\x22\x27\s]+)[\x22\x27][^>]*>([^<]+)</a>', html, re.I):
                href, name = m.group(1).strip(), self._clean(m.group(2))
                tid = self._abs(href)
                if tid not in seen and tid.rstrip("/") != self.site_url.rstrip("/"):
                    seen.add(tid)
                    classes.append({"type_id": tid, "type_name": name})
        if not classes:
            classes = [
                {"type_id": self.site_url + "/category/24hcg/", "type_name": "今日看料"},
                {"type_id": self.site_url + "/category/youxuan/", "type_name": "优选投放"},
                {"type_id": self.site_url + "/category/mrrg/", "type_name": "每日热瓜"}
            ]
        return {"class": classes, "filters": {}}

    def _parse_cards(self, html):
        cards = []
        seen = set()
        # 精准匹配黑料不打烊的文章卡片块 (<article ...>...</article>)
        blocks = re.findall(r'<article[^>]*>(.*?)</article>', html, re.S | re.I)
        if not blocks:
            blocks = re.findall(r'(<a[^>]*href=[\x22\x27][^\x22\x27]*?/archives/\d+\.html[^\x22\x27]*[\x22\x27][^>]*>.*?</a>)', html, re.S | re.I)
        if not blocks:
            blocks = [html]

        for blk in blocks:
            # 排除广告项
            if "ad-item" in blk or "广告" in blk:
                continue

            # 修复：站会换子域名（如 3sv92.boxwccnn.cc），链接不限定 annual
            lm = re.search(r'href=[\x22\x27]((?:https?://[^/\x22\x27]+)?/archives/\d+\.html)[\x22\x27]', blk, re.I)
            if not lm:
                continue
            href = lm.group(1)

            vid = self._abs(href)
            if vid in seen or vid.rstrip("/") == self.site_url.rstrip("/"):
                continue
            seen.add(vid)

            title = ""
            tm = re.search(r'<p[^>]*class="[^"]*post-card-bottom-text[^"]*"[^>]*>(.*?)</p>', blk, re.S | re.I)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                hm = re.search(r'<h2[^>]*class="[^"]*post-card-bottom-title[^"]*"[^>]*>(.*?)</h2>', blk, re.S | re.I)
                if hm:
                    title = self._clean(hm.group(1))
            if not title or len(title) < 2:
                continue

            pic = ""
            pm = re.search(r'(?:z-image-loader-url|srcset|src)=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]', blk, re.I)
            if pm and not pm.group(1).startswith("data:"):
                pic = self._format_pic(pm.group(1))

            remark = ""
            rm = re.search(r'<span[^>]*itemprop="datePublished"[^>]*>([^<]+)</span>', blk, re.I)
            if rm:
                remark = self._clean(rm.group(1))

            cards.append({"vod_id": vid, "vod_name": title, "vod_pic": pic, "vod_remarks": remark})
        return cards

    def homeVideoContent(self):
        html = self._fetch(self.site_url + self.entry_path)
        return {"list": self._parse_cards(html)}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = str(tid)
        if not url.startswith("http"):
            url = self._abs(url)
        if pg > 1:
            # 修复：真翻页是 {分类}/N/，/page/N/ 会 404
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
                title = self._clean(tm.group(1).split("-")[0])

        # 修复：正片在 DPlayer JSON 的 "video":{"url":"https:\/\/...m3u8..."} 里，
        # 必须精确定位 video.url（前面的 video_ads_url / pre_ads / post_ads 都是广告 m3u8）
        # 合集文章有多个视频（NO.1-NO.10 各一段），全取出来按文档顺序与小标题配对做选集
        play_url = ""
        pic = ""
        play_urls = []
        for vm in re.finditer(r'"video":\{"url":"((?:https?:)?\\/\\/[^"]+?\.m3u8[^"]*)"', html):
            u = vm.group(1).replace("\\/", "/")
            if u and u not in play_urls:
                play_urls.append(u)
        if play_urls:
            heads = [self._clean(m.group(0)) for m in re.finditer(r'NO\.\d+\s*[^<\n]{3,50}', html)]
            eps = []
            for i, u in enumerate(play_urls):
                if i < len(heads):
                    name = heads[i].replace("$", "").replace("#", "")[:18]
                elif len(play_urls) == 1:
                    name = "正片"
                else:
                    name = "视频%d" % (i + 1)
                eps.append("%s$%s" % (name, u))
            play_url = "#".join(eps)
            pm = re.search(r'"video":\{"url":"[^"]*","pic":"([^"]+)"', html)
            if pm:
                pic = self._format_pic(pm.group(1).replace("\\/", "/"))
        if not pic:
            pm = re.search(r'(?:og:image|z-image-loader-url)=[\x22\x27]([^\x22\x27\s]+)[\x22\x27]', html, re.I)
            if pm:
                pic = self._format_pic(pm.group(1))

        vod = {
            "vod_id": vid,
            "vod_name": title or "未知",
            "vod_pic": pic,
            "vod_play_from": "在线播放",
            "vod_play_url": play_url if play_url else "正片$" + url
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id)
        url = raw.rsplit("$", 1)[-1] if "$" in raw else raw
        url = self._abs(url)
        if any(x in url.lower() for x in (".m3u8", ".mp4", ".mov")):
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
            url = "%s/search/%s/%d/" % (self.site_url, wd, pg)
        html = self._fetch(url)
        items = self._parse_cards(html)
        return {"list": items, "page": pg, "pagecount": pg, "limit": len(items), "total": 0}

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u or ".mov" in u

    def manualVideoCheck(self):
        return False

    def _decrypt_native(self, data):
        try:
            from javax.crypto import Cipher
            from javax.crypto.spec import SecretKeySpec, IvParameterSpec
            key = SecretKeySpec(self.IMG_KEY, "AES")
            iv = IvParameterSpec(self.IMG_IV)
            c = Cipher.getInstance("AES/CBC/PKCS5Padding")
            c.init(Cipher.DECRYPT_MODE, key, iv)
            pt = bytes(bytearray(c.doFinal(bytes(data))))
            if pt[:2] == b"\xff\xd8":
                return pt
        except Exception:
            pass
        return None

    def _img_decrypt(self, data):
        out = bytearray()
        prev = self.IMG_IV
        for i in range(0, len(data) - len(data) % 16, 16):
            blk = _ys_aes_decrypt_block(self._img_rks, data[i:i+16])
            out += bytes(blk[j] ^ prev[j] for j in range(16))
            prev = data[i:i+16]
        return _ys_pkcs7_unpad(bytes(out))

    def _decrypt_cover(self, raw):
        if not raw or len(raw) < 32:
            return None
        data = raw[:len(raw) - len(raw) % 16]
        if len(data) < 16:
            return None
        pt = self._decrypt_native(data)
        if pt and pt[:2] == b"\xff\xd8":
            return pt
        try:
            pt = self._img_decrypt(data)
            if pt[:2] == b"\xff\xd8":
                return pt
        except Exception:
            pass
        return None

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
            # 去掉可能带的 @Referer= 后缀
            if "@" in url:
                url = url.split("@")[0]
            if not url or url.startswith("http://127.0.0.1"):
                return [404, "text/plain", b""]
            content = b""
            try:
                if self.session:
                    r = self.session.get(url, headers=self.headers, timeout=10)
                    if r.status_code == 200:
                        content = r.content
                if not content:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        content = resp.read()
            except Exception:
                return [404, "text/plain", b""]

            if not content:
                return [404, "text/plain", b""]

            # 修复：pic.hdhwqx.cn 是 AES 加密图床，先解密再返回
            jpg = self._decrypt_cover(content)
            if jpg:
                return [200, "image/jpeg", jpg]
            if content[:3] == b"\xff\xd8\xff":
                return [200, "image/jpeg", content]
            elif content[:8] == b"\x89PNG\r\n\x1a\n":
                return [200, "image/png", content]
            elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
                return [200, "image/webp", content]
            elif content[:3] == b"GIF":
                return [200, "image/gif", content]
            return [200, "application/octet-stream", content]

        return [200, "text/plain", b""]

    def destroy(self):
        pass
