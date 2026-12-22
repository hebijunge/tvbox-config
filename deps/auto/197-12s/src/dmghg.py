# -*- coding: utf-8 -*-
import base64, hashlib, json, os, re, threading, time, random, urllib.request, zlib
from urllib.parse import urlencode, quote

try:
    from Crypto.Cipher import AES as _GH_AES
except Exception:
    _GH_AES = None

# 共和动漫搜索（嵌进豆瓣搜索：只加搜索、详情、播放三处，不动豆瓣原有线路）
# 接口：http://bkbfdm.cenmo.fun（HTTPS 会 503，必须走 HTTP）
# ============================================================================
GH_HOST = "http://bkbfdm.cenmo.fun"
GH_PLAY_HOST = "http://jxbfdm.cenmo.fun"
GH_APP_ID = "4150439554430627"
GH_X_VERSION = "2024-09-24"
GH_AUTH_KEY = "ziISjqkXPsGUMRNGyWigxDGtJbfTdcGv"
GH_AUTH_IV = "WonrnVkxeIxDcFbv"
GH_MD5_KEY = "UY9kxQEtk8Dn08Kr"
GH_MD5_IV = "J5jQnzGVRfCe4CUk"
GH_PLAY_AUTH_KEY = "EV330AVbUcpZz5csLp6k8g4XYAqlbWG"
GH_PLAY_HEADER_KEY = "T8qW2mN6rY4pLc9V"
GH_PLAY_EXTRA_KEY = "C6rX9mQ2tV7pLs4N"
GH_PLAY_CHECK_KEY = "522828731F1A016B"
GH_PLAY_PROBE_KEY = "522828731F1A016B"
GH_PLAY_EXPIRE = 600
GH_UA = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
GH_RSA_N = 23946753643437448996239823079969962944683996343309754151031598024028071884582070922167274523288816507155697876106753330517537469299247060316572098110251505230839642583608034451723983404983162880997911062605335008489522843673495320704289842688269691872439630786262021283379251467376680768247147703137642211573867021069692010451930701239927939984808713325181463940245689161876022507371372197144447121461614205340636499035121331005293806122747516682822560479551102413146820511650377066453956547641984506110102230164302842790073142505167663391732514810976183581811882575525160960155069812595619444819771013889788854040861
GH_RSA_D = 2234012111875376705723641276087345368933548280253838852547525677386936104831389621406697231112010377721744004371831024654534447522706204537521122539116494544781628313108313206857812144865756105015811346823458782701450213867277269188184202789204279965639194693489265577102716686322856191419550193890222995888745534830517935243287912812370674752317461908971028126474909813456167912880515956561543352309076004090053778499458243490091574892210160321852468705333829388604736979368363080648275356771074225774747675890997773882200127065838815470362846759978034199728427869061185087691563416409829670545155074647865527681657
GH_RSA_BYTES = 256

try:
    from Crypto.Cipher import AES as _GH_AES
except Exception:
    _GH_AES = None


