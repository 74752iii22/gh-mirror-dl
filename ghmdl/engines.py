"""多协议下载引擎适配层（v1.0.1 新增）。

在原有「GitHub 镜像智能加速 + 多线程分块」下载器之上，补齐市面上常见的其他下载方式：

- HTTP / HTTPS 直链：原有 DownloadEngine（镜像测速 + 多线程分块）；非 GitHub 链接仅走直连节点
- FTP / FTPS / SFTP、BitTorrent 种子、磁力链接（magnet）、Metalink：内置 aria2c，通过 JSON-RPC 控制
- m3u8 / HLS / DASH / 视频站点（B站、抖音、YouTube 等）：内置 yt-dlp 解析下载
- 迅雷链接（thunder://）：解码为标准 URL 后自动分派到对应引擎
- ed2k://：需要 eMule/aMule 内核，本软件仅做识别并给出明确提示

本模块只依赖标准库；两个外部引擎（aria2c.exe / yt-dlp.exe）由构建流程放进 vendor 目录并打包进 EXE，
也支持运行环境 PATH 中的同名可执行文件。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import deque

from .mirrors import UA, filename_from_url, is_github_url

IS_WIN = sys.platform == "win32"
_CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0

# 交给 yt-dlp 解析的视频/流媒体站点域名（含其子域名）
VIDEO_HOSTS = (
    "bilibili.com", "b23.tv",
    "douyin.com", "iesdouyin.com",
    "youtube.com", "youtu.be", "youtube-nocookie.com",
    "tiktok.com",
    "xiaohongshu.com", "xhslink.com",
    "weibo.com", "weibo.cn",
    "kuaishou.com",
    "ixigua.com",
    "acfun.cn",
    "iqiyi.com", "youku.com", "v.qq.com", "mgtv.com",
    "douyu.com", "huya.com",
    "twitch.tv", "vimeo.com", "dailymotion.com",
    "twitter.com", "x.com", "instagram.com", "facebook.com", "fb.watch",
    "soundcloud.com", "ted.com",
)

KIND_LABELS = {
    "http": "镜像智能引擎",
    "ftp": "aria2 · FTP/SFTP",
    "magnet": "aria2 · 磁力/BT",
    "torrent": "aria2 · Torrent",
    "metalink": "aria2 · Metalink",
    "ytdlp": "yt-dlp · 视频/流媒体",
}

_KIND_NAMES = {
    "http": "HTTP(S) 直链 / GitHub 镜像加速",
    "ftp": "FTP / SFTP",
    "magnet": "磁力链接（BitTorrent）",
    "torrent": "Torrent 种子",
    "metalink": "Metalink",
    "ytdlp": "视频站点 / M3U8 / HLS",
}


def _base_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_tool(name: str) -> str | None:
    """查找内置 vendor 目录或系统 PATH 中的可执行文件。"""
    exe_names = [name + ".exe", name] if IS_WIN else [name]
    for sub in ("vendor",):
        for fn in exe_names:
            p = os.path.join(_base_dir(), sub, fn)
            if os.path.isfile(p):
                return p
    for fn in exe_names:
        p = shutil.which(fn)
        if p:
            return p
    return None


_ENGINE_CACHE: dict | None = None
_ENGINE_LOCK = threading.Lock()


def probe_engines(force: bool = False) -> dict:
    """探测 aria2 / yt-dlp 可用性与版本（结果缓存）。"""
    global _ENGINE_CACHE
    with _ENGINE_LOCK:
        if _ENGINE_CACHE is not None and not force:
            return _ENGINE_CACHE
        info: dict = {}
        for key, name in (("aria2", "aria2c"), ("ytdlp", "yt-dlp")):
            path = find_tool(name)
            ok, ver = False, ""
            if path:
                try:
                    out = subprocess.run([path, "--version"], capture_output=True, timeout=8,
                                         creationflags=_CREATE_NO_WINDOW)
                    lines = (out.stdout or b"").decode("utf-8", "replace").strip().splitlines()
                    if out.returncode == 0 and lines:
                        ok = True
                        ver = lines[0].strip()
                        if ver.lower().startswith("aria2 version "):
                            ver = ver[len("aria2 version "):].strip()
                except Exception:
                    ok = False
            info[key] = {"ok": ok, "version": ver, "path": path or ""}
        _ENGINE_CACHE = info
        return info


# ---------------------------------------------------------------------- 链接识别

def decode_thunder(text: str) -> str:
    """解码迅雷专链 thunder://（Base64 包裹的 AA<url>ZZ）。"""
    s = (text or "").strip()
    if not s.lower().startswith("thunder://"):
        return ""
    body = s[len("thunder://"):].strip()
    if not body:
        return ""
    raw = ""
    try:
        pad = body + "=" * (-len(body) % 4)
        raw = base64.b64decode(pad).decode("utf-8", "ignore")
    except Exception:
        try:
            pad = body + "=" * (-len(body) % 4)
            raw = base64.urlsafe_b64decode(pad).decode("utf-8", "ignore")
        except Exception:
            return ""
    raw = raw.strip()
    if raw.startswith("AA"):
        raw = raw[2:]
    if raw.endswith("ZZ"):
        raw = raw[:-2]
    raw = raw.strip()
    low = raw.lower()
    if low.startswith(("http://", "https://", "ftp://", "ftps://", "sftp://")):
        return raw
    return ""


