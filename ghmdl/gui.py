"""GHMirrorDL 图形界面主程序（App）：侧边导航、下载页、镜像节点页、设置页与事件循环。

自绘控件与主题已拆分到 ui_theme / ui_controls / ui_panels，本模块只负责页面组装与业务交互。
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
from . import ui_theme
from .engine import DownloadEngine
from .mirrors import (
    DEFAULT_MIRRORS, ProbeResult, filename_from_url, is_github_url, normalize_url, pick_total, probe_mirrors, rank_results,
)
from .engines import (
    create_engine, filter_mirrors_for_url, kind_label, kind_name, probe_engines, resolve_input, suggest_name,
)
from .ui_theme import *  # noqa: F401,F403
from .ui_theme import _ease_out, _round_rect  # noqa: F401
from .ui_controls import *  # noqa: F401,F403
from .ui_panels import *  # noqa: F401,F403
from .gui_pages import PagesMixin
from .gui_actions import ActionsMixin


class App(PagesMixin, ActionsMixin):
    def __init__(self, root: tk.Tk):
        self.root = root
        try:
            dpi = root.winfo_fpixels("1i")
            ui_theme._S = max(1.0, min(2.25, round((dpi / 96.0) * 4) / 4.0))
        except Exception:
            ui_theme._S = 1.0
        self.cfg = cfgmod.load_config()
        self._engine_info = probe_engines()
        self.engine_kind = "http"
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.engine: DownloadEngine | None = None
        self.phase = "idle"  # idle / probing / downloading / paused / verifying
        self.probe_results: dict[str, ProbeResult] = {}
        self.last_total = 0
        self.current_page = None
        self._closed = False
        self._page_anim_id = 0
        self._page_order = ["download", "nodes", "settings"]

        self._setup_window()
        self._build_ui()
        self.toast = Toast(root)
        self._sync_option_widgets(initial=True)
        self._update_buttons()
        self._reset_progress()
        self._show_page("download", animate=False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll)

    # ------------------------------------------------------------------ 窗口
    def _setup_window(self):
        r = self.root
        r.title(f"{APP_TITLE} v{__version__}")
        r.configure(bg=BG)
        w, h = sp(1100), sp(760)
        r.minsize(sp(1000), sp(752))
        try:
            r.update_idletasks()
            sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2 - sp(16))
            r.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            r.geometry(f"{w}x{h}")
        try:
            ico = resource_path("assets/icon.ico")
            if IS_WIN and os.path.exists(ico):
                r.iconbitmap(ico)
        except Exception:
            pass

    # ------------------------------------------------------------------ 构建界面
    def _build_ui(self):
        root = self.root
        # ---- 侧边栏 ----
        self.sidebar = tk.Frame(root, bg=SIDEBAR, width=sp(190))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        top = tk.Frame(self.sidebar, bg=SIDEBAR)
        top.pack(fill="x", padx=sp(18), pady=(sp(22), sp(20)))
        logo = tk.Canvas(top, width=sp(34), height=sp(34), bg=SIDEBAR, highlightthickness=0)
        logo.pack(side="left")
        _round_rect(logo, 0, 0, sp(34), sp(34), sp(10), fill="#3f7dff", outline="#5d93ff")
        cx, cy = sp(17), sp(17)
        logo.create_line(cx, cy - sp(8), cx, cy + sp(3), fill="#ffffff", width=max(2, sp(2.4)), capstyle="round")
        logo.create_line(cx - sp(5), cy - sp(2), cx, cy + sp(3.5), cx + sp(5), cy - sp(2), fill="#ffffff",
                         width=max(2, sp(2.4)), capstyle="round", joinstyle="round")
        logo.create_line(cx - sp(8), cy + sp(7), cx + sp(8), cy + sp(7), fill="#ffffff", width=max(2, sp(2.2)), capstyle="round")
        tf = tk.Frame(top, bg=SIDEBAR)
        tf.pack(side="left", padx=(sp(10), 0))
        tk.Label(tf, text="GHMirrorDL", bg=SIDEBAR, fg=FG, font=F(11.5, "bold")).pack(anchor="w")
        tk.Label(tf, text="镜像加速下载器", bg=SIDEBAR, fg=DIM, font=F(8.2)).pack(anchor="w", pady=(sp(1), 0))

        self.nav_items: dict[str, NavItem] = {}
        for key, text, icon in (("download", "下载", "download"), ("nodes", "镜像节点", "nodes"), ("settings", "设置", "settings")):
            item = NavItem(self.sidebar, key, text, icon, self._on_nav, bg=SIDEBAR)
            item.pack(fill="x", padx=sp(12), pady=sp(3))
            self.nav_items[key] = item

        bottom = tk.Frame(self.sidebar, bg=SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=sp(18), pady=sp(16))
        tk.Label(bottom, text="本机环境", bg=SIDEBAR, fg=DIM, font=F(8.2)).pack(anchor="w")
        tk.Label(bottom, text=hardware.system_label(), bg=SIDEBAR, fg=MUTED, font=F(8.4),
                 wraplength=sp(154), justify="left").pack(anchor="w", pady=(sp(3), sp(10)))
        tk.Label(bottom, text=f"v{__version__} · MIT License", bg=SIDEBAR, fg=DIM, font=F(8.2)).pack(anchor="w")

        # ---- 内容容器 ----
        self.container = tk.Frame(root, bg=BG)
        self.container.pack(side="left", fill="both", expand=True, padx=sp(26), pady=(sp(20), sp(16)))

        self.pages: dict[str, tk.Frame] = {}
        self.pages["download"] = self._build_download_page()
        self.pages["nodes"] = self._build_nodes_page()
        self.pages["settings"] = self._build_settings_page()

    # ------------------------------------------------------------------ 页面切换
    def _on_nav(self, key: str):
        self._show_page(key, animate=True)

    def _show_page(self, name: str, animate: bool = True):
        if name not in self.pages:
            return
        old_name = self.current_page
        if old_name == name:
            return
        old = self.pages.get(old_name) if old_name else None
        new = self.pages[name]
        self.current_page = name
        for k, item in self.nav_items.items():
            item.set_active(k == name)
        if old is not None:
            old.place_forget()
        new.place(x=0, y=0, relwidth=1, relheight=1)
        new.tkraise()
        self._page_anim_id += 1
        if not animate:
            new.place_configure(x=0)
            return
        aid = self._page_anim_id
        steps = 9
        dx = sp(24)

        def step(i: int):
            if aid != self._page_anim_id or self._closed:
                return
            try:
                if not new.winfo_exists():
                    return
            except tk.TclError:
                return
            t = i / steps
            new.place_configure(x=int(dx * (1.0 - _ease_out(t))))
            if i < steps:
                self.root.after(16, lambda: step(i + 1))

        step(0)

    # ------------------------------------------------------------------ 选项联动
    def _on_auto_toggle(self, value: bool):
        self.auto_var.set(bool(value))
        self._sync_option_widgets()

    def _sync_option_widgets(self, initial: bool = False):
        if not hasattr(self, "auto_var"):
            auto0 = bool(self.cfg.get("auto_threads", True) and self.cfg.get("auto_chunk", True))
            self.auto_var = tk.BooleanVar(self.root, value=auto0)
        auto = bool(self.auto_var.get())
        if hasattr(self, "auto_toggle") and self.auto_toggle.value != auto:
            self.auto_toggle.set_value(auto, fire=False, animate=False)
        if auto:
            plan = hardware.recommend_plan(None)
            self.threads_var.set(str(plan["threads"]))
            self.chunk_var.set("2")
        if hasattr(self, "threads_input"):
            self.threads_input.set_enabled(not auto)
            self.chunk_input.set_enabled(not auto)

    def _collect_plan(self, total: int | None) -> dict:
        if self.auto_var.get():
            return hardware.recommend_plan(total)
        try:
            t = int(float(self.threads_var.get().strip() or "0"))
        except Exception:
            t = 0
        try:
            c = float(self.chunk_var.get().strip() or "0")
        except Exception:
            c = 0.0
        return hardware.recommend_plan(total, threads=t if t > 0 else None, chunk_mb=c if c > 0 else None)

    # ------------------------------------------------------------------ 镜像源设置
    def _on_mirror_toggle(self, idx: int, value: bool):
        try:
            self.cfg["mirrors"][idx]["enabled"] = bool(value)
            cfgmod.save_config(self.cfg)
        except Exception:
            return
        if self.phase == "idle":
            self._prefill_mirror_rows()
            self._refresh_summary()

    def _on_reset_mirrors(self):
        self.cfg["mirrors"] = [dict(m) for m in DEFAULT_MIRRORS]
        for m in self.cfg["mirrors"]:
            m.setdefault("enabled", True)
        cfgmod.save_config(self.cfg)
        self._build_mirror_rows()
        self._prefill_mirror_rows()
        self._refresh_summary()
        self.toast.show("已恢复默认镜像源列表", kind="info", duration=2200)

    # ------------------------------------------------------------------ 镜像列表
    def _enabled_mirror_names(self) -> list[str]:
        return [m["name"] for m in self.cfg.get("mirrors", []) if m.get("enabled", True)]

    def _prefill_mirror_rows(self):
        self.probe_results.clear()
        self.node_list.set_items(self._enabled_mirror_names())
        self._refresh_summary()

    def _update_probe_row(self, res: ProbeResult):
        self.probe_results[res.name] = res
        self.node_list.update_result(res)

    def _apply_ranking(self, ranked: list[ProbeResult], total: int):
        self.node_list.set_ranking(ranked)
        self.last_total = total or 0
        self._refresh_summary(ranked, total)

    def _refresh_summary(self, ranked: list[ProbeResult] | None = None, total: int | None = None):
        if ranked is None:
            results = [self.probe_results[n] for n in self._enabled_mirror_names() if n in self.probe_results]
            ok = [r for r in results if r.ok]
            ranked = rank_results(results) if results else []
            total = self.last_total if total is None else total
        ok = [r for r in ranked if r.ok]
        if ok:
            best = ok[0]
            self.best_label.configure(text=f"{best.name}  ·  {best.speed_text}", fg=GREEN)
            self.probe_meta_label.configure(
                text=f"最近测速 {time.strftime('%H:%M:%S')}" + (f"  ·  文件大小 {fmt_bytes(total)}" if total else "")
            )
        elif ranked:
            self.best_label.configure(text="没有可用节点", fg=RED)
            self.probe_meta_label.configure(text=f"最近测速 {time.strftime('%H:%M:%S')}  ·  请检查网络或稍后重试")
        else:
            self.best_label.configure(text="尚未测速", fg=MUTED)
            self.probe_meta_label.configure(text="测速结果会按实测速度排序，并标注失败原因")

    # ------------------------------------------------------------------ 日志
    def _clear_log(self):
        self.log_panel.clear()

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self._append_log(f"[{ts}] {msg}")

    def _append_log(self, line: str):
        if self._closed:
            return
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 状态与按钮
    def _set_status(self, text: str, color: str = FG):
        self.status_var.set(text)
        try:
            self.status_label.configure(fg=color)
        except tk.TclError:
            pass

    def _update_buttons(self):
        p = self.phase
        busy = p in ("probing", "downloading", "paused", "verifying")
        if busy:
            for b in (self.start_btn, self.speed_btn):
                if b.winfo_manager():
                    b.pack_forget()
            if not self.pause_btn.winfo_manager():
                self.pause_btn.pack(side="left")
            if not self.cancel_btn.winfo_manager():
                self.cancel_btn.pack(side="left", padx=(sp(10), 0))
        else:
            for b in (self.pause_btn, self.cancel_btn):
                if b.winfo_manager():
                    b.pack_forget()
            if not self.start_btn.winfo_manager():
                self.start_btn.pack(side="left")
            if not self.speed_btn.winfo_manager():
                self.speed_btn.pack(side="left", padx=(sp(10), 0))
            if self.start_btn.winfo_x() > self.speed_btn.winfo_x():
                self.start_btn.pack_configure(before=self.speed_btn)
        self.start_btn.set_enabled(not busy)
        self.speed_btn.set_enabled(not busy)
        self.pause_btn.set_enabled(p in ("downloading", "paused"))
        self.cancel_btn.set_enabled(p in ("downloading", "paused"))
        self.pause_btn.set_text("继续" if p == "paused" else "暂停")
        if hasattr(self, "rescan_btn"):
            self.rescan_btn.set_enabled(not busy)
        phase_text = {"idle": ("就绪", MUTED), "probing": ("测速中", ACCENT),
                      "downloading": ("下载中", ACCENT), "paused": ("已暂停", YELLOW),
                      "verifying": ("校验中", VIOLET)}.get(p, ("就绪", MUTED))
        if hasattr(self, "phase_label"):
            self.phase_label.configure(text=phase_text[0], fg=phase_text[1])

    def _reset_progress(self):
        self.progress.set_target(0, animate=False)
        self.progress.set_phase("idle")
        self.percent_var.set("0.0%")
        self.percent_label.configure(fg=ACCENT)
        self.stat_speed.set("—")
        self.stat_done.set("0 B / 0 B")
        self.stat_eta.set("--:--")
        self.stat_active.set("0 / 0")
        self.stat_mirror.set("自动选择")
        self.file_var.set("还没有开始下载")
        self._set_status("等待任务", FG)

    # ------------------------------------------------------------------ 关闭
    def _on_close(self):
        if self.engine is not None and self.phase in ("downloading", "paused", "verifying"):
            if not messagebox.askyesno("正在下载", "任务尚未完成，确定退出吗？\n（退出后再次打开并下载同一链接可断点续传）", parent=self.root):
                return
            try:
                self.engine.cancel()
            except Exception:
                pass
        self._closed = True
        try:
            self._persist_prefs()
            cfgmod.save_config(self.cfg)
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


def enable_dpi_awareness():
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_gui() -> int:
    enable_dpi_awareness()
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0
