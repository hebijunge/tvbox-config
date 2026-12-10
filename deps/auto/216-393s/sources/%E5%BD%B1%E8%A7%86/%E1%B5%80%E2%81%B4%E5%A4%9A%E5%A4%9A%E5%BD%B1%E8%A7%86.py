# coding: utf-8
# 多多影视（duoduo_tv）· TVBox / FongMi Python 站源 · T4
# 站点：https://dduotv01.top  接口：/api.php/web/*
# 播放：站内线路是加密串，官方用 wasm+protobuf 向 /api.php/web/decode/url 换直链，
#       这里用纯 Python 复刻 protobuf 编解码与 SHA-256 签名。
# 检修（2026-11-09）：站活着。原稿播放不了的主因是 playerContent 只凭字符串
#       特征判断解出的地址“像不像媒体”，从不验证它真不真能播——已失效的
#       供应商链接（PAN1 视频失效 JSON、NBY 链接失效、qsvip 403、CO4K
#       PLATFORM_NOT_ALLOWED）全都通过该判断，原样 parse=0 交给壳子，必转圈。
#       修法：每个候选地址先轻量探活（取前 2KB，认 #EXTM3U / ftyp / 视频
#       Content-Type），探通才 parse=0；逐条换线直至探通，全灭回 parse=1+
#       播放页。另修 Jython 2.7 加载即死：顶层 import urllib.parse、bytes.hex()、
#       protobuf 按字节下标取 int、str(中文 unicode) 均在 Jython 下崩。
import binascii
import hashlib
import json
import os
import re
import time

try:
    from urllib.parse import quote as _quote, urlencode as _urlencode
except Exception:
    from urllib import quote as _quote, urlencode as _urlencode
try:
    import urllib.request as _urlreq
except Exception:
    import urllib2 as _urlreq
try:
    from http.client import IncompleteRead
except Exception:
    try:
        from httplib import IncompleteRead
    except Exception:
        IncompleteRead = None

from base.spider import Spider as BaseSpider

HOST = "https://dduotv01.top"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "X-Client": "8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a",
    "web-sign": "ddtvf65f3a83d6d9ad6f",
}
SIGN_FINGER = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
SIGN_SK = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"

CLASSES = [{"type_id": "1", "type_name": u"电影"}, {"type_id": "2", "type_name": u"剧集"},
           {"type_id": "3", "type_name": u"动漫"}, {"type_id": "4", "type_name": u"综艺"}]
TYPE_NAME = {"1": u"电影", "2": u"剧集", "3": u"动漫", "4": u"综艺"}
LINE_NAME = {
    "BBA": u"BB蓝光", "qsvip": u"青山蓝光", "NBY": u"NB蓝光", "co": u"CO蓝光", "CO4K": u"CO4K",
    "zijianm3u8": u"ZJ4K", "PAN1": u"PO蓝光", "qq": u"腾讯", "bilibili": u"bilibili",
    "qiyi": u"奇艺", "youku": u"优酷", "mgtv": u"芒果", "jsm3u8": u"站外-极速",
    "rym3u8": u"站外-如意", "lzm3u8": u"站外-量子", "bfzym3u8": u"站外-暴风",
    "ikm3u8": u"站外-ikun", "modum3u8": u"站外-魔都", "subm3u8": u"站外-速播",
    "gsm3u8": u"站外-光速", "hnm3u8": u"站外-红牛",
}
YEAR = ["", "2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018",
        "2017", "2016", "2015-2011", "2010-2000", u"90年代", u"80年代"]
SORTS = [{"n": u"默认", "v": ""}, {"n": u"人气", "v": "hits"}, {"n": u"最新", "v": "time"},
         {"n": u"评分", "v": "score"}, {"n": u"年份", "v": "year"}]
MEDIA_RE = re.compile(r"\.(?:m3u8|mp4|flv|mkv|ts|m4a|mp3)(?:[?#]|$)", re.I)
PAGE_RE = re.compile(r"\.(?:html?|shtml)(?:[?#]|$)", re.I)
OFFICIAL_RE = re.compile(r"^https?://(?:www\.)?(?:mgtv\.com|v\.qq\.com|www\.iqiyi\.com|"
                         r"v\.youku\.com|www\.bilibili\.com|b23\.tv)/", re.I)
