"""Official Google Gemini REST/SSE adapter (generativelanguage.googleapis.com/v1beta)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Iterator

import httpx

from core.providers.base import make_stream_chunk, make_tc_delta

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


def _parse_data_url(url: str) -> tuple[str, str] | None:
    if not url.startswith("data:") or "," not in url:
        return None
    meta, b64 = url.split(",", 1)
    mime = meta[5:].split(";")[0] or "image/jpeg"
    return mime, b64


def convert_messages_to_gemini(messages: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    sys_parts: list[dict[str, str]] = []
    contents: list[dict[str, Any]] = []
    call_id_to_name: dict[str, str] = {}

    for m in messages:
        role = m.get("role")
        content = m.get("content")
        if role == "system":
            txt = content if isinstance(content, str) else " ".join(str(p.get("text", "")) for p in (content or []) if isinstance(p, dict))
            if txt.strip():
                sys_parts.append({"text": txt.strip()})
            continue
        if role == "user":
            parts: list[dict[str, Any]] = []
            if isinstance(content, list):
                for p in content:
                    if not isinstance(p, dict):
                        continue
                    if p.get("type") == "text" and str(p.get("text") or ""):
                        parts.append({"text": str(p["text"])})
                    elif p.get("type") == "image_url":
                        parsed = _parse_data_url(str((p.get("image_url") or {}).get("url") or ""))
                        if parsed:
                            parts.append({"inlineData": {"mimeType": parsed[0], "data": parsed[1]}})
            elif str(content or ""):
                parts.append({"text": str(content)})
            if parts:
                contents.append({"role": "user", "parts": parts})
        elif role == "assistant":
            parts = []
            if isinstance(content, str) and content:
                parts.append({"text": content})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                tname = str(fn.get("name") or "")
                call_id_to_name[str(tc.get("id") or "")] = tname
                raw_args = fn.get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    parsed_args = {}
                parts.append({"functionCall": {"name": tname, "args": parsed_args if isinstance(parsed_args, dict) else {}}})
            if parts:
                contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            tname = call_id_to_name.get(str(m.get("tool_call_id") or ""), "tool_result")
            contents.append({
                "role": "user",
                "parts": [{"functionResponse": {"name": tname, "response": {"result": str(content or "")}}}],
            })

    sys_inst = {"parts": sys_parts} if sys_parts else None
    return sys_inst, contents


def convert_tools_to_gemini(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for t in tools or []:
        fn = t.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        decls.append({
            "name": name,
            "description": str(fn.get("description") or ""),
            "parameters": dict(fn.get("parameters") or {"type": "object", "properties": {}}),
        })
    return [{"functionDeclarations": decls}] if decls else []


class _GeminiStream:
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
        tc_idx = 0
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
                usage_meta = ev.get("usageMetadata") or {}
                usage_dict = None
                if usage_meta:
                    usage_dict = {
                        "prompt_tokens": int(usage_meta.get("promptTokenCount") or 0),
                        "completion_tokens": int(usage_meta.get("candidatesTokenCount") or 0),
                        "cached_tokens": int(usage_meta.get("cachedContentTokenCount") or 0),
                    }
                cands = ev.get("candidates") or []
                if not cands:
                    if usage_dict:
                        yield make_stream_chunk(usage=usage_dict)
                    continue
                c0 = cands[0]
                for part in (c0.get("content") or {}).get("parts") or []:
                    if part.get("thought"):
                        yield make_stream_chunk(reasoning_content=part.get("text"))
                    elif "text" in part:
                        yield make_stream_chunk(content=part["text"])
                    elif "functionCall" in part:
                        fc = part["functionCall"]
                        yield make_stream_chunk(
                            tool_calls=[make_tc_delta(
                                tc_idx,
                                tc_id=f"gem_{tc_idx}",
                                name=str(fc.get("name") or ""),
                                arguments=json.dumps(fc.get("args") or {}, ensure_ascii=False),
                            )]
                        )
                        tc_idx += 1
                fr = c0.get("finishReason")
                if fr or usage_dict:
                    mapped = {"STOP": "stop", "MAX_TOKENS": "length"}.get(fr, fr) if fr else None
                    yield make_stream_chunk(finish_reason=mapped, usage=usage_dict)
        finally:
            self.close()


class GeminiAdapter:
    def __init__(self, api_key: str, *, base_url: str = GEMINI_BASE_URL, timeout: float = 180.0) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        model = str(kwargs.get("model") or "gemini-2.5-flash").lstrip("models/")
        sys_inst, contents = convert_messages_to_gemini(kwargs.get("messages") or [])
        payload: dict[str, Any] = {"contents": contents}
        if sys_inst:
            payload["systemInstruction"] = sys_inst
        tools = convert_tools_to_gemini(kwargs.get("tools"))
        if tools:
            payload["tools"] = tools
        gen_cfg: dict[str, Any] = {}
        if kwargs.get("temperature") is not None:
            gen_cfg["temperature"] = float(kwargs["temperature"])
        if kwargs.get("max_tokens") is not None:
            gen_cfg["maxOutputTokens"] = int(kwargs["max_tokens"])
        if gen_cfg:
            payload["generationConfig"] = gen_cfg

        stream = bool(kwargs.get("stream", False))
        endpoint = "streamGenerateContent?alt=sse&" if stream else "generateContent?"
        url = f"{self.base_url}/models/{model}:{endpoint}key={self.api_key}"

        if stream:
            client = httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0))
            req = client.build_request("POST", url, json=payload)
            resp = client.send(req, stream=True)
            if resp.status_code >= 400:
                err_txt = resp.read().decode("utf-8", errors="replace")[:600]
                resp.close()
                client.close()
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {err_txt}")
            return _GeminiStream(client, resp)

        with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0)) as client:
            resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:600]}")
            data = resp.json()
            c0 = (data.get("candidates") or [{}])[0]
            text_parts: list[str] = []
            think_parts: list[str] = []
            tcs: list[Any] = []
            for part in (c0.get("content") or {}).get("parts") or []:
                if part.get("thought"):
                    think_parts.append(str(part.get("text") or ""))
                elif "text" in part:
                    text_parts.append(str(part.get("text") or ""))
                elif "functionCall" in part:
                    fc = part["functionCall"]
                    tcs.append(SimpleNamespace(
                        id=f"gem_{len(tcs)}",
                        function=SimpleNamespace(
                            name=str(fc.get("name") or ""),
                            arguments=json.dumps(fc.get("args") or {}, ensure_ascii=False),
                        ),
                    ))
            um = data.get("usageMetadata") or {}
            msg = SimpleNamespace(
                content="".join(text_parts),
                reasoning_content="".join(think_parts) or None,
                reasoning=None,
                tool_calls=tcs or None,
            )
            usage = SimpleNamespace(
                prompt_tokens=int(um.get("promptTokenCount") or 0),
                completion_tokens=int(um.get("candidatesTokenCount") or 0),
                prompt_tokens_details=SimpleNamespace(cached_tokens=int(um.get("cachedContentTokenCount") or 0)),
            )
            fr = {"STOP": "stop", "MAX_TOKENS": "length"}.get(c0.get("finishReason"), c0.get("finishReason"))
            return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=fr)], usage=usage)
