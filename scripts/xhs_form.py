"""
Xiaohongshu form filling mixin (image-text mode).

Provides tab clicking, image upload, title/content filling, and the
publish orchestrator. Requires CDPClient as a base class.
"""
import json
import os
import time

from xhs_selectors import (
    SELECTORS,
    XHS_CREATOR_URL,
    TAB_CLICK_WAIT,
    UPLOAD_WAIT,
    ACTION_INTERVAL,
    MAX_TITLE_LENGTH,
)
from xhs_utils import CDPError, xhs_title_length


class FormFillerMixin:
    """Image-text form filling for Xiaohongshu creator center."""

    def _click_image_text_tab(self):
        """Click the '上传图文' tab to switch to image+text publish mode."""
        print("[cdp_publish] Clicking '上传图文' tab...")
        tab_text = SELECTORS["image_text_tab_text"]
        selector = SELECTORS["image_text_tab"]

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

        print("[cdp_publish] Tab clicked, waiting for upload area...")
        time.sleep(TAB_CLICK_WAIT)

    def _upload_images(self, image_paths: list[str]):
        """Upload images via the file input element."""
        if not image_paths:
            print("[cdp_publish] No images to upload, skipping.")
            return

        # Resolve absolute paths and normalize (forward slashes for CDP)
        normalized = [os.path.abspath(p).replace("\\", "/") for p in image_paths]

        print(f"[cdp_publish] Uploading {len(image_paths)} image(s)...")

        # Enable DOM domain
        self._send("DOM.enable")

        # Get the document root
        doc = self._send("DOM.getDocument")
        root_id = doc["root"]["nodeId"]

        # Try primary selector, then fallback
        node_id = 0
        for selector in (SELECTORS["upload_input"], SELECTORS["upload_input_alt"]):
            result = self._send("DOM.querySelector", {
                "nodeId": root_id,
                "selector": selector,
            })
            node_id = result.get("nodeId", 0)
            if node_id:
                break

        if not node_id:
            raise CDPError(
                "Could not find file input element.\n"
                "The page structure may have changed. Check references/publish-workflow.md."
            )

        # Use DOM.setFileInputFiles to set the files
        self._send("DOM.setFileInputFiles", {
            "nodeId": node_id,
            "files": normalized,
        })

        # Trigger React/Vue change & input events so the framework processes the files
        self._evaluate('''(function() { var inputs = document.querySelectorAll('input[type="file"]'); for (var i = 0; i < inputs.length; i++) { inputs[i].dispatchEvent(new Event("change", { bubbles: true })); inputs[i].dispatchEvent(new Event("input", { bubbles: true })); } })();''')

        print("[cdp_publish] Images uploaded. Waiting for editor to appear...")
        time.sleep(UPLOAD_WAIT)

    def _fill_title(self, title: str):
        """Fill in the article title."""
        title_len = xhs_title_length(title)
        if title_len > MAX_TITLE_LENGTH:
            raise CDPError(
                f"Title exceeds {MAX_TITLE_LENGTH}-char limit "
                f"({title_len} XHS-chars): {title}"
            )
        print(f"[cdp_publish] Setting title: {title[:40]}...")
        time.sleep(ACTION_INTERVAL)

        # 重试机制：页面可能需要更长时间渲染编辑器
        retries = 5
        retry_delay = 2
        for attempt in range(retries):
            for selector in (SELECTORS["title_input"], SELECTORS["title_input_alt"], SELECTORS["title_input_v2"]):
                found = self._evaluate(f"!!document.querySelector('{selector}')")
                if found:
                    escaped_title = json.dumps(title)
                    self._evaluate(f"""
                        (function() {{
                            var el = document.querySelector('{selector}');
                            var nativeSetter = Object.getOwnPropertyDescriptor(
                                window.HTMLInputElement.prototype, 'value'
                            ).set;
                            el.focus();
                            nativeSetter.call(el, {escaped_title});
                            el.dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        }})();
                    """)
                    print("[cdp_publish] Title set.")
                    return
            if attempt < retries - 1:
                print(f"[cdp_publish] Title input not ready, retrying in {retry_delay}s... ({attempt+1}/{retries})")
                time.sleep(retry_delay)

        raise CDPError("Could not find title input element.")

    def _fill_content(self, content: str):
        """Fill content via execCommand insertHTML to properly drive ProseMirror."""
        print(f"[cdp_publish] Setting content ({len(content)} chars)...")
        time.sleep(ACTION_INTERVAL)

        for selector in (SELECTORS["content_editor"], SELECTORS["content_editor_alt"]):
            found = self._evaluate(f"!!document.querySelector('{selector}')")
            if found:
                escaped = json.dumps(content)
                self._evaluate(f"""
                    (function() {{
                        var el = document.querySelector('{selector}');
                        el.focus();
                        // Select existing content to replace it
                        var sel = window.getSelection();
                        var range = document.createRange();
                        range.selectNodeContents(el);
                        sel.removeAllRanges();
                        sel.addRange(range);
                        // Build HTML paragraphs
                        var text = {escaped};
                        var paragraphs = text.split('\\n').filter(function(p) {{ return p.trim(); }});
                        var html = paragraphs.map(function(p) {{ return '<p>' + p + '</p>'; }}).join('');
                        // execCommand insertHTML properly drives ProseMirror's internal state
                        document.execCommand('insertHTML', false, html);
                        el.dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                        el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }})();
                """)
                print("[cdp_publish] Content set.")
                return

        raise CDPError("Could not find content editor element.")

    def publish(
        self,
        title: str,
        content: str,
        image_paths: list[str] | None = None,
        post_time: str = "",
    ):
        """
        Execute the full publish workflow:
        1. Navigate to creator publish page
        2. Click '上传图文' tab
        3. Upload images (this triggers the editor to appear)
        4. Fill title
        5. Fill content

        Args:
            title: Article title
            content: Article body text (paragraphs separated by newlines)
            image_paths: List of local file paths to images to upload
        """
        if not self.ws:
            raise CDPError("Not connected. Call connect() first.")

        if not image_paths:
            raise CDPError("At least one image is required to publish on Xiaohongshu.")

        # Step 1: Navigate to publish page
        self._navigate(XHS_CREATOR_URL)
        time.sleep(2)

        # Step 2: Click '上传图文' tab
        self._click_image_text_tab()

        # Step 3: Upload images (editor appears after upload)
        self._upload_images(image_paths)

        # Step 4: Fill title
        self._fill_title(title)

        # Step 5: Fill content
        self._fill_content(content)

        print(
            "\n[cdp_publish] Content has been filled in.\n"
            "  Please review in the browser before publishing.\n"
        )



# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
