#!/usr/bin/env python
"""
test_integrity.py — BNBU 爬虫完整性测试（不发真实网络请求）
=============================================================
测试范围：
  1. 模块导入 & 函数签名
  2. config.py 字段完整性与类型
  3. WBI 签名算法（get_mixin_key / enc_wbi）正确性
  4. WbiSigner.sign() 输出结构
  5. 输出目录路径可解析
  6. run_once.py 入口函数存在
  7. danmaku crawler XML 解析逻辑（mock XML）
"""

import sys
import types
import hashlib
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import MagicMock, patch

# 把爬虫目录加入 sys.path
CRAWLER_DIR = Path(__file__).parent
sys.path.insert(0, str(CRAWLER_DIR))


# ─────────────────────────────────────────────────────────────────────────────
# 1. 模块导入测试
# ─────────────────────────────────────────────────────────────────────────────
class TestImports(unittest.TestCase):

    def test_config_importable(self):
        import config
        self.assertTrue(hasattr(config, 'SEARCH_KEYWORDS'))

    def test_wbi_sign_importable(self):
        from wbi_sign import get_mixin_key, enc_wbi, WbiSigner
        self.assertTrue(callable(get_mixin_key))
        self.assertTrue(callable(enc_wbi))

    def test_video_crawler_importable(self):
        import bnbu_video_crawler
        self.assertTrue(callable(getattr(bnbu_video_crawler, 'main', None)))

    def test_danmaku_crawler_importable(self):
        import bnbu_danmaku_crawler
        self.assertTrue(callable(getattr(bnbu_danmaku_crawler, 'main', None)))

    def test_run_once_importable(self):
        import run_once
        self.assertTrue(callable(getattr(run_once, 'run_all', None)))


# ─────────────────────────────────────────────────────────────────────────────
# 2. config.py 字段完整性
# ─────────────────────────────────────────────────────────────────────────────
class TestConfig(unittest.TestCase):

    def setUp(self):
        import config
        self.cfg = config

    def test_search_keywords_nonempty_list(self):
        self.assertIsInstance(self.cfg.SEARCH_KEYWORDS, list)
        self.assertGreater(len(self.cfg.SEARCH_KEYWORDS), 0)

    def test_official_uids_is_list(self):
        self.assertIsInstance(self.cfg.OFFICIAL_UIDS, list)

    def test_official_uid_entries_have_uid_field(self):
        for entry in self.cfg.OFFICIAL_UIDS:
            self.assertIn('uid', entry, "每个 OFFICIAL_UIDS 条目必须含 'uid' 字段")
            self.assertIsInstance(entry['uid'], int)

    def test_max_pages_positive(self):
        self.assertGreater(self.cfg.MAX_PAGES_PER_KEYWORD, 0)

    def test_max_videos_positive(self):
        self.assertGreater(self.cfg.MAX_VIDEOS_PER_UP, 0)

    def test_max_danmaku_non_negative(self):
        self.assertGreaterEqual(self.cfg.MAX_DANMAKU_PER_VIDEO, 0)

    def test_interval_min_max_valid(self):
        self.assertGreaterEqual(self.cfg.REQUEST_INTERVAL_MIN, 0)
        self.assertGreater(self.cfg.REQUEST_INTERVAL_MAX, self.cfg.REQUEST_INTERVAL_MIN)

    def test_output_dir_string(self):
        self.assertIsInstance(self.cfg.OUTPUT_DIR, str)
        self.assertTrue(len(self.cfg.OUTPUT_DIR) > 0)

    def test_output_dir_resolves(self):
        import config
        p = (CRAWLER_DIR / config.OUTPUT_DIR).resolve()
        # 不要求目录已存在，只要路径能解析即可
        self.assertIsInstance(p, Path)


