"""GHMirrorDL 界面模块：App 业务动作（开始下载 / 会话线程 / 多引擎调度 / 暂停取消 / 事件轮询 / 收尾）"""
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


class ActionsMixin:
    # ------------------------------------------------------------------ 用户操作：输入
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

    # ------------------------------------------------------------------ 开始下载
    def _on_start(self):
        if self.phase != "idle":
            return
        raw = self.url_var.get()
        url, kind, ecode = resolve_input(raw)
        if not url:
            msg = {
                "thunder": "迅雷链接解码失败，请检查链接是否完整",
                "magnet": "磁力链接格式不正确（缺少 xt=urn: 特征码）",
                "ftp": "FTP / SFTP 链接格式不正确，需包含主机地址",
            }.get(ecode, "请输入有效的下载链接（支持 http(s) / GitHub / FTP / 磁力 / 种子 / m3u8 / 视频站点）")
            self.toast.show(msg, kind="warn", duration=3600)
            self._show_page("download", animate=self.current_page != "download")
            self.url_input.focus()
            return
        if kind == "ed2k":
            self.toast.show("ed2k 链接需要 eMule / aMule 内核，本软件暂不支持", kind="warn", duration=3600)
            return
        if kind in ("ftp", "magnet", "torrent", "metalink") and not self._engine_info.get("aria2", {}).get("ok"):
            self.toast.show("未找到 aria2 引擎，无法处理该链接（请使用完整安装包）", kind="error", duration=3800)
            return
        if kind == "ytdlp" and not self._engine_info.get("ytdlp", {}).get("ok"):
            self.toast.show("未找到 yt-dlp 引擎，无法解析该视频 / 流媒体链接", kind="error", duration=3800)
            return
        if url != raw.strip():
            self.url_var.set(url)
        self.engine_kind = kind
        sha = self.sha_var.get().strip()
        if sha and not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
            self.toast.show("SHA-256 应为 64 位十六进制字符，留空则不校验", kind="warn", duration=3400)
            self._show_page("settings", animate=True)
            self.sha_input.focus()
            return
        save_dir = self.dir_var.get().strip() or cfgmod.default_download_dir()
        try:
            os.makedirs(save_dir, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            self.toast.show(f"保存目录不可用：{e}", kind="error", duration=3800)
            return
        self.dir_var.set(save_dir)
        self._persist_prefs()
        self.cfg["save_dir"] = save_dir
        self.cfg["last_url"] = url
        cfgmod.save_config(self.cfg)

        self._reset_progress()
        self._prefill_mirror_rows()
        self.file_var.set(suggest_name(url, kind) if kind != "http" else filename_from_url(url))
        self.percent_var.set("--")
        self.progress.set_phase("probing")
        self.phase = "probing"
        self._update_buttons()
        if kind == "http":
            self._set_status("正在并发测速并选择最快镜像…", ACCENT)
            usable = [m for m in filter_mirrors_for_url(url, self.cfg["mirrors"]) if m.get("enabled", True)]
            self._log(f"新任务：{url}")
            if is_github_url(url):
                self._log(f"并发探测 {len(usable)} 个候选节点（512 KB 测速 + 内容合法性校验）…")
            else:
                self._log("非 GitHub 直链，仅使用直连节点进行测速与下载…")
        else:
            self._set_status(f"正在启动 {kind_label(kind)} 引擎…", ACCENT)
            shown = url if len(url) <= 120 else url[:117] + "…"
            self._log(f"新任务（{kind_name(kind)}）：{shown}")
            self._log(f"链接类型：{kind_name(kind)} → 调度 {kind_label(kind)}")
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
        t = threading.Thread(target=self._session_worker, args=(url, save_dir, sha, auto, t_val, c_val, kind), daemon=True)
        t.start()

    def _persist_prefs(self):
        try:
            auto = bool(self.auto_var.get())
            self.cfg["auto_threads"] = auto
            self.cfg["auto_chunk"] = auto
            if not auto:
                self.cfg["threads"] = int(float(self.threads_var.get() or 0))
                self.cfg["chunk_mb"] = float(self.chunk_var.get() or 0)
        except Exception:
            pass

    # ---- 仅测速 / 节点页重新测速 ----
    def _on_speedtest(self):
        if self.phase != "idle":
            return
        raw = self.url_var.get()
        url, kind, _ecode = resolve_input(raw)
        if not url:
            self.toast.show("请先在「下载」页填写有效的下载链接", kind="warn", duration=3000)
            self._show_page("download", animate=self.current_page != "download")
            self.url_input.focus()
            return
        if kind != "http":
            self.toast.show(f"该链接由 {kind_label(kind)} 处理，不走镜像测速", kind="warn", duration=3200)
            return
        if url != raw.strip():
            self.url_var.set(url)
        self._prefill_mirror_rows()
        self.phase = "probing"
        self._update_buttons()
        self._set_status("正在并发测速…", ACCENT)
        self.file_var.set("仅测速模式 · 不下载文件")
        self.percent_var.set("--")
        self.progress.set_phase("probing")
        self._log(f"仅测速：{url}")
        threading.Thread(target=self._speedtest_worker, args=(url,), daemon=True).start()

    def _on_rescan(self):
        if self.phase != "idle":
            return
        self._on_speedtest()

    def _speedtest_worker(self, url: str):
        try:
            cfgs = filter_mirrors_for_url(url, self.cfg["mirrors"])
            if not is_github_url(url):
                cfgs = [m for m in cfgs if m.get("enabled", True)]
            if not cfgs:
                self.events.put(("speedtest_done", [], 0))
                self.events.put(("ui_log", "没有可用于该链接的节点：非 GitHub 链接仅支持直连节点"))
                return
            results = probe_mirrors(url, cfgs, probe_bytes=512 * 1024, timeout=6.0,
                                    on_result=lambda r: self.events.put(("probe_row", r)))
            ranked = rank_results(results)
            total = pick_total(results)
            self.events.put(("speedtest_done", ranked, total))
        except Exception as e:  # noqa: BLE001
            self.events.put(("speedtest_done", [], 0))
            self.events.put(("ui_log", f"测速异常：{e}"))

    # ---- 完整会话：测速 → 选择最快 → 下载 ----
    def _session_worker(self, url: str, save_dir: str, sha: str, auto: bool, t_val: int, c_val: float, kind: str = "http"):
        try:
            if kind != "http":
                self._run_generic_engine(url, kind, save_dir, sha, auto, t_val)
                return
            cfgs = filter_mirrors_for_url(url, self.cfg["mirrors"])
            if not is_github_url(url):
                cfgs = [m for m in cfgs if m.get("enabled", True)]
            if not cfgs:
                self.events.put(("session_end", "error", "非 GitHub 链接仅走直连下载，请到「设置 → 镜像源」启用 GitHub 直连节点。", ""))
                return
            results = probe_mirrors(url, cfgs, probe_bytes=512 * 1024, timeout=6.0,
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

    def _run_generic_engine(self, url: str, kind: str, save_dir: str, sha: str, auto: bool, t_val: int):
        """非 HTTP 链接：交给 aria2（FTP/磁力/BT/Metalink）或 yt-dlp（视频/流媒体）引擎。"""
        try:
            if auto:
                threads = hardware.recommend_plan(None)["threads"]
            else:
                threads = t_val if t_val and t_val > 0 else hardware.recommend_plan(None)["threads"]
            threads = max(4, min(16, int(threads)))
            dest = os.path.join(save_dir, suggest_name(url, kind))
            eng = create_engine(kind, url, save_dir, dest, threads=threads, sha256=sha or None)
            if eng is None:
                self.events.put(("session_end", "error", f"不支持的链接类型：{kind}", dest))
                return
            self.engine = eng
            if kind == "ytdlp":
                reason = "yt-dlp 视频/流媒体引擎 · 16 分片并发（HLS/DASH 自动并行下载）"
            else:
                reason = f"{kind_label(kind)} · 最多 {threads} 连接并发" + ("（按硬件自动适配）" if auto else "（手动线程数）")
            self.events.put(("engine_plan", {"reason": reason, "kind": kind}, dest))
            status = eng.run()
            final_dest = eng.stats().get("dest") or dest
            self.events.put(("session_end", status, eng.error or "", final_dest))
        except Exception as e:  # noqa: BLE001
            self.events.put(("session_end", "error", f"发生未预期错误：{e}", ""))

    # ---- 暂停 / 继续 / 取消 ----
    def _on_pause(self):
        if self.engine is None:
            return
        if self.phase == "downloading":
            self.engine.pause()
            self.phase = "paused"
            self.progress.set_phase("paused")
            self.percent_label.configure(fg=YELLOW)
            self._set_status("已暂停", YELLOW)
        elif self.phase == "paused":
            self.engine.resume()
            self.phase = "downloading"
            self.progress.set_phase("downloading")
            self.percent_label.configure(fg=ACCENT)
            self._set_status("正在下载…", ACCENT)
        self._update_buttons()

    def _on_cancel(self):
        if self.engine is not None and self.phase in ("downloading", "paused"):
            self.engine.cancel()
            self._set_status("正在取消…", YELLOW)
            self.pause_btn.set_enabled(False)
            self.cancel_btn.set_enabled(False)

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
            self.progress.set_phase("downloading")
            self.percent_label.configure(fg=ACCENT)
            self._update_buttons()
        elif kind == "speedtest_done":
            ranked, total = ev[1], ev[2]
            self._apply_ranking(ranked, total)
            self._log_ranking(ranked, total)
            self.phase = "idle"
            self.progress.set_phase("idle")
            self.progress.set_target(0, animate=False)
            self.percent_var.set("--")
            self._update_buttons()
            ok = [r for r in ranked if r.ok]
            if ok:
                self._set_status(f"测速完成 · 最快节点：{ok[0].name}（{ok[0].speed_text}）", GREEN)
                self.toast.show(f"测速完成，最快节点 {ok[0].name} · {ok[0].speed_text}", kind="success", duration=2800)
            else:
                self._set_status("测速完成 · 无可用节点", RED)
                self.toast.show("测速完成，但没有可用节点", kind="error", duration=3400)
        elif kind == "engine_plan":
            plan, dest = ev[1], ev[2]
            self._log(f"下载方式：{kind_name(self.engine_kind)}")
            self._log(f"下载计划：{plan['reason']}")
            self._log(f"保存目录：{os.path.dirname(dest)}")
            self.file_var.set(f"{os.path.basename(dest)} · 解析中…")
            self._set_status(f"正在下载 · {os.path.basename(dest)}", ACCENT)
            self.phase = "downloading"
            self.progress.set_phase("downloading")
            self.percent_label.configure(fg=ACCENT)
            self._update_buttons()
        elif kind == "plan":
            plan, dest, total = ev[1], ev[2], ev[3]
            if total:
                self._log(f"文件大小：{fmt_bytes(total)}（{total:,} 字节）")
            self._log(f"下载计划：{plan['reason']}")
            self._log(f"保存到：{dest}")
            self.file_var.set(f"{os.path.basename(dest)} · {fmt_bytes(total) if total else '大小未知'}")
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
            self.progress.set_target(pct, animate=True)
        self.stat_done.set(f"{fmt_bytes(cur)} / {fmt_bytes(total) if total else '未知'}")
        self.stat_speed.set(fmt_speed(st["speed"]))
        self.stat_eta.set(fmt_eta(st["eta"]))
        self.stat_active.set(f"{st['active']} / {st['threads']}")
        self.stat_mirror.set(st["mirror"] or "—")
        if self.phase == "downloading" and self.engine_kind != "http":
            if total > 0:
                if self.progress._phase != "downloading":
                    self.progress.set_phase("downloading")
                    self.percent_label.configure(fg=ACCENT)
                self.percent_var.set(f"{self.progress.value:.1f}%")
            else:
                if self.progress._phase != "probing":
                    self.progress.set_phase("probing")
                self.percent_var.set("--")
        elif self.phase in ("downloading", "verifying", "paused"):
            self.percent_var.set(f"{self.progress.value:.1f}%")
        if status == "running" and self.phase == "probing":
            self.phase = "downloading"
            self.progress.set_phase("downloading")
            self._update_buttons()
        elif status == "verifying":
            if self.phase != "verifying":
                self.phase = "verifying"
                self.progress.set_phase("verifying")
                self.percent_label.configure(fg=VIOLET)
                self._set_status("正在校验文件完整性…", VIOLET)
                self._update_buttons()
        elif self.phase == "paused" and self.engine_kind != "http":
            # 非 HTTP 引擎暂停时保持百分比/进度条为暂停态
            self.progress.set_phase("paused")
            self.percent_label.configure(fg=YELLOW)

    def _on_session_end(self, status: str, msg: str, dest: str):
        if status == "done":
            self.phase = "idle"
            self._update_buttons()
            self._set_status("下载完成", GREEN)
            self.progress.set_phase("done")
            self.progress.set_target(100, animate=True)
            self.percent_var.set("100.0%")
            self.percent_label.configure(fg=GREEN)
            self.stat_eta.set("00:00")
            st = self.engine.stats() if self.engine else {}
            self._log(
                f"下载完成：{dest} · 峰值速度 {fmt_speed(st.get('peak', 0)) if st else '—'} · "
                f"SHA-256：{st.get('sha256_actual') or '未校验'}"
            )
            self._append_log(f"===== 任务完成：{dest} =====")
            self.engine = None
            self.toast.show(f"下载完成 · {os.path.basename(dest)}", kind="success", action_text="打开文件夹",
                            action_cb=lambda d=dest: self._open_folder(d), duration=5200)
        elif status == "canceled":
            self.phase = "idle"
            self._update_buttons()
            self._set_status("已取消（临时文件已清理）", YELLOW)
            self.progress.set_phase("idle")
            self.progress.set_target(0, animate=True)
            self.percent_var.set("--")
            self.percent_label.configure(fg=ACCENT)
            self._log("任务已取消，临时分块文件已清理。")
            self.engine = None
        else:
            self.phase = "idle"
            self._update_buttons()
            self._set_status("下载失败", RED)
            self.progress.set_phase("error")
            self.percent_label.configure(fg=RED)
            self._log(f"下载失败：{msg}")
            self._append_log("===== 任务失败 =====")
            self.engine = None
            self.toast.show(f"下载失败：{msg or '未知错误'}", kind="error", duration=5200)
            self.log_panel.toggle(expand=True)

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