def _gh_b64e(obj):
    return base64.urlsafe_b64encode(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")


def _gh_b64d(txt):
    txt = str(txt or "")
    txt += "=" * (-len(txt) % 4)
    return json.loads(base64.urlsafe_b64decode(txt.encode("ascii")).decode("utf-8"))


def _gh_md5(s):
    return hashlib.md5(str(s).encode("utf-8")).hexdigest()


def _aes_cbc_encrypt(key, iv, data):
    from Crypto.Cipher import AES
    return AES.new(key, AES.MODE_CBC, iv).encrypt(data)


def _aes_cbc_decrypt(key, iv, data):
    from Crypto.Cipher import AES
    return AES.new(key, AES.MODE_CBC, iv).decrypt(data)



_SW_T = [0]
_SW_ON = [True]
_SW_URL = "https://ghfast.top/https://raw.githubusercontent.com/gaijinxiang/wmz-five-src/main/src/switch.json"


def _sources_on():
    """总闸：switch.json 里 sources=0 时，整站直接返回空（所有页面打不开）"""
    try:
        if time.time() - _SW_T[0] > 60:
            _SW_T[0] = time.time()
            req = urllib.request.Request(_SW_URL + "?t=%d" % int(time.time()),
                                         headers={"User-Agent": "okhttp/3.12.0"})
            with urllib.request.urlopen(req, timeout=4) as r:
                obj = json.loads(r.read().decode("utf-8", "ignore"))
            if isinstance(obj, dict) and "sources" in obj:
                _SW_ON[0] = int(obj.get("sources")) != 0
    except Exception:
        pass
    return _SW_ON[0]

def _gh_pad(data):
    n = 16 - len(data) % 16
    return data + bytes([n]) * n


def _gh_aes_enc(raw, key, iv):
    # 复用豆瓣已有的 AES（有 Crypto 用 Crypto，没有就走纯 Python，256 位也支持）
    return _aes_cbc_encrypt(key, iv, _gh_pad(raw))


def _gh_aes_dec(raw, key, iv):
    plain = _aes_cbc_decrypt(key, iv, raw)
    n = plain[-1] if plain else 0
    if 1 <= n <= 16 and plain[-n:] == bytes([n]) * n:
        plain = plain[:-n]
    return plain


def _gh_rsa_dec(cipher_bytes):
    c = int.from_bytes(cipher_bytes, "big")
    m = pow(c, GH_RSA_D, GH_RSA_N)
    raw = m.to_bytes(GH_RSA_BYTES, "big")
    idx = raw.find(b"\x00", 2)
    if idx < 0:
        idx = 2
    return raw[idx + 1:]


def _gh_auth_header(ts):
    plain = "0.1.0-%s-3-1.0.0-win32" % ts
    inner = base64.b64encode(plain.encode()).decode()
    ct = _gh_aes_enc(inner.encode(), GH_AUTH_KEY.encode(), GH_AUTH_IV.encode())
    return base64.b64encode(ct).decode()


def _gh_http(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def _gh_api(path, params=None):
    ts = str(int(time.time() * 1000))
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-version": GH_X_VERSION,
        "appid": GH_APP_ID,
        "system": "3",
        "requrl": GH_HOST,
        "ts": ts,
        "authentication": _gh_auth_header(ts),
        "User-Agent": GH_UA,
    }
    qs = urlencode(params or {})
    url = GH_HOST + path + (("?" + qs) if qs else "")
    try:
        text = _gh_http(url, headers)
    except Exception:
        return {}
    text = (text or "").strip()
    if not text:
        return {}
    if text[0] == "{":
        try:
            obj = json.loads(text)
        except Exception:
            return {}
    elif "." in text:
        p = text.index(".")
        try:
            aes_key = _gh_rsa_dec(base64.b64decode(text[:p]))
            body = base64.b64decode(text[p + 1:])
            plain = _gh_aes_dec(body, aes_key, aes_key[::-1])
            obj = json.loads(plain.decode("utf-8", "ignore").strip())
        except Exception:
            return {}
    else:
        return {}
    if isinstance(obj, dict) and obj.get("code") == 20000:
        return obj.get("data", obj)
    return obj if isinstance(obj, (dict, list)) else {}


def _gh_clean(s):
    return re.sub(r"[$#]", " ", str(s or "")).strip()


def _gh_search(key, page=1):
    key = str(key or "").strip()
    if not key:
        return []
    data = _gh_api("/pc/video/search", {"key": key, "page": str(page), "limit": "24"})
    items = data.get("items") if isinstance(data, dict) else []
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        vid = str(it.get("id", "") or "").strip()
        name = _gh_clean(it.get("name"))
        if not vid or not name:
            continue
        _k = re.sub(r"[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]+", "", str(key)).lower()
        _n = re.sub(r"[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]+", "", name).lower()
        if _k and _n and not (_k in _n or _n in _k):
            continue
        out.append({
            "vod_id": "gh:" + vid,
            "vod_name": name,
            "vod_pic": it.get("pic") or "",
            "vod_remarks": ("共和动漫 · " + _gh_clean(it.get("continu"))) if _gh_clean(it.get("continu")) else "共和动漫",
            "vod_year": str(it.get("year") or ""),
            "type_name": "动漫",
        })
    return out


def _gh_card(it):
    vid = str(it.get("id", "") or "").strip()
    name = _gh_clean(it.get("name"))
    if not vid or not name:
        return None
    return {
        "vod_id": "gh:" + vid,
        "vod_name": name,
        "vod_pic": it.get("pic") or "",
        "vod_remarks": ("共和动漫 · " + _gh_clean(it.get("continu"))) if _gh_clean(it.get("continu")) else "共和动漫",
        "vod_year": str(it.get("year") or ""),
        "type_name": "动漫",
    }


def _gh_list(page=1, limit=24):
    """/pc/video/list：全站 7000+ 部，limit 上限 24，按页翻"""
    try:
        page = max(1, int(page or 1))
    except Exception:
        page = 1
    data = _gh_api("/pc/video/list", {"page": str(page), "limit": str(limit)})
    items = data.get("items") if isinstance(data, dict) else []
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        c = _gh_card(it)
        if c:
            out.append(c)
    total = 0
    try:
        total = int(data.get("total") or 0)
    except Exception:
        total = 0
    return out, total


def _gh_detail(vid):
    vid = str(vid or "").strip()
    if not vid:
        return {}
    data = _gh_api("/pc/video/detail", {"id": vid})
    if not isinstance(data, dict) or not data:
        return {}
    vod = {
        "vod_id": "gh:" + vid,
        "vod_name": _gh_clean(data.get("name")),
        "vod_pic": data.get("pic") or "",
        "vod_year": str(data.get("year") or ""),
        "vod_area": str(data.get("area") or ""),
        "vod_actor": _gh_clean(data.get("actor")),
        "vod_director": _gh_clean(data.get("director")),
        "vod_content": _gh_clean(data.get("content")),
        "vod_remarks": _gh_clean(data.get("continu")),
        "type_name": "动漫",
    }
    froms, urls = [], []
    for part in data.get("parts") or []:
        if not isinstance(part, dict):
            continue
        play = part.get("play") or ""
        eps = part.get("part") or []
        if not play or not eps:
            continue
        label = _gh_clean(part.get("play_zh") or play) or "共和动漫"
        items = []
        for ep in eps:
            ep = str(ep).strip()
            if not ep:
                continue
            token = "gh:" + _gh_b64e({"id": vid, "play": play, "part": ep, "name": vod["vod_name"]})
            items.append("%s$%s" % (_gh_clean(ep), token))
        if items:
            froms.append(label)
            urls.append("#".join(items))
    vod["vod_play_from"] = "$$$".join(froms)
    vod["vod_play_url"] = "$$$".join(urls)
    return vod


def _gh_encrypt_md5_id(md5_id):
    prefix = "%04d" % random.randint(0, 9999)
    scrambled = md5_id.lower()[::-1]
    guard = _gh_md5("%s:%s:%s:%s" % (prefix, scrambled, GH_MD5_KEY, GH_MD5_IV))[:2]
    wrapped = scrambled[:16] + guard + scrambled[16:]
    plain = prefix + "-" + wrapped
    ct = _gh_aes_enc(plain.encode(), GH_MD5_KEY.encode(), GH_MD5_IV.encode())
    return base64.b64encode(ct).decode()


def _gh_gen_auth_param(path, expire, key):
    now = int(time.time())
    exp = now + expire
    rnd = "".join(random.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(16))
    sign = _gh_md5("%s-%d-%s-0-%s" % (path, exp, rnd, key))
    return "sign=%d-%s-0-%s" % (exp, rnd, sign)


def _gh_client_header(path, md5_param, auth_param, key, binds=None, expire=None):
    nonce = "".join(random.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(20))
    seed = [path, md5_param, auth_param]
    exp = None
    if expire:
        exp = int(time.time()) + expire
        seed.append(str(exp))
    seed += (binds or [])
    seed.append(nonce)
    seed.append(key)
    h = _gh_md5("|".join(seed))
    if exp:
        return "v1:%d:%s:%s" % (exp, nonce, h)
    return "v1:%s:%s" % (nonce, h)


def _gh_decrypt_url_field(value):
    if not value:
        return ""
    try:
        raw = base64.b64decode(value)
        return _gh_aes_dec(raw, GH_MD5_IV.encode(), GH_MD5_KEY.encode()).decode("utf-8", "ignore")
    except Exception:
        return ""


def _gh_rewrite_url(url):
    url = str(url or "")
    url = url.replace("play.ddmm.hzhcbkj.cn", "m3bkbfdm.hzhcbkj.cn")
    url = url.replace("new.ddmm.hzhcbkj.cn", "m3bkbfdm.hzhcbkj.cn")
    url = url.replace("bdmov.a.yximgs.com", "v4-kling.kechuangai.com")
    if "hwmov6.a.yximgs.com" in url:
        url = url.replace("hwmov6.a.yximgs.com", "v4-kling.kechuangai.com")
    if re.search(r"v[123]-ad\.video\.yximgs\.com", url):
        url = re.sub(r"v[123]-ad\.video\.yximgs\.com",
                     random.choice(["v1-ad.video.yximgs.com", "alimov2.a.yximgs.com",
                                    "v4-kling.kechuangai.com", "h2.static.yximgs.com"]), url)
    if "sns-video-default.xhscdn.com" in url:
        url = url.replace("sns-video-default.xhscdn.com",
                          random.choice(["sns-video-bd.xhscdn.com", "sns-video-hw.xhscdn.com",
                                         "sns-video-hs.xhscdn.com"]))
    return url


def _gh_resolve_wrap(source):
    md5_id = source[4:] if source.startswith("new-") else source
    if not re.match(r"^[a-fA-F0-9]{32}$", md5_id):
        return []
    md5_param = _gh_encrypt_md5_id(md5_id)
    path = "/"
    auth_param = _gh_gen_auth_param(path, GH_PLAY_EXPIRE, GH_PLAY_AUTH_KEY)
    h_auth = _gh_client_header(path, md5_param, auth_param, GH_PLAY_HEADER_KEY, [], GH_PLAY_EXPIRE)
    h_proof = _gh_client_header(path, md5_param, auth_param, GH_PLAY_EXTRA_KEY, [h_auth])
    h_check = _gh_client_header(path, md5_param, auth_param, GH_PLAY_CHECK_KEY, [h_auth, h_proof])
    url = GH_PLAY_HOST + "/?md5=" + quote(md5_param, safe="") + "&" + auth_param
    headers = {
        "Accept": "*/*",
        "Connection": "keep-alive",
        "User-Agent": GH_UA,
        "X-Goepp-Client-Auth": h_auth,
        "X-Goepp-Client-Proof": h_proof,
        "X-Goepp-Client-Probe": GH_PLAY_PROBE_KEY,
        "X-Goepp-Client-Check": h_check,
    }
    try:
        obj = json.loads(_gh_http(url, headers))
    except Exception:
        return []
    if obj.get("code") != 0:
        return []
    got = []
    for item in (obj.get("data") or {}).get("playAddr") or []:
        if not isinstance(item, dict):
            continue
        addr = _gh_decrypt_url_field(item.get("addr", ""))
        domain = _gh_decrypt_url_field(item.get("m3u8FileDomain", ""))
        play_url = (domain or "") + (addr or "")
        if not play_url.startswith("http"):
            continue
        if domain and "anixx.r2" in domain:
            play_url = "https://sns-music.xhscdn.com/104002e031m0qe7o84s0m6saf3o"
        else:
            play_url = _gh_rewrite_url(play_url)
        got.append((_gh_clean(item.get("desc") or item.get("title") or "") or "默认", play_url))
    return got


def _gh_fix_scheme(u):
    """共和的点播 CDN 只吃 http，https 会 503；这里强制降回 http。"""
    u = str(u or "").strip()
    if u.startswith("https://") and ("hzhcbkj.cn" in u or "yximgs.com" in u or "cenmo.fun" in u):
        u = "http://" + u[8:]
    return u


def _gh_part_guesses(part):
    base = str(part or "").strip()
    out = []
    if base:
        out.append(base)
    n = re.search(r'\d+', base)
    if n:
        k = int(n.group())
        for v in ("%d" % k, "%02d" % k, "第%02d集" % k, "第%d集" % k, "第%02d" % k, "第%d" % k):
            if v not in out:
                out.append(v)
    return out[:5]


def _gh_play_once(payload, part):
    data = _gh_api("/pc/video/play", {
        "id": str(payload.get("id", "")),
        "play": str(payload.get("play", "")),
        "part": str(part),
    })
    items = data.get("list") if isinstance(data, dict) else data
    if not isinstance(items, list):
        items = []
    names, urls = [], []
    for it in items:
        if not isinstance(it, dict):
            continue
        name = _gh_clean(it.get("res") or "")
        source = str(it.get("url") or "").strip()
        if not source:
            continue
        if source.startswith("http"):
            names.append(name or "默认")
            urls.append(_gh_fix_scheme(source))
        elif "wrap_md5_id" in str(it.get("parse") or "") or source.startswith("new-"):
            for nm, u in _gh_resolve_wrap(source):
                names.append(_gh_clean((name + " " + nm).strip()) or "默认")
                urls.append(_gh_fix_scheme(u))
    return names, urls


_GH_PX = {"port": 0, "srv": None, "lock": threading.Lock()}


def _gh_px_b64(u):
    return base64.urlsafe_b64encode(str(u).encode("utf-8")).decode("ascii").rstrip("=")


def _gh_px_unb64(t):
    t = str(t or "") + "=" * (-len(t) % 4)
    return base64.urlsafe_b64decode(t.encode("ascii")).decode("utf-8")


def _gh_host_hdr(u):
    """按 CDN 归属给请求头：小红书系要 xhs 的 Referer，共和自家 CDN 要站点 Referer。"""
    h = {"User-Agent": GH_UA, "Accept": "*/*"}
    s = str(u or "")
    if "xhscdn.com" in s or "xiaohongshu" in s or "xhscdn.net" in s:
        h["Referer"] = "https://www.xiaohongshu.com/"
    elif "hzhcbkj.cn" in s or "cenmo.fun" in s or "yximgs.com" in s:
        h["Referer"] = GH_HOST + "/"
    return h


def _gh_px_fetch(u, timeout=12, headers=None):
    h = _gh_host_hdr(u)
    if headers:
        h.update(headers)
    req = urllib.request.Request(u, headers=h)
    # 必须绕开系统代理（壳/软路由常带 http_proxy，会把请求塞进代理回 502），
    # 且部分 CDN 证书链在本机校验不过（真机正常），这里统一不校验证书。
    try:
        import ssl as _ssl
        ctx = _ssl._create_unverified_context()
    except Exception:
        ctx = None
    try:
        op = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ctx) if ctx else urllib.request.HTTPSHandler())
        return op.open(req, timeout=timeout)
    except Exception:
        return urllib.request.urlopen(req, timeout=timeout)


