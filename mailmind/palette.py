"""配色主题：网页和桌面浮窗共用一套值，保证两边看起来是同一个东西。

色值取自 Color Hunt 2026 热门板与玻璃拟态通用方案：
- 雾蓝 = Glassmorphism 基础盘（#1A3A4A / #4A9CBD / #88C8E8）
- 青瓷 = Color Hunt #84A282 / #B8CFB3 / #F6E2E9 的暗色化
- 暮紫 = Noir Violet / Lunar Candy 那套霓虹紫
- 琥珀 = Color Hunt #2A1A0E / #D4621A / #F4AE52 的暗色化
"""

THEMES = {
    "mist": {
        "label": "雾蓝",
        "bg1": (22, 33, 54, 238), "bg2": (10, 16, 28, 246),
        "border": (255, 255, 255, 62),
        "shine": (255, 255, 255, 92),
        "spec": (255, 255, 255, 190),
        "ink": "#eef3fb", "ink2": "#9fb0c9", "ink3": "#7c8ea6",
        "item_bg": "rgba(255,255,255,0.055)", "item_line": "rgba(255,255,255,0.10)",
        "item_hover": "rgba(255,255,255,0.10)",
        "accent": "#7dd3fc", "warn": "#fbbf24", "hot": "#fb7185",
        "dot": "#6ee7b7",
    },
    "celadon": {
        "label": "青瓷",
        "bg1": (26, 36, 29, 240), "bg2": (12, 19, 16, 248),
        "border": (255, 255, 255, 54),
        "shine": (255, 255, 255, 78),
        "spec": (255, 255, 255, 165),
        "ink": "#f1f4ee", "ink2": "#a9b8ac", "ink3": "#7f8f7a",
        "item_bg": "rgba(255,255,255,0.05)", "item_line": "rgba(255,255,255,0.09)",
        "item_hover": "rgba(255,255,255,0.09)",
        "accent": "#b8cfb3", "warn": "#e0c68a", "hot": "#e0a0a0",
        "dot": "#8fc6a4",
    },
    "orchid": {
        "label": "暮紫",
        "bg1": (30, 20, 46, 240), "bg2": (10, 8, 16, 248),
        "border": (255, 255, 255, 66),
        "shine": (255, 255, 255, 96),
        "spec": (255, 255, 255, 200),
        "ink": "#f6f2fb", "ink2": "#b7a9ca", "ink3": "#8b7aa5",
        "item_bg": "rgba(255,255,255,0.055)", "item_line": "rgba(255,255,255,0.11)",
        "item_hover": "rgba(255,255,255,0.11)",
        "accent": "#c78bff", "warn": "#ffd166", "hot": "#f8a8d6",
        "dot": "#f8a8d6",
    },
    "amber": {
        "label": "琥珀",
        "bg1": (42, 26, 14, 242), "bg2": (20, 13, 8, 249),
        "border": (255, 238, 214, 58),
        "shine": (255, 238, 210, 88),
        "spec": (255, 238, 210, 185),
        "ink": "#fdf6ec", "ink2": "#d3b79c", "ink3": "#9a8270",
        "item_bg": "rgba(255,240,220,0.06)", "item_line": "rgba(255,238,214,0.10)",
        "item_hover": "rgba(255,240,220,0.11)",
        "accent": "#f4ae52", "warn": "#ffcc66", "hot": "#e8a8a8",
        "dot": "#e8a8a8",
    },
}

DEFAULT_THEME = "mist"

# 分类色：与 web/style.css 的 --c-* 一一对应，图标和色条都用它
_CATS = {
    "mist":    {"通知": "#7dd3fc", "账单": "#fbbf24", "课程": "#a78bfa", "工作": "#34d399",
                "订阅": "#94a3b8", "垃圾": "#64748b", "私人": "#f0abfc"},
    "celadon": {"通知": "#b8cfb3", "账单": "#e0c68a", "课程": "#b9a9c9", "工作": "#8fc6a4",
                "订阅": "#93a196", "垃圾": "#6b766c", "私人": "#dcbcc8"},
    "orchid":  {"通知": "#c78bff", "账单": "#ffd166", "课程": "#8fb4ff", "工作": "#6ee7c8",
                "订阅": "#a99ac2", "垃圾": "#6f6285", "私人": "#f8a8d6"},
    "amber":   {"通知": "#f4ae52", "账单": "#ffcc66", "课程": "#d9a06b", "工作": "#9fc98f",
                "订阅": "#a89684", "垃圾": "#6d5c4c", "私人": "#e8a8a8"},
}
for _k, _v in THEMES.items():
    _v["cats"] = _CATS[_k]
