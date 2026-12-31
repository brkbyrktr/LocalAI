from __future__ import annotations

import os
import signal
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

from core import ide_terminal, paths as core_paths, secret_store as ss, voice_tts


def test_kill_process_tree_posix_branch(monkeypatch):
    calls: list[tuple[str, int, int]] = []
    monkeypatch.setattr(core_paths.sys, "platform", "linux")
    monkeypatch.setattr(core_paths.os, "getpgid", lambda pid: 4242 if pid == 1234 else 9999, raising=False)
    monkeypatch.setattr(core_paths.os, "killpg", lambda pgid, sig: calls.append(("killpg", pgid, sig)), raising=False)
    monkeypatch.setattr(core_paths, "is_pid_running", lambda pid: False)
    monkeypatch.setattr(core_paths.signal, "SIGTERM", signal.SIGTERM if hasattr(signal, "SIGTERM") else 15, raising=False)
    monkeypatch.setattr(core_paths.signal, "SIGKILL", 9, raising=False)

    assert core_paths.kill_process_tree(1234, timeout=0.2) is True
    assert calls[0][0] == "killpg" and calls[0][1] == 4242


def test_is_pid_running_posix_branch(monkeypatch):
    monkeypatch.setattr(core_paths.sys, "platform", "darwin")
    monkeypatch.setattr(core_paths.os, "kill", lambda pid, sig: None)
    assert core_paths.is_pid_running(555) is True

    def _missing(pid, sig):
        raise ProcessLookupError()

    monkeypatch.setattr(core_paths.os, "kill", _missing)
    assert core_paths.is_pid_running(555) is False


def test_secret_store_posix_0600_fallback(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ss.sys, "platform", "linux")
    chmod_calls: list[tuple[str, int]] = []
    monkeypatch.setattr(ss.os, "chmod", lambda p, mode: chmod_calls.append((p, mode)))

    fp = tmp_path / "secrets.local.json"
    store = ss.SecretStore(posix_fallback_path=fp, use_keyring=False)
    store.set_secret("provider:openai:api_key", "sk-test-123")
    assert fp.is_file()
    assert chmod_calls and chmod_calls[-1][1] == 0o600

    # Reload from disk in fresh instance
    store2 = ss.SecretStore(posix_fallback_path=fp, use_keyring=False)
    assert store2.get_secret("provider:openai:api_key") == "sk-test-123"
    store2.delete_secret("provider:openai:api_key")
    assert store2.get_secret("provider:openai:api_key") == ""


def test_detect_shells_posix_branch(monkeypatch):
    monkeypatch.setattr(ide_terminal.sys, "platform", "darwin")
    monkeypatch.setattr(
        ide_terminal.shutil,
        "which",
        lambda exe: f"/bin/{exe}" if exe in ("zsh", "bash") else None,
    )
    shells = ide_terminal.detect_shells()
    ids = [s["id"] for s in shells]
    assert "zsh" in ids and "bash" in ids
    assert "pwsh" not in ids and "cmd" not in ids


def test_offline_tts_darwin_uses_say(monkeypatch):
    monkeypatch.setattr(voice_tts.sys, "platform", "darwin")
    monkeypatch.setattr(voice_tts.shutil, "which", lambda cmd: "/usr/bin/say" if cmd == "say" else None)

    def fake_run(cmd, **_kw):
        assert cmd[0] == "say"
        out_path = cmd[cmd.index("-o") + 1]
        Path(out_path).write_bytes(b"RIFF" + b"\x00" * 200)
        return MagicMock(returncode=0)

    monkeypatch.setattr(voice_tts.subprocess, "run", fake_run)
    wav = voice_tts._synthesize_offline_tts("Merhaba dünya", lang="tr")
    assert wav.startswith(b"RIFF")


def test_unix_launchers_have_lf_line_endings():
    root = Path(__file__).resolve().parent.parent
    for fname in ("start-unix.sh", "start-mac.command"):
        raw = (root / fname).read_bytes()
        assert b"\r\n" not in raw, f"{fname} must use LF line endings for macOS/Linux"
        assert raw.startswith(b"#!/usr/bin/env bash")
