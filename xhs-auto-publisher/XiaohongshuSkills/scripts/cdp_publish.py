"""
CDP-based Xiaohongshu publisher.

Connects to a Chrome instance via Chrome DevTools Protocol to automate
publishing articles on Xiaohongshu (RED) creator center.

CLI usage:
    # Basic commands (image-text mode)
    python cdp_publish.py check-login [--headless] [--account NAME]
    python cdp_publish.py fill --title "标题" --content "正文" --images img1.jpg [--headless] [--account NAME]
    python cdp_publish.py publish --title "标题" --content "正文" --images img1.jpg [--headless] [--account NAME]
    python cdp_publish.py click-publish [--headless] [--account NAME]

    # Long article mode
    python cdp_publish.py long-article --title "标题" --content "正文" [--images img1.jpg] [--account NAME]
    python cdp_publish.py click-next-step [--account NAME]

    # Account management
    python cdp_publish.py login [--account NAME]           # open browser for QR login
    python cdp_publish.py re-login [--account NAME]        # clear cookies and re-login same account
    python cdp_publish.py switch-account [--account NAME]  # clear cookies + open login for new account
    python cdp_publish.py list-accounts                    # list all configured accounts
    python cdp_publish.py add-account NAME [--alias ALIAS] # add a new account
    python cdp_publish.py remove-account NAME              # remove an account

Library usage:
    from cdp_publish import XiaohongshuPublisher

    publisher = XiaohongshuPublisher()
    publisher.connect()
    publisher.check_login()
    publisher.publish(
        title="Article title",
        content="Article body text",
        image_paths=["/path/to/img1.jpg", "/path/to/img2.jpg"],
    )
"""

import json
import os
import random
import time
import sys
from typing import Any

# Ensure UTF-8 output on Windows consoles
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import requests
import websockets.sync.client as ws_client

# ---------------------------------------------------------------------------
# Configuration - centralised selectors and URLs for easy maintenance
# Import extracted constants and utilities (see xhs_selectors.py / xhs_utils.py)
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
from xhs_utils import CDPError, xhs_title_length
from xhs_cdp import CDPClient
from xhs_auth import AuthMixin
from xhs_form import FormFillerMixin
from xhs_long_form import LongArticleMixin
from feed_explorer import FeedExplorer, make_search_url, FEED_DETAIL_URL_TEMPLATE
from xhs_interact import XHSInteractMixin

