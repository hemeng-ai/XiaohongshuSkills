"""
飞书 Bot 服务 - 接收飞书消息触发小红书自动运营流水线

启动方式：
  python feishu_bot.py              # 直接启动
  uvicorn feishu_bot:app --port 8080  # 通过 uvicorn

支持的命令：
  跑一次     → 触发完整发布流水线
  状态       → 查看 Chrome 连接/登录状态
  搜 <关键词> → 指定关键词跑流水线
  互动       → 触发评论互动流程
  帮助       → 显示命令列表
"""
import os
import sys
import json
import hashlib
import asyncio
import subprocess
import traceback
from datetime import datetime

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

# ---------------------------------------------------------------------------
# 配置（从 config.json + 环境变量读取）
# ---------------------------------------------------------------------------

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.join(SCRIPT_DIR, "..", "xhs-auto-publisher")
CONFIG_PATH = os.path.join(PROJECT_DIR, "config.json")

# 飞书配置（优先环境变量，兜底 config.json）
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "")
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")
FEISHU_VERIFICATION_TOKEN = os.environ.get("FEISHU_VERIFICATION_TOKEN", "")

# 尝试从 config.json 读取飞书配置
try:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            _cfg = json.load(f)
        feishu_cfg = _cfg.get("feishu", {})
        if not FEISHU_APP_ID:
            FEISHU_APP_ID = feishu_cfg.get("app_id", "")
        if not FEISHU_APP_SECRET:
            FEISHU_APP_SECRET = feishu_cfg.get("app_secret", "")
        if not FEISHU_VERIFICATION_TOKEN:
            FEISHU_VERIFICATION_TOKEN = feishu_cfg.get("verification_token", "")
except Exception:
    pass

# 飞书 API 端点
FEISHU_API_BASE = "https://open.feishu.cn/open-apis"
FEISHU_TOKEN_URL = f"{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal"
FEISHU_SEND_MSG_URL = f"{FEISHU_API_BASE}/im/v1/messages"
FEISHU_REPLY_URL_TEMPLATE = f"{FEISHU_API_BASE}/im/v1/messages/{{message_id}}/reply"

# 全局缓存 tenant_access_token
_tenant_token: str | None = None
_tenant_token_expire: float = 0.0


# ---------------------------------------------------------------------------
# FastAPI 应用
# ---------------------------------------------------------------------------

app = FastAPI(title="小红书飞书Bot", version="1.0.0")


@app.get("/health")
async def health():
    """健康检查接口"""
    return {"status": "ok", "time": datetime.now().isoformat()}


@app.post("/feishu/event")
async def feishu_event(request: Request):
    """飞书事件订阅入口"""
    body = await request.json()

    # ---- URL 验证（首次配置时飞书会发 challenge）----
    if body.get("type") == "url_verification":
        token = body.get("token", "")
        if token != FEISHU_VERIFICATION_TOKEN:
            raise HTTPException(status_code=403, detail="Invalid verification token")
        challenge = body.get("challenge")
        if not challenge:
            raise HTTPException(status_code=400, detail="Missing challenge")
        return JSONResponse({"challenge": challenge})

    # ---- 消息事件 ----
    header = body.get("header", {})
    event_type = header.get("event_type", "")
    event = body.get("event", {})

    # 只处理消息接收事件
    if event_type == "im.message.receive_v1":
        asyncio.create_task(_handle_message(event))
    # 也兼容老格式
    elif body.get("event", {}).get("type") == "message":
        asyncio.create_task(_handle_message(event))

    return JSONResponse({"code": 0})


# ---------------------------------------------------------------------------
# 消息处理
# ---------------------------------------------------------------------------

async def _handle_message(event: dict):
    """异步处理飞书消息，不阻塞事件回调"""
    try:
        message = event.get("message", {})
        chat_id = message.get("chat_id", "")
        message_id = message.get("message_id", "")

        # 解析消息文本
        content_str = message.get("content", "{}")
        try:
            content = json.loads(content_str)
        except json.JSONDecodeError:
            content = {}
        text = content.get("text", "").strip()

        if not text:
            return

        print(f"[飞书] 收到消息: chat={chat_id}, text={text}")

        # 命令路由
        reply_text = await _route_command(text, chat_id)

        # 回复消息
        if reply_text and message_id:
            await _reply_message(message_id, reply_text)

    except Exception:
        trace = traceback.format_exc()
        print(f"[飞书] 处理消息异常:\n{trace}")
        # 尝试发错误消息
        try:
            msg_id = event.get("message", {}).get("message_id", "")
            if msg_id:
                await _reply_message(msg_id, f"⚠️ 处理异常:\n{trace[-300:]}")
        except Exception:
            pass


