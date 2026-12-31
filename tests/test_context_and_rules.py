from __future__ import annotations

from pathlib import Path

from core import context_manager as cm, rules_skills as rs, tools_code as tc


def test_outline_python_and_markdown(tmp_path: Path):
    py = tmp_path / "sample.py"
    py.write_text(
        "class Foo:\n    def bar(self, x: int):\n        return x + 1\n\nasync def run_all():\n    pass\n",
        encoding="utf-8",
    )
    out = tc.outline_file(py)
    assert "class Foo" in out
    assert "def bar(self, x)" in out
    assert "async def run_all()" in out

    md = tmp_path / "README.md"
    md.write_text("# Title\n## Section A\nbody\n### Sub\n", encoding="utf-8")
    md_out = tc.outline_file(md)
    assert "# Title" in md_out and "## Section A" in md_out


def test_multi_edit_atomic_and_crlf_preserved(tmp_path: Path):
    f = tmp_path / "win.txt"
    f.write_bytes(b"\xef\xbb\xbfline1  \r\nline2\r\nline3\r\n")
    old, eol, has_bom = tc.read_text_preserve_format(f)
    assert eol == "\r\n" and has_bom is True

    # Failed second edit leaves text untouched (atomic!)
    unchanged, err = tc.apply_edits_atomic(
        old,
        [{"target": "line2", "replacement": "LINE2"}, {"target": "NO_SUCH", "replacement": "X"}],
    )
    assert err is not None and unchanged == old

    # Trailing-whitespace tolerant unique match + multi-edit succeeds
    updated, err = tc.apply_edits_atomic(
        old,
        [{"target": "line1", "replacement": "LINE1"}, {"target": "line3", "replacement": "LINE3"}],
    )
    assert err is None
    tc.write_text_preserve_format(f, updated, eol=eol, has_bom=has_bom)
    raw = f.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw and b"LINE1" in raw and b"LINE3" in raw


def test_quick_diagnostics_catches_syntax_errors(tmp_path: Path):
    good = tmp_path / "ok.py"
    good.write_text("x = 1 + 2\n", encoding="utf-8")
    assert tc.run_quick_diagnostics(good) == ""

    bad = tmp_path / "bad.py"
    bad.write_text("def broken(\n", encoding="utf-8")
    assert "HATA" in tc.run_quick_diagnostics(bad)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{oops}", encoding="utf-8")
    assert "JSON HATA" in tc.run_quick_diagnostics(bad_json)


def test_rules_skills_and_permissions(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("Always run pytest after edits.", encoding="utf-8")
    rules = rs.load_project_rules(tmp_path)
    assert "AGENTS.md" in rules and "Always run pytest" in rules

    sk_dir = tmp_path / ".localai" / "skills" / "demo-skill"
    sk_dir.mkdir(parents=True)
    (sk_dir / "SKILL.md").write_text("---\nname: demo-skill\ndescription: Test skill\n---\nFull body.", encoding="utf-8")
    found = rs.discover_skills(tmp_path)
    assert any(s.name == "demo-skill" for s in found)
    assert "Full body." in rs.read_skill("demo-skill", tmp_path)

    pol = rs.PermissionPolicy()
    assert pol.evaluate("git status")[0] == "allow"
    assert pol.evaluate("pytest tests/")[0] == "allow"
    assert pol.evaluate("rm -rf /")[0] == "deny"
    assert pol.evaluate("git push --force origin main")[0] == "deny"
    assert pol.evaluate("python custom_script.py")[0] == "ask"


def test_usage_tracker_and_smart_compact():
    cm.clear_dynamic_context_cache()
    cm.ingest_public_api_models([{"id": "anthropic/claude-sonnet-4.5", "context_length": 200_000}], persist=False)
    tr = cm.UsageTracker()
    tr.add(prompt_tokens=1000, completion_tokens=200, cached_tokens=400, input_cost_per_m=3.0, output_cost_per_m=15.0)
    d = tr.to_dict(model_id="claude-sonnet-4-5")
    assert d["context_window"] == 200_000 and d["estimated_cost_usd"] > 0

    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "Turn 1 goal"},
        {"role": "assistant", "content": "Did step 1", "tool_calls": [{"function": {"name": "edit_file", "arguments": '{"path": "a.py"}'}}]},
        {"role": "user", "content": "Turn 2 goal"},
        {"role": "assistant", "content": "Did step 2"},
        {"role": "user", "content": "Turn 3"},
        {"role": "assistant", "content": "ok3"},
        {"role": "user", "content": "Turn 4"},
    ]
    ok, msg = cm.smart_compact_messages(msgs, keep_recent_user_turns=2)
    assert ok and "sıkıştırıldı" in msg
    assert msgs[0]["role"] == "system"
    assert "a.py" in msgs[1]["content"]
    assert msgs[-1]["content"] == "Turn 4"


