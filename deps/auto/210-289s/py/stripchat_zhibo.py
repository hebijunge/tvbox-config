import base64
import gzip
import json
import math
import re
import threading
import time
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor

BRAND_NAME = "蝴蝶影视"
BRAND_ACTOR = "🦋 TG群: @tvshare23"
BRAND_DIRECTOR = "🦋 蝴蝶影视"
TG_GROUP = "https://t.me/tvshare23"
SYNOPSIS_GROUP = "🦋 蝴蝶影视官方交流群：@tvshare23"
DIVIDER_THIN = "────────────────────"
DIVIDER_THICK = "━━━━━━━━━━━━━━"
MARKER = "〔影片简介〕"
LINE_NAME = "🦋 蝴蝶专线"
NODE_LINE = "当前节点：https://stripchat.com"

HOST = "https://stripchat.com"
MAVRT = "https://go.mavrtracktor.com/api/models"
API_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
HLS_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:146.0) Gecko/20100101 Firefox/146.0"
TIMEOUT = 20
PAGE_SIZE = 60
SEARCH_TAGS = ["girls", "couples", "men", "trans"]

CLASSES = [
    {"type_id": "girls/chinese", "type_name": "🇨🇳中国女孩"},
    {"type_id": "girls/japanese", "type_name": "🇯🇵日本女孩"},
    {"type_id": "girls/korean", "type_name": "🇰🇷韩国女孩"},
    {"type_id": "girls/vietnamese", "type_name": "🇻🇳越南女孩"},
    {"type_id": "girls/ukrainian", "type_name": "🇺🇦乌克兰女孩"},
    {"type_id": "girls/russian", "type_name": "🇷🇺俄罗斯女孩"},
    {"type_id": "girls/american", "type_name": "🇺🇸美国女孩"},
    {"type_id": "girls/colombian", "type_name": "🇨🇴哥伦比亚女孩"},
    {"type_id": "girls/german", "type_name": "🇩🇪德国女孩"},
    {"type_id": "girls/french", "type_name": "🇫🇷法国女孩"},
    {"type_id": "girls/uk-models", "type_name": "🇬🇧英国女孩"},
    {"type_id": "girls/canadian", "type_name": "🇨🇦加拿大女孩"},
    {"type_id": "girls/mexican", "type_name": "🇲🇽墨西哥女孩"},
    {"type_id": "girls/indian", "type_name": "🇮🇳印度女孩"},
    {"type_id": "girls/venezuelan", "type_name": "🇻🇪委内瑞拉女孩"},
    {"type_id": "girls/romanian", "type_name": "🇷🇴罗马尼亚女孩"},
    {"type_id": "girls/african", "type_name": "🌍非洲女孩"},
    {"type_id": "girls/spanish-speaking", "type_name": "🇪🇸西班牙女孩"},
    {"type_id": "girls/arab", "type_name": "🇸🇦阿拉伯女孩"},
    {"type_id": "girls/kenyan", "type_name": "🇰🇪肯尼亚女孩"},
    {"type_id": "girls/south-african", "type_name": "🇿🇦南非女孩"},
    {"type_id": "girls/brazilian", "type_name": "🇧🇷巴西女孩"},
    {"type_id": "girls/thai", "type_name": "🇹🇭泰国女孩"},
    {"type_id": "girls/italian", "type_name": "🇮🇹意大利女孩"},
    {"type_id": "girls/teens", "type_name": "少女18+"},
    {"type_id": "girls/young", "type_name": "鲜嫩青年22+"},
    {"type_id": "girls/milfs", "type_name": "熟女"},
    {"type_id": "girls/mature", "type_name": "成熟"},
    {"type_id": "girls/grannies", "type_name": "老奶奶"},
    {"type_id": "girls/white", "type_name": "白人"},
    {"type_id": "girls/asian", "type_name": "亚洲人"},
    {"type_id": "girls/latin", "type_name": "拉丁人"},
    {"type_id": "girls/ebony", "type_name": "黑珍珠"},
    {"type_id": "girls/new", "type_name": "最新女主播"},
    {"type_id": "girls", "type_name": "全部女主播"},
    {"type_id": "couples/chinese", "type_name": "中国情侣"},
    {"type_id": "couples/popular", "type_name": "热门情侣"},
    {"type_id": "couples/new", "type_name": "最新情侣"},
    {"type_id": "couples", "type_name": "全部情侣"},
    {"type_id": "men/popular", "type_name": "最受欢迎"},
    {"type_id": "men/gay-couples", "type_name": "男同伴侣"},
    {"type_id": "men/gays", "type_name": "男同聊天"},
    {"type_id": "men/straight", "type_name": "直男"},
    {"type_id": "men", "type_name": "全部男主播"},
    {"type_id": "trans/popular", "type_name": "热门跨性别"},
    {"type_id": "trans/new", "type_name": "最新跨性别"},
    {"type_id": "trans", "type_name": "全部跨性别"},
]
CLASS_NAME = {c["type_id"]: c["type_name"] for c in CLASSES}


