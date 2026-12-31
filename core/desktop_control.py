"""Low-latency DPI-accurate Win32 SendInput desktop executor with full Turkish Unicode typing."""

from __future__ import annotations

import ctypes
import re
import sys
import time
from typing import Any, Callable

if sys.platform == "win32":
    import win32api
    import win32clipboard
    import win32con

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

VK_MAP: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11,
    "alt": 0x12, "menu": 0x12,
    "shift": 0x10,
    "win": 0x5B, "super": 0x5B, "meta": 0x5B,
    "enter": 0x0D, "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B, "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08, "bs": 0x08,
    "delete": 0x2E, "del": 0x2E,
    "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "insert": 0x2D,
    "capslock": 0x14, "numlock": 0x90, "apps": 0x5D,
    "printscreen": 0x2C, "prtsc": 0x2C,
    # Common punctuation keys for shortcuts like ctrl+-, ctrl++, ctrl+,
    "minus": 0xBD, "dash": 0xBD,
    "plus": 0xBB, "equal": 0xBB, "equals": 0xBB,
    "comma": 0xBC, "period": 0xBE, "dot": 0xBE,
    "slash": 0xBF, "backslash": 0xDC,
    "semicolon": 0xBA, "quote": 0xDE,
    "bracketleft": 0xDB, "bracketright": 0xDD,
    "grave": 0xC0,
    # System volume & media keys
    "volumemute": 0xAD, "mute": 0xAD,
    "volumedown": 0xAE, "volumeup": 0xAF,
    "nexttrack": 0xB0, "prevtrack": 0xB1,
    "mediastop": 0xB2, "playpause": 0xB3,
}
EXTENDED_VKS = frozenset({
    0x5B, 0x5C, 0x5D, 0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22,
    0x25, 0x26, 0x27, 0x28, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3, 0x2C,
})
for _i in range(1, 13):
    VK_MAP[f"f{_i}"] = 0x6F + _i


if sys.platform == "win32":
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.c_ulong),
            ("wParamL", ctypes.c_ushort),
            ("wParamH", ctypes.c_ushort),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("union", _INPUT_UNION)]

    def _send_inputs(items: list[_INPUT]) -> None:
        arr = (_INPUT * len(items))(*items)
        ctypes.windll.user32.SendInput(len(items), arr, ctypes.sizeof(_INPUT))


def _vk_for_key(key: str) -> int | None:
    tok = str(key or "").strip().lower()
    if tok == "-":
        return VK_MAP["minus"]
    if tok in ("+", "="):
        return VK_MAP["plus"]
    if tok in VK_MAP:
        return VK_MAP[tok]
    if len(tok) == 1 and ord(tok) < 128:
        code = ctypes.windll.user32.VkKeyScanW(ord(tok))
        if code != -1:
            return code & 0xFF
    return None


def _parse_hotkey_tokens(keys: str) -> list[str]:
    """Parse combos like 'ctrl+t', 'alt-tab', 'ctrl+-', 'ctrl++' without breaking minus/plus keys."""
    raw = str(keys or "").strip()
    if not raw:
        return []
    # Preserve trailing/standalone minus or plus when explicitly separated by '+'
    if "+" in raw:
        parts: list[str] = []
        raw_split = raw.split("+")
        i = 0
        while i < len(raw_split):
            tok = raw_split[i].strip()
            if tok:
                parts.append(tok)
            elif i > 0 and i == len(raw_split) - 1 and raw.endswith("++"):
                parts.append("+")
            i += 1
        return parts
    # Hyphen-separated shortcuts like 'alt-tab' or 'ctrl-c'
    return [p.strip() for p in re.split(r"\s*-\s*", raw) if p.strip()]


