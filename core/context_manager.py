"""Real token usage tracking, automatic context window resolution, and smart /compact summarization."""

from __future__ import annotations

import configparser
import json
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core import paths as core_paths

DEFAULT_CONTEXT_WINDOW = 65_536
_MIN_CTX = 512
_MAX_CTX = 20_000_000
_PUBLIC_CTX_CACHE_FILE = core_paths.CONFIG_DIR / "model_ctx_cache.json"
_PUBLIC_CTX_TTL_SEC = 86_400.0
_OPENROUTER_PUBLIC_MODELS_URL = "https://openrouter.ai/api/v1/models"

_CTX_LOCK = threading.Lock()
_DYNAMIC_CTX_CACHE: dict[str, int] = {}
_PUBLIC_API_CTX_CACHE: dict[str, int] = {}
_PUBLIC_CACHE_LOADED = False
_PUBLIC_CACHE_TS = 0.0
_PUBLIC_REFRESHING = False

_PRESET_CTX_RE = re.compile(r"^\s*ctx-size\s*=\s*(\d+)\s*$", re.MULTILINE | re.IGNORECASE)
_ARG_CTX_RE = re.compile(r"(?:--ctx-size|-c)\s+(\d+)")
_DATE_SUFFIX_RE = re.compile(r"-(?:20\d{2}-?\d{2}-?\d{2}|\d{4})$")


def _normalize_ctx(val: Any) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return 0
    return n if _MIN_CTX <= n <= _MAX_CTX else 0


def _split_model_id(model_id: str) -> tuple[str, str]:
    raw = str(model_id or "").strip()
    if "::" in raw:
        prov, mid = raw.split("::", 1)
        return prov.strip().lower(), mid.strip()
    return "local", raw


def extract_context_window_from_meta(payload: Any) -> int:
    """Extract a real context window from llama-server, Ollama, LM Studio, vLLM, OpenRouter, Gemini, Anthropic, Groq, or OpenAI model metadata."""
    if not isinstance(payload, dict):
        return 0

    meta = payload.get("meta")
    if isinstance(meta, dict):
        n = _normalize_ctx(meta.get("n_ctx"))
        if n:
            return n

    status = payload.get("status")
    if isinstance(status, dict):
        preset_txt = str(status.get("preset") or "")
        if preset_txt:
            m = _PRESET_CTX_RE.search(preset_txt)
            if m:
                n = _normalize_ctx(m.group(1))
                if n:
                    return n
        args = status.get("args")
        if isinstance(args, list):
            for idx, tok in enumerate(args):
                s = str(tok)
                if s in ("--ctx-size", "-c") and idx + 1 < len(args):
                    n = _normalize_ctx(args[idx + 1])
                    if n:
                        return n
                elif s.startswith("--ctx-size="):
                    n = _normalize_ctx(s.split("=", 1)[1])
                    if n:
                        return n
        elif isinstance(args, str):
            m = _ARG_CTX_RE.search(args)
            if m:
                n = _normalize_ctx(m.group(1))
                if n:
                    return n

    for key in (
        "loaded_context_length",
        "context_window",
        "context_length",
        "max_context_length",
        "max_model_len",
        "inputTokenLimit",
        "input_token_limit",
        "max_input_tokens",
        "n_ctx",
        "num_ctx",
    ):
        n = _normalize_ctx(payload.get(key))
        if n:
            return n

    for parent_key, child_key in (
        ("top_provider", "context_length"),
        ("limit", "context"),
        ("limits", "context"),
    ):
        sub = payload.get(parent_key)
        if isinstance(sub, dict):
            n = _normalize_ctx(sub.get(child_key))
            if n:
                return n

    model_info = payload.get("model_info")
    if isinstance(model_info, dict):
        for k, v in model_info.items():
            if str(k).endswith(".context_length"):
                n = _normalize_ctx(v)
                if n:
                    return n

    if isinstance(meta, dict):
        n = _normalize_ctx(meta.get("n_ctx_train"))
        if n:
            return n

    return 0


