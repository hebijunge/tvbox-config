# -*- coding: utf-8 -*-
"""按源形式生成视频源版本：spider/csp、drpy、以及 CMS+Spider+DRPY 总版本。"""
import json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TV = os.path.join(ROOT, "tvbox.json")
OUT = os.path.join(ROOT, "dist")
ADULT = re.compile(r"18|成人|情色|伦理|福利|里番|无码|有码|AV|麻豆|传媒|糖心|探花|美少女|少妇|约炮|嫖|妓|淫|骚|色|逼|黄|裸|乳|臀", re.I)
BAD = re.compile(r"运行模块|终端窗口|接口失效|^失效|测试|示例|模板|说明|公告|客服|导航|更新|请勿相信|广告|芒果", re.I)


def load(p):
    return json.load(open(p, encoding="utf-8"))


def site_clean(s):
    return {k: v for k, v in s.items() if not k.startswith("_")}


tv = load(TV)
by_key = {s.get("key"): s for s in tv.get("sites", []) if s.get("key")}


def find_site(key=None, name=None, api=None):
    s = by_key.get(key) if key else None
    if s: return site_clean(s)
    for x in tv.get("sites", []):
        if api and x.get("api") == api: return site_clean(x)
    for x in tv.get("sites", []):
        if name and x.get("name") == name: return site_clean(x)
    return None


def uniq(sites):
    out, seen = [], set()
    for s in sites:
        if not s or ADULT.search(s.get("name") or "") or BAD.search(s.get("name") or ""): continue
        k = s.get("key") or (s.get("name"), s.get("api"))
        if k in seen: continue
        seen.add(k); out.append(s)
    return out


def write(path, sites):
    p = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    d = {"sites": sites, "lives": [], "parses": []}
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return p, len(sites)


# ---- spider/csp ----
strong = load(os.path.join(ROOT, "probe/type3_strong.json")).get("sites", [])
qual = load(os.path.join(ROOT, "probe/type3_quality.json")).get("sources", [])

spider_c5 = uniq([find_site(x.get("key"), x.get("name"), x.get("api")) for x in strong if x.get("level") == "C5"])
spider_c3 = uniq([find_site(x.get("key"), x.get("name"), x.get("api")) for x in strong if x.get("level") in ("C3", "C4", "C5")])
spider_rec = uniq([find_site(x.get("key"), x.get("name")) for x in qual if x.get("tier") == "720P"])

# ---- drpy ----
drpy = load(os.path.join(ROOT, "probe/drpy_probe_full.json")).get("sites", [])
d5_names = {f.get("name") for f in load(os.path.join(ROOT, "probe/type4_catalog.json")).get("families", [])}
drpy_d5 = uniq([find_site(x.get("key"), x.get("name")) for x in drpy if x.get("level") == "D5" and x.get("name") in d5_names])
drpy_full = uniq([find_site(x.get("key"), x.get("name")) for x in drpy if x.get("level") in ("D3", "D4", "D5")])

# ---- cms ----
cms_rec = load(os.path.join(ROOT, "dist/cms/cms-recommended.json"))["sites"]
cms_full = load(os.path.join(ROOT, "dist/cms/cms-full.json"))["sites"]

versions = {}
for key, sites in [("spider/spider-c5.json", spider_c5), ("spider/spider-c3plus.json", spider_c3),
                   ("spider/spider-recommended.json", spider_rec),
                   ("drpy/drpy-d5.json", drpy_d5), ("drpy/drpy-full.json", drpy_full),
                   ("video/video-recommended.json", uniq(cms_rec + drpy_d5 + spider_rec)),
                   ("video/video-full.json", uniq(cms_full + drpy_full + spider_c3))]:
    p, n = write(key, sites)
    versions[key] = {"count": n, "sites": [s.get("name") for s in sites]}

for name in ["cms-json.json", "cms-xml.json", "cms-all.json", "cms-recommended.json", "cms-fast.json", "cms-full.json"]:
    p = os.path.join(OUT, "cms", name)
    if os.path.exists(p):
        d = load(p)
        versions["cms/" + name] = {"count": len(d.get("sites", [])), "sites": [s.get("name") for s in d.get("sites", [])]}

index = {
    "generated_at": "2026-12-09",
    "scope": "video sources by form; non-adult; TVBox/FongMi/影视仓 single-config",
    "notes": [
        "spider-recommended = type3_quality 中实测 720P 的 4 条；spider-c5/c3plus 按真机五关等级；spider 画质证据见 probe/type3_quality.json。",
        "drpy-d5 = 三个 1080P D5；drpy-full = D3+。",
        "video-recommended = CMS core + DRPY D5 + Spider 720P；video-full = CMS full + DRPY D3+ + Spider C3+。",
        "live、网盘、parses、多仓暂未出版本。",
    ],
    "versions": versions,
}
json.dump(index, open(os.path.join(OUT, "versions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

for k, v in versions.items():
    print(k, v["count"], v["sites"])
print("index dist/versions.json")
