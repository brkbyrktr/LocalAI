"""Cross-platform hardware profiler and GGUF model fit / preset estimator."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from core import paths as core_paths


def _get_ram_info_gb() -> tuple[float, float]:
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            gib = 1024.0 ** 3
            return round(stat.ullTotalPhys / gib, 1), round(stat.ullAvailPhys / gib, 1)
    try:
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            vals: dict[str, int] = {}
            for ln in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = ln.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    vals[parts[0].rstrip(":")] = int(parts[1])
            tot = vals.get("MemTotal", 0) / (1024.0 ** 2)
            avail = vals.get("MemAvailable", vals.get("MemFree", 0)) / (1024.0 ** 2)
            if tot > 0:
                return round(tot, 1), round(avail, 1)
    except OSError:
        pass
    try:
        if sys.platform == "darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "hw.memsize"],
                text=True,
                timeout=3,
                creationflags=core_paths.NO_WINDOW_FLAG,
            ).strip()
            tot = int(out) / (1024.0 ** 3)
            return round(tot, 1), round(tot * 0.65, 1)
    except Exception:
        pass
    return 16.0, 8.0


def _detect_nvidia_gpu() -> dict[str, Any] | None:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).strip()
        if not out:
            return None
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 4:
            return None
        tot_gb = round(float(parts[1]) / 1024.0, 2)
        free_gb = round(float(parts[2]) / 1024.0, 2)
        return {
            "vendor": "nvidia",
            "name": parts[0],
            "vram_total_gb": tot_gb,
            "vram_free_gb": free_gb,
            "driver": parts[3],
            "backend": "cuda",
        }
    except Exception:
        return None


def _detect_fallback_gpu(ram_total_gb: float) -> dict[str, Any]:
    if sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64"):
        uni_gb = round(ram_total_gb * 0.72, 1)
        return {
            "vendor": "apple",
            "name": "Apple Silicon (Unified Memory)",
            "vram_total_gb": uni_gb,
            "vram_free_gb": round(uni_gb * 0.85, 1),
            "driver": "Metal",
            "backend": "metal",
        }
    if sys.platform == "win32":
        try:
            shell = core_paths.find_shell_command()
            ps = "Get-CimInstance Win32_VideoController | Select-Object -First 1 Name,AdapterRAM | ConvertTo-Json -Compress"
            out = subprocess.check_output(
                [*shell, ps],
                text=True,
                timeout=4.0,
                creationflags=core_paths.NO_WINDOW_FLAG,
            ).strip()
            if out:
                import json
                info = json.loads(out)
                name = str(info.get("Name") or "GPU")
                vram_gb = round(float(info.get("AdapterRAM") or 0) / (1024.0 ** 3), 1)
                low = name.lower()
                vendor = "amd" if ("amd" in low or "radeon" in low) else ("intel" if "intel" in low else "other")
                if vendor in ("amd", "intel") and vram_gb > 0.5:
                    return {
                        "vendor": vendor,
                        "name": name,
                        "vram_total_gb": vram_gb,
                        "vram_free_gb": round(vram_gb * 0.8, 1),
                        "driver": "",
                        "backend": "vulkan",
                    }
        except Exception:
            pass
    return {
        "vendor": "cpu",
        "name": "CPU Only",
        "vram_total_gb": 0.0,
        "vram_free_gb": 0.0,
        "driver": "",
        "backend": "cpu",
    }


def _disk_free_gb(target: Path) -> float:
    probe = target
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        usage = shutil.disk_usage(str(probe))
        return round(usage.free / (1024.0 ** 3), 1)
    except OSError:
        return 0.0


def profile_hardware(models_dir: Path | None = None) -> dict[str, Any]:
    """Inspect CPU, RAM, disk, and GPU to determine optimal local model compatibility."""
    ram_total_gb, ram_avail_gb = _get_ram_info_gb()
    gpu = _detect_nvidia_gpu() or _detect_fallback_gpu(ram_total_gb)
    mdir = models_dir or core_paths.MODELS_DIR
    return {
        "os": sys.platform,
        "arch": platform.machine(),
        "cpu_count": os.cpu_count() or 4,
        "cpu_name": platform.processor() or platform.machine(),
        "ram_total_gb": ram_total_gb,
        "ram_avail_gb": ram_avail_gb,
        "disk_free_gb": _disk_free_gb(mdir),
        "models_dir": str(mdir),
        "gpu": gpu,
        "recommended_backend": gpu["backend"],
    }


def estimate_model_fit(
    model_size_bytes: int,
    hw: dict[str, Any],
    *,
    mmproj_bytes: int = 0,
    target_ctx: int = 32768,
    is_moe: bool = False,
) -> dict[str, Any]:
    """Estimate whether a GGUF model fits in GPU VRAM, hybrid GPU+RAM, or CPU RAM."""
    gib = 1024.0 ** 3
    model_gb = max(0.05, model_size_bytes / gib)
    mmproj_gb = max(0.0, mmproj_bytes / gib)
    gpu = hw.get("gpu") or {}
    vram_total = float(gpu.get("vram_total_gb") or 0.0)
    ram_total = float(hw.get("ram_total_gb") or 0.0)
    disk_free = float(hw.get("disk_free_gb") or 999.0)

    # Approximate q8_0 KV cache overhead per 32K ctx (~1.1 GB typical)
    kv_gb = 1.1 * (max(4096, target_ctx) / 32768.0)
    vram_reserve = 1.6 if (sys.platform == "win32" and vram_total <= 12.0) else 1.1
    vram_usable = max(0.0, vram_total - vram_reserve)
    combined_usable = max(0.0, vram_usable + max(0.0, ram_total - 4.0))
    need_gpu_gb = model_gb + kv_gb + (0.0 if (mmproj_gb > 0 and vram_total <= 12.0) else mmproj_gb)
    need_total_gb = model_gb + mmproj_gb + kv_gb

    enough_disk = disk_free >= (model_gb + mmproj_gb + 1.0)

    if vram_total >= 4.0 and need_gpu_gb <= vram_usable:
        fit_level = "full_gpu"
        badge = "Tam GPU"
        speed_hint = "Çok Hızlı"
        ctx_rec = 65536 if (vram_usable - model_gb) >= 3.0 else 32768
        preset = {
            "n-gpu-layers": "99",
            "ctx-size": str(ctx_rec),
            "cache-type-k": "q8_0",
            "cache-type-v": "q8_0",
            "flash-attn": "on",
            "parallel": "2" if vram_total >= 12.0 else "1",
            "no-mmproj-offload": "true" if (mmproj_gb > 0 and vram_total <= 12.0) else "false",
        }
    elif need_total_gb <= combined_usable and ram_total >= 8.0:
        if vram_total >= 4.0:
            fit_level = "hybrid_offload"
            badge = "Hibrit (GPU+RAM)"
            speed_hint = "Orta (MoE önerilir)" if is_moe else "Yavaş-Orta"
            preset = {
                "n-gpu-layers": "99" if is_moe else str(max(8, int((vram_usable / max(0.1, model_gb)) * 32))),
                "ctx-size": "32768",
                "cpu-moe": "true" if is_moe else "false",
                "cache-type-k": "q8_0",
                "cache-type-v": "q8_0",
                "flash-attn": "on",
                "parallel": "1",
                "no-mmproj-offload": "true" if mmproj_gb > 0 else "false",
            }
        else:
            fit_level = "cpu_only"
            badge = "CPU"
            speed_hint = "Yavaş"
            preset = {
                "n-gpu-layers": "0",
                "ctx-size": "16384",
                "cache-type-k": "q8_0",
                "cache-type-v": "q8_0",
                "parallel": "1",
            }
    else:
        fit_level = "incompatible"
        badge = "Yetersiz Bellek"
        speed_hint = "Çalıştırılamaz"
        preset = {}

    return {
        "fit_level": fit_level,
        "badge": badge,
        "speed_hint": speed_hint,
        "model_gb": round(model_gb, 2),
        "mmproj_gb": round(mmproj_gb, 2),
        "need_total_gb": round(need_total_gb, 2),
        "enough_disk": enough_disk,
        "recommended_preset": preset,
    }
