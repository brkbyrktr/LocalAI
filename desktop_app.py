"""Native Windows desktop shell (WebView2 + system tray + global hotkey) for LocalAI Studio.

Wraps the existing HTTP/WebSocket supervisor (http://127.0.0.1:8787) without replacing it,
preserving mobile APK connectivity, 0-VRAM passive AutoWake, and self_dev Blue/Green hot reloads.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
from ctypes import wintypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

if sys.platform != "win32":
    def _run_posix_browser_shell() -> int:
        root = Path(__file__).resolve().parent
        print("LocalAI Studio: Native masaüstü kabuğu Windows içindir; macOS/Linux için web sunucusu tarayıcıda açılıyor...")
        cmd = [sys.executable, str(root / "web_agent.py"), "--host", "127.0.0.1", "--port", "8787"]
        return subprocess.call(cmd, cwd=str(root))

    if __name__ == "__main__":
        raise SystemExit(_run_posix_browser_shell())
    raise SystemExit(0)

import httpx
import pystray
import webview
import win32api
import win32con
import win32event
import win32gui
import win32process
import winerror

import desktop_assets as da
from core import paths as core_paths, security as core_sec

PROD_ROOT = core_paths.APP_ROOT
VENV_PYTHONW = core_paths.find_venv_python(windowless=True)
VENV_PYTHON = core_paths.find_venv_python(windowless=False)
SUPERVISOR_PY = PROD_ROOT / "supervisor.py"
LOGS_DIR = core_paths.LOGS_DIR
DESKTOP_LOG = LOGS_DIR / "desktop_shell.log"
PROFILE_DIR = core_paths.PROFILE_DIR
STATE_FILE = core_paths.DESKTOP_STATE_FILE
CONFIG_FILE = core_paths.DESKTOP_CONFIG_FILE

STARTUP_VBS = (
    Path(os.environ.get("APPDATA", ""))
    / "Microsoft"
    / "Windows"
    / "Start Menu"
    / "Programs"
    / "Startup"
    / "LocalAI-AutoWake.vbs"
)

APP_TITLE = "LocalAI Studio"
APP_USER_MODEL_ID = "LocalAI.Studio.Desktop"
MUTEX_NAME = r"Local\LocalAI_Studio_Desktop_Mutex"
SHOW_EVENT_NAME = r"Local\LocalAI_Studio_Show_Event"

DEFAULT_PUBLIC_PORT = 8787
DEFAULT_CONTROL_PORT = 8786
DEFAULT_CONFIG: dict[str, Any] = {
    "hotkey": "Ctrl+Alt+Space",
    "close_to_tray": True,
    "notifications": True,
    "auto_wake_on_show": True,
    "devtools": False,
    "public_port": DEFAULT_PUBLIC_PORT,
    "control_port": DEFAULT_CONTROL_PORT,
}

# Win32 constants for hotkey / DWM
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_FALLBACK = 19

FALLBACK_LOADING_HTML = """<!DOCTYPE html>
<html lang="tr">
<head><meta charset="UTF-8" /><style>
html,body{height:100%;margin:0;background:#090a0f;color:#e5e9f5;font-family:"Segoe UI",sans-serif;display:flex;align-items:center;justify-content:center}
#retryBtn{display:none;margin-top:12px;padding:8px 18px;border-radius:999px;background:#233055;color:#dce4ff;border:1px solid rgba(123,150,255,.35);cursor:pointer}
</style></head>
<body><div style="text-align:center"><h2>LocalAI Studio</h2><div id="status">Sunucuya bağlanılıyor...</div><button id="retryBtn" onclick="window.pywebview?.api?.reload_ui()">Yeniden Dene</button></div></body></html>
"""

SPLASH_HTML_PATH = PROD_ROOT / "web_ui" / "splash.html"
MIN_SPLASH_SEC = 1.85


def _load_splash_html() -> str:
    try:
        if SPLASH_HTML_PATH.is_file():
            return SPLASH_HTML_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        LOG.warning("Failed to load splash.html: %s", exc)
    return FALLBACK_LOADING_HTML


def _setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("localai.desktop")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        fh = logging.FileHandler(str(DESKTOP_LOG), encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    except OSError:
        pass
    return logger


LOG = _setup_logging()


def _init_win32_process() -> None:
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    with contextlib.suppress(Exception):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def _load_json(path: Path, defaults: dict[str, Any]) -> dict[str, Any]:
    data = dict(defaults)
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update(raw)
        except Exception as exc:
            LOG.warning("JSON read failed for %s: %s", path.name, exc)
    return data


def _save_json(path: Path, data: dict[str, Any]) -> None:
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        LOG.warning("JSON write failed for %s: %s", path.name, exc)


def _validated_geometry(state: dict[str, Any]) -> dict[str, Any]:
    vx = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
    vy = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
    vw = max(800, win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN))
    vh = max(600, win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN))
    pw = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
    ph = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)

    w = int(state.get("width") or min(1440, max(1080, int(pw * 0.86))))
    h = int(state.get("height") or min(900, max(700, int(ph * 0.86))))
    w = max(900, min(w, vw))
    h = max(620, min(h, vh))

    x = state.get("x")
    y = state.get("y")
    if isinstance(x, int) and isinstance(y, int):
        if x < vx - w + 120 or x > vx + vw - 120 or y < vy - 40 or y > vy + vh - 80:
            x, y = None, None
    else:
        x, y = None, None

    return {
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "maximized": bool(state.get("maximized", False)),
    }


def _parse_hotkey(spec: str) -> tuple[int, int] | None:
    """Parse human-readable shortcut like 'Ctrl+Alt+Space' into (modifiers, vk)."""
    mods = MOD_NOREPEAT
    key_tok = ""
    for raw in str(spec or "").split("+"):
        tok = raw.strip().lower()
        if not tok:
            continue
        if tok in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif tok == "alt":
            mods |= MOD_ALT
        elif tok == "shift":
            mods |= MOD_SHIFT
        elif tok in ("win", "meta", "super"):
            mods |= MOD_WIN
        else:
            key_tok = tok

    if not key_tok or mods == MOD_NOREPEAT:
        return None
    special = {
        "space": win32con.VK_SPACE,
        "enter": win32con.VK_RETURN,
        "tab": win32con.VK_TAB,
        "esc": win32con.VK_ESCAPE,
        "escape": win32con.VK_ESCAPE,
        "tilde": 0xC0,
        "`": 0xC0,
    }
    if key_tok in special:
        return mods, special[key_tok]
    if key_tok.startswith("f") and key_tok[1:].isdigit():
        num = int(key_tok[1:])
        if 1 <= num <= 12:
            return mods, 0x70 + (num - 1)
    if len(key_tok) == 1 and key_tok.isalnum():
        return mods, ord(key_tok.upper())
    return None


def _is_tray_autostart_enabled() -> bool:
    if not STARTUP_VBS.is_file():
        return False
    try:
        return "desktop_app.py" in STARTUP_VBS.read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def _set_tray_autostart(enabled: bool) -> bool:
    """Switch Startup VBS between desktop tray mode and server-only passive mode."""
    py_exe = str(VENV_PYTHONW if VENV_PYTHONW.is_file() else VENV_PYTHON)
    if enabled:
        vbs = (
            'Set shell = CreateObject("WScript.Shell")\n'
            f'shell.CurrentDirectory = "{PROD_ROOT}"\n'
            f'cmd = """{py_exe}"" ""{PROD_ROOT / "desktop_app.py"}"" --tray --start-passive"\n'
            "shell.Run cmd, 0, False\n"
        )
    else:
        vbs = (
            'Set fso = CreateObject("Scripting.FileSystemObject")\n'
            'Set shell = CreateObject("WScript.Shell")\n'
            "portUp = False\n"
            "On Error Resume Next\n"
            'Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")\n'
            "http.setTimeouts 800, 800, 800, 800\n"
            'http.Open "GET", "http://127.0.0.1:8787/api/state", False\n'
            "http.Send\n"
            "If Err.Number = 0 And http.Status = 200 Then portUp = True\n"
            "On Error GoTo 0\n"
            "If Not portUp Then\n"
            f'    shell.CurrentDirectory = "{PROD_ROOT}"\n'
            f'    cmd = """{py_exe}"" ""{SUPERVISOR_PY}"" --host 0.0.0.0 --port 8787 --no-browser --start-passive"\n'
            "    shell.Run cmd, 0, False\n"
            "End If\n"
        )
    try:
        STARTUP_VBS.parent.mkdir(parents=True, exist_ok=True)
        STARTUP_VBS.write_text(vbs, encoding="utf-8")
        return True
    except OSError as exc:
        LOG.warning("Failed to update startup VBS: %s", exc)
        return False


