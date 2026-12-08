# -*- coding: utf-8 -*-
# 黄果AI - https://huangguoai.com/（HGhub 1.1.0 同源）
# AI 短剧站，JSON API 全匿名，无登录无签名无解密
# 列表: /api/videos?page=N（每页 20，总 3255 部）
# 分类: /api/videos/category/{slug}?page=&size=（ai-duanju/ai-huanlian/ai-manju/ai-mogai）
# 详情: /api/videos/{id}（episodes 列表：ep_num/duration/title/status）
# 选集: /api/videos/{id}/play?ep=N&page_texts=0（返 video_url 直链 m3u8，AES-128 HLS 播放器原生支持）
# 搜索: /api/search?q=
# 选集懒加载: 第 1 集现取直链，其余集 ep_fetch@@ 懒加载
# 封面: pic.drleao.cn 返回 AES-128-CBC 加密字节（crypto-image 协议，NoPadding），
#       vod_pic 走壳代理 9978 + localProxy 解密后下发真实 MIME，密钥现取
#       /static/web/js/plugins/crypto-image-protocol.js 的 decryptKey/decryptIV

import json
import random
import re
import time
import urllib.parse
import urllib.request

try:
    import requests
except ImportError:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    from spider import Spider as BaseSpider


# ---- AES-128 解密（封面用）：T 表加速纯 Python 版，壳上优先 javax.crypto ----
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

def _td_tables():
    Td0, Td1, Td2, Td3 = [], [], [], []
    for i in range(256):
        s = _YS_AES_INV_SBOX[i]
        a14, a9, a13, a11 = _ys_gmul(s,14), _ys_gmul(s,9), _ys_gmul(s,13), _ys_gmul(s,11)
        Td0.append(a14 | (a9<<8) | (a13<<16) | (a11<<24))
        Td1.append(a11 | (a14<<8) | (a9<<16) | (a13<<24))
        Td2.append(a13 | (a11<<8) | (a14<<16) | (a9<<24))
        Td3.append(a9 | (a13<<8) | (a11<<16) | (a14<<24))
    return Td0, Td1, Td2, Td3
_TD0, _TD1, _TD2, _TD3 = _td_tables()

def _td_inv_mix_column(col):
    a0,a1,a2,a3 = col
    return bytes([
        _ys_gmul(a0,14)^_ys_gmul(a1,11)^_ys_gmul(a2,13)^_ys_gmul(a3,9),
        _ys_gmul(a0,9)^_ys_gmul(a1,14)^_ys_gmul(a2,11)^_ys_gmul(a3,13),
        _ys_gmul(a0,13)^_ys_gmul(a1,9)^_ys_gmul(a2,14)^_ys_gmul(a3,11),
        _ys_gmul(a0,11)^_ys_gmul(a1,13)^_ys_gmul(a2,9)^_ys_gmul(a3,14),
    ])

def _td_key_schedule(rks):
    # 等效逆密码：1..9 轮密钥先过 InvMixColumns；小端字
    def w(b, i): return int.from_bytes(b[i*4:(i+1)*4], "little")
    rk = []
    for r in range(11):
        if 1 <= r <= 9:
            words = []
            for j in range(4):
                mc = _td_inv_mix_column(rks[r][j*4:(j+1)*4])
                words.append(int.from_bytes(mc, "little"))
            rk.append(words)
        else:
            rk.append([w(rks[r], j) for j in range(4)])
    return rk