def build_summary(actors, director, *info_lines):
    parts = []
    if actors:
        parts.append("主演：" + actors)
    if director:
        parts.append("导演：" + director)
    parts.extend([x for x in info_lines if x])
    return DIVIDER_THIN.join(parts)


def build_summary_with_desc(summary, desc):
    return summary + "\n\n" + DIVIDER_THICK + "\n" + MARKER + "\n" + desc


def _headers(hls=False, refer=None):
    if hls:
        return {
            "User-Agent": HLS_UA,
            "Referer": refer or HOST + "/",
            "Origin": HOST,
            "Accept-Language": "en,zh-CN;q=0.9,zh;q=0.8",
            "Accept-Encoding": "gzip",
            "Connection": "close",
        }
    return {
        "User-Agent": API_UA,
        "Referer": refer or HOST + "/",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip",
        "Connection": "close",
    }


def _decode_body(raw, resp_headers=None):
    if not raw:
        return ""
    enc = ""
    if resp_headers is not None:
        try:
            enc = (resp_headers.get("Content-Encoding") or "").lower()
        except Exception:
            enc = ""
    data = raw
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(raw)
        except Exception:
            try:
                data = zlib.decompressobj(31).decompress(raw)
            except Exception:
                data = raw
    return data.decode("utf-8", "ignore")


def _fetch(url, hls=False, timeout=TIMEOUT, tries=3, refer=None):
    salvage = ""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=_headers(hls=hls, refer=refer))
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                hdrs = resp.headers
            text = _decode_body(raw, hdrs)
            if text:
                return text
            raise IOError("empty body")
        except Exception as e:
            last = e
            try:
                partial = getattr(e, "partial", None)
                if partial:
                    t = partial.decode("utf-8", "ignore") if isinstance(partial, bytes) else ""
                    if "#EXTM3U" in t or t.strip().startswith("{"):
                        salvage = t
            except Exception:
                pass
            if i < tries - 1:
                time.sleep(1.5 * (i + 1))
    if salvage:
        return salvage
    raise last if last else IOError("fetch failed")


def _fetch_json(url, timeout=25):
    try:
        text = _fetch(url, timeout=timeout, tries=3)
        return json.loads(text) if text else {}
    except Exception:
        return {}


def _models_url(tag, limit, offset):
    t = urllib.parse.quote(str(tag or "girls"), safe="/")
    return (MAVRT + "?tag=" + t + "&forceClient=1&stripcashR=0&limit=" + str(limit)
            + "&usePreroll&webp=1&type=popular&timezone=Asia/Shanghai&offset=" + str(offset))


