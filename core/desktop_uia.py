"""Windows UI Automation (UIA) element extractor and fast window manager for Skydive."""

from __future__ import annotations

import collections
import ctypes
import queue
import sys
import threading
import time
from typing import Any

if sys.platform == "win32":
    import win32api
    import win32con
    import win32gui
    import win32process

INTERACTIVE_TYPES = frozenset({
    "ButtonControl",
    "EditControl",
    "DocumentControl",
    "HyperlinkControl",
    "MenuItemControl",
    "TabItemControl",
    "ListItemControl",
    "TreeItemControl",
    "ComboBoxControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "SliderControl",
    "SplitButtonControl",
    "DataItemControl",
})

SHORT_ROLE = {
    "ButtonControl": "button",
    "EditControl": "input",
    "DocumentControl": "doc",
    "HyperlinkControl": "link",
    "MenuItemControl": "menu",
    "TabItemControl": "tab",
    "ListItemControl": "item",
    "TreeItemControl": "tree",
    "ComboBoxControl": "select",
    "CheckBoxControl": "checkbox",
    "RadioButtonControl": "radio",
    "SliderControl": "slider",
    "SplitButtonControl": "button",
    "DataItemControl": "cell",
}



def list_windows(*, max_items: int = 30) -> list[dict[str, Any]]:
    """List visible top-level desktop windows with title, HWND, rect, and foreground state."""
    if sys.platform != "win32":
        return []
    fg_hwnd = win32gui.GetForegroundWindow()
    results: list[dict[str, Any]] = []

    def _cb(hwnd: int, _extra: Any) -> bool:
        if len(results) >= max_items:
            return False
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = (win32gui.GetWindowText(hwnd) or "").strip()
        if not title or title.lower() in ("tk", "localai skydive hud", "localai skydive overlay"):
            return True
        try:
            rect = win32gui.GetWindowRect(hwnd)
        except Exception:
            return True
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        if w < 80 or h < 40:
            return True
        results.append({
            "hwnd": int(hwnd),
            "title": title[:120],
            "rect": [int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])],
            "foreground": hwnd == fg_hwnd,
            "minimized": bool(win32gui.IsIconic(hwnd)),
        })
        return True

    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return results


def get_foreground_info() -> dict[str, Any]:
    if sys.platform != "win32":
        return {"hwnd": 0, "title": "", "rect": [0, 0, 0, 0]}
    try:
        hwnd = win32gui.GetForegroundWindow()
        title = (win32gui.GetWindowText(hwnd) or "").strip() if hwnd else ""
        rect = list(win32gui.GetWindowRect(hwnd)) if hwnd else [0, 0, 0, 0]
        return {"hwnd": int(hwnd), "title": title, "rect": rect}
    except Exception:
        return {"hwnd": 0, "title": "", "rect": [0, 0, 0, 0]}


def focus_window(query: str) -> tuple[bool, str]:
    """Bring the first visible window whose title matches query to the foreground."""
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    q = str(query or "").strip().lower()
    if not q:
        return False, "Pencere başlığı belirtilmedi."
    matched: dict[str, Any] | None = None
    for w in list_windows(max_items=60):
        if q in w["title"].lower():
            matched = w
            break
    if matched is None:
        return False, f"'{query}' ile eşleşen açık pencere bulunamadı."
    hwnd = int(matched["hwnd"])
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        fg = win32gui.GetForegroundWindow()
        cur_tid = win32api.GetCurrentThreadId()
        fg_tid = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
        attached = False
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
            if fg_tid and fg_tid != cur_tid:
                win32process.AttachThreadInput(fg_tid, cur_tid, True)
                attached = True
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
            # If Windows still blocked focus, briefly pulse Alt (0x12) to unlock SetForegroundWindow
            if win32gui.GetForegroundWindow() != hwnd:
                ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
                ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
                win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached:
                win32process.AttachThreadInput(fg_tid, cur_tid, False)
        return True, f"Pencere odaklandı: {matched['title']}"
    except Exception as exc:
        return False, f"Pencere odaklanamadı: {exc}"


