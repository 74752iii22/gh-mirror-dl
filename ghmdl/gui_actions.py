"""GHMirrorDL 界面模块：App 业务动作（链接导入 / Release 解析 / 下载会话 / 多引擎调度 / 事件轮询）。"""
from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from . import APP_NAME, __version__
from . import config as cfgmod
from . import dnd, hardware, release
from .mirrors import (
    ProbeResult, filename_from_url, is_github_url, pick_total, probe_mirrors, rank_results,
)
from .engines import (
    create_engine, filter_mirrors_for_url, kind_label, kind_name, resolve_input, suggest_name,
)
from .ui_theme import (
    ACCENT, ACCENT_DARK, ACCENT_SOFT, DIM, FG, GREEN, MUTED, RED, TEXT, VIOLET, YELLOW,
    fmt_bytes, fmt_eta, fmt_speed, fmt_bytes as _fb, F, sp, short_text,
)

PROBE_BYTES = 512 * 1024
PROBE_TIMEOUT = 6.0


class ActionsMixin:
    # ================================================================== 链接输入
    def _set_url_text(self, text: str):
        self._suppress_url_watch = True
        try:
            self.url_var.set(text or "")
            try:
                self.url_input.icursor("end")
                self.url_input.xview_moveto(1.0)
            except Exception:
                pass
        finally:
            self._suppress_url_watch = False

    def _cancel_release_timer(self):
        if self._release_timer is not None:
            try:
                self.root.after_cancel(self._release_timer)
            except Exception:
                pass
            self._release_timer = None

    def _on_url_changed(self, *_a):
        if self._suppress_url_watch:
            return
        self._cancel_release_timer()
        raw = self.url_var.get().strip()
        if not raw:
            if self.release_card_visible:
                self._hide_release_card()
            return
        info = release.parse_release_url(raw)
        if info is None:
            if self.release_card_visible:
                self._hide_release_card()
            return
        # 输入了 Release / 仓库地址：停顿 420ms 后自动解析文件列表
        self._release_explicit = False
        self._release_timer = self.root.after(420, lambda i=info: self._auto_parse_release(i))

    def _auto_parse_release(self, info: dict):
        self._release_timer = None
        if self.phase != "idle":
            return
        self._start_release_fetch(info, explicit=False)

    def _on_paste(self):
        try:
            txt = self.root.clipboard_get()
        except Exception:
            txt = ""
        url = dnd.extract_first_url(txt)
        if not url and txt and len(txt.strip()) < 2048 and not any(ch in txt for ch in "\n\r"):
            url = txt.strip().strip('"').strip("'")
        if not url:
            self.toast.show("剪贴板里没有可识别的链接", kind="warn", duration=2400)
            return
        self._set_url_text(url)
        self.url_input.focus_set()
        self.toast.show("已粘贴链接", kind="info", duration=1400)
        info = release.parse_release_url(url)
        if info is not None:
            self._cancel_release_timer()
            self._start_release_fetch(info, explicit=True)

    def _on_clear(self):
        self._cancel_release_timer()
        self.release_seq += 1
        self.release_info = None
        self.release_card_visible = False
        self._release_loaded = False
        self._sync_download_layout()
        self._set_url_text("")
        self.url_box.entry.focus_set()

    def _show_url_menu(self, e):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="粘贴并解析", command=self._on_paste)
        menu.add_command(label="粘贴", command=self._on_paste)
        menu.add_separator()
        menu.add_command(label="清空", command=self._on_clear)
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass
        return "break"

    def _on_ctrl_v(self, e):
        try:
            w = e.widget
        except Exception:
            w = None
        if isinstance(w, (tk.Entry, tk.Text)):
            return None
        self._on_paste()
        return "break"

    # ================================================================== 拖拽
    def _setup_dnd(self):
        try:
            self._dnd_mode = dnd.setup_drop(self.root, self._on_drop_url,
                                            on_enter=self._on_drop_enter, on_leave=self._on_drop_leave)
        except Exception:
            self._dnd_mode = "none"

    def _on_drop_enter(self):
        try:
            self.url_box.set_drag_active(True)
        except Exception:
            pass

    def _on_drop_leave(self):
        try:
            self.url_box.set_drag_active(False)
        except Exception:
            pass

    def _on_drop_url(self, url: str):
        self._on_drop_leave()
        if not url:
            return
        self._set_url_text(url)
        self.url_input.focus_set()
        self.toast.show("已导入拖入的链接", kind="info", duration=1600)
        self._on_url_changed()

    # ================================================================== Release 解析
    def _hide_release_card(self):
        self.release_card_visible = False
        self._release_loaded = False
        self.release_info = None
        self._sync_download_layout()

    def _on_primary(self):
        if self.phase != "idle":
            return
        raw = self.url_var.get().strip()
        if not raw:
            self.toast.show("请先粘贴或拖入下载链接", kind="warn", duration=2400)
            self.url_box.entry.focus_set()
            return
        info = release.parse_release_url(raw)
        if info is not None:
            self._cancel_release_timer()
            self._start_release_fetch(info, explicit=True)
            return
        self._begin_download(raw)

    def _on_release_refresh(self):
        if self.phase != "idle":
            return
        raw = self.url_var.get().strip()
        info = release.parse_release_url(raw)
        if info is None and self.release_info is not None:
            info = {"owner": self.release_info.owner, "repo": self.release_info.repo,
                    "tag": self.release_info.tag}
        if info is None:
            self.toast.show("请先输入 GitHub Release 页面地址", kind="warn", duration=2400)
            return
        self._start_release_fetch(info, explicit=True)

    def _start_release_fetch(self, info: dict, explicit: bool = False):
        self._cancel_release_timer()
        self.release_seq += 1
        seq = self.release_seq
        self._release_explicit = explicit
        owner, repo = info.get("owner", ""), info.get("repo", "")
        tag = info.get("tag") or ""
        self.release_card_visible = True
        self._release_loaded = False
        self.release_repo_lbl.configure(text=f"Release · {owner}/{repo}")
        if tag:
            self.release_tag_pill.set(tag, fg=ACCENT_DARK, bg=ACCENT_SOFT)
            if not self.release_tag_pill.winfo_manager():
                self.release_tag_pill.pack(side="left", padx=(sp(8), 0))
        else:
            self.release_tag_pill.pack_forget()
        self.release_status.configure(text="正在读取 Release 文件列表…", fg=MUTED)
        self.asset_list.pack_forget()
        self.release_refresh_btn.set_enabled(False)
        self._sync_download_layout()
        token = self.token_var.get().strip()

        def worker():
            try:
                r = release.fetch_release(info, token=token)
                self.events.put(("release_done", seq, r, ""))
            except Exception as e:  # noqa: BLE001
                self.events.put(("release_done", seq, None, str(e) or e.__class__.__name__))

        threading.Thread(target=worker, daemon=True).start()

    def _on_release_done(self, seq: int, r, err: str):
        if seq != self.release_seq:
            return
        try:
            self.release_refresh_btn.set_enabled(self.phase == "idle")
        except Exception:
            pass
        if r is None:
            self._release_loaded = False
            if not self.release_card_visible:
                return
            self.asset_list.pack_forget()
            self.release_status.configure(text=f"读取失败：{err}", fg=RED)
            if self._release_explicit:
                self.toast.show(f"Release 解析失败：{err}", kind="warn", duration=3600)
            self._log(f"Release 解析失败：{err}")
            return
        self.release_info = r
        self._release_loaded = True
        self.release_card_visible = True
        self.release_repo_lbl.configure(text=f"Release · {r.owner}/{r.repo}")
        if r.tag:
            self.release_tag_pill.set(r.tag, fg=ACCENT_DARK, bg=ACCENT_SOFT)
            if not self.release_tag_pill.winfo_manager():
                self.release_tag_pill.pack(side="left", padx=(sp(8), 0))
        else:
            self.release_tag_pill.pack_forget()
        n = len(r.assets)
        total = r.total_size
        status = f"共 {n} 个文件"
        if total:
            status += f" · 合计 {release.format_size(total)}"
        status += " · 点击任意文件即可开始极速下载" if n else ""
        self.release_status.configure(text=status, fg=MUTED)
        self.asset_list.pack(fill="x")
        if n:
            self.asset_list.set_assets(r.assets)
        else:
            self.asset_list.clear()
        self._sync_download_layout()
        self._log(f"Release 解析完成：{r.owner}/{r.repo} @ {r.tag or 'latest'} → {n} 个文件"
                  f"（来源：{'GitHub API' if r.source == 'api' else '网页解析'}）")
        if self._release_explicit:
            self.toast.show(f"已找到 {n} 个可下载文件", kind="success", duration=2200)

    def _on_asset_click(self, asset):
        if self.phase != "idle":
            self.toast.show("当前有任务正在进行，请等待完成或先取消", kind="warn", duration=2600)
            return
        try:
            url = asset.url
            name = asset.name
        except Exception:
            return
        self._begin_download(url, explicit_name=name)

    # ================================================================== 开始下载
    def _on_browse(self):
        d = filedialog.askdirectory(parent=self.root, initialdir=self.dir_var.get() or cfgmod.default_download_dir())
        if d:
            self.dir_var.set(d)
            self._refresh_save_dir_label()
            self._persist_prefs()
            self._update_plan_hint()

    def _begin_download(self, raw: str, explicit_name: str | None = None):
        if self.phase != "idle":
            return
        raw = (raw or "").strip()
        info = release.parse_release_url(raw)
        if info is not None:
            self._start_release_fetch(info, explicit=True)
            return
        url, kind, ecode = resolve_input(raw)
        if not url:
            msg = {
                "thunder": "迅雷链接解码失败，请检查链接是否完整",
                "magnet": "磁力链接格式不正确（缺少 xt=urn: 特征码）",
                "ftp": "FTP / SFTP 链接格式不正确，需包含主机地址",
            }.get(ecode, "请输入有效的下载链接（支持 http(s) / GitHub / FTP / 磁力 / 种子 / m3u8 / 视频站点）")
            self.toast.show(msg, kind="warn", duration=3400)
            self._show_page("download", animate=self.current_page != "download")
            self.url_input.focus_set()
            return
        if kind == "ed2k":
            self.toast.show("ed2k 链接需要 eMule / aMule 内核，本软件暂不支持", kind="warn", duration=3400)
            return
        if kind in ("ftp", "magnet", "torrent", "metalink") and not self._engine_info.get("aria2", {}).get("ok"):
            self.toast.show("未找到 aria2 引擎，无法处理该链接（请使用完整安装包）", kind="error", duration=3600)
            return
        if kind == "ytdlp" and not self._engine_info.get("ytdlp", {}).get("ok"):
            self.toast.show("未找到 yt-dlp 引擎，无法解析该视频 / 流媒体链接", kind="error", duration=3600)
            return
        if explicit_name is None and url != self.url_var.get().strip():
            self._set_url_text(url)
        sha = self.sha_var.get().strip()
        if sha and not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
            self.toast.show("SHA-256 应为 64 位十六进制字符，留空则不校验", kind="warn", duration=3200)
            self._show_page("settings", animate=True)
            self.sha_input.focus()
            return
        save_dir = self.dir_var.get().strip() or cfgmod.default_download_dir()
        try:
            os.makedirs(save_dir, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            self.toast.show(f"保存目录不可用：{e}", kind="error", duration=3400)
            return
        self.dir_var.set(save_dir)
        self._refresh_save_dir_label()
        self._persist_prefs()
        self.cfg["last_url"] = url
        cfgmod.save_config(self.cfg)

        self.engine_kind = kind
        self.last_done_dest = ""
        self._is_speedtest = False
        self._reset_progress()
        self.log_panel.clear()
        self._prefill_mirror_rows(is_github=is_github_url(url))
        self.progress_card_visible = True
        self._sync_download_layout()
        display_name = explicit_name or (suggest_name(url, kind) if kind != "http" else filename_from_url(url))
        self.file_var.set(display_name)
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
        threading.Thread(target=self._session_worker,
                         args=(url, save_dir, sha, auto, t_val, c_val, kind), daemon=True).start()

    # ================================================================== 节点预填 / 测速 / 下载
    def _prefill_mirror_rows(self, is_github: bool = True):
        if not hasattr(self, "node_list"):
            return
        mirrors = self.cfg.get("mirrors") or []
        if is_github:
            names = [m.get("name") or m.get("template") or "" for m in mirrors if m.get("enabled", True)]
        else:
            names = [m.get("name") or m.get("template") or "" for m in mirrors
                     if m.get("enabled", True) and (m.get("template") or "").strip() == "{url}"]
        self.probe_results = {}
        self.node_list.set_pending(names)
        try:
            self.node_summary_count.set(f"0 / {len(names)}")
            self.node_summary_best.set("测试中…")
            self.node_summary_size.set("—")
        except Exception:
            pass

    def _update_probe_row(self, r: ProbeResult):
        self.probe_results[r.name] = r
        try:
            self.node_list.upsert_result(r)
        except Exception:
            pass
        try:
            ok = [x for x in self.probe_results.values() if x.ok]
            self.node_summary_count.set(f"{len(ok)} / {len(self.probe_results)}")
            if ok:
                best = max(ok, key=lambda x: x.speed_bps)
                self.node_summary_best.set(f"{best.name} · {best.speed_text}")
        except Exception:
            pass

    def _apply_ranking(self, ranked: list[ProbeResult], total: int):
        self.probe_results = {r.name: r for r in ranked}
        self.last_total = total or 0
        try:
            self.node_list.set_ranked(ranked)
            ok = [r for r in ranked if r.ok]
            self.node_summary_count.set(f"{len(ok)} / {len(ranked)}")
            if ok:
                self.node_summary_best.set(f"{ok[0].name} · {ok[0].speed_text}")
            else:
                self.node_summary_best.set("无可用节点")
            self.node_summary_size.set(fmt_bytes(total) if total else "—")
        except Exception:
            pass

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

    def _on_speedtest(self):
        if self.phase != "idle":
            return
        raw = self.url_var.get().strip()
        if release.parse_release_url(raw) is not None:
            self.toast.show("请先从 Release 文件列表中选择一个文件，再测速", kind="warn", duration=2600)
            return
        url, kind, _ecode = resolve_input(raw)
        if not url:
            self.toast.show("请先在「下载」页填写有效的下载链接", kind="warn", duration=2600)
            self._show_page("download", animate=self.current_page != "download")
            self.url_box.entry.focus_set()
            return
        if kind != "http":
            self.toast.show(f"该链接由 {kind_label(kind)} 处理，不走镜像测速", kind="warn", duration=3000)
            return
        if url != self.url_var.get().strip():
            self._set_url_text(url)
        self.engine_kind = "http"
        self._is_speedtest = True
        self.last_done_dest = ""
        self._reset_progress()
        self.log_panel.clear()
        self._prefill_mirror_rows(is_github=is_github_url(url))
        self.progress_card_visible = True
        self._sync_download_layout()
        self.phase = "probing"
        self.progress.set_phase("probing")
        self.file_var.set("仅测速模式 · 不下载文件")
        self.percent_var.set("--")
        self._set_status("正在并发测速…", ACCENT)
        self._log(f"仅测速：{url}")
        self._update_buttons()
        threading.Thread(target=self._speedtest_worker, args=(url,), daemon=True).start()

    def _on_rescan(self):
        if self.phase != "idle":
            return
        if not self.url_var.get().strip():
            self.toast.show("请先在「下载」页输入下载链接，再重新测速", kind="warn", duration=2600)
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
            results = probe_mirrors(url, cfgs, probe_bytes=PROBE_BYTES, timeout=PROBE_TIMEOUT,
                                    on_result=lambda r: self.events.put(("probe_row", r)))
            ranked = rank_results(results)
            total = pick_total(results)
            self.events.put(("speedtest_done", ranked, total))
        except Exception as e:  # noqa: BLE001
            self.events.put(("speedtest_done", [], 0))
            self.events.put(("ui_log", f"测速异常：{e}"))

    # ------------------------------------------------------------------ 会话线程
    def _session_worker(self, url: str, save_dir: str, sha: str, auto: bool, t_val: int, c_val: float,
                        kind: str = "http"):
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
            results = probe_mirrors(url, cfgs, probe_bytes=PROBE_BYTES, timeout=PROBE_TIMEOUT,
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
            from .engine import DownloadEngine

            engine = DownloadEngine(url, dest, ok, total, plan["chunk_size"], plan["threads"], sha or None)
            self.engine = engine
            status = engine.run()
            self.events.put(("session_end", status, engine.error or "", dest))
        except Exception as e:  # noqa: BLE001
            self.events.put(("session_end", "error", f"发生未预期错误：{e}", ""))

    def _run_generic_engine(self, url: str, kind: str, save_dir: str, sha: str, auto: bool, t_val: int):
        try:
            if auto:
                threads = hardware.recommend_plan(None)["threads"]
            else:
                threads = t_val if t_val and t_val > 0 else hardware.recommend_plan(None)["threads"]
            threads = max(4, min(32, int(threads)))
            dest = os.path.join(save_dir, suggest_name(url, kind))
            eng = create_engine(kind, url, save_dir, dest, threads=threads, sha256=sha or None)
            if eng is None:
                self.events.put(("session_end", "error", f"不支持的链接类型：{kind}", dest))
                return
            self.engine = eng
            if kind == "ytdlp":
                reason = "yt-dlp 视频 / 流媒体引擎 · 32 分片并发（HLS / DASH 自动并行下载）"
            else:
                reason = f"{kind_label(kind)} · 最多 {threads} 连接并发" + ("（按硬件自动适配）" if auto else "（手动线程数）")
            self.events.put(("engine_plan", {"reason": reason, "kind": kind}, dest))
            status = eng.run()
            final_dest = eng.stats().get("dest") or dest
            self.events.put(("session_end", status, eng.error or "", final_dest))
        except Exception as e:  # noqa: BLE001
            self.events.put(("session_end", "error", f"发生未预期错误：{e}", ""))

    # ------------------------------------------------------------------ 暂停 / 继续 / 取消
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
            self._set_status("下载中", ACCENT)
        self._update_buttons()

    def _on_cancel(self):
        if self.engine is not None and self.phase in ("downloading", "paused"):
            self.engine.cancel()
            self._set_status("正在取消…", YELLOW)
            self.pause_btn.set_enabled(False)
            self.cancel_btn.set_enabled(False)

    # ================================================================== 事件轮询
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
        except Exception:
            pass
        finally:
            if not self._closed:
                self.root.after(90, self._poll)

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
            self._is_speedtest = False
            self.progress.set_phase("idle")
            self.progress.set_target(0, animate=False)
            self.percent_var.set("--")
            self.percent_label.configure(fg=ACCENT)
            self.file_var.set("仅测速完成 · 未下载文件")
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
            self._set_status(f"下载中 · {os.path.basename(dest)}", ACCENT)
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
            self._set_status(f"下载中 · {os.path.basename(dest)}", ACCENT)
            self.phase = "downloading"
            self.progress.set_phase("downloading")
            self._update_buttons()
        elif kind == "session_end":
            self._on_session_end(ev[1], ev[2], ev[3])
        elif kind == "release_done":
            self._on_release_done(ev[1], ev[2], ev[3])
        elif kind == "ui_log":
            self._log(ev[1])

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
        self.stat_mirror.set(short_text(st["mirror"] or "—", 18))
        if self.phase == "downloading" and self.engine_kind != "http":
            if total > 0:
                if self.progress.phase != "downloading":
                    self.progress.set_phase("downloading")
                    self.percent_label.configure(fg=ACCENT)
                self.percent_var.set(f"{self.progress.value:.1f}%")
            else:
                if self.progress.phase != "probing":
                    self.progress.set_phase("probing")
                self.percent_var.set("--")
        elif self.phase in ("downloading", "verifying", "paused"):
            if total > 0:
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
            self.progress.set_phase("paused")
            self.percent_label.configure(fg=YELLOW)

    def _on_session_end(self, status: str, msg: str, dest: str):
        if status == "done":
            self.phase = "idle"
            self._is_speedtest = False
            self.last_done_dest = dest
            self._update_buttons()
            self._set_status("下载完成", GREEN)
            self.progress.set_phase("done")
            self.progress.set_target(100, animate=True)
            self.percent_var.set("100.0%")
            self.percent_label.configure(fg=GREEN)
            self.stat_eta.set("00:00")
            st = self.engine.stats() if self.engine else {}
            if self.engine is not None:
                for line in self.engine.drain_logs():
                    self._append_log(line)
            if st:
                self.stat_speed.set(fmt_speed(st.get("peak", 0)))
            self._log(
                f"下载完成：{dest} · 峰值速度 {fmt_speed(st.get('peak', 0)) if st else '—'} · "
                f"SHA-256：{st.get('sha256_actual') or '未校验'}"
            )
            self._append_log(f"===== 任务完成：{dest} =====")
            self.engine = None
            self._update_buttons()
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
            try:
                self.root.after(260, self.dl_scroll.scroll_to_bottom)
            except Exception:
                pass

    def _open_folder(self, dest: str):
        try:
            folder = os.path.dirname(os.path.abspath(dest))
            if sys.platform == "win32":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass

    def _on_open_folder(self):
        if self.last_done_dest:
            self._open_folder(self.last_done_dest)

    # ------------------------------------------------------------------ 日志
    def _log(self, msg: str):
        import time as _t
        ts = _t.strftime("%H:%M:%S")
        self._append_log(f"[{ts}] {msg}")

    def _append_log(self, line: str):
        try:
            self.log_panel.append(line)
        except Exception:
            pass


def pick_dest(save_dir: str, filename: str) -> str:
    """避免覆盖已有文件：若目标已存在且没有断点续传状态，则自动追加 (1)(2)…"""
    dest = os.path.join(save_dir, filename)
    if not os.path.exists(dest) or os.path.exists(dest + ".ghmdl.json"):
        return dest
    stem, ext = os.path.splitext(filename)
    i = 1
    while os.path.exists(os.path.join(save_dir, f"{stem} ({i}){ext}")):
        i += 1
    return os.path.join(save_dir, f"{stem} ({i}){ext}")