# 官方站线路排最后（需外置解析，盒端 urllib 播不了）
DELAYED_KEYS = {"CO4K": 1, "qq": 1, "qiyi": 1, "youku": 1, "mgtv": 1, "bilibili": 1}

try:
    _STR = basestring
    _TEXT = unicode
    _BYTES = str
except NameError:
    _STR = str
    _TEXT = str
    _BYTES = bytes


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _TEXT):
        return s
    if isinstance(s, _BYTES):
        return s.decode("utf-8", "ignore")
    if isinstance(s, bytearray):
        return bytes(s).decode("utf-8", "ignore")
    try:
        return _TEXT(s)
    except Exception:
        return u""


def _utf8(s):
    if s is None:
        return b""
    if isinstance(s, bytearray):
        return bytes(s)
    if isinstance(s, _BYTES):
        return s
    if isinstance(s, _TEXT):
        return s.encode("utf-8")
    return _utf8(_txt(s))


def _hexlify(b):
    return binascii.hexlify(_utf8(b)).decode("ascii")


def _q(s):
    return _quote(_utf8(_txt(s)), safe="")


def _varint(n):
    out = bytearray()
    n = int(n)
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


def _pb_str(field, value):
    b = _utf8(value)
    return _varint((field << 3) | 2) + _varint(len(b)) + b


def _pb_num(field, value):
    return _varint(field << 3) + _varint(value)


def _read_varint(buf, pos):
    v = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        v |= (b & 0x7F) << shift
        if not b & 0x80:
            return v, pos
        shift += 7
    raise ValueError("bad varint")


def _pb_decode(buf):
    # 归一成 bytearray：py2 下 str 下标出单字符、& 运算必崩；bytearray 下标恒出 int
    buf = bytearray(buf)
    out = {}
    pos = 0
    n = len(buf)
    while pos < n:
        tag, pos = _read_varint(buf, pos)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            val, pos = _read_varint(buf, pos)
        elif wire == 2:
            ln, pos = _read_varint(buf, pos)
            val = bytes(buf[pos:pos + ln])
            pos += ln
        elif wire == 1:
            val = bytes(buf[pos:pos + 8])
            pos += 8
        elif wire == 5:
            val = bytes(buf[pos:pos + 4])
            pos += 4
        else:
            break
        out.setdefault(field, []).append(val)
    return out


def _clean(s):
    s = _txt(s)
    s = re.sub(r"(?i)<br\s*/?>", u"\n", s)
    s = re.sub(r"<[^>]+>", u"", s)
    s = (s.replace(u"&nbsp;", u" ").replace(u"&amp;", u"&").replace(u"&quot;", u'"')
          .replace(u"&#39;", u"'").replace(u"&lt;", u"<").replace(u"&gt;", u">"))
    return re.sub(r"[ \t]+", u" ", s).strip()


def _tags(names):
    out = []
    for n in names:
        n = _txt(n).strip().replace(u'"', u"")
        if n:
            out.append(u'[a=cr:{"name":%s}/]%s[/a]' % (json.dumps(n, ensure_ascii=False), n))
    return u",".join(out)


