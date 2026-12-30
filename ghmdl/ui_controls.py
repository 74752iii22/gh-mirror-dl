"""GHMirrorDL 自绘基础控件：RButton / Toggle / RInput / Card / SmoothProgress / NavItem / Toast。"""
from __future__ import annotations

import math
import time
import tkinter as tk

from .ui_theme import *  # noqa: F401,F403
from .ui_theme import _ease_out, _mix, _parent_bg, _round_pts, _round_rect, _rgb  # noqa: F401


class RButton(tk.Canvas):
    """圆角按钮：悬停/按下的颜色过渡动画、禁用态。"""

    def __init__(self, parent, text="", command=None, kind="secondary", width=None, height=38,
                 font_size=10, bold=False, radius=None, bg=None, padx=16):
        self._bg = bg or _parent_bg(parent)
        super().__init__(parent, bg=self._bg, highlightthickness=0, bd=0, cursor="hand2")
        self._kind = kind
        self._text = text
        self._command = command
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._t = 0.0
        self._anim_on = False
        self._height = sp(height)
        self._weight = "bold" if (bold or kind == "primary") else "normal"
        self._font = tkfont.Font(family=FONT, size=-max(8, sp(font_size)), weight=self._weight)
        self._padx = sp(padx)
        self._radius = sp(radius if radius is not None else min(13, height // 2))
        self._width = sp(width) if width else self._font.measure(text) + 2 * self._padx
        self.configure(width=self._width, height=self._height)
        self._cw = self._width
        self._ch = self._height
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    # 配色：base, hover, press, fg, border, disabled_bg, disabled_fg
    def _colors(self):
        k = self._kind
        if k == "primary":
            return "#3d7bff", "#5b93ff", "#2f66db", "#ffffff", "", "#1c2c4b", "#5f7394"
        if k == "danger":
            return "#2b161b", "#3d1f26", "#221114", "#ff9d9a", "#5a2a32", "#121a2a", "#4b5a73"
        if k == "ghost":
            return self._bg, "#182740", "#111d32", MUTED, "", "#121a2a", "#4b5a73"
        return "#16243c", "#1e3152", "#122036", FG, "#27395c", "#111a2b", "#4b5a73"

    def _on_configure(self, e):
        self._cw, self._ch = max(1, e.width), max(1, e.height)
        self._redraw()

    def _animate(self):
        target = 1.0 if (self._hover and self._enabled) else 0.0
        self._t += (target - self._t) * 0.32
        if abs(target - self._t) < 0.015:
            self._t = target
            self._redraw()
            self._anim_on = False
            return
        self._redraw()
        self.after(16, self._animate)

    def _kick(self):
        if self._anim_on:
            return
        self._anim_on = True
        self._animate()

    def _on_enter(self, _=None):
        self._hover = True
        self._kick()

    def _on_leave(self, _=None):
        self._hover = False
        self._pressed = False
        self._kick()

    def _on_press(self, _=None):
        if self._enabled:
            self._pressed = True
            self._redraw()

    def _on_release(self, e=None):
        was = self._pressed
        self._pressed = False
        self._redraw()
        if was and self._enabled and e is not None:
            if 0 <= e.x <= self._cw and 0 <= e.y <= self._ch and self._command:
                self._command()

    def _redraw(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.delete("all")
        w, h = self._cw, self._ch
        base, hover, press, fg, border, dbg, dfg = self._colors()
        if not self._enabled:
            fill, text_fg, outline = dbg, dfg, ""
        else:
            if self._pressed:
                fill = press
            else:
                fill = _mix(base, hover, self._t)
            text_fg = fg
            if self._kind == "ghost" and self._hover:
                text_fg = _mix(MUTED, FG, self._t)
            outline = border
        if fill and fill != self._bg:
            _round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=fill,
                        outline=(outline or fill), width=1)
        elif outline:
            _round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill="", outline=outline, width=1)
        self.create_text(w / 2, h / 2 + (1 if (self._pressed and self._enabled) else 0),
                         text=self._text, fill=text_fg, font=self._font)

    # 公开方法
    def set_text(self, text: str):
        if text != self._text:
            self._text = text
            self._redraw()

    def set_enabled(self, enabled: bool):
        enabled = bool(enabled)
        if enabled != self._enabled:
            self._enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
            if not enabled:
                self._hover = False
                self._pressed = False
            self._kick()

    def set_kind(self, kind: str):
        if kind != self._kind:
            self._kind = kind
            self._redraw()


class Toggle(tk.Canvas):
    """胶囊开关：滑块与底色平滑过渡。"""

    def __init__(self, parent, value: bool = False, command=None, bg=None, width=44, height=24):
        self._bg = bg or _parent_bg(parent)
        self._cw, self._ch = sp(width), sp(height)
        super().__init__(parent, width=self._cw, height=self._ch, bg=self._bg, highlightthickness=0, bd=0, cursor="hand2")
        self.value = bool(value)
        self.command = command
        self._t = 1.0 if self.value else 0.0
        self._target = self._t
        self._anim = False
        self.bind("<Button-1>", self._click)
        self._draw()

    def _click(self, _=None):
        self.value = not self.value
        self._target = 1.0 if self.value else 0.0
        if self.command:
            self.command(self.value)
        if not self._anim:
            self._anim = True
            self._step()

    def set_value(self, value: bool, fire: bool = False, animate: bool = True):
        value = bool(value)
        if value == self.value:
            return
        self.value = value
        self._target = 1.0 if value else 0.0
        if not animate:
            self._t = self._target
            self._draw()
            return
        if self.command and fire:
            self.command(value)
        if not self._anim:
            self._anim = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        self._t += (self._target - self._t) * 0.34
        if abs(self._target - self._t) < 0.012:
            self._t = self._target
            self._draw()
            self._anim = False
            return
        self._draw()
        self.after(16, self._step)

    def _draw(self):
        self.delete("all")
        w, h = self._cw, self._ch
        t = self._t
        track = _mix("#243653", ACCENT, t)
        _round_rect(self, 0, 0, w, h, h / 2, fill=track, outline=_mix("#2e4467", ACCENT_HI, t * 0.4))
        r = h / 2 - sp(3)
        left = sp(3) + r
        right = w - sp(3) - r
        cx = left + (right - left) * t
        cy = h / 2
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#ffffff", outline="")


class RInput(tk.Frame):
    """圆角输入框：聚焦边框渐变动画 + 占位提示 + 禁用态。"""

    def __init__(self, parent, textvariable: tk.StringVar, placeholder: str = "", height=42,
                 font_size=10.5, radius=11, bg=None, fill=None, width=160):
        self._bg = bg or _parent_bg(parent)
        self._fill = fill or INPUT_BG
        self._h = sp(height)
        self._epx = sp(13)
        self._epy = max(sp(5), int((self._h - sp(font_size) * 1.55) / 2))
        self._radius = sp(radius)
        super().__init__(parent, bg=self._bg, height=self._h, width=sp(width))
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.var = textvariable
        self.canvas = tk.Canvas(self, bg=self._bg, highlightthickness=0, bd=0, height=self._h)
        self.canvas.place(x=0, y=0, relwidth=1.0, height=self._h)
        self.entry = tk.Entry(
            self, textvariable=textvariable, bg=self._fill, fg=FG, insertbackground=ACCENT,
            relief="flat", highlightthickness=0, font=F(font_size), selectbackground=ACCENT_DIM,
            selectforeground="#ffffff", disabledbackground=self._fill, disabledforeground=DIM,
        )
        self.entry.place(x=self._epx, y=self._epy, relwidth=1.0, width=-2 * self._epx, height=self._h - 2 * self._epy)
        self._font = F(font_size)
        self.placeholder = tk.Label(self, text=placeholder, bg=self._fill, fg=DIM, font=self._font, anchor="w", cursor="xterm")
        self.placeholder.bind("<Button-1>", lambda e: self.entry.focus_set())
        self._focused = False
        self._t = 0.0
        self._anim = False
        self._enabled = True
        self._trace_id = textvariable.trace_add("write", lambda *a: self._update_placeholder())
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.canvas.bind("<Configure>", lambda e: self._redraw())
        self._update_placeholder()
        self._redraw()

    def destroy(self):
        try:
            self.var.trace_remove("write", self._trace_id)
        except Exception:
            pass
        super().destroy()

    def _update_placeholder(self):
        try:
            show = bool(self.placeholder.cget("text")) and not self._focused and not self.var.get()
        except tk.TclError:
            return
        if show and self._enabled:
            self.placeholder.place(x=self._epx + sp(1), y=self._epy, relwidth=1.0,
                                   width=-2 * self._epx - sp(2), height=self._h - 2 * self._epy)
        else:
            self.placeholder.place_forget()

    def _on_focus_in(self, _=None):
        self._focused = True
        self._update_placeholder()
        self._kick()

    def _on_focus_out(self, _=None):
        self._focused = False
        self._update_placeholder()
        self._kick()

    def _kick(self):
        if not self._anim:
            self._anim = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        target = 1.0 if (self._focused and self._enabled) else 0.0
        self._t += (target - self._t) * 0.35
        if abs(target - self._t) < 0.02:
            self._t = target
            self._redraw()
            self._anim = False
            return
        self._redraw()
        self.after(16, self._step)

    def _redraw(self):
        try:
            if not self.canvas.winfo_exists():
                return
            w = self.canvas.winfo_width()
            h = self.canvas.winfo_height()
        except tk.TclError:
            return
        if w <= 1:
            return
        self.canvas.delete("all")
        outline = _mix(BORDER, ACCENT, self._t) if self._enabled else _mix("#1a2740", "#1a2740", 0)
        width = 1 + (1 if self._t > 0.5 else 0)
        _round_rect(self.canvas, 1, 1, w - 1, h - 1, self._radius, fill=self._fill, outline=outline, width=width)

    def set_enabled(self, enabled: bool, dim: bool = True):
        enabled = bool(enabled)
        self._enabled = enabled
        try:
            self.entry.configure(state="normal" if enabled else "disabled",
                                 fg=FG if enabled else DIM)
        except tk.TclError:
            return
        if not enabled:
            self.placeholder.place_forget()
        else:
            self._update_placeholder()
        self._kick()

    def focus(self):
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass


class Card(tk.Canvas):
    """圆角卡片容器：宽度随布局拉伸，内部放 self.body（普通 Frame）。"""

    def __init__(self, parent, height=160, padx=20, pady=16, fill=CARD, border=BORDER, radius=16, bg=None):
        self._bg = bg or _parent_bg(parent)
        super().__init__(parent, height=sp(height), bg=self._bg, highlightthickness=0, bd=0)
        self._fill = fill
        self._border = border
        self._padx = sp(padx)
        self._pady = sp(pady)
        self._radius = sp(radius)
        self.body = tk.Frame(self, bg=fill)
        self.bind("<Configure>", self._redraw)

    def _redraw(self, _=None):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w <= 1 or h <= 1:
            return
        self.delete("shape")
        _round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=self._fill, outline=self._border, width=1, tags="shape")
        self.tag_lower("shape")
        self.body.place(x=self._padx, y=self._pady, width=max(1, w - 2 * self._padx), height=max(1, h - 2 * self._pady))


