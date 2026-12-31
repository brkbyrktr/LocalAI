"""Skydive safety subsystem: physical mouse override, Esc×2 / Ctrl+Alt+X kill switch, blocklist, sensitive-action guard."""

from __future__ import annotations

import json
import math
import re
import sys
import threading
import time
from typing import Any, Callable

from core import paths as core_paths

SKYDIVE_CONFIG_FILE = core_paths.CONFIG_DIR / "skydive.json"

DEFAULT_SKYDIVE_CONFIG: dict[str, Any] = {
    "mouse_override_px": 35,
    "auto_hide_window": True,
    "show_annotations": True,
    "confirm_sensitive": True,
    "default_monitor": 1,
    "blocked_apps": ["keepass", "1password", "bitwarden", "credential manager", "kimlik bilgileri yöneticisi"],
}

SENSITIVE_KEYWORDS = (
    "öde", "ödeme", "ödemeyi", "satın al", "havale", "eft", "transfer", "onayla ve öde",
    "sil", "silme", "kalıcı sil", "hesabı sil", "kapat ve sil",
    "pay", "payment", "purchase", "buy now", "checkout", "wire transfer", "send money",
    "delete", "delete permanently", "remove account", "format disk", "empty recycle",
    "user account control", "kullanıcı hesabı denetimi",
)
_SENSITIVE_PATTERNS = [(kw, re.compile(rf"(?<!\w){re.escape(kw)}(?!\w)", re.IGNORECASE)) for kw in SENSITIVE_KEYWORDS]

_CFG_LOCK = threading.Lock()
_CFG_CACHE: tuple[tuple[int, int], dict[str, Any]] | None = None


def tr_lower(text: str) -> str:
    """Turkish-aware lowercase so 'İ' folds to 'i' instead of combining dot."""
    return str(text or "").replace("İ", "i").replace("I", "ı").lower()


def _copy_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    out = dict(cfg)
    out["blocked_apps"] = list(cfg.get("blocked_apps") or DEFAULT_SKYDIVE_CONFIG["blocked_apps"])
    return out


