"""Official OpenRouter OAuth PKCE (S256 loopback) flow for desktop and local web users."""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any

import httpx

OPENROUTER_AUTH_URL = "https://openrouter.ai/auth"
OPENROUTER_KEY_EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
PENDING_TTL_SEC = 600.0


@dataclass
class _PendingPKCE:
    code_verifier: str
    code_challenge: str
    callback_url: str
    created_at: float


_LOCK = threading.Lock()
_PENDING: dict[str, _PendingPKCE] = {}


def generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, S256 code_challenge) per RFC 7636."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _prune_expired() -> None:
    now = time.monotonic()
    expired = [k for k, v in _PENDING.items() if (now - v.created_at) > PENDING_TTL_SEC]
    for k in expired:
        _PENDING.pop(k, None)


def start_openrouter_pkce(callback_base_url: str) -> dict[str, Any]:
    """Create a pending PKCE session and return the browser authorization URL."""
    state = secrets.token_urlsafe(18)
    verifier, challenge = generate_pkce_pair()
    sep = "&" if "?" in callback_base_url else "?"
    cb_url = f"{callback_base_url}{sep}state={urllib.parse.quote(state, safe='')}"
    with _LOCK:
        _prune_expired()
        _PENDING[state] = _PendingPKCE(
            code_verifier=verifier,
            code_challenge=challenge,
            callback_url=cb_url,
            created_at=time.monotonic(),
        )
    params = urllib.parse.urlencode(
        {
            "callback_url": cb_url,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return {
        "ok": True,
        "state": state,
        "auth_url": f"{OPENROUTER_AUTH_URL}?{params}",
        "callback_url": cb_url,
    }


def exchange_openrouter_code(
    code: str,
    state: str,
    *,
    http_post: Any = None,
) -> tuple[bool, str, str]:
    """Exchange authorization code for a user-scoped OpenRouter API key.

    Returns (ok, api_key_or_empty, message).
    """
    clean_code = str(code or "").strip()
    clean_state = str(state or "").strip()
    if not clean_code:
        return False, "", "Eksik yetkilendirme kodu (code)."

    with _LOCK:
        _prune_expired()
        pending = _PENDING.pop(clean_state, None)
    if pending is None:
        return False, "", "OAuth oturumu bulunamadı veya süresi doldu; lütfen tekrar deneyin."

    payload = {
        "code": clean_code,
        "code_verifier": pending.code_verifier,
        "code_challenge_method": "S256",
    }
    try:
        if http_post is not None:
            resp = http_post(OPENROUTER_KEY_EXCHANGE_URL, json=payload)
        else:
            with httpx.Client(timeout=20.0) as hc:
                resp = hc.post(OPENROUTER_KEY_EXCHANGE_URL, json=payload)
        if resp.status_code >= 400:
            return False, "", f"OpenRouter anahtar değişimi başarısız (HTTP {resp.status_code}): {resp.text[:200]}"
        data = resp.json()
        api_key = str(data.get("key") or "").strip()
        if not api_key:
            return False, "", "OpenRouter yanıtında API anahtarı ('key') bulunamadı."
        return True, api_key, "OpenRouter hesabı başarıyla bağlandı."
    except Exception as exc:
        return False, "", f"OpenRouter bağlantı hatası: {exc}"
