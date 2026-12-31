"""Tests for Skydive Pro OS-Master upgrades: 233+ StartApps, sites, VK_MAP, OCR, Groq hallucination filter, and Anti-Hallucination Guard."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import local_agent as la
from core import desktop_apps, desktop_control, desktop_ocr, desktop_system, voice_reflex, voice_stt


def test_site_search_settings_and_app_resolution():
    assert desktop_apps.resolve_site_url("youtube") == "https://www.youtube.com"
    assert desktop_apps.resolve_site_url("youtube'u") == "https://www.youtube.com"
    assert desktop_apps.resolve_site_url("github.com") == "https://github.com"
    assert "search_query=lo-fi" in (desktop_apps.resolve_search_url("youtube", "lo-fi") or "")
    assert desktop_apps.resolve_settings_uri("wifi") == "ms-settings:network-wifi"
    assert desktop_apps.resolve_settings_uri("bluetooth") == "ms-settings:bluetooth"

    if sys.platform == "win32":
        apps = desktop_apps.ensure_app_index()
        assert len(apps) >= 10
        assert desktop_apps.resolve_installed_app("not defterini") is not None
        assert desktop_apps.resolve_installed_app("hesap makinesini") is not None


def test_vk_map_has_media_volume_and_extended_keys():
    for key in ("volumemute", "volumeup", "volumedown", "playpause", "nexttrack", "prevtrack", "printscreen", "win"):
        vk = desktop_control._vk_for_key(key)
        assert vk is not None and vk > 0
        assert vk in desktop_control.EXTENDED_VKS


def test_reflex_opens_youtube_and_searches_without_llm(monkeypatch):
    calls = []
    monkeypatch.setattr(
        voice_reflex.da,
        "open_target",
        lambda target, kind="auto": calls.append((target, kind)) or {"ok": True, "kind": "url", "target": target, "message": f"Açıldı: {target}"},
    )
    r1 = voice_reflex.try_handle("youtube aç")
    assert r1["handled"] is True
    assert calls[-1][0] == "youtube"
    r2 = voice_reflex.try_handle("youtube'da Tarkan ara")
    assert r2["handled"] is True
    assert calls[-1][0].startswith("youtube:")
    # Complex compound task must still fall through to LLM
    assert voice_reflex.try_handle("youtube aç ve ilk videoyu özetle")["handled"] is False


def test_cloud_hallucination_filter_catches_altyazi_mk():
    assert voice_stt._is_likely_hallucination("Altyazı M.K.", fast_preview=False) is True
    assert voice_stt._is_likely_hallucination("Yavva.", fast_preview=False) is True
    assert voice_stt._is_likely_hallucination("YouTube aç.", fast_preview=False) is False


def test_desktop_system_info_and_shell_guard():
    info = desktop_system.get_system_info()
    assert "time" in info
    if sys.platform == "win32":
        assert "ram_used_pct" in info
    assert desktop_system.is_mutating_shell_command("Remove-Item foo.txt") is True
    assert desktop_system.is_mutating_shell_command("Get-Date") is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows WinRT OCR only")
def test_winrt_ocr_smoke_on_generated_image():
    from PIL import Image, ImageDraw, ImageFont
    import io
    img = Image.new("RGB", (400, 120), (255, 255, 255))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 36)
    except Exception:
        font = ImageFont.load_default()
    d.text((20, 35), "Skydive Test", fill=(0, 0, 0), font=font)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    items = desktop_ocr.ocr_image_bytes(buf.getvalue(), orig_left=100, orig_top=50, scale_x=1.0, scale_y=1.0)
    joined = " ".join(it["name"] for it in items).lower()
    assert "skydive" in joined or "test" in joined
    if items:
        assert items[0]["cx"] >= 100 and items[0]["cy"] >= 50


def test_anti_hallucination_guard_forces_tool_call(monkeypatch):
    seen_kwargs = []
    responses = [
        # Step 1: Model lies without calling any tool!
        (SimpleNamespace(content="YouTube açıldı.", tool_calls=None, reasoning_content=None), "stop", False),
        # Step 2: Forced tool_choice='required' -> model actually calls desktop_open!
        (SimpleNamespace(
            content="",
            tool_calls=[SimpleNamespace(id="tc1", function=SimpleNamespace(name="desktop_open", arguments='{"target":"youtube"}'))],
            reasoning_content=None,
        ), "tool_calls", False),
        # Step 3: Honest summary after real tool result
        (SimpleNamespace(content="YouTube tarayıcıda açıldı.", tool_calls=None, reasoning_content=None), "stop", False),
    ]

    def fake_call(client, kwargs, callbacks, agent_label):
        seen_kwargs.append(dict(kwargs))
        return responses.pop(0)

    monkeypatch.setattr(la, "_call_completion", fake_call)
    monkeypatch.setattr(la.skydive_mod.SKYDIVE, "execute_action", lambda name, args, confirm_cb=None: (True, "Tarayıcıda açıldı: https://www.youtube.com", []))

    tools, dmap = la.build_builtin_tools(False, False, la.MCPManager(), skydive_mode=True)
    msgs = [{"role": "system", "content": "Skydive"}, {"role": "user", "content": "youtube aç"}]
    res = la.run_turn(SimpleNamespace(base_url="http://127.0.0.1:8080/v1"), "mock", msgs, tools, la.ScopeGuard(ROOT), la.MCPManager(), dmap, False, False, False, True, False, max_steps=5, skydive_mode=True, show_spinner=False, print_final_panel=False)
    assert seen_kwargs[1].get("tool_choice") == "required"
    assert "YouTube tarayıcıda açıldı" in res


def test_skydive_stop_never_auto_restarts_and_triggers_hook():
    from core import skydive_engine as se
    eng = se.SkydiveEngine()
    fired = []
    eng.set_external_stop_hook(lambda: fired.append(True))
    eng.start("test")
    eng.stop("HUD Durdur butonu", trigger_external=True)
    import time
    time.sleep(0.05)
    assert fired == [True]
    assert eng.safety.stopped is True
    # Subsequent tool call MUST refuse to auto-restart!
    ok, msg, _ = eng.execute_action("desktop_click", {"x": 10, "y": 10})
    assert ok is False
    assert eng.safety.stopped is True
    assert "Durduruldu" in msg
    # Only explicit reset_for_new_turn clears the stopped latch
    eng.reset_for_new_turn()
    assert eng.safety.stopped is False


def test_skydive_mode_includes_web_search():
    tools, _ = la.build_builtin_tools(False, False, la.MCPManager(), skydive_mode=True)
    names = {t["function"]["name"] for t in tools}
    assert {"desktop_open", "desktop_system", "desktop_shell", "desktop_observe", "web_search", "web_fetch"}.issubset(names)


def test_shell_guard_defensive_aliases_and_safe_pipes():
    assert desktop_system.is_mutating_shell_command("Get-Date") is False
    assert desktop_system.is_mutating_shell_command("Get-Process | Select-Object -First 5 Name") is False
    assert desktop_system.is_mutating_shell_command("Remove-Item foo.txt") is True
    assert desktop_system.is_mutating_shell_command("ri foo.txt") is True
    assert desktop_system.is_mutating_shell_command("Invoke-Expression 'ls'") is True
    assert desktop_system.is_mutating_shell_command("Get-Date; Remove-Item x") is True
    assert desktop_system.is_mutating_shell_command("Get-Date > out.txt") is True
    assert desktop_system.is_mutating_shell_command("powershell -enc AAAA") is True
    assert desktop_system.is_mutating_shell_command("Set-Content a.txt 'hi'") is True
    assert desktop_system.is_mutating_shell_command("Start-Process calc.exe") is True


def test_hotkey_tokenizer_preserves_minus_and_plus():
    assert desktop_control._parse_hotkey_tokens("ctrl+-") == ["ctrl", "-"]
    assert desktop_control._parse_hotkey_tokens("ctrl++") == ["ctrl", "+"]
    assert desktop_control._parse_hotkey_tokens("alt-tab") == ["alt", "tab"]
    assert desktop_control._vk_for_key("-") == 0xBD
    assert desktop_control._vk_for_key("+") == 0xBB


def test_scroll_invalid_element_and_drag_scaled_and_batch_warning():
    from core import skydive_engine as se, desktop_vision as dv
    eng = se.SkydiveEngine()
    # Disable real hardware cursor polling so unit test stays deterministic while user moves mouse
    eng.safety._watch_loop = lambda: None
    eng.start("test")
    ok_s, msg_s, _ = eng.execute_action("desktop_scroll", {"amount": -3, "element_id": 9999})
    assert ok_s is False and "9999" in msg_s

    eng._last_frame = dv.CaptureFrame(
        image_bytes=b"", b64="", mime="image/jpeg",
        orig_left=0, orig_top=0, orig_width=2000, orig_height=1000,
        scaled_width=1000, scaled_height=500, monitor_index=1,
        capture_ms=1.0, frame_hash=b"", changed=True,
    )
    called_drag: list[tuple[int, int, int, int]] = []
    eng.controller.drag = lambda x1, y1, x2, y2, **kw: called_drag.append((x1, y1, x2, y2)) or "dragged"
    ok_d, _, _ = eng.execute_action("desktop_drag", {"x1": 100, "y1": 100, "x2": 500, "y2": 250, "coord_space": "scaled"})
    assert ok_d is True
    assert called_drag == [(200, 200, 1000, 500)]

    acts = [{"type": "wait", "seconds": 0.05}] * 14
    ok_b, msg_b, _ = eng.execute_action("desktop_batch", {"actions": acts})
    assert ok_b is True
    assert "kalan 2 eylem çalıştırılmadı" in msg_b
    eng.stop("done")


def test_clipboard_get_and_reflex_blocked_on_password_manager(monkeypatch):
    from core import skydive_engine as se, desktop_uia as du
    eng = se.SkydiveEngine()
    eng.start("test")
    monkeypatch.setattr(du, "get_foreground_info", lambda: {"hwnd": 1, "title": "KeePassXC Vault", "rect": [0, 0, 100, 100]})
    ok, msg, _ = eng.execute_action("desktop_system", {"action": "clipboard_get"})
    assert ok is False and "Gizlilik koruması" in msg
    eng.stop("done")

    eng.reset_for_new_turn()
    r = voice_reflex.try_handle("kopyala")
    assert r["handled"] is True and r["action"] == "blocked"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows WinRT OCR only")
def test_ocr_works_inside_running_event_loop():
    import asyncio, io
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (360, 100), (255, 255, 255))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32)
    except Exception:
        font = ImageFont.load_default()
    d.text((20, 25), "Loop OCR", fill=(0, 0, 0), font=font)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)

    async def _inside():
        return desktop_ocr.ocr_image_bytes(buf.getvalue())

    items = asyncio.run(_inside())
    joined = " ".join(it["name"] for it in items).lower()
    assert "loop" in joined or "ocr" in joined


def test_voice_session_cleanup_removes_skydive_hook():
    import asyncio
    from core import skydive_engine as se, voice_session as vs_mod

    before = len(se.SKYDIVE._external_stop_hooks)

    async def _run():
        sess = SimpleNamespace(lock=None, passive_mode=False, model="mock")
        ws = SimpleNamespace()
        stt = SimpleNamespace()
        tts = SimpleNamespace()
        vs = vs_mod.VoiceChatSession(sess, ws, stt, tts)
        assert len(se.SKYDIVE._external_stop_hooks) == before + 1
        vs.cleanup()
        assert len(se.SKYDIVE._external_stop_hooks) == before

    asyncio.run(_run())


def test_tr_lower_folds_dotted_capital_i():
    from core import desktop_safety as ds
    assert ds.tr_lower("İNDİRİLENLER VE IŞIK") == "indirilenler ve ışık"


def test_desktop_first_guard_forces_desktop_tool_after_web_search_only(monkeypatch):
    seen_kwargs = []
    responses = [
        # Step 1: Model lazily calls web_search only
        (SimpleNamespace(
            content="",
            tool_calls=[SimpleNamespace(id="ws1", function=SimpleNamespace(name="web_search", arguments='{"query":"YouTube en çok izlenen 10 video"}'))],
            reasoning_content=None,
        ), "tool_calls", False),
        # Step 2: Model tries to finish after web_search with only 3 items
        (SimpleNamespace(content="1. Baby Shark 2. Despacito 3. Wheels on the Bus", tool_calls=None, reasoning_content=None), "stop", False),
        # Step 3: Forced retry with desktop-only tools + required -> model opens YouTube!
        (SimpleNamespace(
            content="",
            tool_calls=[SimpleNamespace(id="dt1", function=SimpleNamespace(name="desktop_open", arguments='{"target":"youtube:en çok izlenen videolar"}'))],
            reasoning_content=None,
        ), "tool_calls", False),
        # Step 4: Final answer
        (SimpleNamespace(content="YouTube açıldı ve sonuçlar görüntülendi.", tool_calls=None, reasoning_content=None), "stop", False),
    ]

    def fake_call(client, kwargs, callbacks, agent_label):
        seen_kwargs.append(dict(kwargs))
        return responses.pop(0)

    monkeypatch.setattr(la, "_call_completion", fake_call)
    monkeypatch.setattr(la, "execute_tool", lambda name, args, *a, **kw: ("Sonuçlar bulundu.", []))

    tools, dmap = la.build_builtin_tools(False, False, la.MCPManager(), skydive_mode=True)
    msgs = [{"role": "system", "content": "Skydive"}, {"role": "user", "content": "youtubeda en çok izlenen 10 videoyu bul"}]
    res = la.run_turn(
        SimpleNamespace(base_url="http://127.0.0.1:8080/v1"), "mock", msgs, tools, la.ScopeGuard(ROOT),
        la.MCPManager(), dmap, False, False, False, True, False,
        max_steps=6, skydive_mode=True, show_spinner=False, print_final_panel=False,
    )
    # Retry step MUST be forced to desktop_* tools only with tool_choice='required'
    retry_tools = {t["function"]["name"] for t in seen_kwargs[2]["tools"]}
    assert seen_kwargs[2].get("tool_choice") == "required"
    assert "web_search" not in retry_tools
    assert "desktop_open" in retry_tools
    assert "YouTube açıldı" in res
