"""
Xiaohongshu long-article form filling mixin.

Provides long-article tab navigation, title/content filling, auto-format,
template selection, and publish workflow. Requires CDPClient as a base class.
"""
import json
import time

from xhs_selectors import (
    SELECTORS,
    XHS_CREATOR_URL,
    PAGE_LOAD_WAIT,
    AUTO_FORMAT_WAIT,
    ACTION_INTERVAL,
    TAB_CLICK_WAIT,
)
from xhs_utils import CDPError, xhs_title_length

from xhs_template import TemplateMixin

class LongArticleMixin(TemplateMixin):
    """Long-article publishing for Xiaohongshu creator center."""

    # ------------------------------------------------------------------
    # Long article actions
    # ------------------------------------------------------------------

    def _click_long_article_tab(self):
        """Click the '写长文' tab to switch to long article mode."""
        print("[cdp_publish] Clicking '写长文' tab...")
        tab_text = SELECTORS["long_article_tab_text"]
        selector = SELECTORS["image_text_tab"]  # same container: div.creator-tab

        clicked = self._evaluate(f"""
            (function() {{
                var tabs = document.querySelectorAll('{selector}');
                for (var i = 0; i < tabs.length; i++) {{
                    if (tabs[i].textContent.trim() === '{tab_text}') {{
                        tabs[i].click();
                        return true;
                    }}
                }}
                return false;
            }})();
        """)

        if not clicked:
            clicked = self._evaluate("(function() { var btns = document.querySelectorAll('button.ce-btn.bg-red, .publish-page-publish-btn button'); for (var i = 0; i < btns.length; i++) { if (btns[i].textContent.trim().indexOf('定时发布') !== -1) { btns[i].click(); return true; } } return false; })();")
        
        if not clicked:
            print(f"[cdp_publish] Warning: '{tab_text}' tab not found, page may already be in correct mode.")

        print("[cdp_publish] '写长文' tab clicked.")
        time.sleep(TAB_CLICK_WAIT)

    def _click_new_creation(self):
        """Click the '新的创作' button to start a new long article."""
        print("[cdp_publish] Clicking '新的创作' button...")
        btn_text = SELECTORS["new_creation_btn_text"]

        clicked = self._evaluate(f"""
            (function() {{
                // Search all elements for text match
                var candidates = document.querySelectorAll(
                    '.center span, .center div, .center button, .center a, '
                    + 'button, [role="button"], [class*="btn"], [class*="creation"]'
                );
                for (var i = 0; i < candidates.length; i++) {{
                    if (candidates[i].textContent.trim() === '{btn_text}') {{
                        candidates[i].click();
                        return true;
                    }}
                }}
                return false;
            }})();
        """)

        if not clicked:
            clicked = self._evaluate("(function() { var btns = document.querySelectorAll('button.ce-btn.bg-red, .publish-page-publish-btn button'); for (var i = 0; i < btns.length; i++) { if (btns[i].textContent.trim().indexOf('定时发布') !== -1) { btns[i].click(); return true; } } return false; })();")
        
        if not clicked:
            raise CDPError(
                f"Could not find '{btn_text}' button. "
                "The page structure may have changed."
            )

        print("[cdp_publish] '新的创作' button clicked.")
        time.sleep(PAGE_LOAD_WAIT)

    def _fill_long_title(self, title: str):
        """Fill in the long article title (textarea element)."""
        title_len = xhs_title_length(title)
        if title_len > MAX_TITLE_LENGTH:
            raise CDPError(
                f"Title exceeds {MAX_TITLE_LENGTH}-char limit "
                f"({title_len} XHS-chars): {title}"
            )
        print(f"[cdp_publish] Setting long article title: {title[:40]}...")
        time.sleep(ACTION_INTERVAL)

        selector = SELECTORS["long_title_input"]
        found = self._evaluate(f"!!document.querySelector('{selector}')")
        if not found:
            raise CDPError(
                f"Could not find long title textarea ('{selector}'). "
                "The page structure may have changed."
            )

        escaped_title = json.dumps(title)
        self._evaluate(f"""
            (function() {{
                var el = document.querySelector('{selector}');
                var nativeSetter = Object.getOwnPropertyDescriptor(
                    window.HTMLTextAreaElement.prototype, 'value'
                ).set;
                el.focus();
                nativeSetter.call(el, {escaped_title});
                el.dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                el.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }})();
        """)
        print("[cdp_publish] Long article title set.")

    def _click_auto_format(self):
        """Click the '一键排版' button."""
        print("[cdp_publish] Clicking '一键排版' button...")
        btn_text = SELECTORS["auto_format_btn_text"]

        clicked = self._evaluate(f"""
            (function() {{
                var elems = document.querySelectorAll(
                    'button, [role="button"], span, div, a, [class*="btn"]'
                );
                for (var i = 0; i < elems.length; i++) {{
                    if (elems[i].textContent.trim() === '{btn_text}') {{
                        elems[i].click();
                        return true;
                    }}
                }}
                return false;
            }})();
        """)

        if not clicked:
            clicked = self._evaluate("(function() { var btns = document.querySelectorAll('button.ce-btn.bg-red, .publish-page-publish-btn button'); for (var i = 0; i < btns.length; i++) { if (btns[i].textContent.trim().indexOf('定时发布') !== -1) { btns[i].click(); return true; } } return false; })();")
        
        if not clicked:
            raise CDPError(
                f"Could not find '{btn_text}' button. "
                "The page structure may have changed."
            )

        print("[cdp_publish] '一键排版' button clicked. Waiting for templates...")
        time.sleep(AUTO_FORMAT_WAIT)

    def _click_next_step(self):
        """Click the '下一步' button."""
        print("[cdp_publish] Clicking '下一步' button...")
        btn_text = SELECTORS["next_step_btn_text"]

        clicked = self._evaluate(f"""
            (function() {{
                var elems = document.querySelectorAll(
                    'button, [role="button"], span, div, a, [class*="btn"]'
                );
                for (var i = 0; i < elems.length; i++) {{
                    if (elems[i].textContent.trim() === '{btn_text}') {{
                        elems[i].click();
                        return true;
                    }}
                }}
                return false;
            }})();
        """)

        if not clicked:
            clicked = self._evaluate("(function() { var btns = document.querySelectorAll('button.ce-btn.bg-red, .publish-page-publish-btn button'); for (var i = 0; i < btns.length; i++) { if (btns[i].textContent.trim().indexOf('定时发布') !== -1) { btns[i].click(); return true; } } return false; })();")
        
        if not clicked:
            raise CDPError(
                f"Could not find '{btn_text}' button. "
                "The page structure may have changed."
            )

        print("[cdp_publish] '下一步' button clicked.")
        time.sleep(PAGE_LOAD_WAIT)

    def publish_long_article(
        self,
        title: str,
        content: str,
        image_paths: list[str] | None = None,
    ) -> list[str]:
        """
        Execute the full long article publish workflow:
        1. Navigate to creator publish page
        2. Click '写长文' tab
        3. Click '新的创作' button
        4. Fill title (textarea)
        5. Fill content (TipTap editor)
        6. (Optional) Insert images into editor
        7. Click '一键排版'
        8. Wait for templates

        Returns list of available template names for the caller to
        present to the user for selection.

        Args:
            title: Article title
            content: Article body text (paragraphs separated by newlines)
            image_paths: Optional list of local file paths to images
        """
        if not self.ws:
            raise CDPError("Not connected. Call connect() first.")

        # Step 1: Navigate to publish page
        self._navigate(XHS_CREATOR_URL)
        time.sleep(2)

        # Step 2: Click '写长文' tab
        self._click_long_article_tab()

        # Step 3: Click '新的创作'
        self._click_new_creation()

        # Step 4: Fill title
        self._fill_long_title(title)

        # Step 5: Fill content
        self._fill_content(content)

        # Step 6: Upload images into editor (if provided)
        if image_paths:
            print(f"[cdp_publish] Inserting {len(image_paths)} image(s) into editor...")
            for img_path in image_paths:
                normalized = img_path.replace("\\", "/")
                self._evaluate(f"""
                    (function() {{
                        var editor = document.querySelector('{SELECTORS["content_editor"]}');
                        if (!editor) return false;
                        var img = document.createElement('img');
                        img.src = 'file:///{normalized}';
                        editor.appendChild(img);
                        editor.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        return true;
                    }})();
                """)
            time.sleep(ACTION_INTERVAL)

        # Step 7: Click '一键排版'
        self._click_auto_format()

        # Step 8: Wait for templates and return names
        self._wait_for_templates()
        template_names = self.get_template_names()

        print(
            "\n[cdp_publish] Templates loaded.\n"
            "  Available templates: " + ", ".join(template_names) + "\n"
        )
        return template_names

    def click_next_and_prepare_publish(self, content: str = ""):
        """After user selects a template, click '下一步' and fill the publish page description."""
        self._click_next_step()

        # The publish page has a separate content editor for the post description
        if content:
            time.sleep(ACTION_INTERVAL)
            self._fill_content(content)

        print(
            "\n[cdp_publish] Ready to publish.\n"
            "  Please review in the browser before confirming publish.\n"
        )

    # ------------------------------------------------------------------
    # Main publish workflow (image-text mode)
    # ------------------------------------------------------------------

