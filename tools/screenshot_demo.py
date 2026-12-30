#!/usr/bin/env python3
"""生成界面演示截图 docs/screenshot*.png（本地开发用，非运行时依赖）。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tkinter as tk  # noqa: E402

from ghmdl.gui import ACCENT, App, enable_dpi_awareness  # noqa: E402
from ghmdl.mirrors import ProbeResult  # noqa: E402

URL = "https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe"
TOTAL = 1453978746


def grab(root: tk.Tk, out: str):
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()
    root.update_idletasks()
    root.update()
    time.sleep(0.45)
    root.update()
    try:
        from PIL import ImageGrab

        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        img.save(out)
        print("screenshot saved:", out, img.size)
    except Exception as e:  # noqa: BLE001
        print("screenshot failed:", e)


def main():
    enable_dpi_awareness()
    root = tk.Tk()
    app = App(root)
    root.update()
    app.url_var.set(URL)
    app.dir_var.set(r"E:\Downloads")
    root.update()
    docs = os.path.join(ROOT, "docs")
    os.makedirs(docs, exist_ok=True)
    grab(root, os.path.join(docs, "screenshot_idle.png"))

    samples = [
        ProbeResult(name="gh.monlor.com", template="", ok=True, ranged=True, latency_ms=182, speed_bps=5.4 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="GitHub 直连", template="", ok=True, ranged=True, latency_ms=1460, speed_bps=32 * 1024, total=TOTAL),
        ProbeResult(name="ghproxy.cfd", template="", ok=True, ranged=True, latency_ms=420, speed_bps=1.2 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="gh-proxy.com", template="", ok=False, error="连接超时"),
        ProbeResult(name="gh-proxy.org", template="", ok=False, error="未收到任何数据"),
        ProbeResult(name="ghproxy.net", template="", ok=False, error="连接超时"),
        ProbeResult(name="ghfast.top", template="", ok=False, error="域名解析失败"),
        ProbeResult(name="gh.llkk.cc", template="", ok=False, error="连接超时"),
        ProbeResult(name="mirror.ghproxy.com", template="", ok=False, error="连接超时"),
        ProbeResult(name="ghproxy.cn", template="", ok=False, error="HTTP 403"),
    ]
    for s in samples:
        app._update_probe_row(s)
    ranked = sorted([s for s in samples if s.ok], key=lambda x: x.speed_bps, reverse=True) + [s for s in samples if not s.ok]
    app._apply_ranking(ranked, TOTAL)
    root.update()

    # 让节点列表动画直接落到终点，便于截图
    nl = app.node_list
    for it in nl.items:
        nl._bars[it["name"]] = (min(1.0, it["speed_bps"] / nl.max_speed) if it["state"] == "ok" else 0.0)
    nl._flash.clear()
    nl.redraw()

    # ---- 下载页：模拟正在下载 61.2% ----
    app.phase = "downloading"
    app._update_buttons()
    app.file_var.set("ApkStart-0.6.7-Setup.exe · 1.35 GB")
    app._set_status("正在下载 · ApkStart-0.6.7-Setup.exe", ACCENT)
    app.progress.set_phase("downloading")
    app.progress.value = 61.2
    app.progress._target = 61.2
    app.progress._shimmer = 0.42
    app.progress.redraw()
    app.percent_var.set("61.2%")
    app.stat_speed.set("7.86 MB/s")
    app.stat_done.set("830.11 MB / 1.35 GB")
    app.stat_eta.set("01:09")
    app.stat_active.set("72 / 72")
    app.stat_mirror.set("gh.monlor.com")
    for line in [
        "[23:10:02] 新任务：https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe",
        "[23:10:02] 并发探测 10 个候选节点（512 KB 测速 + 内容合法性校验）…",
        "[23:10:09] 节点可用：gh.monlor.com · 5.40 MB/s · 延迟 182 ms · 支持分块",
        "[23:10:09] 节点可用：ghproxy.cfd · 1.20 MB/s · 延迟 420 ms · 支持分块",
        "[23:10:09] 节点不可用：gh-proxy.com(连接超时)、ghproxy.net(连接超时)、ghfast.top(域名解析失败)…",
        "[23:10:09] 智能选择结果：gh.monlor.com（5.40 MB/s）",
        "[23:10:09] 文件大小：1.35 GB（1,453,978,746 字节）",
        "[23:10:09] 下载计划：CPU 12 线程 / 内存 31.8 GB → 自动 72 线程，分块 4.00 MB",
        "[23:10:09] 保存到：E:\\Downloads\\ApkStart-0.6.7-Setup.exe",
        "[23:10:09] 分块模式：347 块 × 4.00 MB，72 线程，首选节点 gh.monlor.com（5.40 MB/s）",
        "[23:11:10] 正在下载… 61.2% · 7.86 MB/s · 活动线程 72/72",
    ]:
        app._append_log(line)
    # 展开日志并直接定位到终态
    app.log_panel.toggle(expand=True)
    for _ in range(50):
        root.update()
        time.sleep(0.01)
    app.log_panel.expanded = True
    app.log_panel._frac = 1.0
    app.log_panel.toggle_lbl.configure(text="收起")
    app.log_panel._apply_height()
    root.update()
    time.sleep(0.15)
    root.update()

    grab(root, os.path.join(docs, "screenshot.png"))

    # ---- 镜像节点页 ----
    app._show_page("nodes", animate=False)
    # 节点页截图时让「重新测速」处于可用状态（正式运行时下载中会禁用）
    app.phase = "idle"
    app._update_buttons()
    root.update()
    time.sleep(0.15)
    grab(root, os.path.join(docs, "screenshot_nodes.png"))

    # ---- 设置页 ----
    app._show_page("settings", animate=False)
    root.update()
    time.sleep(0.15)
    grab(root, os.path.join(docs, "screenshot_settings.png"))

    root.destroy()


if __name__ == "__main__":
    main()
