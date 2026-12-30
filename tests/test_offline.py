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
from ghmdl import engines  # noqa: E402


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
    assert p["threads"] > 16 and p["chunk_size"] in (1 << 20, 2 << 20, 3 << 20, 4 << 20, 8 << 20)
    small = hardware.recommend_plan(2000)
    assert small["threads"] == 1 and small["chunk_size"] == 2000
    manual = hardware.recommend_plan(100 << 20, threads=32, chunk_mb=1.5)
    assert manual["threads"] == 32 and manual["chunk_size"] == int(1.5 * 1024 * 1024)
    unknown = hardware.recommend_plan(None)
    assert unknown["chunk_size"] == 2 * 1024 * 1024


def test_engines_detect():
    import base64

    # 迅雷专链解码
    th = "thunder://" + base64.b64encode(b"AAhttps://example.com/a.zipZZ").decode()
    assert engines.decode_thunder(th) == "https://example.com/a.zip"
    assert engines.resolve_input(th)[:2] == ("https://example.com/a.zip", "http")
    assert engines.decode_thunder("thunder://@@@") == ""
    assert engines.resolve_input("thunder://@@@")[2] == "thunder"
    # 各类链接识别
    assert engines.resolve_input("magnet:?xt=urn:btih:" + "a" * 40)[1] == "magnet"
    assert engines.resolve_input("magnet:?bad")[0] == ""
    assert engines.resolve_input("ftp://user:pass@example.com/a.bin")[1] == "ftp"
    assert engines.resolve_input("sftp://example.com/a.bin")[1] == "ftp"
    assert engines.resolve_input("https://github.com/a/b/releases/download/v1/x.zip")[1] == "http"
    assert engines.resolve_input("https://example.com/a.torrent")[1] == "torrent"
    assert engines.resolve_input("https://example.com/a.meta4")[1] == "metalink"
    assert engines.resolve_input("https://www.bilibili.com/video/BV1xx411c7mD")[1] == "ytdlp"
    assert engines.resolve_input("https://example.com/live/index.m3u8?t=1")[1] == "ytdlp"
    assert engines.resolve_input("ed2k://|file|a|1|abc|/")[1] == "ed2k"
    assert engines.resolve_input("   ")[0] == ""
    assert engines.resolve_input("http://")[0] == ""
    assert engines.resolve_input("ftp://")[2] == "ftp"
    # 镜像过滤：GitHub 用全部节点，其他直链仅用 {url} 直连模板
    cfgs = [
        {"name": "直连", "template": "{url}", "enabled": True},
        {"name": "镜像A", "template": "https://m.example/{url}", "enabled": True},
    ]
    assert len(engines.filter_mirrors_for_url("https://github.com/a/b/x.zip", cfgs)) == 2
    assert [m["name"] for m in engines.filter_mirrors_for_url("https://example.com/x.bin", cfgs)] == ["直连"]
    # 占位名
    assert engines.suggest_name("magnet:?xt=urn:btih:ABCDEF0123456789", "magnet").startswith("magnet-abcdef01")
    assert engines.kind_label("ytdlp").startswith("yt-dlp")
    assert engines.kind_label("magnet").startswith("aria2")


if __name__ == "__main__":
    test_url()
    test_rank_and_total()
    test_plan()
    test_engines_detect()
    print("ALL OFFLINE TESTS PASSED")
