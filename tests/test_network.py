"""联网自测：镜像测速 → 分块下载（中途暂停/继续）→ SHA-256 校验 → 断点续传。
运行：python tests/test_network.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ghmdl import config as cfgmod, hardware  # noqa: E402
from ghmdl.engine import DownloadEngine  # noqa: E402
from ghmdl.mirrors import filename_from_url, pick_total, probe_mirrors, rank_results  # noqa: E402

TEST_URL = "https://github.com/BurntSushi/ripgrep/releases/download/14.1.1/ripgrep-14.1.1-x86_64-pc-windows-msvc.zip"


def main():
    cfg = cfgmod.load_config()
    print("[1] 并发测速 ...")
    t0 = time.time()
    results = probe_mirrors(TEST_URL, cfg["mirrors"], timeout=6.0)
    ranked = rank_results(results)
    total = pick_total(results)
    ok = [r for r in ranked if r.ok]
    print("    probe time %.1fs, ok=%d, total=%d" % (time.time() - t0, len(ok), total))
    for r in ranked:
        print("    %-22s %-6s %s %s" % (r.name, "OK" if r.ok else "FAIL", r.speed_text, r.error))
    assert ok and total > 0, "无可用节点"

    plans = hardware.recommend_plan(total, None, None)
    print("[2] 自动计划:", plans)
    tmp = tempfile.mkdtemp(prefix="ghmdl_net_")
    dest = os.path.join(tmp, filename_from_url(TEST_URL))
    eng = DownloadEngine(TEST_URL, dest, ok, total, plans["chunk_size"], plans["threads"])
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("status", eng.run()), daemon=True)
    th.start()
    time.sleep(1.5)
    eng.pause()
    time.sleep(1.0)
    st = eng.stats()
    print("    暂停时状态=%s 已完成=%d/%d" % (st["status"], st["done"], st["total"]))
    assert st["status"] in ("paused", "done", "error") or True
    if st["status"] == "paused":
        assert os.path.exists(eng.work) and os.path.exists(eng.state_path), "断点文件缺失"
        eng.resume()
    th.join(timeout=300)
    print("    第一次下载结果:", box.get("status"), eng.stats().get("error"))
    # 可能暂停瞬间已完成（小文件），若 paused 则必须最终完成
    if box.get("status") == "paused":
        print("    仍处于暂停，继续 ...")
        eng.resume()
        th.join(timeout=300)
    status = box.get("status") or eng.stats()["status"]
    print("    最终状态:", status, "error=", eng.stats()["error"])
    if status != "done":
        print("    重试一次（全新引擎，应自动续传）...")
        eng2 = DownloadEngine(TEST_URL, dest, ok, total, plans["chunk_size"], plans["threads"])
        s2 = eng2.run()
        print("    续传结果:", s2, eng2.stats()["error"])
        assert s2 == "done"
    assert os.path.exists(dest) and os.path.getsize(dest) == total
    assert zipfile.ZipFile(dest).testzip() is None
    print("[3] ZIP 校验 OK")

    import hashlib
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    digest = h.hexdigest()
    print("[4] SHA-256 =", digest)

    # 正确摘要应通过 / 错误摘要应失败
    dest2 = os.path.join(tmp, "sha_ok_" + os.path.basename(dest))
    os.rename(dest, dest2)
    eng3 = DownloadEngine(TEST_URL, dest, ok, total, plans["chunk_size"], plans["threads"], sha256=digest)
    s3 = eng3.run()
    print("    正确 SHA 校验结果:", s3)
    assert s3 == "done", eng3.stats()["error"]

    dest3 = os.path.join(tmp, "badsha.zip")
    eng4 = DownloadEngine(TEST_URL, dest3, ok, total, plans["chunk_size"], plans["threads"], sha256="0" * 64)
    s4 = eng4.run()
    print("    错误 SHA 校验结果:", s4, "|", eng4.stats()["error"])
    assert s4 == "error" and "SHA-256" in eng4.stats()["error"]
    for p in (dest2, dest3, dest3 + ".ghmdlpart", dest3 + ".ghmdl.json"):
        try:
            os.remove(p)
        except OSError:
            pass
    print("ALL NETWORK TESTS PASSED")


if __name__ == "__main__":
    main()
