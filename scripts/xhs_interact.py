"""
Xiaohongshu interaction mixin.

Provides comment posting, reply, upvote, bookmark, content data extraction,
notification mentions fetching, and user profile operations.

Requires CDPClient as a base class (provides _navigate, _evaluate, _send).
"""
import json
import os
import time
import csv as csv_module
from datetime import datetime
from typing import Any

from xhs_selectors import XHS_CREATOR_URL, XHS_HOME_URL, SELECTORS
from xhs_utils import CDPError
from feed_explorer import FEED_DETAIL_URL_TEMPLATE, make_feed_detail_url


# ---------------------------------------------------------------------------
# Timing constants for interaction operations
# ---------------------------------------------------------------------------
COMMENT_SUBMIT_WAIT = 2
INTERACT_ACTION_WAIT = 1.5
DATA_PAGE_LOAD_WAIT = 4
SCROLL_PAUSE = 2.5


class XHSInteractMixin:
    """Interaction operations for Xiaohongshu: comments, likes, profile, data."""

    # ------------------------------------------------------------------
    # Comment operations
    # ------------------------------------------------------------------

    def post_comment_to_feed(
        self,
        feed_id: str,
        xsec_token: str,
        content: str,
    ) -> dict:
        """Post a first-level comment on a feed.

        Args:
            feed_id: The feed/note ID.
            xsec_token: The xsec token for the feed.
            content: Comment text to post.

        Returns:
            dict with 'success' (bool), 'feed_id', and optional 'error'.
        """
        if not feed_id or not feed_id.strip():
            raise CDPError("feed_id 不能为空")
        if not xsec_token or not xsec_token.strip():
            raise CDPError("xsec_token 不能为空")
        if not content or not content.strip():
            raise CDPError("评论内容不能为空")

        feed_id = feed_id.strip()
        xsec_token = xsec_token.strip()

        detail_url = make_feed_detail_url(feed_id, xsec_token)
        print(f"[互动] 导航到笔记详情: {detail_url}")
        self._navigate(detail_url)
        time.sleep(3)

        self._evaluate("window.scrollTo(0, Math.min(800, document.body.scrollHeight))")
        time.sleep(1.5)

        escaped_content = json.dumps(content)
        input_found = self._evaluate(f"""
            (function() {{
                var inputs = document.querySelectorAll('input[placeholder*="评论"], '
                    + 'textarea[placeholder*="评论"], '
                    + '[contenteditable="true"]');
                for (var i = 0; i < inputs.length; i++) {{
                    var el = inputs[i];
                    el.focus();
                    if (el.isContentEditable) {{
                        el.textContent = {escaped_content};
                        el.dispatchEvent(new InputEvent('input', {{ bubbles: true }}));
                    }} else {{
                        var setter = Object.getOwnPropertyDescriptor(
                            el.tagName === 'TEXTAREA'
                                ? HTMLTextAreaElement.prototype
                                : HTMLInputElement.prototype,
                            'value'
                        ).set;
                        setter.call(el, {escaped_content});
                        el.dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertFromPaste' }}));
                        el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                    return 'comment_input';
                }}
                return '';
            }})();
        """)

        if not input_found:
            raise CDPError(
                "找不到评论输入框。页面结构可能已变更，"
                "请手动检查笔记详情页的评论区。"
            )

        print(f"[互动] 评论内容已填入 (匹配: {input_found})")
        time.sleep(1)

        clicked = self._evaluate("""
            (function() {
                var btns = document.querySelectorAll('button, span[role="button"]');
                for (var i = 0; i < btns.length; i++) {
                    var t = btns[i].textContent.trim();
                    if (t === '发送' || t === '发布' || t === '评论') {
                        btns[i].click();
                        return 'btn:' + t;
                    }
                }
                return '';
            })();
        """)

        if not clicked:
            raise CDPError(
                "找不到评论发送按钮。页面结构可能已变更。"
            )

        print(f"[互动] 评论发送按钮已点击 (匹配: {clicked})")
        time.sleep(COMMENT_SUBMIT_WAIT)

        return {"success": True, "feed_id": feed_id}

    def respond_comment(
        self,
        feed_id: str,
        xsec_token: str,
        content: str,
        comment_id: str = "",
        comment_author: str = "",
        comment_snippet: str = "",
    ) -> dict:
        """Reply to a specific comment on a feed.

        At least one of comment_id, comment_author, or comment_snippet must be
        provided to locate the target comment.
        """
        if not feed_id or not feed_id.strip():
            raise CDPError("feed_id 不能为空")
        if not xsec_token or not xsec_token.strip():
            raise CDPError("xsec_token 不能为空")
        if not content or not content.strip():
            raise CDPError("回复内容不能为空")

        has_comment_id = bool(comment_id and comment_id.strip())
        has_author = bool(comment_author and comment_author.strip())
        has_snippet = bool(comment_snippet and comment_snippet.strip())

        if not (has_comment_id or has_author or has_snippet):
            raise CDPError(
                "请提供至少一个评论定位条件：comment_id、comment_author 或 comment_snippet"
            )

        feed_id = feed_id.strip()
        xsec_token = xsec_token.strip()

        detail_url = make_feed_detail_url(feed_id, xsec_token)
        print(f"[互动] 导航到笔记详情: {detail_url}")
        self._navigate(detail_url)
        time.sleep(3)

        self._evaluate("window.scrollTo(0, Math.min(1200, document.body.scrollHeight * 0.4))")
        time.sleep(2)

        escaped_id = json.dumps(comment_id.strip()) if has_comment_id else '""'
        escaped_author = json.dumps(comment_author.strip()) if has_author else '""'
        escaped_snippet = json.dumps(comment_snippet.strip()) if has_snippet else '""'
        escaped_content = json.dumps(content)

        result = self._evaluate(f"""
            (function() {{
                var targetId = {escaped_id};
                var targetAuthor = {escaped_author};
                var targetSnippet = {escaped_snippet};
                var replyContent = {escaped_content};

                var commentItems = document.querySelectorAll(
                    '[class*="comment-item"], [class*="CommentItem"], '
                    + 'div[class*="comment"], li[class*="comment"]'
                );

                for (var i = 0; i < commentItems.length; i++) {{
                    var item = commentItems[i];
                    var itemText = item.textContent || '';

                    if (targetId && (item.getAttribute('data-comment-id') === targetId
                            || itemText.indexOf(targetId) !== -1)) {{
                        return _clickReply(item, replyContent);
                    }}

                    if (targetAuthor) {{
                        var authorEl = item.querySelector('[class*="author"], [class*="name"], a[href*="profile"]');
                        if (authorEl && authorEl.textContent.trim().indexOf(targetAuthor) !== -1) {{
                            return _clickReply(item, replyContent);
                        }}
                        if (itemText.indexOf(targetAuthor) !== -1) {{
                            return _clickReply(item, replyContent);
                        }}
                    }}

                    if (targetSnippet && itemText.indexOf(targetSnippet) !== -1) {{
                        return _clickReply(item, replyContent);
                    }}
                }}
                return 'COMMENT_NOT_FOUND';

                function _clickReply(container, content) {{
                    var spans = container.querySelectorAll('span');
                    for (var s = 0; s < spans.length; s++) {{
                        if (spans[s].textContent.trim() === '回复') {{
                            spans[s].click();
                            setTimeout(function() {{
                                var replyInput = document.querySelector('[placeholder*="回复"], textarea, [contenteditable="true"]');
                                if (replyInput) {{
                                    replyInput.focus();
                                    if (replyInput.isContentEditable) {{
                                        replyInput.textContent = content;
                                    }} else {{
                                        var setter = Object.getOwnPropertyDescriptor(
                                            replyInput.tagName === 'TEXTAREA'
                                                ? HTMLTextAreaElement.prototype
                                                : HTMLInputElement.prototype,
                                            'value'
                                        ).set;
                                        setter.call(replyInput, content);
                                        replyInput.dispatchEvent(new InputEvent('input', {{ bubbles: true }}));
                                    }}
                                    setTimeout(function() {{
                                        var btns = document.querySelectorAll('button');
                                        for (var b = 0; b < btns.length; b++) {{
                                            var t = btns[b].textContent.trim();
                                            if (t === '发送' || t === '回复') {{
                                                btns[b].click();
                                                break;
                                            }}
                                        }}
                                    }}, 300);
                                }}
                            }}, 200);
                            return 'REPLIED';
                        }}
                    }}
                    return 'REPLY_BUTTON_NOT_FOUND';
                }}
            }})();
        """)

        if result == 'COMMENT_NOT_FOUND':
            conditions = []
            if has_comment_id:
                conditions.append(f"comment_id={comment_id}")
            if has_author:
                conditions.append(f"author={comment_author}")
            if has_snippet:
                conditions.append(f"snippet={comment_snippet}")
            raise CDPError(
                f"未找到目标评论（条件：{', '.join(conditions)}）。"
                "请确认条件正确，或手动在页面上定位。"
            )

        if result == 'REPLY_BUTTON_NOT_FOUND':
            raise CDPError("找到目标评论但未找到回复按钮。页面结构可能已变更。")

        print(f"[互动] 回复已发送 (结果: {result})")
        time.sleep(COMMENT_SUBMIT_WAIT)

        return {"success": True, "feed_id": feed_id, "result": result}

    # ------------------------------------------------------------------
    # Upvote / Bookmark operations
    # ------------------------------------------------------------------

    def note_upvote(self, feed_id: str, xsec_token: str) -> dict:
        """Like a note."""
        return self._toggle_interaction(feed_id, xsec_token, "upvote")

    def note_unvote(self, feed_id: str, xsec_token: str) -> dict:
        """Unlike a note."""
        return self._toggle_interaction(feed_id, xsec_token, "unvote")

    def note_bookmark(self, feed_id: str, xsec_token: str) -> dict:
        """Bookmark a note."""
        return self._toggle_interaction(feed_id, xsec_token, "bookmark")

    def note_unbookmark(self, feed_id: str, xsec_token: str) -> dict:
        """Remove bookmark from a note."""
        return self._toggle_interaction(feed_id, xsec_token, "unbookmark")

    def _toggle_interaction(
        self, feed_id: str, xsec_token: str, action: str
    ) -> dict:
        """Generic method for like/unlike, bookmark/unbookmark actions."""
        if not feed_id or not feed_id.strip():
            raise CDPError("feed_id 不能为空")
        if not xsec_token or not xsec_token.strip():
            raise CDPError("xsec_token 不能为空")

        feed_id = feed_id.strip()
        xsec_token = xsec_token.strip()

        action_map = {
            "upvote": ("点赞", "like", "赞"),
            "unvote": ("已点赞", "取消点赞"),
            "bookmark": ("收藏", "collect"),
            "unbookmark": ("已收藏", "取消收藏"),
        }

        search_terms = action_map.get(action, (action,))

        detail_url = make_feed_detail_url(feed_id, xsec_token)
        print(f"[互动] 导航到笔记详情 ({action}): {detail_url}")
        self._navigate(detail_url)
        time.sleep(3)

        search_json = json.dumps(list(search_terms))
        clicked = self._evaluate(f"""
            (function() {{
                var terms = {search_json};

                function clickByTerms(elements) {{
                    for (var i = 0; i < elements.length; i++) {{
                        var el = elements[i];
                        var aria = (el.getAttribute('aria-label') || '').toLowerCase();
                        var txt = (el.textContent || '').trim();
                        for (var j = 0; j < terms.length; j++) {{
                            var term = terms[j];
                            if (aria.indexOf(term) !== -1 || txt === term || txt.indexOf(term) !== -1) {{
                                el.click();
                                return 'clicked:' + term;
                            }}
                        }}
                    }}
                    return '';
                }}

                var interactBar = document.querySelector(
                    '[class*="interact"], [class*="action-bar"], [class*="engage"], '
                    + '[class*="bottom"]'
                );
                if (interactBar) {{
                    var r1 = clickByTerms(Array.from(interactBar.querySelectorAll('span, div, button')));
                    if (r1) return r1;
                }}

                return clickByTerms(Array.from(document.querySelectorAll('span, button')));
            }})();
        """)

        if not clicked:
            raise CDPError(f"未找到{action}操作按钮。页面结构可能已变更。")

        print(f"[互动] {action} 操作完成 (匹配: {clicked})")
        time.sleep(INTERACT_ACTION_WAIT)

        return {"success": True, "feed_id": feed_id, "action": action}

    # ------------------------------------------------------------------
    # Home feed listing
    # ------------------------------------------------------------------

    def list_feeds(self) -> dict:
        """Extract feed list from the home page."""
        print("[互动] 抓取首页推荐流...")
        self._navigate(XHS_HOME_URL)
        time.sleep(3)

        from feed_explorer import FeedExplorer
        explorer = FeedExplorer(
            evaluate=self._evaluate,
            sleep=lambda s, minimum_seconds=0.2: time.sleep(s),
        )
        feeds = explorer.list_feeds()
        print(f"[互动] 提取到 {len(feeds)} 条首页笔记")
        return {"feeds": feeds}

    # ------------------------------------------------------------------
    # Content data dashboard
    # ------------------------------------------------------------------

    def content_data(self, csv_file: str = "") -> dict:
        """Extract content data table from creator statistics page.

        Args:
            csv_file: Optional path to export CSV.

        Returns:
            dict with 'rows' and 'headers'.
        """
        url = "https://creator.xiaohongshu.com/statistics/data-analysis"
        print(f"[互动] 导航到内容数据页: {url}")
        self._navigate(url)
        time.sleep(DATA_PAGE_LOAD_WAIT)

        raw = self._evaluate("""
            (function() {
                var tables = document.querySelectorAll('table, [class*="table"]');
                var rows = [];
                for (var t = 0; t < tables.length; t++) {
                    var trs = tables[t].querySelectorAll('tr');
                    for (var r = 0; r < trs.length; r++) {
                        var cells = trs[r].querySelectorAll('td, th');
                        var row = [];
                        for (var c = 0; c < cells.length; c++) {
                            row.push(cells[c].textContent.trim());
                        }
                        if (row.length > 0) rows.push(row);
                    }
                }
                return JSON.stringify(rows);
            })();
        """)

        result = {"headers": [], "rows": []}

        if raw:
            try:
                parsed = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(parsed, list) and parsed:
                    result["headers"] = parsed[0]
                    result["rows"] = [
                        dict(zip(result["headers"], row))
                        for row in parsed[1:]
                        if len(row) == len(result["headers"])
                    ]
            except (json.JSONDecodeError, TypeError):
                pass

        print(f"[互动] 内容数据: {len(result['rows'])} 行")
        return result

    # ------------------------------------------------------------------
    # Notification mentions
    # ------------------------------------------------------------------

    def get_notification_mentions(self) -> dict:
        """Fetch @ mentions from the notification page."""
        url = "https://creator.xiaohongshu.com/notification"
        print(f"[互动] 导航到通知页: {url}")
        self._navigate(url)
        time.sleep(DATA_PAGE_LOAD_WAIT)

        raw = self._evaluate("""
            (function() {
                var items = document.querySelectorAll(
                    '[class*="notification"], [class*="mention"], '
                    + '[class*="notify-item"]'
                );
                var mentions = [];
                for (var i = 0; i < items.length; i++) {
                    var text = items[i].textContent.trim();
                    if (text) {
                        mentions.push({text: text, index: i});
                    }
                }
                return JSON.stringify(mentions);
            })();
        """)

        mentions = []
        if raw:
            try:
                parsed = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(parsed, list):
                    mentions = parsed
            except (json.JSONDecodeError, TypeError):
                pass

        print(f"[互动] 通知: 提取到 {len(mentions)} 条")
        return {"mentions": mentions, "count": len(mentions)}

    # ------------------------------------------------------------------
    # User profile operations
    # ------------------------------------------------------------------

    def profile_snapshot(self, user_id: str) -> dict:
        """Get user profile snapshot.

        Args:
            user_id: Xiaohongshu user ID.

        Returns:
            dict with profile info fields.
        """
        if not user_id or not user_id.strip():
            raise CDPError("user_id 不能为空")

        user_id = user_id.strip()
        profile_url = f"{XHS_HOME_URL}/user/profile/{user_id}"
        print(f"[互动] 导航到用户主页: {profile_url}")
        self._navigate(profile_url)
        time.sleep(DATA_PAGE_LOAD_WAIT)

        raw = self._evaluate("""
            (function() {
                // Try INITIAL_STATE first - extract safe fields only
                var state = window.__INITIAL_STATE__;
                if (state && state.user) {
                    var u = state.user.userPageData || state.user;
                    if (u) {
                        try {
                            return JSON.stringify({
                                nickname: u.nickname || u.name || '',
                                userId: u.userId || u.id || '',
                                desc: u.desc || '',
                                following: u.following || 0,
                                followers: u.followers || 0,
                                notes: u.notes || 0,
                                source: 'initial_state'
                            });
                        } catch(e) {}
                    }
                }
                // Fallback: DOM extraction
                var nameEl = document.querySelector('[class*="username"], [class*="nickname"], [class*="name"], h1, [class*="title"]');
                var name = nameEl ? nameEl.textContent.trim() : '';
                var descEl = document.querySelector('[class*="description"], [class*="bio"], [class*="intro"], [class*="desc"]');
                var desc = descEl ? descEl.textContent.trim() : '';
                var statsEl = document.querySelector('[class*="stats"], [class*="count"]');
                var stats = statsEl ? statsEl.textContent.trim() : '';
                return JSON.stringify({name: name, description: desc, stats: stats, source: 'dom'});
            })();
        """)

        profile = {}
        if raw:
            try:
                profile = json.loads(raw) if isinstance(raw, str) else raw
            except (json.JSONDecodeError, TypeError):
                profile = {}

        print(f"[互动] 用户主页: name={profile.get('name', '?')}")
        return profile

    def notes_from_profile(
        self,
        user_id: str,
        limit: int = 20,
        max_scrolls: int = 3,
    ) -> list[dict]:
        """Get notes from a user's profile page.

        Scrolls to load more notes.

        Args:
            user_id: Xiaohongshu user ID.
            limit: Max number of notes to extract.
            max_scrolls: Max number of scroll-downs.

        Returns:
            List of note dicts.
        """
        if not user_id or not user_id.strip():
            raise CDPError("user_id 不能为空")

        user_id = user_id.strip()
        profile_url = f"{XHS_HOME_URL}/user/profile/{user_id}"
        print(f"[互动] 导航到用户主页: {profile_url}")
        self._navigate(profile_url)
        time.sleep(DATA_PAGE_LOAD_WAIT)

        for scroll_idx in range(max_scrolls):
            self._evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(SCROLL_PAUSE)
            print(f"[互动] 滚动: {scroll_idx + 1}/{max_scrolls}")

        raw = self._evaluate(f"""
            (function() {{
                var cards = document.querySelectorAll(
                    'a[href*="/explore/"], [class*="note-item"], [class*="NoteItem"]'
                );
                var seen = new Set();
                var notes = [];
                for (var i = 0; i < cards.length && notes.length < {limit}; i++) {{
                    var href = cards[i].getAttribute('href') || '';
                    if (href && href.indexOf('/explore/') !== -1 && !seen.has(href)) {{
                        seen.add(href);
                        notes.push({{
                            id: href.split('/explore/')[1].split('?')[0],
                            url: href,
                            title: cards[i].textContent.trim().slice(0, 80)
                        }});
                    }}
                }}
                return JSON.stringify(notes);
            }})();
        """)

        notes = []
        if raw:
            try:
                notes = json.loads(raw) if isinstance(raw, str) else raw
            except (json.JSONDecodeError, TypeError):
                notes = []

        print(f"[互动] 用户笔记: {len(notes)} 条")
        return notes
