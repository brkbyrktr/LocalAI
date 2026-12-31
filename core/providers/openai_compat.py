"""OpenAI-compatible client adapter supporting local llama-server, Ollama, LM Studio, OpenAI, OpenRouter, DeepSeek, Groq, xAI, and custom endpoints."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Iterator

import httpx

from core.providers.base import make_stream_chunk, make_tc_delta

_RETRY_IN_RE = re.compile(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*(ms|s)\b", re.IGNORECASE)
_MAX_429_RETRIES = 3
_MAX_503_RETRIES = 2


def _parse_retry_after_sec(headers: Any, err_txt: str, attempt: int = 0) -> float:
    """Parse Retry-After header or OpenAI/Groq 'try again in Xs/ms' message with a small refill buffer."""
    wait_s: float | None = None
    if headers is not None:
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra is not None:
            try:
                wait_s = float(str(ra).strip()) + 0.35
            except ValueError:
                pass
    if wait_s is None and err_txt:
        m = _RETRY_IN_RE.search(err_txt)
        if m:
            val = float(m.group(1))
            if m.group(2).lower() == "ms":
                val /= 1000.0
            wait_s = val + 0.35
    if wait_s is None:
        wait_s = min(12.0, 1.5 * (2 ** max(0, attempt)))
    return max(0.5, min(15.0, wait_s))


def _format_http_error(status_code: int, err_txt: str, retries_used: int = 0) -> str:
    if status_code == 429:
        if "request too large" in err_txt.lower():
            return (
                "HTTP 429: İstek modelin dakikalık token (TPM) sınırından büyük. "
                "Daha kısa bağlam veya daha yüksek limitli bir model seçin. "
                f"Detay: {err_txt}"
            )
        if retries_used > 0:
            return (
                f"HTTP 429: Hız sınırı (rate limit/TPM) aşıldı; {retries_used} yeniden deneme başarısız oldu. "
                "Birkaç saniye bekleyip tekrar deneyin veya başka bir model seçin. "
                f"Detay: {err_txt}"
            )
    return f"HTTP {status_code}: {err_txt}"


def _is_reasoning_only_model(model: str) -> bool:
    low = model.lower()
    return any(low.startswith(p) or f"/{p}" in low for p in ("o1", "o3", "o4", "gpt-5"))


class _SSEStreamWrapper:
    def __init__(self, client: httpx.Client, resp: httpx.Response, *, owns_client: bool = True) -> None:
        self._client = client
        self._resp = resp
        self._owns_client = owns_client
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._resp.close()
        except Exception:
            pass
        if self._owns_client:
            try:
                self._client.close()
            except Exception:
                pass

    def __iter__(self) -> Iterator[Any]:
        try:
            for line in self._resp.iter_lines():
                if self._closed:
                    break
                if not line:
                    continue
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    break
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                usage_raw = payload.get("usage")
                usage_dict = None
                if isinstance(usage_raw, dict):
                    pd = usage_raw.get("prompt_tokens_details") or {}
                    usage_dict = {
                        "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                        "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
                        "cached_tokens": int(pd.get("cached_tokens") or 0),
                    }
                choices = payload.get("choices") or []
                if not choices:
                    if usage_dict is not None:
                        yield make_stream_chunk(usage=usage_dict)
                    continue
                c0 = choices[0]
                d = c0.get("delta") or {}
                tcs = None
                if d.get("tool_calls"):
                    tcs = [
                        make_tc_delta(
                            int(tc.get("index") or 0),
                            tc_id=tc.get("id"),
                            name=(tc.get("function") or {}).get("name"),
                            arguments=(tc.get("function") or {}).get("arguments"),
                        )
                        for tc in d["tool_calls"]
                    ]
                yield make_stream_chunk(
                    content=d.get("content"),
                    reasoning_content=d.get("reasoning_content") or d.get("reasoning"),
                    tool_calls=tcs,
                    finish_reason=c0.get("finish_reason"),
                    usage=usage_dict,
                )
        finally:
            self.close()


class _CompletionsFacade:
    def __init__(self, adapter: "OpenAICompatAdapter") -> None:
        self._adapter = adapter

    def create(self, **kwargs: Any) -> Any:
        return self._adapter._create(**kwargs)


class _ChatFacade:
    def __init__(self, adapter: "OpenAICompatAdapter") -> None:
        self.completions = _CompletionsFacade(adapter)


class OpenAICompatAdapter:
    """OpenAI-compatible client facade dropping provider-incompatible parameters automatically."""

    def __init__(
        self,
        *,
        provider_id: str,
        base_url: str,
        api_key: str = "local",
        is_local_llama: bool = False,
        extra_headers: dict[str, str] | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.provider_id = provider_id
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or "local"
        self.is_local_llama = is_local_llama
        self.extra_headers = dict(extra_headers or {})
        self.timeout = timeout
        self.chat = _ChatFacade(self)

    def _headers(self) -> dict[str, str]:
        hdrs = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.provider_id == "openrouter":
            hdrs.setdefault("HTTP-Referer", "https://localai.studio")
            hdrs.setdefault("X-Title", "LocalAI Studio")
        hdrs.update(self.extra_headers)
        return hdrs

    def _build_payload(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        model = str(kwargs.get("model") or "")
        body: dict[str, Any] = {
            "model": model,
            "messages": kwargs.get("messages") or [],
        }
        if kwargs.get("tools"):
            body["tools"] = kwargs["tools"]
        if kwargs.get("tool_choice") is not None:
            body["tool_choice"] = kwargs["tool_choice"]

        max_tok = kwargs.get("max_tokens")
        if max_tok is not None:
            if self.provider_id == "openai" and _is_reasoning_only_model(model):
                body["max_completion_tokens"] = int(max_tok)
            else:
                body["max_tokens"] = int(max_tok)

        if not _is_reasoning_only_model(model):
            if kwargs.get("temperature") is not None:
                body["temperature"] = kwargs["temperature"]
            if kwargs.get("top_p") is not None and self.provider_id != "anthropic":
                body["top_p"] = kwargs["top_p"]
            if self.is_local_llama and kwargs.get("presence_penalty") is not None:
                body["presence_penalty"] = kwargs["presence_penalty"]

        # Only forward llama.cpp chat_template_kwargs to local llama-server
        if self.is_local_llama and kwargs.get("extra_body"):
            body.update(kwargs["extra_body"])

        if kwargs.get("stream"):
            body["stream"] = True
            if self.provider_id in ("openai", "openrouter", "deepseek", "groq", "xai"):
                body["stream_options"] = {"include_usage": True}
        return body

    def _create(self, **kwargs: Any) -> Any:
        url = f"{self.base_url}/chat/completions"
        payload = self._build_payload(kwargs)
        stream = bool(kwargs.get("stream", False))
        hdrs = self._headers()

        if stream:
            retries_429 = 0
            retries_503 = 0
            retried_stream_opts = False
            while True:
                client = httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0))
                req = client.build_request("POST", url, headers=hdrs, json=payload)
                resp = client.send(req, stream=True)
                if resp.status_code < 400:
                    return _SSEStreamWrapper(client, resp)
                err_txt = resp.read().decode("utf-8", errors="replace")[:600]
                resp_headers = resp.headers
                status = resp.status_code
                resp.close()
                client.close()
                # Retry once without stream_options if server rejects it
                if not retried_stream_opts and "stream_options" in payload and "stream_options" in err_txt.lower():
                    payload.pop("stream_options", None)
                    retried_stream_opts = True
                    continue
                if status == 429 and "request too large" not in err_txt.lower() and retries_429 < _MAX_429_RETRIES:
                    wait_s = _parse_retry_after_sec(resp_headers, err_txt, retries_429)
                    retries_429 += 1
                    time.sleep(wait_s)
                    continue
                if status == 503 and retries_503 < _MAX_503_RETRIES:
                    wait_s = _parse_retry_after_sec(resp_headers, err_txt, retries_503)
                    retries_503 += 1
                    time.sleep(wait_s)
                    continue
                raise RuntimeError(_format_http_error(status, err_txt, retries_429))

        retries_429 = 0
        retries_503 = 0
        with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0)) as client:
            while True:
                resp = client.post(url, headers=hdrs, json=payload)
                if resp.status_code < 400:
                    break
                err_txt = resp.text[:600]
                status = resp.status_code
                if status == 429 and "request too large" not in err_txt.lower() and retries_429 < _MAX_429_RETRIES:
                    wait_s = _parse_retry_after_sec(resp.headers, err_txt, retries_429)
                    retries_429 += 1
                    time.sleep(wait_s)
                    continue
                if status == 503 and retries_503 < _MAX_503_RETRIES:
                    wait_s = _parse_retry_after_sec(resp.headers, err_txt, retries_503)
                    retries_503 += 1
                    time.sleep(wait_s)
                    continue
                raise RuntimeError(_format_http_error(status, err_txt, retries_429))
            data = resp.json()
            from types import SimpleNamespace
            ch0 = (data.get("choices") or [{}])[0]
            m = ch0.get("message") or {}
            tcs = None
            if m.get("tool_calls"):
                tcs = [
                    SimpleNamespace(
                        id=tc.get("id") or f"call_{i}",
                        function=SimpleNamespace(
                            name=(tc.get("function") or {}).get("name") or "",
                            arguments=(tc.get("function") or {}).get("arguments") or "{}",
                        ),
                    )
                    for i, tc in enumerate(m["tool_calls"])
                ]
            msg_obj = SimpleNamespace(
                content=m.get("content") or "",
                reasoning_content=m.get("reasoning_content") or m.get("reasoning"),
                reasoning=None,
                tool_calls=tcs,
            )
            usage_raw = data.get("usage")
            usage_obj = None
            if isinstance(usage_raw, dict):
                pd = usage_raw.get("prompt_tokens_details") or {}
                usage_obj = SimpleNamespace(
                    prompt_tokens=int(usage_raw.get("prompt_tokens") or 0),
                    completion_tokens=int(usage_raw.get("completion_tokens") or 0),
                    prompt_tokens_details=SimpleNamespace(cached_tokens=int(pd.get("cached_tokens") or 0)),
                )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=msg_obj, finish_reason=ch0.get("finish_reason"))],
                usage=usage_obj,
            )

    def list_models(self, timeout: float = 8.0) -> list[dict[str, Any]]:
        url = f"{self.base_url}/models"
        with httpx.Client(timeout=timeout) as client:
            r = client.get(url, headers=self._headers())
            r.raise_for_status()
            payload = r.json()
            return list(payload.get("data") or [])
