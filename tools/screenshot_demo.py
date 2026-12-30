#!/usr/bin/env python3
"""生成 v1.0.2 界面演示截图 docs/screenshot*.png（本地开发用，非运行时依赖）。

用法：在带图形界面的 Python（含 tkinter 与 pillow）中运行 `python tools/screenshot_demo.py`。
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tkinter as tk  # noqa: E402

from ghmdl import release  # noqa: E402
from ghmdl.gui import ACCENT, App, enable_dpi_awareness  # noqa: E402
from ghmdl.mirrors import ProbeResult, rank_results  # noqa: E402

TOTAL = 1453978746


def grab(root: tk.Tk, out: str):
    root.update_idletasks()
    root.update()
    time.sleep(0.35)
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
    docs = os.path.join(ROOT, "docs")
    os.makedirs(docs, exist_ok=True)

    # 1) 空闲下载页
    grab(root, os.path.join(docs, "screenshot_idle.png"))

    # 2) Release 资产列表
    demo_rel = release.ReleaseInfo(
        owner="74752iii22", repo="gh-mirror-dl", tag="v1.0.2", title="v1.0.2", source="demo",
        assets=[
            release.Asset("GHMirrorDL.exe", 38600000, "https://github.com/74752iii22/gh-mirror-dl/releases/download/v1.0.2/GHMirrorDL.exe", "v1.0.2"),
            release.Asset("SHA256SUMS.txt", 82, "https://github.com/74752iii22/gh-mirror-dl/releases/download/v1.0.2/SHA256SUMS.txt", "v1.0.2"),
            release.Asset("GHMirrorDL-linux.tar.gz", 41230000, "https://x", "v1.0.2"),
        ],
    )
    app._release_explicit = False
    app.release_seq += 1
    app._on_release_done(app.release_seq, demo_rel, "")
    root.update()
    grab(root, os.path.join(docs, "screenshot_release.png"))

    # 3) 下载中（模拟数据）
    app.phase = "downloading"
    app.engine_kind = "http"
    app.progress_card_visible = True
    app._sync_download_layout()
    app.file_var.set("ApkStart-0.6.7-Setup.exe · 1.35 GB")
    app._set_status("下载中", ACCENT)
    app.percent_var.set("61.2%")
    app.progress.set_phase("downloading")
    app.progress.value = 61.2
    app.progress._target = 61.2
    app.progress._draw()
    app.stat_speed.set("28.64 MB/s")
    app.stat_done.set("826.40 MB / 1.35 GB")
    app.stat_eta.set("00:19")
    app.stat_active.set("138 / 144")
    app.stat_mirror.set("多节点聚合 ×5")
    for line in [
        "新任务：https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe",
        "并发探测 13 个候选节点（512 KB 测速 + 内容合法性校验）…",
        "节点可用：gh.monlor.com · 6.32 MB/s · 延迟 142 ms · 支持分块",
        "智能选择结果：gh.monlor.com（6.32 MB/s）",
        "极速分块模式：352 块 × 4.00 MB，144 线程，5 个节点并发聚合（按实时速度动态调度）",
    ]:
        app._append_log(line)
    app._update_buttons()
    root.update()
    grab(root, os.path.join(docs, "screenshot_download.png"))

    # 4) 节点页
    samples = [
        ProbeResult(name="gh.monlor.com", template="", ok=True, ranged=True, latency_ms=142, speed_bps=6.32 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="gh-proxy.com", template="", ok=True, ranged=True, latency_ms=205, speed_bps=4.51 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="gh-proxy.org", template="", ok=True, ranged=True, latency_ms=188, speed_bps=3.80 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="ghproxy.net", template="", ok=True, ranged=True, latency_ms=310, speed_bps=1.20 * 1024 * 1024, total=TOTAL),
        ProbeResult(name="GitHub 直连", template="", ok=True, ranged=True, latency_ms=960, speed_bps=320 * 1024, total=TOTAL),
        ProbeResult(name="ghproxy.cfd", template="", ok=False, error="返回了网页错误页"),
        ProbeResult(name="ghfast.top", template="", ok=False, error="连接超时"),
    ]
    app._apply_ranking(rank_results(samples), TOTAL)
    app._show_page("nodes", animate=False)
    app.node_list._anim = 1.0
    app.node_list._draw()
    root.update()
    grab(root, os.path.join(docs, "screenshot_nodes.png"))

    # 5) 设置页（展开镜像源）
    app._show_page("settings", animate=False)
    root.update()
    app._toggle_mirror_panel()
    root.update()
    app.settings_scroll.scroll_to_bottom()
    root.update()
    grab(root, os.path.join(docs, "screenshot_settings.png"))

    # 6) 完成 Toast
    app._show_page("download", animate=False)
    root.update()
    app.toast.show("下载完成 · GHMirrorDL.exe", kind="success", action_text="打开文件夹",
                   action_cb=lambda: None, duration=5000)
    root.update()
    time.sleep(0.3)
    root.update()
    grab(root, os.path.join(docs, "screenshot_toast.png"))

    root.destroy()
    print("ALL SCREENSHOTS DONE")


if __name__ == "__main__":
    main()