class Spider(BaseSpider):
    def getName(self):
        return u"多多影视"

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        return None

    def manualVideoCheck(self):
        return 0

    def init(self, extend=""):
        self.host = HOST

    def localProxy(self, param):
        return [404, "text/plain", b""]

    # ---- 网络（三级兜底：session → 基类 fetch/post → urllib 强制直连）----
    def _resp_bytes(self, r):
        if r is None:
            return b"", u"", 200
        if isinstance(r, bytearray):
            return bytes(r), u"", 200
        if isinstance(r, _BYTES):
            return r, u"", 200
        if isinstance(r, _TEXT):
            return _utf8(r), u"", 200
        c = getattr(r, "content", None)
        body = b""
        if isinstance(c, bytearray):
            body = bytes(c)
        elif isinstance(c, _BYTES):
            body = c
        elif isinstance(c, _TEXT):
            body = _utf8(c)
        else:
            t = getattr(r, "text", None)
            if isinstance(t, _TEXT):
                body = _utf8(t)
            elif isinstance(t, _BYTES):
                body = t
        ct = u""
        try:
            h = getattr(r, "headers", None)
            if h is not None:
                ct = _txt(h.get("Content-Type") or h.get("content-type") or u"")
        except Exception:
            pass
        try:
            st = int(getattr(r, "status_code", 200) or 200)
        except Exception:
            st = 200
        return body, ct, st

    def _gunzip(self, body, ctype_enc):
        if not body or (ctype_enc or u"").lower().find(u"gzip") < 0:
            return body
        try:
            import zlib
            d = zlib.decompressobj(31)
            out = d.decompress(body)
            try:
                out += d.flush()
            except Exception:
                pass
            return out or body
        except Exception:
            return body

    def _http_bytes(self, url, data=None, headers=None, timeout=20, limit=0):
        h = dict(HEADERS)
        if headers:
            for k, v in headers.items():
                h[k] = v
        method = "POST" if data is not None else "GET"
        # 1) requests 会话（壳子/测试注入）
        try:
            sess = getattr(self, "session", None)
            if sess is not None:
                r = sess.request(method, url, headers=dict(h), timeout=timeout, data=data)
                body, ct, st = self._resp_bytes(r)
                if limit and len(body) > limit:
                    body = body[:limit]
                return body, ct, st
        except Exception:
            pass
        # 2) 基类 fetch / post（返回值可能是响应对象，也可能是 str/bytes）
        try:
            fn = getattr(self, "post", None) if data is not None else getattr(self, "fetch", None)
            if fn is not None:
                try:
                    if data is not None:
                        r = fn(url, data=data, headers=dict(h), timeout=timeout)
                    else:
                        r = fn(url, headers=dict(h), timeout=timeout)
                except TypeError:
                    if data is not None:
                        r = fn(url, data=data, headers=dict(h))
                    else:
                        r = fn(url, headers=dict(h))
                body, ct, st = self._resp_bytes(r)
                if limit and len(body) > limit:
                    body = body[:limit]
                return body, ct, st
        except Exception:
            pass
        # 3) urllib 强制直连（顶掉默认代理配置）
        try:
            opener = _urlreq.build_opener(_urlreq.ProxyHandler({}))
            req = _urlreq.Request(_utf8(url), data=data, headers={_utf8(k): _utf8(v) for k, v in h.items()})
            req.add_header("Accept-Encoding", "identity")
            resp = opener.open(req, timeout=timeout)
            try:
                enc = ""
                try:
                    enc = _txt(resp.headers.get("Content-Encoding") or "")
                except Exception:
                    pass
                ct = ""
                try:
                    ct = _txt(resp.headers.get("Content-Type") or "")
                except Exception:
                    pass
                try:
                    st = int(getattr(resp, "status", 200) or 200)
                except Exception:
                    st = 200
                try:
                    raw = resp.read(limit) if limit else resp.read()
                except Exception as e:
                    if IncompleteRead is not None and isinstance(e, IncompleteRead):
                        raw = e.partial or b""
                    else:
                        raise
                raw = self._gunzip(raw, enc)
                if limit and len(raw) > limit:
                    raw = raw[:limit]
                return raw, ct, st
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except Exception:
            return b"", u"", 0

    def _http_get_text(self, url, timeout=20):
        body, _, _ = self._http_bytes(url, None, None, timeout, 0)
        return _txt(body)

    def _get(self, path, timeout=20):
        url = self.host + path
        for _ in range(2):
            try:
                text = self._http_get_text(url, timeout)
                if text:
                    return json.loads(text)
            except Exception:
                time.sleep(0.5)
        return {}

    def _api(self, path):
        try:
            j = self._get(path)
            if int(j.get("code") or 0) != 200:
                return {}
            return j
        except Exception:
            return {}

    # ---- 列表 ----------------------------------------------------------
    def _vod(self, it):
        it = it or {}
        vid = _txt(it.get("vod_id") or it.get("id") or u"").strip()
        name = _txt(it.get("vod_name") or it.get("name") or u"").strip()
        if not vid or not name:
            return None
        pic = _txt(it.get("vod_pic") or it.get("vod_pic_slide") or it.get("pic") or u"")
        pic = pic.replace(u"&amp;", u"&")
        if pic.startswith(u"//"):
            pic = u"https:" + pic
        area = it.get("vod_area")
        if isinstance(area, list):
            area = u",".join(_txt(x) for x in area)
        return {
            "vod_id": vid, "vod_name": name, "vod_pic": pic,
            "vod_remarks": _txt(it.get("vod_remarks") or u""),
            "vod_year": _txt(it.get("vod_year") or u""),
            "vod_area": _txt(area or u""),
        }

    def _list(self, arr):
        out = []
        seen = set()
        for it in arr or []:
            try:
                v = self._vod(it)
            except Exception:
                continue
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                out.append(v)
        return out

    # ---- 首页 / 分类 ---------------------------------------------------
    def homeContent(self, filter):
        filters = {}
        for c in CLASSES:
            tid = c["type_id"]
            cls = {
                "1": [u"动作", u"喜剧", u"爱情", u"科幻", u"恐怖", u"悬疑", u"犯罪", u"战争",
                      u"动画", u"冒险", u"历史", u"灾难", u"纪录", u"剧情"],
                "2": [u"爱情", u"古装", u"武侠", u"历史", u"家庭", u"喜剧", u"悬疑", u"犯罪",
                      u"战争", u"奇幻", u"科幻", u"恐怖"],
                "3": [u"真人秀", u"音乐", u"脱口秀", u"歌舞", u"爱情"],
                "4": [u"冒险", u"奇幻", u"科幻", u"武侠", u"悬疑"],
            }[tid]
            area = {
                "1": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国", u"泰国", u"印度",
                      u"英国", u"法国", u"德国", u"加拿大", u"西班牙", u"意大利", u"澳大利亚"],
                "2": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国", u"泰国", u"英国"],
                "3": [u"大陆", u"香港", u"台湾", u"美国", u"日本", u"韩国"],
                "4": [u"大陆", u"日本", u"欧美"],
            }[tid]
            filters[tid] = [
                {"key": "sort", "name": u"排序", "value": SORTS},
                {"key": "class", "name": u"类型",
                 "value": [{"n": u"全部", "v": ""}] + [{"n": x, "v": x} for x in cls]},
                {"key": "area", "name": u"地区",
                 "value": [{"n": u"全部", "v": ""}] + [{"n": x, "v": x} for x in area]},
                {"key": "year", "name": u"年份",
                 "value": [{"n": y or u"全部", "v": y} for y in YEAR]},
            ]
        try:
            lst = self.homeVideoContent(1).get("list") or []
        except Exception:
            lst = []
        return {"class": CLASSES, "filters": filters, "list": lst}

    def homeVideoContent(self, pg=1):
        try:
            data = self._api("/api.php/web/index/home").get("data") or {}
            items = list(data.get("recommend") or [])
            for c in data.get("categories") or []:
                items.extend(c.get("videos") or [])
            return {"list": self._list(items)[:60]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(_txt(pg).strip() or u"1"))
            ext = extend if isinstance(extend, dict) else {}
            params = [("type_id", _txt(tid)), ("page", str(page)),
                      ("sort", _txt(ext.get("sort") or u"hits") or u"hits"),
                      ("type_name", TYPE_NAME.get(_txt(tid), u"电影"))]
            for k in ("class", "area", "year"):
                v = _txt(ext.get(k) or u"").strip()
                if v:
                    params.append((k, v))
            qs = "&".join(_q(k) + "=" + _q(v) for k, v in params)
            j = self._api("/api.php/web/filter/vod?" + qs)
            items = self._list(j.get("data") if isinstance(j.get("data"), list) else [])
            pagecount = int(j.get("pageCount") or j.get("pagecount") or 0)
            if len(items) >= 18:
                pagecount = max(pagecount, page + 1)
            pagecount = max(pagecount, page)
            return {"list": items, "page": page, "pagecount": pagecount,
                    "limit": 24, "total": 9999 if items else 0}
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 24, "total": 0}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(_txt(pg).strip() or u"1"))
            wd = _txt(key).strip()
            if not wd:
                return {"list": [], "page": page, "pagecount": page}
            j = self._api("/api.php/web/search/index?wd=%s&page=%d&limit=15"
                          % (_q(wd), page))
            items = self._list(j.get("data") if isinstance(j.get("data"), list) else [])
            return {"list": items, "page": page,
                    "pagecount": page + 1 if len(items) >= 15 else page}
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1}

    # ---- 详情 ----------------------------------------------------------
    def _episodes(self, group):
        out = []
        for part in _txt(group or u"").split(u"#"):
            raw = part.strip()
            if not raw:
                continue
            at = raw.find(u"$")
            title = (raw[:at] if at >= 0 else raw).strip()
            payload = (raw[at + 1:] if at >= 0 else u"").strip()
            if title and payload:
                out.append((title, payload))
        return out

    def _lines(self, vod_id):
        j = self._api("/api.php/web/vod/get_detail?vod_id=" + _q(vod_id))
        data = j.get("data")
        vod = data[0] if isinstance(data, list) and data else None
        if not vod:
            return None, []
        froms = [x.strip() for x in _txt(vod.get("vod_play_from") or u"").split(u"$$$") if x.strip()]
        groups = [x.strip() for x in _txt(vod.get("vod_play_url") or u"").split(u"$$$") if x.strip()]
        players = {}
        for p in (j.get("vodplayer") or []):
            if p and p.get("from"):
                players[p["from"]] = p
        lines = []
        for i in range(min(len(froms), len(groups))):
            key, group = froms[i], groups[i]
            if not key or not group:
                continue
            p = players.get(key) or {}
            name = _txt(p.get("show") or LINE_NAME.get(key) or key).strip() or key
            try:
                sort = float(p.get("sort"))
            except Exception:
                sort = 9999
            lines.append({"name": name, "key": key, "group": group, "sort": sort})
        try:
            a = self._api("/api.php/web/internal/search_aggregate?vod_id=" + _q(vod_id))
            for st in (a.get("data") if isinstance(a.get("data"), list) else []):
                if not st or not st.get("vod_play_url"):
                    continue
                key = _txt(st.get("vod_play_from") or st.get("site_key") or u"").strip()
                name = _txt(st.get("site_name") or LINE_NAME.get(key) or key).strip()
                if not key or not name:
                    continue
                try:
                    sort = float(st.get("sort"))
                except Exception:
                    sort = 9999
                lines.append({"name": name, "key": key,
                              "group": _txt(st["vod_play_url"]), "sort": sort})
        except Exception:
            pass
        lines.sort(key=lambda x: x["sort"])
        return vod, lines

    def detailContent(self, ids):
        try:
            vid = _txt(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
            if not vid:
                return {"list": []}
            vod, lines = self._lines(vid)
            if not vod:
                return {"list": []}
            names, urls, used = [], [], set()
            for line in lines:
                if line["name"] in used:
                    continue
                eps = self._episodes(line["group"])
                if not eps:
                    continue
                used.add(line["name"])
                # 播放串按线 ≤1900B 分段，同名重复（壳子约 2048B 截断）
                chunks, cur, cur_len = [], [], 0
                for i, (title, payload) in enumerate(eps):
                    t = title.replace(u"$", u"").replace(u"#", u"")
                    item = u"%s$%s" % (t, u"%s|%s|%d|%s" % (line["key"], vid, i, payload))
                    blen = len(_utf8(item)) + (1 if cur else 0)
                    if cur and cur_len + blen > 1900:
                        chunks.append(cur)
                        cur, cur_len = [item], len(_utf8(item))
                    else:
                        cur.append(item)
                        cur_len += blen
                if cur:
                    chunks.append(cur)
                for ch in chunks:
                    names.append(line["name"])
                    urls.append(u"#".join(ch))
            v = self._vod(vod) or {"vod_id": vid, "vod_name": vid}
            v["vod_id"] = _txt(vod.get("vod_id") or vid)
            v["vod_content"] = _clean(vod.get("vod_content"))
            actors = re.split(u"[,、]", _txt(vod.get("vod_actor") or u""))
            v["vod_actor"] = _tags(actors)
            v["vod_director"] = _tags(re.split(u"[,、]", _txt(vod.get("vod_director") or u"")))
            cls = vod.get("vod_class")
            cls_list = list(cls) if isinstance(cls, list) else re.split(u"[,、]", _txt(cls or u""))
            v["type_name"] = _tags(cls_list)
            v["vod_play_from"] = u"$$$".join(names)
            v["vod_play_url"] = u"$$$".join(urls)
            return {"list": [v]}
        except Exception:
            return {"list": []}

    # ---- 播放 ----------------------------------------------------------
    def _decode(self, payload, key, timeout=15):
        ts = int(time.time() * 1000)
        nonce = _hexlify(os.urandom(16))
        pre = ("finger=%s&id=com.web.player&nonce=%s&sk=%s&time=%d&v=1"
               % (SIGN_FINGER, nonce, SIGN_SK, ts))
        sign = hashlib.sha256(_utf8(pre)).hexdigest().upper()
        body = (_pb_str(1, payload) + _pb_str(2, key or "") + _pb_num(3, ts)
                + _pb_str(4, nonce) + _pb_str(5, sign)
                + _pb_str(6, "com.web.player") + _pb_num(7, 1))
        headers = dict(HEADERS)
        headers["Content-Type"] = "application/x-protobuf"
        headers["Accept"] = "application/x-protobuf"
        url = self.host + "/api.php/web/decode/url"
        try:
            raw, _, _ = self._http_bytes(url, body, headers, timeout, 0)
        except Exception:
            return {"code": 0, "msg": "http", "data": ""}
        try:
            f = _pb_decode(raw)
        except Exception:
            return {"code": 0, "msg": "pb", "data": ""}

        def s(num):
            v = (f.get(num) or [None])[0]
            return _txt(v) if isinstance(v, (_BYTES, bytearray)) else (u"" if v is None else _txt(v))
        try:
            code = int((f.get(1) or [0])[0] or 0)
        except Exception:
            code = 0
        return {"code": code, "msg": s(2), "data": s(3)}

    @staticmethod
    def _is_media(url):
        if not re.match(r"^https?://", url or ""):
            return False
        if MEDIA_RE.search(url) or re.search(r"[?&]url=[^&]*\.m3u8", url, re.I):
            return True
        if PAGE_RE.search(url) or OFFICIAL_RE.match(url):
            return False
        return True

    def _verify_media(self, url, timeout=12):
        # 轻量探活：只取前 2KB，认 #EXTM3U / ftyp / 视频 Content-Type；
        # 失效 JSON、失效页、403 页一律判死，不交给壳子。
        if not url or not re.match(r"^https?://", url):
            return False
        try:
            headers = {"User-Agent": UA}
            low = url.lower()
            if u".mp4" in low or u".m4v" in low:
                headers["Range"] = "bytes=0-2047"
            body, ct, st = self._http_bytes(url, None, headers, timeout, 2048)
            if not body:
                return False
            if body[:6] == b"#EXTM3" or b"#EXTM3U" in body[:64]:
                return True
            if b"ftyp" in body[:16]:
                return True
            ct = (ct or u"").lower()
            if u"mpegurl" in ct or u"video/" in ct:
                return True
            return False
        except Exception:
            return False

    def _resolve_url(self, key, payload):
        if re.match(r"^https?://", payload):
            if self._is_media(payload):
                return payload
            return u""
        out = self._decode(payload, key)
        if out["code"] == 1 and self._is_media(out["data"]):
            return out["data"]
        return u""

    def playerContent(self, flag, pid, vipFlags):
        raw = _txt(pid or u"").strip()
        if not raw:
            return {"parse": 1, "url": self.host, "header": {"User-Agent": UA}}
        parts = raw.split(u"|")
        key = parts[0] or u""
        if u"$" in key:
            key = key[key.rfind(u"$") + 1:]
        if len(parts) >= 4 and parts[1].isdigit() and parts[2].isdigit():
            vod_id, idx, payload = parts[1], int(parts[2]), u"|".join(parts[3:])
        elif len(parts) >= 2:
            vod_id, idx, payload = u"", -1, u"|".join(parts[1:])
        else:
            vod_id, idx, payload = u"", -1, raw
        if not key and flag:
            for k, v in LINE_NAME.items():
                if v == flag:
                    key = k
                    break
        play_page = self.host + u"/play/" + _q(vod_id) if vod_id else self.host
        # 1) 第一候选：解出地址后先探活，探通才交壳子
        url = self._resolve_url(key, payload)
        if url and self._verify_media(url):
            return {"parse": 0, "url": url, "header": {"User-Agent": UA}}
        # 2) 换同集其它线路（官方站线路排最后，聚合线路也纳入候选）
        if vod_id and idx >= 0:
            try:
                _, lines = self._lines(vod_id)
                lines = [l for l in lines if l["key"] != key]
                lines.sort(key=lambda l: (DELAYED_KEYS.get(l["key"], 0), l["sort"]))
                for line in lines[:8]:
                    eps = self._episodes(line["group"])
                    if idx >= len(eps):
                        continue
                    u2 = self._resolve_url(line["key"], eps[idx][1])
                    if u2 and self._verify_media(u2):
                        return {"parse": 0, "url": u2, "header": {"User-Agent": UA}}
            except Exception:
                pass
        return {"parse": 1, "url": play_page, "header": {"User-Agent": UA}}
