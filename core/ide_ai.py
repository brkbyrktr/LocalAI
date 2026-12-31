"""AI coding helpers for IDE Mode: @mentions context expansion, Ctrl+K inline edit, Tab FIM, commit msg, run configs."""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any

from core import ide_git, ide_workspace, tools_code as tc

MENTION_RE = re.compile(r"@(file|folder|selection|problems|git|terminal|symbol)(?::([^\s,;]+))?", re.IGNORECASE)

_FIM_CACHE: OrderedDict[str, str] = OrderedDict()
_FIM_CACHE_MAX = 48


def strip_code_fences(text: str) -> str:
    s = str(text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1])
        if len(lines) >= 2:
            return "\n".join(lines[1:])
    return s


def resolve_mentions(
    text: str,
    root_dir: Path,
    *,
    selection: dict[str, Any] | None = None,
    problems: list[dict[str, Any]] | None = None,
    terminal_tail: str = "",
    max_total_chars: int = 18_000,
) -> tuple[str, list[str]]:
    """Expand IDE @-mentions into bounded context blocks appended cleanly to the user prompt."""
    matches = list(MENTION_RE.finditer(text or ""))
    if not matches:
        return text, []

    blocks: list[str] = []
    tags_used: list[str] = []
    used_chars = 0
    seen_keys: set[str] = set()

    for m in matches:
        kind = m.group(1).lower()
        arg = (m.group(2) or "").strip()
        key = f"{kind}:{arg}"
        if key in seen_keys or used_chars >= max_total_chars:
            continue
        seen_keys.add(key)
        block = ""

        if kind == "selection" and selection and selection.get("text"):
            sel_txt = str(selection["text"])[:4500]
            block = (
                f"### @selection ({selection.get('rel') or selection.get('path') or 'aktif'} "
                f"L{selection.get('start_line', '?')}-L{selection.get('end_line', '?')})\n"
                f"```\n{sel_txt}\n```"
            )
        elif kind == "file" and arg:
            res = ide_workspace.read_ide_file(root_dir, arg)
            if res.get("ok") and not res.get("is_binary"):
                content = str(res["content"])[:6000]
                block = f"### @file:{res['rel']}\n```\n{content}\n```"
        elif kind == "folder" and arg:
            res = ide_workspace.list_tree(root_dir, arg)
            if res.get("ok"):
                names = [f"{e['name']}/" if e["is_dir"] else e["name"] for e in res["entries"][:80]]
                block = f"### @folder:{arg}\n" + "\n".join(names)
        elif kind == "symbol" and arg:
            res = ide_workspace.read_ide_file(root_dir, arg)
            if res.get("ok"):
                fp = Path(res["path"])
                block = f"### @symbol:{res['rel']}\n{tc.outline_file(fp)[:3500]}"
        elif kind == "git":
            diff_txt = tc.git_diff(root_dir.parent if root_dir.is_file() else root_dir)
            block = f"### @git diff\n```diff\n{diff_txt[:5000]}\n```"
        elif kind == "terminal" and terminal_tail.strip():
            block = f"### @terminal (son çıktı)\n```\n{terminal_tail[-4000:]}\n```"
        elif kind == "problems" and problems:
            lines = [f"- {p.get('rel') or p.get('file')}:{p.get('line', 1)} [{p.get('severity', 'error')}] {p.get('message', '')}" for p in problems[:40]]
            block = "### @problems\n" + "\n".join(lines)

        if block:
            room = max_total_chars - used_chars
            clipped = block[:room]
            blocks.append(clipped)
            used_chars += len(clipped)
            tags_used.append(key)

    if not blocks:
        return text, []
    return f"{text.strip()}\n\n<ide_context>\n" + "\n\n".join(blocks) + "\n</ide_context>", tags_used


def build_inline_edit_messages(
    *,
    rel_path: str,
    language: str,
    instruction: str,
    selected_code: str,
    prefix: str = "",
    suffix: str = "",
) -> list[dict[str, str]]:
    sys_msg = (
        "Sen uzman bir kod düzenleme motorusun. Kullanıcının talimatına göre SADECE değiştirilecek "
        "yeni kodu döndür. Açıklama, markdown ``` çiti veya önsöz yazma. Girinti ve kod stilini koru."
    )
    user_msg = (
        f"Dosya: {rel_path} ({language})\n"
        f"Talimat: {instruction.strip()}\n\n"
        f"Önceki bağlam (değiştirme):\n{prefix[-1600:]}\n\n"
        f"--- DEĞİŞTİRİLECEK BLOK ---\n{selected_code}\n--- BLOK SONU ---\n\n"
        f"Sonraki bağlam (değiştirme):\n{suffix[:1200]}\n\n"
        "Sadece bloğun yeni halini yaz:"
    )
    return [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}]


