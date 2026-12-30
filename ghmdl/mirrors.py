"""镜像节点管理：内置国内常用 GitHub 加速节点，负责 URL 拼装与并发测速。"""
from __future__ import annotations

import re
import ssl
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import __version__

UA = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 GHMirrorDL/{__version__}"

# 内置候选节点（可在配置文件 config.json 中增删改）
# 2026-12 实测可用的公共 GitHub 加速节点合集；实际下载前仍会逐个并发测速并校验内容，
# 失效/慢速节点会自动降权或过滤，不影响其他节点。
DEFAULT_MIRRORS = [
    {"name": "GitHub 直连", "template": "{url}"},
    {"name": "gh.monlor.com", "template": "https://gh.monlor.com/{url}", "enabled": True},
    {"name": "gh-proxy.com", "template": "https://gh-proxy.com/{url}", "enabled": True},
    {"name": "gh-proxy.org", "template": "https://gh-proxy.org/{url}", "enabled": True},
    {"name": "ghproxy.net", "template": "https://ghproxy.net/{url}", "enabled": True},
    {"name": "ghproxy.cfd", "template": "https://ghproxy.cfd/{url}", "enabled": True},
    {"name": "gh.nxnow.top", "template": "https://gh.nxnow.top/{url}", "enabled": True},
    {"name": "ghfast.top", "template": "https://ghfast.top/{url}", "enabled": True},
    {"name": "gh.llkk.cc", "template": "https://gh.llkk.cc/{url}", "enabled": True},
    {"name": "ghproxy.cn", "template": "https://ghproxy.cn/{url}", "enabled": True},
    {"name": "mirror.ghproxy.com", "template": "https://mirror.ghproxy.com/{url}", "enabled": True},
    {"name": "gh.ddlc.top", "template": "https://gh.ddlc.top/{url}", "enabled": True},
    {"name": "github.moeyy.xyz", "template": "https://github.moeyy.xyz/{url}", "enabled": True},
]

HTML_PREFIXES = (b"<!doctype html", b"<html", b"<head", b"<body", b"<?xml")


@dataclass
class ProbeResult:
    """一次镜像测速的结果。"""

    name: str
    template: str
    url: str = ""
    ok: bool = False
    ranged: bool = False          # 是否支持 HTTP Range 分块
    latency_ms: float = 0.0       # 首字节延迟
    speed_bps: float = 0.0        # 实测下载速度（字节/秒）
    total: int = 0                # 探测到的文件总大小
    nbytes: int = 0               # 实际测速读到的字节数
    elapsed: float = 0.0
    error: str = ""

    @property
    def speed_text(self) -> str:
        if not self.ok:
            return "—"
        sp = self.speed_bps
        if sp >= 1024 * 1024:
            return f"{sp / 1024 / 1024:.2f} MB/s"
        return f"{sp / 1024:.0f} KB/s"


def build_mirror_url(template: str, url: str) -> str:
    if "{url}" in template:
        return template.replace("{url}", url)
    return template.rstrip("/") + "/" + url


