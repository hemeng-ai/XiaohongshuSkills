"""
配置桥接层 — 读取现有项目的 config.json 和 .env，不改动原有文件。
"""
import json
import os
import sys

# 项目根目录（xiaohongshu/）
_BASE = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")
)

# xhs-auto-publisher/ 目录（config.json / .env 所在）
_PROJECT_ROOT = os.path.join(_BASE, "xhs-auto-publisher")

# scripts/ 目录（源码所在）
SCRIPTS_DIR = os.path.join(_BASE, "scripts")

# 将 scripts/ 加入 path，使 MCP Server 可以直接 import 现有模块
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)


def load_config() -> dict:
    """加载 xhs-auto-publisher/config.json"""
    config_path = os.path.join(_PROJECT_ROOT, "config.json")
    if not os.path.exists(config_path):
        return {}
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_env() -> dict:
    """加载 .env 中的环境变量"""
    try:
        from dotenv import load_dotenv
        env_path = os.path.join(_PROJECT_ROOT, ".env")
        load_dotenv(env_path)
    except ImportError:
        pass
    return {
        "DEEPSEEK_API_KEY": os.getenv("DEEPSEEK_API_KEY", ""),
        "DASHSCOPE_API_KEY": os.getenv("DASHSCOPE_API_KEY", ""),
        "UNSPLASH_ACCESS_KEY": os.getenv("UNSPLASH_ACCESS_KEY", ""),
    }


def get_deepseek_api_key() -> str:
    """获取 DeepSeek API Key（优先环境变量，其次 config.json）"""
    env = load_env()
    key = env.get("DEEPSEEK_API_KEY", "")
    if not key:
        config = load_config()
        key = config.get("deepseek_api_key", "")
    return key


def get_unsplash_access_key() -> str:
    """获取 Unsplash Access Key"""
    env = load_env()
    key = env.get("UNSPLASH_ACCESS_KEY", "")
    if not key:
        config = load_config()
        key = config.get("unsplash_access_key", "")
    return key
