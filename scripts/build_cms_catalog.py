# -*- coding: utf-8 -*-
"""CMS 源重写：生成 sources/cms 记录与 dist/cms 多版本配置。

输入（均为已验证产物）：
  probe/type1_catalog.json       type1 CMS 六家族证据
  probe/type1_recommended_clean.json  type1 六站干净条目
  probe/type0_probe.json        type0 XML CMS 探针（仅取非重复且 has_play 的候选）
  probe/vod_second_title.json   第二片单证据
  probe/video_catalog_v3.json   角色划分（core/balanced/fallback）
  tvbox.json                    原始站点条目（用于输出保持 TVBox 字段）
输出：
  sources/cms/<id>.json         每源一条记录
  dist/cms/catalog.json         目录索引/证据
  dist/cms/cms-json.json        JSON CMS 版本
  dist/cms/cms-xml.json         XML CMS 版本
  dist/cms/cms-all.json         全部 CMS 版本
  dist/cms/cms-recommended.json 推荐版本（core+balanced）
  dist/cms/cms-full.json        全量 CMS（已验证）
"""
import json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "sources", "cms")
DST = os.path.join(ROOT, "dist", "cms")
os.makedirs(SRC, exist_ok=True)
os.makedirs(DST, exist_ok=True)


def load(p):
    return json.load(open(os.path.join(ROOT, p), encoding="utf-8"))


def clean_site(site):
    return {k: v for k, v in site.items() if not k.startswith("_")}


def find_site(name, api):
    for s in tv.get("sites", []):
        if s.get("api") == api and (not name or s.get("name") == name):
            return clean_site(s)
    for s in tv.get("sites", []):
        if s.get("api") == api:
            return clean_site(s)
    for s in tv.get("sites", []):
        if name and s.get("name") == name:
            return clean_site(s)
    for s in clean.get("sites", []):
        if name and s.get("name") == name:
            return clean_site(s)
    return None


tv = load("tvbox.json")
type1 = load("probe/type1_catalog.json")
clean = load("probe/type1_recommended_clean.json")
type0 = load("probe/type0_probe.json")
second = load("probe/vod_second_title.json")
cat3 = load("probe/video_catalog_v3.json")

roles = cat3.get("roles_note", {})
core = set(roles.get("core", []))
balanced = set(roles.get("balanced_720p", []))
fallback = set(roles.get("fallback", []))

second_by_name = {}
for r in second.get("type1", {}).get("results", []):
    second_by_name.setdefault(r.get("name"), []).append(r)

records = []
for f in type1.get("families", []):
    name = f.get("name")
    api = f.get("api")
    site = find_site(name, api)
    if not site:
        print("skip no site", name, api)
        continue
    role = "core" if name in core else ("balanced" if name in balanced else ("fallback" if name in fallback else "verified"))
    rec = {
        "schema": 1,
        "id": re.sub(r"[^a-z0-9]+", "_", (f.get("id") or name).lower()).strip("_"),
        "name": name,
        "form": "cms_json",
        "endpoint": api,
        "family": f.get("id"),
        "role": role,
        "site": site,
        "capabilities": ["list", "search", "detail", "play", "media"],
        "qualities": {"max_verified": f.get("tier"), "bitrate_kbps": f.get("bitrate_kbps")},
        "speed": {"startup_ms": f.get("startup_ms"), "speed_ratio": f.get("speed_ratio")},
        "gateways": f.get("gateways", []),
        "second_title": [{k: x.get(k) for k in ["label", "tier", "bitrate_kbps", "startup_ms", "speed_ratio", "query", "fail"]} for x in second_by_name.get(name, [])],
        "adult": False,
        "lifecycle": "active",
        "evidence": ["probe/type1_catalog.json", "probe/vod_second_title.json"],
    }
    records.append(rec)

# type0: 只收非重复且有播放地址的候选（当前为 U酷）
for r in type0.get("sites", []):
    if not r.get("has_play") or r.get("dup_type1"):
        continue
    site = find_site(r.get("name"), r.get("api"))
    if not site:
        continue
    records.append({
        "schema": 1,
        "id": "xml_" + re.sub(r"[^a-z0-9]+", "_", r.get("name", "")).lower().strip("_"),
        "name": r.get("name"),
        "form": "cms_xml",
        "endpoint": r.get("api"),
        "family": "type0_xml",
        "role": "candidate",
        "site": site,
        "capabilities": ["list", "play"],
        "qualities": {"max_verified": None, "bitrate_kbps": None, "note": "XML 列表/播放地址已找到，媒体画质未测"},
        "speed": {"startup_ms": None, "speed_ratio": None},
        "gateways": [],
        "adult": False,
        "lifecycle": "canary",
        "evidence": ["probe/type0_probe.json"],
    })

for rec in records:
    json.dump(rec, open(os.path.join(SRC, rec["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

json_records = [r for r in records if r["form"] == "cms_json"]
xml_records = [r for r in records if r["form"] == "cms_xml"]
only_core = [r for r in json_records if r["role"] == "core"]
fast = [r for r in json_records if r["role"] in ("balanced", "fallback")]
full = [r for r in records if r["lifecycle"] in ("active", "canary")]


def config(recs):
    return {"sites": [r["site"] for r in recs], "lives": [], "parses": []}


json.dump(config(json_records), open(os.path.join(DST, "cms-json.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(config(xml_records), open(os.path.join(DST, "cms-xml.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(config(json_records + xml_records), open(os.path.join(DST, "cms-all.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(config(only_core), open(os.path.join(DST, "cms-recommended.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(config(fast), open(os.path.join(DST, "cms-fast.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(config(full), open(os.path.join(DST, "cms-full.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

catalog = {
    "schema": 1,
    "generated_at": "2026-12-09",
    "scope": "CMS sources (JSON/XML), non-adult",
    "corpus": ["庆余年", "流浪地球2", "哪吒之魔童降世"],
    "gates": cat3.get("gates"),
    "records": records,
    "excluded": {"type0_duplicates": [r.get("name") for r in type0.get("sites", []) if r.get("dup_type1")]},
    "note": "cms-recommended = core；cms-fast = balanced+fallback（低码率/内容覆盖有限）；cms-full = 全部已验证 CMS；type0 XML 仅 U酷 进入 canary，画质未测。",
}
json.dump(catalog, open(os.path.join(DST, "catalog.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

for f in ["cms-json.json", "cms-xml.json", "cms-all.json", "cms-recommended.json", "cms-fast.json", "cms-full.json"]:
    d = json.load(open(os.path.join(DST, f), encoding="utf-8"))
    print(f, "sites", len(d["sites"]), [s.get("name") for s in d["sites"]])
print("records", len(records), "json", len(json_records), "xml", len(xml_records), "recommended", len(only_core), "fast", len(fast))
