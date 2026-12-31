"""Local Music Generation Bridge via ACE-Step 1.5 API (v15-turbo + 5Hz LM)."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import httpx

from core import paths as core_paths

ACESTEP_DIR: Path = core_paths.find_acestep_dir() or (core_paths.DATA_DIR / "ACE-Step-1.5")
ACESTEP_URL = os.environ.get("LOCALAI_ACESTEP_URL", "http://127.0.0.1:8001").rstrip("/")
ACESTEP_PID_FILE = core_paths.LOGS_DIR / "acestep_api.pid"
ACESTEP_STATE_FILE = core_paths.LOGS_DIR / "acestep_active.json"
MUSIC_OUTPUT_DIR = core_paths.CAPTURES_DIR / "generated" / "music"

VENV_PYTHON = ACESTEP_DIR / ".venv" / "Scripts" / "python.exe"
CHECKPOINTS_DIR = ACESTEP_DIR / "checkpoints"

SERVER_LOCK = threading.Lock()
_ACESTEP_IDLE_TIMER: threading.Timer | None = None
ACESTEP_IDLE_STOP_SEC = float(os.environ.get("LOCALAI_ACESTEP_IDLE_SEC", "120"))


def _cancel_idle_stop_timer() -> None:
    global _ACESTEP_IDLE_TIMER
    t = _ACESTEP_IDLE_TIMER
    _ACESTEP_IDLE_TIMER = None
    if t is not None:
        t.cancel()


def _schedule_idle_stop() -> None:
    """Auto-stop ACE-Step after idle grace period so it never sits as a 14GB RAM/CUDA zombie."""
    global _ACESTEP_IDLE_TIMER
    _cancel_idle_stop_timer()
    if ACESTEP_IDLE_STOP_SEC <= 0:
        return
    t = threading.Timer(ACESTEP_IDLE_STOP_SEC, stop_server)
    t.daemon = True
    t.name = "acestep-idle-stop"
    _ACESTEP_IDLE_TIMER = t
    t.start()


def stop_server() -> bool:
    """Terminate managed ACE-Step API server to free ~14GB RAM and CUDA context."""
    with SERVER_LOCK:
        _cancel_idle_stop_timer()
        pid = _read_pid()
        stopped = False
        if pid:
            try:
                core_paths.kill_process_tree(pid, timeout=5.0)
                stopped = True
            except Exception:
                pass
        try:
            ACESTEP_PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass
        try:
            ACESTEP_STATE_FILE.unlink(missing_ok=True)
        except OSError:
            pass
        return stopped

MUSIC_GENRES: dict[str, dict[str, Any]] = {
    "pop": {
        "label": "Pop",
        "caption": "catchy pop song with bright synths, punchy drums, singable chorus hook and polished lead vocals, radio-ready production",
        "bpm": 114, "key_scale": "C Major", "time_signature": "4",
    },
    "rock": {
        "label": "Rock",
        "caption": "driving rock song with distorted electric guitars, powerful drumming and gritty vocals",
        "bpm": 130, "key_scale": "E Minor", "time_signature": "4",
    },
    "anatolian_rock": {
        "label": "Anadolu Rock",
        "caption": "anatolian rock with psychedelic electric baglama, fuzzy wah guitar, groove-driven drums and soulful Turkish vocals, 1970s aesthetic",
        "bpm": 115, "key_scale": "A Minor", "time_signature": "4",
    },
    "arabesque": {
        "label": "Arabesque",
        "caption": "arabesque pop with strings section, oriental keyboards, darbuka percussion and emotional Turkish vocals",
        "bpm": 96, "key_scale": "A Minor", "time_signature": "4",
    },
    "edm": {
        "label": "EDM",
        "caption": "energetic EDM festival anthem with heavy bass drop, supersaw synths, four-on-the-floor kick and vocal chops",
        "bpm": 126, "key_scale": "F Minor", "time_signature": "4",
    },
    "lofi": {
        "label": "Lo-fi",
        "caption": "late-night lo-fi hip hop with dusty vinyl crackle, mellow Rhodes piano and soft boom-bap drums",
        "bpm": 80, "key_scale": "Db Minor", "time_signature": "4",
    },
    "jazz": {
        "label": "Jazz",
        "caption": "smooth jazz trio with upright bass, brushed drums, warm saxophone solo and smoky vocals, intimate club atmosphere",
        "bpm": 110, "key_scale": "Bb Major", "time_signature": "4",
    },
    "ballad": {
        "label": "Slow Ballad",
        "caption": "emotional piano ballad with strings and tender melancholic vocals, intimate and heartfelt",
        "bpm": 70, "key_scale": "Ab Major", "time_signature": "4",
    },
    "cinematic": {
        "label": "Cinematik",
        "caption": "dark cinematic orchestral piece with low strings, brass swells and epic percussion — instrumental, no vocals",
        "bpm": 85, "key_scale": "D Minor", "time_signature": "4",
    },
}

MUSIC_DURATIONS: dict[str, float] = {"short": 30.0, "standard": 90.0, "long": 180.0}

VOCAL_LANGUAGES = ("auto", "tr", "en", "instrumental")


def normalize_genre(raw: str | None) -> str:
    val = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    if val in MUSIC_GENRES:
        return val
    aliases = {"anadolu": "anatolian_rock", "anadolum": "anatolian_rock", "lofi_hiphop": "lofi", "lo_fi": "lofi", "slow_ballad": "ballad"}
    return aliases.get(val, "pop")


def normalize_vocal(raw: str | None) -> tuple[str, str]:
    """Return (vocal_mode, vocal_language)."""
    val = str(raw or "").strip().lower()
    if val in ("instrumental", "vocalsiz", "no_vocals", "söz_süz"):
        return "instrumental", "instrumental"
    if val in ("tr", "turkish", "türkçe", "turkce"):
        return "vocal", "tr"
    if val == "en":
        return "vocal", "en"
    return "vocal", "auto"


def normalize_length(raw: str | None, duration_seconds: float | int | None = None) -> tuple[str, float]:
    try:
        dur = float(duration_seconds or 0)
    except (TypeError, ValueError):
        dur = 0.0
    if dur >= 10.0:
        return "custom", min(600.0, max(10.0, dur))
    val = str(raw or "").strip().lower()
    if val in MUSIC_DURATIONS:
        return val, MUSIC_DURATIONS[val]
    return "standard", MUSIC_DURATIONS["standard"]


def _is_lm_checkpoint(name: str) -> bool:
    return "5hz-lm" in name.lower() or "-lm-" in name.lower()


def _is_support_checkpoint(name: str) -> bool:
    low = name.lower()
    return low in (".cache", "vae", "__pycache__") or "embedding" in low or "tokenizer" in low


def _list_acestep_models() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    dit_models: list[dict[str, Any]] = []
    lm_models: list[dict[str, Any]] = []
    if CHECKPOINTS_DIR.is_dir():
        for entry in sorted(CHECKPOINTS_DIR.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_dir() or _is_support_checkpoint(entry.name):
                continue
            has_weights = (entry / "model.safetensors").is_file() or any(
                f.is_file() and f.suffix.lower() in (".safetensors", ".pt", ".bin") for f in entry.iterdir()
            )
            if not has_weights:
                continue
            rec = {
                "id": entry.name,
                "label": entry.name,
                "path": str(entry),
                "available": True,
                "kind": "lm" if _is_lm_checkpoint(entry.name) else "dit",
                "engine": "acestep",
            }
            if _is_lm_checkpoint(entry.name):
                lm_models.append(rec)
            else:
                dit_models.append(rec)
    return dit_models, lm_models


def list_music_models() -> dict[str, Any]:
    """Scan ACE-Step checkpoints AND audio.cpp GGUF packages for selectable music models."""
    dit_models, lm_models = _list_acestep_models()

    audiocpp_info: dict[str, Any] = {
        "runtime": {"installed": False, "cli_path": "", "server_path": "", "backend": "cpu", "version": ""},
        "models": [],
        "incomplete": [],
        "packages": [],
    }
    try:
        from core import audiocpp_engine as ac_eng
        audiocpp_info = ac_eng.discover_audiocpp_models()
    except Exception:
        pass

    # Report non-ACE-Step audio GGUFs accurately (distinguishing supported audio.cpp packages vs incomplete/other)
    external_audio: list[dict[str, Any]] = []
    for inc in audiocpp_info.get("incomplete") or []:
        external_audio.append({
            "id": inc.get("id") or "",
            "label": inc.get("label") or "",
            "arch": "audiocpp",
            "family": inc.get("family") or "",
            "size_gb": inc.get("size_gb") or 0,
            "supported": True,
            "complete": False,
            "package_id": inc.get("package_id") or "",
            "recommended_package": inc.get("recommended_package") or "minimax_music3_q4_0",
            "missing_files": inc.get("missing_files") or [],
            "reason": inc.get("reason") or "Eksik audio.cpp bileşenleri var.",
        })
    try:
        from core import model_hub as hub_mod
        if core_paths.MODELS_DIR.is_dir():
            for fp in sorted(core_paths.MODELS_DIR.glob("*.gguf")):
                arch = hub_mod.read_gguf_architecture(fp)
                if arch and arch != "audiocpp" and any(tok in arch for tok in ("music", "audio")):
                    external_audio.append({
                        "id": fp.stem,
                        "label": fp.name,
                        "arch": arch,
                        "size_gb": round(fp.stat().st_size / (1024.0 ** 3), 2),
                        "supported": False,
                        "complete": False,
                        "reason": f"'{arch}' motoru gerektirir (ACE-Step / audio.cpp uyumlu değil).",
                    })
    except Exception:
        pass

    return {
        "dit_models": dit_models,
        "lm_models": lm_models,
        "audiocpp": audiocpp_info,
        "audiocpp_models": audiocpp_info.get("models") or [],
        "external_audio": external_audio,
    }


def normalize_music_model(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    if val.startswith("audiocpp:"):
        from core import audiocpp_engine as ac_eng
        return ac_eng.normalize_audiocpp_id(val)
    # Allow only clean directory names inside CHECKPOINTS_DIR (no path traversal)
    return Path(val).name if val == Path(val).name else ""


def available_music_summary(*, check_health: bool = False) -> dict[str, Any]:
    venv_ok = VENV_PYTHON.is_file()
    scanned = list_music_models()
    dit_models = scanned["dit_models"]
    lm_models = scanned["lm_models"]
    ac_info = scanned["audiocpp"]
    ac_models = scanned["audiocpp_models"]
    ac_ready = bool((ac_info.get("runtime") or {}).get("installed") and ac_models)
    ckpt_ok = bool(dit_models) and (CHECKPOINTS_DIR / "vae").is_dir()
    acestep_ready = bool(venv_ok and ckpt_ok)
    api_up = False
    if check_health and acestep_ready:
        try:
            with httpx.Client(timeout=1.0) as hc:
                r = hc.get(f"{ACESTEP_URL}/health")
                api_up = r.status_code == 200
        except Exception:
            api_up = False
    return {
        "venv_exists": venv_ok,
        "checkpoints_exist": ckpt_ok,
        "checkpoints_dir": str(CHECKPOINTS_DIR),
        "api_running": api_up,
        "acestep_ready": acestep_ready,
        "audiocpp_ready": ac_ready,
        "ready": bool(acestep_ready or ac_ready),
        "genres": list(MUSIC_GENRES.keys()),
        "durations": MUSIC_DURATIONS,
        "dit_models": dit_models,
        "lm_models": lm_models,
        "audiocpp": ac_info,
        "audiocpp_models": ac_models,
        "models": [*dit_models, *ac_models],
        "external_audio": scanned["external_audio"],
    }


def _read_pid() -> int | None:
    try:
        pid = int(ACESTEP_PID_FILE.read_text().strip())
        return pid if core_paths.is_pid_running(pid) else None
    except Exception:
        return None


def is_server_up() -> bool:
    try:
        with httpx.Client(timeout=2.0) as hc:
            return hc.get(f"{ACESTEP_URL}/health").status_code == 200
    except Exception:
        return False


def _resolve_effective_server_models(
    info: dict[str, Any],
    config_path: str | None,
    lm_model_path: str | None,
) -> tuple[str, str]:
    dit_ids = [str(m["id"]) for m in (info.get("dit_models") or []) if m.get("id")]
    lm_ids = [str(m["id"]) for m in (info.get("lm_models") or []) if m.get("id")]
    req_dit = normalize_music_model(config_path)
    req_lm = normalize_music_model(lm_model_path)
    eff_dit = req_dit if req_dit else ("acestep-v15-turbo" if "acestep-v15-turbo" in dit_ids else (dit_ids[0] if dit_ids else ""))
    eff_lm = req_lm if req_lm else ("acestep-5Hz-lm-0.6B" if "acestep-5Hz-lm-0.6B" in lm_ids else (lm_ids[0] if lm_ids else ""))
    return eff_dit, eff_lm


def _read_active_server_models() -> tuple[str, str] | None:
    try:
        data = json.loads(ACESTEP_STATE_FILE.read_text(encoding="utf-8"))
        return str(data.get("dit") or ""), str(data.get("lm") or "")
    except Exception:
        return None


def _write_active_server_models(dit: str, lm: str) -> None:
    try:
        ACESTEP_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ACESTEP_STATE_FILE.write_text(json.dumps({"dit": dit, "lm": lm}), encoding="utf-8")
    except Exception:
        pass


def ensure_server(
    status_cb: Callable[[str], None] | None = None,
    wait_timeout: float = 180.0,
    *,
    config_path: str | None = None,
    lm_model_path: str | None = None,
) -> bool:
    """Ensure ACE-Step API server is running; restart managed instance when DiT/LM selection changes."""
    with SERVER_LOCK:
        _cancel_idle_stop_timer()
        dit_models, lm_models = _list_acestep_models()
        info = {
            "dit_models": dit_models,
            "lm_models": lm_models,
            "ready": bool(VENV_PYTHON.is_file() and dit_models and (CHECKPOINTS_DIR / "vae").is_dir()),
        }
        eff_dit, eff_lm = _resolve_effective_server_models(info, config_path, lm_model_path)
        pid = _read_pid()
        if is_server_up():
            active = _read_active_server_models()
            needs_restart = bool(
                (config_path or lm_model_path)
                and active is not None
                and active != (eff_dit, eff_lm)
            )
            if not needs_restart:
                return True
            if not pid:
                if status_cb:
                    status_cb(
                        f"Harici ACE-Step sunucusu zaten çalışıyor ({active[0] or 'varsayılan'} / {active[1] or 'varsayılan'}); "
                        "model değişimi için mevcut ACE-Step sunucusunu kapatın."
                    )
                return True
            if status_cb:
                status_cb(f"ACE-Step modeli değiştiriliyor ({eff_dit or 'oto'} / {eff_lm or 'oto'})...")
            try:
                os.kill(pid, 9)
            except Exception:
                pass
            time.sleep(0.8)
            pid = None
        if pid:
            try:
                os.kill(pid, 9)
            except Exception:
                pass
        if not info["ready"]:
            if status_cb:
                status_cb("ACE-Step kurulumu eksik (venv/checkpoints bulunamadı).")
            return False
        if status_cb:
            status_cb(f"ACE-Step API sunucusu başlatılıyor ({eff_dit or 'oto'} / {eff_lm or 'oto'}, ilk açılış ~30 sn)...")
        ACESTEP_PID_FILE.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        if eff_dit:
            env["ACESTEP_CONFIG_PATH"] = eff_dit
        if eff_lm:
            env["ACESTEP_LM_MODEL_PATH"] = eff_lm
        core_paths.LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with open(core_paths.LOGS_DIR / "acestep_api.log", "ab") as log_file:
            proc = subprocess.Popen(
                [str(VENV_PYTHON), "-m", "acestep.api_server", "--host", "127.0.0.1", "--port", str(_api_port()), "--no-init"],
                cwd=str(ACESTEP_DIR),
                env=env,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                start_new_session=(os.name != "nt"),
            )
        ACESTEP_PID_FILE.write_text(str(proc.pid))
        _write_active_server_models(eff_dit, eff_lm)
        deadline = time.monotonic() + wait_timeout
        while time.monotonic() < deadline:
            if is_server_up():
                if status_cb:
                    status_cb("ACE-Step API hazır.")
                return True
            if proc.poll() is not None:
                break
            time.sleep(1.5)
        return False


def _api_port() -> int:
    try:
        return int(os.environ.get("ACESTEP_API_PORT", "8001"))
    except ValueError:
        return 8001


def build_music_prompt(genre: str, custom_prompt: str | None, vocal_mode: str, extra_style: str | None = None) -> tuple[str, int, str]:
    """Compose final caption + bpm + key_scale. Returns (prompt, bpm, key)."""
    genre_key = normalize_genre(genre) if genre and genre != "custom" else None
    preset = MUSIC_GENRES.get(genre_key or "")
    parts: list[str] = []
    custom = str(custom_prompt or "").strip()
    extra = str(extra_style or "").strip()
    if custom:
        parts.append(custom)
    if preset and vocal_mode != "instrumental" and (not custom or preset["caption"].split(",")[0].lower() not in custom.lower()):
        parts.append(preset["caption"])
    if extra and extra.lower() not in " ".join(parts).lower():
        parts.append(extra)
    if vocal_mode == "instrumental" and "no vocals" not in " ".join(parts).lower():
        parts.append("instrumental, no vocals")
    prompt = ", ".join(dict.fromkeys(p for p in parts if p)) or preset["caption"] if preset else custom or "high quality music production"
    bpm = int(preset["bpm"]) if preset else 100
    key = str(preset["key_scale"]) if preset else ""
    return prompt, bpm, key


def _poll_result(
    task_id: str,
    deadline: float,
    is_cancelled: Callable[[], bool] | None,
    status_cb: Callable[[str], None] | None,
) -> dict[str, Any]:
    last_stage = ""
    with httpx.Client(timeout=15.0) as hc:
        while time.monotonic() < deadline:
            if is_cancelled and is_cancelled():
                raise RuntimeError("Müzik üretimi kullanıcı tarafından durduruldu.")
            r = hc.post(f"{ACESTEP_URL}/query_result", json={"task_id_list": json.dumps([task_id])})
            r.raise_for_status()
            data = (r.json().get("data") or [{}])[0]
            status = int(data.get("status", 0))
            progress_text = str(data.get("progress_text") or "")
            if status == 1:
                items = json.loads(data.get("result") or "[]")
                if not items:
                    raise RuntimeError("ACE-Step sonuç üretmedi.")
                return items[0]
            if status == 2:
                raise RuntimeError(f"Üretim hatası: {progress_text[-300:]}")
            stage = ""
            try:
                inner = json.loads((data.get("result") or "[]"))
                if inner and isinstance(inner, list):
                    stage = str(inner[0].get("stage") or "")
            except Exception:
                pass
            label = {"lm": "Şarkı sözü/stil hazırlanıyor (LM)...", "dit": f"Diffusion örnekleme... {progress_text[-60:]}", "succeeded": "Mastering..."}.get(stage, "")
            if label and label != last_stage and status_cb:
                last_stage = label
                status_cb(label)
            for _ in range(12):
                if is_cancelled and is_cancelled():
                    raise RuntimeError("Müzik üretimi kullanıcı tarafından durduruldu.")
                time.sleep(0.25)
    raise RuntimeError("ACE-Step üretimi zaman aşımına uğradı (600 sn).")


def generate_local_music(
    *,
    prompt: str,
    lyrics: str | None = None,
    duration_seconds: float = 90.0,
    bpm: int | None = None,
    key_scale: str | None = None,
    time_signature: str = "4",
    vocal_language: str = "auto",
    steps: int = 8,
    seed: int = -1,
    audio_format: str = "mp3",
    dit_model: str | None = None,
    lm_model_path: str | None = None,
    output_dest: Path | None = None,
    unload_llm_fn: Callable[[], Any] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    status_cb: Callable[[str], None] | None = None,
    preview_cb: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Path, bytes]:
    """Generate music via ACE-Step API or audio.cpp GGUF CLI depending on the selected model."""
    clean_dit = normalize_music_model(dit_model)
    clean_lm = normalize_music_model(lm_model_path)

    # Route explicitly selected audio.cpp model (or fallback if ACE-Step isn't installed)
    if clean_dit.startswith("audiocpp:"):
        from core import audiocpp_engine as ac_eng
        ac_steps = steps if int(steps or 0) >= 16 else 30
        return ac_eng.generate_audiocpp_music(
            model_id=clean_dit,
            prompt=prompt,
            lyrics=lyrics,
            duration_seconds=duration_seconds,
            steps=ac_steps,
            seed=seed,
            audio_format=audio_format,
            output_dest=output_dest,
            unload_llm_fn=unload_llm_fn,
            is_cancelled=is_cancelled,
            status_cb=status_cb,
            preview_cb=preview_cb,
        )
    if not clean_dit and not (VENV_PYTHON.is_file() and (CHECKPOINTS_DIR / "vae").is_dir()):
        from core import audiocpp_engine as ac_eng
        ac_info = ac_eng.discover_audiocpp_models()
        if (ac_info.get("runtime") or {}).get("installed") and ac_info.get("models"):
            return ac_eng.generate_audiocpp_music(
                model_id=str(ac_info["models"][0]["id"]),
                prompt=prompt,
                lyrics=lyrics,
                duration_seconds=duration_seconds,
                steps=(steps if int(steps or 0) >= 16 else 30),
                seed=seed,
                audio_format=audio_format,
                output_dest=output_dest,
                unload_llm_fn=unload_llm_fn,
                is_cancelled=is_cancelled,
                status_cb=status_cb,
                preview_cb=preview_cb,
            )

    if not ensure_server(status_cb=status_cb, config_path=clean_dit, lm_model_path=clean_lm):
        raise RuntimeError("ACE-Step API sunucusu başlatılamadı.")

    vocal_lang = str(vocal_language or "auto").strip().lower()
    if vocal_lang in ("", "none"):
        vocal_lang = "auto"
    payload: dict[str, Any] = {
        "prompt": prompt,
        "audio_format": audio_format if audio_format in ("mp3", "flac", "wav", "opus", "aac") else "mp3",
        "audio_duration": min(600.0, max(10.0, float(duration_seconds))),
        "time_signature": str(time_signature),
        "inference_steps": int(min(32, max(4, steps))),
        "batch_size": 1,
        "thinking": False,
    }
    if clean_dit:
        payload["model"] = clean_dit
    if clean_lm:
        payload["lm_model_path"] = clean_lm
    if lyrics and lyrics.strip():
        payload["lyrics"] = lyrics.strip()
    if vocal_lang == "instrumental":
        payload["vocal_language"] = "instrumental"
    elif vocal_lang in ("tr", "en"):
        payload["vocal_language"] = vocal_lang
    if bpm:
        payload["bpm"] = int(min(300, max(30, bpm)))
    if key_scale:
        payload["key_scale"] = str(key_scale)
    if seed and seed > 0:
        payload["seed"] = int(seed)
        payload["use_random_seed"] = False

    client_id = uuid.uuid4().hex[:8]
    dur_txt = f"{payload['audio_duration']:.0f}sn"
    if status_cb:
        status_cb(f"Müzik üretiliyor ({dur_txt}, {vocal_lang})...")
    if preview_cb:
        preview_cb({"stage": "Görev kuyruğa alınıyor...", "percent": 2, "done": False})

    deadline = time.monotonic() + 600.0
    with httpx.Client(timeout=30.0) as hc:
        r = hc.post(f"{ACESTEP_URL}/release_task", json=payload)
        r.raise_for_status()
        body = r.json()
        task_id = (body.get("data") or {}).get("task_id")
        if not task_id:
            raise RuntimeError(f"ACE-Step görev oluşturulamadı: {json.dumps(body)[:300]}")

    item = _poll_result(task_id, deadline, is_cancelled, status_cb)
    file_url = str(item.get("file") or "")
    if not file_url:
        raise RuntimeError("ACE-Step ses dosyası URL'i boş döndü.")
    audio_url = file_url if file_url.startswith("http") else f"{ACESTEP_URL}{file_url}"

    if preview_cb:
        preview_cb({"stage": "Ses indiriliyor ve kaydediliyor...", "percent": 96, "done": False})
    with httpx.Client(timeout=60.0) as hc:
        ar = hc.get(audio_url)
        ar.raise_for_status()
        raw = ar.content

    if output_dest is None:
        MUSIC_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        ext = payload["audio_format"]
        stamp = time.strftime("%Y%m%d_%H%M%S")
        output_dest = MUSIC_OUTPUT_DIR / f"music_{stamp}_{client_id[:4]}.{ext}"
    output_dest.parent.mkdir(parents=True, exist_ok=True)
    output_dest.write_bytes(raw)

    metas = item.get("metas") or {}
    if status_cb:
        status_cb(f"Müzik hazır ({len(raw)//1024} KB) -> {output_dest.name}")
    if preview_cb:
        preview_cb({"stage": "Tamamlandı", "percent": 100, "done": True, "path": str(output_dest)})
    _schedule_idle_stop()
    return output_dest, raw


def audio_meta(path: Path) -> dict[str, Any]:
    return {"path": str(path), "size_kb": round(path.stat().st_size / 1024)}