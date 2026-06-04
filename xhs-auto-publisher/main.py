"""
小红书自动运营工作流 - 主入口

流程：搜索同行笔记 → DeepSeek 洗稿 → 去重检查 → 自动发布
支持：定时发布 / 调度循环 / 内容去重
"""
import json
import os
import random
import sys
import time
import subprocess
from datetime import datetime, timedelta

# 加载 .env 文件（优先读取环境变量中的 API Key）
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass  # python-dotenv 未安装时静默回退，依赖系统环境变量

# 确保脚本目录在 path 中
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILLS_SCRIPTS = os.path.join(SCRIPT_DIR, "XiaohongshuSkills", "scripts")
sys.path.insert(0, SKILLS_SCRIPTS)

from chrome_launcher import ensure_chrome, restart_chrome
from cdp_publish import XiaohongshuPublisher, CDPError
from image_downloader import ImageDownloader
from image_generator import ImageGenerator
from dedup import ContentDedup
from xhs_utils import xhs_title_length

# 小红书标题最大字符数（中文1、英文/数字0.5）
MAX_TITLE = 20


def trim_title(title: str, max_len: int = MAX_TITLE) -> str:
    """如果标题超长，从末尾逐步裁剪直到不超过限制"""
    if xhs_title_length(title) <= max_len:
        return title
    # 从末尾逐个去掉字符，每次去掉后重新计算
    while xhs_title_length(title) > max_len and len(title) > 1:
        title = title[:-1]
    return title


# profile 可覆盖的字段（这些字段从profile JSON merge到config）
PROFILE_FIELDS = ["search_keyword", "search_count", "rewrite_prompt", "account_name", "scheduled_times"]


def list_profiles() -> list[str]:
    """列出 profiles/ 目录下所有可用的 profile（不含模板）"""
    profiles_dir = os.path.join(SCRIPT_DIR, "profiles")
    if not os.path.exists(profiles_dir):
        return []
    profiles = []
    for f in os.listdir(profiles_dir):
        if f.endswith(".json") and not f.startswith("_"):
            profiles.append(f[:-5])  # 去掉 .json
    return sorted(profiles)


def load_config(profile: str | None = None):
    """加载 config.json 配置，可选加载 profile 覆盖内容策略。

    profile=None: 只用 config.json（向后兼容）
    profile='xxx': 加载 profiles/xxx.json，其内容策略字段覆盖 config.json
    """
    config_path = os.path.join(SCRIPT_DIR, "config.json")
    if not os.path.exists(config_path):
        print(f"[ERROR] 配置文件不存在: {config_path}")
        print("[提示] 请复制 config.json.example 为 config.json 并填入配置")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    # 加载 profile（如果指定）
    if profile:
        profile_path = os.path.join(SCRIPT_DIR, "profiles", f"{profile}.json")
        if not os.path.exists(profile_path):
            print(f"[ERROR] Profile 不存在: {profile_path}")
            available = list_profiles()
            if available:
                print(f"[提示] 可用的 profile: {', '.join(available)}")
            else:
                print("[提示] profiles/ 目录为空，请先创建 profile JSON")
            sys.exit(1)

        with open(profile_path, "r", encoding="utf-8") as f:
            profile_cfg = json.load(f)

        # 移除注释字段
        profile_cfg.pop("_说明", None)
        profile_name = profile_cfg.pop("name", profile)

        print(f"[Profile] 加载内容策略: {profile_name} ({profile}.json)")

        # merge: profile 字段覆盖 config
        for field in PROFILE_FIELDS:
            if field in profile_cfg:
                config[field] = profile_cfg[field]

    # API Key 优先从环境变量读取，config.json 中的值做回退
    config["deepseek_api_key"] = os.environ.get("DEEPSEEK_API_KEY") or config.get("deepseek_api_key", "")
    config["dashscope_api_key"] = os.environ.get("DASHSCOPE_API_KEY") or config.get("dashscope_api_key", "")
    config["unsplash_access_key"] = os.environ.get("UNSPLASH_ACCESS_KEY") or config.get("unsplash_access_key", "")

    # 校验必填项
    api_key = config.get("deepseek_api_key", "")
    if not api_key or "你的" in api_key:
        print("[ERROR] 请设置环境变量 DEEPSEEK_API_KEY 或在 config.json 中填入 deepseek_api_key")
        sys.exit(1)

    wx_key = config.get("dashscope_api_key", "")
    if not wx_key or "你的" in wx_key:
        print("[警告] 未配置 DASHSCOPE_API_KEY，万相AI生图将不可用（LoremFlickr搜图兜底）")

    # 校验 profile 必填字段
    if profile:
        missing = []
        for f in ["search_keyword", "rewrite_prompt"]:
            val = config.get(f, "")
            if not val or "你的" in str(val):
                missing.append(f)
        if missing:
            print(f"[ERROR] Profile '{profile}.json' 缺少必填字段: {', '.join(missing)}")
            sys.exit(1)
    else:
        # 无 profile 时检查 config.json 是否包含内容策略字段
        has_content = config.get("search_keyword") and config.get("rewrite_prompt")
        has_default = all("你的" not in str(config.get(k, "")) for k in ["search_keyword", "rewrite_prompt"])
        if not (has_content and has_default):
            available = list_profiles()
            print(f"[提示] config.json 未配置内容策略字段，请使用 --profile 指定策略")
            if available:
                print(f"[提示] 可用的 profile: {', '.join(available)}")
            print(f"[提示] 用法: python main.py --profile <名称>  或  python main.py --profile <名称> --schedule")
            sys.exit(1)

    return config


