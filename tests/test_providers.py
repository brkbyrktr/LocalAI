from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import secret_store as ss
from core.providers import (
    anthropic_provider as ap,
    gemini_provider as gp,
    oauth_flows as of,
    openai_compat as oc,
    registry as reg,
)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI only")
def test_secret_store_dpapi_and_mask(tmp_path: Path):
    store = ss.SecretStore(service="LocalAIStudioTest", fallback_path=tmp_path / "sec.json", use_keyring=False)
    store.set_secret("provider:openai:api_key", "sk-test-1234567890abcdef")
    raw_file = (tmp_path / "sec.json").read_text(encoding="utf-8")
    assert "sk-test-1234567890abcdef" not in raw_file  # MUST be encrypted!
    assert store.get_secret("provider:openai:api_key") == "sk-test-1234567890abcdef"
    assert ss.mask_secret("sk-test-1234567890abcdef") == "sk-t••••cdef"
    store.delete_secret("provider:openai:api_key")
    assert store.get_secret("provider:openai:api_key") == ""


def test_anthropic_and_gemini_message_conversion():
    msgs = [
        {"role": "system", "content": "You are helpful."},
        {"role": "user", "content": [
            {"type": "text", "text": "Inspect"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}},
        ]},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "tc1", "function": {"name": "read_file", "arguments": '{"path": "a.py"}'}},
        ]},
        {"role": "tool", "tool_call_id": "tc1", "content": "print(1)"},
    ]
    sys_b, ant_m = ap.convert_messages_to_anthropic(msgs)
    assert sys_b[0]["cache_control"] == {"type": "ephemeral"}
    assert ant_m[0]["content"][1]["source"]["type"] == "base64"
    assert ant_m[1]["content"][0]["type"] == "tool_use"
    assert ant_m[2]["content"][0]["type"] == "tool_result"

    g_sys, g_c = gp.convert_messages_to_gemini(msgs)
    assert g_sys["parts"][0]["text"] == "You are helpful."
    assert g_c[0]["parts"][1]["inlineData"]["mimeType"] == "image/jpeg"
    assert g_c[1]["parts"][0]["functionCall"]["name"] == "read_file"
    assert g_c[2]["parts"][0]["functionResponse"]["name"] == "read_file"


def test_openai_compat_filters_llama_only_fields():
    cloud = oc.OpenAICompatAdapter(provider_id="openai", base_url="https://api.openai.com/v1", api_key="k", is_local_llama=False)
    p = cloud._build_payload({
        "model": "o3",
        "messages": [],
        "temperature": 0.5,
        "presence_penalty": 0.4,
        "max_tokens": 1000,
        "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        "stream": True,
    })
    assert "chat_template_kwargs" not in p
    assert "temperature" not in p
    assert "presence_penalty" not in p
    assert p["max_completion_tokens"] == 1000
    assert p["stream_options"] == {"include_usage": True}


