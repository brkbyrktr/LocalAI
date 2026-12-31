"""Full-duplex real-time Voice Chat session orchestrator: Reflex <80ms fast-path, binary TTS streaming, slim LLM, and latency metrics."""

from __future__ import annotations

import asyncio
import collections
import contextlib
import json
import struct
import threading
import time
from typing import Any

from core import voice_reflex
from core.voice_stt import VoiceSTTEngine, load_voice_config
from core.voice_tts import IncrementalSentenceSplitter, VoiceTTSEngine
from core.voice_vad import AdaptiveVAD

VOICE_SYSTEM_SUFFIX = (
    "\n\n[CANLI SESLİ SOHBET MODU AKTİF]\n"
    "- Doğal, kısa, akıcı ve insan gibi konuş (genelde 1-2 cümle, en fazla 45 kelime).\n"
    "- Markdown başlıkları, listeler, uzun tablolar veya ham kod blokları yazma; kod gerekiyorsa kısaca özetle.\n"
    "- Kullanıcının dilini koru (Türkçe konuşuyorsa doğal Türkçe cevap ver).\n"
    "- Skydive masaüstü kontrolünde önce UIA (`include_image=false`) kullan; çok adımlı işlemlerde tek seferde `desktop_batch` çağır."
)

# Shared rolling latency metrics exposed at GET /api/voice/metrics
VOICE_METRICS_LOG: collections.deque[dict[str, Any]] = collections.deque(maxlen=40)

_BINARY_AUDIO_TAG = b"\x01"


