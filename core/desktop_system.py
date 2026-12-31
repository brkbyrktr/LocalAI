"""Deterministic Windows System Control helpers for Skydive Pro (volume, brightness, clipboard, files, processes, power)."""

from __future__ import annotations

import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from core import desktop_control as dc, paths as core_paths

if sys.platform == "win32":
    import win32clipboard
    import win32con


def get_system_info() -> dict[str, Any]:
    """Return fast snapshot of CPU, RAM, disk, battery, GPU VRAM, and clock."""
    info: dict[str, Any] = {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "platform": sys.platform,
    }
    try:
        du = shutil.disk_usage(str(Path.home().anchor or "C:\\"))
        info["disk_free_gb"] = round(du.free / (1024 ** 3), 1)
        info["disk_total_gb"] = round(du.total / (1024 ** 3), 1)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            class _MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            ms = _MEMSTAT()
            ms.dwLength = ctypes.sizeof(_MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            info["ram_used_pct"] = int(ms.dwMemoryLoad)
            info["ram_free_gb"] = round(ms.ullAvailPhys / (1024 ** 3), 1)
            info["ram_total_gb"] = round(ms.ullTotalPhys / (1024 ** 3), 1)
        except Exception:
            pass
        try:
            class _POWER(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", ctypes.c_byte),
                    ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte),
                    ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong),
                    ("BatteryFullLifeTime", ctypes.c_ulong),
                ]
            ps = _POWER()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
                if ps.BatteryLifePercent <= 100:
                    info["battery_pct"] = int(ps.BatteryLifePercent)
                info["charging"] = ps.ACLineStatus == 1
        except Exception:
            pass
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.free,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).decode("utf-8", errors="ignore").strip().splitlines()
        if out:
            name, used, free, total, temp = [x.strip() for x in out[0].split(",")]
            info["gpu"] = f"{name} ({used}/{total} MiB, {free} MiB boş, {temp}°C)"
    except Exception:
        pass
    return info


def clipboard_get() -> str:
    if sys.platform != "win32":
        return ""
    try:
        win32clipboard.OpenClipboard()
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return str(win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) or "")
        return ""
    except Exception:
        return ""
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass


def clipboard_set(text: str) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(str(text), win32con.CF_UNICODETEXT)
        return True, f"Panoya kopyalandı ({len(text)} karakter)."
    except Exception as exc:
        return False, f"Panoya yazılamadı: {exc}"
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass


def _com_endpoint_volume() -> Any | None:
    """Acquire Windows IAudioEndpointVolume via pure comtypes (0 extra dependencies)."""
    if sys.platform != "win32":
        return None
    try:
        import comtypes
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

        class IAudioEndpointVolume(IUnknown):
            _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
            _methods_ = [
                COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], ctypes.c_void_p, "pNotify")),
                COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], ctypes.c_void_p, "pNotify")),
                COMMETHOD([], HRESULT, "GetChannelCount", (["out"], ctypes.POINTER(ctypes.c_uint), "pnChannelCount")),
                COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], ctypes.c_float, "fLevelDB"), (["in"], ctypes.POINTER(GUID), "pguidEventContext")),
                COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], ctypes.c_float, "fLevel"), (["in"], ctypes.POINTER(GUID), "pguidEventContext")),
                COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], ctypes.POINTER(ctypes.c_float), "pfLevelDB")),
                COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], ctypes.POINTER(ctypes.c_float), "pfLevel")),
                COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], ctypes.c_uint, "nChannel"), (["in"], ctypes.c_float, "fLevelDB"), (["in"], ctypes.POINTER(GUID), "pguidEventContext")),
                COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], ctypes.c_uint, "nChannel"), (["in"], ctypes.c_float, "fLevel"), (["in"], ctypes.POINTER(GUID), "pguidEventContext")),
                COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], ctypes.c_uint, "nChannel"), (["out"], ctypes.POINTER(ctypes.c_float), "pfLevelDB")),
                COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], ctypes.c_uint, "nChannel"), (["out"], ctypes.POINTER(ctypes.c_float), "pfLevel")),
                COMMETHOD([], HRESULT, "SetMute", (["in"], ctypes.c_int, "bMute"), (["in"], ctypes.POINTER(GUID), "pguidEventContext")),
                COMMETHOD([], HRESULT, "GetMute", (["out"], ctypes.POINTER(ctypes.c_int), "pbMute")),
            ]

        class IMMDevice(IUnknown):
            _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
            _methods_ = [
                COMMETHOD([], HRESULT, "Activate", (["in"], ctypes.POINTER(GUID), "iid"), (["in"], ctypes.c_uint, "dwClsCtx"), (["in"], ctypes.c_void_p, "pActivationParams"), (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "ppInterface")),
            ]

        class IMMDeviceEnumerator(IUnknown):
            _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            _methods_ = [
                COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], ctypes.c_int, "dataFlow"), (["in"], ctypes.c_uint, "dwStateMask"), (["out"], ctypes.POINTER(ctypes.c_void_p), "ppDevices")),
                COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ctypes.c_int, "dataFlow"), (["in"], ctypes.c_int, "role"), (["out"], ctypes.POINTER(ctypes.POINTER(IMMDevice)), "ppEndpoint")),
            ]

        comtypes.CoInitialize()
        clsid_enum = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
        enumerator = comtypes.CoCreateInstance(clsid_enum, interface=IMMDeviceEnumerator, clsctx=comtypes.CLSCTX_ALL)
        device = enumerator.GetDefaultAudioEndpoint(0, 1)  # eRender=0, eMultimedia=1
        raw_iface = device.Activate(ctypes.byref(IAudioEndpointVolume._iid_), comtypes.CLSCTX_ALL, None)
        return raw_iface.QueryInterface(IAudioEndpointVolume)
    except Exception:
        return None