def test_usage_tracker_live_delta_invalidate_and_disk_roundtrip():
    msgs = [
        {"role": "system", "content": "sys " * 40},
        {"role": "user", "content": "hello " * 40},
    ]
    base_est = cm.estimate_tokens(msgs)
    tr = cm.UsageTracker()
    tr.add(
        prompt_tokens=base_est + 50,
        completion_tokens=120,
        cached_tokens=20,
        baseline_tokens=base_est,
    )
    snap_exact = tr.to_dict(messages=msgs, model_id="custom-local", context_window=32768)
    assert snap_exact["context_window"] == 32768
    assert snap_exact["is_estimated"] is False
    assert snap_exact["last_prompt_tokens"] == base_est + 50

    # Appending a large tool output immediately increases displayed tokens before next LLM call
    msgs.append({"role": "tool", "content": "x" * 3600})
    snap_live = tr.to_dict(messages=msgs, model_id="custom-local", context_window=32768)
    assert snap_live["is_estimated"] is True
    assert snap_live["last_prompt_tokens"] > snap_exact["last_prompt_tokens"] + 800

    # Disk roundtrip preserves cumulative totals & baseline
    restored = cm.UsageTracker.from_disk(tr.to_disk())
    snap_restored = restored.to_dict(messages=msgs, model_id="custom-local", context_window=32768)
    assert snap_restored["prompt_tokens"] == snap_live["prompt_tokens"]
    assert snap_restored["completion_tokens"] == 120
    assert snap_restored["last_prompt_tokens"] == snap_live["last_prompt_tokens"]

    # Invalidating after revert/compact clears stale prompt count but preserves cumulative session totals
    msgs_reverted = msgs[:1]
    restored.invalidate_prompt_estimate()
    snap_rev = restored.to_dict(messages=msgs_reverted, model_id="custom-local", context_window=32768)
    assert snap_rev["is_estimated"] is True
    assert snap_rev["last_prompt_tokens"] == cm.estimate_tokens(msgs_reverted)
    assert snap_rev["prompt_tokens"] == base_est + 50
    assert snap_rev["completion_tokens"] == 120


def test_call_completion_streaming_requests_include_usage_and_falls_back():
    from types import SimpleNamespace
    import local_agent as la

    calls = []

    class _FakeStream:
        def __init__(self, chunks):
            self._chunks = chunks

        def __iter__(self):
            return iter(self._chunks)

        def close(self):
            pass

    class _FakeCompletions:
        def __init__(self, reject_stream_options: bool = False):
            self.reject_stream_options = reject_stream_options

        def create(self, **kwargs):
            calls.append(kwargs)
            if self.reject_stream_options and "stream_options" in kwargs:
                raise TypeError("unexpected keyword argument 'stream_options'")
            return _FakeStream([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Hi", reasoning_content=None, tool_calls=None), finish_reason=None)], usage=None),
                SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=42, completion_tokens=8, prompt_tokens_details=SimpleNamespace(cached_tokens=10))),
                SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0, prompt_tokens_details=None)),
            ])

    emitted = []
    cbs = la.AgentCallbacks(emit=lambda ev: emitted.append(ev))
    client = SimpleNamespace(
        base_url="http://127.0.0.1:8080/v1",
        chat=SimpleNamespace(completions=_FakeCompletions()),
    )
    msg, _fr, cancelled = la._call_completion(client, {"model": "m", "messages": []}, cbs, None)
    assert not cancelled
    assert calls[0]["stream_options"] == {"include_usage": True}
    assert msg._usage == {"prompt_tokens": 42, "completion_tokens": 8, "cached_tokens": 10}

    # Verify fallback when a provider rejects stream_options
    calls.clear()
    client_fb = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions(reject_stream_options=True)))
    msg_fb, _fr2, cancelled2 = la._call_completion(client_fb, {"model": "m", "messages": []}, cbs, None)
    assert not cancelled2
    assert len(calls) == 2
    assert "stream_options" in calls[0]
    assert "stream_options" not in calls[1]
    assert msg_fb._usage == {"prompt_tokens": 42, "completion_tokens": 8, "cached_tokens": 10}