def _ensure_public_cache_loaded_locked() -> None:
    global _PUBLIC_CACHE_LOADED, _PUBLIC_CACHE_TS
    if _PUBLIC_CACHE_LOADED:
        return
    _PUBLIC_CACHE_LOADED = True
    if not _PUBLIC_CTX_CACHE_FILE.is_file():
        return
    try:
        raw = json.loads(_PUBLIC_CTX_CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _PUBLIC_CACHE_TS = float(raw.get("fetched_at") or 0.0)
            items = raw.get("models")
            if isinstance(items, dict):
                for k, v in items.items():
                    n = _normalize_ctx(v)
                    if n:
                        _PUBLIC_API_CTX_CACHE[str(k).lower()] = n
    except Exception:
        pass


def ingest_public_api_models(raw_list: list[Any], *, persist: bool = True) -> int:
    """Populate the automatic API context-window cache from a live OpenRouter/catalog model list."""
    global _PUBLIC_CACHE_TS, _PUBLIC_CACHE_LOADED
    parsed: dict[str, int] = {}
    for item in raw_list or []:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id") or "").strip().lower()
        ctx = extract_context_window_from_meta(item)
        if not mid or not ctx:
            continue
        parsed[mid] = ctx
        short = mid.split("/", 1)[1] if "/" in mid else mid
        base_short = short.split(":", 1)[0]
        if short not in parsed or ctx > parsed[short]:
            parsed[short] = ctx
        if base_short not in parsed or ctx > parsed[base_short]:
            parsed[base_short] = ctx
    if not parsed:
        return 0
    now = time.time()
    with _CTX_LOCK:
        _PUBLIC_CACHE_LOADED = True
        _PUBLIC_API_CTX_CACHE.update(parsed)
        _PUBLIC_CACHE_TS = now
        snapshot = dict(_PUBLIC_API_CTX_CACHE)
    if persist:
        try:
            core_paths.atomic_write_json(
                _PUBLIC_CTX_CACHE_FILE,
                {"fetched_at": now, "source": "openrouter_public", "models": snapshot},
            )
        except Exception:
            pass
    return len(parsed)


def refresh_public_api_context_catalog(*, force: bool = False, timeout: float = 3.5) -> int:
    """Refresh automatic API model context windows from the public OpenRouter catalog (no API key needed)."""
    with _CTX_LOCK:
        _ensure_public_cache_loaded_locked()
        if not force and _PUBLIC_API_CTX_CACHE and (time.time() - _PUBLIC_CACHE_TS) < _PUBLIC_CTX_TTL_SEC:
            return len(_PUBLIC_API_CTX_CACHE)
    try:
        import httpx
        with httpx.Client(timeout=timeout, headers={"User-Agent": "LocalAI-Studio"}) as hc:
            r = hc.get(_OPENROUTER_PUBLIC_MODELS_URL)
            if r.status_code != 200:
                return 0
            data = r.json().get("data") or []
        return ingest_public_api_models(data, persist=True)
    except Exception:
        return 0


def schedule_public_ctx_refresh_async(*, force: bool = False) -> None:
    """Refresh public API context metadata in the background when cache is missing or stale."""
    global _PUBLIC_REFRESHING
    with _CTX_LOCK:
        _ensure_public_cache_loaded_locked()
        if _PUBLIC_REFRESHING:
            return
        if not force and _PUBLIC_API_CTX_CACHE and (time.time() - _PUBLIC_CACHE_TS) < _PUBLIC_CTX_TTL_SEC:
            return
        _PUBLIC_REFRESHING = True

    def _bg() -> None:
        global _PUBLIC_REFRESHING
        try:
            refresh_public_api_context_catalog(force=force)
        finally:
            with _CTX_LOCK:
                _PUBLIC_REFRESHING = False

    threading.Thread(target=_bg, daemon=True, name="ctx-meta-refresh").start()


def lookup_api_context_window(raw_id: str, provider_id: str = "") -> int:
    """Look up an API model's real context window from dynamically fetched catalog metadata (zero hardcoding)."""
    rid = str(raw_id or "").strip().lower()
    if not rid:
        return 0
    prov = str(provider_id or "").strip().lower()
    candidates: list[str] = []
    if prov and "/" not in rid:
        prov_alias = "google" if prov == "gemini" else ("x-ai" if prov == "xai" else prov)
        candidates.append(f"{prov_alias}/{rid}")
    candidates.append(rid)
    no_tag = rid.split(":", 1)[0]
    if no_tag != rid:
        candidates.append(no_tag)
    if "/" in rid:
        short = rid.split("/", 1)[1]
        candidates.append(short)
        candidates.append(short.split(":", 1)[0])
    # Expand common dot/hyphen variations (e.g., claude-sonnet-4-5 <-> claude-sonnet-4.5) and date suffixes
    expanded: list[str] = []
    for c in candidates:
        expanded.append(c)
        c_nodate = _DATE_SUFFIX_RE.sub("", c)
        if c_nodate != c:
            expanded.append(c_nodate)
        c_dot = re.sub(r"(\d)-(\d)(?=-|$)", r"\1.\2", c_nodate)
        if c_dot != c_nodate:
            expanded.append(c_dot)
        c_dash = re.sub(r"(\d)\.(\d)(?=-|$)", r"\1-\2", c_nodate)
        if c_dash != c_nodate:
            expanded.append(c_dash)
    with _CTX_LOCK:
        _ensure_public_cache_loaded_locked()
        for key in expanded:
            if key in _PUBLIC_API_CTX_CACHE:
                return _PUBLIC_API_CTX_CACHE[key]
    return 0


def register_context_window(model_id: str, ctx_size: int) -> None:
    """Store a discovered real context window for immediate reuse across usage tracking."""
    mid = str(model_id or "").strip().lower()
    n = _normalize_ctx(ctx_size)
    if not mid or not n:
        return
    with _CTX_LOCK:
        _DYNAMIC_CTX_CACHE[mid] = n
        if "::" not in mid:
            _DYNAMIC_CTX_CACHE[f"local::{mid}"] = n


def register_models_context(models: list[dict[str, Any]]) -> None:
    """Bulk-register context windows from provider/local catalog model dicts."""
    if not models:
        return
    with _CTX_LOCK:
        for m in models:
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "").strip().lower()
            n = extract_context_window_from_meta(m)
            if mid and n:
                _DYNAMIC_CTX_CACHE[mid] = n
                if "::" not in mid:
                    _DYNAMIC_CTX_CACHE[f"local::{mid}"] = n


