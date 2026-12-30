"""离线单测：不联网验证 URL 处理、排序、硬件/分块策略等核心纯函数。
运行：python tests/test_offline.py
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ghmdl import hardware  # noqa: E402
from ghmdl.mirrors import (  # noqa: E402
    ProbeResult, build_mirror_url, filename_from_url, normalize_url, pick_total, rank_results,
)


def test_url():
    assert normalize_url("github.com/a/b/releases/download/v1/x.zip") == "https://github.com/a/b/releases/download/v1/x.zip"
    assert normalize_url(' "https://example.com/x.bin" ') == "https://example.com/x.bin"
    assert normalize_url("ftp://x") == ""
    assert normalize_url("") == ""
    assert filename_from_url("https://github.com/a/b/releases/download/v1/My%20File.zip?x=1") == "My File.zip"
    assert filename_from_url("https://github.com/") == "download.bin"
    assert filename_from_url("https://x/a/b:c*d?.zip") == "b_c_d"
    assert build_mirror_url("https://gh.monlor.com/{url}", "https://github.com/x") == "https://gh.monlor.com/https://github.com/x"
    assert build_mirror_url("{url}", "https://github.com/x") == "https://github.com/x"


def test_rank_and_total():
    rs = [
        ProbeResult(name="slow", template="", ok=True, ranged=True, speed_bps=100),
        ProbeResult(name="fast", template="", ok=True, ranged=True, speed_bps=900),
        ProbeResult(name="single", template="", ok=True, ranged=False, speed_bps=9999),
        ProbeResult(name="bad", template="", ok=False, error="x"),
        ProbeResult(name="t1", template="", ok=True, ranged=True, speed_bps=50, total=1000),
        ProbeResult(name="t2", template="", ok=True, ranged=True, speed_bps=50, total=1000),
        ProbeResult(name="t3", template="", ok=True, ranged=True, speed_bps=50, total=999),
    ]
    ranked = rank_results(rs)
    names = [r.name for r in ranked]
    assert names[:3] == ["fast", "slow", "t1"] or names[:2] == ["fast", "slow"]
    assert names[-1] == "bad"
    assert names.index("single") > names.index("slow")  # 单流排在分块之后
    assert pick_total(rs) == 1000


def test_plan():
    p = hardware.recommend_plan(1453978746)
    assert p["threads"] > 16 and p["chunk_size"] in (1 << 20, 2 << 20, 4 << 20, 8 << 20)
    small = hardware.recommend_plan(2000)
    assert small["threads"] == 1 and small["chunk_size"] == 2000
    manual = hardware.recommend_plan(100 << 20, threads=32, chunk_mb=1.5)
    assert manual["threads"] == 32 and manual["chunk_size"] == int(1.5 * 1024 * 1024)
    unknown = hardware.recommend_plan(None)
    assert unknown["chunk_size"] == 2 * 1024 * 1024


if __name__ == "__main__":
    test_url()
    test_rank_and_total()
    test_plan()
    print("ALL OFFLINE TESTS PASSED")
