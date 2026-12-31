"""Isolated Staging Sandbox, Automated Verification, and Snapshot Engine for Safe Self-Upgrades."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from core import paths as core_paths

PROD_ROOT = core_paths.APP_ROOT
SELF_DEV_DIR = PROD_ROOT / ".self_dev"
STAGING_DIR = SELF_DEV_DIR / "staging"
TEST_DATA_DIR = SELF_DEV_DIR / "test_data"
SNAPSHOTS_DIR = SELF_DEV_DIR / "snapshots"
PREVIEWS_DIR = SELF_DEV_DIR / "previews"
STATE_META_FILE = SELF_DEV_DIR / "state.json"

MANAGED_CODE_FILES: tuple[str, ...] = (
    "local_agent.py",
    "web_agent.py",
    "image_gen.py",
    "music_gen.py",
    "mcp_manager.py",
    "self_dev.py",
    "browser_worker.mjs",
    "models-preset.ini",
)
MANAGED_DIRS: tuple[str, ...] = ("web_ui", "core")


def _find_chrome_exe() -> str | None:
    return core_paths.find_chrome_exe()


def _find_node_exe() -> str:
    return core_paths.find_node_exe() or "node"


def _load_meta() -> dict[str, Any]:
    if not STATE_META_FILE.is_file():
        return {}
    try:
        raw = json.loads(STATE_META_FILE.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_meta(data: dict[str, Any]) -> None:
    SELF_DEV_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_META_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_META_FILE)


def _iter_managed_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for fname in MANAGED_CODE_FILES:
        fp = root / fname
        if fp.is_file():
            out.append(fp)
    for dname in MANAGED_DIRS:
        dp = root / dname
        if dp.is_dir():
            for fp in sorted(dp.rglob("*")):
                if fp.is_file():
                    out.append(fp)
    return sorted(out, key=lambda p: str(p.relative_to(root)))


def compute_tree_hash(root: Path = STAGING_DIR) -> str:
    """Compute deterministic SHA256 hash over managed source and UI files."""
    if not root.is_dir():
        return ""
    h = hashlib.sha256()
    for fp in _iter_managed_files(root):
        rel = fp.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\x00")
        h.update(fp.read_bytes())
        h.update(b"\x00")
    return h.hexdigest()


def copy_managed_tree(src_root: Path, dst_root: Path, *, clean_dirs: bool = True) -> list[str]:
    """Copy managed code & web_ui files cleanly without touching user data/models/logs."""
    copied: list[str] = []
    dst_root.mkdir(parents=True, exist_ok=True)
    for fname in MANAGED_CODE_FILES:
        s = src_root / fname
        if s.is_file():
            d = dst_root / fname
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
            copied.append(fname)
    for dname in MANAGED_DIRS:
        sdir = src_root / dname
        if sdir.is_dir():
            ddir = dst_root / dname
            if clean_dirs and ddir.exists():
                shutil.rmtree(ddir, ignore_errors=True)
            shutil.copytree(sdir, ddir, dirs_exist_ok=True)
            for fp in sorted(ddir.rglob("*")):
                if fp.is_file():
                    copied.append(fp.relative_to(dst_root).as_posix())
    return copied


def prepare_staging(force_reset: bool = False) -> dict[str, Any]:
    """Create or sync the isolated staging copy under `.self_dev/staging`."""
    SELF_DEV_DIR.mkdir(parents=True, exist_ok=True)
    if force_reset or not STAGING_DIR.exists():
        if STAGING_DIR.exists():
            shutil.rmtree(STAGING_DIR, ignore_errors=True)
        files = copy_managed_tree(PROD_ROOT, STAGING_DIR, clean_dirs=True)
    else:
        files = [str(p.relative_to(STAGING_DIR).as_posix()) for p in _iter_managed_files(STAGING_DIR)]
        if not files:
            files = copy_managed_tree(PROD_ROOT, STAGING_DIR, clean_dirs=True)

    cur_hash = compute_tree_hash(STAGING_DIR)
    meta = _load_meta()
    if force_reset:
        meta["last_passed_hash"] = ""
    meta["staging_prepared_ts"] = int(time.time())
    _save_meta(meta)
    return {
        "ok": True,
        "staging_dir": str(STAGING_DIR),
        "staging_rel": ".self_dev/staging",
        "file_count": len(files),
        "hash": cur_hash,
    }


def create_prod_snapshot(note: str = "") -> Path:
    """Save an atomic rollback snapshot of the current live codebase before promoting."""
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    snap_id = f"snap_{time.strftime('%Y%m%d_%H%M%S')}"
    snap_dir = SNAPSHOTS_DIR / snap_id
    i = 1
    while snap_dir.exists():
        snap_dir = SNAPSHOTS_DIR / f"{snap_id}_{i}"
        i += 1
    files = copy_managed_tree(PROD_ROOT, snap_dir, clean_dirs=True)
    meta_file = snap_dir / "_snapshot_meta.json"
    meta_file.write_text(
        json.dumps({"id": snap_dir.name, "ts": int(time.time()), "note": note, "files": len(files)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    # Retain latest 8 snapshots to keep disk tidy
    snaps = sorted([p for p in SNAPSHOTS_DIR.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)
    for old in snaps[8:]:
        shutil.rmtree(old, ignore_errors=True)
    return snap_dir


def list_snapshots() -> list[dict[str, Any]]:
    if not SNAPSHOTS_DIR.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted([d for d in SNAPSHOTS_DIR.iterdir() if d.is_dir()], key=lambda d: d.name, reverse=True):
        mf = p / "_snapshot_meta.json"
        info: dict[str, Any] = {"id": p.name, "ts": int(p.stat().st_mtime)}
        if mf.is_file():
            try:
                info.update(json.loads(mf.read_text(encoding="utf-8")))
            except Exception:
                pass
        out.append(info)
    return out


def verify_staging_hash_passed() -> tuple[bool, str]:
    if not STAGING_DIR.is_dir():
        return False, "Staging klasörü bulunamadı (.self_dev/staging). Önce self_prepare_staging çalıştırın."
    cur = compute_tree_hash(STAGING_DIR)
    meta = _load_meta()
    passed = str(meta.get("last_passed_hash") or "")
    if not passed or passed != cur:
        return False, "Mevcut staging kodları henüz testten geçmedi! Yayına almadan önce self_test_sandbox çalıştırın."
    return True, cur


def _run_syntax_checks(staging_dir: Path) -> list[str]:
    errors: list[str] = []
    py_exe = sys.executable
    py_files = [str(staging_dir / f) for f in MANAGED_CODE_FILES if f.endswith(".py") and (staging_dir / f).is_file()]
    if py_files:
        proc = subprocess.run(
            [py_exe, "-m", "py_compile", *py_files],
            capture_output=True,
            text=True,
            timeout=25,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            errors.append(f"Python sözdizimi hatası:\n{(proc.stderr or proc.stdout).strip()[:1200]}")

    node_exe = _find_node_exe()
    for js_rel in ("web_ui/app.js", "browser_worker.mjs"):
        jp = staging_dir / js_rel
        if jp.is_file():
            proc = subprocess.run(
                [node_exe, "--check", str(jp)],
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode != 0:
                errors.append(f"JS sözdizimi hatası ({js_rel}):\n{(proc.stderr or proc.stdout).strip()[:1200]}")
    return errors


def _run_playwright_check(url: str, previews_dir: Path) -> tuple[bool, str]:
    pw_mod = core_paths.find_playwright_module()
    if pw_mod is None or not pw_mod.is_file():
        return False, "Playwright modülü bulunamadı (mcp-playwright/node_modules/playwright)."
    node_exe = _find_node_exe()
    previews_dir.mkdir(parents=True, exist_ok=True)
    desk_shot = previews_dir / "desktop_preview.jpg"
    mob_shot = previews_dir / "mobile_preview.jpg"

    script = f"""
