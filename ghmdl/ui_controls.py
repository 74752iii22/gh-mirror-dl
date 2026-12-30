"""GHMirrorDL 自绘控件（v1.0.2 浅色柔雾主题）：按钮、开关、输入框、卡片、进度条、顶部导航、提示条。"""
from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import font as tkfont

from .ui_theme import (
    ACCENT, ACCENT_DARK, ACCENT_HI, ACCENT_SOFT, BG, BORDER, BORDER_HI, DIM, FG, GREEN,
    INPUT_BG, MUTED, RED, RED_SOFT, SHADOW, SURFACE, SURFACE_2, SURFACE_HOVER, TEXT,
    TRACK, VIOLET, WHITE, YELLOW, F, _ease_in_out, _ease_out, _mix, _round_rect,
    draw_glyph, parent_bg, sp,
)


class RButton(tk.Canvas):
    """圆角按钮：悬停/按压颜色平滑过渡，支持主按钮、次按钮、幽灵、柔和与危险样式。"""

    def __init__(self, parent, text: str = "", command=None, kind: str = "primary",
                 icon: str | None = None, width: int | None = None, height: int = 36,
                 font_size: float = 9.4, bg: str | None = None, radius: int | None = None,
                 padx: int = 14):
        self._bgp = bg or parent_bg(parent)
        h = sp(height)
        self._fixed_w = sp(width) if width else None
        self._h = h
        self._font_size = font_size
        self._padx = sp(padx)
        self._radius = sp(radius) if radius is not None else h / 2
        self._kind = kind
        self._icon = icon
        self._text = text
        self._command = command
        self._hover = 0.0
        self._hover_target = 0.0
        self._pressed = False
        self._enabled = True
        self._anim_id = None
        w = self._fixed_w or self._auto_width()
        super().__init__(parent, width=w, height=h, bg=self._bgp, highlightthickness=0, bd=0,
                         cursor="hand2")
        self._font = F(font_size, "bold" if kind == "primary" else "normal")
        self._measure_font = tkfont.Font(font=self._font)
        self._cw = w
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _auto_width(self) -> int:
        try:
            mf = tkfont.Font(font=F(self._font_size, "bold" if self._kind == "primary" else "normal"))
            tw = mf.measure(self._text or "")
        except Exception:
            tw = sp(len(self._text or "") * 10)
        iw = sp(17) if self._icon else 0
        gap = sp(6) if (self._icon and self._text) else 0
        return max(sp(34), tw + iw + gap + self._padx * 2)

    def _palette(self):
        k = self._kind
        if not self._enabled:
            return SURFACE_2, SURFACE_2, SURFACE_2, DIM, BORDER
        if k == "primary":
            return ACCENT, ACCENT_HI, ACCENT_DARK, WHITE, ACCENT
        if k == "secondary":
            return SURFACE, SURFACE_2, TRACK, TEXT, BORDER
        if k == "soft":
            return ACCENT_SOFT, _mix(ACCENT_SOFT, ACCENT, 0.10), _mix(ACCENT_SOFT, ACCENT, 0.20), ACCENT_DARK, ACCENT_SOFT
        if k == "danger":
            return RED_SOFT, _mix(RED_SOFT, RED, 0.10), _mix(RED_SOFT, RED, 0.20), RED, RED_SOFT
        if k == "success":
            return "#e2efeb", _mix("#e2efeb", GREEN, 0.10), _mix("#e2efeb", GREEN, 0.20), GREEN, "#e2efeb"
        # ghost
        return self._bgp, SURFACE_2, TRACK, MUTED, self._bgp

    def _on_enter(self, _e=None):
        if not self._enabled:
            return
        self._hover_target = 1.0
        self._animate()

    def _on_leave(self, _e=None):
        self._hover_target = 0.0
        self._pressed = False
        self._animate()

    def _on_press(self, _e=None):
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _on_release(self, e=None):
        if not self._enabled:
            return
        was = self._pressed
        self._pressed = False
        self._draw()
        if was and e is not None:
            try:
                inside = 0 <= e.x <= self._cw and 0 <= e.y <= self._h
            except Exception:
                inside = False
            if inside and self._command:
                self._command()

    def _animate(self):
        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None
        self._step()

    def _step(self):
        diff = self._hover_target - self._hover
        if abs(diff) < 0.03:
            self._hover = self._hover_target
            self._anim_id = None
            self._draw()
            return
        self._hover += diff * 0.28
        self._draw()
        try:
            self._anim_id = self.after(16, self._step)
        except Exception:
            self._anim_id = None

    def _draw(self):
        self.delete("all")
        w, h = self._cw, self._h
        bg, hov, prs, fg, outline = self._palette()
        cur = _mix(bg, hov, self._hover)
        if self._pressed and self._enabled:
            cur = _mix(cur, prs, 0.65)
        r = min(self._radius, h / 2, w / 2)
        if outline and outline != cur:
            _round_rect(self, 1, 1, w - 1, h - 1, r, fill=cur, outline=outline, width=1)
        else:
            _round_rect(self, 0, 0, w, h, r, fill=cur, outline=cur)
        cx, cy = w / 2, h / 2
        txt = self._text or ""
        if self._icon and not txt:
            draw_glyph(self, self._icon, cx, cy, sp(8.4), fg)
        elif self._icon and txt:
            tw = self._measure_font.measure(txt)
            total = sp(16) + sp(6) + tw
            x0 = cx - total / 2
            draw_glyph(self, self._icon, x0 + sp(8), cy, sp(7.2), fg)
            self.create_text(x0 + sp(16) + sp(6), cy, text=txt, fill=fg, font=self._font, anchor="w")
        elif txt:
            self.create_text(cx, cy, text=txt, fill=fg, font=self._font)

    def set_enabled(self, enabled: bool):
        enabled = bool(enabled)
        if enabled == self._enabled:
            return
        self._enabled = enabled
        self._hover_target = 0.0
        self._hover = 0.0
        self._pressed = False
        try:
            self.configure(cursor="hand2" if enabled else "")
        except Exception:
            pass
        self._draw()

    def set_text(self, text: str):
        if text == self._text:
            return
        self._text = text
        if not self._fixed_w:
            nw = self._auto_width()
            if nw != self._cw:
                self._cw = nw
                self.configure(width=nw)
        self._draw()

    def set_icon(self, icon: str | None):
        self._icon = icon
        self._draw()


