"""Shared provider data models and OpenAI-compatible stream chunk helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any


@dataclass
class ModelInfo:
    id: str                     # qualified id, e.g. 'anthropic::claude-sonnet-4-5' or 'local::qwen3.6-35b-a3b-heretic'
    raw_id: str                 # provider-native model id
    provider: str               # 'local', 'openai', 'anthropic', 'gemini', 'openrouter', 'ollama', 'lmstudio', etc.
    label: str
    context_window: int = 65_536
    vision: bool = False
    thinking: bool = False
    tools: bool = True
    is_local: bool = False
    input_cost_per_m: float = 0.0
    output_cost_per_m: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "raw_id": self.raw_id,
            "provider": self.provider,
            "label": self.label,
            "context_window": self.context_window,
            "vision": self.vision,
            "thinking": self.thinking,
            "tools": self.tools,
            "is_local": self.is_local,
            "input_cost_per_m": self.input_cost_per_m,
            "output_cost_per_m": self.output_cost_per_m,
        }


def make_stream_chunk(
    *,
    content: str | None = None,
    reasoning_content: str | None = None,
    tool_calls: list[Any] | None = None,
    finish_reason: str | None = None,
    usage: dict[str, int] | None = None,
) -> SimpleNamespace:
    delta = SimpleNamespace(
        content=content,
        reasoning_content=reasoning_content,
        reasoning=None,
        tool_calls=tool_calls,
    )
    choice = SimpleNamespace(delta=delta, finish_reason=finish_reason)
    usage_obj = None
    if usage is not None:
        details = SimpleNamespace(cached_tokens=int(usage.get("cached_tokens") or 0))
        usage_obj = SimpleNamespace(
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            prompt_tokens_details=details,
        )
    return SimpleNamespace(choices=[choice], usage=usage_obj)


def make_tc_delta(index: int, *, tc_id: str | None = None, name: str | None = None, arguments: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        index=index,
        id=tc_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def split_qualified_model(model_id: str) -> tuple[str, str]:
    raw = str(model_id or "").strip()
    if "::" in raw:
        prov, mid = raw.split("::", 1)
        return prov.strip().lower(), mid.strip()
    return "local", raw
