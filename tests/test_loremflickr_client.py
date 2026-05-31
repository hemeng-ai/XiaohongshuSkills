"""
loremflickr_client 单元测试
所有网络请求均使用 unittest.mock 隔离
"""
import os
import sys
import unittest
import tempfile
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from loremflickr_client import LoremFlickrClient, DEFAULT_KEYWORDS, FALLBACK_KEYWORDS


class TestLoremFlickrClient(unittest.TestCase):
    """测试 LoremFlickr 客户端"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.client = LoremFlickrClient(output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_init_creates_output_dir(self):
        self.assertTrue(os.path.isdir(self.tmpdir))

    def _make_mock_response(self, content_size=10000):
        """构造 mock 响应"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"\xff\xd8\xff\xe0" + b"\x00" * content_size
        return mock_resp

    @patch("loremflickr_client.requests.get")
    def test_download_single_image(self, mock_get):
        mock_get.return_value = self._make_mock_response()

        result = self.client._download_from_loremflickr(
            ["sports rehabilitation"], count=1
        )
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].endswith(".jpg"))
        self.assertTrue(os.path.exists(result[0]))

    @patch("loremflickr_client.requests.get")
    def test_download_multiple_images(self, mock_get):
        mock_get.return_value = self._make_mock_response()

        result = self.client._download_from_loremflickr(
            DEFAULT_KEYWORDS, count=2
        )
        self.assertEqual(len(result), 2)

    @patch("loremflickr_client.requests.get")
    def test_search_images_returns_empty_on_failure(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.content = b""
        mock_get.return_value = mock_resp

        result = self.client.search_images(count=2)
        self.assertEqual(len(result), 0)

    @patch("loremflickr_client.requests.get")
    def test_search_images_uses_default_keywords(self, mock_get):
        mock_get.return_value = self._make_mock_response()

        result = self.client.search_images(count=2)
        self.assertEqual(len(result), 2)
        # 验证调用了 LoremFlickr URL
        call_args = mock_get.call_args_list[0]
        self.assertIn("loremflickr.com", call_args[0][0])

    @patch("loremflickr_client.requests.get")
    def test_search_images_uses_fallback_when_needed(self, mock_get):
        """首批关键词全部失败时应启用兜底关键词"""
        # 前两次请求失败（模拟主关键词失效）
        fail_resp = MagicMock()
        fail_resp.status_code = 500
        fail_resp.content = b""

        success_resp = self._make_mock_response()

        # 两个请求都成功，所以走不到 fallback...
        # 改为：前两次失败、后续兜底成功
        mock_get.side_effect = [
            fail_resp,   # sports rehabilitation 失败
            fail_resp,   # fitness training 失败
            fail_resp,   # injury recovery 失败
            success_resp,  # fallback "fitness gym" 成功
            success_resp,  # fallback "health wellness" 成功
        ]

        result = self.client.search_images(count=2)
        self.assertEqual(len(result), 2)

    @patch("loremflickr_client.requests.get")
    def test_search_images_respects_count_limit(self, mock_get):
        mock_get.return_value = self._make_mock_response()

        result = self.client.search_images(count=3)
        # 不应该超过请求数
        self.assertLessEqual(len(result), 3)

    @patch("loremflickr_client.requests.get")
    def test_small_content_rejected(self, mock_get):
        """小于 5000 bytes 的响应应被拒绝"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"\xff\xd8" + b"\x00" * 100  # 只有 ~100 bytes
        mock_get.return_value = mock_resp

        result = self.client.search_images(count=1)
        self.assertEqual(len(result), 0)

    @patch("loremflickr_client.requests.get")
    def test_custom_keywords(self, mock_get):
        mock_get.return_value = self._make_mock_response()

        result = self.client.search_images(
            count=1,
            keywords=["custom topic", "another topic"],
        )
        self.assertEqual(len(result), 1)
        # 验证使用的第一个关键词
        call_args = mock_get.call_args_list[0]
        self.assertIn("custom,topic", call_args[0][0])


if __name__ == "__main__":
    unittest.main()
