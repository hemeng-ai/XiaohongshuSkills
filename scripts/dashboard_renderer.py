"""
仪表盘模拟截图渲染器
使用 Pillow 手绘现代仪表盘/数据管理系统截图，用于填充本地图库
"""
import os
import random

# Pillow 字体缓存
_FONT_CACHE: dict[int, object] = {}

# 配色方案（现代仪表盘风格）
COLOR_SCHEMES = [
    {"bg": "#1a1a2e", "card": "#16213e", "accent": "#0f3460", "highlight": "#e94560", "text": "#ffffff", "sub": "#a0a0b0"},
    {"bg": "#f0f2f5", "card": "#ffffff", "accent": "#1890ff", "highlight": "#52c41a", "text": "#262626", "sub": "#8c8c8c"},
    {"bg": "#0d1117", "card": "#161b22", "accent": "#238636", "highlight": "#58a6ff", "text": "#c9d1d9", "sub": "#8b949e"},
]

# 仪表盘标题模板
DASHBOARD_TITLES = [
    ("数据概览", "仪表盘"),
    ("用户管理", "用户列表"),
    ("订单统计", "交易趋势"),
    ("系统设置", "配置中心"),
    ("报表中心", "月度汇总"),
    ("运动数据", "训练追踪"),
]

# 图片尺寸
CANVAS_SIZE = (800, 800)


def get_font(size: int = 14):
    """获取 Pillow 字体（优先系统字体，失败则用默认）"""
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    try:
        from PIL import ImageFont
        for font_name in [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]:
            try:
                font = ImageFont.truetype(font_name, size)
                _FONT_CACHE[size] = font
                return font
            except (OSError, IOError):
                continue
    except ImportError:
        pass
    try:
        from PIL import ImageFont
        font = ImageFont.load_default()
    except ImportError:
        font = None
    _FONT_CACHE[size] = font
    return font