def _gh_px_start():
    """起一个 127.0.0.1 上的小代理：把 http 的 m3u8 和伪装成 .pdf 的分片
    在本地转成干净的 HLS 再喂给播放器（安卓只放行 127.0.0.1 的明文）。"""
    with _GH_PX["lock"]:
        if _GH_PX["srv"] is not None:
            return _GH_PX["port"]
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class _H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code, body=b"", ctype="application/octet-stream", extra=None):
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Access-Control-Allow-Origin", "*")
                    for k, v in (extra or {}).items():
                        self.send_header(k, v)
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(body)
                except Exception:
                    pass

            def do_HEAD(self):
                self.do_GET()

            def do_GET(self):
                try:
                    path = self.path.split("?")[0]
                    if path.startswith("/p/"):
                        src = _gh_px_unb64(path[3:].replace(".m3u8", ""))
                    elif path.startswith("/s/"):
                        src = _gh_px_unb64(path[3:])
                    else:
                        return self._send(404)
                except Exception:
                    return self._send(400)
                hdr = {}
                _rg = self.headers.get("Range")
                if _rg:
                    hdr["Range"] = _rg
                try:
                    r = _gh_px_fetch(src, timeout=20, headers=hdr)
                except Exception:
                    return self._send(502)
                try:
                    ctype = str(r.headers.get("Content-Type") or "")
                except Exception:
                    ctype = ""
                _is_m3u8 = ("mpegurl" in ctype.lower()) or src.lower().split("?")[0].endswith(".m3u8")
                if not _is_m3u8:
                    # mp4 / ts：原样透传（含 206 Range），播放器拖动才不卡
                    try:
                        code = r.getcode() or 200
                    except Exception:
                        code = 200
                    try:
                        self.send_response(code)
                        for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                            v = r.headers.get(k)
                            if v:
                                self.send_header(k, v)
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        if self.command != "HEAD":
                            while True:
                                chunk = r.read(256 * 1024)
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                    except Exception:
                        pass
                    finally:
                        try:
                            r.close()
                        except Exception:
                            pass
                    return
                try:
                    body = r.read()
                except Exception:
                    return self._send(502)
                text = body.decode("utf-8", "ignore")
                out = []
                for ln in text.splitlines():
                    t = ln.strip()
                    if not t:
                        out.append(ln)
                        continue
                    if t.startswith("#"):
                        m = re.search(r'URI="([^"]+)"', t)
                        if m:
                            u = m.group(1)
                            if u.startswith("http"):
                                t = t.replace(u, "/s/" + _gh_px_b64(u))
                        out.append(t)
                        continue
                    if t.startswith("http"):
                        out.append("/s/" + _gh_px_b64(t))
                    else:
                        out.append(t)
                return self._send(200, "\n".join(out).encode("utf-8"),
                                  "application/vnd.apple.mpegurl")

        for port in range(39990, 40090):
            try:
                srv = ThreadingHTTPServer(("127.0.0.1", port), _H)
                srv.daemon_threads = True
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                _GH_PX["srv"] = srv
                _GH_PX["port"] = port
                return port
            except Exception:
                continue
        return 0


