"""GHMirrorDL 图形界面主程序（App · v1.0.2）：顶部胶囊导航、柔和浅色卡片式布局、页面滑动动效。"""
from __future__ import annotations

import ctypes
import os
import queue
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from . import APP_NAME, __version__
from . import config as cfgmod
from . import hardware
from . import ui_theme
from .engines import probe_engines
from .ui_theme import (
    ACCENT, ACCENT_DARK, ACCENT_SOFT, BG, BORDER, DIM, FG, GREEN, GREEN_SOFT, MUTED, RED,
    RED_SOFT, SURFACE, SURFACE_2, TEXT, VIOLET, VIOLET_SOFT, WHITE, YELLOW, YELLOW_SOFT,
    F, _ease_out, _round_rect, draw_glyph, resource_path, sp,
)
from .ui_controls import PillLabel, SegNav, Toast
from .gui_pages import PagesMixin
from .gui_actions import ActionsMixin

IS_WIN = sys.platform == "win32"


class App(PagesMixin, ActionsMixin):
    def __init__(self, root: tk.Tk, enable_drop: bool = False):
        self.root = root
        try:
            dpi = root.winfo_fpixels("1i")
            ui_theme._S = max(1.0, min(2.25, round((dpi / 96.0) * 4) / 4.0))
        except Exception:
            ui_theme._S = 1.0
        ui_theme.init_fonts()
        self.cfg = cfgmod.load_config()
        self._engine_info = probe_engines()
        self.engine_kind = "http"
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.engine = None
        self.phase = "idle"          # idle / probing / downloading / paused / verifying
        self.probe_results: dict = {}
        self.last_total = 0
        self.current_page = None
        self._closed = False
        self._page_anim_id = 0
        self._page_order = ["download", "nodes", "settings"]
        self._dnd_mode = "none"
        self.last_done_dest = ""
        self._is_speedtest = False

        # Release 解析状态
        self.release_info = None
        self.release_seq = 0
        self._release_timer = None
        self._release_explicit = False
        self._release_loaded = False
        self.release_card_visible = False
        self.progress_card_visible = False
        self._suppress_url_watch = False

        # ---- 绑定变量 ----
        self.url_var = tk.StringVar(value="")
        self.dir_var = tk.StringVar(value=self.cfg.get("save_dir") or cfgmod.default_download_dir())
        self.sha_var = tk.StringVar(value="")
        self.token_var = tk.StringVar(value=self.cfg.get("github_token") or "")
        self.auto_var = tk.BooleanVar(value=bool(self.cfg.get("auto_threads", True)))
        t0 = int(float(self.cfg.get("threads") or 0))
        c0 = float(self.cfg.get("chunk_mb") or 0)
        self.threads_var = tk.StringVar(value=str(t0) if t0 > 0 else "")
        self.chunk_var = tk.StringVar(value=(f"{c0:g}") if c0 > 0 else "")

        self._setup_window()
        self._build_ui()
        self.toast = Toast(root)
        self._sync_option_widgets(initial=True)
        self._reset_progress()
        self._update_buttons()
        self._sync_download_layout()
        self._show_page("download", animate=False)
        self._bind_shortcuts()
        if enable_drop:
            self._setup_dnd()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(90, self._poll)

    # ------------------------------------------------------------------ 窗口
    def _setup_window(self):
        r = self.root
        r.title(f"{APP_NAME} v{__version__} · 极速下载器")
        r.configure(bg=BG)
        w, h = sp(1120), sp(800)
        r.minsize(sp(980), sp(700))
        try:
            r.update_idletasks()
            sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2 - sp(12))
            r.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            r.geometry(f"{w}x{h}")
        try:
            ico = resource_path("assets/icon.ico")
            if IS_WIN and os.path.exists(ico):
                r.iconbitmap(ico)
        except Exception:
            pass

    # ------------------------------------------------------------------ 顶部导航 + 页面容器
    def _build_ui(self):
        root = self.root
        bar = tk.Frame(root, bg=BG, height=sp(62))
        bar.pack(fill="x")
        bar.pack_propagate(False)
        inner = tk.Frame(bar, bg=BG)
        inner.pack(fill="both", expand=True, padx=sp(30), pady=(sp(10), sp(2)))

        brand = tk.Frame(inner, bg=BG)
        brand.pack(side="left")
        logo = tk.Canvas(brand, width=sp(36), height=sp(36), bg=BG, highlightthickness=0, bd=0)
        logo.pack(side="left")
        _round_rect(logo, 0, 0, sp(36), sp(36), sp(11), fill=ACCENT, outline=ACCENT)
        draw_glyph(logo, "download", sp(18), sp(18), sp(9.0), WHITE, width=sp(2.0))
        tf = tk.Frame(brand, bg=BG)
        tf.pack(side="left", padx=(sp(10), 0))
        tk.Label(tf, text="GHMirrorDL", bg=BG, fg=TEXT, font=F(13.2, "bold")).pack(side="left")
        self.version_pill = PillLabel(tf, text=f"v{__version__}", fg=ACCENT_DARK, bg=ACCENT_SOFT,
                                      font_size=7.8, height=20, bg_parent=BG, padx=8)
        self.version_pill.pack(side="left", padx=(sp(8), 0), pady=(sp(2), 0))

        self.nav = SegNav(inner, [("download", "下载"), ("nodes", "节点"), ("settings", "设置")],
                          self._on_nav, bg=BG)
        self.nav.pack(side="right", pady=(sp(4), 0))

        self.body = tk.Frame(root, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.pages: dict[str, tk.Frame] = {}
        self._build_download_page()
        self._build_nodes_page()
        self._build_settings_page()
        for p in self.pages.values():
            p.place(relx=0, rely=0, relwidth=1, relheight=1)
            p.place_forget()

    def _on_nav(self, key: str):
        if key == self.current_page:
            return
        self._show_page(key, animate=True)

    def _show_page(self, name: str, animate: bool = True):
        if name not in self.pages:
            return
        old_name = self.current_page
        if old_name == name:
            self.nav.set_active(name, animate=False)
            return
        try:
            direction = 1 if self._page_order.index(name) > self._page_order.index(old_name) else -1
        except Exception:
            direction = 1
        for k, p in self.pages.items():
            if k != name:
                p.place_forget()
        new = self.pages[name]
        new.place(relx=0, rely=0, relwidth=1, relheight=1, x=0, y=0)
        new.lift()
        self.nav.set_active(name, animate=animate)
        self.current_page = name
        if name == "settings":
            try:
                self._update_plan_hint()
                self.settings_scroll.bind_wheel_tree()
                self.settings_scroll.scroll_to_top()
            except Exception:
                pass
        if animate and old_name is not None:
            self._page_anim_id += 1
            token = self._page_anim_id
            offset = direction * sp(18)
            total = 10

            def step(i: int):
                if self._closed or token != self._page_anim_id:
                    return
                t = _ease_out(i / total)
                x = int(round(offset * (1.0 - t)))
                try:
                    new.place_configure(x=x)
                except Exception:
                    return
                if i < total:
                    self.root.after(14, lambda: step(i + 1))
                else:
                    try:
                        new.place_configure(x=0)
                    except Exception:
                        pass

            step(0)

    # ------------------------------------------------------------------ 选项同步与布局
    def _sync_option_widgets(self, initial: bool = False):
        cfg = self.cfg
        self.auto_var.set(bool(cfg.get("auto_threads", True)))
        try:
            t0 = int(float(cfg.get("threads") or 0))
            self.threads_var.set(str(t0) if t0 > 0 else "")
            c0 = float(cfg.get("chunk_mb") or 0)
            self.chunk_var.set(f"{c0:g}" if c0 > 0 else "")
        except Exception:
            pass
        self.dir_var.set(cfg.get("save_dir") or cfgmod.default_download_dir())
        self.token_var.set(cfg.get("github_token") or "")
        self._sync_manual_visibility()
        self._refresh_save_dir_label()
        try:
            self._update_buttons()
        except Exception:
            pass

    def _persist_prefs(self):
        try:
            auto = bool(self.auto_var.get())
            self.cfg["auto_threads"] = auto
            self.cfg["auto_chunk"] = auto
            if not auto:
                try:
                    self.cfg["threads"] = int(float(self.threads_var.get().strip() or 0))
                except Exception:
                    self.cfg["threads"] = 0
                try:
                    self.cfg["chunk_mb"] = float(self.chunk_var.get().strip() or 0)
                except Exception:
                    self.cfg["chunk_mb"] = 0.0
            self.cfg["save_dir"] = self.dir_var.get().strip() or cfgmod.default_download_dir()
            self.cfg["github_token"] = self.token_var.get().strip()
            cfgmod.save_config(self.cfg)
        except Exception:
            pass

    def _sync_download_layout(self):
        try:
            for w in (self.release_card, self.progress_card):
                w.pack_forget()
            if self.release_card_visible:
                self.release_card.pack(fill="x", pady=(sp(12), 0))
            if self.progress_card_visible:
                self.progress_card.pack(fill="x", pady=(sp(12), 0))
            if self.feature_footer.winfo_manager():
                self.feature_footer.pack_forget()
            if not (self.release_card_visible or self.progress_card_visible):
                self.feature_footer.pack(fill="x")
            try:
                self.dl_scroll.bind_wheel_tree()
                self.dl_scroll.canvas.configure(scrollregion=self.dl_scroll.canvas.bbox("all"))
            except Exception:
                pass
        except Exception:
            pass

    # ------------------------------------------------------------------ 状态与按钮
    def _set_status(self, text: str, color: str = MUTED):
        soft = {
            ACCENT: ACCENT_SOFT, GREEN: GREEN_SOFT, YELLOW: YELLOW_SOFT,
            RED: RED_SOFT, VIOLET: VIOLET_SOFT, MUTED: SURFACE_2,
        }.get(color, SURFACE_2)
        fg = {ACCENT: ACCENT_DARK, GREEN: GREEN, YELLOW: YELLOW, RED: RED, VIOLET: VIOLET, MUTED: MUTED}.get(color, MUTED)
        try:
            self.status_pill.set(text, fg=fg, bg=soft, dot=color)
        except Exception:
            pass

    def _update_buttons(self):
        p = self.phase
        busy = p in ("probing", "downloading", "paused", "verifying")
        try:
            self.url_box.set_busy(busy)
        except Exception:
            pass
        self.pause_btn.set_enabled(p in ("downloading", "paused"))
        self.cancel_btn.set_enabled(p in ("downloading", "paused"))
        self.pause_btn.set_text("继续" if p == "paused" else "暂停")
        self.speed_btn.set_enabled(not busy)
        try:
            self.rescan_btn.set_enabled(not busy)
            self.release_refresh_btn.set_enabled(not busy and (self.release_card_visible or bool(self.release_info)))
        except Exception:
            pass
        for b in (self.pause_btn, self.cancel_btn, self.open_btn, self.speed_btn):
            b.pack_forget()
        if p in ("downloading", "paused"):
            self.pause_btn.pack(side="left")
            self.cancel_btn.pack(side="left", padx=(sp(8), 0))
            self.pause_btn.set_enabled(True)
            self.cancel_btn.set_enabled(True)
        elif p in ("probing", "verifying"):
            self.pause_btn.set_enabled(False)
            self.cancel_btn.set_enabled(False)
        else:
            if self.last_done_dest and os.path.exists(self.last_done_dest):
                self.open_btn.pack(side="left")
        self.speed_btn.pack(side="right")

    def _reset_progress(self):
        self.progress.set_phase("idle")
        self.progress.set_target(0, animate=False)
        self.percent_var.set("--")
        self.percent_label.configure(fg=ACCENT)
        self.stat_speed.set("—")
        self.stat_done.set("0 B / 0 B")
        self.stat_eta.set("--:--")
        self.stat_active.set("0 / 0")
        self.stat_mirror.set("自动选择")
        self.file_var.set("准备下载…")
        self._set_status("就绪", MUTED)

    def _show_progress_card(self):
        if not self.progress_card_visible:
            self.progress_card_visible = True
            self._sync_download_layout()

    # ------------------------------------------------------------------ 快捷键 / 右键菜单
    def _bind_shortcuts(self):
        self.root.bind_all("<Control-l>", self._focus_url, add="+")
        self.root.bind_all("<Control-L>", self._focus_url, add="+")
        self.root.bind_all("<Control-v>", self._on_ctrl_v, add="+")
        self.root.bind_all("<Control-V>", self._on_ctrl_v, add="+")
        self.url_input.bind("<Button-3>", self._show_url_menu, add="+")
        self.url_box.bind("<Button-3>", self._show_url_menu)
        try:
            self.token_input.entry.bind("<FocusOut>", self._on_token_blur, add="+")
        except Exception:
            pass

    def _focus_url(self, _e=None):
        try:
            self.url_box.entry.focus_set()
            self.url_box.entry.selection_range(0, "end")
        except Exception:
            pass
        return "break"

    def _on_token_blur(self, _e=None):
        try:
            self.cfg["github_token"] = self.token_var.get().strip()
            cfgmod.save_config(self.cfg)
        except Exception:
            pass

    # ------------------------------------------------------------------ 关闭
    def _on_close(self):
        if self.engine is not None and self.phase in ("downloading", "paused", "verifying"):
            if not messagebox.askyesno("正在下载", "任务尚未完成，确定退出吗？\n（退出后再次打开并下载同一链接可断点续传）",
                                       parent=self.root):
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
    from . import dnd

    enable_dpi_awareness()
    root = dnd.create_root()
    try:
        root.configure(bg=BG)
        root.title(APP_NAME)
    except Exception:
        pass
    App(root, enable_drop=True)
    root.mainloop()
    return 0
