"""Localhost-first security config, strict CORS, and LAN pairing token middleware."""

from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import urllib.parse
from pathlib import Path
from typing import Any

from core import paths

PUBLIC_PATHS = frozenset({
    "/",
    "/api/ping",
    "/manifest.webmanifest",
    "/apple-touch-icon.png",
    "/favicon.ico",
})
PUBLIC_PREFIXES = ("/static/",)

DEFAULT_SECURITY_CONFIG: dict[str, Any] = {
    "lan_enabled": False,
    "lan_require_token": True,
    "lan_token": "",
    "allowed_roots": [],
}

_CFG_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}


def load_security_config(path: Path | None = None) -> dict[str, Any]:
    fp = path or paths.SECURITY_CONFIG_FILE
    key = str(fp)
    if fp.is_file():
        try:
            st = fp.stat()
            sig = (st.st_mtime_ns, st.st_size)
            hit = _CFG_CACHE.get(key)
            if hit is not None and hit[0] == sig:
                return dict(hit[1])
        except OSError:
            sig = (0, 0)
    else:
        return dict(DEFAULT_SECURITY_CONFIG)
    cfg = dict(DEFAULT_SECURITY_CONFIG)
    try:
        raw = json.loads(fp.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    cfg["lan_enabled"] = bool(cfg.get("lan_enabled", False))
    cfg["lan_require_token"] = bool(cfg.get("lan_require_token", True))
    cfg["lan_token"] = str(cfg.get("lan_token") or "")
    roots = cfg.get("allowed_roots")
    cfg["allowed_roots"] = [str(r) for r in roots if str(r).strip()] if isinstance(roots, list) else []
    _CFG_CACHE[key] = (sig, dict(cfg))
    return cfg


def save_security_config(cfg: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    fp = path or paths.SECURITY_CONFIG_FILE
    clean = {
        "lan_enabled": bool(cfg.get("lan_enabled", False)),
        "lan_require_token": bool(cfg.get("lan_require_token", True)),
        "lan_token": str(cfg.get("lan_token") or ""),
        "allowed_roots": [str(r).strip() for r in (cfg.get("allowed_roots") or []) if str(r).strip()],
    }
    if clean["lan_enabled"] and clean["lan_require_token"] and not clean["lan_token"]:
        clean["lan_token"] = generate_lan_token()
    paths.atomic_write_json(fp, clean)
    _CFG_CACHE.pop(str(fp), None)
    return clean


def generate_lan_token() -> str:
    return secrets.token_urlsafe(32)


def ensure_lan_token(path: Path | None = None) -> str:
    cfg = load_security_config(path)
    if not cfg["lan_token"]:
        cfg["lan_token"] = generate_lan_token()
        save_security_config(cfg, path)
    return cfg["lan_token"]


def default_bind_host(path: Path | None = None) -> str:
    cfg = load_security_config(path)
    return "0.0.0.0" if cfg["lan_enabled"] else "127.0.0.1"


def is_loopback_ip(host: str | None) -> bool:
    if not host:
        return False
    h = host.strip().lower()
    if h in ("localhost", "127.0.0.1", "::1"):
        return True
    if h.startswith("::ffff:"):
        h = h[7:]
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def is_private_lan_ip(host: str | None) -> bool:
    if not host:
        return False
    h = host.strip().lower()
    if h.startswith("::ffff:"):
        h = h[7:]
    try:
        ip = ipaddress.ip_address(h)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return h == "localhost"


def is_origin_allowed(origin: str, *, lan_enabled: bool = False) -> bool:
    """Validate browser Origin strictly against loopback (and private LAN when lan_enabled)."""
    clean = (origin or "").strip()
    if not clean:
        return True
    if clean.lower() == "null":
        # Local file:// or sandboxed frames are rejected for safety
        return False
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in ("http", "https"):
        return False
    hostname = parsed.hostname or ""
    if is_loopback_ip(hostname):
        return True
    if lan_enabled and is_private_lan_ip(hostname):
        return True
    return False


def _header_map(raw_headers: list[tuple[bytes, bytes]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in raw_headers:
        out[k.decode("latin-1").lower()] = v.decode("latin-1")
    return out


def extract_token(headers: dict[str, str], query_string: bytes) -> str:
    auth = headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        tok = auth[7:].strip()
        if tok:
            return tok
    alt = (headers.get("x-localai-token") or "").strip()
    if alt:
        return alt
    if query_string:
        qs = urllib.parse.parse_qs(query_string.decode("latin-1", errors="ignore"))
        vals = qs.get("token")
        if vals and vals[0].strip():
            return vals[0].strip()
    cookie_hdr = headers.get("cookie") or ""
    if "localai_token=" in cookie_hdr:
        for part in cookie_hdr.split(";"):
            k, sep, v = part.strip().partition("=")
            if sep and k == "localai_token" and v.strip():
                return urllib.parse.unquote(v.strip())
    return ""


def verify_token(provided: str, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def is_path_allowed_for_remote(target: Path, workspace: Path, extra_roots: list[str]) -> bool:
    """Restrict remote/LAN directory browsing strictly to workspace and explicitly allowed roots."""
    try:
        resolved = target.resolve()
        ws = workspace.resolve()
        if resolved.is_relative_to(ws):
            return True
        for raw in extra_roots:
            rp = Path(raw).resolve()
            if resolved.is_relative_to(rp):
                return True
    except Exception:
        return False
    return False


class SecurityMiddleware:
    """ASGI middleware enforcing strict Origin/CORS and LAN Bearer token authentication."""

    def __init__(self, app: Any, *, config_path: Path | None = None) -> None:
        self.app = app
        self.config_path = config_path

    def _is_public_path(self, path: str) -> bool:
        if path in PUBLIC_PATHS:
            return True
        return any(path.startswith(pfx) for pfx in PUBLIC_PREFIXES)

    async def _send_json_error(self, send: Any, status: int, message: str, origin: str = "", allow_cors: bool = False) -> None:
        body = json.dumps({"ok": False, "error": message}, ensure_ascii=False).encode("utf-8")
        headers: list[tuple[bytes, bytes]] = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"cache-control", b"no-store"),
        ]
        if allow_cors and origin:
            headers.append((b"access-control-allow-origin", origin.encode("latin-1")))
            headers.append((b"vary", b"Origin"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        stype = scope.get("type")
        if stype not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        cfg = load_security_config(self.config_path)
        lan_enabled = cfg["lan_enabled"]
        require_token = cfg["lan_require_token"]
        expected_token = cfg["lan_token"]

        headers = _header_map(scope.get("headers") or [])
        origin = headers.get("origin", "")
        client = scope.get("client")
        client_ip = client[0] if (client and len(client) > 0) else ""
        path = str(scope.get("path") or "/")
        method = str(scope.get("method") or "GET").upper()
        loopback = is_loopback_ip(client_ip)

        # 1. Strict Origin check (blocks malicious web pages from attacking localhost or LAN)
        origin_ok = is_origin_allowed(origin, lan_enabled=lan_enabled)
        if origin and not origin_ok:
            if stype == "websocket":
                await send({"type": "websocket.close", "code": 4403})
            else:
                await self._send_json_error(send, 403, "Origin reddedildi (CORS güvenlik politikası).")
            return

        # 2. Handle CORS preflight without auth leak
        if stype == "http" and method == "OPTIONS":
            resp_headers: list[tuple[bytes, bytes]] = [
                (b"access-control-allow-methods", b"GET, POST, PUT, DELETE, PATCH, OPTIONS"),
                (b"access-control-allow-headers", b"Content-Type, Authorization, X-LocalAI-Token"),
                (b"access-control-max-age", b"600"),
                (b"content-length", b"0"),
            ]
            if origin and origin_ok:
                resp_headers.append((b"access-control-allow-origin", origin.encode("latin-1")))
                resp_headers.append((b"vary", b"Origin"))
            await send({"type": "http.response.start", "status": 204, "headers": resp_headers})
            await send({"type": "http.response.body", "body": b""})
            return

        # 3. Internal endpoints strictly loopback-only
        if path.startswith("/_internal/") and not loopback:
            if stype == "websocket":
                await send({"type": "websocket.close", "code": 4403})
            else:
                await self._send_json_error(send, 403, "Dahili uç nokta yalnızca localhost üzerinden erişilebilir.")
            return

        # 4. Require token for non-loopback clients when enabled (except static/index/ping)
        if not loopback and not self._is_public_path(path):
            if require_token:
                if not expected_token:
                    expected_token = ensure_lan_token(self.config_path)
                provided = extract_token(headers, scope.get("query_string") or b"")
                if not verify_token(provided, expected_token):
                    if stype == "websocket":
                        await send({"type": "websocket.close", "code": 4401})
                    else:
                        await self._send_json_error(
                            send,
                            401,
                            "Yetkisiz erişim: Geçerli eşleştirme token'ı (Authorization: Bearer ...) gerekli.",
                            origin=origin,
                            allow_cors=bool(origin and origin_ok),
                        )
                    return

        # Mark request scope so endpoints (e.g., /api/fs/list, /api/security) know loopback trust status
        state = scope.setdefault("state", {})
        state["is_loopback"] = loopback
        state["lan_enabled"] = lan_enabled

        if stype == "websocket" or not origin:
            await self.app(scope, receive, send)
            return

        async def _send_with_cors(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start" and origin and origin_ok:
                hdrs = [
                    (k, v)
                    for k, v in (message.get("headers") or [])
                    if k.lower() not in (b"access-control-allow-origin", b"vary")
                ]
                hdrs.append((b"access-control-allow-origin", origin.encode("latin-1")))
                hdrs.append((b"vary", b"Origin"))
                message["headers"] = hdrs
            await send(message)

        await self.app(scope, receive, _send_with_cors)
