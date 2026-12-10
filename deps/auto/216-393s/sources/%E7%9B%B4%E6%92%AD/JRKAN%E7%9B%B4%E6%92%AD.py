# coding=utf-8
# JRKAN 赛事直播 (api: py_jrkan) — 参照 4gtv_home_live.py 的 Spider 结构
#
# 数据来源：https://m.jrs33.com
#   首页内联 script 里 atob("...") 给出 line1/line2/line3 三条播放域名
#   赛事列表：OSS 上的 index.js（document.write 输出的 <ul class="item play">）
#   实时比分：OSS 的 tmp/event（JSONP + AES-128-ECB，key=abcdabcdabcdabcd）
#
# 映射方式（赛事站没有点播剧集，按下述方式落到 TVBox 模型）：
#   homeContent      -> 分类：全部 / 足球 / 篮球 / 其他（filters 给联赛子分类）
#   categoryContent  -> 赛事列表，vod 为单场比赛
#   detailContent    -> 每场比赛按线路展开子频道（主播解说1 / 高清直播2 ...）
#   playerContent    -> 现场解析 m3u8（steam -> sm/pao/wen/mgxl -> msss 或 XXTEA 密文）
#   liveContent      -> 输出 M3U（纬来体育单频道，赛事实时流走分类页）
#
# 零第三方依赖：AES / XXTEA 均为纯 Python 实现，HTTP 优先 requests、回落 urllib
import sys
import re
import json
import time
import base64
import struct
import ssl
import datetime

sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def __init__(self):
            pass


