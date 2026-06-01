"""
test_xhs_form_fill  - 验证 _fill_content 不再使用 innerHTML
而是用 execCommand insertHTML 驱动 ProseMirror
"""
import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_cdp import CDPClient
from xhs_form import FormFillerMixin


class _TestPublisher(CDPClient, FormFillerMixin):
    pass


class TestFillContentProseMirror(unittest.TestCase):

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

    def test_fill_content_does_not_use_innerHTML(self):
        import inspect
        source = inspect.getsource(self.pub._fill_content)
        self.assertNotIn("innerHTML =", source)
        self.assertNotIn(".innerHTML=", source)

    def test_fill_content_uses_execCommand_insertHTML(self):
        import inspect
        source = inspect.getsource(self.pub._fill_content)
        self.assertIn("execCommand", source)
        self.assertIn("insertHTML", source)
        self.assertIn("insertFromPaste", source)

    def test_fill_content_focuses_editor_first(self):
        import inspect
        source = inspect.getsource(self.pub._fill_content)
        self.assertIn(".focus()", source)
        self.assertIn("selectNodeContents", source)

    @patch("xhs_form.time.sleep")
    def test_fill_content_executes_without_error(self, mock_sleep):
        self._mock_responses(
            {"result": {"value": True}},
            {"result": {"value": None}},
        )
        self.pub._fill_content("第一段\n\n第二段")


if __name__ == "__main__":
    unittest.main()