class PillLabel(tk.Canvas):
    """自适应宽度的圆角胶囊标签（状态 / 版本 / 徽标）。"""

    def __init__(self, parent, text: str = "", fg: str = ACCENT_DARK, bg: str = ACCENT_SOFT,
                 font_size: float = 8.4, bold: bool = True, height: int = 22,
                 bg_parent: str | None = None, dot: str | None = None, padx: int = 10):
        self._bgp = bg_parent or parent_bg(parent)
        self._fg = fg
        self._pill_bg = bg
        self._text = text
        self._dot = dot
        self._font = F(font_size, "bold" if bold else "normal")
        self._mf = tkfont.Font(font=self._font)
        self._h = sp(height)
        self._padx = sp(padx)
        self._text_w = self._mf.measure(text or "")
        w = self._calc_w()
        super().__init__(parent, width=w, height=self._h, bg=self._bgp, highlightthickness=0, bd=0)
        self._cw = w
        self._draw()

    def _calc_w(self) -> int:
        w = self._text_w + self._padx * 2
        if self._dot:
            w += sp(10)
        return max(sp(30), w)

    def _draw(self):
        self.delete("all")
        r = self._h / 2
        _round_rect(self, 0, 0, self._cw, self._h, r, fill=self._pill_bg, outline=self._pill_bg)
        x = self._padx
        if self._dot:
            self.create_oval(x, self._h / 2 - sp(3), x + sp(6), self._h / 2 + sp(3), fill=self._dot, outline="")
            x += sp(10)
        self.create_text(x, self._h / 2, text=self._text, fill=self._fg, font=self._font, anchor="w")

    def set(self, text: str | None = None, fg: str | None = None, bg: str | None = None, dot=None):
        if text is not None:
            self._text = text
            self._text_w = self._mf.measure(text)
        if fg is not None:
            self._fg = fg
        if bg is not None:
            self._pill_bg = bg
        if dot is not None:
            self._dot = dot
        nw = self._calc_w()
        if nw != self._cw:
            self._cw = nw
            self.configure(width=nw)
        self._draw()


