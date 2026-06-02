"""
飞书 Bot 服务单元测试
TDD: 先写测试再实现
"""
import os
import sys
import json
import unittest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))


class TestFeishuVerification(unittest.TestCase):
    """测试飞书 URL 验证（challenge）"""

    def setUp(self):
        from feishu_bot import app, FEISHU_VERIFICATION_TOKEN
        self.client = TestClient(app)
        self.valid_token = FEISHU_VERIFICATION_TOKEN

    def test_url_verification_success(self):
        """正确的 token + challenge 应原样返回"""
        payload = {
            "type": "url_verification",
            "token": self.valid_token,
            "challenge": "test_challenge_123",
        }
        resp = self.client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("challenge"), "test_challenge_123")

    def test_url_verification_wrong_token(self):
        """错误的 token 应返回 403"""
        payload = {
            "type": "url_verification",
            "token": "wrong_token",
            "challenge": "test_challenge_123",
        }
        resp = self.client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 403)

    def test_url_verification_missing_challenge(self):
        """缺少 challenge 字段应返回 400"""
        payload = {
            "type": "url_verification",
            "token": self.valid_token,
        }
        resp = self.client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 400)


class TestCommandParsing(unittest.TestCase):
    """测试消息命令解析"""

    @patch("feishu_bot.send_feishu_message", new_callable=AsyncMock)
    @patch("feishu_bot.FEISHU_VERIFICATION_TOKEN", "test_token_v2")
    def _send_message(self, text: str, mock_send):
        """辅助：模拟发送一条飞书消息"""
        from feishu_bot import app
        client = TestClient(app)
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": "evt_001",
                "event_type": "im.message.receive_v1",
                "token": "test_token_v2",
            },
            "event": {
                "message": {
                    "message_id": "msg_001",
                    "chat_id": "oc_test_chat",
                    "content": json.dumps({"text": text}),
                },
                "sender": {
                    "sender_id": {"open_id": "ou_test_user"},
                },
            },
        }
        return client.post("/feishu/event", json=payload)

    def test_command_run_once(self):
        resp = self._send_message("跑一次")
        self.assertEqual(resp.status_code, 200)

    def test_command_status(self):
        resp = self._send_message("状态")
        self.assertEqual(resp.status_code, 200)

    def test_command_search(self):
        resp = self._send_message("搜 程序员副业")
        self.assertEqual(resp.status_code, 200)

    def test_command_help(self):
        resp = self._send_message("帮助")
        self.assertEqual(resp.status_code, 200)

    def test_unknown_command(self):
        resp = self._send_message("随机乱说")
        self.assertEqual(resp.status_code, 200)


class TestHealthCheck(unittest.TestCase):
    """测试健康检查接口"""

    def setUp(self):
        from feishu_bot import app
        self.client = TestClient(app)

    def test_health_ok(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")


class TestEdgeCases(unittest.TestCase):
    """边界场景测试"""

    @patch("feishu_bot.send_feishu_message", new_callable=AsyncMock)
    @patch("feishu_bot.FEISHU_VERIFICATION_TOKEN", "test_token_v2")
    def _send(self, text: str, mock_send):
        from feishu_bot import app
        client = TestClient(app)
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": "evt_001",
                "event_type": "im.message.receive_v1",
                "token": "test_token_v2",
            },
            "event": {
                "message": {
                    "message_id": "msg_001",
                    "chat_id": "oc_test",
                    "content": json.dumps({"text": text}),
                },
                "sender": {"sender_id": {"open_id": "ou_test"}},
            },
        }
        return client.post("/feishu/event", json=payload)

    def test_empty_message(self):
        resp = self._send("")
        self.assertEqual(resp.status_code, 200)

    def test_whitespace_message(self):
        resp = self._send("   ")
        self.assertEqual(resp.status_code, 200)

    def test_command_publish_alias(self):
        resp = self._send("发布")
        self.assertEqual(resp.status_code, 200)

    def test_command_search_alias(self):
        resp = self._send("搜索 程序员")
        self.assertEqual(resp.status_code, 200)

    def test_command_help_alias(self):
        for cmd in ["help", "命令", "菜单"]:
            resp = self._send(cmd)
            self.assertEqual(resp.status_code, 200)

    def test_non_message_event_ignored(self):
        from feishu_bot import app
        client = TestClient(app)
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": "evt_002",
                "event_type": "im.chat.member.bot.added_v1",
                "token": "test_token_v2",
            },
            "event": {},
        }
        resp = client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 200)

    def test_malformed_content_json(self):
        from feishu_bot import app
        client = TestClient(app)
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": "evt_003",
                "event_type": "im.message.receive_v1",
                "token": "test_token_v2",
            },
            "event": {
                "message": {
                    "message_id": "msg_bad",
                    "chat_id": "oc_test",
                    "content": "not valid json {{{",
                },
                "sender": {"sender_id": {"open_id": "ou_test"}},
            },
        }
        resp = client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 200)

    def test_missing_message_id(self):
        from feishu_bot import app
        client = TestClient(app)
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": "evt_004",
                "event_type": "im.message.receive_v1",
                "token": "test_token_v2",
            },
            "event": {
                "message": {
                    "chat_id": "oc_test",
                    "content": json.dumps({"text": "状态"}),
                },
                "sender": {"sender_id": {"open_id": "ou_test"}},
            },
        }
        resp = client.post("/feishu/event", json=payload)
        self.assertEqual(resp.status_code, 200)


class TestCommandRouting(unittest.TestCase):
    """测试命令路由逻辑（独立于 HTTP）"""

    def test_route_run_once(self):
        from feishu_bot import _route_command
        result = asyncio.run(_route_command("跑一次", "chat_001"))
        self.assertIsInstance(result, str)

    def test_route_status(self):
        from feishu_bot import _route_command
        result = asyncio.run(_route_command("状态", "chat_001"))
        self.assertIsInstance(result, str)

    def test_route_help(self):
        from feishu_bot import _route_command
        result = asyncio.run(_route_command("帮助", "chat_001"))
        self.assertIn("跑一次", result)

    def test_route_unknown(self):
        from feishu_bot import _route_command
        result = asyncio.run(_route_command("随便说什么", "chat_001"))
        self.assertIn("未识别", result)

    def test_route_search(self):
        from feishu_bot import _route_command
        result = asyncio.run(_route_command("搜 程序员副业", "chat_001"))
        self.assertIsInstance(result, str)


if __name__ == "__main__":
    unittest.main()
