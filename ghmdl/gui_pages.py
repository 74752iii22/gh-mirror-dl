"""GHMirrorDL 界面模块：App 页面构建（下载页 / 镜像节点页 / 设置页 · v1.0.2 柔和浅色）。"""
from __future__ import annotations

import copy
import os
import tkinter as tk
import webbrowser

from . import APP_NAME, __version__
from . import config as cfgmod
from . import hardware
from .mirrors import DEFAULT_MIRRORS
from .ui_theme import (
    ACCENT, ACCENT_DARK, ACCENT_SOFT, BG, BORDER, DIM, FG, GREEN, GREEN_SOFT, MUTED, RED,
    RED_SOFT, REPO_URL, SURFACE, SURFACE_2, TEXT, F, _mix, _round_rect, draw_glyph, parent_bg,
    short_text, sp,
)
from .ui_controls import Card, PillLabel, RButton, RInput, SmoothProgress, Toggle, UrlBox
from .ui_panels import AssetList, CollapsibleLog, NodeList, ScrollFrame


class PagesMixin:
    # ================================================================== 下载页
    def _build_download_page(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["download"] = page
        self.dl_scroll = ScrollFrame(page, bg=BG)
        self.dl_scroll.pack(fill="both", expand=True)
        wrap = tk.Frame(self.dl_scroll.inner, bg=BG)
        wrap.pack(fill="x", padx=sp(64), pady=(sp(4), sp(16)))
        self.dl_wrap = wrap

        # ---- Hero 卡片：标题 + 大输入框 ----
        hero = Card(wrap, pad=20, radius=20, fill=SURFACE)
        hero.pack(fill="x")
        self.hero_card = hero
        hb = hero.body

        top_row = tk.Frame(hb, bg=SURFACE)
        top_row.pack(fill="x")
        PillLabel(top_row, text="极速 · 多节点并发聚合", fg=ACCENT_DARK, bg=ACCENT_SOFT,
                  dot=ACCENT, font_size=8.2, height=22, bg_parent=SURFACE).pack(side="left")
        PillLabel(top_row, text="硬件自适应线程", fg=MUTED, bg=SURFACE_2, bold=False,
                  font_size=8.2, height=22, bg_parent=SURFACE).pack(side="left", padx=(sp(8), 0))

        tk.Label(hb, text="粘贴或拖入链接，极速下载", bg=SURFACE, fg=TEXT,
                 font=F(18.5, "bold")).pack(anchor="w", pady=(sp(10), 0))
        tk.Label(hb, text="支持 GitHub Release 页面解析、直链、FTP、BT 种子 / 磁力、M3U8 与视频站点",
                 bg=SURFACE, fg=MUTED, font=F(9.2)).pack(anchor="w", pady=(sp(4), 0))

        self.url_box = UrlBox(hb, self.url_var, self._on_primary, on_change=self._on_url_changed,
                              bg=SURFACE)
        self.url_box.pack(fill="x", pady=(sp(14), sp(5)))
        self.url_input = self.url_box.entry

        hint = tk.Frame(hb, bg=SURFACE)
        hint.pack(fill="x")
        tk.Label(hint, text="拖入链接 / 粘贴网址，Release 页面会自动列出可下载文件",
                 bg=SURFACE, fg=DIM, font=F(8.5)).pack(side="left")
        self.btn_clear = RButton(hint, "清空", command=self._on_clear, kind="ghost", height=26,
                                 font_size=8.5, bg=SURFACE, padx=8)
        self.btn_clear.pack(side="right")
        self.btn_paste = RButton(hint, "粘贴", command=self._on_paste, kind="ghost", icon="link",
                                 height=26, font_size=8.5, bg=SURFACE, padx=8)
        self.btn_paste.pack(side="right", padx=(0, sp(2)))

        save_row = tk.Frame(hb, bg=SURFACE)
        save_row.pack(fill="x", pady=(sp(8), 0))
        fin = tk.Canvas(save_row, width=sp(16), height=sp(16), bg=SURFACE, highlightthickness=0, bd=0)
        fin.pack(side="left")
        draw_glyph(fin, "folder", sp(8), sp(8), sp(5.6), DIM, width=sp(1.4))
        tk.Label(save_row, text="保存到", bg=SURFACE, fg=DIM, font=F(8.5)).pack(side="left", padx=(sp(4), sp(6)))
        self.save_dir_label = tk.Label(save_row, text="", bg=SURFACE, fg=MUTED, font=F(8.5), anchor="w")
        self.save_dir_label.pack(side="left")
        change_lbl = tk.Label(save_row, text="更改", bg=SURFACE, fg=ACCENT_DARK, font=F(8.5, "bold"), cursor="hand2")
        change_lbl.pack(side="left", padx=(sp(8), 0))
        change_lbl.bind("<Button-1>", lambda e: self._on_browse())

        # ---- 动态区域：Release 文件卡片 / 下载进度卡片 ----
        self.dyn = tk.Frame(wrap, bg=BG)
        self.dyn.pack(fill="x")

        # Release 文件卡片
        rc = Card(self.dyn, pad=16, radius=18, fill=SURFACE)
        self.release_card = rc
        rb = rc.body
        rhead = tk.Frame(rb, bg=SURFACE)
        rhead.pack(fill="x")
        self.release_repo_lbl = tk.Label(rhead, text="Release 文件", bg=SURFACE, fg=TEXT,
                                         font=F(10.4, "bold"))
        self.release_repo_lbl.pack(side="left")
        self.release_tag_pill = PillLabel(rhead, text="", fg=ACCENT_DARK, bg=ACCENT_SOFT,
                                          font_size=8.0, height=21, bg_parent=SURFACE)
        self.release_tag_pill.pack(side="left", padx=(sp(8), 0))
        self.release_refresh_btn = RButton(rhead, "刷新", command=self._on_release_refresh,
                                           kind="ghost", icon="refresh", height=26, font_size=8.4,
                                           bg=SURFACE, padx=8)
        self.release_refresh_btn.pack(side="right")
        self.release_status = tk.Label(rb, text="", bg=SURFACE, fg=MUTED, font=F(8.6), anchor="w")
        self.release_status.pack(fill="x", pady=(sp(2), sp(6)))
        self.asset_list = AssetList(rb, self._on_asset_click, bg=SURFACE)
        self.asset_list.pack(fill="x")
        self.release_card_visible = False
        self._release_loaded = False

        # 下载进度卡片
        pc = Card(self.dyn, pad=18, radius=18, fill=SURFACE)
        self.progress_card = pc
        pb = pc.body
        phead = tk.Frame(pb, bg=SURFACE)
        phead.pack(fill="x")
        self.file_var = tk.StringVar(value="准备下载…")
        self.file_label = tk.Label(phead, textvariable=self.file_var, bg=SURFACE, fg=TEXT,
                                   font=F(10.6, "bold"), anchor="w")
        self.file_label.pack(side="left")
        self.status_pill = PillLabel(phead, text="就绪", fg=MUTED, bg=SURFACE_2, dot=MUTED,
                                     font_size=8.2, height=22, bg_parent=SURFACE)
        self.status_pill.pack(side="left", padx=(sp(10), 0))
        self.percent_var = tk.StringVar(value="--")
        self.percent_label = tk.Label(phead, textvariable=self.percent_var, bg=SURFACE, fg=ACCENT,
                                      font=F(17.0, "bold"))
        self.percent_label.pack(side="right")

        self.progress = SmoothProgress(pb, height=9, bg=SURFACE)
        self.progress.pack(fill="x", pady=(sp(10), sp(12)))

        stats = tk.Frame(pb, bg=SURFACE)
        stats.pack(fill="x")
        cols = [
            ("实时速度", "stat_speed", "—", ACCENT_DARK),
            ("已下载 / 总大小", "stat_done", "0 B / 0 B", TEXT),
            ("剩余时间", "stat_eta", "--:--", TEXT),
            ("活动连接", "stat_active", "0 / 0", TEXT),
            ("当前节点", "stat_mirror", "自动选择", TEXT),
        ]
        self.stat_vars = {}
        for i, (cap, key, default, color) in enumerate(cols):
            stats.grid_columnconfigure(i, weight=1, uniform="stat")
            cell = tk.Frame(stats, bg=SURFACE)
            cell.grid(row=0, column=i, sticky="w")
            tk.Label(cell, text=cap, bg=SURFACE, fg=DIM, font=F(8.0)).pack(anchor="w")
            var = tk.StringVar(value=default)
            self.stat_vars[key] = var
            setattr(self, key, var)
            lbl = tk.Label(cell, textvariable=var, bg=SURFACE, fg=color,
                           font=F(9.8, "bold") if key != "stat_mirror" else F(9.2, "bold"), anchor="w")
            lbl.pack(anchor="w", pady=(sp(1), 0))
            if key == "stat_mirror":
                lbl.configure(width=18, anchor="w")

        actions = tk.Frame(pb, bg=SURFACE)
        actions.pack(fill="x", pady=(sp(14), 0))
        self.actions_bar = actions
        self.pause_btn = RButton(actions, "暂停", command=self._on_pause, kind="secondary", icon="pause",
                                 height=34, font_size=9.0, bg=SURFACE)
        self.cancel_btn = RButton(actions, "取消", command=self._on_cancel, kind="danger", icon="close",
                                  height=34, font_size=9.0, bg=SURFACE)
        self.open_btn = RButton(actions, "打开所在文件夹", command=self._on_open_folder,
                                kind="secondary", icon="folder", height=34, font_size=9.0, bg=SURFACE)
        self.speed_btn = RButton(actions, "仅测速", command=self._on_speedtest, kind="ghost",
                                 height=30, font_size=8.8, bg=SURFACE)
        self.progress_card_visible = False

        # 运行日志（默认收起）
        self.log_panel = CollapsibleLog(wrap, bg=BG)
        self.log_panel.pack(fill="x", pady=(sp(8), sp(10)))

        # 底部特性说明
        self.feature_footer = tk.Frame(wrap, bg=BG)
        tk.Label(self.feature_footer,
                 text="并发实测节点速度  ·  多节点实时动态聚合  ·  断点续传  ·  SHA-256 校验",
                 bg=BG, fg=DIM, font=F(8.6)).pack(pady=(sp(8), sp(6)))

    # ================================================================== 节点页
    def _build_nodes_page(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["nodes"] = page
        content = tk.Frame(page, bg=BG)
        content.pack(fill="x", padx=sp(64), pady=(sp(4), 0))

        head = tk.Frame(content, bg=BG)
        head.pack(fill="x")
        left = tk.Frame(head, bg=BG)
        left.pack(side="left")
        tk.Label(left, text="镜像节点", bg=BG, fg=TEXT, font=F(16.5, "bold")).pack(anchor="w")
        tk.Label(left, text="下载前并发实测每个节点真实速度，下载中按实时吞吐动态分配流量",
                 bg=BG, fg=MUTED, font=F(9.0)).pack(anchor="w", pady=(sp(3), 0))
        self.rescan_btn = RButton(head, "重新测速", command=self._on_rescan, kind="secondary",
                                  icon="refresh", height=34, font_size=9.0, bg=BG)
        self.rescan_btn.pack(side="right")

        sc = Card(content, pad=14, radius=16, fill=SURFACE)
        sc.pack(fill="x", pady=(sp(12), 0))
        sb = sc.body
        for i, (cap, key, default) in enumerate((
            ("可用节点", "node_summary_count", "0 / 0"),
            ("最快节点", "node_summary_best", "等待测速"),
            ("文件大小", "node_summary_size", "—"),
        )):
            sb.grid_columnconfigure(i, weight=1, uniform="nodesum")
            cell = tk.Frame(sb, bg=SURFACE)
            cell.grid(row=0, column=i, sticky="w", padx=(sp(2) if i == 0 else sp(12), 0))
            tk.Label(cell, text=cap, bg=SURFACE, fg=DIM, font=F(8.0)).pack(anchor="w")
            var = tk.StringVar(value=default)
            setattr(self, key, var)
            tk.Label(cell, textvariable=var, bg=SURFACE, fg=TEXT, font=F(10.4, "bold")).pack(anchor="w", pady=(sp(1), 0))

        lc = Card(content, pad=8, radius=18, fill=SURFACE)
        lc.pack(fill="x", pady=(sp(12), 0))
        self.node_list = NodeList(lc.body, height=392, bg=SURFACE)
        self.node_list.pack(fill="x")
        self.node_summary_count.set("0 / 0")

    # ================================================================== 设置页
    def _build_settings_page(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["settings"] = page
        self.settings_scroll = ScrollFrame(page, bg=BG)
        self.settings_scroll.pack(fill="both", expand=True)
        content = tk.Frame(self.settings_scroll.inner, bg=BG)
        content.pack(fill="x", padx=sp(64), pady=(sp(4), sp(30)))

        tk.Label(content, text="设置", bg=BG, fg=TEXT, font=F(16.5, "bold")).pack(anchor="w")
        tk.Label(content, text="低频选项都收在这里：保存位置、性能、校验、Token 与镜像源",
                 bg=BG, fg=MUTED, font=F(9.0)).pack(anchor="w", pady=(sp(3), sp(12)))

        # ---------- 卡片 1：保存与性能 ----------
        c1 = Card(content, pad=18, radius=18, fill=SURFACE)
        c1.pack(fill="x")
        b1 = c1.body
        self._section_title(b1, "保存与性能")
        tk.Label(b1, text="保存目录", bg=SURFACE, fg=TEXT, font=F(9.4, "bold")).pack(anchor="w", pady=(sp(10), 0))
        tk.Label(b1, text="下载完成的文件会保存在这里", bg=SURFACE, fg=DIM, font=F(8.3)).pack(anchor="w", pady=(sp(1), sp(6)))
        dir_row = tk.Frame(b1, bg=SURFACE)
        dir_row.pack(fill="x")
        self.dir_input = RInput(dir_row, self.dir_var, placeholder="选择保存目录", height=40,
                                font_size=9.4, bg=SURFACE, padx=12)
        self.dir_input.pack(side="left", fill="x", expand=True)
        self.browse_btn = RButton(dir_row, "浏览", command=self._on_browse, kind="secondary",
                                  height=40, font_size=9.0, bg=SURFACE, width=64)
        self.browse_btn.pack(side="left", padx=(sp(8), 0))

        self._divider(b1)

        auto_row = tk.Frame(b1, bg=SURFACE)
        auto_row.pack(fill="x")
        left = tk.Frame(auto_row, bg=SURFACE)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="硬件自适应（极速模式）", bg=SURFACE, fg=TEXT, font=F(9.4, "bold")).pack(anchor="w")
        self.plan_reason_label = tk.Label(left, text="", bg=SURFACE, fg=DIM, font=F(8.4),
                                          justify="left", anchor="w", wraplength=sp(600))
        self.plan_reason_label.pack(anchor="w", pady=(sp(3), 0))
        self.auto_toggle = Toggle(auto_row, self.auto_var, command=self._on_auto_toggle, bg=SURFACE)
        self.auto_toggle.pack(side="right", padx=(sp(10), 0), pady=(sp(4), 0))
        self.auto_row = auto_row

        self.manual_frame = tk.Frame(b1, bg=SURFACE)
        tk.Label(self.manual_frame, text="线程数", bg=SURFACE, fg=MUTED, font=F(8.4)).grid(row=0, column=0, sticky="w")
        tk.Label(self.manual_frame, text="分块大小（MB）", bg=SURFACE, fg=MUTED, font=F(8.4)).grid(row=0, column=1, sticky="w", padx=(sp(12), 0))
        self.threads_input = RInput(self.manual_frame, self.threads_var, placeholder="例如 96",
                                    height=38, font_size=9.2, bg=SURFACE, padx=12)
        self.threads_input.grid(row=1, column=0, sticky="ew", pady=(sp(4), 0))
        self.chunk_input = RInput(self.manual_frame, self.chunk_var, placeholder="例如 4",
                                  height=38, font_size=9.2, bg=SURFACE, padx=12)
        self.chunk_input.grid(row=1, column=1, sticky="ew", padx=(sp(12), 0), pady=(sp(4), 0))
        self.manual_frame.grid_columnconfigure(0, weight=1)
        self.manual_frame.grid_columnconfigure(1, weight=1)
        for var in (self.threads_var, self.chunk_var):
            try:
                var.trace_add("write", lambda *a: self._update_plan_hint())
            except Exception:
                pass

        # ---------- 卡片 2：校验与网络 ----------
        c2 = Card(content, pad=18, radius=18, fill=SURFACE)
        c2.pack(fill="x", pady=(sp(12), 0))
        b2 = c2.body
        self._section_title(b2, "校验与网络")
        tk.Label(b2, text="SHA-256 校验（可选）", bg=SURFACE, fg=TEXT, font=F(9.4, "bold")).pack(anchor="w", pady=(sp(10), 0))
        tk.Label(b2, text="填写 64 位十六进制摘要后，下载完成会自动校验完整性；留空则跳过",
                 bg=SURFACE, fg=DIM, font=F(8.3)).pack(anchor="w", pady=(sp(1), sp(6)))
        self.sha_input = RInput(b2, self.sha_var, placeholder="可选：64 位十六进制 SHA-256，留空不校验",
                                height=40, font_size=9.2, bg=SURFACE, padx=12)
        self.sha_input.pack(fill="x")
        self._divider(b2)
        tk.Label(b2, text="GitHub Token（可选）", bg=SURFACE, fg=TEXT, font=F(9.4, "bold")).pack(anchor="w")
        tk.Label(b2, text="用于提高 Release 列表查询的 API 配额；留空会自动回退到网页解析，不影响使用",
                 bg=SURFACE, fg=DIM, font=F(8.3)).pack(anchor="w", pady=(sp(1), sp(6)))
        self.token_input = RInput(b2, self.token_var, placeholder="可选：ghp_… / github_pat_…（仅保存在本机配置）",
                                  height=40, font_size=9.2, bg=SURFACE, padx=12)
        self.token_input.pack(fill="x")

        # ---------- 卡片 3：下载引擎与镜像源 ----------
        c3 = Card(content, pad=18, radius=18, fill=SURFACE)
        c3.pack(fill="x", pady=(sp(12), 0))
        b3 = c3.body
        self._section_title(b3, "下载引擎与镜像源")
        info = self._engine_info or {}
        for key, title, desc in (
            ("aria2", "aria2c", "FTP / SFTP · BT 种子 · 磁力链接 · Metalink"),
            ("ytdlp", "yt-dlp", "M3U8 / HLS / DASH · 视频站点解析下载"),
        ):
            st = info.get(key, {})
            row = tk.Frame(b3, bg=SURFACE)
            row.pack(fill="x", pady=(sp(8), 0))
            ok = bool(st.get("ok"))
            ver = st.get("version") or ""
            PillLabel(row, text=("可用" + (f" · {ver}" if ver else "")) if ok else "未找到",
                      fg=GREEN if ok else RED, bg=GREEN_SOFT if ok else RED_SOFT,
                      font_size=8.0, height=21, bg_parent=SURFACE).pack(side="left")
            tk.Label(row, text=title, bg=SURFACE, fg=TEXT, font=F(9.4, "bold")).pack(side="left", padx=(sp(8), 0))
            tk.Label(row, text=desc, bg=SURFACE, fg=DIM, font=F(8.3)).pack(side="left", padx=(sp(10), 0))

        self._divider(b3)

        mhead = tk.Frame(b3, bg=SURFACE, cursor="hand2")
        mhead.pack(fill="x")
        self.mirror_chev = tk.Canvas(mhead, width=sp(16), height=sp(16), bg=SURFACE,
                                     highlightthickness=0, bd=0, cursor="hand2")
        self.mirror_chev.pack(side="left")
        self.mirror_head_lbl = tk.Label(mhead, text="镜像源管理", bg=SURFACE, fg=TEXT,
                                        font=F(9.4, "bold"), cursor="hand2")
        self.mirror_head_lbl.pack(side="left", padx=(sp(4), 0))
        self.mirror_count_lbl = tk.Label(mhead, text="", bg=SURFACE, fg=DIM, font=F(8.4), cursor="hand2")
        self.mirror_count_lbl.pack(side="left", padx=(sp(8), 0))
        self.reset_mirrors_btn = RButton(mhead, "恢复默认", command=self._on_reset_mirrors,
                                         kind="ghost", height=26, font_size=8.4, bg=SURFACE, padx=8)
        self.reset_mirrors_btn.pack(side="right")
        for w in (mhead, self.mirror_chev, self.mirror_head_lbl, self.mirror_count_lbl):
            w.bind("<Button-1>", lambda e: self._toggle_mirror_panel())
        self.mirror_body = tk.Frame(b3, bg=SURFACE)
        self._mirror_expanded = False
        self._draw_mirror_chev()
        self.mirror_vars: list[tuple[str, tk.BooleanVar, Toggle]] = []
        self._rebuild_mirror_rows()

        # ---------- 卡片 4：关于 ----------
        c4 = Card(content, pad=16, radius=18, fill=SURFACE)
        c4.pack(fill="x", pady=(sp(12), 0))
        b4 = c4.body
        row = tk.Frame(b4, bg=SURFACE)
        row.pack(fill="x")
        left = tk.Frame(row, bg=SURFACE)
        left.pack(side="left")
        tk.Label(left, text=f"{APP_NAME}  v{__version__}", bg=SURFACE, fg=TEXT, font=F(10.0, "bold")).pack(anchor="w")
        tk.Label(left, text="全协议极速下载器 · Python + tkinter 自绘界面 · 单文件 EXE 内置 aria2c 与 yt-dlp",
                 bg=SURFACE, fg=DIM, font=F(8.4)).pack(anchor="w", pady=(sp(2), 0))
        RButton(row, "GitHub 仓库", command=self._open_repo, kind="secondary", icon="globe",
                height=32, font_size=8.8, bg=SURFACE).pack(side="right")
        self.settings_scroll.bind_wheel_tree()

    # ------------------------------------------------------------------ 设置页小组件
    @staticmethod
    def _section_title(parent, text: str):
        tk.Label(parent, text=text, bg=SURFACE, fg=ACCENT_DARK, font=F(8.4, "bold")).pack(anchor="w")

    @staticmethod
    def _divider(parent):
        tk.Frame(parent, bg=_mix(BORDER, SURFACE, 0.25), height=1).pack(fill="x", pady=(sp(14), sp(12)))

    def _reposition_manual_frame(self, show: bool):
        if show:
            if not self.manual_frame.winfo_manager():
                self.manual_frame.pack(fill="x", pady=(sp(10), 0), after=self.auto_row)
        else:
            if self.manual_frame.winfo_manager():
                self.manual_frame.pack_forget()

    def _sync_manual_visibility(self):
        auto = bool(self.auto_var.get())
        self._reposition_manual_frame(not auto)
        self._update_plan_hint()

    def _update_plan_hint(self):
        try:
            sysdesc = hardware.system_label()
            if bool(self.auto_var.get()):
                plan = hardware.recommend_plan(None)
            else:
                try:
                    tv = int(float(self.threads_var.get().strip() or "0"))
                except Exception:
                    tv = 0
                try:
                    cv = float(self.chunk_var.get().strip() or "0")
                except Exception:
                    cv = 0.0
                plan = hardware.recommend_plan(None, threads=tv if tv > 0 else None,
                                               chunk_mb=cv if cv > 0 else None)
            self.plan_reason_label.configure(
                text=f"当前设备：{sysdesc}\n{plan['reason']}"
            )
        except Exception:
            pass

    def _on_auto_toggle(self):
        self._sync_manual_visibility()
        self._persist_prefs()
        self._refresh_save_dir_label()

    def _refresh_save_dir_label(self):
        try:
            d = self.dir_var.get().strip() or cfgmod.default_download_dir()
            self.save_dir_label.configure(text=short_text(d, 56))
        except Exception:
            pass

    # ------------------------------------------------------------------ 镜像源管理
    def _draw_mirror_chev(self):
        try:
            self.mirror_chev.delete("all")
            draw_glyph(self.mirror_chev, "chevron_down" if self._mirror_expanded else "chevron_right",
                       sp(8), sp(8), sp(5.2), MUTED, width=sp(1.6))
        except Exception:
            pass

    def _toggle_mirror_panel(self):
        self._mirror_expanded = not self._mirror_expanded
        self._draw_mirror_chev()
        if self._mirror_expanded:
            self.mirror_body.pack(fill="x", pady=(sp(8), 0))
            self.settings_scroll.bind_wheel_tree()
        else:
            self.mirror_body.pack_forget()

    def _rebuild_mirror_rows(self):
        for w in self.mirror_body.winfo_children():
            w.destroy()
        self.mirror_vars = []
        mirrors = self.cfg.get("mirrors") or []
        self.mirror_head_lbl.configure(text="镜像源管理")
        self.mirror_count_lbl.configure(text=f"已启用 {sum(1 for m in mirrors if m.get('enabled', True))} / {len(mirrors)} 个")
        for i, m in enumerate(mirrors):
            tpl = str(m.get("template") or "")
            name = str(m.get("name") or tpl)
            row = tk.Frame(self.mirror_body, bg=SURFACE)
            row.pack(fill="x", pady=sp(3))
            var = tk.BooleanVar(value=bool(m.get("enabled", True)))
            tgl = Toggle(row, var, command=lambda t=tpl, v=var: self._on_mirror_toggle(t, v), bg=SURFACE)
            tgl.pack(side="right", padx=(sp(8), 0))
            tk.Label(row, text=name, bg=SURFACE, fg=TEXT, font=F(9.0)).pack(side="left")
            tk.Label(row, text=short_text(tpl, 46), bg=SURFACE, fg=DIM, font=F(7.9)).pack(side="left", padx=(sp(10), 0))
            self.mirror_vars.append((tpl, var, tgl))
        if self._mirror_expanded:
            self.settings_scroll.bind_wheel_tree()

    def _on_mirror_toggle(self, template: str, var: tk.BooleanVar):
        for m in self.cfg.get("mirrors") or []:
            if (m.get("template") or "").strip() == (template or "").strip():
                m["enabled"] = bool(var.get())
                break
        cfgmod.save_config(self.cfg)
        self.mirror_count_lbl.configure(
            text=f"已启用 {sum(1 for m in self.cfg.get('mirrors') or [] if m.get('enabled', True))} / {len(self.cfg.get('mirrors') or [])} 个"
        )

    def _on_reset_mirrors(self):
        self.cfg["mirrors"] = copy.deepcopy(DEFAULT_MIRRORS)
        self.cfg["mirror_version"] = 2
        cfgmod.save_config(self.cfg)
        self._rebuild_mirror_rows()
        self.toast.show("已恢复默认镜像源", kind="success", duration=2200)

    def _open_repo(self):
        try:
            webbrowser.open(REPO_URL)
        except Exception:
            pass