def fim_cache_key(model_id: str, prefix: str, suffix: str) -> str:
    h = hashlib.sha256(f"{model_id}\x00{prefix[-600:]}\x00{suffix[:300]}".encode("utf-8")).hexdigest()[:24]
    return h


def get_fim_cached(key: str) -> str | None:
    val = _FIM_CACHE.get(key)
    if val is not None:
        _FIM_CACHE.move_to_end(key)
    return val


def set_fim_cached(key: str, text: str) -> None:
    _FIM_CACHE[key] = text
    _FIM_CACHE.move_to_end(key)
    while len(_FIM_CACHE) > _FIM_CACHE_MAX:
        _FIM_CACHE.popitem(last=False)


def build_fim_messages(*, rel_path: str, language: str, prefix: str, suffix: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Fill-in-the-middle kod tamamlama motorusun. <CURSOR> konumuna gelecek "
                "YALNIZCA kısa ve doğru devam kodunu döndür. Açıklama veya markdown çiti kullanma. "
                "Gerekmiyorsa boş yanıt döndür."
            ),
        },
        {
            "role": "user",
            "content": f"Dosya: {rel_path} ({language})\n{prefix[-1500:]}<CURSOR>{suffix[:500]}",
        },
    ]


def build_commit_message_messages(root_dir: Path) -> tuple[list[dict[str, str]] | None, str]:
    diff_txt = tc.git_diff(root_dir, staged=True)
    if "diff" not in diff_txt and ("yok" in diff_txt.lower() or "hatası" in diff_txt.lower()):
        diff_txt = tc.git_diff(root_dir, staged=False)
    if "diff --git" not in diff_txt:
        return None, "Commit mesajı üretmek için önce dosya değişikliği olmalı."
    st = ide_git.git_status_parsed(root_dir)
    files_hint = ", ".join(x["rel"] for x in (st.get("staged") or []) + (st.get("unstaged") or [])[:12])
    msgs = [
        {
            "role": "system",
            "content": (
                "Sen kıdemli bir yazılım mühendisisin. Verilen git diff'e göre tek satırlık "
                "Conventional Commit mesajı (örn. feat:, fix:, refactor:) yaz. Sadece commit mesajını döndür."
            ),
        },
        {
            "role": "user",
            "content": f"Değişen dosyalar: {files_hint}\n\nDiff:\n{diff_txt[:5500]}",
        },
    ]
    return msgs, ""


def detect_run_configs(root_dir: Path) -> list[dict[str, str]]:
    root = root_dir.parent if root_dir.is_file() else root_dir
    configs: list[dict[str, str]] = []
    pkg_json = root / "package.json"
    if pkg_json.is_file():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            for name, cmd in list((data.get("scripts") or {}).items())[:10]:
                configs.append({"id": f"npm:{name}", "label": f"npm run {name}", "cmd": f"npm run {name}", "group": "npm"})
        except Exception:
            pass
    if (root / "pytest.ini").is_file() or (root / "tests").is_dir() or (root / "pyproject.toml").is_file():
        configs.append({"id": "pytest", "label": "Pytest Tüm Testler", "cmd": "pytest -q", "group": "test"})
    if (root / "desktop_app.py").is_file():
        configs.append({"id": "desktop", "label": "LocalAI Studio Başlat", "cmd": "python desktop_app.py", "group": "run"})
    launch_json = root / ".vscode" / "launch.json"
    if launch_json.is_file():
        try:
            raw = re.sub(r"//.*", "", launch_json.read_text(encoding="utf-8"))
            data = json.loads(raw)
            for idx, c in enumerate((data.get("configurations") or [])[:8]):
                nm = str(c.get("name") or f"Launch {idx+1}")
                prog = str(c.get("program") or "").replace("${workspaceFolder}", str(root))
                if prog:
                    configs.append({"id": f"launch:{idx}", "label": nm, "cmd": f'python "{prog}"', "group": "launch"})
        except Exception:
            pass
    return configs
