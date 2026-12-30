"""GHMirrorDL 自绘复合控件：NodeList（镜像节点列表）与 CollapsibleLog（可折叠日志面板）。"""
from __future__ import annotations

import math
import os
import re
import sys
import time
import tkinter as tk

from .mirrors import ProbeResult
from .ui_theme import *  # noqa: F401,F403
from .ui_theme import _ease_out, _mix, _parent_bg, _round_pts, _round_rect, _rgb  # noqa: F401


class NodeList(tk.Canvas):
    """自绘镜像节点列表：状态圆点、延迟、测速值、速度条（生长动画）、排名徽标。"""

    ROW_H = 44

    def __init__(self, parent, height=460, bg=CARD):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, height=sp(height))
        self.items: list[dict] = []
        self.max_speed = 1.0
        self._bars: dict[str, float] = {}
        self._flash: dict[str, float] = {}
        self._ticking = False
        self.bind("<Configure>", lambda e: self.redraw())

    # ---- 数据 ----
    def _blank(self, name: str) -> dict:
        return {"name": name, "state": "pending", "latency": 0.0, "speed_bps": 0.0, "speed_text": "—",
                "ranged": False, "error": "", "badge": "等待测速", "badge_kind": "pending"}

    def _find(self, name: str) -> dict:
        for it in self.items:
            if it["name"] == name:
                return it
        it = self._blank(name)
        self.items.append(it)
        return it

    def set_items(self, names: list[str]):
        old = {it["name"]: it for it in self.items}
        self.items = [old.get(n) or self._blank(n) for n in names]
        self._bars = {it["name"]: self._bars.get(it["name"], 0.0) for it in self.items}
        self._flash.clear()
        self.redraw()

    def update_result(self, res: ProbeResult):
        it = self._find(res.name)
        if res.ok:
            it.update(state="ok", latency=res.latency_ms, speed_bps=res.speed_bps, speed_text=res.speed_text,
                      ranged=res.ranged, error="")
            it["badge"] = "可用"
            it["badge_kind"] = "ok"
        else:
            it.update(state="fail", latency=0.0, speed_bps=0.0, speed_text="—", ranged=False,
                      error=res.error or "不可用")
            it["badge"] = "失败"
            it["badge_kind"] = "fail"
        self._recalc()
        self._bars.setdefault(res.name, 0.0)
        self._kick()

    def set_ranking(self, ranked: list[ProbeResult]):
        by = {it["name"]: it for it in self.items}
        ordered = []
        for r in ranked:
            it = by.pop(r.name, None) or self._blank(r.name)
            if r.ok:
                it.update(state="ok", latency=r.latency_ms, speed_bps=r.speed_bps, speed_text=r.speed_text,
                          ranged=r.ranged, error="")
            else:
                it.update(state="fail", latency=0.0, speed_bps=0.0, speed_text="—", error=r.error or "不可用")
            ordered.append(it)
        for it in self.items:
            if all(it is not o for o in ordered):
                ordered.append(it)
        ok = [it for it in ordered if it["state"] == "ok"]
        best_name = None
        for i, it in enumerate(ok):
            if i == 0:
                it.update(badge="首选 · 最快", badge_kind="best")
                best_name = it["name"]
            elif it["ranged"]:
                it.update(badge=f"备选 #{i + 1}", badge_kind="ok")
            else:
                it.update(badge="仅单流 · 备选", badge_kind="single")
        for it in ordered:
            if it["state"] == "fail":
                it.update(badge_kind="fail")
            elif it["state"] == "pending":
                it.update(badge="等待测速", badge_kind="pending")
        self.items = ordered
        self._bars = {it["name"]: self._bars.get(it["name"], 0.0) for it in ordered}
        self._recalc()
        if best_name:
            self._flash[best_name] = 1.0
        self._kick()

    def _recalc(self):
        sps = [it["speed_bps"] for it in self.items if it["state"] == "ok" and it["speed_bps"] > 0]
        self.max_speed = max(sps) if sps else 1.0

    # ---- 动画 ----
    def _kick(self):
        if not self._ticking:
            self._ticking = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        busy = False
        for it in self.items:
            n = it["name"]
            target = 0.0
            if it["state"] == "ok" and self.max_speed > 0:
                target = min(1.0, it["speed_bps"] / self.max_speed)
            cur = self._bars.get(n, 0.0)
            if abs(target - cur) > 0.006:
                cur += (target - cur) * 0.2
                self._bars[n] = cur
                busy = True
            elif cur != target:
                self._bars[n] = target
                busy = True
        for n in list(self._flash):
            self._flash[n] -= 0.06
            if self._flash[n] <= 0:
                del self._flash[n]
            else:
                busy = True
        self.redraw()
        if busy:
            self.after(16, self._step)
        else:
            self._ticking = False

    # ---- 绘制 ----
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
        rh = sp(self.ROW_H)
        f_name = tkfont.Font(family=FONT, size=-max(8, sp(10.5)))
        f_bold = tkfont.Font(family=FONT, size=-max(8, sp(10.5)), weight="bold")
        f_small = tkfont.Font(family=FONT, size=-max(8, sp(9.2)))
        f_tiny = tkfont.Font(family=FONT, size=-max(8, sp(8.6)))
        bar_x1 = w - sp(208)
        bar_w = sp(84)
        c_lat = w - sp(362)
        c_speed = w - sp(220)
        c_badge = w - sp(14)
        for i, it in enumerate(self.items):
            y0 = i * rh + sp(2)
            y1 = y0 + rh - sp(4)
            cy = (y0 + y1) / 2
            state = it["state"]
            name = it["name"]
            bk = it.get("badge_kind", "pending")
            flash = self._flash.get(name, 0.0)
            if flash > 0 or bk == "best":
                if bk == "best":
                    fill = _mix("#0f2f2a", "#1d5f50", flash * 0.45)
                    outline = _mix("#1b4f44", "#35b894", flash * 0.6)
                else:
                    fill = _mix(CARD, "#17365f", flash)
                    outline = ""
                _round_rect(self, 1, y0, w - 1, y1, sp(10), fill=fill, outline=(outline or fill), width=1)
            # 状态圆点
            dot = DIM if state == "pending" else (GREEN if state == "ok" else RED)
            cx = sp(20)
            r = sp(4)
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=dot, outline="")
            # 节点名称
            ncol = FG if state == "ok" else MUTED
            self.create_text(sp(38), cy, text=name, anchor="w", fill=ncol, font=(f_bold if bk == "best" else f_name))
            # 延迟
            lat = f"{it['latency']:.0f} ms" if state == "ok" else "—"
            self.create_text(c_lat, cy, text=lat, anchor="center", fill=(MUTED if state == "ok" else DIM), font=f_small)
            # 测速值
            if state == "ok":
                sp_txt, sp_col = it["speed_text"], (GREEN if bk == "best" else FG)
            else:
                sp_txt, sp_col = ("—", DIM)
            self.create_text(c_speed, cy, text=sp_txt, anchor="e", fill=sp_col, font=f_small)
            # 速度条
            bh = sp(6)
            _round_rect(self, bar_x1, cy - bh / 2, bar_x1 + bar_w, cy + bh / 2, bh / 2, fill="#1b2c48", outline="")
            frac = self._bars.get(name, 0.0)
            if state == "ok" and frac > 0.03:
                fw = max(float(bh), bar_w * frac)
                _round_rect(self, bar_x1, cy - bh / 2, bar_x1 + fw, cy + bh / 2, bh / 2,
                            fill=(GREEN if bk == "best" else ACCENT), outline="")
            # 徽标
            if bk == "pending":
                self.create_text(c_badge, cy, text=it.get("badge", ""), anchor="e", fill=DIM, font=f_tiny)
                continue
            if bk == "fail":
                btxt = "失败 · " + (it.get("error") or "不可用")
                while len(btxt) > 3 and f_tiny.measure(btxt + "…") > sp(150):
                    btxt = btxt[:-1]
                btxt = btxt + "…" if f_tiny.measure(btxt + "…") <= sp(150) else btxt
                pal = {"best": ("#123f34", "#1d6352", GREEN), "ok": ("#1a2e50", "#27406b", "#a9c6ff"),
                       "single": ("#2c2a52", "#3b396b", "#c0b8ff"), "fail": ("#3a1b20", "#5a2a31", "#ff9d9a")}[bk]
            else:
                btxt = it.get("badge", "")
                pal = {"best": ("#123f34", "#1d6352", GREEN), "ok": ("#1a2e50", "#27406b", "#a9c6ff"),
                       "single": ("#2c2a52", "#3b396b", "#c0b8ff"), "fail": ("#3a1b20", "#5a2a31", "#ff9d9a")}[bk]
            bg_c, bd_c, fg_c = pal
            tw = f_tiny.measure(btxt)
            pw = max(sp(44), tw + sp(18))
            ph = sp(21)
            px1 = c_badge - pw
            _round_rect(self, px1, cy - ph / 2, c_badge, cy + ph / 2, sp(9), fill=bg_c, outline=bd_c, width=1)
            self.create_text((px1 + c_badge) / 2, cy, text=btxt, fill=fg_c, font=f_tiny)


