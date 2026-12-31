"""Multi-engine Speech-to-Text (STT) layer: 0-VRAM local faster-whisper INT8 + optional OpenAI/Groq Whisper."""

from __future__ import annotations

import ctypes
import glob
import io
import json
import os
import site
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from core import paths as core_paths, secret_store as ss

VOICE_CONFIG_FILE = core_paths.CONFIG_DIR / "voice.json"

DEFAULT_VOICE_CONFIG: dict[str, Any] = {
    "stt_engine": "local_pro",        # local_pro | local_large | local_hybrid | local_small | local_base | local_turbo | openai | groq
    "stt_device": "cpu",              # cpu (0 VRAM default) | auto | cuda
    "tts_engine": "edge",             # edge | openai | offline
    "tts_voice": "tr-TR-AhmetNeural",
    "tts_rate": "+6%",
    "language": "tr",                 # tr | en | auto
    "voice_model": "",                # optional dedicated fast model for voice/Skydive (empty = active chat model)
    "auto_send_dictation": False,
    "barge_in_enabled": True,
    "silence_ms": 380,
    "openai_realtime": False,
}

LOCAL_MODEL_MAP: dict[str, str] = {
    "local_base": "base",
    "local_small": "small",
    "local_large": "large-v3",
    "local_turbo": "large-v3-turbo",
}

TURKISH_DOMAIN_PROMPT = (
    "Türkçe sesli komut ve teknik sohbet. "
    "Yaz, şimdi buraya bir tane buton ekle. Yapay zekayı kullanarak hızlı bir analiz yap. "
    "LocalAI Studio, Skydive, Python, JavaScript, API, GitHub, dosya, klasör."
)


def _has_cached_ct2_model(repo_short: str) -> bool:
    cache_root = Path.home() / ".cache" / "huggingface" / "hub" / f"models--Systran--faster-whisper-{repo_short}"
    return cache_root.is_dir() and any(cache_root.rglob("model.bin"))


def _normalize_audio_f32(audio_np: np.ndarray) -> np.ndarray:
    """Remove DC offset and gently boost quiet microphone speech without amplifying pure silence."""
    if audio_np.size == 0:
        return audio_np
    arr = np.asarray(audio_np, dtype=np.float32)
    arr = arr - float(np.mean(arr))
    rms = float(np.sqrt(np.mean(arr * arr)))
    peak = float(np.max(np.abs(arr)))
    # Only normalize real speech-level signals (skip room noise floor)
    if rms > 0.004 and peak > 0.015:
        gain = min(10.0, 0.14 / rms)
        if peak * gain > 0.96:
            gain = 0.96 / peak
        if gain > 1.05 or peak > 0.98:
            arr = arr * gain
    return np.ascontiguousarray(np.clip(arr, -0.98, 0.98), dtype=np.float32)


_NVIDIA_DLL_HANDLES: list[Any] = []
_NVIDIA_DLLS_REGISTERED = False
_VRAM_CACHE: tuple[float, int, str] = (0.0, 0, "")


def _register_nvidia_dll_dirs() -> list[str]:
    """Register optional pip-installed nvidia/*/bin DLL directories on Windows (safe no-op on non-NVIDIA PCs)."""
    global _NVIDIA_DLLS_REGISTERED
    added: list[str] = []
    if os.name != "nt":
        return added
    if _NVIDIA_DLLS_REGISTERED:
        return added
    _NVIDIA_DLLS_REGISTERED = True
    try:
        roots: list[str] = []
        with np.errstate(all="ignore"):
            pass
        roots.extend(site.getsitepackages())
        try:
            us = site.getusersitepackages()
            if us:
                roots.append(us)
        except Exception:
            pass
        for root in dict.fromkeys(roots):
            for bin_dir in glob.glob(os.path.join(root, "nvidia", "*", "bin")):
                if os.path.isdir(bin_dir):
                    added.append(bin_dir)
                    if hasattr(os, "add_dll_directory"):
                        try:
                            _NVIDIA_DLL_HANDLES.append(os.add_dll_directory(bin_dir))
                        except OSError:
                            pass
                    cur_path = os.environ.get("PATH", "")
                    if bin_dir.lower() not in cur_path.lower():
                        os.environ["PATH"] = f"{bin_dir};{cur_path}"
    except Exception:
        pass
    return added


