"""
内容去重模块 — 避免发布同质化内容

追踪已发布的笔记，在新内容生成时做相似度检测。
"""
import os
import json
import hashlib
from datetime import datetime
from difflib import SequenceMatcher


class ContentDedup:
    """内容去重器：标题相似度 + 内容哈希 + 关键词频次"""

    def __init__(self, history_file: str = ""):
        if history_file:
            self.history_file = history_file
        else:
            self.history_file = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..", "..", "output", "published_history.json",
            )
        self._ensure_file()

    def _ensure_file(self):
        """确保历史文件存在"""
        parent = os.path.dirname(self.history_file)
        if parent:
            os.makedirs(parent, exist_ok=True)
        if not os.path.exists(self.history_file):
            self._save([])

    def _load(self) -> list[dict]:
        """加载发布历史"""
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _save(self, history: list[dict]):
        """保存发布历史（最多保留50条）"""
        trimmed = history[-50:]
        with open(self.history_file, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, ensure_ascii=False, indent=2)

    def _title_similarity(self, title1: str, title2: str) -> float:
        """计算两个标题的相似度（0=完全不同，1=完全相同）"""
        return SequenceMatcher(None, title1, title2).ratio()

    def _content_fingerprint(self, content: str) -> str:
        """生成内容指纹（提取关键句的哈希）"""
        # 取每段的前20个字作为特征
        lines = [line.strip() for line in content.split("\n") if len(line.strip()) > 10]
        key_segments = " ".join(lines[:5])
        return hashlib.md5(key_segments.encode("utf-8")).hexdigest()[:12]

    def _extract_keywords(self, text: str) -> set[str]:
        """从文本中提取关键词（#标签 + 核心名词）"""
        import re
        keywords = set()
        # 提取 #标签
        tags = re.findall(r"#([^\s#]+)", text)
        keywords.update(tags)
        return keywords

    def check(self, title: str, content: str) -> dict:
        """
        检查内容是否与已发布笔记重复
        返回 {"ok": True/False, "reason": str, "similar_to": str}
        """
        history = self._load()
        if not history:
            return {"ok": True, "reason": ""}

        fingerprint = self._content_fingerprint(content)
        new_keywords = self._extract_keywords(content)

        # 相似度阈值
        TITLE_SIMILAR_THRESHOLD = 0.55  # 标题相似度 > 55% 视为重复
        FINGERPRINT_MATCH = True        # 指纹完全匹配视为重复

        for item in history:
            prev_title = item.get("title", "")

            # 检查1：标题相似度
            title_sim = self._title_similarity(title, prev_title)
            if title_sim >= TITLE_SIMILAR_THRESHOLD:
                return {
                    "ok": False,
                    "reason": f"标题相似度过高 ({title_sim:.0%})，与 '{prev_title[:30]}...' 雷同",
                    "similar_to": prev_title,
                }

            # 检查2：内容指纹
            prev_fp = item.get("fingerprint", "")
            if fingerprint and prev_fp and fingerprint == prev_fp:
                return {
                    "ok": False,
                    "reason": f"内容指纹重复，与 '{prev_title[:30]}...' 高度雷同",
                    "similar_to": prev_title,
                }

            # 检查3：关键词重叠度
            prev_keywords = set(item.get("keywords", []))
            if new_keywords and prev_keywords and len(new_keywords) >= 3:
                overlap = len(new_keywords & prev_keywords)
                overlap_ratio = overlap / len(new_keywords)
                if overlap_ratio >= 0.7:  # 70%以上关键词重叠
                    return {
                        "ok": False,
                        "reason": f"关键词重叠度过高 ({overlap_ratio:.0%})，与 '{prev_title[:30]}...' 相似",
                        "similar_to": prev_title,
                    }

        return {"ok": True, "reason": ""}

    def record(self, title: str, content: str):
        """记录新发布的笔记"""
        history = self._load()
        entry = {
            "title": title,
            "fingerprint": self._content_fingerprint(content),
            "keywords": list(self._extract_keywords(content)),
            "published_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        history.append(entry)
        self._save(history)
        print(f"[去重] 已记录: {title[:40]}... (历史共 {len(history)} 条)")

    def get_history(self) -> list[dict]:
        """获取发布历史"""
        return self._load()


# ======================================================================
# CLI 测试入口
# ======================================================================

if __name__ == "__main__":
    dedup = ContentDedup()

    # 测试检查
    print("=== 去重检查测试 ===")
    result = dedup.check(
        "运动人狂喜！5天搞定专属数据系统，低至199起",
        "最近挖到一个宝藏服务...运动数据管理系统...5天快速交付...",
    )
    print(f"结果: {result}")

    # 测试记录
    dedup.record(
        "测试标题：运动数据管理系统推荐",
        "这是一篇测试内容，介绍运动数据管理系统的功能和价格...",
    )
    print(f"\n历史记录: {len(dedup.get_history())} 条")
