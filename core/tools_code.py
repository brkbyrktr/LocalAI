"""Code navigation (AST/symbol outline), read-only git tools, multi-edit, and auto-diagnostics."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core import paths as core_paths


def read_text_preserve_format(path: Path) -> tuple[str, str, bool]:
    """Read text file preserving original line ending style and UTF-8 BOM presence."""
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    if has_bom:
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1254")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text, eol, has_bom


def write_text_preserve_format(path: Path, text: str, eol: str = "\n", has_bom: bool = False) -> None:
    """Atomically write text while restoring the file's original EOL and optional BOM."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if eol == "\r\n":
        norm = norm.replace("\n", "\r\n")
    data = norm.encode("utf-8")
    if has_bom:
        data = b"\xef\xbb\xbf" + data
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def _match_and_replace_single(haystack: str, target: str, replacement: str) -> tuple[str, str | None]:
    """Apply a single replacement with exact match first, then unique whitespace-normalized fallback."""
    if not target:
        return haystack, "Hata: 'target' metni boş olamaz."
    h_norm = haystack.replace("\r\n", "\n")
    t_norm = target.replace("\r\n", "\n")
    r_norm = replacement.replace("\r\n", "\n")

    cnt = h_norm.count(t_norm)
    if cnt == 1:
        return h_norm.replace(t_norm, r_norm, 1), None
    if cnt > 1:
        return haystack, f"Hata: 'target' metni {cnt} kez geçiyor; daha fazla çevre satır ver."

    # Fallback: match ignoring trailing spaces on each line (unique match only!)
    h_lines = h_norm.splitlines(keepends=True)
    t_lines = [ln.rstrip(" \t") for ln in t_norm.splitlines()]
    if not t_lines:
        return haystack, "Hata: 'target' metni birebir bulunamadı."

    match_idxs: list[int] = []
    t_len = len(t_lines)
    for i in range(0, len(h_lines) - t_len + 1):
        window = [h_lines[i + j].rstrip("\r\n").rstrip(" \t") for j in range(t_len)]
        if window == t_lines:
            match_idxs.append(i)
            if len(match_idxs) > 1:
                break

    if len(match_idxs) == 1:
        pos = match_idxs[0]
        trailing_nl = "\n" if (pos + t_len <= len(h_lines) and h_lines[pos + t_len - 1].endswith("\n")) else ""
        repl_block = r_norm + (trailing_nl if (trailing_nl and not r_norm.endswith("\n")) else "")
        updated = "".join(h_lines[:pos]) + repl_block + "".join(h_lines[pos + t_len :])
        return updated, None
    if len(match_idxs) > 1:
        return haystack, "Hata: 'target' satır sonu boşluğu göz ardı edildiğinde birden fazla yerde eşleşti."
    return haystack, "Hata: 'target' metni birebir bulunamadı."


def apply_edits_atomic(old_text: str, edits: list[dict[str, Any]]) -> tuple[str, str | None]:
    """Apply one or more {target, replacement} edits atomically; fail completely on any mismatch."""
    cur = old_text
    if not edits:
        return old_text, "Hata: Uygulanacak düzenleme listesi boş."
    for idx, item in enumerate(edits, start=1):
        if not isinstance(item, dict):
            return old_text, f"Hata: Düzenleme #{idx} geçerli nesne değil."
        t = str(item.get("target", ""))
        r = str(item.get("replacement", ""))
        nxt, err = _match_and_replace_single(cur, t, r)
        if err:
            return old_text, f"Düzenleme #{idx} başarısız: {err}"
        cur = nxt
    return cur, None