def get_gpu_vram_info(*, max_age_sec: float = 4.0) -> tuple[int, str]:
    """Return (free_vram_mb, gpu_name) safely; returns (0, '') on non-NVIDIA or CPU-only PCs."""
    global _VRAM_CACHE
    now = time.monotonic()
    if (now - _VRAM_CACHE[0]) < max_age_sec:
        return _VRAM_CACHE[1], _VRAM_CACHE[2]
    free_mb, gname = 0, ""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free,name", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).decode("utf-8", errors="ignore").strip().splitlines()
        if out:
            parts = [p.strip() for p in out[0].split(",", 1)]
            free_mb = int(float(parts[0]))
            gname = parts[1] if len(parts) > 1 else "NVIDIA GPU"
    except Exception:
        free_mb, gname = 0, ""
    _VRAM_CACHE = (now, free_mb, gname)
    return free_mb, gname


# Safe minimum free VRAM (MiB) needed per Whisper model on CUDA int8_float16
_MODEL_VRAM_REQ_MB: dict[str, int] = {
    "base": 420,
    "small": 800,
    "large-v3-turbo": 1500,
    "large-v3": 2100,
}


def is_cuda_whisper_ready() -> bool:
    """True only when ctranslate2 detects a CUDA GPU AND cublas64_12.dll is loadable."""
    try:
        _register_nvidia_dll_dirs()
        import ctranslate2
        if ctranslate2.get_cuda_device_count() <= 0:
            return False
        if os.name == "nt":
            ctypes.WinDLL("cublas64_12.dll")
        return True
    except Exception:
        return False


