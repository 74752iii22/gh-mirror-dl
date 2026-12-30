#!/usr/bin/env python3
"""GHMirrorDL 入口：默认启动图形界面，也支持命令行模式（--cli）。"""
from __future__ import annotations

import argparse
import os
import sys
import time

from ghmdl import APP_NAME, __version__


def _enable_windows_console_utf8():
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def run_cli(argv: list[str]) -> int:
    _enable_windows_console_utf8()
    from ghmdl import config as cfgmod, hardware
    from ghmdl.engine import DownloadEngine
    from ghmdl.mirrors import filename_from_url, normalize_url, pick_total, probe_mirrors, rank_results
    from ghmdl.engines import create_engine, kind_label, resolve_input, suggest_name

    ap = argparse.ArgumentParser(prog="ghmdl --cli", description="GHMirrorDL 命令行模式：镜像多线程 + 多协议下载")
    ap.add_argument("url", help="下载链接（GitHub / 直链 / FTP / 磁力 / 种子 / m3u8 / 视频站点）")
    ap.add_argument("-o", "--out-dir", default=".", help="保存目录（默认当前目录）")
    ap.add_argument("-t", "--threads", type=int, default=0, help="线程数（默认按硬件自动适配）")
    ap.add_argument("--chunk", type=float, default=0.0, help="分块大小 MB（默认自动）")
    ap.add_argument("--sha256", default="", help="期望的 SHA-256（可选）")
    ap.add_argument("--probe-only", action="store_true", help="只测速不下载")
    args = ap.parse_args(argv)

    url, kind, _ecode = resolve_input(args.url)
    if not url:
        print("链接无效：", args.url)
        return 2
    if kind == "ed2k":
        print("ed2k 链接需要 eMule / aMule 内核，本软件暂不支持")
        return 2
    cfg = cfgmod.load_config()
    print(f"{APP_NAME} v{__version__} · CLI 模式")
    print(f"链接：{url}")
    print(f"下载方式：{kind_label(kind)}")
    print(f"硬件：{hardware.system_label()}")
    if kind != "http":
        os.makedirs(args.out_dir, exist_ok=True)
        dest = os.path.join(args.out_dir, suggest_name(url, kind))
        plan = hardware.recommend_plan(None, threads=args.threads if args.threads > 0 else None)
        threads = max(4, min(32, int(plan["threads"])))
        eng = create_engine(kind, url, args.out_dir, dest, threads=threads, sha256=args.sha256 or None)
        if eng is None:
            print("不支持的链接类型")
            return 2
        result = {"status": "error"}

        def runner_g():
            result["status"] = eng.run()

        import threading as _th
        th = _th.Thread(target=runner_g, daemon=True)
        th.start()
        last_line = 0.0
        try:
            while th.is_alive():
                for line in eng.drain_logs():
                    print(line, flush=True)
                now = time.time()
                if now - last_line >= 0.5:
                    st = eng.stats()
                    tot = st["total"]
                    cur = st["done"]
                    pct = (cur / tot * 100) if tot else 0
                    print(f"\r进度 {pct:5.1f}% · {cur / 1048576:8.2f}/{(tot / 1048576) if tot else 0:.2f} MiB · "
                          f"{st['speed'] / 1048576:6.2f} MiB/s · 活动连接 {st['active']}/{st['threads']}   ",
                          end="", flush=True)
                    last_line = now
                time.sleep(0.1)
            th.join()
            for line in eng.drain_logs():
                print(line, flush=True)
            print()
        except KeyboardInterrupt:
            print("\n正在取消…")
            eng.cancel()
            th.join(timeout=8)
        st = eng.stats()
        if result["status"] == "done":
            print(f"下载完成：{st.get('dest') or dest}")
            print(f"峰值速度：{st['peak'] / 1048576:.2f} MiB/s" + (f" · SHA-256：{st['sha256_actual']}" if st["sha256_actual"] else ""))
            return 0
        print(f"下载未完成：{st.get('error') or result['status']}")
        return 1
    print("正在并发探测镜像节点…")
    t0 = time.time()
    from ghmdl.engines import filter_mirrors_for_url
    from ghmdl.mirrors import is_github_url
    cli_cfgs = filter_mirrors_for_url(url, cfg["mirrors"])
    if not is_github_url(url):
        cli_cfgs = [m for m in cli_cfgs if m.get("enabled", True)]
    results = probe_mirrors(url, cli_cfgs, probe_bytes=512 * 1024, timeout=6.0)
    ranked = rank_results(results)
    total = pick_total(results)
    print(f"\n{'节点':<22}{'状态':<10}{'延迟':>9}{'测速':>14}  分块")
    print("-" * 68)
    for r in ranked:
        if r.ok:
            print(f"{r.name:<24}{'可用':<10}{r.latency_ms:>7.0f}ms{r.speed_text:>14}  {'支持' if r.ranged else '不支持'}")
        else:
            print(f"{r.name:<24}{'失败':<10}{'—':>9}{'—':>14}  {r.error}")
    ok = [r for r in ranked if r.ok]
    if not ok:
        print("\n所有节点均不可用。")
        return 1
    print(f"\n最快节点：{ok[0].name}（{ok[0].speed_text}）  探测用时 {time.time() - t0:.1f}s")
    if total:
        print(f"文件大小：{total:,} 字节（{total / 1048576:.2f} MiB）")
    if args.probe_only:
        return 0

    plan = hardware.recommend_plan(total, threads=args.threads if args.threads > 0 else None,
                                   chunk_mb=args.chunk if args.chunk > 0 else None)
    print(f"下载计划：{plan['reason']}")
    os.makedirs(args.out_dir, exist_ok=True)
    filename = filename_from_url(url)
    dest = os.path.join(args.out_dir, filename)
    if os.path.exists(dest) and not os.path.exists(dest + ".ghmdl.json"):
        stem, ext = os.path.splitext(filename)
        i = 1
        while os.path.exists(os.path.join(args.out_dir, f"{stem} ({i}){ext}")):
            i += 1
        dest = os.path.join(args.out_dir, f"{stem} ({i}){ext}")
    print(f"保存到：{dest}\n")

    eng = DownloadEngine(url, dest, ok, total, plan["chunk_size"], plan["threads"], args.sha256 or None)
    result = {"status": "error"}

    def runner():
        result["status"] = eng.run()

    import threading
    th = threading.Thread(target=runner, daemon=True)
    th.start()
    last_line = 0.0
    try:
        while th.is_alive():
            for line in eng.drain_logs():
                print(line, flush=True)
            now = time.time()
            if now - last_line >= 0.5:
                st = eng.stats()
                cur = st["done"] + (st["inflight"] if st["ranged"] else 0)
                tot = st["total"]
                pct = (cur / tot * 100) if tot else 0
                print(f"\r进度 {pct:5.1f}% · {cur / 1048576:8.2f}/{tot / 1048576:.2f} MiB · "
                      f"{st['speed'] / 1048576:6.2f} MiB/s · 活动线程 {st['active']}/{st['threads']}   ",
                      end="", flush=True)
                last_line = now
            time.sleep(0.1)
        th.join()
        for line in eng.drain_logs():
            print(line, flush=True)
        print()
    except KeyboardInterrupt:
        print("\n正在取消…")
        eng.cancel()
        th.join(timeout=5)
    st = eng.stats()
    if result["status"] == "done":
        print(f"下载完成：{dest}")
        print(f"峰值速度：{st['peak'] / 1048576:.2f} MiB/s" + (f" · SHA-256：{st['sha256_actual']}" if st["sha256_actual"] else ""))
        return 0
    print(f"下载未完成：{st.get('error') or result['status']}")
    return 1