const {{ chromium }} = require({json.dumps(str(pw_mod))});
(async () => {{
  const baseUrl = {json.dumps(url)};
  const exePath = {json.dumps(_find_chrome_exe() or "")} || undefined;
  const browser = await chromium.launch({{ headless: true, executablePath: exePath, channel: exePath ? undefined : "chrome" }});
  const httpErrors = [];
  const consoleErrors = [];
  const pageErrors = [];
  try {{
    // 1. Desktop 1440x900
    const dCtx = await browser.newContext({{ viewport: {{ width: 1440, height: 900 }} }});
    const dPage = await dCtx.newPage();
    dPage.on("response", (r) => {{ if (r.status() >= 400) httpErrors.push(`desktop HTTP ${{r.status()}} ${{r.url()}}`); }});
    dPage.on("pageerror", (e) => pageErrors.push(`desktop pageerror: ${{e.message}}`));
    dPage.on("console", (m) => {{ if (m.type() === "error") consoleErrors.push(`desktop console: ${{m.text()}}`); }});
    await dPage.goto(baseUrl, {{ waitUntil: "networkidle" }});
    await dPage.waitForSelector("#promptInput", {{ timeout: 8000 }});
    await dPage.waitForTimeout(350);
    if (await dPage.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) {{
      throw new Error("Masaüstü görünümde yatay taşma (horizontal overflow) var!");
    }}
    // Dismiss first-run onboarding modal if sandbox has no models or cloud keys yet
    const obClose = await dPage.$("#closeOnboardingModal");
    if (obClose && await dPage.evaluate(() => !document.getElementById("onboardingModal")?.hidden)) {{
      await obClose.click();
      await dPage.waitForTimeout(150);
    }}
    // Smoke test interactive controls
    await dPage.click("#modelMenuBtn");
    await dPage.waitForFunction(() => !document.getElementById("modelPopover").hidden, {{ timeout: 3000 }});
    await dPage.mouse.click(500, 140);
    await dPage.waitForFunction(() => document.getElementById("modelPopover").hidden, {{ timeout: 3000 }});
    await dPage.screenshot({{ path: {json.dumps(str(desk_shot))}, type: "jpeg", quality: 82 }});
    await dCtx.close();

    // 2. Mobile WebView 390x844
    const mCtx = await browser.newContext({{ viewport: {{ width: 390, height: 844 }} }});
    const mPage = await mCtx.newPage();
    mPage.on("response", (r) => {{ if (r.status() >= 400) httpErrors.push(`mobile HTTP ${{r.status()}} ${{r.url()}}`); }});
    mPage.on("pageerror", (e) => pageErrors.push(`mobile pageerror: ${{e.message}}`));
    mPage.on("console", (m) => {{ if (m.type() === "error") consoleErrors.push(`mobile console: ${{m.text()}}`); }});
    await mPage.goto(baseUrl, {{ waitUntil: "networkidle" }});
    await mPage.waitForSelector("#promptInput", {{ timeout: 8000 }});
    await mPage.waitForTimeout(350);
    if (await mPage.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) {{
      throw new Error("Mobil görünümde yatay taşma (horizontal overflow) var!");
    }}
    await mPage.screenshot({{ path: {json.dumps(str(mob_shot))}, type: "jpeg", quality: 82 }});
    await mCtx.close();

    if (httpErrors.length) throw new Error(httpErrors.join("; "));
    if (pageErrors.length) throw new Error(pageErrors.join("; "));
    if (consoleErrors.length) throw new Error(consoleErrors.join("; "));
    console.log("SANDBOX_PLAYWRIGHT_OK");
  }} finally {{
    await browser.close();
  }}
}})().catch((e) => {{ console.error(e && e.stack ? e.stack : String(e)); process.exit(1); }});
"""
    proc = subprocess.run(
        [node_exe, "-"],
        input=script,
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()[:1600]
    return True, (proc.stdout or "SANDBOX_PLAYWRIGHT_OK").strip()


def run_sandbox_verification(staging_dir: Path = STAGING_DIR, port: int = 8795) -> dict[str, Any]:
    """Run full compile + isolated server + desktop/mobile Playwright visual verification."""
    if not staging_dir.is_dir():
        return {"ok": False, "errors": ["Staging klasörü yok; önce self_prepare_staging çağırın."]}

    syntax_errs = _run_syntax_checks(staging_dir)
    if syntax_errs:
        return {"ok": False, "errors": syntax_errs, "checks": ["syntax_failed"]}

    if TEST_DATA_DIR.exists():
        shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)
    TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
    if (PROD_ROOT / "ui_state.json").is_file():
        shutil.copy2(PROD_ROOT / "ui_state.json", TEST_DATA_DIR / "ui_state.json")

    env = os.environ.copy()
    env["LOCALAI_BASE_DIR"] = str(staging_dir)
    env["LOCALAI_DATA_DIR"] = str(TEST_DATA_DIR)
    env["LOCALAI_MANAGED_WORKER"] = "1"
    env.pop("LOCALAI_SUPERVISOR_URL", None)

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    srv_proc = subprocess.Popen(
        [
            sys.executable,
            str(staging_dir / "web_agent.py"),
            "--host", "127.0.0.1",
            "--port", str(port),
            "--no-browser",
            "--no-mcp",
            "--start-passive",
        ],
        cwd=str(staging_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=flags,
    )

    test_url = f"http://127.0.0.1:{port}"
    try:
        ready = False
        for _ in range(36):
            if srv_proc.poll() is not None:
                out = srv_proc.stdout.read()[:1500] if srv_proc.stdout else ""
                return {"ok": False, "errors": [f"Sandbox sunucusu açılırken çöktü:\n{out}"]}
            try:
                with urllib.request.urlopen(f"{test_url}/api/state", timeout=1.5) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                pass
            time.sleep(0.35)
        if not ready:
            return {"ok": False, "errors": ["Sandbox sunucusu 12sn içinde yanıt vermedi."]}

        pw_ok, pw_msg = _run_playwright_check(test_url, PREVIEWS_DIR)
        if not pw_ok:
            return {"ok": False, "errors": [f"Playwright arayüz doğrulaması başarısız:\n{pw_msg}"]}

        cur_hash = compute_tree_hash(staging_dir)
        meta = _load_meta()
        meta["last_passed_hash"] = cur_hash
        meta["last_passed_ts"] = int(time.time())
        _save_meta(meta)

        return {
            "ok": True,
            "hash": cur_hash,
            "checks": ["py_compile", "node_check", "api_state_200", "playwright_desktop_1440", "playwright_mobile_390"],
            "desktop_preview": str(PREVIEWS_DIR / "desktop_preview.jpg"),
            "mobile_preview": str(PREVIEWS_DIR / "mobile_preview.jpg"),
        }
    finally:
        if srv_proc.poll() is None:
            with contextlib.suppress(Exception):
                core_paths.kill_process_tree(srv_proc.pid, timeout=5.0)
        if TEST_DATA_DIR.exists():
            shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)
