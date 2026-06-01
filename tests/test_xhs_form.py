"""
xhs_form 单元测试
测试图文表单填充 - 所有CDP操作均mock
"""
import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_cdp import CDPClient
from xhs_auth import AuthMixin
from xhs_form import FormFillerMixin


class _TestPublisher(CDPClient, AuthMixin, FormFillerMixin):
    pass


class TestFormFiller(unittest.TestCase):

    def setUp(self):
        self.pub = _TestPublisher()
        self.mock_ws = MagicMock()
        self.pub.ws = self.mock_ws
        self.pub._msg_id = 0

    def _mock_responses(self, *responses):
        result = []
        for i, resp in enumerate(responses):
            result.append(json.dumps({"id": i + 1, "result": resp}))
        self.mock_ws.recv.side_effect = result

    def test_publish_raises_when_not_connected(self):
        self.pub.ws = None
        from xhs_utils import CDPError
        with self.assertRaises(CDPError):
            self.pub.publish(title="test", content="test", image_paths=["img.jpg"])

    def test_publish_raises_when_no_images(self):
        from xhs_utils import CDPError
        with self.assertRaises(CDPError):
            self.pub.publish(title="test", content="test", image_paths=[])

    @patch("xhs_form.time.sleep")
    def test_fill_title_rejects_overlong(self, mock_sleep):
        from xhs_utils import CDPError
        long_title = "测试" * 30
        with self.assertRaises(CDPError):
            self.pub._fill_title(long_title)

    @patch("xhs_form.time.sleep")
    def test_fill_title_accepts_valid(self, mock_sleep):
        self._mock_responses(
            {"result": {"value": True}},
            {"result": {"value": None}},
        )
        self.pub._fill_title("正常标题")


if __name__ == "__main__":
    unittest.main()