def run_smoke_test(outfile: str | None = None) -> int:
    """GUI 冒烟测试：构建完整界面、渲染并退出，结果写入文件（用于打包后验证）。"""
    import tkinter as tk

    from ghmdl.gui import App, enable_dpi_awareness

    enable_dpi_awareness()
    root = tk.Tk()
    app = App(root)
    root.update_idletasks()
    root.update()
    # 模拟若干测速行，检查表格与配色渲染
    from ghmdl.mirrors import ProbeResult

    samples = [
        ProbeResult(name="gh.monlor.com", template="", ok=True, ranged=True, latency_ms=182, speed_bps=5.4 * 1024 * 1024, total=1453978746),
        ProbeResult(name="ghproxy.cfd", template="", ok=True, ranged=True, latency_ms=440, speed_bps=820 * 1024, total=1453978746),
        ProbeResult(name="GitHub 直连", template="", ok=False, error="读取超时"),
    ]
    for s in samples:
        app._update_probe_row(s)
    root.update()
    # 合成一份 Release 数据，验证“Release 卡片 + 资产文件列表”渲染（离线，不联网）
    from ghmdl import release as _release

    demo_rel = _release.ReleaseInfo(
        owner="74752iii22", repo="gh-mirror-dl", tag="v1.0.2", title="v1.0.2", source="smoke",
        assets=[
            _release.Asset("GHMirrorDL.exe", 38600000, "https://github.com/74752iii22/gh-mirror-dl/releases/download/v1.0.2/GHMirrorDL.exe", "v1.0.2"),
            _release.Asset("SHA256SUMS.txt", 82, "https://github.com/74752iii22/gh-mirror-dl/releases/download/v1.0.2/SHA256SUMS.txt", "v1.0.2"),
        ],
    )
    app.release_seq += 1
    app._on_release_done(app.release_seq, demo_rel, "")
    root.update()
    assert len(app.asset_list.items) == 2, "Release 资产列表未正确渲染"
    # 遍历三个页面 / 通知条 / 可展开日志，确认全部可渲染
    app._show_page("nodes", animate=False)
    root.update()
    app._show_page("settings", animate=False)
    root.update()
    app._toggle_mirror_panel()
    root.update()
    app._show_page("download", animate=False)
    root.update()
    app.log_panel.toggle(expand=True)
    root.update()
    app.toast.show("冒烟测试", kind="success", duration=600)
    root.update()
    ok = True
    tip = root.title()
    root.destroy()
    msg = f"SMOKE OK window={tip}"
    if outfile:
        try:
            with open(outfile, "w", encoding="utf-8") as f:
                f.write(msg)
        except Exception:
            pass
    print(msg)
    return 0 if ok else 1


