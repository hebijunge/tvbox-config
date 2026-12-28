# -*- coding: utf-8 -*-
"""lenient_config 单元测试：BOM/注释/单引号/裸 key/尾逗号/尾部残字。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import lenient_config as lc  # noqa: E402


class LenientConfigTest(unittest.TestCase):
    def test_comments_bom_and_trailing_comma(self):
        raw = ("\ufeff// 此多仓接口列表由 GitHub Actions 生成\n"
               '{"urls": [ {"name": "a//b", "url": "https://x/y"},], }')
        self.assertEqual(lc.loads_lenient(raw),
                         {"urls": [{"name": "a//b", "url": "https://x/y"}]})

    def test_block_comment_preserved_in_string(self):
        raw = '{"name": "a/*b*/c", /* note */ "urls": []}'
        self.assertEqual(lc.loads_lenient(raw), {"name": "a/*b*/c", "urls": []})

    def test_single_quotes_and_bare_keys(self):
        raw = ("{ // 单仓\n"
               "name: '牛虎',\n"
               "sites: [{key:'a', name:'测试', api:'https://x/api.php/provide/vod', searchable:1},],}")
        d = lc.loads_lenient(raw)
        self.assertEqual(d["name"], "牛虎")
        self.assertEqual(d["sites"][0]["api"], "https://x/api.php/provide/vod")
        self.assertEqual(d["sites"][0]["searchable"], 1)

    def test_escaped_single_quote_inside_single_string(self):
        raw = "{name: 'it\\'s ok', api: 'https://x/y'}"
        self.assertEqual(lc.loads_lenient(raw)["name"], "it's ok")

    def test_truncated_tail(self):
        raw = '{"urls":[{"name":"a","url":"https://x/y"}]}GARBAGE{{{'
        self.assertEqual(lc.loads_lenient(raw),
                         {"urls": [{"name": "a", "url": "https://x/y"}]})

    def test_strict_json_unchanged(self):
        raw = '{"sites":[{"key":"k","api":"https://x//y","name":"a//b"}]}'
        self.assertEqual(lc.loads_lenient(raw),
                         {"sites": [{"key": "k", "api": "https://x//y", "name": "a//b"}]})

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            lc.loads_lenient("   // only comment\n")


if __name__ == "__main__":
    unittest.main()
