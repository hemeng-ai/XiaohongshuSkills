"""
搜索类 MCP Tools — 小红书笔记搜索与详情提取。
封装 XiaohongshuPublisher.search_feeds / get_feed_detail。
所有 CDP 调用均为同步（阻塞），在 async handler 中直接调用。
"""
import json
import time

from ..shared.config import SCRIPTS_DIR


def _do_search(keyword: str, count: int = 5) -> str:
    """搜索小红书笔记（同步 CDP 调用）。

    Returns:
        Markdown 格式的搜索结果
    """
    from cdp_publish import XiaohongshuPublisher

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        if not pub.check_login():
            pub.disconnect()
            return "[错误] 未登录小红书，请先在 Chrome 中登录"

        result = pub.search_feeds(keyword)
        feeds = result.get("feeds", [])

        if not feeds:
            return f"搜索「**{keyword}**」未找到笔记"

        lines = [f"## 🔍 搜索「{keyword}」— 共 {len(feeds)} 篇\n"]
        for i, f in enumerate(feeds[:count], 1):
            title = f.get("displayTitle", f.get("title", "无标题"))
            feed_id = f.get("noteId", f.get("id", ""))
            author = f.get("authorName", f.get("nickname", ""))
            likes = f.get("likedCount", f.get("likes", 0))
            xsec = f.get("xsecToken", f.get("xsec_token", ""))

            lines.append(f"### {i}. {title}")
            lines.append(f"- 作者：{author}  |  点赞：{likes}")
            lines.append(f"- 链接：https://www.xiaohongshu.com/explore/{feed_id}")
            lines.append(f"- feed_id: `{feed_id}`  xsec: `{xsec}`")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"[错误] 搜索失败：{e}"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


def _do_detail(feed_id: str, xsec_token: str = "") -> str:
    """获取笔记详情（同步 CDP 调用）。"""
    from cdp_publish import XiaohongshuPublisher

    pub = XiaohongshuPublisher()
    try:
        pub.connect()
        if not pub.check_login():
            pub.disconnect()
            return "[错误] 未登录小红书"

        detail = pub.get_feed_detail(feed_id, xsec_token)
        if detail is None:
            return f"[错误] 无法获取笔记 {feed_id} 的详情（可能需要 xsec_token）"

        title = detail.get("title", "无标题")
        desc = detail.get("desc", "")
        author = detail.get("author", {}).get("nickname", "")
        likes = detail.get("likes", 0)
        comments = detail.get("comments", 0)
        collects = detail.get("collects", 0)
        tags = detail.get("tags", [])

        lines = [f"## 📄 {title}\n"]
        lines.append(f"**作者**：{author}")
        lines.append(f"**点赞**：{likes}  |  **评论**：{comments}  |  **收藏**：{collects}")
        if tags:
            lines.append(f"**标签**：{' '.join('#' + t for t in tags)}")
        lines.append(f"\n### 正文\n{desc}")
        lines.append(f"\n**链接**：https://www.xiaohongshu.com/explore/{feed_id}")
        return "\n".join(lines)
    except Exception as e:
        return f"[错误] 获取详情失败：{e}"
    finally:
        try:
            pub.disconnect()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# MCP Tool Schema 定义
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "xhs_search_notes",
        "description": "搜索小红书笔记。输入中文关键词，返回热门笔记的标题、作者、互动数据。用于了解某个话题的爆款内容。注意：需要 Chrome 已启动 CDP 调试模式（端口 9222）且已登录小红书。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "搜索关键词，如'全栈开发接单'、'程序员副业'、'效率工具分享'",
                },
                "count": {
                    "type": "integer",
                    "description": "返回结果数量（默认5，最大20）",
                    "default": 5,
                },
            },
            "required": ["keyword"],
        },
    },
    {
        "name": "xhs_get_feed_detail",
        "description": "获取小红书单篇笔记的完整内容（标题、正文、标签、互动数据）。传入 feed_id（笔记ID）和可选的 xsec_token。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feed_id": {
                    "type": "string",
                    "description": "笔记ID，形如 '64a1b2c3d4e5f6g7h8i9j0k1'。从搜索结果的 feed_id 获取",
                },
                "xsec_token": {
                    "type": "string",
                    "description": "xsec token（从搜索结果中获取），用于构建可访问的笔记详情链接",
                },
            },
            "required": ["feed_id"],
        },
    },
]


# ---------------------------------------------------------------------------
# Handler 函数（供 server.py 路由）
# ---------------------------------------------------------------------------
async def handle_xhs_search_notes(arguments: dict) -> str:
    """处理 xhs_search_notes 调用"""
    keyword = arguments.get("keyword", "")
    count = min(arguments.get("count", 5), 20)

    if not keyword:
        return "[错误] 请提供搜索关键词 keyword"

    return _do_search(keyword, count)


async def handle_xhs_get_feed_detail(arguments: dict) -> str:
    """处理 xhs_get_feed_detail 调用"""
    feed_id = arguments.get("feed_id", "")
    xsec_token = arguments.get("xsec_token", "")

    if not feed_id:
        return "[错误] 请提供笔记 feed_id"

    return _do_detail(feed_id, xsec_token)
