#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""周度质量审计（CMS 主线，无第三方依赖）。

对 tvbox 内 CMS 源做 搜索→详情→取链→媒体实测，产出 state/quality_audit.json，
并按实测刷新 state/quality_pools.json 的 1080P / 720P / 推荐版（不足时保留旧成员，
由每日 dist_health_alert 负责下限告警）。CSP/DRPY 的画质实测需要真机/沙箱，不在本脚本内。
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                    "Chrome/120.0.0.0 Mobile Safari/537.36"}
MIN_POOL = 3


def load(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def dump(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def http(url, headers=None, timeout=15, data=None, method=None):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h, data=data, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), r.read()


def norm_api(a):
    return str(a or "").strip().rstrip("/")


# ---------------- 画质解析（H.264 SPS / MP4 moov） ----------------

def sps_res(data):
    def parse(sps):
        bits = []
        for b in sps:
            for i in range(7, -1, -1):
                bits.append((b >> i) & 1)
        pos = [0]

        def u(n):
            v = 0
            for _ in range(n):
                v = (v << 1) | bits[pos[0]]
                pos[0] += 1
            return v

        def ue():
            z = 0
            while pos[0] < len(bits) and bits[pos[0]] == 0:
                z += 1
                pos[0] += 1
            pos[0] += 1
            return (1 << z) - 1 + u(z) if z else 0

        def se():
            k = ue()
            return (k + 1) // 2 if k % 2 else -(k // 2)

        profile = u(8)
        u(8)
        u(8)
        ue()
        chroma = 1
        if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
            chroma = ue()
            if chroma == 3:
                u(1)
            ue()
            ue()
            u(1)
            if u(1):
                for i in range(8 if chroma != 3 else 12):
                    if u(1):
                        size = 16 if i < 6 else 64
                        for _ in range(size):
                            se()
        ue()
        poc = ue()
        if poc == 0:
            ue()
        elif poc == 1:
            u(1)
            se()
            se()
            for _ in range(ue()):
                se()
        ue()
        u(1)
        w_mbs = ue() + 1
        h_map = ue() + 1
        frame_only = u(1)
        if not frame_only:
            u(1)
        u(1)
        crop = [0, 0, 0, 0]
        if u(1):
            crop = [ue(), ue(), ue(), ue()]
        w = w_mbs * 16 - (crop[0] + crop[1]) * (1 if chroma in (0, 3) else 2)
        h = h_map * 16 * (2 - frame_only) - (crop[2] + crop[3]) * (2 if chroma == 1 else 1) * (2 - frame_only)
        return (w, h)

    for m in re.finditer(b"\x00\x00\x01", data):
        k = m.start()
        if k + 3 < len(data) and (data[k + 3] & 0x1F) == 7:
            e = data.find(b"\x00\x00\x01", k + 3)
            sps = data[k + 3:e if e > 0 else len(data)]
            if not sps:
                continue
            raw = sps[1:]
            out = bytearray()
            i = 0
            while i < len(raw):
                if i + 2 < len(raw) and raw[i] == 0 and raw[i + 1] == 0 and raw[i + 2] == 3:
                    out += raw[i:i + 2]
                    i += 3
                else:
                    out.append(raw[i])
                    i += 1
            try:
                w, h = parse(bytes(out))
                if 16 <= w <= 8192 and 16 <= h <= 8192:
                    return (w, h)
            except Exception:
                pass
    return None



def mp4_info(head, tail):
    b = head + tail

    def mvhd(buf):
        j = buf.find(b"mvhd")
        if j < 0:
            return None
        s = j - 4
        ver = buf[s + 8]
        if ver == 1:
            ts = struct.unpack(">I", buf[s + 20:s + 24])[0]
            dur = struct.unpack(">Q", buf[s + 24:s + 32])[0]
        else:
            ts = struct.unpack(">I", buf[s + 20:s + 24])[0]
            dur = struct.unpack(">I", buf[s + 24:s + 28])[0]
        return dur / ts if ts else None

    def tkhd(buf):
        j = buf.find(b"tkhd")
        if j < 0:
            return None
        s = j - 4
        w = struct.unpack(">I", buf[s + 84:s + 88])[0] >> 16
        h = struct.unpack(">I", buf[s + 88:s + 92])[0] >> 16
        if 0 < w < 10000 and 0 < h < 10000:
            return (w, h)
        return None

    return tkhd(head) or tkhd(tail), mvhd(head) or mvhd(tail)


def probe_quality(url, segments=3):
    out = {"url": url, "ok": False}
    if not url:
        out["error"] = "no_url"
        return out
    t0 = time.time()
    try:
        st, hd, body = http(url, timeout=20)
        out["ttfb_ms"] = int((time.time() - t0) * 1000)
        ctype = (hd.get("Content-Type") or "").lower()
        if "mpegurl" in ctype or url.split("?")[0].endswith(".m3u8") or body[:7] == b"#EXTM3U":
            txt = body.decode("utf-8", "replace")
            if "EXT-X-STREAM-INF" in txt:
                variants = []
                lines = txt.splitlines()
                for i, ln in enumerate(lines):
                    if ln.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines):
                        m = re.search(r"RESOLUTION=(\d+)x(\d+)", ln)
                        bw = re.search(r"BANDWIDTH=(\d+)", ln)
                        variants.append(((int(m.group(1)) * int(m.group(2))) if m else 0,
                                         int(bw.group(1)) if bw else 0, lines[i + 1].strip()))
                variants.sort(reverse=True)
                if variants:
                    url = urllib.parse.urljoin(url, variants[0][2])
            txt = body.decode("utf-8", "replace")
            if url != out["url"]:
                st, hd, body = http(url, timeout=20)
                txt = body.decode("utf-8", "replace")
            if "EXT-X-KEY" in txt and "METHOD=AES" in txt:
                out["encrypted"] = True
            durs = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", txt)]
            segs = [x.strip() for x in txt.splitlines() if x.strip() and not x.startswith("#")]
            total = got = 0
            dl = 0.0
            for idx, seg in enumerate(segs[:segments]):
                try:
                    t1 = time.time()
                    _, _, b2 = http(urllib.parse.urljoin(url, seg), timeout=20)
                    dl += max(0.001, time.time() - t1)
                    total += len(b2)
                    got += durs[idx] if idx < len(durs) else 0
                    if not out.get("res"):
                        r = sps_res(b2)
                        if r:
                            out["res"] = r
                except Exception:
                    pass
            if durs:
                out["duration_s"] = round(sum(durs), 1)
            if got:
                out["bitrate_kbps"] = round(total * 8 / got / 1000)
            if dl and total:
                out["dl_kbps"] = round(total * 8 / dl / 1000)
            out["ok"] = bool(segs)
        elif "mp4" in ctype or url.split("?")[0].endswith(".mp4"):
            try:
                _, h2, _ = http(url, headers={"Range": "bytes=0-0"}, timeout=15)
                m = re.search(r"/(\d+)", h2.get("Content-Range") or "")
                size = int(m.group(1)) if m else int(h2.get("Content-Length") or 0)
            except Exception:
                size = 0
            t1 = time.time()
            head = http(url, headers={"Range": "bytes=0-524287"}, timeout=20)[2]
            secs = max(0.001, time.time() - t1)
            tail = b""
            if size > 524287:
                try:
                    tail = http(url, headers={"Range": "bytes=-262143"}, timeout=20)[2]
                except Exception:
                    pass
            res, dur = mp4_info(head, tail)
            out["res"] = res
            if dur:
                out["duration_s"] = round(dur, 1)
            if size and dur:
                out["bitrate_kbps"] = round(size * 8 / dur / 1000)
            if secs:
                out["dl_kbps"] = round(len(head) * 8 / secs / 1000)
            out["ok"] = True
        else:
            out["error"] = "unsupported_ctype"
    except Exception as e:
        out["error"] = repr(e)[:120]
    return out