def _rooms(data):
    models = data.get("models") if isinstance(data, dict) else None
    rooms = []
    seen = set()
    for m in models or []:
        if not isinstance(m, dict):
            continue
        if str(m.get("status") or "") != "public":
            continue
        sid = str(m.get("id") or "").strip()
        username = str(m.get("username") or "").strip()
        if not sid or not sid.isdigit() or not username or sid in seen:
            continue
        seen.add(sid)
        pic = (m.get("snapshotUrl") or m.get("popularSnapshotUrl")
               or m.get("previewUrlThumbBig") or m.get("previewUrlThumbSmall") or "")
        rooms.append({
            "id": sid,
            "name": username,
            "pic": str(pic),
            "viewers": m.get("viewersCount") or 0,
            "hd": bool(m.get("broadcastHD")),
        })
    return rooms


def _b64(s):
    return base64.b64encode(str(s).encode("utf-8")).decode("ascii")


def _unb64(s):
    try:
        return base64.b64decode(str(s).encode("ascii")).decode("utf-8", "ignore")
    except Exception:
        return ""


def _room_token(room, catname):
    payload = {
        "id": room["id"],
        "name": room["name"],
        "pic": room.get("pic") or "",
        "viewers": room.get("viewers") or 0,
        "cat": catname or "",
        "hd": 1 if room.get("hd") else 0,
    }
    return _b64(json.dumps(payload, ensure_ascii=False))


def _vod_item(room, catname):
    try:
        viewers = int(room.get("viewers") or 0)
    except Exception:
        viewers = 0
    remarks = ("%d人观看" % viewers) if viewers else "直播中"
    if room.get("hd"):
        remarks = "HD · " + remarks
    return {
        "vod_id": _room_token(room, catname),
        "vod_name": room["name"],
        "vod_pic": room.get("pic") or "",
        "vod_remarks": remarks,
    }


def _play_token(sid, q):
    return _b64(json.dumps({"sid": str(sid), "q": str(q or "auto")}, ensure_ascii=False))


def _join_url(base_url, relative):
    if not relative or relative.startswith("http"):
        return relative
    base = base_url.rstrip("/")
    if relative.startswith("/"):
        return base[:base.find("/", 8)] + relative
    return base + "/" + relative


def _parse_variants(m3u8_text, base_url):
    lines = (m3u8_text or "").split("\n")
    variants = []
    for i, line in enumerate(lines):
        line = line.strip()
        if not line.startswith("#EXT-X-STREAM-INF:"):
            continue
        bw = re.search(r"BANDWIDTH=(\d+)", line, re.I)
        name = re.search(r'NAME="([^"]+)"', line, re.I)
        res = re.search(r"RESOLUTION=(\d+)x(\d+)", line, re.I)
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if not nxt or nxt.startswith("#"):
            continue
        nm = name.group(1) if name else ""
        if "blurred" in nm.lower():
            continue
        variants.append({
            "bandwidth": int(bw.group(1)) if bw else 0,
            "name": nm,
            "height": int(res.group(2)) if res else 0,
            "url": _join_url(base_url, nxt),
        })
    return variants


def _variant_score(v):
    h = v.get("height", 0) or 0
    if str(v.get("name", "")).strip().lower() in ("source", "orig", "original"):
        h = max(h, 2160)
    return h * 1000000000 + int(v.get("bandwidth", 0) or 0)


def _master_urls(sid):
    return [
        "https://edge-hls.doppiocdn.org/hls/%s/master/%s_auto.m3u8" % (sid, sid),
        "https://edge-hls.doppiocdn.com/hls/%s/master/%s_auto.m3u8" % (sid, sid),
        "https://edge-hls.growcdnssedge.com/hls/%s/master/%s_auto.m3u8" % (sid, sid),
    ]


def _grow_url(u):
    return re.sub(
        r"https?://media-hls\.doppiocdn\.(?:org|com|net)/",
        "https://media-hls.growcdnssedge.com/", str(u or ""))


def _playlist_ok(text):
    if not text or "#EXTM3U" not in text or "#EXTINF" not in text:
        return False
    if "#EXT-X-MOUFLON-ADVERT" in text or "/cpa/" in text:
        return False
    return True


