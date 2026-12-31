"""Portable path resolution, atomic file writes, and cross-platform tool discovery."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

NO_WINDOW_FLAG: int = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _default_user_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(base) / "LocalAI" if base else Path.home() / ".localai"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LocalAI"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) / "localai") if xdg else (Path.home() / ".local" / "share" / "localai")


def _is_writable_dir(path: Path) -> bool:
    if not path.exists():
        return False
    return os.access(str(path), os.W_OK)


def get_app_root() -> Path:
    env_base = (os.environ.get("LOCALAI_BASE_DIR") or "").strip()
    if env_base:
        return Path(env_base).resolve()
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    env_data = (os.environ.get("LOCALAI_DATA_DIR") or "").strip()
    if env_data:
        return Path(env_data).resolve()
    root = get_app_root()
    if _is_writable_dir(root):
        return root
    return _default_user_data_dir().resolve()


APP_ROOT: Path = get_app_root()
DATA_DIR: Path = get_data_dir()
WEB_UI_DIR: Path = APP_ROOT / "web_ui"
BIN_DIR: Path = DATA_DIR / "bin"
MODELS_DIR: Path = DATA_DIR / "models"
LOGS_DIR: Path = DATA_DIR / "logs"
CAPTURES_DIR: Path = DATA_DIR / "captures"
CONVS_DIR: Path = DATA_DIR / "conversations"
MEDIA_DIR: Path = CONVS_DIR / "media"
WEB_MEDIA_DIR: Path = DATA_DIR / "web_media"
CONFIG_DIR: Path = DATA_DIR / "config"
PROFILE_DIR: Path = DATA_DIR / "desktop-profile"
ASSETS_DIR: Path = APP_ROOT / "assets"

STATE_FILE: Path = DATA_DIR / "ui_state.json"
SECURITY_CONFIG_FILE: Path = DATA_DIR / "security_config.json"
MCP_CONFIG_FILE: Path = DATA_DIR / "mcp_servers.json"
PRESET_FILE: Path = DATA_DIR / "models-preset.ini"
DESKTOP_STATE_FILE: Path = DATA_DIR / "desktop_state.json"
DESKTOP_CONFIG_FILE: Path = DATA_DIR / "desktop_config.json"


def llama_server_exe_name() -> str:
    return "llama-server.exe" if sys.platform == "win32" else "llama-server"


def find_llama_server_exe() -> Path | None:
    env_exe = (os.environ.get("LOCALAI_LLAMA_SERVER") or "").strip()
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe)
    exe_name = llama_server_exe_name()
    for cand in (
        DATA_DIR / "bin" / "llama-cpp" / exe_name,
        APP_ROOT / "bin" / "llama-cpp" / exe_name,
        DATA_DIR / "bin" / exe_name,
    ):
        if cand.is_file():
            return cand
    found = shutil.which(exe_name) or shutil.which("llama-server")
    return Path(found) if found else None


def find_audiocpp_exe(name: str = "audiocpp_cli") -> Path | None:
    """Locate an audio.cpp executable (audiocpp_cli / audiocpp_server) without hardcoding paths."""
    env_key = "LOCALAI_AUDIOCPP_SERVER" if "server" in name else "LOCALAI_AUDIOCPP_CLI"
    env_exe = (os.environ.get(env_key) or "").strip()
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe)
    exe_name = f"{name}.exe" if sys.platform == "win32" else name
    roots = (
        DATA_DIR / "bin" / "audio-cpp",
        APP_ROOT / "bin" / "audio-cpp",
        DATA_DIR / "bin",
    )
    for root in roots:
        direct = root / exe_name
        if direct.is_file():
            return direct
        if root.is_dir():
            for match in root.glob(f"*/{exe_name}"):
                if match.is_file():
                    return match
            for match in root.glob(f"*/*/{exe_name}"):
                if match.is_file():
                    return match
    found = shutil.which(exe_name) or shutil.which(name)
    return Path(found) if found else None


def find_audiocpp_cli_exe() -> Path | None:
    return find_audiocpp_exe("audiocpp_cli")


def find_audiocpp_server_exe() -> Path | None:
    return find_audiocpp_exe("audiocpp_server")


def find_shell_command() -> list[str]:
    """Return cross-platform shell command prefix for executing a command string."""
    if sys.platform == "win32":
        pwsh = shutil.which("pwsh")
        if pwsh:
            return [pwsh, "-NoProfile", "-Command"]
        ps_win = shutil.which("powershell") or shutil.which("powershell.exe")
        if ps_win:
            return [ps_win, "-NoProfile", "-Command"]
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        return [comspec, "/C"]
    bash = shutil.which("bash")
    if bash:
        return [bash, "-lc"]
    sh = shutil.which("sh") or "/bin/sh"
    return [sh, "-c"]


def find_adb_exe() -> Path | None:
    """Locate adb executable without assuming a machine-specific folder."""
    env_adb = (os.environ.get("LOCALAI_ADB_EXE") or "").strip()
    if env_adb and Path(env_adb).is_file():
        return Path(env_adb)
    in_path = shutil.which("adb")
    if in_path:
        return Path(in_path)
    exe = "adb.exe" if sys.platform == "win32" else "adb"
    candidates: list[Path] = []
    for env_var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = (os.environ.get(env_var) or "").strip()
        if val:
            candidates.append(Path(val) / "platform-tools" / exe)
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA") or ""
        if local_app:
            candidates.append(Path(local_app) / "Android" / "Sdk" / "platform-tools" / exe)
        candidates.append(Path(r"C:\adb\adb.exe"))
        candidates.append(Path(r"C:\platform-tools\adb.exe"))
    else:
        candidates.append(Path.home() / "Android" / "Sdk" / "platform-tools" / exe)
        candidates.append(Path("/opt/homebrew/bin/adb"))
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def find_node_exe() -> str | None:
    found = shutil.which("node")
    if found:
        return found
    if sys.platform == "win32":
        for env_var in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env_var)
            if base:
                cand = Path(base) / "nodejs" / "node.exe"
                if cand.is_file():
                    return str(cand)
    return None


def find_rg_exe() -> str | None:
    found = shutil.which("rg")
    if found:
        return found
    if sys.platform == "win32":
        home = Path.home()
        local_app = Path(os.environ.get("LOCALAPPDATA") or "")
        candidates = [
            home / ".cargo" / "bin" / "rg.exe",
            home / "scoop" / "shims" / "rg.exe",
            local_app / "Microsoft" / "WinGet" / "Links" / "rg.exe",
        ]
        for cand in candidates:
            if cand.is_file():
                return str(cand)
    return None


def find_chrome_exe() -> str | None:
    if sys.platform == "win32":
        for env_var in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
            base = os.environ.get(env_var)
            if not base:
                continue
            for rel in (
                r"Google\Chrome\Application\chrome.exe",
                r"Microsoft\Edge\Application\msedge.exe",
            ):
                cand = Path(base) / rel
                if cand.is_file():
                    return str(cand)
        return None
    if sys.platform == "darwin":
        for cand in (
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
        ):
            if cand.is_file():
                return str(cand)
        return None
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def find_comfyui_dir() -> Path | None:
    env_dir = (os.environ.get("LOCALAI_COMFY_DIR") or "").strip()
    if env_dir:
        p = Path(env_dir)
        return p if p.is_dir() else None
    home = Path.home()
    for cand in (
        APP_ROOT / "ComfyUI",
        DATA_DIR / "ComfyUI",
        home / "Documents" / "ComfyUI",
        home / "ComfyUI",
    ):
        if cand.is_dir():
            return cand
    return None


def find_acestep_dir() -> Path | None:
    env_dir = (os.environ.get("LOCALAI_ACESTEP_DIR") or "").strip()
    if env_dir:
        p = Path(env_dir)
        return p if p.is_dir() else None
    home = Path.home()
    for cand in (
        APP_ROOT / "ACE-Step-1.5",
        DATA_DIR / "ACE-Step-1.5",
        home / "Downloads" / "ACE-Step-1.5",
        home / "ACE-Step-1.5",
    ):
        if cand.is_dir():
            return cand
    return None


def find_playwright_module() -> Path | None:
    for base in (APP_ROOT, DATA_DIR):
        cand = base / "mcp-playwright" / "node_modules" / "playwright" / "index.js"
        if cand.is_file():
            return cand
    return None


def find_venv_python(*, windowless: bool = False) -> Path:
    if sys.platform == "win32":
        exe = "pythonw.exe" if windowless else "python.exe"
        for root in (DATA_DIR, APP_ROOT):
            cand = root / ".venv" / "Scripts" / exe
            if cand.is_file():
                return cand
        if windowless:
            cur = Path(sys.executable)
            alt = cur.with_name("pythonw.exe")
            if alt.is_file():
                return alt
    else:
        for root in (DATA_DIR, APP_ROOT):
            cand = root / ".venv" / "bin" / "python"
            if cand.is_file():
                return cand
    return Path(sys.executable)


def default_workspace_dir() -> Path:
    env_ws = (os.environ.get("LOCALAI_DEFAULT_WORKSPACE") or "").strip()
    if env_ws and Path(env_ws).exists():
        return Path(env_ws).resolve()
    return APP_ROOT


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Write text atomically via sibling temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding=encoding)
        os.replace(str(tmp), str(path))
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, data: Any, *, indent: int = 2) -> None:
    """Serialize JSON and persist atomically."""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")


def is_pid_running(pid: int) -> bool:
    """Return True if a process with the given PID appears to be alive on Windows, macOS, or Linux."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            out = subprocess.check_output(
                ["tasklist", "/FI", f"PID eq {pid}"],
                text=True,
                timeout=5,
                creationflags=NO_WINDOW_FLAG,
            )
            return str(pid) in out
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def kill_process_tree(pid: int, *, timeout: float = 5.0) -> bool:
    """Terminate a process and its child processes across Windows, macOS, and Linux."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            proc = subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                creationflags=NO_WINDOW_FLAG,
            )
            return proc.returncode == 0
        except Exception:
            return False

    # POSIX (macOS / Linux): terminate process group first, then escalate to SIGKILL.
    sig_target_pg = None
    try:
        pgid = os.getpgid(pid)
        if pgid > 0 and pgid != os.getpgid(0):
            sig_target_pg = pgid
    except OSError:
        sig_target_pg = None

    sent = False
    try:
        if sig_target_pg is not None:
            os.killpg(sig_target_pg, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
        sent = True
    except ProcessLookupError:
        return False
    except OSError:
        pass

    deadline = time.monotonic() + min(0.8, max(0.1, timeout))
    while time.monotonic() < deadline and is_pid_running(pid):
        time.sleep(0.05)

    if is_pid_running(pid):
        try:
            if sig_target_pg is not None:
                os.killpg(sig_target_pg, signal.SIGKILL)
            else:
                os.kill(pid, signal.SIGKILL)
            sent = True
        except ProcessLookupError:
            pass
        except OSError:
            pass
    return sent
