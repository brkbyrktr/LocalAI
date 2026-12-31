"""Automatic llama.cpp runtime detection and GitHub Releases installer."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

import httpx

from core import hardware_profiler as hp, paths as core_paths

LLAMA_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"


def runtime_status() -> dict[str, Any]:
    exe = core_paths.find_llama_server_exe()
    version = ""
    if exe is not None and exe.is_file():
        try:
            proc = subprocess.run(
                [str(exe), "--version"],
                capture_output=True,
                text=True,
                timeout=4.0,
                creationflags=core_paths.NO_WINDOW_FLAG,
            )
            version = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()[0][:120]
        except Exception:
            version = "kurulu"
    hw = hp.profile_hardware()
    return {
        "installed": exe is not None and exe.is_file(),
        "path": str(exe) if exe else "",
        "version": version,
        "recommended_backend": hw["recommended_backend"],
    }


def select_release_asset(assets: list[dict[str, Any]], backend: str) -> dict[str, Any] | None:
    """Pick the best official llama.cpp release archive matching OS, arch, and GPU backend."""
    names = [(a, str(a.get("name") or "").lower()) for a in assets if isinstance(a, dict)]
    if sys.platform == "win32":
        if backend == "cuda":
            for pref in ("win-cuda-12.4-x64.zip", "win-cuda-12.2-x64.zip", "win-cuda"):
                for a, n in names:
                    if pref in n and n.endswith(".zip") and "cudart" not in n:
                        return a
        if backend == "vulkan":
            for a, n in names:
                if "win-vulkan-x64" in n and n.endswith(".zip"):
                    return a
        for a, n in names:
            if "win-avx2-x64" in n and n.endswith(".zip"):
                return a
        for a, n in names:
            if "win-" in n and "x64" in n and n.endswith(".zip") and "cudart" not in n:
                return a
    elif sys.platform == "darwin":
        for a, n in names:
            if "macos-arm64" in n and n.endswith((".zip", ".tar.gz")):
                return a
    else:
        for a, n in names:
            if "ubuntu-x64" in n and "vulkan" not in n and n.endswith((".zip", ".tar.gz")):
                return a
    return None


def fetch_latest_release_info(backend: str | None = None) -> dict[str, Any]:
    hw = hp.profile_hardware()
    use_backend = backend or hw["recommended_backend"]
    with httpx.Client(timeout=15.0, headers={"User-Agent": "LocalAI-Studio"}) as hc:
        r = hc.get(LLAMA_RELEASES_API)
        r.raise_for_status()
        data = r.json()
    asset = select_release_asset(data.get("assets") or [], use_backend)
    return {
        "tag": data.get("tag_name", ""),
        "backend": use_backend,
        "asset_name": asset.get("name") if asset else "",
        "download_url": asset.get("browser_download_url") if asset else "",
        "size_bytes": int(asset.get("size") or 0) if asset else 0,
    }


def install_llama_runtime(
    download_url: str,
    *,
    target_dir: Path | None = None,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
) -> Path:
    dest_dir = target_dir or (core_paths.BIN_DIR / "llama-cpp")
    dest_dir.mkdir(parents=True, exist_ok=True)
    archive_path = dest_dir / "_runtime_download.zip"
    part_path = archive_path.with_suffix(".part")

    with httpx.Client(timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True) as hc:
        with hc.stream("GET", download_url) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            got = 0
            with part_path.open("wb") as fp:
                for chunk in r.iter_bytes(chunk_size=1024 * 256):
                    fp.write(chunk)
                    got += len(chunk)
                    if progress_cb:
                        pct = round((got / total) * 100.0, 1) if total > 0 else 0.0
                        progress_cb({"stage": "downloading", "downloaded": got, "total": total, "percent": pct})
    part_path.replace(archive_path)

    if progress_cb:
        progress_cb({"stage": "extracting", "percent": 100.0})

    with zipfile.ZipFile(str(archive_path), "r") as zf:
        zf.extractall(str(dest_dir))
    archive_path.unlink(missing_ok=True)

    exe_name = core_paths.llama_server_exe_name()
    direct = dest_dir / exe_name
    if direct.is_file():
        return direct
    for nested in dest_dir.rglob(exe_name):
        if nested.parent != dest_dir:
            for item in nested.parent.iterdir():
                dst = dest_dir / item.name
                if dst.exists():
                    continue
                shutil.move(str(item), str(dst))
        return dest_dir / exe_name
    return direct