# ==================== 站点常量 ====================
JRS_HOME = "https://m.jrs33.com/"
JRS_WLTY = "https://m.jrs33.com/wlty.html"
JRS_IDX_FALLBACK = "https://im-imgs-bucket.oss-accelerate.aliyuncs.com/index.js?t_5"
JRS_EVT = "https://im-imgs-bucket.oss-accelerate.aliyuncs.com/tmp/event?type=zqlq&callback=cb"
JRS_KEY = "abcdabcdabcdabcd"          # 赛事数据 AES-128-ECB
PAPS_KEY = "ABCDEFGHIJKLMNOPQRSTUVWX"  # paps 播放器 XXTEA
JRS_UA = ("Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

# 分类（与官网导航一致）
CATS = [("all", "全部"), ("1", "足球"), ("2", "篮球"), ("3", "其他")]
# 官网写死的联赛子分类
LEAGUES = {
    "all": ["NBA", "德甲", "英超", "CBA"],
    "1": ["韩K联", "德乙", "德甲", "英超"],
    "2": ["CBA", "NBA"],
    "3": ["电竞", "网球", "棒球", "橄榄球", "冰球", "排球", "桌球", "乒乓球", "羽毛球", "高尔夫"],
}

_CACHE = {}


# ==================== HTTP ====================
def _decode_bytes(b):
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except Exception:
            pass
    return b.decode("utf-8", "ignore")


def _http(url, referer=None, timeout=15):
    """GET 取文本；HTTP 状态 >=400 抛异常（供线路轮换判断死流）"""
    headers = {"User-Agent": JRS_UA}
    if referer:
        headers["Referer"] = referer
    try:
        import requests
        try:
            import urllib3
            urllib3.disable_warnings()
        except Exception:
            pass
        r = requests.get(url, headers=headers, timeout=(5, timeout), verify=False)
        if r.status_code >= 400:
            raise RuntimeError("HTTP %d" % r.status_code)
        return _decode_bytes(r.content)
    except ImportError:
        pass
    import urllib.request
    req = urllib.request.Request(url, headers=headers)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return _decode_bytes(resp.read())
    except Exception as e:
        raise RuntimeError(str(e))


# ==================== AES-128-ECB 解密（纯 Python） ====================
def _xtime(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x1B) & 0xFF
    return a & 0xFF


def _build_aes_tables():
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x = x ^ _xtime(x)
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    sbox = [0] * 256
    isbox = [0] * 256
    for i in range(256):
        inv = 0 if i == 0 else exp[255 - log[i]]
        s = inv
        for sh in range(1, 5):
            s ^= ((inv << sh) | (inv >> (8 - sh))) & 0xFF
        s = (s ^ 0x63) & 0xFF
        sbox[i] = s
        isbox[s] = i
    return exp, log, sbox, isbox


_AES_EXP, _AES_LOG, _AES_SBOX, _AES_ISBOX = _build_aes_tables()


def _gmul(a, b):
    if a == 0 or b == 0:
        return 0
    return _AES_EXP[_AES_LOG[a] + _AES_LOG[b]]


def _expand_key(key):
    w = list(key)
    rcon = 1
    for i in range(4, 44):
        t = w[(i - 1) * 4:(i - 1) * 4 + 4]
        if i % 4 == 0:
            t = [t[1], t[2], t[3], t[0]]
            t = [_AES_SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        w.extend([w[(i - 4) * 4 + j] ^ t[j] for j in range(4)])
    return [w[r * 16:(r + 1) * 16] for r in range(11)]


def _aes_dec_block(blk, rks):
    s = [blk[i] ^ rks[10][i] for i in range(16)]
    for rnd in range(9, 0, -1):
        t = [0] * 16
        for c in range(4):
            for r in range(4):
                t[4 * c + r] = s[4 * ((c - r) % 4) + r]
        s = [_AES_ISBOX[b] for b in t]
        s = [s[i] ^ rks[rnd][i] for i in range(16)]
        t = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
            t[4 * c] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
            t[4 * c + 1] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
            t[4 * c + 2] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
            t[4 * c + 3] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)
        s = t
    t = [0] * 16
    for c in range(4):
        for r in range(4):
            t[4 * c + r] = s[4 * ((c - r) % 4) + r]
    s = [_AES_ISBOX[b] for b in t]
    return [s[i] ^ rks[0][i] for i in range(16)]


def _py_aes_ecb_decrypt(raw, key_b):
    rks = _expand_key(key_b)
    out = bytearray()
    for off in range(0, len(raw) - 15, 16):
        out.extend(_aes_dec_block(raw[off:off + 16], rks))
    if out:
        pad = out[-1]
        if 0 < pad <= 16:
            out = out[:-pad]
    return bytes(out)


def _aes_decrypt_b64(b64s, key):
    s = re.sub(r"[^A-Za-z0-9+/=]", "", str(b64s or ""))
    raw = base64.b64decode(s + "=" * (-len(s) % 4))
    try:
        from Crypto.Cipher import AES  # 有就用 C 实现，快很多
        data = AES.new(key.encode("utf-8")[:16], AES.MODE_ECB).decrypt(raw)
        if data:
            pad = data[-1]
            if 0 < pad <= 16:
                data = data[:-pad]
        return data.decode("utf-8", "ignore")
    except Exception:
        return _py_aes_ecb_decrypt(raw, key.encode("utf-8")[:16]).decode("utf-8", "ignore")


# ==================== XXTEA 解密（paps 播放器） ====================
def _xxtea_decrypt(b64s, key):
    s = re.sub(r"[^A-Za-z0-9+/=]", "", str(b64s or ""))
    data = base64.b64decode(s + "=" * (-len(s) % 4))
    n = len(data) // 4
    if n == 0:
        return ""
    v = list(struct.unpack("<%dI" % n, data[:n * 4]))
    kb = (key.encode("utf-8") + b"\0" * 16)[:16]
    k = list(struct.unpack("<4I", kb))
    delta = 0x9E3779B9
    rounds = 6 + 52 // n
    total = (rounds * delta) & 0xFFFFFFFF
    y = v[0]
    while total != 0:
        e = (total >> 2) & 3
        for p in range(n - 1, 0, -1):
            z = v[p - 1]
            mx = ((((z >> 5) ^ ((y << 2) & 0xFFFFFFFF)) +
                   ((y >> 3) ^ ((z << 4) & 0xFFFFFFFF))) & 0xFFFFFFFF) ^ \
                 (((total ^ y) + (k[(p & 3) ^ e] ^ z)) & 0xFFFFFFFF)
            v[p] = (v[p] - mx) & 0xFFFFFFFF
            y = v[p]
        z = v[n - 1]
        mx = ((((z >> 5) ^ ((y << 2) & 0xFFFFFFFF)) +
               ((y >> 3) ^ ((z << 4) & 0xFFFFFFFF))) & 0xFFFFFFFF) ^ \
             (((total ^ y) + (k[e] ^ z)) & 0xFFFFFFFF)
        v[0] = (v[0] - mx) & 0xFFFFFFFF
        y = v[0]
        total = (total - delta) & 0xFFFFFFFF
    return struct.pack("<%dI" % n, *v).decode("utf-8", "ignore")


# ==================== 文本工具 ====================
def _strip(s):
    s = re.sub(r"<[^>]*>", "", str(s or ""))
    s = s.replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", s).strip()


def _pick(pattern, s):
    m = re.search(pattern, str(s or ""))
    return _strip(m.group(1)) if m else ""


def _b64e(s):
    return base64.urlsafe_b64encode(str(s).encode("utf-8")).decode().rstrip("=")


def _b64d(s):
    s = str(s or "")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "ignore")


