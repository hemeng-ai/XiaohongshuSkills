"""
小红书运营 MCP Server — 单 Tool 模式

只暴露一个工具：xhs_run_pipeline
内部直接调用原版 main.py，零逻辑重复。

启动方式:
    python -X utf8 run_server.py
"""
import json
import os
import sys
import asyncio
import subprocess
from pathlib import Path

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------
PROJECT_DIR = Path(r"D:\ClaudeWorkSpace\xiaohongshu\xhs-auto-publisher")

# ---------------------------------------------------------------------------
# Tool 定义（只有一个！）
# ---------------------------------------------------------------------------
PIPELINE_TOOL = {
    "name": "xhs_run_pipeline",
    "description": (
        "【一键运行】小红书自动发布完整流水线：启动Chrome → 搜索同行笔记 → "
        "抓取详情 → DeepSeek AI洗稿 → 自动配图(Unsplash+LoremFlickr+本地图库) → "
        "去重检查 → 填表发布。\n\n"
        "所有参数（关键词池、洗稿风格、配图策略、发布时间）均从 config.json 和 "
        "profile 配置文件读取，无需每次手动传入。\n\n"
        "使用场景：\n"
        "- 不传参数：随机从关键词池选一个词，用默认配置跑完整流程\n"
        "- 传 keyword：指定搜索关键词，其余用预设配置\n"
        "- 传 profile：用指定内容策略（如 fullstack-dev）\n\n"
        "⚠️ 注意：需要 Chrome 已安装且 .env 中配置了 DEEPSEEK_API_KEY"
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）。不传则从 config.json 的 search_keyword 词池随机选取",
            },
            "profile": {
                "type": "string",
                "description": "内容策略 Profile 名称（可选）。如 fullstack-dev。不传则用 config.json 默认配置",
            },
        },
    },
}

# ---------------------------------------------------------------------------
# Server 实例
# ---------------------------------------------------------------------------
app = Server("xiaohongshu-mcp")


@app.list_tools()
async def handle_list_tools() -> list[Tool]:
    return [Tool(**PIPELINE_TOOL)]


@app.call_tool()
async def handle_call_tool(tool_name: str, arguments: dict) -> list[TextContent]:
    if tool_name != "xhs_run_pipeline":
        return [TextContent(type="text", text=f"[错误] 未知命令: {tool_name}")]

    keyword = (arguments.get("keyword") or "").strip()
    profile = (arguments.get("profile") or "").strip()

    # 构建命令
    cmd = [sys.executable, "main.py", "--once"]
    if profile:
        cmd.extend(["--profile", profile])
    if keyword:
        cmd.extend(["--keyword", keyword])

    try:
        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            timeout=600,  # 10分钟超时
            env={**os.environ},  # 继承环境变量（含 .env 中的 API Keys）
        )

        output = result.stdout
        if result.stderr:
            output += "\n[stderr]\n" + result.stderr

        # 判断结果
        if result.returncode == 0 and "PUBLISH_STATUS: PUBLISHED" in output:
            status = "✅ 发布成功"
        elif result.returncode == 0 and "READY_TO_PUBLISH" in output:
            status = "⚠️ 已填表但未自动点击发布，请在 Chrome 中手动点击"
        elif result.returncode == 2:
            status = "❌ 发布步骤失败"
        elif result.returncode != 0:
            status = f"❌ 流水线异常退出 (code={result.returncode})"
        else:
            status = "流水线结束"

        summary = f"{status}\n\n完整日志：\n```\n{output[-3000:]}\n```"
        return [TextContent(type="text", text=summary)]

    except subprocess.TimeoutExpired:
        return [TextContent(type="text", text="[错误] 流水线执行超时（10分钟）。请检查 Chrome 是否正常启动、网络是否畅通。")]
    except FileNotFoundError:
        return [TextContent(
            type="text",
            text=f"[错误] 找不到 main.py。请确认项目目录存在：{PROJECT_DIR}"
        )]
    except Exception as e:
        return [TextContent(type="text", text=f"[错误] 流水线执行异常: {e}")]


async def main():
    """MCP Server 入口"""
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options(),
        )


if __name__ == "__main__":
    main()
