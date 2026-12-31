"""OS-native encrypted secret store (Keyring + Windows DPAPI + 0600 POSIX file fallback)."""

from __future__ import annotations

import base64
import ctypes
import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any

from core import paths as core_paths

if sys.platform == "win32":
    from ctypes import wintypes

LOG = logging.getLogger("localai.secret_store")
SERVICE_NAME = "LocalAIStudio"
FALLBACK_FILE = core_paths.CONFIG_DIR / "secrets.dpapi.json"
POSIX_FALLBACK_FILE = core_paths.CONFIG_DIR / "secrets.local.json"


def _dpapi_protect(plaintext: bytes) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("DPAPI only available on Windows")

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    in_blob = DATA_BLOB(len(plaintext), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "LocalAIStudio", None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(cipher: bytes) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("DPAPI only available on Windows")

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(cipher, len(cipher))
    in_blob = DATA_BLOB(len(cipher), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _chmod_owner_only(path: Path) -> None:
    if sys.platform != "win32":
        try:
            os.chmod(str(path), 0o600)
        except OSError:
            pass


class SecretStore:
    """Stores API keys and OAuth tokens securely outside plaintext JSON configs.

    Priority:
    1. OS keyring (Windows Credential Manager, macOS Keychain, Linux Secret Service).
    2. Windows DPAPI encrypted JSON fallback.
    3. Headless macOS/Linux fallback with strict 0600 owner-only permissions.
    """

    def __init__(
        self,
        *,
        service: str = SERVICE_NAME,
        fallback_path: Path | None = None,
        posix_fallback_path: Path | None = None,
        use_keyring: bool = True,
    ) -> None:
        self.service = service
        self.fallback_path = fallback_path or FALLBACK_FILE
        self.posix_fallback_path = posix_fallback_path or (fallback_path if fallback_path is not None else POSIX_FALLBACK_FILE)
        self._lock = threading.Lock()
        self._cache: dict[str, str] = {}
        self._warned_posix_file = False
        self._keyring: Any = None
        if use_keyring:
            try:
                import keyring  # type: ignore
                self._keyring = keyring
            except Exception:
                self._keyring = None

    def _load_json_map(self, path: Path) -> dict[str, str]:
        if not path.is_file():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return dict(raw) if isinstance(raw, dict) else {}
        except Exception:
            return {}

    def _save_json_map(self, path: Path, data: dict[str, str], *, restrict_mode: bool = False) -> None:
        core_paths.atomic_write_json(path, data)
        if restrict_mode:
            _chmod_owner_only(path)

    def set_secret(self, key: str, value: str) -> None:
        name = str(key or "").strip()
        val = str(value or "")
        if not name:
            raise ValueError("Secret key cannot be empty")
        if self._keyring is not None:
            try:
                self._keyring.set_password(self.service, name, val)
                with self._lock:
                    self._cache[name] = val
                return
            except Exception:
                pass
        if sys.platform == "win32":
            enc = base64.b64encode(_dpapi_protect(val.encode("utf-8"))).decode("ascii")
            data = self._load_json_map(self.fallback_path)
            data[name] = enc
            self._save_json_map(self.fallback_path, data)
            with self._lock:
                self._cache[name] = val
            return
        if not self._warned_posix_file:
            LOG.warning("No OS keyring backend available; storing secrets with 0600 permissions in %s", self.posix_fallback_path)
            self._warned_posix_file = True
        data = self._load_json_map(self.posix_fallback_path)
        data[name] = val
        self._save_json_map(self.posix_fallback_path, data, restrict_mode=True)
        with self._lock:
            self._cache[name] = val

    def get_secret(self, key: str) -> str:
        name = str(key or "").strip()
        if not name:
            return ""
        with self._lock:
            if name in self._cache:
                return self._cache[name]
        val_out = ""
        if self._keyring is not None:
            try:
                val = self._keyring.get_password(self.service, name)
                if val is not None:
                    val_out = str(val)
            except Exception:
                pass
        if not val_out and sys.platform == "win32":
            enc = self._load_json_map(self.fallback_path).get(name)
            if enc:
                try:
                    val_out = _dpapi_unprotect(base64.b64decode(enc)).decode("utf-8")
                except Exception:
                    val_out = ""
        elif not val_out and sys.platform != "win32":
            stored = self._load_json_map(self.posix_fallback_path).get(name)
            if stored is not None:
                val_out = str(stored)
        with self._lock:
            self._cache[name] = val_out
        return val_out

    def delete_secret(self, key: str) -> None:
        name = str(key or "").strip()
        if not name:
            return
        with self._lock:
            self._cache[name] = ""
        if self._keyring is not None:
            try:
                self._keyring.delete_password(self.service, name)
            except Exception:
                pass
        if sys.platform == "win32" and self.fallback_path.is_file():
            data = self._load_json_map(self.fallback_path)
            if name in data:
                data.pop(name, None)
                self._save_json_map(self.fallback_path, data)
        elif sys.platform != "win32" and self.posix_fallback_path.is_file():
            data = self._load_json_map(self.posix_fallback_path)
            if name in data:
                data.pop(name, None)
                self._save_json_map(self.posix_fallback_path, data, restrict_mode=True)


def mask_secret(secret: str) -> str:
    s = str(secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "••••"
    return f"{s[:4]}••••{s[-4:]}"


DEFAULT_STORE = SecretStore()