def clean_api(api):
    """剥掉 ac/at/wd 等动作参数，保留 from 等线路参数。"""
    parts = urllib.parse.urlsplit(str(api or ""))
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query)
          if k.lower() not in ("ac", "at", "wd", "ids", "pg")]
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(qs), ""))


def probe_cms(site, kw):
    api = clean_api(site.get("api"))
    r = {"key": site.get("key"), "name": site.get("name"), "api": api,
         "type": site.get("type")}
    try:
        base = api if api.endswith("/") else api + "/"
        sep = "&" if "?" in base else "?"
        _, _, body = http(base + sep + "ac=list&wd=" + urllib.parse.quote(kw), timeout=20)
        s = json.loads(body.decode("utf-8", "replace"))
        lst = s.get("list") or []
        r["hits"] = len(lst)
        if not lst:
            r["ok"] = False
            return r
        vid = lst[0].get("vod_id")
        _, _, body = http(base + sep + "ac=detail&ids=" + urllib.parse.quote(str(vid)), timeout=20)
        one = (json.loads(body.decode("utf-8", "replace")).get("list") or [{}])[0]
        pu = one.get("vod_play_url") or ""
        first = pu.split("$$$")[0].split("#")[0] if pu else ""
        url = first.split("$")[-1] if "$" in first else first
        r["detail"] = bool(pu)
        r["ok"] = r["detail"]
        if url:
            r["quality"] = probe_quality(url)
    except Exception as e:
        r["ok"] = False
        r["error"] = repr(e)[:120]
    return r


