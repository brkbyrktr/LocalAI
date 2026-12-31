from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from core import ide_ai, ide_git, ide_lsp, ide_terminal, ide_workspace


def test_ide_workspace_crud_and_boundary_guard(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")

    # Create, write (CRLF preserved), read, rename, duplicate, move, delete
    cr = ide_workspace.create_entry(root, "src/app.py")
    assert cr["ok"] is True
    wr = ide_workspace.write_ide_file(root, "src/app.py", "def hi():\r\n    return 1\r\n", eol="CRLF")
    assert wr["ok"] is True and wr["diagnostics"] == ""
    rd = ide_workspace.read_ide_file(root, "src/app.py")
    assert rd["ok"] is True and rd["eol"] == "CRLF" and "return 1" in rd["content"]

    # Path traversal blocked
    with pytest.raises(PermissionError):
        ide_workspace.read_ide_file(root, "../secret.txt")
    with pytest.raises(PermissionError):
        ide_workspace.write_ide_file(root, "../secret.txt", "pwnd")

    # Search & replace
    sr = ide_workspace.search_workspace(root, "return 1")
    assert sr["ok"] is True and sr["total"] == 1
    rp = ide_workspace.replace_in_workspace(root, "return 1", "return 42")
    assert rp["ok"] is True and rp["replacements"] == 1
    assert "return 42" in ide_workspace.read_ide_file(root, "src/app.py")["content"]

    # Syntax diagnostic triggered cleanly
    bad = ide_workspace.write_ide_file(root, "src/bad.py", "def broken(\n")
    assert bad["diagnostics"] != ""

    # Rename, duplicate, move, delete
    rn = ide_workspace.rename_entry(root, "src/app.py", "main.py")
    assert rn["ok"] is True and rn["rel"] == "src/main.py"
    dp = ide_workspace.duplicate_entry(root, "src/main.py")
    assert dp["ok"] is True
    ide_workspace.create_entry(root, "pkg", is_dir=True)
    mv = ide_workspace.move_entry(root, dp["rel"], "pkg")
    assert mv["ok"] is True and mv["rel"].startswith("pkg/")
    dl = ide_workspace.delete_entry(root, mv["rel"])
    assert dl["ok"] is True


def test_checkpoint_manager_diff_and_revert(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    fp = root / "hello.txt"
    fp.write_text("v1", encoding="utf-8")
    cm = ide_workspace.CheckpointManager(base_dir=tmp_path / "cp")
    cid = cm.record_before_edit(root, fp, source="agent", conv_id="c1")
    assert cid
    fp.write_text("v2", encoding="utf-8")
    diff = cm.get_diff_versions(cid)
    assert diff["ok"] and diff["original"] == "v1" and diff["modified"] == "v2"
    rev = cm.revert(cid)
    assert rev["ok"] and fp.read_text(encoding="utf-8") == "v1"
    assert cm.list_pending(conv_id="c1") == []

    # New file created by agent should be deleted on revert
    nf = root / "new_agent.txt"
    cid2 = cm.record_before_edit(root, nf, source="agent", conv_id="c1")
    nf.write_text("temp", encoding="utf-8")
    cm.revert(cid2)
    assert not nf.exists()


def test_ide_git_full_lifecycle(tmp_path: Path):
    repo = tmp_path / "gitproj"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(repo), check=True)
    f = repo / "demo.py"
    f.write_text("a = 1\nb = 2\n", encoding="utf-8")
    assert ide_git.git_stage(repo, all_files=True)["ok"]
    assert ide_git.git_commit(repo, "feat: init")["ok"]

    f.write_text("a = 1\nb = 99\nc = 3\n", encoding="utf-8")
    st = ide_git.git_status_parsed(repo)
    assert st["ok"] and st["is_repo"] and st["branch"] == "main" and st["total_changes"] == 1
    gd = ide_git.git_gutter_diff(repo, "demo.py")
    assert gd["ok"] and (gd["modified"] or gd["added"])
    dv = ide_git.git_file_diff_versions(repo, "demo.py")
    assert "b = 2" in dv["original"] and "b = 99" in dv["modified"]
    hist = ide_git.git_history(repo)
    assert hist["ok"] and hist["commits"][0]["subject"] == "feat: init"
    bl = ide_git.git_blame_file(repo, "demo.py")
    assert bl["ok"] and 1 in bl["lines"] and bl["lines"][1]["author"] == "Tester"


def test_ide_ai_mentions_fim_and_lsp_frame(tmp_path: Path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "a.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "package.json").write_text('{"scripts":{"dev":"vite"}}', encoding="utf-8")
    expanded, tags = ide_ai.resolve_mentions(
        "Bak @file:a.py @selection @problems @terminal",
        root,
        selection={"rel": "a.py", "start_line": 1, "end_line": 1, "text": "print('hi')"},
        problems=[{"rel": "a.py", "line": 1, "severity": "error", "message": "boom"}],
        terminal_tail="Traceback error line",
    )
    assert "<ide_context>" in expanded and len(tags) == 4
    assert ide_ai.strip_code_fences("```python\nx = 1\n```") == "x = 1"

    ck = ide_ai.fim_cache_key("m", "def f(", "):")
    ide_ai.set_fim_cached(ck, "x")
    assert ide_ai.get_fim_cached(ck) == "x"

    cfgs = ide_ai.detect_run_configs(root)
    assert any(c["id"] == "npm:dev" for c in cfgs)

    frame = ide_lsp.encode_lsp_frame({"jsonrpc": "2.0", "id": 1})
    assert frame.startswith(b"Content-Length: ") and b"\r\n\r\n" in frame
    assert len(ide_lsp.list_lsp_status()) >= 4


def test_ide_terminal_manager_spawn_and_cleanup(tmp_path: Path):
    shells = ide_terminal.detect_shells()
    assert len(shells) >= 1
    mgr = ide_terminal.TerminalManager()
    sess = mgr.create(cwd=tmp_path, shell_id=shells[0]["id"], cols=80, rows=24)
    assert sess.alive
    sess.write("echo LOCALAI_IDE_OK\r")
    import time
    deadline = time.monotonic() + 4.0
    txt = ""
    while time.monotonic() < deadline:
        txt = sess.tail_text()
        if "LOCALAI_IDE_OK" in txt:
            break
        time.sleep(0.15)
    assert "LOCALAI_IDE_OK" in txt
    mgr.close_all()
    assert not mgr.list_sessions()
