"""Unit tests for Voice STT/TTS/VAD pipeline components (zero GPU/network required)."""

from __future__ import annotations

import math
import struct
import sys
import wave
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import voice_stt, voice_tts, voice_vad


def _make_sine_pcm16(freq_hz: float, amp: float, duration_ms: int, sr: int = 16000) -> bytes:
    n = int(sr * duration_ms / 1000)
    samples = [int(max(-1.0, min(1.0, amp * math.sin(2.0 * math.pi * freq_hz * i / sr))) * 32767) for i in range(n)]
    return struct.pack(f"<{n}h", *samples)


def test_vad_detects_speech_preroll_and_end():
    vad = voice_vad.AdaptiveVAD(sample_rate=16000, min_speech_ms=120, end_silence_ms=240, pre_roll_ms=200)
    silence = _make_sine_pcm16(200, 0.001, 40)
    voiced = _make_sine_pcm16(320, 0.25, 40)

    ev_start = []
    for _ in range(8):
        ev_start.extend(vad.process(silence))
    assert not ev_start

    for _ in range(6):
        ev_start.extend(vad.process(voiced))
    assert any(e["type"] == "speech_start" for e in ev_start)

    ev_end = []
    for _ in range(8):
        ev_end.extend(vad.process(silence))
    end_events = [e for e in ev_end if e["type"] == "speech_end"]
    assert len(end_events) == 1
    wav_bytes = end_events[0]["wav"]
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getnframes() > 0


def test_vad_barge_in_during_assistant_speech():
    vad = voice_vad.AdaptiveVAD(sample_rate=16000, barge_in_ms=120, base_threshold=0.015)
    loud = _make_sine_pcm16(440, 0.35, 40)
    events = []
    for _ in range(5):
        events.extend(vad.process(loud, assistant_speaking=True))
    assert any(e["type"] == "barge_in" for e in events)


def test_markdown_to_speech_cleans_code_links_and_emoji():
    raw = "## Başlık\nMerhaba **dünya**! Şu [site](https://example.com) çok iyi 🎉.\n```python\nprint(1)\n```\nDevam."
    spoken = voice_tts.markdown_to_speech(raw)
    assert "##" not in spoken
    assert "**" not in spoken
    assert "https://example.com" not in spoken
    assert "print(1)" not in spoken
    assert "Kodu ekrana yazdım" in spoken
    assert "site" in spoken
    assert "Devam." in spoken


def test_incremental_sentence_splitter_streaming():
    sp = voice_tts.IncrementalSentenceSplitter(soft_min_words=8)
    out = []
    out.extend(sp.push("Merhaba, bugün nasılsın? "))
    out.extend(sp.push("İşte kod: ```py\nx = 1\n``` "))
    out.extend(sp.push("Kısa bir özet"))
    out.extend(sp.flush())
    assert out[0] == "Merhaba, bugün nasılsın?"
    assert any("Kodu ekrana yazdım" in s for s in out)
    assert out[-1] == "Kısa bir özet"


def test_voice_config_roundtrip_and_status(tmp_path, monkeypatch):
    cfg_path = tmp_path / "voice.json"
    monkeypatch.setattr(voice_stt, "VOICE_CONFIG_FILE", cfg_path)
    saved = voice_stt.save_voice_config({"stt_engine": "local_base", "language": "en", "silence_ms": 500})
    assert saved["stt_engine"] == "local_base"
    assert saved["language"] == "en"
    assert saved["silence_ms"] == 500
    reloaded = voice_stt.load_voice_config()
    assert reloaded["stt_engine"] == "local_base"

    stt = voice_stt.VoiceSTTEngine()
    st = stt.status()
    assert st["faster_whisper_installed"] is True
    assert len(st["available_engines"]) == 8

    tts = voice_tts.VoiceTTSEngine()
    voices = tts.list_voices()
    assert any(v["id"] == "tr-TR-EmelNeural" and v["ready"] for v in voices)
    assert any(v["engine"] == "offline" and v["ready"] for v in voices)


def test_stt_decoder_handles_wav_without_pyav_metadata_errors():
    pcm = _make_sine_pcm16(300, 0.2, 500, sr=16000)
    wav_bytes = voice_vad.pcm16_to_wav_bytes(pcm, sample_rate=16000)
    stt = voice_stt.VoiceSTTEngine()
    arr = stt._decode_audio_to_f32_16k(wav_bytes, filename="utterance.wav")
    assert arr.dtype.name == "float32"
    assert abs(arr.size - 8000) <= 10
    # Verify PyAV path directly without metadata_errors kwarg on non-.wav filename extension hint
    arr_av = stt._decode_audio_to_f32_16k(wav_bytes, filename="sample.bin")
    assert arr_av.dtype.name == "float32"
    assert arr_av.size > 7000


