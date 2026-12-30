"""GHMirrorDL 界面主题：配色常量、字体、DPI 缩放、格式化与绘图辅助函数。

自绘控件与页面模块（ui_controls / ui_panels / gui）共用本模块。
"""
from __future__ import annotations

import ctypes
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox
import webbrowser

from . import APP_NAME, APP_TITLE, __version__
from . import config as cfgmod
from . import hardware
from .engine import DownloadEngine
from .mirrors import (
    DEFAULT_MIRRORS, ProbeResult, filename_from_url, is_github_url, normalize_url, pick_total, probe_mirrors, rank_results,
)
from .engines import (
    create_engine, filter_mirrors_for_url, kind_label, kind_name, probe_engines, resolve_input, suggest_name,
)

# ---------------- 主题色（更柔和的深蓝调） ----------------
BG = "#0a0f1a"
SIDEBAR = "#0c1322"
CARD = "#111a2c"
CARD_HI = "#17243c"
BORDER = "#1e2c46"
BORDER_HI = "#2c4064"
FG = "#e9eef8"
MUTED = "#8b9bb5"
DIM = "#5f7190"
ACCENT = "#4d8dff"
ACCENT_HI = "#7aa8ff"
ACCENT_DIM = "#27457e"
VIOLET = "#8b6cff"
GREEN = "#34d399"
YELLOW = "#fbbf24"
RED = "#f87171"
INPUT_BG = "#0b1424"

IS_WIN = sys.platform == "win32"
REPO_URL = "https://github.com/74752iii22/gh-mirror-dl"


def _pick_font() -> str:
    if IS_WIN:
        return "Microsoft YaHei UI"
    if sys.platform == "darwin":
        return "PingFang SC"
    return "Noto Sans CJK SC"


def _pick_mono() -> str:
    if IS_WIN:
        return "Consolas"
    if sys.platform == "darwin":
        return "Menlo"
    return "DejaVu Sans Mono"


FONT = _pick_font()
MONO = _pick_mono()

# DPI 缩放系数（在 App 初始化时按屏幕 DPI 调整）
_S = 1.0


def sp(v: float) -> int:
    """按屏幕缩放把逻辑像素换算为物理像素。"""
    return int(round(v * _S))


def F(size: float, weight: str = "normal", mono: bool = False) -> tuple:
    """字体：负数字号 = 像素高度，不受系统 9pt 基准影响。"""
    fam = MONO if mono else FONT
    return (fam, -max(8, sp(size)), weight)


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, rel)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)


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
    return f"{bps / 1024:.0f} KB/s"


def fmt_eta(sec) -> str:
    if sec is None or sec <= 0 or sec != sec or sec == float("inf"):
        return "--:--"
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def pick_dest(save_dir: str, filename: str) -> str:
    """若目标文件已存在且没有续传状态，则自动改名 'name (1).ext' 避免覆盖。"""
    base = os.path.join(save_dir, filename)
    if not os.path.exists(base) or os.path.exists(base + ".ghmdl.json"):
        return base
    stem, ext = os.path.splitext(filename)
    i = 1
    while True:
        cand = os.path.join(save_dir, f"{stem} ({i}){ext}")
        if not os.path.exists(cand):
            return cand
        i += 1


# ---------------- 颜色 / 绘图工具 ----------------
def _rgb(hexstr: str) -> tuple[int, int, int]:
    h = hexstr.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a: str, b: str, t: float) -> str:
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    ar, ag, ab = _rgb(a)
    br, bg_, bb = _rgb(b)
    return "#%02x%02x%02x" % (round(ar + (br - ar) * t), round(ag + (bg_ - ag) * t), round(ab + (bb - ab) * t))


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _round_pts(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    if r <= 0.5:
        return [x1, y1, x2, y1, x2, y2, x1, y2]
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def _round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
    return canvas.create_polygon(_round_pts(x1, y1, x2, y2, r), smooth=True, splinesteps=24, **kw)


def _parent_bg(parent) -> str:
    try:
        return str(parent.cget("bg"))
    except Exception:
        return BG


# ---------------- 自绘控件 ----------------
