# -*- coding: utf-8 -*-
"""dist_health_alert：下限判定与告警文案。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dist_health_alert as da  # noqa: E402


class AlertTest(unittest.TestCase):
    def test_evaluate(self):
        bad = da.evaluate({"recommended": 4, "p1080": 2, "p720": 0})
        self.assertEqual(set(bad), {"p1080", "p720"})
        self.assertEqual(bad["p1080"], {"count": 2, "min": 3})
        self.assertEqual(da.evaluate({"recommended": 3, "p1080": 3, "p720": 3}), {})

    def test_body_mentions_counts(self):
        body = da.issue_body({"p1080": {"count": 1, "min": 3}},
                             {"recommended": 3, "p1080": 1, "p720": 3})
        self.assertIn("p1080", body)
        self.assertIn("下限 3", body)
        self.assertIn("quality_audit.py", body)


if __name__ == "__main__":
    unittest.main()