def call_deepseek_rewrite(config, feeds_text: str) -> dict:
    """调用 DeepSeek API 洗稿，返回 {"title": str, "content": str}"""
    from openai import OpenAI

    client = OpenAI(
        api_key=config["deepseek_api_key"],
        base_url="https://api.deepseek.com",
    )

    prompt = config["rewrite_prompt"].format(
        count=len(feeds_text.split("---笔记")),
        feeds_content=feeds_text,
    )

    print(f"[洗稿] 正在调用 DeepSeek API 洗稿... (原文 {len(feeds_text)} 字)")

    response = client.chat.completions.create(
        model="deepseek-chat",
        max_tokens=2000,
        temperature=0.8,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.choices[0].message.content.strip()

    # 解析标题和正文
    title = ""
    content = ""

    title_match_start = raw.find("【标题】")
    body_match_start = raw.find("【正文】")

    if title_match_start != -1 and body_match_start != -1:
        title = raw[title_match_start + 4 : body_match_start].strip()
        content = raw[body_match_start + 4 :].strip()
    elif title_match_start != -1:
        title = raw[title_match_start + 4 :].split("\n")[0].strip()
        content = "\n".join(raw[title_match_start + 4 :].split("\n")[1:]).strip()

    if not title or not content:
        lines = raw.strip().split("\n")
        title = lines[0].strip().lstrip("#").strip()
        content = "\n".join(lines[1:]).strip()

    print(f"[洗稿] 完成 → 标题: {title[:40]}...")

    # 标题超长保护：自动裁剪至合规长度
    if xhs_title_length(title) > MAX_TITLE:
        print(f"[裁剪] 标题超长({xhs_title_length(title)}字符)，自动裁剪...")
        title = trim_title(title)
        print(f"[裁剪] 裁剪后: {title}")

    return {"title": title, "content": content}


def prepare_images(config, title: str, content: str) -> list[str]:
    """准备发布配图组合（4-5张：AI主图 + Unsplash/LoremFlickr + 本地图库）"""
    wx_key = config.get("dashscope_api_key", "")
    if "你的" in wx_key:
        wx_key = ""

    unsplash_key = config.get("unsplash_access_key", "")
    if "你的" in unsplash_key:
        unsplash_key = ""

    generator = ImageGenerator(dashscope_api_key=wx_key, unsplash_access_key=unsplash_key)
    keywords = config.get("image_keywords") or []
    return generator.generate_images(title=title, content=content, image_keywords=keywords)


def get_next_scheduled_time(config) -> str:
    """从配置中获取下一个定时发布时间，返回 "yyyy-MM-dd HH:mm" 或空字符串"""
    import re

    times_list = config.get("scheduled_times")
    if isinstance(times_list, list) and times_list:
        return _next_from_time_slots(times_list)

    raw = (config.get("scheduled_time") or "").strip()
    if not raw:
        return ""

    if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", raw):
        return raw

    now = datetime.now()
    rel_match = re.match(r"^\+(\d+)(h|m|min)$", raw)
    if rel_match:
        amount = int(rel_match.group(1))
        unit = rel_match.group(2)
        if unit in ("m", "min"):
            target = now + timedelta(minutes=amount)
        else:
            target = now + timedelta(hours=amount)
        return target.strftime("%Y-%m-%d %H:%M")

    return ""


def _next_from_time_slots(times_list: list[str]) -> str:
    """从多时段列表计算下一个发布时间"""
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")

    for slot in times_list:
        try:
            dt = datetime.strptime(f"{today_str} {slot}", "%Y-%m-%d %H:%M")
            if dt > now:
                return dt.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            continue

    if times_list:
        try:
            tomorrow = now + timedelta(days=1)
            dt = datetime.strptime(f"{tomorrow.strftime('%Y-%m-%d')} {times_list[0]}", "%Y-%m-%d %H:%M")
            return dt.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass

    return ""


def _extract_note_content(note_data: dict) -> str:
    """从笔记详情中提取正文，去除纯话题标签，优先取实质内容。

    Returns:
        适合用于洗稿的正文文本
    """
    import re

    desc = (note_data.get("desc") or "").strip()
    if not desc:
        # 无desc，尝试其他可能的正文字段
        desc = (note_data.get("content") or note_data.get("raw_text") or "").strip()
        return desc

    # 分离话题标签和正文内容
    # 小红书话题格式：#话题名  或  #话题名[话题ID]
    tag_pattern = re.compile(r"#[\w一-鿿\U0001f300-\U0001f9ff‍♂️♀️✨️]+(\[[\w\d]+\])?\s*")
    clean = tag_pattern.sub("", desc).strip()

    # 如果去除标签后还有足够的内容，返回清洗后的文本
    if len(clean) >= 10:
        return clean

    # desc 几乎全是话题标签，尝试从 tagList 提取标签描述
    tag_list = note_data.get("tagList") or []
    tag_texts = []
    for t in tag_list:
        name = t.get("name") or t.get("tagName") or ""
        tag_desc = t.get("desc") or t.get("description") or ""
        if name:
            tag_texts.append(f"#{name}")
        if tag_desc:
            tag_texts.append(tag_desc)

    if tag_texts:
        return "标签：" + " ".join(tag_texts) + "\n" + clean

    # 最后兜底：返回原始 desc（即使是话题标签也可以提供给AI理解主题）
    return desc


def main(config: dict | None = None):
    if config is None:
        config = load_config()

    print("=" * 60)
    print(f"  小红书自动运营工作流")
    print(f"  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    print(f"[配置] 搜索关键词: {config['search_keyword']}")
    print(f"[配置] 抓取数量: {config['search_count']}")

    # 1. 启动 Chrome
    print(f"\n[Chrome] 正在启动 Chrome (CDP 调试模式)...")
    ensure_chrome(port=config["port"], headless=config.get("headless", False),
                  account=config.get("account_name", "default"))

    # 2. 连接
    publisher = XiaohongshuPublisher(
        host=config["host"],
        port=config["port"],
        account_name=config.get("account_name", "default"),
    )
    publisher.connect()

    # 3. 检查登录
    print(f"\n[登录] 检查登录状态...")
    if not publisher.check_login():
        print("[ERROR] 未登录，请先登录")
        publisher.disconnect()
        sys.exit(1)
    print(f"[登录] [OK] 创作者中心已登录")

    if not publisher.check_home_login():
        print("[ERROR] 主站未登录")
        publisher.disconnect()
        sys.exit(1)
    print(f"[登录] [OK] 主站已登录")

    # 4. 搜索同行笔记
    keyword_cfg = config["search_keyword"]
    count = config["search_count"]
    # 如果是数组，随机取1个关键词（每次运行不同搜索方向）
    if isinstance(keyword_cfg, list):
        keyword = random.choice(keyword_cfg)
        print(f"\n[搜索] 关键词池 {len(keyword_cfg)} 个，随机选: {keyword}")
    else:
        keyword = keyword_cfg
        print(f"\n[搜索] 搜索关键词: {keyword}")
    search_result = publisher.search_feeds(keyword=keyword)
    feeds = search_result.get("feeds", [])[:count]

    if not feeds:
        print("[ERROR] 未搜索到任何笔记")
        publisher.disconnect()
        sys.exit(1)
    print(f"[搜索] 找到 {len(feeds)} 条笔记")

    # 5. 获取笔记详情
    feeds_text_parts = []
    for idx, feed in enumerate(feeds[:count], 1):
        feed_id = feed.get("id") or ""
        xsec_token = feed.get("xsecToken") or feed.get("xsec_token") or ""

        # 先从搜索结果提取标题（新版字段：noteCard.displayTitle）
        note_card = feed.get("noteCard", {})
        if isinstance(note_card, str):
            try:
                note_card = json.loads(note_card)
            except (json.JSONDecodeError, TypeError):
                note_card = {}
        title = note_card.get("displayTitle") or "(无标题)"
        content_text = ""

        if feed_id and xsec_token:
            try:
                detail = publisher.get_feed_detail(feed_id=feed_id, xsec_token=xsec_token)
                if detail:
                    note_data = detail.get("note", {}) or {}
                    title = note_data.get("title") or title
                    content_text = _extract_note_content(note_data)
                    print(f"  [{idx}] 详情获取成功: {feed_id} (正文{len(content_text)}字)")
                else:
                    print(f"  [{idx}] 详情获取失败: {title[:30]}...")
            except Exception as e:
                print(f"  [{idx}] 详情获取异常（跳过）: {str(e)[:50]}")
        else:
            print(f"  [{idx}] 缺少必要参数，跳过详情获取")

        print(f"  [{idx}] {title[:50]}...")
        feeds_text_parts.append(f"---笔记{idx}---\n标题：{title}\n{content_text}")

        # 限速：模拟人工浏览节奏，避免触发风控
        is_last = idx >= len(feeds[:count])
        if not is_last:
            gap_s = random.uniform(5, 10)
            print(f"  [限速] 等待 {gap_s:.1f}s（笔记间隔）...")
            time.sleep(gap_s)

            # 每5条额外长暂停
            if idx % 5 == 0:
                pause_s = random.uniform(15, 30)
                print(f"  [限速] 连续 {idx} 条，额外暂停 {pause_s:.1f}s ...")
                time.sleep(pause_s)

    feeds_text = "\n\n".join(feeds_text_parts)

    # 6. DeepSeek 洗稿
    print(f"\n{'='*40}")
    rewritten = call_deepseek_rewrite(config, feeds_text)

    # 保存草稿
    draft_dir = os.path.join(SCRIPT_DIR, "output")
    os.makedirs(draft_dir, exist_ok=True)
    draft_file = os.path.join(draft_dir, f"draft_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
    with open(draft_file, "w", encoding="utf-8") as f:
        f.write(f"标题：{rewritten['title']}\n\n正文：\n{rewritten['content']}")
    print(f"[存档] 洗稿结果已保存至: {draft_file}")

    # 7. 去重检查
    dedup = ContentDedup(history_file=os.path.join(SCRIPT_DIR, "output", "history.json"))
    dedup_result = dedup.check(rewritten["title"], rewritten["content"])
    if not dedup_result.get("ok", True):
        print("[去重] 内容重复，跳过发布")
        publisher.disconnect()
        return

    # 8. 生成配图
    print(f"\n[配图] 根据内容自动生成配图组合...")
    try:
        image_paths = prepare_images(config, rewritten["title"], rewritten["content"])
        if not image_paths:
            raise RuntimeError("没有生成任何配图")
    except RuntimeError as e:
        print(f"[ERROR] 配图获取失败: {e}")
        publisher.disconnect()
        sys.exit(2)

    # 9. 解析定时发布时间
    post_time = get_next_scheduled_time(config)
    if post_time:
        print(f"[定时] 计划发布时间: {post_time}")

    # 10. 发布
    mode_text = "定时发布" if post_time else "立即发布"
    print(f"\n[发布] 开始{mode_text}到小红书...")
    print(f"[发布] 正在填表并发布...")
    try:
        publisher.publish(
            title=rewritten["title"],
            content=rewritten["content"],
            image_paths=image_paths,
            post_time=post_time,
        )
        print("FILL_STATUS: READY_TO_PUBLISH")
        note_link = publisher._click_publish(post_time or "")
        print("PUBLISH_STATUS: PUBLISHED")
        if note_link:
            print(f"[pipeline] Note published at: {note_link}")

        print("\n" + "=" * 60)
        print("  [OK] 发布成功！")
        print(f"  标题: {rewritten['title']}")
        print(f"  草稿: {draft_file}")
        print("=" * 60)
        dedup.record(rewritten["title"], rewritten["content"])
    except CDPError as e:
        print(f"\n[ERROR] 发布失败: {e}")
        sys.exit(2)
    finally:
        publisher.disconnect()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="小红书自动运营工作流")
    parser.add_argument("--once", action="store_true", help="只执行一次")
    parser.add_argument("--schedule", action="store_true",
                        help="启用调度循环（按 profile 的 scheduled_times 或 publish_frequency_hours 自动运行）")
    parser.add_argument("--profile", type=str, default=None,
                        help="指定内容策略Profile（profiles/目录下的JSON文件名，不含.json后缀）。不指定则从config.json读取")
    parser.add_argument("--keyword", type=str, default=None,
                        help="指定搜索关键词（覆盖config/profile的关键词池。不指定则随机从词池选取）")
    args = parser.parse_args()

    # 加载配置（传入profile）
    config = load_config(profile=args.profile)
    # 命令行关键词覆盖
    if args.keyword:
        config["search_keyword"] = args.keyword

    if args.schedule:
        times_list = config.get("scheduled_times")
        if isinstance(times_list, list) and times_list:
            print(f"[调度] 多时段调度模式已启动")
            print(f"[调度] 每日时段: {', '.join(times_list)}")
            run_count = 0
            try:
                while True:
                    run_count += 1
                    print(f"\n{'=' * 60}")
                    print(f"[调度] 第 {run_count} 轮 — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                    print(f"{'=' * 60}")
                    main(config)
                    next_time_str = _next_from_time_slots(times_list)
                    if next_time_str:
                        next_dt = datetime.strptime(next_time_str, "%Y-%m-%d %H:%M")
                        wait_sec = (next_dt - datetime.now()).total_seconds()
                        if wait_sec > 0:
                            print(f"[调度] 等待 {wait_sec/60:.0f} 分钟，下次发布: {next_time_str}")
                            for _ in range(int(wait_sec)):
                                time.sleep(1)
                        else:
                            print("[调度] 下一时段已过，立即执行")
                    else:
                        print("[调度] 无可解析时段，按24小时间隔等待")
                        time.sleep(86400)
            except KeyboardInterrupt:
                print("\n[调度] 收到 Ctrl+C，已停止")
        else:
            interval_hours = float(config.get("publish_frequency_hours", 24))
            from scheduler import scheduled_main
            print(f"[调度] 固定间隔模式，间隔 {interval_hours} 小时")
            scheduled_main(lambda: main(config), interval_hours=interval_hours, once=False)
    else:
        main(config)
