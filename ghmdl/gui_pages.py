"""GHMirrorDL 界面模块：App 页面构建（下载页 / 镜像节点页 / 设置页）"""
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
from .mirrors import (
    DEFAULT_MIRRORS, ProbeResult, filename_from_url, is_github_url, normalize_url, pick_total, probe_mirrors, rank_results,
)
from .engines import (
    create_engine, filter_mirrors_for_url, kind_label, kind_name, probe_engines, resolve_input, suggest_name,
)
from .ui_theme import *  # noqa: F401,F403
from .ui_theme import _round_rect  # noqa: F401
from .ui_controls import *  # noqa: F401,F403
from .ui_panels import *  # noqa: F401,F403


class PagesMixin:
    def _page_header(self, page, title: str, subtitle: str):
        head = tk.Frame(page, bg=BG)
        head.pack(fill="x", pady=(0, sp(14)))
        tk.Label(head, text=title, bg=BG, fg=FG, font=F(21, "bold")).pack(anchor="w")
        tk.Label(head, text=subtitle, bg=BG, fg=MUTED, font=F(9.3)).pack(anchor="w", pady=(sp(3), 0))
        return head

    # ---------------- 下载页 ----------------
    def _build_download_page(self) -> tk.Frame:
        root = self.root
        page = tk.Frame(self.container, bg=BG)
        self._page_header(page, "下载", "粘贴链接即可：GitHub 镜像智能加速 · 直链多线程 · FTP/SFTP · BT 磁力 · m3u8 与视频站点")

        # URL 卡片
        card = Card(page, height=174, padx=20, pady=15)
        card.pack(fill="x")
        b = card.body
        b.grid_columnconfigure(0, weight=1)
        top = tk.Frame(b, bg=CARD)
        top.grid(row=0, column=0, sticky="ew")
        tk.Label(top, text="下载链接", bg=CARD, fg=MUTED, font=F(8.8)).pack(side="left")
        tk.Label(top, text="支持 http(s) 直链 / GitHub · FTP/SFTP · 磁力 / BT · Metalink · 视频站点", bg=CARD, fg=DIM, font=F(8.4)).pack(side="right")

        row1 = tk.Frame(b, bg=CARD)
        row1.grid(row=1, column=0, sticky="ew", pady=(sp(6), sp(9)))
        row1.grid_columnconfigure(0, weight=1)
        self.url_var = tk.StringVar(root, value=self.cfg.get("last_url", ""))
        self.url_input = RInput(row1, self.url_var, placeholder="https://github.com/… 或 磁力 / FTP / m3u8 / 视频站点链接",
                                height=44, font_size=10.6, bg=CARD)
        self.url_input.grid(row=0, column=0, sticky="ew")
        self.url_entry = self.url_input.entry
        self.url_entry.bind("<Return>", lambda e: self._on_start())
        self.paste_btn = RButton(row1, "粘贴", self._on_paste, kind="secondary", width=74, height=44, font_size=10, bg=CARD)
        self.paste_btn.grid(row=0, column=1, padx=(sp(8), 0))

        row2 = tk.Frame(b, bg=CARD)
        row2.grid(row=2, column=0, sticky="ew")
        row2.grid_columnconfigure(1, weight=1)
        tk.Label(row2, text="保存到", bg=CARD, fg=MUTED, font=F(9)).grid(row=0, column=0, sticky="w", padx=(0, sp(10)))
        self.dir_var = tk.StringVar(root, value=self.cfg.get("save_dir") or cfgmod.default_download_dir())
        self.dir_input = RInput(row2, self.dir_var, height=36, font_size=9.4, bg=CARD)
        self.dir_input.grid(row=0, column=1, sticky="ew")
        self.dir_entry = self.dir_input.entry
        self.browse_btn = RButton(row2, "更改", self._on_browse, kind="secondary", width=62, height=36, font_size=9.2, bg=CARD)
        self.browse_btn.grid(row=0, column=2, padx=(sp(8), 0))

        # 操作行
        act = tk.Frame(page, bg=BG)
        act.pack(fill="x", pady=(sp(14), sp(14)))
        self.start_btn = RButton(act, "开始下载", self._on_start, kind="primary", width=134, height=44, font_size=11, bold=True, bg=BG)
        self.start_btn.pack(side="left")
        self.speed_btn = RButton(act, "仅测速", self._on_speedtest, kind="secondary", width=96, height=44, font_size=10.2, bg=BG)
        self.speed_btn.pack(side="left", padx=(sp(10), 0))
        self.pause_btn = RButton(act, "暂停", self._on_pause, kind="secondary", width=96, height=44, font_size=10.2, bg=BG)
        self.cancel_btn = RButton(act, "取消", self._on_cancel, kind="danger", width=86, height=44, font_size=10.2, bg=BG)
        self.phase_label = tk.Label(act, text="就绪", bg=BG, fg=MUTED, font=F(9.2))
        self.phase_label.pack(side="right")

        # 进度卡片
        card2 = Card(page, height=200, padx=20, pady=16)
        card2.pack(fill="x")
        b2 = card2.body
        b2.grid_columnconfigure(0, weight=1)
        top2 = tk.Frame(b2, bg=CARD)
        top2.grid(row=0, column=0, sticky="ew")
        left2 = tk.Frame(top2, bg=CARD)
        left2.pack(side="left", fill="x", expand=True)
        self.status_var = tk.StringVar(root, value="等待任务")
        self.status_label = tk.Label(left2, textvariable=self.status_var, bg=CARD, fg=FG, font=F(12.5, "bold"), anchor="w")
        self.status_label.pack(anchor="w")
        self.file_var = tk.StringVar(root, value="还没有开始下载")
        tk.Label(left2, textvariable=self.file_var, bg=CARD, fg=MUTED, font=F(9), anchor="w").pack(anchor="w", pady=(sp(3), 0))
        self.percent_var = tk.StringVar(root, value="0.0%")
        self.percent_label = tk.Label(top2, textvariable=self.percent_var, bg=CARD, fg=ACCENT, font=F(26, "bold"))
        self.percent_label.pack(side="right", anchor="n")

        self.progress = SmoothProgress(b2, height=12, bg=CARD)
        self.progress.grid(row=1, column=0, sticky="ew", pady=(sp(13), sp(15)))

        stats = tk.Frame(b2, bg=CARD)
        stats.grid(row=2, column=0, sticky="ew")
        for i in range(5):
            stats.grid_columnconfigure(i, weight=1, uniform="st")
        self.stat_speed = tk.StringVar(value="—")
        self.stat_done = tk.StringVar(value="0 B / 0 B")
        self.stat_eta = tk.StringVar(value="--:--")
        self.stat_active = tk.StringVar(value="0 / 0")
        self.stat_mirror = tk.StringVar(value="自动选择")
        for col, (title, var) in enumerate((
            ("速度", self.stat_speed), ("已下载", self.stat_done), ("剩余时间", self.stat_eta),
            ("活动线程", self.stat_active), ("当前节点", self.stat_mirror),
        )):
            cell = tk.Frame(stats, bg=CARD)
            cell.grid(row=0, column=col, sticky="w")
            tk.Label(cell, text=title, bg=CARD, fg=DIM, font=F(8.4)).pack(anchor="w")
            tk.Label(cell, textvariable=var, bg=CARD, fg=FG, font=F(11, "bold")).pack(anchor="w", pady=(sp(3), 0))

        # 可折叠日志
        self.log_panel = CollapsibleLog(page, bg=BG, expanded=False, height_collapsed=50, height_expanded=184)
        self.log_panel.pack(fill="x", pady=(sp(14), 0))
        self.log_text = self.log_panel.log_text
        return page

    # ---------------- 镜像节点页 ----------------
    def _build_nodes_page(self) -> tk.Frame:
        page = tk.Frame(self.container, bg=BG)
        head = self._page_header(page, "镜像节点", "并发实测每个候选节点 512 KB 的下载速度与内容合法性，自动排序选最快")
        self.rescan_btn = RButton(head, "重新测速", self._on_rescan, kind="secondary", width=104, height=38, font_size=9.6, bg=BG)
        self.rescan_btn.place(relx=1.0, rely=0.5, anchor="e")

        card = Card(page, height=92, padx=20, pady=14)
        card.pack(fill="x", pady=(0, sp(12)))
        b = card.body
        b.grid_columnconfigure(0, weight=1)
        tk.Label(b, text="当前最快节点", bg=CARD, fg=DIM, font=F(8.4)).grid(row=0, column=0, sticky="w")
        self.best_label = tk.Label(b, text="尚未测速", bg=CARD, fg=MUTED, font=F(15.5, "bold"))
        self.best_label.grid(row=1, column=0, sticky="w", pady=(sp(3), 0))
        self.probe_meta_label = tk.Label(b, text="测速结果会按实测速度排序，并标注失败原因", bg=CARD, fg=MUTED, font=F(8.8), anchor="e")
        self.probe_meta_label.grid(row=1, column=1, sticky="e")

        list_card = Card(page, height=494, padx=18, pady=14)
        list_card.pack(fill="both", expand=True)
        self.node_list = NodeList(list_card.body, height=462, bg=CARD)
        self.node_list.pack(fill="both", expand=True)
        self._prefill_mirror_rows()
        return page

    # ---------------- 设置页 ----------------
    def _build_settings_page(self) -> tk.Frame:
        root = self.root
        page = tk.Frame(self.container, bg=BG)
        self._page_header(page, "设置", "把下载偏好与校验选项收在这里，主界面只保留最常用的操作")
        content = tk.Frame(page, bg=BG)
        content.pack(fill="both", expand=True)
        content.grid_columnconfigure(0, weight=1, uniform="set")
        content.grid_columnconfigure(1, weight=1, uniform="set")
        content.grid_rowconfigure(0, weight=1)

        left = tk.Frame(content, bg=BG)
        left.grid(row=0, column=0, sticky="new", padx=(0, sp(8)))
        right = tk.Frame(content, bg=BG)
        right.grid(row=0, column=1, sticky="new", padx=(sp(8), 0))

        # ---- 左：下载偏好 ----
        c1 = Card(left, height=236, padx=18, pady=15)
        c1.pack(fill="x")
        b1 = c1.body
        b1.grid_columnconfigure(0, weight=1)
        tk.Label(b1, text="保存目录", bg=CARD, fg=MUTED, font=F(8.8)).grid(row=0, column=0, sticky="w")
        rowd = tk.Frame(b1, bg=CARD)
        rowd.grid(row=1, column=0, sticky="ew", pady=(sp(5), sp(11)))
        rowd.grid_columnconfigure(0, weight=1)
        self.dir_input2 = RInput(rowd, self.dir_var, height=36, font_size=9.4, bg=CARD)
        self.dir_input2.grid(row=0, column=0, sticky="ew")
        self.browse_btn2 = RButton(rowd, "更改", self._on_browse, kind="secondary", width=62, height=36, font_size=9.2, bg=CARD)
        self.browse_btn2.grid(row=0, column=1, padx=(sp(8), 0))

        tk.Frame(b1, bg=BORDER, height=1).grid(row=2, column=0, sticky="ew", pady=(0, sp(11)))

        rowt = tk.Frame(b1, bg=CARD)
        rowt.grid(row=3, column=0, sticky="ew")
        self.auto_toggle = Toggle(rowt, value=bool(self.cfg.get("auto_threads", True) and self.cfg.get("auto_chunk", True)),
                                  command=self._on_auto_toggle, bg=CARD)
        self.auto_toggle.pack(side="left", anchor="n", pady=(sp(2), 0))
        tlab = tk.Frame(rowt, bg=CARD)
        tlab.pack(side="left", padx=(sp(12), 0), fill="x", expand=True)
        tk.Label(tlab, text="自动适配硬件", bg=CARD, fg=FG, font=F(10.2, "bold")).pack(anchor="w")
        tk.Label(tlab, text="按 CPU 线程数、内存与文件大小自动决定线程数和分块大小", bg=CARD, fg=DIM, font=F(8.4)).pack(anchor="w", pady=(sp(2), 0))

        rowm = tk.Frame(b1, bg=CARD)
        rowm.grid(row=4, column=0, sticky="ew", pady=(sp(12), 0))
        rowm.grid_columnconfigure(0, weight=1, uniform="mm")
        rowm.grid_columnconfigure(1, weight=1, uniform="mm")
        self.threads_var = tk.StringVar(root, value=str(self.cfg.get("threads") or hardware.recommend_plan(None)["threads"]))
        self.chunk_var = tk.StringVar(root, value=str(self.cfg.get("chunk_mb") or 2))
        box_t = tk.Frame(rowm, bg=CARD)
        box_t.grid(row=0, column=0, sticky="ew", padx=(0, sp(6)))
        tk.Label(box_t, text="线程数", bg=CARD, fg=MUTED, font=F(8.6)).pack(anchor="w")
        self.threads_input = RInput(box_t, self.threads_var, height=36, font_size=9.6, bg=CARD)
        self.threads_input.pack(fill="x", pady=(sp(4), 0))
        self.threads_spin = self.threads_input.entry
        box_c = tk.Frame(rowm, bg=CARD)
        box_c.grid(row=0, column=1, sticky="ew", padx=(sp(6), 0))
        tk.Label(box_c, text="分块大小 (MB)", bg=CARD, fg=MUTED, font=F(8.6)).pack(anchor="w")
        self.chunk_input = RInput(box_c, self.chunk_var, height=36, font_size=9.6, bg=CARD)
        self.chunk_input.pack(fill="x", pady=(sp(4), 0))
        self.chunk_spin = self.chunk_input.entry

        # ---- 左：SHA-256 校验 ----
        c2 = Card(left, height=108, padx=18, pady=15)
        c2.pack(fill="x", pady=(sp(12), 0))
        b2 = c2.body
        b2.grid_columnconfigure(0, weight=1)
        tk.Label(b2, text="SHA-256 校验（可选）", bg=CARD, fg=MUTED, font=F(8.8)).grid(row=0, column=0, sticky="w")
        self.sha_var = tk.StringVar(root)
        self.sha_input = RInput(b2, self.sha_var, placeholder="64 位十六进制摘要，留空则不校验", height=38, font_size=9.4, bg=CARD)
        self.sha_input.grid(row=1, column=0, sticky="ew", pady=(sp(6), 0))
        self.sha_entry = self.sha_input.entry

        # ---- 左：关于 ----
        c3 = Card(left, height=118, padx=18, pady=15)
        c3.pack(fill="x", pady=(sp(12), 0))
        b3 = c3.body
        tk.Label(b3, text=f"GHMirrorDL v{__version__}  ·  MIT License", bg=CARD, fg=FG, font=F(10.4, "bold")).pack(anchor="w")
        link = tk.Label(b3, text="github.com/74752iii22/gh-mirror-dl", bg=CARD, fg=ACCENT_HI, font=F(9.2), cursor="hand2")
        link.pack(anchor="w", pady=(sp(4), 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(REPO_URL))
        tk.Label(b3, text="仅供学习与效率参考，下载内容的安全性由来源决定", bg=CARD, fg=DIM, font=F(8.4)).pack(anchor="w", pady=(sp(4), 0))

        # ---- 右：镜像源 ----
        c4 = Card(right, height=392, padx=18, pady=15)
        c4.pack(fill="x")
        b4 = c4.body
        headr = tk.Frame(b4, bg=CARD)
        headr.pack(fill="x")
        tk.Label(headr, text="镜像源", bg=CARD, fg=FG, font=F(10.6, "bold")).pack(side="left")
        self.reset_mirrors_btn = RButton(headr, "恢复默认", self._on_reset_mirrors, kind="secondary", width=74, height=28, font_size=8.6, bg=CARD)
        self.reset_mirrors_btn.pack(side="right")
        tk.Label(b4, text="关闭不想使用的节点，测速与下载都会跳过它们", bg=CARD, fg=DIM, font=F(8.4)).pack(anchor="w", pady=(sp(3), sp(8)))
        self.mirror_toggles: list[Toggle] = []
        self._mirror_rows_frame = tk.Frame(b4, bg=CARD)
        self._mirror_rows_frame.pack(fill="x")
        self._build_mirror_rows()

        # ---- 右：内置下载引擎 ----
        c5 = Card(right, height=92, padx=18, pady=12)
        c5.pack(fill="x", pady=(sp(12), 0))
        b5 = c5.body
        tk.Label(b5, text="内置下载引擎", bg=CARD, fg=FG, font=F(10.6, "bold")).pack(anchor="w")
        am_ok = bool(self._engine_info.get("aria2", {}).get("ok"))
        self.aria2_status_label = tk.Label(b5, text=self._engine_line("aria2"), bg=CARD,
                                           fg=FG if am_ok else YELLOW, font=F(8.5), anchor="w")
        self.aria2_status_label.pack(anchor="w", pady=(sp(4), 0))
        yt_ok = bool(self._engine_info.get("ytdlp", {}).get("ok"))
        self.ytdlp_status_label = tk.Label(b5, text=self._engine_line("ytdlp"), bg=CARD,
                                           fg=FG if yt_ok else YELLOW, font=F(8.5), anchor="w")
        self.ytdlp_status_label.pack(anchor="w", pady=(sp(2), 0))
        return page

    def _engine_line(self, key: str) -> str:
        info = self._engine_info.get(key, {})
        if key == "aria2":
            if info.get("ok"):
                return f"aria2c {info.get('version', '')} · FTP / SFTP / BT 种子 / 磁力 / Metalink"
            return "aria2c 未找到 · FTP / BT / 磁力不可用（仅直链与镜像下载可用）"
        if info.get("ok"):
            return f"yt-dlp {info.get('version', '')} · 视频站点 / m3u8 / HLS / DASH"
        return "yt-dlp 未找到 · 视频站点与 m3u8 不可用"

    def _build_mirror_rows(self):
        for w in self._mirror_rows_frame.winfo_children():
            w.destroy()
        self.mirror_toggles = []
        for idx, m in enumerate(self.cfg.get("mirrors", [])):
            row = tk.Frame(self._mirror_rows_frame, bg=CARD, height=sp(30))
            row.pack(fill="x")
            row.pack_propagate(False)
            name = m.get("name", m.get("template", "节点"))
            tk.Label(row, text=name, bg=CARD, fg=FG, font=F(9.2), anchor="w").pack(side="left")
            tog = Toggle(row, value=bool(m.get("enabled", True)), command=lambda v, i=idx: self._on_mirror_toggle(i, v),
                         bg=CARD, width=38, height=21)
            tog.pack(side="right", padx=(0, sp(2)))
            self.mirror_toggles.append(tog)