def test_openrouter_pkce_flow():
    info = of.start_openrouter_pkce("http://127.0.0.1:8787/api/auth/openrouter/callback")
    assert info["ok"] is True
    assert "code_challenge_method=S256" in info["auth_url"]
    pending = of._PENDING[info["state"]]
    expected_ch = base64.urlsafe_b64encode(hashlib.sha256(pending.code_verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    assert expected_ch == pending.code_challenge

    def fake_post(url, json):
        assert url == of.OPENROUTER_KEY_EXCHANGE_URL
        assert json["code"] == "AUTH_CODE_1"
        assert json["code_verifier"] == pending.code_verifier
        return SimpleNamespace(status_code=200, text="", json=lambda: {"key": "sk-or-v1-testkey"})

    ok, key, _msg = of.exchange_openrouter_code("AUTH_CODE_1", info["state"], http_post=fake_post)
    assert ok and key == "sk-or-v1-testkey"


def test_registry_connect_and_cloud_client(tmp_path: Path):
    store = ss.SecretStore(fallback_path=tmp_path / "sec.json", use_keyring=False)
    r = reg.ProviderRegistry(config_path=tmp_path / "providers.json", store=store)
    r.connect("anthropic", api_key="sk-ant-demo-1234")
    models = r.list_all_models()
    assert any(m["provider"] == "anthropic" for m in models)
    assert not r.is_local_llama_model("anthropic::claude-sonnet-4-5")
    assert r.is_local_llama_model("qwen3.6-35b-a3b-heretic")
    client, raw_id, pid = r.create_client("anthropic::claude-sonnet-4-5")
    assert pid == "anthropic" and raw_id == "claude-sonnet-4-5" and client is not None
    # Key must NOT appear in providers.json
    assert "sk-ant-demo" not in (tmp_path / "providers.json").read_text(encoding="utf-8")


def test_parse_retry_after_sec_for_groq_429():
    groq_msg = (
        '{"error":{"message":"Rate limit reached for model `openai/gpt-oss-20b` '
        'on tokens per minute (TPM): Limit 8000, Used 6327, Requested 2252. '
        'Please try again in 4.342499999s.","type":"tokens","code":"rate_limit_exceeded"}}'
    )
    wait_s = oc._parse_retry_after_sec({}, groq_msg, attempt=0)
    assert 4.5 <= wait_s <= 5.0

    wait_ms = oc._parse_retry_after_sec({}, "Please try again in 800ms", attempt=0)
    assert 1.0 <= wait_ms <= 1.3

    wait_hdr = oc._parse_retry_after_sec({"Retry-After": "3"}, "", attempt=0)
    assert 3.2 <= wait_hdr <= 3.6

    assert oc._parse_retry_after_sec({}, "generic 429", attempt=0) == 1.5
    assert oc._parse_retry_after_sec({}, "generic 429", attempt=1) == 3.0
    assert oc._parse_retry_after_sec({"retry-after": "60"}, "", attempt=0) == 15.0


def test_openai_compat_retries_429_to_200(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(oc.time, "sleep", lambda s: sleeps.append(s))

    groq_429 = (
        '{"error":{"message":"Rate limit reached. Please try again in 1.2s.",'
        '"type":"tokens","code":"rate_limit_exceeded"}}'
    )
    calls = {"n": 0}

    class FakeResp:
        def __init__(self, status_code: int, body: str, headers: dict[str, str] | None = None) -> None:
            self.status_code = status_code
            self.text = body
            self.headers = headers or {}
            self._body = body.encode("utf-8")

        def read(self) -> bytes:
            return self._body

        def json(self):
            return {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}

        def iter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"merhaba"},"finish_reason":"stop"}]}'
            yield "data: [DONE]"

        def close(self) -> None:
            pass

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def build_request(self, method, url, headers=None, json=None):
            return (method, url, json)

        def send(self, req, stream=False):
            calls["n"] += 1
            if calls["n"] == 1:
                return FakeResp(429, groq_429)
            return FakeResp(200, "")

        def post(self, url, headers=None, json=None):
            calls["n"] += 1
            if calls["n"] == 1:
                return FakeResp(429, groq_429)
            return FakeResp(200, "")

        def close(self) -> None:
            pass

    monkeypatch.setattr(oc.httpx, "Client", FakeClient)

    adapter = oc.OpenAICompatAdapter(provider_id="groq", base_url="https://api.groq.com/openai/v1", api_key="k")
    stream_out = list(adapter.chat.completions.create(model="openai/gpt-oss-20b", messages=[], stream=True))
    assert any(c.choices[0].delta.content == "merhaba" for c in stream_out if c.choices)
    assert calls["n"] == 2 and len(sleeps) == 1 and 1.4 <= sleeps[0] <= 1.8

    calls["n"] = 0
    sleeps.clear()
    res = adapter.chat.completions.create(model="openai/gpt-oss-20b", messages=[], stream=False)
    assert res.choices[0].message.content == "ok"
    assert calls["n"] == 2 and len(sleeps) == 1 and 1.4 <= sleeps[0] <= 1.8

    # Request too large should fail immediately without wasting retries
    class TooLargeClient(FakeClient):
        def post(self, url, headers=None, json=None):
            calls["n"] += 1
            return FakeResp(429, '{"error":{"message":"Request too large for model on TPM: Limit 8000, Requested 9500"}}')

    monkeypatch.setattr(oc.httpx, "Client", TooLargeClient)
    calls["n"] = 0
    sleeps.clear()
    try:
        adapter.chat.completions.create(model="openai/gpt-oss-20b", messages=[], stream=False)
        assert False, "Expected RuntimeError"
    except RuntimeError as exc:
        assert "TPM" in str(exc) and calls["n"] == 1 and not sleeps


