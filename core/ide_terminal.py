"""Multi-session ConPTY (Windows pywinpty) / POSIX PTY integrated terminal manager."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Callable

from core import paths as core_paths

LOG = logging.getLogger("localai.ide_terminal")
LOCAL_URL_RE = re.compile(r"https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0):(\d{2,5})(?:/[^\s\"'<>]*)?", re.IGNORECASE)


def _build_shell_argv(shell_id: str, shell_exe: str) -> list[str]:
    """Build unquoted argv list suitable for pywinpty 3.x ConPTY and POSIX PTY."""
    if shell_id in ("pwsh", "powershell"):
        return [shell_exe, "-NoLogo"]
    return [shell_exe]


def detect_shells() -> list[dict[str, str]]:
    shells: list[dict[str, str]] = []
    if sys.platform == "win32":
        for sid, label, exe in (
            ("pwsh", "PowerShell 7", "pwsh.exe"),
            ("powershell", "Windows PowerShell", "powershell.exe"),
            ("cmd", "Command Prompt", "cmd.exe"),
        ):
            found = shutil.which(exe)
            if found:
                shells.append({"id": sid, "label": label, "exe": found})
        git_bash_candidates = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "bin" / "bash.exe",
        )
        for git_bash in git_bash_candidates:
            if git_bash.is_file():
                shells.append({"id": "bash", "label": "Git Bash", "exe": str(git_bash)})
                break
        venv_py = core_paths.find_venv_python(windowless=False)
        if venv_py.is_file():
            shells.append({"id": "python", "label": "Python (.venv)", "exe": str(venv_py)})
    else:
        for sid, label, exe in (
            ("zsh", "Zsh", "zsh"),
            ("bash", "Bash", "bash"),
            ("sh", "Shell", "sh"),
            ("python", "Python", "python3"),
        ):
            found = shutil.which(exe)
            if found:
                shells.append({"id": sid, "label": label, "exe": found})
    if not shells:
        shells.append({"id": "default", "label": "Shell", "exe": os.environ.get("COMSPEC") or "/bin/sh"})
    return shells


def _resolve_shell(shell_id: str) -> dict[str, str]:
    avail = detect_shells()
    sid = str(shell_id or "").strip().lower()
    for s in avail:
        if s["id"] == sid or s["exe"].lower() == sid:
            return s
    return avail[0]


class TerminalSession:
    """Single interactive terminal process backed by ConPTY (winpty) on Windows or subprocess fallback."""

    def __init__(
        self,
        sid: str,
        *,
        shell: dict[str, str],
        cwd: Path,
        cols: int = 100,
        rows: int = 28,
    ) -> None:
        self.sid = sid
        self.shell_id = shell["id"]
        self.shell_label = shell["label"]
        self.shell_exe = shell["exe"]
        self.cwd = cwd.parent if cwd.is_file() else cwd
        self.cols = max(20, min(400, int(cols or 100)))
        self.rows = max(5, min(150, int(rows or 28)))
        self.created_at = time.time()
        self.alive = True
        self.backend = "subprocess"
        self.fallback_reason = ""
        self._proc: Any = None
        self._pty_master_fd: int | None = None
        self._lock = threading.Lock()
        self._ring: deque[str] = deque(maxlen=600)
        self._listeners: set[Callable[[str], None]] = set()
        self._on_url: Callable[[str], None] | None = None
        self._seen_urls: set[str] = set()
        self._reader: threading.Thread | None = None

    def start(self, on_url: Callable[[str], None] | None = None) -> None:
        self._on_url = on_url
        env = dict(os.environ)
        env["TERM"] = "xterm-256color"
        env["COLORTERM"] = "truecolor"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        env.pop("NO_COLOR", None)
        argv = _build_shell_argv(self.shell_id, self.shell_exe)

        if sys.platform == "win32":
            try:
                from winpty import PtyProcess  # type: ignore[import-not-found]
                # pywinpty 3.x requires an unquoted argv list (quoted strings fail shutil.which checks).
                self._proc = PtyProcess.spawn(
                    argv,
                    cwd=str(self.cwd),
                    env=env,
                    dimensions=(self.rows, self.cols),
                )
                self.backend = "conpty"
                self._reader = threading.Thread(target=self._read_loop_pty, daemon=True, name=f"pty-{self.sid}")
                self._reader.start()
                return
            except Exception as exc:
                self.fallback_reason = f"{type(exc).__name__}: {exc}"
                LOG.warning("ConPTY başlatılamadı (%s), subprocess moduna düşülüyor: %s", self.shell_label, self.fallback_reason)
        else:
            try:
                import fcntl
                import pty
                import struct
                import termios

                master_fd, slave_fd = pty.openpty()
                winsz = struct.pack("HHHH", self.rows, self.cols, 0, 0)
                try:
                    fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, winsz)
                except OSError:
                    pass
                self._proc = subprocess.Popen(
                    argv,
                    cwd=str(self.cwd),
                    stdin=slave_fd,
                    stdout=slave_fd,
                    stderr=slave_fd,
                    env=env,
                    close_fds=True,
                    start_new_session=True,
                )
                os.close(slave_fd)
                self._pty_master_fd = master_fd
                self.backend = "pty"
                self._reader = threading.Thread(target=self._read_loop_posix_pty, daemon=True, name=f"posix-pty-{self.sid}")
                self._reader.start()
                return
            except Exception as exc:
                self.fallback_reason = f"{type(exc).__name__}: {exc}"
                LOG.warning("POSIX PTY başlatılamadı (%s): %s", self.shell_label, self.fallback_reason)
                if self._pty_master_fd is not None:
                    try:
                        os.close(self._pty_master_fd)
                    except OSError:
                        pass
                    self._pty_master_fd = None

        # Portable subprocess fallback
        cmd = list(argv)
        if self.shell_id in ("pwsh", "powershell"):
            cmd.extend(["-NoExit", "-Command", "-"])
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            env=env,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        self.backend = "subprocess"
        self._reader = threading.Thread(target=self._read_loop_pipe, daemon=True, name=f"pipe-{self.sid}")
        self._reader.start()

    def _emit(self, chunk: str) -> None:
        if not chunk:
            return
        with self._lock:
            self._ring.append(chunk)
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(chunk)
            except Exception:
                pass
        if self._on_url is not None and ("localhost:" in chunk or "127.0.0.1:" in chunk or "0.0.0.0:" in chunk):
            for m in LOCAL_URL_RE.finditer(chunk):
                port = m.group(1)
                norm = f"http://127.0.0.1:{port}"
                if port not in ("8786", "8787", "8788", "8789", "8080") and norm not in self._seen_urls:
                    self._seen_urls.add(norm)
                    try:
                        self._on_url(norm)
                    except Exception:
                        pass

    def _read_loop_pty(self) -> None:
        try:
            while self.alive and self._proc is not None:
                try:
                    data = self._proc.read(4096)
                except EOFError:
                    break
                if not data:
                    if not self._proc.isalive():
                        break
                    time.sleep(0.015)
                    continue
                self._emit(str(data))
        except Exception:
            pass
        finally:
            self.alive = False
            self._emit("\r\n\x1b[90m[Oturum sona erdi]\x1b[0m\r\n")

    def _read_loop_posix_pty(self) -> None:
        fd = self._pty_master_fd
        try:
            while self.alive and fd is not None:
                raw = os.read(fd, 4096)
                if not raw:
                    break
                self._emit(raw.decode("utf-8", errors="replace"))
        except OSError:
            pass
        except Exception:
            pass
        finally:
            self.alive = False
            self._emit("\r\n\x1b[90m[Oturum sona erdi]\x1b[0m\r\n")

    def _read_loop_pipe(self) -> None:
        try:
            stdout = getattr(self._proc, "stdout", None)
            while self.alive and stdout is not None:
                raw = stdout.read(4096)
                if not raw:
                    break
                txt = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
                self._emit(txt.replace("\n", "\r\n"))
        except Exception:
            pass
        finally:
            self.alive = False
            self._emit("\r\n[Oturum sona erdi]\r\n")

    def add_listener(self, cb: Callable[[str], None]) -> str:
        with self._lock:
            self._listeners.add(cb)
            return "".join(self._ring)

    def remove_listener(self, cb: Callable[[str], None]) -> None:
        with self._lock:
            self._listeners.discard(cb)

    def write(self, data: str) -> None:
        if not self.alive or self._proc is None:
            return
        try:
            if self.backend == "conpty":
                self._proc.write(data)
            elif self.backend == "pty" and self._pty_master_fd is not None:
                os.write(self._pty_master_fd, data.encode("utf-8"))
            else:
                stdin = getattr(self._proc, "stdin", None)
                if stdin is not None:
                    norm = data.replace("\r\n", "\n").replace("\r", "\n")
                    stdin.write(norm.encode("utf-8"))
                    stdin.flush()
        except Exception:
            pass

    def resize(self, cols: int, rows: int) -> None:
        self.cols = max(20, min(400, int(cols or 100)))
        self.rows = max(5, min(150, int(rows or 28)))
        if self.backend == "conpty" and self._proc is not None:
            try:
                self._proc.setwinsize(self.rows, self.cols)
            except Exception:
                pass
        elif self.backend == "pty" and self._pty_master_fd is not None:
            try:
                import fcntl
                import struct
                import termios

                winsz = struct.pack("HHHH", self.rows, self.cols, 0, 0)
                fcntl.ioctl(self._pty_master_fd, termios.TIOCSWINSZ, winsz)
            except Exception:
                pass

    def tail_text(self, max_chars: int = 8000) -> str:
        with self._lock:
            joined = "".join(self._ring)
        # Strip ANSI/OSC escape sequences for clean LLM context
        clean = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)", "", joined)
        clean = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", clean)
        return clean[-max_chars:]

    def close(self) -> None:
        self.alive = False
        proc = self._proc
        fd = self._pty_master_fd
        self._proc = None
        self._pty_master_fd = None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if proc is None:
            return
        try:
            if self.backend == "conpty":
                proc.terminate(force=True)
            elif self.backend == "pty":
                core_paths.kill_process_tree(proc.pid, timeout=2.0)
            else:
                proc.terminate()
                proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def info(self) -> dict[str, Any]:
        return {
            "sid": self.sid,
            "shell_id": self.shell_id,
            "label": self.shell_label,
            "cwd": str(self.cwd),
            "backend": self.backend,
            "fallback_reason": self.fallback_reason,
            "alive": self.alive,
            "cols": self.cols,
            "rows": self.rows,
            "created_at": self.created_at,
        }


class TerminalManager:
    def __init__(self, on_url: Callable[[str, str], None] | None = None) -> None:
        self._sessions: dict[str, TerminalSession] = {}
        self._lock = threading.Lock()
        self._on_url = on_url

    def create(self, *, cwd: Path, shell_id: str = "", cols: int = 100, rows: int = 28, sid: str = "") -> TerminalSession:
        use_sid = sid.strip() or uuid.uuid4().hex[:8]
        with self._lock:
            existing = self._sessions.get(use_sid)
            if existing is not None and existing.alive:
                existing.resize(cols, rows)
                return existing
        shell = _resolve_shell(shell_id)
        sess = TerminalSession(use_sid, shell=shell, cwd=cwd, cols=cols, rows=rows)
        cb = (lambda u: self._on_url(use_sid, u)) if self._on_url else None
        sess.start(on_url=cb)
        with self._lock:
            self._sessions[use_sid] = sess
        return sess

    def get(self, sid: str) -> TerminalSession | None:
        with self._lock:
            return self._sessions.get(sid)

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            return [s.info() for s in self._sessions.values()]

    def tail_all(self, max_chars: int = 6000) -> str:
        with self._lock:
            sessions = list(self._sessions.values())
        if not sessions:
            return ""
        parts = [f"### Terminal: {s.shell_label} ({s.sid})\n{s.tail_text(max_chars // max(1, len(sessions)))}" for s in sessions[-2:]]
        return "\n\n".join(parts)

    def kill(self, sid: str) -> bool:
        with self._lock:
            sess = self._sessions.pop(sid, None)
        if sess is None:
            return False
        sess.close()
        return True

    def close_all(self) -> None:
        with self._lock:
            vals = list(self._sessions.values())
            self._sessions.clear()
        for s in vals:
            s.close()