def classify_url(url: str) -> str:
    """对已规范化的 URL 分类，返回 kind。"""
    low = (url or "").lower()
    if low.startswith("magnet:"):
        return "magnet"
    if low.startswith("ed2k://"):
        return "ed2k"
    p = urllib.parse.urlparse(url)
    scheme = (p.scheme or "").lower()
    if scheme in ("ftp", "ftps", "sftp"):
        return "ftp"
    if scheme not in ("http", "https"):
        return "invalid"
    path = (p.path or "").lower()
    if path.endswith(".torrent"):
        return "torrent"
    if path.endswith((".metalink", ".meta4")):
        return "metalink"
    host = (p.hostname or "").lower()
    for h in VIDEO_HOSTS:
        if host == h or host.endswith("." + h):
            return "ytdlp"
    if path.endswith((".m3u8", ".mpd", ".f4m")) or ".m3u8" in low:
        return "ytdlp"
    return "http"


def resolve_input(text: str) -> tuple[str, str, str]:
    """解析用户输入，返回 (url, kind, error_code)。

    kind: http / ftp / magnet / torrent / metalink / ytdlp / ed2k / invalid
    """
    s = (text or "").strip().strip('"').strip("'").strip()
    if not s:
        return "", "invalid", "empty"
    if s.lower().startswith("thunder://"):
        inner = decode_thunder(s)
        if not inner:
            return "", "invalid", "thunder"
        s = inner
    low = s.lower()
    if low.startswith("magnet:"):
        if "xt=urn:" not in low:
            return "", "invalid", "magnet"
        return s, "magnet", ""
    if low.startswith("ed2k://"):
        return s, "ed2k", ""
    if low.startswith(("ftp://", "ftps://", "sftp://")):
        p = urllib.parse.urlparse(s)
        if not p.hostname:
            return "", "invalid", "ftp"
        return s, "ftp", ""
    if s.startswith("github.com/") or s.startswith("www.github.com/"):
        s = "https://" + s
    if "://" not in s:
        s = "https://" + s
    p = urllib.parse.urlparse(s)
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return "", "invalid", "scheme"
    kind = classify_url(s)
    if kind in ("ed2k", "magnet"):
        # http(s) URL 内部不会被误判成这两种，防御性兜底
        return "", "invalid", "scheme"
    return s, kind, ""


def filter_mirrors_for_url(url: str, mirror_cfgs: list[dict]) -> list[dict]:
    """GitHub 类链接使用全部已启用镜像；其他直链仅保留模板为 {url} 的直连节点。"""
    if is_github_url(url):
        return list(mirror_cfgs)
    return [m for m in mirror_cfgs if (m.get("template") or "").strip() == "{url}"]


def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, KIND_LABELS["http"])


def kind_name(kind: str) -> str:
    return _KIND_NAMES.get(kind, _KIND_NAMES["http"])


def suggest_name(url: str, kind: str) -> str:
    """非 HTTP 引擎的占位文件名（真实文件名由引擎解析后回填）。"""
    if kind == "magnet":
        m = re.search(r"btih:([0-9a-zA-Z]+)", url)
        tag = (m.group(1)[:8] if m else "task").lower()
        return f"magnet-{tag}.download"
    if kind == "ytdlp":
        return "video.mp4"
    if kind == "torrent":
        return filename_from_url(url)
    if kind == "metalink":
        return filename_from_url(url)
    if kind == "ftp":
        return filename_from_url(url)
    return filename_from_url(url)


