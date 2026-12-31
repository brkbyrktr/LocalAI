"""Project rules (AGENTS.md / CLAUDE.md), Skills loader, and command PermissionPolicy."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from core import paths as core_paths

RuleAction = Literal["allow", "ask", "deny"]

DEFAULT_PERMISSIONS_PATH = core_paths.CONFIG_DIR / "permissions.json"

DEFAULT_DENY_PATTERNS: tuple[str, ...] = (
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(/|[A-Za-z]:\\?\s*$|\*)",
    r"\bformat\s+[A-Za-z]:",
    r"\bdiskpart\b",
    r"\bbcdedit\b",
    r"\breg\s+delete\s+HKLM\\",
    r"\bgit\s+push\s+.*(--force|-f)\b",
    r"\bshutdown\s+(/[sr]|-h|-r)\b",
)

DEFAULT_ALLOW_PATTERNS: tuple[str, ...] = (
    r"^git\s+(status|diff|log|branch|show|rev-parse)\b",
    r"^(python|python3|py)\s+-m\s+(pytest|py_compile)\b",
    r"^pytest\b",
    r"^node\s+--check\b",
    r"^ruff\s+check\b",
    r"^cargo\s+(check|test)\b",
    r"^ls\b|^dir\b|^pwd\b|^Get-ChildItem\b",
)


@dataclass
class SkillMeta:
    name: str
    description: str
    path: Path


def load_project_rules(workspace_dir: Path, max_chars: int = 8000) -> str:
    """Discover AGENTS.md, CLAUDE.md, and .localai/rules/*.md inside workspace root."""
    if not workspace_dir.exists():
        return ""
    root = workspace_dir.parent if workspace_dir.is_file() else workspace_dir
    candidates: list[Path] = []
    for fname in ("AGENTS.md", "CLAUDE.md", ".localai/AGENTS.md"):
        p = root / fname
        if p.is_file():
            candidates.append(p)
    rules_dir = root / ".localai" / "rules"
    if rules_dir.is_dir():
        candidates.extend(sorted(p for p in rules_dir.glob("*.md") if p.is_file()))

    if not candidates:
        return ""

    chunks: list[str] = []
    used = 0
    for fp in candidates:
        try:
            content = fp.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            continue
        if not content:
            continue
        rel = fp.relative_to(root).as_posix()
        header = f"### Proje Kuralı: {rel}\n"
        budget = max_chars - used - len(header)
        if budget <= 120:
            break
        snippet = content if len(content) <= budget else content[:budget] + "\n... (kırpıldı)"
        chunks.append(header + snippet)
        used += len(header) + len(snippet) + 2

    if not chunks:
        return ""
    return "## Proje Talimatları & Kurallar\n" + "\n\n".join(chunks)


def _parse_frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\s*\r?\n([\s\S]*?)\r?\n---", text)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip().lower()] = v.strip().strip('"').strip("'")
    return out


def discover_skills(workspace_dir: Path | None = None) -> list[SkillMeta]:
    """Scan workspace and user global skills directories for SKILL.md files."""
    roots: list[Path] = []
    if workspace_dir is not None and workspace_dir.exists():
        ws_root = workspace_dir.parent if workspace_dir.is_file() else workspace_dir
        roots.append(ws_root / ".localai" / "skills")
    roots.append(Path.home() / ".localai" / "skills")

    seen: set[str] = set()
    skills: list[SkillMeta] = []
    for base in roots:
        if not base.is_dir():
            continue
        for md in sorted(base.glob("*/SKILL.md")):
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            fm = _parse_frontmatter(text)
            name = (fm.get("name") or md.parent.name).strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            desc = (fm.get("description") or "").strip()[:180]
            skills.append(SkillMeta(name=name, description=desc, path=md))
    return skills


def read_skill(name: str, workspace_dir: Path | None = None) -> str:
    target = (name or "").strip().lower()
    for sk in discover_skills(workspace_dir):
        if sk.name.lower() == target:
            try:
                return sk.path.read_text(encoding="utf-8", errors="replace")[:16000]
            except OSError as exc:
                return f"Hata: Yetenek okunamadı ({exc})."
    avail = ", ".join(s.name for s in discover_skills(workspace_dir)) or "yok"
    return f"Hata: '{name}' yeteneği bulunamadı. Mevcut yetenekler: {avail}"


def skills_prompt_section(workspace_dir: Path | None = None) -> str:
    skills = discover_skills(workspace_dir)
    if not skills:
        return ""
    lines = [f"- `{s.name}`: {s.description}" for s in skills[:20]]
    return "## Mevcut Yetenekler (ihtiyaç halinde `read_skill` ile yükle)\n" + "\n".join(lines)


class PermissionPolicy:
    """Pattern-based allow/ask/deny policy for shell commands."""

    def __init__(
        self,
        allow_patterns: list[str] | None = None,
        deny_patterns: list[str] | None = None,
        ask_patterns: list[str] | None = None,
    ) -> None:
        self.allow_patterns = list(DEFAULT_ALLOW_PATTERNS if allow_patterns is None else allow_patterns)
        self.deny_patterns = list(DEFAULT_DENY_PATTERNS if deny_patterns is None else deny_patterns)
        self.ask_patterns = list(ask_patterns or [])

    @classmethod
    def load(cls, path: Path | None = None) -> "PermissionPolicy":
        fp = path or DEFAULT_PERMISSIONS_PATH
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return cls(
                        allow_patterns=[str(x) for x in raw.get("allow", DEFAULT_ALLOW_PATTERNS)],
                        deny_patterns=[str(x) for x in raw.get("deny", DEFAULT_DENY_PATTERNS)],
                        ask_patterns=[str(x) for x in raw.get("ask", [])],
                    )
            except Exception:
                pass
        return cls()

    def evaluate(self, command: str) -> tuple[RuleAction, str]:
        cmd = (command or "").strip()
        if not cmd:
            return "deny", "Boş komut."
        for pat in self.deny_patterns:
            try:
                if re.search(pat, cmd, flags=re.IGNORECASE):
                    return "deny", f"Güvenlik politikası tarafından engellendi (desen: {pat})."
            except re.error:
                continue
        for pat in self.ask_patterns:
            try:
                if re.search(pat, cmd, flags=re.IGNORECASE):
                    return "ask", f"Özel onay kuralı eşleşti (desen: {pat})."
            except re.error:
                continue
        # Reject chaining for auto-allow unless every segment is safe
        segments = [s.strip() for s in re.split(r"&&|\|\||;|\|", cmd) if s.strip()]
        if segments and all(self._matches_allow(seg) for seg in segments):
            return "allow", "Güvenli salt-okunur/test komutu."
        return "ask", ""

    def _matches_allow(self, segment: str) -> bool:
        for pat in self.allow_patterns:
            try:
                if re.search(pat, segment, flags=re.IGNORECASE):
                    return True
            except re.error:
                continue
        return False