async def _route_command(text: str, chat_id: str) -> str:
    """命令路由：根据消息文本匹配命令"""

    # ---- 跑一次 ----
    if text in ("跑一次", "发布", "发一篇"):
        return await _run_pipeline(chat_id)

    # ---- 搜 <关键词> ----
    if text.startswith("搜 ") or text.startswith("搜索 "):
        keyword = text.replace("搜 ", "").replace("搜索 ", "").strip()
        return await _run_pipeline(chat_id, keyword=keyword)

    # ---- 状态 ----
    if text == "状态":
        return await _check_status()

    # ---- 互动 ----
    if text == "互动":
        return await _run_interact(chat_id)

    # ---- 帮助 ----
    if text in ("帮助", "help", "命令", "菜单"):
        return _show_help()

    # ---- 未知命令 ----
    return _show_help(hint=f"未识别的命令: {text}")


# ---------------------------------------------------------------------------
# 命令实现
# ---------------------------------------------------------------------------

async def _run_pipeline(chat_id: str, keyword: str | None = None) -> str:
    """触发发布流水线，通过 subprocess 调用 main.py"""
    main_py = os.path.join(PROJECT_DIR, "main.py")
    if not os.path.exists(main_py):
        return "❌ 找不到 main.py，请检查项目路径"

    cmd = [sys.executable, main_py, "--once"]
    if keyword:
        # 限定搜索关键词（通过环境变量传入）
        env = os.environ.copy()
        env["XHS_SEARCH_KEYWORD"] = keyword
    else:
        env = os.environ.copy()

    try:
        print(f"[飞书] 启动流水线: {' '.join(cmd)}")
        # 异步执行，不阻塞
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=PROJECT_DIR,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # 收集输出（最多等5分钟）
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=300
            )
        except asyncio.TimeoutError:
            proc.kill()
            return "⏰ 流水线执行超时（超过5分钟），已终止"

        stdout_text = stdout.decode("utf-8", errors="replace") if stdout else ""
        stderr_text = stderr.decode("utf-8", errors="replace") if stderr else ""

        if proc.returncode == 0:
            # 提取关键信息
            title = ""
            img_count = ""
            for line in stdout_text.split("\n"):
                if "最终配图" in line:
                    img_count = line.strip()
                if "[OK]" in line and "发布" in line:
                    title_line = line.strip()
            summary = f"✅ 发布成功！\n" if title else f"✅ 流水线完成（退出码 {proc.returncode}）\n"
            if img_count:
                summary += f"{img_count}\n"
            # 截取最后20行作为日志
            tail = "\n".join(stdout_text.split("\n")[-10:])
            if len(tail) > 500:
                tail = tail[-500:]
            return summary + f"\n```\n{tail}\n```"
        else:
            err_summary = stderr_text[-300:] if stderr_text else stdout_text[-300:]
            return f"❌ 流水线失败（退出码 {proc.returncode}）\n```\n{err_summary}\n```"

    except FileNotFoundError:
        return f"❌ Python 解释器未找到: {sys.executable}"
    except Exception as e:
        return f"❌ 启动流水线异常: {e}"


async def _check_status() -> str:
    """检查 Chrome CDP 连接和登录状态"""
    try:
        # 检查端口是否在监听
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex(("127.0.0.1", 9222))
        sock.close()

        if result != 0:
            return "🔴 Chrome CDP 端口 9222 未监听\n请先启动: `python scripts/chrome_launcher.py`"

        # 尝试检查登录状态
        try:
            import websockets
            import asyncio as aio

            async def _check():
                cdp_url = "http://127.0.0.1:9222/json"
                async with httpx.AsyncClient(timeout=5) as client:
                    resp = await client.get(cdp_url)
                    tabs = resp.json()
                    if not tabs:
                        return "⚠️ Chrome 已启动但无可用标签页"
                    # 检查是否有创作者中心标签
                    for tab in tabs:
                        if "creator.xiaohongshu.com" in tab.get("url", ""):
                            return "🟢 登录正常（已检测到创作者中心标签）"
                    return "🟡 Chrome 在线，未检测到创作者中心标签（可能需要登录）"

            return await _check()
        except ImportError:
            return "🟡 Chrome CDP 端口 9222 已监听\n（websockets 未安装，无法进一步检查登录状态）"
        except Exception as e:
            return f"🟡 Chrome CDP 端口 9222 已监听\n（连接检查异常: {e}）"

    except Exception as e:
        return f"❌ 状态检查失败: {e}"