def clear_dynamic_context_cache() -> None:
    """Clear in-memory context caches (primarily for deterministic unit tests)."""
    global _PUBLIC_CACHE_LOADED, _PUBLIC_CACHE_TS
    with _CTX_LOCK:
        _DYNAMIC_CTX_CACHE.clear()
        _PUBLIC_API_CTX_CACHE.clear()
        _PUBLIC_CACHE_LOADED = False
        _PUBLIC_CACHE_TS = 0.0


def _read_preset_context_window(model_id: str, preset_file: Path | None = None) -> int:
    pf = preset_file or core_paths.PRESET_FILE
    if not pf.is_file():
        return 0
    try:
        cp = configparser.ConfigParser()
        cp.optionxform = str
        cp.read(str(pf), encoding="utf-8")
        default_ctx = _normalize_ctx(cp.get("*", "ctx-size", fallback="")) if cp.has_section("*") else 0
        target_sec = ""
        low_mid = model_id.strip().lower()
        for sec in cp.sections():
            if sec != "*" and sec.strip().lower() == low_mid:
                target_sec = sec
                break
        if target_sec:
            sec_ctx = _normalize_ctx(cp.get(target_sec, "ctx-size", fallback=""))
            if sec_ctx:
                return sec_ctx
            if default_ctx:
                return default_ctx
            model_path_s = str(cp.get(target_sec, "model", fallback="") or "").strip()
            if model_path_s:
                from core import model_hub as hub_mod
                return _normalize_ctx(hub_mod.read_gguf_context_length(Path(model_path_s)))
        return 0
    except Exception:
        return 0


