"""Starlette HTTP and WebSocket route bundle for LocalAI Studio IDE Mode."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any, Callable

from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from core import (
    ide_ai,
    ide_extensions,
    ide_git,
    ide_lsp,
    ide_terminal,
    ide_workspace,
    tools_code as tc,
)


def _require_loopback(request: Any) -> JSONResponse | None:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse(
            {"ok": False, "error": "Bu IDE işlemi yalnızca yerel bilgisayardan yapılabilir."},
            status_code=403,
        )
    return None


def _root(sess: Any) -> Path:
    tp = Path(sess.target_path).resolve()
    return tp


def _root_dir(sess: Any) -> Path:
    tp = _root(sess)
    return tp.parent if tp.is_file() else tp


def attach_ide_services(sess: Any) -> None:
    """Attach lazy-friendly IDE managers directly onto AgentSession."""
    sess.ide_checkpoints = ide_workspace.CheckpointManager()
    sess.ide_ws_clients: set[WebSocket] = set()

    def _broadcast_ide(payload: dict[str, Any]) -> None:
        loop = getattr(sess, "loop", None)
        if not loop or not sess.ide_ws_clients:
            return
        msg = json.dumps(payload, ensure_ascii=False)
        for ws in list(sess.ide_ws_clients):
            try:
                asyncio.run_coroutine_threadsafe(ws.send_text(msg), loop)
            except Exception:
                pass

    sess.broadcast_ide = _broadcast_ide

    def _on_fs_change(rels: list[str]) -> None:
        _broadcast_ide({"type": "fs_change", "files": rels})

    def _on_term_url(sid: str, url: str) -> None:
        _broadcast_ide({"type": "preview_url", "sid": sid, "url": url})

    sess.ide_watcher = ide_workspace.WorkspaceWatcher(on_change=_on_fs_change)
    sess.ide_terminals = ide_terminal.TerminalManager(on_url=_on_term_url)
    try:
        sess.ide_watcher.watch(_root_dir(sess))
    except Exception:
        pass


def close_ide_services(sess: Any) -> None:
    if getattr(sess, "ide_watcher", None) is not None:
        sess.ide_watcher.stop()
    if getattr(sess, "ide_terminals", None) is not None:
        sess.ide_terminals.close_all()


def build_ide_routes(get_session: Callable[[], Any]) -> list[Any]:
    # --- Config ---
    async def api_ide_config_get(_req: Any) -> JSONResponse:
        return JSONResponse({"ok": True, "config": ide_workspace.load_ide_config()})

    async def api_ide_config_post(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        cfg = ide_workspace.save_ide_config(body if isinstance(body, dict) else {})
        return JSONResponse({"ok": True, "config": cfg})

    # --- Workspace & Files ---
    async def api_ide_tree(request: Any) -> JSONResponse:
        sess = get_session()
        rel = str(request.query_params.get("path") or "")
        show_ign = str(request.query_params.get("show_ignored") or "") in ("1", "true")
        res = await asyncio.to_thread(ide_workspace.list_tree, _root(sess), rel, show_ignored=show_ign)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_files_index(_req: Any) -> JSONResponse:
        sess = get_session()
        items = await asyncio.to_thread(ide_workspace.list_files_index, _root(sess))
        return JSONResponse({"ok": True, "files": items})

    async def api_ide_file_get(request: Any) -> JSONResponse:
        sess = get_session()
        p = str(request.query_params.get("path") or "")
        res = await asyncio.to_thread(ide_workspace.read_ide_file, _root(sess), p)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_file_save(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        p = str(body.get("path") or "")
        content = str(body.get("content") or "")
        eol = str(body.get("eol") or "LF")
        bom = bool(body.get("bom", False))
        try:
            res = await asyncio.to_thread(ide_workspace.write_ide_file, _root(sess), p, content, eol=eol, bom=bom)
            sess.broadcast_ide({"type": "file_saved", "rel": res.get("rel"), "diagnostics": res.get("diagnostics") or ""})
            return JSONResponse(res)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_entry_create(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        try:
            res = await asyncio.to_thread(
                ide_workspace.create_entry, _root_dir(sess), str(body.get("path") or ""), is_dir=bool(body.get("is_dir", False))
            )
            return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_entry_rename(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        try:
            res = await asyncio.to_thread(
                ide_workspace.rename_entry, _root_dir(sess), str(body.get("path") or ""), str(body.get("new_name") or "")
            )
            return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_entry_move(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        try:
            res = await asyncio.to_thread(
                ide_workspace.move_entry, _root_dir(sess), str(body.get("src") or ""), str(body.get("dst_dir") or "")
            )
            return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_entry_dup(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        try:
            res = await asyncio.to_thread(ide_workspace.duplicate_entry, _root_dir(sess), str(body.get("path") or ""))
            return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_entry_delete(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        raw_p = str(request.query_params.get("path") or "")
        if not raw_p:
            try:
                body = await request.json()
                raw_p = str(body.get("path") or "")
            except Exception:
                pass
        try:
            res = await asyncio.to_thread(ide_workspace.delete_entry, _root_dir(sess), raw_p)
            return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_reveal(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        try:
            res = await asyncio.to_thread(ide_workspace.reveal_in_explorer, _root_dir(sess), str(body.get("path") or ""))
            return JSONResponse(res)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    # --- Search / Replace ---
    async def api_ide_search(request: Any) -> JSONResponse:
        sess = get_session()
        qp = request.query_params
        res = await asyncio.to_thread(
            ide_workspace.search_workspace,
            _root(sess),
            str(qp.get("q") or ""),
            is_regex=str(qp.get("regex") or "") in ("1", "true"),
            case_sensitive=str(qp.get("case") or "") in ("1", "true"),
            whole_word=str(qp.get("whole") or "") in ("1", "true"),
            include_glob=str(qp.get("include") or ""),
            exclude_glob=str(qp.get("exclude") or ""),
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_replace(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        res = await asyncio.to_thread(
            ide_workspace.replace_in_workspace,
            _root(sess),
            str(body.get("query") or ""),
            str(body.get("replacement") or ""),
            is_regex=bool(body.get("regex", False)),
            case_sensitive=bool(body.get("case", False)),
            whole_word=bool(body.get("whole", False)),
            include_glob=str(body.get("include") or ""),
            exclude_glob=str(body.get("exclude") or ""),
            rel_paths=body.get("rel_paths"),
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    # --- Outline & Diagnostics ---
    async def api_ide_outline(request: Any) -> JSONResponse:
        sess = get_session()
        p = str(request.query_params.get("path") or "")
        try:
            fp = ide_workspace._resolve_in_root(_root_dir(sess), p)
            text = await asyncio.to_thread(tc.outline_file, fp)
            return JSONResponse({"ok": True, "path": str(fp), "outline": text})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_diagnostics(request: Any) -> JSONResponse:
        sess = get_session()
        p = str(request.query_params.get("path") or "")
        try:
            fp = ide_workspace._resolve_in_root(_root_dir(sess), p)
            msg = await asyncio.to_thread(tc.run_quick_diagnostics, fp)
            return JSONResponse({"ok": True, "diagnostics": msg})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    # --- Git ---
    async def api_ide_git_status(_req: Any) -> JSONResponse:
        return JSONResponse(await asyncio.to_thread(ide_git.git_status_parsed, _root_dir(get_session())))

    async def api_ide_git_diff(request: Any) -> JSONResponse:
        rel = str(request.query_params.get("path") or "")
        staged = str(request.query_params.get("staged") or "") in ("1", "true")
        return JSONResponse(await asyncio.to_thread(ide_git.git_file_diff_versions, _root_dir(get_session()), rel, staged=staged))

    async def api_ide_git_gutter(request: Any) -> JSONResponse:
        rel = str(request.query_params.get("path") or "")
        return JSONResponse(await asyncio.to_thread(ide_git.git_gutter_diff, _root_dir(get_session()), rel))

    async def api_ide_git_history(request: Any) -> JSONResponse:
        lim = int(request.query_params.get("limit") or 40)
        return JSONResponse(await asyncio.to_thread(ide_git.git_history, _root_dir(get_session()), lim))

    async def api_ide_git_blame(request: Any) -> JSONResponse:
        rel = str(request.query_params.get("path") or "")
        return JSONResponse(await asyncio.to_thread(ide_git.git_blame_file, _root_dir(get_session()), rel))

    async def api_ide_git_branches(_req: Any) -> JSONResponse:
        return JSONResponse(await asyncio.to_thread(ide_git.git_branches, _root_dir(get_session())))

    async def api_ide_git_stage(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_stage, _root_dir(get_session()), str(body.get("path") or ""), all_files=bool(body.get("all", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_unstage(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_unstage, _root_dir(get_session()), str(body.get("path") or ""), all_files=bool(body.get("all", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_discard(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_discard, _root_dir(get_session()), str(body.get("path") or ""), untracked=bool(body.get("untracked", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_commit(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_commit, _root_dir(get_session()), str(body.get("message") or ""), stage_all=bool(body.get("stage_all", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_checkout(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_checkout, _root_dir(get_session()), str(body.get("branch") or ""), create=bool(body.get("create", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_sync(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_git.git_sync, _root_dir(get_session()), str(body.get("action") or ""))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def api_ide_git_ai_commit_msg(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        msgs, err = await asyncio.to_thread(ide_ai.build_commit_message_messages, _root_dir(sess))
        if not msgs:
            return JSONResponse({"ok": False, "error": err}, status_code=400)

        def _gen() -> str:
            client, raw_m, _pid = sess.providers.create_client(sess.model, local_base_url=sess.base_url, timeout=30.0)
            resp = client.chat.completions.create(model=raw_m, messages=msgs, temperature=0.2, max_tokens=120, stream=False)
            return str(resp.choices[0].message.content or "").strip().splitlines()[0].strip('"` ')

        try:
            msg_out = await asyncio.to_thread(_gen)
            return JSONResponse({"ok": True, "message": msg_out})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    # --- Checkpoints (Review Changes) ---
    async def api_ide_checkpoints(_req: Any) -> JSONResponse:
        sess = get_session()
        return JSONResponse({"ok": True, "items": sess.ide_checkpoints.list_pending(conv_id=sess.conversation_id)})

    async def api_ide_checkpoint_diff(request: Any) -> JSONResponse:
        cid = str(request.path_params.get("cid") or "")
        res = get_session().ide_checkpoints.get_diff_versions(cid)
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)

    async def api_ide_checkpoint_action(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        cid = str(request.path_params.get("cid") or "")
        act = str(request.path_params.get("action") or "")
        if cid == "all":
            res = sess.ide_checkpoints.resolve_all("revert" if act == "revert" else "accept", conv_id=sess.conversation_id)
        else:
            res = sess.ide_checkpoints.revert(cid) if act == "revert" else sess.ide_checkpoints.accept(cid)
        sess.broadcast_ide({"type": "checkpoints_updated", "items": sess.ide_checkpoints.list_pending(conv_id=sess.conversation_id)})
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    # --- AI (Mentions, Ctrl+K Inline Edit, Tab FIM, Run Configs) ---
    async def api_ide_ai_mentions(request: Any) -> JSONResponse:
        sess = get_session()
        body = await request.json()
        expanded, tags = await asyncio.to_thread(
            ide_ai.resolve_mentions,
            str(body.get("text") or ""),
            _root(sess),
            selection=body.get("selection"),
            problems=body.get("problems"),
            terminal_tail=sess.ide_terminals.tail_all(),
        )
        return JSONResponse({"ok": True, "text": expanded, "tags": tags})

    async def api_ide_ai_inline_edit(request: Any) -> Any:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        model_id = str(body.get("model") or sess.model)
        msgs = ide_ai.build_inline_edit_messages(
            rel_path=str(body.get("rel") or ""),
            language=str(body.get("language") or "text"),
            instruction=str(body.get("instruction") or ""),
            selected_code=str(body.get("selected") or ""),
            prefix=str(body.get("prefix") or ""),
            suffix=str(body.get("suffix") or ""),
        )

        async def _sse():
            q: asyncio.Queue[str | None] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def _run() -> None:
                try:
                    client, raw_m, _pid = sess.providers.create_client(model_id, local_base_url=sess.base_url, timeout=60.0)
                    stream = client.chat.completions.create(model=raw_m, messages=msgs, temperature=0.15, max_tokens=2048, stream=True)
                    for ch in stream:
                        c0 = (ch.choices or [None])[0]
                        delta = getattr(c0, "delta", None) if c0 else None
                        tok = getattr(delta, "content", None) if delta else None
                        if tok:
                            loop.call_soon_threadsafe(q.put_nowait, tok)
                except Exception as exc:
                    loop.call_soon_threadsafe(q.put_nowait, f"__ERR__:{exc}")
                finally:
                    loop.call_soon_threadsafe(q.put_nowait, None)

            threading.Thread(target=_run, daemon=True, name="ide-inline-edit").start()
            while True:
                item = await q.get()
                if item is None:
                    yield "data: [DONE]\n\n"
                    break
                if item.startswith("__ERR__:"):
                    yield f"data: {json.dumps({'error': item[8:]}, ensure_ascii=False)}\n\n"
                    break
                yield f"data: {json.dumps({'delta': item}, ensure_ascii=False)}\n\n"

        return StreamingResponse(_sse(), media_type="text/event-stream")

    async def api_ide_ai_complete(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        cfg = ide_workspace.load_ide_config()
        body = await request.json()
        model_id = str(body.get("model") or cfg.get("fim_model") or sess.model)
        prefix = str(body.get("prefix") or "")
        suffix = str(body.get("suffix") or "")
        ck = ide_ai.fim_cache_key(model_id, prefix, suffix)
        hit = ide_ai.get_fim_cached(ck)
        if hit is not None:
            return JSONResponse({"ok": True, "completion": hit, "cached": True})
        msgs = ide_ai.build_fim_messages(
            rel_path=str(body.get("rel") or ""),
            language=str(body.get("language") or "text"),
            prefix=prefix,
            suffix=suffix,
        )

        def _gen() -> str:
            client, raw_m, _pid = sess.providers.create_client(model_id, local_base_url=sess.base_url, timeout=12.0)
            resp = client.chat.completions.create(model=raw_m, messages=msgs, temperature=0.1, max_tokens=160, stream=False)
            return ide_ai.strip_code_fences(str(resp.choices[0].message.content or ""))

        try:
            comp = await asyncio.to_thread(_gen)
            ide_ai.set_fim_cached(ck, comp)
            return JSONResponse({"ok": True, "completion": comp, "cached": False})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    # --- Terminals, Run Configs, LSP ---
    async def api_ide_shells(_req: Any) -> JSONResponse:
        return JSONResponse({"ok": True, "shells": ide_terminal.detect_shells()})

    async def api_ide_terminals(_req: Any) -> JSONResponse:
        return JSONResponse({"ok": True, "terminals": get_session().ide_terminals.list_sessions()})

    async def api_ide_terminal_kill(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sid = str(request.path_params.get("sid") or "")
        ok = get_session().ide_terminals.kill(sid)
        return JSONResponse({"ok": ok})

    async def api_ide_run_configs(_req: Any) -> JSONResponse:
        return JSONResponse({"ok": True, "configs": await asyncio.to_thread(ide_ai.detect_run_configs, _root_dir(get_session()))})

    async def api_ide_lsp_status(_req: Any) -> JSONResponse:
        return JSONResponse({"ok": True, "servers": await asyncio.to_thread(ide_lsp.list_lsp_status)})

    async def api_ide_lsp_install(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        body = await request.json()
        res = await asyncio.to_thread(ide_lsp.install_lsp_server, str(body.get("id") or ""))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    # --- Extensions (Open VSX & .vsix) ---
    async def api_ide_ext_search(request: Any) -> JSONResponse:
        qp = request.query_params
        q = str(qp.get("q") or "")
        size = int(qp.get("size") or 20)
        offset = int(qp.get("offset") or 0)
        cat = str(qp.get("category") or "")
        res = await asyncio.to_thread(ide_extensions.search_marketplace, q, size=size, offset=offset, category=cat)
        return JSONResponse(res, status_code=200 if res.get("ok") else 502)

    async def api_ide_ext_installed(_req: Any) -> JSONResponse:
        return JSONResponse({
            "ok": True,
            "extensions": await asyncio.to_thread(ide_extensions.list_installed),
            "curated": list(ide_extensions.CURATED_CATEGORIES),
        })

    async def api_ide_ext_contributions(_req: Any) -> JSONResponse:
        return JSONResponse({
            "ok": True,
            "contributions": await asyncio.to_thread(ide_extensions.get_active_contributions),
        })

    async def api_ide_ext_install(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        body = await request.json()
        ns = str(body.get("namespace") or "").strip()
        nm = str(body.get("name") or "").strip()
        ver = str(body.get("version") or "").strip()
        try:
            res = await asyncio.to_thread(ide_extensions.install_from_openvsx, ns, nm, version=ver)
            sess.broadcast_ide({"type": "extensions_updated", "contributions": res.get("contributions")})
            return JSONResponse(res)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_ext_install_vsix(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        try:
            ctype = str(request.headers.get("content-type") or "").lower()
            if "multipart/form-data" in ctype:
                form = await request.form()
                upload = form.get("file")
                if upload is None or not hasattr(upload, "read"):
                    return JSONResponse({"ok": False, "error": ".vsix dosyası seçilmedi."}, status_code=400)
                raw_bytes = await upload.read()
            else:
                raw_bytes = await request.body()
            res = await asyncio.to_thread(ide_extensions.install_from_vsix_bytes, raw_bytes, source="vsix")
            sess.broadcast_ide({"type": "extensions_updated", "contributions": res.get("contributions")})
            return JSONResponse(res)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_ide_ext_toggle(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        eid = str(request.path_params.get("ext_id") or "")
        body = await request.json()
        res = await asyncio.to_thread(ide_extensions.set_extension_enabled, eid, bool(body.get("enabled", True)))
        if res.get("ok"):
            sess.broadcast_ide({"type": "extensions_updated", "contributions": res.get("contributions")})
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)

    async def api_ide_ext_uninstall(request: Any) -> JSONResponse:
        blk = _require_loopback(request)
        if blk:
            return blk
        sess = get_session()
        eid = str(request.path_params.get("ext_id") or "")
        res = await asyncio.to_thread(ide_extensions.uninstall_extension, eid)
        if res.get("ok"):
            sess.broadcast_ide({"type": "extensions_updated", "contributions": res.get("contributions")})
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)

    # --- WebSockets ---
    async def ws_ide(websocket: WebSocket) -> None:
        sess = get_session()
        await websocket.accept()
        sess.ide_ws_clients.add(websocket)
        try:
            await websocket.send_text(json.dumps({
                "type": "ide_ready",
                "root": str(_root_dir(sess)),
                "checkpoints": sess.ide_checkpoints.list_pending(conv_id=sess.conversation_id),
            }, ensure_ascii=False))
            while True:
                raw = await websocket.receive_text()
                if raw == "ping":
                    await websocket.send_text("pong")
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            sess.ide_ws_clients.discard(websocket)

    async def ws_terminal(websocket: WebSocket) -> None:
        if not getattr(websocket.state, "is_loopback", True):
            await websocket.close(code=4403)
            return
        sess = get_session()
        qp = websocket.query_params
        sid = str(qp.get("sid") or "")
        shell_id = str(qp.get("shell") or "")
        cols = int(qp.get("cols") or 100)
        rows = int(qp.get("rows") or 28)
        await websocket.accept()
        loop = asyncio.get_running_loop()
        term = sess.ide_terminals.create(cwd=_root_dir(sess), shell_id=shell_id, cols=cols, rows=rows, sid=sid)

        def _push(chunk: str) -> None:
            try:
                asyncio.run_coroutine_threadsafe(websocket.send_text(json.dumps({"type": "out", "data": chunk})), loop)
            except Exception:
                pass

        history = term.add_listener(_push)
        await websocket.send_text(json.dumps({"type": "meta", "info": term.info()}))
        if history:
            await websocket.send_text(json.dumps({"type": "out", "data": history}))
        try:
            while True:
                msg = json.loads(await websocket.receive_text())
                mtype = msg.get("type")
                if mtype == "in":
                    term.write(str(msg.get("data") or ""))
                elif mtype == "resize":
                    term.resize(int(msg.get("cols") or 100), int(msg.get("rows") or 28))
                elif mtype == "kill":
                    sess.ide_terminals.kill(term.sid)
                    break
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            term.remove_listener(_push)

    async def ws_lsp(websocket: WebSocket) -> None:
        if not getattr(websocket.state, "is_loopback", True):
            await websocket.close(code=4403)
            return
        server_id = str(websocket.query_params.get("server") or "python")
        sess = get_session()
        await websocket.accept()
        loop = asyncio.get_running_loop()

        def _on_lsp(raw_json: str) -> None:
            try:
                asyncio.run_coroutine_threadsafe(websocket.send_text(raw_json), loop)
            except Exception:
                pass

        bridge = ide_lsp.LspBridgeSession(server_id, _root_dir(sess), _on_lsp)
        ok, info = bridge.start()
        if not ok:
            await websocket.send_text(json.dumps({"jsonrpc": "2.0", "method": "localai/unavailable", "params": {"message": info}}))
            await websocket.close()
            return
        try:
            while True:
                raw = await websocket.receive_text()
                bridge.send(raw)
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            bridge.close()

    return [
        Route("/api/ide/config", api_ide_config_get, methods=["GET"]),
        Route("/api/ide/config", api_ide_config_post, methods=["POST"]),
        Route("/api/ide/tree", api_ide_tree, methods=["GET"]),
        Route("/api/ide/files-index", api_ide_files_index, methods=["GET"]),
        Route("/api/ide/file", api_ide_file_get, methods=["GET"]),
        Route("/api/ide/file", api_ide_file_save, methods=["POST"]),
        Route("/api/ide/entry", api_ide_entry_create, methods=["POST"]),
        Route("/api/ide/rename", api_ide_entry_rename, methods=["POST"]),
        Route("/api/ide/move", api_ide_entry_move, methods=["POST"]),
        Route("/api/ide/duplicate", api_ide_entry_dup, methods=["POST"]),
        Route("/api/ide/entry", api_ide_entry_delete, methods=["DELETE"]),
        Route("/api/ide/reveal", api_ide_reveal, methods=["POST"]),
        Route("/api/ide/search", api_ide_search, methods=["GET"]),
        Route("/api/ide/replace", api_ide_replace, methods=["POST"]),
        Route("/api/ide/outline", api_ide_outline, methods=["GET"]),
        Route("/api/ide/diagnostics", api_ide_diagnostics, methods=["GET"]),
        Route("/api/ide/git/status", api_ide_git_status, methods=["GET"]),
        Route("/api/ide/git/diff", api_ide_git_diff, methods=["GET"]),
        Route("/api/ide/git/gutter", api_ide_git_gutter, methods=["GET"]),
        Route("/api/ide/git/history", api_ide_git_history, methods=["GET"]),
        Route("/api/ide/git/blame", api_ide_git_blame, methods=["GET"]),
        Route("/api/ide/git/branches", api_ide_git_branches, methods=["GET"]),
        Route("/api/ide/git/stage", api_ide_git_stage, methods=["POST"]),
        Route("/api/ide/git/unstage", api_ide_git_unstage, methods=["POST"]),
        Route("/api/ide/git/discard", api_ide_git_discard, methods=["POST"]),
        Route("/api/ide/git/commit", api_ide_git_commit, methods=["POST"]),
        Route("/api/ide/git/checkout", api_ide_git_checkout, methods=["POST"]),
        Route("/api/ide/git/sync", api_ide_git_sync, methods=["POST"]),
        Route("/api/ide/git/ai-commit-msg", api_ide_git_ai_commit_msg, methods=["POST"]),
        Route("/api/ide/checkpoints", api_ide_checkpoints, methods=["GET"]),
        Route("/api/ide/checkpoints/{cid}/diff", api_ide_checkpoint_diff, methods=["GET"]),
        Route("/api/ide/checkpoints/{cid}/{action}", api_ide_checkpoint_action, methods=["POST"]),
        Route("/api/ide/ai/mentions", api_ide_ai_mentions, methods=["POST"]),
        Route("/api/ide/ai/inline-edit", api_ide_ai_inline_edit, methods=["POST"]),
        Route("/api/ide/ai/complete", api_ide_ai_complete, methods=["POST"]),
        Route("/api/ide/shells", api_ide_shells, methods=["GET"]),
        Route("/api/ide/terminals", api_ide_terminals, methods=["GET"]),
        Route("/api/ide/terminals/{sid}", api_ide_terminal_kill, methods=["DELETE"]),
        Route("/api/ide/run-configs", api_ide_run_configs, methods=["GET"]),
        Route("/api/ide/lsp/status", api_ide_lsp_status, methods=["GET"]),
        Route("/api/ide/lsp/install", api_ide_lsp_install, methods=["POST"]),
        Route("/api/ide/extensions/search", api_ide_ext_search, methods=["GET"]),
        Route("/api/ide/extensions/installed", api_ide_ext_installed, methods=["GET"]),
        Route("/api/ide/extensions/contributions", api_ide_ext_contributions, methods=["GET"]),
        Route("/api/ide/extensions/install", api_ide_ext_install, methods=["POST"]),
        Route("/api/ide/extensions/install-vsix", api_ide_ext_install_vsix, methods=["POST"]),
        Route("/api/ide/extensions/{ext_id}/toggle", api_ide_ext_toggle, methods=["POST"]),
        Route("/api/ide/extensions/{ext_id}", api_ide_ext_uninstall, methods=["DELETE"]),
        WebSocketRoute("/ws/ide", ws_ide),
        WebSocketRoute("/ws/terminal", ws_terminal),
        WebSocketRoute("/ws/lsp", ws_lsp),
    ]
