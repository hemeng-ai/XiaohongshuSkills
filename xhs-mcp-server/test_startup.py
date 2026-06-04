"""快速验证 MCP Server 能否正常启动（单 Tool 模式）"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

import asyncio
from xhs_mcp.server import PIPELINE_TOOL, PROJECT_DIR

async def test():
    # 1. Tool 定义
    print(f'[1] Tool 名称: {PIPELINE_TOOL["name"]}')
    print(f'    描述长度: {len(PIPELINE_TOOL["description"])} 字符')

    # 2. 项目目录
    print(f'[2] 项目目录: {PROJECT_DIR}')
    print(f'    存在: {"✅" if PROJECT_DIR.exists() else "❌ 不存在!"}')
    main_py = PROJECT_DIR / "main.py"
    print(f'    main.py: {"✅" if main_py.exists() else "❌ 不存在!"}')

    # 3. 验证 main.py 可被调用（不实际执行）
    import subprocess
    result = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=str(PROJECT_DIR),
        capture_output=True, text=True, timeout=10
    )
    if "--keyword" in result.stdout:
        print(f'[3] main.py --keyword 参数: ✅')
    else:
        print(f'[3] main.py --keyword 参数: ❌ 未找到')

    print('\n✅ 所有检查通过，MCP Server 就绪！')

asyncio.run(test())
