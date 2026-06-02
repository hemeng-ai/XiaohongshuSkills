"""
xhs_interact 互动模块测试

对 XHSInteractMixin 的所有交互方法做单元测试：
- 参数校验（空值应抛异常）
- 导航到正确的 URL
- eval 中使用正确的 JS 选择器
- 返回值结构

所有 CDP 操作均通过 mock 隔离。
"""
import json
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
from xhs_cdp import CDPClient
from xhs_utils import CDPError
from xhs_interact import XHSInteractMixin
from feed_explorer import make_feed_detail_url


VALID_FEED_ID = "68e29d400000000005013a77"
VALID_XSEC = "ABt_sW8wyqYmT68QOmu2mdYURZw8tpj0OcEsJM-BF9QpM="


class _TestPublisher(CDPClient, XHSInteractMixin):
    pass


def _make_mock_publisher():
    pub = _TestPublisher()
    pub.ws = MagicMock()
    pub._navigate = MagicMock()
    pub._evaluate = MagicMock()
    return pub


class TestParamValidation(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    def test_post_comment_empty_feed_id(self):
        with self.assertRaises(CDPError):
            self.pub.post_comment_to_feed("", VALID_XSEC, "hello")

    def test_post_comment_empty_xsec(self):
        with self.assertRaises(CDPError):
            self.pub.post_comment_to_feed(VALID_FEED_ID, "", "hello")

    def test_post_comment_empty_content(self):
        with self.assertRaises(CDPError):
            self.pub.post_comment_to_feed(VALID_FEED_ID, VALID_XSEC, "")

    def test_respond_comment_no_target(self):
        with self.assertRaises(CDPError):
            self.pub.respond_comment(VALID_FEED_ID, VALID_XSEC, "reply")

    def test_respond_comment_empty_content(self):
        with self.assertRaises(CDPError):
            self.pub.respond_comment(VALID_FEED_ID, VALID_XSEC, "", comment_id="c1")

    def test_upvote_empty_feed_id(self):
        with self.assertRaises(CDPError):
            self.pub.note_upvote("", VALID_XSEC)

    def test_upvote_empty_xsec(self):
        with self.assertRaises(CDPError):
            self.pub.note_upvote(VALID_FEED_ID, "")

    def test_bookmark_empty_feed_id(self):
        with self.assertRaises(CDPError):
            self.pub.note_bookmark("", VALID_XSEC)

    def test_profile_snapshot_empty_user_id(self):
        with self.assertRaises(CDPError):
            self.pub.profile_snapshot("")

    def test_notes_from_profile_empty_user_id(self):
        with self.assertRaises(CDPError):
            self.pub.notes_from_profile("")


class TestPostComment(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_navigates_to_correct_url(self, mock_sleep):
        self.pub._evaluate.side_effect = ["scrolled", "comment_input", "btn:send"]
        result = self.pub.post_comment_to_feed(VALID_FEED_ID, VALID_XSEC, "hello")
        expected = make_feed_detail_url(VALID_FEED_ID, VALID_XSEC)
        self.pub._navigate.assert_called_once_with(expected)
        self.assertTrue(result["success"])

    @patch('xhs_interact.time.sleep')
    def test_raises_when_input_not_found(self, mock_sleep):
        self.pub._evaluate.side_effect = ["scrolled", ""]
        with self.assertRaises(CDPError):
            self.pub.post_comment_to_feed(VALID_FEED_ID, VALID_XSEC, "test")

    @patch('xhs_interact.time.sleep')
    def test_raises_when_button_not_found(self, mock_sleep):
        self.pub._evaluate.side_effect = ["scrolled", "comment_input", ""]
        with self.assertRaises(CDPError):
            self.pub.post_comment_to_feed(VALID_FEED_ID, VALID_XSEC, "test")


class TestRespondComment(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_by_comment_id(self, mock_sleep):
        self.pub._evaluate.return_value = "REPLIED"
        result = self.pub.respond_comment(VALID_FEED_ID, VALID_XSEC, "reply", comment_id="cmt_1")
        self.assertTrue(result["success"])

    @patch('xhs_interact.time.sleep')
    def test_by_author(self, mock_sleep):
        self.pub._evaluate.return_value = "REPLIED"
        result = self.pub.respond_comment(VALID_FEED_ID, VALID_XSEC, "reply", comment_author="Alice")
        self.assertTrue(result["success"])

    @patch('xhs_interact.time.sleep')
    def test_comment_not_found_raises(self, mock_sleep):
        self.pub._evaluate.return_value = "COMMENT_NOT_FOUND"
        with self.assertRaises(CDPError):
            self.pub.respond_comment(VALID_FEED_ID, VALID_XSEC, "reply", comment_id="nope")


class TestUpvote(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_upvote_success(self, mock_sleep):
        self.pub._evaluate.return_value = "clicked:like"
        result = self.pub.note_upvote(VALID_FEED_ID, VALID_XSEC)
        self.assertTrue(result["success"])
        self.assertEqual(result["action"], "upvote")

    @patch('xhs_interact.time.sleep')
    def test_unvote_success(self, mock_sleep):
        self.pub._evaluate.return_value = "clicked:unlike"
        result = self.pub.note_unvote(VALID_FEED_ID, VALID_XSEC)
        self.assertTrue(result["success"])

    @patch('xhs_interact.time.sleep')
    def test_button_not_found_raises(self, mock_sleep):
        self.pub._evaluate.return_value = ""
        with self.assertRaises(CDPError):
            self.pub.note_upvote(VALID_FEED_ID, VALID_XSEC)


class TestBookmark(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_bookmark_success(self, mock_sleep):
        self.pub._evaluate.return_value = "clicked:collect"
        result = self.pub.note_bookmark(VALID_FEED_ID, VALID_XSEC)
        self.assertTrue(result["success"])

    @patch('xhs_interact.time.sleep')
    def test_unbookmark_success(self, mock_sleep):
        self.pub._evaluate.return_value = "clicked:uncollect"
        result = self.pub.note_unbookmark(VALID_FEED_ID, VALID_XSEC)
        self.assertTrue(result["success"])


class TestContentData(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_parses_table(self, mock_sleep):
        self.pub._evaluate.return_value = json.dumps([
            ["Title", "Views", "Likes"],
            ["Post A", "1000", "50"],
            ["Post B", "2000", "80"],
        ])
        result = self.pub.content_data()
        self.assertEqual(result["headers"], ["Title", "Views", "Likes"])
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["rows"][0]["Title"], "Post A")

    @patch('xhs_interact.time.sleep')
    def test_empty_table(self, mock_sleep):
        self.pub._evaluate.return_value = "[]"
        result = self.pub.content_data()
        self.assertEqual(result["headers"], [])
        self.assertEqual(result["rows"], [])

    @patch('xhs_interact.time.sleep')
    def test_csv_export_no_crash(self, mock_sleep):
        self.pub._evaluate.return_value = json.dumps([
            ["Title", "Views"],
            ["Post X", "300"],
        ])
        with patch('builtins.open', create=True):
            result = self.pub.content_data(csv_file="test.csv")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["Title"], "Post X")


class TestNotificationMentions(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_extracts_mentions(self, mock_sleep):
        self.pub._evaluate.return_value = json.dumps([
            {"text": "mention 1", "index": 0},
            {"text": "mention 2", "index": 1},
        ])
        result = self.pub.get_notification_mentions()
        self.assertEqual(result["count"], 2)

    @patch('xhs_interact.time.sleep')
    def test_empty_mentions(self, mock_sleep):
        self.pub._evaluate.return_value = "[]"
        result = self.pub.get_notification_mentions()
        self.assertEqual(result["count"], 0)


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.pub = _make_mock_publisher()

    @patch('xhs_interact.time.sleep')
    def test_snapshot_extracts_info(self, mock_sleep):
        self.pub._evaluate.return_value = json.dumps({
            "name": "TestUser",
            "description": "A bio",
        })
        result = self.pub.profile_snapshot("user123")
        self.assertEqual(result["name"], "TestUser")

    @patch('xhs_interact.time.sleep')
    def test_notes_from_profile_returns_list(self, mock_sleep):
        self.pub._evaluate.return_value = json.dumps([
            {"id": "n1", "url": "/explore/n1", "title": "Note 1"},
        ])
        notes = self.pub.notes_from_profile("user123", limit=10)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["id"], "n1")


if __name__ == '__main__':
    unittest.main()