class SmoothProgress(tk.Canvas):
    """平滑进度条：数值缓动、流光高光、探测阶段的不确定进度带。"""

    def __init__(self, parent, height=12, bg=None):
        self._bg = bg or _parent_bg(parent)
        self._h = sp(height)
        super().__init__(parent, height=self._h, bg=self._bg, highlightthickness=0, bd=0)
        self.value = 0.0
        self._target = 0.0
        self._phase = "idle"
        self._shimmer = 0.0
        self._ticking = False
        self.bind("<Configure>", lambda e: self.redraw())

    def set_phase(self, phase: str):
        self._phase = phase
        self._kick()

    def set_target(self, pct: float, animate: bool = True):
        self._target = max(0.0, min(100.0, float(pct)))
        if not animate:
            self.value = self._target
            self.redraw()
            return
        self._kick()

    def _kick(self):
        if not self._ticking:
            self._ticking = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        busy = False
        diff = self._target - self.value
        if abs(diff) > 0.05:
            self.value += diff * 0.16
            if abs(self._target - self.value) < 0.05:
                self.value = self._target
            busy = True
        else:
            self.value = self._target
        if self._phase in ("downloading", "verifying", "probing"):
            self._shimmer = (self._shimmer + 0.02) % 1.0
            busy = True
        self.redraw()
        if busy:
            self.after(16, self._step)
        else:
            self._ticking = False

    def redraw(self):
        try:
            if not self.winfo_exists():
                return
            w = self.winfo_width()
        except tk.TclError:
            return
        if w <= 1:
            return
        self.delete("all")
        h = self._h
        r = h / 2
        _round_rect(self, 0, 0, w, h, r, fill="#182740", outline="")
        p = self._phase
        color = {"downloading": ACCENT, "verifying": VIOLET, "paused": YELLOW,
                 "done": GREEN, "error": RED, "probing": ACCENT}.get(p, ACCENT)
        if p == "probing" and self.value < 1:
            bw = w * 0.26
            pos = self._shimmer * (w + bw)
            x1, x2 = max(0.0, pos - bw), min(float(w), pos)
            if x2 - x1 > 6:
                _round_rect(self, x1, 0, x2, h, r, fill=ACCENT, outline="")
            return
        if self.value <= 0.05:
            return
        fw = max(float(h), w * self.value / 100.0)
        fw = min(float(w), fw)
        _round_rect(self, 0, 0, fw, h, r, fill=color, outline="")
        if p in ("downloading", "verifying") and fw > sp(30):
            bw = sp(72)
            pos = self._shimmer * (w + bw)
            x1, x2 = max(0.0, pos - bw), min(fw, pos)
            if x2 - x1 > sp(8):
                _round_rect(self, x1, 1, x2, h - 1, r, fill=_mix(color, "#ffffff", 0.38), outline="")


