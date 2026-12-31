"""Official Anthropic Messages API adapter (/v1/messages) with prompt caching, thinking, vision, and tool calling."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Iterator

import httpx

from core.providers.base import make_stream_chunk, make_tc_delta

ANTHROPIC_VERSION = "2023-06-01"
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"


def _parse_data_url(url: str) -> tuple[str, str] | None:
    if not url.startswith("data:") or "," not in url:
        return None
    meta, b64 = url.split(",", 1)
    mime = meta[5:].split(";")[0] or "image/jpeg"
    return mime, b64


def convert_messages_to_anthropic(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Convert OpenAI-style messages into (system_blocks, anthropic_messages)."""
    sys_texts: list[str] = []
    out: list[dict[str, Any]] = []
    tool_buf: list[dict[str, Any]] = []

    def _flush_tools() -> None:
        if tool_buf:
            out.append({"role": "user", "content": list(tool_buf)})
            tool_buf.clear()

    for m in messages:
        role = m.get("role")
        content = m.get("content")
        if role == "system":
            txt = content if isinstance(content, str) else " ".join(str(p.get("text", "")) for p in (content or []) if isinstance(p, dict))
            if txt.strip():
                sys_texts.append(txt.strip())
            continue

        if role == "tool":
            tool_buf.append({
                "type": "tool_result",
                "tool_use_id": str(m.get("tool_call_id") or ""),
                "content": str(content or ""),
            })
            continue

        _flush_tools()
        if role == "user":
            blocks: list[dict[str, Any]] = []
            if isinstance(content, list):
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    ptype = part.get("type")
                    if ptype == "text" and str(part.get("text") or "").strip():
                        blocks.append({"type": "text", "text": str(part["text"])})
                    elif ptype == "image_url":
                        parsed = _parse_data_url(str((part.get("image_url") or {}).get("url") or ""))
                        if parsed:
                            blocks.append({
                                "type": "image",
                                "source": {"type": "base64", "media_type": parsed[0], "data": parsed[1]},
                            })
            elif str(content or ""):
                blocks.append({"type": "text", "text": str(content)})
            if blocks:
                if out and out[-1]["role"] == "user":
                    out[-1]["content"].extend(blocks)
                else:
                    out.append({"role": "user", "content": blocks})
        elif role == "assistant":
            blocks = []
            if isinstance(content, str) and content:
                blocks.append({"type": "text", "text": content})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                raw_args = fn.get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    parsed_args = {}
                blocks.append({
                    "type": "tool_use",
                    "id": str(tc.get("id") or "call_0"),
                    "name": str(fn.get("name") or ""),
                    "input": parsed_args if isinstance(parsed_args, dict) else {},
                })
            if blocks:
                out.append({"role": "assistant", "content": blocks})

    _flush_tools()
    sys_blocks: list[dict[str, Any]] = []
    if sys_texts:
        sys_blocks.append({
            "type": "text",
            "text": "\n\n".join(sys_texts),
            "cache_control": {"type": "ephemeral"},
        })
    return sys_blocks, out