# ==================== 站点解析 ====================
def _home_hosts():
    html = _http(JRS_HOME, JRS_HOME, 15)
    hosts = {}
    for m in re.finditer(r'(line\d)\s*:\s*atob\("([^"]+)"\)', html):
        try:
            v = base64.b64decode(m.group(2) + "=" * (-len(m.group(2)) % 4))
            hosts[m.group(1)] = _decode_bytes(v)
        except Exception:
            pass
    idx = _pick(r'src="([^"]*index\.js[^"]*)"', html)
    if not idx:
        idx = JRS_IDX_FALLBACK
    if idx.startswith("//"):
        idx = "https:" + idx
    elif idx.startswith("/"):
        idx = "https://m.jrs33.com" + idx
    return {"h": hosts, "idx": idx}


def _hosts_cached():
    now = time.time()
    c = _CACHE.get("hosts")
    if c and now - c["t"] < 1800 and c["h"].get("line1"):
        return c
    h = _home_hosts()
    c = {"t": now, "h": h["h"], "idx": h["idx"]}
    _CACHE["hosts"] = c
    return c


def _parse_index(txt):
    norm = re.sub(r"""'\s*\+\s*getPlayUrl\(\s*"line(\d)"\s*,\s*"(\d+)"\s*\)\s*\+\s*'""",
                  r"@@PL\1:\2@@", str(txt))
    html = re.sub(r"document\.write\('([\s\S]*?)'\);", r"\1", norm)
    out, seen = [], set()
    for c in html.split('<ul class="item play')[1:]:
        lid = _pick(r'data-lid="([^"]*)"', c)
        if not lid:
            continue
        tid = lid.split(",")[0]
        if not tid or tid in seen:
            continue
        seen.add(tid)

        hs = c.find("lab_team_home")
        vs = c.find("lab_vs")
        a_s = c.find("lab_team_away")
        seg_h = c[hs:vs if vs > hs else len(c)]
        seg_a = c[a_s:] if a_s >= 0 else ""

        it = {
            "id": tid,
            "league": _pick(r'lab_events[\s\S]*?<span class="name">([^<]*)<', c),
            "time": _pick(r'lab_time">([^<]*)<', c),
            "home": _pick(r'<strong class="name">([^<]*)<', seg_h),
            "away": _pick(r'<strong class="name">([^<]*)<', seg_a),
            "homeScore": _pick(r'<em class="bf"[^>]*>([^<]*)<', seg_h),
            "awayScore": _pick(r'<em class="bf"[^>]*>([^<]*)<', seg_a),
            "homePic": _pick(r'<img[^>]*src="([^"]+)"', seg_h),
            "awayPic": _pick(r'<img[^>]*src="([^"]+)"', seg_a),
            "statusText": _pick(r'sub_status">([\s\S]*?)</div>', c),
            "half": _pick(r'lab_bc"><span>([^<]*)<', c),
            "corner": _pick(r'lab_jq"><span>([^<]*)<', c),
            "vids": [],
        }
        pic = it["homePic"] + it["awayPic"]
        it["sport"] = 2 if "/basketball/" in pic else (1 if "/football/" in pic else 3)

        vmap = {}
        for pm in re.finditer(r"@@PL(\d):(\d+)@@", c):
            vmap[pm.group(1)] = pm.group(2)
        for ln in (1, 2, 3):
            if vmap.get(str(ln)):
                it["vids"].append({"line": ln, "pid": vmap[str(ln)]})
        if not it["home"] or not it["away"]:
            continue
        out.append(it)
    return out


