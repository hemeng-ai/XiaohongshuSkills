"""
wanxiang_client 单元测试
所有网络请求均使用 unittest.mock 隔离
"""
import os
import sys
import json
import unittest
import tempfile
from unittest.mock import patch, MagicMock

# 确保模块可导入
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from wanxiang_client import WanxiangClient, WANXIANG_MODEL, WANXIANG_ENDPOINT


class TestWanxiangClientInit(unittest.TestCase):
    """测试初始化"""

    def test_init_creates_output_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output = os.path.join(tmpdir, "images")
            WanxiangClient(api_key="test-key", output_dir=output)
            self.assertTrue(os.path.isdir(output))

    def test_empty_api_key_skips_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            client = WanxiangClient(api_key="", output_dir=tmpdir)
            result = client.generate_main_image("测试标题")
            self.assertIsNone(result)


class TestBuildPrompt(unittest.TestCase):
    """测试提示词构建"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.client = WanxiangClient(api_key="test-key", output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_prompt_contains_keywords(self):
        prompt = self.client._build_prompt("运动康复训练指南", "帮助恢复")
        self.assertIn("小红书封面图", prompt)
        self.assertIn("运动康复训练指南", prompt)

    def test_prompt_strips_emoji(self):
        prompt = self.client._build_prompt("🏃运动🏋️健身💪", "")
        self.assertNotIn("🏃", prompt)
        self.assertNotIn("🏋️", prompt)

    def test_prompt_truncates_long_title(self):
        long_title = "运动康复训练指南入门到精通完整教程" * 10
        prompt = self.client._build_prompt(long_title, "")
        # 标题截断到60字符
        self.assertLessEqual(len(prompt), 200)


class TestParseResponse(unittest.TestCase):
    """测试 API 响应解析"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.client = WanxiangClient(api_key="test-key", output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_parse_v2_response_returns_image_url(self):
        """V2 同步API 标准响应"""
        data = {
            "output": {
                "choices": [{
                    "message": {
                        "content": [{"image": "https://example.com/result.jpg"}]
                    }
                }]
            }
        }
        result = self.client._parse_response(data)
        self.assertEqual(result, "https://example.com/result.jpg")

    def test_parse_v2_response_returns_base64(self):
        """V2 同步API 返回 base64"""
        data = {
            "output": {
                "choices": [{
                    "message": {
                        "content": [{"image": "aGVsbG8gd29ybGQ="}]
                    }
                }]
            }
        }
        result = self.client._parse_response(data)
        self.assertEqual(result, "aGVsbG8gd29ybGQ=")

    def test_parse_empty_choices_returns_none(self):
        data = {"output": {"choices": []}}
        result = self.client._parse_response(data)
        self.assertIsNone(result)

    def test_parse_missing_image_field_returns_none(self):
        data = {
            "output": {
                "choices": [{"message": {"content": [{"text": "no image"}]}}]
            }
        }
        result = self.client._parse_response(data)
        self.assertIsNone(result)

    def test_parse_empty_content_returns_none(self):
        data = {
            "output": {
                "choices": [{"message": {"content": []}}]
            }
        }
        result = self.client._parse_response(data)
        self.assertIsNone(result)


class TestDownloadImage(unittest.TestCase):
    """测试图片下载"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.client = WanxiangClient(api_key="test-key", output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_download_base64(self):
        import base64
        # 需要足够长的数据使 len > 200，否则会被当作 URL 处理
        img_data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 300
        b64_str = base64.b64encode(img_data).decode()
        filepath = os.path.join(self.tmpdir, "test_base64.jpg")
        result = self.client._download_image(b64_str, filepath)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(filepath))

    @patch("wanxiang_client.requests.get")
    def test_download_url_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"\xff\xd8\xff\xe0" + b"\x00" * 2000  # 伪 JPEG
        mock_get.return_value = mock_resp

        filepath = os.path.join(self.tmpdir, "test_url.jpg")
        result = self.client._download_image("https://example.com/img.jpg", filepath)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(filepath))

    @patch("wanxiang_client.requests.get")
    def test_download_url_small_content_fails(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"tiny"  # < 1000 bytes
        mock_get.return_value = mock_resp

        filepath = os.path.join(self.tmpdir, "test_fail.jpg")
        result = self.client._download_image("https://example.com/img.jpg", filepath)
        self.assertFalse(result)


class TestCallApi(unittest.TestCase):
    """测试 API 调用（mock 网络）"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.client = WanxiangClient(api_key="test-key", output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    @patch("wanxiang_client.requests.post")
    def test_api_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "output": {
                "choices": [{
                    "message": {
                        "content": [{"image": "https://example.com/ai.jpg"}]
                    }
                }]
            }
        }
        mock_post.return_value = mock_resp
        result = self.client._call_api("测试提示词")
        self.assertEqual(result, "https://example.com/ai.jpg")

    @patch("wanxiang_client.requests.post")
    def test_api_http_error(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.json.return_value = {"message": "Invalid parameter"}
        mock_post.return_value = mock_resp
        result = self.client._call_api("测试提示词")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
