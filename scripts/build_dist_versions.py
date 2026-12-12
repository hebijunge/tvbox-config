#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线重建分客户端订阅版本（daily 用，无网络）。

- 推荐版 / 1080P / 720P：以 state/quality_pools.json 为事实源，构建前按
  state/sites_state.json 做存活校验（removed 或连续失败 >=3 的成员剔除并记录）。
- 全量 / SD：暂按现有产物原样复制（Stage 2 再接入 probe 证据重建）。
- 产物：dist/ecosystems/<client>/*.json、index.json、versions.json、
  state/dist_build_report.json。
"""
import argparse
import json
import os
import time

CLIENTS = ["tvbox", "yingcang", "fongmi", "ok", "picktv", "zyplayer", "marcomovie"]
LABELS = "①②③④⑤⑥⑦⑧⑨"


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


def dump_if_changed(path, data):
    try:
        if json.load(open(path, encoding="utf-8")) == data:
            return
    except Exception:
        pass
    dump(path, data)


def norm_api(a):
    return str(a or "").strip().rstrip("/")


def build_pool(entries, sites_by_key, sites_by_api, verdicts, label, dropped, group,
               relabel=True, synthesized=None):
    out = []
    synthesized = synthesized if synthesized is not None else []
    for entry in entries:
        key = entry.get("key")
        api = entry.get("api")
        site = sites_by_key.get(key) or sites_by_api.get(norm_api(api))
        synth_site = False
        if not site and api:
            site = {"key": key, "name": key, "type": 1, "api": api, "searchable": 1,
                    "quickSearch": 1, "filterable": 1, "group": "综合-采集站"}
            synth_site = True
        if not site:
            dropped.append({"group": group, "key": key, "reason": "not_in_tvbox"})
            continue
        st = verdicts.get(site.get("key")) or {}
        if st.get("removed") or int(st.get("fails") or 0) >= 3:
            dropped.append({"group": group, "key": key, "reason": "verdict_dead"})
            continue
        s = {k: v for k, v in site.items() if not str(k).startswith("_")}
        if api:
            s["api"] = api
        if entry.get("name"):
            s["name"] = entry["name"]
        if synth_site:
            synthesized.append("%s:%s" % (group, key))
        if relabel:
            s["name"] = "%s%s" % (label, LABELS[len(out)] if len(out) < len(LABELS) else len(out) + 1)
        out.append(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    args = ap.parse_args()
    root = args.root

    pools = load(os.path.join(root, "state", "quality_pools.json"))
    tv = load(os.path.join(root, "tvbox.json"))
    verdicts = load(os.path.join(root, "state", "sites_state.json"), {}) or {}
    if not pools or not tv:
        raise SystemExit("missing state/quality_pools.json or tvbox.json")

    sites_by_key, sites_by_api = {}, {}
    for s in tv.get("sites", []):
        sites_by_key.setdefault(s.get("key"), s)
        sites_by_api.setdefault(norm_api(s.get("api")), s)

    dropped, synth = [], []
    recommended = build_pool(pools.get("recommended") or [], sites_by_key, sites_by_api,
                             verdicts, "", dropped, "recommended", relabel=False, synthesized=synth)
    p1080 = build_pool(pools.get("p1080") or [], sites_by_key, sites_by_api,
                       verdicts, "1080P", dropped, "p1080", synthesized=synth)
    p720 = build_pool(pools.get("p720") or [], sites_by_key, sites_by_api,
                      verdicts, "720P", dropped, "p720", synthesized=synth)

    full = load(os.path.join(root, "dist", "video", "video-full.json"))
    sd = load(os.path.join(root, "dist", "ecosystems", "tvbox", "video-sd.json"))
    if not full or not sd:
        raise SystemExit("missing dist/video/video-full.json or dist/ecosystems/tvbox/video-sd.json")

    for c in CLIENTS:
        base = os.path.join(root, "dist", "ecosystems", c)
        dump_if_changed(os.path.join(base, "video-recommended.json"),
                        {"sites": recommended, "lives": [], "parses": []})
        dump_if_changed(os.path.join(base, "video-1080p.json"),
                        {"sites": p1080, "lives": [], "parses": []})
        dump_if_changed(os.path.join(base, "video-720p.json"),
                        {"sites": p720, "lives": [], "parses": []})
        dump_if_changed(os.path.join(base, "video-full.json"), full)
        dump_if_changed(os.path.join(base, "video-sd.json"), sd)

    ip = os.path.join(root, "dist", "ecosystems", "index.json")
    idx = load(ip) or {}
    for c in CLIENTS:
        if c in idx.get("clients", {}):
            counts = idx["clients"][c].setdefault("counts", {})
            counts["recommended"] = len(recommended)
            counts["full"] = len(full.get("sites") or [])
            counts["q1080"] = len(p1080)
            counts["q720"] = len(p720)
            counts["qsd"] = len(sd.get("sites") or [])
    dump_if_changed(ip, idx)

    vp = os.path.join(root, "dist", "versions.json")
    vd = load(vp) or {}
    vd["generated_at"] = time.strftime("%Y-%m-%d")
    notes = [n for n in (vd.get("notes") or []) if "推荐/画质池" not in n]
    notes.append("推荐/画质池由 state/quality_pools.json 每日重建（审计 %s）：推荐 %d、1080P %d、720P %d；"
                 "全量与 SD 暂按上版复制。" % (pools.get("audited_at"), len(recommended),
                                             len(p1080), len(p720)))
    vd["notes"] = notes
    dump_if_changed(vp, vd)

    report = {
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "audited_at": pools.get("audited_at"),
        "counts": {"recommended": len(recommended), "p1080": len(p1080), "p720": len(p720)},
        "dropped": dropped,
        "synthesized": synth,
    }
    rp = os.path.join(root, "state", "dist_build_report.json")
    old = load(rp) or {}
    same = {k: v for k, v in old.items() if k != "built_at"} ==            {k: v for k, v in report.items() if k != "built_at"}
    if not same:
        dump(rp, report)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
