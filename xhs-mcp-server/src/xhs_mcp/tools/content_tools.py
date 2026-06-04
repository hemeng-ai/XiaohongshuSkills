"""
内容类 MCP Tools — AI 洗稿与配图搜索。
不依赖 CDP，可独立使用。
- xhs_rewrite: DeepSeek API 洗稿
- xhs_search_images: Unsplash / LoremFlickr 搜图
"""
import os
import random
import tempfile

from ..shared.config import get_deepseek_api_key, get_unsplash_access_key


def _do_rewrite(feeds_content: str, custom_prompt: str = "") -> str:
    """用 DeepSeek API 洗稿（同步调用）。"""
    api_key = get_deepseek_api_key()
    if not api_key or api_key.startswith("??"):
        return "[错误] DeepSeek API Key 未配置。请在 .env 中设置 DEEPSEEK_API_KEY"

    try:
        from openai import OpenAI
    except ImportError:
        return "[错误] 请安装 openai: pip install openai"

    prompt = custom_prompt or (
        "你是一个小红书博主，擅长写程序员/技术类爆款文案。"
        "根据以下参考笔记的内容，写一篇全新的小红书笔记。\n\n"
        "要求：\n"
        "- 标题在20字符以内（约10个中文字），要有钩子感\n"
        "- 用真人朋友圈讲故事的口吻，不要AI味\n"
        "- 结构：钩子→痛点→方案→优势→价格→CTA\n"
        "- 不要用'首先/其次/最后/总而言之'这种词\n"
        "- emoji不超过3个\n"
        "- 不要编造具体数字\n\n"
        "输出格式：\n"
        "标题：xxx\n"
        "正文：xxx\n\n"
        f"=== 参考笔记 ===\n{feeds_content}"
    )

    try:
        client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com",
            timeout=60.0,
        )
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一个小红书内容创作者，擅长技术类文案。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.8,
            max_tokens=2000,
        )
        return response.choices[0].message.content or "[错误] DeepSeek 返回为空"
    except Exception as e:
        return f"[错误] DeepSeek API 调用失败：{e}"


def _do_search_images(keywords: list[str], count: int = 3) -> str:
    """搜索配图（同步调用）。

    优先级：Unsplash API → LoremFlickr 兜底
    返回 Markdown 格式结果。
    """
    access_key = get_unsplash_access_key()
    images = []

    for kw in keywords[:count]:
        # 尝试 Unsplash
        if access_key and not access_key.startswith("??"):
            try:
                from unsplash_client import UnsplashClient
                tmpdir = tempfile.mkdtemp(prefix="xhs_img_")
                client = UnsplashClient(access_key, tmpdir)
                # search_images 返回本地路径列表
                paths = client.search_images(count=1, keywords=[kw])
                if paths:
                    images.append({"path": paths[0], "source": "unsplash", "keyword": kw})
                    continue
            except Exception:
                pass

        # 兜底 LoremFlickr
        try:
            from loremflickr_client import LoremFlickrClient
            client = LoremFlickrClient()
            results = client.search(kw, limit=1)
            if results:
                url = results[0] if isinstance(results[0], str) else results[0].get("url", "")
                if url:
                    images.append({"path": url, "source": "loremflickr", "keyword": kw})
        except Exception:
            pass

    if not images:
        return f"未找到与 {keywords} 相关的配图素材"

    lines = [f"## 🖼️ 配图搜到 {len(images)} 张\n"]
    for i, img in enumerate(images, 1):
        lines.append(f"### {i}. {img['keyword']}")
        lines.append(f"- 来源：{img['source']}")
        lines.append(f"- 路径/URL：{img['path']}")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# MCP Tool Schema
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "xhs_rewrite",
        "description": (
            "用 DeepSeek AI 将参考笔记洗稿成新的小红书文案。"
            "输入参考笔记的正文（可多篇拼接），返回含标题+正文的新文案。"
            "不需要 CDP/浏览器，可直接使用。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds_content": {
                    "type": "string",
                    "description": "参考笔记的正文内容，可粘贴多篇拼接",
                },
                "custom_prompt": {
                    "type": "string",
                    "description": "自定义洗稿提示词（可选），不传则使用默认爆款 prompt",
                },
            },
            "required": ["feeds_content"],
        },
    },
    {
        "name": "xhs_search_images",
        "description": (
            "搜索小红书配图素材。输入英文关键词（如 'coding laptop coffee'），"
            "从 Unsplash（优先）和 LoremFlickr（兜底）搜索免费可商用图片。"
            "不需要 CDP/浏览器，可直接使用。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "英文搜索关键词，如 ['developer desk', 'tech workspace', 'night coding']",
                },
                "count": {
                    "type": "integer",
                    "description": "返回图片数量（默认3，最大10）",
                    "default": 3,
                },
            },
            "required": ["keywords"],
        },
    },
]


# ---------------------------------------------------------------------------
# Handler 函数
# ---------------------------------------------------------------------------
async def handle_xhs_rewrite(arguments: dict) -> str:
    """处理 xhs_rewrite"""
    feeds_content = arguments.get("feeds_content", "")
    custom_prompt = arguments.get("custom_prompt", "")

    if not feeds_content:
        return "[错误] 请提供参考笔记内容 feeds_content"

    result = _do_rewrite(feeds_content, custom_prompt)
    return f"## ✍️ 洗稿结果\n\n{result}"


async def handle_xhs_search_images(arguments: dict) -> str:
    """处理 xhs_search_images"""
    keywords = arguments.get("keywords", [])
    count = min(arguments.get("count", 3), 10)

    if not keywords:
        return "[错误] 请提供搜索关键词 keywords"

    return _do_search_images(keywords, count)
