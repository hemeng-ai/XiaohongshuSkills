"""MCP Server 启动入口 — 设置路径后启动 server"""
import sys, os
import asyncio

# 将 src/ 加入 Python path
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from xhs_mcp.server import main

if __name__ == "__main__":
    asyncio.run(main())
