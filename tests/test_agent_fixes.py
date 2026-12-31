from __future__ import annotations

import sys
import time
from pathlib import Path

import local_agent as la
from mcp_manager import MCPManager


def _img_msg(tag: str) -> dict:
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": tag},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}},
        ],
    }


def test_strip_old_images_keeps_recent_and_strips_old():
    msgs = [
        {"role": "system", "content": "sys"},
        _img_msg("turn1"),
        {"role": "assistant", "content": "a1"},
        _img_msg("turn2"),
        {"role": "assistant", "content": "a2"},
        _img_msg("turn3"),
        {"role": "assistant", "content": "a3"},
        _img_msg("turn4"),
    ]
    removed = la._strip_old_images(msgs, keep_last_user_turns=2)
    assert removed == 2
    # Older turns (1 & 2) stripped to text
    assert isinstance(msgs[1]["content"], str) and "turn1" in msgs[1]["content"]
    assert isinstance(msgs[3]["content"], str) and "turn2" in msgs[3]["content"]
    # Most recent 2 user turns (3 & 4) MUST keep their images!
    assert isinstance(msgs[5]["content"], list)
    assert isinstance(msgs[7]["content"], list)


def test_search_and_find_prune_skip_dirs_and_binary(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("def hello_world():\n    return 'UNIQUE_TOKEN_123'\n", encoding="utf-8")
    (tmp_path / "src" / "blob.bin").write_bytes(b"\x00\x01UNIQUE_TOKEN_123\x00\x02")
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "skip.js").write_text("UNIQUE_TOKEN_123", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored_dir/\n", encoding="utf-8")
    (tmp_path / "ignored_dir").mkdir()
    (tmp_path / "ignored_dir" / "nope.txt").write_text("UNIQUE_TOKEN_123", encoding="utf-8")

    guard = la.ScopeGuard(tmp_path)
    mcp = MCPManager()
    try:
        found, _ = la.execute_tool(
            "find_files", {"pattern": "*"}, guard, mcp, {}, False, False, False, True, "test"
        )
        assert "main.py" in found
        assert "skip.js" not in found
        assert "nope.txt" not in found

        hits, _ = la.execute_tool(
            "search_text", {"query": "UNIQUE_TOKEN_123"}, guard, mcp, {}, False, False, False, True, "test"
        )
        assert "main.py:2" in hits
        assert "blob.bin" not in hits
        assert "skip.js" not in hits
        assert "nope.txt" not in hits

        # Regex mode works too
        rhits, _ = la.execute_tool(
            "search_text", {"query": r"UNIQUE_TOKEN_\d+", "regex": True}, guard, mcp, {}, False, False, False, True, "test"
        )
        assert "main.py:2" in rhits
    finally:
        mcp.close()


def test_browser_bridge_timeout_does_not_hang(monkeypatch):
    bridge = la._BrowserBridge()

    class _HungProc:
        def __init__(self):
            import subprocess
            self._p = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

    hung = _HungProc()._p
    bridge._proc = hung
    t0 = time.monotonic()
    try:
        try:
            bridge.call("open", {"url": "http://example.com"}, timeout=5.0)
            assert False, "Expected timeout RuntimeError"
        except RuntimeError as exc:
            assert "yanıt vermedi" in str(exc)
        assert (time.monotonic() - t0) < 9.0
    finally:
        bridge.close()


def test_throwaway_filename_detection_avoids_real_source_files(tmp_path: Path):
    for junk in ("_o.html", "_db_direct.html", "_env.html", "c3.txt", "c10.txt", "page.html", "tmp_check.py", "dosya.py", "debug_1.txt"):
        assert la._is_throwaway_filename(junk), f"Expected throwaway: {junk}"
    for real in ("app.py", "main.py", "models.py", "index.html", "README.md", "__init__.py", "__main__.py", "package.json", "requirements.txt", "config.json"):
        assert not la._is_throwaway_filename(real), f"Should NOT flag real file: {real}"

    before = la._snapshot_root_files(tmp_path)
    (tmp_path / "_probe.html").write_text("<html/>", encoding="utf-8")
    (tmp_path / "feature.py").write_text("x = 1\n", encoding="utf-8")
    assert la._detect_new_throwaway_files(tmp_path, before) == ["_probe.html"]


def test_run_python_executes_in_os_temp_and_cleans_up(tmp_path: Path):
    guard = la.ScopeGuard(tmp_path)
    mcp = MCPManager()
    try:
        out, _ = la.execute_tool(
            "run_python",
            {"code": "import os, pathlib\nprint('HELLO_PY', 2 + 2)\nprint('SCRIPT_IN_WS', str(pathlib.Path.cwd()) in __file__)"},
            guard,
            mcp,
            {},
            True,
            False,
            False,
            True,
            "test",
        )
        assert "Exit code: 0" in out
        assert "HELLO_PY 4" in out
        assert "SCRIPT_IN_WS False" in out
        assert list(tmp_path.iterdir()) == []

        # Temp file is also removed when the script raises an exception
        err_out, _ = la.execute_tool(
            "run_python",
            {"code": "import pathlib, sys\nprint('TMP_PATH=' + __file__)\nraise RuntimeError('boom')"},
            guard,
            mcp,
            {},
            True,
            False,
            False,
            True,
            "test",
        )
        assert "Exit code: 1" in err_out
        assert "RuntimeError: boom" in err_out
        tmp_line = next(ln for ln in err_out.splitlines() if ln.startswith("TMP_PATH="))
        assert not Path(tmp_line.split("=", 1)[1].strip()).exists()

        # Respects allow_shell=False and live-service kill shield
        denied, _ = la.execute_tool(
            "run_python", {"code": "print(1)"}, guard, mcp, {}, False, False, False, True, "test"
        )
        assert "ERİŞİM ENGELLENDİ" in denied
        shielded, _ = la.execute_tool(
            "run_python",
            {"code": "import os\nos.kill(99999, 9)  # supervisor.py"},
            guard,
            mcp,
            {},
            True,
            False,
            False,
            True,
            "test",
        )
        assert "GÜVENLİK KALKANI" in shielded
    finally:
        mcp.close()


def test_delete_file_scoped_and_hygiene_prompts(tmp_path: Path):
    guard = la.ScopeGuard(tmp_path)
    mcp = MCPManager()
    try:
        tools_rw, _ = la.build_builtin_tools(True, False, mcp, allow_write=True, plan_mode=False)
        names_rw = {t["function"]["name"] for t in tools_rw}
        assert "run_python" in names_rw
        assert "delete_file" in names_rw

        tools_plan, _ = la.build_builtin_tools(True, False, mcp, allow_write=True, plan_mode=True)
        names_plan = {t["function"]["name"] for t in tools_plan}
        assert "run_python" not in names_plan
        assert "delete_file" not in names_plan

        prompt = la.build_system_prompt(guard, True, False, mcp)
        assert "WORKSPACE HYGIENE" in prompt
        assert "POWERSHELL FIRST" in prompt
        assert "run_python" in prompt
        assert "write `.py` files first" not in prompt

        by_name = {t["function"]["name"]: t["function"]["description"] for t in tools_rw}
        assert "ALWAYS PREFER `run_command` (PowerShell) FIRST" in by_name["run_command"]
        assert "ONLY when Python is actually necessary" in by_name["run_python"]
        assert "ALWAYS prefer this" not in by_name["run_python"]

        sub_prompt = la.build_system_prompt(guard, True, False, mcp, subagent_role="Tester")
        assert "WORKSPACE HYGIENE" in sub_prompt
        assert "run_python" in sub_prompt
        assert "PowerShell" in sub_prompt

        # write_file warns on throwaway filename; delete_file removes it cleanly
        w_out, _ = la.execute_tool(
            "write_file", {"path": "_tmp_probe.py", "content": "x = 1\n"}, guard, mcp, {}, True, False, False, True, "test"
        )
        assert "Çalışma Alanı Hijyeni" in w_out
        assert (tmp_path / "_tmp_probe.py").is_file()

        d_out, _ = la.execute_tool(
            "delete_file", {"path": "_tmp_probe.py"}, guard, mcp, {}, True, False, False, True, "test"
        )
        assert "silindi" in d_out
        assert not (tmp_path / "_tmp_probe.py").exists()

        # delete_file refuses directories and read-only mode
        (tmp_path / "subdir").mkdir()
        dir_err, _ = la.execute_tool(
            "delete_file", {"path": "subdir"}, guard, mcp, {}, True, False, False, True, "test"
        )
        assert "klasördür" in dir_err
        (tmp_path / "keep.txt").write_text("hi", encoding="utf-8")
        ro_err, _ = la.execute_tool(
            "delete_file", {"path": "keep.txt"}, guard, mcp, {}, True, False, False, True, "test", allow_write=False
        )
        assert "ERİŞİM ENGELLENDİ" in ro_err
        assert (tmp_path / "keep.txt").is_file()
    finally:
        mcp.close()


def test_mcp_register_and_parallel_connect(tmp_path: Path):
    import json
    import time

    cfg_path = tmp_path / "mcp_servers.json"
    cfg_path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "s1": {"command": "echo", "args": ["1"], "enabled": True},
                    "s2": {"command": "echo", "args": ["2"], "enabled": True},
                    "s3": {"command": "echo", "args": ["3"], "enabled": True},
                    "s4": {"command": "echo", "args": ["4"], "enabled": True},
                    "disabled_srv": {"command": "echo", "args": ["0"], "enabled": False},
                }
            }
        ),
        encoding="utf-8",
    )
    mcp = MCPManager()
    called: list[str] = []
    disconnected: list[str] = []
    try:
        entries = mcp.register_configs([cfg_path])
        assert [n for n, _ in entries] == ["s1", "s2", "s3", "s4"]
        assert "disabled_srv" in mcp.export_servers()
        assert mcp.status_summary()["connected"] == {}

        def fake_connect(name: str, cfg=None):
            called.append(name)
            time.sleep(0.25)
            return True, f"{name} ok"

        mcp.connect_server = fake_connect  # type: ignore[method-assign]
        t0 = time.monotonic()
        done = mcp.connect_servers_parallel(entries, max_workers=4)
        elapsed = time.monotonic() - t0
        assert len(done) == 4
        assert all(ok for _, ok, _ in done)
        assert elapsed < 0.85, f"expected parallel connect, took {elapsed:.2f}s"

        # Verify cancel_check prevents connecting new servers
        called.clear()
        mcp.disconnect_server = lambda name: (disconnected.append(name) or True, "ok")  # type: ignore[method-assign]
        res_cancel = mcp.connect_servers_parallel(entries, max_workers=2, cancel_check=lambda: True)
        assert len(res_cancel) == 4
        assert all(not ok for _, ok, _ in res_cancel)
        assert called == []
    finally:
        mcp.close()