def _looks_like_html(head: bytes, url: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    if path.endswith((".html", ".htm", ".xhtml")):
        return False
    h = head.lstrip()[:256].lower()
    if any(h.startswith(p) for p in HTML_PREFIXES):
        return True
    return b"<html" in h[:200]


def urlopen_auto(req: urllib.request.Request, timeout: float = 15.0):
    """先做证书校验；若仅因代理节点证书链异常而失败，则退回不校验模式重试一次。"""
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", None)
        if isinstance(reason, (ssl.SSLCertVerificationError, ssl.SSLError)):
            ctx = ssl._create_unverified_context()
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raise


def _short_err(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        r = getattr(e, "reason", None)
        if isinstance(r, socket.timeout):
            return "连接超时"
        return str(r or e)
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "读取超时"
    return str(e) or e.__class__.__name__


def probe_one(name: str, template: str, url: str, probe_bytes: int = 512 * 1024, timeout: float = 6.0) -> ProbeResult:
    """对单个节点做一次带 Range 的读取测速并验证内容合法性。"""
    full = build_mirror_url(template, url)
    res = ProbeResult(name=name, template=template, url=full)
    t0 = time.perf_counter()
    r = None
    try:
        req = urllib.request.Request(
            full,
            headers={
                "User-Agent": UA,
                "Range": f"bytes=0-{probe_bytes - 1}",
                "Accept": "*/*",
                "Accept-Encoding": "identity",
            },
        )
        r = urlopen_auto(req, timeout=timeout)
        t_headers = time.perf_counter()
        res.latency_ms = (t_headers - t0) * 1000.0
        status = getattr(r, "status", None) or r.getcode()
        hdrs = r.headers
        if status == 206:
            cr = hdrs.get("Content-Range", "")
            m = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", cr)
            if not m or int(m.group(1)) != 0:
                raise RuntimeError(f"Content-Range 异常: {cr!r}")
            res.ranged = True
            if m.group(3) != "*":
                res.total = int(m.group(3))
        elif status == 200:
            res.ranged = False
            cl = hdrs.get("Content-Length")
            if cl and cl.isdigit():
                res.total = int(cl)
        else:
            raise RuntimeError(f"HTTP {status}")

        head = b""
        got = 0
        deadline = t_headers + timeout
        while got < probe_bytes and time.perf_counter() < deadline:
            try:
                chunk = r.read(min(65536, probe_bytes - got))
            except (socket.timeout, TimeoutError):
                break  # 慢速节点：用已读到的数据计算速度
            if not chunk:
                break
            if len(head) < 512:
                head += chunk[: 512 - len(head)]
            got += len(chunk)
        t_end = time.perf_counter()
        res.nbytes = got
        res.elapsed = t_end - t_headers
        res.speed_bps = got / max(1e-6, res.elapsed)
        if got <= 0:
            raise RuntimeError("未收到任何数据")
        if _looks_like_html(head, url):
            raise RuntimeError("节点返回了网页错误页而非文件")
        res.ok = True
    except Exception as e:  # noqa: BLE001
        res.error = _short_err(e)
        res.ok = False
    finally:
        if r is not None:
            try:
                r.close()
            except Exception:
                pass
    return res


def probe_mirrors(url: str, mirror_cfgs: list[dict], probe_bytes: int = 512 * 1024,
                  timeout: float = 6.0, on_result=None, overall_timeout: float = 10.0) -> list[ProbeResult]:
    """并发测速所有启用的节点（纯 daemon 线程，整体限时）。

    - on_result: 每个节点完成时立即回调（可能来自子线程）
    - overall_timeout: 整体限时；超时仍未完成的慢节点直接忽略，保证界面尽快响应
    """
    cfgs = [m for m in mirror_cfgs if m.get("enabled", True)]
    if not cfgs:
        return []
    results: list[ProbeResult | None] = [None] * len(cfgs)
    lock = threading.Lock()

    def work(i: int, cfg: dict):
        r = probe_one(cfg.get("name", f"node{i}"), cfg.get("template", "{url}"), url, probe_bytes, timeout)
        with lock:
            results[i] = r
        if on_result is not None:
            try:
                on_result(r)
            except Exception:
                pass

    threads = [threading.Thread(target=work, args=(i, c), daemon=True) for i, c in enumerate(cfgs)]
    for t in threads:
        t.start()
    deadline = time.time() + overall_timeout
    for t in threads:
        t.join(timeout=max(0.0, deadline - time.time()))
    with lock:
        return [r for r in results if r is not None]


def rank_results(results: list[ProbeResult]) -> list[ProbeResult]:
    """排序规则：可用且支持分块（按速度降序） → 可用但仅单流（按速度降序） → 失败。"""
    ok_ranged = sorted([r for r in results if r.ok and r.ranged], key=lambda r: r.speed_bps, reverse=True)
    ok_single = sorted([r for r in results if r.ok and not r.ranged], key=lambda r: r.speed_bps, reverse=True)
    bad = [r for r in results if not r.ok]
    return ok_ranged + ok_single + bad


def pick_total(results: list[ProbeResult]) -> int:
    """从各节点探测结果中取出现次数最多的总大小（多数表决，抵御个别节点异常值）。"""
    from collections import Counter

    sizes = [r.total for r in results if r.ok and r.total > 0]
    if not sizes:
        return 0
    return Counter(sizes).most_common(1)[0][0]


def filename_from_url(url: str) -> str:
    """从 URL 提取文件名并做 Windows 合法化处理。"""
    path = urllib.parse.urlparse(url).path
    name = urllib.parse.unquote(path.rstrip("/").split("/")[-1]) or "download.bin"
    for ch in '\\/:*?"<>|\r\n\t':
        name = name.replace(ch, "_")
    name = name.strip().strip(".")
    if not name:
        name = "download.bin"
    return name[:180]


def normalize_url(text: str) -> str:
    """整理用户输入：去空白引号、补全协议与 github.com 前缀。"""
    s = (text or "").strip().strip('"').strip("'").strip()
    if not s:
        return ""
    if s.startswith("github.com/") or s.startswith("www.github.com/"):
        s = "https://" + s
    if "://" not in s:
        s = "https://" + s
    p = urllib.parse.urlparse(s)
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    return s


def is_github_url(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host in (
        "github.com", "www.github.com", "raw.githubusercontent.com",
        "objects.githubusercontent.com", "release-assets.githubusercontent.com",
        "codeload.github.com", "gist.githubusercontent.com", "gist.github.com",
    )


def build_download_url(template: str, url: str) -> str:
    return build_mirror_url(template, url)
