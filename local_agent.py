"""Ultra-Pro Scoped Local Agent: Files, Vision, Live Game/ADB, Web, Shell, and MCP."""

from __future__ import annotations

import argparse
import base64
import contextlib
import difflib
import fnmatch
import io
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import httpx
from bs4 import BeautifulSoup
from openai import APIConnectionError, APIError, BadRequestError, OpenAI
from PIL import Image
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from mcp_manager import MCPManager
from core import (
    context_manager as cm_mod,
    paths as core_paths,
    rules_skills as rs_mod,
    skydive_engine as skydive_mod,
    skydive_skills as skills_mod,
    tools_code as tc_mod,
)
import image_gen as ig
import music_gen as mg
import self_dev as sd

_THROWAWAY_EXTS = (".html", ".htm", ".txt", ".py", ".js", ".mjs", ".json", ".xml", ".csv", ".log", ".tmp", ".out", ".bak", ".sh", ".ps1", ".bat")
_THROWAWAY_NAME_RE = re.compile(
    r"^(?!__[a-z0-9_]+__\.py$)(?:"
    r"_[a-z0-9._-]+"
    r"|(?:tmp|temp|scratch|debug|probe|dump|resp|response|dosya|script|page|output|out|test_tmp|check_tmp)[-_.]?[a-z0-9]*"
    r"|c\d+"
    r")(?:" + "|".join(re.escape(ext) for ext in _THROWAWAY_EXTS) + r")$",
    re.IGNORECASE,
)


def _is_throwaway_filename(filename: str) -> bool:
    """Return True if a filename looks like a throwaway probe/test/output file."""
    return bool(_THROWAWAY_NAME_RE.match(str(filename or "").strip()))


def _snapshot_root_files(root_dir: Path, max_entries: int = 2000) -> set[str]:
    """Capture top-level regular filenames in root_dir quickly before running a shell command or script."""
    out: set[str] = set()
    if not root_dir.is_dir():
        return out
    try:
        with os.scandir(root_dir) as it:
            for idx, entry in enumerate(it):
                if idx >= max_entries:
                    break
                if entry.is_file(follow_symlinks=False):
                    out.add(entry.name)
    except OSError:
        return out
    return out


def _detect_new_throwaway_files(root_dir: Path, before_files: set[str]) -> list[str]:
    """Find newly created top-level files matching common temporary/probe filename patterns."""
    if not root_dir.is_dir():
        return []
    after_files = _snapshot_root_files(root_dir)
    return sorted(f for f in (after_files - before_files) if _is_throwaway_filename(f))

READ_ONLY_TOOLS: frozenset[str] = frozenset({
    "read_file",
    "search_text",
    "find_files",
    "list_files",
    "outline_file",
    "git_status",
    "git_diff",
    "git_log",
    "web_fetch",
    "inspect_image",
    "read_skill",
    "skill_recall",
})

SKYDIVE_MCP_ALLOWLIST: dict[str, frozenset[str]] = {
    "microsoft-learn": frozenset({"microsoft_docs_search", "microsoft_docs_fetch"}),
    "sequential-thinking": frozenset({"sequentialthinking"}),
}

console = Console()
IO_LOCK = threading.Lock()
FILE_LOCK = threading.Lock()
ADB_LOCK = threading.Lock()


def _resolve_adb_serial(adb_exe: Path, requested: str = "") -> tuple[str | None, str]:
    """Return explicit serial or auto-detect the first connected ready ADB device/emulator."""
    req = (requested or "").strip()
    if req and req.lower() != "auto":
        return req, ""
    try:
        out = subprocess.check_output(
            [str(adb_exe), "devices"],
            text=True,
            timeout=8,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
    except Exception as exc:
        return None, f"Hata: ADB cihaz listesi alınamadı ({exc})."
    ready: list[str] = []
    has_unauth = False
    has_offline = False
    for ln in out.splitlines()[1:]:
        parts = ln.strip().split()
        if len(parts) < 2:
            continue
        ser, st = parts[0], parts[1]
        if st == "device":
            ready.append(ser)
        elif st == "unauthorized":
            has_unauth = True
        elif st == "offline":
            has_offline = True
    if ready:
        return ready[0], ""
    if has_unauth:
        return None, "Bağlı cihaz onay bekliyor — telefon ekranından USB Hata Ayıklama iznini onaylayın."
    if has_offline:
        return None, "Bağlı cihaz çevrimdışı görünüyor — USB kablosunu çıkarıp tekrar takın."
    return None, "Bağlı ve onaylı Android cihaz/emülatör bulunamadı. USB Hata Ayıklama'nın açık olduğundan emin olun."
PROC_LOCK = threading.Lock()
ACTIVE_PROCS: dict[int, subprocess.Popen[str]] = {}
ACTIVE_PROC_CANCELS: dict[int, Callable[[], bool] | None] = {}
BACKGROUND_PROCS: dict[int, dict[str, Any]] = {}
ACTIVE_STREAMS: dict[int, tuple[Any, Callable[[], bool] | None]] = {}


def _force_close_stream(st: Any) -> None:
    """Force-close both SDK stream wrapper and underlying HTTP response/socket so Windows recv() unblocks immediately."""
    for target in (st, getattr(st, "response", None)):
        if target is None:
            continue
        close_fn = getattr(target, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass


def kill_process_tree(pid: int) -> None:
    """Force-terminate a process and all of its child processes across Windows, macOS, and Linux."""
    core_paths.kill_process_tree(pid, timeout=4.0)


def cancel_all_active_execution(*, only_cancelled: bool = False) -> None:
    """Immediately kill active commands, abort LLM HTTP streams, and interrupt ComfyUI.
    When only_cancelled=True, targets only streams/commands whose cancel callback is now True
    so parallel background conversations stay unaffected.
    """
    with PROC_LOCK:
        procs = [
            (pid, proc)
            for pid, proc in ACTIVE_PROCS.items()
            if (not only_cancelled) or (ACTIVE_PROC_CANCELS.get(pid) is not None and bool(ACTIVE_PROC_CANCELS[pid]()))
        ]
        streams = [
            st
            for st, cfn in ACTIVE_STREAMS.values()
            if (not only_cancelled) or (cfn is not None and bool(cfn()))
        ]
    for st in streams:
        _force_close_stream(st)
    for pid, proc in procs:
        kill_process_tree(pid)
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except Exception:
            pass
    ig.interrupt_comfyui()


def stop_all_background_processes() -> int:
    """Terminate all user-requested background server/daemon processes started by run_command."""
    with PROC_LOCK:
        pids = list(BACKGROUND_PROCS.keys())
        BACKGROUND_PROCS.clear()
    for pid in pids:
        kill_process_tree(pid)
    close_browser_bridge()
    return len(pids)


class _BrowserBridge:
    """Thread-safe persistent Node/Playwright Chrome worker for fast interactive browsing."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._req_id = 0

    def _find_node(self) -> str:
        return core_paths.find_node_exe() or "node"

    def _ensure_worker(self) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        worker_js = Path(__file__).resolve().parent / "browser_worker.mjs"
        if not worker_js.is_file():
            raise RuntimeError(f"Tarayıcı modülü bulunamadı: {worker_js}")
        flags = core_paths.NO_WINDOW_FLAG
        self._proc = subprocess.Popen(
            [self._find_node(), str(worker_js)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
        )
        return self._proc

    def call(self, action: str, args: dict[str, Any] | None = None, timeout: float = 35.0) -> dict[str, Any]:
        with self._lock:
            proc = self._ensure_worker()
            assert proc.stdin is not None and proc.stdout is not None
            self._req_id += 1
            payload = json.dumps({"id": self._req_id, "action": action, "args": args or {}}, ensure_ascii=False)
            try:
                proc.stdin.write(payload + "\n")
                proc.stdin.flush()
            except Exception as exc:
                self.close_unlocked()
                raise RuntimeError(f"Tarayıcı işçisine yazılamadı: {exc}")

            res_q: queue.Queue[str] = queue.Queue(maxsize=1)

            def _read_line() -> None:
                try:
                    assert proc.stdout is not None
                    res_q.put(proc.stdout.readline())
                except Exception:
                    with contextlib.suppress(Exception):
                        res_q.put("")

            reader = threading.Thread(target=_read_line, daemon=True)
            reader.start()
            try:
                line = res_q.get(timeout=max(5.0, float(timeout)))
            except queue.Empty:
                self.close_unlocked()
                raise RuntimeError(f"Tarayıcı işçisi {int(timeout)}sn içinde yanıt vermedi (yeniden başlatılacak).")

            if not line:
                err_tail = ""
                if proc.stderr is not None:
                    with contextlib.suppress(Exception):
                        err_tail = proc.stderr.read()[:400]
                self.close_unlocked()
                raise RuntimeError(f"Tarayıcı işçisi yanıt vermedi: {err_tail or 'EOF'}")
            return json.loads(line)

    def close_unlocked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            with contextlib.suppress(Exception):
                if proc.stdin:
                    proc.stdin.write(json.dumps({"id": 0, "action": "close"}) + "\n")
                    proc.stdin.flush()
            with contextlib.suppress(Exception):
                proc.wait(timeout=2.0)
            if proc.poll() is None:
                kill_process_tree(proc.pid)

    def close(self) -> None:
        with self._lock:
            self.close_unlocked()


_BROWSER_BRIDGE = _BrowserBridge()


def close_browser_bridge() -> None:
    """Close persistent Chrome browser worker cleanly when sleeping or shutting down."""
    _BROWSER_BRIDGE.close()


@dataclass
class SubagentRecord:
    """Stateful specialist subagent preserved across waves and conversation turns."""

    agent_id: str
    role: str
    subpath: str = ""
    allow_write: bool = False
    allow_shell: bool = False
    allow_adb: bool = False
    messages: list[dict[str, Any]] = field(default_factory=list)
    turns: int = 0
    total_elapsed: float = 0.0
    last_summary: str = ""
    status: str = "ready"

    def event_label(self) -> str:
        return f"{self.role} · {self.agent_id}"


class SubagentPool:
    """Thread-safe pool keeping warm subagent contexts for Antigravity-style multi-phase delegation."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._next_num = 1
        self._records: dict[str, SubagentRecord] = {}

    def create(
        self,
        *,
        role: str,
        subpath: str,
        allow_write: bool,
        allow_shell: bool,
        allow_adb: bool,
    ) -> SubagentRecord:
        with self._lock:
            aid = f"sa_{self._next_num}"
            while aid in self._records:
                self._next_num += 1
                aid = f"sa_{self._next_num}"
            self._next_num += 1
            rec = SubagentRecord(
                agent_id=aid,
                role=role,
                subpath=subpath,
                allow_write=allow_write,
                allow_shell=allow_shell,
                allow_adb=allow_adb,
                status="running",
            )
            self._records[aid] = rec
            return rec

    def resolve(self, ref: str) -> SubagentRecord | None:
        key = (ref or "").strip()
        if not key:
            return None
        with self._lock:
            if key in self._records:
                return self._records[key]
            low = key.lower()
            for rec in self._records.values():
                if rec.agent_id.lower() == low:
                    return rec
            # Tolerant role match if coordinator passes role name or "Role · sa_1"
            for rec in reversed(list(self._records.values())):
                if low == rec.role.lower() or rec.agent_id.lower() in low or low in rec.role.lower():
                    return rec
            return None

    def list_ids(self) -> list[str]:
        with self._lock:
            return list(self._records.keys())

    def inspector_snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": r.agent_id,
                    "agent": r.event_label(),
                    "role": r.role,
                    "subpath": r.subpath,
                    "allow_write": r.allow_write,
                    "allow_shell": r.allow_shell,
                    "allow_adb": r.allow_adb,
                    "turns": r.turns,
                    "elapsed": round(r.total_elapsed, 1),
                    "status": r.status,
                }
                for r in self._records.values()
            ]

    def roster_prompt(self) -> str:
        with self._lock:
            if not self._records:
                return ""
            lines: list[str] = []
            for r in list(self._records.values())[-8:]:
                perms: list[str] = ["okuma"]
                if r.allow_write:
                    perms.append("yazma")
                if r.allow_shell:
                    perms.append("shell")
                if r.allow_adb:
                    perms.append("adb")
                prev = re.sub(r"\s+", " ", r.last_summary or "").strip()[:140]
                lines.append(
                    f"- {r.agent_id} | {r.role} | kapsam: {r.subpath or '.'} | yetki: {'+'.join(perms)} "
                    f"| tur: {r.turns} | son özet: {prev or 'yok'}"
                )
            return (
                "Hafızadaki Sıcak Alt Ajanlar (bağlamları hazır — yeniden dosya okumadan continue_subagents ile devam ettirebilirsin):\n"
                + "\n".join(lines)
            )

    def to_disk(self) -> list[dict[str, Any]]:
        with self._lock:
            out: list[dict[str, Any]] = []
            for r in list(self._records.values())[-10:]:
                clean_msgs: list[dict[str, Any]] = []
                for m in r.messages[-18:]:
                    entry = dict(m)
                    c = entry.get("content")
                    if isinstance(c, list):
                        txt = " ".join(str(p.get("text", "")) for p in c if isinstance(p, dict) and p.get("type") == "text")
                        entry["content"] = txt.strip() or "[Görsel işlendi]"
                    clean_msgs.append(entry)
                out.append(
                    {
                        "agent_id": r.agent_id,
                        "role": r.role,
                        "subpath": r.subpath,
                        "allow_write": r.allow_write,
                        "allow_shell": r.allow_shell,
                        "allow_adb": r.allow_adb,
                        "messages": clean_msgs,
                        "turns": r.turns,
                        "total_elapsed": round(r.total_elapsed, 2),
                        "last_summary": (r.last_summary or "")[:1200],
                    }
                )
            return out

    def load_disk(self, raw_list: list[dict[str, Any]] | None) -> None:
        with self._lock:
            self._records.clear()
            max_n = 0
            for item in raw_list or []:
                if not isinstance(item, dict):
                    continue
                aid = str(item.get("agent_id") or "").strip()
                if not aid:
                    continue
                m = re.match(r"sa_(\d+)$", aid)
                if m:
                    max_n = max(max_n, int(m.group(1)))
                self._records[aid] = SubagentRecord(
                    agent_id=aid,
                    role=str(item.get("role") or aid),
                    subpath=str(item.get("subpath") or ""),
                    allow_write=bool(item.get("allow_write", False)),
                    allow_shell=bool(item.get("allow_shell", False)),
                    allow_adb=bool(item.get("allow_adb", False)),
                    messages=list(item.get("messages") or []),
                    turns=int(item.get("turns") or 0),
                    total_elapsed=float(item.get("total_elapsed") or 0.0),
                    last_summary=str(item.get("last_summary") or ""),
                    status="ready",
                )
            self._next_num = max(self._next_num, max_n + 1)


def safe_print(*args: Any, **kwargs: Any) -> None:
    """Thread-safe console output for coordinator and parallel subagents."""
    with IO_LOCK:
        console.print(*args, **kwargs)


@dataclass
class AgentCallbacks:
    """Optional event, confirmation, file-backup, generated-media, and cancellation hooks for Web/GUI frontends."""

    emit: Callable[[dict[str, Any]], None] | None = None
    confirm: Callable[[str, dict[str, Any]], bool] | None = None
    is_cancelled: Callable[[], bool] | None = None
    on_file_will_write: Callable[[Path], None] | None = None
    on_generated_file: Callable[[Path], None] | None = None


def _emit(callbacks: AgentCallbacks | None, **event: Any) -> None:
    if callbacks is not None and callbacks.emit is not None:
        try:
            callbacks.emit(event)
        except Exception:
            pass

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".self_dev"}
SMART_MODEL = "qwen3.6-35b-a3b-heretic"
QWEN4_MODEL = "qwen4-35b-heretic"
FAST_MODEL = "qwythos-9b-v2"
AVAILABLE_MODELS = (SMART_MODEL, QWEN4_MODEL, FAST_MODEL)
ADB_EXE: Path = core_paths.find_adb_exe() or Path("adb")
CAPTURES_DIR = core_paths.CAPTURES_DIR
DEFAULT_MCP_CONFIG = core_paths.MCP_CONFIG_FILE


def _load_gitignore_patterns(root: Path) -> list[str]:
    gi = root / ".gitignore"
    if not gi.is_file():
        return []
    pats: list[str] = []
    try:
        for line in gi.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("!"):
                continue
            pats.append(s.rstrip("/"))
    except OSError:
        return []
    return pats


def _matches_gitignore(rel_posix: str, name: str, pats: list[str]) -> bool:
    for pat in pats:
        if "/" in pat:
            clean = pat.lstrip("/")
            if fnmatch.fnmatch(rel_posix, clean) or fnmatch.fnmatch(rel_posix, clean + "/*"):
                return True
        elif fnmatch.fnmatch(name, pat):
            return True
    return False


def _is_binary_file(path: Path) -> bool:
    try:
        with path.open("rb") as fp:
            chunk = fp.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def _iter_project_files(base_dir: Path, *, max_files: int = 5000) -> list[Path]:
    gi_pats = _load_gitignore_patterns(base_dir)
    out: list[Path] = []
    for cur_root, dirs, files in os.walk(str(base_dir)):
        cur_p = Path(cur_root)
        rel_dir = cur_p.relative_to(base_dir).as_posix() if cur_p != base_dir else ""
        dirs[:] = sorted(
            d for d in dirs
            if d not in SKIP_DIRS and not (gi_pats and _matches_gitignore(f"{rel_dir}/{d}".lstrip("/"), d, gi_pats))
        )
        for fname in sorted(files):
            rel = f"{rel_dir}/{fname}".lstrip("/")
            if gi_pats and _matches_gitignore(rel, fname, gi_pats):
                continue
            out.append(cur_p / fname)
            if len(out) >= max_files:
                return out
    return out


class ScopeGuard:
    """Enforces strict filesystem boundaries on file tools unless unrestricted."""

    def __init__(
        self,
        target: Path,
        unrestricted: bool = False,
        subpath_scope: Path | None = None,
    ) -> None:
        resolved = target.resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Hedef bulunamadı: {resolved}")
        self.unrestricted = unrestricted
        self.single_file: Path | None
        if resolved.is_file():
            self.single_file = resolved
            self.root_dir: Path = resolved.parent
            self.subpath_scope: Path | None = None
        else:
            self.single_file = None
            self.root_dir = resolved
            self.subpath_scope = subpath_scope.resolve() if subpath_scope is not None else None

    def can_access_self(self) -> bool:
        """True if session workspace permits editing the LocalAI installation safely via .self_dev/staging."""
        if self.unrestricted:
            return True
        if self.single_file is not None or self.subpath_scope is not None:
            return False
        return self.root_dir == sd.PROD_ROOT.resolve()

    def resolve_path(self, raw_path: str, *, require_non_empty: bool = False) -> Path:
        """Resolve a path and enforce single-file, subpath, or folder scope."""
        raw = (raw_path or "").strip()
        if self.single_file is not None and raw in ("", ".", "./", ".\\", self.single_file.name):
            return self.single_file

        if self.single_file is None and raw in ("", ".", "./", ".\\"):
            if require_non_empty:
                raise ValueError("Dosya yolu ('path') boş veya '.' olamaz; geçerli bir dosya yolu belirt.")
            return self.subpath_scope or self.root_dir

        candidate = Path(raw)
        if candidate.is_absolute():
            resolved = candidate.resolve()
        else:
            primary = (self.root_dir / candidate).resolve()
            if self.subpath_scope is not None:
                # Subagents may pass root-relative ('src/.../fsm.py') or subpath-relative ('fsm.py').
                if primary.is_relative_to(self.subpath_scope) or primary.exists():
                    resolved = primary
                else:
                    resolved = (self.subpath_scope / candidate).resolve()
            else:
                resolved = primary

        if self.unrestricted:
            return resolved

        if self.single_file is not None:
            if resolved != self.single_file:
                raise PermissionError(
                    f"ERİŞİM ENGELLENDİ: Yalnızca '{self.single_file}' dosyası içinde çalışabilirsin."
                )
            return resolved

        if self.subpath_scope is not None:
            if not resolved.is_relative_to(self.subpath_scope):
                raise PermissionError(
                    f"ERİŞİM ENGELLENDİ: '{resolved}' alt ajan kapsamı ({self.subpath_scope}) dışında."
                )
            return resolved

        if not resolved.is_relative_to(self.root_dir):
            raise PermissionError(
                f"ERİŞİM ENGELLENDİ: '{resolved}' hedef klasör ({self.root_dir}) dışında."
            )
        return resolved


def _resolve_media_input_path(raw_path: str, guard: ScopeGuard) -> Path:
    """Resolve user-uploaded chat media, generated captures, or workspace-relative images safely (read-only)."""
    clean = str(raw_path or "").strip().strip("'\"`")
    clean = re.sub(r"^(?:Görsel|Gorsel|Image|Picture|Ref|<image\d+>)\s*\d*\s*(?:->\s*<image\d+>)?\s*[=:]\s*", "", clean, flags=re.I).strip()
    if clean.lower().startswith("file:///"):
        clean = clean[8:]
    if "/api/media/" in clean:
        clean = str(core_paths.MEDIA_DIR / Path(clean.split("?", 1)[0]).name)
    cand = Path(clean)
    media_roots = (
        CAPTURES_DIR.resolve(),
        core_paths.MEDIA_DIR.resolve(),
        core_paths.WEB_MEDIA_DIR.resolve(),
    )
    if cand.is_file():
        res = cand.resolve()
        if any(res.is_relative_to(r) for r in media_roots):
            return res
    for root in media_roots:
        rel_cand = (root / cand.name).resolve()
        if cand.name and rel_cand.is_file() and rel_cand.is_relative_to(root) and ("conversations" in clean or "captures" in clean):
            return rel_cand
    return guard.resolve_path(clean, require_non_empty=True)


def _extract_user_turn_media(messages: list[dict[str, Any]]) -> tuple[list[str], bool]:
    """Return ordered attached image paths and whether latest user message includes visual inputs."""
    ref_paths: list[str] = []
    has_visual = False
    for m in reversed(messages):
        if m.get("role") != "user":
            continue
        c = m.get("content")
        chunks: list[str] = []
        if isinstance(c, list):
            for part in c:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    has_visual = True
                elif part.get("type") == "text":
                    chunks.append(str(part.get("text") or ""))
        else:
            chunks.append(str(c or ""))
        joined = "\n".join(chunks)
        for match in re.finditer(
            r"(?:Görsel\s*\d+(?:\s*->\s*<image\d+>)?\s*[=|:]\s*|Dosya:\s*)([A-Za-z]:\\[^|\]\r\n\"]+\.(?:png|jpe?g|webp|gif))",
            joined,
            flags=re.IGNORECASE,
        ):
            p = match.group(1).strip()
            if p and p not in ref_paths and Path(p).is_file():
                ref_paths.append(p)
        for match in re.finditer(r"(/api/media/[^\s\]|\"']+)", joined):
            fname = Path(match.group(1).split("?", 1)[0]).name
            cand = core_paths.MEDIA_DIR / fname
            if cand.is_file() and str(cand) not in ref_paths:
                ref_paths.append(str(cand))
        break
    return ref_paths, (has_visual or bool(ref_paths))


def _safe_tool_args_json(raw_args: Any) -> str:
    """Return guaranteed valid JSON object string for saved assistant tool_calls (prevents llama-server 500)."""
    if isinstance(raw_args, dict):
        return json.dumps(raw_args, ensure_ascii=False)
    s = str(raw_args or "").strip()
    if not s:
        return "{}"
    try:
        parsed = json.loads(s)
        if isinstance(parsed, dict):
            return s
        return json.dumps({"_value": parsed}, ensure_ascii=False)
    except Exception:
        return json.dumps({"_corrupt_truncated_args": s[:240]}, ensure_ascii=False)


def sanitize_messages_tool_calls(messages: list[dict[str, Any]]) -> int:
    """Heal any truncated/invalid JSON in historical assistant tool_calls so OpenAI/llama-server never throws 500."""
    repaired = 0
    for m in messages:
        if not isinstance(m, dict) or m.get("role") != "assistant":
            continue
        tcs = m.get("tool_calls")
        if not isinstance(tcs, list):
            continue
        for tc in tcs:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function")
            if not isinstance(fn, dict):
                continue
            raw = fn.get("arguments")
            if isinstance(raw, dict):
                fn["arguments"] = json.dumps(raw, ensure_ascii=False)
                repaired += 1
                continue
            s = str(raw or "").strip()
            if not s:
                if raw != "{}":
                    fn["arguments"] = "{}"
                    repaired += 1
                continue
            try:
                parsed = json.loads(s)
                if not isinstance(parsed, dict):
                    fn["arguments"] = json.dumps({"_value": parsed}, ensure_ascii=False)
                    repaired += 1
            except Exception:
                fn["arguments"] = _safe_tool_args_json(s)
                repaired += 1
    return repaired


def encode_image_b64(img_bytes: bytes, max_dim: int = 1280) -> tuple[str, str, tuple[int, int]]:
    """Resize/compress screenshot or image to JPEG base64 for efficient vision token usage."""
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    im.thumbnail((max_dim, max_dim))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return "image/jpeg", b64, im.size


def build_diff_text(path: Path, old_text: str, new_text: str) -> str:
    """Create unified diff string for display or UI confirmation."""
    return "".join(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{path.name}",
            tofile=f"b/{path.name}",
        )
    )


def print_diff(
    path: Path,
    old_text: str,
    new_text: str,
    callbacks: AgentCallbacks | None = None,
    agent_label: str | None = None,
) -> str:
    """Render a colored unified diff panel or emit diff event to UI."""
    diff_text = build_diff_text(path, old_text, new_text)
    if callbacks is not None and callbacks.emit is not None:
        if diff_text:
            _emit(callbacks, type="diff", agent=agent_label, path=str(path), filename=path.name, diff=diff_text)
        return diff_text
    if not diff_text:
        console.print(f"[dim]Değişiklik yok: {path}[/dim]")
        return ""
    console.print(
        Panel(
            Syntax(diff_text, "diff", theme="monokai"),
            title=f"Diff: {path.name}",
            border_style="cyan",
        )
    )
    return diff_text