def _parse_event(txt):
    s = str(txt or "")
    a, b = s.find("("), s.rfind(")")
    if a < 0 or b <= a:
        return {}
    try:
        arr = json.loads(s[a + 1:b])
        js = _aes_decrypt_b64(str(arr[0]), JRS_KEY)
        data = json.loads(js)
    except Exception:
        return {}
    lst = data.get("list") or {}
    fields = lst.get("fields") or []
    rows = lst.get("values") or []
    out = {}
    for row in rows:
        o = {}
        for i, f in enumerate(fields):
            o[f] = row[i] if i < len(row) else None
        out[str(o.get("id"))] = o
    return out


def _start_ts(it, ev):
    if ev and ev.get("st_first"):
        try:
            return int(ev["st_first"])
        except Exception:
            pass
    if it.get("startTs"):
        return it["startTs"]
    m = re.match(r"(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})", str(it.get("time") or ""))
    if not m:
        return 0
    now = datetime.datetime.now()
    try:
        t = datetime.datetime(now.year, int(m.group(1)), int(m.group(2)),
                             int(m.group(3)), int(m.group(4))).timestamp()
    except Exception:
        return 0
    if t - now.timestamp() > 180 * 86400:
        t -= 365 * 86400
    if now.timestamp() - t > 300 * 86400:
        t += 365 * 86400
    return int(t)


def _status_text(it, ev):
    sport = int(it.get("sport") or 1)
    if not ev:
        if it.get("statusText"):
            return it["statusText"]
        ts = _start_ts(it, None)
        if not ts:
            return "未开始"
        diff = time.time() - ts
        if diff < 0:
            return "未开始"
        if diff <= (150 if sport == 2 else 120) * 60:
            return "进行中"
        return "已结束"
    st = int(ev.get("status") or 0)
    if st == 0:
        return "未开始"
    if sport == 1:
        return {1: "上半场", 2: "中场", 3: "下半场", 4: "加时赛", 5: "点球大战"}.get(st, "进行中")
    if sport == 2:
        names = {1: "第一节", 2: "第一节结束", 3: "第二节", 4: "第二节结束",
                 5: "第三节", 6: "第三节结束", 7: "第四节", 8: "第四节结束"}
        return names.get(st, "加时/进行中")
    return "进行中"


def _score_of(it, ev):
    if ev and int(ev.get("status") or 0) == 0:
        return ""
    s1 = ev.get("s1") if ev else it.get("homeScore")
    s2 = ev.get("s2") if ev else it.get("awayScore")
    s1 = "" if s1 is None else str(s1)
    s2 = "" if s2 is None else str(s2)
    if s1 == "" and s2 == "":
        return ""
    return s1 + "-" + s2


def _list():
    now = time.time()
    c = _CACHE.get("list")
    if c and now - c["t"] < 60 and c["items"]:
        return c
    hh = _hosts_cached()
    items = _parse_index(_http(hh["idx"], JRS_HOME, 20))
    ev = {}
    try:
        ev = _parse_event(_http(JRS_EVT + "&_=%d" % int(now * 1000), JRS_HOME, 12))
    except Exception:
        pass
    for it in items:
        e = ev.get(it["id"])
        it["score"] = _score_of(it, e)
        it["status"] = _status_text(it, e)
        if e:
            if e.get("hs1") is not None:
                it["half"] = "%s-%s" % (e.get("hs1"), "" if e.get("hs2") is None else e.get("hs2"))
            if e.get("corner1") is not None:
                it["corner"] = "%s-%s" % (e.get("corner1"), "" if e.get("corner2") is None else e.get("corner2"))
            try:
                it["startTs"] = int(e.get("st_first") or 0)
            except Exception:
                it["startTs"] = 0
            try:
                it["hot"] = int(e.get("hot") or 0)
            except Exception:
                it["hot"] = 0
        else:
            it["startTs"] = _start_ts(it, None)
            it["hot"] = 0
        if e and int(e.get("status") or 0) > 0:
            it["state"] = "live"
        elif it["status"] == "已结束":
            it["state"] = "end"
        else:
            it["state"] = "up"
    live_items = [x for x in items if x["state"] == "live"]
    up_items = [x for x in items if x["state"] == "up"]
    end_items = [x for x in items if x["state"] == "end"]
    live_items.sort(key=lambda x: x.get("startTs") or 0)
    up_items.sort(key=lambda x: x.get("startTs") or 0)
    end_items.sort(key=lambda x: x.get("startTs") or 0, reverse=True)
    items = live_items + up_items + end_items
    c = {"t": now, "items": items}
    _CACHE["list"] = c
    return c