def test_run_turn_emits_live_usage_after_llm_and_tool_append():
    from types import SimpleNamespace
    import local_agent as la

    step_calls = [0]

    class _FakeStream:
        def __init__(self, chunks):
            self._chunks = chunks

        def __iter__(self):
            return iter(self._chunks)

        def close(self):
            pass

    class _FakeCompletions:
        def create(self, **kwargs):
            step_calls[0] += 1
            if step_calls[0] == 1:
                tc_delta = SimpleNamespace(
                    index=0,
                    id="call_1",
                    function=SimpleNamespace(name="demo_tool", arguments="{}"),
                )
                return _FakeStream([
                    SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None, reasoning_content=None, tool_calls=[tc_delta]), finish_reason="tool_calls")], usage=None),
                    SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, prompt_tokens_details=None)),
                ])
            return _FakeStream([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Done.", reasoning_content=None, tool_calls=None), finish_reason="stop")], usage=None),
                SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=500, completion_tokens=10, prompt_tokens_details=SimpleNamespace(cached_tokens=80))),
            ])

    emitted = []
    cbs = la.AgentCallbacks(emit=lambda ev: emitted.append(ev))
    client = SimpleNamespace(
        base_url="http://127.0.0.1:8080/v1",
        chat=SimpleNamespace(completions=_FakeCompletions()),
    )
    guard = la.ScopeGuard(Path("."), unrestricted=False)

    class _FakeMCP:
        def has_tool(self, name):
            return name == "demo_tool"

        def call_tool(self, _srv, _name, _args):
            return "T" * 1800, []

    tracker = cm.UsageTracker()
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "go"}]
    la.run_turn(
        client,
        "raw-model",
        msgs,
        [],
        guard,
        _FakeMCP(),
        {"demo_tool": ("fake", "demo_tool")},
        False,
        False,
        False,
        True,
        False,
        callbacks=cbs,
        usage_tracker=tracker,
        usage_context_window=32768,
        usage_model_id="prov::display-model",
    )
    usage_events = [e["usage"] for e in emitted if e.get("type") == "usage_updated"]
    assert len(usage_events) == 3  # step 1 LLM + step 1 tool append + step 2 LLM
    assert usage_events[0]["last_prompt_tokens"] == 100
    assert usage_events[0]["is_estimated"] is False
    assert usage_events[0]["context_window"] == 32768
    assert usage_events[0]["model_id"] == "prov::display-model"
    assert usage_events[1]["is_estimated"] is True
    assert usage_events[1]["last_prompt_tokens"] > 500  # live bump after tool output
    assert usage_events[2]["last_prompt_tokens"] == 500
    assert usage_events[2]["is_estimated"] is False
    assert usage_events[2]["prompt_tokens"] == 600
    assert usage_events[2]["completion_tokens"] == 30
    assert usage_events[2]["cached_tokens"] == 80