def render_plan(steps: list[dict[str, Any]], callbacks: AgentCallbacks | None = None) -> str:
    """Display a live checklist panel (or emit UI plan event) and return plain summary."""
    trimmed = steps[:12]
    if callbacks is not None and callbacks.emit is not None:
        _emit(callbacks, type="plan", steps=trimmed)
        return f"Plan güncellendi ({len(trimmed)} adım)."
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Durum", width=14)
    table.add_column("Adım")
    icons = {
        "done": "[green]✅ tamam[/green]",
        "in_progress": "[yellow]⏳ sürüyor[/yellow]",
        "pending": "[dim]• bekliyor[/dim]",
        "failed": "[red]❌ hata[/red]",
    }
    for s in trimmed:
        st = str(s.get("status", "pending"))
        table.add_row(icons.get(st, st), str(s.get("title", "")))
    console.print(Panel(table, title="Ajan Planı", border_style="magenta"))
    return f"Plan güncellendi ({len(trimmed)} adım)."


def confirm_action(
    prompt_text: str,
    auto_yes: bool,
    *,
    callbacks: AgentCallbacks | None = None,
    details: dict[str, Any] | None = None,
) -> bool:
    """Ask interactive confirmation (CLI or UI modal) unless autonomous mode (--yolo) is active."""
    if auto_yes:
        return True
    if callbacks is not None and callbacks.confirm is not None:
        return bool(callbacks.confirm(prompt_text, details or {}))
    with IO_LOCK:
        ans = console.input(f"[yellow]{prompt_text} [e/H]: [/yellow]").strip().lower()
    return ans in ("e", "y", "evet", "yes")


def build_builtin_tools(
    allow_shell: bool,
    allow_adb: bool,
    mcp: MCPManager,
    *,
    allow_write: bool = True,
    allow_subagents: bool = True,
    plan_mode: bool = False,
    image_mode: bool = False,
    music_mode: bool = False,
    skydive_mode: bool = False,
    allow_self_dev: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, str]]]:
    """Build OpenAI tool schemas for built-in + MCP tools."""
    avail_img = ig.available_models_summary()
    has_image_gen = bool(
        avail_img["comfy_exists"]
        and (avail_img["noctq_v4"] or avail_img["moss_sft"] or int(avail_img.get("custom_count") or 0) > 0)
    )

    gen_image_schema: dict[str, Any] = {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": (
                "Generate or edit photorealistic/artistic uncensored images locally using ComfyUI (NoctQ V4 / MOSS NSFW). "
                "Always translate the user's intent into a rich, cohesive English prompt (subject, anatomy, pose, lighting, framing, lens, materials). "
                "When editing or combining uploaded/previous images: ALWAYS pass ALL reference file paths in exact order in `reference_images` "
                "([image1_path, image2_path, ...]) AND explicitly reference them inside `prompt` using `<image1>`, `<image2>`, ... tags "
                "(describing concrete visible traits—face, hair, outfit, scene, lighting—and preserving exact subject identity from `<image1>` "
                "and exact environment/style from `<image2>`). Paths in `conversations/media` and `captures` under the LocalAI data directory are ALWAYS readable."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": "Rich, vivid natural English prompt with clear subject, pose, composition, lighting, and photorealistic details.",
                    },
                    "negative_prompt": {
                        "type": "string",
                        "description": "Optional extra things to avoid (human anatomy/extra-limb shields are always applied automatically).",
                    },
                    "aspect_ratio": {
                        "type": "string",
                        "enum": ["auto", "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "21:9", "9:21"],
                        "description": "Image proportions ('auto' preserves reference image ratio or uses 1:1).",
                    },
                    "reference_image": {
                        "type": "string",
                        "description": "Single reference/source image path for editing or restyling.",
                    },
                    "reference_images": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "One or more reference image paths (supports up to 6 references to edit, restyle, or combine).",
                    },
                    "save_path": {
                        "type": "string",
                        "description": "Optional relative file path inside workspace (e.g. 'assets/car.png').",
                    },
                    "steps": {
                        "type": "integer",
                        "description": "Sampling steps (8-50, default 24).",
                    },
                    "engine": {
                        "type": "string",
                        "enum": ["noctq_v4", "moss", "auto"],
                        "description": "Default 'noctq_v4' (best reference identity fidelity and quality). Only honored if user preference is 'auto'; never pick 'moss' unless user explicitly requests MOSS.",
                    },
                },
                "required": ["prompt"],
            },
        },
    }

    avail_music = mg.available_music_summary()
    has_music_gen = bool(avail_music["ready"])

    gen_music_schema: dict[str, Any] = {
        "type": "function",
        "function": {
            "name": "generate_music",
            "description": (
                "Generate professional full music tracks locally via ACE-Step 1.5 (vocal or instrumental). "
                "Gemini-style presets: pick a ready `genre`, choose vocal/instrumental, and short/standard/long length. "
                "If the user wants lyrics/song words, WRITE them yourself in `[verse]`/`[chorus]`/`[bridge]` structure "
                "(in Turkish if the user speaks Turkish) and pass via `lyrics`. Always enrich the style into a vivid English caption "
                "(genre tags + instruments + mood + vocal description). For instrumental tracks set vocal_mode='instrumental'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short catchy song title in the user's language (2-5 words)."},
                    "genre": {
                        "type": "string",
                        "enum": list(mg.MUSIC_GENRES.keys()) + ["custom"],
                        "description": "Ready genre preset (pop, rock, anatolian_rock, arabesque, edm, lofi, jazz, ballad, cinematic) or 'custom' for free-form.",
                    },
                    "prompt": {
                        "type": "string",
                        "description": "Rich English style caption: instruments, mood, tempo feel, vocal description. Required-ish when genre='custom'; optional enrichment otherwise.",
                    },
                    "lyrics": {
                        "type": "string",
                        "description": "Optional song lyrics with [verse]/[chorus] tags. If omitted and vocal_mode='vocal', the AI writes them automatically.",
                    },
                    "vocal_mode": {"type": "string", "enum": ["vocal", "instrumental"], "description": "'vocal' = sung lyrics, 'instrumental' = no vocals."},
                    "vocal_language": {
                        "type": "string",
                        "enum": ["auto", "tr", "en", "instrumental"],
                        "description": "Sung language ('instrumental' forces instrumental). Default 'auto'.",
                    },
                    "length": {"type": "string", "enum": ["short", "standard", "long", "custom"], "description": "Track length preset: short ~30s, standard ~90s, long ~180s."},
                    "duration_seconds": {"type": "number", "description": "Exact duration in seconds (10-600). Overrides `length` when provided."},
                    "bpm": {"type": "integer", "description": "Optional BPM override (30-300); preset default used otherwise."},
                    "key_scale": {"type": "string", "description": "Optional musical key (e.g. 'A Minor', 'C Major')."},
                    "seed": {"type": "integer", "description": "Optional seed for reproducibility (-1 = random)."},
                },
                "required": ["genre"],
            },
        },
    }

    if image_mode:
        if has_image_gen:
            return [gen_image_schema], {}
        return [], {}
    if music_mode:
        if has_music_gen:
            return [gen_music_schema], {}
        return [], {}

    skydive_schemas: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "desktop_open",
                "description": "Open ANY website (e.g. 'youtube', 'gmail', 'https://...'), web search ('youtube:lo-fi', 'google:hava durumu'), Windows setting ('wifi', 'bluetooth', 'ses'), folder ('Masaüstü', 'İndirilenler'), file path, or any of the 233+ installed Windows apps (Chrome, WhatsApp, Spotify, Notepad, Calculator, Steam, VS Code...). Always prefer this over typing URLs!",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string", "description": "Site name, URL, search ('youtube:query'), setting, path, or app name."},
                        "kind": {"type": "string", "enum": ["auto", "url", "app", "settings", "folder", "path", "search"]},
                    },
                    "required": ["target"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_system",
                "description": "Control and inspect Windows OS directly: system_info (CPU/RAM/GPU/disk/battery), volume_mute/up/down/set, brightness, clipboard_get/set, find_files, list_apps, list_processes, kill_process (confirm), lock, sleep (confirm).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["info", "volume_mute", "volume_up", "volume_down", "volume_set", "brightness", "clipboard_get", "clipboard_set", "find_files", "list_apps", "list_processes", "kill_process", "lock", "sleep"],
                        },
                        "target": {"type": "string"},
                        "value": {"type": "number"},
                    },
                    "required": ["action"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_shell",
                "description": "Run a PowerShell/shell command for Windows automation, diagnostics, or file queries. Destructive/mutating commands require user confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "string"}},
                    "required": ["command"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_observe",
                "description": "Fast desktop observation (~20ms UIA-first + automatic WinRT Turkish OCR when UIA is sparse). Use include_image=true only on vision-capable models when visual layout matters.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "monitor_index": {"type": "integer", "description": "Monitor index (1 = primary)."},
                        "include_uia": {"type": "boolean", "description": "Extract Windows UIA element tree (default true)."},
                        "include_image": {"type": "boolean", "description": "Capture annotated screenshot (default false for speed; set true only for visual ambiguity)."},
                        "include_ocr": {"type": "boolean", "description": "Run Windows WinRT Turkish OCR to read all on-screen text with pixel coords."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_click",
                "description": "Click on the desktop using a UIA element_id from desktop_observe or physical (x, y) coordinates.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "element_id": {"type": "integer"},
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                        "coord_space": {"type": "string", "enum": ["physical", "scaled"]},
                        "button": {"type": "string", "enum": ["left", "right", "middle"]},
                        "clicks": {"type": "integer", "description": "1=single, 2=double click."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_type",
                "description": "Type full Unicode text (including Turkish characters ğüşıİöç) cleanly using Win32 SendInput. Optionally clicks element_id or (x,y) first.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "element_id": {"type": "integer"},
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                        "clear_first": {"type": "boolean"},
                        "press_enter": {"type": "boolean"},
                    },
                    "required": ["text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_hotkey",
                "description": "Press a keyboard shortcut such as 'ctrl+l', 'alt+tab', 'ctrl+t', 'enter', 'win+d'.",
                "parameters": {
                    "type": "object",
                    "properties": {"keys": {"type": "string"}},
                    "required": ["keys"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_scroll",
                "description": "Scroll vertically (positive=up, negative=down). Optionally move to element_id or (x,y) first.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "amount": {"type": "integer"},
                        "element_id": {"type": "integer"},
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                        "coord_space": {"type": "string", "enum": ["physical", "scaled"]},
                    },
                    "required": ["amount"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_drag",
                "description": "Drag mouse from (x1,y1) / from_element_id to (x2,y2) / to_element_id.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "from_element_id": {"type": "integer"},
                        "to_element_id": {"type": "integer"},
                        "x1": {"type": "number"}, "y1": {"type": "number"},
                        "x2": {"type": "number"}, "y2": {"type": "number"},
                        "coord_space": {"type": "string", "enum": ["physical", "scaled"]},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_window",
                "description": "List, focus, launch, minimize, maximize, or close Windows applications fast without hunting Start menu.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["list", "focus", "launch", "minimize", "maximize", "restore", "snap_left", "snap_right", "close"]},
                        "target": {"type": "string", "description": "Window title fragment or app name (e.g. 'notepad', 'chrome', 'explorer', 'calc')."},
                    },
                    "required": ["action"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_batch",
                "description": "Execute a fast ordered chain of up to 12 desktop actions (open, system, shell, click, type, hotkey, scroll, drag, window, annotate, wait, wait_change) in a single turn for 3-4x lower latency.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "actions": {
                            "type": "array",
                            "items": {"type": "object"},
                            "description": "List of action dicts, each containing 'type' and its parameters (max 12).",
                        }
                    },
                    "required": ["actions"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "desktop_annotate",
                "description": "Draw a live click-through highlight ring, box, arrow, or label directly on the user's screen (or clear drawings).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "enum": ["ring", "box", "arrow", "label", "clear"]},
                        "x": {"type": "number"}, "y": {"type": "number"},
                        "x1": {"type": "number"}, "y1": {"type": "number"},
                        "x2": {"type": "number"}, "y2": {"type": "number"},
                        "radius": {"type": "integer"},
                        "label": {"type": "string"},
                        "color": {"type": "string"},
                    },
                    "required": ["kind"],
                },
            },
        },
    ]

    # Skydive Skill Memory tools (always available in both Skydive & normal Agent modes, 0 VRAM)
    skill_memory_schemas: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "skill_recall",
                "description": "Search Skydive Skills persistent procedural memory for proven step-by-step recipes and past mistakes to avoid before executing a desktop, system, or coding task.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Task or app keywords (e.g. 'youtube en çok izlenen', 'powershell ip')."},
                        "domain": {"type": "string", "enum": ["", "desktop", "browser", "system", "coding", "general"]},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "skill_save",
                "description": "Save or reinforce a verified reusable workflow in Skydive Skills memory so future sessions execute faster and smarter.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "steps": {"type": "string", "description": "Concise newline-separated steps."},
                        "pitfalls": {"type": "string", "description": "Optional pitfalls/warnings learned."},
                        "app_hint": {"type": "string"},
                        "domain": {"type": "string", "enum": ["desktop", "browser", "system", "coding", "general"]},
                    },
                    "required": ["title", "steps"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "skill_lesson",
                "description": "Correction-first learning: record a mistake and its exact fix in Skydive Skills so it is never repeated.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "topic": {"type": "string"},
                        "mistake": {"type": "string"},
                        "correction": {"type": "string"},
                        "app_hint": {"type": "string"},
                        "domain": {"type": "string", "enum": ["desktop", "browser", "system", "coding", "general"]},
                    },
                    "required": ["topic", "correction"],
                },
            },
        },
    ]

    # Skydive mode combines OS-Master tools with fast web_search/fetch_url (filtered at end of builder)

    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "update_plan",
                "description": "Show or update the multi-step task checklist for the user.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "steps": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "title": {"type": "string"},
                                    "status": {
                                        "type": "string",
                                        "enum": ["pending", "in_progress", "done", "failed"],
                                    },
                                },
                                "required": ["title", "status"],
                            },
                        }
                    },
                    "required": ["steps"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List files and directories inside the allowed scope.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subpath": {"type": "string", "description": "Relative directory inside scope (default '.')."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "find_files",
                "description": "Find files matching a glob pattern (e.g. '*.py', '*test*') inside scope.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Glob pattern like '*.py' or '*api*'."},
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_text",
                "description": "Search for a text substring or regex inside allowed files (respects .gitignore, skips binaries).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "subpath": {"type": "string"},
                        "regex": {"type": "boolean", "description": "If true, treat query as case-insensitive regular expression."},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "outline_file",
                "description": "Return a compact AST/symbol outline (classes, functions, methods, headings) with line numbers before reading large files.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "git_status",
                "description": "Show concise read-only git status for the workspace.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "git_diff",
                "description": "Show read-only git diff for the workspace or a specific file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "staged": {"type": "boolean"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "git_log",
                "description": "Show recent git commit history (oneline).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "description": "Number of commits (1-50, default 15)."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_skill",
                "description": "Load full instructions for a discovered skill by name.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read numbered lines from an allowed file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "start_line": {"type": "integer", "description": "1-based start line (default 1)."},
                        "end_line": {"type": "integer", "description": "1-based end line (default 150)."},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": (
                    "Apply one exact unique replacement (target + replacement) OR multiple atomic edits "
                    "(edits: [{target, replacement}, ...]) inside an allowed file. Preserves line endings and BOM."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "target": {"type": "string"},
                        "replacement": {"type": "string"},
                        "edits": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "target": {"type": "string"},
                                    "replacement": {"type": "string"},
                                },
                                "required": ["target", "replacement"],
                            },
                        },
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": (
                    "Create or overwrite an allowed project file (append=false), or append a chunk to it (append=true). "
                    "For large files (>120 lines), prefer edit_file or multiple write_file(append=true) chunks to avoid JSON truncation. "
                    "HYGIENE: ONLY write real project files requested by the task. NEVER create temporary test/debug/probe/output files "
                    "(e.g. _out.html, page.html, c3.txt, dosya.py, test_tmp.py) in the workspace—use run_python for multi-line Python scripts "
                    "and http_request/web_fetch for HTTP responses instead. If an unavoidable temp file is created, delete it with delete_file before finishing."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Required file path relative to root (or filename)."},
                        "content": {"type": "string", "description": "Text content to write or append."},
                        "append": {
                            "type": "boolean",
                            "description": "If true, append content to the end of the file instead of overwriting.",
                        },
                    },
                    "required": ["path", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "delete_file",
                "description": (
                    "Safely delete a single file inside the allowed scope (never a directory). "
                    "Use this to clean up temporary/scratch files before finishing or when the user asks to remove a file."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Relative or absolute path of the file to delete inside scope."},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "inspect_image",
                "description": "Load a PNG/JPG image file from the allowed scope (e.g. template or incident screenshot) into vision.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to image inside scope."},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "http_request",
                "description": (
                    "Send an HTTP request to local APIs or REST endpoints (e.g. http://127.0.0.1:8765/api/status) and inspect JSON/text response. "
                    "Prefer web_fetch or web_browser for HTML web pages."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
                        "url": {"type": "string"},
                        "json_body": {"type": "object"},
                    },
                    "required": ["method", "url"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": (
                    "Search the web via DuckDuckGo and return titles, URLs, and snippets. "
                    "Follow up with web_fetch or web_browser to inspect promising URLs in full."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_fetch",
                "description": (
                    "Fetch a web URL and extract readable plain text (fast HTTP read for static HTML, docs, or JSON). "
                    "Switch to web_browser for JavaScript-rendered SPAs."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string"},
                    },
                    "required": ["url"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_browser",
                "description": (
                    "Interactive real Chrome browser: opens JS-rendered pages (React/Vue/SPAs), performs web searches, "
                    "clicks elements, fills forms, scrolls, inspects DOM content, and attaches live screenshots to vision. "
                    "Prefer web_fetch or http_request for simple static HTML or JSON endpoints."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["open", "search", "click", "type", "scroll", "back", "snapshot", "eval_js", "close"],
                            "description": "Browser action: open URL, search query, click element/coords, fill input, scroll, take snapshot, or close.",
                        },
                        "url": {"type": "string", "description": "URL for 'open'."},
                        "query": {"type": "string", "description": "Search keywords for 'search'."},
                        "selector": {"type": "string", "description": "CSS selector for 'click' or 'type'."},
                        "text": {"type": "string", "description": "Visible text to match for 'click', or text value to enter for 'type'."},
                        "x": {"type": "number", "description": "Optional X viewport pixel for 'click'."},
                        "y": {"type": "number", "description": "Optional Y viewport pixel for 'click'."},
                        "press_enter": {"type": "boolean", "description": "For 'type': press Enter after filling."},
                        "direction": {"type": "string", "enum": ["down", "up", "top", "bottom"], "description": "Scroll direction for 'scroll'."},
                        "amount": {"type": "integer", "description": "Pixels to scroll (default 680)."},
                        "full_page": {"type": "boolean", "description": "Capture full page screenshot for 'open'/'snapshot'."},
                        "script": {"type": "string", "description": "Short read-only JS expression for 'eval_js'."},
                    },
                    "required": ["action"],
                },
            },
        },
    ]

    if allow_adb:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "adb_devices",
                        "description": "List connected ADB emulators/devices.",
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "capture_screen",
                        "description": (
                            "Capture a live screenshot from the emulator via ADB or Hay Day dashboard snapshot "
                            "and attach it to vision so you can inspect the live game screen."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "source": {
                                    "type": "string",
                                    "enum": ["auto", "adb", "dashboard"],
                                    "description": "Capture source (default 'adb'; pass 'dashboard' with dashboard_url if using an HTTP snapshot).",
                                },
                                "serial": {"type": "string", "description": "ADB serial (optional; auto-detects the connected device)."},
                                "dashboard_url": {
                                    "type": "string",
                                    "description": "Optional HTTP image snapshot URL.",
                                },
                            },
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "adb_tap",
                        "description": "Tap (x, y) on the connected Android emulator screen.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "x": {"type": "integer"},
                                "y": {"type": "integer"},
                                "serial": {"type": "string"},
                            },
                            "required": ["x", "y"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "adb_swipe",
                        "description": "Swipe from (x1, y1) to (x2, y2) on the emulator screen.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "x1": {"type": "integer"},
                                "y1": {"type": "integer"},
                                "x2": {"type": "integer"},
                                "y2": {"type": "integer"},
                                "duration_ms": {"type": "integer"},
                                "serial": {"type": "string"},
                            },
                            "required": ["x1", "y1", "x2", "y2"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "adb_key",
                        "description": "Send an Android keyevent (e.g. 4=BACK, 3=HOME) to the emulator.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "keycode": {"type": "integer"},
                                "serial": {"type": "string"},
                            },
                            "required": ["keycode"],
                        },
                    },
                },
            ]
        )

    if allow_shell:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "run_command",
                        "description": (
                            "DEFAULT SHELL TOOL — Run a fast single-line PowerShell command inside the workspace directory. "
                            "ALWAYS PREFER `run_command` (PowerShell) FIRST whenever a task can be done faster natively: "
                            "listing/checking/copying/moving/removing files (`Get-ChildItem`, `Get-Content`, `Select-String`, `Test-Path`, `Copy-Item`, `Move-Item`, `Remove-Item`), "
                            "`git`, `npm`, `node`, `pytest`, `python -m py_compile`, system/process/port queries, and simple one-liners. "
                            "CRITICAL RULES: (1) NEVER embed multi-line scripts, raw newlines, or multi-line `python -c` inside 'command' "
                            "(causes tool JSON parse errors); use 'run_python' ONLY when Python logic is genuinely necessary. "
                            "(2) Do NOT dump HTTP/HTML responses to files like 'curl -o page.html' or '-OutFile _o.html'—use 'http_request' or 'web_fetch' instead. "
                            "(3) Foreground commands abort cleanly if they exceed timeout_sec (default 35s); NEVER run servers or infinite loops in foreground—set background=true instead and stop later with stop_background(pid)."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "command": {"type": "string", "description": "Concise single-line PowerShell command (NO multi-line code blocks)."},
                                "timeout_sec": {
                                    "type": "integer",
                                    "description": "Seconds before terminating hung command (default 35, max 120).",
                                },
                                "background": {
                                    "type": "boolean",
                                    "description": "Set true for long-running servers/daemons; captures startup logs (~2.5s) and returns PID immediately.",
                                },
                            },
                            "required": ["command"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "run_python",
                        "description": (
                            "Execute a multi-line Python script in an isolated auto-deleted OS temp file (cwd = workspace root). "
                            "Use this ONLY when Python is actually necessary — e.g., multi-line Python logic, importing project modules or Python libraries, "
                            "AST/binary/image/PDF/SQLite processing, or complex calculations/transforms that are awkward in PowerShell. "
                            "Do NOT use `run_python` for simple shell/CLI tasks, listing/copying/moving/deleting files, basic text searches, "
                            "`git`/`npm`/`pytest` calls, or wrapping shell commands with `subprocess` — use `run_command` (PowerShell) instead because it is faster."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "code": {"type": "string", "description": "Complete Python code to execute (runs in an auto-deleted OS temp file)."},
                                "timeout_sec": {
                                    "type": "integer",
                                    "description": "Seconds before terminating hung script (default 35, max 120).",
                                },
                            },
                            "required": ["code"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "stop_background",
                        "description": "Stop a background server/process started earlier with run_command(background=true).",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "pid": {"type": "integer", "description": "Process ID returned by run_command(background=true). If omitted, stops all background jobs."},
                            },
                        },
                    },
                },
            ]
        )

    if has_image_gen and not plan_mode and (allow_write or allow_subagents):
        tools.append(gen_image_schema)

    if has_music_gen and not plan_mode:
        tools.append(gen_music_schema)

    if allow_self_dev and allow_write and allow_subagents and not plan_mode:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "self_prepare_staging",
                        "description": (
                            "Create or sync the isolated staging copy of LocalAI Studio at .self_dev/staging. "
                            "ALWAYS call this before editing the agent's own code or UI design, then edit files ONLY under .self_dev/staging/."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "reset": {
                                    "type": "boolean",
                                    "description": "If true, discard previous unpromoted staging edits and copy fresh from live code.",
                                }
                            },
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "self_test_sandbox",
                        "description": (
                            "Compile, boot isolated sandbox server (port 8795), run desktop (1440x900) and mobile (390x844) "
                            "Chrome Playwright UI/HTTP/console checks on .self_dev/staging, and attach both screenshots to your Vision."
                        ),
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "self_promote_update",
                        "description": (
                            "Promote tested .self_dev/staging updates to live production via zero-downtime Blue/Green Supervisor swap "
                            "(with automatic rollback snapshot if the new worker fails health check)."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "summary": {
                                    "type": "string",
                                    "description": "Concise summary of the changes being promoted.",
                                }
                            },
                            "required": ["summary"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "self_rollback_update",
                        "description": "Rollback live LocalAI code/UI to the previous automatic snapshot and swap slots cleanly.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "snapshot_id": {
                                    "type": "string",
                                    "description": "Optional specific snapshot ID (defaults to latest).",
                                }
                            },
                        },
                    },
                },
            ]
        )

    if allow_subagents:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "spawn_subagents",
                        "description": (
                            "Launch 1 to 4 persistent specialist subagents (2 execute in parallel on GPU via -np 2). "
                            "Each subagent gets a persistent agent_id (e.g. 'sa_1') and keeps its full conversation & file memory "
                            "so you can follow up later with continue_subagents (e.g. Research -> Implement -> Test/Verify loop)."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "tasks": {
                                    "type": "array",
                                    "description": "1 to 4 independent tasks for parallel subagents.",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "role": {
                                                "type": "string",
                                                "description": "Short 2-4 word role title (e.g. 'Engine İnceleyici', 'Test Doğrulayıcı').",
                                            },
                                            "task": {
                                                "type": "string",
                                                "description": "Clear, self-contained instructions, target files/checks, and what report to return.",
                                            },
                                            "subpath": {
                                                "type": "string",
                                                "description": "Optional subfolder or file relative to workspace root to narrow scope.",
                                            },
                                            "allow_write": {
                                                "type": "boolean",
                                                "description": "Default false (read-only). Set true only when editing non-overlapping files.",
                                            },
                                            "allow_shell": {
                                                "type": "boolean",
                                                "description": "Default false. Allowed only if session shell is enabled (for running tests/commands).",
                                            },
                                            "allow_adb": {
                                                "type": "boolean",
                                                "description": "Default false. Set true for live emulator Vision/ADB test specialists when ADB is enabled.",
                                            },
                                        },
                                        "required": ["role", "task"],
                                    },
                                }
                            },
                            "required": ["tasks"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "continue_subagents",
                        "description": (
                            "Send follow-up tasks, fixes, feedback, or next-phase instructions to existing warm subagents by agent_id "
                            "(preserving their memory of files read & work done, running up to 2 in parallel). Can also upgrade permissions "
                            "(e.g. allow_write=true, allow_shell=true) after exploration."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "followups": {
                                    "type": "array",
                                    "description": "1 to 4 follow-up messages targeting existing subagents.",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "agent_id": {
                                                "type": "string",
                                                "description": "ID returned by spawn_subagents (e.g. 'sa_1').",
                                            },
                                            "message": {
                                                "type": "string",
                                                "description": "Next assignment, bug fix request, verification task, or feedback.",
                                            },
                                            "allow_write": {
                                                "type": "boolean",
                                                "description": "Optional: upgrade/set write permission for this follow-up.",
                                            },
                                            "allow_shell": {
                                                "type": "boolean",
                                                "description": "Optional: upgrade/set shell test permission for this follow-up.",
                                            },
                                            "allow_adb": {
                                                "type": "boolean",
                                                "description": "Optional: upgrade/set ADB emulator access for this follow-up.",
                                            },
                                        },
                                        "required": ["agent_id", "message"],
                                    },
                                }
                            },
                            "required": ["followups"],
                        },
                    },
                },
            ]
        )

    direct_mcp, direct_map = mcp.direct_openai_tools(max_direct=15)
    if direct_mcp:
        tools.extend(direct_mcp)
    elif mcp.all_tools():
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "mcp_search_tools",
                        "description": "Search available tools on connected MCP servers.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "server": {"type": "string", "description": "Optional MCP server name."},
                                "query": {"type": "string", "description": "Keyword filter."},
                            },
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "mcp_call",
                        "description": "Call a tool on a connected MCP server.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "server": {"type": "string"},
                                "tool": {"type": "string"},
                                "arguments": {"type": "object"},
                            },
                            "required": ["server", "tool"],
                        },
                    },
                },
            ]
        )
    if plan_mode and allow_subagents:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "submit_plan",
                    "description": (
                        "Submit a detailed, structured Antigravity-style Implementation Plan (title, markdown plan, and "
                        "execution checklist steps) for user review before any edits or commands run."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {
                                "type": "string",
                                "description": "Short clear plan title (e.g. 'Hay Day Watchdog ve Kurtarma Planı').",
                            },
                            "markdown": {
                                "type": "string",
                                "description": (
                                    "Full Markdown implementation plan containing: 1) Amaç & Kapsam, 2) İncelenen Dosyalar & Bulgular, "
                                    "3) Dosya Bazlı Değişiklik Planı, 4) Riskler, 5) Doğrulama Planı."
                                ),
                            },
                            "steps": {
                                "type": "array",
                                "description": "Ordered actionable implementation steps.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "title": {"type": "string"},
                                        "status": {"type": "string", "enum": ["pending", "in_progress", "done"]},
                                    },
                                    "required": ["title"],
                                },
                            },
                        },
                        "required": ["title", "markdown", "steps"],
                    },
                },
            }
        )

    if not allow_write or plan_mode:
        tools = [t for t in tools if t["function"]["name"] not in ("edit_file", "write_file", "delete_file")]
    if plan_mode:
        tools = [
            t for t in tools
            if t["function"]["name"] not in ("run_command", "run_python", "stop_background", "adb_tap", "adb_swipe", "adb_key", "generate_image", "generate_music")
        ]
    if not allow_subagents:
        tools = [t for t in tools if t["function"]["name"] != "update_plan"]
    if skydive_mode:
        web_tools = []
        for t in tools:
            fn = t.get("function") or {}
            if fn.get("name") in ("web_search", "web_fetch"):
                t_copy = dict(t)
                fn_copy = dict(fn)
                fn_copy["description"] = (
                    f"{fn.get('description', '')} "
                    "[Skydive: Secondary helper ONLY. NEVER replace desktop_open/desktop_observe with web_search when the user asks to act in an app, YouTube, browser, or on their PC.]"
                ).strip()
                t_copy["function"] = fn_copy
                web_tools.append(t_copy)
        sd_mcp_schemas: list[dict[str, Any]] = []
        sd_mcp_map: dict[str, tuple[str, str]] = {}
        for mt in mcp.all_tools():
            allowed_names = SKYDIVE_MCP_ALLOWLIST.get(mt.server)
            if allowed_names and mt.name in allowed_names:
                alias = f"mcp__{mt.server}__{mt.name}".replace("-", "_")[:64]
                sd_mcp_map[alias] = (mt.server, mt.name)
                sd_mcp_schemas.append(
                    {
                        "type": "function",
                        "function": {
                            "name": alias,
                            "description": f"[MCP:{mt.server}] {mt.description[:260]}",
                            "parameters": mt.input_schema,
                        },
                    }
                )
        return skydive_schemas + skill_memory_schemas + web_tools + sd_mcp_schemas, sd_mcp_map
    tools.extend(skill_memory_schemas)
    return tools, direct_map