# ==================== 播放解析 ====================
def _to_ip(u):
    """站内地址常写成 //host/path，补齐协议头"""
    s = str(u)
    if s.startswith("//"):
        return "http:" + s
    if not s.startswith("http"):
        return "http://" + s
    return s


def _get_page(host, path, ref, timeout=15):
    """优先 https，失败回落 http；https 探测给短超时，失败过的域名记下直接走 http"""
    h = str(host)
    if h.startswith("http://"):
        key = "nohttps_" + h[7:]
        if not _CACHE.get(key):
            try:
                return _http("https://" + h[7:] + path, ref, min(timeout, 3))
            except Exception:
                _CACHE[key] = True
    return _http(h + path, ref, timeout)


def _reverse_host(u):
    """与站点 msss.html 的 restoreStreamUrl 一致：反转二级域名（hdl3.hwshb.com -> hdl3.bhswh.com）"""
    s = str(u)
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*:)?//([^/?#]+)(.*)$", s)
    if not m:
        return s
    proto = m.group(1) or ""
    parts = m.group(2).split(".")
    if len(parts) >= 3:
        i = len(parts) - 2
        parts[i] = parts[i][::-1]
    tail = m.group(3) or ""
    if s.startswith("//"):
        return "//" + ".".join(parts) + tail
    return proto + "//" + ".".join(parts) + tail


def _enc_token(u):
    """token 是 base64（含 + / =），必须按查询参数转义，否则 + 被服务端解成空格 -> 401"""
    def rep(m):
        v = m.group(2)
        if "%" in v:  # 已编码过一次的先还原，避免重复编码
            try:
                from urllib.parse import unquote
                v = unquote(v)
            except Exception:
                pass
        try:
            from urllib.parse import quote
            v = quote(v, safe="")
        except Exception:
            pass
        return m.group(1) + "token=" + v
    return re.sub(r"([?&])token=([^&#]*)", rep, str(u))


def _pick_m3u8(cands, ref):
    """能取到 #EXTM3U 的优先；有响应但非 m3u8 留作兜底；无响应（404 死流）跳过"""
    fallback, last = "", ""
    for u in cands:
        if not u:
            continue
        try:
            t = _http(u, ref, 8)
            if "#EXTM3U" in t:
                return u
            if not fallback:
                fallback = u
            last = "响应非m3u8"
        except Exception as e:
            last = str(e)
    if fallback:
        return fallback
    raise RuntimeError(last or "播放地址不可用")


class _DeadStream(Exception):
    """解出的流地址确认不可用（404 等），无需再换线路重试"""
    pass


def _paps_play(page, ref):
    """paps 型播放页（mgxl / wen / pao）：内嵌 XXTEA 密文，解出即 m3u8"""
    m = re.search(r'var encodedStr\s*=\s*"([^"]+)"', str(page))
    if not m:
        raise RuntimeError("播放器无密文")
    plain = _xxtea_decrypt(m.group(1), PAPS_KEY).replace("\\/", "/")
    du = re.search(r'https?://[^"\s\\]+\.m3u8[^"\s\\]*', plain)
    if not du:
        raise RuntimeError("解密未取到地址")
    u = du.group(0)
    mirror = u.replace("https:", "http:", 1) if u.startswith("https:") else u.replace("http:", "https:", 1)
    try:
        return _pick_m3u8([u, mirror], ref)
    except Exception as e:
        # 该链路地址与线路无关，换线路也是同一个地址，直接放弃
        raise _DeadStream(str(e) or "流地址不可用")


