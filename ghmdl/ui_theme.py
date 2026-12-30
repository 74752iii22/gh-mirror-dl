"""GHMirrorDL 界面主题（v1.0.2 · 柔和晨雾蓝灰浅色）：配色、字体、DPI 缩放、格式化与绘图工具。"""
from __future__ import annotations

import math
import os
import sys
import tkinter as tk
from tkinter import font as tkfont

IS_WIN = sys.platform == "win32"
REPO_URL = "https://github.com/74752iii22/gh-mirror-dl"

# ---------------- 柔和低饱和浅色主题（非鲜艳、非纯黑白） ----------------
BG = "#edf1f6"              # 页面背景：晨雾蓝灰
BG_TOP = "#e8eef6"          # 顶部区域略深一档
SURFACE = "#fbfcfe"         # 卡片
CARD = SURFACE
CARD_HI = "#f4f7fb"
SURFACE_2 = "#f1f5fa"       # 次级填充
SURFACE_HOVER = "#eaf0f8"
BORDER = "#d9e2ee"
BORDER_HI = "#c3d0e2"
TRACK = "#dfe6f1"
SHADOW = "#d7e0ec"
INPUT_BG = "#ffffff"
WHITE = "#ffffff"
SIDEBAR = "#eef2f7"

FG = "#2c3a4f"              # 主文字：柔和的石板蓝灰
TEXT = FG
MUTED = "#6f8199"
DIM = "#96a5b9"

ACCENT = "#5c83b8"          # 低饱和雾蓝
ACCENT_HI = "#6f94c8"
ACCENT_DARK = "#456b9c"
ACCENT_DIM = "#a9bfdc"
ACCENT_SOFT = "#e4edf8"
ACCENT_TINT = "#f3f7fc"

GREEN = "#4f9480"           # 柔和的青绿
GREEN_HI = "#5fa891"
GREEN_SOFT = "#e2efeb"
YELLOW = "#b38743"          # 柔和的琥珀
YELLOW_SOFT = "#f4ecdf"
RED = "#bd6767"             # 柔和的豆沙红
RED_SOFT = "#f7e7e7"
VIOLET = "#7f78ad"          # 柔和的雾紫
VIOLET_SOFT = "#ecebf6"


def _pick_mono() -> str:
    if IS_WIN:
        return "Consolas"
    if sys.platform == "darwin":
        return "Menlo"
    return "DejaVu Sans Mono"


FONT = "Microsoft YaHei UI" if IS_WIN else ("PingFang SC" if sys.platform == "darwin" else "Noto Sans CJK SC")
MONO = _pick_mono()

_S = 1.0


def sp(v: float) -> int:
    return int(round(v * _S))


def F(size: float, weight: str = "normal", mono: bool = False) -> tuple:
    fam = MONO if mono else FONT
    return (fam, -max(8, sp(size)), weight)


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, rel)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)


def init_fonts() -> None:
    """在 Tk 初始化后选定实际可用的中文字体。"""
    global FONT
    try:
        fams = set(tkfont.families())
    except Exception:
        return
    if IS_WIN:
        FONT = "Microsoft YaHei UI"
        return
    if sys.platform == "darwin":
        FONT = "PingFang SC"
        return
    for fam in ("Noto Sans CJK SC", "Source Han Sans CN", "WenQuanYi Micro Hei", "AR PL UMing CN", "DejaVu Sans"):
        if fam in fams:
            FONT = fam
            return


def fmt_bytes(n: float) -> str:
    n = float(max(0.0, n or 0.0))
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}"
        n /= 1024.0
    return f"{n:.2f} GB"


def fmt_speed(bps: float) -> str:
    bps = float(bps or 0.0)
    if bps >= 1024 * 1024:
        return f"{bps / 1024 / 1024:.2f} MB/s"
    if bps >= 1024:
        return f"{bps / 1024:.0f} KB/s"
    return f"{bps:.0f} B/s"


def fmt_eta(sec) -> str:
    if sec is None or sec <= 0 or sec != sec or sec == float("inf"):
        return "--:--"
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def short_text(s: str, limit: int) -> str:
    s = s or ""
    if len(s) <= limit:
        return s
    if limit <= 2:
        return s[:limit]
    half = (limit - 1) // 2
    return s[:half] + "…" + s[-(limit - half - 1):]


# ---------------------------------------------------------------- 绘图工具

def _hex_to_rgb(c: str) -> tuple[int, int, int]:
    c = (c or "#000000").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except Exception:
        return 0, 0, 0


