"""
xhs_utils ????
??????????
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_utils import CDPError, xhs_title_length


class TestCDPError(unittest.TestCase):
    """?? CDPError ???"""

    def test_cdp_error_is_exception(self):
        self.assertTrue(issubclass(CDPError, Exception))

    def test_cdp_error_message(self):
        err = CDPError("connection failed")
        self.assertEqual(str(err), "connection failed")

    def test_cdp_error_raiseable(self):
        with self.assertRaises(CDPError):
            raise CDPError("test error")


class TestXhsTitleLength(unittest.TestCase):
    """?? xhs_title_length - ?????????"""

    def test_pure_cjk_each_char_counts_as_one(self):
        # ???? = 1
        self.assertEqual(xhs_title_length("中文标题"), 4)

    def test_pure_ascii_each_char_counts_as_half(self):
        # ??ASCII = 0.5, ceil
        self.assertEqual(xhs_title_length("hello"), 3)  # 2.5 -> 3

    def test_mixed_cjk_and_ascii(self):
        # "Hello世界" = 5*0.5 + 2*1 = 2.5+2 = 4.5 -> 5
        self.assertEqual(xhs_title_length("Hello世界"), 5)

    def test_empty_title(self):
        self.assertEqual(xhs_title_length(""), 0)

    def test_full_width_punctuation(self):
        # full-width ， (?) > 127, counts as 1
        title = "你好，世界！"
        # ??????= 5 chars, all > 127 = 5
        self.assertEqual(xhs_title_length(title), 6)

    def test_digits_count_as_half(self):
        self.assertEqual(xhs_title_length("2024"), 2)  # 2.0

    def test_emoji_counts_as_one(self):
        # emoji > 127
        title = "😀🔥"
        self.assertGreaterEqual(xhs_title_length(title), 2)

    def test_rounding_behavior(self):
        # 3.2 -> ceil -> 4
        self.assertEqual(xhs_title_length("hello!"), 3)  # 6*0.5 = 3.0


if __name__ == "__main__":
    unittest.main()
