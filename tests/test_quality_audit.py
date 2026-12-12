# -*- coding: utf-8 -*-
"""quality_audit.pick_pools：预览过滤、同流去重、旧成员保底。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import quality_audit as qa  # noqa: E402


def row(key, res, dur, bitrate, url, hits=5, ok=True, qok=True):
    return {"key": key, "api": "https://%s.example/api" % key, "name": key,
            "hits": hits, "ok": ok,
            "quality": {"ok": qok, "res": res, "duration_s": dur,
                        "bitrate_kbps": bitrate,
                        "dl_kbps": (bitrate // 2) if bitrate else None, "url": url}}


class PickPoolsTest(unittest.TestCase):
    def test_preview_filter_dedupe_and_carry(self):
        results = [
            row("a", [1920, 1080], 2600, 3000, "https://cdn/1.m3u8"),
            row("mirror", [1920, 1080], 2600, 2900, "https://cdn/1.m3u8"),  # 同流去重
            row("preview", [1920, 1080], 44, 625, "https://cdn/p.m3u8"),   # 预告片剔除
            row("b", [1280, 720], 2000, 1000, "https://cdn/2.m3u8"),
            row("c", None, None, None, "", qok=False),                     # 推荐可收（有搜索）
        ]
        old = {"recommended": [{"key": "old", "api": "https://old.example/api"}],
               "p1080": [{"key": "old1", "api": "https://old1.example/api"}],
               "p720": []}
        pools = qa.pick_pools(results, old, "2026-12-12")
        keys1080 = [x["key"] for x in pools["p1080"]]
        self.assertEqual(keys1080, ["a", "old1"])
        self.assertNotIn("mirror", keys1080)
        self.assertNotIn("preview", keys1080)
        keys720 = [x["key"] for x in pools["p720"]]
        self.assertEqual(keys720, ["b"])
        rec = [x["key"] for x in pools["recommended"]]
        self.assertIn("old", rec)          # 旧成员优先保留
        self.assertIn("a", rec)            # 实测最优补齐
        self.assertEqual(pools["audited_at"], "2026-12-12")

    def test_clean_api_strips_actions(self):
        self.assertEqual(qa.clean_api("https://x/api?ac=detail&from=ffm3u8"),
                         "https://x/api?from=ffm3u8")
        self.assertEqual(qa.clean_api("https://x/api/"), "https://x/api/")


if __name__ == "__main__":
    unittest.main()
