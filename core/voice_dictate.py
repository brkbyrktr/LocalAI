"""High-accuracy real-time streaming dictation (/ws/dictate): clean live previews + full-context Large-v3 final polish."""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from typing import Any

import numpy as np

from core.voice_stt import TURKISH_DOMAIN_PROMPT, VoiceSTTEngine, load_voice_config
from core.voice_vad import AdaptiveVAD, pcm16_to_wav_bytes

SAMPLE_RATE = 16000
BYTES_PER_MS = (SAMPLE_RATE * 2) // 1000  # 32 bytes/ms for mono PCM16 @ 16 kHz


def _join_segments(a: str, b: str) -> str:
    a = (a or "").strip()
    b = (b or "").strip()
    if not a:
        return b
    if not b:
        return a
    return f"{a} {b}"


class StreamingDictationSession:
    """Streams live interim text without mid-word cuts and re-decodes the full buffer accurately on finish."""

    def __init__(self, websocket: Any, stt: VoiceSTTEngine, *, initial_context: str = "") -> None:
        self.ws = websocket
        self.stt = stt
        self.cfg = load_voice_config()
        self.lang: str = str(self.cfg.get("language") or "tr")
        self.engine: str = str(self.cfg.get("stt_engine") or "local_pro")
        self.is_cloud: bool = self.engine in ("openai", "groq")
        # Natural pause threshold so sentences are NOT chopped in half while thinking
        self.vad = AdaptiveVAD(
            sample_rate=SAMPLE_RATE,
            pre_roll_ms=300,
            min_speech_ms=120,
            end_silence_ms=1150,
            max_utterance_ms=25_000,
            base_threshold=0.012,
        )
        self.initial_context = (initial_context or "").strip()[-160:]
        self.committed_parts: list[str] = []
        self.partial_text: str = ""
        self._last_preview_words: list[str] = []
        self._locked_preview_words: int = 0
        self._active_pcm = bytearray()
        self._session_pcm = bytearray()  # Full clean recording for single-pass high-accuracy final polish
        self._max_session_bytes = BYTES_PER_MS * 60_000  # cap at 60s (1.9 MB)
        self._last_preview_len = 0
        self._last_preview_ts = 0.0
        self._preview_interval_sec = 1.5 if self.is_cloud else 0.75
        self._min_new_bytes = BYTES_PER_MS * (950 if self.is_cloud else 500)
        self._infer_lock = asyncio.Lock()
        self._send_lock = asyncio.Lock()
        self._preview_task: asyncio.Task[None] | None = None
        self._commit_tasks: list[asyncio.Task[None]] = []
        self._cancel = threading.Event()
        self.closed = False

    def _committed_text(self) -> str:
        return " ".join(p for p in self.committed_parts if p).strip()

    def _full_text(self) -> str:
        return _join_segments(self._committed_text(), self.partial_text)

    def _clean_prompt_hint(self) -> str:
        # NEVER feed previous live partial guesses back into Whisper — that compounds typos!
        if self.initial_context:
            return self.initial_context
        return TURKISH_DOMAIN_PROMPT if self.lang == "tr" else ""

    async def _send(self, payload: dict[str, Any]) -> None:
        if self.closed:
            return
        async with self._send_lock:
            with contextlib.suppress(Exception):
                await self.ws.send_text(json.dumps(payload, ensure_ascii=False))

    def _pcm_to_f32(self, pcm_bytes: bytes) -> np.ndarray:
        n = len(pcm_bytes) // 2
        if n <= 0:
            return np.zeros((0,), dtype=np.float32)
        arr = np.frombuffer(pcm_bytes[: n * 2], dtype=np.int16).astype(np.float32) / 32768.0
        return np.ascontiguousarray(arr, dtype=np.float32)

    async def _transcribe_pcm(self, pcm_bytes: bytes, *, fast_preview: bool) -> dict[str, Any]:
        if len(pcm_bytes) < BYTES_PER_MS * 280:
            return {"text": "", "duration_ms": 0}
        hint = self._clean_prompt_hint()
        if self.is_cloud:
            wav = pcm16_to_wav_bytes(pcm_bytes, sample_rate=SAMPLE_RATE)
            return await asyncio.to_thread(
                self.stt.transcribe_bytes,
                wav,
                filename="chunk.wav",
                language=self.lang,
                engine=self.engine,
                fast_preview=fast_preview,
            )
        audio_np = self._pcm_to_f32(pcm_bytes)
        return await asyncio.to_thread(
            self.stt.transcribe_pcm_f32,
            audio_np,
            language=self.lang,
            engine=self.engine,
            fast_preview=fast_preview,
            prompt_hint=hint,
            vad_filter=not fast_preview,
        )

    async def _run_preview(self, pcm_snapshot: bytes) -> None:
        if self._cancel.is_set() or self.closed or self._infer_lock.locked():
            return
        async with self._infer_lock:
            if self._cancel.is_set() or self.closed or not self.vad.in_speech:
                return
            try:
                res = await self._transcribe_pcm(pcm_snapshot, fast_preview=True)
                if self._cancel.is_set() or self.closed or not self.vad.in_speech:
                    return
                txt = str(res.get("text") or "").strip()
                dur = int(res.get("duration_ms") or 0)
                if txt:
                    cur_words = txt.split()
                    prev_words = self._last_preview_words
                    if prev_words:
                        agree = 0
                        for a, b in zip(prev_words, cur_words):
                            if a.lower().strip(".,!?") == b.lower().strip(".,!?"):
                                agree += 1
                            else:
                                break
                        if agree > self._locked_preview_words:
                            self._locked_preview_words = agree
                    self._last_preview_words = cur_words
                    stable_head = " ".join(cur_words[: self._locked_preview_words])
                    live_tail = " ".join(cur_words[self._locked_preview_words :])
                    self.partial_text = txt
                    msg: dict[str, Any] = {
                        "type": "dictate_update",
                        "committed": _join_segments(self._committed_text(), stable_head),
                        "partial": live_tail,
                        "full": self._full_text(),
                    }
                    if dur >= 40:
                        msg["stt_ms"] = dur
                    await self._send(msg)
            except Exception as exc:
                await self._send({"type": "dictate_error", "error": str(exc)})

    async def _commit_segment(self, pcm_bytes: bytes) -> None:
        if self._cancel.is_set() or len(pcm_bytes) < BYTES_PER_MS * 320:
            return
        async with self._infer_lock:
            if self._cancel.is_set():
                return
            try:
                res = await self._transcribe_pcm(pcm_bytes, fast_preview=False)
                if self._cancel.is_set():
                    return
                txt = str(res.get("text") or "").strip()
                dur = int(res.get("duration_ms") or 0)
                if txt:
                    self.committed_parts.append(txt)
                self.partial_text = ""
                self._last_preview_words = []
                self._locked_preview_words = 0
                msg: dict[str, Any] = {
                    "type": "dictate_update",
                    "committed": self._committed_text(),
                    "partial": "",
                    "full": self._full_text(),
                    "final_segment": True,
                }
                if dur >= 40:
                    msg["stt_ms"] = dur
                await self._send(msg)
            except Exception as exc:
                await self._send({"type": "dictate_error", "error": str(exc)})

    async def handle_pcm(self, pcm_bytes: bytes) -> None:
        if self._cancel.is_set() or self.closed or not pcm_bytes:
            return
        if len(self._session_pcm) < self._max_session_bytes:
            self._session_pcm.extend(pcm_bytes)
        events = self.vad.process(pcm_bytes, assistant_speaking=False)
        for ev in events:
            et = ev["type"]
            if et == "speech_start":
                self._active_pcm = bytearray(self.vad._buffer)
                self._last_preview_words = []
                self._locked_preview_words = 0
                self._last_preview_len = 0
                self._last_preview_ts = time.monotonic() - self._preview_interval_sec
                await self._send({"type": "dictate_state", "state": "speaking"})
            elif et == "speech_end":
                seg_pcm = bytes(ev["pcm"])
                self._active_pcm.clear()
                self._last_preview_len = 0
                if self._preview_task is not None and not self._preview_task.done():
                    self._preview_task.cancel()
                    self._preview_task = None
                await self._send({"type": "dictate_state", "state": "refining"})
                t = asyncio.create_task(self._commit_segment(seg_pcm))
                self._commit_tasks.append(t)
                return

        if self.vad.in_speech:
            self._active_pcm.extend(pcm_bytes)
            now = time.monotonic()
            grew = len(self._active_pcm) - self._last_preview_len
            min_win_ms = 900 if self.engine in ("local_small", "local_pro", "local_large") else 620
            if (
                len(self._active_pcm) >= BYTES_PER_MS * min_win_ms
                and grew >= self._min_new_bytes
                and (now - self._last_preview_ts) >= self._preview_interval_sec
                and not self._infer_lock.locked()
            ):
                self._last_preview_len = len(self._active_pcm)
                self._last_preview_ts = now
                snap = bytes(self._active_pcm)
                self._preview_task = asyncio.create_task(self._run_preview(snap))

    async def finish(self) -> None:
        """Run one high-accuracy full-context pass over the entire recording so zero sentences are split wrong."""
        await self._send({"type": "dictate_state", "state": "finalizing"})
        if self._preview_task is not None and not self._preview_task.done():
            self._preview_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError, Exception):
                await asyncio.wait_for(self._preview_task, timeout=2.0)
        pending = [t for t in self._commit_tasks if not t.done()]
        if pending:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(asyncio.gather(*pending, return_exceptions=True), timeout=10.0)

        rem_pcm = bytes(self.vad._buffer) if self.vad.in_speech else bytes(self._active_pcm)
        full_pcm = bytes(self._session_pcm)
        self._active_pcm.clear()
        self.vad.reset()

        # Re-decode full utterance cleanly if <= 45s (eliminates mid-sentence pause errors across Turkish grammar!)
        final_full = self._full_text()
        if full_pcm and len(full_pcm) >= BYTES_PER_MS * 350 and len(full_pcm) <= BYTES_PER_MS * 45_000 and not self._cancel.is_set():
            async with self._infer_lock:
                try:
                    res = await self._transcribe_pcm(full_pcm, fast_preview=False)
                    polished = str(res.get("text") or "").strip()
                    if polished:
                        final_full = polished
                        self.committed_parts = [polished]
                        self.partial_text = ""
                except Exception as exc:
                    await self._send({"type": "dictate_error", "error": str(exc)})
        elif rem_pcm and len(rem_pcm) >= BYTES_PER_MS * 300 and not self._cancel.is_set():
            await self._commit_segment(rem_pcm)
            final_full = self._full_text()

        await self._send({
            "type": "dictate_final",
            "committed": final_full,
            "full": final_full,
            "auto_send": bool(self.cfg.get("auto_send_dictation", False)),
        })
        self.closed = True

    async def cancel(self) -> None:
        self._cancel.set()
        self._active_pcm.clear()
        self._session_pcm.clear()
        self.vad.reset()
        if self._preview_task is not None and not self._preview_task.done():
            self._preview_task.cancel()
        for t in self._commit_tasks:
            if not t.done():
                t.cancel()
        self.closed = True