def _mix(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return "#%02x%02x%02x" % (
        int(round(r1 + (r2 - r1) * t)),
        int(round(g1 + (g2 - g1) * t)),
        int(round(b1 + (b2 - b1) * t)),
    )


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
    """在 Canvas 上画圆角矩形，返回 item id。"""
    x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
    if x2 < x1:
        x1, x2 = x2, x1
    if y2 < y1:
        y1, y2 = y2, y1
    r = max(0.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    if r <= 0.5:
        return canvas.create_rectangle(x1, y1, x2, y2, **kw)
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=24, **kw)


def parent_bg(widget, default: str = BG) -> str:
    try:
        return str(widget.cget("bg"))
    except Exception:
        try:
            return str(widget["background"])
        except Exception:
            return default


def draw_glyph(canvas: tk.Canvas, name: str, cx: float, cy: float, sz: float, color: str, width: float | None = None):
    """绘制简洁线性图标（全部矢量绘制，无外部图片依赖）。"""
    w = max(1.6, width if width else sz * 0.17)
    cap = "round"

    def ln(*coords, ww=None):
        return canvas.create_line(*coords, fill=color, width=ww or w, capstyle=cap, joinstyle="round")

    if name == "download":
        ln(cx, cy - sz * 0.72, cx, cy + sz * 0.22)
        ln(cx - sz * 0.42, cy - sz * 0.18, cx, cy + sz * 0.24, cx + sz * 0.42, cy - sz * 0.18)
        ln(cx - sz * 0.64, cy + sz * 0.72, cx + sz * 0.64, cy + sz * 0.72)
    elif name == "link":
        ln(cx - sz * 0.56, cy + sz * 0.34, cx - sz * 0.16, cy + sz * 0.34, cx - sz * 0.02, cy + sz * 0.16)
        ln(cx - sz * 0.56, cy + sz * 0.34, cx - sz * 0.56, cy + sz * 0.02, cx - sz * 0.26, cy - sz * 0.12)
        ln(cx + sz * 0.56, cy - sz * 0.34, cx + sz * 0.16, cy - sz * 0.34, cx + sz * 0.02, cy - sz * 0.16)
        ln(cx + sz * 0.56, cy - sz * 0.34, cx + sz * 0.56, cy - sz * 0.02, cx + sz * 0.26, cy + sz * 0.12)
        ln(cx - sz * 0.18, cy + sz * 0.18, cx + sz * 0.18, cy - sz * 0.18)
    elif name == "folder":
        ln(cx - sz * 0.72, cy - sz * 0.48, cx - sz * 0.24, cy - sz * 0.48, cx - sz * 0.08, cy - sz * 0.26,
           cx + sz * 0.72, cy - sz * 0.26, cx + sz * 0.72, cy + sz * 0.54, cx - sz * 0.72, cy + sz * 0.54,
           cx - sz * 0.72, cy - sz * 0.48)
    elif name == "refresh":
        canvas.create_arc(cx - sz * 0.62, cy - sz * 0.62, cx + sz * 0.62, cy + sz * 0.62,
                          start=35, extent=285, style="arc", outline=color, width=w)
        ln(cx + sz * 0.12, cy - sz * 0.66, cx + sz * 0.48, cy - sz * 0.50, cx + sz * 0.30, cy - sz * 0.14)
    elif name == "close":
        ln(cx - sz * 0.5, cy - sz * 0.5, cx + sz * 0.5, cy + sz * 0.5)
        ln(cx + sz * 0.5, cy - sz * 0.5, cx - sz * 0.5, cy + sz * 0.5)
    elif name == "pause":
        ln(cx - sz * 0.32, cy - sz * 0.55, cx - sz * 0.32, cy + sz * 0.55, ww=w * 1.35)
        ln(cx + sz * 0.32, cy - sz * 0.55, cx + sz * 0.32, cy + sz * 0.55, ww=w * 1.35)
    elif name == "play":
        canvas.create_polygon(cx - sz * 0.36, cy - sz * 0.56, cx - sz * 0.36, cy + sz * 0.56,
                              cx + sz * 0.56, cy, fill=color, outline=color)
    elif name == "check":
        ln(cx - sz * 0.55, cy + sz * 0.02, cx - sz * 0.14, cy + sz * 0.46, cx + sz * 0.60, cy - sz * 0.44)
    elif name == "chevron_down":
        ln(cx - sz * 0.46, cy - sz * 0.22, cx, cy + sz * 0.24, cx + sz * 0.46, cy - sz * 0.22)
    elif name == "chevron_right":
        ln(cx - sz * 0.22, cy - sz * 0.46, cx + sz * 0.24, cy, cx - sz * 0.22, cy + sz * 0.46)
    elif name == "bolt":
        canvas.create_polygon(
            cx + sz * 0.12, cy - sz * 0.78, cx - sz * 0.52, cy + sz * 0.10, cx - sz * 0.04, cy + sz * 0.10,
            cx - sz * 0.16, cy + sz * 0.78, cx + sz * 0.52, cy - sz * 0.12, cx + sz * 0.04, cy - sz * 0.12,
            fill=color, outline=color,
        )
    elif name == "file":
        ln(cx - sz * 0.48, cy - sz * 0.66, cx + sz * 0.16, cy - sz * 0.66, cx + sz * 0.48, cy - sz * 0.32,
           cx + sz * 0.48, cy + sz * 0.66, cx - sz * 0.48, cy + sz * 0.66, cx - sz * 0.48, cy - sz * 0.66)
        ln(cx + sz * 0.16, cy - sz * 0.66, cx + sz * 0.16, cy - sz * 0.32, cx + sz * 0.48, cy - sz * 0.32)
    elif name == "globe":
        canvas.create_oval(cx - sz * 0.62, cy - sz * 0.62, cx + sz * 0.62, cy + sz * 0.62, outline=color, width=w)
        ln(cx - sz * 0.62, cy, cx + sz * 0.62, cy)
        canvas.create_oval(cx - sz * 0.28, cy - sz * 0.62, cx + sz * 0.28, cy + sz * 0.62, outline=color, width=w * 0.8)
    elif name == "clock":
        canvas.create_oval(cx - sz * 0.62, cy - sz * 0.62, cx + sz * 0.62, cy + sz * 0.62, outline=color, width=w)
        ln(cx, cy, cx, cy - sz * 0.36)
        ln(cx, cy, cx + sz * 0.28, cy + sz * 0.12)
    elif name == "dot":
        r = sz * 0.42
        return canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
    else:
        ln(cx - sz * 0.4, cy, cx + sz * 0.4, cy)
    return None
