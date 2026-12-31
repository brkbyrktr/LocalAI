"""Tests for audio.cpp runtime discovery, package inspection, CLI routing, and API routes."""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import audiocpp_engine as ac
import music_gen as mg


def _write_minimal_gguf(path: Path, kv: dict[str, str]) -> None:
    def _enc_str(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    buf = bytearray()
    buf.extend(b"GGUF")
    buf.extend(struct.pack("<IQQ", 3, 0, len(kv)))
    for k, v in kv.items():
        buf.extend(_enc_str(k))
        buf.extend(struct.pack("<I", 8))  # GGUF string type
        buf.extend(_enc_str(v))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(buf))


def _minimax_spec_json() -> str:
    return json.dumps({
        "schema_version": 1,
        "family": "minimax_music3",
        "display_name": "MiniMax Music 3",
        "package_defaults": {"download": {"repo": "audio-cpp/MiniMax-Music3-GGUF"}},
        "ui": {"recommended_package": "minimax_music3_q4_0"},
        "packages": [
            dict(id=pid, files=pkg["files"])
            for pid, pkg in ac.AUDIOCPP_KNOWN_PACKAGES.items()
        ],
    })


def test_read_audiocpp_gguf_metadata_and_incomplete_detection(tmp_path, monkeypatch):
    models_dir = tmp_path / "models"
    lm = models_dir / "language_model_bf16.gguf"
    _write_minimal_gguf(
        lm,
        {
            "general.architecture": "audiocpp",
            "general.name": "MiniMax-Music",
            "audiocpp.model_spec.family": "minimax_music3",
            "audiocpp.model_spec.json": _minimax_spec_json(),
        },
    )
    monkeypatch.setattr(ac.core_paths, "MODELS_DIR", models_dir)
    monkeypatch.setattr(ac.core_paths, "DATA_DIR", tmp_path)

    info = ac.discover_audiocpp_models()
    assert info["models"] == []
    assert len(info["incomplete"]) == 1
    inc = info["incomplete"][0]
    assert inc["family"] == "minimax_music3"
    assert inc["recommended_package"] == "minimax_music3_q4_0"
    assert len(inc["missing_files"]) == 12


def test_complete_minimax_package_discovery_and_session_options(tmp_path, monkeypatch):
    models_dir = tmp_path / "models"
    pkg_dir = models_dir / "MiniMax-Music3-GGUF"
    for rel in ac.AUDIOCPP_KNOWN_PACKAGES["minimax_music3_q8_0"]["files"]:
        fp = pkg_dir / rel
        if rel.endswith("language_model_q8_0.gguf"):
            _write_minimal_gguf(
                fp,
                {
                    "general.architecture": "audiocpp",
                    "general.name": "MiniMax-Music",
                    "audiocpp.model_spec.family": "minimax_music3",
                    "audiocpp.model_spec.json": _minimax_spec_json(),
                },
            )
        else:
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(b"ok")

    monkeypatch.setattr(ac.core_paths, "MODELS_DIR", models_dir)
    monkeypatch.setattr(ac.core_paths, "DATA_DIR", tmp_path)

    info = ac.discover_audiocpp_models()
    assert len(info["models"]) == 1
    m = info["models"][0]
    assert m["id"] == "audiocpp:MiniMax-Music3-GGUF"
    assert m["package_id"] == "minimax_music3_q8_0"

    opts = ac._resolve_minimax_cli_opts(pkg_dir, "[verse] Selam", 25.0, 28, 7)
    joined = " ".join(opts)
    assert "minimax_music3.mem_saver=true" in joined
    assert "minimax_music3.language_model_gguf=language_model_q8_0.gguf" in joined
    assert "minimax_music3.rvq_depth_decoder_gguf=rvq_depth_decoder_q8_0.gguf" in joined
    assert "minimax_music3.flow_transformer_gguf=transformer_q8_0.gguf" in joined
    assert "lyrics=[verse] Selam" in joined
    assert "duration_sec=25.0" in joined
    assert "num_inference_steps=28" in joined
    assert "seed=7" in joined