# ---------------- 池选取 ----------------

def tier_of(res):
    if not res or len(res) != 2:
        return None
    w, h = res
    if w > h and w >= 1900 and h >= 1000:
        return "1080p"
    if w > h and 1200 <= w <= 1400 and 680 <= h <= 820:
        return "720p"
    return None


def pick_pools(results, old_pools, audited_at):
    ok = [r for r in results if r.get("ok") and (r.get("quality") or {}).get("ok")]
    # 只收正片：时长 >= 10 分钟，排除预告/片段
    full = []
    seen = set()
    for r in ok:
        q = r.get("quality") or {}
        res = q.get("res")
        dur = q.get("duration_s") or 0
        if not res or dur < 600:
            continue
        u = (q.get("url") or "").split("?")[0]
        if u in seen:
            continue
        seen.add(u)
        full.append(r)

    def entry(r):
        q = r["quality"]
        return {"key": r.get("key"), "api": r.get("api"),
                "res": list(q["res"]), "bitrate_kbps": q.get("bitrate_kbps"),
                "dl_kbps": q.get("dl_kbps"), "duration_s": q.get("duration_s"),
                "evidence": "audited " + audited_at}

    def top(tier, n):
        cands = [r for r in full if tier_of((r.get("quality") or {}).get("res")) == tier]
        cands.sort(key=lambda r: (-(r["quality"].get("bitrate_kbps") or 0),
                                  -(r["quality"].get("dl_kbps") or 0)))
        return cands[:n]

    p1080 = [entry(r) for r in top("1080p", 4)]
    p720 = [entry(r) for r in top("720p", 4)]

    # 推荐版：先保留仍在实测中可用的旧成员（稳定），再按实测补位
    rec_pool = []
    seen_url = set()
    for r in results:
        if (r.get("hits") or 0) <= 0 or not r.get("ok"):
            continue
        q = r.get("quality") or {}
        u = (q.get("url") or "").split("?")[0]
        if u:
            if u in seen_url:
                continue
            seen_url.add(u)
        rec_pool.append(r)
    rec_cands = sorted(rec_pool,
                       key=lambda r: (0 if (r.get("quality") or {}).get("res") else 1,
                                      -(r["quality"].get("bitrate_kbps") or 0)
                                      if r.get("quality") else 0))
    by_key = {r.get("key"): r for r in results}
    by_api = {norm_api(r.get("api")): r for r in results}
    rec, seen_k, seen_api = [], set(), set()
    for e in old_pools.get("recommended") or []:
        r = by_key.get(e.get("key")) or by_api.get(norm_api(e.get("api")))
        if r is None:
            # 本轮未抽到该成员：原样保留，由 daily 存活校验兜底
            rec.append(dict(e))
            seen_k.add(e.get("key"))
            seen_api.add(norm_api(e.get("api")))
            continue
        if (r.get("hits") or 0) > 0 and r.get("ok"):
            rec.append({"key": r.get("key"), "api": r.get("api"),
                        "name": e.get("name") or r.get("name"),
                        "evidence": "audited " + audited_at})
            seen_k.add(r.get("key"))
            seen_api.add(norm_api(r.get("api")))
    for r in rec_cands:
        if len(rec) >= 4:
            break
        if r.get("key") in seen_k or norm_api(r.get("api")) in seen_api:
            continue
        seen_k.add(r.get("key"))
        seen_api.add(norm_api(r.get("api")))
        rec.append({"key": r.get("key"), "api": r.get("api"), "name": r.get("name"),
                    "evidence": "audited " + audited_at})

    def merge(new, old, label):
        out = list(new)
        have = {norm_api(x.get("api")) for x in out}
        for x in old or []:
            if len(out) >= 4:
                break
            if norm_api(x.get("api")) in have:
                continue
            item = dict(x)
            item.setdefault("evidence", "carried " + audited_at)
            out.append(item)
            have.add(norm_api(x.get("api")))
        return out[:4]

    old = old_pools or {}
    return {
        "audited_at": audited_at,
        "note": old.get("note") or "画质池与推荐版的唯一事实源；由质量审计更新，daily 构建前做存活校验。",
        "recommended": merge(rec, old.get("recommended"), "recommended"),
        "p1080": merge(p1080, old.get("p1080"), "p1080"),
        "p720": merge(p720, old.get("p720"), "p720"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--kw", default="庆余年")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = args.root

    tv = load(os.path.join(root, "tvbox.json"))
    verdicts = load(os.path.join(root, "state", "sites_state.json"), {}) or {}
    old_pools = load(os.path.join(root, "state", "quality_pools.json"), {}) or {}
    if not tv:
        raise SystemExit("missing tvbox.json")

    pool_apis = {norm_api(e.get("api")) for k in ("recommended", "p1080", "p720")
                 for e in (old_pools.get(k) or [])}
    cands = []
    for s in tv.get("sites", []):
        if s.get("type") not in (0, 1) or not s.get("searchable"):
            continue
        st = verdicts.get(s.get("key")) or {}
        if st.get("removed") or int(st.get("fails") or 0) >= 3:
            continue
        if norm_api(s.get("api")) not in pool_apis:
            cands.append(s)
    # 池成员优先复测，其余按仓内顺序
    cands.sort(key=lambda s: 0 if norm_api(s.get("api")) in pool_apis else 1)
    cands = cands[:args.limit]
    print("[audit] candidates %d" % len(cands))

    with cf.ThreadPoolExecutor(args.workers) as ex:
        results = list(ex.map(lambda s: probe_cms(s, args.kw), cands))
    audited_at = time.strftime("%Y-%m-%d")
    pools = pick_pools(results, old_pools, audited_at)
    report = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "audited": len(results),
              "ok": sum(1 for r in results if r.get("ok")),
              "counts": {"recommended": len(pools["recommended"]),
                         "p1080": len(pools["p1080"]), "p720": len(pools["p720"])},
              "results": results}
    if args.dry_run:
        print(json.dumps(report["counts"], ensure_ascii=False))
        return
    dump(os.path.join(root, "state", "quality_audit.json"), report)
    dump(os.path.join(root, "state", "quality_pools.json"), pools)
    print(json.dumps(report["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
