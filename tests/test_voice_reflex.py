"""Unit tests for the zero-LLM Reflex fast-path voice command router."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import voice_reflex


def test_reflex_time_and_date_instant():
    r1 = voice_reflex.try_handle("Saat kaç?")
    assert r1["handled"] is True
    assert "Saat " in r1["reply"]
    r2 = voice_reflex.try_handle("Bugün günlerden ne")
    assert r2["handled"] is True
    assert "Bugün " in r2["reply"]


def test_reflex_app_name_resolution_with_turkish_suffixes():
    from core import desktop_apps
    if sys.platform == "win32":
        assert desktop_apps.resolve_installed_app("not defterini") is not None
        assert desktop_apps.resolve_installed_app("hesap makinesini") is not None
        assert desktop_apps.resolve_installed_app("chrome'u") is not None
    assert desktop_apps.resolve_site_url("youtube'u") == "https://www.youtube.com"
    assert desktop_apps.resolve_installed_app("olmayan_xyz_uygulama_999") is None


def test_reflex_does_not_hijack_compound_requests():
    assert voice_reflex.try_handle("Not defterini aç ve toplantı notlarını yaz")["handled"] is False
    assert voice_reflex.try_handle("Chrome'u açıp haberleri ara")["handled"] is False
    assert voice_reflex.try_handle("Bu dosyayı incele ve özetle")["handled"] is False


def test_reflex_hotkeys_mocked(monkeypatch):
    sent = []
    monkeypatch.setattr(voice_reflex.se.SKYDIVE.controller, "hotkey", lambda combo: sent.append(combo) or combo)
    r = voice_reflex.try_handle("yeni sekme aç")
    assert r["handled"] is True
    assert sent == ["ctrl+t"]
    r2 = voice_reflex.try_handle("kopyala")
    assert r2["handled"] is True
    assert sent[-1] == "ctrl+c"
    r3 = voice_reflex.try_handle("sesi kapat")
    assert r3["handled"] is True
    assert sent[-1] == "volumemute"
