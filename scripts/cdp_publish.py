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

class XiaohongshuPublisher(CDPClient, AuthMixin, FormFillerMixin, LongArticleMixin):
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
        time.sleep(3)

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
        time.sleep(3)

        explorer = self._get_feed_explorer()
        try:
            detail = explorer.get_feed_detail(feed_id)
            return detail
        except Exception as e:
            print(f"[详情] 提取失败: {e}")
            return None

    def _activate_schedule_toggle(self, post_time: str) -> bool:
        """激活新UI的定时发布开关并设置发布时间。

        新UI中定时发布是一个开关（toggle），需要先打开开关，
        再在弹出的时间选择器中设置时间，最后确认。

        Returns:
            True 表示成功设置了定时发布时间
        """
        import json as _json

        print(f"[cdp_publish] 设置定时发布时间: {post_time}")

        result = self._evaluate(f"""
            (function() {{
                var postTime = {_json.dumps(post_time)};
                var found = null;

                // --- 策略1: 查找包含"定时发布"文字的label/div，点击它激活开关 ---
                var allEls = document.querySelectorAll('*');
                var scheduleLabel = null;
                for (var i = 0; i < allEls.length; i++) {{
                    var el = allEls[i];
                    // 寻找叶子节点（没有子元素的文本节点），文字为"定时发布"
                    if (el.children.length === 0 && el.textContent.trim() === '定时发布') {{
                        scheduleLabel = el;
                        break;
                    }}
                }}

                if (scheduleLabel) {{
                    // 找到包含这个文字的容器，里面应该有开关
                    var container = scheduleLabel.closest('[class*="time"], [class*="schedule"], [class*="switch"], label, div');
                    if (!container) container = scheduleLabel.parentElement;

                    // 在容器内找开关/toggle
                    var toggle = container.querySelector('input[type="checkbox"], [role="switch"], [class*="switch"], [class*="toggle"]');
                    if (!toggle) {{
                        // 如果找不到明确的开关，直接点击"定时发布"文字所在区域
                        toggle = scheduleLabel;
                    }}

                    // 检查开关是否已经开启（check如果是checkbox看看是否checked）
                    var isAlreadyOn = toggle.checked === true || toggle.getAttribute('aria-checked') === 'true';
                    if (!isAlreadyOn) {{
                        toggle.click();
                    }}
                    found = 'schedule-toggle-clicked';
                }}

                // --- 策略2: 如果策略1没找到，搜索所有开关/toggle附近的"定时发布" ---
                if (!found) {{
                    var toggles = document.querySelectorAll('[class*="switch"], [class*="toggle"], [role="switch"], input[type="checkbox"]');
                    for (var i = 0; i < toggles.length; i++) {{
                        var parent = toggles[i].closest('div, label, section');
                        if (parent && parent.textContent.indexOf('定时发布') !== -1) {{
                            if (!toggles[i].checked) {{
                                toggles[i].click();
                            }}
                            found = 'toggle-near-text';
                            break;
                        }}
                    }}
                }}

                // --- 策略3: 查找图标开关 ---
                if (!found) {{
                    var icons = document.querySelectorAll('svg, [class*="icon"]');
                    for (var i = 0; i < icons.length; i++) {{
                        var p = icons[i].closest('div');
                        var pp = p ? p.parentElement : null;
                        if (pp && pp.textContent.indexOf('定时发布') !== -1) {{
                            p.click();
                            found = 'icon-clicked';
                            break;
                        }}
                    }}
                }}

                if (!found) {{
                    return JSON.stringify({{ok: false, reason: '找不到定时发布开关'}});
                }}

                // --- 等待时间选择器出现，然后设置时间 ---
                var waited = 0;
                var maxWait = 30; // 最多等3秒
                var timeSet = false;

                while (waited < maxWait && !timeSet) {{
                    // 尝试各种时间选择器
                    // React DatePicker / TimePicker 常见模式
                    var dateInputs = document.querySelectorAll('input[type="datetime-local"], input[type="date"], input[type="time"], input[placeholder*="选择"], input[placeholder*="时间"], input[placeholder*="日期"]');
                    for (var j = 0; j < dateInputs.length; j++) {{
                        if (dateInputs[j].offsetParent !== null) {{
                            // 设置值
                            var nativeSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                            nativeSetter.call(dateInputs[j], postTime);
                            dateInputs[j].dispatchEvent(new InputEvent('input', {{ bubbles: true }}));
                            dateInputs[j].dispatchEvent(new Event('change', {{ bubbles: true }}));
                            timeSet = true;
                            found = found + '|time-set:' + (dateInputs[j].type || dateInputs[j].tagName);
                            break;
                        }}
                    }}

                    // Ant Design / Element UI time picker
                    if (!timeSet) {{
                        var pickerInputs = document.querySelectorAll('.ant-picker input, .el-date-editor input, [class*="picker"] input, [class*="Picker"] input, [class*="datepicker"] input, [class*="timepicker"] input');
                        for (var k = 0; k < pickerInputs.length; k++) {{
                            if (pickerInputs[k].offsetParent !== null) {{
                                var ns = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                                ns.call(pickerInputs[k], postTime);
                                pickerInputs[k].dispatchEvent(new InputEvent('input', {{ bubbles: true }}));
                                pickerInputs[k].dispatchEvent(new Event('change', {{ bubbles: true }}));
                                timeSet = true;
                                found = found + '|picker-input-set';
                                break;
                            }}
                        }}
                    }}

                    // 下拉选择器（小时/分钟单独选）
                    if (!timeSet) {{
                        var selects = document.querySelectorAll('select, [class*="select"], [class*="dropdown"]');
                        var timeParts = postTime.match(/(\\d{{4}})-(\\d{{2}})-(\\d{{2}})\\s+(\\d{{2}}):(\\d{{2}})/);
                        if (timeParts && selects.length >= 2) {{
                            // 尝试设置小时和分钟下拉
                            for (var s = 0; s < selects.length; s++) {{
                                var sel = selects[s];
                                if (sel.tagName === 'SELECT' && sel.offsetParent !== null) {{
                                    var opt = sel.querySelector('option[value="' + timeParts[4] + '"]');
                                    if (opt) {{
                                        sel.value = timeParts[4];
                                        sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                                        timeSet = true;
                                    }}
                                }}
                            }}
                            if (timeSet) found = found + '|select-set';
                        }}
                    }}

                    if (!timeSet) {{
                        // 还没找到，等200ms再试
                        var startWait = Date.now();
                        while (Date.now() - startWait < 200) {{ /* busy wait */ }}
                        waited += 2;
                    }}
                }}

                if (!timeSet) {{
                    return JSON.stringify({{ok: true, reason: '开关已激活但未找到时间选择器，可能需要手动设置时间', schedule_activated: true}});
                }}

                // --- 点击确认按钮 ---
                // 等一小段时间让React更新
                var startWait2 = Date.now();
                while (Date.now() - startWait2 < 500) {{ /* busy wait */ }}
                waited += 5;

                var confirmBtns = document.querySelectorAll('button, [role="button"], div[class*="confirm"], div[class*="ok"]');
                var confirmed = false;
                for (var c = 0; c < confirmBtns.length; c++) {{
                    var txt = (confirmBtns[c].textContent || '').trim();
                    if ((txt === '确定' || txt === '确认' || txt === 'OK' || txt === '好') && confirmBtns[c].offsetParent !== null) {{
                        confirmBtns[c].click();
                        confirmed = true;
                        found = found + '|confirmed:' + txt;
                        break;
                    }}
                }}

                return JSON.stringify({{ok: true, found: found, timeSet: timeSet, confirmed: confirmed}});
            }})();
        """)

        try:
            info = json.loads(result) if isinstance(result, str) else result
        except (json.JSONDecodeError, TypeError):
            info = {"ok": False, "reason": str(result)[:100]}

        if info.get("ok"):
            print(f"[cdp_publish] 定时发布设置完成: {info.get('found', '')}")
            return True
        else:
            print(f"[cdp_publish] 定时发布设置失败: {info.get('reason', '未知错误')}")
            return False

    def _click_publish(self, post_time: str = ""):
        """点击发布按钮。

        Args:
            post_time: 定时发布时间（yyyy-MM-dd HH:mm格式）。
                       如果非空，先激活定时发布开关并设置时间，再点发布。
        """
        print("[cdp_publish] Clicking publish button...")

        # --- 定时发布：先激活开关并设置时间 ---
        if post_time:
            print(f"[cdp_publish] 定时发布模式，目标时间: {post_time}")
            self._activate_schedule_toggle(post_time)
            time.sleep(1)

        # Force React form state update: click title, type space+backspace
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

        # New page structure: publish button is div.publish-video
        for attempt in range(5):
            if attempt > 0:
                print(f"[cdp_publish] Retry {attempt}...")
                time.sleep(2)

            # Strategy 1: New UI - div.publish-video with "发布笔记" text
            clicked = self._evaluate("""
                (function() {
                    // New UI: div.publish-video
                    var pubBtn = document.querySelector('.publish-video');
                    if (pubBtn) {
                        pubBtn.click();
                        return 'publish-video';
                    }

                    // Fallback: any div with "发布笔记" text
                    var divs = document.querySelectorAll('div[class*="publish"]');
                    for (var i = 0; i < divs.length; i++) {
                        if (divs[i].textContent.trim() === '发布笔记') {
                            divs[i].click();
                            return 'div[class*=publish]';
                        }
                    }

                    // Old UI: .ce-btn.bg-red buttons
                    var redBtns = document.querySelectorAll('.ce-btn.bg-red');
                    for (var i = 0; i < redBtns.length; i++) {
                        if (redBtns[i].textContent.trim().indexOf('发布') !== -1) {
                            redBtns[i].click();
                            return 'ce-btn.bg-red';
                        }
                    }

                    // Old UI: publish-page-publish-btn container
                    var container = document.querySelector('.publish-page-publish-btn');
                    if (container) {
                        var btns = container.querySelectorAll('button');
                        for (var i = 0; i < btns.length; i++) {
                            if (btns[i].textContent.trim().indexOf('发布') !== -1) {
                                btns[i].click();
                                return 'publish-page-publish-btn';
                            }
                        }
                    }

                    // Generic: any button with "发布" text
                    var allBtns = document.querySelectorAll('button');
                    for (var i = 0; i < allBtns.length; i++) {
                        var t = allBtns[i].textContent.trim();
                        if (t === '发布' || t === '发布笔记') {
                            allBtns[i].click();
                            return 'button:发布';
                        }
                    }

                    return false;
                })();
            """)

            if clicked:
                print(f"[cdp_publish] Publish button clicked (matched: {clicked}).")
                return

        raise CDPError(
            "Could not find publish button. "
            "Please click it manually in the browser."
        )

    # ------------------------------------------------------------------
    # Long article actions
    # ------------------------------------------------------------------
