"""
xhs_auth ????
???????Cookie????????? - ??CDP???mock
"""
import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_cdp import CDPClient
from xhs_auth import AuthMixin


class _TestPublisher(CDPClient, AuthMixin):
    """????????"""
    pass


class TestAuth(unittest.TestCase):
    """?? AuthMixin"""

    def setUp(self):
        self.pub = _TestPublisher()
        self.mock_ws = MagicMock()
        self.pub.ws = self.mock_ws

    def _mock_recv(self, *responses):
        """Helper: ????mock CDP??"""
        result = []
        for i, resp in enumerate(responses):
            result.append(json.dumps({"id": i + 1, "result": resp}))
        self.mock_ws.recv.side_effect = result

    def test_check_login_logged_in(self):
        self._mock_recv({}, {}, {"result": {"value": "https://creator.xiaohongshu.com/publish/publish"}})
        with patch("xhs_auth.time.sleep"):
            result = self.pub.check_login()
        self.assertTrue(result)

    def test_check_login_not_logged_in(self):
        self._mock_recv({}, {}, {"result": {"value": "https://creator.xiaohongshu.com/login?redirect=..."}})
        with patch("xhs_auth.time.sleep"):
            result = self.pub.check_login()
        self.assertFalse(result)

    def test_clear_cookies(self):
        self._mock_recv({}, {}, {}, {})
        self.pub.clear_cookies()
        self.assertEqual(self.mock_ws.send.call_count, 4)

    def test_open_login_page_not_logged_in(self):
        self._mock_recv({}, {}, {"result": {"value": "https://creator.xiaohongshu.com/login"}})
        with patch("xhs_auth.time.sleep"):
            self.pub.open_login_page()

    def test_open_login_page_already_logged_in(self):
        self._mock_recv(
            {}, {},
            {"result": {"value": "https://creator.xiaohongshu.com/publish/publish"}},
            {}, {},
        )
        with patch("xhs_auth.time.sleep"):
            self.pub.open_login_page()


if __name__ == "__main__":
    unittest.main()
