"""多线程分块下载引擎：断点续传、暂停/继续/取消、节点故障自动切换、SHA-256 校验。"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import socket
import threading
import time
import urllib.request
from collections import deque

from .mirrors import UA, ProbeResult, build_mirror_url, urlopen_auto


class _Canceled(Exception):
    pass


class _Paused(Exception):
    pass


def _short(e: Exception) -> str:
    if isinstance(e, socket.timeout) or isinstance(e, TimeoutError):
        return "读取超时"
    return str(e) or e.__class__.__name__


class DownloadEngine:
    """一次下载会话。

    用法：engine = DownloadEngine(...); status = engine.run()  # 阻塞，在后台线程调用
    控制：engine.pause() / engine.resume() / engine.cancel()
    观察：engine.stats() / engine.drain_logs()
    """

    def __init__(self, url: str, dest: str, mirrors: list[ProbeResult], total: int,
                 chunk_size: int, threads: int, sha256: str | None = None):
        self.url = url
        self.dest = dest
        self.mirrors = list(mirrors)
        self.total = int(total or 0)
        self.chunk_size = max(64 * 1024, int(chunk_size))
        self.req_threads = max(1, int(threads))
        self.expected_sha = (sha256 or "").strip().lower() or None

        self.work = dest + ".ghmdlpart"
        self.state_path = dest + ".ghmdl.json"

        self._lock = threading.Lock()
        self._pause = threading.Event()   # set 表示已暂停
        self._stop = threading.Event()    # set 表示取消/中止
        self._logs: deque[str] = deque(maxlen=600)

        self.status = "idle"              # idle/running/paused/verifying/done/error/canceled
        self.error = ""
        self.done_bytes = 0
        self.inflight_bytes = 0
        self.sha256_actual = ""
        self.speed = 0.0
        self.peak_speed = 0.0
        self.eta: float | None = None
        self.active = 0
        self.threads_used = 0
        self.chunk_count = 0
        self.restored = False
        self.ranged_mode = False
        self.used_mirror = ""

        self._chunks: list[tuple[int, int]] = []
        self._done_chunks: set[int] = set()
        self._dirty = False
        self._ranged: list[ProbeResult] = []
        self._mirror_fails: dict[str, int] = {}
        self._failed = False
        self._fail_reason = ""
        self._shift_log: str | None = None
        self._mirror_weights: list[int] = []
        self._rr_counter = 0
        self._live_speed: dict[str, float] = {}
        self._last_reweight = 0.0
        self._active_sig: tuple = ()

    # ------------------------------------------------------------------ 日志/统计
    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self._logs.append(f"[{ts}] {msg}")

    def drain_logs(self) -> list[str]:
        with self._lock:
            out = list(self._logs)
            self._logs.clear()
        return out

    def stats(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "error": self.error,
                "done": self.done_bytes,
                "inflight": self.inflight_bytes,
                "total": self.total,
                "speed": self.speed,
                "peak": self.peak_speed,
                "eta": self.eta,
                "active": self.active,
                "threads": self.threads_used,
                "chunks": self.chunk_count,
                "done_chunks": len(self._done_chunks),
                "restored": self.restored,
                "ranged": self.ranged_mode,
                "mirror": self.used_mirror,
                "dest": self.dest,
                "sha256_actual": self.sha256_actual,
            }

    # ------------------------------------------------------------------ 控制
    def pause(self) -> None:
        if self.status == "running":
            self._pause.set()
            with self._lock:
                self.status = "paused"
            if self.ranged_mode and os.path.exists(self.work):
                self._save_state()
            self.log("已暂停（已完成分块会保留，可随时继续）")

    def resume(self) -> None:
        if self.status == "paused":
            self._pause.clear()
            with self._lock:
                self.status = "running"
            self.log("继续下载")

    def cancel(self) -> None:
        self._stop.set()
        self._pause.clear()
        self.log("正在取消…")

    # ------------------------------------------------------------------ 主流程
    def run(self) -> str:
        self._ranged = [m for m in self.mirrors if m.ok and m.ranged]
        os.makedirs(os.path.dirname(os.path.abspath(self.dest)), exist_ok=True)
        if self.total > 0 and self._ranged:
            return self._run_chunked()
        return self._run_stream()

    # ------------------------------------------------------------------ 分块模式
    def _build_chunks(self) -> list[tuple[int, int]]:
        chunks = []
        off = 0
        while off < self.total:
            end = min(off + self.chunk_size, self.total) - 1
            chunks.append((off, end))
            off = end + 1
        return chunks

    def _load_state(self, nchunks: int) -> bool:
        try:
            if not (os.path.exists(self.work) and os.path.exists(self.state_path)):
                return False
            with open(self.state_path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if d.get("url") != self.url or d.get("total") != self.total or d.get("chunk_size") != self.chunk_size:
                return False
            if os.path.getsize(self.work) != self.total:
                return False
            self._done_chunks = {i for i in d.get("done", []) if isinstance(i, int) and 0 <= i < nchunks}
            return True
        except Exception:
            return False

    def _save_state(self) -> None:
        try:
            with self._lock:
                done = sorted(self._done_chunks)
                self._dirty = False
            data = {"url": self.url, "total": self.total, "chunk_size": self.chunk_size, "done": done}
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.state_path)
        except Exception:
            pass

    def _cleanup(self) -> None:
        for p in (self.work, self.state_path, self.state_path + ".tmp"):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass

    def _speed_of(self, r: ProbeResult) -> float:
        """节点实时吞吐（EWMA）优先；尚未完成分块时退回下载前测速值。"""
        live = self._live_speed.get(r.name, 0.0)
        return live if live > 0 else max(1.0, r.speed_bps)

    def _recompute_weights(self) -> None:
        """按速度给节点分配整数权重：速度快的节点分到更多分块（多节点并发聚合跑满带宽），
        明显偏慢或连续失败的节点权重置 0（不再分配，仅作重试兜底）。
        下载过程中会用每个分块的实测吞吐（EWMA）持续重算，实现动态流量调度。"""
        if not self._ranged:
            self._mirror_weights = []
            self._active_sig = ()
            return
        speeds = [self._speed_of(r) for r in self._ranged]
        fastest = max(speeds)
        fastest = max(1.0, fastest)
        floor = fastest * 0.15
        eligible = [sp for r, sp in zip(self._ranged, speeds)
                    if sp >= floor and self._mirror_fails.get(r.name, 0) < 2]
        base = min(eligible) if eligible else fastest
        weights: list[int] = []
        for r, sp in zip(self._ranged, speeds):
            fails = self._mirror_fails.get(r.name, 0)
            if len(self._ranged) > 1 and (fails >= 2 or sp < floor):
                weights.append(0)
            else:
                weights.append(max(1, min(16, int(round(max(1.0, sp) / base)))))
        if sum(weights) == 0:
            best = max(range(len(self._ranged)), key=lambda i: speeds[i])
            weights[best] = 1
        self._mirror_weights = weights
        self._active_sig = tuple(m.name for m, w in zip(self._ranged, weights) if w > 0)

    def _pick_mirror(self, attempt: int, exclude: str | None = None) -> ProbeResult:
        """attempt=0 时按实时速度权重轮询分配（多节点并发）；重试时优先轮换到其他节点。"""
        notice = None
        chosen = None
        with self._lock:
            if not self._ranged:
                raise RuntimeError("没有可用节点")
            if len(self._mirror_weights) != len(self._ranged):
                self._recompute_weights()
                self._last_reweight = time.perf_counter()
            now = time.perf_counter()
            if attempt == 0 and now - self._last_reweight >= 1.2:
                self._last_reweight = now
                old_sig = self._active_sig
                self._recompute_weights()
                if len(self._ranged) > 1 and self._active_sig != old_sig:
                    n = len(self._active_sig)
                    self.used_mirror = f"多节点聚合 ×{n}" if n > 1 else (self._active_sig[0] if self._active_sig else self.used_mirror)
                    detail = "、".join(
                        f"{m.name}×{w}" for m, w in zip(self._ranged, self._mirror_weights) if w > 0
                    )
                    notice = f"实时调度更新：{detail}"
            pairs = list(zip(self._ranged, self._mirror_weights))
            active = [(m, w) for m, w in pairs if w > 0] or pairs
            pool = [(m, w) for m, w in active if m.name != exclude] or active
            if attempt == 0:
                total_w = sum(w for _, w in pool)
                x = self._rr_counter % max(1, total_w)
                self._rr_counter += 1
                for m, w in pool:
                    x -= w
                    if x < 0:
                        chosen = m
                        break
                if chosen is None:
                    chosen = pool[-1][0]
            else:
                chosen = pool[attempt % len(pool)][0]
        if notice:
            self.log(notice)
        return chosen

    def _record_mirror_fail(self, name: str) -> None:
        msg = None
        with self._lock:
            if not self._ranged:
                return
            self._mirror_fails[name] = self._mirror_fails.get(name, 0) + 1
            if name in self._live_speed:
                self._live_speed[name] *= 0.5
            if name == self._ranged[0].name and self._mirror_fails[name] >= 3 and len(self._ranged) > 1:
                bad = self._ranged.pop(0)
                self._ranged.append(bad)
                self._mirror_fails[name] = 0
                msg = f"主节点 {name} 连续失败，自动切换首选节点为 {self._ranged[0].name}"
            self._recompute_weights()
        if msg:
            self.log(msg)

    def _rollback(self, n: int) -> None:
        if n <= 0:
            return
        with self._lock:
            self.inflight_bytes = max(0, self.inflight_bytes - n)

    def _fetch_chunk(self, fh, mirror: ProbeResult, start: int, end: int, acct: dict) -> None:
        full = build_mirror_url(mirror.template, self.url)
        t_start = time.perf_counter()
        req = urllib.request.Request(
            full,
            headers={"User-Agent": UA, "Range": f"bytes={start}-{end}", "Accept": "*/*",
                     "Accept-Encoding": "identity"},
        )
        r = urlopen_auto(req, timeout=10.0)
        try:
            status = getattr(r, "status", None) or r.getcode()
            if status != 206:
                raise RuntimeError(f"HTTP {status}（节点未返回分块内容）")
            # 校验 Content-Range 起点
            cr = r.headers.get("Content-Range", "")
            m = re.match(r"bytes\s+(\d+)-", cr)
            if cr and (not m or int(m.group(1)) != start):
                raise RuntimeError(f"Content-Range 不匹配: {cr!r}")
            fh.seek(start)
            pos = start
            while pos <= end:
                if self._stop.is_set():
                    raise _Canceled()
                if self._pause.is_set():
                    raise _Paused()
                b = r.read(min(65536, end + 1 - pos))
                if not b:
                    raise RuntimeError("连接提前中断")
                fh.write(b)
                pos += len(b)
                acct["got"] += len(b)
                with self._lock:
                    self.inflight_bytes += len(b)
            fh.flush()
        finally:
            try:
                r.close()
            except Exception:
                pass
        elapsed = max(1e-3, time.perf_counter() - t_start)
        got_n = acct.get("got") or (end - start + 1)
        inst_speed = got_n / elapsed
        with self._lock:
            old_sp = self._live_speed.get(mirror.name, 0.0)
            self._live_speed[mirror.name] = inst_speed if old_sp <= 0 else (old_sp * 0.6 + inst_speed * 0.4)
            if len(self._ranged) == 1:
                self.used_mirror = mirror.name

    def _chunk_worker(self, q: "queue.Queue[int]", chunks: list[tuple[int, int]]) -> None:
        fh = open(self.work, "r+b")
        acct = {"got": 0}
        try:
            while not self._stop.is_set():
                if self._pause.is_set():
                    time.sleep(0.1)
                    continue
                try:
                    idx = q.get_nowait()
                except queue.Empty:
                    break
                start, end = chunks[idx]
                expect = end - start + 1
                ok = False
                was_paused = False
                max_attempts = max(6, len(self._ranged) * 2)
                last_fail_name: str | None = None
                for attempt in range(max_attempts):
                    if self._stop.is_set() or self._pause.is_set():
                        was_paused = self._pause.is_set()
                        break
                    m = self._pick_mirror(attempt, exclude=last_fail_name)
                    acct["got"] = 0
                    try:
                        self._fetch_chunk(fh, m, start, end, acct)
                        ok = True
                        with self._lock:
                            self._mirror_fails[m.name] = 0
                        break
                    except _Paused:
                        self._rollback(acct["got"])
                        was_paused = True
                        break
                    except _Canceled:
                        self._rollback(acct["got"])
                        break
                    except Exception as e:  # noqa: BLE001
                        self._rollback(acct["got"])
                        last_fail_name = m.name
                        self._record_mirror_fail(m.name)
                        self.log(f"分块 #{idx + 1} 经 {m.name} 失败：{_short(e)}（第 {attempt + 1} 次尝试）")
                        if attempt + 1 >= len(self._ranged) and attempt >= 1:
                            time.sleep(min(2.0, 0.35 * (attempt + 1)))
                        else:
                            time.sleep(0.2)
                if self._stop.is_set():
                    break
                if ok:
                    with self._lock:
                        self._done_chunks.add(idx)
                        self.inflight_bytes = max(0, self.inflight_bytes - expect)
                        self.done_bytes += expect
                        self._dirty = True
                elif was_paused or self._pause.is_set():
                    q.put(idx)  # 暂停：放回队列，恢复后重新下载该块
                else:
                    with self._lock:
                        self._failed = True
                        self._fail_reason = f"分块 #{idx + 1} 多次重试仍失败（所有节点均不可用）"
                    self._stop.set()
                    self.log(self._fail_reason)
                    break
        finally:
            try:
                fh.close()
            except Exception:
                pass

    def _run_chunked(self) -> str:
        self.ranged_mode = True
        self._chunks = self._build_chunks()
        self.chunk_count = len(self._chunks)

        restored = self._load_state(self.chunk_count)
        if restored:
            self.restored = True
            self.log(f"发现未完成的任务，断点续传：已完成 {len(self._done_chunks)}/{self.chunk_count} 块")
            with open(self.work, "r+b") as f:
                f.truncate(self.total)
        else:
            self._done_chunks = set()
            with open(self.work, "wb") as f:
                f.truncate(self.total)
            self._dirty = True
            self._save_state()

        self.done_bytes = sum(e - s + 1 for i, (s, e) in enumerate(self._chunks) if i in self._done_chunks)

        q: "queue.Queue[int]" = queue.Queue()
        for i in range(self.chunk_count):
            if i not in self._done_chunks:
                q.put(i)
        pending = q.qsize()
        nthreads = max(1, min(self.req_threads, pending or 1))
        self.threads_used = nthreads

        with self._lock:
            self.status = "running"
            self._recompute_weights()
            weights = list(zip(self._ranged, self._mirror_weights))
        self.used_mirror = self._ranged[0].name
        if len(self._ranged) > 1:
            active_pairs = [(m, w) for m, w in weights if w > 0]
            idle = [m.name for m, w in weights if w <= 0]
            agg_n = len(active_pairs)
            if agg_n > 1:
                self.used_mirror = f"多节点聚合 ×{agg_n}"
            weight_txt = "、".join(f"{m.name}×{w}" for m, w in active_pairs)
            extra = f"；低速/失败节点暂不首轮分配：{'、'.join(idle)}" if idle else ""
            self.log(
                f"极速分块模式：{self.chunk_count} 块 × {self.chunk_size / 1024 / 1024:.2f} MB，"
                f"{nthreads} 线程，{len(active_pairs)} 个节点并发聚合（按实时速度动态调度）：{weight_txt}{extra}"
            )
        else:
            self.log(
                f"分块模式：{self.chunk_count} 块 × {self.chunk_size / 1024 / 1024:.2f} MB，"
                f"{nthreads} 线程，首选节点 {self._ranged[0].name}（{self._ranged[0].speed_text}）"
            )

        if pending == 0:
            # 已全部完成，直接进入校验
            return self._finalize()

        workers = [
            threading.Thread(target=self._chunk_worker, args=(q, self._chunks), name=f"ghmdl-{i}", daemon=True)
            for i in range(nthreads)
        ]
        for w in workers:
            w.start()

        t0 = time.perf_counter()
        last_t = t0
        last_b = self.done_bytes
        last_save = t0
        while any(w.is_alive() for w in workers):
            time.sleep(0.25)
            now = time.perf_counter()
            with self._lock:
                cur = self.done_bytes + self.inflight_bytes
                active = sum(1 for w in workers if w.is_alive())
                self.active = active
            dt = now - last_t
            if dt >= 0.25:
                inst = max(0.0, (cur - last_b) / dt)
                self.speed = inst if self.speed <= 0 else self.speed * 0.55 + inst * 0.45
                self.peak_speed = max(self.peak_speed, self.speed)
                if cur < self.total and self.speed > 1024 and not self._pause.is_set():
                    self.eta = (self.total - cur) / self.speed
                elif cur >= self.total:
                    self.eta = 0.0
                last_t, last_b = now, cur
                sl = self._shift_log
                self._shift_log = None
            if sl:
                self.log(sl)
            if self._pause.is_set():
                self.speed = 0.0
                self.eta = None
            if self._dirty and now - last_save >= 1.0:
                self._save_state()
                last_save = now

        for w in workers:
            w.join(timeout=1.0)

        if self._failed:
            self._save_state()
            with self._lock:
                self.status = "error"
                self.error = self._fail_reason or "下载失败"
                self.active = 0
            return "error"
        if self._stop.is_set():
            with self._lock:
                self.status = "canceled"
                self.active = 0
            self._cleanup()
            return "canceled"
        return self._finalize()

    # ------------------------------------------------------------------ 单流模式（不支持分块时）
    def _run_stream(self) -> str:
        self.ranged_mode = False
        ok_mirrors = [m for m in self.mirrors if m.ok] or [m for m in self.mirrors if m.ok]
        if not ok_mirrors:
            with self._lock:
                self.status = "error"
                self.error = "没有可用节点"
            return "error"
        mirror = ok_mirrors[0]
        self.used_mirror = mirror.name
        self.threads_used = 1
        self.active = 1
        self.chunk_count = 1
        with self._lock:
            self.status = "running"
        self.log(f"单流模式（节点不支持分块或大小未知）：使用 {mirror.name}")
        full = build_mirror_url(mirror.template, self.url)
        r = None
        try:
            req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept": "*/*"})
            r = urlopen_auto(req, timeout=20.0)
            status = getattr(r, "status", None) or r.getcode()
            if status not in (200, 206):
                raise RuntimeError(f"HTTP {status}")
            cl = r.headers.get("Content-Length")
            if self.total <= 0 and cl and cl.isdigit():
                self.total = int(cl)
            if os.path.exists(self.work):
                try:
                    os.remove(self.work)
                except OSError:
                    pass
            t0 = time.perf_counter()
            last_t = t0
            last_b = 0
            with open(self.work, "wb") as f:
                while True:
                    if self._stop.is_set():
                        raise _Canceled()
                    while self._pause.is_set() and not self._stop.is_set():
                        time.sleep(0.1)
                    if self._stop.is_set():
                        raise _Canceled()
                    try:
                        b = r.read(131072)
                    except (socket.timeout, TimeoutError):
                        continue
                    if not b:
                        break
                    f.write(b)
                    with self._lock:
                        self.done_bytes += len(b)
                    now = time.perf_counter()
                    if now - last_t >= 0.25:
                        inst = (self.done_bytes - last_b) / (now - last_t)
                        self.speed = inst if self.speed <= 0 else self.speed * 0.55 + inst * 0.45
                        self.peak_speed = max(self.peak_speed, self.speed)
                        if self.total > 0 and self.speed > 1024:
                            self.eta = (self.total - self.done_bytes) / self.speed
                        last_t, last_b = now, self.done_bytes
            if self.total > 0 and self.done_bytes != self.total:
                raise RuntimeError(f"大小不符：收到 {self.done_bytes} 字节，期望 {self.total}")
            if self.total <= 0:
                self.total = self.done_bytes
            return self._finalize()
        except _Canceled:
            with self._lock:
                self.status = "canceled"
                self.active = 0
            self._cleanup()
            return "canceled"
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self.status = "error"
                self.error = _short(e)
                self.active = 0
            self.log(f"单流下载失败：{_short(e)}")
            return "error"
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:
                    pass

    # ------------------------------------------------------------------ 收尾
    def _finalize(self) -> str:
        with self._lock:
            self.status = "verifying"
            self.active = 0
        try:
            actual = os.path.getsize(self.work)
            if self.total > 0 and actual != self.total:
                raise RuntimeError(f"文件大小校验失败：{actual} != {self.total}")
            if self.expected_sha:
                self.log("正在进行 SHA-256 校验…")
                h = hashlib.sha256()
                with open(self.work, "rb") as f:
                    while True:
                        b = f.read(4 * 1024 * 1024)
                        if not b:
                            break
                        h.update(b)
                digest = h.hexdigest().lower()
                self.sha256_actual = digest
                if digest != self.expected_sha:
                    raise RuntimeError(f"SHA-256 不匹配：本地 {digest}，期望 {self.expected_sha}")
                self.log(f"SHA-256 校验通过：{digest}")
            os.replace(self.work, self.dest)
            for p in (self.state_path, self.state_path + ".tmp"):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    pass
            with self._lock:
                self.done_bytes = self.total
                self.inflight_bytes = 0
                self.eta = 0.0
                self.status = "done"
            return "done"
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self.status = "error"
                self.error = _short(e)
            self.log(f"收尾校验失败：{_short(e)}")
            return "error"