class DesktopController:
    """Executes real mouse/keyboard input on Windows while notifying safety guards of synthetic motion."""

    def __init__(
        self,
        *,
        mark_synthetic_cb: Callable[..., None] | None = None,
        begin_move_cb: Callable[[tuple[int, int], tuple[int, int]], None] | None = None,
        end_move_cb: Callable[[tuple[int, int]], None] | None = None,
    ) -> None:
        self._mark_synthetic_cb = mark_synthetic_cb
        self._begin_move_cb = begin_move_cb
        self._end_move_cb = end_move_cb

    def _notify_cursor(self, x: int, y: int, prev: tuple[int, int] | None = None) -> None:
        if self._mark_synthetic_cb is not None:
            try:
                if prev is not None:
                    self._mark_synthetic_cb(int(x), int(y), prev=prev)
                else:
                    self._mark_synthetic_cb(int(x), int(y))
            except TypeError:
                try:
                    self._mark_synthetic_cb(int(x), int(y))
                except Exception:
                    pass
            except Exception:
                pass

    def move_mouse(self, x: int, y: int, *, smooth: bool = True, duration_ms: int = 85) -> None:
        if sys.platform != "win32":
            return
        tx, ty = int(x), int(y)
        sx, sy = win32api.GetCursorPos()
        if self._begin_move_cb is not None:
            try:
                self._begin_move_cb((sx, sy), (tx, ty))
            except Exception:
                pass
        try:
            if not smooth or duration_ms <= 0:
                self._notify_cursor(tx, ty, prev=(sx, sy))
                win32api.SetCursorPos((tx, ty))
                return
            steps = max(4, min(14, duration_ms // 12))
            prev_pt = (sx, sy)
            for i in range(1, steps + 1):
                t = i / steps
                e = 1.0 - (1.0 - t) ** 3
                cx = int(round(sx + (tx - sx) * e))
                cy = int(round(sy + (ty - sy) * e))
                self._notify_cursor(cx, cy, prev=prev_pt)
                win32api.SetCursorPos((cx, cy))
                prev_pt = (cx, cy)
                time.sleep(0.008)
        finally:
            if self._end_move_cb is not None:
                try:
                    self._end_move_cb((tx, ty))
                except Exception:
                    pass

    def click(self, x: int, y: int, *, button: str = "left", clicks: int = 1, smooth: bool = True) -> str:
        if sys.platform != "win32":
            return "Yalnızca Windows'ta desteklenir."
        self.move_mouse(x, y, smooth=smooth)
        btn = str(button or "left").lower()
        if btn == "right":
            down, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        elif btn == "middle":
            down, up = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
        else:
            down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        n = max(1, min(3, int(clicks or 1)))
        for i in range(n):
            _send_inputs([
                _INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(0, 0, 0, down, 0, 0))),
                _INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(0, 0, 0, up, 0, 0))),
            ])
            if i + 1 < n:
                time.sleep(0.055)
        return f"Tıklandı: ({int(x)}, {int(y)}) [{btn} x{n}]"

    def drag(self, x1: int, y1: int, x2: int, y2: int, *, duration_ms: int = 220) -> str:
        if sys.platform != "win32":
            return "Yalnızca Windows'ta desteklenir."
        self.move_mouse(x1, y1, smooth=True, duration_ms=70)
        _send_inputs([_INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, 0)))])
        time.sleep(0.04)
        self.move_mouse(x2, y2, smooth=True, duration_ms=max(80, duration_ms))
        _send_inputs([_INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, 0)))])
        return f"Sürüklendi: ({int(x1)}, {int(y1)}) -> ({int(x2)}, {int(y2)})"

    def scroll(self, delta: int, *, x: int | None = None, y: int | None = None) -> str:
        if sys.platform != "win32":
            return "Yalnızca Windows'ta desteklenir."
        if x is not None and y is not None:
            self.move_mouse(x, y, smooth=False)
        # Positive delta scrolls up, negative scrolls down (120 per wheel notch)
        wheel_val = int(delta) * 120
        _send_inputs([
            _INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(0, 0, wheel_val & 0xFFFFFFFF, MOUSEEVENTF_WHEEL, 0, 0)))
        ])
        return f"Kaydırıldı: {delta}"

    def _type_clipboard(self, text: str) -> bool:
        prev_txt: str | None = None
        try:
            win32clipboard.OpenClipboard()
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                prev_txt = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
        except Exception:
            return False
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
        self.hotkey("ctrl+v")
        time.sleep(0.14)
        if prev_txt is not None:
            try:
                win32clipboard.OpenClipboard()
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(prev_txt, win32con.CF_UNICODETEXT)
            except Exception:
                pass
            finally:
                try:
                    win32clipboard.CloseClipboard()
                except Exception:
                    pass
        return True

    def type_unicode(self, text: str, *, clear_first: bool = False, press_enter: bool = False) -> str:
        if sys.platform != "win32":
            return "Yalnızca Windows'ta desteklenir."
        norm_text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
        if clear_first:
            self.hotkey("ctrl+a")
            time.sleep(0.03)
            self.hotkey("backspace")
            time.sleep(0.02)
        if len(norm_text) > 80 and self._type_clipboard(norm_text):
            pass
        else:
            batch: list[_INPUT] = []
            for ch in norm_text:
                if ch == "\n":
                    batch.append(_INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(0x0D, 0, 0, 0, 0))))
                    batch.append(_INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(0x0D, 0, KEYEVENTF_KEYUP, 0, 0))))
                else:
                    code = ord(ch)
                    batch.append(_INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0))))
                    batch.append(_INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))))
                if len(batch) >= 32:
                    _send_inputs(batch)
                    batch.clear()
                    time.sleep(0.008)
            if batch:
                _send_inputs(batch)
        if press_enter:
            time.sleep(0.03)
            self.hotkey("enter")
        return f"Yazıldı ({len(norm_text)} karakter{' + Enter' if press_enter else ''})"

    def hotkey(self, keys: str) -> str:
        if sys.platform != "win32":
            return "Yalnızca Windows'ta desteklenir."
        parts = _parse_hotkey_tokens(keys)
        vks = [v for p in parts if (v := _vk_for_key(p)) is not None]
        if not vks:
            return f"Geçersiz kısayol: {keys}"
        downs = [
            _INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(v, 0, KEYEVENTF_EXTENDEDKEY if v in EXTENDED_VKS else 0, 0, 0)))
            for v in vks
        ]
        ups = [
            _INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(v, 0, KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if v in EXTENDED_VKS else 0), 0, 0)))
            for v in reversed(vks)
        ]
        _send_inputs(downs)
        time.sleep(0.03)
        _send_inputs(ups)
        return f"Kısayol basıldı: {'+'.join(parts)}"


def execute_batch_actions(
    actions: list[dict[str, Any]],
    *,
    executor_fn: Callable[[dict[str, Any]], tuple[bool, str]],
    should_stop_fn: Callable[[], str | None] | None = None,
) -> tuple[bool, list[str]]:
    """Run an ordered chain of desktop actions in a single turn, halting immediately on safety pause/cancel."""
    logs: list[str] = []
    for idx, act in enumerate(actions[:12], start=1):
        if should_stop_fn is not None:
            stop_reason = should_stop_fn()
            if stop_reason:
                logs.append(f"[{idx}] Durduruldu: {stop_reason}")
                return False, logs
        ok, msg = executor_fn(act)
        logs.append(f"[{idx}] {msg}")
        if not ok:
            return False, logs
    return True, logs
