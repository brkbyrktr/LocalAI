from __future__ import annotations

from pathlib import Path

from core import mobile_connect as mc, security as sec


def test_mobile_connect_urls_qr_and_pair_html(tmp_path: Path):
    apk = tmp_path / "mobile" / "LocalAIStudio-arm64.apk"
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b"x" * 200_000)

    found = mc.find_apk_path(app_root=tmp_path)
    assert found == apk

    urls = mc.build_mobile_urls("http://192.168.1.27:8787", token="tok_abc123")
    assert urls["pair_url"] == "http://192.168.1.27:8787/mobile/pair?token=tok_abc123"
    assert urls["apk_url"] == "http://192.168.1.27:8787/api/mobile/apk?token=tok_abc123"
    assert urls["web_url"] == "http://192.168.1.27:8787/?token=tok_abc123"
    assert (
        urls["deep_link_url"]
        == "localai://pair?url=http%3A%2F%2F192.168.1.27%3A8787&token=tok_abc123"
    )

    urls_no_tok = mc.build_mobile_urls("http://192.168.1.27:8787")
    assert urls_no_tok["deep_link_url"] == "localai://pair?url=http%3A%2F%2F192.168.1.27%3A8787"

    svg = mc.render_qr_svg(urls["pair_url"])
    assert "<svg" in svg and "</svg>" in svg and "viewBox=" in svg

    page = mc.render_mobile_pair_html(
        base_url="http://192.168.1.27:8787",
        token="tok_abc123",
        apk_available=True,
        apk_name="LocalAIStudio-arm64.apk",
        apk_size_mb=23.0,
    )
    assert "com.localai.studio" in page
    assert "LocalAIStudio-arm64.apk" in page
    assert "tok_abc123" in page
    assert "/api/mobile/apk?token=tok_abc123" in page
    assert "localai://pair?url=http%3A%2F%2F192.168.1.27%3A8787&amp;token=tok_abc123" in page


def test_security_extract_token_from_cookie():
    assert sec.extract_token({"cookie": "foo=1; localai_token=secret_xyz"}, b"") == "secret_xyz"
    assert sec.extract_token({"authorization": "Bearer hdr_tok"}, b"") == "hdr_tok"
    assert sec.extract_token({}, b"token=qs_tok") == "qs_tok"


def test_mobile_pair_html_uses_safe_data_copy_and_allows_zoom():
    tricky_token = "tok'quote\"amp&<tag>"
    page = mc.render_mobile_pair_html(
        base_url="http://192.168.1.27:8787",
        token=tricky_token,
        apk_available=False,
    )
    assert "maximum-scale" not in page
    assert "onclick=" not in page
    assert 'data-copy="tok&#x27;quote&quot;amp&amp;&lt;tag&gt;"' in page
    assert 'document.querySelectorAll("[data-copy]")' in page


def test_serve_index_syncs_and_clears_httponly_cookie(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    import web_agent

    monkeypatch.setattr(
        web_agent.core_sec,
        "load_security_config",
        lambda: {"lan_enabled": True, "lan_require_token": True, "lan_token": "tok_sync_99", "allowed_roots": []},
    )

    req_set = SimpleNamespace(headers={"X-LocalAI-Token": "tok_sync_99"})
    resp_set = asyncio.run(web_agent.serve_index(req_set))
    cookie_set = resp_set.headers.get("set-cookie", "")
    assert "localai_token=tok_sync_99" in cookie_set
    assert "HttpOnly" in cookie_set

    req_bad = SimpleNamespace(headers={"X-LocalAI-Token": "wrong_tok"})
    resp_bad = asyncio.run(web_agent.serve_index(req_bad))
    assert "localai_token=" not in resp_bad.headers.get("set-cookie", "")

    req_clear = SimpleNamespace(headers={"X-LocalAI-Clear-Token": "1"})
    resp_clear = asyncio.run(web_agent.serve_index(req_clear))
    cookie_clear = resp_clear.headers.get("set-cookie", "")
    assert "localai_token=" in cookie_clear and "Max-Age=0" in cookie_clear


def test_ios_urls_detection_ipa_discovery_and_pair_html(tmp_path: Path):
    ipa = tmp_path / "mobile" / "LocalAIStudio.ipa"
    ipa.parent.mkdir(parents=True)
    ipa.write_bytes(b"z" * 200_000)
    assert mc.find_ipa_path(app_root=tmp_path) == ipa

    assert mc.detect_mobile_os("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)") == "ios"
    assert mc.detect_mobile_os("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X)") == "ios"
    assert mc.detect_mobile_os("Mozilla/5.0 (Linux; Android 15; Pixel 9)") == "android"

    urls = mc.build_mobile_urls("http://192.168.1.27:8787", token="tok_ios")
    assert urls["ios_pair_url"] == "http://192.168.1.27:8787/mobile/pair?os=ios&token=tok_ios"
    assert urls["ipa_url"] == "http://192.168.1.27:8787/api/mobile/ipa?token=tok_ios"

    ios_pwa_page = mc.render_mobile_pair_html(
        base_url="http://192.168.1.27:8787",
        token="tok_ios",
        apk_available=True,
        ipa_available=False,
        preferred_os="ios",
    )
    assert 'data-os="ios"' in ios_pwa_page
    assert "Ana Ekrana Ekle" in ios_pwa_page
    assert 'id="paneAndroid" hidden' in ios_pwa_page
    assert 'id="paneIos"' in ios_pwa_page and 'id="paneIos" hidden' not in ios_pwa_page
    assert "rel=\"icon\"" in ios_pwa_page
    assert "maximum-scale" not in ios_pwa_page
    assert "onclick=" not in ios_pwa_page

    ios_ipa_page = mc.render_mobile_pair_html(
        base_url="http://192.168.1.27:8787",
        token="tok_ios",
        ipa_available=True,
        ipa_name="LocalAIStudio.ipa",
        ipa_size_mb=18.5,
        preferred_os="ios",
    )
    assert "/api/mobile/ipa?token=tok_ios" in ios_ipa_page
    assert "18.5 MB" in ios_ipa_page
