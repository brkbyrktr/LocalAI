"""Low-latency streaming Text-to-Speech (TTS) engine with Markdown cleaning, edge-tts, OpenAI, and offline SAPI5 fallback."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, AsyncIterator, Callable

import httpx

from core import paths as core_paths, secret_store as ss
from core.voice_stt import load_voice_config

VOICE_CACHE_DIR = core_paths.CONFIG_DIR / "voice_cache"

MICRO_ACK_PHRASES: dict[str, str] = {
    "tamam": "Tamam.",
    "aciyorum": "Açıyorum.",
    "actim": "Açtım.",
    "durdurdum": "Durdurdum.",
    "hemen": "Hemen.",
    "ekran": "Ekrana bakıyorum.",
    "ariyorum": "Arıyorum.",
    "tikliyorum": "Tıklıyorum.",
    "yaziyorum": "Yazıyorum.",
}

CURATED_VOICES: list[dict[str, str]] = [
    {"id": "tr-TR-EmelNeural", "label": "Emel (Türkçe · Kadın, Doğal)", "engine": "edge", "lang": "tr"},
    {"id": "tr-TR-AhmetNeural", "label": "Ahmet (Türkçe · Erkek, Doğal)", "engine": "edge", "lang": "tr"},
    {"id": "en-US-AriaNeural", "label": "Aria (English · Female)", "engine": "edge", "lang": "en"},
    {"id": "en-US-AndrewMultilingualNeural", "label": "Andrew (Çok Dilli · Erkek)", "engine": "edge", "lang": "auto"},
    {"id": "en-US-AvaMultilingualNeural", "label": "Ava (Çok Dilli · Kadın)", "engine": "edge", "lang": "auto"},
    {"id": "coral", "label": "Coral (OpenAI TTS)", "engine": "openai", "lang": "auto"},
    {"id": "alloy", "label": "Alloy (OpenAI TTS)", "engine": "openai", "lang": "auto"},
    {"id": "verse", "label": "Verse (OpenAI TTS)", "engine": "openai", "lang": "auto"},
    {"id": "sage", "label": "Sage (OpenAI TTS)", "engine": "openai", "lang": "auto"},
    {"id": "offline", "label": "Windows Yerel Ses (Çevrimdışı)", "engine": "offline", "lang": "auto"},
]

_CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")
_HEADING_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s*")
_BULLET_RE = re.compile(r"(?m)^\s*[-*•]\s+")
_NUM_RE = re.compile(r"(?m)^\s*\d+\.\s+")
_STYLE_RE = re.compile(r"[*_~]+")
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


def markdown_to_speech(text: str) -> str:
    """Convert Markdown assistant output into crisp, natural spoken prose."""
    if not text:
        return ""
    s = _CODE_BLOCK_RE.sub(" Kodu ekrana yazdım. ", text)
    s = _MD_LINK_RE.sub(r"\1", s)
    s = _URL_RE.sub("", s)
    s = _INLINE_CODE_RE.sub(r"\1", s)
    s = _HEADING_RE.sub("", s)
    s = _BULLET_RE.sub("", s)
    s = _NUM_RE.sub("", s)
    s = _STYLE_RE.sub("", s)
    s = _EMOJI_RE.sub("", s)
    s = s.replace("> ", "").replace("|", " ")
    s = re.sub(r"\n{2,}", ". ", s)
    s = s.replace("\n", " ")
    s = _MULTI_SPACE_RE.sub(" ", s)
    s = re.sub(r"\s+([.,!?;:])", r"\1", s)
    s = re.sub(r"\.{2,}", ".", s)
    return s.strip()


class IncrementalSentenceSplitter:
    """Split streamed LLM text into low-latency speakable sentences as tokens arrive."""

    _HARD_END = re.compile(r"([.!?]+[\"'”’)]*|\n+)(?:\s+|$)")
    _SOFT_END = re.compile(r"([,;:])\s+")

    def __init__(self, *, soft_min_words: int = 4, max_chunk_chars: int = 200) -> None:
        self.soft_min_words = soft_min_words
        self.max_chunk_chars = max_chunk_chars
        self._buf = ""
        self._in_code = False

    def push(self, delta: str) -> list[str]:
        if not delta:
            return []
        out: list[str] = []
        self._buf += delta
        while "```" in self._buf:
            before, after = self._buf.split("```", 1)
            if not self._in_code:
                cleaned = markdown_to_speech(before)
                if cleaned:
                    out.append(cleaned)
                self._in_code = True
                self._buf = after
            else:
                out.append("Kodu ekrana yazdım.")
                self._in_code = False
                self._buf = after
        if self._in_code:
            return out

        while True:
            m = self._HARD_END.search(self._buf)
            if m and m.end() > 0:
                piece = self._buf[: m.end()].strip()
                self._buf = self._buf[m.end() :]
                spoken = markdown_to_speech(piece)
                if spoken and len(spoken) >= 2:
                    out.append(spoken)
                continue
            words = self._buf.split()
            if len(words) >= self.soft_min_words:
                sm = self._SOFT_END.search(self._buf)
                if sm and len(self._buf[: sm.end()].split()) >= self.soft_min_words:
                    piece = self._buf[: sm.end()].strip()
                    self._buf = self._buf[sm.end() :]
                    spoken = markdown_to_speech(piece)
                    if spoken:
                        out.append(spoken)
                    continue
            if len(self._buf) >= self.max_chunk_chars:
                cut = self._buf.rfind(" ", 0, self.max_chunk_chars)
                if cut > 20:
                    piece = self._buf[:cut].strip()
                    self._buf = self._buf[cut:].lstrip()
                    spoken = markdown_to_speech(piece)
                    if spoken:
                        out.append(spoken)
                    continue
            break
        return out

    def flush(self) -> list[str]:
        if self._in_code:
            self._in_code = False
            self._buf = ""
            return []
        rem = markdown_to_speech(self._buf)
        self._buf = ""
        return [rem] if rem else []


def _synthesize_windows_sapi5(text: str) -> bytes:
    """Offline fallback using Windows COM SAPI5 (fast in-process) or System.Speech fallback (zero window flash)."""
    if os.name != "nt":
        return b""
    tmp_wav = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp_wav = tf.name
        # Fast in-process COM path only when an actual Turkish voice is present (never let English Zira read Turkish!)
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            try:
                sp_voice = comtypes.client.CreateObject("SAPI.SpVoice")
                has_tr = False
                voices = sp_voice.GetVoices()
                for i in range(voices.Count):
                    v = voices.Item(i)
                    desc = str(v.GetDescription() or "").lower()
                    if "tolga" in desc or "turkish" in desc or "tr-tr" in desc or "türkçe" in desc:
                        sp_voice.Voice = v
                        has_tr = True
                        break
                if has_tr:
                    sp_stream = comtypes.client.CreateObject("SAPI.SpFileStream")
                    sp_stream.Open(tmp_wav, 3)  # SSFMCreateForWrite
                    sp_voice.AudioOutputStream = sp_stream
                    sp_voice.Speak(text)
                    sp_stream.Close()
                    if os.path.isfile(tmp_wav) and os.path.getsize(tmp_wav) > 100:
                        with open(tmp_wav, "rb") as fp:
                            return fp.read()
            finally:
                comtypes.CoUninitialize()
        except Exception:
            pass

        safe_txt = text.replace("'", "''")
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$tr = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'tr-*' } | Select-Object -First 1; "
            "if ($tr) { $s.SelectVoice($tr.VoiceInfo.Name) }; "
            f"$s.SetOutputToWaveFile('{tmp_wav.replace(chr(39), chr(39)*2)}'); "
            f"$s.Speak('{safe_txt}'); "
            "$s.Dispose();"
        )
        subprocess.run(
            [*core_paths.find_shell_command(), ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        if os.path.isfile(tmp_wav):
            with open(tmp_wav, "rb") as fp:
                return fp.read()
        return b""
    except Exception:
        return b""
    finally:
        if tmp_wav:
            try:
                os.unlink(tmp_wav)
            except OSError:
                pass


def _synthesize_offline_tts(text: str, lang: str = "tr") -> bytes:
    """Cross-platform offline TTS fallback: Windows SAPI5, macOS `say`, Linux `espeak-ng`/`espeak`."""
    if sys.platform == "win32":
        return _synthesize_windows_sapi5(text)

    tmp_wav = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp_wav = tf.name
        if sys.platform == "darwin" and shutil.which("say"):
            cmd = ["say", "--file-format=WAVE", "--data-format=LEI16@22050", "-o", tmp_wav]
            if str(lang).lower().startswith("tr"):
                cmd.extend(["-v", "Yelda"])
            cmd.append(text)
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            if res.returncode != 0 and "-v" in cmd:
                cmd = ["say", "--file-format=WAVE", "--data-format=LEI16@22050", "-o", tmp_wav, text]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        else:
            espeak = shutil.which("espeak-ng") or shutil.which("espeak")
            if not espeak:
                return b""
            voice = "tr" if str(lang).lower().startswith("tr") else "en"
            res = subprocess.run(
                [espeak, "-v", voice, "-w", tmp_wav, text],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
            if res.returncode != 0:
                subprocess.run(
                    [espeak, "-w", tmp_wav, text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
        if os.path.isfile(tmp_wav) and os.path.getsize(tmp_wav) > 100:
            with open(tmp_wav, "rb") as fp:
                return fp.read()
        return b""
    except Exception:
        return b""
    finally:
        if tmp_wav:
            try:
                os.unlink(tmp_wav)
            except OSError:
                pass


class VoiceTTSEngine:
    """Synthesizes short speech chunks with LRU cache, 0 ms pre-cached micro-acks, edge-tts streaming, OpenAI TTS, and offline SAPI5 fallback."""

    def __init__(self, store: ss.SecretStore | None = None) -> None:
        self.store = store or ss.DEFAULT_STORE
        self._lru: OrderedDict[tuple[str, str, str], tuple[bytes, str]] = OrderedDict()
        self._lru_lock = threading.Lock()
        self._ack_mem: dict[str, tuple[bytes, str]] = {}
        self._warming_acks = False

    def _ack_cache_path(self, key: str, voice: str) -> Path:
        h = hashlib.sha1(f"{voice}:{key}".encode("utf-8")).hexdigest()[:10]
        return VOICE_CACHE_DIR / f"ack_{key}_{h}.mp3"

    def get_ack_audio(self, key: str, voice: str | None = None) -> tuple[bytes, str] | None:
        """Return pre-cached spoken micro-acknowledgement audio in <0.1 ms if available."""
        if not key or key not in MICRO_ACK_PHRASES:
            return None
        cfg = load_voice_config()
        eff_voice = voice or cfg["tts_voice"]
        mk = f"{eff_voice}:{key}"
        if mk in self._ack_mem:
            return self._ack_mem[mk]
        fp = self._ack_cache_path(key, eff_voice)
        if fp.is_file() and fp.stat().st_size > 200:
            data = (fp.read_bytes(), "audio/mpeg")
            self._ack_mem[mk] = data
            return data
        return None

    def warm_ack_cache_async(self) -> None:
        if self._warming_acks:
            return
        self._warming_acks = True

        def _bg() -> None:
            try:
                VOICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                cfg = load_voice_config()
                eff_voice = cfg["tts_voice"] if "Neural" in str(cfg.get("tts_voice", "")) else "tr-TR-EmelNeural"
                eff_rate = str(cfg.get("tts_rate") or "+6%")
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    for key, phrase in MICRO_ACK_PHRASES.items():
                        fp = self._ack_cache_path(key, eff_voice)
                        if fp.is_file() and fp.stat().st_size > 200:
                            self._ack_mem[f"{eff_voice}:{key}"] = (fp.read_bytes(), "audio/mpeg")
                            continue
                        audio, mime = loop.run_until_complete(
                            self.synthesize_async(phrase, engine="edge", voice=eff_voice, rate=eff_rate)
                        )
                        if audio and mime == "audio/mpeg":
                            fp.write_bytes(audio)
                            self._ack_mem[f"{eff_voice}:{key}"] = (audio, mime)
                finally:
                    loop.close()
            except Exception:
                pass
            finally:
                self._warming_acks = False

        threading.Thread(target=_bg, daemon=True, name="voice-ack-warm").start()

    def _lru_get(self, key: tuple[str, str, str]) -> tuple[bytes, str] | None:
        with self._lru_lock:
            hit = self._lru.get(key)
            if hit is not None:
                self._lru.move_to_end(key)
            return hit

    def _lru_put(self, key: tuple[str, str, str], val: tuple[bytes, str]) -> None:
        with self._lru_lock:
            self._lru[key] = val
            self._lru.move_to_end(key)
            while len(self._lru) > 64:
                self._lru.popitem(last=False)

    def list_voices(self) -> list[dict[str, Any]]:
        has_openai = bool(self.store.get_secret("provider:openai:api_key"))
        try:
            import edge_tts  # noqa: F401
            has_edge = True
        except Exception:
            has_edge = False
        out: list[dict[str, Any]] = []
        for v in CURATED_VOICES:
            ready = True
            if v["engine"] == "edge":
                ready = has_edge
            elif v["engine"] == "openai":
                ready = has_openai
            out.append({**v, "ready": ready})
        return out

    async def synthesize_async(
        self,
        text: str,
        *,
        engine: str | None = None,
        voice: str | None = None,
        rate: str | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str]:
        """Return (audio_bytes, mime_type) for a single speakable sentence."""
        clean = markdown_to_speech(text)
        if not clean or (is_cancelled and is_cancelled()):
            return b"", "audio/mpeg"

        cfg = load_voice_config()
        eff_engine = engine or cfg["tts_engine"]
        eff_voice = voice or cfg["tts_voice"]
        eff_rate = rate or cfg["tts_rate"]

        # 0 ms LRU cache hit for repeated short phrases
        cache_key = (eff_engine, eff_voice, clean)
        cached = self._lru_get(cache_key)
        if cached is not None:
            return cached

        if eff_engine == "openai":
            api_key = self.store.get_secret("provider:openai:api_key")
            if api_key:
                try:
                    oai_voice = eff_voice if eff_voice in ("coral", "alloy", "verse", "sage", "nova", "echo", "onyx", "shimmer") else "coral"
                    async with httpx.AsyncClient(timeout=15.0) as hc:
                        r = await hc.post(
                            "https://api.openai.com/v1/audio/speech",
                            headers={"Authorization": f"Bearer {api_key}"},
                            json={"model": "gpt-4o-mini-tts", "voice": oai_voice, "input": clean, "response_format": "mp3"},
                        )
                        r.raise_for_status()
                        if is_cancelled and is_cancelled():
                            return b"", "audio/mpeg"
                        out = (r.content, "audio/mpeg")
                        self._lru_put(cache_key, out)
                        return out
                except Exception:
                    pass
            eff_engine = "edge"

        if eff_engine == "edge":
            try:
                import edge_tts
                edge_voice = eff_voice if "Neural" in eff_voice else "tr-TR-EmelNeural"
                comm = edge_tts.Communicate(clean, edge_voice, rate=eff_rate)
                buf = bytearray()

                async def _collect_edge() -> None:
                    async for chunk in comm.stream():
                        if is_cancelled and is_cancelled():
                            return
                        if chunk.get("type") == "audio":
                            buf.extend(chunk["data"])

                # Dynamic timeout scaled to sentence length so long Turkish replies never fall back prematurely
                edge_timeout = max(4.5, min(14.0, 2.5 + len(clean) * 0.05))
                await asyncio.wait_for(_collect_edge(), timeout=edge_timeout)
                if buf and not (is_cancelled and is_cancelled()):
                    out = (bytes(buf), "audio/mpeg")
                    self._lru_put(cache_key, out)
                    return out
            except Exception:
                pass

        # Offline fallback (zero internet required)
        wav = await asyncio.to_thread(_synthesize_offline_tts, clean, cfg.get("language", "tr"))
        out = (wav, "audio/wav")
        if wav:
            self._lru_put(cache_key, out)
        return out

    async def stream_edge_chunks(
        self,
        text: str,
        *,
        voice: str | None = None,
        rate: str | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> AsyncIterator[bytes]:
        import edge_tts
        cfg = load_voice_config()
        edge_voice = (voice or cfg["tts_voice"])
        if "Neural" not in edge_voice:
            edge_voice = "tr-TR-EmelNeural"
        comm = edge_tts.Communicate(markdown_to_speech(text), edge_voice, rate=rate or cfg["tts_rate"])
        async for chunk in comm.stream():
            if is_cancelled and is_cancelled():
                break
            if chunk.get("type") == "audio":
                yield chunk["data"]
