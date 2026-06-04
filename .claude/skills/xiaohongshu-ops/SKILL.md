---
name: xiaohongshu-ops
description: 小红书运营工作流 — 搜爆款→分析→AI洗稿→配图→发布。提到小红书/笔记/发布/洗稿/配图时触发。
tools: [xhs_search_notes, xhs_get_feed_detail, xhs_rewrite, xhs_search_images, xhs_list_accounts, xhs_check_login, xhs_publish_note, xhs_post_comment, xhs_like_note]
---

# 小红书运营自动化

## 触发条件

当用户提到以下任一关键词或场景时，自动激活此技能：
- "小红书"、"RED"、"xhs"
- "笔记"、"爆款"、"文案"
- "洗稿"、"改写"
- "发布"、"定时发布"
- "搜索小红书"、"搜一下小红书"
- "配图"、"封面图"

## 可用工具速查

| 工具 | 功能 | 需要条件 |
|------|------|----------|
| `xhs_search_notes` | 搜小红书笔记，返回标题/作者/互动数据 | Chrome CDP 端口 9222 + 已登录 |
| `xhs_get_feed_detail` | 获取单篇笔记完整内容 | Chrome CDP 端口 9222 |
| `xhs_rewrite` | DeepSeek AI 洗稿，生成新文案 | DEEPSEEK_API_KEY |
| `xhs_search_images` | 搜免费配图（Unsplash/LoremFlickr） | 无（可选 UNSPLASH_ACCESS_KEY） |
| `xhs_list_accounts` | 列出已配置的小红书账号 | 无 |
| `xhs_check_login` | 检查小红书登录状态 | Chrome CDP 端口 9222 |
| `xhs_publish_note` | 通过 CDP 自动填写发布页 | Chrome CDP 端口 9222 + 已登录 |
| `xhs_post_comment` | 发表评论 | Chrome CDP 端口 9222 + 已登录 |
| `xhs_like_note` | 点赞笔记 | Chrome CDP 端口 9222 + 已登录 |

## 标准工作流

```
用户需求
   │
   ├─ "搜小红书" ──→ xhs_search_notes ──→ 返回笔记列表
   │                    │
   │                    └─→ xhs_get_feed_detail ──→ 获取单篇完整内容
   │
   ├─ "帮我写一篇笔记" 
   │   ├── 1. xhs_search_notes 搜同类爆款（可选）
   │   ├── 2. xhs_rewrite 洗稿生成新文案
   │   ├── 3. xhs_search_images 搜配图
   │   └── 4. 展示最终文案 + 配图给用户确认
   │
   ├─ "发布笔记"
   │   ├── 1. xhs_check_login 确认登录状态
   │   ├── 2. xhs_list_accounts 确认用哪个账号
   │   └── 3. xhs_publish_note 填入发布页
   │
   └─ "评论/点赞" ──→ xhs_post_comment / xhs_like_note
```

## 重要约束

1. **CDP 前提**：搜索、详情、发布、评论、点赞都需要 Chrome 以 CDP 模式启动（端口 9222），且小红书已登录。如果用户还没启动 CDP，先提醒：
   ```
   "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
   ```
2. **发布需人工确认**：`xhs_publish_note` 只是自动填入发布页，最终需要人工在 Chrome 里检查内容并点击"发布"按钮
3. **洗稿用 DeepSeek**：`xhs_rewrite` 走 DeepSeek API，不依赖 CDP
4. **配图优先 Unsplash**：`xhs_search_images` 先用 Unsplash API，失败则走 LoremFlickr 兜底，关键词用英文
5. **发布前确认**：在调用 `xhs_publish_note` 之前，必须把最终的标题+正文+配图展示给用户确认，得到确认后再执行

## 故障排查

### Chrome CDP 连不上
- 检查 Chrome 是否以 CDP 模式启动：浏览器访问 `http://localhost:9222/json`
- 如果没有响应，关闭所有 Chrome 窗口后用 CDP 命令重新启动
- 注意：CDP 模式启动后，Chrome 会提示"Chrome 正受到自动测试软件的控制"

### 未登录小红书
- 在 CDP Chrome 窗口中手动打开 xiaohongshu.com 扫码登录
- 登录后调用 `xhs_check_login` 确认

### DeepSeek API 报错
- 检查 `.env` 中 `DEEPSEEK_API_KEY` 是否配置
- 检查 API 余额是否充足
