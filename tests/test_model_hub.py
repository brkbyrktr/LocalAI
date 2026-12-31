from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from core import hardware_profiler as hp, model_hub as hub


def test_estimate_model_fit_tiers():
    gib = 1024 ** 3
    hw_8g = {"ram_total_gb": 32.0, "disk_free_gb": 100.0, "gpu": {"vram_total_gb": 8.0, "backend": "cuda"}}
    assert hp.estimate_model_fit(int(4.5 * gib), hw_8g)["fit_level"] == "full_gpu"
    assert hp.estimate_model_fit(int(16.0 * gib), hw_8g, is_moe=True)["fit_level"] == "hybrid_offload"
    assert hp.estimate_model_fit(int(70.0 * gib), hw_8g)["fit_level"] == "incompatible"

    hw_cpu = {"ram_total_gb": 16.0, "disk_free_gb": 50.0, "gpu": {"vram_total_gb": 0.0, "backend": "cpu"}}
    assert hp.estimate_model_fit(int(4.0 * gib), hw_cpu)["fit_level"] == "cpu_only"


def test_group_multi_part_gguf_and_mmproj():
    gib = 1024 ** 3
    siblings = [
        {"rfilename": "MyModel-Q4_K_M-00001-of-00002.gguf", "size": 3 * gib},
        {"rfilename": "MyModel-Q4_K_M-00002-of-00002.gguf", "size": 2 * gib},
        {"rfilename": "mmproj-MyModel-F16.gguf", "size": int(0.8 * gib)},
        {"rfilename": "README.md", "size": 1000},
    ]
    hw = {"ram_total_gb": 32.0, "disk_free_gb": 80.0, "gpu": {"vram_total_gb": 12.0, "backend": "cuda"}}
    res = hub.group_gguf_files(siblings, hw=hw)
    assert res["has_vision"] is True
    assert len(res["variants"]) == 1
    v = res["variants"][0]
    assert v["quant"] == "Q4_K_M"
    assert len(v["files"]) == 2
    assert v["total_bytes"] == 5 * gib
    assert v["mmproj"] == "mmproj-MyModel-F16.gguf"
    assert v["fit"]["fit_level"] == "full_gpu"


def test_download_manager_range_and_preset(tmp_path: Path):
    payload = b"GGUF_DEMO_DATA_" * 4096

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                start = int(rng[6:].split("-")[0])
                chunk = payload[start:]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(payload)-1}/{len(payload)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
            else:
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        models_dir = tmp_path / "models"
        models_dir.mkdir()
        # Pre-seed partial file to verify HTTP Range resume!
        (models_dir / "demo-q4.gguf.part").write_bytes(payload[:100])
        preset_file = tmp_path / "models-preset.ini"

        dm = hub.DownloadManager(models_dir=models_dir, preset_file=preset_file)
        job = dm.start_download(
            repo_id="test/repo",
            model_id="demo-q4",
            files=["demo-q4.gguf"],
            total_bytes=len(payload),
            preset_params={"n-gpu-layers": "99", "ctx-size": "32768"},
            url_builder=lambda _r, f: f"http://127.0.0.1:{port}/{f}",
        )
        import time
        for _ in range(50):
            if job.status in ("completed", "error"):
                break
            time.sleep(0.1)
        assert job.status == "completed", job.error
        assert (models_dir / "demo-q4.gguf").read_bytes() == payload
        assert preset_file.is_file() and "[demo-q4]" in preset_file.read_text(encoding="utf-8")
        installed = hub.list_installed_models(models_dir=models_dir, preset_file=preset_file)
        assert len(installed) == 1 and installed[0]["id"] == "demo-q4"
    finally:
        srv.shutdown()
        srv.server_close()


def test_non_chat_audiocpp_gguf_filtered_from_installed_models(tmp_path: Path):
    import struct

    def _gguf_str(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    # Minimal valid GGUF v3 header with general.architecture = "audiocpp"
    blob = (
        b"GGUF"
        + struct.pack("<IQQ", 3, 0, 1)
        + _gguf_str("general.architecture")
        + struct.pack("<I", 8)
        + _gguf_str("audiocpp")
    )
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    bad_gguf = models_dir / "language_model_bf16.gguf"
    bad_gguf.write_bytes(blob)

    preset_file = tmp_path / "models-preset.ini"
    preset_file.write_text(f"[language_model_bf16]\nmodel = {bad_gguf}\n", encoding="utf-8")

    is_nc, arch = hub.is_non_chat_gguf(bad_gguf)
    assert is_nc is True and arch == "audiocpp"
    assert hub.list_installed_models(models_dir=models_dir, preset_file=preset_file) == []