def _slim_voice_tools(
    tools: list[dict[str, Any]],
    direct_map: dict[str, Any],
    *,
    skydive_enabled: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Keep voice prompt crisp while giving Skydive Pro complete OS mastery (open, system, shell, window, UIA/OCR)."""
    allowed = {"web_search", "web_fetch", "skill_recall", "skill_save", "skill_lesson"}
    if skydive_enabled:
        allowed.update({
            "desktop_open", "desktop_system", "desktop_shell",
            "desktop_observe", "desktop_click", "desktop_type", "desktop_hotkey",
            "desktop_scroll", "desktop_drag", "desktop_window", "desktop_batch", "desktop_annotate",
        })
    slim_t = [t for t in tools if (t.get("function") or {}).get("name") in allowed]
    slim_d = {k: v for k, v in direct_map.items() if k in allowed}
    return slim_t, slim_d


def _sliding_voice_messages(messages: list[dict[str, Any]], *, max_pairs: int = 6) -> list[dict[str, Any]]:
    """Keep only the last N conversation pairs so voice TTFT stays fast regardless of thread length."""
    non_sys = [dict(m) for m in messages if m.get("role") in ("user", "assistant")]
    # Strip bulky multimodal images from previous voice turns
    cleaned: list[dict[str, Any]] = []
    for m in non_sys[-(max_pairs * 2) :]:
        c = m.get("content")
        if isinstance(c, list):
            txt = " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict) and p.get("type") == "text")
            m = {**m, "content": txt}
        cleaned.append(m)
    return cleaned


class VoiceChatSession:
    """Bridges /ws/voice binary PCM streams to Reflex fast-path or slim Voice LLM with instant barge-in & binary TTS."""

    def __init__(self, agent_session: Any, websocket: Any, stt: VoiceSTTEngine, tts: VoiceTTSEngine) -> None:
        self.sess = agent_session
        self.ws = websocket
        self.stt = stt
        self.tts = tts
        cfg = load_voice_config()
        self.vad = AdaptiveVAD(
            end_silence_ms=int(cfg.get("silence_ms", 300)),
            pre_roll_ms=220,
            min_speech_ms=110,
            barge_in_ms=150,
        )
        self.assistant_speaking = False
        self.muted = False
        self.skydive_enabled = True  # Enabled by default so voice commands genuinely control the PC!
        self.closed = False
        self._post_tts_until = 0.0
        self._turn_cancel = threading.Event()
        self._active_task: asyncio.Task[None] | None = None
        self._send_lock = asyncio.Lock()
        self._loop = asyncio.get_running_loop()
        self._stop_hook = lambda: self._turn_cancel.set()
        from core import skydive_engine as se_mod
        se_mod.SKYDIVE.add_external_stop_hook(self._stop_hook)

    def cleanup(self) -> None:
        """Detach external Skydive stop hook and release resources when WebSocket disconnects."""
        self.closed = True
        self._turn_cancel.set()
        from core import skydive_engine as se_mod
        se_mod.SKYDIVE.remove_external_stop_hook(self._stop_hook)

    async def _send_json(self, obj: dict[str, Any]) -> None:
        if self.closed:
            return
        async with self._send_lock:
            with contextlib.suppress(Exception):
                await self.ws.send_text(json.dumps(obj, ensure_ascii=False))

    async def _send_binary_audio(self, seq: int, audio_bytes: bytes, *, text: str, mime: str) -> None:
        """Send metadata JSON + raw binary audio frame (avoids 33% base64 overhead)."""
        if self.closed or not audio_bytes:
            return
        async with self._send_lock:
            with contextlib.suppress(Exception):
                await self.ws.send_text(json.dumps({
                    "type": "assistant_audio_meta",
                    "seq": seq,
                    "text": text,
                    "mime": mime,
                    "bytes": len(audio_bytes),
                }, ensure_ascii=False))
                await self.ws.send_bytes(_BINARY_AUDIO_TAG + struct.pack(">I", seq) + audio_bytes)

    async def trigger_barge_in(self, reason: str = "user_speech") -> None:
        """Immediately halt TTS playback, cancel active LLM/tool stream, and return to listening."""
        self._turn_cancel.set()
        self.assistant_speaking = False
        await self._send_json({"type": "audio_flush", "reason": reason})
        await self._send_json({"type": "voice_state", "state": "listening", "detail": "Söz kesildi — dinleniyor..."})
        import local_agent as la
        threading.Thread(
            target=lambda: la.cancel_all_active_execution(only_cancelled=True),
            daemon=True,
            name="voice-barge-in-cancel",
        ).start()
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()

    async def handle_pcm_frame(self, pcm_bytes: bytes) -> None:
        if self.muted or self.closed:
            return
        # Short post-TTS acoustic echo guard so speaker tail never triggers a phantom "Evet." turn
        if not self.assistant_speaking and time.monotonic() < self._post_tts_until:
            return
        cfg = load_voice_config()
        if not cfg.get("barge_in_enabled", True) and self.assistant_speaking:
            return
        events = self.vad.process(pcm_bytes, assistant_speaking=self.assistant_speaking)
        for ev in events:
            et = ev["type"]
            if et == "barge_in":
                await self.trigger_barge_in("vad_barge_in")
            elif et == "speech_start":
                # Speculatively wake passive router as soon as user starts speaking
                if self.sess.passive_mode:
                    threading.Thread(target=lambda: self.sess.wake_from_passive(False), daemon=True).start()
                if not self.assistant_speaking:
                    await self._send_json({"type": "voice_state", "state": "listening", "detail": "Dinliyor..."})
            elif et == "speech_end":
                if self._active_task is not None and not self._active_task.done():
                    await self.trigger_barge_in("new_utterance")
                wav_bytes = ev["wav"]
                self._active_task = asyncio.create_task(self._process_utterance(wav_bytes, "utterance.wav"))

    async def handle_control(self, msg: dict[str, Any]) -> None:
        mtype = msg.get("type")
        if mtype in ("barge_in", "interrupt"):
            await self.trigger_barge_in("client_barge_in")
        elif mtype == "mute":
            self.muted = bool(msg.get("muted", False))
            if self.muted:
                self.vad.reset()
            await self._send_json({"type": "voice_state", "state": "muted" if self.muted else "listening"})
        elif mtype == "skydive_toggle":
            self.skydive_enabled = bool(msg.get("enabled", False))
            await self._send_json({"type": "voice_meta", "skydive_enabled": self.skydive_enabled})
        elif mtype == "speaking_done":
            self.assistant_speaking = False
            self._post_tts_until = time.monotonic() + 0.38
            if not self.muted:
                await self._send_json({"type": "voice_state", "state": "listening", "detail": "Dinliyor..."})
        elif mtype == "text_turn":
            txt = str(msg.get("text") or "").strip()
            if txt:
                if self._active_task is not None and not self._active_task.done():
                    await self.trigger_barge_in("text_turn")
                self._active_task = asyncio.create_task(self._run_voice_llm_turn(txt, stt_ms=0))

    async def _process_utterance(self, audio_bytes: bytes, filename: str) -> None:
        await self._send_json({"type": "voice_state", "state": "thinking", "detail": "Algılanıyor..."})
        try:
            t0 = time.perf_counter()
            stt_res = await asyncio.to_thread(
                self.stt.transcribe_bytes,
                audio_bytes,
                filename=filename,
            )
            stt_ms = int((time.perf_counter() - t0) * 1000)
            text = str(stt_res.get("text") or "").strip()
            if not text or len(text) < 2:
                await self._send_json({"type": "voice_state", "state": "listening", "detail": "Dinliyor..."})
                return
            await self._send_json({
                "type": "user_transcript",
                "text": text,
                "lang": stt_res.get("lang", ""),
                "stt_ms": stt_ms,
            })
            await self._run_voice_llm_turn(text, stt_ms=stt_ms)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            await self._send_json({"type": "voice_error", "error": f"Ses algılama hatası: {exc}"})
            await self._send_json({"type": "voice_state", "state": "listening", "detail": "Dinliyor..."})

    def _persist_voice_turn(self, user_text: str, assistant_text: str, cancelled: bool) -> None:
        if not user_text or not assistant_text:
            return
        with self.sess.lock:
            tid = self.sess._new_turn_id()
            self.sess.messages.append({"role": "user", "content": user_text})
            self.sess.messages.append({"role": "assistant", "content": assistant_text})
            self.sess.turn_history_view.append({
                "role": "user",
                "turn_id": tid,
                "msg_start_idx": max(0, len(self.sess.messages) - 2),
                "files_touched": [],
                "checkpoint_count": 0,
                "text": f"🎙 {user_text}",
                "images": [],
            })
            self.sess.turn_history_view.append({
                "role": "assistant",
                "turn_id": tid,
                "model": self.sess.model,
                "blocks": [{"kind": "text", "text": assistant_text}],
                "done": True,
                "cancelled": cancelled,
            })
        snap = self.sess.state_snapshot()
        self.sess._save_current_conversation(force=True)
        self.sess.broadcast({"type": "state_sync", "state": snap})

    async def _run_voice_llm_turn(self, user_text: str, *, stt_ms: int = 0) -> None:
        import local_agent as la

        t_turn0 = time.perf_counter()
        cancel_ev = threading.Event()
        self._turn_cancel = cancel_ev
        self.assistant_speaking = False
        from core import skydive_engine as se_mod
        se_mod.SKYDIVE.reset_for_new_turn()

        # --- 1) ZERO-LLM REFLEX FAST-PATH (<50 ms!) ---
        reflex = await asyncio.to_thread(voice_reflex.try_handle, user_text, allow_desktop=self.skydive_enabled)
        if reflex.get("handled"):
            reply = str(reflex.get("reply") or "Tamam.")
            ack_key = str(reflex.get("ack_key") or "")
            await self._send_json({"type": "assistant_delta", "delta": reply})
            cached = self.tts.get_ack_audio(ack_key) if ack_key else None
            if cached is not None:
                audio_bytes, mime = cached
            else:
                audio_bytes, mime = await self.tts.synthesize_async(reply)
            tts_ms = int((time.perf_counter() - t_turn0) * 1000)
            if audio_bytes and not cancel_ev.is_set():
                self.assistant_speaking = True
                await self._send_json({"type": "voice_state", "state": "speaking", "detail": reply})
                await self._send_binary_audio(1, audio_bytes, text=reply, mime=mime)
            metrics = {
                "ts": round(time.time(), 2),
                "reflex": True,
                "action": reflex.get("action", ""),
                "stt_ms": stt_ms,
                "llm_ttft_ms": 0,
                "tts_ttfa_ms": tts_ms,
                "total_ms": stt_ms + tts_ms,
                "model": "reflex",
            }
            VOICE_METRICS_LOG.append(metrics)
            await self._send_json({"type": "voice_metrics", **metrics})
            self._persist_voice_turn(user_text, reply, False)
            await self._send_json({"type": "assistant_done", "text": reply, "cancelled": False})
            return

        # --- 2) SLIM VOICE/SKYDIVE LLM TURN ---
        await self._send_json({"type": "voice_state", "state": "thinking", "detail": "Düşünüyor..."})
        cfg = load_voice_config()
        model_ref = str(cfg.get("voice_model") or "").strip() or self.sess.model

        if self.sess.passive_mode:
            await asyncio.to_thread(self.sess.wake_from_passive, False)
        if self.sess.providers.is_local_llama_model(model_ref):
            await asyncio.to_thread(self.sess.ensure_router)

        splitter = IncrementalSentenceSplitter(soft_min_words=4, max_chunk_chars=180)
        tts_queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()
        collected_text: list[str] = []
        seq_id = 0
        llm_ttft_ms: int | None = None
        tts_ttfa_ms: int | None = None

        async def _tts_consumer() -> None:
            nonlocal seq_id, tts_ttfa_ms
            while True:
                item = await tts_queue.get()
                if item is None or cancel_ev.is_set():
                    break
                text_or_key, kind = item
                if kind == "ack":
                    cached = self.tts.get_ack_audio(text_or_key)
                    if cached is not None:
                        audio_bytes, mime = cached
                        spoken_txt = text_or_key
                    else:
                        continue
                else:
                    audio_bytes, mime = await self.tts.synthesize_async(
                        text_or_key,
                        is_cancelled=cancel_ev.is_set,
                    )
                    spoken_txt = text_or_key
                if cancel_ev.is_set() or not audio_bytes:
                    continue
                if tts_ttfa_ms is None:
                    tts_ttfa_ms = int((time.perf_counter() - t_turn0) * 1000)
                if not self.assistant_speaking:
                    self.assistant_speaking = True
                    await self._send_json({"type": "voice_state", "state": "speaking", "detail": "Konuşuyor..."})
                seq_id += 1
                await self._send_binary_audio(seq_id, audio_bytes, text=spoken_txt, mime=mime)

        tts_task = asyncio.create_task(_tts_consumer())

        def _push_sentences(items: list[str]) -> None:
            for s in items:
                if s and not cancel_ev.is_set():
                    self._loop.call_soon_threadsafe(tts_queue.put_nowait, (s, "text"))

        def _push_ack(ack_key: str) -> None:
            if ack_key and not cancel_ev.is_set():
                self._loop.call_soon_threadsafe(tts_queue.put_nowait, (ack_key, "ack"))

        skydive_started_here = False

        def _voice_emit(ev: dict[str, Any]) -> None:
            nonlocal llm_ttft_ms, skydive_started_here
            et = ev.get("type")
            if et == "content_delta" and not ev.get("agent"):
                d = str(ev.get("delta") or "")
                if d:
                    if llm_ttft_ms is None:
                        llm_ttft_ms = int((time.perf_counter() - t_turn0) * 1000)
                    collected_text.append(d)
                    asyncio.run_coroutine_threadsafe(
                        self._send_json({"type": "assistant_delta", "delta": d}),
                        self._loop,
                    )
                    _push_sentences(splitter.push(d))
            elif et == "tool_start" and not ev.get("agent"):
                tname = str(ev.get("name") or "")
                if tname.startswith("desktop_") and tname not in ("desktop_system", "desktop_shell"):
                    if not se_mod.SKYDIVE.safety.active and not se_mod.SKYDIVE.safety.stopped:
                        skydive_started_here = True
                        se_mod.SKYDIVE.start("Skydive çalışıyor")
                    elif se_mod.SKYDIVE.safety.active:
                        skydive_started_here = True
                ack_map = {
                    "desktop_open": "aciyorum",
                    "desktop_observe": "ekran",
                    "desktop_click": "tikliyorum",
                    "desktop_type": "yaziyorum",
                    "desktop_window": "aciyorum",
                    "desktop_batch": "hemen",
                    "web_search": "ariyorum",
                }
                if tname in ack_map:
                    _push_ack(ack_map[tname])
                asyncio.run_coroutine_threadsafe(
                    self._send_json({"type": "voice_tool", "name": tname}),
                    self._loop,
                )

        def _run_sync() -> str:
            with self.sess.lock:
                base_ref = self.sess.base_url
                guard_ref = self.sess.guard
                msgs_raw = list(self.sess.messages)
                use_skydive = self.skydive_enabled
                yolo_ref = self.sess.yolo
            all_tools, all_dmap = la.build_builtin_tools(
                False, False, self.sess.mcp, skydive_mode=use_skydive, allow_self_dev=False
            )
            tools, dmap = _slim_voice_tools(all_tools, all_dmap, skydive_enabled=use_skydive)
            sys_prompt = (
                "Sen hızlı, zeki, doğal ve tam yetkili bir Türkçe masaüstü sesli asistanısın."
                + (
                    "\nSkydive Pro AKTİF: Kullanıcı masaüstü kontrolünü açtı! Uygulama/site (YouTube, Google, Chrome, Spotify vb.) istendiğinde SADECE `web_search` kullanıp bırakma — mutlaka önce `desktop_open(target=...)` + `desktop_observe(include_image=false)` ile gerçek bilgisayarda aç ve kontrol et. ASLA araç çağırmadan 'açtım/açıldı/kapattım/yaptım' deme! "
                    "Sistem/ses/dosya/süreç için `desktop_system`; pencere için `desktop_window`; PowerShell için `desktop_shell`."
                    if use_skydive
                    else "\nSkydive KAPALI: Masaüstü kontrolü istenirse 'Skydive Canlı Ekranı açmamı ister misin?' de; asla yapmış gibi davranma."
                )
                + VOICE_SYSTEM_SUFFIX
            )
            msgs_copy = [{"role": "system", "content": sys_prompt}, *_sliding_voice_messages(msgs_raw, max_pairs=5)]
            msgs_copy.append({"role": "user", "content": user_text})

            client, raw_model_id, _pid = self.sess.providers.create_client(
                model_ref, local_base_url=base_ref, timeout=60.0
            )
            cbs = la.AgentCallbacks(
                emit=_voice_emit,
                confirm=lambda ptxt, det: self.sess._confirm_hook(ptxt, det),
                is_cancelled=cancel_ev.is_set,
            )
            res = la.run_turn(
                client,
                raw_model_id,
                msgs_copy,
                tools,
                guard_ref,
                self.sess.mcp,
                dmap,
                False,
                False,
                False,
                yolo_ref,
                False,
                max_steps=12 if use_skydive else 4,
                allow_write=False,
                allow_subagents=False,
                show_spinner=False,
                print_final_panel=False,
                callbacks=cbs,
                skydive_mode=use_skydive,
            )
            return str(res or "".join(collected_text)).strip()

        final_text = ""
        try:
            final_text = await asyncio.to_thread(_run_sync)
            _push_sentences(splitter.flush())
            await tts_queue.put(None)
            await tts_task
        except asyncio.CancelledError:
            cancel_ev.set()
            tts_task.cancel()
            final_text = "".join(collected_text).strip()
        except Exception as exc:
            cancel_ev.set()
            tts_task.cancel()
            await self._send_json({"type": "voice_error", "error": str(exc)})
            final_text = "".join(collected_text).strip()
        finally:
            self.assistant_speaking = False
            if skydive_started_here or (self.skydive_enabled and se_mod.SKYDIVE.safety.active):
                with contextlib.suppress(Exception):
                    se_mod.SKYDIVE.stop("Sesli görev tamamlandı")
            spoken_final = final_text or "".join(collected_text).strip()
            total_turn_ms = int((time.perf_counter() - t_turn0) * 1000)
            metrics = {
                "ts": round(time.time(), 2),
                "reflex": False,
                "stt_ms": stt_ms,
                "llm_ttft_ms": llm_ttft_ms or 0,
                "tts_ttfa_ms": tts_ttfa_ms or 0,
                "total_ms": stt_ms + (tts_ttfa_ms or total_turn_ms),
                "model": model_ref,
            }
            VOICE_METRICS_LOG.append(metrics)
            await self._send_json({"type": "voice_metrics", **metrics})
            if spoken_final:
                self._persist_voice_turn(user_text, spoken_final, cancel_ev.is_set())
            await self._send_json({"type": "assistant_done", "text": final_text, "cancelled": cancel_ev.is_set()})
            if not self.muted and not self.closed:
                await self._send_json({"type": "voice_state", "state": "listening", "detail": "Dinliyor..."})