def test_auto_context_window_extraction_and_resolution(tmp_path: Path):
    import struct
    from core import model_hub as hub

    # 1. Universal metadata extraction across local & API formats
    assert cm.extract_context_window_from_meta({"meta": {"n_ctx": 32768, "n_ctx_train": 1048576}}) == 32768
    assert cm.extract_context_window_from_meta({"context_length": 262144, "status": {"preset": "[m]\nctx-size = 65536\n"}}) == 65536
    assert cm.extract_context_window_from_meta({"status": {"preset": "[m]\nctx-size = 49152\n"}}) == 49152
    assert cm.extract_context_window_from_meta({"status": {"args": ["--model", "x.gguf", "--ctx-size", "24576"]}}) == 24576
    assert cm.extract_context_window_from_meta({"loaded_context_length": 16384}) == 16384
    assert cm.extract_context_window_from_meta({"max_model_len": 131072}) == 131072
    assert cm.extract_context_window_from_meta({"inputTokenLimit": 1048576}) == 1048576
    assert cm.extract_context_window_from_meta({"max_input_tokens": 200000}) == 200000
    assert cm.extract_context_window_from_meta({"top_provider": {"context_length": 64000}}) == 64000
    assert cm.extract_context_window_from_meta({"model_info": {"llama.context_length": 131072}}) == 131072
    assert cm.extract_context_window_from_meta({"limit": {"context": 400000}}) == 400000
    assert cm.extract_context_window_from_meta({"context_length": 12}) == 0  # invalid ignored

    # 2. GGUF header metadata parser reads architecture + context_length cleanly
    def _gstr(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    gguf_blob = (
        b"GGUF"
        + struct.pack("<IQQ", 3, 0, 2)
        + _gstr("general.architecture")
        + struct.pack("<I", 8)
        + _gstr("qwen3")
        + _gstr("qwen3.context_length")
        + struct.pack("<II", 4, 131072)
    )
    gpath = tmp_path / "custom-qwen.gguf"
    gpath.write_bytes(gguf_blob)
    assert hub.read_gguf_architecture(gpath) == "qwen3"
    assert hub.read_gguf_context_length(gpath) == 131072

    # 3. Preset INI priority over GGUF header, inheriting [*] when section omits ctx-size
    preset = tmp_path / "models-preset.ini"
    preset.write_text(f"[*]\nctx-size = 40960\n\n[custom-qwen]\nmodel = {gpath}\n", encoding="utf-8")
    assert cm.resolve_local_llama_context("custom-qwen", preset_file=preset, allow_http=False) == 40960
    preset.write_text(f"[*]\nctx-size = 40960\n\n[custom-qwen]\nmodel = {gpath}\nctx-size = 16384\n", encoding="utf-8")
    assert cm.resolve_local_llama_context("custom-qwen", preset_file=preset, allow_http=False) == 16384
    preset.write_text(f"[custom-qwen]\nmodel = {gpath}\n", encoding="utf-8")
    assert cm.resolve_local_llama_context("custom-qwen", preset_file=preset, allow_http=False) == 131072

    # 4. Dynamic API catalog resolution (no hardcoded table) + dynamic cache override
    cm.clear_dynamic_context_cache()
    cm.ingest_public_api_models([
        {"id": "anthropic/claude-sonnet-4.5", "context_length": 200000},
        {"id": "openai/gpt-5", "context_length": 400000},
        {"id": "google/gemini-2.5-pro", "context_length": 1048576},
        {"id": "customorg/future-llm-99", "context_length": 512000},
    ], persist=False)
    assert cm.get_context_window("anthropic::claude-sonnet-4-5") == 200000
    assert cm.get_context_window("openai::gpt-5-2026-01-01") == 400000
    assert cm.get_context_window("gemini::gemini-2.5-pro") == 1048576
    assert cm.get_context_window("openrouter::customorg/future-llm-99:free") == 512000
    assert cm.get_context_window("custom::totally-unknown-xyz") == cm.DEFAULT_CONTEXT_WINDOW

    cm.register_context_window("custom::totally-unknown-xyz", 98304)
    assert cm.get_context_window("custom::totally-unknown-xyz") == 98304
    assert cm.get_context_window("custom::totally-unknown-xyz", override_ctx=128000) == 128000
    assert not hasattr(cm, "MODEL_CONTEXT_DEFAULTS")
