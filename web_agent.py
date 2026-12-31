"""LocalAI Ultra Pro Web Studio: 2026 Frosted Blur Web UI + WebSocket Agent Server."""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import copy
import json
import os
import re
import shlex
import shutil
import string
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from openai import APIConnectionError, OpenAI
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

import local_agent as la
import music_gen as mg
from mcp_manager import MCPManager
from core import (
    attachments as att_mod,
    context_manager as cm_mod,
    desktop_safety as ds_mod,
    hardware_profiler as hp_mod,
    ide_routes,
    mobile_connect as mob_mod,
    model_hub as hub_mod,
    music_cover as mc_mod,
    paths as core_paths,
    runtime_manager as rt_mod,
    security as core_sec,
    skydive_audit as sa_mod,
    skydive_engine as skydive_mod,
    skydive_skills as sk_mod,
    voice_dictate as voice_dict_mod,
    voice_session as voice_sess_mod,
    voice_stt as voice_stt_mod,
    voice_tts as voice_tts_mod,
)
from core.providers import oauth_flows as oauth_mod, registry as prov_reg

BASE_DIR = core_paths.APP_ROOT
DATA_DIR = core_paths.DATA_DIR
WEB_UI_DIR = core_paths.WEB_UI_DIR
STATE_FILE = core_paths.STATE_FILE
CONVS_DIR = core_paths.CONVS_DIR
MEDIA_DIR = core_paths.MEDIA_DIR
BOOT_ID = uuid.uuid4().hex[:8]


def _new_conv_id() -> str:
    return f"conv_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


def _safe_id(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "", str(raw or "").strip())


def _save_media_data(conv_id: str, mime: str, b64: str) -> str:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    ml = mime.lower()
    if "mpeg" in ml or "mp3" in ml:
        ext = "mp3"
    elif "wav" in ml:
        ext = "wav"
    elif "flac" in ml:
        ext = "flac"
    else:
        ext = "png" if "png" in ml else "jpg"
    fname = f"{_safe_id(conv_id)}_{uuid.uuid4().hex[:8]}.{ext}"
    (MEDIA_DIR / fname).write_bytes(base64.b64decode(b64))
    return f"/api/media/{fname}"