def convert_tools_to_anthropic(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in tools or []:
        fn = t.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        out.append({
            "name": name,
            "description": str(fn.get("description") or ""),
            "input_schema": dict(fn.get("parameters") or {"type": "object", "properties": {}}),
        })
    return out


class _AnthropicStream:
    def __init__(self, client: httpx.Client, resp: httpx.Response) -> None:
        self._client = client
        self._resp = resp
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._resp.close()
        except Exception:
            pass
        try:
            self._client.close()
        except Exception:
            pass

    def __iter__(self) -> Iterator[Any]:
        tool_idx = -1
        block_is_tool: dict[int, int] = {}
        in_tok = 0
        cached_tok = 0
        out_tok = 0
        stop_reason: str | None = None
        try:
            for line in self._resp.iter_lines():
                if self._closed:
                    break
                if not line or not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw:
                    continue
                try:
                    ev = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                etype = ev.get("type")
                if etype == "message_start":
                    u = (ev.get("message") or {}).get("usage") or {}
                    in_tok = int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                    cached_tok = int(u.get("cache_read_input_tokens") or 0)
                elif etype == "content_block_start":
                    bidx = int(ev.get("index") or 0)
                    cb = ev.get("content_block") or {}
                    if cb.get("type") == "tool_use":
                        tool_idx += 1
                        block_is_tool[bidx] = tool_idx
                        yield make_stream_chunk(
                            tool_calls=[make_tc_delta(tool_idx, tc_id=cb.get("id"), name=cb.get("name"), arguments="")]
                        )
                elif etype == "content_block_delta":
                    bidx = int(ev.get("index") or 0)
                    d = ev.get("delta") or {}
                    dtype = d.get("type")
                    if dtype == "text_delta":
                        yield make_stream_chunk(content=d.get("text"))
                    elif dtype == "thinking_delta":
                        yield make_stream_chunk(reasoning_content=d.get("thinking"))
                    elif dtype == "input_json_delta" and bidx in block_is_tool:
                        yield make_stream_chunk(
                            tool_calls=[make_tc_delta(block_is_tool[bidx], arguments=d.get("partial_json"))]
                        )
                elif etype == "message_delta":
                    u = ev.get("usage") or {}
                    out_tok = int(u.get("output_tokens") or out_tok)
                    sr = (ev.get("delta") or {}).get("stop_reason")
                    stop_reason = {"max_tokens": "length", "end_turn": "stop", "tool_use": "tool_calls"}.get(sr, sr)
                    yield make_stream_chunk(
                        finish_reason=stop_reason,
                        usage={"prompt_tokens": in_tok, "completion_tokens": out_tok, "cached_tokens": cached_tok},
                    )
        finally:
            self.close()


class AnthropicAdapter:
    def __init__(self, api_key: str, *, base_url: str = ANTHROPIC_API_URL, timeout: float = 180.0) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }

    def _create(self, **kwargs: Any) -> Any:
        sys_blocks, msgs = convert_messages_to_anthropic(kwargs.get("messages") or [])
        payload: dict[str, Any] = {
            "model": str(kwargs.get("model") or "claude-sonnet-4-5"),
            "max_tokens": int(kwargs.get("max_tokens") or 8192),
            "messages": msgs,
        }
        if sys_blocks:
            payload["system"] = sys_blocks
        tools = convert_tools_to_anthropic(kwargs.get("tools"))
        if tools:
            payload["tools"] = tools
        if kwargs.get("temperature") is not None:
            payload["temperature"] = float(kwargs["temperature"])
        stream = bool(kwargs.get("stream", False))
        if stream:
            payload["stream"] = True

        if stream:
            client = httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0))
            req = client.build_request("POST", self.base_url, headers=self._headers(), json=payload)
            resp = client.send(req, stream=True)
            if resp.status_code >= 400:
                err_txt = resp.read().decode("utf-8", errors="replace")[:600]
                resp.close()
                client.close()
                raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {err_txt}")
            return _AnthropicStream(client, resp)

        with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0)) as client:
            resp = client.post(self.base_url, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {resp.text[:600]}")
            data = resp.json()
            text_parts: list[str] = []
            think_parts: list[str] = []
            tcs: list[Any] = []
            for cb in data.get("content") or []:
                if cb.get("type") == "text":
                    text_parts.append(str(cb.get("text") or ""))
                elif cb.get("type") == "thinking":
                    think_parts.append(str(cb.get("thinking") or ""))
                elif cb.get("type") == "tool_use":
                    tcs.append(SimpleNamespace(
                        id=str(cb.get("id") or f"call_{len(tcs)}"),
                        function=SimpleNamespace(
                            name=str(cb.get("name") or ""),
                            arguments=json.dumps(cb.get("input") or {}, ensure_ascii=False),
                        ),
                    ))
            u = data.get("usage") or {}
            in_tok = int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0)
            msg = SimpleNamespace(
                content="".join(text_parts),
                reasoning_content="".join(think_parts) or None,
                reasoning=None,
                tool_calls=tcs or None,
            )
            sr = data.get("stop_reason")
            fin = {"max_tokens": "length", "end_turn": "stop", "tool_use": "tool_calls"}.get(sr, sr)
            usage = SimpleNamespace(
                prompt_tokens=in_tok,
                completion_tokens=int(u.get("output_tokens") or 0),
                prompt_tokens_details=SimpleNamespace(cached_tokens=int(u.get("cache_read_input_tokens") or 0)),
            )
            return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=fin)], usage=usage)