def test_streaming_dictation_session_live_updates_and_final():
    import asyncio
    import json
    from core import voice_dictate

    class _FakeWS:
        def __init__(self):
            self.sent = []

        async def send_text(self, s):
            self.sent.append(json.loads(s))

    class _FakeSTT:
        def __init__(self):
            self.calls = 0

        def transcribe_pcm_f32(self, audio_np, **kwargs):
            self.calls += 1
            if kwargs.get("fast_preview"):
                return {"text": "Merhaba dünya", "duration_ms": 42}
            return {"text": "Merhaba dünya, nasılsın?", "duration_ms": 88}

    async def _run():
        ws = _FakeWS()
        ds = voice_dictate.StreamingDictationSession(ws, _FakeSTT())
        ds.is_cloud = False
        ds.engine = "local_pro"
        ds._preview_interval_sec = 0.0
        ds._min_new_bytes = 32 * 40
        voiced = _make_sine_pcm16(320, 0.25, 100)
        silence = _make_sine_pcm16(200, 0.001, 100)
        for _ in range(11):
            await ds.handle_pcm(voiced)
            await asyncio.sleep(0.01)
        assert any(m["type"] == "dictate_update" and m.get("partial") == "Merhaba dünya" for m in ws.sent)
        for _ in range(14):
            await ds.handle_pcm(silence)
        await ds.finish()
        finals = [m for m in ws.sent if m["type"] == "dictate_final"]
        assert len(finals) == 1
        assert finals[0]["full"] == "Merhaba dünya, nasılsın?"

    asyncio.run(_run())


def test_clause_first_splitter_and_tts_lru():
    sp = voice_tts.IncrementalSentenceSplitter()
    assert sp.soft_min_words == 4
    chunks = sp.push("Tabii hemen açıyorum, bekle biraz.")
    assert len(chunks) >= 1

    tts = voice_tts.VoiceTTSEngine()
    tts._lru_put(("edge", "tr-TR-EmelNeural", "Tamam."), (b"MP3DATA", "audio/mpeg"))
    assert tts._lru_get(("edge", "tr-TR-EmelNeural", "Tamam.")) == (b"MP3DATA", "audio/mpeg")


def test_stt_portable_cuda_fallback_when_vram_tight(monkeypatch):
    stt = voice_stt.VoiceSTTEngine()
    monkeypatch.setattr(voice_stt, "is_cuda_whisper_ready", lambda: True)
    monkeypatch.setattr(voice_stt, "get_gpu_vram_info", lambda max_age_sec=4.0: (450, "Mock RTX"))
    monkeypatch.setattr(voice_stt, "load_voice_config", lambda: {**voice_stt.DEFAULT_VOICE_CONFIG, "stt_device": "auto"})
    assert stt._resolve_device_compute("large-v3") == ("cpu", "int8")
    assert stt._resolve_device_compute("small") == ("cpu", "int8")
    monkeypatch.setattr(voice_stt, "get_gpu_vram_info", lambda max_age_sec=4.0: (4096, "Mock RTX"))
    assert stt._resolve_device_compute("large-v3") == ("cuda", "int8_float16")
    # Non-NVIDIA PCs cleanly fall back to CPU even if stt_device="cuda"
    monkeypatch.setattr(voice_stt, "is_cuda_whisper_ready", lambda: False)
    monkeypatch.setattr(voice_stt, "load_voice_config", lambda: {**voice_stt.DEFAULT_VOICE_CONFIG, "stt_device": "cuda"})
    assert stt._resolve_device_compute("small") == ("cpu", "int8")


def test_stt_default_device_is_zero_vram_cpu_and_unload_models():
    assert voice_stt.DEFAULT_VOICE_CONFIG["stt_device"] == "cpu"
    stt = voice_stt.VoiceSTTEngine()
    stt._models["small"] = object()
    stt._model_devices["small"] = "cpu"
    stt._models["large-v3"] = object()
    stt._model_devices["large-v3"] = "cuda"
    removed_cuda = stt.unload_models(cuda_only=True)
    assert removed_cuda == ["large-v3"]
    assert "small" in stt._models and "large-v3" not in stt._models
    removed_all = stt.unload_models(cuda_only=False)
    assert removed_all == ["small"]
    assert stt._models == {}