def _try_volume_com(action: str, value: int = 0) -> tuple[bool, str] | None:
    ep = _com_endpoint_volume()
    if ep is None:
        return None
    try:
        if action == "mute":
            muted = bool(ep.GetMute())
            ep.SetMute(0 if muted else 1, None)
            return True, f"Ses {'açıldı' if muted else 'kapatıldı'}."
        if action == "set":
            pct = max(0, min(100, int(value)))
            ep.SetMasterVolumeLevelScalar(pct / 100.0, None)
            return True, f"Ses %{pct} olarak ayarlandı."
        if action in ("up", "down"):
            cur = float(ep.GetMasterVolumeLevelScalar())
            step = max(1, min(20, abs(int(value or 4)))) * 0.02
            nxt = min(1.0, cur + step) if action == "up" else max(0.0, cur - step)
            ep.SetMasterVolumeLevelScalar(nxt, None)
            return True, f"Ses %{round(nxt * 100)} olarak ayarlandı."
    except Exception:
        return None
    return None


def volume_control(action: str, value: int = 0) -> tuple[bool, str]:
    act = str(action or "").strip().lower()
    if act not in ("mute", "up", "down", "set"):
        return False, f"Bilinmeyen ses eylemi: {act}"
    com_res = _try_volume_com(act, value)
    if com_res is not None:
        return com_res
    # Graceful fallback via Win32 media keys
    ctrl = dc.DesktopController()
    if act == "mute":
        ctrl.hotkey("volumemute")
        return True, "Ses kapatıldı/açıldı (Mute toggle)."
    if act in ("up", "down"):
        steps = max(1, min(20, abs(int(value or 4))))
        key = "volumeup" if act == "up" else "volumedown"
        for _ in range(steps):
            ctrl.hotkey(key)
        return True, f"Ses {'artırıldı' if act == 'up' else 'kısıldı'} ({steps} kademe)."
    pct = max(0, min(100, int(value)))
    for _ in range(50):
        ctrl.hotkey("volumedown")
    for _ in range(round(pct / 2)):
        ctrl.hotkey("volumeup")
    return True, f"Ses yaklaşık %{pct} ayarlandı."


def set_brightness(percent: int) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    pct = max(0, min(100, int(percent)))
    ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{pct})"
    try:
        subprocess.run(
            [*core_paths.find_shell_command(), ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5.0,
            check=True,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        return True, f"Ekran parlaklığı %{pct} olarak ayarlandı."
    except Exception as exc:
        return False, f"Parlaklık değiştirilemedi (harici monitör olabilir): {exc}"


def find_user_files(query: str, folder: str = "", limit: int = 20) -> list[str]:
    home = Path.home()
    roots: list[Path] = []
    if folder:
        p = Path(folder).expanduser()
        if p.is_dir():
            roots = [p]
    if not roots:
        for nm in ("Desktop", "Downloads", "Documents"):
            d = home / nm
            if d.is_dir():
                roots.append(d)
    q = str(query or "").strip().lower()
    hits: list[str] = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".venv")]
            for fn in filenames:
                if not q or q in fn.lower():
                    hits.append(str(Path(dirpath) / fn))
                    if len(hits) >= limit:
                        return hits
    return hits


def list_processes(query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    ps = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 80 "
        "@{n='name';e={$_.ProcessName}}, @{n='pid';e={$_.Id}}, @{n='ram_mb';e={[math]::Round($_.WorkingSet64/1MB,1)}} "
        "| ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            [*core_paths.find_shell_command(), ps],
            stderr=subprocess.DEVNULL,
            timeout=5.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).decode("utf-8", errors="ignore").strip()
        rows = json.loads(out) if out else []
        if isinstance(rows, dict):
            rows = [rows]
        q = str(query or "").strip().lower()
        if q:
            rows = [r for r in rows if q in str(r.get("name") or "").lower()]
        return rows[:limit]
    except Exception:
        return []


