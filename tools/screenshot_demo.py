#!/usr/bin/env python3
"""生成界面演示截图 docs/screenshot.png（本地开发用，非运行时依赖）。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tkinter as tk  # noqa: E402

from ghmdl import gui  # noqa: E402
from ghmdl.gui import App, enable_dpi_awareness  # noqa: E402
from ghmdl.mirrors import ProbeResult  # noqa: E402


def main():
    enable_dpi_awareness()
    root = tk.Tk()
    app = App(root)
    app.url_var.set("https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe")
    app.dir_var.set(r"E:\Downloads")
    root.update()

    total = 1453978746
    samples = [
        ProbeResult(name="gh.monlor.com", template="", ok=True, ranged=True, latency_ms=182, speed_bps=5.4 * 1024 * 1024, total=total),
        ProbeResult(name="GitHub 直连", template="", ok=True, ranged=True, latency_ms=1460, speed_bps=32 * 1024, total=total),
        ProbeResult(name="ghproxy.cfd", template="", ok=True, ranged=True, latency_ms=420, speed_bps=1.2 * 1024 * 1024, total=total),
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
    app._apply_ranking(ranked, total)
    app.best_label.configure(text="最快节点：gh.monlor.com · 5.40 MB/s")
    app.phase = "downloading"
    app._update_buttons()
    app._set_status("正在下载 · ApkStart-0.6.7-Setup.exe", gui.ACCENT)
    app.pbar.configure(value=612)
    app.percent_var.set("61.2%")
    app.stat_done.set("已下载 830.11 MB / 1.35 GB")
    app.stat_speed.set("速度 7.86 MB/s")
    app.stat_eta.set("剩余 01:09")
    app.stat_active.set("活动线程 72/72")
    app.stat_mirror.set("节点 gh.monlor.com")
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
    root.update_idletasks()
    root.update()
    time.sleep(0.5)
    root.update()

    out = os.path.join(ROOT, "docs", "screenshot.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        from PIL import ImageGrab

        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        img.save(out)
        print("screenshot saved:", out, img.size)
    except Exception as e:  # noqa: BLE001
        print("screenshot failed:", e)
    root.destroy()


if __name__ == "__main__":
    main()