def _kill_pid_tree(pid: int) -> None:
    if pid <= 0:
        return
    with contextlib.suppress(Exception):
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


_ICON_HANDLES: list[int] = []


def _stamp_shortcut_app_id(icon_path: Path) -> None:
    """Stamp AppUserModelID + icon onto LocalAI Studio Start Menu / Desktop shortcuts if present."""
    if sys.platform != "win32" or not icon_path.is_file():
        return
    with contextlib.suppress(Exception):
        from win32com.propsys import pscon, propsys  # type: ignore[import-not-found]
        from win32com.shell import shellcon  # type: ignore[import-not-found]

        candidates = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{APP_TITLE}.lnk",
            Path(os.environ.get("USERPROFILE", "")) / "Desktop" / f"{APP_TITLE}.lnk",
        ]
        for lnk in candidates:
            if not lnk.is_file():
                continue
            store = propsys.SHGetPropertyStoreFromParsingName(
                str(lnk),
                None,
                shellcon.GPS_READWRITE,
                propsys.IID_IPropertyStore,
            )
            store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(APP_USER_MODEL_ID))
            store.Commit()


def _apply_dark_titlebar_and_icon(hwnd: int, icon_path: Path) -> None:
    if not hwnd:
        return
    val = ctypes.c_int(1)
    for attr in (DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_USE_IMMERSIVE_DARK_MODE_FALLBACK):
        with contextlib.suppress(Exception):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(val),
                ctypes.sizeof(val),
            )
            if res == 0:
                break
    # Set window + class icons (DPI-aware) and AUMID relaunch icon resource so Windows 11 taskbar never falls back to pythonw.exe icon
    if icon_path.is_file():
        with contextlib.suppress(Exception):
            sm_size = max(16, int(win32api.GetSystemMetrics(win32con.SM_CXSMICON)))
            big_size = max(32, int(win32api.GetSystemMetrics(win32con.SM_CXICON)))
            h_small = win32gui.LoadImage(0, str(icon_path), win32con.IMAGE_ICON, sm_size, sm_size, win32con.LR_LOADFROMFILE)
            h_big = win32gui.LoadImage(0, str(icon_path), win32con.IMAGE_ICON, big_size, big_size, win32con.LR_LOADFROMFILE)
            set_cls = getattr(ctypes.windll.user32, "SetClassLongPtrW", None) or ctypes.windll.user32.SetClassLongW
            if h_small:
                _ICON_HANDLES.append(int(h_small))
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, h_small)
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, 2, h_small)  # ICON_SMALL2
                set_cls(wintypes.HWND(hwnd), -34, ctypes.c_void_p(int(h_small)))  # GCLP_HICONSM
            if h_big:
                _ICON_HANDLES.append(int(h_big))
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, h_big)
                set_cls(wintypes.HWND(hwnd), -14, ctypes.c_void_p(int(h_big)))  # GCLP_HICON
        with contextlib.suppress(Exception):
            from win32com.propsys import pscon, propsys  # type: ignore[import-not-found]

            py_exe = str(VENV_PYTHONW if VENV_PYTHONW.is_file() else VENV_PYTHON)
            store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
            store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(APP_USER_MODEL_ID))
            store.SetValue(pscon.PKEY_AppUserModel_RelaunchIconResource, propsys.PROPVARIANTType(f"{icon_path},0"))
            store.SetValue(pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, propsys.PROPVARIANTType(APP_TITLE))
            store.SetValue(
                pscon.PKEY_AppUserModel_RelaunchCommand,
                propsys.PROPVARIANTType(f'"{py_exe}" "{PROD_ROOT / "desktop_app.py"}"'),
            )
            store.Commit()


