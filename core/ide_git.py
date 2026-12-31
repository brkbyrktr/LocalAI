"""Full Git Source Control backend for LocalAI Studio IDE Mode (zero console flash)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core import paths as core_paths


def _git(root_dir: Path, args: list[str], timeout: float = 12.0) -> tuple[bool, str, str]:
    git_exe = shutil.which("git")
    if not git_exe:
        return False, "", "Bilgisayarda 'git' bulunamadı."
    cwd = root_dir.parent if root_dir.is_file() else root_dir
    try:
        proc = subprocess.run(
            [git_exe, *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        return proc.returncode == 0, proc.stdout or "", proc.stderr or ""
    except Exception as exc:
        return False, "", str(exc)


def git_status_parsed(root_dir: Path) -> dict[str, Any]:
    ok, out, err = _git(root_dir, ["status", "--porcelain=v1", "-b"])
    if not ok:
        return {"ok": False, "is_repo": False, "error": (err or out).strip() or "Git deposu değil."}

    branch = "HEAD"
    ahead = 0
    behind = 0
    staged: list[dict[str, Any]] = []
    unstaged: list[dict[str, Any]] = []
    untracked: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for idx, line in enumerate(out.splitlines()):
        if idx == 0 and line.startswith("## "):
            hdr = line[3:].strip()
            if "..." in hdr:
                branch = hdr.split("...", 1)[0].strip()
                m_a = re.search(r"ahead\s+(\d+)", hdr)
                m_b = re.search(r"behind\s+(\d+)", hdr)
                if m_a:
                    ahead = int(m_a.group(1))
                if m_b:
                    behind = int(m_b.group(1))
            else:
                m_nc = re.search(r"No commits yet on\s+(\S+)", hdr)
                branch = m_nc.group(1).strip() if m_nc else hdr.split(" ", 1)[0].strip()
            continue
        if len(line) < 3:
            continue
        x, y = line[0], line[1]
        rel = line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip()
        rel = rel.strip('"').replace("\\", "/")
        if x == "U" or y == "U" or (x == "A" and y == "A") or (x == "D" and y == "D"):
            conflicts.append({"rel": rel, "status": f"{x}{y}"})
        elif x == "?" and y == "?":
            untracked.append({"rel": rel, "status": "U"})
        else:
            if x != " ":
                staged.append({"rel": rel, "status": x})
            if y != " ":
                unstaged.append({"rel": rel, "status": y})

    # Attach +/- counts from numstat
    stats: dict[str, tuple[int, int]] = {}
    ok_ns, out_ns, _ = _git(root_dir, ["diff", "--numstat"])
    if ok_ns and out_ns:
        for ln in out_ns.splitlines():
            parts = ln.split("\t")
            if len(parts) >= 3:
                try:
                    stats[parts[2].replace("\\", "/")] = (int(parts[0]), int(parts[1]))
                except ValueError:
                    pass
    for grp in (unstaged, staged):
        for item in grp:
            if item["rel"] in stats:
                item["added"], item["deleted"] = stats[item["rel"]]

    return {
        "ok": True,
        "is_repo": True,
        "branch": branch,
        "ahead": ahead,
        "behind": behind,
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "conflicts": conflicts,
        "total_changes": len(staged) + len(unstaged) + len(untracked) + len(conflicts),
    }


def git_file_diff_versions(root_dir: Path, rel_path: str, *, staged: bool = False) -> dict[str, Any]:
    rel = rel_path.replace("\\", "/").lstrip("/")
    cwd = root_dir.parent if root_dir.is_file() else root_dir
    if staged:
        ok_o, orig, _ = _git(cwd, ["show", f"HEAD:{rel}"])
        ok_m, mod, _ = _git(cwd, ["show", f":{rel}"])
        return {
            "ok": True,
            "rel": rel,
            "staged": True,
            "original": orig if ok_o else "",
            "modified": mod if ok_m else "",
        }
    ok_o, orig, _ = _git(cwd, ["show", f"HEAD:{rel}"])
    fp = (cwd / rel).resolve()
    mod = ""
    if fp.is_file():
        try:
            mod = fp.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            mod = ""
    return {
        "ok": True,
        "rel": rel,
        "staged": False,
        "original": orig if ok_o else "",
        "modified": mod,
    }


def git_gutter_diff(root_dir: Path, rel_path: str) -> dict[str, Any]:
    rel = rel_path.replace("\\", "/").lstrip("/")
    ok, out, _ = _git(root_dir, ["diff", "-U0", "HEAD", "--", rel])
    added: list[list[int]] = []
    modified: list[list[int]] = []
    deleted: list[int] = []
    if ok and out:
        hunk_re = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
        for ln in out.splitlines():
            m = hunk_re.match(ln)
            if not m:
                continue
            old_c = int(m.group(2)) if m.group(2) is not None else 1
            new_s = int(m.group(3))
            new_c = int(m.group(4)) if m.group(4) is not None else 1
            if old_c == 0 and new_c > 0:
                added.append([new_s, new_s + new_c - 1])
            elif new_c == 0 and old_c > 0:
                deleted.append(max(1, new_s))
            else:
                modified.append([new_s, new_s + max(1, new_c) - 1])
    return {"ok": True, "rel": rel, "added": added, "modified": modified, "deleted": deleted}


def git_stage(root_dir: Path, rel_path: str = "", *, all_files: bool = False) -> dict[str, Any]:
    args = ["add", "-A"] if all_files or not rel_path else ["add", "--", rel_path]
    ok, out, err = _git(root_dir, args)
    return {"ok": ok, "output": (out or err).strip()}


def git_unstage(root_dir: Path, rel_path: str = "", *, all_files: bool = False) -> dict[str, Any]:
    args = ["reset", "HEAD"] if all_files or not rel_path else ["reset", "HEAD", "--", rel_path]
    ok, out, err = _git(root_dir, args)
    return {"ok": ok, "output": (out or err).strip()}


def git_discard(root_dir: Path, rel_path: str, *, untracked: bool = False) -> dict[str, Any]:
    if untracked:
        cwd = (root_dir.parent if root_dir.is_file() else root_dir).resolve()
        fp = (cwd / rel_path).resolve()
        try:
            fp.relative_to(cwd)
        except ValueError:
            return {"ok": False, "error": "Çalışma alanı dışındaki dosya silinemez."}
        if fp.is_file():
            fp.unlink()
            return {"ok": True}
        return {"ok": False, "error": "Dosya bulunamadı."}
    ok, out, err = _git(root_dir, ["checkout", "--", rel_path])
    return {"ok": ok, "output": (out or err).strip()}


def git_commit(root_dir: Path, message: str, *, stage_all: bool = False) -> dict[str, Any]:
    msg = str(message or "").strip()
    if not msg:
        return {"ok": False, "error": "Commit mesajı boş olamaz."}
    if stage_all:
        git_stage(root_dir, all_files=True)
    ok, out, err = _git(root_dir, ["commit", "-m", msg])
    return {"ok": ok, "output": (out or err).strip()}


def git_branches(root_dir: Path) -> dict[str, Any]:
    ok, out, err = _git(root_dir, ["branch", "--list", "--format=%(HEAD)|%(refname:short)|%(upstream:short)"])
    if not ok:
        return {"ok": False, "error": (err or out).strip(), "branches": []}
    branches: list[dict[str, Any]] = []
    for ln in out.splitlines():
        parts = ln.split("|")
        if len(parts) >= 2:
            branches.append({
                "current": parts[0].strip() == "*",
                "name": parts[1].strip(),
                "upstream": parts[2].strip() if len(parts) > 2 else "",
            })
    return {"ok": True, "branches": branches}


def git_checkout(root_dir: Path, branch: str, *, create: bool = False) -> dict[str, Any]:
    b = str(branch or "").strip()
    if not b:
        return {"ok": False, "error": "Dal adı boş."}
    args = ["checkout", "-b", b] if create else ["checkout", b]
    ok, out, err = _git(root_dir, args)
    return {"ok": ok, "output": (out or err).strip()}


def git_sync(root_dir: Path, action: str) -> dict[str, Any]:
    act = str(action or "").lower().strip()
    if act == "pull":
        ok, out, err = _git(root_dir, ["pull", "--ff-only"], timeout=30.0)
    elif act == "push":
        ok, out, err = _git(root_dir, ["push"], timeout=30.0)
    elif act == "stash":
        ok, out, err = _git(root_dir, ["stash", "push", "-u", "-m", "LocalAI IDE stash"])
    elif act == "stash_pop":
        ok, out, err = _git(root_dir, ["stash", "pop"])
    elif act == "fetch":
        ok, out, err = _git(root_dir, ["fetch", "--all"], timeout=25.0)
    else:
        return {"ok": False, "error": f"Bilinmeyen Git işlemi: {action}"}
    return {"ok": ok, "output": (out or err).strip()}


def git_history(root_dir: Path, limit: int = 40) -> dict[str, Any]:
    n = max(5, min(120, int(limit or 40)))
    fmt = "%H%x1f%h%x1f%P%x1f%an%x1f%ar%x1f%s%x1f%D"
    ok, out, err = _git(root_dir, ["log", f"-n{n}", f"--format={fmt}"])
    if not ok:
        return {"ok": False, "error": (err or out).strip(), "commits": []}
    commits: list[dict[str, Any]] = []
    for ln in out.splitlines():
        p = ln.split("\x1f")
        if len(p) >= 6:
            commits.append({
                "hash": p[0],
                "short": p[1],
                "parents": [x for x in p[2].split(" ") if x],
                "author": p[3],
                "date": p[4],
                "subject": p[5],
                "refs": p[6] if len(p) > 6 else "",
            })
    return {"ok": True, "commits": commits}


def git_blame_file(root_dir: Path, rel_path: str, max_lines: int = 1200) -> dict[str, Any]:
    rel = rel_path.replace("\\", "/").lstrip("/")
    ok, out, _ = _git(root_dir, ["blame", "--line-porcelain", f"-L1,{max_lines}", "--", rel], timeout=10.0)
    if not ok or not out:
        return {"ok": False, "lines": {}}
    lines: dict[int, dict[str, str]] = {}
    cur_hash = ""
    cur_line = 0
    author = ""
    summary = ""
    for ln in out.splitlines():
        if re.match(r"^[0-9a-f]{40}\s+\d+\s+(\d+)", ln):
            parts = ln.split()
            cur_hash = parts[0][:8]
            cur_line = int(parts[2])
        elif ln.startswith("author "):
            author = ln[7:].strip()
        elif ln.startswith("summary "):
            summary = ln[8:].strip()
        elif ln.startswith("\t") and cur_line:
            lines[cur_line] = {"hash": cur_hash, "author": author, "summary": summary}
    return {"ok": True, "lines": lines}