def load_voice_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_VOICE_CONFIG)
    if VOICE_CONFIG_FILE.is_file():
        try:
            raw = json.loads(VOICE_CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    return cfg


def save_voice_config(patch: dict[str, Any]) -> dict[str, Any]:
    cur = load_voice_config()
    allowed_stt = {"local_pro", "local_large", "local_hybrid", "local_base", "local_small", "local_turbo", "openai", "groq"}
    allowed_dev = {"auto", "cpu", "cuda"}
    allowed_tts = {"edge", "openai", "offline"}
    if "stt_engine" in patch and str(patch["stt_engine"]) in allowed_stt:
        cur["stt_engine"] = str(patch["stt_engine"])
    if "stt_device" in patch and str(patch["stt_device"]) in allowed_dev:
        cur["stt_device"] = str(patch["stt_device"])
    if "tts_engine" in patch and str(patch["tts_engine"]) in allowed_tts:
        cur["tts_engine"] = str(patch["tts_engine"])
    if "tts_voice" in patch and str(patch["tts_voice"] or "").strip():
        cur["tts_voice"] = str(patch["tts_voice"]).strip()[:64]
    if "tts_rate" in patch and str(patch["tts_rate"] or "").strip():
        cur["tts_rate"] = str(patch["tts_rate"]).strip()[:12]
    if "language" in patch and str(patch["language"]) in ("tr", "en", "auto"):
        cur["language"] = str(patch["language"])
    if "voice_model" in patch:
        cur["voice_model"] = str(patch["voice_model"] or "").strip()[:120]
    if "auto_send_dictation" in patch:
        cur["auto_send_dictation"] = bool(patch["auto_send_dictation"])
    if "barge_in_enabled" in patch:
        cur["barge_in_enabled"] = bool(patch["barge_in_enabled"])
    if "silence_ms" in patch:
        cur["silence_ms"] = max(220, min(1800, int(patch["silence_ms"] or 300)))
    if "openai_realtime" in patch:
        cur["openai_realtime"] = bool(patch["openai_realtime"])
    core_paths.atomic_write_json(VOICE_CONFIG_FILE, cur)
    return cur


_HALLUCINATION_SUBSTRINGS = (
    "youtube",
    "altyazı",
    "altyazi",
    "abone ol",
    "izlediğiniz için teşekkür",
    "beğenmeyi unutmayın",
    "fanpro",
    "thanks for watching",
    "subtitles by",
    "yavva",
    "m.k.",
)


def _is_likely_hallucination(text: str, *, fast_preview: bool) -> bool:
    low = (text or "").strip().lower()
    if not low:
        return True
    if fast_preview and len(low) <= 22:
        return any(h in low for h in _HALLUCINATION_SUBSTRINGS)
    if any(h in low for h in ("altyazı", "altyazi", "abone ol", "izlediğiniz için teşekkür", "subtitles by", "thanks for watching", "m.k.")):
        return True
    if low.rstrip(".!?,") in ("yavva", "hmm", "uh", "um", "ee", "ıı"):
        return True
    return False


class VoiceSTTEngine:
    """Lazy-loaded, thread-safe, 0-VRAM STT engine supporting faster-whisper and OpenAI/Groq Whisper."""

    def __init__(self, store: ss.SecretStore | None = None) -> None:
        self.store = store or ss.DEFAULT_STORE
        self._lock = threading.Lock()
        self._models: dict[str, Any] = {}
        self._model_devices: dict[str, str] = {}
        self._loading: str = ""
        self._last_error: str = ""

    def _get_api_key(self, provider: str) -> str:
        val = self.store.get_secret(f"provider:{provider}:api_key") or ""
        if val:
            return val
        env_name = "GROQ_API_KEY" if provider == "groq" else "OPENAI_API_KEY"
        return os.environ.get(env_name, "").strip()

    def status(self) -> dict[str, Any]:
        cfg = load_voice_config()
        try:
            import faster_whisper  # noqa: F401
            fw_ok = True
        except Exception:
            fw_ok = False
        has_openai = bool(self._get_api_key("openai"))
        has_groq = bool(self._get_api_key("groq"))
        cuda_ok = is_cuda_whisper_ready()
        free_mb, gpu_name = get_gpu_vram_info() if cuda_ok else (0, "")
        return {
            "config": cfg,
            "faster_whisper_installed": fw_ok,
            "cuda_ready": cuda_ok,
            "gpu_name": gpu_name,
            "free_vram_mb": free_mb,
            "groq_connected": has_groq,
            "openai_connected": has_openai,
            "loaded_models": list(self._models.keys()),
            "model_devices": dict(self._model_devices),
            "loading_model": self._loading,
            "last_error": self._last_error,
            "available_engines": [
                {"id": "local_pro", "label": "Pro Small+Large-v3 (En Doğru Türkçe · Oto GPU/CPU)", "ready": fw_ok, "is_local": True},
                {"id": "local_large", "label": "Yerel Large-v3 (Stüdyo Doğruluk · Oto GPU/CPU)", "ready": fw_ok, "is_local": True},
                {"id": "local_hybrid", "label": "Hibrit Base+Small (Daha Hızlı · Oto GPU/CPU)", "ready": fw_ok, "is_local": True},
                {"id": "local_small", "label": "Yerel Small (Dengeli · Oto GPU/CPU)", "ready": fw_ok, "is_local": True},
                {"id": "local_base", "label": "Yerel Base (En Hızlı, Düşük Doğruluk)", "ready": fw_ok, "is_local": True},
                {"id": "local_turbo", "label": "Yerel Turbo (800 MB · Oto GPU/CPU)", "ready": fw_ok, "is_local": True},
                {"id": "groq", "label": "Groq Whisper Large v3 Turbo (Ücretsiz API · Tüm PC'ler)", "ready": has_groq, "is_local": False},
                {"id": "openai", "label": "OpenAI Whisper API", "ready": has_openai, "is_local": False},
            ],
        }

    def _resolve_device_compute(self, model_name: str = "small") -> tuple[str, str]:
        cfg = load_voice_config()
        pref = str(cfg.get("stt_device") or "auto")
        if pref == "cpu":
            return "cpu", "int8"
        if pref in ("auto", "cuda") and is_cuda_whisper_ready():
            free_mb, _ = get_gpu_vram_info()
            req_mb = _MODEL_VRAM_REQ_MB.get(model_name, 1000)
            if pref == "cuda" or free_mb >= req_mb:
                return "cuda", "int8_float16"
        return "cpu", "int8"

    def _get_local_model(self, engine_id: str) -> Any:
        if engine_id == "local_pro":
            engine_id = "local_large" if _has_cached_ct2_model("large-v3") else "local_small"
        elif engine_id == "local_hybrid":
            engine_id = "local_small"
        model_name = LOCAL_MODEL_MAP.get(engine_id, "small")
        with self._lock:
            if model_name in self._models:
                return self._models[model_name]
            self._loading = model_name
            self._last_error = ""
        try:
            _register_nvidia_dll_dirs()
            from faster_whisper import WhisperModel
            device, compute = self._resolve_device_compute(model_name)
            cpu_n = max(2, min(12, (os.cpu_count() or 4) // 2))
            try:
                model = WhisperModel(model_name, device=device, compute_type=compute, cpu_threads=cpu_n)
            except Exception as cuda_exc:
                # Universal safety net: any CUDA/OOM/cuDNN error gracefully falls back to CPU INT8
                if device == "cuda":
                    self._last_error = f"CUDA atlandı ({cuda_exc}); CPU kullanılıyor."
                    device, compute = "cpu", "int8"
                    model = WhisperModel(model_name, device=device, compute_type=compute, cpu_threads=cpu_n)
                else:
                    raise
            with self._lock:
                self._models[model_name] = model
                self._model_devices[model_name] = device
                self._loading = ""
            return model
        except Exception as exc:
            with self._lock:
                self._loading = ""
                self._last_error = str(exc)
            raise

    def unload_models(self, *, cuda_only: bool = False) -> list[str]:
        """Release cached Whisper models (and CUDA VRAM) cleanly."""
        removed: list[str] = []
        with self._lock:
            keys = list(self._models.keys())
            for k in keys:
                if cuda_only and self._model_devices.get(k) != "cuda":
                    continue
                self._models.pop(k, None)
                self._model_devices.pop(k, None)
                removed.append(k)
        if removed:
            import gc
            gc.collect()
        return removed

    def preload_async(self, engine_id: str | None = None) -> None:
        cfg = load_voice_config()
        eid = engine_id or cfg["stt_engine"]
        if eid == "local_pro":
            targets = ["local_small", "local_large"] if _has_cached_ct2_model("large-v3") else ["local_small"]
        elif eid == "local_hybrid":
            targets = ["local_base", "local_small"]
        elif eid in LOCAL_MODEL_MAP:
            targets = [eid]
        else:
            targets = []
        if not targets:
            return

        def _bg() -> None:
            for tid in targets:
                mname = LOCAL_MODEL_MAP.get(tid, "small")
                if mname in self._models:
                    continue
                try:
                    self._get_local_model(tid)
                except Exception:
                    pass

        threading.Thread(target=_bg, daemon=True, name="voice-stt-preload").start()

    def _transcribe_cloud(self, raw_bytes: bytes, filename: str, engine: str, lang: str | None) -> str:
        if engine == "groq":
            api_key = self._get_api_key("groq")
            if not api_key:
                raise RuntimeError("Groq API anahtarı bağlı değil; Sağlayıcılar menüsünden ekleyin.")
            url = "https://api.groq.com/openai/v1/audio/transcriptions"
            model = "whisper-large-v3-turbo"
        else:
            api_key = self._get_api_key("openai")
            if not api_key:
                raise RuntimeError("OpenAI API anahtarı bağlı değil; Sağlayıcılar menüsünden ekleyin.")
            url = "https://api.openai.com/v1/audio/transcriptions"
            model = "gpt-4o-mini-transcribe"
        ext = Path(filename or "audio.wav").suffix.lower()
        mime_map = {
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".webm": "audio/webm",
            ".ogg": "audio/ogg",
            ".m4a": "audio/m4a",
            ".flac": "audio/flac",
        }
        mime = mime_map.get(ext, "application/octet-stream")
        data: dict[str, str] = {"model": model, "temperature": "0"}
        if lang and lang != "auto":
            data["language"] = lang
        if lang == "tr":
            data["prompt"] = TURKISH_DOMAIN_PROMPT
        with httpx.Client(timeout=20.0) as hc:
            r = hc.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                data=data,
                files={"file": (filename or "audio.wav", raw_bytes, mime)},
            )
            r.raise_for_status()
            return str((r.json() or {}).get("text") or "").strip()

    def _decode_audio_to_f32_16k(self, raw_bytes: bytes, filename: str = "audio.webm") -> np.ndarray:
        """Decode WAV/WebM/OGG/MP3 bytes into 16 kHz mono float32 numpy array compatible with PyAV 11..19+."""
        ext = Path(filename or "audio.webm").suffix.lower()
        # Ultra-fast zero-disk WAV path (used by real-time /ws/voice VAD utterances)
        if ext == ".wav" or raw_bytes[:4] == b"RIFF":
            try:
                with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                    sr = wf.getframerate()
                    ch = wf.getnchannels()
                    sw = wf.getsampwidth()
                    frames = wf.readframes(wf.getnframes())
                if sw == 2 and frames:
                    arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                    if ch > 1:
                        arr = arr.reshape(-1, ch).mean(axis=1)
                    if sr == 16000:
                        return np.ascontiguousarray(arr, dtype=np.float32)
            except Exception:
                pass

        # Universal PyAV path without removed metadata_errors kwarg (PyAV 19+ safe)
        import av

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        chunks: list[np.ndarray] = []
        with av.open(io.BytesIO(raw_bytes), mode="r") as container:
            if not container.streams.audio:
                return np.zeros((0,), dtype=np.float32)
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    data = rf.to_ndarray()
                    if data.ndim > 1:
                        data = data[0]
                    chunks.append(np.asarray(data, dtype=np.float32))
            for rf in resampler.resample(None):
                data = rf.to_ndarray()
                if data.ndim > 1:
                    data = data[0]
                chunks.append(np.asarray(data, dtype=np.float32))
        if not chunks:
            return np.zeros((0,), dtype=np.float32)
        return np.ascontiguousarray(np.concatenate(chunks), dtype=np.float32)

    def transcribe_pcm_f32(
        self,
        audio_np: np.ndarray,
        *,
        language: str | None = None,
        engine: str | None = None,
        fast_preview: bool = False,
        prompt_hint: str | None = None,
        vad_filter: bool = True,
    ) -> dict[str, Any]:
        """Ultra-fast direct transcription of 16 kHz mono float32 numpy samples (zero disk / PyAV overhead)."""
        cfg = load_voice_config()
        eff_engine = engine or cfg["stt_engine"]
        eff_lang = language if language is not None else cfg["language"]
        lang_arg = None if (not eff_lang or eff_lang == "auto") else eff_lang
        t0 = time.perf_counter()
        if audio_np.size < 1600:
            return {"ok": True, "text": "", "lang": lang_arg or "", "duration_ms": 0, "engine": eff_engine}
        if eff_engine == "local_pro":
            if fast_preview:
                eff_engine = "local_small"
            else:
                eff_engine = "local_large" if _has_cached_ct2_model("large-v3") else "local_small"
        elif eff_engine == "local_hybrid":
            eff_engine = "local_base" if fast_preview else "local_small"
        elif eff_engine not in LOCAL_MODEL_MAP:
            eff_engine = "local_small"
        model = self._get_local_model(eff_engine)
        audio_norm = _normalize_audio_f32(audio_np)
        if prompt_hint is None and lang_arg == "tr":
            prompt_hint = TURKISH_DOMAIN_PROMPT
        segments, info = model.transcribe(
            audio_norm,
            language=lang_arg,
            beam_size=1 if fast_preview else 5,
            best_of=1 if fast_preview else 3,
            temperature=0.0 if fast_preview else [0.0, 0.2],
            no_speech_threshold=0.55,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.2,
            vad_filter=vad_filter,
            vad_parameters={"min_silence_duration_ms": 380, "speech_pad_ms": 220} if vad_filter else None,
            condition_on_previous_text=False,
            without_timestamps=fast_preview,
            initial_prompt=(prompt_hint or None),
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
        if _is_likely_hallucination(text, fast_preview=fast_preview):
            text = ""
        detected = str(getattr(info, "language", "") or lang_arg or "")
        return {
            "ok": True,
            "text": text,
            "lang": detected,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "engine": eff_engine,
        }

    def transcribe_bytes(
        self,
        raw_bytes: bytes,
        *,
        filename: str = "audio.webm",
        language: str | None = None,
        engine: str | None = None,
        fast_preview: bool = False,
    ) -> dict[str, Any]:
        if not raw_bytes or len(raw_bytes) < 256:
            return {"ok": True, "text": "", "lang": "", "duration_ms": 0, "engine": engine or load_voice_config()["stt_engine"]}

        cfg = load_voice_config()
        eff_engine = engine or cfg["stt_engine"]
        eff_lang = language if language is not None else cfg["language"]
        lang_arg = None if (not eff_lang or eff_lang == "auto") else eff_lang

        t0 = time.perf_counter()
        if eff_engine in ("openai", "groq"):
            try:
                text = self._transcribe_cloud(raw_bytes, filename, eff_engine, lang_arg)
                if _is_likely_hallucination(text, fast_preview=fast_preview):
                    text = ""
                return {
                    "ok": True,
                    "text": text,
                    "lang": lang_arg or "auto",
                    "duration_ms": int((time.perf_counter() - t0) * 1000),
                    "engine": eff_engine,
                }
            except Exception as cloud_exc:
                # Universal resilience: if Groq/OpenAI rate-limits or drops offline, seamlessly fall back to local Whisper
                self._last_error = f"{eff_engine} atlandı ({cloud_exc}); yerel Whisper kullanılıyor."
                eff_engine = "local_pro"

        model = self._get_local_model(eff_engine)
        audio_np = self._decode_audio_to_f32_16k(raw_bytes, filename=filename)
        if audio_np.size < 1600:
            return {
                "ok": True,
                "text": "",
                "lang": lang_arg or "",
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "engine": eff_engine,
            }
        segments, info = model.transcribe(
            audio_np,
            language=lang_arg,
            beam_size=1 if fast_preview else 3,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
            condition_on_previous_text=not fast_preview,
            initial_prompt="Türkçe ve İngilizce teknik sohbet. LocalAI Studio, Skydive, Python, API." if lang_arg == "tr" else None,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
        detected = str(getattr(info, "language", "") or lang_arg or "")
        return {
            "ok": True,
            "text": text,
            "lang": detected,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "engine": eff_engine,
        }
