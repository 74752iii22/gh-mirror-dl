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
from ghmdl import engines, release, dnd  # noqa: E402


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
    # v1.0.2 极速策略：大文件自动线程数显著提高（模拟 8 线程 CPU + 16GB 内存以上 → 96 线程）
    big = hardware.recommend_plan(1500 * 1024 * 1024, threads=None, chunk_mb=None)
    assert big["threads"] >= 16
    assert 256 * 1024 <= big["chunk_size"] <= 8 * 1024 * 1024
    tiny = hardware.recommend_plan(100, threads=None, chunk_mb=None)
    assert tiny["threads"] == 1 and tiny["chunk_size"] == 100


def test_release_parse():
    u = "https://github.com/74752iii22/gh-mirror-dl/releases/tag/v1.0.2"
    info = release.parse_release_url(u)
    assert info == {"owner": "74752iii22", "repo": "gh-mirror-dl", "tag": "v1.0.2"}
    assert release.parse_release_url("https://github.com/a/b/releases/latest") == {"owner": "a", "repo": "b", "tag": ""}
    assert release.parse_release_url("https://github.com/a/b/releases") == {"owner": "a", "repo": "b", "tag": ""}
    assert release.parse_release_url("https://github.com/a/b") == {"owner": "a", "repo": "b", "tag": ""}
    assert release.parse_release_url("github.com/a/b/releases/tag/v1") == {"owner": "a", "repo": "b", "tag": "v1"}
    # 直接文件链接不应被当成 Release 页面
    assert release.parse_release_url("https://github.com/a/b/releases/download/v1/x.zip") is None
    assert release.parse_release_url("https://example.com/a/b/releases/tag/v1") is None
    assert release.parse_release_url("magnet:?xt=urn:btih:" + "a" * 40) is None
    assert release.parse_release_url("") is None
    assert release.parse_release_url("https://github.com/onlyowner") is None
    assert release.parse_release_url("https://github.com/a/b/issues/1") is None
    # 资产列表 HTML 解析
    html = (
        '<a href="/74752iii22/gh-mirror-dl/releases/download/v1.0.2/GHMirrorDL.exe" rel="nofollow">'
        '<span class="text-bold">GHMirrorDL.exe</span>'
        '<span>38.2 MB</span></a>'
        '<a href="/74752iii22/gh-mirror-dl/releases/download/v1.0.2/SHA256SUMS.txt" rel="nofollow">'
        '<span class="text-bold">SHA256SUMS.txt</span><span>82 Bytes</span></a>'
    )
    assets = release.parse_expanded_assets(html, "74752iii22", "gh-mirror-dl", "v1.0.2")
    assert [a.name for a in assets] == ["GHMirrorDL.exe", "SHA256SUMS.txt"]
    assert assets[0].size == int(38.2 * 1024 * 1024)
    assert assets[1].size == 82
    assert assets[0].url == "https://github.com/74752iii22/gh-mirror-dl/releases/download/v1.0.2/GHMirrorDL.exe"
    assert assets[0].size_text.endswith("MB") and assets[1].size_text == "82 B"
    assert release.format_size(0) == "大小未知"
    # 空文件列表
    assert release.parse_expanded_assets("", "a", "b", "v1") == []


def test_dnd_extract():
    assert dnd.extract_first_url("https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe") == \
        "https://github.com/RoutineMiku/apkstart/releases/download/v0.6.7/ApkStart-0.6.7-Setup.exe"
    assert dnd.extract_first_url("看这个镜像下载链接：https://gh-proxy.org/https://github.com/a/b/x.zip，速度很快") == \
        "https://gh-proxy.org/https://github.com/a/b/x.zip"
    assert dnd.extract_first_url("magnet:?xt=urn:btih:" + "b" * 40) == "magnet:?xt=urn:btih:" + "b" * 40
    assert dnd.extract_first_url("github.com/a/b/releases/tag/v1") == "github.com/a/b/releases/tag/v1"
    assert dnd.extract_first_url("没有任何链接的纯文本") == ""
    assert dnd.extract_first_url("") == ""
    assert dnd.extract_first_url("  {https://example.com/a.zip}  ") == "https://example.com/a.zip"
    # 从拖入的 .url 快捷方式文件读取
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        pth = os.path.join(td, "demo.url")
        with open(pth, "w", encoding="utf-8") as f:
            f.write("[InternetShortcut]\nURL=https://github.com/74752iii22/gh-mirror-dl/releases/latest\n")
        assert dnd.read_path_for_url(pth) == "https://github.com/74752iii22/gh-mirror-dl/releases/latest"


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
    # 镜像过滤：GitHub 用全部节点，其他直链仅用直连模板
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
    test_release_parse()
    test_dnd_extract()
    test_engines_detect()
    print("ALL OFFLINE TESTS PASSED")
