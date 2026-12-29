# -*- coding: utf-8 -*-
# @tvbox-source
"""漫国动漫（本地源，替换 spider.jar 里的 csp_AnimeGHG）

为什么要自己写：原 Java 源把同一集的多条播放地址（4K / 1080P）全折叠成
「默认」，App 的画质行就出现两个一模一样的「默认」。这里按 desc 拆成独立
画质，名字直接写出来。

接口还原自 spider.jar 的 AnimeGHG 类：
  · 请求头 authentication = AES("0.1.0-" + 毫秒ts + "-3-1.0.0-win32")
  · 响应是 "RSA密文.AES密文"：先裸模幂解 RSA 得到 16 字节会话 key，
    再用 AES-CBC（iv 为 key 逆序）解正文，code 必须 20000
  · 单集播放再走一次签名接口，返回的 addr / m3u8FileDomain 各自 AES 解密后拼接
"""
from __future__ import annotations

import base64
import hashlib
import json
import random
import string
import threading
import time
from collections.abc import Mapping
from urllib.parse import quote

import requests

__VERSION__ = "20261206.1"


try:
    from base.spider import Spider as _BaseSpider
except Exception:  # 本地命令行调试时没有壳的 base 模块
    class _BaseSpider(object):
        def __init__(self):
            self.extend = ""

        def init(self, extend=""):
            self.extend = extend

BASE = "https://bkbfdm.cenmo.fun"
APPID = "4150439554430627"
REQ_VERSION = "2024-09-24"
REQ_KEY = "ziISjqkXPsGUMRNGyWigxDGtJbfTdcGv"
REQ_IV = "WonrnVkxeIxDcFbv"
MD5_KEY = "UY9kxQEtk8Dn08Kr"
MD5_IV = "J5jQnzGVRfCe4CUk"

_RSA_N = int("bdb1e04c2ec2e43729b1cec63c366d0f967da905e884e6f9743bf2b760319059cc3454ac4c5aefb30ff98e405010da311651c936e0ff9bcb22b4d593f1e08612db4eab0223aa14df2cbd3c692790787c0eb63d61e33b7839a1a9933279552d8c478c016c06ec77dfa2996181be1778b67c641294af31d166f05bb4a2458b52cb36f3a1aca6c5cf4394f4bbec321332fb71f7bda9f1364e5b008d988055ac958828f89ee543d224c4418b873a2abe39f3f56f822ce77aefc91140c8dee0bdfb7133d38c6a2a31a9d588cb570640e6c1ac5eac2566d85be351933ce97b8cf91498b29cff8bace433dfabb99834b1e8b4ab63052ea093d1f63f166f012bcab2791d", 16)
_RSA_D = int("11b2607c7af84f961ddbaab0afb95c1f5228d2f5ec2549ef07baf7ffc7879831e86d116129966a3a48493dce1e2a1450f40619417768213ea8343aa09cb6178bf6cdb602731550f12919566370ff775e0b7950ecaae847650901eaeb908a33bf9c852134d4c886be644aeedfcdbe1ed2d773f68fcc70575ac51da912626e8700a8e68844ff3d4ea3e3c2d8e1a25d1b95a019b819672405d3e2d57c8aff99c83667049173750340e72f3aa548c052caa156cf792541c2972bd285a038cb2f49216b552acb3e58bf9603fed19e0bb8c366b2e67d2ac93973855da1d95d7879c9f90bada851933e625c43f43ea815a6ee0b1ad55142d9df6c590b90d332c630c279", 16)

PLAY_API = "http://jxbfdm.cenmo.fun/?md5="
PLAY_AUTH = {"path": "/", "key": "EV330AVbUcpZz5csLp6k8g4XYAqlbWG", "expire": 600}
PLAY_HDR = {
    "auth": ("X-Goepp-Client-Auth", "T8qW2mN6rY4pLc9V"),
    "proof": ("X-Goepp-Client-Proof", "C6rX9mQ2tV7pLs4N"),
    "probe": ("X-Goepp-Client-Probe", "522828731F1A016B"),
    "check": ("X-Goepp-Client-Check", "522828731F1A016B"),
}
UA = ("Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36")

_LOCK = threading.RLock()
_SESS = {}