def run_selftest(url: str, outdir: str, outfile: str) -> int:
    """打包后自检：完整走一遍 测速→选最快节点→多线程下载，结果写入 outfile。"""
    from ghmdl import config as cfgmod, hardware
    from ghmdl.engine import DownloadEngine
    from ghmdl.mirrors import filename_from_url, normalize_url, pick_total, probe_mirrors, rank_results

    lines = []
    ok = False

    def log(line: str):
        lines.append(line)
        try:
            with open(outfile, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception:
            pass

    try:
        log("step1 start")
        u = normalize_url(url)
        log(f"step2 url={u}")
        cfg = cfgmod.load_config()
        log(f"step3 mirrors={len(cfg['mirrors'])}")
        res = probe_mirrors(u, cfg["mirrors"], timeout=6.0)
        log(f"step4 probe done n={len(res)}")
        ranked = rank_results(res)
        total = pick_total(res)
        good = [r for r in ranked if r.ok]
        log(f"nodes_ok={len(good)} best={good[0].name if good else '-'} total={total}")
        if good:
            plan = hardware.recommend_plan(total)
            log(f"plan={plan['reason']}")
            os.makedirs(outdir, exist_ok=True)
            dest = os.path.join(outdir, filename_from_url(u))
            log(f"step5 start download dest={dest}")
            eng = DownloadEngine(u, dest, good, total, plan["chunk_size"], plan["threads"])
            st = eng.run()
            size = os.path.getsize(dest) if os.path.exists(dest) else -1
            log(f"status={st} dest={dest} size={size} err={eng.stats()['error']}")
            ok = st == "done" and size == total
    except Exception as e:  # noqa: BLE001
        import traceback

        log("EXC " + repr(e) + "\n" + traceback.format_exc())
    lines.insert(0, "SELFTEST " + ("OK" if ok else "FAIL"))
    try:
        with open(outfile, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    except Exception:
        pass
    return 0 if ok else 1


def run_enginetest(outfile: str) -> int:
    """打包后引擎自检：确认内置 aria2c 与 yt-dlp 可执行并完成真实下载（全本地回环，不依赖外网）。"""
    import functools
    import http.server
    import socketserver
    import tempfile

    lines: list[str] = []
    ok = False

    def log(line: str):
        lines.append(line)
        try:
            with open(outfile, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception:
            pass

    try:
        from ghmdl import engines

        info = engines.probe_engines(force=True)
        log(f"aria2={info['aria2']['ok']} {info['aria2']['version']} path={info['aria2']['path']}")
        log(f"ytdlp={info['ytdlp']['ok']} {info['ytdlp']['version']} path={info['ytdlp']['path']}")
        if not (info["aria2"]["ok"] and info["ytdlp"]["ok"]):
            raise RuntimeError("内置引擎缺失或不可执行")

        root = tempfile.mkdtemp(prefix="ghmdl_engtest_")
        # 1) aria2：从本地 HTTP 服务下载一个二进制文件（同一引擎也用于 FTP/磁力/BT/Metalink）
        payload = os.urandom(384 * 1024)
        with open(os.path.join(root, "sample.bin"), "wb") as f:
            f.write(payload)
        seg1 = bytes(range(256)) * 300
        seg2 = bytes(reversed(range(256))) * 300
        with open(os.path.join(root, "seg0.ts"), "wb") as f:
            f.write(seg1)
        with open(os.path.join(root, "seg1.ts"), "wb") as f:
            f.write(seg2)
        with open(os.path.join(root, "stream.m3u8"), "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:0\n"
                    "#EXTINF:2.0,\nseg0.ts\n#EXTINF:2.0,\nseg1.ts\n#EXT-X-ENDLIST\n")

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=root))
        port = httpd.server_address[1]
        import threading
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            out_a = os.path.join(root, "out_aria2")
            os.makedirs(out_a, exist_ok=True)
            eng_a = engines.Aria2Engine(f"http://127.0.0.1:{port}/sample.bin", out_a,
                                        os.path.join(out_a, "sample.bin"), threads=4, mirror_label="aria2")
            st_a = eng_a.run()
            got_a = open(eng_a.stats().get("dest") or "", "rb").read() if st_a == "done" else b""
            log(f"aria2_test status={st_a} size={len(got_a)} err={eng_a.error}")
            ok_a = st_a == "done" and got_a == payload

            out_y = os.path.join(root, "out_ytdlp")
            os.makedirs(out_y, exist_ok=True)
            eng_y = engines.YtDlpEngine(f"http://127.0.0.1:{port}/stream.m3u8", out_y,
                                        os.path.join(out_y, "video.mp4"))
            st_y = eng_y.run()
            dest_y = eng_y.stats().get("dest") or ""
            got_y = open(dest_y, "rb").read() if st_y == "done" and os.path.isfile(dest_y) else b""
            log(f"ytdlp_test status={st_y} size={len(got_y)} err={eng_y.error}")
            ok_y = st_y == "done" and got_y == seg1 + seg2
            ok = ok_a and ok_y
        finally:
            try:
                httpd.shutdown()
            except Exception:
                pass
        import shutil
        shutil.rmtree(root, ignore_errors=True)
    except Exception as e:  # noqa: BLE001
        import traceback
        log("EXC " + repr(e) + "\n" + traceback.format_exc())
    lines.insert(0, "ENGINETEST " + ("OK" if ok else "FAIL"))
    try:
        with open(outfile, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    except Exception:
        pass
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--version" in argv:
        print(f"{APP_NAME} v{__version__}")
        return 0
    if argv and argv[0] == "--cli":
        return run_cli(argv[1:])
    if argv and argv[0] == "--smoke-test":
        return run_smoke_test(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "--selftest":
        return run_selftest(argv[1], argv[2], argv[3])
    if argv and argv[0] == "--enginetest":
        return run_enginetest(argv[1] if len(argv) > 1 else "enginetest.txt")
    from ghmdl.gui import run_gui

    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
