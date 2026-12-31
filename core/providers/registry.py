"""Unified provider registry, local engine auto-discovery, and client factory."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from core import context_manager as cm_mod, paths as core_paths, secret_store as ss
from core.providers.anthropic_provider import AnthropicAdapter
from core.providers.base import ModelInfo, split_qualified_model
from core.providers.gemini_provider import GeminiAdapter
from core.providers.openai_compat import OpenAICompatAdapter

PROVIDERS_CONFIG_FILE = core_paths.CONFIG_DIR / "providers.json"

BUILTIN_PROVIDERS: dict[str, dict[str, Any]] = {
    "local": {
        "name": "Yerel (llama-server)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:8080/v1",
        "requires_key": False,
        "is_local": True,
        "supports_oauth": False,
    },
    "openrouter": {
        "name": "OpenRouter",
        "kind": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": True,
        "curated_models": [
            ModelInfo("openrouter::anthropic/claude-sonnet-4.5", "anthropic/claude-sonnet-4.5", "openrouter", "Claude Sonnet 4.5", 200_000, vision=True, thinking=True, input_cost_per_m=3.0, output_cost_per_m=15.0),
            ModelInfo("openrouter::openai/gpt-5", "openai/gpt-5", "openrouter", "GPT-5", 400_000, vision=True, thinking=True, input_cost_per_m=1.25, output_cost_per_m=10.0),
            ModelInfo("openrouter::google/gemini-2.5-pro", "google/gemini-2.5-pro", "openrouter", "Gemini 2.5 Pro", 1_000_000, vision=True, thinking=True, input_cost_per_m=1.25, output_cost_per_m=10.0),
            ModelInfo("openrouter::deepseek/deepseek-chat-v3-0324", "deepseek/deepseek-chat-v3-0324", "openrouter", "DeepSeek V3", 128_000, vision=False, thinking=False, input_cost_per_m=0.25, output_cost_per_m=0.88),
        ],
    },
    "anthropic": {
        "name": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1/messages",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": False,
        "curated_models": [
            ModelInfo("anthropic::claude-sonnet-4-5", "claude-sonnet-4-5", "anthropic", "Claude Sonnet 4.5", 200_000, vision=True, thinking=True, input_cost_per_m=3.0, output_cost_per_m=15.0),
            ModelInfo("anthropic::claude-opus-4-1", "claude-opus-4-1", "anthropic", "Claude Opus 4.1", 200_000, vision=True, thinking=True, input_cost_per_m=15.0, output_cost_per_m=75.0),
            ModelInfo("anthropic::claude-3-5-haiku-latest", "claude-3-5-haiku-latest", "anthropic", "Claude Haiku 3.5", 200_000, vision=True, thinking=False, input_cost_per_m=0.8, output_cost_per_m=4.0),
        ],
    },
    "openai": {
        "name": "OpenAI (GPT)",
        "kind": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": False,
        "curated_models": [
            ModelInfo("openai::gpt-5", "gpt-5", "openai", "GPT-5", 400_000, vision=True, thinking=True, input_cost_per_m=1.25, output_cost_per_m=10.0),
            ModelInfo("openai::gpt-4.1", "gpt-4.1", "openai", "GPT-4.1", 1_000_000, vision=True, thinking=False, input_cost_per_m=2.0, output_cost_per_m=8.0),
            ModelInfo("openai::o3", "o3", "openai", "o3 Reasoning", 200_000, vision=True, thinking=True, input_cost_per_m=2.0, output_cost_per_m=8.0),
        ],
    },
    "gemini": {
        "name": "Google Gemini",
        "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": False,
        "curated_models": [
            ModelInfo("gemini::gemini-2.5-pro", "gemini-2.5-pro", "gemini", "Gemini 2.5 Pro", 1_000_000, vision=True, thinking=True, input_cost_per_m=1.25, output_cost_per_m=10.0),
            ModelInfo("gemini::gemini-2.5-flash", "gemini-2.5-flash", "gemini", "Gemini 2.5 Flash", 1_000_000, vision=True, thinking=True, input_cost_per_m=0.3, output_cost_per_m=2.5),
        ],
    },
    "deepseek": {
        "name": "DeepSeek",
        "kind": "openai_compat",
        "base_url": "https://api.deepseek.com/v1",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": False,
        "curated_models": [
            ModelInfo("deepseek::deepseek-chat", "deepseek-chat", "deepseek", "DeepSeek Chat V3", 128_000, vision=False, thinking=False, input_cost_per_m=0.27, output_cost_per_m=1.10),
            ModelInfo("deepseek::deepseek-reasoner", "deepseek-reasoner", "deepseek", "DeepSeek R1", 128_000, vision=False, thinking=True, input_cost_per_m=0.55, output_cost_per_m=2.19),
        ],
    },
    "groq": {
        "name": "Groq",
        "kind": "openai_compat",
        "base_url": "https://api.groq.com/openai/v1",
        "requires_key": True,
        "is_local": False,
        "supports_oauth": False,
        "curated_models": [
            ModelInfo("groq::openai/gpt-oss-120b", "openai/gpt-oss-120b", "groq", "GPT-OSS 120B (Groq)", 131_072, vision=False, thinking=False),
            ModelInfo("groq::qwen/qwen3.8-27b", "qwen/qwen3.8-27b", "groq", "Qwen 3.8 27B (Groq)", 131_072, vision=False, thinking=False),
            ModelInfo("groq::openai/gpt-oss-20b", "openai/gpt-oss-20b", "groq", "GPT-OSS 20B Hızlı (Groq)", 131_072, vision=False, thinking=False),
        ],
    },
    "ollama": {
        "name": "Ollama (Yerel)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:11434/v1",
        "requires_key": False,
        "is_local": True,
        "supports_oauth": False,
    },
    "lmstudio": {
        "name": "LM Studio (Yerel)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:1234/v1",
        "requires_key": False,
        "is_local": True,
        "supports_oauth": False,
    },
    "custom": {
        "name": "Özel OpenAI-Uyumlu API",
        "kind": "openai_compat",
        "base_url": "",
        "requires_key": False,
        "is_local": False,
        "supports_oauth": False,
    },
}


class ProviderRegistry:
    """Manages provider metadata (non-secret JSON), OS-encrypted keys, discovery, and client adapters."""

    def __init__(self, *, config_path: Path | None = None, store: ss.SecretStore | None = None) -> None:
        self.config_path = config_path or PROVIDERS_CONFIG_FILE
        self.store = store or ss.DEFAULT_STORE
        self._cfg: dict[str, Any] = self._load_cfg()
        self._live_models_cache: dict[str, tuple[float, list[ModelInfo]]] = {}
        self._live_errors: dict[str, str] = {}
        self._live_fetched_at: dict[str, float] = {}
        self._live_refreshing: set[str] = set()
        self._live_lock = threading.Lock()

    def _load_cfg(self) -> dict[str, Any]:
        if self.config_path.is_file():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except Exception:
                pass
        return {"providers": {}, "default_provider": "local"}

    def _save_cfg(self) -> None:
        core_paths.atomic_write_json(self.config_path, self._cfg)

    def _secret_key(self, provider_id: str) -> str:
        return f"provider:{provider_id}:api_key"

    def get_provider_entry(self, provider_id: str) -> dict[str, Any]:
        base = dict(BUILTIN_PROVIDERS.get(provider_id) or {})
        user = dict((self._cfg.get("providers") or {}).get(provider_id) or {})
        merged = {**base, **user}
        merged["id"] = provider_id
        merged["has_key"] = bool(self.store.get_secret(self._secret_key(provider_id)))
        merged["enabled"] = bool(user.get("enabled", provider_id == "local"))
        merged["base_url"] = str(user.get("base_url") or base.get("base_url") or "")
        return merged

    def list_providers(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for pid in BUILTIN_PROVIDERS:
            entry = self.get_provider_entry(pid)
            key_val = self.store.get_secret(self._secret_key(pid))
            with self._live_lock:
                cached = self._live_models_cache.get(pid)
                err_txt = self._live_errors.get(pid, "")
            _en, favs, customs = self._get_model_prefs(pid)
            out.append({
                "id": pid,
                "name": entry.get("name", pid),
                "kind": entry.get("kind", "openai_compat"),
                "base_url": entry["base_url"],
                "requires_key": bool(entry.get("requires_key", True)),
                "is_local": bool(entry.get("is_local", False)),
                "supports_oauth": bool(entry.get("supports_oauth", False)),
                "enabled": entry["enabled"],
                "connected": entry["enabled"] and (not entry.get("requires_key") or bool(key_val)),
                "has_key": bool(key_val),
                "key_masked": ss.mask_secret(key_val),
                "model_count": len(cached[1]) if cached is not None else len(entry.get("curated_models") or []),
                "favorite_count": len(favs),
                "custom_models": customs,
                "catalog_error": err_txt,
            })
        return out

    def connect(
        self,
        provider_id: str,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        custom_model: str | None = None,
    ) -> dict[str, Any]:
        if provider_id not in BUILTIN_PROVIDERS:
            raise ValueError(f"Bilinmeyen sağlayıcı: {provider_id}")
        provs = self._cfg.setdefault("providers", {})
        cur = dict(provs.get(provider_id) or {})
        cur["enabled"] = True
        if base_url is not None and base_url.strip():
            cur["base_url"] = base_url.strip().rstrip("/")
        if custom_model is not None and custom_model.strip():
            models = list(cur.get("custom_models") or [])
            if custom_model.strip() not in models:
                models.append(custom_model.strip())
            cur["custom_models"] = models
        provs[provider_id] = cur
        if api_key is not None and api_key.strip():
            self.store.set_secret(self._secret_key(provider_id), api_key.strip())
        self._save_cfg()
        with self._live_lock:
            self._live_models_cache.pop(provider_id, None)
            self._live_errors.pop(provider_id, None)
        return self.get_provider_entry(provider_id)

    def disconnect(self, provider_id: str) -> None:
        self.store.delete_secret(self._secret_key(provider_id))
        provs = self._cfg.setdefault("providers", {})
        if provider_id in provs:
            provs[provider_id]["enabled"] = False
            self._save_cfg()
        with self._live_lock:
            self._live_models_cache.pop(provider_id, None)
            self._live_errors.pop(provider_id, None)

    def _get_model_prefs(self, provider_id: str) -> tuple[list[str] | None, list[str], list[str]]:
        """Return (enabled_models_or_None, favorite_models, custom_models) as raw model IDs."""
        user = (self._cfg.get("providers") or {}).get(provider_id) or {}
        en_raw = user.get("enabled_models")
        enabled = [str(x) for x in en_raw if str(x).strip()] if isinstance(en_raw, list) else None
        favs = [str(x) for x in (user.get("favorite_models") or []) if str(x).strip()]
        customs = [str(x) for x in (user.get("custom_models") or []) if str(x).strip()]
        return enabled, favs, customs

    def update_model_prefs(
        self,
        provider_id: str,
        *,
        toggle_enabled: str | None = None,
        enabled_value: bool | None = None,
        toggle_favorite: str | None = None,
        set_enabled: list[str] | None = None,
        enable_all: bool = False,
        reset_enabled: bool = False,
        add_custom: str | None = None,
        remove_custom: str | None = None,
    ) -> dict[str, Any]:
        if provider_id not in BUILTIN_PROVIDERS:
            raise ValueError(f"Bilinmeyen sağlayıcı: {provider_id}")
        provs = self._cfg.setdefault("providers", {})
        cur = dict(provs.get(provider_id) or {})

        def _strip(mid: str) -> str:
            _p, raw = split_qualified_model(mid)
            return raw.strip()

        customs = [_strip(x) for x in (cur.get("custom_models") or []) if str(x).strip()]
        favs = [_strip(x) for x in (cur.get("favorite_models") or []) if str(x).strip()]
        enabled_list = [_strip(x) for x in cur["enabled_models"]] if isinstance(cur.get("enabled_models"), list) else None

        if add_custom and add_custom.strip():
            cid = _strip(add_custom)
            if cid and cid not in customs:
                customs.append(cid)
            if enabled_list is not None and cid not in enabled_list:
                enabled_list.append(cid)
            cur["enabled"] = True

        if remove_custom and remove_custom.strip():
            cid = _strip(remove_custom)
            customs = [x for x in customs if x != cid]
            favs = [x for x in favs if x != cid]
            if enabled_list is not None:
                enabled_list = [x for x in enabled_list if x != cid]

        if reset_enabled:
            enabled_list = None
        elif enable_all:
            catalog = self._fetch_live_models_sync(provider_id, self.get_provider_entry(provider_id), BUILTIN_PROVIDERS[provider_id], cache_only=True)
            enabled_list = list(dict.fromkeys([m.raw_id for m in catalog] + customs))
        elif set_enabled is not None:
            enabled_list = list(dict.fromkeys(_strip(x) for x in set_enabled if _strip(x)))

        if toggle_enabled and toggle_enabled.strip():
            tid = _strip(toggle_enabled)
            if enabled_list is None:
                # Seed from current default dropdown list so toggling a single item is intuitive
                cur_defaults = self._default_dropdown_raw_ids(provider_id)
                enabled_list = list(cur_defaults)
            want = (tid not in enabled_list) if enabled_value is None else bool(enabled_value)
            if want:
                if tid not in enabled_list:
                    enabled_list.append(tid)
            else:
                enabled_list = [x for x in enabled_list if x != tid]

        if toggle_favorite and toggle_favorite.strip():
            fid = _strip(toggle_favorite)
            if fid in favs:
                favs = [x for x in favs if x != fid]
            else:
                favs.append(fid)
                if enabled_list is not None and fid not in enabled_list:
                    enabled_list.append(fid)

        cur["custom_models"] = list(dict.fromkeys(customs))
        cur["favorite_models"] = list(dict.fromkeys(favs))
        if enabled_list is None:
            cur.pop("enabled_models", None)
        else:
            cur["enabled_models"] = list(dict.fromkeys(enabled_list))
        provs[provider_id] = cur
        self._save_cfg()
        # Keep in-memory cache immediately consistent when custom models change
        if add_custom or remove_custom:
            with self._live_lock:
                cached = self._live_models_cache.get(provider_id)
                if cached is not None:
                    exp, clist = cached
                    cset = set(cur["custom_models"])
                    updated = [m for m in clist if not (m.extra.get("is_custom") and m.raw_id not in cset)]
                    seen_c = {m.raw_id for m in updated}
                    spec_p = BUILTIN_PROVIDERS.get(provider_id) or {}
                    for cm_id in cur["custom_models"]:
                        if cm_id not in seen_c:
                            updated.append(self._infer_model_info(
                                provider_id, cm_id, label=cm_id,
                                is_local=bool(spec_p.get("is_local", False)),
                                extra={"is_custom": True},
                            ))
                            seen_c.add(cm_id)
                    self._live_models_cache[provider_id] = (exp, updated)
        return {
            "provider_id": provider_id,
            "enabled_models": enabled_list,
            "favorite_models": cur["favorite_models"],
            "custom_models": cur["custom_models"],
        }

    def _default_dropdown_raw_ids(self, provider_id: str) -> list[str]:
        spec = BUILTIN_PROVIDERS.get(provider_id) or {}
        _en, favs, customs = self._get_model_prefs(provider_id)
        with self._live_lock:
            cached = self._live_models_cache.get(provider_id)
        live = list(cached[1]) if cached is not None else []
        curated = list(spec.get("curated_models") or [])
        # For huge multi-provider hubs like OpenRouter, default dropdown stays curated + favorites + custom until user toggles more
        if provider_id == "openrouter" and len(live) > 40:
            ids = [m.raw_id for m in curated] + favs + customs
            return list(dict.fromkeys(ids))
        if live:
            ids = [m.raw_id for m in live] + favs + customs
            return list(dict.fromkeys(ids))
        return list(dict.fromkeys([m.raw_id for m in curated] + favs + customs))

    def is_local_llama_model(self, model_id: str) -> bool:
        prov, _raw = split_qualified_model(model_id)
        return prov == "local"

    def discover_local_engines(self) -> dict[str, Any]:
        """Probe Ollama (:11434) and LM Studio (:1234) without starting anything."""
        found: dict[str, Any] = {}
        for pid, probe_url in (
            ("ollama", "http://127.0.0.1:11434/api/tags"),
            ("lmstudio", "http://127.0.0.1:1234/v1/models"),
        ):
            try:
                with httpx.Client(timeout=1.5) as hc:
                    r = hc.get(probe_url)
                    if r.status_code == 200:
                        data = r.json()
                        if pid == "ollama":
                            models = [str(m.get("name") or "") for m in (data.get("models") or []) if m.get("name")]
                        else:
                            models = [str(m.get("id") or "") for m in (data.get("data") or []) if m.get("id")]
                        found[pid] = {"online": True, "models": models}
                        continue
            except Exception:
                pass
            found[pid] = {"online": False, "models": []}
        return found

    def _infer_model_info(
        self,
        provider_id: str,
        raw_id: str,
        *,
        label: str = "",
        context_window: int = 0,
        vision: bool | None = None,
        thinking: bool | None = None,
        tools: bool = True,
        input_cost: float = 0.0,
        output_cost: float = 0.0,
        is_local: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> ModelInfo:
        low = raw_id.lower()
        if context_window <= 0:
            context_window = cm_mod.lookup_api_context_window(raw_id, provider_id) or cm_mod.DEFAULT_CONTEXT_WINDOW
        if vision is None:
            vision = any(
                k in low
                for k in (
                    "vision", "vl", "llava", "pixtral", "gpt-4o", "gpt-4.1", "gpt-5",
                    "claude-3", "claude-4", "claude-sonnet-4", "claude-opus-4", "claude-haiku-4",
                    "gemini", "gemma-3", "o3", "o4-mini", "scout", "maverick", "qwen2.5-vl", "qwen3-vl",
                )
            ) and "mini-audio" not in low
        if thinking is None:
            thinking = any(
                k in low
                for k in (
                    "reasoner", "r1", "qwq", "thinking", "o1", "o3", "o4",
                    "gpt-5", "sonnet-4", "opus-4", "3-7-sonnet", "gemini-2.5", "gemini-3",
                )
            ) and "non-reasoning" not in low
        return ModelInfo(
            id=f"{provider_id}::{raw_id}",
            raw_id=raw_id,
            provider=provider_id,
            label=label or raw_id,
            context_window=context_window,
            vision=bool(vision),
            thinking=bool(thinking),
            tools=bool(tools),
            is_local=is_local,
            input_cost_per_m=round(max(0.0, float(input_cost or 0.0)), 4),
            output_cost_per_m=round(max(0.0, float(output_cost or 0.0)), 4),
            extra=dict(extra or {}),
        )

    def _parse_openrouter_models(self, raw_list: list[Any]) -> list[ModelInfo]:
        cm_mod.ingest_public_api_models(raw_list, persist=True)
        out: list[ModelInfo] = []
        for item in raw_list:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            mid = str(item["id"]).strip()
            pricing = item.get("pricing") or {}
            try:
                in_c = float(pricing.get("prompt") or 0.0) * 1_000_000.0
                out_c = float(pricing.get("completion") or 0.0) * 1_000_000.0
            except (TypeError, ValueError):
                in_c, out_c = 0.0, 0.0
            arch = item.get("architecture") or {}
            in_mods = [str(x).lower() for x in (arch.get("input_modalities") or [])]
            out_mods = [str(x).lower() for x in (arch.get("output_modalities") or [])]
            if out_mods and "text" not in out_mods:
                continue
            supp = [str(x).lower() for x in (item.get("supported_parameters") or [])]
            has_vis = ("image" in in_mods) if in_mods else None
            has_tools = ("tools" in supp) if supp else True
            has_think = ("reasoning" in supp or "include_reasoning" in supp) if supp else None
            ctx = cm_mod.extract_context_window_from_meta(item)
            is_free = (in_c <= 0.0 and out_c <= 0.0) or mid.endswith(":free")
            out.append(self._infer_model_info(
                "openrouter",
                mid,
                label=str(item.get("name") or mid),
                context_window=ctx,
                vision=has_vis,
                thinking=has_think,
                tools=has_tools,
                input_cost=in_c,
                output_cost=out_c,
                extra={"is_free": is_free},
            ))
        return out

    def _fetch_live_models_sync(
        self,
        provider_id: str,
        entry: dict[str, Any],
        spec: dict[str, Any],
        *,
        force_refresh: bool = False,
        cache_only: bool = False,
    ) -> list[ModelInfo]:
        now = time.monotonic()
        with self._live_lock:
            cached = self._live_models_cache.get(provider_id)
        if cache_only:
            if cached is not None:
                return list(cached[1])
            return list(spec.get("curated_models") or [])
        if not force_refresh and cached is not None and now < cached[0]:
            return list(cached[1])

        ttl = 60.0 if spec.get("is_local") else 600.0
        models: list[ModelInfo] = []
        err_msg = ""
        api_key = self.store.get_secret(self._secret_key(provider_id))
        kind = str(entry.get("kind") or "openai_compat")
        timeout = 0.9 if spec.get("is_local") else (8.0 if force_refresh else 4.5)

        if entry.get("base_url") and (not entry.get("requires_key") or api_key):
            try:
                if kind == "anthropic":
                    with httpx.Client(timeout=timeout) as hc:
                        r = hc.get(
                            "https://api.anthropic.com/v1/models?limit=100",
                            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                        )
                        if r.status_code >= 400:
                            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]}")
                        data = r.json().get("data") or []
                        curated_map = {m.raw_id: m for m in (spec.get("curated_models") or [])}
                        for item in data:
                            if not isinstance(item, dict) or not item.get("id"):
                                continue
                            rid = str(item["id"]).strip()
                            cm = curated_map.get(rid)
                            live_ctx = cm_mod.extract_context_window_from_meta(item)
                            if live_ctx <= 0:
                                live_ctx = cm_mod.lookup_api_context_window(rid, provider_id)
                            if live_ctx <= 0:
                                cm_mod.refresh_public_api_context_catalog(force=False)
                                live_ctx = cm_mod.lookup_api_context_window(rid, provider_id)
                            models.append(self._infer_model_info(
                                provider_id,
                                rid,
                                label=str(item.get("display_name") or (cm.label if cm else rid)),
                                context_window=live_ctx or (cm.context_window if cm else 0),
                                vision=True,
                                thinking=cm.thinking if cm else None,
                                input_cost=cm.input_cost_per_m if cm else 0.0,
                                output_cost=cm.output_cost_per_m if cm else 0.0,
                            ))
                elif kind == "gemini":
                    with httpx.Client(timeout=timeout) as hc:
                        r = hc.get(f"{entry['base_url'].rstrip('/')}/models?key={api_key}&pageSize=100")
                        if r.status_code >= 400:
                            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]}")
                        raw_items = r.json().get("models") or []
                        skip_gem = ("embedding", "imagen", "veo", "aqa", "tts", "robotics", "computer-use")
                        for item in raw_items:
                            if not isinstance(item, dict) or not item.get("name"):
                                continue
                            methods = [str(x) for x in (item.get("supportedGenerationMethods") or [])]
                            if methods and "generateContent" not in methods:
                                continue
                            rid = str(item["name"]).removeprefix("models/").strip()
                            if not rid or any(s in rid.lower() for s in skip_gem):
                                continue
                            models.append(self._infer_model_info(
                                provider_id,
                                rid,
                                label=str(item.get("displayName") or rid),
                                context_window=cm_mod.extract_context_window_from_meta(item) or cm_mod.lookup_api_context_window(rid, "gemini"),
                                vision=True,
                            ))
                else:
                    adapter = self._build_openai_compat(provider_id, entry, timeout=timeout)
                    raw_list = adapter.list_models(timeout=timeout)
                    if provider_id == "openrouter":
                        models = self._parse_openrouter_models(raw_list)
                    else:
                        skip_groq = ("whisper", "orpheus", "prompt-guard", "safeguard", "playai", "distil-whisper", "-tts")
                        skip_openai = (
                            "whisper", "tts-", "dall-e", "gpt-image", "text-embedding", "omni-moderation",
                            "embedding", "moderation", "babbage", "davinci", "curie", "ada",
                            "sora", "realtime", "audio-preview", "transcribe", "codex-mini",
                        )
                        curated_map = {m.raw_id: m for m in (spec.get("curated_models") or [])}
                        tried_public_refresh = False
                        ollama_root = str(entry.get("base_url") or "").rstrip("/")
                        if ollama_root.endswith("/v1"):
                            ollama_root = ollama_root[:-3]
                        for item in raw_list:
                            if not isinstance(item, dict) or not item.get("id"):
                                continue
                            rid = str(item["id"]).strip()
                            low = rid.lower()
                            if provider_id == "groq" and any(sk in low for sk in skip_groq):
                                continue
                            if provider_id == "openai" and any(sk in low for sk in skip_openai):
                                continue
                            cm = curated_map.get(rid)
                            ctx = cm_mod.extract_context_window_from_meta(item)
                            if ctx <= 0 and provider_id == "ollama" and ollama_root:
                                try:
                                    with httpx.Client(timeout=0.7) as ohc:
                                        sr = ohc.post(f"{ollama_root}/api/show", json={"model": rid})
                                        if sr.status_code == 200:
                                            ctx = cm_mod.extract_context_window_from_meta(sr.json())
                                except Exception:
                                    pass
                            if ctx <= 0 and not spec.get("is_local"):
                                ctx = cm_mod.lookup_api_context_window(rid, provider_id)
                                if ctx <= 0 and not tried_public_refresh:
                                    tried_public_refresh = True
                                    cm_mod.refresh_public_api_context_catalog(force=False)
                                    ctx = cm_mod.lookup_api_context_window(rid, provider_id)
                            if ctx <= 0 and cm is not None:
                                ctx = cm.context_window
                            models.append(self._infer_model_info(
                                provider_id,
                                rid,
                                label=cm.label if cm else rid,
                                context_window=ctx,
                                vision=cm.vision if cm else None,
                                thinking=cm.thinking if cm else None,
                                input_cost=cm.input_cost_per_m if cm else 0.0,
                                output_cost=cm.output_cost_per_m if cm else 0.0,
                                is_local=bool(spec.get("is_local", False)),
                            ))
                if not spec.get("is_local"):
                    models.sort(key=lambda m: (0 if m.thinking else 1, m.label.lower()))
            except Exception as exc:
                err_msg = str(exc)[:220]
                models = []

        # Fallback to curated models if API didn't return any (and keep short TTL when errored)
        if not models:
            models = list(spec.get("curated_models") or [])
            if err_msg:
                ttl = 45.0

        # Always merge manually added custom models
        seen = {m.raw_id for m in models}
        for cm_id in entry.get("custom_models") or []:
            cm_s = str(cm_id).strip()
            if cm_s and cm_s not in seen:
                models.append(self._infer_model_info(
                    provider_id,
                    cm_s,
                    label=cm_s,
                    is_local=bool(spec.get("is_local", False)),
                    extra={"is_custom": True},
                ))
                seen.add(cm_s)

        with self._live_lock:
            self._live_models_cache[provider_id] = (time.monotonic() + ttl, models)
            self._live_fetched_at[provider_id] = time.time()
            if err_msg:
                self._live_errors[provider_id] = err_msg
            else:
                self._live_errors.pop(provider_id, None)
        cm_mod.register_models_context([m.to_dict() for m in models])
        return models

    def _schedule_live_models_refresh(self, provider_id: str, entry: dict[str, Any], spec: dict[str, Any]) -> None:
        with self._live_lock:
            if provider_id in self._live_refreshing:
                return
            self._live_refreshing.add(provider_id)

        def _bg() -> None:
            try:
                self._fetch_live_models_sync(provider_id, entry, spec)
            finally:
                with self._live_lock:
                    self._live_refreshing.discard(provider_id)

        threading.Thread(target=_bg, daemon=True, name=f"prov-models-{provider_id}").start()

    def list_models_for_provider(
        self,
        provider_id: str,
        *,
        local_llama_models: list[dict[str, Any]] | None = None,
        non_blocking: bool = False,
        for_dropdown: bool = False,
        active_model_id: str = "",
    ) -> list[ModelInfo]:
        entry = self.get_provider_entry(provider_id)
        if not entry["enabled"]:
            return []
        if for_dropdown and entry.get("requires_key") and not entry.get("has_key"):
            return []
        if provider_id == "local":
            out: list[ModelInfo] = []
            for m in local_llama_models or []:
                mid = str(m.get("id") or "")
                if not mid:
                    continue
                out.append(ModelInfo(
                    id=mid,
                    raw_id=mid,
                    provider="local",
                    label=str(m.get("label") or mid),
                    context_window=int(m.get("context_window") or 65_536),
                    vision=bool(m.get("vision", False)),
                    thinking=bool(m.get("thinking", True)),
                    is_local=True,
                ))
            return out

        spec = BUILTIN_PROVIDERS.get(provider_id) or {}
        now = time.monotonic()
        with self._live_lock:
            cached = self._live_models_cache.get(provider_id)

        if cached is not None and now < cached[0]:
            all_models = list(cached[1])
        elif non_blocking:
            self._schedule_live_models_refresh(provider_id, entry, spec)
            if cached is not None:
                all_models = list(cached[1])
            else:
                all_models = list(spec.get("curated_models") or [])
        else:
            all_models = self._fetch_live_models_sync(provider_id, entry, spec)

        # Always reconcile user custom_models immediately (even on cache hits, zero HTTP delay)
        enabled_pref, favs, customs = self._get_model_prefs(provider_id)
        custom_set = set(customs)
        all_models = [m for m in all_models if not (m.extra.get("is_custom") and m.raw_id not in custom_set)]
        seen_raw = {m.raw_id for m in all_models}
        for cm_id in customs:
            if cm_id not in seen_raw:
                all_models.append(self._infer_model_info(
                    provider_id,
                    cm_id,
                    label=cm_id,
                    is_local=bool(spec.get("is_local", False)),
                    extra={"is_custom": True},
                ))
                seen_raw.add(cm_id)

        if not for_dropdown:
            return all_models

        act_prov, act_raw = split_qualified_model(active_model_id)
        keep_active = act_raw if (act_prov == provider_id and act_raw) else ""
        if enabled_pref is not None:
            allowed = set(enabled_pref) | set(favs) | set(customs)
            if keep_active:
                allowed.add(keep_active)
            filtered = [m for m in all_models if m.raw_id in allowed]
            return sorted(filtered, key=lambda m: (0 if m.raw_id in favs else 1, m.label.lower()))

        # For huge catalogs (OpenRouter 300+ models), keep dropdown focused until user picks more
        if provider_id == "openrouter" and len(all_models) > 40:
            allowed = {m.raw_id for m in (spec.get("curated_models") or [])} | set(favs) | set(customs)
            if keep_active:
                allowed.add(keep_active)
            filtered = [m for m in all_models if m.raw_id in allowed]
            return filtered if filtered else all_models[:12]

        return sorted(all_models, key=lambda m: (0 if m.raw_id in favs else 1, 0 if m.thinking else 1, m.label.lower()))

    def list_all_models(
        self,
        *,
        local_llama_models: list[dict[str, Any]] | None = None,
        non_blocking: bool = False,
        for_dropdown: bool = False,
        active_model_id: str = "",
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for pid in BUILTIN_PROVIDERS:
            _en, favs, customs = self._get_model_prefs(pid)
            fav_set = set(favs)
            cust_set = set(customs)
            for m in self.list_models_for_provider(
                pid,
                local_llama_models=local_llama_models,
                non_blocking=non_blocking,
                for_dropdown=for_dropdown,
                active_model_id=active_model_id,
            ):
                d = m.to_dict()
                if m.raw_id in fav_set:
                    d["is_favorite"] = True
                if m.raw_id in cust_set:
                    d["is_custom"] = True
                if m.extra.get("is_free"):
                    d["is_free"] = True
                result.append(d)
        cm_mod.register_models_context(result)
        return result

    def get_provider_catalog(
        self,
        provider_id: str | None = None,
        *,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch full live model catalogs from connected API providers for the Model Store."""
        targets = [provider_id] if (provider_id and provider_id in BUILTIN_PROVIDERS and provider_id != "local") else [
            pid for pid in BUILTIN_PROVIDERS if pid != "local"
        ]
        providers_meta: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []

        for pid in targets:
            entry = self.get_provider_entry(pid)
            spec = BUILTIN_PROVIDERS.get(pid) or {}
            key_val = self.store.get_secret(self._secret_key(pid))
            connected = bool(entry["enabled"] and (not entry.get("requires_key") or bool(key_val)))
            if not connected:
                continue

            models = self._fetch_live_models_sync(pid, entry, spec, force_refresh=force_refresh)
            enabled_pref, favs, customs = self._get_model_prefs(pid)
            default_ids = set(self._default_dropdown_raw_ids(pid))
            enabled_set = set(enabled_pref) if enabled_pref is not None else default_ids
            fav_set = set(favs)
            cust_set = set(customs)

            with self._live_lock:
                err_txt = self._live_errors.get(pid, "")
                fetched_at = self._live_fetched_at.get(pid, 0.0)

            enabled_count = 0
            for m in models:
                in_dd = (m.raw_id in enabled_set) or (m.raw_id in fav_set) or (m.raw_id in cust_set)
                if in_dd:
                    enabled_count += 1
                d = m.to_dict()
                d["provider_name"] = str(entry.get("name") or pid)
                d["enabled_in_dropdown"] = in_dd
                d["is_favorite"] = m.raw_id in fav_set
                d["is_custom"] = m.raw_id in cust_set
                d["is_free"] = bool(m.extra.get("is_free") or (m.input_cost_per_m == 0.0 and m.output_cost_per_m == 0.0 and pid == "openrouter"))
                items.append(d)

            providers_meta.append({
                "id": pid,
                "name": str(entry.get("name") or pid),
                "total_models": len(models),
                "enabled_count": enabled_count,
                "has_custom_filter": enabled_pref is not None,
                "error": err_txt,
                "fetched_at": fetched_at,
            })

        return {
            "ok": True,
            "providers": providers_meta,
            "models": items,
            "total": len(items),
        }

    def _build_openai_compat(self, provider_id: str, entry: dict[str, Any], *, timeout: float = 180.0) -> OpenAICompatAdapter:
        key_val = self.store.get_secret(self._secret_key(provider_id))
        return OpenAICompatAdapter(
            provider_id=provider_id,
            base_url=entry["base_url"],
            api_key=key_val or "local",
            is_local_llama=(provider_id == "local"),
            timeout=timeout,
        )

    def create_client(self, model_id: str, *, local_base_url: str = "http://127.0.0.1:8080/v1", timeout: float = 180.0) -> tuple[Any, str, str]:
        """Return (adapter_client, raw_model_id, provider_id) for any qualified or local model."""
        prov, raw_model = split_qualified_model(model_id)
        if prov == "local":
            return (
                OpenAICompatAdapter(
                    provider_id="local",
                    base_url=local_base_url,
                    api_key="local",
                    is_local_llama=True,
                    timeout=timeout,
                ),
                raw_model,
                "local",
            )
        entry = self.get_provider_entry(prov)
        kind = str(entry.get("kind") or "openai_compat")
        api_key = self.store.get_secret(self._secret_key(prov))
        if entry.get("requires_key") and not api_key:
            raise RuntimeError(f"'{entry.get('name', prov)}' sağlayıcısı için API anahtarı/OAuth bağlantısı eksik.")
        if kind == "anthropic":
            return AnthropicAdapter(api_key=api_key, base_url=entry["base_url"], timeout=timeout), raw_model, prov
        if kind == "gemini":
            return GeminiAdapter(api_key=api_key, base_url=entry["base_url"], timeout=timeout), raw_model, prov
        return self._build_openai_compat(prov, entry, timeout=timeout), raw_model, prov

    def test_connection(self, provider_id: str) -> tuple[bool, str]:
        entry = self.get_provider_entry(provider_id)
        kind = str(entry.get("kind") or "openai_compat")
        api_key = self.store.get_secret(self._secret_key(provider_id))
        if entry.get("requires_key") and not api_key:
            return False, "API anahtarı veya OAuth oturumu bulunamadı."
        try:
            if kind == "anthropic":
                with httpx.Client(timeout=10.0) as hc:
                    r = hc.get("https://api.anthropic.com/v1/models", headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"})
                    return (True, "Anthropic bağlantısı doğrulandı.") if r.status_code == 200 else (False, f"HTTP {r.status_code}: {r.text[:160]}")
            if kind == "gemini":
                with httpx.Client(timeout=10.0) as hc:
                    r = hc.get(f"{entry['base_url'].rstrip('/')}/models?key={api_key}")
                    return (True, "Google Gemini bağlantısı doğrulandı.") if r.status_code == 200 else (False, f"HTTP {r.status_code}: {r.text[:160]}")
            adapter = self._build_openai_compat(provider_id, entry, timeout=10.0)
            models = adapter.list_models(timeout=10.0)
            return True, f"Bağlantı başarılı ({len(models)} model bulundu)."
        except Exception as exc:
            return False, f"Bağlantı hatası: {exc}"