def _aes():
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad, unpad
    return AES, pad, unpad


def _aes_enc(key, iv, text):
    AES, pad, _ = _aes()
    c = AES.new(key.encode(), AES.MODE_CBC, iv.encode())
    return base64.b64encode(c.encrypt(pad(text.encode(), 16))).decode()


def _aes_dec(key, iv, data):
    AES, _, unpad = _aes()
    c = AES.new(key.encode(), AES.MODE_CBC, iv.encode())
    return unpad(c.decrypt(base64.b64decode(data)), 16).decode("utf-8", "ignore")


def _md5(text):
    return hashlib.md5(text.encode()).hexdigest()


def _resp_json(text):
    text = (text or "").strip()
    if text.startswith("{"):
        return json.loads(text)
    parts = text.split(".")
    if len(parts) != 2:
        raise ValueError("接口返回无效密文")
    c = int.from_bytes(base64.b64decode(parts[0]), "big")
    raw = pow(c, _RSA_D, _RSA_N).to_bytes((_RSA_N.bit_length() + 7) // 8, "big")
    i = 2
    while i < len(raw) and raw[i] != 0:
        i += 1
    key = raw[i + 1:i + 17]
    if len(key) != 16:
        raise ValueError("会话密钥无效")
    AES, _, unpad = _aes()
    plain = AES.new(key, AES.MODE_CBC, key[::-1]).decrypt(
        base64.b64decode(parts[1]))
    return json.loads(unpad(plain, 16).decode())


def _session():
    with _LOCK:
        s = _SESS.get("s")
        if s is None:
            s = requests.Session()
            s.trust_env = False
            _SESS["s"] = s
        return s


def _api(path, params=None):
    params = dict(params or {})
    qs = "&".join("%s=%s" % (k, quote(str(v), safe=""))
                  for k, v in params.items() if str(v))
    url = BASE + path + (("?" + qs) if qs else "")
    ts = str(int(time.time() * 1000))
    plain = base64.b64encode(("0.1.0-" + ts + "-3-1.0.0-win32").encode()).decode()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-version": REQ_VERSION,
        "appid": APPID,
        "system": "3",
        "requrl": BASE,
        "ts": ts,
        "authentication": _aes_enc(REQ_KEY, REQ_IV, plain),
        "User-Agent": UA,
    }
    resp = _session().get(url, headers=headers, timeout=15, verify=False)
    return _resp_json(resp.text)


def _nonce(n):
    cs = string.ascii_letters + string.digits
    return "".join(random.choice(cs) for _ in range(n))


def _sign_params():
    expire_at = int(time.time()) + PLAY_AUTH["expire"]
    rnd = _nonce(16)
    digest = _md5("%s-%d-%s-%s-%s" % (PLAY_AUTH["path"], expire_at, rnd, "0",
                                      PLAY_AUTH["key"]))
    return "sign=%d-%s-0-%s" % (expire_at, rnd, digest)


def _client_header(md5_param, auth_param, key, binds=None, expire=None):
    nonce = _nonce(20)
    seed = [PLAY_AUTH["path"], md5_param, auth_param]
    expire_at = None
    if expire:
        expire_at = int(time.time()) + expire
        seed.append(str(expire_at))
    for v in (binds or []):
        seed.append(v)
    seed.append(nonce)
    seed.append(key)
    digest = _md5("|".join(seed))
    if expire_at:
        return "v1:%d:%s:%s" % (expire_at, nonce, digest)
    return "v1:%s:%s" % (nonce, digest)


def _encrypt_md5(md5_str):
    prefix = "%04d" % random.randint(0, 9999)
    scram = md5_str.lower()[::-1]
    guard = _md5("%s:%s:%s:%s" % (prefix, scram, MD5_KEY, MD5_IV))[:2]
    return _aes_enc(MD5_KEY, MD5_IV, prefix + "-" + scram[:16] + guard + scram[16:])


_QUALITY_RANK = (
    ("2160", 2160), ("4k", 2160), ("2k", 1440), ("1440", 1440),
    ("1080", 1080), ("720", 720), ("540", 540), ("480", 480), ("360", 360),
)


