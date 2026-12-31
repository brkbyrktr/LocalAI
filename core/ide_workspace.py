"""Portable IDE workspace engine: lazy tree, fuzzy index, CRUD, search/replace, checkpoints, and watcher."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from core import paths as core_paths, tools_code as tc

IDE_CONFIG_FILE = core_paths.CONFIG_DIR / "ide.json"
CHECKPOINTS_DIR = core_paths.DATA_DIR / "ide_checkpoints"

DEFAULT_IDE_CONFIG: dict[str, Any] = {
    "theme": "localai-obsidian",
    "font_size": 13,
    "tab_size": 4,
    "word_wrap": "off",
    "minimap": True,
    "sticky_scroll": True,
    "line_numbers": "on",
    "auto_save": True,
    "format_on_save": False,
    "fim_enabled": False,
    "fim_model": "",
    "show_ignored": False,
    "default_shell": "",
    "shell_mode": "chat",
}

SKIP_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", ".nuxt", ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "target", "bin", "obj",
})

BINARY_EXTS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svgz",
    ".pdf", ".zip", ".7z", ".tar", ".gz", ".rar", ".exe", ".dll", ".so",
    ".dylib", ".pyd", ".pyc", ".class", ".jar", ".woff", ".woff2", ".ttf",
    ".otf", ".mp3", ".wav", ".ogg", ".flac", ".m4a", ".mp4", ".webm",
    ".avi", ".mkv", ".gguf", ".safetensors", ".pt", ".pth", ".onnx", ".db",
    ".sqlite", ".sqlite3", ".bin", ".iso",
})

MAX_EDIT_BYTES = 5 * 1024 * 1024


def load_ide_config(path: Path | None = None) -> dict[str, Any]:
    fp = path or IDE_CONFIG_FILE
    cfg = dict(DEFAULT_IDE_CONFIG)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    cfg["font_size"] = max(10, min(26, int(cfg.get("font_size") or 13)))
    cfg["tab_size"] = 2 if int(cfg.get("tab_size") or 4) == 2 else 4
    cfg["word_wrap"] = "on" if str(cfg.get("word_wrap") or "off") == "on" else "off"
    cfg["minimap"] = bool(cfg.get("minimap", True))
    cfg["sticky_scroll"] = bool(cfg.get("sticky_scroll", True))
    cfg["auto_save"] = bool(cfg.get("auto_save", True))
    cfg["format_on_save"] = bool(cfg.get("format_on_save", False))
    cfg["fim_enabled"] = bool(cfg.get("fim_enabled", False))
    cfg["fim_model"] = str(cfg.get("fim_model") or "")
    cfg["show_ignored"] = bool(cfg.get("show_ignored", False))
    cfg["shell_mode"] = "ide" if cfg.get("shell_mode") == "ide" else "chat"
    return cfg


def save_ide_config(patch: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    fp = path or IDE_CONFIG_FILE
    cur = load_ide_config(fp)
    for k in DEFAULT_IDE_CONFIG:
        if k in patch:
            cur[k] = patch[k]
    core_paths.atomic_write_json(fp, cur)
    return load_ide_config(fp)


def _is_binary_file(path: Path) -> bool:
    if path.suffix.lower() in BINARY_EXTS:
        return True
    try:
        with open(path, "rb") as f:
            chunk = f.read(4096)
        return b"\x00" in chunk
    except OSError:
        return False


def _git_ignored_set(root_dir: Path, rel_paths: list[str]) -> set[str]:
    if not rel_paths or not (root_dir / ".git").exists():
        return set()
    git_exe = shutil.which("git")
    if not git_exe:
        return set()
    try:
        proc = subprocess.run(
            [git_exe, "check-ignore", "--stdin"],
            cwd=str(root_dir),
            input="\n".join(rel_paths),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2.5,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        if proc.returncode in (0, 1) and proc.stdout:
            return {ln.strip().replace("\\", "/") for ln in proc.stdout.splitlines() if ln.strip()}
    except Exception:
        pass
    return set()


def _safe_rel(root_dir: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(root_dir.resolve()).as_posix()
    except Exception:
        return p.name


def _resolve_in_root(root_dir: Path, raw_path: str, *, allow_root: bool = False) -> Path:
    root = root_dir.resolve()
    raw = str(raw_path or "").strip()
    if not raw or raw == ".":
        if allow_root:
            return root
        raise ValueError("Geçerli bir dosya/klasör yolu gerekli.")
    cand = Path(raw)
    if not cand.is_absolute():
        cand = root / cand
    resolved = cand.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise PermissionError(f"Çalışma alanı dışına erişim engellendi: {raw}")
    if resolved == root and not allow_root:
        raise PermissionError("Kök çalışma alanı bu işlemle değiştirilemez.")
    return resolved


def list_tree(root_dir: Path, rel_or_abs: str = "", *, show_ignored: bool = False) -> dict[str, Any]:
    root = root_dir.resolve()
    if root.is_file():
        return {
            "ok": True,
            "root": str(root.parent),
            "path": str(root.parent),
            "rel": "",
            "entries": [{
                "name": root.name,
                "path": str(root),
                "rel": root.name,
                "is_dir": False,
                "size": root.stat().st_size,
                "mtime": root.stat().st_mtime,
                "ext": root.suffix.lower(),
                "ignored": False,
            }],
        }
    target = _resolve_in_root(root, rel_or_abs, allow_root=True)
    if not target.exists() or not target.is_dir():
        return {"ok": False, "error": f"Klasör bulunamadı: {rel_or_abs}", "entries": []}

    raw_items: list[Path] = []
    try:
        for entry in target.iterdir():
            if entry.name in (".git",):
                continue
            raw_items.append(entry)
    except PermissionError:
        return {"ok": False, "error": f"Erişim reddedildi: {target}", "entries": []}

    rel_candidates = [_safe_rel(root, e) for e in raw_items]
    ignored = _git_ignored_set(root, rel_candidates) if not show_ignored else set()
    # Always hide obvious cache dirs unless show_ignored=True
    entries: list[dict[str, Any]] = []
    for entry, rel in zip(raw_items, rel_candidates):
        is_dir = entry.is_dir()
        is_ign = (rel in ignored) or (is_dir and entry.name in SKIP_DIRS)
        if not show_ignored and is_dir and entry.name in ("__pycache__", ".pytest_cache", ".mypy_cache"):
            continue
        try:
            st = entry.stat()
            size = 0 if is_dir else st.st_size
            mtime = st.st_mtime
        except OSError:
            size, mtime = 0, 0.0
        entries.append({
            "name": entry.name,
            "path": str(entry),
            "rel": rel,
            "is_dir": is_dir,
            "size": size,
            "mtime": mtime,
            "ext": "" if is_dir else entry.suffix.lower(),
            "ignored": is_ign,
        })
    entries.sort(key=lambda x: (not x["is_dir"], x["ignored"], x["name"].lower()))
    return {
        "ok": True,
        "root": str(root),
        "path": str(target),
        "rel": "" if target == root else _safe_rel(root, target),
        "entries": entries[:500],
    }


def list_files_index(root_dir: Path, *, max_files: int = 8000) -> list[dict[str, str]]:
    root = root_dir.resolve()
    if root.is_file():
        return [{"name": root.name, "rel": root.name, "path": str(root), "ext": root.suffix.lower()}]
    out: list[dict[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            fp = Path(dirpath) / fn
            rel = _safe_rel(root, fp)
            out.append({"name": fn, "rel": rel, "path": str(fp), "ext": fp.suffix.lower()})
            if len(out) >= max_files:
                return out
    return out


def read_ide_file(root_dir: Path, raw_path: str) -> dict[str, Any]:
    root = root_dir.resolve()
    base = root.parent if root.is_file() else root
    target = _resolve_in_root(base, raw_path)
    if not target.is_file():
        return {"ok": False, "error": f"Dosya bulunamadı: {raw_path}"}
    st = target.stat()
    if st.st_size > MAX_EDIT_BYTES:
        return {"ok": False, "error": f"Dosya düzenleyici limiti ({MAX_EDIT_BYTES // (1024*1024)} MB) aşıldı.", "too_large": True}
    if _is_binary_file(target):
        return {
            "ok": True,
            "path": str(target),
            "rel": _safe_rel(base, target),
            "name": target.name,
            "is_binary": True,
            "size": st.st_size,
            "mtime": st.st_mtime,
            "content": "",
            "ext": target.suffix.lower(),
        }
    text, eol, has_bom = tc.read_text_preserve_format(target)
    return {
        "ok": True,
        "path": str(target),
        "rel": _safe_rel(base, target),
        "name": target.name,
        "is_binary": False,
        "content": text,
        "eol": "CRLF" if eol == "\r\n" else "LF",
        "bom": has_bom,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "ext": target.suffix.lower(),
    }


def write_ide_file(
    root_dir: Path,
    raw_path: str,
    content: str,
    *,
    eol: str = "LF",
    bom: bool = False,
) -> dict[str, Any]:
    root = root_dir.resolve()
    base = root.parent if root.is_file() else root
    target = _resolve_in_root(base, raw_path)
    eol_ch = "\r\n" if str(eol).upper() == "CRLF" else "\n"
    tc.write_text_preserve_format(target, content, eol=eol_ch, has_bom=bool(bom))
    diag = tc.run_quick_diagnostics(target)
    st = target.stat()
    return {
        "ok": True,
        "path": str(target),
        "rel": _safe_rel(base, target),
        "mtime": st.st_mtime,
        "size": st.st_size,
        "diagnostics": diag,
    }


def create_entry(root_dir: Path, rel_path: str, *, is_dir: bool = False) -> dict[str, Any]:
    target = _resolve_in_root(root_dir, rel_path)
    if target.exists():
        return {"ok": False, "error": f"Zaten mevcut: {target.name}"}
    if is_dir:
        target.mkdir(parents=True, exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    return {"ok": True, "path": str(target), "rel": _safe_rel(root_dir, target), "is_dir": is_dir}


def rename_entry(root_dir: Path, old_rel: str, new_name: str) -> dict[str, Any]:
    src = _resolve_in_root(root_dir, old_rel)
    clean_name = Path(new_name).name.strip()
    if not clean_name or clean_name in (".", ".."):
        return {"ok": False, "error": "Geçersiz yeni ad."}
    if not src.exists():
        return {"ok": False, "error": "Kaynak bulunamadı."}
    dst = _resolve_in_root(root_dir, str(src.parent / clean_name))
    if dst.exists():
        return {"ok": False, "error": f"Bu isimde bir öğe zaten var: {clean_name}"}
    src.rename(dst)
    return {"ok": True, "old_path": str(src), "path": str(dst), "rel": _safe_rel(root_dir, dst)}


def move_entry(root_dir: Path, src_rel: str, dst_dir_rel: str) -> dict[str, Any]:
    src = _resolve_in_root(root_dir, src_rel)
    dst_dir = _resolve_in_root(root_dir, dst_dir_rel, allow_root=True)
    if not src.exists() or not dst_dir.is_dir():
        return {"ok": False, "error": "Kaynak veya hedef klasör bulunamadı."}
    dst = _resolve_in_root(root_dir, str(dst_dir / src.name))
    if dst == src:
        return {"ok": True, "path": str(dst), "rel": _safe_rel(root_dir, dst)}
    if dst.exists():
        return {"ok": False, "error": f"Hedef klasörde zaten var: {src.name}"}
    shutil.move(str(src), str(dst))
    return {"ok": True, "old_path": str(src), "path": str(dst), "rel": _safe_rel(root_dir, dst)}


def duplicate_entry(root_dir: Path, rel_path: str) -> dict[str, Any]:
    src = _resolve_in_root(root_dir, rel_path)
    if not src.exists():
        return {"ok": False, "error": "Öğe bulunamadı."}
    stem = src.stem if src.is_file() else src.name
    suf = src.suffix if src.is_file() else ""
    idx = 1
    while True:
        cand = src.parent / f"{stem}_copy{'' if idx == 1 else idx}{suf}"
        if not cand.exists():
            break
        idx += 1
    if src.is_dir():
        shutil.copytree(src, cand)
    else:
        shutil.copy2(src, cand)
    return {"ok": True, "path": str(cand), "rel": _safe_rel(root_dir, cand)}


def delete_entry(root_dir: Path, rel_path: str) -> dict[str, Any]:
    target = _resolve_in_root(root_dir, rel_path)
    if not target.exists():
        return {"ok": False, "error": "Öğe bulunamadı."}
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"ok": True, "deleted": str(target)}


def reveal_in_explorer(root_dir: Path, rel_path: str) -> dict[str, Any]:
    target = _resolve_in_root(root_dir, rel_path, allow_root=True)
    if os.name == "nt":
        args = ["explorer", f"/select,{target}"] if target.is_file() else ["explorer", str(target)]
        subprocess.Popen(args, creationflags=core_paths.NO_WINDOW_FLAG)
        return {"ok": True}
    return {"ok": False, "error": "Bu işlem yalnızca Windows dosya gezgininde desteklenir."}


def search_workspace(
    root_dir: Path,
    query: str,
    *,
    is_regex: bool = False,
    case_sensitive: bool = False,
    whole_word: bool = False,
    include_glob: str = "",
    exclude_glob: str = "",
    max_matches: int = 300,
) -> dict[str, Any]:
    q = str(query or "")
    if not q:
        return {"ok": True, "results": [], "total": 0, "engine": "none"}
    root = root_dir.resolve()
    if root.is_file():
        files_to_scan = [root]
        base = root.parent
    else:
        base = root
        files_to_scan = []

    rg_exe = shutil.which("rg")
    if rg_exe and not root.is_file():
        cmd = [rg_exe, "--json", "--no-heading", "--max-count", "40"]
        if not case_sensitive:
            cmd.append("-i")
        if whole_word:
            cmd.append("-w")
        if not is_regex:
            cmd.append("-F")
        for g in (include_glob or "").split(","):
            if g.strip():
                cmd.extend(["-g", g.strip()])
        for g in (exclude_glob or "").split(","):
            if g.strip():
                cmd.extend(["-g", f"!{g.strip()}"])
        cmd.extend(["--", q, str(root)])
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=8.0, creationflags=core_paths.NO_WINDOW_FLAG,
            )
            grouped: dict[str, list[dict[str, Any]]] = {}
            total = 0
            for ln in (proc.stdout or "").splitlines():
                try:
                    ev = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                if ev.get("type") != "match":
                    continue
                data = ev["data"]
                fp = Path(data["path"]["text"])
                rel = _safe_rel(base, fp)
                lnum = int(data["line_number"])
                ltxt = str((data.get("lines") or {}).get("text") or "").rstrip("\r\n")
                sm = (data.get("submatches") or [{}])[0]
                col = int(sm.get("start") or 0) + 1
                grouped.setdefault(rel, []).append({"line": lnum, "col": col, "text": ltxt[:240]})
                total += 1
                if total >= max_matches:
                    break
            return {
                "ok": True,
                "engine": "ripgrep",
                "total": total,
                "results": [{"rel": k, "path": str(base / k), "matches": v} for k, v in grouped.items()],
            }
        except Exception:
            pass

    # Portable Python regex fallback
    flags = 0 if case_sensitive else re.IGNORECASE
    pat_str = q if is_regex else re.escape(q)
    if whole_word:
        pat_str = rf"\b{pat_str}\b"
    try:
        rx = re.compile(pat_str, flags)
    except re.error as exc:
        return {"ok": False, "error": f"Geçersiz regex: {exc}", "results": [], "total": 0}

    inc_pats = [g.strip() for g in (include_glob or "").split(",") if g.strip()]
    exc_pats = [g.strip() for g in (exclude_glob or "").split(",") if g.strip()]
    from fnmatch import fnmatch

    def _allowed(rel: str) -> bool:
        if inc_pats and not any(fnmatch(rel, p) or fnmatch(Path(rel).name, p) for p in inc_pats):
            return False
        if exc_pats and any(fnmatch(rel, p) or fnmatch(Path(rel).name, p) for p in exc_pats):
            return False
        return True

    if not files_to_scan:
        for dp, dnames, fnames in os.walk(base):
            dnames[:] = [d for d in dnames if d not in SKIP_DIRS]
            for fn in fnames:
                fp = Path(dp) / fn
                if fp.suffix.lower() not in BINARY_EXTS:
                    files_to_scan.append(fp)

    results: list[dict[str, Any]] = []
    total = 0
    for fp in files_to_scan:
        rel = _safe_rel(base, fp)
        if not _allowed(rel):
            continue
        try:
            if fp.stat().st_size > 2 * 1024 * 1024 or _is_binary_file(fp):
                continue
            text, _, _ = tc.read_text_preserve_format(fp)
        except Exception:
            continue
        hits: list[dict[str, Any]] = []
        for idx, line in enumerate(text.splitlines(), start=1):
            m = rx.search(line)
            if m:
                hits.append({"line": idx, "col": m.start() + 1, "text": line[:240]})
                total += 1
                if len(hits) >= 40 or total >= max_matches:
                    break
        if hits:
            results.append({"rel": rel, "path": str(fp), "matches": hits})
        if total >= max_matches:
            break
    return {"ok": True, "engine": "python", "total": total, "results": results}


def replace_in_workspace(
    root_dir: Path,
    query: str,
    replacement: str,
    *,
    is_regex: bool = False,
    case_sensitive: bool = False,
    whole_word: bool = False,
    include_glob: str = "",
    exclude_glob: str = "",
    rel_paths: list[str] | None = None,
) -> dict[str, Any]:
    found = search_workspace(
        root_dir, query, is_regex=is_regex, case_sensitive=case_sensitive,
        whole_word=whole_word, include_glob=include_glob, exclude_glob=exclude_glob,
        max_matches=2000,
    )
    if not found.get("ok"):
        return found
    flags = 0 if case_sensitive else re.IGNORECASE
    pat_str = query if is_regex else re.escape(query)
    if whole_word:
        pat_str = rf"\b{pat_str}\b"
    rx = re.compile(pat_str, flags)
    allowed_set = set(rel_paths) if rel_paths else None
    changed_files: list[str] = []
    repl_count = 0
    base = root_dir.resolve().parent if root_dir.resolve().is_file() else root_dir.resolve()
    for grp in found["results"]:
        if allowed_set is not None and grp["rel"] not in allowed_set:
            continue
        fp = _resolve_in_root(base, grp["rel"])
        try:
            text, eol, has_bom = tc.read_text_preserve_format(fp)
            new_text, cnt = rx.subn(replacement, text)
            if cnt > 0 and new_text != text:
                tc.write_text_preserve_format(fp, new_text, eol=eol, has_bom=has_bom)
                changed_files.append(grp["rel"])
                repl_count += cnt
        except Exception:
            continue
    return {"ok": True, "files_changed": changed_files, "replacements": repl_count}


class CheckpointManager:
    """Lightweight pre-edit snapshots allowing Accept/Revert review per file or batch."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or CHECKPOINTS_DIR
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}

    def record_before_edit(self, root_dir: Path, file_path: Path, *, source: str = "agent", conv_id: str = "") -> str:
        resolved = file_path.resolve()
        existed = resolved.is_file()
        old_bytes = b""
        if existed:
            try:
                if resolved.stat().st_size > MAX_EDIT_BYTES:
                    return ""
                old_bytes = resolved.read_bytes()
            except OSError:
                return ""
        cid = uuid.uuid4().hex[:10]
        snap_dir = self.base_dir / cid
        snap_dir.mkdir(parents=True, exist_ok=True)
        snap_file = snap_dir / "before.bin"
        snap_file.write_bytes(old_bytes)
        try:
            rel = resolved.relative_to(root_dir.resolve()).as_posix()
        except Exception:
            rel = resolved.name
        meta = {
            "id": cid,
            "path": str(resolved),
            "rel": rel,
            "existed": existed,
            "source": source,
            "conv_id": conv_id,
            "status": "pending",
            "created_at": time.time(),
            "snap_file": str(snap_file),
        }
        with self._lock:
            self._items[cid] = meta
            if len(self._items) > 120:
                oldest = sorted(self._items.values(), key=lambda x: x["created_at"])[0]["id"]
                self._items.pop(oldest, None)
        return cid

    def list_pending(self, conv_id: str = "") -> list[dict[str, Any]]:
        with self._lock:
            items = [
                {k: v for k, v in m.items() if k != "snap_file"}
                for m in self._items.values()
                if m["status"] == "pending" and (not conv_id or not m["conv_id"] or m["conv_id"] == conv_id)
            ]
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return items

    def get_diff_versions(self, cid: str) -> dict[str, Any]:
        with self._lock:
            m = self._items.get(cid)
        if not m:
            return {"ok": False, "error": "Checkpoint bulunamadı."}
        snap_p = Path(m["snap_file"])
        before = snap_p.read_bytes().decode("utf-8", errors="replace") if (m["existed"] and snap_p.is_file()) else ""
        cur_p = Path(m["path"])
        after = cur_p.read_bytes().decode("utf-8", errors="replace") if cur_p.is_file() else ""
        return {"ok": True, "id": cid, "rel": m["rel"], "path": m["path"], "original": before, "modified": after}

    def revert(self, cid: str) -> dict[str, Any]:
        with self._lock:
            m = self._items.get(cid)
        if not m:
            return {"ok": False, "error": "Checkpoint bulunamadı."}
        cur_p = Path(m["path"])
        snap_p = Path(m["snap_file"])
        if m["existed"] and snap_p.is_file():
            cur_p.parent.mkdir(parents=True, exist_ok=True)
            cur_p.write_bytes(snap_p.read_bytes())
        elif not m["existed"] and cur_p.is_file():
            cur_p.unlink()
        with self._lock:
            m["status"] = "reverted"
        return {"ok": True, "id": cid, "path": m["path"], "rel": m["rel"], "action": "reverted"}

    def accept(self, cid: str) -> dict[str, Any]:
        with self._lock:
            m = self._items.get(cid)
            if not m:
                return {"ok": False, "error": "Checkpoint bulunamadı."}
            m["status"] = "accepted"
        return {"ok": True, "id": cid, "path": m["path"], "rel": m["rel"], "action": "accepted"}

    def resolve_all(self, action: str, conv_id: str = "") -> dict[str, Any]:
        pending = self.list_pending(conv_id=conv_id)
        done: list[str] = []
        for it in pending:
            res = self.revert(it["id"]) if action == "revert" else self.accept(it["id"])
            if res.get("ok"):
                done.append(it["rel"])
        return {"ok": True, "action": action, "files": done, "count": len(done)}


