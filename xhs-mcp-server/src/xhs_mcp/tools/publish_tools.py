"""
发布 / 互动 / 账号类 MCP Tools。
所有 CDP 操作均为同步调用，在 async handler 中直接执行。
"""
import json
import os
import time
import tempfile

from ..shared.config import SCRIPTS_DIR


# ---------------------------------------------------------------------------
# 内部函数（同步 CDP）
# ---------------------------------------------------------------------------

def _do_list_accounts() -> str:
    """列出所有账号"""
    try:
        from account_manager import list_accounts
        accounts = list_accounts()
        if not accounts:
            return "未配置任何账号"

        lines = ["## 👤 小红书账号列表\n"]
        for i, a in enumerate(accounts, 1):
            default_mark = " ⭐ 默认" if a.get("default") else ""
            lines.append(f"{i}. **{a['name']}** ({a.get('alias', '')}){default_mark}")
        return "\n".join(lines)
    except Exception as e:
        return f"[错误] 获取账号列表失败：{e}"


def _do_check_login() -> str:
    """检查登录状态"""
    from cdp_publish import XiaohongshuPublisher

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        logged_in = pub.check_login()

        if logged_in:
            # 尝试获取用户名
            username = ""
            try:
                info = pub.get_user_info()
                username = info.get("nickname", "")
            except Exception:
                pass
            return f"✅ 已登录小红书 — 当前用户：**{username or '未知'}**"
        else:
            return "❌ 未登录小红书\n请在 Chrome 中打开 xiaohongshu.com 并扫码登录"
    except Exception as e:
        return f"❌ 检查登录失败：{e}\n提示：确保 Chrome CDP 已启动（端口 9222）"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


def _do_publish(title: str, content: str, image_urls: list[str], schedule_time: str = "") -> str:
    """发布笔记（同步 CDP 调用）"""
    from cdp_publish import XiaohongshuPublisher

    # 如果没有图片，尝试搜索
    local_paths = list(image_urls)
    if not local_paths:
        return "[错误] 小红书笔记至少需要 1 张配图，请提供 image_urls"

    # 下载远程图片到临时目录
    resolved = []
    tmpdir = tempfile.mkdtemp(prefix="xhs_pub_")
    for url in local_paths:
        if url.startswith("http"):
            try:
                import requests
                resp = requests.get(url, timeout=30)
                resp.raise_for_status()
                filename = os.path.basename(url.split("?")[0]) or "image.jpg"
                local = os.path.join(tmpdir, filename)
                with open(local, "wb") as f:
                    f.write(resp.content)
                resolved.append(os.path.abspath(local))
            except Exception as e:
                print(f"[警告] 下载图片失败 {url}: {e}")
                resolved.append(url)  # 保留原值
        else:
            resolved.append(os.path.abspath(url))

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        if not pub.check_login():
            pub.disconnect()
            return "❌ 未登录小红书，请先在 Chrome 中登录"

        pub.publish(
            title=title,
            content=content,
            image_paths=resolved,
            post_time=schedule_time,
        )

        if schedule_time:
            return (
                f"✅ 笔记已填入发布页，定时发布时间：**{schedule_time}**\n"
                f"标题：{title}\n"
                f"配图：{len(resolved)} 张\n"
                f"请在 Chrome 中检查内容无误后手动点击发布按钮"
            )
        else:
            return (
                f"✅ 笔记已填入发布页\n"
                f"标题：{title}\n"
                f"配图：{len(resolved)} 张\n"
                f"请在 Chrome 中检查内容无误后手动点击发布按钮"
            )
    except Exception as e:
        return f"[错误] 发布失败：{e}"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


def _do_post_comment(feed_id: str, xsec_token: str, content: str) -> str:
    """发表评论（同步 CDP 调用）"""
    from cdp_publish import XiaohongshuPublisher

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        if not pub.check_login():
            pub.disconnect()
            return "❌ 未登录小红书"

        result = pub.post_comment_to_feed(feed_id, xsec_token, content)

        if result.get("success"):
            return f"✅ 评论已发布\n笔记：{feed_id}\n内容：{content}"
        else:
            return f"❌ 评论发布失败：{result.get('error', '未知错误')}"
    except Exception as e:
        return f"[错误] 评论失败：{e}"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


