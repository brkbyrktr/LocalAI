"""Zero-Downtime Blue/Green Reverse-Proxy Supervisor for Self-Upgrading LocalAI Studio."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import httpx
import uvicorn
import websockets
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

import self_dev as sd
import image_gen as ig
from core import paths as core_paths, security as core_sec

PROD_ROOT = core_paths.APP_ROOT
LOGS_DIR = core_paths.LOGS_DIR

HOP_BY_HOP = frozenset({
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
})


def _kill_pid_tree(pid: int) -> None:
    if pid <= 0:
        return
    with contextlib.suppress(Exception):
        core_paths.kill_process_tree(pid, timeout=10.0)


class BlueGreenSupervisor:
    """Manages Blue (8788) / Green (8789) worker slots behind stable public port 8787."""

    def __init__(
        self,
        *,
        public_host: str = "0.0.0.0",
        public_port: int = 8787,
        control_port: int = 8786,
        base_url: str = "http://127.0.0.1:8080/v1",
        no_mcp: bool = False,
        start_passive: bool = False,
    ) -> None:
        self.public_host = public_host
        self.public_port = public_port
        self.control_port = control_port
        self.base_url = base_url
        self.no_mcp = no_mcp
        self.start_passive = start_passive

        self.slots: dict[str, int] = {"blue": 8788, "green": 8789}
        self.active_slot: str = "blue"
        self.workers: dict[str, subprocess.Popen[str]] = {}
        self.active_ws_conns: set[WebSocket] = set()
        self._op_lock = asyncio.Lock()
        self._cutover_task: asyncio.Task[None] | None = None
        self.promote_history: list[dict[str, Any]] = []

    @property
    def active_port(self) -> int:
        return self.slots[self.active_slot]

    def _inactive_slot(self) -> str:
        return "green" if self.active_slot == "blue" else "blue"

    def _spawn_worker(self, slot: str, *, start_passive: bool) -> subprocess.Popen[str]:
        port = self.slots[slot]
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        log_fp = open(LOGS_DIR / f"worker_{slot}.log", "wb")
        env = os.environ.copy()
        env["LOCALAI_BASE_DIR"] = str(PROD_ROOT)
        env["LOCALAI_DATA_DIR"] = str(PROD_ROOT)
        env["LOCALAI_MANAGED_WORKER"] = "1"
        env["LOCALAI_PUBLIC_PORT"] = str(self.public_port)
        env["LOCALAI_SUPERVISOR_URL"] = f"http://127.0.0.1:{self.control_port}"
        env["LOCALAI_SUPERVISOR_PID"] = str(os.getpid())
        env["LOCALAI_SLOT"] = slot

        cmd = [
            sys.executable,
            str(PROD_ROOT / "web_agent.py"),
            "--host", "127.0.0.1",
            "--port", str(port),
            "--no-browser",
            "--base-url", self.base_url,
        ]
        if self.no_mcp:
            cmd.append("--no-mcp")
        if start_passive:
            cmd.append("--start-passive")

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd,
            cwd=str(PROD_ROOT),
            env=env,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
            start_new_session=(sys.platform != "win32"),
        )
        log_fp.close()
        self.workers[slot] = proc
        return proc

    async def _wait_slot_healthy(self, slot: str, timeout_sec: float = 45.0) -> tuple[bool, str]:
        port = self.slots[slot]
        proc = self.workers.get(slot)
        deadline = time.monotonic() + timeout_sec
        log_p = LOGS_DIR / f"worker_{slot}.log"
        async with httpx.AsyncClient(timeout=2.0) as hc:
            while time.monotonic() < deadline:
                if proc is not None and proc.poll() is not None:
                    tail = ""
                    if log_p.is_file():
                        tail = log_p.read_text(encoding="utf-8", errors="replace")[-1200:]
                    return False, f"Slot '{slot}' başlatılırken kapandı (rc={proc.returncode}): {tail}"
                try:
                    r = await hc.get(f"http://127.0.0.1:{port}/api/state")
                    if r.status_code == 200 and r.json().get("conversation_id"):
                        return True, "ok"
                except Exception:
                    pass
                await asyncio.sleep(0.35)
        tail = ""
        if log_p.is_file():
            tail = log_p.read_text(encoding="utf-8", errors="replace")[-1200:].strip()
        suffix = f"\nSon log:\n{tail}" if tail else ""
        return False, f"Slot '{slot}' {timeout_sec}sn içinde yanıt vermedi.{suffix}"

    async def _clear_stale_slot_ports(self) -> None:
        """Terminate orphaned worker processes left on 8788/8789 from an earlier unclean shutdown."""
        if sys.platform != "win32":
            return
        ports_csv = ",".join(str(p) for p in self.slots.values())
        ps_cmd = (
            f"Get-NetTCPConnection -LocalPort {ports_csv} -State Listen -ErrorAction SilentlyContinue "
            "| ForEach-Object { $_.OwningProcess }"
        )
        with contextlib.suppress(Exception):
            shell_prefix = core_paths.find_shell_command()
            out = subprocess.check_output(
                [*shell_prefix, ps_cmd],
                text=True,
                timeout=4,
                creationflags=core_paths.NO_WINDOW_FLAG,
            )
            for tok in out.split():
                if tok.isdigit() and int(tok) > 0 and int(tok) != os.getpid():
                    _kill_pid_tree(int(tok))
        for p in self.slots.values():
            await self._wait_port_free(p, timeout_sec=4.0)

    async def start_initial(self) -> None:
        await self._clear_stale_slot_ports()
        self._spawn_worker(self.active_slot, start_passive=self.start_passive)
        ok, msg = await self._wait_slot_healthy(self.active_slot, timeout_sec=45.0)
        if not ok:
            raise RuntimeError(msg)

    async def _force_close_proxied_ws(self) -> None:
        for ws in list(self.active_ws_conns):
            with contextlib.suppress(Exception):
                await ws.close(code=1012, reason="Slot updated")

    async def _cutover_and_retire(self, old_slot: str, new_slot: str, delay_sec: float = 1.6) -> None:
        """Wait for old worker turn to finish saving, sync new slot from disk, then switch traffic atomically."""
        old_port = self.slots[old_slot]
        new_port = self.slots[new_slot]
        # Give active turn up to 10s to finish emitting final summary & saving conversation cleanly
        async with httpx.AsyncClient(timeout=3.0) as hc:
            deadline = time.monotonic() + max(delay_sec, 10.0)
            await asyncio.sleep(0.5)
            while time.monotonic() < deadline:
                still_running = False
                with contextlib.suppress(Exception):
                    r = await hc.get(f"http://127.0.0.1:{old_port}/api/state")
                    if r.status_code == 200:
                        still_running = bool(r.json().get("running", False))
                if not still_running:
                    break
                await asyncio.sleep(0.45)

            with contextlib.suppress(Exception):
                await hc.post(f"http://127.0.0.1:{new_port}/_internal/reload_state")

        self.active_slot = new_slot
        await self._force_close_proxied_ws()
        await asyncio.sleep(1.2)
        old_proc = self.workers.pop(old_slot, None)
        if old_proc is not None and old_proc.poll() is None:
            _kill_pid_tree(old_proc.pid)

    async def _query_passive_flag(self, port: int) -> bool:
        async with httpx.AsyncClient(timeout=2.5) as hc:
            with contextlib.suppress(Exception):
                r = await hc.get(f"http://127.0.0.1:{port}/api/state")
                if r.status_code == 200:
                    return bool(r.json().get("passive_mode", False))
        return False

    async def _wait_port_free(self, port: int, timeout_sec: float = 8.0) -> bool:
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            try:
                _r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), timeout=0.3)
                w.close()
                with contextlib.suppress(Exception):
                    await w.wait_closed()
                await asyncio.sleep(0.25)
            except Exception:
                return True
        return False

    async def _retire_and_free_slot(self, slot: str) -> None:
        if self._cutover_task is not None and not self._cutover_task.done():
            with contextlib.suppress(Exception):
                await self._cutover_task
        old_cand = self.workers.pop(slot, None)
        if old_cand is not None and old_cand.poll() is None:
            _kill_pid_tree(old_cand.pid)
        await self._wait_port_free(self.slots[slot], timeout_sec=8.0)

    async def promote_staging(self, summary: str = "") -> dict[str, Any]:
        async with self._op_lock:
            ok_hash, hash_or_err = sd.verify_staging_hash_passed()
            if not ok_hash:
                return {"ok": False, "error": hash_or_err}

            old_slot = self.active_slot
            new_slot = self._inactive_slot()
            was_passive = await self._query_passive_flag(self.slots[old_slot])

            await self._retire_and_free_slot(new_slot)
            snap_dir = sd.create_prod_snapshot(note=summary or "self_promote_update")
            try:
                copied = sd.copy_managed_tree(sd.STAGING_DIR, PROD_ROOT, clean_dirs=True)
            except Exception as exc:
                sd.copy_managed_tree(snap_dir, PROD_ROOT, clean_dirs=True)
                return {"ok": False, "rolled_back": True, "error": f"Dosya kopyalama hatası (geri alındı): {exc}"}

            self._spawn_worker(new_slot, start_passive=was_passive)
            healthy, err_msg = await self._wait_slot_healthy(new_slot, timeout_sec=25.0)
            if not healthy:
                failed_proc = self.workers.pop(new_slot, None)
                if failed_proc is not None and failed_proc.poll() is None:
                    _kill_pid_tree(failed_proc.pid)
                sd.copy_managed_tree(snap_dir, PROD_ROOT, clean_dirs=True)
                return {
                    "ok": False,
                    "rolled_back": True,
                    "snapshot": snap_dir.name,
                    "error": f"Yeni aday slot açılamadığı için eski sürüme otomatik geri dönüldü:\n{err_msg}",
                }

            rec = {
                "ts": int(time.time()),
                "from_slot": old_slot,
                "to_slot": new_slot,
                "snapshot": snap_dir.name,
                "hash": hash_or_err[:12],
                "copied": len(copied),
                "summary": summary[:200],
            }
            self.promote_history.append(rec)
            self._cutover_task = asyncio.create_task(self._cutover_and_retire(old_slot, new_slot, delay_sec=1.6))
            return {
                "ok": True,
                "promoted_to": new_slot,
                "port": self.slots[new_slot],
                "snapshot": snap_dir.name,
                "copied": len(copied),
                "cutover_scheduled": True,
            }

    async def rollback(self, snapshot_id: str = "") -> dict[str, Any]:
        async with self._op_lock:
            snaps = sd.list_snapshots()
            if not snaps:
                return {"ok": False, "error": "Geri dönülecek snapshot bulunamadı."}
            target = next((s for s in snaps if s["id"] == snapshot_id), snaps[0]) if snapshot_id else snaps[0]
            snap_dir = sd.SNAPSHOTS_DIR / target["id"]
            if not snap_dir.is_dir():
                return {"ok": False, "error": f"Snapshot klasörü bulunamadı: {target['id']}"}

            old_slot = self.active_slot
            new_slot = self._inactive_slot()
            was_passive = await self._query_passive_flag(self.slots[old_slot])

            await self._retire_and_free_slot(new_slot)
            copied = sd.copy_managed_tree(snap_dir, PROD_ROOT, clean_dirs=True)
            sd.copy_managed_tree(snap_dir, sd.STAGING_DIR, clean_dirs=True)

            self._spawn_worker(new_slot, start_passive=was_passive)
            healthy, err_msg = await self._wait_slot_healthy(new_slot, timeout_sec=25.0)
            if not healthy:
                failed_proc = self.workers.pop(new_slot, None)
                if failed_proc is not None and failed_proc.poll() is None:
                    _kill_pid_tree(failed_proc.pid)
                return {"ok": False, "error": f"Geri alma başarısız: {err_msg}"}

            self._cutover_task = asyncio.create_task(self._cutover_and_retire(old_slot, new_slot, delay_sec=1.2))
            return {"ok": True, "rolled_back_to": target["id"], "slot": new_slot, "copied": len(copied)}

    def shutdown_all(self) -> None:
        for slot, proc in list(self.workers.items()):
            if proc.poll() is None:
                _kill_pid_tree(proc.pid)
        self.workers.clear()
        # Also sweep any re-parented worker processes still bound to slot ports (uv venv trampolines)
        if sys.platform == "win32":
            ports_csv = ",".join(str(p) for p in self.slots.values())
            ps_cmd = (
                f"Get-NetTCPConnection -LocalPort {ports_csv} -State Listen -ErrorAction SilentlyContinue "
                "| ForEach-Object { $_.OwningProcess }"
            )
            with contextlib.suppress(Exception):
                out = subprocess.check_output(
                    [*core_paths.find_shell_command(), ps_cmd],
                    text=True,
                    timeout=3,
                    creationflags=core_paths.NO_WINDOW_FLAG,
                )
                for tok in out.split():
                    if tok.isdigit() and int(tok) > 0 and int(tok) != os.getpid():
                        _kill_pid_tree(int(tok))
        with contextlib.suppress(Exception):
            ig.stop_comfyui()
        with contextlib.suppress(Exception):
            import music_gen as mg
            mg.stop_server()


def build_proxy_app(sup: BlueGreenSupervisor) -> Starlette:
    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(300.0, connect=8.0),
        limits=httpx.Limits(max_connections=128, max_keepalive_connections=32),
    )

    async def proxy_http(request: Request) -> Response:
        target_port = sup.active_port
        qs = f"?{request.url.query}" if request.url.query else ""
        url = f"http://127.0.0.1:{target_port}{request.url.path}{qs}"
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP}
        body = await request.body()

        for attempt in range(2):
            try:
                req = http_client.build_request(request.method, url, headers=headers, content=body)
                upstream = await http_client.send(req, stream=True)
                resp_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP}

                async def _stream():
                    try:
                        async for chunk in upstream.aiter_raw():
                            yield chunk
                    except (httpx.HTTPError, OSError, ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
                        pass
                    finally:
                        with contextlib.suppress(Exception):
                            await upstream.aclose()

                return StreamingResponse(
                    _stream(),
                    status_code=upstream.status_code,
                    headers=resp_headers,
                )
            except (httpx.HTTPError, OSError, ConnectionResetError):
                if attempt == 0:
                    await asyncio.sleep(0.35)
                    url = f"http://127.0.0.1:{sup.active_port}{request.url.path}{qs}"
                    continue
                return JSONResponse({"ok": False, "error": "Worker geçici olarak meşgul; yeniden bağlanılıyor..."}, status_code=503)

    async def proxy_ws(websocket: WebSocket) -> None:
        allowed_ws = ("/ws/agent", "/ws/voice", "/ws/dictate", "/ws/terminal", "/ws/ide", "/ws/lsp")
        ws_path = websocket.url.path if websocket.url.path in allowed_ws else "/ws/agent"
        qs = f"?{websocket.url.query}" if websocket.url.query else ""
        await websocket.accept()
        sup.active_ws_conns.add(websocket)
        target_ws_url = f"ws://127.0.0.1:{sup.active_port}{ws_path}{qs}"
        try:
            async with websockets.connect(
                target_ws_url,
                max_size=16 * 1024 * 1024,
                open_timeout=10,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=3,
            ) as upstream_ws:
                async def _c2s() -> None:
                    try:
                        while True:
                            msg = await websocket.receive()
                            if msg.get("type") == "websocket.disconnect":
                                break
                            if "text" in msg and msg["text"] is not None:
                                await upstream_ws.send(msg["text"])
                            elif "bytes" in msg and msg["bytes"] is not None:
                                await upstream_ws.send(msg["bytes"])
                    except (WebSocketDisconnect, ConnectionResetError, OSError, asyncio.CancelledError, Exception):
                        pass

                async def _s2c() -> None:
                    try:
                        async for raw in upstream_ws:
                            if isinstance(raw, bytes):
                                await websocket.send_bytes(raw)
                            else:
                                await websocket.send_text(raw)
                    except (WebSocketDisconnect, ConnectionResetError, OSError, asyncio.CancelledError, Exception):
                        pass

                t1 = asyncio.create_task(_c2s())
                t2 = asyncio.create_task(_s2c())
                _done, pending = await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
                for p in pending:
                    p.cancel()
                    with contextlib.suppress(Exception, asyncio.CancelledError):
                        await p
        except (WebSocketDisconnect, ConnectionResetError, OSError, Exception):
            pass
        finally:
            sup.active_ws_conns.discard(websocket)
            with contextlib.suppress(Exception):
                await websocket.close()

    @contextlib.asynccontextmanager
    async def proxy_lifespan(_app: Starlette):
        try:
            yield
        finally:
            await http_client.aclose()

    return Starlette(
        routes=[
            WebSocketRoute("/ws/agent", proxy_ws),
            WebSocketRoute("/ws/voice", proxy_ws),
            WebSocketRoute("/ws/dictate", proxy_ws),
            WebSocketRoute("/ws/terminal", proxy_ws),
            WebSocketRoute("/ws/ide", proxy_ws),
            WebSocketRoute("/ws/lsp", proxy_ws),
            Route("/{path:path}", proxy_http, methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"]),
            Route("/", proxy_http, methods=["GET", "POST", "HEAD"]),
        ],
        lifespan=proxy_lifespan,
    )


def build_control_app(sup: BlueGreenSupervisor, on_shutdown: Any = None) -> Starlette:
    async def ctrl_status(_req: Request) -> JSONResponse:
        return JSONResponse({
            "ok": True,
            "supervisor_pid": os.getpid(),
            "active_slot": sup.active_slot,
            "active_port": sup.active_port,
            "public_port": sup.public_port,
            "snapshots": sd.list_snapshots()[:5],
            "history": sup.promote_history[-10:],
        })

    async def ctrl_promote(req: Request) -> JSONResponse:
        try:
            body = await req.json()
        except Exception:
            body = {}
        res = await sup.promote_staging(summary=str(body.get("summary") or ""))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def ctrl_rollback(req: Request) -> JSONResponse:
        try:
            body = await req.json()
        except Exception:
            body = {}
        res = await sup.rollback(snapshot_id=str(body.get("snapshot_id") or ""))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def ctrl_shutdown(_req: Request) -> JSONResponse:
        if on_shutdown is not None:
            async def _deferred() -> None:
                await asyncio.sleep(0.15)
                on_shutdown()
            asyncio.create_task(_deferred())
            return JSONResponse({"ok": True, "stopping": True})
        return JSONResponse({"ok": False, "error": "Shutdown handler bağlı değil."}, status_code=501)

    return Starlette(
        routes=[
            Route("/control/status", ctrl_status, methods=["GET"]),
            Route("/control/promote", ctrl_promote, methods=["POST"]),
            Route("/control/rollback", ctrl_rollback, methods=["POST"]),
            Route("/control/shutdown", ctrl_shutdown, methods=["POST"]),
        ]
    )


def _install_win_loop_exception_filter() -> None:
    if sys.platform != "win32":
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    orig_handler = loop.get_exception_handler()

    def _handler(lp: asyncio.AbstractEventLoop, ctx: dict[str, Any]) -> None:
        exc = ctx.get("exception")
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            winerr = getattr(exc, "winerror", None)
            if (
                winerr in (10054, 10053, 995)
                or "_ProactorBasePipeTransport" in str(ctx.get("message", ""))
                or "_call_connection_lost" in str(ctx.get("handle", ""))
            ):
                return
        if orig_handler is not None:
            orig_handler(lp, ctx)
        else:
            lp.default_exception_handler(ctx)

    loop.set_exception_handler(_handler)


async def _serve_supervisor(sup: BlueGreenSupervisor) -> None:
    _install_win_loop_exception_filter()
    await sup.start_initial()
    pub_srv = uvicorn.Server(uvicorn.Config(build_proxy_app(sup), host=sup.public_host, port=sup.public_port, log_level="warning"))

    def _request_exit() -> None:
        pub_srv.should_exit = True
        ctrl_srv.should_exit = True

    ctrl_srv = uvicorn.Server(
        uvicorn.Config(
            build_control_app(sup, on_shutdown=_request_exit),
            host="127.0.0.1",
            port=sup.control_port,
            log_level="warning",
        )
    )
    try:
        await asyncio.gather(pub_srv.serve(), ctrl_srv.serve())
    finally:
        sup.shutdown_all()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            with contextlib.suppress(Exception):
                stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="LocalAI Blue/Green Supervisor (Zero-Downtime Self-Upgrade Proxy)")
    parser.add_argument("--host", default=core_sec.default_bind_host())
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--control-port", type=int, default=8786)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-mcp", action="store_true")
    parser.add_argument("--start-passive", action="store_true")
    parser.add_argument("--base-url", default=os.environ.get("LOCALAI_BASE_URL", "http://127.0.0.1:8080/v1"))
    args = parser.parse_args()

    sup = BlueGreenSupervisor(
        public_host=args.host,
        public_port=args.port,
        control_port=args.control_port,
        base_url=args.base_url,
        no_mcp=args.no_mcp,
        start_passive=args.start_passive,
    )
    print(f"LocalAI Supervisor -> http://127.0.0.1:{args.port} (Blue/Green 8788<->8789, ctrl=127.0.0.1:{args.control_port}, passive={args.start_passive})", flush=True)
    if not args.no_browser:
        import threading
        import webbrowser
        threading.Timer(1.3, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}")).start()

    try:
        if sys.platform == "win32":
            asyncio.run(_serve_supervisor(sup), loop_factory=asyncio.SelectorEventLoop)
        else:
            asyncio.run(_serve_supervisor(sup))
    except KeyboardInterrupt:
        pass
    finally:
        sup.shutdown_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