class WorkspaceWatcher:
    """Debounced workspace file watcher using watchdog (falls back silently if unavailable)."""

    def __init__(self, on_change: Callable[[list[str]], None]) -> None:
        self._on_change = on_change
        self._observer: Any = None
        self._root: Path | None = None
        self._pending: set[str] = set()
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    def _queue(self, raw_path: str) -> None:
        if not self._root:
            return
        try:
            p = Path(raw_path).resolve()
            rel = p.relative_to(self._root).as_posix()
        except Exception:
            return
        parts = rel.split("/")
        if any(part in SKIP_DIRS or part == ".git" for part in parts):
            return
        with self._lock:
            self._pending.add(rel)
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(0.28, self._flush)
            self._timer.daemon = True
            self._timer.start()

    def _flush(self) -> None:
        with self._lock:
            batch = sorted(self._pending)[:80]
            self._pending.clear()
        if batch:
            try:
                self._on_change(batch)
            except Exception:
                pass

    def watch(self, root_dir: Path) -> None:
        target = root_dir.resolve()
        if target.is_file():
            target = target.parent
        if self._root == target and self._observer is not None:
            return
        self.stop()
        self._root = target
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer

            watcher = self

            class _Handler(FileSystemEventHandler):
                def on_any_event(self, event: Any) -> None:
                    src = getattr(event, "src_path", "")
                    dst = getattr(event, "dest_path", "")
                    if src:
                        watcher._queue(str(src))
                    if dst:
                        watcher._queue(str(dst))

            obs = Observer()
            obs.schedule(_Handler(), str(target), recursive=True)
            obs.daemon = True
            obs.start()
            self._observer = obs
        except Exception:
            self._observer = None

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=1.5)
            except Exception:
                pass
            self._observer = None