class NavItem(tk.Canvas):
    """侧边导航项：悬停/激活态背景与图标颜色渐变。"""

    def __init__(self, parent, key: str, text: str, icon: str, command, bg=SIDEBAR, height=42):
        self._bg = bg
        self._ch = sp(height)
        super().__init__(parent, height=self._ch, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.key = key
        self.text = text
        self.icon = icon
        self.command = command
        self.active = False
        self._hover = False
        self._t = 0.0
        self._a = 1.0 if False else 0.0
        self._anim = False
        self._cw = sp(168)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: self.command(self.key) if self.command else None)
        self._redraw()

    def _on_configure(self, e):
        self._cw = max(1, e.width)
        self._redraw()

    def _set_hover(self, v):
        self._hover = v
        self._kick()

    def set_active(self, active: bool):
        self.active = bool(active)
        self._kick()

    def _kick(self):
        if not self._anim:
            self._anim = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        target = 1.0 if self.active else 0.0
        self._t += (target - self._t) * 0.3
        if abs(target - self._t) < 0.015:
            self._t = target
            self._redraw()
            self._anim = False
            return
        self._redraw()
        self.after(16, self._step)

    def _redraw(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.delete("all")
        w, h = self._cw, self._ch
        t = self._t
        if t > 0.02:
            fill = _mix(self._bg, "#182a4a", t)
            _round_rect(self, 2, 2, w - 2, h - 2, sp(11), fill=fill, outline=_mix(self._bg, "#28406b", t))
        elif self._hover:
            _round_rect(self, 2, 2, w - 2, h - 2, sp(11), fill="#121d33", outline="#121d33")
        fg = _mix(_mix(MUTED, FG, 0.45 if self._hover else 0.0), "#ffffff", t)
        ic = _mix(ACCENT if self._hover else DIM, ACCENT_HI, t)
        cx, cy = sp(24), h / 2
        lw = max(1.4, sp(1.6))
        if self.icon == "download":
            self.create_line(cx, cy - sp(7), cx, cy + sp(3), fill=ic, width=lw, capstyle="round")
            self.create_line(cx - sp(4.5), cy - sp(1), cx, cy + sp(3.5), cx + sp(4.5), cy - sp(1), fill=ic, width=lw, capstyle="round", joinstyle="round")
            self.create_line(cx - sp(7), cy + sp(7), cx + sp(7), cy + sp(7), fill=ic, width=lw, capstyle="round")
        elif self.icon == "nodes":
            for dy in (-sp(6), 0, sp(6)):
                self.create_oval(cx - sp(7.5), cy + dy - sp(1.8), cx - sp(3.9), cy + dy + sp(1.8), outline=ic, width=lw)
                self.create_line(cx - sp(1), cy + dy, cx + sp(7.5), cy + dy, fill=ic, width=lw, capstyle="round")
        else:  # settings（齿轮）
            r0, r1 = sp(4.3), sp(7.2)
            self.create_oval(cx - r0, cy - r0, cx + r0, cy + r0, outline=ic, width=lw)
            self.create_oval(cx - sp(1.4), cy - sp(1.4), cx + sp(1.4), cy + sp(1.4), fill=ic, outline="")
            for i in range(8):
                ang = i * 3.14159 / 4.0
                self.create_line(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang),
                                 cx + r1 * math.cos(ang), cy + r1 * math.sin(ang), fill=ic, width=lw, capstyle="round")
        self.create_text(sp(44), cy, text=self.text, anchor="w", fill=fg,
                         font=tkfont.Font(family=FONT, size=-max(8, sp(10.5)), weight=("bold" if t > 0.5 else "normal")))


