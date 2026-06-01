"""
selectors ????
??????????????
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from xhs_selectors import (
    CDP_HOST,
    CDP_PORT,
    XHS_CREATOR_URL,
    XHS_HOME_URL,
    XHS_LOGIN_CHECK_URL,
    SELECTORS,
    PAGE_LOAD_WAIT,
    TAB_CLICK_WAIT,
    UPLOAD_WAIT,
    ACTION_INTERVAL,
    AUTO_FORMAT_WAIT,
    TEMPLATE_WAIT,
    MAX_TITLE_LENGTH,
)


class TestSelectorsConstants(unittest.TestCase):
    """????????????"""

    def test_cdp_host_and_port(self):
        self.assertEqual(CDP_HOST, "127.0.0.1")
        self.assertEqual(CDP_PORT, 9222)
        self.assertIsInstance(CDP_PORT, int)

    def test_xhs_urls_are_strings(self):
        self.assertIsInstance(XHS_CREATOR_URL, str)
        self.assertIsInstance(XHS_HOME_URL, str)
        self.assertIsInstance(XHS_LOGIN_CHECK_URL, str)
        self.assertTrue(XHS_CREATOR_URL.startswith("https://"))
        self.assertTrue(XHS_HOME_URL.startswith("https://"))

    def test_selectors_is_dict_with_required_keys(self):
        required_keys = [
            "image_text_tab",
            "image_text_tab_text",
            "upload_input",
            "upload_input_alt",
            "title_input",
            "title_input_alt",
            "content_editor",
            "content_editor_alt",
            "publish_button",
            "publish_button_alt",
            "schedule_toggle_text",
            "schedule_confirm_text",
            "login_indicator",
            "long_article_tab_text",
            "new_creation_btn_text",
            "long_title_input",
            "auto_format_btn_text",
            "next_step_btn_text",
            "template_card",
        ]
        for key in required_keys:
            self.assertIn(key, SELECTORS, f"??????: {key}")
            self.assertIsInstance(SELECTORS[key], str)
            self.assertGreater(len(SELECTORS[key]), 0,
                               f"??? {key} ??????")

    def test_timing_constants_are_positive_numbers(self):
        timing_vars = {
            "PAGE_LOAD_WAIT": PAGE_LOAD_WAIT,
            "TAB_CLICK_WAIT": TAB_CLICK_WAIT,
            "UPLOAD_WAIT": UPLOAD_WAIT,
            "ACTION_INTERVAL": ACTION_INTERVAL,
            "AUTO_FORMAT_WAIT": AUTO_FORMAT_WAIT,
            "TEMPLATE_WAIT": TEMPLATE_WAIT,
        }
        for name, value in timing_vars.items():
            with self.subTest(name=name):
                self.assertGreater(value, 0, f"{name} ??? 0")
                self.assertIsInstance(value, (int, float))

    def test_max_title_length(self):
        self.assertIsInstance(MAX_TITLE_LENGTH, int)
        self.assertEqual(MAX_TITLE_LENGTH, 20)


if __name__ == "__main__":
    unittest.main()