def resolve_local_llama_context(
    model_id: str,
    *,
    base_url: str = "http://127.0.0.1:8080/v1",
    preset_file: Path | None = None,
    allow_http: bool = True,
) -> int:
    """Auto-resolve a local llama-server model's context window from live /models, preset INI, or GGUF header."""
    _prov, raw_mid = _split_model_id(model_id)
    if not raw_mid:
        return 0
    if allow_http and base_url:
        root = base_url.rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3]
        try:
            import httpx
            with httpx.Client(timeout=0.6) as hc:
                r = hc.get(f"{root}/models")
                if r.status_code == 200:
                    for item in r.json().get("data") or []:
                        if str(item.get("id") or "").strip().lower() == raw_mid.lower():
                            ctx = extract_context_window_from_meta(item)
                            if ctx:
                                register_context_window(raw_mid, ctx)
                                return ctx
        except Exception:
            pass
    preset_ctx = _read_preset_context_window(raw_mid, preset_file=preset_file)
    if preset_ctx:
        return preset_ctx
    try:
        from core import model_hub as hub_mod
        for m in hub_mod.list_installed_models(preset_file=preset_file):
            if str(m.get("id") or "").strip().lower() == raw_mid.lower():
                ctx = _normalize_ctx(m.get("ctx_size") or m.get("train_ctx"))
                if ctx:
                    return ctx
    except Exception:
        pass
    return 0


def get_context_window(model_id: str, override_ctx: int = 0) -> int:
    """Automatically resolve a model's context window from live metadata, presets, GGUF headers, or cached API catalogs."""
    ov = _normalize_ctx(override_ctx)
    if ov:
        return ov
    mid = str(model_id or "").strip()
    if not mid:
        return DEFAULT_CONTEXT_WINDOW
    prov, raw_mid = _split_model_id(mid)
    low_full = mid.lower()
    low_raw = raw_mid.lower()
    with _CTX_LOCK:
        cached = _DYNAMIC_CTX_CACHE.get(low_full) or (_DYNAMIC_CTX_CACHE.get(low_raw) if prov == "local" else 0)
    if cached:
        return cached
    if prov == "local":
        local_ctx = resolve_local_llama_context(raw_mid, allow_http=False)
        if local_ctx:
            register_context_window(raw_mid, local_ctx)
            return local_ctx
    api_ctx = lookup_api_context_window(raw_mid, "" if prov == "local" else prov)
    if api_ctx:
        return api_ctx
    return DEFAULT_CONTEXT_WINDOW


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    chars = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            for part in c:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    chars += len(str(part.get("text") or ""))
                elif part.get("type") == "image_url":
                    chars += 3800
        else:
            chars += len(str(c or ""))
        if m.get("tool_calls"):
            chars += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return max(0, int(chars / 3.6))