class DashboardRenderer:
    """仪表盘截图渲染器"""

    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def generate(self, count: int = 6) -> list[str]:
        """
        生成指定数量的模拟仪表盘截图
        返回本地 PNG 文件路径列表
        """
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            print("[仪表盘] Pillow未安装，无法自动生成截图 (pip install Pillow)")
            return []

        generated = []

        for i in range(min(count, len(DASHBOARD_TITLES))):
            colors = COLOR_SCHEMES[i % len(COLOR_SCHEMES)]
            title_cn, subtitle = DASHBOARD_TITLES[i]

            filepath = os.path.join(self.output_dir, f"dashboard_{i+1:02d}.png")
            self._render_single(Image, ImageDraw, i, colors, title_cn, subtitle, filepath)
            generated.append(filepath)
            print(f"[仪表盘] 生成: dashboard_{i+1:02d}.png")

        print(f"[仪表盘] 共生成 {len(generated)} 张模拟截图")
        return generated

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _render_single(
        self,
        Image,
        ImageDraw,
        index: int,
        colors: dict,
        title_cn: str,
        subtitle: str,
        filepath: str,
    ):
        """渲染单张仪表盘截图"""
        img = Image.new("RGB", CANVAS_SIZE, colors["bg"])
        draw = ImageDraw.Draw(img)

        self._draw_topbar(draw, colors, title_cn, subtitle)
        self._draw_sidebar(draw, colors, index)
        self._draw_main_content(draw, colors, index, 200)
        self._draw_footer(draw, colors, index)

        img.save(filepath, "PNG", quality=85)

    def _draw_topbar(self, draw, colors: dict, title: str, subtitle: str):
        """绘制顶部导航栏"""
        draw.rectangle([(0, 0), (800, 56)], fill=colors["card"])
        draw.text((24, 14), f"📊 {title} — {subtitle}", fill=colors["text"], font=get_font(22))

    def _draw_sidebar(self, draw, colors: dict, index: int):
        """绘制侧边栏菜单"""
        draw.rectangle([(0, 56), (180, 800)], fill=colors["card"])
        menu_items = ["📈 数据看板", "👥 用户管理", "📋 订单列表", "⚙️ 系统配置", "📊 报表导出"]
        for j, item in enumerate(menu_items):
            y = 80 + j * 45
            is_active = (j == index % len(menu_items))
            if is_active:
                draw.rectangle([(8, y - 4), (172, y + 30)], fill=colors["accent"])
            draw.text(
                (16, y + 2),
                item,
                fill=colors["highlight"] if is_active else colors["sub"],
                font=get_font(14),
            )

    def _draw_main_content(self, draw, colors: dict, index: int, cx: int):
        """绘制主内容区（统计卡片 + 柱状图 + 表格）"""
        # 顶部统计卡片
        card_data = [
            ("总用户数", f"{random.randint(1200, 9800)}", "+12.5%"),
            ("活跃度", f"{random.randint(65, 95)}%", "+5.2%"),
        ]
        for k, (label, value, delta) in enumerate(card_data):
            card_x = cx + k * 290
            draw.rectangle([(card_x, 72), (card_x + 270, 130)], fill=colors["card"])
            draw.text((card_x + 16, 80), label, fill=colors["sub"], font=get_font(13))
            draw.text((card_x + 16, 98), value, fill=colors["text"], font=get_font(28))
            draw.text((card_x + 16 + 100, 103), delta, fill=colors["highlight"], font=get_font(14))

        # 模拟柱状图
        chart_x, chart_y = cx, 150
        draw.rectangle([(chart_x, chart_y), (chart_x + 560, chart_y + 240)], fill=colors["card"])
        draw.text((chart_x + 16, chart_y + 8), "📊 月度趋势", fill=colors["text"], font=get_font(15))
        bar_labels = ["1月", "2月", "3月", "4月", "5月", "6月"]
        bar_heights = [random.randint(30, 150) for _ in range(6)]
        bar_base = chart_y + 210
        for j, (label, h) in enumerate(zip(bar_labels, bar_heights)):
            bx = chart_x + 40 + j * 85
            draw.rectangle([(bx, bar_base - h), (bx + 55, bar_base)], fill=colors["accent"])
            draw.text((bx + 10, bar_base + 6), label, fill=colors["sub"], font=get_font(12))
            draw.text((bx + 12, bar_base - h - 20), str(h * 8), fill=colors["text"], font=get_font(11))

        # 模拟表格
        table_y = chart_y + 260
        draw.rectangle([(chart_x, table_y), (chart_x + 560, table_y + 220)], fill=colors["card"])
        draw.text((chart_x + 16, table_y + 8), "📋 最近数据", fill=colors["text"], font=get_font(15))
        # 表头
        headers = ["ID", "名称", "状态", "时间"]
        col_widths = [80, 200, 100, 140]
        hx = chart_x + 20
        for hdr, w in zip(headers, col_widths):
            draw.text((hx, table_y + 36), hdr, fill=colors["highlight"], font=get_font(13))
            hx += w
        draw.line(
            [(chart_x + 16, table_y + 56), (chart_x + 540, table_y + 56)],
            fill=colors["accent"],
        )
        # 数据行
        statuses = [
            ("已完成", colors["highlight"]),
            ("进行中", "#faad14"),
            ("待处理", colors["sub"]),
        ]
        for row_idx in range(4):
            ry = table_y + 66 + row_idx * 38
            row_data = [
                str(1000 + row_idx + index * 10),
                f"训练计划-{chr(65+row_idx+index)}",
                statuses[(row_idx + index) % 3][0],
                f"2026-05-{30-row_idx:02d}",
            ]
            rx = chart_x + 20
            for cell, w in zip(row_data, col_widths):
                cell_color = colors["text"]
                if cell in [s[0] for s in statuses]:
                    for s_name, s_color in statuses:
                        if cell == s_name:
                            cell_color = s_color
                            break
                draw.text((rx, ry), cell, fill=cell_color, font=get_font(12))
                rx += w

    def _draw_footer(self, draw, colors: dict, index: int):
        """绘制底部状态栏"""
        draw.rectangle([(0, 770), (800, 800)], fill=colors["card"])
        draw.text(
            (16, 778),
            f"© 2026 运动数据管理系统 v2.{index+1}.0  |  最后更新: 2026-05-31",
            fill=colors["sub"],
            font=get_font(12),
        )