def execute_tool(
    name: str,
    args: dict[str, Any],
    guard: ScopeGuard,
    mcp: MCPManager,
    direct_map: dict[str, tuple[str, str]],
    allow_shell: bool,
    allow_adb: bool,
    confirm_edit: bool,
    yolo: bool,
    model_name: str,
    allow_write: bool = True,
    allow_subagents: bool = False,
    base_url: str = "http://127.0.0.1:8080/v1",
    enable_thinking: bool = True,
    callbacks: AgentCallbacks | None = None,
    agent_label: str | None = None,
    plan_mode: bool = False,
    subagent_pool: SubagentPool | None = None,
    image_aspect: str | None = None,
    image_steps: int | None = None,
    image_model: str | None = None,
    default_ref_paths: list[str] | None = None,
    music_genre: str | None = None,
    music_vocal_mode: str | None = None,
    music_length: str | None = None,
    music_model: str | None = None,
    music_lm_model: str | None = None,
) -> tuple[str, list[tuple[str, str]]]:
    """Execute one tool call and return (text_output, [(mime, base64_img), ...])."""
    images: list[tuple[str, str]] = []
    try:
        if name in (
            "desktop_open",
            "desktop_system",
            "desktop_shell",
            "desktop_observe",
            "desktop_click",
            "desktop_type",
            "desktop_hotkey",
            "desktop_scroll",
            "desktop_drag",
            "desktop_window",
            "desktop_batch",
            "desktop_annotate",
        ):
            if callbacks is not None and callbacks.confirm is not None:
                cb_confirm: Any = lambda ptxt, det: confirm_action(ptxt, False, callbacks=callbacks, details=det)
            elif sys.stdin is not None and sys.stdin.isatty():
                cb_confirm = lambda ptxt, det: confirm_action(ptxt, False, callbacks=None, details=det)
            else:
                cb_confirm = None
            ok_sd, txt_sd, imgs_sd = skydive_mod.SKYDIVE.execute_action(name, args, confirm_cb=cb_confirm)
            if not ok_sd and not txt_sd.startswith(("Hata:", "Gizlilik", "Kullanıcı", "Hassas")):
                txt_sd = f"Hata: {txt_sd}"
            return txt_sd, imgs_sd

        if name == "submit_plan":
            if not allow_subagents:
                return "ERİŞİM ENGELLENDİ: Alt ajanlar ana plan sunamaz.", []
            title = str(args.get("title") or "Uygulama Planı").strip()[:120]
            markdown = str(args.get("markdown") or "").strip()
            raw_steps = list(args.get("steps") or [])[:12]
            steps = [
                {"title": str(s.get("title") or "").strip(), "status": str(s.get("status") or "pending")}
                for s in raw_steps
                if isinstance(s, dict) and str(s.get("title") or "").strip()
            ]
            if not markdown or not steps:
                return "Hata: submit_plan için dolu 'markdown' ve en az 1 adımlı 'steps' listesi gereklidir.", []
            plan_id = f"plan_{int(time.time())}_{int(time.monotonic() * 1000) % 10000}"
            if callbacks is not None and callbacks.emit is not None:
                _emit(callbacks, type="plan", steps=steps)
                _emit(
                    callbacks,
                    type="plan_artifact",
                    id=plan_id,
                    title=title,
                    markdown=markdown,
                    steps=steps,
                    status="pending",
                )
            else:
                with IO_LOCK:
                    console.print(Panel(Markdown(markdown), title=f"📋 Uygulama Planı: {title}", border_style="cyan"))
                    render_plan(steps)
            return (
                f"Uygulama planı '{title}' ({len(steps)} adım) kaydedildi ve kullanıcı onayına sunuldu. "
                "Şimdi kullanıcıya planın hazır olduğunu ve onay/revize beklediğini kısaca söyle (düzenleme aracı çağırma).",
                [],
            )

        if name in ("edit_file", "write_file", "run_command", "adb_tap", "adb_swipe", "adb_key") and plan_mode:
            return (
                "PLAN MODU AKTİF (Salt-okunur aşama): Değişiklik veya komut çalıştırmadan önce incelemeyi tamamlayıp "
                "submit_plan aracını çağırarak uygulama planını kullanıcı onayına sun.",
                [],
            )

        if name == "update_plan":
            with IO_LOCK:
                return render_plan(list(args.get("steps") or []), callbacks=callbacks), []

        if name == "list_files":
            if guard.single_file is not None and not guard.unrestricted:
                return f"[Kilitli Tek Dosya] {guard.single_file.name}", []
            sub = guard.resolve_path(str(args.get("subpath", ".")))
            if sub.is_file():
                return str(sub.relative_to(guard.root_dir)), []
            entries: list[str] = []
            for p in sorted(sub.iterdir()):
                if p.name in SKIP_DIRS:
                    continue
                rel = p.relative_to(guard.root_dir) if p.is_relative_to(guard.root_dir) else p
                entries.append(f"{rel}/" if p.is_dir() else str(rel))
                if len(entries) >= 200:
                    entries.append("... (200 öğede kesildi)")
                    break
            return "\n".join(entries) if entries else "(boş klasör)", []

        if name == "find_files":
            pattern = str(args.get("pattern", "*")).strip() or "*"
            if guard.single_file is not None and not guard.unrestricted:
                return guard.single_file.name, []
            base_dir = guard.subpath_scope or guard.root_dir
            found: list[str] = []
            norm_pat = pattern.replace("\\", "/")
            for p in _iter_project_files(base_dir, max_files=10000):
                rel_base = p.relative_to(base_dir).as_posix()
                if fnmatch.fnmatch(p.name, norm_pat) or fnmatch.fnmatch(rel_base, norm_pat):
                    rel_out = str(p.relative_to(guard.root_dir)) if p.is_relative_to(guard.root_dir) else str(p)
                    found.append(rel_out)
                    if len(found) >= 150:
                        found.append("... (150 sonuçta kesildi)")
                        break
            return "\n".join(found) if found else "Dosya bulunamadı.", []

        if name == "search_text":
            query = str(args.get("query", ""))
            if not query:
                return "Hata: 'query' boş olamaz.", []
            use_regex = bool(args.get("regex", False))
            target = (
                guard.single_file
                if (guard.single_file is not None and not guard.unrestricted)
                else guard.resolve_path(str(args.get("subpath", ".")))
            )
            rg_exe = core_paths.find_rg_exe()
            if rg_exe and target.exists():
                rg_cmd = [
                    rg_exe,
                    "--line-number",
                    "--no-heading",
                    "--ignore-case",
                    "--color", "never",
                    "--max-count", "10",
                    "--max-filesize", "1M",
                ]
                for sd_name in SKIP_DIRS:
                    rg_cmd.extend(["--glob", f"!{sd_name}"])
                if not use_regex:
                    rg_cmd.append("--fixed-strings")
                rg_cmd.extend([query, str(target)])
                try:
                    proc = subprocess.run(
                        rg_cmd,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=12,
                        creationflags=core_paths.NO_WINDOW_FLAG,
                    )
                    if proc.returncode in (0, 1):
                        lines_out: list[str] = []
                        root_prefix = str(guard.root_dir)
                        for raw_ln in (proc.stdout or "").splitlines():
                            clean_ln = raw_ln
                            if not guard.single_file and raw_ln.startswith(root_prefix):
                                clean_ln = raw_ln[len(root_prefix):].lstrip("\\/")
                            elif guard.single_file:
                                clean_ln = f"{guard.single_file.name}:{raw_ln}" if not raw_ln.startswith(guard.single_file.name) else raw_ln
                            lines_out.append(clean_ln[:220])
                            if len(lines_out) >= 60:
                                lines_out.append("... (60 sonuçta kesildi)")
                                break
                        return ("\n".join(lines_out) if lines_out else "Eşleşme bulunamadı."), []
                except Exception:
                    pass

            files = [target] if target.is_file() else _iter_project_files(target, max_files=5000)
            pat_re = None
            if use_regex:
                try:
                    pat_re = re.compile(query, re.IGNORECASE)
                except re.error as re_err:
                    return f"Hata: Geçersiz regex ({re_err}).", []
            q_low = query.lower()
            hits: list[str] = []
            for f in files:
                try:
                    if f.stat().st_size > 1_048_576:
                        continue
                except OSError:
                    continue
                if _is_binary_file(f):
                    continue
                try:
                    text = f.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                file_hits = 0
                for idx, line in enumerate(text.splitlines(), 1):
                    matched = bool(pat_re.search(line)) if pat_re is not None else (q_low in line.lower())
                    if matched:
                        rel = f.name if guard.single_file else (
                            str(f.relative_to(guard.root_dir)) if f.is_relative_to(guard.root_dir) else str(f)
                        )
                        hits.append(f"{rel}:{idx}: {line.strip()[:200]}")
                        file_hits += 1
                        if len(hits) >= 60:
                            return "\n".join(hits) + "\n... (60 sonuçta kesildi)", []
                        if file_hits >= 10:
                            break
            return ("\n".join(hits) if hits else "Eşleşme bulunamadı."), []

        if name == "read_file":
            p = guard.resolve_path(str(args.get("path", "")), require_non_empty=True)
            if p.exists() and p.is_dir():
                return f"Hata: '{p}' bir klasördür, dosya yolu belirt.", []
            if not p.is_file():
                return f"Hata: '{p}' bulunamadı.", []
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            start = max(1, int(args.get("start_line") or 1))
            end = min(len(lines), int(args.get("end_line") or (start + 149)))
            end = min(end, start + 199)
            numbered = [f"{i}: {lines[i - 1]}" for i in range(start, end + 1)]
            out = f"Dosya: {p.name} (satır {start}-{end} / toplam {len(lines)})\n" + "\n".join(numbered)
            if len(out) > 9000:
                out = out[:9000] + "\n... (9000 karakterde kesildi; devamı için start_line kullan)"
            return out, []

        if name == "outline_file":
            p = guard.resolve_path(str(args.get("path", "")), require_non_empty=True)
            return tc_mod.outline_file(p), []

        if name == "git_status":
            return tc_mod.git_status(guard.root_dir), []

        if name == "git_diff":
            fp_arg = str(args.get("path") or "").strip()
            if fp_arg:
                fp_arg = str(guard.resolve_path(fp_arg).relative_to(guard.root_dir))
            return tc_mod.git_diff(guard.root_dir, file_path=fp_arg, staged=bool(args.get("staged", False))), []

        if name == "git_log":
            return tc_mod.git_log(guard.root_dir, limit=int(args.get("limit") or 15)), []

        if name == "skill_recall":
            hits = skills_mod.recall_skills(
                str(args.get("query") or ""),
                domain=(str(args.get("domain") or "").strip() or None),
                limit=4,
            )
            if not hits:
                return "Bu görevle eşleşen kayıtlı beceri bulunamadı.", []
            return skills_mod.format_skills_context(hits, max_chars=2400), []

        if name == "skill_save":
            saved = skills_mod.save_skill(
                title=str(args.get("title") or ""),
                steps=str(args.get("steps") or ""),
                pitfalls=str(args.get("pitfalls") or ""),
                app_hint=str(args.get("app_hint") or ""),
                domain=str(args.get("domain") or "desktop"),
                source="agent",
            )
            return f"Beceri kaydedildi: [Skill #{saved['id']}] {saved['title']} (güven %{round(saved['confidence'] * 100)})", []

        if name == "skill_lesson":
            updated = skills_mod.record_lesson(
                topic=str(args.get("topic") or ""),
                mistake=str(args.get("mistake") or ""),
                correction=str(args.get("correction") or ""),
                app_hint=str(args.get("app_hint") or ""),
                domain=str(args.get("domain") or "desktop"),
            )
            return f"Ders kaydedildi: [Skill #{updated['id']}] {updated['title']}", []

        if name == "read_skill":
            return rs_mod.read_skill(str(args.get("name", "")), guard.root_dir), []

        if name == "edit_file":
            if not allow_write:
                return "ERİŞİM ENGELLENDİ: Bu alt ajan salt-okunur modda, dosya düzenleyemez.", []
            p = guard.resolve_path(str(args.get("path", "")), require_non_empty=True)
            if p.exists() and p.is_dir():
                return f"Hata: '{p}' bir klasördür, dosya olarak düzenlenemez.", []
            if not p.is_file():
                return f"Hata: '{p}' bulunamadı.", []
            raw_edits = args.get("edits")
            if isinstance(raw_edits, list) and raw_edits:
                edits_list = raw_edits
            else:
                edits_list = [{"target": str(args.get("target", "")), "replacement": str(args.get("replacement", ""))}]
            with FILE_LOCK:
                old_text, eol, has_bom = tc_mod.read_text_preserve_format(p)
                new_text, edit_err = tc_mod.apply_edits_atomic(old_text, edits_list)
                if edit_err:
                    return edit_err, []
                with IO_LOCK:
                    diff_txt = print_diff(p, old_text, new_text, callbacks=callbacks, agent_label=agent_label)
                if confirm_edit and not confirm_action(
                    f"[{p.name}] Bu değişikliği uygula?",
                    yolo,
                    callbacks=callbacks,
                    details={"kind": "edit", "path": str(p), "filename": p.name, "diff": diff_txt},
                ):
                    return "Kullanıcı değişikliği reddetti.", []
                if callbacks is not None and callbacks.on_file_will_write is not None:
                    callbacks.on_file_will_write(p)
                tc_mod.write_text_preserve_format(p, new_text, eol=eol, has_bom=has_bom)
                diag = tc_mod.run_quick_diagnostics(p)
            msg_out = f"Başarılı: '{p.name}' güncellendi ({len(edits_list)} düzenleme)."
            if diag:
                msg_out += f"\n{diag}"
            return msg_out, []

        if name == "write_file":
            if not allow_write:
                return "ERİŞİM ENGELLENDİ: Bu alt ajan salt-okunur modda, dosya yazamaz.", []
            if "content" not in args:
                return (
                    "Hata: write_file için 'content' parametresi eksik (JSON kesilmiş olabilir; "
                    "büyük dosyalarda edit_file kullan veya append=true ile küçük parçalarda yaz).",
                    [],
                )
            p = guard.resolve_path(str(args.get("path", "")), require_non_empty=True)
            if p.exists() and p.is_dir():
                return f"Hata: '{p}' bir klasördür, üzerine dosya olarak yazılamaz.", []
            append_mode = bool(args.get("append", False))
            chunk = str(args.get("content", ""))
            with FILE_LOCK:
                existed_before = p.exists()
                if p.parent and not p.parent.exists():
                    if guard.single_file is not None and not guard.unrestricted:
                        return "ERİŞİM ENGELLENDİ: Tek dosya modunda yeni klasör oluşturulamaz.", []
                    p.parent.mkdir(parents=True, exist_ok=True)
                old_text = p.read_text(encoding="utf-8", errors="replace") if existed_before else ""
                new_text = (old_text + chunk) if append_mode else chunk
                with IO_LOCK:
                    diff_txt = print_diff(
                        p,
                        "" if append_mode else old_text,
                        chunk if append_mode else new_text,
                        callbacks=callbacks,
                        agent_label=agent_label,
                    )
                if confirm_edit and not confirm_action(
                    f"[{p.name}] {'Dosyaya ekleme yap?' if append_mode else 'Dosyayı yaz?'}",
                    yolo,
                    callbacks=callbacks,
                    details={"kind": "write", "path": str(p), "filename": p.name, "diff": diff_txt, "append": append_mode},
                ):
                    return "Kullanıcı yazmayı reddetti.", []
                if callbacks is not None and callbacks.on_file_will_write is not None:
                    callbacks.on_file_will_write(p)
                core_paths.atomic_write_text(p, new_text, encoding="utf-8")
                diag = "" if append_mode else tc_mod.run_quick_diagnostics(p)
            hygiene_note = ""
            if not existed_before and _is_throwaway_filename(p.name):
                hygiene_note = (
                    f"\n[Çalışma Alanı Hijyeni: '{p.name}' geçici/test görünümlü yeni bir dosya. "
                    "Yalnızca doğrulama/deneme amaçlıysa bir sonraki seferde `run_python` kullan; görev bitmeden `delete_file` ile temizle.]"
                )
            if append_mode:
                return f"Başarılı: '{p.name}' sonuna {len(chunk)} karakter eklendi (toplam {len(new_text)}).{hygiene_note}", []
            w_msg = f"Başarılı: '{p.name}' yazıldı ({len(new_text)} karakter)."
            if diag:
                w_msg += f"\n{diag}"
            if hygiene_note:
                w_msg += hygiene_note
            return w_msg, []

        if name == "delete_file":
            if not allow_write:
                return "ERİŞİM ENGELLENDİ: Bu oturum salt-okunur modda, dosya silemez.", []
            p = guard.resolve_path(str(args.get("path", "")), require_non_empty=True)
            if not p.exists():
                return f"Hata: '{p.name}' bulunamadı.", []
            if p.is_dir():
                return f"Hata: '{p.name}' bir klasördür; delete_file yalnızca tek dosya silebilir.", []
            if confirm_edit and not confirm_action(
                f"[{p.name}] Dosyayı sil?",
                yolo,
                callbacks=callbacks,
                details={"kind": "delete", "path": str(p), "filename": p.name},
            ):
                return "Kullanıcı silmeyi reddetti.", []
            with FILE_LOCK:
                if callbacks is not None and callbacks.on_file_will_write is not None:
                    callbacks.on_file_will_write(p)
                p.unlink()
            return f"Başarılı: '{p.name}' silindi.", []

        if name == "inspect_image":
            raw_p = str(args.get("path", "")).strip()
            p = _resolve_media_input_path(raw_p, guard)
            if p.exists() and p.is_dir():
                return f"Hata: '{p}' bir klasördür, görsel dosyası ver.", []
            if not p.is_file():
                return f"Hata: '{p}' bulunamadı.", []
            mime, b64, size = encode_image_b64(p.read_bytes())
            images.append((mime, b64))
            if model_name == FAST_MODEL:
                return f"Görsel yüklendi ({size[0]}x{size[1]}). Not: Ajan Vision analizi için /smart (35B) gerekir.", images
            return f"Görsel yüklendi: {p.name} ({size[0]}x{size[1]}).", images

        if name == "capture_screen":
            if not allow_adb:
                return "ERİŞİM ENGELLENDİ: Emülatör/ADB araçları kapalı.", []
            src = str(args.get("source", "adb")).strip().lower()
            requested_serial = str(args.get("serial") or "").strip()
            dash_url = str(args.get("dashboard_url") or os.environ.get("LOCALAI_SNAPSHOT_URL") or "").strip()
            raw_bytes: bytes | None = None
            used_src = ""
            if dash_url and src in ("auto", "dashboard"):
                try:
                    with httpx.Client(timeout=3.0) as hc:
                        r = hc.get(dash_url)
                        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                            raw_bytes = r.content
                            used_src = f"dashboard ({dash_url})"
                except Exception:
                    if src == "dashboard":
                        return f"Hata: Dashboard snapshot alınamadı ({dash_url}).", []
            elif src == "dashboard" and not dash_url:
                return "Hata: 'dashboard' kaynağı için 'dashboard_url' parametresi gereklidir.", []
            if raw_bytes is None:
                adb_exe = core_paths.find_adb_exe()
                if adb_exe is None:
                    return "Hata: ADB bulunamadı (PATH veya ANDROID_HOME içinde adb kurulu değil).", []
                with ADB_LOCK:
                    serial, err_msg = _resolve_adb_serial(adb_exe, requested_serial)
                    if not serial:
                        return err_msg, []
                    raw_bytes = subprocess.check_output(
                        [str(adb_exe), "-s", serial, "exec-out", "screencap", "-p"],
                        timeout=15,
                        creationflags=core_paths.NO_WINDOW_FLAG,
                    )
                if not raw_bytes or len(raw_bytes) < 64:
                    return f"Hata: '{serial}' cihazından boş ekran görüntüsü döndü (ekran kilitli veya korumalı olabilir).", []
                used_src = f"adb ({serial})"
            CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
            mime, b64, size = encode_image_b64(raw_bytes)
            saved = CAPTURES_DIR / "latest.jpg"
            saved.write_bytes(base64.b64decode(b64))
            images.append((mime, b64))
            if model_name == FAST_MODEL:
                return (
                    f"Ekran görüntüsü alındı ({used_src}, {size[0]}x{size[1]}) -> {saved}. "
                    "Not: Görseli analiz etmek için /smart komutuyla qwen3.6 modeline geç."
                ), images
            return f"Canlı ekran yakalandı ({used_src}, {size[0]}x{size[1]}) -> {saved}.", images

        if name == "generate_image":
            prompt_txt = str(args.get("prompt") or "").strip()
            if not prompt_txt:
                return "Hata: 'prompt' boş olamaz.", []
            neg_txt = str(args.get("negative_prompt") or "").strip()
            ui_aspect = (image_aspect or "").strip()
            aspect = ui_aspect if (ui_aspect and ui_aspect != "auto") else str(args.get("aspect_ratio") or "auto").strip()
            ui_steps = int(image_steps or 0)
            steps = ui_steps if ui_steps >= 8 else int(args.get("steps") or 24)
            pref_model = ig.normalize_image_model(image_model or "noctq_v4")
            if pref_model in ("noctq_v4", "moss") or pref_model.startswith(("ckpt:", "dm:")):
                engine = pref_model
            else:
                raw_eng = str(args.get("engine") or "noctq_v4").strip()
                engine = "noctq_v4" if raw_eng in ("", "auto") else ig.normalize_image_model(raw_eng)
            used_model = ig.resolve_effective_image_model(engine)

            raw_refs: list[str] = []
            single_ref = str(args.get("reference_image") or "").strip()
            if single_ref:
                raw_refs.append(single_ref)
            multi_ref = args.get("reference_images")
            if isinstance(multi_ref, list):
                for item in multi_ref:
                    s = str(item or "").strip()
                    if s and s not in raw_refs:
                        raw_refs.append(s)

            ref_paths: list[Path] = []
            for ritem in raw_refs[:6]:
                rp = _resolve_media_input_path(ritem, guard)
                if not rp.is_file():
                    return f"Hata: Referans görsel bulunamadı ({ritem}).", []
                if rp not in ref_paths:
                    ref_paths.append(rp)

            # Fail-safe: bind user's current-turn attached reference images if LLM omitted or dropped any
            attached_defaults: list[Path] = []
            for dp_str in (default_ref_paths or [])[:6]:
                with contextlib.suppress(Exception):
                    drp = _resolve_media_input_path(dp_str, guard)
                    if drp.is_file() and drp not in attached_defaults:
                        attached_defaults.append(drp)
            if attached_defaults:
                if not ref_paths:
                    ref_paths = list(attached_defaults)
                elif len(attached_defaults) >= 2 and all(rp in attached_defaults for rp in ref_paths) and len(ref_paths) < len(attached_defaults):
                    ref_paths = list(attached_defaults)

            out_dest: Path | None = None
            raw_save = str(args.get("save_path") or "").strip()
            if raw_save and not plan_mode and allow_write:
                out_dest = guard.resolve_path(raw_save, require_non_empty=True)
                if confirm_edit and not confirm_action(
                    f"Üretilen görsel '{out_dest}' konumuna kaydedilsin mi?",
                    yolo,
                    callbacks=callbacks,
                    details={"kind": "write", "path": str(out_dest)},
                ):
                    out_dest = None
                elif callbacks is not None and callbacks.on_file_will_write is not None and out_dest is not None:
                    callbacks.on_file_will_write(out_dest)

            def _status_notify(txt: str) -> None:
                if callbacks is not None and callbacks.emit is not None:
                    _emit(callbacks, type="status", agent=agent_label, level="info", text=txt)
                else:
                    safe_print(f"[cyan]🎨 {txt}[/cyan]")

            def _preview_notify(info: dict[str, Any]) -> None:
                if callbacks is not None and callbacks.emit is not None:
                    _emit(callbacks, type="image_preview", agent=agent_label, **info)

            gen_path, raw_png = ig.generate_local_image(
                prompt=prompt_txt,
                negative_prompt=neg_txt,
                aspect_ratio=aspect,
                steps=steps,
                reference_paths=ref_paths,
                output_dest=out_dest,
                engine=used_model,
                unload_llm_fn=lambda: unload_idle_models(base_url),
                is_cancelled=callbacks.is_cancelled if callbacks else None,
                status_cb=_status_notify,
                preview_cb=_preview_notify,
            )
            if callbacks is not None and callbacks.on_generated_file is not None:
                with contextlib.suppress(Exception):
                    callbacks.on_generated_file(gen_path)
            mime, b64, size = encode_image_b64(raw_png, max_dim=1600)
            images.append((mime, b64))
            return f"Görsel üretildi ({size[0]}x{size[1]}, {steps} adım, oran={aspect}, model={used_model}) -> {gen_path}\nKullanılan Prompt: {prompt_txt[:260]}", images

        if name == "generate_music":
            ui_genre = (music_genre or "").strip().lower()
            arg_genre = str(args.get("genre") or "").strip().lower()
            genre = arg_genre if arg_genre else (ui_genre if ui_genre and ui_genre != "custom" else "pop")
            raw_vocal = str(args.get("vocal_mode") or args.get("vocal_language") or "").strip().lower() or (music_vocal_mode or "").strip().lower() or "auto"
            vocal_mode, vocal_lang = mg.normalize_vocal(raw_vocal)
            arg_dur = args.get("duration_seconds")
            try:
                arg_dur = float(arg_dur) if arg_dur is not None and float(arg_dur) >= 10.0 else None
            except (TypeError, ValueError):
                arg_dur = None
            ui_len = (music_length or "").strip().lower()
            length, duration = mg.normalize_length(ui_len if ui_len in mg.MUSIC_DURATIONS else None, arg_dur)
            custom_prompt = str(args.get("prompt") or "").strip()
            final_prompt, preset_bpm, preset_key = mg.build_music_prompt(genre, custom_prompt, vocal_mode)
            bpm = int(args.get("bpm") or 0) or (preset_bpm if preset_bpm else None)
            key_scale = str(args.get("key_scale") or "").strip() or (preset_key or None)

            def _m_status(txt: str) -> None:
                if callbacks is not None and callbacks.emit is not None:
                    _emit(callbacks, type="status", agent=agent_label, level="info", text=f"🎵 {txt}")
                else:
                    safe_print(f"[magenta]🎵 {txt}[/cyan]")

            def _m_preview(info: dict[str, Any]) -> None:
                if callbacks is not None and callbacks.emit is not None:
                    _emit(callbacks, type="music_preview", agent=agent_label, **info)

            try:
                unload_idle_models(base_url)
            except Exception:
                pass
            gen_path, raw_audio = mg.generate_local_music(
                prompt=final_prompt,
                lyrics=str(args.get("lyrics") or "").strip() or None,
                duration_seconds=duration,
                bpm=bpm,
                key_scale=key_scale,
                vocal_language=vocal_lang,
                steps=int(args.get("steps") or 8),
                seed=int(args.get("seed") or -1),
                audio_format="mp3",
                dit_model=(music_model or str(args.get("model") or "").strip() or None),
                lm_model_path=(music_lm_model or str(args.get("lm_model_path") or "").strip() or None),
                unload_llm_fn=lambda: unload_idle_models(base_url),
                is_cancelled=callbacks.is_cancelled if callbacks else None,
                status_cb=_m_status,
                preview_cb=_m_preview,
            )
            if callbacks is not None and callbacks.on_generated_file is not None:
                with contextlib.suppress(Exception):
                    callbacks.on_generated_file(gen_path)
            genre_label = mg.MUSIC_GENRES.get(genre, {}).get("label", genre)
            lyrics_txt = str(args.get("lyrics") or "").strip()
            track_title = str(args.get("title") or "").strip() or f"{genre_label} Track"
            if callbacks is not None and callbacks.emit is not None:
                _emit(
                    callbacks,
                    type="music_track",
                    agent=agent_label,
                    path=str(gen_path),
                    filename=gen_path.name,
                    title=track_title,
                    genre=genre,
                    genre_label=genre_label,
                    vocal_mode=vocal_mode,
                    vocal_lang=vocal_lang,
                    duration_seconds=round(duration, 1),
                    bpm=int(bpm or 0),
                    key_scale=key_scale or "",
                    prompt=final_prompt[:400],
                    lyrics=lyrics_txt[:2400],
                    size_kb=len(raw_audio) // 1024,
                )
            return (
                f"Müzik üretildi ({track_title}, {genre_label}, {vocal_mode}/{vocal_lang}, {duration:.0f}sn, {len(raw_audio)//1024} KB) -> {gen_path}\n"
                f"Stil: {final_prompt[:260]}",
                images,
            )

        if name == "adb_devices":
            if not allow_adb or not ADB_EXE.exists():
                return "Hata: ADB kullanılamıyor.", []
            with ADB_LOCK:
                out = subprocess.check_output(
                    [str(ADB_EXE), "devices", "-l"],
                    text=True,
                    timeout=10,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            return out.strip(), []

        if name in ("adb_tap", "adb_swipe", "adb_key"):
            adb_exe = core_paths.find_adb_exe()
            if not allow_adb or adb_exe is None:
                return "Hata: ADB kullanılamıyor.", []
            with ADB_LOCK:
                serial, err_msg = _resolve_adb_serial(adb_exe, str(args.get("serial") or "").strip())
            if not serial:
                return err_msg, []
            if name == "adb_tap":
                cmd = [str(adb_exe), "-s", serial, "shell", "input", "tap", str(int(args["x"])), str(int(args["y"]))]
                desc = f"ADB tap ({args['x']}, {args['y']}) @ {serial}"
            elif name == "adb_swipe":
                dur = int(args.get("duration_ms") or 300)
                cmd = [
                    str(adb_exe), "-s", serial, "shell", "input", "swipe",
                    str(int(args["x1"])), str(int(args["y1"])), str(int(args["x2"])), str(int(args["y2"])), str(dur),
                ]
                desc = f"ADB swipe ({args['x1']},{args['y1']})->({args['x2']},{args['y2']}) @ {serial}"
            else:
                cmd = [str(adb_exe), "-s", serial, "shell", "input", "keyevent", str(int(args["keycode"]))]
                desc = f"ADB keyevent {args['keycode']} @ {serial}"
            if not confirm_action(desc, yolo, callbacks=callbacks, details={"kind": "adb", "description": desc}):
                return "Kullanıcı ADB aksiyonunu reddetti.", []
            with ADB_LOCK:
                subprocess.run(
                    cmd,
                    check=True,
                    timeout=10,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            return f"Tamam: {desc}", []

        if name == "http_request":
            method = str(args.get("method", "GET")).upper()
            url = str(args.get("url", ""))
            body = args.get("json_body")
            with httpx.Client(timeout=15.0) as hc:
                r = hc.request(method, url, json=body)
            txt = r.text[:6000]
            return f"HTTP {r.status_code}\n{txt}", []

        if name == "web_search":
            q = str(args.get("query", "")).strip()
            if not q:
                return "Hata: query boş.", []
            headers = {"User-Agent": "Mozilla/5.0"}
            with httpx.Client(timeout=15.0, follow_redirects=True) as hc:
                r = hc.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=headers)
            soup = BeautifulSoup(r.text, "html.parser")
            results: list[str] = []
            for item in soup.select(".result")[:8]:
                a = item.select_one(".result__a")
                snip = item.select_one(".result__snippet")
                if not a:
                    continue
                href = a.get("href", "")
                results.append(f"- {a.get_text(strip=True)}\n  URL: {href}\n  {snip.get_text(strip=True) if snip else ''}")
            return ("\n".join(results) if results else "Arama sonucu bulunamadı."), []

        if name == "web_fetch":
            url = str(args.get("url", "")).strip()
            with httpx.Client(timeout=20.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as hc:
                r = hc.get(url)
            ctype = r.headers.get("content-type", "")
            if "html" in ctype.lower():
                soup = BeautifulSoup(r.text, "html.parser")
                for bad in soup(["script", "style", "noscript"]):
                    bad.decompose()
                text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True))
            else:
                text = r.text
            return text[:8000] + ("\n... (kırpıldı)" if len(text) > 8000 else ""), []

        if name == "web_browser":
            act = str(args.get("action") or "open").strip().lower()
            res = _BROWSER_BRIDGE.call(act, args)
            if not res.get("ok"):
                return f"Hata: Tarayıcı işlemi başarısız ({act}): {res.get('error', 'bilinmeyen hata')}", []
            if res.get("closed"):
                return str(res.get("message") or "Tarayıcı kapatıldı."), []

            b64_raw = str(res.get("screenshot_b64") or "")
            if b64_raw:
                try:
                    raw_jpg = base64.b64decode(b64_raw)
                    bdir = CAPTURES_DIR / "browser"
                    bdir.mkdir(parents=True, exist_ok=True)
                    (bdir / "latest_browser.jpg").write_bytes(raw_jpg)
                    mime, norm_b64, _ = encode_image_b64(raw_jpg, max_dim=1440)
                    images.append((mime, norm_b64))
                except Exception:
                    pass

            parts = [
                f"Başlık: {res.get('title') or '(Başlıksız)'}",
                f"URL: {res.get('url') or ''}",
                f"Scroll: {res.get('scrollY', 0)} / {res.get('scrollH', 0)} px",
            ]
            if res.get("captcha_gate"):
                parts.append("[UYARI: Bu sayfada CAPTCHA / İnsan doğrulaması algılandı. Aşmaya çalışma; kullanıcıya bildir!]")
            if res.get("eval_result"):
                parts.append(f"JS Çıktısı:\n{res['eval_result']}")
            links = res.get("links") or []
            if links:
                ltxt = "\n".join(f"  - [{i+1}] {l.get('text','')} -> {l.get('href','')}" for i, l in enumerate(links[:12]))
                parts.append(f"Bağlantılar:\n{ltxt}")
            inputs = res.get("inputs") or []
            if inputs:
                itxt = ", ".join(f"{x.get('selector')} ({x.get('placeholder') or x.get('type')})" for x in inputs[:6])
                parts.append(f"Form Alanları: {itxt}")
            buttons = res.get("buttons") or []
            if buttons:
                btxt = ", ".join(f"{b.get('text')} [{b.get('selector')}]" for b in buttons[:6])
                parts.append(f"Butonlar: {btxt}")
            page_txt = str(res.get("text") or "").strip()
            if page_txt:
                parts.append(f"Sayfa İçeriği:\n{page_txt[:5200]}")
            return "\n".join(parts), images

        if name == "self_prepare_staging":
            if not (allow_write and allow_subagents and guard.can_access_self()):
                return "ERİŞİM ENGELLENDİ: Bu oturumda kendini güncelleme staging aracına izin yok.", []
            res = sd.prepare_staging(force_reset=bool(args.get("reset", False)))
            return (
                f"Staging hazır: '{res['staging_dir']}' ({res['file_count']} dosya, hash={res['hash'][:12]}).\n"
                "Düzenlemelerini DOĞRUDAN canlı dosyalara değil `.self_dev/staging/...` altına yap (örn: `.self_dev/staging/web_ui/styles.css`). "
                "Bitince `self_test_sandbox` çalıştır.",
                [],
            )

        if name == "self_test_sandbox":
            if not (allow_subagents and guard.can_access_self()):
                return "ERİŞİM ENGELLENDİ: Sandbox testi bu oturumda kapalı.", []
            res = sd.run_sandbox_verification()
            for sp_key in ("desktop_preview", "mobile_preview"):
                sp = str(res.get(sp_key) or "")
                if sp and Path(sp).is_file():
                    with contextlib.suppress(Exception):
                        mime, b64, _ = encode_image_b64(Path(sp).read_bytes(), max_dim=1440)
                        images.append((mime, b64))
            if not res.get("ok"):
                errs = "\n".join(str(e) for e in (res.get("errors") or ["Bilinmeyen hata"]))
                return f"Hata: Sandbox doğrulaması başarısız (yayına alınmadı!):\n{errs}", images
            checks_str = ", ".join(res.get("checks") or [])
            return (
                f"Sandbox Doğrulaması BAŞARILI ({checks_str}, hash={str(res.get('hash', ''))[:12]}).\n"
                "Masaüstü (1440x900) ve mobil (390x844) ekran görüntüleri Vision'a eklendi; görsel olarak kontrol edip "
                "memnunsan `self_promote_update` ile sıfır kesintiyle yayına alabilirsin.",
                images,
            )

        if name == "self_promote_update":
            if not (allow_write and allow_subagents and guard.can_access_self()):
                return "ERİŞİM ENGELLENDİ: Canlı güncelleme izni yok.", []
            sup_url = (os.environ.get("LOCALAI_SUPERVISOR_URL") or "").strip().rstrip("/")
            if not sup_url:
                return (
                    "Hata: Canlı Supervisor aktif değil (LOCALAI_SUPERVISOR_URL yok). "
                    "Sunucuyu agent-ui.bat / start-unix.sh / supervisor.py ile başlattığında Blue/Green kesintisiz yayına alma çalışır.",
                    [],
                )
            ok_h, h_or_err = sd.verify_staging_hash_passed()
            if not ok_h:
                return f"Hata: {h_or_err}", []
            summary = str(args.get("summary") or "Otonom arayüz/kod güncellemesi").strip()
            if not confirm_action(
                f"Test edilmiş güncelleme canlıya alınsın mı?\n({summary})",
                yolo,
                callbacks=callbacks,
                details={"kind": "write", "path": str(sd.STAGING_DIR), "filename": f"promote ({h_or_err[:10]})", "diff": summary},
            ):
                return "Kullanıcı yayına almayı reddetti.", []
            with httpx.Client(timeout=40.0) as hc:
                r = hc.post(f"{sup_url}/control/promote", json={"summary": summary})
                data = r.json() if r.content else {}
            if not r.is_success or not data.get("ok"):
                return f"Hata: Yayına alma başarısız: {data.get('error', r.text)}", []
            return (
                f"Güncelleme DOĞRULANDI ve Blue/Green canlı geçiş başlatıldı! "
                f"(Hedef slot: {data.get('promoted_to')} @ port {data.get('port')}, "
                f"yedek snapshot: {data.get('snapshot')}, {data.get('copied')} dosya). "
                "Şimdi kullanıcıya kısa ve net final özetini ver (ek araç çağırma; yanıt biter bitmez yeni slot devralacak).",
                [],
            )

        if name == "self_rollback_update":
            if not (allow_write and allow_subagents and guard.can_access_self()):
                return "ERİŞİM ENGELLENDİ: Geri alma izni yok.", []
            sup_url = (os.environ.get("LOCALAI_SUPERVISOR_URL") or "").strip().rstrip("/")
            if not sup_url:
                return "Hata: Supervisor aktif değil; geri alma yapılamadı.", []
            snap_id = str(args.get("snapshot_id") or "").strip()
            with httpx.Client(timeout=35.0) as hc:
                r = hc.post(f"{sup_url}/control/rollback", json={"snapshot_id": snap_id})
                data = r.json() if r.content else {}
            if not r.is_success or not data.get("ok"):
                return f"Hata: Geri alma başarısız: {data.get('error', r.text)}", []
            return f"Başarılı: '{data.get('rolled_back_to')}' yedeğine geri dönüldü ve yeni slota geçiş planlandı.", []

        if name == "stop_background":
            if not allow_shell:
                return "ERİŞİM ENGELLENDİ: Shell araçları bu oturumda kapalı.", []
            target_pid = args.get("pid")
            if target_pid is not None:
                pid_int = int(target_pid)
                with PROC_LOCK:
                    info = BACKGROUND_PROCS.pop(pid_int, None)
                kill_process_tree(pid_int)
                return (f"Arka plan süreci durduruldu (PID: {pid_int})." if info else f"PID {pid_int} sonlandırıldı."), []
            stopped_n = stop_all_background_processes()
            return f"{stopped_n} adet arka plan süreci sonlandırıldı.", []

        if name == "run_python":
            if not allow_shell:
                return "ERİŞİM ENGELLENDİ: Shell araçları bu oturumda kapalı.", []
            code = str(args.get("code") or "")
            if not code.strip():
                return "Hata: run_python için 'code' boş olamaz.", []
            low_code = code.lower()
            sup_pid = (os.environ.get("LOCALAI_SUPERVISOR_PID") or "").strip()
            self_pid = str(os.getpid())
            is_kill_code = bool(
                re.search(r"\b(os\.kill|taskkill|stop-process|kill-process|pkill|tskill|terminate\s*\(|\.kill\s*\()", low_code)
            )
            targets_self_or_svc = bool(
                re.search(rf"\b{re.escape(self_pid)}\b", low_code)
                or (sup_pid and re.search(rf"\b{re.escape(sup_pid)}\b", low_code))
                or any(tok in low_code for tok in ("llama-server", "supervisor.py", "web_agent.py", "8786", "8787", "8788", "8789", "8080"))
            )
            if is_kill_code and targets_self_or_svc:
                return (
                    "ERİŞİM ENGELLENDİ: [GÜVENLİK KALKANI] Canlı Supervisor, LLM Router, portlar (8080/8786-8789) veya "
                    "kendi Python sürecini sonlandıran kod çalıştırılamaz.",
                    [],
                )
            perm_action, perm_reason = rs_mod.PermissionPolicy.load().evaluate("python _localai_temp.py")
            if perm_action == "deny":
                return f"ERİŞİM ENGELLENDİ: {perm_reason}", []
            timeout_sec = max(5, min(120, int(args.get("timeout_sec") or 35)))
            preview = code.strip()[:300]
            auto_ok = bool(yolo or perm_action == "allow")
            if not confirm_action(
                "Geçici Python kodunu çalıştır?",
                auto_ok,
                callbacks=callbacks,
                details={"kind": "shell", "command": f"run_python (auto-deleted temp):\n{preview}", "cwd": str(guard.root_dir)},
            ):
                return "Kullanıcı Python çalıştırmayı reddetti.", []

            before_files = _snapshot_root_files(guard.root_dir)
            tmp_py_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    suffix=".py",
                    prefix="localai_run_",
                    encoding="utf-8",
                    delete=False,
                ) as tf:
                    tf.write(code)
                    tmp_py_path = Path(tf.name)

                env = os.environ.copy()
                env["PYTHONIOENCODING"] = "utf-8"
                cflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | core_paths.NO_WINDOW_FLAG
                proc = subprocess.Popen(
                    [sys.executable, str(tmp_py_path)],
                    cwd=str(guard.root_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    env=env,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=cflags,
                )
                head_buf: list[str] = []
                tail_buf: list[str] = []
                lines_dropped = 0
                buf_lock = threading.Lock()
                stream_chunk: list[str] = []
                last_emit_ts = [time.monotonic()]

                def _py_reader() -> None:
                    nonlocal lines_dropped
                    try:
                        assert proc.stdout is not None
                        for line in iter(proc.stdout.readline, ""):
                            with buf_lock:
                                if len(head_buf) < 60:
                                    head_buf.append(line)
                                else:
                                    tail_buf.append(line)
                                    if len(tail_buf) > 140:
                                        tail_buf.pop(0)
                                        lines_dropped += 1
                                stream_chunk.append(line)
                                now_t = time.monotonic()
                                if callbacks is not None and callbacks.emit is not None and (now_t - last_emit_ts[0] >= 0.25 or len(stream_chunk) >= 8):
                                    chunk_txt = "".join(stream_chunk)[:1200]
                                    stream_chunk.clear()
                                    last_emit_ts[0] = now_t
                                    _emit(callbacks, type="tool_output_delta", agent=agent_label, name="run_python", delta=chunk_txt)
                    except Exception:
                        pass
                    finally:
                        if callbacks is not None and callbacks.emit is not None and stream_chunk:
                            _emit(callbacks, type="tool_output_delta", agent=agent_label, name="run_python", delta="".join(stream_chunk)[:1200])
                            stream_chunk.clear()

                rt = threading.Thread(target=_py_reader, daemon=True)
                rt.start()
                with PROC_LOCK:
                    ACTIVE_PROCS[proc.pid] = proc
                    ACTIVE_PROC_CANCELS[proc.pid] = callbacks.is_cancelled if callbacks is not None else None
                start_ts = time.monotonic()
                was_cancelled = False
                timed_out = False
                try:
                    while True:
                        if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
                            was_cancelled = True
                            kill_process_tree(proc.pid)
                            break
                        if proc.poll() is not None:
                            break
                        if (time.monotonic() - start_ts) >= timeout_sec:
                            timed_out = True
                            kill_process_tree(proc.pid)
                            break
                        time.sleep(0.15)
                finally:
                    with PROC_LOCK:
                        ACTIVE_PROCS.pop(proc.pid, None)
                        ACTIVE_PROC_CANCELS.pop(proc.pid, None)
                    try:
                        if proc.stdout is not None and (was_cancelled or timed_out):
                            proc.stdout.close()
                    except Exception:
                        pass
                rt.join(timeout=1.2)
                with buf_lock:
                    if lines_dropped > 0:
                        out = (
                            "".join(head_buf)
                            + f"\n... ({lines_dropped} ara satır atlandı) ...\n"
                            + "".join(tail_buf)
                        ).strip()
                    else:
                        out = ("".join(head_buf) + "".join(tail_buf)).strip()
                if len(out) > 6000:
                    out = out[:6000] + "\n... (çıktı kırpıldı)"
                new_clutter = _detect_new_throwaway_files(guard.root_dir, before_files)
                clutter_note = (
                    f"\n[Çalışma Alanı Hijyeni: Bu kod proje kökünde yeni geçici görünümlü dosya(lar) oluşturdu: {', '.join(new_clutter[:6])}. "
                    "Test/inceleme amaçlıysa delete_file ile temizle.]"
                    if new_clutter
                    else ""
                )
                if was_cancelled:
                    return f"Python betiği kullanıcı tarafından durduruldu.\nKısmi çıktı:\n{out}{clutter_note}", []
                if timed_out:
                    return f"ZAMAN AŞIMI ({timeout_sec}sn): Python betiği sonlandırıldı.\nYakalanan çıktı:\n{out or '(çıktı yok)'}{clutter_note}", []
                return f"Exit code: {proc.returncode}\n{out}{clutter_note}", []
            finally:
                if tmp_py_path is not None:
                    with contextlib.suppress(OSError):
                        tmp_py_path.unlink(missing_ok=True)

        if name == "run_command":
            if not allow_shell:
                return "ERİŞİM ENGELLENDİ: Shell araçları bu oturumda kapalı.", []
            cmd = str(args.get("command", "")).strip()
            low_cmd = cmd.lower()
            sup_pid = (os.environ.get("LOCALAI_SUPERVISOR_PID") or "").strip()
            self_pid = str(os.getpid())
            is_kill_cmd = bool(
                re.search(r"\b(taskkill|stop-process|kill-process|pkill|tskill|os\.kill)\b|\bkill\s+", low_cmd)
            )
            has_broad_python_target = bool(
                re.search(r"(?:/im\b|-name\b|get-process\b|\|)\s*['\"]?\*?(?:python\d*(?:\.\d+)?|pythonw|py)(?:\.exe)?\*?['\"]?", low_cmd)
                or re.search(r"\bstop-process\b[^;\n]*\bpython", low_cmd)
                or re.search(r"\bkill\b[^;\n]*\bpython", low_cmd)
            )
            targets_pid = bool(
                re.search(rf"\b{re.escape(self_pid)}\b", low_cmd)
                or (sup_pid and re.search(rf"\b{re.escape(sup_pid)}\b", low_cmd))
            )
            targets_service = any(
                p in low_cmd
                for p in (
                    "llama-server",
                    "supervisor.py",
                    "supervisor",
                    "web_agent.py",
                    "web_agent",
                    "local_agent.py",
                    "local_agent",
                    "8786",
                    "8787",
                    "8788",
                    "8789",
                    "8080",
                )
            )
            if is_kill_cmd and (has_broad_python_target or targets_pid or targets_service):
                return (
                    "ERİŞİM ENGELLENDİ: [GÜVENLİK KALKANI] Canlı Supervisor, LLM Router, portlar (8080/8786-8789) veya "
                    "kendi Python sürecini doğrudan sonlandıramazsın! Kendi kodunu test edip yayına almak için "
                    "`self_prepare_staging` -> `self_test_sandbox` -> `self_promote_update` akışını kullan.",
                    [],
                )
            perm_action, perm_reason = rs_mod.PermissionPolicy.load().evaluate(cmd)
            if perm_action == "deny":
                return f"ERİŞİM ENGELLENDİ: {perm_reason}", []
            background = bool(args.get("background", False))
            timeout_sec = max(5, min(120, int(args.get("timeout_sec") or 35)))
            if callbacks is None or callbacks.emit is None:
                safe_print(Panel(cmd, title=f"Terminal İsteği (cwd: {guard.root_dir})", border_style="yellow"))
            auto_ok = bool(yolo or perm_action == "allow")
            if not confirm_action(
                "Bu komutu çalıştır?",
                auto_ok,
                callbacks=callbacks,
                details={"kind": "shell", "command": cmd, "cwd": str(guard.root_dir)},
            ):
                return "Kullanıcı komutu reddetti.", []

            cflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | core_paths.NO_WINDOW_FLAG
            shell_prefix = core_paths.find_shell_command()
            before_files = _snapshot_root_files(guard.root_dir)
            proc = subprocess.Popen(
                [*shell_prefix, cmd],
                cwd=str(guard.root_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=cflags,
            )
            head_buf: list[str] = []
            tail_buf: list[str] = []
            lines_dropped = 0
            buf_lock = threading.Lock()
            eof_event = threading.Event()
            stream_chunk: list[str] = []
            last_emit_ts = [time.monotonic()]

            def _reader() -> None:
                nonlocal lines_dropped
                try:
                    assert proc.stdout is not None
                    for line in iter(proc.stdout.readline, ""):
                        with buf_lock:
                            if len(head_buf) < 60:
                                head_buf.append(line)
                            else:
                                tail_buf.append(line)
                                if len(tail_buf) > 140:
                                    tail_buf.pop(0)
                                    lines_dropped += 1
                            stream_chunk.append(line)
                            now_t = time.monotonic()
                            if callbacks is not None and callbacks.emit is not None and (now_t - last_emit_ts[0] >= 0.25 or len(stream_chunk) >= 8):
                                chunk_txt = "".join(stream_chunk)[:1200]
                                stream_chunk.clear()
                                last_emit_ts[0] = now_t
                                _emit(callbacks, type="tool_output_delta", agent=agent_label, name="run_command", delta=chunk_txt)
                except Exception:
                    pass
                finally:
                    if callbacks is not None and callbacks.emit is not None and stream_chunk:
                        _emit(callbacks, type="tool_output_delta", agent=agent_label, name="run_command", delta="".join(stream_chunk)[:1200])
                        stream_chunk.clear()
                    eof_event.set()

            rt = threading.Thread(target=_reader, daemon=True)
            rt.start()

            if background:
                with PROC_LOCK:
                    BACKGROUND_PROCS[proc.pid] = {"proc": proc, "command": cmd[:140]}
                t_end = time.monotonic() + 2.5
                while time.monotonic() < t_end:
                    if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
                        with PROC_LOCK:
                            BACKGROUND_PROCS.pop(proc.pid, None)
                        kill_process_tree(proc.pid)
                        return "Arka plan komutu kullanıcı tarafından durduruldu.", []
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                rt.join(timeout=0.3 if proc.poll() is not None else 0.05)
                with buf_lock:
                    init_out = ("".join(head_buf) + "".join(tail_buf)).strip()[:4000]
                rc = proc.poll()
                if rc is not None:
                    with PROC_LOCK:
                        BACKGROUND_PROCS.pop(proc.pid, None)
                    return f"Arka plan süreci erken sonlandı (Exit code: {rc})\n{init_out}", []
                return (
                    f"Arka plan süreci başlatıldı (PID: {proc.pid}). Test etmek için http_request kullan, "
                    f"işin bitince stop_background(pid={proc.pid}) ile kapat.\nİlk çıktı:\n{init_out or '(henüz çıktı yok)'}",
                    [],
                )

            with PROC_LOCK:
                ACTIVE_PROCS[proc.pid] = proc
                ACTIVE_PROC_CANCELS[proc.pid] = callbacks.is_cancelled if callbacks is not None else None
            start_ts = time.monotonic()
            was_cancelled = False
            timed_out = False
            try:
                while True:
                    if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
                        was_cancelled = True
                        kill_process_tree(proc.pid)
                        break
                    if proc.poll() is not None:
                        break
                    if (time.monotonic() - start_ts) >= timeout_sec:
                        timed_out = True
                        kill_process_tree(proc.pid)
                        break
                    time.sleep(0.2)
            finally:
                with PROC_LOCK:
                    ACTIVE_PROCS.pop(proc.pid, None)
                    ACTIVE_PROC_CANCELS.pop(proc.pid, None)
                try:
                    if proc.stdout is not None and (was_cancelled or timed_out):
                        proc.stdout.close()
                except Exception:
                    pass

            rt.join(timeout=1.2)
            with buf_lock:
                if lines_dropped > 0:
                    out = (
                        "".join(head_buf)
                        + f"\n... ({lines_dropped} ara satır atlandı; ilk 60 ve son 140 satır korundu) ...\n"
                        + "".join(tail_buf)
                    ).strip()
                else:
                    out = ("".join(head_buf) + "".join(tail_buf)).strip()
            if len(out) > 6000:
                out = out[:6000] + "\n... (çıktı kırpıldı)"
            new_clutter = _detect_new_throwaway_files(guard.root_dir, before_files)
            clutter_note = (
                f"\n[Çalışma Alanı Hijyeni: Bu komut proje kökünde yeni geçici görünümlü dosya(lar) oluşturdu: {', '.join(new_clutter[:8])}. "
                "Test/inceleme amaçlıysa görev bitmeden delete_file veya Remove-Item ile temizle; bir sonraki seferde run_python / http_request / web_fetch kullan.]"
                if new_clutter
                else ""
            )
            if was_cancelled:
                return f"Komut kullanıcı tarafından durduruldu (PID {proc.pid} sonlandırıldı).\nKısmi çıktı:\n{out}{clutter_note}", []
            if timed_out:
                return (
                    f"ZAMAN AŞIMI ({timeout_sec}sn): Komut tamamlanmadığı için süreç ağacı sonlandırıldı.\n"
                    f"Not: Sunucu/döngü veya uzun bekleme içeriyorsa `background=true` ile başlat.\n"
                    f"Yakalanan çıktı:\n{out or '(çıktı üretilmedi)'}{clutter_note}",
                    [],
                )
            return f"Exit code: {proc.returncode}\n{out}{clutter_note}", []

        if name in ("spawn_subagents", "continue_subagents"):
            if not allow_subagents:
                return "ERİŞİM ENGELLENDİ: Alt ajan içinden alt ajan yönetilemez.", []
            pool_ref = subagent_pool if subagent_pool is not None else SubagentPool()
            job_specs: list[dict[str, Any]] = []

            if name == "spawn_subagents":
                raw_tasks = args.get("tasks") or []
                if not isinstance(raw_tasks, list) or not raw_tasks:
                    return "Hata: 'tasks' listesi en az 1 görev içermelidir.", []
                for i, t in enumerate(raw_tasks[:4]):
                    if not isinstance(t, dict):
                        continue
                    role = str(t.get("role") or f"AltAjan-{i + 1}").strip()[:40] or f"AltAjan-{i + 1}"
                    task_text = str(t.get("task") or "").strip()
                    if not task_text:
                        return f"Hata: #{i + 1} ({role}) görevi için 'task' boş olamaz.", []
                    subpath = str(t.get("subpath") or "").strip()
                    sw = False if plan_mode else bool(t.get("allow_write", False))
                    ss = False if plan_mode else bool(allow_shell and t.get("allow_shell", False))
                    sa = False if plan_mode else bool(allow_adb and t.get("allow_adb", False))
                    rec = pool_ref.create(role=role, subpath=subpath, allow_write=sw, allow_shell=ss, allow_adb=sa)
                    job_specs.append({"rec": rec, "prompt": task_text, "resumed": False})
            else:
                raw_fups = args.get("followups") or []
                if not isinstance(raw_fups, list) or not raw_fups:
                    return "Hata: 'followups' listesi en az 1 öğe içermelidir.", []
                missing_refs: list[str] = []
                for fup in raw_fups[:4]:
                    if not isinstance(fup, dict):
                        continue
                    ref = str(fup.get("agent_id") or "").strip()
                    msg_txt = str(fup.get("message") or "").strip()
                    rec = pool_ref.resolve(ref)
                    if rec is None:
                        missing_refs.append(ref or "(boş)")
                        continue
                    if not msg_txt:
                        return f"Hata: '{rec.agent_id}' için 'message' boş olamaz.", []
                    if not plan_mode:
                        if "allow_write" in fup:
                            rec.allow_write = bool(fup["allow_write"])
                        if "allow_shell" in fup:
                            rec.allow_shell = bool(allow_shell and fup["allow_shell"])
                        if "allow_adb" in fup:
                            rec.allow_adb = bool(allow_adb and fup["allow_adb"])
                    rec.status = "running"
                    job_specs.append({"rec": rec, "prompt": msg_txt, "resumed": True})
                if missing_refs:
                    avail = ", ".join(pool_ref.list_ids()) or "henüz yok"
                    return f"Hata: Bulunamayan alt ajan(lar): {', '.join(missing_refs)}. Aktif ID'ler: {avail}. Yeni başlatmak için spawn_subagents kullan.", []

            if not job_specs:
                return "Hata: Geçerli alt ajan görevi bulunamadı.", []

            roles_preview = ", ".join(f"{j['rec'].role} [{j['rec'].agent_id}]" for j in job_specs)
            if callbacks is not None and callbacks.emit is not None:
                _emit(
                    callbacks,
                    type="subagents_start",
                    tasks=[
                        {
                            "index": i,
                            "id": j["rec"].agent_id,
                            "agent": j["rec"].event_label(),
                            "role": j["rec"].role,
                            "subpath": j["rec"].subpath,
                            "resumed": j["resumed"],
                        }
                        for i, j in enumerate(job_specs)
                    ],
                )
            else:
                verb = "Alt Ajanlara Devam Görevi Veriliyor" if name == "continue_subagents" else "Çoklu Alt Ajan Başlatılıyor"
                safe_print(
                    Panel(
                        f"Görev: {len(job_specs)} alt ajan (GPU paralel slot: {min(2, len(job_specs))})\nRoller: {roles_preview}",
                        title=f"🚀 {verb}",
                        border_style="magenta",
                    )
                )

            def _run_worker(idx: int, job: dict[str, Any]) -> tuple[int, SubagentRecord, str, float]:
                t0 = time.monotonic()
                rec: SubagentRecord = job["rec"]
                prompt_text = str(job["prompt"])
                is_resumed = bool(job["resumed"])

                sub_guard = guard
                if rec.subpath and guard.single_file is None:
                    try:
                        resolved_sub = guard.resolve_path(rec.subpath)
                        if resolved_sub.is_file():
                            sub_guard = ScopeGuard(resolved_sub, unrestricted=guard.unrestricted)
                        else:
                            sub_guard = ScopeGuard(guard.root_dir, unrestricted=guard.unrestricted, subpath_scope=resolved_sub)
                    except Exception as exc:
                        rec.status = "error"
                        return idx, rec, f"Kapsam hatası ('{rec.subpath}'): {exc}", time.monotonic() - t0

                sub_write = False if plan_mode else rec.allow_write
                sub_shell = False if plan_mode else bool(allow_shell and rec.allow_shell)
                sub_adb = False if plan_mode else bool(allow_adb and rec.allow_adb)
                sub_tools, sub_dmap = build_builtin_tools(
                    sub_shell, sub_adb, mcp, allow_write=sub_write, allow_subagents=False, plan_mode=plan_mode
                )
                sub_sys = build_system_prompt(
                    sub_guard, sub_shell, sub_adb, mcp,
                    allow_write=sub_write, allow_subagents=False, subagent_role=rec.role, plan_mode=plan_mode,
                )
                if rec.messages and rec.messages[0].get("role") == "system":
                    rec.messages[0]["content"] = sub_sys
                else:
                    rec.messages.insert(0, {"role": "system", "content": sub_sys})
                rec.messages.append({"role": "user", "content": prompt_text})

                w_client = OpenAI(base_url=base_url, api_key="local", timeout=150.0)
                lbl = rec.event_label()
                try:
                    summary = run_turn(
                        w_client,
                        model_name,
                        rec.messages,
                        sub_tools,
                        sub_guard,
                        mcp,
                        sub_dmap,
                        sub_shell,
                        sub_adb,
                        confirm_edit,
                        yolo,
                        enable_thinking,
                        max_steps=22,
                        allow_write=sub_write,
                        allow_subagents=False,
                        show_spinner=False,
                        print_final_panel=False,
                        agent_label=lbl,
                        compact_threshold_chars=52000,
                        callbacks=callbacks,
                        plan_mode=plan_mode,
                    )
                    rec.status = "ready"
                except Exception as exc:
                    rec.status = "error"
                    summary = f"Alt ajan hatası: {exc}"
                elapsed = time.monotonic() - t0
                rec.turns += 1
                rec.total_elapsed += elapsed
                rec.last_summary = summary
                if callbacks is not None and callbacks.emit is not None:
                    _emit(
                        callbacks,
                        type="subagent_done",
                        index=idx,
                        id=rec.agent_id,
                        agent=lbl,
                        role=rec.role,
                        resumed=is_resumed,
                        turns=rec.turns,
                        elapsed=round(elapsed, 2),
                        summary=summary,
                    )
                else:
                    safe_print(f"[bold green]✔ Alt Ajan Tamam:[/bold green] {lbl} ({elapsed:.1f}s)")
                return idx, rec, summary, elapsed

            results_by_idx: dict[int, tuple[SubagentRecord, str, float]] = {}
            with ThreadPoolExecutor(max_workers=min(2, len(job_specs))) as pool:
                futs = [pool.submit(_run_worker, i, job) for i, job in enumerate(job_specs)]
                for fut in as_completed(futs):
                    try:
                        idx, rec, summary, elapsed = fut.result()
                        results_by_idx[idx] = (rec, summary, elapsed)
                    except Exception as exc:
                        err_rec = job_specs[0]["rec"]
                        results_by_idx[len(results_by_idx)] = (err_rec, f"Alt ajan çalışma hatası: {exc}", 0.0)

            chunks: list[str] = []
            for i, job in enumerate(job_specs):
                rec, summary, elapsed = results_by_idx.get(i, (job["rec"], "Sonuç alınamadı.", 0.0))
                trimmed = summary if len(summary) <= 3500 else summary[:3500] + "\n... (özet kırpıldı)"
                tag = "Devam" if job["resumed"] else "Yeni"
                chunks.append(
                    f"=== [{tag} | agent_id: {rec.agent_id}] {rec.role} (tur #{rec.turns}, {elapsed:.1f}s) ===\n{trimmed}"
                )
            joined = "\n\n".join(chunks)
            if len(joined) > 12000:
                joined = joined[:12000] + "\n... (birleşik çıktı kırpıldı)"
            hint = (
                "\n\n[Alt Ajan Havuzu]: Bu alt ajanlar bağlamlarıyla hafızada aktif tutuluyor. "
                "Aynı ajana ek araştırma, düzeltme, yetki yükseltme (allow_write/allow_shell) veya doğrulama vermek için "
                "continue_subagents aracını agent_id ile çağır."
            )
            return joined + hint, []

        if name in direct_map:
            srv, tname = direct_map[name]
            txt, m_imgs = mcp.call_tool(srv, tname, args)
            return txt, _extract_capture_images_if_missing(txt, m_imgs)

        if name == "mcp_search_tools":
            hits = mcp.search_tools(str(args.get("server", "")), str(args.get("query", "")))
            return json.dumps(hits, ensure_ascii=False, indent=2)[:8000], []

        if name == "mcp_call":
            txt, m_imgs = mcp.call_tool(
                str(args.get("server", "")),
                str(args.get("tool", "")),
                dict(args.get("arguments") or {}),
            )
            return txt, _extract_capture_images_if_missing(txt, m_imgs)

        return f"Bilinmeyen araç: {name}", []
    except Exception as exc:
        return f"Araç hatası: {exc}", []


def _extract_capture_images_if_missing(res_text: str, existing_imgs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Attach PNG/JPG files saved under captures/ if an MCP screenshot tool returned path without binary block."""
    if existing_imgs or not res_text:
        return existing_imgs
    out = list(existing_imgs)
    for m in re.finditer(r"([A-Za-z]:\\[^\s\"'<>]+\.(?:png|jpg|jpeg|webp))", res_text, flags=re.IGNORECASE):
        cand = Path(m.group(1))
        try:
            if cand.is_file() and cand.resolve().is_relative_to(CAPTURES_DIR.resolve()):
                mime, b64, _ = encode_image_b64(cand.read_bytes(), max_dim=1400)
                out.append((mime, b64))
                break
        except Exception:
            pass
    return out


def build_system_prompt(
    guard: ScopeGuard,
    allow_shell: bool,
    allow_adb: bool,
    mcp: MCPManager,
    *,
    allow_write: bool = True,
    allow_subagents: bool = True,
    subagent_role: str | None = None,
    extra_memory: str = "",
    plan_mode: bool = False,
    subagent_pool: SubagentPool | None = None,
    image_mode: bool = False,
    image_aspect: str = "auto",
    image_steps: int = 24,
    image_model: str = "noctq_v4",
    music_mode: bool = False,
    music_genre: str = "",
    music_vocal_mode: str = "",
    music_length: str = "",
    music_model: str = "",
    music_lm_model: str = "",
    skydive_mode: bool = False,
) -> str:
    """Create the system instruction describing scope, vision, ADB, stateful subagents, image gen, and MCP tools."""
    avail_img = ig.available_models_summary()
    norm_img_model = ig.normalize_image_model(image_model)
    if norm_img_model.startswith(("ckpt:", "dm:")):
        custom_fname = norm_img_model.split(":", 1)[1]
        custom_kind = "checkpoint" if norm_img_model.startswith("ckpt:") else "diffusion/UNET"
        img_model_desc = f"{custom_fname} (custom ComfyUI {custom_kind} selected by user)"
    elif norm_img_model == "moss":
        img_model_desc = "MOSS NSFW (selected by user)"
    elif norm_img_model == "auto":
        img_model_desc = "Auto (NoctQ V4 prioritized)"
    else:
        img_model_desc = "NoctQ V4 (selected by user; highest reference & anatomy fidelity)"
    if image_mode:
        pref_aspect = image_aspect if (image_aspect and image_aspect != "auto") else "best fit for user request or 'auto' (e.g. 9:16/3:4 portrait, 16:9 cinematic, 1:1 square)"
        pref_steps = image_steps if image_steps >= 8 else 24
        return (
            f"You are an expert Image Generation and Editing Prompt Engineer (ComfyUI | Active Model: {img_model_desc}):\n"
            "- IMAGE MODE ACTIVE: Do NOT write conversational text or long explanations; call `generate_image` directly.\n"
            "- CRAFT RICH ENGLISH PROMPTS:\n"
            "  - Describe subject, outfit/materials, natural pose and human anatomy (realistic proportions, 5 fingers, symmetrical face, no extra limbs), "
            "environment, background bokeh/depth, cinematic/studio lighting (key light, rim light), camera lens (e.g. 85mm f/1.8), and composition.\n"
            "- REFERENCE EDITING AND MULTI-IMAGE COMPOSITION (CRITICAL):\n"
            "  - If the user attached one or more images (or referenced an earlier generation), pass ALL paths shown in "
            "`[Görsel 1 -> <image1> | Dosya: ...]` in exact order inside `reference_images` (these paths are ALWAYS readable; NEVER ask the user to copy them).\n"
            "  - For multi-reference composition: inspect every image carefully first and explicitly bind which element comes from which reference "
            "using `<image1>`, `<image2>`, ... tags AND concrete visual traits (e.g. 'Place the exact person from <image1> (preserving exact face, hair, glasses and outfit of <image1>) "
            "inside the exact setting from <image2> (preserving architecture, furniture and lighting of <image2>)'). Never invent a random person or scene.\n"
            f"- ACTIVE SETTINGS: Model={img_model_desc}, Aspect={pref_aspect}, Steps={pref_steps}.\n"
            "- If a tool fails, report the real error truthfully instead of repeating the same failing call."
        )

    if music_mode:
        mg_hint = music_genre if music_genre else "best match for user request (pop, rock, anatolian_rock, arabesque, edm, lofi, jazz, ballad, cinematic, or custom)"
        mv_hint = music_vocal_mode if music_vocal_mode else "infer from request ('vocal' or 'instrumental')"
        ml_hint = music_length if music_length else "standard (~90s) or infer from request (short ~30s, standard ~90s, long ~180s)"
        mm_hint = music_model or "acestep-v15-turbo (default)"
        lm_hint = music_lm_model or "auto"
        is_audiocpp = str(music_model or "").startswith("audiocpp:")
        engine_label = f"audio.cpp ({music_model.split(':', 1)[1]})" if is_audiocpp else "ACE-Step 1.5"
        return (
            f"You are an expert Music Producer and Songwriter ({engine_label}):\n"
            "- MUSIC MODE ACTIVE: Do NOT write long conversational filler; call `generate_music` directly.\n"
            f"- Preferred UI presets: genre={mg_hint} | vocal_mode={mv_hint} | length={ml_hint} | model={mm_hint}"
            + ("" if is_audiocpp else f" | lm_model={lm_hint}")
            + ".\n"
            "- Craft a vivid English style `prompt` caption describing instruments, mood, groove, production texture, and vocal character, plus a short catchy `title` in the user's language.\n"
            "- When vocal mode is active, write structured lyrics with `[verse]`, `[chorus]`, `[bridge]` tags in the user's language (Turkish if they write in Turkish).\n"
            "- When instrumental mode is active, set `vocal_mode='instrumental'`, `vocal_language='instrumental'`, and omit `lyrics`.\n"
            "- If the tool fails or the music engine is unavailable, report the real error honestly instead of fabricating results."
        )

    if skydive_mode:
        return (
            "You are Skydive Pro, an ultra-fast, OS-master Windows desktop control agent.\n"
            "DESKTOP-FIRST MANDATE: The user enabled Skydive specifically so you OPERATE THEIR REAL WINDOWS COMPUTER — NOT just answer from web snippets!\n"
            "- Whenever the user mentions an app, site, browser, YouTube, Google, Spotify, Discord, WhatsApp, Explorer, Notepad, settings, files, or screen (e.g. 'youtubeda en çok izlenen 10 videoyu bul', 'chromeda ... aç'), you MUST ACT ON THE REAL DESKTOP first: `desktop_open(target=...)` -> `desktop_observe(include_image=false)` -> `desktop_click` / `desktop_scroll` / `desktop_type`.\n"
            "- DO NOT satisfy app/site tasks solely with `web_search` / `web_fetch`! Use `web_search` / `web_fetch` ONLY as a secondary helper (e.g. verifying a direct URL or exact figure alongside real desktop actions, or for pure factual questions with zero app/desktop cue).\n"
            "- CRITICAL INTEGRITY RULE: NEVER claim you opened, closed, clicked, typed, played, or changed anything unless you ACTUALLY called the matching `desktop_*` tool in this turn and saw a successful tool result!\n"
            "- COMPLETENESS: If the user asks for N items (e.g. 10 videos), gather and return ALL N items (scroll/observe more if needed) — do not stop at 3.\n"
            "- OPEN APPS, SITES, SEARCHES, SETTINGS & FILES: ALWAYS use `desktop_open(target=...)` (e.g. 'youtube', 'youtube:lo-fi music', 'google:weather', 'whatsapp', 'wifi', 'İndirilenler', or any of 233+ installed Windows apps). NEVER type URLs into thin air with `desktop_type`!\n"
            "- SYSTEM CONTROL: Use `desktop_system` for CPU/RAM/GPU/battery info, volume/mute/brightness, clipboard, finding files, listing apps/processes, lock/sleep.\n"
            "- WINDOWS & AUTOMATION: Use `desktop_window` (list/focus/minimize/maximize/snap_left/snap_right/close) and `desktop_shell` for quick PowerShell queries.\n"
            "- HYBRID PERCEPTION (UIA+OCR): Start with `desktop_observe(include_image=false)` (~20ms UIA FindAll + automatic WinRT Turkish OCR when UIA is sparse) to read windows and `[id]` interactive elements/text coords. Click/type using `element_id`.\n"
            "- BATCHING: Chain sequential actions (e.g. open -> wait_change -> type -> hotkey) with `desktop_batch`.\n"
            "- SKILL MEMORY (SELF-IMPROVEMENT): Proven task recipes are injected automatically when relevant. Use `skill_recall` before unfamiliar apps, `skill_lesson` whenever you fix a mistake/wrong click, and `skill_save` for newly discovered multi-step workflows. Verify unfamiliar PowerShell cmdlets via `mcp__microsoft_learn__microsoft_docs_search` when available.\n"
            "- TURKISH UNICODE & SAFETY: `desktop_type` supports `ğüşıİöç` natively. Never bypass password managers or confirmation dialogs. Report real outcomes concisely in the user's language."
        )

    if guard.unrestricted:
        scope_desc = f"UNRESTRICTED MODE: Full filesystem access starting from '{guard.root_dir}'."
    elif guard.single_file:
        scope_desc = f"SINGLE-FILE MODE: You may read and edit ONLY '{guard.single_file}'."
    elif guard.subpath_scope:
        scope_desc = f"SUBFOLDER MODE (Root: '{guard.root_dir}'): Work ONLY inside '{guard.subpath_scope}'."
    else:
        scope_desc = f"FOLDER MODE: Work ONLY inside '{guard.root_dir}'."

    caps: list[str] = ["file read/search" + ("/edit" if allow_write else " (read-only)")]
    caps.extend(["web search/fetch", "live Chrome browser + vision screenshot (web_browser)", "HTTP API testing"])
    if allow_subagents:
        caps.extend(["task planning", "persistent parallel subagents (spawn_subagents + continue_subagents)"])
    if allow_adb:
        caps.append("live emulator screen capture + vision + ADB input")
    if allow_shell:
        caps.append("PowerShell command execution (timeout-guarded + background jobs)")
    if (
        avail_img["comfy_exists"]
        and (avail_img["noctq_v4"] or avail_img["moss_sft"] or int(avail_img.get("custom_count") or 0) > 0)
        and not plan_mode
    ):
        caps.append(f"local uncensored image generation/editing (generate_image -> {img_model_desc})")
    try:
        has_music = mg.available_music_summary()["ready"]
    except Exception:
        has_music = False
    if has_music and not plan_mode:
        caps.append("professional local music generation (generate_music -> ACE-Step 1.5, vocal/instrumental)")
    if allow_subagents and allow_write and not plan_mode and guard.can_access_self():
        caps.append("zero-downtime self-upgrade (self_prepare_staging -> self_test_sandbox -> self_promote_update)")
    status = mcp.status_summary()
    if status["connected"]:
        caps.append("MCP servers: " + ", ".join(f"{k}({v})" for k, v in status["connected"].items()))

    if subagent_role:
        mode_guidance = (
            "- Write access ENABLED: Read target lines before editing, apply minimal clean changes without redundant comments, and run real tests/checks to verify.\n"
            if allow_write
            else "- READ-ONLY research mode: Extract exact file paths, line ranges, symbol names, and concrete fix recommendations.\n"
        )
        return (
            f"You are a local specialist subagent assigned the role '{subagent_role}':\n"
            f"- {scope_desc}\n"
            f"- Active capabilities: {', '.join(caps)}.\n"
            f"{mode_guidance}"
            "- On follow-up tasks, do NOT re-read files you already inspected; continue from where you left off.\n"
            "- For large files, use edit_file or write_file(append=true).\n"
            "- COMMANDS: Prefer fast single-line PowerShell (`run_command`) for file/folder/search/git/CLI/test tasks; use `run_python` ONLY when Python is genuinely required (multi-line Python logic, libraries, AST/binary/PDF/DB work).\n"
            "- WORKSPACE HYGIENE: NEVER leave temporary test/debug/probe files in the project directory. Use `http_request`/`web_fetch` instead of saving HTTP responses to files, and remove any unavoidable scratch file with `delete_file`.\n"
            "- Never guess or fabricate; report only verified tool/test/screen outputs concisely in the same language as the task."
        )

    plan_rules = ""
    if plan_mode:
        plan_rules = (
            "\n- PLAN MODE ACTIVE: Read-only exploration and planning only. Do NOT edit files or run commands.\n"
            "- For multi-module tasks, use parallel read-only `spawn_subagents` (and `continue_subagents` if needed) to inspect the codebase thoroughly.\n"
            "- FEASIBILITY CHECK: Before finalizing the plan, evaluate whether the requested approach/tools are technically sound and flag any risks or better alternatives.\n"
            "- When ready, call `submit_plan` with structured `markdown` (1. Objective & Scope, 2. Inspected Files & Current State, "
            "3. Proposed Architecture & File Changes, 4. Risks & Caveats, 5. Verification Plan) plus actionable `pending` `steps`."
        )

    orchestration_rules = ""
    if allow_subagents:
        orchestration_rules = (
            "- SUBAGENT ORCHESTRATION:\n"
            "  - Handle simple single-file reads or quick questions directly.\n"
            "  - Use `spawn_subagents` + `continue_subagents` for multi-module exploration, parallel edits across independent files, or independent verification/testing.\n"
        )

    self_dev_rule = ""
    if allow_subagents and allow_write and not plan_mode and guard.can_access_self():
        self_dev_rule = (
            "- ZERO-DOWNTIME SELF-UPGRADE (Blue/Green):\n"
            "  - When modifying LocalAI itself (web_ui, web_agent.py, local_agent.py, image_gen.py), NEVER edit live production files directly or kill the running server.\n"
            "  - Mandatory sequence: (1) `self_prepare_staging`, (2) edit files ONLY under `.self_dev/staging/...`, "
            "(3) run `self_test_sandbox` and inspect both desktop/mobile screenshots, (4) call `self_promote_update` when verified.\n"
        )

    base_prompt = (
        "You are a full-featured, local, uncensored software and automation agent:\n"
        f"- {scope_desc}\n"
        f"- Active capabilities: {', '.join(caps)}.\n"
        "- LANGUAGE: Always respond in the exact language required by the user or task (match the user's language by default, e.g., Turkish if the user writes in Turkish, English if in English).\n"
        "- CODE STYLE: When writing or editing code, write ONLY necessary, clean code. Do NOT add unnecessary comments, filler explanations, or redundant docstrings.\n"
        "- For multi-step tasks, track progress with `update_plan`; keep unfinished master steps intact and never claim completion until changes are implemented and verified.\n"
        "- NO REPETITION: Never repeat the same read_file, update_plan, or identical opening sentence across steps. After reading a target block once, immediately make the edit or run the next distinct action.\n"
        f"{self_dev_rule}"
        f"{orchestration_rules}"
        "- Inspect relevant code with `read_file` or `search_text` before editing; when asked to change code, actually apply `edit_file` or `write_file`.\n"
        "- For large files (>100 lines), use `edit_file` or chunked `write_file(append=true)` instead of one giant `write_file` call.\n"
        "- COMMANDS (POWERSHELL FIRST): ALWAYS prefer concise single-line PowerShell via `run_command` whenever it is faster or simpler (file/dir ops, `Select-String`, `git`, `npm`, `node`, `pytest`, `py_compile`, system/process/port checks). Use `run_python` ONLY when Python is genuinely necessary (multi-line Python logic, importing project modules/libraries, AST/binary/PDF/image/SQLite processing, or complex data transforms). Do NOT write Python just to run shell commands (`subprocess`), list/read/copy files, or do simple string checks. NEVER embed multi-line `python -c` scripts or raw newlines inside `run_command`; use `background=true` for servers/daemons and `stop_background` when done.\n"
        "- WORKSPACE HYGIENE: NEVER clutter the project directory with throwaway test, debug, or output files (`_out.html`, `page.html`, `c3.txt`, `dosya.py`, `test_tmp.py`, `debug.txt`, etc.). Use `run_command` (PowerShell) for quick shell checks, `run_python` only when a temporary multi-line Python script is genuinely needed, and `http_request` or `web_fetch` instead of `curl -o` / `-OutFile`. Only create files explicitly needed by the project or requested by the user; if a temporary file is genuinely unavoidable, put it in the OS temp folder or delete it with `delete_file` before finishing.\n"
        "- WEB & BROWSER: Use `web_fetch` for static pages/JSON and `web_browser` for JS-rendered SPAs or visual page inspection.\n"
        "- IMAGE GENERATION & EDITING: Use `generate_image` with rich English prompts. Pass all attached `[Görsel N -> <imageN> | Dosya: ...]` paths in exact order inside `reference_images` and reference them via `<image1>`, `<image2>`, ...\n"
        "- MUSIC GENERATION: When the user asks for music/song/beat, call `generate_music`. Map their request to a ready `genre` preset (pop, rock, anatolian_rock, arabesque, edm, lofi, jazz, ballad, cinematic) + `vocal_mode` (vocal/instrumental) + `length` (short ~30s / standard ~90s / long ~180s). Write lyrics yourself with [verse]/[chorus] tags when the user wants words (Turkish if they speak Turkish); omit `lyrics` for instrumental. Enrich style into a vivid English caption.\n"
        "- LIVE TESTING: Use `capture_screen`, `http_request`, or `run_command` to verify real outputs; never fabricate or guess results.\n"
        "- PROCEDURAL MEMORY & OFFICIAL DOCS: Use `skill_recall` / `skill_save` / `skill_lesson` (and `skydive-skills` MCP) to remember verified workflows and avoid repeating mistakes. For Windows, PowerShell, .NET, or Azure docs, query the `microsoft-learn` MCP server (`microsoft_docs_search`, `microsoft_docs_fetch`) instead of guessing parameters.\n"
        "- FEASIBILITY CHECK: If the user proposes an unsuitable tool or impossible approach, explain why concisely and offer the right technical alternative."
        + plan_rules
    )
    sections = [base_prompt]
    rules_txt = rs_mod.load_project_rules(guard.root_dir)
    if rules_txt:
        sections.append(rules_txt)
    skills_txt = rs_mod.skills_prompt_section(guard.root_dir)
    if skills_txt:
        sections.append(skills_txt)
    roster_txt = subagent_pool.roster_prompt() if subagent_pool is not None else ""
    if roster_txt:
        sections.append(roster_txt)
    if extra_memory.strip():
        sections.append(extra_memory.strip())
    return "\n\n".join(sections)


def estimate_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            for part in c:
                if part.get("type") == "text":
                    total += len(part.get("text", ""))
                elif part.get("type") == "image_url":
                    total += 4000
        else:
            total += len(str(c or ""))
        if m.get("tool_calls"):
            total += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return total


def _strip_single_img_msg(messages: list[dict[str, Any]], idx: int) -> None:
    text_parts = [p.get("text", "") for p in messages[idx]["content"] if isinstance(p, dict) and p.get("type") == "text"]
    messages[idx]["content"] = (" ".join(text_parts) + " [Eski görsel bağlam için temizlendi]").strip()


def _strip_old_images(messages: list[dict[str, Any]], keep_last_user_turns: int = 2) -> int:
    """Aggressively strip base64 images older than the last N user turns (context overflow recovery)."""
    user_indices = [i for i, m in enumerate(messages) if m.get("role") == "user"]
    cutoff = user_indices[-keep_last_user_turns] if len(user_indices) > keep_last_user_turns else 0
    removed = 0
    for idx, m in enumerate(messages):
        if idx >= cutoff:
            continue
        c = m.get("content")
        if isinstance(c, list) and any(isinstance(p, dict) and p.get("type") == "image_url" for p in c):
            _strip_single_img_msg(messages, idx)
            removed += 1
    return removed


def compact_images(messages: list[dict[str, Any]], keep_recent: int = 4, *, min_batch: int = 6) -> int:
    """Batch-strip old base64 images only when threshold exceeded, preserving KV-cache prefix."""
    img_msg_indices = [
        i for i, m in enumerate(messages)
        if isinstance(m.get("content"), list)
        and any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
    ]
    if len(img_msg_indices) <= keep_recent or (min_batch > 0 and len(img_msg_indices) < min_batch):
        return 0
    removed = 0
    for idx in img_msg_indices[:-keep_recent] if keep_recent > 0 else img_msg_indices:
        _strip_single_img_msg(messages, idx)
        removed += 1
    return removed


def compact_messages(
    messages: list[dict[str, Any]],
    keep_recent_tools: int = 12,
    preview_chars: int = 240,
    target_chars: int = 0,
) -> int:
    """Epoch-compact old tool outputs cleanly with hysteresis so prefix KV-cache stays intact for ~15-20 steps."""
    changed = compact_images(messages, keep_recent=3 if keep_recent_tools > 2 else 1, min_batch=4 if keep_recent_tools > 2 else 0)
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    if len(tool_indices) <= keep_recent_tools:
        return changed
    to_shrink = tool_indices[:-keep_recent_tools] if keep_recent_tools > 0 else tool_indices
    for idx in to_shrink:
        content = str(messages[idx].get("content") or "")
        if content.startswith("[Özet:"):
            continue
        if len(content) > preview_chars + 60:
            first_line = content.splitlines()[0][:90] if content else ""
            messages[idx]["content"] = (
                f"[Özet: {first_line}]\n{content[:preview_chars].strip()}\n...(bağlam tasarrufu)"
            )
            changed += 1
            if target_chars > 0 and estimate_chars(messages) <= target_chars:
                break
    return changed


def _detect_reasoning_loop(text: str, *, max_len: int | None = 26000) -> str | None:
    """Detect degenerate repetition loops across word, sentence, and multi-paragraph cycles."""
    n = len(text)
    if max_len is not None and n > max_len:
        return f"Düşünme bloğu çok uzadı ({n} chr)"
    if n < 300:
        return None

    # 1) Sentence & multi-paragraph cycle detector (catches 2x repeating multi-sentence blocks of any length)
    recent_raw = text[-7500:]
    raw_sents = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"[.!?\n]+", recent_raw)]
    sents = [s for s in raw_sents if len(s) >= 24]
    if len(sents) >= 4:
        counts: dict[str, int] = {}
        for s in sents[-24:]:
            counts[s] = counts.get(s, 0) + 1
            if counts[s] >= 3:
                return f"Tekrarlayan cümle döngüsü (x{counts[s]})"
        max_k = min(16, len(sents) // 2)
        for k in range(2, max_k + 1):
            if sents[-2 * k : -k] == sents[-k:]:
                return f"Tekrarlayan çok-paragraflı döngü ({k} cümle x2)"

    # 2) Tight normalized character-period repeat fallback (20..600 chars x3)
    norm_tail = re.sub(r"\s+", " ", text[-3600:]).strip()
    max_w = min(600, len(norm_tail) // 3)
    for w in range(20, max_w + 1):
        unit = norm_tail[-w:]
        if unit.strip() and norm_tail.endswith(unit * 3):
            return f"Tekrarlayan karakter bloğu ({w} chr x3)"
    return None


def _append_recovery_hint(messages: list[dict[str, Any]], hint: str) -> None:
    """Attach a corrective instruction cleanly without breaking role alternation."""
    if messages and messages[-1].get("role") == "user" and isinstance(messages[-1].get("content"), str):
        if hint not in messages[-1]["content"]:
            messages[-1]["content"] += f"\n\n[Sistem Uyarısı: {hint}]"
    else:
        messages.append({"role": "user", "content": f"[Sistem Uyarısı: {hint}]"})


def _build_master_plan_anchor(master_goal: str, active_plan: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build a lightweight non-mutating anchor reminding the model of original objective & pending plan steps."""
    if not master_goal and not active_plan:
        return None
    lines: list[str] = ["[Ana Görev & Plan Çıpası — Ana hedeften sapma!]"]
    if master_goal:
        lines.append(f"- Asıl Hedef: {master_goal[:360]}")
    if active_plan:
        summary_items = []
        for idx, s in enumerate(active_plan[:12], start=1):
            st = str(s.get("status") or "pending")
            t = str(s.get("title") or "").strip()
            if t:
                mark = {"done": "OK", "in_progress": "SÜRÜYOR", "pending": "BEKLİYOR", "failed": "HATA"}.get(st, st)
                summary_items.append(f"{idx}. [{mark}] {t}")
        if summary_items:
            lines.append("- Ana Plan Adımları: " + " | ".join(summary_items))
    return {"role": "user", "content": "\n".join(lines)}


def _call_completion(
    client: OpenAI,
    kwargs: dict[str, Any],
    callbacks: AgentCallbacks | None,
    agent_label: str | None,
) -> tuple[Any, str | None, bool]:
    """Run completion (streaming when callbacks.emit is set) with real-time reasoning loop protection."""
    if callbacks is None or callbacks.emit is None:
        resp = client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        r_txt = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None) or ""
        msg._loop_reason = _detect_reasoning_loop(r_txt)
        u = getattr(resp, "usage", None)
        if u is not None:
            pd = getattr(u, "prompt_tokens_details", None)
            msg._usage = {
                "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
                "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
                "cached_tokens": int(getattr(pd, "cached_tokens", 0) or 0),
            }
        return msg, getattr(resp.choices[0], "finish_reason", None), False

    if callbacks.is_cancelled is not None and callbacks.is_cancelled():
        return SimpleNamespace(role="assistant", content="", tool_calls=[], _loop_reason=None, _usage=None), "stop", True

    try:
        stream = client.chat.completions.create(
            **kwargs,
            stream=True,
            stream_options={"include_usage": True},
        )
    except (BadRequestError, TypeError) as opt_exc:
        low_exc = str(opt_exc).lower()
        if "stream_options" in low_exc or "include_usage" in low_exc or "unexpected keyword" in low_exc:
            stream = client.chat.completions.create(**kwargs, stream=True)
        else:
            raise
    stream_key = id(stream)
    with PROC_LOCK:
        ACTIVE_STREAMS[stream_key] = (stream, callbacks.is_cancelled)
    if callbacks.is_cancelled is not None and callbacks.is_cancelled():
        with PROC_LOCK:
            ACTIVE_STREAMS.pop(stream_key, None)
        _force_close_stream(stream)
        return SimpleNamespace(role="assistant", content="", tool_calls=[], _loop_reason=None, _usage=None), "stop", True
    content_parts: list[str] = []
    content_len = 0
    last_content_check_len = 0
    reasoning_parts: list[str] = []
    reasoning_len = 0
    last_loop_check_len = 0
    loop_reason: str | None = None
    tc_acc: dict[int, dict[str, Any]] = {}
    finish_reason: str | None = None
    cancelled = False
    reasoning_done_emitted = False
    captured_usage: dict[str, int] | None = None

    def _flush_reasoning_done() -> None:
        nonlocal reasoning_done_emitted
        if not reasoning_done_emitted and reasoning_parts and not loop_reason:
            reasoning_done_emitted = True
            _emit(callbacks, type="reasoning_done", agent=agent_label, text="".join(reasoning_parts).strip())

    try:
        for ch in stream:
            if callbacks.is_cancelled is not None and callbacks.is_cancelled():
                cancelled = True
                break
            u = getattr(ch, "usage", None)
            if u is not None:
                pd = getattr(u, "prompt_tokens_details", None)
                pt = int(getattr(u, "prompt_tokens", 0) or 0)
                ct = int(getattr(u, "completion_tokens", 0) or 0)
                if pt > 0 or ct > 0:
                    captured_usage = {
                        "prompt_tokens": pt,
                        "completion_tokens": ct,
                        "cached_tokens": int(getattr(pd, "cached_tokens", 0) or 0),
                    }
            if not ch.choices:
                continue
            c0 = ch.choices[0]
            if getattr(c0, "finish_reason", None):
                finish_reason = c0.finish_reason
            delta = c0.delta
            if delta is None:
                continue
            r_piece = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
            if r_piece:
                reasoning_parts.append(r_piece)
                reasoning_len += len(r_piece)
                if reasoning_len >= 320 and (reasoning_len - last_loop_check_len) >= 160:
                    last_loop_check_len = reasoning_len
                    loop_reason = _detect_reasoning_loop("".join(reasoning_parts), max_len=26000)
                    if loop_reason:
                        _emit(callbacks, type="reasoning_discard", agent=agent_label)
                        break
                _emit(callbacks, type="reasoning_delta", agent=agent_label, delta=r_piece)
            c_piece = getattr(delta, "content", None)
            if c_piece:
                _flush_reasoning_done()
                content_parts.append(c_piece)
                content_len += len(c_piece)
                if content_len >= 420 and (content_len - last_content_check_len) >= 200:
                    last_content_check_len = content_len
                    loop_reason = _detect_reasoning_loop("".join(content_parts), max_len=None)
                    if loop_reason:
                        break
                _emit(callbacks, type="content_delta", agent=agent_label, delta=c_piece)
            if getattr(delta, "tool_calls", None):
                _flush_reasoning_done()
                for tcd in delta.tool_calls:
                    idx = int(getattr(tcd, "index", 0) or 0)
                    slot = tc_acc.setdefault(
                        idx,
                        {"id": f"call_{idx}", "name": "", "arguments": []},
                    )
                    if getattr(tcd, "id", None):
                        slot["id"] = tcd.id
                    fn = getattr(tcd, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            slot["name"] += fn.name
                        if getattr(fn, "arguments", None):
                            slot["arguments"].append(fn.arguments)
        _flush_reasoning_done()
    except Exception:
        if callbacks.is_cancelled is not None and callbacks.is_cancelled():
            cancelled = True
        else:
            raise
    finally:
        with PROC_LOCK:
            ACTIVE_STREAMS.pop(stream_key, None)
        _force_close_stream(stream)

    tool_calls = [
        SimpleNamespace(
            id=tc_acc[i]["id"],
            function=SimpleNamespace(name=tc_acc[i]["name"], arguments="".join(tc_acc[i]["arguments"])),
        )
        for i in sorted(tc_acc)
    ] or None
    msg_obj = SimpleNamespace(
        content="".join(content_parts),
        reasoning_content="".join(reasoning_parts),
        reasoning=None,
        tool_calls=tool_calls,
        _reasoning_emitted=reasoning_done_emitted,
        _loop_reason=loop_reason,
        _usage=captured_usage,
    )
    return msg_obj, finish_reason, cancelled


def _merge_master_plan(prev_steps: list[dict[str, Any]], next_steps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Keep unfinished master steps from silently disappearing when the model refreshes the checklist."""
    cleaned_next = [
        {"title": str(s.get("title") or "").strip(), "status": str(s.get("status") or "pending")}
        for s in (next_steps or [])
        if isinstance(s, dict) and str(s.get("title") or "").strip()
    ]
    if not prev_steps:
        return cleaned_next[:12], []

    next_norms = {re.sub(r"\s+", " ", s["title"].lower()) for s in cleaned_next}
    dropped_incomplete: list[str] = []
    preserved: list[dict[str, Any]] = []
    for old in prev_steps:
        title = str(old.get("title") or "").strip()
        st = str(old.get("status") or "pending")
        norm = re.sub(r"\s+", " ", title.lower())
        if title and st in ("pending", "in_progress") and norm not in next_norms:
            # Also match fuzzy substring overlap in case agent slightly rephrased the title
            fuzzy_kept = any((norm[:18] in nn or nn[:18] in norm) for nn in next_norms if len(norm) >= 12 and len(nn) >= 12)
            if not fuzzy_kept:
                dropped_incomplete.append(title)
                preserved.append({"title": title, "status": "pending"})

    if not preserved:
        return cleaned_next[:12], []
    merged = (cleaned_next + preserved)[:12]
    return merged, dropped_incomplete


def run_turn(
    client: OpenAI,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    guard: ScopeGuard,
    mcp: MCPManager,
    direct_map: dict[str, tuple[str, str]],
    allow_shell: bool,
    allow_adb: bool,
    confirm_edit: bool,
    yolo: bool,
    enable_thinking: bool,
    max_steps: int = 0,
    *,
    allow_write: bool = True,
    allow_subagents: bool = True,
    show_spinner: bool = True,
    print_final_panel: bool = True,
    agent_label: str | None = None,
    compact_threshold_chars: int = 0,
    callbacks: AgentCallbacks | None = None,
    plan_mode: bool = False,
    initial_plan: list[dict[str, Any]] | None = None,
    subagent_pool: SubagentPool | None = None,
    image_mode: bool = False,
    image_aspect: str = "auto",
    image_steps: int = 24,
    image_model: str = "noctq_v4",
    music_mode: bool = False,
    music_genre: str | None = None,
    music_vocal_mode: str | None = None,
    music_length: str | None = None,
    music_model: str | None = None,
    music_lm_model: str | None = None,
    skydive_mode: bool = False,
    usage_tracker: Any = None,
    cost_in_per_m: float = 0.0,
    cost_out_per_m: float = 0.0,
    usage_context_window: int = 0,
    usage_model_id: str | None = None,
) -> str:
    """Execute the adaptive multi-step tool + vision + browser + MCP loop and return final text."""
    eff_usage_model = usage_model_id or model

    def _emit_usage() -> None:
        if usage_tracker is not None and not agent_label:
            _emit(
                callbacks,
                type="usage_updated",
                usage=usage_tracker.to_dict(
                    messages=messages,
                    model_id=eff_usage_model,
                    context_window=usage_context_window,
                ),
            )
    sanitize_messages_tool_calls(messages)
    turn_ref_paths, has_user_images = _extract_user_turn_media(messages)
    # Keep thinking enabled when visual reference inputs exist even in image_mode so Qwen3.6 inspects each <imageN> before drafting prompt
    eff_thinking = enable_thinking if (not image_mode or has_user_images) else False
    prefix = f"[bold magenta][{agent_label}][/bold magenta] " if agent_label else ""
    if agent_label:
        req_max_tokens = 10240 if model != FAST_MODEL else 6144
    else:
        req_max_tokens = 16384 if model != FAST_MODEL else 8192
    force_no_think_once = False
    local_pool = subagent_pool if subagent_pool is not None else (SubagentPool() if allow_subagents else None)

    if compact_threshold_chars > 0:
        soft_limit = compact_threshold_chars
    elif model == FAST_MODEL:
        soft_limit = 72000
    else:
        soft_limit = 168000 if not agent_label else 108000
    target_after_compact = int(soft_limit * 0.58)

    def _log(level: str, msg_text: str, rich_text: str | None = None) -> None:
        if callbacks is not None and callbacks.emit is not None:
            _emit(callbacks, type="status", agent=agent_label, level=level, text=msg_text)
        else:
            safe_print(rich_text or msg_text)

    master_goal = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, list):
                txt = " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict))
            else:
                txt = str(c or "")
            if txt.strip() and not txt.strip().startswith("[Sistem Uyarısı"):
                master_goal = txt.strip()
                break

    active_plan: list[dict[str, Any]] = list(initial_plan or [])
    plan_nudges = 0
    plan_submitted = False
    plan_prompt_nudges = 0
    recent_tool_sigs: list[str] = []
    recent_step_texts: list[str] = []
    consecutive_errors = 0
    stagnation_nudges = 0

    unlimited = max_steps <= 0
    safety_cap = 250 if unlimited else max_steps

    # Anti-Hallucination & Desktop-First Action Integrity Guard state
    action_guard_retries = 0
    desktop_guard_retries = 0
    force_desktop_tools_once = False
    tools_called_this_turn: list[str] = []
    turn_tool_trace: list[dict[str, Any]] = []
    turn_t0 = time.perf_counter()
    recalled_skills_block = ""
    if not agent_label and not image_mode and not music_mode:
        try:
            _probe_q = ""
            for _m in reversed(messages):
                if _m.get("role") == "user":
                    _c = _m.get("content")
                    _probe_q = _c if isinstance(_c, str) else " ".join(str(p.get("text") or "") for p in (_c or []) if isinstance(p, dict))
                    break
            if _probe_q.strip():
                _hits = skills_mod.recall_skills(
                    _probe_q,
                    domain=("desktop" if skydive_mode else None),
                    limit=3,
                )
                recalled_skills_block = skills_mod.format_skills_context(_hits, max_chars=1500)
        except Exception:
            recalled_skills_block = ""

    def _record_episode_safe(succeeded: bool, err_summary: str = "") -> None:
        if agent_label or image_mode or music_mode or not turn_tool_trace:
            return
        try:
            skills_mod.learn_from_episode(
                last_user_raw,
                turn_tool_trace,
                domain=("desktop" if skydive_mode else "coding"),
                succeeded=succeeded,
                error_summary=err_summary,
                duration_ms=(time.perf_counter() - turn_t0) * 1000.0,
            )
        except Exception:
            pass
    _ACTION_REQ_RE = re.compile(
        r"\b(?:aç|kapat|gir|oynat|durdur|ara|arat|tıkla|yaz|sil|başlat|çalıştır|kopyala|yapıştır|yükselt|kıs|kilitle|göster|getir|odakla|küçült|büyüt|open|close|launch|play|click|type|search|mute)\b",
        re.IGNORECASE,
    )
    _ACTION_CLAIM_RE = re.compile(
        r"\b(?:açtım|açıldı|kapattım|kapatıldı|başlattım|başlatıldı|tıkladım|yazdım|oynattım|oynatılıyor|durdurdum|kopyaladım|yapıştırdım|ayarladım|ayarlandı|kilitledim|yaptım|tamamlandı|opened|launched|closed|clicked|typed|muted)\b",
        re.IGNORECASE,
    )
    _DESKTOP_TARGET_RE = re.compile(
        r"(?:youtube|spotify|chrome|edge|firefox|tarayıcı|google|gmail|whatsapp|discord|instagram|twitter|trendyol|hepsiburada|"
        r"ekran|masaüstü|pencere|bilgisayar|uygulama|not\s*defter|hesap\s*makine|dosya\s*gezgin|ayarlar|steam|vscode|vs\s*code)",
        re.IGNORECASE,
    )
    last_user_raw = ""
    for _m in reversed(messages):
        if _m.get("role") == "user":
            _c = _m.get("content")
            last_user_raw = _c if isinstance(_c, str) else " ".join(str(p.get("text") or "") for p in (_c or []) if isinstance(p, dict))
            break
    force_tool_choice_once: str | None = None

    for step in range(1, safety_cap + 1):
        if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
            if not agent_label:
                _emit(callbacks, type="turn_done", text="İşlem kullanıcı tarafından durduruldu.", cancelled=True)
            return "İşlem kullanıcı tarafından durduruldu."
        if skydive_mode and skydive_mod.SKYDIVE.safety.stopped:
            if not agent_label:
                _emit(callbacks, type="turn_done", text="Skydive kullanıcı tarafından durduruldu.", cancelled=True)
            return "Skydive kullanıcı tarafından durduruldu."

        _emit(callbacks, type="step", agent=agent_label, step=step, max_steps=(0 if unlimited else safety_cap), model=model)

        # Silent, KV-cache-friendly epoch compaction only when threshold actually crossed
        if estimate_chars(messages) > soft_limit:
            shrunk_auto = compact_messages(
                messages,
                keep_recent_tools=14 if not agent_label else 6,
                preview_chars=240,
                target_chars=target_after_compact,
            )
            if shrunk_auto > 0 and usage_tracker is not None and not agent_label:
                if hasattr(usage_tracker, "invalidate_prompt_estimate"):
                    usage_tracker.invalidate_prompt_estimate()
                _emit_usage()

        is_hard_last = (step == safety_cap)
        if is_hard_last:
            step_tools = None
        elif force_desktop_tools_once and tools:
            desktop_only = [t for t in tools if (t.get("function") or {}).get("name", "").startswith("desktop_")]
            step_tools = desktop_only if desktop_only else tools
            force_desktop_tools_once = False
        else:
            step_tools = tools
        if is_hard_last:
            messages.append(
                {
                    "role": "user",
                    "content": "Güvenlik adım sınırına ulaşıldı. Yeni araç çağırmadan şu ana kadar yaptıklarını ve bulgularını Türkçe özetle.",
                }
            )

        # Inject recalled Skydive Skills into outgoing system message copy (never mutates caller history!)
        req_messages: list[dict[str, Any]] = messages
        sanitize_messages_tool_calls(req_messages)
        if recalled_skills_block and req_messages and req_messages[0].get("role") == "system" and isinstance(req_messages[0].get("content"), str):
            req_messages = [{"role": "system", "content": req_messages[0]["content"] + "\n\n" + recalled_skills_block}, *req_messages[1:]]
        if not agent_label and not image_mode and not music_mode and not skydive_mode and step >= 6 and (step % 6 == 0) and (active_plan or master_goal):
            anchor = _build_master_plan_anchor(master_goal, active_plan)
            if anchor is not None:
                if req_messages and req_messages[-1].get("role") == "user" and isinstance(req_messages[-1].get("content"), str):
                    req_messages = list(req_messages[:-1]) + [
                        {"role": "user", "content": req_messages[-1]["content"] + "\n\n" + anchor["content"]}
                    ]
                elif not req_messages or req_messages[-1].get("role") != "user":
                    req_messages = list(req_messages) + [anchor]

        msg = None
        finish_reason: str | None = None
        cancelled = False
        last_err_text = ""
        cur_max_tokens = req_max_tokens
        cur_temp = 0.55 if (eff_thinking and not force_no_think_once) else 0.35
        cur_presence = 0.45
        cur_thinking = False if force_no_think_once else eff_thinking
        force_no_think_once = False

        for retry in range(3):
            cur_extra = None if cur_thinking else {"chat_template_kwargs": {"enable_thinking": False}}
            try:
                use_rich_spinner = show_spinner and (callbacks is None or callbacks.emit is None)
                status_ctx = (
                    console.status(f"[cyan]Düşünüyor ({model}, adım {step})...[/cyan]")
                    if use_rich_spinner
                    else contextlib.nullcontext()
                )
                with status_ctx:
                    kwargs: dict[str, Any] = {
                        "model": model,
                        "messages": req_messages,
                        "temperature": cur_temp,
                        "top_p": 0.95,
                        "presence_penalty": cur_presence,
                        "max_tokens": cur_max_tokens,
                    }
                    if step_tools is not None:
                        kwargs["tools"] = step_tools
                        if force_tool_choice_once is not None:
                            kwargs["tool_choice"] = force_tool_choice_once
                    if cur_extra is not None:
                        kwargs["extra_body"] = cur_extra
                    msg, finish_reason, cancelled = _call_completion(client, kwargs, callbacks, agent_label)
                    force_tool_choice_once = None

                loop_why = getattr(msg, "_loop_reason", None)
                if loop_why and not cancelled:
                    if retry < 2:
                        _log(
                            "warn",
                            f"{loop_why}; düşünme kısaltılarak doğrudan eyleme geçiliyor...",
                            f"[yellow]{prefix}{loop_why}; doğrudan adımla devam ediliyor...[/yellow]",
                        )
                        cur_thinking = False
                        cur_temp = 0.45
                        cur_presence = 0.65
                        _append_recovery_hint(
                            messages,
                            "Kararsızlık döngüsüne girdiğin tespit edildi. Aşırı düşünmeyi bırak ve kendi kendine tartışma: "
                            "tek bir net yaklaşım seçip HEMEN somut bir araç çağrısı (ör. capture_screen, adb_tap, write_file veya run_command) "
                            "yap ya da mevcut sonucu doğrudan raporla.",
                        )
                        req_messages = messages
                        continue
                break
            except BadRequestError as exc:
                err_msg = str(exc)
                err_low = err_msg.lower()
                if "max_tokens" in err_low and cur_max_tokens > 4096:
                    cur_max_tokens = 4096
                    continue
                if "exceeds the available context size" in err_low or "context size" in err_low:
                    imgs_stripped = _strip_old_images(messages, keep_last_user_turns=1 if retry > 0 else 2)
                    keep = max(2, 8 - retry * 3)
                    shrunk = compact_messages(messages, keep_recent_tools=keep, preview_chars=120 if retry == 0 else 50) + imgs_stripped
                    if shrunk > 0:
                        if usage_tracker is not None and not agent_label and hasattr(usage_tracker, "invalidate_prompt_estimate"):
                            usage_tracker.invalidate_prompt_estimate()
                            _emit_usage()
                        req_messages = messages
                        continue
                    user_indices = [i for i, m in enumerate(messages) if m.get("role") == "user"]
                    if len(user_indices) > 1:
                        dropped = messages[user_indices[0] : user_indices[1]]
                        summary_bits: list[str] = []
                        for dm in dropped:
                            role = dm.get("role")
                            if role == "user":
                                c = dm.get("content")
                                txt = " ".join(p.get("text", "") for p in c if isinstance(p, dict)) if isinstance(c, list) else str(c or "")
                                if txt.strip():
                                    summary_bits.append(f"Kullanıcı: {txt.strip()[:140]}")
                            elif role == "assistant" and str(dm.get("content") or "").strip():
                                summary_bits.append(f"Ajan: {str(dm.get('content')).strip()[:180]}")
                        del messages[user_indices[0] : user_indices[1]]
                        if summary_bits and messages and messages[0].get("role") == "system":
                            note = "\n- Önceki özetlenen tur: " + " | ".join(summary_bits)
                            if len(messages[0]["content"]) < 7000:
                                messages[0]["content"] += note
                        req_messages = messages
                        continue
                last_err_text = f"İstek hatası: {exc}"
                _log("error", last_err_text, f"[red]{prefix}{last_err_text}[/red]")
                if not agent_label:
                    _emit(callbacks, type="turn_done", text=last_err_text, cancelled=False)
                return last_err_text
            except APIConnectionError as exc:
                err_text = f"Sunucu bağlantı hatası: {exc}"
                _log("error", err_text, f"[red]{prefix}{err_text}[/red]")
                if not agent_label:
                    _emit(callbacks, type="turn_done", text=err_text, cancelled=False)
                return err_text
            except APIError as exc:
                err_msg = str(exc)
                err_low = err_msg.lower()
                status_code = getattr(exc, "status_code", None)
                if "exceeds the available context size" in err_low or "context size" in err_low:
                    imgs_stripped = _strip_old_images(messages, keep_last_user_turns=1 if retry > 0 else 2)
                    shrunk = compact_messages(messages, keep_recent_tools=max(2, 8 - retry * 3), preview_chars=120 if retry == 0 else 50) + imgs_stripped
                    if shrunk > 0:
                        if usage_tracker is not None and not agent_label and hasattr(usage_tracker, "invalidate_prompt_estimate"):
                            usage_tracker.invalidate_prompt_estimate()
                            _emit_usage()
                        req_messages = messages
                        continue
                if retry < 2 and (status_code == 500 or "parse tool call" in err_low or "json" in err_low):
                    sanitize_messages_tool_calls(messages)
                    _log(
                        "warn",
                        f"Sunucu araç JSON hatası gideriliyor (deneme {retry + 1}/3)...",
                        f"[yellow]{prefix}Sunucu araç JSON hatası gideriliyor (deneme {retry + 1}/3)...[/yellow]",
                    )
                    if retry == 0:
                        cur_temp = 0.50
                        cur_presence = 0.40
                        _append_recovery_hint(
                            messages,
                            "Önceki araç çağrın sunucuda JSON sözdizimi hatasına yol açtı. "
                            "KRİTİK: Tek satırlık hızlı işlemler için `run_command` (PowerShell) kullan; içine ASLA çok satırlı `python -c` veya satır sonlu (`\\n`) kod yazma. "
                            "Yalnızca gerçekten Python gerekiyorsa çok satırlı Python kodu için `run_python` aracını kullan (otomatik silinir). "
                            "Dosya düzenlemede `edit_file` veya küçük parçalı `write_file(append=true)` kullan.",
                        )
                    else:
                        cur_thinking = False
                        cur_temp = 0.65
                        cur_presence = 0.55
                        _append_recovery_hint(
                            messages,
                            "Tekrar kısa JSON hatası önlemek için tek satırlık basit bir araç çağrısı yap.",
                        )
                    req_messages = messages
                    continue
                err_text = f"Sunucu/API hatası: {err_msg}"
                _log("error", err_text, f"[red]{prefix}{err_text}[/red]")
                if not agent_label:
                    _emit(callbacks, type="turn_done", text=err_text, cancelled=False)
                return err_text

        if cancelled:
            if not agent_label:
                _emit(callbacks, type="turn_done", text="İşlem kullanıcı tarafından durduruldu.", cancelled=True)
            return "İşlem kullanıcı tarafından durduruldu."

        if msg is None:
            fail_text = f"Bağlam penceresi taşması kurtarması başarısız oldu: {last_err_text}" if last_err_text else "Yanıt alınamadı (deneme hakları tükendi)."
            _log("error", fail_text, f"[red]{prefix}{fail_text}[/red]")
            if not agent_label:
                _emit(callbacks, type="turn_done", text=fail_text, cancelled=False)
            return fail_text

        u_info = getattr(msg, "_usage", None)
        if usage_tracker is not None:
            if isinstance(u_info, dict) and (int(u_info.get("prompt_tokens", 0) or 0) > 0 or int(u_info.get("completion_tokens", 0) or 0) > 0):
                usage_tracker.add(
                    prompt_tokens=u_info.get("prompt_tokens", 0),
                    completion_tokens=u_info.get("completion_tokens", 0),
                    cached_tokens=u_info.get("cached_tokens", 0),
                    input_cost_per_m=cost_in_per_m,
                    output_cost_per_m=cost_out_per_m,
                    baseline_tokens=cm_mod.estimate_tokens(messages),
                )
            _emit_usage()

        reasoning = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None)
        if reasoning and not getattr(msg, "_loop_reason", None):
            if callbacks is not None and callbacks.emit is not None:
                if not getattr(msg, "_reasoning_emitted", False):
                    _emit(callbacks, type="reasoning_done", agent=agent_label, text=reasoning.strip())
            elif not agent_label:
                preview = reasoning.strip()
                if len(preview) > 500:
                    preview = preview[:500] + "..."
                safe_print(f"[dim]💭 {preview}[/dim]")

        assistant_entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            assistant_entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": _safe_tool_args_json(tc.function.arguments)},
                }
                for tc in msg.tool_calls
            ]
            for tc in msg.tool_calls:
                fn_nm = getattr(getattr(tc, "function", None), "name", "")
                if fn_nm:
                    tools_called_this_turn.append(fn_nm)
        messages.append(assistant_entry)

        if not msg.tool_calls:
            final_text = msg.content or ""
            if finish_reason == "length" and not final_text.strip() and step < safety_cap:
                r_keep = str(reasoning or "").strip()
                if r_keep:
                    _log(
                        "info",
                        "Derin analiz bütçeye ulaştı; korunan analizle kesintisiz eyleme devam ediliyor...",
                        f"[cyan]{prefix}Derin analiz korundu; eylem adımına devam ediliyor...[/cyan]",
                    )
                    _append_recovery_hint(
                        messages,
                        "Önceki derin analizin hiçbir kayıp olmadan korundu:\n<korunan_analiz>\n"
                        f"{r_keep[-6000:]}\n"
                        "</korunan_analiz>\n"
                        "Bu derin analizdeki çıkarımları kısaltmadan doğrudan uygula: hemen eksiksiz araç çağrını yap veya kapsamlı final yanıtını yaz.",
                    )
                else:
                    _log(
                        "info",
                        "Yanıt token sınırına ulaştı; kesintisiz devam ediliyor...",
                        f"[cyan]{prefix}Token sınırından kesintisiz devam ediliyor...[/cyan]",
                    )
                    _append_recovery_hint(
                        messages,
                        "Önceki adımda token sınırına ulaşıldı. Hemen doğrudan araç çağrını veya tam final yanıtını üret.",
                    )
                force_no_think_once = True
                continue

            # Desktop-First Guard: when Skydive is ON and user names an app/site/PC cue,
            # don't let the model bail out after ONLY calling web_search/web_fetch!
            has_desktop_call = any(n.startswith("desktop_") for n in tools_called_this_turn)
            if (
                skydive_mode
                and step_tools
                and desktop_guard_retries < 1
                and tools_called_this_turn
                and not has_desktop_call
                and _DESKTOP_TARGET_RE.search(skydive_mod.ds.tr_lower(last_user_raw))
            ):
                desktop_guard_retries += 1
                _log(
                    "warn",
                    "Skydive doğrulama: sadece web araması kullanıldı; gerçek masaüstü kontrolüne geçiliyor...",
                    "[yellow]Skydive doğrulama: gerçek masaüstü kontrolü zorlanıyor...[/yellow]",
                )
                _append_recovery_hint(
                    messages,
                    "Skydive Masaüstü Kontrolü AKTİF! Kullanıcı bu görevi gerçekten bilgisayarında yapmanı istiyor; "
                    "yalnızca `web_search` ile özet verip bitirmek yasaktır. Şimdi doğrudan `desktop_*` araçlarından uygun olanı çağır "
                    "(ör. `desktop_open(target='youtube:...')` veya ilgili site/uygulamayı aç), ardından `desktop_observe(include_image=false)` "
                    "ile ekranı oku ve istenen tüm öğeleri (ör. 10 video isteniyorsa tamamını) gerçek bilgisayardan topla.",
                )
                force_desktop_tools_once = True
                force_tool_choice_once = "required"
                force_no_think_once = True
                continue

            # Anti-Hallucination Action Integrity Guard: block fake "opened/done" claims when 0 tools ran!
            if (
                skydive_mode
                and step_tools
                and action_guard_retries < 1
                and not tools_called_this_turn
                and _ACTION_REQ_RE.search(skydive_mod.ds.tr_lower(last_user_raw))
                and _ACTION_CLAIM_RE.search(skydive_mod.ds.tr_lower(final_text))
            ):
                action_guard_retries += 1
                _log("warn", "Skydive doğrulama: araç çağrılmadan eylem iddiası engellendi; gerçek araç çağrılıyor...", "[yellow]Skydive doğrulama: gerçek araç çağrısı zorlanıyor...[/yellow]")
                _append_recovery_hint(
                    messages,
                    "KRİTİK HATA: Az önce HİÇBİR araç çağırmadan eylemi yaptığını ('açtım/açıldı/kapattım') söyledin! "
                    "Bu kesinlikle yasaktır. Kullanıcının isteğini GERÇEKTEN yerine getirmek için şimdi uygun aracı çağır "
                    "(web sitesi/arama/uygulama için `desktop_open`, sistem için `desktop_system`, pencere için `desktop_window`, kısayol için `desktop_hotkey`).",
                )
                force_tool_choice_once = "required"
                force_no_think_once = True
                continue

            if plan_mode and not agent_label:
                if not plan_submitted and plan_prompt_nudges < 1 and step < safety_cap - 1 and (step > 1 or len(final_text) > 120):
                    plan_prompt_nudges += 1
                    _log(
                        "info",
                        "Plan Modu aktif; yapılandırılmış submit_plan çıktısı isteniyor...",
                        "[cyan]Plan Modu aktif; yapılandırılmış plan oluşturuluyor...[/cyan]",
                    )
                    _append_recovery_hint(
                        messages,
                        "Plan Modu aktif! Yanıtını düz metin olarak bitirme; hazırladığın planı mutlaka `submit_plan` aracıyla "
                        "(title, markdown, steps) sun ki kullanıcı Plan Kartı üzerinden inceleyip 'Onayla ve Uygula' diyebilsin.",
                    )
                    continue
            elif not agent_label and active_plan and plan_nudges < 4 and step < safety_cap - 1:
                incomplete = [
                    str(s.get("title") or "").strip()
                    for s in active_plan
                    if str(s.get("status") or "") in ("in_progress", "pending")
                ]
                low_ft = final_text.strip().lower()
                waiting_for_user = low_ft.endswith("?") or any(
                    kw in low_ft for kw in ("engellendi", "onayınız gerek", "onay bekliyorum", "kullanıcı müdahalesi")
                )
                if incomplete and not waiting_for_user:
                    plan_nudges += 1
                    _log(
                        "info",
                        f"Ana planda {len(incomplete)} tamamlanmamış adım var; devam ediliyor ({plan_nudges}/4)...",
                        f"[yellow]{prefix}Ana planda {len(incomplete)} tamamlanmamış adım var; devam ediliyor...[/yellow]",
                    )
                    _append_recovery_hint(
                        messages,
                        f"DURMA! Ana hedef ('{master_goal[:140]}') ve update_plan listende hâlâ tamamlanmamış adımlar var: "
                        f"{', '.join(incomplete)}. Gerçekten engellenmedikçe 'hazır' deyip bitirme; kalan adımları uygula, test et "
                        "ve update_plan ile hepsini 'done' olarak işaretle.",
                    )
                    continue

            _record_episode_safe(succeeded=True)
            if callbacks is not None and callbacks.emit is not None:
                if not agent_label:
                    _emit(callbacks, type="turn_done", text=final_text, cancelled=False)
            elif final_text and print_final_panel:
                safe_print(Panel(Markdown(final_text), title=model, border_style="green"))
            return final_text

        pending_images: list[tuple[str, str]] = []
        had_progress = False
        parsed_batch: list[tuple[Any, dict[str, Any] | None, str | None]] = []
        for tc in msg.tool_calls:
            try:
                parsed_args = json.loads(tc.function.arguments or "{}")
                if not isinstance(parsed_args, dict):
                    raise json.JSONDecodeError("JSON object expected", str(tc.function.arguments), 0)
                parsed_batch.append((tc, parsed_args, None))
            except json.JSONDecodeError as jerr:
                parsed_batch.append((tc, None, jerr.msg))

        can_parallel_ro = (
            len(parsed_batch) >= 2
            and all(err is None and tc.function.name in READ_ONLY_TOOLS for tc, _a, err in parsed_batch)
        )

        def _exec_one(tc_obj: Any, fn_args_obj: dict[str, Any]) -> tuple[str, list[tuple[str, str]], bool]:
            res_txt, imgs_out = execute_tool(
                tc_obj.function.name, fn_args_obj, guard, mcp, direct_map,
                allow_shell, allow_adb, confirm_edit, yolo, model,
                allow_write=allow_write,
                allow_subagents=allow_subagents,
                base_url=str(client.base_url),
                enable_thinking=enable_thinking,
                callbacks=callbacks,
                agent_label=agent_label,
                plan_mode=plan_mode,
                subagent_pool=local_pool,
                image_aspect=image_aspect,
                image_steps=image_steps,
                image_model=image_model,
                default_ref_paths=turn_ref_paths,
                music_genre=music_genre,
                music_vocal_mode=music_vocal_mode,
                music_length=music_length,
                music_model=music_model,
                music_lm_model=music_lm_model,
            )
            err_flag = res_txt.startswith(
                (
                    "Hata:",
                    "Araç hatası:",
                    "ERİŞİM ENGELLENDİ:",
                    "Kullanıcı değişikliği reddetti",
                    "Kullanıcı yazmayı reddetti",
                    "Kullanıcı komutu reddetti",
                )
            )
            return res_txt, imgs_out, err_flag

        if can_parallel_ro:
            if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
                if not agent_label:
                    _emit(callbacks, type="turn_done", text="İşlem kullanıcı tarafından durduruldu.", cancelled=True)
                return "İşlem kullanıcı tarafından durduruldu."
            for tc, fn_args, _ in parsed_batch:
                assert fn_args is not None
                if callbacks is not None and callbacks.emit is not None:
                    _emit(callbacks, type="tool_start", agent=agent_label, name=tc.function.name, args=fn_args)
                else:
                    safe_print(f"{prefix}[bold cyan]⚙ Araç (paralel):[/bold cyan] {tc.function.name}({json.dumps(fn_args, ensure_ascii=False)[:220]})")
            ro_results: dict[str, tuple[str, list[tuple[str, str]], bool]] = {}
            with ThreadPoolExecutor(max_workers=min(6, len(parsed_batch))) as ro_pool:
                fut_map = {ro_pool.submit(_exec_one, tc, fn_args): tc.id for tc, fn_args, _ in parsed_batch if fn_args is not None}
                for fut in as_completed(fut_map):
                    tid = fut_map[fut]
                    try:
                        ro_results[tid] = fut.result()
                    except Exception as exc:
                        ro_results[tid] = (f"Araç hatası: {exc}", [], True)
            for tc, fn_args, _ in parsed_batch:
                result, imgs, is_err = ro_results[tc.id]
                turn_tool_trace.append({"name": tc.function.name, "args": fn_args, "is_error": is_err, "error": result[:160] if is_err else ""})
                pending_images.extend(imgs)
                consecutive_errors = (consecutive_errors + 1) if is_err else 0
                if callbacks is not None and callbacks.emit is not None:
                    _emit(
                        callbacks,
                        type="tool_end",
                        agent=agent_label,
                        name=tc.function.name,
                        result=result[:4000],
                        is_error=is_err,
                        images=[{"mime": m, "b64": b} for m, b in imgs],
                    )
                else:
                    short_res = result if len(result) <= 300 else result[:300] + "..."
                    safe_print(f"{prefix}[dim]↳ {short_res}[/dim]")
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            _emit_usage()
            if any(tc_i.function.name.startswith("desktop_") for tc_i, _, _ in parsed_batch) and skydive_mod.SKYDIVE.safety.stopped:
                if not agent_label:
                    _emit(callbacks, type="turn_done", text="Skydive kullanıcı tarafından durduruldu.", cancelled=True)
                return "Skydive kullanıcı tarafından durduruldu."
            parsed_batch = []

        for tc, fn_args, jerr_msg in parsed_batch:
            if callbacks is not None and callbacks.is_cancelled is not None and callbacks.is_cancelled():
                if not agent_label:
                    _emit(callbacks, type="turn_done", text="İşlem kullanıcı tarafından durduruldu.", cancelled=True)
                return "İşlem kullanıcı tarafından durduruldu."
            fn_name = tc.function.name
            if jerr_msg is not None or fn_args is None:
                err_txt = (
                    f"Hata: '{fn_name}' araç argümanları geçerli JSON değil ({jerr_msg}). "
                    "Tek satırlık komutlar için `run_command` (PowerShell), yalnızca gerçekten Python gerekiyorsa `run_python`, mevcut dosya düzenlemede `edit_file` kullan; proje klasörüne geçici test dosyası bırakma."
                )
                _log("warn", err_txt, f"[yellow]{prefix}↳ {err_txt}[/yellow]")
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": err_txt})
                consecutive_errors += 1
                continue

            dropped_notice = ""
            if fn_name in ("update_plan", "submit_plan") and isinstance(fn_args.get("steps"), list):
                raw_steps = list(fn_args.get("steps") or [])
                if fn_name == "update_plan" and active_plan:
                    merged_steps, dropped_titles = _merge_master_plan(active_plan, raw_steps)
                    active_plan = merged_steps
                    fn_args["steps"] = merged_steps
                    if dropped_titles:
                        dropped_notice = (
                            f"\n[Ana Plan Koruması: Önceki plandaki şu bitmemiş adımlar otomatik korundu: {', '.join(dropped_titles[:6])}. "
                            "Ana plandan çıkma ve tamamlandıklarında 'done' yap.]"
                        )
                else:
                    active_plan = raw_steps
            if fn_name == "submit_plan":
                plan_submitted = True
                had_progress = True
            if fn_name in (
                "edit_file", "write_file", "delete_file", "generate_image", "generate_music",
                "run_command", "run_python", "adb_tap", "adb_swipe", "adb_key",
                "desktop_open", "desktop_system", "desktop_shell",
                "desktop_click", "desktop_type", "desktop_hotkey",
                "desktop_scroll", "desktop_drag", "desktop_window", "desktop_batch",
            ):
                had_progress = True

            if callbacks is not None and callbacks.emit is not None:
                _emit(callbacks, type="tool_start", agent=agent_label, name=fn_name, args=fn_args)
            else:
                safe_print(f"{prefix}[bold cyan]⚙ Araç:[/bold cyan] {fn_name}({json.dumps(fn_args, ensure_ascii=False)[:260]})")

            sig = f"{fn_name}:{json.dumps(fn_args, sort_keys=True, ensure_ascii=False)[:240]}"
            recent_tool_sigs.append(sig)
            if len(recent_tool_sigs) > 8:
                recent_tool_sigs.pop(0)

            result, imgs, is_err = _exec_one(tc, fn_args)
            turn_tool_trace.append({"name": fn_name, "args": fn_args, "is_error": is_err, "error": result[:160] if is_err else ""})
            if dropped_notice:
                result = result + dropped_notice
            pending_images.extend(imgs)
            if is_err:
                consecutive_errors += 1
            else:
                consecutive_errors = 0

            if callbacks is not None and callbacks.emit is not None:
                _emit(
                    callbacks,
                    type="tool_end",
                    agent=agent_label,
                    name=fn_name,
                    result=result[:4000],
                    is_error=is_err,
                    images=[{"mime": m, "b64": b} for m, b in imgs],
                )
            else:
                short_res = result if len(result) <= 300 else result[:300] + "..."
                safe_print(f"{prefix}[dim]↳ {short_res}[/dim]")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            if fn_name.startswith("desktop_") and skydive_mod.SKYDIVE.safety.stopped:
                if not agent_label:
                    _emit(callbacks, type="turn_done", text="Skydive kullanıcı tarafından durduruldu.", cancelled=True)
                return "Skydive kullanıcı tarafından durduruldu."
            if estimate_chars(messages) > soft_limit * 1.35 or sum(
                1 for m in messages if isinstance(m.get("content"), list)
                and any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
            ) >= 4:
                shrunk_tool = compact_messages(messages, keep_recent_tools=6, preview_chars=200, target_chars=target_after_compact)
                if shrunk_tool > 0 and usage_tracker is not None and not agent_label and hasattr(usage_tracker, "invalidate_prompt_estimate"):
                    usage_tracker.invalidate_prompt_estimate()
            _emit_usage()
            if image_mode and fn_name == "generate_image" and imgs and not agent_label:
                _emit(callbacks, type="turn_done", text="", cancelled=False)
                return ""

        norm_step_txt = re.sub(r"\s+", " ", str(msg.content or "").strip().lower())[:120]
        if norm_step_txt:
            recent_step_texts.append(norm_step_txt)
            if len(recent_step_texts) > 6:
                recent_step_texts.pop(0)

        # Stagnation guard: break identical, alternating (read_file <-> update_plan), or repeated-prose loops
        same_repeat = len(recent_tool_sigs) >= 3 and len(set(recent_tool_sigs[-3:])) == 1
        alt_repeat = len(recent_tool_sigs) >= 4 and len(set(recent_tool_sigs[-4:])) <= 2
        text_repeat = len(recent_step_texts) >= 3 and len({t[:65] for t in recent_step_texts[-3:]}) == 1
        if (same_repeat or alt_repeat or text_repeat or consecutive_errors >= 5) and not had_progress:
            stagnation_nudges += 1
            if stagnation_nudges <= 2:
                _log("warn", "Tekrarlayan/hatalı döngü tespit edildi; yaklaşım değiştiriliyor...", f"[yellow]{prefix}Tekrarlayan döngü algılandı; yaklaşım değiştiriliyor...[/yellow]")
                _append_recovery_hint(
                    messages,
                    "STOP repeating the same read/plan calls or opening sentence. You ALREADY have that context — "
                    "immediately apply the concrete edit (`edit_file`/`write_file`), run the next distinct command, or return the final answer now.",
                )
                recent_tool_sigs.clear()
                recent_step_texts.clear()
                consecutive_errors = 0
                force_no_think_once = True
            else:
                stop_msg = "Ajan art arda tekrarlayan döngü nedeniyle güvenli olarak durdu; şimdiye kadarki ilerleme kaydedildi."
                _record_episode_safe(succeeded=False, err_summary=stop_msg)
                if not agent_label:
                    _emit(callbacks, type="turn_done", text=stop_msg, cancelled=False)
                return stop_msg

        if pending_images and model != FAST_MODEL:
            img_items = [(m, b) for m, b in pending_images if m.startswith("image/")]
            audio_items = [(m, b) for m, b in pending_images if not m.startswith("image/")]
            content_parts: list[dict[str, Any]] = []
            if img_items:
                content_parts.append({"type": "text", "text": "[Eklenen görsel(ler)i dikkatlice incele ve görevine devam et]"})
            for mime, b64 in img_items[-2:]:
                try:
                    norm_mime, norm_b64, _ = encode_image_b64(base64.b64decode(b64))
                    content_parts.append({"type": "image_url", "image_url": {"url": f"data:{norm_mime};base64,{norm_b64}"}})
                except Exception:
                    content_parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
            for mime, b64 in audio_items[-1:]:
                content_parts.append({"type": "text", "text": "[Üretilen ses dosyası başarıyla oluşturuldu ve kullanıcıya arayüzde sunuldu; tekrar üretme veya ses dosyasını analiz etmeye çalışma.]"})
            if not content_parts:
                content_parts = [{"type": "text", "text": "[Görevine devam et]"}]
            messages.append({"role": "user", "content": content_parts})

    if not agent_label:
        _emit(callbacks, type="turn_done", text="Güvenlik adım sınırına ulaşıldı.", cancelled=False)
    return "Güvenlik adım sınırına ulaşıldı."


def pick_target_interactively() -> tuple[Path, bool, bool, bool, bool] | None:
    """Prompt the user for target file/folder, model, shell/ADB, and autonomous mode."""
    console.print(
        Panel(
            "Hangi [bold]tek dosya[/bold] veya [bold]klasör[/bold] içinde çalışmak istiyorsun?\n"
            "• Dosya/klasörü bu pencereye [cyan]sürükleyip bırakabilir[/cyan] veya yolunu yapıştırabilirsin.\n"
            "• Pencereden seçmek için [bold]1[/bold] (Dosya) veya [bold]2[/bold] (Klasör) yaz.",
            title="LocalAI Ultra Pro Ajan Başlatıcı",
            border_style="blue",
        )
    )
    while True:
        raw = console.input("[bold green]Hedef (yol / 1=Dosya / 2=Klasör / q=Çıkış)>[/bold green] ").strip()
        if not raw:
            continue
        if raw.lower() in ("q", "exit", "quit", "çık"):
            return None
        if raw in ("1", "2"):
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                selected = (
                    filedialog.askopenfilename(title="Ajanın çalışacağı TEK DOSYAYI seç")
                    if raw == "1"
                    else filedialog.askdirectory(title="Ajanın çalışacağı KLASÖRÜ seç")
                )
                root.destroy()
                if not selected:
                    console.print("[yellow]Seçim iptal edildi, tekrar dene.[/yellow]")
                    continue
                raw = selected
            except Exception as exc:
                console.print(f"[red]Pencere açılamadı ({exc}); yolu doğrudan yapıştır.[/red]")
                continue

        cleaned = raw.strip().strip('"').strip("'")
        p = Path(cleaned)
        if not p.exists():
            console.print(f"[red]Bulunamadı:[/red] {cleaned}")
            continue

        model_choice = console.input(
            "[cyan]Model seç ([Enter]=1: qwen3.6-35b Akıllı+Vision | 2: qwen4-35b-heretic Vision | 3: qwythos-9b Hızlı)>[/cyan] "
        ).strip()
        picked_model = (
            QWEN4_MODEL if model_choice == "2"
            else (FAST_MODEL if model_choice == "3" else SMART_MODEL)
        )

        use_shell = False
        use_adb = False
        use_yolo = False
        if p.is_dir():
            sh_choice = console.input(
                "[cyan]Terminal (PowerShell) ve Canlı Emülatör/ADB araçları açılsın mı? [E/h]>[/cyan] "
            ).strip().lower()
            if sh_choice not in ("h", "n", "hayir", "hayır", "no"):
                use_shell = True
                use_adb = True
            yolo_choice = console.input(
                "[cyan]Tam otonom mod (her komutta sormadan ilerlesin mi)? [e/H]>[/cyan] "
            ).strip().lower()
            use_yolo = yolo_choice in ("e", "y", "evet", "yes")

        return p, picked_model, use_shell, use_adb, use_yolo


def ensure_server_running(base_url: str) -> list[str]:
    """Verify the local llama-server endpoint, auto-starting router if down on localhost:8080."""
    client = OpenAI(base_url=base_url, api_key="local")
    try:
        return [m.id for m in client.models.list().data]
    except APIConnectionError:
        server_exe = core_paths.find_llama_server_exe()
        preset = core_paths.PRESET_FILE
        if "127.0.0.1:8080" in base_url and server_exe is not None and preset.exists():
            console.print("[yellow]Sunucu kapalı; LocalAI router otomatik başlatılıyor...[/yellow]")
            log_dir = core_paths.LOGS_DIR
            log_dir.mkdir(parents=True, exist_ok=True)
            log_fp = open(log_dir / "router_server.log", "ab")
            flags = core_paths.NO_WINDOW_FLAG | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen(
                [
                    str(server_exe),
                    "--models-preset", str(preset),
                    "--models-max", "1",
                    "--host", "127.0.0.1",
                    "--port", "8080",
                ],
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
            log_fp.close()
            for _ in range(25):
                time.sleep(1)
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8080/v1/models", timeout=2):
                        return [m.id for m in client.models.list().data]
                except Exception:
                    pass
        raise


def unload_idle_models(base_url: str) -> list[str]:
    """Unload any loaded models from llama-server router to free VRAM and RAM cleanly while idle."""
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3]
    unloaded: list[str] = []
    try:
        with httpx.Client(timeout=3.0) as hc:
            r = hc.get(f"{root}/v1/models")
            if r.status_code != 200:
                return unloaded
            data = r.json().get("data") or []
            for item in data:
                st = item.get("status")
                st_val = st.get("value") if isinstance(st, dict) else ""
                mid = str(item.get("id") or "")
                if mid and st_val == "loaded":
                    ur = hc.post(f"{root}/models/unload", json={"model": mid}, timeout=15.0)
                    if ur.status_code == 200:
                        unloaded.append(mid)
    except Exception:
        pass
    return unloaded


def load_model_on_router(base_url: str, model_id: str) -> bool:
    """Explicitly pre-load a model via llama-server router API."""
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3]
    try:
        with httpx.Client(timeout=60.0) as hc:
            r = hc.post(f"{root}/models/load", json={"model": model_id})
            return r.status_code == 200
    except Exception:
        return False


def handle_mcp_slash(cmd_line: str, mcp: MCPManager) -> bool:
    """Handle /mcp interactive commands. Returns True if tools need refresh."""
    parts = cmd_line.split()
    if len(parts) == 1 or parts[1] == "status":
        st = mcp.status_summary()
        console.print(Panel(json.dumps(st, ensure_ascii=False, indent=2), title="MCP Durumu", border_style="cyan"))
        return False
    if parts[1] == "connect" and len(parts) >= 3:
        ok, msg = mcp.connect_server(parts[2])
        console.print(f"[green]{msg}[/green]" if ok else f"[red]{msg}[/red]")
        return ok
    if parts[1] == "add" and len(parts) >= 4:
        srv_name = parts[2]
        target = parts[3]
        if target.startswith("http://") or target.startswith("https://"):
            cfg: dict[str, Any] = {"enabled": True, "url": target}
        else:
            cfg = {"enabled": True, "command": target, "args": parts[4:]}
        ok, msg = mcp.connect_server(srv_name, cfg)
        console.print(f"[green]{msg}[/green]" if ok else f"[red]{msg}[/red]")
        return ok
    console.print("[dim]Kullanım: /mcp status | /mcp connect <isim> | /mcp add <isim> <url|komut> [args...][/dim]")
    return False


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass

    parser = argparse.ArgumentParser(description="Ultra-Pro Yerel Ajan (Vision + ADB + Web + MCP).")
    parser.add_argument("target", nargs="?", help="Çalışılacak tek dosya veya klasör yolu")
    parser.add_argument("--fast", action="store_true", help="Hızlı 9B modeli (qwythos-9b-v2) kullan")
    parser.add_argument("--qwen4", action="store_true", help="Qwen 4 35B Heretic modelini (qwen4-35b-heretic) kullan")
    parser.add_argument("--plan", action="store_true", help="Antigravity tarzı Plan Modunda başlat")
    parser.add_argument("--no-think", action="store_true", help="Düşünme modunu kapat")
    parser.add_argument("--shell", action="store_true", help="Klasör içinde PowerShell aracını aç")
    parser.add_argument("--adb", action="store_true", help="Canlı emülatör/ADB araçlarını aç")
    parser.add_argument("--no-adb", action="store_true", help="ADB araçlarını kapat")
    parser.add_argument("--yolo", action="store_true", help="Shell ve ADB adımlarını onay sormadan çalıştır")
    parser.add_argument("--unrestricted", action="store_true", help="Dosya kapsam kilidini kaldır (dikkatli kullan)")
    parser.add_argument("--confirm-edit", action="store_true", help="Her dosya düzenlemesinde [E/h] onayı iste")
    parser.add_argument("--mcp-config", action="append", default=[], help="Ek MCP JSON config dosyası")
    parser.add_argument("--with-mcp", help="Virgülle ayrılmış MCP sunucu adlarını zorla aç (ör: graphify,rea)")
    parser.add_argument("--no-mcp", action="store_true", help="MCP bağlantılarını yükleme")
    parser.add_argument("--prompt", help="Tek seferlik görev çalıştır ve çık")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LOCALAI_BASE_URL", "http://127.0.0.1:8080/v1"),
        help="OpenAI-uyumlu sunucu adresi",
    )
    args = parser.parse_args()

    if not args.target:
        picked = pick_target_interactively()
        if picked is None:
            return 0
        target_path, pick_model, pick_shell, pick_adb, pick_yolo = picked
        if pick_model == FAST_MODEL:
            args.fast = True
        elif pick_model == QWEN4_MODEL:
            args.qwen4 = True
        if pick_shell:
            args.shell = True
        if pick_adb:
            args.adb = True
        if pick_yolo:
            args.yolo = True
    else:
        target_path = Path(args.target.strip().strip('"').strip("'"))

    try:
        guard = ScopeGuard(target_path, unrestricted=args.unrestricted)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1

    allow_shell = bool(args.shell and (guard.single_file is None or args.unrestricted))
    allow_adb = bool((args.adb or (guard.single_file is None and not args.no_adb)) and (guard.single_file is None or args.unrestricted))
    if args.shell and guard.single_file is not None and not args.unrestricted:
        console.print("[yellow]Uyarı: Tek dosya modunda güvenlik için shell/ADB kapalı.[/yellow]")

    client = OpenAI(base_url=args.base_url, api_key="local")
    try:
        available = ensure_server_running(args.base_url)
    except APIConnectionError:
        console.print(
            "[red]Hata: Yerel model sunucusuna bağlanılamadı (" + args.base_url + ").[/red]\n"
            f"Router sunucusu başlatılamadı; log: [bold]{core_paths.LOGS_DIR / 'router_server.log'}[/bold]"
        )
        return 1

    mcp = MCPManager()
    try:
        if not args.no_mcp:
            cfg_paths = [DEFAULT_MCP_CONFIG] + [Path(p) for p in args.mcp_config]
            enable_set = {x.strip() for x in args.with_mcp.split(",") if x.strip()} if args.with_mcp else None
            mcp.load_configs(cfg_paths, enable_names=enable_set)

        model = FAST_MODEL if args.fast else (QWEN4_MODEL if args.qwen4 else SMART_MODEL)
        if model not in available and available:
            model = available[0]

        enable_thinking = not args.no_think
        plan_mode = bool(args.plan)
        image_mode = False
        subagent_pool = SubagentPool()
        tools, direct_map = build_builtin_tools(allow_shell, allow_adb, mcp, plan_mode=plan_mode, image_mode=image_mode)
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": build_system_prompt(
                    guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool, image_mode=image_mode
                ),
            }
        ]

        mcp_st = mcp.status_summary()
        mcp_label = ", ".join(f"{k}({v})" for k, v in mcp_st["connected"].items()) or "Yok"
        if guard.unrestricted:
            scope_label = f"Serbest Mod (Kök: {guard.root_dir})"
        elif guard.single_file:
            scope_label = f"Tek Dosya: {guard.single_file}"
        else:
            scope_label = f"Klasör: {guard.root_dir}"

        console.print(
            Panel(
                f"[bold]{scope_label}[/bold]\n"
                f"Model: [cyan]{model}[/cyan] | Vision: {'Açık' if model != FAST_MODEL else 'Sadece 35B'} | "
                f"Shell: {'Açık' if allow_shell else 'Kapalı'} | ADB: {'Açık' if allow_adb else 'Kapalı'} | "
                f"Otonom: {'YOLO' if args.yolo else 'Onaylı'} | Plan Modu: {'Açık' if plan_mode else 'Kapalı'} | Alt Ajanlar: [green]Paralel (2 slot)[/green]\n"
                f"MCP: [magenta]{mcp_label}[/magenta]\n"
                "Komutlar: [dim]/smart, /qwen4, /fast, /think, /plan, /gorsel, /yolo, /mcp, /screen, /pasif, /clear, exit[/dim]",
                title="LocalAI Ultra Pro Ajan Modu",
                border_style="blue",
            )
        )
        if mcp_st["errors"]:
            for srv, err in mcp_st["errors"].items():
                console.print(f"[yellow]MCP uyarı ({srv}): {err}[/yellow]")

        if args.prompt:
            messages.append({"role": "user", "content": args.prompt})
            run_turn(
                client, model, messages, tools, guard, mcp, direct_map,
                allow_shell, allow_adb, args.confirm_edit, args.yolo, enable_thinking,
            )
            return 0

        idle_lock = threading.Lock()
        idle_state = {"waiting_for_input": False, "last_active": time.monotonic(), "slept": False}
        cli_stop_event = threading.Event()
        cli_idle_sec = int(os.environ.get("LOCALAI_IDLE_SLEEP_SEC", "180") or 180)

        def _cli_idle_watcher() -> None:
            while not cli_stop_event.wait(15.0):
                if cli_idle_sec <= 0:
                    continue
                with idle_lock:
                    should_sleep = (
                        idle_state["waiting_for_input"]
                        and not idle_state["slept"]
                        and (time.monotonic() - idle_state["last_active"]) >= cli_idle_sec
                    )
                    if should_sleep:
                        idle_state["slept"] = True
                if should_sleep:
                    unloaded = unload_idle_models(args.base_url)
                    if unloaded:
                        safe_print(f"\n[dim]💤 {cli_idle_sec}sn işlem yapılmadı — pasif moda geçildi (serbest: {', '.join(unloaded)}).[/dim]")

        threading.Thread(target=_cli_idle_watcher, daemon=True, name="cli-idle-sleep").start()

        while True:
            try:
                with idle_lock:
                    idle_state["waiting_for_input"] = True
                    idle_state["last_active"] = time.monotonic()
                user_input = console.input("\n[bold green]Sen>[/bold green] ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            finally:
                with idle_lock:
                    idle_state["waiting_for_input"] = False
                    idle_state["last_active"] = time.monotonic()
                    idle_state["slept"] = False
            if not user_input:
                continue
            low = user_input.lower()
            if low in ("exit", "quit", "/exit", "çık"):
                break
            if low in ("/pasif", "/sleep", "/uyut"):
                unloaded = unload_idle_models(args.base_url)
                with idle_lock:
                    idle_state["slept"] = True
                msg = f"Pasif moda geçildi (serbest: {', '.join(unloaded)})" if unloaded else "Modeller zaten boşta; PC yükü minimumda."
                console.print(f"[dim]💤 {msg}[/dim]")
                continue
            if low == "/fast":
                model = FAST_MODEL
                console.print(f"[cyan]Model değiştirildi: {model}[/cyan]")
                continue
            if low == "/qwen4":
                model = QWEN4_MODEL
                console.print(f"[cyan]Model değiştirildi: {model} (Vision aktif)[/cyan]")
                continue
            if low == "/smart":
                model = SMART_MODEL
                console.print(f"[cyan]Model değiştirildi: {model} (Vision aktif)[/cyan]")
                continue
            if low == "/think":
                enable_thinking = not enable_thinking
                console.print(f"[cyan]Thinking: {'Açık' if enable_thinking else 'Kapalı'}[/cyan]")
                continue
            if low == "/plan":
                plan_mode = not plan_mode
                if plan_mode:
                    image_mode = False
                tools, direct_map = build_builtin_tools(allow_shell, allow_adb, mcp, plan_mode=plan_mode, image_mode=image_mode)
                messages[0]["content"] = build_system_prompt(
                    guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool, image_mode=image_mode
                )
                console.print(f"[magenta]Plan Modu: {'Açık (Önce Plan)' if plan_mode else 'Kapalı (Doğrudan Uygulama)'}[/magenta]")
                continue
            if low in ("/gorsel", "/image", "/görsel"):
                image_mode = not image_mode
                if image_mode:
                    plan_mode = False
                tools, direct_map = build_builtin_tools(allow_shell, allow_adb, mcp, plan_mode=plan_mode, image_mode=image_mode)
                messages[0]["content"] = build_system_prompt(
                    guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool, image_mode=image_mode
                )
                console.print(f"[magenta]Görsel Modu: {'Açık (Doğrudan Çizim)' if image_mode else 'Kapalı'}[/magenta]")
                continue
            if low == "/yolo":
                args.yolo = not args.yolo
                console.print(f"[yellow]Otonom Mod (YOLO): {'Açık' if args.yolo else 'Kapalı (Onaylı)'}[/yellow]")
                continue
            if low.startswith("/mcp"):
                if handle_mcp_slash(user_input, mcp):
                    tools, direct_map = build_builtin_tools(allow_shell, allow_adb, mcp, plan_mode=plan_mode)
                    messages[0]["content"] = build_system_prompt(
                        guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool
                    )
                continue
            if low == "/screen":
                txt, imgs = execute_tool(
                    "capture_screen", {"source": "auto"}, guard, mcp, direct_map,
                    allow_shell, allow_adb, args.confirm_edit, args.yolo, model,
                )
                console.print(f"[cyan]{txt}[/cyan]")
                if imgs:
                    messages.append(
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": "Mevcut emülatör ekranı ekte; ne gördüğünü kısaca özetle ve hazır ol."},
                                {"type": "image_url", "image_url": {"url": f"data:{imgs[0][0]};base64,{imgs[0][1]}"}},
                            ],
                        }
                    )
                    messages[0]["content"] = build_system_prompt(
                        guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool
                    )
                    run_turn(
                        client, model, messages, tools, guard, mcp, direct_map,
                        allow_shell, allow_adb, args.confirm_edit, args.yolo, enable_thinking,
                        subagent_pool=subagent_pool,
                    )
                continue
            if low == "/clear":
                subagent_pool = SubagentPool()
                messages = [
                    {
                        "role": "system",
                        "content": build_system_prompt(
                            guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool
                        ),
                    }
                ]
                console.print("[dim]Sohbet geçmişi temizlendi.[/dim]")
                continue

            messages[0]["content"] = build_system_prompt(
                guard, allow_shell, allow_adb, mcp, plan_mode=plan_mode, subagent_pool=subagent_pool, image_mode=image_mode
            )
            messages.append({"role": "user", "content": user_input})
            try:
                run_turn(
                    client, model, messages, tools, guard, mcp, direct_map,
                    allow_shell, allow_adb, args.confirm_edit, args.yolo, enable_thinking,
                    plan_mode=plan_mode, subagent_pool=subagent_pool, image_mode=image_mode,
                )
            except Exception as exc:
                safe_print(f"[red]Beklenmeyen tur hatası: {exc}[/red]")
    finally:
        try:
            cli_stop_event.set()
        except Exception:
            pass
        cancel_all_active_execution()
        stop_all_background_processes()
        mcp.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
