"""
dashboard_renderer 单元测试
Pillow 绘图逻辑测试（无需网络 mock）
"""
import os
import sys
import unittest
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from dashboard_renderer import (
    DashboardRenderer,
    get_font,
    COLOR_SCHEMES,
    DASHBOARD_TITLES,
    CANVAS_SIZE,
)


class TestGetFont(unittest.TestCase):
    """测试字体加载"""

    def test_get_font_returns_something(self):
        font = get_font(14)
        self.assertIsNotNone(font)

    def test_get_font_cache_reuses(self):
        from dashboard_renderer import _FONT_CACHE
        _FONT_CACHE.clear()
        f1 = get_font(14)
        f2 = get_font(14)
        self.assertIs(f1, f2)  # 第二次应从缓存获取

    def test_get_font_different_sizes(self):
        from dashboard_renderer import _FONT_CACHE
        _FONT_CACHE.clear()
        f1 = get_font(12)
        f2 = get_font(24)
        self.assertIsNotNone(f1)
        self.assertIsNotNone(f2)


class TestDashboardRenderer(unittest.TestCase):
    """测试仪表盘渲染"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.renderer = DashboardRenderer(output_dir=self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_generate_creates_files(self):
        result = self.renderer.generate(count=3)
        self.assertEqual(len(result), 3)
        for filepath in result:
            self.assertTrue(os.path.exists(filepath))
            self.assertTrue(filepath.endswith(".png"))

    def test_generate_creates_valid_png(self):
        """验证生成的图片是有效的 PNG 文件"""
        result = self.renderer.generate(count=1)
        self.assertEqual(len(result), 1)

        # PNG 文件魔数
        with open(result[0], "rb") as f:
            header = f.read(8)
        self.assertEqual(header[:4], b"\x89PNG")
        self.assertGreater(os.path.getsize(result[0]), 1000)  # 至少 1KB

    def test_generate_max_count(self):
        """请求超过模板数量时不应超过模板数"""
        result = self.renderer.generate(count=100)
        self.assertLessEqual(len(result), len(DASHBOARD_TITLES))

    def test_generate_zero_count(self):
        result = self.renderer.generate(count=0)
        self.assertEqual(len(result), 0)

    def test_files_naming_consistent(self):
        """文件命名规范：dashboard_01.png, dashboard_02.png..."""
        result = self.renderer.generate(count=3)
        expected_names = ["dashboard_01.png", "dashboard_02.png", "dashboard_03.png"]
        for filepath, expected in zip(result, expected_names):
            self.assertEqual(os.path.basename(filepath), expected)


class TestColorSchemes(unittest.TestCase):
    """测试配色方案完整性"""

    def test_all_schemes_have_required_keys(self):
        required = {"bg", "card", "accent", "highlight", "text", "sub"}
        for scheme in COLOR_SCHEMES:
            self.assertTrue(required.issubset(set(scheme.keys())))

    def test_dashboard_titles_not_empty(self):
        self.assertGreater(len(DASHBOARD_TITLES), 0)
        for title, subtitle in DASHBOARD_TITLES:
            self.assertIsInstance(title, str)
            self.assertIsInstance(subtitle, str)
            self.assertGreater(len(title), 0)


if __name__ == "__main__":
    unittest.main()
