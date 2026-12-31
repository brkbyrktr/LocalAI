"""Low-latency adaptive Voice Activity Detection (VAD) for 16 kHz mono PCM16 audio."""

from __future__ import annotations

import io
import math
import struct
import wave
from collections import deque
from dataclasses import dataclass, field
from typing import Any


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Wrap raw PCM16 little-endian bytes into a valid WAV container in memory."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def frame_rms_and_zcr(pcm_frame: bytes) -> tuple[float, float]:
    """Compute normalized RMS energy (0..1) and zero-crossing rate (0..1) for PCM16 bytes."""
    n = len(pcm_frame) // 2
    if n <= 0:
        return 0.0, 0.0
    samples = struct.unpack(f"<{n}h", pcm_frame[: n * 2])
    sum_sq = 0.0
    zc = 0
    prev = samples[0]
    for s in samples:
        sum_sq += s * s
        if (s >= 0 > prev) or (s < 0 <= prev):
            zc += 1
        prev = s
    rms = math.sqrt(sum_sq / n) / 32768.0
    zcr = zc / max(1, n - 1)
    return rms, zcr


@dataclass
class AdaptiveVAD:
    """Adaptive noise-floor VAD with pre-roll preservation, turn-end silence, and barge-in detection."""

    sample_rate: int = 16000
    pre_roll_ms: int = 240
    min_speech_ms: int = 160
    end_silence_ms: int = 420
    barge_in_ms: int = 180
    max_utterance_ms: int = 30_000
    base_threshold: float = 0.015

    noise_floor: float = 0.004
    in_speech: bool = False
    speech_ms: float = 0.0
    silence_ms: float = 0.0
    utterance_ms: float = 0.0
    _pre_roll: deque[bytes] = field(default_factory=deque)
    _pre_roll_ms_acc: float = 0.0
    _buffer: bytearray = field(default_factory=bytearray)
    _emitted_start: bool = False
    _emitted_barge_in: bool = False

    def reset(self) -> None:
        self.in_speech = False
        self.speech_ms = 0.0
        self.silence_ms = 0.0
        self.utterance_ms = 0.0
        self._pre_roll.clear()
        self._pre_roll_ms_acc = 0.0
        self._buffer.clear()
        self._emitted_start = False
        self._emitted_barge_in = False

    def process(self, pcm_frame: bytes, *, assistant_speaking: bool = False) -> list[dict[str, Any]]:
        """Feed a PCM16 chunk and return events: speech_start, barge_in, speech_end (with wav/pcm bytes)."""
        if not pcm_frame or len(pcm_frame) < 2:
            return []
        frame_ms = (len(pcm_frame) // 2) / self.sample_rate * 1000.0
        rms, zcr = frame_rms_and_zcr(pcm_frame)

        # Slightly higher threshold while assistant is speaking to avoid speaker bleed triggering false barge-in
        mult = 4.2 if assistant_speaking else 2.8
        speech_thresh = max(self.base_threshold * (1.8 if assistant_speaking else 1.0), self.noise_floor * mult)
        is_voiced = rms >= speech_thresh and 0.005 <= zcr <= 0.65

        events: list[dict[str, Any]] = []

        if not self.in_speech:
            # Update slow adaptive noise floor on quiet frames
            if not is_voiced:
                self.noise_floor = min(0.03, max(0.0015, self.noise_floor * 0.96 + rms * 0.04))
            self._pre_roll.append(pcm_frame)
            self._pre_roll_ms_acc += frame_ms
            while self._pre_roll and self._pre_roll_ms_acc > self.pre_roll_ms:
                popped = self._pre_roll.popleft()
                self._pre_roll_ms_acc -= (len(popped) // 2) / self.sample_rate * 1000.0

            if is_voiced:
                self.speech_ms += frame_ms
                if self.speech_ms >= (self.barge_in_ms if assistant_speaking else self.min_speech_ms):
                    self.in_speech = True
                    self.silence_ms = 0.0
                    self.utterance_ms = self._pre_roll_ms_acc
                    self._buffer.clear()
                    for chunk in self._pre_roll:
                        self._buffer.extend(chunk)
                    self._pre_roll.clear()
                    self._pre_roll_ms_acc = 0.0
                    if assistant_speaking and not self._emitted_barge_in:
                        self._emitted_barge_in = True
                        events.append({"type": "barge_in", "rms": round(rms, 4)})
                    if not self._emitted_start:
                        self._emitted_start = True
                        events.append({"type": "speech_start", "rms": round(rms, 4)})
            else:
                self.speech_ms = max(0.0, self.speech_ms - frame_ms * 0.8)
            return events

        # Currently inside active speech
        self._buffer.extend(pcm_frame)
        self.utterance_ms += frame_ms
        if is_voiced:
            self.silence_ms = 0.0
            self.speech_ms += frame_ms
        else:
            self.silence_ms += frame_ms

        if self.silence_ms >= self.end_silence_ms or self.utterance_ms >= self.max_utterance_ms:
            pcm_out = bytes(self._buffer)
            dur_ms = int(self.utterance_ms)
            self.reset()
            events.append({
                "type": "speech_end",
                "pcm": pcm_out,
                "wav": pcm16_to_wav_bytes(pcm_out, sample_rate=self.sample_rate),
                "duration_ms": dur_ms,
            })
        return events