class Toggle(tk.Canvas):
    """开关滑块：状态切换带缓动动画。"""

    def __init__(self, parent, variable: tk.BooleanVar, command=None, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self._cw, self._h = sp(42), sp(24)
        super().__init__(parent, width=self._cw, height=self._h, bg=self._bgp, highlightthickness=0,
                         bd=0, cursor="hand2")
        self.var = variable
        self._command = command
        self._pos = 1.0 if variable.get() else 0.0
        self._target = self._pos
        self._anim_id = None
        self.bind("<Button-1>", self._on_click)
        # 外部修改变量时同步
        try:
            self._trace = variable.trace_add("write", self._on_var)
        except Exception:
            self._trace = None
        self._draw()

    def _on_var(self, *_a):
        self._target = 1.0 if self.var.get() else 0.0
        self._animate()

    def _on_click(self, _e=None):
        self.var.set(not bool(self.var.get()))
        if self._command:
            self._command()

    def _animate(self):
        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None
        self._step()

    def _step(self):
        diff = self._target - self._pos
        if abs(diff) < 0.03:
            self._pos = self._target
            self._anim_id = None
            self._draw()
            return
        self._pos += diff * 0.32
        self._draw()
        try:
            self._anim_id = self.after(15, self._step)
        except Exception:
            self._anim_id = None

    def _draw(self):
        self.delete("all")
        w, h = self._cw, self._h
        r = h / 2
        track = _mix("#d3ddea", ACCENT, self._pos)
        _round_rect(self, 1, 1, w - 1, h - 1, r, fill=track, outline=track)
        kr = r - sp(3)
        kx = sp(3) + kr + (w - sp(6) - kr * 2) * _ease_in_out(self._pos)
        cy = h / 2
        self.create_oval(kx - kr, cy - kr + 1, kx + kr, cy + kr + 1, fill=_mix("#cfd9e6", "#c3d2e4", self._pos), outline="")
        self.create_oval(kx - kr, cy - kr, kx + kr, cy + kr, fill=WHITE, outline=_mix(BORDER, WHITE, 0.5))


class RInput(tk.Canvas):
    """圆角输入框：聚焦描边动画 + 占位文字 + 可选密码遮挡。"""

    def __init__(self, parent, textvariable: tk.StringVar | None = None, placeholder: str = "",
                 height: int = 42, width: int | None = None, font_size: float = 9.8,
                 bg: str | None = None, show: str | None = None, return_cb=None, padx: int = 14):
        self._bgp = bg or parent_bg(parent)
        self._h = sp(height)
        self._padx = sp(padx)
        self._placeholder = placeholder
        self._font_size = font_size
        super().__init__(parent, height=self._h, width=width or sp(260), bg=self._bgp,
                         highlightthickness=0, bd=0, takefocus=0)
        self.var = textvariable or tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, bd=0, relief="flat", highlightthickness=0,
                              bg=INPUT_BG, fg=TEXT, insertbackground=ACCENT, font=F(font_size),
                              show=show or "", selectbackground=ACCENT_SOFT, selectforeground=TEXT,
                              disabledbackground=SURFACE_2, disabledforeground=DIM)
        self._ph = tk.Label(self, text=placeholder, bg=INPUT_BG, fg=DIM, font=F(font_size), anchor="w")
        self._ph.bind("<Button-1>", lambda e: self.entry.focus_set())
        self._cwin = self.create_window(self._padx, self._h / 2, anchor="w", window=self.entry)
        self._ph_win = self.create_window(self._padx, self._h / 2, anchor="w", window=self._ph)
        self._focus = 0.0
        self._focus_target = 0.0
        self._focus_anim = None
        self._ph_visible = True
        self.bind("<Configure>", self._on_conf)
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Button-1>", lambda e: self.entry.focus_set())
        if return_cb:
            self.entry.bind("<Return>", lambda e: return_cb())
        try:
            self._trace = self.var.trace_add("write", lambda *a: self._update_ph())
        except Exception:
            self._trace = None
        self._draw_bg()
        self._update_ph()

    def _on_conf(self, e):
        w = max(1, e.width)
        self.itemconfigure(self._cwin, width=max(10, w - self._padx * 2))
        self._draw_bg()

    def _draw_bg(self):
        self.delete("bg")
        w = max(2, self.winfo_width())
        h = self._h
        if self._focus > 0.01:
            glow = _mix(self._bgp, ACCENT_SOFT, self._focus * 0.75)
            _round_rect(self, 0, 0, w, h, sp(11), fill=glow, outline=glow, tags="bg")
            inset = sp(2.5)
            outline = _mix(BORDER, ACCENT, self._focus)
            _round_rect(self, inset, inset, w - inset, h - inset, sp(9), fill=INPUT_BG,
                        outline=outline, width=1.4, tags="bg")
        else:
            _round_rect(self, 0, 0, w, h, sp(11), fill=INPUT_BG, outline=BORDER, width=1, tags="bg")
        self.tag_lower("bg")

    def _on_focus_in(self, _e=None):
        self._focus_target = 1.0
        self._animate_focus()

    def _on_focus_out(self, _e=None):
        self._focus_target = 0.0
        self._animate_focus()

    def _animate_focus(self):
        if self._focus_anim is not None:
            try:
                self.after_cancel(self._focus_anim)
            except Exception:
                pass
            self._focus_anim = None
        self._step_focus()

    def _step_focus(self):
        diff = self._focus_target - self._focus
        if abs(diff) < 0.04:
            self._focus = self._focus_target
            self._focus_anim = None
            self._draw_bg()
            return
        self._focus += diff * 0.34
        self._draw_bg()
        try:
            self._focus_anim = self.after(15, self._step_focus)
        except Exception:
            self._focus_anim = None

    def _update_ph(self):
        show = not bool(self.var.get())
        if show != self._ph_visible:
            self._ph_visible = show
            if show:
                self.itemconfigure(self._ph_win, state="normal")
            else:
                self.itemconfigure(self._ph_win, state="hidden")

    def focus(self):
        try:
            self.entry.focus_set()
        except Exception:
            pass

    def set_enabled(self, enabled: bool):
        try:
            self.entry.configure(state="normal" if enabled else "disabled")
        except Exception:
            pass


