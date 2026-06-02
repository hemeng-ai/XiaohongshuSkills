"""
图片自动生成模块 - 多图组合策略（编排层）
  第1张：通义万相 Wan2.6-T2I AI 主图
  第2-3张：Unsplash API 高质量搜图（主），LoremFlickr 免费搜图（兜底）
  ?4-5??images/library/ ??????
  共 4-5 张组合发布
"""
import os
import random

from wanxiang_client import WanxiangClient
from unsplash_client import UnsplashClient
from loremflickr_client import LoremFlickrClient
from dashboard_renderer import DashboardRenderer

# 本地图库路径（相对于项目根目录）
LIBRARY_DIR_NAME = "images/library"

# 支持的图片格式
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class ImageGenerator:
    """图片自动生成器：万相主图 + LoremFlickr搜图 + 本地图库"""

    def __init__(
        self,
        dashscope_api_key: str = "",
        unsplash_access_key: str = "",
        output_dir: str = "",
        library_dir: str = "",
    ):
        # 输出目录
        if output_dir:
            self.output_dir = output_dir
        else:
            self.output_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..", "..", "output", "images",
            )
        os.makedirs(self.output_dir, exist_ok=True)

        # 本地图库目录
        if library_dir:
            self.library_dir = library_dir
        else:
            self.library_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..", "..", LIBRARY_DIR_NAME,
            )
        os.makedirs(self.library_dir, exist_ok=True)


        # 子模块
        self.wanxiang = WanxiangClient(
            api_key=dashscope_api_key, output_dir=self.output_dir
        )
        self.unsplash = UnsplashClient(
            access_key=unsplash_access_key, output_dir=self.output_dir
        )
        self.loremflickr = LoremFlickrClient(output_dir=self.output_dir)
        self.dashboard = DashboardRenderer(output_dir=self.library_dir)

    # ------------------------------------------------------------------
    # 主入口：生成 4-5 张图
    # ------------------------------------------------------------------

    def generate_images(self, title: str, content: str = "", image_keywords: list[str] | None = None) -> list[str]:
        """
        主入口：生成 4-5 张组合配图
        返回本地图片路径列表
        """
        print("[图片] ========== 开始生成配图组合 ==========")
        images = []

        # ---- 第1张：万相 AI 主图 ----
        print("[图片] --- 第1张：AI主图（万相Wan2.6-T2I）---")
        try:
            main_img = self.wanxiang.generate_main_image(title, content)
            if main_img:
                images.append(main_img)
                print(f"[图片] [OK] AI主图: {main_img}")
        except Exception as e:
            print(f"[图片] AI主图失败: {e}")

        # ---- 第2-3张：网络搜图（Unsplash优先，LoremFlickr兜底）----
        use_unsplash = self.unsplash.is_available()
        source_name = "Unsplash" if use_unsplash else "LoremFlickr"
        print(f"[图片] --- 第2-3张：网络搜图（{source_name}）---")

        # 随机打乱关键词，取前3个用于搜图（每次运行搜不同方向）
        kw_list = list(image_keywords) if image_keywords else []
        if kw_list:
            random.shuffle(kw_list)
            kw_list = kw_list[:3]
            print(f"[图片] 搜索关键词（打乱取前3）: {kw_list}")

        if use_unsplash:
            search_images = self.unsplash.search_images(count=2, keywords=kw_list)
            # 如果 Unsplash 返回不足，用 LoremFlickr 补
            if len(search_images) < 2:
                short = 2 - len(search_images)
                print(f"[图片] Unsplash 只返回 {len(search_images)} 张，LoremFlickr补 {short} 张")
                search_images.extend(self.loremflickr.search_images(count=short, keywords=kw_list))
        else:
            search_images = self.loremflickr.search_images(count=2, keywords=kw_list)
        images.extend(search_images)
        print(f"[图片] [OK] 搜图: {len(search_images)} 张")

        # ---- 第4-5张：本地图库 ----
        print("[图片] --- 第4-5张：本地图库截图 ---")
        library_images = self._pick_from_library(count=2)
        images.extend(library_images)
        print(f"[图片] [OK] 本地图库: {len(library_images)} 张")

        # ---- 兜底：不足4张时用搜图补 ----
        if len(images) < 4:
            shortage = 4 - len(images)
            print(f"[图片] 当前只有 {len(images)} 张，补搜 {shortage} 张...")
            if use_unsplash:
                extra = self.unsplash.search_images(count=shortage)
                if len(extra) < shortage:
                    extra.extend(self.loremflickr.search_images(
                        count=shortage - len(extra)))
            else:
                extra = self.loremflickr.search_images(count=shortage)
            images.extend(extra)

            if len(images) < 4:
                remaining = 4 - len(images)
                extra2 = self.loremflickr.search_images(
                    count=remaining,
                    extra_keywords=["technology dashboard", "digital workspace", "modern office"],
                )
                images.extend(extra2)

        print(f"[图片] ========== 最终配图: {len(images)} 张 ==========")
        for i, img in enumerate(images):
            print(f"[图片]   [{i+1}] {img}")

        if not images:
            raise RuntimeError("图片生成完全失败，无可用配图")

        return images

    # ------------------------------------------------------------------
    # 本地图库管理
    # ------------------------------------------------------------------

    def _pick_from_library(self, count: int = 2) -> list[str]:
        """? images/library/ ????????"""
        all_images = self._scan_library()

        if not all_images:
            print("[????] ??...")
            self.dashboard.generate(count=6)
            all_images = self._scan_library()

        if not all_images:
            print("[????] ??????????")
            return []

        # ??????????
        picked = random.choices(all_images, k=min(count, len(all_images)))
        for img in picked:
            print(f"[????] ??: {os.path.basename(img)}")

        return picked
    def _scan_library(self) -> list[str]:
        """扫描本地图库中的所有图片文件"""
        if not os.path.isdir(self.library_dir):
            return []
        all_images = []
        for fname in os.listdir(self.library_dir):
            ext = os.path.splitext(fname)[1].lower()
            if ext in IMAGE_EXTENSIONS:
                all_images.append(os.path.join(self.library_dir, fname))
        return all_images


# ======================================================================
# CLI 测试入口
# ======================================================================

if __name__ == "__main__":
    import argparse
    import sys as _sys

    parser = argparse.ArgumentParser(description="图片自动生成测试")
    parser.add_argument("--title", default="运动康复数据管理系统，5天交付199元起")
    parser.add_argument("--content", default="定制运动数据管理，低至199元")
    parser.add_argument("--dashscope-key", default=os.environ.get("DASHSCOPE_API_KEY", ""))
    args = parser.parse_args()

    gen = ImageGenerator(dashscope_api_key=args.dashscope_key)
    try:
        images = gen.generate_images(args.title, args.content)
        print(f"\n[OK] 共生成 {len(images)} 张图片:")
        for i, img in enumerate(images):
            print(f"  {i+1}. {img}")
    except RuntimeError as e:
        print(f"\n[FAIL] {e}")
        _sys.exit(1)