def _msss_from_page(page, ref):
    """内页解析：msss 参数（双重编码）或直链 m3u8"""
    m = re.search(r'msss\.html\?id=([^"\'\s<>]+)', str(page))
    if m:
        try:
            from urllib.parse import unquote
            u = unquote(unquote(m.group(1)))
        except Exception:
            u = m.group(1)
        if not u.startswith("//") and not u.startswith("http"):
            u = "//" + u
        return _pick_m3u8([_to_ip(_enc_token(_reverse_host(u))), _to_ip(_enc_token(u))], ref)
    d = re.search(r'(https?:)?//[^"\'\s<>]+\.m3u8[^"\'\s<>]*', str(page))
    if d:
        u = _to_ip(d.group(0))
        return _pick_m3u8([_enc_token(_reverse_host(u)), _enc_token(u)], ref)
    return ""


def _play_from_host(host, pid, sub_path=None):
    if sub_path:
        sp = str(sub_path)
        sm = re.search(r'sm\.html\?id=([^&"\'\s<]+)', sp)
        if sm:
            sp = "/play/%s.html" % sm.group(1)
        sub = _get_page(host, sp, host + "/play/steam" + str(pid) + ".html")
        try:
            return _paps_play(sub, host + sp)
        except RuntimeError as e:  # 无密文说明不是 paps 页，继续按 msss 解析；死流(_DeadStream)直接穿透
            if "无密文" not in str(e):
                raise
        r = _msss_from_page(sub, host + sp)
        if r:
            return r
        raise RuntimeError("子频道未解析到播放地址")

    page = _get_page(host, "/play/steam" + str(pid) + ".html", JRS_HOME)
    m = re.search(r'sm\.html\?id=([^"\'&<\s]+)', page)
    if m:
        sid = m.group(1)
        inner = _get_page(host, "/play/" + sid + ".html", host + "/play/sm.html?id=" + sid)
        r = _msss_from_page(inner, host + "/play/sm.html?id=" + sid)
        if r:
            return r
        raise RuntimeError("未解析到 m3u8")
    # 新版播放器：steam 页内嵌 iframe /play/mgxl/?id=频道号
    ifr = re.search(r'src="(/play/mgxl/[^"]+|//[^"]*/play/mgxl/[^"]+)"', page)
    if not ifr:
        ifr = re.search(r'class="sub_player"[^>]*src="([^"]+)"', page)
    if ifr:
        mu = ifr.group(1)
        if mu.startswith("//"):
            mu = "http:" + mu
        elif mu.startswith("/"):
            mu = host + mu
        return _paps_play(_http(mu, host + "/play/steam" + str(pid) + ".html", 15), mu)
    d = re.search(r'(https?:)?//[^"\'\s<>]+\.m3u8[^"\'\s<>]*', page)
    if d:
        u = _to_ip(d.group(0))
        return _pick_m3u8([_enc_token(_reverse_host(u)), _enc_token(u)], host)
    raise RuntimeError("未找到播放器入口")


def _play(pid, prefer_line=None, sub_path=None, budget=28):
    """按线路轮换解析；同一条线路失败换下一条，超预算即放弃（避免长时间转圈）"""
    t0 = time.time()
    last = ""
    for rnd in range(2):
        if rnd == 0:
            hh = _hosts_cached()
        else:
            h = _home_hosts()  # 域名可能过期，强制刷新一次
            hh = {"h": h["h"]}
            _CACHE["hosts"] = {"t": time.time(), "h": h["h"], "idx": h["idx"]}
        order = []
        if prefer_line and hh["h"].get("line%s" % prefer_line):
            order.append("line%s" % prefer_line)
        for i in (1, 2, 3):
            if "line%d" % i not in order:
                order.append("line%d" % i)
        for ln in order:
            if time.time() - t0 > budget:
                break
            host = hh["h"].get(ln)
            if not host:
                continue
            try:
                return _play_from_host(host, pid, sub_path)
            except _DeadStream:
                raise
            except Exception as e:
                last = str(e)
    raise RuntimeError(last or "线路全部失败")