def _td_decrypt_block(rk, block):
    def w(b, i): return int.from_bytes(b[i*4:(i+1)*4], "little")
    s0 = w(block,0) ^ rk[10][0]; s1 = w(block,1) ^ rk[10][1]
    s2 = w(block,2) ^ rk[10][2]; s3 = w(block,3) ^ rk[10][3]
    for rnd in range(9, 0, -1):
        t0 = _TD0[s0 & 0xff] ^ _TD1[(s3>>8)&0xff] ^ _TD2[(s2>>16)&0xff] ^ _TD3[(s1>>24)&0xff] ^ rk[rnd][0]
        t1 = _TD0[s1 & 0xff] ^ _TD1[(s0>>8)&0xff] ^ _TD2[(s3>>16)&0xff] ^ _TD3[(s2>>24)&0xff] ^ rk[rnd][1]
        t2 = _TD0[s2 & 0xff] ^ _TD1[(s1>>8)&0xff] ^ _TD2[(s0>>16)&0xff] ^ _TD3[(s3>>24)&0xff] ^ rk[rnd][2]
        t3 = _TD0[s3 & 0xff] ^ _TD1[(s2>>8)&0xff] ^ _TD2[(s1>>16)&0xff] ^ _TD3[(s0>>24)&0xff] ^ rk[rnd][3]
        s0, s1, s2, s3 = t0 & 0xffffffff, t1 & 0xffffffff, t2 & 0xffffffff, t3 & 0xffffffff
    o0 = (_YS_AES_INV_SBOX[s0 & 0xff] | (_YS_AES_INV_SBOX[(s3>>8)&0xff]<<8) | (_YS_AES_INV_SBOX[(s2>>16)&0xff]<<16) | (_YS_AES_INV_SBOX[(s1>>24)&0xff]<<24)) ^ rk[0][0]
    o1 = (_YS_AES_INV_SBOX[s1 & 0xff] | (_YS_AES_INV_SBOX[(s0>>8)&0xff]<<8) | (_YS_AES_INV_SBOX[(s3>>16)&0xff]<<16) | (_YS_AES_INV_SBOX[(s2>>24)&0xff]<<24)) ^ rk[0][1]
    o2 = (_YS_AES_INV_SBOX[s2 & 0xff] | (_YS_AES_INV_SBOX[(s1>>8)&0xff]<<8) | (_YS_AES_INV_SBOX[(s0>>16)&0xff]<<16) | (_YS_AES_INV_SBOX[(s3>>24)&0xff]<<24)) ^ rk[0][2]
    o3 = (_YS_AES_INV_SBOX[s3 & 0xff] | (_YS_AES_INV_SBOX[(s2>>8)&0xff]<<8) | (_YS_AES_INV_SBOX[(s1>>16)&0xff]<<16) | (_YS_AES_INV_SBOX[(s0>>24)&0xff]<<24)) ^ rk[0][3]
    return b"".join(x.to_bytes(4, "little") for x in (o0 & 0xffffffff, o1 & 0xffffffff, o2 & 0xffffffff, o3 & 0xffffffff))