# ---------------------------------------------------------------------- 工具函数

def _int(v, default: int = 0) -> int:
    try:
        return int(str(v))
    except Exception:
        return default


def _float_or_none(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.upper() in ("NA", "NONE", "N/A"):
        return None
    try:
        f = float(s)
    except Exception:
        return None
    if f != f:  # NaN
        return None
    return f


def sha256_file(path: str, cancel_check=None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            if cancel_check is not None and cancel_check():
                return ""
            buf = f.read(1024 * 1024)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


# ---------------------------------------------------------------------- aria2 引擎

class Aria2Engine:
    """基于 aria2c JSON-RPC 的下载引擎：FTP/SFTP、BT 种子、磁力、Metalink。"""

    def __init__(self, url: str, save_dir: str, dest: str, threads: int = 16,
                 sha256: str | None = None, mirror_label: str = "aria2"):
        self.url = url
        self.save_dir = os.path.abspath(save_dir)
        self.dest = dest or os.path.join(self.save_dir, "download.bin")
        self.expected_sha = (sha256 or "").strip().lower() or None
        self.used_mirror = mirror_label or "aria2"
        self.split = max(4, min(32, int(threads or 32)))

        self._lock = threading.RLock()
        self._logs: deque[str] = deque(maxlen=600)
        self.status = "idle"
        self.error = ""
        self.total = 0
        self.done = 0
        self.speed = 0.0
        self.peak = 0.0
        self.eta = None
        self.connections = 0
        self.sha256_actual = ""

        self._pause = threading.Event()
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._port = 0
        self._secret = ""
        self._gid = ""
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # ---- 日志 ----
    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self._logs.append(f"[{ts}] {self.used_mirror}：{msg}")

    def drain_logs(self) -> list[str]:
        with self._lock:
            out = list(self._logs)
            self._logs.clear()
        return out

    # ---- RPC ----
    def _rpc(self, method: str, params: list | None = None, timeout: float = 6.0):
        body = {"jsonrpc": "2.0", "id": 1, "method": method,
                "params": [f"token:{self._secret}"] + list(params or [])}
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self._port}/jsonrpc", data=data,
            headers={"Content-Type": "application/json"},
        )
        with self._opener.open(req, timeout=timeout) as r:
            obj = json.loads(r.read().decode("utf-8"))
        if isinstance(obj, dict) and "error" in obj:
            raise RuntimeError(str((obj.get("error") or {}).get("message") or "RPC error"))
        return obj.get("result")

    def _start_proc(self) -> None:
        exe = find_tool("aria2c")
        if not exe:
            raise RuntimeError("未找到 aria2c（请使用完整安装包，或将 aria2c 加入系统 PATH）")
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self._port = s.getsockname()[1]
        s.close()
        self._secret = secrets.token_hex(12)
        cmd = [
            exe,
            "--enable-rpc=true",
            "--rpc-listen-all=false",
            f"--rpc-listen-port={self._port}",
            f"--rpc-secret={self._secret}",
            f"--dir={self.save_dir}",
            "--continue=true",
            "--max-concurrent-downloads=1",
            "--summary-interval=0",
            "--console-log-level=warn",
            "--quiet=true",
            "--seed-time=0",
            "--file-allocation=none",
            "--auto-file-renaming=true",
            f"--split={self.split}",
            f"--max-connection-per-server={min(self.split, 16)}",
            "--min-split-size=1M",
            "--piece-length=1M",
            "--connect-timeout=15",
            "--timeout=30",
            "--max-tries=5",
            "--retry-wait=2",
            "--check-certificate=false",
            "--optimize-concurrent-downloads=true",
            "--bt-max-peers=200",
            "--enable-dht=true",
            "--bt-enable-lpd=true",
            f"--user-agent={UA}",
        ]
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_CREATE_NO_WINDOW,
        )
        deadline = time.time() + 10.0
        last_err = ""
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError(f"aria2 启动失败（退出码 {self._proc.returncode}）")
            try:
                ver = self._rpc("aria2.getVersion", timeout=2.0)
                if ver:
                    self.log(f"引擎就绪：aria2 {ver.get('version', '')} · {self.split} 连接")
                    return
            except Exception as e:  # noqa: BLE001
                last_err = str(e)
                time.sleep(0.15)
        raise RuntimeError(f"aria2 RPC 启动超时：{last_err}")

    def _shutdown(self) -> None:
        proc = self._proc
        self._proc = None
        try:
            if self._port and self._secret:
                self._rpc("aria2.shutdown", timeout=2.0)
        except Exception:
            pass
        if proc is not None:
            try:
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
                try:
                    proc.wait(timeout=2.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    def _kill_task(self) -> None:
        if self._gid and self._port and self._secret:
            try:
                self._rpc("aria2.forceRemove", [self._gid], timeout=3.0)
            except Exception:
                pass

    def _pick_dest(self, files: list, dirpath: str, bt: dict) -> str:
        if files:
            chosen = None
            for f in files:
                if str(f.get("selected", "true")).lower() == "true" and f.get("path"):
                    chosen = f
                    break
            if chosen is None:
                for f in files:
                    if f.get("path"):
                        chosen = f
                        break
            if chosen and chosen.get("path"):
                return chosen["path"]
        name = ((bt or {}).get("info") or {}).get("name") or ""
        if name:
            return os.path.join(dirpath or self.save_dir, name)
        return ""

    # ---- 控制 ----
    def pause(self) -> None:
        if self.status != "running":
            return
        self._pause.set()
        with self._lock:
            self.status = "paused"
        try:
            if self._gid:
                self._rpc("aria2.forcePause", [self._gid], timeout=4.0)
        except Exception:
            pass
        self.log("已暂停（aria2 保留断点，可随时继续）")

    def resume(self) -> None:
        if self.status != "paused":
            return
        self._pause.clear()
        try:
            if self._gid:
                self._rpc("aria2.unpause", [self._gid], timeout=4.0)
        except Exception as e:  # noqa: BLE001
            self.log(f"继续失败：{e}")
            return
        with self._lock:
            self.status = "running"
        self.log("继续下载")

    def cancel(self) -> None:
        self._stop.set()
        self.log("正在取消…")
        self._kill_task()

    # ---- 统计 ----
    def stats(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "error": self.error,
                "done": self.done,
                "inflight": 0,
                "total": self.total,
                "speed": self.speed,
                "peak": self.peak,
                "eta": self.eta,
                "active": self.connections,
                "threads": self.split,
                "chunks": 0,
                "done_chunks": 0,
                "restored": False,
                "ranged": False,
                "mirror": self.used_mirror,
                "dest": self.dest,
                "sha256_actual": self.sha256_actual,
            }

    # ---- 主流程 ----
    def run(self) -> str:
        try:
            os.makedirs(self.save_dir, exist_ok=True)
            self.log(f"启动 {self.used_mirror} 引擎（最多 {self.split} 连接）…")
            self._start_proc()
            gid = self._rpc("aria2.addUri", [[self.url]])
            self._gid = gid
            with self._lock:
                self.status = "running"
            self.log("任务已提交，等待响应 / 解析种子元数据…")
            state = self._watch(gid)
            if state == "complete":
                if self.expected_sha:
                    with self._lock:
                        self.status = "verifying"
                    self.log("正在校验 SHA-256…")
                    actual = sha256_file(self.dest, cancel_check=self._stop.is_set) if os.path.isfile(self.dest) else ""
                    if self._stop.is_set():
                        state = "canceled"
                    else:
                        with self._lock:
                            self.sha256_actual = actual
                        if actual != self.expected_sha:
                            with self._lock:
                                self.error = f"SHA-256 校验失败（实际 {actual[:16]}…，期望 {self.expected_sha[:16]}…）"
                                self.status = "error"
                            self.log(f"校验失败：{self.error}")
                            state = "error"
                        else:
                            state = "done"
                else:
                    state = "done"
            with self._lock:
                if state == "done":
                    self.total = max(self.total, self.done)
                    self.done = max(self.done, self.total)
                    self.status = "done"
                    self.speed = 0.0
                    self.eta = 0.0
                    self.connections = 0
                elif state == "canceled":
                    self.status = "canceled"
                    self.speed = 0.0
                    self.connections = 0
                elif state == "error":
                    self.status = "error"
                    self.speed = 0.0
                    self.connections = 0
            if state == "done":
                self._pause.clear()
                self.log(f"下载完成：{self.dest}（{self.total:,} 字节）")
            return state
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self.error = str(e)
                self.status = "error"
                self.speed = 0.0
            self.log(f"引擎异常：{e}")
            return "error"
        finally:
            self._shutdown()

    def _watch(self, gid: str) -> str:
        smooth = 0.0
        meta_logged = False
        keys = ["gid", "status", "totalLength", "completedLength", "downloadSpeed", "connections",
                "dir", "files", "errorMessage", "errorCode", "followedBy", "bittorrent"]
        while True:
            if self._stop.is_set():
                self._kill_task()
                return "canceled"
            try:
                st = self._rpc("aria2.tellStatus", [gid, keys], timeout=5.0)
            except Exception:
                if self._stop.is_set():
                    return "canceled"
                if self._proc is not None and self._proc.poll() is not None:
                    with self._lock:
                        self.error = "aria2 进程意外退出"
                        self.status = "error"
                    return "error"
                time.sleep(0.3)
                continue
            fol = st.get("followedBy") or []
            if fol:
                # .torrent / .metalink 外层文件完成后，跟随到实际内容下载任务
                gid = fol[-1]
                self._gid = gid
                self.log("外层元数据已解析，切换到实际内容下载…")
                continue
            status = st.get("status", "")
            bt = st.get("bittorrent") or {}
            bt_name = ((bt.get("info") or {}).get("name")) or ""
            if not meta_logged and bt_name:
                meta_logged = True
                self.log(f"已获取种子元数据：{bt_name}")
            elif not meta_logged and status == "active" and _int(st.get("totalLength")) == 0 and self.url.lower().startswith("magnet:"):
                meta_logged = True
                self.log("正在向 BT 网络/DHT 获取种子元数据（元数据就绪后开始下载）…")

            total = _int(st.get("totalLength"))
            done = _int(st.get("completedLength"))
            raw_speed = float(_int(st.get("downloadSpeed")))
            conns = _int(st.get("connections"))
            if raw_speed > 0:
                smooth = raw_speed if smooth <= 0 else smooth * 0.55 + raw_speed * 0.45
                speed = smooth
            else:
                smooth = 0.0
                speed = 0.0
            dest = self._pick_dest(st.get("files") or [], st.get("dir") or self.save_dir, bt)
            with self._lock:
                self.total = total
                self.done = done
                if dest:
                    self.dest = dest
                self.speed = speed
                if raw_speed > self.peak:
                    self.peak = raw_speed
                if speed > self.peak:
                    self.peak = speed
                self.connections = conns
                if total > 0 and speed > 0:
                    self.eta = (total - done) / speed
                else:
                    self.eta = None
                if status == "paused" or self._pause.is_set():
                    self.status = "paused"
                elif status in ("active", "waiting"):
                    if self.status != "paused":
                        self.status = "running"
            if status == "complete":
                done = max(done, total)
                with self._lock:
                    self.done = done
                    self.total = max(total, done)
                    self.speed = 0.0
                    self.connections = 0
                return "complete"
            if status in ("error", "removed"):
                msg = st.get("errorMessage") or f"aria2 错误码 {st.get('errorCode', '')}"
                with self._lock:
                    self.error = str(msg)
                self.log(f"任务出错：{msg}")
                return "error"
            time.sleep(0.35)


# ---------------------------------------------------------------------- yt-dlp 引擎

class YtDlpEngine:
    """基于 yt-dlp 的下载引擎：视频站点、m3u8/HLS、DASH 等。"""

    def __init__(self, url: str, save_dir: str, dest: str, sha256: str | None = None):
        self.url = url
        self.save_dir = os.path.abspath(save_dir)
        self.dest = dest or os.path.join(self.save_dir, "video.mp4")
        self.expected_sha = (sha256 or "").strip().lower() or None
        self.used_mirror = "yt-dlp"

        self._lock = threading.RLock()
        self._logs: deque[str] = deque(maxlen=600)
        self.status = "idle"
        self.error = ""
        self.total = 0
        self.done = 0
        self.speed = 0.0
        self.peak = 0.0
        self.eta = None
        self.active = 0
        self.sha256_actual = ""
        self._last_error = ""

        self._pause_req = threading.Event()
        self._resume_ev = threading.Event()
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None

    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self._logs.append(f"[{ts}] yt-dlp：{msg}")

    def drain_logs(self) -> list[str]:
        with self._lock:
            out = list(self._logs)
            self._logs.clear()
        return out

    def pause(self) -> None:
        if self.status != "running":
            return
        self._pause_req.set()
        with self._lock:
            self.status = "paused"
            self.speed = 0.0
            self.active = 0
        self._terminate_proc()
        self.log("已暂停（已下载分片保留，可随时继续）")

    def resume(self) -> None:
        if self.status != "paused":
            return
        self._pause_req.clear()
        self._resume_ev.set()
        with self._lock:
            self.status = "running"
        self.log("继续下载")

    def cancel(self) -> None:
        self._stop.set()
        self._pause_req.clear()
        self._resume_ev.set()
        self.log("正在取消…")
        self._terminate_proc()

    def stats(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "error": self.error,
                "done": self.done,
                "inflight": 0,
                "total": self.total,
                "speed": self.speed,
                "peak": self.peak,
                "eta": self.eta,
                "active": self.active,
                "threads": 1,
                "chunks": 0,
                "done_chunks": 0,
                "restored": False,
                "ranged": False,
                "mirror": "yt-dlp",
                "dest": self.dest,
                "sha256_actual": self.sha256_actual,
            }

    def _terminate_proc(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
        except Exception:
            pass
        try:
            proc.wait(timeout=2.0)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _spawn(self, exe: str) -> subprocess.Popen:
        outtmpl = os.path.join(self.save_dir, "%(title).120B [%(id)s].%(ext)s")
        cmd = [
            exe,
            "--newline",
            "--no-playlist",
            "--continue",
            "--no-colors",
            "--encoding", "utf-8",
            "--progress",
            "--progress-template",
            "download:GHPROG|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
            "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s",
            "--print", "after_move:GHDEST|%(filepath)s",
            "--no-simulate",
            "--windows-filenames",
            "--concurrent-fragments", "32",
            "--retries", "5",
            "--fragment-retries", "10",
            "-P", self.save_dir,
            "-o", outtmpl,
            self.url,
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=_CREATE_NO_WINDOW,
        )
        self._proc = proc
        return proc

    def _consume(self, proc: subprocess.Popen) -> str:
        dest = ""
        smooth = 0.0
        try:
            for raw in iter(proc.stdout.readline, ""):  # type: ignore[union-attr]
                line = (raw or "").strip()
                if not line:
                    continue
                if line.startswith("GHPROG|"):
                    parts = line.split("|")
                    if len(parts) >= 6:
                        done = _float_or_none(parts[1])
                        total = _float_or_none(parts[2])
                        est = _float_or_none(parts[3])
                        sp = _float_or_none(parts[4])
                        eta = _float_or_none(parts[5])
                        raw_speed = sp or 0.0
                        if raw_speed > 0:
                            smooth = raw_speed if smooth <= 0 else smooth * 0.55 + raw_speed * 0.45
                            speed = smooth
                        else:
                            smooth = 0.0
                            speed = 0.0
                        with self._lock:
                            if done is not None:
                                self.done = int(done)
                            t = total if total else est
                            if t:
                                self.total = int(t)
                            self.speed = speed
                            if raw_speed > self.peak:
                                self.peak = raw_speed
                            if speed > self.peak:
                                self.peak = speed
                            if self.total > 0 and speed > 0:
                                self.eta = (self.total - self.done) / speed
                            elif eta is not None:
                                self.eta = eta
                            else:
                                self.eta = None
                            self.active = 1 if speed > 0 else 0
                elif line.startswith("GHDEST|"):
                    dest = line[len("GHDEST|"):].strip()
                    if dest:
                        with self._lock:
                            self.dest = dest
                elif line.startswith("[download] Destination: "):
                    p = line[len("[download] Destination: "):].strip()
                    if p:
                        dest = p
                        with self._lock:
                            self.dest = p
                    self.log(line[:220])
                elif line.startswith("ERROR:") or "ERROR:" in line:
                    msg = line.split("ERROR:", 1)[-1].strip()
                    self._last_error = msg[:240]
                    self.log("错误：" + msg[:220])
                elif line.startswith("[") and any(k in line for k in ("WARNING", "[info]", "[generic]", "[Merger]", "[Mux]", "[ExtractAudio]", "[Fixup")):
                    self.log(line[:220])
        except Exception as e:  # noqa: BLE001
            if not (self._stop.is_set() or self._pause_req.is_set()):
                self.log(f"读取输出异常：{e}")
        return dest

    def _guess_dest(self, start_ts: float) -> str:
        best, best_m = "", 0.0
        try:
            for name in os.listdir(self.save_dir):
                if name.endswith((".part", ".ytdl", ".tmp")):
                    continue
                p = os.path.join(self.save_dir, name)
                if not os.path.isfile(p):
                    continue
                m = os.path.getmtime(p)
                if m >= start_ts - 3 and m >= best_m:
                    best, best_m = p, m
        except Exception:
            pass
        return best

    def run(self) -> str:
        exe = find_tool("yt-dlp")
        if not exe:
            with self._lock:
                self.error = "未找到 yt-dlp（请使用完整安装包，或将 yt-dlp 加入系统 PATH）"
                self.status = "error"
            return "error"
        try:
            os.makedirs(self.save_dir, exist_ok=True)
            self.log("启动引擎（视频站点 / m3u8 / HLS 解析）…")
            start_ts = time.time()
            failed_once = False
            while True:
                if self._stop.is_set():
                    return self._finish("canceled")
                self._resume_ev.clear()
                self._last_error = ""
                with self._lock:
                    self.status = "running"
                proc = self._spawn(exe)
                dest = self._consume(proc)
                try:
                    rc = proc.wait(timeout=30)
                except Exception:
                    self._terminate_proc()
                    rc = -1
                self._proc = None
                if self._stop.is_set():
                    return self._finish("canceled")
                if self._pause_req.is_set():
                    with self._lock:
                        self.status = "paused"
                        self.speed = 0.0
                        self.active = 0
                    while self._pause_req.is_set() and not self._stop.is_set() and not self._resume_ev.is_set():
                        self._resume_ev.wait(0.2)
                    if self._stop.is_set():
                        return self._finish("canceled")
                    self.log("继续下载")
                    continue
                if rc == 0:
                    final = dest or self._guess_dest(start_ts)
                    if not final:
                        final = self.dest
                    with self._lock:
                        self.dest = final
                        if self.total <= 0 and self.done > 0:
                            self.total = self.done
                        self.speed = 0.0
                        self.active = 0
                        self.eta = 0.0
                    if os.path.isfile(final):
                        try:
                            size = os.path.getsize(final)
                            with self._lock:
                                self.total = max(self.total, size)
                                self.done = max(self.done, size)
                        except Exception:
                            pass
                    if self.expected_sha:
                        with self._lock:
                            self.status = "verifying"
                        self.log("正在校验 SHA-256…")
                        actual = sha256_file(final, cancel_check=self._stop.is_set) if os.path.isfile(final) else ""
                        if self._stop.is_set():
                            return self._finish("canceled")
                        with self._lock:
                            self.sha256_actual = actual
                        if actual != self.expected_sha:
                            with self._lock:
                                self.error = f"SHA-256 校验失败（实际 {actual[:16]}…，期望 {self.expected_sha[:16]}…）"
                            self.log(f"校验失败：{self.error}")
                            return self._finish("error")
                    self.log(f"下载完成：{final}")
                    return self._finish("done")
                msg = self._last_error or f"yt-dlp 退出码 {rc}"
                self.log(f"任务出错：{msg}")
                with self._lock:
                    self.error = msg
                return self._finish("error")
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self.error = str(e)
            self.log(f"引擎异常：{e}")
            return self._finish("error")
        finally:
            self._terminate_proc()

    def _finish(self, state: str) -> str:
        with self._lock:
            self.status = state
            self.speed = 0.0
            self.active = 0
            if state == "done":
                self.eta = 0.0
                self.total = max(self.total, self.done)
                self.done = max(self.done, self.total)
        return state


# ---------------------------------------------------------------------- 工厂

def create_engine(kind: str, url: str, save_dir: str, dest: str,
                  threads: int = 16, sha256: str | None = None):
    """根据链接类型创建对应引擎；不支持的返回 None。"""
    if kind in ("ftp", "magnet", "torrent", "metalink"):
        return Aria2Engine(url, save_dir, dest, threads=threads, sha256=sha256, mirror_label=kind_label(kind))
    if kind == "ytdlp":
        return YtDlpEngine(url, save_dir, dest, sha256=sha256)
    return None