class Card(tk.Canvas):
    """圆角卡片容器：内部 body 为普通 Frame，可自由布局；高度随内容自动伸展。"""

    def __init__(self, parent, pad: int = 18, radius: int = 18, fill: str = SURFACE,
                 outline: str = BORDER, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        super().__init__(parent, bg=self._bgp, highlightthickness=0, bd=0)
        self.body = tk.Frame(self, bg=fill)
        self._pad = sp(pad)
        self._radius = sp(radius)
        self._fill = fill
        self._outline = outline
        self._cwin = self.create_window(self._pad, self._pad, anchor="nw", window=self.body)
        self._last_h = -1
        self.bind("<Configure>", self._on_canvas)
        self.body.bind("<Configure>", self._on_body)

    def _on_canvas(self, e):
        w, h = e.width, e.height
        if w < 4 or h < 4:
            return
        self.delete("cardbg")
        _round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=self._fill, outline=self._outline,
                    width=1, tags="cardbg")
        self.tag_lower("cardbg")
        self.itemconfigure(self._cwin, width=max(1, w - 2 * self._pad))

    def _on_body(self, _e=None):
        bh = self.body.winfo_reqheight()
        h = bh + 2 * self._pad
        if h != self._last_h:
            self._last_h = h
            self.configure(height=h)
        self.delete("cardbg")
        w = max(4, self.winfo_width())
        if w > 4:
            _round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=self._fill,
                        outline=self._outline, width=1, tags="cardbg")
            self.tag_lower("cardbg")
            self.itemconfigure(self._cwin, width=max(1, w - 2 * self._pad))


