"""硬件与平台探测：根据 CPU 线程数 / 内存 / 文件大小自适应选择并发线程数与分块大小。"""
from __future__ import annotations

import ctypes
import os
import platform
import sys

KB = 1024
MB = 1024 * 1024
GB = 1024 * 1024 * 1024


def logical_cpus() -> int:
    try:
        return os.cpu_count() or 4
    except Exception:
        return 4


def total_memory_bytes() -> int:
    """跨平台获取物理内存总量，失败返回 0。"""
    try:
        if sys.platform == "win32":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return int(stat.ullTotalPhys)
            return 0
        if sys.platform == "darwin":
            import subprocess

            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=5)
            return int(out.strip())
        # Linux / 其他类 Unix
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except Exception:
        return 0


def system_label() -> str:
    """人类可读的软硬件摘要，用于界面状态栏。"""
    mem = total_memory_bytes()
    mem_txt = f"{mem / GB:.1f} GB" if mem else "内存未知"
    sysname = platform.system() or sys.platform
    rel = platform.release()
    arch = platform.machine() or ""
    return f"{sysname} {rel} · {arch} · CPU {logical_cpus()} 线程 · 内存 {mem_txt}"


def _round_chunk(n: int) -> int:
    """把分块大小规整到 256KB ~ 8MB 的 2 的幂档位。"""
    steps = [256 * KB, 512 * KB, MB, 2 * MB, 4 * MB, 8 * MB]
    for s in steps:
        if n <= s:
            return s
    return steps[-1]


def recommend_plan(total: int | None, threads: int | None = None, chunk_mb: float | None = None) -> dict:
    """给出下载计划。

    - total: 文件总大小（字节），未知时为 None / 0
    - threads: 用户手动指定的线程数（None 表示自动）
    - chunk_mb: 用户手动指定的分块大小 MB（None 表示自动）
    返回 {"threads", "chunk_size", "auto", "reason"}
    """
    cpus = logical_cpus()
    mem = total_memory_bytes()
    mem_gb = mem / GB if mem else 0.0

    # 1) 硬件上限（v1.0.2 极速策略）：CPU 逻辑线程 × 12 起步，受可用内存约束。
    #    每个分块只占几 MB 缓冲，大文件用高并发 + 多节点聚合才能跑满带宽。
    if mem_gb <= 0:
        mem_cap = 128
    elif mem_gb < 4:
        mem_cap = 24
    elif mem_gb < 8:
        mem_cap = 64
    elif mem_gb < 16:
        mem_cap = 128
    else:
        mem_cap = 192

    auto_threads = max(16, min(cpus * 12, mem_cap, 192))

    # 2) 文件大小修正：小文件不需要太多连接
    if total:
        if total < 512 * KB:
            auto_threads = 1
        elif total < 4 * MB:
            auto_threads = min(auto_threads, 8)
        elif total < 32 * MB:
            auto_threads = min(auto_threads, 32)
        elif total < 128 * MB:
            auto_threads = min(auto_threads, 64)
        elif total < 512 * MB:
            auto_threads = min(auto_threads, 112)

    # 3) 分块大小：让每个线程约分到 4 个块，兼顾多节点负载均衡与尾部速度
    if total:
        target = total // max(1, auto_threads * 4)
        auto_chunk = _round_chunk(max(256 * KB, target))
        if total <= 256 * KB:
            auto_chunk = max(1, total)
        # 分块数不必超过线程数太多
        if auto_chunk > total:
            auto_chunk = total
    else:
        auto_chunk = 2 * MB

    final_threads = threads if threads and threads > 0 else auto_threads
    final_chunk = int(chunk_mb * MB) if chunk_mb and chunk_mb > 0 else auto_chunk
    floor = min(64 * KB, total) if total else 64 * KB
    final_chunk = max(floor, min(final_chunk, 64 * MB))
    final_threads = max(1, min(final_threads, 256))
    auto = threads is None and chunk_mb is None
    reason = (
        f"极速模式 · CPU {cpus} 线程 / 内存 {mem_gb:.1f} GB → 自动 {final_threads} 线程，分块 {final_chunk / MB:.2f} MB"
        if auto
        else f"手动设置：{final_threads} 线程，分块 {final_chunk / MB:.2f} MB"
    )
    return {"threads": final_threads, "chunk_size": final_chunk, "auto": auto, "reason": reason}