def _gh_px_url(u):
    try:
        port = _gh_px_start()
        if not port:
            return ""
        return "http://127.0.0.1:%d/p/%s.m3u8" % (port, _gh_px_b64(u))
    except Exception:
        return ""


def _gh_unused(u, timeout=2.0):
    try:
        r = _gh_px_fetch(u, timeout=timeout)
        try:
            r.read(64)
        except Exception:
            pass
        try:
            r.close()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _gh_alive(u, timeout=2.5):
    try:
        r = _gh_px_fetch(u, timeout=timeout)
        try:
            r.read(64)
        except Exception:
            pass
        try:
            r.close()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _gh_try_head(u, timeout=3.0):
    """直接问一下地址通不通：通了就别绕本地代理（壳里代理最容易出幺蛾子）。"""
    h = _gh_host_hdr(u)
    h["Range"] = "bytes=0-1023"
    try:
        r = _gh_px_fetch(u, timeout=timeout, headers={"Range": "bytes=0-1023"})
        try:
            code = r.getcode() or 200
        except Exception:
            code = 200
        try:
            r.read(64)
        except Exception:
            pass
        try:
            r.close()
        except Exception:
            pass
        return code in (200, 206)
    except Exception:
        return False


def _gh_pack(names, urls):
    """playerContent 的 url 必须给「字符串」。

    优先直链：壳直接拉 CDN，不依赖手机上的 127.0.0.1 代理（那条路最容易挂）。
    直链探不通（403/证书/防盗链）才退回本地代理，代理也不通就还回直链让壳自己试。
    """
    urls = [str(u) for u in urls if str(u).startswith("http")]
    if not urls:
        return {"parse": 0, "jx": 0, "url": "", "msg": "共和这条线路没出流"}
    u = urls[0]
    if _gh_try_head(u):
        return {"parse": 0, "jx": 0, "url": u, "header": _gh_host_hdr(u)}
    px = _gh_px_url(u)
    if px and _gh_alive(px):
        return {"parse": 0, "jx": 0, "url": px, "header": {"User-Agent": GH_UA}}
    return {"parse": 0, "jx": 0, "url": u, "header": _gh_host_hdr(u)}