class SmoothProgress(tk.Canvas):
    """圆角进度条：数值缓动 + 阶段配色 + 探测期不确定进度动画。"""

    def __init__(self, parent, height: int = 10, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self._h = sp(height)
        super().__init__(parent, height=self._h, bg=self._bgp, highlightthickness=0, bd=0)
        self.value = 0.0
        self.target = 0.0
        self.phase = "idle"
        self._t = 0.0
        self._running = False
        self._anim_id = None
        self.bind("<Configure>", lambda e: self._draw())
        self._draw()

    def set_target(self, v: float, animate: bool = True):
        v = max(0.0, min(100.0, float(v or 0)))
        if not animate:
            self.value = v
            self.target = v
            self._draw()
            return
        self.target = v
        self._start()

    def set_phase(self, phase: str):
        self.phase = phase
        if phase == "probing":
            self._start()
        else:
            self._start()

    def _start(self):
        if self._running:
            return
        self._running = True
        self._tick()

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._t += 0.045
        if self.phase == "probing":
            self._draw()
            self._anim_id = self.after(22, self._tick)
            return
        diff = self.target - self.value
        if abs(diff) < 0.12:
            self.value = self.target
            self._draw()
            self._running = False
            self._anim_id = None
            return
        self.value += diff * 0.22
        self._draw()
        self._anim_id = self.after(18, self._tick)

    def _color(self) -> str:
        return {
            "downloading": ACCENT, "probing": ACCENT_HI, "paused": YELLOW,
            "verifying": VIOLET, "done": GREEN, "error": RED,
        }.get(self.phase, ACCENT)

    def _draw(self):
        self.delete("all")
        w = max(4, self.winfo_width())
        h = self._h
        r = h / 2
        _round_rect(self, 0, 0, w, h, r, fill=TRACK, outline=TRACK)
        if self.phase == "probing":
            pw = max(h, int(w * 0.26))
            x = (math.sin(self._t * 1.7 - math.pi / 2) * 0.5 + 0.5) * max(1, w - pw)
            _round_rect(self, x, 0, x + pw, h, r, fill=ACCENT_HI, outline=ACCENT_HI)
            _round_rect(self, x + 2, 2, x + pw - 2, max(3, h * 0.42), max(1, h * 0.22),
                        fill=_mix(ACCENT_HI, WHITE, 0.35), outline="")
            return
        color = self._color()
        fw = w * max(0.0, min(100.0, self.value)) / 100.0
        if fw > 0.5:
            fw = max(fw, h)
            _round_rect(self, 0, 0, min(w, fw), h, r, fill=color, outline=color)
            if fw > sp(10):
                _round_rect(self, sp(3), sp(2), min(w, fw) - sp(3), max(sp(3), h * 0.45),
                            max(1, h * 0.18), fill=_mix(color, WHITE, 0.28), outline="")


class SegNav(tk.Canvas):
    """顶部胶囊式分段导航（下载 / 节点 / 设置），选中指示块带滑动动画。"""

    def __init__(self, parent, items: list[tuple[str, str]], on_change, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self.items = items
        self._on_change = on_change
        self._cw = sp(252)
        self._h = sp(38)
        super().__init__(parent, width=self._cw, height=self._h, bg=self._bgp, highlightthickness=0,
                         bd=0, cursor="hand2")
        self._index = 0
        self._pos = 0.0
        self._target = 0.0
        self._hover = -1
        self._anim_id = None
        self._font_b = tkfont.Font(font=F(9.4, "bold"))
        self._font_n = tkfont.Font(font=F(9.4))
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self._set_hover(-1))
        self._draw()

    def set_active(self, key: str, animate: bool = True):
        try:
            idx = [k for k, _ in self.items].index(key)
        except ValueError:
            return
        if idx == self._index and abs(self._target - self._pos) < 0.01:
            return
        self._index = idx
        self._target = float(idx)
        if not animate:
            self._pos = self._target
            self._draw()
            return
        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
        self._step()

    def _step(self):
        diff = self._target - self._pos
        if abs(diff) < 0.02:
            self._pos = self._target
            self._anim_id = None
            self._draw()
            return
        self._pos += diff * 0.26
        self._draw()
        self._anim_id = self.after(15, self._step)

    def _slot_w(self) -> float:
        return (self._cw - 6) / len(self.items)

    def _index_at(self, x: float) -> int:
        idx = int((x - 3) // self._slot_w())
        return max(0, min(len(self.items) - 1, idx))

    def _on_click(self, e):
        idx = self._index_at(e.x)
        if idx != self._index:
            self._on_change(self.items[idx][0])

    def _on_motion(self, e):
        self._set_hover(self._index_at(e.x))

    def _set_hover(self, idx: int):
        if idx != self._hover:
            self._hover = idx
            self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._cw, self._h
        _round_rect(self, 0, 0, w, h, h / 2, fill=SURFACE_2, outline=BORDER, width=1)
        sw = self._slot_w()
        px = 3 + self._pos * sw
        _round_rect(self, px, 5, px + sw, h - 3, (h - 8) / 2, fill=SHADOW, outline="")
        _round_rect(self, px, 3, px + sw, h - 5, (h - 8) / 2, fill=SURFACE, outline=BORDER, width=1)
        cy = h / 2 - 1
        for i, (_k, label) in enumerate(self.items):
            cx = 3 + (i + 0.5) * sw
            act = max(0.0, 1.0 - abs(i - self._pos))
            color = _mix(MUTED, ACCENT_DARK, act)
            if i == self._hover and act < 0.5:
                color = TEXT
            font = self._font_b if act > 0.5 else self._font_n
            self.create_text(cx, cy, text=label, fill=color, font=font)


class Toast(tk.Canvas):
    """底部悬浮提示条：滑入滑出，可带操作链接。"""

    def __init__(self, root: tk.Tk):
        super().__init__(root, bg=BG, highlightthickness=0, bd=0, height=sp(46))
        self.root = root
        self._msg = ""
        self._kind = "info"
        self._action_text = None
        self._action_cb = None
        self._after_id = None
        self._anim_id = None
        self._action_box = None
        self._shown = False
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)

    def _color(self):
        return {"success": GREEN, "error": RED, "warn": YELLOW, "info": ACCENT}.get(self._kind, ACCENT)

    def show(self, msg: str, kind: str = "info", duration: int = 2600,
             action_text: str | None = None, action_cb=None):
        self._cancel_timers()
        self._msg = msg
        self._kind = kind
        self._action_text = action_text
        self._action_cb = action_cb
        f = F(9.3, "normal")
        mf = tkfont.Font(font=f)
        tw = mf.measure(msg)
        aw = 0
        if action_text:
            af = tkfont.Font(font=F(9.3, "bold"))
            aw = af.measure(action_text) + sp(22)
        w = min(sp(760), max(sp(220), tw + sp(66) + aw))
        h = sp(44)
        self.configure(width=w, height=h)
        self.delete("all")
        self._cw, self._h = w, h
        col = self._color()
        _round_rect(self, 0, 0, w, h, h / 2, fill=SURFACE, outline=_mix(BORDER, col, 0.35), width=1)
        self.create_oval(sp(17), h / 2 - sp(4), sp(25), h / 2 + sp(4), fill=col, outline="")
        self.create_text(sp(36), h / 2, text=msg, fill=TEXT, font=f, anchor="w")
        if action_text:
            ax = w - sp(16) - aw
            self._action_box = (ax, w - sp(12))
            self.create_text(w - sp(18), h / 2, text=action_text, fill=ACCENT_DARK,
                             font=F(9.3, "bold"), anchor="e")
        else:
            self._action_box = None
        self._shown = True
        self._anim_to(+sp(24), 0, on_done=self._schedule_hide)
        self._duration = duration

    def _anim_to(self, start_off: int, end_off: int, on_done=None, steps: int = 8):
        self.place(relx=0.5, rely=1.0, anchor="s", y=-sp(18) + start_off)
        base = -sp(18)
        state = {"i": 0}

        def step():
            state["i"] += 1
            t = _ease_out(state["i"] / steps)
            off = start_off + (end_off - start_off) * t
            try:
                self.place_configure(y=base + int(off))
            except Exception:
                return
            if state["i"] < steps:
                self._anim_id = self.after(16, step)
            else:
                self._anim_id = None
                if on_done:
                    on_done()

        try:
            self.tk.call("raise", self._w)
        except Exception:
            pass
        step()

    def _schedule_hide(self):
        self._cancel_timers()
        self._after_id = self.after(max(600, int(self._duration)), self.hide)

    def hide(self):
        if not self._shown:
            return
        self._shown = False
        self._cancel_timers()
        self._anim_to(0, sp(22), on_done=self._hide_done, steps=6)

    def _hide_done(self):
        try:
            self.place_forget()
            self._shown = False
        except Exception:
            pass

    def _cancel_timers(self):
        for attr in ("_after_id", "_anim_id"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)

    def _on_motion(self, e):
        if self._action_box and self._action_box[0] - sp(8) <= e.x <= self._action_box[1]:
            self.configure(cursor="hand2")
        else:
            self.configure(cursor="")

    def _on_click(self, e):
        if self._action_box and self._action_box[0] - sp(8) <= e.x <= self._action_box[1]:
            cb = self._action_cb
            self.hide()
            if cb:
                try:
                    cb()
                except Exception:
                    pass


class UrlBox(tk.Canvas):
    """主视觉大号圆角链接输入框：左侧链接图标 + 无边框输入 + 右侧圆形箭头按钮。

    支持聚焦柔光描边动画、拖拽悬停高亮、忙碌旋转指示。
    """

    def __init__(self, parent, textvariable: tk.StringVar, on_submit, on_change=None,
                 placeholder: str = "粘贴链接、拖入网址，或输入 GitHub Release 页面…",
                 height: int = 58, bg: str | None = None):
        self._bgp = bg or parent_bg(parent)
        self._h = sp(height)
        super().__init__(parent, height=self._h, bg=self._bgp, highlightthickness=0, bd=0, takefocus=0)
        self.var = textvariable
        self._on_submit_cb = on_submit
        self._on_change_cb = on_change
        self._placeholder = placeholder
        self.entry = tk.Entry(self, textvariable=textvariable, bd=0, relief="flat", highlightthickness=0,
                              bg=INPUT_BG, fg=TEXT, insertbackground=ACCENT, font=F(11.0),
                              selectbackground=ACCENT_SOFT, selectforeground=TEXT)
        self._ph = tk.Label(self, text=placeholder, bg=INPUT_BG, fg=DIM, font=F(10.6), anchor="w")
        self._ph.bind("<Button-1>", lambda e: self.entry.focus_set())
        self._entry_win = None
        self._ph_win = None
        self._focus = 0.0
        self._focus_target = 0.0
        self._focus_anim = None
        self._drag = 0.0
        self._drag_target = 0.0
        self._drag_anim = None
        self._hover_arrow = False
        self._pressed_arrow = False
        self._busy = False
        self._spin = 0.0
        self._spin_after = None
        self._ph_visible = True
        self.bind("<Configure>", self._on_conf)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.entry.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.entry.bind("<Return>", lambda e: self._submit())
        self.entry.bind("<KP_Enter>", lambda e: self._submit())
        try:
            self._trace = self.var.trace_add("write", self._on_var)
        except Exception:
            self._trace = None
        self._redraw()
        self._update_ph()

    # ---- 尺寸与布局
    def _arrow_center(self):
        return max(4, self.winfo_width()) - sp(32), self._h / 2

    def _on_conf(self, _e=None):
        w = max(4, self.winfo_width())
        if self._entry_win is None:
            self._entry_win = self.create_window(sp(44), self._h / 2, anchor="w", window=self.entry)
            self._ph_win = self.create_window(sp(44), self._h / 2, anchor="w", window=self._ph)
        ew = max(20, w - sp(44) - sp(68))
        self.itemconfigure(self._entry_win, width=ew)
        self._redraw()
        self.lift_windows()

    def lift_windows(self):
        try:
            self.tag_raise(self._entry_win)
            self.tag_raise(self._ph_win)
        except Exception:
            pass

    def _on_var(self, *_a):
        self._update_ph()
        if self._on_change_cb:
            try:
                self._on_change_cb()
            except Exception:
                pass

    def _update_ph(self):
        show = (not bool(self.var.get())) and not self._drag > 0.5
        if show != self._ph_visible:
            self._ph_visible = show
            try:
                if self._ph_win is not None:
                    self.itemconfigure(self._ph_win, state="normal" if show else "hidden")
            except Exception:
                pass
        if show:
            try:
                self._ph.configure(text="松开鼠标即可导入链接" if self._drag > 0.5 else self._placeholder)
            except Exception:
                pass

    # ---- 状态
    def _set_focus(self, focused: bool):
        self._focus_target = 1.0 if focused else 0.0
        self._animate_attr("_focus", "_focus_target", "_focus_anim", 0.34)

    def set_drag_active(self, active: bool):
        self._drag_target = 1.0 if active else 0.0
        self._update_ph()
        self._animate_attr("_drag", "_drag_target", "_drag_anim", 0.36)

    def _animate_attr(self, attr: str, target_attr: str, anim_attr: str, factor: float):
        old = getattr(self, anim_attr, None)
        if old is not None:
            try:
                self.after_cancel(old)
            except Exception:
                pass
            setattr(self, anim_attr, None)

        def step():
            cur = getattr(self, attr)
            tgt = getattr(self, target_attr)
            diff = tgt - cur
            if abs(diff) < 0.03:
                setattr(self, attr, tgt)
                setattr(self, anim_attr, None)
                self._redraw()
                return
            setattr(self, attr, cur + diff * factor)
            self._redraw()
            setattr(self, anim_attr, self.after(15, step))

        step()

    def set_busy(self, busy: bool):
        busy = bool(busy)
        if busy == self._busy:
            return
        self._busy = busy
        if busy:
            self._spin_loop()
        else:
            if self._spin_after is not None:
                try:
                    self.after_cancel(self._spin_after)
                except Exception:
                    pass
                self._spin_after = None
        self._redraw()

    def _spin_loop(self):
        if not self._busy:
            return
        self._spin = (self._spin + 0.26) % (2 * math.pi)
        self._redraw()
        try:
            self._spin_after = self.after(40, self._spin_loop)
        except Exception:
            self._spin_after = None

    def _in_arrow(self, x, y) -> bool:
        cx, cy = self._arrow_center()
        r = sp(21) + sp(3)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

    def _submit(self):
        if self._busy:
            return
        if self._on_submit_cb:
            self._on_submit_cb()

    # ---- 事件
    def _on_click(self, e):
        if self._in_arrow(e.x, e.y):
            self._pressed_arrow = True
            self._redraw()
            self.after(90, self._do_arrow_click)
        else:
            self.entry.focus_set()
            try:
                self.entry.icursor(tk.END)
            except Exception:
                pass

    def _do_arrow_click(self):
        was = self._pressed_arrow
        self._pressed_arrow = False
        self._redraw()
        if was:
            self._submit()

    def _on_motion(self, e):
        hov = self._in_arrow(e.x, e.y)
        if hov != self._hover_arrow:
            self._hover_arrow = hov
            self.configure(cursor="hand2" if hov else "xterm")
            self._redraw()

    def _on_leave(self, _e=None):
        if self._hover_arrow or self._pressed_arrow:
            self._hover_arrow = False
            self._pressed_arrow = False
            self.configure(cursor="")
            self._redraw()

    # ---- 绘制
    def _redraw(self):
        self.delete("bg")
        w = max(4, self.winfo_width())
        h = self._h
        strength = max(self._focus * 0.85, self._drag)
        r = sp(16)
        if strength > 0.02:
            glow = _mix(self._bgp, ACCENT_SOFT, min(0.95, strength))
            _round_rect(self, 0, 0, w, h, r + sp(2), fill=glow, outline=glow, tags="bg")
            inset = sp(2.2)
            outline = _mix(BORDER, ACCENT, min(1.0, strength * 1.15))
            _round_rect(self, inset, inset, w - inset, h - inset, r - sp(1), fill=INPUT_BG,
                        outline=outline, width=1.5, tags="bg")
        else:
            _round_rect(self, 0, 0, w, h, r, fill=INPUT_BG, outline=BORDER, width=1, tags="bg")
        # 左侧链接图标
        icon_col = _mix(DIM, ACCENT, max(self._focus, self._drag))
        draw_glyph(self, "link", sp(23), h / 2, sp(8.2), icon_col, width=sp(1.7))
        # 右侧圆形箭头按钮
        cx, cy = self._arrow_center()
        rad = sp(21)
        if self._busy:
            fill = _mix(ACCENT, WHITE, 0.55)
            outline = fill
        elif self._pressed_arrow:
            fill, outline = ACCENT_DARK, ACCENT_DARK
        elif self._hover_arrow:
            fill, outline = ACCENT_HI, ACCENT_HI
        else:
            fill, outline = ACCENT, ACCENT
        self.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, fill=fill, outline=outline)
        if self._busy:
            rr = rad - sp(7)
            self.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=math.degrees(self._spin),
                            extent=110, style="arc", outline=WHITE, width=max(2, sp(2.2)))
            self.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=math.degrees(self._spin) + 180,
                            extent=110, style="arc", outline=WHITE, width=max(2, sp(2.2)))
        else:
            draw_glyph(self, "download", cx, cy, sp(8.6), WHITE, width=sp(1.9))
        self.tag_lower("bg")
        self.lift_windows()