class CollapsibleLog(tk.Canvas):
    """可展开/收起的运行日志卡片：高度、内容区平滑过渡。"""

    def __init__(self, parent, bg=BG, expanded=False, height_collapsed=50, height_expanded=182):
        self._bg = bg
        self._hc = height_collapsed
        self._he = height_expanded
        self.expanded = bool(expanded)
        self._frac = 1.0 if expanded else 0.0
        self._anim = False
        super().__init__(parent, height=sp(self._hc + (self._he - self._hc) * self._frac), bg=bg, highlightthickness=0, bd=0)
        self.body = tk.Frame(self, bg=CARD)
        self.bind("<Configure>", lambda e: self._layout())
        head = tk.Frame(self.body, bg=CARD, height=sp(28))
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="运行日志", bg=CARD, fg=FG, font=F(10, "bold")).pack(side="left")
        self.toggle_lbl = tk.Label(head, text=("收起" if self.expanded else "展开"), bg=CARD, fg=MUTED,
                                   font=F(9), cursor="hand2")
        self.toggle_lbl.pack(side="right", padx=(0, sp(2)))
        self.toggle_lbl.bind("<Button-1>", lambda e: self.toggle())
        self.clear_lbl = tk.Label(head, text="清空", bg=CARD, fg=DIM, font=F(9), cursor="hand2")
        self.clear_lbl.pack(side="right", padx=(0, sp(16)))
        self.clear_lbl.bind("<Button-1>", lambda e: self.clear())
        self.text_frame = tk.Frame(self.body, bg=INPUT_BG)
        self.log_text = tk.Text(
            self.text_frame, bg=INPUT_BG, fg="#96abc8", insertbackground=FG, relief="flat",
            highlightthickness=0, font=F(9, mono=True), wrap="word", state="disabled",
            padx=sp(8), pady=sp(6), spacing1=1, spacing3=1,
        )
        self.log_text.pack(fill="both", expand=True)

    def clear(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def toggle(self, expand: bool | None = None):
        self.expanded = (not self.expanded) if expand is None else bool(expand)
        self.toggle_lbl.configure(text=("收起" if self.expanded else "展开"))
        if not self._anim:
            self._anim = True
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        target = 1.0 if self.expanded else 0.0
        diff = target - self._frac
        if abs(diff) < 0.02:
            self._frac = target
            self._apply_height()
            self._anim = False
            return
        self._frac += diff * 0.28
        self._apply_height()
        self.after(16, self._step)

    def _apply_height(self):
        try:
            self.configure(height=int(sp(self._hc + (self._he - self._hc) * self._frac)))
        except tk.TclError:
            return
        self._layout()

    def _layout(self):
        try:
            if not self.winfo_exists():
                return
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w <= 1:
            return
        self.delete("shape")
        _round_rect(self, 1, 1, w - 1, h - 1, sp(15), fill=CARD, outline=BORDER, width=1, tags="shape")
        self.tag_lower("shape")
        inner_w = max(1, w - sp(36))
        self.body.place(x=sp(18), y=sp(10), width=inner_w, height=max(1, h - sp(20)))
        if self._frac > 0.03:
            th = max(4.0, sp(114) * self._frac)
            self.text_frame.place(x=0, y=sp(30), width=inner_w, height=th)
        else:
            self.text_frame.place_forget()


# ---------------- 主应用 ----------------