class XiaohongshuPublisher(CDPClient, AuthMixin, FormFillerMixin, LongArticleMixin, XHSInteractMixin):
    """Automates publishing to Xiaohongshu via CDP."""

    def _get_feed_explorer(self) -> FeedExplorer:
        """Create a FeedExplorer instance wired to this CDP session."""
        return FeedExplorer(
            evaluate=self._evaluate,
            sleep=lambda s, minimum_seconds=0.2: time.sleep(s),
            move_mouse=None,
            click_mouse=None,
        )

    def search_feeds(self, keyword: str) -> dict:
        """Navigate to search page and extract feed list.

        Returns a dict with 'feeds' key containing list of feed items.
        """
        import urllib.parse
        search_url = make_search_url(keyword)
        print(f"[搜索] 跳转: {search_url}")
        self._navigate(search_url)
        wait_s = random.uniform(3, 5)
        print(f"[搜索] 等待 {wait_s:.1f}s（模拟人工节奏）...")
        time.sleep(wait_s)

        explorer = self._get_feed_explorer()
        feeds = explorer.search_feeds(keyword)

        print(f"[搜索] 提取到 {len(feeds)} 条笔记")
        return {"feeds": feeds}

    def get_feed_detail(self, feed_id: str, xsec_token: str) -> dict | None:
        """Navigate to feed detail page and extract content.

        Returns dict with title, content/desc, or None if extraction fails.
        """
        detail_url = FEED_DETAIL_URL_TEMPLATE.format(feed_id=feed_id, xsec_token=xsec_token)
        print(f"[详情] 跳转: {detail_url}")
        self._navigate(detail_url)
        wait_s = random.uniform(3, 5)
        print(f"[详情] 等待 {wait_s:.1f}s（页面渲染 + 模拟人工）...")
        time.sleep(wait_s)

        explorer = self._get_feed_explorer()
        try:
            detail = explorer.get_feed_detail(feed_id)
            return detail
        except Exception as e:
            print(f"[详情] 提取失败: {e}")
            return None

    def _activate_schedule_toggle(self, post_time: str) -> bool:
        """激活定时发布开关并设置时间。

        精确DOM选择器：
        - 开关: .custom-switch-card（在 .post-time-switch-container 内）
        - 时间: .date-picker-container .d-datepicker--color-text-title
        - 按钮: .xhs-publish-btn [submit-text="定时发布"]

        流程: 滚动到底 → 点击开关 → 等时间选择器出现 → 填时间
        """
        import json as _json
        import re

        print(f"[cdp_publish] 设置定时发布时间: {post_time}")

        time_match = re.match(r"(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", post_time)
        date_part = time_match.group(1) if time_match else post_time
        time_part = time_match.group(2) if time_match else ""

        # 第1步：滚动到底部
        self._evaluate("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1)

        # 第2步：点击 .post-time-switch-container 内的 checkbox 激活开关
        clicked = self._evaluate(f"""
            (function() {{
                // 直接找 .post-time-switch-container 下的 checkbox
                var container = document.querySelector('.post-time-switch-container');
                if (!container) return 'NO_CONTAINER';

                var cb = container.querySelector('input[type="checkbox"]');
                if (cb) {{
                    var wasChecked = cb.checked;
                    cb.click();
                    // 验证是否成功切换
                    var nowChecked = cb.checked;
                    if (nowChecked !== wasChecked) return 'CHECKBOX_TOGGLED:' + (nowChecked ? 'ON' : 'OFF');
                    // checkbox 没变，尝试点 custom-switch-wrapper
                    var wrapper = container.querySelector('.custom-switch-wrapper');
                    if (wrapper) {{ wrapper.click(); return 'WRAPPER_CLICKED'; }}
                    return 'CHECKBOX_NO_CHANGE';
                }}

                // 兜底：点 .custom-switch-card
                var card = container.querySelector('.custom-switch-card');
                if (card) {{ card.click(); return 'CARD_CLICKED'; }}
                return 'NO_TOGGLE';
            }})();
        """)
        print(f"[cdp_publish] 定时开关: {clicked}")

        if clicked == 'NOT_FOUND':
            print("[cdp_publish] [WARN] 未找到 .custom-switch-card，请检查页面DOM")
            return False

        # 第3步：等待时间输入框出现（最多4秒，轮询检测）
        time.sleep(1)
        waited = 0
        while waited < 6:
            input_count = self._evaluate("""
                (function() {
                    var inputs = document.querySelectorAll(
                        '.date-picker-container input:not([type="hidden"]), ' +
                        '.post-time-wrapper input.d-text.--color-text-title'
                    );
                    var visible = [];
                    for (var i = 0; i < inputs.length; i++) {
                        if (inputs[i].offsetParent !== null &&
                            inputs[i].placeholder.indexOf('标题') === -1) {
                            visible.push(inputs[i]);
                        }
                    }
                    return visible.length;
                })();
            """)
            if input_count and input_count >= 2:
                break
            time.sleep(0.5)
            waited += 1

        # 第4步：填入时间
        time_result = self._evaluate(f"""
            (function() {{
                var postTime = {_json.dumps(post_time)};
                var datePart = {_json.dumps(date_part)};
                var timePart = {_json.dumps(time_part)};
                var inputs = [];
                var ns = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;

                // 策略1: .date-picker-container 下的输入框
                var dp = document.querySelector('.date-picker-container');
                if (dp) {{
                    var dpInputs = dp.querySelectorAll('input:not([type="hidden"])');
                    for (var i = 0; i < dpInputs.length; i++) {{
                        if (dpInputs[i].offsetParent !== null) inputs.push(dpInputs[i]);
                    }}
                }}

                // 策略2: .post-time-wrapper 下的输入框（排除标题）
                if (inputs.length === 0) {{
                    var pw = document.querySelector('.post-time-wrapper');
                    if (pw) {{
                        var pwInputs = pw.querySelectorAll('input.d-text.--color-text-title');
                        for (var i = 0; i < pwInputs.length; i++) {{
                            if (pwInputs[i].placeholder.indexOf('标题') === -1) {{
                                inputs.push(pwInputs[i]);
                            }}
                        }}
                    }}
                }}

                // 策略3: 全局搜索（排除标题）
                if (inputs.length === 0) {{
                    var all = document.querySelectorAll('input.d-text.--color-text-title');
                    for (var i = 0; i < all.length; i++) {{
                        if (all[i].placeholder.indexOf('标题') === -1) inputs.push(all[i]);
                    }}
                }}

                if (inputs.length === 0) return 'NO_INPUT';

                if (inputs.length >= 2) {{
                    // 2个输入框：第1个日期，第2个时间
                    inputs[0].focus();
                    ns.call(inputs[0], datePart);
                    inputs[0].dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                    inputs[0].dispatchEvent(new Event('change', {{ bubbles: true }}));

                    inputs[1].focus();
                    ns.call(inputs[1], timePart);
                    inputs[1].dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                    inputs[1].dispatchEvent(new Event('change', {{ bubbles: true }}));

                    return 'OK:2';
                }} else {{
                    // 1个输入框：填完整时间
                    inputs[0].focus();
                    ns.call(inputs[0], postTime);
                    inputs[0].dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                    inputs[0].dispatchEvent(new Event('change', {{ bubbles: true }}));
                    return 'OK:1';
                }}
            }})();
        """)
        print(f"[cdp_publish] 时间填入: {time_result}")

        if time_result == 'NO_INPUT':
            print("[cdp_publish] [WARN] 未找到时间输入框")
            return True  # 开关已打开，时间没填上但不阻塞

        time.sleep(1)
        return True

    def _click_publish(self, post_time: str = ""):
        """点击发布按钮。

        定时发布流程（新版UI）：
        1. 打开定时发布开关
        2. 填写时间
        3. 等待按钮文字从"发布"变成"定时发布"
        4. 确认文字是"定时发布"后再点击

        Args:
            post_time: 定时发布时间（yyyy-MM-dd HH:mm格式）。
                       如果非空，走定时发布流程；否则走即时发布流程。
        """
        print("[cdp_publish] Clicking publish button...")

        # --- 定时发布：先激活开关并设置时间 ---
        if post_time:
            print(f"[cdp_publish] 定时发布模式，目标时间: {post_time}")
            self._activate_schedule_toggle(post_time)
            time.sleep(1)

            # 关键：轮询等待按钮文字变成"定时发布"（最多10秒）
            print("[cdp_publish] 等待按钮文字切换为'定时发布'...")
            target_text = "定时发布"
            max_wait = 10  # 最多等10秒
            poll_interval = 0.5
            waited = 0.0
            button_ready = False

            while waited < max_wait:
                btn_text = self._evaluate(f"""
                    (function() {{
                        var expected = {json.dumps(target_text)};
                        // 策略1: .ce-btn.bg-red
                        var ceBtn = document.querySelector('.ce-btn.bg-red');
                        if (ceBtn) return ceBtn.innerText.trim();
                        // 策略2: .xhs-publish-btn 内
                        var xhsBtn = document.querySelector('.xhs-publish-btn');
                        if (xhsBtn) {{
                            var timedBtn = xhsBtn.querySelector('[submit-text="' + expected + '"]');
                            if (timedBtn) return expected;
                            var text = xhsBtn.textContent.trim();
                            if (text && text.length < 10) return text;
                        }}
                        // 策略3: div[class*="publish"] 按钮
                        var divs = document.querySelectorAll('div[class*="publish"]');
                        for (var i = 0; i < divs.length; i++) {{
                            var t = divs[i].textContent.trim();
                            if (t === expected) return t;
                        }}
                        // 策略4: 任意 button
                        var allBtns = document.querySelectorAll('button');
                        for (var i = 0; i < allBtns.length; i++) {{
                            var bt = allBtns[i].textContent.trim();
                            if (bt === expected) return bt;
                        }}
                        return '';
                    }})();
                """)
                if btn_text == target_text:
                    button_ready = True
                    print(f"[cdp_publish] ✓ 按钮文字已切换为'{btn_text}'（等待{waited:.1f}秒）")
                    break
                time.sleep(poll_interval)
                waited += poll_interval

            if not button_ready:
                # 超时：打印当前按钮状态方便排查
                current_text = self._evaluate("""
                    (function() {
                        var btns = document.querySelectorAll('button, div[class*="publish"], div[class*="submit"]');
                        var texts = [];
                        for (var i = 0; i < btns.length; i++) {
                            var t = btns[i].textContent.trim();
                            if (t && t.length < 15) texts.push(t);
                        }
                        if (texts.length > 0) return texts.join(' | ');
                        return 'NO_BUTTON_FOUND';
                    })();
                """)
                raise CDPError(
                    f"定时发布按钮未在{max_wait}秒内就绪。"
                    f"当前页面按钮文字: [{current_text}]，期望: '{target_text}'。"
                    f"请检查定时开关是否正常打开、时间是否已填写。"
                )

        # Force React form state update
        print("[cdp_publish] Triggering form validation...")
        self._evaluate("""
            (function() {
                var titleEl = document.querySelector('input[placeholder*="填写标题"]');
                if (titleEl) {
                    titleEl.focus();
                    titleEl.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: ' ' }));
                    titleEl.dispatchEvent(new Event('change', { bubbles: true }));
                    var nativeSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                    var oldVal = titleEl.value;
                    if (oldVal.startsWith(' ')) {
                        nativeSetter.call(titleEl, oldVal.substring(1));
                        titleEl.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteContentBackward' }));
                        titleEl.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }
                var editor = document.querySelector('.ProseMirror');
                if (editor) {
                    editor.focus();
                    editor.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: ' ' }));
                    editor.dispatchEvent(new Event('change', { bubbles: true }));
                    editor.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteContentBackward' }));
                }
                document.body.click();
            })();
        """)
        time.sleep(2)

        # 点击发布按钮
        # 定时模式：按钮文字应为"定时发布"（已在上方验证）
        # 即时模式：按钮文字应为"发布"
        expected_text = "定时发布" if post_time else "发布"
        print(f"[cdp_publish] 查找并点击按钮，期望文字: '{expected_text}'")

        for attempt in range(5):
            if attempt > 0:
                print(f"[cdp_publish] Retry {attempt}...")
                time.sleep(2)

            clicked = self._evaluate(f"""
                (function() {{
                    var expected = {json.dumps(expected_text)};

                    // 策略1: .ce-btn.bg-red 按文字匹配（新版主选择器）
                    var pv = document.querySelector('.publish-video');
                    if (pv) {{ pv.click(); return 'publish-video'; }}

                    var ceBtn = document.querySelector('.ce-btn.bg-red');
                    if (ceBtn && ceBtn.innerText.trim().indexOf(expected) === 0) {{
                        ceBtn.click();
                        return 'ce-btn:' + ceBtn.innerText.trim();
                    }}

                    // 策略2: .xhs-publish-btn 按 submit-text 属性匹配
                    var xhsBtn = document.querySelector('.xhs-publish-btn');
                    if (xhsBtn) {{
                        var timedBtn = xhsBtn.querySelector('[submit-text="' + expected + '"]');
                        if (timedBtn) {{ timedBtn.click(); return 'xhs-publish-btn:' + expected; }}
                    }}

                    // 策略3: div[class*="publish"] 含目标文字
                    var divs = document.querySelectorAll('div[class*="publish"]');
                    for (var i = 0; i < divs.length; i++) {{
                        var t = divs[i].textContent.trim();
                        if (t.indexOf(expected) === 0 && t.length < 15) {{
                            divs[i].click();
                            return 'div:' + t;
                        }}
                    }}

                    // 策略4: 通用 button 文字匹配
                    var allBtns = document.querySelectorAll('button');
                    for (var i = 0; i < allBtns.length; i++) {{
                        var bt = allBtns[i].textContent.trim();
                        if (bt.indexOf(expected) === 0 && bt.length < 15) {{
                            allBtns[i].click();
                            return 'button:' + bt;
                        }}
                    }}

                    return false;
                }})();
            """)

            if clicked:
                print(f"[cdp_publish] ✓ 发布按钮已点击 (matched: {clicked})")
                return

        raise CDPError(
            f"Could not find publish button with text '{expected_text}'. "
            f"Please click it manually in the browser."
        )

    # ------------------------------------------------------------------
    # Long article actions
    # ------------------------------------------------------------------