def _is_playable(url):
    try:
        text = _fetch(url, hls=True, timeout=6, tries=1)
        return _playlist_ok(text)
    except Exception:
        return False


def _first_playable(cands):
    uniq = []
    seen = set()
    for c in cands or []:
        if c and c not in seen:
            seen.add(c)
            uniq.append(c)
    if not uniq:
        return ""
    if len(uniq) == 1:
        return uniq[0] if _is_playable(uniq[0]) else ""
    results = {}
    with ThreadPoolExecutor(max_workers=min(6, len(uniq))) as ex:
        futs = {}
        for c in uniq:
            futs[ex.submit(_is_playable, c)] = c
        for fut, c in futs.items():
            try:
                results[c] = bool(fut.result())
            except Exception:
                results[c] = False
    for c in uniq:
        if results.get(c):
            return c
    return ""


_VARIANTS_CACHE = {}
_RESOLVE_CACHE = {}
_CACHE_LOCK = threading.Lock()
VARIANTS_TTL = 90
RESOLVE_TTL = 60


def _collect_variants(sid):
    now = time.time()
    with _CACHE_LOCK:
        hit = _VARIANTS_CACHE.get(sid)
    if hit and now - hit[0] < VARIANTS_TTL:
        return hit[1]
    urls = _master_urls(sid)

    def _one(mu):
        try:
            text = _fetch(mu, hls=True, timeout=6, tries=2)
        except Exception:
            return []
        if not text or "#EXT-X-STREAM-INF" not in text:
            return []
        base = mu.rsplit("/", 1)[0] + "/"
        return _parse_variants(text, base)

    variants = []
    seen = set()
    with ThreadPoolExecutor(max_workers=3) as ex:
        for part in ex.map(_one, urls):
            for v in part:
                if v["url"] not in seen:
                    seen.add(v["url"])
                    variants.append(v)
    variants.sort(key=_variant_score, reverse=True)
    with _CACHE_LOCK:
        _VARIANTS_CACHE[sid] = (now, variants)
    return variants


def _tier_key(v):
    if v.get("height"):
        return "h%d" % v["height"]
    return "b%d" % (v.get("bandwidth") or 0)


def _build_tiers(variants):
    groups = {}
    for v in variants or []:
        if not v.get("url"):
            continue
        k = _tier_key(v)
        cur = groups.get(k)
        if cur is None or _variant_score(v) > _variant_score(cur):
            groups[k] = v
    reps = sorted(groups.values(), key=_variant_score, reverse=True)
    no_res = ["高清", "标清", "流畅", "省流"]
    rank = 0
    tiers = []
    for v in reps:
        nm = str(v.get("name") or "").strip()
        if nm.lower() in ("source", "orig", "original"):
            label = "原画"
        elif v.get("height"):
            label = "%dp" % v["height"]
        elif nm:
            label = nm
        else:
            label = no_res[rank] if rank < len(no_res) else "档位%d" % (rank + 1)
            rank += 1
        tiers.append({"key": _tier_key(v), "label": label, "url": v["url"]})
    return tiers


def resolve_hls(sid, q="auto"):
    sid = str(sid or "").strip()
    if not sid.isdigit():
        return ""
    ckey = (sid, str(q or "auto"))
    now = time.time()
    with _CACHE_LOCK:
        hit = _RESOLVE_CACHE.get(ckey)
    if hit and now - hit[0] < RESOLVE_TTL:
        return hit[1]
    variants = _collect_variants(sid)
    tiers = _build_tiers(variants)
    chosen = None
    if tiers:
        if q and q != "auto":
            for t in tiers:
                if t["key"] == q:
                    chosen = t
                    break
        if chosen is None:
            chosen = tiers[0]
    ordered = []
    if chosen:
        ordered.append(chosen["url"])
    for v in variants:
        if v["url"] not in ordered:
            ordered.append(v["url"])
    cands = []
    for u in ordered:
        g = _grow_url(u)
        if g != u:
            cands.append(g)
        cands.append(u)
    url = _first_playable(cands)
    if not url:
        shards = []
        for v in variants:
            m = re.search(r"b-hls-(\d+)", str(v.get("url", "")), re.I)
            if m and m.group(1) not in shards:
                shards.append(m.group(1))
        fall = []
        for shard in (shards or ["10", "11", "12", "24"])[:4]:
            for suf in ("", "_source", "_1080p", "_720p"):
                fall.append("https://media-hls.growcdnssedge.com/b-hls-%s/%s/%s%s.m3u8"
                            % (shard, sid, sid, suf))
        url = _first_playable(fall)
    if url:
        with _CACHE_LOCK:
            _RESOLVE_CACHE[ckey] = (now, url)
        return url
    return _master_urls(sid)[2]