def _quality_rank(desc):
    """把画质名换成分辨率数字，越大越清晰；认不出来按 0 排最后。"""
    text = str(desc or "").strip().lower()
    for key, value in _QUALITY_RANK:
        if key in text:
            return value
    return 0


def _playaddrs(token):
    """new-xxxx 令牌 → [{desc, url, codec, fmt}] 画质列表（desc 就是 4K/1080P）。"""
    src = token[4:] if token.startswith("new-") else token
    if not src:
        return []
    ap = _encrypt_md5(src)
    au = _sign_params()
    ha = _client_header(ap, au, PLAY_HDR["auth"][1], None, PLAY_AUTH["expire"])
    hp = _client_header(ap, au, PLAY_HDR["proof"][1], [ha], None)
    hc = _client_header(ap, au, PLAY_HDR["check"][1], [ha, hp], None)
    headers = {
        "Accept": "*/*",
        "Connection": "keep-alive",
        "User-Agent": UA,
        PLAY_HDR["auth"][0]: ha,
        PLAY_HDR["proof"][0]: hp,
        PLAY_HDR["probe"][0]: PLAY_HDR["probe"][1],
        PLAY_HDR["check"][0]: hc,
    }
    resp = _session().get(PLAY_API + ap + "&" + au, headers=headers,
                          timeout=15, verify=False)
    data = (json.loads(resp.text) or {}).get("data") or {}
    addrs = list(data.get("playAddr") or [])
    # 画质高的排前面：4K → 1080P → 720 → …
    # App 播放时默认取数组第一个（Url.position 默认 0），
    # 所以 4K 放第一位就等于默认走 4K。
    addrs.sort(key=lambda x: -_quality_rank(str(x.get("desc") or "")))
    out = []
    for pa in addrs:
        try:
            addr = _aes_dec(MD5_IV, MD5_KEY, pa.get("addr") or "")
            dom = _aes_dec(MD5_IV, MD5_KEY, pa.get("m3u8FileDomain") or "")
        except Exception:
            continue
        url = (dom + addr)
        url = url.replace("play.ddmm.hzhcbkj.cn", "m3bkbfdm.hzhcbkj.cn")
        url = url.replace("new.ddmm.hzhcbkj.cn", "m3bkbfdm.hzhcbkj.cn")
        if not url.startswith("http"):
            continue
        desc = (pa.get("desc") or "").strip()
        title = (pa.get("title") or "").strip()
        # 画质按钮只写清晰度本身（1080P / 4K），不带上游的「高清/超清」后缀
        label = desc or "默认"
        out.append({
            "desc": desc or "默认",
            "title": title,
            "label": label,
            "url": url,
            "codec": pa.get("vcodec") or "",
            "fmt": pa.get("format") or "",
        })
    return out


def _quality_name(item):
    """画质显示名：4K / 1080P / …；带编码提示，避免两条同名。"""
    name = item.get("desc") or "默认"
    codec = item.get("codec") or ""
    if codec.upper() == "H265" and "265" not in name.upper():
        return "%s · H265" % name
    return name


def _enc(s):
    """把片名/线路名塞进 flag，避免分隔符冲突。"""
    return str(s or "").replace("$", "").replace("#", "").strip() or "线路"


def _dec_payload(text):
    """decode dmghg:<base64> → dict。"""
    try:
        raw = base64.b64decode(text)
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