def test_full_live_provider_catalog_and_model_prefs(tmp_path: Path, monkeypatch):
    store = ss.SecretStore(fallback_path=tmp_path / "sec.json", use_keyring=False)
    r = reg.ProviderRegistry(config_path=tmp_path / "providers.json", store=store)
    r.connect("openrouter", api_key="sk-or-demo")
    r.connect("anthropic", api_key="sk-ant-demo")
    r.connect("gemini", api_key="AIza-demo")

    or_payload = {
        "data": [
            {
                "id": f"vendor/model-{i}",
                "name": f"Vendor Model {i}",
                "context_length": 128000 if i % 2 == 0 else 200000,
                "pricing": {"prompt": "0" if i == 0 else "0.000002", "completion": "0" if i == 0 else "0.000008"},
                "architecture": {"input_modalities": ["text", "image"] if i == 1 else ["text"], "output_modalities": ["text"]},
                "supported_parameters": ["tools", "reasoning"] if i == 1 else ["tools"],
            }
            for i in range(45)
        ]
    }
    ant_payload = {"data": [{"id": "claude-opus-4-6", "display_name": "Claude Opus 4.6"}, {"id": "claude-sonnet-4-6", "display_name": "Claude Sonnet 4.6"}]}
    gem_payload = {
        "models": [
            {"name": "models/gemini-2.5-pro", "displayName": "Gemini 2.5 Pro", "inputTokenLimit": 1048576, "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/text-embedding-004", "displayName": "Embed", "supportedGenerationMethods": ["embedContent"]},
        ]
    }

    class FakeResp:
        def __init__(self, payload):
            self.status_code = 200
            self.text = ""
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, headers=None):
            if "openrouter.ai" in url:
                return FakeResp(or_payload)
            if "anthropic.com" in url:
                return FakeResp(ant_payload)
            if "generativelanguage.googleapis.com" in url:
                return FakeResp(gem_payload)
            return FakeResp({"data": []})

    monkeypatch.setattr(reg.httpx, "Client", FakeClient)
    monkeypatch.setattr("core.providers.openai_compat.httpx.Client", FakeClient)

    cat = r.get_provider_catalog(force_refresh=True)
    assert cat["ok"] is True
    assert cat["total"] == 45 + 2 + 1  # embedding filtered out
    or_free = next(m for m in cat["models"] if m["raw_id"] == "vendor/model-0")
    assert or_free["is_free"] is True and or_free["provider"] == "openrouter"
    or_vis = next(m for m in cat["models"] if m["raw_id"] == "vendor/model-1")
    assert or_vis["vision"] is True and or_vis["thinking"] is True and or_vis["input_cost_per_m"] == 2.0
    assert any(m["id"] == "anthropic::claude-opus-4-6" for m in cat["models"])
    assert any(m["id"] == "gemini::gemini-2.5-pro" for m in cat["models"])

    # Large OpenRouter catalog keeps composer dropdown focused by default, yet active/enabled/favorite/custom always appear
    dd_default = r.list_all_models(for_dropdown=True, active_model_id="openrouter::vendor/model-12")
    assert any(m["id"] == "openrouter::vendor/model-12" for m in dd_default)
    assert not any(m["id"] == "openrouter::vendor/model-30" for m in dd_default)

    r.update_model_prefs("openrouter", toggle_enabled="vendor/model-30", enabled_value=True)
    r.update_model_prefs("openrouter", toggle_favorite="vendor/model-31")
    r.update_model_prefs("openrouter", add_custom="private/my-ft-model")
    dd_after = r.list_all_models(for_dropdown=True)
    ids = {m["id"] for m in dd_after}
    assert "openrouter::vendor/model-30" in ids
    assert "openrouter::vendor/model-31" in ids
    assert "openrouter::private/my-ft-model" in ids

    r.update_model_prefs("openrouter", remove_custom="private/my-ft-model")
    assert "openrouter::private/my-ft-model" not in {m["id"] for m in r.list_all_models(for_dropdown=True)}
    r.update_model_prefs("openrouter", enable_all=True)
    assert sum(1 for m in r.list_all_models(for_dropdown=True) if m["provider"] == "openrouter") == 45
    r.update_model_prefs("openrouter", reset_enabled=True)
    assert sum(1 for m in r.list_all_models(for_dropdown=True) if m["provider"] == "openrouter") < 45


def test_fresh_install_has_no_phantom_models_and_friendly_error(tmp_path: Path, monkeypatch):
    import pytest
    import web_agent

    # Fresh providers config with zero API keys (even if a key-requiring provider is enabled)
    prov_cfg = tmp_path / "providers.json"
    prov_cfg.write_text(json.dumps({"providers": {"openrouter": {"enabled": True}, "groq": {"enabled": True}}}), encoding="utf-8")
    store = ss.SecretStore(fallback_path=tmp_path / "sec.json", use_keyring=False)
    monkeypatch.setattr(web_agent.prov_reg, "PROVIDERS_CONFIG_FILE", prov_cfg)
    monkeypatch.setattr(web_agent.prov_reg.ss, "DEFAULT_STORE", store)
    monkeypatch.setattr(web_agent, "STATE_FILE", tmp_path / "ui_state.json")
    monkeypatch.setattr(web_agent, "CONVS_DIR", tmp_path / "convs")
    monkeypatch.setattr(web_agent.hub_mod, "list_installed_models", lambda *a, **kw: [])
    monkeypatch.setattr(web_agent.AgentSession, "_get_live_router_models_ctx_cached", lambda _self: {})

    sess = web_agent.AgentSession("http://127.0.0.1:8080/v1", no_mcp=True, start_passive=True)
    assert sess._local_llama_models_catalog() == []
    assert sess.model == ""
    snap = sess.state_snapshot()
    assert snap["models"] == []
    assert snap["needs_onboarding"] is True
    with pytest.raises(RuntimeError, match="Yerel İndir"):
        sess.ensure_router()