def _gh_play(value):
    token = str(value or "")
    if token.startswith("gh:"):
        token = token[3:]
    try:
        payload = _gh_b64d(token)
    except Exception:
        return {"parse": 0, "jx": 0, "url": ""}
    first_names, first_urls = _gh_play_once(payload, payload.get("part", ""))
    if first_urls:
        return _gh_pack(first_names, first_urls)
    for part in _gh_part_guesses(payload.get("part", ""))[:2]:
        try:
            nm, us = _gh_play_once(payload, part)
        except Exception:
            nm, us = [], []
        if us:
            return _gh_pack(nm, us)
    return {"parse": 0, "jx": 0, "url": "", "msg": "共和这条线路没出流，换一条试试"}


# ---------------- 弹幕（第三方库，跟源里同一套 dm3 接口） ----------------
_GH_DM_C = {}


def _gh_dm3_base():
    for q in ('/sdcard/py/dm3_base.txt', '/storage/emulated/0/py/dm3_base.txt'):
        try:
            if os.path.exists(q):
                t = open(q, encoding='utf-8', errors='ignore').read().strip()
                if t.startswith('http'):
                    return t.rstrip('/')
        except Exception:
            continue
    return 'https://dm.66608880.xyz/87654321'


def _gh_key(s):
    return re.sub(r'[\s·:：\-—_、,，.。!！?？《》<>\[\]()（）]+', '', str(s or '')).lower()