def outline_file(path: Path, max_items: int = 160) -> str:
    """Extract classes, functions, methods, or headings with line ranges."""
    if not path.is_file():
        return f"Hata: '{path}' bulunamadı."
    ext = path.suffix.lower()
    text, _, _ = read_text_preserve_format(path)
    lines = text.splitlines()
    entries: list[str] = []

    if ext == ".py":
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            return f"Python sözdizimi hatası (satır {exc.lineno}): {exc.msg}"

        def _visit(nodes: list[ast.stmt], indent: int = 0) -> None:
            pad = "  " * indent
            for node in nodes:
                if isinstance(node, ast.ClassDef):
                    bases = ", ".join(ast.unparse(b) for b in node.bases) if node.bases else ""
                    hdr = f"{node.name}({bases})" if bases else node.name
                    entries.append(f"{pad}class {hdr}  [L{node.lineno}-L{getattr(node, 'end_lineno', node.lineno)}]")
                    _visit(node.body, indent + 1)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    pfx = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
                    args_str = ", ".join(a.arg for a in node.args.args[:8])
                    if len(node.args.args) > 8:
                        args_str += ", ..."
                    entries.append(f"{pad}{pfx}{node.name}({args_str})  [L{node.lineno}-L{getattr(node, 'end_lineno', node.lineno)}]")
                if len(entries) >= max_items:
                    return

        _visit(tree.body)
    elif ext in (".md", ".markdown"):
        for idx, ln in enumerate(lines, start=1):
            m = re.match(r"^(#{1,4})\s+(.+)$", ln)
            if m:
                entries.append(f"{'  ' * (len(m.group(1)) - 1)}{m.group(1)} {m.group(2).strip()[:90]}  [L{idx}]")
                if len(entries) >= max_items:
                    break
    else:
        patterns = (
            re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(?:class|interface|type|enum|struct|trait|impl)\s+([A-Za-z_][\w:<>, ]{0,60})"),
            re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|def|fn|func|pub\s+fn|pub\s+async\s+fn)\s+([A-Za-z_]\w*)\s*\(([^)]{0,80})\)"),
            re.compile(r"^\s*(?:const|let)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s+)?\(([^)]{0,80})\)\s*=>"),
            re.compile(r"^\s*(?:public|private|protected|internal|static|async|\s)+(?:[\w<>\[\]]+)\s+([A-Za-z_]\w*)\s*\(([^)]{0,80})\)\s*\{"),
        )
        for idx, ln in enumerate(lines, start=1):
            for pat in patterns:
                m = pat.match(ln)
                if m:
                    sig = ln.strip()
                    if len(sig) > 100:
                        sig = sig[:100] + "..."
                    entries.append(f"{sig}  [L{idx}]")
                    break
            if len(entries) >= max_items:
                break

    if not entries:
        return f"{path.name} ({len(lines)} satır): Belirgin sembol/başlık bulunamadı."
    suffix = f"\n... ({max_items} sembolde kesildi)" if len(entries) >= max_items else ""
    return f"Sembol Haritası: {path.name} ({len(lines)} satır)\n" + "\n".join(entries) + suffix


def run_quick_diagnostics(path: Path) -> str:
    """Fast syntax/static check after file edit (<2s). Returns '' when clean or unsupported."""
    if not path.is_file():
        return ""
    ext = path.suffix.lower()
    if ext == ".py":
        try:
            text, _, _ = read_text_preserve_format(path)
            ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            return f"[Otomatik Tanılama — HATA] {path.name}:{exc.lineno}: {exc.msg}"
        ruff_exe = shutil.which("ruff")
        if ruff_exe:
            try:
                proc = subprocess.run(
                    [ruff_exe, "check", "--select", "E9,F63,F7,F82", "--quiet", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    creationflags=core_paths.NO_WINDOW_FLAG,
                )
                if proc.returncode != 0 and (proc.stdout or proc.stderr).strip():
                    return f"[Otomatik Tanılama — Ruff]\n{(proc.stdout or proc.stderr).strip()[:600]}"
            except Exception:
                pass
        return ""

    if ext == ".json":
        try:
            text, _, _ = read_text_preserve_format(path)
            json.loads(text)
        except json.JSONDecodeError as exc:
            return f"[Otomatik Tanılama — JSON HATA] {path.name}:{exc.lineno}:{exc.colno}: {exc.msg}"
        return ""

    if ext in (".js", ".mjs", ".cjs"):
        node_exe = core_paths.find_node_exe()
        if node_exe:
            try:
                proc = subprocess.run(
                    [node_exe, "--check", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    creationflags=core_paths.NO_WINDOW_FLAG,
                )
                if proc.returncode != 0:
                    return f"[Otomatik Tanılama — JS HATA]\n{(proc.stderr or proc.stdout).strip()[:600]}"
            except Exception:
                pass
    return ""


def _run_git(root_dir: Path, args: list[str], timeout: float = 8.0) -> tuple[bool, str]:
    git_exe = shutil.which("git")
    if not git_exe:
        return False, "Hata: 'git' bu bilgisayarda bulunamadı."
    try:
        proc = subprocess.run(
            [git_exe, *args],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0:
            return False, f"Git hatası: {err or out or f'kod {proc.returncode}'}"
        return True, out
    except Exception as exc:
        return False, f"Git çalıştırılamadı: {exc}"


def git_status(root_dir: Path) -> str:
    ok, out = _run_git(root_dir, ["status", "--short", "--branch"])
    if not ok:
        return out
    return out or "Çalışma ağacı temiz."


def git_diff(root_dir: Path, file_path: str = "", staged: bool = False) -> str:
    args = ["diff"]
    if staged:
        args.append("--staged")
    if file_path.strip():
        args.extend(["--", file_path.strip()])
    ok, out = _run_git(root_dir, args)
    if not ok:
        return out
    if not out:
        return "Değişiklik (diff) yok."
    return out[:9000] + ("\n... (9000 karakterde kesildi)" if len(out) > 9000 else "")


def git_log(root_dir: Path, limit: int = 15) -> str:
    n = max(1, min(50, int(limit or 15)))
    ok, out = _run_git(root_dir, ["log", f"-n{n}", "--oneline", "--decorate"])
    if not ok:
        return out
    return out or "Henüz commit yok."
