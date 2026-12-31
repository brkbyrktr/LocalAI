"""Lightweight LSP server discovery and JSON-RPC 2.0 Content-Length stdio bridge."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

from core import paths as core_paths

LSP_CATALOG: list[dict[str, Any]] = [
    {
        "id": "python",
        "label": "Pyright (Python LSP)",
        "languages": ["python"],
        "bins": ["pyright-langserver", "basedpyright-langserver"],
        "args": ["--stdio"],
        "install_hint": "npm install -g pyright",
        "install_cmd": ["npm", "install", "-g", "pyright"],
    },
    {
        "id": "ruff",
        "label": "Ruff Server (Python Lint & Format)",
        "languages": ["python"],
        "bins": ["ruff"],
        "args": ["server"],
        "install_hint": "uv tool install ruff",
        "install_cmd": ["uv", "tool", "install", "ruff"],
    },
    {
        "id": "typescript",
        "label": "TypeScript Language Server",
        "languages": ["typescript", "javascript", "typescriptreact", "javascriptreact"],
        "bins": ["typescript-language-server"],
        "args": ["--stdio"],
        "install_hint": "npm install -g typescript-language-server typescript",
        "install_cmd": ["npm", "install", "-g", "typescript-language-server", "typescript"],
    },
    {
        "id": "gopls",
        "label": "gopls (Go LSP)",
        "languages": ["go"],
        "bins": ["gopls"],
        "args": ["serve"],
        "install_hint": "go install golang.org/x/tools/gopls@latest",
        "install_cmd": None,
    },
    {
        "id": "rust-analyzer",
        "label": "rust-analyzer (Rust LSP)",
        "languages": ["rust"],
        "bins": ["rust-analyzer"],
        "args": [],
        "install_hint": "rustup component add rust-analyzer",
        "install_cmd": None,
    },
    {
        "id": "clangd",
        "label": "clangd (C / C++ LSP)",
        "languages": ["c", "cpp"],
        "bins": ["clangd"],
        "args": [],
        "install_hint": "LLVM / winget install LLVM.LLVM",
        "install_cmd": None,
    },
]


def _find_bin(candidates: list[str]) -> str:
    for b in candidates:
        found = shutil.which(b)
        if found:
            return found
    return ""


def list_lsp_status() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for spec in LSP_CATALOG:
        exe = _find_bin(spec["bins"])
        out.append({
            "id": spec["id"],
            "label": spec["label"],
            "languages": spec["languages"],
            "installed": bool(exe),
            "path": exe,
            "install_hint": spec["install_hint"],
            "can_auto_install": bool(spec["install_cmd"]),
        })
    return out


def install_lsp_server(server_id: str) -> dict[str, Any]:
    spec = next((x for x in LSP_CATALOG if x["id"] == server_id), None)
    if not spec:
        return {"ok": False, "error": f"Bilinmeyen LSP sunucusu: {server_id}"}
    cmd = spec.get("install_cmd")
    if not cmd:
        return {"ok": False, "error": f"Manuel kurulum gerekli: {spec['install_hint']}"}
    exe = shutil.which(cmd[0])
    if not exe:
        return {"ok": False, "error": f"'{cmd[0]}' bulunamadı. Komut: {spec['install_hint']}"}
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        ok = proc.returncode == 0
        return {
            "ok": ok,
            "output": ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[:1200],
            "status": list_lsp_status(),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def encode_lsp_frame(payload: dict[str, Any] | str) -> bytes:
    raw = (payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)).encode("utf-8")
    return f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw


class LspBridgeSession:
    """Bi-directional stdio <-> WebSocket JSON-RPC bridge for any installed LSP server."""

    def __init__(self, server_id: str, cwd: Path, on_message: Callable[[str], None]) -> None:
        self.server_id = server_id
        self.cwd = cwd.parent if cwd.is_file() else cwd
        self._on_message = on_message
        self._proc: subprocess.Popen[bytes] | None = None
        self._alive = False
        self._lock = threading.Lock()
        self._reader: threading.Thread | None = None

    def start(self) -> tuple[bool, str]:
        spec = next((x for x in LSP_CATALOG if x["id"] == self.server_id), None)
        if not spec:
            return False, f"Bilinmeyen LSP: {self.server_id}"
        exe = _find_bin(spec["bins"])
        if not exe:
            return False, f"'{spec['label']}' kurulu değil ({spec['install_hint']})."
        self._proc = subprocess.Popen(
            [exe, *spec["args"]],
            cwd=str(self.cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        self._alive = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True, name=f"lsp-{self.server_id}")
        self._reader.start()
        return True, exe

    def _read_loop(self) -> None:
        stdout = getattr(self._proc, "stdout", None)
        if stdout is None:
            return
        try:
            while self._alive:
                headers: dict[str, str] = {}
                while True:
                    line = stdout.readline()
                    if not line:
                        return
                    if line in (b"\r\n", b"\n"):
                        break
                    decoded = line.decode("ascii", errors="ignore").strip()
                    if ":" in decoded:
                        k, v = decoded.split(":", 1)
                        headers[k.strip().lower()] = v.strip()
                length = int(headers.get("content-length") or 0)
                if length <= 0:
                    continue
                body = stdout.read(length)
                if not body:
                    return
                self._on_message(body.decode("utf-8", errors="replace"))
        except Exception:
            pass
        finally:
            self._alive = False

    def send(self, message_json: str) -> None:
        with self._lock:
            proc = self._proc
            if not self._alive or proc is None or proc.stdin is None:
                return
            try:
                proc.stdin.write(encode_lsp_frame(message_json))
                proc.stdin.flush()
            except Exception:
                pass

    def close(self) -> None:
        self._alive = False
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