def _sanitize_messages_for_disk(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Persist full LLM text/tool memory while keeping disk JSON lean by stripping old base64 images."""
    out: list[dict[str, Any]] = []
    for m in messages:
        entry = dict(m)
        c = entry.get("content")
        if isinstance(c, list):
            txt_parts = [str(p.get("text", "")) for p in c if isinstance(p, dict) and p.get("type") == "text"]
            img_count = sum(1 for p in c if isinstance(p, dict) and p.get("type") == "image_url")
            suffix = f" [Ekli {img_count} görsel önceki adımda işlendi]" if img_count else ""
            entry["content"] = (" ".join(txt_parts) + suffix).strip()
        out.append(entry)
    return out


def _derive_title(turns: list[dict[str, Any]], fallback: str = "Yeni Sohbet") -> str:
    for item in turns:
        if item.get("role") == "user":
            txt = re.sub(r"\s+", " ", str(item.get("text") or "")).strip()
            if txt and txt not in ("[Görsel]", "Ekli görsel"):
                return txt[:52] + ("..." if len(txt) > 52 else "")
    return fallback


def _load_mcp_json_file() -> dict[str, dict[str, Any]]:
    if not la.DEFAULT_MCP_CONFIG.exists():
        return {}
    try:
        raw = json.loads(la.DEFAULT_MCP_CONFIG.read_text(encoding="utf-8"))
        srvs = raw.get("mcpServers") if isinstance(raw, dict) else {}
        return {str(k): dict(v) for k, v in (srvs or {}).items() if isinstance(v, dict)}
    except Exception:
        return {}


def _save_mcp_json_file(servers: dict[str, dict[str, Any]]) -> None:
    payload = {"mcpServers": servers}
    tmp = la.DEFAULT_MCP_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(la.DEFAULT_MCP_CONFIG)


def _redact_kv(mapping: dict[str, Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (mapping or {}).items():
        sv = str(v or "")
        if len(sv) > 6:
            out[str(k)] = "••••" + sv[-4:]
        elif sv:
            out[str(k)] = "••••"
        else:
            out[str(k)] = ""
    return out


def _parse_args_field(raw_args: Any) -> list[str]:
    if isinstance(raw_args, list):
        return [str(x) for x in raw_args if str(x).strip()]
    txt = str(raw_args or "").strip()
    if not txt:
        return []
    try:
        parts = shlex.split(txt, posix=False)
        cleaned: list[str] = []
        for p in parts:
            if len(p) >= 2 and ((p[0] == '"' and p[-1] == '"') or (p[0] == "'" and p[-1] == "'")):
                cleaned.append(p[1:-1])
            else:
                cleaned.append(p)
        return cleaned
    except Exception:
        return txt.split()


def _parse_mcp_json_text(raw_text: str) -> dict[str, dict[str, Any]]:
    """Parse standard mcpServers JSON or flat {name: cfg} / {command/url} snippet."""
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict) or not parsed:
        raise ValueError("Geçerli bir JSON nesnesi bekleniyor.")
    if "mcpServers" in parsed and isinstance(parsed["mcpServers"], dict):
        servers = parsed["mcpServers"]
    else:
        servers = parsed
    out: dict[str, dict[str, Any]] = {}
    for name, cfg in servers.items():
        if not isinstance(cfg, dict) or (not cfg.get("command") and not cfg.get("url")):
            raise ValueError(f"'{name}' için geçerli 'command' veya 'url' alanı eksik.")
        clean_cfg = dict(cfg)
        clean_cfg.setdefault("enabled", True)
        out[str(name).strip()] = clean_cfg
    if not out:
        raise ValueError("İçe aktarılacak geçerli MCP sunucusu bulunamadı.")
    return out


def _mcp_presets_for_target(target_path: Path) -> list[dict[str, Any]]:
    ws = str(target_path)
    return [
        {
            "id": "microsoft-learn",
            "title": "Microsoft Learn Docs",
            "desc": "Resmi Windows, PowerShell, .NET ve Azure dokümantasyonu (ücretsiz HTTP MCP)",
            "transport": "http",
            "url": "https://learn.microsoft.com/api/mcp",
            "env": {},
        },
        {
            "id": "skydive-skills",
            "title": "Skydive Skills Memory",
            "desc": "0 VRAM SQLite FTS5 prosedürel beceri hafızası ve ders kaydı",
            "transport": "stdio",
            "command": str(core_paths.APP_ROOT / ".venv" / "Scripts" / "python.exe") if sys.platform == "win32" else sys.executable,
            "args": f"\"{core_paths.APP_ROOT / 'skydive_skills_mcp.py'}\"",
            "env": {},
        },
        {
            "id": "filesystem",
            "title": "Filesystem",
            "desc": "Seçili klasörde gelişmiş MCP dosya işlemleri",
            "transport": "stdio",
            "command": "npx",
            "args": f"-y @modelcontextprotocol/server-filesystem \"{ws}\"",
            "env": {},
        },
        {
            "id": "context7",
            "title": "Context7 Docs",
            "desc": "Güncel kütüphane ve API dokümantasyonu arama",
            "transport": "stdio",
            "command": "npx",
            "args": "-y @upstash/context7-mcp",
            "env": {},
        },
        {
            "id": "github",
            "title": "GitHub",
            "desc": "Repo, Issue, PR ve kod araması",
            "transport": "stdio",
            "command": "npx",
            "args": "-y @modelcontextprotocol/server-github",
            "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": ""},
        },
        {
            "id": "memory",
            "title": "Memory Graph",
            "desc": "Kalıcı varlık ve ilişki bilgi grafiği",
            "transport": "stdio",
            "command": "npx",
            "args": "-y @modelcontextprotocol/server-memory",
            "env": {},
        },
        {
            "id": "sequential-thinking",
            "title": "Sequential Thinking",
            "desc": "Adım adım yapısal problem çözme aracı",
            "transport": "stdio",
            "command": "npx",
            "args": "-y @modelcontextprotocol/server-sequential-thinking",
            "env": {},
        },
        {
            "id": "fetch",
            "title": "Fetch (Web -> MD)",
            "desc": "Web sayfalarını temiz Markdown olarak çekme",
            "transport": "stdio",
            "command": "uvx",
            "args": "mcp-server-fetch",
            "env": {},
        },
        {
            "id": "sqlite",
            "title": "SQLite DB",
            "desc": "Yerel SQLite veritabanını okuma ve sorgulama",
            "transport": "stdio",
            "command": "uvx",
            "args": f"mcp-server-sqlite --db-path \"{ws}\\data.db\"",
            "env": {},
        },
        {
            "id": "remote-http",
            "title": "Uzak HTTP / SSE",
            "desc": "Streamable HTTP veya SSE tabanlı uzak MCP sunucusu",
            "transport": "http",
            "url": "https://",
            "headers": {"Authorization": "Bearer "},
        },
    ]


def _default_target() -> Path:
    return core_paths.default_workspace_dir()


def _load_ui_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_ui_state(data: dict[str, Any]) -> None:
    try:
        core_paths.atomic_write_json(STATE_FILE, data)
    except Exception:
        pass


def _decode_data_url_image(data_url: str) -> tuple[str, str]:
    """Decode 'data:image/...;base64,...' and normalize JPEG via encode_image_b64."""
    raw = data_url.strip()
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    img_bytes = base64.b64decode(raw)
    mime, b64, _ = la.encode_image_b64(img_bytes)
    return mime, b64


def _save_media_data_raw(conv_id: str, data_url: str) -> str:
    """Save raw (non-image) data URL bytes to conversation media dir; returns /api/media/... url."""
    raw = data_url.strip()
    if "," in raw and raw.startswith("data:"):
        meta, raw = raw.split(",", 1)
        mime = meta[5:].split(";")[0] or "application/octet-stream"
    else:
        mime = "application/octet-stream"
    ext_map = {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/ogg": "ogg"}
    data = base64.b64decode(raw)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"{_safe_id(conv_id)}_{uuid.uuid4().hex[:8]}.{ext_map.get(mime, 'bin')}"
    (MEDIA_DIR / fname).write_bytes(data)
    return f"/api/media/{fname}"


def _query_gpu_telemetry() -> dict[str, Any]:
    """Read local NVIDIA GPU stats safely without raising."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=2.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        line = out.splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5:
            return {
                "available": True,
                "name": parts[0],
                "vram_used_mb": int(float(parts[1])),
                "vram_total_mb": int(float(parts[2])),
                "gpu_util": int(float(parts[3])),
                "temp_c": int(float(parts[4])),
            }
    except Exception:
        pass
    return {"available": False}


def _query_router_models(base_url: str) -> dict[str, Any]:
    """Inspect llama-server /v1/models status without blocking long."""
    root_url = base_url.rstrip("/")
    if root_url.endswith("/v1"):
        models_url = f"{root_url}/models"
    else:
        models_url = f"{root_url}/v1/models"
    try:
        with httpx.Client(timeout=2.0) as hc:
            r = hc.get(models_url)
            if r.status_code == 200:
                payload = r.json()
                models: list[dict[str, Any]] = []
                for item in payload.get("data", []):
                    st = item.get("status")
                    st_val = st.get("value") if isinstance(st, dict) else "ready"
                    models.append({"id": item.get("id"), "status": st_val})
                return {"online": True, "models": models}
    except Exception:
        pass
    return {"online": False, "models": []}


class AgentSession:
    """Thread-safe controller bridging local_agent engine and browser WebSockets."""

    def __init__(
        self,
        base_url: str,
        no_mcp: bool = False,
        start_passive: bool = False,
        listen_port: int = 8787,
    ) -> None:
        self.base_url = base_url
        self.no_mcp = no_mcp
        self.listen_port = listen_port
        self.lock = threading.RLock()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.clients: set[WebSocket] = set()

        saved = _load_ui_state()
        raw_target = Path(str(saved.get("target") or _default_target()))
        if not raw_target.exists():
            raw_target = _default_target()

        self.target_path: Path = raw_target.resolve()
        self.unrestricted: bool = bool(saved.get("unrestricted", False))
        self.providers = prov_reg.ProviderRegistry()
        self.downloads = hub_mod.DownloadManager(
            on_update=lambda job: self.broadcast({"type": "hub_download_update", "job": job})
        )
        self.usage = cm_mod.UsageTracker()
        self._installed_cache: tuple[float, list[dict[str, Any]]] | None = None
        self._router_ctx_cache: tuple[float, dict[str, int]] | None = None
        self._opt_services_cache: tuple[float, dict[str, bool]] | None = None
        self._conv_meta_cache: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
        self._bg_runs: dict[str, dict[str, Any]] = {}
        raw_saved_model = str(saved.get("model") or "").strip()
        if raw_saved_model:
            self.model: str = raw_saved_model
        else:
            init_local = self._local_llama_models_catalog()
            init_all = self.providers.list_all_models(
                local_llama_models=init_local,
                non_blocking=True,
                for_dropdown=True,
            )
            self.model = str(init_all[0]["id"]) if init_all else ""
        self.enable_thinking: bool = bool(saved.get("enable_thinking", True))
        self.yolo: bool = bool(saved.get("yolo", False))
        self.allow_shell: bool = bool(saved.get("allow_shell", self.target_path.is_dir()))
        self.allow_adb: bool = bool(saved.get("allow_adb", False))
        self.confirm_edit: bool = bool(saved.get("confirm_edit", False))
        self.plan_mode: bool = bool(saved.get("plan_mode", False))
        raw_mode = str(saved.get("agent_mode") or ("plan" if self.plan_mode else "build")).lower()
        self.agent_mode: str = raw_mode if raw_mode in ("ask", "plan", "build") else "build"
        if self.agent_mode == "plan":
            self.plan_mode = True
        self.image_mode: bool = bool(saved.get("image_mode", False))
        self.image_aspect: str = str(saved.get("image_aspect") or "auto")
        if self.image_aspect not in la.ig.ASPECT_DIMENSIONS:
            self.image_aspect = "auto"
        self.image_steps: int = max(8, min(50, int(saved.get("image_steps", 24) or 24)))
        self.image_model: str = la.ig.normalize_image_model(saved.get("image_model") or "noctq_v4")
        self.music_mode: bool = bool(saved.get("music_mode", False))
        self.music_genre: str = str(saved.get("music_genre") or "").strip().lower()
        if self.music_genre and self.music_genre != "custom" and self.music_genre not in mg.MUSIC_GENRES:
            self.music_genre = ""
        self.music_vocal_mode: str = str(saved.get("music_vocal_mode") or "").strip().lower()
        if self.music_vocal_mode not in ("vocal", "instrumental"):
            self.music_vocal_mode = ""
        self.music_length: str = str(saved.get("music_length") or "").strip().lower()
        if self.music_length not in mg.MUSIC_DURATIONS:
            self.music_length = ""
        self.music_model: str = mg.normalize_music_model(saved.get("music_model"))
        self.music_lm_model: str = mg.normalize_music_model(saved.get("music_lm_model"))
        self.skydive_mode: bool = bool(saved.get("skydive_mode", False))
        self.idle_sleep_sec: int = max(0, int(saved.get("idle_sleep_sec", 180)))
        self.generated_files: list[str] = []

        recent_raw = saved.get("recent_targets") or []
        self.recent_targets: list[str] = [str(p) for p in recent_raw if Path(str(p)).exists()][:8]
        self._remember_target(self.target_path)

        self.guard = la.ScopeGuard(self.target_path, unrestricted=self.unrestricted)
        self.mcp = MCPManager()
        self._mcp_gen: int = 0
        self._pending_boot_mcp: list[tuple[str, dict[str, Any]]] = []
        self._booting_mcp_names: list[str] = []
        suspended_on_boot: list[str] = []
        if not no_mcp and la.DEFAULT_MCP_CONFIG.exists():
            if start_passive:
                cfg_map = _load_mcp_json_file()
                suspended_on_boot = [
                    k for k, v in cfg_map.items() if isinstance(v, dict) and bool(v.get("enabled", True))
                ]
            else:
                # Register configs immediately; connect in parallel after HTTP binds so startup never blocks.
                self._pending_boot_mcp = self.mcp.register_configs([la.DEFAULT_MCP_CONFIG])

        self.tools, self.direct_map = la.build_builtin_tools(
            self.allow_shell, self.allow_adb, self.mcp, allow_self_dev=self.guard.can_access_self()
        )
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": la.build_system_prompt(self.guard, self.allow_shell, self.allow_adb, self.mcp)}
        ]

        self.running: bool = False
        self.passive_mode: bool = bool(start_passive)
        self._suspended_mcp_names: list[str] = suspended_on_boot
        self.last_activity_ts: float = time.monotonic()
        self._stop_idle_event = threading.Event()
        self._gpu_cache: tuple[float, dict[str, Any]] | None = None
        self.cancel_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self.prompt_queue: list[dict[str, Any]] = []
        self.subagent_pool = la.SubagentPool()
        self.plan_steps: list[dict[str, Any]] = []
        self.last_screen: dict[str, Any] | None = None
        self.pending_confirms: dict[str, dict[str, Any]] = {}
        self.turn_history_view: list[dict[str, Any]] = []
        self.turn_checkpoints: dict[str, dict[str, Any]] = {}
        self.interrupted_state: dict[str, Any] | None = None
        ide_routes.attach_ide_services(self)
        self._last_step_num: int = 0
        self._active_turn_id: str | None = None

        CONVS_DIR.mkdir(parents=True, exist_ok=True)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self.conversation_id: str = _new_conv_id()
        self.conversation_title: str = "Yeni Sohbet"
        self.conversation_created_at: int = int(time.time())

        preferred_cid = _safe_id(str(saved.get("active_conversation_id") or ""))
        if preferred_cid and (CONVS_DIR / f"{preferred_cid}.json").exists():
            self._load_conversation_from_disk(preferred_cid)
        else:
            existing = self.list_conversations()
            if existing:
                self._load_conversation_from_disk(existing[0]["id"])
        self._refresh_tools_and_system()

    def _conv_path(self, conv_id: str) -> Path:
        return CONVS_DIR / f"{_safe_id(conv_id)}.json"

    def _conv_checkpoints_dir(self, conv_id: str | None = None) -> Path:
        cid = _safe_id(conv_id or getattr(self, "conversation_id", "") or "default")
        return CONVS_DIR / "checkpoints" / cid

    def _new_turn_id(self) -> str:
        return f"turn_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"

    def _record_checkpoint_file(self, turn_id: str, file_path: Path, *, conv_id: str | None = None) -> None:
        """Snapshot pre-modification file contents once per turn before any write/edit."""
        if not turn_id:
            return
        try:
            abs_path = Path(file_path).resolve()
        except Exception:
            abs_path = Path(file_path)
        key = str(abs_path)
        touched_names: list[str] | None = None
        is_active = False
        with self.lock:
            target_cid = conv_id or self.conversation_id
            is_active = target_cid == self.conversation_id
            bg = None if is_active else self._bg_runs.get(target_cid)
            if not is_active and bg is None:
                return
            cps_map = self.turn_checkpoints if is_active else bg["turn_checkpoints"]
            turns_list = self.turn_history_view if is_active else bg["turn_history_view"]
            cp = cps_map.setdefault(
                turn_id,
                {"turn_id": turn_id, "prev_plan_steps": [], "files": {}},
            )
            files_map: dict[str, dict[str, Any]] = cp.setdefault("files", {})
            if key in files_map:
                return
            cp_dir = self._conv_checkpoints_dir(target_cid) / _safe_id(turn_id)
            cp_dir.mkdir(parents=True, exist_ok=True)
            if abs_path.exists() and abs_path.is_file():
                idx = len(files_map) + 1
                safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", abs_path.name)[:48] or "file"
                bak_name = f"{idx:03d}_{safe_name}.bak"
                bak_path = cp_dir / bak_name
                try:
                    shutil.copy2(abs_path, bak_path)
                    files_map[key] = {"path": key, "existed": True, "backup": bak_name}
                except Exception:
                    return
            else:
                files_map[key] = {"path": key, "existed": False, "backup": None}

            touched_names = [Path(f["path"]).name for f in files_map.values()]
        # Mirror snapshot into IDE Review Changes bar (Accept/Revert)
        try:
            if getattr(self, "ide_checkpoints", None) is not None:
                self.ide_checkpoints.record_before_edit(self.target_path, abs_path, source="agent", conv_id=target_cid)
                self.broadcast_ide({
                    "type": "checkpoints_updated",
                    "items": self.ide_checkpoints.list_pending(conv_id=self.conversation_id),
                })
        except Exception:
            pass
            for t in reversed(turns_list):
                if t.get("role") == "user" and t.get("turn_id") == turn_id:
                    t["files_touched"] = touched_names
                    t["checkpoint_count"] = len(touched_names)
                    break
        if touched_names is not None and is_active:
            self.broadcast({"type": "turn_files_updated", "turn_id": turn_id, "files_touched": touched_names})

    def _restore_checkpoints_for_turns(self, turn_ids: list[str]) -> list[str]:
        """Restore files in reverse chronological turn order and return human-readable actions."""
        restored: list[str] = []
        cp_root = self._conv_checkpoints_dir()
        for tid in reversed(turn_ids):
            cp = self.turn_checkpoints.get(tid)
            if not isinstance(cp, dict):
                continue
            files_map = cp.get("files") or {}
            cp_dir = cp_root / _safe_id(tid)
            for info in list(files_map.values()):
                target = Path(str(info.get("path") or ""))
                existed = bool(info.get("existed"))
                bak_name = info.get("backup")
                try:
                    if existed and bak_name:
                        bak_path = cp_dir / str(bak_name)
                        if bak_path.exists():
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(bak_path, target)
                            restored.append(f"Geri yüklendi: {target.name}")
                    else:
                        if target.exists() and target.is_file():
                            target.unlink()
                            restored.append(f"Silindi (yeni dosya): {target.name}")
                except Exception as exc:
                    restored.append(f"Geri yükleme uyarısı ({target.name}): {exc}")
            with contextlib.suppress(Exception):
                if cp_dir.exists():
                    shutil.rmtree(cp_dir, ignore_errors=True)
            self.turn_checkpoints.pop(tid, None)
        return restored

    def revert_to_turn(self, turn_id: str | None = None, turn_index: int | None = None) -> dict[str, Any]:
        """Rewind conversation & restore modified workspace files back to the given prompt's checkpoint."""
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan şu an çalışıyor. Geri almak için önce durdurun.")
            user_positions = [i for i, t in enumerate(self.turn_history_view) if t.get("role") == "user"]
            ui_idx: int | None = None
            target_turn: dict[str, Any] | None = None
            if turn_id:
                for i in user_positions:
                    if self.turn_history_view[i].get("turn_id") == turn_id:
                        ui_idx = i
                        target_turn = self.turn_history_view[i]
                        break
            if ui_idx is None and turn_index is not None and 0 <= turn_index < len(user_positions):
                ui_idx = user_positions[turn_index]
                target_turn = self.turn_history_view[ui_idx]
            if ui_idx is None or target_turn is None:
                raise ValueError("Belirtilen prompt adımı bulunamadı.")

            user_ordinal = user_positions.index(ui_idx)
            removed_turns = self.turn_history_view[ui_idx:]
            turn_ids = [
                str(t.get("turn_id"))
                for t in removed_turns
                if t.get("role") == "user" and t.get("turn_id")
            ]
            restored_files = self._restore_checkpoints_for_turns(turn_ids)

            first_tid = str(target_turn.get("turn_id") or "")
            msg_idx = target_turn.get("msg_start_idx")
            if isinstance(msg_idx, int) and 0 <= msg_idx <= len(self.messages):
                self.messages = self.messages[:msg_idx]
            else:
                msg_user_idxs = [i for i, m in enumerate(self.messages) if m.get("role") == "user"]
                if 0 <= user_ordinal < len(msg_user_idxs):
                    self.messages = self.messages[: msg_user_idxs[user_ordinal]]

            prev_cp_steps = target_turn.get("prev_plan_steps")
            if isinstance(prev_cp_steps, list):
                self.plan_steps = copy.deepcopy(prev_cp_steps)
            self.turn_history_view = self.turn_history_view[:ui_idx]
            self.usage.invalidate_prompt_estimate()
            self.prompt_queue.clear()
            self._save_current_conversation()
            orig_text = str(target_turn.get("text") or "")
            orig_images = list(target_turn.get("images") or [])
            snap = self._snapshot_locked() if hasattr(self, "_snapshot_locked") else None

        self.broadcast({"type": "history_replaced", "turns": self.turn_history_view, "restored_files": restored_files})
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return {
            "ok": True,
            "reverted_turn_id": first_tid,
            "original_text": orig_text,
            "original_images": orig_images,
            "restored_files": restored_files,
        }

    def edit_and_resend_prompt(
        self,
        new_prompt: str,
        turn_id: str | None = None,
        turn_index: int | None = None,
        images: list[str] | None = None,
    ) -> dict[str, Any]:
        """Revert files & history to turn checkpoint, then immediately re-run with edited prompt."""
        res = self.revert_to_turn(turn_id=turn_id, turn_index=turn_index)
        send_imgs = images if images is not None else []
        cleaned = (new_prompt or "").strip()
        if not cleaned and not send_imgs:
            return res
        self.start_turn(cleaned, send_imgs)
        res["resent"] = True
        return res

    def get_mobile_info(self) -> dict[str, Any]:
        """Return LAN connection URLs, ADB device status, and background service state for mobile app."""
        import socket
        ips: list[str] = []
        try:
            hostname = socket.gethostname()
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = str(info[4][0])
                if ip and not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                primary_ip = s.getsockname()[0]
                if primary_ip and not primary_ip.startswith("127."):
                    ips = [primary_ip] + [x for x in ips if x != primary_ip]
        except Exception:
            pass
        port = int(os.environ.get("LOCALAI_PUBLIC_PORT") or getattr(self, "listen_port", 8787))
        urls = [f"http://{ip}:{port}" for ip in ips]
        return {
            "host_ips": ips,
            "port": port,
            "lan_urls": urls,
            "primary_url": urls[0] if urls else f"http://127.0.0.1:{port}",
            "adb_usb_url": f"http://127.0.0.1:{port}",
            "passive_mode": self.passive_mode,
            "running": self.running,
            "comfy_running": la.ig.is_comfyui_running(),
        }

    def _running_conv_ids(self) -> list[str]:
        ids = list(self._bg_runs.keys())
        if self.running and self.conversation_id not in ids:
            ids.append(self.conversation_id)
        return ids

    def list_conversations(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not CONVS_DIR.exists():
            return items
        cur_cid = getattr(self, "conversation_id", "")
        running_set = set(self._running_conv_ids())
        live_keys: set[str] = set()
        for fp in CONVS_DIR.glob("conv_*.json"):
            key = fp.name
            live_keys.add(key)
            try:
                st = fp.stat()
                sig = (st.st_mtime_ns, st.st_size)
                cached = self._conv_meta_cache.get(key)
                if cached is not None and cached[0] == sig:
                    meta = dict(cached[1])
                else:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    if not isinstance(data, dict) or not data.get("id"):
                        continue
                    turns = data.get("ui_turns") or []
                    t_str = str(data.get("target") or "")
                    meta = {
                        "id": str(data["id"]),
                        "title": str(data.get("title") or "Yeni Sohbet"),
                        "updated_at": int(data.get("updated_at") or st.st_mtime),
                        "created_at": int(data.get("created_at") or st.st_mtime),
                        "target": t_str,
                        "target_name": Path(t_str).name or t_str,
                        "turn_count": sum(1 for t in turns if t.get("role") == "user"),
                    }
                    self._conv_meta_cache[key] = (sig, dict(meta))
                meta["active"] = meta["id"] == cur_cid
                meta["running"] = meta["id"] in running_set
                items.append(meta)
            except Exception:
                continue
        for stale in list(self._conv_meta_cache.keys()):
            if stale not in live_keys:
                self._conv_meta_cache.pop(stale, None)
        items.sort(key=lambda x: x["updated_at"], reverse=True)
        return items

    def _recent_memory_context(self) -> str:
        """Build concise cross-session summary of recent saved conversations."""
        notes: list[str] = []
        for meta in self.list_conversations():
            if meta["id"] == self.conversation_id or meta["turn_count"] == 0:
                continue
            try:
                data = json.loads(self._conv_path(meta["id"]).read_text(encoding="utf-8"))
                turns = data.get("ui_turns") or []
                last_user = ""
                last_ans = ""
                for t in reversed(turns):
                    if t.get("role") == "assistant" and not last_ans:
                        for b in reversed(t.get("blocks") or []):
                            if b.get("kind") == "text" and b.get("text"):
                                last_ans = re.sub(r"\s+", " ", str(b["text"])).strip()[:160]
                                break
                    elif t.get("role") == "user" and not last_user:
                        last_user = re.sub(r"\s+", " ", str(t.get("text") or "")).strip()[:110]
                    if last_user and last_ans:
                        break
                dt_str = datetime.fromtimestamp(meta["updated_at"]).strftime("%d.%m %H:%M")
                notes.append(
                    f"- [{dt_str}] \"{meta['title']}\" ({meta['target_name']}): Son soru: '{last_user}' -> Özet: '{last_ans}'"
                )
            except Exception:
                continue
            if len(notes) >= 6:
                break
        if not notes:
            return ""
        return (
            "Önceki Sohbet Hafızası (Kullanıcı geçmiş sohbetlerden veya önceki işlerden bahsederse bu kayıtları hatırla):\n"
            + "\n".join(notes)
        )

    def _snapshot_current_conv_ctx(self) -> dict[str, Any]:
        return {
            "id": self.conversation_id,
            "title": self.conversation_title,
            "created_at": self.conversation_created_at,
            "target_path": self.target_path,
            "unrestricted": self.unrestricted,
            "model": self.model,
            "enable_thinking": self.enable_thinking,
            "yolo": self.yolo,
            "allow_shell": self.allow_shell,
            "allow_adb": self.allow_adb,
            "confirm_edit": self.confirm_edit,
            "plan_steps": self.plan_steps,
            "last_screen": self.last_screen,
            "messages": self.messages,
            "turn_history_view": self.turn_history_view,
            "turn_checkpoints": self.turn_checkpoints,
            "generated_files": self.generated_files,
            "interrupted_state": self.interrupted_state,
            "subagent_pool": self.subagent_pool,
            "usage": self.usage,
            "running": self.running,
            "prompt_queue": self.prompt_queue,
            "cancel_event": self.cancel_event,
            "pending_confirms": self.pending_confirms,
            "_last_step_num": self._last_step_num,
            "_active_turn_id": self._active_turn_id,
            "_worker_thread": getattr(self, "_worker_thread", None),
        }

    def _restore_conv_ctx(self, ctx: dict[str, Any]) -> None:
        self.conversation_id = ctx["id"]
        self.conversation_title = ctx["title"]
        self.conversation_created_at = ctx["created_at"]
        self.target_path = ctx["target_path"]
        self.unrestricted = ctx["unrestricted"]
        self.model = ctx["model"]
        self.enable_thinking = ctx["enable_thinking"]
        self.yolo = ctx["yolo"]
        self.allow_shell = ctx["allow_shell"]
        self.allow_adb = ctx["allow_adb"]
        self.confirm_edit = ctx["confirm_edit"]
        self.guard = la.ScopeGuard(self.target_path, unrestricted=self.unrestricted)
        self.plan_steps = ctx["plan_steps"]
        self.last_screen = ctx["last_screen"]
        self.messages = ctx["messages"]
        self.turn_history_view = ctx["turn_history_view"]
        self.turn_checkpoints = ctx["turn_checkpoints"]
        self.generated_files = ctx["generated_files"]
        self.interrupted_state = ctx["interrupted_state"]
        self.subagent_pool = ctx["subagent_pool"]
        self.usage = ctx["usage"]
        self.running = bool(ctx["running"])
        self.prompt_queue = ctx["prompt_queue"]
        self.cancel_event = ctx["cancel_event"]
        self.pending_confirms = ctx["pending_confirms"]
        self._last_step_num = ctx["_last_step_num"]
        self._active_turn_id = ctx["_active_turn_id"]
        self._worker_thread = ctx.get("_worker_thread")

    def _save_conv_ctx_to_disk(self, ctx: dict[str, Any], force: bool = False) -> None:
        cid = ctx["id"]
        dest = self._conv_path(cid)
        turns = ctx["turn_history_view"]
        if not force and not turns and not dest.exists():
            return
        if ctx["title"] == "Yeni Sohbet" and turns:
            ctx["title"] = _derive_title(turns, "Yeni Sohbet")
        now_ts = int(time.time())
        ls = ctx["last_screen"]
        payload = {
            "id": cid,
            "title": ctx["title"],
            "created_at": ctx["created_at"],
            "updated_at": now_ts,
            "target": str(ctx["target_path"]),
            "unrestricted": ctx["unrestricted"],
            "model": ctx["model"],
            "enable_thinking": ctx["enable_thinking"],
            "yolo": ctx["yolo"],
            "allow_shell": ctx["allow_shell"],
            "allow_adb": ctx["allow_adb"],
            "confirm_edit": ctx["confirm_edit"],
            "plan_steps": list(ctx["plan_steps"]),
            "last_screen": (
                {k: v for k, v in ls.items() if k != "b64"}
                if (isinstance(ls, dict) and ls.get("url"))
                else ls
            ),
            "messages": _sanitize_messages_for_disk(ctx["messages"]),
            "ui_turns": list(turns[-60:]),
            "turn_checkpoints": dict(ctx["turn_checkpoints"]),
            "generated_files": list(ctx["generated_files"]),
            "interrupted_state": ctx["interrupted_state"],
            "subagents": ctx["subagent_pool"].to_disk(),
            "usage": ctx["usage"].to_disk() if hasattr(ctx.get("usage"), "to_disk") else {},
        }
        tmp = dest.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(dest)
        except Exception:
            pass

    def _save_current_conversation(self, force: bool = False, *, conv_id: str | None = None) -> None:
        with self.lock:
            target_cid = conv_id or self.conversation_id
            if target_cid == self.conversation_id:
                self._save_conv_ctx_to_disk(self._snapshot_current_conv_ctx(), force=force)
            else:
                bg = self._bg_runs.get(target_cid)
                if bg is not None:
                    self._save_conv_ctx_to_disk(bg, force=force)

    @staticmethod
    def _sanitize_last_screen(screen: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(screen, dict):
            return None
        url = str(screen.get("url") or "")
        if "/api/media/" in url:
            fname = Path(url.split("?")[0]).name
            if not (MEDIA_DIR / fname).is_file():
                return None
        if not url and not screen.get("b64"):
            return None
        return screen

    def _load_conversation_from_disk(self, conv_id: str) -> bool:
        fp = self._conv_path(conv_id)
        if not fp.exists():
            return False
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            return False

        self.conversation_id = str(data.get("id") or conv_id)
        self.conversation_title = str(data.get("title") or "Yeni Sohbet")
        self.conversation_created_at = int(data.get("created_at") or int(time.time()))

        t_raw = Path(str(data.get("target") or self.target_path))
        if t_raw.exists():
            self.target_path = t_raw.resolve()
            self._remember_target(self.target_path)
        self.unrestricted = bool(data.get("unrestricted", self.unrestricted))
        if data.get("model") in la.AVAILABLE_MODELS:
            self.model = str(data["model"])
        self.enable_thinking = bool(data.get("enable_thinking", self.enable_thinking))
        self.yolo = bool(data.get("yolo", self.yolo))
        self.allow_shell = bool(data.get("allow_shell", self.allow_shell))
        self.allow_adb = bool(data.get("allow_adb", self.allow_adb))
        self.confirm_edit = bool(data.get("confirm_edit", self.confirm_edit))

        self.guard = la.ScopeGuard(self.target_path, unrestricted=self.unrestricted)
        self.plan_steps = list(data.get("plan_steps") or [])
        self.last_screen = self._sanitize_last_screen(data.get("last_screen"))
        self.turn_history_view = list(data.get("ui_turns") or [])
        self.turn_checkpoints = dict(data.get("turn_checkpoints") or {})
        self.generated_files = [str(p) for p in (data.get("generated_files") or []) if p]
        self.interrupted_state = data.get("interrupted_state")
        if self.turn_history_view and self.turn_history_view[-1].get("role") == "assistant" and not self.turn_history_view[-1].get("done"):
            self.turn_history_view[-1]["done"] = True
            self.turn_history_view[-1]["cancelled"] = True
            if not self.interrupted_state:
                last_u = ""
                for t in reversed(self.turn_history_view):
                    if t.get("role") == "user":
                        last_u = str(t.get("text") or "")[:300]
                        break
                self.interrupted_state = {
                    "active": True,
                    "reason": "Önceki oturum beklenmeyen şekilde kapandı / kesildi",
                    "master_goal": last_u,
                    "pending_steps": [str(s.get("title") or "") for s in self.plan_steps if str(s.get("status") or "") in ("pending", "in_progress")],
                    "files_touched": [],
                    "ts": int(time.time()),
                }
        loaded_msgs = list(data.get("messages") or [])
        self.messages = loaded_msgs if loaded_msgs else []
        repaired_cnt = la.sanitize_messages_tool_calls(self.messages)
        self.subagent_pool = la.SubagentPool()
        self.subagent_pool.load_disk(data.get("subagents") or [])
        self.usage = cm_mod.UsageTracker.from_disk(data.get("usage"))
        self._refresh_tools_and_system()
        if repaired_cnt > 0:
            self._save_current_conversation()
        self._persist_state()
        return True

    def _remember_target(self, path: Path) -> None:
        s = str(path.resolve())
        self.recent_targets = [s] + [x for x in self.recent_targets if x != s]
        self.recent_targets = self.recent_targets[:8]

    def _persist_state(self) -> None:
        _save_ui_state(
            {
                "target": str(self.target_path),
                "unrestricted": self.unrestricted,
                "model": self.model,
                "enable_thinking": self.enable_thinking,
                "yolo": self.yolo,
                "allow_shell": self.allow_shell,
                "allow_adb": self.allow_adb,
                "confirm_edit": self.confirm_edit,
                "plan_mode": self.plan_mode,
                "agent_mode": self.agent_mode,
                "image_mode": self.image_mode,
                "image_aspect": self.image_aspect,
                "image_steps": self.image_steps,
                "image_model": self.image_model,
                "music_mode": self.music_mode,
                "music_genre": self.music_genre,
                "music_vocal_mode": self.music_vocal_mode,
                "music_length": self.music_length,
                "music_model": self.music_model,
                "music_lm_model": self.music_lm_model,
                "skydive_mode": self.skydive_mode,
                "idle_sleep_sec": self.idle_sleep_sec,
                "recent_targets": self.recent_targets,
                "active_conversation_id": getattr(self, "conversation_id", ""),
            }
        )

    def touch_activity(self) -> None:
        self.last_activity_ts = time.monotonic()

    def enter_passive_mode(self, reason: str = "manual") -> dict[str, Any]:
        with self.lock:
            if self.running or self.prompt_queue:
                if reason == "manual":
                    raise RuntimeError("Ajan aktif görev yürütürken pasife alınamaz; önce durdurun.")
                return self.state_snapshot()
            if self.passive_mode:
                return self.state_snapshot()
            self._mcp_gen += 1
            connected_names = list(self.mcp._conns.keys())
            boot_names = [*(n for n, _ in self._pending_boot_mcp), *self._booting_mcp_names]
            self._suspended_mcp_names = list(dict.fromkeys([*self._suspended_mcp_names, *connected_names, *boot_names]))

        unloaded = la.unload_idle_models(self.base_url)
        comfy_stopped = la.ig.stop_comfyui()
        acestep_stopped = False
        with contextlib.suppress(Exception):
            import music_gen as mg_mod
            acestep_stopped = bool(mg_mod.stop_server())
        stt_unloaded = VOICE_STT.unload_models(cuda_only=True)
        la.close_browser_bridge()
        for srv_name in connected_names:
            try:
                self.mcp.disconnect_server(srv_name)
            except Exception:
                pass

        with self.lock:
            self.passive_mode = True
            self._gpu_cache = None
            self._refresh_tools_and_system()
            snap = self.state_snapshot()

        parts: list[str] = []
        if unloaded:
            parts.append(f"model bellekten boşaltıldı ({', '.join(unloaded)})")
        if comfy_stopped:
            parts.append("ComfyUI görsel motoru uyutuldu")
        if acestep_stopped:
            parts.append("ACE-Step müzik sunucusu kapatıldı")
        if stt_unloaded:
            parts.append("Whisper GPU önbelleği boşaltıldı")
        if connected_names:
            parts.append(f"{len(connected_names)} MCP süreci uyutuldu")
        detail = ", ".join(parts) if parts else "GPU/RAM serbest bırakıldı"
        self.broadcast({"type": "status", "level": "info", "text": f"Pasif Mod aktif: {detail}."})
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def wake_from_passive(self, preload_model: bool = False) -> dict[str, Any]:
        self.touch_activity()
        with self.lock:
            was_passive = self.passive_mode
            to_restore = list(self._suspended_mcp_names)
            self._suspended_mcp_names.clear()
            self.passive_mode = False
            model_id = self.model

        if was_passive and to_restore:
            file_cfg = _load_mcp_json_file()
            in_mem = self.mcp.export_servers()
            entries = [
                (srv_name, dict(cfg))
                for srv_name in to_restore
                if (cfg := (file_cfg.get(srv_name) or in_mem.get(srv_name))) and bool(cfg.get("enabled", True))
            ]
            if entries:
                gen = self._mcp_gen
                self.mcp.connect_servers_parallel(
                    entries,
                    cancel_check=lambda: self.passive_mode or self._mcp_gen != gen,
                )

        self.ensure_router()
        if preload_model and self.providers.is_local_llama_model(model_id):
            la.load_model_on_router(self.base_url, model_id)

        with self.lock:
            self._refresh_tools_and_system()
            snap = self.state_snapshot()
        if was_passive:
            self.broadcast({"type": "status", "level": "info", "text": "Ajan pasif moddan uyandırıldı."})
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def start_mcp_boot_async(self) -> None:
        """Connect registered MCP servers in parallel on a daemon thread without blocking server startup."""
        with self.lock:
            entries = list(self._pending_boot_mcp)
            self._pending_boot_mcp.clear()
            self._booting_mcp_names = [n for n, _ in entries]
            gen = self._mcp_gen
        if not entries:
            return

        def _worker() -> None:
            def _on_done(_name: str, ok: bool, _msg: str) -> None:
                if not ok or self.passive_mode or self._mcp_gen != gen:
                    return
                with self.lock:
                    self._refresh_tools_and_system()
                    snap = self.state_snapshot()
                self.broadcast({"type": "state_sync", "state": snap})

            try:
                self.mcp.connect_servers_parallel(
                    entries,
                    on_server_done=_on_done,
                    cancel_check=lambda: self.passive_mode or self._mcp_gen != gen,
                )
            finally:
                with self.lock:
                    if self._mcp_gen == gen:
                        self._booting_mcp_names = []
            if not self.passive_mode and self._mcp_gen == gen:
                with self.lock:
                    self._refresh_tools_and_system()
                    snap = self.state_snapshot()
                self.broadcast({"type": "state_sync", "state": snap})

        threading.Thread(target=_worker, daemon=True, name="web-agent-mcp-boot").start()

    def _refresh_tools_and_system(
        self,
        plan_mode_override: bool | None = None,
        image_mode_override: bool | None = None,
        music_mode_override: bool | None = None,
        skydive_mode_override: bool | None = None,
    ) -> None:
        effective_shell = self.allow_shell and (self.target_path.is_dir() or self.unrestricted)
        effective_adb = self.allow_adb and (self.target_path.is_dir() or self.unrestricted)
        pm = self.plan_mode if plan_mode_override is None else plan_mode_override
        im = self.image_mode if image_mode_override is None else image_mode_override
        mm = self.music_mode if music_mode_override is None else music_mode_override
        sm = self.skydive_mode if skydive_mode_override is None else skydive_mode_override
        if im:
            pm = False
            mm = False
            sm = False
        elif mm:
            pm = False
            sm = False
        elif sm:
            pm = False
        self.tools, self.direct_map = la.build_builtin_tools(
            effective_shell,
            effective_adb,
            self.mcp,
            plan_mode=pm,
            image_mode=im,
            music_mode=mm,
            skydive_mode=sm,
            allow_self_dev=self.guard.can_access_self(),
        )
        sys_msg = la.build_system_prompt(
            self.guard,
            effective_shell,
            effective_adb,
            self.mcp,
            extra_memory=self._recent_memory_context(),
            plan_mode=pm,
            subagent_pool=self.subagent_pool,
            image_mode=im,
            image_aspect=self.image_aspect,
            image_steps=self.image_steps,
            image_model=self.image_model,
            music_mode=mm,
            music_genre=self.music_genre,
            music_vocal_mode=self.music_vocal_mode,
            music_length=self.music_length,
            music_model=self.music_model,
            music_lm_model=self.music_lm_model,
            skydive_mode=sm,
        )
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0]["content"] = sys_msg
        else:
            self.messages.insert(0, {"role": "system", "content": sys_msg})

    def _queue_snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                {
                    "id": item["id"],
                    "prompt": item["prompt"],
                    "image_count": len(item.get("images") or []),
                    "file_count": len(item.get("files") or []),
                }
                for item in self.prompt_queue
            ]

    def update_queued_prompt(self, qid: str, new_prompt: str) -> tuple[bool, list[dict[str, Any]]]:
        clean = str(new_prompt or "").strip()
        found = False
        with self.lock:
            for it in self.prompt_queue:
                if it.get("id") == qid:
                    if not clean and not (it.get("images") or it.get("files")):
                        raise ValueError("Sıradaki mesaj boş olamaz.")
                    it["prompt"] = clean
                    found = True
                    break
            snap = self._queue_snapshot()
        if found:
            self.broadcast({"type": "queue_updated", "queued_prompts": snap})
        return found, snap

    def remove_queued_prompt(self, qid: str) -> list[dict[str, Any]]:
        with self.lock:
            self.prompt_queue = [it for it in self.prompt_queue if it.get("id") != qid]
            snap = self._queue_snapshot()
        self.broadcast({"type": "queue_updated", "queued_prompts": snap})
        return snap

    def clear_prompt_queue(self) -> list[dict[str, Any]]:
        with self.lock:
            self.prompt_queue.clear()
        self.broadcast({"type": "queue_updated", "queued_prompts": []})
        return []

    def _get_installed_cached(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = time.monotonic()
        if not force and self._installed_cache is not None and (now - self._installed_cache[0]) < 12.0:
            return self._installed_cache[1]
        data = hub_mod.list_installed_models()
        self._installed_cache = (now, data)
        return data

    def _get_optional_services_cached(self) -> dict[str, bool]:
        now = time.monotonic()
        if self._opt_services_cache is not None and (now - self._opt_services_cache[0]) < 30.0:
            return self._opt_services_cache[1]
        data = {
            "comfyui": bool(core_paths.find_comfyui_dir()),
            "acestep": bool(core_paths.find_acestep_dir()),
            "adb": bool(core_paths.find_adb_exe()),
        }
        self._opt_services_cache = (now, data)
        return data

    def _get_live_router_models_ctx_cached(self) -> dict[str, int]:
        """Read actual runtime/preset context windows from local llama-server /models (8s TTL)."""
        now = time.monotonic()
        if self._router_ctx_cache is not None and (now - self._router_ctx_cache[0]) < 8.0:
            return self._router_ctx_cache[1]
        root = str(self.base_url or "http://127.0.0.1:8080/v1").rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3]
        out: dict[str, int] = {}
        try:
            with httpx.Client(timeout=0.5) as hc:
                r = hc.get(f"{root}/models")
                if r.status_code == 200:
                    for item in r.json().get("data") or []:
                        mid = str(item.get("id") or "").strip()
                        ctx = cm_mod.extract_context_window_from_meta(item)
                        if mid and ctx:
                            out[mid] = ctx
        except Exception:
            pass
        self._router_ctx_cache = (now, out)
        return out

    def _local_llama_models_catalog(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        labels = {
            la.SMART_MODEL: ("Qwen 3.6 · 35B Vision", True),
            la.QWEN4_MODEL: ("Qwen 4 · 35B Heretic", True),
            la.FAST_MODEL: ("Qwythos · 9B Hızlı", False),
        }
        installed = self._get_installed_cached()
        live_ctx_map = self._get_live_router_models_ctx_cached()
        installed_map = {m["id"]: m for m in installed}

        def _resolve_local_ctx(mid: str) -> int:
            if mid in live_ctx_map and live_ctx_map[mid] > 0:
                return int(live_ctx_map[mid])
            rec = installed_map.get(mid) or {}
            if int(rec.get("ctx_size") or 0) > 0:
                return int(rec["ctx_size"])
            if int(rec.get("train_ctx") or 0) > 0:
                return int(rec["train_ctx"])
            return cm_mod.resolve_local_llama_context(mid, base_url=self.base_url, allow_http=False) or cm_mod.DEFAULT_CONTEXT_WINDOW

        for mid, (lbl, vis) in labels.items():
            if mid in installed_map or mid in live_ctx_map:
                rec = installed_map.get(mid) or {}
                items.append({
                    "id": mid,
                    "label": lbl,
                    "vision": bool(rec.get("vision", vis)),
                    "context_window": _resolve_local_ctx(mid),
                })
                seen.add(mid)
        for m in installed:
            mid = m["id"]
            if mid not in seen:
                items.append({
                    "id": mid,
                    "label": mid,
                    "vision": bool(m.get("vision", False)),
                    "context_window": _resolve_local_ctx(mid),
                })
                seen.add(mid)
        for mid in live_ctx_map:
            if mid not in seen:
                items.append({
                    "id": mid,
                    "label": mid,
                    "vision": False,
                    "context_window": _resolve_local_ctx(mid),
                })
                seen.add(mid)
        cm_mod.register_models_context(items)
        return items

    def _active_context_window(
        self,
        model_id: str | None = None,
        all_models: list[dict[str, Any]] | None = None,
    ) -> int:
        mid = str(model_id or self.model or "")
        if not mid:
            return 0
        models = all_models
        if models is None:
            models = self.providers.list_all_models(
                local_llama_models=self._local_llama_models_catalog(),
                non_blocking=True,
            )
        for m in models or []:
            if m.get("id") == mid:
                try:
                    return int(m.get("context_window") or 0)
                except (TypeError, ValueError):
                    return 0
        return 0

    def state_snapshot(self) -> dict[str, Any]:
        with self.lock:
            scope_mode = "unrestricted" if self.unrestricted else ("file" if self.guard.single_file else "folder")
            local_catalog = self._local_llama_models_catalog()
            all_models = self.providers.list_all_models(
                local_llama_models=local_catalog,
                non_blocking=True,
                for_dropdown=True,
                active_model_id=self.model,
            )
            if not all_models:
                all_models = [{**m, "provider": "local", "is_local": True, "raw_id": m["id"]} for m in local_catalog]
            if not self.model and all_models:
                self.model = str(all_models[0]["id"])
            prov_list = self.providers.list_providers()
            has_local_gguf = bool(self._get_installed_cached())
            connected_provs = [p for p in prov_list if p["connected"] and not p["is_local"]]
            needs_onboarding = (not has_local_gguf) and (len(connected_provs) == 0)
            opt_services = self._get_optional_services_cached()
            return {
                "boot_id": BOOT_ID,
                "self_upgrade_enabled": bool(os.environ.get("LOCALAI_SUPERVISOR_URL")),
                "conversation_id": self.conversation_id,
                "conversation_title": self.conversation_title,
                "conversations": self.list_conversations(),
                "target": str(self.target_path),
                "target_name": self.target_path.name or str(self.target_path),
                "is_dir": self.target_path.is_dir(),
                "scope_mode": scope_mode,
                "model": self.model,
                "models": all_models,
                "providers": prov_list,
                "usage": self.usage.to_dict(
                    messages=self.messages,
                    model_id=self.model,
                    context_window=self._active_context_window(self.model, all_models),
                ),
                "agent_mode": self.agent_mode,
                "needs_onboarding": needs_onboarding,
                "optional_services": opt_services,
                "enable_thinking": self.enable_thinking,
                "yolo": self.yolo,
                "allow_shell": self.allow_shell,
                "allow_adb": self.allow_adb,
                "confirm_edit": self.confirm_edit,
                "plan_mode": self.plan_mode,
                "agent_mode": self.agent_mode,
                "image_mode": self.image_mode,
                "image_aspect": self.image_aspect,
                "image_steps": self.image_steps,
                "image_model": self.image_model,
                "music_mode": self.music_mode,
                "music_genre": self.music_genre,
                "music_vocal_mode": self.music_vocal_mode,
                "music_length": self.music_length,
                "music_model": self.music_model,
                "music_lm_model": self.music_lm_model,
                "skydive_mode": self.skydive_mode,
                "skydive_active": skydive_mod.SKYDIVE.safety.active,
                "skydive_paused": skydive_mod.SKYDIVE.safety.paused,
                "skydive_auto_hide": bool(ds_mod.load_skydive_config().get("auto_hide_window", True)),
                "skydive_auto_hide_window": bool(ds_mod.load_skydive_config().get("auto_hide_window", True)),
                "skydive_config": ds_mod.load_skydive_config(),
                "music_gen": mg.available_music_summary(check_health=False),
                "music_genres": [
                    {"id": gid, "label": g["label"], "bpm": g["bpm"], "key_scale": g["key_scale"]}
                    for gid, g in mg.MUSIC_GENRES.items()
                ],
                "music_durations": mg.MUSIC_DURATIONS,
                "image_gen": la.ig.available_models_summary(),
                "running": self.running,
                "running_conv_ids": self._running_conv_ids(),
                "passive_mode": self.passive_mode,
                "idle_sleep_sec": self.idle_sleep_sec,
                "queued_prompts": self._queue_snapshot(),
                "subagents": self.subagent_pool.inspector_snapshot(),
                "recent_targets": list(self.recent_targets),
                "plan_steps": list(self.plan_steps),
                "interrupted_state": self.interrupted_state,
                "last_screen": self._sanitize_last_screen(self.last_screen),
                "mcp": self.mcp_details(),
                "message_count": max(0, len(self.messages) - 1),
                "history": list(self.turn_history_view[-60:]),
                "base_url": self.base_url,
            }

    def mcp_details(self) -> dict[str, Any]:
        summary = self.mcp.status_summary()
        file_cfg = _load_mcp_json_file()
        in_mem_cfg = self.mcp.export_servers()
        merged_names = list(dict.fromkeys([*file_cfg.keys(), *in_mem_cfg.keys(), *summary["connected"].keys()]))
        servers: list[dict[str, Any]] = []
        for name in merged_names:
            cfg = file_cfg.get(name) or in_mem_cfg.get(name) or {}
            connected_count = summary["connected"].get(name)
            t_type = str(cfg.get("type") or cfg.get("transport") or ("http" if cfg.get("url") else "stdio")).lower()
            target_str = str(
                cfg.get("url")
                or f"{cfg.get('command', '')} {' '.join(str(a) for a in (cfg.get('args') or []))}".strip()
                or "session"
            )
            servers.append(
                {
                    "name": name,
                    "connected": connected_count is not None,
                    "tool_count": connected_count or 0,
                    "enabled_in_config": bool(cfg.get("enabled", True)),
                    "transport": t_type,
                    "target": target_str,
                    "command": cfg.get("command") or "",
                    "args": list(cfg.get("args") or []),
                    "url": cfg.get("url") or "",
                    "env_masked": _redact_kv(cfg.get("env")),
                    "headers_masked": _redact_kv(cfg.get("headers")),
                    "in_config_file": name in file_cfg,
                    "error": summary["errors"].get(name),
                }
            )
        return {
            "servers": servers,
            "connected": summary["connected"],
            "errors": summary["errors"],
            "total_tools": sum(summary["connected"].values()),
        }

    def mcp_add_or_import(self, body: dict[str, Any]) -> tuple[bool, str]:
        """Connect + optionally persist structured STDIO/HTTP/SSE server OR mcpServers JSON."""
        raw_json = str(body.get("json_text") or "").strip()
        save_cfg = bool(body.get("save", True))

        if raw_json:
            entries = _parse_mcp_json_text(raw_json)
        else:
            name = str(body.get("name") or "").strip()
            if not name:
                raise ValueError("Sunucu adı gereklidir.")
            transport = str(body.get("transport") or "").strip().lower()
            target_legacy = str(body.get("target") or "").strip()

            # Support both pro structured fields AND simple one-line fallback
            if not transport:
                if body.get("url") or target_legacy.startswith(("http://", "https://")):
                    transport = "http"
                else:
                    transport = "stdio"

            cfg: dict[str, Any] = {"enabled": True}
            if transport in ("http", "sse", "streamable_http"):
                url = str(body.get("url") or target_legacy).strip()
                if not url.startswith(("http://", "https://")):
                    raise ValueError("Geçerli bir http:// veya https:// URL giriniz.")
                cfg["url"] = url
                if transport == "sse":
                    cfg["type"] = "sse"
                elif transport in ("http", "streamable_http"):
                    cfg["type"] = "http"
                headers = {str(k).strip(): str(v) for k, v in (body.get("headers") or {}).items() if str(k).strip()}
                if headers:
                    cfg["headers"] = headers
            else:
                cmd = str(body.get("command") or "").strip()
                args = _parse_args_field(body.get("args"))
                if not cmd and target_legacy:
                    parts = _parse_args_field(target_legacy)
                    if parts:
                        cmd, args = parts[0], parts[1:]
                if not cmd:
                    raise ValueError("STDIO komutu (ör. npx, uvx, python) gereklidir.")
                cfg["command"] = cmd
                cfg["args"] = args
                env_map = {str(k).strip(): str(v) for k, v in (body.get("env") or {}).items() if str(k).strip()}
                if env_map:
                    cfg["env"] = env_map
                if str(body.get("cwd") or "").strip():
                    cfg["cwd"] = str(body["cwd"]).strip()
            entries = {name: cfg}

        msgs: list[str] = []
        any_ok = False
        file_cfg = _load_mcp_json_file()
        for srv_name, cfg in entries.items():
            if srv_name in self.mcp._conns:
                self.mcp.disconnect_server(srv_name)
            if bool(cfg.get("enabled", True)):
                ok, msg = self.mcp.connect_server(srv_name, cfg)
                msgs.append(msg)
                if ok:
                    any_ok = True
                    if save_cfg:
                        file_cfg[srv_name] = cfg
            else:
                self.mcp._configured[srv_name] = cfg
                if save_cfg:
                    file_cfg[srv_name] = cfg
                msgs.append(f"'{srv_name}' devre dışı olarak eklendi.")
                any_ok = True

        if save_cfg and any_ok:
            _save_mcp_json_file(file_cfg)
        with self.lock:
            self._refresh_tools_and_system()
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return any_ok, " | ".join(msgs)

    def mcp_toggle_server(self, name: str, enabled: bool) -> tuple[bool, str]:
        if self.passive_mode:
            self.wake_from_passive(preload_model=False)
        else:
            self.touch_activity()
        srv = name.strip()
        if not srv:
            raise ValueError("Sunucu adı gereklidir.")
        file_cfg = _load_mcp_json_file()
        if enabled:
            cfg = file_cfg.get(srv) or self.mcp.export_servers().get(srv)
            if cfg is None:
                raise ValueError(f"'{srv}' yapılandırmada bulunamadı.")
            cfg["enabled"] = True
            ok, msg = self.mcp.connect_server(srv, cfg)
            if ok and srv in file_cfg:
                file_cfg[srv]["enabled"] = True
                _save_mcp_json_file(file_cfg)
        else:
            ok, msg = self.mcp.disconnect_server(srv)
            if srv in file_cfg:
                file_cfg[srv]["enabled"] = False
                _save_mcp_json_file(file_cfg)
        with self.lock:
            self._refresh_tools_and_system()
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return ok, msg

    def mcp_reconnect_server(self, name: str) -> tuple[bool, str]:
        if self.passive_mode:
            self.wake_from_passive(preload_model=False)
        else:
            self.touch_activity()
        srv = name.strip()
        ok, msg = self.mcp.reconnect_server(srv)
        with self.lock:
            self._refresh_tools_and_system()
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return ok, msg

    def mcp_remove_server(self, name: str) -> tuple[bool, str]:
        srv = name.strip()
        ok, msg = self.mcp.remove_server(srv)
        file_cfg = _load_mcp_json_file()
        if srv in file_cfg:
            file_cfg.pop(srv, None)
            _save_mcp_json_file(file_cfg)
            ok = True
            msg = f"'{srv}' yapılandırmadan ve oturumdan kaldırıldı."
        with self.lock:
            self._refresh_tools_and_system()
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return ok, msg

    def mcp_apply_full_json(self, json_text: str) -> tuple[bool, str]:
        entries = _parse_mcp_json_text(json_text)
        cur_names = set(self.mcp.export_servers().keys())
        for removed in cur_names - set(entries.keys()):
            self.mcp.remove_server(removed)
        results: list[str] = []
        for srv_name, cfg in entries.items():
            self.mcp.disconnect_server(srv_name)
            if bool(cfg.get("enabled", True)):
                _ok, msg = self.mcp.connect_server(srv_name, cfg)
                results.append(msg)
            else:
                self.mcp._configured[srv_name] = cfg
                results.append(f"'{srv_name}' devre dışı bırakıldı.")
        _save_mcp_json_file(entries)
        with self.lock:
            self._refresh_tools_and_system()
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return True, " | ".join(results)

    def broadcast(self, event: dict[str, Any]) -> None:
        loop = self.loop
        if loop is None or not self.clients:
            return
        payload = json.dumps(event, ensure_ascii=False)

        async def _send_all() -> None:
            dead: list[WebSocket] = []
            for ws in list(self.clients):
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self.clients.discard(ws)

        try:
            asyncio.run_coroutine_threadsafe(_send_all(), loop)
        except Exception:
            pass

    def _emit_hook(self, event: dict[str, Any], *, conv_id: str | None = None) -> None:
        self.touch_activity()
        target_cid = conv_id or self.conversation_id
        is_active = target_cid == self.conversation_id
        etype = event.get("type")
        if etype in ("image_preview", "music_preview", "reasoning_discard"):
            if is_active:
                self.broadcast(event)
            return
        if etype == "music_track":
            src_path = Path(str(event.get("path") or ""))
            track_id = f"trk_{uuid.uuid4().hex[:8]}"
            cid_safe = _safe_id(target_cid)
            audio_url = ""
            cover_url = ""
            if src_path.is_file():
                MEDIA_DIR.mkdir(parents=True, exist_ok=True)
                audio_ext = src_path.suffix.lower() or ".mp3"
                audio_fname = f"{cid_safe}_music_{track_id}{audio_ext}"
                with contextlib.suppress(Exception):
                    shutil.copy2(src_path, MEDIA_DIR / audio_fname)
                    audio_url = f"/api/media/{audio_fname}"
            cover_fname = f"{cid_safe}_cover_{track_id}.jpg"
            with contextlib.suppress(Exception):
                mc_mod.generate_cover_art(
                    MEDIA_DIR / cover_fname,
                    title=str(event.get("title") or "LocalAI Track"),
                    genre=str(event.get("genre") or "custom"),
                    genre_label=str(event.get("genre_label") or ""),
                    prompt=str(event.get("prompt") or ""),
                    bpm=int(event.get("bpm") or 0),
                )
                cover_url = f"/api/media/{cover_fname}"
            comfy_info = la.ig.available_models_summary()
            comfy_ok = bool(
                comfy_info.get("comfy_exists")
                and (comfy_info.get("noctq_v4") or comfy_info.get("moss_sft") or int(comfy_info.get("custom_count") or 0) > 0)
            )
            track_obj = {
                "id": track_id,
                "conv_id": target_cid,
                "title": str(event.get("title") or "LocalAI Track"),
                "genre": str(event.get("genre") or "custom"),
                "genre_label": str(event.get("genre_label") or ""),
                "vocal_mode": str(event.get("vocal_mode") or "vocal"),
                "vocal_lang": str(event.get("vocal_lang") or "auto"),
                "duration_seconds": float(event.get("duration_seconds") or 0),
                "bpm": int(event.get("bpm") or 0),
                "key_scale": str(event.get("key_scale") or ""),
                "prompt": str(event.get("prompt") or ""),
                "lyrics": str(event.get("lyrics") or ""),
                "size_kb": int(event.get("size_kb") or 0),
                "audio_url": audio_url,
                "cover_url": cover_url,
                "cover_is_ai": False,
                "comfy_available": comfy_ok,
                "filename": str(event.get("filename") or src_path.name),
            }
            with self.lock:
                is_active = target_cid == self.conversation_id
                bg = None if is_active else self._bg_runs.get(target_cid)
                if is_active or bg is not None:
                    turns_list = self.turn_history_view if is_active else bg["turn_history_view"]
                    if turns_list and turns_list[-1].get("role") == "assistant":
                        turns_list[-1].setdefault("blocks", []).append({"kind": "music", "track": track_obj})
            self._save_current_conversation(conv_id=target_cid)
            if is_active:
                self.broadcast({"type": "music_track", "track": track_obj})
            return
        saved_tool_media: list[dict[str, Any]] = []
        if etype == "tool_end" and event.get("images"):
            imgs = event["images"]
            t_name = str(event.get("name") or "")
            for im in imgs[:3]:
                try:
                    mime = str(im.get("mime") or "")
                    if mime.startswith("image/"):
                        murl = _save_media_data(target_cid, im["mime"], im["b64"])
                    else:
                        murl = _save_media_data_raw(target_cid, f"data:{mime};base64,{im['b64']}")
                    saved_tool_media.append({"url": murl, "mime": mime})
                except Exception:
                    pass
            if imgs:
                last_url = saved_tool_media[-1]["url"] if saved_tool_media else _save_media_data(
                    target_cid, imgs[-1]["mime"], imgs[-1]["b64"]
                )
                scr_obj = {
                    "url": last_url,
                    "mime": imgs[-1]["mime"],
                    "b64": imgs[-1]["b64"],
                    "info": str(event.get("result", "")).splitlines()[0],
                    "ts": int(time.time()),
                }
                with self.lock:
                    if target_cid == self.conversation_id:
                        self.last_screen = scr_obj
                    elif target_cid in self._bg_runs:
                        self._bg_runs[target_cid]["last_screen"] = scr_obj
            if saved_tool_media:
                event = dict(event)
                cap_line = str(event.get("result") or "").splitlines()[0][:180]
                event["media_items"] = [
                    {
                        "url": m["url"],
                        "mime": m["mime"],
                        "tool": t_name,
                        "caption": cap_line,
                    }
                    for m in saved_tool_media
                ]
        need_save = etype in ("plan", "plan_artifact", "tool_end", "diff", "subagent_done", "turn_done")
        subagent_snap = None
        with self.lock:
            is_active = target_cid == self.conversation_id
            bg = None if is_active else self._bg_runs.get(target_cid)
            if not is_active and bg is None:
                return
            if etype == "step" and not event.get("agent"):
                if is_active:
                    self._last_step_num = int(event.get("step") or 0)
                else:
                    bg["_last_step_num"] = int(event.get("step") or 0)
            if etype == "plan":
                if is_active:
                    self.plan_steps = list(event.get("steps") or [])
                else:
                    bg["plan_steps"] = list(event.get("steps") or [])
            turns_list = self.turn_history_view if is_active else bg["turn_history_view"]
            cur = (
                turns_list[-1]
                if (turns_list and turns_list[-1].get("role") == "assistant")
                else None
            )
            if cur is not None:
                blocks = cur.setdefault("blocks", [])
                agent = event.get("agent")
                if etype == "reasoning_done" and not agent:
                    rtxt = str(event.get("text") or "").strip()
                    if rtxt:
                        blocks.append({"kind": "thought", "text": rtxt})
                elif etype == "content_delta" and not agent:
                    delta = str(event.get("delta") or "")
                    if delta:
                        if blocks and blocks[-1].get("kind") == "text":
                            blocks[-1]["text"] += delta
                        else:
                            blocks.append({"kind": "text", "text": delta})
                elif etype == "tool_start" and not agent:
                    blocks.append(
                        {
                            "kind": "tool",
                            "name": event.get("name"),
                            "args": event.get("args") or {},
                            "result": "",
                            "done": False,
                            "images": [],
                        }
                    )
                elif etype == "tool_end" and not agent:
                    for blk in reversed(blocks):
                        if blk.get("kind") == "tool" and blk.get("name") == event.get("name") and not blk.get("done"):
                            res_txt = str(event.get("result") or "")[:1500]
                            blk["result"] = res_txt
                            blk["is_error"] = bool(event.get("is_error")) or res_txt.startswith(
                                ("Hata:", "Araç hatası:", "ERİŞİM ENGELLENDİ:", "Kullanıcı")
                            )
                            blk["images"] = list(saved_tool_media[:2])
                            blk["done"] = True
                            break
                if etype == "tool_end" and saved_tool_media:
                    cap_line = str(event.get("result") or "").splitlines()[0][:180]
                    blocks.append(
                        {
                            "kind": "media",
                            "tool": str(event.get("name") or ""),
                            "caption": cap_line,
                            "images": list(saved_tool_media[:3]),
                        }
                    )
                elif etype == "diff":
                    blocks.append(
                        {"kind": "diff", "filename": event.get("filename"), "diff": str(event.get("diff") or "")[:3000]}
                    )
                elif etype == "subagents_start":
                    blocks.append(
                        {
                            "kind": "subagents",
                            "tasks": [
                                {
                                    "id": t.get("id") or "",
                                    "agent": t.get("agent") or t.get("role") or "",
                                    "role": t.get("role"),
                                    "subpath": t.get("subpath") or "",
                                    "resumed": bool(t.get("resumed", False)),
                                    "elapsed": None,
                                    "done": False,
                                }
                                for t in (event.get("tasks") or [])
                            ],
                        }
                    )
                elif etype == "subagent_done":
                    ev_agent = event.get("agent")
                    for blk in reversed(blocks):
                        if blk.get("kind") == "subagents":
                            matched = False
                            for t in blk.get("tasks", []):
                                if not t.get("done") and (
                                    (ev_agent and t.get("agent") == ev_agent)
                                    or (not ev_agent and t.get("role") == event.get("role"))
                                ):
                                    t["done"] = True
                                    t["elapsed"] = event.get("elapsed")
                                    t["turns"] = event.get("turns")
                                    matched = True
                                    break
                            if matched:
                                break
                elif etype == "status" and not agent:
                    blocks.append(
                        {"kind": "notice", "level": event.get("level", "info"), "text": str(event.get("text") or "")}
                    )
                elif etype == "plan_artifact":
                    blocks.append(
                        {
                            "kind": "plan_artifact",
                            "id": str(event.get("id") or ""),
                            "title": str(event.get("title") or "Uygulama Planı"),
                            "markdown": str(event.get("markdown") or ""),
                            "steps": list(event.get("steps") or []),
                            "status": str(event.get("status") or "pending"),
                        }
                    )
                elif etype == "turn_done":
                    cur["done"] = True
                    cur["cancelled"] = bool(event.get("cancelled", False))
                    ftxt = str(event.get("text") or "")
                    if ftxt and (not blocks or blocks[-1].get("kind") != "text"):
                        blocks.append({"kind": "text", "text": ftxt})
                    tid = str(cur.get("turn_id") or "")
                    if tid:
                        touched: list[str] = []
                        for t in reversed(turns_list):
                            if t.get("role") == "user" and t.get("turn_id") == tid:
                                touched = list(t.get("files_touched") or [])
                                break
                        event = dict(event)
                        event["turn_id"] = tid
                        event["files_touched"] = touched
            if is_active and etype in ("subagents_start", "subagent_done"):
                subagent_snap = self.subagent_pool.inspector_snapshot()
        if need_save:
            self._save_current_conversation(conv_id=target_cid)
        if is_active:
            self.broadcast(event)
            if subagent_snap is not None:
                self.broadcast({"type": "subagent_pool", "subagents": subagent_snap})

    def _confirm_hook(self, prompt_text: str, details: dict[str, Any], *, conv_id: str | None = None) -> bool:
        target_cid = conv_id or self.conversation_id
        with self.lock:
            is_active = target_cid == self.conversation_id
            bg = None if is_active else self._bg_runs.get(target_cid)
            if is_active:
                if self.yolo:
                    return True
                pending_map = self.pending_confirms
                cancel_ev = self.cancel_event
            elif bg is not None:
                if bg.get("yolo"):
                    return True
                pending_map = bg["pending_confirms"]
                cancel_ev = bg["cancel_event"]
            else:
                return False
            cid = uuid.uuid4().hex[:10]
            ev = threading.Event()
            entry = {"event": ev, "approved": False, "prompt": prompt_text, "details": details}
            pending_map[cid] = entry
        if is_active:
            self.broadcast({"type": "confirm_request", "id": cid, "prompt": prompt_text, "details": details})
        else:
            bg_title = (bg or {}).get("title") or "Arka plan sohbeti"
            self.broadcast({"type": "status", "level": "warn", "text": f"Onay bekliyor ({bg_title}) — kenar çubuğundan açıp onaylayabilirsiniz."})

        deadline = time.monotonic() + 300.0
        while not ev.is_set():
            if cancel_ev.is_set() or time.monotonic() > deadline:
                with self.lock:
                    pending_map.pop(cid, None)
                return False
            ev.wait(timeout=0.2)

        with self.lock:
            res = pending_map.pop(cid, entry)
        return bool(res.get("approved", False))

    def resolve_confirm(self, cid: str, approved: bool, enable_yolo: bool = False) -> bool:
        with self.lock:
            if enable_yolo and approved:
                self.yolo = True
                self._persist_state()
                for item in self.pending_confirms.values():
                    item["approved"] = True
                    item["event"].set()
                self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
                return True
            item = self.pending_confirms.get(cid)
            if item is None:
                return False
            item["approved"] = bool(approved)
            item["event"].set()
            return True

    def update_config(self, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if "target" in body and body["target"]:
                p = Path(str(body["target"]).strip().strip('"').strip("'"))
                if not p.exists():
                    raise FileNotFoundError(f"Hedef bulunamadı: {p}")
                prev_is_dir = self.target_path.is_dir()
                self.target_path = p.resolve()
                self._remember_target(self.target_path)
                if getattr(self, "ide_watcher", None) is not None:
                    try:
                        self.ide_watcher.watch(self.target_path)
                        self.broadcast_ide({"type": "root_changed", "root": str(self.target_path)})
                    except Exception:
                        pass
                if not prev_is_dir and self.target_path.is_dir() and "allow_shell" not in body:
                    self.allow_shell = True
                elif self.target_path.is_file() and not bool(body.get("unrestricted", self.unrestricted)):
                    self.allow_shell = False
                    self.allow_adb = False
            if "unrestricted" in body:
                self.unrestricted = bool(body["unrestricted"])
            if "model" in body and str(body["model"] or "").strip():
                self.model = str(body["model"]).strip()
            if "agent_mode" in body:
                am = str(body["agent_mode"] or "build").strip().lower()
                if am in ("ask", "plan", "build"):
                    self.agent_mode = am
                    self.plan_mode = (am == "plan")
                    if am == "plan":
                        self.image_mode = False
                        self.music_mode = False
                        self.skydive_mode = False
            if "enable_thinking" in body:
                self.enable_thinking = bool(body["enable_thinking"])
            if "yolo" in body:
                self.yolo = bool(body["yolo"])
            if "allow_shell" in body:
                self.allow_shell = bool(body["allow_shell"])
            if "allow_adb" in body:
                self.allow_adb = bool(body["allow_adb"])
            if "confirm_edit" in body:
                self.confirm_edit = bool(body["confirm_edit"])
            if "plan_mode" in body:
                self.plan_mode = bool(body["plan_mode"])
                if self.plan_mode:
                    self.image_mode = False
                    self.music_mode = False
                    self.skydive_mode = False
                    self.agent_mode = "plan"
                elif self.agent_mode == "plan":
                    self.agent_mode = "build"
            if "image_mode" in body:
                self.image_mode = bool(body["image_mode"])
                if self.image_mode:
                    self.plan_mode = False
                    self.music_mode = False
                    self.skydive_mode = False
            if "music_mode" in body:
                self.music_mode = bool(body["music_mode"])
                if self.music_mode:
                    self.plan_mode = False
                    self.image_mode = False
                    self.skydive_mode = False
            if "skydive_mode" in body:
                self.skydive_mode = bool(body["skydive_mode"])
                if self.skydive_mode:
                    self.plan_mode = False
                    self.image_mode = False
                    self.music_mode = False
                    self.agent_mode = "build"
            if "image_aspect" in body:
                asp = str(body["image_aspect"] or "auto").strip()
                if asp in la.ig.ASPECT_DIMENSIONS:
                    self.image_aspect = asp
            if "image_steps" in body:
                self.image_steps = max(8, min(50, int(body["image_steps"] or 24)))
            if "image_model" in body:
                self.image_model = la.ig.normalize_image_model(str(body["image_model"] or "noctq_v4"))
            if "music_genre" in body:
                g = str(body["music_genre"] or "").strip().lower()
                self.music_genre = g if (g == "custom" or g in mg.MUSIC_GENRES) else ""
            if "music_vocal_mode" in body:
                v = str(body["music_vocal_mode"] or "").strip().lower()
                self.music_vocal_mode = v if v in ("vocal", "instrumental") else ""
            if "music_length" in body:
                ln = str(body["music_length"] or "").strip().lower()
                self.music_length = ln if ln in mg.MUSIC_DURATIONS else ""
            if "music_model" in body:
                self.music_model = mg.normalize_music_model(str(body["music_model"] or ""))
            if "music_lm_model" in body:
                self.music_lm_model = mg.normalize_music_model(str(body["music_lm_model"] or ""))
            if "idle_sleep_sec" in body:
                self.idle_sleep_sec = max(0, int(body["idle_sleep_sec"] or 0))
            self.touch_activity()

            self.guard = la.ScopeGuard(self.target_path, unrestricted=self.unrestricted)
            if not self.running:
                self._refresh_tools_and_system()
            self._persist_state()
            self._save_current_conversation()
            snap = self.state_snapshot()
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def new_conversation(self) -> dict[str, Any]:
        """Archive or park current conversation (keeping it running in background!) and open a fresh thread."""
        with self.lock:
            if self.running:
                old_ctx = self._snapshot_current_conv_ctx()
                self._bg_runs[old_ctx["id"]] = old_ctx
                self._save_conv_ctx_to_disk(old_ctx, force=True)
            else:
                self._save_current_conversation()
            self.conversation_id = _new_conv_id()
            self.conversation_title = "Yeni Sohbet"
            self.conversation_created_at = int(time.time())
            self.plan_steps = []
            self.last_screen = None
            self.turn_history_view = []
            self.turn_checkpoints = {}
            self.generated_files = []
            self.interrupted_state = None
            self._last_step_num = 0
            self._active_turn_id = None
            self.messages = []
            self.subagent_pool = la.SubagentPool()
            self.usage = cm_mod.UsageTracker()
            self.running = False
            self.prompt_queue = []
            self.cancel_event = threading.Event()
            self.pending_confirms = {}
            self._refresh_tools_and_system()
            self._persist_state()
            snap = self.state_snapshot()
        self.broadcast({"type": "chat_cleared"})
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def switch_conversation(self, conv_id: str) -> dict[str, Any]:
        """Park active run in background if running and switch seamlessly to any saved or running thread."""
        cid = _safe_id(conv_id)
        with self.lock:
            if cid == self.conversation_id:
                return self.state_snapshot()
            if self.running:
                old_ctx = self._snapshot_current_conv_ctx()
                self._bg_runs[old_ctx["id"]] = old_ctx
                self._save_conv_ctx_to_disk(old_ctx, force=True)
            else:
                self._save_current_conversation()
            if cid in self._bg_runs:
                self._restore_conv_ctx(self._bg_runs.pop(cid))
            else:
                self.running = False
                self.prompt_queue = []
                self.cancel_event = threading.Event()
                self.pending_confirms = {}
                self.usage = cm_mod.UsageTracker()
                if not self._load_conversation_from_disk(cid):
                    raise FileNotFoundError(f"Sohbet bulunamadı: {cid}")
            snap = self.state_snapshot()
        self.broadcast({"type": "conversation_loaded", "state": snap})
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def rename_conversation(self, conv_id: str, new_title: str) -> dict[str, Any]:
        cid = _safe_id(conv_id)
        clean = re.sub(r"\s+", " ", str(new_title or "")).strip()[:80]
        if not clean:
            raise ValueError("Sohbet başlığı boş olamaz.")
        with self.lock:
            if cid == self.conversation_id:
                self.conversation_title = clean
                self._save_current_conversation(force=True)
            elif cid in self._bg_runs:
                self._bg_runs[cid]["title"] = clean
                self._save_conv_ctx_to_disk(self._bg_runs[cid], force=True)
            else:
                fp = self._conv_path(cid)
                if not fp.exists():
                    raise FileNotFoundError(f"Sohbet bulunamadı: {cid}")
                data = json.loads(fp.read_text(encoding="utf-8"))
                data["title"] = clean
                data["updated_at"] = int(time.time())
                core_paths.atomic_write_json(fp, data)
            snap = self.state_snapshot()
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def _record_generated_file(self, file_path: Path, *, conv_id: str | None = None) -> None:
        try:
            rp = str(Path(file_path).resolve())
        except Exception:
            rp = str(file_path)
        with self.lock:
            target_cid = conv_id or self.conversation_id
            if target_cid == self.conversation_id:
                if rp and rp not in self.generated_files:
                    self.generated_files.append(rp)
            elif target_cid in self._bg_runs:
                gf = self._bg_runs[target_cid]["generated_files"]
                if rp and rp not in gf:
                    gf.append(rp)

    def _cleanup_conversation_media(self, conv_id: str, gen_files: list[str], ui_turns: list[dict[str, Any]]) -> None:
        """Delete media/generated images belonging exclusively to a deleted conversation."""
        cid_safe = _safe_id(conv_id)
        if MEDIA_DIR.exists():
            for mf in MEDIA_DIR.glob(f"{cid_safe}_*"):
                with contextlib.suppress(Exception):
                    if mf.is_file():
                        mf.unlink()
        referenced_elsewhere: set[str] = set()
        if CONVS_DIR.exists():
            for fp in CONVS_DIR.glob("conv_*.json"):
                if fp.stem == cid_safe:
                    continue
                with contextlib.suppress(Exception):
                    other = json.loads(fp.read_text(encoding="utf-8"))
                    for gp in other.get("generated_files") or []:
                        referenced_elsewhere.add(str(gp))
                    for t in other.get("ui_turns") or []:
                        for im in t.get("images") or []:
                            if isinstance(im, str):
                                referenced_elsewhere.add(im)
                        for fobj in t.get("files") or []:
                            if isinstance(fobj, dict) and fobj.get("url"):
                                referenced_elsewhere.add(str(fobj["url"]))
        for gp in gen_files or []:
            if gp and gp not in referenced_elsewhere:
                with contextlib.suppress(Exception):
                    p = Path(gp)
                    if p.is_file() and (
                        p.resolve().is_relative_to(la.CAPTURES_DIR.resolve())
                        or p.resolve().is_relative_to(MEDIA_DIR.resolve())
                    ):
                        p.unlink()
        for t in ui_turns or []:
            for im in t.get("images") or []:
                if isinstance(im, str) and "/api/media/" in im and im not in referenced_elsewhere:
                    fname = Path(im.split("?")[0]).name
                    if fname.startswith(f"{cid_safe}_"):
                        with contextlib.suppress(Exception):
                            (MEDIA_DIR / fname).unlink(missing_ok=True)

    def delete_conversation(self, conv_id: str) -> dict[str, Any]:
        cid = _safe_id(conv_id)
        switched = False
        with self.lock:
            if (self.running and cid == self.conversation_id) or cid in self._bg_runs:
                raise RuntimeError("Çalışan sohbet silinemez; önce durdurun.")
            fp = self._conv_path(cid)
            del_gen_files = list(self.generated_files) if cid == self.conversation_id else []
            del_turns = list(self.turn_history_view) if cid == self.conversation_id else []
            if fp.exists():
                with contextlib.suppress(Exception):
                    raw_d = json.loads(fp.read_text(encoding="utf-8"))
                    if not del_gen_files:
                        del_gen_files = [str(p) for p in (raw_d.get("generated_files") or []) if p]
                    if not del_turns:
                        del_turns = list(raw_d.get("ui_turns") or [])
                fp.unlink()
                self._conv_meta_cache.pop(fp.name, None)
            # Clean up media files and checkpoints off-lock in background so DELETE returns in <5ms
            cp_dir = self._conv_checkpoints_dir(cid)
            def _bg_cleanup() -> None:
                with contextlib.suppress(Exception):
                    self._cleanup_conversation_media(cid, del_gen_files, del_turns)
                with contextlib.suppress(Exception):
                    if cp_dir.exists():
                        shutil.rmtree(cp_dir, ignore_errors=True)
            threading.Thread(target=_bg_cleanup, daemon=True, name="conv-cleanup").start()
            self.last_screen = self._sanitize_last_screen(self.last_screen)
            if cid == self.conversation_id:
                switched = True
                remaining = self.list_conversations()
                if remaining:
                    self._load_conversation_from_disk(remaining[0]["id"])
                else:
                    self.conversation_id = _new_conv_id()
                    self.conversation_title = "Yeni Sohbet"
                    self.conversation_created_at = int(time.time())
                    self.plan_steps = []
                    self.last_screen = None
                    self.turn_history_view = []
                    self.turn_checkpoints = {}
                    self.generated_files = []
                    self.interrupted_state = None
                    self._last_step_num = 0
                    self._active_turn_id = None
                    self.messages = []
                    self.usage = cm_mod.UsageTracker()
                    self._refresh_tools_and_system()
                    self._persist_state()
            snap = self.state_snapshot()
        if switched:
            self.broadcast({"type": "conversation_loaded", "state": snap})
        self.broadcast({"type": "state_sync", "state": snap})
        return snap

    def clear_chat(self) -> dict[str, Any]:
        return self.new_conversation()

    def stop_turn(self) -> None:
        self.cancel_event.set()
        if skydive_mod.SKYDIVE.safety.active:
            skydive_mod.SKYDIVE.stop("Kullanıcı durdurdu")
        cleared = False
        with self.lock:
            if self.prompt_queue:
                self.prompt_queue.clear()
                cleared = True
            for item in self.pending_confirms.values():
                item["approved"] = False
                item["event"].set()
        if cleared:
            self.broadcast({"type": "queue_updated", "queued_prompts": []})
        # Run socket/process/ComfyUI cancellation off the event loop so UI Stop responds in <1ms!
        threading.Thread(
            target=lambda: la.cancel_all_active_execution(only_cancelled=True),
            daemon=True,
            name="agent-cancel-bg",
        ).start()

    def ensure_router(self) -> list[str]:
        self.touch_activity()
        if not self.model:
            raise RuntimeError(
                "Henüz kurulu veya bağlı bir model yok. Alt çubuktaki model seçiciden "
                "'Yerel İndir' (Model Hub) ile istediğiniz bir GGUF modeli indirebilir veya "
                "'Bulut / API' üzerinden bir sağlayıcı (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama, LM Studio) bağlayabilirsiniz."
            )
        if not self.providers.is_local_llama_model(self.model):
            return []
        try:
            return la.ensure_server_running(self.base_url)
        except APIConnectionError as exc:
            if not self._get_installed_cached(force=True):
                raise RuntimeError(
                    "Yerel model bulunamadı ve çalışan bir model sunucusu algılanmadı. "
                    "'Yerel İndir' (Model Hub) ile istediğiniz bir GGUF modeli indirin veya "
                    "'Bulut / API' üzerinden bir sağlayıcı bağlayın."
                ) from exc
            if core_paths.find_llama_server_exe() is None:
                raise RuntimeError(
                    "llama.cpp (`llama-server`) kurulu değil. 'Yerel İndir' (Model Hub) içinden "
                    "tek tıkla kurabilir veya harici bir API / Ollama / LM Studio sağlayıcısı bağlayabilirsiniz."
                ) from exc
            raise RuntimeError(
                f"Yerel model sunucusuna ({self.base_url}) bağlanılamadı. Sunucunun çalıştığını kontrol edin "
                "veya başka bir sağlayıcı seçin."
            ) from exc

    def compact_now(self) -> dict[str, Any]:
        # Snapshot messages under lock, run slow LLM summarization OUTSIDE lock so UI stays responsive!
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan çalışırken bağlam sıkıştırılamaz.")
            orig_len = len(self.messages)
            msgs_copy = copy.deepcopy(self.messages)
            model_ref = self.model
            base_ref = self.base_url
            conv_id_ref = self.conversation_id

        def _summ(prompt: str) -> str:
            client, raw_mid, _pid = self.providers.create_client(model_ref, local_base_url=base_ref, timeout=20.0)
            r = client.chat.completions.create(
                model=raw_mid,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=1000,
            )
            return str(r.choices[0].message.content or "")

        ok, msg = cm_mod.smart_compact_messages(msgs_copy, keep_recent_user_turns=3, summarizer=_summ)
        with self.lock:
            if ok and not self.running and self.conversation_id == conv_id_ref and len(self.messages) == orig_len:
                self.messages = msgs_copy
                self.usage.invalidate_prompt_estimate()
                self._save_current_conversation(force=True)
            elif ok:
                msg = "Sohbet değiştiği için sıkıştırma sonucu atlandı."
                ok = False
            snap = self.state_snapshot()
        if ok:
            self.broadcast({"type": "status", "level": "info", "text": msg})
        self.broadcast({"type": "state_sync", "state": snap})
        return {"ok": ok, "message": msg, "usage": snap["usage"]}

    def start_turn(
        self,
        prompt: str,
        images: list[str] | None = None,
        files: list[dict[str, Any]] | None = None,
        *,
        plan_mode_override: bool | None = None,
        initial_plan: list[dict[str, Any]] | None = None,
    ) -> None:
        text = (prompt or "").strip()
        attached = images or []
        attached_files = files or []
        if not text and not attached and not attached_files:
            return

        # Handle familiar slash shortcuts seamlessly inside Web UI too
        low = text.lower()
        if not attached and not attached_files and low in ("/fast", "/qwen4", "/smart", "/think", "/yolo", "/plan", "/gorsel", "/image", "/görsel", "/muzik", "/müzik", "/music", "/clear"):
            if low in ("/fast", "/qwen4", "/smart"):
                target_id = la.FAST_MODEL if low == "/fast" else (la.QWEN4_MODEL if low == "/qwen4" else la.SMART_MODEL)
                avail_ids = {m["id"] for m in self._local_llama_models_catalog()}
                if target_id not in avail_ids:
                    self.broadcast({"type": "status", "level": "warn", "text": f"'{target_id}' yerel olarak kurulu değil. Model Hub veya Bulut / API üzerinden mevcut bir model seçin."})
                else:
                    self.update_config({"model": target_id})
                    suffix = "" if low == "/fast" else " (Vision aktif)"
                    self.broadcast({"type": "status", "level": "info", "text": f"Model değiştirildi: {target_id}{suffix}"})
            elif low == "/think":
                self.update_config({"enable_thinking": not self.enable_thinking})
                self.broadcast({"type": "status", "level": "info", "text": f"Thinking: {'Açık' if self.enable_thinking else 'Kapalı'}"})
            elif low == "/yolo":
                self.update_config({"yolo": not self.yolo})
                self.broadcast({"type": "status", "level": "info", "text": f"YOLO Otonom Mod: {'Açık' if self.yolo else 'Kapalı'}"})
            elif low == "/plan":
                self.update_config({"plan_mode": not self.plan_mode})
                self.broadcast({"type": "status", "level": "info", "text": f"Plan Modu: {'Açık (Önce Plan)' if self.plan_mode else 'Kapalı'}"})
            elif low in ("/gorsel", "/image", "/görsel"):
                self.update_config({"image_mode": not self.image_mode})
                self.broadcast({"type": "status", "level": "info", "text": f"Görsel Modu: {'Açık (Doğrudan Çizim)' if self.image_mode else 'Kapalı'}"})
            elif low in ("/muzik", "/müzik", "/music"):
                self.update_config({"music_mode": not self.music_mode})
                self.broadcast({"type": "status", "level": "info", "text": f"Müzik Modu: {'Açık (ACE-Step)' if self.music_mode else 'Kapalı'}"})
            elif low in ("/skydive", "/masaustu", "/masaüstü"):
                self.update_config({"skydive_mode": not self.skydive_mode})
                self.broadcast({"type": "status", "level": "info", "text": f"Skydive Masaüstü Kontrolü: {'Açık (Esc×2 durdurur)' if self.skydive_mode else 'Kapalı'}"})
            elif low == "/clear":
                if self.running:
                    self.broadcast({"type": "status", "level": "warn", "text": "Çalışan sohbet temizlenemez; önce durdurun."})
                    return
                self.clear_chat()
            if not self.running:
                self.broadcast({"type": "turn_done", "text": "", "cancelled": False, "slash_only": True})
            return

        if not attached and low == "/screen":
            res = self.capture_screen_now(analyze=True)
            if not res.get("ok"):
                self.broadcast({"type": "status", "level": "error", "text": res.get("info", "Ekran yakalanamadı.")})
                if not self.running:
                    self.broadcast({"type": "turn_done", "text": "", "cancelled": False, "slash_only": True})
            return

        if not attached and low in ("kaldığın yerden devam et", "kaldigin yerden devam et", "kaldığın yerden devam", "kaldigin yerden devam", "devam et", "devam", "resume"):
            res_prompt = self._build_resume_prompt()
            if res_prompt:
                text = res_prompt
                if not initial_plan and self.plan_steps:
                    initial_plan = list(self.plan_steps)

        turn_item: dict[str, Any] = {
            "id": uuid.uuid4().hex[:8],
            "prompt": text,
            "images": list(attached[:6]),
            "files": list(attached_files[: att_mod.MAX_FILES_PER_TURN]),
            "plan_mode_override": plan_mode_override,
            "initial_plan": initial_plan,
        }
        self.touch_activity()
        with self.lock:
            if self.running:
                self.prompt_queue.append(turn_item)
                qsnap = self._queue_snapshot()
                self.broadcast({"type": "queue_updated", "queued_prompts": qsnap})
                return
            self.running = True
            self.interrupted_state = None
            self._last_step_num = 0
            self.cancel_event.clear()
            run_cid = self.conversation_id
            my_cancel = self.cancel_event
            turn_usage = self.usage
            subagent_pool_ref = self.subagent_pool
            is_ask_mode_snap = (self.agent_mode == "ask")
            music_genre_snap = self.music_genre or None
            music_vocal_snap = self.music_vocal_mode or None
            music_length_snap = self.music_length or None
            music_model_snap = self.music_model or None
            music_lm_model_snap = self.music_lm_model or None
            image_aspect_snap = self.image_aspect
            image_steps_snap = self.image_steps
            image_model_snap = self.image_model

        def _worker() -> None:
            cur_item: dict[str, Any] | None = turn_item
            is_queued_followup = False
            try:
                if self.passive_mode:
                    if run_cid == self.conversation_id:
                        self.broadcast({"type": "status", "level": "info", "text": "Pasif moddan uyandırılıyor (model ve MCP hazırlanıyor)..."})
                    self.wake_from_passive(preload_model=False)
                while cur_item is not None and not my_cancel.is_set():
                    cur_text = str(cur_item.get("prompt") or "")
                    cur_attached: list[str] = list(cur_item.get("images") or [])
                    cur_attached_files: list[dict[str, Any]] = list(cur_item.get("files") or [])
                    cur_pm_override = cur_item.get("plan_mode_override")
                    cur_init_plan = cur_item.get("initial_plan")

                    try:
                        self.ensure_router()
                    except Exception as exc:
                        if run_cid == self.conversation_id:
                            self.broadcast({"type": "status", "level": "error", "text": f"{exc}"})
                            self.broadcast({"type": "turn_done", "text": "", "cancelled": False})
                        break

                    saved_ui_imgs: list[str] = []
                    decoded_imgs: list[tuple[str, str]] = []
                    for raw_img in cur_attached[:6]:
                        try:
                            if isinstance(raw_img, str) and "/api/media/" in raw_img:
                                fname = Path(raw_img.split("?")[0]).name
                                mfp = (MEDIA_DIR / fname).resolve()
                                if mfp.is_file() and mfp.is_relative_to(MEDIA_DIR.resolve()):
                                    imime, ib64, _ = la.encode_image_b64(mfp.read_bytes(), max_dim=1600)
                                    saved_ui_imgs.append(f"/api/media/{fname}")
                                    decoded_imgs.append((imime, ib64))
                                    continue
                            imime, ib64 = _decode_data_url_image(raw_img)
                            murl = _save_media_data(self.conversation_id, imime, ib64)
                            saved_ui_imgs.append(murl)
                            decoded_imgs.append((imime, ib64))
                        except Exception:
                            pass

                    saved_ui_files: list[dict[str, Any]] = []
                    media_root = MEDIA_DIR.resolve()
                    for raw_f in cur_attached_files[: att_mod.MAX_FILES_PER_TURN]:
                        if not isinstance(raw_f, dict):
                            continue
                        sname = Path(str(raw_f.get("saved_name") or "")).name
                        if not sname:
                            continue
                        mfp = (MEDIA_DIR / sname).resolve()
                        if not mfp.is_file() or not mfp.is_relative_to(media_root):
                            continue
                        size_bytes = mfp.stat().st_size
                        disp_name = att_mod.sanitize_filename(str(raw_f.get("name") or sname))
                        ext, kind = att_mod.classify_extension(disp_name)
                        saved_ui_files.append({
                            "name": disp_name,
                            "saved_name": sname,
                            "url": f"/api/media/{sname}",
                            "path": str(mfp),
                            "size": size_bytes,
                            "size_label": att_mod.format_size(size_bytes),
                            "ext": ext,
                            "kind": kind,
                        })

                    file_ctx_text = att_mod.build_file_context_blocks(saved_ui_files)
                    effective_prompt_text = cur_text
                    if file_ctx_text:
                        base_q = cur_text or "Ekli dosya(lar)ı incele ve özetle / isteği uygula."
                        effective_prompt_text = f"{file_ctx_text}\n\n{base_q}"

                    ref_abs_paths = [str(MEDIA_DIR / Path(u).name) for u in saved_ui_imgs]
                    if decoded_imgs and self.model != la.FAST_MODEL:
                        old_img_msgs = sum(
                            1 for m in self.messages
                            if isinstance(m.get("content"), list)
                            and any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
                        )
                        la._strip_old_images(self.messages, keep_last_user_turns=2)
                        if old_img_msgs >= 3:
                            self.broadcast({"type": "status", "level": "info", "text": f"Eski {old_img_msgs} görsel bağlamdan temizlendi (bağlam tasarrufu)."})
                        parts: list[dict[str, Any]] = []
                        for idx, (abs_p, (imime, ib64)) in enumerate(zip(ref_abs_paths, decoded_imgs), start=1):
                            parts.append({"type": "text", "text": f"[Görsel {idx} -> <image{idx}> | Dosya: {abs_p}]"})
                            parts.append({"type": "image_url", "image_url": {"url": f"data:{imime};base64,{ib64}"}})
                        parts.append({"type": "text", "text": effective_prompt_text or "Ekli görsel(ler)i incele ve isteği uygula."})
                        content = parts
                    else:
                        ref_note = ""
                        if ref_abs_paths:
                            labeled = " | ".join(
                                f"[Görsel {i} -> <image{i}> | Dosya: {p}]" for i, p in enumerate(ref_abs_paths, start=1)
                            )
                            ref_note = f"\nEkli referans görseller (generate_image'de reference_images sırasıyla kullan): {labeled}"
                        content = (effective_prompt_text or "Ekli görseli incele.") + ref_note
                        if decoded_imgs and self.model == la.FAST_MODEL:
                            self.broadcast(
                                {"type": "status", "level": "warn", "text": "Seçili model görsel (Vision) desteklemiyor. Vision destekli bir yerel veya bulut modele geçin."}
                            )

                    display_fallback = "[Görsel]" if saved_ui_imgs and not saved_ui_files else ("[Dosya]" if saved_ui_files and not saved_ui_imgs else "[Ek]")
                    ui_files_public = [{k: v for k, v in f.items() if k != "path"} for f in saved_ui_files]

                    turn_id = self._new_turn_id()
                    with self.lock:
                        is_view = run_cid == self.conversation_id
                        bg = None if is_view else self._bg_runs.get(run_cid)
                        if not is_view and bg is None:
                            break
                        if is_view:
                            self._active_turn_id = turn_id
                            msgs_ref = self.messages
                            turns_ref = self.turn_history_view
                            cps_ref = self.turn_checkpoints
                            plan_ref = self.plan_steps
                            eff_plan_mode = self.plan_mode if cur_pm_override is None else cur_pm_override
                            eff_image_mode = False if cur_pm_override else self.image_mode
                            eff_music_mode = False if (cur_pm_override or eff_image_mode) else self.music_mode
                            eff_skydive_mode = False if (cur_pm_override or eff_image_mode or eff_music_mode) else self.skydive_mode
                            self._refresh_tools_and_system(
                                plan_mode_override=eff_plan_mode,
                                image_mode_override=eff_image_mode,
                                music_mode_override=eff_music_mode,
                                skydive_mode_override=eff_skydive_mode,
                            )
                            effective_shell = self.allow_shell and (self.target_path.is_dir() or self.unrestricted)
                            effective_adb = self.allow_adb and (self.target_path.is_dir() or self.unrestricted)
                            tools_ref = list(self.tools)
                            guard_ref = self.guard
                            dmap_ref = dict(self.direct_map)
                            model_ref = self.model
                            think_ref = self.enable_thinking
                            confirm_ref = self.confirm_edit
                            yolo_ref = self.yolo
                        else:
                            bg["_active_turn_id"] = turn_id
                            msgs_ref = bg["messages"]
                            turns_ref = bg["turn_history_view"]
                            cps_ref = bg["turn_checkpoints"]
                            plan_ref = bg["plan_steps"]
                            eff_plan_mode = bool(cur_pm_override) if cur_pm_override is not None else False
                            eff_image_mode = False
                            eff_music_mode = False
                            eff_skydive_mode = False
                            effective_shell = bool(bg["allow_shell"]) and (bg["target_path"].is_dir() or bg["unrestricted"])
                            effective_adb = bool(bg["allow_adb"]) and (bg["target_path"].is_dir() or bg["unrestricted"])
                            guard_ref = la.ScopeGuard(bg["target_path"], unrestricted=bg["unrestricted"])
                            tools_ref, dmap_ref = la.build_builtin_tools(
                                effective_shell, effective_adb, self.mcp, plan_mode=eff_plan_mode, allow_self_dev=guard_ref.can_access_self()
                            )
                            model_ref = bg["model"]
                            think_ref = bool(bg["enable_thinking"])
                            confirm_ref = bool(bg["confirm_edit"])
                            yolo_ref = bool(bg["yolo"])

                        msg_start_idx = len(msgs_ref)
                        prev_plan_snapshot = copy.deepcopy(plan_ref)
                        cps_ref[turn_id] = {
                            "turn_id": turn_id,
                            "prev_plan_steps": prev_plan_snapshot,
                            "files": {},
                        }
                        msgs_ref.append({"role": "user", "content": content})
                        turns_ref.append({
                            "role": "user",
                            "turn_id": turn_id,
                            "msg_start_idx": msg_start_idx,
                            "prev_plan_steps": prev_plan_snapshot,
                            "files_touched": [],
                            "checkpoint_count": 0,
                            "text": cur_text or display_fallback,
                            "images": saved_ui_imgs,
                            "files": ui_files_public,
                        })
                        turns_ref.append({"role": "assistant", "turn_id": turn_id, "model": model_ref, "blocks": [], "done": False})

                    if is_view:
                        self.broadcast(
                            {
                                "type": "user_prompt_started",
                                "turn_id": turn_id,
                                "text": cur_text or display_fallback,
                                "images": saved_ui_imgs,
                                "files": ui_files_public,
                                "queued_followup": is_queued_followup,
                            }
                        )
                    self._save_current_conversation(force=True, conv_id=run_cid)
                    self._persist_state()

                    client, raw_model_id, _prov_id = self.providers.create_client(
                        model_ref, local_base_url=self.base_url, timeout=180.0
                    )
                    cost_in = 0.0
                    cost_out = 0.0
                    turn_ctx_win = 0
                    for m_info in self.providers.list_all_models(local_llama_models=self._local_llama_models_catalog(), non_blocking=True):
                        if m_info["id"] == model_ref:
                            cost_in = float(m_info.get("input_cost_per_m") or 0.0)
                            cost_out = float(m_info.get("output_cost_per_m") or 0.0)
                            turn_ctx_win = int(m_info.get("context_window") or 0)
                            break
                    if is_view:
                        self.broadcast(
                            {
                                "type": "usage_updated",
                                "usage": turn_usage.to_dict(
                                    messages=msgs_ref,
                                    model_id=model_ref,
                                    context_window=turn_ctx_win,
                                ),
                            }
                        )
                    callbacks = la.AgentCallbacks(
                        emit=lambda ev, _cid=run_cid: self._emit_hook(ev, conv_id=_cid),
                        confirm=lambda ptxt, det, _cid=run_cid: self._confirm_hook(ptxt, det, conv_id=_cid),
                        is_cancelled=my_cancel.is_set,
                        on_file_will_write=lambda p, tid=turn_id, _cid=run_cid: self._record_checkpoint_file(tid, p, conv_id=_cid),
                        on_generated_file=lambda p, _cid=run_cid: self._record_generated_file(p, conv_id=_cid),
                    )
                    if eff_skydive_mode:
                        skydive_mod.SKYDIVE.reset_for_new_turn()
                        skydive_mod.SKYDIVE.start("Skydive çalışıyor")
                    try:
                        turn_res = la.run_turn(
                            client,
                            raw_model_id,
                            msgs_ref,
                            tools_ref,
                            guard_ref,
                            self.mcp,
                            dmap_ref,
                            False if is_ask_mode_snap else effective_shell,
                            False if is_ask_mode_snap else effective_adb,
                            confirm_ref,
                            yolo_ref,
                            think_ref,
                            max_steps=0,
                            allow_write=not is_ask_mode_snap,
                            callbacks=callbacks,
                            plan_mode=eff_plan_mode,
                            initial_plan=cur_init_plan,
                            subagent_pool=subagent_pool_ref,
                            image_mode=eff_image_mode,
                            image_aspect=image_aspect_snap,
                            image_steps=image_steps_snap,
                            image_model=image_model_snap,
                            music_mode=eff_music_mode,
                            music_genre=music_genre_snap,
                            music_vocal_mode=music_vocal_snap,
                            music_length=music_length_snap,
                            music_model=music_model_snap,
                            music_lm_model=music_lm_model_snap,
                            skydive_mode=eff_skydive_mode,
                            usage_tracker=turn_usage,
                            cost_in_per_m=cost_in,
                            cost_out_per_m=cost_out,
                            usage_context_window=turn_ctx_win,
                            usage_model_id=model_ref,
                        )
                    finally:
                        if eff_skydive_mode:
                            skydive_mod.SKYDIVE.stop("Görev tamamlandı")
                    was_interrupted = bool(my_cancel.is_set()) or str(turn_res or "").startswith(
                        (
                            "İşlem kullanıcı tarafından durduruldu",
                            "Sunucu/API hatası",
                            "İstek hatası",
                            "Sunucu bağlantı hatası",
                            "Yanıt alınamadı",
                            "Ajan art arda tekrarlayan hata",
                            "Güvenlik adım sınırına ulaşıldı",
                        )
                    )
                    if was_interrupted and not eff_image_mode and not eff_music_mode:
                        self._mark_interrupted(str(turn_res or "Durduruldu")[:200], cur_text, turn_id, conv_id=run_cid)
                    else:
                        with self.lock:
                            if run_cid == self.conversation_id:
                                self.interrupted_state = None
                            elif run_cid in self._bg_runs:
                                self._bg_runs[run_cid]["interrupted_state"] = None
                    self._save_current_conversation(conv_id=run_cid)

                    next_item: dict[str, Any] | None = None
                    next_qsnap: list[dict[str, Any]] | None = None
                    with self.lock:
                        q_list = self.prompt_queue if run_cid == self.conversation_id else (self._bg_runs.get(run_cid) or {}).get("prompt_queue")
                        if not my_cancel.is_set() and q_list:
                            next_item = q_list.pop(0)
                            if run_cid == self.conversation_id:
                                next_qsnap = self._queue_snapshot()
                    if next_item is not None:
                        if next_qsnap is not None:
                            self.broadcast({"type": "queue_updated", "queued_prompts": next_qsnap})
                        cur_item = next_item
                        is_queued_followup = True
                    else:
                        cur_item = None
            except Exception as exc:
                self._mark_interrupted(f"Beklenmeyen hata: {exc}", "", "", conv_id=run_cid)
                if run_cid == self.conversation_id:
                    self.broadcast({"type": "status", "level": "error", "text": f"Beklenmeyen hata: {exc}"})
                    self.broadcast({"type": "turn_done", "text": f"Hata: {exc}", "cancelled": False})
            finally:
                finished_bg_title = ""
                with self.lock:
                    if run_cid == self.conversation_id:
                        self.running = False
                        self.prompt_queue.clear()
                        self._refresh_tools_and_system()
                        self._save_conv_ctx_to_disk(self._snapshot_current_conv_ctx())
                        snap_final = self.state_snapshot()
                    else:
                        bg_done = self._bg_runs.pop(run_cid, None)
                        if bg_done is not None:
                            bg_done["running"] = False
                            bg_done["prompt_queue"].clear()
                            self._save_conv_ctx_to_disk(bg_done, force=True)
                            finished_bg_title = str(bg_done.get("title") or "Arka plan sohbeti")
                        snap_final = self.state_snapshot()
                self.touch_activity()
                if finished_bg_title:
                    self.broadcast({"type": "status", "level": "info", "text": f"Arka plandaki sohbet tamamlandı: {finished_bg_title}"})
                elif run_cid == self.conversation_id:
                    self.broadcast({"type": "queue_updated", "queued_prompts": []})
                self.broadcast({"type": "state_sync", "state": snap_final})

        t = threading.Thread(target=_worker, daemon=True, name="web-agent-turn")
        self._worker_thread = t
        t.start()

    @staticmethod
    def _unwrap_resume_goal(raw_text: str) -> str:
        txt = str(raw_text or "").strip()
        if "KALDIĞIN YERDEN DEVAM ET" not in txt:
            return txt[:360]
        stop_prefixes = (
            "- Önceki Durma/Kesinti:",
            "- Değiştirilmiş Dosyalar:",
            "- Son Tamamlanan Araçlar:",
            "- Kalan Plan Adımları:",
            "- Ek Kullanıcı Notu:",
            "Şimdi kaldığın adımdan",
        )
        for seg in reversed(txt.split("- Asıl Hedef:")[1:]):
            cand = seg.strip()
            if not cand or cand.startswith("KALDIĞIN YERDEN DEVAM ET"):
                continue
            kept: list[str] = []
            for line in cand.splitlines():
                if line.strip().startswith(stop_prefixes):
                    break
                kept.append(line)
            joined = "\n".join(kept).strip()
            if joined:
                return joined[:360]
        return txt[:360]

    def _mark_interrupted(self, reason: str, cur_goal: str, turn_id: str, *, conv_id: str | None = None) -> None:
        with self.lock:
            target_cid = conv_id or self.conversation_id
            is_active = target_cid == self.conversation_id
            bg = None if is_active else self._bg_runs.get(target_cid)
            if not is_active and bg is None:
                return
            turns_list = self.turn_history_view if is_active else bg["turn_history_view"]
            plan_list = self.plan_steps if is_active else bg["plan_steps"]
            step_num = self._last_step_num if is_active else bg["_last_step_num"]
            if not turn_id:
                turn_id = (self._active_turn_id if is_active else bg["_active_turn_id"]) or ""
            touched: list[str] = []
            for t in reversed(turns_list):
                if t.get("role") == "user" and (not turn_id or t.get("turn_id") == turn_id):
                    touched = list(t.get("files_touched") or [])
                    if not cur_goal:
                        cur_goal = str(t.get("text") or "")
                    break
            clean_goal = self._unwrap_resume_goal(cur_goal)
            pending = [
                str(s.get("title") or "").strip()
                for s in plan_list
                if str(s.get("status") or "") in ("pending", "in_progress") and str(s.get("title") or "").strip()
            ]
            ist_obj = {
                "active": True,
                "reason": reason[:200],
                "master_goal": clean_goal,
                "last_step": step_num,
                "pending_steps": pending,
                "files_touched": touched,
                "ts": int(time.time()),
            }
            if is_active:
                self.interrupted_state = ist_obj
            else:
                bg["interrupted_state"] = ist_obj

    def _build_resume_prompt(self, extra_instruction: str = "") -> str:
        with self.lock:
            st = dict(self.interrupted_state or {})
            pending = [
                str(s.get("title") or "").strip()
                for s in self.plan_steps
                if str(s.get("status") or "") in ("pending", "in_progress") and str(s.get("title") or "").strip()
            ]
            if not st and not pending:
                return ""
            last_tools: list[str] = []
            files: list[str] = list(st.get("files_touched") or [])
            for t in reversed(self.turn_history_view):
                if t.get("role") == "user" and not files:
                    files = list(t.get("files_touched") or [])
                if t.get("role") == "assistant":
                    for blk in (t.get("blocks") or [])[-6:]:
                        if blk.get("kind") == "tool" and blk.get("done"):
                            nm = str(blk.get("name") or "")
                            res1 = str(blk.get("result") or "").splitlines()[0][:80] if blk.get("result") else ""
                            last_tools.append(f"{nm}: {res1}")
                    break
            goal = self._unwrap_resume_goal(str(st.get("master_goal") or "").strip())
            if not goal:
                for t in reversed(self.turn_history_view):
                    if t.get("role") == "user":
                        cand = self._unwrap_resume_goal(str(t.get("text") or "").strip())
                        if cand:
                            goal = cand
                            break
            lines = [
                "KALDIĞIN YERDEN DEVAM ET (sıfırdan başlama, önceki yaptıklarını tekrarlama!):",
            ]
            if goal:
                lines.append(f"- Asıl Hedef: {goal}")
            if st.get("reason"):
                lines.append(f"- Önceki Durma/Kesinti: {st['reason']}")
            if files:
                lines.append(f"- Değiştirilmiş Dosyalar: {', '.join(files[:10])}")
            if last_tools:
                lines.append(f"- Son Tamamlanan Araçlar: {' | '.join(last_tools[-4:])}")
            if pending:
                lines.append(f"- Kalan Plan Adımları: {' -> '.join(pending)}")
            if extra_instruction.strip():
                lines.append(f"- Ek Kullanıcı Notu: {extra_instruction.strip()}")
            lines.append("Şimdi kaldığın adımdan devam edip işi test ederek tamamla ve ana plandaki tüm adımları 'done' yap.")
            return "\n".join(lines)

    def resume_interrupted(self, extra_instruction: str = "") -> dict[str, Any]:
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan şu an çalışıyor.")
            prompt = self._build_resume_prompt(extra_instruction)
            if not prompt:
                raise ValueError("Devam edilecek yarım kalmış bir görev bulunamadı.")
            init_plan = list(self.plan_steps)
        self.start_turn(prompt, initial_plan=init_plan)
        return {"ok": True}

    def reload_from_disk(self) -> dict[str, Any]:
        """Reload active UI state & conversation from disk after Blue/Green handoff."""
        with self.lock:
            saved = _load_ui_state()
            preferred_cid = _safe_id(str(saved.get("active_conversation_id") or ""))
            if preferred_cid and (CONVS_DIR / f"{preferred_cid}.json").exists():
                self._load_conversation_from_disk(preferred_cid)
            elif self.conversation_id and (CONVS_DIR / f"{self.conversation_id}.json").exists():
                self._load_conversation_from_disk(self.conversation_id)
            snap = self.state_snapshot()
        return snap

    def _find_and_update_plan_artifact(self, plan_id: str, new_status: str) -> dict[str, Any] | None:
        target_blk: dict[str, Any] | None = None
        with self.lock:
            for turn in reversed(self.turn_history_view):
                for blk in reversed(turn.get("blocks") or []):
                    if blk.get("kind") == "plan_artifact":
                        if not plan_id or blk.get("id") == plan_id:
                            blk["status"] = new_status
                            target_blk = dict(blk)
                            break
                if target_blk is not None:
                    break
        if target_blk is not None:
            self._save_current_conversation()
            self.broadcast({"type": "plan_status_updated", "id": target_blk.get("id"), "status": new_status})
        return target_blk

    def approve_plan(self, plan_id: str = "") -> dict[str, Any]:
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan şu anda çalışıyor; önce durdurun.")
            blk = self._find_and_update_plan_artifact(plan_id, "approved")
            if blk is None:
                raise ValueError("Onaylanacak uygulama planı bulunamadı.")
            title = blk.get("title") or "Uygulama Planı"
            steps = list(blk.get("steps") or [])
            self.plan_steps = steps
        self.broadcast({"type": "plan", "steps": steps})
        self.broadcast({"type": "user_prompt_echo", "text": f"Plan onaylandı — uygulamaya başla: {title}"})
        self.start_turn(
            f"Kullanıcı '{title}' planını onayladı. Şimdi bu onaylı planın adımlarını sırayla uygula, test et ve "
            "update_plan ile tamamlanan her adımı 'done' olarak işaretle.",
            plan_mode_override=False,
            initial_plan=steps,
        )
        return {"ok": True, "title": title}

    def revise_plan(self, plan_id: str = "", feedback: str = "") -> dict[str, Any]:
        fb = (feedback or "").strip()
        if not fb:
            raise ValueError("Revize notu boş olamaz.")
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan çalışırken revize gönderilemez.")
            self._find_and_update_plan_artifact(plan_id, "revised")
        self.broadcast({"type": "user_prompt_echo", "text": f"Plan revizesi: {fb}"})
        self.start_turn(
            f"Önceki planı şu kullanıcı geri bildirimine göre güncelle ve submit_plan aracıyla yeniden sun:\n{fb}",
            plan_mode_override=True,
        )
        return {"ok": True}

    def reject_plan(self, plan_id: str = "") -> dict[str, Any]:
        with self.lock:
            if self.running:
                raise RuntimeError("Ajan çalışırken iptal edilemez.")
            blk = self._find_and_update_plan_artifact(plan_id, "rejected")
            if blk is None:
                raise ValueError("Plan bulunamadı.")
        self.broadcast({"type": "state_sync", "state": self.state_snapshot()})
        return {"ok": True}

    def capture_screen_now(self, analyze: bool = False) -> dict[str, Any]:
        self.touch_activity()
        with self.lock:
            effective_adb = self.allow_adb and (self.target_path.is_dir() or self.unrestricted)
            if not effective_adb:
                msg = "ADB/Emülatör araçları bu oturumda kapalı veya tek dosya kilidi aktif."
                return {"ok": False, "error": msg, "info": msg}
            guard_ref = self.guard
            dmap_ref = dict(self.direct_map)
        txt, imgs = la.execute_tool(
            "capture_screen",
            {"source": "auto"},
            guard_ref,
            self.mcp,
            dmap_ref,
            False,
            True,
            False,
            True,
            la.SMART_MODEL,
        )
        if not imgs:
            return {"ok": False, "error": txt, "info": txt}
        mime, b64 = imgs[0]
        murl = _save_media_data(self.conversation_id, mime, b64)
        screen_obj = {"url": murl, "mime": mime, "b64": b64, "info": txt, "ts": int(time.time())}
        with self.lock:
            self.last_screen = screen_obj
        self._save_current_conversation()
        self.broadcast({"type": "screen_updated", "screen": screen_obj})
        if analyze:
            self.start_turn("Mevcut cihaz/emülatör ekranı ekte; ekranda ne gördüğünü kısaca özetle ve göreve hazır ol.", [f"data:{mime};base64,{b64}"])
        return {"ok": True, "screen": screen_obj, "info": txt}


SESSION: AgentSession | None = None


def _get_session() -> AgentSession:
    assert SESSION is not None
    return SESSION


async def api_state(_request: Any) -> JSONResponse:
    sess = _get_session()
    return JSONResponse(await asyncio.to_thread(sess.state_snapshot))


async def api_telemetry(request: Any) -> JSONResponse:
    sess = _get_session()
    force = str(request.query_params.get("force") or "") == "1"
    if sess.passive_mode and not force:
        return JSONResponse(
            {
                "router": {"online": False, "passive": True, "models": []},
                "gpu": {"available": False, "passive": True},
                "running": False,
                "passive": True,
            }
        )
    router = await asyncio.to_thread(_query_router_models, sess.base_url)
    now = time.monotonic()
    cached = sess._gpu_cache
    if cached is not None and not sess.running and not force and (now - cached[0]) < 14.0:
        gpu = cached[1]
    else:
        gpu = await asyncio.to_thread(_query_gpu_telemetry)
        sess._gpu_cache = (now, gpu)
    return JSONResponse({"router": router, "gpu": gpu, "running": sess.running, "passive": sess.passive_mode})


async def api_sleep(_request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        snap = await asyncio.to_thread(sess.enter_passive_mode, "manual")
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_wake(request: Any) -> JSONResponse:
    sess = _get_session()
    fast = False
    try:
        body = await request.json()
        if isinstance(body, dict):
            fast = bool(body.get("fast", False))
    except Exception:
        pass
    try:
        if fast:
            def _wake_bg() -> None:
                with contextlib.suppress(Exception):
                    sess.wake_from_passive(preload_model=True)

            sess.touch_activity()
            if sess.passive_mode and not getattr(sess, "_waking", False):
                sess._waking = True
                def _run_wake() -> None:
                    try:
                        _wake_bg()
                    finally:
                        sess._waking = False
                threading.Thread(target=_run_wake, daemon=True, name="web-agent-fast-wake").start()
            return JSONResponse({"ok": True, "waking": True, "state": sess.state_snapshot()})
        snap = await asyncio.to_thread(sess.wake_from_passive, True)
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_server_ensure(_request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        await asyncio.to_thread(sess.wake_from_passive, False)
        models = await asyncio.to_thread(sess.ensure_router)
        return JSONResponse({"ok": True, "models": models})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_config(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
        snap = await asyncio.to_thread(sess.update_config, body)
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_clear(_request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        snap = await asyncio.to_thread(sess.clear_chat)
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_stop(_request: Any) -> JSONResponse:
    _get_session().stop_turn()
    return JSONResponse({"ok": True})


async def api_queue_update(request: Any) -> JSONResponse:
    qid = str(request.path_params.get("qid", "")).strip()
    try:
        body = await request.json()
        ok, q = _get_session().update_queued_prompt(qid, str(body.get("prompt", "")))
        if not ok:
            return JSONResponse({"ok": False, "error": "Bu öğe artık sırada değil (işleme alınmış olabilir).", "queued_prompts": q}, status_code=404)
        return JSONResponse({"ok": True, "queued_prompts": q})
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_queue_remove(request: Any) -> JSONResponse:
    qid = str(request.path_params.get("qid", "")).strip()
    q = _get_session().remove_queued_prompt(qid)
    return JSONResponse({"ok": True, "queued_prompts": q})


async def api_queue_clear(_request: Any) -> JSONResponse:
    q = _get_session().clear_prompt_queue()
    return JSONResponse({"ok": True, "queued_prompts": q})


async def api_screen(request: Any) -> JSONResponse:
    sess = _get_session()
    analyze = False
    try:
        body = await request.json()
        analyze = bool(body.get("analyze", False))
    except Exception:
        pass
    res = await asyncio.to_thread(sess.capture_screen_now, analyze)
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)


async def api_adb_devices(_request: Any) -> JSONResponse:
    adb_exe = core_paths.find_adb_exe()
    if adb_exe is None or not adb_exe.exists():
        return JSONResponse(
            {"ok": False, "adb_found": False, "devices": [], "error": "Bilgisayarda ADB kurulu değil (opsiyonel)."},
            status_code=404,
        )
    try:
        out = await asyncio.to_thread(
            subprocess.check_output,
            [str(adb_exe), "devices", "-l"],
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        devices: list[dict[str, str]] = []
        for ln in out.splitlines()[1:]:
            parts = ln.strip().split()
            if len(parts) < 2:
                continue
            serial, dev_state = parts[0], parts[1]
            meta: dict[str, str] = {}
            for tok in parts[2:]:
                if ":" in tok:
                    k, v = tok.split(":", 1)
                    meta[k] = v
            devices.append({
                "serial": serial,
                "state": dev_state,
                "model": meta.get("model", "").replace("_", " ").strip(),
                "product": meta.get("product", "").strip(),
            })
        return JSONResponse({"ok": True, "adb_found": True, "devices": devices, "output": out.strip()})
    except Exception as exc:
        return JSONResponse({"ok": False, "adb_found": True, "devices": [], "error": str(exc)}, status_code=500)


async def api_ping(_request: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "boot_id": BOOT_ID})


async def api_security_get(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yalnızca yerel bilgisayardan erişilebilir."}, status_code=403)
    cfg = core_sec.load_security_config()
    return JSONResponse({"ok": True, **cfg})


async def api_security_post(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yalnızca yerel bilgisayardan erişilebilir."}, status_code=403)
    body = await request.json()
    cur = core_sec.load_security_config()
    if "lan_enabled" in body:
        cur["lan_enabled"] = bool(body["lan_enabled"])
    if "lan_require_token" in body:
        cur["lan_require_token"] = bool(body["lan_require_token"])
    if body.get("regenerate_token"):
        cur["lan_token"] = core_sec.generate_lan_token()
    if isinstance(body.get("allowed_roots"), list):
        cur["allowed_roots"] = [str(x).strip() for x in body["allowed_roots"] if str(x).strip()]
    saved = core_sec.save_security_config(cur)
    return JSONResponse({"ok": True, **saved})


async def api_fs_list(request: Any) -> JSONResponse:
    sess = _get_session()
    is_loopback = bool(getattr(request.state, "is_loopback", False))
    raw_path = (request.query_params.get("path") or "").strip()

    def _list() -> tuple[dict[str, Any], int]:
        if not is_loopback:
            sec_cfg = core_sec.load_security_config()
            if not raw_path:
                roots = [{"name": sess.target_path.name or str(sess.target_path), "path": str(sess.target_path), "is_dir": True}]
                for r in sec_cfg.get("allowed_roots") or []:
                    rp = Path(r)
                    if rp.is_dir():
                        roots.append({"name": rp.name or str(rp), "path": str(rp), "is_dir": True})
                return {"path": "", "parent": None, "entries": roots}, 200
            target_chk = Path(raw_path).resolve()
            if not core_sec.is_path_allowed_for_remote(target_chk, sess.target_path, sec_cfg.get("allowed_roots") or []):
                return {"error": "Uzak erişim için bu klasöre izin verilmiyor."}, 403
        if not raw_path:
            drives = []
            if sys.platform == "win32":
                for ch in string.ascii_uppercase:
                    dp = Path(f"{ch}:\\")
                    if dp.exists():
                        drives.append({"name": f"{ch}:\\", "path": str(dp), "is_dir": True})
            else:
                drives.append({"name": "/", "path": "/", "is_dir": True})
                home = Path.home()
                if home.is_dir():
                    drives.append({"name": f"Home ({home.name})", "path": str(home), "is_dir": True})
            return {"path": "", "parent": None, "entries": drives}, 200

        target = Path(raw_path).resolve()
        if not target.exists() or not target.is_dir():
            return {"error": f"Klasör bulunamadı: {raw_path}"}, 404
        parent = str(target.parent) if target.parent != target else ""
        dirs: list[dict[str, Any]] = []
        files: list[dict[str, Any]] = []
        try:
            for entry in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if entry.name.startswith("$") or entry.name in ("System Volume Information",):
                    continue
                item = {"name": entry.name, "path": str(entry), "is_dir": entry.is_dir()}
                if entry.is_dir():
                    dirs.append(item)
                else:
                    files.append(item)
                if len(dirs) + len(files) >= 300:
                    break
        except PermissionError:
            return {"error": f"Erişim izni yok: {target}"}, 403
        return {"path": str(target), "parent": parent, "entries": dirs + files}, 200

    payload, status = await asyncio.to_thread(_list)
    return JSONResponse(payload, status_code=status)


async def api_fs_preview(request: Any) -> JSONResponse:
    sess = _get_session()
    raw = (request.query_params.get("path") or "").strip()

    def _read() -> tuple[dict[str, Any], int]:
        try:
            p = sess.guard.resolve_path(raw, require_non_empty=True)
            if not p.is_file():
                return {"error": f"Dosya bulunamadı: {p}"}, 404
            text = p.read_text(encoding="utf-8", errors="replace")
            return {"path": str(p), "name": p.name, "content": text[:60000], "truncated": len(text) > 60000}, 200
        except Exception as exc:
            return {"error": str(exc)}, 403

    payload, status = await asyncio.to_thread(_read)
    return JSONResponse(payload, status_code=status)


async def api_browse_native(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yerel dosya seçici yalnızca masaüstünde kullanılabilir."}, status_code=403)
    body = await request.json()
    mode = str(body.get("mode", "folder"))
    script = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "r = tk.Tk()\n"
        "r.withdraw()\n"
        "r.attributes('-topmost', True)\n"
        + (
            "p = filedialog.askopenfilename(title='Ajanın çalışacağı TEK DOSYAYI seç')\n"
            if mode == "file"
            else "p = filedialog.askdirectory(title='Ajanın çalışacağı KLASÖRÜ seç')\n"
        )
        + "r.destroy()\n"
        "print(p or '')\n"
    )
    try:
        out = await asyncio.to_thread(
            subprocess.check_output,
            [sys.executable, "-c", script],
            text=True,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        picked = out.strip()
        return JSONResponse({"ok": bool(picked), "path": picked})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_mcp_info(_request: Any) -> JSONResponse:
    return JSONResponse(await asyncio.to_thread(_get_session().mcp_details))


async def api_mcp_presets(_request: Any) -> JSONResponse:
    sess = _get_session()
    return JSONResponse({"presets": _mcp_presets_for_target(sess.target_path)})


async def api_mcp_connect(request: Any) -> JSONResponse:
    sess = _get_session()
    body = await request.json()
    name = str(body.get("name", "")).strip()
    if not name:
        return JSONResponse({"ok": False, "error": "Sunucu adı gerekli."}, status_code=400)
    ok, msg = await asyncio.to_thread(sess.mcp_toggle_server, name, True)
    return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 400)


async def api_mcp_toggle(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
        name = str(body.get("name", "")).strip()
        enabled = bool(body.get("enabled", True))
        ok, msg = await asyncio.to_thread(sess.mcp_toggle_server, name, enabled)
        return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 400)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_mcp_reconnect(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
        name = str(body.get("name", "")).strip()
        ok, msg = await asyncio.to_thread(sess.mcp_reconnect_server, name)
        return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 400)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_mcp_remove(request: Any) -> JSONResponse:
    sess = _get_session()
    name = str(request.path_params.get("name", "")).strip()
    ok, msg = await asyncio.to_thread(sess.mcp_remove_server, name)
    return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 404)


async def api_mcp_add(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
        ok, msg = await asyncio.to_thread(sess.mcp_add_or_import, body)
        return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 400)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_mcp_config_get(_request: Any) -> JSONResponse:
    raw = {"mcpServers": _load_mcp_json_file()}
    return JSONResponse({"json_text": json.dumps(raw, ensure_ascii=False, indent=2)})


async def api_mcp_config_post(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
        ok, msg = await asyncio.to_thread(sess.mcp_apply_full_json, str(body.get("json_text", "")))
        return JSONResponse({"ok": ok, "message": msg, "mcp": sess.mcp_details()}, status_code=200 if ok else 400)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_mcp_tools(request: Any) -> JSONResponse:
    sess = _get_session()
    server = str(request.query_params.get("server", "")).strip()
    query = str(request.query_params.get("q", "")).strip()
    hits = sess.mcp.search_tools(server=server, query=query, limit=120)
    return JSONResponse({"tools": hits})


async def ws_agent(websocket: WebSocket) -> None:
    await websocket.accept()
    sess = _get_session()
    sess.loop = asyncio.get_running_loop()
    sess.clients.add(websocket)
    await websocket.send_text(json.dumps({"type": "state_sync", "state": await asyncio.to_thread(sess.state_snapshot)}, ensure_ascii=False))
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            mtype = msg.get("type")
            if mtype == "run":
                sess.start_turn(str(msg.get("prompt", "")), msg.get("images") or [], msg.get("files") or [])
            elif mtype == "stop":
                sess.stop_turn()
            elif mtype == "remove_queue":
                sess.remove_queued_prompt(str(msg.get("id", "")))
            elif mtype == "edit_queue":
                with contextlib.suppress(Exception):
                    sess.update_queued_prompt(str(msg.get("id", "")), str(msg.get("prompt", "")))
            elif mtype == "clear_queue":
                sess.clear_prompt_queue()
            elif mtype == "confirm_response":
                sess.resolve_confirm(
                    str(msg.get("id", "")),
                    bool(msg.get("approved", False)),
                    bool(msg.get("enable_yolo", False)),
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        sess.clients.discard(websocket)


VOICE_STT = voice_stt_mod.VoiceSTTEngine()
VOICE_TTS = voice_tts_mod.VoiceTTSEngine()


async def api_voice_status(_request: Any) -> JSONResponse:
    st = await asyncio.to_thread(VOICE_STT.status)
    return JSONResponse({"ok": True, **st, "tts_voices_count": len(VOICE_TTS.list_voices())})


async def api_voice_config_get(_request: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "config": voice_stt_mod.load_voice_config()})


async def api_voice_config_post(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        prev_dev = str(voice_stt_mod.load_voice_config().get("stt_device") or "")
        cfg = voice_stt_mod.save_voice_config(body if isinstance(body, dict) else {})
        if str(cfg.get("stt_device") or "") != prev_dev:
            VOICE_STT.unload_models(cuda_only=False)
        if body.get("preload"):
            VOICE_STT.preload_async(cfg.get("stt_engine"))
        return JSONResponse({"ok": True, "config": cfg})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_voice_voices(_request: Any) -> JSONResponse:
    voices = await asyncio.to_thread(VOICE_TTS.list_voices)
    return JSONResponse({"ok": True, "voices": voices})


async def api_voice_metrics(_request: Any) -> JSONResponse:
    items = list(voice_sess_mod.VOICE_METRICS_LOG)
    return JSONResponse({"ok": True, "metrics": items, "count": len(items)})


async def api_voice_transcribe(request: Any) -> JSONResponse:
    try:
        ctype = (request.headers.get("content-type") or "").lower()
        lang_opt = None
        engine_opt = None
        if "multipart/form-data" in ctype:
            form = await request.form()
            up = form.get("file") or form.get("audio")
            if up is None or not hasattr(up, "read"):
                return JSONResponse({"ok": False, "error": "Ses dosyası bulunamadı."}, status_code=400)
            raw_bytes = await up.read()
            fname = str(getattr(up, "filename", "dictation.webm") or "dictation.webm")
            lang_opt = str(form.get("language") or "").strip() or None
            engine_opt = str(form.get("engine") or "").strip() or None
        else:
            body = await request.json()
            raw_b64 = str(body.get("data") or "")
            if "," in raw_b64:
                raw_b64 = raw_b64.split(",", 1)[1]
            raw_bytes = base64.b64decode(raw_b64) if raw_b64 else b""
            fname = str(body.get("filename") or "dictation.webm")
            lang_opt = str(body.get("language") or "").strip() or None
            engine_opt = str(body.get("engine") or "").strip() or None
        if not raw_bytes:
            return JSONResponse({"ok": False, "error": "Boş ses kaydı."}, status_code=400)
        res = await asyncio.to_thread(
            VOICE_STT.transcribe_bytes,
            raw_bytes,
            filename=fname,
            language=lang_opt,
            engine=engine_opt,
        )
        return JSONResponse({"ok": True, **res})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def ws_voice(websocket: WebSocket) -> None:
    await websocket.accept()
    sess = _get_session()
    sess.loop = asyncio.get_running_loop()
    # Warm up selected local Whisper model in background so first utterance responds immediately
    VOICE_STT.preload_async()
    vs = voice_sess_mod.VoiceChatSession(sess, websocket, VOICE_STT, VOICE_TTS)
    await vs._send_json({
        "type": "voice_ready",
        "config": voice_stt_mod.load_voice_config(),
        "skydive_enabled": vs.skydive_enabled,
    })
    try:
        while True:
            packet = await websocket.receive()
            if packet.get("type") == "websocket.disconnect":
                break
            b_data = packet.get("bytes")
            if b_data is not None:
                await vs.handle_pcm_frame(b_data)
                continue
            t_data = packet.get("text")
            if t_data:
                with contextlib.suppress(Exception):
                    msg = json.loads(t_data)
                    if isinstance(msg, dict):
                        await vs.handle_control(msg)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        vs.cleanup()
        with contextlib.suppress(Exception):
            await vs.trigger_barge_in("ws_closed")


async def ws_dictate(websocket: WebSocket) -> None:
    await websocket.accept()
    VOICE_STT.preload_async()
    ds = voice_dict_mod.StreamingDictationSession(websocket, VOICE_STT)
    await ds._send({
        "type": "dictate_ready",
        "engine": ds.engine,
        "language": ds.lang,
        "is_cloud": ds.is_cloud,
    })
    try:
        while not ds.closed:
            packet = await websocket.receive()
            if packet.get("type") == "websocket.disconnect":
                break
            b_data = packet.get("bytes")
            if b_data is not None:
                await ds.handle_pcm(b_data)
                continue
            t_data = packet.get("text")
            if t_data:
                with contextlib.suppress(Exception):
                    msg = json.loads(t_data)
                    if not isinstance(msg, dict):
                        continue
                    mt = msg.get("type")
                    if mt == "finish":
                        await ds.finish()
                        break
                    if mt == "cancel":
                        await ds.cancel()
                        break
                    if mt == "context":
                        ds.initial_context = str(msg.get("text") or "")[-160:]
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if not ds.closed:
            await ds.cancel()


async def api_skydive_status(_request: Any) -> JSONResponse:
    st = await asyncio.to_thread(skydive_mod.SKYDIVE.status)
    return JSONResponse({"ok": True, **st})


async def api_skydive_pause(_request: Any) -> JSONResponse:
    paused = await asyncio.to_thread(skydive_mod.SKYDIVE.toggle_pause)
    return JSONResponse({"ok": True, "paused": paused})


async def api_skydive_stop(_request: Any) -> JSONResponse:
    await asyncio.to_thread(skydive_mod.SKYDIVE.stop, "Kullanıcı durdurdu", trigger_external=True)
    sess = _get_session()
    sess.stop_turn()
    return JSONResponse({"ok": True, "active": False})


async def api_media_models(_request: Any) -> JSONResponse:
    """Re-scan ComfyUI image models, ACE-Step checkpoints, and audio.cpp packages live without restarting."""
    img_sum, mus_sum = await asyncio.gather(
        asyncio.to_thread(la.ig.available_models_summary),
        asyncio.to_thread(mg.available_music_summary, check_health=False),
    )
    return JSONResponse({"ok": True, "image_gen": img_sum, "music_gen": mus_sum})


async def api_audiocpp_status(_request: Any) -> JSONResponse:
    from core import audiocpp_engine as ac_eng
    info = await asyncio.to_thread(ac_eng.discover_audiocpp_models)
    info["install"] = ac_eng.INSTALLER.status()
    return JSONResponse({"ok": True, **info})


async def api_audiocpp_install(request: Any) -> JSONResponse:
    from core import audiocpp_engine as ac_eng
    try:
        body = await request.json()
    except Exception:
        body = {}
    pkg_id = str(body.get("package_id") or "minimax_music3_q4_0").strip()
    try:
        st = ac_eng.INSTALLER.start(pkg_id)
        return JSONResponse({"ok": True, "install": st})
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    except RuntimeError as exc:
        return JSONResponse({"ok": False, "error": str(exc), "install": ac_eng.INSTALLER.status()}, status_code=409)


async def api_audiocpp_cancel(_request: Any) -> JSONResponse:
    from core import audiocpp_engine as ac_eng
    cancelled = ac_eng.INSTALLER.cancel()
    return JSONResponse({"ok": True, "cancelled": cancelled, "install": ac_eng.INSTALLER.status()})


async def api_skydive_audit(request: Any) -> JSONResponse:
    try:
        lim = int(request.query_params.get("limit", "50"))
    except (TypeError, ValueError):
        lim = 50
    entries = await asyncio.to_thread(sa_mod.read_recent, lim)
    return JSONResponse({"ok": True, "entries": entries})


async def api_skydive_skills_list(request: Any) -> JSONResponse:
    q = str(request.query_params.get("q", "")).strip()
    dom = str(request.query_params.get("domain", "")).strip()
    try:
        lim = int(request.query_params.get("limit", "60"))
    except (TypeError, ValueError):
        lim = 60
    items = await asyncio.to_thread(sk_mod.list_skills, domain=dom, query=q, limit=lim)
    st = await asyncio.to_thread(sk_mod.stats)
    return JSONResponse({"ok": True, "skills": items, "stats": st})


async def api_skydive_skills_save(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        if body.get("kind") == "lesson":
            sk = await asyncio.to_thread(
                sk_mod.record_lesson,
                str(body.get("topic") or body.get("title") or ""),
                str(body.get("mistake") or ""),
                str(body.get("correction") or body.get("steps") or ""),
                domain=str(body.get("domain") or "desktop"),
                app_hint=str(body.get("app_hint") or ""),
            )
        else:
            sk = await asyncio.to_thread(
                sk_mod.save_skill,
                str(body.get("title") or ""),
                body.get("steps") or "",
                domain=str(body.get("domain") or "desktop"),
                app_hint=str(body.get("app_hint") or ""),
                trigger_query=str(body.get("trigger_query") or ""),
                pitfalls=str(body.get("pitfalls") or ""),
                tags=str(body.get("tags") or ""),
                source="user",
            )
        st = await asyncio.to_thread(sk_mod.stats)
        return JSONResponse({"ok": True, "skill": sk, "stats": st})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_skydive_skills_pin(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        sid = int(body.get("id"))
        pinned = bool(body.get("pinned", True))
        sk = await asyncio.to_thread(sk_mod.set_pinned, sid, pinned)
        if sk is None:
            return JSONResponse({"ok": False, "error": "Beceri bulunamadı."}, status_code=404)
        st = await asyncio.to_thread(sk_mod.stats)
        return JSONResponse({"ok": True, "skill": sk, "stats": st})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_skydive_skills_feedback(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        sid = int(body.get("id"))
        succeeded = bool(body.get("succeeded", True))
        note = str(body.get("note") or "")
        sk = await asyncio.to_thread(sk_mod.record_feedback, sid, succeeded, note=note)
        if sk is None:
            return JSONResponse({"ok": False, "error": "Beceri bulunamadı."}, status_code=404)
        st = await asyncio.to_thread(sk_mod.stats)
        return JSONResponse({"ok": True, "skill": sk, "stats": st})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_skydive_skills_delete(request: Any) -> JSONResponse:
    try:
        sid = int(request.path_params.get("skill_id"))
        ok = await asyncio.to_thread(sk_mod.delete_skill, sid)
        st = await asyncio.to_thread(sk_mod.stats)
        return JSONResponse({"ok": ok, "stats": st}, status_code=200 if ok else 404)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_skydive_skills_import_audit(request: Any) -> JSONResponse:
    try:
        body = await request.json() if (request.headers.get("content-length") or "0") != "0" else {}
        lim = int((body or {}).get("limit", 200))
    except Exception:
        lim = 200
    res = await asyncio.to_thread(sk_mod.import_from_audit, lim)
    st = await asyncio.to_thread(sk_mod.stats)
    return JSONResponse({"ok": True, **res, "stats": st})


async def api_skydive_config(request: Any) -> JSONResponse:
    if request.method == "GET":
        return JSONResponse({"ok": True, "config": ds_mod.load_skydive_config()})
    try:
        body = await request.json()
        cfg = ds_mod.save_skydive_config(body if isinstance(body, dict) else {})
        return JSONResponse({"ok": True, "config": cfg})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversations(_request: Any) -> JSONResponse:
    sess = _get_session()
    return JSONResponse({"conversations": sess.list_conversations(), "active_id": sess.conversation_id})


async def api_conversation_new(_request: Any) -> JSONResponse:
    try:
        snap = await asyncio.to_thread(_get_session().new_conversation)
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_select(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        snap = await asyncio.to_thread(_get_session().switch_conversation, str(body.get("id", "")))
        return JSONResponse({"ok": True, "state": snap})
    except FileNotFoundError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_rename(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        snap = await asyncio.to_thread(_get_session().rename_conversation, str(body.get("id", "")), str(body.get("title", "")))
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_delete(request: Any) -> JSONResponse:
    cid = str(request.path_params.get("conv_id", ""))
    try:
        snap = await asyncio.to_thread(_get_session().delete_conversation, cid)
        return JSONResponse({"ok": True, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_revert(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        turn_id = str(body.get("turn_id") or "").strip() or None
        raw_idx = body.get("turn_index")
        turn_index = int(raw_idx) if raw_idx is not None else None
        res = await asyncio.to_thread(_get_session().revert_to_turn, turn_id, turn_index)
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_edit_prompt(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        turn_id = str(body.get("turn_id") or "").strip() or None
        raw_idx = body.get("turn_index")
        turn_index = int(raw_idx) if raw_idx is not None else None
        new_prompt = str(body.get("prompt") or "")
        images = body.get("images")
        res = await asyncio.to_thread(
            _get_session().edit_and_resend_prompt,
            new_prompt,
            turn_id,
            turn_index,
            list(images) if isinstance(images, list) else None,
        )
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_conversation_resume(request: Any) -> JSONResponse:
    try:
        extra = ""
        try:
            body = await request.json()
            if isinstance(body, dict):
                extra = str(body.get("instruction") or "")
        except Exception:
            pass
        res = _get_session().resume_interrupted(extra)
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_mobile_info(request: Any) -> JSONResponse:
    sess = _get_session()
    info = await asyncio.to_thread(sess.get_mobile_info)
    sec_cfg = core_sec.load_security_config()
    info["lan_enabled"] = sec_cfg["lan_enabled"]
    info["lan_require_token"] = sec_cfg["lan_require_token"]
    tok = sec_cfg["lan_token"] if sec_cfg["lan_require_token"] else ""
    if sec_cfg["lan_require_token"] and not tok:
        tok = core_sec.ensure_lan_token()
    if getattr(request.state, "is_loopback", False) and tok:
        info["lan_token"] = tok
    apk = mob_mod.find_apk_path()
    ipa = mob_mod.find_ipa_path()
    info["apk_available"] = bool(apk)
    info["apk_name"] = apk.name if apk else ""
    info["apk_size_mb"] = round(apk.stat().st_size / (1024 * 1024), 1) if apk else 0.0
    info["ipa_available"] = bool(ipa)
    info["ipa_name"] = ipa.name if ipa else ""
    info["ipa_size_mb"] = round(ipa.stat().st_size / (1024 * 1024), 1) if ipa else 0.0
    info["ios_pwa_supported"] = True
    urls = mob_mod.build_mobile_urls(str(info.get("primary_url") or "http://127.0.0.1:8787"), token=tok if getattr(request.state, "is_loopback", False) else "")
    info.update(urls)
    try:
        adb_exe = core_paths.find_adb_exe()
        info["adb_available"] = bool(adb_exe is not None and adb_exe.exists())
        if adb_exe is not None and adb_exe.exists():
            out = await asyncio.to_thread(
                subprocess.check_output,
                [str(adb_exe), "devices"],
                text=True,
                timeout=4,
                creationflags=core_paths.NO_WINDOW_FLAG,
            )
            devs = [ln.strip() for ln in out.splitlines()[1:] if ln.strip() and "\tdevice" in ln]
            info["adb_devices"] = devs
        else:
            info["adb_devices"] = []
    except Exception:
        info["adb_devices"] = []
    return JSONResponse(info)


async def api_mobile_qr(request: Any) -> Any:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "QR kodu yalnızca yerel bilgisayardan üretilebilir."}, status_code=403)
    sess = _get_session()
    info = await asyncio.to_thread(sess.get_mobile_info)
    sec_cfg = core_sec.load_security_config()
    tok = ""
    if sec_cfg["lan_require_token"]:
        tok = sec_cfg["lan_token"] or core_sec.ensure_lan_token()
    urls = mob_mod.build_mobile_urls(str(info.get("primary_url") or "http://127.0.0.1:8787"), token=tok)
    mode = str(request.query_params.get("mode") or "pair").lower()
    if mode == "apk":
        target_url = urls["apk_url"]
    elif mode == "ios":
        target_url = urls["ios_pair_url"]
    elif mode == "ipa":
        target_url = urls["ipa_url"]
    elif mode == "web":
        target_url = urls["web_url"]
    else:
        target_url = urls["pair_url"]
    svg = await asyncio.to_thread(mob_mod.render_qr_svg, target_url, scale=7)
    from starlette.responses import Response
    return Response(content=svg, media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


async def api_mobile_pair_page(request: Any) -> HTMLResponse:
    sess = _get_session()
    info = await asyncio.to_thread(sess.get_mobile_info)
    sec_cfg = core_sec.load_security_config()
    tok = str(request.query_params.get("token") or "")
    if not tok and sec_cfg["lan_require_token"]:
        tok = sec_cfg["lan_token"] or ""
    apk = mob_mod.find_apk_path()
    ipa = mob_mod.find_ipa_path()
    req_os = str(request.query_params.get("os") or "").strip().lower()
    preferred_os = req_os if req_os in ("android", "ios") else mob_mod.detect_mobile_os(str(request.headers.get("user-agent") or ""))
    page = mob_mod.render_mobile_pair_html(
        base_url=str(info.get("primary_url") or "http://127.0.0.1:8787"),
        token=tok,
        apk_available=bool(apk),
        apk_name=apk.name if apk else "LocalAIStudio-arm64.apk",
        apk_size_mb=round(apk.stat().st_size / (1024 * 1024), 1) if apk else 0.0,
        ipa_available=bool(ipa),
        ipa_name=ipa.name if ipa else "LocalAIStudio.ipa",
        ipa_size_mb=round(ipa.stat().st_size / (1024 * 1024), 1) if ipa else 0.0,
        preferred_os=preferred_os,
    )
    resp = HTMLResponse(page, headers={"Cache-Control": "no-store"})
    if tok:
        resp.set_cookie("localai_token", tok, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30, path="/")
    return resp


async def api_mobile_apk_download(_request: Any) -> Any:
    apk = mob_mod.find_apk_path()
    if not apk:
        return JSONResponse({"ok": False, "error": "Android APK dosyası bulunamadı."}, status_code=404)
    return FileResponse(
        path=str(apk),
        media_type="application/vnd.android.package-archive",
        filename=apk.name,
        headers={"Cache-Control": "no-store"},
    )


async def api_mobile_ipa_download(_request: Any) -> Any:
    ipa = mob_mod.find_ipa_path()
    if not ipa:
        return JSONResponse({"ok": False, "error": "iOS IPA dosyası bulunamadı. iPhone/iPad için Safari Ana Ekrana Ekle (PWA) kullanabilirsiniz."}, status_code=404)
    return FileResponse(
        path=str(ipa),
        media_type="application/octet-stream",
        filename=ipa.name,
        headers={"Cache-Control": "no-store"},
    )


async def api_mobile_adb_install(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yalnızca yerel bilgisayardan çalıştırılabilir."}, status_code=403)
    apk = mob_mod.find_apk_path()
    adb_exe = core_paths.find_adb_exe()
    if not apk:
        return JSONResponse({"ok": False, "error": "Android APK dosyası bulunamadı."}, status_code=404)
    if not adb_exe or not adb_exe.exists():
        return JSONResponse({"ok": False, "error": "ADB aracı bulunamadı."}, status_code=404)
    serial = ""
    try:
        body = await request.json()
        serial = str(body.get("serial") or "").strip()
    except Exception:
        pass
    sess = _get_session()
    port = int(os.environ.get("LOCALAI_PUBLIC_PORT") or sess.listen_port or 8787)
    res = await asyncio.to_thread(mob_mod.adb_install_and_launch, adb_exe, apk, serial=serial, port=port)
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)


async def api_upload(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"ok": False, "error": "Yüklenecek dosya bulunamadı."}, status_code=400)
        raw_name = str(getattr(upload, "filename", "") or "dosya")
        raw_bytes = await upload.read()
        if not raw_bytes:
            return JSONResponse({"ok": False, "error": "Boş dosya yüklenemez."}, status_code=400)
        if len(raw_bytes) > att_mod.MAX_FILE_BYTES:
            return JSONResponse(
                {"ok": False, "error": f"Dosya çok büyük (en fazla {att_mod.format_size(att_mod.MAX_FILE_BYTES)})."},
                status_code=413,
            )

        def _save_and_inspect() -> dict[str, Any]:
            MEDIA_DIR.mkdir(parents=True, exist_ok=True)
            safe_name = att_mod.sanitize_filename(raw_name)
            cid_safe = _safe_id(sess.conversation_id)
            saved_name = f"{cid_safe}_file_{uuid.uuid4().hex[:8]}_{safe_name}"
            fp = (MEDIA_DIR / saved_name).resolve()
            if not fp.is_relative_to(MEDIA_DIR.resolve()):
                raise ValueError("Geçersiz dosya yolu.")
            fp.write_bytes(raw_bytes)
            info = att_mod.extract_file_text(fp, max_chars=4000)
            return {
                "name": safe_name,
                "saved_name": saved_name,
                "url": f"/api/media/{saved_name}",
                "size": len(raw_bytes),
                "size_label": att_mod.format_size(len(raw_bytes)),
                "ext": info["ext"],
                "kind": info["kind"],
                "preview_ready": bool(info["text"]),
                "chars": info["chars"],
                "truncated": info["truncated"],
                "note": info["note"],
            }

        file_meta = await asyncio.to_thread(_save_and_inspect)
        return JSONResponse({"ok": True, "file": file_meta})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


SAFE_INLINE_AUDIO_EXTS = frozenset({".mp3", ".wav", ".ogg", ".flac", ".m4a", ".opus", ".aac"})


async def api_music_cover(request: Any) -> JSONResponse:
    sess = _get_session()
    try:
        body = await request.json()
    except Exception:
        body = {}
    track_id = str(body.get("track_id") or "").strip()
    req_cid = str(body.get("conv_id") or sess.conversation_id).strip()
    title = str(body.get("title") or "LocalAI Track").strip()
    genre_label = str(body.get("genre_label") or "").strip()
    prompt_txt = str(body.get("prompt") or "").strip()
    if not track_id:
        return JSONResponse({"ok": False, "error": "track_id gerekli."}, status_code=400)

    def _gen_cover() -> dict[str, Any]:
        avail = la.ig.available_models_summary()
        if not (avail.get("comfy_exists") and (avail.get("noctq_v4") or avail.get("moss_sft") or int(avail.get("custom_count") or 0) > 0)):
            raise RuntimeError("AI kapak görseli için ComfyUI modeli kurulu değil.")
        cover_prompt = mc_mod.build_ai_cover_prompt(title, genre_label, prompt_txt)
        cid_safe = _safe_id(req_cid)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"{cid_safe}_cover_ai_{_safe_id(track_id)}_{uuid.uuid4().hex[:4]}.jpg"
        out_path = MEDIA_DIR / fname
        _saved, raw_png = la.ig.generate_local_image(
            cover_prompt,
            aspect_ratio="1:1",
            steps=12,
            output_dest=out_path,
            engine="auto",
            unload_llm_fn=lambda: la.unload_idle_models(sess.base_url),
        )
        mime, b64, _sz = la.encode_image_b64(raw_png, max_dim=768)
        out_path.write_bytes(base64.b64decode(b64))
        cover_url = f"/api/media/{fname}"

        with sess.lock:
            is_view = req_cid == sess.conversation_id
            bg = None if is_view else sess._bg_runs.get(req_cid)
            if is_view or bg is not None:
                turns_list = sess.turn_history_view if is_view else bg["turn_history_view"]
                for t in reversed(turns_list):
                    if t.get("role") == "assistant":
                        for blk in t.get("blocks") or []:
                            if blk.get("kind") == "music" and (blk.get("track") or {}).get("id") == track_id:
                                blk["track"]["cover_url"] = cover_url
                                blk["track"]["cover_is_ai"] = True
            else:
                fp = sess._conv_path(req_cid)
                if fp.is_file():
                    with contextlib.suppress(Exception):
                        d = json.loads(fp.read_text(encoding="utf-8"))
                        for t in d.get("ui_turns") or []:
                            if t.get("role") == "assistant":
                                for blk in t.get("blocks") or []:
                                    if blk.get("kind") == "music" and (blk.get("track") or {}).get("id") == track_id:
                                        blk["track"]["cover_url"] = cover_url
                                        blk["track"]["cover_is_ai"] = True
                        core_paths.atomic_write_json(fp, d)
        sess._save_current_conversation(conv_id=req_cid)
        sess.broadcast({"type": "music_cover_updated", "track_id": track_id, "cover_url": cover_url, "cover_is_ai": True})
        return {"ok": True, "track_id": track_id, "cover_url": cover_url, "cover_is_ai": True}

    try:
        res = await asyncio.to_thread(_gen_cover)
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_media(request: Any) -> FileResponse | JSONResponse:
    fname = Path(str(request.path_params.get("filename", ""))).name
    fp = (MEDIA_DIR / fname).resolve()
    if not fp.is_file() or not fp.is_relative_to(MEDIA_DIR.resolve()):
        return JSONResponse({"error": "Bulunamadı"}, status_code=404)
    ext = fp.suffix.lower()
    headers = {"X-Content-Type-Options": "nosniff"}
    if ext not in att_mod.SAFE_INLINE_IMAGE_EXTS and ext not in SAFE_INLINE_AUDIO_EXTS:
        headers["Content-Disposition"] = f'attachment; filename="{att_mod.sanitize_filename(fname)}"'
    return FileResponse(str(fp), headers=headers)


async def api_plan_approve(request: Any) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        return JSONResponse(_get_session().approve_plan(str(body.get("id", ""))))
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_plan_revise(request: Any) -> JSONResponse:
    try:
        body = await request.json()
        return JSONResponse(_get_session().revise_plan(str(body.get("id", "")), str(body.get("feedback", ""))))
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_plan_reject(request: Any) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        return JSONResponse(_get_session().reject_plan(str(body.get("id", ""))))
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def _internal_reload_state(_request: Any) -> JSONResponse:
    snap = _get_session().reload_from_disk()
    return JSONResponse({"ok": True, "boot_id": BOOT_ID, "conversation_id": snap.get("conversation_id")})


async def api_compact(_request: Any) -> JSONResponse:
    try:
        res = await asyncio.to_thread(_get_session().compact_now)
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_providers_list(_request: Any) -> JSONResponse:
    sess = _get_session()
    return JSONResponse({"ok": True, "providers": sess.providers.list_providers()})


async def api_providers_discover_local(_request: Any) -> JSONResponse:
    sess = _get_session()
    found = await asyncio.to_thread(sess.providers.discover_local_engines)
    return JSONResponse({"ok": True, "engines": found})


async def api_provider_connect(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Sağlayıcı anahtarları yalnızca yerel bilgisayardan değiştirilebilir."}, status_code=403)
    sess = _get_session()
    pid = str(request.path_params.get("pid") or "").strip()
    body = await request.json()
    try:
        entry = sess.providers.connect(
            pid,
            api_key=body.get("api_key"),
            base_url=body.get("base_url"),
            custom_model=body.get("custom_model"),
        )
        cat = await asyncio.to_thread(sess.providers.get_provider_catalog, pid, force_refresh=True)
        model_count = int(cat.get("total") or 0)
        cat_err = ""
        for pm in cat.get("providers") or []:
            if pm.get("id") == pid and pm.get("error"):
                cat_err = str(pm["error"])
        snap = sess.state_snapshot()
        sess.broadcast({"type": "state_sync", "state": snap})
        return JSONResponse({
            "ok": True,
            "provider": entry,
            "model_count": model_count,
            "catalog_error": cat_err,
            "state": snap,
        })
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_providers_catalog(request: Any) -> JSONResponse:
    sess = _get_session()
    pid = str(request.query_params.get("provider") or "").strip() or None
    refresh = str(request.query_params.get("refresh") or "").strip().lower() in ("1", "true", "yes")
    try:
        cat = await asyncio.to_thread(sess.providers.get_provider_catalog, pid, force_refresh=refresh)
        return JSONResponse(cat)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_provider_models_update(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Model tercihleri yalnızca yerel bilgisayardan değiştirilebilir."}, status_code=403)
    sess = _get_session()
    pid = str(request.path_params.get("pid") or "").strip()
    body = await request.json()
    try:
        prefs = sess.providers.update_model_prefs(
            pid,
            toggle_enabled=body.get("toggle_enabled"),
            enabled_value=body.get("enabled_value"),
            toggle_favorite=body.get("toggle_favorite"),
            set_enabled=body.get("set_enabled"),
            enable_all=bool(body.get("enable_all", False)),
            reset_enabled=bool(body.get("reset_enabled", False)),
            add_custom=body.get("add_custom"),
            remove_custom=body.get("remove_custom"),
        )
        snap = sess.state_snapshot()
        sess.broadcast({"type": "state_sync", "state": snap})
        return JSONResponse({"ok": True, "prefs": prefs, "state": snap})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_provider_test(request: Any) -> JSONResponse:
    sess = _get_session()
    pid = str(request.path_params.get("pid") or "").strip()
    ok, msg = await asyncio.to_thread(sess.providers.test_connection, pid)
    return JSONResponse({"ok": ok, "message": msg}, status_code=200 if ok else 400)


async def api_provider_disconnect(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yalnızca yerel bilgisayardan erişilebilir."}, status_code=403)
    sess = _get_session()
    pid = str(request.path_params.get("pid") or "").strip()
    sess.providers.disconnect(pid)
    snap = sess.state_snapshot()
    sess.broadcast({"type": "state_sync", "state": snap})
    return JSONResponse({"ok": True, "state": snap})


async def api_auth_openrouter_start(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "OAuth yalnızca yerel bilgisayardan başlatılabilir."}, status_code=403)
    port = int(os.environ.get("LOCALAI_PUBLIC_PORT") or _get_session().listen_port or 8787)
    cb = f"http://127.0.0.1:{port}/api/auth/openrouter/callback"
    info = oauth_mod.start_openrouter_pkce(cb)
    return JSONResponse(info)


async def api_auth_openrouter_callback(request: Any) -> HTMLResponse:
    code = str(request.query_params.get("code") or "")
    state = str(request.query_params.get("state") or "")
    ok, api_key, msg = await asyncio.to_thread(oauth_mod.exchange_openrouter_code, code, state)
    if ok and api_key:
        sess = _get_session()
        sess.providers.connect("openrouter", api_key=api_key)
        sess.broadcast({"type": "status", "level": "info", "text": "OpenRouter hesabı bağlandı!"})
        sess.broadcast({"type": "state_sync", "state": sess.state_snapshot()})
        return HTMLResponse(
            "<html><body style='background:#0b0d12;color:#e5e9f5;font-family:system-ui;display:flex;align-items:center;justify-content:center;height:100vh'>"
            "<div style='text-align:center'><h2>✅ OpenRouter Bağlandı</h2><p>Bu sekmeyi kapatıp LocalAI Studio'ya dönebilirsiniz.</p>"
            "<script>setTimeout(()=>window.close(),1500)</script></div></body></html>"
        )
    return HTMLResponse(
        f"<html><body style='background:#0b0d12;color:#fda4af;font-family:system-ui;padding:40px'><h2>Bağlantı Hatası</h2><p>{msg}</p></body></html>",
        status_code=400,
    )


async def api_hardware(_request: Any) -> JSONResponse:
    hw = await asyncio.to_thread(hp_mod.profile_hardware)
    return JSONResponse({"ok": True, "hardware": hw})


async def api_runtime_status(_request: Any) -> JSONResponse:
    st = await asyncio.to_thread(rt_mod.runtime_status)
    return JSONResponse({"ok": True, "runtime": st})


async def api_runtime_install(_request: Any) -> JSONResponse:
    try:
        rel = await asyncio.to_thread(rt_mod.fetch_latest_release_info)
        if not rel.get("download_url"):
            return JSONResponse({"ok": False, "error": "Donanımınız için uygun llama.cpp paketi bulunamadı."}, status_code=404)
        exe = await asyncio.to_thread(rt_mod.install_llama_runtime, rel["download_url"])
        return JSONResponse({"ok": True, "exe": str(exe), "tag": rel.get("tag", "")})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_hub_recommended(_request: Any) -> JSONResponse:
    hw = await asyncio.to_thread(hp_mod.profile_hardware)
    return JSONResponse({"ok": True, "hardware": hw, "items": hub_mod.CURATED_RECOMMENDATIONS})


async def api_hub_search(request: Any) -> JSONResponse:
    q = str(request.query_params.get("q") or "")
    cat = str(request.query_params.get("category") or "")
    try:
        items = await asyncio.to_thread(hub_mod.search_huggingface_gguf, q, category=cat)
        return JSONResponse({"ok": True, "items": items})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_hub_repo(request: Any) -> JSONResponse:
    repo_id = str(request.query_params.get("repo_id") or "")
    try:
        hw = await asyncio.to_thread(hp_mod.profile_hardware)
        info = await asyncio.to_thread(hub_mod.inspect_hf_repo, repo_id, hw)
        return JSONResponse({"ok": True, "repo": info, "hardware": hw})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


async def api_hub_installed(_request: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "models": await asyncio.to_thread(hub_mod.list_installed_models)})


async def api_hub_downloads(_request: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "jobs": _get_session().downloads.list_jobs()})


async def api_hub_download_start(request: Any) -> JSONResponse:
    sess = _get_session()
    body = await request.json()
    repo_id = str(body.get("repo_id") or "").strip()
    model_id = str(body.get("model_id") or "").strip()
    files = list(body.get("files") or [])
    if not repo_id or not model_id or not files:
        return JSONResponse({"ok": False, "error": "repo_id, model_id ve files zorunludur."}, status_code=400)
    job = sess.downloads.start_download(
        repo_id=repo_id,
        model_id=model_id,
        files=[str(f) for f in files],
        mmproj=str(body.get("mmproj") or ""),
        total_bytes=int(body.get("total_bytes") or 0),
        preset_params=dict(body.get("preset_params") or {}),
    )
    return JSONResponse({"ok": True, "job": job.to_dict()})


async def api_hub_download_action(request: Any) -> JSONResponse:
    sess = _get_session()
    jid = str(request.path_params.get("jid") or "")
    act = str(request.path_params.get("action") or "")
    if act == "pause":
        ok = sess.downloads.pause(jid)
    elif act == "resume":
        ok = sess.downloads.resume(jid)
    elif act == "cancel":
        ok = sess.downloads.cancel(jid)
    else:
        return JSONResponse({"ok": False, "error": "Geçersiz aksiyon."}, status_code=400)
    return JSONResponse({"ok": ok})


async def api_hub_delete_installed(request: Any) -> JSONResponse:
    if not getattr(request.state, "is_loopback", False):
        return JSONResponse({"ok": False, "error": "Yalnızca yerel bilgisayardan silinebilir."}, status_code=403)
    sess = _get_session()
    mid = str(request.path_params.get("model_id") or "").strip()

    def _delete() -> tuple[dict[str, Any], int]:
        models = hub_mod.list_installed_models()
        target = next((m for m in models if m["id"] == mid), None)
        if not target:
            return {"ok": False, "error": "Model bulunamadı."}, 404
        mp = Path(target["path"])
        if mp.is_file():
            m = hub_mod.SHARD_RE.match(mp.name)
            if m:
                for sib in mp.parent.glob(f"{m.group('base')}-*-of-{m.group('total')}.gguf"):
                    sib.unlink(missing_ok=True)
            else:
                mp.unlink(missing_ok=True)
        sess._installed_cache = None
        snap = sess.state_snapshot()
        return {"ok": True, "state": snap}, 200

    payload, status = await asyncio.to_thread(_delete)
    if status == 200:
        sess.broadcast({"type": "state_sync", "state": payload["state"]})
    return JSONResponse(payload, status_code=status)


async def serve_index(request: Any) -> FileResponse:
    resp = FileResponse(str(WEB_UI_DIR / "index.html"), headers={"Cache-Control": "no-store"})
    headers = {k.lower(): v for k, v in request.headers.items()}
    hdr_tok = ""
    auth = headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        hdr_tok = auth[7:].strip()
    if not hdr_tok:
        hdr_tok = (headers.get("x-localai-token") or "").strip()
    if not hdr_tok and hasattr(request, "query_params"):
        hdr_tok = str(request.query_params.get("token") or "").strip()
    if hdr_tok:
        sec_cfg = core_sec.load_security_config()
        expected = sec_cfg.get("lan_token") or ""
        if expected and core_sec.hmac.compare_digest(hdr_tok, expected):
            resp.set_cookie(
                "localai_token",
                hdr_tok,
                httponly=True,
                samesite="lax",
                max_age=60 * 60 * 24 * 30,
                path="/",
            )
    elif headers.get("x-localai-clear-token") == "1":
        resp.delete_cookie("localai_token", path="/")
    return resp


async def serve_manifest(_request: Any) -> Any:
    fp = WEB_UI_DIR / "manifest.webmanifest"
    if fp.is_file():
        return FileResponse(str(fp), media_type="application/manifest+json", headers={"Cache-Control": "no-store"})
    return JSONResponse({"error": "manifest bulunamadı"}, status_code=404)


async def serve_apple_touch_icon(_request: Any) -> Any:
    fp = WEB_UI_DIR / "icons" / "apple-touch-icon.png"
    if fp.is_file():
        return FileResponse(str(fp), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    return JSONResponse({"error": "icon bulunamadı"}, status_code=404)


async def serve_favicon(_request: Any) -> Any:
    fp = WEB_UI_DIR / "icons" / "icon-192.png"
    if fp.is_file():
        return FileResponse(str(fp), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    from starlette.responses import Response
    return Response(status_code=204)


class _NoCacheStaticMiddleware:
    """Prevent stale browser/WebView caching of UI assets across live promotions."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or ""
        if path != "/" and not path.startswith("/static/"):
            await self.app(scope, receive, send)
            return

        async def _send(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in (message.get("headers") or [])
                    if k.lower() not in (b"cache-control", b"etag", b"last-modified")
                ]
                headers.append((b"cache-control", b"no-store, must-revalidate"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, _send)


def create_app(
    base_url: str,
    no_mcp: bool = False,
    start_passive: bool = False,
    listen_port: int = 8787,
) -> Starlette:
    global SESSION
    if sys.platform == "win32":
        with contextlib.suppress(Exception):
            import ctypes
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    SESSION = AgentSession(
        base_url=base_url,
        no_mcp=no_mcp,
        start_passive=start_passive,
        listen_port=listen_port,
    )
    if getattr(create_app, "_prev_stop_hook", None) is not None:
        skydive_mod.SKYDIVE.remove_external_stop_hook(create_app._prev_stop_hook)
    if getattr(create_app, "_prev_state_listener", None) is not None:
        skydive_mod.SKYDIVE.remove_state_listener(create_app._prev_state_listener)

    _stop_hook = SESSION.stop_turn
    create_app._prev_stop_hook = _stop_hook
    skydive_mod.SKYDIVE.add_external_stop_hook(_stop_hook)

    def _on_skydive_state(snap: dict[str, Any]) -> None:
        if SESSION is None:
            return
        auto_hide = bool(snap.get("auto_hide_window", True))
        SESSION.broadcast({
            "type": "skydive_status",
            "active": bool(snap.get("active", False)),
            "paused": bool(snap.get("paused", False)),
            "stopped": bool(snap.get("stopped", False)),
            "reason": str(snap.get("reason") or ""),
            "status_text": str(snap.get("status_text") or ""),
            "auto_hide": auto_hide,
            "auto_hide_window": auto_hide,
        })

    create_app._prev_state_listener = _on_skydive_state
    skydive_mod.SKYDIVE.add_state_listener(_on_skydive_state)

    @contextlib.asynccontextmanager
    async def lifespan(_app: Starlette):
        assert SESSION is not None
        loop = asyncio.get_running_loop()
        SESSION.loop = loop
        if sys.platform == "win32":
            _orig_exc_handler = loop.get_exception_handler()
            def _win_conn_reset_filter(lp: asyncio.AbstractEventLoop, ctx: dict[str, Any]) -> None:
                exc = ctx.get("exception")
                if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                    winerr = getattr(exc, "winerror", None)
                    if winerr in (10054, 10053, 995) or "_ProactorBasePipeTransport" in str(ctx.get("message", "")) or "_call_connection_lost" in str(ctx.get("handle", "")):
                        return
                if _orig_exc_handler is not None:
                    _orig_exc_handler(lp, ctx)
                else:
                    lp.default_exception_handler(ctx)
            loop.set_exception_handler(_win_conn_reset_filter)

        if not start_passive:
            SESSION.start_mcp_boot_async()

            def _auto_services_boot() -> None:
                assert SESSION is not None
                with contextlib.suppress(Exception):
                    if SESSION.providers.is_local_llama_model(SESSION.model):
                        la.ensure_server_running(SESSION.base_url)
                # Do NOT eagerly preload Whisper (large-v3) at boot so LLM keeps full RAM/VRAM;
                # Whisper loads lazily on first voice/dictation session.
                with contextlib.suppress(Exception):
                    VOICE_TTS.warm_ack_cache_async()
                with contextlib.suppress(Exception):
                    from core import desktop_apps as da_mod
                    da_mod.warm_app_index_async()
                with contextlib.suppress(Exception):
                    sk_mod.ensure_db()
                with contextlib.suppress(Exception):
                    cm_mod.schedule_public_ctx_refresh_async()

            threading.Thread(target=_auto_services_boot, daemon=True, name="web-agent-auto-services").start()

        def _idle_watcher() -> None:
            assert SESSION is not None
            while not SESSION._stop_idle_event.wait(15.0):
                if SESSION.idle_sleep_sec <= 0 or SESSION.passive_mode or SESSION.running or SESSION.prompt_queue:
                    continue
                if (time.monotonic() - SESSION.last_activity_ts) >= SESSION.idle_sleep_sec:
                    try:
                        SESSION.enter_passive_mode(reason="auto")
                    except Exception:
                        pass

        idle_thread = threading.Thread(target=_idle_watcher, daemon=True, name="web-agent-idle-sleep")
        idle_thread.start()
        try:
            yield
        finally:
            SESSION._stop_idle_event.set()
            SESSION.stop_turn()
            la.close_browser_bridge()
            if os.environ.get("LOCALAI_MANAGED_WORKER") != "1":
                la.stop_all_background_processes()
                la.ig.stop_comfyui()
                with contextlib.suppress(Exception):
                    import music_gen as mg_mod
                    mg_mod.stop_server()
            wt = getattr(SESSION, "_worker_thread", None)
            if wt is not None and wt.is_alive():
                wt.join(timeout=1.5)
            ide_routes.close_ide_services(SESSION)
            SESSION.mcp.close()

    routes = [
        Route("/", serve_index, methods=["GET"]),
        Route("/manifest.webmanifest", serve_manifest, methods=["GET"]),
        Route("/apple-touch-icon.png", serve_apple_touch_icon, methods=["GET"]),
        Route("/favicon.ico", serve_favicon, methods=["GET"]),
        Route("/api/ping", api_ping, methods=["GET"]),
        Route("/api/security", api_security_get, methods=["GET"]),
        Route("/api/security", api_security_post, methods=["POST"]),
        Route("/api/state", api_state, methods=["GET"]),
        Route("/api/mobile/info", api_mobile_info, methods=["GET"]),
        Route("/api/mobile/qr", api_mobile_qr, methods=["GET"]),
        Route("/api/mobile/apk", api_mobile_apk_download, methods=["GET"]),
        Route("/api/mobile/ipa", api_mobile_ipa_download, methods=["GET"]),
        Route("/api/mobile/adb-install", api_mobile_adb_install, methods=["POST"]),
        Route("/mobile/pair", api_mobile_pair_page, methods=["GET"]),
        Route("/api/telemetry", api_telemetry, methods=["GET"]),
        Route("/api/sleep", api_sleep, methods=["POST"]),
        Route("/api/wake", api_wake, methods=["POST"]),
        Route("/api/server/ensure", api_server_ensure, methods=["POST"]),
        Route("/api/config", api_config, methods=["POST"]),
        Route("/api/compact", api_compact, methods=["POST"]),
        Route("/api/providers", api_providers_list, methods=["GET"]),
        Route("/api/providers/catalog", api_providers_catalog, methods=["GET"]),
        Route("/api/providers/discover-local", api_providers_discover_local, methods=["GET"]),
        Route("/api/providers/{pid}/connect", api_provider_connect, methods=["POST"]),
        Route("/api/providers/{pid}/models", api_provider_models_update, methods=["POST"]),
        Route("/api/providers/{pid}/test", api_provider_test, methods=["POST"]),
        Route("/api/providers/{pid}/disconnect", api_provider_disconnect, methods=["DELETE"]),
        Route("/api/auth/openrouter/start", api_auth_openrouter_start, methods=["GET"]),
        Route("/api/auth/openrouter/callback", api_auth_openrouter_callback, methods=["GET"]),
        Route("/api/hardware", api_hardware, methods=["GET"]),
        Route("/api/runtime", api_runtime_status, methods=["GET"]),
        Route("/api/runtime/install", api_runtime_install, methods=["POST"]),
        Route("/api/hub/recommended", api_hub_recommended, methods=["GET"]),
        Route("/api/hub/search", api_hub_search, methods=["GET"]),
        Route("/api/hub/repo", api_hub_repo, methods=["GET"]),
        Route("/api/hub/installed", api_hub_installed, methods=["GET"]),
        Route("/api/hub/downloads", api_hub_downloads, methods=["GET"]),
        Route("/api/hub/download", api_hub_download_start, methods=["POST"]),
        Route("/api/hub/downloads/{jid}/{action}", api_hub_download_action, methods=["POST"]),
        Route("/api/hub/installed/{model_id}", api_hub_delete_installed, methods=["DELETE"]),
        Route("/api/clear", api_clear, methods=["POST"]),
        Route("/api/conversations", api_conversations, methods=["GET"]),
        Route("/api/conversations/new", api_conversation_new, methods=["POST"]),
        Route("/api/conversations/select", api_conversation_select, methods=["POST"]),
        Route("/api/conversations/rename", api_conversation_rename, methods=["POST"]),
        Route("/api/conversations/revert", api_conversation_revert, methods=["POST"]),
        Route("/api/conversations/edit_prompt", api_conversation_edit_prompt, methods=["POST"]),
        Route("/api/conversations/resume", api_conversation_resume, methods=["POST"]),
        Route("/api/conversations/{conv_id}", api_conversation_delete, methods=["DELETE"]),
        Route("/api/upload", api_upload, methods=["POST"]),
        Route("/api/music/cover", api_music_cover, methods=["POST"]),
        Route("/api/media/models", api_media_models, methods=["GET"]),
        Route("/api/media/audiocpp/status", api_audiocpp_status, methods=["GET"]),
        Route("/api/media/audiocpp/install", api_audiocpp_install, methods=["POST"]),
        Route("/api/media/audiocpp/cancel", api_audiocpp_cancel, methods=["POST"]),
        Route("/api/media/{filename}", api_media, methods=["GET"]),
        Route("/api/plan/approve", api_plan_approve, methods=["POST"]),
        Route("/api/plan/revise", api_plan_revise, methods=["POST"]),
        Route("/api/plan/reject", api_plan_reject, methods=["POST"]),
        Route("/api/stop", api_stop, methods=["POST"]),
        Route("/api/queue/clear", api_queue_clear, methods=["POST"]),
        Route("/api/queue/{qid}", api_queue_update, methods=["PATCH", "PUT"]),
        Route("/api/queue/{qid}", api_queue_remove, methods=["DELETE"]),
        Route("/api/screen", api_screen, methods=["POST"]),
        Route("/api/adb/devices", api_adb_devices, methods=["GET"]),
        Route("/api/fs/list", api_fs_list, methods=["GET"]),
        Route("/api/fs/preview", api_fs_preview, methods=["GET"]),
        Route("/api/browse-native", api_browse_native, methods=["POST"]),
        Route("/api/mcp", api_mcp_info, methods=["GET"]),
        Route("/api/mcp/presets", api_mcp_presets, methods=["GET"]),
        Route("/api/mcp/connect", api_mcp_connect, methods=["POST"]),
        Route("/api/mcp/toggle", api_mcp_toggle, methods=["POST"]),
        Route("/api/mcp/reconnect", api_mcp_reconnect, methods=["POST"]),
        Route("/api/mcp/add", api_mcp_add, methods=["POST"]),
        Route("/api/mcp/config", api_mcp_config_get, methods=["GET"]),
        Route("/api/mcp/config", api_mcp_config_post, methods=["POST"]),
        Route("/api/mcp/tools", api_mcp_tools, methods=["GET"]),
        Route("/api/mcp/{name}", api_mcp_remove, methods=["DELETE"]),
        Route("/api/voice/status", api_voice_status, methods=["GET"]),
        Route("/api/voice/config", api_voice_config_get, methods=["GET"]),
        Route("/api/voice/config", api_voice_config_post, methods=["POST"]),
        Route("/api/voice/voices", api_voice_voices, methods=["GET"]),
        Route("/api/voice/metrics", api_voice_metrics, methods=["GET"]),
        Route("/api/voice/transcribe", api_voice_transcribe, methods=["POST"]),
        Route("/api/skydive/status", api_skydive_status, methods=["GET"]),
        Route("/api/skydive/pause", api_skydive_pause, methods=["POST"]),
        Route("/api/skydive/stop", api_skydive_stop, methods=["POST"]),
        Route("/api/skydive/config", api_skydive_config, methods=["GET", "POST"]),
        Route("/api/skydive/audit", api_skydive_audit, methods=["GET"]),
        Route("/api/skydive/skills", api_skydive_skills_list, methods=["GET"]),
        Route("/api/skydive/skills", api_skydive_skills_save, methods=["POST"]),
        Route("/api/skydive/skills/pin", api_skydive_skills_pin, methods=["POST"]),
        Route("/api/skydive/skills/feedback", api_skydive_skills_feedback, methods=["POST"]),
        Route("/api/skydive/skills/import-audit", api_skydive_skills_import_audit, methods=["POST"]),
        Route("/api/skydive/skills/{skill_id:int}", api_skydive_skills_delete, methods=["DELETE"]),
        Route("/_internal/reload_state", _internal_reload_state, methods=["POST"]),
        WebSocketRoute("/ws/agent", ws_agent),
        WebSocketRoute("/ws/voice", ws_voice),
        WebSocketRoute("/ws/dictate", ws_dictate),
        *ide_routes.build_ide_routes(_get_session),
    ]
    if WEB_UI_DIR.exists():
        routes.append(Mount("/static", StaticFiles(directory=str(WEB_UI_DIR)), name="static"))
    middleware = [
        Middleware(_NoCacheStaticMiddleware),
        Middleware(core_sec.SecurityMiddleware),
    ]
    return Starlette(routes=routes, lifespan=lifespan, middleware=middleware)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass

    parser = argparse.ArgumentParser(description="LocalAI Ultra Pro Web UI")
    parser.add_argument("--host", default=core_sec.default_bind_host())
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-mcp", action="store_true")
    parser.add_argument("--start-passive", action="store_true", help="Baslangicta 0 VRAM pasif arka plan dinleyicisi olarak ac")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LOCALAI_BASE_URL", "http://127.0.0.1:8080/v1"),
    )
    args = parser.parse_args()

    app = create_app(base_url=args.base_url, no_mcp=args.no_mcp, start_passive=args.start_passive, listen_port=args.port)
    open_host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
    url = f"http://{open_host}:{args.port}"
    print(f"LocalAI Web Studio -> {url} (bind {args.host}:{args.port}, passive={args.start_passive})", flush=True)
    if not args.no_browser:
        threading.Timer(1.1, lambda: webbrowser.open(url)).start()
    srv = uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.port, log_level="info"))
    if sys.platform == "win32":
        asyncio.run(srv.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(srv.serve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
