"""GHMirrorDL 图形界面（tkinter，自绘深色主题，跨平台自适应）。"""
from __future__ import annotations

import ctypes
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, APP_TITLE, __version__
from . import config as cfgmod
from . import hardware
from .engine import DownloadEngine
from .mirrors import (
    ProbeResult, filename_from_url, normalize_url, pick_total, probe_mirrors, rank_results,
)

# ---------------- 主题色 ----------------
BG = "#0d1117"
CARD = "#161b22"
CARD_ALT = "#1c2128"
BORDER = "#30363d"
FG = "#e6edf3"
MUTED = "#8b949e"
DIM = "#6e7681"
ACCENT = "#2f81f7"
ACCENT_HOVER = "#4493f8"
GREEN = "#3fb950"
RED = "#f85149"
YELLOW = "#d29922"
ENTRY_BG = "#0d1117"

IS_WIN = sys.platform == "win32"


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


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = cfgmod.load_config()
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.engine: DownloadEngine | None = None
        self.phase = "idle"  # idle / probing / downloading / paused / verifying
        self.row_by_name: dict[str, str] = {}
        self.probe_results: dict[str, ProbeResult] = {}
        self._closed = False

        self._setup_window()
        self._setup_style()
        self._build_ui()
        self._sync_option_widgets()
        self._update_buttons()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll)

    # ------------------------------------------------------------------ 窗口
    def _setup_window(self):
        r = self.root
        r.title(f"{APP_TITLE} v{__version__}")
        r.configure(bg=BG)
        w, h = 1020, 800
        r.minsize(920, 720)
        try:
            r.update_idletasks()
            sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2 - 20)
            r.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            r.geometry(f"{w}x{h}")
        try:
            ico = resource_path("assets/icon.ico")
            if IS_WIN and os.path.exists(ico):
                r.iconbitmap(ico)
        except Exception:
            pass

    def _setup_style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(
            "Dark.Treeview",
            background=CARD, fieldbackground=CARD, foreground=FG, rowheight=27,
            borderwidth=0, font=(FONT, 9), highlightthickness=0,
        )
        st.map(
            "Dark.Treeview",
            background=[("selected", "#1f3a5f")],
            foreground=[("selected", FG)],
        )
        st.configure(
            "Dark.Treeview.Heading",
            background="#21262d", foreground="#c9d1d9", relief="flat",
            font=(FONT, 9, "bold"), padding=(6, 6),
        )
        st.map("Dark.Treeview.Heading", background=[("active", "#30363d")])
        st.configure(
            "Dark.Vertical.TScrollbar",
            background="#30363d", troughcolor=CARD, bordercolor=CARD,
            arrowcolor=MUTED, darkcolor=CARD, lightcolor=CARD, relief="flat",
        )
        st.configure(
            "DL.Horizontal.TProgressbar",
            troughcolor="#21262d", background=ACCENT, bordercolor="#21262d",
            darkcolor=ACCENT, lightcolor=ACCENT, thickness=16,
        )

    # ------------------------------------------------------------------ 小部件工厂
    def _card(self, parent) -> tk.Frame:
        c = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, bd=0)
        return c

    def _btn(self, parent, text, cmd, kind="normal", font_size=10, padx=14, pady=6):
        palette = {
            "accent": (ACCENT, "#ffffff", ACCENT_HOVER, "#3b82f6"),
            "normal": ("#21262d", FG, "#30363d", "#21262d"),
            "danger": ("#3d1d1f", "#ffb4ad", "#5a2a2e", "#3d1d1f"),
            "ghost": (CARD, MUTED, "#21262d", CARD),
        }
        bg, fg, hover, disabled_bg = palette.get(kind, palette["normal"])
        b = tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=hover, activeforeground=fg,
            disabledforeground=DIM, relief="flat", bd=0, highlightthickness=0,
            cursor="hand2", font=(FONT, font_size, "bold" if kind == "accent" else "normal"),
            padx=padx, pady=pady, takefocus=0,
        )
        b._base_bg = bg  # type: ignore[attr-defined]
        b._hover_bg = hover  # type: ignore[attr-defined]
        b._disabled_bg = disabled_bg  # type: ignore[attr-defined]

        def on_enter(_):
            if str(b["state"]) != "disabled":
                b.configure(bg=hover)

        def on_leave(_):
            if str(b["state"]) != "disabled":
                b.configure(bg=bg)

        b.bind("<Enter>", on_enter)
        b.bind("<Leave>", on_leave)
        return b

    def _disable_btn(self, b: tk.Button, disabled: bool):
        if disabled:
            b.configure(state="disabled", bg=b._disabled_bg, cursor="arrow")  # type: ignore[attr-defined]
        else:
            b.configure(state="normal", bg=b._base_bg, cursor="hand2")  # type: ignore[attr-defined]

    def _entry(self, parent, textvariable=None, width=30):
        return tk.Entry(
            parent, textvariable=textvariable, bg=ENTRY_BG, fg=FG, insertbackground=FG,
            relief="flat", highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
            font=(FONT, 10), width=width, selectbackground=ACCENT, selectforeground="#ffffff",
            disabledbackground=CARD, disabledforeground=MUTED,
        )

    # ------------------------------------------------------------------ 构建界面
    def _build_ui(self):
        root = self.root
        outer = tk.Frame(root, bg=BG, padx=16, pady=12)
        outer.pack(fill="both", expand=True)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=3)  # 镜像表
        outer.grid_rowconfigure(4, weight=2)  # 日志

        # ---- 0. 顶栏 ----
        header = tk.Frame(outer, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.grid_columnconfigure(1, weight=1)
        logo = tk.Canvas(header, width=42, height=42, bg=BG, highlightthickness=0)
        logo.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 10))
        logo.create_oval(2, 2, 40, 40, fill=ACCENT, outline="")
        logo.create_polygon(13, 13, 13, 20, 22, 20, 22, 15, 31, 23, 22, 31, 22, 26, 13, 26, fill="#ffffff", outline="")
        tk.Label(header, text="GHMirrorDL", bg=BG, fg=FG, font=(FONT, 16, "bold")).grid(row=0, column=1, sticky="w")
        tk.Label(
            header, text="GitHub 镜像智能加速下载器 · 自动测速选最快节点 · 多线程分块 · 断点续传 · SHA-256 校验",
            bg=BG, fg=MUTED, font=(FONT, 9),
        ).grid(row=1, column=1, sticky="w")
        tk.Label(header, text=f"v{__version__}", bg=BG, fg=DIM, font=(FONT, 9)).grid(row=0, column=2, sticky="e")

        # ---- 1. 链接与选项卡片 ----
        card1 = self._card(outer)
        card1.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        inner = tk.Frame(card1, bg=CARD, padx=14, pady=12)
        inner.pack(fill="x")
        inner.grid_columnconfigure(1, weight=1)

        tk.Label(inner, text="下载链接", bg=CARD, fg=MUTED, font=(FONT, 9)).grid(row=0, column=0, sticky="w", pady=4)
        self.url_var = tk.StringVar(self.root, value=self.cfg.get("last_url", ""))
        self.url_entry = self._entry(inner, self.url_var)
        self.url_entry.grid(row=0, column=1, sticky="ew", padx=(10, 8), ipady=3, pady=4)
        self.url_entry.bind("<Return>", lambda e: self._on_start())
        self._btn(inner, "粘贴", self._on_paste, "normal").grid(row=0, column=2, sticky="e", pady=4)

        tk.Label(inner, text="保存目录", bg=CARD, fg=MUTED, font=(FONT, 9)).grid(row=1, column=0, sticky="w", pady=4)
        self.dir_var = tk.StringVar(self.root, value=self.cfg.get("save_dir") or cfgmod.default_download_dir())
        self.dir_entry = self._entry(inner, self.dir_var)
        self.dir_entry.grid(row=1, column=1, sticky="ew", padx=(10, 8), ipady=3, pady=4)
        self._btn(inner, "浏览", self._on_browse, "normal").grid(row=1, column=2, sticky="e", pady=4)

        # 选项行
        opt = tk.Frame(inner, bg=CARD)
        opt.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 8))
        self.auto_var = tk.BooleanVar(value=bool(self.cfg.get("auto_threads", True) and self.cfg.get("auto_chunk", True)))
        cb = tk.Checkbutton(
            opt, text="自动适配硬件（推荐）", variable=self.auto_var, command=self._sync_option_widgets,
            bg=CARD, fg=FG, activebackground=CARD, activeforeground=FG, selectcolor=ENTRY_BG,
            highlightthickness=0, bd=0, font=(FONT, 9), cursor="hand2",
        )
        cb.pack(side="left")

        tk.Label(opt, text="线程数", bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=(16, 4))
        self.threads_var = tk.StringVar(self.root, value=str(self.cfg.get("threads") or hardware.recommend_plan(None)["threads"]))
        self.threads_spin = tk.Spinbox(
            opt, from_=1, to=256, textvariable=self.threads_var, width=5, bg=ENTRY_BG, fg=FG,
            buttonbackground="#21262d", relief="flat", highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT, font=(FONT, 9), justify="center", insertbackground=FG, disabledbackground=CARD,
            disabledforeground=MUTED,
        )
        self.threads_spin.pack(side="left")

        tk.Label(opt, text="分块 (MB)", bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=(14, 4))
        self.chunk_var = tk.StringVar(self.root, value=str(self.cfg.get("chunk_mb") or 2))
        self.chunk_spin = tk.Spinbox(
            opt, from_=0.25, to=64, increment=0.25, textvariable=self.chunk_var, width=6, bg=ENTRY_BG, fg=FG,
            buttonbackground="#21262d", relief="flat", highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT, font=(FONT, 9), justify="center", insertbackground=FG, disabledbackground=CARD,
            disabledforeground=MUTED,
        )
        self.chunk_spin.pack(side="left")

        tk.Label(opt, text="SHA-256（可选）", bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=(14, 4))
        self.sha_var = tk.StringVar(self.root)
        self.sha_entry = self._entry(opt, self.sha_var, width=22)
        self.sha_entry.pack(side="left", fill="x", expand=True, ipady=2)

        # 操作行
        act = tk.Frame(inner, bg=CARD)
        act.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self.start_btn = self._btn(act, "开始下载", self._on_start, "accent", font_size=11, padx=22, pady=8)
        self.start_btn.pack(side="left")
        self.speed_btn = self._btn(act, "仅测速", self._on_speedtest, "normal")
        self.speed_btn.pack(side="left", padx=(10, 0))
        self.pause_btn = self._btn(act, "暂停", self._on_pause, "normal")
        self.pause_btn.pack(side="left", padx=(10, 0))
        self.cancel_btn = self._btn(act, "取消", self._on_cancel, "danger")
        self.cancel_btn.pack(side="left", padx=(10, 0))
        self.phase_label = tk.Label(act, text="就绪", bg=CARD, fg=MUTED, font=(FONT, 9))
        self.phase_label.pack(side="right")

        # ---- 2. 镜像测速表 ----
        card2 = self._card(outer)
        card2.grid(row=2, column=0, sticky="nsew", pady=(0, 10))
        c2 = tk.Frame(card2, bg=CARD, padx=14, pady=10)
        c2.pack(fill="both", expand=True)
        head2 = tk.Frame(c2, bg=CARD)
        head2.pack(fill="x", pady=(0, 6))
        tk.Label(head2, text="镜像节点测速", bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(side="left")
        tk.Label(head2, text="  并发实测 512 KB 读取速度，自动选择最快节点，失败自动切换备选", bg=CARD, fg=DIM, font=(FONT, 8)).pack(side="left")
        self.best_label = tk.Label(head2, text="", bg=CARD, fg=GREEN, font=(FONT, 9, "bold"))
        self.best_label.pack(side="right")

        table_wrap = tk.Frame(c2, bg=CARD)
        table_wrap.pack(fill="both", expand=True)
        cols = ("node", "latency", "speed", "range", "status")
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings", height=7, style="Dark.Treeview")
        headers = [("node", "镜像节点", 190, "w"), ("latency", "延迟", 80, "center"),
                   ("speed", "测速", 110, "center"), ("range", "分块支持", 90, "center"),
                   ("status", "状态", 150, "center")]
        for cid, text, width, anchor in headers:
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=width, anchor=anchor, stretch=(cid == "node"))
        self.tree.tag_configure("best", foreground=GREEN)
        self.tree.tag_configure("ok", foreground=FG)
        self.tree.tag_configure("fail", foreground=RED)
        self.tree.tag_configure("pending", foreground=MUTED)
        sb = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._prefill_mirror_rows()

        # ---- 3. 进度卡片 ----
        card3 = self._card(outer)
        card3.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        c3 = tk.Frame(card3, bg=CARD, padx=14, pady=12)
        c3.pack(fill="x")
        top3 = tk.Frame(c3, bg=CARD)
        top3.pack(fill="x")
        self.status_var = tk.StringVar(self.root, value="等待任务")
        self.status_label = tk.Label(top3, textvariable=self.status_var, bg=CARD, fg=FG, font=(FONT, 10, "bold"))
        self.status_label.pack(side="left")
        self.percent_var = tk.StringVar(self.root, value="0.0%")
        tk.Label(top3, textvariable=self.percent_var, bg=CARD, fg=ACCENT, font=(FONT, 18, "bold")).pack(side="right")

        self.pbar = ttk.Progressbar(c3, style="DL.Horizontal.TProgressbar", mode="determinate", maximum=1000)
        self.pbar.pack(fill="x", pady=(8, 10))

        stats = tk.Frame(c3, bg=CARD)
        stats.pack(fill="x")
        for i in range(5):
            stats.grid_columnconfigure(i, weight=1)
        self.stat_done = tk.StringVar(value="已下载 0 B / 0 B")
        self.stat_speed = tk.StringVar(value="速度 0 KB/s")
        self.stat_eta = tk.StringVar(value="剩余 --:--")
        self.stat_active = tk.StringVar(value="活动线程 0")
        self.stat_mirror = tk.StringVar(value="节点 —")
        for col, var in enumerate((self.stat_done, self.stat_speed, self.stat_eta, self.stat_active, self.stat_mirror)):
            tk.Label(stats, textvariable=var, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w").grid(row=0, column=col, sticky="w")

        # ---- 4. 日志卡片 ----
        card4 = self._card(outer)
        card4.grid(row=4, column=0, sticky="nsew")
        c4 = tk.Frame(card4, bg=CARD, padx=14, pady=10)
        c4.pack(fill="both", expand=True)
        head4 = tk.Frame(c4, bg=CARD)
        head4.pack(fill="x", pady=(0, 4))
        tk.Label(head4, text="运行日志", bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(side="left")
        self._btn(head4, "清空", self._clear_log, "ghost", font_size=8, padx=8, pady=2).pack(side="right")
        log_wrap = tk.Frame(c4, bg=CARD)
        log_wrap.pack(fill="both", expand=True)
        self.log_text = tk.Text(
            log_wrap, bg=ENTRY_BG, fg="#9fb0c3", insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=BORDER, font=(MONO, 9), height=6,
            wrap="word", state="disabled", padx=8, pady=6,
        )
        lsb = ttk.Scrollbar(log_wrap, orient="vertical", command=self.log_text.yview, style="Dark.Vertical.TScrollbar")
        self.log_text.configure(yscrollcommand=lsb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        lsb.pack(side="right", fill="y")

        # ---- 5. 状态栏 ----
        footer = tk.Frame(outer, bg=BG)
        footer.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        self.hw_var = tk.StringVar(value=hardware.system_label())
        tk.Label(footer, textvariable=self.hw_var, bg=BG, fg=DIM, font=(FONT, 8)).pack(side="left")
        tk.Label(
            footer, text="github.com/74752iii22/gh-mirror-dl", bg=BG, fg=DIM, font=(FONT, 8),
        ).pack(side="right")

    # ------------------------------------------------------------------ 选项控件联动
    def _sync_option_widgets(self):
        auto = self.auto_var.get()
        state = "disabled" if auto else "normal"
        fg = MUTED if auto else FG
        self.threads_spin.configure(state=state, fg=fg)
        self.chunk_spin.configure(state=state, fg=fg)
        if auto:
            plan = hardware.recommend_plan(None)
            self.threads_var.set(str(plan["threads"]))
            self.chunk_var.set("2")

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

    # ------------------------------------------------------------------ 镜像表
    def _prefill_mirror_rows(self):
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.row_by_name.clear()
        self.probe_results.clear()
        idx = 0
        for m in self.cfg.get("mirrors", []):
            if not m.get("enabled", True):
                continue
            iid = f"m{idx}"
            idx += 1
            self.row_by_name[m["name"]] = iid
            self.tree.insert("", "end", iid=iid, values=(m["name"], "—", "—", "—", "等待测速"), tags=("pending",))

    def _update_probe_row(self, res: ProbeResult):
        iid = self.row_by_name.get(res.name)
        if not iid:
            return
        self.probe_results[res.name] = res
        if res.ok:
            lat = f"{res.latency_ms:.0f} ms"
            rng = "支持" if res.ranged else "不支持"
            status = "可用"
            tag = "ok"
        else:
            lat = f"{res.latency_ms:.0f} ms" if res.latency_ms > 0 else "—"
            rng = "—"
            status = f"失败：{res.error}"[:40]
            tag = "fail"
        try:
            self.tree.item(iid, values=(res.name, lat, res.speed_text, rng, status), tags=(tag,))
        except tk.TclError:
            pass

    def _apply_ranking(self, ranked: list[ProbeResult], total: int):
        for pos, r in enumerate(ranked):
            iid = self.row_by_name.get(r.name)
            if not iid:
                continue
            try:
                self.tree.move(iid, "", pos)
            except tk.TclError:
                pass
            if not r.ok:
                continue
            if pos == 0:
                st, tag = "首选（最快）", "best"
            elif r.ranged:
                st, tag = f"备选 #{pos}", "ok"
            else:
                st, tag = "仅单流（备选）", "ok"
            vals = list(self.tree.item(iid, "values"))
            vals[4] = st
            try:
                self.tree.item(iid, values=vals, tags=(tag,))
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ 用户操作
    def _on_paste(self):
        try:
            txt = self.root.clipboard_get().strip()
            if txt:
                self.url_var.set(txt.strip('"'))
        except Exception:
            pass

    def _on_browse(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or cfgmod.default_download_dir())
        if d:
            self.dir_var.set(d)

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self._append_log(f"[{ts}] {msg}")

    def _append_log(self, line: str):
        if self._closed:
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_status(self, text: str, color: str = FG):
        self.status_var.set(text)
        self.status_label.configure(fg=color)

    def _update_buttons(self):
        p = self.phase
        busy = p in ("probing", "downloading", "paused", "verifying")
        self._disable_btn(self.start_btn, busy)
        self._disable_btn(self.speed_btn, busy)
        self._disable_btn(self.pause_btn, p not in ("downloading", "paused"))
        self._disable_btn(self.cancel_btn, p not in ("downloading", "paused"))
        self.pause_btn.configure(text=("继续" if p == "paused" else "暂停"))

    def _reset_progress(self):
        self.pbar.configure(value=0)
        self.percent_var.set("0.0%")
        self.stat_done.set("已下载 0 B / 0 B")
        self.stat_speed.set("速度 0 KB/s")
        self.stat_eta.set("剩余 --:--")
        self.stat_active.set("活动线程 0")
        self.stat_mirror.set("节点 —")
        self.best_label.configure(text="")

    # ---- 开始下载 ----
    def _on_start(self):
        if self.phase != "idle":
            return
        url = normalize_url(self.url_var.get())
        if not url:
            messagebox.showwarning("链接无效", "请输入有效的下载链接（以 http:// 或 https:// 开头）。", parent=self.root)
            return
        self.url_var.set(url)
        sha = self.sha_var.get().strip()
        if sha and not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
            messagebox.showwarning("SHA-256 格式错误", "SHA-256 应为 64 位十六进制字符，留空则不校验。", parent=self.root)
            return
        save_dir = self.dir_var.get().strip() or cfgmod.default_download_dir()
        try:
            os.makedirs(save_dir, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("保存目录不可用", f"无法创建保存目录：\n{e}", parent=self.root)
            return
        self.dir_var.set(save_dir)
        self.cfg["save_dir"] = save_dir
        self.cfg["last_url"] = url
        cfgmod.save_config(self.cfg)

        self._reset_progress()
        self._prefill_mirror_rows()
        self.phase = "probing"
        self._update_buttons()
        self._set_status("正在并发测速并选择最快镜像…", ACCENT)
        n = len([m for m in self.cfg["mirrors"] if m.get("enabled", True)])
        self._log(f"新任务：{url}")
        self._log(f"并发探测 {n} 个候选节点（512 KB 测速 + 内容合法性校验）…")
        auto = bool(self.auto_var.get())
        t_val, c_val = 0, 0.0
        if not auto:
            try:
                t_val = int(float(self.threads_var.get().strip() or "0"))
            except Exception:
                t_val = 0
            try:
                c_val = float(self.chunk_var.get().strip() or "0")
            except Exception:
                c_val = 0.0
        t = threading.Thread(target=self._session_worker, args=(url, save_dir, sha, auto, t_val, c_val), daemon=True)
        t.start()

    # ---- 仅测速 ----
    def _on_speedtest(self):
        if self.phase != "idle":
            return
        url = normalize_url(self.url_var.get())
        if not url:
            messagebox.showwarning("链接无效", "请输入有效的下载链接。", parent=self.root)
            return
        self.url_var.set(url)
        self._prefill_mirror_rows()
        self.phase = "probing"
        self._update_buttons()
        self._set_status("正在并发测速…", ACCENT)
        self._log(f"仅测速：{url}")
        threading.Thread(target=self._speedtest_worker, args=(url,), daemon=True).start()

    def _speedtest_worker(self, url: str):
        try:
            results = probe_mirrors(url, self.cfg["mirrors"], probe_bytes=512 * 1024, timeout=6.0,
                                    on_result=lambda r: self.events.put(("probe_row", r)))
            ranked = rank_results(results)
            total = pick_total(results)
            self.events.put(("speedtest_done", ranked, total))
        except Exception as e:  # noqa: BLE001
            self.events.put(("speedtest_done", [], 0))
            self.events.put(("ui_log", f"测速异常：{e}"))

    # ---- 完整会话：测速 → 选择最快 → 下载 ----
    def _session_worker(self, url: str, save_dir: str, sha: str, auto: bool, t_val: int, c_val: float):
        try:
            results = probe_mirrors(url, self.cfg["mirrors"], probe_bytes=512 * 1024, timeout=6.0,
                                    on_result=lambda r: self.events.put(("probe_row", r)))
            ranked = rank_results(results)
            total = pick_total(results)
            self.events.put(("probe_done", ranked, total))
            ok = [r for r in ranked if r.ok]
            if not ok:
                self.events.put(("session_end", "error", "所有镜像节点与直连均不可用，请检查网络连接或稍后重试。", ""))
                return
            filename = filename_from_url(url)
            dest = pick_dest(save_dir, filename)
            if auto:
                plan = hardware.recommend_plan(total)
            else:
                plan = hardware.recommend_plan(total, threads=t_val if t_val > 0 else None,
                                               chunk_mb=c_val if c_val > 0 else None)
            self.events.put(("plan", plan, dest, total))
            engine = DownloadEngine(url, dest, ok, total, plan["chunk_size"], plan["threads"], sha or None)
            self.engine = engine
            status = engine.run()
            self.events.put(("session_end", status, engine.error or "", dest))
        except Exception as e:  # noqa: BLE001
            self.events.put(("session_end", "error", f"发生未预期错误：{e}", ""))

    # ---- 暂停 / 继续 / 取消 ----
    def _on_pause(self):
        if self.engine is None:
            return
        if self.phase == "downloading":
            self.engine.pause()
            self.phase = "paused"
            self._set_status("已暂停", YELLOW)
        elif self.phase == "paused":
            self.engine.resume()
            self.phase = "downloading"
            self._set_status("正在下载…", ACCENT)
        self._update_buttons()

    def _on_cancel(self):
        if self.engine is not None and self.phase in ("downloading", "paused"):
            self.engine.cancel()
            self._set_status("正在取消…", YELLOW)
            self._disable_btn(self.cancel_btn, True)
            self._disable_btn(self.pause_btn, True)

    # ------------------------------------------------------------------ 事件轮询
    def _poll(self):
        if self._closed:
            return
        try:
            while True:
                try:
                    ev = self.events.get_nowait()
                except queue.Empty:
                    break
                self._handle_event(ev)
            self._poll_engine()
        finally:
            if not self._closed:
                self.root.after(100, self._poll)

    def _handle_event(self, ev: tuple):
        kind = ev[0]
        if kind == "probe_row":
            self._update_probe_row(ev[1])
        elif kind == "probe_done":
            ranked, total = ev[1], ev[2]
            self._apply_ranking(ranked, total)
            self._log_ranking(ranked, total)
            self.phase = "downloading"
            self._update_buttons()
        elif kind == "speedtest_done":
            ranked, total = ev[1], ev[2]
            self._apply_ranking(ranked, total)
            self._log_ranking(ranked, total)
            self.phase = "idle"
            self._update_buttons()
            ok = [r for r in ranked if r.ok]
            if ok:
                self._set_status(f"测速完成 · 最快节点：{ok[0].name}（{ok[0].speed_text}）", GREEN)
            else:
                self._set_status("测速完成 · 无可用节点", RED)
        elif kind == "plan":
            plan, dest, total = ev[1], ev[2], ev[3]
            if total:
                self._log(f"文件大小：{fmt_bytes(total)}（{total:,} 字节）")
            self._log(f"下载计划：{plan['reason']}")
            self._log(f"保存到：{dest}")
            self._set_status(f"正在下载 · {os.path.basename(dest)}", ACCENT)
            self._update_buttons()
        elif kind == "session_end":
            self._on_session_end(ev[1], ev[2], ev[3])
        elif kind == "ui_log":
            self._log(ev[1])

    def _log_ranking(self, ranked: list[ProbeResult], total: int):
        ok = [r for r in ranked if r.ok]
        for r in ok:
            mode = "支持分块" if r.ranged else "仅单流"
            self._log(f"节点可用：{r.name} · {r.speed_text} · 延迟 {r.latency_ms:.0f} ms · {mode}")
        bad = [r for r in ranked if not r.ok]
        if bad:
            self._log("节点不可用：" + "、".join(f"{r.name}({r.error})" for r in bad))
        if ok:
            best = ok[0]
            self.best_label.configure(text=f"最快节点：{best.name} · {best.speed_text}")
            self._log(f"智能选择结果：{best.name}（{best.speed_text}）")
        if total:
            self._log(f"探测到文件大小：{fmt_bytes(total)}")

    def _poll_engine(self):
        eng = self.engine
        if eng is None:
            return
        for line in eng.drain_logs():
            self._append_log(line)
        st = eng.stats()
        status = st["status"]
        total = st["total"]
        cur = st["done"] + (st["inflight"] if st["ranged"] else 0)
        if total > 0:
            cur = min(cur, total)
            pct = cur / total * 100.0
            self.pbar.configure(mode="determinate", value=min(1000, int(pct * 10)))
            self.percent_var.set(f"{pct:.1f}%")
        else:
            self.pbar.configure(mode="indeterminate")
            try:
                self.pbar.step(2)
            except Exception:
                pass
            self.percent_var.set("--")
        self.stat_done.set(f"已下载 {fmt_bytes(cur)} / {fmt_bytes(total) if total else '未知'}")
        self.stat_speed.set(f"速度 {fmt_speed(st['speed'])}")
        self.stat_eta.set(f"剩余 {fmt_eta(st['eta'])}")
        self.stat_active.set(f"活动线程 {st['active']}/{st['threads']}")
        self.stat_mirror.set(f"节点 {st['mirror'] or '—'}")
        if status == "running" and self.phase == "probing":
            self.phase = "downloading"
            self._update_buttons()
        elif status == "verifying":
            if self.phase != "verifying":
                self.phase = "verifying"
                self._set_status("正在校验文件完整性…", ACCENT)
                self._update_buttons()

    def _on_session_end(self, status: str, msg: str, dest: str):
        if status == "done":
            self.phase = "idle"
            self._update_buttons()
            self._set_status("下载完成", GREEN)
            self.percent_var.set("100.0%")
            self.stat_eta.set("剩余 00:00")
            st = self.engine.stats() if self.engine else {}
            self._log(
                f"下载完成：{dest} · 峰值速度 {fmt_speed(st.get('peak', 0)) if st else '—'} · "
                f"SHA-256：{st.get('sha256_actual') or '未校验'}"
            )
            self._append_log(f"===== 任务完成：{dest} =====")
            try:
                open_it = messagebox.askyesno(
                    "下载完成", f"文件已下载完成：\n{dest}\n\n是否打开所在文件夹？", parent=self.root,
                )
                if open_it:
                    self._open_folder(dest)
            except Exception:
                pass
            self.engine = None
        elif status == "canceled":
            self.phase = "idle"
            self._update_buttons()
            self._set_status("已取消（临时文件已清理）", YELLOW)
            self._log("任务已取消，临时分块文件已清理。")
            self.engine = None
        else:
            self.phase = "idle"
            self._update_buttons()
            self._set_status("下载失败", RED)
            self._log(f"下载失败：{msg}")
            self._append_log("===== 任务失败 =====")
            try:
                messagebox.showerror("下载失败", msg or "未知错误", parent=self.root)
            except Exception:
                pass
            self.engine = None

    def _open_folder(self, dest: str):
        try:
            folder = os.path.dirname(os.path.abspath(dest))
            if IS_WIN:
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass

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
            self.cfg["auto_threads"] = self.auto_var.get()
            self.cfg["auto_chunk"] = self.auto_var.get()
            if not self.auto_var.get():
                self.cfg["threads"] = int(float(self.threads_var.get() or 0))
                self.cfg["chunk_mb"] = float(self.chunk_var.get() or 0)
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
