from __future__ import annotations

import asyncio
import json
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from core import paths, security


def _call_asgi(app, scope, body: bytes = b""):
    messages = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(msg):
        messages.append(msg)

    asyncio.run(app(scope, receive, send))
    start = next(m for m in messages if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    hdrs = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in start["headers"]}
    return start["status"], hdrs, data


def test_atomic_write_json(tmp_path: Path):
    target = tmp_path / "nested" / "state.json"
    paths.atomic_write_json(target, {"hello": "dünya", "n": 42})
    assert json.loads(target.read_text(encoding="utf-8")) == {"hello": "dünya", "n": 42}
    leftovers = list(target.parent.glob("*.tmp"))
    assert leftovers == []


def test_shell_command_available():
    cmd = paths.find_shell_command()
    assert isinstance(cmd, list) and len(cmd) >= 2


def test_origin_policy():
    assert security.is_origin_allowed("http://127.0.0.1:8787", lan_enabled=False)
    assert security.is_origin_allowed("http://localhost:3000", lan_enabled=False)
    assert not security.is_origin_allowed("https://evil.example", lan_enabled=False)
    assert not security.is_origin_allowed("null", lan_enabled=False)
    assert not security.is_origin_allowed("http://192.168.1.50:8787", lan_enabled=False)
    assert security.is_origin_allowed("http://192.168.1.50:8787", lan_enabled=True)


def test_security_middleware_cors_and_lan_auth(tmp_path: Path):
    cfg_path = tmp_path / "security_config.json"
    security.save_security_config(
        {"lan_enabled": True, "lan_require_token": True, "lan_token": "secret123", "allowed_roots": []},
        cfg_path,
    )

    async def echo(req: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "loopback": bool(getattr(req.state, "is_loopback", False))})

    app = Starlette(routes=[Route("/api/state", echo), Route("/api/ping", echo), Route("/_internal/reload", echo)])
    wrapped = security.SecurityMiddleware(app, config_path=cfg_path)

    # 1. Evil origin blocked even from loopback
    st, _, _ = _call_asgi(wrapped, {
        "type": "http", "method": "GET", "path": "/api/state", "query_string": b"",
        "headers": [(b"origin", b"https://evil.example")], "client": ("127.0.0.1", 5000),
    })
    assert st == 403

    # 2. Loopback allowed without token
    st, hdrs, body = _call_asgi(wrapped, {
        "type": "http", "method": "GET", "path": "/api/state", "query_string": b"",
        "headers": [(b"origin", b"http://127.0.0.1:8787")], "client": ("127.0.0.1", 5000),
    })
    assert st == 200 and json.loads(body)["loopback"] is True
    assert hdrs.get("access-control-allow-origin") == "http://127.0.0.1:8787"

    # 3. LAN without token rejected with 401
    st, _, _ = _call_asgi(wrapped, {
        "type": "http", "method": "GET", "path": "/api/state", "query_string": b"",
        "headers": [], "client": ("192.168.1.44", 5000),
    })
    assert st == 401

    # 4. LAN with valid Bearer token allowed
    st, _, body = _call_asgi(wrapped, {
        "type": "http", "method": "GET", "path": "/api/state", "query_string": b"",
        "headers": [(b"authorization", b"Bearer secret123")], "client": ("192.168.1.44", 5000),
    })
    assert st == 200 and json.loads(body)["loopback"] is False

    # 5. Internal endpoint always blocked on LAN even with token
    st, _, _ = _call_asgi(wrapped, {
        "type": "http", "method": "POST", "path": "/_internal/reload", "query_string": b"",
        "headers": [(b"authorization", b"Bearer secret123")], "client": ("192.168.1.44", 5000),
    })
    assert st == 403

    # 6. Public ping allowed on LAN without token
    st, _, _ = _call_asgi(wrapped, {
        "type": "http", "method": "GET", "path": "/api/ping", "query_string": b"",
        "headers": [], "client": ("192.168.1.44", 5000),
    })
    assert st == 200


def test_remote_path_restriction(tmp_path: Path):
    ws = tmp_path / "workspace"
    extra = tmp_path / "shared"
    secret = tmp_path / "private"
    for d in (ws, extra, secret):
        d.mkdir()
    assert security.is_path_allowed_for_remote(ws / "src", ws, [str(extra)])
    assert security.is_path_allowed_for_remote(extra / "doc.md", ws, [str(extra)])
    assert not security.is_path_allowed_for_remote(secret, ws, [str(extra)])