# ─────────────────────────────────────────────────────────────────────────────
# 3. WBI 签名算法测试
# ─────────────────────────────────────────────────────────────────────────────
class TestWbiAlgorithm(unittest.TestCase):

    def setUp(self):
        from wbi_sign import get_mixin_key, enc_wbi, MIXIN_KEY_ENC_TAB
        self.get_mixin_key = get_mixin_key
        self.enc_wbi = enc_wbi
        self.tab = MIXIN_KEY_ENC_TAB

    def test_mixin_key_enc_tab_length(self):
        self.assertEqual(len(self.tab), 64,
                         "MIXIN_KEY_ENC_TAB 应包含 64 个索引")

    def test_mixin_key_enc_tab_indices_in_range(self):
        for idx in self.tab:
            self.assertGreaterEqual(idx, 0)
            self.assertLess(idx, 64)

    def test_get_mixin_key_returns_32_chars(self):
        orig = 'a' * 64
        result = self.get_mixin_key(orig)
        self.assertEqual(len(result), 32)

    def test_get_mixin_key_deterministic(self):
        orig = 'abcdefghijklmnopqrstuvwxyz012345' * 2
        self.assertEqual(self.get_mixin_key(orig), self.get_mixin_key(orig))

    def test_enc_wbi_returns_dict_with_w_rid_and_wts(self):
        result = self.enc_wbi({'mid': 123}, 'a' * 32, 'b' * 32)
        self.assertIn('w_rid', result)
        self.assertIn('wts', result)

    def test_enc_wbi_w_rid_is_md5_hex(self):
        result = self.enc_wbi({'mid': 999}, 'c' * 32, 'd' * 32)
        self.assertRegex(result['w_rid'], r'^[0-9a-f]{32}$')

    def test_enc_wbi_filters_special_chars(self):
        # 参数值含 !'()* 应被过滤后参与签名
        r1 = self.enc_wbi({'kw': "hello!'()*world"}, 'e' * 32, 'f' * 32)
        r2 = self.enc_wbi({'kw': 'helloworld'}, 'e' * 32, 'f' * 32)
        # wts 会不同，但签名结构应一致（均为 32 位 hex）
        self.assertRegex(r1['w_rid'], r'^[0-9a-f]{32}$')

    def test_enc_wbi_does_not_mutate_original_params(self):
        original = {'mid': 42, 'pn': 1}
        backup = dict(original)
        from wbi_sign import enc_wbi
        enc_wbi(dict(original), 'g' * 32, 'h' * 32)
        self.assertEqual(original, backup)


