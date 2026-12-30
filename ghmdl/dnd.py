"""拖拽与剪贴板链接导入。

优先使用 tkinterdnd2（浏览器拖拽文字/链接到窗口任意位置）；若不可用且运行在 Windows，
则退回到系统 WM_DROPFILES（可拖入 .url / .txt / .webloc 等包含链接的文件）。
所有入口都只依赖标准库，缺少 tkinterdnd2 时自动降级，不影响程序启动。
"""
from __future__ import annotations

import os
import re
import sys
import tkinter as tk

# 只匹配 ASCII 可见字符（排除引号与尖括号），避免把链接后面的中文句子一起吞掉
_URL_CHARS = r"[\x21-\x26\x28-\x3b\x3d\x3f-\x7e]"
_URL_RE = re.compile(
    r"(?:magnet:\?|ed2k://|thunder://|"
    r"(?:https?|ftps?|sftp)://|"
    r"(?:www\.)?github\.com/)" + _URL_CHARS + r"+",
    re.I,
)


def extract_first_url(text: str) -> str:
    """从任意文本（拖拽数据、剪贴板、文件内容）里提取第一个可用链接。"""
    s = (text or "").strip()
    if not s:
        return ""
    # TkDND 会用花括号包裹含空格的路径
    if s.startswith("{") and s.endswith("}") and s.count("{") == 1:
        s = s[1:-1]
    lines = s.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _URL_RE.search(line)
        if m:
            url = m.group(0).strip()
            # 去掉常见的中英文标点尾巴
            url = url.rstrip(".,;:!?)]}>，。；：！？）】》\"'")
            return url
    return ""


def read_path_for_url(path: str) -> str:
    """从拖入的文件中读取链接（支持 .url / .webloc / .txt / .md 等文本文件）。"""
    try:
        p = (path or "").strip()
        if not p or not os.path.isfile(p):
            return ""
        if os.path.getsize(p) > 2 * 1024 * 1024:
            return ""
        with open(p, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        low = p.lower()
        if low.endswith(".url"):
            m = re.search(r"^\s*URL\s*=\s*(\S+)", content, re.I | re.M)
            if m:
                return extract_first_url(m.group(1)) or m.group(1).strip()
        if low.endswith(".webloc"):
            m = re.search(r"<string>\s*(https?://[^<]+)\s*</string>", content, re.I)
            if m:
                return m.group(1).strip()
        return extract_first_url(content) or (content.strip() if content.strip().startswith("magnet:") else "")
    except Exception:
        return ""


def extract_from_drop(root: tk.Tk, data: str) -> str:
    """解析 TkDND <<Drop>> 事件里的数据，返回链接或空串。"""
    raw = (data or "").strip()
    if not raw:
        return ""
    parts: list[str] = []
    try:
        if raw.startswith("{") or " {" in raw or "\n" in raw:
            parts = list(root.tk.splitlist(raw))
        else:
            parts = [raw]
    except Exception:
        parts = [raw]
    # 1) 先直接找链接（文本拖拽 / 浏览器地址栏拖拽）
    for part in parts:
        u = extract_first_url(part)
        if u:
            return u
    # 2) 可能是本地文件（.url / .txt 等）
    for part in parts:
        if os.path.exists(part):
            u = read_path_for_url(part)
            if u:
                return u
    # 3) 最后一个兜底：把整段文本交给提取器
    return extract_first_url(raw)


def create_root() -> tk.Tk:
    """创建主窗口：优先使用支持 TkDND 的 Tk，失败时退回普通 Tk。"""
    try:
        from tkinterdnd2 import TkinterDnD  # type: ignore

        return TkinterDnD.Tk()
    except Exception:
        return tk.Tk()


def _setup_windows_drop(root: tk.Tk, on_drop) -> bool:
    """Windows 下用 WM_DROPFILES 作为兜底（拖入包含链接的文件）。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)

        user32.GetParent.restype = wintypes.HWND
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetWindowLongPtrW.restype = ctypes.c_void_p
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t
        user32.CallWindowProcW.argtypes = [
            ctypes.c_void_p, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
        ]
        shell32.DragAcceptFiles.restype = None
        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragFinish.restype = None
        shell32.DragFinish.argtypes = [ctypes.c_void_p]

        root.update_idletasks()
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        if not hwnd:
            return False
        shell32.DragAcceptFiles(hwnd, True)

        WM_DROPFILES = 0x0233
        GWLP_WNDPROC = -4
        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t
        )
        prev_val = user32.GetWindowLongPtrW(hwnd, GWLP_WNDPROC)
        prev_proc = ctypes.c_void_p(int(prev_val or 0)) if prev_val else None

        def wndproc(h, msg, wparam, lparam):
            if msg == WM_DROPFILES:
                try:
                    hdrop = ctypes.c_void_p(int(wparam))
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    urls: list[str] = []
                    for i in range(count):
                        n = shell32.DragQueryFileW(hdrop, i, None, 0)
                        buf = ctypes.create_unicode_buffer(n + 1)
                        shell32.DragQueryFileW(hdrop, i, buf, n + 1)
                        path = buf.value
                        u = extract_first_url(path) or read_path_for_url(path)
                        if u:
                            urls.append(u)
                    shell32.DragFinish(hdrop)
                    if urls:
                        root.after(0, lambda u=urls[0]: on_drop(u))
                except Exception:
                    pass
                return 0
            if prev_proc is not None:
                return user32.CallWindowProcW(prev_proc, h, msg, wparam, lparam)
            return 0

        cb = WNDPROC(wndproc)
        user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(cb, ctypes.c_void_p).value)
        root._ghmdl_drop_refs = (cb, prev_proc)  # 防止回调被回收
        return True
    except Exception:
        return False


def setup_drop(root: tk.Tk, on_drop, on_enter=None, on_leave=None) -> str:
    """给窗口注册拖拽接收；返回实际使用的方式（tkdnd / win32 / none）。"""
    if hasattr(root, "drop_target_register"):
        try:
            from tkinterdnd2 import DND_FILES, DND_TEXT  # type: ignore

            root.drop_target_register(DND_FILES, DND_TEXT)

            def _handler(event):
                try:
                    url = extract_from_drop(root, getattr(event, "data", ""))
                    if url:
                        root.after(0, lambda u=url: on_drop(u))
                except Exception:
                    pass
                return getattr(event, "action", "copy")

            root.dnd_bind("<<Drop>>", _handler)
            if on_enter is not None:
                root.dnd_bind("<<DropEnter>>", lambda e: (root.after(0, on_enter), getattr(e, "action", "copy"))[1])
            if on_leave is not None:
                root.dnd_bind("<<DropLeave>>", lambda e: (root.after(0, on_leave), getattr(e, "action", "refuse_drop"))[1])
            return "tkdnd"
        except Exception:
            pass
    if _setup_windows_drop(root, on_drop):
        return "win32"
    return "none"