def _force_foreground(hwnd: int) -> None:
    if not hwnd:
        return
    with contextlib.suppress(Exception):
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        fg = win32gui.GetForegroundWindow()
        cur_tid = win32api.GetCurrentThreadId()
        fg_tid = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
        attached = False
        try:
            if fg_tid and fg_tid != cur_tid:
                win32process.AttachThreadInput(fg_tid, cur_tid, True)
                attached = True
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached:
                win32process.AttachThreadInput(fg_tid, cur_tid, False)


class SingleInstanceGuard:
    """Win32 Named Mutex + ShowEvent so relaunches restore the existing window."""

    def __init__(self) -> None:
        self._mutex = win32event.CreateMutex(None, False, MUTEX_NAME)
        self.already_running = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
        self._show_event = win32event.CreateEvent(None, False, False, SHOW_EVENT_NAME)

    def signal_existing_to_show(self) -> None:
        with contextlib.suppress(Exception):
            ev = win32event.OpenEvent(win32con.EVENT_MODIFY_STATE, False, SHOW_EVENT_NAME)
            win32event.SetEvent(ev)
            win32api.CloseHandle(ev)

    def wait_for_show(self, timeout_ms: int = 400) -> bool:
        try:
            return win32event.WaitForSingleObject(self._show_event, timeout_ms) == win32event.WAIT_OBJECT_0
        except Exception:
            return False

    def close(self) -> None:
        with contextlib.suppress(Exception):
            win32api.CloseHandle(self._show_event)
        with contextlib.suppress(Exception):
            win32api.CloseHandle(self._mutex)


