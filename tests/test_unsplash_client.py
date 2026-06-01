"""
Unsplash API 客户端单元测试
"""
import os
import json
import unittest
from unittest.mock import patch, MagicMock
from unsplash_client import UnsplashClient, DEFAULT_KEYWORDS, FALLBACK_KEYWORDS


class TestUnsplashClientInit(unittest.TestCase):
    """测试 UnsplashClient 初始化"""

    def test_init_creates_output_dir(self):
        client = UnsplashClient(access_key="test_key", output_dir="/tmp/test_unsplash")
        self.assertEqual(client.access_key, "test_key")

    def test_is_available_with_valid_key(self):
        client = UnsplashClient(access_key="a" * 20, output_dir="/tmp/x")
        self.assertTrue(client.is_available())

    def test_is_available_with_invalid_key(self):
        client = UnsplashClient(access_key="", output_dir="/tmp/x")
        self.assertFalse(client.is_available())


class TestSearchImages(unittest.TestCase):
    """测试 search_images 搜图流程"""

    def setUp(self):
        self.client = UnsplashClient(access_key="test_key_12345", output_dir="/tmp/unsplash_test")

    @patch.object(UnsplashClient, '_search_photos')
    @patch.object(UnsplashClient, '_download_photo')
    def test_all_success(self, mock_download, mock_search):
        """所有关键词都有结果"""
        mock_search.return_value = [{"id": "1"}, {"id": "2"}]
        mock_download.side_effect = ["/tmp/img1.jpg", "/tmp/img2.jpg"]

        result = self.client.search_images(count=2, keywords=["code"])
        self.assertEqual(len(result), 2)

    @patch.object(UnsplashClient, '_search_photos')
    @patch.object(UnsplashClient, '_download_photo')
    def test_primary_insufficient_fallback_kicks_in(self, mock_download, mock_search):
        """主关键词不够，兜底关键词补上"""
        # 第一个关键词返回空
        mock_search.side_effect = [
            [],  # 主关键词无结果
            [{"id": "99"}, {"id": "100"}],  # 兜底关键词有结果
        ]
        mock_download.side_effect = ["/tmp/f1.jpg", "/tmp/f2.jpg"]

        result = self.client.search_images(count=2, keywords=["rare_thing_xyz"])
        self.assertEqual(len(result), 2)

    @patch.object(UnsplashClient, '_search_photos')
    @patch.object(UnsplashClient, '_download_photo')
    def test_extra_keywords_used(self, mock_download, mock_search):
        """extra_keywords 被使用"""
        mock_search.side_effect = [
            [{"id": "1"}],   # 主关键词返回1个
            [{"id": "2"}],   # extra 关键词返回1个
        ]
        mock_download.side_effect = ["/tmp/a.jpg", "/tmp/b.jpg"]

        result = self.client.search_images(
            count=2, keywords=["code"], extra_keywords=["design"]
        )
        self.assertEqual(len(result), 2)

    @patch.object(UnsplashClient, '_search_photos')
    @patch.object(UnsplashClient, '_download_photo')
    def test_returns_at_most_count(self, mock_download, mock_search):
        """返回数量不超过 count"""
        mock_search.return_value = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
        mock_download.side_effect = ["/tmp/1.jpg", "/tmp/2.jpg", "/tmp/3.jpg"]

        result = self.client.search_images(count=2, keywords=["code"])
        self.assertEqual(len(result), 2)

    @patch.object(UnsplashClient, '_search_photos')
    @patch.object(UnsplashClient, '_download_photo')
    def test_empty_result_returns_empty_list(self, mock_download, mock_search):
        """所有关键词都没结果"""
        mock_search.return_value = []
        mock_download.side_effect = []

        result = self.client.search_images(count=2, keywords=["impossible_xyz_123"])
        self.assertEqual(len(result), 0)

    def test_uses_default_keywords_when_none_provided(self):
        """未传入关键词时使用默认关键词"""
        with patch.object(self.client, '_search_and_download') as mock_sd:
            mock_sd.return_value = ["/tmp/x.jpg"]
            self.client.search_images(count=1)
            # 验证 _search_and_download 被调用时传入了默认关键词
            call_args = mock_sd.call_args[0]
            self.assertEqual(call_args[0], DEFAULT_KEYWORDS)


class TestDownloadPhoto(unittest.TestCase):
    """测试 _download_photo"""

    def setUp(self):
        self.client = UnsplashClient(access_key="test", output_dir="/tmp/unsplash_dl")

    @patch('unsplash_client.requests.get')
    @patch('unsplash_client.time.sleep', return_value=None)
    def test_download_success(self, mock_sleep, mock_get):
        """成功下载一张图片"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"x" * 10000
        mock_get.return_value = mock_resp

        photo = {
            "id": "abc123",
            "urls": {"regular": "https://images.unsplash.com/photo-abc"},
            "user": {"name": "Test Author"},
        }
        path = self.client._download_photo(photo, "test_kw")
        self.assertIsNotNone(path)
        self.assertTrue(path.endswith(".jpg"))

        # 清理测试文件
        if path and os.path.exists(path):
            os.remove(path)

    @patch('unsplash_client.requests.get')
    @patch('unsplash_client.time.sleep', return_value=None)
    def test_small_content_rejected(self, mock_sleep, mock_get):
        """内容太小（<5KB）被拒绝"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"x" * 100  # too small
        mock_get.return_value = mock_resp

        photo = {
            "id": "test",
            "urls": {"regular": "https://example.com/small.jpg"},
        }
        path = self.client._download_photo(photo, "test")
        self.assertIsNone(path)

    @patch('unsplash_client.requests.get')
    @patch('unsplash_client.time.sleep', return_value=None)
    def test_missing_url_returns_none(self, mock_sleep, mock_get):
        """图片没有 regular URL"""
        photo = {"id": "test", "urls": {}}
        path = self.client._download_photo(photo, "test")
        self.assertIsNone(path)
        mock_get.assert_not_called()


class TestSearchPhotos(unittest.TestCase):
    """测试 _search_photos API 调用"""

    def setUp(self):
        self.client = UnsplashClient(access_key="test_key", output_dir="/tmp/x")

    @patch('unsplash_client.requests.get')
    def test_api_success(self, mock_get):
        """API 正常返回"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "total": 100,
            "results": [
                {"id": "1", "urls": {"regular": "http://x.com/1.jpg"}},
                {"id": "2", "urls": {"regular": "http://x.com/2.jpg"}},
            ],
        }
        mock_get.return_value = mock_resp

        results = self.client._search_photos("code", per_page=2)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["id"], "1")

    @patch('unsplash_client.requests.get')
    def test_api_http_error(self, mock_get):
        """API 返回 HTTP 错误"""
        mock_get.side_effect = Exception("HTTP 500")

        with self.assertRaises(Exception):
            self.client._search_photos("code")


if __name__ == "__main__":
    unittest.main()
