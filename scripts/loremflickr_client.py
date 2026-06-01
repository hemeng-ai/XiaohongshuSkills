"""
LoremFlickr 免费搜图客户端
无需 API Key，基于 LoremFlickr 服务的图片搜索与下载
"""
import os
import requests
from datetime import datetime

# 配置常量
LOREMFLICKR_BASE = "https://loremflickr.com"
LOREMFLICKR_SIZE = "800/800"

# 默认搜图关键词
DEFAULT_KEYWORDS = [
    "technology workspace",
    "web development",
    "programming code",
]

# 兜底关键词（当默认关键词不够时使用）
FALLBACK_KEYWORDS = [
    "digital dashboard",
    "modern office",
    "software design",
]


class LoremFlickrClient:
    """LoremFlickr 免费搜图客户端"""

    def __init__(self, output_dir: str):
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
        搜索并下载图片，返回本地路径列表
        自动兜底：主关键词不够时用备选补足
        """
        primary = keywords if keywords else DEFAULT_KEYWORDS
        images = self._download_from_loremflickr(primary, count)

        # 兜底1：extra_keywords
        if len(images) < count and extra_keywords:
            remaining = count - len(images)
            extra = self._download_from_loremflickr(extra_keywords, remaining)
            images.extend(extra)

        # 兜底2：FALLBACK_KEYWORDS
        if len(images) < count:
            remaining = count - len(images)
            fallback = self._download_from_loremflickr(FALLBACK_KEYWORDS, remaining)
            images.extend(fallback)

        return images[:count]

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _download_from_loremflickr(self, keywords: list[str], count: int) -> list[str]:
        """从 LoremFlickr 下载图片"""
        images = []
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }

        for kw in keywords:
            if len(images) >= count:
                break
            try:
                kw_formatted = kw.replace(" ", ",")
                url = f"{LOREMFLICKR_BASE}/{LOREMFLICKR_SIZE}/{kw_formatted}"
                resp = requests.get(url, headers=headers, timeout=15, allow_redirects=True)

                if resp.status_code == 200 and len(resp.content) > 5000:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filepath = os.path.join(
                        self.output_dir,
                        f"loremflickr_{timestamp}_{len(images)+1}.jpg",
                    )
                    with open(filepath, "wb") as f:
                        f.write(resp.content)
                    images.append(filepath)
                    print(f"[LoremFlickr] {kw} -> {filepath}")
                else:
                    print(f"[LoremFlickr] '{kw}' 返回异常(size={len(resp.content)})")
            except Exception as e:
                print(f"[LoremFlickr] '{kw}' 请求失败: {e}")

        return images