class Toast:
    """底部滑入的通知条：支持一个操作按钮，自动消失。"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.canvas = None
        self._after_id = None
        self._aid = 0
        self._bbox = None
        self._cb = None

    def _destroy_now(self):
        self._aid += 1
        if self._after_id:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self.canvas is not None:
            try:
                self.canvas.destroy()
            except Exception:
                pass
            self.canvas = None

    def _click(self, e):
        if self._bbox and self._cb:
            x1, y1, x2, y2 = self._bbox
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                cb = self._cb
                self._destroy_now()
                try:
                    cb()
                except Exception:
                    pass

    def show(self, text: str, kind: str = "success", action_text: str | None = None,
             action_cb=None, duration: int = 3600, title: str | None = None):
        self._destroy_now()
        root = self.root
        w, h = sp(470), sp(56)
        try:
            rh = max(200, root.winfo_height())
        except tk.TclError:
            rh = sp(760)
        c = tk.Canvas(root, width=w, height=h, bg=BG, highlightthickness=0, bd=0)
        self.canvas = c
        _round_rect(c, 1, 1, w - 1, h - 1, sp(14), fill="#15233c", outline="#30497a")
        color = {"success": GREEN, "error": RED, "warn": YELLOW, "info": ACCENT}.get(kind, ACCENT)
        cx, cy, r = sp(24), h / 2, sp(5)
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
        right_reserved = sp(18)
        if action_text:
            af = tkfont.Font(family=FONT, size=-max(8, sp(10)), weight="bold")
            tw = af.measure(action_text)
            ax2 = w - sp(14)
            ax1 = ax2 - tw - sp(24)
            _round_rect(c, ax1, cy - sp(14), ax2, cy + sp(14), sp(9), fill="#22396a", outline="#35538f")
            c.create_text((ax1 + ax2) / 2, cy, text=action_text, fill="#c4d8ff", font=af)
            self._bbox = (ax1, cy - sp(14), ax2, cy + sp(14))
            self._cb = action_cb
            c.bind("<Button-1>", self._click)
            c.configure(cursor="hand2")
            right_reserved = w - ax1 + sp(12)
        tf = tkfont.Font(family=FONT, size=-max(8, sp(10)), weight="bold")
        maxw = w - sp(44) - right_reserved
        shown = text
        if tf.measure(shown) > maxw:
            while len(shown) > 1 and tf.measure(shown + "…") > maxw:
                shown = shown[:-1]
            shown += "…"
        c.create_text(sp(42), cy, text=shown, anchor="w", fill=FG, font=tf)

        self._aid += 1
        aid = self._aid
        start_y = float(rh + 12)
        target_y = float(rh - sp(16))

        def place_y(y):
            try:
                c.place(relx=0.5, y=int(y), anchor="s")
            except tk.TclError:
                pass

        place_y(start_y)

        def slide_in(i=0, steps=10):
            if aid != self._aid:
                return
            try:
                if not c.winfo_exists():
                    return
            except tk.TclError:
                return
            t = i / steps
            place_y(start_y + (target_y - start_y) * _ease_out(t))
            if i < steps:
                root.after(16, lambda: slide_in(i + 1, steps))
            else:
                self._after_id = root.after(duration, lambda: slide_out())

        def slide_out(i=0, steps=8):
            if aid != self._aid:
                return
            try:
                if not c.winfo_exists():
                    return
            except tk.TclError:
                return
            t = i / steps
            place_y(target_y + (start_y - target_y) * (t * t))
            if i < steps:
                root.after(16, lambda: slide_out(i + 1, steps))
            else:
                self._destroy_now()

        root.after(0, slide_in)