def _do_like_note(feed_id: str, xsec_token: str) -> str:
    """点赞笔记（同步 CDP 调用）"""
    from cdp_publish import XiaohongshuPublisher

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        if not pub.check_login():
            pub.disconnect()
            return "❌ 未登录小红书"

        result = pub.note_upvote(feed_id, xsec_token)

        if result.get("success"):
            return f"✅ 已点赞笔记：{feed_id}"
        else:
            return f"❌ 点赞失败：{result.get('error', '未知错误')}"
    except Exception as e:
        return f"[错误] 点赞失败：{e}"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# MCP Tool Schema
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "xhs_list_accounts",
        "description": "列出所有已配置的小红书账号。不需要 CDP 连接。",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "xhs_check_login",
        "description": "检查当前 Chrome 中小红书的登录状态。需要 Chrome CDP 端口 9222 就绪。",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "xhs_publish_note",
        "description": (
            "通过 Chrome CDP 自动填写小红书发布页（标题+正文+配图+定时）。"
            "注意：最终需要人工在 Chrome 中检查内容并手动点击发布按钮。"
            "需要：Chrome CDP 端口 9222 就绪 + 小红书已登录 + 至少 1 张配图。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "笔记标题（20字符以内，约10个中文字）",
                },
                "content": {
                    "type": "string",
                    "description": "笔记正文内容",
                },
                "image_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "配图路径或URL列表（本地路径或远程URL）。至少1张，最多9张",
                },
                "schedule_time": {
                    "type": "string",
                    "description": "定时发布时间，格式 'YYYY-MM-DD HH:MM'。不传则立即发布",
                },
            },
            "required": ["title", "content", "image_urls"],
        },
    },
    {
        "name": "xhs_post_comment",
        "description": "对小红书笔记发表评论。需要 CDP 连接且已登录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feed_id": {
                    "type": "string",
                    "description": "笔记ID",
                },
                "xsec_token": {
                    "type": "string",
                    "description": "xsec token（从搜索结果中获取）",
                },
                "content": {
                    "type": "string",
                    "description": "评论内容",
                },
            },
            "required": ["feed_id", "xsec_token", "content"],
        },
    },
    {
        "name": "xhs_like_note",
        "description": "点赞小红书笔记。需要 CDP 连接且已登录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feed_id": {
                    "type": "string",
                    "description": "笔记ID",
                },
                "xsec_token": {
                    "type": "string",
                    "description": "xsec token（从搜索结果中获取）",
                },
            },
            "required": ["feed_id", "xsec_token"],
        },
    },
]


# ---------------------------------------------------------------------------
# Handler 函数
# ---------------------------------------------------------------------------
async def handle_xhs_list_accounts(arguments: dict) -> str:
    return _do_list_accounts()


async def handle_xhs_check_login(arguments: dict) -> str:
    return _do_check_login()


async def handle_xhs_publish_note(arguments: dict) -> str:
    title = arguments.get("title", "")
    content = arguments.get("content", "")
    image_urls = arguments.get("image_urls", [])
    schedule_time = arguments.get("schedule_time", "")

    if not title:
        return "[错误] 请提供标题 title"
    if not content:
        return "[错误] 请提供正文 content"
    if not image_urls:
        return "[错误] 请提供配图 image_urls（至少1张）"

    return _do_publish(title, content, image_urls, schedule_time)


async def handle_xhs_post_comment(arguments: dict) -> str:
    feed_id = arguments.get("feed_id", "")
    xsec_token = arguments.get("xsec_token", "")
    comment = arguments.get("content", "")

    if not feed_id:
        return "[错误] 请提供 feed_id"
    if not comment:
        return "[错误] 请提供评论内容 content"

    return _do_post_comment(feed_id, xsec_token, comment)


async def handle_xhs_like_note(arguments: dict) -> str:
    feed_id = arguments.get("feed_id", "")
    xsec_token = arguments.get("xsec_token", "")

    if not feed_id:
        return "[错误] 请提供 feed_id"

    return _do_like_note(feed_id, xsec_token)