class Spider:
    def init(self, extend=""):
        self.extend = extend or ""
        return True

    def getName(self):
        return "Stripchat直播"

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return True

    def homeContent(self, filter=False):
        return {"class": CLASSES, "filters": {}}

    def homeVideoContent(self):
        data = _fetch_json(_models_url("girls", PAGE_SIZE, 0))
        rooms = _rooms(data)
        return {"list": [_vod_item(r, CLASS_NAME["girls"]) for r in rooms]}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        data = _fetch_json(_models_url(tid, PAGE_SIZE, (page - 1) * PAGE_SIZE))
        rooms = _rooms(data)
        catname = CLASS_NAME.get(tid, "")
        total = data.get("total") if isinstance(data, dict) else None
        if isinstance(total, int) and total > 0:
            pagecount = int(math.ceil(total / float(PAGE_SIZE)))
            total_out = total
        else:
            pagecount = 999 if len(rooms) >= PAGE_SIZE else page
            total_out = 0
        return {
            "list": [_vod_item(r, catname) for r in rooms],
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total_out,
        }

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        raw = _unb64(ids[0])
        try:
            info = json.loads(raw) if raw else {}
        except Exception:
            info = {}
        sid = str(info.get("id") or "").strip()
        if not sid:
            return {"list": []}
        name = str(info.get("name") or sid)
        viewers = info.get("viewers") or 0
        catname = str(info.get("cat") or "")
        episodes = []
        try:
            tiers = _build_tiers(_collect_variants(sid))
        except Exception:
            tiers = []
        if len(tiers) >= 2:
            episodes.append("自动$" + _play_token(sid, "auto"))
            for t in tiers:
                episodes.append(t["label"] + "$" + _play_token(sid, t["key"]))
        else:
            episodes.append("直播$" + _play_token(sid, "auto"))
        desc_lines = [
            "直播间：" + name,
            "观看人数：" + str(viewers),
            NODE_LINE,
            TG_GROUP,
        ]
        vod = {
            "vod_id": ids[0],
            "vod_name": name,
            "vod_pic": str(info.get("pic") or ""),
            "type_name": catname,
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": BRAND_NAME + " | " + ("HD" if info.get("hd") else "直播"),
            "vod_actor": BRAND_ACTOR,
            "vod_director": BRAND_DIRECTOR,
            "vod_content": build_summary_with_desc(
                build_summary(BRAND_ACTOR, BRAND_DIRECTOR, NODE_LINE, SYNOPSIS_GROUP),
                "\n".join(desc_lines)),
            "vod_play_from": LINE_NAME,
            "vod_play_url": "#".join(episodes),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        kw = str(key or "").strip().lower()
        if not kw:
            return {"list": []}
        found = []
        seen = set()
        for tag in SEARCH_TAGS:
            data = _fetch_json(_models_url(tag, 200, 0))
            for r in _rooms(data):
                if kw in r["name"].lower() and r["id"] not in seen:
                    seen.add(r["id"])
                    found.append(_vod_item(r, CLASS_NAME.get(tag, "")))
        found = found[:60]
        return {"list": found, "page": 1, "pagecount": 1,
                "limit": len(found), "total": len(found)}

    def playerContent(self, flag, pid, vipFlags=None):
        sid = ""
        q = "auto"
        raw = _unb64(pid)
        try:
            info = json.loads(raw) if raw else {}
            sid = str(info.get("sid") or "")
            q = str(info.get("q") or "auto")
        except Exception:
            info = {}
        if not sid:
            sid = str(pid or "")
        url = resolve_hls(sid, q)
        return {"parse": 0, "url": url,
                "header": {"User-Agent": API_UA, "Referer": HOST + "/", "Origin": HOST}}

    def localProxy(self, param):
        return [501, "text/plain", "stripchat: no proxy needed"]


def _diag(msg):
    print("[Stripchat直播] " + str(msg), flush=True)


if __name__ == "__main__":
    assert len(CLASSES) == 47 and CLASS_NAME["girls/chinese"] == "🇨🇳中国女孩"
    assert _grow_url("https://media-hls.doppiocdn.com/b-hls-17/1/1_960p.m3u8") == \
        "https://media-hls.growcdnssedge.com/b-hls-17/1/1_960p.m3u8"
    assert _playlist_ok("#EXTM3U\n#EXTINF:2.0,\nhttps://x/1.mp4")
    assert not _playlist_ok("#EXTM3U\n#EXT-X-MOUFLON-ADVERT\n#EXTINF:2.0,\nhttps://x/cpa/v4/chunk_000.m4s")
    master = ("#EXTM3U\n"
              "#EXT-X-STREAM-INF:BANDWIDTH=100,RESOLUTION=544x960,NAME=\"960p\"\n"
              "https://media-hls.doppiocdn.com/b-hls-17/9/9_960p.m3u8\n"
              "#EXT-X-STREAM-INF:BANDWIDTH=50,RESOLUTION=136x240,NAME=\"240p_blurred\"\n"
              "https://media-hls.doppiocdn.com/b-hls-17/9/9_240p_blurred.m3u8\n")
    vs = _parse_variants(master, "https://edge-hls.doppiocdn.com/hls/9/master/")
    assert len(vs) == 1 and vs[0]["height"] == 960, vs
    tiers = _build_tiers([
        {"bandwidth": 100, "name": "960p", "height": 960, "url": "u1"},
        {"bandwidth": 200, "name": "960p", "height": 960, "url": "u2"},
        {"bandwidth": 50, "name": "480p", "height": 480, "url": "u3"},
    ])
    assert [t["key"] for t in tiers] == ["h960", "h480"] and tiers[0]["url"] == "u2", tiers
    fake = {"total": 500, "models": [
        {"id": 1, "username": "a", "status": "public", "viewersCount": 3,
         "snapshotUrl": "https://img.doppiocdn.com/thumbs/1/1", "broadcastHD": True},
        {"id": 1, "username": "a", "status": "public", "viewersCount": 3,
         "snapshotUrl": "https://img.doppiocdn.com/thumbs/1/1"},
        {"id": 2, "username": "b", "status": "private"},
    ]}
    rs = _rooms(fake)
    assert len(rs) == 1 and rs[0]["pic"].startswith("https://img.doppiocdn.com"), rs
    tok = _room_token(rs[0], "全部女主播")
    assert json.loads(_unb64(tok))["id"] == "1"
    pt = _play_token("74846550", "h960")
    assert json.loads(_unb64(pt)) == {"sid": "74846550", "q": "h960"}
    assert "tag=girls%2Fchinese" not in _models_url("girls/chinese", 60, 0)
    assert "tag=girls/chinese" in _models_url("girls/chinese", 60, 0)
    _orig_playable = _is_playable
    globals()["_is_playable"] = lambda u: str(u).endswith("good.m3u8")
    assert _first_playable(["https://x/bad.m3u8", "https://x/good.m3u8"]) == "https://x/good.m3u8"
    assert _first_playable(["https://x/bad.m3u8", "https://x/no.m3u8"]) == ""
    assert _first_playable([]) == ""
    globals()["_is_playable"] = _orig_playable
    _diag("selfcheck ok")
