"""
image_generator 编排层单元测试
mock 所有子模块，验证编排逻辑
"""
import os
import sys
import unittest
import tempfile
from unittest.mock import patch, MagicMock, PropertyMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from image_generator import ImageGenerator


class TestImageGeneratorInit(unittest.TestCase):
    """测试初始化"""

    def test_init_creates_dirs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            img_dir = os.path.join(tmpdir, "output", "images")
            lib_dir = os.path.join(tmpdir, "images", "library")
            gen = ImageGenerator(
                dashscope_api_key="test-key",
                output_dir=img_dir,
                library_dir=lib_dir,
            )
            self.assertTrue(os.path.isdir(img_dir))
            self.assertTrue(os.path.isdir(lib_dir))

    def test_default_dirs(self):
        """默认目录基于脚本相对路径"""
        gen = ImageGenerator(dashscope_api_key="test-key")
        self.assertIsNotNone(gen.output_dir)
        self.assertIsNotNone(gen.library_dir)


class TestGenerateImages(unittest.TestCase):
    """测试图片生成编排逻辑"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.img_dir = os.path.join(self.tmpdir, "output", "images")
        self.lib_dir = os.path.join(self.tmpdir, "images", "library")
        os.makedirs(self.img_dir, exist_ok=True)
        os.makedirs(self.lib_dir, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _create_gen(self):
        return ImageGenerator(
            dashscope_api_key="test-key",
            output_dir=self.img_dir,
            library_dir=self.lib_dir,
        )

    def _make_fake_image(self):
        """在 output/images 下创建一个假图片"""
        import uuid
        fname = os.path.join(self.img_dir, f"fake_{uuid.uuid4().hex[:6]}.jpg")
        with open(fname, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 500)
        return fname

    @patch("image_generator.WanxiangClient")
    @patch("image_generator.LoremFlickrClient")
    @patch("image_generator.DashboardRenderer")
    def test_all_sources_success(self, mock_dash, mock_lorem, mock_wanxiang):
        """万相 + LoremFlickr + 本地图库 全部成功"""
        # mock 万相
        mock_wanxiang.return_value.generate_main_image.return_value = self._make_fake_image()
        # mock LoremFlickr
        mock_lorem.return_value.search_images.return_value = [
            self._make_fake_image(),
            self._make_fake_image(),
        ]
        # mock DashboardRenderer（pick_from_library 扫描时有图片）
        # 先预填图库
        for i in range(3):
            fname = os.path.join(self.lib_dir, f"test_{i}.png")
            with open(fname, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 500)

        gen = self._create_gen()
        images = gen.generate_images("测试标题", "测试内容")
        self.assertGreaterEqual(len(images), 4)

    @patch("image_generator.WanxiangClient")
    @patch("image_generator.LoremFlickrClient")
    def test_wanxiang_failure_fallback(self, mock_lorem, mock_wanxiang):
        """万相失败时，LoremFlickr和本地图库兜底"""
        mock_wanxiang.return_value.generate_main_image.return_value = None
        mock_lorem.return_value.search_images.return_value = [
            self._make_fake_image(),
            self._make_fake_image(),
        ]
        # 填图库
        for i in range(3):
            fname = os.path.join(self.lib_dir, f"test_{i}.png")
            with open(fname, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 500)

        gen = self._create_gen()
        # 需确保 wonxiang 和 loremflickr 不与真实客户端冲突
        images = gen.generate_images("测试标题")
        self.assertGreaterEqual(len(images), 4)

    @patch("image_generator.WanxiangClient")
    @patch("image_generator.LoremFlickrClient")
    def test_fallback_kicks_in_when_short(self, mock_lorem, mock_wanxiang):
        """图片不足4张时自动补搜"""
        mock_wanxiang.return_value.generate_main_image.return_value = None
        # LoremFlickr 第一批返回1张，不足
        mock_lorem.return_value.search_images.side_effect = [
            [self._make_fake_image()],   # 第1批：1张
            [self._make_fake_image()],   # 兜底第1批：1张
            [self._make_fake_image()],   # 兜底第2批：1张
        ]
        # 图库为空 → 自动生成
        for i in range(3):
            fname = os.path.join(self.lib_dir, f"test_{i}.png")
            with open(fname, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 500)

        gen = self._create_gen()
        images = gen.generate_images("测试标题")
        self.assertGreaterEqual(len(images), 4)

    @patch("image_generator.DashboardRenderer")
    @patch("image_generator.WanxiangClient")
    @patch("image_generator.LoremFlickrClient")
    def test_all_failure_raises(self, mock_lorem, mock_wanxiang, mock_dash):
        """完全失败时应抛出 RuntimeError"""
        mock_wanxiang.return_value.generate_main_image.return_value = None
        mock_lorem.return_value.search_images.return_value = []
        # mock 仪表盘也生成失败
        mock_dash.return_value.generate.return_value = []

        gen = self._create_gen()
        with self.assertRaises(RuntimeError):
            gen.generate_images("测试标题")


class TestLibraryManagement(unittest.TestCase):
    """测试本地图库管理"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.lib_dir = os.path.join(self.tmpdir, "library")
        os.makedirs(self.lib_dir, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_scan_library_empty(self):
        gen = ImageGenerator(
            dashscope_api_key="", library_dir=self.lib_dir
        )
        result = gen._scan_library()
        self.assertEqual(len(result), 0)

    def test_scan_library_finds_images(self):
        # 创建一些图片文件
        for i in range(3):
            fname = os.path.join(self.lib_dir, f"img_{i}.png")
            with open(fname, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
            fname = os.path.join(self.lib_dir, f"img_{i}.jpg")
            with open(fname, "wb") as f:
                f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 100)

        gen = ImageGenerator(
            dashscope_api_key="", library_dir=self.lib_dir
        )
        result = gen._scan_library()
        self.assertEqual(len(result), 6)

    def test_scan_library_ignores_non_images(self):
        # 创建非图片文件
        with open(os.path.join(self.lib_dir, "readme.txt"), "w") as f:
            f.write("not an image")
        with open(os.path.join(self.lib_dir, "data.pdf"), "wb") as f:
            f.write(b"pdf content")

        gen = ImageGenerator(
            dashscope_api_key="", library_dir=self.lib_dir
        )
        result = gen._scan_library()
        self.assertEqual(len(result), 0)

    def test_pick_from_library_random_selection(self):
        # 预填图片
        for i in range(5):
            fname = os.path.join(self.lib_dir, f"img_{i}.png")
            with open(fname, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

        gen = ImageGenerator(
            dashscope_api_key="", library_dir=self.lib_dir
        )
        result = gen._pick_from_library(count=3)
        self.assertEqual(len(result), 3)
        # 所有返回路径应该在库目录内
        for path in result:
            self.assertTrue(path.startswith(self.lib_dir))


if __name__ == "__main__":
    unittest.main()