class Spider(BaseSpider):
    def getName(self):
        return "黄果AI"

    def init(self, extend=""):
        self.host = "https://huangguoai.com"
        self.ua = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self.cates = [
            ("ai-duanju", "AI成人短剧"),
            ("ai-huanlian", "AI换脸"),
            ("ai-manju", "AI漫剧"),
            ("ai-mogai", "AI魔改"),
        ]
        self._img_key = None
        self._img_iv = None
        self._img_td_rk = None
        self._pic_cache = {}
        self._load_img_creds()

    # ---- 封面解密密钥：现取 crypto-image-protocol.js ----
    def _load_img_creds(self):
        try:
            js = self._get(self.host + "/static/web/js/plugins/crypto-image-protocol.js")
            km = re.search(r"decryptKey[\x22\x27]\s*:\s*[\x22\x27]([^\x22\x27]{16})[\x22\x27]", js or "")
            vm = re.search(r"decryptIV[\x22\x27]\s*:\s*[\x22\x27]([^\x22\x27]{16})[\x22\x27]", js or "")
            if km and vm:
                self._img_key = km.group(1).encode("utf-8")
                self._img_iv = vm.group(1).encode("utf-8")
                self._img_td_rk = _td_key_schedule(_ys_aes_key_expansion(self._img_key))
                return
        except Exception:
            pass
        # 现取失败兜底：与萤石云/lfjbacyi 站群同一套 crypto-image 协议参数
        self._img_key = b"f5d965df75336270"
        self._img_iv = b"97b60394abc2fbe1"
        self._img_td_rk = _td_key_schedule(_ys_aes_key_expansion(self._img_key))

    def _ensure_img_creds(self):
        # localProxy 可能在 init() 之前被壳调用，缺状态时就地补齐
        if getattr(self, "_img_td_rk", None) is not None:
            return
        if not hasattr(self, "host"):
            self.host = "https://huangguoai.com"
        if not hasattr(self, "ua"):
            self.ua = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        if not hasattr(self, "headers"):
            self.headers = {
                "User-Agent": self.ua,
                "Referer": self.host + "/",
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
        if not hasattr(self, "_pic_cache"):
            self._pic_cache = {}
        self._load_img_creds()

    def _get(self, url, timeout=12):
        best = ""
        for attempt in range(3):
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=timeout)
                    t = r.text or ""
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        t = resp.read().decode("utf-8", errors="ignore")
                if len(t) > len(best):
                    best = t
                if len(t) > 100:
                    return t
            except Exception:
                pass
            time.sleep(0.5 * (attempt + 1))
        if len(best) > 100:
            return best
        # TVBox 自带 fetch 兜底
        try:
            r = self.fetch(url, headers=self.headers)
            t = r.text or ""
            if len(t) > 100:
                return t
        except Exception:
            pass
        return ""

    def _json(self, url):
        t = self._get(url)
        if not t:
            return {}
        try:
            return json.loads(t)
        except Exception:
            return {}

    # ---- 封面代理：vod_pic 走壳 9978 代理 + localProxy 解密 ----
    def _proxy_base(self):
        try:
            return self.getProxyUrl()
        except Exception:
            return "http://127.0.0.1:9978/proxy?do=py"

    def _proxy_pic_url(self, pic):
        if not pic or pic.startswith("http://127.0.0.1"):
            return pic
        base = self._proxy_base()
        sep = "&" if "?" in base else "?"
        return "%s%stype=pic&url=%s" % (base, sep, urllib.parse.quote(pic, safe=""))

    def _decrypt_native(self, data):
        # 壳上 javax.crypto，AES/CBC/NoPadding（本站协议即 NoPadding）
        try:
            from javax.crypto import Cipher
            from javax.crypto.spec import SecretKeySpec, IvParameterSpec
            key = SecretKeySpec(self._img_key, "AES")
            iv = IvParameterSpec(self._img_iv)
            c = Cipher.getInstance("AES/CBC/NoPadding")
            c.init(Cipher.DECRYPT_MODE, key, iv)
            pt = bytes(bytearray(c.doFinal(bytes(data))))
            if self._mime_of(pt):
                return pt
        except Exception:
            pass
        return None

    def _decrypt_py(self, data):
        # T 表加速纯 Python CBC 解密，NoPadding，不剥 padding
        if not self._img_td_rk:
            return None
        out = bytearray()
        prev = self._img_iv
        for i in range(0, len(data) - len(data) % 16, 16):
            blk = _td_decrypt_block(self._img_td_rk, data[i:i+16])
            out += bytes(blk[j] ^ prev[j] for j in range(16))
            prev = data[i:i+16]
        return bytes(out)

    def _decrypt_cover(self, raw):
        self._ensure_img_creds()
        if not raw or len(raw) < 32:
            return None
        # 未加密的明图直接放行（CDN 偶有明文图）
        if self._mime_of(raw):
            return raw
        data = raw[:len(raw) - len(raw) % 16]
        if len(data) < 16:
            return None
        pt = self._decrypt_native(data)
        if pt:
            return pt
        try:
            pt = self._decrypt_py(data)
            if pt and self._mime_of(pt):
                return pt
        except Exception:
            pass
        return None

    def _mime_of(self, content):
        if not content:
            return ""
        if content[:2] == b"\xff\xd8":
            return "image/jpeg"
        if content[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            return "image/webp"
        if content[:3] == b"GIF":
            return "image/gif"
        return ""

    def localProxy(self, params):
        p = params if isinstance(params, dict) else {}
        if p.get("type") != "pic":
            return [404, "text/plain", b"", {}]
        url = urllib.parse.unquote(p.get("url", ""))
        if not url:
            return [404, "text/plain", b"", {}]
        self._ensure_img_creds()
        cached = self._pic_cache.get(url)
        if cached:
            return [200, cached[0], cached[1], {}]
        try:
            req = urllib.request.Request(url, headers={
                "Referer": self.host + "/", "User-Agent": self.ua})
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
        except Exception:
            try:
                r = requests.get(url, headers={
                    "Referer": self.host + "/", "User-Agent": self.ua}, timeout=15)
                raw = r.content or b""
            except Exception:
                return [404, "text/plain", b"", {}]
        if not raw:
            return [404, "text/plain", b"", {}]
        img = self._decrypt_cover(raw)
        if not img:
            return [404, "text/plain", b"", {}]
        # JPEG 按 EOI 截断
        if img[:2] == b"\xff\xd8":
            end = img.find(b"\xff\xd9")
            if end != -1:
                img = img[:end + 2]
        mime = self._mime_of(img)
        if not mime:
            return [404, "text/plain", b"", {}]
        if len(self._pic_cache) > 40:
            self._pic_cache.clear()
        self._pic_cache[url] = (mime, img)
        return [200, mime, img, {}]

    def _cards(self, items):
        cards = []
        seen = set()
        for it in items or []:
            vid = str(it.get("id", "")).strip()
            if not vid or vid in seen:
                continue
            seen.add(vid)
            title = (it.get("title") or "").strip()
            ep = it.get("episode_count") or it.get("total_episodes") or 0
            dur = it.get("duration") or ""
            remarks = ""
            if ep:
                remarks = "%s集" % ep
            if dur:
                remarks = (remarks + " " if remarks else "") + "%s秒" % dur
            cards.append({
                "vod_id": vid,
                "vod_name": title[:60] if title else "黄果AI",
                "vod_pic": self._proxy_pic_url(it.get("cover") or ""),
                "vod_remarks": remarks,
            })
        return cards

    def homeContent(self, filter):
        classes = []
        for slug, name in self.cates:
            classes.append({"type_id": slug, "type_name": name})
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        d = self._json("%s/api/videos?page=1" % self.host)
        items = self._cards((d.get("data") or {}).get("items", []))
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        d = self._json("%s/api/videos/category/%s?page=%d&size=20" % (
            self.host, urllib.parse.quote(str(tid)), pg))
        data = d.get("data") or {}
        items = self._cards(data.get("items", []))
        pagi = data.get("pagination") or {}
        pagecount = pagi.get("pages") or 99
        total = pagi.get("total") or 9999
        return {"list": items, "page": pg, "pagecount": pagecount,
                "limit": len(items), "total": total}

    def _play_url(self, vid, ep):
        # 选集唯一出口，匿名可调，现取现用不缓存
        d = self._json("%s/api/videos/%s/play?ep=%s&page_texts=0" % (
            self.host, urllib.parse.quote(str(vid)), int(ep)))
        data = d.get("data") or {}
        return (data.get("video_url") or "").strip()

    def detailContent(self, ids):
        # 普通详情：按集数出选集
        vid = str(ids[0])
        d = self._json("%s/api/videos/%s" % (self.host, urllib.parse.quote(vid)))
        data = d.get("data") or {}
        title = (data.get("title") or "黄果AI").strip()
        pic = self._proxy_pic_url(data.get("cover") or "")
        desc = (data.get("description") or "").strip()
        author = (data.get("author") or {}).get("name") or ""
        tags = data.get("tags") or []
        year = (data.get("created_at") or "")[:4]
        eps = data.get("episodes") or []
        episodes = []
        if eps:
            # 第 1 集现取直链即播，其余集懒加载
            first = self._play_url(vid, 1)
            if not first:
                first = (data.get("video_url") or "").strip()
            if not first:
                first = "ep_fetch@@%s@@1" % vid
            episodes.append("第1集$%s" % first)
            for e in eps:
                n = e.get("ep_num")
                if not n or int(n) <= 1:
                    continue
                episodes.append("第%s集$ep_fetch@@%s@@%s" % (n, vid, n))
        else:
            url = (data.get("video_url") or "").strip()
            if not url:
                url = self._play_url(vid, 1)
            if not url:
                url = "ep_fetch@@%s@@1" % vid
            episodes.append("正片$%s" % url)
        return {"list": [{
            "vod_id": vid,
            "vod_name": title[:60],
            "vod_pic": pic,
            "vod_content": desc,
            "vod_actor": author,
            "vod_tag": ",".join(tags),
            "vod_year": year,
            "vod_play_from": "黄果AI",
            "vod_play_url": "#".join(episodes),
        }]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id).strip()
        url = ""
        vid = raw
        ep = 1
        if "@@" in raw:
            parts = raw.split("@@")
            # ep_fetch@@{id}@@{ep}
            if len(parts) >= 3:
                vid, ep = parts[1], parts[2]
            elif len(parts) == 2:
                vid = parts[1]
            url = self._play_url(vid, ep)
        elif raw.startswith("http"):
            url = raw
        else:
            url = self._play_url(raw, 1)
        if url:
            return {
                "parse": 0,
                "playUrl": "",
                "url": url,
                "header": {"User-Agent": self.ua, "Referer": self.host + "/"},
            }
        # 直链失败降级：嗅探网页版
        return {
            "parse": 1,
            "playUrl": "",
            "url": "%s/video/%s/" % (self.host, vid),
            "header": {"User-Agent": self.ua, "Referer": self.host + "/"},
        }

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        q = urllib.parse.quote(key)
        d = self._json("%s/api/search?q=%s&page=%d" % (self.host, q, pg))
        data = d.get("data") or {}
        items = self._cards(data.get("items", []))
        pagi = data.get("pagination") or {}
        pagecount = pagi.get("pages") or 1
        total = pagi.get("total") or len(items)
        return {"list": items, "page": pg, "pagecount": pagecount,
                "limit": len(items), "total": total}