def kill_process(target: str) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    t = str(target or "").strip()
    if not t:
        return False, "PID veya süreç adı gerekli."
    cmd = ["taskkill", "/F", "/PID", t] if t.isdigit() else ["taskkill", "/F", "/IM", t if t.lower().endswith(".exe") else f"{t}.exe"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, creationflags=core_paths.NO_WINDOW_FLAG)
        if r.returncode == 0:
            return True, f"Süreç sonlandırıldı: {t}"
        return False, (r.stderr or r.stdout or "Süreç kapatılamadı").strip()[:200]
    except Exception as exc:
        return False, f"Hata: {exc}"


def power_action(action: str) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Yalnızca Windows'ta desteklenir."
    act = str(action or "").strip().lower()
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return True, "Ekran kilitlendi."
    if act == "sleep":
        subprocess.Popen(
            ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        return True, "Uyku moduna geçiliyor."
    return False, f"Desteklenmeyen güç eylemi: {act}"


def run_desktop_shell(command: str, *, timeout: float = 20.0) -> tuple[bool, str]:
    """Run a quick command for Skydive system automation with zero console window flash."""
    cmd = str(command or "").strip()
    if not cmd:
        return False, "Komut boş."
    try:
        r = subprocess.run(
            [*core_paths.find_shell_command(), cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        combined = "\n".join(x for x in (out, f"[stderr]\n{err}" if err else "") if x).strip()
        if len(combined) > 3500:
            combined = combined[:2200] + "\n...[kısaltıldı]...\n" + combined[-1000:]
        return r.returncode == 0, combined or f"(çıkış kodu: {r.returncode})"
    except subprocess.TimeoutExpired:
        return False, f"Komut zaman aşımına uğradı ({timeout:.0f}s)."
    except Exception as exc:
        return False, f"Komut hatası: {exc}"


_DANGEROUS_SHELL_RE = re.compile(
    r"(?:"
    r"\b(?:remove-item|ri|rm|del|erase|rmdir|rd|format|diskpart|reg\s+(?:delete|add|import)|"
    r"stop-process|spps|kill|taskkill|shutdown|restart-computer|stop-computer|"
    r"set-executionpolicy|net\s+user|icacls|takeown|clear-content|clc|set-content|sc|"
    r"add-content|ac|out-file|new-item|ni|move-item|mv|mi|rename-item|rni|ren|"
    r"copy-item|cp|ci|invoke-expression|iex|invoke-webrequest|iwr|invoke-restmethod|irm|"
    r"invoke-command|icm|start-process|saps|curl|wget|certutil|bitsadmin|mshta|regsvr32|rundll32)\b|"
    r"(?:^|\s)-(?:enc|encodedcommand|e)\b|"
    r">>|>|\$\(|;|&&|\|\||`"
    r")",
    re.IGNORECASE,
)

_SAFE_READ_CMDS = frozenset({
    "get-date", "get-process", "gps", "ps", "get-service", "gsv",
    "get-childitem", "gci", "dir", "ls", "get-item", "gi",
    "get-content", "gc", "cat", "type", "get-location", "gl", "pwd",
    "get-computerinfo", "get-netipaddress", "get-netadapter", "get-netconnectionprofile",
    "get-volume", "get-psdrive", "get-disk", "get-ciminstance", "get-wmiobject",
    "get-startapps", "get-command", "gcm", "get-hotfix", "get-timezone", "get-uptime",
    "get-itemproperty", "gp", "get-member", "gm", "test-path", "resolve-dnsname",
    "whoami", "hostname", "ipconfig", "systeminfo", "echo", "write-output", "ver",
})

_SAFE_PIPE_CMDS = frozenset({
    "select-object", "select", "sort-object", "sort", "where-object", "where", "?",
    "format-table", "ft", "format-list", "fl", "measure-object", "measure",
    "convertto-json", "out-string", "group-object", "group", "findstr",
})


def is_mutating_shell_command(command: str) -> bool:
    """Defensive guard: allow only known read-only diagnostic commands without mutation/redirection."""
    cmd = str(command or "").strip()
    if not cmd:
        return False
    if _DANGEROUS_SHELL_RE.search(cmd):
        return True
    stages = [st.strip() for st in cmd.split("|")]
    if not stages or any(not st for st in stages):
        return True
    for idx, st in enumerate(stages):
        head = st.split(None, 1)[0].strip().lower()
        if idx == 0:
            if head not in _SAFE_READ_CMDS:
                return True
        else:
            if head not in _SAFE_PIPE_CMDS and head not in _SAFE_READ_CMDS:
                return True
    return False
