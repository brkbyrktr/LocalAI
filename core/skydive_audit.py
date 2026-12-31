"""Lightweight rotating JSONL audit logger for Skydive desktop actions."""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from core import paths as core_paths

AUDIT_LOG_FILE = core_paths.LOGS_DIR / "skydive_audit.jsonl"
_MAX_BYTES = 2 * 1024 * 1024  # 2 MiB rotation threshold
_LOCK = threading.Lock()


def _rotate_if_needed() -> None:
    try:
        if AUDIT_LOG_FILE.is_file() and AUDIT_LOG_FILE.stat().st_size >= _MAX_BYTES:
            backup = AUDIT_LOG_FILE.with_suffix(".jsonl.1")
            if backup.exists():
                backup.unlink(missing_ok=True)
            os.replace(AUDIT_LOG_FILE, backup)
    except OSError:
        pass


def log_action(
    tool: str,
    *,
    window: str = "",
    outcome: str = "ok",
    detail: str = "",
    duration_ms: float = 0.0,
    redacted: bool = False,
) -> None:
    """Append a structured audit record without ever raising into caller paths."""
    rec: dict[str, Any] = {
        "ts": round(time.time(), 3),
        "tool": str(tool or ""),
        "window": str(window or "")[:100],
        "outcome": str(outcome or "ok"),
        "detail": "***" if redacted else str(detail or "")[:240],
        "duration_ms": round(float(duration_ms or 0.0), 1),
    }
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    try:
        with _LOCK:
            AUDIT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            _rotate_if_needed()
            with AUDIT_LOG_FILE.open("a", encoding="utf-8") as fh:
                fh.write(line)
    except Exception:
        pass


def read_recent(limit: int = 50) -> list[dict[str, Any]]:
    """Return the most recent audit entries (newest last)."""
    lim = max(1, min(200, int(limit or 50)))
    try:
        if not AUDIT_LOG_FILE.is_file():
            return []
        with _LOCK:
            lines = AUDIT_LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
        out: list[dict[str, Any]] = []
        for raw in lines[-lim:]:
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
        return out
    except Exception:
        return []
