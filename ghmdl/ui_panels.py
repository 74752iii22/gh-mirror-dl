"""GHMirrorDL 复合面板（v1.0.2）：节点列表、Release 文件列表、可折叠日志、滚动容器。"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from .ui_theme import (
    ACCENT, ACCENT_DARK, ACCENT_DIM, ACCENT_SOFT, BG, BORDER, DIM, FG, GREEN, MUTED, RED,
    RED_SOFT, SURFACE, SURFACE_2, SURFACE_HOVER, TEXT, TRACK, YELLOW, YELLOW_SOFT, F,
    _ease_out, _mix, _round_rect, draw_glyph, parent_bg, short_text, sp,
)

_FONT_CACHE: dict = {}


def _font(font_tuple) -> tkfont.Font:
    f = _FONT_CACHE.get(font_tuple)
    if f is None:
        f = tkfont.Font(font=font_tuple)
        _FONT_CACHE[font_tuple] = f
    return f


def _trim(text: str, font_tuple, max_px: int) -> str:
    s = text or ""
    if max_px <= sp(20):
        return ""
    f = _font(font_tuple)
    if f.measure(s) <= max_px:
        return s
    # 优先保留扩展名（中间省略）
    lo, hi = 1, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        head = max(1, mid - 5)
        cand = s[:head] + "…" + s[-(mid - head):] if mid > head else s[:mid] + "…"
        if f.measure(cand) <= max_px:
            lo = mid
        else:
            hi = mid - 1
    mid = max(1, lo)
    head = max(1, mid - 5)
    return s[:head] + "…" + s[-(mid - head):] if mid > head else s[:mid] + "…"


class NodeList(tk.Canvas):
    """自绘镜像节点列表：状态圆点、徽标、延迟、速度文字与动画速度条；支持滚轮滚动。"""

    ROW_H = 46

    def __init__(self, parent, height: int = 392, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self._row_h = sp(self.ROW_H)
        self._h = sp(height)
        super().__init__(parent, height=self._h, bg=self._bgp, highlightthickness=0, bd=0)
        self.items: list[dict] = []
        self.max_speed = 0.0
        self._scroll = 0.0
        self._hover = -1
        self._anim = 1.0
        self._anim_id = None
        self._cw = 0
        self.bind("<Configure>", self._on_conf)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._cwheel(-1))
        self.bind("<Button-5>", lambda e: self._cwheel(1))
        self._draw()

    # ---------------------------------------------------------------- 数据
    def set_pending(self, names: list[str]):
        self.items = [{"name": n, "state": "pending"} for n in names]
        self.max_speed = 0.0
        self._scroll = 0.0
        self._hover = -1
        self._anim = 1.0
        self._draw()

    def clear(self):
        self.items = []
        self._scroll = 0.0
        self._hover = -1
        self._draw()

    def upsert_result(self, r):
        item = None
        for it in self.items:
            if it.get("name") == r.name:
                item = it
                break
        if item is None:
            item = {"name": r.name}
            self.items.append(item)
        item.update({
            "state": "ok" if r.ok else "bad",
            "speed_bps": float(r.speed_bps or 0.0),
            "latency_ms": float(r.latency_ms or 0.0),
            "ranged": bool(r.ranged),
            "error": r.error or "",
            "total": int(r.total or 0),
        })
        if r.ok:
            self.max_speed = max(self.max_speed, float(r.speed_bps or 0.0))
        elif self.items and all(i.get("state") == "bad" for i in self.items):
            self.max_speed = 0.0
        self._start_anim()
        self._draw()

    def set_ranked(self, ranked):
        items = []
        best_marked = False
        for r in ranked:
            rank = ""
            if r.ok:
                if not best_marked:
                    rank = "首选"
                    best_marked = True
                else:
                    rank = "备选"
                if not r.ranged and rank == "首选":
                    rank = "单流"
            else:
                rank = "失败"
            items.append({
                "name": r.name,
                "state": "ok" if r.ok else "bad",
                "speed_bps": float(r.speed_bps or 0.0),
                "latency_ms": float(r.latency_ms or 0.0),
                "ranged": bool(r.ranged),
                "error": r.error or "",
                "total": int(r.total or 0),
                "rank": rank,
            })
        self.items = items
        ok_speeds = [i["speed_bps"] for i in self.items if i["state"] == "ok"]
        self.max_speed = max(ok_speeds) if ok_speeds else 0.0
        self._scroll = 0.0
        self._hover = -1
        self._anim = 0.0
        self._start_anim()
        self._draw()

    def _target_bar(self, it: dict) -> float:
        if it.get("state") != "ok" or self.max_speed <= 0:
            return 0.0
        return max(0.04, min(1.0, it.get("speed_bps", 0.0) / self.max_speed))

    def _start_anim(self):
        if self._anim_id is not None:
            return
        self._step_anim()

    def _step_anim(self):
        if self._anim < 1.0:
            self._anim = min(1.0, self._anim + 0.07)
            self._draw()
            try:
                self._anim_id = self.after(18, self._step_anim)
            except Exception:
                self._anim_id = None
        else:
            self._anim_id = None
            self._draw()

    # ---------------------------------------------------------------- 事件
    def _on_conf(self, e):
        self._cw = e.width
        self._clamp_scroll()
        self._draw()

    def _max_scroll(self) -> float:
        return max(0.0, len(self.items) * self._row_h - self._h)

    def _clamp_scroll(self):
        self._scroll = max(0.0, min(self._max_scroll(), self._scroll))

    def _on_wheel(self, e):
        delta = -1 if getattr(e, "delta", 0) > 0 else 1
        self._cwheel(delta)
        return "break"

    def _wheel(self, direction: int):
        if self._max_scroll() <= 0:
            return "break"
        self._scroll += direction * self._row_h * 0.8
        self._clamp_scroll()
        self._draw()
        return "break"

    def _index_at(self, y: float) -> int:
        idx = int((y + self._scroll) // self._row_h)
        return idx if 0 <= idx < len(self.items) else -1

    def _on_motion(self, e):
        idx = self._index_at(e.y)
        if idx != self._hover:
            self._hover = idx
            self.configure(cursor="hand2" if (0 <= idx < len(self.items)) else "")
            self._draw()

    def _on_leave(self, _e=None):
        if self._hover != -1:
            self._hover = -1
            self.configure(cursor="")
            self._draw()

    # ---------------------------------------------------------------- 绘制
    def _draw(self):
        self.delete("all")
        w = self._cw or self.winfo_width()
        if w <= 4:
            w = max(4, self.winfo_reqwidth())
        h = self._h
        if not self.items:
            self.create_text(w / 2, h / 2, text="暂无节点数据", fill=DIM, font=F(9.4))
            return
        f_name = F(9.8, "bold")
        f_sub = F(8.4)
        f_badge = F(7.8, "bold")
        f_speed = F(10.0, "bold")
        badge_font = _font(f_badge)
        row_h = self._row_h
        anim = _ease_out(self._anim)
        for i, it in enumerate(self.items):
            y = i * row_h - self._scroll
            if y + row_h < 0 or y > h:
                continue
            state = it.get("state", "pending")
            hovered = (i == self._hover)
            if hovered:
                _round_rect(self, sp(4), y + sp(2), w - sp(4), y + row_h - sp(2), sp(10),
                            fill=SURFACE_2, outline="")
            cy = y + row_h / 2
            # 状态圆点
            if state == "ok":
                dot_col = GREEN
            elif state == "bad":
                dot_col = RED
            else:
                dot_col = "#c2cedd"
            self.create_oval(sp(16), cy - sp(4), sp(24), cy + sp(4), fill=dot_col, outline="")
            # 名称
            name_col = TEXT if state != "bad" else MUTED
            name = it.get("name", "")
            right_reserve = sp(150)
            nf_trim = _trim(name, f_name, max(sp(60), w - sp(40) - right_reserve))
            name_x = sp(36)
            self.create_text(name_x, cy - sp(8), text=nf_trim, fill=name_col, font=f_name, anchor="w")
            nw = _font(f_name).measure(nf_trim)
            # 徽标
            rank = it.get("rank") or ("等待测速" if state == "pending" else ("失败" if state == "bad" else "可用"))
            if state == "ok" and rank == "首选":
                bbg, bfg = ACCENT_SOFT, ACCENT_DARK
            elif state == "ok":
                bbg, bfg = SURFACE_2 if not hovered else SURFACE, MUTED
            elif state == "bad":
                bbg, bfg = RED_SOFT, RED
            else:
                bbg, bfg = SURFACE_2, DIM
            bw = badge_font.measure(rank) + sp(14)
            bh = sp(18)
            bx = name_x + nw + sp(8)
            if bx + bw < w - right_reserve + sp(20):
                _round_rect(self, bx, cy - sp(8) - bh / 2, bx + bw, cy - sp(8) + bh / 2, bh / 2,
                            fill=bbg, outline=bbg)
                self.create_text(bx + bw / 2, cy - sp(8), text=rank, fill=bfg, font=f_badge)
            # 副标题
            if state == "ok":
                mode = "分块" if it.get("ranged") else "单流"
                sub = f"{mode} · 延迟 {it.get('latency_ms', 0):.0f} ms"
                sub_col = MUTED
            elif state == "pending":
                sub = "正在并发实测速度与内容合法性…"
                sub_col = DIM
            else:
                sub = f"不可用 · {it.get('error') or '未知错误'}"
                sub_col = DIM
            sub = _trim(sub, f_sub, max(sp(60), w - sp(40) - right_reserve))
            self.create_text(name_x, cy + sp(10), text=sub, fill=sub_col, font=f_sub, anchor="w")
            # 右侧测速值
            speed_x = w - sp(16)
            if state == "ok":
                sp_bps = it.get("speed_bps", 0.0)
                sp_txt = f"{sp_bps / 1024 / 1024:.2f} MB/s" if sp_bps >= 1024 * 1024 else f"{sp_bps / 1024:.0f} KB/s"
                self.create_text(speed_x, cy - sp(8), text=sp_txt,
                                 fill=ACCENT_DARK if rank == "首选" else FG, font=f_speed, anchor="e")
            elif state == "bad":
                self.create_text(speed_x, cy - sp(8), text="—", fill=DIM, font=f_speed, anchor="e")
            else:
                self.create_text(speed_x, cy - sp(8), text="测速中", fill=DIM, font=F(8.6), anchor="e")
            # 速度条
            bar_w = sp(116)
            bx1 = w - sp(16) - bar_w
            by1 = cy + sp(6)
            bar_h = sp(5)
            _round_rect(self, bx1, by1, bx1 + bar_w, by1 + bar_h, bar_h / 2, fill=TRACK, outline=TRACK)
            ratio = self._target_bar(it) * anim if state == "ok" else 0.0
            if ratio > 0.01:
                fw = max(bar_h, bar_w * ratio)
                _round_rect(self, bx1, by1, bx1 + fw, by1 + bar_h, bar_h / 2,
                            fill=ACCENT if rank == "首选" else ACCENT_DIM, outline="")
        # 滚动条
        if self._max_scroll() > 0:
            track_x = w - sp(3)
            thumb_h = max(sp(26), h * h / (len(self.items) * row_h))
            max_s = self._max_scroll()
            off = (h - thumb_h) * (self._scroll / max_s) if max_s > 0 else 0
            _round_rect(self, track_x, off, track_x + sp(3), off + thumb_h, sp(1.5),
                        fill="#cdd8e6", outline="")


class CollapsibleLog(tk.Frame):
    """可折叠运行日志抽屉：点击标题展开/收起，带高度缓动动画与自动滚动。"""

    def __init__(self, parent, bg: str | None = None, max_lines: int = 600):
        self._bgp = bg or parent_bg(parent)
        super().__init__(parent, bg=self._bgp)
        self.max_lines = max_lines
        self.lines: list[str] = []
        self.expanded = False
        self._cur_h = 0
        self._target_h = 0
        self._anim_id = None
        self._target_px = sp(168)

        self._header = tk.Frame(self, bg=self._bgp, cursor="hand2")
        self._header.pack(fill="x")
        self._chev = tk.Canvas(self._header, width=sp(16), height=sp(16), bg=self._bgp,
                               highlightthickness=0, bd=0, cursor="hand2")
        self._chev.pack(side="left")
        self._title = tk.Label(self._header, text="运行日志", bg=self._bgp, fg=MUTED,
                               font=F(8.8, "bold"), cursor="hand2")
        self._title.pack(side="left", padx=(sp(4), 0))
        self._count = tk.Label(self._header, text="", bg=self._bgp, fg=DIM, font=F(8.4), cursor="hand2")
        self._count.pack(side="left", padx=(sp(8), 0))
        self._hint = tk.Label(self._header, text="展开", bg=self._bgp, fg=DIM, font=F(8.4), cursor="hand2")
        self._hint.pack(side="right")
        for w in (self._header, self._chev, self._title, self._count, self._hint):
            w.bind("<Button-1>", lambda e: self.toggle())

        self._cwrap = tk.Frame(self, bg=SURFACE_2, height=0)
        self._cwrap.pack(fill="x", pady=(sp(4), 0))
        self._cwrap.pack_propagate(False)
        self._cwrap.grid_propagate(False)
        self.text = tk.Text(self._cwrap, bg=SURFACE_2, fg=MUTED, font=F(8.5, mono=True),
                            relief="flat", bd=0, highlightthickness=0, wrap="word",
                            padx=sp(12), pady=sp(8), insertbackground=ACCENT, selectbackground=ACCENT_SOFT,
                            selectforeground=TEXT, state="disabled", height=1)
        self.text.pack(fill="both", expand=True)
        self._draw_chev()

    def _draw_chev(self):
        self._chev.delete("all")
        draw_glyph(self._chev, "chevron_down" if self.expanded else "chevron_right",
                   sp(8), sp(8), sp(5.2), MUTED, width=sp(1.6))

    def toggle(self, expand: bool | None = None):
        new = (not self.expanded) if expand is None else bool(expand)
        if new == self.expanded and self._target_h in (0, self._target_px):
            if new and self._cur_h != self._target_px:
                pass
            else:
                return
        self.expanded = new
        self._target_h = self._target_px if new else 0
        self._hint.configure(text="收起" if new else "展开")
        self._draw_chev()
        self._animate()
        if new:
            try:
                self.text.see("end")
            except Exception:
                pass

    def _animate(self):
        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None
        self._step()

    def _step(self):
        diff = self._target_h - self._cur_h
        if abs(diff) <= 2:
            self._cur_h = self._target_h
            self._anim_id = None
        else:
            self._cur_h += diff * 0.32
            self._anim_id = self.after(15, self._step)
        try:
            self._cwrap.configure(height=max(0, int(self._cur_h)))
        except Exception:
            pass
        if self._anim_id is None and self.expanded:
            try:
                self.text.see("end")
            except Exception:
                pass

    def append(self, line: str):
        line = (line or "").rstrip("\n")
        self.lines.append(line)
        if len(self.lines) > self.max_lines:
            self.lines = self.lines[-self.max_lines:]
            try:
                self.text.configure(state="normal")
                self.text.delete("1.0", "2.0")
            except Exception:
                pass
        try:
            self.text.configure(state="normal")
            self.text.insert("end", line + "\n")
            if int(self.text.index("end-1c").split(".")[0]) > self.max_lines + 5:
                self.text.delete("1.0", "2.0")
            if self.expanded:
                self.text.see("end")
            self.text.configure(state="disabled")
        except Exception:
            pass
        try:
            self._count.configure(text=f"{len(self.lines)} 行")
        except Exception:
            pass

    def clear(self):
        self.lines = []
        try:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.configure(state="disabled")
            self._count.configure(text="")
        except Exception:
            pass


class AssetList(tk.Canvas):
    """Release 附件列表：每行显示文件图标、文件名、大小与下载按钮，悬浮高亮，超出 3 行可滚动。"""

    ROW_H = 46

    def __init__(self, parent, on_click, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self._row_h = sp(self.ROW_H)
        self._max_rows = 3
        super().__init__(parent, height=self._row_h, bg=self._bgp, highlightthickness=0, bd=0,
                         cursor="hand2")
        self._on_click = on_click
        self.items: list = []
        self._scroll = 0
        self._hover = -1
        self._cw = 0
        self.bind("<Configure>", self._on_conf)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click_evt)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._cwheel(-1))
        self.bind("<Button-5>", lambda e: self._cwheel(1))

    def set_assets(self, assets: list):
        self.items = list(assets or [])
        self._scroll = 0
        self._hover = -1
        rows = max(1, min(self._max_rows, len(self.items)))
        self.configure(height=rows * self._row_h)
        self._draw()

    def clear(self):
        self.items = []
        self._scroll = 0
        self._hover = -1
        self.configure(height=self._row_h)
        self._draw()

    def _on_conf(self, e):
        self._cw = e.width
        self._draw()

    def _max_scroll(self) -> int:
        return max(0, len(self.items) - self._max_rows)

    def _on_wheel(self, e):
        delta = -1 if getattr(e, "delta", 0) > 0 else 1
        self._cwheel(delta)
        return "break"

    def _wheel(self, direction: int):
        if self._max_scroll() <= 0:
            return "break"
        self._scroll = max(0, min(self._max_scroll(), self._scroll + direction))
        self._draw()
        return "break"

    def _index_at(self, y: float) -> int:
        idx = int(y // self._row_h) + self._scroll
        return idx if 0 <= idx < len(self.items) else -1

    def _on_motion(self, e):
        idx = self._index_at(e.y)
        if idx != self._hover:
            self._hover = idx
            self._draw()

    def _on_leave(self, _e=None):
        if self._hover != -1:
            self._hover = -1
            self._draw()

    def _on_click_evt(self, e):
        idx = self._index_at(e.y)
        if 0 <= idx < len(self.items):
            self._on_click(self.items[idx])

    def _draw(self):
        self.delete("all")
        w = self._cw or self.winfo_width()
        if w <= 4:
            w = max(4, self.winfo_reqwidth())
        if not self.items:
            self.create_text(w / 2, self._row_h / 2, text="没有可下载的附件", fill=DIM, font=F(9.0))
            return
        row_h = self._row_h
        f_name = F(9.7, "bold")
        f_size = F(8.3)
        f_btn = F(8.4, "bold")
        btn_font = _font(f_btn)
        for vis, idx in enumerate(range(self._scroll, min(len(self.items), self._scroll + self._max_rows))):
            a = self.items[idx]
            y = vis * row_h
            hovered = idx == self._hover
            if hovered:
                _round_rect(self, sp(4), y + sp(2), w - sp(4), y + row_h - sp(2), sp(10),
                            fill=SURFACE_2, outline="")
            # 文件图标块
            ix, iy = sp(12), y + (row_h - sp(32)) / 2
            _round_rect(self, ix, iy, ix + sp(32), iy + sp(32), sp(8),
                        fill=ACCENT_SOFT if not hovered else _mix(ACCENT_SOFT, ACCENT, 0.08),
                        outline="")
            draw_glyph(self, "file", ix + sp(16), iy + sp(16), sp(7.2), ACCENT_DARK, width=sp(1.5))
            # 右侧下载按钮
            btn_w, btn_h = sp(64), sp(26)
            bx2 = w - sp(12)
            bx1 = bx2 - btn_w
            by1 = y + (row_h - btn_h) / 2
            _round_rect(self, bx1, by1, bx2, by1 + btn_h, btn_h / 2,
                        fill=ACCENT if hovered else ACCENT_SOFT, outline="")
            self.create_text((bx1 + bx2) / 2, by1 + btn_h / 2, text="下载", fill="#ffffff" if hovered else ACCENT_DARK,
                             font=f_btn)
            # 文件名与大小
            name = getattr(a, "name", str(a.get("name", "")) if isinstance(a, dict) else "")
            size_txt = getattr(a, "size_text", "") or ""
            tx = ix + sp(32) + sp(12)
            max_w = max(sp(40), bx1 - tx - sp(12))
            self.create_text(tx, y + sp(15), text=_trim(name, f_name, max_w), fill=TEXT, font=f_name, anchor="w")
            self.create_text(tx, y + sp(31), text=size_txt or "大小未知", fill=MUTED, font=f_size, anchor="w")
            if idx < len(self.items) - 1:
                sep_y = y + row_h - 1
                self.create_line(sp(12), sep_y, w - sp(12), sep_y, fill=_mix(BORDER, SURFACE, 0.35))
        if self._max_scroll() > 0:
            th = max(sp(18), (self._max_rows / len(self.items)) * (self._max_rows * row_h - sp(8)))
            span = self._max_rows * row_h - sp(8) - th
            off = sp(4) + (span * self._scroll / self._max_scroll() if self._max_scroll() else 0)
            _round_rect(self, w - sp(5), off, w - sp(2), off + th, sp(1.5),
                        fill="#cdd8e6", outline="")


class ScrollFrame(tk.Frame):
    """纵向滚动容器：用于设置页，支持鼠标滚轮与内部动态内容。"""

    def __init__(self, parent, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        super().__init__(parent, bg=self._bgp)
        self.canvas = tk.Canvas(self, bg=self._bgp, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=self._bgp)
        self._cwin = self.canvas.create_window(0, 0, anchor="nw", window=self.inner)
        self._cwheel_bound: set[int] = set()
        self.canvas.bind("<Configure>", self._on_canvas)
        self.inner.bind("<Configure>", self._on_inner)
        self.bind("<Enter>", lambda e: self._bind_wheel_tree())
        self._bind_wheel_widget(self)

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._cwin, width=e.width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_inner(self, _e=None):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.itemconfigure(self._cwin, width=max(1, self.canvas.winfo_width()))
        except Exception:
            pass

    def scroll_to_top(self):
        try:
            self.canvas.yview_moveto(0.0)
        except Exception:
            pass

    def scroll_to_bottom(self):
        try:
            self.canvas.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _bind_wheel_widget(self, w):
        if id(w) in self._cwheel_bound:
            return
        self._cwheel_bound.add(id(w))
        if isinstance(w, (tk.Text, tk.Listbox)):
            return
        try:
            w.bind("<MouseWheel>", self._on_wheel, add="+")
            w.bind("<Button-4>", lambda e: self._on_wheel_linux(-1), add="+")
            w.bind("<Button-5>", lambda e: self._on_wheel_linux(1), add="+")
        except Exception:
            pass

    def _bind_wheel_tree(self):
        def walk(w):
            self._bind_wheel_widget(w)
            for c in w.winfo_children():
                walk(c)
        walk(self)

    def bind_wheel_tree(self):
        self._bind_wheel_tree()

    def _on_wheel(self, e):
        if not self.winfo_ismapped():
            return "break"
        try:
            _, y = self.winfo_pointerxy()
            top = self.winfo_rooty()
            bottom = top + self.winfo_height()
            if not (top <= y <= bottom):
                return "break"
        except Exception:
            pass
        delta = -1 if getattr(e, "delta", 0) > 0 else 1
        try:
            self.canvas.yview_scroll(delta * 3, "units")
        except Exception:
            pass
        return "break"

    def _on_wheel_linux(self, direction: int):
        if not self.winfo_ismapped():
            return "break"
        try:
            _, y = self.winfo_pointerxy()
            top = self.winfo_rooty()
            bottom = top + self.winfo_height()
            if not (top <= y <= bottom):
                return "break"
        except Exception:
            pass
        try:
            self.canvas.yview_scroll(direction * 3, "units")
        except Exception:
            pass
        return "break"
