"""
test_xhs_cdp_events  - 验证 _send 事件缓冲和超时保护
"""
import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_cdp import CDPClient
from xhs_utils import CDPError


class TestCDPClientEvents(unittest.TestCase):

    def setUp(self):
        self.client = CDPClient()
        self.mock_ws = MagicMock()
        self.client.ws = self.mock_ws
        self.client._msg_id = 0

    def test_event_buffer_initialized(self):
        """__init__ 应初始化 _event_buffer"""
        client = CDPClient()
        self.assertEqual(client._event_buffer, [])

    def test_send_buffers_incoming_events(self):
        """收到非响应消息时应缓冲而不丢弃"""
        # 先发一个事件，再发响应
        event = json.dumps({"method": "Page.loadEventFired", "params": {}})
        response = json.dumps({"id": 1, "result": {"value": "ok"}})
        self.mock_ws.recv.side_effect = [event, response]

        result = self.client._send("Runtime.evaluate", {"expression": "1"})
        self.assertEqual(result, {"value": "ok"})
        self.assertEqual(len(self.client._event_buffer), 1)
        self.assertEqual(self.client._event_buffer[0]["method"], "Page.loadEventFired")

    def test_wait_for_cdp_event_immediate(self):
        """从已缓冲的事件中立即获取"""
        self.client._event_buffer = [
            {"method": "Page.fileChooserOpened", "params": {"backendNodeId": 123}}
        ]
        result = self.client._wait_for_cdp_event("Page.fileChooserOpened", timeout_seconds=1)
        self.assertIsNotNone(result)
        self.assertEqual(result["backendNodeId"], 123)
        self.assertEqual(len(self.client._event_buffer), 0)

    def test_wait_for_cdp_event_from_stream(self):
        """从 WebSocket 流中获取事件"""
        event = json.dumps({"method": "Page.fileChooserOpened", "params": {"backendNodeId": 456}})
        self.mock_ws.recv.return_value = event

        result = self.client._wait_for_cdp_event("Page.fileChooserOpened", timeout_seconds=1)
        self.assertIsNotNone(result)
        self.assertEqual(result["backendNodeId"], 456)

    def test_wait_for_cdp_event_timeout(self):
        """超时时返回 None"""
        self.mock_ws.recv.side_effect = TimeoutError
        result = self.client._wait_for_cdp_event("Page.fileChooserOpened", timeout_seconds=0.1)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
