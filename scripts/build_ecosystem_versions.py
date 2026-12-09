# -*- coding: utf-8 -*-
"""按客户端生态生成视频源版本。

- TVBox / 影视仓 / FongMi / OK影视：同一份 TVBox 单仓配置（sites/lives/parses）
- 猫影视 CatVod：仅 type3 spider/csp，按顶层 spider jar 分组，每组一个配置
"""
import json, os, shutil, hashlib, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "dist", "ecosystems")
os.makedirs(OUT, exist_ok=True)


def load(p):
    return json.load(open(p, encoding="utf-8"))


def dump(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def copy_version(src, dst):
    d = load(os.path.join(ROOT, src))
    dump(os.path.join(OUT, dst), d)
    return len(d.get("sites", []))


# TVBox 系：同一份单仓配置
clients = ["tvbox", "yingcang", "fongmi", "ok", "picktv", "zyplayer", "marcomovie"]
counts = {}
for c in clients:
    counts[c] = {
        "recommended": copy_version("dist/video/video-recommended.json", c + "/video-recommended.json"),
        "full": copy_version("dist/video/video-full.json", c + "/video-full.json"),
    }

# 猫影视：从 C5 spider 源按 jar 分组
spider = load(os.path.join(ROOT, "dist/spider/spider-c5.json")).get("sites", [])
groups = {}
for s in spider:
    jar = s.get("jar") or ""
    if not jar:
        continue
    groups.setdefault(jar, []).append(s)
cat = {"client": "catvod", "form": "spider-jar-by-group", "groups": [], "skipped_no_jar": len([s for s in spider if not s.get("jar")])}
for jar, sites in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    h = hashlib.sha1(jar.encode("utf-8")).hexdigest()[:8]
    name = "catvod-" + h + ".json"
    dump(os.path.join(OUT, "catvod", name), {"spider": jar, "sites": sites, "lives": [], "parses": []})
    cat["groups"].append({"file": "catvod/" + name, "jar": jar, "count": len(sites), "sites": [s.get("name") for s in sites]})
tv_doc = load(os.path.join(ROOT, "tvbox.json"))
cat["global"] = []
for label, src in [("c5", "dist/spider/spider-c5.json"), ("c3plus", "dist/spider/spider-c3plus.json")]:
    d = load(os.path.join(ROOT, src))
    name = "catvod-global-%s.json" % label
    dump(os.path.join(OUT, "catvod", name), {"spider": tv_doc.get("spider"), "sites": d.get("sites", []), "lives": [], "parses": []})
    cat["global"].append({"file": "catvod/" + name, "spider": tv_doc.get("spider"), "count": len(d.get("sites", [])), "level": label})

dump(os.path.join(OUT, "catvod", "index.json"), cat)

index = {
    "generated_at": "2026-12-09",
    "scope": "video source versions per client ecosystem",
    "clients": {
        "tvbox": {"files": ["tvbox/video-recommended.json", "tvbox/video-full.json"], "forms": ["CMS JSON/XML", "Spider/CSP", "DRPY", "live/parses"], "counts": counts["tvbox"], "note": "通用 TVBox 单仓配置"},
        "yingcang": {"files": ["yingcang/video-recommended.json", "yingcang/video-full.json"], "forms": ["CMS JSON/XML", "Spider/CSP", "DRPY", "live", "multi-repo 可另包"], "counts": counts["yingcang"], "note": "与 TVBox 同结构；多仓需把单仓文件再包一层 urls/store"},
        "fongmi": {"files": ["fongmi/video-recommended.json", "fongmi/video-full.json"], "forms": ["TVBox interface", "CMS JSON/XML", "Spider/CSP", "DRPY", "live"], "counts": counts["fongmi"], "note": "Java/Python 构建均可读取这些源；当前无 py 专用源"},
        "ok": {"files": ["ok/video-recommended.json", "ok/video-full.json"], "forms": ["TVBox interface", "CMS JSON/XML", "Spider/CSP", "DRPY", "live"], "counts": counts["ok"], "note": "OK影视 = FongMi 蜂蜜版 + 新功能，源能力同 FongMi"},
        "picktv": {"files": ["picktv/video-recommended.json", "picktv/video-full.json"], "forms": ["TVBox interface", "CMS JSON/XML", "Spider/CSP", "DRPY", "type4"], "counts": counts["picktv"], "note": "TVBox 兼容；type 语义按 PickTV 校准后使用"},
        "zyplayer": {"files": ["zyplayer/video-recommended.json", "zyplayer/video-full.json"], "forms": ["TVBox interface", "CMS JSON/XML", "Spider/CSP", "DRPY"], "counts": counts["zyplayer"], "note": "TVBox 兼容；导入前按 ZyPlayer 版本核对 type"},
        "marcomovie": {"files": ["marcomovie/video-recommended.json", "marcomovie/video-full.json"], "forms": ["JSON CMS", "CatVod", "DRPY", "Python Spider"], "counts": counts["marcomovie"], "note": "TVBox 单仓结构可用；Python/CatVod 通道另测"},
        "catvod": {"files": ["catvod/index.json"] + [g["file"] for g in cat["groups"]] + [g["file"] for g in cat["global"]], "forms": ["Spider JAR/CSP"], "groups": len(cat["groups"]), "sites": sum(g["count"] for g in cat["groups"]), "global": cat["global"], "note": "猫影视不吃 CMS JSON/XML/DRPY。全局版用 tvbox.json 顶层 spider 挂 C5/C3+；单站自带 jar 的另出 per-jar 分组"},
    },
}
dump(os.path.join(OUT, "index.json"), index)
print(json.dumps(index, ensure_ascii=False, indent=1)[:2000])
