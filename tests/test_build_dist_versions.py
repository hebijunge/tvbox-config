# -*- coding: utf-8 -*-
"""build_dist_versions：池重建、存活剔除、客户端一致性。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "build_dist_versions.py")
CLIENTS = ["tvbox", "yingcang", "fongmi", "ok", "picktv", "zyplayer", "marcomovie"]


def dump(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def site(key, api):
    return {"key": key, "name": key, "type": 1, "api": api, "searchable": 1,
            "quickSearch": 1, "filterable": 1, "group": "综合-采集站"}


class BuildDistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.tmp.name
        dump(os.path.join(r, "state", "quality_pools.json"), {
            "audited_at": "2026-12-12",
            "recommended": [{"key": "a", "api": "https://a.example/api"},
                            {"key": "b", "api": "https://b.example/api", "name": "B站"}],
            "p1080": [{"key": "c", "api": "https://c.example/api"},
                      {"key": "d", "api": "https://d.example/api"}],
            "p720": [{"key": "e", "api": "https://e.example/api"},
                     {"key": "f", "api": "https://f.example/api"}],
        })
        dump(os.path.join(r, "tvbox.json"), {"sites": [
            site("a", "https://a.example/api"), site("c", "https://c.example/api"),
            site("d", "https://d.example/api"), site("f", "https://f.example/api"),
            dict(site("c1", "https://c1.example/api"), **{"type": "cms", "searchable": True}),
            dict(site("g1", "csp_G1"), jar="./x.jar"), dict(site("g2", "csp_G2"), jar="./x.jar"),
            dict(site("g3", "csp_G3"), jar="./x.jar"),
            dict(site("d1", "./deps/drpy2.min.js"), ext="./r/d1.js"),
            dict(site("d2", "./deps/drpy2.min.js"), ext="./r/d2.js")]})
        dump(os.path.join(r, "probe", "csp_probe.json"), {"sites": [
            {"key": "g1", "level": "C1"}, {"key": "g2", "level": "C?"},
            {"key": "g3", "level": "C5", "ms": 100}]})
        dump(os.path.join(r, "probe", "drpy_probe.json"), {"sites": [
            {"key": "d1", "level": "D1"}, {"key": "d2", "level": "D5", "ms": 200}]})
        dump(os.path.join(r, "state", "sites_state.json"), {"c": {"removed": True, "fails": 0}})
        dump(os.path.join(r, "dist", "video", "video-full.json"),
             {"sites": [{"key": "c1", "type": "cms", "searchable": True,
                         "api": "https://c1.example/api"},
                        {"key": "g1", "type": 3, "api": "csp_G1", "jar": "./x.jar"},
                        {"key": "g2", "type": 3, "api": "csp_G2", "jar": "./x.jar"},
                        {"key": "d1", "type": 3, "api": "./deps/drpy2.min.js", "ext": "./r/d1.js"}]})
        dump(os.path.join(r, "dist", "ecosystems", "tvbox", "video-sd.json"),
             {"sites": [{"key": "sd1"}]})
        dump(os.path.join(r, "dist", "ecosystems", "index.json"),
             {"clients": {c: {"counts": {}} for c in CLIENTS}})
        dump(os.path.join(r, "dist", "versions.json"), {"notes": []})

    def tearDown(self):
        self.tmp.cleanup()

    def test_rebuild_pools_and_drop_dead(self):
        r = self.tmp.name
        p = subprocess.run([sys.executable, SCRIPT, "--root", r],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        rec = json.load(open(os.path.join(r, "dist", "ecosystems", "tvbox",
                                          "video-recommended.json"), encoding="utf-8"))
        self.assertEqual([s["key"] for s in rec["sites"]], ["a", "b"])
        self.assertEqual(rec["sites"][1]["name"], "B站")
        p1080 = json.load(open(os.path.join(r, "dist", "ecosystems", "tvbox",
                                            "video-1080p.json"), encoding="utf-8"))
        self.assertEqual([(s["name"], s["key"]) for s in p1080["sites"]], [("1080P①", "d")])
        p720 = json.load(open(os.path.join(r, "dist", "ecosystems", "tvbox",
                                           "video-720p.json"), encoding="utf-8"))
        self.assertEqual([s["key"] for s in p720["sites"]], ["e", "f"])
        rep = json.load(open(os.path.join(r, "state", "dist_build_report.json"), encoding="utf-8"))
        self.assertIn({"group": "p1080", "key": "c", "reason": "verdict_dead"}, rep["dropped"])
        idx = json.load(open(os.path.join(r, "dist", "ecosystems", "index.json"), encoding="utf-8"))
        self.assertEqual(idx["clients"]["tvbox"]["counts"],
                         {"recommended": 2, "full": 4, "q1080": 1, "q720": 2, "qsd": 1})
        full = json.load(open(os.path.join(r, "dist", "ecosystems", "tvbox",
                                           "video-full.json"), encoding="utf-8"))
        self.assertEqual([x["key"] for x in full["sites"]], ["c1", "g2", "g3", "d2"])
        fres = rep.get("full") or {}
        self.assertEqual(fres["before"], 4)
        self.assertIn({"key": "g1", "form": "csp", "reason": "probe_C1"}, fres["dropped"])
        self.assertIn({"key": "d1", "form": "drpy", "reason": "probe_D1"}, fres["dropped"])
        self.assertIn({"key": "g3", "form": "csp"}, fres["added"])
        c1 = next(x for x in full["sites"] if x["key"] == "c1")
        self.assertEqual(c1["type"], 1)
        self.assertEqual(c1["searchable"], 1)
        # 7 客户端产物语义一致
        for name in ("video-recommended.json", "video-1080p.json", "video-720p.json",
                     "video-full.json", "video-sd.json"):
            bodies = {json.dumps(json.load(open(os.path.join(r, "dist", "ecosystems", c, name),
                                              encoding="utf-8")), sort_keys=True)
                      for c in CLIENTS}
            self.assertEqual(len(bodies), 1, name)


if __name__ == "__main__":
    unittest.main()