def test_standalone_single_file_audiocpp_model(tmp_path, monkeypatch):
    models_dir = tmp_path / "models"
    fp = models_dir / "my_synth.gguf"
    _write_minimal_gguf(
        fp,
        {
            "general.architecture": "audiocpp",
            "general.name": "My Synth",
            "audiocpp.model_spec.family": "my_synth",
        },
    )
    monkeypatch.setattr(ac.core_paths, "MODELS_DIR", models_dir)
    monkeypatch.setattr(ac.core_paths, "DATA_DIR", tmp_path)

    info = ac.discover_audiocpp_models()
    assert [m["id"] for m in info["models"]] == ["audiocpp:my_synth.gguf"]
    assert info["models"][0]["family"] == "my_synth"


def test_music_gen_routes_audiocpp_model_and_preserves_id(tmp_path, monkeypatch):
    assert mg.normalize_music_model("audiocpp:MiniMax-Music3-GGUF") == "audiocpp:MiniMax-Music3-GGUF"
    assert mg.normalize_music_model("audiocpp:../evil") == ""

    called = {}

    def _fake_gen(**kw):
        called.update(kw)
        if kw.get("unload_llm_fn"):
            kw["unload_llm_fn"]()
        out = tmp_path / "out.mp3"
        out.write_bytes(b"mp3data")
        return out, b"mp3data"

    monkeypatch.setattr(ac, "generate_audiocpp_music", _fake_gen)
    unloaded = []
    dest, raw = mg.generate_local_music(
        prompt="bright synth pop",
        lyrics="[chorus] Hey",
        duration_seconds=30.0,
        steps=8,
        dit_model="audiocpp:MiniMax-Music3-GGUF",
        unload_llm_fn=lambda: unloaded.append(True),
    )
    assert dest.is_file() and raw == b"mp3data"
    assert called["model_id"] == "audiocpp:MiniMax-Music3-GGUF"
    assert called["steps"] == 30  # upgraded from ACE-Step turbo 8 -> flow default 30
    assert unloaded == [True]


def test_loose_hardlinked_gguf_hidden_when_package_complete(tmp_path, monkeypatch):
    models_dir = tmp_path / "models"
    pkg_dir = models_dir / "MiniMax-Music3-GGUF"
    loose_lm = models_dir / "language_model_bf16.gguf"
    _write_minimal_gguf(
        loose_lm,
        {
            "general.architecture": "audiocpp",
            "general.name": "MiniMax-Music",
            "audiocpp.model_spec.family": "minimax_music3",
            "audiocpp.model_spec.json": _minimax_spec_json(),
        },
    )
    for rel in ac.AUDIOCPP_KNOWN_PACKAGES["minimax_music3_bf16"]["files"]:
        fp = pkg_dir / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith("language_model_bf16.gguf"):
            fp.write_bytes(loose_lm.read_bytes())
        else:
            fp.write_bytes(b"ok")

    monkeypatch.setattr(ac.core_paths, "MODELS_DIR", models_dir)
    monkeypatch.setattr(ac.core_paths, "DATA_DIR", tmp_path)

    info = ac.discover_audiocpp_models()
    assert len(info["models"]) == 1
    assert info["incomplete"] == []
    assert "install" in info and "total_package_bytes" in info["install"]


def test_real_byte_weighted_progress_calculation():
    # 12 tiny files done (1 GB) + 13th file (9 GB) at 3 GB downloaded => 4 / 10 GB = 40.0%, NOT 94.9%!
    pct = ac.AudioCppPackageInstaller._calc_percent(4 * 1024**3, 10 * 1024**3, 13, 13, 1 / 3)
    assert pct == 40.0
    # Fallback when total size unknown
    fb = ac.AudioCppPackageInstaller._calc_percent(100, 0, 13, 13, 0.5)
    assert fb == 96.2


def test_audiocpp_api_routes():
    import web_agent
    from starlette.testclient import TestClient

    app = web_agent.create_app("http://127.0.0.1:8080/v1", no_mcp=True, start_passive=True)
    c = TestClient(app, client=("127.0.0.1", 50000))
    r = c.get("/api/media/audiocpp/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "runtime" in body and "packages" in body and "install" in body

    bad = c.post("/api/media/audiocpp/install", json={"package_id": "nonexistent_pkg"})
    assert bad.status_code == 400

    can = c.post("/api/media/audiocpp/cancel")
    assert can.status_code == 200

    mm = c.get("/api/media/models")
    assert mm.status_code == 200
    mbody = mm.json()
    assert "audiocpp" in mbody["music_gen"]
    assert "audiocpp_models" in mbody["music_gen"]