def window_command(action: str, target: str = "") -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    act = str(action or "").strip().lower()
    if act == "list":
        ws = list_windows(max_items=25)
        lines = [f"- {'[AKTİF] ' if w['foreground'] else ''}{w['title']}" for w in ws]
        return True, "Açık pencereler:\n" + ("\n".join(lines) if lines else "(yok)")
    if act == "focus":
        return focus_window(target)
    if act == "launch":
        from core import desktop_apps as da
        res = da.open_target(target, kind="auto")
        if res.get("ok"):
            return True, str(res.get("message") or f"Açıldı: {target}")
        return False, str(res.get("error") or f"Uygulama bulunamadı: {target}")
    if act in ("minimize", "maximize", "restore", "snap_left", "snap_right", "close"):
        hwnd = win32gui.GetForegroundWindow()
        if target:
            for w in list_windows(max_items=50):
                if target.lower() in w["title"].lower():
                    hwnd = int(w["hwnd"])
                    break
        if not hwnd:
            return False, "Hedef pencere bulunamadı."
        title = win32gui.GetWindowText(hwnd) or ""
        if act == "minimize":
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        elif act == "maximize":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        elif act == "restore":
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        elif act in ("snap_left", "snap_right"):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            try:
                hmon = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
                mon_info = win32api.GetMonitorInfo(hmon)
                ml, mt, mr, mb = mon_info["Work"]
            except Exception:
                ml, mt = 0, 0
                mr = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
                mb = win32api.GetSystemMetrics(win32con.SM_CYSCREEN) - 48
            mw = max(200, int(mr - ml))
            mh = max(200, int(mb - mt))
            x = int(ml) if act == "snap_left" else int(ml + mw // 2)
            win32gui.MoveWindow(hwnd, x, int(mt), mw // 2, mh, True)
        else:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        return True, f"Pencere işlemi ({act}): {title}"
    return False, f"Bilinmeyen pencere işlemi: {act}"


_UIA_CACHE_LOCK = threading.Lock()
_UIA_CACHE: tuple[tuple[Any, ...], float, list[dict[str, Any]]] | None = None
_UIA_Q: queue.Queue[tuple[dict[str, Any], threading.Event, list[Any]]] = queue.Queue()
_UIA_THREAD: threading.Thread | None = None
_UIA_START_LOCK = threading.Lock()


def wait_for_foreground_change(prev_hwnd: int, *, timeout_sec: float = 0.85, poll_sec: float = 0.015) -> bool:
    """Fast 15 ms polling waiting until a newly focused/launched window actually enters foreground."""
    if sys.platform != "win32":
        return False
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        cur = win32gui.GetForegroundWindow()
        if cur and cur != prev_hwnd:
            return True
        time.sleep(poll_sec)
    return False


def _uia_extract_impl(
    hwnd: int | None,
    max_elements: int,
    max_depth: int,
    monitor_rect: tuple[int, int, int, int] | None,
    auto: Any,
) -> list[dict[str, Any]]:
    elements: list[dict[str, Any]] = []
    target_hwnd = hwnd or win32gui.GetForegroundWindow()
    if not target_hwnd:
        return []
    root = auto.ControlFromHandle(target_hwnd)
    if root is None:
        return []

    seen_rects: set[tuple[int, int, int, int, str]] = set()
    next_id = 1
    win_top = 0
    chrome_cut = 135
    if sys.platform == "win32":
        try:
            win_top = int(win32gui.GetWindowRect(target_hwnd)[1])
        except Exception:
            win_top = 0
        try:
            dpi = int(ctypes.windll.user32.GetDpiForWindow(target_hwnd)) or 96
            chrome_cut = int(round(135 * (dpi / 96.0)))
        except Exception:
            chrome_cut = 135

    # Fast native C++ COM FindAll across ALL depths (finds Chrome/Electron buttons in ~6-25 ms!)
    try:
        uia_obj = auto.uiautomation._AutomationClient.instance().IUIAutomation
        ct_map = {
            50000: "ButtonControl",
            50002: "CheckBoxControl",
            50003: "ComboBoxControl",
            50004: "EditControl",
            50005: "HyperlinkControl",
            50007: "ListItemControl",
            50011: "MenuItemControl",
            50013: "RadioButtonControl",
            50015: "SliderControl",
            50019: "TabItemControl",
            50029: "DataItemControl",
            50030: "DocumentControl",
            50031: "SplitButtonControl",
        }
        ids = list(ct_map.keys())
        cond = uia_obj.CreatePropertyCondition(30003, ids[0])
        for cid in ids[1:]:
            cond = uia_obj.CreateOrCondition(cond, uia_obj.CreatePropertyCondition(30003, cid))
        found = root.Element.FindAll(4, cond)  # TreeScope_Descendants = 4
        total = min(found.Length if found else 0, max_elements * 6)
        raw_page: list[dict[str, Any]] = []
        raw_chrome: list[dict[str, Any]] = []
        for i in range(total):
            try:
                el = found.GetElement(i)
                if el.CurrentIsOffscreen:
                    continue
                br = el.CurrentBoundingRectangle
                if (br.right - br.left) < 6 or (br.bottom - br.top) < 6:
                    continue
                rect = [int(br.left), int(br.top), int(br.right), int(br.bottom)]
                if monitor_rect is not None:
                    ml, mt, mr, mb = monitor_rect
                    if rect[2] <= ml or rect[0] >= mr or rect[3] <= mt or rect[1] >= mb:
                        continue
                ctype = ct_map.get(int(el.CurrentControlType), "ButtonControl")
                name = str(el.CurrentName or "").strip()[:70]
                is_pw = bool(el.CurrentIsPassword)
                val_preview = "***" if is_pw else ""
                sig = (rect[0] // 4, rect[1] // 4, rect[2] // 4, rect[3] // 4, ctype)
                if (name or ctype in ("EditControl", "DocumentControl", "ButtonControl")) and sig not in seen_rects:
                    seen_rects.add(sig)
                    item = {
                        "role": SHORT_ROLE.get(ctype, ctype.replace("Control", "").lower()),
                        "name": name,
                        "value": val_preview,
                        "rect": rect,
                        "cx": int((rect[0] + rect[2]) // 2),
                        "cy": int((rect[1] + rect[3]) // 2),
                        "is_password": is_pw,
                        "source": "uia",
                    }
                    # Keep top browser chrome capped so page body (YouTube videos, Sort buttons, forms) is ALWAYS visible!
                    if (rect[1] - win_top) < chrome_cut:
                        if len(raw_chrome) < 28:
                            raw_chrome.append(item)
                    else:
                        if len(raw_page) < max_elements:
                            raw_page.append(item)
            except Exception:
                continue
        combined = raw_chrome + raw_page
        for idx, it in enumerate(combined[:max_elements], start=1):
            it["id"] = idx
            elements.append(it)
        if elements:
            return elements
    except Exception:
        pass

    queue_bfs: collections.deque[tuple[Any, int]] = collections.deque([(root, 0)])

    while queue_bfs and next_id <= max_elements:
        ctrl, depth = queue_bfs.popleft()
        if depth > max_depth:
            continue
        try:
            ctype = str(getattr(ctrl, "ControlTypeName", "") or "")
            is_off = bool(getattr(ctrl, "IsOffscreen", False))
            if not is_off and ctype in INTERACTIVE_TYPES:
                r = ctrl.BoundingRectangle
                if r and (r.right - r.left) >= 6 and (r.bottom - r.top) >= 6:
                    rect = [int(r.left), int(r.top), int(r.right), int(r.bottom)]
                    if monitor_rect is not None:
                        ml, mt, mr, mb = monitor_rect
                        if rect[2] <= ml or rect[0] >= mr or rect[3] <= mt or rect[1] >= mb:
                            continue
                    name = str(getattr(ctrl, "Name", "") or "").strip()[:70]
                    is_pw = False
                    try:
                        is_pw = bool(getattr(ctrl, "IsPassword", False))
                    except Exception:
                        is_pw = False
                    val_preview = ""
                    if is_pw:
                        val_preview = "***"
                    elif ctype in ("EditControl", "ComboBoxControl"):
                        try:
                            vp = ctrl.GetValuePattern()
                            if vp and vp.Value:
                                val_preview = str(vp.Value).strip()[:40]
                        except Exception:
                            pass
                    sig = (rect[0] // 4, rect[1] // 4, rect[2] // 4, rect[3] // 4, ctype)
                    if (name or ctype in ("EditControl", "DocumentControl", "ButtonControl")) and sig not in seen_rects:
                        seen_rects.add(sig)
                        elements.append({
                            "id": next_id,
                            "role": SHORT_ROLE.get(ctype, ctype.replace("Control", "").lower()),
                            "name": name,
                            "value": val_preview,
                            "rect": rect,
                            "cx": int((rect[0] + rect[2]) // 2),
                            "cy": int((rect[1] + rect[3]) // 2),
                            "is_password": is_pw,
                        })
                        next_id += 1
            if depth < max_depth:
                children = ctrl.GetChildren()
                for ch in children[:40]:
                    queue_bfs.append((ch, depth + 1))
        except Exception:
            continue
    return elements


def _uia_worker_loop() -> None:
    try:
        import comtypes
        import uiautomation as auto
        comtypes.CoInitialize()
    except Exception:
        return
    while True:
        params, done_ev, out_box = _UIA_Q.get()
        try:
            out_box.append(
                _uia_extract_impl(
                    params["hwnd"],
                    params["max_elements"],
                    params["max_depth"],
                    params["monitor_rect"],
                    auto,
                )
            )
        except Exception:
            out_box.append([])
        finally:
            done_ev.set()


def _ensure_uia_worker() -> None:
    global _UIA_THREAD
    with _UIA_START_LOCK:
        if _UIA_THREAD is None or not _UIA_THREAD.is_alive():
            _UIA_THREAD = threading.Thread(target=_uia_worker_loop, daemon=True, name="skydive-uia-com")
            _UIA_THREAD.start()


def extract_ui_elements(
    *,
    hwnd: int | None = None,
    max_elements: int = 110,
    max_depth: int = 7,
    monitor_rect: tuple[int, int, int, int] | None = None,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """Extract interactive UIA controls via persistent COM thread with 250 ms TTL cache (~20 ms warm)."""
    global _UIA_CACHE
    if sys.platform != "win32":
        return []
    target_hwnd = hwnd or win32gui.GetForegroundWindow()
    if not target_hwnd:
        return []
    cache_key = (int(target_hwnd), int(max_elements), int(max_depth), monitor_rect)
    now = time.monotonic()
    if use_cache:
        with _UIA_CACHE_LOCK:
            if _UIA_CACHE is not None and _UIA_CACHE[0] == cache_key and (now - _UIA_CACHE[1]) < 0.25:
                return [dict(el) for el in _UIA_CACHE[2]]
    _ensure_uia_worker()
    done_ev = threading.Event()
    out_box: list[Any] = []
    _UIA_Q.put(({
        "hwnd": int(target_hwnd),
        "max_elements": max_elements,
        "max_depth": max_depth,
        "monitor_rect": monitor_rect,
    }, done_ev, out_box))
    if not done_ev.wait(timeout=3.0) or not out_box:
        return []
    elements = out_box[0]
    with _UIA_CACHE_LOCK:
        _UIA_CACHE = (cache_key, time.monotonic(), [dict(el) for el in elements])
    return [dict(el) for el in elements]


def format_elements_table(elements: list[dict[str, Any]]) -> str:
    if not elements:
        return "(UIA öğe yok; OCR veya piksel kullan.)"
    uia_items = [el for el in elements if el.get("source") != "ocr"]
    ocr_items = [el for el in elements if el.get("source") == "ocr"]
    named_uia = [el for el in uia_items if el.get("name")]
    uia_pick = (named_uia[:40] if len(named_uia) >= 12 else uia_items[:40]) if ocr_items else (named_uia[:52] if len(named_uia) >= 12 else uia_items[:52])
    ocr_quota = max(0, 56 - len(uia_pick))
    chosen = uia_pick + ocr_items[:ocr_quota]
    lines: list[str] = []
    for el in chosen:
        pw = " [PW]" if el.get("is_password") else ""
        nm = f'"{el["name"][:48]}"' if el.get("name") else "-"
        val = f' v="{el["value"][:24]}"' if el.get("value") else ""
        lines.append(f'[{el["id"]}] {el["role"]} {nm}{val}{pw} {el["cx"]},{el["cy"]}')
    return "\n".join(lines)
