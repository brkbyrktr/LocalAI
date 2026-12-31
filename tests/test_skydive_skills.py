"""Comprehensive tests for Skydive Skills SQLite FTS5 procedural memory, MCP server, agent loop & HTTP API."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import local_agent as la
from core import skydive_audit, skydive_skills as sk
from mcp_manager import MCPManager, MCPToolSpec


def test_builtin_seed_idempotent_and_turkish_fts_recall(tmp_path):
    db = tmp_path / "skills.db"
    sk.ensure_db(db)
    sk.ensure_db(db)
    st = sk.stats(db_path=db)
    assert st["total"] == len(sk.BUILTIN_SKILLS)
    assert st["builtin"] == len(sk.BUILTIN_SKILLS)

    hits_yt = sk.recall_skills("youtubeda en cok izlenen 10 video", domain="desktop", limit=3, db_path=db)
    assert hits_yt and hits_yt[0]["slug"] == "youtube-top-and-search"

    hits_ps = sk.recall_skills("powershell ag ip sorgula", domain="desktop", limit=3, db_path=db)
    assert hits_ps and any(h["slug"] == "powershell-diagnostics-safe" for h in hits_ps)

    hits_code = sk.recall_skills("kod duzenle ve pytest test et", domain="coding", limit=3, db_path=db)
    assert hits_code and any(h["slug"] == "coding-edit-verify" for h in hits_code)


def test_correction_first_lesson_and_feedback_decay(tmp_path):
    db = tmp_path / "skills.db"
    updated = sk.record_lesson(
        "youtube video bulma",
        "Sadece web_search ile 3 sonuç verdi",
        "Önce desktop_open('youtube:...') çağırıp 10 öğe kaydırarak topla.",
        domain="browser",
        db_path=db,
    )
    assert "Düzeltme:" in updated["pitfalls"]
    before_conf = updated["confidence"]

    penalized = sk.record_feedback(updated["id"], succeeded=False, note="Sayfa yüklenmedi", db_path=db)
    assert penalized is not None
    assert penalized["fail_count"] >= 1
    assert penalized["confidence"] < before_conf

    # Unpinned decay check
    old_ts = time.time() - 90 * 86400
    assert sk._compute_confidence(2, 0, False, old_ts, time.time()) < sk._compute_confidence(2, 0, True, old_ts, time.time())


def test_secret_redaction_and_auto_episode_learning(tmp_path):
    db = tmp_path / "skills.db"
    san = sk.sanitize_tool_args("desktop_type", {"text": "benim_sifre_1234", "api_key": "sk-1234567890abcdefghij"})
    assert san["text"] == "***"
    assert san["api_key"] == "***"

    trace = [
        {"name": "desktop_open", "args": {"target": "calc"}, "is_error": False, "error": ""},
        {"name": "desktop_observe", "args": {"include_image": False}, "is_error": True, "error": "timeout"},
        {"name": "desktop_hotkey", "args": {"keys": "ctrl+c"}, "is_error": False, "error": ""},
    ]
    learned = sk.learn_from_episode(
        "ozel hesap makinesi otomasyonu xyz987",
        trace,
        domain="desktop",
        succeeded=True,
        duration_ms=420.0,
        db_path=db,
    )
    assert learned is not None
    assert learned["source"] == "auto"
    assert "timeout" in learned["pitfalls"]
    assert sk.stats(db_path=db)["episodes"] == 1


def test_import_from_audit_distills_recurring_errors(tmp_path, monkeypatch):
    db = tmp_path / "skills.db"
    audit_file = tmp_path / "skydive_audit.jsonl"
    monkeypatch.setattr(skydive_audit, "AUDIT_LOG_FILE", audit_file)
    skydive_audit.log_action("desktop_click", window="Test", outcome="error", detail="bad id")
    skydive_audit.log_action("desktop_click", window="Test", outcome="error", detail="bad id again")
    skydive_audit.log_action("desktop_open", window="Test", outcome="ok", detail="opened")

    res = sk.import_from_audit(limit=50, db_path=db)
    assert res["imported"] == 3
    assert res["ok_entries"] == 1
    assert res["lessons_added"] >= 1


def test_skydive_mode_whitelists_only_safe_mcps_and_includes_skill_tools():
    class FakeMCP:
        def all_tools(self):
            return [
                MCPToolSpec("microsoft-learn", "microsoft_docs_search", "Search MS docs", {"type": "object", "properties": {}}),
                MCPToolSpec("sequential-thinking", "sequentialthinking", "Think step by step", {"type": "object", "properties": {}}),
                MCPToolSpec("rea", "decompile_everything_heavy", "Heavy tool", {"type": "object", "properties": {}}),
            ]

        def direct_openai_tools(self, max_direct=15):
            return [], {}

    sd_tools, sd_map = la.build_builtin_tools(False, False, FakeMCP(), skydive_mode=True)
    sd_names = {t["function"]["name"] for t in sd_tools}
    assert {"skill_recall", "skill_save", "skill_lesson"}.issubset(sd_names)
    assert "mcp__microsoft_learn__microsoft_docs_search" in sd_names
    assert "mcp__sequential_thinking__sequentialthinking" in sd_names
    assert not any("rea" in n for n in sd_names)
    assert sd_map["mcp__microsoft_learn__microsoft_docs_search"] == ("microsoft-learn", "microsoft_docs_search")

    # Normal mode also gets built-in skill memory tools
    norm_tools, _ = la.build_builtin_tools(True, False, FakeMCP(), skydive_mode=False)
    norm_names = {t["function"]["name"] for t in norm_tools}
    assert {"skill_recall", "skill_save", "skill_lesson"}.issubset(norm_names)


def test_run_turn_injects_skills_without_mutating_history_and_learns(tmp_path, monkeypatch):
    db = tmp_path / "skills.db"
    monkeypatch.setattr(sk, "SKILLS_DB_FILE", db)
    sk._INITIALIZED_DBS.clear()

    seen_msgs = []
    responses = [
        (SimpleNamespace(
            content="",
            tool_calls=[
                SimpleNamespace(id="c1", function=SimpleNamespace(name="desktop_open", arguments='{"target":"youtube:lo-fi"}')),
                SimpleNamespace(id="c2", function=SimpleNamespace(name="desktop_observe", arguments='{"include_image":false}')),
            ],
            reasoning_content=None,
        ), "tool_calls", False),
        (SimpleNamespace(content="YouTube açıldı ve sonuçlar okundu.", tool_calls=None, reasoning_content=None), "stop", False),
    ]

    def fake_call(client, kwargs, callbacks, agent_label):
        seen_msgs.append(kwargs["messages"])
        return responses.pop(0)

    monkeypatch.setattr(la, "_call_completion", fake_call)
    monkeypatch.setattr(la, "execute_tool", lambda name, args, *a, **kw: ("OK", []))

    tools, dmap = la.build_builtin_tools(False, False, la.MCPManager(), skydive_mode=True)
    orig_sys = "Skydive Base"
    msgs = [{"role": "system", "content": orig_sys}, {"role": "user", "content": "youtubeda en çok izlenen 10 videoyu bul"}]
    res = la.run_turn(
        SimpleNamespace(base_url="http://127.0.0.1:8080/v1"), "mock", msgs, tools, la.ScopeGuard(ROOT),
        la.MCPManager(), dmap, False, False, False, True, False,
        max_steps=5, skydive_mode=True, show_spinner=False, print_final_panel=False,
    )
    assert "YouTube" in seen_msgs[0][0]["content"]
    assert msgs[0]["content"] == orig_sys
    assert sk.stats(db_path=db)["episodes"] >= 1
    assert "YouTube açıldı" in res


def test_skydive_skills_mcp_stdio_roundtrip():
    m = MCPManager()
    try:
        ok, msg = m.connect_server("skydive-skills", {
            "command": str(ROOT / ".venv" / "Scripts" / "python.exe"),
            "args": [str(ROOT / "skydive_skills_mcp.py")],
        })
        assert ok, msg
        tool_names = {t.name for t in m.all_tools()}
        assert {"skill_search", "skill_save", "skill_lesson", "skill_feedback", "skill_list", "skill_delete", "skill_stats", "skill_import_audit"}.issubset(tool_names)
        raw, _ = m.call_tool("skydive-skills", "skill_search", {"query": "youtube en eski", "limit": 2})
        data = json.loads(raw)
        assert data["count"] >= 1
    finally:
        m.close()


def test_skydive_skills_http_api_crud(tmp_path, monkeypatch):
    import web_agent
    from starlette.testclient import TestClient

    db = tmp_path / "skills_api.db"
    monkeypatch.setattr(sk, "SKILLS_DB_FILE", db)
    sk._INITIALIZED_DBS.clear()

    app = web_agent.create_app("http://127.0.0.1:8080/v1", no_mcp=True, start_passive=True)
    c = TestClient(app, client=("127.0.0.1", 50000))

    r_list = c.get("/api/skydive/skills")
    assert r_list.status_code == 200 and r_list.json()["stats"]["total"] == len(sk.BUILTIN_SKILLS)

    r_new = c.post("/api/skydive/skills", json={
        "title": "Spotify playlist açma",
        "steps": "desktop_open('spotify')\ndesktop_observe(include_image=false)",
        "domain": "desktop",
        "app_hint": "spotify",
        "pitfalls": "İlk açılışta wait_change kullan",
    })
    assert r_new.status_code == 200 and r_new.json()["ok"] is True
    sid = r_new.json()["skill"]["id"]

    assert c.post("/api/skydive/skills/pin", json={"id": sid, "pinned": True}).json()["skill"]["pinned"] is True
    assert c.post("/api/skydive/skills/feedback", json={"id": sid, "succeeded": True}).json()["skill"]["success_count"] >= 2
    assert c.post("/api/skydive/skills/import-audit", json={"limit": 20}).status_code == 200
    assert c.delete(f"/api/skydive/skills/{sid}").status_code == 200
