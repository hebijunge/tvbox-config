# -*- coding: utf-8 -*-
"""live 落盘出口二次成人红线：与门禁同源词表，阻断 松視1臺 类变体。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import live_aggregate as la  # noqa: E402


class LiveExitAdultGuardTest(unittest.TestCase):
    def test_matches_gate_vocab(self):
        self.assertTrue(la.adult_rule_of("松視1臺").startswith("porn_kw:"))
        self.assertTrue(la.adult_rule_of("松视1台").startswith("porn_kw:"))
        self.assertFalse(la.adult_rule_of("CCTV-1综合"))

    def test_fetch_merge_filters_before_write(self):
        code = open(os.path.join(os.path.dirname(__file__), "..", "scripts",
                                 "fetch_merge.py"), encoding="utf-8").read()
        self.assertIn("ranked = [(name, url, ms) for name, url, ms in ranked "
                      "if not _la.adult_rule_of(name)]", code)


if __name__ == "__main__":
    unittest.main()