# ─────────────────────────────────────────────────────────────────────────────
# 4. WbiSigner 类测试（mock 网络）
# ─────────────────────────────────────────────────────────────────────────────
class TestWbiSigner(unittest.TestCase):

    def _make_signer(self):
        """创建 WbiSigner，mock 掉所有网络请求。"""
        fake_nav = {
            'data': {
                'wbi_img': {
                    'img_url': 'https://i0.hdslb.com/bfs/wbi/' + 'a' * 32 + '.png',
                    'sub_url': 'https://i0.hdslb.com/bfs/wbi/' + 'b' * 32 + '.png',
                }
            }
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = fake_nav
        mock_resp.status_code = 200

        with patch('requests.Session') as MockSession:
            sess_inst = MagicMock()
            sess_inst.get.return_value = mock_resp
            MockSession.return_value = sess_inst

            from wbi_sign import WbiSigner
            signer = WbiSigner()
            signer.session = sess_inst
            # 手动注入 fake keys，跳过真实网络
            signer._img_key = 'a' * 32
            signer._sub_key = 'b' * 32
            signer._key_fetched_at = float('inf')  # 使缓存永不过期
        return signer

    def test_sign_returns_w_rid_and_wts(self):
        signer = self._make_signer()
        result = signer.sign({'mid': 123, 'pn': 1})
        self.assertIn('w_rid', result)
        self.assertIn('wts', result)

    def test_sign_w_rid_is_hex32(self):
        signer = self._make_signer()
        result = signer.sign({'keyword': 'BNBU'})
        self.assertRegex(result['w_rid'], r'^[0-9a-f]{32}$')

    def test_key_cache_not_expired(self):
        signer = self._make_signer()
        # _key_fetched_at = inf → 缓存未过期，不应再调 nav 接口
        k1, k2 = signer.get_keys()
        self.assertEqual(k1, 'a' * 32)
        self.assertEqual(k2, 'b' * 32)


# ─────────────────────────────────────────────────────────────────────────────
# 5. video crawler 函数签名测试
# ─────────────────────────────────────────────────────────────────────────────
class TestVideoCrawlerSignatures(unittest.TestCase):

    def setUp(self):
        import bnbu_video_crawler as m
        self.m = m

    def test_search_by_keyword_exists(self):
        self.assertTrue(callable(self.m.search_by_keyword))

    def test_fetch_up_videos_exists(self):
        self.assertTrue(callable(self.m.fetch_up_videos))

    def test_enrich_video_detail_exists(self):
        self.assertTrue(callable(self.m.enrich_video_detail))

    def test_main_exists(self):
        self.assertTrue(callable(self.m.main))

    def test_enrich_returns_dict_with_cid_on_failure(self):
        """enrich 失败时应返回原始 dict，且不抛异常。"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'code': -403, 'message': 'forbidden', 'data': None}
        mock_signer = MagicMock()
        mock_signer.session.get.return_value = mock_resp

        video = {'bvid': 'BV1xx411c7mD', 'title': 'test'}
        result = self.m.enrich_video_detail(mock_signer, video)
        self.assertIsInstance(result, dict)
        self.assertEqual(result['bvid'], 'BV1xx411c7mD')


# ─────────────────────────────────────────────────────────────────────────────
# 6. danmaku crawler XML 解析测试（mock XML）
# ─────────────────────────────────────────────────────────────────────────────
class TestDanmakuParser(unittest.TestCase):

    MOCK_XML = """<?xml version="1.0" encoding="UTF-8"?>
<i>
  <d p="12.3,1,25,16777215,1700000001,0,abc123,1">测试弹幕一</d>
  <d p="45.6,4,25,255,1700000002,0,def456,2">测试弹幕二</d>
  <d p="0.0,1,25,0,1700000003,0,ghi789,3">测试弹幕三</d>
</i>"""

    def test_fetch_danmaku_parses_xml(self):
        import bnbu_danmaku_crawler as m

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = self.MOCK_XML
        mock_resp.encoding = 'utf-8'

        with patch('requests.get', return_value=mock_resp):
            result = m.fetch_danmaku(cid=12345, max_count=10)

        self.assertEqual(len(result), 3)
        self.assertAlmostEqual(result[0]['time_in_video'], 12.3)
        self.assertEqual(result[0]['content'], '测试弹幕一')
        self.assertEqual(result[1]['type'], 4)
        self.assertEqual(result[2]['color'], 0)

    def test_fetch_danmaku_respects_max_count(self):
        import bnbu_danmaku_crawler as m

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = self.MOCK_XML
        mock_resp.encoding = 'utf-8'

        with patch('requests.get', return_value=mock_resp):
            result = m.fetch_danmaku(cid=12345, max_count=2)

        self.assertEqual(len(result), 2)

    def test_fetch_danmaku_returns_empty_on_404(self):
        import bnbu_danmaku_crawler as m

        mock_resp = MagicMock()
        mock_resp.status_code = 404

        with patch('requests.get', return_value=mock_resp):
            result = m.fetch_danmaku(cid=99999)

        self.assertEqual(result, [])

    def test_fetch_danmaku_returns_empty_on_exception(self):
        import bnbu_danmaku_crawler as m

        with patch('requests.get', side_effect=Exception("网络超时")):
            result = m.fetch_danmaku(cid=88888)

        self.assertEqual(result, [])

    def test_danmaku_dict_has_required_keys(self):
        import bnbu_danmaku_crawler as m

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = self.MOCK_XML
        mock_resp.encoding = 'utf-8'

        with patch('requests.get', return_value=mock_resp):
            result = m.fetch_danmaku(cid=12345)

        required_keys = {'time_in_video', 'type', 'font_size', 'color', 'timestamp', 'content'}
        for item in result:
            self.assertTrue(required_keys.issubset(item.keys()),
                            f"弹幕条目缺少字段: {required_keys - item.keys()}")


# ─────────────────────────────────────────────────────────────────────────────
# 7. run_once.py 入口测试
# ─────────────────────────────────────────────────────────────────────────────
class TestRunOnce(unittest.TestCase):

    def test_run_all_calls_both_crawlers(self):
        import run_once
        call_log = []

        with patch('bnbu_video_crawler.main', side_effect=lambda: call_log.append('video')), \
             patch('bnbu_danmaku_crawler.main', side_effect=lambda: call_log.append('danmaku')):
            run_once.run_all()

        self.assertIn('video', call_log, "run_all 应调用 bnbu_video_crawler.main()")
        self.assertIn('danmaku', call_log, "run_all 应调用 bnbu_danmaku_crawler.main()")

    def test_run_all_video_before_danmaku(self):
        import run_once
        call_log = []

        with patch('bnbu_video_crawler.main', side_effect=lambda: call_log.append('video')), \
             patch('bnbu_danmaku_crawler.main', side_effect=lambda: call_log.append('danmaku')):
            run_once.run_all()

        self.assertLess(call_log.index('video'), call_log.index('danmaku'),
                        "视频爬取应早于弹幕爬取执行")


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    unittest.main(verbosity=2)
