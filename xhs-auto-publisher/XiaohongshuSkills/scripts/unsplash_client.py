"""
Unsplash API 搜图客户端
通过 Unsplash API 搜索高质量图片，作为 LoremFlickr 的升级替代。
需要 Unsplash Access Key（在 config.json 或环境变量 UNSPLASH_ACCESS_KEY 中配置）。
"""
import os
import random
import time
import requests
from datetime import datetime

# Unsplash API 配置
UNSPLASH_API_BASE = "https://api.unsplash.com"
UNSPLASH_SEARCH_URL = f"{UNSPLASH_API_BASE}/search/photos"

# 默认搜图关键词（英文，Unsplash 对英文支持更好）
DEFAULT_KEYWORDS = [
    "programming code",
    "web development",
    "software dashboard",
    "tech workspace",
]

# 兜底关键词
FALLBACK_KEYWORDS = [
    "technology office",
    "digital design",
    "modern computer",
    "startup desk",
]


class UnsplashClient:
    """Unsplash API 搜图客户端，搜图质量优于 LoremFlickr"""

    def __init__(self, access_key: str, output_dir: str):
        """
        Args:
            access_key: Unsplash API Access Key
            output_dir: 图片输出目录
        """
        self.access_key = access_key
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def search_images(
        self,
        count: int = 2,
        keywords: list[str] | None = None,
        extra_keywords: list[str] | None = None,
    ) -> list[str]:
        """
        搜索并下载图片，返回本地路径列表。
        自动兜底：主关键词不够时用备选关键词补足。

        Args:
            count: 需要下载的图片数量
            keywords: 优先使用的搜索关键词
            extra_keywords: 第一轮兜底关键词
        Returns:
            本地图片路径列表
        """
        primary = keywords if keywords else DEFAULT_KEYWORDS
        images = self._search_and_download(primary, count)

        # 兜底1：extra_keywords
        if len(images) < count and extra_keywords:
            remaining = count - len(images)
            extra = self._search_and_download(extra_keywords, remaining)
            images.extend(extra)

        # 兜底2：FALLBACK_KEYWORDS
        if len(images) < count:
            remaining = count - len(images)
            fallback = self._search_and_download(FALLBACK_KEYWORDS, remaining)
            images.extend(fallback)

        return images[:count]

    def is_available(self) -> bool:
        """检查 API Key 是否有效"""
        return bool(self.access_key) and "你的" not in self.access_key and len(self.access_key) > 10

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _search_and_download(self, keywords: list[str], count: int) -> list[str]:
        """对每个关键词搜索并下载图片"""
        images = []
        # 随机翻页，避免每次都拿相同结果
        page = random.randint(1, 3)

        for kw in keywords:
            if len(images) >= count:
                break
            try:
                results = self._search_photos(kw, per_page=min(count - len(images), 5), page=page)
                for photo in results:
                    if len(images) >= count:
                        break
                    path = self._download_photo(photo, kw)
                    if path:
                        images.append(path)
            except Exception as e:
                print(f"[Unsplash] '{kw}' 搜索失败: {e}")

        return images

    def _search_photos(self, query: str, per_page: int = 5, page: int = 1) -> list[dict]:
        """调用 Unsplash Search API，返回 photo 对象列表"""
        headers = {
            "Authorization": f"Client-ID {self.access_key}",
            "Accept-Version": "v1",
        }
        params = {
            "query": query,
            "per_page": per_page,
            "page": page,
            "orientation": "landscape",
        }

        resp = requests.get(UNSPLASH_SEARCH_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()

        data = resp.json()
        results = data.get("results", [])
        print(f"[Unsplash] '{query}' → 找到 {len(results)} 张图")
        return results

    def _download_photo(self, photo: dict, keyword: str) -> str | None:
        """下载单张 Unsplash 照片到本地"""
        try:
            # 使用 regular 尺寸（1080px 宽，适合小红书）
            img_url = photo.get("urls", {}).get("regular", "")
            if not img_url:
                return None

            # Unsplash API 指南：下载时添加这些参数不是必须的，但最好有 User-Agent
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            }

            resp = requests.get(img_url, headers=headers, timeout=20)
            resp.raise_for_status()

            if len(resp.content) < 5000:
                print(f"[Unsplash] 图片过小({len(resp.content)}B)，跳过")
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
            safe_kw = keyword.replace(" ", "_")[:20]
            filename = f"unsplash_{safe_kw}_{timestamp}.jpg"
            filepath = os.path.join(self.output_dir, filename)

            with open(filepath, "wb") as f:
                f.write(resp.content)

            photo_id = photo.get("id", "?")
            author = photo.get("user", {}).get("name", "unknown")
            print(f"[Unsplash] {keyword} → {filename} (by {author}, id={photo_id})")

            # Unsplash API 指南要求的速率限制：每小时50次请求（Demo级）
            # 每次下载后小等一会，避免触发限制
            time.sleep(0.3)

            return filepath

        except Exception as e:
            print(f"[Unsplash] 下载失败: {e}")
            return None


# ======================================================================
# CLI 测试入口
# ======================================================================

if __name__ == "__main__":
    import argparse
    import sys as _sys

    parser = argparse.ArgumentParser(description="Unsplash 搜图测试")
    parser.add_argument("--keyword", default="programming code")
    parser.add_argument("--count", type=int, default=2)
    parser.add_argument("--key", default=os.environ.get("UNSPLASH_ACCESS_KEY", ""))
    args = parser.parse_args()

    if not args.key or "你的" in args.key:
        print("[ERROR] 请设置环境变量 UNSPLASH_ACCESS_KEY 或传入 --key")
        _sys.exit(1)

    client = UnsplashClient(access_key=args.key, output_dir="../../output/images")
    images = client.search_images(count=args.count, keywords=[args.keyword])
    print(f"\n[OK] 共下载 {len(images)} 张图片:")
    for i, img in enumerate(images):
        print(f"  {i+1}. {img}")
