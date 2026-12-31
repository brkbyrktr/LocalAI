"""Unit & smoke tests for Skydive desktop vision, safety guard, batch executor, and UIA discovery."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import desktop_control, desktop_safety, desktop_uia, desktop_vision


def test_capture_frame_coordinate_mapping_roundtrip():
    frame = desktop_vision.CaptureFrame(
        image_bytes=b"",
        b64="",
        mime="image/jpeg",
        orig_left=1920,
        orig_top=0,
        orig_width=2560,
        orig_height=1440,
        scaled_width=1280,
        scaled_height=720,
        monitor_index=2,
        capture_ms=12.0,
        frame_hash=b"",
        changed=True,
    )
    px, py = frame.to_physical(640, 360)
    assert (px, py) == (1920 + 1280, 720)
    sx, sy = frame.to_scaled(px, py)
    assert (sx, sy) == (640, 360)


def test_frame_diff_and_set_of_mark():
    img1 = Image.new("RGB", (320, 180), (10, 10, 10))
    img2 = Image.new("RGB", (320, 180), (10, 10, 10))
    img3 = Image.new("RGB", (320, 180), (240, 240, 240))
    h1 = desktop_vision._compute_thumb_hash(img1)
    h2 = desktop_vision._compute_thumb_hash(img2)
    h3 = desktop_vision._compute_thumb_hash(img3)
    assert desktop_vision.frame_diff_ratio(h1, h2) == 0.0
    assert desktop_vision.frame_diff_ratio(h1, h3) == 1.0

    els = [{"id": 1, "rect": (20, 20, 120, 60), "name": "Tamam"}]
    annotated = desktop_vision.draw_set_of_mark(img1, els, orig_left=0, orig_top=0, orig_width=320, orig_height=180)
    assert annotated.size == img1.size
    assert annotated.tobytes() != img1.convert("RGBA").tobytes()


def test_safety_blocklist_and_sensitive_classifier():
    assert desktop_safety.is_blocked_window("KeePassXC - Veritabanı")
    assert desktop_safety.is_blocked_window("Bitwarden Vault")
    assert not desktop_safety.is_blocked_window("Visual Studio Code")

    assert desktop_safety.classify_sensitive_action("Tıkla", element={"is_password": True, "name": "Parola"})
    assert desktop_safety.classify_sensitive_action("Tıkla", window_title="Banka", element={"name": "Onayla ve Öde"})
    assert desktop_safety.classify_sensitive_action("Tıkla", window_title="Not Defteri", element={"name": "Kaydet"}) is None
    assert desktop_safety.classify_sensitive_action("Tıkla left (120,240)", window_title="Visual Studio Code", element={"name": "Dosya"}) is None
    assert desktop_safety.classify_sensitive_action("Tıkla left (120,240)", window_title="Dosya Gezgini", element={"name": "Kalıcı Sil"}) is not None


def test_batch_executor_respects_stop_guard():
    seen: list[str] = []
    stops = iter([None, "Esc×2 durdurdu"])

    def exec_fn(act):
        seen.append(act["type"])
        return True, f"ok:{act['type']}"

    ok, logs = desktop_control.execute_batch_actions(
        [{"type": "click"}, {"type": "type"}, {"type": "hotkey"}],
        executor_fn=exec_fn,
        should_stop_fn=lambda: next(stops, "stopped"),
    )
    assert not ok
    assert seen == ["click"]
    assert any("durduruldu" in line.lower() for line in logs)


@pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="Requires active display server")
def test_live_mss_capture_and_uia_smoke():
    vis = desktop_vision.DesktopVision(max_dim=960, jpeg_quality=72)
    mons = vis.list_monitors()
    assert len(mons) >= 1
    frame = vis.capture(monitor_index=1)
    assert frame.orig_width > 0 and frame.orig_height > 0
    assert frame.b64
    assert frame.capture_ms < 400.0
    wins = desktop_uia.list_windows(max_items=10)
    assert isinstance(wins, list)

    # Verify UIA-first mode skips image capture entirely
    from core import skydive_engine
    txt, imgs = skydive_engine.SKYDIVE.observe(include_uia=True, include_image=False)
    assert "UIA-First" in txt
    assert imgs == []


def test_synthetic_mouse_segment_prevents_false_pause():
    import time
    guard = desktop_safety.SkydiveSafetyGuard()
    events: list[tuple[bool, str]] = []
    guard.set_callbacks(on_pause_change=lambda p, r: events.append((p, r)))
    guard.active = True
    guard.stopped = False
    guard.paused = False

    now = time.monotonic()
    # Large synthetic jump from (100, 100) to (900, 100)
    guard.begin_synthetic_move((100, 100), (900, 100))
    # Intermediate cursor position read by 50Hz watcher MUST NOT pause
    assert guard.should_pause_for_cursor((100, 100), (100, 100), 35, now) is False
    assert guard.should_pause_for_cursor((520, 108), (100, 100), 35, now) is False
    # Real perpendicular user movement far off synthetic path MUST pause
    assert guard.should_pause_for_cursor((520, 260), (520, 108), 35, now) is True
    guard.end_synthetic_move((900, 100))
    guard.pause("Fiziksel fare hareketi", notify=True)
    time.sleep(0.05)
    assert events and events[-1][0] is True


def test_skydive_config_cache_and_legacy_auto_hide(tmp_path, monkeypatch):
    import json
    cfg_file = tmp_path / "skydive.json"
    cfg_file.write_text(json.dumps({"auto_hide": False, "mouse_override_px": 50}), encoding="utf-8")
    monkeypatch.setattr(desktop_safety, "SKYDIVE_CONFIG_FILE", cfg_file)
    with desktop_safety._CFG_LOCK:
        desktop_safety._CFG_CACHE = None

    cfg = desktop_safety.load_skydive_config()
    assert cfg["auto_hide_window"] is False
    assert cfg["mouse_override_px"] == 50
    assert cfg["default_monitor"] == 1
    # Mutating returned blocked_apps must NOT mutate cache
    cfg["blocked_apps"].append("injected")
    assert "injected" not in desktop_safety.load_skydive_config()["blocked_apps"]

    saved = desktop_safety.save_skydive_config({"auto_hide_window": True, "default_monitor": 2})
    assert saved["auto_hide_window"] is True
    assert saved["default_monitor"] == 2
    assert desktop_safety.load_skydive_config()["default_monitor"] == 2


@pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="Requires active display server")
def test_vision_return_raw_bytes_excludes_som_badges():
    vis = desktop_vision.DesktopVision(max_dim=640, jpeg_quality=75)
    fake_el = [{"id": 1, "rect": (40, 40, 240, 120), "name": "Button"}]
    frame = vis.capture(monitor_index=1, som_elements=fake_el, return_raw_bytes=True)
    assert frame.raw_image_bytes
    assert frame.raw_image_bytes != frame.image_bytes
    assert frame.raw_width == frame.scaled_width
    assert frame.raw_height == frame.scaled_height


def test_uia_format_reserves_ocr_quota_and_cache_copy():
    uia_els = [{"id": i, "role": "button", "name": f"Btn{i}", "value": "", "cx": i * 10, "cy": 100, "source": "uia"} for i in range(1, 61)]
    ocr_els = [{"id": 61, "role": "text", "name": "OnScreenOCR", "value": "", "cx": 400, "cy": 500, "source": "ocr"}]
    tbl = desktop_uia.format_elements_table(uia_els + ocr_els)
    assert "OnScreenOCR" in tbl


def test_engine_hook_remove_and_state_listener_and_audit(tmp_path, monkeypatch):
    import time
    from core import skydive_audit, skydive_engine as se

    audit_file = tmp_path / "skydive_audit.jsonl"
    monkeypatch.setattr(skydive_audit, "AUDIT_LOG_FILE", audit_file)

    eng = se.SkydiveEngine()
    fired: list[str] = []
    states: list[dict] = []

    def hook():
        fired.append("stop")

    eng.add_external_stop_hook(hook)
    eng.add_state_listener(lambda st: states.append(st))
    eng.start("test")
    # Simulate emergency stop firing twice -> hook fires only ONCE
    eng.stop("Esc×2 acil durdurma", trigger_external=True)
    eng.stop("Esc×2 acil durdurma", trigger_external=True)
    time.sleep(0.05)
    assert fired == ["stop"]
    assert any(s["active"] is False and s["stopped"] is True for s in states)

    # Removing hook prevents subsequent calls
    eng.remove_external_stop_hook(hook)
    fired.clear()
    eng.reset_for_new_turn()
    eng.start("test2")
    eng.stop("again", trigger_external=True)
    time.sleep(0.05)
    assert fired == []

    # Audit log masks redacted entries
    skydive_audit.log_action("desktop_type", window="Login", outcome="ok", detail="supersecret", redacted=True)
    recent = skydive_audit.read_recent(10)
    assert any(r["tool"] == "desktop_type" and r["detail"] == "***" for r in recent)
