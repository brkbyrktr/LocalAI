"""Topmost non-activating Skydive floating control strip + multi-monitor click-through screen annotation overlay."""

from __future__ import annotations

import queue
import sys
import threading
from typing import Any, Callable

if sys.platform == "win32":
    import ctypes
    import win32api
    import win32con
    import win32gui

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


def _init_win32_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_init_win32_dpi_awareness()


def _virtual_screen_rect(fallback_w: int, fallback_h: int) -> tuple[int, int, int, int]:
    """Return (left, top, width, height) covering ALL connected monitors."""
    if sys.platform != "win32":
        return 0, 0, fallback_w, fallback_h
    u32 = ctypes.windll.user32
    vx = int(u32.GetSystemMetrics(SM_XVIRTUALSCREEN))
    vy = int(u32.GetSystemMetrics(SM_YVIRTUALSCREEN))
    vw = int(u32.GetSystemMetrics(SM_CXVIRTUALSCREEN)) or int(u32.GetSystemMetrics(0)) or fallback_w
    vh = int(u32.GetSystemMetrics(SM_CYVIRTUALSCREEN)) or int(u32.GetSystemMetrics(1)) or fallback_h
    return vx, vy, vw, vh


def _monitor_work_rect(monitor_index: int, fallback_w: int, fallback_h: int) -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) work area for the 1-based monitor_index."""
    if sys.platform != "win32":
        return 0, 0, fallback_w, fallback_h
    try:
        mons = win32api.EnumDisplayMonitors()
        idx = max(0, min(len(mons) - 1, int(monitor_index or 1) - 1))
        hmon = mons[idx][0]
        info = win32api.GetMonitorInfo(hmon)
        work = info.get("Work") or info.get("Monitor")
        if work and len(work) == 4:
            return int(work[0]), int(work[1]), int(work[2]), int(work[3])
    except Exception:
        pass
    u32 = ctypes.windll.user32
    return 0, 0, int(u32.GetSystemMetrics(0)) or fallback_w, int(u32.GetSystemMetrics(1)) or fallback_h


class SkydiveHUD:
    """Lightweight tkinter + Win32 click-through overlay and topmost control pill for Skydive."""

    def __init__(
        self,
        *,
        on_pause_toggle: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
    ) -> None:
        self._on_pause_toggle = on_pause_toggle
        self._on_stop = on_stop
        self._cmd_q: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._active = False
        self._lock = threading.Lock()

    def ensure_started(self) -> None:
        if sys.platform != "win32":
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            t = threading.Thread(target=self._run_tk_loop, daemon=True, name="skydive-hud")
            self._thread = t
            t.start()

    def show(self, status_text: str = "Skydive aktif", paused: bool = False, monitor_index: int = 1) -> None:
        self.ensure_started()
        self._active = True
        self._cmd_q.put(("show", (status_text, paused, int(monitor_index or 1))))

    def update_status(self, status_text: str, paused: bool = False) -> None:
        if self._active:
            self._cmd_q.put(("status", (status_text, paused)))

    def show_annotation(self, kind: str, **kwargs: Any) -> None:
        """Draw transient highlight ring, box, arrow, or label directly over any monitor without blocking clicks."""
        self.ensure_started()
        self._cmd_q.put(("annotate", {"kind": kind, **kwargs}))

    def clear_annotations(self) -> None:
        self._cmd_q.put(("clear_ann", None))

    def hide(self) -> None:
        self._active = False
        self._cmd_q.put(("hide", None))

    def destroy(self) -> None:
        self._active = False
        self._cmd_q.put(("destroy", None))

    def _run_tk_loop(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            return

        root = tk.Tk()
        root.withdraw()
        if sys.platform == "win32":
            _init_win32_dpi_awareness()
        fb_w, fb_h = root.winfo_screenwidth(), root.winfo_screenheight()
        vx, vy, vw, vh = _virtual_screen_rect(fb_w, fb_h)

        # 1) Click-through annotation canvas covering ALL monitors (virtual desktop)
        ann_win = tk.Toplevel(root)
        ann_win.title("LocalAI Skydive Overlay")
        ann_win.withdraw()
        ann_win.overrideredirect(True)
        ann_win.geometry(f"{vw}x{vh}+{vx}+{vy}")
        ann_win.attributes("-topmost", True)
        key_color = "#010203"
        ann_win.configure(bg=key_color)
        ann_win.attributes("-transparentcolor", key_color)
        canvas = tk.Canvas(ann_win, width=vw, height=vh, bg=key_color, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)

        def _make_click_through(win: Any) -> None:
            win.update_idletasks()
            hwnd = int(win.winfo_id())
            parent = win32gui.GetParent(hwnd) or hwnd
            ex = win32gui.GetWindowLong(parent, GWL_EXSTYLE)
            win32gui.SetWindowLong(
                parent,
                GWL_EXSTYLE,
                ex | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            )

        def _make_noactivate_topmost(win: Any) -> None:
            win.update_idletasks()
            hwnd = int(win.winfo_id())
            parent = win32gui.GetParent(hwnd) or hwnd
            ex = win32gui.GetWindowLong(parent, GWL_EXSTYLE)
            win32gui.SetWindowLong(parent, GWL_EXSTYLE, ex | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

        # 2) Bottom-center floating non-activating control pill on the target monitor
        pill_w, pill_h = 470, 44
        cur_mon = 1

        def _place_pill(mon_idx: int) -> tuple[int, int, int, int]:
            ml, mt, mr, mb = _monitor_work_rect(mon_idx, fb_w, fb_h)
            px = ml + max(0, ((mr - ml) - pill_w) // 2)
            py = max(mt + 12, mb - pill_h - 18)
            pill.geometry(f"{pill_w}x{pill_h}+{px}+{py}")
            return ml, mt, mr, mb

        pill = tk.Toplevel(root)
        pill.title("LocalAI Skydive HUD")
        pill.withdraw()
        pill.overrideredirect(True)
        pill.attributes("-topmost", True)
        pill.attributes("-alpha", 0.94)
        _place_pill(cur_mon)
        pill.configure(bg="#111626", highlightbackground="#7b96ff", highlightthickness=1)

        frame = tk.Frame(pill, bg="#111626")
        frame.pack(fill="both", expand=True, padx=10, pady=4)
        dot_lbl = tk.Label(frame, text="●", fg="#4ade80", bg="#111626", font=("Segoe UI", 11, "bold"))
        dot_lbl.pack(side="left", padx=(0, 6))
        msg_lbl = tk.Label(frame, text="Skydive aktif", fg="#eceff5", bg="#111626", font=("Segoe UI", 9, "bold"), anchor="w")
        msg_lbl.pack(side="left", fill="x", expand=True)

        def _run_async(fn: Callable[[], None] | None) -> None:
            if fn is None:
                return
            try:
                threading.Thread(target=fn, daemon=True, name="skydive-hud-btn").start()
            except Exception:
                pass

        pause_btn = tk.Button(
            frame, text="Duraklat", command=lambda: _run_async(self._on_pause_toggle),
            bg="#1e293b", fg="#e2e8f0", activebackground="#334155", activeforeground="#fff",
            bd=0, padx=9, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2",
        )
        pause_btn.pack(side="left", padx=(6, 4))
        stop_btn = tk.Button(
            frame, text="Durdur (Esc×2)", command=lambda: _run_async(self._on_stop),
            bg="#7f1d1d", fg="#fecaca", activebackground="#991b1b", activeforeground="#fff",
            bd=0, padx=9, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2",
        )
        stop_btn.pack(side="left")

        _make_click_through(ann_win)
        _make_noactivate_topmost(pill)

        border_ids: list[int] = []
        ann_ids: list[int] = []

        def _remove_ann(item_id: int) -> None:
            try:
                canvas.delete(item_id)
            except Exception:
                pass
            try:
                ann_ids.remove(item_id)
            except ValueError:
                pass

        def _clear_anns() -> None:
            for i in list(ann_ids):
                try:
                    canvas.delete(i)
                except Exception:
                    pass
            ann_ids.clear()

        def _draw_active_border(color: str, mon_idx: int) -> None:
            for item_id in border_ids:
                canvas.delete(item_id)
            border_ids.clear()
            ml, mt, mr, mb = _monitor_work_rect(mon_idx, fb_w, fb_h)
            x1 = (ml - vx) + 2
            y1 = (mt - vy) + 2
            x2 = (mr - vx) - 2
            y2 = (mb - vy) - 2
            border_ids.append(canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=3))

        def _refresh_virtual_bounds() -> None:
            nonlocal vx, vy, vw, vh
            nvx, nvy, nvw, nvh = _virtual_screen_rect(fb_w, fb_h)
            if (nvx, nvy, nvw, nvh) != (vx, vy, vw, vh):
                vx, vy, vw, vh = nvx, nvy, nvw, nvh
                ann_win.geometry(f"{vw}x{vh}+{vx}+{vy}")
                canvas.config(width=vw, height=vh)

        def _poll() -> None:
            nonlocal cur_mon
            while True:
                try:
                    cmd, payload = self._cmd_q.get_nowait()
                except queue.Empty:
                    break
                if cmd == "destroy":
                    _clear_anns()
                    try:
                        root.destroy()
                    except Exception:
                        pass
                    return
                if cmd == "show":
                    txt, is_paused, mon_idx = payload
                    cur_mon = int(mon_idx or 1)
                    _refresh_virtual_bounds()
                    _place_pill(cur_mon)
                    msg_lbl.config(text=str(txt)[:46])
                    dot_lbl.config(fg="#fbbf24" if is_paused else "#4ade80")
                    pause_btn.config(text="Devam" if is_paused else "Duraklat")
                    _draw_active_border("#fbbf24" if is_paused else "#7b96ff", cur_mon)
                    ann_win.deiconify()
                    pill.deiconify()
                    _make_click_through(ann_win)
                    _make_noactivate_topmost(pill)
                elif cmd == "status":
                    txt, is_paused = payload
                    msg_lbl.config(text=str(txt)[:46])
                    dot_lbl.config(fg="#fbbf24" if is_paused else "#4ade80")
                    pause_btn.config(text="Devam" if is_paused else "Duraklat")
                    _draw_active_border("#fbbf24" if is_paused else "#7b96ff", cur_mon)
                elif cmd == "annotate":
                    _refresh_virtual_bounds()
                    ann_win.deiconify()
                    _make_click_through(ann_win)
                    kind = payload.get("kind", "ring")
                    col = str(payload.get("color") or "#38bdf8")
                    if kind == "ring":
                        cx = int(payload.get("x", 0)) - vx
                        cy = int(payload.get("y", 0)) - vy
                        r = int(payload.get("radius", 22))
                        oid = canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=col, width=3)
                        ann_ids.append(oid)
                        root.after(900, lambda i=oid: _remove_ann(i))
                    elif kind == "box":
                        x1 = int(payload.get("x1", 0)) - vx
                        y1 = int(payload.get("y1", 0)) - vy
                        x2 = int(payload.get("x2", 100)) - vx
                        y2 = int(payload.get("y2", 100)) - vy
                        oid = canvas.create_rectangle(x1, y1, x2, y2, outline=col, width=3)
                        ann_ids.append(oid)
                        lbl = str(payload.get("label") or "").strip()
                        if lbl:
                            tid = canvas.create_text(x1 + 6, max(12, y1 - 14), text=lbl, anchor="w", fill=col, font=("Segoe UI", 11, "bold"))
                            ann_ids.append(tid)
                    elif kind == "arrow":
                        x1 = int(payload.get("x1", 0)) - vx
                        y1 = int(payload.get("y1", 0)) - vy
                        x2 = int(payload.get("x2", 120)) - vx
                        y2 = int(payload.get("y2", 120)) - vy
                        oid = canvas.create_line(x1, y1, x2, y2, arrow=tk.LAST, width=3, fill=col)
                        ann_ids.append(oid)
                        lbl = str(payload.get("label") or "").strip()
                        if lbl:
                            tid = canvas.create_text(x1 + 6, max(12, y1 - 14), text=lbl, anchor="w", fill=col, font=("Segoe UI", 11, "bold"))
                            ann_ids.append(tid)
                    elif kind == "label":
                        x = int(payload.get("x", 20)) - vx
                        y = int(payload.get("y", 60)) - vy
                        lbl = str(payload.get("label") or "").strip()
                        if lbl:
                            tid = canvas.create_text(x, y, text=lbl, anchor="nw", fill=col, font=("Segoe UI", 12, "bold"))
                            ann_ids.append(tid)
                    elif kind == "clear":
                        _clear_anns()
                elif cmd == "clear_ann":
                    _clear_anns()
                elif cmd == "hide":
                    _clear_anns()
                    ann_win.withdraw()
                    pill.withdraw()
            root.after(45, _poll)

        root.after(45, _poll)
        try:
            root.mainloop()
        except Exception:
            pass