def load_skydive_config() -> dict[str, Any]:
    """Load config/skydive.json with mtime_ns+size cache so 50 Hz watcher causes zero disk churn."""
    global _CFG_CACHE
    if not SKYDIVE_CONFIG_FILE.is_file():
        return _copy_cfg(DEFAULT_SKYDIVE_CONFIG)
    try:
        st = SKYDIVE_CONFIG_FILE.stat()
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        return _copy_cfg(DEFAULT_SKYDIVE_CONFIG)

    with _CFG_LOCK:
        if _CFG_CACHE is not None and _CFG_CACHE[0] == sig:
            return _copy_cfg(_CFG_CACHE[1])

    cfg = _copy_cfg(DEFAULT_SKYDIVE_CONFIG)
    try:
        raw = json.loads(SKYDIVE_CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            # Support legacy "auto_hide" key seamlessly when "auto_hide_window" is absent
            if "auto_hide" in raw and "auto_hide_window" not in raw:
                raw = {**raw, "auto_hide_window": bool(raw["auto_hide"])}
            for k in DEFAULT_SKYDIVE_CONFIG:
                if k in raw:
                    cfg[k] = raw[k]
    except Exception:
        pass

    cfg["mouse_override_px"] = max(15, min(200, int(cfg.get("mouse_override_px") or 35)))
    cfg["auto_hide_window"] = bool(cfg.get("auto_hide_window", True))
    cfg["show_annotations"] = bool(cfg.get("show_annotations", True))
    cfg["confirm_sensitive"] = bool(cfg.get("confirm_sensitive", True))
    cfg["default_monitor"] = max(1, min(16, int(cfg.get("default_monitor") or 1)))
    if not isinstance(cfg.get("blocked_apps"), list):
        cfg["blocked_apps"] = list(DEFAULT_SKYDIVE_CONFIG["blocked_apps"])
    else:
        cfg["blocked_apps"] = [str(x).strip().lower() for x in cfg["blocked_apps"] if str(x).strip()][:40]

    with _CFG_LOCK:
        _CFG_CACHE = (sig, _copy_cfg(cfg))
    return _copy_cfg(cfg)


def save_skydive_config(patch: dict[str, Any]) -> dict[str, Any]:
    global _CFG_CACHE
    cfg = load_skydive_config()
    if "mouse_override_px" in patch:
        cfg["mouse_override_px"] = max(15, min(200, int(patch["mouse_override_px"] or 35)))
    if "auto_hide_window" in patch:
        cfg["auto_hide_window"] = bool(patch["auto_hide_window"])
    elif "auto_hide" in patch:
        cfg["auto_hide_window"] = bool(patch["auto_hide"])
    if "show_annotations" in patch:
        cfg["show_annotations"] = bool(patch["show_annotations"])
    if "confirm_sensitive" in patch:
        cfg["confirm_sensitive"] = bool(patch["confirm_sensitive"])
    if "default_monitor" in patch:
        cfg["default_monitor"] = max(1, min(16, int(patch["default_monitor"] or 1)))
    if "blocked_apps" in patch and isinstance(patch["blocked_apps"], list):
        cfg["blocked_apps"] = [str(x).strip().lower() for x in patch["blocked_apps"] if str(x).strip()][:40]
    core_paths.atomic_write_json(SKYDIVE_CONFIG_FILE, cfg)
    with _CFG_LOCK:
        _CFG_CACHE = None
    return _copy_cfg(cfg)


def is_blocked_window(title: str, blocked_apps: list[str] | None = None) -> bool:
    low = tr_lower(title).strip()
    if not low:
        return False
    bl = blocked_apps if blocked_apps is not None else load_skydive_config().get("blocked_apps", [])
    return any(b and tr_lower(b) in low for b in bl)


def classify_sensitive_action(action_desc: str, *, window_title: str = "", element: dict[str, Any] | None = None) -> str | None:
    """Return a concise Turkish reason if the action touches passwords, payments, deletion, or UAC."""
    if element and element.get("is_password"):
        return "Şifre alanına erişim / yazma"
    haystack = tr_lower(" ".join([
        str(action_desc or ""),
        str(window_title or ""),
        str((element or {}).get("name") or ""),
    ]))
    for kw, pat in _SENSITIVE_PATTERNS:
        if pat.search(haystack):
            return f"Hassas işlem algılandı ('{kw}')"
    return None


def _point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Euclidean distance from point (px, py) to segment [(x1, y1), (x2, y2)]."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-6:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg_len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


class SkydiveSafetyGuard:
    """Monitors physical mouse interference, Esc×2 and Ctrl+Alt+X emergency stops at 50 Hz."""

    def __init__(
        self,
        *,
        on_emergency_stop: Callable[[str], None] | None = None,
        on_pause_change: Callable[[bool, str], None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self.active = False
        self.paused = False
        self.stopped = False
        self.stop_reason = ""
        self._on_emergency_stop = on_emergency_stop
        self._on_pause_change = on_pause_change
        self._last_synthetic_prev: tuple[int, int] | None = None
        self._last_synthetic_pos: tuple[int, int] | None = None
        self._last_synthetic_ts: float = 0.0
        self._synthetic_in_flight = False
        self._watcher_thread: threading.Thread | None = None
        self._stop_watch = threading.Event()
        self._last_esc_ts: float = 0.0
        self._esc_was_down = False

    def set_callbacks(
        self,
        *,
        on_emergency_stop: Callable[[str], None] | None = None,
        on_pause_change: Callable[[bool, str], None] | None = None,
    ) -> None:
        with self._lock:
            if on_emergency_stop is not None:
                self._on_emergency_stop = on_emergency_stop
            if on_pause_change is not None:
                self._on_pause_change = on_pause_change

    def _fire_async(self, fn: Callable[..., Any] | None, *args: Any, name: str) -> None:
        if fn is None:
            return
        try:
            threading.Thread(target=fn, args=args, daemon=True, name=name).start()
        except Exception:
            pass

    def start(self) -> None:
        with self._lock:
            self.active = True
            self.paused = False
            self.stopped = False
            self.stop_reason = ""
            self._last_esc_ts = 0.0
            self._esc_was_down = False
            self._synthetic_in_flight = False
            self._last_synthetic_prev = None
            self._last_synthetic_pos = None
            self._last_synthetic_ts = 0.0
            self._stop_watch.clear()
            if self._watcher_thread is None or not self._watcher_thread.is_alive():
                t = threading.Thread(target=self._watch_loop, daemon=True, name="skydive-safety")
                self._watcher_thread = t
                t.start()

    def stop(self, reason: str = "Durduruldu") -> None:
        with self._lock:
            self.stopped = True
            self.paused = False
            self.active = False
            self.stop_reason = reason
            self._last_esc_ts = 0.0
            self._synthetic_in_flight = False
            self._stop_watch.set()

    def pause(self, reason: str = "Duraklatıldı", *, notify: bool = True) -> None:
        cb: Callable[[bool, str], None] | None = None
        with self._lock:
            if self.active and not self.stopped and not self.paused:
                self.paused = True
                self.stop_reason = reason
                if notify:
                    cb = self._on_pause_change
        if cb is not None:
            self._fire_async(cb, True, reason, name="skydive-pause-cb")

    def resume(self, *, notify: bool = True) -> None:
        cb: Callable[[bool, str], None] | None = None
        with self._lock:
            if self.active and not self.stopped and self.paused:
                self.paused = False
                self.stop_reason = ""
                self._last_synthetic_ts = time.monotonic()
                if sys.platform == "win32":
                    try:
                        import win32api
                        cur = win32api.GetCursorPos()
                        self._last_synthetic_prev = cur
                        self._last_synthetic_pos = cur
                    except Exception:
                        pass
                if notify:
                    cb = self._on_pause_change
        if cb is not None:
            self._fire_async(cb, False, "Devam ediyor...", name="skydive-resume-cb")

    def begin_synthetic_move(self, prev_pos: tuple[int, int], target_pos: tuple[int, int]) -> None:
        """Record intent before SetCursorPos so 50 Hz watcher never misclassifies synthetic motion."""
        with self._lock:
            self._synthetic_in_flight = True
            self._last_synthetic_prev = (int(prev_pos[0]), int(prev_pos[1]))
            self._last_synthetic_pos = (int(target_pos[0]), int(target_pos[1]))
            self._last_synthetic_ts = time.monotonic()

    def end_synthetic_move(self, final_pos: tuple[int, int]) -> None:
        with self._lock:
            self._synthetic_in_flight = False
            self._last_synthetic_prev = (int(final_pos[0]), int(final_pos[1]))
            self._last_synthetic_pos = (int(final_pos[0]), int(final_pos[1]))
            self._last_synthetic_ts = time.monotonic()

    def mark_synthetic_move(self, x: int, y: int, *, prev: tuple[int, int] | None = None) -> None:
        with self._lock:
            self._last_synthetic_prev = (int(prev[0]), int(prev[1])) if prev is not None else self._last_synthetic_pos
            self._last_synthetic_pos = (int(x), int(y))
            self._last_synthetic_ts = time.monotonic()

    def check_reason(self) -> str | None:
        with self._lock:
            if self.stopped:
                return self.stop_reason or "Skydive durduruldu."
            if self.paused:
                return self.stop_reason or "Skydive duraklatıldı."
            return None

    def wait_if_paused(self, timeout_sec: float = 120.0) -> bool:
        """Block while paused; return True if resumed, False if stopped/timed out."""
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            with self._lock:
                if self.stopped:
                    return False
                if not self.paused:
                    return True
            time.sleep(0.08)
        return False

    def should_pause_for_cursor(
        self,
        cur_pos: tuple[int, int],
        prev_pos: tuple[int, int],
        override_px: int,
        now: float,
    ) -> bool:
        """Pure decision helper determining whether cur_pos represents physical user mouse interference."""
        with self._lock:
            if not self.active or self.paused or self.stopped:
                return False
            syn_prev = self._last_synthetic_prev
            syn_target = self._last_synthetic_pos
            syn_recent = (now - self._last_synthetic_ts) < 0.45
            in_flight = self._synthetic_in_flight

        if in_flight and syn_prev is not None and syn_target is not None:
            # Cursor anywhere along the active synthetic segment [prev -> target] is expected
            dist = _point_to_segment_dist(
                cur_pos[0], cur_pos[1],
                syn_prev[0], syn_prev[1],
                syn_target[0], syn_target[1],
            )
            return dist > override_px

        if syn_recent and syn_target is not None:
            if syn_prev is not None:
                dist = _point_to_segment_dist(
                    cur_pos[0], cur_pos[1],
                    syn_prev[0], syn_prev[1],
                    syn_target[0], syn_target[1],
                )
            else:
                dist = math.hypot(cur_pos[0] - syn_target[0], cur_pos[1] - syn_target[1])
            return dist > override_px

        return abs(cur_pos[0] - prev_pos[0]) > override_px or abs(cur_pos[1] - prev_pos[1]) > override_px

    def _watch_loop(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes
        import win32api
        user32 = ctypes.windll.user32
        prev_pos = win32api.GetCursorPos()

        while not self._stop_watch.is_set():
            try:
                now = time.monotonic()
                override_px = int(load_skydive_config().get("mouse_override_px", 35))

                # Esc x2 hardware kill switch
                esc_down = bool(user32.GetAsyncKeyState(0x1B) & 0x8000)
                if esc_down and not self._esc_was_down:
                    if (now - self._last_esc_ts) <= 0.55:
                        reason = "Esc×2 acil durdurma"
                        with self._lock:
                            em_cb = self._on_emergency_stop
                        self.stop(reason)
                        self._fire_async(em_cb, reason, name="skydive-esc-stop")
                        break
                    self._last_esc_ts = now
                self._esc_was_down = esc_down

                # Ctrl+Alt+X emergency kill switch
                if (
                    (user32.GetAsyncKeyState(0x11) & 0x8000)
                    and (user32.GetAsyncKeyState(0x12) & 0x8000)
                    and (user32.GetAsyncKeyState(0x58) & 0x8000)
                ):
                    reason = "Ctrl+Alt+X acil durdurma"
                    with self._lock:
                        em_cb = self._on_emergency_stop
                    self.stop(reason)
                    self._fire_async(em_cb, reason, name="skydive-hotkey-stop")
                    break

                # Physical mouse interference detector -> auto-pause (race-free segment tolerance)
                cur_pos = win32api.GetCursorPos()
                if self.should_pause_for_cursor(cur_pos, prev_pos, override_px, now):
                    self.pause("Fiziksel fare hareketi algılandı (duraklatıldı)", notify=True)
                prev_pos = cur_pos
            except Exception:
                pass
            time.sleep(0.02)