class Spider(_BaseSpider):
    """漫国动漫。"""

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self._ext = {}

    def init(self, extend=""):
        try:
            super().init(extend)
        except Exception:
            pass
        try:
            if extend:
                self._ext = json.loads(extend) if isinstance(extend, str) else (extend or {})
        except Exception:
            self._ext = {}
        return None

    # ---------------------------------------------------------- 首页
    def homeContent(self, filter):
        out = {"class": [], "filters": {}}
        try:
            j = _api("/pc/channel", {"top-level": "true"})
            rows = (j.get("data") or j.get("list") or [])
        except Exception:
            return out
        classes = []
        filters = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            cid = str(row.get("id") or "").strip()
            name = str(row.get("name") or "").strip()
            if not cid or not name:
                continue
            classes.append({"type_id": cid, "type_name": name})
            f = [{"key": "type", "name": "类型",
                  "value": [{"n": "全部", "v": ""}] +
                           [{"n": t, "v": t} for t in (row.get("types") or [])[:40]]}]
            f.append({"key": "area", "name": "地区",
                      "value": [{"n": "全部", "v": ""}] +
                               [{"n": a, "v": a} for a in (row.get("areas") or [])]})
            f.append({"key": "year", "name": "年份",
                      "value": [{"n": "全部", "v": ""}] +
                               [{"n": y, "v": y} for y in (row.get("years") or [])[:30]]})
            f.append({"key": "sort", "name": "排序",
                      "value": [{"n": "综合", "v": "default"}, {"n": "最新", "v": "time"},
                                {"n": "最热", "v": "hits"}, {"n": "评分", "v": "score"}]})
            filters[cid] = f
        out["class"] = classes
        if filter:
            out["filters"] = filters
        return out

    def homeVideoContent(self):
        try:
            j = _api("/pc/video/list", {"page": 1, "limit": 24, "sort": "time"})
            return {"list": _vods((j.get("data") or {}).get("items") or [])}
        except Exception:
            return {"list": []}

    # ---------------------------------------------------------- 分类
    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg or 1)
        ext = extend or {}
        params = {
            "channel": tid,
            "page": page,
            "limit": 24,
            "type": ext.get("type") or "",
            "area": ext.get("area") or "",
            "year": ext.get("year") or "",
            "sort": ext.get("sort") or "default",
        }
        try:
            j = _api("/pc/video/list", params)
            data = j.get("data") or {}
            total = int(data.get("total") or 0)
            items = _vods(data.get("items") or [])
        except Exception:
            return {"list": [], "page": page, "pagecount": page, "limit": 24, "total": 0}
        pages = max(1, (total + 23) // 24) if total else page + 1
        return {"list": items, "page": page, "pagecount": pages,
                "limit": 24, "total": total or len(items)}

    # ---------------------------------------------------------- 搜索
    def searchContent(self, key, quick, pg="1"):
        page = int(pg or 1)
        try:
            j = _api("/pc/video/search", {"key": key, "page": page, "limit": 20})
            data = j.get("data") or {}
            items = _vods(data.get("items") or data.get("list") or [])
        except Exception:
            items = []
        return {"list": items, "page": page}

    # ---------------------------------------------------------- 详情
    def detailContent(self, ids):
        vid = str((ids or [""])[0]).strip()
        if not vid.isdigit():
            return {"list": []}
        j = _api("/pc/video/detail", {"id": vid})
        data = j.get("data") or {}
        if not data:
            return {"list": []}
        parts = [p for p in (data.get("parts") or []) if isinstance(p, dict)]
        flags, groups = [], []
        for part in parts:
            play = str(part.get("play") or "").strip()
            zh = str(part.get("play_zh") or "").strip() or play or "线路"
            eps = [str(x) for x in (part.get("part") or []) if str(x).strip()]
            if not play or not eps:
                continue
            # 按画质拆线路：YG 要求线路名写成「共和国 · 4K」「共和国 · 1080P」，
            # 流量紧的时候手动选低档线路。
            quals = _probe_quals(vid, play, eps)
            if not quals:
                flags.append(_enc(zh))
                groups.append("#".join(
                    "%s$%s" % (e, _mk_id(vid, play, e)) for e in eps))
                continue
            for q in quals:
                name = ("共和国 · %s" % q) if len(parts) == 1 \
                    else ("%s · %s" % (zh, q))
                flags.append(_enc(name))
                groups.append("#".join(
                    "%s$%s" % (e, _mk_id(vid, play, e, q)) for e in eps))
        vod = {
            "vod_id": vid,
            "vod_name": data.get("name") or "",
            "vod_pic": data.get("pic") or "",
            "vod_year": str(data.get("year") or ""),
            "vod_area": data.get("area") or "",
            "vod_remarks": str(data.get("continu") or data.get("title") or ""),
            "vod_actor": data.get("actor") or "",
            "vod_director": data.get("director") or "",
            "vod_content": _strip(data.get("content") or ""),
            "vod_play_from": "$$$".join(flags),
            "vod_play_url": "$$$".join(groups),
        }
        return {"list": [vod]}

    # ---------------------------------------------------------- 播放
    def playerContent(self, flag, pid, vipFlags):
        info = _parse_id(pid)
        if not info:
            return {"parse": 1, "url": ""}
        vid, play, ep, want = info
        token = _episode_token(vid, play, ep)
        if not token:
            return {"parse": 1, "url": ""}
        try:
            items = _playaddrs(token)
        except Exception:
            items = []
        if not items:
            return {"parse": 1, "url": ""}
        # 画质由「线路名」承担，这里只回一条地址：
        # 取不高于所选档位的最高一档（选 1080P 时不会塞 4K）；
        # 该集没有所选的档位就退回最高档，保证一定能播。
        pick = items[0]
        if want:
            want_rank = _quality_rank(want)
            for it in items:
                if _quality_rank(it["label"]) <= want_rank:
                    pick = it
                    break
        return {"parse": 0, "jx": 0, "header": {"User-Agent": UA},
                "danmaku": "", "url": pick["url"]}

    # ---------------------------------------------------------- 其它
    def localProxy(self, params):
        return None


# ------------------------------------------------------------ 工具
def _strip(html):
    import re
    text = re.sub(r"<br\s*/?>", "\n", str(html or ""), flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    return text.strip()


def _vods(items):
    out = []
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        vid = it.get("id")
        if vid is None:
            continue
        out.append({
            "vod_id": str(vid),
            "vod_name": it.get("name") or "",
            "vod_pic": it.get("pic") or "",
            "vod_remarks": str(it.get("continu") or ""),
            "vod_year": str(it.get("year") or ""),
            "vod_area": it.get("area") or "",
        })
    return out


_QL_CACHE = {}
_QL_LOCK = threading.Lock()
_QL_TTL = 1800


def _probe_quals(vid, play, eps):
    """探测该线路有哪些画质：采样首集和末集，合并两集出现过的档位。

    返回按分辨率从大到小的档位名（如 ["4K","1080P"]）。结果缓存半小时，
    避免每次打开详情都多打好几次接口。
    """
    key = "%s|%s" % (vid, play)
    now = time.time()
    with _QL_LOCK:
        hit = _QL_CACHE.get(key)
        if hit and now - hit[0] < _QL_TTL:
            return list(hit[1])
    picks = []
    for ep in (eps[0], eps[-1]) if len(eps) > 1 else (eps[0],):
        if ep and ep not in picks:
            picks.append(ep)
    found = {}

    def work(ep):
        try:
            for it in _playaddrs(_episode_token(vid, play, ep)):
                found[it["label"]] = _quality_rank(it["label"])
        except Exception:
            pass

    ths = [threading.Thread(target=work, args=(e,), daemon=True) for e in picks]
    for t in ths:
        t.start()
    for t in ths:
        t.join(10)
    out = sorted(found, key=lambda x: -found[x])
    with _QL_LOCK:
        _QL_CACHE[key] = (now, list(out))
    return out


def _episode_token(vid, play, ep):
    """查单集播放令牌。"""
    j = _api("/pc/video/play", {"id": vid, "play": play, "part": ep})
    rows = j.get("data") or []
    for row in rows:
        if isinstance(row, dict) and row.get("url"):
            return str(row["url"])
    return ""


def _mk_id(vid, play, ep, q=""):
    # 原 Java 源用 Base64.URL_SAFE|NO_PADDING（flag=11），
    # 这里保持一致，避免 + / = 之类字符在 URL 里出问题。
    obj = {"v": vid, "p": play, "e": ep}
    if q:
        obj["q"] = q
    payload = json.dumps(obj, ensure_ascii=False)
    raw = base64.urlsafe_b64encode(payload.encode("utf-8")).decode()
    return "dmghg:" + raw.rstrip("=")


def _parse_id(pid):
    pid = str(pid or "").strip()
    if pid.startswith("dmghg:"):
        pid = pid[6:]
    try:
        raw = base64.urlsafe_b64decode(pid + "=" * (-len(pid) % 4)).decode("utf-8")
        obj = json.loads(raw)
        return (str(obj.get("v") or ""), str(obj.get("p") or ""),
                str(obj.get("e") or ""), str(obj.get("q") or ""))
    except Exception:
        return None


# 部分内核按小写 spider 取类
spider = Spider
