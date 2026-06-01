"""
xiaohongshu CDP publish selectors & constants.

Centralised DOM selectors, URLs, and timing constants for easy maintenance
when Xiaohongshu changes their page structure.
"""

# ---------------------------------------------------------------------------
# CDP connection
# ---------------------------------------------------------------------------
CDP_HOST = "127.0.0.1"
CDP_PORT = 9222

# ---------------------------------------------------------------------------
# Xiaohongshu URLs
# ---------------------------------------------------------------------------
XHS_CREATOR_URL = "https://creator.xiaohongshu.com/publish/publish"
XHS_HOME_URL = "https://www.xiaohongshu.com"
XHS_LOGIN_CHECK_URL = "https://creator.xiaohongshu.com"

# ---------------------------------------------------------------------------
# DOM selectors (update these when Xiaohongshu changes their page structure)
# Last verified: 2026-02
# ---------------------------------------------------------------------------
SELECTORS = {
    # 上传图文 / tab - must click before uploading images
    "image_text_tab": "div.creator-tab, .d-menu-item, [class*=\"menu-item\"], div[class*=\"tab\"]",
    "image_text_tab_text": "上传图文",
    # Upload area - the file input element for images (visible after clicking tab)
    "upload_input": "input.upload-input, input[type='file']",
    "upload_input_alt": 'input[type="file"]',
    # Title input field (visible after image upload)
    "title_input": 'input[placeholder*="填写标题"]',
    "title_input_alt": "input.d-text",
    "title_input_v2": 'input[placeholder*="会有更多赞"]',
    # Content editor area - TipTap/ProseMirror contenteditable div
    "content_editor": "div.tiptap.ProseMirror",
    "content_editor_alt": 'div.ProseMirror[contenteditable="true"]',
    # Publish button (new UI)
    "publish_button": ".publish-video",
    "publish_button_alt": "div[class*='publish']",
    # Scheduling toggle (new UI: toggle switch instead of button)
    "schedule_toggle_text": "定时发布",
    # Schedule time confirmation button
    "schedule_confirm_text": "确定",
    # Login indicator - URL-based check (redirect to /login if not logged in)
    "login_indicator": '.user-info, .creator-header, [class*="user"]',
    # Long article mode
    "long_article_tab_text": "写长文",
    "new_creation_btn_text": "新的创作",
    "long_title_input": 'textarea.d-text[placeholder="输入标题"]',
    "auto_format_btn_text": "一键排版",
    "next_step_btn_text": "下一步",
    "template_card": ".template-card",
}

# ---------------------------------------------------------------------------
# Timing constants (seconds)
# ---------------------------------------------------------------------------
PAGE_LOAD_WAIT = 3       # seconds to wait after navigation
TAB_CLICK_WAIT = 2       # seconds to wait after clicking tab
UPLOAD_WAIT = 12         # seconds to wait after image upload for editor to appear
ACTION_INTERVAL = 1      # seconds between actions
AUTO_FORMAT_WAIT = 5     # seconds to wait after clicking auto-format
TEMPLATE_WAIT = 10       # seconds max to wait for template cards to appear

# ---------------------------------------------------------------------------
# Xiaohongshu title length limit
# XHS counts CJK/full-width chars as 1, ASCII/half-width chars as 0.5.
# ---------------------------------------------------------------------------
MAX_TITLE_LENGTH = 20
