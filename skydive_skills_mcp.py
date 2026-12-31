"""Stdio MCP server exposing LocalAI's SQLite FTS5 Skydive Skills procedural memory to any MCP client."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import MCPServer

from core import skydive_skills as sk_mod

mcp = MCPServer(
    name="skydive-skills",
    instructions=(
        "Persistent zero-VRAM procedural Skill Memory (Skydive Skills) for Windows computer use and coding. "
        "Search skills before complex desktop/system/coding tasks, save working multi-step recipes, and record mistake->correction lessons."
    ),
)


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


@mcp.tool()
def skill_search(query: str, domain: str = "", limit: int = 5) -> str:
    """Search learned desktop/browser/system/coding skills and pitfalls relevant to a task."""
    hits = sk_mod.recall_skills(query, domain=(domain or None), limit=limit)
    return _dump({"count": len(hits), "skills": hits})


@mcp.tool()
def skill_save(
    title: str,
    steps: str,
    domain: str = "desktop",
    app_hint: str = "",
    trigger_query: str = "",
    pitfalls: str = "",
    tags: str = "",
) -> str:
    """Save or update a reusable multi-step skill recipe (pass newline-separated steps)."""
    saved = sk_mod.save_skill(
        title=title,
        steps=steps,
        domain=domain,
        app_hint=app_hint,
        trigger_query=trigger_query,
        pitfalls=pitfalls,
        tags=tags,
        source="agent",
    )
    return _dump({"ok": True, "skill": saved})


@mcp.tool()
def skill_lesson(
    topic: str,
    mistake: str,
    correction: str,
    domain: str = "desktop",
    app_hint: str = "",
) -> str:
    """Correction-first learning: record what went wrong and the exact fix so future sessions avoid repeating it."""
    updated = sk_mod.record_lesson(topic, mistake, correction, domain=domain, app_hint=app_hint)
    return _dump({"ok": True, "skill": updated})


@mcp.tool()
def skill_feedback(skill_id: int, succeeded: bool, note: str = "") -> str:
    """Reinforce or penalize a skill after applying it."""
    updated = sk_mod.record_feedback(skill_id, succeeded, note=note)
    if updated is None:
        return _dump({"ok": False, "error": f"Skill #{skill_id} bulunamadı."})
    return _dump({"ok": True, "skill": updated})


@mcp.tool()
def skill_list(domain: str = "", limit: int = 30) -> str:
    """List stored Skydive Skills sorted by pin status and Bayesian confidence."""
    items = sk_mod.list_skills(domain=domain, limit=limit)
    return _dump({"count": len(items), "skills": items})


@mcp.tool()
def skill_delete(skill_id: int) -> str:
    """Delete an obsolete or incorrect skill by ID."""
    ok = sk_mod.delete_skill(skill_id)
    return _dump({"ok": ok, "deleted_id": skill_id})


@mcp.tool()
def skill_stats() -> str:
    """Return summary metrics of the procedural Skill Memory database."""
    return _dump(sk_mod.stats())


@mcp.tool()
def skill_import_audit(limit: int = 200) -> str:
    """Analyze recent logs/skydive_audit.jsonl records and distill recurring error lessons."""
    return _dump(sk_mod.import_from_audit(limit=limit))


if __name__ == "__main__":
    mcp.run(transport="stdio")