def _channels_of(line, pid):
    """steam 页 sub_playlist 下的子频道（data-play 以 = 开头的是占位项）"""
    key = "ch_%s" % pid
    c = _CACHE.get(key)
    if c and time.time() - c["t"] < 60 and c["c"]:
        return c["c"]
    hh = _hosts_cached()
    host = hh["h"].get("line%s" % line) or hh["h"].get("line1")
    if not host:
        return []
    page = _get_page(host, "/play/steam" + str(pid) + ".html", JRS_HOME, 10)
    out = []
    for m in re.finditer(r'<a[^>]*data-play="([^"]+)"[^>]*>([\s\S]*?)</a>', page):
        p = m.group(1)
        if not p or p.startswith("="):
            continue
        nm = _pick(r"<strong>([^<]*)</strong>", m.group(2))
        if not nm:
            continue
        out.append({"name": nm, "path": p})
    _CACHE[key] = {"t": time.time(), "c": out}
    return out


def _wlty_url():
    """纬来体育：/wlty.html 的 pap.html?id=<base64>，两次 base64 + 两次反转"""
    c = _CACHE.get("wlty")
    if c and time.time() - c["t"] < 600 and c["u"]:
        return c["u"]
    html = _http(JRS_WLTY, JRS_HOME, 15)
    m = re.search(r"pap\.html\?id=([A-Za-z0-9+/=]+)", html)
    if not m:
        raise RuntimeError("未找到纬来体育播放器")
    s = m.group(1)
    u = _decode_bytes(base64.b64decode(s + "=" * (-len(s) % 4)))[::-1]
    u = _decode_bytes(base64.b64decode(u + "=" * (-len(u) % 4)))[::-1]
    if not u.startswith("http"):
        raise RuntimeError("纬来体育地址解码失败")
    _CACHE["wlty"] = {"t": time.time(), "u": u}
    return u


def _find(vid):
    for it in _list()["items"]:
        if it["id"] == str(vid):
            return it
    return None


def _ext_val(extend, key):
    if not extend or not isinstance(extend, dict):
        return ""
    if isinstance(extend.get("extend"), dict):  # 部分壳会把筛选值再包一层
        extend = extend["extend"]
    v = extend.get(key)
    if isinstance(v, dict):
        v = v.get("value") or v.get("v")
    return "" if v is None else str(v)