class SupervisorClient:
    """Probe, spawn, wake, and cleanly shut down LocalAI supervisor.py."""

    def __init__(self, public_port: int, control_port: int) -> None:
        self.public_port = public_port
        self.control_port = control_port
        self.public_url = f"http://127.0.0.1:{public_port}"
        self.control_url = f"http://127.0.0.1:{control_port}"

    def fetch_state(self, timeout: float = 1.6) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=timeout) as hc:
                r = hc.get(f"{self.public_url}/api/state")
                if r.status_code == 200:
                    data = r.json()
                    return data if isinstance(data, dict) else None
        except Exception:
            pass
        return None

    def wake_fast(self) -> bool:
        try:
            with httpx.Client(timeout=2.5) as hc:
                r = hc.post(f"{self.public_url}/api/wake", json={"fast": True})
                return r.status_code == 200
        except Exception:
            return False

    def sleep_passive(self) -> bool:
        try:
            with httpx.Client(timeout=8.0) as hc:
                r = hc.post(f"{self.public_url}/api/sleep", json={})
                return r.status_code == 200
        except Exception:
            return False

    def spawn_supervisor(self, *, start_passive: bool = False) -> None:
        py_exe = str(VENV_PYTHONW if VENV_PYTHONW.is_file() else VENV_PYTHON)
        bind_host = core_sec.default_bind_host()
        cmd = [
            py_exe,
            str(SUPERVISOR_PY),
            "--host", bind_host,
            "--port", str(self.public_port),
            "--control-port", str(self.control_port),
            "--no-browser",
        ]
        if start_passive:
            cmd.append("--start-passive")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOGS_DIR / "supervisor_desktop.log", "ab") as log_fp:
            subprocess.Popen(
                cmd,
                cwd=str(PROD_ROOT),
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
        LOG.info("Spawned supervisor (passive=%s)", start_passive)

    def ensure_running(
        self,
        *,
        start_passive: bool = False,
        timeout_sec: float = 28.0,
        status_cb: Any = None,
    ) -> dict[str, Any] | None:
        st = self.fetch_state(timeout=1.2)
        if st is not None:
            return st
        if status_cb:
            status_cb("Arka plan sunucusu başlatılıyor...")
        self.spawn_supervisor(start_passive=start_passive)
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            st = self.fetch_state(timeout=1.4)
            if st is not None:
                return st
            time.sleep(0.45)
        return None

    def shutdown(self) -> bool:
        sup_pid = 0
        with httpx.Client(timeout=2.5) as hc:
            with contextlib.suppress(Exception):
                r = hc.get(f"{self.control_url}/control/status")
                if r.status_code == 200:
                    sup_pid = int(r.json().get("supervisor_pid") or 0)
            try:
                r = hc.post(f"{self.control_url}/control/shutdown")
                if r.status_code == 200:
                    deadline = time.monotonic() + 5.0
                    while time.monotonic() < deadline:
                        if self.fetch_state(timeout=0.5) is None:
                            LOG.info("Supervisor shut down gracefully via /control/shutdown")
                            return True
                        time.sleep(0.25)
            except Exception as exc:
                LOG.info("Graceful shutdown unavailable (%s); falling back to PID termination", exc)

        if sup_pid > 0:
            LOG.info("Terminating supervisor PID tree %s", sup_pid)
            _kill_pid_tree(sup_pid)
            return True
        return False


class DesktopBridge:
    """JavaScript API exposed at window.pywebview.api (no non-underscore internal attrs)."""

    def __init__(self, app: DesktopShell) -> None:
        self._app = app

    def get_shell_info(self) -> dict[str, Any]:
        return {
            "desktop": True,
            "hotkey": str(self._app._cfg.get("hotkey") or "Ctrl+Alt+Space"),
            "close_to_tray": bool(self._app._cfg.get("close_to_tray", True)),
        }

    def pick_path(self, mode: str = "folder") -> dict[str, Any]:
        return self._app._pick_path_dialog(mode)

    def open_external(self, url: str) -> bool:
        clean = str(url or "").strip()
        parsed = urllib.parse.urlparse(clean)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        with contextlib.suppress(Exception):
            webbrowser.open(clean)
            return True
        return False

    def notify(self, title: str, body: str) -> bool:
        return self._app._notify_if_unfocused(str(title or APP_TITLE), str(body or ""))

    def reload_ui(self) -> None:
        threading.Thread(target=self._app._connect_and_load, daemon=True).start()

    def skip_splash(self) -> None:
        self._app._splash_skipped.set()

    def set_tray_hint(self, running: bool, passive: bool, label: str = "") -> None:
        self._app._update_tray_state(running=bool(running), passive=bool(passive), online=True, detail=str(label or ""))

    def hide_for_skydive(self) -> None:
        threading.Thread(target=self._app.hide_window, daemon=True).start()

    def restore_from_skydive(self) -> None:
        threading.Thread(target=self._app.show_window, daemon=True).start()

    def quit_app(self, stop_server: bool = False) -> None:
        threading.Thread(target=self._app.quit, kwargs={"stop_server": bool(stop_server)}, daemon=True).start()


class DesktopShell:
    """Main desktop shell coordinator owning window, tray, hotkey, and lifecycle threads."""

    def __init__(self, args: argparse.Namespace) -> None:
        self._args = args
        self._cfg = _load_json(CONFIG_FILE, DEFAULT_CONFIG)
        if args.devtools:
            self._cfg["devtools"] = True
        self._state = _load_json(STATE_FILE, {})
        self._sup = SupervisorClient(
            public_port=int(self._cfg.get("public_port", DEFAULT_PUBLIC_PORT)),
            control_port=int(self._cfg.get("control_port", DEFAULT_CONTROL_PORT)),
        )
        self._icon_path = da.ensure_app_icon()
        self._window: webview.Window | None = None
        self._hwnd: int = 0
        self._tray: pystray.Icon | None = None
        self._stop_event = threading.Event()
        self._hotkey_tid: int = 0
        self._quitting = False
        self._visible = not bool(args.tray)
        self._ui_loaded = False
        self._splash_skipped = threading.Event()
        self._splash_done_once = False
        self._lock = threading.Lock()
        self._save_timer: threading.Timer | None = None

        # Cached server status for tray UI
        self._srv_online = False
        self._srv_running = False
        self._srv_passive = False
        self._tray_state_key: da.TrayState = "offline"
        self._tray_tooltip = f"{APP_TITLE} — Başlatılıyor..."
        self._last_notify_ts = 0.0
        self._prev_running: bool | None = None
        self._icons: dict[da.TrayState, Any] = {
            "active": da.render_tray_icon("active", 64),
            "running": da.render_tray_icon("running", 64),
            "passive": da.render_tray_icon("passive", 64),
            "offline": da.render_tray_icon("offline", 64),
        }

    def _resolve_hwnd(self) -> int:
        if self._hwnd and win32gui.IsWindow(self._hwnd):
            return self._hwnd
        with contextlib.suppress(Exception):
            if self._window is not None and getattr(self._window, "native", None) is not None:
                h = int(self._window.native.Handle.ToInt64())
                if h and win32gui.IsWindow(h):
                    self._hwnd = h
                    return h
        with contextlib.suppress(Exception):
            h = win32gui.FindWindow(None, APP_TITLE)
            if h:
                self._hwnd = h
                return h
        return 0

    def _is_window_focused(self) -> bool:
        if not self._visible:
            return False
        hwnd = self._resolve_hwnd()
        if not hwnd:
            return False
        with contextlib.suppress(Exception):
            if win32gui.IsIconic(hwnd):
                return False
            return win32gui.GetForegroundWindow() == hwnd
        return False

    def _notify_if_unfocused(self, title: str, body: str) -> bool:
        if not self._cfg.get("notifications", True):
            return False
        if self._is_window_focused():
            return False
        now = time.monotonic()
        if (now - self._last_notify_ts) < 3.0:
            return False
        self._last_notify_ts = now
        if self._tray is not None:
            with contextlib.suppress(Exception):
                self._tray.notify(body[:220], title[:64])
                return True
        return False

    def _pick_path_dialog(self, mode: str = "folder") -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "path": ""}
        dlg_type = webview.FileDialog.OPEN if str(mode).lower() == "file" else webview.FileDialog.FOLDER
        try:
            res = self._window.create_file_dialog(dlg_type)
            if res and len(res) > 0:
                return {"ok": True, "path": str(res[0])}
            return {"ok": False, "path": ""}
        except Exception as exc:
            LOG.warning("Native file dialog error: %s", exc)
            return {"ok": False, "path": "", "error": str(exc)}

    def _set_loading_status(
        self,
        text: str,
        *,
        pct: int | None = None,
        stage: int | None = None,
        show_retry: bool = False,
    ) -> None:
        if self._window is None or self._ui_loaded:
            return
        msg_js = json.dumps(text)
        pct_js = "null" if pct is None else str(int(pct))
        stage_js = "null" if stage is None else str(int(stage))
        retry_disp = "'inline-block'" if show_retry else "'none'"
        sp_disp = "'none'" if show_retry else "'inline-block'"
        with contextlib.suppress(Exception):
            if show_retry:
                self._window.evaluate_js(
                    f"(() => {{"
                    f"if(window.localaiSplash?.setError){{window.localaiSplash.setError({msg_js});return;}}"
                    f"const s=document.getElementById('status'); if(s) s.textContent={msg_js};"
                    f"const r=document.getElementById('retryBtn'); if(r) r.style.display={retry_disp};"
                    f"const p=document.getElementById('sp'); if(p) p.style.display={sp_disp};"
                    f"}})();"
                )
            else:
                self._window.evaluate_js(
                    f"(() => {{"
                    f"if(window.localaiSplash?.setStage){{window.localaiSplash.setStage({pct_js},{msg_js},{stage_js});return;}}"
                    f"const s=document.getElementById('status'); if(s) s.textContent={msg_js};"
                    f"const r=document.getElementById('retryBtn'); if(r) r.style.display={retry_disp};"
                    f"const p=document.getElementById('sp'); if(p) p.style.display={sp_disp};"
                    f"}})();"
                )

    def _connect_and_load(self) -> None:
        self._ui_loaded = False
        boot_t0 = time.monotonic()
        interactive_first = (not self._args.tray) and (not self._splash_done_once)
        self._set_loading_status("Çekirdek arabirimi başlatılıyor...", pct=18, stage=0)
        if interactive_first:
            self._splash_skipped.wait(timeout=0.32)

        self._set_loading_status("Sunucu bağlantısı doğrulanıyor...", pct=42, stage=1)
        st = self._sup.ensure_running(
            start_passive=bool(self._args.start_passive or self._args.tray),
            status_cb=lambda msg: self._set_loading_status(msg, pct=52, stage=1),
        )
        if st is None:
            self._update_tray_state(running=False, passive=False, online=False)
            self._set_loading_status(f"Sunucu başlatılamadı ({LOGS_DIR} kontrol edin).", show_retry=True)
            return

        passive = bool(st.get("passive_mode", False))
        running = bool(st.get("running", False))
        self._update_tray_state(running=running, passive=passive, online=True)

        # Wake on interactive open (skip waking GPU when starting hidden in tray)
        if passive and not self._args.tray and self._cfg.get("auto_wake_on_show", True):
            self._set_loading_status("Pasif moddan uyandırılıyor...", pct=76, stage=2)
            self._sup.wake_fast()
        else:
            self._set_loading_status("Çalışma alanı ve modeller hazırlanıyor...", pct=84, stage=2)

        if self._window is not None and not self._quitting:
            if interactive_first:
                remaining = MIN_SPLASH_SEC - (time.monotonic() - boot_t0)
                if remaining > 0 and not self._splash_skipped.is_set():
                    self._splash_skipped.wait(timeout=remaining)
                with contextlib.suppress(Exception):
                    self._window.evaluate_js("window.localaiSplash?.finish?.();")
                time.sleep(0.28 if self._splash_skipped.is_set() else 0.56)
                self._splash_done_once = True
            self._window.load_url(self._sup.public_url)
            self._ui_loaded = True
            LOG.info("Loaded UI at %s", self._sup.public_url)

    def _update_tray_state(
        self,
        *,
        running: bool,
        passive: bool,
        online: bool,
        detail: str = "",
    ) -> None:
        with self._lock:
            self._srv_online = online
            self._srv_running = running
            self._srv_passive = passive
            if not online:
                key: da.TrayState = "offline"
                tip = f"{APP_TITLE} — Sunucu kapalı"
            elif running:
                key = "running"
                tip = f"{APP_TITLE} — Çalışıyor..."
            elif passive:
                key = "passive"
                tip = f"{APP_TITLE} — Pasif (0 VRAM)"
            else:
                key = "active"
                tip = f"{APP_TITLE} — Hazır"
            if detail:
                tip = f"{tip} ({detail})"[:120]
            icon_changed = key != self._tray_state_key
            tip_changed = tip != self._tray_tooltip
            self._tray_state_key = key
            self._tray_tooltip = tip

        if self._tray is not None:
            with contextlib.suppress(Exception):
                if icon_changed:
                    self._tray.icon = self._icons[key]
                if tip_changed:
                    self._tray.title = tip
                if icon_changed or tip_changed:
                    self._tray.update_menu()

    def _status_label(self) -> str:
        with self._lock:
            if not self._srv_online:
                return "Durum: Sunucu kapalı"
            if self._srv_running:
                return "Durum: Görev çalışıyor..."
            if self._srv_passive:
                return "Durum: Pasif (0 VRAM)"
            return "Durum: Aktif ve hazır"

    def _save_geometry_now(self) -> None:
        if self._window is None or not self._visible:
            return
        hwnd = self._resolve_hwnd()
        if not hwnd:
            return
        with contextlib.suppress(Exception):
            if win32gui.IsIconic(hwnd):
                return
            is_max = bool(win32gui.IsZoomed(hwnd))
            data = dict(self._state)
            data["maximized"] = is_max
            if not is_max:
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                w, h = right - left, bottom - top
                if w >= 600 and h >= 400:
                    data["x"] = int(left)
                    data["y"] = int(top)
                    data["width"] = int(w)
                    data["height"] = int(h)
            self._state = data
            _save_json(STATE_FILE, data)

    def _schedule_save_geometry(self) -> None:
        if self._save_timer is not None:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.6, self._save_geometry_now)
        self._save_timer.daemon = True
        self._save_timer.start()

    def show_window(self) -> None:
        if self._window is None or self._quitting:
            return
        self._visible = True
        with contextlib.suppress(Exception):
            self._window.show()
            self._window.restore()
        hwnd = self._resolve_hwnd()
        if hwnd:
            _apply_dark_titlebar_and_icon(hwnd, self._icon_path)
            _force_foreground(hwnd)
        # If started hidden in tray before UI finished loading, ensure connection now
        if not self._ui_loaded:
            threading.Thread(target=self._connect_and_load, daemon=True).start()
        elif self._srv_passive and self._cfg.get("auto_wake_on_show", True):
            threading.Thread(target=self._sup.wake_fast, daemon=True).start()
        # Focus prompt input for snappy keyboard flow
        with contextlib.suppress(Exception):
            self._window.evaluate_js("document.getElementById('promptInput')?.focus();")

    def hide_window(self) -> None:
        if self._window is None or self._quitting:
            return
        self._save_geometry_now()
        self._visible = False
        with contextlib.suppress(Exception):
            self._window.hide()

    def toggle_window(self) -> None:
        if self._visible and self._is_window_focused():
            self.hide_window()
        else:
            self.show_window()

    def _on_closing(self) -> bool:
        if self._quitting:
            return True
        if self._cfg.get("close_to_tray", True):
            self.hide_window()
            return False
        self._quitting = True
        self._cleanup_background()
        return True

    def _attach_webview_permissions(self) -> None:
        """Auto-grant Microphone permission solely to LocalAI Studio's loopback origin inside WebView2."""
        try:
            native = getattr(self._window, "native", None)
            wv = getattr(native, "webview", None)
            if wv is None:
                return
            from System import Action  # type: ignore[import-not-found]

            def _bind_core(core: Any) -> None:
                from Microsoft.Web.WebView2.Core import (  # type: ignore[import-not-found]
                    CoreWebView2PermissionKind,
                    CoreWebView2PermissionState,
                )

                def _on_perm(_sender: Any, args: Any) -> None:
                    uri = str(getattr(args, "Uri", "") or "")
                    if uri.startswith(self._sup.public_url) and args.PermissionKind == CoreWebView2PermissionKind.Microphone:
                        args.State = CoreWebView2PermissionState.Allow
                        args.Handled = True

                core.PermissionRequested += _on_perm
                LOG.info("WebView2 microphone permission handler attached for %s", self._sup.public_url)

            def _bind() -> None:
                try:
                    core = getattr(wv, "CoreWebView2", None)
                    if core is not None:
                        _bind_core(core)
                        return

                    def _on_init(_sender: Any, _args: Any) -> None:
                        try:
                            c2 = getattr(wv, "CoreWebView2", None)
                            if c2 is not None:
                                _bind_core(c2)
                        except Exception as init_exc:
                            LOG.warning("WebView2 init mic bind failed: %s", init_exc)

                    wv.CoreWebView2InitializationCompleted += _on_init
                    LOG.info("Waiting for CoreWebView2InitializationCompleted to bind mic permission")
                except Exception as bind_exc:
                    LOG.warning("WebView2 mic bind failed: %s", bind_exc)

            if getattr(wv, "IsHandleCreated", False):
                wv.Invoke(Action(_bind))
            else:
                _bind()
        except Exception as exc:
            LOG.warning("Could not attach WebView2 permission handler: %s", exc)

    def _tray_stop_skydive(self, _icon: Any, _item: Any) -> None:
        def _run() -> None:
            with contextlib.suppress(Exception):
                with httpx.Client(timeout=2.0) as hc:
                    hc.post(f"{self._sup.public_url}/api/skydive/stop")
            self.show_window()
        threading.Thread(target=_run, daemon=True).start()

    def _on_webview_ready(self) -> None:
        _stamp_shortcut_app_id(self._icon_path)
        hwnd = self._resolve_hwnd()
        if hwnd:
            _apply_dark_titlebar_and_icon(hwnd, self._icon_path)
            threading.Timer(0.4, lambda: _apply_dark_titlebar_and_icon(hwnd, self._icon_path)).start()
        self._attach_webview_permissions()
        if self._args.tray and self._window is not None:
            with contextlib.suppress(Exception):
                self._window.hide()
            self._visible = False
        self._start_background_services()
        self._connect_and_load()

    def _build_tray_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                lambda _i: "LocalAI Studio'yu Gizle" if (self._visible and self._is_window_focused()) else "LocalAI Studio'yu Göster",
                lambda _i, _it: threading.Thread(target=self.toggle_window, daemon=True).start(),
                default=True,
            ),
            pystray.MenuItem(lambda _i: self._status_label(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda _i: "Uyandır" if self._srv_passive else "Pasife Al (0 VRAM)",
                self._tray_toggle_sleep,
                enabled=lambda _i: self._srv_online and not self._srv_running,
            ),
            pystray.MenuItem("Skydive Durdur (Esc×2)", self._tray_stop_skydive),
            pystray.MenuItem("Arayüzü Yenile", lambda _i, _it: threading.Thread(target=self._connect_and_load, daemon=True).start()),
            pystray.MenuItem("Tarayıcıda Aç", lambda _i, _it: webbrowser.open(self._sup.public_url)),
            pystray.MenuItem("Log Klasörünü Aç", lambda _i, _it: os.startfile(str(LOGS_DIR)) if LOGS_DIR.is_dir() else None),
            pystray.MenuItem(
                "Windows ile Başlat (Tepsi)",
                self._tray_toggle_autostart,
                checked=lambda _i: _is_tray_autostart_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Sadece Pencereyi Kapat (Sunucu Açık)",
                lambda _i, _it: threading.Thread(target=self.quit, kwargs={"stop_server": False}, daemon=True).start(),
            ),
            pystray.MenuItem(
                "Tamamen Kapat (Pencere + Sunucu)",
                lambda _i, _it: threading.Thread(target=self.quit, kwargs={"stop_server": True}, daemon=True).start(),
            ),
        )

    def _tray_toggle_sleep(self, _icon: Any, _item: Any) -> None:
        def _run() -> None:
            if self._srv_passive:
                self._sup.wake_fast()
            else:
                self._sup.sleep_passive()
            st = self._sup.fetch_state(timeout=2.0)
            if st is not None:
                self._update_tray_state(
                    running=bool(st.get("running", False)),
                    passive=bool(st.get("passive_mode", False)),
                    online=True,
                )

        threading.Thread(target=_run, daemon=True).start()

    def _tray_toggle_autostart(self, _icon: Any, _item: Any) -> None:
        _set_tray_autostart(not _is_tray_autostart_enabled())
        if self._tray is not None:
            with contextlib.suppress(Exception):
                self._tray.update_menu()

    def _run_tray(self) -> None:
        self._tray = pystray.Icon(
            "LocalAIStudio",
            self._icons[self._tray_state_key],
            self._tray_tooltip,
            menu=self._build_tray_menu(),
        )
        try:
            self._tray.run()
        except Exception as exc:
            LOG.warning("Tray thread stopped: %s", exc)

    def _run_show_event_loop(self, guard: SingleInstanceGuard) -> None:
        while not self._stop_event.is_set():
            if guard.wait_for_show(400):
                LOG.info("Show event signaled by secondary launch")
                self.show_window()

    def _run_hotkey_loop(self) -> None:
        spec = str(self._cfg.get("hotkey") or "Ctrl+Alt+Space")
        parsed = _parse_hotkey(spec)
        if parsed is None:
            LOG.warning("Invalid hotkey config: %s", spec)
            return
        mods, vk = parsed
        user32 = ctypes.windll.user32
        self._hotkey_tid = win32api.GetCurrentThreadId()
        hotkey_id = 0x4C41  # 'LA'
        if not user32.RegisterHotKey(None, hotkey_id, mods, vk):
            LOG.warning("RegisterHotKey failed for %s (already in use?)", spec)
            return
        LOG.info("Registered global hotkey: %s", spec)
        msg = wintypes.MSG()
        try:
            while not self._stop_event.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and msg.wParam == hotkey_id:
                    threading.Thread(target=self.toggle_window, daemon=True).start()
        finally:
            with contextlib.suppress(Exception):
                user32.UnregisterHotKey(None, hotkey_id)

    def _run_poller(self) -> None:
        while not self._stop_event.is_set():
            st = self._sup.fetch_state(timeout=2.0)
            if st is None:
                self._update_tray_state(running=False, passive=False, online=False)
                self._prev_running = None
            else:
                running = bool(st.get("running", False))
                passive = bool(st.get("passive_mode", False))
                self._update_tray_state(running=running, passive=passive, online=True)
                if self._prev_running is True and not running:
                    self._notify_if_unfocused(APP_TITLE, "Ajan görevi tamamlandı.")
                self._prev_running = running

            wait_s = 5.0 if (self._visible or self._srv_running) else 15.0
            self._stop_event.wait(wait_s)

    def _start_background_services(self) -> None:
        threading.Thread(target=self._run_tray, daemon=True, name="tray").start()
        threading.Thread(target=self._run_poller, daemon=True, name="poller").start()
        if not self._args.no_hotkey:
            threading.Thread(target=self._run_hotkey_loop, daemon=True, name="hotkey").start()

    def _cleanup_background(self) -> None:
        self._stop_event.set()
        if self._hotkey_tid:
            with contextlib.suppress(Exception):
                ctypes.windll.user32.PostThreadMessageW(self._hotkey_tid, WM_QUIT, 0, 0)
        if self._tray is not None:
            with contextlib.suppress(Exception):
                self._tray.stop()

    def quit(self, *, stop_server: bool = False) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._save_geometry_now()
        self._cleanup_background()
        if stop_server:
            self._sup.shutdown()
        if self._window is not None:
            with contextlib.suppress(Exception):
                self._window.destroy()

    def run(self, guard: SingleInstanceGuard) -> int:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        geom = _validated_geometry(self._state)

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = bool(self._cfg.get("devtools", False))

        bridge = DesktopBridge(self)
        self._window = webview.create_window(
            APP_TITLE,
            html=_load_splash_html(),
            js_api=bridge,
            width=geom["width"],
            height=geom["height"],
            x=geom["x"],
            y=geom["y"],
            min_size=(900, 620),
            resizable=True,
            hidden=bool(self._args.tray),
            maximized=geom["maximized"],
            background_color="#090a0f",
            text_select=True,
            zoomable=True,
        )
        self._window.events.closing += self._on_closing
        self._window.events.moved += lambda *_a: self._schedule_save_geometry()
        self._window.events.resized += lambda *_a: self._schedule_save_geometry()

        threading.Thread(target=self._run_show_event_loop, args=(guard,), daemon=True, name="show-event").start()

        webview.start(
            self._on_webview_ready,
            gui="edgechromium",
            private_mode=False,
            storage_path=str(PROFILE_DIR),
            icon=str(self._icon_path),
            debug=bool(self._cfg.get("devtools", False)),
        )
        self._cleanup_background()
        return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LocalAI Studio native Windows desktop shell")
    p.add_argument("--tray", action="store_true", help="Start hidden in the system tray")
    p.add_argument("--start-passive", action="store_true", help="Start supervisor in 0-VRAM passive mode if not running")
    p.add_argument("--no-hotkey", action="store_true", help="Disable global Ctrl+Alt+Space hotkey")
    p.add_argument("--devtools", action="store_true", help="Enable WebView2 developer tools")
    return p.parse_args(argv)


def main() -> int:
    _init_win32_process()
    args = parse_args()
    guard = SingleInstanceGuard()
    if guard.already_running:
        LOG.info("Existing instance detected; signaling window to show")
        guard.signal_existing_to_show()
        guard.close()
        return 0
    try:
        shell = DesktopShell(args)
        return shell.run(guard)
    except Exception:
        LOG.exception("Fatal desktop shell error")
        return 1
    finally:
        guard.close()


if __name__ == "__main__":
    raise SystemExit(main())