async def _run_interact(chat_id: str) -> str:
    """触发互动流程（评论/点赞等）"""
    main_py = os.path.join(PROJECT_DIR, "main.py")
    if not os.path.exists(main_py):
        return "❌ 找不到 main.py"

    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, main_py, "--interact",
            cwd=PROJECT_DIR,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=120
        )
        tail = (stdout.decode("utf-8", errors="replace")[-500:] if stdout else "")
        status = "✅" if proc.returncode == 0 else "❌"
        return f"{status} 互动流程完成\n```\n{tail}\n```"
    except asyncio.TimeoutError:
        return "⏰ 互动流程超时（超过2分钟）"
    except FileNotFoundError:
        return f"❌ Python 未找到: {sys.executable}"
    except Exception as e:
        return f"❌ 互动流程异常: {e}"


def _show_help(hint: str | None = None) -> str:
    """显示帮助信息"""
    help_text = "📋 **可用命令**\n\n"
    help_text += "• **跑一次** — 触发完整发布流水线\n"
    help_text += "• **搜 关键词** — 指定关键词跑流水线\n"
    help_text += "• **状态** — 查看 Chrome 连接/登录状态\n"
    help_text += "• **互动** — 触发评论互动流程\n"
    help_text += "• **帮助** — 显示此菜单\n"
    if hint:
        help_text = f"⚠️ {hint}\n\n{help_text}"
    return help_text


# ---------------------------------------------------------------------------
# 飞书 API 封装
# ---------------------------------------------------------------------------

async def _get_tenant_token() -> str:
    """获取 tenant_access_token（带缓存）"""
    global _tenant_token, _tenant_token_expire

    now = datetime.now().timestamp()
    if _tenant_token and _tenant_token_expire > now + 60:
        return _tenant_token

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            FEISHU_TOKEN_URL,
            json={
                "app_id": FEISHU_APP_ID,
                "app_secret": FEISHU_APP_SECRET,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        _tenant_token = data.get("tenant_access_token", "")
        expire = data.get("expire", 7200)
        _tenant_token_expire = now + expire

    return _tenant_token


async def _reply_message(message_id: str, text: str):
    """回复飞书消息"""
    try:
        token = await _get_tenant_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        body = {
            "content": json.dumps({"text": text}),
            "msg_type": "text",
        }
        url = FEISHU_REPLY_URL_TEMPLATE.format(message_id=message_id)
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, headers=headers, json=body)
            if resp.status_code != 200:
                print(f"[飞书] 回复消息失败: {resp.status_code} {resp.text}")
            else:
                print(f"[飞书] 已回复消息 {message_id}")
    except Exception as e:
        print(f"[飞书] 回复消息异常: {e}")


async def send_feishu_message(chat_id: str, text: str):
    """发送飞书消息（供外部调用）"""
    try:
        token = await _get_tenant_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        body = {
            "receive_id": chat_id,
            "content": json.dumps({"text": text}),
            "msg_type": "text",
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                FEISHU_SEND_MSG_URL,
                headers=headers,
                json=body,
                params={"receive_id_type": "chat_id"},
            )
            if resp.status_code != 200:
                print(f"[飞书] 发送消息失败: {resp.status_code} {resp.text}")
            else:
                print(f"[飞书] 已发送消息到 {chat_id}")
    except Exception as e:
        print(f"[飞书] 发送消息异常: {e}")


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  小红书飞书 Bot 服务")
    print(f"  项目路径: {PROJECT_DIR}")
    print(f"  飞书 App ID: {FEISHU_APP_ID[:8]}..." if FEISHU_APP_ID else "  飞书 App ID: 未配置")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")