# ==================== Spider ====================
class Spider(_BaseSpider):
    def getName(self):
        return "JRKAN直播"

    def init(self, extend=""):
        try:
            super(Spider, self).init(extend)  # 兼容壳的基类初始化
        except Exception:
            pass

    # ---------- 首页分类 ----------
    def homeContent(self, filter):
        classes = [{"type_name": n, "type_id": t} for t, n in CATS]
        dynamic = []
        try:  # 当天实际在播的联赛补进子分类，失败则只用官网固定项
            for it in _list()["items"]:
                nm = it.get("league") or ""
                if nm and nm not in dynamic:
                    dynamic.append(nm)
        except Exception:
            dynamic = []
        filters = {}
        for t, _ in CATS:
            fixed = LEAGUES.get(t, [])
            vals = [{"n": "全部联赛", "v": ""}, {"n": "热门", "v": "__hot"}]
            vals += [{"n": x, "v": x} for x in fixed]
            if t == "all":  # 再补当天在播、官网导航里没有的联赛
                for nm in dynamic[:8]:
                    if nm not in fixed:
                        vals.append({"n": nm, "v": nm})
            filters[t] = [{"key": "league", "name": "联赛", "value": vals}]
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        vods = []
        try:
            for it in _list()["items"][:20]:
                vods.append(self._vod(it))
        except Exception:
            pass
        return {"list": vods}

    # ---------- 列表 ----------
    def _vod(self, it):
        mark = it.get("status") or ""
        if it.get("score"):
            mark = "%s %s" % (mark, it["score"])
        return {
            "vod_id": it["id"],
            "vod_name": "%s vs %s" % (it["home"], it["away"]),
            "vod_pic": it.get("homePic") or "",
            "vod_remarks": mark,
            "vod_year": "",
            "vod_area": it.get("league") or "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": self._content(it),
        }

    def _content(self, it):
        rows = ["联赛：%s" % (it.get("league") or "-"),
                "时间：%s" % (it.get("time") or "-"),
                "状态：%s" % (it.get("status") or "-")]
        if it.get("score"):
            rows.append("比分：%s" % it["score"])
        if it.get("half"):
            rows.append("半场：%s" % it["half"])
        if it.get("corner") and int(it.get("sport") or 1) == 1:
            rows.append("角球：%s" % it["corner"])
        return "\n".join(rows)

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg) if pg else 1
        except Exception:
            pg = 1
        league = _ext_val(extend, "league")
        items = _list()["items"]
        if tid in ("1", "2", "3"):
            items = [x for x in items if str(x.get("sport")) == tid]
        if league == "__hot":
            items = sorted(items, key=lambda x: (-(x.get("hot") or 0), 0 if x["state"] == "live" else 1))
            items = items[:20]
        elif league:
            items = [x for x in items if league in (x.get("league") or "")]
        total = len(items)
        size = 20
        start = (pg - 1) * size
        page_items = items[start:start + size]
        return {
            "page": pg,
            "pagecount": max(1, (total + size - 1) // size),
            "limit": size,
            "total": total,
            "list": [self._vod(x) for x in page_items],
        }

    # ---------- 详情：每条线路展开子频道 ----------
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        it = _find(vid)
        if not it:
            return {"list": []}
        froms, urls = [], []
        for v in it.get("vids") or []:
            line, pid = int(v["line"]), str(v["pid"])
            chs = []
            try:
                chs = _channels_of(line, pid)
            except Exception:
                chs = []
            if chs:
                segs = ["%s$%s|%d|%s" % (c["name"], pid, line, _b64e(c["path"])) for c in chs]
            else:
                segs = ["默认线路$%s|%d|" % (pid, line)]
            froms.append("线路%d" % line)
            urls.append("#".join(segs))
        vod = self._vod(it)
        vod["vod_play_from"] = "$$$".join(froms)
        vod["vod_play_url"] = "$$$".join(urls)
        return {"list": [vod]}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        rid = str(id or "")
        parts = rid.split("|")
        pid = parts[0]
        line = int(parts[1]) if len(parts) > 1 and parts[1] else None
        sub = _b64d(parts[2]) if len(parts) > 2 and parts[2] else None
        url = ""
        try:
            url = _play(pid, line, sub)
        except Exception as e:
            print("[py_jrkan] playerContent error: %s" % e)
            if sub:  # 该子频道无流时回落到本场默认线路，避免直接黑屏
                try:
                    url = _play(pid, line, None)
                except Exception as e2:
                    print("[py_jrkan] fallback error: %s" % e2)
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": {}}
        return {"parse": 0, "playUrl": "", "url": url,
                "header": {"User-Agent": JRS_UA, "Referer": JRS_HOME}}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        k = str(key or "").lower()
        vods = []
        try:
            for it in _list()["items"]:
                if k in (it["home"] + it["away"] + (it.get("league") or "")).lower():
                    vods.append(self._vod(it))
        except Exception:
            pass
        return {"list": vods}

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    # ---------- 直播（M3U） ----------
    def liveContent(self, url):
        # 赛事为动态流，需按场次现场解析，故 M3U 里只放常驻的纬来体育；
        # 各场比赛请走分类 -> 详情 -> 播放。
        try:
            u = _wlty_url()
        except Exception as e:
            print("[py_jrkan] wlty error: %s" % e)
            return "#EXTM3U\n#EXTINF:-1,No Stream\n"
        return "\n".join([
            "#EXTM3U",
            "# Generated by py_jrkan",
            '#EXTINF:-1 tvg-id="jrkan_0" tvg-name="纬来体育" group-title="JRKAN",纬来体育',
            u,
        ])

    def isVideoFormat(self, url):
        return ".m3u8" in str(url)

    def manualVideoCheck(self):
        return False
