"""Thread-safe MCP (Model Context Protocol) client manager for LocalAI Agent."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client


@dataclass
class MCPToolSpec:
    """Cached metadata for one tool exposed by a connected MCP server."""

    server: str
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class _ServerConn:
    name: str
    session: ClientSession
    stack: AsyncExitStack
    tools: list[MCPToolSpec] = field(default_factory=list)


class MCPManager:
    """Manages stdio, SSE, and Streamable-HTTP MCP servers from sync code."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._conns: dict[str, _ServerConn] = {}
        self._configured: dict[str, dict[str, Any]] = {}
        self._errors: dict[str, str] = {}
        self._state_lock = threading.RLock()
        self._closing = False
        self._devnull = open(os.devnull, "w", encoding="utf-8")

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _run(self, coro: Any, timeout: float = 30.0) -> Any:
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    def register_configs(self, config_paths: list[Path], enable_names: set[str] | None = None) -> list[tuple[str, dict[str, Any]]]:
        """Parse MCP JSON configs into memory without spawning servers; return enabled (name, cfg) entries."""
        to_connect: list[tuple[str, dict[str, Any]]] = []
        with self._state_lock:
            for path in config_paths:
                if not path.exists():
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception as exc:
                    self._errors[str(path)] = f"Config okuma hatası: {exc}"
                    continue
                servers = data.get("mcpServers") or {}
                for name, cfg in servers.items():
                    if not isinstance(cfg, dict):
                        continue
                    self._configured[name] = cfg

            for name, cfg in list(self._configured.items()):
                should_connect = bool(cfg.get("enabled", True))
                if enable_names is not None:
                    should_connect = name in enable_names
                if should_connect and name not in self._conns:
                    to_connect.append((name, dict(cfg)))
        return to_connect

    def connect_servers_parallel(
        self,
        entries: list[tuple[str, dict[str, Any]]],
        *,
        max_workers: int = 6,
        on_server_done: Callable[[str, bool, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> list[tuple[str, bool, str]]:
        """Connect multiple MCP servers concurrently so slow stdio/npx boots don't compound serially."""
        if not entries or self._closing:
            return []
        results: list[tuple[str, bool, str]] = []
        workers = max(1, min(int(max_workers), len(entries)))

        def _connect_one(item: tuple[str, dict[str, Any]]) -> tuple[str, bool, str]:
            name, cfg = item
            if self._closing or (cancel_check and cancel_check()):
                return name, False, f"'{name}' bağlantısı iptal edildi."
            ok, msg = self.connect_server(name, cfg)
            if ok and (self._closing or (cancel_check and cancel_check())):
                self.disconnect_server(name)
                return name, False, f"'{name}' pasif/kapanış nedeniyle durduruldu."
            return name, ok, msg

        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="mcp-boot") as pool:
            futs = [pool.submit(_connect_one, item) for item in entries]
            for fut in as_completed(futs):
                try:
                    name, ok, msg = fut.result()
                except Exception as exc:
                    name, ok, msg = "?", False, str(exc)
                results.append((name, ok, msg))
                if on_server_done is not None:
                    try:
                        on_server_done(name, ok, msg)
                    except Exception:
                        pass
        return results

    def load_configs(self, config_paths: list[Path], enable_names: set[str] | None = None) -> None:
        """Load mcpServers entries from one or more JSON config files and connect enabled ones in parallel."""
        entries = self.register_configs(config_paths, enable_names=enable_names)
        if entries:
            self.connect_servers_parallel(entries)

    def connect_server(self, name: str, cfg: dict[str, Any] | None = None) -> tuple[bool, str]:
        """Connect to a configured or ad-hoc MCP server."""
        if self._closing:
            return False, f"'{name}' bağlanamadı: yönetici kapanıyor."
        with self._state_lock:
            if cfg is None:
                cfg = self._configured.get(name)
            if cfg is None:
                return False, f"'{name}' adlı MCP sunucusu yapılandırmada bulunamadı."
            self._configured[name] = cfg
            existing = self._conns.get(name)
            if existing is not None:
                return True, f"'{name}' zaten bağlı ({len(existing.tools)} araç)."
        try:
            count = self._run(self._connect_async(name, cfg), timeout=45.0)
            with self._state_lock:
                self._errors.pop(name, None)
            return True, f"'{name}' bağlandı ({count} araç)."
        except Exception as exc:
            with self._state_lock:
                self._errors[name] = str(exc)
            return False, f"'{name}' bağlanamadı: {exc}"

    def disconnect_server(self, name: str) -> tuple[bool, str]:
        """Disconnect a running MCP server without removing its config."""
        if name not in self._conns:
            return True, f"'{name}' zaten bağlı değil."
        try:
            self._run(self._disconnect_async(name), timeout=10.0)
            return True, f"'{name}' bağlantısı kesildi."
        except Exception as exc:
            self._conns.pop(name, None)
            return False, f"'{name}' kapatılırken hata: {exc}"

    def reconnect_server(self, name: str) -> tuple[bool, str]:
        """Disconnect and reconnect a server to refresh tools."""
        self.disconnect_server(name)
        return self.connect_server(name)

    def remove_server(self, name: str) -> tuple[bool, str]:
        """Disconnect and remove an MCP server from in-memory configuration."""
        self.disconnect_server(name)
        existed = name in self._configured
        self._configured.pop(name, None)
        self._errors.pop(name, None)
        return existed, f"'{name}' kaldırıldı." if existed else f"'{name}' bulunamadı."

    def export_servers(self) -> dict[str, dict[str, Any]]:
        """Return copy of configured server definitions."""
        with self._state_lock:
            return {k: dict(v) for k, v in self._configured.items()}

    async def _disconnect_async(self, name: str) -> None:
        conn = self._conns.pop(name, None)
        if conn is not None:
            try:
                await conn.stack.aclose()
            except Exception:
                pass

    async def _connect_async(self, name: str, cfg: dict[str, Any]) -> int:
        stack = AsyncExitStack()
        try:
            if cfg.get("command"):
                raw_cmd = str(cfg["command"]).strip()
                resolved_cmd = shutil.which(raw_cmd) or raw_cmd
                merged_env = dict(os.environ)
                for k, v in (cfg.get("env") or {}).items():
                    merged_env[str(k)] = str(v)
                cwd_val = str(cfg["cwd"]).strip() if cfg.get("cwd") else None
                params = StdioServerParameters(
                    command=resolved_cmd,
                    args=[str(a) for a in (cfg.get("args") or [])],
                    env=merged_env,
                    cwd=cwd_val,
                )
                read_s, write_s = await stack.enter_async_context(
                    stdio_client(params, errlog=self._devnull)
                )
            elif cfg.get("url"):
                url = str(cfg["url"]).strip()
                headers = {str(k): str(v) for k, v in (cfg.get("headers") or {}).items()} or None
                transport_type = str(cfg.get("type") or cfg.get("transport") or "").lower()
                if transport_type == "sse":
                    read_s, write_s = await stack.enter_async_context(sse_client(url, headers=headers))
                elif transport_type in ("http", "streamable_http", "streamable-http"):
                    hc = await stack.enter_async_context(create_mcp_http_client(headers=headers)) if headers else None
                    streams = await stack.enter_async_context(streamable_http_client(url, http_client=hc))
                    read_s, write_s = streams[0], streams[1]
                else:
                    try:
                        hc = await stack.enter_async_context(create_mcp_http_client(headers=headers)) if headers else None
                        streams = await stack.enter_async_context(streamable_http_client(url, http_client=hc))
                        read_s, write_s = streams[0], streams[1]
                    except Exception:
                        read_s, write_s = await stack.enter_async_context(sse_client(url, headers=headers))
            else:
                raise ValueError("MCP tanımında 'command' veya 'url' olmalı.")

            session = await stack.enter_async_context(ClientSession(read_s, write_s))
            await asyncio.wait_for(session.initialize(), timeout=30.0)
            listed = await asyncio.wait_for(session.list_tools(), timeout=20.0)
            tools = [
                MCPToolSpec(
                    server=name,
                    name=t.name,
                    description=(t.description or "").strip(),
                    input_schema=dict(
                        getattr(t, "input_schema", None)
                        or getattr(t, "inputSchema", None)
                        or {"type": "object", "properties": {}}
                    ),
                )
                for t in (listed.tools or [])
            ]
            self._conns[name] = _ServerConn(name=name, session=session, stack=stack, tools=tools)
            return len(tools)
        except Exception:
            await stack.aclose()
            raise

    def status_summary(self) -> dict[str, Any]:
        """Return connected, configured-disabled, and errored MCP servers."""
        with self._state_lock:
            return {
                "connected": {k: len(v.tools) for k, v in list(self._conns.items())},
                "configured": list(self._configured.keys()),
                "errors": dict(self._errors),
            }

    def all_tools(self) -> list[MCPToolSpec]:
        items: list[MCPToolSpec] = []
        for conn in list(self._conns.values()):
            items.extend(conn.tools)
        return items

    def search_tools(self, server: str = "", query: str = "", limit: int = 25) -> list[dict[str, Any]]:
        """Search tools across connected MCP servers."""
        q = query.strip().lower()
        srv = server.strip().lower()
        matches: list[dict[str, Any]] = []
        for t in self.all_tools():
            if srv and t.server.lower() != srv:
                continue
            if q and q not in t.server.lower() and q not in t.name.lower() and q not in t.description.lower():
                continue
            matches.append(
                {
                    "server": t.server,
                    "tool": t.name,
                    "description": t.description[:220],
                    "parameters": t.input_schema,
                }
            )
            if len(matches) >= limit:
                break
        return matches

    def direct_openai_tools(self, max_direct: int = 15) -> tuple[list[dict[str, Any]], dict[str, tuple[str, str]]]:
        """Expose MCP tools directly if total count <= max_direct; otherwise rely on meta-bridge."""
        tools = self.all_tools()
        if not tools or len(tools) > max_direct:
            return [], {}
        schemas: list[dict[str, Any]] = []
        mapping: dict[str, tuple[str, str]] = {}
        for t in tools:
            alias = f"mcp__{t.server}__{t.name}".replace("-", "_")[:64]
            mapping[alias] = (t.server, t.name)
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": alias,
                        "description": f"[MCP:{t.server}] {t.description[:280]}",
                        "parameters": t.input_schema,
                    },
                }
            )
        return schemas, mapping

    def call_tool(self, server: str, tool_name: str, arguments: dict[str, Any] | None = None) -> tuple[str, list[tuple[str, str]]]:
        """Invoke an MCP tool and return (text_output, [(mime, base64_data), ...])."""
        conn = self._conns.get(server)
        if conn is None:
            return f"Hata: '{server}' MCP sunucusu bağlı değil. Önce /mcp connect {server} kullan.", []
        try:
            result = self._run(
                self._call_async(conn.session, tool_name, arguments or {}),
                timeout=60.0,
            )
        except Exception as exc:
            return f"MCP araç hatası ({server}/{tool_name}): {exc}", []

        texts: list[str] = []
        images: list[tuple[str, str]] = []
        for block in getattr(result, "content", []) or []:
            btype = getattr(block, "type", "")
            if btype == "text":
                texts.append(getattr(block, "text", ""))
            elif btype == "image":
                mime = getattr(block, "mime_type", None) or getattr(block, "mimeType", "image/png")
                data = getattr(block, "data", "")
                if data:
                    images.append((mime, data))
                    texts.append(f"[MCP görsel döndürdü: {mime}]")
            else:
                texts.append(str(block))

        joined = "\n".join(texts) if texts else "(boş MCP yanıtı)"
        if len(joined) > 12000:
            joined = joined[:12000] + "\n... (12000 karakterde kesildi)"
        if getattr(result, "isError", False):
            return "MCP HATA: " + joined, images
        return joined, images

    async def _call_async(self, session: ClientSession, tool_name: str, arguments: dict[str, Any]) -> Any:
        return await asyncio.wait_for(session.call_tool(tool_name, arguments), timeout=55.0)

    def close(self) -> None:
        """Close all open MCP sessions cleanly."""
        self._closing = True

        async def _close_all() -> None:
            for conn in list(self._conns.values()):
                try:
                    await conn.stack.aclose()
                except Exception:
                    pass
            self._conns.clear()

        try:
            self._run(_close_all(), timeout=5.0)
        except Exception:
            pass
        try:
            self._loop.call_soon_threadsafe(self._loop.stop)
        except Exception:
            pass
        try:
            self._devnull.close()
        except Exception:
            pass
