"""
xhs_cdp ????
?? CDPClient ????/???? - ??????? mock
"""
import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_cdp import CDPClient
from xhs_utils import CDPError


class TestCDPClientInit(unittest.TestCase):
    """?? CDPClient ???"""

    def test_default_init(self):
        client = CDPClient()
        self.assertEqual(client.host, "127.0.0.1")
        self.assertEqual(client.port, 9222)
        self.assertIsNone(client.ws)
        self.assertEqual(client._msg_id, 0)

    def test_custom_host_port(self):
        client = CDPClient(host="192.168.1.1", port=9999)
        self.assertEqual(client.host, "192.168.1.1")
        self.assertEqual(client.port, 9999)


class TestCDPClientTargets(unittest.TestCase):
    """?? CDP target ?????"""

    def setUp(self):
        self.client = CDPClient()

    @patch("xhs_cdp.requests.get")
    def test_get_targets_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {"type": "page", "url": "about:blank", "webSocketDebuggerUrl": "ws://..."}
        ]
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        targets = self.client._get_targets()
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["type"], "page")

    @patch("xhs_cdp.requests.get")
    def test_get_targets_retries_on_failure(self, mock_get):
        """???????????????"""
        mock_fail = MagicMock()
        mock_fail.raise_for_status.side_effect = Exception("connection refused")
        mock_success = MagicMock()
        mock_success.json.return_value = [{"type": "page", "webSocketDebuggerUrl": "ws://..."}]
        mock_success.raise_for_status = MagicMock()
        mock_get.side_effect = [mock_fail, mock_success]

        # We need to also patch ensure_chrome to avoid actual Chrome launch
        with patch("chrome_launcher.ensure_chrome"):
            targets = self.client._get_targets()
        self.assertEqual(len(targets), 1)

    @patch("xhs_cdp.requests.get")
    def test_get_targets_failure_raises(self, mock_get):
        """???????? CDPError"""
        mock_get.side_effect = Exception("connection refused")
        with patch("chrome_launcher.ensure_chrome"):
            with self.assertRaises(CDPError):
                self.client._get_targets()

    @patch("xhs_cdp.requests.get")
    @patch("xhs_cdp.requests.put")
    def test_find_or_create_new_tab(self, mock_put, mock_get):
        """???? tab ???? tab"""
        mock_get.return_value.json.return_value = [{"type": "page", "url": "about:blank", "webSocketDebuggerUrl": "ws://old"}]
        mock_get.return_value.raise_for_status = MagicMock()
        mock_put.return_value.ok = True
        mock_put.return_value.json.return_value = {"webSocketDebuggerUrl": "ws://new"}

        ws_url = self.client._find_or_create_tab(
            target_url_prefix="https://example.com",
            new_tab_url="https://example.com/new",
        )
        self.assertEqual(ws_url, "ws://new")


class TestCDPClientConnect(unittest.TestCase):
    """?? WebSocket ??"""

    def setUp(self):
        self.client = CDPClient()

    @patch("xhs_cdp.requests.put")
    @patch("xhs_cdp.requests.get")
    @patch("xhs_cdp.ws_client.connect")
    def test_connect_success(self, mock_ws, mock_get, mock_put):
        mock_get.return_value.json.return_value = [{"type": "page", "url": "about:blank", "webSocketDebuggerUrl": "ws://test"}]
        mock_get.return_value.raise_for_status = MagicMock()
        mock_put.return_value.ok = True
        mock_put.return_value.json.return_value = {"webSocketDebuggerUrl": "ws://test"}
        mock_ws.return_value = MagicMock()

        self.client.connect()
        self.assertIsNotNone(self.client.ws)

    def test_disconnect(self):
        mock_ws = MagicMock()
        self.client.ws = mock_ws
        self.client.disconnect()
        mock_ws.close.assert_called_once()
        self.assertIsNone(self.client.ws)

    def test_disconnect_when_not_connected(self):
        self.client.ws = None
        self.client.disconnect()  # ?????


class TestCDPClientSend(unittest.TestCase):
    """?? CDP ????/??"""

    def setUp(self):
        self.client = CDPClient()
        self.mock_ws = MagicMock()
        self.client.ws = self.mock_ws

    def test_send_not_connected_raises(self):
        self.client.ws = None
        with self.assertRaises(CDPError):
            self.client._send("Page.navigate")

    def test_send_and_receive(self):
        """???????????"""
        response = json.dumps({"id": 1, "result": {"value": "ok"}})
        self.mock_ws.recv.return_value = response

        result = self.client._send("Runtime.evaluate", {"expression": "1+1"})
        self.assertEqual(result, {"value": "ok"})
        self.mock_ws.send.assert_called_once()

    def test_send_cdp_error(self):
        """CDP ?? error ???? CDPError"""
        response = json.dumps({"id": 1, "error": {"message": "something went wrong"}})
        self.mock_ws.recv.return_value = response

        with self.assertRaises(CDPError):
            self.client._send("Bad.method")

    def test_evaluate_returns_value(self):
        response = json.dumps({"id": 1, "result": {"result": {"value": "hello"}}})
        self.mock_ws.recv.return_value = response

        value = self.client._evaluate("'hello'")
        self.assertEqual(value, "hello")

    def test_evaluate_js_error(self):
        response = json.dumps({"id": 1, "result": {"result": {"subtype": "error", "description": "ReferenceError: x is not defined"}}})
        self.mock_ws.recv.return_value = response

        with self.assertRaises(CDPError):
            self.client._evaluate("undefinedVar")

    def test_navigate(self):
        """_navigate sends Page.enable + Page.navigate, so two responses needed"""
        response1 = json.dumps({"id": 1, "result": {}})
        response2 = json.dumps({"id": 2, "result": {}})
        self.mock_ws.recv.side_effect = [response1, response2]

        with patch("xhs_cdp.time.sleep"):
            self.client._navigate("https://example.com")

    def test_msg_id_increments(self):
        response1 = json.dumps({"id": 1, "result": {}})
        response2 = json.dumps({"id": 2, "result": {}})
        self.mock_ws.recv.side_effect = [response1, response2]

        self.client._send("Method.one")
        self.client._send("Method.two")
        self.assertEqual(self.client._msg_id, 2)


if __name__ == "__main__":
    unittest.main()