@dataclass
class UsageTracker:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    last_prompt_tokens: int = 0
    estimated_cost_usd: float = 0.0
    last_prompt_baseline_tokens: int = -1

    def add(
        self,
        *,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cached_tokens: int = 0,
        input_cost_per_m: float = 0.0,
        output_cost_per_m: float = 0.0,
        baseline_tokens: int = -1,
    ) -> None:
        pt = max(0, int(prompt_tokens or 0))
        ct = max(0, int(completion_tokens or 0))
        cht = max(0, int(cached_tokens or 0))
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.cached_tokens += cht
        if pt > 0:
            self.last_prompt_tokens = pt
            self.last_prompt_baseline_tokens = int(baseline_tokens) if baseline_tokens >= 0 else -1
        billable_in = max(0, pt - cht) + cht * 0.1
        self.estimated_cost_usd += (billable_in * input_cost_per_m + ct * output_cost_per_m) / 1_000_000.0

    def invalidate_prompt_estimate(self) -> None:
        """Clear stale prompt count after revert/compaction while keeping cumulative session totals."""
        self.last_prompt_tokens = 0
        self.last_prompt_baseline_tokens = -1

    def to_disk(self) -> dict[str, Any]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cached_tokens": self.cached_tokens,
            "last_prompt_tokens": self.last_prompt_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "last_prompt_baseline_tokens": self.last_prompt_baseline_tokens,
        }

    @classmethod
    def from_disk(cls, raw: Any) -> "UsageTracker":
        if not isinstance(raw, dict):
            return cls()
        try:
            bl_raw = raw.get("last_prompt_baseline_tokens", -1)
            bl = int(bl_raw) if bl_raw is not None else -1
            return cls(
                prompt_tokens=max(0, int(raw.get("prompt_tokens") or 0)),
                completion_tokens=max(0, int(raw.get("completion_tokens") or 0)),
                cached_tokens=max(0, int(raw.get("cached_tokens") or 0)),
                last_prompt_tokens=max(0, int(raw.get("last_prompt_tokens") or 0)),
                estimated_cost_usd=max(0.0, float(raw.get("estimated_cost_usd") or 0.0)),
                last_prompt_baseline_tokens=bl if bl >= 0 else -1,
            )
        except Exception:
            return cls()

    def to_dict(self, *, messages: list[dict[str, Any]] | None = None, model_id: str = "", context_window: int = 0) -> dict[str, Any]:
        ctx = get_context_window(model_id, context_window)
        sys_msgs = [m for m in (messages or []) if m.get("role") == "system"]
        chat_msgs = [m for m in (messages or []) if m.get("role") != "system"]
        sys_tok = estimate_tokens(sys_msgs) if sys_msgs else 0
        chat_tok = estimate_tokens(chat_msgs) if chat_msgs else 0
        cur_est = estimate_tokens(messages) if messages else 0
        user_turns = sum(1 for m in chat_msgs if m.get("role") == "user")
        if self.last_prompt_tokens <= 0:
            used = cur_est
            is_estimated = True
        elif messages is not None and self.last_prompt_baseline_tokens >= 0:
            delta = cur_est - self.last_prompt_baseline_tokens
            used = max(0, self.last_prompt_tokens + delta)
            is_estimated = delta != 0
        else:
            used = self.last_prompt_tokens
            is_estimated = False
        remaining = max(0, ctx - used)
        pct = min(100.0, round((used / max(1, ctx)) * 100.0, 1))
        return {
            "model_id": str(model_id or ""),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cached_tokens": self.cached_tokens,
            "last_prompt_tokens": used,
            "system_tokens": sys_tok,
            "conversation_tokens": chat_tok,
            "remaining_tokens": remaining,
            "message_count": len(chat_msgs),
            "user_turns": user_turns,
            "can_compact": user_turns > 3,
            "is_estimated": is_estimated,
            "context_window": ctx,
            "context_pct": pct,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
        }

    def reset(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cached_tokens = 0
        self.last_prompt_tokens = 0
        self.estimated_cost_usd = 0.0
        self.last_prompt_baseline_tokens = -1


def build_deterministic_summary(messages: list[dict[str, Any]]) -> str:
    """Fast lossless-oriented structural summary used as fallback or offline /compact."""
    user_goals: list[str] = []
    touched_files: list[str] = []
    key_notes: list[str] = []
    for m in messages:
        role = m.get("role")
        if role == "user":
            c = m.get("content")
            txt = " ".join(str(p.get("text", "")) for p in c if isinstance(p, dict)) if isinstance(c, list) else str(c or "")
            txt = re.sub(r"\s+", " ", txt).strip()
            if txt and not txt.startswith("[Sistem Uyarısı") and not txt.startswith("[Ana Görev"):
                user_goals.append(txt[:220])
        elif role == "assistant":
            for tc in m.get("tool_calls") or []:
                fn = (tc.get("function") or {})
                name = str(fn.get("name") or "")
                if name in ("edit_file", "write_file"):
                    raw_args = str(fn.get("arguments") or "")
                    pm = re.search(r'"path"\s*:\s*"([^"]+)"', raw_args)
                    if pm and pm.group(1) not in touched_files:
                        touched_files.append(pm.group(1))
            txt = re.sub(r"\s+", " ", str(m.get("content") or "")).strip()
            if len(txt) > 25:
                key_notes.append(txt[:220])
    parts: list[str] = ["[Önceki Oturum Özeti — Bağlam Sıkıştırıldı]"]
    if user_goals:
        parts.append("- Kullanıcı Talepleri: " + " | ".join(user_goals[-5:]))
    if touched_files:
        parts.append("- Değiştirilen Dosyalar: " + ", ".join(touched_files[-16:]))
    if key_notes:
        parts.append("- Önceki Kararlar/Sonuçlar: " + " | ".join(key_notes[-4:]))
    return "\n".join(parts)


def smart_compact_messages(
    messages: list[dict[str, Any]],
    *,
    keep_recent_user_turns: int = 3,
    summarizer: Any = None,
) -> tuple[bool, str]:
    """Summarize older turns while keeping system prompt and the most recent user turns intact."""
    if not messages:
        return False, "Sıkıştırılacak mesaj yok."
    has_sys = messages[0].get("role") == "system"
    start_idx = 1 if has_sys else 0
    user_positions = [i for i, m in enumerate(messages) if i >= start_idx and m.get("role") == "user"]
    if len(user_positions) <= keep_recent_user_turns:
        return False, "Mesaj geçmişi henüz yeterince uzun değil."

    cut = user_positions[-keep_recent_user_turns]
    old_slice = messages[start_idx:cut]
    if not old_slice:
        return False, "Sıkıştırılacak eski tur bulunamadı."

    summary_text = ""
    if callable(summarizer):
        try:
            transcript_parts: list[str] = []
            for m in old_slice[-40:]:
                r = m.get("role", "")
                c = m.get("content")
                if isinstance(c, list):
                    c = " ".join(str(p.get("text", "")) for p in c if isinstance(p, dict) and p.get("type") == "text")
                txt = str(c or "").strip()
                if txt:
                    transcript_parts.append(f"{r.upper()}: {txt[:900]}")
            prompt = (
                "Aşağıdaki ajan konuşmasının teknik ve kayıpsız bir özetini çıkar. "
                "Mutlaka şunları madde madde koru: (1) Ana hedef, (2) İncelenen/değiştirilen dosya yolları ve önemli satırlar, "
                "(3) Alınan kararlar ve doğrulama sonuçları, (4) Açık kalan hatalar/adımlar.\n\n"
                + "\n".join(transcript_parts)[:18000]
            )
            gen = summarizer(prompt)
            if isinstance(gen, str) and gen.strip():
                summary_text = "[Önceki Oturum Özeti — LLM Sıkıştırması]\n" + gen.strip()[:3500]
        except Exception:
            summary_text = ""

    if not summary_text:
        summary_text = build_deterministic_summary(old_slice)

    before_tok = estimate_tokens(messages)
    new_tail = messages[cut:]
    rebuilt = ([messages[0]] if has_sys else []) + [{"role": "user", "content": summary_text}] + new_tail
    messages[:] = rebuilt
    after_tok = estimate_tokens(messages)
    return True, f"Bağlam sıkıştırıldı (~{before_tok:,} → ~{after_tok:,} token)."
