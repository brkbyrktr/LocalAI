"""Tests for dynamic ComfyUI image model discovery and ACE-Step music DiT/LM model switching."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import image_gen as ig
import music_gen as mg


def test_dynamic_image_model_discovery_and_normalization(tmp_path, monkeypatch):
    comfy = tmp_path / "ComfyUI"
    (comfy / "main.py").parent.mkdir(parents=True, exist_ok=True)
    (comfy / "main.py").write_text("# mock", encoding="utf-8")
    ckpts = comfy / "models" / "checkpoints"
    dms = comfy / "models" / "diffusion_models"
    ckpts.mkdir(parents=True)
    dms.mkdir(parents=True)
    (ckpts / "pony_v6_xl.safetensors").write_bytes(b"ckpt")
    (dms / "NoctQ_V4_int8_convrot.safetensors").write_bytes(b"n")
    (dms / "custom_flux_dev.gguf").write_bytes(b"g")
    (dms / "wan2.2_ti2v_5B_fp16.safetensors").write_bytes(b"vid")  # video must be skipped

    monkeypatch.setattr(ig, "COMFY_DIR", comfy)
    summary = ig.available_models_summary()
    ids = {m["id"] for m in summary["models"]}
    assert "ckpt:pony_v6_xl.safetensors" in ids
    assert "dm:custom_flux_dev.gguf" in ids
    assert "dm:wan2.2_ti2v_5B_fp16.safetensors" not in ids
    assert summary["custom_count"] == 2

    assert ig.normalize_image_model("ckpt:pony_v6_xl.safetensors") == "ckpt:pony_v6_xl.safetensors"
    assert ig.normalize_image_model("dm:../evil.safetensors") == "dm:evil.safetensors"
    assert ig.resolve_effective_image_model("ckpt:pony_v6_xl.safetensors", summary) == "ckpt:pony_v6_xl.safetensors"

    wf = ig.build_checkpoint_workflow("pony_v6_xl.safetensors", "cat", "bad", 1024, 1024, 42, steps=20)
    assert wf["1"]["class_type"] == "CheckpointLoaderSimple"
    assert wf["1"]["inputs"]["ckpt_name"] == "pony_v6_xl.safetensors"


def test_dynamic_music_model_discovery_and_external_audio_warning(tmp_path, monkeypatch):
    ace = tmp_path / "ACE"
    ck = ace / "checkpoints"
    (ck / "acestep-v15-turbo").mkdir(parents=True)
    (ck / "acestep-v15-turbo" / "model.safetensors").write_bytes(b"t")
    (ck / "acestep-v15-sft").mkdir(parents=True)
    (ck / "acestep-v15-sft" / "model.safetensors").write_bytes(b"s")
    (ck / "acestep-5Hz-lm-0.6B").mkdir(parents=True)
    (ck / "acestep-5Hz-lm-0.6B" / "model.safetensors").write_bytes(b"l1")
    (ck / "acestep-5Hz-lm-1.7B").mkdir(parents=True)
    (ck / "acestep-5Hz-lm-1.7B" / "model.safetensors").write_bytes(b"l2")
    (ck / "vae").mkdir(parents=True)
    (ck / "Qwen3-Embedding-0.6B").mkdir(parents=True)
    (ck / "Qwen3-Embedding-0.6B" / "model.safetensors").write_bytes(b"e")

    monkeypatch.setattr(mg, "CHECKPOINTS_DIR", ck)
    scanned = mg.list_music_models()
    dit_ids = [m["id"] for m in scanned["dit_models"]]
    lm_ids = [m["id"] for m in scanned["lm_models"]]
    assert dit_ids == ["acestep-v15-sft", "acestep-v15-turbo"]
    assert lm_ids == ["acestep-5Hz-lm-0.6B", "acestep-5Hz-lm-1.7B"]
    assert mg.normalize_music_model("../escape") == ""
    assert mg.normalize_music_model("acestep-v15-sft") == "acestep-v15-sft"


def test_music_server_model_switch_logic(tmp_path, monkeypatch):
    ace = tmp_path / "ACE"
    ck = ace / "checkpoints"
    (ck / "acestep-v15-turbo").mkdir(parents=True)
    (ck / "acestep-v15-turbo" / "model.safetensors").write_bytes(b"t")
    (ck / "acestep-v15-sft").mkdir(parents=True)
    (ck / "acestep-v15-sft" / "model.safetensors").write_bytes(b"s")
    (ck / "acestep-5Hz-lm-0.6B").mkdir(parents=True)
    (ck / "acestep-5Hz-lm-0.6B" / "model.safetensors").write_bytes(b"l1")
    (ck / "acestep-5Hz-lm-1.7B").mkdir(parents=True)
    (ck / "acestep-5Hz-lm-1.7B" / "model.safetensors").write_bytes(b"l2")
    (ck / "vae").mkdir(parents=True)
    venv_py = ace / ".venv" / "Scripts" / "python.exe"
    venv_py.parent.mkdir(parents=True)
    venv_py.write_bytes(b"")

    monkeypatch.setattr(mg, "CHECKPOINTS_DIR", ck)
    monkeypatch.setattr(mg, "VENV_PYTHON", venv_py)
    monkeypatch.setattr(mg.core_paths, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(mg, "ACESTEP_PID_FILE", tmp_path / "acestep.pid")
    monkeypatch.setattr(mg, "ACESTEP_STATE_FILE", tmp_path / "acestep_active.json")
    mg._write_active_server_models("acestep-v15-turbo", "acestep-5Hz-lm-0.6B")
    mg.ACESTEP_PID_FILE.write_text("43210", encoding="utf-8")

    killed = []
    spawned = []
    monkeypatch.setattr(mg, "_read_pid", lambda: 43210 if not killed else None)
    monkeypatch.setattr(mg, "is_server_up", lambda: True if not killed or spawned else False)
    monkeypatch.setattr(mg.os, "kill", lambda pid, sig: killed.append(pid))

    class _FakeProc:
        pid = 54321
        def poll(self):
            return None

    def _fake_popen(cmd, **kw):
        spawned.append((kw["env"].get("ACESTEP_CONFIG_PATH"), kw["env"].get("ACESTEP_LM_MODEL_PATH")))
        return _FakeProc()

    monkeypatch.setattr(mg.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(mg.time, "sleep", lambda _s: None)
    ok = mg.ensure_server(config_path="acestep-v15-sft", lm_model_path="acestep-5Hz-lm-1.7B", wait_timeout=5.0)
    assert ok is True
    assert killed == [43210]
    assert spawned == [("acestep-v15-sft", "acestep-5Hz-lm-1.7B")]
    assert mg._read_active_server_models() == ("acestep-v15-sft", "acestep-5Hz-lm-1.7B")


def test_custom_image_model_enables_tool_and_updates_prompt(tmp_path, monkeypatch):
    import local_agent as la

    fake_summary = {
        "comfy_exists": True,
        "noctq_v4": False,
        "moss_sft": False,
        "custom_count": 1,
        "models": [
            {"id": "auto", "label": "Otomatik", "available": True},
            {"id": "dm:custom_flux_dev.gguf", "label": "custom_flux_dev", "available": True, "kind": "diffusion"},
        ],
    }
    monkeypatch.setattr(la.ig, "available_models_summary", lambda: fake_summary)

    class _DummyMCP:
        def all_tools(self):
            return []
        def status_summary(self):
            return {"connected": {}}

    guard = la.ScopeGuard(tmp_path)
    tools, _ = la.build_builtin_tools(False, False, _DummyMCP(), allow_write=True, image_mode=True)
    assert [t["function"]["name"] for t in tools] == ["generate_image"]
    sp = la.build_system_prompt(
        guard,
        False,
        False,
        _DummyMCP(),
        allow_write=True,
        image_mode=True,
        image_model="dm:custom_flux_dev.gguf",
    )
    assert "custom_flux_dev.gguf" in sp
    assert "NoctQ V4" not in sp


def test_media_models_api_and_config_persistence(tmp_path, monkeypatch):
    import json
    import web_agent
    from starlette.testclient import TestClient

    ck = tmp_path / "ACE" / "checkpoints"
    (ck / "acestep-v15-turbo").mkdir(parents=True)
    (ck / "acestep-v15-turbo" / "model.safetensors").write_bytes(b"t")
    (ck / "acestep-5Hz-lm-1.7B").mkdir(parents=True)
    (ck / "acestep-5Hz-lm-1.7B" / "model.safetensors").write_bytes(b"l")
    (ck / "vae").mkdir(parents=True)
    monkeypatch.setattr(mg, "CHECKPOINTS_DIR", ck)

    fake_state_file = tmp_path / "ui_state.json"
    monkeypatch.setattr(web_agent, "STATE_FILE", fake_state_file)
    app = web_agent.create_app("http://127.0.0.1:8080/v1", no_mcp=True, start_passive=True)
    c = TestClient(app, client=("127.0.0.1", 50000))
    r = c.get("/api/media/models")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert len(body["image_gen"]["models"]) >= 3
    assert len(body["music_gen"]["dit_models"]) >= 1
    assert len(body["music_gen"]["lm_models"]) >= 1

    p = c.post(
        "/api/config",
        json={
            "image_model": "ckpt:my_custom_sdxl.safetensors",
            "music_model": "acestep-v15-turbo",
            "music_lm_model": "acestep-5Hz-lm-1.7B",
        },
    )
    assert p.status_code == 200
    s = c.get("/api/state")
    assert s.status_code == 200
    sbody = s.json()
    assert sbody["image_model"] == "ckpt:my_custom_sdxl.safetensors"
    assert sbody["music_model"] == "acestep-v15-turbo"
    assert sbody["music_lm_model"] == "acestep-5Hz-lm-1.7B"
    assert "dit_models" in sbody["music_gen"]
    assert "lm_models" in sbody["music_gen"]
    assert "external_audio" in sbody["music_gen"]
    saved = json.loads(fake_state_file.read_text(encoding="utf-8"))
    assert saved["image_model"] == "ckpt:my_custom_sdxl.safetensors"
    assert saved["music_model"] == "acestep-v15-turbo"
    assert saved["music_lm_model"] == "acestep-5Hz-lm-1.7B"


def test_music_stop_server_cleans_pid_and_state(tmp_path, monkeypatch):
    pid_file = tmp_path / "acestep.pid"
    state_file = tmp_path / "acestep_active.json"
    pid_file.write_text("98765", encoding="utf-8")
    state_file.write_text('{"dit":"t","lm":"l"}', encoding="utf-8")
    monkeypatch.setattr(mg, "ACESTEP_PID_FILE", pid_file)
    monkeypatch.setattr(mg, "ACESTEP_STATE_FILE", state_file)
    monkeypatch.setattr(mg, "_read_pid", lambda: 98765)
    killed = []
    monkeypatch.setattr(mg.core_paths, "kill_process_tree", lambda pid, timeout=5.0: killed.append(pid))
    assert mg.stop_server() is True
    assert killed == [98765]
    assert not pid_file.exists()
    assert not state_file.exists()