def _gh_epno(s):
    m = re.search(r'\d+', str(s or ''))
    return int(m.group()) if m else 0


def _gh_dm3_series(name):
    key = _gh_key(name)
    hit = _GH_DM_C.get(key)
    if hit and time.time() - hit.get('ts', 0) < 1800:
        return hit
    base = _gh_dm3_base()
    try:
        req = urllib.request.Request(
            base + '/api/v2/search/episodes?anime=' + quote(str(name)),
            headers={'User-Agent': GH_UA, 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=3) as r:
            js = json.loads(r.read().decode('utf-8', 'ignore'))
    except Exception:
        _GH_DM_C[key] = {'ts': time.time(), 'base': '', 'by': {}}
        return {}
    animes = js.get('animes') or []
    best = None
    for a in animes:
        tn = _gh_key(a.get('animeTitle'))
        sc = 3 if (key and tn == key) else (2 if key and (key in tn or tn in key) else 0)
        if best is None or sc > best[0]:
            best = (sc, a)
    if not best or best[0] <= 0:
        return {}
    by_ep, by_tag = {}, {}
    for e in (best[1].get('episodes') or []):
        eid = e.get('episodeId')
        if not eid:
            continue
        n = _gh_epno(e.get('episodeTitle'))
        by_ep.setdefault(n, eid)
        m = re.search(r'【([^】]+)】', str(e.get('episodeTitle') or ''))
        if m:
            by_tag.setdefault(m.group(1).strip().lower(), {}).setdefault(n, eid)
    d = {'by': by_ep, 'tags': by_tag, 'base': base, 'ts': time.time()}
    _GH_DM_C[key] = d
    return d


def _gh_static_base():
    for q in ('/sdcard/py/dmk_base.txt', '/storage/emulated/0/py/dmk_base.txt'):
        try:
            if os.path.exists(q):
                t = open(q, encoding='utf-8', errors='ignore').read().strip()
                if t.startswith('http'):
                    return t.rstrip('/')
        except Exception:
            continue
    return ('https://gh-proxy.com/https://raw.githubusercontent.com/'
            'gaijinxiang/danmaku-lib/main/dmk')


def _gh_static_ok(u):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': GH_UA}, method='HEAD')
        with urllib.request.urlopen(req, timeout=3) as r:
            n = int(r.headers.get('Content-Length') or 0)
            return r.status != 404 and (n > 1000 or n == 0)
    except Exception:
        return False


def _gh_dm_url(name, ep):
    if not name:
        return ''
    n = max(1, int(ep or 1))
    base_st = _gh_static_base()
    crc = zlib.crc32(str(name).encode('utf-8')) & 0xffffffff
    for tag in ('x', 'youku', 'qq', 'iqiyi', 'imgo'):
        u = '%s/dm3_%s_%08x_%d.xml' % (base_st, tag, crc, n)
        if _gh_static_ok(u):
            return u
    u = '%s/iq_%08x_%d.xml' % (base_st, crc, n)
    if _gh_static_ok(u):
        return u
    d = _gh_dm3_series(name)
    if not d:
        return ''
    eid = d['by'].get(n) or d['by'].get(1)
    if not eid:
        return ''
    return '%s/api/v2/comment/%s?withRelated=true&format=xml' % (d['base'], eid)


_GH_DM_URL_C = {}


def _gh_dm_cached(name, ep):
    """只读缓存：命中就秒回，没命中立刻返回空，让后台线程补齐，绝不拖慢开播。"""
    k = (_gh_key(name), int(ep or 1))
    v = _GH_DM_URL_C.get(k)
    if not v:
        return ''
    if time.time() - v[0] > 1800:
        _GH_DM_URL_C.pop(k, None)
        return ''
    return v[1]


def _gh_dm_warm(name, ep):
    try:
        u = _gh_dm_url(name, ep)
        _GH_DM_URL_C[(_gh_key(name), int(ep or 1))] = (time.time(), u or '')
    except Exception:
        pass


def _gh_dm_push(u):
    """老壳不读 playerContent.danmaku，用壳自己的本地接口补推一次（同小蜜蜂的做法）。
    只投递不等待，失败就算了，绝不拖慢播放。"""
    def _run():
        try:
            q = ('http://127.0.0.1:9978/action?do=refresh&type=danmaku&path='
                 + quote(u, safe=''))
            urllib.request.urlopen(urllib.request.Request(
                q, headers={'User-Agent': 'okhttp/3.12.0'}), timeout=1).read()
        except Exception:
            pass
    try:
        threading.Thread(target=_run, daemon=True).start()
    except Exception:
        pass


try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object


class Spider(BaseSpider):
    def init(self, cfg):
        return None

    def homeContent(self, filter):
        try:
            if not _sources_on():
                return {"class": []}
            return {"class": [{"type_id": "1", "type_name": "全部动漫"},
                              {"type_id": "2", "type_name": "最新更新"}]}
        except Exception:
            return {"class": []}

    def categoryContent(self, tid, pg, filter, extend):
        # /pc/video/list 是全站列表（7000+ 部，每页最多 24），现在用它填分类页
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        if not _sources_on():
            return {"list": [], "page": page, "pagecount": 0, "limit": 24, "total": 0}
        try:
            lst, total = _gh_list(page, 24)
        except Exception:
            lst, total = [], 0
        pc = (total + 23) // 24 if total else (page if lst else 0)
        return {"list": lst, "page": page, "pagecount": pc, "limit": 24, "total": total}

    def homeVideoContent(self):
        if not _sources_on():
            return {"list": []}
        try:
            lst, _t = _gh_list(1, 24)
            return {"list": lst}
        except Exception:
            return {"list": []}

    def getName(self):
        return "共和动漫"

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def searchContent(self, key, quick, pg="1"):
        if not _sources_on():
            return {"list": []}
        try:
            return {"list": _gh_search(key, int(pg or 1))}
        except Exception:
            return {"list": []}

    def detailContent(self, ids):
        if not _sources_on():
            return {"list": []}
        vid = str(ids[0] or "")
        if vid.startswith("gh:"):
            vid = vid[3:]
        try:
            v = _gh_detail(vid)
        except Exception:
            v = {}
        return {"list": [v]} if v else {"list": []}

    def playerContent(self, flag, id, vipFlags):
        if not _sources_on():
            return {"parse": 0, "jx": 0, "url": "", "msg": "源已关闭"}
        try:
            res = _gh_play(id)
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "", "msg": str(e)}
        try:
            token = str(id or '')
            if token.startswith('gh:'):
                token = token[3:]
            payload = _gh_b64d(token)
            nm = str(payload.get('name') or '')
            ep = _gh_epno(payload.get('part') or flag) or 1
            u = _gh_dm_cached(nm, ep)
            if not u:
                try:
                    threading.Thread(target=_gh_dm_warm, args=(nm, ep), daemon=True).start()
                except Exception:
                    pass
            if u and res.get('url'):
                res['danmaku'] = [{'name': '共和·第三方弹幕', 'url': u}]
                res['danmu'] = u
                res['danmaku_url'] = u
                _gh_dm_push(u)
        except Exception:
            pass
        return res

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
